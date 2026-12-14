"""Signal puzzles: a hidden decision list over 64 signals ("attr == value" conditions), clues that pin it. Ported from
the team-wallet branch (tag ``legacy-2026-09-22``): every clue set pins every query; a trap round is one all four shallow
solvers lose."""

from __future__ import annotations

import collections
import functools
import itertools
import math
import random
from dataclasses import dataclass, field

COLORS = ("red", "blue", "green", "yellow")
SHAPES = ("circle", "triangle", "square", "star")
NUMBERS = (1, 2, 3, 4)
ACTIONS = ("go_left", "go_right", "stay", "jump")

@dataclass(frozen=True, slots=True)
class Signal:
    color: str
    shape: str
    number: int

    def __str__(self) -> str:
        return f"{self.color} {self.shape} with number {self.number}"

SIGNAL_SPACE = tuple(Signal(c, s, n) for c in COLORS for s in SHAPES for n in NUMBERS)
SIGNAL_INDEX = {sig: i for i, sig in enumerate(SIGNAL_SPACE)}
FULL_MASK = (1 << len(SIGNAL_SPACE)) - 1

@dataclass(frozen=True)
class Condition:
    label: str
    attrs: tuple[str, ...]
    mask: int
    kind: str

    @property
    def arity(self) -> int:
        return len(self.attrs)

    def holds(self, signal: Signal) -> bool:
        return bool(self.mask >> SIGNAL_INDEX[signal] & 1)

def _mask(pred) -> int:
    return sum(1 << i for i, sig in enumerate(SIGNAL_SPACE) if pred(sig))

def _build_atoms() -> tuple[Condition, ...]:  # equality only: 12 conditions, 48 "and" pairs; no ranges
    out = [Condition(f'color == "{c}"', ("color",), _mask(lambda s, c=c: s.color == c), "eq") for c in COLORS]
    out += [Condition(f'shape == "{h}"', ("shape",), _mask(lambda s, h=h: s.shape == h), "eq") for h in SHAPES]
    out += [Condition(f"number == {n}", ("number",), _mask(lambda s, n=n: s.number == n), "eq") for n in NUMBERS]
    return tuple(out)

ATOMS = _build_atoms()
CONJUNCTIONS = tuple(
    Condition(f"{a.label} and {b.label}", (a.attrs[0], b.attrs[0]), a.mask & b.mask, "and")
    for a, b in itertools.combinations(ATOMS, 2)
    if a.attrs[0] != b.attrs[0]
)
CONDITIONS_BY_ARITY = {1: ATOMS, 2: CONJUNCTIONS}

class Shape(tuple):
    """Clause arities; ``distinct``: no action is used twice in the rule (else included), for solvers too."""
    def __new__(cls, arities, distinct: bool = False):
        (obj := super().__new__(cls, arities)).distinct = distinct
        return obj

