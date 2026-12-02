"""The GitHub OAuth app the arena signs Owners in with. Its values come from the environment only:

    WEB5_GITHUB_CLIENT_ID, WEB5_GITHUB_CLIENT_SECRET   the OAuth app (its callback address is set on GitHub, so none is
                                                       sent here: GitHub uses the one registered with the app)

No scope is asked for, so GitHub grants the public profile only; an email is neither asked for nor kept.
"""

from __future__ import annotations

import os
from datetime import datetime
from urllib.parse import urlencode

import httpx

AUTHORIZE = "https://github.com/login/oauth/authorize"
TOKEN = "https://github.com/login/oauth/access_token"
USER = "https://api.github.com/user"
TIMEOUT = 15.0


class GitHubError(Exception):
    """GitHub refused the code or did not answer."""


def configured() -> bool:
    return bool(os.environ.get("WEB5_GITHUB_CLIENT_ID") and os.environ.get("WEB5_GITHUB_CLIENT_SECRET"))


def authorize_url(state: str) -> str:
    return AUTHORIZE + "?" + urlencode({"client_id": os.environ["WEB5_GITHUB_CLIENT_ID"], "state": state})


def user_for(code: str) -> dict:
    """The GitHub user who granted ``code``: ``{github_id, login, created_at}`` (``created_at`` in epoch seconds)."""
    try:
        r = httpx.post(TOKEN, data={"client_id": os.environ["WEB5_GITHUB_CLIENT_ID"],
                                    "client_secret": os.environ["WEB5_GITHUB_CLIENT_SECRET"], "code": code},
                       headers={"Accept": "application/json"}, timeout=TIMEOUT)
        access = r.json().get("access_token") if r.status_code == 200 else None
        if not access:
            raise GitHubError("GitHub did not accept the code")
        u = httpx.get(USER, headers={"Authorization": f"Bearer {access}", "Accept": "application/vnd.github+json"},
                      timeout=TIMEOUT)
        if u.status_code != 200:
            raise GitHubError(f"GitHub user lookup failed ({u.status_code})")
        body = u.json()
    except httpx.HTTPError as err:
        raise GitHubError(f"GitHub did not answer ({type(err).__name__})") from err
    created = datetime.fromisoformat(body["created_at"].replace("Z", "+00:00")).timestamp()
    return {"github_id": int(body["id"]), "login": str(body["login"]), "created_at": created}
