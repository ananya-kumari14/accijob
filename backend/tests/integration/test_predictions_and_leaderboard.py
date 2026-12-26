from __future__ import annotations

import asyncio

from httpx import AsyncClient
from pymongo.asynchronous.database import AsyncDatabase

from app.repositories.matches import MatchRepository
from app.repositories.predictions import PredictionRepository
from app.services.cricket_engine import DeliveryOutcome


async def _signup(client: AsyncClient, email: str, name: str) -> tuple[str, str]:
    res = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "ExamplePassword123", "name": name},
    )
    assert res.status_code == 201
    body = res.json()
    return body["token"], body["user"]["id"]


async def test_prediction_auth_and_validation(client: AsyncClient) -> None:
    # Unauthenticated -> 401
    res = await client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 0, "bucket": "6-10"},
    )
    assert res.status_code == 401

    token, _ = await _signup(client, "p_val@example.com", "Val Fan")
    headers = {"Authorization": f"Bearer {token}"}

    # Invalid bucket -> 422
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "20+"},
            headers=headers,
        )
    ).status_code == 422

    # Invalid innings -> 422
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 3, "over": 0, "bucket": "0-5"},
            headers=headers,
        )
    ).status_code == 422

    # Future distant over -> 400
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 5, "bucket": "0-5"},
            headers=headers,
        )
    ).status_code == 400

    # Valid prediction -> 201
    ok = await client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 0, "bucket": "6-10"},
        headers=headers,
    )
    assert ok.status_code == 201
    pred = ok.json()["prediction"]
    assert pred["status"] == "pending"
    assert pred["bucket"] == "6-10"

    # Duplicate submission -> 409
    dup = await client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 0, "bucket": "11+"},
        headers=headers,
    )
    assert dup.status_code == 409


async def test_locking_on_wide_noball_and_completed_over(
    client: AsyncClient, clean_matches: MatchRepository
) -> None:
    token, _ = await _signup(client, "p_lock@example.com", "Lock Fan")
    headers = {"Authorization": f"Bearer {token}"}

    # Wide as first delivery MUST lock over 0 immediately.
    await clean_matches.commit_next_ball(
        "demo", lambda _s: DeliveryOutcome(extra_runs=1, extra_type="wide", is_legal=False)
    )
    r_wide = await client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 0, "bucket": "0-5"},
        headers=headers,
    )
    assert r_wide.status_code == 409

    # Complete over 0 (6 legal balls), then lock over 1 with a no-ball.
    for _ in range(6):
        await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))

    # Completed over 0 rejected.
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "6-10"},
            headers=headers,
        )
    ).status_code == 409

    # First delivery of over 1 is a no-ball -> MUST lock over 1 immediately.
    await clean_matches.commit_next_ball(
        "demo",
        lambda _s: DeliveryOutcome(runs_off_bat=0, extra_runs=1, extra_type="noball", is_legal=False),
    )
    r_nb = await client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 1, "bucket": "6-10"},
        headers=headers,
    )
    assert r_nb.status_code == 409


async def test_concurrent_duplicate_submissions_and_lock_race(
    client: AsyncClient,
    clean_matches: MatchRepository,
    mongo_db: AsyncDatabase,
) -> None:
    token, user_id = await _signup(client, "p_race@example.com", "Race Fan")
    headers = {"Authorization": f"Bearer {token}"}

    # 8 concurrent duplicate requests -> exactly 1 accepted, 7 rejected with 409.
    responses = await asyncio.gather(
        *[
            client.post(
                "/api/matches/demo/predictions",
                json={"innings": 1, "over": 0, "bucket": "6-10"},
                headers=headers,
            )
            for _ in range(8)
        ]
    )
    statuses = [r.status_code for r in responses]
    assert statuses.count(201) == 1
    assert statuses.count(409) == 7
    assert (
        await mongo_db["predictions"].count_documents(
            {"userId": user_id, "matchId": "demo", "cycleId": 1, "innings": 1, "over": 0}
        )
        == 1
    )

    # Now race 5 different fans submitting over 0 against the simulator's first delivery!
    fan_tokens = [
        (await _signup(client, f"race_fan_{i}@example.com", f"Fan {i}"))[0]
        for i in range(5)
    ]
    tasks = [
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "0-5"},
            headers={"Authorization": f"Bearer {t}"},
        )
        for t in fan_tokens
    ]
    tasks.append(clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1)))
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Every HTTP request must cleanly return either 201 (before lock) or 409 (after lock).
    for r in results[:-1]:
        assert not isinstance(r, Exception)
        assert r.status_code in (201, 409)


