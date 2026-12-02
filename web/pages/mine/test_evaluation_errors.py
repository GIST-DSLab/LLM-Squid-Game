"""An evaluation request that stops on an error (spec: 차감과 에러, ADR 0002) and one that resumes after a restart, through
the HTTP API: the Owner's endpoint (faked by intercepting httpx, no network) starts answering without ``usage`` or not at
all partway through the request's games; a restart is a new app on the same store and runs root."""

from __future__ import annotations

import json
import threading
from collections import Counter
import time

import pytest
from fastapi.testclient import TestClient

from web.pages.mine.test_evaluation import ask, lineup_rows, my_lineups, owner_with_model, run_dirs, status, wait
from web.server.app import make_app
from web.testing import CHECK_CAP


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
    owner, model_id = owner_with_model(client, github, 11)
    endpoint.broken, endpoint.break_at = broken, 3 * CALLS_PER_GAME * 4  # a few games finish first
    a = ask(client, owner, model_id).json()
    s = wait(client, owner, a["id"])
    assert s["state"] == "failed", s
    assert s["reason"].startswith(reason), s["reason"]
    assert s["fault"] == "registered"
    dirs = settled(endpoint, runs_root)
    done = [d for d in dirs if finished(d)]
    stopped = [d for d in dirs if not finished(d)]
    assert len(dirs) < 10 and 1 <= len(done) == status(client, owner, a["id"])["games_done"]
    assert stopped  # the game the error stopped: its record so far and why it stopped
    for d in stopped:
        events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
        assert events[0]["event"] == "session_start"
        assert events[-1]["event"] == "unit_error" and events[-1]["key"][1] == json.loads((d / "meta.json").read_text())["seed"]
    assert lineup_rows(client, model_id) == []  # its finished games are the Owner's record, not a board row
    if broken == "down":  # each call retried twice before giving up (the seats' calls run side by side)
        tries = Counter(json.dumps(r["json"]["messages"]) for r in endpoint.requests
                        if r["json"]["max_completion_tokens"] > CHECK_CAP)
        assert max(tries.values()) == 3, tries.most_common(2)


def test_a_stopped_lineup_asked_for_again_fills_its_ten_games_and_joins_the_board(client, github, endpoint,
                                                                                     runs_root):
    owner, model_id = owner_with_model(client, github, 12)
    endpoint.break_at = 3 * CALLS_PER_GAME * 4
    first = ask(client, owner, model_id).json()
    stopped = wait(client, owner, first["id"])
    assert stopped["state"] == "failed"
    settled(endpoint, runs_root)
    kept = stopped["games_done"]
    assert kept >= 1
    (partial,) = my_lineups(client, owner)  # the Owner sees the games finished so far (not yet on the board)
    assert (partial["lineup"], partial["games"]) == ("self", kept)

    endpoint.break_at = None  # the Owner fixed their endpoint
    again = ask(client, owner, model_id)
    assert again.status_code == 200, again.text
    done = wait(client, owner, again.json()["id"])
    assert (done["state"], done["games_done"], done["reason"], done["fault"]) == ("done", 10, None, None)
    seeds = [json.loads((d / "meta.json").read_text())["seed"] for d in run_dirs(runs_root) if finished(d)]
    assert sorted(seeds) == list(range(4101, 4111))  # the games the first request finished are not played again
    assert status(client, owner, first["id"])["games_done"] == kept
    (row,) = lineup_rows(client, model_id)
    assert row["games"] == 10


def test_an_opponent_seats_error_is_told_apart_from_the_registered_models(client, github, endpoint):
    owner, model_id = owner_with_model(client, github, 13)
    endpoint.opponents_down = True  # a difficulty's opponent (a test setting: an OpenAI-compatible seat) stops answering
    a = ask(client, owner, model_id, lineup="low").json()
    s = wait(client, owner, a["id"])
    assert (s["state"], s["fault"], s["reason"]) == ("failed", "opponent", "상대 모델 오류")
    mine = json.dumps(client.get("/api/mine", headers=owner).json())
    assert "opponents.example.com" not in mine and "ConnectTimeout" not in mine  # our side's details stay ours


def test_after_a_restart_a_running_request_goes_on_from_its_remaining_games(store, tmp_path, runs_root, clock, github,
                                                                           endpoint):
    def app():
        return make_app(store, export_root=tmp_path / "runs", runs_root=runs_root, client_settings=True, clock=clock)

    with TestClient(app()) as before:
        owner, model_id = owner_with_model(before, github, 14)
        a = ask(before, owner, model_id).json()
        while status(before, owner, a["id"])["games_done"] < 2:
            time.sleep(0.02)
        endpoint.gate.clear()  # the server goes down with games in play
        wait(before, owner, a["id"], states=("running",))
        threading.Timer(0.3, endpoint.gate.set).start()
    with TestClient(app()) as after:
        cut = status(after, owner, a["id"])["games_done"]
        assert 2 <= cut < 10
        status_of = wait(after, owner, a["id"])
    assert (status_of["state"], status_of["games_done"]) == ("done", 10)
    seeds = [json.loads((d / "meta.json").read_text())["seed"] for d in run_dirs(runs_root) if finished(d)]
    assert sorted(seeds) == list(range(4101, 4111))  # each game finished once: none played again, none left out


