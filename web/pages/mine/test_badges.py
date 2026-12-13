"""GET /api/me/badges (web/server/humans.py account_badges): the end screen's eight play types as badges, each counted
over the logged-in person's finished games (merged logins together; anonymous games for no one), and the end screen's
``badge``: the type this game gave, with its new count."""

from __future__ import annotations

import time
from urllib.parse import parse_qs, urlparse

from web.pages.arena.test_arena_v40 import answer
from web.server.humans import PLAY_TYPES
from web.testing import RETURN, login, make_room, needs_arena, play, start


def play_one(client, token=None, seed=5) -> dict:
    ps = make_room(client, 1, seed=seed, rounds=1, game="mix", logins=(token,))
    start(client, ps)
    s = play(ps, answer, max_s=120)
    assert s["status"] == "finished", s["error"]
    return s["report"]


def badges(client, token, games: int) -> dict:
    """The badges once *games* games are counted (the run dir's result is written just after the room finishes)."""
    for _ in range(100):
        r = client.get("/api/me/badges", headers=token)
        assert r.status_code == 200, r.text
        if r.json()["games"] == games:
            return r.json()
        time.sleep(0.05)
    raise AssertionError(r.json())


def counts(body: dict) -> dict:
    return {b["code"]: b["count"] for b in body["badges"] if b["count"]}


@needs_arena
def test_each_finished_game_counts_one_badge_of_its_play_type_and_anonymous_games_none(client, github):
    assert client.get("/api/me/badges").status_code == 401
    token = login(client, github, "ann")
    empty = badges(client, token, 0)
    assert [b["code"] for b in empty["badges"]] == list(PLAY_TYPES) and counts(empty) == {}
    assert all(b["first"] is None and b["name"] and b["name_en"] and b["line"] for b in empty["badges"])

    codes = []
    for seed in (5, 6):
        rp = play_one(client, token, seed)
        code = rp["seats"][rp["me"]]["code"]
        assert rp["badge"] == {"code": code, "count": codes.count(code) + 1}  # the end screen's new count
        codes.append(code)
        badges(client, token, len(codes))
    assert play_one(client)["badge"] is None  # anonymous: no badge, and none counted
    body = badges(client, token, 2)
    assert counts(body) == {c: codes.count(c) for c in codes}
    b = next(b for b in body["badges"] if b["code"] == codes[0])
    assert b["first"] and (b["name"], b["line"]) == PLAY_TYPES[codes[0]]


@needs_arena
def test_a_merged_logins_games_count_for_the_account_it_is_part_of(client, github):
    alt = login(client, github, "ann-alt")
    code_alt = (lambda rp: rp["seats"][rp["me"]]["code"])(play_one(client, alt, 5))
    badges(client, alt, 1)
    ann = login(client, github, "ann")
    code_ann = (lambda rp: rp["seats"][rp["me"]]["code"])(play_one(client, ann, 6))
    badges(client, ann, 1)
    r = client.post("/api/me/link/github", headers=ann)
    state = parse_qs(urlparse(r.json()["url"]).query)["state"][0]
    back = client.get("/api/login/github/callback", follow_redirects=False,
                      params={"code": github.grant({"id": 1000 + sum(map(ord, "ann-alt")), "login": "ann-alt"}), "state": state})
    assert back.headers["location"] == RETURN + "#linked=github"
    body = badges(client, ann, 2)
    assert counts(body) == {c: [code_alt, code_ann].count(c) for c in (code_alt, code_ann)}
