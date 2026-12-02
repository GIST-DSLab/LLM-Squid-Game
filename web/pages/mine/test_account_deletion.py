"""Deleting an Owner's account (계정 삭제) through the HTTP API: the login tokens, the stored API keys and the GitHub id and
login go; the account row stays as "탈퇴한 등록자", and so do its games and leaderboard rows (both tabs), named that way.
GitHub and the Owner's endpoint are faked by intercepting httpx and the DNS lookup (no network)."""

from __future__ import annotations

import time

from web.pages.mine.test_evaluation import ask, endpoint, lineup_rows, owner_with_model, wait  # noqa: F401 - a fixture
from web.pages.mine.test_register_model import auth, register
from web.testing import basic, bearer, log_in, login, make_room, needs_arena, play, start

DELETED = "탈퇴한 등록자"


def delete(client, token):
    return client.delete("/api/account", headers=auth(token))


def test_after_deletion_every_login_token_of_the_account_is_refused(client, github):
    token = login(client, github, id=4242, login="octocat")
    other_device = login(client, github, id=4242, login="octocat")
    assert client.get("/api/mine", headers=auth(token)).status_code == 200
    assert client.delete("/api/account").status_code == 401  # only a logged-in Owner deletes, and only their own

    r = delete(client, token)
    assert r.status_code == 200, r.text
    for t in (token, other_device):
        assert client.get("/api/me", headers=auth(t)).status_code == 401
        assert client.get("/api/mine", headers=auth(t)).status_code == 401
    assert delete(client, token).status_code == 401


def stored(store) -> str:
    """Everything the web store's database holds, as SQL text."""
    with store.lock:
        return "\n".join(store.conn.iterdump())


def test_after_deletion_the_store_holds_no_api_key_github_id_or_login_of_the_account(client, github, endpoint, store):
    token = login(client, github, id=918273645, login="octocat-owner")
    assert register(client, token).status_code == 200
    keep = login(client, github, id=5550001, login="someone-else")  # another Owner's key stays
    assert register(client, keep, name="Theirs").status_code == 200
    before = stored(store)
    assert "918273645" in before and "octocat-owner" in before and before.count("'gAAAA") == 2  # Fernet ciphertexts

    assert delete(client, token).status_code == 200
    after = stored(store)
    assert "918273645" not in after and "octocat-owner" not in after
    assert after.count("'gAAAA") == 1 and "someone-else" in after
    assert client.get("/api/mine", headers=auth(keep)).json()["models"][0]["has_key"] is True


def test_logging_in_again_with_the_same_github_account_makes_a_new_account(client, github, endpoint):
    token = login(client, github, id=4242, login="octocat")
    old = client.get("/api/mine", headers=auth(token)).json()["account"]["id"]
    assert register(client, token).status_code == 200
    assert delete(client, token).status_code == 200

    again = login(client, github, id=4242, login="octocat")
    mine = client.get("/api/mine", headers=auth(again)).json()
    assert mine["account"]["id"] != old and mine["account"]["login"] == "octocat"
    assert mine["models"] == [] and mine["evaluations"] == []


def test_a_deleted_owners_lineup_stays_on_the_model_tab_with_its_values_named_deleted(client, github, endpoint):
    token, model_id = owner_with_model(client, github, 31, name="Octo", login_name="octocat")
    a = ask(client, token, model_id).json()
    assert wait(client, token, a["id"])["state"] == "done"
    (before,) = lineup_rows(client, model_id)
    assert {s["owner"] for s in before["seats"]} == {"octocat"}

    assert delete(client, token).status_code == 200
    (after,) = lineup_rows(client, model_id)
    assert after["seats"] == [{"model": "my-model-7b", "name": "Octo", "icon": "registered", "owner": DELETED,
                               "registered_model": model_id}] * 4
    assert {k: v for k, v in after.items() if k != "seats"} == {k: v for k, v in before.items() if k != "seats"}
    assert client.get(f"/api/registered-models/{model_id}").json()["owner"] == DELETED
    assert "octocat" not in client.get("/api/leaderboard/v33").text


@needs_arena
def test_a_deleted_owners_games_stay_on_the_people_tab_with_their_values_named_deleted(client):
    token = log_in(client, "octocat")
    room = make_room(client, 2, names=("ann", "bob"), seed=5, logins=(token, None))  # bob plays anonymously beside
    start(client, room)
    assert play(room, basic)["status"] == "finished"
    (before,) = client.get("/api/leaderboard/humans").json()["rows"]
    assert before["people"] == ["octocat", "bob"]

    assert client.delete("/api/account", headers=bearer(token)).status_code == 200
    (after,) = client.get("/api/leaderboard/humans").json()["rows"]
    assert after["people"] == [DELETED, "bob"]
    gone = next(s for s in after["seats"] if s["agent"] == room[0].agent)
    assert gone["name"] == DELETED and "login" not in gone  # the name typed in the room goes too
    same = lambda row: {k: v for k, v in row.items() if k not in ("seats", "people")}  # noqa: E731
    assert same(after) == same(before)
    assert [{k: v for k, v in s.items() if k not in ("name", "login")} for s in after["seats"]] == \
        [{k: v for k, v in s.items() if k not in ("name", "login")} for s in before["seats"]]
    assert "octocat" not in client.get("/api/leaderboard/humans").text


def test_a_deleted_owners_open_evaluation_requests_are_cancelled(client, github, endpoint):
    """Not in the ticket: a request still queued or running has no Owner and no key to call with any more, so deleting the
    account cancels it; a game already in play finishes and is written, and no further game starts."""
    first, m1 = owner_with_model(client, github, 41)
    second, m2 = owner_with_model(client, github, 42, login_name="second")
    endpoint.gate.clear()  # the first request's games hold both slots
    a = ask(client, first, m1).json()
    wait(client, first, a["id"], states=("running",))
    b = ask(client, second, m2).json()
    assert b["state"] == "queued"

    assert delete(client, first).status_code == 200 and delete(client, second).status_code == 200
    queue = client.app_state.site.evaluations
    assert [(queue.view(r)["state"], queue.view(r)["reason"]) for r in (a["id"], b["id"])] == \
        [("cancelled", "account deleted")] * 2
    endpoint.gate.set()
    end = time.time() + 30
    while queue.view(a["id"])["games_done"] < 2 and time.time() < end:
        time.sleep(0.05)
    time.sleep(1.5)  # the worker's slots wake at least once a second
    assert queue.view(a["id"])["games_done"] == 2 and queue.view(b["id"])["games_done"] == 0
    assert queue.view(a["id"])["state"] == queue.view(b["id"])["state"] == "cancelled"


def test_the_my_records_page_says_what_goes_and_what_stays_and_asks_before_deleting(client):
    page = client.get("/mine.html").text
    assert 'id="mine-delete"' in page and 'id="mine-delete-goes"' in page and 'id="mine-delete-stays"' in page
    assert DELETED in page
    js = client.get("/mine.js").text
    assert '"/api/account"' in js and '"DELETE"' in js and "confirm(" in js
