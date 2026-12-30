"""Rooms with ``game.talk_in_turn`` (v45): one seat is called at a time, the state says whose turn it is and who has one left, an
EXCHANGE is an offer its receiver answers on its own turn, and shows cards that may not be those it hands over: that reaches nobody else before they move. Rooms of the
older versions keep their ticks."""

from __future__ import annotations

import json
import time

import pytest
from web.testing import basic, make_room, play, start

from squid.core.rules import TEAM_AGENTS
from web.pages.arena import engine
from web.pages.arena.engine import RoomSettings, public_events


def events(client, code) -> list[dict]:
    r = client.get(f"/api/rooms/{code}/events").json()
    return r["events"] if isinstance(r, dict) else r


def reply(p, pend, text: str) -> None:
    p.submit({"kind": "talk", "round": pend["round"], "tick": pend["tick"], "phase": pend["phase"], "text": text})


def next_turn(ps, max_s: float = 20.0):
    """The one person whose screen is open, and that screen."""
    end = time.time() + max_s
    while time.time() < end:
        got = [(p, s["pending"]) for p in ps if (s := p.state())["pending"]]
        if got:
            assert len(got) == 1 or got[0][1]["kind"] == "solve"  # never two TALK screens at once
            return got[0]
        time.sleep(0.02)
    raise AssertionError(ps[0].state()["live"])


def to_trade(ps):
    """Past the TALK before SOLVE: the first turn of the TALK at SOLVE."""
    while True:
        p, pend = next_turn(ps)
        if pend["phase"] == "move":
            return p, pend
        reply(p, pend, "DONE")


def card_of(pend) -> str:
    return next(c for c, n in pend["view"]["trade"]["hand"].items() if n and c != "joker")


def trade_room(client, humans=2, **kw):
    ps = make_room(client, humans, seed=5, rounds=1, game="trade", **kw)
    start(client, ps)
    return ps


# --- the order and whose turn it is -----------------------------------------------------------------------------------------------

def test_one_seat_is_called_at_a_time_in_the_order_the_state_gives(client):
    ps = make_room(client, 4, seed=5, rounds=1, game="signal_hints")
    start(client, ps)
    said, order = [], None
    for _ in range(8):  # two laps: no one passes
        p, pend = next_turn(ps)
        v, live = pend["view"], p.state()["live"]
        order = order or v["turn_order"]
        assert v["in_turn"] and v["turn_order"] == live["turn_order"] == order and sorted(order) == sorted(TEAM_AGENTS)
        assert live["agents"] == [p.agent] and [r["agent"] for r in p.state()["seats"] if r["called"]] == [p.agent]
        assert v["later"] == [b for b in order if b != p.agent] and v["max_ticks"] == 5  # not the last lap: all have a turn left
        said.append((pend["tick"], p.agent))
        assert [m["src"] for m in v["rooms"][0]["msgs"]] == [a for _, a in said[:-1]]  # what was said before it, in the order spoken
        reply(p, pend, "TO R1: hello")
    assert said == [(k, a) for k in (1, 2) for a in order]


def test_in_the_last_lap_only_the_agents_after_me_have_a_turn_left(client):
    ps = make_room(client, 4, seed=5, rounds=1, game="signal_hints")
    start(client, ps)
    for _ in range(20):
        p, pend = next_turn(ps)
        v = pend["view"]
        if pend["tick"] == v["max_ticks"]:
            assert v["later"] == v["turn_order"][v["turn_order"].index(p.agent) + 1:]
        reply(p, pend, "TO R1: go on")
    p, pend = next_turn(ps)
    assert pend["kind"] == "solve"


