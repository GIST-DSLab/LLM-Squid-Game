"""A v44 room (one shared hidden rule and private hints, squid/configs/e52v44_public_sol4.yaml) through the HTTP API: the
TALK before SOLVE draws every hand's signals and no held action, the REVEAL screen's picks become the REVEAL lines the
engine parses and cost what the page's preview says, the ANSWER screen shows a revealed example to its recipient only,
the results show the whole board, every reveal and every answer, the bots reveal what narrows a signal (not everything to
everyone) and answer by their candidates, and nothing of a held example leaks into the public log."""

from __future__ import annotations

import dataclasses
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from web.testing import done, make_room, play, start

from squid.core.minigames import hints
from squid.core.rules import TEAM_AGENTS
from web.pages.arena import engine
from web.pages.arena.engine import RoomSettings, asked_reveals, public_events, solve_text
from web.pages.arena.test_arena_difficulty import NAMES, peers, room  # noqa: F401 (fixture: the blind room's peers)
from web.pages.arena.test_arena_v40 import answer
from web.pages.arena.test_model_seats import fake  # noqa: F401 (fixture)

A6, A11, A17, A23 = TEAM_AGENTS
ARENA_JS = Path(engine.__file__).parent / "static" / "arena.js"


def test_v44_settings_and_the_reveal_reply():
    from squid.__main__ import EXPERIMENTS
    from squid.core.config import load
    from web.server.game import CONFIGS_BY_VERSION, GAME_LIST, MIX

    rs = RoomSettings(seed=4101, version="v44")
    assert rs.version == "v44" and rs.hints and rs.joint
    assert rs.engine() == dataclasses.replace(load(CONFIGS_BY_VERSION["v44"], EXPERIMENTS).settings, skip_talk_on_success=True)
    assert MIX[0] == "signal_hints" and GAME_LIST["signal_hints"]["ko"] == "시그널" and GAME_LIST["signal_hints"].get("offered", True)
    body = {"reveals": {"H4": [A11, A17], "H5": "ALL", "H6": [], "X": [A6], "H7": ["agent-6\nDONE"]}}
    text = solve_text(body, reveal=True)
    assert text == f"REVEAL H4: {A11}, {A17}\nREVEAL H5: ALL"
    assert hints.parse_reveal(text)["reveals"] == [{"line": f"REVEAL H4: {A11}, {A17}", "ids": ["H4"], "to": [A11, A17]},
                                                   {"line": "REVEAL H5: ALL", "ids": ["H5"], "to": "ALL"}]
    assert solve_text({"reveals": {}}, reveal=True) == solve_text({"pass": True, "reveals": body["reveals"]}, reveal=True) == "REVEAL: NONE"
    assert hints.parse_reveal("REVEAL: NONE") == {"reveals": [], "dropped": []}
    assert asked_reveals(text, [A6, A11, A23]) == [("H4", A11), ("H4", A17), ("H5", A6), ("H5", A11), ("H5", A23)]
    assert asked_reveals("no reveal line", [A6]) == []


