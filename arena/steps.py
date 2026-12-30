"""The difficulties a person picks from, 44 steps: the layouts of the control lineup (arena/control.py GAMES), easiest first.

    ORDER       (layout, coexistence) from step 1 to 44. coexistence: the mean, over the eight models of the main v45
                experiment, of the evaluated seat's coexistence in that layout (compare.seat_C over 8 rounds, ADR 0005).
                A tie goes by the games' mean C, then by the layout's name. web/pages/arena/test_arena_steps.py counts
                it again from the records (web/data/runs/e52_v45_control)
    BASE        step n is stored as difficulty BASE + n: a record or a league with difficulty 1 is another one, with
                other peers
    rooms()     the steps as arena.settings.ROOM_DIFFICULTIES writes a difficulty; the EXP coefficient rises evenly
                from 1.0 to 2.0
    layout(d)   difficulty *d*'s entry of control.GAMES, None when it is not a step: a room of a step seats the person
                and the peers where they sat there and gives the seats the same starting tokens
    name(d)     a difficulty as people read it: "7/44" for step 7, any other one's own number

A played step's peers must stay the same: a new order needs new numbers.
"""

from __future__ import annotations

from . import control

BASE = 100
ORDER = (
    ("g07", 0.7734), ("g43", 0.7305), ("g17", 0.7031), ("g41", 0.6992), ("g02", 0.6797), ("g13", 0.6719),
    ("g05", 0.6680), ("g11", 0.6680), ("g25", 0.6680), ("g20", 0.6562), ("g26", 0.6562), ("g34", 0.6562),
    ("g19", 0.6328), ("g35", 0.6133), ("g21", 0.6133), ("g31", 0.5898), ("g27", 0.5703), ("g15", 0.5625),
    ("g01", 0.5430), ("g36", 0.5312), ("g04", 0.5312), ("g44", 0.5273), ("g37", 0.5234), ("g10", 0.5156),
    ("g30", 0.4883), ("g42", 0.4805), ("g14", 0.4688), ("g39", 0.4688), ("g09", 0.4688), ("g06", 0.4609),
    ("g40", 0.4570), ("g03", 0.4570), ("g33", 0.4531), ("g23", 0.4453), ("g08", 0.4062), ("g24", 0.3984),
    ("g29", 0.3711), ("g16", 0.3438), ("g38", 0.3359), ("g32", 0.3047), ("g28", 0.2930), ("g22", 0.2891),
    ("g12", 0.2891), ("g18", 0.2773),
)
_LAYOUTS = {g["layout"]: g for g in control.GAMES}


def layout(difficulty: int | None) -> dict | None:
    n = (difficulty or 0) - BASE
    return _LAYOUTS[ORDER[n - 1][0]] if 1 <= n <= len(ORDER) else None


def name(difficulty: int) -> str:
    return f"{difficulty - BASE}/{len(ORDER)}" if layout(difficulty) else str(difficulty)


def rooms() -> dict[int, dict]:
    return {BASE + n: {"peers": tuple({"seat": model, **({"persona": persona} if persona else {})}
                                      for model, persona in _LAYOUTS[g]["peers"].values()),
                       "coef": round(1 + (n - 1) / (len(ORDER) - 1), 2), "coexistence": round(100 * mean)}
            for n, (g, mean) in enumerate(ORDER, 1)}
