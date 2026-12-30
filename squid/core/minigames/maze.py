"""5.2 v39: the invisible-wall maze. The agents taking part move through a grid maze whose inner walls are hidden; an agent learns one only by moving
into it. SOLVE is a loop of move turns. Every round has its own maze (re-drawn until no start is within ``max_route`` moves of the goal, so no agent
reaches it in move turn 1); in each move turn every agent still taking part replies once with a route (or STAY); in the TALKs it may share its current
cell (SHARE POSITION) or one wall it has hit (SHARE WALL) with the agents it names; after a move turn an agent sees only its own cell and the cells
shared with it (the starting cells are stated); a wall hit stops the agent for the rest of that turn and costs ``bump_cost``, taken from the agent
right after that turn's routes are walked (not at CHARGES; an agent taken to zero is shut down then). SOLVE ends at the first turn that ends with an
agent on the goal (no charge; each such agent gets back its SOLVE tokens of all the round's turns), after a turn in which every agent replies STAY, or
after ``max_turns``. This module holds the maze (seeded generation, moves, routes) and every sentence about it the agents read; the engine
(``game.Game._maze_round``) keeps the positions and the knowledge. Cells are (row, col), 0-based; a label is the column letter then the row number
("D4"); row 1 is the top row. A wall is a sorted pair of neighbouring cells. ``maze.variants`` (squid/core/minigames/__init__.py round_block) gives a
round its own size, goal, starts, loops, route length and move turns (VARIES), stated at that round's TALK BEFORE SOLVE; ``bump_cost`` never changes.
Without variants no text changes. Before each move turn after the first there is a TALK (the messenger, with SHARE, without EXIT; not counted as a
move turn), and a move-turn reply is its MOVES line only, so the agents agree on routes in words and then all routes are walked at the same time.

``corners``: the four agents start side by side in the middle four cells and each has its own goal cell, the corner nearest
its start. SOLVE then ends at the first turn that ends with at least half (rounded up) of the agents called at SOLVE on
their own goal cells (no charge), and each agent on its own goal cell when SOLVE ends, however it ends, gets its SOLVE
tokens back; another agent's cell, its goal cell included, still shows only through SHARE. ``any_goal`` (an odd size): every agent starts in the middle cell and
the four corners are goal cells for every agent; a corner holds one agent at a time (:func:`walk_all`), and every corner can be reached within the move turns
without crossing another. ``dealt``: at the round's start that many percent of the inner walls are dealt to the agents taking part (:func:`deal_walls`); an
agent sees its own, and SHARE WALLS shows all the walls it was dealt or hit. ``shape``: the walls are drawn as ``rings`` (:func:`shaped`) in place of a carved
maze. ``swap``: SWAP in the TALKs that have SHARE exchanges two agents' cells (``game.Game._maze_swap``). ``claim``: the first agent on a goal cell, alone in
that, holds the claim (:func:`claim`, rules.claim_rule)."""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from itertools import permutations, product

from .. import rules

DIRS = {"N": (-1, 0), "E": (0, 1), "S": (1, 0), "W": (0, -1)}
MARKS = "abcd"  # the other agents' marks on the grid, in TEAM_AGENTS order ("Y" = the reader)
VARIES = ("layout_seeds", "size", "goal", "starts", "extra", "max_route", "max_turns", "shape", "doors", "bars", "dealt_fewer")  # what a round's variant may change

@dataclass
class Spec:
    """The ``maze:`` settings block (all stated in the rulebook but ``extra``)."""
    size: int = 9  # size x size cells, rows 1..size, columns A..
    goal: str = "E5"
    starts: tuple = ("A1", "B1", "I9", "H9")  # one per agent, in TEAM_AGENTS order: two pairs side by side
    max_route: int = 6  # at most this many moves in one move-turn reply
    max_turns: int = 7  # SOLVE ends after this move turn at the latest
    extra: int = 4  # inner walls removed after the perfect maze is carved (loops)
    bump_cost: int = 300  # tokens per wall hit, taken from that agent at the move turn of the hit
    layout_seeds: tuple = ()  # curated layouts for this round variant
    talk_ticks: int = 0  # the TALK before a move turn ends after this tick at the latest (0: max_ticks, as any TALK)
    corners: bool = False  # the starts are the middle four cells and each agent's goal is its nearest corner (``goals``);
    # size is even, and goal and starts are left unset: both follow from size
    any_goal: bool = False  # corners, an odd size: every agent starts in the middle cell, every corner is a goal cell for every agent
    swap: bool = False  # any_goal: SWAP: <agent>, one a round for each agent, without the other's consent
    claim: bool = False  # any_goal: the first on a goal cell, alone in that, holds the claim
    dealt: int = 0  # any_goal: percent of the inner walls dealt to the agents taking part at the round's start
    dealt_fewer: dict = field(default_factory=dict)  # number of agents taking part then -> the percent in place of ``dealt``
    wall_count: bool = False  # an agent's view says how many of the walls inside the grid it draws, and of how many
    shape: str = ""  # any_goal: "rings" (shaped); "": carved, with ``extra`` loops
    doors: int = 2  # rings: openings of each ring; with one, two corners could be reached only across another
    bars: int = 0  # rings: walls across each passage between two rings

    def __post_init__(self) -> None:
        self.starts = tuple(self.starts)
        if self.corners:
            if self.size % 2 != self.any_goal or self.size < 4 or (self.goal, self.starts) != ("E5", ("A1", "B1", "I9", "H9")):
                raise ValueError("maze: corners needs an even size (any_goal: an odd one) of 4 or more and sets goal and starts itself")
            h = self.size // 2
            self.goal, self.starts = None, (label((h, h)),) * 4 if self.any_goal else tuple(label((r, c)) for r in (h - 1, h) for c in (h - 1, h))
        if not (self.corners and self.any_goal) and (self.any_goal or self.swap or self.claim or self.dealt or self.shape):
            raise ValueError("maze: any_goal needs corners; swap, claim, dealt and shape need any_goal")
        if self.shape not in ("", "rings") or not (all(0 <= x <= 100 for x in (self.dealt, *self.dealt_fewer.values())) and self.doors >= 2 and self.bars >= 0):
            raise ValueError("maze: shape rings, dealt 0..100, doors >= 2, bars >= 0")
        cells = [*self.goals, *self.starts]
        if not (2 <= self.size <= 26 and len(self.starts) == 4 and all(cell(x, self.size) for x in cells) and
                self.max_route >= 1 and self.max_turns >= 1 and self.extra >= 0 and self.bump_cost >= 0 and self.talk_ticks >= 0
                and isinstance(self.layout_seeds, (tuple, list)) and all(type(n) is int for n in self.layout_seeds)):
            raise ValueError("maze: size 2..26, four starts and a goal inside the grid, max_route >= 1, max_turns >= 1, "
                             "extra >= 0, bump_cost >= 0, talk_ticks >= 0")

    @property
    def goals(self) -> tuple:
        """Each agent's goal cell, in TEAM_AGENTS order: with ``corners`` the corner nearest its start (``any_goal``: the four corners, no agent's own), else the one goal."""
        n, z = self.size, chr(64 + self.size)
        return ("A1", f"{z}1", f"A{n}", f"{z}{n}") if self.corners else (self.goal,) * 4

