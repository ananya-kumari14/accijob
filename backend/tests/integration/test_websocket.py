from __future__ import annotations

import asyncio
import json

import pytest
from pymongo.asynchronous.database import AsyncDatabase
from starlette.testclient import TestClient

from app.realtime.hub import WebSocketHub
from app.realtime.metrics import RealtimeMetrics
from app.repositories.matches import MatchRepository
from app.services.cricket_engine import DeliveryOutcome
from app.services.events import BallCommittedEvent
from app.services.simulator import MatchSimulator


class FakeWebSocket:
    """Deterministic fake WebSocket for precise concurrency & backpressure unit tests."""

    def __init__(self, *, send_delay: float = 0.0, fail_on_send: bool = False) -> None:
        self.sent: list[dict] = []
        self.closed_code: int | None = None
        self.closed_reason: str | None = None
        self.send_delay = send_delay
        self.fail_on_send = fail_on_send
        self.send_gate: asyncio.Event | None = None

    async def send_text(self, text: str) -> None:
        if self.send_gate is not None:
            await self.send_gate.wait()
        if self.send_delay > 0:
            await asyncio.sleep(self.send_delay)
        if self.fail_on_send:
            raise RuntimeError("Simulated socket write failure")
        self.sent.append(json.loads(text))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed_code = code
        self.closed_reason = reason

    def ball_seqs(self) -> list[int]:
        return [m["seq"] for m in self.sent if m.get("type") == "ball"]


# 1, 2, 3, 6, 7: Standard WS client receives replay & live ball with top-level type="ball" & int seq.
async def test_ws_endpoint_replay_and_live_contract(test_app, clean_matches: MatchRepository) -> None:
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=6))

    with TestClient(test_app) as tc:
        with tc.websocket_connect("/ws?matchId=demo&since=1") as ws:
            msg1 = ws.receive_json()
            msg2 = ws.receive_json()
            ctrl = ws.receive_json()

            assert msg1["type"] == "ball" and isinstance(msg1["seq"], int) and msg1["seq"] == 2
            assert msg2["type"] == "ball" and isinstance(msg2["seq"], int) and msg2["seq"] == 3
            assert ctrl["type"] == "replay_complete"
            assert ctrl["replayedCount"] == 2
            assert ctrl["lastSeq"] == 3
            assert "seq" not in ctrl

    # Client disconnected -> hub tracking cleaned up.
    assert test_app.state.ws_hub.active_count("demo") == 0


# 11: Invalid matchId, negative/malformed since, and unknown match handled gracefully.
async def test_ws_endpoint_validation_errors(test_app) -> None:
    with TestClient(test_app) as tc:
        for query in [
            "/ws?since=0",
            "/ws?matchId=demo&since=-1",
            "/ws?matchId=demo&since=abc",
            "/ws?matchId=does-not-exist&since=0",
        ]:
            with tc.websocket_connect(query) as ws:
                err = ws.receive_json()
                assert err["type"] == "error"
                assert "seq" not in err


# 4, 5, 10, 12: Multi-client fan-out, match isolation, duplicate suppression & cleanup.
async def test_hub_fanout_isolation_and_dedup(clean_matches: MatchRepository) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    await clean_matches.ensure_match_initialized("other", max_overs=20)

    metrics = RealtimeMetrics()
    hub = WebSocketHub(metrics=metrics)
    ws_a = FakeWebSocket()
    ws_b = FakeWebSocket()
    ws_other = FakeWebSocket()

    c_a = await hub.register("demo", ws_a, 0)  # type: ignore[arg-type]
    c_b = await hub.register("demo", ws_b, 0)  # type: ignore[arg-type]
    c_other = await hub.register("other", ws_other, 0)  # type: ignore[arg-type]

    assert await hub.replay_and_go_live(c_a, clean_matches)
    assert await hub.replay_and_go_live(c_b, clean_matches)
    assert await hub.replay_and_go_live(c_other, clean_matches)

    t1 = await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    # Broadcast twice to verify duplicate event publication is suppressed.
    await hub.broadcast_ball_doc(t1.ball_doc)
    await hub.broadcast_ball_doc(t1.ball_doc)

    await asyncio.sleep(0.05)

    assert ws_a.ball_seqs() == [1]
    assert ws_b.ball_seqs() == [1]
    assert ws_other.ball_seqs() == []
    assert hub.active_count("demo") == 2
    assert hub.active_count("other") == 1

    await hub.unregister(c_a)
    assert hub.active_count("demo") == 1
    await hub.shutdown()
    assert hub.active_count() == 0


