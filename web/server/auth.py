"""Who is asking: the login check every page shares. A logged-in page sends ``Authorization: Bearer <login token>`` (the
token the login callback put in the page address's fragment; no cookies, since the pages and the API differ in origin).

    account(request)          the Owner's account (arena.accounts.Accounts.account) or None
    require_account(request)  the same, or 401
    is_admin(acct)            whether the account is one of the site's admins (WEB5_ADMINS: GitHub numeric ids,
                              comma-separated; 12-04 researcher: an admin force-stops any arena room)
    require_admin(request)    the admin's account, or 401 / 403
"""

from __future__ import annotations

import os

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


def is_admin(acct: dict | None) -> bool:
    ids = {x.strip() for x in os.environ.get("WEB5_ADMINS", "").split(",") if x.strip()}  # read each call (tests set it)
    return bool(acct) and str(acct.get("github_id")) in ids


def require_admin(request: Request) -> dict:
    acct = require_account(request)
    if not is_admin(acct):
        raise HTTPException(403, "admins only")
    return acct
