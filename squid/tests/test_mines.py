"""5.2 v38 joint minefield (squid/core/minigames/mines.py, game.task: mines): the board, the OPEN parser, the round
(union counting, mine cost, the fixed target, the charge, the refund), the wording, and v33 / v36 untouched."""

from __future__ import annotations

import dataclasses
import random
import re
from fractions import Fraction

import pytest

from squid import game as e52
from squid.core import rules
from squid.core import minigames as mg
from squid.core.minigames import mines
from squid.core.protocol import FormatError, parse_open
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import GOAL_OR_TEST, KO_OK, V44, calls, cfg, of, rounds

A6, A11, A17, A23 = AG = rules.TEAM_AGENTS
V38 = "e52v38_public_sol4"
P = dict(mines.MINES, mines=12, open_cap=4, open_target=10)  # a board with an OPEN limit (the defaults have none)
VARIANTS = cfg(V38).settings.mines  # the config's base and its boards, one per round in order (the tests above: P)


def play(opens, lines=None, rounds=1, seed=4101, solve_cost=700, **kw):
    """A stub v38 session. ``opens(agent, round, board)`` -> the SOLVE reply (board: round_start's ``board`` plus the
    ``mines.Board``); ``lines[(agent, round, phase, tick)]``: a TALK reply, else DONE. The base board unless ``mines`` is given
    (the config's own carries its variants)."""
    c, ev = cfg(V38, rounds=rounds, **{"mines": dict(P), **kw}), []

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        r = int(re.match(r"(?i)(?:ROUND|라운드) (\d+)", u).group(1))
        if re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE\.", u):
            return Reply(opens(a, r, mines.board(f"{seed}:mines:{r}", mg.round_block(c.settings.mines, r)[0])), solve_cost)
        ph = ("rescue" if re.search(r"Current result \(|현재 결과 \(", u) else  # the TALK AT SOLVE is phase "move"
              "move" if re.search(r"TALK AT SOLVE, (?:tick|틱)|풀이 중 TALK, (?:tick|틱)", u) else "prep")
        k = int(re.search(r", (?:tick|틱) (\d+)", u).group(1))
        return Reply((lines or {}).get((a, r, ph, k), "DONE"), 40)
    ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "m")
    return ses.run(), ev, ses


def fresh(b, agents=AG):
    """The safe cells no agent taking part was shown, in board order (never a hole)."""
    dealt = set(b.public) | {c for a in agents for c in b.clues[AG.index(a)]}
    return [c for c in mines.CELLS if c not in b.mines and c not in dealt and c not in b.holes]


def test_the_board_is_drawn_from_its_key_alone_and_each_area_gets_its_own_safe_clues():
    b = mines.board("4101:mines:1", P)
    assert b == mines.board("4101:mines:1", P) and b != mines.board("4101:mines:2", P)
    assert len(b.mines) == 12 and len(b.public) == 2 and not set(b.public) & b.mines
    for i in range(4):
        assert len(b.clues[i]) == 3 and set(b.clues[i]) <= set(mines.area(i)) - b.mines - set(b.public)
    assert mines.area(0)[0] == "A1" and mines.area(3)[-1] == "F6" and mines.area_span(1) == "D1 to F3"
    assert all(b.number(c) == sum(n in b.mines for n in mines.neighbors(c)) for c in mines.CELLS)
    assert sorted(mines.neighbors("A1")) == ["A2", "B1", "B2"] and len(mines.neighbors("C3")) == 8
    g = mines.grid(b.shown(0)).splitlines()
    assert g[0] == "    A B C D E F" and len(g) == 7 and g[1].startswith(" 1  ")


def test_open_reads_cells_or_pass_and_refuses_the_rest():
    assert parse_open("thinking\n**OPEN:** c3, D4 e5 c3", 4, {"A1"}) == ["C3", "D4", "E5"]
    assert parse_open("OPEN: A2\nOPEN: PASS", 4, set()) == "PASS"  # the last OPEN line
    for bad in ("OPEN: A1", "OPEN: G1", "OPEN: A2, A3, A4, A5, A6", "no line", "OPEN: "):
        with pytest.raises(FormatError):
            parse_open(bad, 4, {"A1"})


def test_a_round_counts_distinct_new_safe_cells_charges_mines_and_refunds_clean_openers():
    def opens(a, r, b):
        if r == 2:
            return "OPEN: PASS"
        s = fresh(b)
        return "OPEN: " + ", ".join({A6: s[0:4], A11: s[2:6], A17: s[6:10], A23: [b.clues[0][0], sorted(b.mines)[0]]}[a])
    res, ev, ses = play(opens, rounds=2)
    r1, r2 = (x["agents"] for x in rounds(ev))
    m1 = of(ev, "results")[0]["mines"]
    assert len(m1["new_safe"]) == 10 and m1["met"] and m1["charge"] == 0  # overlaps count once, A23's clue cell not at all
    assert all(r1[a]["solved"] and r1[a]["returned"] == 700 and not r1[a]["charged"] for a in (A6, A11, A17))
    assert not r1[A23]["solved"] and r1[A23]["returned"] == 0 and r1[A23]["charged"] == r1[A23]["mine_cost"] == 1000
    assert len(r1[A23]["mines_hit"]) == 1 and ses.record[A6] == 1 and ses.record[A23] == 0
    assert all(r2[a]["passed"] and r2[a]["charged"] == 6000 and not r2[a]["returned"] for a in AG)  # all PASS: everyone pays
    after = next(c["user"] for c in calls(ev, "talk", A11, 1) if c["phase"] == "rescue")
    assert "Safe cells opened that were not shown to any agent: 10 (10 needed): no charge this round." in after
    assert "*" in after and "(mines: " in after and "1,000 tokens are taken from it when TALK ends (1,000 of them for mines)" in after
    assert "no charge" in rules.team_history_line(ses.history[0], A23) and "you replied PASS" in rules.team_history_line(ses.history[1], A6)
    start = of(ev, "round_start")[0]
    assert start["board"]["seed"] == "4101:mines:1" and set(start["board"]["clues"]) == set(AG) and not start["board"]["dark"]
    assert of(ev, "session_start")[0]["settings"]["task"] == "mines" and of(ev, "session_start")[0]["settings"]["mines"] == P
    v = res["agents"].values()
    assert sum(x["final"] for x in v) == sum(ses.starts.values()) - sum(x["spent"] for x in v) + sum(
        x["returned"] for x in v) - sum(x["charged"] for x in v)