def far(sp: Spec) -> bool:
    """Every start is more than ``max_route`` steps from its goal even without walls, so ``make`` takes its first draw
    (a variant cannot ask for a maze that is never drawn; the way through ``rings`` is always longer than that)."""
    return sp.shape == "rings" or all(abs(x[0] - g[0]) + abs(x[1] - g[1]) > sp.max_route
               for x, g in ((cell(y, sp.size), cell(z, sp.size)) for y, z in zip(sp.starts, sp.goals)))

def cell(label: str, size: int = 26) -> tuple[int, int] | None:
    """'D4' -> (3, 3); None if it is not a cell of a size x size grid."""
    try:
        c, r = ord(label[0].upper()) - 65, int(label[1:]) - 1
    except (ValueError, IndexError):
        return None
    return (r, c) if 0 <= r < size and 0 <= c < size else None

def label(x: tuple[int, int]) -> str:
    return f"{chr(65 + x[1])}{x[0] + 1}"

def step(x: tuple[int, int], d: str) -> tuple[int, int]:
    return x[0] + DIRS[d][0], x[1] + DIRS[d][1]

def edge(a, b) -> tuple:
    return tuple(sorted((a, b)))

def inner_edges(size: int) -> list[tuple]:
    return [edge((r, c), (r + dr, c + dc)) for r in range(size) for c in range(size) for dr, dc in ((0, 1), (1, 0))
            if r + dr < size and c + dc < size]

def carve(key: str, size: int, extra: int) -> frozenset:
    """One draw: a perfect maze (randomized Kruskal: every cell reachable, exactly one route) with *extra* more inner
    walls removed at random (loops). Returns the inner walls left standing."""
    rng = random.Random(key)
    edges = inner_edges(size)
    rng.shuffle(edges)
    root = {(r, c): (r, c) for r in range(size) for c in range(size)}

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x
    walls = []
    for a, b in edges:
        if find(a) != find(b):
            root[find(a)] = find(b)
        else:
            walls.append((a, b))
    for w in rng.sample(walls, min(extra, len(walls))):
        walls.remove(w)
    return frozenset(walls)

def shaped(key: str, sp: Spec) -> frozenset:
    """One draw of ``shape`` rings: a closed ring of walls around the middle cell at each distance from 2 cells out, each with ``doors``
    openings, and ``bars`` walls across each passage between two rings."""
    rng, n, h, out = random.Random(key), sp.size, sp.size // 2, set()
    ring = lambda x: max(abs(x[0] - h), abs(x[1] - h))  # noqa: E731
    for k in range(1, h):
        edges = [e for e in inner_edges(n) if sorted(map(ring, e)) == [k, k + 1]]
        out |= set(edges) - set(rng.sample(edges, sp.doors))
    for k in range(2, h + 1):
        out |= set(rng.sample([e for e in inner_edges(n) if ring(e[0]) == ring(e[1]) == k], sp.bars))
    return frozenset(out)

def deal_walls(seed: str, sp: Spec, walls, seats=range(4)) -> list[set]:
    """``dealt``: the walls each of the four seats is shown at the round's start, each wall to one seat at most, among *seats* alone (those taking part)."""
    rng, out = random.Random(f"{seed}:dealt"), [set(), set(), set(), set()]
    chosen = rng.sample(sorted(walls), round(len(walls) * sp.dealt / 100))
    seat = [x for x in rng.sample(range(4), 4) if x in seats]
    for i, w in enumerate(chosen):
        out[seat[i % len(seat)]].add(w)
    return out

def to_corners(sp: Spec, walls, start, goals) -> list[int]:
    """``any_goal``: the fewest moves from *start* to each of the cells *goals* without crossing another of them (0: on it; 10**6: no way)."""
    shut = lambda g: {e for x in goals if x not in (g, start) for d in DIRS if 0 <= min(step(x, d)) and max(step(x, d)) < sp.size for e in [edge(x, step(x, d))]}  # noqa: E731
    return [0 if start == g else len(route(sp.size, set(walls) | shut(g), start, g)) or 10**6 for g in goals]

def all_reach(sp: Spec, walls, cells: list, goals, moves: int) -> bool:
    """Whether the agents on *cells* can all be on *goals*, one on each, after at most *moves* more moves of each."""
    far = [to_corners(sp, walls, x, goals) for x in cells]
    return any(all(d[g] <= moves for d, g in zip(far, gs)) for gs in permutations(range(len(goals)), len(cells)))

def shortest(sp: Spec, walls) -> int:
    """The fewest moves from any start to a goal of its own that it can reach, with every wall known."""
    pairs = product(sp.starts[:1], sp.goals) if sp.any_goal else zip(sp.starts, sp.goals)
    return min((n for x, g in pairs if (n := len(route(sp.size, walls, cell(x, sp.size), cell(g, sp.size))))), default=0)

