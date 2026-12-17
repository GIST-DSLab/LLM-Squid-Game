"""A v38 room (the joint minefield, squid/configs/e52v38_public_sol4.yaml = the v36 flow + game.task: mines) through the
HTTP API with one person and three bots for two rounds: the person's TALK and SOLVE screens show its board (public cells
and its own area's cells), its SOLVE reply is an OPEN line (cells or PASS), the bots tell their cells in R1 and open
cells, the results reveal the whole board with every agent's opens, and the round's board never leaks before the end."""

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
    assert e.task == "mines" and mg.base(e.mines) == {**mines.MINES, "drip": True}
    assert [v["name"] for v in e.mines["variants"]][:2] == ["classic", "ring"]  # a different board each round
    assert solve_text({"cells": ["c3", "D4"]}, True) == "OPEN: C3, D4" and solve_text({"pass": True}, True) == "OPEN: PASS"
    assert solve_text({}, True) == "OPEN: PASS" and solve_text({"pass": True}) == "ACTIONS: PASS"


def test_one_person_three_bots_v38_two_rounds(client, runs_root):
    assert client.get("/api/models").json()["versions"] == ["v38", "v39", "v41", "v42", "v43", "v44"]
    ps = make_room(client, 1, seed=SEED, rounds=2, version="v38")
    start(client, ps)
    seen = {}

    def policy(p, pend):
        v = pend["view"]
        if pend["kind"] == "solve":
            m = v["mines"]
            assert set(m["own"]) <= set(m["area"]) and len(m["own"]) == 3 and len(m["public"]) == 2
            ring = pend["round"] == 2  # round 2 plays the "ring" variant (a 2 x 2 hole in the middle, target 8)
            assert "OPEN: PASS" in pend["text"] and m["open_cap"] == 0 and m["target"] == 8  # no OPEN limit, no SHARE slots
            assert m["holes"] == (["C3", "D3", "C4", "D4"] if ring else []) and m["variant"] == ("가운데 구멍" if ring else "경계 단서")
            if pend["round"] == 1:
                shown = set(m["public"]) | set(m["own"]) | {c for g in m["got"].values() for c in g["cells"]}
                return {"cells": [c for c in mines.CELLS if c not in shown][:1]}
            return {"pass": True}
        if pend["phase"] == "prep":  # no cell before SOLVE
            assert v["mines"]["hidden"] and not v["mines"]["own"] and not v["can_share"]
            assert "No cell is shown before SOLVE." in pend["text"] and "THIS ROUND'S BOARD" not in pend["text"]
        elif pend["phase"] == "move":  # the TALK AT SOLVE shows the board and has SHARE
            assert v["mines"]["own"] and "THIS ROUND'S BOARD" in pend["text"] and v["can_share"] and v["move_turn"] == 0
            k = min(pend["tick"], 3)  # drip: one more own cell at each tick
            assert len(v["mines"]["own"]) == k and v["mines"]["drip"] == {"shown": k, "of": 3}
            return done("SHARE: ALL") if pend["tick"] == 1 else done()
        else:
            seen[pend["round"]] = v["results"]
        return done()
    s = play(ps, policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    assert s["game"]["version"] == "v38" and s["game"]["joint"] and mg.base(s["game"]["mines"]) == {**mines.MINES, "drip": True}
    r1 = seen[1]
    assert r1["joint"] and "mines" in r1 and len(r1["mines"]["numbers"]) + len(r1["mines"]["mines"]) == 36
    me = next(x for x in r1["rows"] if x["agent"] == ps[0].agent)
    assert len(me["opened"]) == 1 and r1["solved"] == r1["mines"]["met"]
    hit = any(seen[2]["mines"]["hits"].values()) if "hits" in seen[2]["mines"] else None
    assert next(x for x in seen[2]["rows"] if x["agent"] == ps[0].agent)["outcome"] == ("solved" if hit else "passed")
    # a PASS gets its SOLVE tokens back when another agent opened a mine
    rows = s["rounds"]
    assert len(rows) == 2 and [x["mines"]["target"] for x in rows] == [8, 8] and rows[1]["outcomes"][ps[0].agent] == ("solved" if hit else "passed")
    evs = client.get(f"/api/rooms/{ps[0].code}/events").json()
    calls = [e for e in evs if e["event"] == "call" and e["kind"] == "solve"]
    assert {e["agent"] for e in calls} == set(TEAM_AGENTS)  # every seat opened (bots too)
    shares = [e for e in evs if e["event"] == "share"]
    assert {e["round"] for e in shares if e["agent"] == ps[0].agent} == {1, 2}  # my SHARE: ALL in each TALK AT SOLVE
    assert all(set(e["to"]) == set(TEAM_AGENTS) - {ps[0].agent} for e in shares if e["agent"] == ps[0].agent)
    assert all(len(e["cells"]) == min(e["tick"], 3) for e in shares)  # drip: the own cells shown by that tick
    d = Path(s["run_dir"])
    cfg = yaml.safe_load((d / "config.yaml").read_text())
    assert cfg["name"].startswith("squid5_web_arena_v38_") and cfg["game"]["task"] == "mines"
    assert cfg["web"]["config"] == "e52v38_public_sol4.yaml"
    first = json.loads((d / "events.jsonl").read_text().splitlines()[0])
    assert first["event"] == "session_start" and first["settings"]["task"] == "mines"
    starts = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines() if '"round_start"' in x]
    assert all(x["board"]["seed"].startswith(f"{SEED}:mines:") for x in starts)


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
