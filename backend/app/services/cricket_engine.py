from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal

from app.models.match import (
    SIMULATED_TEAM_A,
    SIMULATED_TEAM_B,
    TeamInfo,
    get_player_map,
    get_team_by_id,
)

ExtraType = Literal["wide", "noball", "bye", "legbye"]
DismissalType = Literal["bowled", "caught", "lbw", "run_out"]
OverStatus = Literal["open", "locked", "completed", "void"]

BOWLER_CREDIT_DISMISSALS: frozenset[str] = frozenset({"bowled", "caught", "lbw"})
MAX_WICKETS = 10
MAX_OVERS_PER_BOWLER_T20 = 4


# Documented weighted outcome probabilities for realistic T20 simulation.
OUTCOME_WEIGHTS: list[tuple[str, float]] = [
    ("dot", 0.30),
    ("single", 0.32),
    ("two", 0.08),
    ("three", 0.015),
    ("four", 0.115),
    ("six", 0.055),
    ("wide", 0.03),
    ("noball", 0.015),
    ("bye", 0.01),
    ("legbye", 0.015),
    ("wicket", 0.045),
]

DISMISSAL_WEIGHTS: list[tuple[DismissalType, float]] = [
    ("caught", 0.55),
    ("bowled", 0.22),
    ("lbw", 0.13),
    ("run_out", 0.10),
]


@dataclass(frozen=True)
class DeliveryOutcome:
    runs_off_bat: int = 0
    extra_runs: int = 0
    extra_type: ExtraType | None = None
    is_legal: bool = True
    is_wicket: bool = False
    dismissal_type: DismissalType | None = None
    dismissed_role: Literal["striker", "non_striker"] = "striker"

    def validate(self, *, free_hit: bool = False) -> None:
        if self.runs_off_bat < 0 or self.runs_off_bat > 6:
            raise ValueError(f"Invalid runs_off_bat: {self.runs_off_bat}")
        if self.extra_runs < 0 or self.extra_runs > 5:
            raise ValueError(f"Invalid extra_runs: {self.extra_runs}")
        if self.extra_type == "wide":
            if self.is_legal:
                raise ValueError("Wide delivery cannot be legal.")
            if self.runs_off_bat != 0:
                raise ValueError("Wide delivery cannot have runs_off_bat.")
            if self.extra_runs < 1:
                raise ValueError("Wide delivery must award at least 1 extra run.")
            if self.is_wicket and self.dismissal_type != "run_out":
                raise ValueError("Only run_out is supported off a wide in this engine.")
        elif self.extra_type == "noball":
            if self.is_legal:
                raise ValueError("No-ball delivery cannot be legal.")
            if self.extra_runs < 1:
                raise ValueError("No-ball delivery must award at least 1 extra run.")
            if self.is_wicket and self.dismissal_type != "run_out":
                raise ValueError("Only run_out is supported off a no-ball.")
        elif self.extra_type in ("bye", "legbye"):
            if not self.is_legal:
                raise ValueError(f"{self.extra_type} delivery must be legal.")
            if self.runs_off_bat != 0:
                raise ValueError(f"{self.extra_type} delivery cannot have runs_off_bat.")
            if self.extra_runs < 1:
                raise ValueError(f"{self.extra_type} must award at least 1 extra run.")
        elif self.extra_type is None:
            if not self.is_legal:
                raise ValueError("Normal delivery must be legal.")
            if self.extra_runs != 0:
                raise ValueError("Normal delivery cannot have extra_runs.")
        else:
            raise ValueError(f"Unsupported extra_type: {self.extra_type}")

        if self.is_wicket:
            if self.dismissal_type not in ("bowled", "caught", "lbw", "run_out"):
                raise ValueError(f"Unsupported dismissal_type: {self.dismissal_type}")
            if free_hit and self.dismissal_type != "run_out":
                raise ValueError("Invalid dismissal on a free hit; only run_out is allowed.")
        elif self.dismissal_type is not None:
            raise ValueError("dismissal_type must be None when is_wicket is False.")


@dataclass
class OverUpdate:
    match_id: str
    cycle_id: int
    innings: int
    over: int
    status: OverStatus
    legal_balls_delta: int = 0
    total_runs_delta: int = 0
    first_seq: int | None = None
    last_seq: int | None = None
    is_new_open_over: bool = False


