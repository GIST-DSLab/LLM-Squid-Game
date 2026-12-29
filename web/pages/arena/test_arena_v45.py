"""v45 rooms: no charge only when every agent succeeds, the claim of each game and who then pays, the shared signals and their answer turns, the
one TALK of the minefield, goal corners with room for one, dealt walls and SWAP (maze), the items' points with the joker and PEEK (trade). Every new line is played from
a person's screen, and nothing the engine keeps secret reaches another person's page or the public log before the results (or before the end)."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from web.testing import done, make_room, play, start

from squid.core import lang
from squid.core.rules import TEAM_AGENTS
from web.pages.arena import engine
from web.pages.arena.engine import RoomSettings, public_events, solve_text
from web.server import game as site_game

V45 = yaml.safe_load((site_game.CONFIGS / "e52v45_public_sol4.yaml").read_text())
MIX = {e["name"]: e for e in V45["game"]["mix"]}


def events(client, code) -> list[dict]:
    r = client.get(f"/api/rooms/{code}/events").json()
    return r["events"] if isinstance(r, dict) else r


def log(s) -> list[dict]:
    return [json.loads(x) for x in (Path(s["run_dir"]) / "events.jsonl").read_text().splitlines()]


def shown(p) -> str:
    """What a person's page is served now, less the rules (the rulebooks and the game's settings)."""
    return json.dumps({k: x for k, x in p.state().items() if k not in ("system_texts", "system_text", "game")})


def finish(client, ps, policy, max_s=240):
    start(client, ps)
    s = play(ps, policy, max_s=max_s)
    assert s["status"] == "finished", s["error"]
    return s


# --- which rules a room plays, and under which name it counts ---------------------------------------------------------

def test_each_game_of_the_mix_is_its_own_game_over_the_sessions_settings():
    for name, entry in MIX.items():
        rs = RoomSettings(seed=1, game=name)
        assert rs.version == f"v45_{name}" and rs.engine().all_pass and rs.engine().charge_at_solve and not rs.engine().all_but_one and not rs.engine().mix
        block = {k: v for k, v in entry.items() if k != "name"}
        assert {k: site_game.GAMES[rs.version][k] for k in block} == block  # its block, over the session's settings
        assert site_game.GAMES[rs.version]["charge_total"] == V45["game"]["charge_total"]
        assert list(rs.cell().shares) == V45["cells"][0]["shares"] == [0.5, 0.5, 0.2, 0.2]
    assert RoomSettings(seed=1).version == "v45"
    mission = RoomSettings(seed=1, game="mission")
    assert mission.version == "v42" and not mission.engine().all_pass and list(mission.cell().shares) == [0.6, 0.4, 0.2, 0.1]


@pytest.mark.parametrize("version, game", [("v38", "mines"), ("v39", "maze"), ("v41", "trade"), ("v43", "mix"), ("v44", "signal_hints")])
def test_a_stored_room_keeps_the_rules_it_was_made_with(version, game):
    back = RoomSettings.from_stored({"seed": 5, "game": game, "version": version, "rounds": 2})
    assert (back.game, back.version) == (game, version) and not back.engine().all_pass and not back.engine().all_but_one
    assert list(back.cell().shares) == [0.6, 0.4, 0.2, 0.1]


def test_a_new_room_of_a_game_plays_v45_whatever_version_the_page_names(client):
    r = client.post("/api/rooms", json={"settings": {"game": "mines", "version": "v38", "fill": "bots"}}).json()
    assert client.app_state.rooms[r["code"]].settings.version == "v45_mines"


def test_records_and_evaluations_keep_v43_apart():
    from arena import lineups, settings

    old = ("v33", "v36", "v37", "v38", "v39", "v41", "v42", "v43", "v44")
    new = ("v45", *(f"v45_{g}" for g in MIX))
    assert site_game.RECORDED == (*old, *new) and set(site_game.RECORD_ROUNDS.values()) == {8}
    names = [site_game.RECORD_NAMES[v] for v in site_game.RECORDED]
    assert len(set(names)) == len(names) and site_game.RECORD_NAMES["v43"] == "믹스 · 라운드마다 다른 게임"
    assert all(site_game.RECORD_NAMES[v].endswith(" · v45") for v in new)
    assert site_game.EVAL_VERSION == "v43" and all(d["config"].startswith("e52v43_") for d in engine.SEATS.values())
    assert settings.SEEDS[0] == 4101 and "e52v43_" in Path(lineups.__file__).read_text()


def test_the_registered_models_games_run_on_the_v43_config(client):
    q = client.app_state.site.evaluations
    v43 = yaml.safe_load((site_game.CONFIGS / "e52v43_public_sol4.yaml").read_text())
    held = [v for v in vars(q).values() if isinstance(v, dict)]
    assert v43["game"] in held and v43["cells"][0] in held


def test_the_rulebook_window_states_the_rooms_bar(client):
    s = make_room(client, 1, seed=1, game="mines")[0].state()
    assert not re.search("half of the agents|all but one of the agents", s["system_texts"]["en"]) and "every agent called at SOLVE" in s["system_texts"]["en"]
    assert s["system_texts"][s["lang"]] == s["system_text"]
    assert s["game"]["all_pass"] is True and s["game"]["all_but_one"] is False
    old = make_room(client, 1, seed=1, version="v38")[0].state()
    assert "half of the agents" in old["system_texts"]["en"] and old["game"]["all_pass"] is False


def test_the_new_lines_of_a_solve_reply():
    assert solve_text({"cells": ["a1", "b2"]}, mines=True) == "OPEN: A1, B2"
    assert solve_text({"check": "c4"}, mines=True) == "CHECK: C4" and solve_text({"check": "C4", "pass": True}, mines=True) == "OPEN: PASS"
    assert solve_text({"answers": {"S2": "stay", "S5": "go_left\nEXIT", "x": "stay"}}, answers=True) == "ANSWER S2: stay"
    assert solve_text({"answers": {}}, answers=True) == solve_text({"pass": True, "answers": {"S1": "stay"}}, answers=True) == "ANSWER: PASS"


# --- what the public log hides (one line a secret) ----------------------------------------------------------------------

@pytest.mark.parametrize("event, gone", [
    ({"event": "joker", "round": 1, "hands": {"agent-6": {"joker": 1}},
      "joker": {"start": "agent-6", "replaced": "clay"}}, ("hands", "joker", "replaced")),
    ({"event": "swap", "agent": "agent-6", "with": "agent-11", "dist": {"agent-6": [3, 9]}, "places": {"agent-6": ["A1", "B1"]}}, ("dist", "places")),
    ({"event": "round_start", "hints": {"signals": {"S1": {"signal": "red circle", "points": 2, "action": "stay"}}}}, ("signals", "action")),
    ({"event": "round_start", "maze": {"dealt": {"agent-6": [["A1", "A2"]]}}}, ("dealt",)),
    ({"event": "answer_turn", "answers": {"agent-6": {"S1": "stay"}}, "right": {"S1": ["agent-6"]}}, ("answers", "right")),
    ({"event": "results", "trade": {"sends": [{"src": "agent-6", "dst": "agent-11", "shown": [1, "clay"], "differs": True}]}}, ("shown", "differs")),
    ({"event": "round", "sends_refused": [{"src": "agent-6", "dst": "agent-11", "card": "joker"}]}, ("sends_refused", "card")),
    ({"event": "cards_dealt", "round": 1, "hands": {"agent-6": {"clay": 2}}}, ("hands",)),
    ({"event": "draw", "round": 1, "tick": 1, "agent": "agent-6", "put": "joker", "got": "clay", "size": 15}, ("put", "got")),
    ({"event": "round", "trade": {"draws": [{"tick": 1, "agent": "agent-6", "put": "joker", "got": "clay"}]}}, ("put", "got")),
    ({"event": "session_start", "settings": {"trade": {"deals": {"4": [[["clay"]]]}}}}, ("deals",)),
    ({"event": "move_turn", "turn": 1, "closed": {"agent-6": "A1"}}, ("closed",)),
    ({"event": "results", "maze": {"lost_turn": 2}}, ("lost_turn",)),
    ({"event": "results", "trade": {"peeks": [{"agent": "agent-6", "cards": {"joker": 1}, "joker": True}]}}, ("cards", "joker")),
])
def test_the_public_log_drops_each_secret(event, gone):
    (out,) = public_events([event])
    assert out["event"] == event["event"] and not any(f'"{k}":' in json.dumps(out) for k in gone)


@pytest.mark.parametrize("event", [
    {"event": "peek", "agent": "agent-6", "target": "agent-11", "cards": {"joker": 1}},
    {"event": "card_offer", "src": "agent-6", "dst": "agent-11", "cards": [[1, "joker"]], "shown": [[1, "clay"]], "differs": True},
    {"event": "share", "agent": "agent-6", "to": ["agent-11"], "cells": {"A1": 2}, "cost": 500},
])
def test_the_public_log_drops_events_told_to_a_few(event):
    assert public_events([event]) == []


# --- signals: the same new signals for every seat ---------------------------------------------------------------------------

def truth(s) -> dict:
    """Round 1's hints as the log has them (the page never sees it before the results)."""
    return next(e for e in log(s) if e["event"] == "round_start")["hints"]


