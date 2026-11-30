"""Unit tests for the background game round worker."""

from unittest.mock import MagicMock, Mock, call, patch

import pytest
from pymongo.errors import ConnectionFailure

from worker import (
    run_worker,
    process_round,
    main,
    POLL_INTERVAL,
    ERROR_RETRY_INTERVAL,
)


def test_worker_processes_pending_round():
    """Verify that a claimed round is passed to the processor."""
    game_round = {"_id": "round-1", "status": "processing"}
    processor = Mock()

    with (
        patch("worker.claim_next_round") as mock_claim,
        patch("worker.recover_interrupted_rounds") as mock_recover,
    ):
        mock_recover.return_value = 0

        mock_claim.side_effect = [
            game_round,
            KeyboardInterrupt(),
        ]

        with pytest.raises(KeyboardInterrupt):
            run_worker(processor)

        processor.assert_called_once_with(game_round)
        assert mock_claim.call_count == 2
        mock_recover.assert_called_once_with()


def test_worker_waits_when_queue_is_empty():
    """Verify that the worker waits when no rounds are pending."""
    processor = Mock()

    with (
        patch("worker.claim_next_round") as mock_claim,
        patch("worker.time.sleep") as mock_sleep,
        patch("worker.recover_interrupted_rounds") as mock_recover,
    ):
        mock_recover.return_value = 0
        mock_claim.side_effect = [None, KeyboardInterrupt()]

        with pytest.raises(KeyboardInterrupt):
            run_worker(processor)

        mock_sleep.assert_called_once_with(POLL_INTERVAL)
        processor.assert_not_called()
        mock_recover.assert_called_once_with()


def test_worker_recovers_from_database_failure():
    """Verify that the worker retries after a database failure."""
    game_round = {"_id": "round-1", "status": "processing"}
    processor = Mock()

    with (
        patch("worker.claim_next_round") as mock_claim,
        patch("worker.time.sleep") as mock_sleep,
        patch("worker.LOGGER") as mock_logger,
        patch("worker.recover_interrupted_rounds") as mock_recover,
    ):
        mock_recover.return_value = 0

        mock_claim.side_effect = [
            ConnectionFailure("Database unavailable"),
            game_round,
            KeyboardInterrupt(),
        ]

        with pytest.raises(KeyboardInterrupt):
            run_worker(processor)

        mock_sleep.assert_called_once_with(ERROR_RETRY_INTERVAL)
        mock_logger.exception.assert_called_once()
        processor.assert_called_once_with(game_round)
        assert mock_claim.call_count == 3
        assert mock_recover.call_count == 2


def test_worker_handles_database_failure_during_processing():
    """Verify retry behavior when processing raises a database error."""
    game_round = {"_id": "round-1", "status": "processing"}
    processor = Mock(side_effect=ConnectionFailure("Update failed"))

    with (
        patch("worker.claim_next_round") as mock_claim,
        patch("worker.time.sleep") as mock_sleep,
        patch("worker.LOGGER") as mock_logger,
        patch("worker.recover_interrupted_rounds") as mock_recover,
    ):
        mock_recover.return_value = 0

        mock_claim.side_effect = [
            game_round,
            KeyboardInterrupt(),
        ]

        with pytest.raises(KeyboardInterrupt):
            run_worker(processor)

        processor.assert_called_once_with(game_round)
        mock_sleep.assert_called_once_with(ERROR_RETRY_INTERVAL)
        mock_logger.exception.assert_called_once()
        assert mock_recover.call_count == 2


def test_process_round_success():
    """Verify that a valid gesture produces a completed round."""
    game_round = {
        "_id": "round-1",
        "image": b"test-image",
    }
    recognizer = Mock()

    with (
        patch("worker.recognize_gesture") as mock_recognize,
        patch("worker.choose_computer_move") as mock_choose,
        patch("worker.complete_round") as mock_complete,
    ):
        mock_recognize.return_value = {
            "move": "rock",
            "confidence": 0.95,
        }
        mock_choose.return_value = "scissors"
        mock_complete.return_value = True

        process_round(game_round, recognizer)

        mock_recognize.assert_called_once_with(b"test-image", recognizer)
        mock_choose.assert_called_once_with()
        mock_complete.assert_called_once_with(
            "round-1",
            "rock",
            "scissors",
            0.95,
            "win",
        )


