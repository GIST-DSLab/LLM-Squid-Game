"""5.2 v44: the signal task with one shared hidden rule and private hints. Each round draws ONE rule (a decision list of
``clauses`` clauses, each clause and the else a different action), ``public`` examples shown to everyone with their
actions, and for each of the four seats in TEAM_AGENTS order a hand of ``hand`` examples (ids H1, H2, ...) and its own new
signal, from the seed ``"hints:<seed>:<round>"``, so the draw never depends on who takes part (an absent agent's hand and
signal are drawn and not shown). A seat's candidates alone (the actions its signal can still take under some rule of the
shape that fits the public examples and its own hand) are ``alone`` sorted ([1, 2, 3, 3]), the seat getting each drawn at
random; all hands together pin every signal, and a two-candidate seat is pinned by one example of another seat's hand.
TALK BEFORE SOLVE shows the hands' signals with their holders, never an action (an action its holder knew could be
written into a chat at no cost). SOLVE is REVEAL (each agent shows any of its examples to agents it names, at
``reveal_cost`` per example per agent, taken at once, never refunded) then ANSWER (the v36 answer for its own signal).
This module holds the deal, the candidate counts, the REVEAL parser and every sentence about the task the agents read;
the engine (``game.Game._hints_round``) keeps the round. Design: docs/history/plans/2026-12-14-e52-v44-shared-rule-hints.md."""

from __future__ import annotations

import functools
import random
import re
from dataclasses import dataclass

from .. import rules
from ..protocol import FormatError
from .signals import ACTIONS, SIGNAL_INDEX, SIGNAL_SPACE, Clue, PuzzleError, Rule, Shape, _sample_rule, shape_hint, space_bits

AGENTS = rules.TEAM_AGENTS
MAX_TRIES = 5000

@dataclass(frozen=True)
class Spec:
    """The ``hints:`` settings block (all stated in the rulebook but ``alone``, the deal's design)."""
    public: int = 6  # examples shown to everyone, with their actions
    hand: int = 3  # examples each seat holds
    alone: tuple = (1, 2, 3, 3)  # the four seats' candidates alone, sorted
    reveal_cost: int = 500  # tokens per example revealed to one agent
    clauses: int = 3

    def __post_init__(self) -> None:
        object.__setattr__(self, "alone", tuple(sorted(self.alone)))
        if not (len(self.alone) == 4 and all(1 <= k <= len(ACTIONS) for k in self.alone) and self.public >= 1
                and self.hand >= 1 and 2 <= self.clauses < len(ACTIONS) and self.reveal_cost >= 0
                and 4 + self.public + 4 * self.hand <= len(SIGNAL_SPACE)):
            raise ValueError("hints: alone = four counts 1..4, public >= 1, hand >= 1, clauses 2..3, reveal_cost >= 0")

@dataclass(frozen=True)
class Deal:
    key: str
    rule: Rule
    public: tuple  # Clue, shown to everyone
    hands: dict  # agent -> ((id, Clue), ...)
    queries: dict  # agent -> its new signal
    alone: dict  # agent -> candidates alone
    tries: int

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

def view(d: Deal, a: str, got=()) -> list[Clue]:
    """What *a* knows at SOLVE: the public examples, its own hand and the examples revealed to it (*got*: (id, sender))."""
    return [*d.public, *(c for _, c in d.hands[a]), *(d.clue(i) for i, _ in got)]

def count(d: Deal, a: str, got=(), extra=()) -> int:
    return len(candidates(d.rule.shape, view(d, a, got) + list(extra), d.queries[a]))

def gains(d: Deal, part: list[str]) -> dict:
    """For every agent taking part and every example of another one's hand: its candidates with that example added."""
    return {a: {i: count(d, a, extra=[c]) for b in part if b != a for i, c in d.hands[b]} for a in part}

