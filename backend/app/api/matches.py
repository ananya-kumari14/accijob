from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import require_admin
from app.repositories.matches import MatchNotFoundError, MatchRepository
from app.schemas.auth import UserPublic
from app.schemas.match import (
    SimulateBallResponse,
    serialize_ball,
    serialize_match_summary,
    serialize_scorecard,
)
from app.services.simulator import MatchSimulator

router = APIRouter(prefix="/api/matches", tags=["matches"])


def get_match_repo(request: Request) -> MatchRepository:
    repo: MatchRepository | None = getattr(request.app.state, "match_repo", None)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Match repository is not initialized.",
        )
    return repo


def get_simulator(request: Request) -> MatchSimulator:
    simulator: MatchSimulator | None = getattr(request.app.state, "simulator", None)
    if simulator is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Match simulator is not initialized.",
        )
    return simulator


@router.get("")
async def list_matches(
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
) -> dict[str, list[dict[str, Any]]]:
    """Publicly list available matches (always includes `demo`)."""
    docs = await match_repo.list_matches()
    return {"matches": [serialize_match_summary(doc) for doc in docs]}


@router.get("/{match_id}/balls")
async def get_match_balls(
    match_id: str,
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
    since: Annotated[int, Query(ge=0, description="Return deliveries strictly after this sequence.")] = 0,
) -> dict[str, list[dict[str, Any]]]:
    """
    Public replay endpoint returning every committed delivery with seq > since
    up to the watermark captured at request start, in ascending order.

    If `since` is greater than or equal to the current watermark (including a
    future cursor), returns `{"balls": []}`.
    """
    result = await match_repo.get_balls_since(match_id, since)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )
    balls, _watermark = result
    return {"balls": [serialize_ball(doc) for doc in balls]}


@router.get("/{match_id}/scorecard")
async def get_match_scorecard(
    match_id: str,
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
) -> dict[str, Any]:
    """Public detailed scorecard derived from persisted match state and overs."""
    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )
    overs_docs = await match_repo.get_overs_for_innings(
        match_id, int(match_doc["cycleId"]), int(match_doc["innings"])
    )
    return serialize_scorecard(match_doc, overs_docs)


@router.post("/{match_id}/simulate", response_model=SimulateBallResponse)
async def simulate_ball(
    match_id: str,
    _admin: Annotated[UserPublic, Depends(require_admin)],
    simulator: Annotated[MatchSimulator, Depends(get_simulator)],
) -> SimulateBallResponse:
    """
    Admin-only endpoint to generate exactly one delivery using the same
    serialized transactional match engine as the background simulator.
    """
    try:
        transition = await simulator.step_once(match_id)
    except MatchNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return SimulateBallResponse(
        seq=int(transition.ball_doc["seq"]),
        delivery=serialize_ball(transition.ball_doc),
        match=serialize_match_summary(transition.next_state),
    )
