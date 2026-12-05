"""Playing without logging in (spec docs/history/plans/2026-12-05-arena-people-progression.md, 결정 11): an address may
start ``settings.TRIAL_PER_WINDOW`` games without a login within ``settings.TRIAL_WINDOW_S``. Only a hash of the address
is kept, and only for the window. Table made on first use in the web store's database.
"""

from __future__ import annotations

import hashlib
from typing import Callable, Iterable

from . import settings

SCHEMA = ("CREATE TABLE IF NOT EXISTS trial_games (address TEXT, at REAL)",)


def _hash(address: str) -> str:
    return hashlib.sha256(address.encode()).hexdigest()


class Trials:
    def __init__(self, store, clock: Callable[[], float]):
        """``store``: web.server.store.Store; ``clock``: now, in epoch seconds."""
        self.store, self.clock = store, clock

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, SCHEMA)

    def left(self, address: str) -> int:
        """Games *address* may still start without a login in the window."""
        with self.store.lock:
            self._exec("DELETE FROM trial_games WHERE at < ?", (self.clock() - settings.TRIAL_WINDOW_S,))
            used = self._exec("SELECT COUNT(*) FROM trial_games WHERE address = ?", (_hash(address),)).fetchone()[0]
        return max(0, settings.TRIAL_PER_WINDOW - used)

    def record(self, addresses: Iterable[str]) -> None:
        """A game started with these anonymous people's addresses (one row each)."""
        with self.store.lock:
            for a in addresses:
                self._exec("INSERT INTO trial_games (address, at) VALUES (?, ?)", (_hash(a), self.clock()))
