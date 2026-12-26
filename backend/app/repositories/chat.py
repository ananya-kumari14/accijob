from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.match import BALLS_COLLECTION

CHAT_MESSAGES_COLLECTION = "chat_messages"


class ChatRepository:
    """
    Persistent repository for approved fan chat messages only.
    Rejected abusive messages are never stored in this collection.
    """

    def __init__(self, db: AsyncDatabase) -> None:
        self._col = db[CHAT_MESSAGES_COLLECTION]
        self._balls = db[BALLS_COLLECTION]

    async def ensure_indexes(self) -> None:
        # Match-specific chronological pagination & recent-history retrieval.
        await self._col.create_index(
            [("matchId", ASCENDING), ("createdAt", DESCENDING), ("_id", DESCENDING)],
            name="idx_chat_match_created_id",
        )
        # User-specific queries if needed.
        await self._col.create_index(
            [("userId", ASCENDING), ("createdAt", DESCENDING)],
            name="idx_chat_user_created",
        )
        # Optional client idempotency key deduplication scoped to (userId, matchId).
        await self._col.create_index(
            [("userId", ASCENDING), ("matchId", ASCENDING), ("idempotencyKey", ASCENDING)],
            name="uniq_chat_idempotency",
            unique=True,
            partialFilterExpression={"idempotencyKey": {"$type": "string"}},
        )

    async def find_by_idempotency_key(
        self, *, user_id: str, match_id: str, idempotency_key: str
    ) -> dict[str, Any] | None:
        return await self._col.find_one(
            {
                "userId": user_id,
                "matchId": match_id,
                "idempotencyKey": idempotency_key,
            }
        )

    async def resolve_ball_context(
        self, *, match_id: str, cycle_id: int, ball_seq: int
    ) -> dict[str, Any] | None:
        """
        Validate an optional referenced delivery on the backend and return
        server-authoritative context (never trusting client-sent scores).
        """
        ball = await self._balls.find_one(
            {"matchId": match_id, "cycleId": cycle_id, "seq": ball_seq}
        )
        if ball is None:
            return None

        if ball.get("isWicket"):
            label = "WICKET"
        elif ball.get("extraType") == "wide":
            label = "WD"
        elif ball.get("extraType") == "noball":
            label = "NB"
        elif int(ball.get("runsOffBat", 0)) == 6:
            label = "SIX"
        elif int(ball.get("runsOffBat", 0)) == 4:
            label = "FOUR"
        else:
            label = f"{int(ball.get('totalRuns', 0))} run(s)"

        legal_in_over = (int(ball["legalBallsBefore"]) % 6) + (
            1 if ball.get("isLegal") else 0
        )
        over_label = f"{int(ball['over'])}.{legal_in_over}"
        return {
            "seq": int(ball["seq"]),
            "innings": int(ball["innings"]),
            "overLabel": over_label,
            "label": label,
        }

    async def insert_approved_message(
        self,
        *,
        match_id: str,
        cycle_id: int,
        user_id: str,
        user_name: str,
        text: str,
        policy_version: str,
        ball_context: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """
        Insert a moderation-approved message. Returns `(doc, created)`.
        If an identical idempotency key already exists, returns `(existing, False)`.
        """
        now = datetime.now(timezone.utc)
        doc: dict[str, Any] = {
            "matchId": match_id,
            "cycleId": cycle_id,
            "userId": user_id,
            "userName": user_name,
            "text": text,
            "ballContext": ball_context,
            "moderationStatus": "approved",
            "moderationPolicyVersion": policy_version,
            "createdAt": now,
        }
        if idempotency_key is not None:
            doc["idempotencyKey"] = idempotency_key

        try:
            res = await self._col.insert_one(doc)
            doc["_id"] = res.inserted_id
            return doc, True
        except DuplicateKeyError:
            if idempotency_key is not None:
                existing = await self.find_by_idempotency_key(
                    user_id=user_id,
                    match_id=match_id,
                    idempotency_key=idempotency_key,
                )
                if existing is not None:
                    return existing, False
            raise

    async def list_messages(
        self,
        *,
        match_id: str,
        limit: int = 50,
        before_cursor: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """
        Cursor-based descending fetch returned in stable chronological ascending order.
        `before_cursor` is the ObjectId string of the oldest message currently loaded.
        """
        query: dict[str, Any] = {"matchId": match_id}
        if before_cursor:
            try:
                cursor_oid = ObjectId(before_cursor)
            except (InvalidId, TypeError) as exc:
                raise ValueError("Invalid pagination cursor.") from exc
            query["_id"] = {"$lt": cursor_oid}

        cursor = (
            self._col.find(query)
            .sort([("createdAt", DESCENDING), ("_id", DESCENDING)])
            .limit(limit + 1)
        )
        rows = [doc async for doc in cursor]
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = str(page[-1]["_id"]) if has_more and page else None
        page.reverse()  # Stable ascending chronological order for chat UI.
        return page, next_cursor
