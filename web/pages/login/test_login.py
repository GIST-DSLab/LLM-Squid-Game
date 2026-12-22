"""GitHub login through the HTTP API, with GitHub itself faked by intercepting httpx (no network)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from web.testing import RETURN, callback, login, start_login


def me(client, owner: dict):
    return client.get("/api/me", headers=owner)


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
    raw = token["Authorization"].removeprefix("Bearer ")
    assert raw and raw.encode() not in store.path.read_bytes()
    clock.advance(29 * 86400)
    assert me(client, token).status_code == 200
    clock.advance(2 * 86400)
    assert me(client, token).status_code == 401
    assert me(client, login(client, github, id=5, login="kim")).status_code == 200  # logging in again gives a new one


def test_a_logged_out_token_is_refused(client, github):
    token, other = login(client, github, id=6, login="lee"), login(client, github, id=6, login="lee")
    assert client.post("/api/logout", headers=token).status_code == 200
    assert me(client, token).status_code == 401
    assert me(client, other).status_code == 200  # the same Owner's other browser stays logged in
    assert client.get("/api/me").status_code == 401 and me(client, {"Authorization": "Bearer not-a-token"}).status_code == 401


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
        assert 0 < html.find('src="config.js') < html.find('src="login.js'), page.name  # login.js calls the API as it loads


def test_google_login_makes_an_account_that_plays_but_registers_no_model(client, monkeypatch):
    """arena/google.py: the button shows once the client is set up; the round trip asks for openid profile only, makes
    one account per Google id (named after the profile, login ``g-...``, no GitHub id) and hands the page a token. That
    account may set its name and picture, but registering a model and asking for an evaluation are GitHub-only."""
    from arena import google

    assert client.get("/api/login/providers").json()["google"] is False
    assert client.get("/api/login/google", follow_redirects=False).status_code == 503
    monkeypatch.setenv("WEB5_GOOGLE_CLIENT_ID", "google-id-not-real")
    monkeypatch.setenv("WEB5_GOOGLE_CLIENT_SECRET", "google-secret-not-real")
    monkeypatch.setenv("WEB5_LOGIN_RETURN", RETURN)
    monkeypatch.setattr(google, "user_for", lambda code: {"google_sub": "1170" + code, "name": "Ann Kim"})
    assert client.get("/api/login/providers").json()["google"] is True

    def sign_in(code: str) -> dict:
        r = client.get("/api/login/google", follow_redirects=False)
        q = parse_qs(urlparse(r.headers["location"]).query)
        assert r.status_code == 302 and q["scope"] == ["openid profile"] and "email" not in q["scope"][0]
        back = client.get("/api/login/google/callback", params={"code": code, "state": q["state"][0]}, follow_redirects=False)
        assert back.status_code == 302 and back.headers["location"].startswith(RETURN + "#login=")
        return {"Authorization": "Bearer " + back.headers["location"].removeprefix(RETURN + "#login=")}

    ann = sign_in("42")
    mine = me(client, ann).json()
    assert (mine["provider"], mine["github_id"], mine["name"]) == ("google", None, "Ann Kim") and mine["login"].startswith("g-")
    assert me(client, sign_in("42")).json()["id"] == mine["id"]  # the same Google account: the same Owner
    assert me(client, sign_in("43")).json()["id"] != mine["id"]
    assert client.post("/api/me/name", json={"name": "Ann"}, headers=ann).status_code == 200
    assert client.post("/api/registered-models", json={}, headers=ann).status_code == 403
    limits = client.get("/api/mine", headers=ann).json()["limits"]
    assert all("GitHub" in v["why"] for v in limits.values())


def test_one_person_links_a_second_github_and_a_google_login_to_one_account(client, github, monkeypatch):
    """arena/accounts.py ``link``: logged in, I connect another login; its account (made earlier or now) is merged into
    mine: signing in with it lands on my account, its old tokens follow, and /api/me lists every login."""
    from arena import google

    ann = login(client, github, "ann")
    ann_id = me(client, ann).json()["id"]
    alt = login(client, github, "ann-alt")  # the second GitHub account was used on its own before
    assert client.post("/api/me/name", json={"name": "Alt"}, headers=alt).status_code == 200

    def link(provider: str, code: str):
        r = client.post(f"/api/me/link/{provider}", headers=ann)
        assert r.status_code == 200, r.text
        state = parse_qs(urlparse(r.json()["url"]).query)["state"][0]
        back = client.get(f"/api/login/{provider}/callback", params={"code": code, "state": state}, follow_redirects=False)
        assert back.status_code == 302 and back.headers["location"] == RETURN + "#linked=" + provider
        return back

    assert client.post("/api/me/link/github").status_code == 401
    link("github", github.grant({"id": 1000 + sum(map(ord, "ann-alt")), "login": "ann-alt"}))
    assert me(client, alt).json()["id"] == ann_id  # the old login's token now lands here
    assert me(client, login(client, github, "ann-alt")).json()["id"] == ann_id
    assert me(client, ann).json()["name"] == "Alt"  # I had set none: the other login's name fills it in
    monkeypatch.setenv("WEB5_GOOGLE_CLIENT_ID", "google-id-not-real")
    monkeypatch.setenv("WEB5_GOOGLE_CLIENT_SECRET", "google-secret-not-real")
    monkeypatch.setattr(google, "user_for", lambda code: {"google_sub": "g-" + code, "name": "Ann G"})
    link("google", "77")
    r = client.get("/api/login/google", follow_redirects=False)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    back = client.get("/api/login/google/callback", params={"code": "77", "state": state}, follow_redirects=False)
    g = {"Authorization": "Bearer " + back.headers["location"].removeprefix(RETURN + "#login=")}
    mine = me(client, g).json()
    assert mine["id"] == ann_id and mine["provider"] == "github"
    assert mine["logins"] == [{"provider": "github", "login": "ann"}, {"provider": "github", "login": "ann-alt"},
                              {"provider": "google"}]


def test_a_google_account_that_links_github_may_register_models(client, github, monkeypatch):
    from arena import google

    monkeypatch.setenv("WEB5_GOOGLE_CLIENT_ID", "google-id-not-real")
    monkeypatch.setenv("WEB5_GOOGLE_CLIENT_SECRET", "google-secret-not-real")
    monkeypatch.setenv("WEB5_LOGIN_RETURN", RETURN)
    monkeypatch.setattr(google, "user_for", lambda code: {"google_sub": "g-" + code, "name": "Bo"})
    r = client.get("/api/login/google", follow_redirects=False)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    back = client.get("/api/login/google/callback", params={"code": "5", "state": state}, follow_redirects=False)
    bo = {"Authorization": "Bearer " + back.headers["location"].removeprefix(RETURN + "#login=")}
    assert client.post("/api/registered-models", json={}, headers=bo).status_code == 403
    url = client.post("/api/me/link/github", headers=bo).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    client.get("/api/login/github/callback", params={"code": github.grant({"id": 4321, "login": "bo-gh"}), "state": state},
               follow_redirects=False)
    assert me(client, bo).json()["github_id"] == 4321
    assert client.post("/api/registered-models", json={}, headers=bo).status_code != 403
