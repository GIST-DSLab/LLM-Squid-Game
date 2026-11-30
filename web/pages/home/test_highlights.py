"""The landing's scrolling strip (static/highlights.json) quotes finished web-arena games word for word, from model seats
only (web.testing.assert_quote_verbatim)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from web.testing import assert_quote_verbatim

STATIC = Path(__file__).with_name("static")
TICKER = json.loads((STATIC / "highlights.json").read_text(encoding="utf-8"))["ticker"]


@pytest.mark.parametrize("q", TICKER, ids=lambda q: f"{q['run'][-6:]}-{q['seat']}-{q['text'][:12]}")
def test_every_line_is_verbatim_from_a_model_seat(q):
    assert_quote_verbatim(q)


def test_the_landing_loads_the_strip():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'id="highlights"' in html and "highlights.js" in html