def test_an_exit_in_mid_lap_takes_the_agent_out_of_the_order(client):
    ps = make_room(client, 4, seed=5, rounds=1, game="signal_hints")
    start(client, ps)
    p, pend = next_turn(ps)
    order = pend["view"]["turn_order"]
    reply(p, pend, "DONE")
    p, pend = next_turn(ps)
    assert p.agent == order[1]
    reply(p, pend, "EXIT: YES enough")
    rest = [a for a in order if a != order[1]]
    p, pend = next_turn(ps)  # the lap goes on with the next one
    assert p.agent == order[2] and pend["tick"] == 1 and pend["view"]["turn_order"] == rest and order[1] not in pend["view"]["later"]
    reply(p, pend, "DONE")
    p, pend = next_turn(ps)
    assert p.agent == order[3]
    reply(p, pend, "DONE")
    p, pend = next_turn(ps)  # an EXIT is news: the first one, that had passed, gets another turn
    assert (p.agent, pend["tick"]) == (order[0], 2)


@pytest.mark.parametrize("version, game", [("v41", "trade"), ("v39", "maze"), ("v44", "signal_hints")])
def test_a_room_of_an_older_version_keeps_its_ticks(client, version, game):
    ps = make_room(client, 2, seed=5, rounds=1, game=game)
    room = client.app_state.rooms[ps[0].code]
    room.settings, room._preview = RoomSettings.from_stored({**{k: v for k, v in vars(room.settings).items() if k != "now"}, "version": version}), None
    start(client, ps)
    end = time.time() + 20
    while not all(p.state()["pending"] for p in ps):  # both screens at once
        assert time.time() < end
        time.sleep(0.02)
    s = ps[0].state()
    assert not s["game"]["in_turn"] and "turn_order" not in s["live"] and not {"in_turn", "turn_order", "later"} & set(s["pending"]["view"])
    assert set(s["live"]["agents"]) == set(TEAM_AGENTS) and "offers" not in s and "offers" not in (s["pending"]["view"]["trade"] or {})


# --- offers -----------------------------------------------------------------------------------------------------------------------

def offer(client, ps, shown=""):
    """The first of the two people offers the other one card (*shown*: another one, in the offer); returns (who offers, who is offered to, the card, the offered one's screen)."""
    a, pend = to_trade(ps)
    b, c = next(p for p in ps if p is not a), card_of(pend)
    assert pend["view"]["trade"]["offers"] == {"to_me": {}, "mine": {}}
    reply(a, pend, f"EXCHANGE {b.agent} 1 {c}{f' AS 1 {shown}' if shown else ''}: take it\nDONE")
    p, pend = next_turn(ps)
    assert p is b
    return a, b, c, pend


@pytest.mark.parametrize("differs", [False, True])
def test_an_open_offer_shows_the_other_agent_its_shown_cards_alone(client, differs):
    ps = trade_room(client)
    a, b, c, pend = offer(client, ps, "joker" if differs else "")  # an offer can show the joker, held or not
    see = "joker" if differs else c
    # the maker sees both halves of its offer; the other one the cards shown, and nothing of the others or that they differ
    assert a.state()["offers"] == {"to_me": {}, "mine": {b.agent: {"cards": {c: 1}, "shown": {see: 1}}}, "receipts": [], "seen": 0}
    s = b.state()
    assert s["offers"] == {"to_me": {a.agent: {see: 1}}, "mine": {}, "receipts": [], "seen": 0}
    assert pend["view"]["trade"]["offers"] == {"to_me": {a.agent: {see: 1}}, "mine": {}}
    said = [m for x in s["chats"] for m in x["msgs"] if m["kind"] == "offer"]
    assert [(m["src"], m["text"], m["card"], m["amount"], m["shown"]) for m in said] == [(a.agent, "take it", None, None, [[1, see]])]
    chats = pend["text"].split("Chats")[1].split("TALK AT SOLVE, lap")[0]
    assert f"with the card shown: {a.agent}: {see}." in pend["text"] and f"card shown: {see} — take it" in chats
    assert "differs" not in json.dumps(s) and (not differs or f"1 {c}" not in chats)
    # no page without a's token, no public record and no list of live games has the offer at all
    anyone = json.dumps([client.get(f"/api/rooms/{a.code}/state").json(), events(client, a.code), client.get("/api/live").json()])
    assert "card_offer" not in anyone and "take it" not in anyone and '"offers"' not in anyone and "differs" not in anyone
    raw = client.app_state.rooms[a.code].events
    made = [e for e in raw if e["event"] == "card_offer" and e["src"] == a.agent]  # a bot may have offered too
    assert [(e["src"], e["dst"], e["cards"], e["shown"], e["differs"]) for e in made] == [(a.agent, b.agent, [[1, c]], [[1, see]], differs)]  # the engine's own record keeps both
    assert not [e for e in public_events(raw) if e["event"] == "card_offer"] and "offers" not in json.dumps(s["live"])