def test_process_round_invalid_gesture():
    """Verify that an unrecognized gesture invalidates the round."""
    game_round = {
        "_id": "round-1",
        "image": b"test-image",
    }
    recognizer = Mock()

    with (
        patch("worker.recognize_gesture") as mock_recognize,
        patch("worker.choose_computer_move") as mock_choose,
        patch("worker.invalidate_round") as mock_invalidate,
        patch("worker.complete_round") as mock_complete,
    ):
        mock_recognize.return_value = {
            "move": None,
            "confidence": None,
        }
        mock_invalidate.return_value = True

        process_round(game_round, recognizer)

        mock_invalidate.assert_called_once_with("round-1", "No valid gesture detected")
        mock_choose.assert_not_called()
        mock_complete.assert_not_called()


@pytest.mark.parametrize(
    "failing_function",
    ["recognize_gesture", "determine_winner"],
)
def test_process_round_unexpected_failure(failing_function):
    """Verify that unexpected processing errors mark rounds as failed."""
    game_round = {
        "_id": "round-1",
        "image": b"test-image",
    }
    recognizer = Mock()

    with (
        patch("worker.recognize_gesture") as mock_recognize,
        patch("worker.choose_computer_move") as mock_choose,
        patch("worker.determine_winner") as mock_winner,
        patch("worker.fail_round") as mock_fail,
        patch("worker.complete_round") as mock_complete,
        patch("worker.LOGGER") as mock_logger,
    ):
        mock_recognize.return_value = {
            "move": "rock",
            "confidence": 0.95,
        }
        mock_choose.return_value = "scissors"
        mock_winner.return_value = "win"
        mock_fail.return_value = True

        failing_functions = {
            "recognize_gesture": mock_recognize,
            "determine_winner": mock_winner,
        }

        failing_functions[failing_function].side_effect = RuntimeError(
            "Unexpected processing error"
        )

        process_round(game_round, recognizer)

        mock_fail.assert_called_once_with("round-1", "Gesture processing failed")
        mock_complete.assert_not_called()
        mock_logger.exception.assert_called_once()


def test_process_round_database_failure():
    """Verify that database errors propagate to the polling loop."""
    game_round = {
        "_id": "round-1",
        "image": b"test-image",
    }
    recognizer = Mock()

    with (
        patch("worker.recognize_gesture") as mock_recognize,
        patch("worker.choose_computer_move") as mock_choose,
        patch("worker.complete_round") as mock_complete,
        patch("worker.fail_round") as mock_fail,
    ):
        mock_recognize.return_value = {
            "move": "rock",
            "confidence": 0.95,
        }
        mock_choose.return_value = "scissors"

        mock_complete.side_effect = ConnectionFailure("Database unavailable")

        with pytest.raises(ConnectionFailure):
            process_round(game_round, recognizer)

        mock_complete.assert_called_once()
        mock_fail.assert_not_called()


def test_process_round_unsuccessful_update():
    """Verify that unsuccessful database updates produce a warning."""
    game_round = {
        "_id": "round-1",
        "image": b"test-image",
    }
    recognizer = Mock()

    with (
        patch("worker.recognize_gesture") as mock_recognize,
        patch("worker.choose_computer_move") as mock_choose,
        patch("worker.complete_round") as mock_complete,
        patch("worker.LOGGER") as mock_logger,
    ):
        mock_recognize.return_value = {
            "move": "rock",
            "confidence": 0.95,
        }
        mock_choose.return_value = "scissors"
        mock_complete.return_value = False

        process_round(game_round, recognizer)

        mock_logger.warning.assert_called_once_with(
            "Round %s could not be updated", "round-1"
        )


def test_main_initializes_recognizer():
    """Verify that the worker initializes and reuses one recognizer."""
    recognizer = Mock()
    context_manager = MagicMock()
    context_manager.__enter__.return_value = recognizer

    first_round = {"_id": "round-1"}
    second_round = {"_id": "round-2"}

    with (
        patch("worker.create_recognizer") as mock_create,
        patch("worker.run_worker") as mock_run,
        patch("worker.process_round") as mock_process,
    ):
        mock_create.return_value = context_manager

        main()

        mock_create.assert_called_once_with()
        mock_run.assert_called_once()

        processor = mock_run.call_args.args[0]

        processor(first_round)
        processor(second_round)

        assert mock_process.call_count == 2
        mock_process.assert_any_call(first_round, recognizer=recognizer)
        mock_process.assert_any_call(second_round, recognizer=recognizer)

        context_manager.__enter__.assert_called_once()
        context_manager.__exit__.assert_called_once()


