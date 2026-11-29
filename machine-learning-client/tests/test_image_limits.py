"""Tests for ML image payload and dimension validation."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from model import MAX_IMAGE_SIZE, recognize_gesture


@pytest.mark.parametrize(
    "image_data",
    [
        None,
        "not bytes",
        b"",
        b"x" * (MAX_IMAGE_SIZE + 1),
    ],
    ids=["missing", "non-binary", "empty", "oversized"],
)
def test_invalid_image_payload(image_data):
    """Reject invalid payloads before inference."""
    recognizer = Mock()

    assert recognize_gesture(image_data, recognizer) == {
        "move": None,
        "confidence": None,
    }

    recognizer.recognize.assert_not_called()


@pytest.mark.parametrize(
    "width, should_infer",
    [(2000, True), (2001, False)],
    ids=["pixel-limit", "above-pixel-limit"],
)
def test_image_dimensions(width, should_infer):
    """Verify the decoded image size boundary."""
    buffer = BytesIO()

    with Image.new("RGB", (width, 2000)) as image:
        image.save(buffer, format="JPEG")

    image_data = buffer.getvalue()

    assert len(image_data) < MAX_IMAGE_SIZE

    recognizer = Mock()
    recognizer.recognize.return_value = SimpleNamespace(
        hand_landmarks=[],
        gestures=[],
    )

    assert recognize_gesture(image_data, recognizer) == {
        "move": None,
        "confidence": None,
    }

    if should_infer:
        recognizer.recognize.assert_called_once()
    else:
        recognizer.recognize.assert_not_called()
