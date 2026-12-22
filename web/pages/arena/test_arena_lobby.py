"""The lobby's room handling: an optional password (memory only), the open-rooms list with a lock
flag, the host sending a person out of the waiting room, and the freed seat taken by the next person."""

from __future__ import annotations

PLAN = [{"who": "me"}, {"who": "human"}, {"who": "human"}, {"who": "bot"}]


def make(client, password=""):
    r = client.post("/api/rooms", json={"host_name": "host", "settings": {"plan": PLAN, "rounds": 1}, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_password_guards_the_room_and_the_list_says_so(client):
    host = make(client, password="sesame")
    code = host["code"]
    row = next(x for x in client.get("/api/rooms").json() if x["code"] == code)
    assert row["locked"] and row["open"] and row["host"] == "host" and row["game"]
    assert client.post(f"/api/rooms/{code}/join", json={"name": "ann"}).status_code == 403
    assert client.post(f"/api/rooms/{code}/join", json={"name": "ann", "password": "nope"}).status_code == 403
    assert client.post(f"/api/rooms/{code}/join", json={"name": "ann", "password": "sesame"}).status_code == 200
    assert "sesame" not in str(client.get(f"/api/rooms/{code}/state", params={"token": host["token"]}).json())


def test_a_room_without_a_password_is_open_to_anyone(client):
    code = make(client)["code"]
    row = next(x for x in client.get("/api/rooms").json() if x["code"] == code)
    assert not row["locked"]
    assert client.post(f"/api/rooms/{code}/join", json={"name": "ann"}).status_code == 200


def test_the_host_sends_a_person_out_and_the_seat_opens_again(client):
    host = make(client)
    code = host["code"]
    ann = client.post(f"/api/rooms/{code}/join", json={"name": "ann"}).json()
    bob = client.post(f"/api/rooms/{code}/join", json={"name": "bob"}).json()
    # only the host, and never the host itself
    assert client.post(f"/api/rooms/{code}/kick", params={"token": bob["token"]}, json={"agent": ann["agent"]}).status_code == 403
    assert client.post(f"/api/rooms/{code}/kick", params={"token": host["token"]}, json={"agent": host["agent"]}).status_code == 409
    assert client.post(f"/api/rooms/{code}/kick", params={"token": host["token"]}, json={"agent": ann["agent"]}).status_code == 200
    assert client.get(f"/api/rooms/{code}/state", params={"token": ann["token"]}).json() == {"kicked": True, "code": code}
    cy = client.post(f"/api/rooms/{code}/join", json={"name": "cy"}).json()
    assert cy["agent"] == ann["agent"]  # the freed seat, not bob's
    assert client.post(f"/api/rooms/{code}/join", json={"name": "dee"}).status_code == 409  # full again


def test_the_host_changes_the_open_room_without_moving_anyone_who_joined(client):
    """The room opens as soon as the host adds a person's seat; until the start the host may still change it. A change
    keeps every person who joined in a person's seat and the host in its own, and only the host may make it."""
    host = make(client)
    code = host["code"]
    ann = client.post(f"/api/rooms/{code}/join", json={"name": "ann"}).json()
    state = lambda: client.get(f"/api/rooms/{code}/state", params={"token": host["token"]}).json()
    change = lambda token, plan, **kw: client.post(f"/api/rooms/{code}/settings", params={"token": token},
                                                  json={"settings": {"plan": plan, "rounds": 1}, **kw})
    # one person's seat fewer (the free one) and a password: taken
    fewer = [{"who": "me"}, {"who": "human"}, {"who": "bot"}, {"who": "bot"}]
    assert change(host["token"], fewer, password="sesame").status_code == 200
    assert [x["who"] for x in state()["settings"]["plan"]] == ["me", "human", "bot", "bot"]
    assert client.post(f"/api/rooms/{code}/join", json={"name": "bob", "password": "sesame"}).status_code == 409  # no seat left
    # the seat ann holds cannot become an agent's, the host's seat cannot move, and nobody else changes the room
    assert change(host["token"], [{"who": "me"}, {"who": "bot"}, {"who": "human"}, {"who": "bot"}]).status_code == 409
    assert change(host["token"], [{"who": "human"}, {"who": "human"}, {"who": "me"}, {"who": "bot"}]).status_code == 409
    assert change(ann["token"], PLAN).status_code == 403
    client.post(f"/api/rooms/{code}/start", params={"token": host["token"]})
    assert change(host["token"], PLAN).status_code == 409  # started: the room is what it is


def test_the_host_leaving_the_waiting_room_closes_it(client):
    """The page closes a waiting room when its host leaves: the room leaves the open list and nobody joins or starts it."""
    host = make(client)
    code = host["code"]
    ann = client.post(f"/api/rooms/{code}/join", json={"name": "ann"}).json()
    assert client.post(f"/api/rooms/{code}/stop", params={"token": ann["token"]}).status_code == 409  # only the host
    assert client.post(f"/api/rooms/{code}/stop", params={"token": host["token"]}).status_code == 200
    row = next(x for x in client.get("/api/rooms").json() if x["code"] == code)
    assert row["status"] == "stopped" and not row["open"]
    assert client.get(f"/api/rooms/{code}/state", params={"token": ann["token"]}).json()["status"] == "stopped"
    assert client.post(f"/api/rooms/{code}/join", json={"name": "bob"}).status_code == 409
    assert client.post(f"/api/rooms/{code}/start", params={"token": host["token"]}).status_code == 409


def test_the_people_in_the_waiting_room_chat_with_each_other(client):
    """The waiting room has a chat for its people: each reads every message with who wrote it; nobody outside the room
    writes; it closes when the session starts."""
    host = make(client)
    code = host["code"]
    ann = client.post(f"/api/rooms/{code}/join", json={"name": "ann"}).json()
    say = lambda token, text: client.post(f"/api/rooms/{code}/chat", params={"token": token}, json={"text": text})
    assert say(host["token"], "  hi   all ").status_code == 200 and say(ann["token"], "x" * 500).status_code == 200
    assert say(ann["token"], "   ").status_code == 409 and say("nope", "hi").status_code in (403, 404)
    chat = client.get(f"/api/rooms/{code}/state", params={"token": ann["token"]}).json()["chat"]
    assert [(m["name"], m["text"]) for m in chat] == [("host", "hi all"), ("ann", "x" * 300)]
    client.post(f"/api/rooms/{code}/start", params={"token": host["token"]})
    assert say(ann["token"], "late").status_code == 409


def test_a_page_is_checked_with_the_server_each_time(client):
    """Its scripts and styles carry a version (?v=); a page kept by the browser would go on naming the old ones."""
    assert client.get("/arena.html").headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/arena.js").headers
