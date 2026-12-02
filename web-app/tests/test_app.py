"""Unit tests for the MonkeyMoves Flask application."""

from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import patch
from uuid import UUID

from PIL import Image
from pymongo.errors import ConnectionFailure

from app import app, MAX_IMAGE_SIZE


def test_health_success():
    """Verify health response when MongoDB is available."""
    with patch("app.check_connection") as mock_check:
        mock_check.return_value = True

        with app.test_client() as client:
            response = client.get("/health")

            assert response.status_code == 200
            assert response.get_json() == {"status": "ok"}

        mock_check.assert_called_once_with()


def test_health_database_unavailable():
    """Verify health response when MongoDB is unavailable."""
    with patch("app.check_connection") as mock_check:
        mock_check.return_value = False

        with app.test_client() as client:
            response = client.get("/health")

            assert response.status_code == 503
            assert response.get_json() == {"status": "unavailable"}

        mock_check.assert_called_once_with()


def test_submit_round_missing_image():
    """Reject requests without an image."""
    with app.test_client() as client:
        response = client.post("/api/rounds")

        assert response.status_code == 400
        assert response.get_json() == {"error": "Image is required"}


def test_submit_round_empty_filename():
    """Reject uploads without a filename."""
    with app.test_client() as client:
        response = client.post(
            "/api/rounds",
            data={"image": (BytesIO(b""), "")},
            content_type="multipart/form-data",
        )

        assert response.status_code == 400


def test_submit_round_non_jpeg():
    """Reject images that are not JPEG files."""
    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, format="PNG")
    image.seek(0)

    with app.test_client() as client:
        response = client.post(
            "/api/rounds",
            data={"image": (image, "photo.png")},
            content_type="multipart/form-data",
        )

        assert response.status_code == 400
        assert response.get_json() == {"error": "Only JPEG images are accepted"}


def test_submit_round_corrupted_jpeg():
    """Reject invalid JPEG content."""
    with app.test_client() as client:
        response = client.post(
            "/api/rounds",
            data={"image": (BytesIO(b"not a real image"), "photo.jpg")},
            content_type="multipart/form-data",
        )

        assert response.status_code == 400
        assert response.get_json() == {"error": "Invalid JPEG image"}


def test_submit_round_oversized_image():
    """Reject images exceeding the maximum upload size."""
    image = BytesIO(b"x" * (MAX_IMAGE_SIZE + 1))

    with app.test_client() as client:
        response = client.post(
            "/api/rounds",
            data={"image": (image, "large.jpg")},
            content_type="multipart/form-data",
        )

        assert response.status_code == 413
        assert response.get_json() == {"error": "Image exceeds 1 MiB limit"}


def test_submit_round_valid_jpeg():
    """Verify successful submission of a valid JPEG."""
    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, format="JPEG")
    image_data = image.getvalue()
    image.seek(0)

    with patch("app.store_round") as mock_store:
        with app.test_client() as client:
            response = client.post(
                "/api/rounds",
                data={"image": (image, "photo.jpg")},
                content_type="multipart/form-data",
            )

        assert response.status_code == 202

        result = response.get_json()

        assert result["status"] == "pending"
        assert str(UUID(result["id"])) == result["id"]

        mock_store.assert_called_once()

        document = mock_store.call_args.args[0]

        assert document["_id"] == result["id"]
        assert document["status"] == "pending"
        assert document["image"] == image_data


def test_submit_round_database_failure():
    """Return 503 when round storage fails."""
    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, format="JPEG")
    image.seek(0)

    with patch("app.store_round") as mock_store:
        mock_store.side_effect = ConnectionFailure()

        with app.test_client() as client:
            response = client.post(
                "/api/rounds",
                data={"image": (image, "photo.jpg")},
                content_type="multipart/form-data",
            )

        assert response.status_code == 503
        assert response.get_json() == {"error": "Database unavailable"}

        mock_store.assert_called_once()