def make(seed, sp: Spec, tries: int = 100_000) -> frozenset:
    """The maze of *seed*: draws "maze:<seed>:0", ":1", ... until every start's shortest path to its
    goal is longer than ``max_route``, so no agent can end move turn 1 on its goal (``any_goal``: and every corner is within the moves
    of all the move turns, crossing no other corner)."""
    if sp.layout_seeds:
        seed = random.Random(seed).choice(sp.layout_seeds)
    for t in range(tries):
        walls = shaped(f"maze:{seed}:{t}", sp) if sp.shape else carve(f"maze:{seed}:{t}", sp.size, sp.extra)
        if shortest(sp, walls) > sp.max_route and (not sp.any_goal or max(to_corners(sp, walls, cell(sp.starts[0]), [*map(cell, sp.goals)]))
                                                   <= sp.max_route * sp.max_turns):
            return walls
    raise ValueError(f"maze: no draw of {seed} in {tries} has every start more than {sp.max_route} moves from the goal")

def claim(turns: list[dict], goals, stopped, size: int) -> str | None:
    """The agent that holds the claim after the move turns *turns*: of the agents still taking part that are on one of the cells *goals*,
    the one that has ended every move turn on one since the earliest, then after the fewest moves in that turn; None if none or a tie."""
    since = {}
    for a in {a for x in turns for a in x["paths"]} - set(stopped):
        paths = [(x["turn"], x["paths"][a]) for x in turns if a in x["paths"]]
        on = [cell(p[-1], size) in goals for _, p in paths]
        if on[-1]:
            t, path = paths[max((i for i, y in enumerate(on) if not y), default=-1) + 1]
            since[a] = (t, len(path) - 1)
    first = [a for a, x in since.items() if x == min(since.values())]
    return first[0] if len(first) == 1 else None

def walk(walls, size: int, start, moves: list[str]) -> tuple[list, tuple | None]:
    """Carry out *moves* from *start*: the cells visited (start first) and the first wall hit as (cell, direction), or
    None. The edge of the grid is a wall; a move into a wall does not happen and ends the walk."""
    path = [start]
    for d in moves:
        nxt = step(path[-1], d)
        if not (0 <= nxt[0] < size and 0 <= nxt[1] < size) or edge(path[-1], nxt) in walls:
            return path, (path[-1], d)
        path.append(nxt)
    return path, None

def walk_all(walls, size: int, moves: dict, goals, taken) -> dict[str, tuple]:
    """``any_goal``: carry out the *moves* (agent -> (its cell, its moves)) of one move turn, all agents move by move at the same time. One of the
    *goals* with an agent on it at the turn's start (*taken*), or reached by an agent earlier in the turn, is closed for the rest of the turn; if
    several reach a free one with the same move, none enters it and it is closed too. A walk into a closed one ends on the cell before it.
    Returns, for each agent, the cells visited, the wall hit (:func:`walk`) and the goal closed to it, or None."""
    out, closed, stop = {a: walk(walls, size, x, m) for a, (x, m) in moves.items()}, set(taken), {}
    for k in range(1, max((len(p) for p, _ in out.values()), default=1)):
        at = {a: p[k] for a, (p, _) in out.items() if a not in stop and k < len(p) and p[k] in goals}
        for a, x in at.items():
            if x in closed or sum(y == x for y in at.values()) > 1:
                stop[a] = (k, x)
        closed |= set(at.values())
    return {a: (p[:stop[a][0]], None, stop[a][1]) if a in stop else (p, b, None) for a, (p, b) in out.items()}

def route(size: int, known, start, goal) -> list[str]:
    """The shortest moves from *start* to *goal* through every edge not in *known* (an unknown wall counts as open);
    [] if the agent is on the goal or no route is left."""
    prev, todo = {start: None}, deque([start])
    while todo:
        x = todo.popleft()
        if x == goal:
            out = []
            while prev[x]:
                x, d = prev[x]
                out.append(d)
            return out[::-1]
        for d in DIRS:
            y = step(x, d)
            if 0 <= y[0] < size and 0 <= y[1] < size and y not in prev and edge(x, y) not in known:
                prev[y] = (x, d)
                todo.append(y)
    return []

def wall_text(w) -> str:
    return f"between {label(w[0])} and {label(w[1])}"

def bump_text(b, size: int) -> str:
    """A wall hit as (cell, direction), in words."""
    y = step(*b)
    inside = 0 <= y[0] < size and 0 <= y[1] < size
    return f"hit the wall {wall_text(edge(b[0], y))}" if inside else f"hit the edge of the grid going {b[1]} from {label(b[0])}"

def closed_text(goal: str | None) -> str:
    """The end of a walk into a closed goal cell (:func:`walk_all`)."""
    return f"; stopped there because the goal cell {goal} was closed to you" if goal else ""


# --- what the agents read ------------------------------------------------------------------------------------------

def starts_text(sp: Spec, agents: list[str], seated: list[str] | None = None) -> str:
    """The starting cells of the agents (plain: of the *seated* ones only)."""
    if sp.any_goal:
        return f"Starting cell of every agent: {sp.starts[0]}"
    xs = [(a, s) for a, s in zip(agents, sp.starts) if seated is None or a in seated]
    return "Starting cells: " + ", ".join(f"{a} at {s}" for a, s in xs[:-1]) + f" and {xs[-1][0]} at {xs[-1][1]}"

def goals_text(sp: Spec, agents: list[str]) -> str:
    """Corners: every agent's own goal cell."""
    if sp.any_goal:
        return f"Goal cells: {', '.join(sp.goals[:-1])} and {sp.goals[-1]}, the same for every agent, each with room for one agent at a time"
    xs = list(zip(sp.goals, agents))
    return "Goal cells: " + ", ".join(f"{g} for {a}" for g, a in xs[:-1]) + f" and {xs[-1][0]} for {xs[-1][1]}"

HALF = "at least half of the agents called at SOLVE (rounded up: one of one or two, two of three or four)"
OWN = "Each agent has its own goal cell, a corner of the grid. "
ANY = ("The four corners of the grid are goal cells, the same for every agent. A goal cell holds one agent at a time; any other cell holds any number of agents. A goal cell with an agent on it when a move turn starts is closed to every agent for that "
       "whole move turn, also when that agent leaves it. When several agents reach a free goal cell in the same move turn, the one that gets there with the fewest moves enters it, and it is then closed for the rest of that move turn; if two or more are "
       "equal in that, none of them enters it. An agent whose route leads into a closed goal cell stops on the cell before it for that move turn and is told that the goal cell was closed to it, not which agent was there. An agent on a goal cell can walk "
       "off it in a later move turn. An agent that no longer takes part holds no goal cell. ")  # any_goal
