"""An evaluation request that stops on an error (spec: 차감과 에러, ADR 0002) and one that resumes after a restart, through
the HTTP API: the Owner's endpoint (faked by intercepting httpx, no network) starts answering without ``usage`` or not at
all partway through the request's games; a restart is a new app on the same store and runs root."""

from __future__ import annotations

import json
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from web.pages.mine.test_evaluation import GameEndpoint, ask, lineup_rows, owner_with_model, run_dirs, status, wait
from web.pages.mine.test_register_model import auth, fake_getaddrinfo
from web.server.app import make_app
from web.testing import login


class BreakingEndpoint(GameEndpoint):
    """The Owner's endpoint during games, which from its ``break_at``-th game call on answers per ``broken``:
    ``no_usage`` (an answer without usage) or ``down`` (no answer). The registration's check call is not counted."""

    def __init__(self, passthrough):
        super().__init__(passthrough)
        self.break_at, self.broken, self.game_calls = None, "no_usage", 0

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        if url.startswith("https://github.com/") or json["max_completion_tokens"] <= 64:
            return super().post(url, json=json, headers=headers, timeout=timeout, **kw)
        with self.lock:
            self.game_calls += 1
            broken = self.break_at is not None and self.game_calls >= self.break_at
        if not broken:
            return super().post(url, json=json, headers=headers, timeout=timeout, **kw)
        with self.lock:
            self.requests.append({"url": url, "json": json, "headers": headers})
        req = httpx.Request("POST", url)
        if self.broken == "down":
            raise httpx.ConnectTimeout("timed out", request=req)
        body = {"id": "x", "object": "chat.completion", "model": json["model"],
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "DONE"}}]}
        return httpx.Response(200, json=body, request=req)


@pytest.fixture
def endpoint(github, monkeypatch):
    f = BreakingEndpoint(httpx.post)
    monkeypatch.setattr(httpx, "post", f.post)
    monkeypatch.setattr("socket.getaddrinfo", fake_getaddrinfo)
    monkeypatch.setenv("WEB5_MODEL_KEY_SECRET", "a-secret-only-the-server-knows")
    return f


CALLS_PER_GAME = 4  # a one-round game asks each of the four seats at least once


def settled(endpoint, runs_root, quiet_s=0.6) -> list:
    """Wait until no call and no new run dir has come for ``quiet_s``; the run dirs then."""
    before = None
    while True:
        now = (endpoint.game_calls, len(run_dirs(runs_root)))
        if now == before:
            return run_dirs(runs_root)
        before = now
        time.sleep(quiet_s)


def finished(d) -> bool:
    return bool((d / "results.jsonl").read_text().strip())


@pytest.mark.parametrize("broken, reason", [("no_usage", "등록 모델 응답에 usage 없음"), ("down", "등록 모델 응답 없음")])
def test_an_answer_without_usage_or_no_answer_stops_the_request_and_its_remaining_games(client, github, endpoint,
                                                                                         runs_root, broken, reason):
    token, model_id = owner_with_model(client, github, 11)
    endpoint.broken, endpoint.break_at = broken, 3 * CALLS_PER_GAME * 4  # a few games finish first
    a = ask(client, token, model_id).json()
    s = wait(client, token, a["id"])
    assert s["state"] == "failed", s
    assert s["reason"].startswith(reason), s["reason"]
    assert s["fault"] == "registered"
    dirs = settled(endpoint, runs_root)
    done = [d for d in dirs if finished(d)]
    stopped = [d for d in dirs if not finished(d)]
    assert len(dirs) < 10 and 1 <= len(done) == status(client, token, a["id"])["games_done"]
    assert stopped  # the game the error stopped: its record so far and why it stopped
    for d in stopped:
        events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
        assert events[0]["event"] == "session_start"
        assert events[-1]["event"] == "unit_error" and events[-1]["key"][1] == json.loads((d / "meta.json").read_text())["seed"]
    assert lineup_rows(client, model_id) == []  # its finished games are the Owner's record, not a board row
    if broken == "down":  # retried twice before giving up
        last = [r for r in endpoint.requests if r["json"]["max_completion_tokens"] > 64][-3:]
        assert len({json.dumps(r["json"]["messages"]) for r in last}) == 1


