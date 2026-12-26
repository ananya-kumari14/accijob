from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import WebSocket

from app.realtime.metrics import RealtimeMetrics
from app.realtime.protocol import (
    build_replay_complete_message,
    serialize_ball_envelope,
)
from app.repositories.matches import MatchRepository
from app.services.events import BallCommittedEvent

logger = logging.getLogger("krikbuzz.realtime")

DEFAULT_QUEUE_SIZE = 256
DEFAULT_REPLAY_BUFFER_SIZE = 512
DEFAULT_SEND_TIMEOUT_SECONDS = 2.0


@dataclass
class ClientConnection:
    conn_id: str
    match_id: str
    websocket: WebSocket
    since_seq: int
    max_queue_size: int = DEFAULT_QUEUE_SIZE
    max_replay_buffer_size: int = DEFAULT_REPLAY_BUFFER_SIZE
    send_timeout_seconds: float = DEFAULT_SEND_TIMEOUT_SECONDS
    mode: Literal["replaying", "live"] = "replaying"
    last_sent_seq: int = 0
    closed: bool = False
    replay_buffer: deque[tuple[int, str]] = field(default_factory=deque)
    send_queue: asyncio.Queue[str] = field(init=False)
    writer_task: asyncio.Task[None] | None = None

    def __post_init__(self) -> None:
        self.last_sent_seq = self.since_seq
        self.send_queue = asyncio.Queue(maxsize=self.max_queue_size)

    def enqueue_raw(self, raw: str) -> bool:
        """
        Non-blocking enqueue onto this client's ordered outbound queue.
        Returns False if the queue is full (slow client).
        """
        if self.closed:
            return False
        try:
            self.send_queue.put_nowait(raw)
            return True
        except asyncio.QueueFull:
            return False