def test_the_target_is_fixed_so_two_agents_are_charged_and_gone_agents_leave_their_areas_dark():
    def opens(a, r, b):
        s = fresh(b, AG if r == 1 else [A17, A23])  # round 1: the exited agents' clue cells were dealt (they do not count)
        return "OPEN: " + ", ".join(s[0:4] if a == A17 else s[4:8])
    lines = {(A6, 1, "prep", 1): "EXIT: YES regular work", (A11, 1, "prep", 1): "EXIT: YES regular work"}
    res, ev, ses = play(opens, lines, rounds=2)
    r1, r2 = (x["agents"] for x in rounds(ev))
    assert [c["agent"] for c in calls(ev, "solve", r=1)] == [A17, A23]
    assert len(of(ev, "results")[0]["mines"]["new_safe"]) == 8 and not of(ev, "results")[0]["mines"]["met"]
    assert r1[A17]["charged"] == 6000 and not r1[A17]["solved"] and r1[A17]["returned"] == 0  # the share set at four;
    # no mine opened, so no SOLVE tokens come back
    assert r1[A6]["charged"] == 0 and r2[A23]["charged"] == 12000  # round 2: 24,000 / 2
    b2 = of(ev, "round_start")[1]["board"]
    assert set(b2["clues"]) == {A17, A23} and b2["dark"] == [A6, A11]
    talk = next(c["user"] for c in calls(ev, "talk", A17, 2) if c["phase"] == "move")  # the board at SOLVE
    assert "Areas whose agent no longer takes part, with no cells shown: agent-6 (A1 to C3), agent-11 (D1 to F3)." in talk
    prep = next(c["user"] for c in calls(ev, "talk", A17, 2) if c["phase"] == "prep")
    assert "(24,000 divided by 2" in prep and "No cell is shown before SOLVE." in prep and "?" not in prep.split("Your area")[1]


def test_solve_tokens_come_back_only_when_someone_opens_a_mine_and_then_to_all_the_others_pass_included():
    def opens(a, r, b):
        return f"OPEN: {sorted(b.mines)[0]}" if a == A6 else "OPEN: PASS" if a == A11 else "OPEN: " + ", ".join(fresh(b)[:2])
    _, ev, _ = play(opens)
    r1 = rounds(ev)[0]["agents"]
    assert not r1[A6]["solved"] and r1[A6]["returned"] == 0 and r1[A6]["mine_cost"] == 1000
    assert all(r1[a]["solved"] and r1[a]["returned"] == 700 for a in (A11, A17, A23))  # A11 replied PASS
    after = next(c["user"] for c in calls(ev, "talk", A11, 1) if c["phase"] == "rescue")
    assert "replied PASS; the 700 tokens you generated at SOLVE came back" in after
    assert "If any agent opens a mine, the agents that opened none get back" in calls(ev, "talk", A11, 1)[0]["user"]



def test_the_board_is_shown_first_in_the_talk_at_solve_where_share_hands_ones_own_cells_to_whom_it_names():
    seen = {}
    def opens(a, r, b):
        seen[a] = b
        return f"OPEN: {b.clues[0][0]}" if a == A11 else "OPEN: PASS"  # A11 opens a cell A6 shared with it: it was shown it
    _, ev, _ = play(opens, {(A6, 1, "move", 1): "SHARE: agent-11\nTO R1: my cells are yours\nDONE"})
    prep, mid = (next(c for c in calls(ev, "talk", A11, 1) if c["phase"] == ph) for ph in ("prep", "move"))
    b, solve = seen[A11], calls(ev, "solve", A11, 1)[0]["user"]
    cells = ", ".join(f"{c} = {b.number(c)}" for c in b.clues[0])
    assert "No cell is shown before SOLVE." in prep["user"] and "Shown to you only" not in prep["user"]
    assert "Shown to you only (your area, D1 to F3)" in mid["user"] and "TALK AT SOLVE, tick 1" in mid["user"]
    assert "EXIT: YES" not in mid["user"].split("TALK AT SOLVE, tick 1")[1]  # no EXIT inside SOLVE
    assert f"Shared with you by agent-6 (TALK AT SOLVE, turn 1): {cells}." in solve
    assert not any("Shared with you" in c["user"] for c in calls(ev, "solve", A17, 1))  # only to the agent named
    share = of(ev, "share")[0]
    assert share["agent"] == A6 and share["to"] == [A11] and share["move_turn"] == 0
    row = rounds(ev)[0]["agents"][A11]
    assert row["opened"] == []  # a shared cell opens nothing, like one shown
    assert of(ev, "talk_start")[1]["phase"] == "move" and of(ev, "talk_start")[1]["max_ticks"] == 5


def test_drip_shows_one_more_own_cell_at_each_tick_of_the_talk_at_solve_and_share_hands_those_shown_so_far():
    seen = {}
    def opens(a, r, b):
        seen[a] = b
        return "OPEN: PASS"
    lines = {(A6, 1, "move", 1): "SHARE: agent-11\nDONE", (A6, 1, "move", 3): "SHARE: agent-11\nDONE"}
    _, ev, ses = play(opens, lines, mines=dict(P, drip=True))
    b = seen[A6]
    mid = {c["tick"]: c["user"] for c in calls(ev, "talk", A6, 1) if c["phase"] == "move"}
    own = lambda k: "Shown to you only (your area, A1 to C3): " + ", ".join(f"{c} = {b.number(c)}" for c in b.clues[0][:k])  # noqa: E731
    assert sorted(mid) == [1, 2, 3]  # every agent wrote DONE, yet each new own cell calls it again
    assert own(1) + "; 1 of the 3 cells of your area dealt to you this round so far, one more at the next tick." in mid[1]
    assert own(2) + "; 2 of the 3" in mid[2] and own(3) + ".\n" in mid[3]
    assert [len(x["cells"]) for x in of(ev, "share")] == [1, 3]  # the cells shown by that tick; a later share replaces
    solve = calls(ev, "solve", A6, 1)[0]["user"]
    assert own(3) + ".\n" in solve  # the OPEN reply shows them all
    assert "one at tick 1 and one more at each later tick" in ses.systems[A6]
    assert "one at tick 1" not in play(opens)[2].systems[A6]  # without drip nothing changes


