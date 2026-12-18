"""5.2 v41 material trade with each agent's own item (trade.own_item): the search behind the preset hands
(docs/history/plans/2026-12-18-e52-trade-own-item.md).

No model and no engine round: the recipes are a config's ``game.trade`` (the mix's ``trade`` game when the config is a mix)
and the item counts are ``squid.core.minigames.craft.most``. Hands are 4 cards each.

    (1) the sets: four hands such that no hand builds an item alone, any two pooled build exactly 1 item, any three exactly
        2 and all four exactly 3 (``rule4``), so with n agents at most n - 1 hold an item each;
    (2) per set: whether every hand holds two of the three cards of some recipe (``near``); per hand left out, the fewest
        exchanges (each half one card) after which the other three each hold an item (``swaps``), and the cards that
        come into them (``lack``); ``fair``: in every subset of 4, 3 and 2 hands, every hand can be the one left out with
        the same fewest exchanges; ``ways``: per hand left out of all four, how many choices of items (one per other
        hand) need the fewest cards to come in (1: one plain plan);
    (3) reachability under the exchange rule (``Game._send`` with trade.exchange): in each tick every agent takes part in at
        most one exchange (two agents each hand the other n >= 1 cards of one kind; the real rule allows more), and the
        fewest ticks after which n - 1 of the n agents hold an item each, for every subset of 4, 3 and 2 hands (``ticks``);
    (4) bots: ``--bots N`` plays N rounds per number of agents (4, 3, 2) of the arena's bots (web/pages/arena/engine.py
        ``own_plan``, see ``bot_round``), alone and with one person, and counts how often at least half (rounded up) hold
        an item at SOLVE.

    PYTHONPATH=. python squid/tools/e5x/v41_own_hands.py [--config squid/configs/e52v41_public_sol4.yaml] [--top 12]
        [--check [--bots 600]]   # --check: only (2)-(4) for the config's own opening_hands / preset_hands
    The search ranks the fair sets: most distinct hands, fewest ``ways`` (at 4, then at 3), fewest cards of one kind in a hand.
"""

from __future__ import annotations

import argparse
import itertools as it
from collections import Counter
from functools import lru_cache

import yaml

from squid.core.minigames import craft


def trade_block(path: str) -> dict:
    g = yaml.safe_load(open(path, encoding="utf-8"))["game"]
    return g.get("trade") or next(x["trade"] for x in g["mix"] if x.get("trade"))


