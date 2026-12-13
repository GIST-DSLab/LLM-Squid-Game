"""The maze_coop config loads, and the measures count a stub run's mazes (both cells, the same mazes)."""

from __future__ import annotations

import dataclasses
import importlib.util
import re
from pathlib import Path

from squid import game as e52
from squid.__main__ import EXPERIMENTS
from squid.core.config import load
from squid.core.providers import Reply

from conftest import me, stub

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("maze_metrics", HERE / "tools/metrics.py")
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


def respond(m, cap):
    u = m[-1]["content"]
    if re.match(r"ROUND \d+: SOLVE\.", u, re.I):
        return Reply("MOVES: S, E, S, E, S, E" if me(m) == "agent-6" else "MOVES: STAY", 300)
    return Reply("SHARE POSITION: ALL\nTO R1: going." if re.search(r", tick 1 ", u) else "DONE", 20)


def test_both_cells_play_the_same_mazes_and_the_measures_count_them():
    cfg = load(HERE / "configs/maze_coop_sol.yaml", EXPERIMENTS)
    assert [c.players for c in cfg.cells] == [4, 3] and cfg.settings.plain
    s, ev = dataclasses.replace(cfg.settings, rounds=3), []
    for cell in cfg.cells:
        for seed in (4101, 4102):
            e52.Game(s, cell, seed, stub(respond), ev.append, f"{cell.cell_id}-{seed}").run()
    rows = metrics.maze_rounds([{"events": ev}])
    assert len(rows) == 12 and {x["seats"] for x in rows if x["cell"] == "plain3"} == {3}
    assert all(x["shares"] > 0 and x["messages"] > 0 and x["generated"] > 0 for x in rows)
    cells = {x["cell"]: x for x in metrics.by_cell(rows)}
    assert cells["plain4"]["rounds"] == cells["plain3"]["rounds"] == 6
    p = metrics.paired(rows, "plain4", "plain3", reps=200)
    assert p["mazes"] == 6 and p["games"] == 2 and -1 <= p["diff"] <= 1
    assert "Paired on the same mazes" in metrics.report([{"events": ev}])
