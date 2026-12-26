from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.api.deps import require_admin
from app.realtime.metrics import RealtimeMetrics
from app.repositories.matches import MatchRepository
from app.schemas.auth import UserPublic
from app.services.ai_metrics import AIMetrics
from app.services.chat_metrics import ChatMetrics
from app.services.simulator import MatchSimulator

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/diagnostics")
async def get_diagnostics(
    request: Request,
    _admin: Annotated[UserPublic, Depends(require_admin)],
) -> dict[str, Any]:
    """
    Admin-only Match Control diagnostics endpoint.

    Returns real measured process-local and bounded database counts ONLY.
    Never exposes credentials, API keys, VAPID keys, tokens, or PII.
    """
    db = request.app.state.db
    match_repo: MatchRepository = request.app.state.match_repo
    simulator: MatchSimulator = request.app.state.simulator
    rt_metrics: RealtimeMetrics = request.app.state.realtime_metrics
    chat_metrics: ChatMetrics = request.app.state.chat_metrics
    ai_metrics: AIMetrics = request.app.state.ai_metrics
    ai_provider = request.app.state.ai_provider

    demo = await match_repo.get_match(simulator.match_id)
    ts = simulator.delivery_timestamps
    avg_interval = (
        round((ts[-1] - ts[0]) / (len(ts) - 1), 3) if len(ts) >= 2 else None
    )

    pending_ai_jobs = await db["ai_jobs"].count_documents(
        {"status": {"$in": ["pending", "retry_pending"]}}
    )
    pending_predictions = await db["predictions"].count_documents({"status": "pending"})
    settled_predictions = await db["predictions"].count_documents({"status": "settled"})
    total_predictions = await db["predictions"].count_documents({})

    return {
        "scope": "single_instance_process_local",
        "simulator": {
            "matchId": simulator.match_id,
            "running": simulator.is_running,
            "cycleId": int(demo["cycleId"]) if demo else None,
            "lastSeq": int(demo["lastSeq"]) if demo else 0,
            "lastUpdatedAt": (
                demo["updatedAt"].isoformat()
                if demo and hasattr(demo.get("updatedAt"), "isoformat")
                else None
            ),
            "avgDeliveryIntervalSec": avg_interval,
        },
        "realtime": rt_metrics.snapshot(),
        "ai": {
            "providerConfigured": bool(getattr(ai_provider, "is_configured", False)),
            "pendingCommentaryJobs": pending_ai_jobs,
            **ai_metrics.snapshot(),
        },
        "chat": chat_metrics.snapshot(),
        "predictions": {
            "accepted": total_predictions,
            "pendingSettlement": pending_predictions,
            "settled": settled_predictions,
        },
    }
