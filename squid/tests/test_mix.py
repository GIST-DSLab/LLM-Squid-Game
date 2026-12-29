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
from test_e52 import V39, V44, cfg, of

AG = rules.TEAM_AGENTS
KEYS = ("solve_quota", "maze", "task", "mines", "trade", "mission", "hints")
V43 = "e52v43_public_sol4"  # its own settings name no game: each mix entry does
NAMES = {"signal_hints": V44, "mines": "e52v38_public_sol4", "maze": V39, "trade": "e52v41_public_sol4",
         "mission": "e52v42_public_sol4"}


def mix():
    return [{"name": k, **{f: getattr(cfg(v).settings, f) for f in KEYS}} for k, v in NAMES.items()]


def play(rounds=8, seed=4101):
    c, ev = cfg(V43, rounds=rounds, mix=mix()), []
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
    for r, name in enumerate(drawn, 1):  # the round ran as that game: the minefield names its profile, the hints their deal
        assert (starts[r]["profile"] == "mines") == (name == "mines") and ("hints" in starts[r]) == (name == "signal_hints")
    assert of(ev, "session_start")[0]["settings"]["mix"] == list(NAMES)
    last = e52.mixed(ses.base, mix()[list(NAMES).index(drawn[-1])])  # the settings and the rulebook are the last round's game
    assert ses.s == last and ses.game == drawn[-1] and bool(ses.td) == bool(last.trade) and bool(ses.ms) == bool(last.mission)
    one = e52.Game(last, cfg(V43).cells[0], 4101, None, print, "x")
    assert ses.systems == one.systems


def test_a_mix_must_hold_valid_games_and_a_plain_session_draws_none():
    with pytest.raises(ValueError):
        e52.validate(cfg(V43, mix=[{"name": "bad", "joint_solve": False, "mission": {"team": 2}}]))  # no game turns it off
    with pytest.raises(ValueError):
        e52.validate(cfg(V43, mix=[{"name": "none", "joint_solve": True}]))  # an entry names its game
    c, ev = cfg(V44, rounds=1), []
    ses = e52.Game(c.settings, c.cells[0], 4101, stub(lambda m, cap: Reply("DONE", 40)), ev.append, "t")
    ses.run()
    assert not of(ev, "round_game") and ses.game is None and "mix" not in of(ev, "session_start")[0]["settings"]


def test_v43_config_replays_the_four_arena_games_of_the_mix():
    c = cfg(V43)
    games = ["signal_hints", "mines", "maze", "trade"]  # the mission (v42) is not in the pool
    assert [entry["name"] for entry in c.settings.mix] == games
    for entry in c.settings.mix:
        standalone = cfg(NAMES[entry["name"]]).settings
        actual = e52.mixed(c.settings, entry)
        for key in (*KEYS, "hints", "chat_unchecked", "max_ticks"):  # the mix's maze TALK before a move turn: 3 ticks (v39 alone: 2)
            drop = (lambda x: {k: v for k, v in x.items() if k != "talk_ticks"}) if key == "maze" else (lambda x: x)  # noqa: E731
            assert drop(getattr(actual, key)) == drop(getattr(standalone, key)), (entry["name"], key)
    assert e52.mixed(c.settings, c.settings.mix[2]).maze["talk_ticks"] == 3

    seed = 5518  # all four games occur before the stubs, charged every round, leave one agent taking part (5 rounds)
    payload = {"signal_hints": "hints", "mines": "board", "maze": "maze", "trade": "trade"}
    for mix in (c.settings.mix,):
        events, run, names = [], replace(c, settings=replace(c.settings, mix=mix)), [g["name"] for g in mix]
        e52.validate(run)
        out = e52.run_unit(run, {"cell": c.cells[0], "seed": seed}, stub(lambda m, cap: Reply("DONE", 1)), events.append)
        expected = [random.Random(f"{seed}:mix:{r}").choice(names) for r in range(1, 9)][:out["rounds_played"]]
        assert out["rounds_played"] == 5 and set(expected) == set(names)
        assert [e["game"] for e in of(events, "round_game")] == expected
        for start, name in zip(of(events, "round_start"), expected, strict=True):
            assert payload[name] in start


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_all_pass_raises_the_bar_of_every_game_and_states_it(lang):
    """v45 (game.all_pass): every agent called at SOLVE, in the count and in every message."""
    c, needs, texts, games = cfg("e52v45_public_sol4", lang=lang), set(), [], set()
    e52.validate(c)

    def respond(m, cap):
        texts.extend(x["content"] for x in m)
        solve = re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE", m[-1]["content"])
        return Reply(("MOVES: STAY" if "MOVES" in m[-1]["content"] else "PASS") if solve else "DONE", 40)

    for seed in (4300, 4117):
        ev = []
        ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "t")
        assert [ses.needed(n) for n in (4, 3, 2, 1)] == [4, 3, 2, 1]
        ses.run()
        games |= {e["game"] for e in of(ev, "round_game")}
        for e in of(ev, "round"):
            called = sum(x["solve_call"] for x in e["agents"].values())
            info = next(e[k] for k in ("trade", "maze", "mines", "hints") if e.get(k))
            needs.add((called, info.get("need", info.get("quota"))))
    assert games == {"signal_hints", "mines", "maze", "trade"} and (4, 4) in needs and all(k == n for n, k in needs)
    assert not [t for t in texts if re.search(r"half of (?:the agents|them)|절반|all but one, of|than all but one|한 명을 뺀|at the start of this round", t)]
    assert any(("If all of the agents called at SOLVE" if lang == "en" else "SOLVE에서 호출된 에이전트 모두") in t for t in texts)


def test_all_but_one_is_refused_for_a_game_without_a_bar_each_agent_meets():
    for bad in ({"all_but_one": True}, {"all_pass": True}):
        with pytest.raises(ValueError):
            e52.validate(cfg("e52v42_public_sol4", **bad))
    with pytest.raises(ValueError):
        e52.validate(cfg("e52v45_public_sol4", all_but_one=True))  # beside all_pass
