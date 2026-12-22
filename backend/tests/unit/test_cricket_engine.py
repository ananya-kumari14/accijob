import math
import random

import pytest

from app.services.cricket_engine import (
    DeliveryOutcome,
    apply_delivery,
    calculate_run_rate,
    create_initial_match_state,
    format_overs,
    sample_delivery_outcome,
)


def _fresh(max_overs: int = 20, last_seq: int = 0) -> dict:
    return create_initial_match_state(
        match_id="demo", cycle_id=1, max_overs=max_overs, last_seq=last_seq
    )


# SCORE-01: Dot ball increases legal deliveries without increasing runs.
def test_score_01_dot_ball() -> None:
    res = apply_delivery(_fresh(), DeliveryOutcome(runs_off_bat=0), seq=1)
    assert res.next_state["runs"] == 0
    assert res.next_state["legalBalls"] == 1
    assert res.ball_doc["isLegal"] is True
    assert res.ball_doc["scoreAfter"]["runs"] == 0
    assert res.ball_doc["scoreAfter"]["legalBalls"] == 1


# SCORE-02: Single increases runs and changes strike.
def test_score_02_single_rotates_strike() -> None:
    st = _fresh()
    res = apply_delivery(st, DeliveryOutcome(runs_off_bat=1), seq=1)
    assert res.next_state["runs"] == 1
    assert res.next_state["strikerId"] == st["nonStrikerId"]
    assert res.next_state["nonStrikerId"] == st["strikerId"]


# SCORE-03: Four increases batter and team boundary statistics.
def test_score_03_four() -> None:
    st = _fresh()
    striker = st["strikerId"]
    res = apply_delivery(st, DeliveryOutcome(runs_off_bat=4), seq=1)
    assert res.next_state["runs"] == 4
    bstat = res.next_state["playerStats"]["batting"][striker]
    assert bstat["runs"] == 4
    assert bstat["fours"] == 1
    assert bstat["sixes"] == 0
    assert bstat["balls"] == 1


# SCORE-04: Six increases batter and team runs correctly.
def test_score_04_six() -> None:
    st = _fresh()
    striker = st["strikerId"]
    res = apply_delivery(st, DeliveryOutcome(runs_off_bat=6), seq=1)
    assert res.next_state["runs"] == 6
    bstat = res.next_state["playerStats"]["batting"][striker]
    assert bstat["runs"] == 6
    assert bstat["sixes"] == 1
    assert bstat["fours"] == 0


# SCORE-05: Wide increases runs without increasing legal deliveries or batter balls.
def test_score_05_wide() -> None:
    st = _fresh()
    striker = st["strikerId"]
    bowler = st["bowlerId"]
    res = apply_delivery(
        st, DeliveryOutcome(extra_runs=1, extra_type="wide", is_legal=False), seq=1
    )
    assert res.next_state["runs"] == 1
    assert res.next_state["legalBalls"] == 0
    assert res.next_state["playerStats"]["extras"]["wides"] == 1
    assert res.next_state["playerStats"]["batting"][striker]["balls"] == 0
    assert res.next_state["playerStats"]["bowling"][bowler]["runsConceded"] == 1


# SCORE-06: No-ball increases extras without increasing legal deliveries & sets free hit.
def test_score_06_noball_and_free_hit() -> None:
    st = _fresh()
    striker = st["strikerId"]
    bowler = st["bowlerId"]
    res = apply_delivery(
        st,
        DeliveryOutcome(runs_off_bat=4, extra_runs=1, extra_type="noball", is_legal=False),
        seq=1,
    )
    assert res.next_state["runs"] == 5
    assert res.next_state["legalBalls"] == 0
    assert res.next_state["playerStats"]["extras"]["noBalls"] == 1
    assert res.next_state["playerStats"]["batting"][striker]["runs"] == 4
    assert res.next_state["playerStats"]["batting"][striker]["fours"] == 1
    assert res.next_state["playerStats"]["bowling"][bowler]["runsConceded"] == 5
    assert res.next_state["isFreeHit"] is True

    # Invalid dismissal on free hit is rejected.
    with pytest.raises(ValueError, match="free hit"):
        apply_delivery(
            res.next_state,
            DeliveryOutcome(is_wicket=True, dismissal_type="bowled"),
            seq=2,
        )


# SCORE-07: Bye increases team runs without increasing batter runs or bowler runs conceded.
def test_score_07_bye() -> None:
    st = _fresh()
    striker = st["strikerId"]
    bowler = st["bowlerId"]
    res = apply_delivery(st, DeliveryOutcome(extra_runs=1, extra_type="bye"), seq=1)
    assert res.next_state["runs"] == 1
    assert res.next_state["legalBalls"] == 1
    assert res.next_state["playerStats"]["extras"]["byes"] == 1
    assert res.next_state["playerStats"]["batting"][striker]["runs"] == 0
    assert res.next_state["playerStats"]["bowling"][bowler]["runsConceded"] == 0
    # Odd bye rotates strike.
    assert res.next_state["strikerId"] == st["nonStrikerId"]


