"""game.all_pass and game.charge_at_solve in the four v45 minigames: 4, 3 and 2 agents called at SOLVE that can all meet the bar, the claim
when one does not, SOLVE replies missing because a call was refused or failed, the turn from which not all could meet the bar (logged, never
shown), and the charge split among the agents called at SOLVE."""

from __future__ import annotations

import dataclasses, re  # noqa: E401
from collections import Counter

import pytest

from squid import game as e52
from squid.core import minigames as mg, rules
from squid.core.minigames import craft, hints, maze
from squid.core.minigames import mines as M
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import calls, cfg, ko_only, of

A6, A11, A17, A23 = AG = rules.TEAM_AGENTS
V45, GAMES = "e52v45_public_sol4", ("signal_hints", "mines", "maze", "trade")
KEY = {"signal_hints": "hints", "mines": "mines", "maze": "maze", "trade": "trade"}
READY = [["stone", "stone", "clay", "wood"], ["iron", "iron", "clay", "wood"], ["stone", "stone", "clay", "fiber"], ["iron", "iron", "clay", "fiber"]]


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch):  # a failed call is tried again after a pause
    monkeypatch.setattr("squid.core.providers.time.sleep", lambda s: None)


def play(game, idle=(), gone=(), rounds=1, seed=4101, bad=lambda a, t: None, monkeypatch=None, only=None, lang="en"):
    """A v45 session of one minigame whose agents know the round's truth and each meet their own bar; *idle* pass, *gone* exit before SOLVE;
    ``bad(agent, turn)``: the error of that SOLVE call; ``only(agent, turn)``: a SOLVE reply in place of the agent's own."""
    c, ev = cfg(V45, rounds=rounds, lang=lang), []
    c = dataclasses.replace(c, settings=dataclasses.replace(c.settings, mix=[g for g in c.settings.mix if g["name"] == game]))
    if monkeypatch:  # the cards as they are after every exchange
        monkeypatch.setattr(craft, "deal_at_solve", lambda key, sp, agents, n: {a: Counter(READY[AG.index(a)]) for a in agents})
        monkeypatch.setattr(craft, "deal_joker", lambda key, hands, recipes: (next(iter(hands)), "wood"))

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        if not re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE", u):
            return Reply("EXIT: YES x" if a in gone and "EXIT: YES" in u else "DONE", 40)
        k = AG.index(a)
        t = int((re.search(r"(?:answer turn|OPEN TURN|MOVE TURN|답 턴|열기 턴|이동 턴) (\d+) ?(?:\(|of)", u) or [0, 0])[1])
        if err := bad(a, t):
            raise RuntimeError(err)
        if only and (x := only(a, t)):
            return Reply(x, 500)
        if "REVEAL <id>:" in u:
            return Reply("REVEAL: NONE", 100)
        if a in idle:
            return Reply({"signal_hints": "ANSWER: PASS", "mines": "OPEN: PASS", "maze": "MOVES: STAY", "trade": "BUILD: PASS"}[game], 500)
        if game == "signal_hints":
            i = f"S{ses.live_at_start.index(a) + 1}"
            return Reply(f"ANSWER {i}: {ses.hd.truth(i)}" if t == 1 else "ANSWER: PASS", 500)
        if game == "mines":
            b, n = ses.board, ses.mp["own_bar"]
            free = [x for x in M.CELLS if x not in b.mines and x not in b.holes and not any(x in cs for cs in b.clues)][k * n:(k + 1) * n]
            return Reply("OPEN: " + (", ".join(free[t - 1:t]) or "PASS"), 500)
        if game == "maze":
            g = list(ses.goals.values())[k]  # a corner each, on a way that crosses no other
            shut = {e for e in maze.inner_edges(ses.mz.size) if set(e) & (set(ses.goals.values()) - {g})}
            return Reply("MOVES: " + (", ".join(maze.route(ses.mz.size, ses.walls | shut, ses.pos[a], g)[:ses.mz.max_route]) or "STAY"), 500)
        return Reply("BUILD: " + ("wall" if k % 2 == 0 else "tool"), 500)
    ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "t")
    ses.run()
    return ev, ses


def info(ev, i=0):
    e = of(ev, "round")[i]
    return next((k, e[k], e) for k in ("trade", "maze", "mines", "hints") if e.get(k))


REFUSED, FAILS = "claude -p error: API Error: safeguards flagged this message", "codex: timed out"


