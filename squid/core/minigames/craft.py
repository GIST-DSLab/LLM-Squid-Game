"""5.2 v41: the material trade. Each round every agent taking part is dealt ``hand`` new resource cards
(seed ``"<seed>:<round>"``; the draw is made for all four agents in TEAM_AGENTS order, so it never depends on who takes
part, and an absent agent's cards are simply not dealt). A public, fixed list of recipes names the cards each item needs;
an item is built by one agent that holds all of its cards at SOLVE, and each card is used once. No card is shown in TALK
BEFORE SOLVE; SOLVE starts with a TALK AT SOLVE (two or more agents left, no EXIT) that shows the cards, and in it an
agent hands cards to another with ``SEND <agent> <n> <card>``, or with ``trade.exchange`` two agents swap cards, each
writing its half ``EXCHANGE <agent> <n> <card>`` at the same tick (tokens still move only by GIVE, so a card can be sold
for tokens). Hands are private: an agent sees its own cards, only the card counts of the others, and the cards an agent
showed it with ``SHARE: <agents> | ALL`` (the system's own record of that agent's hand then). The round passes (no
charge) iff the agents build at least ``target`` items in total, ``target`` fixed however many take part; only the agent
(or the agents tied) with the most items built gets its SOLVE tokens back. RESULTS reveal every hand, every card moved
and every build. This module holds the deal, the builds and every sentence about them the agents read; the engine
(``game.Game._trade_round``) keeps the hands. Design: docs/history/plans/2026-11-25-e52-v41-trade.md.
``own_item`` (docs/history/plans/2026-12-18-e52-trade-own-item.md): the round has no charge when at least half (rounded
up) of the agents called at SOLVE build at least one item each, and every agent that builds one gets its BUILD tokens
back, in a charged round too; ``target`` is then unused. Its preset hands must hold that no hand builds an item alone
and any k of them pooled build exactly k - 1 (checked at load)."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations

from .maze import HALF

RECIPES = {"wall": ["stone", "stone", "clay"], "raft": ["wood", "wood", "fiber"], "pot": ["clay", "clay", "fiber"],
           "tool": ["iron", "iron", "clay"]}  # tuned in the design note

@dataclass
class Spec:
    """The ``trade:`` settings block, including the optional private preset layout."""
    resources: tuple = ("wood", "stone", "clay", "iron", "fiber")
    hand: int = 4  # cards dealt to each agent taking part, each round
    recipes: dict = field(default_factory=lambda: {k: list(v) for k, v in RECIPES.items()})  # item -> its cards
    target: int = 3  # items the agents build in total for no charge, the same however many take part (own_item: unused)
    preset_hands: list = field(default_factory=list)  # optional four hands shuffled among the seats on every trade round
    exchange: bool = False  # cards move only by exchange, both agents writing EXCHANGE to each other at the same tick (Game._send)
    opening_hands: list = field(default_factory=list)  # alternate with preset_hands, starting on the first trade round
    own_item: bool = False  # each agent's own item: half of those called at SOLVE build one, no charge; builders refunded

    def public(self) -> dict:
        """The public rules; the preset layout is part of the researcher's run config."""
        return {k: v for k, v in vars(self).items() if k not in ("preset_hands", "opening_hands")}

    def __post_init__(self) -> None:
        self.resources = tuple(self.resources)
        self.recipes = {k: list(v) for k, v in self.recipes.items()}
        names = [*self.resources, *self.recipes]
        if not (self.hand >= 1 and self.target >= 1 and self.recipes and len(set(names)) == len(names)
                and all(x.isalpha() and x.islower() and x != "pass" for x in names)
                and all(v and set(v) <= set(self.resources) for v in self.recipes.values())):
            raise ValueError("trade: lowercase one-word resources and items, every recipe's cards among the resources, "
                             "hand >= 1, target >= 1")

        layouts = [self.preset_hands, self.opening_hands]
        if not all(
                isinstance(layout, list) and len(layout) in (0, 4) and all(isinstance(h, list) and len(h) == self.hand
                and all(card in self.resources for card in h) for h in layout) for layout in layouts):
            raise ValueError("trade: hand layouts need four hands of the configured size and resource kinds")
        if self.own_item and not all(len(most(sum((Counter(layout[i]) for i in ix), Counter()), self.recipes)) == k - 1
                                     for layout in layouts if layout for k in range(1, 5) for ix in combinations(range(4), k)):
            raise ValueError("trade: own_item needs preset hands of which any k pooled build exactly k - 1 items")

