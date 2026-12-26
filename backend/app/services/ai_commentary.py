from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo import ASCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase

from app.models.match import BALLS_COLLECTION, get_player_map
from app.realtime.hub import WebSocketHub
from app.repositories.matches import MatchRepository
from app.services.ai_metrics import AIMetrics
from app.services.ai_provider import AIProvider, AIProviderUnavailableError
from app.services.events import BallCommittedEvent
from app.services.match_analytics import compute_match_intelligence

logger = logging.getLogger("krikbuzz.ai_commentary")

AI_JOBS_COLLECTION = "ai_jobs"
INNINGS_SUMMARIES_COLLECTION = "innings_summaries"
COMMENTARY_PROMPT_VERSION = "v1"
MAX_JOB_ATTEMPTS = 3
LEASE_SECONDS = 30.0

# Reject unsupported qualitative claims not present in ball facts.
FORBIDDEN_QUALITATIVE_TERMS: tuple[str, ...] = (
    "cover drive",
    "square cut",
    "pull shot",
    "hook shot",
    "yorker",
    "bouncer",
    "swing",
    "seam",
    "spin",
    "googly",
    "crowd",
    "stadium",
    "rain",
    "wind",
    "temperature",
    "mph",
    "km/h",
    "kph",
    "mid-off",
    "mid-on",
    "slip",
    "gully",
    "fine leg",
    "deep cover",
    "world record",
)

_NUMBER_RE = re.compile(r"\b\d+\b")


def build_ball_facts(ball_doc: dict[str, Any], match_doc: dict[str, Any]) -> dict[str, Any]:
    players = get_player_map(match_doc["teamA"], match_doc["teamB"])
    batter = players.get(ball_doc["batterId"], {"name": ball_doc["batterId"]})["name"]
    bowler = players.get(ball_doc["bowlerId"], {"name": ball_doc["bowlerId"]})["name"]
    legal_in_over = (int(ball_doc["legalBallsBefore"]) % 6) + (
        1 if ball_doc.get("isLegal") else 0
    )
    sa = ball_doc["scoreAfter"]
    return {
        "seq": int(ball_doc["seq"]),
        "cycleId": int(ball_doc["cycleId"]),
        "innings": int(ball_doc["innings"]),
        "delivery": f"{int(ball_doc['over']) + 1}.{legal_in_over}",
        "over": int(ball_doc["over"]) + 1,
        "ballInOver": legal_in_over,
        "batter": batter,
        "bowler": bowler,
        "batterRuns": int(ball_doc["runsOffBat"]),
        "extras": int(ball_doc["extraRuns"]),
        "extraType": ball_doc.get("extraType"),
        "totalRuns": int(ball_doc["totalRuns"]),
        "isLegal": bool(ball_doc["isLegal"]),
        "wicket": bool(ball_doc["isWicket"]),
        "dismissalType": ball_doc.get("dismissalType"),
        "scoreAfter": {
            "runs": int(sa["runs"]),
            "wickets": int(sa["wickets"]),
            "overs": sa["overs"],
        },
    }


def validate_generated_commentary(text: str, facts: dict[str, Any]) -> tuple[bool, str | None]:
    """
    Validate AI-generated commentary against verified ball facts.
    Note: checking numbers and forbidden terms catches common hallucinations,
    but does not claim universal semantic hallucination elimination.
    """
    cleaned = text.strip()
    if not cleaned or "\n" in cleaned or len(cleaned) > 180:
        return False, "Invalid length or multiline output."

    lowered = cleaned.lower()
    for term in FORBIDDEN_QUALITATIVE_TERMS:
        if term in lowered:
            return False, f"Unsupported qualitative term: {term}"

    allowed_numbers = {
        str(facts["seq"]),
        str(facts["innings"]),
        str(facts["over"]),
        str(facts["ballInOver"]),
        str(facts["batterRuns"]),
        str(facts["extras"]),
        str(facts["totalRuns"]),
        str(facts["scoreAfter"]["runs"]),
        str(facts["scoreAfter"]["wickets"]),
    }
    # Also allow over/ball components from overs string like "4.3"
    for part in str(facts["scoreAfter"]["overs"]).split("."):
        allowed_numbers.add(part)

    for num in _NUMBER_RE.findall(cleaned):
        if num not in allowed_numbers:
            return False, f"Unsupported number: {num}"

    return True, None


