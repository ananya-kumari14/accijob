from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models.match import get_player_map
from app.services.cricket_engine import calculate_run_rate, format_overs


def _iso(dt: Any) -> str | None:
    if isinstance(dt, datetime):
        return dt.isoformat()
    if isinstance(dt, str):
        return dt
    return None


def _player_summary(player_id: str, players: dict[str, Any], stat: dict[str, Any] | None = None) -> dict[str, Any]:
    info = players.get(player_id, {"id": player_id, "name": player_id, "shortName": player_id})
    data: dict[str, Any] = {
        "id": info["id"],
        "name": info["name"],
        "shortName": info["shortName"],
    }
    if stat is not None:
        data.update(stat)
    return data


def _build_chase_info(match_doc: dict[str, Any]) -> dict[str, Any] | None:
    if match_doc.get("innings") != 2 or match_doc.get("target") is None:
        return None
    target = int(match_doc["target"])
    runs = int(match_doc["runs"])
    max_legal = int(match_doc["maxOvers"]) * 6
    legal_balls = int(match_doc["legalBalls"])
    remaining_runs = max(0, target - runs)
    remaining_balls = max(0, max_legal - legal_balls)
    required_rr = calculate_run_rate(remaining_runs, remaining_balls) if remaining_balls > 0 else 0.0
    return {
        "target": target,
        "remainingRuns": remaining_runs,
        "remainingBalls": remaining_balls,
        "requiredRunRate": required_rr,
    }


def serialize_match_summary(match_doc: dict[str, Any]) -> dict[str, Any]:
    players = get_player_map(match_doc["teamA"], match_doc["teamB"])
    batting_stats = match_doc["playerStats"]["batting"]
    bowling_stats = match_doc["playerStats"]["bowling"]
    runs = int(match_doc["runs"])
    legal_balls = int(match_doc["legalBalls"])
    chase = _build_chase_info(match_doc)

    last_result = None
    if match_doc.get("lastResult"):
        lr = match_doc["lastResult"]
        last_result = {
            **lr,
            "completedAt": _iso(lr.get("completedAt")),
        }

    score: dict[str, Any] = {
        "runs": runs,
        "wickets": int(match_doc["wickets"]),
        "overs": format_overs(legal_balls),
        "legalBalls": legal_balls,
        "runRate": calculate_run_rate(runs, legal_balls),
    }

    summary: dict[str, Any] = {
        "id": match_doc["_id"],
        "cycleId": int(match_doc["cycleId"]),
        "status": match_doc["status"],
        "isSimulated": bool(match_doc.get("isSimulated", True)),
        "teamA": {"id": match_doc["teamA"]["id"], "name": match_doc["teamA"]["name"], "shortName": match_doc["teamA"]["shortName"]},
        "teamB": {"id": match_doc["teamB"]["id"], "name": match_doc["teamB"]["name"], "shortName": match_doc["teamB"]["shortName"]},
        "battingTeam": match_doc["battingTeam"],
        "bowlingTeam": match_doc["bowlingTeam"],
        "innings": int(match_doc["innings"]),
        "maxOvers": int(match_doc["maxOvers"]),
        "isFreeHit": bool(match_doc.get("isFreeHit", False)),
        "score": score,
        "lastSeq": int(match_doc["lastSeq"]),
        "striker": _player_summary(match_doc["strikerId"], players, batting_stats.get(match_doc["strikerId"])),
        "nonStriker": _player_summary(match_doc["nonStrikerId"], players, batting_stats.get(match_doc["nonStrikerId"])),
        "bowler": _player_summary(match_doc["bowlerId"], players, bowling_stats.get(match_doc["bowlerId"])),
        "lastResult": last_result,
        "updatedAt": _iso(match_doc.get("updatedAt")),
    }
    if chase is not None:
        summary["target"] = chase["target"]
        summary["chase"] = chase
    return summary


def serialize_ball(ball_doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(ball_doc["_id"]),
        "matchId": ball_doc["matchId"],
        "cycleId": int(ball_doc["cycleId"]),
        "seq": int(ball_doc["seq"]),
        "innings": int(ball_doc["innings"]),
        "over": int(ball_doc["over"]),
        "legalBallsBefore": int(ball_doc["legalBallsBefore"]),
        "batterId": ball_doc["batterId"],
        "bowlerId": ball_doc["bowlerId"],
        "runsOffBat": int(ball_doc["runsOffBat"]),
        "extraRuns": int(ball_doc["extraRuns"]),
        "extraType": ball_doc["extraType"],
        "totalRuns": int(ball_doc["totalRuns"]),
        "isLegal": bool(ball_doc["isLegal"]),
        "isWicket": bool(ball_doc["isWicket"]),
        "dismissalType": ball_doc["dismissalType"],
        "dismissedPlayerId": ball_doc["dismissedPlayerId"],
        "scoreAfter": ball_doc["scoreAfter"],
        "commentary": ball_doc["commentary"],
        "commentaryStatus": ball_doc["commentaryStatus"],
        "createdAt": _iso(ball_doc.get("createdAt")),
    }


