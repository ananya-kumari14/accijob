from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.matches import router as matches_router
from app.core.config import Settings, get_settings
from app.core.database import DatabaseManager
from app.core.errors import register_exception_handlers
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.core.rate_limit import SlidingWindowRateLimiter
from app.repositories.matches import MatchRepository
from app.repositories.users import UserRepository
from app.services.events import DeliveryEventBus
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

        delivery_event_bus = DeliveryEventBus()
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
        app.state.delivery_event_bus = delivery_event_bus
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
            await manager.close()

    app = FastAPI(
        title=settings.app_name,
        version="0.3.0",
        description="Krikbuzz Live — Phase 3 Cricket Scoring Engine & Always-Live Simulator API.",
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
    app.include_router(matches_router)

    return app


app = create_app()
