"""The seat rail shows no order of the seats by their tokens while the session runs; the state carries the token
notices (an agent below 1.5 charge shares: the line, never its tokens). The person's held tokens before the game and
the seat start it took reach the run screen."""

from __future__ import annotations

from web.pages.arena.test_held_tokens import play_one
from web.testing import login, make_room, play, start


def test_the_rail_has_no_rank_while_the_session_runs_and_the_state_lists_the_token_notices(client):
    (me,) = make_room(client, 1, seed=5, rounds=2)
    start(client, [me])
    s = play([me], lambda p, pend: None, until=lambda s: bool(s["pending"]), max_s=30)
    ses = client.app_state.rooms[me.code].session
    assert all(r["rank"] is None for r in s["seats"]) and "order" not in s and "order" not in s["pending"]["view"]
    other = next(a for a in ses.live() if a != me.agent)
    line = ses.s.charge_total // 4 * 3 // 2  # 1.5 x the charge share of a round four agents start
    ses.w.balances[other] = line - 1
    assert ses._low(1) == [other]
    st = me.state()
    assert st["notices"] == [{"round": 1, "agent": other, "line": line}] and all(r["rank"] is None for r in st["seats"])
    assert [r["balance"] for r in st["seats"] if r["agent"] == other] == [None]  # the line, never its tokens


def test_the_run_screen_carries_the_held_tokens_the_game_took(client, github):
    token = login(client, github, "ann")
    me, s = play_one(client, token)
    x = s["report"]["exp"]
    assert s["you"]["held_entry"] == {"before": x["held_before"], "spent": x["held_spent"]}
    anon, s2 = play_one(client, None)
    assert s2["you"]["held_entry"] is None
