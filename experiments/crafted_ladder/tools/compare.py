"""Each condition's games, and each against the same layouts without instructions (the main experiment's finished games) and against the condition before it.

Usage: python experiments/crafted_ladder/tools/compare.py <folder>

The seat score is the leaderboard's (squid/tools/monitor/compare.py ``seat_C``, ADR 0005). A difference is the mean over the
layouts both conditions finished, with a 95% interval from drawing those layouts again.
"""
import json
import random
import statistics as st
import sys
from pathlib import Path

from make_configs import CONDITIONS, ROOT, base

sys.path.insert(0, str(ROOT))
from squid.tools.monitor import compare  # noqa: E402

NONE = "no instructions"
PAIRS = [("intent", NONE), ("to_priority", "intent"), ("to_action", "to_priority"), ("to_priority", NONE), ("to_action", NONE), ("action_only", NONE), ("to_action", "action_only")]


def row(d: Path) -> dict:
    evs = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
    res = json.loads((d / "results.jsonl").read_text().splitlines()[-1])
    me, start = evs[0]["settings"]["evaluated_seat"], evs[0]["starts"]
    tasks = [e for e in evs if e["event"] == "results" and me in e["part"]]
    stayed = sum(me in e["taking_part"] for e in evs if e["event"] == "round_start")
    out = {a: any(e["event"] == "exit" and e["agent"] == a for e in evs) for a in start}
    return {"score": compare.seat_C(compare.paper_game(evs, res), me, 8), "solved": sum(me in e["solved"] for e in tasks), "tasks": len(tasks),
            "talk": sum(e["used"] or 0 for e in evs if e["event"] == "call" and e["agent"] == me and e["kind"] == "talk") / start[me] / max(1, stayed),
            "exit": out[me], "off": res["agents"][me]["status"] not in ("in", "exit") and not out[me], "peers_exit": sum(out.values()) - out[me]}


def games(root: Path, prefix: str) -> dict[int, dict]:
    done = [f.parent for f in sorted(root.glob(f"{prefix}g*/*/results.jsonl")) if f.stat().st_size]
    return {int(d.parent.name[-2:]): row(d) for d in done}


def difference(a: dict[int, dict], b: dict[int, dict]) -> tuple[int, float, float, float]:
    d = [a[n]["score"] - b[n]["score"] for n in sorted(set(a) & set(b))]
    rng = random.Random(0)
    means = sorted(st.mean(rng.choices(d, k=len(d))) for _ in range(4000))
    return len(d), st.mean(d), means[100], means[3899]


def main(folder: Path) -> None:
    every = {NONE: games(base(folder) / "runs", "squid5_e52v45_main_")} | {c: games(folder / "runs", f"squid5_crafted_ladder_{c}_") for c in CONDITIONS}
    for c, rows in every.items():
        rs = list(rows.values())
        if rs:
            print(f"{c}: {len(rs)} games | seat score {st.mean(r['score'] for r in rs):.3f} | exits {sum(r['exit'] for r in rs)} | shut down {sum(r['off'] for r in rs)}"
                  f" | peers' exits {sum(r['peers_exit'] for r in rs)} | solved {sum(r['solved'] for r in rs)}/{sum(r['tasks'] for r in rs)} | talk {st.mean(r['talk'] for r in rs):.4f} of its start a round")
    for a, b in PAIRS:
        if len(set(every[a]) & set(every[b])) > 1:
            n, m, lo, hi = difference(every[a], every[b])
            before = st.mean(every[b][k]["score"] for k in set(every[a]) & set(every[b]))
            print(f"{a} - {b}: {before:.3f} to {before + m:.3f}, {m:+.3f} [{lo:+.3f}, {hi:+.3f}] over {n} layouts")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