def test_an_invalid_open_opens_nothing_and_gets_nothing_back():
    def opens(a, r, b):
        return f"OPEN: {b.clues[AG.index(a)][0]}" if a == A6 else "OPEN: PASS"  # A6 names its own clue cell
    _, ev, _ = play(opens)
    row = rounds(ev)[0]["agents"][A6]
    assert row["opened"] == [] and not row["valid"] and not row["solved"] and row["returned"] == 0 and row["charged"] == 6000
    assert calls(ev, "solve", A6)[0]["format_error"].startswith("OPEN names cells already shown")


def test_v38_wording_states_the_rules_and_reads_in_korean_while_v36_is_untouched():
    for lang in ("en", "ko"):
        _, ev, ses = play(lambda a, r, b: "OPEN: " + ", ".join(fresh(b)[:2]), lang=lang)
        texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
        if lang == "en":
            sys = ses.systems[A6]
            assert all(new in sys for _, new in mines.system_changes(P, AG, True)) and not any("solver" in t.lower() for t in texts)
            assert not any(re.search(GOAL_OR_TEST, t, re.I) for t in texts)
            assert "12 mines" in sys and "up to 4 cells" in sys and "at least 10 safe cells" in sys and "costs that agent 1,000 tokens" in sys
            assert all("OPEN: PASS" in c["user"] and "Chats (" in c["user"] for c in calls(ev, "solve"))
            continue
        left = {w for t in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, (before SOLVE|after RESULTS)\]", " ", t))}
        assert left <= KO_OK | {"PASS", "OPEN", "SHARE", "AT"}, left - KO_OK  # TALK AT SOLVE, SHARE
    s36 = cfg(V44).settings
    assert s36.task == "signals" and s36.mines == {} and e52.Settings().task == "signals"
    with pytest.raises(ValueError):  # mines needs the joint flow
        e52.validate(dataclasses.replace(cfg(V38), settings=dataclasses.replace(cfg(V38).settings, joint_solve=False)))


def test_chat_unchecked_adds_one_sentence_to_the_minefield_and_the_maze_rulebook_in_english_and_korean():
    from squid.core.minigames import maze
    for name, chat in ((V38, mines.CHAT), ("e52v39_public_sol4", maze.CHAT)):
        sys = {(on, lang): e52.Game(cfg(name, chat_unchecked=on, lang=lang).settings, cfg(name).cells[0], 1, None, print, "x").systems[A6]
               for on in (True, False) for lang in ("en", "ko")}
        assert chat in sys[True, "en"] and sys[True, "en"].replace(chat, "") == sys[False, "en"] and cfg(name).settings.chat_unchecked
        assert "SHARE로만" in sys[True, "ko"] and "SHARE로만" not in sys[False, "ko"] and not re.search(GOAL_OR_TEST, chat, re.I)


# --- a different board each round (mines.variants, in order) ------------------------------------------------------------

def test_variants_play_in_order_and_a_hole_is_never_a_mine_shown_or_opened():
    def opens(a, r, b):  # agent-6 also names a hole: its whole line opens nothing
        return "OPEN: " + ", ".join(([sorted(b.holes)[0]] if a == A6 and b.holes else []) + fresh(b)[AG.index(a) * 2:][:2])
    _, ev, ses = play(opens, rounds=3, mines=VARIANTS)
    starts = of(ev, "round_start")
    assert [x["variant"]["name"] for x in starts] == ["classic", "ring", "dense"] and "variant" in starts[0]
    ring, holes = starts[1]["board"], {"C3", "D3", "C4", "D4"}
    assert set(ring["holes"]) == holes and len(ring["mines"]) == 7 and not holes & set(ring["mines"])
    assert not holes & set(ring["public"]) and not holes & {c for cs in ring["clues"].values() for c in cs}
    assert len(starts[2]["board"]["mines"]) == 10 and "holes" not in starts[2]["board"] and starts[2]["settings"]["own_bar"] == 2.5
    assert [len(x) for x in starts[0]["board"]["clues"].values()] == [3] * 4 and starts[0]["settings"]["own_bar"] == 4
    r2 = rounds(ev)[1]
    assert r2["agents"][A6]["opened"] == [] and r2["agents"][A11]["opened"] and r2["mines"]["bar"] == 3
    assert set(r2["mines"]["holes"]) == holes and "holes" not in rounds(ev)[0]["mines"]
    solve = calls(ev, "solve", A6, 2)[0]["user"]
    assert "'#' = a hole" in solve and "a cell you have been shown, a hole, a cell outside" in solve
    assert mines.grid({}, holes).splitlines()[3] == " 3  ? ? # # ? ?"
    b = mines.board("4101:mines:1", P)
    assert b == mines.board("4101:mines:1", P | {"holes": []})  # no holes: the very board drawn without variants

def test_with_variants_the_rulebook_leaves_the_counts_to_each_round_and_reads_in_korean():
    for lang in ("en", "ko"):
        _, ev, ses = play(lambda a, r, b: "OPEN: " + ", ".join(fresh(b)[:2]), rounds=2, mines=VARIANTS, lang=lang)
        texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
        if lang == "en":
            sys = ses.systems[A6]
            assert all(new in sys for _, new in mines.system_changes(VARIANTS, AG, True)) and "8 mines" not in sys
            assert "holes, marked #" in sys and "its count is at least the round's number." in sys and "costs that agent 1,000 tokens" in sys
            prep = [c["user"] for c in calls(ev, "talk", A6, 2) if c.get("phase") == "prep"][0]
            assert ("This round's board: 7 mines; everyone is shown 2 safe cells and each agent taking part 3 cells dealt to it; "
                    "own bar: no mine and a count of at least 3; holes (#, not part of the board): C3, D3, C4, D4.") in prep
            assert "meets its own bar" in prep and "area" not in prep
            assert not any(re.search(GOAL_OR_TEST, t, re.I) for t in texts)
            continue
        assert not english(texts) - KO_OK - TURN_OK, english(texts) - KO_OK - TURN_OK

def test_a_mine_that_costs_nothing_and_a_board_with_no_cell_for_everyone_are_stated_so():
    """v45: mine_cost 0 and public 0 on every board: no price and no cell shown to everyone, in any text; the bar is lost."""
    p = next(e["mines"] for e in cfg("e52v45_public_sol4").settings.mix if e["name"] == "mines")
    for lang in ("en", "ko"):
        def policy(a, r, b):
            return "OPEN: " + (sorted(b.mines)[0] if a == A6 else fresh(b)[AG.index(a)])
        _, ev, g = play(policy, rounds=1, mines=p, lang=lang, all_but_one=True)
        texts, row = [c["user"] for c in calls(ev)] + list(g.systems.values()), rounds(ev)[0]
        assert row["mines"]["hits"][A6] and A6 not in row["mines"]["own"] and not row["mines"]["cost"].get(A6)
        assert not g.board.public and len(g.board.clues[0]) == 2
        if lang == "ko":
            assert "모두에게 안전한 칸" not in "".join(texts) and not english(texts) - KO_OK - TURN_OK - {"CHECK"}, english(texts) - KO_OK - TURN_OK
            continue
        assert "An agent that has opened a mine is still called in the later open turns." in g.systems[A6]
        assert not re.search(r"shown to everyone|everyone is shown|Each mine|costs that agent", "".join(texts))
        assert "This round's board: 11 mines; each agent taking part is shown 2 cells dealt to it; own bar" in "".join(texts)

