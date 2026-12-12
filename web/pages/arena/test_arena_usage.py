"""Each call a room's model seat answers is counted for the admins' model-use page (arena/usage.py, web/pages/usage)."""

from __future__ import annotations

from web.pages.arena.test_arena_difficulty import peers, room  # noqa: F401 (fixture)
from web.pages.arena.test_arena_v40 import answer
from web.pages.arena.test_model_seats import FakeCli, fake  # noqa: F401 (fixture)
from web.testing import play, start


def test_a_rooms_model_calls_are_counted_by_login_and_model(client, peers):  # noqa: F811
    me = room(client)
    start(client, [me])
    assert play([me], answer, max_s=120)["status"] == "finished"
    (day,) = client.app_state.site.usage.view()["days"]
    calls = len(FakeCli.calls)  # the fake answers every call with 1,000 tokens in and 222 out
    assert calls and day["rows"] == [{"kind": "codex_cli", "model": "gpt-6-sol", "source": "room", "calls": calls,
                                      "in_tokens": 1000 * calls, "out_tokens": 222 * calls}]
