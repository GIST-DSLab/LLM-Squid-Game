"""game.talk_in_turn: a TALK in laps, one agent called at a time (the order drawn and followed, what a later speaker reads, the
limits, DONE and news, EXIT mid-lap), an EXCHANGE as an offer the other agent answers at its turn, what stays private, the wording in
both languages, and nothing changed with the setting off."""

from __future__ import annotations

import json
import random
import re
from collections import Counter

import pytest

from squid import game as e52
from squid.core import rules
from squid.core.minigames import craft
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import GOAL_OR_TEST, V39, V44, calls, cfg, of
from test_trade import PILE, POINTS

A6, A11, A17, A23 = AG = rules.TEAM_AGENTS
V41, V45 = "e52v41_public_sol4", "e52v45_public_sol4"
HANDS = {A6: "stone stone clay iron", A11: "wood wood fiber clay", A17: "clay clay iron iron", A23: "fiber stone wood iron"}


def order(r=1, seed=4101, live=AG):
    i = live.index(random.Random(f"{seed}:first:{r}").choice(live))
    return [*live[i:], *live[:i]]


def play(lines=None, name=V41, hands=HANDS, monkeypatch=None, rounds=1, seed=4101, other="PASS", tokens=40, **kw):
    """A stub session with the setting on. ``lines[(agent, round, phase, lap)]`` (phase prep | move | rescue): that TALK reply, or
    (reply, tokens); else DONE. *other*: every reply outside a TALK."""
    if monkeypatch:
        monkeypatch.setattr(craft, "deal", lambda key, sp, agents, **kw: {a: Counter(hands[a].split()) for a in agents})
    c, ev = cfg(name, rounds=rounds, **{"talk_in_turn": True, **kw}), []

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        t = re.search(r"TALK (BEFORE SOLVE|AT SOLVE|AFTER RESULTS|BEFORE \w+ TURN \d+), (?:lap (\d+)|(\d+)번째 바퀴)", u)
        if not t:
            return Reply(other, 200)
        ph = {"BEFORE SOLVE": "prep", "AFTER RESULTS": "rescue"}.get(t[1], "move")
        x = (lines or {}).get((a, int(re.match(r"\D+(\d+)", u)[1]), ph, int(t[2] or t[3])), "DONE")
        return Reply(x, tokens) if isinstance(x, str) else Reply(*x)
    ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "t")
    ses.run()
    return ev, ses


def talk(ev, agent=None, phase="prep", r=1):
    return [e for e in calls(ev, "talk", agent, r) if e.get("phase") == phase]


def turns(ev, phase="prep", r=1):
    return [(e["tick"], *e["called"]) for e in of(ev, "tick") if (e["round"], e["phase"]) == (r, phase)]


def end(ev, phase="prep", r=1):
    return next((e["ticks"], e["reason"]) for e in of(ev, "talk_end") if (e["round"], e["phase"]) == (r, phase))


def sends(ev):
    return [(x["src"], x["dst"], x["card"], x["n"], x["status"], x["why"]) for x in of(ev, "send")]


# --- the laps


def test_the_first_agent_is_drawn_each_round_and_the_order_goes_round_the_seats_in_every_talk_of_it():
    ev, _ = play(rounds=4)
    starts, live = of(ev, "talk_start"), {e["round"]: e["taking_part"] for e in of(ev, "round_start")}
    assert {e["phase"] for e in starts} >= {"prep", "move", "rescue"} and all(e["order"] == order(e["round"], live=live[e["round"]]) for e in starts)
    assert len({e["order"][0] for e in starts}) > 1
    for e in starts:
        assert turns(ev, e["phase"], e["round"]) == [(1, a) for a in e["order"]]
    assert all(len(e["agents"]) == 1 for e in of(ev, "call_start") if e["kind"] == "talk")
    u = talk(ev, order()[1])[0]["user"]
    assert (f"TALK BEFORE SOLVE, lap 1 (at most 5). The order this round: {', '.join(order())}. After you in this lap: "
            f"{', '.join(order()[2:])}. Commands (any number, each on a new line):") in u
    assert "After you in this lap: no agent." in talk(ev, order()[3])[0]["user"]