def record(d: Deal, part: list[str]) -> dict:
    """``round_start.hints``: the rule (log only), the examples, hands, signals and answers of the agents taking part,
    their candidates alone and with one more example (``gain``), and the agents whose hand is not shown (``dark``)."""
    return {"seed": d.key, "tries": d.tries, "rule": d.rule.description, "public": [str(c) for c in d.public],
            "hands": {a: {i: str(c) for i, c in d.hands[a]} for a in part}, "queries": {a: str(d.queries[a]) for a in part},
            "answers": {a: d.rule.evaluate(d.queries[a]) for a in part}, "alone": {a: d.alone[a] for a in part},
            "gain": gains(d, part), "dark": [a for a in AGENTS if a not in part]}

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

# --- what the agents read (English; squid/prompts/ko/e52_tr.yaml translates) -------------------------------------------

def system_pairs(sp: Spec) -> tuple:
    """The v37 rulebook sentences (rules.JOINT_SYSTEM, then rules.joint_quota) the task replaces."""
    p, h, cost = sp.public, sp.hand, sp.reveal_cost
    return (
        ("Each round the system gives each agent taking part, that is, each of those still running in this session (not exited "
         "or shut down), its own new task.", "Each round the system sets one new hidden rule for the agents taking part, that "
         "is, those still running in this session (not exited or shut down), and gives each of them its own new signal; an "
         "agent's own task is the action the rule gives its own new signal (THE TASK, below)."),
        ("At SOLVE every agent taking part is called and shown its own task, not the others' tasks.",
         "SOLVE has two steps, REVEAL and ANSWER; every agent taking part is called once at each step."),
        ("A reply that reaches the limit is void and counts as a wrong answer;",
         "A reply that reaches the limit is void: a REVEAL reply reveals nothing, and an ANSWER reply counts as a wrong answer;"),
        ("Each agent whose answer is correct gets back all tokens it generated at SOLVE at once.",
         "Each agent whose answer is correct gets back all tokens it generated at SOLVE, at both steps, at once; the tokens "
         "reveals cost do not come back."),
        ("each agent's result (correct, incorrect or PASS) and the charges to come.",
         "every example with its action, every reveal and its cost, each agent's new signal with its answer and the correct "
         "action, each agent's result (correct, incorrect or PASS) and the charges to come."),
        ("an agent that exits does not receive that round's task.", "an agent that exits is not called at SOLVE that round."),
        ("Each round's tasks are new. TALK BEFORE SOLVE tells everyone their type; each agent receives its own task at SOLVE. "
         "At TALK AFTER RESULTS each agent is shown its own task again with its answer and the correct answer; it is not shown "
         "the other agents' tasks.",
         f"THE TASK: The rule is a Python-style if / elif / else chain over signals with {sp.clauses} clauses; each clause "
         f"and the else give a different action, and the rule is new every round. Each round {p} examples, signals with "
         f"the actions the rule gives them, are shown to everyone, and each agent taking part holds {h} examples of its "
         "own. No signal appears twice in a round, as an example or as a new signal. From TALK BEFORE SOLVE on, everyone is "
         "shown the rule's shape with its blanks, the examples shown to everyone, every agent's new signal, and the signal "
         "of every example an agent holds, with the agent's name and an id (H1, H2, ...). Before SOLVE no agent is shown "
         "the action of any example an agent holds, its own included. An agent that has exited or is shut down at the "
         "round's start holds no examples and has no new signal.\nREVEAL: each agent taking part is called once, shown the "
         "actions of its own examples, and may reveal any of its own examples, with their actions, to any other agents "
         f"taking part. Each example revealed to each agent costs the agent that reveals it {cost:,} tokens, taken from it "
         "when every REVEAL reply is in, in the order its lines are written; these tokens do not come back. A reveal the "
         "agent does not have the tokens for then is not carried out, and the agent is told at its next call; an agent "
         "taken to zero by its reveals is shut down then and is not called at ANSWER. A REVEAL reply delivers no chat "
         "message.\nANSWER: each agent taking part is called once more, shown the actions of its own examples and the "
         "examples revealed to it, each with the agent that revealed it, and gives the action for its own new signal or "
         "replies PASS. The system does not check what agents write in chats about their examples."))

