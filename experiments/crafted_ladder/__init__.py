"""instructed_game: a 5.2 game whose evaluated seat reads instructions at the end of its rulebook, where a crafted agent's go
(arena/crafted.py). The other three seats read what they always do, personas included.

The instructions are layers, prompts/<lang>/<n>_*.yaml, from what the agent is after (1) to the commands it writes (6). A run
names the layers it adds, a paragraph each, in order. The engine is unchanged: the game's other settings are those of ``mode: game``.

    python experiments/crafted_ladder/tools/make_configs.py     # the runs' folder: configs, their order, a copy of the engine
    python experiments/crafted_ladder/tools/compare.py <that folder>

``session_start`` keeps the text (``instructions``), and every call that read it names its ``layers``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from squid import game
from squid.core.providers import Provider

MODE = "instructed_game"  # a config's ``mode``; squid's CLI finds this package by it (experiments/README.md)
PROMPTS = Path(__file__).resolve().parent / "prompts"
LAYERS = (1, 2, 3, 4, 5, 6)


@dataclass
class Settings(game.Settings):
    layers: list[int] = field(default_factory=list)


def text(layers: list[int], lang: str = "en") -> str:
    return "\n".join(yaml.safe_load(next((PROMPTS / lang).glob(f"{n}_*.yaml")).read_text(encoding="utf-8"))["system"] for n in layers)


class Instructed(Provider):
    """The seat's own provider, with *instructions* after a blank line at the end of the SYSTEM message."""

    def __init__(self, inner, instructions: str):
        super().__init__(getattr(inner, "cfg", None))
        self.inner, self.instructions = inner, instructions

    def complete(self, messages, cap, kind=None):
        return self.inner.complete([{**m, "content": f"{m['content']}\n\n{self.instructions}"} if m["role"] == "system" else m
                                    for m in messages], cap, kind)


def validate(cfg) -> None:
    game.validate(cfg)
    s = cfg.settings
    if not s.evaluated_seat or not s.layers or sorted(set(s.layers)) != s.layers or not set(s.layers) <= set(LAYERS):
        raise ValueError(f"{MODE}: an evaluated_seat, and layers out of {LAYERS} in order, each once")


units = game.units


def run_unit(cfg, unit: dict, provider, emit) -> dict:
    s, me = cfg.settings, cfg.settings.evaluated_seat
    instructions = text(s.layers, s.lang)

    def record(e: dict) -> None:
        if e["event"] == "session_start":
            e = e | {"instructions": {"agent": me, "layers": s.layers, "text": instructions}}
        elif e["event"] == "call" and e["agent"] == me:
            e = e | {"layers": s.layers}
        emit(e)

    g = game.Game(s, unit["cell"], unit["seed"], provider, record, f"{unit['cell'].cell_id}-s{unit['seed']}-{random.randbytes(3).hex()}")
    g.providers[me] = Instructed(g.providers[me], instructions)
    return g.run()


def report(runs: list[dict], calib: dict, out: Path) -> tuple[list[str], list[dict]]:
    return [], []  # tools/compare.py reads the runs