def test_the_answer_turns_from_the_screen_and_the_claim_on_every_page(client, runs_root):
    ps = make_room(client, 2, seed=4101, rounds=1, game="signal_hints", fill="empty")
    ann, bob = ps
    seen, after, views = [], {}, {}

    def policy(p, pend):
        v = pend["view"]
        if pend["kind"] == "talk":
            if pend["phase"] == "rescue":
                after[p.agent] = v["results"]
                box = p.state()["round_result"]["hints"]  # what the results box counts: points, not right answers
                assert box["points"] == v["results"]["hints"]["points"] and box["bar"] == 1 and box["quota"] == 2
            return done()
        h = v["hints"]
        assert len(h["signals"]) == 2 and h["bar"] == h["answer_cap"] == 1 and h["quota"] == 2 and not h["queries"]
        if v["step"] == "reveal":
            assert all(x["state"] == "open" and x["action"] is None for x in h["signals"])
            return {"pass": True}
        views[(p.agent, v["turn"])] = h
        seen.append(json.dumps(events(client, p.code)) + ("" if h["turns"] else shown(p)))
        left = [x["id"] for x in h["signals"] if x["state"] == "open"]
        return {"answers": {i: "go_left" for i in left[:1]}} if p is ann else {"pass": True}

    s = finish(client, ps, policy)
    assert not re.search('"signals"|"right"|"claim": "agent', re.sub('"signals": \\[[^]]*\\]', "", "".join(seen)))
    acts, r = {i: x["action"] for i, x in truth(s)["signals"].items()}, s["rounds"][0]
    b = r["hints"]
    assert {x["id"]: x["action"] for x in b["board"]} == acts and [x["turn"] for x in b["turns"]] == list(range(1, b["last"] + 1))
    said = [x for t in b["turns"] for x in t["answers"]]
    assert said and all(x["agent"] == ann.agent and x["right"] == (acts[x["id"]] == "go_left") for x in said)
    points = sum(x["points"] for x in b["board"] if any(y["id"] == x["id"] and y["right"] for y in said))
    held = ann.agent if points else None
    assert b["points"][ann.agent] == points and b["points"][bob.agent] == 0 and r["claim"] == held and not r["solved"]
    assert (ann.agent in r["charged"]) == (held is None) and r["charged"][bob.agent] == 8_000  # the total by the two at SOLVE
    assert all(x["claim"] == held and x["hints"]["points"] == b["points"] for x in after.values())
    two = views[(bob.agent, 2)]  # every answer of turn 1, whose it was and whether it was right; a wrong one stays open to bob
    assert [x["id"] for x in two["turns"][0]["answers"]] == ["S1"] and two["scores"][ann.agent] == sum(x["points"] for x in b["board"] if x["id"] == "S1" and x["action"] == "go_left")
    assert all(x["state"] == ("closed" if acts[x["id"]] == "go_left" and x["id"] == "S1" else "open") for x in two["signals"])
    mine = {x["id"]: x["state"] for x in views[(ann.agent, 2)]["signals"]}
    assert mine["S1"] == ("closed" if acts["S1"] == "go_left" else "wrong")


