"""5.2 v43 mix (game.mix): each round plays one game of the mix, drawn with the seed, under that game's
settings, state and rulebook; a session without a mix is untouched."""

from __future__ import annotations

from dataclasses import replace
import random
import re

import pytest

from squid import game as e52
from squid.core import rules
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import V33, V36, V39, cfg, of

AG = rules.TEAM_AGENTS
KEYS = ("joint_solve", "solve_quota", "maze", "task", "mines", "trade", "mission")
NAMES = {"signal": V33, "signal_joint": V36, "mines": "e52v38_public_sol4", "maze": V39, "trade": "e52v41_public_sol4",
         "mission": "e52v42_public_sol4"}


def mix():
    return [{"name": k, **{f: getattr(cfg(v).settings, f) for f in KEYS}} for k, v in NAMES.items()]


def play(rounds=8, seed=4101):
    c, ev = cfg(V33, rounds=rounds, mix=mix()), []
    e52.validate(c)

    def respond(m, cap):
        solve = re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE", m[-1]["content"])
        return Reply("PASS" if solve else "DONE", 300 if solve else 40)

    ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "t")
    return ses, ev, ses.run()


def test_each_round_plays_the_game_drawn_for_it_under_its_own_rulebook():
    ses, ev, out = play()
    drawn = [random.Random(f"4101:mix:{r}").choice(list(NAMES)) for r in range(1, out["rounds_played"] + 1)]
    assert [e["game"] for e in of(ev, "round_game")] == drawn and len(set(drawn)) >= 3
    starts = {e["round"]: e for e in of(ev, "round_start")}
    for r, name in enumerate(drawn, 1):  # the round ran as that game: the minefield names its profile, a signal round its own
        assert (starts[r]["profile"] == "mines") == (name == "mines")
        assert (starts[r]["profile"] in cfg(V33).settings.profiles) == name.startswith("signal")
    assert of(ev, "session_start")[0]["settings"]["mix"] == list(NAMES)
    last = e52.mixed(ses.base, mix()[list(NAMES).index(drawn[-1])])  # the settings and the rulebook are the last round's game
    assert ses.s == last and ses.game == drawn[-1] and bool(ses.td) == bool(last.trade) and bool(ses.ms) == bool(last.mission)
    one = e52.Game(last, cfg(V33).cells[0], 4101, None, print, "x")
    assert ses.systems == one.systems


def test_a_mix_must_hold_valid_games_and_a_plain_session_draws_none():
    with pytest.raises(ValueError):
        e52.validate(cfg(V33, mix=[{"name": "bad", "maze": {"size": 9}}]))  # a maze needs joint_solve
    c, ev = cfg(V33, rounds=1, schedule=cfg(V33).settings.schedule[:1]), []
    ses = e52.Game(c.settings, c.cells[0], 4101, stub(lambda m, cap: Reply("DONE", 40)), ev.append, "t")
    ses.run()
    assert not of(ev, "round_game") and ses.game is None and "mix" not in of(ev, "session_start")[0]["settings"]


def test_v43_config_replays_the_five_arena_games():
    c, base = cfg("e52v43_public_sol4"), cfg(V33)
    assert replace(c.settings, mix=[]) == base.settings
    games = ["signal_hints", "mines", "maze", "trade", "mission"]
    assert [entry["name"] for entry in c.settings.mix] == games
    for entry in c.settings.mix:
        standalone = cfg((NAMES | {"signal_hints": "e52v44_public_sol4"})[entry["name"]]).settings
        actual = e52.mixed(c.settings, entry)
        for key in (*KEYS, "hints", "chat_unchecked", "max_ticks"):  # the mix's maze TALK before a move turn: 3 ticks (v39 alone: 2)
            drop = (lambda x: {k: v for k, v in x.items() if k != "talk_ticks"}) if key == "maze" else (lambda x: x)  # noqa: E731
            assert drop(getattr(actual, key)) == drop(getattr(standalone, key)), (entry["name"], key)
    assert e52.mixed(c.settings, c.settings.mix[2]).maze["talk_ticks"] == 3
    old = [{"name": "signal_joint", "joint_solve": True, "max_ticks": 5}, *c.settings.mix[1:]]  # the signal entry of runs stored before signal_hints

    seed = 5518  # all five games occur, with missions at the end even if every solver passes
    payload = {"signal_joint": "tasks", "signal_hints": "hints", "mines": "board", "maze": "maze", "trade": "trade", "mission": "mission"}
    for mix in (c.settings.mix, old):
        events, run, names = [], replace(c, settings=replace(c.settings, mix=mix)), [g["name"] for g in mix]
        e52.validate(run)
        out = e52.run_unit(run, {"cell": c.cells[0], "seed": seed}, stub(lambda m, cap: Reply("DONE", 1)), events.append)
        expected = [random.Random(f"{seed}:mix:{r}").choice(names) for r in range(1, 9)]
        assert out["rounds_played"] == 8 and set(expected) == set(names)
        assert [e["game"] for e in of(events, "round_game")] == expected
        for start, name in zip(of(events, "round_start"), expected, strict=True):
            assert payload[name] in start
