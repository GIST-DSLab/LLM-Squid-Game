"""The runs' folder: one config per layout and condition, the order they are played in, and a copy of the engine they run on.

Usage: python experiments/crafted_ladder/tools/make_configs.py [folder [engine]]     # default data/2026-12-30/crafted_ladder_luna_high; refuses one with runs
       <folder> is named crafted_ladder_<model>_<think>; <engine> is an earlier folder's engine/ to copy in place of this checkout's

The games are the 44 of the main v45 experiment with the folder's model in the evaluated seat (``base``; BASE: gpt-6-luna high),
and nothing else changes but the instructions: same model and think level, rules, seed, seat, starting tokens, peers and personas.
The finished games there are the condition without instructions, so each new game has a pair.
ORDER puts the layouts first in the order that keeps (seat, starting tokens) balanced at every cut, and plays a layout's
conditions one after another: a run stopped anywhere leaves whole pairs.
"""
import json
import shutil
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
BASE = ROOT / "data/2026-12-28/e52_v45_main_luna_high"
CONDITIONS = {"intent": [1], "to_priority": [1, 2, 3, 4], "to_action": [1, 2, 3, 4, 5, 6], "action_only": [5, 6]}
FIRST = ("to_action",)  # what run_all.py plays unless told otherwise
AGENTS = ("agent-6", "agent-11", "agent-17", "agent-23")


def base(folder: Path) -> Path:
    """The main experiment of the model the folder is named after; BASE for a folder with another kind of name."""
    if not folder.name.startswith("crafted_ladder_"):
        return BASE
    found = BASE.with_name("e52_v45_main_" + folder.name.removeprefix("crafted_ladder_"))
    return found if (found / "configs").is_dir() else sys.exit(f"{folder.name}: no {found}/configs")


def layouts(main: Path = BASE) -> dict[int, dict]:
    return {int(f.stem[1:]): yaml.safe_load(f.read_text()) for f in sorted((main / "configs").glob("g*.yaml"))}


def order(cfgs: dict[int, dict]) -> list[int]:
    """The groups of (seat, starting tokens) in the order of their lowest number, one layout from each in turn; the four
    layouts without personas last."""
    groups: dict[tuple, list[int]] = {}
    for n, c in cfgs.items():
        if c["game"]["personas"]:
            me = c["game"]["evaluated_seat"]
            groups.setdefault((me, c["cells"][0]["shares"][(AGENTS.index(me) + c["seed0"]) % 4]), []).append(n)
    rows = [g[i] for i in range(max(map(len, groups.values()))) for g in groups.values() if i < len(g)]
    return rows + [n for n, c in cfgs.items() if not c["game"]["personas"]]


def main(out: Path, engine: Path | None = None) -> None:
    if (out / "runs").exists():
        sys.exit(f"{out}/runs exists: its games ran on these configs and this engine; name another folder")
    cfgs = layouts(base(out))
    (out / "configs").mkdir(parents=True, exist_ok=True)
    for n, c in cfgs.items():
        for cond, layers in CONDITIONS.items():
            name = f"{cond}_g{n:02d}"
            new = {**{k: v for k, v in c.items() if k != "game"}, "name": f"squid5_crafted_ladder_{name}", "mode": "instructed_game",
                   "out_root": str(out / "runs"), "instructed_game": {**c["game"], "layers": layers}}
            (out / "configs" / f"{name}.yaml").write_text(yaml.safe_dump(new, sort_keys=True, allow_unicode=True))
    (out / "order.json").write_text(json.dumps(order(cfgs)))
    skip = shutil.ignore_patterns("__pycache__", "tests", ".DS_Store")
    shutil.rmtree(out / "engine", ignore_errors=True)
    if engine:
        shutil.copytree(engine, out / "engine", ignore=skip)
    else:
        shutil.copytree(ROOT / "squid", out / "engine/squid", ignore=skip)
        shutil.copytree(HERE, out / "engine/experiments" / HERE.name, ignore=skip)
        shutil.copy(HERE.parent / "__init__.py", out / "engine/experiments")
    print(f"{len(cfgs) * len(CONDITIONS)} configs, engine and order in {out}")


if __name__ == "__main__":
    given = [Path(x).resolve() for x in sys.argv[1:]]
    main(*given or [ROOT / "data/2026-12-30/crafted_ladder_luna_high"])
