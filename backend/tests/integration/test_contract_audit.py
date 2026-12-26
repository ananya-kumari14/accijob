from __future__ import annotations

from httpx import AsyncClient
from starlette.testclient import TestClient

from app.core.seed_admin import seed_admin
from app.repositories.matches import MatchRepository
from app.repositories.users import UserRepository
from app.services.cricket_engine import DeliveryOutcome


async def test_black_box_required_api_contracts(
    client: AsyncClient,
    clean_users: UserRepository,
    clean_matches: MatchRepository,
) -> None:
    # 1. GET /api/health -> exact {"status": "ok"}
    health = await client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    # 2. POST /api/auth/signup -> token + user
    signup = await client.post(
        "/api/auth/signup",
        json={"email": "audit@example.com", "password": "AuditPassword123", "name": "Audit Fan"},
    )
    assert signup.status_code == 201
    s_body = signup.json()
    assert isinstance(s_body["token"], str) and s_body["token"]
    assert set(s_body["user"].keys()) >= {"id", "email", "name", "role"}
    assert "passwordHash" not in s_body["user"]
    fan_token = s_body["token"]

    # 3. POST /api/auth/login -> token + user
    login = await client.post(
        "/api/auth/login",
        json={"email": "audit@example.com", "password": "AuditPassword123"},
    )
    assert login.status_code == 200
    assert isinstance(login.json()["token"], str)

    # 4. GET /api/matches -> includes demo
    matches = await client.get("/api/matches")
    assert matches.status_code == 200
    assert any(m["id"] == "demo" for m in matches.json()["matches"])

    # 5. POST /api/matches/demo/simulate -> 401 unauth, 403 fan, 200 admin
    assert (await client.post("/api/matches/demo/simulate")).status_code == 401
    assert (
        await client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {fan_token}"},
        )
    ).status_code == 403

    await seed_admin(
        email="audit_admin@example.com",
        name="Audit Admin",
        password="AdminStrongPassword123",
        user_repo=clean_users,
    )
    admin_login = await client.post(
        "/api/auth/login",
        json={"email": "audit_admin@example.com", "password": "AdminStrongPassword123"},
    )
    admin_token = admin_login.json()["token"]

    # 6. POST /api/matches/demo/predictions (before lock)
    pred = await client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 0, "bucket": "6-10"},
        headers={"Authorization": f"Bearer {fan_token}"},
    )
    assert pred.status_code == 201

    # Admin advances 1 ball -> locks over 0
    sim = await client.post(
        "/api/matches/demo/simulate",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert sim.status_code == 200
    assert sim.json()["seq"] == 1

    # 7. GET /api/matches/demo/balls?since=0 -> {"balls": [...]} ascending
    balls_0 = await client.get("/api/matches/demo/balls?since=0")
    assert balls_0.status_code == 200
    assert [b["seq"] for b in balls_0.json()["balls"]] == [1]

    balls_1 = await client.get("/api/matches/demo/balls?since=1")
    assert balls_1.status_code == 200
    assert balls_1.json() == {"balls": []}

    # 8. GET /api/matches/demo/leaderboard
    lb = await client.get("/api/matches/demo/leaderboard")
    assert lb.status_code == 200
    assert isinstance(lb.json()["entries"], list)

    # 9. POST /api/matches/demo/chat
    chat = await client.post(
        "/api/matches/demo/chat",
        json={"text": "Great match so far!"},
        headers={"Authorization": f"Bearer {fan_token}"},
    )
    assert chat.status_code == 201
    assert chat.json()["message"]["text"] == "Great match so far!"

    # 10. POST /api/matches/demo/ask -> returns {"answer": "..."}
    ask = await client.post(
        "/api/matches/demo/ask",
        json={"question": "What is the current score?"},
    )
    assert ask.status_code == 200
    assert isinstance(ask.json()["answer"], str) and len(ask.json()["answer"]) > 0


async def test_black_box_ws_top_level_contract(
    test_app, clean_matches: MatchRepository
) -> None:
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    with TestClient(test_app) as tc:
        with tc.websocket_connect("/ws?matchId=demo&since=0") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "ball"
            assert isinstance(msg["seq"], int)
            assert msg["seq"] == 1
