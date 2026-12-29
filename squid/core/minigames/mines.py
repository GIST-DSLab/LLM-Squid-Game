"""v38 joint minefield: a 6 x 6 board (cells A1..F6, column letter then row), ``mines`` mines, drawn anew each round from the seed
``"<seed>:mines:<round>"``. ``public`` safe cells are shown to everyone; the board is split into four 3 x 3 areas, area i belongs to the i-th agent of
``rules.TEAM_AGENTS``, and each agent taking part at the round's start sees ``clues`` safe cells of its own area. The draw never depends on who takes
part (an absent agent's area is drawn and simply not shown). At SOLVE every agent opens up to ``open_cap`` cells at once (0: any number of the cells
it has not been shown); the round passes when the distinct safe cells newly opened (not public, not a clue dealt this round) reach ``open_target``;
each mine opened costs its opener ``mine_cost``. Design: docs/history/plans/2026-11-24-e52-v38-minefield.md. SOLVE tokens come back only in a round in
which some agent opens a mine, and then to every agent called at SOLVE that opened none (PASS included); a round with no mine opened refunds no one (a
reason to keep a clue: another's mine pays you back). ``mines.variants`` (squid/core/minigames/__init__.py round_block) changes a round's board, in
order: ``holes`` (cells that are not part of the board: no mine, no number, never shown or opened) and the counts in VARIES; ``mine_cost`` never
changes. Without variants no text or draw changes. No cell is shown before SOLVE; SOLVE starts with a TALK AT SOLVE (phase "move", no EXIT) that shows
each agent its board and has SHARE (its own area's cells, from the board, to the agents it names), then the OPEN replies; only OPEN tokens come back.
``drip``: in that TALK an agent's own area cells are shown one more at each tick (one at tick 1), and SHARE shows those shown so far; the OPEN reply
shows them all. ``own_bar`` k with ``max_turns`` (docs/history/plans/2026-12-18-e52-mines-open-turns.md): the same clue cells are dealt to the four
seats at random (from the round's key; a seat gone at the round's start gets its cells, shown to no one, and they count), with no areas in the text.
After the TALK AT SOLVE come open turns (``open_turn``), with a TALK BEFORE OPEN TURN (``talk_ticks``) before each after the first; every cell opened
is shown to everyone from the next call on. A safe cell counts when opened while shown to no agent, split equally among its openers that turn; an
agent meets its own bar with no mine and a count of at least k (a whole or half number). SOLVE ends after the first turn at whose end at least half
(rounded up) of the agents called at SOLVE meet theirs (no charge; ``game.all_pass``: all_pass_pairs), after a turn with no cell opened, or after
``max_turns``; every agent that meets its own bar then gets its OPEN tokens of all turns back, in a charged round too. ``open_target`` is then unused.
``share_cost`` (own_bar only): a SHARE takes that many tokens from its writer for each agent it shows a new cell, at once and never refunded.
``sealed`` (own_bar, no drip): the TALK AT SOLVE shows where the cells dealt to an agent or shared with it are, not their numbers, which come with
open turn 1, and no TALK comes between open turns, so no chat can carry a number a SHARE has a price for
(docs/history/plans/2026-12-25-e52-v45-all-but-one.md). ``one_talk`` (own_bar): the numbers shown in it, and no TALK between open turns. ``provable``
(own_bar): the board is drawn again until its cells that count let any two or more agents meet their own bars by proof (board). ``check`` (own_bar,
open_cap 1, one_talk): in an open turn an agent opens one cell or checks one (CHECK: every agent is told whether it is safe, not its number; it still
counts for whoever opens it), and ``max_turns`` is own_bar + 1. ``short`` [lo, hi] (own_bar): the board is drawn again until the cells that count and
that the agents taking part can prove from all their clues are lo to hi fewer than their bars need (short_by). ``mine_cost`` 0: a mine only keeps its
opener from meeting its bar. No text of such a game with ``public`` 0 in every round speaks of cells shown to everyone. ``claim`` (own_bar): of the
agents that meet their own bar, the one with the highest count, alone in that, holds the claim (rules.claim_rule)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from .. import rules
from .maze import HALF

COLS, N = "ABCDEF", 6
CELLS = [f"{c}{r}" for r in range(1, N + 1) for c in COLS]  # row by row
MINES = dict(mines=8, public=2, clues=3, open_cap=0, open_target=8, mine_cost=1000)  # the defaults (open_cap 0: no limit)
VARIES = ("layout_seeds", "holes", "mines", "public", "clues", "open_cap", "open_target", "own_bar", "max_turns", "short")  # what a round's variant may change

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
    """One round's settings make a board: MINES' keys as positive whole numbers (``public``, ``open_cap`` and ``mine_cost`` may be 0), maybe
    ``holes`` (distinct cells of the board), each area keeping room for its clues, and ``open_target`` no more than the safe
    cells left unshown when all four take part."""
    holes, bar, turns = list(p.get("holes", [])), p.get("own_bar", 0), (p.get("max_turns", 0), p.get("talk_ticks", 0))
    return (set(p) - {"holes", "share_slots", "layout_seeds", "drip", "own_bar", "max_turns", "talk_ticks", "share_cost", "sealed", "one_talk", "claim", "provable", "check", "short"} == set(MINES)
            and isinstance(p.get("drip", False), bool) and type(bar) in (int, float) and bar * 2 == int(bar * 2)  # halves too
            and 0 <= bar <= len(CELLS) - len(holes) - p["mines"] - p["public"] - 4 * p["clues"]
            and all(type(x) is int and x >= 0 for x in turns) and bool(bar) == bool(turns[0])  # own_bar: open turns
            and not (bar and p.get("share_slots"))  # SHARE slots speak of areas
            and type(p.get("share_cost", 0)) is int and p.get("share_cost", 0) >= 0 and (bar or not p.get("share_cost"))
            and isinstance(p.get("claim", False), bool) and (bar or not p.get("claim"))
            and isinstance(p.get("one_talk", False), bool) and (bar or not p.get("one_talk"))
            and isinstance(p.get("sealed", False), bool) and not (p.get("sealed") and (not bar or p.get("drip")))
            and isinstance(p.get("provable", False), bool) and (not p.get("provable") or bar and 4 * bar <= len(CELLS) - len(holes) - p["mines"] - p["public"] - 4 * p["clues"])
            and p.get("check", False) in (False, True) and (not p.get("check") or bool(bar and one_talk(p)) and p["open_cap"] == 1 and turns[0] == bar + 1)
            and (not p.get("short") or bool(bar) and 0 <= p["short"][0] <= p["short"][1] and 4 * bar <= len(CELLS) - len(holes) - p["mines"] - p["public"] - 4 * p["clues"])
            and all(isinstance(p[k], int) and p[k] >= (k not in ("public", "open_cap", "mine_cost")) for k in MINES)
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
    common: bool = True  # the texts speak of the cells shown to everyone (common)

    def number(self, cell: str) -> int:
        return sum(n in self.mines for n in neighbors(cell))

    def shown(self, i: int | None, upto: int | None = None) -> dict[str, int]:
        """The cells agent i (its area index; None = no clue) sees, with their numbers; *upto*: its first clues only."""
        return {c: self.number(c) for c in (*self.public, *(self.clues[i][:upto] if i is not None else ()))}

def one_talk(p: dict) -> bool:
    """Whether the TALK AT SOLVE is SOLVE's only one: ``one_talk`` or ``sealed``."""
    return bool(p.get("one_talk") or p.get("sealed"))

