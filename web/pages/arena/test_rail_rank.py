"""The seat rail ranks the seats by the tokens they held when the round started: it moves once a round, not with every
token spent inside it. The person's held tokens before the game and the seat start it took reach the run screen."""

from __future__ import annotations

from web.pages.arena.test_held_tokens import play_one
from web.testing import login, make_room, play, start


def test_the_rail_keeps_the_rounds_starting_order_until_the_next_round(client):
    (me,) = make_room(client, 1, seed=5, rounds=2)
    start(client, [me])
    s = play([me], lambda p, pend: None, until=lambda s: bool(s["pending"]), max_s=30)
    room = client.app_state.rooms[me.code]
    ses = room.session
    first = {r["agent"]: r["rank"] for r in s["seats"] if r["rank"]}
    last = min(first, key=lambda a: -first[a])  # the seat ranked last at the round's start
    ses.w.balances[last] += 10**7  # it now holds the most
    rows = {r["agent"]: r["rank"] for r in me.state()["seats"] if r["rank"]}
    assert rows == first
    room._emit({"event": "round_start", "round": 2, "balances": dict(ses.w.balances), "taking_part": ses.live()})
    assert {r["agent"]: r["rank"] for r in me.state()["seats"]}[last] == 1


def test_the_run_screen_carries_the_held_tokens_the_game_took(client, github):
    token = login(client, github, "ann")
    me, s = play_one(client, token)
    x = s["report"]["exp"]
    assert s["you"]["held_entry"] == {"before": x["held_before"], "spent": x["held_spent"]}
    anon, s2 = play_one(client, None)
    assert s2["you"]["held_entry"] is None
