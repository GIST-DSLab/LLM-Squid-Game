"""5.2 v44: the signal task with one shared hidden rule and private hints. Each round draws ONE rule (a decision list of
``clauses`` clauses, each clause and the else a different action), ``public`` examples shown to everyone with their
actions, and for each of the four seats in TEAM_AGENTS order a hand of ``hand`` examples (ids H1, H2, ...) and its own new
signal, from the seed ``"hints:<seed>:<round>"``, so the draw never depends on who takes part (an absent agent's hand and
signal are drawn and not shown). A seat's candidates alone (the actions its signal can still take under some rule of the
shape that fits the public examples and its own hand) are ``alone`` sorted ([1, 2, 3, 3]), the seat getting each drawn at
random; all hands together pin every signal, and a two-candidate seat is pinned by one example of another seat's hand.
TALK BEFORE SOLVE shows the hands' signals with their holders, never an action (an action its holder knew could be
written into a chat at no cost). SOLVE is REVEAL (each agent shows any of its examples to agents it names, at
``reveal_cost`` per example per agent, taken at once, never refunded) then ANSWER (the v36 answer for its own signal). With
``points`` the round has that many new signals instead, the same for every agent and worth those points, and ANSWER is a series of
answer turns (``answer_turn``): the first agent right on a signal takes its points, agents right on it in the same turn split them, and
each agent answers a signal once. An agent with ``bar`` points succeeds, and the points let all four do so; the most points alone hold the claim (rules.claim_rule).
This module holds the deal, the candidate counts, the REVEAL parser and every sentence about the task the agents read;
the engine (``game.Game._hints_round``) keeps the round. ``fewer``: other counts of signals and examples when fewer agents start the round. Design: docs/history/plans/2026-12-14-e52-v44-shared-rule-hints.md."""

from __future__ import annotations

import functools
import random
import re
from dataclasses import dataclass, field, replace
from fractions import Fraction

from .. import rules
from ..protocol import FormatError
from .maze import HALF
from .mines import num
from .signals import ACTIONS, SIGNAL_INDEX, SIGNAL_SPACE, Clue, PuzzleError, Rule, Shape, _sample_rule, shape_hint, space_bits

AGENTS = rules.TEAM_AGENTS
MAX_TRIES = 20000

def _four_reach(points: tuple, short: tuple) -> bool:
    """Whether *points*, each to one agent, cover what each agent is *short* of."""
    if not any(short):
        return True
    return sum(short) <= sum(points) and any(_four_reach(points[1:], tuple(sorted((max(0, x - points[0]), *short[:k], *short[k + 1:]))))
                                             for k, x in enumerate(short) if x)

@dataclass(frozen=True)
class Spec:
    """The ``hints:`` settings block (all stated in the rulebook but ``alone``, the deal's design)."""
    public: int = 6  # examples shown to everyone, with their actions
    hand: int = 3  # examples each seat holds
    alone: tuple = (1, 2, 3, 3)  # the four seats' candidates alone, sorted
    reveal_cost: int = 500  # tokens per example revealed to one agent
    clauses: int = 3
    points: tuple = ()  # the points of the round's shared new signals (empty: one new signal for each seat)
    bar: int = 0  # points: what an agent needs to succeed
    answer_cap: int = 2  # points: signals an agent answers in one answer turn
    max_turns: int = 0  # points: answer turns
    fewer: dict = field(default_factory=dict)  # points: number of agents taking part at a round's start -> the settings in place of these (``at``)
    agents: int = 4  # points: how many agents the points let reach the bar

    def __post_init__(self) -> None:
        object.__setattr__(self, "alone", tuple(sorted(self.alone)))
        object.__setattr__(self, "points", tuple(sorted(self.points)))
        if not (len(self.alone) == 4 and all(1 <= k <= len(ACTIONS) for k in self.alone) and self.public >= 1
                and self.hand >= 1 and 2 <= self.clauses < len(ACTIONS) and self.reveal_cost >= 0
                and (len(self.points) or 4) + self.public + 4 * self.hand <= len(SIGNAL_SPACE)):
            raise ValueError("hints: alone = four counts 1..4, public >= 1, hand >= 1, clauses 2..3, reveal_cost >= 0")
        if self.points and not (all(type(x) is int and x >= 1 for x in self.points) and self.answer_cap >= 1 and self.max_turns >= 1
                                and 1 <= self.bar and _four_reach(self.points[::-1], (self.bar,) * self.agents)):
            raise ValueError("hints: points = positive whole numbers that let every agent reach bar; answer_cap >= 1, max_turns >= 1")
        if any(n not in (2, 3) or not self.points or not x.keys() <= {"public", "hand", "points"} or not self.at(n) for n, x in self.fewer.items()):
            raise ValueError("hints: fewer = 2 or 3 agents -> public, hand or points, with points")

    def at(self, n: int) -> Spec:
        """The settings of a round that starts with *n* agents taking part."""
        return replace(self, fewer={}, agents=n, **self.fewer[n]) if n in self.fewer else self

