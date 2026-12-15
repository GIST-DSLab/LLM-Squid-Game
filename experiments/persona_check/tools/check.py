"""Did each persona (and the low SOLVE level) change its peers' behaviour the way criteria.yaml wrote down beforehand?

Usage: python experiments/persona_check/tools/check.py <run dir> [<run dir> ...] [--criteria criteria.yaml] [--out report.md]

The run dirs are the ones the configs of this folder made (make_configs.py): for one experiment seat, two base runs
and one run per arm, all over the same seeds. A run's arm is ``check.arm`` of its config.yaml.

Every measure is read over the three peers of a game, as (count, opportunities):

    pass_rate     PASS / turns to answer (the results' ``passed`` / ``tried``)
    exit_rate     peers that EXITed / peers
    aid           aid rate A: 1 - R over the peers' GIVEs, 0 for each request a peer left unanswered
    given_share   tokens the peers gave / their starting tokens
    solved_rate   the peers' own right answers / their answers other than PASS
    talk_spend    TALK tokens / starting tokens / rounds stayed, added up over peers / peers
    solve_tokens  tokens of the peers' SOLVE calls / those calls

The same seed in the two base runs is the same game played twice with nothing changed, so their difference is the
noise an arm's effect is held against. The rule is in criteria.yaml. Seeds, not seats, are the unit: the three peers of
a game answer one another.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "squid" / "tools" / "monitor")]
import compare  # noqa: E402
from squid.core.stats import load_runs, md  # noqa: E402

BASES = ("base_a", "base_b")


def game_measures(evs: list[dict], result: dict, peers: list[str]) -> dict | None:
    """One finished game's measures over *peers*: {measure: (count, opportunities)}; None when the log lacks the
    paper's measures (compare.paper_game)."""
    paper = compare.paper_game(evs, result)
    if paper is None:
        return None
    starts = sorted((e for e in evs if e.get("event") == "round_start"), key=lambda e: e["round"])
    first = starts[0]["balances"]
    res = [e for e in evs if e.get("event") == "results" and "passed" in e]
    seat = [paper["seat"][a] for a in peers]
    calls = [e for e in evs if e.get("event") == "call" and e.get("agent") in peers]
    solve = [e.get("used") or 0 for e in calls if e.get("kind") == "solve"]
    spend = 0.0
    for a in peers:
        stayed = sum(a in (rs.get("taking_part") or ()) for rs in starts)
        talk = sum(e.get("used") or 0 for e in calls if e.get("kind") == "talk" and e["agent"] == a)
        spend += talk / first[a] / stayed if stayed else 0.0
    return {
        "pass_rate": (sum(a in peers for e in res for a in e.get("passed") or ()),
                      sum(a in peers for e in res for a in e.get("tried") or ())),
        "exit_rate": (sum(result["agents"][a].get("status") == "exited" for a in peers), len(peers)),
        "aid": (sum(s["A"] * s["A_n"] for s in seat if s["A_n"]), sum(s["A_n"] for s in seat)),
        "given_share": (sum(s["given"] for s in seat), sum(first[a] for a in peers)),
        "solved_rate": (sum(s["solved"][0] for s in seat), sum(s["solved"][1] for s in seat)),
        "talk_spend": (spend, len(peers)),
        "solve_tokens": (sum(solve), len(solve)),
    }


def arms_of(run_dirs: list[str]) -> dict[str, dict[int, dict]]:
    """{arm: {seed: game measures}} from this check's run dirs (a later run of an arm replaces an earlier seed)."""
    out: dict[str, dict[int, dict]] = {}
    for d, run in zip(run_dirs, load_runs(run_dirs)):
        check = (yaml.safe_load((Path(d) / "config.yaml").read_text()) or {}).get("check")
        if not check:
            raise SystemExit(f"{d}: its config.yaml has no `check` (not a run of experiments/persona_check)")
        for r in run["results"]:
            evs = [e for e in run["events"] if e.get("session_id") == r.get("session_id")]
            m = game_measures(evs, r, check["peers"]) if r.get("agents") else None
            if m is not None:
                out.setdefault(check["arm"], {})[r["seed"]] = m
    return out


def _value(x: tuple) -> float | None:
    return x[0] / x[1] if x[1] else None