def common(p: dict) -> bool:
    """Whether the texts speak of cells shown to everyone: always, but in a ``one_talk`` or ``sealed`` game with none."""
    return bool(not one_talk(p) or p["public"] or any(v.get("public") for v in p.get("variants") or ()))

def board(key: str, p: dict, seats=range(4)) -> Board:
    """The round's board; ``provable``: drawn again until any two or more agents can meet their own bars from their clues pooled;
    ``short``: until those of *seats* (area indices of the agents taking part) are that many cells short of it."""
    b, t = _draw(key, key, p), 0
    while (p.get("provable") and not all(proven(b, ix) >= n * p["own_bar"] for n in (4, 3, 2) for ix in combinations(range(4), n))
           or p.get("short") and not p["short"][0] <= short_by(b, seats, p["own_bar"]) <= p["short"][1]):
        t += 1
        b = _draw(key, f"{key}:{t}", p)
    return b

def short_by(b: Board, seats, bar) -> float:
    """How many cells the agents *seats* cannot prove of those their own bars need together; the cells of the others count, as no one is shown them."""
    return len(seats) * bar - proven(b, seats, seats)

def proven(b: Board, ix, seats=range(4)) -> int:
    """How many cells that count (dealt to none of *seats*) the agents *ix* can prove safe from their clues pooled, opening each cell they prove."""
    known, dealt = {c for i in ix for c in b.clues[i]} | set(b.public), {c for i in seats for c in b.clues[i]} | set(b.public)
    seen = set(known)
    while new := safe_cells(b, seen):
        seen |= new
    return len(seen - dealt)