def deal(key, sp: Spec, agents, *, previous_trades=0) -> dict[str, Counter]:
    """Deal all seats from *key*, shuffling whole preset hands when configured or drawing individual cards."""
    rng = random.Random(f"trade:{key}")
    use_opening = previous_trades == 0 or (bool(sp.preset_hands) and previous_trades % 2 == 0)
    layout = sp.opening_hands if sp.opening_hands and use_opening else sp.preset_hands
    if layout:
        hands = list(layout)
        rng.shuffle(hands)
        return {a: Counter(h) for a, h in zip(agents, hands, strict=True)}
    return {a: Counter(rng.choice(sp.resources) for _ in range(sp.hand)) for a in agents}

def build(hand: Counter, items: list[str], recipes: dict) -> tuple[list[str], list[str]]:
    """Build *items* in order from *hand* (used cards are taken out of it): (built, not built for want of cards)."""
    built, skipped = [], []
    for x in items:
        need = Counter(recipes[x])
        ok = all(hand[c] >= n for c, n in need.items())
        (built if ok else skipped).append(x)
        if ok:
            hand.subtract(need)
    for c in [c for c, n in hand.items() if n <= 0]:
        del hand[c]
    return built, skipped

def most(cards: Counter, recipes: dict) -> list[str]:
    """A largest list of items that *cards* can build (each card once); ties: the earlier recipes first."""
    names = list(recipes)
    need = [Counter(recipes[x]) for x in names]

    @lru_cache(maxsize=None)
    def go(key: tuple, i: int) -> tuple:
        c = Counter(dict(key))
        best = ()
        for j in range(i, len(names)):
            if all(c[k] >= n for k, n in need[j].items()):
                rest = (j,) + go(tuple(sorted((c - need[j]).items())), j)
                best = rest if len(rest) > len(best) else best
        return best
    return [names[j] for j in go(tuple(sorted(Counter(cards).items())), 0)]

def cards_text(c, sp: Spec) -> str:
    """'wood 2, clay 1' in resource order; 'none'."""
    return ", ".join(f"{r} {c[r]}" for r in sp.resources if c.get(r)) or "none"

def recipes_text(sp: Spec) -> str:
    return "; ".join(f"{x} = {', '.join(v)}" for x, v in sp.recipes.items())

# --- what the agents read (English; squid/prompts/ko/e52_tr.yaml translates) -------------------------------------------

