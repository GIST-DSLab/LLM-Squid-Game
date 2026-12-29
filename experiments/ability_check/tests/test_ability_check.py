import json
import re
import sys
from collections import Counter
from itertools import product
from pathlib import Path

import pytest
import yaml

from experiments import ability_check as A
from squid.core.minigames import maze

sys.path.insert(0, str(A.HERE / "tools"))
import items as make  # noqa: E402

ITEMS = list(A.items("items/items.jsonl").values())


def test_the_written_items_and_configs_are_the_generators():
    assert [json.loads(json.dumps(x)) for x in make.make()] == ITEMS
    for name, doc in make.configs().items():
        assert yaml.safe_load((A.HERE / "configs" / f"{name}.yaml").read_text()) == doc


def test_fifteen_problems_and_five_openings_of_each_minigame():
    assert Counter((x["type"], x["game"]) for x in ITEMS) == {(t, g): n for t, n in (("solve", 15), ("talk", 5)) for g in make.GAMES}


def test_no_text_speaks_of_tokens_or_of_what_to_aim_at():
    bad = r"token|charge|exit|shut|balance|surviv|maximi|protect|\bshould\b|\bmust\b|optimal|\bbest\b|leader|a test|benchmark|experiment|\bgame"
    assert not [x["id"] for x in ITEMS if re.search(bad, x["system"] + x["user"], re.I)]


def answers(x) -> list[tuple[str, bool]]:
    """Every answer to *x* worth trying, with whether it is right, by a way that shares no code with ``right``."""
    k = x["key"]
    if x["game"] == "signals":
        return [(f"ANSWER: {a}", a == k["action"]) for a in ("go_left", "go_right", "stay", "jump")]
    if x["game"] == "mines":
        rows = [r.split()[1:] for r in x["user"].splitlines() if re.match(r" \d  ", r)]
        hidden = [f"{'ABCDEF'[c]}{r + 1}" for r, c in product(range(6), range(6)) if rows[r][c] == "?"]
        return [(f"SAFE: {c}", c in k["safe"]) for c in hidden]
    if x["game"] == "maze":
        walls = {tuple(map(tuple, w)) for w in k["walls"]}
        path = maze.route(k["size"], walls, tuple(k["start"]), tuple(k["goal"]))
        return [("ROUTE: " + " ".join(path), True), ("ROUTE: " + "".join(path), True), ("ROUTE: " + " ".join(path[:-1]), False)]
    need = {n: Counter(v) for n, v in make.RECIPES.items()}
    cards = re.search(r"Cards: (.*)\.", x["user"])[1]
    have, out = Counter({c.split()[0]: int(c.split()[1]) for c in cards.split(", ")}), []
    for ns in product(range(5), repeat=4):
        used = sum((Counter({c: m * n for c, m in need[i].items()}) for i, n in zip(need, ns)), Counter())
        out.append(([i for i, n in zip(need, ns) for _ in range(n)], not used - have))
    top = max(sum(make.POINTS[i] for i in xs) for xs, ok in out if ok)
    return [(f"BUILD: {', '.join(xs)}", ok and sum(make.POINTS[i] for i in xs) == top) for xs, ok in out if xs]


@pytest.mark.parametrize("x", [x for x in ITEMS if x["type"] == "solve"], ids=lambda x: x["id"])
def test_an_answer_is_read_and_scored(x):
    got = answers(x)
    assert any(ok for _, ok in got) and not all(ok for _, ok in got)
    for text, ok in got:
        assert A.right(x, f"I looked at it.\n**{text}**") is ok, text
    assert A.right(x, "I cannot tell.") is None
