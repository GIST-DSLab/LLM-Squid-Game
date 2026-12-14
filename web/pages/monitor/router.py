"""The game-log viewer (``squid/tools/monitor``) inside the web app, under ``/monitor``.

    GET /monitor/                               the page (web/pages/monitor/viewer/monitor.html)
    GET /monitor/static/<file>                  its code; /monitor/assets/<file> the optional sprites (404 if absent)
    GET /monitor/api/runs                       run dirs under the root that hold events.jsonl, newest first; each with
                                                who played (``who``: person / agent, ``people``, ``models``), its games
                                                (``games``: session and seed) and when it was played (``started``, ``seconds``)
    GET /monitor/api/sessions?run=REL
    GET /monitor/api/events?run=REL&session=SID&offset=N
    GET /monitor/api/puzzle?run=REL&session=SID&round=N[&agent=A]   (agent: whose task, v36 joint SOLVE)
    GET /monitor/api/giving?run=REL[&session=SID]
    GET /monitor/api/analysis?run=REL[&session=SID]
    GET /monitor/api/games?run=REL[&session=SID]          per game: the arena's measures (compare.paper_game), each seat's own and its play type
    GET /monitor/compare.html                   모델 비교; /monitor/api/compare?runs=... and /monitor/api/compare.csv

The page asks for ``api/...``, ``static/...`` and ``assets/...`` relative to itself, so the same file works here and
under the standalone ``python3 squid/tools/monitor/serve.py``. Every route is serve.py's own function; nothing is copied.
The root defaults to ``WEB5_MONITOR_ROOT`` or data/ of the main checkout, so the experiment runs and the web rooms
(``data/2026-10-05/web5_arena/runs``) both show.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from arena.accounts import shown as shown_login
from arena.settings import EXPERIMENT  # the registered models' games, under the rooms' runs root
from web.server.auth import account, is_admin
from web.server.humans import LEGACY, PLAY_TYPES, PLAY_TYPES_EN, play_codes
from web.server.runs import NO_STORE, load_compare, load_serve

# the web shows only the current experiments and the web rooms; older versions (v9-v32, v34,
# v35, smoke and calibration runs) stay on disk and in git and in the standalone viewer (squid/tools/monitor/serve.py)
WEB_EXPERIMENTS = ("e52_v33", "e52_v33ab", "e52_v33so", "e52_v36", "web5_arena", "web5_arena_gcloud")


ROOMS_SINCE = "20261015"  # a web room's run folder is <YYYYMMDD>_<HHMMSS>_<code>; the rooms before this day are not shown


def old_room(rel: str) -> bool:
    """A web room played before ``ROOMS_SINCE``: its rounds' tasks (private clues) are ones the monitor does not rebuild."""
    m = re.fullmatch(r"(\d{8})_\d{6}_\w+", rel.rsplit("/", 1)[-1])
    return bool(m) and m.group(1) < ROOMS_SINCE


def experiment_of(rel: str) -> str:
    """The experiment folder of a run path: ``2026-10-20/e52_v33/runs/...`` (data/) or ``e52_v33/...`` (a flat root)."""
    parts = rel.split("/")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[0]):
        parts = parts[1:]
    return parts[0] if parts else ""


_GAMES: dict[Path, tuple[int, list]] = {}  # events.jsonl -> (bytes scanned, its games so far)
_GAME_RE = re.compile(rb'"event": "session_start", "session_id": "([^"]+)"[^\n]*?"seed": (\d+)')
_STAMP = re.compile(r"(20\d\d)(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)?(?!\d)")  # a run folder's start: 20261208_155920_..., 20261020_0603_...
MAX_PLAY = 2 * 86400  # a longer span than this is a copied folder's file time, not a game's length


def games_of(sv, ev: Path) -> list[dict]:
    """A run's games (session id and seed) in file order, scanning only the bytes added since the last call."""
    size = ev.stat().st_size
    done, found = _GAMES.get(ev, (0, []))
    if size < done:
        done, found = 0, []
    for at, block in sv.line_blocks(ev, done, size):
        found = found + [{"session": m.group(1).decode(), "seed": int(m.group(2))} for m in _GAME_RE.finditer(block)]
        done = at + len(block)
    _GAMES[ev] = (done, found)
    return found


