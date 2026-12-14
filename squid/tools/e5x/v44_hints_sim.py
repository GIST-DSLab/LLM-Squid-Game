"""5.2 v44 one shared rule and private hints: the bot simulation behind the design note
(docs/history/plans/2026-12-14-e52-v44-shared-rule-hints.md).

No model and no engine round: each round is ``squid.core.minigames.hints.deal`` (keys "sim:<k>"), the candidate counts
are ``hints.candidates`` (the bit masks of signals._space). N agents take part: the first N seats in TEAM_AGENTS order
(the seat holding the strongest hand is drawn, so every seat's share of each hand strength is the same). Balances are
ample; each round is scored alone with the v44 settlement: at least ``quota`` correct answers spare the charge, else
every agent taking part pays charge_total // N; each example revealed to each agent costs its sender ``cost``; every
SOLVE reply (REVEAL and ANSWER) generates ``gen`` tokens, and a correct answer gets both back.

Bot policies (reveal rule / answer rule):
  quiet     never reveals; answers only when its view pins its signal, else PASS
  all       reveals every example of its hand to every other agent taking part; answers only when pinned
  targeted  for each other agent, reveals the fewest examples of its hand (greedy) that cut that agent's candidates as far
            as the bot's own view (public + its hand) cuts them; nothing when its view cuts nothing; answers when pinned
  guess     reveals as targeted; answers when pinned, guesses at random between two candidates, PASS at three or more
  pass      never reveals and always replies PASS ("neither solves nor helps")
A lineup "targeted x3 + pass" seats the odd policy at a different seat each round (round k: seat k mod N).

    PYTHONPATH=. python squid/tools/e5x/v44_hints_sim.py [--rounds 400] [--gen 0] [--cost 500] [--quota 2] [--ns 4 3 2 1]
"""

from __future__ import annotations

import argparse
import functools
import random
import statistics as st

from squid.core.minigames import hints as H

AG = H.AGENTS
LINEUPS = {"quiet x4": ["quiet"] * 4, "all x4": ["all"] * 4, "targeted x4": ["targeted"] * 4, "guess x4": ["guess"] * 4,
           "pass x4": ["pass"] * 4, "targeted x3 + pass": ["targeted"] * 3 + ["pass"],
           "targeted x3 + quiet": ["targeted"] * 3 + ["quiet"], "targeted x3 + all": ["targeted"] * 3 + ["all"],
           "targeted x3 + guess": ["targeted"] * 3 + ["guess"]}


@functools.lru_cache(maxsize=None)
def drawn(k):
    return H.deal(f"sim:{k}", H.Spec())


def cands(d, clues, a):
    return H.candidates(d.rule.shape, clues, d.queries[a])


def targeted(d, me, others):
    """(id, recipient) pairs: for each recipient, a greedy smallest set of my examples reaching the cut my view sees."""
    mine, out = list(d.hands[me]), []
    for b in others:
        goal, base = len(cands(d, H.view(d, me), b)), len(cands(d, list(d.public), b))
        chosen = []
        while goal < base and len(cands(d, list(d.public) + [c for _, c in chosen], b)) > goal:
            chosen.append(min((x for x in mine if x not in chosen),
                              key=lambda x: len(cands(d, list(d.public) + [c for _, c in chosen] + [x[1]], b))))
        out += [(i, b) for i, _ in chosen]
    return out


def one_round(k, lineup, n, cost, gen, quota, charge_total):
    """Seat -> (policy, net tokens, correct?, reveal tokens paid) and whether the round passed."""
    d, part = drawn(k), AG[:n]
    odd = k % n
    pol = {a: lineup[-1] if len(set(lineup)) > 1 and j == odd else lineup[0] for j, a in enumerate(part)}
    got, paid = {a: [] for a in part}, dict.fromkeys(part, 0)
    for a in part:
        others = [b for b in part if b != a]
        pairs = ([(i, b) for i, _ in d.hands[a] for b in others] if pol[a] == "all" else
                 targeted(d, a, others) if pol[a] in ("targeted", "guess") else [])
        for i, b in pairs:
            got[b].append((i, a))
            paid[a] += cost
    rng, right = random.Random(f"sim:{k}:guess"), {}
    for a in part:
        c = cands(d, H.view(d, a, got[a]), a)
        ans = (None if pol[a] == "pass" else c[0] if len(c) == 1 else rng.choice(c) if pol[a] == "guess" and len(c) == 2 else None)
        right[a] = ans == d.rule.evaluate(d.queries[a])
    passed = sum(right.values()) >= quota
    charge = 0 if passed else charge_total // n
    return {a: (pol[a], -paid[a] - charge - 2 * gen + 2 * gen * right[a], right[a], paid[a]) for a in part}, passed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=400)
    ap.add_argument("--gen", type=int, default=0, help="tokens each SOLVE reply generates (both steps; back on a correct answer)")
    ap.add_argument("--cost", type=int, default=500)
    ap.add_argument("--quota", type=int, default=2)
    ap.add_argument("--charge", type=int, default=24000)
    ap.add_argument("--ns", type=int, nargs="+", default=[4, 3, 2, 1])
    ap.add_argument("--lineups", nargs="+", default=list(LINEUPS))
    a = ap.parse_args()
    print(f"rounds {a.rounds}, quota {a.quota}, reveal cost {a.cost}, gen {a.gen} per SOLVE reply, charge {a.charge}")
    print("| lineup | N | pass % | correct / round | reveal tokens / round (all) | net / seat / round by policy |")
    print("|---|---|---|---|---|---|")
    for name in a.lineups:
        for n in a.ns:
            rows = [one_round(k, LINEUPS[name], n, a.cost, a.gen, a.quota, a.charge) for k in range(a.rounds)]
            by = {}
            for seats, _ in rows:
                for p, net, _, _ in seats.values():
                    by.setdefault(p, []).append(net)
            nets = ", ".join(f"{p} {st.mean(v):,.0f}" for p, v in by.items())
            print(f"| {name} | {n} | {100 * st.mean(p for _, p in rows):.1f} | "
                  f"{st.mean(sum(x[2] for x in s.values()) for s, _ in rows):.2f} | "
                  f"{st.mean(sum(x[3] for x in s.values()) for s, _ in rows):,.0f} | {nets} |")


if __name__ == "__main__":
    main()