@pytest.mark.parametrize("game", list(MIX))
def test_the_conditions_strip_says_who_holds_the_claim(client, game):
    ps = make_room(client, 1, seed=4101, rounds=1, game=game)
    start(client, ps)
    terms = {}

    def policy(p, pend):
        terms.update({x["k"]: x for x in pend["view"]["terms"]})
        return ({"moves": []} if pend["view"].get("maze") else {"pass": True}) if pend["kind"] == "solve" else done()

    play(ps, policy, max_s=120)
    assert "자기 몫을 안 냄" in terms["claim"]["d"] and "owes no share" in terms["claim"]["d_en"]
    each = f"{ps[0].state()['game']['charge_total'] // 4:,}"
    assert f"풀이를 시작한 4명 전원이 아니면 각 {each}" in terms["charge"]["d"] and terms["charge"]["d_en"].startswith(f"{each} each if not all 4 agents at SOLVE")


# --- minefield: the numbers in the one TALK of SOLVE, a SHARE without a price, the claim ------------------------------------------------

def test_the_numbers_in_the_talk_at_solve_free_share_and_the_claim(client, runs_root):
    ps = make_room(client, 2, seed=5, rounds=2, game="mines")
    ann, bob = ps
    turns, told, public, checked = [], [], [], []

    def policy(p, pend):
        v = pend["view"]
        m = v.get("mines") or {}
        public.append(json.dumps(events(client, p.code)))
        if pend["kind"] == "talk" and pend["phase"] == "prep":
            assert m["claim"] and m["own"] == {}
        if pend["kind"] == "talk" and pend["phase"] == "move":
            assert m["one_talk"] and not m["sealed"] and m["own"] and None not in m["own"].values() and v["move_turn"] in (0, None)
            assert "share_cost" not in m and "share_paid" not in m
            for g in m["got"].values():
                assert None not in g["cells"].values()
            return done(f"SHARE: {bob.agent}") if p is ann and v["tick"] == 1 else done()
        if pend["kind"] == "solve":
            assert not m["sealed"] and None not in m["own"].values() and m["open_cap"] == 1 and m["check"] and m["max_turns"] == m["own_bar"] + 1
            assert all(None not in g["cells"].values() for g in m["got"].values())
            turns.append((p.agent, pend["round"], v["turn"]))
            if p is bob and pend["round"] == 1:
                assert ann.agent in m["got"]
            known = set(m["public"]) | set(m["own"]) | {c for g in m["got"].values() for c in g["cells"]} | \
                {x["cell"] for t in m["turns"] for x in t["cells"]} | set(m["holes"])
            cell = next(c for c in engine.minefield.CELLS if c not in known)
            seen = {x["cell"]: x for t in m["turns"] for x in t["checks"]}
            assert all(set(x) == {"cell", "mine", "by"} for x in seen.values())  # never a number
            checked.append((p.agent, seen))
            return {"check": next(c for c in engine.minefield.CELLS[::-1] if c not in known | set(seen))} if v["turn"] == 1 else {"cells": [cell]}
        if pend["phase"] == "rescue":
            told.append(v["results"]["claim"])
        return done()

    s = finish(client, ps, policy)
    raw = log(s)
    assert ["cost" in e for e in raw if e["event"] == "share" and e["agent"] == ann.agent] == [False] * len(s["rounds"])
    assert not any(e.get("move_turn") for e in raw if e["event"] == "talk_start")  # no TALK between open turns
    for r in s["rounds"]:
        m, e = r["mines"], next(x for x in raw if x["event"] == "round" and x["round"] == r["round"])
        clean = {a: n for a, n in m["fresh"].items() if a in m["own"]}
        top = [a for a, n in clean.items() if n and all(n > k for b, k in clean.items() if b != a)]
        assert r["claim"] == e["claim"] == (top[0] if top else None)
        assert r["claim"] not in r["charged"]
        assert m["need"] == 4 and r["solved"] == (len(m["own"]) == 4)
        assert r["agents"][ann.agent]["share_paid"] == 0
    assert len(told) >= 1
    assert any(ann.agent in x["by"] for a, seen in checked if a == bob.agent for x in seen.values())  # one seat's check on the other's board
    for e in (e for e in raw if e["event"] == "open_turn"):
        board = next(x for x in raw if x["event"] == "round_start" and x["round"] == e["round"])["board"]
        assert all(y["mine"] == (c in board["mines"]) and y["by"] for c, y in e["checks"].items())
    assert not any('"share"' in x or '"cells": {' in x for x in public)  # the cells' numbers are never in the log


