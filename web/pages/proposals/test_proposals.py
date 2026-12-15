"""The game proposals page (web/pages/proposals): anyone sends a proposal and it is on the public list at once, with no
account; a logged-in account likes one once; the list goes most liked first; the admins hide and delete."""

from __future__ import annotations

from web.pages import proposals
from web.testing import login


def admin(client, github, monkeypatch) -> dict:
    monkeypatch.setenv("WEB5_ADMINS", "777")
    return login(client, github, "boss", id=777)


def send(client, title="Bridge crossing", message="Four seats cross a bridge that holds two.", **kw):
    extra = {k: kw.pop(k) for k in ("name", "link") if k in kw}
    return client.post("/api/proposals", json={"title": title, "message": message, **extra}, **kw)


def listed(client, **kw) -> list[dict]:
    r = client.get("/api/proposals", **kw)
    assert r.status_code == 200, r.text
    return r.json()["proposals"]


def like(client, pid, who, liked=True):
    return client.post(f"/api/proposals/{pid}/like", json={"liked": liked}, headers=who)


def test_a_proposal_is_public_at_once_and_keeps_the_senders_account_from_the_public(client, github, monkeypatch):
    ann = login(client, github, "ann")
    pid = send(client, "  Bridge   crossing ", "  Two at a time.\nOne lamp.  ", name="Ann  K.", link="https://example.com/bridge",
               headers=ann).json()["id"]
    assert send(client, "No login").status_code == 200
    [p] = [p for p in listed(client) if p["id"] == pid]
    assert (p["title"], p["message"], p["name"], p["link"]) == ("Bridge crossing", "Two at a time.\nOne lamp.", "Ann K.",
                                                               "https://example.com/bridge")
    assert (p["likes"], p["liked"]) == (0, False) and "account" not in p and "shown" not in p
    assert all("account" not in q for q in listed(client, headers=ann))  # not to another account, not to the sender
    rows = {q["title"]: q for q in listed(client, headers=admin(client, github, monkeypatch))}
    me = client.get("/api/me", headers=ann).json()
    assert rows["Bridge crossing"]["account"] == me["id"] and rows["No login"]["account"] is None


def test_empty_overlong_and_malformed_proposals_are_refused(client):
    ok = {"title": "t", "message": "m"}
    for body in ({}, {"title": "t"}, {"message": "m"}, {"title": "  ", "message": "m"}, {"title": "t", "message": " \n"},
                 {**ok, "title": 7}, {**ok, "name": 3}, {**ok, "link": ["https://example.com"]},
                 {**ok, "title": "x" * (proposals.TITLE_MAX + 1)}, {**ok, "message": "x" * (proposals.MESSAGE_MAX + 1)},
                 {**ok, "name": "n" * (proposals.NAME_MAX + 1)}, {**ok, "link": "https://e.com/" + "x" * proposals.LINK_MAX}):
        r = client.post("/api/proposals", json=body)
        assert r.status_code == 422 and listed(client) == [], body
    full = {"title": "x" * proposals.TITLE_MAX, "message": "x" * proposals.MESSAGE_MAX, "name": "n" * proposals.NAME_MAX}
    assert client.post("/api/proposals", json=full).status_code == 200


def test_a_link_is_one_http_address(client):
    for link in ("javascript:alert(1)", "data:text/html,x", "example.com", "ftp://example.com/x", "https://a.com https://b.com",
                 "https://"):
        assert send(client, link=link).status_code == 422, link
    assert listed(client) == []
    for link in ("https://example.com/a?b=c#d", "http://example.com", "  https://example.com  ", ""):
        assert send(client, link=link).status_code == 200, link
    assert sorted(p["link"] for p in listed(client)) == ["", "http://example.com", "https://example.com", "https://example.com/a?b=c#d"]


def test_one_address_sends_a_few_an_hour(client, clock):
    for i in range(proposals.PER_HOUR):
        assert send(client, f"p{i}").status_code == 200
    r = send(client, "one more")
    assert r.status_code == 429 and "\n" in r.json()["detail"]  # both languages
    assert send(client, "elsewhere", headers={"x-forwarded-for": "203.0.113.9"}).status_code == 200  # another address
    clock.advance(proposals.HOUR_S)
    assert send(client, "an hour on").status_code == 200


