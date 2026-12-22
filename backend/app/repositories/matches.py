from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from pymongo import ASCENDING, AsyncMongoClient
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.models.match import (
    BALLS_COLLECTION,
    JOBS_COLLECTION,
    MATCHES_COLLECTION,
    OVERS_COLLECTION,
)
from app.services.cricket_engine import (
    DeliveryOutcome,
    OverUpdate,
    TransitionResult,
    apply_delivery,
    create_initial_match_state,
)

logger = logging.getLogger(__name__)


class MatchNotFoundError(Exception):
    """Raised when a requested match ID does not exist."""


class ConcurrencyConflictError(Exception):
    """Raised when optimistic version check fails inside a transaction."""


class MatchRepository:
    """
    Asynchronous MongoDB repository for matches, immutable balls,
    over lifecycle documents, and the transactional outbox jobs table.
    """

    def __init__(self, client: AsyncMongoClient, db: AsyncDatabase) -> None:
        self._client = client
        self._db = db
        self._matches = db[MATCHES_COLLECTION]
        self._balls = db[BALLS_COLLECTION]
        self._overs = db[OVERS_COLLECTION]
        self._jobs = db[JOBS_COLLECTION]

    async def ensure_indexes(self) -> None:
        """Idempotently create all required Phase 3 indexes."""
        await self._balls.create_index(
            [("matchId", ASCENDING), ("seq", ASCENDING)],
            name="uniq_balls_match_seq",
            unique=True,
        )
        await self._balls.create_index(
            [
                ("matchId", ASCENDING),
                ("cycleId", ASCENDING),
                ("innings", ASCENDING),
                ("over", ASCENDING),
            ],
            name="idx_balls_match_cycle_innings_over",
        )
        await self._overs.create_index(
            [
                ("matchId", ASCENDING),
                ("cycleId", ASCENDING),
                ("innings", ASCENDING),
                ("over", ASCENDING),
            ],
            name="uniq_overs_match_cycle_innings_over",
            unique=True,
        )
        await self._jobs.create_index(
            [("eventKey", ASCENDING)],
            name="uniq_jobs_event_key",
            unique=True,
        )
        await self._jobs.create_index(
            [("status", ASCENDING), ("nextAttemptAt", ASCENDING)],
            name="idx_jobs_status_next_attempt",
        )

    async def ensure_match_initialized(
        self, match_id: str = "demo", max_overs: int = 20
    ) -> dict[str, Any]:
        """
        Restore an existing match snapshot if present; otherwise atomically
        create the initial match document and its opening `overs` record.
        Never overwrites or deletes existing match data.
        """
        existing = await self._matches.find_one({"_id": match_id})
        if existing is not None:
            return existing

        async def _init_txn(session: AsyncClientSession) -> dict[str, Any]:
            found = await self._matches.find_one({"_id": match_id}, session=session)
            if found is not None:
                return found

            now = datetime.now(timezone.utc)
            initial = create_initial_match_state(
                match_id=match_id,
                cycle_id=1,
                max_overs=max_overs,
                last_seq=0,
                now=now,
            )
            await self._matches.insert_one(initial, session=session)
            await self._overs.insert_one(
                {
                    "matchId": match_id,
                    "cycleId": 1,
                    "innings": 1,
                    "over": 0,
                    "status": "open",
                    "legalBalls": 0,
                    "totalRuns": 0,
                    "firstSeq": None,
                    "lastSeq": None,
                    "version": 0,
                    "settledAt": None,
                },
                session=session,
            )
            return initial

        async with self._client.start_session() as session:
            doc = await session.with_transaction(_init_txn)
        logger.info("Initialized match '%s' (max_overs=%d).", match_id, max_overs)
        return doc

    async def _apply_over_update(
        self, upd: OverUpdate, session: AsyncClientSession
    ) -> None:
        key = {
            "matchId": upd.match_id,
            "cycleId": upd.cycle_id,
            "innings": upd.innings,
            "over": upd.over,
        }
        if upd.is_new_open_over:
            await self._overs.update_one(
                key,
                {
                    "$setOnInsert": {
                        **key,
                        "status": "open",
                        "legalBalls": 0,
                        "totalRuns": 0,
                        "firstSeq": None,
                        "lastSeq": None,
                        "version": 0,
                        "settledAt": None,
                    }
                },
                upsert=True,
                session=session,
            )
            return

        # Delivery update on the current over: lock/complete/void atomically.
        existing = await self._overs.find_one(key, session=session)
        if existing is None:
            await self._overs.insert_one(
                {
                    **key,
                    "status": upd.status,
                    "legalBalls": upd.legal_balls_delta,
                    "totalRuns": upd.total_runs_delta,
                    "firstSeq": upd.first_seq,
                    "lastSeq": upd.last_seq,
                    "version": 1,
                    "settledAt": None,
                },
                session=session,
            )
        else:
            update_doc: dict[str, Any] = {
                "$set": {
                    "status": upd.status,
                    "lastSeq": upd.last_seq,
                },
                "$inc": {
                    "legalBalls": upd.legal_balls_delta,
                    "totalRuns": upd.total_runs_delta,
                    "version": 1,
                },
            }
            if existing.get("firstSeq") is None:
                update_doc["$set"]["firstSeq"] = upd.first_seq
            await self._overs.update_one(key, update_doc, session=session)

    async def enqueue_outbox_job(
        self,
        *,
        job_type: str,
        event_key: str,
        payload: dict[str, Any],
        session: AsyncClientSession | None = None,
    ) -> None:
        """
        Transactional event-outbox helper prepared for Phases 4 & 7.
        Idempotent via unique index on `eventKey`.
        """
        now = datetime.now(timezone.utc)
        await self._jobs.update_one(
            {"eventKey": event_key},
            {
                "$setOnInsert": {
                    "type": job_type,
                    "eventKey": event_key,
                    "payload": payload,
                    "status": "pending",
                    "attempts": 0,
                    "nextAttemptAt": now,
                    "leaseUntil": None,
                    "createdAt": now,
                }
            },
            upsert=True,
            session=session,
        )

    async def commit_next_ball(
        self,
        match_id: str,
        outcome_factory: Callable[[dict[str, Any]], DeliveryOutcome],
        *,
        outbox_enabled: bool = False,
        before_commit_hook: Callable[[AsyncClientSession], Any] | None = None,
    ) -> TransitionResult:
        """
        Atomically generate, persist, and advance match state for one delivery
        inside a MongoDB multi-document transaction.

        NOTE: `outcome_factory` must be pure and free of external side effects
        because `with_transaction` may retry on transient conflicts.
        `outbox_enabled` defaults to False in Phase 3 so unconsumed jobs do not
        accumulate before Phase 4/7 workers are enabled.
        """

        async def _txn(session: AsyncClientSession) -> TransitionResult:
            current = await self._matches.find_one({"_id": match_id}, session=session)
            if current is None:
                raise MatchNotFoundError(f"Match '{match_id}' not found.")

            next_seq = int(current["lastSeq"]) + 1
            current_version = int(current["version"])
            outcome = outcome_factory(current)
            now = datetime.now(timezone.utc)

            transition = apply_delivery(
                current,
                outcome,
                seq=next_seq,
                created_at=now,
            )

            # Insert immutable ball document (unique index enforces no duplicate seq).
            insert_res = await self._balls.insert_one(transition.ball_doc, session=session)
            transition.ball_doc["_id"] = insert_res.inserted_id

            # Update over lifecycle documents atomically.
            for over_upd in transition.over_updates:
                await self._apply_over_update(over_upd, session=session)

            # Optimistically update match snapshot using previous version.
            replace_fields = {k: v for k, v in transition.next_state.items() if k != "_id"}
            update_res = await self._matches.update_one(
                {"_id": match_id, "version": current_version},
                {"$set": replace_fields},
                session=session,
            )
            if update_res.matched_count != 1:
                raise ConcurrencyConflictError(
                    f"Version conflict updating match '{match_id}' (expected {current_version})."
                )

            if outbox_enabled:
                await self.enqueue_outbox_job(
                    job_type="ball.committed",
                    event_key=f"ball:{match_id}:{next_seq}",
                    payload={
                        "matchId": match_id,
                        "seq": next_seq,
                        "cycleId": transition.ball_doc["cycleId"],
                        "innings": transition.ball_doc["innings"],
                    },
                    session=session,
                )

            if before_commit_hook is not None:
                maybe_coro = before_commit_hook(session)
                if maybe_coro is not None:
                    await maybe_coro

            return transition

        async with self._client.start_session() as session:
            try:
                return await session.with_transaction(_txn)
            except PyMongoError:
                raise

    async def list_matches(self) -> list[dict[str, Any]]:
        cursor = self._matches.find({}).sort("_id", ASCENDING)
        return [doc async for doc in cursor]

    async def get_match(self, match_id: str) -> dict[str, Any] | None:
        return await self._matches.find_one({"_id": match_id})

    async def get_balls_since(
        self, match_id: str, since_seq: int
    ) -> tuple[list[dict[str, Any]], int] | None:
        """
        Capture the authoritative upper sequence watermark at request start and
        return every committed delivery with `since_seq < seq <= watermark`
        in ascending sequence order using the unique compound index.
        """
        match_doc = await self._matches.find_one({"_id": match_id}, {"lastSeq": 1})
        if match_doc is None:
            return None

        watermark = int(match_doc["lastSeq"])
        if since_seq >= watermark:
            return [], watermark

        cursor = self._balls.find(
            {"matchId": match_id, "seq": {"$gt": since_seq, "$lte": watermark}}
        ).sort("seq", ASCENDING)
        balls = [doc async for doc in cursor]
        return balls, watermark

    async def get_recent_balls(self, match_id: str, limit: int = 30) -> list[dict[str, Any]]:
        """Bounded recent-history read helper for initial frontend page load."""
        cursor = self._balls.find({"matchId": match_id}).sort("seq", -1).limit(limit)
        balls = [doc async for doc in cursor]
        balls.reverse()
        return balls

    async def get_overs_for_innings(
        self, match_id: str, cycle_id: int, innings: int
    ) -> list[dict[str, Any]]:
        cursor = self._overs.find(
            {"matchId": match_id, "cycleId": cycle_id, "innings": innings}
        ).sort("over", ASCENDING)
        return [doc async for doc in cursor]
