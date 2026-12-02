"""My records (내 기록, mine.html): a logged-in Owner's own page. It registers models and lists them; later sections
(evaluation requests, request limits, the Owner's human games) are added to ``GET /api/mine``. The registered models
themselves are arena/registered.py, the endpoint check and call arena/endpoint.py.

    GET  /api/mine                       {account{id, login}, models[the Owner's view, with base_url]}; 401 if not logged in
    POST /api/registered-models          {name, base_url, model, api_key?, reasoning_effort?, consent: true}
                                         -> the Owner's view + check{text, completion_tokens}; 401 if not logged in,
                                         422 with the reason if refused (no consent, not https, an inside address,
                                         no answer, no usage), nothing stored then
    GET  /api/registered-models/{id}     the public view: {id, name, model, reasoning_effort, owner, registered_at}

No answer ever carries an API key; ``base_url`` is only in the Owner's own ``/api/mine``.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException

from arena.endpoint import EndpointError
from arena.registered import Refused
from web.server.auth import require_account
from web.server.site import Site, serve_static


def mount(app: FastAPI, site: Site) -> None:
    @app.get("/api/mine")
    def mine(acct: dict = Depends(require_account)):
        return {"account": {"id": acct["id"], "login": acct["login"]}, "models": site.registered.owned(acct["id"])}

    @app.post("/api/registered-models")
    def register(body: dict = Body(...), acct: dict = Depends(require_account)):
        try:
            return site.registered.register(acct["id"], body)
        except Refused as err:
            raise HTTPException(err.status, str(err)) from err
        except EndpointError as err:
            raise HTTPException(422, str(err)) from err

    @app.get("/api/registered-models/{model_id}")
    def public(model_id: int):
        view = site.registered.public(model_id)
        if view is None:
            raise HTTPException(404, "no such registered model")
        return view

    serve_static(app, Path(__file__).parent / "static")
