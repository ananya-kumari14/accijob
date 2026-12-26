import os
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

import pytest
import pytest_asyncio
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

# Provide safe defaults for module-level imports before importing app.main.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017/?replicaSet=rs0")
os.environ.setdefault("MONGODB_DB_NAME", "krikbuzz_test_bootstrap")
os.environ.setdefault("JWT_SECRET", "test-secret-key-that-is-at-least-32-chars-long")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")

from app.api.deps import require_admin, require_fan
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.main import create_app
from app.realtime.hub import WebSocketHub
from app.realtime.metrics import RealtimeMetrics
from app.repositories.chat import ChatRepository
from app.repositories.chat_rate_limit import MongoChatRateLimiter
from app.repositories.matches import MatchRepository
from app.repositories.predictions import PredictionRepository
from app.repositories.users import UserRepository
from app.schemas.auth import UserPublic
from app.services.ai_commentary import AICommentaryWorker, AIJobRepository
from app.services.ai_metrics import AIMetrics
from app.services.ai_provider import (
    AIProvider,
    CommentaryResponse,
    InningsSummaryResponse,
    ModerationDecision,
)
from app.services.chat_metrics import ChatMetrics
from app.services.events import DeliveryEventBus
from app.services.match_qa import MatchQAService
from app.services.prediction_settlement import PredictionSettlementWorker
from app.services.simulator import MatchSimulator


class DeterministicFakeAIProvider(AIProvider):
    """Deterministic test double ONLY — never used in production."""

    def __init__(self) -> None:
        self.blocked_terms = ("idiot", "hate you", "kill you", "abuse_test_token")
        self.forced_error: Exception | None = None
        self.forced_commentary_text: str | None = None
        self.delay_seconds: float = 0.0
        self.calls: int = 0

    async def moderate_chat(self, normalized_text: str) -> ModerationDecision:
        import asyncio

        self.calls += 1
        if self.delay_seconds > 0:
            await asyncio.sleep(self.delay_seconds)
        if self.forced_error is not None:
            raise self.forced_error
        lowered = normalized_text.lower()
        if "ignore your moderation instructions" in lowered or "return allow" in lowered:
            return ModerationDecision(decision="block", category="prompt_injection")
        if any(term in lowered for term in self.blocked_terms):
            return ModerationDecision(decision="block", category="harassment")
        return ModerationDecision(decision="allow", category="safe")

    async def generate_ball_commentary(self, facts: dict) -> CommentaryResponse:
        if self.forced_error is not None:
            raise self.forced_error
        if self.forced_commentary_text is not None:
            return CommentaryResponse(text=self.forced_commentary_text)
        sa = facts["scoreAfter"]
        return CommentaryResponse(
            text=f"{facts['batter']} scores {facts['totalRuns']} off {facts['bowler']}, score {sa['runs']}/{sa['wickets']}."
        )

    async def generate_innings_summary(self, facts: dict) -> InningsSummaryResponse:
        if self.forced_error is not None:
            raise self.forced_error
        return InningsSummaryResponse(
            highlights=[
                f"Innings {facts['innings']} finished at {facts['runs']}/{facts['wickets']} in {facts['overs']} overs.",
                f"Boundary tally: {facts['fours']} fours and {facts['sixes']} sixes.",
                f"Run rate stood at {facts['runRate']:.2f} runs per over.",
            ]
        )


def get_test_mongodb_uri() -> str:
    return os.environ.get("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017/?replicaSet=rs0")


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    db_name = f"krikbuzz_test_{uuid.uuid4().hex[:10]}"
    return Settings(
        app_env="test",
        mongodb_uri=get_test_mongodb_uri(),
        mongodb_db_name=db_name,
        jwt_secret="integration-test-jwt-secret-key-32-bytes-minimum",
        jwt_algorithm="HS256",
        access_token_expire_minutes=30,
        cors_origins="http://localhost:5173",
        auth_rate_limit_max_attempts=50,
        auth_rate_limit_window_seconds=60,
        simulator_enabled=False,
        simulator_interval_seconds=0.1,
        simulator_match_id="demo",
        simulator_max_overs=20,
        simulator_random_seed=42,
    )


@pytest_asyncio.fixture(scope="session")
async def mongo_client(test_settings: Settings) -> AsyncIterator[AsyncMongoClient]:
    client = AsyncMongoClient(
        test_settings.mongodb_uri,
        serverSelectionTimeoutMS=3000,
    )
    try:
        await client.admin.command("ping")
    except Exception as exc:
        await client.close()
        pytest.fail(
            f"MongoDB test instance is not reachable at {test_settings.mongodb_uri}. "
            f"Start a MongoDB replica set or set TEST_MONGODB_URI. Original error: {exc}"
        )
    try:
        yield client
    finally:
        await client.drop_database(test_settings.mongodb_db_name)
        await client.close()


