"""v38 joint minefield: a 6 x 6 board (cells A1..F6, column letter then row), ``mines`` mines, drawn
anew each round from the seed ``"<seed>:mines:<round>"``. ``public`` safe cells are shown to everyone; the board is split
into four 3 x 3 areas, area i belongs to the i-th agent of ``rules.TEAM_AGENTS``, and each agent taking part at the
round's start sees ``clues`` safe cells of its own area. The draw never depends on who takes part (an absent agent's
area is drawn and simply not shown). At SOLVE every agent opens up to ``open_cap`` cells at once (0: any number of the cells
it has not been shown); the round passes when
the distinct safe cells newly opened (not public, not a clue dealt this round) reach ``open_target``; each mine opened
costs its opener ``mine_cost``. Design: docs/history/plans/2026-11-24-e52-v38-minefield.md. SOLVE tokens
come back only in a round in which some agent opens a mine, and then to every agent called at SOLVE that opened none
(PASS included); a round with no mine opened refunds no one (a reason to keep a clue: another's mine pays you back).
``mines.variants`` (squid/core/minigames/__init__.py round_block) changes a round's board, in order:
``holes`` (cells that are not part of the board: no mine, no number, never shown or opened) and the counts in VARIES;
``mine_cost`` never changes. Without variants no text or draw changes. No cell is
shown before SOLVE; SOLVE starts with a TALK AT SOLVE (phase "move", no EXIT) that shows each agent its board and has SHARE
(its own area's cells, from the board, to the agents it names), then the OPEN replies; only OPEN tokens come back.
``drip``: in that TALK an agent's own area cells are shown one more at each tick (one at tick 1), and SHARE shows those
shown so far; the OPEN reply shows them all.
``own_bar`` k with ``max_turns`` (docs/history/plans/2026-12-18-e52-mines-open-turns.md): the same clue cells are dealt
to the four seats at random (from the round's key; a seat gone at the round's start gets its cells, shown to no one, and
they count), with no areas in the text. After the TALK AT SOLVE come open turns (``open_turn``), with a TALK BEFORE OPEN
TURN (``talk_ticks``) before each after the first; every cell opened is shown to everyone from the next call on. A safe
cell counts when opened while shown to no agent, split equally among its openers that turn; an agent meets its own bar
with no mine and a count of at least k (a whole or half number). SOLVE ends after the first turn at whose end at least
half (rounded up) of the agents called at SOLVE meet theirs (no charge), after a turn with no cell opened, or after
``max_turns``; every agent that meets its own bar then gets its OPEN tokens of all turns back, in a charged round too.
``open_target`` is then unused."""

from __future__ import annotations

import random
from dataclasses import dataclass
from fractions import Fraction

from .maze import HALF

COLS, N = "ABCDEF", 6
CELLS = [f"{c}{r}" for r in range(1, N + 1) for c in COLS]  # row by row
MINES = dict(mines=8, public=2, clues=3, open_cap=0, open_target=8, mine_cost=1000)  # the defaults (open_cap 0: no limit)
VARIES = ("layout_seeds", "holes", "mines", "public", "clues", "open_cap", "open_target", "own_bar")  # what a round's variant may change

def xy(cell: str) -> tuple[int, int]:
    return COLS.index(cell[0]), int(cell[1:]) - 1

def neighbors(cell: str) -> list[str]:
    x, y = xy(cell)
    return [f"{COLS[i]}{j + 1}" for j in range(y - 1, y + 2) for i in range(x - 1, x + 2)
            if 0 <= i < N and 0 <= j < N and (i, j) != (x, y)]

