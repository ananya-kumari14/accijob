from __future__ import annotations

import logging
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.realtime.hub import WebSocketHub
from app.repositories.chat import ChatRepository
from app.repositories.chat_rate_limit import MongoChatRateLimiter
from app.repositories.matches import MatchRepository
from app.schemas.auth import UserPublic
from app.schemas.chat import (
    ChatCreateRequest,
    normalize_for_moderation,
    serialize_chat_message,
)
from app.services.ai_provider import AIProvider, AIProviderUnavailableError
from app.services.chat_metrics import ChatMetrics

logger = logging.getLogger("krikbuzz.chat")

router = APIRouter(prefix="/api/matches", tags=["chat"])

BLOCKED_USER_MESSAGE = (
    "Keep the rivalry about cricket. Please edit your message and try again."
)


def get_chat_repo(request: Request) -> ChatRepository:
    return request.app.state.chat_repo


def get_chat_rate_limiter(request: Request) -> MongoChatRateLimiter:
    return request.app.state.chat_rate_limiter


def get_ai_provider(request: Request) -> AIProvider:
    return request.app.state.ai_provider


def get_chat_metrics(request: Request) -> ChatMetrics:
    return request.app.state.chat_metrics


def get_match_repo(request: Request) -> MatchRepository:
    return request.app.state.match_repo


@router.get("/{match_id}/chat")
async def get_chat_history(
    match_id: str,
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
    chat_repo: Annotated[ChatRepository, Depends(get_chat_repo)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """
    Public bounded cursor-paginated chat history (approved messages only).
    Independent of the ball replay sequence.
    """
    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )

    try:
        docs, next_cursor = await chat_repo.list_messages(
            match_id=match_id,
            limit=limit,
            before_cursor=before,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return {
        "messages": [serialize_chat_message(d) for d in docs],
        "nextCursor": next_cursor,
    }


@router.post("/{match_id}/chat", status_code=status.HTTP_201_CREATED)
async def post_chat_message(
    request: Request,
    match_id: str,
    payload: ChatCreateRequest,
    current_user: Annotated[UserPublic, Depends(get_current_user)],
    match_repo: Annotated[MatchRepository, Depends(get_match_repo)],
    chat_repo: Annotated[ChatRepository, Depends(get_chat_repo)],
    rate_limiter: Annotated[MongoChatRateLimiter, Depends(get_chat_rate_limiter)],
    ai_provider: Annotated[AIProvider, Depends(get_ai_provider)],
    metrics: Annotated[ChatMetrics, Depends(get_chat_metrics)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """
    Required endpoint: POST /api/matches/{id}/chat.

    Order of checks:
    1. Bearer authentication & Pydantic validation (never charged against rate limit).
    2. Match existence & optional referenced `ballSeq` validation.
    3. Optional idempotency-key deduplication (safe network retry).
    4. Exact sliding-window rate limit (5 attempts / 10s per user across ALL matches).
       Charged BEFORE calling AI moderation so abusive traffic cannot burn quota.
    5. Fail-closed AI moderation (422 if blocked, 503 if unavailable).
    6. Persist approved message & broadcast non-ball `type: "chat"` event.
    """
    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found.",
        )

    cycle_id = int(match_doc["cycleId"])

    ball_context = None
    if payload.ballSeq is not None:
        ball_context = await chat_repo.resolve_ball_context(
            match_id=match_id,
            cycle_id=cycle_id,
            ball_seq=payload.ballSeq,
        )
        if ball_context is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Referenced ball sequence does not belong to the active match cycle.",
            )

    if payload.idempotencyKey is not None:
        existing = await chat_repo.find_by_idempotency_key(
            user_id=current_user.id,
            match_id=match_id,
            idempotency_key=payload.idempotencyKey,
        )
        if existing is not None:
            return {"message": serialize_chat_message(existing)}

    # Charge atomic global sliding-window rate limit BEFORE calling AI moderation.
    rl = await rate_limiter.check_and_record(current_user.id)
    if not rl.allowed:
        metrics.rate_limited_requests += 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Please wait {rl.retry_after_seconds} second(s) before sending another message.",
            headers={"Retry-After": str(rl.retry_after_seconds)},
        )

    metrics.submission_attempts += 1
    normalized = normalize_for_moderation(payload.text)

    mod_start = time.perf_counter()
    metrics.active_moderation_requests += 1
    try:
        decision = await ai_provider.moderate_chat(normalized)
    except AIProviderUnavailableError as exc:
        metrics.provider_failures += 1
        logger.warning("Chat moderation unavailable for match=%s.", match_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat moderation is temporarily unavailable. Your message was not sent; please try again.",
        ) from exc
    finally:
        metrics.active_moderation_requests -= 1
        metrics.last_moderation_latency_ms = (time.perf_counter() - mod_start) * 1000.0

    if decision.decision != "allow":
        metrics.blocked_messages += 1
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=BLOCKED_USER_MESSAGE,
        )

    # Persist approved message (rejected content never reaches chat_messages).
    doc, created = await chat_repo.insert_approved_message(
        match_id=match_id,
        cycle_id=cycle_id,
        user_id=current_user.id,
        user_name=current_user.name,
        text=payload.text,
        policy_version=settings.chat_moderation_policy_version,
        ball_context=ball_context,
        idempotency_key=payload.idempotencyKey,
    )
    public_msg = serialize_chat_message(doc)

    if created:
        metrics.approved_messages += 1
        hub: WebSocketHub | None = getattr(request.app.state, "ws_hub", None)
        if hub is not None:
            try:
                await hub.broadcast_control_event(
                    match_id,
                    {"type": "chat", "message": public_msg},
                )
            except Exception:
                metrics.publication_failures += 1
                logger.exception("Failed to broadcast approved chat message for match=%s.", match_id)

    return {"message": public_msg}
