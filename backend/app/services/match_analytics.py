from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from app.models.match import get_player_map
from app.services.cricket_engine import calculate_run_rate, format_overs

# Explicit eligibility rule: a bowler must have bowled at least 6 legal
# deliveries (1 full over) to qualify as "most economical bowler".
MIN_LEGAL_BALLS_FOR_ECONOMY = 6


@dataclass(frozen=True)
class OverSummary:
    over: int
    runs: int
    wickets: int
    legal_balls: int
    is_completed: bool


@dataclass(frozen=True)
class BoundaryCount:
    fours: int
    sixes: int
    total: int
    runs_from_boundaries: int


@dataclass(frozen=True)
class TopBatter:
    player_id: str
    name: str
    short_name: str
    runs: int
    balls: int
    fours: int
    sixes: int
    strike_rate: float


@dataclass(frozen=True)
class EconomicalBowler:
    player_id: str
    name: str
    short_name: str
    legal_balls: int
    overs: str
    runs_conceded: int
    wickets: int
    economy: float


@dataclass(frozen=True)
class MatchIntelligence:
    runs_per_over: list[OverSummary]
    wickets_per_over: dict[int, int]
    partnership: dict[str, int]
    boundaries: BoundaryCount
    last_five_completed_overs: list[OverSummary]
    highest_scoring_batter: TopBatter | None
    most_economical_bowler: EconomicalBowler | None
    current_run_rate: float
    required_run_rate: float | None


def compute_over_summaries(balls: list[dict[str, Any]]) -> list[OverSummary]:
    """Aggregate runs, wickets, and legal deliveries per over in ascending order."""
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ball in balls:
        grouped[int(ball["over"])].append(ball)

    summaries: list[OverSummary] = []
    for over_idx in sorted(grouped.keys()):
        over_balls = grouped[over_idx]
        runs = sum(int(b["totalRuns"]) for b in over_balls)
        wickets = sum(1 for b in over_balls if b.get("isWicket"))
        legal_balls = sum(1 for b in over_balls if b.get("isLegal"))
        summaries.append(
            OverSummary(
                over=over_idx,
                runs=runs,
                wickets=wickets,
                legal_balls=legal_balls,
                is_completed=(legal_balls >= 6),
            )
        )
    return summaries


def compute_boundary_count(balls: list[dict[str, Any]]) -> BoundaryCount:
    """Count fours and sixes scored off the bat from persisted delivery records."""
    fours = sum(1 for b in balls if int(b.get("runsOffBat", 0)) == 4)
    sixes = sum(1 for b in balls if int(b.get("runsOffBat", 0)) == 6)
    return BoundaryCount(
        fours=fours,
        sixes=sixes,
        total=fours + sixes,
        runs_from_boundaries=(fours * 4) + (sixes * 6),
    )


def compute_last_five_completed_overs(
    over_summaries: list[OverSummary],
) -> list[OverSummary]:
    """Return up to the 5 most recent completed overs in ascending order."""
    completed = [o for o in over_summaries if o.is_completed]
    return completed[-5:]


def compute_highest_scoring_batter(
    match_doc: dict[str, Any],
) -> TopBatter | None:
    """Return the highest-scoring batter in the current innings, or None if no runs/balls."""
    players = get_player_map(match_doc["teamA"], match_doc["teamB"])
    batting_stats: dict[str, dict[str, Any]] = match_doc["playerStats"]["batting"]

    candidates = [
        (pid, st)
        for pid, st in batting_stats.items()
        if int(st.get("runs", 0)) > 0 or int(st.get("balls", 0)) > 0
    ]
    if not candidates:
        return None

    # Tie-breaker: higher runs, then fewer balls faced, then stable player_id.
    pid, st = sorted(
        candidates,
        key=lambda item: (
            -int(item[1].get("runs", 0)),
            int(item[1].get("balls", 0)),
            item[0],
        ),
    )[0]
    info = players.get(pid, {"name": pid, "shortName": pid})
    return TopBatter(
        player_id=pid,
        name=info["name"],
        short_name=info["shortName"],
        runs=int(st.get("runs", 0)),
        balls=int(st.get("balls", 0)),
        fours=int(st.get("fours", 0)),
        sixes=int(st.get("sixes", 0)),
        strike_rate=float(st.get("strikeRate", 0.0)),
    )