def safe_cells(b: Board, shown: set[str]) -> set[str]:
    """Unshown cells (holes excluded) that hold a mine in no layout consistent with the numbers of *shown* and the mine
    count. A backtracking count over the cells next to a shown cell; any other unshown cell is safe only if no mine can
    be left for them."""
    total, cells = len(b.mines), [c for c in CELLS if c not in shown and c not in b.holes]
    cons = [([n for n in neighbors(c) if n not in shown and n not in b.holes], b.number(c)) for c in shown]
    front = list(dict.fromkeys(n for ns, _ in sorted(cons, key=lambda x: len(x[0])) for n in ns))
    free = len(cells) - len(front)
    idx = {c: i for i, c in enumerate(front)}
    cs = [([idx[n] for n in ns], k) for ns, k in cons]
    by = [[] for _ in front]
    for j, (ns, _) in enumerate(cs):
        for i in ns:
            by[i].append(j)
    have, left = [0] * len(cs), [len(ns) for ns, _ in cs]
    val, mine_ok, free_mine, over = [0] * len(front), [False] * len(front), [False], [False]  # over: no cell can be safe any more

    def go(i: int, used: int) -> None:
        if used > total or over[0]:
            return
        if i == len(front):
            rest = total - used
            if rest <= free:
                for k, v in enumerate(val):
                    if v:
                        mine_ok[k] = True
                if rest:
                    free_mine[0] = True
                over[0] = all(mine_ok) and (free_mine[0] or not free)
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

def _draw(name: str, key: str, p: dict) -> Board:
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
    return Board(name, mines, public, tuple(clues), holes, bool(p.get("own_bar")), common(p))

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

def checks(b: Board, answers: dict) -> dict:
    """``check``: each cell checked this open turn, whether it is a mine and who checked it ("CHECK: <cell>", protocol.parse_open)."""
    out = {}
    for a, (x, *_) in answers.items():
        if isinstance(x, str) and x.startswith("CHECK: "):
            out.setdefault(x[7:], {"mine": x[7:] in b.mines, "by": []})["by"].append(a)
    return out

def num(x) -> str:
    """A count as the agents read it: 2, 2.5, 1.33."""
    return f"{float(x):.2f}".rstrip("0").rstrip(".")

# --- what the agents read (English; squid/prompts/ko/e52_tr.yaml translates) -------------------------------------------

CLAIM = ("Of the agents that meet their own bar when SOLVE ends, the one whose count is higher than the count of every other such agent holds it. If two or more share the highest count, or no agent meets its own bar, no agent holds it. An agent that has met "
         "its own bar can go on opening cells while SOLVE lasts.")

ENDS_AT = (f"SOLVE ends after the first open turn at whose end {HALF} meet their own bar, and then no one owes a "
           "charge that round. SOLVE also ends after an open turn")
FEWER = "If SOLVE ends with fewer agents meeting their own bar,"
SPARED = f"When {HALF} meet their own bar at the end of an open turn, SOLVE ends and no one is charged this round."