def build_fallback_commentary(facts: dict[str, Any]) -> str:
    batter = facts["batter"]
    bowler = facts["bowler"]
    sa = facts["scoreAfter"]
    if facts["wicket"]:
        dt = facts.get("dismissalType") or "out"
        return f"Wicket! {batter} ({dt}) off {bowler}, score {sa['runs']}/{sa['wickets']}."
    if facts["extraType"] == "wide":
        return f"Wide from {bowler}, {facts['extras']} extra run. Score {sa['runs']}/{sa['wickets']}."
    if facts["extraType"] == "noball":
        return f"No-ball from {bowler}, total {facts['totalRuns']} run(s). Score {sa['runs']}/{sa['wickets']}."
    if facts["batterRuns"] == 4:
        return f"Four runs added by {batter} off {bowler}. Score {sa['runs']}/{sa['wickets']}."
    if facts["batterRuns"] == 6:
        return f"Six runs hit by {batter} off {bowler}. Score {sa['runs']}/{sa['wickets']}."
    if facts["totalRuns"] == 0:
        return f"Dot ball from {bowler} to {batter}. Score {sa['runs']}/{sa['wickets']}."
    return f"{facts['totalRuns']} run(s) by {batter} off {bowler}. Score {sa['runs']}/{sa['wickets']}."


def build_fallback_innings_highlights(facts: dict[str, Any]) -> list[str]:
    h1 = (
        f"Innings {facts['innings']} ended at {facts['runs']}/{facts['wickets']} "
        f"in {facts['overs']} overs (RR {facts['runRate']:.2f})."
    )
    if facts.get("topScorer"):
        ts = facts["topScorer"]
        h2 = f"Top scorer: {ts['name']} with {ts['runs']} runs ({ts['balls']} balls)."
    else:
        h2 = f"Boundaries recorded: {facts['fours']} fours and {facts['sixes']} sixes."

    if facts.get("topOver"):
        to = facts["topOver"]
        h3 = f"Most productive over: Over {to['over']} with {to['runs']} runs."
    else:
        h3 = f"Extras totaled {facts['extrasTotal']} runs in the innings."
    return [h1, h2, h3]