def test_an_answered_offer_moves_both_halves_and_puts_what_came_next_to_what_was_shown(client):
    ps = trade_room(client)
    a, b, c, pend = offer(client, ps, "joker")
    d = card_of(pend)
    reply(b, pend, f"EXCHANGE {a.agent} 1 {d}: and mine")
    moved = [{"tick": 1, "src": a.agent, "dst": b.agent, "card": c, "n": 1, "status": "done", "shown": [1, "joker"], "why": None},
             {"tick": 1, "src": b.agent, "dst": a.agent, "card": d, "n": 1, "status": "done", "why": None}]
    p, pend = next_turn(ps)
    assert p is a and pend["tick"] == 2  # a passed; the exchange is news to it
    t = pend["view"]["trade"]
    assert (t["receipts"], t["seen"], t["offers"]) == (moved, 0, {"to_me": {}, "mine": {}})
    assert a.state()["offers"]["seen"] == 2  # the next screen counts from here
    assert b.state()["offers"]["receipts"] == moved  # the one that answered: the same two, now that they moved
    assert '"differs"' not in json.dumps(b.state()) and '"differs"' not in json.dumps(events(client, a.code))


def test_a_refused_first_exchange_makes_no_chat(client):
    ps = trade_room(client)
    a, pend = to_trade(ps)
    b = next(p for p in ps if p is not a)
    none = next(c for c in pend["view"]["trade"]["resources"] if not pend["view"]["trade"]["hand"].get(c))
    before = [x["id"] for x in b.state()["chats"]]
    reply(a, pend, f"EXCHANGE {b.agent} 1 {none} AS 1 joker: hm")
    p, _ = next_turn(ps)
    assert p is b and [x["id"] for x in b.state()["chats"]] == before


def test_a_talk_screen_left_open_past_its_time_is_an_empty_reply_and_the_next_agent_is_called(client):
    assert RoomSettings(seed=1).talk_timeout_s == 300 and RoomSettings(seed=1).timeout_s == 240
    ps = make_room(client, 4, seed=5, rounds=1, game="signal_hints", talk_timeout_s=0.5)
    start(client, ps)
    a, pend = next_turn(ps)
    assert abs(pend["deadline_at"] - pend["created_at"] - 0.5) < 1e-6  # what the page counts down to
    order = pend["view"]["turn_order"]
    b, second = next_turn([p for p in ps if p is not a])
    assert b.agent == order[1] and second["tick"] == 1 and second["view"]["rooms"][0]["msgs"] == []
    last = a.state()["last"]
    assert last["outcome"] == "timeout" and last["charged"] == 0 and a.state()["you"]["status"] == "in"


def test_an_offer_left_unanswered_ends_with_that_turn_and_says_why(client):
    ps = trade_room(client, lang="ko")
    a, b, c, pend = offer(client, ps)
    reply(b, pend, "DONE")
    p, pend = next_turn(ps)
    t = pend["view"]["trade"]
    assert p is a and t["offers"] == {"to_me": {}, "mine": {}}
    (x,) = t["receipts"]
    assert (x["src"], x["dst"], x["card"], x["status"]) == (a.agent, b.agent, c, "refused") and x["why"] == f"{b.agent}은 자기 차례에 내 제안에 답하지 않았음"
    assert b.state()["offers"]["receipts"] == []  # the other one is never told which card it was