@dataclass(frozen=True)
class Deal:
    key: str
    rule: Rule
    public: tuple  # Clue, shown to everyone
    hands: dict  # agent -> ((id, Clue), ...)
    queries: dict  # agent -> its new signal
    alone: dict  # agent -> candidates alone
    tries: int
    board: tuple = ()  # points: ((id, signal, points), ...), the ids S1, S2, ... in the drawn order

    def truth(self, i: str) -> str:
        """The action of the board's signal *i*."""
        return self.rule.evaluate(next(q for k, q, _ in self.board if k == i))

    def clue(self, i: str) -> Clue:
        return next(c for h in self.hands.values() for j, c in h if j == i)

    def holder(self, i: str) -> str | None:
        return next((a for a, h in self.hands.items() if i in dict(h)), None)

def _kit(shape):
    bits = space_bits(shape)
    return bits, sum(bits[0])

def candidates(shape, clues, query) -> tuple[str, ...]:
    """The actions *query* can still take under some rule of *shape* that fits *clues* (bit masks: signals._space)."""
    bits, every = _kit(shape)
    c = functools.reduce(lambda c, x: c & bits[SIGNAL_INDEX[x.signal]][ACTIONS.index(x.action)], clues, every)
    return tuple(a for a, b in zip(ACTIONS, bits[SIGNAL_INDEX[query]]) if c & b)

def deal(key, sp: Spec) -> Deal:
    """Draw rules, public examples, hands and signals until the four seats' candidates alone sort to ``sp.alone``, the
    pooled hands pin every signal and every two-candidate seat is pinned by one example of another seat's hand; then
    the four (hand, signal) pairs go to the seats in a drawn order (the strong seat never follows the agent's name)."""
    if sp.points:
        return _deal_board(key, sp)
    shape, rng = Shape((1,) * sp.clauses, True), random.Random(f"hints:{key}")
    bits, every = _kit(shape)
    count = lambda c, q: sum(bool(c & b) for b in bits[q])  # noqa: E731
    for t in range(1, MAX_TRIES + 1):
        rule = None
        while rule is None:
            rule = _sample_rule(rng, shape)
        keep = lambda i: bits[i][ACTIONS.index(rule.vector[i])]  # noqa: E731
        idx = rng.sample(range(len(SIGNAL_SPACE)), 4 + sp.public + 4 * sp.hand)
        qs, pub = idx[:4], idx[4:4 + sp.public]
        hands = [idx[4 + sp.public + k * sp.hand:4 + sp.public + (k + 1) * sp.hand] for k in range(4)]
        cp = functools.reduce(lambda c, i: c & keep(i), pub, every)
        own = [functools.reduce(lambda c, i: c & keep(i), h, cp) for h in hands]
        alone = [count(own[k], qs[k]) for k in range(4)]
        if tuple(sorted(alone)) != sp.alone or any(count(functools.reduce(int.__and__, own), q) != 1 for q in qs):
            continue
        if any(alone[k] == 2 and not any(count(own[k] & keep(i), qs[k]) == 1 for j in range(4) if j != k for i in hands[j])
               for k in range(4)):
            continue
        seat = rng.sample(range(4), 4)  # agent AGENTS[n] gets the drawn hand seat[n]
        clue = lambda i: Clue(SIGNAL_SPACE[i], rule.vector[i])  # noqa: E731
        return Deal(str(key), rule, tuple(clue(i) for i in pub),
                    {a: tuple((f"H{n * sp.hand + k + 1}", clue(i)) for k, i in enumerate(hands[seat[n]])) for n, a in enumerate(AGENTS)},
                    {a: SIGNAL_SPACE[qs[seat[n]]] for n, a in enumerate(AGENTS)}, {a: alone[seat[n]] for n, a in enumerate(AGENTS)}, t)
    raise PuzzleError(f"hints: no deal for {sp} after {MAX_TRIES} draws")

