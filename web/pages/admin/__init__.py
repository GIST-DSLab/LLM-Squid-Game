"""The admins' page (관리자 대시보드, admin.html), for the accounts in WEB5_ADMINS only: the site's visits, what the
server's model calls generated, and the computers that run the arena, drawn as charts (static/admin.js).

    GET /api/admin/visits?days=30   {today, browsers, visitors, days: [{day, visitors, views, new}], pages: [{page,
                                    visitors, views, visitors_today, views_today}]}: browsers and page loads by KST day
                                    and by page (web/server/visits.py; filled by every page's login.js, POST /api/visit)
    GET /api/usage?days=30          {today, days: [{day, rows, limits}], plans}: the model calls' tokens by KST day,
                                    provider kind, model and source, and the plans' limits (arena/usage.py)
    GET /api/workers                {server: this machine now, workers, pending, local_calls, fallbacks, extra_games,
                                    enabled}: the workers answering the server's model calls (arena/workers.py; their
                                    own routes are web/pages/workers)
    each: 401 without a login, 403 for an account that is no admin

computers.html and usage.html, the two pages this one replaced, send the browser here.
"""

from __future__ import annotations

import os
import socket
import time
from pathlib import Path

from fastapi import FastAPI, Query, Request

from arena import settings as arena_settings, workers
from web.server import visits
from web.server.auth import require_admin
from web.server.site import Site, serve_static

STATIC = Path(__file__).resolve().parent / "static"


def _memory() -> dict:
    """This machine's memory in MB (Linux; empty elsewhere)."""
    try:
        rows = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line)
        mb = lambda k: int(rows[k].split()[0]) // 1024  # noqa: E731
        return {"total_mb": mb("MemTotal"), "available_mb": mb("MemAvailable")}
    except (OSError, KeyError, ValueError):
        return {}


def mount(app: FastAPI, site: Site) -> None:
    @app.get("/api/admin/visits")
    def site_visits(request: Request, days: int = Query(30, ge=1, le=365)) -> dict:
        require_admin(request)
        return visits.view(site.store, site.clock(), days)

    @app.get("/api/usage")
    def usage(request: Request, days: int = Query(30, ge=1, le=365)) -> dict:
        require_admin(request)
        return site.usage.view(days)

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