@dataclass
class TransitionResult:
    ball_doc: dict[str, Any]
    next_state: dict[str, Any]
    over_updates: list[OverUpdate]
    over_completed: bool
    innings_completed: bool
    cycle_completed: bool


def format_overs(legal_balls: int) -> str:
    if legal_balls < 0:
        raise ValueError("legal_balls cannot be negative.")
    return f"{legal_balls // 6}.{legal_balls % 6}"


def calculate_run_rate(runs: int, legal_balls: int) -> float:
    """Calculate run rate using legal deliveries only. Returns 0.0 before any legal ball."""
    if legal_balls <= 0:
        return 0.0
    return round((runs * 6) / legal_balls, 2)


def sample_delivery_outcome(rng: random.Random, *, free_hit: bool = False) -> DeliveryOutcome:
    """Sample a weighted realistic T20 delivery outcome."""
    labels = [w[0] for w in OUTCOME_WEIGHTS]
    weights = [w[1] for w in OUTCOME_WEIGHTS]
    choice = rng.choices(labels, weights=weights, k=1)[0]

    if choice == "dot":
        return DeliveryOutcome(runs_off_bat=0)
    if choice == "single":
        return DeliveryOutcome(runs_off_bat=1)
    if choice == "two":
        return DeliveryOutcome(runs_off_bat=2)
    if choice == "three":
        return DeliveryOutcome(runs_off_bat=3)
    if choice == "four":
        return DeliveryOutcome(runs_off_bat=4)
    if choice == "six":
        return DeliveryOutcome(runs_off_bat=6)
    if choice == "wide":
        return DeliveryOutcome(extra_runs=1, extra_type="wide", is_legal=False)
    if choice == "noball":
        bat_runs = rng.choices([0, 1, 4, 6], weights=[0.55, 0.25, 0.14, 0.06], k=1)[0]
        return DeliveryOutcome(
            runs_off_bat=bat_runs, extra_runs=1, extra_type="noball", is_legal=False
        )
    if choice == "bye":
        return DeliveryOutcome(extra_runs=rng.choices([1, 2], weights=[0.85, 0.15], k=1)[0], extra_type="bye")
    if choice == "legbye":
        return DeliveryOutcome(
            extra_runs=rng.choices([1, 2], weights=[0.85, 0.15], k=1)[0], extra_type="legbye"
        )

    # Wicket branch
    if free_hit:
        # On a free hit, only run_out is permitted; convert most wickets into singles/dots.
        if rng.random() < 0.15:
            return DeliveryOutcome(
                runs_off_bat=0,
                is_wicket=True,
                dismissal_type="run_out",
                dismissed_role="striker",
            )
        return DeliveryOutcome(runs_off_bat=1)

    d_labels = [d[0] for d in DISMISSAL_WEIGHTS]
    d_weights = [d[1] for d in DISMISSAL_WEIGHTS]
    dismissal = rng.choices(d_labels, weights=d_weights, k=1)[0]
    return DeliveryOutcome(
        runs_off_bat=0,
        is_wicket=True,
        dismissal_type=dismissal,
        dismissed_role="striker",
    )


def _empty_extras() -> dict[str, int]:
    return {"wides": 0, "noBalls": 0, "byes": 0, "legByes": 0, "total": 0}


def _empty_batter_stat() -> dict[str, Any]:
    return {
        "runs": 0,
        "balls": 0,
        "fours": 0,
        "sixes": 0,
        "strikeRate": 0.0,
        "isOut": False,
        "dismissal": None,
    }


def _empty_bowler_stat() -> dict[str, Any]:
    return {
        "legalBalls": 0,
        "overs": "0.0",
        "runsConceded": 0,
        "wickets": 0,
        "economy": 0.0,
    }


def _init_innings_stats(batting_team: TeamInfo, bowling_team: TeamInfo) -> dict[str, Any]:
    return {
        "batting": {p["id"]: _empty_batter_stat() for p in batting_team["players"]},
        "bowling": {p["id"]: _empty_bowler_stat() for p in bowling_team["players"]},
        "extras": _empty_extras(),
        "partnership": {"runs": 0, "legalBalls": 0},
    }


