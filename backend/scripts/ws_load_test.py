#!/usr/bin/env python3
"""
Reusable async WebSocket load-testing script for Krikbuzz Live.

Supports configurable concurrent clients, duration, reconnect cycles, JSON
export, and authoritative sequence-based completeness checks against the REST
replay endpoint (`GET /api/matches/{id}/balls?since=0`).

Clock assumption:
  Latency is measured as (client_receive_utc - serverDispatchedAt_utc).
  On localhost/single host, both share the same OS clock (accurate to ~1ms).
  Across separate machines, NTP clock skew must be accounted for.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import websockets


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = math.ceil((pct / 100.0) * len(ordered)) - 1
    idx = max(0, min(len(ordered) - 1, idx))
    return ordered[idx]


@dataclass
class ClientResult:
    client_id: int
    connected: bool = False
    reconnected_ok: bool = True
    received_seqs: list[int] = field(default_factory=list)
    duplicates: int = 0
    out_of_order: int = 0
    latencies_ms: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


async def run_client(
    client_id: int,
    *,
    ws_base: str,
    match_id: str,
    start_since: int,
    duration_seconds: float,
    will_reconnect: bool,
    reconnect_at_fraction: float,
    timeout_seconds: float,
    stop_at: float,
) -> ClientResult:
    result = ClientResult(client_id=client_id)
    last_seq = start_since
    seen_seqs: set[int] = set()
    did_reconnect = False
    reconnect_deadline = time.monotonic() + (duration_seconds * reconnect_at_fraction)

    while time.monotonic() < stop_at:
        url = f"{ws_base.rstrip('/')}/ws?matchId={match_id}&since={last_seq}"
        try:
            async with websockets.connect(url, open_timeout=timeout_seconds) as ws:
                result.connected = True
                while time.monotonic() < stop_at:
                    if will_reconnect and not did_reconnect and time.monotonic() >= reconnect_deadline:
                        did_reconnect = True
                        # Intentionally disconnect and miss a brief window before reconnecting.
                        await ws.close()
                        await asyncio.sleep(min(2.8, max(0.2, stop_at - time.monotonic())))
                        break

                    remaining = max(0.1, stop_at - time.monotonic())
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=min(1.0, remaining))
                    except asyncio.TimeoutError:
                        continue

                    recv_dt = datetime.now(timezone.utc)
                    msg = json.loads(raw)
                    if msg.get("type") != "ball":
                        continue

                    seq = int(msg["seq"])
                    if seq in seen_seqs:
                        result.duplicates += 1
                        continue
                    if result.received_seqs and seq < result.received_seqs[-1]:
                        result.out_of_order += 1

                    seen_seqs.add(seq)
                    result.received_seqs.append(seq)
                    if seq > last_seq:
                        last_seq = seq

                    dispatched_raw = msg.get("serverDispatchedAt")
                    if isinstance(dispatched_raw, str) and not did_reconnect:
                        dispatched_dt = datetime.fromisoformat(dispatched_raw)
                        delta_ms = (recv_dt - dispatched_dt).total_seconds() * 1000.0
                        if delta_ms >= 0:
                            result.latencies_ms.append(delta_ms)
        except Exception as exc:
            result.errors.append(str(exc))
            if time.monotonic() < stop_at:
                await asyncio.sleep(0.25)

    return result


async def run_load_test(args: argparse.Namespace) -> dict[str, Any]:
    rng = random.Random(args.seed)
    http_base = (
        args.ws_url.replace("wss://", "https://").replace("ws://", "http://").rstrip("/")
    )

    async with httpx.AsyncClient(timeout=10.0) as http:
        m_res = await http.get(f"{http_base}/api/matches")
        m_res.raise_for_status()
        match_obj = next(
            (m for m in m_res.json()["matches"] if m["id"] == args.match_id), None
        )
        if match_obj is None:
            raise SystemExit(f"Match '{args.match_id}' not found on {http_base}")
        start_seq = int(match_obj["lastSeq"])

    reconnect_indices = set(
        rng.sample(
            range(args.clients),
            k=min(args.clients, int(round(args.clients * args.reconnect_ratio))),
        )
    )

    started = time.monotonic()
    stop_at = started + args.duration

    tasks = [
        asyncio.create_task(
            run_client(
                i,
                ws_base=args.ws_url,
                match_id=args.match_id,
                start_since=start_seq,
                duration_seconds=args.duration,
                will_reconnect=(i in reconnect_indices),
                reconnect_at_fraction=0.35 + (rng.random() * 0.15),
                timeout_seconds=args.timeout,
                stop_at=stop_at,
            )
        )
        for i in range(args.clients)
    ]
    results = await asyncio.gather(*tasks)
    elapsed = time.monotonic() - started

    # Fetch authoritative persisted sequence range from MongoDB via REST replay.
    async with httpx.AsyncClient(timeout=10.0) as http:
        b_res = await http.get(
            f"{http_base}/api/matches/{args.match_id}/balls?since={start_seq}"
        )
        b_res.raise_for_status()
        authoritative_seqs = [int(b["seq"]) for b in b_res.json()["balls"]]

    expected_set = set(authoritative_seqs)
    all_latencies = [lat for r in results for lat in r.latencies_ms]
    missing_total = 0
    duplicate_total = sum(r.duplicates for r in results)
    ooo_total = sum(r.out_of_order for r in results)
    received_total = sum(len(r.received_seqs) for r in results)
    reconnect_ok = 0

    for r in results:
        missing = expected_set - set(r.received_seqs)
        # Allow the very last ball committed right at teardown boundary (<= 1 ball skew).
        missing_total += len(missing)
        if r.client_id in reconnect_indices and len(missing) == 0:
            reconnect_ok += 1

    over_1s = sum(1 for lat in all_latencies if lat > 1000.0)

    report = {
        "targetWsUrl": args.ws_url,
        "matchId": args.match_id,
        "clientsRequested": args.clients,
        "clientsConnected": sum(1 for r in results if r.connected),
        "durationSeconds": round(elapsed, 3),
        "startSeq": start_seq,
        "expectedDeliveriesPerClient": len(authoritative_seqs),
        "totalExpectedDeliveries": len(authoritative_seqs) * args.clients,
        "totalReceivedDeliveries": received_total,
        "totalMissingDeliveries": missing_total,
        "totalDuplicateDeliveries": duplicate_total,
        "totalOutOfOrderDeliveries": ooo_total,
        "reconnectClients": len(reconnect_indices),
        "reconnectClientsFullyRecovered": reconnect_ok,
        "latencyMs": {
            "p50": round(_percentile(all_latencies, 50), 2),
            "p95": round(_percentile(all_latencies, 95), 2),
            "p99": round(_percentile(all_latencies, 99), 2),
            "max": round(max(all_latencies), 2) if all_latencies else 0.0,
            "avg": round(statistics.mean(all_latencies), 2) if all_latencies else 0.0,
            "samples": len(all_latencies),
            "over1000ms": over_1s,
        },
        "clockAssumption": "Single-host UTC clock (serverDispatchedAt vs client receive time).",
    }

    if args.output:
        Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Krikbuzz Live WebSocket load tester")
    parser.add_argument("--ws-url", default="ws://127.0.0.1:8000")
    parser.add_argument("--match-id", default="demo")
    parser.add_argument("--clients", type=int, default=50)
    parser.add_argument("--duration", type=float, default=12.0)
    parser.add_argument("--reconnect-ratio", type=float, default=0.2)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    report = asyncio.run(run_load_test(args))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
