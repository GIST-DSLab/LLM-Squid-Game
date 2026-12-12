"""The Google OAuth client the arena also signs people in with ("Google로 로그인"). Its values come from the environment
only:

    WEB5_GOOGLE_CLIENT_ID, WEB5_GOOGLE_CLIENT_SECRET   the OAuth client (a web application in Google Cloud)
    WEB5_GOOGLE_REDIRECT_URI                           this server's callback, as registered with the client (default
                                                       http://localhost:8600/api/login/google/callback)

The scopes are ``openid profile``: Google's stable account id (``sub``) and the profile name. No email is asked for or
kept. A Google account plays like a GitHub one (held tokens, EXP, the leaderboard, a name and a picture) but cannot
register a model or ask for evaluations (arena/limits.py), and earns no invite bonus (arena/invites.py): those check a
GitHub account's age, which Google does not tell.
"""

from __future__ import annotations

import os
from urllib.parse import urlencode

import httpx

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"
TIMEOUT = 15.0


class GoogleError(Exception):
    """Google refused the code or did not answer."""


def configured() -> bool:
    return bool(os.environ.get("WEB5_GOOGLE_CLIENT_ID") and os.environ.get("WEB5_GOOGLE_CLIENT_SECRET"))


def redirect_uri() -> str:
    return os.environ.get("WEB5_GOOGLE_REDIRECT_URI", "http://localhost:8600/api/login/google/callback")


def authorize_url(state: str) -> str:
    return AUTHORIZE + "?" + urlencode({"client_id": os.environ["WEB5_GOOGLE_CLIENT_ID"], "redirect_uri": redirect_uri(),
                                       "response_type": "code", "scope": "openid profile", "state": state,
                                       "prompt": "select_account"})


def user_for(code: str) -> dict:
    """The Google account that granted ``code``: ``{google_sub, name}`` (``name``: the profile name, '' if none)."""
    try:
        r = httpx.post(TOKEN, data={"client_id": os.environ["WEB5_GOOGLE_CLIENT_ID"],
                                    "client_secret": os.environ["WEB5_GOOGLE_CLIENT_SECRET"], "code": code,
                                    "redirect_uri": redirect_uri(), "grant_type": "authorization_code"}, timeout=TIMEOUT)
        access = r.json().get("access_token") if r.status_code == 200 else None
        if not access:
            raise GoogleError("Google did not accept the code")
        u = httpx.get(USERINFO, headers={"Authorization": f"Bearer {access}"}, timeout=TIMEOUT)
        if u.status_code != 200:
            raise GoogleError(f"Google user lookup failed ({u.status_code})")
        body = u.json()
    except httpx.HTTPError as err:
        raise GoogleError(f"Google did not answer ({type(err).__name__})") from err
    if not body.get("sub"):
        raise GoogleError("Google sent no account id")
    return {"google_sub": str(body["sub"]), "name": str(body.get("name") or "")}