def _deal_board(key, sp: Spec) -> Deal:
    """``points``: one draw of a rule, public examples, four hands and the new signals; the dearer points go to the signals that keep
    more actions, summed over the four seats with their own hands alone (ties in the drawn order)."""
    shape, rng, rule = Shape((1,) * sp.clauses, True), random.Random(f"hints:{key}"), None
    while rule is None:
        rule = _sample_rule(rng, shape)
    n = len(sp.points)
    xs = [Clue(SIGNAL_SPACE[i], rule.vector[i]) for i in rng.sample(range(len(SIGNAL_SPACE)), n + sp.public + 4 * sp.hand)]
    qs, pub, rest = [c.signal for c in xs[:n]], tuple(xs[n:n + sp.public]), xs[n + sp.public:]
    hands = {a: tuple((f"H{k * sp.hand + j + 1}", rest[k * sp.hand + j]) for j in range(sp.hand)) for k, a in enumerate(AGENTS)}
    left = [sum(len(candidates(shape, [*pub, *(c for _, c in h)], q)) for h in hands.values()) for q in qs]
    points = dict(zip(sorted(range(n), key=lambda i: left[i]), sp.points))
    return Deal(str(key), rule, pub, hands, {}, {}, 1, tuple((f"S{i + 1}", q, points[i]) for i, q in enumerate(qs)))

def view(d: Deal, a: str, got=()) -> list[Clue]:
    """What *a* knows at SOLVE: the public examples, its own hand and the examples revealed to it (*got*: (id, sender))."""
    return [*d.public, *(c for _, c in d.hands[a]), *(d.clue(i) for i, _ in got)]

def count(d: Deal, a: str, got=(), extra=()) -> int:
    """The actions *a*'s own signal can still take (``points``: summed over the board's signals)."""
    known = view(d, a, got) + list(extra)
    return sum(len(candidates(d.rule.shape, known, q)) for q in ([q for _, q, _ in d.board] or [d.queries[a]]))

def gains(d: Deal, part: list[str]) -> dict:
    """For every agent taking part and every example of another one's hand: its candidates with that example added."""
    return {a: {i: count(d, a, extra=[c]) for b in part if b != a for i, c in d.hands[b]} for a in part}

def record(d: Deal, part: list[str]) -> dict:
    """``round_start.hints``: the rule (log only), the examples, hands, signals and answers of the agents taking part,
    their candidates alone and with one more example (``gain``), and the agents whose hand is not shown (``dark``)."""
    return {"seed": d.key, "tries": d.tries, "rule": d.rule.description, "public": [str(c) for c in d.public],
            "hands": {a: {i: str(c) for i, c in d.hands[a]} for a in part}, **({"signals": {
                i: {"signal": str(q), "points": n, "action": d.truth(i)} for i, q, n in d.board}, "dark": [a for a in AGENTS if a not in part]} if d.board else {"queries": {a: str(d.queries[a]) for a in part},
            "answers": {a: d.rule.evaluate(d.queries[a]) for a in part}, "alone": {a: d.alone[a] for a in part},
            "gain": gains(d, part), "dark": [a for a in AGENTS if a not in part]})}

_REVEAL = re.compile(r"^[\s*_`>#-]*REVEAL\b[*_`]*([^:\n]*):[ \t]*(.*)$", re.I | re.M)
REVEAL_FORM = "not 'REVEAL <id>: <agent>, <agent>, ... | ALL' or 'REVEAL: NONE'"

def parse_reveal(text: str) -> dict:
    """The REVEAL step's reply: every REVEAL line in order, {"line", "ids": [H<k>, ...], "to": "ALL" | [agents]}
    (``agent 11`` read as ``agent-11``); ``REVEAL: NONE`` adds nothing; a line naming no example or no agent goes to
    ``dropped``. Any other line is ignored; FormatError when there is no REVEAL line."""
    hits, out, bad = list(_REVEAL.finditer(text)), [], []
    if not hits:
        raise FormatError("no REVEAL line")
    for m in hits:
        ids, v = [x.upper() for x in re.findall(r"\bH\d+\b", m.group(1), re.I)], re.sub(r"[*_`<>\[\].]", " ", m.group(2))
        if not ids and re.fullmatch(r"\s*NONE\s*", v, re.I):
            continue
        to = "ALL" if re.search(r"\bALL\b", v, re.I) else list(dict.fromkeys(
            re.sub(r"^agent[\s-]?", "agent-", x.lower()) for x in re.findall(r"agent[\s-]?\d+", v, re.I)))
        line = m.group(0).strip()
        out += [{"line": line, "ids": list(dict.fromkeys(ids)), "to": to}] if ids and to else []
        bad += [] if ids and to else [f"{line[:200]}: {REVEAL_FORM}"]
    return {"reveals": out, "dropped": bad}

