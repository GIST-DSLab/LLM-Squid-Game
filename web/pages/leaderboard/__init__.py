"""The leaderboard (leaderboard.html): the model tab's lineups and the paper's Table 1 per model over the run dirs
(tools/monitor/compare.py) and the people tab (humans.py: the arena rooms with a logged-in person in them;
/api/me/human-games: an Owner's own)."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query

from arena.settings import EXPERIMENT
from web.server.auth import require_account
from web.server.game import GAME_LIST, GAMES, VERSIONS
from web.server.runs import load_compare, run_rel
from web.server.site import Site, serve_static

from .humans import humans_board


def mount(app: FastAPI, site: Site) -> None:
    runs, mon_root = site.runs_root, site.monitor_root
    live = run_rel(mon_root, runs)  # the registered models' lineups (arena/evaluations.py) live under the runs root
    registered = () if live is None else (("" if live == "." else live + "/") + EXPERIMENT + "/",)

    @app.get("/api/leaderboard")
    def leaderboard(runs: str = Query("e52_v33/"), csv: bool = Query(False)):
        """The paper's Table 1 per model over the run dirs under the monitor root, ranked by C (tools/monitor/compare.py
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
        agents as lineups of four bots (tools/monitor/compare.py ``v33_board``, ADR 0003). The registered models'
        lineups (the runs root's ``arena.settings.EXPERIMENT``) join once they have their ten games."""
        try:
            return load_compare().v33_board(mon_root, registered)
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    @app.get("/api/leaderboard/humans")
    def leaderboard_humans() -> dict:
        """The people tab: every finished arena room with a person in it, one row per game, tagged with its arena game
        (v33 ... v42; the page filters by game), best presence first within a game (humans.py)."""
        try:
            return board()
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    @app.get("/api/me/human-games")
    def my_human_games(acct: dict = Depends(require_account)) -> dict:
        """The logged-in Owner's own games on the people tab (the same rows and ranks), for the my-records page."""
        try:
            return board(acct["id"])
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    def board(account: int | None = None) -> dict:
        return humans_board(runs, load_compare(), VERSIONS, {g["version"]: g["ko"] for g in GAME_LIST.values()},
                            {v: g.get("rounds") for v, g in GAMES.items()}, site.accounts.logins, account)

    if os.environ.get("WEB5_WARM"):  # the deployed image: compute the v33 board once at start, so no visitor waits for it
        threading.Thread(target=lambda: load_compare().v33_board(mon_root, registered), daemon=True, name="v33-board-warm").start()

    serve_static(app, Path(__file__).parent / "static")
