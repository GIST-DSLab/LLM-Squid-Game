"""Evaluating a registered model (평가 신청) through the HTTP API: the Owner asks for a lineup (here its self-play lineup,
the registered model in all four seats), the request waits in the queue and the app's worker plays its ten games of the
v33 default setup. The Owner's endpoint is faked by intercepting httpx and the DNS lookup (no network); the games are
cut to a few rounds (``settings.rounds``, honoured only for the tests' app)."""

from __future__ import annotations

import json
import shutil
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from web.pages.mine.test_register_model import KEY, FakeEndpoint, auth, fake_getaddrinfo, register
from web.server.app import make_app
from web.testing import login

ROUNDS = 1  # a round's task takes about a second to deal; the queue does not care how long a game is
SEEDS = list(range(4101, 4111))  # the v33 default-setup experiment's seeds


def reported(messages: list[dict]) -> int:
    """The completion_tokens the fake reports for a call: a known function of what it was asked."""
    return 1 + len(messages[-1]["content"]) % 37


class GameEndpoint(FakeEndpoint):
    """The Owner's endpoint during games: answers ``DONE`` with ``usage.completion_tokens = reported(messages)``; while
    ``gate`` is cleared every call waits (the games stay running)."""

    def __init__(self, passthrough):
        super().__init__(passthrough)
        self.gate = threading.Event()
        self.gate.set()
        self.lock = threading.Lock()

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        if url.startswith("https://github.com/"):
            return self.passthrough(url, json=json, headers=headers, timeout=timeout, **kw)
        self.gate.wait(30)
        with self.lock:
            self.requests.append({"url": url, "json": json, "headers": headers})
        body = {"id": "x", "object": "chat.completion", "model": json["model"],
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "DONE"}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": reported(json["messages"]), "total_tokens": 99}}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))


@pytest.fixture
def endpoint(github, monkeypatch):
    f = GameEndpoint(httpx.post)
    monkeypatch.setattr(httpx, "post", f.post)
    monkeypatch.setattr("socket.getaddrinfo", fake_getaddrinfo)
    monkeypatch.setenv("WEB5_MODEL_KEY_SECRET", "a-secret-only-the-server-knows")
    return f


def ask(client, token, model_id, lineup="self"):
    return client.post("/api/evaluations", json={"model_id": model_id, "lineup": lineup, "settings": {"rounds": ROUNDS}},
                       headers=auth(token))


