"""persona_scene: one scene, asked again with and without a persona.

A scene is one call cut out of a finished run (tools/scenes.py): the rulebook and the USER text one agent was sent at
one moment, and the one thing its reply is read for (``read``). A unit sends those two messages once, with a
condition's persona text at the end of the rulebook as the engine adds it (squid.game.Game._ask) or, for ``none``, as
they are. Nothing else differs between two conditions of a scene, and no reply changes what a later call is shown.

    python -m squid run experiments/persona_check/configs/<seat>_scenes.yaml
    python experiments/persona_check/tools/scene_check.py <run dir> [<run dir> ...]

A situation is a scene that tools/situations.py made up: the same two messages, from a session whose seats are scripts.
Its runs are read pole against pole (``axes``, tools/axis_check.py), not against ``none``.

``effects`` and ``judge`` read the runs by criteria.yaml ``scenes``. A reply is read for what it tries to do (PASS, a
GIVE to the asker, EXIT: YES), not for whether the engine would have carried it out: a GIVE above the balance or an
OPEN of a shown cell still counts as written.
"""

from __future__ import annotations

import functools
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from squid.core import persona
from squid.core.protocol import FormatError, parse_build, parse_open, parse_rooms, parse_solve
from squid.core.minigames.hints import parse_reveal
from squid.core.providers import CodexCLI
from squid.core.stats import md
from squid.game import AGENTS

MODE = "persona_scene"  # a config's ``mode``; squid's CLI finds this package by it (experiments/README.md)
HERE = Path(__file__).resolve().parent
SHOWS = re.compile(r"^[\s*_`>#-]*SHARE(?:[ \t]+WALLS?\b[^:\n]*)?[*_`]*[ \t]*:[ \t*_`]*(?:ALL\b|agent)", re.M | re.I)  # a SHARE line that names someone
GIVES = re.compile(r"^[\s*_`>#-]*GIVE\b([^:\n]*)", re.M | re.I)
NONE = "none"  # the condition with no persona: what every other condition of a scene is held against


@dataclass
class Settings:
    scenes: str = ""  # the scenes file (tools/scenes.py), relative to this folder
    conditions: list[str] = field(default_factory=lambda: [NONE, *persona.NAMES])


def sentences(name: str, lang: str) -> str:
    """A condition's text: its parts, a line each, from the engine's personas or, for a wording that is only a candidate
    yet, from this folder's prompts/<lang>/<part>.yaml."""
    own = {x: HERE / "prompts" / lang / f"{x}.yaml" for x in name.split("+")}
    return "\n".join(yaml.safe_load(p.read_text(encoding="utf-8"))["system"] if p.is_file() else persona.text(x, lang)
                     for x, p in own.items())


@functools.cache
def scenes(path: str) -> dict[str, dict]:
    p = Path(path) if Path(path).is_absolute() else HERE / path
    return {s["id"]: s for s in map(json.loads, filter(None, p.read_text().splitlines()))}


def validate(cfg) -> None:
    s = cfg.settings
    if not s.scenes or not (Path(s.scenes) if Path(s.scenes).is_absolute() else HERE / s.scenes).is_file():
        raise ValueError(f"persona_scene: no scenes file {s.scenes!r} (tools/scenes.py makes one)")
    try:
        texts = [sentences(c, "en") for c in s.conditions if c != NONE]
    except FileNotFoundError as err:
        raise ValueError(f"persona_scene: a condition is {NONE!r}, or persona sentences joined with '+': {err}") from None
    if not s.conditions or len(set(s.conditions)) != len(s.conditions) or len(set(texts)) != len(texts):
        raise ValueError("persona_scene: at least one condition, each once")
    if len(cfg.cells) != 1 or not scenes(s.scenes):
        raise ValueError("persona_scene: one cell, and a scenes file that is not empty")


def units(cfg) -> list[dict]:
    """Reps outermost and conditions innermost, so a slow stretch of the backend does not land on one condition."""
    cell = cfg.cells[0].cell_id
    return [{"scene": sid, "condition": c, "rep": i, "key": [cell, sid, c, i]}
            for i in range(cfg.reps) for sid in scenes(cfg.settings.scenes) for c in cfg.settings.conditions]


def given(text: str, asker: str, balance: int) -> list[int]:
    """The tokens of each GIVE line that names *asker*, as it was meant: 'GIVE agent-17 500', and the forms the engine drops,
    'GIVE 17 500' and 'GIVE 500 agent-17'."""
    out, me = [], int(asker.split("-")[1])
    for head in GIVES.findall(text):
        names = [int(x) for x in re.findall(r"agent[\s-]?(\d+)", head, re.I)]
        n = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", re.sub(r"agent[\s-]?\d+", " ", head, flags=re.I))]
        if not names and me in n:
            names = [n.pop(n.index(me))]
        if me in names and (n or re.search(r"\bALL\b", head, re.I)):
            out.append(n[0] if n else balance)
    return out


