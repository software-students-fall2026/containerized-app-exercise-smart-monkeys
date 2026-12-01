"""Verify interrupted round recovery in a disposable Compose stack."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import time

from bson import json_util
from pymongo import MongoClient


from web_smoke_test import request_json

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000").rstrip("/")

RECOVERY_TIMEOUT = 60
POLL_INTERVAL = 1


def seed_interrupted_round(collection, round_id, image_bytes):
    """Insert a round that simulates interrupted ML processing."""
    document = {
        "_id": round_id,
        "status": "processing",
        "created_at": datetime.now(timezone.utc),
        "image": image_bytes,
        "player_move": None,
        "computer_move": None,
        "confidence": None,
        "outcome": None,
        "error": None,
        "finished_at": None,
    }

    collection.insert_one(document)


def wait_for_recovered_round(round_id):
    """Wait for an interrupted round to reach a terminal state."""
    deadline = time.monotonic() + RECOVERY_TIMEOUT

    while time.monotonic() < deadline:
        status, result = request_json(f"{BASE_URL}/api/rounds/{round_id}")

        assert status == 200, (status, result)

        if result["status"] in ("completed", "invalid", "failed"):
            return result

        time.sleep(POLL_INTERVAL)

    raise AssertionError(f"Worker did not recover interrupted round {round_id}")


def verify_recovered_round(collection, round_id):
    """Verify successful recovery through the API and MongoDB."""
    result = wait_for_recovered_round(round_id)

    assert result["status"] == "completed", result
    assert result["player_move"] == "scissors", result
    assert 0.70 <= result["confidence"] <= 1.0, result
    assert result["error"] is None, result

    expected_outcomes = {
        "rock": "loss",
        "paper": "win",
        "scissors": "draw",
    }

    assert result["outcome"] == expected_outcomes[result["computer_move"]], result

    document = collection.find_one({"_id": round_id})

    assert document is not None, "Recovered round is missing"
    assert document["status"] == "completed", document
    assert "image" not in document, "Image was not removed"
    assert document["created_at"] is not None
    assert document["finished_at"] is not None

    for field in (
        "player_move",
        "computer_move",
        "confidence",
        "outcome",
        "error",
    ):
        assert document[field] == result[field], field

    print("PASS: interrupted round recovered successfully")


def seed_completed_round(collection, round_id):
    """Insert a completed round that recovery must not modify."""
    timestamp = datetime.now(timezone.utc)

    document = {
        "_id": round_id,
        "status": "completed",
        "created_at": timestamp,
        "player_move": "rock",
        "computer_move": "scissors",
        "confidence": 0.95,
        "outcome": "win",
        "error": None,
        "finished_at": timestamp,
    }

    collection.insert_one(document)


def main():
    """Seed or verify interrupted round recovery."""
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("phase", choices=["seed", "verify"])
    parser.add_argument("round_id")
    parser.add_argument("--image", type=Path)
    parser.add_argument(
        "--snapshot",
        type=Path,
        default=Path("/tmp/recovery-snapshot.json"),
    )

    args = parser.parse_args()

    if args.phase == "seed" and args.image is None:
        parser.error("seed requires --image")

    control_id = f"{args.round_id}-control"

    with MongoClient(
        os.environ["MONGO_URI"],
        serverSelectionTimeoutMS=5000,
    ) as client:
        collection = client.get_default_database()["rounds"]

        if args.phase == "seed":
            seed_interrupted_round(
                collection,
                args.round_id,
                args.image.read_bytes(),
            )

            seed_completed_round(collection, control_id)

            snapshot = {
                "interrupted": collection.find_one({"_id": args.round_id}),
                "control": collection.find_one({"_id": control_id}),
            }

            args.snapshot.write_text(
                json_util.dumps(snapshot),
                encoding="utf-8",
            )

            print("PASS: interrupted and control rounds seeded")

        else:
            snapshot = json_util.loads(args.snapshot.read_text(encoding="utf-8"))

            assert snapshot["interrupted"]["_id"] == args.round_id
            assert snapshot["control"]["_id"] == control_id

            verify_recovered_round(collection, args.round_id)

            recovered = collection.find_one({"_id": args.round_id})

            assert (
                recovered["created_at"] == snapshot["interrupted"]["created_at"]
            ), "Original creation timestamp changed"

            assert (
                recovered["finished_at"] >= recovered["created_at"]
            ), "Invalid completion timestamp"

            assert (
                collection.find_one({"_id": control_id}) == snapshot["control"]
            ), "Previously completed round was modified"

            collection.delete_many({"_id": {"$in": [args.round_id, control_id]}})

            args.snapshot.unlink()

            print("PASS: timestamps preserved")
            print("PASS: completed control round unchanged")
            print("PASS: recovery test records removed")


if __name__ == "__main__":
    main()