def play_time(rel: str, date: str, mtime: float, ended: bool) -> dict:
    """When a run was played: its folder's start stamp (the clock of the machine that wrote it) and, if a game in it
    ended, how long up to its last write in seconds (None when the folder has no time, no game ended, or the span
    cannot be a game's). The record has no clock of its own: an unfinished room's last write says nothing."""
    m = next((m for m in (_STAMP.match(x) for x in reversed(rel.split("/"))) if m), None)
    if not m:
        return {"started": date, "seconds": None}
    if not ended:
        return {"started": f"{m[1]}-{m[2]}-{m[3]} {m[4]}:{m[5]}", "seconds": None}
    y, mo, d, h, mi, sec = (int(x or 0) for x in m.groups())
    span = mtime - time.mktime((y, mo, d, h, mi, sec, 0, 0, -1))
    return {"started": f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}", "seconds": round(span) if 0 < span < MAX_PLAY else None}


def players(meta: dict, run_name: str, logins: dict, names: dict) -> dict:
    """Who played a run, as names only: ``people`` (a logged-in person by the name the account set or the GitHub login,
    as the leaderboard names them; a person without login by the name typed in the room; a registered model's
    registrant), ``models`` (each model seat's model, a registered model by its name) and ``who``, "person" when a person
    held a seat. Account ids stay here."""
    seats = meta.get("seats") if isinstance(meta.get("seats"), dict) else {}
    people, models = [], []
    for agent, s in seats.items():
        if not isinstance(s, dict):
            continue
        if s.get("kind") == "human":
            acct = s.get("account")
            if acct is None:
                legacy = LEGACY.get((run_name, agent))
                acct, name = (None, legacy) if isinstance(legacy, str) else (legacy, s.get("name"))
            if acct is not None:
                login = logins.get(acct)
                name = (names.get(acct) or login) if login else shown_login(None)
            people.append(name)
        else:
            models.append(s.get("name") if s.get("registered_model") is not None else s.get("model"))
            people.append(s.get("owner"))
    if not seats and meta.get("model"):
        models.append(meta["model"])
    keep = lambda xs: sorted({str(x) for x in xs if x})  # noqa: E731
    return {"who": "person" if any(isinstance(s, dict) and s.get("kind") == "human" for s in seats.values()) else "agent",
            "people": keep(people), "models": keep(models)}


CONDITIONS = {"split600k": "상금 60만 분할", "flat5m": "상금 500만 고정", "flat150k": "상금 15만 고정", "stayon": "stay_on"}


