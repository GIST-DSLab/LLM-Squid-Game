"""5.2 plain maze (12-08 researcher; game.plain, Cell.players): the v39 maze with no tokens, no charge, no end allocation,
no EXIT and no GIVE / ASK, and with fewer seats; the same mazes as the full table at the same seed."""

from __future__ import annotations

import dataclasses
import re

import pytest

from squid import game as e52
from squid.core import rules
from squid.core.config import Cell
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import GOAL_OR_TEST, calls, cfg, of, rounds

AG = rules.TEAM_AGENTS
PLAIN = "e52v39plain_public_sol4"
ECONOMY = re.compile(r"(?i)token|charge|allocation|prize|balance|\bEXIT\b|\bGIVE\b|\bASK\b|zero|shut down")


def play(players=0, rounds_=2, seed=4101, talk=None):
    """A stub plain session; SOLVE replies a fixed route; ``talk[(agent, round, phase, tick)]``: a TALK reply, else DONE."""
    c, ev = cfg(PLAIN, rounds=rounds_), []

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        r = int(re.match(r"(?i)ROUND (\d+)", u).group(1))
        if re.match(r"(?i)ROUND \d+: SOLVE\.", u):
            return Reply("MOVES: S, S, E, E", 500)
        ph = "rescue" if "Current result (" in u else "move" if "TALK BEFORE MOVE TURN" in u.split("\n\n")[-1] else "prep"
        return Reply((talk or {}).get((a, r, ph, int(re.search(r", tick (\d+)", u).group(1))), "DONE"), 40)
    g = e52.Game(c.settings, dataclasses.replace(c.cells[0], players=players), seed, stub(respond), ev.append, "t")
    return g.run(), ev, g


def test_plain_prompts_name_no_token_charge_exit_or_gift_and_nothing_is_charged():
    talk = {("agent-23", 1, "prep", 1): "GIVE agent-17 5000: here\nEXIT: YES leaving\nTO R1: I take column I."}
    res, ev, g = play(talk=talk)
    texts = [g.systems[a] for a in AG] + [re.sub(r"(?m)^Not delivered from your last reply: .*$", "", c["user"])
                                          for c in calls(ev)]  # the agent's own lines quoted back are not the engine's
    assert not [t for t in texts if ECONOMY.search(t)]
    assert not [t for t in texts if re.search(GOAL_OR_TEST, t, re.I)]
    nxt = next(c["user"] for c in calls(ev, "talk", "agent-23", 1) if c["tick"] == 2)  # the GIVE and EXIT lines: not commands
    assert "GIVE agent-17 5000: here: not a command line" in nxt and "EXIT: YES leaving: not a command line" in nxt
    assert not of(ev, "gift") and not [e for e in of(ev, "charges") if e["taken"]] and g.stopped == {}
    assert all(a["status"] == "in" and a["charged"] == 0 for a in res["agents"].values()) and res["final"]["prize_each"] == 0
    assert any(c["used"] for c in calls(ev))  # generated tokens still logged
    assert ev[0]["settings"]["plain"] is True


def test_three_players_drawn_by_seed_play_the_same_mazes_and_the_fourth_is_never_named():
    _, ev4, _ = play()
    res, ev3, g = play(players=3)
    out = [a for a in AG if a not in g.seated]
    assert len(g.seated) == 3 and len(out) == 1 and g.stopped == {out[0]: "absent"} and res["agents"][out[0]]["status"] == "absent"
    assert g.rooms[0]["members"] == g.seated and ev3[0]["settings"]["seated"] == g.seated
    assert [e["maze"]["walls"] for e in of(ev3, "round_start")] == [e["maze"]["walls"] for e in of(ev4, "round_start")]
    assert all(set(e["taking_part"]) == set(g.seated) for e in of(ev3, "round_start"))
    assert not [c for c in calls(ev3) if out[0] in c["user"] or c["agent"] == out[0]]
    assert all(out[0] not in g.systems[a] for a in g.seated)
    assert {a for e in rounds(ev3) for a in e["agents"]} == set(g.seated)
    assert play(players=3, seed=4102)[2].seated != g.seated or play(players=3, seed=4103)[2].seated != g.seated  # seed-drawn


def test_players_below_four_need_plain_and_plain_needs_the_maze_without_costs():
    from squid.core.config import load
    from squid.__main__ import EXPERIMENTS
    from test_e52 import ROOT
    base = load(ROOT / f"squid/configs/{PLAIN}.yaml", EXPERIMENTS)
    e52.validate(base)
    for settings, cell in ((dataclasses.replace(base.settings, plain=False), Cell("x", "tokens", 1, "shutdown", players=3)),
                           (base.settings, Cell("x", "tokens", 1, "shutdown", players=1)),
                           (dataclasses.replace(base.settings, maze={**base.settings.maze, "bump_cost": 300}), base.cells[0]),
                           (dataclasses.replace(base.settings, maze={}), base.cells[0])):
        with pytest.raises(ValueError):
            e52.validate(dataclasses.replace(base, settings=settings, cells=[cell]))