def test_a_stopped_lineup_asked_for_again_fills_its_ten_games_and_joins_the_board(client, github, endpoint,
                                                                                     runs_root):
    token, model_id = owner_with_model(client, github, 12)
    endpoint.break_at = 3 * CALLS_PER_GAME * 4
    first = ask(client, token, model_id).json()
    stopped = wait(client, token, first["id"])
    assert stopped["state"] == "failed"
    settled(endpoint, runs_root)
    kept = stopped["games_done"]
    assert kept >= 1

    endpoint.break_at = None  # the Owner fixed their endpoint
    again = ask(client, token, model_id)
    assert again.status_code == 200, again.text
    done = wait(client, token, again.json()["id"])
    assert (done["state"], done["games_done"], done["reason"], done["fault"]) == ("done", 10, None, None)
    seeds = [json.loads((d / "meta.json").read_text())["seed"] for d in run_dirs(runs_root) if finished(d)]
    assert sorted(seeds) == list(range(4101, 4111))  # the games the first request finished are not played again
    assert status(client, token, first["id"])["games_done"] == kept
    (row,) = lineup_rows(client, model_id)
    assert row["games"] == 10


class BrokenOpponent:
    """An opponent seat (a difficulty's configured model) whose CLI keeps failing."""

    def complete(self, messages, cap):
        raise RuntimeError("codex_cli:gpt-6-astra failed after retries: exit 1")


def test_an_opponent_seats_error_is_told_apart_from_the_registered_models(client, github, endpoint, monkeypatch):
    from arena import lineups

    real = lineups.seats

    def with_a_broken_opponent(kind, model, conn, game):
        four = real(kind, model, conn, game)
        return four[:3] + [({"model": "gpt-6-astra", "name": "GPT-6 Astra", "icon": "openai"}, BrokenOpponent())]

    monkeypatch.setattr(lineups, "seats", with_a_broken_opponent)
    token, model_id = owner_with_model(client, github, 13)
    a = ask(client, token, model_id).json()
    s = wait(client, token, a["id"])
    assert (s["state"], s["fault"], s["reason"]) == ("failed", "opponent", "상대 모델 오류")
    assert "codex" not in json.dumps(client.get("/api/mine", headers=auth(token)).json())  # our side's details stay ours


def test_after_a_restart_a_running_request_goes_on_from_its_remaining_games(store, tmp_path, runs_root, clock, github,
                                                                           endpoint):
    def app():
        return make_app(store, export_root=tmp_path / "runs", runs_root=runs_root, client_settings=True, clock=clock)

    with TestClient(app()) as before:
        token, model_id = owner_with_model(before, github, 14)
        a = ask(before, token, model_id).json()
        while status(before, token, a["id"])["games_done"] < 2:
            time.sleep(0.02)
        endpoint.gate.clear()  # the server goes down with games in play
        wait(before, token, a["id"], states=("running",))
        threading.Timer(0.3, endpoint.gate.set).start()
    with TestClient(app()) as after:
        cut = status(after, token, a["id"])["games_done"]
        assert 2 <= cut < 10
        status_of = wait(after, token, a["id"])
    assert (status_of["state"], status_of["games_done"]) == ("done", 10)
    seeds = [json.loads((d / "meta.json").read_text())["seed"] for d in run_dirs(runs_root) if finished(d)]
    assert sorted(seeds) == list(range(4101, 4111))  # each game finished once: none played again, none left out


def test_the_my_records_page_shows_why_a_request_stopped_and_asks_for_it_again(client):
    js = client.get("/mine.js").text
    assert "e.reason" in js and "다시 신청" in js and 'e.state === "failed"' in js