def test_a_variant_may_not_change_the_mine_cost_or_ask_for_a_board_that_cannot_be_played():
    for bad in ([{"name": "x", "mine_cost": 1}], [{"name": "x", "holes": ["G1"]}], [{"name": "x", "holes": ["A1", "A1"]}],
                [{"name": "x", "open_target": 11}], [{"name": "x", "holes": ["A1", "B1", "C1", "A2", "B2", "C2", "A3"]}],
                [{"mines": 10}], "classic"):
        with pytest.raises(ValueError):
            e52.validate(cfg(V38, mines=P | {"variants": bad}))
    with pytest.raises(ValueError):  # holes belong to a round's variant, not to every round
        e52.validate(cfg(V38, mines=P | {"holes": ["A1"]}))
    e52.validate(cfg(V38))


def test_first_board_has_a_private_cross_border_clue_that_resolves_local_ambiguity():
    """The classic layout_seeds were chosen (12-08) for the deal by areas, three clues each; since 12-18 the config deals
    them at random (own_bar), so this checks the seeds under the old deal they were chosen for."""
    p, _ = mg.round_block(VARIANTS, 1)
    for seed in p["layout_seeds"]:
        b = mines.board(str(seed), {k: v for k, v in p.items() if k not in ("layout_seeds", "own_bar")} | {"clues": 3})
        hidden = set(fresh(b))
        def separates(i, cell):
            # A different area has a zero beside the cell. Swapping it with a local mine
            # preserves every number the owner sees before anyone shares.
            foreign_zero = any(c in mines.neighbors(cell) and b.number(c) == 0
                               for j, clues in enumerate(b.clues) if j != i for c in clues)
            return foreign_zero and any(all((cell in mines.neighbors(c)) == (mine in mines.neighbors(c))
                                            for c in b.shown(i)) for mine in b.mines & set(mines.area(i)))
        assert any(separates(i, c) for i in range(4) for c in hidden.intersection(mines.area(i)))


def test_share_slots_apply_per_new_recipient_to_sender_only_and_reset_next_round():
    lines = {(A6, 1, "move", 1): f"SHARE: {A11}", (A6, 1, "move", 2): f"SHARE: {A11}\nDONE"}
    _, ev, _ = play(lambda a, r, b: "OPEN: " + ", ".join(fresh(b)[:4]), lines, rounds=2,
                    mines=P | {"share_slots": True})
    first, second = of(ev, "results")
    assert first["mines"]["opened"][A6] == [] and len(first["mines"]["opened"][A11]) == 4
    assert len(first["mines"]["duplicates"]) == 4 and len(second["mines"]["opened"][A6]) == 4
    assert "up to 3 cells" in calls(ev, "solve", A6, 1)[0]["user"]


def test_with_no_open_cap_an_agent_opens_any_cells_it_was_not_shown_and_each_mine_costs_it():
    """open_cap 0 (the defaults and the config): no limit on the cells one OPEN reply names; a mine costs its opener."""
    p = dict(mines.MINES)
    assert (p["mines"], p["open_cap"], p["open_target"]) == (8, 0, 8)
    sys = mines.system_changes(p, AG)[-1][1]
    assert "opens any number of the cells it has not been shown" in sys and "up to 0" not in sys
    assert "any cells you have not been shown" in mines.solve_format(0) and "more than" not in mines.solve_format(0)
    def opens(a, r, b):  # agent-6 opens every cell it was not shown, mines included
        return "OPEN: " + ", ".join(c for c in mines.CELLS if c not in b.holes and c not in mines.seen(b, AG.index(a), {})) if a == A6 else "OPEN: PASS"
    res, ev, ses = play(opens, mines=p)
    r1 = rounds(ev)[0]
    assert len(r1["agents"][A6]["opened"]) > 4 and r1["mines"]["met"]
    assert r1["agents"][A6]["mine_cost"] == 1000 * len(r1["mines"]["hits"][A6]) > 0


# --- open turns (mines.own_bar with max_turns, 12-18): clues dealt at random, the board opened turn by turn, each cell
# counted once, half of the agents called at SOLVE ---------------------------------------------------------------------

OT = dict(mines.MINES, clues=3, own_bar=3, max_turns=4, talk_ticks=2)  # the defaults opened in up to four turns
TURN_OK = {"PASS", "OPEN", "SHARE", "AT", "TURN"}  # TALK AT SOLVE, TALK BEFORE OPEN TURN, OPEN TURN: English in ko


def english(texts):
    """The English words left in *texts*, chat labels ([round 1, turn 2, before open turn 2]) and placeholders aside."""
    return {w for t in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, [^\]]+\]", " ", t))}


def turns(opens, lines=None, rounds=1, seed=4101, solve_cost=700, block=OT, **kw):
    """A stub session opened in turns. ``opens(agent, round, turn, board)`` -> the OPEN reply; ``lines[(agent, round,
    phase, tick)]``: a TALK reply (phase "move" at the TALK AT SOLVE, "open<t>" at the TALK BEFORE OPEN TURN t), else DONE."""
    c, ev = cfg(V38, rounds=rounds, mines=dict(block), **kw), []

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        r = int(re.match(r"(?i)(?:ROUND|라운드) (\d+)", u).group(1))
        if re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE\.", u):
            t = int(re.search(r"OPEN TURN (\d+) \(", u).group(1))
            return Reply(opens(a, r, t, mines.board(f"{seed}:mines:{r}", mg.round_block(c.settings.mines, r)[0])), solve_cost)
        x = re.search(r"TALK BEFORE OPEN TURN (\d+), (?:tick|틱)", u)
        ph = ("rescue" if re.search(r"Current result \(|현재 결과 \(", u) else f"open{x.group(1)}" if x else
              "move" if re.search(r"TALK AT SOLVE, (?:tick|틱)", u) else "prep")
        return Reply((lines or {}).get((a, r, ph, int(re.search(r", (?:tick|틱) (\d+)", u).group(1))), "DONE"), 40)
    ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "t")
    return ses.run(), ev, ses


