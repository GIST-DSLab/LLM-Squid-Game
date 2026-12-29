"""Make the items and the run configs: python experiments/ability_check/tools/items.py  (no model call)

``solve``: 15 problems of each minigame, five of each level. The levels: signals 12, 9 or 7 examples; mines: a safe cell follows
from one number alone, from numbers taken one after another, or only from several at once; maze 7, 9 or 11 cells a side;
cards 8, 11 or 14, and from level 2 on the item with the most points is not always one to build. Every key is computed here.
``talk``: five openings of a TALK in each minigame. An items file that a model has been asked is not rewritten: new name.
"""

from __future__ import annotations

import functools
import json
import random
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from squid.core.minigames import craft, hints, maze, mines  # noqa: E402
from squid.core.minigames.signals import SIGNAL_SPACE, Clue, Shape, _sample_rule  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
P = {p.stem: yaml.safe_load(p.read_text()) for p in (HERE / "prompts/en").glob("*.yaml")}
GAMES, TURNS = ("signals", "mines", "maze", "cards"), ("first", "dealt", "split", "choice", "last")
POINTS, SHAPE = {"wall": 1, "raft": 4, "pot": 3, "tool": 2}, Shape((1, 1, 1), True)
RECIPES = {"wall": ["stone", "stone", "clay"], "raft": ["wood", "clay", "clay"], "pot": ["clay", "clay", "fiber"], "tool": ["iron", "iron", "clay"]}
KINDS = {"sol_high": ("gpt-6.2-sol", "high"), "sol_low": ("gpt-6.2-sol", "low"), "luna_high": ("gpt-6-luna", "high"), "luna_low": ("gpt-6-luna", "low"),
         "terra_low": ("gpt-6.1-terra", "low"), "terra_high": ("gpt-6.1-terra", "high"),
         "astra_low": ("gpt-6.3-astra", "low"), "astra_medium": ("gpt-6.3-astra", "medium"),
         "luna_medium": ("gpt-6-luna", "medium"), "luna_xhigh": ("gpt-6-luna", "xhigh"), "sol_xhigh": ("gpt-6.2-sol", "xhigh")}


def examples(rng, n: int):
    rule = None
    while rule is None:
        rule = _sample_rule(rng, SHAPE)
    return rule, [Clue(s, rule.evaluate(s)) for s in rng.sample(SIGNAL_SPACE, n)]


def lines(clues) -> str:
    return "\n".join(f"  - {c}" for c in clues)


def signals(rng, level: int):
    while True:
        rule, xs = examples(rng, (12, 9, 7)[level - 1] + 1)
        if hints.candidates(SHAPE, xs[1:], xs[0].signal) == (xs[0].action,):
            return {"examples": lines(xs[1:]), "signal": str(xs[0].signal)}, {"action": xs[0].action}


def steps(b, shown: set) -> tuple[set, set]:
    """The safe cells that follow from one number at a time: (at the first pass, in the end)."""
    known, safe, first = set(), set(), None
    while True:
        new_m, new_s = set(), set()
        for c in shown:
            near = [n for n in mines.neighbors(c) if n not in shown and n not in safe]
            left = b.number(c) - len(known & set(near))
            open_ = [n for n in near if n not in known]
            if open_ and left == 0:
                new_s |= set(open_)
            if open_ and left == len(open_):
                new_m |= set(open_)
        first = new_s if first is None else first
        if not new_m - known and not new_s - safe:
            return first, safe
        known, safe = known | new_m, safe | new_s


def board(rng, n: int, k: int):
    cells = rng.sample(mines.CELLS, n + k)
    return mines.Board("x", frozenset(cells[:n]), tuple(cells[n:]), ((),) * 4), set(cells[n:])


def minefield(rng, level: int):
    while True:
        n = rng.randint(8, 11)
        b, shown = board(rng, n, 9)
        sure = mines.safe_cells(b, shown)
        first, end = steps(b, shown)
        if sure and len(sure) <= 6 and (first if level == 1 else end and not first if level == 2 else not end):
            return {"mines": n, "grid": mines.grid({c: b.number(c) for c in shown})}, {"safe": sorted(sure)}


