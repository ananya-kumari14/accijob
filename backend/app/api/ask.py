from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.repositories.matches import MatchRepository
from app.services.ai_commentary import AIJobRepository
from app.services.match_qa import MatchQAService

router = APIRouter(prefix="/api/matches", tags=["ai"])


class AskQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str = Field(min_length=1, max_length=300)

    @field_validator("question", mode="before")
    @classmethod
    def clean_question(cls, value: Any) -> Any:
        if isinstance(value, str):
            trimmed = value.strip()
            if not trimmed:
                raise ValueError("Question must not be blank.")
            return trimmed
        return value


def get_qa_service(request: Request) -> MatchQAService:
    return request.app.state.match_qa_service


def get_ai_job_repo(request: Request) -> AIJobRepository:
    return request.app.state.ai_job_repo


def get_match_repo(request: Request) -> MatchRepository:
    return request.app.state.match_repo


@router.post("/{match_id}/ask")
async def ask_the_match(
    match_id: str,
    payload: AskQuestionRequest,
    qa_service: Annotated[MatchQAService, Depends(get_qa_service)],
) -> dict[str, Any]:
    """
    Required public endpoint: POST /api/matches/{id}/ask.
    Always returns an `answer` string derived from verified stored match data
    with backwards-compatible MatchLens evidence metadata.
    """
    result = await qa_service.answer_question(match_id, payload.question)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )
    return result


@router.get("/{match_id}/summaries")
async def get_innings_summaries(
    match_id: str,
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
    ai_job_repo: Annotated[AIJobRepository, Depends(get_ai_job_repo)],
) -> dict[str, Any]:
    """Public endpoint returning grounded 3-highlight innings summaries."""
    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )
    cycle_id = int(match_doc["cycleId"])
    docs = await ai_job_repo.get_summaries(match_id, cycle_id)
    summaries = []
    for d in docs:
        gen_at = d.get("generatedAt")
        summaries.append(
            {
                "matchId": d["matchId"],
                "cycleId": int(d["cycleId"]),
                "innings": int(d["innings"]),
                "finalSeq": int(d["finalSeq"]),
                "highlights": d["highlights"],
                "source": d["source"],
                "status": d["status"],
                "generatedAt": gen_at.isoformat() if hasattr(gen_at, "isoformat") else gen_at,
            }
        )
    return {"matchId": match_id, "cycleId": cycle_id, "summaries": summaries}
