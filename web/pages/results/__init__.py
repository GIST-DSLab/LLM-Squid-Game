"""The results page (results.html): moments from finished web-arena games, quoted word for word from model seats
(static/scenes.json, checked against the run dirs by test_results.py). No API: the page reads its own JSON."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from web.server.site import Site, serve_static


def mount(app: FastAPI, site: Site) -> None:
    serve_static(app, Path(__file__).parent / "static")
