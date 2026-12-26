from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.prediction_scoring import VALID_BUCKETS, PredictionBucket


class PredictionCreateRequest(BaseModel):
    """
    Mandatory request contract for POST /api/matches/{id}/predictions.

    Note: `over` is **zero-based** (`0` = 1st over, `19` = 20th over in a T20),
    matching the cricket engine and `balls.over` / `overs.over`.
    """

    model_config = ConfigDict(extra="ignore")

    innings: Literal[1, 2]
    over: int = Field(ge=0, le=49)
    bucket: PredictionBucket

    @field_validator("bucket", mode="before")
    @classmethod
    def validate_bucket(cls, value: Any) -> Any:
        if value not in VALID_BUCKETS:
            raise ValueError('bucket must be one of "0-5", "6-10", or "11+".')
        return value


def serialize_prediction(doc: dict[str, Any]) -> dict[str, Any]:
    created_at = doc.get("createdAt")
    settled_at = doc.get("settledAt")
    return {
        "id": str(doc["_id"]),
        "userId": doc["userId"],
        "matchId": doc["matchId"],
        "cycleId": int(doc["cycleId"]),
        "innings": int(doc["innings"]),
        "over": int(doc["over"]),
        "bucket": doc["bucket"],
        "status": doc["status"],
        "submittedAtSeq": int(doc.get("submittedAtSeq", 0)),
        "actualRuns": doc.get("actualRuns"),
        "actualBucket": doc.get("actualBucket"),
        "points": int(doc.get("points", 0)),
        "createdAt": created_at.isoformat() if hasattr(created_at, "isoformat") else created_at,
        "settledAt": settled_at.isoformat() if hasattr(settled_at, "isoformat") else settled_at,
    }
