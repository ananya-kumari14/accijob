from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("krikbuzz.redis")


class RedisEventDistributor:
    """
    Optional Phase 9E cross-instance Redis pub/sub adapter interface.

    In single-instance mode (`REDIS_URL` unset), this stays disabled with zero
    runtime dependency on `redis`. In a two-instance deployment (see
    `docker-compose.multi.yml`), enable with `REDIS_URL=redis://redis:6379/0`
    and install `redis[hiredis]`.

    IMPORTANT: Redis pub/sub is ephemeral and does NOT guarantee missed-event
    recovery. MongoDB remains the durable event history for `?since=<seq>` replay.
    """

    def __init__(self, redis_url: str | None = None, instance_id: str = "api-1") -> None:
        self.redis_url = redis_url
        self.instance_id = instance_id
        self.connected = False

    @property
    def enabled(self) -> bool:
        return bool(self.redis_url)

    def channel_for_match(self, match_id: str) -> str:
        return f"krikbuzz:match:{match_id}:events"

    def status_snapshot(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "connected": self.connected,
            "instanceId": self.instance_id,
        }
