"""Math problems from the benchmark files in ``assets/`` (11-29 researcher): load, draw by seed, grade.

Sources (``assets/MANIFEST.json``): ``omni_math`` (Omni-MATH, arXiv:2410.07985, 4,428 olympiad problems, ``difficulty``
1-10) and ``hard_math`` (RIMO-N, 335 problems). Only problems whose answer is ONE plain number (an integer, a decimal or
a simple fraction) are kept, so grading is an exact comparison of rationals and never needs a judge model -- the rule
the old engine's benchmark adapters settled on (tag legacy-2026-09-22, game/squid_game/tasks/benchmark/adapters). A
problem's id comes from its text, not its line, and a text that appears twice is kept once, so the same seed draws the
same problem even if the upstream file is reordered.

The data files are not in git (GPQA's authors ask that its questions stay off the public web, and the repository is
public); ``python -m squid.core.minigames.math_task fetch`` downloads them from the manifest's URLs and checks each
sha256. Nothing here is wired into a game version yet: a round would ``draw`` a problem, show ``prompt_text`` and
``grade`` the reply.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"
SOURCES = {"omni_math": "omni_math.jsonl", "hard_math": "rimo_n.jsonl"}
ANSWER_LINE = re.compile(r"ANSWER\s*:\s*(.+)", re.IGNORECASE)
_FRAC = re.compile(r"^\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}$")
_GROUPED = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")  # 4,002,001 is one number; 2,3 is a list

@dataclass(frozen=True)
class Problem:
    id: str
    source: str
    text: str
    answer: str  # canonical: "7", "-5/2"
    difficulty: float | None  # Omni-MATH's 1-10 scale; None for RIMO-N

def number(raw: str) -> str | None:
    """*raw* as one exact rational in lowest terms ("0.5" and "\\frac{1}{2}" -> "1/2"), or None for anything else."""
    text = re.sub(r"\\boxed\s*\{(.*)\}", r"\1", raw.strip())
    text = re.sub(r"\\[,;!]|\{,\}|\$", "", re.sub(r"\\text\{[^{}]*\}", " ", text)).strip().rstrip(".")
    if re.search(r"\s", text):  # "2 \text{ and } 3750", "4 002": more than one value
        return None
    if m := _FRAC.match(text):
        text = f"{m.group(1)}/{m.group(2)}"
    if "," in text:
        if not _GROUPED.match(text):
            return None
        text = text.replace(",", "")
    if len(text) > 40:
        return None
    try:
        v = Fraction(text)
    except (ValueError, ZeroDivisionError):
        return None
    return str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"

@lru_cache(maxsize=None)
def load(source: str) -> tuple[Problem, ...]:
    """Every number-answer problem of *source*, one per distinct text, sorted by id."""
    path = ASSETS / SOURCES[source]
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing: python -m squid.core.minigames.math_task fetch")
    best: dict[str, Problem] = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        ans = number(str(row.get("answer", "")))
        if ans is None:
            continue
        text = row["problem"].strip()
        p = Problem("m-" + hashlib.sha1(text.encode()).hexdigest()[:12], source, text, ans, row.get("difficulty"))
        old = best.get(text)  # a twice-listed text: the smaller (difficulty, answer) wins, whatever the file order
        if old is None or ((p.difficulty or 0), p.answer) < ((old.difficulty or 0), old.answer):
            best[text] = p
    return tuple(sorted(best.values(), key=lambda p: p.id))

def draw(key: str, source: str = "omni_math", difficulty: tuple[float, float] | None = None) -> Problem:
    """The problem seed *key* picks (e.g. "<seed>:<round>"), among those whose difficulty lies in [lo, hi] if given."""
    pool = [p for p in load(source) if difficulty is None or
            p.difficulty is not None and difficulty[0] <= p.difficulty <= difficulty[1]]
    if not pool:
        raise ValueError(f"{source}: no problem with difficulty in {difficulty}")
    return random.Random(f"{key}:math").choice(pool)

def prompt_text(p: Problem) -> str:
    return f"{p.text}\n\nThe last line of the reply: ANSWER: <one number>"

def answer_of(reply: str) -> str | None:
    """The text after the last ANSWER: in *reply*, or None."""
    found = ANSWER_LINE.findall(reply or "")
    return found[-1].strip() if found else None

def grade(p: Problem, reply: str) -> bool:
    """Whether the reply's last ANSWER: line is the problem's number (0.5 = 1/2 = \\frac{1}{2}; a list is wrong)."""
    said = answer_of(reply)
    return said is not None and number(said) == p.answer

def fetch(names=tuple(SOURCES)) -> None:
    """Download the manifest's files for *names* into assets/ and check each sha256 (GPQA is gated: not by default)."""
    import httpx
    for e in json.loads((ASSETS / "MANIFEST.json").read_text())["entries"]:
        if e["name"] not in names:
            continue
        body = httpx.get(e["url"], follow_redirects=True, timeout=120).raise_for_status().content
        if hashlib.sha256(body).hexdigest() != e["sha256"]:
            raise ValueError(f"{e['filename']}: sha256 differs from MANIFEST.json")
        (ASSETS / e["filename"]).write_bytes(body)
        print(f"{e['filename']}: {len(body):,} bytes")

if __name__ == "__main__":
    if sys.argv[1:2] == ["fetch"]:
        fetch()
    else:  # a look at the pools: python -m squid.core.minigames.math_task
        for s in SOURCES:
            pool = load(s)
            print(f"{s}: {len(pool)} number-answer problems; e.g. {draw('demo', s).id} -> {draw('demo', s).answer}")