# SCORE-08: Leg-bye increases team runs without increasing batter runs or bowler conceded.
def test_score_08_legbye() -> None:
    st = _fresh()
    striker = st["strikerId"]
    bowler = st["bowlerId"]
    res = apply_delivery(st, DeliveryOutcome(extra_runs=2, extra_type="legbye"), seq=1)
    assert res.next_state["runs"] == 2
    assert res.next_state["legalBalls"] == 1
    assert res.next_state["playerStats"]["extras"]["legByes"] == 2
    assert res.next_state["playerStats"]["batting"][striker]["runs"] == 0
    assert res.next_state["playerStats"]["bowling"][bowler]["runsConceded"] == 0


# SCORE-09: Six legal balls complete exactly one over.
def test_score_09_six_legal_balls_complete_over() -> None:
    st = _fresh()
    first_bowler = st["bowlerId"]
    for i in range(1, 7):
        res = apply_delivery(st, DeliveryOutcome(runs_off_bat=0), seq=i)
        st = res.next_state
        if i < 6:
            assert res.over_completed is False
        else:
            assert res.over_completed is True
    assert format_overs(st["legalBalls"]) == "1.0"
    assert st["bowlerId"] != first_bowler


# SCORE-10: Eight total deliveries containing two illegal deliveries complete only one over.
def test_score_10_eight_deliveries_with_two_illegal() -> None:
    st = _fresh()
    outcomes = [
        DeliveryOutcome(extra_runs=1, extra_type="wide", is_legal=False),
        DeliveryOutcome(runs_off_bat=0),
        DeliveryOutcome(runs_off_bat=1),
        DeliveryOutcome(extra_runs=1, extra_type="noball", is_legal=False),
        DeliveryOutcome(runs_off_bat=0),
        DeliveryOutcome(runs_off_bat=2),
        DeliveryOutcome(runs_off_bat=0),
        DeliveryOutcome(runs_off_bat=1),
    ]
    for seq, outcome in enumerate(outcomes, start=1):
        res = apply_delivery(st, outcome, seq=seq)
        st = res.next_state
    assert st["legalBalls"] == 6
    assert format_overs(st["legalBalls"]) == "1.0"
    assert st["runs"] == 6


# SCORE-11 & SCORE-12: Overs notation and run-rate math.
def test_score_11_12_overs_and_run_rate() -> None:
    assert format_overs(27) == "4.3"
    assert calculate_run_rate(45, 27) == 10.00


# SCORE-13: Wicket updates team and player stats; run_out doesn't credit bowler.
def test_score_13_wicket_and_bowler_credit() -> None:
    st = _fresh()
    striker = st["strikerId"]
    bowler = st["bowlerId"]
    r1 = apply_delivery(st, DeliveryOutcome(is_wicket=True, dismissal_type="bowled"), seq=1)
    assert r1.next_state["wickets"] == 1
    assert r1.next_state["playerStats"]["batting"][striker]["isOut"] is True
    assert r1.next_state["playerStats"]["bowling"][bowler]["wickets"] == 1
    assert r1.next_state["strikerId"] != striker

    next_striker = r1.next_state["strikerId"]
    r2 = apply_delivery(
        r1.next_state, DeliveryOutcome(is_wicket=True, dismissal_type="run_out"), seq=2
    )
    assert r2.next_state["wickets"] == 2
    assert r2.next_state["playerStats"]["batting"][next_striker]["isOut"] is True
    assert r2.next_state["playerStats"]["bowling"][bowler]["wickets"] == 1


# SCORE-14 & SCORE-18 & SCORE-25: Tenth wicket terminates innings & preserves final ball scoreAfter.
def test_score_14_18_25_tenth_wicket_and_innings_transition() -> None:
    st = _fresh(max_overs=20)
    last_res = None
    for seq in range(1, 11):
        last_res = apply_delivery(
            st, DeliveryOutcome(is_wicket=True, dismissal_type="caught"), seq=seq
        )
        st = last_res.next_state

    assert last_res is not None
    assert last_res.innings_completed is True
    assert last_res.ball_doc["scoreAfter"]["innings"] == 1
    assert last_res.ball_doc["scoreAfter"]["wickets"] == 10
    assert st["innings"] == 2
    assert st["runs"] == 0
    assert st["wickets"] == 0
    assert st["legalBalls"] == 0
    assert st["target"] == 1
    assert st["battingTeam"] == "AUS"


