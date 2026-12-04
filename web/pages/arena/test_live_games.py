"""The lobby's list of games in play (GET /api/live, 12-04 researcher): every arena room in play with a link to watch it
live in the game-log viewer, and an admin's force-stop (POST /api/rooms/{code}/force-stop; admins are WEB5_ADMINS,
GitHub numeric ids) that ends a room whoever still takes part."""

from __future__ import annotations

from web.testing import login, make_room, play, start


def test_the_lobby_lists_the_games_in_play_and_an_admin_force_stops_one(client, github, monkeypatch):
    monkeypatch.setenv("WEB5_ADMINS", "777, 779")
    admin = login(client, github, "boss", id=777)
    guest = login(client, github, "guest", id=778)
    ps = make_room(client, 1, rounds=2, seed=11)
    code = ps[0].code
    assert client.get("/api/live").json()["rooms"] == []  # still in the lobby: not in play
    start(client, ps)
    play(ps, lambda p, pend: None, until=lambda st: st["pending"] is not None)  # a person's screen is open
    live = client.get("/api/live").json()
    (room,) = live["rooms"]
    assert room["code"] == code and room["host"] == "ann" and room["rounds"] == 2 and not live["admin"]
    assert sorted(s["kind"] for s in room["seats"]) == ["bot", "bot", "bot", "human"]
    assert live["evaluations"] == [] and not client.get("/api/live", headers=guest).json()["admin"]
    assert client.get("/api/me", headers=admin).json()["admin"] and client.get("/api/live", headers=admin).json()["admin"]

    assert client.post(f"/api/rooms/{code}/force-stop").status_code == 401
    assert client.post(f"/api/rooms/{code}/force-stop", headers=guest).status_code == 403
    assert client.post(f"/api/rooms/{code}/force-stop", headers=admin).status_code == 200
    s = play(ps, lambda p, pend: None, until_status=("stopped", "finished", "error"))
    assert s["status"] == "stopped"  # the person still took part: an admin's stop does not ask
    assert client.get("/api/live").json()["rooms"] == []
    assert client.post(f"/api/rooms/{code}/force-stop", headers=admin).status_code == 409  # already ended

    waiting = make_room(client, 1)  # a room still in the lobby ends at once
    assert client.post(f"/api/rooms/{waiting[0].code}/force-stop", headers=admin).status_code == 200
    assert waiting[0].state()["status"] == "stopped"
