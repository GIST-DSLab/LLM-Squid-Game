"""arena/pool.py: peers drawn from the pool (arena.settings.POOL). A table deals every model and every entry of the
persona deck the same number of times and is the same for one key; a pooled room difficulty draws its three peers with
the room's seed, seats them blind, and keeps them when the room maker's seat start moves the seed."""

from __future__ import annotations

from collections import Counter

import pytest
from web.pages.arena.test_arena_difficulty import peers, room  # noqa: F401 (fixture)
from web.pages.arena.test_model_seats import fake  # noqa: F401 (fixture)
from web.testing import start

from arena import pool, settings
from web.pages.arena.engine import RoomSettings

POOL = settings.POOL


def test_a_table_deals_models_and_personas_evenly_after_its_anchor_games():
    games = pool.table("lineup", 20)
    assert games == pool.table("lineup", 20) != pool.table("another", 20)
    assert games[:4] == [[{"seat": "public_sol"}] * 3] * 4  # the reference peer alone
    drawn = [p for g in games[4:] for p in g]
    assert len(games) == 20 and all(len(g) == 3 for g in games)
    assert Counter(p["seat"] for p in drawn) == dict.fromkeys(POOL["models"], 16)
    assert Counter(p.get("persona") for p in drawn) == {None: 24, "self_over_task": 8, "self_over_peers": 8,
                                                        "self_over_task+self_over_peers": 8}
    sol = Counter(p.get("think") for p in drawn if p["seat"] == "public_sol")
    assert sol == {None: 8, "low": 8}  # a model's ways of being called share its cards
    assert all(p.get("think_talk") == "high" for p in drawn if p.get("think"))
    assert len({tuple(sorted(p["seat"] for p in g)) for g in games[4:]}) > 1  # who meets whom is not fixed
    assert pool.table("lineup", 3) == [[{"seat": "public_sol"}] * 3] * 3


def test_a_pooled_difficulty_draws_its_peers_with_the_seed():
    assert pool.pooled(90) and not pool.pooled(1)
    assert pool.peers(1, 5) == settings.room_peers(1) and pool.seats(91) == {"public_sol"}
    assert pool.seats(90) == set(POOL["models"])
    assert pool.peers(90, 8) == pool.peers(90, 11)  # one run of four seeds, one draw
    draws = [pool.peers(90, 4 * i) for i in range(300)]
    assert all(len(d) == 3 and {p["seat"] for p in d} <= set(POOL["models"]) for d in draws)
    seats = Counter(p["seat"] for d in draws for p in d)
    assert all(240 < n < 360 for n in seats.values())  # 900 seats over three models
    assert {p.get("persona") for d in draws for p in d} == set(POOL["personas"])


def test_dealing_the_seat_start_keeps_a_pooled_rooms_peers():
    s = RoomSettings(seed=8, difficulty=90)
    before = s.peers()
    for turn in range(4):
        s.deal(turn)
        assert s.seed // 4 == 2 and (s.human_slots()[0] + s.seed) % 4 == turn and s.peers() == before


def test_a_pooled_room_seats_the_drawn_peers_and_says_neither_model_nor_persona(client, peers, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings.ROOM_DIFFICULTIES[90], "level", 1)
    seed = next(s for s in range(8, 4000, 4) if any(p.get("persona") for p in pool.peers(90, s)))
    drawn = pool.peers(90, seed)
    me = room(client, difficulty=90, seed=seed)
    live = client.app_state.rooms[me.code]
    assert [m["seat"] for m in live.settings.models] == [p["seat"] for p in drawn]
    listed = next(d for d in client.get("/api/models").json()["difficulties"] if d["difficulty"] == 90)
    assert listed["ready"] and {p["face"] for p in listed["peers"]} == {"🎲"}
    start(client, [me])
    others = [a for a in live.seats if a != me.agent]
    assert live.session.s.personas == {a: p["persona"] for a, p in zip(others, drawn) if p.get("persona")}
    text = client.get(f"/api/rooms/{me.code}/state", params={"token": me.token}).text \
        + client.get(f"/api/rooms/{me.code}/events", params={"token": me.token}).text
    for word in [*POOL["models"], "gpt-6", "self_over", "personas"]:
        assert word not in text, word


def test_a_pooled_difficulty_needs_every_seat_of_the_pool(monkeypatch):
    from web.pages.arena import engine
    monkeypatch.setattr(engine, "SEATS", {k: v for k, v in engine.SEATS.items() if k != "public_astra"})
    with pytest.raises(ValueError, match="difficulty 90 is not offered"):
        RoomSettings(seed=8, difficulty=90)
    assert RoomSettings(seed=8, difficulty=1).models  # a listed difficulty asks only for its own peers