def test_submit_round_oversized_request():
    """Reject requests exceeding the HTTP upload limit."""
    image = BytesIO(b"x" * (app.config["MAX_CONTENT_LENGTH"] + 1))

    with app.test_client() as client:
        response = client.post(
            "/api/rounds",
            data={"image": (image, "large.jpg")},
            content_type="multipart/form-data",
        )

        assert response.status_code == 413
        assert response.get_json() == {"error": "Request exceeds upload limit"}


def test_retrieve_round_completed():
    """Verify retrieval of a completed round."""
    timestamp = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)

    document = {
        "_id": "completed-round",
        "status": "completed",
        "player_move": "paper",
        "computer_move": "rock",
        "confidence": 0.95,
        "outcome": "win",
        "error": None,
        "created_at": timestamp,
        "finished_at": timestamp,
    }

    with patch("app.get_round", return_value=document) as mock_get:
        with app.test_client() as client:
            response = client.get("/api/rounds/completed-round")

        assert response.status_code == 200
        assert response.get_json() == {
            "id": "completed-round",
            "status": "completed",
            "player_move": "paper",
            "computer_move": "rock",
            "confidence": 0.95,
            "outcome": "win",
            "error": None,
            "created_at": "2026-11-27T12:00:00+00:00",
            "finished_at": "2026-11-27T12:00:00+00:00",
        }

        mock_get.assert_called_once_with("completed-round")


def test_retrieve_round_pending():
    """Verify retrieval of a pending round."""
    document = {
        "_id": "round-456",
        "status": "pending",
        "created_at": datetime(2026, 11, 27, 12, 0),
    }

    with patch("app.get_round", return_value=document):
        with app.test_client() as client:
            response = client.get("/api/rounds/round-456")

        assert response.status_code == 200

        result = response.get_json()

        assert result["id"] == "round-456"
        assert result["status"] == "pending"
        assert result["player_move"] is None
        assert result["computer_move"] is None
        assert result["confidence"] is None
        assert result["outcome"] is None
        assert result["error"] is None
        assert result["finished_at"] is None
        assert result["created_at"] == "2026-11-27T12:00:00+00:00"


def test_retrieve_round_excludes_image():
    """Ensure binary image data is never exposed."""
    document = {
        "_id": "round-789",
        "status": "pending",
        "image": b"private image data",
    }

    with patch("app.get_round", return_value=document):
        with app.test_client() as client:
            response = client.get("/api/rounds/round-789")

        assert response.status_code == 200
        assert "image" not in response.get_json()
        assert "_id" not in response.get_json()


def test_retrieve_round_not_found():
    """Return 404 when the requested round does not exist."""
    with patch("app.get_round", return_value=None) as mock_get:
        with app.test_client() as client:
            response = client.get("/api/rounds/nonexistent-id")

        assert response.status_code == 404
        assert response.get_json() == {"error": "Round not found"}

        mock_get.assert_called_once_with("nonexistent-id")


def test_retrieve_round_database_failure():
    """Return 503 when round retrieval fails."""
    with patch("app.get_round") as mock_get:
        mock_get.side_effect = ConnectionFailure()

        with app.test_client() as client:
            response = client.get("/api/rounds/round-123")

        assert response.status_code == 503
        assert response.get_json() == {"error": "Database unavailable"}

        mock_get.assert_called_once_with("round-123")


def test_round_history_success():
    """Verify retrieval of recent game rounds."""
    timestamp = datetime(2026, 11, 28, 10, 0, tzinfo=timezone.utc)

    documents = [
        {
            "_id": "history-new",
            "status": "pending",
            "created_at": timestamp,
        },
        {
            "_id": "history-old",
            "status": "completed",
            "outcome": "draw",
        },
    ]

    with patch("app.list_rounds", return_value=documents) as mock_list:
        with app.test_client() as client:
            response = client.get("/api/rounds")

        assert response.status_code == 200

        rounds = response.get_json()["rounds"]

        assert len(rounds) == 2
        assert rounds[0]["id"] == "history-new"
        assert rounds[0]["status"] == "pending"
        assert rounds[0]["created_at"] == "2026-11-28T10:00:00+00:00"
        assert rounds[1]["id"] == "history-old"
        assert rounds[1]["outcome"] == "draw"

        mock_list.assert_called_once_with(limit=20)


