"""Owner accounts and their login tokens, kept in the web store's database (tables made on first use).

An account is keyed by the GitHub numeric id; the login is refreshed at every sign-in, so a renamed GitHub account stays
the same Owner. A login token is a random opaque string handed to the page once; only its SHA-256 is stored. It lasts
``TOKEN_DAYS`` by the app's clock, and logging out deletes it. A login ``state`` is single use and lasts ``STATE_S``.
"""

from __future__ import annotations

import hashlib
import secrets
from typing import Callable

TOKEN_DAYS = 30
DELETED = "탈퇴한 등록자"  # the name a deleted account's games and leaderboard rows go by
STATE_S = 600  # from pressing the button to GitHub's callback

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, github_id INTEGER UNIQUE, "
    "github_login TEXT, github_created_at REAL, joined_at REAL, deleted INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS login_tokens (token_hash TEXT PRIMARY KEY, account_id INTEGER, issued_at REAL)",
    "CREATE TABLE IF NOT EXISTS login_states (state TEXT PRIMARY KEY, created_at REAL)",
)


def shown(login: str | None) -> str:
    """How an Owner is named on the leaderboard's two tabs: their GitHub login now, or ``DELETED`` once the account is
    deleted (it has no login any more)."""
    return login or DELETED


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

    def account(self, token: str) -> dict | None:
        """The account a live login token belongs to: ``{id, github_id, login, github_created_at, joined_at}``."""
        with self.store.lock:
            row = self._exec("SELECT a.id, a.github_id, a.github_login, a.github_created_at, a.joined_at, t.issued_at "
                             "FROM login_tokens t JOIN accounts a ON a.id = t.account_id "
                             "WHERE t.token_hash = ? AND a.deleted = 0", (_hash(token),)).fetchone()
        if not row or row[5] < self.clock() - TOKEN_DAYS * 86400:
            return None
        return {"id": row[0], "github_id": row[1], "login": row[2], "github_created_at": row[3], "joined_at": row[4]}

    def logins(self, ids) -> dict[int, str]:
        """The current GitHub login of each account id (the people tab names a logged-in person's game by it)."""
        ids = [int(i) for i in ids]
        if not ids:
            return {}
        with self.store.lock:
            rows = self._exec(f"SELECT id, github_login FROM accounts WHERE id IN ({', '.join('?' * len(ids))})",
                              tuple(ids)).fetchall()
        return {r[0]: r[1] for r in rows}

    def delete(self, account_id: int) -> None:
        """Delete an account: its login tokens and its GitHub id, login and creation time go; the row stays (``deleted``)
        so the games and leaderboard rows that point at it keep pointing at "탈퇴한 등록자" (``DELETED``). Signing in again
        with the same GitHub account makes a new account."""
        with self.store.lock:
            self._exec("DELETE FROM login_tokens WHERE account_id = ?", (account_id,))
            self._exec("UPDATE accounts SET github_id = NULL, github_login = NULL, github_created_at = NULL, deleted = 1 "
                       "WHERE id = ?", (account_id,))

    def log_out(self, token: str) -> None:
        with self.store.lock:
            self._exec("DELETE FROM login_tokens WHERE token_hash = ?", (_hash(token),))
