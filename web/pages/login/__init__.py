"""GitHub login (spec: docs/history/plans/2026-12-02-arena-registered-models.md, 로그인): sign-up and login in one button, no cookies.

The page's button opens ``/api/login/github``; the API makes a ``state`` and sends the browser to GitHub; GitHub returns to
the callback, which trades the code for the GitHub user (numeric id, login, created_at; public profile only), finds or
makes the Owner's account, and sends the browser back to the site (``WEB5_LOGIN_RETURN``, default ``/``) with a new login
token in the address's fragment (``#login=<token>``). The page keeps it and sends it as ``Authorization: Bearer``
(web/shared/login.js; the check itself is web/server/auth.py, the accounts arena/accounts.py).

    GET  /api/login/github             -> 302 to GitHub's authorize page (503 if the OAuth app is not configured)
    GET  /api/login/github/callback    ?code&state -> 302 to WEB5_LOGIN_RETURN#login=<token>; 400 on a wrong state
    GET  /api/login/google             the same with Google (arena/google.py: openid profile, no email)
    GET  /api/login/google/callback
    GET  /api/login/providers          {github, google}: which login buttons the page shows
    POST /api/me/link/{github|google}  -> {url}: the provider's page, whose callback links that login to my account
                                       (arena/accounts.py ``link``) and returns to WEB5_LOGIN_RETURN#linked=<provider>
    POST /api/logout                   the token in the header stops working
    GET  /api/me                       {id, github_id, login, name, admin} of the token's Owner (name: the name it set
                                       on my records, '' if none; admin: WEB5_ADMINS); 401 without a live token
"""

from __future__ import annotations

import os

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse

from arena import github, google
from arena.accounts import shown
from web.server.auth import bearer, is_admin, require_account
from web.server.site import Site


def mount(app: FastAPI, site: Site) -> None:
    @app.get("/api/login/github")
    def start():
        if not github.configured():
            raise HTTPException(503, "GitHub login is not configured on this server")
        return RedirectResponse(github.authorize_url(site.accounts.new_state()), status_code=302)

    @app.get("/api/login/github/callback")
    def done(state: str = "", code: str = ""):
        linking = site.accounts.take_link(state)
        if not site.accounts.take_state(state):
            raise HTTPException(400, "this login link is stale or was not made here; press the login button again")
        if not code:
            raise HTTPException(400, "GitHub sent no code (was the login declined?)")
        try:
            user = github.user_for(code)
        except github.GitHubError as err:
            raise HTTPException(502, str(err)) from err
        if linking is not None:
            site.accounts.link(linking, github=user)
            return RedirectResponse(os.environ.get("WEB5_LOGIN_RETURN", "/") + "#linked=github", status_code=302)
        token = site.accounts.sign_in(user)
        return RedirectResponse(os.environ.get("WEB5_LOGIN_RETURN", "/") + "#login=" + token, status_code=302)

    @app.get("/api/login/providers")
    def providers():
        return {"github": github.configured(), "google": google.configured()}

    @app.get("/api/login/google")
    def start_google():
        if not google.configured():
            raise HTTPException(503, "Google login is not configured on this server")
        return RedirectResponse(google.authorize_url(site.accounts.new_state()), status_code=302)

    @app.get("/api/login/google/callback")
    def done_google(state: str = "", code: str = ""):
        linking = site.accounts.take_link(state)
        if not site.accounts.take_state(state):
            raise HTTPException(400, "this login link is stale or was not made here; press the login button again")
        if not code:
            raise HTTPException(400, "Google sent no code (was the login declined?)")
        try:
            user = google.user_for(code)
        except google.GoogleError as err:
            raise HTTPException(502, str(err)) from err
        if linking is not None:
            site.accounts.link(linking, google=user)
            return RedirectResponse(os.environ.get("WEB5_LOGIN_RETURN", "/") + "#linked=google", status_code=302)
        token = site.accounts.sign_in_google(user)
        return RedirectResponse(os.environ.get("WEB5_LOGIN_RETURN", "/") + "#login=" + token, status_code=302)

    @app.post("/api/me/link/{provider}")
    def link(provider: str, acct: dict = Depends(require_account)):
        """Start linking another login (a GitHub or Google account) to mine: the page goes to ``url``."""
        oauth = {"github": github, "google": google}.get(provider)
        if oauth is None:
            raise HTTPException(404, "no such login")
        if not oauth.configured():
            raise HTTPException(503, f"{provider} login is not configured on this server")
        return {"url": oauth.authorize_url(site.accounts.link_state(acct["id"]))}

    @app.post("/api/logout")
    def logout(request: Request):
        token = bearer(request)
        if token:
            site.accounts.log_out(token)
        return {"ok": True}

    @app.get("/api/me")
    def me(acct: dict = Depends(require_account)):
        return {"id": acct["id"], "github_id": acct["github_id"], "login": acct["login"], "name": acct["name"],
                "provider": "github" if acct["github_id"] is not None else "google",
                "logins": site.accounts.logins_of(acct["id"]),  # every login that lands on this account
                "photo": site.accounts.photos([acct["id"]]).get(acct["id"], ""),
                "admin": is_admin(acct), "held": site.held.view(acct["id"])}  # held tokens (arena/held.py)

    @app.get("/api/me/invite")
    def my_invite(acct: dict = Depends(require_account)):
        """My invite code (arena/invites.py), how many invites paid me and how many wait, the bonus and limit, and the
        friends it brought, each with the name and picture the leaderboard shows (no account id)."""
        friends = site.invites.friends(acct["id"])
        ids = [f["id"] for f in friends]
        logins, names, photos = site.accounts.logins(ids), site.accounts.names(ids), site.accounts.photos(ids)
        return {**site.invites.view(acct["id"]),
                "friends": [{"name": names.get(f["id"]) or shown(logins.get(f["id"])), "photo": photos.get(f["id"], ""),
                             "joined_at": f["claimed_at"], "played": f["played"], "paid": f["paid"]} for f in friends]}

    @app.post("/api/invite/claim")
    def claim_invite(acct: dict = Depends(require_account), body: dict = Body(default={})):
        """A new account says whose invite code brought it (once; the page sends the code it kept from ?invite=)."""
        try:
            site.invites.claim(acct, str(body.get("code") or ""))
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        return {"ok": True}