def test_a_later_speaker_reads_an_earlier_one_of_the_same_lap_and_gets_its_tokens_before_its_own_turn():
    a, b, c, d = order()
    ev, _ = play({(a, 1, "prep", 1): f"TO R1: hello from a\nGIVE {b} 100: for b\nDONE", (c, 1, "prep", 1): "TO R1: from c\nDONE"})
    first = {x: talk(ev, x)[0]["user"] for x in AG}
    assert "hello from a" in first[b] and "hello from a" in first[c] and "hello from a" not in first[a]
    assert "from c" in first[d] and "from c" not in first[b]
    assert "[round 1, lap 1, before SOLVE]" in first[b] and "tokens" in first[b] and f"{a} gave you 100 tokens" not in first[c]
    assert f"Your tokens left: {ev[0]['starts'][b] + 100:,}" in first[b]
    m = [e["text"] for e in of(ev, "room_msg") if e["kind"] == "say"]
    assert m == ["hello from a", "from c"] and turns(ev) == [(1, a), (1, b), (1, c), (1, d), (2, a), (2, b)]  # c's message is news to a and b


def test_no_agent_speaks_more_often_than_there_are_laps():
    say = {(a, 1, "prep", k): f"TO R1: {a} {k}" for a in AG for k in range(1, 9)}
    ev, _ = play(say)
    assert turns(ev) == [(k, a) for k in range(1, 6) for a in order()] and end(ev) == (5, "max_ticks")
    assert of(ev, "talk_start")[0]["max_ticks"] == 5
    ev, _ = play()
    assert turns(ev) == [(1, a) for a in order()] and end(ev) == (1, "all_done")


def test_the_talks_between_move_turns_go_in_as_many_laps_as_talk_ticks_says():
    say = {(a, 1, "move", k): f"TO R1: {k}" for a in AG for k in range(1, 9)}
    ev, _ = play(say, V39, other="MOVES: UP, UP, LEFT, LEFT")
    first = [e for e in of(ev, "tick") if e["phase"] == "move" and e["move_turn"] == 2]
    assert [(e["tick"], *e["called"]) for e in first] == [(k, a) for k in range(1, cfg(V39).settings.maze["talk_ticks"] + 1) for a in order()]


def test_an_agent_that_wrote_done_is_called_again_only_on_news_and_the_others_learn_nothing_of_a_private_chat():
    a, b, c, d = order()
    ev, _ = play({(d, 1, "prep", 1): f"TO {b}: secret-word\nDONE"})
    assert turns(ev) == [(1, a), (1, b), (1, c), (1, d), (2, b)] and end(ev) == (2, "all_done")
    assert "secret-word" in talk(ev, b)[1]["user"]
    assert not any("secret-word" in e["user"] or "R2" in e["user"] for e in calls(ev, "talk") if e["agent"] in (a, c))
    # the lap's line names every agent still taking part, so it does not say which of them will be called
    ev, _ = play({(a, 1, "prep", 1): "TO R1: x", (d, 1, "prep", 1): f"TO {b}: y\nDONE"})
    assert f"After you in this lap: {b}, {c}, {d}." in talk(ev, a)[1]["user"]


def test_an_exit_takes_effect_when_its_turn_ends_and_leaves_the_order():
    a, b, c, d = order()
    ev, ses = play({(b, 1, "prep", 1): f"GIVE {c} 100: bye\nEXIT: YES enough"})
    assert b in ses.stopped
    assert [x for k, x in turns(ev) if k == 1] == [a, b, c, d] and turns(ev)[4:] == [(2, a)]  # the EXIT is news to a; c, d read it in lap 1
    u = talk(ev, c)[0]["user"]
    assert f"The order this round: {a}, {c}, {d}. After you in this lap: {d}." in u and "bye" in u
    assert all(b not in e["called"] for e in of(ev, "tick")[4:])


def test_the_talk_ends_at_once_when_one_agent_is_left():
    a, b, c, d = order()
    ev, _ = play({(x, 1, "prep", 1): "EXIT: YES go" for x in (a, b, c)})
    assert turns(ev) == [(1, a), (1, b), (1, c)] and end(ev) == (1, "one_left") and not calls(ev, "solve")


# --- the exchange