class AIJobRepository:
    """Persistent MongoDB job store for commentary and innings summaries."""

    def __init__(self, db: AsyncDatabase) -> None:
        self._jobs = db[AI_JOBS_COLLECTION]
        self._balls = db[BALLS_COLLECTION]
        self._summaries = db[INNINGS_SUMMARIES_COLLECTION]

    async def ensure_indexes(self) -> None:
        await self._jobs.create_index(
            [("eventKey", ASCENDING)],
            name="uniq_ai_jobs_event_key",
            unique=True,
        )
        await self._jobs.create_index(
            [("status", ASCENDING), ("nextAttemptAt", ASCENDING)],
            name="idx_ai_jobs_status_next_attempt",
        )
        await self._summaries.create_index(
            [("matchId", ASCENDING), ("cycleId", ASCENDING), ("innings", ASCENDING)],
            name="uniq_innings_summaries_key",
            unique=True,
        )

    async def enqueue_commentary_job(
        self, *, match_id: str, cycle_id: int, ball_seq: int, facts: dict[str, Any]
    ) -> None:
        now = datetime.now(timezone.utc)
        event_key = f"commentary:{match_id}:{ball_seq}"
        await self._jobs.update_one(
            {"eventKey": event_key},
            {
                "$setOnInsert": {
                    "type": "ball_commentary",
                    "eventKey": event_key,
                    "matchId": match_id,
                    "cycleId": cycle_id,
                    "ballSeq": ball_seq,
                    "status": "pending",
                    "attempts": 0,
                    "maxAttempts": MAX_JOB_ATTEMPTS,
                    "nextAttemptAt": now,
                    "leaseUntil": None,
                    "claimId": None,
                    "promptVersion": COMMENTARY_PROMPT_VERSION,
                    "payload": facts,
                    "result": None,
                    "source": None,
                    "createdAt": now,
                    "completedAt": None,
                }
            },
            upsert=True,
        )

    async def enqueue_summary_job(
        self, *, match_id: str, cycle_id: int, innings: int, facts: dict[str, Any]
    ) -> None:
        now = datetime.now(timezone.utc)
        event_key = f"summary:{match_id}:{cycle_id}:{innings}"
        await self._jobs.update_one(
            {"eventKey": event_key},
            {
                "$setOnInsert": {
                    "type": "innings_summary",
                    "eventKey": event_key,
                    "matchId": match_id,
                    "cycleId": cycle_id,
                    "innings": innings,
                    "status": "pending",
                    "attempts": 0,
                    "maxAttempts": MAX_JOB_ATTEMPTS,
                    "nextAttemptAt": now,
                    "leaseUntil": None,
                    "claimId": None,
                    "promptVersion": COMMENTARY_PROMPT_VERSION,
                    "payload": facts,
                    "result": None,
                    "source": None,
                    "createdAt": now,
                    "completedAt": None,
                }
            },
            upsert=True,
        )

    async def recover_abandoned_jobs(self) -> int:
        now = datetime.now(timezone.utc)
        res = await self._jobs.update_many(
            {"status": "processing", "leaseUntil": {"$lt": now}},
            {"$set": {"status": "retry_pending", "leaseUntil": None, "claimId": None, "nextAttemptAt": now}},
        )
        return int(res.modified_count)

    async def claim_next_job(self) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc)
        claim_id = uuid.uuid4().hex[:12]
        return await self._jobs.find_one_and_update(
            {
                "status": {"$in": ["pending", "retry_pending"]},
                "nextAttemptAt": {"$lte": now},
            },
            {
                "$set": {
                    "status": "processing",
                    "claimId": claim_id,
                    "leaseUntil": now + timedelta(seconds=LEASE_SECONDS),
                },
                "$inc": {"attempts": 1},
            },
            sort=[("nextAttemptAt", ASCENDING), ("createdAt", ASCENDING)],
            return_document=ReturnDocument.AFTER,
        )

    async def mark_job_done(
        self, job_id: Any, claim_id: str, *, result: Any, source: str
    ) -> bool:
        now = datetime.now(timezone.utc)
        res = await self._jobs.update_one(
            {"_id": job_id, "claimId": claim_id},
            {
                "$set": {
                    "status": "generated",
                    "result": result,
                    "source": source,
                    "leaseUntil": None,
                    "completedAt": now,
                }
            },
        )
        return res.modified_count == 1

    async def mark_job_retry_or_failed(self, job: dict[str, Any], error_msg: str) -> None:
        attempts = int(job["attempts"])
        max_attempts = int(job.get("maxAttempts", MAX_JOB_ATTEMPTS))
        now = datetime.now(timezone.utc)
        if attempts >= max_attempts:
            await self._jobs.update_one(
                {"_id": job["_id"], "claimId": job["claimId"]},
                {
                    "$set": {
                        "status": "failed",
                        "lastError": error_msg,
                        "leaseUntil": None,
                    }
                },
            )
        else:
            backoff = min(30.0, 2.0 * attempts)
            await self._jobs.update_one(
                {"_id": job["_id"], "claimId": job["claimId"]},
                {
                    "$set": {
                        "status": "retry_pending",
                        "lastError": error_msg,
                        "leaseUntil": None,
                        "nextAttemptAt": now + timedelta(seconds=backoff),
                    }
                },
            )

    async def persist_ball_commentary(
        self, *, match_id: str, cycle_id: int, ball_seq: int, commentary: str, source: str
    ) -> None:
        now = datetime.now(timezone.utc)
        await self._balls.update_one(
            {"matchId": match_id, "cycleId": cycle_id, "seq": ball_seq},
            {
                "$set": {
                    "commentary": commentary,
                    "commentaryStatus": "generated" if source == "ai" else "fallback",
                    "commentarySource": source,
                    "commentaryGeneratedAt": now,
                }
            },
        )

    async def persist_innings_summary(
        self,
        *,
        match_id: str,
        cycle_id: int,
        innings: int,
        final_seq: int,
        highlights: list[str],
        source: str,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        await self._summaries.update_one(
            {"matchId": match_id, "cycleId": cycle_id, "innings": innings},
            {
                "$set": {
                    "matchId": match_id,
                    "cycleId": cycle_id,
                    "innings": innings,
                    "finalSeq": final_seq,
                    "highlights": highlights[:3],
                    "source": source,
                    "status": "generated" if source == "ai" else "fallback",
                    "generatedAt": now,
                }
            },
            upsert=True,
        )
        doc = await self._summaries.find_one(
            {"matchId": match_id, "cycleId": cycle_id, "innings": innings}
        )
        return doc or {}

    async def get_summaries(self, match_id: str, cycle_id: int) -> list[dict[str, Any]]:
        cursor = self._summaries.find(
            {"matchId": match_id, "cycleId": cycle_id}
        ).sort("innings", ASCENDING)
        return [doc async for doc in cursor]


class AICommentaryWorker:
    """
    Persistent background worker for AI ball commentary and innings summaries.
    Never blocks the cricket simulator or WebSocket ball delivery.
    """

    def __init__(
        self,
        *,
        job_repo: AIJobRepository,
        match_repo: MatchRepository,
        ai_provider: AIProvider,
        ws_hub: WebSocketHub | None = None,
        metrics: AIMetrics | None = None,
    ) -> None:
        self._job_repo = job_repo
        self._match_repo = match_repo
        self._ai_provider = ai_provider
        self._ws_hub = ws_hub
        self._metrics = metrics or AIMetrics()
        self._task: asyncio.Task[None] | None = None
        self._wakeup = asyncio.Event()

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        await self._job_repo.recover_abandoned_jobs()
        self._task = asyncio.create_task(self._run(), name="ai-commentary-worker")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        finally:
            self._task = None

    async def handle_ball_committed(self, event: BallCommittedEvent) -> None:
        match_doc = await self._match_repo.get_match(event.match_id)
        if match_doc is None:
            return
        facts = build_ball_facts(event.ball, match_doc)
        await self._job_repo.enqueue_commentary_job(
            match_id=event.match_id,
            cycle_id=event.cycle_id,
            ball_seq=event.seq,
            facts=facts,
        )
        if event.innings_completed:
            sa = event.ball["scoreAfter"]
            innings_balls = [
                b async for b in self._match_repo._balls.find(  # noqa: SLF001
                    {
                        "matchId": event.match_id,
                        "cycleId": event.cycle_id,
                        "innings": event.innings,
                    }
                )
            ]
            intel = compute_match_intelligence(match_doc, innings_balls)
            top_over = max(intel.runs_per_over, key=lambda o: o.runs, default=None)
            summary_facts = {
                "matchId": event.match_id,
                "cycleId": event.cycle_id,
                "innings": event.innings,
                "finalSeq": event.seq,
                "runs": int(sa["runs"]),
                "wickets": int(sa["wickets"]),
                "overs": sa["overs"],
                "runRate": float(sa["runRate"]),
                "fours": intel.boundaries.fours,
                "sixes": intel.boundaries.sixes,
                "extrasTotal": sum(int(b.get("extraRuns", 0)) for b in innings_balls),
                "topScorer": (
                    {
                        "name": intel.highest_scoring_batter.name,
                        "runs": intel.highest_scoring_batter.runs,
                        "balls": intel.highest_scoring_batter.balls,
                    }
                    if intel.highest_scoring_batter
                    else None
                ),
                "topOver": (
                    {"over": top_over.over + 1, "runs": top_over.runs}
                    if top_over
                    else None
                ),
            }
            await self._job_repo.enqueue_summary_job(
                match_id=event.match_id,
                cycle_id=event.cycle_id,
                innings=event.innings,
                facts=summary_facts,
            )
        self._wakeup.set()

    async def process_one_job(self) -> bool:
        job = await self._job_repo.claim_next_job()
        if job is None:
            return False

        job_type = job["type"]
        if job_type == "ball_commentary":
            await self._process_commentary(job)
        elif job_type == "innings_summary":
            await self._process_summary(job)
        return True

    async def _process_commentary(self, job: dict[str, Any]) -> None:
        facts = job["payload"]
        match_id = str(job["matchId"])
        cycle_id = int(job["cycleId"])
        ball_seq = int(job["ballSeq"])
        start = time.perf_counter()

        try:
            res = await self._ai_provider.generate_ball_commentary(facts)
            valid, reason = validate_generated_commentary(res.text, facts)
            if not valid:
                self._metrics.commentary_validation_failures += 1
                raise AIProviderUnavailableError(f"Validation rejected: {reason}")
            commentary = res.text.strip()
            source = "ai"
            self._metrics.commentary_generated += 1
            self._metrics.total_commentary_latency_ms += (time.perf_counter() - start) * 1000.0
            await self._job_repo.mark_job_done(
                job["_id"], job["claimId"], result=commentary, source="ai"
            )
        except AIProviderUnavailableError as exc:
            self._metrics.commentary_failed_attempts += 1
            self._metrics.commentary_fallback += 1
            if "timed out" in str(exc).lower():
                self._metrics.provider_timeouts += 1
            commentary = build_fallback_commentary(facts)
            source = "fallback"
            await self._job_repo.mark_job_retry_or_failed(job, str(exc))

        await self._job_repo.persist_ball_commentary(
            match_id=match_id,
            cycle_id=cycle_id,
            ball_seq=ball_seq,
            commentary=commentary,
            source=source,
        )
        if self._ws_hub is not None:
            await self._ws_hub.broadcast_control_event(
                match_id,
                {
                    "type": "commentary",
                    "matchId": match_id,
                    "cycleId": cycle_id,
                    "ballSeq": ball_seq,
                    "commentary": commentary,
                    "source": source,
                },
            )

    async def _process_summary(self, job: dict[str, Any]) -> None:
        facts = job["payload"]
        match_id = str(job["matchId"])
        cycle_id = int(job["cycleId"])
        innings = int(job["innings"])

        try:
            res = await self._ai_provider.generate_innings_summary(facts)
            highlights = [h.strip() for h in res.highlights if h.strip()][:3]
            if len(highlights) != 3:
                raise AIProviderUnavailableError("Summary did not return 3 highlights.")
            source = "ai"
            self._metrics.innings_summaries_generated += 1
            await self._job_repo.mark_job_done(
                job["_id"], job["claimId"], result=highlights, source="ai"
            )
        except AIProviderUnavailableError as exc:
            self._metrics.innings_summaries_fallback += 1
            highlights = build_fallback_innings_highlights(facts)
            source = "fallback"
            await self._job_repo.mark_job_retry_or_failed(job, str(exc))

        doc = await self._job_repo.persist_innings_summary(
            match_id=match_id,
            cycle_id=cycle_id,
            innings=innings,
            final_seq=int(facts["finalSeq"]),
            highlights=highlights,
            source=source,
        )
        if self._ws_hub is not None:
            gen_at = doc.get("generatedAt")
            await self._ws_hub.broadcast_control_event(
                match_id,
                {
                    "type": "innings_summary",
                    "matchId": match_id,
                    "cycleId": cycle_id,
                    "innings": innings,
                    "finalSeq": int(facts["finalSeq"]),
                    "highlights": highlights,
                    "source": source,
                    "generatedAt": gen_at.isoformat() if hasattr(gen_at, "isoformat") else gen_at,
                },
            )

    async def _run(self) -> None:
        while True:
            try:
                worked = await self.process_one_job()
                if not worked:
                    self._wakeup.clear()
                    try:
                        await asyncio.wait_for(self._wakeup.wait(), timeout=2.0)
                    except asyncio.TimeoutError:
                        pass
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Unexpected error in AI commentary worker.")
                await asyncio.sleep(1.0)
