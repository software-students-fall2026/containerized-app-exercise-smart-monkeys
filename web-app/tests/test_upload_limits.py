"""Tests for decoded image limits at the Flask upload boundary."""

from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image

from app import app, MAX_IMAGE_SIZE


def make_jpeg(width, height):
    """Generate a compressed JPEG with the requested dimensions."""
    buffer = BytesIO()

    with Image.new("RGB", (width, height), color="white") as image:
        image.save(buffer, format="JPEG")

    return buffer.getvalue()


@pytest.mark.parametrize(
    "width, expected_status",
    [
        (1999, 202),
        (2000, 202),
        (2001, 400),
    ],
    ids=["below-limit", "at-limit", "above-limit"],
)
def test_upload_pixel_boundary(width, expected_status):
    """Verify image dimensions before database storage."""
    image_data = make_jpeg(width, 2000)

    assert len(image_data) < MAX_IMAGE_SIZE

    with patch("app.store_round") as mock_store:
        with app.test_client() as client:
            response = client.post(
                "/api/rounds",
                data={
                    "image": (BytesIO(image_data), "photo.jpg"),
                },
                content_type="multipart/form-data",
            )

        assert response.status_code == expected_status

        if expected_status == 202:
            mock_store.assert_called_once()
            assert response.get_json()["status"] == "pending"
        else:
            mock_store.assert_not_called()
            assert response.get_json() == {"error": "Invalid JPEG image"}