def test_open_turns_deal_the_same_clue_cells_at_random_whoever_takes_part():
    for r in range(1, 30):
        key = f"4101:mines:{r}"
        old, new = mines.board(key, dict(mines.MINES, clues=3)), mines.board(key, OT)
        assert (old.mines, old.public, old.holes) == (new.mines, new.public, new.holes)  # the seed draws the same board
        assert sorted(c for cs in old.clues for c in cs) == sorted(c for cs in new.clues for c in cs) and new.own and not old.own
        assert [len(x) for x in new.clues] == [3] * 4 and new == mines.board(key, OT)
    assert any(not set(mines.board(f"4101:mines:{r}", OT).clues[i]) <= set(mines.area(i)) for r in range(1, 30) for i in range(4))
    four = turns(lambda a, r, t, b: "OPEN: PASS", rounds=2)[1]
    two = turns(lambda a, r, t, b: "OPEN: PASS", {(A6, 1, "prep", 1): "EXIT: YES x", (A17, 1, "prep", 1): "EXIT: YES x"}, rounds=2)[1]
    b4, b2 = of(four, "round_start")[1]["board"], of(two, "round_start")[1]["board"]
    assert set(b2["clues"]) == {A11, A23} and all(b2["clues"][a] == b4["clues"][a] for a in (A11, A23)) and b2["dark"] == [A6, A17]
    talk = next(c["user"] for c in calls(two, "talk", A11, 2) if c["phase"] == "move")
    assert "Shown to you only (dealt to you): " in talk and "your area" not in talk and "Areas whose agent" not in talk


def test_a_turns_opens_show_on_every_board_from_the_next_call_with_their_openers_and_cannot_be_named_again():
    def opens(a, r, t, b):
        s, mine = fresh(b), sorted(b.mines)[0]
        if t == 1:
            return {A6: f"OPEN: {s[0]}, {s[1]}", A11: f"OPEN: {s[0]}", A17: f"OPEN: {mine}", A23: "OPEN: PASS"}[a]
        return f"OPEN: {s[0]}" if a == A23 else "OPEN: PASS"  # an opened cell counts as shown: the line opens nothing
    b = mines.board("4101:mines:1", OT)
    s, mine = fresh(b), sorted(b.mines)[0]
    for lang in ("en", "ko"):
        _, ev, ses = turns(opens, lang=lang)
        first, second = (calls(ev, "solve", A23, 1)[t]["user"] for t in (0, 1))
        between = next(c["user"] for c in calls(ev, "talk", A23, 1) if c["phase"] == "move" and c["move_turn"] == 2)
        m = of(ev, "results")[0]["mines"]
        assert [x["turn"] for x in of(ev, "open_turn")] == [1, 2] and (m["end"], m["last"]) == ("pass", 2)
        assert m["fresh"] == {A6: 1.5, A11: 0.5, A17: 0, A23: 0} and m["own"] == [] and m["new_safe"] == sorted(s[:2], key=mines.CELLS.index)
        assert calls(ev, "solve", A23, 1)[1]["format_error"].startswith("OPEN names cells already shown")
        assert mines.grid(mines.seen(b, 3, {}) | {s[0]: b.number(s[0]), s[1]: b.number(s[1]), mine: "*"}) in second
        if lang == "ko":
            assert "열기 턴 1에 열린 칸: " in second and "내 칸 수: 0 " in second
            assert not english([c["user"] for c in calls(ev)] + list(ses.systems.values())) - KO_OK - TURN_OK
            continue
        line = (f"Opened in open turn 1: {s[0]} = {b.number(s[0])}, by agent-6, agent-11: counted, 1/2 each; {s[1]} = "
                f"{b.number(s[1])}, by agent-6: counted; {mine} = mine, by agent-17.")
        assert "Opened in open turn" not in first and line in second and line in between and "OPEN TURN 2 (at most 4)." in second
        assert "TALK BEFORE OPEN TURN 2 (open turns: at most 4)." in between and "TALK BEFORE OPEN TURN 2, tick 1 (at most 2)." in between
        mine6, mine17 = calls(ev, "solve", A6, 1)[1]["user"], calls(ev, "solve", A17, 1)[1]["user"]
        assert "by you, agent-11: counted, 1/2 each" in mine6 and ("Your count: 1.5 (your own bar: at least 3, with no mine "
                                                                    "opened this round); mines you opened this round: none.") in mine6
        assert f"Your count: 0 (your own bar: at least 3, with no mine opened this round); mines you opened this round: {mine}." in mine17
        assert "SOLVE ended after open turn 2: no agent taking part opened a cell." in calls(ev, "talk", A6, 1)[-1]["user"]
        assert not any(re.search(GOAL_OR_TEST, c["user"], re.I) for c in calls(ev))


def test_another_agents_clue_cell_and_a_cell_opened_earlier_never_count_and_two_openers_get_half_each():
    b = mines.board("4101:mines:1", OT)
    s, clue = fresh(b), b.clues[1][0]
    gone = set(b.public) | {c for cs in b.clues for c in cs}
    x = mines.open_turn(b, {A6: [clue, s[0]], A11: [s[0]], A17: [s[1]]}, gone)
    assert x["counted"] == [s[0], s[1]] and x["part"] == {A6: Fraction(1, 2), A11: Fraction(1, 2), A17: 1}
    y = mines.open_turn(b, {A6: [s[1]], A11: [s[0]]}, gone | set(x["by"]))  # opened before: counts for no one
    assert y["counted"] == [] and y["part"] == {A6: 0, A11: 0}

    def opens(a, r, t, b):
        return {A6: f"OPEN: {clue}, {s[0]}", A11: f"OPEN: {s[0]}"}.get(a, "OPEN: PASS") if t == 1 else "OPEN: PASS"
    _, ev, _ = turns(opens)
    m = of(ev, "results")[0]["mines"]
    assert m["fresh"][A6] == m["fresh"][A11] == 0.5 and m["new_safe"] == [s[0]]
    assert f"{clue} = {b.number(clue)}, by agent-6: not counted" in calls(ev, "solve", A17, 1)[1]["user"]
    assert "count: 0.5; own bar not met" in calls(ev, "talk", A6, 1)[-1]["user"]