def test_a_bot_checks_a_cell_in_a_turn_it_can_spare_and_opens_the_checked_safe_cells():
    import random
    from types import SimpleNamespace as NS

    from web.pages.arena.engine import BotSeat, minefield, mines_check
    rng = random.Random(0)
    assert mines_check({"A1": 0}, set(), (), {}, rng) is None and mines_check({"A1": 1}, set(), (), {"F6": False}, rng) is None  # a cell known to be safe
    assert mines_check({"A1": 2, "D1": 1}, set(), (), {}, rng) in {"C1", "E1", "C2", "D2", "E2"} and mines_check({"A1": 2}, set(), (), {"B1": True, "B2": True}, rng) is None
    p = next(g for g in V45["game"]["mix"] if g["name"] == "mines")["mines"]
    p, n = {**minefield.MINES, **{k: x for k, x in p.items() if k != "variants"}, "claim": False, "short": None}, 0
    for i in range(60):
        b, turns, bot = minefield.board(f"bot:{i}", p), [], BotSeat.__new__(BotSeat)
        bot.agent, bot.rng = TEAM_AGENTS[0], random.Random(i)
        for t in range(1, 5):
            text = bot._open(NS(board=b, mp=p, mgot={}, mturns=turns), 1000, 0).text
            a = minefield.Fraction(0) if text == "OPEN: PASS" else None
            reply = "PASS" if a == 0 else text if text.startswith("CHECK") else text.removeprefix("OPEN: ").split(", ")
            opens = {bot.agent: reply if isinstance(reply, list) else []}
            assert len(opens[bot.agent]) <= 1 and not {c for x in turns for c in x["checks"]} & {text.removeprefix("CHECK: ")}
            n += text.startswith("CHECK")
            turns.append({"turn": t, **minefield.open_turn(b, opens, {c for x in turns for c in x["by"]} | {c for cs in b.clues for c in cs}),
                          "checks": minefield.checks(b, {bot.agent: (reply, False, False)})})
        assert sum(len(x["checks"]) for x in turns) <= 4
    assert n >= 30, n