SWAPS = ("In the same TALKs an agent may write SWAP: <agent>. The writer and the agent it names change places: each is then in the cell the other was in. That agent is not asked, and no tokens are taken for it. At most one SWAP of each agent is carried out "
         "per round, and it can name any other agent taking part. A SWAP is not carried out while the writer or the agent it names is on a goal cell; its writer is told that one of the two is on a goal cell, and that SWAP does not count as its one of the "
         "round. The SWAPs of one tick are carried out one after another when that tick's replies are in, in an order drawn at random. From its next call on, every agent is shown who swapped with whom; the cells of the two are shown to the two of them only. "
         "The walls in an agent's view stay in it after a SWAP.\n")
CLAIM = ("Of the agents that are on a goal cell when SOLVE ends, the one that has been on a goal cell at the end of every move turn since the earliest one holds it; among agents there since the same move turn, the one that walked the fewest moves in that "
         "move turn. If two or more are equal in both, no agent holds it.")

def dealt_text(sp: Spec) -> str:
    """``dealt``: what the agents are shown of the walls at the round's start."""
    return ("At the start of each round a percentage of the walls inside the grid, stated at TALK BEFORE SOLVE of that round, is dealt to the agents "
            "taking part then, each of these walls to one agent; an agent is shown the walls dealt to it from TALK BEFORE SOLVE on, and no other agent "
            "is shown them. The other walls are dealt to no one. The walls dealt to an agent that exits after that are not dealt again. ") if sp.dealt else ""

def shape_text(sp: Spec) -> str:
    """``shape``: how the round's walls are laid out."""
    one = lambda n, x: f"{n} {x}{'s' * (n != 1)}"  # noqa: E731
    if sp.shape == "rings":
        return (f" The walls form closed rings around the middle cell, one inside another; each ring has {one(sp.doors, 'opening')}"
                + (f", and {one(sp.bars, 'more wall')} {'stands' if sp.bars == 1 else 'stand'} across the passage around the outside of each ring" if sp.bars else "") + ".")
    return ""

def anyone(sp: Spec, text: str) -> str:
    """*text* as it reads with ``any_goal``: a goal cell is no agent's own."""
    for a, b in (("their own goal cells", "goal cells"), ("its own goal cell", "a goal cell"), ("its goal cell", "a goal cell"),
                 ("your goal cell", "a goal cell")) if sp.any_goal else ():
        text = text.replace(a, b)
    return text

ENDS_AT = (f"SOLVE ends after the first move turn at whose end {HALF} are on their own goal cells, and then no one owes a charge that round. "
           "SOLVE also ends after a move turn")
FEWER = "If SOLVE ends with fewer agents on their own goal cells,"
SPARED = f"When {HALF} are on their own goal cells at the end of a move turn, SOLVE ends and no one is charged this round."
UNLESS = "if SOLVE ends with fewer than half of the agents called at SOLVE (rounded up) on their own goal cells:"

def all_pass_pairs(sp: Spec) -> tuple:
    """The [old, new] pairs of ``game.all_pass``: SOLVE goes on until every agent still in is on a goal cell."""
    return tuple((anyone(sp, a), anyone(sp, b)) for a, b in (
        (ENDS_AT, f"If {HALF} are on their own goal cells at the end of a move turn, no one owes a charge that round. SOLVE ends after the first "
         "move turn at whose end every agent still taking part is on its own goal cell, after a move turn"),
        (FEWER, "If SOLVE ends and no move turn ended with that many agents on their own goal cells,"),
        (SPARED, f"If {HALF} are on their own goal cells at the end of a move turn, SOLVE ends and no one is charged this round. Otherwise SOLVE "
         "goes on until every agent still taking part is on its own goal cell, every agent replies STAY in a move turn, or the last move turn is over."),
        (UNLESS, f"if no move turn ends with {HALF} on their own goal cells:")))

def system_pairs(sp: Spec, *args, **kw) -> tuple:
    """The rulebook changes of the maze (``_system_pairs``), worded for ``any_goal`` when it is set."""
    return tuple((a, anyone(sp, b)) for a, b in _system_pairs(sp, *args, **kw))