# 8, 9: Deterministic race-condition test: multiple balls arrive DURING replay.
async def test_hub_replay_buffers_overlapping_and_new_events_safely(
    clean_matches: MatchRepository,
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    t1 = await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))
    t2 = await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=2))

    hub = WebSocketHub()
    ws = FakeWebSocket()
    conn = await hub.register("demo", ws, 0)  # type: ignore[arg-type]
    assert conn.mode == "replaying"

    # Simulate seq 2 (overlapping with DB!) and seq 3 & 4 (new!) arriving during replay.
    t3 = await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    t4 = await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=6))
    await hub.broadcast_ball_doc(t2.ball_doc)  # duplicate with DB
    await hub.broadcast_ball_doc(t3.ball_doc)
    await hub.broadcast_ball_doc(t4.ball_doc)

    assert await hub.replay_and_go_live(conn, clean_matches)
    assert conn.mode == "live"

    # Another live event after transition.
    t5 = await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=0))
    await hub.broadcast_ball_doc(t5.ball_doc)
    # Suppress duplicate seq 1 too.
    await hub.broadcast_ball_doc(t1.ball_doc)

    await asyncio.sleep(0.05)

    assert ws.ball_seqs() == [1, 2, 3, 4, 5]
    await hub.shutdown()


# 13, 14: Slow client is disconnected cleanly without blocking healthy clients; queue stays bounded.
async def test_hub_slow_client_isolated_and_queue_bounded(
    clean_matches: MatchRepository,
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    metrics = RealtimeMetrics()
    hub = WebSocketHub(metrics=metrics, queue_size=2, send_timeout_seconds=0.2)

    healthy_ws = FakeWebSocket()
    slow_ws = FakeWebSocket()
    slow_ws.send_gate = asyncio.Event()  # block writer completely

    c_healthy = await hub.register("demo", healthy_ws, 0)  # type: ignore[arg-type]
    c_slow = await hub.register("demo", slow_ws, 0)  # type: ignore[arg-type]
    await hub.replay_and_go_live(c_healthy, clean_matches)
    await hub.replay_and_go_live(c_slow, clean_matches)

    for _ in range(6):
        t = await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))
        await hub.broadcast_ball_doc(t.ball_doc)

    await asyncio.sleep(0.1)

    assert healthy_ws.ball_seqs() == [1, 2, 3, 4, 5, 6]
    assert c_slow.closed is True
    assert metrics.slow_client_disconnections >= 1

    slow_ws.send_gate.set()
    await hub.shutdown()


# 15: Failed DB write NEVER emits a phantom WebSocket event.
async def test_failed_commit_never_publishes_ws_event(
    clean_matches: MatchRepository,
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    hub = WebSocketHub()
    ws = FakeWebSocket()
    conn = await hub.register("demo", ws, 0)  # type: ignore[arg-type]
    await hub.replay_and_go_live(conn, clean_matches)

    def _boom(_session):
        raise RuntimeError("DB failure before commit")

    with pytest.raises(RuntimeError, match="DB failure before commit"):
        res = await clean_matches.commit_next_ball(
            "demo",
            lambda _s: DeliveryOutcome(runs_off_bat=6),
            before_commit_hook=_boom,
        )
        await hub.handle_ball_committed(BallCommittedEvent.from_transition(res))

    await asyncio.sleep(0.05)
    assert ws.ball_seqs() == []
    await hub.shutdown()


# 16: Persisted-but-unpublished balls are recovered via reconcile_missed_publications.
async def test_reconcile_persisted_but_unpublished_deliveries(
    clean_matches: MatchRepository,
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    hub = WebSocketHub()
    ws = FakeWebSocket()
    conn = await hub.register("demo", ws, 0)  # type: ignore[arg-type]
    await hub.replay_and_go_live(conn, clean_matches)

    # Commit 3 deliveries directly to DB WITHOUT broadcasting.
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=2))

    recovered = await hub.reconcile_missed_publications("demo", clean_matches)
    await asyncio.sleep(0.05)

    assert recovered == 3
    assert ws.ball_seqs() == [1, 2, 3]
    assert hub.metrics.reconciliation_recoveries == 3
    await hub.shutdown()


# Future cursor (`since > latest seq`) returns empty replay and stays live cleanly.
async def test_ws_future_cursor_stays_live(
    clean_matches: MatchRepository, mongo_db: AsyncDatabase
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))

    hub = WebSocketHub()
    ws = FakeWebSocket()
    conn = await hub.register("demo", ws, 50)  # type: ignore[arg-type]
    assert await hub.replay_and_go_live(conn, clean_matches)
    await asyncio.sleep(0.05)

    ctrl = ws.sent[-1]
    assert ctrl["type"] == "replay_complete"
    assert ctrl["replayedCount"] == 0
    assert conn.mode == "live"
    await hub.shutdown()
