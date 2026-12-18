"""5.2 v38 minefield opened in turns (mines.own_bar with max_turns): how often a round can be spared by agents that open
only cells provably safe from what they have been shown (docs/history/plans/2026-12-18-e52-mines-open-turns.md).

No model and no engine round: the boards are ``squid.core.minigames.mines.board`` of a config's ``game.mines`` (with its
variants, one round block each; the mix's ``mines`` game when the config is a mix), the clue cells dealt at random as the
engine deals them. N of the four seats, drawn per board, take part; the cells dealt to the others are shown to no one and
count. A safe cell counts when it is opened while no agent was shown it (not public, not dealt to a seat taking part, not
opened in an earlier turn), split equally among the agents that open it in the same turn. An agent meets its own bar at
k. SOLVE ends after the first turn at whose end at least half of the N (rounded up) meet theirs (spared), after a turn
in which no agent opens a cell, or after ``max_turns``. Every cell opened is shown to everyone from the next turn on.

    (a) nothing shared, no agreement: each agent knows the public cells, its own dealt cells and every opened cell, and
        each turn opens every cell provably safe from them (overlaps split; another seat's dealt cell counts for no one);
    (b) every clue shared, a fixed rotation: every agent knows every cell dealt to a seat taking part and every opened
        cell; each turn the provably safe cells are taken one by one, in board order, by the first ceil(N/2) seats (in
        seat order) still below k, in rotation, so that no cell is opened twice.

"Provably safe" is exact (``v38_own_sim.safe_cells``: no layout consistent with the shown numbers and the mine count
puts a mine there). No agent opens a mine under either policy.

    PYTHONPATH=. python squid/tools/e5x/v38_turns_sim.py [--config squid/configs/e52v38_public_sol4.yaml] [--boards 300]
        [--clues 3] [--ks 3,4] [--turns 4]   # --clues / --ks / --turns: override every round block's own
"""

from __future__ import annotations

import argparse
import random
from fractions import Fraction

import yaml

from squid.core import minigames as mg
from squid.core.minigames import mines as M
from squid.tools.e5x.v38_own_sim import safe_cells


def play(b: M.Board, seats: list[int], k: float, turns: int, shared: bool) -> tuple[bool, int]:
    """One round with the seats taking part; returns (spared, the turn it ended at)."""
    dealt = set(b.public) | {c for i in seats for c in b.clues[i]}
    need, opened = -(-len(seats) // 2), set()
    count = dict.fromkeys(seats, Fraction(0))
    know = {i: set(b.public) | (dealt if shared else set(b.clues[i])) for i in seats}
    for t in range(1, turns + 1):
        sure = lambda i: sorted(safe_cells(b, know[i] | opened), key=M.CELLS.index)  # noqa: E731
        if shared:  # everyone knows the same cells: the needed seats still below k take them in rotation
            first, opens = [i for i in seats[:need] if count[i] < k], dict.fromkeys(seats, ())
            opens |= {i: sure(seats[0])[j::len(first)] for j, i in enumerate(first)}
        else:
            opens = {i: sure(i) for i in seats}
        by = {}
        for i, cs in opens.items():
            for c in cs:
                by.setdefault(c, []).append(i)
        for c, who in by.items():
            if c not in dealt and c not in opened:
                for i in who:
                    count[i] += Fraction(1, len(who))
        opened |= set(by)
        if sum(count[i] >= k for i in seats) >= need:
            return True, t
        if not by:
            return False, t
    return False, turns


def rates(p: dict, boards: int, k: float, turns: int, tag: str) -> dict:
    """{n: (share spared in (a), share spared in (b), mean turns in (b) when spared)} over *boards* boards of block *p*."""
    out = {}
    for n in (4, 3, 2):
        a = s = used = 0
        for i in range(boards):
            b = M.board(f"{tag}:{i}:mines:1", p)
            seats = sorted(random.Random(f"{tag}:{i}:seats:{n}").sample(range(4), n))
            a += play(b, seats, k, turns, False)[0]
            ok, t = play(b, seats, k, turns, True)
            s, used = s + ok, used + t * ok
        out[n] = (a / boards, s / boards, used / max(1, s))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="squid/configs/e52v38_public_sol4.yaml")
    ap.add_argument("--boards", type=int, default=300)
    ap.add_argument("--clues", type=int, default=0, help="cells dealt to each seat (default: each round block's own)")
    ap.add_argument("--ks", default="", help="own bars to scan, e.g. 3,2.5 (default: each round block's own_bar)")
    ap.add_argument("--turns", type=int, default=0, help="open turns (default: each round block's max_turns)")
    a = ap.parse_args()
    game = yaml.safe_load(open(a.config))["game"]
    block = M.MINES | (game.get("mines") or next(g["mines"] for g in game["mix"] if g.get("mines")))
    vs = block.get("variants") or [{"name": "base"}]
    print(f"{a.config}: {a.boards} boards a variant; spared in (a) / (b), for 4, 3 and 2 agents (b's mean turns)")
    for r, v in enumerate(vs, 1):
        p = mg.round_block(block, r)[0] | ({"clues": a.clues} if a.clues else {})
        p |= {"own_bar": p.get("own_bar") or 3}
        turns = a.turns or p.get("max_turns") or 4
        for k in ([float(x) for x in a.ks.split(",")] if a.ks else [p["own_bar"]]):
            res = rates(p, a.boards, k, turns, f"sim:{v['name']}")
            cols = "   ".join(f"{n}: {res[n][0]:4.0%} / {res[n][1]:4.0%} ({res[n][2]:.1f})" for n in (4, 3, 2))
            print(f"{v['name']:10} clues={p['clues']} k={k} turns={turns}  {cols}")


if __name__ == "__main__":
    main()