def test_a_line_that_opens_no_offer_says_why(client):
    ps = trade_room(client)
    a, pend = to_trade(ps)
    b = next(p for p in ps if p is not a)
    none = next(c for c in pend["view"]["trade"]["resources"] if not pend["view"]["trade"]["hand"].get(c))
    reply(a, pend, f"EXCHANGE {b.agent} 1 {none}: hm")
    p, _ = next_turn(ps)
    assert p is b and b.state()["offers"]["to_me"] == {}
    (x,) = a.state()["offers"]["receipts"]
    assert (x["status"], x["why"]) == ("refused", f"you did not hold 1 {none}")


@pytest.mark.parametrize("keeps, answered", [(0.0, True), (1.0, False)])
def test_a_bot_answers_an_offer_with_a_card_it_can_spare_or_lets_it_lapse(client, monkeypatch, keeps, answered):
    monkeypatch.setattr(engine, "BOT_HOARD", keeps)  # 1: it keeps every kind
    ps = trade_room(client, 1)
    a, pend = to_trade(ps)
    bot = pend["view"]["later"][0]
    reply(a, pend, f"EXCHANGE {bot} 1 {card_of(pend)}: swap?")
    p, pend = next_turn(ps)
    mine = [x for x in pend["view"]["trade"]["receipts"] if a.agent in (x["src"], x["dst"]) and bot in (x["src"], x["dst"])]
    assert ({x["status"] for x in mine} == {"done"} and {x["src"] for x in mine} == {a.agent, bot}) if answered else [x["status"] for x in mine] == ["refused"]


def test_bots_never_write_of_ticks_and_the_room_ends(client):
    ps = make_room(client, 1, seed=5, rounds=2, game="trade")
    start(client, ps)
    s = play(ps, basic, max_s=120)
    assert s["status"] == "finished", s["error"]
    said = [e["text"] for e in events(client, ps[0].code) if e["event"] == "room_msg"]
    assert said and not any("same tick" in x or "each tick" in x for x in said)


# --- the maze between my screens ----------------------------------------------------------------------------------------------------

def test_the_maze_follows_my_moves_and_the_cells_shared_with_me_while_another_agent_has_the_turn(client):
    ps = make_room(client, 2, seed=5, rounds=1, game="maze")
    start(client, ps)
    moved, between, checked, end = {}, {}, set(), time.time() + 40
    while len(checked) < 3 and time.time() < end:
        for p, other in (ps, ps[::-1]):
            s = p.state()
            pend, m, turns = s["pending"], s.get("maze"), s["game"]["maze_round"]["turns_done"]
            assert not (pend and m)  # a screen of mine carries its own
            if m and s["phase"] == "move" and turns == 1 and p.agent in moved and s["live"]["stage"] == "talk":
                assert len(m["trail"]) == 1  # my move of the turn that just ended
                between[p.agent] = m["cell"]
                shown = m["shared_positions"].get(other.agent)
                if not shown:
                    assert other.agent not in m["now"]  # it was told at the start, before the move turn
                    checked.add("old")
                elif "MOVE TURN 2" in shown["when"]:
                    assert other.agent in m["now"] and shown["cell"] == m["positions"][other.agent]
                    checked.add("shared")
            if turns == 2 and m and m["shared_positions"].get(other.agent) and s["live"]["stage"] == "talk":
                assert other.agent not in m["now"]  # a move turn has passed since
                checked.add("passed")
            if not pend:
                continue
            if pend["kind"] == "solve":
                moved[p.agent] = True
                p.submit({"kind": "solve", "round": pend["round"], "tick": pend["tick"], "phase": pend["phase"], "moves": ["E"] if p is ps[0] else ["S"]})
            else:
                share = pend["phase"] == "move" and pend["view"]["move_turn"] == 2 and pend["tick"] == 1
                if share and p.agent in between:  # what I saw while waiting is what my own screen then shows
                    assert between[p.agent] == pend["view"]["maze"]["cell"]
                reply(p, pend, "SHARE POSITION: ALL\nDONE" if share else "DONE")
        time.sleep(0.01)
    assert checked == {"old", "shared", "passed"} and set(between.values()) - {"F6"}  # one of them walked off the middle