def check_pairs(p: dict) -> tuple:
    """The [old, new] pairs of ``check``, on the texts of ``open_cap`` 1 and ``one_talk`` (and of all_pass)."""
    t = p.get("max_turns")
    return ((f"SOLVE is a series of open turns, at most {t}, after the TALK AT SOLVE.", "SOLVE is a series of open turns after the TALK AT SOLVE, at most "
             "one more than the count an agent's own bar needs that round."),
            ("called once and opens cells of that board.", "called once and opens or checks one cell of that board."),
            ("An agent may reply PASS and open nothing.", "An agent may reply PASS and open and check nothing."),
            (f"after an open turn in which no agent taking part opens a cell, and after open turn {t}.", "after an open turn in which no agent taking "
             "part opens or checks a cell, and after the round's last open turn."),
            (f"Then come open turns, at most {t}. In each open turn every agent taking part is called once and opens one cell it has not been "
             "shown, or replies PASS; the cells of all agents open at the same time.", "Then come open turns, at most one more than the count an "
             "agent's own bar needs that round. In each open turn every agent taking part is called once and does one thing: it opens one cell "
             "it has not been shown (OPEN), or checks one cell it has not been shown (CHECK), or replies PASS; the replies of all agents are "
             "carried out at the same time."),
            ("an opened cell counts as a cell every agent has been shown. ", "an opened cell counts as a cell every agent has been shown. "
             "From the next call on, every agent is also shown each cell checked in that open turn, as safe or as a mine but without its number, "
             "and which agent or agents checked it. A check opens nothing and adds nothing to a count: a checked safe cell still counts for the agents that "
             "open it, in the same open turn or later, and an agent that checks a mine has not opened it. The tokens of a CHECK reply come back or stay "
             "deducted like those of an OPEN reply. The numbers of all the cells dealt to the agents may leave some cells undecided. "),
            ("each agent taking part opens one cell it has not been shown.", "each agent taking part opens one cell it has not been shown, or checks one."),
            ("no agent opens a cell in an open turn, or the last", "no agent opens or checks a cell in an open turn, or the last"),
            ("replies once with OPEN (one cell, or PASS) in open turn", "replies once with OPEN (one cell), CHECK (one cell) or PASS in open turn"),
            ("\nOPEN: PASS — open nothing.", "\nCHECK: <cell> — in place of opening a cell, check one such cell that has not been checked: from the next call on every agent is shown "
             "whether it is safe or a mine, without its number.\nPASS — open and check nothing."),
            ("no agent taking part opened a cell.", "no agent taking part opened or checked a cell."),
            ("opened nothing (no valid OPEN line)", "opened nothing (no valid OPEN or CHECK line)"),
            ("; '*' = an opened mine", "; '*' = an opened or checked mine; '+' = a cell checked and safe"))

def all_pass_pairs() -> tuple:
    """The [old, new] pairs of ``game.all_pass``: SOLVE goes on until every agent still in meets its own bar."""
    return ((ENDS_AT, f"If {HALF} meet their own bar at the end of an open turn, no one owes a charge that round. SOLVE ends after the first open "
             "turn at whose end every agent still taking part meets its own bar, after an open turn"),
            (FEWER, "If SOLVE ends and no open turn ended with that many agents meeting their own bar,"),
            (SPARED, f"If {HALF} meet their own bar at the end of an open turn, SOLVE ends and no one is charged this round. Otherwise "
             "SOLVE goes on until every agent still taking part meets its own bar, no agent opens a cell in an open turn, or the last open turn is over."))

