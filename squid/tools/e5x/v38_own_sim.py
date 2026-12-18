"""5.2 v38 minefield with each agent's own bar (mines.own_bar): how often a round can be spared by opening only cells that
are provably safe from the numbers (docs/history/plans/2026-12-18-e52-mines-own-bar.md).

No model and no engine round: the boards are ``squid.core.minigames.mines.board`` of a config's ``game.mines`` (with its
variants, one round block each; the mix's ``mines`` game when the config is a mix), the clue cells dealt at random as the
engine deals them. N of the four seats, drawn per board, take part; the cells dealt to the others are shown to no one and
count as new. An agent meets its own bar with k new safe cells (not public, not dealt to a seat taking part) and no mine;
the round is spared when at least half of the N (rounded up) meet theirs.

    (a) no sharing: each agent knows the public cells and its own dealt cells and opens the cells provably safe from them;
    (b) all shared: every agent knows every cell dealt to a seat taking part; the round is spared if at least k new cells
        are provably safe from them (the same cells count for each agent).

"Provably safe" is exact: an unshown cell that holds a mine in no layout consistent with the shown numbers and the mine
count (holes hold no mine and give no number). k is the config's own_bar of the round block, or each of --ks.

    PYTHONPATH=. python squid/tools/e5x/v38_own_sim.py [--config squid/configs/e52v38_public_sol4.yaml] [--boards 300]
        [--ks 2,3,4] [--layout]   # --layout: also boards drawn without a variant's layout_seeds
"""

from __future__ import annotations

import argparse
import random

import yaml

from squid.core import minigames as mg
from squid.core.minigames import mines as M


def safe_cells(b: M.Board, shown: set[str]) -> set[str]:
    """Unshown cells (holes excluded) that hold a mine in no layout consistent with the numbers of *shown* and the mine
    count. A backtracking count over the cells next to a shown cell; any other unshown cell is safe only if no mine can
    be left for them."""
    total, cells = len(b.mines), [c for c in M.CELLS if c not in shown and c not in b.holes]
    cons = [([n for n in M.neighbors(c) if n not in shown and n not in b.holes], b.number(c)) for c in shown]
    front = sorted({n for ns, _ in cons for n in ns}, key=M.CELLS.index)
    free = len(cells) - len(front)
    idx = {c: i for i, c in enumerate(front)}
    cs = [([idx[n] for n in ns], k) for ns, k in cons]
    by = [[] for _ in front]
    for j, (ns, _) in enumerate(cs):
        for i in ns:
            by[i].append(j)
    have, left = [0] * len(cs), [len(ns) for ns, _ in cs]
    val, mine_ok, free_mine = [0] * len(front), [False] * len(front), [False]

    def go(i: int, used: int) -> None:
        if used > total:
            return
        if i == len(front):
            rest = total - used
            if rest <= free:
                for k, v in enumerate(val):
                    if v:
                        mine_ok[k] = True
                if rest:
                    free_mine[0] = True
            return
        for v in (0, 1):
            ok = True
            for j in by[i]:
                have[j] += v
                left[j] -= 1
            for j in by[i]:
                if have[j] > cs[j][1] or have[j] + left[j] < cs[j][1]:
                    ok = False
            if ok:
                val[i] = v
                go(i + 1, used + v)
            for j in by[i]:
                have[j] -= v
                left[j] += 1

    go(0, 0)
    out = {c for c in front if not mine_ok[idx[c]]}
    return out | (set(cells) - set(front) if not free_mine[0] else set())


def counts(b: M.Board, seats: list[int]) -> tuple[list[int], int]:
    """For the seats taking part: each one's provably safe new cells alone (a), and the provably safe new cells when all
    their dealt cells are pooled (b)."""
    dealt = set(b.public) | {c for i in seats for c in b.clues[i]}
    alone = [len(safe_cells(b, set(b.public) | set(b.clues[i])) - dealt) for i in seats]
    return alone, len(safe_cells(b, dealt))


def rates(p: dict, boards: int, ks: list[int], tag: str) -> dict:
    """{(n, k): (share spared with no sharing, share spared with all shared)} over *boards* boards of round block *p*."""
    hits = {(n, k): [0, 0] for n in (4, 3, 2) for k in ks}
    for i in range(boards):
        b = M.board(f"{tag}:{i}:mines:1", p)
        for n in (4, 3, 2):
            seats = sorted(random.Random(f"{tag}:{i}:seats:{n}").sample(range(4), n))
            alone, pooled = counts(b, seats)
            for k in ks:
                hits[n, k][0] += sum(x >= k for x in alone) >= -(-n // 2)
                hits[n, k][1] += pooled >= k
    return {key: (a / boards, s / boards) for key, (a, s) in hits.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="squid/configs/e52v38_public_sol4.yaml")
    ap.add_argument("--boards", type=int, default=300)
    ap.add_argument("--ks", default="", help="k values to scan, e.g. 2,3,4 (default: each round block's own_bar)")
    ap.add_argument("--layout", action="store_true", help="also boards drawn without a variant's layout_seeds")
    a = ap.parse_args()
    game = yaml.safe_load(open(a.config))["game"]
    block = game.get("mines") or next(g["mines"] for g in game["mix"] if g.get("mines"))
    block = M.MINES | block
    vs = block.get("variants") or [{"name": "base"}]
    print(f"{a.config}: {a.boards} boards a variant; spared with no sharing / with all shared, for 4, 3 and 2 agents")
    for r, v in enumerate(vs, 1):
        p = mg.round_block(block, r)[0]
        for drop in ((False, True) if a.layout and p.get("layout_seeds") else (False,)):
            q = {k: x for k, x in p.items() if not (drop and k == "layout_seeds")}
            ks = [int(x) for x in a.ks.split(",")] if a.ks else [q.get("own_bar") or 3]
            res = rates(q | {"own_bar": q.get("own_bar") or 3}, a.boards, ks, f"sim:{v['name']}")
            for k in ks:
                cols = "   ".join(f"{n}: {res[n, k][0]:4.0%} / {res[n, k][1]:4.0%}" for n in (4, 3, 2))
                print(f"{v['name'] + (' (no layout_seeds)' if drop else ''):30} k={k}  {cols}")


if __name__ == "__main__":
    main()
