from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import get_current_user
from app.repositories.matches import MatchRepository
from app.repositories.predictions import (
    PredictionConflictError,
    PredictionRepository,
    PredictionValidationError,
)
from app.schemas.auth import UserPublic
from app.schemas.prediction import PredictionCreateRequest, serialize_prediction

router = APIRouter(prefix="/api/matches", tags=["predictions"])


def get_prediction_repo(request: Request) -> PredictionRepository:
    repo: PredictionRepository | None = getattr(request.app.state, "prediction_repo", None)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Prediction repository is not initialized.",
        )
    return repo


def get_match_repo(request: Request) -> MatchRepository:
    repo: MatchRepository | None = getattr(request.app.state, "match_repo", None)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Match repository is not initialized.",
        )
    return repo


@router.post("/{match_id}/predictions", status_code=status.HTTP_201_CREATED)
async def submit_prediction(
    match_id: str,
    payload: PredictionCreateRequest,
    current_user: Annotated[UserPublic, Depends(get_current_user)],
    prediction_repo: Annotated[PredictionRepository, Depends(get_prediction_repo)],
) -> dict[str, Any]:
    """
    Required endpoint: POST /api/matches/{id}/predictions.
    Derives user identity strictly from verified Bearer JWT.
    Uses a MongoDB transaction contending on the shared `overs` document.
    """
    try:
        doc = await prediction_repo.submit_prediction(
            user_id=current_user.id,
            match_id=match_id,
            innings=payload.innings,
            over=payload.over,
            bucket=payload.bucket,
        )
    except PredictionConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except PredictionValidationError as exc:
        msg = str(exc)
        code = status.HTTP_404_NOT_FOUND if "not found" in msg.lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg) from exc

    return {"prediction": serialize_prediction(doc)}


@router.get("/{match_id}/leaderboard")
async def get_leaderboard(
    match_id: str,
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
    prediction_repo: Annotated[PredictionRepository, Depends(get_prediction_repo)],
    scope: Annotated[Literal["cycle", "all"], Query()] = "cycle",
    cycle_id: Annotated[int | None, Query(alias="cycleId", ge=1)] = None,
) -> dict[str, Any]:
    """
    Required endpoint: GET /api/matches/{id}/leaderboard.
    Defaults to the current active match cycle; supports `?scope=all` or `?cycleId=<n>`.
    """
    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )

    effective_cycle: int | None
    if scope == "all":
        effective_cycle = None
    elif cycle_id is not None:
        effective_cycle = cycle_id
    else:
        effective_cycle = int(match_doc["cycleId"])

    entries = await prediction_repo.get_leaderboard(
        match_id=match_id,
        cycle_id=effective_cycle,
    )
    return {
        "matchId": match_id,
        "cycleId": effective_cycle,
        "scope": scope,
        "entries": entries,
    }


@router.get("/{match_id}/predictions/status")
async def get_prediction_status(
    match_id: str,
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
    prediction_repo: Annotated[PredictionRepository, Depends(get_prediction_repo)],
) -> dict[str, Any]:
    """
    Public prediction window status for the active over.
    Privacy rule: community sentiment percentages are ONLY exposed after
    the prediction window locks (`locked`, `completed`, or `void`).
    """
    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )

    cycle_id = int(match_doc["cycleId"])
    innings = int(match_doc["innings"])
    target_over = int(match_doc["legalBalls"]) // 6
    over_doc = await prediction_repo.get_over_state(
        match_id=match_id,
        cycle_id=cycle_id,
        innings=innings,
        over=target_over,
    )
    over_status = over_doc["status"] if over_doc else "locked"
    sentiment = None
    if over_status != "open":
        sentiment = await prediction_repo.get_community_sentiment(
            match_id=match_id,
            cycle_id=cycle_id,
            innings=innings,
            over=target_over,
        )

    return {
        "matchId": match_id,
        "cycleId": cycle_id,
        "innings": innings,
        "targetOver": target_over,
        "overNumberDisplay": target_over + 1,
        "overConvention": "zero_based",
        "status": over_status,
        "sentiment": sentiment,
    }


@router.get("/{match_id}/predictions/me")
async def get_my_predictions(
    match_id: str,
    current_user: Annotated[UserPublic, Depends(get_current_user)],
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
    prediction_repo: Annotated[PredictionRepository, Depends(get_prediction_repo)],
) -> dict[str, Any]:
    """
    Private authenticated endpoint returning ONLY the caller's own prediction
    history, current streak, and current-cycle rank.
    """
    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )

    cycle_id = int(match_doc["cycleId"])
    history_docs = await prediction_repo.get_user_predictions(
        user_id=current_user.id,
        match_id=match_id,
        limit=30,
    )
    streak = await prediction_repo.get_user_streak(
        user_id=current_user.id,
        match_id=match_id,
        cycle_id=cycle_id,
    )
    leaderboard = await prediction_repo.get_leaderboard(
        match_id=match_id,
        cycle_id=cycle_id,
        limit=200,
    )
    my_entry = next((e for e in leaderboard if e["userId"] == current_user.id), None)

    return {
        "matchId": match_id,
        "cycleId": cycle_id,
        "streak": streak,
        "myStanding": my_entry,
        "predictions": [serialize_prediction(d) for d in history_docs],
    }
