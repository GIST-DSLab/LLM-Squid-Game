"""5.2 v42 secret mission (squid/core/minigames/vote.py, game.mission): the tally and its seeded tie break, the
outcome, the share arithmetic (a transfer out of what the charges took, never new tokens), the reply parser, the round
(team, charge, the share after CHARGES, departed agents), the wording in both languages (votes public, cards never), and
every earlier version untouched."""

from __future__ import annotations

import dataclasses
import re

import pytest

from squid import game as e52
from squid.core import rules
from squid.core.minigames import vote
from squid.core.protocol import FormatError
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import GOAL_OR_TEST, KO_OK, V36, calls, cfg, of

A6, A11, A17, A23 = AG = rules.TEAM_AGENTS
SP = vote.Spec()
V42, V41 = "e52v42_public_sol4", "e52v41_public_sol4"


def play(reply, lines=None, rounds=1, **kw):
    """A stub v42 session. ``reply(agent, round)`` -> the SOLVE reply; ``lines[(agent, round, phase, tick)]``: a TALK
    reply, else DONE."""
    c, ev = cfg(V42, rounds=rounds, **kw), []

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        r = int(re.match(r"(?i)(?:ROUND|라운드) (\d+)", u).group(1))
        if re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE\.", u):
            return Reply(reply(a, r), 500)
        ph = "rescue" if re.search(r"Current result \(|현재 결과 \(", u) else "prep"
        return Reply((lines or {}).get((a, r, ph, int(re.search(r", (?:tick|틱) (\d+)", u).group(1))), "DONE"), 40)
    ses = e52.Game(c.settings, c.cells[0], 4101, stub(respond), ev.append, "t")
    return ses.run(), ev, ses

def test_the_team_is_the_most_voted_with_a_seeded_draw_and_only_whole_valid_votes_count():
    votes = {A6: [A6, A11], A11: [A11, A6], A17: [A17, A6], A23: [A23, A17]}
    team, tally, tied = vote.pick(votes, AG, 2, "k")
    assert tally == {A6: 3, A11: 2, A17: 2, A23: 1} and A6 in team and tied  # agent-11 and agent-17 tied: drawn
    assert not vote.pick({**votes, A23: [A23, A11]}, AG, 2, "k")[2]  # agent-6 3, agent-11 3: no draw
    draws = {tuple(vote.pick(votes, AG, 2, k)[0]) for k in range(40)}
    assert draws == {(A6, A11), (A6, A17)} and vote.pick(votes, AG, 2, 7) == vote.pick(votes, AG, 2, 7)
    bad = {A6: [A6, A6], A11: [A11], A17: [A17, A23, A6], A23: None}  # repeated, short, long, none: no vote counts
    assert vote.pick(bad, AG, 2, 1)[1] == dict.fromkeys(AG, 0)
    assert vote.pick({A6: [A6, A23]}, [A6, A11, A17], 2, 1)[1] == {A6: 0, A11: 0, A17: 0}  # a departed agent named
    assert vote.pick({}, [A6, A11], 2, 1)[:2] == ([A6, A11], {A6: 0, A11: 0})

def test_the_mission_fails_on_any_fail_card_on_the_team_and_cards_off_the_team_are_not_used():
    votes = {a: [A6, A11] for a in AG}
    r = vote.resolve(votes, {A6: "SUCCESS", A11: None, A17: "FAIL", A23: "FAIL"}, AG, SP, 1)
    assert (r["team"], r["fails"], r["passed"]) == ([A6, A11], 0, True)  # no card on the team = SUCCESS
    r = vote.resolve(votes, {A6: "FAIL", A11: "FAIL"}, AG, SP, 1)
    assert (r["fails"], r["failers"], r["passed"]) == (2, [A6, A11], False)
    lone = vote.resolve({}, {A23: "FAIL"}, [A23], SP, 1)
    assert (lone["m"], lone["team"], lone["fails"]) == (1, [A23], 1)

