import asyncio
import time

import pytest
from httpx import AsyncClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.seed_admin import seed_admin
from app.repositories.matches import MatchRepository
from app.repositories.users import UserRepository
from app.services.cricket_engine import DeliveryOutcome
from app.services.simulator import MatchSimulator


async def _get_admin_token(client: AsyncClient, clean_users: UserRepository) -> str:
    await seed_admin(
        email="admin@example.com",
        name="Admin User",
        password="AdminStrongPassword123",
        user_repo=clean_users,
    )
    res = await client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "AdminStrongPassword123"},
    )
    assert res.status_code == 200
    return res.json()["token"]


async def _get_fan_token(client: AsyncClient) -> str:
    res = await client.post(
        "/api/auth/signup",
        json={"email": "fan_p3@example.com", "password": "ExamplePassword123", "name": "Fan P3"},
    )
    assert res.status_code == 201
    return res.json()["token"]


# DB-01 & DB-02: demo initialized automatically and restored without overwriting.
async def test_db_01_02_init_and_restore(clean_matches: MatchRepository) -> None:
    initial = await clean_matches.ensure_match_initialized("demo", max_overs=20)
    assert initial["_id"] == "demo"
    assert initial["lastSeq"] == 0

    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    restored = await clean_matches.ensure_match_initialized("demo", max_overs=20)
    assert restored["lastSeq"] == 1
    assert restored["runs"] == 4


# DB-03, DB-04, DB-07: Committed balls persisted, monotonic seq, snapshot matches.
async def test_db_03_04_07_commit_monotonic_and_snapshot_match(
    clean_matches: MatchRepository, mongo_db: AsyncDatabase
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    for expected_runs in [0, 1, 4, 6]:
        await clean_matches.commit_next_ball(
            "demo", lambda _s, r=expected_runs: DeliveryOutcome(runs_off_bat=r)
        )

    match = await clean_matches.get_match("demo")
    assert match is not None
    assert match["lastSeq"] == 4
    assert match["runs"] == 11

    balls = [doc async for doc in mongo_db["balls"].find({"matchId": "demo"}).sort("seq", 1)]
    assert [b["seq"] for b in balls] == [1, 2, 3, 4]
    assert sum(b["totalRuns"] for b in balls) == match["runs"]


# DB-05 & DB-12: Concurrent manual/automatic simulation yields unique sequences.
async def test_db_05_12_concurrent_simulation_unique_seq(
    clean_matches: MatchRepository, mongo_db: AsyncDatabase
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    sim = MatchSimulator(clean_matches, match_id="demo", interval_seconds=0.05, random_seed=7)

    results = await asyncio.gather(*[sim.step_once("demo") for _ in range(10)])
    seqs = sorted(r.ball_doc["seq"] for r in results)
    assert seqs == list(range(1, 11))

    count = await mongo_db["balls"].count_documents({"matchId": "demo"})
    assert count == 10


# DB-06: Failed transaction leaves no partial ball or match score update.
async def test_db_06_failed_transaction_rolls_back(
    clean_matches: MatchRepository, mongo_db: AsyncDatabase
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=2))

    def _boom(_session):
        raise RuntimeError("Simulated mid-transaction failure")

    with pytest.raises(RuntimeError, match="Simulated mid-transaction failure"):
        await clean_matches.commit_next_ball(
            "demo",
            lambda _s: DeliveryOutcome(runs_off_bat=6),
            before_commit_hook=_boom,
        )

    match = await clean_matches.get_match("demo")
    assert match is not None
    assert match["lastSeq"] == 1
    assert match["runs"] == 2
    assert await mongo_db["balls"].count_documents({"matchId": "demo"}) == 1


# DB-08 & DB-09: Over locks on first delivery (including wide), completes on 6 legal balls.
async def test_db_08_09_over_lifecycle_lock_and_complete(
    clean_matches: MatchRepository, mongo_db: AsyncDatabase
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=20)
    over0 = await mongo_db["overs"].find_one({"matchId": "demo", "cycleId": 1, "innings": 1, "over": 0})
    assert over0 is not None and over0["status"] == "open"

    # First delivery is a wide -> MUST lock the over immediately.
    await clean_matches.commit_next_ball(
        "demo", lambda _s: DeliveryOutcome(extra_runs=1, extra_type="wide", is_legal=False)
    )
    over0 = await mongo_db["overs"].find_one({"matchId": "demo", "cycleId": 1, "innings": 1, "over": 0})
    assert over0 is not None and over0["status"] == "locked"
    assert over0["legalBalls"] == 0
    assert over0["firstSeq"] == 1

    for _ in range(6):
        await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))

    over0 = await mongo_db["overs"].find_one({"matchId": "demo", "cycleId": 1, "innings": 1, "over": 0})
    over1 = await mongo_db["overs"].find_one({"matchId": "demo", "cycleId": 1, "innings": 1, "over": 1})
    assert over0 is not None and over0["status"] == "completed" and over0["legalBalls"] == 6
    assert over1 is not None and over1["status"] == "open"


# DB-10 & DB-15: Match cycle reset preserves balls; incomplete innings-ending over is void.
async def test_db_10_15_cycle_reset_and_void_incomplete_over(
    clean_matches: MatchRepository, mongo_db: AsyncDatabase
) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=1)
    # Innings 1: 6 singles -> target 7
    for _ in range(6):
        await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=1))
    # Innings 2: 4 then 4 -> finishes match in 2 balls (incomplete over -> void!)
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))
    await clean_matches.commit_next_ball("demo", lambda _s: DeliveryOutcome(runs_off_bat=4))

    voided_over = await mongo_db["overs"].find_one(
        {"matchId": "demo", "cycleId": 1, "innings": 2, "over": 0}
    )
    assert voided_over is not None and voided_over["status"] == "void"
    assert voided_over["legalBalls"] == 2

    match = await clean_matches.get_match("demo")
    assert match is not None
    assert match["cycleId"] == 2
    assert match["lastSeq"] == 8
    assert await mongo_db["balls"].count_documents({"matchId": "demo"}) == 8


