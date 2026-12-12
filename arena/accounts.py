"""Owner accounts and their login tokens, kept in the web store's database (tables made on first use).

An account is keyed by the GitHub numeric id, or for one made with Google login (arena/google.py) by Google's account
id in ``account_google``: such an account has no GitHub id, login or creation time; its login is ``g-`` and a short hash
of the Google id, and its shown name starts as the Google profile name. Otherwise, the login is refreshed at every sign-in, so a renamed GitHub account stays
the same Owner. A login token is a random opaque string handed to the page once; only its SHA-256 is stored. It lasts
``TOKEN_DAYS`` by the app's clock, and logging out deletes it. A login ``state`` is single use and lasts ``STATE_S``.

An Owner may set the name the site shows instead of the GitHub login (the top bar, my records, the
leaderboard and the game records), kept in its own table ``account_names`` so an older database needs no new column;
no row (or an empty name) shows the login. Likewise a picture (``account_photos``): a small JPEG the page makes, kept as
its data URL and shown in the status window and on the people ranking; no row shows the player mascot.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from typing import Callable

TOKEN_DAYS = 30
DELETED = "탈퇴한 등록자"  # the name a deleted account's games and leaderboard rows go by
STATE_S = 600  # from pressing the button to GitHub's callback
NAME_MAX = 40  # a shown name's length
PHOTO_PREFIX = "data:image/jpeg;base64,"  # the only picture taken: the page's 160 px JPEG, as a data URL
PHOTO_MAX = 60_000  # a picture's data URL length (a 160 px JPEG is about 10,000)

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, github_id INTEGER UNIQUE, "
    "github_login TEXT, github_created_at REAL, joined_at REAL, deleted INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS login_tokens (token_hash TEXT PRIMARY KEY, account_id INTEGER, issued_at REAL)",
    "CREATE TABLE IF NOT EXISTS login_states (state TEXT PRIMARY KEY, created_at REAL)",
    "CREATE TABLE IF NOT EXISTS account_names (account_id INTEGER PRIMARY KEY, name TEXT)",
    "CREATE TABLE IF NOT EXISTS account_photos (account_id INTEGER PRIMARY KEY, photo TEXT)",
    "CREATE TABLE IF NOT EXISTS account_google (google_sub TEXT PRIMARY KEY, account_id INTEGER)",
)
SHOWN = "COALESCE(NULLIF(n.name, ''), a.github_login)"  # a query's shown name of accounts ``a`` LEFT JOIN account_names ``n``
NAMED = "LEFT JOIN account_names n ON n.account_id = a.id"


def shown(login: str | None) -> str:
    """How an Owner is named on the leaderboard's two tabs: the name they set or their GitHub login now (``SHOWN``), or
    ``DELETED`` once the account is deleted (it has no login any more)."""
    return login or DELETED


def clean_name(name) -> str:
    """A name an Owner asks to be shown: one line, at most ``NAME_MAX`` characters ('' = show the login); raises
    ValueError otherwise."""
    name = " ".join(str(name or "").split())
    if len(name) > NAME_MAX:
        raise ValueError(f"이름은 {NAME_MAX}자까지입니다")
    if any(not ch.isprintable() for ch in name):
        raise ValueError("이름에 쓸 수 없는 글자가 있습니다")
    return name


def clean_photo(photo) -> str:
    """A picture an Owner sets: '' (back to the mascot) or a JPEG data URL of at most ``PHOTO_MAX`` characters; raises
    ValueError otherwise."""
    photo = str(photo or "")
    if photo and (not photo.startswith(PHOTO_PREFIX) or len(photo) > PHOTO_MAX
                  or not re.fullmatch(r"[A-Za-z0-9+/=]+", photo[len(PHOTO_PREFIX):])):
        raise ValueError("사진은 JPEG로 60KB 아래여야 합니다")
    return photo


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, store, clock: Callable[[], float]):
        """``store``: web.server.store.Store (its lock and ``execute``); ``clock``: now, in epoch seconds."""
        self.store, self.clock = store, clock

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, SCHEMA)

    def new_state(self) -> str:
        state = secrets.token_urlsafe(24)
        with self.store.lock:
            self._exec("DELETE FROM login_states WHERE created_at < ?", (self.clock() - STATE_S,))
            self._exec("INSERT INTO login_states (state, created_at) VALUES (?, ?)", (state, self.clock()))
        return state

    def take_state(self, state: str) -> bool:
        """True once for a state this server made in the last ``STATE_S`` seconds."""
        with self.store.lock:
            row = self._exec("SELECT created_at FROM login_states WHERE state = ?", (state,)).fetchone()
            self._exec("DELETE FROM login_states WHERE state = ?", (state,))
        return bool(row) and row[0] >= self.clock() - STATE_S

    def sign_in(self, user: dict) -> str:
        """Find or make the account of ``user`` (github.user_for), refresh its login, and issue a new login token."""
        now = self.clock()
        token = secrets.token_urlsafe(32)
        with self.store.lock:
            self._exec("INSERT INTO accounts (github_id, github_login, github_created_at, joined_at) VALUES (?, ?, ?, ?) "
                       "ON CONFLICT (github_id) DO UPDATE SET github_login = excluded.github_login",
                       (user["github_id"], user["login"], user["created_at"], now))
            account_id = self._exec("SELECT id FROM accounts WHERE github_id = ?", (user["github_id"],)).fetchone()[0]
            self._exec("INSERT INTO login_tokens (token_hash, account_id, issued_at) VALUES (?, ?, ?)",
                       (_hash(token), account_id, now))
        return token

    def sign_in_google(self, user: dict) -> str:
        """Find or make the account of ``user`` (google.user_for) and issue a new login token."""
        now = self.clock()
        token = secrets.token_urlsafe(32)
        with self.store.lock:
            row = self._exec("SELECT account_id FROM account_google WHERE google_sub = ?", (user["google_sub"],)).fetchone()
            if row:
                account_id = row[0]
            else:
                login = "g-" + hashlib.sha256(user["google_sub"].encode()).hexdigest()[:8]
                self._exec("INSERT INTO accounts (github_id, github_login, github_created_at, joined_at) VALUES (NULL, ?, NULL, ?)",
                           (login, now))
                account_id = self._exec("SELECT MAX(id) FROM accounts WHERE github_login = ? AND github_id IS NULL",
                                        (login,)).fetchone()[0]
                self._exec("INSERT INTO account_google (google_sub, account_id) VALUES (?, ?)", (user["google_sub"], account_id))
                try:
                    name = clean_name(user.get("name"))
                except ValueError:
                    name = ""
                if name:
                    self._exec("INSERT INTO account_names (account_id, name) VALUES (?, ?)", (account_id, name))
            self._exec("INSERT INTO login_tokens (token_hash, account_id, issued_at) VALUES (?, ?, ?)",
                       (_hash(token), account_id, now))
        return token

    def account(self, token: str) -> dict | None:
        """The account a live login token belongs to: ``{id, github_id, login, name, github_created_at, joined_at}``
        (``name``: the name it set, '' if none)."""
        with self.store.lock:
            row = self._exec("SELECT a.id, a.github_id, a.github_login, a.github_created_at, a.joined_at, t.issued_at, "
                             f"COALESCE(n.name, '') FROM login_tokens t JOIN accounts a ON a.id = t.account_id {NAMED} "
                             "WHERE t.token_hash = ? AND a.deleted = 0", (_hash(token),)).fetchone()
        if not row or row[5] < self.clock() - TOKEN_DAYS * 86400:
            return None
        return {"id": row[0], "github_id": row[1], "login": row[2], "name": row[6], "github_created_at": row[3],
                "joined_at": row[4]}

    def set_name(self, account_id: int, name) -> str:
        """Set the name the site shows for the account ('' = its GitHub login again); returns the cleaned name."""
        name = clean_name(name)
        with self.store.lock:
            self._exec("INSERT INTO account_names (account_id, name) VALUES (?, ?) "
                       "ON CONFLICT (account_id) DO UPDATE SET name = excluded.name", (account_id, name))
        return name

    def set_photo(self, account_id: int, photo) -> str:
        """Set the account's picture ('' = none); returns it as kept."""
        photo = clean_photo(photo)
        with self.store.lock:
            if photo:
                self._exec("INSERT INTO account_photos (account_id, photo) VALUES (?, ?) "
                           "ON CONFLICT (account_id) DO UPDATE SET photo = excluded.photo", (account_id, photo))
            else:
                self._exec("DELETE FROM account_photos WHERE account_id = ?", (account_id,))
        return photo

    def photos(self, ids) -> dict[int, str]:
        """The picture of each account id that set one (data URLs), for /api/me and the people tab."""
        ids = [int(i) for i in ids]
        if not ids:
            return {}
        with self.store.lock:
            rows = self._exec(f"SELECT account_id, photo FROM account_photos WHERE account_id IN "
                              f"({', '.join('?' * len(ids))})", tuple(ids)).fetchall()
        return {r[0]: r[1] for r in rows}

    def logins(self, ids) -> dict[int, str]:
        """The current GitHub login of each account id (the people tab names a logged-in person's game by it)."""
        ids = [int(i) for i in ids]
        if not ids:
            return {}
        with self.store.lock:
            rows = self._exec(f"SELECT id, github_login FROM accounts WHERE id IN ({', '.join('?' * len(ids))})",
                              tuple(ids)).fetchall()
        return {r[0]: r[1] for r in rows}

    def names(self, ids) -> dict[int, str]:
        """The name each account id set (only those that set one), for the people tab beside ``logins``."""
        ids = [int(i) for i in ids]
        if not ids:
            return {}
        with self.store.lock:
            rows = self._exec(f"SELECT account_id, name FROM account_names WHERE name != '' AND account_id IN "
                              f"({', '.join('?' * len(ids))})", tuple(ids)).fetchall()
        return {r[0]: r[1] for r in rows}

    def delete(self, account_id: int) -> None:
        """Delete an account: its login tokens and its GitHub id, login and creation time go; the row stays (``deleted``)
        so the games and leaderboard rows that point at it keep pointing at "탈퇴한 등록자" (``DELETED``). Signing in again
        with the same GitHub account makes a new account."""
        with self.store.lock:
            self._exec("DELETE FROM login_tokens WHERE account_id = ?", (account_id,))
            self._exec("DELETE FROM account_names WHERE account_id = ?", (account_id,))
            self._exec("DELETE FROM account_photos WHERE account_id = ?", (account_id,))
            self._exec("DELETE FROM account_google WHERE account_id = ?", (account_id,))
            self._exec("UPDATE accounts SET github_id = NULL, github_login = NULL, github_created_at = NULL, deleted = 1 "
                       "WHERE id = ?", (account_id,))

    def log_out(self, token: str) -> None:
        with self.store.lock:
            self._exec("DELETE FROM login_tokens WHERE token_hash = ?", (_hash(token),))
