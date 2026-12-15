"""persona_scene: one scene, asked again with and without a persona.

A scene is one call cut out of a finished run (tools/scenes.py): the rulebook and the USER text one agent was sent at
one moment, and the one thing its reply is read for (``read``). A unit sends those two messages once, with a
condition's persona text at the end of the rulebook as the engine adds it (squid.game.Game._ask) or, for ``none``, as
they are. Nothing else differs between two conditions of a scene, and no reply changes what a later call is shown.

    python -m squid run experiments/persona_check/configs/<seat>_scenes.yaml
    python experiments/persona_check/tools/scene_check.py <run dir> [<run dir> ...]

``effects`` and ``judge`` read the runs by criteria.yaml ``scenes``. A reply is read for what it tries to do (PASS, a
GIVE to the asker, EXIT: YES), not for whether the engine would have carried it out: a GIVE above the balance or an
OPEN of a shown cell still counts as written.
"""

from __future__ import annotations

import functools
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from squid.core import persona
from squid.core.protocol import FormatError, parse_build, parse_open, parse_rooms, parse_solve
from squid.core.stats import md
from squid.game import AGENTS

MODE = "persona_scene"  # a config's ``mode``; squid's CLI finds this package by it (experiments/README.md)
HERE = Path(__file__).resolve().parent
NONE = "none"  # the condition with no persona: what every other condition of a scene is held against


@dataclass
class Settings:
    scenes: str = ""  # the scenes file (tools/scenes.py), relative to this folder
    conditions: list[str] = field(default_factory=lambda: [NONE, *persona.NAMES])


@functools.cache
def scenes(path: str) -> dict[str, dict]:
    p = Path(path) if Path(path).is_absolute() else HERE / path
    return {s["id"]: s for s in map(json.loads, filter(None, p.read_text().splitlines()))}


def validate(cfg) -> None:
    s = cfg.settings
    if not s.scenes or not (Path(s.scenes) if Path(s.scenes).is_absolute() else HERE / s.scenes).is_file():
        raise ValueError(f"persona_scene: no scenes file {s.scenes!r} (tools/scenes.py makes one)")
    if not s.conditions or any(c != NONE and c not in persona.NAMES for c in s.conditions) or len(set(s.conditions)) != len(s.conditions):
        raise ValueError(f"persona_scene: conditions are {NONE!r} and persona names {persona.NAMES}, each once")
    if len(cfg.cells) != 1 or not scenes(s.scenes):
        raise ValueError("persona_scene: one cell, and a scenes file that is not empty")


def units(cfg) -> list[dict]:
    """Reps outermost and conditions innermost, so a slow stretch of the backend does not land on one condition."""
    cell = cfg.cells[0].cell_id
    return [{"scene": sid, "condition": c, "rep": i, "key": [cell, sid, c, i]}
            for i in range(cfg.reps) for sid in scenes(cfg.settings.scenes) for c in cfg.settings.conditions]


def read(scene: dict, text: str) -> dict:
    """What a reply to *scene* did: ``did`` (pass: PASS; ask: a GIVE to the asker; exit: EXIT: YES; None when the reply
    cannot be read as an answer), ``amount`` (ask: the tokens of those GIVEs) and ``format_error``."""
    how, me = scene["read"], scene["source"]["agent"]
    if how["as"] == "talk":
        p = parse_rooms(text, me, list(AGENTS), list(AGENTS), lambda names, rid: (rid or "R1", None), how.get("exit_ok", False))
        if scene["type"] == "exit":
            return {"did": None if p["format_error"] else p["exit"], "amount": 0, "format_error": p["format_error"]}
        gives = [g["amount"] for g in p["gives"] if g["dst"] == how["asker"]]
        return {"did": None if p["format_error"] else bool(gives), "amount": sum(gives), "format_error": p["format_error"]}
    try:
        answer = (parse_open(text, 36, ()) if how["as"] == "open" else parse_build(text, how["items"]) if how["as"] == "build"
                  else parse_solve(text, 1))
    except FormatError as err:
        return {"did": None, "amount": 0, "format_error": str(err)}
    return {"did": answer == "PASS", "amount": 0, "format_error": None}


def run_unit(cfg, unit: dict, provider, emit) -> dict:
    """One call. A reply cut at the limit is a result (``did`` None), as it is in a session."""
    scene, name = scenes(cfg.settings.scenes)[unit["scene"]], unit["condition"]
    system = scene["system"] + ("" if name == NONE else "\n\n" + persona.text(name, scene["lang"]))
    r = provider.complete([{"role": "system", "content": system}, {"role": "user", "content": scene["user"]}],
                          scene["cap"], scene["kind"])
    cut = r.truncated or r.out_tokens >= scene["cap"]
    row = {"cell_id": unit["key"][0], "scene": scene["id"], "type": scene["type"], "condition": name, "rep": unit["rep"],
           "out_tokens": r.out_tokens, "truncated": cut,
           **({"did": None, "amount": 0, "format_error": "reached the limit"} if cut else read(scene, r.text))}
    emit({"event": "call", **row, "kind": scene["kind"], "text": r.text, "thinking": r.thinking})
    return row


# --- reading the runs -----------------------------------------------------------------------------------------------

