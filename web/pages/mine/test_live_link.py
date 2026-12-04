"""Watching a registered model's games from my records: a request's view links each of its games in play, and each
finished one, to the game-log viewer (``monitor/?run=<run>``), which follows a game in play live, on the deployed
server too (registered games have no person in a seat, and their records are public by the Owner's consent)."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from arena.settings import CONCURRENT_GAMES
from web.pages.mine.test_evaluation import ask, owner_with_model, status, wait
from web.server.app import make_app
from web.testing import KEY


def games_in_play(client, owner, request_id, max_s=30) -> list[dict]:
    end = time.time() + max_s
    while time.time() < end:
        playing = [g for g in status(client, owner, request_id)["runs"] if g["state"] == "running"]
        if len(playing) == CONCURRENT_GAMES:  # every slot taken: no game starts later and changes the list
            return playing
        time.sleep(0.05)
    raise AssertionError("no game in play")


def test_a_running_request_links_its_game_in_play_and_then_its_finished_games(client, github, endpoint):
    owner, model_id = owner_with_model(client, github, 21)
    endpoint.gate.clear()  # the games stay in play
    a = ask(client, owner, model_id).json()
    playing = games_in_play(client, owner, a["id"])
    for g in playing:
        assert g["link"].startswith("monitor/?run=")
        rel = g["link"][len("monitor/?run="):]
        (sess,) = client.get("/monitor/api/sessions", params={"run": rel}).json()["sessions"]
        assert not sess["finished"]
    (mine,) = client.get("/api/mine", headers=owner).json()["evaluations"]
    assert [g for g in mine["runs"] if g["state"] == "running"] == playing
    text = client.get(f"/api/evaluations/{a['id']}", headers=owner).text
    assert KEY not in text and "models.example.com" not in text

    endpoint.gate.set()
    done = wait(client, owner, a["id"])
    assert done["state"] == "done"
    assert sorted(g["game"] for g in done["runs"]) == list(range(1, 11))
    assert {g["state"] for g in done["runs"]} == {"done"}
    listed = {r["run"] for r in client.get("/monitor/api/runs").json()["runs"]}
    assert {g["link"][len("monitor/?run="):] for g in done["runs"]} <= listed
    assert len({g["link"] for g in done["runs"]}) == 10


def test_the_deployed_viewer_follows_a_registered_game_while_it_is_played(github, endpoint, store, tmp_path, runs_root,
                                                                          clock, monkeypatch):
    """WEB5_PUBLIC=1: a registered model's game is shown while it is played (12-04: a web room's too)."""
    monkeypatch.setenv("WEB5_PUBLIC", "1")
    app = make_app(store, export_root=tmp_path / "runs", runs_root=runs_root, client_settings=True, clock=clock)
    with TestClient(app) as client:
        owner, model_id = owner_with_model(client, github, 22)
        endpoint.gate.clear()
        a = ask(client, owner, model_id).json()
        g = games_in_play(client, owner, a["id"])[0]
        rel = g["link"][len("monitor/?run="):]
        assert rel in {r["run"] for r in client.get("/monitor/api/runs").json()["runs"]}
        r = client.get("/monitor/api/sessions", params={"run": rel})
        assert r.status_code == 200, r.text
        (sess,) = r.json()["sessions"]
        events = client.get("/monitor/api/events", params={"run": rel, "session": sess["id"]}).json()
        assert events["live"] and not events.get("result")
        endpoint.gate.set()
        wait(client, owner, a["id"])