def compute_most_economical_bowler(
    match_doc: dict[str, Any],
    *,
    min_legal_balls: int = MIN_LEGAL_BALLS_FOR_ECONOMY,
) -> EconomicalBowler | None:
    """
    Return the most economical eligible bowler in the current innings.

    Eligibility rule: bowler must have bowled at least `min_legal_balls`
    (default: 6 legal balls = 1 full over). Returns None if nobody qualifies.
    """
    players = get_player_map(match_doc["teamA"], match_doc["teamB"])
    bowling_stats: dict[str, dict[str, Any]] = match_doc["playerStats"]["bowling"]

    eligible = [
        (pid, st)
        for pid, st in bowling_stats.items()
        if int(st.get("legalBalls", 0)) >= min_legal_balls
    ]
    if not eligible:
        return None

    def _sort_key(item: tuple[str, dict[str, Any]]) -> tuple[float, int, str]:
        pid, st = item
        econ = calculate_run_rate(
            int(st.get("runsConceded", 0)), int(st.get("legalBalls", 0))
        )
        # Lower economy wins; tie-breaker: more wickets, then stable player_id.
        return (econ, -int(st.get("wickets", 0)), pid)

    pid, st = sorted(eligible, key=_sort_key)[0]
    legal_balls = int(st.get("legalBalls", 0))
    runs_conceded = int(st.get("runsConceded", 0))
    info = players.get(pid, {"name": pid, "shortName": pid})
    return EconomicalBowler(
        player_id=pid,
        name=info["name"],
        short_name=info["shortName"],
        legal_balls=legal_balls,
        overs=format_overs(legal_balls),
        runs_conceded=runs_conceded,
        wickets=int(st.get("wickets", 0)),
        economy=calculate_run_rate(runs_conceded, legal_balls),
    )


def compute_match_intelligence(
    match_doc: dict[str, Any],
    innings_balls: list[dict[str, Any]],
) -> MatchIntelligence:
    """
    Compute deterministic match analytics purely from persisted match state
    and current-innings delivery documents. Never uses an LLM or fake values.
    """
    over_summaries = compute_over_summaries(innings_balls)
    wickets_per_over = {o.over: o.wickets for o in over_summaries}
    runs = int(match_doc["runs"])
    legal_balls = int(match_doc["legalBalls"])
    current_rr = calculate_run_rate(runs, legal_balls)

    required_rr: float | None = None
    if int(match_doc["innings"]) == 2 and match_doc.get("target") is not None:
        remaining_runs = max(0, int(match_doc["target"]) - runs)
        remaining_balls = max(0, int(match_doc["maxOvers"]) * 6 - legal_balls)
        required_rr = calculate_run_rate(remaining_runs, remaining_balls)

    partnership_raw = match_doc["playerStats"].get("partnership", {})
    partnership = {
        "runs": int(partnership_raw.get("runs", 0)),
        "legalBalls": int(partnership_raw.get("legalBalls", 0)),
    }

    return MatchIntelligence(
        runs_per_over=over_summaries,
        wickets_per_over=wickets_per_over,
        partnership=partnership,
        boundaries=compute_boundary_count(innings_balls),
        last_five_completed_overs=compute_last_five_completed_overs(over_summaries),
        highest_scoring_batter=compute_highest_scoring_batter(match_doc),
        most_economical_bowler=compute_most_economical_bowler(match_doc),
        current_run_rate=current_rr,
        required_run_rate=required_rr,
    )
