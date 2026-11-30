"""The lobby's room handling (11-30 researcher): an optional password (memory only), the open-rooms list with a lock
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
