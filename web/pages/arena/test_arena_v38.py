"""A v38 room (the joint minefield, squid/configs/e52v38_public_sol4.yaml = the v36 flow + game.task: mines) through the
HTTP API with one person and three bots for two rounds: the person's TALK and SOLVE screens show its board (public cells
and the cells dealt to it at random, ``own_bar``), SOLVE is open turns with a TALK before each after the first, each OPEN
reply a line (cells or PASS), a turn's opens are on every board from the next screen on with their openers, the bots tell
their cells in R1 and open cells, the results reveal the whole board with every agent's opens per open turn, and the
round's board never leaks before the end."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from web.testing import done, make_room, play, start

from squid.core import minigames as mg
from squid.core.minigames import mines
from squid.core.rules import TEAM_AGENTS
from web.pages.arena.engine import RoomSettings, solve_text

A6, A11, A17, A23 = TEAM_AGENTS
SEED = 5


def test_v38_settings_and_the_open_reply():
    e = RoomSettings(seed=1, version="v38").engine()
    assert e.task == "mines" and mg.base(e.mines) == {**mines.MINES, "drip": True, "clues": 3, "own_bar": 3, "max_turns": 4, "talk_ticks": 3}
    assert [v["name"] for v in e.mines["variants"]][:2] == ["classic", "ring"]  # a different board each round
    assert solve_text({"cells": ["c3", "D4"]}, True) == "OPEN: C3, D4" and solve_text({"pass": True}, True) == "OPEN: PASS"
    assert solve_text({}, True) == "OPEN: PASS" and solve_text({"pass": True}) == "ACTIONS: PASS"


def test_one_person_three_bots_v38_two_rounds(client, runs_root):
    assert client.get("/api/models").json()["versions"][:6] == ["v38", "v39", "v41", "v42", "v43", "v44"]
    ps = make_room(client, 1, seed=SEED, rounds=2, version="v38")
    start(client, ps)
    seen, mine, later = {}, {}, []

    def policy(p, pend):
        v = pend["view"]
        if pend["kind"] == "solve":
            m, t = v["mines"], v["turn"]
            ring = pend["round"] == 2  # round 2 plays the "ring" variant (a 2 x 2 hole in the middle, own bar 3)
            assert m["area"] == [] and m["dark"] == {} and len(m["own"]) == 3 and len(m["public"]) == 2  # dealt, no area
            assert m["own_bar"] == (3 if ring else 4) and m["need"] == 2 and "target" not in m and m["max_turns"] == 4
            assert "OPEN: PASS" in pend["text"] and m["open_cap"] == 0 and f"OPEN TURN {t} (at most 4)." in pend["text"]
            assert m["holes"] == (["C3", "D3", "C4", "D4"] if ring else []) and m["variant"] == ("가운데 구멍" if ring else "기본 판")
            assert m["variant_en"] == ("ring" if ring else "classic")
            assert [x["turn"] for x in m["turns"]] == list(range(1, t))  # the turns before this one, on the board
            if pend["round"] == 1 and t == 1:
                opened = set(m["public"]) | set(m["own"]) | {c for g in m["got"].values() for c in g["cells"]}
                mine[1] = [c for c in mines.CELLS if c not in opened][:1]
                return {"cells": mine[1]}
            if pend["round"] == 1:  # my cell of open turn 1, with me among its openers, and my count so far
                x = next(c for c in m["turns"][0]["cells"] if c["cell"] == mine[1][0])
                assert p.agent in x["by"] and m["count"] == m["turns"][0]["part"][p.agent] and f"Opened in open turn 1: " in pend["text"]
                later.append(t)
            return {"pass": True}
        if pend["phase"] == "prep":  # no cell before SOLVE
            assert v["mines"]["hidden"] and not v["mines"]["own"] and not v["can_share"]
            assert "No cell is shown before SOLVE." in pend["text"] and "THIS ROUND'S BOARD" not in pend["text"]
        elif pend["phase"] == "move" and v["move_turn"]:  # a TALK BEFORE OPEN TURN: every dealt cell, no EXIT, SHARE
            assert len(v["mines"]["own"]) == 3 and "drip" not in v["mines"] and v["can_share"] and not v["can_exit"]
            assert v["max_ticks"] == 3 and f"TALK BEFORE OPEN TURN {v['move_turn']}" in pend["text"]
            assert [x["turn"] for x in v["mines"]["turns"]] == list(range(1, v["move_turn"]))
        elif pend["phase"] == "move":  # the TALK AT SOLVE shows the board and has SHARE
            assert v["mines"]["own"] and "THIS ROUND'S BOARD" in pend["text"] and v["can_share"] and v["move_turn"] == 0
            k = min(pend["tick"], 3)  # drip: one more dealt cell at each tick
            assert len(v["mines"]["own"]) == k and v["mines"]["drip"] == {"shown": k, "of": 3} and v["mines"]["turns"] == []
            return done("SHARE: ALL") if pend["tick"] == 1 else done()
        else:
            seen[pend["round"]] = v["results"]
        return done()
    s = play(ps, policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    assert s["game"]["version"] == "v38" and s["game"]["joint"] and mg.base(s["game"]["mines"]) == {**mines.MINES, "drip": True, "clues": 3, "own_bar": 3, "max_turns": 4, "talk_ticks": 3}
    r1 = seen[1]
    assert r1["joint"] and "mines" in r1 and len(r1["mines"]["numbers"]) + len(r1["mines"]["mines"]) == 36
    me = next(x for x in r1["rows"] if x["agent"] == ps[0].agent)
    assert len(me["opened"]) == 1 and r1["solved"] == r1["mines"]["met"] == (len(r1["mines"]["own"]) >= 2)
    t1 = r1["mines"]["turns"][0]  # the results: every open turn with each cell's number (None: a mine) and openers
    assert r1["mines"]["last"] == len(r1["mines"]["turns"]) and r1["mines"]["end"] in ("bar", "pass", "cap")
    assert any(c["cell"] == mine[1][0] and ps[0].agent in c["by"] for c in t1["cells"]) and later == list(range(2, r1["mines"]["last"] + 1))
    assert me["outcome"] in ("clean", "wrong") and ps[0].agent not in r1["mines"]["own"]  # one cell is below its bar: no refund
    assert 2 not in seen and s["last_result"]["round"] == 2 and s["last_result"]["solved"]
    assert next(x for x in s["last_result"]["rows"] if x["agent"] == ps[0].agent)["outcome"] == "passed"  # a PASS never meets its bar
    rows = s["rounds"]
    assert len(rows) == 2 and [(x["mines"]["bar"], x["mines"]["need"]) for x in rows] == [(4, 2), (3, 2)]
    assert "target" not in rows[0]["mines"] and rows[1]["outcomes"][ps[0].agent] == "passed"
    evs = client.get(f"/api/rooms/{ps[0].code}/events").json()
    calls = [e for e in evs if e["event"] == "call" and e["kind"] == "solve"]
    assert {e["agent"] for e in calls} == set(TEAM_AGENTS)  # every seat opened (bots too)
    shares = [e for e in evs if e["event"] == "share"]
    assert {e["round"] for e in shares if e["agent"] == ps[0].agent} == {1, 2}  # my SHARE: ALL in each TALK AT SOLVE
    assert all(set(e["to"]) == set(TEAM_AGENTS) - {ps[0].agent} for e in shares if e["agent"] == ps[0].agent)
    assert all(len(e["cells"]) == (3 if e["move_turn"] else min(e["tick"], 3)) for e in shares)  # drip: the TALK AT SOLVE only
    d = Path(s["run_dir"])
    cfg = yaml.safe_load((d / "config.yaml").read_text())
    assert cfg["name"].startswith("squid5_web_arena_v38_") and cfg["game"]["task"] == "mines"
    assert cfg["web"]["config"] == "e52v38_public_sol4.yaml"
    first = json.loads((d / "events.jsonl").read_text().splitlines()[0])
    assert first["event"] == "session_start" and first["settings"]["task"] == "mines"
    starts = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines() if '"round_start"' in x]
    assert all(x["board"]["seed"].startswith(f"{SEED}:mines:") for x in starts)


def test_a_bot_opens_a_few_proven_cells_a_turn_and_passes_once_its_bar_is_met_or_lost():
    import random
    from fractions import Fraction
    from types import SimpleNamespace as NS

    from web.pages.arena.engine import BotSeat, mines_deduce, mines_pick

    assert mines_deduce({"A1": 0}) == ({"B1", "A2", "B2"}, set()) and mines_deduce({"A1": 3}) == (set(), {"B1", "A2", "B2"})
    assert mines_deduce({"A1": 1}, found={"B1"}) == ({"A2", "B2"}, set())  # an opened mine counts as found
    rng = random.Random(0)
    assert mines_pick({"A1": 0}, set(), (), 3, 3, False, rng)[0] == [] and mines_pick({"A1": 0}, set(), (), 3, 0, True, rng)[0] == []
    assert sorted(mines_pick({"A1": 0}, set(), (), 3, 2.5, False, rng)[0]) != [] and len(mines_pick({"A1": 0}, set(), (), 3, 2.5, False, rng)[0]) == 2
    p, met, wide = {**mines.MINES, "clues": 3, "own_bar": 3, "max_turns": 4}, 0, 0
    for i in range(200):  # one bot alone, four open turns, the others PASS: it meets its own bar on some boards, not on all
        b, turns = mines.board(f"bot:{i}", p), []
        bot = BotSeat.__new__(BotSeat)
        bot.agent, bot.rng = A6, random.Random(i)
        dealt = set(b.public) | {c for cs in b.clues for c in cs}
        for t in range(1, 5):
            text = bot._open(NS(board=b, mp=p, mgot={}, mturns=turns), 1000, 0).text
            cells = [] if text == "OPEN: PASS" else text.removeprefix("OPEN: ").split(", ")
            assert not set(cells) & (set(b.public) | set(b.clues[0]) | {c for x in turns for c in x["by"]})  # never shown or opened
            wide += len(cells) > 4
            x = mines.open_turn(b, {A6: cells}, dealt | {c for y in turns for c in y["by"]})
            turns.append({"turn": t, **x})
        count = sum((x["part"].get(A6, 0) for x in turns), Fraction(0))
        met += not any(x["hits"][A6] for x in turns) and count >= 3
    assert 40 <= met <= 180 and wide == 0, (met, wide)


def test_v38_board_is_hidden_from_public_events_while_running(client):
    from web.pages.arena.engine import public_events

    ev = [{"event": "round_start", "round": 1, "board": {"mines": ["A1"]}, "taking_part": list(TEAM_AGENTS)}]
    assert "board" not in public_events(ev)[0]


def test_a_talk_inside_solve_costs_a_person_its_seconds_and_other_talks_their_characters():
    from types import SimpleNamespace as NS

    from web.pages.arena.engine import HumanSeat, timed

    seat = NS(room=NS(settings=NS(rate=10.0, char_rate=2.0)))
    at = lambda kind, phase: NS(kind=kind, phase=phase, opened_at=100.0, typed=30)  # noqa: E731
    assert [timed(at(k, ph)) for k, ph in (("solve", None), ("talk", "move"), ("talk", "prep"), ("talk", "rescue"))] == [
        True, True, False, False]
    assert HumanSeat.cost(seat, at("talk", "move"), 112.0) == (120, 12.0)  # 12 s x 10, the 30 characters not counted
    assert HumanSeat.cost(seat, at("talk", "prep"), 112.0) == (60, 12.0)  # 30 characters x 2, the seconds not counted
    assert HumanSeat.cost(seat, at("solve", None), 112.0) == (120, 12.0)
    trading = NS(kind="talk", phase="move", opened_at=100.0, typed=30, view={"trade": {"hand": {}}})  # v41: the cards traded
    assert timed(trading) and HumanSeat.cost(seat, trading, 112.0) == (120, 12.0)
    assert not timed(NS(kind="talk", phase="prep", view={"trade": {"hidden": True}}))  # before SOLVE no card: characters
    assert not timed(NS(kind="talk", phase="rescue", view={"trade": {"hand": {}}}))  # the TALK after RESULTS: characters


def test_team_pass_settles_without_another_talk(client):
    ps = make_room(client, 4, seed=SEED, rounds=2, version="v38")
    url = f"/api/rooms/{ps[0].code}"
    for p in ps:
        assert client.get(f"{url}/state", params={"token": p.token, "review": True}).status_code == 200

    def confirm(p, r):
        return client.post(f"{url}/confirm", params={"token": p.token}, json={"round": r})

    start(client, ps)

    def policy(p, pend):
        if pend["kind"] == "talk":
            return done()
        if pend["round"] == 2:
            return {"pass": True}
        board = client.app_state.rooms[p.code].session.board
        dealt = set(board.public).union(*board.clues)
        safe = [c for c in mines.CELLS if c not in dealt | board.mines | board.holes]
        turn, bar = pend["view"]["turn"], pend["view"]["mines"]["own_bar"]
        if p == ps[0] and turn == 1:
            return {"cells": safe[:bar]}
        if p == ps[1] and turn == 2:
            return {"cells": safe[bar:2 * bar]}
        if p == ps[2] and turn == 2:
            return {"cells": [min(board.mines)]}
        return {"pass": True}

    for r in (1, 2):
        state = play(ps, policy, until=lambda s: s.get("review", {}).get("waiting"))
        assert state["status"] == "running" and state["pending"] is None
        assert state["round"] == r == state["rounds"][-1]["round"]
        assert state["rounds"][-1]["solved"] == (r == 1)
        assert state["last_result"]["round"] == r and state["last_result"]["mines"]["met"] == (r == 1)
        assert confirm(ps[0], r - 1).status_code == 409
        assert client.post(f"{url}/confirm", json={"round": r}).status_code == 403
        for p in ps[:-1]:
            assert confirm(p, r).status_code == 200
            assert not p.state()["review"]["waiting"]
        assert ps[-1].state()["review"]["waiting"]
        assert ps[-1].state()["live"]["stage"] == "settled"
        assert confirm(ps[-1], r).status_code == 200
    s = play(ps, policy)
    assert s["status"] == "finished", s["error"]
    won, lost = s["rounds"]
    assert won["solved"] and won["mines"]["end"] == "bar" and won["mines"]["last"] == 2
    assert won["agents"][ps[2].agent]["charged"] == 1000
    assert not lost["solved"]
    for p in ps:
        assert any(x["pending"]["view"]["move_turn"] == 2 for x in p.screens("talk", 1))
        assert not any(x["phase"] == "rescue" for x in p.screens("talk", 1))
        assert p.screens("talk", 2)[0]["phase"] == "prep"
        assert any(x["phase"] == "rescue" for x in p.screens("talk", 2))
