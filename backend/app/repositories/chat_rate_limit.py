from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from pymongo import ASCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

CHAT_RATE_LIMITS_COLLECTION = "chat_rate_limits"


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    retry_after_seconds: int = 0
    remaining: int = 0


class MongoChatRateLimiter:
    """
    Concurrency-safe exact sliding-window rate limiter backed by MongoDB.

    Keyed by authenticated `user_id` globally across all matches so users
    cannot bypass the limit by switching match IDs or opening multiple tabs.

    Atomicity guarantee:
    Uses a single-document aggregation pipeline update (`find_one_and_update`)
    with WiredTiger document-level locking. Concurrent requests for the same
    user are strictly serialized at the database level — even across multiple
    backend workers!

    Boundary & cleanup:
    - Keeps only epoch-second float timestamps within `(now - window, now]`.
    - Array length is strictly bounded by `max_attempts`.
    - TTL index on `expiresAt` automatically cleans inactive documents.
    """

    def __init__(
        self,
        db: AsyncDatabase,
        *,
        max_attempts: int = 5,
        window_seconds: float = 10.0,
    ) -> None:
        self._col = db[CHAT_RATE_LIMITS_COLLECTION]
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds

    async def ensure_indexes(self) -> None:
        await self._col.create_index(
            [("expiresAt", ASCENDING)],
            name="ttl_chat_rate_limits_expires_at",
            expireAfterSeconds=0,
        )

    async def check_and_record(
        self, user_id: str, *, now_ts: float | None = None
    ) -> RateLimitResult:
        now = float(now_ts if now_ts is not None else time.time())
        cutoff = now - self.window_seconds
        expires_at = datetime.now(timezone.utc) + timedelta(
            seconds=self.window_seconds + 60.0
        )

        # Single atomic aggregation-pipeline update per user document.
        pipeline = [
            {
                "$set": {
                    "_active": {
                        "$filter": {
                            "input": {"$ifNull": ["$timestamps", []]},
                            "as": "ts",
                            "cond": {"$gt": ["$$ts", cutoff]},
                        }
                    }
                }
            },
            {
                "$set": {
                    "_allowed": {"$lt": [{"$size": "$_active"}, self.max_attempts]},
                    "timestamps": {
                        "$cond": [
                            {"$lt": [{"$size": "$_active"}, self.max_attempts]},
                            {"$concatArrays": ["$_active", [now]]},
                            "$_active",
                        ]
                    },
                    "lastAttemptAllowed": {
                        "$lt": [{"$size": "$_active"}, self.max_attempts]
                    },
                    "expiresAt": expires_at,
                }
            },
            {"$unset": ["_active", "_allowed"]},
        ]

        doc = await self._col.find_one_and_update(
            {"_id": user_id},
            pipeline,
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )

        timestamps: list[float] = doc.get("timestamps", [])
        allowed = bool(doc.get("lastAttemptAllowed", False))
        if allowed:
            return RateLimitResult(
                allowed=True,
                retry_after_seconds=0,
                remaining=max(0, self.max_attempts - len(timestamps)),
            )

        oldest = min(timestamps) if timestamps else now
        retry_after = max(1, math.ceil((oldest + self.window_seconds) - now))
        return RateLimitResult(
            allowed=False,
            retry_after_seconds=retry_after,
            remaining=0,
        )