def test_the_my_records_page_shows_why_a_request_stopped_and_asks_for_it_again(client):
    js = client.get("/mine.js").text
    assert "e.reason" in js and "다시 신청" in js and 'e.state === "failed"' in js


def test_an_endpoint_whose_host_turns_inside_stops_the_request_and_no_record_names_the_host(client, github, endpoint,
                                                                                            runs_root, caplog):
    """The game records and /monitor/ are public: a refused address is told by its fixed reason, never by the host or
    the addresses it resolved to (nor in the server's log)."""
    owner, model_id = owner_with_model(client, github, 15)
    endpoint.dns["models.example.com"] = ["10.0.0.5"]  # after registering, the host turns to an inside address
    a = ask(client, owner, model_id).json()
    s = wait(client, owner, a["id"])
    assert (s["state"], s["fault"], s["reason"]) == ("failed", "registered", "등록 모델 주소 거절")
    dirs = settled(endpoint, runs_root)
    assert dirs and endpoint.game_calls == 0  # refused before any call
    seen = [client.get(f"/api/evaluations/{a['id']}", headers=owner).text, client.get("/monitor/api/runs").text,
            caplog.text]
    for d in dirs:
        rel = d.relative_to(runs_root.parent).as_posix()
        seen.append((d / "events.jsonl").read_text())
        for sess in client.get("/monitor/api/sessions", params={"run": rel}).json()["sessions"]:
            seen.append(client.get("/monitor/api/events", params={"run": rel, "session": sess["id"]}).text)
    ends = [json.loads((d / "events.jsonl").read_text().splitlines()[-1])["error"] for d in dirs]
    assert "등록 모델 주소 거절" in ends and set(ends) <= {"등록 모델 주소 거절", "같은 신청의 다른 판이 멈춤"}, ends
    for text in seen:
        assert "models.example.com" not in text and "10.0.0.5" not in text


def first_call_of_seed_4102(messages: list[dict]) -> bool:
    """A seat's first call in the game on seed 4102 (the lineup's game 2): each seat's start there (shares 60/40/20/10%
    of 100,000 as the engine deals them for that seed) tells it from game 1's on seed 4101."""
    starts = {"agent-6": "20,000", "agent-11": "10,000", "agent-17": "60,000", "agent-23": "40,000"}
    user = messages[-1]["content"]
    return user.startswith("Round 1.") and "tick 1 (" in user and any(
        messages[0]["content"].startswith(f"You are {a},") and f"Your tokens left: {n} " in user for a, n in starts.items())


def test_a_lineup_asked_for_again_never_plays_a_seed_still_in_play_and_counts_each_seed_once(client, github, endpoint,
                                                                                               runs_root):
    """The first request fails on its second game (seed 4102) while its first (seed 4101) is still in play on the other
    of the worker's games; the Owner asks for the lineup again at once. The new request must not start seed 4101 beside
    the game still playing it: each seed is played and counted once per lineup."""
    owner, model_id = owner_with_model(client, github, 16)
    endpoint.gate.clear()  # every call waits ...
    endpoint.break_if = first_call_of_seed_4102  # ... but seed 4102's first calls, answered without usage
    first = ask(client, owner, model_id).json()
    assert wait(client, owner, first["id"])["state"] == "failed"
    endpoint.break_if = None
    again = ask(client, owner, model_id)
    assert again.status_code == 200, again.text
    end = time.time() + 30
    while len(run_dirs(runs_root)) < 3 and time.time() < end:
        time.sleep(0.05)
    seeds = sorted(json.loads((d / "meta.json").read_text())["seed"] for d in run_dirs(runs_root))
    assert seeds == [4101, 4102, 4102], seeds  # seed 4101 is still in play: the new request takes the next seed

    endpoint.gate.set()
    done = wait(client, owner, again.json()["id"])
    assert (done["state"], done["games_done"]) == ("done", 10)
    finished_seeds = sorted(json.loads((d / "meta.json").read_text())["seed"] for d in run_dirs(runs_root) if finished(d))
    assert finished_seeds == list(range(4101, 4111))
    (row,) = lineup_rows(client, model_id)
    assert row["games"] == 10