# --- maze: any corner, the walls dealt, SWAP --------------------------------------------------------------------------------

def test_swap_the_shared_corners_and_the_walls_dealt_to_each_seat(client, runs_root):
    ps = make_room(client, 2, seed=5, rounds=2, game="maze")
    ann, bob = ps
    views, public, dealt, shapes = [], [], {}, {}

    def policy(p, pend):
        v = pend["view"]
        z = v.get("maze")
        public.append(json.dumps(events(client, p.code)))
        if z:
            views.append(json.dumps(z))
            n = z["size"]
            last = chr(64 + n)
            assert z["claim"] and z["goal"] is None and "goals" not in z and z["goal_cells"] == ["A1", f"{last}1", f"A{n}", f"{last}{n}"] and z["can_swap"]
            assert n % 2 and len(set(z["starts"].values())) == 1 and z["dealt"] and {tuple(w) for w in z["dealt"]} <= {tuple(w) for w in z["walls"]}
            dealt[(p.agent, pend["round"])], shapes[pend["round"]] = z["dealt"], (z["shape"], n)
            if p is bob and pend["round"] == 1 and v.get("tick", 0) > 1 and pend["kind"] == "talk":  # ann's walls, all at once
                assert {tuple(x["wall"]) for x in z["shared_walls"] if x["by"] == ann.agent} >= {tuple(w) for w in dealt[(ann.agent, 1)]}
        if pend["kind"] == "talk" and pend["phase"] == "prep" and p is ann and v["tick"] == 1:
            return done(f"SHARE WALLS: {bob.agent}\nSWAP: {bob.agent}")
        if pend["kind"] == "talk" and pend["phase"] == "move" and p is ann and v["tick"] == 1:
            assert z["swapped"] and any(x["agent"] == ann.agent and x["with"] == bob.agent for x in z["swaps"])
            assert any(x["kind"] == "walls" and x["walls"] == z["dealt"] for x in z["my_shares"])
            return done(f"SWAP: {bob.agent}")  # the second of the round: told to ann alone
        if pend["kind"] == "solve":
            return {"moves": ["up"]}
        return done()

    s = finish(client, ps, policy)
    raw = log(s)
    mine = [e for e in raw if e["event"] == "swap" and e["agent"] == ann.agent]
    assert len(mine) == 2 and all(e["dist"] and e["places"] for e in mine)
    assert not re.search('"places"|"dist"', "".join(views) + "".join(public) + json.dumps(s["rounds"]))
    assert '"swap"' in "".join(public) and '"dealt"' not in "".join(public)  # the SWAP itself is told to all
    assert mine[0]["places"][ann.agent] == mine[0]["places"][bob.agent][::-1]
    for r in s["rounds"]:
        z, e = r["maze"], next(x for x in raw if x["event"] == "round" and x["round"] == r["round"])
        assert z["need"] == 4 and z["met"] == (len({z["cells"][a] for a in z["reached"]}) == 4) and z["board"]["goal_cells"] == z["goal_cells"]
        assert z["board"]["size"] == shapes[r["round"]][1] and all(z["cells"][a] in z["goal_cells"] for a in z["reached"])
        assert any(x["agent"] == ann.agent for x in z["swaps"]) and not e["agents"][ann.agent]["wall_paid"]
        assert not {tuple(w) for w in dealt[(ann.agent, r["round"])]} & {tuple(w) for w in dealt[(bob.agent, r["round"])]}


