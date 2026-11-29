"""Regression tests using real hand gesture photographs."""

from pathlib import Path

import pytest

from model import (
    CONFIDENCE_THRESHOLD,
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
    assert CONFIDENCE_THRESHOLD <= result["confidence"] <= 1.0
