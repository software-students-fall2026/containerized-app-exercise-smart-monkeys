"""Background worker for processing pending game rounds."""

import logging
import time
from functools import partial

from pymongo.errors import PyMongoError

from game import choose_computer_move, determine_winner
from ml_db import (
    claim_next_round,
    complete_round,
    invalidate_round,
    fail_round,
    recover_interrupted_rounds,
)
from model import create_recognizer, recognize_gesture

LOGGER = logging.getLogger(__name__)

POLL_INTERVAL = 1.0
ERROR_RETRY_INTERVAL = 5.0


def process_round(game_round, recognizer):
    """Process a claimed game round and store its outcome."""
    round_id = game_round["_id"]
    computer_move = None
    outcome = None

    try:
        recognition = recognize_gesture(game_round["image"], recognizer)

        player_move = recognition["move"]
        confidence = recognition["confidence"]

        if player_move is not None:
            computer_move = choose_computer_move()
            outcome = determine_winner(player_move, computer_move)

    except Exception:  # pylint: disable=broad-exception-caught
        LOGGER.exception("Processing failed for round %s", round_id)
        updated = fail_round(round_id, "Gesture processing failed")

    else:
        if player_move is None:
            updated = invalidate_round(round_id, "No valid gesture detected")
        else:
            updated = complete_round(
                round_id,
                player_move,
                computer_move,
                confidence,
                outcome,
            )

    if not updated:
        LOGGER.warning("Round %s could not be updated", round_id)


def run_worker(round_processor):
    """Continuously claim and process pending game rounds."""
    recovery_required = True

    while True:
        try:
            if recovery_required:
                recovered_count = recover_interrupted_rounds()

                if recovered_count:
                    LOGGER.info(
                        "Recovered %s interrupted rounds",
                        recovered_count,
                    )

                recovery_required = False

            game_round = claim_next_round()

            if game_round is None:
                time.sleep(POLL_INTERVAL)
                continue

            round_processor(game_round)

        except PyMongoError:
            recovery_required = True
            LOGGER.exception("Database operation failed")
            time.sleep(ERROR_RETRY_INTERVAL)


def main():
    """Initialize the gesture recognizer and start the worker."""
    logging.basicConfig(level=logging.INFO)

    LOGGER.info("Starting ML worker")

    with create_recognizer() as recognizer:
        round_processor = partial(process_round, recognizer=recognizer)
        run_worker(round_processor)


if __name__ == "__main__":
    main()
