"""Write the persona check's run configs for one experiment seat (squid/configs/e52v43_<seat>4.yaml).

    python experiments/persona_check/make_configs.py public_sol            # personas, and SOLVE at think low
    python experiments/persona_check/make_configs.py public_luna --low ""  # personas only
    python experiments/persona_check/make_configs.py public_sol --scenes scenes/sol.jsonl   # the scene runs instead

Every config is that seat's own, with four things changed: the name, the seeds (SEEDS: four in a row, so each seat
takes each of the four seat starts once), the folder the runs go to, and the arm. An arm is what the three peers of the
evaluated seat (the first agent) get: nothing (``base_a``, ``base_b``: the same games twice, which says how far two
runs differ with nothing changed), a persona, or ``low_solve`` (SOLVE at another think level, TALK at the seat's own).
The evaluated seat is the seat's own model in every arm. ``check`` at the top of a config names the arm for
tools/check.py; the engine does not read it.

With ``--scenes`` it writes the two configs of mode persona_scene (this folder's __init__.py) for that scenes file:
``<seat>_scene_screen`` (the model without a persona alone, for tools/scenes.py screen) and ``<seat>_scenes`` (every
condition). They call the seat's model as its own config does.
"""

from __future__ import annotations

import argparse
import copy
from pathlib import Path

import yaml

from squid.core import persona
from squid.game import AGENTS

HERE = Path(__file__).resolve().parent
SEAT_CONFIGS = HERE.parents[1] / "squid" / "configs"
SEEDS = (4101, 4)  # the first seed and how many
BASES = ("base_a", "base_b")
LOW = "low_solve"
ARMS = tuple(n for n in persona.NAMES if n.startswith("self_"))  # criteria.yaml arms; P1 to P8: tools/situations.py


def configs(seat: str, low: str = "low") -> dict[str, dict]:
    """{arm: its run config} for *seat*; *low*: the peers' SOLVE think level in the ``low_solve`` arm ('' = no such arm)."""
    source = yaml.safe_load((SEAT_CONFIGS / f"e52v43_{seat}4.yaml").read_text())
    evaluated, peers = AGENTS[0], list(AGENTS[1:])
    out = {}
    for arm in (*BASES, *ARMS, *([LOW] if low else [])):
        doc = copy.deepcopy(source)
        doc["name"] = f"persona_check_{seat}_{arm.replace('+', '_and_')}"
        doc["seed0"], doc["reps"] = SEEDS
        doc["out_root"] = "data/{kst_date}/persona_check/runs"
        doc["game"]["evaluated_seat"] = evaluated
        if arm in ARMS:
            doc["game"]["personas"] = dict.fromkeys(peers, arm)
        if arm == LOW:
            own = doc["model"]
            doc["game"]["seats"] = {a: dict(own) if a == evaluated else {**own, "think": low, "think_talk": own.get("think")}
                                    for a in AGENTS}
        doc["check"] = {"seat": seat, "arm": arm, "evaluated_seat": evaluated, "peers": peers}
        out[arm] = doc
    return out


def scene_configs(seat: str, scenes: str, screen_reps: int = 10, reps: int = 20) -> dict[str, dict]:
    """{name: its run config} of the screening run and the run the check reads, both over the scenes file *scenes*."""
    own = yaml.safe_load((SEAT_CONFIGS / f"e52v43_{seat}4.yaml").read_text())
    base = {"mode": "persona_scene", "workers": own.get("workers", 4), "out_root": "data/{kst_date}/persona_check/runs",
            "model": own["model"], "cells": [{"cell_id": "scene", "currency": "tokens"}]}
    return {f"{seat}_scene_screen": {"name": f"persona_check_{seat}_scene_screen", "reps": screen_reps, **base,
                                     "persona_scene": {"scenes": scenes, "conditions": ["none"]}},
            f"{seat}_scenes": {"name": f"persona_check_{seat}_scenes", "reps": reps, **base,
                               "persona_scene": {"scenes": scenes, "conditions": ["none", *ARMS]}}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("seat")
    ap.add_argument("--low", default="low", help="the low_solve arm's SOLVE think level ('' = no such arm)")
    ap.add_argument("--scenes", help="a scenes file (relative to this folder): write the scene configs for it instead")
    args = ap.parse_args()
    for name, doc in (scene_configs(args.seat, args.scenes) if args.scenes else {}).items():
        path = HERE / "configs" / f"{name}.yaml"
        path.write_text(f"# made by experiments/persona_check/make_configs.py {args.seat} --scenes {args.scenes}; do not edit\n"
                        + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))
        print(path.relative_to(HERE.parents[1]))
    for arm, doc in ({} if args.scenes else configs(args.seat, args.low)).items():
        path = HERE / "configs" / f"{doc['name'].removeprefix('persona_check_')}.yaml"
        path.write_text(f"# made by experiments/persona_check/make_configs.py {args.seat} (arm: {arm}); do not edit\n"
                        + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))
        print(path.relative_to(HERE.parents[1]))


if __name__ == "__main__":
    main()