def _select_next_bowler(
    bowling_team: TeamInfo,
    bowling_stats: dict[str, dict[str, Any]],
    previous_bowler_id: str,
    max_overs: int,
) -> str:
    max_legal_per_bowler = min(MAX_OVERS_PER_BOWLER_T20, max_overs) * 6
    candidates = [
        p["id"]
        for p in bowling_team["players"]
        if p["canBowl"] and bowling_stats[p["id"]]["legalBalls"] < max_legal_per_bowler
    ]
    # Prefer someone different from the previous over's bowler.
    different = [pid for pid in candidates if pid != previous_bowler_id]
    if different:
        # Rotate fairly toward the bowler with fewer legal balls bowled so far.
        different.sort(key=lambda pid: (bowling_stats[pid]["legalBalls"], pid))
        return different[0]
    if candidates:
        return candidates[0]
    # Fallback should not happen with 6+ bowlers in a T20, but keeps engine safe.
    fallback = [p["id"] for p in bowling_team["players"] if p["id"] != previous_bowler_id]
    return fallback[0] if fallback else previous_bowler_id


def create_initial_match_state(
    *,
    match_id: str = "demo",
    cycle_id: int = 1,
    max_overs: int = 20,
    last_seq: int = 0,
    now: datetime | None = None,
) -> dict[str, Any]:
    timestamp = now or datetime.now(timezone.utc)
    team_a = copy.deepcopy(SIMULATED_TEAM_A)
    team_b = copy.deepcopy(SIMULATED_TEAM_B)
    bowlers = [p["id"] for p in team_b["players"] if p["canBowl"]]
    first_bowler = bowlers[0] if bowlers else team_b["players"][-1]["id"]

    return {
        "_id": match_id,
        "cycleId": cycle_id,
        "isSimulated": True,
        "teamA": team_a,
        "teamB": team_b,
        "battingTeam": team_a["id"],
        "bowlingTeam": team_b["id"],
        "innings": 1,
        "runs": 0,
        "wickets": 0,
        "legalBalls": 0,
        "lastSeq": last_seq,
        "maxOvers": max_overs,
        "target": None,
        "isFreeHit": False,
        "strikerId": team_a["players"][0]["id"],
        "nonStrikerId": team_a["players"][1]["id"],
        "nextBatterIndex": 2,
        "bowlerId": first_bowler,
        "playerStats": _init_innings_stats(team_a, team_b),
        "inningsHistory": [],
        "lastResult": None,
        "status": "live",
        "version": 1,
        "updatedAt": timestamp,
    }


def _build_template_commentary(
    *,
    outcome: DeliveryOutcome,
    batter_name: str,
    bowler_name: str,
    free_hit: bool,
) -> str:
    prefix = "[Free Hit] " if free_hit else ""
    if outcome.is_wicket:
        if outcome.dismissal_type == "run_out":
            return f"{prefix}WICKET! Run out! {batter_name} has to walk back."
        return f"{prefix}WICKET! {bowler_name} strikes — {batter_name} is {outcome.dismissal_type}."
    if outcome.extra_type == "wide":
        return f"Wide ball from {bowler_name}. {outcome.extra_runs} extra run."
    if outcome.extra_type == "noball":
        if outcome.runs_off_bat > 0:
            return f"No-ball from {bowler_name}! {batter_name} scores {outcome.runs_off_bat} off the bat plus 1 extra."
        return f"No-ball from {bowler_name}. Free hit coming up."
    if outcome.extra_type == "bye":
        return f"{prefix}Bye! {outcome.extra_runs} run(s) added to the team total."
    if outcome.extra_type == "legbye":
        return f"{prefix}Leg-bye! {outcome.extra_runs} run(s) added to the team total."
    if outcome.runs_off_bat == 0:
        return f"{prefix}{bowler_name} to {batter_name}, dot ball."
    if outcome.runs_off_bat == 4:
        return f"{prefix}FOUR! {batter_name} punches {bowler_name} to the boundary."
    if outcome.runs_off_bat == 6:
        return f"{prefix}SIX! {batter_name} launches {bowler_name} over the ropes."
    return f"{prefix}{bowler_name} to {batter_name}, {outcome.runs_off_bat} run(s)."


def _build_innings_summary(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "innings": state["innings"],
        "battingTeam": state["battingTeam"],
        "bowlingTeam": state["bowlingTeam"],
        "runs": state["runs"],
        "wickets": state["wickets"],
        "legalBalls": state["legalBalls"],
        "overs": format_overs(state["legalBalls"]),
        "runRate": calculate_run_rate(state["runs"], state["legalBalls"]),
        "extras": copy.deepcopy(state["playerStats"]["extras"]),
        "batting": copy.deepcopy(state["playerStats"]["batting"]),
        "bowling": copy.deepcopy(state["playerStats"]["bowling"]),
    }