def test_round_history_empty():
    """Verify an empty history returns an empty list."""
    with patch("app.list_rounds", return_value=[]):
        with app.test_client() as client:
            response = client.get("/api/rounds")

        assert response.status_code == 200
        assert response.get_json() == {"rounds": []}


def test_round_history_excludes_image():
    """Verify history does not expose stored image data."""
    documents = [
        {
            "_id": "private-history-round",
            "status": "processing",
            "image": b"private-image-data",
        }
    ]

    with patch("app.list_rounds", return_value=documents):
        with app.test_client() as client:
            response = client.get("/api/rounds")

        assert response.status_code == 200

        result = response.get_json()["rounds"][0]

        assert "image" not in result
        assert "_id" not in result
        assert result["id"] == "private-history-round"


def test_round_history_database_failure():
    """Verify history handles database connection failures."""
    with patch("app.list_rounds", side_effect=ConnectionFailure):
        with app.test_client() as client:
            response = client.get("/api/rounds")

        assert response.status_code == 503
        assert response.get_json() == {"error": "Database unavailable"}


def test_stats_success():
    """Verify retrieval of completed game statistics."""
    statistics = {
        "wins": 7,
        "losses": 4,
        "draws": 3,
        "total": 14,
    }

    with patch("app.get_stats", return_value=statistics) as mock_stats:
        with app.test_client() as client:
            response = client.get("/api/stats")

        assert response.status_code == 200
        assert response.get_json() == statistics

        mock_stats.assert_called_once_with()


def test_stats_empty():
    """Verify statistics when no games have been completed."""
    statistics = dict.fromkeys(("wins", "losses", "draws", "total"), 0)

    with patch("app.get_stats", return_value=statistics):
        with app.test_client() as client:
            response = client.get("/api/stats")

        assert response.status_code == 200
        assert response.get_json() == statistics


def test_stats_database_failure():
    """Verify statistics handle database connection failures."""
    with patch("app.get_stats", side_effect=ConnectionFailure):
        with app.test_client() as client:
            response = client.get("/api/stats")

        assert response.status_code == 503
        assert response.get_json() == {"error": "Database unavailable"}


def test_game_homepage():
    """Verify the interactive game interface loads correctly."""
    with app.test_client() as client:
        response = client.get("/")

        assert response.status_code == 200
        assert response.mimetype == "text/html"
        assert b"MonkeyMoves" in response.data
        assert b'id="webcam"' in response.data
        assert b'id="start-camera"' in response.data
        assert b'id="play-round"' in response.data
        assert b'id="stop-camera"' in response.data
        assert b'id="capture-canvas"' in response.data
        assert b'id="capture-btn"' not in response.data
        assert b'id="submit-gesture"' not in response.data

        # The player should appear before the computer.
        assert response.data.index(b'id="webcam"') < response.data.index(
            b'id="computer-move"'
        )


def test_homepage_dashboard():
    """Verify all required scoreboard and game elements exist."""
    with app.test_client() as client:
        response = client.get("/")

        assert response.status_code == 200

        for element_id in (
            "player-move",
            "computer-move",
            "round-outcome",
            "round-message",
            "confidence",
            "camera-status",
            "stat-wins",
            "stat-losses",
            "stat-draws",
            "stat-total",
            "round-history",
        ):
            assert f'id="{element_id}"'.encode() in response.data


def test_frontend_static_assets():
    """Verify the game stylesheet and JavaScript are served."""
    with app.test_client() as client:
        homepage = client.get("/")
        stylesheet = client.get("/static/style.css")
        javascript = client.get("/static/camera.js")

        assert b"/static/style.css" in homepage.data
        assert b"/static/camera.js" in homepage.data

        assert stylesheet.status_code == 200
        assert javascript.status_code == 200

        assert stylesheet.mimetype == "text/css"
        assert b"playRound" in javascript.data
        assert b"scaleX(-1)" in stylesheet.data
