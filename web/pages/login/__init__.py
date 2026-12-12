"""GitHub login (spec: docs/history/plans/2026-12-02-arena-registered-models.md, 로그인): sign-up and login in one button, no cookies.

The page's button opens ``/api/login/github``; the API makes a ``state`` and sends the browser to GitHub; GitHub returns to
the callback, which trades the code for the GitHub user (numeric id, login, created_at; public profile only), finds or
makes the Owner's account, and sends the browser back to the site (``WEB5_LOGIN_RETURN``, default ``/``) with a new login
token in the address's fragment (``#login=<token>``). The page keeps it and sends it as ``Authorization: Bearer``
(web/shared/login.js; the check itself is web/server/auth.py, the accounts arena/accounts.py).

    GET  /api/login/github             -> 302 to GitHub's authorize page (503 if the OAuth app is not configured)
    GET  /api/login/github/callback    ?code&state -> 302 to WEB5_LOGIN_RETURN#login=<token>; 400 on a wrong state
    POST /api/logout                   the token in the header stops working
    GET  /api/me                       {id, github_id, login, name, admin} of the token's Owner (name: the name it set
                                       on my records, '' if none; admin: WEB5_ADMINS); 401 without a live token
"""

from __future__ import annotations

import os

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse

from arena import github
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
        if not site.accounts.take_state(state):
            raise HTTPException(400, "this login link is stale or was not made here; press the login button again")
        if not code:
            raise HTTPException(400, "GitHub sent no code (was the login declined?)")
        try:
            user = github.user_for(code)
        except github.GitHubError as err:
            raise HTTPException(502, str(err)) from err
        token = site.accounts.sign_in(user)
        return RedirectResponse(os.environ.get("WEB5_LOGIN_RETURN", "/") + "#login=" + token, status_code=302)

    @app.post("/api/logout")
    def logout(request: Request):
        token = bearer(request)
        if token:
            site.accounts.log_out(token)
        return {"ok": True}

    @app.get("/api/me")
    def me(acct: dict = Depends(require_account)):
        return {"id": acct["id"], "github_id": acct["github_id"], "login": acct["login"], "name": acct["name"],
                "photo": site.accounts.photos([acct["id"]]).get(acct["id"], ""),
                "admin": is_admin(acct), "held": site.held.view(acct["id"])}  # held tokens (arena/held.py)

    @app.get("/api/me/invite")
    def my_invite(acct: dict = Depends(require_account)):
        """My invite code (arena/invites.py), how many invites paid me and how many wait, the bonus and limit."""
        return site.invites.view(acct["id"])

    @app.post("/api/invite/claim")
    def claim_invite(acct: dict = Depends(require_account), body: dict = Body(default={})):
        """A new account says whose invite code brought it (once; the page sends the code it kept from ?invite=)."""
        try:
            site.invites.claim(acct, str(body.get("code") or ""))
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        return {"ok": True}
