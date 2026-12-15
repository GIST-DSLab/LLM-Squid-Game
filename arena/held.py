"""A logged-in person's held tokens (spec docs/history/plans/2026-12-05-arena-people-progression.md, ADR 0004): the tokens
a game is started with, kept in the web store's database (tables made on first use).

An account first seen gets ``settings.HELD_START``. Below ``settings.HELD_CAP`` the balance refills by
``settings.HELD_REFILL_PER_H`` an hour, a token at a time (counted lazily whenever it is read); at or above the cap it does not grow. A game
takes its seat's start from each logged-in person when it starts (``enter``: all of them or none) and opens one entry per
person; the entry is ``settle``d when the game ends by its play (finished, or a person stopped it) and ``refund``ed when
the server ended it (an engine error, an admin's stop, or the server going down: ``refund_open`` at start-up). Tokens a
game leaves a person never come back here.
"""

from __future__ import annotations

from typing import Callable

from . import settings

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS held_tokens (account_id INTEGER PRIMARY KEY, balance INTEGER, as_of REAL)",
    "CREATE TABLE IF NOT EXISTS held_entries (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER, room TEXT, "
    "amount INTEGER, at REAL, state TEXT)",
)


class NotEnough(ValueError):
    """A person's held tokens are below what the game takes."""


class HeldTokens:
    def __init__(self, store, clock: Callable[[], float], entry_min: int):
        """``store``: web.server.store.Store (its lock and ``execute``); ``clock``: now, in epoch seconds; ``entry_min``:
        what a person needs to hold to sit down, the largest seat start of the arena's game (its seats are drawn when the
        game starts)."""
        self.store, self.clock, self.entry_min = store, clock, entry_min

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, SCHEMA)

    def _now(self, account: int) -> tuple[int, float]:
        """The balance as of now and the time the next refill counts from (callers hold store.lock; writes the refill)."""
        now = self.clock()
        row = self._exec("SELECT balance, as_of FROM held_tokens WHERE account_id = ?", (account,)).fetchone()
        if row is None:
            self._exec("INSERT INTO held_tokens (account_id, balance, as_of) VALUES (?, ?, ?)",
                       (account, settings.HELD_START, now))
            return settings.HELD_START, now
        bal, as_of = row
        if bal >= settings.HELD_CAP:
            return bal, now
        gain = int((now - as_of) * settings.HELD_REFILL_PER_H / 3600)
        if gain:
            bal = min(settings.HELD_CAP, bal + gain)
            as_of = now if bal == settings.HELD_CAP else as_of + gain * 3600 / settings.HELD_REFILL_PER_H
            self._exec("UPDATE held_tokens SET balance = ?, as_of = ? WHERE account_id = ?", (bal, as_of, account))
        return bal, as_of

    def balance(self, account: int) -> int:
        with self.store.lock:
            return self._now(account)[0]

    def view(self, account: int) -> dict:
        """What a page shows: the balance, the cap, the refill an hour, what sitting down takes, and when the refill
        reaches the cap (None at or above it)."""
        with self.store.lock:
            bal, as_of = self._now(account)
        full = as_of + (settings.HELD_CAP - bal) * 3600 / settings.HELD_REFILL_PER_H
        return {"balance": bal, "cap": settings.HELD_CAP, "per_hour": settings.HELD_REFILL_PER_H,
                "entry_min": self.entry_min, "full_at": None if bal >= settings.HELD_CAP else full}

    def enter(self, room: str, takes: dict[int, int]) -> dict[int, int]:
        """Take *takes* (account -> its seat's start) for the game in *room*, all or none, and open an entry each. Returns
        each account's balance before; raises NotEnough (nothing taken) if any account has less than it takes."""
        with self.store.lock:
            before = {a: self._now(a) for a in takes}
            short = [a for a, amount in takes.items() if before[a][0] < amount]
            if short:
                raise NotEnough(short)
            for a, amount in takes.items():
                bal, as_of = before[a]
                as_of = self.clock() if bal >= settings.HELD_CAP else as_of  # the refill starts once below the cap
                self._exec("UPDATE held_tokens SET balance = ?, as_of = ? WHERE account_id = ?", (bal - amount, as_of, a))
                self._exec("INSERT INTO held_entries (account_id, room, amount, at, state) VALUES (?, ?, ?, ?, 'open')",
                           (a, room, amount, self.clock()))
        return {a: b for a, (b, _) in before.items()}

    def games(self, account: int) -> int:
        """How many games *account* sat down in, the ones the server gave back left out (the room maker's seat start
        takes its turn from this count: web/pages/arena RoomSettings.deal)."""
        with self.store.lock:
            return self._exec("SELECT COUNT(*) FROM held_entries WHERE account_id = ? AND state != 'refunded'",
                              (account,)).fetchone()[0]

    def settle(self, room: str) -> list[int]:
        """The game in *room* ended by its play: its open entries stay taken. Returns the accounts it settled."""
        with self.store.lock:
            rows = self._exec("SELECT account_id FROM held_entries WHERE room = ? AND state = 'open'", (room,)).fetchall()
            self._exec("UPDATE held_entries SET state = 'settled' WHERE room = ? AND state = 'open'", (room,))
        return [a for (a,) in rows]

    def grant(self, account: int, amount: int) -> int:
        """Add *amount* (an invite's bonus), past the cap if it goes there; returns the balance."""
        with self.store.lock:
            bal, as_of = self._now(account)
            bal += amount
            self._exec("UPDATE held_tokens SET balance = ?, as_of = ? WHERE account_id = ?",
                       (bal, self.clock() if bal >= settings.HELD_CAP else as_of, account))
        return bal

    def refund(self, room: str | None = None) -> int:
        """The server ended the game in *room* (None: every game still open, as at start-up, when no game is running):
        give its open entries back. Returns how many."""
        with self.store.lock:
            where, params = ("room = ? AND state = 'open'", (room,)) if room is not None else ("state = 'open'", ())
            rows = self._exec(f"SELECT id, account_id, amount FROM held_entries WHERE {where}", params).fetchall()
            for eid, a, amount in rows:
                bal, as_of = self._now(a)
                self._exec("UPDATE held_tokens SET balance = ?, as_of = ? WHERE account_id = ?", (bal + amount, as_of, a))
                self._exec("UPDATE held_entries SET state = 'refunded' WHERE id = ?", (eid,))
        return len(rows)

    def refund_open(self) -> int:
        """At start-up: every entry still open belongs to a game the server went down in."""
        return self.refund(None)

