"""Ensure integration checks fail when a worker or result API is broken."""

from unittest.mock import patch

import pytest

from game_smoke_test import submit_and_wait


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