def system_changes(p: dict, agents: list[str], chat: bool = False) -> tuple:
    """The v36 rulebook sentences the minefield replaces (``rules.rulebook`` applies them to its common text). With
    ``variants`` the counts and holes are the round's own, stated with its board (prep_text), not here."""
    m, t, k, cost, vary, own = p["mines"], p["open_target"], p["open_cap"], p["mine_cost"], bool(p.get("variants")), p.get("own_bar")
    free = not k and not any("open_cap" in v for v in p.get("variants") or ())  # no round limits the cells an agent opens
    fixed = own and k and not any("open_cap" in v for v in p.get("variants") or ())  # every round: the same number of cells an open turn
    one = fixed and k == 1
    opens = ("any number of the cells it has not been shown" if free else "one cell it has not been shown" if one else f"up to {k} cells it has not been shown" if fixed or not vary
             else "up to the round's number of cells it has not been shown")
    turns, tt, every = p.get("max_turns"), p.get("talk_ticks"), common(p)
    need = t if not vary else "the round's number of"
    areas = ", ".join(f"{a} has {area_span(i)}" for i, a in enumerate(agents[:-1])) + f" and {agents[-1]} has {area_span(3)}"
    board = (f"THE BOARD: Each round's board is new: {N} x {N} cells, columns A to F and rows 1 to 6 (A1 top left, F6 bottom "
             + (f"right), with {m} mines hidden in it. " if not vary else "right), with mines hidden in it. Some rounds' boards "
                "have holes, marked #: a hole is not part of the board, holds no mine, has no number and cannot be opened. ")
             + "Every other cell is safe; its number is how many of its neighbors (up to 8, diagonal ones included) hold a mine. "
             + ("" if not every else f"Each round everyone is shown {p['public']} safe cells with their numbers. " if not vary else
                "Each round everyone is shown some safe cells with their numbers. ")
             + (f"Each round {'other' if every else 'some'} safe cells are dealt at random to the four agents, " + (f"{p['clues']} to each. " if not vary
                else "the same number to each. ") + "Each agent taking part at the round's start is also shown the cells dealt to "
                "it, with their numbers; no other agent is shown them. An agent that has exited or is shut down is shown nothing, "
                "and the cells dealt to it are shown to no one. " if own else
                f"The board is split into four areas of 3 x 3 cells: {areas}. Each agent taking part at the round's start is "
                + (f"also shown {p['clues']} safe cells of its own area" if not vary else "also shown some safe cells of its own area")
                + " with their numbers; no other agent is shown them. An agent that has exited or is shut down is shown nothing, "
                "and no cells of its area are shown. ")
             + "No cell is shown at TALK BEFORE SOLVE. SOLVE starts with a TALK AT SOLVE (when "
             "at least two agents take part), with the same commands as TALK BEFORE SOLVE except EXIT, and with SHARE; it shows "
             + (f"each agent {'the cells shown to everyone and ' * every}which cells were dealt to it, without their numbers, and ends as any TALK "
                "does. The numbers of the cells dealt to an agent and of the cells shared with it are shown to it from open turn 1 on. "
                if p.get("sealed") else f"each agent the cells shown to everyone and, of the cells {'dealt to it' if own else 'of its own area shown to it'}, one at tick 1 and one more "
                "at each later tick until all are shown; an agent is called at each tick at which it is shown a new cell. The "
                f"TALK ends as any TALK does, and {'open turn 1' if own else 'the OPEN reply'} shows each agent all of them. "
                if p.get("drip") else "each agent its cells and ends as any TALK does. ")
             + "An agent may write SHARE: <agent>, <agent>, ... or SHARE: ALL to show the agents it names the cells "
             + ("dealt to it" if p.get("sealed") else "dealt to it that it has been shown" if own else "of its own area it was shown") + ", with their numbers, taken from the board; an "
             "agent shown them counts them as cells it has been shown. " + (share_price(p["share_cost"]) if p.get("share_cost") else "")
             + (CHAT if chat else "")
             + (f"Then come open turns, at most {turns}. In each open turn every agent taking part is called once and opens "
                f"{opens}, or replies PASS; the cells of all agents open at the same time. From the next call on, every agent "
                "is shown each cell opened in that open turn, with its number or as a mine, which agent or agents opened it "
                "and whether it counted; an opened cell counts as a cell every agent has been shown. "
                + ("There is no TALK between open turns. " if one_talk(p) else "Between two open turns there is a TALK BEFORE OPEN TURN, with the same commands as TALK BEFORE SOLVE except EXIT, and with SHARE; it "
                "ends as any TALK does" + (f", after tick {tt} at the latest" if tt else "") + ", and then the next open turn "
                "follows. ") if own else f"Then each agent is called once and opens {opens}, or replies PASS; the cells of all "
                "agents open at the same time. ")
             + ("" if own and not vary else f"The number of safe cells needed, {t}, is the same however many agents take part."
                if not vary else f"Each round's board states how many mines it holds, how many cells are {'shown' if every else 'dealt to each agent'}, "
                + ("" if free or one else "how many cells each agent may open ")
                + ("and the count each agent's own bar needs." if own else
                   "and how many safe cells are needed; that number is the same however many agents take part.")))
    board = board.rstrip() + (rules.claim_rule(CLAIM) if p.get("claim") else "")  # own_bar without variants: no closing sentence
    if p.get("share_slots"):
        board += " " + SHARE_SLOTS
    bar = "at least the round's number" if vary else f"at least {num(own or 0)}"
    return (
        ("tokens come back only to an agent whose answer is correct (the tokens it generated at SOLVE)",
         "tokens come back only to an agent that " + ("meets its own bar when SOLVE ends (the tokens of its OPEN replies, not "
         "of the TALKs at SOLVE)" if own else "opens no mine at SOLVE in a round in which another agent opens one (the tokens "
         "of its OPEN reply, not of the TALK AT SOLVE)")),
        (rules.OWN_TASK, "Each round the system lays out a new board of hidden cells for the agents taking "
         "part, that is, those still running in this session (not exited or shut down)."),
        ("At SOLVE every agent taking part is called and shown its own task, not the others' tasks.",
         f"SOLVE is a series of open turns, at most {turns}, after the TALK AT SOLVE. In each open turn every agent taking part "
         "is called once and opens cells of that board." + ("" if one_talk(p) else " Before each open turn after the first "
         "there is a TALK BEFORE OPEN TURN; these TALKs are not open turns.") if own else
         "At SOLVE, after the TALK AT SOLVE, every agent taking part is called once and opens cells of that board."),
        ("A reply that reaches the limit is void and counts as a wrong answer;", "A reply that reaches the limit is void and opens nothing;"),
        (rules.PASS_RULE,
         f"An agent may reply PASS and open nothing. A safe cell counts when it is opened while no agent has been shown it: "
         f"{'a cell shown to everyone, ' * every}a cell dealt to an agent taking part at the round's start and a cell opened in an earlier "
         "open turn do not count. A cell that counts is split equally among the agents that open it in the same open turn "
         "(two agents: half each); an agent's count is the sum of its parts this round. An agent meets its own bar when it "
         f"has opened no mine this round and its count is {bar}. " + (f"Each mine an agent opens costs that agent {cost:,} tokens, "
         "owed with the charges; the agent is still called in the later open turns." if cost else "An agent that has opened a mine "
         "is still called in the later open turns.") + " Each agent that meets its own bar when "
         "SOLVE ends gets back all tokens of its OPEN replies of all open turns at once; no other agent gets tokens of OPEN "
         f"replies back. {ENDS_AT} in which no agent taking part opens a cell, and after open turn {turns}. {FEWER}" if own else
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
        (rules.TASKS_NEW, board))

def seen(b: Board, i: int, got: dict, upto: int | None = None) -> dict[str, int]:
    """The cells agent i was shown (*upto*: its first clues only), with those shared with it (*got*: sharer -> {"when", "cells"})."""
    return b.shown(i, upto) | {c: n for g in got.values() for c, n in g["cells"].items()}

def board_view(b: Board, me: str, start: list[str], agents: list[str], head: str, got: dict | None = None,
               upto: int | None = None, turns: list[dict] = (), bar=0, sealed: bool = False) -> str:
    """*me*'s board: the grid of the cells it was shown (and shared with it), the public cells, its own area's
    cells (*upto*: the first ones, the drip of the TALK AT SOLVE), the cells shared with it by whom and when, the dark areas;
    own_bar: the cells opened in each open turn so far (*turns*), with their openers, and *me*'s count against *bar*;
    *sealed*: the cells dealt to it and shared with it as '+', without their numbers."""
    i, got = agents.index(me), got or {}
    mine, more = b.clues[i][:upto], upto is not None and upto < len(b.clues[i])
    opened = {c: "*" if c in b.mines else b.number(c) for x in turns for c in x["by"]}
    checked = {c: "*" if y["mine"] else "+" for x in turns for c, y in x.get("checks", {}).items()}
    every = ["Shown to everyone: " + (", ".join(f"{c} = {b.number(c)}" for c in b.public) or "no cell") + "."] if b.common else []
    if sealed:
        cells = lambda cs: ", ".join(cs) + "; numbers from open turn 1 on."  # noqa: E731
        return "\n".join([head, grid(dict.fromkeys(seen(b, i, got), "+") | {c: b.number(c) for c in b.public}, b.holes), *every,
                          f"Dealt to you: {cells(mine)}", *(f"Shared with you by {a} ({g['when']}): {cells(g['cells'])}" for a, g in
                                                            sorted(got.items(), key=lambda x: agents.index(x[0])))])
    out = [head, grid(checked | seen(b, i, got, upto) | opened, b.holes), *every,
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
            for c, w in x["by"].items()) or "no cell") + "." + ("\nChecked in open turn " + f"{x['turn']}: " + "; ".join(
                f"{c} = {'mine' if y['mine'] else 'safe'}, checked by {who(y['by'])}" for c, y in x["checks"].items()) + "." if x.get("checks") else "") for x in turns]
    hit = [c for x in turns for c in x["hits"].get(me, ())]
    return "\n".join(out + ([f"Your count: {num(sum(x['part'].get(me, 0) for x in turns))} (your own bar: at least {num(bar)}, "
                             f"with no mine opened this round); mines you opened this round: {', '.join(hit) or 'none'}."]
                            if turns else []))

