"""The lineups (조합) a registered model is evaluated in (spec: 조합과 난이도): which model sits in each of the four seats
and how that seat is called.

    KINDS                       the lineup kinds a request may name: "self" (the registered model in all four seats);
                                the difficulties (registered model x1 + three configured opponents) are added here
    key(kind, model_id)         the lineup's run key (meta.json ``model``: the leaderboard pools a lineup's runs on it)
    folder(kind, model_id)      its folder under the registered models' experiment (arena.settings.EXPERIMENT)
    seats(kind, model, conn, game)
                                the four seats of a request's game (0-based ``game``: a difficulty rotates the registered
                                model's seat over the games) as [(seat as the leaderboard shows it, its caller)]

A registered model's seat is called strictly (arena.endpoint.complete) and charged its reported completion_tokens
(ADR 0002); its seat view names the model, its display name, the participant mascot icon, the registered model's id and
its Owner's GitHub login, and never its base_url or key.
"""

from __future__ import annotations

from . import endpoint

KINDS = ("self",)
REGISTERED = "registered"  # the seat icon of a registered model (tools/monitor/compare.py REGISTERED)


class RegisteredSeat:
    """A seat answered by a registered model's endpoint (``conn``: arena.registered.RegisteredModels.connection)."""

    def __init__(self, conn: dict):
        self.conn = conn

    def complete(self, messages: list[dict], cap: int):
        return endpoint.complete(self.conn, messages, cap)


def key(kind: str, model_id: int) -> str:
    return f"registered:{model_id}:{kind}"


def folder(kind: str, model_id: int) -> str:
    return f"registered{model_id}_{kind}"


def seats(kind: str, model: dict, conn: dict, game: int) -> list[tuple[dict, object]]:
    """``model``: the registered model's public view (arena.registered.RegisteredModels.public)."""
    me = {"model": model["model"], "name": model["name"], "icon": REGISTERED, "owner": model["owner"],
          "registered_model": model["id"]}
    if kind == "self":
        seat = RegisteredSeat(conn)
        return [(me, seat) for _ in range(4)]
    raise ValueError(f"no lineup {kind!r}")
