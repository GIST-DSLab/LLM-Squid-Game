"""The questions and requests page (web/pages/qna): anyone sends a message; the public list holds only the ones an admin
marked shown, with no account; the admins see every message and show, hide, answer and delete them."""

from __future__ import annotations

from web.pages import qna
from web.testing import login


def admin(client, github, monkeypatch) -> dict:
    monkeypatch.setenv("WEB5_ADMINS", "777")
    return login(client, github, "boss", id=777)


def send(client, message="When is the next update?", name=None, **kw):
    body = {"message": message} if name is None else {"message": message, "name": name}
    return client.post("/api/qna", json=body, **kw)


def public(client) -> list[dict]:
    r = client.get("/api/qna")
    assert r.status_code == 200, r.text
    return r.json()["questions"]


def test_a_message_is_received_and_kept_with_the_senders_account(client, github, monkeypatch):
    ann = login(client, github, "ann")
    r = send(client, "  Can I play in English?  ", "Ann  K.", headers=ann)
    assert r.status_code == 200 and isinstance(r.json()["id"], int)
    assert send(client, "No login needed?").status_code == 200
    rows = client.get("/api/qna/all", headers=admin(client, github, monkeypatch)).json()["questions"]
    assert [(q["message"], q["name"], q["shown"], q["answer"]) for q in rows] == [
        ("No login needed?", "", False, ""), ("Can I play in English?", "Ann K.", False, "")]  # newest first
    me = client.get("/api/me", headers=ann).json()
    assert rows[1]["account"] == me["id"] and rows[0]["account"] is None


def test_empty_overlong_and_malformed_messages_are_refused(client):
    for body in ({}, {"message": ""}, {"message": "   \n "}, {"message": 7}, {"message": "hi", "name": 3}):
        assert client.post("/api/qna", json=body).status_code == 422, body
    assert send(client, "x" * (qna.MESSAGE_MAX + 1)).status_code == 422
    assert send(client, "ok", "n" * (qna.NAME_MAX + 1)).status_code == 422
    assert send(client, "x" * qna.MESSAGE_MAX, "n" * qna.NAME_MAX).status_code == 200


def test_one_address_sends_a_few_an_hour(client, clock):
    for i in range(qna.PER_HOUR):
        assert send(client, f"m{i}").status_code == 200
    r = send(client, "one more")
    assert r.status_code == 429 and "\n" in r.json()["detail"]  # both languages
    assert send(client, "elsewhere", headers={"x-forwarded-for": "203.0.113.9"}).status_code == 200  # another address
    clock.advance(qna.HOUR_S)
    assert send(client, "an hour on").status_code == 200


def test_an_unshown_message_is_never_public(client, github, monkeypatch):
    qid = send(client, "secret-ish request", "Bo").json()["id"]
    assert public(client) == []
    boss = admin(client, github, monkeypatch)
    for who in ({}, login(client, github, "ann")):  # nobody else reaches the full list either
        assert client.get("/api/qna/all", headers=who).status_code in (401, 403)
    r = client.post(f"/api/qna/{qid}", json={"shown": True, "answer": "  Thanks, noted.  "}, headers=boss)
    assert r.status_code == 200 and r.json()["shown"] and r.json()["answer"] == "Thanks, noted."
    [q] = public(client)
    assert (q["id"], q["message"], q["name"], q["answer"]) == (qid, "secret-ish request", "Bo", "Thanks, noted.")
    assert q["answered_at"] is not None and "account" not in q and "shown" not in q
    assert client.post(f"/api/qna/{qid}", json={"shown": False}, headers=boss).json()["answer"] == "Thanks, noted."
    assert public(client) == []


def test_the_shown_list_is_newest_first(client, github, monkeypatch, clock):
    boss = admin(client, github, monkeypatch)
    ids = []
    for i in range(3):
        ids.append(send(client, f"q{i}").json()["id"])
        clock.advance(60)
    for qid in ids:
        client.post(f"/api/qna/{qid}", json={"shown": True}, headers=boss)
    assert [q["message"] for q in public(client)] == ["q2", "q1", "q0"]


def test_an_admin_answers_and_deletes_and_nobody_else_can(client, github, monkeypatch):
    qid = send(client, "Please add a dark mode").json()["id"]
    boss = admin(client, github, monkeypatch)
    ann = login(client, github, "ann")
    for who, status in (({}, 401), (ann, 403)):
        assert client.post(f"/api/qna/{qid}", json={"shown": True}, headers=who).status_code == status
        assert client.post(f"/api/qna/{qid}", json={"answer": "x"}, headers=who).status_code == status
        assert client.delete(f"/api/qna/{qid}", headers=who).status_code == status
    assert public(client) == [] and client.get("/api/qna/all", headers=boss).json()["questions"][0]["answer"] == ""

    assert client.post(f"/api/qna/{qid}", json={"answer": "a" * (qna.ANSWER_MAX + 1)}, headers=boss).status_code == 422
    assert client.post(f"/api/qna/{qid}", json={"shown": "yes"}, headers=boss).status_code == 422
    q = client.post(f"/api/qna/{qid}", json={"answer": "Soon."}, headers=boss).json()
    assert q["answer"] == "Soon." and q["answered_at"] is not None and not q["shown"]
    q = client.post(f"/api/qna/{qid}", json={"answer": ""}, headers=boss).json()  # an empty answer removes it
    assert q["answer"] == "" and q["answered_at"] is None
    assert client.post("/api/qna/99999", json={"shown": True}, headers=boss).status_code == 404

    assert client.delete(f"/api/qna/{qid}", headers=boss).json() == {"deleted": True}
    assert client.get("/api/qna/all", headers=boss).json()["questions"] == []
    assert client.delete(f"/api/qna/{qid}", headers=boss).status_code == 404


def test_the_page_has_the_top_bar_and_writes_messages_as_text(client):
    r = client.get("/qna.html")
    assert r.status_code == 200 and 'data-langs="ko en"' in r.text
    assert 'class="topbar"' in r.text and 'src="login.js' in r.text and 'src="config.js' in r.text
    assert 'href="qna.html"' in client.get("/").text  # linked from the home page's top bar
    js = client.get("/qna.js").text
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js
