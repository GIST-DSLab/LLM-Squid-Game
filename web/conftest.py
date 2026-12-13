"""Fixtures for every web test (web/tests, web/pages/*): web/testing.py holds them with the arena-playing helpers."""

import pytest

from web.pages.arena import engine
from web.testing import client, clock, endpoint, github, runs_root, store  # noqa: F401


@pytest.fixture(autouse=True)
def no_guide_wait(monkeypatch):
    """No page opens a guide in a test: the model and bot seats do not wait for one (``engine.READ_WAIT_S``)."""
    monkeypatch.setattr(engine, "READ_WAIT_S", 0.0)