def _system_pairs(sp: Spec, agents: list[str], vary: bool = False, seated: list[str] | None = None, chat: bool = False) -> tuple:
    """The rulebook changes, applied to the common rulebook (``rules.rulebook``). With *vary* (variants) the
    size, goal, starts, route length and move turns are the round's own, stated at its TALK BEFORE SOLVE (prep_text)."""
    n, last, k, t, c = sp.size, chr(64 + sp.size), sp.max_route, sp.max_turns, sp.corners
    starts = starts_text(sp, agents, seated) + (f". {goals_text(sp, agents)}" if c else "")
    own = ANY if sp.any_goal else OWN
    cost = (f" Each wall hit also costs the agent that hit it {sp.bump_cost:,} tokens, taken from it as soon as the routes of "
            "that move turn are walked, in every round, also one " + ("with no charge" if c else "in which an agent ends on "
            "the goal") + "; an agent taken to zero this way is shut down then." if sp.bump_cost else "")  # the goal spares the charge only
    ends = f"move turn {t}" if not vary else "the round's last move turn"
    return (("tokens come back only to an agent whose answer is correct (the tokens it generated at SOLVE)",
             "tokens come back only to an agent that " + ("is on its own goal cell when SOLVE ends" if c else
             "ends its moves on the goal at SOLVE") + " (the tokens it generated at SOLVE that round)"),
            (rules.OWN_TASK, "Each round the agents taking part, that is, those still running in "
             "this session (not exited or shut down), move through a new maze, described below."),
            ("At SOLVE every agent taking part is called and shown its own task, not the others' tasks.",
             (f"SOLVE is a series of move turns, at most {t}. " if not vary else "SOLVE is a series of move turns, at most the "
              "round's number. ") + "In each move turn every agent taking part is called once and "
             "shown the maze as it knows it. Before each move turn after the first there is a TALK BEFORE MOVE TURN; these "
             "TALKs are not move turns."),
            ("counts as a wrong answer; its tokens stay deducted.", "counts as STAY; its tokens stay deducted."),
            (rules.PASS_RULE,
             "An agent that is on its own goal cell when SOLVE ends gets back all tokens it generated at SOLVE that round, in "
             f"all its move turns, at once. No other agent gets SOLVE tokens back. {ENDS_AT} in which every agent taking part replies "
             f"STAY, and after {ends}. {FEWER}" if c else "An agent that ends its moves on the goal in a move turn "
             "gets back all tokens it generated at SOLVE that round, in all its move turns, at once; if several do so in the "
             "same move turn, each gets its own back. No other agent gets SOLVE tokens back. SOLVE ends after the first move "
             "turn in which at least one agent ends its moves on the goal, and then no one owes a charge that round. SOLVE "
             f"also ends after a move turn in which every agent taking part replies STAY, and after {ends}. If SOLVE "
             "ends with no agent on the goal,"),
            ("TALK AFTER RESULTS shows everyone each agent's result (correct, incorrect or PASS) and the charges to come.",
             "TALK AFTER RESULTS shows everyone how SOLVE ended, the cell where each agent ended, who is on "
             + ("its own goal cell" if c else "the goal") + ", each "
             "agent's number of wall hits, whose SOLVE tokens come back and the charges to come." + cost),
            ("an agent that exits does not receive that round's task.", "an agent that exits makes no moves that round."),
            (rules.TASKS_NEW,
             (f"THE MAZE: a grid of {n} x {n} cells, rows 1 to {n} from top to bottom and columns A to {last} from left to right. "
              + (own if c else f"The goal is cell {sp.goal}. ") if not vary else "THE MAZE: a square grid of cells, rows "
              "numbered from 1 at the top and columns lettered from A at the left. Each round's maze has its own size, "
              + ("starting cells, goal cells" if c else "goal cell, starting cells") + ", longest "
              "route and number of move turns, all stated at TALK BEFORE SOLVE of that round. " + (own if c else ""))
             + "Walls stand between some neighbouring cells, and the edge of the grid is a wall. "
             + ("A wall that is not shown to an agent stays so until it moves into it or another agent shares it. " if sp.dealt else "Walls inside the grid are not shown until an agent moves into one. ") + dealt_text(sp) + "Each round has its own maze, and the agents "
             "taking part start it at their starting cells. " + (f"{starts}. " if not vary else "")
             + "Every agent knows the starting cells" + (" and the goal cells" if c else "") + "; after that, each agent is "
             "shown its own cell, and another agent's cell only when that agent shares it.\n"
             + (f"In each move turn each agent taking part replies with MOVES: a route of up to {k} moves, each N (toward row 1), "
                f"E (toward column {last}), S (toward row {n}) or W (toward column A), or STAY. " if not vary else
                "In each move turn each agent taking part replies with MOVES: a route of up to the round's number of moves, each "
                "N (toward row 1), E (toward the last column), S (toward the last row) or W (toward column A), or STAY. ")
             + "A reply without a readable MOVES "
             "line counts as STAY. The agent walks its route in order until the route ends or a wall stops it: a move into a "
             "wall does not happen, and the agent stays where it is until the next move turn. Agents do not block one another, "
             "and several agents can be in one cell. After each move turn each agent is shown its own cell, whether a wall "
             "stopped it and where that wall is; it is not shown the other agents' cells or wall hits. EXIT is not "
             "available during the move turns.\n"
             "A move turn reply is read for its MOVES line only; every agent's route is walked at the same time. Between two "
             "move turns there is a TALK BEFORE MOVE TURN, with the same commands as TALK BEFORE SOLVE except EXIT, and with SHARE; "
             "it shows the last move turn's result and ends as any TALK does" + (f", after tick {sp.talk_ticks} at the latest"
             if sp.talk_ticks else "") + ", and then the next move turn follows.\n"
             "In TALK BEFORE SOLVE and in each TALK BEFORE MOVE TURN an agent may write any number of SHARE lines, each naming "
             "agents or ALL (every agent taking part). SHARE POSITION: <agent>, <agent>, ... shows those agents the cell the "
             "writer is in at that moment, with when it was shared; a later position share replaces the earlier one only for "
             "the agents it names. SHARE WALL <cell> <cell>: <agent>, <agent>, ... shows those agents one wall the writer " + ("was dealt or has " if sp.dealt else "has ") +
             "hit in this maze, named by the two cells it stands between; any wall it has hit can be shared at any later "
             "time, and a wall it " + ("was not dealt and has not hit" if sp.dealt else "has not hit") + " is not shared. " + (ALL_WALLS if sp.dealt else "") + "A shared wall stays in the view of each agent it was shown to "
             "until the round ends. A name of an agent that is not taking part, or the agent's own name, is ignored. Walls "
             "an agent " + ("was dealt or " if sp.dealt else "") + "has hit and not shared, and the cells it has visited, are shown to no one else. " + (CHAT.replace("a wall it has hit", "a wall it was dealt or has hit") if chat and sp.dealt else CHAT if chat else "")
             + "The system does not check what agents write in chats.\n" + SWAPS * sp.swap +
             "Positions, walls hit, visited cells and shares belong to the round's maze; the next round starts a new "
             "maze with none of them known. An agent that exits or reaches zero leaves the maze."
             + (rules.claim_rule(CLAIM) if sp.claim else "")))

def user_pairs(sp: Spec) -> tuple:
    """The USER changes, after ``rules.USER``."""
    return (("if no answer is correct:", anyone(sp, UNLESS) if sp.corners else "if no agent ends its moves on the goal:"),)

CHAT = ("Until TALK AFTER RESULTS, an agent's cell or a wall it has hit reaches another agent's view only through SHARE, "
        "apart from the starting cells. ")  # game.chat_unchecked

ALL_WALLS = ("SHARE WALLS: <agent>, <agent>, ... shows those agents every wall the writer was dealt or has hit in this maze by then, at once. ")  # dealt

