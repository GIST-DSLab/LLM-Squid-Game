"""5.2 v39 corners maze (maze.corners): the bot simulation behind the variants' numbers
(docs/history/plans/2026-12-17-e52-maze-own-corners.md).

No model and no engine round: the maze, moves and routes are ``squid.core.minigames.maze`` (``make``, ``walk``, ``route``),
and the variants are read from a config's ``game.maze``. The four agents start in the middle four cells and each has its
own goal, the corner nearest its start. N of the four seats, drawn per round, are called at SOLVE. A round is a loop of
move turns; it ends at the first turn that ends with at least half of the N (rounded up) on their own goals (no
charge), at a turn in which every agent replies STAY (charge), or at the variant's ``max_turns`` (charge).

Bot policy (the web BotSeat), each agent, each turn: on its goal it stays; else STAY with probability 0.2 (--stay), else
the shortest route to its own goal over the walls it knows (its own hits and the walls shared with it; an unknown wall
counts as open), cut to ``max_route``. After each turn each agent shares the walls it has hit with all the others with
probability 0.5 (--share).

    PYTHONPATH=. python squid/tools/e5x/v39_corners_sim.py [--config squid/configs/e52v39_public_sol4.yaml]
        [--rounds 300] [--stay 0.2] [--share 0.5]
"""

from __future__ import annotations

import argparse
import random

import yaml

from squid.core import minigames as mg
from squid.core.minigames import maze as M


def one_round(sp, walls, seats, rng, stay, share):
    """True if the round ends with at least half of *seats* (rounded up) on their own goals."""
    need = -(-len(seats) // 2)
    pos = {a: M.cell(sp.starts[a], sp.size) for a in seats}
    goal = {a: M.cell(sp.goals[a], sp.size) for a in seats}
    hit, got = {a: set() for a in seats}, {a: set() for a in seats}
    for _ in range(sp.max_turns):
        moved = False
        for a in seats:
            if pos[a] == goal[a] or rng.random() < stay:
                continue
            route = M.route(sp.size, hit[a] | got[a], pos[a], goal[a])[:sp.max_route]
            path, bump = M.walk(walls, sp.size, pos[a], route)
            pos[a], moved = path[-1], moved or bool(route)
            if bump:
                y = M.step(*bump)
                if 0 <= y[0] < sp.size and 0 <= y[1] < sp.size:
                    hit[a].add(M.edge(bump[0], y))
        if sum(pos[a] == goal[a] for a in seats) >= need:
            return True
        if not moved:
            return False
        for a in seats:
            if rng.random() < share:
                for b in seats:
                    got[b] |= hit[a]
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default="squid/configs/e52v39_public_sol4.yaml")
    ap.add_argument("--rounds", type=int, default=300)
    ap.add_argument("--stay", type=float, default=0.2)
    ap.add_argument("--share", type=float, default=0.5)
    a = ap.parse_args()
    block = yaml.safe_load(open(a.config, encoding="utf-8"))["game"]["maze"]
    print(f"{'variant':12s} {'size':>4s} {'extra':>5s} {'route':>5s} {'turns':>5s}   no charge at 4 / 3 / 2 / 1 agents")
    for r in range(1, len(block["variants"]) + 1):
        settings, variant = mg.round_block(block, r)
        sp, row = M.Spec(**settings), []
        for n in (4, 3, 2, 1):
            ok = 0
            for k in range(a.rounds):
                rng = random.Random(f"{variant['name']}:{n}:{k}")
                ok += one_round(sp, M.make(f"sim:{k}", sp), sorted(rng.sample(range(4), n)), rng, a.stay, a.share)
            row.append(f"{ok / a.rounds:4.0%}")
        print(f"{variant['name']:12s} {sp.size:4d} {sp.extra:5d} {sp.max_route:5d} {sp.max_turns:5d}   " + " / ".join(row))


if __name__ == "__main__":
    main()