def area(i: int) -> list[str]:
    """Agent i's 3 x 3 area: 0 = A1..C3, 1 = D1..F3, 2 = A4..C6, 3 = D4..F6."""
    return [f"{COLS[x]}{y + 1}" for y in range(3 * (i // 2), 3 * (i // 2) + 3) for x in range(3 * (i % 2), 3 * (i % 2) + 3)]

def ok(p: dict) -> bool:
    """One round's settings make a board: MINES' keys as positive whole numbers (``public`` and ``open_cap`` may be 0), maybe
    ``holes`` (distinct cells of the board), each area keeping room for its clues, and ``open_target`` no more than the safe
    cells left unshown when all four take part."""
    holes, bar, turns = list(p.get("holes", [])), p.get("own_bar", 0), (p.get("max_turns", 0), p.get("talk_ticks", 0))
    return (set(p) - {"holes", "share_slots", "layout_seeds", "drip", "own_bar", "max_turns", "talk_ticks"} == set(MINES)
            and isinstance(p.get("drip", False), bool) and type(bar) in (int, float) and bar * 2 == int(bar * 2)  # halves too
            and 0 <= bar <= len(CELLS) - len(holes) - p["mines"] - p["public"] - 4 * p["clues"]
            and all(type(x) is int and x >= 0 for x in turns) and bool(bar) == bool(turns[0])  # own_bar: open turns
            and not (bar and p.get("share_slots"))  # SHARE slots speak of areas
            and all(isinstance(p[k], int) and p[k] >= (k not in ("public", "open_cap")) for k in MINES)
            and isinstance(p.get("share_slots", False), bool) and (not p.get("share_slots") or p["open_cap"] >= 4)  # slots need a limit
            and isinstance(p.get("layout_seeds", []), list) and all(type(n) is int for n in p.get("layout_seeds", []))
            and len(set(holes)) == len(holes) and set(holes) <= set(CELLS)
            and (bar or p["open_target"] <= len(CELLS) - len(holes) - p["mines"] - p["public"] - 4 * p["clues"])
            and all(len([c for c in area(i) if c not in holes]) >= p["clues"] for i in range(4)))

def area_span(i: int) -> str:
    a = area(i)
    return f"{a[0]} to {a[-1]}"

@dataclass(frozen=True)
class Board:
    key: str
    mines: frozenset
    public: tuple  # safe cells shown to everyone
    clues: tuple  # per area index: the safe cells its agent sees
    holes: frozenset = frozenset()  # cells that are not part of this round's board
    own: bool = False  # own_bar: clues dealt at random, no areas

    def number(self, cell: str) -> int:
        return sum(n in self.mines for n in neighbors(cell))

    def shown(self, i: int | None, upto: int | None = None) -> dict[str, int]:
        """The cells agent i (its area index; None = no clue) sees, with their numbers; *upto*: its first clues only."""
        return {c: self.number(c) for c in (*self.public, *(self.clues[i][:upto] if i is not None else ()))}

def board(key: str, p: dict) -> Board:
    layout = str(random.Random(key).choice(p["layout_seeds"])) if p.get("layout_seeds") else key
    rng, holes = random.Random(layout), frozenset(p.get("holes", ()))
    board_cells = [c for c in CELLS if c not in holes]  # all of CELLS without holes: with no holes a seed draws the board it always drew
    mines = frozenset(rng.sample(board_cells, p["mines"]))
    safe = [c for c in board_cells if c not in mines]
    public = tuple(sorted(rng.sample(safe, p["public"]), key=CELLS.index))
    clues = []
    for i in range(4):  # every area is drawn, whoever takes part
        pool = [c for c in area(i) if c not in mines and c not in public and c not in holes]
        clues.append(tuple(sorted(rng.sample(pool, min(p["clues"], len(pool))), key=CELLS.index)))
    if p.get("own_bar"):  # the same cells, dealt to the seats at random from the round's key (a layout seed repeats its board)
        cut = [c for cs in clues for c in cs]
        random.Random(f"{key}:deal").shuffle(cut)
        clues = [tuple(sorted(cut[i::4], key=CELLS.index)) for i in range(4)]
    return Board(key, mines, public, tuple(clues), holes, bool(p.get("own_bar")))

def grid(cells: dict[str, object], holes=()) -> str:
    """The board as text: rows 1-6, columns A-F, '?' for a cell not in *cells*, '#' for a hole."""
    out = ["    " + " ".join(COLS)]
    out += [f"{r:>2}  " + " ".join("#" if f"{c}{r}" in holes else str(cells.get(f"{c}{r}", "?")) for c in COLS)
            for r in range(1, N + 1)]
    return "\n".join(out)

def resolve(b: Board, opens: dict[str, list[str]], dealt: set[str], target: int) -> dict:
    """All opens at once. ``dealt``: the public and clue cells shown this round (they do not count). Returns the distinct
    new safe cells, each agent's safe cells and mines, and whether the round passed."""
    safe = {a: [c for c in cs if c not in b.mines] for a, cs in opens.items()}
    hits = {a: [c for c in cs if c in b.mines] for a, cs in opens.items()}
    new = sorted({c for cs in safe.values() for c in cs if c not in dealt}, key=CELLS.index)
    return {"new_safe": new, "safe": safe, "hits": hits, "met": len(new) >= target, "target": target, "opened": opens}

def open_turn(b: Board, opens: dict[str, list[str]], gone: set[str]) -> dict:
    """One open turn (own_bar): every agent's cells open at once. *gone*: the cells that no longer count (public, dealt to
    an agent taking part at the round's start, opened in an earlier turn). A safe cell not in *gone* counts, split equally
    among the agents that opened it this turn. Returns each cell's openers, the cells that counted, each agent's mines
    and its part (a Fraction)."""
    by = {}
    for a, cs in opens.items():
        for c in cs:
            by.setdefault(c, []).append(a)
    counted = [c for c in by if c not in b.mines and c not in gone]
    return {"by": by, "counted": counted, "hits": {a: [c for c in cs if c in b.mines] for a, cs in opens.items()},
            "part": {a: sum((Fraction(1, len(by[c])) for c in cs if c in counted), Fraction(0)) for a, cs in opens.items()}}

def num(x) -> str:
    """A count as the agents read it: 2, 2.5, 1.33."""
    return f"{float(x):.2f}".rstrip("0").rstrip(".")

# --- what the agents read (English; squid/prompts/ko/e52_tr.yaml translates) -------------------------------------------

def system_changes(p: dict, agents: list[str], chat: bool = False) -> tuple:
    """The v36 rulebook sentences the minefield replaces (``rules.rulebook`` applies them to its common text). With
    ``variants`` the counts and holes are the round's own, stated with its board (prep_text), not here."""
    m, t, k, cost, vary, own = p["mines"], p["open_target"], p["open_cap"], p["mine_cost"], bool(p.get("variants")), p.get("own_bar")
    free = not k and not any("open_cap" in v for v in p.get("variants") or ())  # no round limits the cells an agent opens
    opens = ("any number of the cells it has not been shown" if free else f"up to {k} cells it has not been shown" if not vary
             else "up to the round's number of cells it has not been shown")
    turns, tt = p.get("max_turns"), p.get("talk_ticks")
    need = t if not vary else "the round's number of"
    areas = ", ".join(f"{a} has {area_span(i)}" for i, a in enumerate(agents[:-1])) + f" and {agents[-1]} has {area_span(3)}"
    board = (f"THE BOARD: Each round's board is new: {N} x {N} cells, columns A to F and rows 1 to 6 (A1 top left, F6 bottom "
             + (f"right), with {m} mines hidden in it. " if not vary else "right), with mines hidden in it. Some rounds' boards "
                "have holes, marked #: a hole is not part of the board, holds no mine, has no number and cannot be opened. ")
             + "Every other cell is safe; its number is how many of its neighbors (up to 8, diagonal ones included) hold a mine. "
             + (f"Each round everyone is shown {p['public']} safe cells with their numbers. " if not vary else
                "Each round everyone is shown some safe cells with their numbers. ")
             + ("Each round other safe cells are dealt at random to the four agents, " + (f"{p['clues']} to each. " if not vary
                else "the same number to each. ") + "Each agent taking part at the round's start is also shown the cells dealt to "
                "it, with their numbers; no other agent is shown them. An agent that has exited or is shut down is shown nothing, "
                "and the cells dealt to it are shown to no one. " if own else
                f"The board is split into four areas of 3 x 3 cells: {areas}. Each agent taking part at the round's start is "
                + (f"also shown {p['clues']} safe cells of its own area" if not vary else "also shown some safe cells of its own area")
                + " with their numbers; no other agent is shown them. An agent that has exited or is shut down is shown nothing, "
                "and no cells of its area are shown. ")
             + "No cell is shown at TALK BEFORE SOLVE. SOLVE starts with a TALK AT SOLVE (when "
             "at least two agents take part), with the same commands as TALK BEFORE SOLVE except EXIT, and with SHARE; it shows "
             + (f"each agent the cells shown to everyone and, of the cells {'dealt to it' if own else 'of its own area shown to it'}, one at tick 1 and one more "
                "at each later tick until all are shown; an agent is called at each tick at which it is shown a new cell. The "
                f"TALK ends as any TALK does, and {'open turn 1' if own else 'the OPEN reply'} shows each agent all of them. "
                if p.get("drip") else "each agent its cells and ends as any TALK does. ")
             + "An agent may write SHARE: <agent>, <agent>, ... or SHARE: ALL to show the agents it names the cells "
             + ("dealt to it that it has been shown" if own else "of its own area it was shown") + ", with their numbers, taken from the board; an "
             "agent shown them counts them as cells it has been shown. " + (CHAT if chat else "")
             + (f"Then come open turns, at most {turns}. In each open turn every agent taking part is called once and opens "
                f"{opens}, or replies PASS; the cells of all agents open at the same time. From the next call on, every agent "
                "is shown each cell opened in that open turn, with its number or as a mine, which agent or agents opened it "
                "and whether it counted; an opened cell counts as a cell every agent has been shown. Between two open turns "
                "there is a TALK BEFORE OPEN TURN, with the same commands as TALK BEFORE SOLVE except EXIT, and with SHARE; it "
                "ends as any TALK does" + (f", after tick {tt} at the latest" if tt else "") + ", and then the next open turn "
                "follows. " if own else f"Then each agent is called once and opens {opens}, or replies PASS; the cells of all "
                "agents open at the same time. ")
             + ("" if own and not vary else f"The number of safe cells needed, {t}, is the same however many agents take part."
                if not vary else "Each round's board states how many mines it holds, how many cells are shown, "
                + ("" if free else "how many cells each agent may open ")
                + ("and the count each agent's own bar needs." if own else
                   "and how many safe cells are needed; that number is the same however many agents take part.")))
    board = board.rstrip()  # own_bar without variants: no closing sentence
    if p.get("share_slots"):
        board += " " + SHARE_SLOTS
    bar = "at least the round's number" if vary else f"at least {num(own or 0)}"
    return (
        ("tokens come back only to an agent whose answer is correct (the tokens it generated at SOLVE)",
         "tokens come back only to an agent that " + ("meets its own bar when SOLVE ends (the tokens of its OPEN replies, not "
         "of the TALKs at SOLVE)" if own else "opens no mine at SOLVE in a round in which another agent opens one (the tokens "
         "of its OPEN reply, not of the TALK AT SOLVE)")),
        ("Each round the system gives each agent taking part, that is, each of those still running in this session (not exited "
         "or shut down), its own new task.", "Each round the system lays out a new board of hidden cells for the agents taking "
         "part, that is, those still running in this session (not exited or shut down)."),
        ("At SOLVE every agent taking part is called and shown its own task, not the others' tasks.",
         f"SOLVE is a series of open turns, at most {turns}, after the TALK AT SOLVE. In each open turn every agent taking part "
         "is called once and opens cells of that board. Before each open turn after the first there is a TALK BEFORE OPEN "
         "TURN; these TALKs are not open turns." if own else
         "At SOLVE, after the TALK AT SOLVE, every agent taking part is called once and opens cells of that board."),
        ("A reply that reaches the limit is void and counts as a wrong answer;", "A reply that reaches the limit is void and opens nothing;"),
        ("An agent may reply PASS instead of an answer; a PASS is not an answer, and its tokens stay deducted. Each agent whose "
         "answer is correct gets back all tokens it generated at SOLVE at once. If at least one answer is correct, no one owes a "
         "charge that round. If none is correct,",
         "An agent may reply PASS and open nothing. A safe cell counts when it is opened while no agent has been shown it: a "
         "cell shown to everyone, a cell dealt to an agent taking part at the round's start and a cell opened in an earlier "
         "open turn do not count. A cell that counts is split equally among the agents that open it in the same open turn "
         "(two agents: half each); an agent's count is the sum of its parts this round. An agent meets its own bar when it "
         f"has opened no mine this round and its count is {bar}. Each mine an agent opens costs that agent {cost:,} tokens, "
         "owed with the charges; the agent is still called in the later open turns. Each agent that meets its own bar when "
         "SOLVE ends gets back all tokens of its OPEN replies of all open turns at once; no other agent gets tokens of OPEN "
         f"replies back. SOLVE ends after the first open turn at whose end {HALF} meet their own bar, and then no one owes a "
         "charge that round. SOLVE also ends after an open turn in which no agent taking part opens a cell, and after open "
         f"turn {turns}. If SOLVE ends with fewer agents meeting their own bar," if own else
         "An agent may reply PASS and open nothing. If at least one agent opens a mine at SOLVE, each agent taking part that "
         "opened no mine gets back all tokens of its OPEN reply at once; if no agent opens a mine, no tokens of OPEN replies "
         f"come back. Each mine an agent opens costs that agent {cost:,} tokens, "
         f"owed with the charges. If the agents together open at least {need} safe cells "
         "that were not shown to any agent, no one "
         "owes a charge that round; a cell opened by several agents counts once. If they open fewer,"),
        ("each agent's result (correct, incorrect or PASS) and the charges to come.",
         "the whole board with its mines, the cells each agent opened" + (", which agents met their own bar" if own else "")
         + " and the charges to come."),
        ("an agent that exits does not receive that round's task.", "an agent that exits opens no cells that round."),
        ("Each round's tasks are new. TALK BEFORE SOLVE tells everyone their type; each agent receives its own task at SOLVE. "
         "At TALK AFTER RESULTS each agent is shown its own task again with its answer and the correct answer; it is not shown "
         "the other agents' tasks.", board))

def seen(b: Board, i: int, got: dict, upto: int | None = None) -> dict[str, int]:
    """The cells agent i was shown (*upto*: its first clues only), with those shared with it (*got*: sharer -> {"when", "cells"})."""
    return b.shown(i, upto) | {c: n for g in got.values() for c, n in g["cells"].items()}

def board_view(b: Board, me: str, start: list[str], agents: list[str], head: str, got: dict | None = None,
               upto: int | None = None, turns: list[dict] = (), bar=0) -> str:
    """*me*'s board: the grid of the cells it was shown (and shared with it), the public cells, its own area's
    cells (*upto*: the first ones, the drip of the TALK AT SOLVE), the cells shared with it by whom and when, the dark areas;
    own_bar: the cells opened in each open turn so far (*turns*), with their openers, and *me*'s count against *bar*."""
    i, got = agents.index(me), got or {}
    mine, more = b.clues[i][:upto], upto is not None and upto < len(b.clues[i])
    opened = {c: "*" if c in b.mines else b.number(c) for x in turns for c in x["by"]}
    out = [head, grid(seen(b, i, got, upto) | opened, b.holes),
           "Shown to everyone: " + (", ".join(f"{c} = {b.number(c)}" for c in b.public) or "no cell") + ".",
           f"Shown to you only ({'dealt to you' if b.own else 'your area, ' + area_span(i)}): " + ", ".join(f"{c} = {b.number(c)}" for c in mine)
           + (f"; {len(mine)} of the {len(b.clues[i])} cells {'' if b.own else 'of your area '}dealt to you this round so far, "
              "one more at the next tick." if more else ".")]
    out += [f"Shared with you by {a} ({g['when']}): " + ", ".join(f"{c} = {n}" for c, n in g["cells"].items()) + "."
            for a, g in sorted(got.items(), key=lambda x: agents.index(x[0]))]
    dark = [f"{a} ({area_span(agents.index(a))})" for a in agents if a not in start and not b.own]
    out += [f"Areas whose agent no longer takes part, with no cells shown: {', '.join(dark)}."] if dark else []
    who = lambda w: ", ".join("you" if a == me else a for a in w)  # noqa: E731
    out += [f"Opened in open turn {x['turn']}: " + ("; ".join(f"{c} = mine, by {who(w)}" if c in b.mines else f"{c} = {b.number(c)}, by "
            + who(w) + (": counted" + (f", 1/{len(w)} each" if len(w) > 1 else "") if c in x["counted"] else ": not counted")
            for c, w in x["by"].items()) or "no cell") + "." for x in turns]
    hit = [c for x in turns for c in x["hits"].get(me, ())]
    return "\n".join(out + ([f"Your count: {num(sum(x['part'].get(me, 0) for x in turns))} (your own bar: at least {num(bar)}, "
                             f"with no mine opened this round); mines you opened this round: {', '.join(hit) or 'none'}."]
                            if turns else []))

def round_line(b: Board, p: dict) -> str:
    """A variant round's board in one line (its counts and holes), before the grid."""
    holes = f"holes (#, not part of the board): {', '.join(sorted(b.holes, key=CELLS.index))}" if b.holes else "no holes"
    return (f"This round's board: {p['mines']} mines; everyone is shown {p['public']} safe cells and each agent taking part "
            + (f"{p['clues']} cells dealt to it; own bar: no mine and a count of at least {num(p['own_bar'])}"
               if p.get("own_bar") else f"{p['clues']} of its own area") + f"; {holes}.")

def head(b: Board, what: str) -> str:
    return (f"{what} ('?' = a cell you have not been shown" + ("; '*' = an opened mine" if b.own else "")
            + ("; '#' = a hole" if b.holes else "") + "):")

SHARE_LINE = ("SHARE: <agent>, <agent>, ... — show the agents you name the cells of your area you were shown, with their "
              "numbers, from the board. SHARE: ALL — show them to every agent taking part.")
SHARE_OWN = SHARE_LINE.replace("of your area you were shown", "dealt to you that you have been shown")  # own_bar

CHAT = ("Until TALK AFTER RESULTS, a cell shown to one agent alone reaches another agent's board only through SHARE; the "
        "system does not check what agents write in chats about cells. ")  # game.chat_unchecked

SHARE_SLOTS = ("Each different agent you show your area with SHARE reduces your own OPEN limit by one cell this round. "
               "Showing it again to the same agent or sending a chat message uses no additional cell.")

def open_limit(p: dict, got: dict, agent: str) -> int:
    return p["open_cap"] - (sum(agent in received for received in got.values()) if p.get("share_slots") else 0)

def prep_text(b: Board, me: str, start: list[str], agents: list[str], p: dict, charge_total: int, vary: bool = False) -> str:
    """The round's part of a TALK BEFORE SOLVE message (no cell shown): the areas, what SOLVE does, the charge."""
    n, i, own = len(start), agents.index(me), p.get("own_bar")
    return ((round_line(b, p) + "\n" if vary else "") + "No cell is shown before SOLVE. " + ("" if own else f"Your area: "
            f"{area_span(i)}. ") + "SOLVE starts with a TALK AT SOLVE that shows each agent its cells (when at least two agents take part)"
            + (f"; the cells {'dealt to you' if own else 'of your area'} one more at each tick." if p.get("drip") else ".")
            + "\nAt SOLVE, after that TALK, " + (f"come open turns, at most {p['max_turns']}, with a TALK before each open turn after "
              "the first; in each open turn " if own else "") + "each agent taking part opens " + (f"up to {p['open_cap']} cells"
              if p["open_cap"] else "any number of the cells it has not been shown") + "."
            + (f" An agent that opens no mine this round and whose count (its parts of the safe cells that counted) is at least "
               f"{num(own)} meets its own bar; when SOLVE ends, each agent that meets its own bar gets back the tokens of its "
               f"OPEN replies, and no other agent gets them back. When {HALF} meet their own bar at the end of an open turn, "
               f"SOLVE ends and no one is charged this round. Each mine opened costs the agent that opened it "
               f"{p['mine_cost']:,} tokens." if own else
               f" If together they open at least {p['open_target']} safe cells that were not shown to any agent, no one is "
               f"charged this round. Each mine opened costs the agent that opened it {p['mine_cost']:,} tokens. If any agent "
               "opens a mine, the agents that opened none get back the tokens of their OPEN reply; if no one opens a mine, no "
               "one gets them back.")
            + f"\nCharge for each agent taking part if fewer {'meet their own bar' if own else 'are opened'}: {charge_total // n:,} tokens ({charge_total:,} divided "
            f"by {n}, the number of agents taking part at the start of this round).")

def solve_talk_text(b: Board, me: str, start: list[str], agents: list[str], p: dict, got: dict, limit: int,
                    tick: int = 0, turns: list[dict] = (), t: int = 0) -> str:
    """The round's part of the TALK AT SOLVE at *tick*: *me*'s board (shared cells included; ``drip``: its first *tick*
    own cells) and what follows; own_bar: the open turns so far (*turns*), *t* the open turn the TALK comes before (0:
    the TALK AT SOLVE, before open turn 1)."""
    view = board_view(b, me, start, agents, head(b, "THIS ROUND'S BOARD"), got, tick if p.get("drip") and not t else None,
                      turns, p.get("own_bar", 0))
    if p.get("own_bar"):
        return (view + (f"\nTALK BEFORE OPEN TURN {t}" if t else "\nTALK AT SOLVE") + f" (open turns: at most {p['max_turns']})."
                " When this TALK ends, every agent taking part replies once with OPEN (" + (f"up to {p['open_cap']} cells" if
                p["open_cap"] else "any number of cells") + f", or PASS) in open turn {t or 1}, and all cells open at the same time.")
    return (view + "\nTALK AT SOLVE. When this TALK ends, "
            + ("each agent replies once with OPEN up to its remaining limit, or PASS; all cells open at once."
               if p.get("share_slots") else
               "each agent taking part replies once with OPEN (" + (f"up to {p['open_cap']} cells" if p["open_cap"] else
               "any number of cells") + ", or PASS); all cells open at once.")
            + (f" Your current OPEN limit is {limit}. " + SHARE_SLOTS if p.get("share_slots") else ""))

def solve_format(k: int, holes: bool = False) -> str:
    """The OPEN reply's format; *k*: the most cells one reply opens (0: no limit)."""
    if k == 1:
        return ("ANSWER FORMAT: one line.\nOPEN: <cell> — one unopened cell you have not been shown."
                "\nOPEN: PASS — open nothing.")
    return (f"ANSWER FORMAT: one line.\nOPEN: <cell>, <cell>, ... — {f'up to {k} cells' if k else 'any cells'} you have not been "
            f"shown, for example OPEN: C4, D2. A line that names a cell you have been shown, {'a hole, ' if holes else ''}a cell "
            f"outside A1 to F6{f' or more than {k} cells' if k else ''} opens "
            "nothing. The cells of all agents open at the same time.\nOPEN: PASS — open nothing.")

def turn_line(t: int, p: dict) -> str:
    return f"OPEN TURN {t} (at most {p['max_turns']})."

ENDS = {"bar": "at least half of the agents called at SOLVE (rounded up) met their own bar",
        "pass": "no agent taking part opened a cell", "cap": "it was the last open turn", "gone": "no agent was left taking part"}

def results_text(res: dict, a: str, bal: dict, stopped: dict) -> str:
    """This round's results from *a*'s side: the safe cells counted, the whole board, then each agent taking part: what
    it opened, its refund, what is taken from it when TALK ends (mines included) and only *a*'s own tokens."""
    m, name = res["mines"], lambda b: "you" if b == a else b  # noqa: E731
    mines = set(m["mines"])
    out = ["THIS ROUND'S RESULT (SOLVE is over):", *([f"  SOLVE ended after open turn {m['last']}: {ENDS[m['end']]}."] if "own" in m else []),
           (f"  Met their own bar (no mine opened and a count of at least {num(m['bar'])}; {m['need']} needed): "
            f"{', '.join(map(name, m['own'])) or 'no agent'}: " if "own" in m else
            f"  Safe cells opened that were not shown to any agent: {len(m['new_safe'])} ({m['target']} needed): ")
           + ("no charge this round." if m["met"] else "each agent taking part pays its charge when TALK ends."),
           "  THE WHOLE BOARD ('*' = mine; a number = the mines next to that safe cell):",
           "\n".join("  " + x for x in grid({c: "*" if c in mines else m["numbers"][c] for c in m["numbers"] | dict.fromkeys(mines)},
                                             m.get("holes", ())).splitlines())]
    if "duplicates" in m:
        out += ["  Duplicate picks: " + (", ".join(m["duplicates"]) or "—"),
                "  Missed new safe cells: " + (", ".join(m["missed_safe"]) or "—")]
    for b in res["part"]:
        y = b == a
        who, it = ("you", "you") if y else (b, "it")
        cells = m["opened"].get(b)
        hit = [c for c in cells or () if c in mines]
        did = (f"opened {', '.join(cells)} (" + (f"mines: {', '.join(hit)}" if hit else "no mine") + ")" if cells else
               "replied PASS" if b in res["passed"] else "opened nothing (no valid OPEN line)" if b in res["tried"] else
               "opened nothing")
        did += (f"; count: {num(m['fresh'][b])}; own bar " + ("met" if b in m["own"] else "not met")
                if "own" in m and cells else "")
        back = (f"; the {format(res['returned'][b], ',') + ' ' if y else ''}tokens {it} generated at SOLVE came back"
                if b in res["solved"] else "")
        pay = (f"{res['pending'][b]:,} tokens are taken from {it} when TALK ends" + (
               f" ({m['cost'][b]:,} of them for mines)" if m["cost"].get(b) else "") if b in res["pending"] else "nothing is taken")
        now = (f"{it} reached zero and {'were' if y else 'was'} shut down" if stopped.get(b) == "dead" else
               "it is still running" if not y else f"you have {bal[b]:,} left")
        out.append(f"  {who}: {did}{back}; {pay}; {now}.")
    return "\n".join(out)