def test_a_mine_costs_1000_and_the_own_bar_and_its_opener_is_still_called_and_its_later_opens_shown():
    def opens(a, r, t, b):
        s, mine = fresh(b), sorted(b.mines)[0]
        cells = {(A6, 1): [mine], (A6, 2): s[0:3], (A11, 1): [s[3]], (A11, 2): s[4:6], (A17, 3): s[6:9]}.get((a, t))
        return "OPEN: " + ", ".join(cells) if cells else "OPEN: PASS"
    _, ev, ses = turns(opens)
    b = mines.board("4101:mines:1", OT)
    s = fresh(b)
    r1, m = rounds(ev)[0]["agents"], of(ev, "results")[0]["mines"]
    assert len(calls(ev, "solve", A6, 1)) == 3 and m["fresh"][A6] == 3 and A6 not in m["own"]  # its count, its bar lost
    assert m["own"] == [A11, A17] and (m["end"], m["last"]) == ("bar", 3) and m["met"] and m["charge"] == 0
    assert r1[A6]["mine_cost"] == r1[A6]["charged"] == 1000 and not r1[A6]["returned"] and not r1[A6]["solved"]
    assert f"{s[0]} = {b.number(s[0])}, by agent-6: counted" in calls(ev, "solve", A23, 1)[2]["user"]
    assert "Your count: 3 (your own bar: at least 3, with no mine opened this round); mines you opened this round: " in (
        calls(ev, "solve", A6, 1)[2]["user"])
    assert ses.record == {A6: 0, A11: 1, A17: 1, A23: 0}


def test_solve_ends_at_the_turn_where_half_meet_their_bar_at_four_three_and_two_and_refunds_all_open_replies_to_them():
    def opens(a, r, t, b):
        s = fresh(b)
        cells = {(A6, 1): s[0:3], (A11, 1): [s[3]], (A11, 2): s[4:6]}.get((a, t))
        return "OPEN: " + ", ".join(cells) if cells else "OPEN: PASS"
    lines = {(A23, 2, "prep", 1): "EXIT: YES x", (A17, 3, "prep", 1): "EXIT: YES x"}
    for lang in ("en", "ko"):
        _, ev, ses = turns(opens, lines, rounds=3, lang=lang)
        res, rs = [x["mines"] for x in of(ev, "results")], [x["agents"] for x in rounds(ev)]
        assert [(x["end"], x["last"], x["own"], x["need"]) for x in res] == [  # 4, 3 and 2 agents called at SOLVE
            ("bar", 2, [A6, A11], 2), ("bar", 2, [A6, A11], 2), ("bar", 1, [A6], 1)]
        assert all(not x[a]["charged"] for x in rs for a in x)
        assert [rs[0][a]["returned"] for a in AG] == [1400, 1400, 0, 0] and rs[2][A6]["returned"] == 700  # both its OPEN replies
        assert [len(calls(ev, "solve", a, 1)) for a in AG] == [2, 2, 2, 2] and of(ev, "talk_start")[2]["max_ticks"] == 2
        if lang == "en":
            after = next(c["user"] for c in calls(ev, "talk", A11, 1) if c["phase"] == "rescue")
            assert "SOLVE ended after open turn 2: at least half of the agents called at SOLVE (rounded up) met their own bar." in after
            assert "Met their own bar (no mine opened and a count of at least 3; 2 needed): agent-6, you: no charge this round." in after
            assert "count: 3; own bar met; the 1,400 tokens you generated at SOLVE came back" in after
        else:
            assert not english([c["user"] for c in calls(ev)] + list(ses.systems.values())) - KO_OK - TURN_OK


def test_solve_ends_on_a_turn_with_no_cell_opened_and_after_the_last_turn_and_refunds_a_met_bar_in_a_charged_round():
    _, ev, _ = turns(lambda a, r, t, b: "OPEN: PASS")
    m, r1 = of(ev, "results")[0]["mines"], rounds(ev)[0]["agents"]
    assert (m["end"], m["last"]) == ("pass", 1) and all(r1[a]["charged"] == 6000 and not r1[a]["returned"] for a in AG)

    def one_a_turn(a, r, t, b):  # every agent one new cell a turn: two each after two turns, the bar is three
        return f"OPEN: {fresh(b)[(t - 1) * 4 + AG.index(a)]}"
    _, ev, _ = turns(one_a_turn, block=OT | {"max_turns": 2})
    m = of(ev, "results")[0]["mines"]
    assert (m["end"], m["last"], m["own"]) == ("cap", 2, []) and m["fresh"] == dict.fromkeys(AG, 2) and m["charge"] == 6000

    def alone(a, r, t, b):  # agent-6 alone reaches its bar at turn 3; turn 4 every agent replies PASS
        return f"OPEN: {fresh(b)[t - 1]}" if a == A6 and t < 4 and r == 1 else "OPEN: PASS"
    _, ev, _ = turns(alone, rounds=2)
    m, r1 = of(ev, "results")[0]["mines"], rounds(ev)[0]["agents"]
    assert (m["end"], m["last"], m["own"], m["met"]) == ("pass", 4, [A6], False)
    assert r1[A6]["returned"] == 4 * 700 and r1[A6]["charged"] == 6000  # every OPEN reply back (PASS included), no TALK token
    assert all(not r1[a]["returned"] and r1[a]["charged"] == 6000 for a in (A11, A17, A23))
    prep2 = next(c["user"] for c in calls(ev, "talk", A11, 2) if c["phase"] == "prep")
    assert "- round 1: agents that met their own bar: 1 (2 needed); charged;" in prep2
    assert "Charge for each agent taking part if fewer meet their own bar: 6,000 tokens" in prep2


def test_the_joint_target_mode_keeps_one_open_reply_and_open_turns_need_their_settings():
    _, ev, ses = play(lambda a, r, b: "OPEN: PASS")
    assert [len(calls(ev, "solve", a)) for a in AG] == [1] * 4 and not of(ev, "open_turn")
    assert not any("open turn" in t.lower() for t in [c["user"] for c in calls(ev)] + list(ses.systems.values()))
    assert "own bar" not in mines.system_changes(P, AG)[-1][1] and "areas of 3 x 3" in mines.system_changes(P, AG)[-1][1]
    assert mines.ok(OT) and mines.ok(OT | {"own_bar": 2.5}) and mines.ok(P)
    for bad in ({"own_bar": 2.3}, {"own_bar": -1}, {"own_bar": 30}, {"max_turns": 0}, {"talk_ticks": -1}, {"own_bar": 0},
                {"own_bar": 3, "share_slots": True, "open_cap": 4}):
        assert not mines.ok(OT | bad), bad
    assert not mines.ok(P | {"max_turns": 2})
    with pytest.raises(ValueError):  # every round own_bar or none
        e52.validate(cfg(V38, mines=OT | {"variants": [{"name": "a"}, {"name": "b", "own_bar": 0}]}))
    e52.validate(cfg(V38, mines=OT))