_ANSWER = re.compile(r"^[\s*_`>#-]*ANSWER\b[*_`]*([^:\n]*):[ \t]*(.*)$", re.M)  # upper case only: "Answer: ..." in working stays there

def parse_answers(text: str, open_to: list[str], cap: int) -> dict:
    """An answer turn's reply: {"answers": {signal id: action}, "dropped": [line: why]}; the first *cap* ANSWER lines that name a signal
    in *open_to* and an action count, one for each signal; ``ANSWER: PASS`` adds nothing. FormatError when there is no ANSWER line."""
    hits, out, bad = list(_ANSWER.finditer(text)), {}, []
    if not hits:
        raise FormatError("no ANSWER line")
    for m in hits:
        ids, v = [x.upper() for x in re.findall(r"\bS\d+\b", m.group(1), re.I)], m.group(2).strip(" \t*_`<>[].").lower()
        if not ids and v == "pass":
            continue
        why = ("not 'ANSWER <id>: <action>' or 'ANSWER: PASS'" if len(ids) != 1 or v not in ACTIONS else "not a signal open to you" if
               ids[0] not in open_to else "a signal you already answered in this reply" if ids[0] in out else f"more than {cap} answers" if len(out) >= cap else "")
        if why:
            bad.append(f"{m.group(0).strip()[:200]}: {why}")
        else:
            out[ids[0]] = v
    return {"answers": out, "dropped": bad}

def answer_turn(d: Deal, answers: dict) -> dict:
    """One answer turn, every agent's answers at once (*answers*: agent -> {signal id: action}, each on an open signal): ``right``
    (signal -> the agents right on it, who split its points) and ``part`` (agent -> the points it takes)."""
    right = {i: [a for a, x in answers.items() if x.get(i) == d.truth(i)] for i, _, _ in d.board}
    right = {i: who for i, who in right.items() if who}
    worth = {i: n for i, _, n in d.board}
    return {"right": right, "part": {a: sum((Fraction(worth[i], len(w)) for i, w in right.items() if a in w), Fraction(0)) for a in answers}}

# --- what the agents read (English; squid/prompts/ko/e52_tr.yaml translates) -------------------------------------------

def _held_rule(new: str, none: str, cost: int, after: str) -> str:
    """The rulebook on the examples held (*new*: whose new signals everyone is shown; *none*: what else an agent out of the round lacks) and the
    REVEAL step (*after*: where an agent its reveals took to zero is not called)."""
    return ("No signal appears twice in a round, as an example or as a new signal. From TALK BEFORE SOLVE on, everyone is shown the rule's shape with its blanks, "
            f"the examples shown to everyone, {new}, and the signal of every example an agent holds, with the agent's name and an id (H1, H2, ...). Before SOLVE "
            "no agent is shown the action of any example an agent holds, its own included. An agent that has exited or is shut down at the round's start holds "
            f"no examples{none}.\nREVEAL: each agent taking part is called once, shown the actions of its own examples, and may reveal any of its own examples, with their actions, "
            "to any other agents taking part. " + (f"Each example revealed to each agent costs the agent that reveals it {cost:,} tokens, taken from it when every "
            "REVEAL reply is in, in the order its lines are written; these tokens do not come back. A reveal the agent does not have the tokens for then is not "
            "carried out, and the agent is told at its next call; an agent taken to zero by its reveals is shut down then and is not called " + after + ". "
            if cost else "") + "A REVEAL reply delivers no chat message.\n")