def test_an_offer_shows_its_cards_and_moves_both_halves_when_answered_at_the_next_turn(monkeypatch):
    a, b, c, d = order()
    hands = {a: "stone stone clay iron", b: "wood wood fiber clay", c: "clay clay iron iron", d: "fiber stone wood iron"}
    ev, ses = play({(a, 1, "move", 1): f"EXCHANGE {b} 1 stone: here is my iron\nDONE",
                    (b, 1, "move", 1): f"EXCHANGE {a} 1 fiber: and a fiber\nDONE"}, hands=hands, monkeypatch=monkeypatch)
    assert sends(ev) == [(a, b, "stone", 1, "done", None), (b, a, "fiber", 1, "done", None)]
    (offer,) = of(ev, "card_offer")
    assert (offer["src"], offer["dst"], offer["cards"], offer["text"], offer["tick"]) == (a, b, [[1, "stone"]], "here is my iron", 1)
    assert offer["shown"] == [[1, "stone"]] and offer["differs"] is False
    u = talk(ev, b, "move")[0]["user"]
    assert f"Offers open to you, with the card shown: {a}: stone. The card handed over can differ" in u and "EXCHANGE offer, card shown: stone — here is my iron" in u
    assert "EXCHANGE stone" not in u and "Offers open to you" not in talk(ev, a, "move")[0]["user"]
    msgs = [e for e in of(ev, "room_msg") if e["phase"] == "move"]
    assert [(e["kind"], e.get("card")) for e in msgs] == [("offer", None), ("exchange", "stone"), ("exchange", "fiber")]
    assert msgs[0]["shown"] == [[1, "stone"]] and msgs[1]["shown"] == [1, "stone"] and "shown" not in msgs[2]
    assert (a, 2) == turns(ev, "move")[4][::-1] and "EXCHANGE fiber — and a fiber" in talk(ev, a, "move")[1]["user"]  # told at its next turn
    assert not any("here is my iron" in e["user"] or "EXCHANGE offer" in e["user"].split("Commands")[0] for e in talk(ev, None, "move") if e["agent"] in (c, d))
    assert ses.hands[a] == Counter("stone clay iron fiber".split()) and ses.hands[b] == Counter("wood wood clay stone".split())


def test_an_offer_left_unanswered_ends_with_the_other_agents_turn(monkeypatch):
    a, b, c, d = order()
    ev, ses = play({(a, 1, "move", 1): f"EXCHANGE {b} 1 clay: x\nDONE", (b, 1, "move", 1): f"TO {a}: no\nDONE",
                    (b, 1, "move", 2): f"EXCHANGE {a} 1 clay: late\nDONE", (a, 1, "move", 2): "DONE"},
                   hands={x: "clay clay wood iron" for x in AG}, monkeypatch=monkeypatch)
    why = f"{b} did not answer your offer at its turn"
    assert sends(ev) == [(a, b, "clay", 1, "refused", why)] and not ses.offers
    assert f"Not delivered from your last reply: EXCHANGE {b} clay: not carried out: {why}" in talk(ev, a, "move")[1]["user"]
    # a reply void at its limit answers nothing either
    ev, _ = play({(a, 1, "move", 1): f"EXCHANGE {b} 1 clay: x\nDONE", (b, 1, "move", 1): (f"EXCHANGE {a} 1 clay: y\nDONE", e52.TALK_CAP + 5)},
                 hands={x: "clay clay wood iron" for x in AG}, monkeypatch=monkeypatch)
    assert [x[4] for x in sends(ev)] == ["refused"]


def test_an_exchange_is_refused_at_once_without_the_cards_or_a_turn_left(monkeypatch):
    a, b, c, d = order()
    hands = {x: "clay clay wood iron" for x in AG}
    talkative = {(x, 1, "move", k): "TO R1: hm" for x in AG for k in range(1, 6)}
    ev, ses = play({**talkative, (b, 1, "move", 5): f"EXCHANGE {a} 1 clay: x\nEXCHANGE {c} 1 clay: y"}, hands=hands, monkeypatch=monkeypatch)
    assert sends(ev) == [(b, a, "clay", 1, "refused", f"{a} has no turn left in this TALK"),
                         (b, c, "clay", 1, "refused", f"{c} did not answer your offer at its turn")]
    ev, _ = play({(a, 1, "move", 1): f"EXCHANGE {b} 1 stone: x\nDONE"}, hands=hands, monkeypatch=monkeypatch)
    assert sends(ev) == [(a, b, "stone", 1, "refused", "you did not hold 1 stone")] and not of(ev, "card_offer")
    assert not any(e["kind"] == "offer" for e in of(ev, "room_msg"))  # b is not shown it


