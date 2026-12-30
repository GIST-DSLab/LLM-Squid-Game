"""The leaderboard (leaderboard.html): the model tab's lineups and the paper's Table 1 per model over the run dirs
(squid/tools/monitor/compare.py), the people tab (web/server/humans.py: the arena rooms with a logged-in person in them;
/api/me/human-games: an Owner's own) and the Human-AI tab (/api/leaderboard/pairs: a person with their own agent). The people tab also shows how many browsers have visited the site: every page's
login.js posts a random id kept in that browser with the page's path (POST /api/visit) and GET /api/visitors counts the
distinct ids; no address or account goes with it (web/server/visits.py keeps the id, the page and the day)."""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request

from arena import lineups, settings
from web.server.auth import account, require_account
from web.server.game import RECORD_NAMES, RECORD_ROUNDS, RECORDED
from web.server.runs import load_compare, registered_pick
from web.server.site import Site, serve_static

from web.server import humans, visits
from web.server.humans import humans_board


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

    # the last computed board, on the deployed server's disk: a restarted one shows it while it computes the new one
    board_file = Path(os.environ["WEB5_BOARD_FILE"]) if os.environ.get("WEB5_BOARD_FILE") else None

    @app.get("/api/leaderboard/v33")
    def leaderboard_v33() -> dict:
        """The model tab: the v33 default setup's lineups, one row each (four seats with a model name and an icon kind,
        games, C, Sen, total tokens and the paper's Table 1 columns) ranked by C in one list, and the simulated rule
        agents as lineups of four bots (squid/tools/monitor/compare.py ``v33_board``, ADR 0003). The registered models'
        lineups (the runs root's ``arena.settings.EXPERIMENT``) join once they have all their games."""
        try:
            return owned(load_compare().v33_board(mon_root, registered, board_file))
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
    def leaderboard_humans(request: Request) -> dict:
        """The people tab: every finished arena room with a person in it (and every room stopped once its people's seats
        had ended inside the game, its row carrying ``stopped``), one row per game, tagged with its arena game
        (v33 ... v42; the page filters by game), best presence first within a game, and the people ranking by EXP (web/server/humans.py).
        A logged-in reader's own ranking row carries ``me``."""
        acct = account(request)
        try:
            return board(me=acct["id"] if acct else None)
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    @app.get("/api/leaderboard/pairs")
    def leaderboard_pairs(request: Request) -> dict:
        """The Human-AI tab (ADR 0006): one row per pair of a logged-in person and their own registered model that sat
        in one arena room, ranked by the mean of the pair's game scores (each game: the mean of the two seats'
        coexistence scores; web/server/humans.py ``pair_board``). A logged-in reader's own rows carry ``me``."""
        acct = account(request)
        try:
            return {"rows": pairs(me=acct["id"] if acct else None)}
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    def pairs(me: int | None = None, league: int | None = None) -> list[dict]:
        return humans.pairs_view(runs, load_compare(), RECORDED, RECORD_ROUNDS, site.registered.owners(),
                                 site.registered.public, site.accounts.logins, site.accounts.names, site.accounts.photos,
                                 site.accounts.merged(), me, league)

    @app.post("/api/visit")
    def visit(body: dict = Body(default={})) -> dict:
        """{id, path}: ``path`` is the page's path under the site root (login.js sends it on every page load); a body
        without it counts the browser only."""
        vid, path = str(body.get("id") or ""), body.get("path")
        if not re.fullmatch(r"[A-Za-z0-9]{16,40}", vid):
            raise HTTPException(422, "id")
        if path is not None and not (isinstance(path, str) and len(path) <= visits.MAX_PATH):
            raise HTTPException(422, "path")
        visits.record(site.store, site.clock(), vid, path)
        return {"ok": True}

    @app.get("/api/visitors")
    def visitors() -> dict:
        return {"visitors": visits.total(site.store)}

    @app.get("/api/me/human-games")
    def my_human_games(acct: dict = Depends(require_account)) -> dict:
        """The logged-in Owner's own games on the people tab (the same rows and ranks), for the my-records page; the
        Owner's own seat carries ``seconds``, how long it played (web/server/store.py play_seconds; None for a game
        whose events this server does not hold). Nobody else's seat does."""
        try:
            out = board(acct["id"])
            for g in out["rows"]:  # a room's run dir is named <start time>_<room code>
                mine = [s for s in g["seats"] if s["kind"] == "human" and s.get("login") == acct["login"]]
                played = site.store.play_seconds(g["game"].rsplit("_", 1)[-1]) if mine else {}
                for s in mine:
                    s["seconds"] = played.get(s["agent"])
            return out
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"leaderboard: {err!r}") from err

    @app.get("/api/me/progress")
    def my_progress(acct: dict = Depends(require_account)) -> dict:
        """The logged-in Owner's EXP and level now (web/server/humans.py ``progress``), for the top bar and the
        my-records page."""
        try:
            return humans.progress(humans.account_exp(runs, load_compare(), acct["id"], RECORDED,
                                                      RECORD_ROUNDS, site.accounts.merged()))
        except Exception as err:  # noqa: BLE001
            raise HTTPException(500, f"progress: {err!r}") from err

    def agent_exp() -> dict[int, float]:
        """Each Owner's EXP from their registered models' evaluation games: over every lineup with a finished game, its
        C x games x 100 x EXP_PER_SCORE, the same rule as a person's game (web/server/humans.py). A lineup with
        opponents is read at the registered model's own seat (compare.py ``lineup_rows`` ``C_of``), as a person's is."""
        owners = site.registered.owners() if pick is not None else {}
        where = {f"{pick}{lineups.folder(kind, mid)}/": owner for mid, owner in owners.items() for kind in lineups.KINDS}
        merged = site.accounts.merged()
        where = {p: merged.get(o, o) for p, o in where.items()}
        out: dict[int, float] = {}
        for r in load_compare().lineup_rows(mon_root, list(where), full=1) if where else []:
            owner = next((o for p, o in where.items() if r["runs"][0].startswith(p)), None)
            if owner is not None and r["C"] is not None:
                out[owner] = out.get(owner, 0.0) + r["C"] * r["games"] * 100 * settings.EXP_PER_SCORE
        return out

    def board(account: int | None = None, me: int | None = None) -> dict:
        return humans_board(runs, load_compare(), RECORDED, RECORD_NAMES,
                            RECORD_ROUNDS, site.accounts.logins, account,
                            site.accounts.names, site.accounts.photos, agent_exp(), site.accounts.merged(), me)

    if os.environ.get("WEB5_WARM"):  # the deployed image: compute the v33 board once at start, so no visitor waits for it
        threading.Thread(target=lambda: load_compare().v33_board(mon_root, registered, board_file), daemon=True, name="v33-board-warm").start()

    serve_static(app, Path(__file__).parent / "static")