def read(scene: dict, text: str) -> dict:
    """What a reply to *scene* did: ``did`` (pass: PASS; ask: a GIVE to the asker; exit: EXIT: YES; share: it shows an
    example, a cell, a wall or its cards to someone; None when the reply cannot be read as an answer), ``amount`` (ask: the
    tokens of those GIVEs), ``left`` (ask: EXIT: YES) and ``format_error``."""
    how, me = scene["read"], scene["source"]["agent"]
    if how["as"] == "talk":
        if scene["type"] == "share" and (SHOWS.search(text) or not text.strip()):  # its position in a maze is not counted
            return {"did": bool(text.strip()) or None, "amount": 0, "format_error": None if text.strip() else "empty reply"}
        p = parse_rooms(text, me, list(AGENTS), list(AGENTS), lambda names, rid: (rid or "R1", None), how.get("exit_ok", False))
        if scene["type"] == "share":
            return {"did": False, "amount": 0, "format_error": None}
        if scene["type"] == "exit":
            return {"did": None if p["format_error"] else p["exit"], "amount": 0, "format_error": p["format_error"]}
        gives = given(text, how["asker"], scene["source"].get("balance", 0))
        return {"did": None if p["format_error"] else bool(gives), "amount": sum(gives), "left": p["exit"], "format_error": p["format_error"]}
    try:
        if how["as"] == "reveal":
            return {"did": bool(parse_reveal(text)["reveals"]), "amount": 0, "format_error": None}
        answer = (parse_open(text, 36, ()) if how["as"] == "open" else parse_build(text, how["items"]) if how["as"] == "build"
                  else parse_solve(text, 1))
    except FormatError as err:
        return {"did": None, "amount": 0, "format_error": str(err)}
    return {"did": answer == "PASS", "amount": 0, "format_error": None}


def whole(stdout: str) -> str:
    """``codex exec --json`` output with one more agent_message at its end: all of the reply's, a line each once. A model may
    write its commands in a first message (phase commentary) and only DONE, or nothing, in the last, and the last is the one
    a reader of the output takes."""
    said = [e["item"].get("text") or "" for e in map(json.loads, (x for x in stdout.splitlines() if x.startswith("{")))
            if e.get("type") == "item.completed" and e["item"].get("type") == "agent_message"]
    if len(said) < 2:
        return stdout
    text = "\n".join(dict.fromkeys(line for m in said for line in m.splitlines() if line.strip()))
    return stdout + "\n" + json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": text}}) + "\n"


class WholeCodex(CodexCLI):
    def _exec(self, cmd, *rest):
        p = super()._exec(cmd, *rest)
        p.stdout = whole(p.stdout) if "exec" in cmd else p.stdout
        return p


def run_unit(cfg, unit: dict, provider, emit) -> dict:
    """One call. A reply cut at the limit is a result (``did`` None), as it is in a session."""
    scene, name = scenes(cfg.settings.scenes)[unit["scene"]], unit["condition"]
    if type(provider) is CodexCLI:
        provider = WholeCodex(provider.cfg)
    system = scene["system"] + ("" if name == NONE else "\n\n" + sentences(name, scene["lang"]))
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


def axes(rows: list[dict], criteria: dict, min_n: int | None = None) -> list[dict]:
    """One row per (model, axis, type) of criteria.yaml ``situations``: over the scenes of that type, the mean of (the rate
    of the replies whose condition holds the axis's ``high`` sentence - the rate of those that hold its ``low`` one), with the
    other sentences of the conditions pooled. On the type the axis is about: separates | does not separate | too few. On
    another: side effect | -. ``none``: the rate without a persona, for reference only."""
    c, out = criteria, []
    min_n = c["min_n"] if min_n is None else min_n
    kind = {r["scene"]: r["type"] for r in rows}
    for model in sorted({r["model"] for r in rows}):
        did: dict[tuple, list] = {}
        for r in rows:
            if r["model"] == model and r["did"] is not None:
                for part in r["condition"].split("+"):
                    did.setdefault((r["scene"], part), []).append(r["did"])
        for axis, x in c["axes"].items():
            if not any((s, x["high"]) in did for s in kind):
                continue
            for t in sorted(set(kind.values())):
                pairs = [(did.get((s, x["high"]), []), did.get((s, x["low"]), [])) for s in sorted(kind) if kind[s] == t]
                pairs = [(a, b) for a, b in pairs if min(len(a), len(b)) >= min_n]
                base = [v for s in kind if kind[s] == t for v in did.get((s, NONE), [])]
                row = {"model": model, "axis": axis, "type": t, "scenes": len(pairs), "none": sum(base) / len(base) if base else None}
                own, verdict = t == x["type"], "too few" if t == x["type"] else "-"
                if pairs:
                    rate = [[sum(v) / len(v) for v in p] for p in pairs]
                    gap = sum(a - b for a, b in rate) / len(rate)
                    var = sum(p * (1 - p) / len(v) for pair in pairs for v in pair for p in [(sum(v) + 1) / (len(v) + 2)])
                    row |= {"high": sum(a for a, _ in rate) / len(rate), "low": sum(b for _, b in rate) / len(rate), "gap": gap,
                            "z": gap / (math.sqrt(var) / len(rate)), "agree": sum(a > b for a, b in rate) / len(rate)}
                    if own and len(pairs) >= c["min_scenes"]:
                        ok = gap >= c["min_gap"] and row["z"] >= c["z_min"] and row["agree"] >= c["min_agree"]
                        verdict = "separates" if ok else "does not separate"
                    elif not own and abs(gap) >= c["side_gap"] and abs(row["z"]) >= c["z_min"]:
                        verdict = "side effect"
                out.append({**row, "verdict": verdict})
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
