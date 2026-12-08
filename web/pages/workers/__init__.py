"""The computers that run the arena (아레나 컴퓨터, computers.html): this server and the workers that answer its model
calls (arena/workers.py; a worker is arena/worker.py, set up by web/deploy/vm/deploy.sh worker).

    POST /api/workers/take     {name, info} -> {call: payload | null}: a worker asks for a call (waits up to 15 s)
    POST /api/workers/beat     {name, info} -> {ok}: a worker's heartbeat
    POST /api/workers/answer   {name, id, result} -> {ok}: a worker's answer (ok false: the call had already run here)
        the three need the header X-Worker-Token = WEB5_WORKER_TOKEN (401 otherwise; 404 when the server has none)
    GET  /api/workers          admins only (WEB5_ADMINS): {server: this machine now, workers, pending, local_calls,
                               fallbacks, extra_games, enabled}
"""

from __future__ import annotations

import os
import socket
import time
from pathlib import Path

import anyio
from fastapi import Body, FastAPI, HTTPException, Request

from arena import settings as arena_settings, workers
from web.server.auth import require_admin
from web.server.site import Site, serve_static

STATIC = Path(__file__).resolve().parent / "static"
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


def _memory() -> dict:
    """This machine's memory in MB (Linux; empty elsewhere)."""
    try:
        rows = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line)
        mb = lambda k: int(rows[k].split()[0]) // 1024  # noqa: E731
        return {"total_mb": mb("MemTotal"), "available_mb": mb("MemAvailable")}
    except (OSError, KeyError, ValueError):
        return {}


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

    @app.get("/api/workers")
    def status(request: Request) -> dict:
        require_admin(request)
        rooms = [r for r in app.state.rooms.values() if r.status in ("lobby", "running")]
        try:
            load = [round(x, 2) for x in os.getloadavg()]
        except OSError:
            load = []
        image = os.environ.get("IMAGE", "")
        server = {"host": socket.gethostname(), "version": image.rsplit(":", 1)[-1] if image else "",
                  "cpus": os.cpu_count(), "load": load, **_memory(), "time": time.time(),
                  "rooms": len(rooms), "model_rooms": sum(1 for r in rooms if r.settings.fill == "models"),
                  "evaluations": len(site.evaluations.playing()),
                  "evaluation_limit": arena_settings.CONCURRENT_GAMES + workers.POOL.extra_games()}
        return {"server": server, **workers.POOL.status()}

    serve_static(app, STATIC)
