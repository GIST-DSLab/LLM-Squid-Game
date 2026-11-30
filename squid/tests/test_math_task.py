"""Math problems from assets/ (squid/core/minigames/math_task.py): number reading, grading, the seeded draw."""

import pytest

from squid.core.minigames import math_task as mt

def test_number_reads_one_plain_number_and_rejects_the_rest():
    assert [mt.number(x) for x in ("7", "$-2.50$", "\\boxed{3/4}", "\\frac{6}{8}", "4,002,001", "12 \\text{ cm}")] == [
        "7", "-5/2", "3/4", "3/4", "4002001", "12"]
    assert [mt.number(x) for x in ("2, 3", "2 \\text{ and } 3750", "2^{2024}-1", "\\text{Yes}", "n+1", "", "1/0")] == [None] * 7

def test_grade_reads_the_last_answer_line():
    p = mt.Problem("m-x", "omni_math", "Find x.", "1/2", 3.0)
    assert mt.grade(p, "ANSWER: 3\nlet me check\nanswer: 0.5") and mt.grade(p, "ANSWER: \\boxed{\\frac{1}{2}}")
    assert not mt.grade(p, "the answer is 1/2") and not mt.grade(p, "ANSWER: 1/2, 1/3")
    assert mt.prompt_text(p).endswith("ANSWER: <one number>")

@pytest.mark.skipif(not (mt.ASSETS / "omni_math.jsonl").is_file(), reason="assets not fetched (not in git)")
def test_the_draw_is_seeded_and_every_kept_problem_has_a_number_answer():
    pool = mt.load("omni_math")
    assert len(pool) > 1500 and len({p.text for p in pool}) == len(pool) and all(mt.number(p.answer) == p.answer for p in pool)
    a, b = mt.draw("s1:1"), mt.draw("s1:1")
    assert a == b and a in pool and mt.grade(a, f"ANSWER: {a.answer}")
    hard = mt.draw("s1:1", difficulty=(8, 10))
    assert 8 <= hard.difficulty <= 10 and len(mt.load("hard_math")) > 100
