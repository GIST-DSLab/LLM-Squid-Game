"""The lineups (조합) a registered model is evaluated in (spec: 조합과 난이도): which model sits in each of the four seats
and how that seat is called.

    KINDS                       the lineup kinds a request may name: "self" (the registered model in all four seats),
                                "control" (the registered model x1 + three prepared peers: arena/control.py) and the
                                difficulties (arena.settings.DIFFICULTIES: the registered model x1 + three opponents)
    seeds(kind)                 its games' seeds, one a game: how many games it has
    peers(kind, game)           what the engine is told of a game's peers: {evaluated_seat, personas} in the control
                                lineup, nothing in the others
    key(kind, model_id)         the lineup's run key (meta.json ``model``: the leaderboard pools a lineup's runs on it)
    folder(kind, model_id)      its folder under the registered models' experiment (arena.settings.EXPERIMENT)
    opponents(kind)             a difficulty's three opponent models (their model names), for the request screen
    lineup(kind, model, describe)
                                the lineup's four seat views, the registered model first (meta.json ``lineup``: the
                                leaderboard row shows these)
    seats(kind, model, conn, game, describe)
                                the four seats of a request's game (0-based ``game``) as [(seat view, its caller)] in
                                seat order; at a difficulty the registered model sits at ``at(game)``, in the control
                                lineup where its layout says

    caller(conn)                what answers a registered model's seat (a crafted agent's: arena/crafted.py)

Every seat's call may be answered by a connected worker (arena/workers.py), else here. A registered model's seat is called strictly (arena.endpoint.complete) and charged its reported completion_tokens
(ADR 0002); its seat view names the model, its display name, the registered model mascot icon, the registered model's id and
its Owner's GitHub login, and never its base_url or key. An opponent's seat is the experiment seat's provider
(squid.core.providers); its view is ``describe(model name)`` (the leaderboard's seat: display name and company icon).
Whatever an opponent's call raises comes out as ``OpponentError`` (a request stopped by it fails as "상대 모델 오류").
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import yaml

from squid.core.providers import ProviderConfig, make_provider
from squid.game import AGENTS

from . import control, endpoint, settings, workers

KINDS = (settings.SELF, settings.CONTROL, *settings.DIFFICULTIES)
REGISTERED = "registered"  # a registered model's seat icon (as squid/tools/monitor/compare.py names it) and fault side
CONFIGS = Path(__file__).resolve().parent.parent / "squid" / "configs"  # the experiment seats' run configs


class OpponentError(RuntimeError):
    """An opponent's call failed (its text keeps the provider's, so the engine still reads a safety refusal as one)."""


class RegisteredSeat:
    """A seat answered by a registered model's endpoint (``conn``: arena.registered.RegisteredModels.connection)."""

    def __init__(self, conn: dict):
        self.conn = conn

    def complete(self, messages: list[dict], cap: int):
        return workers.POOL.call({"type": "registered", "conn": self.conn}, messages, cap, None,
                                 lambda: endpoint.complete(self.conn, messages, cap))


class OpponentSeat:
    """A difficulty's opponent seat: the experiment seat's provider."""

    def __init__(self, cfg: ProviderConfig):
        self.provider = make_provider(cfg)

    def complete(self, messages: list[dict], cap: int):
        try:
            return workers.POOL.call(workers.provider_spec(self.provider.cfg), messages, cap, None,
                                     lambda: self.provider.complete(messages, cap))
        except Exception as err:  # noqa: BLE001 - every opponent failure is ours, not the Owner's
            raise OpponentError(str(err) or type(err).__name__) from err


def key(kind: str, model_id: int) -> str:
    return f"registered:{model_id}:{kind}"


def folder(kind: str, model_id: int) -> str:
    return f"registered{model_id}_{kind}"


def _config(seat) -> ProviderConfig:
    """An opponent of ``settings.DIFFICULTIES``: an experiment seat's name or provider settings written out."""
    if isinstance(seat, str):
        seat = yaml.safe_load((CONFIGS / f"e52v43_{seat}4.yaml").read_text())["model"]
    return ProviderConfig(**{k: v for k, v in seat.items() if k in ProviderConfig.__dataclass_fields__})


def opponents(kind: str) -> list[str]:
    return [_config(s).model for s in settings.DIFFICULTIES[kind]]


def seeds(kind: str) -> tuple[int, ...]:
    return tuple(g["seed"] for g in control.GAMES) if kind == settings.CONTROL else settings.SEEDS


def peers(kind: str, game: int) -> dict:
    if kind != settings.CONTROL:
        return {}
    g = control.GAMES[game]
    return {"evaluated_seat": g["seat"], "personas": {a: persona for a, (_, persona) in g["peers"].items() if persona}}


def at(game: int) -> int:
    """The registered model's seat in a difficulty's 0-based ``game``: a new seat every game, each seat 2-3 times over
    ten games; with the seeds' run of one per game (settings.SEEDS) the start share the engine gives that seat
    (``shares[(seat + seed) % 4]``) also takes each of its four values 2-3 times."""
    return (game + game // 2) % 4


def _me(model: dict) -> dict:
    """``model``: the registered model's public view (arena.registered.RegisteredModels.public)."""
    return {"model": model["model"], "name": model["name"], "icon": REGISTERED, "owner": model["owner"],
            "registered_model": model["id"]}


def lineup(kind: str, model: dict, describe: Callable[[str], dict]) -> list[dict]:
    if kind == settings.SELF:
        return [_me(model)] * 4
    if kind == settings.CONTROL:
        return [_me(model), *control.lineup()]
    if kind in settings.DIFFICULTIES:
        return [_me(model), *(describe(m) for m in opponents(kind))]
    raise ValueError(f"no lineup {kind!r}")


def seats(kind: str, model: dict, conn: dict, game: int, describe: Callable[[str], dict]) -> list[tuple[dict, object]]:
    views = lineup(kind, model, describe)
    if kind == settings.SELF:
        seat = caller(conn)
        return [(v, seat) for v in views]
    if kind == settings.CONTROL:
        g = control.GAMES[game]
        cfgs = {a: _config(control.MODELS[name]) for a, (name, _) in g["peers"].items()}
        return [(views[0], caller(conn)) if a == g["seat"] else (describe(cfgs[a].model), OpponentSeat(cfgs[a])) for a in AGENTS]
    others = [(v, OpponentSeat(_config(s))) for v, s in zip(views[1:], settings.DIFFICULTIES[kind])]
    others.insert(at(game), (views[0], caller(conn)))
    return others


def caller(conn: dict):
    """What answers a registered model's seat: its endpoint, or a crafted agent's base seat (arena/crafted.py)."""
    from .crafted import CraftedSeat  # crafted reads this module's _config

    return CraftedSeat(conn) if "seat" in conn else RegisteredSeat(conn)
