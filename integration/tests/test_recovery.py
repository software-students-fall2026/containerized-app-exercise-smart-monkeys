"""Tests for interrupted round recovery integration checks."""

from datetime import datetime
from unittest.mock import Mock, patch

import pytest


from check_recovery import (
    seed_interrupted_round,
    seed_completed_round,
    wait_for_recovered_round,
    verify_recovered_round,
)


def test_seed_interrupted_round():
    """Verify that an interrupted round has the expected structure."""
    collection = Mock()
    image_bytes = b"test-jpeg"

    seed_interrupted_round(collection, "test-round", image_bytes)

    collection.insert_one.assert_called_once()

    document = collection.insert_one.call_args.args[0]

    assert document["_id"] == "test-round"
    assert document["status"] == "processing"
    assert document["image"] == image_bytes
    assert isinstance(document["created_at"], datetime)
    assert document["created_at"].utcoffset().total_seconds() == 0

    assert document["player_move"] is None
    assert document["computer_move"] is None
    assert document["confidence"] is None
    assert document["outcome"] is None
    assert document["error"] is None
    assert document["finished_at"] is None


def test_seed_completed_round():
    """Verify the completed control record is correctly constructed."""
    collection = Mock()

    seed_completed_round(collection, "control-round")

    collection.insert_one.assert_called_once()

    document = collection.insert_one.call_args.args[0]

    assert document["_id"] == "control-round"
    assert document["status"] == "completed"
    assert document["player_move"] == "rock"
    assert document["computer_move"] == "scissors"
    assert document["confidence"] == 0.95
    assert document["outcome"] == "win"
    assert document["error"] is None
    assert "image" not in document
    assert isinstance(document["created_at"], datetime)
    assert document["created_at"] == document["finished_at"]


def test_wait_for_recovered_round():
    """Verify polling continues until the round is completed."""
    processing = {"status": "processing"}
    pending = {"status": "pending"}
    completed = {"status": "completed"}

    with (
        patch(
            "check_recovery.request_json",
            side_effect=[
                (200, processing),
                (200, pending),
                (200, completed),
            ],
        ) as request,
        patch("check_recovery.time.sleep") as sleep,
    ):
        assert wait_for_recovered_round("test-round") == completed
        assert request.call_count == 3
        assert sleep.call_count == 2


def test_recovery_timeout():
    """Verify that an interrupted round cannot wait indefinitely."""
    with (
        patch(
            "check_recovery.request_json",
            return_value=(200, {"status": "processing"}),
        ),
        patch(
            "check_recovery.time.monotonic",
            side_effect=[0, 0, 61],
        ),
        patch("check_recovery.time.sleep"),
    ):
        with pytest.raises(
            AssertionError,
            match="Worker did not recover interrupted round",
        ):
            wait_for_recovered_round("test-round")


def test_recovery_api_failure():
    """Verify that an unavailable API causes the recovery check to fail."""
    with patch(
        "check_recovery.request_json",
        return_value=(503, {"error": "Database unavailable"}),
    ):
        with pytest.raises(
            AssertionError,
            match="Database unavailable",
        ):
            wait_for_recovered_round("test-round")


def make_completed_result():
    """Return a valid completed API result for testing."""
    return {
        "status": "completed",
        "player_move": "scissors",
        "computer_move": "paper",
        "confidence": 0.95,
        "outcome": "win",
        "error": None,
    }


def test_verify_recovered_round():
    """Verify a successfully recovered round passes all checks."""
    collection = Mock()
    result = make_completed_result()

    collection.find_one.return_value = {
        **result,
        "_id": "test-round",
        "created_at": datetime(2026, 1, 1),
        "finished_at": datetime(2026, 1, 2),
    }

    with patch(
        "check_recovery.wait_for_recovered_round",
        return_value=result,
    ):
        verify_recovered_round(collection, "test-round")

    collection.find_one.assert_called_once_with({"_id": "test-round"})


def test_verify_rejects_stored_image():
    """Reject a recovered round whose image was not removed."""
    collection = Mock()
    result = make_completed_result()

    collection.find_one.return_value = {
        **result,
        "image": b"test-jpeg",
        "created_at": datetime(2026, 1, 1),
        "finished_at": datetime(2026, 1, 2),
    }

    with patch(
        "check_recovery.wait_for_recovered_round",
        return_value=result,
    ):
        with pytest.raises(
            AssertionError,
            match="Image was not removed",
        ):
            verify_recovered_round(collection, "test-round")


def test_verify_rejects_inconsistent_database_result():
    """Reject disagreement between the API and MongoDB."""
    collection = Mock()
    result = make_completed_result()

    collection.find_one.return_value = {
        **result,
        "confidence": 0.80,
        "created_at": datetime(2026, 1, 1),
        "finished_at": datetime(2026, 1, 2),
    }

    with patch(
        "check_recovery.wait_for_recovered_round",
        return_value=result,
    ):
        with pytest.raises(AssertionError, match="confidence"):
            verify_recovered_round(collection, "test-round")


@pytest.mark.parametrize(
    "field, value",
    [
        ("status", "failed"),
        ("status", "invalid"),
        ("player_move", "rock"),
        ("confidence", 0.50),
        ("confidence", 1.10),
        ("outcome", "loss"),
        ("error", "Processing failed"),
    ],
)
def test_verify_rejects_invalid_result(field, value):
    """Reject unsuccessful or inconsistent recovery results."""
    collection = Mock()
    result = make_completed_result()
    result[field] = value

    with patch(
        "check_recovery.wait_for_recovered_round",
        return_value=result,
    ):
        with pytest.raises(AssertionError):
            verify_recovered_round(collection, "test-round")

    collection.find_one.assert_not_called()
