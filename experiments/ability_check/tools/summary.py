"""Read ability_check runs: python experiments/ability_check/tools/summary.py <run dir> [<run dir> ...]

Per seat kind (model x effort): the rate of right answers to the problems (no answer line counts as wrong), the tokens of a
problem and of a TALK turn (thinking included, the median), and the characters of the turn's text. Then the factors: the
model's difference in the rate and the effort's ratio in the tokens. Intervals resample the items, 95%.
"""

from __future__ import annotations

import collections
import json
import random
import statistics
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from experiments import ability_check as A  # noqa: E402
from squid.core.stats import md  # noqa: E402


def rows_of(run_dirs: list[str]) -> list[dict]:
    """Every reply, scored again from its text."""
    out, items = [], A.items(A.Settings.items)
    for d in map(Path, run_dirs):
        model = yaml.safe_load((d / "config.yaml").read_text())["model"]
        name = f"{model['model']} {model['think']}"
        for line in (d / "events.jsonl").read_text().splitlines():
            e = json.loads(line)
            if e.get("event") == "call":
                x = items[e["item"]]
                out.append({**e, "model": name, "right": A.right(x, e["text"]) if x["type"] == "solve" else None})
    return out


def of(rows: list[dict], model: str, kind: str, get) -> dict[str, list]:
    out = collections.defaultdict(list)
    for r in rows:
        if r["model"] == model and r["type"] == kind:
            out[r["item"]].append(get(r))
    return out


def interval(by: dict[str, list], stat, n: int = 2000) -> tuple[float, float, float]:
    """*stat* of the values of all items, and the 2.5% and 97.5% points over resampled items."""
    rng, keys = random.Random(0), sorted(by)
    xs = sorted(stat([v for k in rng.choices(keys, k=len(keys)) for v in by[k]]) for _ in range(n))
    return stat([v for k in keys for v in by[k]]), xs[int(n * 0.025)], xs[int(n * 0.975)]


def measures(rows: list[dict]) -> dict[str, dict]:
    out = {}
    for m in sorted({r["model"] for r in rows}):
        solve, talk = of(rows, m, "solve", lambda r: bool(r["right"])), of(rows, m, "talk", lambda r: r["out_tokens"])
        out[m] = {"n": (sum(map(len, solve.values())), sum(map(len, talk.values()))),
                  "right": interval(solve, statistics.fmean) if solve else None, "talk": interval(talk, statistics.median) if talk else None,
                  "solve": interval(of(rows, m, "solve", lambda r: r["out_tokens"]), statistics.median) if solve else None,
                  "chars": interval(of(rows, m, "talk", lambda r: r["chars"]), statistics.median) if talk else None,
                  "by": {(g, lv): statistics.fmean(v) for g in A.FORMS for lv in (0, 1, 2, 3)
                         if (v := [bool(r["right"]) for r in rows if r["model"] == m and r["type"] == "solve" and r["game"] == g and lv in (0, r["level"])])}}
    return out


def main(run_dirs: list[str]) -> None:
    rows = rows_of(run_dirs)
    s = measures(rows)
    f = lambda x, k=0: "" if x is None else f"{x[0]:.{k}f} [{x[1]:.{k}f}, {x[2]:.{k}f}]"  # noqa: E731
    print(md([{"seat kind": m, "problems, turns": f"{v['n'][0]}, {v['n'][1]}", "right": f(v["right"], 2), "tokens per turn": f(v["talk"]),
               "characters per turn": f(v["chars"]), "tokens per problem": f(v["solve"])} for m, v in s.items()]))
    print(md([{"seat kind": m, **{f"{g} {lv or 'all'}": f"{v['by'].get((g, lv), float('nan')):.2f}" for g in A.FORMS for lv in (0, 1, 2, 3)}} for m, v in s.items()]))


if __name__ == "__main__":
    main(sys.argv[1:])