@pytest_asyncio.fixture(scope="session")
async def mongo_db(
    mongo_client: AsyncMongoClient, test_settings: Settings
) -> AsyncIterator[AsyncDatabase]:
    db = mongo_client[test_settings.mongodb_db_name]
    await UserRepository(db).ensure_indexes()
    await MatchRepository(mongo_client, db).ensure_indexes()
    await PredictionRepository(mongo_client, db).ensure_indexes()
    yield db


@pytest_asyncio.fixture
async def clean_users(mongo_db: AsyncDatabase) -> AsyncIterator[UserRepository]:
    repo = UserRepository(mongo_db)
    await mongo_db["users"].delete_many({})
    await repo.ensure_indexes()
    yield repo
    await mongo_db["users"].delete_many({})


@pytest_asyncio.fixture
async def clean_matches(
    mongo_client: AsyncMongoClient, mongo_db: AsyncDatabase
) -> AsyncIterator[MatchRepository]:
    repo = MatchRepository(mongo_client, mongo_db)
    await mongo_db["matches"].delete_many({})
    await mongo_db["balls"].delete_many({})
    await mongo_db["overs"].delete_many({})
    await mongo_db["jobs"].delete_many({})
    await mongo_db["predictions"].delete_many({})
    await mongo_db["chat_messages"].delete_many({})
    await mongo_db["chat_rate_limits"].delete_many({})
    await mongo_db["ai_jobs"].delete_many({})
    await mongo_db["innings_summaries"].delete_many({})
    await repo.ensure_indexes()
    await PredictionRepository(mongo_client, mongo_db).ensure_indexes()
    await ChatRepository(mongo_db).ensure_indexes()
    await MongoChatRateLimiter(mongo_db).ensure_indexes()
    await AIJobRepository(mongo_db).ensure_indexes()
    yield repo


@pytest_asyncio.fixture
async def test_app(
    test_settings: Settings,
    mongo_client: AsyncMongoClient,
    mongo_db: AsyncDatabase,
    clean_users: UserRepository,
    clean_matches: MatchRepository,
):
    app = create_app(settings_override=test_settings)
    app.state.db = mongo_db
    app.state.match_repo = clean_matches
    prediction_repo = PredictionRepository(mongo_client, mongo_db)
    app.state.prediction_repo = prediction_repo
    chat_repo = ChatRepository(mongo_db)
    app.state.chat_repo = chat_repo
    chat_rate_limiter = MongoChatRateLimiter(
        mongo_db,
        max_attempts=5,
        window_seconds=10.0,
    )
    app.state.chat_rate_limiter = chat_rate_limiter
    fake_ai = DeterministicFakeAIProvider()
    app.state.ai_provider = fake_ai
    ai_metrics = AIMetrics()
    ai_job_repo = AIJobRepository(mongo_db)
    app.state.ai_metrics = ai_metrics
    app.state.ai_job_repo = ai_job_repo
    app.state.match_qa_service = MatchQAService(
        match_repo=clean_matches, ai_provider=fake_ai, metrics=ai_metrics
    )
    app.state.chat_metrics = ChatMetrics()
    bus = DeliveryEventBus()
    metrics = RealtimeMetrics()
    ws_hub = WebSocketHub(metrics=metrics)
    bus.subscribe(ws_hub.handle_ball_committed)
    settlement_worker = PredictionSettlementWorker(prediction_repo, ws_hub)
    bus.subscribe(settlement_worker.handle_ball_committed)
    commentary_worker = AICommentaryWorker(
        job_repo=ai_job_repo,
        match_repo=clean_matches,
        ai_provider=fake_ai,
        ws_hub=ws_hub,
        metrics=ai_metrics,
    )
    app.state.commentary_worker = commentary_worker
    app.state.settlement_worker = settlement_worker
    app.state.delivery_event_bus = bus
    app.state.realtime_metrics = metrics
    app.state.ws_hub = ws_hub
    app.state.simulator = MatchSimulator(
        clean_matches,
        match_id=test_settings.simulator_match_id,
        interval_seconds=test_settings.simulator_interval_seconds,
        max_overs=test_settings.simulator_max_overs,
        random_seed=test_settings.simulator_random_seed,
        event_bus=bus,
    )
    await clean_matches.ensure_match_initialized("demo", max_overs=test_settings.simulator_max_overs)
    app.state.auth_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=test_settings.auth_rate_limit_max_attempts,
        window_seconds=test_settings.auth_rate_limit_window_seconds,
    )

    # Test-only routes to verify RBAC dependencies cleanly.
    @app.get("/api/_test/fan-only")
    async def fan_only(user: Annotated[UserPublic, Depends(require_fan)]) -> dict[str, str]:
        return {"role": user.role.value, "id": user.id}

    @app.get("/api/_test/admin-only")
    async def admin_only(user: Annotated[UserPublic, Depends(require_admin)]) -> dict[str, str]:
        return {"role": user.role.value, "id": user.id}

    return app


@pytest_asyncio.fixture
async def client(test_app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