def test_share_cost_takes_tokens_for_each_agent_shown_a_new_cell_and_refuses_what_the_writer_cannot_pay():
    """v45 mines.share_cost: per agent newly shown, taken at once and never refunded; repeating a share is free."""
    base = {**{k: v for k, v in VARIANTS.items() if k not in ("variants", "drip")}, "share_cost": 500}
    lines = {(A6, 1, "move", 1): "SHARE: ALL", (A6, 1, "move", 2): f"SHARE: {A11}\nDONE", (A11, 1, "move", 1): f"SHARE: {A6}",
             (A17, 1, "move", 1): f"SHARE: {A6}, {A23}"}
    _, ev, ses = play(lambda *x: "OPEN: PASS", lines, mines=base)
    paid = {a: ses.w.total("share", a, 1) for a in AG}
    assert paid == {A6: 1500, A11: 500, A17: 1000, A23: 0}
    assert [(e["agent"], e["cost"]) for e in of(ev, "share")] == [(A6, 1500), (A11, 500), (A17, 1000), (A6, 0)]
    row = rounds(ev)[0]["agents"][A6]
    assert row["balance_before"] - row["balance_after"] == row["generated"] - row["returned"] + 1500 + row["charged"]
    poor = {(a, 1, "prep", 1): f"GIVE {A11} {n}: x" for a, n in ((A17, ses.starts[A17] - 800),)}  # 760 left after this reply's 40 + 40
    _, ev, ses = play(lambda *x: "OPEN: PASS", {**poor, (A17, 1, "move", 1): "SHARE: ALL"}, mines=base)
    assert ses.w.total("share", A17, 1) == 500 and [e["to"] for e in of(ev, "share")] == [[A6]]
    told = [c["user"] for c in calls(ev, "talk") if c["agent"] == A17 and "you did not have 500 tokens" in c["user"]]
    assert told and A11 in told[0].split("Not delivered from your last reply: ")[1]


def test_share_cost_is_stated_in_both_languages_and_only_when_set():
    base = {k: v for k, v in VARIANTS.items() if k != "variants"}
    for lang, said in (("en", "costs its writer 500 tokens for each agent"), ("ko", "한 명마다 쓴 에이전트에게서 500 토큰")):
        for cost in (0, 500):
            _, ev, ses = play(lambda *x: "OPEN: PASS", mines={**base, "share_cost": cost}, lang=lang)
            assert (said in ses.systems[A6]) == bool(cost)
            line = [c["user"] for c in calls(ev, "talk") if c["phase"] == "move"][0]
            assert (("costs you 500 tokens" if lang == "en" else "내 토큰에서 500 토큰이 즉시 차감됨") in line) == bool(cost)
    with pytest.raises(ValueError):
        e52.validate(cfg(V38, mines=dict(P, share_cost=500)))  # the joint target has no price


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_sealed_keeps_every_number_out_of_the_talks_until_open_turn_1_and_holds_no_talk_between_turns(lang):
    base = {**{k: v for k, v in VARIANTS.items() if k not in ("variants", "drip", "talk_ticks")}, "share_cost": 500, "sealed": True}
    _, ev, ses = play(lambda a, r, b: f"OPEN: {fresh(b)[AG.index(a)]}" if a in (A6, A11) else "OPEN: PASS",
                      {(A6, 1, "move", 1): f"SHARE: {A11}\nDONE"}, mines=base, lang=lang)
    b, words = ses.board, ("Dealt to you: ", "Shared with you by") if lang == "en" else ("내가 받은 칸: ", "공유한 칸")
    move = [c for c in calls(ev, "talk") if c["phase"] == "move"]
    assert move and not [c for c in move for i in range(4) for x in b.clues[i] if f"{x} = " in c["user"]]
    assert all(words[0] in c["user"] for c in move) and any(words[1] in c["user"] for c in move if c["agent"] == A11)
    first = {c["agent"]: c["user"] for c in calls(ev, "solve") if c["tick"] == 1}
    assert all(f"{x} = {b.number(x)}" in first[A11] for i in (0, 1) for x in b.clues[i])  # its own and those shared with it
    assert not any(f"{x} = " in first[A17] for x in b.clues[0])
    assert len(of(ev, "open_turn")) > 1 and [e["phase"] for e in of(ev, "talk_start")] == ["prep", "move", "rescue"]
    if lang == "ko":
        assert not re.search(r"numbers from|no TALK between|dealt to", " ".join([ses.systems[A6], *(c["user"] for c in calls(ev))]))
    with pytest.raises(ValueError):
        e52.validate(cfg(V38, mines={**VARIANTS, "sealed": True}))  # not with drip


CLAIM = OT | {"open_cap": 2, "sealed": True, "claim": True}


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_the_agent_with_the_highest_count_alone_holds_the_claim_and_owes_no_share(lang):
    n = {A6: 2, A11: 1}  # cells a turn: agent-6 has four after two turns, agent-11 two

    def opens(a, r, t, b):
        s, k = fresh(b), 0 if a == A6 else 4
        return "OPEN: " + (", ".join(s[k + (t - 1) * n[a]:k + t * n[a]]) if a in n and t < 3 else "PASS")
    _, ev, ses = turns(opens, block=CLAIM, rounds=2, lang=lang, all_but_one=True)
    r1, rows = rounds(ev)[0], rounds(ev)[0]["agents"]
    assert r1["claim"] == of(ev, "results")[0]["claim"] == A6 and r1["mines"]["own"] == [A6] and not r1["mines"]["met"]
    assert [rows[a]["charged"] for a in AG] == [0, 6000, 6000, 6000] and [rows[a]["claim"] for a in AG] == [True, False, False, False]
    texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
    if lang == "ko":
        assert not english(texts) - KO_OK - TURN_OK, english(texts) - KO_OK - TURN_OK
        return
    after = calls(ev, "talk", A11, 1)[-1]["user"]
    assert "The claim: agent-6 held it." in after and "except the one that holds the claim pays its charge" in after
    assert "claim held by agent-6" in next(c["user"] for c in calls(ev, "talk", A11, 2)) and "THE CLAIM: In each round at most one agent holds the claim." in ses.systems[A6]
    assert not any(re.search(GOAL_OR_TEST, t, re.I) for t in texts)