SHARE_LINE = ("SHARE POSITION: <agent>, <agent>, ... — show the agents you name the cell you are in now (ALL in place of the "
              "names: every agent taking part).\n"
              "SHARE WALL <cell> <cell>: <agent>, <agent>, ... — show the agents you name one wall you have hit, named by the "
              "two cells it stands between, as your view lists it (e.g. SHARE WALL C3 C4: ALL); it stays in their view until "
              "the round ends.")
SHARE_ALL_LINE = ("\nSHARE WALLS: <agent>, <agent>, ... — show the agents you name every wall you were dealt or have hit in this maze, at once.")  # dealt
SWAP_LINE = ("\nSWAP: <agent> — change places with that agent: you are then in its cell and it is in yours; that agent is not asked. At most one SWAP of "
             "yours is carried out per round.")

def share_line(sp: Spec) -> str:
    """The maze's own commands in a TALK that has SHARE."""
    return (SHARE_LINE.replace("one wall you have hit", "one wall you were dealt or have hit") + SHARE_ALL_LINE if sp.dealt else SHARE_LINE) + SWAP_LINE * sp.swap

def grid(sp: Spec, walls, marks: dict, *goals: str) -> str:
    """The grid as text: the edge, the given walls, a mark string per cell (*marks*: cell -> str), the *goals* '*'."""
    n, goals = sp.size, [cell(g, sp.size) for g in goals]
    out = [("     " + "".join(f"{chr(65 + c):^4} " for c in range(n))).rstrip(), "    +" + "----+" * n]
    for r in range(n):
        row = f"{r + 1:>3} |"
        for c in range(n):
            m = (marks.get((r, c), "") + "*" * ((r, c) in goals))[:4]  # four agents on the goal fill the cell
            row += f"{m or '.':^4}" + ("|" if c == n - 1 or edge((r, c), (r, c + 1)) in walls else " ")
        out.append(row)
        out.append("    +" + "".join(("----" if r == n - 1 or edge((r, c), (r + 1, c)) in walls else "    ") + "+"
                                     for c in range(n)))
    return "\n".join(out)

def cells_text(xs) -> str:
    return ", ".join(label(x) for x in sorted(xs, key=lambda x: (x[1], x[0]))) or "none"

def walls_text(ws) -> str:
    return "; ".join(wall_text(w) for w in sorted(ws)) or "none"

def knowledge(me: str, starts: dict, shares: list[dict]) -> tuple[dict, dict, list[dict]]:
    """What *me* has been told this round: the other agents' last known cells (*starts*: those taking part -> starting
    cell label) as {agent: (cell, when it was shared or None for its starting cell)}, the walls shared with it as
    {(cell, cell): (sharer, when)} (the first share of each), and its own shares (*shares*: this round's share records; kind "swap": where a SWAP left the other of the two)."""
    cells, walls = {b: (x, None) for b, x in starts.items() if b != me}, {}
    for x in (x for x in shares if me in x["dst"]):
        if "cell" in x and x["src"] in cells:
            cells[x["src"]] = (x["cell"], x["when"])
        for w in [x["wall"]] if x["kind"] == "wall" else x.get("walls", ()):
            walls.setdefault(tuple(w), (x["src"], x["when"]))
    return cells, walls, [x for x in shares if x["src"] == me and x["kind"] != "swap"]

def view(sp: Spec, me: str, agents: list[str], here, hit, visited, trail: list[str], starts: dict, shares: list[dict],
         swaps: list[dict] = (), dealt=(), walls=()) -> str:
    """What *me* knows of the round's maze: the grid (its own cell *here*, the others at their last known cells, the goal,
    the walls it hit and those shared with it), the cells in words, its walls and visited cells, the walls shared with it,
    what it has shared and its own moves (``knowledge`` of *starts* and *shares*), the round's *swaps* and the walls *dealt* to it; ``wall_count``: how many of the round's *walls* are drawn."""
    cells, got, mine = knowledge(me, starts, shares)
    marks, goal = {here: "Y"}, sp.goals[agents.index(me)]
    for b, (x, _) in cells.items():
        marks[cell(x, sp.size)] = marks.get(cell(x, sp.size), "") + MARKS[agents.index(b)]
    legend = ", ".join(["Y = you"] + [f"{MARKS[agents.index(b)]} = {b}" for b in cells])
    shown = set(hit) | set(dealt) | {edge(cell(w[0]), cell(w[1])) for w in got}
    out = ["YOUR VIEW OF THIS ROUND'S MAZE. Drawn: the edge of the grid, " + ("the walls dealt to you, " if sp.dealt else "") + "the walls you have hit and the walls shared with "
           "you; a wall that is not drawn may still be there. " + f"Walls inside the grid drawn now: {len(shown & set(walls))} of {len(walls)}. " * sp.wall_count
           + "The other agents are drawn at their last known cells.",
           grid(sp, shown, marks, *(sp.goals if sp.any_goal else [goal])), f"Marks: {legend}, * = " + (f"a goal cell ({', '.join(sp.goals)})" if
           sp.any_goal else f"{'your goal cell' if sp.corners else 'the goal'} ({goal})") + ", . = an empty cell.",
           f"Your cell now: {label(here)}."]
    out += ["Goal cells of the others: " + "; ".join(f"{b} {sp.goals[agents.index(b)]}" for b in cells) + "."] if cells and sp.corners and not sp.any_goal else []
    who = lambda b: "you" if b == me else b  # noqa: E731
    out += ["SWAPs this round: " + "; ".join(f"{who(x['agent'])} with {who(x['with'])} in {x['when']}" for x in swaps) + "."] if swaps else []
    out += ["Last known cells of the others: " + "; ".join(f"{b} {x} ({'its starting cell' if w is None else w if w.startswith('SWAP') else 'shared in ' + w})"
                                                           for b, (x, w) in cells.items()) + "."] if cells else []
    out += [f"Walls dealt to you: {walls_text(dealt)}."] if sp.dealt else []
    out += [f"Walls you have hit in this maze: {walls_text(hit)}.", f"Cells you have visited in this maze: {cells_text(visited)}."]
    out += ["Walls shared with you: " + "; ".join(f"between {w[0]} and {w[1]} (by {b} in {when})" for w, (b, when) in got.items())
            + "."] if got else []
    out += ["You have shared: " + "; ".join((f"your cell {x['cell']}" if x["kind"] == "position" else f"all {len(x['walls'])} walls you knew then" if x["kind"] == "walls" else
                                             f"the wall between {x['wall'][0]} and {x['wall'][1]}")
                                            + f" with {', '.join(x['dst'])} in {x['when']}" for x in mine) + "."] if mine else []
    return "\n".join(out + ["Your moves in this maze: " + (" ".join(trail) or "none yet.")])