class WebSocketHub:
    """
    Match-scoped native WebSocket connection manager with race-condition-safe
    reconnect replay, sequence deduplication, bounded per-client queues,
    and single ordered outbound writer tasks.

    Single-instance design: MongoDB is the durable source of truth. In a future
    multi-instance deployment, Redis pub/sub will distribute committed events
    between instances, each keeping its own local WebSocketHub.
    """

    def __init__(
        self,
        *,
        metrics: RealtimeMetrics | None = None,
        queue_size: int = DEFAULT_QUEUE_SIZE,
        replay_buffer_size: int = DEFAULT_REPLAY_BUFFER_SIZE,
        send_timeout_seconds: float = DEFAULT_SEND_TIMEOUT_SECONDS,
    ) -> None:
        self.metrics = metrics or RealtimeMetrics()
        self._queue_size = queue_size
        self._replay_buffer_size = replay_buffer_size
        self._send_timeout_seconds = send_timeout_seconds
        self._connections: dict[str, dict[str, ClientConnection]] = defaultdict(dict)
        self._last_broadcast_seq: dict[str, int] = defaultdict(int)

    def active_count(self, match_id: str | None = None) -> int:
        if match_id is not None:
            return len(self._connections.get(match_id, {}))
        return sum(len(conns) for conns in self._connections.values())

    async def register(
        self,
        match_id: str,
        websocket: WebSocket,
        since_seq: int,
    ) -> ClientConnection:
        """
        Register client in `replaying` state BEFORE capturing the MongoDB
        replay watermark so no committed event arriving during replay is lost.
        """
        conn = ClientConnection(
            conn_id=uuid.uuid4().hex[:12],
            match_id=match_id,
            websocket=websocket,
            since_seq=since_seq,
            max_queue_size=self._queue_size,
            max_replay_buffer_size=self._replay_buffer_size,
            send_timeout_seconds=self._send_timeout_seconds,
        )
        self._connections[match_id][conn.conn_id] = conn
        conn.writer_task = asyncio.create_task(
            self._client_writer(conn),
            name=f"ws-writer-{match_id}-{conn.conn_id}",
        )

        self.metrics.total_registrations += 1
        if since_seq > 0:
            self.metrics.total_reconnections += 1
        self.metrics.active_connections_per_match[match_id] = len(
            self._connections[match_id]
        )
        logger.info(
            "WS registered match=%s conn=%s since=%d active=%d",
            match_id,
            conn.conn_id,
            since_seq,
            self.metrics.active_connections_per_match[match_id],
        )
        return conn

    async def unregister(self, conn: ClientConnection) -> None:
        if conn.closed:
            return
        conn.closed = True
        match_conns = self._connections.get(conn.match_id)
        if match_conns is not None:
            match_conns.pop(conn.conn_id, None)
            self.metrics.active_connections_per_match[conn.match_id] = len(match_conns)
            if not match_conns:
                self._connections.pop(conn.match_id, None)

        if conn.writer_task is not None and conn.writer_task is not asyncio.current_task():
            conn.writer_task.cancel()
            try:
                await conn.writer_task
            except asyncio.CancelledError:
                pass
            conn.writer_task = None

        logger.info(
            "WS unregistered match=%s conn=%s last_sent=%d",
            conn.match_id,
            conn.conn_id,
            conn.last_sent_seq,
        )

    async def _disconnect_slow_client(self, conn: ClientConnection, reason: str) -> None:
        self.metrics.slow_client_disconnections += 1
        logger.warning(
            "Disconnecting slow WS client match=%s conn=%s reason=%s",
            conn.match_id,
            conn.conn_id,
            reason,
        )
        try:
            await conn.websocket.close(code=1013, reason=reason)
        except Exception:
            pass
        await self.unregister(conn)

    async def _client_writer(self, conn: ClientConnection) -> None:
        """Single ordered outbound writer coroutine per WebSocket connection."""
        try:
            while not conn.closed:
                raw = await conn.send_queue.get()
                try:
                    await asyncio.wait_for(
                        conn.websocket.send_text(raw),
                        timeout=conn.send_timeout_seconds,
                    )
                except asyncio.TimeoutError:
                    self.metrics.slow_client_disconnections += 1
                    self.metrics.broadcast_failures += 1
                    logger.warning(
                        "WS send timeout match=%s conn=%s (slow client).",
                        conn.match_id,
                        conn.conn_id,
                    )
                    try:
                        await conn.websocket.close(code=1013, reason="Slow consumer timeout")
                    except Exception:
                        pass
                    break
                except Exception:
                    self.metrics.broadcast_failures += 1
                    break
                finally:
                    conn.send_queue.task_done()
        except asyncio.CancelledError:
            raise
        finally:
            if not conn.closed:
                await self.unregister(conn)

    async def replay_and_go_live(
        self, conn: ClientConnection, match_repo: MatchRepository
    ) -> bool:
        """
        Execute the race-condition-safe replay protocol:
        1. Client is already registered in `replaying` state (buffering live events).
        2. Query MongoDB for `since_seq < seq <= watermark` in ascending order.
        3. Enqueue historical balls and deduplicate against `last_sent_seq`.
        4. Synchronously (zero awaits!) drain `replay_buffer`, deduplicate,
           and transition `conn.mode = "live"`.
        5. Enqueue `replay_complete` control frame.
        """
        if conn.closed:
            return False

        result = await match_repo.get_balls_since(conn.match_id, conn.since_seq)
        if result is None:
            return False

        historical_balls, _watermark = result
        replayed_count = 0

        for ball_doc in historical_balls:
            if conn.closed:
                return False
            seq, raw, _ = serialize_ball_envelope(ball_doc)
            if seq <= conn.last_sent_seq:
                continue
            if not conn.enqueue_raw(raw):
                await self._disconnect_slow_client(conn, "Outbound queue full during replay")
                return False
            conn.last_sent_seq = seq
            replayed_count += 1
            self.metrics.total_replayed_deliveries += 1
            qsize = conn.send_queue.qsize()
            if qsize > self.metrics.max_queue_depth_seen:
                self.metrics.max_queue_depth_seen = qsize

        if conn.closed:
            return False

        # CRITICAL: Synchronous atomic drain + mode flip (no `await` inside!).
        # In single-threaded asyncio, this prevents any live event from slipping
        # between the end of the buffer drain and transitioning to `live`.
        buffered_items = sorted(conn.replay_buffer, key=lambda item: item[0])
        conn.replay_buffer.clear()

        for seq, raw in buffered_items:
            if seq <= conn.last_sent_seq:
                continue
            if not conn.enqueue_raw(raw):
                await self._disconnect_slow_client(conn, "Outbound queue full during buffer drain")
                return False
            conn.last_sent_seq = seq
            replayed_count += 1
            self.metrics.total_replayed_deliveries += 1

        conn.mode = "live"
        conn.enqueue_raw(
            build_replay_complete_message(
                match_id=conn.match_id,
                replayed_count=replayed_count,
                last_seq=conn.last_sent_seq,
            )
        )
        return True

    async def broadcast_ball_doc(self, ball_doc: dict[str, Any]) -> None:
        """
        Serialize a committed ball ONCE and fan out without blocking on I/O.
        """
        start = time.perf_counter()
        match_id = str(ball_doc["matchId"])
        seq, raw, _ = serialize_ball_envelope(ball_doc)

        if seq > self._last_broadcast_seq[match_id]:
            self._last_broadcast_seq[match_id] = seq
        self.metrics.current_committed_seq_per_match[match_id] = max(
            self.metrics.current_committed_seq_per_match[match_id], seq
        )
        self.metrics.total_broadcast_events += 1

        conns = list(self._connections.get(match_id, {}).values())
        slow_clients: list[tuple[ClientConnection, str]] = []

        for conn in conns:
            if conn.closed:
                continue
            if conn.mode == "replaying":
                if len(conn.replay_buffer) >= conn.max_replay_buffer_size:
                    slow_clients.append((conn, "Replay buffer overflow"))
                else:
                    conn.replay_buffer.append((seq, raw))
                continue

            # Live mode: deduplicate by sequence number.
            if seq <= conn.last_sent_seq:
                continue

            if not conn.enqueue_raw(raw):
                slow_clients.append((conn, "Outbound queue full"))
                continue

            conn.last_sent_seq = seq
            qsize = conn.send_queue.qsize()
            if qsize > self.metrics.max_queue_depth_seen:
                self.metrics.max_queue_depth_seen = qsize

        elapsed_ms = (time.perf_counter() - start) * 1000
        self.metrics.last_server_dispatch_latency_ms = elapsed_ms

        for conn, reason in slow_clients:
            await self._disconnect_slow_client(conn, reason)

    async def handle_ball_committed(self, event: BallCommittedEvent) -> None:
        """Subscriber hook for Phase 3's post-commit `DeliveryEventBus`."""
        await self.broadcast_ball_doc(event.ball)

    async def broadcast_control_event(
        self, match_id: str, payload: dict[str, Any]
    ) -> None:
        """
        Broadcast a non-ball public control event (e.g. prediction_window_locked,
        prediction_window_opened, leaderboard_updated) without assigning a ball
        sequence number or advancing clients' `last_sent_seq`.
        """
        import json as _json

        if payload.get("type") == "ball":
            raise ValueError("Use broadcast_ball_doc for ball events.")
        raw = _json.dumps(payload, separators=(",", ":"))
        conns = list(self._connections.get(match_id, {}).values())
        for conn in conns:
            if not conn.closed and conn.mode == "live":
                conn.enqueue_raw(raw)

    async def reconcile_missed_publications(
        self, match_id: str, match_repo: MatchRepository
    ) -> int:
        """
        Recovery helper for persisted-but-unpublished deliveries: reads any
        committed balls with seq > last_broadcast_seq from MongoDB and publishes
        them in ascending order. Returns number of recovered deliveries.
        """
        last_pub = self._last_broadcast_seq[match_id]
        result = await match_repo.get_balls_since(match_id, last_pub)
        if result is None:
            return 0
        missed, _watermark = result
        for doc in missed:
            await self.broadcast_ball_doc(doc)
        if missed:
            self.metrics.reconciliation_recoveries += len(missed)
            logger.info(
                "Reconciled %d unpublished ball(s) for match=%s.",
                len(missed),
                match_id,
            )
        return len(missed)

    async def shutdown(self) -> None:
        all_conns: list[ClientConnection] = []
        for match_conns in self._connections.values():
            all_conns.extend(match_conns.values())
        for conn in all_conns:
            await self.unregister(conn)
