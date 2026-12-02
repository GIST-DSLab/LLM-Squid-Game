"""Who is asking: the login check every page shares. A logged-in page sends ``Authorization: Bearer <login token>`` (the
token the login callback put in the page address's fragment; no cookies, since the pages and the API differ in origin).

    account(request)          the Owner's account (arena.accounts.Accounts.account) or None
    require_account(request)  the same, or 401
"""

from __future__ import annotations

from fastapi import HTTPException, Request


def bearer(request: Request) -> str:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def account(request: Request) -> dict | None:
    token = bearer(request)
    return request.app.state.site.accounts.account(token) if token else None


def require_account(request: Request) -> dict:
    acct = account(request)
    if acct is None:
        raise HTTPException(401, "log in with GitHub first")
    return acct
