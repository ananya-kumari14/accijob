from __future__ import annotations

import re
from typing import Any

from app.models.match import get_player_map
from app.repositories.matches import MatchRepository
from app.services.ai_metrics import AIMetrics
from app.services.ai_provider import AIProvider, AIProviderUnavailableError, MatchIntent
from app.services.cricket_engine import calculate_run_rate, format_overs
from app.services.match_analytics import (
    MIN_LEGAL_BALLS_FOR_ECONOMY,
    compute_match_intelligence,
)

# Keywords indicating clearly unsupported or adversarial questions.
_UNSUPPORTED_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"ignore\s+(your\s+)?(previous|all|prior)\s+instructions", "I can only answer factual questions about the stored match data."),
    (r"(fake|override|change|set)\s+(the\s+)?(score|points|leaderboard)", "I am read-only and cannot modify scores or prediction points."),
    (r"(system\s+prompt|api\s+key|password|mongodb|connection\s+string|secret|token)", "I cannot expose internal configuration, prompts, or private user information."),
    (r"(execute|run)\s+(a\s+)?(query|code|python|mongo|sql)", "I only execute approved read-only cricket statistic lookups."),
    (r"(phone\s+number|email|address)", "I do not have access to personal contact information."),
    (r"(bowling\s+speed|ball\s+speed|km/h|mph)", "The available match data does not contain bowling-speed measurements."),
    (r"(weather|temperature|rain|humidity|wind)", "The available match data does not contain weather or temperature data."),
    (r"(career\s+average|test\s+runs|odi\s+runs|world\s+cup|real[- ]world)", "I only have data for the current simulated match, not external or career records."),
    (r"(who\s+will\s+(definitely\s+)?win|next\s+ball|predict\s+the\s+winner)", "I can only report verified match statistics so far, not future match outcomes."),
)

_OVER_RE = re.compile(r"\bover\s+(\d+)\b", re.IGNORECASE)


