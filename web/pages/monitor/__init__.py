"""The game-log viewer under /monitor (router.py): its server code is squid/tools/monitor, its page files (html, js, css,
images) are viewer/ here, not static/, since they are served under /monitor/ and not at the site root."""

from __future__ import annotations

from fastapi import FastAPI

from web.server.runs import run_rel
from web.server.site import Site

from . import router


def mount(app: FastAPI, site: Site) -> None:
    # the deployed server: the web rooms' logs only once a game has ended, and a short run list
    live = run_rel(site.monitor_root, site.runs_root)
    app.include_router(router.monitor_router(site.monitor_root, rooms=live if site.public else None, simple=site.public,
                                             live=live))