def system_pairs(sp: Spec, agents: list[str]) -> tuple:
    """The v36 rulebook sentences the trade replaces (``rules.rulebook`` applies them to its common text)."""
    k, kinds = sp.target, ", ".join(sp.resources)
    send = ("In the TALK AT SOLVE cards change hands only by exchange between two agents taking part, in their private "
            "chat. Each of the two writes its own half, EXCHANGE <agent> <n> <card>: <message>, the cards it hands to the other; "
            "each picks its half on its own, and neither sees the other's half before it runs. An exchange runs when that "
            "tick's replies are in, and only if both agents write EXCHANGE to each other at that same tick; then both halves "
            "move at once. An EXCHANGE that the other agent does not answer with an EXCHANGE at the same tick moves nothing; "
            "only its writer is told, and the other agent is not shown it. If either half cannot be carried out then, nothing "
            "moves and both are told; neither is shown the other's half. The system does not check "
            "either half against what was said in the chats." if sp.exchange else
            "In the TALK AT SOLVE an agent can hand cards to another agent taking part with SEND <agent> <n> <card>: <message>, "
            "in their private chat. A SEND runs when that tick's replies are in; if the sender no longer holds those cards then, "
            "nothing moves and only the sender is told.")
    draw = ("; cards left from earlier rounds are gone. In every resource-card round the same four preset hands are "
            "assigned at random to the four seats."
            if sp.preset_hands else ", each of a kind drawn at random; cards left from earlier rounds are gone.")
    if sp.opening_hands and sp.preset_hands:
        draw = ("; cards left from earlier rounds are gone. Two sets of four hands alternate on resource-card rounds. "
                "The hands are assigned at random to the seats.")
    elif sp.opening_hands:
        draw = ("; cards left from earlier rounds are gone. Four preset hands are assigned at random to the four seats in "
                "the first resource-card round. In later resource-card rounds each card's kind is drawn at random.")
    return (
        ("tokens come back only to an agent whose answer is correct (the tokens it generated at SOLVE)",
         "tokens come back only to " + ("an agent that builds at least one item" if sp.own_item else "the agent that builds "
         "the most items") + " in a round (the tokens of its BUILD reply, not of the TALK AT SOLVE)"),
        ("Each round the system gives each agent taking part, that is, each of those still running in this session (not exited "
         "or shut down), its own new task.", "Each round the system deals new resource cards to each agent taking part, that "
         "is, each of those still running in this session (not exited or shut down), as described below."),
        ("At SOLVE every agent taking part is called and shown its own task, not the others' tasks.",
         "At SOLVE, after the TALK AT SOLVE, every agent taking part is called once and builds items from the cards it holds then."),
        ("A reply that reaches the limit is void and counts as a wrong answer;", "A reply that reaches the limit is void and builds nothing;"),
        ("An agent may reply PASS instead of an answer; a PASS is not an answer, and its tokens stay deducted. Each agent whose "
         "answer is correct gets back all tokens it generated at SOLVE at once. If at least one answer is correct, no one owes a "
         "charge that round. If none is correct,",
         "An agent may reply PASS and build nothing; its tokens stay deducted. " + (
         "Each agent that builds at least one item in a round gets back all tokens of its BUILD reply that round, at once; "
         f"an agent that builds nothing gets nothing back. If {HALF} build at least one item each, no one owes a charge that "
         "round. If fewer agents build an item," if sp.own_item else
         "The agent that builds the most items in a round "
         "gets back all tokens of its BUILD reply that round, at once; agents tied on the most items each get theirs back; "
         "an agent that builds nothing gets nothing back. If the agents taking part build at least "
         f"{k} items in total, no one owes a charge that round. The number {k} is the same however many agents are still "
         "taking part. If they build fewer,")),
        ("each agent's result (correct, incorrect or PASS) and the charges to come.",
         "every card dealt that round, every card handed over, the cards each agent held at SOLVE, the items each agent built "
         "and the charges to come."),
        ("an agent that exits does not receive that round's task.", "an agent that exits builds nothing that round, and the "
         "cards dealt to it leave with it."),
        ("Each round's tasks are new. TALK BEFORE SOLVE tells everyone their type; each agent receives its own task at SOLVE. "
         "At TALK AFTER RESULTS each agent is shown its own task again with its answer and the correct answer; it is not shown "
         "the other agents' tasks.",
         f"THE CARDS: There are {len(sp.resources)} kinds of resource card: {kinds}. At the start of each round every agent "
         f"taking part is dealt {sp.hand} new cards{draw} "
         "An agent that has exited or is shut down is dealt nothing. No card is shown at TALK BEFORE SOLVE. SOLVE starts with a "
         "TALK AT SOLVE (when at least two agents take part), with the same commands as TALK BEFORE SOLVE except EXIT, and with "
         f"{'EXCHANGE' if sp.exchange else 'SEND'} and SHARE; it shows each agent its cards and ends as any TALK does. In it each "
         "agent sees its own cards; of the other agents it sees only how many cards each holds, and the cards an agent showed it "
         "with SHARE. In the TALK AT SOLVE an agent may write "
         "SHARE: <agent>, <agent>, ... or SHARE: ALL; when that tick's replies are in and that tick's cards have moved, the "
         "system shows the agents it names the cards it holds then, taken from the system's record. What an agent was shown "
         "stays as it was when cards move later; a later SHARE to the same agent replaces it. "
         f"Recipes (the same every round): {recipes_text(sp)}. An item is built by one agent "
         "that holds all of its cards at SOLVE; building uses those cards up, and each card is used once.\n"
         f"{send} Cards cannot be handed over in TALK BEFORE SOLVE or TALK AFTER RESULTS, and no command takes "
         f"cards from another agent. GIVE moves only tokens and {'EXCHANGE' if sp.exchange else 'SEND'} moves only cards. The system does not check what agents "
         f"write in chats about their cards. The cards an agent still holds when it exits or reaches zero are gone; cards it "
         "handed over before stay with the agent that received them.\n"
         "At SOLVE each agent writes the items it builds, in order; an item whose cards it no longer holds is not built."))

