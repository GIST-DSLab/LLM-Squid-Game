"""Invites (spec docs/history/plans/2026-12-05-arena-people-progression.md, 결정 10): every account has an invite code; an
account new to the arena (joined within ``settings.INVITE_CLAIM_S``) whose GitHub account is at least
``settings.ACCOUNT_AGE_S`` old may say once whose code brought it. When it then finishes a game logged in, it gets
``settings.INVITE_BONUS`` held tokens, and so does the account that invited it, for at most ``settings.INVITE_LIMIT``
invites. Tables made on first use in the web store's database.
"""

from __future__ import annotations

import secrets
import string
from typing import Callable

from . import settings

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS invite_codes (account_id INTEGER PRIMARY KEY, code TEXT UNIQUE)",
    "CREATE TABLE IF NOT EXISTS invites (invitee_id INTEGER PRIMARY KEY, inviter_id INTEGER, claimed_at REAL, "
    "rewarded_at REAL, inviter_paid INTEGER NOT NULL DEFAULT 0)",
)
ALPHABET = string.ascii_uppercase + string.digits


class Invites:
    def __init__(self, store, clock: Callable[[], float], held):
        """``store``: web.server.store.Store; ``clock``: now, in epoch seconds; ``held``: arena.held.HeldTokens."""
        self.store, self.clock, self.held = store, clock, held

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, SCHEMA)

    def code(self, account: int) -> str:
        """The account's invite code (made on first ask)."""
        with self.store.lock:
            row = self._exec("SELECT code FROM invite_codes WHERE account_id = ?", (account,)).fetchone()
            while row is None:
                code = "".join(secrets.choice(ALPHABET) for _ in range(8))
                if not self._exec("SELECT 1 FROM invite_codes WHERE code = ?", (code,)).fetchone():
                    self._exec("INSERT INTO invite_codes (account_id, code) VALUES (?, ?)", (account, code))
                    row = (code,)
        return row[0]

    def view(self, account: int) -> dict:
        """What my-records shows: my code, how many invites paid me and how many wait for the invited person's first
        game, the bonus and the limit."""
        code = self.code(account)
        with self.store.lock:
            paid = self._exec("SELECT COUNT(*) FROM invites WHERE inviter_id = ? AND inviter_paid = 1", (account,)).fetchone()[0]
            waiting = self._exec("SELECT COUNT(*) FROM invites WHERE inviter_id = ? AND rewarded_at IS NULL",
                                 (account,)).fetchone()[0]
        return {"code": code, "paid": paid, "waiting": waiting, "bonus": settings.INVITE_BONUS, "limit": settings.INVITE_LIMIT}

    def friends(self, account: int) -> list[dict]:
        """The people my code brought, oldest first: ``{id, claimed_at, played, paid}`` (``played``: finished a first game
        logged in; ``paid``: that paid me, i.e. within the limit)."""
        with self.store.lock:
            rows = self._exec("SELECT invitee_id, claimed_at, rewarded_at, inviter_paid FROM invites WHERE inviter_id = ? "
                              "ORDER BY claimed_at", (account,)).fetchall()
        return [{"id": r[0], "claimed_at": r[1], "played": r[2] is not None, "paid": bool(r[3])} for r in rows]

    def claim(self, acct: dict, code: str) -> None:
        """*acct* (web.server.auth's account) says *code*'s account invited it; ValueError (a fixed Korean reason) if it
        may not."""
        now = self.clock()
        if now - (acct.get("joined_at") or 0) > settings.INVITE_CLAIM_S:
            raise ValueError("초대는 가입한 지 하루 안에만 받을 수 있습니다")
        if (acct.get("github_created_at") or now) > now - settings.ACCOUNT_AGE_S:
            raise ValueError(f"GitHub 계정을 만든 지 {settings.ACCOUNT_AGE_S / 86400:g}일이 지나야 초대 보상을 받을 수 있습니다")
        with self.store.lock:
            row = self._exec("SELECT account_id FROM invite_codes WHERE code = ?", (str(code or "").strip().upper(),)).fetchone()
            if row is None:
                raise ValueError("없는 초대 코드입니다")
            if row[0] == acct["id"]:
                raise ValueError("내 초대 코드는 쓸 수 없습니다")
            if self._exec("SELECT 1 FROM invites WHERE invitee_id = ?", (acct["id"],)).fetchone():
                raise ValueError("이미 초대를 받았습니다")
            self._exec("INSERT INTO invites (invitee_id, inviter_id, claimed_at) VALUES (?, ?, ?)", (acct["id"], row[0], now))

    def finished(self, accounts: list[int]) -> None:
        """These accounts just finished a game logged in: pay each one's waiting invite, the inviter within its limit."""
        for a in accounts:
            with self.store.lock:
                row = self._exec("SELECT inviter_id FROM invites WHERE invitee_id = ? AND rewarded_at IS NULL", (a,)).fetchone()
                if row is None:
                    continue
                inviter = row[0]
                paid = self._exec("SELECT COUNT(*) FROM invites WHERE inviter_id = ? AND inviter_paid = 1",
                                  (inviter,)).fetchone()[0]
                pay_inviter = paid < settings.INVITE_LIMIT
                self._exec("UPDATE invites SET rewarded_at = ?, inviter_paid = ? WHERE invitee_id = ?",
                           (self.clock(), int(pay_inviter), a))
            self.held.grant(a, settings.INVITE_BONUS)
            if pay_inviter:
                self.held.grant(inviter, settings.INVITE_BONUS)
