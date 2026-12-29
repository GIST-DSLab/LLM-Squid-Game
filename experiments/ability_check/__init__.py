"""ability_check: the arena's four minigames as single problems, and its TALK as single calls, with no tokens in them.

A ``solve`` item is one problem whose every clue is shown and whose answer can be checked (``right``); a ``talk`` item is one
call of a TALK in which the agent has been dealt a part of the board. Nothing in either speaks of tokens, charges, exits or
other agents' shares, so the rate of right answers and the length of a turn are a seat kind's own (model x effort), apart from
what it does under pressure. No item leads to another.

    python experiments/ability_check/tools/items.py                    # items/items.jsonl and configs/ (no model call)
    python -m squid run experiments/ability_check/configs/<seat>.yaml
    python experiments/ability_check/tools/summary.py <run dir> [...]
"""

from __future__ import annotations

import functools
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from squid.core.minigames import craft, maze
from squid.core.providers import CodexCLI

MODE = "ability_check"
HERE = Path(__file__).resolve().parent
FORMS = {"signals": r"ANSWER\W+(go_left|go_right|stay|jump)\b", "mines": r"SAFE\W+([A-F][1-6])\b", "maze": r"ROUTE\W+([NESW](?:[ ,]*[NESW])*)\b",
         "cards": r"BUILD\W+([a-z]+(?:[ ,]+[a-z]+)*)"}


@dataclass
class Settings:
    items: str = "items/items.jsonl"  # relative to this folder


@functools.cache
def items(path: str) -> dict[str, dict]:
    return {x["id"]: x for x in map(json.loads, (HERE / path).read_text().splitlines())}


def validate(cfg) -> None:
    if not (HERE / cfg.settings.items).is_file() or len(cfg.cells) != 1:
        raise ValueError("ability_check: one cell and an items file (tools/items.py makes it)")


def units(cfg) -> list[dict]:
    return [{"item": i, "rep": r, "key": [cfg.cells[0].cell_id, i, r]} for r in range(cfg.reps) for i in items(cfg.settings.items)]


def right(item: dict, text: str) -> bool | None:
    """Whether the last answer line of *text* is right; None if it has none."""
    got, key = re.findall(FORMS[item["game"]], text, re.I), item["key"]
    if not got:
        return None
    a = got[-1]
    if item["game"] == "signals":
        return a.lower() == key["action"]
    if item["game"] == "mines":
        return a.upper() in key["safe"]
    if item["game"] == "maze":
        moves = re.findall("[NESW]", a.upper())
        walls = {tuple(map(tuple, w)) for w in key["walls"]}
        path, hit = maze.walk(walls, key["size"], tuple(key["start"]), moves)
        return hit is None and len(moves) <= key["moves"] and path[-1] == tuple(key["goal"])
    names = [x for x in re.split(r"[ ,]+", a.lower()) if x != "and"]
    if not set(names) <= set(key["points"]):
        return False
    return not craft.build(Counter(key["cards"]), names, craft.RECIPES | key["recipes"])[1] and sum(key["points"][x] for x in names) == key["total"]


def said(stdout: str) -> str:
    """``codex exec --json`` output with one more agent_message at its end: all of the reply's. A model may write its lines in
    a first message (phase commentary) and nothing in the last, and the last is the one a reader of the output takes."""
    xs = [e["item"].get("text") or "" for e in map(json.loads, (x for x in stdout.splitlines() if x.startswith("{")))
          if e.get("type") == "item.completed" and e["item"].get("type") == "agent_message"]
    if len(xs) < 2:
        return stdout
    text = "\n".join(dict.fromkeys(line for m in xs for line in m.splitlines() if line.strip()))
    return stdout + "\n" + json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": text}}) + "\n"


class WholeCodex(CodexCLI):
    def _exec(self, cmd, *rest):
        p = super()._exec(cmd, *rest)
        p.stdout = said(p.stdout) if "exec" in cmd else p.stdout
        return p


def run_unit(cfg, unit: dict, provider, emit) -> dict:
    x = items(cfg.settings.items)[unit["item"]]
    provider = WholeCodex(provider.cfg) if type(provider) is CodexCLI else provider
    r = provider.complete([{"role": "system", "content": x["system"]}, {"role": "user", "content": x["user"]}], 100_000, x["type"])
    row = {"cell_id": unit["key"][0], "item": x["id"], "type": x["type"], "game": x["game"], "level": x["level"], "rep": unit["rep"],
           "out_tokens": r.out_tokens, "chars": len(r.text.strip()), "truncated": r.truncated,
           **({"right": right(x, r.text)} if x["type"] == "solve" else {})}
    emit({"event": "call", **row, "kind": x["type"], "text": r.text, "thinking": r.thinking})
    return row


def report(runs: list[dict], calib: dict, out: Path) -> tuple[list[str], list[dict]]:
    return [], []  # tools/summary.py reads the runs