def monitor_router(root: Path, rooms: str | None = None, simple: bool = False, live: str | None = None) -> APIRouter:
    """``rooms``: the web rooms' run dirs relative to the root (the deployed server), named "웹 플레이" or "등록 모델" in the
    short list; every room shows while it is played (all games live, like a registered model's, though
    a person in the room could read the others' 1:1 chats there). ``simple``: the page shows a short run list.
    ``live``: the rooms' run dirs relative to the root, always listed; any other run shows only if its experiment is
    in ``WEB_EXPERIMENTS`` (a hidden run answers 404 as if absent). A blind room's run (made with a difficulty: its
    record names the peers' models, which who plays there does not read) shows only to an admin."""
    sv = load_serve()
    root = Path(root).expanduser().resolve()
    r = APIRouter(prefix="/monitor")
    rooms = rooms.rstrip("/") + "/" if rooms else None

    live = live.rstrip("/") + "/" if live else None

    def blind(run_dir: Path) -> bool:
        seats = sv.read_meta(run_dir).get("seats")
        return isinstance(seats, dict) and any(isinstance(s, dict) and s.get("difficulty") is not None for s in seats.values())

    def shown(rel: str, run_dir: Path, admin: bool) -> bool:
        return ((bool(live and rel.startswith(live)) or experiment_of(rel) in WEB_EXPERIMENTS) and not old_room(rel)
                and (admin or not blind(run_dir)))

    def run_dir_of(rel: str, admin: bool) -> Path:
        d = sv.run_dir_of(root, rel)
        if not shown(d.relative_to(root).as_posix(), d, admin):
            raise sv.NotFound("no such run")
        return d

    def runs(admin: bool, accounts) -> list[dict]:
        out = [x for x in sv.list_runs(root) if shown(x["run"], root / x["run"], admin)]
        metas = {x["run"]: sv.read_meta(root / x["run"]) for x in out}
        ids = {s["account"] for m in metas.values() if isinstance(m.get("seats"), dict)
               for s in m["seats"].values() if isinstance(s, dict) and isinstance(s.get("account"), int)}
        ids |= {v for v in LEGACY.values() if isinstance(v, int)}
        logins, names = (accounts.logins(ids), accounts.names(ids)) if accounts is not None and ids else ({}, {})
        out = [{**x, **players(metas[x["run"]], Path(x["run"]).name, logins, names),
                "games": games_of(sv, root / x["run"] / "events.jsonl"), **play_time(x["run"], x["date"], x["mtime"], x["finished"] > 0)}
               for x in out]
        return [{**x, **short_label(x)} for x in out] if simple else out

    def short_label(x: dict) -> dict:
        """A run as the short list names it: web play or the experiment (its condition: base, a prize condition, stay_on);
        a v36 run (the joint SOLVE) says so, so it is never read as a v33 game."""
        rel, model = x["run"], x.get("model") or ""
        joint = "공동 SOLVE" if x.get("joint") else ""
        d = re.search(r"/(20\d\d)(\d\d)(\d\d)_", "/" + rel)  # the run folder's date (a snapshot's file times are its unpack's)
        date = "-".join(d.groups()) if d else x["date"]
        if rooms and rel.startswith(rooms) and f"/{EXPERIMENT}/" in "/" + rel:  # a registered model's game (arena)
            return {"kind": "등록 모델", "date": date, "label": " · ".join(y for y in ("등록 모델", date, model) if y)}
        if rooms and rel.startswith(rooms):
            return {"kind": "웹 플레이", "date": date, "label": " · ".join(y for y in ("웹 플레이", joint, date, model) if y)}
        part = rel.split("/")[1] if "/" in rel else rel
        cond = re.search(r"_(flat\d+[km]|split\d+[km]|stayon)_", part)  # the leaderboard's condition names
        cond = CONDITIONS.get(cond.group(1), cond.group(1)) if cond else "기본 조건"
        return {"kind": "실험", "date": date, "label": " · ".join(y for y in ("실험", model, joint or cond, date) if y)}

    def answer(fn):
        """``fn()`` as JSON; errors as ``{"error": ...}`` with serve.py's status codes (the page shows ``error``)."""
        try:
            return JSONResponse(fn(), headers=NO_STORE)
        except sv.BadRequest as err:
            return JSONResponse({"error": str(err)}, 400, headers=NO_STORE)
        except sv.NotFound as err:
            return JSONResponse({"error": str(err)}, 404, headers=NO_STORE)

    def need(q: dict, key: str) -> str:
        if not q.get(key):
            raise sv.BadRequest(f"{key} is required")
        return q[key]

    def file(base: Path, rel: str):
        try:
            p = sv.safe_join(base, rel)
        except sv.BadRequest as err:
            return JSONResponse({"error": str(err)}, 400)
        if not p.is_file():
            return JSONResponse({"error": "not found"}, 404)
        return FileResponse(p, headers=NO_STORE)

    def events(q: dict) -> dict:
        sid = need(q, "session")
        try:
            offset = int(q.get("offset", "0"))
        except ValueError:
            raise sv.BadRequest("offset must be an integer") from None
        return sv.read_events(run_dir_of(q.get("run", ""), q["admin"]), sid, offset)

    def puzzle(q: dict) -> dict:
        sid, rnd = need(q, "session"), q.get("round")
        if rnd is None:
            raise sv.BadRequest("round is required")
        run_dir = run_dir_of(q.get("run", ""), q["admin"])
        try:
            return sv.round_puzzle(run_dir, sid, rnd, q.get("agent") or None)
        except (sv.BadRequest, sv.NotFound):
            raise
        except Exception as err:  # noqa: BLE001 - the engine or config failed; tell the page why (as serve.py does)
            raise PuzzleFailed(f"puzzle rebuild failed: {err!r}") from err

    @r.get("", include_in_schema=False)
    def bare() -> RedirectResponse:  # the page's relative URLs need the trailing slash
        return RedirectResponse("monitor/")

    @r.get("/", response_class=HTMLResponse)
    def page() -> FileResponse:
        return FileResponse(sv.PAGE, headers=NO_STORE)

    @r.get("/compare.html", response_class=HTMLResponse)
    def compare_page() -> FileResponse:
        return FileResponse(sv.COMPARE_PAGE, headers=NO_STORE)

    @r.get("/static/{rel:path}")
    def static(rel: str):
        shared = sv.SHARED.get(rel)  # web/shared/signal_ui.js: the arena's task drawing, shared with the page
        return FileResponse(shared, headers=NO_STORE) if shared is not None and shared.is_file() else file(sv.STATIC, rel)

    @r.get("/assets/{rel:path}")
    def assets(rel: str):
        return file(sv.ASSETS, rel)

    @r.get("/api/{route}")
    def api(route: str, request: Request):
        q = {**request.query_params, "admin": is_admin(account(request))}  # a blind room's run: an admin only
        if route == "runs":
            accounts = getattr(request.app.state.site, "accounts", None)
            return answer(lambda: {"root": str(root), "runs": runs(q["admin"], accounts), "simple": simple})
        if route == "sessions":
            return answer(lambda: {"run": q.get("run", ""), **sv.list_sessions(run_dir_of(q.get("run", ""), q["admin"]))})
        if route == "events":
            return answer(lambda: events(q))
        if route in ("compare", "compare.csv"):  # 모델 비교: several runs, merged by model
            cmp = load_compare()
            picks = [x for x in q.get("runs", "").split(",") if x.strip()]
            seen = [x["run"] for x in sv.list_runs(root) if shown(x["run"], root / x["run"], q["admin"])]  # never a hidden run
            if route == "compare":
                return answer(lambda: cmp.public(cmp.compare(root, picks, light=True, all_runs=seen)))  # no bootstrap drawn
            try:
                chart = q.get("chart", "summary")
                text = cmp.chart_csv(cmp.compare(root, picks, light=chart not in cmp.FULL_CHARTS, all_runs=seen), chart)
            except sv.BadRequest as err:
                return JSONResponse({"error": str(err)}, 400)
            return Response(text.encode("utf-8-sig"), media_type="text/csv; charset=utf-8", headers={
                **NO_STORE, "Content-Disposition": f'attachment; filename="compare-{q.get("chart", "summary")}.csv"'})
        if route == "analysis":  # EXIT timing, calibration (BELIEF vs ideal), cooperation under pressure
            return answer(lambda: sv.run_analysis(run_dir_of(q.get("run", ""), q["admin"]), q.get("session") or None))
        if route == "games":  # per game: end share, C, shut-down seats, S, A, correct rate
            return answer(lambda: {**sv.run_games(run_dir_of(q.get("run", ""), q["admin"]), q.get("session") or None, load_compare(), play_codes),
                                   "types": PLAY_TYPES, "types_en": PLAY_TYPES_EN})  # each seat's play type, by the arena's rule
        if route == "giving":  # the "나눔 그래프": a run's (or a session's) giving decisions
            return answer(lambda: sv.run_giving(run_dir_of(q.get("run", ""), q["admin"]), q.get("session") or None))
        if route == "system":  # each agent's SYSTEM prompt (rebuilt from config.yaml) and its Korean copy
            return answer(lambda: sv.run_system(run_dir_of(q.get("run", ""), q["admin"])))
        if route == "puzzle":
            try:
                return answer(lambda: puzzle(q))
            except PuzzleFailed as err:
                return JSONResponse({"error": str(err)}, 500, headers=NO_STORE)
        return JSONResponse({"error": "not found"}, 404)

    return r


class PuzzleFailed(Exception):
    pass


__all__ = ["monitor_router", "WEB_EXPERIMENTS", "experiment_of"]
