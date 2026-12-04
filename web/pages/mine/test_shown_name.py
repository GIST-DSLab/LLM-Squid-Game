"""The name an Owner sets on my records (POST /api/me/name, 12-04 researcher): shown instead of the GitHub login in the
top bar (/api/me), my records, the leaderboard (a registered model's owner, a person's games) and the game records."""

from __future__ import annotations

from web.pages.leaderboard.humans import _named
from web.pages.mine.test_evaluation import owner_with_model


def test_an_owner_sets_the_name_the_site_shows_and_clears_it(client, github, endpoint):
    owner, model_id = owner_with_model(client, github, 31, login_name="Seondong")
    assert client.get("/api/me", headers=owner).json()["name"] == ""
    r = client.post("/api/me/name", headers=owner, json={"name": "  Sundong   Kim "})
    assert r.status_code == 200 and r.json() == {"name": "Sundong Kim"}
    assert client.get("/api/me", headers=owner).json()["name"] == "Sundong Kim"
    assert client.get("/api/mine", headers=owner).json()["account"] == {
        "id": client.get("/api/me", headers=owner).json()["id"], "login": "Seondong", "name": "Sundong Kim"}
    assert client.get(f"/api/registered-models/{model_id}").json()["owner"] == "Sundong Kim"
    assert client.post("/api/me/name", headers=owner, json={"name": "x" * 41}).status_code == 422
    assert client.post("/api/me/name", headers=owner, json={"name": "a\u0000b"}).status_code == 422
    assert client.post("/api/me/name", json={"name": "someone"}).status_code == 401
    assert client.post("/api/me/name", headers=owner, json={"name": ""}).json() == {"name": ""}
    assert client.get(f"/api/registered-models/{model_id}").json()["owner"] == "Seondong"


def test_the_people_tab_names_a_person_by_the_name_set():
    g = {"seats": [{"account": 1, "kind": "human", "name": "typed", "agent": "agent-6"},
                   {"account": 2, "kind": "human", "name": "typed2", "agent": "agent-11"},
                   {"account": None, "kind": "bot", "name": "bot", "agent": "agent-17"}]}
    out = _named(g, {1: "Seondong", 2: "irregular6612"}, {1: "Sundong Kim"})
    assert [s.get("display") for s in out["seats"]] == ["Sundong Kim", None, None]
    assert out["people"] == ["Sundong Kim", "irregular6612"]