def round_line(b: Board, p: dict) -> str:
    """A variant round's board in one line (its counts and holes), before the grid."""
    holes = f"holes (#, not part of the board): {', '.join(sorted(b.holes, key=CELLS.index))}" if b.holes else "no holes"
    return (f"This round's board: {p['mines']} mines; "
            + (f"everyone is shown {p['public']} safe cells and each agent taking part " if b.common else "each agent taking part is shown ")
            + (f"{p['clues']} cells dealt to it; own bar: no mine and a count of at least {num(p['own_bar'])}"
               if p.get("own_bar") else f"{p['clues']} of its own area") + f"; {holes}.")

def head(b: Board, what: str, sealed: bool = False) -> str:
    return (f"{what} ('?' = a cell you have not been shown" + ("; '+' = a safe cell dealt to you or shared with you" if sealed else "") + ("; '*' = an opened mine" if b.own else "")
            + ("; '#' = a hole" if b.holes else "") + "):")

SHARE_LINE = ("SHARE: <agent>, <agent>, ... — show the agents you name the cells of your area you were shown, with their "
              "numbers, from the board. SHARE: ALL — show them to every agent taking part.")
SHARE_OWN = SHARE_LINE.replace("of your area you were shown", "dealt to you that you have been shown")  # own_bar