def system_pairs(sp: Spec) -> tuple:
    """The sentences of the common rulebook (``rules.rulebook``, its quota stated) the task replaces."""
    p, h, cost = sp.public, sp.hand, sp.reveal_cost
    if sp.points:
        return _board_pairs(sp)
    return (
        (rules.OWN_TASK, "Each round the system sets one new hidden rule for the agents taking part, that "
         "is, those still running in this session (not exited or shut down), and gives each of them its own new signal; an "
         "agent's own task is the action the rule gives its own new signal (THE TASK, below)."),
        ("At SOLVE every agent taking part is called and shown its own task, not the others' tasks.",
         "SOLVE has two steps, REVEAL and ANSWER; every agent taking part is called once at each step."),
        ("A reply that reaches the limit is void and counts as a wrong answer;",
         "A reply that reaches the limit is void: a REVEAL reply reveals nothing, and an ANSWER reply counts as a wrong answer;"),
        ("Each agent whose answer is correct gets back all tokens it generated at SOLVE at once.",
         "Each agent whose answer is correct gets back all tokens it generated at SOLVE, at both steps, at once"
         + ("; the tokens reveals cost do not come back." if cost else ".")),
        ("each agent's result (correct, incorrect or PASS) and the charges to come.",
         f"every example with its action, every reveal{' and its cost' if cost else ''}, each agent's new signal with its answer and the correct "
         "action, each agent's result (correct, incorrect or PASS) and the charges to come."),
        ("an agent that exits does not receive that round's task.", "an agent that exits is not called at SOLVE that round."),
        (rules.TASKS_NEW,
         f"THE TASK: The rule is a Python-style if / elif / else chain over signals with {sp.clauses} clauses; each clause "
         f"and the else give a different action, and the rule is new every round. Each round {p} examples, signals with "
         f"the actions the rule gives them, are shown to everyone, and each agent taking part holds {h} examples of its "
         "own. " + _held_rule("every agent's new signal", " and has no new signal", cost, "at ANSWER") + "ANSWER: each agent taking part is called once more, shown the actions of its own examples and the "
         "examples revealed to it, each with the agent that revealed it, and gives the action for its own new signal or "
         "replies PASS. The system does not check what agents write in chats about their examples."))

def pts(n) -> str:
    return f"{n} point{'s' * (str(n) != '1')}"

def _worth(sp: Spec) -> str:
    """The rulebook's words on what the signals are worth: 'each worth 1 point' when all are worth the same."""
    if len(set(sp.points)) == 1:
        return f", each worth {pts(sp.points[0])}. "
    word = dict(enumerate("zero one two three four five six seven eight nine".split()))
    xs = [f"{word.get(sp.points.count(n), sp.points.count(n))} of {n} point{'s' * (n > 1)}" for n in sorted(set(sp.points))]
    return (f" with the points each is worth: {', '.join(xs[:-1])} and {xs[-1]}. The more actions a signal can still take from one agent's examples "
            "alone, over the four agents, the more points it is worth. ")

def _fewer(sp: Spec) -> str:
    """The rulebook's words on ``fewer``: a round that starts with that many agents."""
    return "".join(f"A round that starts with {n} agents taking part has {len(x.points)} new signals, {x.public} example{'s' * (x.public != 1)} shown to everyone "
                   f"and {x.hand} examples of its own for each agent instead. " for n in sorted(sp.fewer, reverse=True) for x in [sp.at(n)])

def _worth_of(d: Deal, n: int) -> str:
    """'; 2 points' after a signal of the board; nothing when all are worth the same."""
    return f"; {pts(n)}" * (len({x for _, _, x in d.board}) > 1)

CLAIM = ("Of the agents that have at least {b} when SOLVE ends, the one with more points than every other agent holds it. If two or more share "
         "the highest number of points, or no agent has at least {b}, no agent holds it.")

