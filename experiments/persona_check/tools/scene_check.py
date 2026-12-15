"""Did each persona change the replies to the same scenes the way criteria.yaml ``scenes`` wrote down beforehand?

Usage: python experiments/persona_check/tools/scene_check.py <run dir> [<run dir> ...] [--criteria criteria.yaml] [--out report.md]

The run dirs are runs of mode persona_scene (experiments/persona_check/__init__.py), which holds the rule.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from experiments import persona_check  # noqa: E402
from squid.core.stats import load_runs  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--criteria", default=str(persona_check.HERE / "criteria.yaml"))
    ap.add_argument("--out")
    args = ap.parse_args()
    rows = [{"model": run["model"], **r} for run in load_runs(args.run_dirs) for r in run["results"] if "did" in r]
    text = "# Persona scenes\n\n" + persona_check.table(
        persona_check.judge(rows, yaml.safe_load(Path(args.criteria).read_text())["scenes"]))
    if args.out:
        Path(args.out).write_text(text)
    print(text)


if __name__ == "__main__":
    main()