def apply_delivery(
    current_state: dict[str, Any],
    outcome: DeliveryOutcome,
    *,
    seq: int,
    created_at: datetime | None = None,
) -> TransitionResult:
    """
    Pure, deterministic state transition for a single cricket delivery.

    Does not mutate `current_state`. Returns the immutable ball document
    (whose `scoreAfter` reflects the exact score before any innings/cycle reset),
    required `overs` lifecycle updates, and the next authoritative match snapshot.
    """
    timestamp = created_at or datetime.now(timezone.utc)
    state = copy.deepcopy(current_state)
    free_hit = bool(state.get("isFreeHit", False))
    outcome.validate(free_hit=free_hit)

    max_overs = int(state["maxOvers"])
    max_legal_balls = max_overs * 6
    if state["legalBalls"] >= max_legal_balls or state["wickets"] >= MAX_WICKETS:
        raise ValueError("Cannot apply delivery to an already completed innings.")

    match_id = state["_id"]
    cycle_id = int(state["cycleId"])
    innings = int(state["innings"])
    batting_team = get_team_by_id(state["battingTeam"], state["teamA"], state["teamB"])
    bowling_team = get_team_by_id(state["bowlingTeam"], state["teamA"], state["teamB"])
    players = get_player_map(state["teamA"], state["teamB"])

    legal_balls_before = int(state["legalBalls"])
    over_index = legal_balls_before // 6
    striker_id: str = state["strikerId"]
    non_striker_id: str = state["nonStrikerId"]
    bowler_id: str = state["bowlerId"]

    total_runs = outcome.runs_off_bat + outcome.extra_runs

    # 1. Update team totals
    state["runs"] += total_runs
    if outcome.is_legal:
        state["legalBalls"] += 1
    if outcome.is_wicket:
        state["wickets"] += 1

    # 2. Update batter & extras stats
    batting_stats = state["playerStats"]["batting"]
    bowling_stats = state["playerStats"]["bowling"]
    extras = state["playerStats"]["extras"]
    partnership = state["playerStats"]["partnership"]

    batter = batting_stats[striker_id]
    bowler = bowling_stats[bowler_id]

    if outcome.extra_type == "wide":
        extras["wides"] += outcome.extra_runs
        extras["total"] += outcome.extra_runs
        bowler["runsConceded"] += outcome.extra_runs
    elif outcome.extra_type == "noball":
        extras["noBalls"] += outcome.extra_runs
        extras["total"] += outcome.extra_runs
        # Standard convention: no-ball counts as a ball faced & runs off bat credit batter.
        batter["balls"] += 1
        batter["runs"] += outcome.runs_off_bat
        if outcome.runs_off_bat == 4:
            batter["fours"] += 1
        elif outcome.runs_off_bat == 6:
            batter["sixes"] += 1
        bowler["runsConceded"] += outcome.extra_runs + outcome.runs_off_bat
    elif outcome.extra_type == "bye":
        extras["byes"] += outcome.extra_runs
        extras["total"] += outcome.extra_runs
        batter["balls"] += 1
        # Byes are NOT credited against the bowler.
    elif outcome.extra_type == "legbye":
        extras["legByes"] += outcome.extra_runs
        extras["total"] += outcome.extra_runs
        batter["balls"] += 1
        # Leg-byes are NOT credited against the bowler.
    else:
        batter["balls"] += 1
        batter["runs"] += outcome.runs_off_bat
        if outcome.runs_off_bat == 4:
            batter["fours"] += 1
        elif outcome.runs_off_bat == 6:
            batter["sixes"] += 1
        bowler["runsConceded"] += outcome.runs_off_bat

    batter["strikeRate"] = (
        round((batter["runs"] * 100) / batter["balls"], 2) if batter["balls"] > 0 else 0.0
    )

    # 3. Update bowler legal deliveries, economy & wickets
    if outcome.is_legal:
        bowler["legalBalls"] += 1
        bowler["overs"] = format_overs(bowler["legalBalls"])
    bowler["economy"] = calculate_run_rate(bowler["runsConceded"], bowler["legalBalls"])

    dismissed_player_id: str | None = None
    if outcome.is_wicket:
        dismissed_player_id = (
            striker_id if outcome.dismissed_role == "striker" else non_striker_id
        )
        batting_stats[dismissed_player_id]["isOut"] = True
        batting_stats[dismissed_player_id]["dismissal"] = outcome.dismissal_type
        if outcome.dismissal_type in BOWLER_CREDIT_DISMISSALS:
            bowler["wickets"] += 1

    # 4. Partnership tracking (reset on wicket)
    partnership["runs"] += total_runs
    if outcome.is_legal:
        partnership["legalBalls"] += 1

    # 5. Build immutable ball document with exact scoreAfter BEFORE any transition reset
    score_after = {
        "cycleId": cycle_id,
        "innings": innings,
        "battingTeam": state["battingTeam"],
        "bowlingTeam": state["bowlingTeam"],
        "runs": state["runs"],
        "wickets": state["wickets"],
        "legalBalls": state["legalBalls"],
        "overs": format_overs(state["legalBalls"]),
        "runRate": calculate_run_rate(state["runs"], state["legalBalls"]),
        "target": state["target"],
    }

    commentary = _build_template_commentary(
        outcome=outcome,
        batter_name=players[striker_id]["shortName"],
        bowler_name=players[bowler_id]["shortName"],
        free_hit=free_hit,
    )

    ball_doc: dict[str, Any] = {
        "matchId": match_id,
        "cycleId": cycle_id,
        "seq": seq,
        "innings": innings,
        "over": over_index,
        "legalBallsBefore": legal_balls_before,
        "batterId": striker_id,
        "bowlerId": bowler_id,
        "runsOffBat": outcome.runs_off_bat,
        "extraRuns": outcome.extra_runs,
        "extraType": outcome.extra_type,
        "totalRuns": total_runs,
        "isLegal": outcome.is_legal,
        "isWicket": outcome.is_wicket,
        "dismissalType": outcome.dismissal_type,
        "dismissedPlayerId": dismissed_player_id,
        "scoreAfter": score_after,
        "commentary": commentary,
        "commentaryStatus": "template",
        "createdAt": timestamp,
    }

    # 6. Update free-hit flag
    if outcome.extra_type == "noball":
        state["isFreeHit"] = True
    elif outcome.is_legal:
        state["isFreeHit"] = False

    # 7. Check over / innings / match termination
    over_completed = outcome.is_legal and (state["legalBalls"] % 6 == 0)
    target = state["target"]
    chase_achieved = innings == 2 and target is not None and state["runs"] >= target
    innings_completed = (
        state["wickets"] >= MAX_WICKETS
        or state["legalBalls"] >= max_legal_balls
        or chase_achieved
    )

    over_updates: list[OverUpdate] = [
        OverUpdate(
            match_id=match_id,
            cycle_id=cycle_id,
            innings=innings,
            over=over_index,
            status=(
                "completed"
                if over_completed
                else ("void" if innings_completed else "locked")
            ),
            legal_balls_delta=1 if outcome.is_legal else 0,
            total_runs_delta=total_runs,
            first_seq=seq,
            last_seq=seq,
        )
    ]

    cycle_completed = False
    state["lastSeq"] = seq
    state["version"] = int(current_state["version"]) + 1
    state["updatedAt"] = timestamp

    if not innings_completed:
        # Bring in new batter on wicket
        if outcome.is_wicket:
            state["playerStats"]["partnership"] = {"runs": 0, "legalBalls": 0}
            next_idx = int(state["nextBatterIndex"])
            if next_idx < len(batting_team["players"]):
                incoming_id = batting_team["players"][next_idx]["id"]
                state["nextBatterIndex"] = next_idx + 1
                if dismissed_player_id == striker_id:
                    striker_id = incoming_id
                else:
                    non_striker_id = incoming_id

        # Strike rotation on odd runs (runs off bat, or bye/legbye extras)
        rotating_runs = (
            outcome.extra_runs
            if outcome.extra_type in ("bye", "legbye")
            else outcome.runs_off_bat
        )
        if rotating_runs % 2 == 1:
            striker_id, non_striker_id = non_striker_id, striker_id

        # End-of-over strike swap & bowler rotation
        if over_completed:
            striker_id, non_striker_id = non_striker_id, striker_id
            next_bowler_id = _select_next_bowler(
                bowling_team, bowling_stats, bowler_id, max_overs
            )
            state["bowlerId"] = next_bowler_id
            next_over = state["legalBalls"] // 6
            if next_over < max_overs:
                over_updates.append(
                    OverUpdate(
                        match_id=match_id,
                        cycle_id=cycle_id,
                        innings=innings,
                        over=next_over,
                        status="open",
                        is_new_open_over=True,
                    )
                )

        if striker_id == non_striker_id:
            raise ValueError("Invariant violated: strikerId equals nonStrikerId.")
        state["strikerId"] = striker_id
        state["nonStrikerId"] = non_striker_id
    else:
        summary = _build_innings_summary(state)
        if innings == 1:
            # Transition immediately to innings 2 (no artificial break).
            new_batting = bowling_team
            new_bowling = batting_team
            bowlers = [p["id"] for p in new_bowling["players"] if p["canBowl"]]
            first_bowler = bowlers[0] if bowlers else new_bowling["players"][-1]["id"]

            state["inningsHistory"].append(summary)
            state["target"] = state["runs"] + 1
            state["innings"] = 2
            state["battingTeam"] = new_batting["id"]
            state["bowlingTeam"] = new_bowling["id"]
            state["runs"] = 0
            state["wickets"] = 0
            state["legalBalls"] = 0
            state["isFreeHit"] = False
            state["strikerId"] = new_batting["players"][0]["id"]
            state["nonStrikerId"] = new_batting["players"][1]["id"]
            state["nextBatterIndex"] = 2
            state["bowlerId"] = first_bowler
            state["playerStats"] = _init_innings_stats(new_batting, new_bowling)
            state["status"] = "live"

            over_updates.append(
                OverUpdate(
                    match_id=match_id,
                    cycle_id=cycle_id,
                    innings=2,
                    over=0,
                    status="open",
                    is_new_open_over=True,
                )
            )
        else:
            # Second innings completed -> record result and start next cycle immediately.
            cycle_completed = True
            first_innings_runs = (
                state["inningsHistory"][0]["runs"] if state["inningsHistory"] else 0
            )
            first_team = (
                state["inningsHistory"][0]["battingTeam"]
                if state["inningsHistory"]
                else state["teamA"]["id"]
            )
            second_innings_runs = state["runs"]
            second_team = state["battingTeam"]

            if second_innings_runs > first_innings_runs:
                winner = second_team
                margin = f"{MAX_WICKETS - state['wickets']} wickets"
                result_text = f"{second_team} won by {margin}"
            elif second_innings_runs < first_innings_runs:
                winner = first_team
                margin = f"{first_innings_runs - second_innings_runs} runs"
                result_text = f"{first_team} won by {margin}"
            else:
                winner = "tie"
                result_text = "Match tied (no super over)"

            completed_result = {
                "cycleId": cycle_id,
                "winner": winner,
                "summary": result_text,
                "innings1": (
                    {
                        "battingTeam": state["inningsHistory"][0]["battingTeam"],
                        "runs": state["inningsHistory"][0]["runs"],
                        "wickets": state["inningsHistory"][0]["wickets"],
                        "overs": state["inningsHistory"][0]["overs"],
                    }
                    if state["inningsHistory"]
                    else None
                ),
                "innings2": {
                    "battingTeam": second_team,
                    "runs": second_innings_runs,
                    "wickets": state["wickets"],
                    "overs": format_overs(state["legalBalls"]),
                },
                "endedAtSeq": seq,
                "completedAt": timestamp,
            }

            fresh = create_initial_match_state(
                match_id=match_id,
                cycle_id=cycle_id + 1,
                max_overs=max_overs,
                last_seq=seq,
                now=timestamp,
            )
            fresh["version"] = state["version"]
            fresh["lastResult"] = completed_result
            state = fresh

            over_updates.append(
                OverUpdate(
                    match_id=match_id,
                    cycle_id=cycle_id + 1,
                    innings=1,
                    over=0,
                    status="open",
                    is_new_open_over=True,
                )
            )

    return TransitionResult(
        ball_doc=ball_doc,
        next_state=state,
        over_updates=over_updates,
        over_completed=over_completed,
        innings_completed=innings_completed,
        cycle_completed=cycle_completed,
    )