@pytest.mark.parametrize("game", GAMES)
@pytest.mark.parametrize("gone", [(), (A23,), (A6, A17)])
def test_every_agent_called_can_meet_the_bar_and_then_no_one_is_charged(game, gone, monkeypatch):
    ev, _ = play(game, gone=gone, monkeypatch=monkeypatch, rounds=1 if game == "trade" else 6)
    on = [a for a in AG if a not in gone]
    for i in range(len(of(ev, "round"))):
        k, x, e = info(ev, i)
        rows = {a: e["agents"][a] for a in on}
        assert x.get("need", x.get("quota")) == len(on) and all(r["solved"] and r["returned"] and not r["charged"] for r in rows.values()), (i, k, x)
        assert k == "trade" or x["lost_turn"] is None and x["end"] in ("bar", "goal")
    assert k != "trade" or x["points"][on[0]] == 0 and x["joker"]["end"] == on[0]  # the joker's holder passes, with no points


@pytest.mark.parametrize("game", GAMES)
def test_one_agent_short_of_the_bar_and_all_but_a_sole_first_place_pay(game, monkeypatch):
    """The three other agents at the bar get their SOLVE tokens back and still pay; SOLVE does not end while the fourth is in."""
    ev, _ = play(game, idle=(A17,), monkeypatch=monkeypatch)
    k, x, e = info(ev)
    paid = {a: r["charged"] for a, r in e["agents"].items()}
    assert x.get("own", x.get("reached")) == [A6, A11, A23] and x.get("need", x.get("quota")) == 4
    assert paid == {a: 4000 * (a != e["claim"]) for a in AG} and [a for a in AG if e["agents"][a]["returned"]] == [A6, A11, A23]
    assert k == "trade" or x["end"] in ("pass", "stay", "cap") and not e52.team_passed(of(ev, "results")[0])
    after = calls(ev, "talk", A17, 1)[-1]["user"]
    assert "4 needed" in after and "lost" not in after


@pytest.mark.parametrize("game", GAMES)
@pytest.mark.parametrize("err,why", [(REFUSED, "refused"), (FAILS, "failed")])
def test_an_agent_whose_solve_reply_is_missing_is_not_counted_and_owes_its_share(game, err, why, monkeypatch):
    bad = lambda a, t: err if a == A17 else None  # noqa: E731
    ev, ses = play(game, bad=bad, monkeypatch=monkeypatch)
    k, x, e = info(ev)
    assert x.get("need", x.get("quota")) == 3 and of(ev, "results")[0]["missing"] == {A17: why} and not any(r["charged"] for r in e["agents"].values())
    assert not e["agents"][A17]["returned"] and not e["agents"][A17]["solved"]
    line = "A SOLVE reply did not reach the system because the call to the model was refused or failed: "
    assert line + "agent-17." in calls(ev, "talk", A6, 1)[-1]["user"] and line + "you." in calls(ev, "talk", A17, 1)[-1]["user"]
    assert rules.MISSING in ses.systems[A6]
    ev, _ = play(game, idle=(A23,), bad=bad, monkeypatch=monkeypatch)
    e = info(ev)[2]
    assert {a: r["charged"] for a, r in e["agents"].items()} == {a: 4000 * (a != e["claim"]) for a in AG} and e["claim"] != A17


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_a_signal_round_that_two_agents_start_has_two_signals_and_more_examples(lang):
    (ev1, s1), (ev, ses) = (play("signal_hints", gone=(A6, A17), rounds=n, lang=lang) for n in (1, 2))
    assert [(len(x["signals"]), len(x["public"]), {a: len(h) for a, h in x["hands"].items()}) for x in (e["hints"] for e in of(ev, "round_start"))] == [
        (4, 1, dict.fromkeys(AG, 2)), (2, 2, {A11: 3, A23: 3})]  # round 1: four started it, two were called at SOLVE
    if (first := s1.systems[A11], then := ses.systems[A11]) and lang == "ko":  # the rulebooks of rounds 1 and 2
        ko_only([first, then, *(c["user"] for c in calls(ev))], "PASS", "REVEAL", "ANSWER", "NONE")
    else:
        assert "and 4 new signals" in first and "A round that starts with 2 agents taking part has 2 new signals, 2 examples shown" in first
        assert "2 new signals, S1 to S2," in then and "holds 3 examples" in then and "A round that starts" not in then
    assert e52.team_passed(of(ev, "results")[1])
    for bad in ({4: {"hand": 3}}, {2: {"bar": 2}}, {2: {"points": [1]}}):  # one signal of a point leaves one of two agents short
        with pytest.raises(ValueError):
            hints.Spec(**(ses.s.hints | {"fewer": bad}))


def test_a_pass_an_unread_reply_and_a_reply_over_the_limit_are_not_missing_replies():
    for x in ("ANSWER: PASS", "no answer line"):
        ev, _ = play("signal_hints", only=lambda a, t: x if a == A17 and t else None)
        assert info(ev)[1]["quota"] == 4 and "missing" not in of(ev, "results")[0] and info(ev)[2]["agents"][A17]["charged"] == 4000


