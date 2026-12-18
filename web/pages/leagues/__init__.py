"""Leagues (리그; spec docs/history/plans/2026-12-18-arena-human-ai-and-leagues.md): an admin makes them, a logged-in
person joins them, and each has its standings. No page of its own: the arena's lobby (web/pages/arena, arena.js)
lists them under the Human, AI and Human-AI cards. The leagues and their members are arena/leagues.py; a room made for a
league is web/pages/arena (``settings.league``).

    GET    /api/leagues                  {leagues: [view + joined {model_id, joined_at} | null], admin}
    POST   /api/leagues                  an admin: {name, mode, game, difficulty? | lineup?, starts_at, ends_at} -> view
    DELETE /api/leagues/{id}             an admin: the league and its members go (the games stay)
    POST   /api/leagues/{id}/join        {model_id?} -> {member, evaluation, why}: a human_ai or ai league takes one of the
                                         person's own registered models; joining an ai league also asks for the
                                         evaluation of that model in the league's lineup (arena/evaluations.py, with
                                         its request limits: refused, the person stays a member and ``why`` says why)
    GET    /api/leagues/{id}/standings   {league, rows: [{rank, login?, display?, name?, games, score, best, agent?, me?}]}

Standings count the members only. human: the person's seat's coexistence score in each of the league's rooms, added up
(``score``, 0-100 a game). human_ai: the pair's score (ADR 0006), added up, for the member's own agent. ai: the mean
coexistence score of the member's model in its lineup's evaluation games that ended while the league was open; its
``games`` is how many. Higher first; ties by more games.
"""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Request

from arena import lineups, settings
from arena.registered import Refused
from web.server import humans
from web.server.auth import account, is_admin, require_account, require_admin
from web.server.game import GAME_LIST, RECORD_ROUNDS, RECORDED
from web.server.runs import load_compare
from web.server.site import Site


def _started(name: str) -> float | None:
    """An evaluation game's start from its run dir's name (``<YYYYmmdd_HHMMSS>_s<seed>``, local time)."""
    try:
        return time.mktime(time.strptime(name[:15], "%Y%m%d_%H%M%S"))
    except ValueError:
        return None