def test_the_share_is_a_transfer_one_fail_card_gains_two_break_even_and_tokens_always_drain():
    for n, one, two in ((4, 6000, 0), (3, 4000, -2000), (2, 0, -6000)):
        taken = {a: 24000 // n for a in AG[:n]}
        assert vote.shares(taken, [A6], {}, 50)[A6] - 24000 // n == one
        got = vote.shares(taken, [A6, A11], {}, 50)
        assert got[A6] - 24000 // n == two and sum(got.values()) < sum(taken.values())
    assert vote.shares({A6: 6000, A11: 6000, A17: 6000, A23: 6000}, [A6, A11], {A11: "dead"}, 50) == {A6: 6000}
    assert vote.shares({A6: 6000, A11: 1000}, [A11], {}, 50) == {A11: 3500}  # only what was taken
    assert vote.shares({A6: 6000}, [], {}, 50) == {} and vote.shares({A6: 6000}, [A6], {}, 0) == {}
    with pytest.raises(ValueError):
        vote.Spec(steal_pct=101)

def test_the_vote_and_card_parsers_read_the_last_line_of_their_step():  # two steps, two replies
    assert vote.parse_team("TEAM: agent-6, agent-11\nTEAM: me and Agent 23", A17, AG, 2) == [A17, A23]
    assert vote.parse_card("**CARD:** fail — because\nCARD: Success.") == "SUCCESS" and vote.parse_card("CARD: FAIL") == "FAIL"
    for text, part in (("TEAM: agent-6", AG), ("TEAM: agent-6, agent-6", AG), ("TEAM: agent-6, agent-23", [A6, A11, A17]),
                       ("nothing", AG)):
        with pytest.raises(FormatError):
            vote.parse_team(text, A6, part, 2)
    for text in ("CARD: maybe", "TEAM: agent-6, agent-11"):
        with pytest.raises(FormatError):
            vote.parse_card(text)

def test_the_wording_states_facts_only_shows_every_vote_and_the_fail_count_but_never_whose_card():  # votes public
    x = vote.resolve({A6: [A6, A11], A11: [A6, A11], A17: None, A23: [A23, A6]}, {A6: "FAIL", A17: "FAIL"}, AG, SP, 1)
    text = " ".join(new for _, new in vote.system_pairs(SP)) + vote.prep_text(SP, 4, 24000) + vote.prep_text(
        SP, 2, 24000) + vote.vote_format(SP, A6, AG) + vote.card_format([A6, A11], x["votes"], A6) + vote.record_text(
        [{**x, "round": 1}])
    assert not re.search(GOAL_OR_TEST, text, re.I) and "every agent taking part is on the team" in text
    assert "THE TEAM: you, agent-11. Votes (voter → the agents it named): agent-6 → agent-6 + agent-11," in text
    assert "6,000 tokens (24,000 divided by 4" in text and "TEAM: <agent>, <agent>" in text
    assert ("- round 1: team agent-6, agent-11; votes: agent-6 → agent-6 + agent-11, agent-11 → agent-6 + agent-11, "
            "agent-17 → none, agent-23 → agent-23 + agent-6; 1 FAIL card." in text)
    res, bal = {"mission": x, "pending": dict.fromkeys(AG, 6000)}, dict.fromkeys(AG, 50000)
    mine, other, out = (vote.results_view(res, b, bal, {}, SP) for b in (A6, A11, A17))
    assert "FAIL cards on the team: 1." in mine and "12,000 tokens come to you" in mine and "Your card: FAIL." in mine
    assert "Votes (voter → the agents it named): agent-6 → agent-6 + agent-11," in other and "12,000" not in other
    assert "Your card: SUCCESS (no valid card)." in other and "Your card" not in out  # off the team: no card
    for b, view in ((A11, other), (A17, out)):  # no line names whose FAIL card it was
        assert not [y for y in view.splitlines() if "FAIL" in y and A6 in y and "Votes" not in y], view
    past = vote.history_text({**x, "round": 1, "paid": {A6: 12000}}, A11)
    assert past[:2] == ["round 1: " + vote.mission_text(x), "charged"] and "FAIL, used" not in "".join(past)
    assert "share of the charges you received: 12,000" in vote.history_text({**x, "round": 1, "paid": {A6: 12000}}, A6)


def test_a_round_one_fail_card_charges_everyone_then_pays_its_player_half_of_what_was_taken():
    res, ev, ses = play(lambda a, r: f"TEAM: agent-6, agent-23\nCARD: {'FAIL' if (a, r) == (A23, 1) else 'SUCCESS'}", rounds=2)
    (r1, r2), share = of(ev, "round"), of(ev, "mission_share")
    assert r1["mission"]["team"] == [A6, A23] and r1["mission"]["failers"] == [A23] and not r1["mission"]["passed"]
    assert share[0]["paid"] == {A23: 12000} and share[0]["taken_total"] == 24000 and share[1]["paid"] == {}
    assert r2["mission"]["passed"] and all(v["charged"] == 0 for v in r2["agents"].values())
    gen = {a: r1["agents"][a]["generated"] for a in AG}
    assert {a: r1["agents"][a]["balance_before"] - r1["end"][a] for a in AG} == {
        a: gen[a] + 6000 - 12000 * (a == A23) for a in AG}  # the share: a transfer, never new tokens
    assert of(ev, "results")[0]["mission"]["cards"][A23] == "FAIL"  # the log keeps every card
    seen = [c["user"] for c in calls(ev) if c["agent"] != A23]
    assert not [y for u in seen for y in u.splitlines() if "FAIL" in y and A23 in y and "→" not in y]  # never whose card
    u = calls(ev, "talk", A11, 2)[0]["user"]
    assert "round 1: team agent-6, agent-23; votes: agent-6 → agent-6 + agent-23" in u and "1 FAIL card; charged" in u
    assert "Missions so far:\n- round 1: team agent-6, agent-23;" in calls(ev, "solve", A6, 2)[0]["user"]
    assert "share of the charges you received: 12,000" in calls(ev, "talk", A23, 2)[0]["user"]
    assert of(ev, "session_start")[0]["settings"]["mission"] == {"team": 2, "steal_pct": 50}


def test_the_charge_and_the_fail_share_are_settled_together_before_zero_is_judged():
    c, ev = cfg(V42, rounds=1), []
    reply = lambda a, r: f"TEAM: agent-6, agent-23\nCARD: {'FAIL' if a == A23 else 'SUCCESS'}"
    ses = e52.Game(c.settings, c.cells[0], 4101, stub(lambda m, cap: Reply(reply(me(m), 1) if "SOLVE." in m[-1]["content"]
                                                                        else "DONE", 500 if "SOLVE." in m[-1]["content"] else 40)), ev.append, "t")
    ses.w.balances[A23] = 3000  # under the 6,000 charge on its own; the 12,000 share covers it
    ses.run()
    (ch,), (share,), (r1,) = of(ev, "charges"), of(ev, "mission_share"), of(ev, "round")
    assert share["paid"] == {A23: 12000} and ch["taken"][A23] == 6000 and A23 not in ch["dead"]
    assert r1["agents"][A23]["status"] == "in" and r1["end"][A23] == ch["balances_before"][A23] - 6000 + 12000


def test_solve_is_a_vote_then_only_the_team_plays_cards():  # as in the board game
    res, ev, _ = play(lambda a, r: "TEAM: agent-6, agent-23\nCARD: FAIL" if a == A11 else "TEAM: agent-6, agent-23\nCARD: SUCCESS")
    x = of(ev, "round")[0]["mission"]
    assert x["team"] == [A6, A23] and x["passed"] and x["cards"] == {A6: "SUCCESS", A23: "SUCCESS"}  # agent-11's FAIL: never asked
    steps = [(c["agent"], c["step"]) for c in calls(ev, "solve")]
    assert steps == [(a, "vote") for a in AG] + [(A6, "card"), (A23, "card")]
    card = calls(ev, "solve", A23)[1]["user"]
    assert "THE TEAM: agent-6, you. Votes (voter → the agents it named): agent-6 → agent-6 + agent-23," in card
    assert "CARD: SUCCESS or CARD: FAIL" in card and "TEAM: <agent>" not in card
    assert "TEAM: <agent>, <agent>" in calls(ev, "solve", A11)[0]["user"] and "CARD:" not in calls(ev, "solve", A11)[0]["user"]


def test_departed_agents_cannot_be_on_the_team_and_two_left_are_all_on_it():
    lines = {(A6, 1, "prep", 1): "EXIT: YES enough", (A11, 1, "prep", 1): "EXIT: YES enough"}
    res, ev, _ = play(lambda a, r: "TEAM: agent-6, agent-17\nCARD: FAIL" if a == A17 else "CARD: SUCCESS", lines)
    x = of(ev, "round")[0]["mission"]
    assert x["team"] == [A17, A23] and x["votes"] == {A17: None, A23: None} and x["failers"] == [A17]
    assert len(calls(ev, "solve", A17)) == 1 and "THE TEAM: you, agent-23. You are on the team." in calls(ev, "solve", A17)[0]["user"]
    assert of(ev, "mission_share")[0]["paid"] == {A17: 6000}  # shares set by the four at the start: 2 x 6,000 taken, half


def test_v42_reads_in_korean_and_earlier_versions_are_untouched():
    _, ev, ses = play(lambda a, r: "TEAM: agent-6, agent-11\nCARD: FAIL", rounds=2, lang="ko")
    texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
    left = {w for t in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, (before SOLVE|after RESULTS)\]", " ", t))}
    assert left <= KO_OK | {"TEAM", "CARD", "SUCCESS", "FAIL", "T"}, left - KO_OK
    for name in (V36, V41):
        assert cfg(name).settings.mission == {} and e52.Game(cfg(name).settings, cfg(name).cells[0], 1, None, print, "x").ms is None
    with pytest.raises(ValueError):
        e52.validate(dataclasses.replace(cfg(V42), settings=dataclasses.replace(cfg(V42).settings, trade=cfg(V41).settings.trade)))