async def test_settlement_idempotency_extras_sentiment_and_leaderboard(
    client: AsyncClient,
    clean_matches: MatchRepository,
    test_app,
) -> None:
    pred_repo: PredictionRepository = test_app.state.prediction_repo
    t_a, uid_a = await _signup(client, "alice@example.com", "Alice")
    t_b, uid_b = await _signup(client, "bob@example.com", "Bob")
    t_c, uid_c = await _signup(client, "carol@example.com", "Carol")

    # Alice picks 6-10 (exact on 7), Bob picks 6-10 (tie with Alice!), Carol picks 11+ (adjacent -> 3).
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "6-10"},
            headers={"Authorization": f"Bearer {t_a}"},
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "6-10"},
            headers={"Authorization": f"Bearer {t_b}"},
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "11+"},
            headers={"Authorization": f"Bearer {t_c}"},
        )
    ).status_code == 201

    # Privacy: community sentiment MUST be hidden while over is OPEN.
    st_open = await client.get("/api/matches/demo/predictions/status")
    assert st_open.status_code == 200
    assert st_open.json()["status"] == "open"
    assert st_open.json()["sentiment"] is None

    # Bowl over 0 with 1 wide (extra!) + 6 singles = 7 total runs -> bucket "6-10"!
    await clean_matches.commit_next_ball(
        "demo", lambda _s: DeliveryOutcome(extra_runs=1, extra_type="wide", is_legal=False)
    )
    # Once locked, sentiment IS revealed with exact real votes (2× 6-10 = 66.7%, 1× 11+ = 33.3%).
    st_locked = await client.get("/api/matches/demo/predictions/status")
    assert st_locked.json()["status"] == "locked"
    sent = st_locked.json()["sentiment"]
    assert sent["totalVotes"] == 3
    assert sent["counts"]["6-10"] == 2
    assert sent["counts"]["11+"] == 1
    assert sent["percentages"]["6-10"] == 66.7

    for _ in range(6):
        await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))

    # Recovery settlement (idempotent even if called twice!).
    first_settled = await pred_repo.recover_unsettled_overs("demo")
    second_settled = await pred_repo.settle_over(
        match_id="demo", cycle_id=1, innings=1, over=0
    )
    assert first_settled == 3
    assert second_settled == 0  # MUST NOT double-award points!

    lb_res = await client.get("/api/matches/demo/leaderboard")
    assert lb_res.status_code == 200
    entries = lb_res.json()["entries"]
    assert len(entries) == 3
    # Deterministic shared rank (1, 1, 3) and NO private emails leaked!
    assert entries[0]["rank"] == 1 and entries[0]["totalPoints"] == 10
    assert entries[1]["rank"] == 1 and entries[1]["totalPoints"] == 10
    assert entries[2]["rank"] == 3 and entries[2]["totalPoints"] == 3
    assert "email" not in entries[0]
    assert "passwordHash" not in entries[0]

    # Private history endpoint returns only caller's own predictions.
    me_a = await client.get(
        "/api/matches/demo/predictions/me", headers={"Authorization": f"Bearer {t_a}"}
    )
    assert me_a.status_code == 200
    assert all(p["userId"] == uid_a for p in me_a.json()["predictions"])
    assert me_a.json()["streak"] == 1


async def test_cycle_isolation_and_void_incomplete_over(
    client: AsyncClient,
    clean_matches: MatchRepository,
    test_app,
) -> None:
    pred_repo: PredictionRepository = test_app.state.prediction_repo
    # Re-init as 1-over match for fast cycle transition.
    await test_app.state.db["matches"].delete_many({})
    await test_app.state.db["overs"].delete_many({})
    await clean_matches.ensure_match_initialized("demo", max_overs=1)

    t_fan, _ = await _signup(client, "cycle@example.com", "Cycle Fan")
    headers = {"Authorization": f"Bearer {t_fan}"}

    # Predict innings 1 over 0 -> settle for 10 points.
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 0, "bucket": "6-10"},
            headers=headers,
        )
    ).status_code == 201
    for _ in range(6):
        await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))
    await pred_repo.settle_over(match_id="demo", cycle_id=1, innings=1, over=0)

    # Predict innings 2 over 0 -> chase succeeds in 2 balls -> incomplete over VOID!
    assert (
        await client.post(
            "/api/matches/demo/predictions",
            json={"innings": 2, "over": 0, "bucket": "0-5"},
            headers=headers,
        )
    ).status_code == 201
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    await pred_repo.recover_unsettled_overs("demo")

    # Void prediction awards 0 pts and leaves streak at 1.
    me = await client.get("/api/matches/demo/predictions/me", headers=headers)
    preds = me.json()["predictions"]
    inn2_pred = next(p for p in preds if p["cycleId"] == 1 and p["innings"] == 2)
    assert inn2_pred["status"] == "void" and inn2_pred["points"] == 0

    # Match is now in cycle 2 -> cycle 1 points must NOT leak into default leaderboard!
    lb_c2 = await client.get("/api/matches/demo/leaderboard")
    assert lb_c2.json()["cycleId"] == 2
    assert lb_c2.json()["entries"] == []

    # All-time scope still sees cycle 1 points.
    lb_all = await client.get("/api/matches/demo/leaderboard?scope=all")
    assert len(lb_all.json()["entries"]) == 1
    assert lb_all.json()["entries"][0]["totalPoints"] == 10

    # Fan can predict cycle 2 innings 1 over 0 without uniqueness collision!
    r_c2 = await client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 0, "bucket": "0-5"},
        headers=headers,
    )
    assert r_c2.status_code == 201
    assert r_c2.json()["prediction"]["cycleId"] == 2