def test_an_account_likes_a_proposal_once_and_takes_it_back(client, github):
    pid = send(client).json()["id"]
    ann, bo = login(client, github, "ann"), login(client, github, "bo")
    assert like(client, pid, {}).status_code == 401 and listed(client)[0]["likes"] == 0  # no like without a login
    assert like(client, pid, ann).json() == {"likes": 1, "liked": True}
    assert like(client, pid, ann).json() == {"likes": 1, "liked": True}  # a second like changes nothing
    assert like(client, pid, bo).json() == {"likes": 2, "liked": True}
    assert [(p["likes"], p["liked"]) for p in listed(client, headers=ann)] == [(2, True)]
    assert [(p["likes"], p["liked"]) for p in listed(client)] == [(2, False)]  # the count is public, whose it is is not
    assert like(client, pid, ann, liked=False).json() == {"likes": 1, "liked": False}
    assert like(client, pid, ann, liked=False).json() == {"likes": 1, "liked": False}
    assert [(p["likes"], p["liked"]) for p in listed(client, headers=bo)] == [(1, True)]
    assert client.post(f"/api/proposals/{pid}/like", json={"liked": "yes"}, headers=ann).status_code == 422
    assert client.post(f"/api/proposals/{pid}/like", json={}, headers=ann).status_code == 422
    assert like(client, 99999, ann).status_code == 404


def test_the_list_goes_most_liked_first_then_newest(client, github, clock):
    ids = {}
    for title in ("old", "mid", "new"):
        ids[title] = send(client, title).json()["id"]
        clock.advance(60)
    assert [p["title"] for p in listed(client)] == ["new", "mid", "old"]
    ann, bo = login(client, github, "ann"), login(client, github, "bo")
    like(client, ids["old"], ann), like(client, ids["old"], bo), like(client, ids["mid"], ann)
    assert [(p["title"], p["likes"]) for p in listed(client)] == [("old", 2), ("mid", 1), ("new", 0)]
    like(client, ids["new"], ann)
    assert [p["title"] for p in listed(client)] == ["old", "new", "mid"]  # as many likes: the newer first


def test_a_hidden_proposal_is_on_no_list_but_an_admins_and_takes_no_like(client, github, monkeypatch):
    pid = send(client, "spam").json()["id"]
    keep = send(client, "kept").json()["id"]
    ann, boss = login(client, github, "ann"), admin(client, github, monkeypatch)
    like(client, pid, ann)
    for who, status in (({}, 401), (ann, 403)):
        assert client.post(f"/api/proposals/{pid}", json={"shown": False}, headers=who).status_code == status
        assert client.delete(f"/api/proposals/{pid}", headers=who).status_code == status
    assert client.post(f"/api/proposals/{pid}", json={}, headers=boss).status_code == 422
    assert client.post(f"/api/proposals/{pid}", json={"shown": 0}, headers=boss).status_code == 422
    assert client.post("/api/proposals/99999", json={"shown": False}, headers=boss).status_code == 404

    r = client.post(f"/api/proposals/{pid}", json={"shown": False}, headers=boss)
    assert r.status_code == 200 and r.json()["shown"] is False and r.json()["likes"] == 1
    assert [p["id"] for p in listed(client)] == [keep] == [p["id"] for p in listed(client, headers=ann)]
    assert like(client, pid, ann, liked=False).status_code == 404 and like(client, pid, boss).status_code == 404
    assert {p["id"]: (p["shown"], p["likes"]) for p in listed(client, headers=boss)} == {pid: (False, 1), keep: (True, 0)}
    assert client.post(f"/api/proposals/{pid}", json={"shown": True}, headers=boss).json()["shown"] is True
    assert {p["id"]: p["likes"] for p in listed(client)} == {pid: 1, keep: 0}  # shown again, its like still counted


def test_an_admin_deletes_a_proposal_with_its_likes(client, github, monkeypatch):
    pid = send(client).json()["id"]
    ann, boss = login(client, github, "ann"), admin(client, github, monkeypatch)
    like(client, pid, ann)
    assert client.delete(f"/api/proposals/{pid}", headers=boss).json() == {"deleted": True}
    assert listed(client, headers=boss) == [] and client.delete(f"/api/proposals/{pid}", headers=boss).status_code == 404
    with client.app_state.site.store.lock:
        left = client.app_state.site.store.execute("SELECT COUNT(*) FROM proposal_likes", (), proposals.SCHEMA).fetchone()[0]
    assert left == 0


def test_the_page_has_the_top_bar_writes_text_as_text_and_the_game_types_page_links_it(client):
    r = client.get("/propose.html")
    assert r.status_code == 200 and 'data-langs="ko en"' in r.text
    assert 'class="topbar"' in r.text and 'src="login.js' in r.text and 'src="config.js' in r.text
    js = client.get("/propose.js").text
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js
    assert 'href="propose.html"' in client.get("/minigames.html").text
