"""A v39 room (squid/configs/e52v39_public_sol4.yaml = the v36 round on the invisible-wall maze; SOLVE
is up to max_turns move turns) through the HTTP API: one person and three bots play two rounds. Each move turn is one SOLVE
screen with the seat's own view of the maze (its own cell, the others' last known cells, the walls it hit or was shown),
its own last turn and its chats; a TALK reply may carry SHARE POSITION / SHARE WALL lines
and TO lines (the same chats as TALK), which reach the others when the turn ends. The TALK after RESULTS shows how SOLVE
ended, each seat's cells and wall hits, the goal, the refund and the wall cost, and takes no SHARE; the run directory logs
every move turn."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from web.testing import done, make_room, play, start

from squid.core.minigames import maze
from squid.core.rules import TEAM_AGENTS
from web.pages.arena.engine import RoomSettings

A6, A11 = TEAM_AGENTS[:2]


def route(view: dict) -> list[str]:  # the shortest route over the walls the screen draws (an unknown wall counts as open)
    m = view["maze"]
    walls = {maze.edge(maze.cell(a), maze.cell(b)) for a, b in m["walls"]}
    return maze.route(m["size"], walls, maze.cell(m["positions"][view["you"]]), maze.cell(m["goal"]))[:m["max_route"]]


def test_v39_one_person_three_bots_move_turns_chat_share_and_results(client, runs_root):
    m = client.get("/api/models").json()
    assert m["maze"] == ["v39", "v45_maze"] and m["joint"]["v39"] == 1
    e = RoomSettings(seed=1, version="v39").engine()
    assert e.maze["corners"] and e.maze["max_route"] == 7 and e.maze["max_turns"] == 9 and e.maze["bump_cost"] == 300
    assert not {"explore_target", "min_path", "maze_rounds"} & set(e.maze)
    ps = make_room(client, 1, seed=7, rounds=2, version="v39", rate=50)
    start(client, ps)
    seen, sent, results = [], {}, {}

    def policy(p, pend):
        v = pend["view"]
        seen.append(pend)
        if pend["phase"] == "prep" and pend["round"] == 2:
            results[1] = p.state()["last_result"]
        if pend["kind"] == "solve":  # a move turn's reply is MOVES only
            mv = route(v)
            sent[(pend["round"], v["turn"])] = mv
            return {"moves": mv}
        if v["phase"] == "move" and v["move_turn"] == 2 and pend["tick"] == 1:  # the TALK before move turn 2: SHARE and a line
            return {"text": f"SHARE POSITION: {A11}\nTO R1: hello before move turn 2\nDONE"}
        return done()
    s = play(ps, policy, max_s=180, hold=0.05)
    assert s["status"] == "finished", s["error"]
    assert s["game"]["version"] == "v39" and s["game"]["maze"]["corners"] and s["game"]["maze"]["max_turns"] == 9
    assert "SOLVE is a series of move turns, at most the round's number." in s["system_texts"]["en"]  # variants
    assert "이동 턴" in s["system_texts"]["ko"]
    solve = [x for x in seen if x["kind"] == "solve"]
    assert solve and all(x["view"]["maze"]["size"] == 10 and x["view"]["maze"]["goal"] == "A1" and x["view"]["maze"]["goals"][A11] == "J1"
                     and x["view"]["maze"]["need"] == 2 and x["view"]["maze"]["positions"][A6] and not x["view"]["can_share"] for x in solve)
    assert [x["view"]["turn"] for x in solve if x["round"] == 1][:2] == [1, 2] and all(x["tick"] == x["view"]["turn"] for x in solve)
    one, two = solve[0]["view"], solve[1]["view"]
    assert one["last_turn"] is None and one["maze"]["positions"][A6] == "E5" and "MOVE TURN 1 (at most 9)." in solve[0]["text"]
    me1 = next(r for r in two["last_turn"]["rows"] if r["agent"] == A6)
    assert me1["moves"] == sent[(1, 1)] and [r["agent"] for r in two["last_turn"]["rows"]] == [A6]  # its own row only
    assert set(two["maze"]["positions"]) <= set(two["maze"]["starts"]) and two["maze"]["positions"][A6] == me1["to"]
    assert all(two["maze"]["positions"][b] == two["maze"]["starts"][b] for b in two["maze"]["positions"] if b != A6)  # nothing shared
    r1 = next(x for x in two["rooms"] if x["id"] == "R1")
    assert any(msg["text"] == "hello before move turn 2" and msg["phase"] == "move" and msg["mt"] == 2 for msg in r1["msgs"])
    between = [x for x in seen if x["kind"] == "talk" and x["view"]["phase"] == "move"]
    assert between and all(x["view"]["can_share"] and x["view"]["last_turn"] and x["view"]["maze"] for x in between)
    assert between[0]["view"]["move_turn"] == 2 and "TALK BEFORE MOVE TURN 2" in between[0]["text"]
    resc = [x for x in seen if x["kind"] == "talk" and x["view"]["phase"] == "rescue"]
    assert not resc and all(x["solved"] for x in s["rounds"])
    prep = [x for x in seen if x["kind"] == "talk" and x["view"]["phase"] == "prep"]
    assert prep and all(x["view"]["can_share"] for x in prep)
    res = results[1]
    assert res["round"] == 1 and s["last_result"]["round"] == 2
    mz, rows = res["maze"], res["rows"]
    assert mz["end"] in ("goal", "stay", "cap") and res["solved"] == (len(mz["reached"]) >= 2) == mz["met"] and mz["need"] == 2
    assert mz["goals"] == dict(zip(TEAM_AGENTS, ("A1", "J1", "A10", "J10")))
    assert mz["board"]["size"] == 10 and mz["board"]["goals"] == mz["goals"] and mz["board"]["walls"]  # the whole maze, at RESULTS
    assert len(mz["turns"]) == mz["last"] and all(set(t["rows"][0]) == {"agent", "from", "to", "stopped", "reached"} for t in mz["turns"])
    assert all(r["refunded"] == r["reached"] and r["wall_cost"] <= 300 * r["hits"] for r in rows)  # paid at the move turns
    mine = next(r for r in rows if r["agent"] == A6)
    assert mine["from"] == "E5" and [x["moves"] for x in res["my_turns"]] == [sent[(1, t)] or [] for t in range(1, mz["last"] + 1)]
    d = Path(s["run_dir"])
    cfg = yaml.safe_load((d / "config.yaml").read_text())
    assert cfg["name"].startswith("squid5_web_arena_v39_") and cfg["web"]["config"] == "e52v39_public_sol4.yaml"
    ev = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
    assert ev[0]["settings"]["maze"]["max_turns"] == 9
    turns = [e for e in ev if e["event"] == "move_turn"]
    assert turns and [e["turn"] for e in turns if e["round"] == 1] == list(range(1, mz["last"] + 1))
    assert all(set(e["paid"]) <= set(e["bumps"]) and e["balances"] for e in turns)  # a wall hit is paid at its move turn
    starts = {e["round"]: e["maze"]["walls"] for e in ev if e["event"] == "round_start"}  # the whole maze, each settled round
    assert mz["board"]["walls"] == starts[1]
    assert [x["maze"]["board"] for x in s["rounds"]] == [{"size": 10, "goal": None, "walls": starts[r],  # round 2: loops
                                                         "goals": dict(zip(TEAM_AGENTS, ("A1", "J1", "A10", "J10")))} for r in (1, 2)]
    shares = [e for e in ev if e["event"] == "maze_share"]
    assert any(e["src"] == A6 and e["round"] == 1 and e["phase"] == "move" and e["dst"] == [A11] and e["kind"] == "position"
               and e["cell"] == me1["to"] for e in shares)
    assert all(e["dst"] and e["src"] not in e["dst"] and e["phase"] == "move" for e in shares if e["src"] != A6)  # bots: in the TALKs between turns
    assert [e["maze"]["seed"] for e in ev if e["event"] == "round_start"] == ["7:1", "7:2"]  # a new maze every round
