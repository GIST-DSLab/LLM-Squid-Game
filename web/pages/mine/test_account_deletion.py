"""Deleting an Owner's account (계정 삭제) through the HTTP API: the login tokens, the stored API keys and the GitHub id and
login go; the account row stays as "탈퇴한 등록자", and so do its games and leaderboard rows (both tabs), named that way.
GitHub and the Owner's endpoint are faked by intercepting httpx and the DNS lookup (no network)."""

from __future__ import annotations

import json
import time

from web.pages.mine.test_evaluation import ask, lineup_rows, owner_with_model, run_dirs, wait
from web.pages.mine.test_evaluation_errors import settled
from web.pages.mine.test_register_model import register
from web.testing import basic, login, make_room, needs_arena, play, start

DELETED = "탈퇴한 등록자"


def delete(client, owner):
    return client.delete("/api/account", headers=owner)


def test_after_deletion_every_login_token_of_the_account_is_refused(client, github):
    owner = login(client, github, id=4242, login="octocat")
    other_device = login(client, github, id=4242, login="octocat")
    assert client.get("/api/mine", headers=owner).status_code == 200
    assert client.delete("/api/account").status_code == 401  # only a logged-in Owner deletes, and only their own

    r = delete(client, owner)
    assert r.status_code == 200, r.text
    for t in (owner, other_device):
        assert client.get("/api/me", headers=t).status_code == 401
        assert client.get("/api/mine", headers=t).status_code == 401
    assert delete(client, owner).status_code == 401


def stored(store) -> str:
    """Everything the web store's database holds, as SQL text."""
    with store.lock:
        return "\n".join(store.conn.iterdump())


def test_after_deletion_the_store_holds_no_api_key_github_id_or_login_of_the_account(client, github, endpoint, store):
    owner = login(client, github, id=918273645, login="octocat-owner")
    assert register(client, owner).status_code == 200
    keep = login(client, github, id=5550001, login="someone-else")  # another Owner's key stays
    assert register(client, keep, name="Theirs").status_code == 200
    before = stored(store)
    assert "918273645" in before and "octocat-owner" in before and before.count("'gAAAA") == 2  # Fernet ciphertexts

    assert delete(client, owner).status_code == 200
    after = stored(store)
    assert "918273645" not in after and "octocat-owner" not in after
    assert after.count("'gAAAA") == 1 and "someone-else" in after
    assert client.get("/api/mine", headers=keep).json()["models"][0]["has_key"] is True


def test_logging_in_again_with_the_same_github_account_makes_a_new_account(client, github, endpoint):
    owner = login(client, github, id=4242, login="octocat")
    old = client.get("/api/mine", headers=owner).json()["account"]["id"]
    assert register(client, owner).status_code == 200
    assert delete(client, owner).status_code == 200

    again = login(client, github, id=4242, login="octocat")
    mine = client.get("/api/mine", headers=again).json()
    assert mine["account"]["id"] != old and mine["account"]["login"] == "octocat"
    assert mine["models"] == [] and mine["evaluations"] == []


def test_a_deleted_owners_lineup_stays_on_the_model_tab_with_its_values_named_deleted(client, github, endpoint,
                                                                                        runs_root):
    owner, model_id = owner_with_model(client, github, 31, name="Octo", login_name="octocat")
    a = ask(client, owner, model_id).json()
    assert wait(client, owner, a["id"])["state"] == "done"
    (before,) = lineup_rows(client, model_id)
    assert {s["owner"] for s in before["seats"]} == {"octocat"}

    assert delete(client, owner).status_code == 200
    (after,) = lineup_rows(client, model_id)
    assert after["seats"] == [{"model": "my-model-7b", "name": "Octo", "icon": "registered", "owner": DELETED,
                               "registered_model": model_id}] * 4
    assert {k: v for k, v in after.items() if k != "seats"} == {k: v for k, v in before.items() if k != "seats"}
    assert client.get(f"/api/registered-models/{model_id}").json()["owner"] == DELETED
    assert "octocat" not in client.get("/api/leaderboard/v33").text
    assert "octocat" not in "".join(f.read_text() for f in runs_root.rglob("*") if f.is_file())  # nor any game record


