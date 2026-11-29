"""Exercise real HTTP, MongoDB and ML processing in a disposable Compose stack."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import time
from uuid import uuid4

from PIL import Image
from pymongo import MongoClient
from web_smoke_test import request_json

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000").rstrip("/")


def submit_and_wait(image_bytes):
    """Submit one JPEG and wait for the worker, failing if it never finishes."""
    boundary = uuid4().hex
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; '
            'filename="test.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'
        ).encode()
        + image_bytes
        + f"\r\n--{boundary}--\r\n".encode()
    )
    status, submitted = request_json(
        f"{BASE_URL}/api/rounds",
        body,
        {"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert status == 202 and submitted["status"] == "pending", submitted
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status, result = request_json(f"{BASE_URL}/api/rounds/{submitted['id']}")
        assert status == 200, result
        if result["status"] not in ("pending", "processing"):
            return result
        time.sleep(1)
    raise AssertionError(f"Worker did not finish round {submitted['id']}")


def check_results(results):
    """Verify public results, history, statistics and image removal in MongoDB."""
    status, history = request_json(f"{BASE_URL}/api/rounds")
    assert status == 200, history
    status, stats = request_json(f"{BASE_URL}/api/stats")
    assert status == 200, stats
    expected = {"wins": 0, "losses": 0, "draws": 0, "total": 1}
    expected[
        {"win": "wins", "loss": "losses", "draw": "draws"}[results[0]["outcome"]]
    ] = 1
    assert stats == expected, (stats, expected)
    with MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=5000) as client:
        rounds = client.get_default_database()["rounds"]
        for saved in results:
            status, current = request_json(f"{BASE_URL}/api/rounds/{saved['id']}")
            assert status == 200 and current == saved, (status, current, saved)
            assert saved in history["rounds"] and "image" not in saved, history
            document = rounds.find_one({"_id": saved["id"]})
            assert document is not None and "image" not in document, document
            assert document["status"] == saved["status"]
            assert saved["created_at"] and saved["finished_at"]


def main():
    """Save expected results before recreation, or verify them afterward."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["run", "verify"])
    parser.add_argument("--image", type=Path)
    parser.add_argument("--snapshot", type=Path, default=Path("/tmp/game-results.json"))
    args = parser.parse_args()
    if args.phase == "run":
        if args.image is None:
            parser.error("run requires --image with the known scissors JPEG")
        valid = submit_and_wait(args.image.read_bytes())
        assert (
            valid["status"] == "completed" and valid["player_move"] == "scissors"
        ), valid
        assert 0.70 <= valid["confidence"] <= 1 and valid["error"] is None, valid
        outcomes = {"rock": "loss", "paper": "win", "scissors": "draw"}
        assert valid["outcome"] == outcomes[valid["computer_move"]], valid
        blank = BytesIO()
        Image.new("RGB", (128, 128), "white").save(blank, format="JPEG")
        invalid = submit_and_wait(blank.getvalue())
        assert invalid["status"] == "invalid" and invalid["error"], invalid
        assert invalid["outcome"] is None and invalid["player_move"] is None, invalid
        results = [valid, invalid]
        args.snapshot.write_text(json.dumps(results), encoding="utf-8")
    else:
        results = json.loads(args.snapshot.read_text(encoding="utf-8"))
    check_results(results)
    if args.phase == "verify":
        with MongoClient(
            os.environ["MONGO_URI"], serverSelectionTimeoutMS=5000
        ) as client:
            client.get_default_database()["rounds"].delete_many(
                {"_id": {"$in": [item["id"] for item in results]}}
            )
    print(f"PASS: {args.phase} real ML results, history, statistics and image cleanup")


if __name__ == "__main__":
    main()