def mount(app: FastAPI, site: Site) -> None:
    leagues = site.leagues

    def found(league_id: int) -> dict:
        league = leagues.get(league_id)
        if league is None:
            raise HTTPException(404, "그런 리그가 없습니다.\nNo such league.")
        return league

    @app.get("/api/leagues")
    def all_leagues(request: Request) -> dict:
        acct = account(request)
        out = [{**v, "joined": leagues.member(v["id"], acct["id"]) if acct else None} for v in leagues.all()]
        for v in out:
            if v["joined"]:
                v["joined"] = {k: v["joined"][k] for k in ("model_id", "joined_at")}
        return {"leagues": out, "admin": is_admin(acct)}

    @app.post("/api/leagues")
    def create(request: Request, body: dict = Body(...)) -> dict:
        admin = require_admin(request)
        try:
            return leagues.create(admin["id"], body, [k for k, g in GAME_LIST.items() if g.get("offered", True)])
        except Refused as err:
            raise HTTPException(err.status, str(err)) from err

    @app.delete("/api/leagues/{league_id}")
    def delete(league_id: int, request: Request) -> dict:
        require_admin(request)
        found(league_id)
        leagues.delete(league_id)
        return {"ok": True}

    @app.post("/api/leagues/{league_id}/join")
    def join(league_id: int, body: dict = Body(default={}), acct: dict = Depends(require_account)) -> dict:
        league = found(league_id)
        mid = body.get("model_id")
        if league["mode"] != settings.HUMAN:
            if isinstance(mid, bool) or not str(mid or "").isdigit() or site.registered.owner_of(int(mid)) != acct["id"]:
                raise HTTPException(403, "내 에이전트(내가 등록하거나 만든 모델)를 골라 들어갑니다.\n"
                                         "Join with an agent of your own (a model you registered or made).")
            mid = int(mid)
        try:
            member = leagues.join(league_id, acct["id"], mid)
        except Refused as err:
            raise HTTPException(err.status, str(err)) from err
        evaluation, why = None, None
        if league["mode"] == settings.AI:
            rounds = (body.get("settings") or {}).get("rounds") if site.client_settings else None
            try:
                evaluation = site.evaluations.submit(acct["id"], mid, league["lineup"], acct["github_created_at"], rounds=rounds)
            except Refused as err:
                why = str(err)
        return {"member": member, "evaluation": evaluation, "why": why}

    @app.get("/api/leagues/{league_id}/standings")
    def standings(league_id: int, request: Request) -> dict:
        league, acct = found(league_id), account(request)
        members = {m["account"]: m for m in leagues.members(league_id)}
        merged = site.accounts.merged()
        if league["mode"] == settings.AI:
            rows = ai_rows(league, members)
        else:
            games = [g for g in humans.merge_seats(humans.all_games(site.runs_root, load_compare(), RECORDED, RECORD_ROUNDS),
                                                   merged) if g.get("league") == league_id]
            rows = pair_rows(games, members) if league["mode"] == settings.HUMAN_AI else people_rows(games, members)
        rows.sort(key=lambda r: (-r["score"], -r["games"]))
        for i, r in enumerate(rows):
            same = i and (rows[i - 1]["score"], rows[i - 1]["games"]) == (r["score"], r["games"])
            r["rank"] = rows[i - 1]["rank"] if same else i + 1
        ids = list(members)
        logins, names = site.accounts.logins(ids), site.accounts.names(ids)
        out = []
        for r in rows:
            who = r.pop("account")
            agent = site.registered.public(r.pop("model_id")) if r.get("model_id") is not None else None
            out.append({**r, **({"login": logins[who]} if logins.get(who) else {"name": "—"}),
                        **({"display": names[who]} if names.get(who) else {}),
                        **({"agent": {"name": agent["name"], "crafted": agent["crafted"]}} if agent else {}),
                        **({"me": True} if acct and acct["id"] == who else {})})
        return {"league": league, "rows": out}

    def people_rows(games: list[dict], members: dict) -> list[dict]:
        rows: dict[int, dict] = {}
        for g in games:
            for s in g["seats"]:
                if s["kind"] == "human" and s["account"] in members:
                    r = rows.setdefault(s["account"], {"account": s["account"], "games": 0, "score": 0.0, "best": 0.0})
                    r["games"] += 1
                    r["score"] += 100 * s["score"]
                    r["best"] = max(r["best"], 100 * s["score"])
        return list(rows.values())

    def pair_rows(games: list[dict], members: dict) -> list[dict]:
        rows: dict[int, dict] = {}
        owners = site.registered.owners()
        for g in games:
            for p in humans.pair_scores(g, owners):
                m = members.get(p["account"])
                if m is None or m["model_id"] != p["model_id"]:
                    continue
                r = rows.setdefault(p["account"], {"account": p["account"], "model_id": p["model_id"], "games": 0,
                                                   "score": 0.0, "best": 0.0})
                r["games"] += 1
                r["score"] += 100 * p["score"]
                r["best"] = max(r["best"], 100 * p["score"])
        return list(rows.values())

    def ai_rows(league: dict, members: dict) -> list[dict]:
        base = Path(site.runs_root) / settings.EXPERIMENT
        rows = []
        for who, m in members.items():
            scores = []
            folder = base / lineups.folder(league["lineup"], m["model_id"])
            for d in sorted(folder.iterdir()) if folder.is_dir() else ():
                t = _started(d.name)
                if d.is_dir() and t is not None and league["starts_at"] <= t < league["ends_at"]:
                    scores += humans.agent_scores(d, load_compare(), m["model_id"])
            if scores:
                rows.append({"account": who, "model_id": m["model_id"], "games": len(scores),
                             "score": 100 * sum(scores) / len(scores), "best": 100 * max(scores)})
        return rows
