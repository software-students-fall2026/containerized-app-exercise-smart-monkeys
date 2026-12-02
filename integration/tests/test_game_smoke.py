"""Ensure integration checks fail when a worker or result API is broken."""

from unittest.mock import patch

import pytest

from game_smoke_test import (
    check_invalid_result,
    check_valid_result,
    expected_statistics,
    submit_and_wait,
)


def test_missing_worker_times_out():
    """A permanently pending round must never count as a successful check."""
    pending = {"id": "test", "status": "pending"}
    with (
        patch(
            "game_smoke_test.request_json", side_effect=[(202, pending), (200, pending)]
        ),
        patch("game_smoke_test.time.monotonic", side_effect=[0, 0, 61]),
        patch("game_smoke_test.time.sleep"),
    ):
        with pytest.raises(AssertionError, match="Worker did not finish"):
            submit_and_wait(b"jpeg")


def test_result_api_failure():
    """An unavailable result endpoint must fail instead of being ignored."""
    with patch(
        "game_smoke_test.request_json",
        side_effect=[
            (202, {"id": "test", "status": "pending"}),
            (503, {"error": "Database unavailable"}),
        ],
    ):
        with pytest.raises(AssertionError, match="Database unavailable"):
            submit_and_wait(b"jpeg")


@pytest.mark.parametrize("terminal", ["completed", "invalid", "failed"])
def test_processing_reaches_terminal_state(terminal):
    """Keep polling during processing and return every terminal state promptly."""
    result = {"id": "test", "status": terminal}
    with (
        patch(
            "game_smoke_test.request_json",
            side_effect=[
                (202, {"id": "test", "status": "pending"}),
                (200, {"id": "test", "status": "processing"}),
                (200, result),
            ],
        ) as request,
        patch("game_smoke_test.time.sleep") as sleep,
    ):
        assert submit_and_wait(b"jpeg") == result
        assert request.call_count == 3
        sleep.assert_called_once_with(1)


@pytest.mark.parametrize(
    "player,computer,outcome",
    [
        ("rock", "rock", "draw"),
        ("rock", "paper", "loss"),
        ("rock", "scissors", "win"),
        ("paper", "rock", "win"),
        ("paper", "paper", "draw"),
        ("paper", "scissors", "loss"),
        ("scissors", "rock", "loss"),
        ("scissors", "paper", "win"),
        ("scissors", "scissors", "draw"),
    ],
)
def test_valid_result_outcomes(player, computer, outcome):
    """Verify every possible combination of game moves."""
    result = {
        "status": "completed",
        "player_move": player,
        "computer_move": computer,
        "confidence": 0.95,
        "outcome": outcome,
        "error": None,
    }

    check_valid_result(result, player)


@pytest.mark.parametrize(
    "move,confidence",
    [
        ("rock", 0.69),
        ("paper", 0.49),
        ("scissors", 0.69),
    ],
)
def test_rejects_low_confidence_result(move, confidence):
    """Ensure results below gesture-specific thresholds fail."""
    result = {
        "status": "completed",
        "player_move": move,
        "computer_move": move,
        "confidence": confidence,
        "outcome": "draw",
        "error": None,
    }

    with pytest.raises(AssertionError):
        check_valid_result(result, move)


def test_accepts_calibrated_paper_confidence():
    """Ensure valid paper recognition can use the lower threshold."""
    result = {
        "status": "completed",
        "player_move": "paper",
        "computer_move": "rock",
        "confidence": 0.50,
        "outcome": "win",
        "error": None,
    }

    check_valid_result(result, "paper")


def test_rejects_incorrect_outcome():
    """Ensure incorrect winner determination fails validation."""
    result = {
        "status": "completed",
        "player_move": "rock",
        "computer_move": "scissors",
        "confidence": 0.95,
        "outcome": "loss",
        "error": None,
    }

    with pytest.raises(AssertionError):
        check_valid_result(result, "rock")


def test_invalid_result_validation():
    """Verify invalid gestures have no move or outcome."""
    result = {
        "status": "invalid",
        "player_move": None,
        "outcome": None,
        "error": "No valid gesture detected",
    }

    check_invalid_result(result)

    result["outcome"] = "win"

    with pytest.raises(AssertionError):
        check_invalid_result(result)


def test_expected_statistics_multiple_rounds():
    """Count completed rounds and exclude unsuccessful submissions."""
    results = [
        {"status": "completed", "outcome": "win"},
        {"status": "completed", "outcome": "win"},
        {"status": "completed", "outcome": "loss"},
        {"status": "completed", "outcome": "draw"},
        {"status": "invalid", "outcome": None},
        {"status": "failed", "outcome": None},
        {"status": "pending", "outcome": None},
    ]

    assert expected_statistics(results) == {
        "wins": 2,
        "losses": 1,
        "draws": 1,
        "total": 4,
    }


def test_expected_statistics_no_completed_rounds():
    """Ensure unsuccessful rounds do not change the scoreboard."""
    results = [
        {"status": "invalid", "outcome": None},
        {"status": "failed", "outcome": None},
    ]

    assert expected_statistics(results) == {
        "wins": 0,
        "losses": 0,
        "draws": 0,
        "total": 0,
    }