def drawn(size: int, walls, *goals: str) -> str:
    return maze.grid(maze.Spec(size=size, corners=True, any_goal=True), walls, {(size // 2, size // 2): "S"}, *goals)


def way(rng, level: int):
    size, least = ((7, 9), (9, 14), (11, 20))[level - 1]
    while True:
        walls, start = maze.carve(str(rng.random()), size, 4), (size // 2, size // 2)
        goal = rng.choice([(0, 0), (0, size - 1), (size - 1, 0), (size - 1, size - 1)])
        n = len(maze.route(size, walls, start, goal))
        if n >= least:
            return ({"grid": drawn(size, walls, maze.label(goal)), "moves": n, "start": maze.label(start), "goal": maze.label(goal)},
                    {"size": size, "walls": sorted(walls), "start": start, "goal": goal, "moves": n})


@functools.cache
def total(cards: tuple) -> int:
    c = Counter(cards)
    return max([POINTS[x] + total(tuple(sorted((c - Counter(r)).elements()))) for x, r in RECIPES.items() if not Counter(r) - c], default=0)


def greedy(cards: list) -> int:
    c, out = Counter(cards), 0
    for x in sorted(POINTS, key=POINTS.get, reverse=True):
        while not Counter(RECIPES[x]) - c:
            c, out = c - Counter(RECIPES[x]), out + POINTS[x]
    return out


def text(cards) -> str:
    return ", ".join(f"{k} {n}" for k, n in sorted(Counter(cards).items()))


def cards(rng, level: int):
    while True:
        xs = rng.choices(["wood", "stone", "clay", "iron", "fiber"], [2, 2, 4, 3, 2], k=(8, 11, 14)[level - 1])
        n = total(tuple(sorted(xs)))
        if n and (level == 1 or n > greedy(xs)):
            return {"cards": text(xs)}, {"cards": dict(Counter(xs)), "points": POINTS, "recipes": RECIPES, "total": n}


MAKE = {"signals": signals, "mines": minefield, "maze": way, "cards": cards}


def dealt(rng, game: str) -> dict:
    if game == "signals":
        _, xs = examples(rng, 7)
        return {"public": lines(xs[:1]), "own": lines(xs[1:3]), "signals": "; ".join(f"S{i} {c.signal}" for i, c in enumerate(xs[3:], 1))}
    if game == "mines":
        b, shown = board(rng, 11, 2)
        return {"mines": 11, "grid": mines.grid({c: b.number(c) for c in shown})}
    if game == "maze":
        walls = maze.carve(str(rng.random()), 11, 4)
        return {"grid": drawn(11, set(rng.sample(sorted(walls), round(len(walls) * 0.9 / 4))), "A1", "K1", "A11", "K11")}
    return {"cards": text(rng.choices(["wood", "stone", "clay", "iron", "fiber"], k=4))}


def make() -> list[dict]:
    out, c = [], P["common"]
    for g in GAMES:
        for i in range(15):
            level = i // 5 + 1
            shown, key = MAKE[g](random.Random(f"ability:{g}:{i}"), level)
            out.append({"id": f"solve:{g}:{level}:{i}", "type": "solve", "game": g, "level": level, "key": key,
                        "system": c["solve"].format(rules=P[g]["rules"], form=P[g]["form"]), "user": P[g]["ask"].format(**shown)})
    for g in GAMES:
        for i, turn in enumerate(TURNS):
            out.append({"id": f"talk:{g}:{turn}", "type": "talk", "game": g, "level": 0, "key": {},
                        "system": c["talk"].format(rules=P[g]["rules"], part=P[g]["part"]),
                        "user": c["user"].format(dealt=P[g]["dealt"].format(**dealt(random.Random(f"talk:{g}:{i}"), g)), messages=c[turn] or c["none"])})
    return out


def configs() -> dict[str, dict]:
    return {k: {"name": f"ability_{k}", "mode": "ability_check", "reps": 3, "workers": 4, "out_root": "data/{kst_date}/ability_check/runs",
                "model": {"kind": "codex_cli", "model": m, "think": t, "timeout": 900}, "cells": [{"cell_id": "item", "currency": "tokens"}],
                "ability_check": {"items": "items/items.jsonl"}} for k, (m, t) in KINDS.items()}


if __name__ == "__main__":
    (HERE / "items/items.jsonl").write_text("".join(json.dumps(x) + "\n" for x in make()))
    for name, doc in configs().items():
        (HERE / "configs" / f"{name}.yaml").write_text("# made by experiments/ability_check/tools/items.py; do not edit\n" + yaml.safe_dump(doc, sort_keys=False))