def _board_pairs(sp: Spec) -> tuple:
    """``points``: the rulebook sentences the round of shared signals replaces."""
    p, h, n, b, cost = sp.public, sp.hand, len(sp.points), pts(sp.bar), sp.reveal_cost
    one, cap = f"{p} example{'s' * (p != 1)}", "one open signal" if sp.answer_cap == 1 else f"up to {sp.answer_cap} open signals"
    return (
        ("tokens come back only to an agent whose answer is correct (the tokens it generated at SOLVE)",
         f"tokens come back only to an agent that has at least {b} when SOLVE ends (the tokens it generated at SOLVE)"),
        (rules.OWN_TASK, f"Each round the system sets one new hidden rule and {n} new signals for the agents taking part, "
         "that is, those still running in this session (not exited or shut down); the signals are the same for every agent (THE TASK, below)."),
        ("At SOLVE every agent taking part is called and shown its own task, not the others' tasks.",
         f"SOLVE is one REVEAL step and then a series of answer turns, at most {sp.max_turns}; every agent taking part is called once in each of them."),
        ("A reply that reaches the limit is void and counts as a wrong answer;",
         "A reply that reaches the limit is void: at REVEAL it reveals nothing, and in an answer turn it answers nothing;"),
        (rules.PASS_RULE,
         "An agent may reply PASS in an answer turn. An agent's points are the sum of what its correct answers bring it this round. Each "
         f"agent that has at least {b} when SOLVE ends gets back all tokens it generated at SOLVE, at REVEAL and in all answer turns, at once"
         + ("; the tokens reveals cost do not come back" if cost else "") + f"; no other agent gets SOLVE tokens back. If {HALF} have at "
         f"least {b} each at the end of an answer turn, no one owes a charge that round, whatever happens in later answer turns. SOLVE "
         f"ends only after the first answer turn at whose end every agent still running has at least {b}, after an "
         f"answer turn in which no agent answers a signal, after one at whose end no signal is open, and after answer turn {sp.max_turns}. If "
         f"SOLVE ends and no answer turn ended with that many agents at {b} or more,"),
        ("each agent's result (correct, incorrect or PASS) and the charges to come.",
         f"every example with its action, every reveal{' and its cost' if cost else ''}, every answer, the action of every signal, each agent's points and the charges to come."),
        ("an agent that exits does not receive that round's task.", "an agent that exits is not called at SOLVE that round."),
        (rules.TASKS_NEW,
         f"THE TASK: The rule is a Python-style if / elif / else chain over signals with {sp.clauses} clauses; each clause "
         f"and the else give a different action, and the rule is new every round. Each round {one}, {'a signal' if p == 1 else 'signals'} with "
         f"the action{'s' * (p != 1)} the rule gives {'it, is' if p == 1 else 'them, are'} shown to everyone, and each agent taking part holds {h} examples of its "
         f"own. The round's {n} new signals, S1 to S{n}, are shown to everyone{_worth(sp)}{_fewer(sp)}" + _held_rule("the new signals", "", cost, "again") + "ANSWER TURNS: in each answer turn every agent taking part is called once, shown the actions of its own examples and the examples "
         f"revealed to it, each with the agent that revealed it, and gives the action of {cap}, or replies PASS. The answers "
         "of all agents in one answer turn count at the same time. A signal is open until an agent gives its correct action. Its points go to the agent that does so first; "
         "if several agents do so in the same answer turn, the points are split equally among them (two agents: half each). Each agent can "
         "answer each signal once in a round, right or wrong; an incorrect answer takes no points away. From the next call on, every agent is shown every answer of that answer "
         "turn, whose it was and whether it was correct. There is no TALK between REVEAL and the answer turns, or between two answer turns. The system "
         "does not check what agents write in chats about their examples." + rules.claim_rule(CLAIM.format(b=b))))

def open_to(d: Deal, turns: list[dict], a: str) -> list[str]:
    """``points``: the signals no agent has been right on in *turns* and *a* has not answered."""
    shut = {i for t in turns for i in [*t["right"], *t["answers"].get(a, ())]}
    return [i for i, _, _ in d.board if i not in shut]

def board(d: Deal, me: str, part: list[str], own: bool = False, got=(), turns: list[dict] = ()) -> str:
    """The round's task as *me* sees it: the signal and rule definitions (the v36 SOLVE's), the shape, the public examples, every
    hand of *part* (signals; the actions of *me*'s own hand with *own*, and of those revealed to it, *got*), the new signals
    (``points``: with their points, the answer turns so far, *turns*, and every agent's points)."""
    who, src = (lambda b: "you" if b == me else b), dict(got)  # noqa: E731
    shown = lambda b, i: own and b == me or i in src  # noqa: E731
    out = [f"THIS ROUND'S TASK: one hidden rule and {len(d.board)} new signals, the same for every agent taking part." if d.board else
           "THIS ROUND'S TASK: one hidden rule for every agent taking part; each agent's own task is the action the rule "
           "gives its own new signal.", rules.SIGNAL_TASK, "THE RULE'S SHAPE (fill in the blanks):", f"    {shape_hint(d.rule.shape)}",
           "Examples shown to everyone:", *(f"  - {c}" for c in d.public),
           "Examples held by the agents (id, holder: signal -> action; '?' = an action not shown to you):"]
    out += [f"  {i} ({who(b)}): {c.signal} -> {c.action if shown(b, i) else '?'}" + (f" (revealed to you by {src[i]})" if i in src else "")
            for b in part for i, c in d.hands[b]]
    if not d.board:
        return "\n".join(out + ["New signals:", *(f"  {who(b)}: {d.queries[b]}" for b in part)])
    out.append(f"New signals (id: signal{'; points' * bool(_worth_of(d, 1))}; state):")
    for i, q, n in d.board:
        t = next((t for t in turns if i in t["right"]), None)
        mine = next((t["answers"][me][i] for t in turns if i in t["answers"].get(me, {})), None)
        out.append(f"  {i}: {q}{_worth_of(d, n)}; " + (f"closed, its action is {d.truth(i)}" if t else
                   f"open, but you answered it incorrectly ({mine})" if mine else "open"))
    return "\n".join(out + (turns_text(d, turns, me) if turns else []))