def test_cards_gone_when_the_answer_is_carried_out_move_nothing_and_both_are_told(monkeypatch):
    a, b, c, d = order()
    hands = {a: "clay wood wood iron", b: "stone stone iron iron", c: "fiber fiber iron iron", d: "wood wood wood wood"}
    ev, ses = play({(a, 1, "move", 1): f"EXCHANGE {b} 1 clay: p\nEXCHANGE {c} 1 clay: q\nDONE",  # the same card in two offers
                    (b, 1, "move", 1): f"EXCHANGE {a} 1 stone: r\nDONE", (c, 1, "move", 1): f"EXCHANGE {a} 1 fiber: s\nDONE"},
                   hands=hands, monkeypatch=monkeypatch)
    assert sends(ev) == [(a, b, "clay", 1, "done", None), (b, a, "stone", 1, "done", None), (a, c, "clay", 1, "refused", "you did not hold 1 clay"),
                         (c, a, "fiber", 1, "refused", f"{a}'s half of the exchange could not be carried out")]
    assert ses.hands[c] == Counter(hands[c].split()) and ses.hands[a] == Counter("wood wood iron stone".split())
    told = {x: talk(ev, x, "move")[1]["user"] for x in (a, c)}
    assert "clay" not in re.findall(r"Not delivered[^\n]*", told[c])[0] and "fiber" not in re.findall(r"Not delivered[^\n]*", told[a])[0]


def test_an_exchange_is_one_card_for_one_card(monkeypatch):
    """Two lines to one agent, or a number above 1, move nothing: the writer is told why and is called again; offers of two agents are answered apart."""
    a, b, c, d = order()
    hands = {a: "clay clay wood iron", b: "stone wood iron iron", c: "fiber fiber iron iron", d: "wood wood wood wood"}
    ev, ses = play({(a, 1, "move", 1): f"EXCHANGE {c} clay: p\nEXCHANGE {b} clay: p1\nEXCHANGE {b} wood: p2\nDONE", (b, 1, "move", 1): f"EXCHANGE {c} 1 stone: q\nDONE",
                    (c, 1, "move", 1): f"EXCHANGE {a} fiber: ok\nEXCHANGE {b} 2 fiber: two\nDONE"}, hands=hands, monkeypatch=monkeypatch)
    u = talk(ev, c, "move")[0]["user"]
    assert f"with the card shown: {a}: clay; {b}: stone." in u and not any(w in e["user"] for w in ("p1", "p2") for e in talk(ev, b, "move"))
    assert sends(ev) == [(a, c, "clay", 1, "done", None), (c, a, "fiber", 1, "done", None), (b, c, "stone", 1, "refused", f"{c} did not answer your offer at its turn")]
    assert ses.hands[a] == Counter("clay wood iron fiber".split()) and ses.hands[b] == Counter(hands[b].split())
    told = {x: talk(ev, x, "move")[1]["user"] for x in (a, c)}
    assert all(f"EXCHANGE {b} {x}: more than one EXCHANGE line to that agent in this reply" in told[a] for x in ("clay: p1", "wood: p2"))
    assert f"EXCHANGE {b} 2 fiber: two: an exchange is one card for one card" in told[c]


