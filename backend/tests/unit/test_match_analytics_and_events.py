from app.services.cricket_engine import (
    DeliveryOutcome,
    apply_delivery,
    create_initial_match_state,
)
from app.services.events import BallCommittedEvent, DeliveryEventBus
from app.services.match_analytics import (
    MIN_LEGAL_BALLS_FOR_ECONOMY,
    compute_match_intelligence,
)


def _simulate_balls(outcomes: list[DeliveryOutcome], *, max_overs: int = 20):
    state = create_initial_match_state(match_id="demo", cycle_id=1, max_overs=max_overs)
    balls = []
    last_transition = None
    for seq, outcome in enumerate(outcomes, start=1):
        res = apply_delivery(state, outcome, seq=seq)
        balls.append(res.ball_doc)
        state = res.next_state
        last_transition = res
    return state, balls, last_transition


def test_analytics_boundaries_overs_and_top_batter() -> None:
    outcomes = [
        DeliveryOutcome(runs_off_bat=4),
        DeliveryOutcome(runs_off_bat=6),
        DeliveryOutcome(runs_off_bat=0),
        DeliveryOutcome(runs_off_bat=1),
        DeliveryOutcome(is_wicket=True, dismissal_type="bowled"),
        DeliveryOutcome(runs_off_bat=2),
    ]
    state, balls, _ = _simulate_balls(outcomes)
    intel = compute_match_intelligence(state, balls)

    assert len(intel.runs_per_over) == 1
    assert intel.runs_per_over[0].runs == 13
    assert intel.runs_per_over[0].wickets == 1
    assert intel.runs_per_over[0].is_completed is True
    assert intel.wickets_per_over == {0: 1}
    assert intel.boundaries.fours == 1
    assert intel.boundaries.sixes == 1
    assert intel.boundaries.total == 2
    assert intel.boundaries.runs_from_boundaries == 10
    assert intel.current_run_rate == 13.0
    assert intel.required_run_rate is None
    assert intel.highest_scoring_batter is not None
    assert intel.highest_scoring_batter.runs == 11
    assert intel.most_economical_bowler is not None
    assert intel.most_economical_bowler.legal_balls >= MIN_LEGAL_BALLS_FOR_ECONOMY


def test_analytics_last_five_completed_overs_and_economy_eligibility() -> None:
    # 2 balls only -> nobody qualifies for most economical bowler yet.
    state_early, balls_early, _ = _simulate_balls(
        [DeliveryOutcome(runs_off_bat=1), DeliveryOutcome(runs_off_bat=0)]
    )
    early_intel = compute_match_intelligence(state_early, balls_early)
    assert early_intel.most_economical_bowler is None
    assert early_intel.last_five_completed_overs == []

    # 7 full overs (42 legal balls) -> last 5 completed overs returns overs 2..6.
    outcomes = [DeliveryOutcome(runs_off_bat=1) for _ in range(42)]
    state_full, balls_full, _ = _simulate_balls(outcomes)
    full_intel = compute_match_intelligence(state_full, balls_full)
    assert [o.over for o in full_intel.last_five_completed_overs] == [2, 3, 4, 5, 6]
    assert full_intel.most_economical_bowler is not None
    assert full_intel.most_economical_bowler.economy == 6.0


def test_analytics_chase_required_run_rate() -> None:
    # Innings 1: 6 balls of 2 runs -> score 12, target 13.
    state = create_initial_match_state(match_id="demo", cycle_id=1, max_overs=2)
    seq = 1
    for _ in range(12):
        res = apply_delivery(state, DeliveryOutcome(runs_off_bat=2), seq=seq)
        state = res.next_state
        seq += 1
    assert state["innings"] == 2
    assert state["target"] == 25

    # Innings 2: 6 balls of 1 run -> 6 runs, need 19 from 6 balls -> RRR 19.00.
    inn2_balls = []
    for _ in range(6):
        res = apply_delivery(state, DeliveryOutcome(runs_off_bat=1), seq=seq)
        inn2_balls.append(res.ball_doc)
        state = res.next_state
        seq += 1

    intel = compute_match_intelligence(state, inn2_balls)
    assert intel.current_run_rate == 6.0
    assert intel.required_run_rate == 19.0


async def test_delivery_event_bus_publishes_and_isolates_failures() -> None:
    bus = DeliveryEventBus()
    received: list[int] = []

    async def failing_listener(_event: BallCommittedEvent) -> None:
        raise RuntimeError("Downstream consumer crash")

    async def healthy_listener(event: BallCommittedEvent) -> None:
        received.append(event.seq)

    bus.subscribe(failing_listener)
    bus.subscribe(healthy_listener)
    assert bus.listener_count == 2

    _, _, transition = _simulate_balls([DeliveryOutcome(runs_off_bat=4)])
    assert transition is not None
    event = BallCommittedEvent.from_transition(transition)
    await bus.publish(event)
    assert received == [1]

    bus.unsubscribe(healthy_listener)
    assert bus.listener_count == 1
