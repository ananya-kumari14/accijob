from app.services.ai_commentary import (
    build_fallback_commentary,
    build_fallback_innings_highlights,
    validate_generated_commentary,
)


def _sample_facts() -> dict:
    return {
        "seq": 12,
        "cycleId": 1,
        "innings": 1,
        "delivery": "2.6",
        "over": 2,
        "ballInOver": 6,
        "batter": "Aarav Verma",
        "bowler": "Cooper Hayes",
        "batterRuns": 4,
        "extras": 0,
        "extraType": None,
        "totalRuns": 4,
        "isLegal": True,
        "wicket": False,
        "dismissalType": None,
        "scoreAfter": {"runs": 24, "wickets": 1, "overs": "2.0"},
    }


def test_validator_accepts_grounded_commentary() -> None:
    facts = _sample_facts()
    ok, reason = validate_generated_commentary(
        "Aarav Verma scores 4 off Cooper Hayes, taking the score to 24/1.", facts
    )
    assert ok is True
    assert reason is None


def test_validator_rejects_hallucinated_qualitative_terms() -> None:
    facts = _sample_facts()
    ok, reason = validate_generated_commentary(
        "Aarav Verma plays a beautiful cover drive past mid-off for 4.", facts
    )
    assert ok is False
    assert reason is not None and "cover drive" in reason


def test_validator_rejects_unsupported_numbers() -> None:
    facts = _sample_facts()
    ok, reason = validate_generated_commentary(
        "Aarav Verma scores 4 to reach 99 runs.", facts
    )
    assert ok is False
    assert reason is not None and "99" in reason


def test_validator_rejects_multiline_or_too_long() -> None:
    facts = _sample_facts()
    assert validate_generated_commentary("Line 1\nLine 2", facts)[0] is False
    assert validate_generated_commentary("x" * 181, facts)[0] is False


def test_fallback_commentary_and_three_highlights() -> None:
    facts = _sample_facts()
    fb = build_fallback_commentary(facts)
    assert "Aarav Verma" in fb and "24/1" in fb

    summary_facts = {
        "innings": 1,
        "runs": 150,
        "wickets": 5,
        "overs": "20.0",
        "runRate": 7.5,
        "fours": 12,
        "sixes": 6,
        "extrasTotal": 8,
        "topScorer": {"name": "Aarav Verma", "runs": 54, "balls": 38},
        "topOver": {"over": 18, "runs": 17},
    }
    highlights = build_fallback_innings_highlights(summary_facts)
    assert len(highlights) == 3
    assert all(isinstance(h, str) and len(h) > 10 for h in highlights)