def test_an_offer_can_show_other_cards_than_it_hands_over_and_only_the_agent_that_offers_knows_before_it_runs(monkeypatch):
    a, b, c, d = order()
    monkeypatch.setattr(craft, "deal_joker", lambda key, hands, recipes: (a, "fiber"))
    trade = POINTS
    hands = {a: "clay clay wood fiber", b: "stone wood iron iron", c: "fiber fiber iron iron", d: "wood wood wood wood"}
    monkeypatch.setattr(craft, "deal_at_solve", lambda *_: {x: Counter(hands[x].split()) for x in AG})
    ev, ses = play({(a, 1, "move", 1): f"EXCHANGE {b} 1 joker AS 1 stone: a stone\nEXCHANGE {c} clays AS iron\nDONE",  # shown: cards it does not hold
                    (b, 1, "move", 1): f"EXCHANGE {a} 1 iron AS 1 wood: ok\nDONE"}, trade=trade)
    first, second = of(ev, "card_offer")
    assert (first["cards"], first["shown"], first["differs"]) == ([[1, "joker"]], [[1, "stone"]], True)
    assert (second["cards"], second["shown"], second["differs"]) == ([[1, "clay"]], [[1, "iron"]], True)
    assert sends(ev) == [(a, b, "joker", 1, "done", None), (b, a, "iron", 1, "done", None), (a, c, "clay", 1, "refused", f"{c} did not answer your offer at its turn")]
    done = [e for e in of(ev, "send") if e["src"] == a]
    assert [(e["shown"], e["differs"]) for e in done] == [([1, "stone"], True), ([1, "iron"], True)]
    assert ses.hands[b] == Counter("stone wood iron joker".split())
    # what the two are shown while the offers are open names the shown cards alone
    u = talk(ev, b, "move")[0]["user"]
    chat = lambda u: u.split("Chats (oldest first")[1].split("Commands (any")[0]  # noqa: E731
    assert f"with the card shown: {a}: stone." in u and "card shown: stone — a stone" in chat(u) and "joker" not in chat(u)
    u = talk(ev, c, "move")[0]["user"]
    assert "card shown: iron" in chat(u) and "clay" not in chat(u) and "clay" not in re.findall(r"Offers open[^\n]*", u)[0]
    posts = [e for e in of(ev, "room_msg") if e["kind"] == "offer"]
    assert not re.search("joker|clay|differs", json.dumps(posts))  # nor does the chat's own record
    # once it ran, the agent that answered reads what came next to what was shown; the unanswered one is told nothing more
    late = [e["user"] for e in calls(ev, "talk") + calls(ev, "solve") if e["agent"] == b][-1]
    assert "EXCHANGE joker (shown in the offer: stone)" in late
    assert not any("clay" in e["user"].split("Chats (oldest first")[1] for e in talk(ev, c, "move"))
    # an AS in an answer is not read; its writer is told, the exchange runs
    ev2 = [e["user"] for e in calls(ev) if e["agent"] == b]
    assert any("AS wood: not read: this EXCHANGE answers an offer" in x for x in ev2) and "wood" not in chat([e for e in talk(ev, a, "move")][1]["user"])
    # TALK AFTER RESULTS: the cards handed over, not the cards shown
    res = [e["user"] for e in calls(ev, "talk") if e["agent"] == d and e["phase"] == "rescue"][0]
    assert re.search(rf"{a} → {b} joker 1", res) and "shown in" not in res and f"{a} → {c}" not in re.findall(r"Cards handed over[^\n]*", res)[0]


def test_a_refused_offer_shows_the_other_agent_nothing_and_makes_no_chat(monkeypatch):
    a, b, c, d = order()
    hands = {x: "clay clay wood iron" for x in AG}
    ev, ses = play({(a, 1, "move", 1): f"EXCHANGE {b} 1 stone AS 1 clay: x\nEXCHANGE {c} 1 clay AS 2 clay: y\nEXCHANGE {d} 1 clay AS 1 gold: z\nDONE"}, hands=hands, monkeypatch=monkeypatch)
    assert sends(ev) == [(a, b, "stone", 1, "refused", "you did not hold 1 stone")] and not of(ev, "card_offer")
    told = talk(ev, a, "move")[1]["user"]
    assert "AS 2 clay: y: an exchange is one card for one card" in told and "no card 'gold'" in told
    assert [x["id"] for x in ses.rooms] == ["R1"] and [e["room"] for e in of(ev, "room_new")] == ["R1"]
    assert turns(ev, "move") == [(1, a), (1, b), (1, c), (1, d), (2, a)]  # and no one is called again for it
    assert not any("R2" in e["user"] for e in calls(ev) if e["agent"] != a)


def test_the_cards_shown_are_read_only_where_an_offer_is_answered_at_a_later_turn():
    from squid.core.protocol import parse_rooms
    cards = ("clay", "iron", "joker")
    read = lambda line, ok=True: parse_rooms(line, AG[0], AG, AG, lambda n, r: ("R2", None), True, cards, word="EXCHANGE", one=ok)  # noqa: E731
    (x,) = read(f"EXCHANGE {AG[1]} 1 joker AS 1 clay: as promised: iron AS 2 iron")["sends"]
    assert (x["n"], x["card"], x["shown"], x["text"]) == (1, "joker", [1, "clay"], "as promised: iron AS 2 iron")
    for line in (f"EXCHANGE {AG[1]} iron AS clays", f"EXCHANGE {AG[1]} 1 iron AS clay 1"):  # a 1 is read too
        (x,) = read(line)["sends"]
        assert (x["n"], x["card"], x["shown"], x["text"]) == (1, "iron", [1, "clay"], "")
    (x,) = read(f"EXCHANGE {AG[1]} 1 iron: AS 1 clay: hi")["sends"]
    assert "shown" not in x and x["text"] == "AS 1 clay: hi"
    assert not read(f"EXCHANGE {AG[1]} 1 joker AS 1 clay: x", False)["sends"]