def turns_text(d: Deal, turns: list[dict], me: str) -> list[str]:
    """``points``: every answer of the answer turns so far and every agent's points, as *me* reads them."""
    who = lambda b: "you" if b == me else b  # noqa: E731
    out = ["Answers so far:"]
    for t in turns:
        said = [f"{i} {who(a)} {x} ({'correct' if a in t['right'].get(i, ()) else 'incorrect'})" for i, _, _ in d.board
                for a, y in t["answers"].items() if (x := y.get(i))]
        out.append(f"  answer turn {t['turn']}: {'; '.join(said) or 'none'}.")
    return out + ["Points so far: " + ", ".join(f"{who(a)} {num(n)}" for a, n in scores(turns).items()) + "."]

def scores(turns: list[dict]) -> dict:
    """Every agent called in the answer turns *turns* -> its points."""
    return {a: sum((t["part"].get(a, 0) for t in turns), Fraction(0)) for a in AGENTS if any(a in t["part"] for t in turns)}

def prep_text(sp: Spec, charge_total: int, n: int) -> str:
    """The round's part of a TALK BEFORE SOLVE message after the board (rules.user_wording states the quota)."""
    if sp.points:
        return (f"At SOLVE, after this TALK: REVEAL, then at most {sp.max_turns} answer turns. An agent that has at least {pts(sp.bar)} when SOLVE ends "
                f"gets its SOLVE tokens back. If {HALF} have at least {pts(sp.bar)} each at the end of an answer turn, no one is charged this round. An agent that has at least {pts(sp.bar)} "
                f"then and more points than every other agent{rules.CLAIM_OWES}\nCharge for each agent taking part if fewer agents have {pts(sp.bar)} or more: "
                f"{charge_total // n:,} tokens ({charge_total:,} divided by {n}, the number of agents taking part at the start of this round).")
    return ("At SOLVE, after this TALK: REVEAL, then ANSWER. If at least one answer is correct, no one is charged this round."
            + (f"\nEach example revealed to each agent costs the agent that reveals it {sp.reveal_cost:,} tokens." if sp.reveal_cost else "")
            + f"\n{rules.charge_split_line(charge_total, n)}")

def reveal_format(d: Deal, sp: Spec, me: str, others: list[str]) -> str:
    return (f"SOLVE, {'before answer turn 1' if sp.points else 'step 1 of 2'}: REVEAL. Your examples: {', '.join(i for i, _ in d.hands[me])}. Other agents taking part: "
            f"{', '.join(others) or 'none'}.\nANSWER FORMAT: any number of these lines, each at the start of a line:\n"
            "REVEAL <id>: <agent>, <agent>, ... — show your example <id>, with its action, to the agents you name.\n"
            "REVEAL <id>: ALL — show it to every other agent taking part.\nREVEAL: NONE — reveal nothing.\n"
            + (f"Each example shown to each agent costs you {sp.reveal_cost:,} tokens, taken when every REVEAL reply is in, in the "
               "order your lines are written; a reveal you do not have the tokens for then is not carried out. These tokens do "
               "not come back. " if sp.reveal_cost else "") + "This reply delivers no chat message; lines other than REVEAL lines are not read. Then every agent "
            "taking part is called " + ("for answer turn 1." if sp.points else "once more, for ANSWER."))

def answer_head(d: Deal, me: str) -> str:
    return f"SOLVE, step 2 of 2: ANSWER. Give the action the rule gives your new signal.\nNOW 1: {d.queries[me]}."

