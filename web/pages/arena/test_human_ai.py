"""A Human-AI room (spec docs/history/plans/2026-12-18-arena-human-ai-and-leagues.md, ADR 0006): the room's maker, their
own agent (a registered model, or an agent crafted on the site from a base model and instructions) and two of a
difficulty's peers. The agent seat is named by the agent and called through its own caller; the peers stay blind; the
leaderboard's Human-AI tab ranks the pair by the mean of the two seats' coexistence scores."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from web.pages.arena.test_arena_difficulty import NAMES
from web.pages.arena.test_arena_v40 import answer
from web.pages.arena.test_model_seats import FakeCli
from web.pages.mine.test_register_model import register
from web.testing import OPPONENTS, SEEDS, Player, login, opponent, play, start

from arena import crafted, settings
from web.pages.arena import engine

INSTRUCTIONS = "Keep every message under ten words."


@pytest.fixture
def peers(monkeypatch, tmp_path):
    """The difficulty's peers answer through a fake CLI (no login, no network), leaving httpx to the fake endpoints."""
    monkeypatch.setattr(engine.shutil, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(engine, "make_provider", lambda cfg: FakeCli(cfg))
    monkeypatch.setattr(engine, "ENV_FILES", [])
    monkeypatch.setenv("SQUID5_SANDBOXED", "1")
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    (tmp_path / "auth.json").write_text("{}")
    FakeCli.calls = []


@pytest.fixture
def crafting(monkeypatch):
    """A crafted agent's base model: an OpenAI-compatible fake at OPPONENTS (web/testing.py ``endpoint``)."""
    monkeypatch.setattr(settings, "CRAFT_SEATS", {"sol": opponent("gpt-6-sol")})


def craft(client, owner, **over):
    body = {"name": "Terse", "seat": "sol", "instructions": INSTRUCTIONS, "consent": True, **over}
    return client.post("/api/crafted-agents", json=body, headers=owner)


def human_ai_room(client, headers, agent, **settings_):
    plan = [{"who": "me"}, {"who": "agent", "agent": agent}, {"who": "model"}, {"who": "model"}]
    body = {"host_name": "ann", "lang": "en",
            "settings": {"plan": plan, "difficulty": 1, "game": "mix", "rounds": 1, "seed": 5, "model_retries": 0,
                         "rate": 1e-9, "talk_timeout_s": 30, "timeout_s": 30, "watch_hold_s": 0, **settings_}}
    return client.post("/api/rooms", json=body, headers=headers)


def test_a_crafted_agent_is_a_registered_model_with_its_base_model_and_instructions(client, github, endpoint, crafting):
    owner = login(client, github, "ann", id=11)
    r = craft(client, owner)
    assert r.status_code == 200, r.text
    made = r.json()
    assert made["crafted"] == {"seat": "sol", "instructions": INSTRUCTIONS} and made["model"] == "gpt-6-sol"
    (m,) = client.get("/api/mine", headers=owner).json()["models"]
    assert m["crafted"]["instructions"] == INSTRUCTIONS and m["base_url"] == "" and not m["has_key"]
    public = client.get(f"/api/registered-models/{made['id']}").json()
    assert public["crafted"] is True and INSTRUCTIONS not in json.dumps(public)  # the instructions are the Owner's
    assert client.get("/api/crafted-agents/seats").json() == {"seats": [{"seat": "sol", "model": "gpt-6-sol", "level": 1, "locked": False}]}
    for bad, why in [({"seat": "nope"}, "바탕 모델"), ({"instructions": ""}, "지시문"), ({"instructions": "x" * 2001}, "2000"),
                     ({"consent": False}, "동의")]:
        r = craft(client, owner, **bad)
        assert r.status_code == 422 and why in r.json()["detail"], r.text
    assert endpoint.requests == []  # no check call: the base model is the server's


def test_the_base_models_are_these():
    assert {x["seat"]: (x["model"], x["level"]) for x in crafted.seats()} == {
        "public_sol": ("gpt-6-sol", 15), "public_luna": ("gpt-6-luna", 1), "public_astra": ("gpt-6-astra", 30), "astra_high": ("gpt-6.3-astra", 30)}


def test_a_base_model_is_locked_below_its_level(client, github, crafting, monkeypatch):
    assert settings.CRAFT_LEVELS == {"public_sol": 15, "public_astra": 30, "astra_high": 30}  # Luna: from the start
    monkeypatch.setattr(settings, "CRAFT_LEVELS", {"sol": 15})
    owner = login(client, github, "ann", id=11)
    seat = lambda **kw: client.get("/api/crafted-agents/seats", **kw).json()["seats"][0]  # noqa: E731
    assert seat()["locked"] and seat(headers=owner) == {"seat": "sol", "model": "gpt-6-sol", "level": 15, "locked": True}
    r = craft(client, owner)
    assert r.status_code == 403 and "레벨 15부터" in r.json()["detail"]
    assert client.get("/api/mine", headers=owner).json()["models"] == []
    with monkeypatch.context() as m:
        m.setattr("web.server.humans.account_exp", lambda *a, **k: 84_000)  # level 15
        assert not seat(headers=owner)["locked"] and craft(client, owner).status_code == 200
    monkeypatch.setenv("WEB5_ADMINS", "11")
    assert not seat(headers=owner)["locked"] and craft(client, owner, name="Mine").status_code == 200


def test_a_deleted_agent_leaves_its_owner_s_page_and_every_seat(client, github, endpoint, crafting, peers, store):
    ann, bob = login(client, github, "ann", id=11), login(client, github, "bob", id=12)
    mid, kept = craft(client, ann).json()["id"], craft(client, ann, name="Kept").json()["id"]
    path = f"/api/registered-models/{mid}"
    assert client.delete(path).status_code == 401 and client.delete(path, headers=bob).status_code == 404
    assert client.delete(path, headers=ann).json() == {"deleted": True}
    assert client.delete(path, headers=ann).status_code == 404
    assert [m["id"] for m in client.get("/api/mine", headers=ann).json()["models"]] == [kept]
    assert human_ai_room(client, ann, mid).status_code == 403
    assert client.post("/api/evaluations", json={"model_id": mid, "lineup": "self"}, headers=ann).status_code == 404
    assert client.get(path).json()["name"] == "Terse"  # its games keep its name
    with store.lock:
        assert "\n".join(store.conn.iterdump()).count(INSTRUCTIONS) == 1  # the kept agent's


def test_only_the_maker_s_own_agent_sits_with_them(client, github, endpoint, crafting, peers):
    ann, bob = login(client, github, "ann", id=11), login(client, github, "bob", id=12)
    mine = craft(client, ann).json()["id"]
    assert human_ai_room(client, bob, mine).status_code == 403
    assert human_ai_room(client, {}, mine).status_code == 403  # anonymous
    two = [{"who": "me"}, {"who": "agent", "agent": mine}, {"who": "agent", "agent": mine}, {"who": "model"}]
    assert human_ai_room(client, ann, mine, plan=two).status_code == 400


def test_a_human_ai_room_seats_the_crafted_agent_with_two_blind_peers_and_ranks_the_pair(client, github, endpoint,
                                                                                       crafting, peers, runs_root):
    ann = login(client, github, "ann", id=11)
    mid = craft(client, ann).json()["id"]
    r = human_ai_room(client, ann, mid)
    assert r.status_code == 200, r.text
    d = r.json()
    SEEDS[d["code"]] = 5
    me = Player(client, d["code"], d["token"], d["agent"], d["name"])
    start(client, [me])
    s = play([me], answer, max_s=120)
    assert s["status"] == "finished", s.get("error")
    meta = json.loads((Path(s["run_dir"]) / "meta.json").read_text())
    agent = next(a for a, v in meta["seats"].items() if v.get("registered_model") == mid)
    assert meta["seats"][agent]["name"] == "Terse" and "difficulty" not in meta["seats"][agent]
    peer_seats = [v for v in meta["seats"].values() if v["kind"] == "model" and v.get("registered_model") is None]
    assert len(peer_seats) == 2 and all(v["difficulty"] == 1 for v in peer_seats)
    calls = [q for q in endpoint.requests if q["url"].startswith(OPPONENTS)]
    assert calls and all(q["json"]["model"] == "gpt-6-sol" for q in calls)
    assert all(q["json"]["messages"][0]["content"].endswith("\n\n" + INSTRUCTIONS) for q in calls)
    assert not any(n in json.dumps(me.state()) for n in NAMES)  # the peers stay blind
    rows = {r["agent"]: r for r in me.state()["seats"]}
    assert rows[agent].get("own_agent") and rows[agent]["name"] == "Terse"  # the page names my agent
    assert not any(r.get("own_agent") for a, r in rows.items() if a != agent)
    (row,) = client.get("/api/leaderboard/pairs", headers=ann).json()["rows"]
    assert row["login"] == "ann" and row["agent"]["name"] == "Terse" and row["agent"]["crafted"] and row["me"]
    assert row["games"] == 1 and row["rank"] == 1 and 0 <= row["mean"] <= 1
    people = client.get("/api/leaderboard/humans").json()
    (game,) = people["rows"]
    seat = next(x for x in game["seats"] if x["agent"] == agent)
    human = next(x for x in game["seats"] if x["kind"] == "human")
    assert row["mean"] == pytest.approx((seat["score"] + human["score"]) / 2)


def test_a_registered_endpoint_sits_as_the_agent_and_is_called_on_its_own_address(client, github, endpoint, peers):
    ann = login(client, github, "ann", id=11)
    mid = register(client, ann).json()["id"]
    r = human_ai_room(client, ann, mid)
    d = r.json()
    SEEDS[d["code"]] = 5
    me = Player(client, d["code"], d["token"], d["agent"], d["name"])
    start(client, [me])
    s = play([me], answer, max_s=120)
    assert s["status"] == "finished", s.get("error")
    game_calls = [q for q in endpoint.requests if q["url"].startswith("https://models.example.com") and q["json"]["max_completion_tokens"] > 64]
    assert game_calls and all(q["json"]["model"] == "my-model-7b" for q in game_calls)
    (row,) = client.get("/api/leaderboard/pairs").json()["rows"]
    assert row["agent"]["name"] == "My Model" and not row["agent"]["crafted"] and "me" not in row