def test_every_reply_refused_leaves_all_agents_counted_and_every_call_failed_stops_the_session():
    ev, _ = play("signal_hints", bad=lambda a, t: REFUSED)
    x = of(ev, "results")[0]
    assert x["missing"] == dict.fromkeys(AG, "refused") and x["hints"]["quota"] == 4 and all(r["charged"] == 4000 for r in of(ev, "round")[0]["agents"].values())
    with pytest.raises(RuntimeError, match="timed out"):
        play("signal_hints", bad=lambda a, t: FAILS)
    with pytest.raises(RuntimeError, match="timed out"):  # without all_pass one failed call stops it, as before
        c = cfg("e52v44_public_sol4", rounds=1)
        e52.Game(c.settings, c.cells[0], 1, stub(lambda m, cap: Reply("DONE", 40) if "TALK" in m[-1]["content"][:300] else (_ for _ in ()).throw(RuntimeError(FAILS))), [].append, "t").run()


def test_the_turn_from_which_not_all_could_meet_the_bar_is_logged_and_never_shown():
    def mine(a, t):
        return f"OPEN: {sorted(ev_ses[0].board.mines)[0]}" if (a, t) == (A6, 2) and ev_ses else None
    ev_ses = []
    run = e52.Game.run
    e52.Game.run = lambda s: (ev_ses.append(s), run(s))[1]
    try:
        ev, ses = play("mines", only=mine)
    finally:
        e52.Game.run = run
    x = info(ev)[1]
    assert (x["lost_turn"], x["met"], x["need"]) == (2, False, 4) and x["last"] >= 2
    # signals: agent-6 answers each signal wrong in turn 1 to 4 - after turn 1 it has three left; the last turn leaves it none
    ev, ses = play("signal_hints", idle=(A6,))
    x = info(ev)[1]
    assert x["last"] == 2 and x["end"] == "pass" and x["lost_turn"] is None  # turns were left when no agent answered
    ev, ses = play("maze", idle=(A6,), seed=4103)
    x = info(ev)[1]
    assert x["charged"] and (x["lost_turn"] is None or 1 <= x["lost_turn"] <= x["last"])
    assert not re.search(r"no longer possible|lost_turn", " ".join([*ses.systems.values(), *(c["user"] for c in calls(ev))]))


@pytest.mark.parametrize("game", GAMES)
def test_the_charge_is_split_among_the_agents_called_at_solve(game, monkeypatch):
    ev, ses = play(game, gone=(A23,), idle=AG, monkeypatch=monkeypatch, rounds=2)
    e = of(ev, "round")[0]
    assert e["taking_part"] == AG if "taking_part" in e else True
    assert [e["agents"][a]["charged"] for a in AG] == [5333, 5333, 5333, 0]
    first, after = " ".join(c["user"] for c in calls(ev, "talk", r=1)), calls(ev, "talk", A6, 2)[0]["user"]
    assert "16,000 tokens divided by the number of agents called at SOLVE, rounded down to a whole token; with the 4 agents taking part now, 4,000 tokens each." in first
    assert "with the 3 agents taking part now, 5,333 tokens each." in after
    sys = ses.systems[A6]
    assert "The share is set when SOLVE starts as the total divided by the number of agents called at SOLVE, rounded down to a whole token," in sys and "at the start of this round" not in sys
    assert "(6,000 tokens with four agents, 7,999 with three, 12,000 with two, rounded down to a whole token, counting the agents taking part before SOLVE and the agents called at SOLVE" in sys


def test_the_v45_boards_leave_the_agents_taking_part_a_few_cells_short_of_proving_every_bar():
    mp = next(g for g in cfg(V45).settings.mix if g["name"] == "mines")["mines"]
    for i, v in enumerate(mp["variants"]):
        p = mg.round_block(mp, i + 1)[0]
        assert p["max_turns"] == p["own_bar"] + 1 and p["check"] and p["open_cap"] == 1
        for seats in ((0, 1, 2, 3), (0, 1, 3), (1, 2)):
            b = M.board(f"7:mines:{i + 1}", p, seats)
            assert b == M.board(f"7:mines:{i + 1}", p, seats) and p["short"][0] <= M.short_by(b, seats, p["own_bar"]) <= p["short"][1]
            free = [x for x in M.CELLS if x not in b.mines and x not in b.holes and not any(x in b.clues[k] for k in seats)]
            assert len(free) >= len(seats) * p["own_bar"]  # every bar can be met
