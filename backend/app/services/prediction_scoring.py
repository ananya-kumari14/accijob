from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal

PredictionBucket = Literal["0-5", "6-10", "11+"]
PredictionStatus = Literal["pending", "settled", "void"]

VALID_BUCKETS: tuple[PredictionBucket, ...] = ("0-5", "6-10", "11+")
BUCKET_INDEX: dict[str, int] = {
    "0-5": 0,
    "6-10": 1,
    "11+": 2,
}

EXACT_MATCH_POINTS = 10
ADJACENT_BUCKET_POINTS = 3
MISS_POINTS = 0


def bucket_for_runs(total_runs: int) -> PredictionBucket:
    """Map authoritative total over runs (including extras) to its bucket."""
    if total_runs < 0:
        raise ValueError(f"Over runs cannot be negative: {total_runs}")
    if total_runs <= 5:
        return "0-5"
    if total_runs <= 10:
        return "6-10"
    return "11+"


def score_prediction(predicted_bucket: str, actual_runs: int) -> tuple[int, PredictionBucket]:
    """
    Deterministic bucket scoring (never uses an LLM):
    - Exact match (diff == 0): 10 points
    - Adjacent bucket (diff == 1): 3 points
    - Otherwise (diff == 2): 0 points
    """
    if predicted_bucket not in BUCKET_INDEX:
        raise ValueError(f"Invalid prediction bucket: {predicted_bucket}")
    actual_bucket = bucket_for_runs(actual_runs)
    diff = abs(BUCKET_INDEX[predicted_bucket] - BUCKET_INDEX[actual_bucket])
    if diff == 0:
        return EXACT_MATCH_POINTS, actual_bucket
    if diff == 1:
        return ADJACENT_BUCKET_POINTS, actual_bucket
    return MISS_POINTS, actual_bucket


def compute_current_streak(predictions: Iterable[dict[str, Any]]) -> int:
    """
    Compute the user's current consecutive exact-prediction streak in
    chronological `(cycleId, innings, over)` order (NOT settlement time).

    Rules:
    - Exact match (`status == "settled"` and `points == 10`): extends streak.
    - Non-exact settled prediction (`status == "settled"` and `points < 10`): resets streak to 0.
    - `void` and `pending` predictions: leave streak unchanged.
    """
    ordered = sorted(
        predictions,
        key=lambda p: (int(p["cycleId"]), int(p["innings"]), int(p["over"])),
    )
    streak = 0
    for pred in ordered:
        status = pred.get("status")
        if status != "settled":
            continue
        if int(pred.get("points", 0)) == EXACT_MATCH_POINTS:
            streak += 1
        else:
            streak = 0
    return streak
