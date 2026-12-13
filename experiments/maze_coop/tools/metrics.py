"""The plain maze's measures, per cell (plain4, plain3, ...) and paired between two cells on the same seeds.

A round is one maze. Per cell: rounds, reach rate (a round ends with an agent on the goal), the move turn of the reach,
wall hits per agent and move turn, SHARE lines, chat messages and generated tokens (thinking included) per round, and the
reach rate per maze variant. Paired: for every (seed, round) both cells played (the same maze), the difference in reach,
with a 95% bootstrap interval that resamples seeds.

Usage: python experiments/maze_coop/tools/metrics.py <run dir> [<run dir> ...] [--pair plain4 plain3] [--out report.md]
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from squid.core.stats import load_runs, md  # noqa: E402


def maze_rounds(runs: list[dict]) -> list[dict]:
    """One row per played maze round: cell, seed, round, variant, seats, reached, end, last move turn, wall hits, shares,
    chat messages and generated tokens."""
    rows = []
    for run in runs:
        ev = run["events"]
        start = {e["session_id"]: e for e in ev if e["event"] == "session_start"}
        variant = {(e["session_id"], e["round"]): e.get("variant", {}).get("name", "base") for e in ev if e["event"] == "round_start"}
        count = defaultdict(int)
        for e in ev:
            if e["event"] in ("share", "maze_share", "room_msg", "call"):  # maze_share: a SHARE POSITION / WALL line
                count[(e["event"].replace("maze_", ""), e["session_id"], e["round"])] += e.get("used", 0) if e["event"] == "call" else 1
        for e in ev:
            if e["event"] != "round" or "maze" not in e:
                continue
            sid, r, m = e["session_id"], e["round"], e["maze"]
            seats = len(m["cells"])
            rows.append({"cell": start[sid]["cell_id"], "seed": start[sid]["seed"], "round": r, "variant": variant.get((sid, r)),
                         "seats": seats, "reached": m["end"] == "goal", "end": m["end"], "last": m["last"],
                         "bumps": sum(m["bumps"].values()), "moves": seats * m["last"], "shares": count[("share", sid, r)],
                         "messages": count[("room_msg", sid, r)], "generated": count[("call", sid, r)]})
    return rows


def mean(xs) -> float | None:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def by_cell(rows: list[dict]) -> list[dict]:
    out = []
    for cell in sorted({x["cell"] for x in rows}):
        xs = [x for x in rows if x["cell"] == cell]
        hit = [x for x in xs if x["reached"]]
        out.append({"cell": cell, "seats": mean(x["seats"] for x in xs), "rounds": len(xs), "games": len({x["seed"] for x in xs}),
                    "reach_rate": mean(x["reached"] for x in xs), "reach_turn": mean(x["last"] for x in hit),
                    "wall_hits_per_agent_turn": sum(x["bumps"] for x in xs) / max(1, sum(x["moves"] for x in xs)),
                    "shares_per_round": mean(x["shares"] for x in xs), "messages_per_round": mean(x["messages"] for x in xs),
                    "generated_per_round": mean(x["generated"] for x in xs)})
    return out


def by_variant(rows: list[dict]) -> list[dict]:
    cells = sorted({x["cell"] for x in rows})
    out = []
    for v in sorted({x["variant"] for x in rows}, key=str):
        row = {"variant": v}
        for c in cells:
            xs = [x["reached"] for x in rows if x["variant"] == v and x["cell"] == c]
            row[f"{c} reach"], row[f"{c} n"] = mean(xs), len(xs)
        out.append(row)
    return out


def paired(rows: list[dict], a: str, b: str, reps: int = 10_000, seed: int = 0) -> dict:
    """Reach rate of *a* minus *b* over the (seed, round) mazes both played; 95% interval by resampling seeds."""
    reach = {(x["cell"], x["seed"], x["round"]): x["reached"] for x in rows}
    diff = defaultdict(list)
    for (c, s, r), v in reach.items():
        if c == a and (b, s, r) in reach:
            diff[s].append(int(v) - int(reach[(b, s, r)]))
    seeds = sorted(diff)
    if not seeds:
        return {"pair": f"{a} - {b}", "mazes": 0, "diff": None, "ci95": None}
    est = lambda ss: sum(sum(diff[s]) for s in ss) / sum(len(diff[s]) for s in ss)  # noqa: E731
    rng = random.Random(seed)
    boot = sorted(est([rng.choice(seeds) for _ in seeds]) for _ in range(reps))
    return {"pair": f"{a} - {b}", "games": len(seeds), "mazes": sum(map(len, diff.values())), "diff": est(seeds),
            "ci95": f"[{boot[int(0.025 * reps)]:.3f}, {boot[int(0.975 * reps) - 1]:.3f}]"}


def report(runs: list[dict], pair: tuple[str, str] | None = ("plain4", "plain3")) -> str:
    rows = maze_rounds(runs)
    out = ["# Plain maze: reach by cell", "", md(by_cell(rows)), "## Reach by maze variant", "", md(by_variant(rows))]
    if pair:
        out += ["## Paired on the same mazes", "", md([paired(rows, *pair)])]
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--pair", nargs=2, default=["plain4", "plain3"])
    ap.add_argument("--out")
    args = ap.parse_args()
    text = report(load_runs(args.runs), tuple(args.pair))
    Path(args.out).write_text(text) if args.out else print(text)
