"""The main v45 experiment's finished games as rows of the site's leaderboard: into the snapshot the deployed image copies (web/data/runs).

Usage: python experiments/crafted_ladder/tools/publish.py [astra fable ...]     # default every model of MAIN

The games are the control lineup's (arena/control.py: the same layouts, rules and peers), so a model's row stands among those
a request on the site makes (the crafted agents': submit.py). Each run's meta.json gets what arena/evaluations.py writes there
(``lineup``, ``seats``, ``lineup_kind``); its evaluated seat is marked ``evaluated`` in place of a registered model's id. The
records are public: no path of this computer goes along. The run folders themselves are not changed.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

import yaml
from make_configs import ROOT

sys.path.insert(0, str(ROOT))
from arena import control  # noqa: E402
from squid.tools.monitor import compare  # noqa: E402
from web.tools import runs_snapshot  # noqa: E402

MAIN = {m: ROOT / f"data/2026-12-28/e52_v45_main_{m}_high/runs" for m in ("astra", "terra", "sol", "fable", "opus55", "luna", "sonnet", "haiku")}


def finished(runs: Path, prefix: str) -> dict[str, Path]:
    """layout -> its run dir with a result, all of ``control.GAMES``; stops at a missing one or one that is another game."""
    out = {}
    for g in control.GAMES:
        done = [f.parent for f in sorted((runs / f"{prefix}{g['layout']}").glob("*/results.jsonl")) if f.stat().st_size]
        if not done:
            sys.exit(f"{prefix}{g['layout']} has no result: a row needs all {len(control.GAMES)} games")
        start = session_start(done[0])
        peers = {a: control.MODELS[m]["model"] for a, (m, _) in g["peers"].items()}
        worn = {a: p for a, (_, p) in g["peers"].items() if p}
        if (start["seed"], start["settings"]["evaluated_seat"], start["settings"]["personas"]) != (g["seed"], g["seat"], worn) or peers.items() - start["seats"].items():
            sys.exit(f"{done[0]}: not the control lineup's game")
        out[g["layout"]] = done[0]
    return out


def session_start(d: Path) -> dict:
    with (d / "events.jsonl").open() as f:
        return json.loads(f.readline())


def no_local_path(d: Path) -> None:
    for f in d.iterdir():
        if str(Path.home()) in f.read_text():
            sys.exit(f"{d.name}/{f.name} names a path of this computer")


def publish(model: str, runs: Path, prefix: str = "squid5_e52v45_main_", snap: Path = runs_snapshot.SNAPSHOT) -> Path:
    found, to = finished(runs, prefix), snap / compare.CONTROL_PICK / model
    if to.exists():
        sys.exit(f"{to} is there already")
    with tempfile.TemporaryDirectory() as tmp:
        for n, g in enumerate(control.GAMES, 1):
            d = Path(tmp) / g["layout"]
            shutil.copytree(found[g["layout"]], d)
            start = session_start(d)
            me = compare.seat(start["seats"][g["seat"]]) | {"evaluated": True}
            meta = json.loads((d / "meta.json").read_text())
            meta |= {"model": f"control:{model}", "lineup_kind": "control", "lineup": [me, *control.lineup()],
                     "seats": {a: me if a == g["seat"] else compare.seat(m) for a, m in start["seats"].items()}, "game": n, "seed": g["seed"]}
            (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
            c = yaml.safe_load((d / "config.yaml").read_text())
            (d / "config.yaml").write_text(yaml.safe_dump({k: v for k, v in c.items() if k != "out_root"}, sort_keys=False, allow_unicode=True))
            no_local_path(d)
        for d in sorted(Path(tmp).iterdir()):
            runs_snapshot.pack(d, to / d.name / found[d.name].name)
    return to


if __name__ == "__main__":
    for m in sys.argv[1:] or MAIN:
        print(publish(m, MAIN[m]))
