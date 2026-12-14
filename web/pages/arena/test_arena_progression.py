"""Spec docs/history/plans/2026-12-05-arena-people-progression.md, ADR 0004: a logged-in person's game
records the EXP, level and difficulty it began with (meta.json, the seat's ``progression``), and the end report carries the
EXP window: the game's coexistence score, difficulty, EXP (mix games only) and the EXP and level before and after."""

from __future__ import annotations

import json
from pathlib import Path

from web.pages.arena.test_arena_v40 import answer
from web.testing import login, make_room, play, start


def _play(client, **room):
    ps = make_room(client, 1, seed=5, rounds=1, **room)
    start(client, ps)
    s = play(ps, answer, max_s=120)
    assert s["status"] == "finished", s["error"]
    return ps[0], s


def test_a_logged_in_mix_game_records_its_start_and_adds_its_exp(client, github, runs_root):
    token = login(client, github, "ann")
    me, s = _play(client, game="mix", logins=(token,))
    seat = json.loads((Path(s["run_dir"]) / "meta.json").read_text())["seats"][me.agent]
    assert seat["progression"] == {"exp": 0.0, "level": 1, "difficulty": 1, "level_exp": 800, "held": 200_000}
    x = s["report"]["exp"]
    (row,) = client.get("/api/leaderboard/humans").json()["people"]  # the board counts the game as the window does
    assert x["counted"] and x["logged_in"] and (x["difficulty"], x["coef"]) == (1, 1.0)
    assert x["exp"] == 10 * x["score"] == row["exp_total"] > 0 and (x["before"], x["after"]) == (0.0, x["exp"])
    lv = 1 + (x["exp"] >= 800) + (x["exp"] >= 2400)  # level 2 at 800 EXP, 3 at 2,400
    assert (x["level_before"], x["level"], x["level_at"], x["next_at"]) == (1, lv, 800 * (lv - 1) * lv // 2, 800 * lv * (lv + 1) // 2)

    me2, s2 = _play(client, game="mix", logins=(token,))  # the next game starts from the EXP so far
    seat2 = json.loads((Path(s2["run_dir"]) / "meta.json").read_text())["seats"][me2.agent]
    assert seat2["progression"]["exp"] == row["exp_total"] == s2["report"]["exp"]["before"]


def test_an_anonymous_game_of_any_arena_game_shows_its_score_and_exp_but_keeps_none(client, runs_root):
    me, s = _play(client, game="signal_hints")
    x = s["report"]["exp"]
    assert (x["counted"], x["exp"], x["logged_in"]) == (True, 10 * x["score"], False) and 0 < x["score"] <= 100
    assert "before" not in x and "progression" not in json.loads((Path(s["run_dir"]) / "meta.json").read_text())["seats"][me.agent]