def status(client, token, request_id) -> dict:
    r = client.get(f"/api/evaluations/{request_id}", headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


def wait(client, token, request_id, states=("done", "failed"), max_s=120) -> dict:
    end = time.time() + max_s
    while time.time() < end:
        s = status(client, token, request_id)
        if s["state"] in states:
            return s
        time.sleep(0.05)
    raise AssertionError(f"request {request_id} still {s}")


def owner_with_model(client, github, gid, name="My Model", login_name="owner") -> tuple[str, int]:
    token = login(client, github, id=gid, login=login_name)
    r = register(client, token, name=name)
    assert r.status_code == 200, r.text
    return token, r.json()["id"]


def test_a_self_play_request_waits_its_turn_then_plays_its_ten_games(client, github, endpoint):
    first, m1 = owner_with_model(client, github, 1)
    second, m2 = owner_with_model(client, github, 2, login_name="second")
    endpoint.gate.clear()  # the first request's games hold both slots
    r = ask(client, first, m1)
    assert r.status_code == 200, r.text
    a = r.json()
    assert (a["lineup"], a["games"]) == ("self", 10)
    wait(client, first, a["id"], states=("running",))
    b = ask(client, second, m2).json()
    s = status(client, second, b["id"])
    assert (s["state"], s["position"], s["games_done"]) == ("queued", 1, 0)
    endpoint.gate.set()
    done = wait(client, first, a["id"])
    assert (done["state"], done["games_done"], done["position"]) == ("done", 10, None)
    assert done["started_at"] and done["finished_at"]
    s = status(client, second, b["id"])
    assert s["state"] in ("running", "done") and s["position"] is None


def run_dirs(runs_root) -> list:
    return sorted(p.parent for p in runs_root.rglob("meta.json"))


def test_each_game_is_a_run_dir_the_game_log_viewer_opens_charged_as_the_endpoint_reported(client, github, endpoint,
                                                                                             runs_root):
    token, model_id = owner_with_model(client, github, 3)
    a = ask(client, token, model_id).json()
    assert wait(client, token, a["id"])["state"] == "done"
    dirs = run_dirs(runs_root)
    assert len(dirs) == 10
    runs = {r["run"]: r for r in client.get("/monitor/api/runs").json()["runs"]}
    seeds, calls = [], 0
    for d in dirs:
        rel = d.relative_to(runs_root.parent).as_posix()
        assert rel in runs, rel
        (sess,) = client.get("/monitor/api/sessions", params={"run": rel}).json()["sessions"]
        meta = json.loads((d / "meta.json").read_text())
        seeds.append(meta["seed"])
        assert meta["lineup_kind"] == "self" and meta["registered_model"] == model_id
        assert meta["lineup"] == [{"model": "my-model-7b", "name": "My Model", "icon": "registered", "owner": "owner",
                                   "registered_model": model_id}] * 4
        events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
        for ev in (e for e in events if e["event"] == "call"):
            calls += 1
            sent = [{"role": "user", "content": ev["user"]}]
            assert ev["out_tokens"] == ev["used"] == reported(sent), ev["user"][:80]
        assert sess["finished"] and sess["id"] in {e.get("session_id") for e in events}
    assert sorted(seeds) == SEEDS
    assert calls == len([r for r in endpoint.requests if r["json"]["max_completion_tokens"] > 64])  # the games' calls


def test_no_game_record_carries_the_base_url_or_the_api_key(client, github, endpoint, runs_root):
    token, model_id = owner_with_model(client, github, 4)
    a = ask(client, token, model_id).json()
    assert wait(client, token, a["id"])["state"] == "done"
    for f in runs_root.rglob("*"):
        if f.is_file():
            text = f.read_text()
            assert KEY not in text and "models.example.com" not in text, f
    board = client.get("/api/leaderboard/v33").text
    assert KEY not in board and "models.example.com" not in board


def lineup_rows(client, model_id) -> list[dict]:
    rows = client.get("/api/leaderboard/v33").json()["rows"]
    return [r for r in rows if any(s.get("registered_model") == model_id for s in r["seats"])]


def test_a_done_lineup_is_one_leaderboard_row_and_one_with_fewer_games_is_none(client, github, endpoint, runs_root,
                                                                               tmp_path, store):
    token, model_id = owner_with_model(client, github, 5, name="Octo", login_name="octocat")
    a = ask(client, token, model_id).json()
    assert wait(client, token, a["id"])["state"] == "done"
    (row,) = lineup_rows(client, model_id)
    assert row["seats"] == [{"model": "my-model-7b", "name": "Octo", "icon": "registered", "owner": "octocat",
                             "registered_model": model_id}] * 4
    assert row["games"] == 10 and row["C"] is not None and row["rank"] is not None
    assert len(row["runs"]) == 10  # the row's link opens these games (monitor/compare.html?runs=...)

    # the same lineup with one game fewer, read by another app: not on the board
    nine = tmp_path / "nine" / "live"
    folder = next((runs_root / "e52_v33_registered").iterdir())
    for d in sorted(folder.iterdir())[:9]:
        shutil.copytree(d, nine / "e52_v33_registered" / folder.name / d.name)
    with TestClient(make_app(store, export_root=tmp_path / "nine" / "runs", runs_root=nine)) as other:
        assert len(other.get("/monitor/api/runs").json()["runs"]) == 9
        assert lineup_rows(other, model_id) == []


def test_a_lineup_already_asked_for_or_done_is_refused_and_only_the_owner_asks_for_their_models(client, github, endpoint):
    token, model_id = owner_with_model(client, github, 6)
    other = login(client, github, id=7, login="someone-else")
    assert client.post("/api/evaluations", json={"model_id": model_id, "lineup": "self"}).status_code == 401
    r = ask(client, other, model_id)
    assert r.status_code == 404 and client.get("/api/mine", headers=auth(other)).json()["evaluations"] == []
    assert ask(client, token, model_id, lineup="nonsense").status_code == 422
    a = ask(client, token, model_id).json()
    again = ask(client, token, model_id)
    assert again.status_code == 409, again.text
    assert client.get(f"/api/evaluations/{a['id']}", headers=auth(other)).status_code == 404
    assert wait(client, token, a["id"])["state"] == "done"
    again = ask(client, token, model_id)
    assert again.status_code == 409 and "done" in again.json()["detail"], again.text
    (only,) = client.get("/api/mine", headers=auth(token)).json()["evaluations"]
    assert (only["id"], only["state"], only["games_done"]) == (a["id"], "done", 10)


def test_the_my_records_page_asks_for_an_evaluation_and_shows_its_progress(client):
    page = client.get("/mine.html").text
    assert 'id="mine-evals"' in page
    js = client.get("/mine.js").text
    assert "/api/evaluations" in js and "games_done" in js and "position" in js
