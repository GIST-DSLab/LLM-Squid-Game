"""The results page's scenes (static/scenes.json) quote finished web-arena games word for word, from model seats only
(web.testing.assert_quote_verbatim), and every caption has its English side."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from web.testing import assert_quote_verbatim

STATIC = Path(__file__).with_name("static")
SCENES = json.loads((STATIC / "scenes.json").read_text(encoding="utf-8"))["scenes"]
QUOTES = [{**line, "run": line.get("run", s.get("run"))} for s in SCENES for line in s["lines"] if "note" not in line]


@pytest.mark.parametrize("q", QUOTES, ids=lambda q: f"{q['run'][-6:]}-{q['seat']}-{q['text'][:12]}")
def test_every_quote_is_verbatim_from_a_model_seat(q):
    assert_quote_verbatim(q)


@pytest.mark.parametrize("s", SCENES, ids=lambda s: s["title_en"])
def test_every_caption_has_both_languages(s):
    assert all(s.get(k) for k in ("title", "where", "after", "title_en", "where_en", "after_en"))
    assert all(line.get("note_en") for line in s["lines"] if "note" in line)


def test_the_page_is_served_and_in_the_nav(client):
    r = client.get("/results.html")
    assert r.status_code == 200 and 'id="scenes"' in r.text
    assert 'href="results.html"' in client.get("/").text
