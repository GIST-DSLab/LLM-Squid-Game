"""The workers' side of the arena's model calls: another computer asks this server for calls and answers them
(arena/workers.py; a worker is arena/worker.py, set up by web/deploy/vm/deploy.sh worker). No screen: the admins see the
workers on admin.html (GET /api/workers, web/pages/admin).

    POST /api/workers/take     {name, info} -> {call: payload | null}: a worker asks for a call (waits up to 15 s)
    POST /api/workers/beat     {name, info} -> {ok}: a worker's heartbeat
    POST /api/workers/answer   {name, id, result} -> {ok}: a worker's answer (ok false: the call had already run here)
        the three need the header X-Worker-Token = WEB5_WORKER_TOKEN (401 otherwise; 404 when the server has none)
"""

from __future__ import annotations

import os

import anyio
from fastapi import Body, FastAPI, HTTPException, Request

from arena import workers
from web.server.site import Site

TAKE_WAIT_S = 15.0
TAKE_THREADS = 64  # the workers' waiting asks run on their own threads, never the pool the pages' requests share


def _worker(request: Request) -> None:
    if not os.environ.get("WEB5_WORKER_TOKEN"):
        raise HTTPException(404, "no workers on this server")
    if not workers.token_ok(request.headers.get("X-Worker-Token")):
        raise HTTPException(401, "worker token")


def _name(body: dict) -> str:
    name = str(body.get("name") or "").strip()[:60]
    if not name:
        raise HTTPException(422, "name")
    return name


def mount(app: FastAPI, site: Site) -> None:
    @app.post("/api/workers/take")
    async def take(request: Request, body: dict = Body(...)) -> dict:
        _worker(request)
        if getattr(app.state, "take_limiter", None) is None:  # made in the app's own event loop
            app.state.take_limiter = anyio.CapacityLimiter(TAKE_THREADS)
        name, info = _name(body), body.get("info") or {}
        call = await anyio.to_thread.run_sync(lambda: workers.POOL.take(name, info, TAKE_WAIT_S),
                                              limiter=app.state.take_limiter)
        return {"call": call}

    @app.post("/api/workers/beat")
    def beat(request: Request, body: dict = Body(...)) -> dict:
        _worker(request)
        workers.POOL.beat(_name(body), body.get("info") or {})
        return {"ok": True}

    @app.post("/api/workers/answer")
    def answer(request: Request, body: dict = Body(...)) -> dict:
        _worker(request)
        if "id" not in body or not isinstance(body.get("result"), dict):
            raise HTTPException(422, "id and result")
        return {"ok": workers.POOL.answer(_name(body), body["id"], body["result"])}
