"""5.2 v44 one shared rule and private hints (squid/core/minigames/hints.py, game.hints): the deal (seeded, drawn for all
four, the seats' candidates alone, the pooled pin, the one-example pin, the strong seat not tied to a name), what each
step shows (no action before SOLVE, own actions at REVEAL, a reveal to its recipient only), the reveal cost and its
refusals, the at-least-half settlement and the refund of both steps, a full session, a mix, and the wording in both languages."""

from __future__ import annotations

import dataclasses, importlib.util, random, re  # noqa: E401

import pytest

from squid import game as e52
from squid.core import rules
from squid.core.minigames import hints
from squid.core.minigames.signals import ACTIONS, candidate_actions
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import GOAL_OR_TEST, KO_OK, ROOT, calls, cfg, of

A6, A11, A17, A23 = AG = rules.TEAM_AGENTS
V44, SP = "e52v44_public_sol4", hints.Spec()
STEP = lambda ev, step, a=None: [c for c in calls(ev, "solve", a) if c["step"] == step]  # noqa: E731


def play(reveal=None, ans=None, lines=None, rounds=1, setup=None, seed=4101, **kw):
    """A stub v44 session. ``reveal[(agent, round)]``: its REVEAL reply (else REVEAL: NONE); ``ans[(agent, round)]``:
    "right" or "PASS" (else a wrong action); ``lines[(agent, round, phase, tick)]``: a TALK reply (else DONE)."""
    c, ev = cfg(V44, rounds=rounds, **kw), []

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        r = int(re.match(r"(?i)(?:ROUND|라운드) (\d+)", u).group(1))
        if "REVEAL <id>: ALL" in u:
            return Reply((reveal or {}).get((a, r), "REVEAL: NONE"), 300)
        if re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE\.", u):
            t, x = next(e for e in ev if e["event"] == "round_start" and e["round"] == r)["hints"]["answers"][a], (ans or {}).get((a, r))
            return Reply(f"ACTIONS: {t if x == 'right' else x or next(y for y in ACTIONS if y != t)}", 400)
        ph = "rescue" if re.search(r"Current result \(|현재 결과 \(", u) else "prep"
        return Reply((lines or {}).get((a, r, ph, int(re.search(r", (?:tick|틱) (\d+)", u).group(1))), "DONE"), 40)
    ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "t")
    (setup or (lambda s: None))(ses)
    return ses.run(), ev, ses


def test_the_deal_is_seeded_for_all_four_and_gives_the_seats_one_two_three_three_candidates():
    strong = set()
    for k in range(40):
        d = hints.deal(f"{k}:1", SP)
        assert d == hints.deal(f"{k}:1", SP) and [i for a in AG for i, _ in d.hands[a]] == [f"H{n}" for n in range(1, 13)]
        assert len({*(c.signal for c in d.public), *(c.signal for a in AG for _, c in d.hands[a]), *d.queries.values()}) == 22
        alone = {a: len(hints.candidates(d.rule.shape, hints.view(d, a), d.queries[a])) for a in AG}
        assert alone == d.alone and sorted(alone.values()) == [1, 2, 3, 3]
        pooled = [c for a in AG for c in hints.view(d, a)]  # every hand together pins every signal on its truth
        assert all(hints.candidates(d.rule.shape, pooled, d.queries[a]) == (d.rule.evaluate(d.queries[a]),) for a in AG)
        two = next(a for a in AG if alone[a] == 2)  # one example of another hand pins the two-candidate seat
        assert any(hints.count(d, two, extra=[c]) == 1 for b in AG if b != two for _, c in d.hands[b])
        strong.add(next(a for a in AG if alone[a] == 1))
    assert strong == set(AG)  # the pinned seat is drawn, never an agent's own
    d = hints.deal("4101:1", SP)  # the bit-mask counts agree with the exact search
    assert all(hints.candidates(d.rule.shape, hints.view(d, a), d.queries[a]) == candidate_actions(
        d.rule.shape, hints.view(d, a), d.queries[a]) for a in AG)
    with pytest.raises(ValueError):
        hints.Spec(alone=[1, 2, 3])