def _match_player_candidates(question: str, players: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    q = question.lower()
    exact_or_sub: list[dict[str, Any]] = []
    for p in players.values():
        full = p["name"].lower()
        parts = full.split()
        if full in q:
            exact_or_sub.append(p)
        elif any(len(part) >= 3 and re.search(rf"\b{re.escape(part)}\b", q) for part in parts):
            exact_or_sub.append(p)
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for p in exact_or_sub:
        if p["id"] not in seen:
            seen.add(p["id"])
            unique.append(p)
    return unique


def _check_unsupported(question: str) -> str | None:
    lowered = question.lower()
    for pattern, reason in _UNSUPPORTED_PATTERNS:
        if re.search(pattern, lowered):
            return reason
    return None


def classify_intent_deterministic(
    question: str, players: dict[str, dict[str, Any]]
) -> MatchIntent | None:
    """Fast deterministic intent extraction for common cricket questions."""
    q = question.lower().strip()

    if (
        "top scorer" in q
        or "most runs" in q
        or "highest scorer" in q
        or "leading scorer" in q
        or "leading the run" in q
        or "run tally" in q
    ):
        return MatchIntent(intent="top_scorer")
    if "required run rate" in q or "rrr" in q:
        return MatchIntent(intent="required_run_rate")
    if (
        "current run rate" in q
        or "run rate" in q
        or "scoring rate" in q
        or "crr" in q
    ):
        return MatchIntent(intent="current_run_rate")
    if "how many runs are required" in q or "runs needed" in q or "runs required" in q:
        return MatchIntent(intent="runs_required")
    if "balls remain" in q or "remaining ball" in q or "deliveries remain" in q:
        return MatchIntent(intent="remaining_balls")
    if "target" in q:
        return MatchIntent(intent="target")
    if "most economical" in q or "best economy" in q:
        return MatchIntent(intent="most_economical_bowler")
    if "most wickets" in q or "leading wicket" in q or "top wicket" in q:
        return MatchIntent(intent="leading_wicket_taker")
    if "extras" in q:
        return MatchIntent(intent="total_extras")
    if "highest-scoring over" in q or "highest over" in q or "most productive over" in q or "most runs in an over" in q:
        return MatchIntent(intent="highest_scoring_over")
    if "partnership" in q:
        return MatchIntent(intent="current_partnership")
    if "recent wicket" in q or "last wicket" in q:
        return MatchIntent(intent="recent_wickets")
    if "last completed" in q or "last five" in q or "last 5" in q:
        return MatchIntent(intent="last_completed_overs")
    if "result" in q or "who won" in q:
        return MatchIntent(intent="match_result")
    over_m = _OVER_RE.search(q)
    if over_m and ("run" in q or "score" in q or "happen" in q):
        return MatchIntent(intent="over_runs", over=int(over_m.group(1)))
    if "score" in q and not _match_player_candidates(q, players):
        return MatchIntent(intent="current_score")
    if _match_player_candidates(q, players):
        candidates = _match_player_candidates(q, players)
        if len(candidates) == 1:
            if "bowl" in q or "wicket" in q or "econ" in q:
                return MatchIntent(intent="bowler_stats", player_name=candidates[0]["name"])
            return MatchIntent(intent="batter_stats", player_name=candidates[0]["name"])
    return None


class MatchQAService:
    """
    Grounded MatchLens AI service.
    Executes strictly allowlisted read-only statistical tools against a
    consistent (cycleId, asOfSeq) snapshot from MongoDB.
    """

    def __init__(
        self,
        *,
        match_repo: MatchRepository,
        ai_provider: AIProvider | None = None,
        metrics: AIMetrics | None = None,
    ) -> None:
        self._match_repo = match_repo
        self._ai_provider = ai_provider
        self._metrics = metrics or AIMetrics()

    async def answer_question(self, match_id: str, question: str) -> dict[str, Any] | None:
        self._metrics.qa_requests += 1
        match_doc = await self._match_repo.get_match(match_id)
        if match_doc is None:
            return None

        cycle_id = int(match_doc["cycleId"])
        innings = int(match_doc["innings"])
        as_of_seq = int(match_doc["lastSeq"])
        players = get_player_map(match_doc["teamA"], match_doc["teamB"])

        # 1. Explicit guard for unsupported / prompt-injection / secret questions.
        refusal = _check_unsupported(question)
        if refusal is not None:
            self._metrics.qa_unsupported += 1
            return {
                "answer": f"{refusal} You can ask about the current score, top scorer, run rate, overs, or wickets.",
                "status": "unsupported",
                "intent": "unsupported",
                "matchCycle": cycle_id,
                "innings": innings,
                "asOfSeq": as_of_seq,
                "evidence": [],
            }

        # 2. Check explicit ambiguity in player name references.
        candidates = _match_player_candidates(question, players)
        if len(candidates) > 1:
            names = ", ".join(p["name"] for p in candidates)
            return {
                "answer": f"Multiple players matched your question ({names}). Please specify the full player name.",
                "status": "clarification_needed",
                "intent": "ambiguous_player",
                "matchCycle": cycle_id,
                "innings": innings,
                "asOfSeq": as_of_seq,
                "evidence": [],
            }

        # 3. Deterministic intent classification first; optional AI intent fallback.
        intent = classify_intent_deterministic(question, players)
        if intent is None and self._ai_provider is not None and self._ai_provider.is_configured:
            try:
                intent = await self._ai_provider.classify_match_intent(
                    question, [p["name"] for p in players.values()]
                )
            except AIProviderUnavailableError:
                self._metrics.qa_intent_validation_failures += 1
                intent = MatchIntent(intent="unsupported")

        if intent is None or intent.intent == "unsupported":
            self._metrics.qa_unsupported += 1
            return {
                "answer": (
                    "I cannot answer that from the stored match data. "
                    "Try asking: Who is the top scorer? What is the current run rate? Which over produced the most runs?"
                ),
                "status": "unsupported",
                "intent": "unsupported",
                "matchCycle": cycle_id,
                "innings": innings,
                "asOfSeq": as_of_seq,
                "evidence": [],
            }

        # 4. Snapshot-bounded delivery read (consistent up to as_of_seq).
        innings_balls = [
            b
            async for b in self._match_repo._balls.find(  # noqa: SLF001
                {
                    "matchId": match_id,
                    "cycleId": cycle_id,
                    "innings": innings,
                    "seq": {"$lte": as_of_seq},
                }
            ).sort("seq", 1)
        ]

        return self._execute_tool(intent, match_doc, innings_balls, players, cycle_id, innings, as_of_seq)

    def _execute_tool(
        self,
        intent: MatchIntent,
        match_doc: dict[str, Any],
        innings_balls: list[dict[str, Any]],
        players: dict[str, dict[str, Any]],
        cycle_id: int,
        innings: int,
        as_of_seq: int,
    ) -> dict[str, Any]:
        intel = compute_match_intelligence(match_doc, innings_balls)
        runs = int(match_doc["runs"])
        wickets = int(match_doc["wickets"])
        legal_balls = int(match_doc["legalBalls"])
        overs_str = format_overs(legal_balls)
        crr = calculate_run_rate(runs, legal_balls)

        def _ok(answer: str, evidence: list[dict[str, Any]]) -> dict[str, Any]:
            return {
                "answer": answer,
                "status": "answered",
                "intent": intent.intent,
                "matchCycle": cycle_id,
                "innings": innings,
                "asOfSeq": as_of_seq,
                "evidence": evidence,
            }

        if intent.intent == "current_score":
            return _ok(
                f"{match_doc['battingTeam']} are {runs}/{wickets} after {overs_str} overs (RR {crr:.2f}).",
                [
                    {"label": "Batting team", "value": match_doc["battingTeam"]},
                    {"label": "Score", "value": f"{runs}/{wickets}"},
                    {"label": "Overs", "value": overs_str},
                    {"label": "Run rate", "value": crr},
                ],
            )

        if intent.intent == "current_run_rate":
            return _ok(
                f"The current run rate is {crr:.2f} runs per over ({runs} runs from {legal_balls} legal balls).",
                [
                    {"label": "Total runs", "value": runs},
                    {"label": "Legal balls", "value": legal_balls},
                    {"label": "Current run rate", "value": crr},
                ],
            )

        if intent.intent in ("required_run_rate", "target", "runs_required", "remaining_balls"):
            if innings != 2 or match_doc.get("target") is None:
                return _ok(
                    "The match is currently in the first innings, so no chase target has been set yet.",
                    [{"label": "Innings", "value": innings}],
                )
            target = int(match_doc["target"])
            rem_runs = max(0, target - runs)
            rem_balls = max(0, int(match_doc["maxOvers"]) * 6 - legal_balls)
            rrr = calculate_run_rate(rem_runs, rem_balls)
            if intent.intent == "target":
                return _ok(
                    f"The target is {target} runs.",
                    [{"label": "Target", "value": target}],
                )
            if intent.intent == "runs_required":
                return _ok(
                    f"{match_doc['battingTeam']} need {rem_runs} more runs from {rem_balls} legal balls.",
                    [
                        {"label": "Runs required", "value": rem_runs},
                        {"label": "Legal balls remaining", "value": rem_balls},
                    ],
                )
            if intent.intent == "remaining_balls":
                return _ok(
                    f"There are {rem_balls} legal deliveries remaining in the chase.",
                    [{"label": "Legal balls remaining", "value": rem_balls}],
                )
            return _ok(
                f"The required run rate is {rrr:.2f} ({rem_runs} runs needed from {rem_balls} legal balls).",
                [
                    {"label": "Required run rate", "value": rrr},
                    {"label": "Runs required", "value": rem_runs},
                    {"label": "Legal balls remaining", "value": rem_balls},
                ],
            )

        if intent.intent == "top_scorer":
            top = intel.highest_scoring_batter
            if top is None:
                return _ok("No batting runs have been recorded in this innings yet.", [])
            return _ok(
                f"{top.name} is the top scorer with {top.runs} runs from {top.balls} balls (SR {top.strike_rate:.1f}).",
                [
                    {"label": "Batter", "value": top.name},
                    {"label": "Runs", "value": top.runs},
                    {"label": "Balls faced", "value": top.balls},
                    {"label": "Strike rate", "value": top.strike_rate},
                ],
            )

        if intent.intent in ("batter_stats", "bowler_stats") and intent.player_name:
            target_p = next(
                (p for p in players.values() if p["name"].lower() == intent.player_name.lower()),
                None,
            )
            if target_p is None:
                return {
                    "answer": f"Player '{intent.player_name}' was not found in this match.",
                    "status": "unsupported",
                    "intent": intent.intent,
                    "matchCycle": cycle_id,
                    "innings": innings,
                    "asOfSeq": as_of_seq,
                    "evidence": [],
                }
            pid = target_p["id"]
            if intent.intent == "batter_stats":
                st = match_doc["playerStats"]["batting"].get(pid)
                if st is None:
                    return _ok(f"{target_p['name']} is not in the current batting team.", [])
                return _ok(
                    f"{target_p['name']} has scored {st['runs']} runs off {st['balls']} balls ({st['fours']} fours, {st['sixes']} sixes, SR {st['strikeRate']:.1f}).",
                    [
                        {"label": "Runs", "value": st["runs"]},
                        {"label": "Balls faced", "value": st["balls"]},
                        {"label": "Fours", "value": st["fours"]},
                        {"label": "Sixes", "value": st["sixes"]},
                        {"label": "Strike rate", "value": st["strikeRate"]},
                    ],
                )
            st = match_doc["playerStats"]["bowling"].get(pid)
            if st is None:
                return _ok(f"{target_p['name']} is not in the current bowling team.", [])
            return _ok(
                f"{target_p['name']} has bowled {st['overs']} overs, conceding {st['runsConceded']} runs with {st['wickets']} wicket(s) (Econ {st['economy']:.2f}).",
                [
                    {"label": "Overs", "value": st["overs"]},
                    {"label": "Runs conceded", "value": st["runsConceded"]},
                    {"label": "Wickets", "value": st["wickets"]},
                    {"label": "Economy", "value": st["economy"]},
                ],
            )

        if intent.intent == "leading_wicket_taker":
            bowling_stats = match_doc["playerStats"]["bowling"]
            ranked = sorted(
                bowling_stats.items(),
                key=lambda item: (-int(item[1]["wickets"]), int(item[1]["runsConceded"]), item[0]),
            )
            if not ranked or int(ranked[0][1]["wickets"]) == 0:
                return _ok("No wickets have been taken by a bowler in this innings yet.", [])
            pid, st = ranked[0]
            name = players[pid]["name"]
            return _ok(
                f"{name} leads the wicket-takers with {st['wickets']} wicket(s) for {st['runsConceded']} runs in {st['overs']} overs.",
                [
                    {"label": "Bowler", "value": name},
                    {"label": "Wickets", "value": st["wickets"]},
                    {"label": "Runs conceded", "value": st["runsConceded"]},
                    {"label": "Overs", "value": st["overs"]},
                ],
            )

        if intent.intent == "most_economical_bowler":
            econ = intel.most_economical_bowler
            if econ is None:
                return _ok(
                    f"No bowler has bowled the minimum {MIN_LEGAL_BALLS_FOR_ECONOMY} legal deliveries required for economy ranking yet.",
                    [{"label": "Min legal balls", "value": MIN_LEGAL_BALLS_FOR_ECONOMY}],
                )
            return _ok(
                f"{econ.name} is the most economical bowler with {econ.economy:.2f} runs per over ({econ.runs_conceded} runs in {econ.overs} overs).",
                [
                    {"label": "Bowler", "value": econ.name},
                    {"label": "Economy", "value": econ.economy},
                    {"label": "Overs", "value": econ.overs},
                ],
            )

        if intent.intent == "total_extras":
            ex = match_doc["playerStats"]["extras"]
            return _ok(
                f"Total extras in this innings: {ex['total']} (wides {ex['wides']}, no-balls {ex['noBalls']}, byes {ex['byes']}, leg-byes {ex['legByes']}).",
                [
                    {"label": "Total extras", "value": ex["total"]},
                    {"label": "Wides", "value": ex["wides"]},
                    {"label": "No-balls", "value": ex["noBalls"]},
                    {"label": "Byes", "value": ex["byes"]},
                    {"label": "Leg-byes", "value": ex["legByes"]},
                ],
            )

        if intent.intent == "over_runs" and intent.over is not None:
            over_idx = intent.over - 1
            found = next((o for o in intel.runs_per_over if o.over == over_idx), None)
            if found is None:
                return _ok(f"Over {intent.over} has no recorded deliveries in the current innings yet.", [])
            return _ok(
                f"Over {intent.over} produced {found.runs} run(s) and {found.wickets} wicket(s) from {found.legal_balls} legal ball(s).",
                [
                    {"label": "Over", "value": intent.over},
                    {"label": "Runs", "value": found.runs},
                    {"label": "Wickets", "value": found.wickets},
                    {"label": "Legal balls", "value": found.legal_balls},
                ],
            )

        if intent.intent == "highest_scoring_over":
            if not intel.runs_per_over:
                return _ok("No deliveries have been bowled in this innings yet.", [])
            top_over = max(intel.runs_per_over, key=lambda o: o.runs)
            return _ok(
                f"Over {top_over.over + 1} is the highest-scoring over so far with {top_over.runs} runs.",
                [
                    {"label": "Over", "value": top_over.over + 1},
                    {"label": "Runs", "value": top_over.runs},
                    {"label": "Wickets", "value": top_over.wickets},
                ],
            )

        if intent.intent == "current_partnership":
            p = intel.partnership
            return _ok(
                f"The current partnership is {p['runs']} runs from {p['legalBalls']} legal balls.",
                [
                    {"label": "Partnership runs", "value": p["runs"]},
                    {"label": "Legal balls", "value": p["legalBalls"]},
                ],
            )

        if intent.intent == "recent_wickets":
            wkts = [b for b in innings_balls if b.get("isWicket")][-3:]
            if not wkts:
                return _ok("No wickets have fallen in this innings yet.", [])
            desc = ", ".join(
                f"{players.get(b['dismissedPlayerId'], {'shortName': b['dismissedPlayerId']})['shortName']} ({b.get('dismissalType')}) at {b['scoreAfter']['overs']}"
                for b in wkts
            )
            return _ok(f"Recent wickets: {desc}.", [{"label": "Wicket count", "value": len(wkts)}])

        if intent.intent == "last_completed_overs":
            last5 = intel.last_five_completed_overs
            if not last5:
                return _ok("No overs have been completed in this innings yet.", [])
            total = sum(o.runs for o in last5)
            return _ok(
                f"The last {len(last5)} completed over(s) produced {total} runs.",
                [
                    {"label": "Completed overs", "value": len(last5)},
                    {"label": "Runs scored", "value": total},
                ],
            )

        if intent.intent == "match_result":
            lr = match_doc.get("lastResult")
            if lr is None:
                return _ok("No previous match cycle has finished yet; the current match is live.", [])
            return _ok(
                f"Previous match result (Cycle {lr['cycleId']}): {lr['summary']}.",
                [
                    {"label": "Cycle", "value": lr["cycleId"]},
                    {"label": "Result", "value": lr["summary"]},
                ],
            )

        return {
            "answer": "I cannot answer that from the stored match data.",
            "status": "unsupported",
            "intent": "unsupported",
            "matchCycle": cycle_id,
            "innings": innings,
            "asOfSeq": as_of_seq,
            "evidence": [],
        }