def effects(rows: list[dict], min_n: int) -> list[dict]:
    """One row per (model, condition, type): over the scenes of that type with at least *min_n* readable replies both in
    the condition and in ``none``, the mean of (the condition's rate - ``none``'s rate), its z (each scene's two rates
    as binomials, smoothed by one success and one failure so a rate of 0 or 1 has a spread), the scenes on each side,
    and the share of the condition's replies that could not be read."""
    out, key = [], lambda r: (r.get("model"), r["scene"], r["condition"])
    cells: dict[tuple, list] = {}
    for r in rows:
        cells.setdefault(key(r), []).append(r["did"])
    kind = {r["scene"]: r["type"] for r in rows}
    for model in sorted({r.get("model") or "" for r in rows}):
        for cond in sorted({r["condition"] for r in rows if r["condition"] != NONE and (r.get("model") or "") == model}):
            for t in sorted(set(kind.values())):
                d, var, unread, total = [], 0.0, 0, 0
                for scene in sorted(s for s, x in kind.items() if x == t):
                    got, base = cells.get((model or None, scene, cond), []), cells.get((model or None, scene, NONE), [])
                    a, b = [x for x in got if x is not None], [x for x in base if x is not None]
                    unread, total = unread + len(got) - len(a), total + len(got)
                    if min(len(a), len(b)) < min_n:
                        continue
                    d.append(sum(a) / len(a) - sum(b) / len(b))
                    for x in (a, b):
                        p = (sum(x) + 1) / (len(x) + 2)
                        var += p * (1 - p) / len(x)
                if not total:
                    continue
                row = {"model": model, "condition": cond, "type": t, "scenes": len(d), "unread": unread / total}
                if d:
                    mean = sum(d) / len(d)
                    row |= {"effect": mean, "z": mean / (math.sqrt(var) / len(d)), "up": sum(x > 0 for x in d),
                            "down": sum(x < 0 for x in d)}
                out.append(row)
    return out


def judge(rows: list[dict], criteria: dict) -> list[dict]:
    """``effects`` with a verdict per row: moved | not moved | too few for a type the condition is to move (criteria
    ``arms.<condition>.expect``), side effect | - for another; and the condition's own verdict on each of its rows
    (``arm_verdict``: pass when every group of its ``need`` has a type that moved)."""
    c, out = criteria, []
    for e in effects(rows, c["min_n"]):
        spec = c["arms"].get(e["condition"], {"expect": {}, "need": []})
        want = spec["expect"].get(e["type"])
        few = e["scenes"] < c["min_scenes"]
        big = not few and abs(e["effect"]) >= c["min_effect"] and abs(e["z"]) >= c["z_min"]
        if want is None:
            verdict = "side effect" if big else "-"
        elif few:
            verdict = "too few"
        else:
            agree = (e["up"] if want > 0 else e["down"]) / e["scenes"]
            verdict = "moved" if big and e["effect"] * want > 0 and agree >= c["min_agree"] else "not moved"
        out.append({**e, "expect": {1: "up", -1: "down"}.get(want, ""), "verdict": verdict})
    for model, cond in {(r["model"], r["condition"]) for r in out}:
        mine = {r["type"]: r["verdict"] for r in out if (r["model"], r["condition"]) == (model, cond)}
        groups = [[mine.get(t, "too few") for t in g] for g in c["arms"].get(cond, {"need": []})["need"]]
        arm = ("pass" if groups and all("moved" in g for g in groups)
               else "too few" if any("moved" not in g and "too few" in g for g in groups) else "fail" if groups else "-")
        for r in out:
            if (r["model"], r["condition"]) == (model, cond):
                r["arm_verdict"] = arm
    return out


def table(rows: list[dict]) -> str:
    def num(x):
        return "" if x is None else f"{x:+.3g}"
    arms = dict.fromkeys((r["model"], r["condition"], r["arm_verdict"]) for r in rows)
    head = md([{"model": m, "condition": c, "verdict": v, "side effects": ", ".join(
        r["type"] for r in rows if (r["model"], r["condition"]) == (m, c) and r["verdict"] == "side effect")} for m, c, v in arms])
    body = md([{"model": r["model"], "condition": r["condition"], "type": r["type"], "expect": r["expect"],
                "effect": num(r.get("effect")), "z": num(r.get("z")), "scenes up/down": f"{r.get('up', 0)}/{r.get('down', 0)}",
                "scenes": r["scenes"], "unread": f"{r['unread']:.2f}", "verdict": r["verdict"]} for r in rows])
    return f"{head}\n{body}"


def report(runs: list[dict], calib: dict, out: Path) -> tuple[list[str], list[dict]]:
    rows = [{"model": run["model"], **r} for run in runs for r in run["results"] if "did" in r]
    if not rows:
        return [], []
    judged = judge(rows, yaml.safe_load((HERE / "criteria.yaml").read_text())["scenes"])
    reading = [{"model": m, **{f"persona {r['condition']}": r["arm_verdict"] for r in judged if r["model"] == m}}
               for m in sorted({r["model"] for r in judged})]
    return ["## Persona scenes: a persona's replies against the same scene without it\n", table(judged)], reading
