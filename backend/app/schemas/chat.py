from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_CHAT_LENGTH = 280
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_SPACE_RE = re.compile(r"\s+")
_REPEAT_CHAR_RE = re.compile(r"(.)\1{4,}")


def normalize_for_moderation(text: str) -> str:
    """
    Normalize untrusted message text for moderation without altering the
    user's visible message unnecessarily.
    """
    cleaned = _ZERO_WIDTH_RE.sub("", text)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    cleaned = _REPEAT_CHAR_RE.sub(r"\1\1\1", cleaned)
    return cleaned


class ChatCreateRequest(BaseModel):
    """
    Required contract for POST /api/matches/{id}/chat:
        {"text": "..."}
    Optional backward-compatible fields:
    - `ballSeq`: associate message with an actual committed delivery.
    - `idempotencyKey`: safe retry deduplication scoped to (userId, matchId).
    """

    model_config = ConfigDict(extra="ignore")

    text: str = Field(min_length=1, max_length=MAX_CHAT_LENGTH)
    ballSeq: int | None = Field(default=None, ge=1)
    idempotencyKey: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("text", mode="before")
    @classmethod
    def validate_and_trim_text(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        if _CONTROL_CHAR_RE.search(value):
            raise ValueError("Message contains invalid control characters.")
        # Strip zero-width characters from visible text only if entire message becomes empty.
        trimmed = value.strip()
        if not trimmed or not _ZERO_WIDTH_RE.sub("", trimmed).strip():
            raise ValueError("Message must not be empty or whitespace-only.")
        return trimmed


def serialize_chat_message(doc: dict[str, Any]) -> dict[str, Any]:
    created_at = doc.get("createdAt")
    return {
        "id": str(doc["_id"]),
        "matchId": doc["matchId"],
        "cycleId": int(doc["cycleId"]),
        "user": {
            "id": doc["userId"],
            "name": doc["userName"],
        },
        "text": doc["text"],
        "ballContext": doc.get("ballContext"),
        "createdAt": created_at.isoformat() if hasattr(created_at, "isoformat") else created_at,
    }
