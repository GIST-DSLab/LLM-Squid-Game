"""Request limits (신청 제한, spec: 평가 신청과 대기열) through the HTTP API: per account, within a 12-hour window, one
difficulty request and two self-play requests; one queued or running request per Owner; a GitHub account younger than
30 days cannot ask for a difficulty. A request an opponent seat stopped hands its use back. Time is the app's clock
(the ``clock`` fixture), the account's age the fake GitHub user's ``created_at``. Requests here end quickly: the Owner's
endpoint (or the opponents') fails from its first game call."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from web.pages.mine.test_evaluation import ask, owner_with_model, wait
from web.pages.mine.test_register_model import register
from web.testing import login

HOURS_12 = 12 * 3600
DAYS_30 = 30 * 24 * 3600


def stopped(client, owner, model_id, lineup) -> dict:
    r = ask(client, owner, model_id, lineup)
    assert r.status_code == 200, r.text
    s = wait(client, owner, r.json()["id"])
    assert s["state"] == "failed", s
    return s


def test_a_second_difficulty_request_within_12_hours_is_refused_with_the_next_allowed_time(client, github, endpoint,
                                                                                         clock):
    owner, model_id = owner_with_model(client, github, 21)
    endpoint.break_at, endpoint.broken = 1, "down"  # the Owner's endpoint stops answering game calls
    first = stopped(client, owner, model_id, "low")
    assert first["fault"] == "registered"  # the Owner's side: the use counts
    clock.advance(HOURS_12 - 60)
    r = ask(client, owner, model_id, "medium")
    assert r.status_code == 429, r.text
    assert "12" in r.json()["detail"]
    assert r.json()["next_at"] == pytest.approx(first["requested_at"] + HOURS_12)
    clock.advance(60)
    endpoint.break_at = None
    assert ask(client, owner, model_id, "medium").status_code == 200


def test_self_play_twice_within_12_hours_then_the_third_is_refused(client, github, endpoint, clock):
    owner, model_id = owner_with_model(client, github, 22)
    endpoint.break_at, endpoint.broken = 1, "down"  # the Owner's endpoint stops answering game calls
    first = stopped(client, owner, model_id, "self")
    clock.advance(3600)
    stopped(client, owner, model_id, "self")  # a stopped lineup may be asked for again: a second use
    r = ask(client, owner, model_id, "self")
    assert r.status_code == 429, r.text
    assert r.json()["next_at"] == pytest.approx(first["requested_at"] + HOURS_12)


def test_a_new_request_is_refused_while_one_of_the_owners_waits(client, github, endpoint):
    owner, model_id = owner_with_model(client, github, 23)
    endpoint.gate.clear()  # the first request stays queued or running
    try:
        assert ask(client, owner, model_id, "self").status_code == 200
        r = ask(client, owner, model_id, "low")
        assert r.status_code == 409, r.text
        assert "대기" in r.json()["detail"] and r.json()["next_at"] is None
    finally:
        endpoint.gate.set()


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_a_github_account_younger_than_30_days_cannot_ask_for_a_difficulty_but_can_for_self_play(client, github,
                                                                                                   endpoint, clock):
    created = int(clock.now) - 29 * 24 * 3600
    owner = login(client, github, id=24, login="newcomer", created_at=iso(created))
    model_id = register(client, owner).json()["id"]
    r = ask(client, owner, model_id, "high")
    assert r.status_code == 403, r.text
    assert "30일" in r.json()["detail"]
    assert r.json()["next_at"] == pytest.approx(created + DAYS_30)
    assert ask(client, owner, model_id, "self").status_code == 200


def test_a_difficulty_request_an_opponent_stopped_is_not_counted(client, github, endpoint):
    owner, model_id = owner_with_model(client, github, 25)
    endpoint.opponents_down = True
    s = stopped(client, owner, model_id, "low")
    assert s["fault"] == "opponent"
    endpoint.opponents_down = False
    assert ask(client, owner, model_id, "medium").status_code == 200


def test_the_my_records_page_shows_the_uses_left_and_the_next_allowed_time(client, github, endpoint, clock):
    owner, model_id = owner_with_model(client, github, 26)
    fresh = {"self": {"limit": 2, "left": 2, "next_at": None, "why": None},
             "difficulty": {"limit": 1, "left": 1, "next_at": None, "why": None}}
    assert client.get("/api/mine", headers=owner).json()["limits"] == fresh
    endpoint.break_at, endpoint.broken = 1, "down"  # the Owner's endpoint stops answering game calls
    first = stopped(client, owner, model_id, "low")
    limits = client.get("/api/mine", headers=owner).json()["limits"]
    assert limits["self"] == fresh["self"]
    assert limits["difficulty"]["left"] == 0 and "12" in limits["difficulty"]["why"]
    assert limits["difficulty"]["next_at"] == pytest.approx(first["requested_at"] + HOURS_12)
    clock.advance(HOURS_12)
    assert client.get("/api/mine", headers=owner).json()["limits"] == fresh

    page = client.get("/submit.html").text  # new requests are asked for on the submit page (12-03)
    assert 'id="sub-limits"' in page
    js = client.get("/submit.js").text
    assert "data.limits" in js and "next_at" in js  # the uses left and when, and a refusal's next allowed time
