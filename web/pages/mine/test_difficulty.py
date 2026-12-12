"""Evaluating a registered model at a difficulty (난이도) through the HTTP API: the registered model sits in one seat and
the difficulty's three opponents in the others, the registered model's seat moving game by game. The tests point the
difficulties at fake OpenAI-compatible opponent seats (no CLI runs; web/testing.py ``endpoint``); the Owner's endpoint
and the opponents' are both answered by the faked httpx."""

from __future__ import annotations

import json
from collections import Counter

from web.pages.mine.test_evaluation import ask, lineup_rows, owner_with_model, wait
from web.testing import OPPONENTS, reported


def games(runs_root) -> list[tuple[dict, dict]]:
    """Each game's (meta.json, session_start event), in game order."""
    out = []
    for meta_path in runs_root.rglob("meta.json"):
        meta = json.loads(meta_path.read_text())
        events = [json.loads(x) for x in (meta_path.parent / "events.jsonl").read_text().splitlines()]
        out.append((meta, next(e for e in events if e["event"] == "session_start")))
    return sorted(out, key=lambda g: g[0]["game"])


def test_a_difficulty_request_plays_ten_games_of_the_registered_model_and_the_three_opponents(client, github, endpoint,
                                                                                               runs_root):
    owner, model_id = owner_with_model(client, github, 11)
    r = ask(client, owner, model_id, lineup="low")
    assert r.status_code == 200, r.text
    assert wait(client, owner, r.json()["id"])["state"] == "done"
    played = games(runs_root)
    assert len(played) == 10
    where, starts = [], Counter()
    for meta, start in played:
        assert meta["lineup_kind"] == "low"
        seated = start["seats"]  # agent -> the model in that seat
        assert sorted(seated.values()) == ["claude-fable-5-1", "gpt-6-astra", "gpt-6-astra", "my-model-7b"]
        (mine,) = [a for a, m in seated.items() if m == "my-model-7b"]
        where.append(mine)
        starts[start["starts"][mine]] += 1
    assert all(a != b for a, b in zip(where, where[1:])), where  # the registered model moves every game
    assert min(Counter(where).values()) >= 2 and len(set(where)) == 4, where  # ... over all four seats
    assert sorted(starts) == [10000, 20000, 40000, 60000], starts  # ... and so over all four starting balances
    assert any(q["url"].startswith(OPPONENTS) for q in endpoint.requests)
    theirs = [q for q in endpoint.requests if q["url"].startswith(OPPONENTS)]  # the admins' model-use page counts the
    (day,) = client.app_state.site.usage.view()["days"]  # opponents' calls (the lab's logins), never the Owner's model
    assert {(x["kind"], x["model"], x["source"]) for x in day["rows"]} == {
        ("openai", "gpt-6-astra", "evaluation"), ("openai", "claude-fable-5-1", "evaluation")}
    assert sum(x["calls"] for x in day["rows"]) == len(theirs)
    assert sum(x["out_tokens"] for x in day["rows"]) == sum(reported(q["json"]["messages"]) for q in theirs)


def test_a_done_difficulty_is_a_leaderboard_row_of_the_opponents_logos_and_the_registered_model(client, github, endpoint):
    owner, model_id = owner_with_model(client, github, 12, name="Octo", login_name="octocat")
    a = ask(client, owner, model_id, lineup="medium").json()
    assert wait(client, owner, a["id"])["state"] == "done"
    (row,) = lineup_rows(client, model_id)
    assert row["seats"] == [
        {"model": "my-model-7b", "name": "Octo", "icon": "registered", "owner": "octocat", "registered_model": model_id},
        {"model": "gpt-6-sol", "name": "GPT-6 Sol", "icon": "openai"},
        {"model": "gpt-6-sol", "name": "GPT-6 Sol", "icon": "openai"},
        {"model": "claude-opus-5-5", "name": "Claude Opus 5.5", "icon": "anthropic"},
    ]
    assert row["games"] == 10 and row["rank"] is not None


def test_a_request_stopped_by_an_opponent_seat_fails_as_an_opponent_error(client, github, endpoint):
    owner, model_id = owner_with_model(client, github, 13)
    endpoint.opponents_down = True
    a = ask(client, owner, model_id, lineup="high").json()
    failed = wait(client, owner, a["id"])
    assert (failed["state"], failed["reason"]) == ("failed", "상대 모델 오류"), failed
    assert failed["games_done"] == 0


def test_the_difficulties_api_names_each_ones_opponents_and_the_request_screen_offers_levels_only(client):
    r = client.get("/api/difficulties")
    assert r.status_code == 200, r.text
    astra = {"model": "gpt-6-astra", "name": "GPT-6 Astra", "icon": "openai"}
    sol = {"model": "gpt-6-sol", "name": "GPT-6 Sol", "icon": "openai"}
    luna = {"model": "gpt-6-luna", "name": "GPT-6 Luna", "icon": "openai"}
    assert r.json() == {
        "low": [astra, astra, {"model": "claude-fable-5-1", "name": "Claude Fable 5.1", "icon": "anthropic"}],
        "medium": [sol, sol, {"model": "claude-opus-5-5", "name": "Claude Opus 5.5", "icon": "anthropic"}],
        "high": [luna, luna, luna],
    }
    page = client.get("/submit.html").text  # new requests are asked for on the submit page: a level, never its models
    assert 'id="sub-opponents"' not in page and "레벨 1" in page
    js = client.get("/submit.js").text
    assert "/api/difficulties" not in js