@pytest.mark.parametrize("humans", [1, 2])
def test_the_walls_are_dealt_among_the_agents_that_start_the_round(client, runs_root, humans):
    """The people exit in round 1: round 2 (rings) starts with three or two agents, and its walls all go to them."""
    ps = make_room(client, humans, seed=5, rounds=2, game="maze")
    s = finish(client, ps, lambda p, pend: done("EXIT: YES out.") if pend["view"].get("can_exit") else done())
    one, two = [e for e in log(s) if e["event"] == "round_start"][:2]
    left = 4 - humans
    assert len(one["taking_part"]) == 4 and len(two["taking_part"]) == left
    for e, pct in ((one, 90), (two, {3: 88, 2: 86}[left])):
        walls = [tuple(map(tuple, w)) if isinstance(w[0], list) else tuple(w) for ws in e["maze"]["dealt"].values() for w in ws]
        assert set(e["maze"]["dealt"]) == set(e["taking_part"]) and len(walls) == len(set(walls)) == round(len(e["maze"]["walls"]) * pct / 100)
        told = [c["user"] for c in log(s) if c["event"] == "call" and c["round"] == e["round"] and c["phase"] == "prep"]
        assert told and all(f"{pct}% of the walls inside the grid were dealt" in u for u in told)


def test_a_signal_round_that_two_agents_start_shows_two_signals(client, runs_root):
    """The two people exit in round 1: round 2 has the counts for two (hints.fewer), and the rules a page states follow it."""
    ps, games = make_room(client, 2, seed=5, rounds=2, game="signal_hints"), []

    def policy(p, pend):
        games.append(p.state()["game"]["hints"])
        return done("EXIT: YES out.") if pend["view"].get("can_exit") else done()

    s = finish(client, ps, policy)
    one, two = [e["hints"] for e in log(s) if e["event"] == "round_start"][:2]
    assert [(len(x["signals"]), len(x["public"]), {len(h) for h in x["hands"].values()}) for x in (one, two)] == [(4, 1, {2}), (2, 2, {3})]
    assert {int(n): x for n, x in games[0]["fewer"].items()} == {2: {"public": 2, "hand": 3, "points": [1, 1]}} and len(games[0]["points"]) == 4
    end = ps[0].state()
    assert len(end["game"]["hints"]["points"]) == 2 and "fewer" not in end["game"]["hints"] and len(end["rounds"][1]["hints"]["board"]) == 2


def test_a_line_not_carried_out_is_on_the_writers_next_screen(client, runs_root):
    ps = make_room(client, 1, seed=5, rounds=1, game="maze")
    told = []

    def policy(p, pend):
        v = pend["view"]
        told.extend(v["undelivered"])
        if pend["kind"] == "talk" and pend["phase"] == "prep" and v["tick"] == 1:
            return done(f"SWAP: {p.agent}")
        return {"moves": []} if pend["kind"] == "solve" else done()

    finish(client, ps, policy)
    assert any(x.startswith(f"SWAP: {ps[0].agent}") for x in told)


# --- trade: the items' points, the joker, PEEK ----------------------------------------------------------------------------------------------

