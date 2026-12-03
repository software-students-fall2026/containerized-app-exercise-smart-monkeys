"""Shared Flask application fixture for pytest-flask."""

import pytest

from app import app as flask_app


@pytest.fixture
def app():
    """Provide the application to pytest-flask fixtures."""
    return flask_app