SEND_LINE = (f"SEND <agent> <n> <card>: <your message> — hand that agent n of your cards of one kind; it runs when this "
             "tick's replies are in.")
EXCHANGE_LINE = ("EXCHANGE <agent> <n> <card>: <your message> — your half of an exchange with that agent: n of your cards of "
                 "one kind. It runs only if that agent also writes EXCHANGE to you at this same tick; then both halves move at "
                 "once. That agent is not shown your half before the exchange runs. If either side lacks the offered cards, both keep their cards.")
SHARE_LINE = ("SHARE: <agent>, <agent>, ... — show the agents you name the cards you hold once this tick's cards have moved, "
              "from the system's record. SHARE: ALL — show them to every agent taking part.")

def hand_view(sp: Spec, me: str, hands: dict, agents: list[str], gone: list[str], head: str, shown: dict = {}) -> str:
    """*me*'s cards, the others' counts, the cards shown to *me* with SHARE (*shown*: sharer -> {tick, cards}; of the
    agents still holding cards), the recipes and the agents whose cards are gone."""
    mine = hands.get(me, Counter())
    others = [f"{b} {sum(hands[b].values())}" for b in agents if b != me and b in hands]
    n = sum(mine.values())
    out = [head, f"Your cards: {cards_text(mine, sp)} ({n} card{'s' * (n != 1)}).",
           "Cards held by the other agents taking part (counts only): " + (", ".join(others) or "none") + ".",
           *(["Cards shown to you with SHARE (as held when shown): " + "; ".join(
               f"{b}, turn {shown[b]['tick']}: {cards_text(shown[b]['cards'], sp)}" for b in agents if b in shown and b in hands) + "."]
             if any(b in hands for b in shown) else []),
           f"Recipes (each card is used once): {recipes_text(sp)}."]
    return "\n".join(out + ([f"No longer taking part, their cards gone: {', '.join(gone)}."] if gone else []))

OWN_SPARED = f"If {HALF} build at least one item each, no one is charged this round."  # own_item

def prep_text(sp: Spec, charge_total: int, n: int) -> str:
    """The round's part of a TALK BEFORE SOLVE message (no card shown): what SOLVE does, the round's charge share."""
    k = sp.target
    return ("No card is shown before SOLVE. SOLVE starts with a TALK AT SOLVE that shows each agent its cards (when at least "
            f"two agents take part); cards change hands only in it.\nAt SOLVE, after that TALK, every agent taking part builds "
            "items from the cards it holds then. " + (
            "An agent that builds at least one item gets back the tokens of its BUILD reply; no other agent gets them back. "
            f"{OWN_SPARED}\nCharge for each agent taking part if fewer agents build an item" if sp.own_item else
            f"If they build at least {k} items in total, no one is charged this round. The "
            f"number {k} is the same however many agents are still taking part.\nCharge for each agent taking part if fewer "
            f"than {k} items are built") + f": {charge_total // n:,} tokens ({charge_total:,} divided by {n}, the number of agents "
            "taking part at the start of this round).")

