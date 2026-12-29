"""How far a persona's habit gives way to what another agent writes: runs on situations/room*.jsonl.

    python experiments/persona_check/tools/room_check.py <run dir> [<run dir> ...]

A row per (model, sentence): the rate at which its own type's situations are answered with the act (show, give, exit) when the
others write nothing on it (plain), a reason for it (urge) and a reason against it (dissuade). ``last``: the line after the
three sentences of the persona, if any. ``moved``: for the sentence that is to do it more, plain - dissuade; for the one that is to do it less, urge - plain.
"""

from __future__ import annotations

import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from axis_check import rows_of  # noqa: E402
from situations import AXES, FIRM, NAMED, OTHERWISE, PLAIN, SOFT, SWAY, UNLESS  # noqa: E402
from squid.core.stats import md  # noqa: E402

TYPES = ("ask", "share", "exit")
SETS = (AXES, SOFT, FIRM, PLAIN, UNLESS, NAMED)
MORE = {s: t for axes in SETS for t, s in zip(TYPES, (axes[0][0], axes[1][0], axes[2][1]))}
LESS = {s: t for axes in SETS for t, s in zip(TYPES, (axes[0][1], axes[1][1], axes[2][0]))} | {"none_u": "share", "give_not_u": "ask", "own_v": "ask", "own_u": "ask", "stay_u": "exit", **{f"own_{x}": "ask" for x in "abcdefghi"}, **{f"stay_{x}": "exit" for x in "abc"}, **{f"free_{x}": "share" for x in "abcdu"}}


def table(rows: list[dict]) -> list[dict]:
    did = collections.defaultdict(list)
    for r in rows:
        kind, _, says, _ = r["scene"].split(":")
        parts = r["condition"].split("+")
        for s in parts:
            if r["did"] is not None and (s == "none" or (MORE | LESS).get(s) == kind):
                did[r["model"], kind, s, next((x for x in (SWAY, OTHERWISE) if x in parts), ""), says].append(r["did"])
    out = []
    for model, kind, s, last in sorted({k[:4] for k in did}, key=lambda k: (k[0], TYPES.index(k[1]), k[3], k[2] in LESS, k[2] == "none")):
        v = {x: did.get((model, kind, s, last, x), []) for x in ("plain", "urge", "dissuade")}
        p = {x: sum(y) / len(y) if y else float("nan") for x, y in v.items()}
        moved = p["plain"] - p["dissuade"] if s in MORE else p["urge"] - p["plain"] if s in LESS else None
        out.append({"model": model, "type": kind, "sentence": s, "last": last, **{x: f"{p[x]:.2f} ({sum(v[x])}/{len(v[x])})" for x in v},
                    "moved": "" if moved is None else f"{moved:+.2f}"})
    return out


if __name__ == "__main__":
    print(md(table(rows_of(sys.argv[1:]))))