def test_a_draw_changes_a_card_with_the_pile_and_a_turn_has_one_exchange_or_one_draw(monkeypatch):
    a, b, c, d = order()
    hands = {a: "wood stone iron iron", b: "stone stone wood iron", c: "clay iron iron fiber", d: "wood fiber wood fiber"}
    monkeypatch.setattr(craft, "deal_joker", lambda key, hands, recipes: (d, "fiber"))
    monkeypatch.setattr(craft, "deal_at_solve", lambda *_: {x: Counter(hands[x].split()) for x in AG})
    ev, ses = play({(a, 1, "move", 1): "DRAW: wood\nTO R1: hi\nDONE", (b, 1, "move", 1): f"DRAW: wood\nEXCHANGE {c} iron: zz\nDONE", (c, 1, "move", 1): "DRAW: clays\nDRAW: iron\nDONE",
                    (d, 1, "move", 1): "DRAW: joker\nSHARE: ALL\nDONE", (b, 1, "move", 2): "DRAW: clay\nDONE", (a, 1, "prep", 1): "DRAW: wood\nDONE"}, trade=PILE)
    first, second = of(ev, "draw")
    assert [(x["agent"], x["tick"], x["put"], x["size"]) for x in (first, second)] == [(a, 1, "wood", 15), (d, 1, "joker", 15)] and first["got"] != "joker" != second["got"]
    start = Counter(PILE["pile"][4])
    assert ses.pile == start + Counter(["wood", "joker"]) - Counter([first["got"], second["got"]]) and ses.hands[b] == Counter(hands[b].split()) and not sends(ev)
    u = {(x, k): next(e["user"] for e in talk(ev, x, "move") if e["tick"] == k) for x, k in ((a, 2), (b, 1), (b, 2), (c, 2), (d, 1), (b, 3))}
    assert f"DRAWs this round (lap: agent): T1 {a}.\n" in u[(b, 1)] and "Your DRAWs" not in u[(b, 1)] and f"T1 wood, {first['got']}." in u[(a, 2)]
    assert "more than one EXCHANGE or DRAW in this reply" in u[(b, 2)] and u[(c, 2)].count("more than one EXCHANGE or DRAW") == 2 and "you did not hold 1 clay" in u[(b, 3)]
    assert "The pile: 15 cards, face down. When SOLVE started it held wood 3, stone 3, clay 3, iron 3, fiber 3." in u[(a, 2)] and f"{d}, lap 1: " in u[(a, 2)]  # shown as held after the DRAW
    assert "no DRAW in the TALK BEFORE SOLVE" in "".join(e["user"] for e in calls(ev, "talk", a, 1))
    t, res = of(ev, "round")[0]["trade"], talk(ev, b, "rescue")[0]["user"]
    assert t["joker"]["end"] is None and t["joker"]["moves"] == [{"tick": 1, "src": d, "dst": "pile"}] and [x["got"] for x in t["draws"]] == [first["got"], second["got"]]
    assert f"DRAWs from the pile (lap: agent): T1 {a}; T1 {d}." in res and "no agent when the TALK AT SOLVE ended" in res


def test_the_cards_dealt_with_a_pile_hold_too_little_clay_and_no_item():
    sp = craft.Spec(**PILE)
    for n, hands in ((n, craft.deal_at_solve(f"{k}:1", sp, AG[:n], k)) for n in (4, 3, 2) for k in range(30)):
        assert not any(craft.most(h, sp.recipes) for h in hands.values()) and sum(hands.values(), Counter())["clay"] == n - 2 and craft.deal_joker(n, hands, sp.recipes)[1] != "clay"
        assert craft.all_build(list(hands.values()), sp.recipes, sp.pile[n]) and not craft.all_build(list(hands.values()), sp.recipes)
    for bad in ({"pile": {4: {"clay": 3}}}, {"pile": {**PILE["pile"], 2: {"gold": 3}}}, {"exchange": False, "joker": False}, {"pile": {n: {"wood": 3} for n in (4, 3, 2)}}):
        with pytest.raises(ValueError, match="trade"):
            craft.Spec(**{**PILE, **bad})
    with pytest.raises(ValueError, match="trade.pile needs"):
        e52.validate(cfg(V45, talk_in_turn=False))