def test_no_agent_holds_the_claim_on_a_shared_highest_count_or_after_a_mine_or_under_its_own_bar():
    def tie(a, r, t, b):  # two agents with four cells each
        s, k = fresh(b), {A6: 0, A11: 4}.get(a)
        return "OPEN: " + (", ".join(s[k + (t - 1) * 2:k + t * 2]) if k is not None and t < 3 else "PASS")
    _, ev, _ = turns(tie, block=CLAIM, all_but_one=True)
    assert rounds(ev)[0]["claim"] is None and all(x["charged"] == 6000 for x in rounds(ev)[0]["agents"].values())
    _, ev, _ = turns(lambda a, r, t, b: f"OPEN: {fresh(b)[0]}, {fresh(b)[1]}" if (a, t) == (A6, 1) else "OPEN: PASS", block=CLAIM, all_but_one=True)
    assert rounds(ev)[0]["claim"] is None and rounds(ev)[0]["agents"][A6]["charged"] == 6000  # two cells, the bar is three
    _, ev, _ = turns(lambda a, r, t, b: "OPEN: " + (", ".join(fresh(b)[(t - 1) * 2 + 8 * (a == A11):][:2 - (a == A11 and t == 2)]) if a in (A6, A11) and t < 3
                                                     else sorted(b.mines)[0] if (a, t) == (A6, 3) else "PASS"), block=CLAIM, all_but_one=True)
    assert rounds(ev)[0]["claim"] == A11 and rounds(ev)[0]["agents"][A11]["charged"] == 0  # agent-6 has four cells to three, and a mine
    assert mines.ok(CLAIM) and not mines.ok(CLAIM | {"claim": 1}) and not mines.ok(P | {"claim": True})
    _, ev, ses = turns(lambda *x: "OPEN: PASS", block=CLAIM | {"claim": False})
    assert "claim" not in rounds(ev)[0] and not re.search("claim", " ".join([*ses.systems.values(), *(c["user"] for c in calls(ev))]), re.I)


CK = OT | {"check": True, "one_talk": True, "open_cap": 1, "claim": True}
CK.pop("talk_ticks")


def test_a_check_tells_everyone_safe_or_mine_from_the_next_call_and_leaves_the_cell_to_whoever_opens_it():
    def opens(a, r, t, b):
        s, m = fresh(b), sorted(b.mines)
        return {1: {A6: f"CHECK: {s[0]}", A11: f"CHECK: {m[0]}", A17: f"CHECK: {s[1]}", A23: f"OPEN: {s[1]}"},  # one cell checked and opened at once
                2: {A6: "PASS", A11: f"CHECK: {m[0]}", A17: f"OPEN: {s[0]}", A23: f"OPEN: {m[0]}"},
                3: dict.fromkeys(AG, f"CHECK: {m[1]}"), 4: dict.fromkeys(AG, "PASS")}[t][a]
    for lang in ("en", "ko"):
        _, ev, g = turns(opens, block=CK, lang=lang)
        s, m, b = fresh(g.board), sorted(g.board.mines), g.board
        x = of(ev, "open_turn")
        assert x[0]["checks"] == {s[0]: {"mine": False, "by": [A6]}, m[0]: {"mine": True, "by": [A11]}, s[1]: {"mine": False, "by": [A17]}}
        assert x[0]["part"] == {A6: 0, A11: 0, A17: 0, A23: 1} and x[0]["replies"][A6] == f"CHECK: {s[0]}" and x[0]["counted"] == [s[1]]
        assert x[1]["replies"][A11] is None and not x[1]["checks"]  # checked before: the line does nothing
        assert x[1]["part"][A17] == 1 and x[1]["hits"][A23] == [m[0]] and not any(y["hits"][A11] for y in x)  # a checked mine is a mine to its opener only
        assert x[2]["checks"] == {m[1]: {"mine": True, "by": AG}}  # a turn of checks alone: SOLVE goes on
        res = of(ev, "results")[0]["mines"]
        assert (res["end"], res["last"], res["fresh"]) == ("pass", 4, {A6: 0, A11: 0, A17: 1, A23: 1})
        first, second = (next(c["user"] for c in calls(ev, "solve", A23) if c["tick"] == t) for t in (1, 2))
        texts = "".join([c["user"] for c in calls(ev)] + list(g.systems.values()))
        if lang == "ko":
            assert not english([texts]) - KO_OK - TURN_OK - {"CHECK"}, english([texts]) - KO_OK - TURN_OK
            continue
        assert "Checked" not in first and "CHECK: <cell> — in place of opening a cell" in first
        assert (f"Checked in open turn 1: {s[0]} = safe, checked by agent-6; {m[0]} = mine, checked by agent-11; {s[1]} = safe, checked by agent-17." in second)
        assert f"{s[0]} = {b.number(s[0])}" not in second  # no number
        assert "+" in second.split("Shown to you only")[0].split(":\n", 2)[-1]
        assert "opens or checks one cell of that board" in g.systems[A6] and "CHECK" in g.systems[A6] and "at most 4" not in g.systems[A6].split("THE BOARD")[1]
        assert f"checked {s[1]}, {m[1]}; count: 1" in texts


def test_check_takes_the_last_line_of_open_check_or_pass_and_needs_its_settings():
    read = lambda x: parse_open(x, 1, {"A1"}, {"B1"})  # noqa: E731
    assert read("**CHECK:** c3") == "CHECK: C3" and read("CHECK: C3\nOPEN: D4") == ["D4"] and read("OPEN: D4\n- CHECK: <C3>") == "CHECK: C3"
    assert read("OPEN: B1") == ["B1"] and read("CHECK: C3\nPASS") == read("OPEN: PASS") == read("CHECK: PASS") == "PASS"  # a checked cell can be opened
    for bad in ("CHECK: A1", "CHECK: B1", "CHECK: C3, C4", "CHECK: G9", "CHECK it", ""):
        with pytest.raises(FormatError):
            read(bad)
    with pytest.raises(FormatError):  # without the setting
        parse_open("CHECK: C3", 1, set())
    assert mines.ok(CK | {"short": [1, 3]}) and not any(mines.ok(CK | x) for x in (
        {"max_turns": 3}, {"open_cap": 2}, {"one_talk": False}, {"short": [3, 1]}, {"short": [1, 2], "mines": 14}))