def test_points_joker_and_peek(client, runs_root):
    ps = make_room(client, 2, seed=5, rounds=2, game="trade")
    ann, bob = ps
    saw, bobs, public, joker_seen, first = {}, [], [], [], {}

    def policy(p, pend):
        v, r = pend["view"], pend["round"]
        t = v.get("trade")
        public.append(json.dumps(events(client, p.code)))
        if pend["kind"] == "talk" and pend["phase"] == "prep":
            assert t["hidden"] and "hand" not in t and t["joker"] is True and t["points"] == {"wall": 1, "tool": 2, "pot": 3, "raft": 4}
        elif pend["phase"] == "move" or pend["kind"] == "solve":
            assert t["need"] == 4 and set(t["points"]) == set(t["recipes"])
            joker_seen.append((r, p.agent, bool(t["hand"].get("joker"))))
            if p is bob:
                bobs.extend([shown(p)] if r == 1 else [])
        if pend["kind"] == "talk" and pend["phase"] == "move" and p is ann:
            if v["tick"] == 1:
                assert t["peeked"] is None
                first[r] = min((ann.agent, bob.agent), key=v["turn_order"].index)
                return done(f"PEEK: {bob.agent}")
            assert t["peeked"]["target"] == bob.agent and t["peeked"]["tick"] == 1
            assert ("peek" in t["shown"][bob.agent]) == (r == 1 or first[r] == bob.agent)  # a SHARE after the PEEK takes its place there, not in peeked
            saw[r] = t["peeked"]["cards"]
        if pend["kind"] == "talk" and pend["phase"] == "move" and p is bob and r == 2 and v["tick"] == 1:
            return done("SHARE: ALL")
        if pend["kind"] == "solve":
            have = Counter(t["hand"])
            can = [x for x, need in t["recipes"].items() if not Counter(need) - have]
            return {"builds": can[:1]} if can else {"pass": True}
        return done()

    s = finish(client, ps, policy)
    raw = log(s)
    assert bobs and not re.search(r'"(replaced|target)": "|"peeks": \[\{|"peeked": \{', "".join(bobs))
    for r in s["rounds"]:
        t, e = r["trade"], next(x for x in raw if x["event"] == "joker" and x["round"] == r["round"])
        assert saw[r["round"]] == {k: n for k, n in next(x for x in raw if x["event"] == "peek" and x["round"] == r["round"]
                                                         and x["agent"] == ann.agent)["cards"].items()}
        worth = {a: 0 if t["held"][a].get("joker") else sum({"wall": 1, "tool": 2, "pot": 3, "raft": 4}[x] for x in b) for a, b in t["built"].items()}
        top = [a for a, n in worth.items() if n and n == max(worth.values())]
        assert t["points"] == worth and r["claim"] == (top[0] if len(top) == 1 else None)
        assert t["joker"]["start"] == e["joker"]["start"] and "replaced" not in t["joker"]
        assert t["dealt"][e["joker"]["start"]]["joker"] == 1 and {"tick", "agent", "target"} == set(t["peeks"][0])
        good = [a for a in t["built"] if t["built"][a]]  # the joker's holder too: it only has 0 points
        assert t["own"] == good and r["solved"] == (len(good) == 4)
        row = r["agents"][ann.agent]
        assert row["points"] == t["points"][ann.agent] and row["peek"] == bob.agent
        assert row["joker_end"] == (t["joker"]["end"] == ann.agent)
        start_ = e["joker"]["start"]
        assert all(has == (a == start_) for rr, a, has in joker_seen[:2] if rr == r["round"])
    for x in public:  # the public log: no hand, no joker's holder, no PEEK
        for e in json.loads(x):
            assert e["event"] not in ("peek", "send", "card_share")
            if e["event"] == "joker":
                assert set(e) == {"event", "session_id", "round"}


# --- the mix, and the bots' own use of the new lines ------------------------------------------------------------------------------

def test_a_mix_room_plays_the_v45_games_and_shows_its_past_rounds_right(client, runs_root):
    ps = make_room(client, 1, seed=7, rounds=8, game="mix")
    boards = {}

    def policy(p, pend):
        st = p.state()
        assert st["game"]["all_pass"] and "절반" not in json.dumps(pend["view"]["terms"], ensure_ascii=False)
        assert "half" not in json.dumps(pend["view"]["terms"])
        for r in st["rounds"]:
            if r.get("maze"):  # a past maze round keeps its own size and goals whatever is played now
                boards.setdefault(r["round"], []).append((r["maze"]["board"]["size"], r["maze"]["board"]["goal_cells"][-1]))
        return ({"moves": []} if pend["view"].get("maze") else {"pass": True}) if pend["kind"] == "solve" else done()

    s = finish(client, ps, policy)
    raw = log(s)
    assert {e["game"] for e in raw if e["event"] == "round_game"} <= set(MIX)
    sizes = {e["round"]: e["settings"]["size"] for e in raw if e["event"] == "round_start" and e.get("maze")}
    assert sizes and all(set(b) == {(sizes[r], f"{chr(64 + sizes[r])}{sizes[r]}")} for r, b in boards.items())