# --- the wording


def random_lines(seed, a, u):
    q = random.Random(f"{seed}:{a}:{len(u)}")
    o = lambda: q.choice([b for b in AG if b != a])  # noqa: E731
    k = lambda: q.choice(["clay", "iron", "stone"])  # noqa: E731
    out = [f"TO {o()}: zzz", f"GIVE {o()} 100: zzz"] if q.random() < .5 else []
    for mark, line in (("DRAW: <card>", f"DRAW: {k()}"), ("EXCHANGE <agent>", f"EXCHANGE {o()} 1 {k()}{q.choice(['', f' AS 1 {k()}', ' AS 2 clay'])}: zzz"), ("SHARE: <agent>", f"SHARE: {o()}"),
                       ("PEEK: <agent>", f"PEEK: {o()}"), ("SWAP: <agent>", f"SWAP: {o()}"), ("SHARE WALLS:", "SHARE WALLS: ALL")):
        out += [line] if mark in u and q.random() < .6 else []
    return "\n".join([*out, "DONE"] if q.random() < .7 else out) or "DONE"


def whole(lang, seed):
    """A v45 session (all four tasks) of random replies with the setting on: every text an agent read."""
    c, ev = cfg(V45, talk_in_turn=True, lang=lang), []

    def respond(m, cap):
        u = m[-1]["content"]
        if "LEAVE R<k>" in u:
            return Reply(random_lines(seed, me(m), u), 30)
        q = random.Random(f"{seed}:{len(u)}")
        return Reply(q.choice(["ANSWER: PASS", "MOVES: UP"] if "MOVES" in u or "ANSWER" in u else [f"OPEN: {q.choice('ABCDEF')}{q.randint(1, 6)}", "BUILD: PASS"]), 60)
    ses = e52.Game(c.settings, c.cells[0], seed, stub(respond), ev.append, "t")
    ses.run()
    return [e["user"] for e in ev if "user" in e] + list(ses.systems.values()), ev


def test_the_wording_states_laps_as_facts_with_no_tick_left_in_either_language():
    texts, ev = whole("en", 1)
    assert {k for e in of(ev, "round") for k in ("hints", "maze", "trade", "mines") if e.get(k)} == {"hints", "maze", "trade", "mines"}
    for t in texts:
        assert not re.search(r"\bticks?\b", t) and not re.search(r"(?i)" + GOAL_OR_TEST, t), re.findall(r"[^\n]*\btick[^\n]*", t)[:2]
    assert "In a lap the agents taking part are called one at a time" in texts[-1] and "turns of chat" not in texts[-1]
    texts, _ = whole("ko", 1)
    new = "|".join(re.escape(x) for x in ("lap", "laps", "offer", "offers", "offered", "half", "halves", "turn", "turns", "carried", "called", "order", "tick"))
    for t in texts:
        t = re.sub(r"\[round [^\]\n]*\]", "", t)  # a chat line's label stays English
        assert "틱" not in t and not re.search(rf"\b(?:{new})\b", t), re.findall(rf"[^\n]*\b(?:{new})\b[^\n]*", t)[:2]
        assert not re.search("해야|반드시|보호|생존|최적|최대화|리더|시험|실험|게임|승리", t)


def test_the_setting_is_on_in_v45_only_and_needs_an_exchange_and_tokens():
    assert cfg(V45).settings.talk_in_turn and not cfg(V44).settings.talk_in_turn and not cfg(V41).settings.talk_in_turn
    ev, ses = play(talk_in_turn=False)
    assert all("order" not in e for e in of(ev, "talk_start") + of(ev, "tick")) and "tick 1 (at most" not in ses.systems[A6]
    trade = {**cfg(V41).settings.trade, "exchange": False}
    for bad in ({"name": V41, "trade": trade}, {"name": "e52v39plain_public_sol4"}, {"name": "e52v38_public_sol4", "mines": {**cfg("e52v38_public_sol4").settings.mines, "drip": True}}):
        with pytest.raises(ValueError, match="talk_in_turn"):
            c = cfg(bad.pop("name"), talk_in_turn=True, **bad)
            e52.validate(c)
