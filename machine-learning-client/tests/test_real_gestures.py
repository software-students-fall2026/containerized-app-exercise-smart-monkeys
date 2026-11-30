"""Regression tests using real hand gesture photographs."""

from pathlib import Path

import pytest

from model import (
    CONFIDENCE_THRESHOLD,
    PAPER_CONFIDENCE_THRESHOLD,
    create_recognizer,
    recognize_gesture,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module", name="recognizer")
def fixture_recognizer():
    """Reuse a real MediaPipe recognizer across regression tests."""
    with create_recognizer() as recognizer:
        yield recognizer


@pytest.mark.parametrize(
    "expected_move",
    ["rock", "paper", "scissors"],
)
def test_real_valid_gesture(recognizer, expected_move):
    """Verify recognition of each supported game gesture."""
    image_path = FIXTURES_DIR / f"{expected_move}.jpg"

    result = recognize_gesture(
        image_path.read_bytes(),
        recognizer,
    )

    assert result["move"] == expected_move
    assert isinstance(result["confidence"], float)
    threshold = (
        PAPER_CONFIDENCE_THRESHOLD if expected_move == "paper" else CONFIDENCE_THRESHOLD
    )

    assert threshold <= result["confidence"] <= 1.0


@pytest.mark.parametrize(
    "filename",
    ["invalid.jpg", "nohand.jpg", "twohands.jpg"],
    ids=["unsupported-gesture", "no-hand", "multiple-hands"],
)
def test_real_invalid_gesture(recognizer, filename):
    """Verify rejection of photographs without one valid gesture."""
    image_path = FIXTURES_DIR / filename

    result = recognize_gesture(
        image_path.read_bytes(),
        recognizer,
    )

    assert result["move"] is None

    confidence = result["confidence"]

    assert confidence is None or 0.0 <= confidence <= 1.0