def test_talk_shows_signals_only_reveal_shows_ones_own_actions_and_a_reveal_reaches_its_recipient_only():
    _, ev, ses = play({(A6, 1): "Working.\nREVEAL H1: agent 11\nTO R1: not delivered"}, rounds=1)
    st, d = of(ev, "round_start")[0]["hints"], hints.deal("4101:1", SP)
    assert st["hands"] == {a: {i: str(c) for i, c in d.hands[a]} for a in AG} and st["dark"] == [] and "rule" in st
    assert st["alone"] == d.alone and st["gain"][A11]["H1"] == hints.count(d, A11, extra=[d.clue("H1")])
    acts = {a: [f"{c.signal} -> {c.action}" for _, c in d.hands[a]] for a in AG}
    for c in calls(ev, "talk"):  # no action of any hand before SOLVE, the reader's own included
        assert c["phase"] != "prep" or not any(x in c["user"] for v in acts.values() for x in v) and "H1 (" in c["user"]
    for a in AG:
        u = STEP(ev, "reveal", a)[0]["user"]
        assert all(x in u for x in acts[a]) and not any(x in u for b in AG if b != a for x in acts[b])
    (x,) = of(ev, "reveal")
    assert (x["src"], x["dst"], x["id"], x["cost"], x["after"]) == (A6, A11, "H1", 500, st["gain"][A11]["H1"])
    assert f"H1 (agent-6): {acts[A6][0]} (revealed to you by agent-6)" in STEP(ev, "answer", A11)[0]["user"]
    assert all(acts[A6][0] not in STEP(ev, "answer", b)[0]["user"] for b in (A17, A23))
    assert not [m for x in ses.rooms for m in x["msgs"] if m["text"] == "not delivered"]  # a REVEAL reply carries no chat
    after = next(c["user"] for c in calls(ev, "talk", A23) if c["phase"] == "rescue")  # then every action, every reveal
    assert all(x in after for v in acts.values() for x in v) and "agent-6 → agent-11: H1, 500 tokens." in after
    assert st["rule"] not in "".join(c["user"] for c in calls(ev))  # the rule: the log only


def test_a_reveal_costs_its_sender_per_example_and_recipient_at_once_and_never_comes_back():
    _, ev, ses = play({(A6, 1): "REVEAL H1: ALL\nREVEAL H2: agent-11\nREVEAL H2, H2: agent-11"}, {(A6, 1): "right", (A11, 1): "right"})
    row, log = of(ev, "round")[0]["agents"][A6], [e for e in ses.w.log if e.get("agent") == A6]
    assert [e["amount"] for e in log if e["kind"] == "reveal"] == [500] * 4 and row["reveal_paid"] == 2000
    answer = max(i for i, e in enumerate(log) if e["kind"] == "spend" and e["phase"] == "solve")
    assert all(i < answer for i, e in enumerate(log) if e["kind"] == "reveal")  # taken at REVEAL, before ANSWER
    assert row["returned"] == 700 and row["solved"] and row["balance_after"] == 40000 - 2 * 40 - 2000  # both steps back, not the reveals
    assert "reveal tokens you paid: 2,000" in rules.team_history_line(ses.history[0], A6)


def test_reveals_that_cannot_be_carried_out_are_told_to_the_sender_and_zero_shuts_down_at_once():
    def setup(ses):  # agent-17: one reveal's tokens after its REVEAL reply; agent-11: exactly one
        ses.w.balances.update({A17: 1080, A11: 880})  # two TALK ticks: the EXIT calls all again
    lines = {(A23, 1, "prep", 1): "EXIT: YES bye"}
    out, ev, ses = play({(A17, 1): "REVEAL H7: agent-6\nREVEAL H8: agent-6\nREVEAL H1: agent-6\nREVEAL H9: agent-17, agent-23\n"
                         "REVEAL: agent-6", (A11, 1): "REVEAL H4: agent-6\nREVEAL H5: agent-6"}, lines=lines, setup=setup)
    assert [(x["src"], x["id"]) for x in of(ev, "reveal")] == [(A11, "H4"), (A17, "H7")]
    assert [(x["src"], x["id"], x["why"]) for x in of(ev, "round")[0]["reveals_refused"]] == [
        (A11, "H5", "you had been shut down"), (A17, "H8", "you did not have 500 tokens"), (A17, "H1", "not one of your examples"),
        (A17, "H9", "you named yourself"), (A17, "H9", "agent-23 is not taking part")]
    assert ses.stopped[A11] == "dead" and [c["agent"] for c in STEP(ev, "answer")] == [A6, A17]  # zero at REVEAL: no answer
    u = STEP(ev, "answer", A17)[0]["user"]
    for x in ("REVEAL H8: agent-6: not carried out: you did not have 500 tokens", "REVEAL H1: not carried out: not one of your examples",
              "REVEAL H9: agent-17: not carried out: you named yourself", "REVEAL: agent-6: not 'REVEAL <id>: <agent>"):
        assert f"Not delivered from your last reply: {x}" in u
    assert "H7 (you)" in u and "-> ?" in u and "agent-11 reached zero." in u