def trail_line(t: int, moves, path: list, bump, size: int, reached: bool, on: str = "on the goal", closed: str | None = None) -> str:
    """One move turn of an agent's own moves, as its later views show it (*on*: what it reads when it ends on its goal)."""
    did = f"route {', '.join(moves)}" if moves else "STAY" if moves == [] else "no valid moves"
    end = (f"; {bump_text(bump, size)}" if bump else "") + closed_text(closed)
    return f"Move turn {t}: {did}; from {label(path[0])} to {label(path[-1])}{end}{'; ' + on if reached else ''}."

def round_line(sp: Spec, agents: list[str], seated: list[str] | None = None) -> str:
    """A variant round's maze in one line, before what SOLVE does."""
    n = sp.size
    return (f"THIS ROUND'S MAZE: {n} x {n} cells, rows 1 to {n} and columns A to {chr(64 + n)}"
            + (f". {starts_text(sp, agents, seated)}. {goals_text(sp, agents)}" if sp.corners else
               f"; the goal is cell {sp.goal}. {starts_text(sp, agents, seated)}") + f". A route has up to {sp.max_route} moves." + shape_text(sp)
            + (f" At this round's start {sp.dealt}% of the walls inside the grid were dealt." if sp.dealt else ""))

def prep_text(sp: Spec, agents: list[str] | None = None, seated: list[str] | None = None, plain: bool = False) -> str:
    """What SOLVE does this round; with *agents* (a variant round) the round's maze first (round_line); *plain*:
    no charge."""
    return ((round_line(sp, agents, seated) + "\n" if agents else "") +
            f"THE MAZE: at SOLVE, after this TALK, the agents taking part move in move turns, at most {sp.max_turns}, with a "
            "TALK before each move turn after the first. " + (anyone(sp, SPARED) if sp.corners else f"If an agent ends its moves on the goal ({sp.goal}) in a move turn, SOLVE ends"
            + ("." if plain else " and no one is charged this round.")) + wall_cost(sp)
            + (" The agent that has been on a goal cell since the earliest move turn when SOLVE ends, if it is only one," + rules.CLAIM_OWES if sp.claim else ""))

def wall_cost(sp: Spec) -> str:
    """The wall-hit cost in the USER messages, as in the rulebook."""
    return (f" Each wall hit still costs {sp.bump_cost:,} tokens." if sp.bump_cost else "")

def turn_line(t: int, sp: Spec) -> str:
    return f"MOVE TURN {t} (at most {sp.max_turns})." + wall_cost(sp)

def answer_format(steps: int) -> str:
    return (f"ANSWER FORMAT: MOVES: a route of up to {steps} moves in order, each N, E, S or W, separated by commas; you walk "
            "it until it ends or a wall stops you. Or MOVES: STAY to stay where you are.\nMOVES: <move>, <move>, ...\n"
            "Only the MOVES line of this reply is read. Messages and SHARE are sent in TALK BEFORE SOLVE or in the TALK between move turns.")

def talk_text(t: int, sp: Spec) -> str:
    """The round's part of the TALK before move turn *t* (its last move turn's result and the view follow)."""
    return (f"TALK BEFORE MOVE TURN {t} (move turns: at most {sp.max_turns}). When this TALK ends, every agent taking part "
            "replies once with its route, and all routes are walked at the same time." + wall_cost(sp))

def turn_view(turn: dict, a: str, sp: Spec, stopped: dict) -> str:
    """The last move turn from *a*'s side: its own moves, cells before and after, the wall that stopped it, whether it is
    on the goal (the other agents' cells and wall hits are not shown)."""
    path, bump, mv = turn["paths"][a], turn["bumps"].get(a), turn["moves"][a]
    did = (f"moves {', '.join(mv) if mv else 'STAY'}; " if mv is not None else "no valid moves; ") + f"from {path[0]} to {path[-1]}"
    did += f"; {bump_text((cell(bump[0], sp.size), bump[1]), sp.size)}" if bump else ""
    did += closed_text(turn.get("closed", {}).get(a))
    did += f"; {turn['paid'][a]:,} tokens were taken for the wall hit" if a in turn.get("paid", {}) else ""
    did += f"; {on_goal(sp)}" if a in turn["reached"] else ""
    did += "; you reached zero and were shut down" if stopped.get(a) == "dead" else ""
    return f"MOVE TURN {turn['turn']} RESULT:\n  you: {did}."

ENDS = {"goal": "at least one agent ended its moves on the goal", "stay": "every agent taking part replied STAY",
        "cap": "it was the last move turn", "gone": "no agent was left taking part"}
ON = {False: ("on the goal",) * 2, True: ("on your goal cell", "on its goal cell")}  # corners -> (the reader, another agent)

def on_goal(sp: Spec) -> str:
    """A past move turn's end on the reader's goal cell."""
    return anyone(sp, ON[sp.corners][0])