@needs_arena
def test_a_deleted_owners_games_stay_on_the_people_tab_with_their_values_named_deleted(client, github):
    owner = login(client, github, "octocat")
    room = make_room(client, 2, names=("ann", "bob"), seed=5, logins=(owner, None))  # bob plays anonymously beside
    start(client, room)
    assert play(room, basic)["status"] == "finished"
    (before,) = client.get("/api/leaderboard/humans").json()["rows"]
    assert before["people"] == ["octocat", "bob"]

    assert client.delete("/api/account", headers=owner).status_code == 200
    (after,) = client.get("/api/leaderboard/humans").json()["rows"]
    assert after["people"] == [DELETED, "bob"]
    gone = next(s for s in after["seats"] if s["agent"] == room[0].agent)
    assert gone["name"] == DELETED and "login" not in gone  # the name typed in the room goes too
    same = lambda row: {k: v for k, v in row.items() if k not in ("seats", "people")}  # noqa: E731
    assert same(after) == same(before)
    assert [{k: v for k, v in s.items() if k not in ("name", "login")} for s in after["seats"]] == \
        [{k: v for k, v in s.items() if k not in ("name", "login")} for s in before["seats"]]
    assert "octocat" not in client.get("/api/leaderboard/humans").text


def test_deleting_the_account_stops_its_games_in_play_and_no_game_record_keeps_its_login(client, github, endpoint,
                                                                                        runs_root):
    """A request still queued or running has no Owner and no key to call with any more: deleting the account cancels it,
    a game in play stops at its next call (its record so far stays, ended by why), and no further game starts. The game
    records (public in /monitor/) name the Owner "탈퇴한 등록자" from then on."""
    first, m1 = owner_with_model(client, github, 41, login_name="octocat-first")
    second, m2 = owner_with_model(client, github, 42, login_name="octocat-second")
    endpoint.gate.clear()  # the first request's games hold both of the worker's games at once
    a = ask(client, first, m1).json()
    wait(client, first, a["id"], states=("running",))
    while len(run_dirs(runs_root)) < 2:
        time.sleep(0.05)
    assert ask(client, second, m2).json()["state"] == "queued"
    assert "octocat-first" in "".join((d / "meta.json").read_text() for d in run_dirs(runs_root))

    assert delete(client, first).status_code == 200 and delete(client, second).status_code == 200
    endpoint.gate.set()
    dirs = settled(endpoint, runs_root)
    assert len(dirs) == 2  # the two games in play; none started after
    for d in dirs:
        assert not (d / "results.jsonl").read_text().strip()  # stopped, not finished
        assert json.loads((d / "events.jsonl").read_text().splitlines()[-1])["error"] == "등록자가 계정을 삭제함"
        meta = json.loads((d / "meta.json").read_text())
        assert {s["owner"] for s in meta["lineup"]} == {s["owner"] for s in meta["seats"].values()} == {DELETED}
    records = "".join(f.read_text() for f in runs_root.rglob("*") if f.is_file()) + client.get("/monitor/api/runs").text
    assert "octocat" not in records


def test_the_my_records_page_says_what_goes_and_what_stays_and_asks_before_deleting(client):
    page = client.get("/mine.html").text
    assert 'id="mine-delete"' in page and 'id="mine-delete-goes"' in page and 'id="mine-delete-stays"' in page
    assert DELETED in page
    js = client.get("/mine.js").text
    assert '"/api/account"' in js and '"DELETE"' in js and "confirm(" in js


def test_a_deleted_model_keeps_its_row_and_a_later_account_deletion_still_unnames_its_games(client, github, endpoint,
                                                                                            runs_root):
    owner, model_id = owner_with_model(client, github, 32, name="Octo", login_name="octocat")
    a = ask(client, owner, model_id).json()
    assert wait(client, owner, a["id"])["state"] == "done"
    before = lineup_rows(client, model_id)
    assert client.delete(f"/api/registered-models/{model_id}", headers=owner).status_code == 200
    mine = client.get("/api/mine", headers=owner).json()
    assert mine["models"] == [] and mine["evaluations"] == []
    assert client.get("/api/mine/lineups", headers=owner).json()["rows"] == []
    assert lineup_rows(client, model_id) == before  # the board's row stays as it was

    assert delete(client, owner).status_code == 200
    assert "octocat" not in "".join(f.read_text() for f in runs_root.rglob("*") if f.is_file())
