"""The mini games page (web/pages/minigames): the five games' descriptions and the table that sets them side by side,
in both languages, in the page every visitor is served."""

from __future__ import annotations

PANELS = ("mg-signal", "mg-mines", "mg-maze", "mg-trade", "mg-mission", "mg-compare")


def test_the_page_carries_every_game_and_the_comparison_table(client):
    page = client.get("/minigames.html").text
    assert all(f'id="{p}"' in page and f'aria-controls="{p}"' in page for p in PANELS)
    assert page.count('<table class="mg-table">') == 2  # the Korean and the English table
    assert client.get("/api/minigames/compare").status_code == 404  # the table is in the page, not behind a login
