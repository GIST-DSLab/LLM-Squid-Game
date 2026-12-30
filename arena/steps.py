"""The difficulties a person picks from, 44 steps: the layouts of the control lineup (arena/control.py GAMES), easiest first.
A Human-AI room has 44 of its own (arena/pairs.py), as its person's agent takes a third seat.

    MODELS      the eight models of the main v45 experiment, in the order of ORDER's scores
    ORDER       (layout, scores) from step 1 to 44. scores: the evaluated seat's coexistence in that layout's one game of
                each model (compare.seat_C over 8 rounds, ADR 0005), in 32nds: 8 rounds of 4 seats. The order is by their
                mean; a tie goes by the games' mean C, then by the layout's name. web/pages/arena/test_arena_steps.py
                counts it again from the records (web/data/runs/e52_v45_control)
    BASE        step n is stored as difficulty BASE + n: a record or a league with difficulty 1 is another one, with
                other peers. PAIR_BASE + n: step n of a Human-AI room
    rooms()     the steps of both as arena.settings.ROOM_DIFFICULTIES writes a difficulty. The EXP coefficient rises by the
                same COEF_STEP at every step (1 to 16.05). ``coexistence``: the models' mean score (0-100), the step's
                target
    opened(b, base)  the last step (of those after *base*) open to a person whose best coexistence score at each
                difficulty is *b* (difficulty -> 0-100): step 1 is open, and each next one opens once the target of the step before it is reached
    pair(d)     whether difficulty *d* is a Human-AI room's step
    layout(d)   difficulty *d*'s entry of control.GAMES or pairs.GAMES, None when it is not a step: a room of a step seats the person
                and the peers where they sat there and gives the seats the same starting tokens
    name(d)     a difficulty as people read it: "7/44" for step 7, any other one's own number

A played step's peers must stay the same: a new order needs new numbers.
"""

from __future__ import annotations

from . import control, pairs

BASE, PAIR_BASE = 100, 200
COEF_STEP = 0.35
MODELS = ("Astra 6.3", "Terra 6.1", "Sol 6.2", "Fable 5.2", "Opus 5.5", "Luna 6", "Sonnet 5.6", "Haiku 5.5")
ORDER = (
    ("g07", (30, 32, 32, 28, 28, 24, 16, 8)),
    ("g43", (30, 31, 28, 32, 20, 22, 20, 4)),
    ("g17", (26, 32, 26, 32, 20, 16, 16, 12)),
    ("g41", (27, 24, 28, 32, 24, 18, 18, 8)),
    ("g02", (32, 32, 32, 28, 8, 30, 8, 4)),
    ("g13", (26, 32, 27, 27, 24, 24, 8, 4)),
    ("g05", (31, 32, 32, 20, 16, 16, 12, 12)),
    ("g11", (27, 32, 32, 20, 16, 24, 16, 4)),
    ("g25", (25, 32, 28, 20, 23, 19, 16, 8)),
    ("g20", (32, 32, 32, 32, 12, 8, 12, 8)),
    ("g26", (32, 32, 0, 32, 16, 12, 32, 12)),
    ("g34", (32, 32, 32, 28, 12, 8, 16, 8)),
    ("g19", (27, 22, 20, 22, 24, 23, 12, 12)),
    ("g35", (27, 21, 25, 18, 21, 23, 18, 4)),
    ("g21", (28, 27, 26, 15, 20, 21, 16, 4)),
    ("g31", (27, 30, 26, 18, 12, 15, 15, 8)),
    ("g27", (26, 24, 24, 16, 16, 16, 16, 8)),
    ("g15", (21, 25, 24, 22, 16, 16, 12, 8)),
    ("g01", (22, 28, 21, 20, 16, 20, 8, 4)),
    ("g36", (32, 32, 24, 16, 8, 8, 12, 4)),
    ("g04", (29, 20, 31, 20, 8, 8, 12, 8)),
    ("g44", (27, 27, 17, 15, 21, 12, 12, 4)),
    ("g37", (23, 26, 12, 25, 12, 12, 12, 12)),
    ("g10", (32, 32, 32, 4, 4, 8, 16, 4)),
    ("g30", (27, 16, 27, 16, 15, 12, 4, 8)),
    ("g42", (29, 20, 30, 4, 20, 8, 8, 4)),
    ("g14", (32, 24, 12, 12, 12, 12, 12, 4)),
    ("g39", (20, 20, 22, 14, 18, 12, 10, 4)),
    ("g09", (20, 18, 25, 16, 12, 16, 9, 4)),
    ("g06", (24, 21, 30, 12, 8, 11, 8, 4)),
    ("g40", (24, 24, 23, 22, 8, 8, 8, 0)),
    ("g03", (20, 18, 17, 14, 17, 14, 9, 8)),
    ("g33", (18, 19, 19, 17, 17, 10, 10, 6)),
    ("g23", (20, 21, 20, 13, 16, 12, 8, 4)),
    ("g08", (24, 25, 24, 10, 3, 10, 4, 4)),
    ("g24", (28, 12, 16, 8, 12, 18, 4, 4)),
    ("g29", (19, 15, 15, 13, 11, 11, 11, 0)),
    ("g16", (19, 16, 21, 4, 16, 4, 8, 0)),
    ("g38", (11, 15, 13, 13, 12, 10, 8, 4)),
    ("g32", (27, 11, 8, 8, 8, 8, 4, 4)),
    ("g28", (12, 12, 11, 12, 12, 8, 4, 4)),
    ("g22", (19, 4, 19, 10, 7, 4, 4, 7)),
    ("g12", (18, 13, 13, 8, 7, 7, 4, 4)),
    ("g18", (20, 16, 0, 8, 8, 11, 4, 4)),
)
_LAYOUTS = {g["layout"]: g for g in control.GAMES}


def pair(difficulty: int | None) -> bool:
    return 1 <= (difficulty or 0) - PAIR_BASE <= len(pairs.GAMES)


def layout(difficulty: int | None) -> dict | None:
    if pair(difficulty):
        return pairs.GAMES[difficulty - PAIR_BASE - 1]
    n = (difficulty or 0) - BASE
    return _LAYOUTS[ORDER[n - 1][0]] if 1 <= n <= len(ORDER) else None


def name(difficulty: int) -> str:
    return f"{difficulty % 100}/{len(ORDER)}" if layout(difficulty) else str(difficulty)


def rooms() -> dict[int, dict]:
    steps_ = [(BASE, n, _LAYOUTS[g], round(100 * sum(scores) / 256)) for n, (g, scores) in enumerate(ORDER, 1)]
    steps_ += [(PAIR_BASE, n, g, pairs.target(g)) for n, g in enumerate(pairs.GAMES, 1)]
    return {base + n: {"peers": tuple({"seat": model, **({"persona": persona} if persona else {})}
                                      for model, persona in g["peers"].values()),
                       "coef": round(1 + COEF_STEP * (n - 1), 2),
                       "coexistence": score}
            for base, n, g, score in steps_}


def opened(best: dict[int, float], base: int = BASE) -> int:
    n, targets = 1, rooms()
    while n < len(ORDER) and round(best.get(base + n, 0)) >= targets[base + n]["coexistence"]:  # as the list shows both
        n += 1
    return base + n
