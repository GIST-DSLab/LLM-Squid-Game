"""What a page folder (web/pages/<page>) gets from the app, and the one way a page serves its files.

Every page has ``mount(app, site)``: it adds its API routes, then ``serve_static(app, <its static dir>)`` puts its files at
the site root next to the shared ones (web/shared), as GitHub Pages lays them out too.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from fastapi import FastAPI
from fastapi.responses import FileResponse

from .store import Store


@dataclass
class Site:
    store: Store
    runs_root: Path  # the arena rooms' live run dirs
    monitor_root: Path  # what the game-log viewer and the leaderboard read
    export_root: Path  # where a room's export goes
    client_settings: bool = False  # tests only: a client may set the server's own room settings (seed, clocks)
    public: bool = False  # the deployed server (WEB5_PUBLIC=1): pages show less (the arena's own switches: engine.py)
    clock: Callable[[], float] = time.time  # now, in epoch seconds: login expiry, request limits, account age (tests set it)
    accounts: object = field(default=None)  # arena.accounts.Accounts over this store and clock (made by make_app)
    registered: object = field(default=None)  # arena.registered.RegisteredModels over this store and clock (make_app)
    evaluations: object = field(default=None)  # arena.evaluations.Queue: evaluation requests and their worker (make_app)
    held: object = field(default=None)  # arena.held.HeldTokens: a logged-in person's held tokens (make_app)
    invites: object = field(default=None)  # arena.invites.Invites: invite codes and their bonuses (make_app)
    trials: object = field(default=None)  # arena.trial.Trials: games started without a login, per address (make_app)
    usage: object = field(default=None)  # arena.usage.Usage: the model calls' tokens by day and the plans' limits (make_app)
    leagues: object = field(default=None)  # arena.leagues.Leagues: the leagues an admin made and who joined them (make_app)


def serve_static(app: FastAPI, static: Path) -> None:
    """Every file under ``static`` at the site root (GET and HEAD: a link to a missing page hides, web/shared/site-lang.js);
    ``index.html`` also at ``/``."""
    def serve(path: Path):
        return lambda: FileResponse(path)

    for p in sorted(static.rglob("*")):
        if p.is_file():
            rel = p.relative_to(static).as_posix()
            for url in ("/" + rel, "/") if rel == "index.html" else ("/" + rel,):
                app.add_api_route(url, serve(p), methods=["GET", "HEAD"], include_in_schema=False)