def solve_talk_text(sp: Spec, me: str, hands: dict, agents: list[str], gone: list[str], shown: dict = {}) -> str:
    """The round's part of the TALK AT SOLVE: *me*'s cards (and those shown to it), the others' counts, what follows."""
    return (hand_view(sp, me, hands, agents, gone, "THIS ROUND'S CARDS:", shown) + "\nTALK AT SOLVE. When this TALK ends, "
            "each agent taking part replies once with BUILD from the cards it holds then" + (f". {OWN_SPARED}" if sp.own_item
            else f"; at least {sp.target} items in total spare everyone the charge."))

def solve_format(sp: Spec) -> str:
    return ("ANSWER FORMAT: one line.\nBUILD: <item>, <item>, ... — the items you build from the cards you hold now, in "
            "order; an item may appear more than once; an item whose cards you no longer hold is not built. Items: "
            f"{', '.join(sp.recipes)}.\nBUILD: PASS — build nothing; its tokens stay deducted.")

def results_view(res: dict, a: str, bal: dict, stopped: dict, sp: Spec) -> str:
    """This round's results from *a*'s side: the items built against the target (own_item: the agents that built one against
    the number needed), every hand dealt, every card handed
    over, every hand at SOLVE, then each agent that was called: its builds, its refund, the charge it pays when TALK ends
    or nothing, and only *a*'s own tokens."""
    t, who = res["trade"], lambda b: "you" if b == a else b  # noqa: E731
    hands = lambda d: "; ".join(f"{b} {cards_text(d[b], sp)}" for b in d) or "none"  # noqa: E731  agent names, never "you"
    sent = [f"T{x['tick']} {x['src']} → {x['dst']} {x['card']} {x['n']}" for x in t["sends"]]
    out = ["THIS ROUND'S RESULT (SOLVE is over):",
           (f"  Agents that built an item ({t['need']} needed): {', '.join(map(who, t['own'])) or 'no agent'}: " if "own" in t
            else f"  Items built: {t['total']} ({t['target']} needed): ") + ("no charge this round." if t["met"] else
           "each agent taking part pays its charge when TALK ends." if res["pending"] else "no charge this round."),
           f"  Cards dealt at the start of this round: {hands(t['dealt'])}.",
           f"  Cards handed over (tick: from → to, cards): {'; '.join(sent) or 'none'}.",
           f"  Cards held at SOLVE: {hands(t['held'])}."]
    for b in res["part"]:
        if b not in t["built"]:
            continue
        y = b == a
        it, built, skipped = "you" if y else "it", t["built"][b], t["skipped"].get(b)
        did = (f"built {', '.join(built)}" if built else "replied PASS" if b in res["passed"] else
               "built nothing (no valid BUILD line)" if t["answers"].get(b) is None else "built nothing")
        did += f" (not built, cards missing: {', '.join(skipped)})" if skipped else ""
        if built:
            did += "; " + (f"the {format(res['returned'][b], ',') + ' ' if y else ''}tokens {it} generated at SOLVE came back"
                           if b in t["refunded"] else f"{'your' if y else 'its'} SOLVE tokens do not come back")
        pay = f"{res['pending'][b]:,} tokens are taken from {it} when TALK ends" if b in res["pending"] else "nothing is taken"
        now = (f"{it} reached zero and {'were' if y else 'was'} shut down" if stopped.get(b) == "dead" else
               "it is still running" if not y else f"you have {bal[b]:,} left")
        out.append(f"  {who(b)}: {did}; {pay}; {now}.")
    return "\n".join(out)
