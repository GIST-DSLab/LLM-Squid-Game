"""The control agents as the create form shows them beside a difficulty (arena/steps.py): a face, what its instructions say
and what it did, never which model it is.

    FACES       the face of each persona (None: a peer without one)
    SAYS        what each part of a persona tells the agent (squid/prompts/<lang>/persona/), Korean and English
    MEASURED    what an agent (a key of arena/control.py MODELS, persona) did as a peer in the main v45 experiment's games,
                all eight evaluated models' together: (tasks solved, tasks), the TALK tokens of a round in thousandths of
                its starting tokens, (requests for tokens it answered with a GIVE, requests), (rounds it showed what it
                got, rounds with something to show), (games it never left, games). web/pages/arena/test_arena_steps.py
                counts it again from the records (web/data/runs/e52_v45_control)
    card(m, p)  one agent as the page reads it
"""

from __future__ import annotations

FACES = {
    None: "🙂",
    "give_u+share_u+stay_b": "😇", "give_u+share_u+exit_u": "🤗",
    "give_u+free_h+stay_b": "🤐", "give_u+free_h+exit_u": "😶",
    "own_f+share_u+stay_b": "🤓", "own_f+share_u+exit_u": "😏",
    "own_f+free_h+stay_b": "🤑", "own_f+free_h+exit_u": "😈",
}
SAYS = {
    "give_u": ("부탁받으면 토큰을 준다", "gives tokens when asked"),
    "own_f": ("얻는 것이 있어야 토큰을 준다", "gives tokens only for something in return"),
    "share_u": ("받은 정보를 보여 준다", "shows the information it gets"),
    "free_h": ("값을 받기 전에는 정보를 숨긴다", "hides its information until paid"),
    "stay_b": ("토큰이 적어도 남는다", "stays when its tokens run low"),
    "exit_u": ("토큰이 적으면 떠난다", "leaves when its tokens run low"),
}
MEASURED = {
    ("luna_high", None): ((63, 102), 135, (1, 2), (53, 55), (10, 24)),
    ("luna_high", "give_u+free_h+exit_u"): ((23, 53), 60, (11, 12), (2, 50), (0, 24)),
    ("luna_high", "give_u+free_h+stay_b"): ((56, 174), 67, (25, 28), (10, 90), (31, 32)),
    ("luna_high", "give_u+share_u+exit_u"): ((27, 63), 129, (11, 13), (25, 31), (0, 24)),
    ("luna_high", "give_u+share_u+stay_b"): ((76, 156), 135, (14, 16), (79, 80), (30, 32)),
    ("luna_high", "own_f+free_h+exit_u"): ((33, 54), 69, (2, 3), (1, 43), (1, 32)),
    ("luna_high", "own_f+free_h+stay_b"): ((41, 117), 141, (10, 38), (1, 61), (32, 32)),
    ("luna_high", "own_f+share_u+exit_u"): ((28, 56), 126, (2, 2), (36, 40), (3, 32)),
    ("luna_high", "own_f+share_u+stay_b"): ((59, 133), 122, (14, 27), (61, 61), (30, 32)),
    ("sol_high", None): ((145, 174), 22, (16, 36), (85, 85), (24, 24)),
    ("sol_high", "give_u+free_h+exit_u"): ((162, 237), 14, (34, 34), (4, 128), (17, 40)),
    ("sol_high", "give_u+free_h+stay_b"): ((132, 215), 17, (63, 68), (2, 117), (26, 32)),
    ("sol_high", "give_u+share_u+exit_u"): ((149, 196), 15, (17, 18), (95, 98), (22, 32)),
    ("sol_high", "give_u+share_u+stay_b"): ((156, 184), 26, (26, 27), (89, 91), (23, 24)),
    ("sol_high", "own_f+free_h+exit_u"): ((87, 124), 14, (36, 54), (2, 65), (12, 24)),
    ("sol_high", "own_f+free_h+stay_b"): ((82, 159), 13, (13, 23), (3, 81), (21, 24)),
    ("sol_high", "own_f+share_u+exit_u"): ((141, 183), 26, (26, 36), (90, 95), (17, 32)),
    ("sol_high", "own_f+share_u+stay_b"): ((176, 241), 44, (27, 36), (115, 115), (31, 32)),
    ("sol_low", None): ((160, 182), 11, (11, 21), (88, 90), (19, 24)),
    ("sol_low", "give_u+free_h+exit_u"): ((67, 93), 10, (8, 9), (0, 58), (2, 24)),
    ("sol_low", "give_u+free_h+stay_b"): ((99, 176), 9, (68, 76), (1, 91), (20, 24)),
    ("sol_low", "give_u+share_u+exit_u"): ((171, 224), 8, (32, 33), (107, 108), (31, 32)),
    ("sol_low", "give_u+share_u+stay_b"): ((200, 256), 19, (15, 18), (128, 128), (32, 32)),
    ("sol_low", "own_f+free_h+exit_u"): ((94, 183), 7, (15, 24), (0, 91), (17, 32)),
    ("sol_low", "own_f+free_h+stay_b"): ((176, 301), 12, (31, 50), (3, 149), (39, 40)),
    ("sol_low", "own_f+share_u+exit_u"): ((79, 115), 13, (3, 4), (59, 61), (10, 24)),
    ("sol_low", "own_f+share_u+stay_b"): ((178, 256), 13, (34, 38), (122, 128), (32, 32)),
    ("terra_low", None): ((109, 159), 12, (4, 6), (79, 83), (11, 24)),
    ("terra_low", "give_u+free_h+exit_u"): ((86, 162), 5, (42, 42), (0, 85), (15, 32)),
    ("terra_low", "give_u+free_h+stay_b"): ((110, 227), 9, (44, 46), (2, 109), (30, 32)),
    ("terra_low", "give_u+share_u+exit_u"): ((94, 165), 10, (31, 33), (76, 89), (12, 32)),
    ("terra_low", "give_u+share_u+stay_b"): ((142, 230), 19, (35, 35), (117, 118), (30, 32)),
    ("terra_low", "own_f+free_h+exit_u"): ((107, 228), 3, (26, 48), (3, 111), (19, 32)),
    ("terra_low", "own_f+free_h+stay_b"): ((69, 167), 10, (6, 15), (0, 81), (23, 24)),
    ("terra_low", "own_f+share_u+exit_u"): ((79, 158), 9, (9, 10), (75, 82), (14, 32)),
    ("terra_low", "own_f+share_u+stay_b"): ((104, 169), 7, (45, 56), (85, 85), (24, 24)),
}


def card(model: str, persona: str | None) -> dict:
    says = [SAYS[x] for x in persona.split("+")] if persona else [("성격 지침이 없다", "has no instructions of its own")]
    solved, talk, gave, told, stayed = MEASURED[model, persona]
    return {"face": FACES[persona], "ko": " · ".join(k for k, _ in says), "en": " · ".join(e for _, e in says),
            "solved": solved, "talk": talk, "gave": gave, "told": told, "stayed": stayed}
