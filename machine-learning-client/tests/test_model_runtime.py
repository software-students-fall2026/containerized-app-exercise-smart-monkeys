"""Exercise the downloaded model with real CPU inference."""

from io import BytesIO

import pytest
from PIL import Image

from model import create_recognizer, recognize_gesture


def make_blank_jpeg(mode, size=(128, 128)):
    """Create a blank JPEG in the requested colour mode."""
    buffer = BytesIO()

    colours = {
        "RGB": (255, 255, 255),
        "L": 255,
        "CMYK": (0, 0, 0, 0),
    }

    with Image.new(mode, size, colours[mode]) as image:
        image.save(buffer, format="JPEG")

    return buffer.getvalue()


@pytest.mark.parametrize(
    "mode",
    ["RGB", "L", "CMYK"],
    ids=["rgb", "grayscale", "cmyk"],
)
def test_real_model_rejects_blank_image(mode):
    """Blank JPEGs should not be classified as player moves."""
    image_data = make_blank_jpeg(mode)

    with create_recognizer() as recognizer:
        result = recognize_gesture(image_data, recognizer)

    assert result == {
        "move": None,
        "confidence": None,
    }
