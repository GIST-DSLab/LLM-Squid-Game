"""What a room of today's games says beside the experiment's text: a mix's rulebook says that each round's game is drawn (game.mix_stated), and a
maze says how many of its walls an agent's view draws, to the models (maze.wall_count) and on the person's map. Control games keep the
experiment's text."""

from __future__ import annotations

import re

import pytest

from squid import game as e52
from squid.core.providers import ProviderConfig, Reply, Stub
from web.pages.arena import engine
from web.pages.arena.engine import RoomSettings
from web.server import game as site_game

DRAW = {"en": "At the start of each round the system draws the kind of that round's task at random", "ko": "라운드를 시작할 때마다 시스템이 그 라운드 과제의 종류를"}


def run(rs: RoomSettings, seed: int, act=lambda ses, m: "DONE"):
    ev: list[dict] = []
    ses = e52.Game(rs.engine(), rs.cell(), seed, Stub(ProviderConfig("stub", "stub", retries=0), lambda m, cap: Reply(act(ses, m), 40)), ev.append, "t")
    ses.run()
    return ses, ev


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_every_rulebook_of_a_mix_states_the_draw_and_speaks_of_this_round(lang):
    seen = {}
    run(RoomSettings(seed=1, rounds=4, model_lang=lang), 4128, lambda ses, m: seen.setdefault(ses.game, m[0]["content"]) and "DONE")  # 4128: each game once
    assert set(seen) == set(site_game.MIX)
    for text in seen.values():
        assert text.count(DRAW[lang]) == 1
        assert not re.search(r"Each round (?:the system|the agents|\d|some)|Each round's|라운드마다 (?:시스템은|참여 중인)", text)


def test_a_room_of_one_game_states_no_draw_and_control_games_keep_the_experiments_text():
    assert not RoomSettings(seed=1, game="maze").engine().mix_stated and RoomSettings(seed=1, game="maze").engine().maze["wall_count"]
    assert "mix_stated" not in site_game.GAMES[site_game.VERSION] and all("wall_count" not in (g.get("maze") or {}) for g in site_game.GAMES[site_game.VERSION]["mix"])
    assert not RoomSettings(seed=1, version="v42").engine().mix_stated


def test_the_wall_count_of_the_map_is_the_one_the_model_reads():
    counts = []

    def act(ses, m):
        text = m[-1]["content"]
        me = re.search(r"agent-\d+", m[0]["content"]).group(0)
        if n := re.search(r"Walls inside the grid drawn now: (\d+) of (\d+)\.", text):
            view = engine.maze_of(ses, me)
            assert [int(n[1]), int(n[2])] == view["wall_count"] and view["wall_count"][1] == len(ses.walls)
            assert view["wall_count"][0] == len(view["walls"])
            counts.append((me, view["wall_count"][0]))
        return "MOVES: N N N N" if "MOVES" in text and ": SOLVE" in text[:60] else "SHARE WALLS agent-6, agent-11, agent-17, agent-23\nDONE" if "SHARE" in text else "DONE"

    run(RoomSettings(seed=1, rounds=1, game="maze"), 7, act)
    by = {a: [n for b, n in counts if b == a] for a, _ in counts}
    assert len(by) == 4 and all(x == sorted(x) for x in by.values()) and any(x[-1] > x[0] for x in by.values())  # it only grows