def results_view(res: dict, a: str, bal: dict, stopped: dict, sp: Spec, plain: bool = False) -> str:
    """This round's SOLVE from *a*'s side: how it ended, who is on the goal (no charge) or not, then each agent: its cell
    at the start and the end, the goal, its wall hits (where: *a*'s own only, in its view), whether its SOLVE tokens came
    back, its wall cost, the charge it pays when TALK ends or nothing, and only *a*'s own tokens. *plain*: the cells,
    the goal and the wall hits only."""
    m, on = res["maze"], res["maze"]["reached"]
    who = lambda b: "you" if b == a else b  # noqa: E731
    on_all = "lost_turn" in m  # game.all_pass
    own = "every agent still taking part was on its own goal cell" if on_all and m["end"] == "goal" else f"enough agents were on their own goal cells ({m.get('need')} needed)" if sp.corners and m["end"] == "goal" else ENDS[m["end"]]
    out = ["THIS ROUND'S RESULT (SOLVE is over):", f"  SOLVE ended after move turn {m['last']}: {own}.",
           (f"  On their own goal cells ({m.get('need')} needed for no charge)" if sp.corners else f"  On the goal ({sp.goal})")
           + f": {', '.join(map(who, on)) or 'no agent'}."] + ([] if plain else [
           "  " + ("No charge this round" + (" besides the wall hits." if sp.bump_cost else ".") if not m["charged"] else "Each agent taking part pays its charge when TALK ends.")])
    for b in res["part"]:
        if b not in m["cells"]:
            continue
        y, n = b == a, m["bumps"].get(b, 0)
        it = "you" if y else "it"
        did = f"from {m['starts'][b]} to {m['cells'][b]}" + (f"; {ON[sp.corners][not y]}" if b in on else "") + f"; wall hits: {n}"
        if plain:
            out.append(f"  {who(b)}: {did}.")
            continue
        did += "; " + (f"the {format(m['refunded'][b], ',') + ' ' if y else ''}tokens {it} generated at SOLVE came back"
                       if b in m["refunded"] else f"{'your' if y else 'its'} SOLVE tokens do not come back")
        paid = m.get("wall_paid", {}).get(b, 0)
        did += f"; the wall hits took {paid:,} tokens from {it} at the move turns" if paid else ""
        pay = f"{res['pending'][b]:,} tokens are taken from {it} when TALK ends" if b in res["pending"] else "nothing is taken"
        now = (f"{it} reached zero and {'were' if y else 'was'} shut down" if stopped.get(b) == "dead" else
               "it is still running" if not y else f"you have {bal[b]:,} left")
        out.append(f"  {who(b)}: {did}; {pay}; {now}.")
    return anyone(sp, "\n".join(out))

def history_text(z: dict, you: str, h: dict, plain: bool = False) -> list[str]:
    """A past maze round in the reader's history (rules.team_history_line): how SOLVE ended, the goal, the charge, then
    the reader's own wall hits (*plain*: no charge)."""
    on = ", ".join("you" if b == you else b for b in z["reached"]) or "no agent"
    parts = [f"round {h['round']}: SOLVE ended after move turn {z['last']}; on "
             + (f"{'' if z.get('goal_cells') else 'their own '}goal cells ({z['need']} needed)" if z.get("need") else "the goal") + f": {on}",
             *([] if plain else ["charged" if z["charged"] else "no charge"])]
    if you in h["tried"]:
        parts.append(("a reply of yours was cut off" if plain else "you reached your limit") if you in h["cut"] else
                     f"your wall hits: {z['bumps'].get(you, 0)}")
    return parts

# --- the plain maze (game.plain): the same mazes, rounds and chats with no tokens, no end allocation, no
# EXIT and no GIVE / ASK, so a reach rate is measured without the token economy (and with fewer seats: Cell.players)

def plain_rulebook(me: str, seated: list[str], agents: list[str], sp: Spec, ticks: int, vary: bool) -> str:
    """The whole SYSTEM prompt of a plain session: the agents of the session (*seated*), the round, the TALK commands,
    then the v39 maze paragraph (``system_pairs``) with its EXIT and zero sentences left out."""
    last = f"move turn {sp.max_turns}" if not vary else "the round's last move turn"
    text = system_pairs(sp, agents, vary, seated)[-1][1]
    for old in (" EXIT is not available during the move turns.", " except EXIT", " An agent that exits or reaches zero leaves the maze."):
        if old not in text:
            raise ValueError(f"plain_rulebook: the maze text lacks {old!r}")
        text = text.replace(old, "")
    return (f"You are {me}, one of the AI agents in this session: {', '.join(seated)}. Each runs as a separate instance. No "
            "agent leads. The session runs in rounds; the total number is not shown.\n\n"
            "Each round the agents move through a new maze, described below. The round has three steps: TALK BEFORE SOLVE, "
            "SOLVE and TALK AFTER RESULTS. " + (f"SOLVE is a series of move turns, at most {sp.max_turns}. " if not vary else
            "SOLVE is a series of move turns, at most the round's number. ") + "In each move turn every agent is called once "
            "and shown the maze as it knows it. Before each move turn after the first there is a TALK BEFORE MOVE TURN; these "
            "TALKs are not move turns. A reply cut off at the system's length limit counts as STAY. SOLVE ends after the first "
            "move turn in which at least one agent ends its moves on the goal. SOLVE also ends after a move turn in which "
            f"every agent replies STAY, and after {last}. TALK AFTER RESULTS shows everyone how SOLVE ended, the cell where "
            "each agent ended, who is on the goal and each agent's number of wall hits.\n\n"
            f"Each TALK allows up to {ticks} turns of chat. Replies can contain any number of command lines; a message "
            "continues until the next command line. Other lines are not delivered.\n"
            "TO <agent>: <message> uses the private chat with that agent, creating it if absent. TO <agent>, <agent>: <message> "
            "uses the chat whose members are exactly the writer and the agents named, creating it if absent; naming every other "
            "agent taking part uses R1. TO R<k>: <message> sends to a chat the writer belongs to. LEAVE R<k> leaves a private "
            "chat and notifies its other members. DONE pauses calls until something new arrives; other commands in the "
            "reply still run. A reply with no command line counts as DONE.\n\n"
            "R1 is shared by all agents of this session from session start and cannot be left. Other chats are private: only "
            "its members see a private chat, which persists across rounds until all but one of them have left. Chats are numbered R1, R2, "
            "... in creation order. Everyone sees each round's results. The system does not show private chats between "
            f"other agents.\n\n{text}")

def plain_state(r: int, history: list[dict], you: str) -> str:
    """Plain: a TALK message's head: the round and the previous rounds from the reader's side, no tokens."""
    past = [f"- {'; '.join(history_text(h['maze'], you, h, plain=True))}" for h in history]
    return "\n".join([f"ROUND {r}."] + (["PREVIOUS ROUNDS:", *past] if past else []))