def test_main_releases_recognizer_on_interrupt():
    """Verify that recognizer resources are released on interruption."""
    context_manager = MagicMock()

    with (
        patch("worker.create_recognizer") as mock_create,
        patch("worker.run_worker") as mock_run,
    ):
        mock_create.return_value = context_manager
        mock_run.side_effect = KeyboardInterrupt()

        with pytest.raises(KeyboardInterrupt):
            main()

        context_manager.__enter__.assert_called_once()
        context_manager.__exit__.assert_called_once()


def test_worker_recovers_interrupted_rounds_on_startup():
    """Verify that recovery occurs before claiming rounds."""
    processor = Mock()

    with (
        patch("worker.recover_interrupted_rounds") as mock_recover,
        patch("worker.claim_next_round") as mock_claim,
        patch("worker.LOGGER") as mock_logger,
    ):
        mock_recover.return_value = 2
        mock_claim.side_effect = KeyboardInterrupt()

        operations = Mock()
        operations.attach_mock(mock_recover, "recover")
        operations.attach_mock(mock_claim, "claim")

        with pytest.raises(KeyboardInterrupt):
            run_worker(processor)

        assert operations.mock_calls == [
            call.recover(),
            call.claim(),
        ]

        mock_logger.info.assert_called_once_with("Recovered %s interrupted rounds", 2)
        processor.assert_not_called()


def test_worker_retries_failed_recovery():
    """Verify that failed recovery is retried before claiming rounds."""
    processor = Mock()

    with (
        patch("worker.recover_interrupted_rounds") as mock_recover,
        patch("worker.claim_next_round") as mock_claim,
        patch("worker.time.sleep") as mock_sleep,
        patch("worker.LOGGER") as mock_logger,
    ):
        mock_recover.side_effect = [
            ConnectionFailure("Database unavailable"),
            2,
        ]
        mock_claim.side_effect = KeyboardInterrupt()

        operations = Mock()
        operations.attach_mock(mock_recover, "recover")
        operations.attach_mock(mock_sleep, "sleep")
        operations.attach_mock(mock_claim, "claim")

        with pytest.raises(KeyboardInterrupt):
            run_worker(processor)

        assert operations.mock_calls == [
            call.recover(),
            call.sleep(ERROR_RETRY_INTERVAL),
            call.recover(),
            call.claim(),
        ]

        mock_logger.exception.assert_called_once()
        mock_logger.info.assert_called_once_with("Recovered %s interrupted rounds", 2)
        processor.assert_not_called()


def test_worker_reprocesses_interrupted_round():
    """Verify that a recovered round can be processed again."""
    game_round = {"_id": "round-1", "status": "processing"}

    processor = Mock(
        side_effect=[
            ConnectionFailure("Update failed"),
            None,
        ]
    )

    with (
        patch("worker.recover_interrupted_rounds") as mock_recover,
        patch("worker.claim_next_round") as mock_claim,
        patch("worker.time.sleep") as mock_sleep,
        patch("worker.LOGGER") as mock_logger,
    ):
        mock_recover.side_effect = [0, 1]

        mock_claim.side_effect = [
            game_round,
            game_round,
            KeyboardInterrupt(),
        ]

        operations = Mock()
        operations.attach_mock(mock_recover, "recover")
        operations.attach_mock(mock_claim, "claim")
        operations.attach_mock(processor, "process")
        operations.attach_mock(mock_sleep, "sleep")

        with pytest.raises(KeyboardInterrupt):
            run_worker(processor)

        assert operations.mock_calls == [
            call.recover(),
            call.claim(),
            call.process(game_round),
            call.sleep(ERROR_RETRY_INTERVAL),
            call.recover(),
            call.claim(),
            call.process(game_round),
            call.claim(),
        ]

        mock_logger.exception.assert_called_once()
        mock_logger.info.assert_called_once_with("Recovered %s interrupted rounds", 1)