# DB-11 & DB-14: Restart preserves state & clean shutdown leaves no orphaned task.
async def test_db_11_14_restart_and_clean_shutdown(clean_matches: MatchRepository) -> None:
    sim1 = MatchSimulator(clean_matches, match_id="demo", interval_seconds=0.1, max_overs=20, random_seed=1)
    await sim1.start()
    await asyncio.sleep(0.35)
    await sim1.stop()
    assert not sim1.is_running

    after_stop = await clean_matches.get_match("demo")
    assert after_stop is not None
    seq_at_stop = after_stop["lastSeq"]
    assert seq_at_stop >= 2

    sim2 = MatchSimulator(clean_matches, match_id="demo", interval_seconds=0.1, max_overs=20, random_seed=2)
    await sim2.start()
    await asyncio.sleep(0.25)
    await sim2.stop()
    assert not sim2.is_running

    after_restart = await clean_matches.get_match("demo")
    assert after_restart is not None
    assert after_restart["lastSeq"] > seq_at_stop


# DB-13: Required MongoDB indexes exist.
async def test_db_13_required_indexes_exist(
    clean_matches: MatchRepository, mongo_db: AsyncDatabase
) -> None:
    balls_idx = await mongo_db["balls"].index_information()
    overs_idx = await mongo_db["overs"].index_information()
    jobs_idx = await mongo_db["jobs"].index_information()
    assert "uniq_balls_match_seq" in balls_idx and balls_idx["uniq_balls_match_seq"]["unique"] is True
    assert "idx_balls_match_cycle_innings_over" in balls_idx
    assert "uniq_overs_match_cycle_innings_over" in overs_idx and overs_idx["uniq_overs_match_cycle_innings_over"]["unique"] is True
    assert "uniq_jobs_event_key" in jobs_idx and jobs_idx["uniq_jobs_event_key"]["unique"] is True
    assert "idx_jobs_status_next_attempt" in jobs_idx


# API-01..API-11: Public match listing, replay cursor, auth on /simulate, scorecard.
async def test_api_01_to_11_endpoints(
    client: AsyncClient, clean_users: UserRepository
) -> None:
    # API-01 & API-02: Public GET /api/matches includes demo
    matches_res = await client.get("/api/matches")
    assert matches_res.status_code == 200
    matches = matches_res.json()["matches"]
    assert any(m["id"] == "demo" for m in matches)

    # API-08: Unauthenticated simulate -> 401
    assert (await client.post("/api/matches/demo/simulate")).status_code == 401

    # API-09: Fan simulate -> 403
    fan_token = await _get_fan_token(client)
    assert (
        await client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {fan_token}"},
        )
    ).status_code == 403

    # API-10: Admin simulate generates 1 committed ball
    admin_token = await _get_admin_token(client, clean_users)
    for expected_seq in [1, 2, 3]:
        sim_res = await client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert sim_res.status_code == 200
        assert sim_res.json()["seq"] == expected_seq

    # API-03 & API-04: Replay strictly > since, ascending order
    replay = await client.get("/api/matches/demo/balls?since=1")
    assert replay.status_code == 200
    seqs = [b["seq"] for b in replay.json()["balls"]]
    assert seqs == [2, 3]

    # API-05: Current or future cursor returns empty array
    assert (await client.get("/api/matches/demo/balls?since=3")).json() == {"balls": []}
    assert (await client.get("/api/matches/demo/balls?since=99")).json() == {"balls": []}

    # API-06: Negative / malformed since rejected with 422
    assert (await client.get("/api/matches/demo/balls?since=-1")).status_code == 422
    assert (await client.get("/api/matches/demo/balls?since=abc")).status_code == 422

    # API-07: Unknown match -> 404
    assert (await client.get("/api/matches/unknown/balls?since=0")).status_code == 404
    assert (await client.get("/api/matches/unknown/scorecard")).status_code == 404
    assert (
        await client.post(
            "/api/matches/unknown/simulate",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    ).status_code == 404

    # API-11: Scorecard matches persisted state
    sc_res = await client.get("/api/matches/demo/scorecard")
    assert sc_res.status_code == 200
    sc = sc_res.json()
    assert sc["matchId"] == "demo"
    assert sc["lastSeq"] == 3
    assert len(sc["batting"]) >= 2
    assert len(sc["bowling"]) >= 1


# SIM-01, SIM-02, SIM-03, SIM-04: Runs with no clients, crosses innings & cycle transitions.
async def test_sim_01_03_04_autonomous_cycles(clean_matches: MatchRepository) -> None:
    await clean_matches.ensure_match_initialized("demo", max_overs=1)
    sim = MatchSimulator(
        clean_matches,
        match_id="demo",
        interval_seconds=0.05,
        max_overs=1,
        random_seed=42,
    )
    await sim.start()
    start = time.monotonic()
    while time.monotonic() - start < 4.0:
        doc = await clean_matches.get_match("demo")
        if doc and doc["cycleId"] >= 2:
            break
        await asyncio.sleep(0.05)
    await sim.stop()

    final_doc = await clean_matches.get_match("demo")
    assert final_doc is not None
    assert final_doc["cycleId"] >= 2
    assert final_doc["lastSeq"] >= 10
