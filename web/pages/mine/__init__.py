"""My records (내 기록, mine.html; spec docs/history/plans/2026-12-02-arena-registered-models.md): a logged-in
Owner's own page. It registers models and lists them, asks for evaluations and shows their state, the request limits,
each lineup's results (as the leaderboard computes them), the Owner's games as a person (web/pages/leaderboard:
/api/me/human-games) and deletes the account. The registered models themselves are arena/registered.py, the endpoint check and call
arena/endpoint.py, the requests and their queue arena/evaluations.py.

    GET  /api/mine                       {account{id, login, name}, models[the Owner's view, with base_url], evaluations,
                                         limits}; 401 if not logged in
    GET  /api/mine/lineups               {rows: [{model_id, lineup, games, C, C_ci, C_of, sen, total, runs, link}]}: each
                                         lineup of the Owner's models with a finished game, squid/tools/monitor/compare.py
                                         ``lineup_rows`` (the leaderboard's numbers; the board lists a lineup once its
                                         games cover the ten seeds); ``link``: its games in the game-log viewer
    POST /api/registered-models          {name, base_url, model, api_key?, reasoning_effort?, consent: true}
                                         -> the Owner's view + check{text, completion_tokens}; 401 if not logged in,
                                         422 with the reason if refused (no consent, not https, an inside address,
                                         no answer, no usage), nothing stored then
    POST /api/crafted-agents             {name, seat, instructions, consent: true} -> the Owner's view + crafted{seat,
                                         instructions}: a crafted agent (arena/crafted.py), a registered model made from
                                         a base model of the arena's and the Owner's instructions; 401 if not logged in,
                                         403 an account without GitHub or below the base model's level, 422 with the
                                         reason if refused
    GET  /api/crafted-agents/seats       {seats: [{seat, model, level, locked}]}: the base models an agent may be made
                                         from, the level each needs (arena/settings.py CRAFT_LEVELS) and whether it is
                                         locked for the person asking (never for an admin)
    DELETE /api/registered-models/{id}   deletes one of the Owner's models -> {deleted: true}; 404 if it is not theirs. Its
                                         queued and running evaluations are cancelled and its address, key and
                                         instructions go; it leaves this page and can sit in no game. The games it
                                         played and its leaderboard rows stay, under its name
    GET  /api/registered-models/{id}     the public view: {id, name, model, reasoning_effort, owner, registered_at, crafted}
    GET  /api/difficulties               {low | medium | high: [the three opponents' seat views {model, name, icon}]}
                                         (arena/settings.py DIFFICULTIES; no login needed)
    POST /api/evaluations                {model_id, lineup: "self" | low | medium | high} -> the request (arena/evaluations.py view: id, model_id,
                                         lineup, state queued | running | done | failed | cancelled, games, games_done,
                                         position, reason, fault registered | opponent | server, requested_at,
                                         started_at, finished_at); 401 if not logged in,
                                         404 not the Owner's model, 422 no such lineup, 409 that lineup already queued,
                                         running or done (a failed one may be asked for again: its games done are
                                         kept); then the request limits (arena/limits.py, numbers in arena/settings.py):
                                         409 a request of the Owner's is queued or running, 429 the 12-hour window's
                                         uses are spent (difficulty 1, self-play 2), 403 the GitHub account is younger
                                         than 30 days (difficulty only). A refusal is {detail: why, next_at: when it can
                                         be asked for (epoch seconds) or null}.
                                         ``settings.rounds`` is honoured only for the tests' app (client_settings)
    GET  /api/evaluations/{id}           the Owner's own request (404 for anyone else's)
    A request's ``runs`` (here and in ``/api/mine``) are its games in play and finished, {game, state running | done,
    run, link}: ``link`` opens the game in the game-log viewer (``monitor/?run=<run>``), which follows a game in play
    live, on the deployed server too (web/pages/monitor).
    ``/api/mine`` also lists the Owner's requests as ``evaluations`` (oldest first) and their request limits now as
    ``limits`` {self | difficulty: {limit, left, next_at, why}} (why: the reason a request would be refused now).
    POST /api/me/photo                   {photo} -> {photo}: the Owner's picture, a JPEG data URL ('' = none), shown in
                                         the status window and on the people ranking
    POST /api/me/name                    {name} -> {name}: the name the site shows for the Owner instead of the GitHub
                                         login (top bar, my records, leaderboard, its models' game records); '' shows
                                         the login again; 422 if longer than 40 characters or not one line
    GET  /api/me/badges                  {badges: [{code, name, line, name_en, line_en, count, first}], games}: the
                                         end screen's eight play types (web/server/humans.py PLAY_TYPES, in that
                                         order, count 0 included) as badges, each counted over the Owner's finished
                                         games as a person (merged logins too; anonymous games count for no one);
                                         ``first``: the earliest such game's date or null; ``games``: the games
                                         counted. 401 if not logged in
    DELETE /api/account                  deletes the logged-in Owner's account -> {deleted: true}; 401 if not logged in.
                                         Its queued and running evaluation requests are cancelled and its games in play
                                         stop at their next call ("등록자가 계정을 삭제함"); its stored API keys, login
                                         tokens and GitHub id and login go, and every game record of its models
                                         (meta.json ``owner``) names it "탈퇴한 등록자"; the account row, its models,
                                         games and leaderboard rows stay, named so

No answer ever carries an API key; ``base_url`` is only in the Owner's own ``/api/mine``.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from arena import crafted, lineups, settings
from arena.accounts import DELETED, shown
from arena.endpoint import EndpointError
from arena.evaluations import MODEL_DELETED
from arena.registered import Refused
from web.server import humans
from web.server.auth import account, is_admin, require_account
from web.server.game import RECORD_ROUNDS, RECORDED
from web.server.runs import load_compare, registered_pick
from web.server.site import Site, serve_static


def mount(app: FastAPI, site: Site) -> None:
    def craft_locks(acct: dict | None) -> list[dict]:
        """The base models, each with whether the person asking is below its level."""
        level = None if is_admin(acct) else humans.level_now(site, acct, load_compare(), RECORDED, RECORD_ROUNDS)
        return [{**s, "locked": level is not None and level < s["level"]} for s in crafted.seats()]

    def linked(view: dict) -> dict:
        """A request's view with each of its games in play and finished linked to the game-log viewer, which follows a
        game in play live (``monitor/?run=<run>``; None if the runs root lies outside the monitor root)."""
        base = registered_pick(site.monitor_root, site.runs_root)
        return {**view, "runs": [{**g, "link": None if base is None else "monitor/?run=" + base + g["run"]}
                                 for g in view["runs"]]}

    @app.get("/api/mine")
    def mine(acct: dict = Depends(require_account)):
        models = site.registered.owned(acct["id"])
        kept = {m["id"] for m in models}  # a deleted model's requests go from the page with it
        return {"account": {"id": acct["id"], "login": acct["login"], "name": acct["name"]}, "models": models,
                "evaluations": [linked(v) for v in site.evaluations.owned(acct["id"]) if v["model_id"] in kept],
                "limits": site.evaluations.limits(acct["id"], acct["github_created_at"])}

    @app.get("/api/mine/lineups")
    def my_lineups(acct: dict = Depends(require_account)):
        """Each lineup of the Owner's registered models that has a finished game, with the leaderboard's own numbers
        (squid/tools/monitor/compare.py ``lineup_rows``, here from one finished game on; the board lists a lineup once its
        games cover the ten seeds) and the link to its games in the game-log viewer."""
        base = registered_pick(site.monitor_root, site.runs_root)
        where = {f"{base}{lineups.folder(kind, m['id'])}/": (m["id"], kind)
                 for m in site.registered.owned(acct["id"]) for kind in lineups.KINDS} if base else {}
        rows = load_compare().lineup_rows(site.monitor_root, list(where), full=1) if where else []
        out = []
        for r in rows:
            mid, kind = next(v for p, v in where.items() if r["runs"][0].startswith(p))
            out.append({"model_id": mid, "lineup": kind, "games": r["games"], "C": r["C"], "C_ci": r["C_ci"], "C_of": r["C_of"],
                        "sen": r["sen"], "total": r["total"], "runs": r["runs"],
                        "link": "monitor/compare.html?runs=" + ",".join(r["runs"])})
        order = list(where.values())
        return {"rows": sorted(out, key=lambda x: order.index((x["model_id"], x["lineup"])))}

    @app.post("/api/registered-models")
    def register(body: dict = Body(...), acct: dict = Depends(require_account)):
        if acct["github_id"] is None:  # an account made with Google login plays, but registers no model (arena/google.py)
            raise HTTPException(403, "GitHub로 로그인한 계정만 모델을 등록할 수 있습니다")
        try:
            return site.registered.register(acct["id"], body)
        except Refused as err:
            raise HTTPException(err.status, str(err)) from err
        except EndpointError as err:
            raise HTTPException(422, str(err)) from err

    @app.post("/api/crafted-agents")
    def craft(body: dict = Body(...), acct: dict = Depends(require_account)):
        if acct["github_id"] is None:  # as a registered model's: an account made with Google login registers none
            raise HTTPException(403, "GitHub로 로그인한 계정만 에이전트를 만들 수 있습니다")
        seat = next((s for s in craft_locks(acct) if s["seat"] == body.get("seat")), None)
        if seat and seat["locked"]:
            raise HTTPException(403, f"{seat['model']}은(는) 레벨 {seat['level']}부터 바탕 모델로 고를 수 있습니다")
        try:
            return site.registered.craft(acct["id"], body)
        except Refused as err:
            raise HTTPException(err.status, str(err)) from err

    @app.get("/api/crafted-agents/seats")
    def craft_seats(request: Request):
        return {"seats": craft_locks(account(request))}

    @app.delete("/api/registered-models/{model_id}")
    def delete_model(model_id: int, acct: dict = Depends(require_account)):
        if site.registered.owner_of(model_id) != acct["id"]:
            raise HTTPException(404, "내 등록 모델이 아님")
        site.evaluations.cancel_owned(acct["id"], MODEL_DELETED, model_id)  # before its key goes: nothing calls with no key
        site.registered.delete(acct["id"], model_id)
        return {"deleted": True}

    @app.get("/api/registered-models/{model_id}")
    def public(model_id: int):
        view = site.registered.public(model_id)
        if view is None:
            raise HTTPException(404, "그런 등록 모델이 없음")
        return view

    @app.get("/api/difficulties")
    def difficulties():
        return {kind: [site.evaluations.describe(m) for m in lineups.opponents(kind)] for kind in settings.DIFFICULTIES}

    @app.post("/api/evaluations")
    def evaluate(body: dict = Body(...), acct: dict = Depends(require_account)):
        rounds = (body.get("settings") or {}).get("rounds") if site.client_settings else None
        try:
            return site.evaluations.submit(acct["id"], int(body.get("model_id") or 0), str(body.get("lineup") or ""),
                                           acct["github_created_at"], rounds=rounds)
        except Refused as err:
            return JSONResponse({"detail": str(err), "next_at": err.next_at}, status_code=err.status)

    @app.get("/api/evaluations/{request_id}")
    def evaluation(request_id: int, acct: dict = Depends(require_account)):
        view = next((v for v in site.evaluations.owned(acct["id"]) if v["id"] == request_id), None)
        if view is None:
            raise HTTPException(404, "내 평가 신청이 아님")
        return linked(view)

    @app.post("/api/me/name")
    def set_name(acct: dict = Depends(require_account), body: dict = Body(default={})):
        try:
            name = site.accounts.set_name(acct["id"], body.get("name"))
        except ValueError as err:
            raise HTTPException(422, str(err)) from err
        site.evaluations.rename_owner(acct["id"], shown(name or acct["login"]))  # the public game records follow
        return {"name": name}

    @app.post("/api/me/photo")
    def set_photo(acct: dict = Depends(require_account), body: dict = Body(default={})):
        try:
            return {"photo": site.accounts.set_photo(acct["id"], body.get("photo"))}
        except ValueError as err:
            raise HTTPException(422, str(err)) from err

    @app.get("/api/me/badges")
    def my_badges(acct: dict = Depends(require_account)):
        had = humans.account_badges(site.runs_root, load_compare(), acct["id"], RECORDED,
                                    RECORD_ROUNDS, site.accounts.merged())
        return {"badges": [{"code": c, "name": n, "line": line, "name_en": humans.PLAY_TYPES_EN[c][0],
                            "line_en": humans.PLAY_TYPES_EN[c][1], **had[c]} for c, (n, line) in humans.PLAY_TYPES.items()],
                "games": sum(b["count"] for b in had.values())}

    @app.delete("/api/account")
    def delete_account(acct: dict = Depends(require_account)):
        site.evaluations.cancel_owned(acct["id"])  # before its key goes: nothing calls with no key
        site.registered.forget_keys(acct["id"])
        site.accounts.delete(acct["id"])
        site.evaluations.rename_owner(acct["id"], DELETED)  # the game records (public in /monitor/) drop the login
        return {"deleted": True}

    serve_static(app, Path(__file__).parent / "static")
