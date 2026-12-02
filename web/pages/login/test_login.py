"""GitHub login through the HTTP API, with GitHub itself faked by intercepting httpx (no network)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import httpx
import pytest

RETURN = "https://pages.example/site/"


class FakeGitHub:
    """Stands in for ``httpx.post`` (code -> access token) and ``httpx.get`` (the token's user); records each request."""

    def __init__(self):
        self.codes: dict[str, dict] = {}  # code -> the user GitHub returns for it
        self.requests: list[dict] = []

    def grant(self, user: dict) -> str:
        code = f"code-{len(self.codes)}"
        self.codes[code] = {"created_at": "2020-01-01T00:00:00Z", "email": "someone@example.com", **user}
        return code

    def post(self, url, data=None, json=None, headers=None, timeout=None):
        self.requests.append({"url": url, "data": data, "json": json, "headers": headers})
        req = httpx.Request("POST", url)
        assert url == "https://github.com/login/oauth/access_token"
        code = (data or json or {})["code"]
        if code not in self.codes:
            return httpx.Response(200, json={"error": "bad_verification_code"}, request=req)
        return httpx.Response(200, json={"access_token": f"gho-{code}", "token_type": "bearer", "scope": ""}, request=req)

    def get(self, url, params=None, headers=None, timeout=None):
        self.requests.append({"url": url, "headers": headers})
        req = httpx.Request("GET", url)
        assert url == "https://api.github.com/user"
        code = headers["Authorization"].removeprefix("Bearer gho-")
        return httpx.Response(200, json=self.codes[code], request=req)


@pytest.fixture
def github(monkeypatch):
    gh = FakeGitHub()
    monkeypatch.setattr(httpx, "post", gh.post)
    monkeypatch.setattr(httpx, "get", gh.get)
    monkeypatch.setenv("WEB5_GITHUB_CLIENT_ID", "client-id-not-real")
    monkeypatch.setenv("WEB5_GITHUB_CLIENT_SECRET", "client-secret-not-real")
    monkeypatch.setenv("WEB5_LOGIN_RETURN", RETURN)
    return gh


def start_login(client) -> str:
    """Press "GitHub로 로그인": the API sends the browser to GitHub's authorize page; returns the ``state`` it carries."""
    r = client.get("/api/login/github", follow_redirects=False)
    assert r.status_code in (302, 303, 307), r.text
    loc = urlparse(r.headers["location"])
    assert f"{loc.scheme}://{loc.netloc}{loc.path}" == "https://github.com/login/oauth/authorize"
    return parse_qs(loc.query)["state"][0]


def callback(client, code: str, state: str):
    return client.get("/api/login/github/callback", params={"code": code, "state": state}, follow_redirects=False)


def login(client, github, **user) -> str:
    """The whole round trip; returns the login token the page finds in its address's fragment."""
    state = start_login(client)
    r = callback(client, github.grant(user), state)
    assert r.status_code in (302, 303, 307), r.text
    loc = r.headers["location"]
    assert loc.startswith(RETURN + "#login="), loc
    return loc.removeprefix(RETURN + "#login=")


def me(client, token: str):
    return client.get("/api/me", headers={"Authorization": f"Bearer {token}"})


def test_the_callback_hands_the_page_a_token_that_says_who_i_am(client, github):
    token = login(client, github, id=4242, login="octo")
    r = me(client, token)
    assert r.status_code == 200, r.text
    assert r.json()["github_id"] == 4242 and r.json()["login"] == "octo"


def test_a_callback_whose_state_this_server_did_not_make_is_refused(client, github):
    start_login(client)
    r = callback(client, github.grant({"id": 7, "login": "mallory"}), "made-up-state")
    assert r.status_code == 400 and "#login=" not in r.headers.get("location", "")
    state = start_login(client)
    assert callback(client, github.grant({"id": 7, "login": "mallory"}), state).status_code == 302
    assert callback(client, github.grant({"id": 7, "login": "mallory"}), state).status_code == 400  # used once only


def test_a_renamed_github_account_is_the_same_owner_with_its_new_login(client, github):
    first = me(client, login(client, github, id=99, login="old-name")).json()
    second = me(client, login(client, github, id=99, login="new-name")).json()
    assert second["id"] == first["id"] and second["login"] == "new-name"
    other = me(client, login(client, github, id=100, login="old-name")).json()
    assert other["id"] != first["id"]


def test_the_server_keeps_only_a_hash_of_the_token_and_it_lasts_thirty_days(client, github, clock, store):
    token = login(client, github, id=5, login="kim")
    assert token and token.encode() not in store.path.read_bytes()
    clock.advance(29 * 86400)
    assert me(client, token).status_code == 200
    clock.advance(2 * 86400)
    assert me(client, token).status_code == 401
    assert me(client, login(client, github, id=5, login="kim")).status_code == 200  # logging in again gives a new one


def test_a_logged_out_token_is_refused(client, github):
    token, other = login(client, github, id=6, login="lee"), login(client, github, id=6, login="lee")
    assert client.post("/api/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert me(client, token).status_code == 401
    assert me(client, other).status_code == 200  # the same Owner's other browser stays logged in
    assert client.get("/api/me").status_code == 401 and me(client, "not-a-token").status_code == 401


def test_no_email_is_asked_for_or_kept(client, github, store):
    r = client.get("/api/login/github", follow_redirects=False)
    query = parse_qs(urlparse(r.headers["location"]).query)
    assert query.get("scope", [""]) == [""] and "email" not in r.headers["location"]  # the public profile only
    token = login(client, github, id=8, login="park")  # GitHub's user answer carries an email; it is dropped
    assert "someone@example.com" not in me(client, token).text
    assert b"someone@example.com" not in store.path.read_bytes()
    assert {q["url"] for q in github.requests} == {"https://github.com/login/oauth/access_token", "https://api.github.com/user"}


def test_without_the_oauth_app_the_button_says_so(client, github, monkeypatch):
    monkeypatch.delenv("WEB5_GITHUB_CLIENT_ID")
    assert client.get("/api/login/github", follow_redirects=False).status_code == 503


def test_every_page_has_the_login_button_in_its_top_bar(client):
    from web.server.app import PAGES

    js = client.get("/login.js")
    assert js.status_code == 200 and "/api/login/github" in js.text and "/api/logout" in js.text and "/api/me" in js.text
    for page in sorted(PAGES.glob("*/static/*.html")):
        html = page.read_text()
        if 'http-equiv="refresh"' in html:
            continue  # a redirect
        assert 'src="login.js' in html and 'src="config.js' in html, page.name