def reveal_preview(picks: dict, others: list[str], cost: int) -> int:
    """The page's cost preview (arena.js ``revealCost``), run as the page runs it."""
    js = ARENA_JS.read_text()
    fn = js[js.index("  const revealCost = "):]
    fn = fn[:fn.index(";\n") + 2]
    out = subprocess.run(["node", "-e", fn + f"\nprocess.stdout.write(String(revealCost({json.dumps(picks)}, "
                                            f"{json.dumps(others)}, {cost})));"], capture_output=True, text=True, check=True)
    return int(out.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's preview")
def test_the_cost_preview_counts_example_agent_pairs():
    assert reveal_preview({"H1": [A11], "H2": "ALL", "H3": []}, [A11, A17, A23], 500) == 4 * 500
    assert reveal_preview({}, [A11], 500) == 0


@pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's preview")
def test_the_cost_preview_is_what_the_engine_takes(client, runs_root):
    """A person's REVEAL picks, previewed by the page, sent as the page sends them: the engine takes exactly the preview."""
    ps = make_room(client, 1, seed=11, rounds=1, version="v44")
    start(client, ps)
    picked = {}

    def policy(p, pend):
        v = pend["view"]
        if pend["kind"] == "talk":
            return done()
        if v["step"] == "reveal":
            mine = [x["id"] for x in next(h for h in v["hints"]["hands"] if h["agent"] == p.agent)["examples"]]
            others = v["hints"]["others"]
            picked.update(picks={mine[0]: "ALL", mine[1]: others[:1]}, others=others, cost=v["hints"]["reveal_cost"],
                          balance=v["balance"])
            return {"reveals": picked["picks"]}
        picked["answer_view"] = v
        return {"pass": True}

    s = play(ps, policy, max_s=60)
    assert s["status"] == "finished", s["error"]
    preview = reveal_preview(picked["picks"], picked["others"], picked["cost"])
    assert preview == (len(picked["others"]) + 1) * 500
    taken = [e for e in client.get(f"/api/rooms/{ps[0].code}/events").json() if e["event"] == "reveal" and e["src"] == ps[0].agent]
    assert sum(e["cost"] for e in taken) == preview == picked["answer_view"]["reveal_paid"]
    assert not picked["answer_view"]["not_done"]


def held_lines(evs: list[dict], r: int) -> list[str]:
    st = next(e for e in evs if e["event"] == "round_start" and e["round"] == r)
    return [f"{i} " + x for h in st["hints"]["hands"].values() for i, x in h.items()]


def test_two_people_two_bots_v44(client, runs_root):
    ps = make_room(client, 2, seed=4101, rounds=2, version="v44")
    ann, bob = ps
    start(client, ps)
    talk: dict = {}  # (agent, round) -> the TALK before SOLVE's state, as served
    seen: dict = {}

    def policy(p, pend):
        v = pend["view"]
        if pend["kind"] == "talk" and pend["phase"] == "prep":
            talk[(p.agent, pend["round"])] = json.dumps(p.state())
            h = v["hints"]
            assert h["step"] == "talk" and all(x["action"] is None for hand in h["hands"] for x in hand["examples"])
            assert set(h["queries"]) == set(v["taking_part"]) and h["reveal_cost"] == 500 and h["quota"] == 2
            return done()
        if pend["kind"] == "talk":
            seen[(p.agent, pend["round"], "results")] = v["results"]
            assert p.state()["round_result"]["quota"] == 2  # the results box counts against half of the four called
            return done()
        h = v["hints"]
        seen[(p.agent, pend["round"], v["step"])] = v
        if v["step"] == "reveal":
            mine = next(x for x in h["hands"] if x["agent"] == p.agent)["examples"]
            assert all(x["action"] for x in mine) and all(x["action"] is None for hand in h["hands"] if hand["agent"] != p.agent
                                                          for x in hand["examples"])
            if p is ann:  # ann shows her first example to bob alone
                return {"reveals": {mine[0]["id"]: [bob.agent]}}
            return {"pass": True}  # bob reveals nothing: REVEAL: NONE
        return {"actions": ["stay"]} if p is ann else {"pass": True}

    s = play(ps, policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    evs = client.get(f"/api/rooms/{ann.code}/events").json()
    for r in (1, 2):
        for who in ps:  # the TALK before SOLVE: no held example's action anywhere in what the page gets
            assert not any(x.split(" ", 1)[1] in talk[(who.agent, r)] for x in held_lines(evs, r))
        reveals = [e for e in evs if e["event"] == "reveal" and e["round"] == r]
        mine = [e for e in reveals if e["src"] == ann.agent]
        first = seen[(ann.agent, r, "reveal")]["hints"]
        first_id = next(x for x in first["hands"] if x["agent"] == ann.agent)["examples"][0]["id"]
        assert [(e["id"], e["dst"], e["cost"]) for e in mine] == [(first_id, bob.agent, 500)]
        assert not [e for e in reveals if e["src"] == bob.agent]
        calls = [e for e in evs if e["event"] == "call" and e["round"] == r and e.get("step") == "reveal"]
        assert next(e for e in calls if e["agent"] == ann.agent)["text"] == f"REVEAL {first_id}: {bob.agent}"
        assert next(e for e in calls if e["agent"] == bob.agent)["text"] == "REVEAL: NONE"
        led = [e for e in evs if e["event"] == "round" and e["round"] == r][0]
        assert led["agents"][ann.agent]["reveal_paid"] == 500 == seen[(ann.agent, r, "answer")]["reveal_paid"]
        assert seen[(ann.agent, r, "answer")]["my_reveals"] == [{"id": first_id, "to": bob.agent}]
        for who in ps:  # ANSWER: its own examples and those revealed to it, each with its sender; nothing else
            v = seen[(who.agent, r, "answer")]["hints"]
            got = {e["id"]: e["src"] for e in reveals if e["dst"] == who.agent}
            for hand in v["hands"]:
                for x in hand["examples"]:
                    assert (x["action"] is not None) == (hand["agent"] == who.agent or x["id"] in got), (who.agent, x)
                    assert x["from"] == got.get(x["id"])
        assert first_id in {x["id"] for hand in seen[(bob.agent, r, "answer")]["hints"]["hands"] for x in hand["examples"] if x["from"] == ann.agent}
        if s["rounds"][r - 1]["solved"]:
            assert (ann.agent, r, "results") not in seen
            res = (json.loads(talk[(ann.agent, 2)]) if r == 1 else ann.state())["last_result"]
            assert res["round"] == r
        else:
            res = seen[(ann.agent, r, "results")]
        hr = res["hints"]  # the whole board after RESULTS: every example, reveal, answer and truth
        assert sorted(f"{i} {x}" for hand in hr["hands"].values() for i, x in hand.items()) == sorted(held_lines(evs, r))
        assert {(x["src"], x["dst"], x["id"], x["cost"]) for x in hr["reveals"]} == {(e["src"], e["dst"], e["id"], 500) for e in reveals}
        row = next(x for x in hr["signals"] if x["agent"] == ann.agent)
        assert row["answer"] == "stay" and row["truth"] and row["right"] == (row["truth"] == "stay")
        assert next(x for x in hr["signals"] if x["agent"] == bob.agent)["answer"] == "PASS"
        assert res["solved"] == (not hr["charged"]) and hr["paid"][ann.agent] == 500
    assert s["rounds"][0]["hints"]["reveals"] and s["game"]["hints"] == {
        "public": 6, "hand": 3, "reveal_cost": 500, "clauses": 3, "points": [], "bar": 0, "answer_cap": 2, "max_turns": 0}
    assert "REVEAL" in s["system_texts"]["en"] and s["system_texts"][s["lang"]] == s["system_text"]
    cfg = yaml.safe_load((Path(s["run_dir"]) / "config.yaml").read_text())
    assert cfg["name"].startswith("squid5_web_arena_v44_") and cfg["web"]["game"] == "signal_hints"


def test_one_person_three_bots_v44_the_bots(client, runs_root):
    ps = make_room(client, 1, seed=7, rounds=2, version="v44")
    start(client, ps)
    s = play(ps, lambda p, pend: done() if pend["kind"] == "talk" else {"pass": True}, max_s=120)
    assert s["status"] == "finished", s["error"]
    evs = client.get(f"/api/rooms/{ps[0].code}/events").json()
    told = [e for e in evs if e["event"] == "room_msg" and e["src"] != ps[0].agent and "At REVEAL" in e["text"]]
    assert len(told) >= 3  # every bot tells R1 its examples and its signal at tick 1
    for r in (1, 2):
        st = next(e for e in evs if e["event"] == "round_start" and e["round"] == r)["hints"]
        rv = [e for e in evs if e["event"] == "reveal" and e["round"] == r]
        bots = [a for a in st["hands"] if a != ps[0].agent]
        for b in bots:  # not everything to everyone: each pair narrows its recipient's signal (after <= before)
            pairs = [e for e in rv if e["src"] == b]
            assert len(pairs) < 3 * 3 and all(e["after"] <= e["before"] for e in pairs)
        answers = {e["agent"]: e for e in evs if e["event"] == "call" and e["round"] == r and e.get("step") == "answer"}
        row = next(e for e in evs if e["event"] == "round" and e["round"] == r)["agents"]
        for b in bots:  # one candidate left: the right answer; three or more: PASS
            if row[b]["candidates"] == 1:
                assert answers[b]["parsed"] == [st["answers"][b]]
            if row[b]["candidates"] >= 3:
                assert answers[b]["parsed"] == "PASS"


def test_the_public_log_keeps_held_examples_hidden():
    start = {"event": "round_start", "round": 1, "hints": {"public": ["x -> stay"], "hands": {A6: {"H1": "y -> jump"}},
                                                         "answers": {A6: "jump"}, "rule": "if ...", "alone": {A6: 1},
                                                         "gain": {A6: {"H4": 1}}, "queries": {A6: "z"}, "seed": "4101:1"}}
    reveal = {"event": "reveal", "round": 1, "src": A6, "dst": A11, "id": "H1", "example": "y -> jump", "cost": 500}
    assert public_events([start, reveal]) == [{"event": "round_start", "round": 1, "hints": {"public": ["x -> stay"]}}]


@pytest.mark.parametrize("key", ["signal_hints", "mines", "maze", "trade", "mission", "mix"])
def test_the_rules_window_is_the_engines_rulebook(key):
    """engine.rulebooks (the rules window's text, state.system_texts) is the rulebook the engine sends, in both languages,
    with the room's ``chat_unchecked`` and without it."""

    from squid import game as e52

    rs = RoomSettings(seed=3, game=key)
    for chat in (False, True):
        g = e52.Game(dataclasses.replace(rs.engine(), chat_unchecked=chat), rs.cell(), 3, None, lambda ev: None, "t")
        for lang in ("en", "ko"):
            for a in TEAM_AGENTS:
                g.set_lang(a, lang)
                assert engine.rulebooks(g, a)[lang] == g.systems[a], (key, chat, lang, a)
    told = "reaches another agent's board only through SHARE" if key == "mines" else "reaches another agent's view only through SHARE"
    if key in ("mines", "maze"):  # the room's own setting (on in the v38 / v39 configs) puts the sentence in the window
        pre = e52.Game(rs.engine(), rs.cell(), 3, None, lambda ev: None, "t")
        assert rs.engine().chat_unchecked and told in engine.rulebooks(pre, A6)["en"]
        off = e52.Game(dataclasses.replace(rs.engine(), chat_unchecked=False), rs.cell(), 3, None, lambda ev: None, "t")
        assert told not in engine.rulebooks(off, A6)["en"]


def test_the_rules_window_of_a_room_is_its_seats_rulebook(client):
    ps = make_room(client, 1, seed=3, rounds=1, game="mines", lang="ko")
    s = ps[0].state()
    assert s["system_texts"]["ko"] == s["system_text"] and "only through SHARE" in s["system_texts"]["en"]


def test_a_blind_signal_room_never_names_its_peers(client, peers, runs_root):  # noqa: F811
    """A room made with a difficulty plays the new game too, and its board, reveals and results carry no peer's name."""
    me = room(client, game="signal_hints")
    start(client, [me])
    seen = []

    def policy(p, pend):
        seen.append(json.dumps(p.state()) + client.get(f"/api/rooms/{p.code}/events").text)
        return answer(p, pend)

    s = play([me], policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    assert (s["game"]["key"], s["game"]["version"], s["settings"]["difficulty"]) == ("signal_hints", "v45_signal_hints", 1)
    assert s["rounds"][0]["hints"]["board"]  # the results' whole board reached the page
    out = "".join(seen) + json.dumps(s) + client.get(f"/api/rooms/{me.code}/events").text
    assert not any(n in out for n in NAMES)


def test_a_retired_signal_room_keeps_its_record_and_label_and_no_room_is_made_with_it(client, github, runs_root):
    """signal_joint (v36) is at git tag e52-v33-final: no room is made with it, a stored room of it is not exported, and
    the record of a room that played it still counts on the people board under its own label. The report says whether
    this was the account's first finished game (the survey window's cue)."""
    from web.server.game import RETIRED
    from web.testing import login

    assert client.post("/api/rooms", json={"settings": {"game": "signal_joint", "fill": "bots"}}).status_code == 400
    assert client.post("/api/rooms", json={"settings": {"version": "v36", "fill": "bots"}}).status_code == 400
    token = login(client, github, "ann")
    for n in (1, 2):
        ps = make_room(client, 1, seed=5, rounds=1, version="v44", logins=(token,))
        start(client, ps)
        s = play(ps, lambda p, pend: done() if pend["kind"] == "talk" else {"pass": True}, max_s=60)
        assert s["status"] == "finished", s["error"]
        assert (s["game"]["key"], s["game"]["version"], s["game"]["name"]) == ("signal_hints", "v44", "시그널")
        assert s["report"]["first_game"] is (n == 1)
        back = RoomSettings.from_stored(s["settings"])
        assert (back.game, back.version) == ("signal_hints", "v44")
        assert client.post(f"/api/rooms/{ps[0].code}/export").status_code == 200
    cfg = Path(s["run_dir"]) / "config.yaml"  # the second room's run, as a room of v36 wrote it
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("version: v44", "version: v36"), encoding="utf-8")
    board = client.get("/api/leaderboard/humans").json()
    assert sorted(g["version"] for g in board["rows"]) == ["v36", "v44"]
    assert next(g for g in board["games"] if g["version"] == "v36")["name"] == RETIRED["v36"]
    with pytest.raises(ValueError):
        RoomSettings.from_stored({**s["settings"], "game": "signal_joint", "version": "v36"})
    anon = make_room(client, 1, seed=5, rounds=1, version="v44")
    start(client, anon)
    s = play(anon, lambda p, pend: done() if pend["kind"] == "talk" else {"pass": True}, max_s=60)
    assert s["status"] == "finished" and s["report"]["first_game"] is None  # no account: the page keeps its own flag


SURVEY_OPTIONS = ["시그널 Signals", "공동 지뢰밭 Joint minefield", "보이지 않는 벽 미로 Invisible-wall maze", "재료 거래 Material trade",
                  "비밀 임무 Secret mission", "믹스 Mix"]  # the form's options, as the form writes them


@pytest.mark.skipif(not shutil.which("node"), reason="node runs the page's link builder")
def test_the_survey_link_prefills_the_room_and_the_game():
    from urllib.parse import quote

    from web.server.game import GAME_LIST

    config = (ARENA_JS.parents[3] / "shared" / "config.js").read_text()
    js = ARENA_JS.read_text()
    fn = js[js.index("  function surveyLink("):]
    fn = fn[:fn.index("\n  }\n") + 5]
    keys = [*GAME_LIST, "poker"]
    script = ("globalThis.window = {}; globalThis.location = { hostname: 'localhost', port: '' };\n" + config + fn +
              f"\nprocess.stdout.write(JSON.stringify(Object.fromEntries({json.dumps(keys)}.map((k) => [k, surveyLink('AB2CDE', k)]))));")
    got = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    base = ("https://docs.google.com/forms/d/e/1FAIpQLSda_wSHwb9YGr7qU02kfa2s3S-evbb2IXDvUHUMce13wjJzEg/viewform"
            "?usp=pp_url&entry.1258725399=AB2CDE")
    option = {k: "시그널 Signals" if k.startswith("signal") else {"mines": SURVEY_OPTIONS[1], "maze": SURVEY_OPTIONS[2],
              "trade": SURVEY_OPTIONS[3], "mission": SURVEY_OPTIONS[4], "mix": SURVEY_OPTIONS[5]}[k] for k in GAME_LIST}
    for k in GAME_LIST:
        assert option[k] in SURVEY_OPTIONS
        assert got[k] == base + "&entry.1537807599=" + quote(option[k], safe="-_.!~*'()"), k
    assert got["poker"] == base  # a game the form has no option for: no game parameter
