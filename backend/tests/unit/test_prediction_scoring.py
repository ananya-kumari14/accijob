import pytest

from app.services.prediction_scoring import (
    bucket_for_runs,
    compute_current_streak,
    score_prediction,
)


@pytest.mark.parametrize(
    ("runs", "expected_bucket"),
    [
        (0, "0-5"),
        (5, "0-5"),
        (6, "6-10"),
        (10, "6-10"),
        (11, "11+"),
        (24, "11+"),
    ],
)
def test_bucket_boundaries(runs: int, expected_bucket: str) -> None:
    assert bucket_for_runs(runs) == expected_bucket


def test_negative_runs_rejected() -> None:
    with pytest.raises(ValueError):
        bucket_for_runs(-1)


# All 9 predicted-vs-actual bucket combinations.
@pytest.mark.parametrize(
    ("predicted", "actual_runs", "expected_points", "expected_bucket"),
    [
        ("0-5", 3, 10, "0-5"),
        ("0-5", 7, 3, "6-10"),
        ("0-5", 14, 0, "11+"),
        ("6-10", 2, 3, "0-5"),
        ("6-10", 8, 10, "6-10"),
        ("6-10", 12, 3, "11+"),
        ("11+", 0, 0, "0-5"),
        ("11+", 10, 3, "6-10"),
        ("11+", 15, 10, "11+"),
    ],
)
def test_all_nine_bucket_combinations(
    predicted: str, actual_runs: int, expected_points: int, expected_bucket: str
) -> None:
    pts, actual_bucket = score_prediction(predicted, actual_runs)
    assert pts == expected_points
    assert actual_bucket == expected_bucket


def test_streak_chronological_and_void_rules() -> None:
    # Out-of-order input to prove sorting is chronological, not settlement order.
    preds = [
        {"cycleId": 1, "innings": 1, "over": 3, "status": "settled", "points": 10},
        {"cycleId": 1, "innings": 1, "over": 2, "status": "void", "points": 0},
        {"cycleId": 1, "innings": 1, "over": 1, "status": "settled", "points": 10},
        {"cycleId": 1, "innings": 1, "over": 0, "status": "settled", "points": 3},
        {"cycleId": 1, "innings": 1, "over": 4, "status": "pending", "points": 0},
    ]
    assert compute_current_streak(preds) == 2

    # A settled near-miss resets the streak.
    preds.append({"cycleId": 1, "innings": 1, "over": 5, "status": "settled", "points": 3})
    assert compute_current_streak(preds) == 0
