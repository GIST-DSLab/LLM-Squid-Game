"""Leagues (arena/leagues.py, web/pages/leagues): an admin makes one, a logged-in person joins it once, a room made for
it takes the league's game, difficulty and the member's agent, and its standings count the members' league games."""

from __future__ import annotations

import pytest
from web.pages.arena.test_arena_v40 import answer
from web.pages.arena.test_human_ai import craft, crafting, peers  # noqa: F401 (fixtures)
from web.testing import SEEDS, Player, login, needs_arena, play, start


@pytest.fixture
def admin(client, github, monkeypatch) -> dict:
    monkeypatch.setenv("WEB5_ADMINS", "777")
    return login(client, github, "boss", id=777)


def league(client, admin, clock, **over) -> dict:
    body = {"name": "Winter Cup", "mode": "human", "game": "mix", "difficulty": 1, "starts_at": clock() - 60,
            "ends_at": clock() + 3600, **over}
    r = client.post("/api/leagues", json=body, headers=admin)
    assert r.status_code == 200, r.text
    return r.json()


def test_only_an_admin_makes_a_league_and_a_bad_one_is_refused(client, github, admin, clock):
    ann = login(client, github, "ann", id=11)
    body = {"name": "x", "mode": "human", "game": "mix", "difficulty": 1, "starts_at": clock(), "ends_at": clock() + 1}
    assert client.post("/api/leagues", json=body, headers=ann).status_code == 403
    for bad in [{"mode": "solo"}, {"game": "chess"}, {"difficulty": 9}, {"ends_at": clock() - 1}, {"name": ""},
                {"mode": "ai", "lineup": "huge"}]:
        assert client.post("/api/leagues", json={**body, **bad}, headers=admin).status_code == 422, bad
    made = league(client, admin, clock)
    assert (made["state"], made["members"], made["lineup"]) == ("open", 0, None)
    listed = client.get("/api/leagues", headers=admin).json()
    assert listed["admin"] and [x["id"] for x in listed["leagues"]] == [made["id"]]
    assert client.delete(f"/api/leagues/{made['id']}", headers=ann).status_code == 403
    assert client.delete(f"/api/leagues/{made['id']}", headers=admin).status_code == 200
    assert client.get("/api/leagues").json() == {"leagues": [], "admin": False}


def test_a_person_joins_once_before_it_ends_and_an_agent_league_takes_their_own_agent(client, github, admin, clock,
                                                                                     endpoint, crafting):
    ann, bob = login(client, github, "ann", id=11), login(client, github, "bob", id=12)
    people = league(client, admin, clock)
    assert client.post(f"/api/leagues/{people['id']}/join", headers={}).status_code == 401
    r = client.post(f"/api/leagues/{people['id']}/join", headers=ann)
    assert r.status_code == 200 and r.json()["member"]["model_id"] is None, r.text
    assert client.post(f"/api/leagues/{people['id']}/join", headers=ann).status_code == 409
    (seen,) = client.get("/api/leagues", headers=ann).json()["leagues"]
    assert seen["members"] == 1 and seen["joined"]["model_id"] is None
    pairs = league(client, admin, clock, mode="human_ai")
    mine = craft(client, ann).json()["id"]
    assert client.post(f"/api/leagues/{pairs['id']}/join", json={}, headers=ann).status_code == 403
    assert client.post(f"/api/leagues/{pairs['id']}/join", json={"model_id": mine}, headers=bob).status_code == 403
    assert client.post(f"/api/leagues/{pairs['id']}/join", json={"model_id": mine}, headers=ann).status_code == 200
    clock.advance(7200)
    assert client.post(f"/api/leagues/{people['id']}/join", headers=bob).status_code == 409  # ended


def test_joining_an_ai_league_asks_for_the_evaluation_of_that_lineup(client, github, admin, clock, endpoint, crafting):
    ann = login(client, github, "ann", id=11)
    cup = league(client, admin, clock, mode="ai", lineup="self", difficulty=None)
    mid = craft(client, ann).json()["id"]
    r = client.post(f"/api/leagues/{cup['id']}/join", json={"model_id": mid, "settings": {"rounds": 1}}, headers=ann)
    assert r.status_code == 200, r.text
    ev = r.json()["evaluation"]
    assert ev["model_id"] == mid and ev["lineup"] == "self" and r.json()["why"] is None
    assert client.get(f"/api/leagues/{cup['id']}/standings").json()["rows"] == []  # no game has ended yet
    # an ai league plays no room
    room = client.post("/api/rooms", json={"settings": {"league": cup["id"]}}, headers=ann)
    assert room.status_code == 409


@needs_arena
def test_a_league_room_takes_the_league_s_game_and_agent_and_its_standings_count_members_only(
        client, github, admin, clock, endpoint, crafting, peers):
    ann, bob = login(client, github, "ann", id=11), login(client, github, "bob", id=12)
    cup = league(client, admin, clock, mode="human_ai", game="mix", difficulty=1)
    mid = craft(client, ann).json()["id"]
    assert client.post("/api/rooms", json={"settings": {"league": cup["id"]}}, headers=bob).status_code == 403
    client.post(f"/api/leagues/{cup['id']}/join", json={"model_id": mid}, headers=ann)
    settings = {"league": cup["id"], "game": "minefield", "difficulty": None, "rounds": 1, "seed": 5, "model_retries": 0,
                "rate": 1e-9, "talk_timeout_s": 30, "timeout_s": 30, "watch_hold_s": 0}
    r = client.post("/api/rooms", json={"host_name": "ann", "lang": "en", "settings": settings}, headers=ann)
    assert r.status_code == 200, r.text
    d = r.json()
    SEEDS[d["code"]] = 5
    me = Player(client, d["code"], d["token"], d["agent"], d["name"])
    s0 = me.state()
    assert (s0["settings"]["game"], s0["settings"]["difficulty"], s0["settings"]["league"]) == ("mix", 1, cup["id"])
    assert [x for x in s0["settings"]["plan"] if x["who"] == "agent"] == [{"who": "agent", "agent": mid}]
    assert client.app_state.rooms[me.code].settings.peers() == [{"seat": "public_sol"}] * 3  # difficulty 1, not step 1 (arena/steps.py)
    start(client, [me])
    s = play([me], answer, max_s=120)
    assert s["status"] == "finished", s.get("error")
    st = client.get(f"/api/leagues/{cup['id']}/standings", headers=ann).json()
    (row,) = st["rows"]
    assert row["login"] == "ann" and row["games"] == 1 and row["rank"] == 1 and row["me"] and row["agent"]["name"] == "Terse"
    (pair,) = client.get("/api/leaderboard/pairs").json()["rows"]
    assert row["score"] == pytest.approx(100 * pair["mean"])


def test_an_ai_league_ranks_its_members_models_by_their_evaluation_games_in_the_league_s_time(
        client, github, admin, clock, endpoint, crafting):
    from web.pages.mine.test_evaluation import wait

    ann = login(client, github, "ann", id=11)
    cup = league(client, admin, clock, mode="ai", lineup="self", difficulty=None)
    mid = craft(client, ann).json()["id"]
    ev = client.post(f"/api/leagues/{cup['id']}/join", json={"model_id": mid, "settings": {"rounds": 1}},
                     headers=ann).json()["evaluation"]
    assert wait(client, ann, ev["id"])["state"] == "done"
    (row,) = client.get(f"/api/leagues/{cup['id']}/standings").json()["rows"]
    assert row["login"] == "ann" and row["games"] == 10 and row["agent"] == {"name": "Terse", "crafted": True}
    assert 0 <= row["score"] <= 100