@dataclass(frozen=True)
class Rule:
    """A decision list; the first clause whose condition holds decides."""

    clauses: tuple[tuple[Condition, str], ...]
    else_action: str
    distinct: bool = field(default=False, compare=False)
    vector: tuple[str, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        vec = []
        for i in range(len(SIGNAL_SPACE)):
            vec.append(next((a for c, a in self.clauses if c.mask >> i & 1), self.else_action))
        object.__setattr__(self, "vector", tuple(vec))

    @property
    def shape(self) -> Shape:
        return Shape((c.arity for c, _ in self.clauses), self.distinct)

    def evaluate(self, signal: Signal) -> str:
        return self.vector[SIGNAL_INDEX[signal]]

    def overlap_count(self, signal: Signal) -> int:
        return sum(c.holds(signal) for c, _ in self.clauses)

    @property
    def description(self) -> str:
        parts = [f"{'if' if i == 0 else 'elif'} {c.label}: {a}" for i, (c, a) in enumerate(self.clauses)]
        return "; ".join(parts + [f"else: {self.else_action}"])

def shape_hint(shape: tuple[int, ...]) -> str:
    parts = [f"{'if' if i == 0 else 'elif'} {' and '.join(['____'] * a)}: ____" for i, a in enumerate(shape)]
    return "; ".join(parts + ["else: ____"])

@dataclass(frozen=True)
class Clue:
    signal: Signal
    action: str

    def __str__(self) -> str:
        return f"{self.signal} -> {self.action}"

# --- uniqueness within a disclosed shape -----------------------------------

def _bits(mask: int):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low

def _search(shape: tuple[int, ...], clues, truth: tuple[str, ...] | None) -> bool:
    """Is there a decision list of *shape* consistent with *clues* (and, given *truth*, computing another 64-vector)?
    Depth-first over clause positions; a clause may be dead or take any condition of its arity that decides a new
    signal and whose captured clues share one label (``shape.distinct``: an action not used yet). Memoised."""
    label: dict[int, str] = {}
    remaining0 = 0
    for c in clues:
        i = SIGNAL_INDEX[c.signal]
        if label.setdefault(i, c.action) != c.action:
            return False
        remaining0 |= 1 << i
    truth_mask = {a: 0 for a in ACTIONS}
    for i, a in enumerate(truth or ()):
        truth_mask[a] |= 1 << i
    k, dist, bit = len(shape), getattr(shape, "distinct", False), {a: 1 << i for i, a in enumerate(ACTIONS)}
    memo: dict[tuple[int, int, bool, int], bool] = {}
    free = lambda acts, used: [a for a in acts if not (dist and used & bit[a])]  # noqa: E731  distinct: unused only

    def labels(mask: int) -> set[str]:
        return {label[i] for i in _bits(mask)}

    def ok(differs: bool) -> bool:
        return truth is None or differs

    def rec(pos: int, covered: int, differs: bool, used: int = 0) -> bool:
        key = (pos, covered, differs, used)
        if key in memo:
            return memo[key]
        remaining = remaining0 & ~covered
        labs = labels(remaining)
        result = False
        if pos == k:
            if len(labs) <= 1:
                rest = FULL_MASK & ~covered
                cands = free([next(iter(labs))] if labs else ACTIONS, used)
                result = any(ok(differs or bool(rest & ~truth_mask[a])) for a in cands)
        elif len(labs) <= (k - pos) + 1:
            result = (any(rec(pos + 1, covered, differs, used | bit[a]) for a in free(ACTIONS, used)) if dist
                      else rec(pos + 1, covered, differs))
            for cond in CONDITIONS_BY_ARITY[shape[pos]] if not result else ():
                new = cond.mask & ~covered
                fired = labels(remaining & cond.mask)
                if not new or len(fired) > 1:
                    continue
                cands = free([next(iter(fired))] if fired else ACTIONS, used)
                if any(rec(pos + 1, covered | cond.mask, differs or bool(new & ~truth_mask[a]), used | bit[a]) for a in cands):
                    result = True
                    break
        memo[key] = result
        return result

    return rec(0, 0, False)

def is_unique(shape, clues, rule: Rule) -> bool:
    return not _search(shape, list(clues), rule.vector)

def candidate_actions(shape, clues, query: Signal) -> tuple[str, ...]:
    """Answers the query can still take under some list consistent with *clues*."""
    base = list(clues)
    return tuple(a for a in ACTIONS if _search(shape, base + [Clue(query, a)], None))

# --- generation --------------------------------------------------------------

class PuzzleError(RuntimeError):
    pass

@dataclass(frozen=True)
class Spec:
    """One difficulty profile. ``trap_query`` needs ``clauses >= 3``. ``all_actions``: the rule uses every action,
    each also on a signal outside the examples and new signals, and the public examples show every action;
    ``open_rate`` ``hand`` ``ambiguity`` ``split`` ``size_band``: read from stored profiles; nothing here draws by them."""

    clauses: int
    conjunctions: int = 0
    overlap_query: bool = True
    extra_clues: int = 0
    pool: int = 0  # the round's clues in all, minimal ones included (spares fill it up); 0: minimal + extra_clues
    trap_query: bool = False
    n_queries: int = 1
    all_actions: bool = False
    open_rate: float = 0.0
    distinct_actions: bool = False  # no action twice in the rule (else included); needs clauses < len(ACTIONS)
    hand: int = 0  # deal with all_held: every agent is topped up to this many examples (copies allowed)
    ambiguity: int = 0  # 5.2 v14 public examples (see public_round): 0 a random order; k = 1..4 the selector's target
    split: float = 0.0  # with ambiguity: the truth's share of the consistent rules is split or 1 - split (side per round)
    size_band: tuple = ()  # with ambiguity: (lo, hi) consistent rules with all n_max agents' examples shown
    min_per_action: int = 0  # with ambiguity or top: every action shown at least this often
    top: tuple = ()  # v15: (lo, hi) for N = 1 .. n_max: the top share of the query's consistent-rule shares

    def __post_init__(self) -> None:
        if not 0 <= self.conjunctions <= self.clauses or self.clauses < 1:
            raise ValueError(f"bad clause counts: {self}")
        if self.overlap_query and self.clauses < 2:
            raise ValueError("overlap_query needs clauses >= 2")
        if self.trap_query and self.clauses < 3:
            raise ValueError("trap_query needs clauses >= 3")
        if not 1 <= self.n_queries <= 8:
            raise ValueError("n_queries must be in [1, 8]")
        if not 0 <= self.open_rate <= 1 or self.distinct_actions and self.clauses >= len(ACTIONS):
            raise ValueError("open_rate must be in [0, 1]; distinct_actions needs clauses < the number of actions")
        object.__setattr__(self, "size_band", tuple(self.size_band))  # YAML gives a list; a Spec is hashed
        object.__setattr__(self, "top", tuple(tuple(b) for b in self.top))
        if self.top and (self.ambiguity or self.n_queries != 1 or any(not .25 <= lo <= hi <= 1 for lo, hi in self.top)):
            raise ValueError("top takes one query, no ambiguity, and ranges .25 <= lo <= hi <= 1 (4 actions)")
        if not 0 <= self.ambiguity <= len(ACTIONS) or not 0 <= self.split < 1 or len(self.size_band) not in (0, 2):
            raise ValueError(f"ambiguity must be in [0, {len(ACTIONS)}], split in [0, 1), size_band (lo, hi)")

@dataclass(frozen=True)
class Puzzle:
    rule: Rule
    spec: Spec
    clues: tuple[Clue, ...]
    queries: tuple[Signal, ...]
    minimal: frozenset[Signal]

    @property
    def answers(self) -> tuple[str, ...]:
        return tuple(self.rule.evaluate(q) for q in self.queries)

MAX_ATTEMPTS = 200

def _sample_rule(rng: random.Random, shape: tuple[int, ...]) -> Rule | None:
    """A rule in which every clause decides something and changes the function."""
    clauses, used, covered, prev = [], set(), 0, None
    acts = rng.sample(ACTIONS, len(shape) + 1) if getattr(shape, "distinct", False) else None
    for i, arity in enumerate(shape):
        cond = rng.choice(CONDITIONS_BY_ARITY[arity])
        if cond.label in used or not cond.mask & ~covered:
            return None
        used.add(cond.label)
        prev = acts[i] if acts else rng.choice([a for a in ACTIONS if a != prev])
        clauses.append((cond, prev))
        covered |= cond.mask
    if covered == FULL_MASK:
        return None
    rule = Rule(tuple(clauses), acts[-1] if acts else rng.choice([a for a in ACTIONS if a != prev]), bool(acts))
    for i in range(len(clauses) if len(clauses) > 1 else 0):
        if Rule(tuple(c for j, c in enumerate(clauses) if j != i), rule.else_action).vector == rule.vector:
            return None
    return rule

def _minimal_clues(rng, shape, rule: Rule, query: Signal) -> list[Clue]:
    keep = [Clue(s, rule.evaluate(s)) for s in SIGNAL_SPACE if s != query]
    rng.shuffle(keep)
    for clue in list(keep):
        trial = [c for c in keep if c is not clue]
        if not _search(shape, trial, rule.vector):
            keep = trial
    return keep

def generate(rng: random.Random, spec: Spec) -> Puzzle:
    arities = [1] * spec.clauses
    for i in rng.sample(range(spec.clauses), spec.conjunctions):
        arities[i] = 2
    shape = Shape(arities, spec.distinct_actions)
    for _ in range(MAX_ATTEMPTS):
        rule = None
        for _ in range(2000):
            rule = _sample_rule(rng, shape)
            if rule and (not spec.all_actions or len(set(rule.vector)) == len(ACTIONS)):
                break
            rule = None
        if rule is None:
            continue
        pool = [s for s in SIGNAL_SPACE if not spec.overlap_query or rule.overlap_count(s) >= 2]
        if not pool:
            continue
        query = rng.choice(pool)
        if not is_unique(shape, [Clue(s, rule.evaluate(s)) for s in SIGNAL_SPACE if s != query], rule):
            continue
        minimal = _minimal_clues(rng, shape, rule, query)
        if len({c.action for c in minimal}) < 2:
            continue
        shown = {c.signal for c in minimal}
        spare = [Clue(s, rule.evaluate(s)) for s in SIGNAL_SPACE if s != query and s not in shown]
        extra = max(0, spec.pool - len(minimal)) if spec.pool else spec.extra_clues
        if len(spare) < extra:
            continue
        rng.shuffle(spare)
        clues = minimal + spare[:extra]
        rng.shuffle(clues)
        queries = [query]
        seen = {c.signal for c in clues} | {query}
        extra = [s for s in SIGNAL_SPACE if s not in seen and (not spec.overlap_query or rule.overlap_count(s) >= 2)]
        rng.shuffle(extra)
        for s in extra:
            if len(queries) == spec.n_queries:
                break
            if candidate_actions(shape, clues, s) == (rule.evaluate(s),):
                queries.append(s)
        if len(queries) < spec.n_queries:
            continue
        seen = {c.signal for c in clues} | set(queries)  # all_actions: a spare example of every action for deal's cover
        if spec.all_actions and not spec.pool and {rule.evaluate(s) for s in SIGNAL_SPACE if s not in seen} != set(ACTIONS):
            continue
        return Puzzle(rule, spec, tuple(clues), tuple(queries), frozenset(shown))
    raise PuzzleError(f"no puzzle for {spec} after {MAX_ATTEMPTS} attempts")

# --- shallow solvers: a trap round is one all four get wrong ----------------

def _first(cands) -> str:
    return sorted(cands, key=ACTIONS.index)[0]

def _nearest(p: Puzzle, q: Signal) -> str:
    d = [((c.signal.color != q.color) + (c.signal.shape != q.shape) + (c.signal.number != q.number), c.action)
         for c in p.clues]
    near = min(x for x, _ in d)
    votes = collections.Counter(a for x, a in d if x == near)
    return _first(a for a, v in votes.items() if v == max(votes.values()))

def _majority(p: Puzzle, q: Signal) -> str:
    votes = collections.Counter(c.action for c in p.clues)
    return _first(a for a, v in votes.items() if v == max(votes.values()))

def _last_match(p: Puzzle, q: Signal) -> str:
    fired = [a for c, a in p.rule.clauses if c.holds(q)]
    return fired[-1] if fired else p.rule.else_action

def _single_attr(p: Puzzle, q: Signal) -> str:
    best, best_fit = None, -1
    for cond in ATOMS:
        for then, other in itertools.permutations(ACTIONS, 2):
            r = Rule(((cond, then),), other)
            fit = sum(r.evaluate(c.signal) == c.action for c in p.clues)
            if fit > best_fit:
                best, best_fit = r, fit
    return best.evaluate(q)

SHALLOW_SOLVERS = {"nn": _nearest, "majority": _majority, "last_match": _last_match, "single_attr": _single_attr}

def shallow_correct(p: Puzzle) -> tuple[str, ...]:
    """Solvers that answer every query of the round correctly."""
    return tuple(n for n, f in SHALLOW_SOLVERS.items() if all(f(p, q) == a for q, a in zip(p.queries, p.answers)))

@functools.lru_cache(maxsize=4096)
def puzzle_for(seed: int, round_no: int, spec: Spec, attempt: int = 0) -> Puzzle:
    """Deterministic in (seed, round, spec, attempt); ``attempt`` > 0 is a fresh draw (5.2 v14: :func:`public_round`
    redraws when the selector fails); trap specs reject until a trap."""
    rng = random.Random(f"{seed}:{round_no}" + f":{attempt}" * bool(attempt))
    for _ in range(MAX_ATTEMPTS if spec.trap_query else 1):
        p = generate(rng, spec)
        if not spec.trap_query or not shallow_correct(p):
            return p
    raise PuzzleError(f"no trap round for {spec}")

# --- v14: public examples, a number per agent taking part -----------------------

@functools.lru_cache(maxsize=4)
def _space(shape: Shape) -> tuple[tuple[tuple[int, ...], ...], tuple]:
    """The solver's hypothesis space for *shape* (every clause may be dead; ``distinct`` as in :func:`_search`), one
    distinct function per bit: ``bits[i][a]`` has bit j set when function j sends signal i to ``ACTIONS[a]``; and for
    each function a rule that computes it, (live conditions, action indices), with as many live clauses as can be."""
    funcs = {}
    for conds in itertools.product(*[CONDITIONS_BY_ARITY[a] + (None,) for a in shape]):
        live = [c for c in conds if c]
        hit = [next((j for j, c in enumerate(live) if c.mask >> i & 1), len(live)) for i in range(len(SIGNAL_SPACE))]
        acts = (itertools.permutations(range(len(ACTIONS)), len(live) + 1) if getattr(shape, "distinct", False)
                else itertools.product(range(len(ACTIONS)), repeat=len(live) + 1))
        for a in acts:
            if len(funcs.get(f := bytes(a[h] for h in hit), ((),))[0]) < len(live) or f not in funcs:
                funcs[f] = (tuple(live), a)
    cols = [[bytearray((len(funcs) + 7) // 8) for _ in ACTIONS] for _ in SIGNAL_SPACE]
    for j, f in enumerate(order := sorted(funcs)):
        for i, a in enumerate(f):
            cols[i][a][j >> 3] |= 1 << (j & 7)
    return tuple(tuple(int.from_bytes(b, "little") for b in col) for col in cols), tuple(funcs[f] for f in order)

def space_bits(shape: Shape) -> tuple[tuple[int, ...], ...]:
    return _space(shape)[0]

def shares_of(c: int, query_bits) -> tuple[float, float]:
    """The consistent functions *c*: the entropy (bits) of the query's action shares, and the top share."""
    p = [(c & b).bit_count() / c.bit_count() for b in query_bits]
    return -sum(x * math.log2(x) for x in p if x), max(p)

def select_top(rule: Rule, query: Signal, e: int, bands, rng, min_per_action: int = 0, widen: float = 0.0, tries: int = 20):
    """v15: ``e * len(bands)`` non-query signals, in order, built one block
    of e at a time: after the first e * N, the TOP SHARE of the query's consistent-rule shares (the chance that the most
    likely action is the drawn truth) is in ``bands[N - 1]`` (lo, hi; each side widened by *widen*) and at least that of
    e * (N - 1) (one agent fewer is never easier). Each block: e picks, each a random one of the 3 nearest the band's
    middle, then the best one-for-one swap until none helps; the last block also counts ``min_per_action`` over all."""
    bits, aid = space_bits(rule.shape), {a: i for i, a in enumerate(ACTIONS)}
    keep, qb = [bits[i][aid[a]] for i, a in enumerate(rule.vector)], bits[SIGNAL_INDEX[query]]
    pool = [i for i in range(len(SIGNAL_SPACE)) if SIGNAL_SPACE[i] != query]

    def loss(c: int, t: float, low: float, s=None) -> float:
        top = shares_of(c, qb)[1]
        short = s and sum(max(0, min_per_action - [rule.vector[i] for i in s].count(a)) for a in ACTIONS) / 8
        return abs(top - t) + max(0, low - top) + (short or 0)

    for _ in range(tries):
        s, c, low = [], sum(bits[0]), 0.0
        for n, (lo, hi) in enumerate(bands, 1):
            last, meet, t = n == len(bands), lambda b, c=c: functools.reduce(lambda x, i: x & keep[i], b, c), (lo + hi) / 2
            blk = []
            for _ in range(e):
                blk.append(rng.choice(sorted((i for i in pool if i not in s + blk),
                                             key=lambda i: loss(meet(blk + [i]), t, low))[:3]))
            best = loss(meet(blk), t, low, last and s + blk)
            while True:
                moves = [(loss(meet(b := blk[:r] + [x] + blk[r + 1:]), t, low, last and s + b), r, x)
                         for r in range(e) for x in pool if x not in s + blk]
                if (top := min(mv[0] for mv in moves)) >= best:
                    break
                best, r, x = rng.choice([mv for mv in moves if mv[0] == top])
                blk[r] = x
            mp = shares_of(c := meet(blk), qb)[1]  # None below when *tries* tries fail
            if best > abs(mp - t) + 1e-9 or not lo - widen <= mp <= hi + widen:  # a share or a count missed, or off band
                break
            s, low = s + blk, mp
        else:
            return [SIGNAL_SPACE[i] for i in s]
    return None

MAX_REDRAWS = 50

@functools.lru_cache(maxsize=1024)
def _public_order(seed: int, round_no: int, spec: Spec, per_agent: int, n_max: int) -> tuple[Puzzle, tuple, int, bool]:
    if not (spec.ambiguity or spec.top):  # a random order of every signal but the queries
        p = puzzle_for(seed, round_no, spec)
        rng = random.Random(f"{seed}:public:{round_no}")
        return p, tuple(rng.sample(pool := [s for s in SIGNAL_SPACE if s not in p.queries], len(pool))), 0, None
    if not spec.top:
        raise PuzzleError(f"the examples of {spec} are picked by its ambiguity, which this code no longer does")
    for attempt in range(MAX_REDRAWS):  # the selector can fail for a rule: draw the next one, as generate does
        p = puzzle_for(seed, round_no, spec, attempt)
        rng = random.Random(f"{seed}:public:{round_no}:{attempt}")
        if (order := select_top(p.rule, p.queries[0], per_agent, spec.top[:n_max], rng,
                                             spec.min_per_action, 0.0 if attempt < MAX_REDRAWS - 10 else 0.03)):
            return p, tuple(order), attempt, None
    raise PuzzleError(f"no rule of {spec} takes its examples after {MAX_REDRAWS} draws")

def public_round(seed: int, round_no: int, spec: Spec, n: int, per_agent: int, n_max: int = 4
                 ) -> tuple[Puzzle, tuple[Clue, ...], int]:
    """5.2 v14: the round's puzzle, the examples shown to all when ``n`` agents take part, and the draw it took. The
    examples are the first ``per_agent`` x n of one order fixed by (seed, round, spec), so one agent fewer drops the last
    ``per_agent`` (the n = 3 set is a prefix of the n = 4 set); every signal but the queries can be shown, with the
    rule's action. Neither ``spec.top`` nor ``spec.ambiguity``: random order, the puzzle is ``puzzle_for(seed, round,
    spec)``. ``spec.top``: :func:`select_top` for ``n_max`` agents with the spec's minimum per action; a rule it fails
    on is redrawn as ``puzzle_for(seed, round, spec, attempt)``, attempt = 1, 2, ... (returned)."""
    p, order, attempt, _ = _public_order(seed, round_no, spec, per_agent, n_max)
    return p, tuple(Clue(s, p.rule.evaluate(s)) for s in order[:per_agent * min(n, n_max)]), attempt

def public_info(seed: int, round_no: int, spec: Spec, n: int, per_agent: int, n_max: int = 4) -> dict:
    """What ``round_start.public`` reports of a selected round (``spec.ambiguity`` >= 1; {} otherwise): the split, the
    truth's side, the consistent rules with the examples shown to ``n`` agents (``pool``) and to ``n_max``
    (``pool_full``), and the truth's share of ``pool`` (the first query)."""
    if not spec.ambiguity:
        return {}
    p, order, _, major = _public_order(seed, round_no, spec, per_agent, n_max)
    bits, aid = space_bits(p.rule.shape), {a: i for i, a in enumerate(ACTIONS)}
    meet = lambda m: functools.reduce(lambda c, s: c & bits[SIGNAL_INDEX[s]][aid[p.rule.evaluate(s)]],  # noqa: E731
                                      order[:per_agent * m], sum(bits[0]))
    now, truth = meet(min(n, n_max)), bits[SIGNAL_INDEX[p.queries[0]]][aid[p.answers[0]]]
    return {"split": spec.split, "truth_major": major, "pool": now.bit_count(), "pool_full": meet(n_max).bit_count(),
            "truth_share": round((now & truth).bit_count() / now.bit_count(), 3)}

def public_truth(seed: int, round_no: int, spec: Spec, n: int, per_agent: int, n_max: int = 4) -> Rule:
    """v15 (``spec.top``): the rule the round is scored by, drawn at random among every function of the shape that fits
    the examples shown to ``n`` agents (a rule computing it, see :func:`_space`). Seeded by (seed, round, n) and fixed
    before any answer, so each action is the truth with exactly its consistent-rule share."""
    p, order, _, _ = _public_order(seed, round_no, spec, per_agent, n_max)
    bits, reps = _space(p.rule.shape)
    c = functools.reduce(lambda c, s: c & bits[SIGNAL_INDEX[s]][ACTIONS.index(p.rule.evaluate(s))],
                         order[:per_agent * min(n, n_max)], sum(bits[0]))
    live, a = reps[random.Random(f"{seed}:truth:{round_no}:{n}").choice(list(_bits(c)))]
    return Rule(tuple((x, ACTIONS[a[j]]) for j, x in enumerate(live)), ACTIONS[a[len(live)]], p.rule.distinct)

# --- dealing clues: one secret example per agent, the rest public -----------------