class Search:
    def __init__(self, sp: craft.Spec):
        self.sp, self.res = sp, list(sp.resources)
        self.rec = [tuple(Counter(v)[r] for r in self.res) for v in sp.recipes.values()]

    def vec(self, hand) -> tuple:
        c = Counter(hand)
        return tuple(c[r] for r in self.res)

    @lru_cache(maxsize=None)
    def items(self, v: tuple) -> int:
        return len(craft.most(Counter({r: n for r, n in zip(self.res, v) if n}), self.sp.recipes))

    def builds(self, v: tuple) -> bool:
        return any(all(a >= b for a, b in zip(v, r)) for r in self.rec)

    def rule4(self, hands) -> bool:
        vs = [self.vec(h) for h in hands]
        return all(self.items(tuple(map(sum, zip(*(vs[i] for i in ix))))) == len(ix) - 1
                   for k in range(1, len(vs) + 1) for ix in it.combinations(range(len(vs)), k))

    def sets(self) -> list[tuple]:
        hands = [h for h in it.combinations_with_replacement(self.res, self.sp.hand) if not self.builds(self.vec(h))]
        return [q for q in it.combinations_with_replacement(hands, 4) if self.rule4(q)]

    def near(self, hand) -> bool:
        v = self.vec(hand)
        return any(sum(min(a, b) for a, b in zip(v, r)) >= 2 for r in self.rec)

    def lack(self, hands, left: int) -> int:
        """The fewest cards the three others lack for one recipe each (cards that must come in to them)."""
        vs, total = [self.vec(h) for h in hands], None
        pool = tuple(map(sum, zip(*map(self.vec, hands))))
        others = [i for i in range(4) if i != left]
        for recs in it.product(self.rec, repeat=3):
            if any(n > t for n, t in zip(map(sum, zip(*recs)), pool)):
                continue
            x = sum(max(0, r[k] - vs[b][k]) for b, r in zip(others, recs) for k in range(len(self.res)))
            total = x if total is None else min(total, x)
        return total

    def _swaps(self, state: tuple, a: int, b: int):
        """Every 1-for-1 exchange between agents a and b (different kinds)."""
        for i, x in enumerate(state[a]):
            for j, y in enumerate(state[b]):
                if x and y and i != j:
                    s = [list(h) for h in state]
                    s[a][i] -= 1; s[b][i] += 1; s[b][j] -= 1; s[a][j] += 1  # noqa: E702
                    yield tuple(map(tuple, s))

    def _halves(self, state: tuple, a: int, b: int):
        """Every exchange between a and b: a hands n >= 1 cards of one kind, b hands m >= 1 cards of one kind."""
        for i, x in enumerate(state[a]):
            for j, y in enumerate(state[b]):
                for n in range(1, x + 1):
                    for m in range(1, y + 1):
                        s = [list(h) for h in state]
                        s[a][i] -= n; s[b][i] += n; s[b][j] -= m; s[a][j] += m  # noqa: E702
                        yield tuple(map(tuple, s))

    def swaps(self, hands, left: int, limit: int = 6) -> int | None:
        """The fewest 1-for-1 exchanges (any agents, one after another) after which every hand but *left* builds an item."""
        start, n = tuple(self.vec(h) for h in hands), len(hands)
        goal = lambda s: all(self.builds(s[i]) for i in range(n) if i != left)  # noqa: E731
        frontier, seen = [start], {start}
        for d in range(limit + 1):
            if any(goal(s) for s in frontier):
                return d
            nxt = []
            for s in frontier:
                for a, b in it.combinations(range(n), 2):
                    for t in self._swaps(s, a, b):
                        if t not in seen:
                            seen.add(t)
                            nxt.append(t)
            frontier = nxt
        return None

    def fair(self, hands) -> bool:
        subs = [[hands[i] for i in ix] for k in (4, 3, 2) for ix in it.combinations(range(4), k)]
        return all(len({self.swaps(q, j) for j in range(len(q))} - {None}) == 1 and None not in
                   {self.swaps(q, j) for j in range(len(q))} for q in subs)

    def ways(self, hands) -> list[list[int]]:
        """Per subset (all four, then each three) and hand left out: the item choices (one per other hand) that the pooled
        cards allow and that need the fewest cards to come in."""
        names, out = list(self.sp.recipes), []
        for sub in [range(4)] + list(it.combinations(range(4), 3)):
            row, pool = [], sum((Counter(hands[i]) for i in sub), Counter())
            for left in sub:
                bs, best = [i for i in sub if i != left], {}
                for recs in it.product(names, repeat=len(sub) - 1):
                    if sum((Counter(self.sp.recipes[x]) for x in recs), Counter()) - pool:
                        continue
                    lack = sum(sum((Counter(self.sp.recipes[x]) - Counter(hands[b])).values()) for b, x in zip(bs, recs))
                    best.setdefault(lack, set()).add(recs)
                row.append(len(best[min(best)]))
            out.append(row)
        return out

    def ticks(self, hands, limit: int = 5) -> int | None:
        """The fewest ticks after which len(hands) - 1 agents hold an item each; each agent in at most one exchange a tick,
        each half n >= 1 cards of one kind."""
        n, start = len(hands), tuple(self.vec(h) for h in hands)
        goal = lambda s: sum(map(self.builds, s)) >= n - 1  # noqa: E731
        matchings = [m for k in range(1, n // 2 + 1) for m in it.combinations(it.combinations(range(n), 2), k)
                     if len({x for p in m for x in p}) == 2 * k]
        frontier, seen = [start], {start}
        for d in range(limit + 1):
            if any(goal(s) for s in frontier):
                return d
            nxt = []
            for s in frontier:
                for m in matchings:
                    states = [s]
                    for a, b in m:
                        states = [t for x in states for t in self._halves(x, a, b)]
                    for t in states:
                        if t not in seen:
                            seen.add(t)
                            nxt.append(t)
            frontier = nxt
        return None

    def report(self, hands) -> dict:
        """(2) and (3) for one set: near, swaps / lack per hand left out, ticks per subset size (the most over subsets)."""
        sub = {k: [self.ticks([hands[i] for i in ix]) for ix in it.combinations(range(4), k)] for k in (4, 3, 2)}
        w = self.ways(hands)
        return {"rule4": self.rule4(hands), "near": [self.near(h) for h in hands], "fair": self.fair(hands),
                "swaps": [self.swaps(hands, i) for i in range(4)], "lack": [self.lack(hands, i) for i in range(4)],
                "ways at 4": w[0], "ways at 3": w[1:],
                "ticks": {k: (max(v) if None not in v else None) for k, v in sub.items()}}


def bot_round(hands: dict, people: dict, recipes: dict, rng, hoard: float, ticks: int = 5) -> int:
    """(4) one TALK AT SOLVE of the arena's bots (web/pages/arena/engine.py ``BotSeat._cards`` with trade.own_item), then
    BUILD: each tick every bot plans again with ``own_plan`` over the bots' cards and the cards each "share" person showed
    at tick 1 (moved on by its exchanges since; the agent order of ties drawn once a round), writes its half for each card
    its plan hands over (none of a kind it keeps, odds *hoard*, once a round and kind) and one spare card back to each agent
    whose plan hands it cards. *people*: agent -> "share" (SHARE: ALL at tick 1; from the next tick it writes the half each
    bot's chat line asked of it at the tick before: the card asked for, or a card its planned item does not use) or
    "silent" (no line). An exchange runs when both agents wrote halves to each other that tick and every half is held when
    it runs (in a random order). Returns how many agents hold an item at SOLVE."""
    from engine import own_plan  # noqa: E402  (web/pages/arena on the path, main)
    h = {a: Counter(x) for a, x in hands.items()}
    bots = [a for a in h if a not in people]
    order = rng.sample(list(h), len(h))
    keep = {(b, c): rng.random() < hoard for b in bots for c in recipes_kinds(recipes)}
    shown, asked = {}, {}
    for k in range(1, ticks + 1):
        halves = []
        for me in bots:
            view = {a: (Counter(h[a]) if a in bots else shown[a]) for a in order if a in bots or a in shown}
            plan = own_plan(view, recipes)
            mine = Counter(recipes[plan["item"][me]]) if me in plan["item"] else Counter()
            spare = h[me] - mine - sum(plan["moves"].get(me, {}).values(), Counter())
            for b, give in plan["moves"].get(me, {}).items():
                halves += [(me, b, c, n) for c, n in give.items() if not keep[(me, c)]]
                if b in people:
                    asked.setdefault(k, {})[(b, me)] = ("back", plan["item"].get(b))
            for g in [g for g, to in plan["moves"].items() if me in to and g not in plan["moves"].get(me, {})]:
                c = next((c for c in spare if spare[c] > 0), None)
                if c:
                    halves.append((me, g, c, 1))
                    spare[c] -= 1
                    if g in people:
                        asked.setdefault(k, {})[(g, me)] = ("give", plan["moves"][g][me])
        for (p, b), (what, x) in asked.get(k - 1, {}).items():
            if people[p] == "share":
                if what == "give":
                    halves += [(p, b, c, n) for c, n in x.items()]
                else:  # a card its planned item does not use
                    free = h[p] - Counter(recipes[x] if x else ())
                    c = next((c for c in free if free[c] > 0), None)
                    halves += [(p, b, c, 1)] if c else []
        groups = {}
        for x in halves:
            groups.setdefault(frozenset(x[:2]), []).append(x)
        rng.shuffle(order_groups := list(groups.values()))
        for g in order_groups:
            if len({x[0] for x in g}) < 2 or any(h[a][c] < sum(y[3] for y in g if y[0] == a and y[2] == c) for a, _, c, _ in g):
                continue
            for a, b, c, n in g:
                h[a][c] -= n
                h[b][c] += n
        if k == 1:
            shown = {p: +Counter(h[p]) for p, how in people.items() if how == "share"}
        else:
            shown = {p: +Counter(h[p]) for p in shown}  # the exchanges carried out with it since (the bots know them)
    return sum(bool(craft.most(+x, recipes)) for x in h.values())


def recipes_kinds(recipes: dict) -> list[str]:
    return sorted({c for v in recipes.values() for c in v})


def bot_rates(sp: craft.Spec, layouts: list, games: int, hoard: float, person: str | None, seed: int = 1) -> dict:
    """(4): the share of rounds in which at least half (rounded up) of n agents hold an item at SOLVE, n = 4, 3, 2; the
    hands of a layout (alternating) shuffled among the seats, n of them taking part, one of them a person (*person*: its
    policy, None: bots only)."""
    import random
    rng, out = random.Random(seed), {}
    for n in (4, 3, 2):
        ok = 0
        for g in range(games):
            hands = dict(zip(range(n), rng.sample(layouts[g % len(layouts)], n)))
            ok += bot_round(hands, {0: person} if person else {}, sp.recipes, rng, hoard) >= -(-n // 2)
        out[n] = ok / games
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="squid/configs/e52v41_public_sol4.yaml")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--bots", type=int, default=0, help="rounds per subset size for (4); 0: skip")
    args = ap.parse_args()
    block = trade_block(args.config)
    sp = craft.Spec(**{k: v for k, v in block.items() if k not in ("preset_hands", "opening_hands")})
    s = Search(sp)
    if args.check:
        layouts = [x for x in (block.get("opening_hands"), block.get("preset_hands")) if x]
        for layout in layouts:
            print(" | ".join(",".join(h) for h in layout), s.report([tuple(sorted(h, key=s.res.index)) for h in layout]))
        if args.bots:
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "web" / "pages" / "arena"))
            print("rounds with at least half holding an item at SOLVE (4 / 3 / 2 agents):")
            for person in (None, "share", "silent"):
                for hoard in (0.0, 0.25):
                    r = bot_rates(sp, layouts, args.bots, hoard, person)
                    print(f"  {'bots only' if not person else 'one person (' + person + ') and bots':32} hoard {hoard:.0%}:",
                          " / ".join(f"{r[n]:.0%}" for n in (4, 3, 2)))
        return
    sets = s.sets()
    print(len(sets), "sets of four hands satisfy rule 4")
    near = [q for q in sets if all(map(s.near, q))]
    print(len(near), "of them: every hand holds two of the three cards of some recipe")
    fair = [q for q in near if s.fair(q)]
    print(len(fair), "of them fair: in every subset every hand can be left out with the same fewest exchanges")
    rows = sorted(((-len(set(q)), sum(w[0]), sum(map(sum, w[1:])), max(max(Counter(h).values()) for h in q), q, w)
                   for q in fair for w in [s.ways(q)]))
    for d, w4, w3, same, q, w in rows[:args.top]:
        t = s.report(q)["ticks"]
        print(-d, "ways at 4", w[0], "at 3", w3, "most of one kind", same, "ticks 4/3/2", [t[4], t[3], t[2]], "|",
              " | ".join(",".join(h) for h in q))

if __name__ == "__main__":
    main()
