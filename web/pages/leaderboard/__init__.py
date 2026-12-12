"""The leaderboard (leaderboard.html): the model tab's lineups and the paper's Table 1 per model over the run dirs
(squid/tools/monitor/compare.py) and the people tab (web/server/humans.py: the arena rooms with a logged-in person in them;
/api/me/human-games: an Owner's own). The people tab also shows how many browsers have visited the site: every page's
login.js posts a random id kept in that browser (POST /api/visit) and GET /api/visitors counts the distinct ids; no
address or account goes with it."""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Query

from web.server.auth import require_account
from web.server.game import GAME_LIST, GAMES, VERSIONS
from web.server.runs import load_compare, registered_pick
from web.server.site import Site, serve_static

from web.server import humans
from web.server.humans import humans_board


VISITS = ("CREATE TABLE IF NOT EXISTS site_visitors (id TEXT PRIMARY KEY, first_at REAL)",)


def mount(app: FastAPI, site: Site) -> None:
    runs, mon_root = site.runs_root, site.monitor_root
    pick = registered_pick(mon_root, runs)  # the registered models' lineups (arena/evaluations.py), under the runs root
    registered = () if pick is None else (pick,)

    @app.get("/api/leaderboard")
    def leaderboard(runs: str = Query("e52_v33/"), csv: bool = Query(False)):
        """The paper's Table 1 per model over the run dirs under the monitor root, ranked by C (squid/tools/monitor/compare.py
        ``leaderboard``; the earlier end-token columns stay in the rows and the CSV)."""
        cmp = load_compare()
        picks = [x for x in runs.split(",") if x.strip()]
        try:
            data = cmp.leaderboard(mon_root, picks)
        except Exception as err:  # noqa: BLE001 - a run being written must not break the page
            raise HTTPException(500, f"leaderboard: {err!r}") from err
        if csv:
            from fastapi.responses import Response
            return Response(cmp.chart_csv(data, "leaderboard").encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": 'attachment; filename="leaderboard.csv"'})
        return data

    @app.get("/api/leaderboard/v33")
    def leaderboard_v33() -> dict:
        """The model tab: the v33 default setup's lineups, one row each (four seats with a model name and an icon kind,
        games, C, Sen, total tokens and the paper's Table 1 columns) ranked by C in one list, and the simulated rule
        agents as lineups of four bots (squid/tools/monitor/compare.py ``v33_board``, ADR 0003). The registered models'
        lineups (the runs root's ``arena.settings.EXPERIMENT``) join once they have their ten games."""
        try:
            return owned(load_compare().v33_board(mon_root, registered))
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    def owned(board: dict) -> dict:
        """The board with each registered model's seat named by its Owner as they are now (the run dirs keep the login
        of the day the games were played): a renamed GitHub login follows, a deleted account reads "탈퇴한 등록자"."""
        owners: dict = {}

        def named(s: dict) -> dict:
            mid = s.get("registered_model")
            if mid is None:
                return s
            if mid not in owners:
                view = site.registered.public(mid)
                owners[mid] = view["owner"] if view else s.get("owner")  # a model this server does not know: as written
            return {**s, "owner": owners[mid]}

        return {**board, "rows": [{**r, "seats": [named(s) for s in r["seats"]]} for r in board["rows"]]}

    @app.get("/api/leaderboard/humans")
    def leaderboard_humans() -> dict:
        """The people tab: every finished arena room with a person in it, one row per game, tagged with its arena game
        (v33 ... v42; the page filters by game), best presence first within a game, and the people ranking by EXP (web/server/humans.py)."""
        try:
            return board()
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    @app.post("/api/visit")
    def visit(body: dict = Body(default={})) -> dict:
        vid = str(body.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9]{16,40}", vid):
            raise HTTPException(422, "id")
        with site.store.lock:
            site.store.execute("INSERT INTO site_visitors (id, first_at) VALUES (?, ?) ON CONFLICT (id) DO NOTHING", (vid, time.time()), VISITS)
        return {"ok": True}

    @app.get("/api/visitors")
    def visitors() -> dict:
        with site.store.lock:
            n = site.store.execute("SELECT COUNT(*) FROM site_visitors", (), VISITS).fetchone()[0]
        return {"visitors": n}

    @app.get("/api/me/human-games")
    def my_human_games(acct: dict = Depends(require_account)) -> dict:
        """The logged-in Owner's own games on the people tab (the same rows and ranks), for the my-records page."""
        try:
            return board(acct["id"])
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    @app.get("/api/me/progress")
    def my_progress(acct: dict = Depends(require_account)) -> dict:
        """The logged-in Owner's EXP and level now (web/server/humans.py ``progress``), for the top bar and the
        my-records page."""
        try:
            return humans.progress(humans.account_exp(runs, load_compare(), acct["id"], VERSIONS,
                                                      {v: g.get("rounds") for v, g in GAMES.items()}))
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"progress: {err!r}") from err

    def board(account: int | None = None) -> dict:
        return humans_board(runs, load_compare(), VERSIONS, {g["version"]: g["ko"] for g in GAME_LIST.values()},
                            {v: g.get("rounds") for v, g in GAMES.items()}, site.accounts.logins, account,
                            site.accounts.names, site.accounts.photos)

    if os.environ.get("WEB5_WARM"):  # the deployed image: compute the v33 board once at start, so no visitor waits for it
        threading.Thread(target=lambda: load_compare().v33_board(mon_root, registered), daemon=True, name="v33-board-warm").start()

    serve_static(app, Path(__file__).parent / "static")