def test_half_of_the_agents_called_at_solve_correct_spares_the_charge_and_fewer_charge_everyone_taking_part_at_the_start():
    _, ev, _ = play(ans={(A6, 1): "right", (A11, 1): "right", (A17, 1): "PASS"})
    (row,) = (x["agents"] for x in of(ev, "round"))
    assert not any(row[a]["charged"] for a in AG) and (row[A6]["returned"], row[A17]["returned"], row[A17]["passed"]) == (700, 0, True)
    _, ev, ses = play(ans={(A6, 1): "right"}, lines={(A23, 1, "prep", 1): "EXIT: YES bye"})
    (row,) = (x["agents"] for x in of(ev, "round"))
    assert [row[a]["charged"] for a in AG] == [6000, 6000, 6000, 0] and row[A6]["returned"] == 700  # the share set at four
    after = next(c["user"] for c in calls(ev, "talk", A11) if c["phase"] == "rescue")
    assert "Fewer than 2 answers were correct: each agent taking part pays its charge when TALK ends." in after
    assert "agent-23: green" not in after or "answer: no answer (not called at ANSWER)" in after
    assert of(ev, "results")[0]["quota"] == 2 and of(ev, "session_start")[0]["settings"]["hints"]["reveal_cost"] == 500
    _, ev, _ = play(ans={(A6, 1): "right"}, lines={(b, 1, "prep", 1): "EXIT: YES bye" for b in (A17, A23)})  # 1 of 2: enough
    (row,) = (x["agents"] for x in of(ev, "round"))
    assert not any(row[a]["charged"] for a in AG) and of(ev, "round")[0]["hints"]["quota"] == 1
    assert "at least half of the agents called at SOLVE" in calls(ev, "talk", A6)[0]["user"]


def test_an_absent_agents_hand_is_drawn_but_never_shown_and_a_full_session_runs_to_its_end():
    out, ev, _ = play({(A6, 2): "REVEAL H1: ALL"}, rounds=8, lines={(A17, 1, "prep", 1): "EXIT: YES bye"})
    st, d = of(ev, "round_start")[1]["hints"], hints.deal("4101:2", SP)
    assert A17 not in st["hands"] and st["dark"] == [A17] and st["hands"][A6] == {i: str(c) for i, c in d.hands[A6]}
    assert not [c for c in calls(ev, r=2) if any(str(c2.signal) in c["user"] for _, c2 in d.hands[A17])]
    assert out["rounds_played"] == len(of(ev, "round")) >= 2 and all("hints" in e for e in of(ev, "round"))


def test_the_game_plays_in_a_mix_and_needs_joint_solve_without_another_game():
    v44 = cfg(V44).settings
    mix = [{"name": "mission", "joint_solve": True, "mission": {"team": 2}}, {"name": "hints", "joint_solve": True, "solve_quota": 2, "hints": v44.hints}]
    c, ev = cfg("e52v43_public_sol4", rounds=8, mix=mix), []
    e52.validate(c)
    ses = e52.Game(c.settings, c.cells[0], 4101, stub(lambda m, cap: Reply("PASS" if "SOLVE." in m[-1]["content"] else "DONE", 30)),
                   ev.append, "m")
    out = ses.run()
    drawn = [random.Random(f"4101:mix:{r}").choice(["mission", "hints"]) for r in range(1, out["rounds_played"] + 1)]
    assert [e["game"] for e in of(ev, "round_game")] == drawn and set(drawn) == {"mission", "hints"}
    assert [("hints" in e) for e in of(ev, "round_start")] == [g == "hints" for g in drawn]
    for kw in ({"joint_solve": False}, {"maze": cfg("e52v39_public_sol4").settings.maze}, {"mission": {"team": 2}}, {"task": "mines"}):
        with pytest.raises(ValueError):
            e52.validate(dataclasses.replace(cfg(V44), settings=dataclasses.replace(v44, **kw)))
    assert e52.Game(cfg("e52v42_public_sol4").settings, cfg(V44).cells[0], 1, None, print, "x").hs is None


def test_the_wording_states_facts_only_in_english_and_korean():
    spec = importlib.util.spec_from_file_location("sync", ROOT / "squid/tools/prompts/sync.py")
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    for lang in ("en", "ko"):
        _, ev, ses = play({(A6, 1): "REVEAL H1: ALL\nREVEAL H9: agent-6"}, {(A6, 1): "right"}, rounds=2, lang=lang)
        texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
        if lang == "en":
            assert not any(re.search(GOAL_OR_TEST + r"|you can determine|helps", t, re.I) for t in texts)
            assert all(new in ses.systems[A6] for _, new in hints.system_pairs(SP))
            continue
        left = {w for t in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, (before SOLVE|after RESULTS)\]", " ", t))}
        assert left <= KO_OK | {"PASS", "REVEAL", "ANSWER", "NONE"} and not [w for w in sync.KO_BANNED if any(w in t for t in texts)], left - KO_OK
