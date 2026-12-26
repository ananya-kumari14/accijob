from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.ask import router as ask_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.health import router as health_router
from app.api.matches import router as matches_router
from app.api.predictions import router as predictions_router
from app.core.config import Settings, get_settings
from app.core.database import DatabaseManager
from app.core.errors import register_exception_handlers
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.core.rate_limit import SlidingWindowRateLimiter
from app.realtime.hub import WebSocketHub
from app.realtime.metrics import RealtimeMetrics
from app.realtime.router import router as realtime_router
from app.repositories.chat import ChatRepository
from app.repositories.chat_rate_limit import MongoChatRateLimiter
from app.repositories.matches import MatchRepository
from app.repositories.predictions import PredictionRepository
from app.repositories.users import UserRepository
from app.services.ai_commentary import AICommentaryWorker, AIJobRepository
from app.services.ai_metrics import AIMetrics
from app.services.ai_provider import GeminiAIProvider
from app.services.chat_metrics import ChatMetrics
from app.services.events import DeliveryEventBus
from app.services.match_qa import MatchQAService
from app.services.prediction_settlement import PredictionSettlementWorker
from app.services.simulator import MatchSimulator


def create_app(settings_override: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings_override or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        manager = DatabaseManager()
        db = await manager.connect(settings)
        assert manager.client is not None

        user_repo = UserRepository(db)
        await user_repo.ensure_indexes()

        match_repo = MatchRepository(manager.client, db)
        await match_repo.ensure_indexes()
        await match_repo.ensure_match_initialized(
            match_id=settings.simulator_match_id,
            max_overs=settings.simulator_max_overs,
        )

        prediction_repo = PredictionRepository(manager.client, db)
        await prediction_repo.ensure_indexes()
        await prediction_repo.recover_unsettled_overs(settings.simulator_match_id)

        chat_repo = ChatRepository(db)
        await chat_repo.ensure_indexes()
        chat_rate_limiter = MongoChatRateLimiter(
            db,
            max_attempts=settings.chat_rate_limit_max_attempts,
            window_seconds=settings.chat_rate_limit_window_seconds,
        )
        await chat_rate_limiter.ensure_indexes()
        ai_provider = GeminiAIProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.ai_timeout_seconds,
            max_concurrency=settings.ai_max_concurrency,
        )
        chat_metrics = ChatMetrics()
        ai_metrics = AIMetrics()
        ai_job_repo = AIJobRepository(db)
        await ai_job_repo.ensure_indexes()
        match_qa_service = MatchQAService(
            match_repo=match_repo,
            ai_provider=ai_provider,
            metrics=ai_metrics,
        )

        delivery_event_bus = DeliveryEventBus()
        realtime_metrics = RealtimeMetrics()
        ws_hub = WebSocketHub(metrics=realtime_metrics)
        delivery_event_bus.subscribe(ws_hub.handle_ball_committed)

        settlement_worker = PredictionSettlementWorker(prediction_repo, ws_hub)
        delivery_event_bus.subscribe(settlement_worker.handle_ball_committed)
        await settlement_worker.start()

        commentary_worker = AICommentaryWorker(
            job_repo=ai_job_repo,
            match_repo=match_repo,
            ai_provider=ai_provider,
            ws_hub=ws_hub,
            metrics=ai_metrics,
        )
        delivery_event_bus.subscribe(commentary_worker.handle_ball_committed)
        await commentary_worker.start()

        simulator = MatchSimulator(
            match_repo,
            match_id=settings.simulator_match_id,
            interval_seconds=settings.simulator_interval_seconds,
            max_overs=settings.simulator_max_overs,
            random_seed=settings.simulator_random_seed,
            event_bus=delivery_event_bus,
        )

        app.state.db_manager = manager
        app.state.db = db
        app.state.match_repo = match_repo
        app.state.prediction_repo = prediction_repo
        app.state.chat_repo = chat_repo
        app.state.chat_rate_limiter = chat_rate_limiter
        app.state.ai_provider = ai_provider
        app.state.ai_metrics = ai_metrics
        app.state.ai_job_repo = ai_job_repo
        app.state.commentary_worker = commentary_worker
        app.state.match_qa_service = match_qa_service
        app.state.chat_metrics = chat_metrics
        app.state.settlement_worker = settlement_worker
        app.state.delivery_event_bus = delivery_event_bus
        app.state.realtime_metrics = realtime_metrics
        app.state.ws_hub = ws_hub
        app.state.simulator = simulator
        app.state.auth_rate_limiter = SlidingWindowRateLimiter(
            max_attempts=settings.auth_rate_limit_max_attempts,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )

        if settings.simulator_enabled:
            await simulator.start()

        try:
            yield
        finally:
            await simulator.stop()
            await commentary_worker.stop()
            await settlement_worker.stop()
            await ws_hub.shutdown()
            await manager.close()

    app = FastAPI(
        title=settings.app_name,
        version="0.7.0",
        description="Krikbuzz Live — Phase 7 Grounded AI Commentary & MatchLens Q&A API.",
        lifespan=lifespan,
    )

    if settings_override is not None:
        app.dependency_overrides[get_settings] = lambda: settings_override

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestLoggingMiddleware)

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(admin_router)
    app.include_router(matches_router)
    app.include_router(predictions_router)
    app.include_router(chat_router)
    app.include_router(ask_router)
    app.include_router(realtime_router)

    return app


app = create_app()
