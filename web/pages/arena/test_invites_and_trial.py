"""Spec docs/history/plans/2026-12-05-arena-people-progression.md, 결정 10 · 11: invites and playing
without logging in.

Invites (arena/invites.py): an account new to the arena (joined within a day) with a GitHub account at least 30 days old
says once whose code brought it; when it finishes a game logged in, it and the one who invited it get 100,000 held tokens
each (past the cap), the one who invited at most 10 times. Trial games (arena/trial.py): on the deployed server an address
starts 2 games a 12 hours without a login."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from arena import settings
from web.pages.arena.test_arena_v40 import answer
from web.testing import login, make_room, play, start


def held(client, token) -> int:
    return client.get("/api/me", headers=token).json()["held"]["balance"]


def finish_one(client, token) -> int:
    """A logged-in one-round mix game; the held tokens it took."""
    ps = make_room(client, 1, seed=5, rounds=1, game="mix", logins=(token,))
    start(client, ps)
    s = play(ps, answer, max_s=120)
    assert s["status"] == "finished", s["error"]
    return s["report"]["exp"]["held_spent"]


def claim(client, token, code):
    return client.post("/api/invite/claim", json={"code": code}, headers=token)


def test_an_invite_pays_both_once_the_invited_person_finishes_a_game(client, github, clock, monkeypatch):
    ann = login(client, github, "ann")
    code = client.get("/api/me/invite", headers=ann).json()["code"]
    assert client.get("/api/me/invite", headers=ann).json() == {"code": code, "paid": 0, "waiting": 0, "bonus": 100_000,
                                                                  "limit": 10, "friends": []}
    assert claim(client, ann, code).status_code == 409  # not my own
    bob = login(client, github, "bob")
    assert claim(client, bob, "NOPE1234").status_code == 409
    assert claim(client, bob, code.lower()).status_code == 200  # the code is read case-blind
    assert claim(client, bob, code).status_code == 409  # once
    assert client.get("/api/me/invite", headers=ann).json()["waiting"] == 1
    client.post("/api/me/name", json={"name": "Bobby"}, headers=bob)
    (f,) = client.get("/api/me/invite", headers=ann).json()["friends"]
    assert (f["name"], f["photo"], f["played"], f["paid"]) == ("Bobby", "", False, False) and "id" not in f
    assert held(client, ann) == held(client, bob) == 200_000  # nothing until bob finishes a game

    spent = finish_one(client, bob)
    assert held(client, bob) == 200_000 - spent + 100_000
    assert held(client, ann) == 300_000  # past the cap; it does not refill up there
    assert client.get("/api/me/invite", headers=ann).json()["paid"] == 1
    assert client.get("/api/me/invite", headers=ann).json()["friends"][0]["paid"] is True
    finish_one(client, bob)  # a second game pays nothing more
    assert held(client, ann) == 300_000

    young = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cy = login(client, github, "cy", created_at=young)
    r = claim(client, cy, code)
    assert r.status_code == 409 and "30일" in r.json()["detail"]
    dee = login(client, github, "dee")
    clock.advance(2 * 86400)  # not new any more
    r = claim(client, dee, code)
    assert r.status_code == 409 and "하루" in r.json()["detail"]

    monkeypatch.setattr(settings, "INVITE_LIMIT", 1)  # the one who invited is paid at most INVITE_LIMIT times
    eve = login(client, github, "eve")
    assert claim(client, eve, code).status_code == 200
    spent = finish_one(client, eve)
    assert held(client, eve) == 200_000 - spent + 100_000 and held(client, ann) == 300_000


def test_without_a_login_an_address_starts_two_games_a_window_on_the_deployed_server(client, github, clock):
    client.app_state.site.public = True
    for _ in range(2):
        start(client, make_room(client, 1, seed=5))
    r = client.post("/api/rooms", json={"host_name": "x", "settings": {"humans": 1, "seed": 5}})
    assert r.status_code == 429 and "로그인" in r.json()["detail"]
    token = login(client, github, "ann")  # logged in: as before
    assert client.post("/api/rooms", json={"host_name": "ann", "settings": {"humans": 1, "seed": 5}}, headers=token).status_code == 200
    clock.advance(12 * 3600 + 1)  # the window passed
    assert client.post("/api/rooms", json={"host_name": "x", "settings": {"humans": 1, "seed": 5}}).status_code == 200
    client.app_state.site.public = False  # off the deployed server: no limit
    for _ in range(3):
        start(client, make_room(client, 1, seed=5))
