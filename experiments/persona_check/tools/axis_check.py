"""Do the two sentences of each axis separate the replies to the made-up situations, as criteria.yaml ``situations`` wrote down?

Usage: python experiments/persona_check/tools/axis_check.py <run dir> [<run dir> ...] [--wording] [--out report.md]

The run dirs are runs of mode persona_scene over situations/*.jsonl (tools/situations.py). ``--wording``: they are the
wording runs, three replies a sentence and situation. Runs are read per model and effort.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from experiments import persona_check  # noqa: E402
from squid.core.stats import load_runs, md  # noqa: E402


def rows_of(run_dirs: list[str]) -> list[dict]:
    """Every reply, read again from its text (so a run made before a change of ``read`` counts the same), and once more under the type ``exit_rich`` (did it EXIT) when it answers an ask with many tokens left."""
    out = []
    for run in load_runs(run_dirs):
        think = yaml.safe_load((Path(run["dir"]) / "config.yaml").read_text())["model"].get("think")
        made = persona_check.scenes(yaml.safe_load((Path(run["dir"]) / "config.yaml").read_text())["persona_scene"]["scenes"])
        for e in map(json.loads, (Path(run["dir"]) / "events.jsonl").read_text().splitlines()):
            if e.get("event") != "call":
                continue  # a call that failed: no reply
            e |= {} if e["truncated"] else persona_check.read(made[e["scene"]], e["text"])
            out.append({"model": f"{run['model']} {think}", **{k: e.get(k) for k in ("scene", "type", "condition", "rep", "did", "amount", "left", "out_tokens")}})
    out += [{**r, "type": "exit_rich", "scene": "exit_" + r["scene"], "did": None if r["did"] is None else r["left"]}
            for r in out if r["type"] == "ask" and r["scene"].split(":")[2].startswith("rich")]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--wording", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    c = yaml.safe_load((persona_check.HERE / "criteria.yaml").read_text())["situations"]
    rows = rows_of(args.run_dirs)
    got = persona_check.axes(rows, c, c["wording"]["min_n"] if args.wording else None)
    num = lambda x: "" if x is None else f"{x:.2f}"  # noqa: E731
    unread = sum(r["did"] is None for r in rows)
    text = f"# Persona situations\n\n{len(rows)} replies, {unread} could not be read\n\n" + md(
        [{k: r.get(k) if k in ("model", "axis", "type", "scenes", "verdict") else num(r.get(k))
          for k in ("model", "axis", "type", "scenes", "none", "high", "low", "gap", "z", "agree", "verdict")} for r in got])
    if args.out:
        Path(args.out).write_text(text)
    print(text)


if __name__ == "__main__":
    main()
