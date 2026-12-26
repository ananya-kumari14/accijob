from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RealtimeMetrics:
    """
    Lightweight in-process observability metrics for WebSocket fan-out.
    Prepared for a future protected diagnostics endpoint (not exposed yet).
    """

    total_registrations: int = 0
    total_reconnections: int = 0
    total_replayed_deliveries: int = 0
    total_broadcast_events: int = 0
    broadcast_failures: int = 0
    slow_client_disconnections: int = 0
    reconciliation_recoveries: int = 0
    last_server_dispatch_latency_ms: float = 0.0
    max_queue_depth_seen: int = 0
    active_connections_per_match: dict[str, int] = field(
        default_factory=lambda: defaultdict(int)
    )
    current_committed_seq_per_match: dict[str, int] = field(
        default_factory=lambda: defaultdict(int)
    )

    @property
    def active_connections(self) -> int:
        return sum(self.active_connections_per_match.values())

    def snapshot(self) -> dict[str, Any]:
        return {
            "activeConnections": self.active_connections,
            "activeConnectionsPerMatch": dict(self.active_connections_per_match),
            "totalRegistrations": self.total_registrations,
            "totalReconnections": self.total_reconnections,
            "totalReplayedDeliveries": self.total_replayed_deliveries,
            "totalBroadcastEvents": self.total_broadcast_events,
            "broadcastFailures": self.broadcast_failures,
            "slowClientDisconnections": self.slow_client_disconnections,
            "reconciliationRecoveries": self.reconciliation_recoveries,
            "lastServerDispatchLatencyMs": round(self.last_server_dispatch_latency_ms, 3),
            "maxQueueDepthSeen": self.max_queue_depth_seen,
            "currentCommittedSeqPerMatch": dict(self.current_committed_seq_per_match),
        }
