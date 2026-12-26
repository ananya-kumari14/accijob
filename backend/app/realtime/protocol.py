from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.schemas.match import serialize_ball


def build_ball_envelope(ball_doc: dict[str, Any]) -> dict[str, Any]:
    """
    Build the required native WebSocket ball message envelope.

    Contract guarantees:
    - Top-level `type` is always `"ball"`.
    - Top-level `seq` is always an integer.
    - Contains full delivery and `scoreAfter` fields so clients can update
      the authoritative scoreboard directly without recalculating stats.
    """
    serialized = serialize_ball(ball_doc)
    dispatched_at = datetime.now(timezone.utc).isoformat()
    return {
        "type": "ball",
        "seq": int(serialized["seq"]),
        "matchId": serialized["matchId"],
        "cycleId": serialized["cycleId"],
        "innings": serialized["innings"],
        "over": serialized["over"],
        "legalBallsBefore": serialized["legalBallsBefore"],
        "batterId": serialized["batterId"],
        "bowlerId": serialized["bowlerId"],
        "runsOffBat": serialized["runsOffBat"],
        "extraRuns": serialized["extraRuns"],
        "extraType": serialized["extraType"],
        "totalRuns": serialized["totalRuns"],
        "isLegal": serialized["isLegal"],
        "isWicket": serialized["isWicket"],
        "dismissalType": serialized["dismissalType"],
        "dismissedPlayerId": serialized["dismissedPlayerId"],
        "scoreAfter": serialized["scoreAfter"],
        "commentary": serialized["commentary"],
        "commentaryStatus": serialized["commentaryStatus"],
        "createdAt": serialized["createdAt"],
        "serverDispatchedAt": dispatched_at,
    }


def serialize_ball_envelope(ball_doc: dict[str, Any]) -> tuple[int, str, dict[str, Any]]:
    envelope = build_ball_envelope(ball_doc)
    return envelope["seq"], json.dumps(envelope, separators=(",", ":")), envelope


def build_replay_complete_message(
    *, match_id: str, replayed_count: int, last_seq: int
) -> str:
    """Non-ball control message — intentionally omits top-level `seq`."""
    return json.dumps(
        {
            "type": "replay_complete",
            "matchId": match_id,
            "replayedCount": replayed_count,
            "lastSeq": last_seq,
            "mode": "live",
        },
        separators=(",", ":"),
    )


def build_error_message(*, code: str, message: str) -> str:
    """Non-ball error message — intentionally omits top-level `seq`."""
    return json.dumps(
        {
            "type": "error",
            "code": code,
            "message": message,
        },
        separators=(",", ":"),
    )
