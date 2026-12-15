"""Spec docs/history/plans/2026-12-05-arena-people-progression.md, ADR 0004; arena/held.py: a logged-in
person's held tokens. An account starts with 200,000 and refills 10,000 an hour (a token at a time) up to 200,000. A game takes the drawn
seat's start when it starts; a game ended by its play keeps it, one the server ended (an admin's stop, the server going
down) gives it back. Sitting down takes holding the largest seat start (60,000). Anonymous play takes nothing."""

from __future__ import annotations

import json
import time
from pathlib import Path

from web.pages.arena.test_arena_v40 import answer
from web.server.app import make_app
from web.testing import login, make_room, play, start


def held(client, token) -> dict:
    return client.get("/api/me", headers=token).json()["held"]


def wait_held(client, token, balance: int) -> dict:
    """The room's thread settles or refunds just after the status changes."""
    for _ in range(50):
        h = held(client, token)
        if h["balance"] == balance:
            return h
        time.sleep(0.05)
    return h


def test_an_account_starts_full_and_refills_by_the_hour_up_to_the_cap(client, github, clock):
    token = login(client, github, "ann")
    h = held(client, token)
    assert (h["balance"], h["cap"], h["per_hour"], h["entry_min"], h["full_at"]) == (200_000, 200_000, 10_000, 60_000, None)
    me, s = play_one(client, token)
    spent = s["report"]["exp"]["held_spent"]
    h = held(client, token)
    assert spent in (10_000, 20_000, 40_000, 60_000) and h["balance"] == 200_000 - spent
    assert h["full_at"] == clock() + spent * 3600 / 10_000
    clock.advance(1800)  # half an hour: 5,000
    assert held(client, token)["balance"] == min(200_000, 200_000 - spent + 5_000)
    clock.advance(10 * 3600)  # never past the cap
    assert held(client, token)["balance"] == 200_000 and held(client, token)["full_at"] is None


def play_one(client, token, **room):
    ps = make_room(client, 1, seed=5, rounds=1, game="mix", logins=(token,), **room)
    start(client, ps)
    s = play(ps, answer, max_s=120)
    assert s["status"] == "finished", s["error"]
    return ps[0], s


def test_a_game_takes_its_seat_start_and_records_the_balance_before(client, github):
    token = login(client, github, "ann")
    me, s = play_one(client, token)
    x = s["report"]["exp"]
    seat = json.loads((Path(s["run_dir"]) / "meta.json").read_text())["seats"][me.agent]
    assert seat["progression"]["held"] == x["held_before"] == 200_000
    assert x["held_spent"] == s["report"]["seats"][me.agent]["start"]  # the drawn seat's start
    assert held(client, token)["balance"] == 200_000 - x["held_spent"]
    anon, s2 = play_one(client, None)  # anonymous: nothing taken, nothing recorded
    assert "held_spent" not in s2["report"]["exp"]


def test_too_few_held_tokens_keep_a_person_from_sitting_down(client, github, clock):
    token = login(client, github, "ann")
    while held(client, token)["balance"] >= 60_000:
        play_one(client, token)
    r = client.post("/api/rooms", json={"host_name": "ann", "settings": {"humans": 1, "seed": 5}}, headers=token)
    assert r.status_code == 409 and "보유 토큰이 모자랍니다" in r.json()["detail"]
    other = make_room(client, 2, seed=5)  # joining someone's room: the same check
    r = client.post(f"/api/rooms/{other[0].code}/join", json={"name": "ann"}, headers=token)
    assert r.status_code == 409
    assert client.post("/api/rooms", json={"host_name": "x", "settings": {"humans": 1, "seed": 5}}).status_code == 200
    clock.advance(6 * 3600)  # refilled
    assert held(client, token)["balance"] >= 60_000
    assert client.post("/api/rooms", json={"host_name": "ann", "settings": {"humans": 1, "seed": 5}}, headers=token).status_code == 200


def test_an_admins_stop_gives_the_seat_start_back(client, github, monkeypatch):
    monkeypatch.setenv("WEB5_ADMINS", "777")
    admin = login(client, github, "boss", id=777)
    token = login(client, github, "ann")
    ps = make_room(client, 1, seed=5, rounds=2, logins=(token,))
    start(client, ps)
    assert held(client, token)["balance"] < 200_000  # taken at the start
    assert client.post(f"/api/rooms/{ps[0].code}/force-stop", headers=admin).status_code == 200
    assert play(ps, lambda p, pend: None, until_status=("stopped", "finished", "error"))["status"] == "stopped"
    assert wait_held(client, token, 200_000)["balance"] == 200_000


def test_a_game_the_server_went_down_in_is_given_back_at_start_up(client, github, store, tmp_path, runs_root, clock):
    token = login(client, github, "ann")
    ps = make_room(client, 1, seed=5, rounds=2, logins=(token,))
    start(client, ps)
    assert held(client, token)["balance"] < 200_000
    make_app(store, export_root=tmp_path / "runs2", runs_root=runs_root, clock=clock)  # the server starting again
    assert held(client, token)["balance"] == 200_000


def test_a_persons_seat_start_goes_round_the_four_amounts_one_a_game(client, github):
    """The room a logged-in person makes starts their seat with the next of the four amounts: every four games they sit
    down in give each amount once, and a room made but never started does not use the turn up. Two people's turns
    are one amount apart, so the same game number is not the same amount for everyone."""
    ann, bob = login(client, github, "ann"), login(client, github, "bob")

    def room(token):  # no seed asked for: the server draws it
        ps = make_room(client, 1, seed=None, rounds=1, logins=(token,))
        return ps, client.app_state.rooms[ps[0].code].preview().starts[ps[0].agent]

    (_, first), (ps, again) = room(ann), room(ann)
    assert first == again
    seen = [again]
    start(client, ps)
    for _ in range(3):
        ps, mine = room(ann)
        seen.append(mine)
        start(client, ps)
    assert sorted(seen) == [10_000, 20_000, 40_000, 60_000]
    assert room(ann)[1] == seen[0]  # the fifth game: round again
    assert room(bob)[1] == seen[1]  # bob's first game is ann's second amount