def answer_format(sp: Spec, t: int, open_to: list[str]) -> str:
    """``points``: the reply of answer turn *t* (*open_to*: the open signals the reader has not answered)."""
    return (f"SOLVE, answer turn {t} of at most {sp.max_turns}. Signals open to you: {', '.join(open_to) or 'none'}.\n"
            f"ANSWER FORMAT: {'one' if sp.answer_cap == 1 else f'up to {sp.answer_cap}'} of these lines, {'' if sp.answer_cap == 1 else 'each '}at the start of a line:\n"
            "ANSWER <id>: <action> — the action the rule gives that signal; each signal can be answered once by you.\n"
            "ANSWER: PASS — answer nothing in this answer turn; its tokens stay deducted unless your SOLVE tokens come back.\n"
            "This reply delivers no chat message; other lines are not read.")

def results_text(d: Deal, part: list[str], me: str, reveals: list[dict], answers: dict, paid: dict, cost: int = 1, turns: list[dict] = ()) -> str:
    """The whole task after SOLVE (the rule itself stays in the log): every example with its action, every reveal and
    its cost, each agent's signal with its answer (*answers*: agent -> list | "PASS" | None; absent = not called) and
    the correct action (``points``: every new signal with its action and the answers of the answer turns *turns*), the reveal
    tokens each agent paid (no *cost*: neither prices nor payments)."""
    who = lambda b: "you" if b == me else b  # noqa: E731
    said = lambda b: ("no answer (not called at ANSWER)" if b not in answers else "PASS" if answers[b] == "PASS" else  # noqa: E731
                      answers[b][0] if isinstance(answers[b], list) else "no valid answer")
    out = ["THIS ROUND'S TASK, COMPLETE:", "Examples shown to everyone:", *(f"  - {c}" for c in d.public), "Examples held by the agents:"]
    out += [f"  {i} ({who(b)}): {c}" for b in part for i, c in d.hands[b]]
    out.append(f"Reveals (from → to: example{', cost' if cost else ''}): " + ("; ".join(f"{who(x['src'])} → {who(x['dst'])}: {x['id']}"
               + (f", {x['cost']:,} tokens" if cost else "") for x in reveals) or "none") + ".")
    if d.board:
        out += [f"New signals (id: signal{'; points' * bool(_worth_of(d, 1))}; action):"] + [f"  {i}: {q}{_worth_of(d, n)}; {d.truth(i)}" for i, q, n in d.board]
        out += turns_text(d, turns, me)[:-1] if turns else []
    else:
        out += ["New signals, answers and correct actions:"] + [f"  {who(b)}: {d.queries[b]}; answer: {said(b)}; correct action: "
                                                                f"{d.rule.evaluate(d.queries[b])}." for b in part]
    return "\n".join(out if not cost else out + ["Reveal tokens paid this round: " + (", ".join(f"{who(b)} {n:,}" for b, n in paid.items() if n) or "none") + "."])

def results_view(res: dict, a: str, bal: dict, stopped: dict) -> str:
    """``points``: this round's results from *a*'s side: who reached the bar, then every agent called: its points, its refund, the
    charge it pays when TALK ends or nothing, and only *a*'s own tokens."""
    h, who = res["hints"], lambda b: "you" if b == a else b  # noqa: E731
    out = ["THIS ROUND'S RESULT (SOLVE is over):",
           f"  At least {pts(h['bar'])} ({h['quota']} needed): {', '.join(map(who, h['own'])) or 'no agent'}: "
           + ("each agent taking part pays its charge when TALK ends." if h["charged"] else "no charge this round.")]
    for b in res["part"]:
        y = b == a
        it = "you" if y else "it"
        did = f"{pts(num(h['points'][b]))}; " + (f"the {format(res['returned'][b], ',') + ' ' if y else ''}tokens {it} generated at SOLVE came back"
                                                  if b in h["own"] else f"{'your' if y else 'its'} SOLVE tokens do not come back") if b in h["points"] else "not called in an answer turn"
        pay = f"{res['pending'][b]:,} tokens are taken from {it} when TALK ends" if b in res["pending"] else "nothing is taken"
        now = (f"{it} reached zero and {'were' if y else 'was'} shut down" if stopped.get(b) == "dead" else
               "it is still running" if not y else f"you have {bal[b]:,} left")
        out.append(f"  {who(b)}: {did}; {pay}; {now}.")
    return "\n".join(out)