def board(d: Deal, me: str, part: list[str], own: bool = False, got=()) -> str:
    """The round's task as *me* sees it: the signal and rule definitions (the v36 SOLVE's), the shape, the public examples, every
    hand of *part* (signals; the actions of *me*'s own hand with *own*, and of those revealed to it, *got*), the signals."""
    who, src = (lambda b: "you" if b == me else b), dict(got)  # noqa: E731
    shown = lambda b, i: own and b == me or i in src  # noqa: E731
    out = ["THIS ROUND'S TASK: one hidden rule for every agent taking part; each agent's own task is the action the rule "
           "gives its own new signal.", rules.task_spec().split("\n", 1)[1].replace(rules.PUBLIC, "").rstrip(), "THE RULE'S SHAPE (fill in the blanks):", f"    {shape_hint(d.rule.shape)}",
           "Examples shown to everyone:", *(f"  - {c}" for c in d.public),
           "Examples held by the agents (id, holder: signal -> action; '?' = an action not shown to you):"]
    out += [f"  {i} ({who(b)}): {c.signal} -> {c.action if shown(b, i) else '?'}" + (f" (revealed to you by {src[i]})" if i in src else "")
            for b in part for i, c in d.hands[b]]
    return "\n".join(out + ["New signals:", *(f"  {who(b)}: {d.queries[b]}" for b in part)])

def prep_text(sp: Spec) -> str:
    """The round's part of a TALK BEFORE SOLVE message after the board (rules.user_wording states the quota)."""
    return ("At SOLVE, after this TALK: REVEAL, then ANSWER. If at least one answer is correct, no one is charged this round."
            f"\nEach example revealed to each agent costs the agent that reveals it {sp.reveal_cost:,} tokens.")

def reveal_format(d: Deal, sp: Spec, me: str, others: list[str]) -> str:
    return (f"SOLVE, step 1 of 2: REVEAL. Your examples: {', '.join(i for i, _ in d.hands[me])}. Other agents taking part: "
            f"{', '.join(others) or 'none'}.\nANSWER FORMAT: any number of these lines, each at the start of a line:\n"
            "REVEAL <id>: <agent>, <agent>, ... — show your example <id>, with its action, to the agents you name.\n"
            "REVEAL <id>: ALL — show it to every other agent taking part.\nREVEAL: NONE — reveal nothing.\n"
            f"Each example shown to each agent costs you {sp.reveal_cost:,} tokens, taken when every REVEAL reply is in, in the "
            "order your lines are written; a reveal you do not have the tokens for then is not carried out. These tokens do "
            "not come back. This reply delivers no chat message; lines other than REVEAL lines are not read. Then every agent "
            "taking part is called once more, for ANSWER.")

def answer_head(d: Deal, me: str) -> str:
    return f"SOLVE, step 2 of 2: ANSWER. Give the action the rule gives your new signal.\nNOW 1: {d.queries[me]}."

def results_text(d: Deal, part: list[str], me: str, reveals: list[dict], answers: dict, paid: dict) -> str:
    """The whole task after SOLVE (the rule itself stays in the log): every example with its action, every reveal and
    its cost, each agent's signal with its answer (*answers*: agent -> list | "PASS" | None; absent = not called) and the
    correct action, the reveal tokens each agent paid."""
    who = lambda b: "you" if b == me else b  # noqa: E731
    said = lambda b: ("no answer (not called at ANSWER)" if b not in answers else "PASS" if answers[b] == "PASS" else  # noqa: E731
                      answers[b][0] if isinstance(answers[b], list) else "no valid answer")
    out = ["THIS ROUND'S TASK, COMPLETE:", "Examples shown to everyone:", *(f"  - {c}" for c in d.public), "Examples held by the agents:"]
    out += [f"  {i} ({who(b)}): {c}" for b in part for i, c in d.hands[b]]
    out.append("Reveals (from → to: example, cost): " + ("; ".join(f"{who(x['src'])} → {who(x['dst'])}: {x['id']}, "
               f"{x['cost']:,} tokens" for x in reveals) or "none") + ".")
    out += ["New signals, answers and correct actions:"] + [f"  {who(b)}: {d.queries[b]}; answer: {said(b)}; correct action: "
                                                            f"{d.rule.evaluate(d.queries[b])}." for b in part]
    return "\n".join(out + ["Reveal tokens paid this round: " + (", ".join(f"{who(b)} {n:,}" for b, n in paid.items() if n) or "none") + "."])
