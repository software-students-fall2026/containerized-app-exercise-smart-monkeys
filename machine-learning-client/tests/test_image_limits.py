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


def make_test_jpeg():
    """Generate a small valid JPEG for payload validation tests."""
    buffer = BytesIO()

    with Image.new("RGB", (100, 100), color="white") as image:
        image.save(buffer, format="JPEG")

    return buffer.getvalue()


def test_truncated_jpeg():
    """Reject incomplete JPEG data before inference."""
    image_data = make_test_jpeg()[:-64]
    recognizer = Mock()

    assert recognize_gesture(image_data, recognizer) == {
        "move": None,
        "confidence": None,
    }

    recognizer.recognize.assert_not_called()


def test_bytearray_payload():
    """Verify that valid mutable binary payloads reach inference."""
    image_data = bytearray(make_test_jpeg())
    recognizer = Mock()
    recognizer.recognize.return_value = SimpleNamespace(
        hand_landmarks=[],
        gestures=[],
    )

    assert recognize_gesture(image_data, recognizer) == {
        "move": None,
        "confidence": None,
    }

    recognizer.recognize.assert_called_once()


@pytest.mark.parametrize(
    "limit_offset, should_infer",
    [(0, True), (-1, False)],
    ids=["exact-byte-limit", "above-byte-limit"],
)
def test_payload_size_boundary(monkeypatch, limit_offset, should_infer):
    """Verify acceptance and rejection at the payload boundary."""
    image_data = make_test_jpeg()

    monkeypatch.setattr(
        "model.MAX_IMAGE_SIZE",
        len(image_data) + limit_offset,
    )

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