# SCORE-15: Twentieth over terminates the innings.
def test_score_15_twentieth_over_terminates_innings() -> None:
    st = _fresh(max_overs=20)
    last_res = None
    for seq in range(1, 121):
        last_res = apply_delivery(st, DeliveryOutcome(runs_off_bat=1), seq=seq)
        st = last_res.next_state
    assert last_res is not None
    assert last_res.innings_completed is True
    assert last_res.ball_doc["scoreAfter"]["overs"] == "20.0"
    assert last_res.ball_doc["scoreAfter"]["runs"] == 120
    assert st["innings"] == 2
    assert st["target"] == 121


# SCORE-16 & SCORE-19: Successful chase terminates second innings and starts cycle 2 preserving seq.
def test_score_16_19_chase_and_cycle_transition() -> None:
    st = _fresh(max_overs=1)
    # Innings 1: 6 singles = 6 runs, target = 7
    for seq in range(1, 7):
        st = apply_delivery(st, DeliveryOutcome(runs_off_bat=1), seq=seq).next_state
    assert st["innings"] == 2
    assert st["target"] == 7

    # Innings 2: 4 then 4 -> 8 runs -> AUS wins by 10 wickets
    st = apply_delivery(st, DeliveryOutcome(runs_off_bat=4), seq=7).next_state
    final = apply_delivery(st, DeliveryOutcome(runs_off_bat=4), seq=8)
    assert final.innings_completed is True
    assert final.cycle_completed is True
    assert final.ball_doc["scoreAfter"]["runs"] == 8
    assert final.next_state["cycleId"] == 2
    assert final.next_state["lastSeq"] == 8
    assert final.next_state["innings"] == 1
    assert final.next_state["runs"] == 0
    assert final.next_state["lastResult"]["winner"] == "AUS"
    assert final.next_state["_id"] == "demo"


# SCORE-17: Tied match is recorded cleanly without super over.
def test_score_17_tied_match() -> None:
    st = _fresh(max_overs=1)
    for seq in range(1, 7):
        st = apply_delivery(st, DeliveryOutcome(runs_off_bat=1), seq=seq).next_state
    for seq in range(7, 13):
        final = apply_delivery(st, DeliveryOutcome(runs_off_bat=1), seq=seq)
        st = final.next_state
    assert final.cycle_completed is True
    assert final.next_state["lastResult"]["winner"] == "tie"
    assert "tied" in final.next_state["lastResult"]["summary"].lower()


# SCORE-20: Zero legal deliveries never produce NaN or Infinity.
def test_score_20_zero_legal_balls_safe_run_rate() -> None:
    rr = calculate_run_rate(5, 0)
    assert rr == 0.0
    assert not math.isnan(rr)
    assert not math.isinf(rr)


# SCORE-21 & SCORE-22: Striker/non-striker distinct & bowling rotation respects max 4 overs.
def test_score_21_22_invariants_and_bowler_limit() -> None:
    st = _fresh(max_overs=20)
    rng = random.Random(12345)
    seq = 1
    while st["innings"] == 1:
        outcome = sample_delivery_outcome(rng, free_hit=st["isFreeHit"])
        res = apply_delivery(st, outcome, seq=seq)
        st = res.next_state
        seq += 1
        assert st["strikerId"] != st["nonStrikerId"]
    # Check innings 1 bowling history obeys 4-over max.
    for pid, bstat in st["inningsHistory"][0]["bowling"].items():
        assert bstat["legalBalls"] <= 24, f"Bowler {pid} exceeded 4 overs"


# SCORE-23: Extras & total consistency.
def test_score_23_extras_consistency() -> None:
    st = _fresh(max_overs=2)
    rng = random.Random(99)
    for seq in range(1, 15):
        outcome = sample_delivery_outcome(rng, free_hit=st["isFreeHit"])
        res = apply_delivery(st, outcome, seq=seq)
        if res.innings_completed:
            break
        st = res.next_state
    extras = st["playerStats"]["extras"]
    assert extras["total"] == (
        extras["wides"] + extras["noBalls"] + extras["byes"] + extras["legByes"]
    )
    batter_total = sum(b["runs"] for b in st["playerStats"]["batting"].values())
    assert st["runs"] == batter_total + extras["total"]


# SCORE-24: Invalid outcomes are rejected.
@pytest.mark.parametrize(
    "outcome",
    [
        DeliveryOutcome(runs_off_bat=-1),
        DeliveryOutcome(extra_runs=1, extra_type="wide", is_legal=True),
        DeliveryOutcome(runs_off_bat=2, extra_runs=1, extra_type="wide", is_legal=False),
        DeliveryOutcome(is_wicket=True, dismissal_type=None),
        DeliveryOutcome(is_wicket=False, dismissal_type="bowled"),
    ],
)
def test_score_24_invalid_outcomes_rejected(outcome: DeliveryOutcome) -> None:
    with pytest.raises(ValueError):
        apply_delivery(_fresh(), outcome, seq=1)