def serialize_over(over_doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "matchId": over_doc["matchId"],
        "cycleId": int(over_doc["cycleId"]),
        "innings": int(over_doc["innings"]),
        "over": int(over_doc["over"]),
        "status": over_doc["status"],
        "legalBalls": int(over_doc["legalBalls"]),
        "totalRuns": int(over_doc["totalRuns"]),
        "firstSeq": over_doc.get("firstSeq"),
        "lastSeq": over_doc.get("lastSeq"),
        "version": int(over_doc.get("version", 0)),
        "settledAt": _iso(over_doc.get("settledAt")),
    }


def serialize_scorecard(
    match_doc: dict[str, Any],
    overs_docs: list[dict[str, Any]],
) -> dict[str, Any]:
    players = get_player_map(match_doc["teamA"], match_doc["teamB"])
    batting_stats = match_doc["playerStats"]["batting"]
    bowling_stats = match_doc["playerStats"]["bowling"]
    batting_team = match_doc["teamA"] if match_doc["teamA"]["id"] == match_doc["battingTeam"] else match_doc["teamB"]
    bowling_team = match_doc["teamA"] if match_doc["teamA"]["id"] == match_doc["bowlingTeam"] else match_doc["teamB"]

    batting_rows = []
    for player in batting_team["players"]:
        pid = player["id"]
        st = batting_stats[pid]
        if st["balls"] > 0 or st["runs"] > 0 or st["isOut"] or pid in (match_doc["strikerId"], match_doc["nonStrikerId"]):
            batting_rows.append(
                {
                    "id": pid,
                    "name": player["name"],
                    "shortName": player["shortName"],
                    "isStriker": pid == match_doc["strikerId"],
                    "isNonStriker": pid == match_doc["nonStrikerId"],
                    **st,
                }
            )

    bowling_rows = []
    for player in bowling_team["players"]:
        pid = player["id"]
        st = bowling_stats[pid]
        if st["legalBalls"] > 0 or st["runsConceded"] > 0 or pid == match_doc["bowlerId"]:
            bowling_rows.append(
                {
                    "id": pid,
                    "name": player["name"],
                    "shortName": player["shortName"],
                    "isCurrentBowler": pid == match_doc["bowlerId"],
                    **st,
                }
            )

    innings_scores = []
    for hist in match_doc.get("inningsHistory", []):
        innings_scores.append(
            {
                "innings": hist["innings"],
                "battingTeam": hist["battingTeam"],
                "runs": hist["runs"],
                "wickets": hist["wickets"],
                "overs": hist["overs"],
                "legalBalls": hist["legalBalls"],
                "runRate": hist["runRate"],
                "extras": hist["extras"],
            }
        )
    innings_scores.append(
        {
            "innings": int(match_doc["innings"]),
            "battingTeam": match_doc["battingTeam"],
            "runs": int(match_doc["runs"]),
            "wickets": int(match_doc["wickets"]),
            "overs": format_overs(int(match_doc["legalBalls"])),
            "legalBalls": int(match_doc["legalBalls"]),
            "runRate": calculate_run_rate(int(match_doc["runs"]), int(match_doc["legalBalls"])),
            "extras": match_doc["playerStats"]["extras"],
        }
    )

    last_result = None
    if match_doc.get("lastResult"):
        lr = match_doc["lastResult"]
        last_result = {**lr, "completedAt": _iso(lr.get("completedAt"))}

    return {
        "matchId": match_doc["_id"],
        "cycleId": int(match_doc["cycleId"]),
        "isSimulated": bool(match_doc.get("isSimulated", True)),
        "status": match_doc["status"],
        "innings": int(match_doc["innings"]),
        "maxOvers": int(match_doc["maxOvers"]),
        "teamA": {"id": match_doc["teamA"]["id"], "name": match_doc["teamA"]["name"], "shortName": match_doc["teamA"]["shortName"]},
        "teamB": {"id": match_doc["teamB"]["id"], "name": match_doc["teamB"]["name"], "shortName": match_doc["teamB"]["shortName"]},
        "battingTeam": match_doc["battingTeam"],
        "bowlingTeam": match_doc["bowlingTeam"],
        "inningsScores": innings_scores,
        "batting": batting_rows,
        "bowling": bowling_rows,
        "extras": match_doc["playerStats"]["extras"],
        "partnership": match_doc["playerStats"]["partnership"],
        "chase": _build_chase_info(match_doc),
        "overs": [serialize_over(o) for o in overs_docs],
        "lastResult": last_result,
        "lastSeq": int(match_doc["lastSeq"]),
        "updatedAt": _iso(match_doc.get("updatedAt")),
        "players": {
            pid: {"id": p["id"], "name": p["name"], "shortName": p["shortName"]}
            for pid, p in players.items()
        },
    }


class SimulateBallResponse(BaseModel):
    seq: int
    delivery: dict[str, Any]
    match: dict[str, Any]