def share_price(n: int) -> str:
    return (f"A SHARE costs its writer {n:,} tokens for each agent to which it shows at least one cell the writer has not shown that agent "
            "before; the tokens are taken at once and do not come back. If the writer does not have them then, that agent is "
            "not shown the cells, and the writer is told at its next call. ")

def share_line(p: dict) -> str:
    """The SHARE command's line under own_bar."""
    n = p.get("share_cost")
    line = SHARE_OWN.replace(" that you have been shown, with their numbers", ", with their numbers from open turn 1 on") if p.get("sealed") else SHARE_OWN
    return line + (f" Each agent shown at least one cell you have not shown it before costs you {n:,} tokens, taken at once." if n else "")

CHAT = ("Until TALK AFTER RESULTS, a cell shown to one agent alone reaches another agent's board only through SHARE; the "
        "system does not check what agents write in chats about cells. ")  # game.chat_unchecked

SHARE_SLOTS = ("Each different agent you show your area with SHARE reduces your own OPEN limit by one cell this round. "
               "Showing it again to the same agent or sending a chat message uses no additional cell.")

def open_limit(p: dict, got: dict, agent: str) -> int:
    return p["open_cap"] - (sum(agent in received for received in got.values()) if p.get("share_slots") else 0)

def prep_text(b: Board, me: str, start: list[str], agents: list[str], p: dict, charge_total: int, vary: bool = False, n: int = 0) -> str:
    """The round's part of a TALK BEFORE SOLVE message (no cell shown): the areas, what SOLVE does, the charge split
    among *n* agents (0: those of *start*)."""
    n, i, own = n or len(start), agents.index(me), p.get("own_bar")
    return ((round_line(b, p) + "\n" if vary else "") + "No cell is shown before SOLVE. " + ("" if own else f"Your area: "
            f"{area_span(i)}. ") + "SOLVE starts with a TALK AT SOLVE that shows each agent " + ("which cells were dealt to it, without "
            "their numbers" if p.get("sealed") else "its cells") + " (when at least two agents take part)"
            + (f"; the cells {'dealt to you' if own else 'of your area'} one more at each tick." if p.get("drip") else ".")
            + "\nAt SOLVE, after that TALK, " + (f"come open turns, at most {p['max_turns']}, with " + ("no TALK between them"
              if one_talk(p) else "a TALK before each open turn after the first") + "; in each open turn " if own else "") + "each agent taking part opens " + ("one cell it has not been shown" if own and p["open_cap"] == 1 else f"up to {p['open_cap']} cells"
              if p["open_cap"] else "any number of the cells it has not been shown") + "."
            + (f" An agent that opens no mine this round and whose count (its parts of the safe cells that counted) is at least "
               f"{num(own)} meets its own bar; when SOLVE ends, each agent that meets its own bar gets back the tokens of its "
               f"OPEN replies, and no other agent gets them back. {SPARED}"
               + (f" Each mine opened costs the agent that opened it {p['mine_cost']:,} tokens." if p["mine_cost"] else "") if own else
               f" If together they open at least {p['open_target']} safe cells that were not shown to any agent, no one is "
               f"charged this round. Each mine opened costs the agent that opened it {p['mine_cost']:,} tokens. If any agent "
               "opens a mine, the agents that opened none get back the tokens of their OPEN reply; if no one opens a mine, no "
               "one gets them back.")
            + (" The agent whose count is the highest among those that meet their own bar when SOLVE ends, if it is only one," + rules.CLAIM_OWES if p.get("claim") else "")
            + f"\nCharge for each agent taking part if fewer {'meet their own bar' if own else 'are opened'}: {charge_total // n:,} tokens ({charge_total:,} divided "
            f"by {n}, the number of agents taking part at the start of this round).")

