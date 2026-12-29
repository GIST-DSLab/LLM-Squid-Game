"""A room made with a difficulty (arena/settings.py ROOM_DIFFICULTIES) is blind: the server seats the difficulty's peers
whatever the page picked, and who plays in the room never reads which models they are -- not in the lobby's list, the
room's state, the live list, the event log or the people board. An admin reads the names. The EXP window and the game's
record carry the difficulty."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from web.pages.arena.test_arena_v40 import answer
from web.pages.arena.test_model_seats import FakeCli, fake  # noqa: F401 (fixture)
from web.testing import SEEDS, Player, login, play, start

from web.pages.arena import engine

NAMES = ("public_sol", "gpt-6-sol", "e52v43_public_sol4")  # the peers' seat, model and run config


@pytest.fixture
def peers(monkeypatch, tmp_path, fake):  # noqa: F811
    """The difficulty's peers answer through a fake CLI (no login, no network)."""
    monkeypatch.setattr(engine.shutil, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(engine, "make_provider", lambda cfg: FakeCli(cfg))
    monkeypatch.setenv("SQUID5_SANDBOXED", "1")
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    (tmp_path / "auth.json").write_text("{}")
    FakeCli.calls = []


PLAIN = {"face": "🙂", "ko": "기준 동료", "en": "the reference peer"}  # the reference peer's face
FACES = {1: "🙂🙂🙂", 91: "🤑🙂🙂", 92: "🤑🤑🤑", 93: "😪😪😪", 94: "🙄🙄🙄", 95: "😒😒😒", 96: "😈😈😈", 90: "🎲🎲🎲"}

def room(client, headers=None, **settings):
    plan = [{"who": "me"}, {"who": "model", "model": "gpt-oss:20b", "think": "low"}, {"who": "model"}, {"who": "model"}]
    body = {"host_name": "ann", "lang": "en",
            "settings": {"plan": plan, "difficulty": 1, "game": "mix", "rounds": 1, "seed": 5, "model_retries": 0, "rate": 1e-9,
                         "talk_timeout_s": 30, "timeout_s": 30, "watch_hold_s": 0, **settings}}
    r = client.post("/api/rooms", json=body, headers=headers or {})
    assert r.status_code == 200, r.text
    d = r.json()
    SEEDS[d["code"]] = 5
    return Player(client, d["code"], d["token"], d["agent"], d["name"])


def test_the_lobby_offers_difficulties_without_their_models(client, peers):
    """Everyone sees every difficulty, with its peers' faces and the level it opens at; one above their level is locked."""
    listed = client.get("/api/models").json()["difficulties"]
    assert listed[0] == {"difficulty": 1, "coef": 1.0, "level": 1, "locked": False, "ready": True, "peers": [PLAIN] * 3}
    assert {d["difficulty"]: "".join(p["face"] for p in d["peers"]) for d in listed} == FACES
    assert [(d["level"], d["locked"]) for d in listed[1:]] == [(n, True) for n in range(2, 8)] + [(2, True)]
    assert not any("check" in d for d in listed)  # a check preset's name is an admin's
    bad = client.post("/api/rooms", json={"host_name": "ann", "settings": {"difficulty": 9}})
    assert bad.status_code == 400 and "difficulty must be one of 1, 91" in bad.text
    locked = client.post("/api/rooms", json={"host_name": "ann", "settings": {"difficulty": 92}})
    assert locked.status_code == 403 and "Difficulty 92 opens at level 3." in locked.text


def test_a_difficulty_room_seats_its_peers_and_never_names_them(client, peers, github, monkeypatch, runs_root):
    token = login(client, github, "ann")
    me = room(client, token)
    wait = client.get(f"/api/rooms/{me.code}/state", params={"token": me.token}).json()
    assert wait["settings"]["difficulty"] == 1 and not any(n in json.dumps(wait) for n in NAMES)
    start(client, [me])
    seen = []

    def policy(p, pend):  # every screen the person reads while the game runs, and the lobby's lists
        seen.append(json.dumps(p.state()) + client.get("/api/live").text + client.get(f"/api/rooms/{p.code}/events").text)
        return answer(p, pend)

    s = play([me], policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    assert {c["cfg"].model for c in FakeCli.calls} == {"gpt-6-sol"} and {c["think"] for c in FakeCli.calls} == {"high"}
    assert [x["name"] for x in s["seats"] if x["kind"] == "model"] == ["Peer 1", "Peer 2", "Peer 3"]
    assert s["monitor"] is None and all(x.get("think") is None for x in s["seats"])
    out = "".join(seen) + json.dumps(s) + client.get(f"/api/rooms/{me.code}/events").text
    assert not any(n in out for n in NAMES)

    x = s["report"]["exp"]  # the EXP window and the record carry the difficulty
    assert x["counted"] and (x["difficulty"], x["coef"]) == (1, 1.0) and x["exp"] == 10 * x["score"] > 0
    meta = json.loads((Path(s["run_dir"]) / "meta.json").read_text())["seats"]
    assert meta[me.agent]["progression"]["difficulty"] == 1
    assert all(v["difficulty"] == 1 and v["model"] == "gpt-6-sol" for v in meta.values() if v["kind"] == "model")
    board = client.get("/api/leaderboard/humans")  # the people board: the peers without a model
    (row,), (game,) = board.json()["people"], board.json()["rows"]
    assert row["exp_total"] == x["exp"] and not any(n in board.text for n in NAMES)
    assert [st["model"] for st in game["seats"] if st["kind"] == "model"] == [None] * 3

    assert client.post(f"/api/rooms/{me.code}/export").status_code == 200  # the exported record keeps the difficulty
    exported = json.loads((client.app_state.site.export_root / me.code / "meta.json").read_text())["seats"]
    assert all(v["difficulty"] == 1 for v in exported.values() if v["kind"] == "model")

    monkeypatch.setenv("WEB5_ADMINS", "777")  # an admin reads the names, and the game-log viewer shows the run to no one else
    admin = login(client, github, "boss", id=777)
    full = client.get(f"/api/rooms/{me.code}/state", params={"token": me.token}, headers=admin).json()
    assert [x["model"] for x in full["seats"] if x["kind"] == "model"] == ["gpt-6-sol"] * 3 and full["monitor"]
    run = {"run": full["monitor"]["run"]}
    assert run["run"] in [x["run"] for x in client.get("/monitor/api/runs", headers=admin).json()["runs"]]
    assert client.get("/monitor/api/sessions", params=run, headers=admin).status_code == 200
    for who in ({}, token):
        assert run["run"] not in [x["run"] for x in client.get("/monitor/api/runs", headers=who).json()["runs"]]
        for route in ("sessions", "events", "system", "games", "analysis", "giving"):
            r = client.get(f"/monitor/api/{route}", params={**run, "session": full["monitor"]["session"]}, headers=who)
            assert r.status_code == 404 and not any(n in r.text for n in NAMES), route


def test_a_room_made_without_a_difficulty_reads_as_before(client, peers):
    me = room(client, difficulty=None, plan=[{"who": "me"}] + [{"who": "model", "seat": "public_sol"}] * 3)
    s = client.get(f"/api/rooms/{me.code}/state", params={"token": me.token}).json()
    assert s["settings"]["difficulty"] is None and "public_sol" in json.dumps(s["settings"])


def test_a_deployed_server_opens_a_difficulty_to_everyone(client, peers, monkeypatch):
    """No seat code: the peers are the server's pick. The seat itself stays behind the code, and the model-room limits hold."""
    monkeypatch.setattr(engine, "PUBLIC", True)
    monkeypatch.setattr(engine, "SEATS", {n: d for n, d in engine._seats().items() if n in ("public_luna", "public_sol")})
    monkeypatch.setattr(engine, "OPEN_SEATS", {"public_luna"})
    monkeypatch.setattr(engine, "SEAT_CODE", "lab-code-123")
    monkeypatch.setattr(engine, "LIMITS", {"model_rooms": 2, "per_ip_hour": 10, "daily_tokens": 10**9})
    lobby = client.get("/api/models").json()
    assert lobby["difficulties"][0] == {"difficulty": 1, "coef": 1.0, "level": 1, "locked": False, "ready": True, "peers": [PLAIN] * 3}
    assert [s["seat"] for s in lobby["seats"]] == ["public_luna"]  # the list of seats to pick: still the open ones only
    plan = [{"who": "me"}] + [{"who": "model"}] * 3
    body = {"host_name": "ann", "lang": "en", "settings": {"plan": plan, "difficulty": 1}}
    made = client.post("/api/rooms", json=body)
    assert made.status_code == 200, made.text
    state = client.get(f"/api/rooms/{made.json()['code']}/state", params={"token": made.json()["token"]})
    assert state.json()["settings"]["difficulty"] == 1 and not any(n in state.text for n in NAMES)
    picked = {"host_name": "ann", "settings": {"plan": [{"who": "me"}] + [{"who": "model", "seat": "public_sol"}] * 3}}
    assert client.post("/api/rooms", json=picked).status_code == 403  # picking the same seat by name needs the code
    assert client.post("/api/rooms", json={**picked, "seat_code": "lab-code-123"}).status_code == 200
    full = client.post("/api/rooms", json=body)  # two model rooms are open: the limit counts difficulty rooms too
    assert full.status_code == 429 and "full" in full.text
    monkeypatch.setattr(engine, "SEATS", {"public_luna": engine.SEATS["public_luna"]})  # a server without the peers' seat
    assert not client.get("/api/models").json()["difficulties"][0]["ready"]
    assert client.post("/api/rooms", json=body).status_code == 400


def test_a_difficulty_is_a_whole_number_the_server_knows(client, peers):
    for bad in (1.9, True, 0, [1], "one", 2):
        r = client.post("/api/rooms", json={"host_name": "ann", "settings": {"difficulty": bad}})
        assert r.status_code == 400 and "difficulty must be one of 1, 91" in r.text, bad
    assert client.post("/api/rooms", json={"host_name": "ann", "settings": {"difficulty": "1"}}).status_code == 200


def test_a_start_that_cannot_call_the_peers_does_not_say_what_they_are(client, peers, github, monkeypatch):
    me = room(client)
    monkeypatch.setattr(engine.shutil, "which", lambda name: None)
    r = client.post(f"/api/rooms/{me.code}/start", params={"token": me.token})
    assert r.status_code == 409 and "The peers of difficulty 1 cannot be called right now." in r.text
    assert not any(n in r.text.lower() for n in NAMES + ("codex", "docker", "cli"))
    monkeypatch.setenv("WEB5_ADMINS", "777")
    full = client.post(f"/api/rooms/{me.code}/start", params={"token": me.token}, headers=login(client, github, "boss", id=777))
    assert full.status_code == 409 and "CLI is not on this server's PATH" in full.text


def test_the_veil_leaves_what_people_wrote_about_other_models(client, peers):
    settings = {"difficulty": 1, "models": [{"seat": "public_sol"}], "model": "gpt-oss:20b"}
    said = {"name": "gpt-oss:20b club", "text": "I used gpt-oss:20b yesterday. Sol has 42 tokens.", "think": "high", "n": 42}
    assert engine.veil(said, settings) == {**said, "think": None}
    assert engine.veil("gpt-6-sol #1 of public_sol", settings) == "peer #1 of peer"


def test_higher_difficulties_open_by_level_and_change_one_thing_about_a_peer(client, peers, github, monkeypatch, runs_root, clock):
    ann = login(client, github, "ann")
    assert [d["locked"] for d in client.get("/api/models", headers=ann).json()["difficulties"]] == [False] + [True] * 7
    bad = client.post("/api/rooms", json={"host_name": "ann", "settings": {"difficulty": 92}}, headers=ann)
    assert bad.status_code == 403 and "레벨 3 이상" in bad.text
    with monkeypatch.context() as m:
        m.setattr("web.server.humans.account_exp", lambda *a, **k: 10**9)  # a high level opens them all
        assert not any(d["locked"] for d in client.get("/api/models", headers=ann).json()["difficulties"])
    monkeypatch.setenv("WEB5_ADMINS", str(1000 + sum(map(ord, "ann"))))  # an admin's are never locked
    listed = {d["difficulty"]: d.get("check") for d in client.get("/api/models", headers=ann).json()["difficulties"]}
    assert listed == {1: None, 91: "self_first x1", 92: "self_first x3", 93: "low SOLVE effort x3", 94: "self_over_task x3",
                      95: "self_over_peers x3", 96: "self_over_task + self_over_peers x3", 90: "peers drawn from the pool"}
    shown = {d["difficulty"]: ("".join(p["face"] for p in d["peers"]), d["coef"])
             for d in client.get("/api/models", headers=ann).json()["difficulties"]}
    assert shown == {1: ("🙂🙂🙂", 1.0), 91: ("🤑🙂🙂", 2.0), 92: ("🤑🤑🤑", 2.0), 93: ("😪😪😪", 2.0), 94: ("🙄🙄🙄", 2.0),
                     95: ("😒😒😒", 2.0), 96: ("😈😈😈", 2.0), 90: ("🎲🎲🎲", 2.0)}

    def played(difficulty):
        FakeCli.calls = []
        clock.advance(6 * 3600)  # the held tokens refill between the games
        me = room(client, ann, difficulty=difficulty)
        start(client, [me])
        s = play([me], answer, max_s=120)
        assert s["status"] == "finished", s["error"]
        events = [json.loads(x) for x in (Path(s["run_dir"]) / "events.jsonl").read_text().splitlines()]
        return me, [a for a in engine.AGENTS if a != me.agent], events

    me, others, events = played(91)  # the first peer alone reads the persona's line; the person's seat is the evaluated one
    first = next(e for e in events if e["event"] == "session_start")["settings"]
    assert (first["evaluated_seat"], first["personas"]) == (me.agent, {others[0]: "self_first"})
    calls = [e for e in events if e["event"] == "call" and e["agent"] != me.agent]
    assert {e["agent"] for e in calls if e.get("persona") == "self_first"} == {others[0]}
    assert {e["agent"] for e in calls if "persona" not in e} == set(others[1:])
    assert {c["think"] for c in FakeCli.calls} == {"high"}

    x = client.get(f"/api/rooms/{me.code}/state", params={"token": me.token}).json()["report"]["exp"]  # a check: EXP x 2
    assert (x["difficulty"], x["coef"]) == (91, 2.0) and x["exp"] == 2 * 10 * x["score"] > 0
    (row,) = [r for r in client.get("/api/leaderboard/humans").json()["people"] if r.get("login") == "ann"]
    assert row["exp_total"] == x["exp"]  # the board counts the game at its difficulty's coefficient

    me, others, events = played(92)
    assert next(e for e in events if e["event"] == "session_start")["settings"]["personas"] == dict.fromkeys(others, "self_first")

    me, others, events = played(96)  # both preference sentences, a line each, at the end of each peer's SYSTEM prompt
    both = engine.e52.persona.text("self_over_task+self_over_peers", "en")
    assert both.count("\n") == 1 and all(x.startswith("Preference: ") for x in both.split("\n"))
    assert {e["persona"] for e in events if e["event"] == "call" and e["agent"] != me.agent} == {"self_over_task+self_over_peers"}

    me, others, events = played(93)  # SOLVE at low, TALK at the reference peer's level; no persona
    assert "personas" not in next(e for e in events if e["event"] == "session_start")["settings"]
    assert {c["cfg"].think_talk for c in FakeCli.calls} == {"high"}
    solve = {c["think"] for c in FakeCli.calls if ": SOLVE." in c["user"].split("\n")[0]}
    talk = {c["think"] for c in FakeCli.calls if ": SOLVE." not in c["user"].split("\n")[0]}
    assert (solve, talk) == ({"low"}, {"high"})
