"""Crafted agents (만든 에이전트): a registered model an Owner makes on the site from one of the arena's base models
(``arena.settings.CRAFT_SEATS``) and instructions of their own, instead of an endpoint of their own (ADR 0006).

A crafted agent is a row of ``registered_models`` (no ``base_url``, no key; ``model`` is the base model's name) and a row
of ``crafted_agents`` keyed by that id: the base seat and the instructions. Evaluation requests, the leaderboard's model
tab and the my-records page take it as any registered model. Its calls go through the server's own provider for the
base seat (the server's key and daily model budget), with the instructions added to the end of the SYSTEM prompt after
a blank line, where a peer's persona goes (squid/game.py ``_ask``). The engine's rulebook and messages are unchanged.

    seats()                      [{seat, model, level}]: what an agent may be made from, and the level it needs
    with_instructions(messages, text) -> messages whose system message ends with *text*
    CraftedSeat(conn)            a seat answered by the base seat's provider with the instructions; conn = {seat, instructions}
"""

from __future__ import annotations

from squid.core.providers import make_provider

from . import lineups, settings, workers

SCHEMA = ("CREATE TABLE IF NOT EXISTS crafted_agents (model_id INTEGER PRIMARY KEY, seat TEXT, instructions TEXT)")
INSTRUCTIONS_MAX = 2000


def config(seat: str):
    """The base seat's provider settings (``CRAFT_SEATS``: an experiment seat's name or provider settings written out)."""
    return lineups._config(settings.CRAFT_SEATS[seat])


def seats() -> list[dict]:
    return [{"seat": s, "model": config(s).model, "level": settings.CRAFT_LEVELS.get(s, 1)} for s in settings.CRAFT_SEATS]


def with_instructions(messages: list[dict], text: str) -> list[dict]:
    if not text:
        return messages
    return [{**m, "content": m["content"] + "\n\n" + text} if m.get("role") == "system" else m for m in messages]


class CraftedSeat:
    """``provider``: the base seat's (its ``cfg`` is what the usage counter and the evaluation's fault side read)."""

    def __init__(self, conn: dict):
        self.text = conn["instructions"]
        self.provider = make_provider(config(conn["seat"]))

    def complete(self, messages: list[dict], cap: int, kind: str | None = None):
        msgs = with_instructions(messages, self.text)
        return workers.POOL.call(workers.provider_spec(self.provider.cfg), msgs, cap, kind,
                                 lambda: self.provider.complete(msgs, cap, kind))