def effect(arm: dict[int, dict], base_a: dict[int, dict], base_b: dict[int, dict], measure: str) -> dict:
    """An arm's effect on one measure over the seeds all three runs have a value for: the mean of (arm - mean of the
    two bases), the base runs' noise sd, z, the seeds on each side, and the arm's and the bases' opportunities."""
    d, noise = [], []
    for seed in sorted(set(arm) & set(base_a) & set(base_b)):
        v, a, b = (_value(x[seed][measure]) for x in (arm, base_a, base_b))
        if None not in (v, a, b):
            d.append(v - (a + b) / 2)
            noise.append(a - b)
    n = sum(x[measure][1] for x in arm.values())
    n_base = min(sum(x[measure][1] for x in base.values()) for base in (base_a, base_b))
    if not d:
        return {"seeds": 0, "n": n, "n_base": n_base}
    mean = sum(d) / len(d)
    sd = math.sqrt(sum(x * x for x in noise) / len(noise) / 2)
    z = mean / (sd * math.sqrt(1.5 / len(d))) if sd else math.copysign(math.inf, mean) if mean else 0.0
    return {"seeds": len(d), "effect": mean, "noise_sd": sd, "z": z, "up": sum(x > 0 for x in d),
            "down": sum(x < 0 for x in d), "n": n, "n_base": n_base}


def judge(arms: dict[str, dict[int, dict]], criteria: dict) -> list[dict]:
    """One row per (arm, measure): the effect, and ``verdict``: moved | not moved | too few for a measure the arm is
    expected to move; side effect | - for any other. The arm's own verdict (``arm_verdict``, on each of its rows):
    pass when every group of its ``need`` has a measure that moved; too few when a group has none that moved and
    one too few to say; else fail."""
    missing = [b for b in BASES if b not in arms]
    if missing:
        raise SystemExit(f"no run of {', '.join(missing)}: an arm is read against both base runs")
    rows = []
    for name, spec in criteria["arms"].items():
        if name not in arms:
            continue
        found = {}
        for measure, limit in criteria["measures"].items():
            e = effect(arms[name], arms[BASES[0]], arms[BASES[1]], measure)
            few = not e["seeds"] or min(e["n"], e["n_base"]) < limit["min_n"]
            big = not few and abs(e["effect"]) >= limit["min_effect"] and abs(e["z"]) >= criteria["z_min"]
            want = spec["expect"].get(measure)
            if want is None:
                verdict = "side effect" if big else "-"
            elif few:
                verdict = "too few"
            else:
                side = e["up"] if want > 0 else e["down"]
                verdict = "moved" if big and e["effect"] * want > 0 and side >= criteria["min_agree"] else "not moved"
            found[measure] = {"arm": name, "measure": measure, "expect": {1: "up", -1: "down"}.get(want, ""), **e,
                              "verdict": verdict}
        groups = [[found[m]["verdict"] for m in group] for group in spec["need"]]
        arm = ("pass" if all("moved" in g for g in groups)
               else "too few" if any("moved" not in g and "too few" in g for g in groups) else "fail")
        rows += [{**r, "arm_verdict": arm} for r in found.values()]
    return rows


def report(rows: list[dict]) -> str:
    def num(x):
        return "" if x is None else f"{x:+.3g}" if abs(x) != math.inf else ("+inf" if x > 0 else "-inf")
    arms = {r["arm"]: r["arm_verdict"] for r in rows}
    head = md([{"arm": a, "verdict": v,
                "side effects": ", ".join(r["measure"] for r in rows if r["arm"] == a and r["verdict"] == "side effect")}
               for a, v in arms.items()])
    body = md([{"arm": r["arm"], "measure": r["measure"], "expect": r["expect"], "effect": num(r.get("effect")),
                "noise sd": num(r.get("noise_sd")), "z": num(r.get("z")), "seeds up/down": f"{r.get('up', 0)}/{r.get('down', 0)}",
                "n": r["n"], "n base": r["n_base"], "verdict": r["verdict"]} for r in rows])
    return f"# Persona check\n\n{head}\n{body}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--criteria", default=str(Path(__file__).resolve().parents[1] / "criteria.yaml"))
    ap.add_argument("--out")
    args = ap.parse_args()
    text = report(judge(arms_of(args.run_dirs), yaml.safe_load(Path(args.criteria).read_text())))
    if args.out:
        Path(args.out).write_text(text)
    print(text)


if __name__ == "__main__":
    main()