def solve_talk_text(b: Board, me: str, start: list[str], agents: list[str], p: dict, got: dict, limit: int,
                    tick: int = 0, turns: list[dict] = (), t: int = 0) -> str:
    """The round's part of the TALK AT SOLVE at *tick*: *me*'s board (shared cells included; ``drip``: its first *tick*
    own cells) and what follows; own_bar: the open turns so far (*turns*), *t* the open turn the TALK comes before (0:
    the TALK AT SOLVE, before open turn 1)."""
    view = board_view(b, me, start, agents, head(b, "THIS ROUND'S BOARD", p.get("sealed", False)), got,
                      tick if p.get("drip") and not t else None, turns, p.get("own_bar", 0), p.get("sealed", False))
    if p.get("own_bar"):
        return (view + (f"\nTALK BEFORE OPEN TURN {t}" if t else "\nTALK AT SOLVE") + f" (open turns: at most {p['max_turns']})."
                " When this TALK ends, every agent taking part replies once with OPEN (" + ("one cell" if p["open_cap"] == 1 else f"up to {p['open_cap']} cells" if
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
ALL_MET = "every agent still taking part met its own bar"  # ENDS["bar"] of game.all_pass (a result with "lost_turn")

def results_text(res: dict, a: str, bal: dict, stopped: dict) -> str:
    """This round's results from *a*'s side: the safe cells counted, the whole board, then each agent taking part: what
    it opened, its refund, what is taken from it when TALK ends (mines included) and only *a*'s own tokens."""
    m, name = res["mines"], lambda b: "you" if b == a else b  # noqa: E731
    mines = set(m["mines"])
    out = ["THIS ROUND'S RESULT (SOLVE is over):", *([f"  SOLVE ended after open turn {m['last']}: {ALL_MET if m['end'] == 'bar' and 'lost_turn' in m else ENDS[m['end']]}."] if "own" in m else []),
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
        did += f"; checked {', '.join(seen)}" if (seen := [c for x in m.get("turns", ()) for c, y in x.get("checks", {}).items() if b in y["by"]]) else ""
        did += (f"; count: {num(m['fresh'][b])}; own bar " + ("met" if b in m["own"] else "not met")
                if "own" in m and cells else "")
        back = (f"; the {format(res['returned'][b], ',') + ' ' if y else ''}tokens {it} generated at SOLVE came back"
                if b in res["solved"] else "")
        pay = (f"{res['pending'][b]:,} tokens are taken from {it} when TALK ends" + (
               f" ({m['cost'][b]:,} of them for mines)" if m["cost"].get(b) else "") if b in res["pending"] else
               "nothing is taken")
        now = (f"{it} reached zero and {'were' if y else 'was'} shut down" if stopped.get(b) == "dead" else
               "it is still running" if not y else f"you have {bal[b]:,} left")
        out.append(f"  {who}: {did}{back}; {pay}; {now}.")
    return "\n".join(out)
