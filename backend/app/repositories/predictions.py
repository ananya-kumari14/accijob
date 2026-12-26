from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from pymongo import ASCENDING, AsyncMongoClient
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.match import BALLS_COLLECTION, MATCHES_COLLECTION, OVERS_COLLECTION
from app.models.user import USERS_COLLECTION
from app.services.prediction_scoring import (
    EXACT_MATCH_POINTS,
    VALID_BUCKETS,
    compute_current_streak,
    score_prediction,
)

logger = logging.getLogger("krikbuzz.predictions")

PREDICTIONS_COLLECTION = "predictions"


class PredictionConflictError(Exception):
    """Raised on duplicate prediction or closed/locked prediction window."""


class PredictionValidationError(Exception):
    """Raised when innings/over is ineligible against authoritative match state."""


class PredictionRepository:
    """
    Transactional MongoDB repository for predictions, atomic over-window
    locking, idempotent settlement, community sentiment, and derived leaderboards.
    """

    def __init__(self, client: AsyncMongoClient, db: AsyncDatabase) -> None:
        self._client = client
        self._db = db
        self._matches = db[MATCHES_COLLECTION]
        self._balls = db[BALLS_COLLECTION]
        self._overs = db[OVERS_COLLECTION]
        self._predictions = db[PREDICTIONS_COLLECTION]
        self._users = db[USERS_COLLECTION]

    async def ensure_indexes(self) -> None:
        """Idempotently create all required prediction indexes."""
        # Prevents duplicate predictions even under concurrent multi-worker writes.
        await self._predictions.create_index(
            [
                ("userId", ASCENDING),
                ("matchId", ASCENDING),
                ("cycleId", ASCENDING),
                ("innings", ASCENDING),
                ("over", ASCENDING),
            ],
            name="uniq_predictions_user_match_cycle_innings_over",
            unique=True,
        )
        # Fast settlement lookup & community sentiment aggregation.
        await self._predictions.create_index(
            [
                ("matchId", ASCENDING),
                ("cycleId", ASCENDING),
                ("innings", ASCENDING),
                ("over", ASCENDING),
                ("status", ASCENDING),
            ],
            name="idx_predictions_settlement",
        )
        # Fast personal prediction history lookup.
        await self._predictions.create_index(
            [("userId", ASCENDING), ("matchId", ASCENDING), ("createdAt", -1)],
            name="idx_predictions_user_history",
        )
        # Fast derived leaderboard aggregation scoped by match & cycle.
        await self._predictions.create_index(
            [
                ("matchId", ASCENDING),
                ("cycleId", ASCENDING),
                ("status", ASCENDING),
                ("userId", ASCENDING),
            ],
            name="idx_predictions_leaderboard",
        )

    async def submit_prediction(
        self,
        *,
        user_id: str,
        match_id: str,
        innings: int,
        over: int,
        bucket: str,
    ) -> dict[str, Any]:
        """
        Atomically validate and insert a prediction inside a MongoDB transaction.

        Concurrency guarantee:
        Both prediction submission AND the simulator's first delivery of an over
        perform a conditional write on the SAME `overs` document:
        - Prediction: `find_one_and_update({..., status: "open"}, {$inc: {version: 1}})`
        - Simulator: updates `{..., status}` to `"locked"` and `$inc: {version: 1}`
        WiredTiger snapshot isolation serializes them strictly at the lock boundary.
        """

        async def _txn(session: AsyncClientSession) -> dict[str, Any]:
            match_doc = await self._matches.find_one({"_id": match_id}, session=session)
            if match_doc is None:
                raise PredictionValidationError(f"Match '{match_id}' not found.")

            active_cycle = int(match_doc["cycleId"])
            active_innings = int(match_doc["innings"])
            max_overs = int(match_doc["maxOvers"])
            current_over = int(match_doc["legalBalls"]) // 6

            if innings != active_innings:
                raise PredictionValidationError(
                    f"Predictions are only open for active innings {active_innings}."
                )
            if over < 0 or over >= max_overs:
                raise PredictionValidationError(
                    f"Over must be between 0 and {max_overs - 1} (0-based)."
                )
            if over < current_over:
                raise PredictionConflictError("This over has already completed.")
            if over > current_over:
                raise PredictionValidationError(
                    f"Predictions are only open for the current upcoming over ({current_over})."
                )

            # Shared-document atomic lock guard: contends directly with simulator over-start!
            over_doc = await self._overs.find_one_and_update(
                {
                    "matchId": match_id,
                    "cycleId": active_cycle,
                    "innings": innings,
                    "over": over,
                    "status": "open",
                },
                {"$inc": {"version": 1}},
                session=session,
            )
            if over_doc is None:
                raise PredictionConflictError(
                    f"Prediction window for over {over} is locked or closed."
                )

            now = datetime.now(timezone.utc)
            pred_doc: dict[str, Any] = {
                "userId": user_id,
                "matchId": match_id,
                "cycleId": active_cycle,
                "innings": innings,
                "over": over,
                "bucket": bucket,
                "status": "pending",
                "submittedAtSeq": int(match_doc["lastSeq"]),
                "actualRuns": None,
                "actualBucket": None,
                "points": 0,
                "createdAt": now,
                "settledAt": None,
            }
            try:
                res = await self._predictions.insert_one(pred_doc, session=session)
            except DuplicateKeyError as exc:
                raise PredictionConflictError(
                    "You have already submitted a prediction for this over."
                ) from exc

            pred_doc["_id"] = res.inserted_id
            return pred_doc

        async with self._client.start_session() as session:
            return await session.with_transaction(_txn)

    async def settle_over(
        self,
        *,
        match_id: str,
        cycle_id: int,
        innings: int,
        over: int,
        force_void: bool = False,
    ) -> int:
        """
        Idempotently settle (or void) all `pending` predictions for an over.
        Uses committed `balls` records to compute authoritative total runs
        (including all team extras: wides, no-balls, byes, leg-byes).
        Returns the number of predictions transitioned out of `pending`.
        """
        now = datetime.now(timezone.utc)
        over_filter = {
            "matchId": match_id,
            "cycleId": cycle_id,
            "innings": innings,
            "over": over,
        }
        pending_filter = {**over_filter, "status": "pending"}

        over_doc = await self._overs.find_one(over_filter)
        should_void = force_void or (over_doc is not None and over_doc.get("status") == "void")

        pending_preds = [doc async for doc in self._predictions.find(pending_filter)]
        settled_count = 0

        if should_void:
            for pred in pending_preds:
                res = await self._predictions.update_one(
                    {"_id": pred["_id"], "status": "pending"},
                    {
                        "$set": {
                            "status": "void",
                            "actualRuns": None,
                            "actualBucket": None,
                            "points": 0,
                            "settledAt": now,
                        }
                    },
                )
                settled_count += res.modified_count
        else:
            # Compute authoritative total runs from immutable `balls` collection.
            balls_cursor = self._balls.find(over_filter, {"totalRuns": 1})
            actual_runs = sum([int(b["totalRuns"]) async for b in balls_cursor])

            for pred in pending_preds:
                points, actual_bucket = score_prediction(pred["bucket"], actual_runs)
                res = await self._predictions.update_one(
                    {"_id": pred["_id"], "status": "pending"},
                    {
                        "$set": {
                            "status": "settled",
                            "actualRuns": actual_runs,
                            "actualBucket": actual_bucket,
                            "points": points,
                            "settledAt": now,
                        }
                    },
                )
                settled_count += res.modified_count

        await self._overs.update_one(
            over_filter,
            {"$set": {"settledAt": now}},
        )
        return settled_count

    async def recover_unsettled_overs(self, match_id: str) -> int:
        """
        Startup/recovery helper: finds completed or void overs with unsettled
        predictions (or missing `settledAt`) and settles/voids them idempotently.
        """
        total_recovered = 0
        cursor = self._overs.find(
            {
                "matchId": match_id,
                "status": {"$in": ["completed", "void"]},
                "settledAt": None,
            }
        )
        async for over_doc in cursor:
            total_recovered += await self.settle_over(
                match_id=match_id,
                cycle_id=int(over_doc["cycleId"]),
                innings=int(over_doc["innings"]),
                over=int(over_doc["over"]),
                force_void=(over_doc["status"] == "void"),
            )
        return total_recovered

    async def get_community_sentiment(
        self,
        *,
        match_id: str,
        cycle_id: int,
        innings: int,
        over: int,
    ) -> dict[str, Any]:
        """
        Return real aggregate bucket percentages for an over.
        Callers must only expose this once the over is locked/completed/void.
        """
        pipeline = [
            {
                "$match": {
                    "matchId": match_id,
                    "cycleId": cycle_id,
                    "innings": innings,
                    "over": over,
                }
            },
            {"$group": {"_id": "$bucket", "count": {"$sum": 1}}},
        ]
        counts = {b: 0 for b in VALID_BUCKETS}
        cursor = await self._predictions.aggregate(pipeline)
        async for row in cursor:
            if row["_id"] in counts:
                counts[row["_id"]] = int(row["count"])

        total = sum(counts.values())
        percentages = {
            b: round((counts[b] * 100.0) / total, 1) if total > 0 else 0.0
            for b in VALID_BUCKETS
        }
        return {
            "totalVotes": total,
            "counts": counts,
            "percentages": percentages,
        }

    async def get_user_predictions(
        self,
        *,
        user_id: str,
        match_id: str,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        cursor = (
            self._predictions.find({"userId": user_id, "matchId": match_id})
            .sort([("cycleId", -1), ("innings", -1), ("over", -1)])
            .limit(limit)
        )
        return [doc async for doc in cursor]

    async def get_user_streak(
        self,
        *,
        user_id: str,
        match_id: str,
        cycle_id: int | None = None,
    ) -> int:
        query: dict[str, Any] = {
            "userId": user_id,
            "matchId": match_id,
            "status": "settled",
        }
        if cycle_id is not None:
            query["cycleId"] = cycle_id
        cursor = self._predictions.find(
            query, {"cycleId": 1, "innings": 1, "over": 1, "status": 1, "points": 1}
        )
        preds = [doc async for doc in cursor]
        return compute_current_streak(preds)

    async def get_leaderboard(
        self,
        *,
        match_id: str,
        cycle_id: int | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """
        Single-aggregation derived leaderboard (zero N+1 queries!).
        Never exposes email, passwordHash, or private auth fields.

        Deterministic ordering:
        1. totalPoints descending
        2. correctPredictions descending
        3. userId ascending (stable tie-breaker)
        Tied users with identical (totalPoints, correctPredictions) share the
        same competition rank (1, 1, 3, ...).
        """
        match_filter: dict[str, Any] = {
            "matchId": match_id,
            "status": "settled",
        }
        if cycle_id is not None:
            match_filter["cycleId"] = cycle_id

        pipeline: list[dict[str, Any]] = [
            {"$match": match_filter},
            {
                "$group": {
                    "_id": "$userId",
                    "totalPoints": {"$sum": "$points"},
                    "settledCount": {"$sum": 1},
                    "correctCount": {
                        "$sum": {
                            "$cond": [{"$eq": ["$points", EXACT_MATCH_POINTS]}, 1, 0]
                        }
                    },
                    "history": {
                        "$push": {
                            "cycleId": "$cycleId",
                            "innings": "$innings",
                            "over": "$over",
                            "status": "$status",
                            "points": "$points",
                        }
                    },
                }
            },
            # Join display name ONLY from users collection (never email/passwordHash).
            {
                "$addFields": {
                    "userObjectId": {
                        "$convert": {
                            "input": "$_id",
                            "to": "objectId",
                            "onError": None,
                            "onNull": None,
                        }
                    }
                }
            },
            {
                "$lookup": {
                    "from": USERS_COLLECTION,
                    "localField": "userObjectId",
                    "foreignField": "_id",
                    "as": "userDoc",
                    "pipeline": [{"$project": {"_id": 0, "name": 1}}],
                }
            },
            {
                "$addFields": {
                    "displayName": {
                        "$ifNull": [{"$arrayElemAt": ["$userDoc.name", 0]}, "Fan"]
                    }
                }
            },
            {"$sort": {"totalPoints": -1, "correctCount": -1, "_id": 1}},
            {"$limit": limit},
            {"$project": {"userDoc": 0, "userObjectId": 0}},
        ]

        rows: list[dict[str, Any]] = []
        cursor = await self._predictions.aggregate(pipeline)
        async for doc in cursor:
            rows.append(doc)

        entries: list[dict[str, Any]] = []
        prev_key: tuple[int, int] | None = None
        current_rank = 0
        for idx, row in enumerate(rows, start=1):
            total_points = int(row["totalPoints"])
            correct_count = int(row["correctCount"])
            settled_count = int(row["settledCount"])
            key = (total_points, correct_count)
            if key != prev_key:
                current_rank = idx
                prev_key = key

            accuracy = (
                round((correct_count * 100.0) / settled_count, 1)
                if settled_count > 0
                else 0.0
            )
            streak = compute_current_streak(row.get("history", []))
            entries.append(
                {
                    "rank": current_rank,
                    "userId": str(row["_id"]),
                    "name": row["displayName"],
                    "totalPoints": total_points,
                    "settledPredictions": settled_count,
                    "correctPredictions": correct_count,
                    "accuracy": accuracy,
                    "streak": streak,
                }
            )
        return entries

    async def get_over_state(
        self,
        *,
        match_id: str,
        cycle_id: int,
        innings: int,
        over: int,
    ) -> dict[str, Any] | None:
        return await self._overs.find_one(
            {
                "matchId": match_id,
                "cycleId": cycle_id,
                "innings": innings,
                "over": over,
            }
        )