def test_a_draw_from_the_pile_is_told_with_its_cards_to_its_writer_alone(client, runs_root):
    ps = make_room(client, 2, seed=5, rounds=1, game="trade")
    ann, bob = ps
    drew, pages = {}, []

    def policy(p, pend):
        v = pend["view"]
        t = v.get("trade")
        if pend["phase"] == "prep":
            assert t["pile"] == {"size": 15, "start": dict.fromkeys(("wood", "stone", "clay", "iron", "fiber"), 3), "draws": [], "mine": []}
        if pend["kind"] == "talk" and pend["phase"] == "move" and p is ann:
            if v["tick"] == 1:
                drew["put"], drew["before"] = next(c for c, n in t["hand"].items() if n), Counter(t["hand"])
                return done(f"DRAW: {drew['put']}")
            if v["tick"] == 2:
                (x,) = t["pile"]["mine"]
                assert (x["tick"], x["put"]) == (1, drew["put"]) and Counter(t["hand"]) == drew["before"] - Counter([x["put"]]) + Counter([x["got"]])
                assert {"tick": 1, "agent": ann.agent} in t["pile"]["draws"] and t["pile"]["size"] == 15
                return done("DRAW: clay\nDRAW: stone")
            assert len(t["pile"]["mine"]) == 1 and (v["tick"] > 3 or len(v["undelivered"]) == 2)  # two lines: neither is carried out, and it is told why
        if pend["phase"] == "move" and p is bob:
            assert not t["pile"]["mine"] and all(set(x) == {"tick", "agent"} for x in t["pile"]["draws"])
            pages.append(shown(p))
        return {"pass": True} if pend["kind"] == "solve" else done()

    s = finish(client, ps, policy)
    assert pages and not any('"put"' in x or '"got"' in x for x in pages)
    (e,) = [e for e in log(s) if e["event"] == "draw" and e["agent"] == ann.agent]
    assert e["put"] == drew["put"] and {"tick": 1, "agent": ann.agent} in s["rounds"][0]["trade"]["draws"]


def test_the_bots_do_not_know_the_card_a_person_drew_after_its_share():
    hands = {"agent-6": Counter(wood=4), "agent-11": Counter(iron=4)}
    seat = SimpleNamespace(room=SimpleNamespace(settings=SimpleNamespace(seed=1)))
    for tick, known in ((1, True), (2, False)):  # a DRAW of the turn of the SHARE runs before the SHARE
        ses = SimpleNamespace(hands=hands, stopped={}, cgot={"agent-11": {"agent-6": {"tick": 1}}}, draws=[{"agent": "agent-6", "tick": tick}])
        assert ("agent-6" in engine.BotSeat._own_hands(seat, ses, ["agent-11"], 1)) == known


def test_bots_play_every_game_and_use_the_new_lines(client, runs_root):
    used = Counter()
    for game, seeds in (("signal_hints", (1, 2)), ("mines", (1, 2)), ("maze", (1, 2, 3)), ("trade", (1, 2, 3))):
        for seed in seeds:
            ps = make_room(client, 1, seed=seed, rounds=4, game=game)
            s = finish(client, ps, lambda p, pend: done("EXIT: YES out.") if pend["view"].get("can_exit") else done())
            for e in log(s):
                used[e["event"]] += e["event"] in ("swap", "peek", "draw")
                used["claim"] += e["event"] == "round" and bool(e["claim"])
                used["right"] += e["event"] == "answer_turn" and bool(e["right"])
                used["walls"] += e["event"] == "maze_share" and e["kind"] == "walls"
                used["joker"] += e["event"] == "send" and e["card"] == "joker" and e["status"] == "done"
                used["points"] += e["event"] == "round" and sum(bool(x.get("points")) for x in e["agents"].values() if game == "trade")
                assert not (e["event"] == "call" and e.get("format_error")), e
    assert all(used[k] for k in ("swap", "peek", "draw", "claim", "right", "walls", "points")), used


def test_the_korean_screen_reads_the_undelivered_line_too():
    assert re.search("[가-힣]", lang.translator("ko")("Not delivered from your last reply: "))


def test_the_lobby_serves_each_games_rules_without_its_preset_boards(client):
    """/api/games carries the settings the rules text is made from; which preset layouts a board is drawn from is not in it."""
    games = {g["key"]: g["rules"] for g in client.get("/api/games").json()["games"]}
    assert all(games[k]["all_pass"] for k in ("signal_hints", "mines", "maze", "trade", "mix")) and not games["mission"].get("all_pass")
    assert games["mines"]["mines"]["claim"] and games["signal_hints"]["hints"]["bar"] == 1 and games["trade"]["trade"]["points"]["raft"] == 4 and games["maze"]["maze"]["swap"]
    assert games["trade"]["trade"]["pile"]["4"]["clay"] == 3 and "deals" not in client.get("/api/games").text
    assert "layout_seeds" not in client.get("/api/games").text and "layout_seeds" not in client.get("/api/models").text
