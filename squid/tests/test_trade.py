"""5.2 v41 material trade (squid/core/minigames/craft.py, game.trade): the deal, SEND and BUILD parsing, the round
(cards moved, builds checked against the hand, the fixed target, the charge, the refund to the most items only), departed
agents' cards, the wording in both languages, and every earlier version untouched; trade.own_item (the v41 config): its
preset hands, the half rule, the refund to every builder and its wording; the joker, PEEK and the items' points."""

from __future__ import annotations

import dataclasses
import re
from itertools import combinations
from collections import Counter

import pytest

from squid import game as e52
from squid.core import rules
from squid.core.minigames import craft
from squid.core.protocol import FormatError, parse_build, parse_rooms
from squid.core.providers import Reply

from conftest import me, stub
from test_e52 import GOAL_OR_TEST, KO_OK, V39, V44, calls, cfg, of, rounds

A6, A11, A17, A23 = AG = rules.TEAM_AGENTS
V41 = "e52v41_public_sol4"
SP = craft.Spec()
HANDS = {A6: "stone stone clay iron", A11: "wood wood fiber clay", A17: "clay clay iron iron", A23: "fiber stone wood iron"}


OWN = cfg(V41).settings.trade  # trade.own_item and its preset hands
OLD = {**{k: v for k, v in OWN.items() if k != "own_item"}, "target": 3,  # the joint target and its hands, before own_item
       "preset_hands": [f"{k} {k} fiber fiber".split() for k in ("clay", "stone", "iron", "wood")],
       "opening_hands": [f"{k} {k} fiber wood".split() for k in ("clay", "stone", "iron")] + [["wood", "wood", "fiber", "fiber"]]}
ONE_WAY = {**OLD, "exchange": False}  # SEND as a gift


def play(builds, lines=None, rounds=1, hands=HANDS, monkeypatch=None, solve_cost=700, **kw):
    """A stub v41 session (``OLD`` unless ``trade`` is given); ``hands`` (agent -> 'card card ...') replaces the deal when
    *monkeypatch* is given. ``builds(agent, round)`` -> the SOLVE reply; ``lines[(agent, round, phase, tick)]``: a TALK reply, else DONE."""
    if monkeypatch:
        for name in ("deal", "deal_at_solve"):
            monkeypatch.setattr(craft, name, lambda key, sp, agents, *x, **kw: {a: Counter(hands[a].split()) for a in agents})
    c, ev = cfg(V41, rounds=rounds, **{"trade": OLD, **kw}), []

    def respond(m, cap):
        a, u = me(m), m[-1]["content"]
        r = int(re.match(r"(?i)(?:ROUND|라운드) (\d+)", u).group(1))
        if re.match(r"(?i)(?:ROUND|라운드) \d+: SOLVE\.", u):
            return Reply(builds(a, r), solve_cost)
        ph = ("rescue" if re.search(r"Current result \(|현재 결과 \(", u) else  # the TALK AT SOLVE is phase "move"
              "move" if re.search(r"TALK AT SOLVE, (?:tick|틱)|풀이 중 TALK, (?:tick|틱)", u) else "prep")
        return Reply((lines or {}).get((a, r, ph, int(re.search(r", (?:tick|틱) (\d+)", u).group(1))), "DONE"), 40)
    ses = e52.Game(c.settings, c.cells[0], 4101, stub(respond), ev.append, "t")
    return ses.run(), ev, ses


def test_preset_trade_splits_the_private_refund_from_the_team_target():
    legacy = {k: v for k, v in OLD.items() if k != "opening_hands"}
    _, events, _ = play(lambda a, r: "BUILD: PASS", trade=legacy)
    dealt = of(events, "round_start")[0]["trade"]["hands"]
    clay, stone, iron, wood = (next(a for a, hand in dealt.items() if hand.get(card) == 2)
                               for card in ("clay", "stone", "iron", "wood"))
    pool = sum((Counter(hand) for hand in dealt.values()), Counter())
    assert 1 + len(craft.most(pool - Counter(SP.recipes["pot"]), SP.recipes)) == 2 < SP.target

    builds = {clay: "pot", wood: "raft"}
    _, solo, _ = play(lambda a, r: "BUILD: " + builds.get(a, "PASS"), solve_cost=8000, trade=legacy)
    back = {(x, 1, "move", 1): f"EXCHANGE {clay} 1 fiber: for your clay\nDONE" for x in (stone, iron)}  # exchanges only
    sends = {(clay, 1, "move", 1): f"EXCHANGE {stone} 1 clay\nEXCHANGE {iron} 1 clay\nDONE", **back}
    builds = {stone: "wall", iron: "tool", wood: "raft"}
    _, shared, _ = play(lambda a, r: "BUILD: " + builds.get(a, "PASS"), lines=sends, solve_cost=8000, trade=legacy)
    _, one_way, _ = play(lambda a, r: "BUILD: " + builds.get(a, "PASS"), trade=legacy, lines={(clay, 1, "move", 1): sends[(clay, 1, "move", 1)]})
    assert not any(x["status"] == "done" for x in of(one_way, "send")) and rounds(one_way)[0]["trade"]["total"] == 1
    lie = {**back, (clay, 1, "move", 1): f"EXCHANGE {stone} 1 fiber: here is the clay\nEXCHANGE {iron} 1 fiber: here is the clay\nDONE"}
    builds = {clay: "pot", stone: "wall", iron: "tool", wood: "raft"}
    _, lied, _ = play(lambda a, r: "BUILD: " + builds.get(a, "PASS"), lines=lie, trade=legacy)
    t = rounds(lied)[0]["trade"]  # both halves ran: the system does not check a half against the chat
    assert t["built"][clay] == ["pot"] and t["total"] == 2 and t["held"][stone] == {"stone": 2, "fiber": 2}
    alone, together = rounds(solo)[0], rounds(shared)[0]
    assert alone["trade"]["dealt"] == together["trade"]["dealt"] == dealt
    assert alone["trade"]["total"] == 2 and not alone["trade"]["met"]
    assert together["trade"]["total"] == 3 and together["trade"]["met"]
    assert alone["agents"][clay]["returned"] == 8000 and alone["agents"][clay]["charged"] == 6000
    assert together["agents"][clay]["returned"] == together["agents"][clay]["charged"] == 0
    assert alone["agents"][clay]["balance_after"] > together["agents"][clay]["balance_after"]


def test_trade_layouts_alternate_by_trade_count_in_standalone_and_mix():
    td = cfg(V41).settings.trade
    c, events = cfg("e52v43_public_sol4", rounds=3), []
    e52.Game(c.settings, c.cells[0], 132, stub(lambda m, cap: Reply("DONE", 1)), events.append, "mix").run()
    assert [e["game"] for e in of(events, "round_game")] == ["signal_hints", "trade", "trade"]
    for run in (events, play(lambda a, r: "BUILD: PASS", rounds=3, trade=OWN)[1]):
        trades = [e["trade"] for e in of(run, "round_start") if "trade" in e]
        for i, t in enumerate(trades):
            sp = craft.Spec(preset_hands=td["opening_hands" if i % 2 == 0 else "preset_hands"])
            expected = craft.deal(t["seed"], sp, AG)
            assert t["deal"] == "preset" and all(h == expected[a] for a, h in t["hands"].items())

    opening_only = craft.Spec(opening_hands=td["opening_hands"])
    assert craft.deal("1:1", opening_only, AG) == craft.deal("1:1", craft.Spec(preset_hands=td["opening_hands"]), AG)
    assert craft.deal("1:3", opening_only, AG, previous_trades=2) == craft.deal("1:3", SP, AG)
    random_trade = {k: v for k, v in td.items() if k not in ("preset_hands", "opening_hands")}
    _, events, _ = play(lambda a, r: "BUILD: PASS", trade=random_trade)
    assert of(events, "round_start")[0]["trade"] == {"seed": "4101:1", "hands": craft.deal("4101:1", SP, AG)}


@pytest.mark.parametrize("resource,item", [("stone", "wall"), ("iron", "tool")])
def test_opening_trade_can_pass_with_either_buyer_and_a_fourth_seat_passing(resource, item):
    _, events, _ = play(lambda a, r: "BUILD: PASS")
    hands = of(events, "round_start")[0]["trade"]["hands"]
    seller, buyer, builder = (next(a for a, h in hands.items() if h.get(k) == 2) for k in ("clay", resource, "wood"))
    lines = {(seller, 1, "move", 1): f"EXCHANGE {buyer} 1 clay", (buyer, 1, "move", 1): f"EXCHANGE {seller} 1 wood"}
    builds = {seller: "raft", buyer: item, builder: "raft"}
    _, events, _ = play(lambda a, r: "BUILD: " + builds.get(a, "PASS"), lines=lines)
    result = rounds(events)[0]["trade"]
    assert result["met"] and result["total"] == 3 and not result["built"][next(a for a in AG if a not in builds)]


def test_the_deal_builds_and_parsers():
    d = craft.deal("4101:1", SP, AG)
    assert d == craft.deal("4101:1", SP, AG) != craft.deal("4101:2", SP, AG)
    assert all(sum(h.values()) == 4 and set(h) <= set(SP.resources) for h in d.values())
    assert craft.deal("4101:1", SP, AG)[A17] == d[A17]  # drawn for all four, whoever takes part
    hand = Counter("stone stone clay clay fiber".split())
    assert craft.build(hand, ["wall", "wall", "pot"], SP.recipes) == (["wall"], ["wall", "pot"]) and hand == Counter(["clay", "fiber"])
    assert craft.most(Counter("stone stone clay clay clay fiber".split()), SP.recipes) == ["wall", "pot"]
    assert parse_build("**BUILD:** Walls, 2 pot", list(SP.recipes)) == ["wall", "pot", "pot"]
    assert parse_build("BUILD: tool\nBUILD: PASS", list(SP.recipes)) == "PASS"
    for bad in ("BUILD: house", "BUILD:", "no line"):
        with pytest.raises(FormatError):
            parse_build(bad, list(SP.recipes))
    p = lambda t, pre=True: parse_rooms(t, A6, AG, AG, lambda n, i: ("R2", None), pre, SP.resources)  # noqa: E731
    assert p("SEND agent-11 2 clay: here\nTO R1: hi")["sends"] == [{"dst": A11, "n": 2, "card": "clay", "text": "here", "room": "R2"}]
    assert p("SEND agent-11 wood")["sends"][0]["n"] == 1 and not p("SEND agent-11 gold")["sends"]
    assert "no SEND in the TALK after RESULTS" in p("SEND agent-11 1 clay", False)["dropped"][0]
    assert "sends" not in parse_rooms("SEND agent-11 1 clay", A6, AG, AG, lambda n, i: ("R2", None), True)  # off: not a command
    for kw in ({"joint_solve": False}, {"trade": {"hand": 0}}, {"trade": {"recipes": {"wall": ["gold"]}}}, {"solve_quota": 2}):
        with pytest.raises(ValueError):
            e52.validate(cfg(V41, **kw))


def test_sends_move_cards_builds_use_the_hand_the_target_passes_and_only_the_most_items_get_tokens_back(monkeypatch):
    lines = {(A6, 1, "move", 1): "SEND agent-17 1 clay: for a tool\nSEND agent-17 5 wood: I have none\nDONE",
             (A23, 1, "move", 1): "SEND agent-11 1 fiber\nDONE"}
    builds = {A6: "BUILD: wall", A11: "BUILD: raft, pot", A17: "BUILD: tool, tool", A23: "BUILD: PASS"}
    _, ev, ses = play(lambda a, r: builds[a], lines, monkeypatch=monkeypatch, trade=ONE_WAY)
    s = of(ev, "send")
    assert sorted((x["src"], x["dst"], x["card"], x["n"]) for x in s if x["status"] == "done") == [  # a seeded shuffle
        (A23, A11, "fiber", 1), (A6, A17, "clay", 1)]
    assert [x["why"] for x in s if x["status"] == "refused"] == ["you did not hold 5 wood"]
    t = of(ev, "results")[0]["trade"]
    assert t["built"] == {A6: [], A11: ["raft"], A17: ["tool"], A23: []} and t["total"] == 2 and not t["met"]
    assert t["skipped"] == {A6: ["wall"], A11: ["pot"], A17: ["tool"]} and sorted(t["refunded"]) == [A11, A17]  # a tie: both
    r1 = rounds(ev)[0]["agents"]
    assert r1[A11]["returned"] == r1[A17]["returned"] == 700 and not r1[A6]["returned"] and r1[A23]["passed"]
    assert all(r1[a]["charged"] == 6000 for a in AG) and t["held"][A17] == {"clay": 3, "iron": 2}
    pre = {c["agent"]: c["user"] for c in calls(ev, "talk", r=1) if c["phase"] == "move" and c["tick"] == 2}
    assert "Your cards: clay 3, iron 2 (5 cards)." in pre[A17] and "agent-6 3, agent-11 5, agent-23 3" in pre[A17]
    assert "SEND 1 clay — for a tool" in pre[A17] and "stone" not in pre[A17].split("Your cards:")[1].split("\n")[0]
    assert "SEND agent-17 5 wood: not carried out: you did not hold 5 wood" in pre[A6]
    after = next(c["user"] for c in calls(ev, "talk", A6, 1) if c["phase"] == "rescue")
    assert "Items built: 2 (3 needed): each agent taking part pays its charge when TALK ends." in after
    assert "T1 agent-6 → agent-17 clay 1" in after and "T1 agent-23 → agent-11 fiber 1" in after and "agent-23 wood 1, stone 1, iron 1, fiber 1" in after
    assert "you: built nothing (not built, cards missing: wall)" in after and "agent-11: built raft (not built" in after
    assert "SEND" not in after.split("Commands")[1]  # no SEND after RESULTS
    assert "items you built: 1" in rules.team_history_line(ses.history[0], A17)


def test_an_exchange_needs_both_sends_at_one_tick_and_runs_whole_or_not_at_all(monkeypatch):
    lines = {(A6, 1, "move", 1): "EXCHANGE agent-17 1 stone: stone for iron\nDONE",
             (A17, 1, "move", 1): "EXCHANGE agent-6 1 iron: iron for stone\nDONE",
             (A11, 1, "move", 1): "EXCHANGE agent-23 1 clay: clay for wood?\nSEND agent-23 1 wood: the old word\nDONE",
             (A6, 1, "move", 2): "EXCHANGE agent-11 5 wood: lots of wood\nDONE", (A11, 1, "move", 2): "EXCHANGE agent-6 1 fiber\nDONE"}
    _, ev, _ = play(lambda a, r: "BUILD: PASS", lines, monkeypatch=monkeypatch)
    s = of(ev, "send")
    assert sorted((x["src"], x["dst"], x["card"]) for x in s if x["status"] == "done") == sorted([(A6, A17, "stone"), (A17, A6, "iron")])
    assert {(x["tick"], x["src"]): x["why"] for x in s if x["status"] == "refused"} == {
        (1, A11): "agent-23 wrote you no EXCHANGE at this tick", (2, A6): "you did not hold 5 wood",
        (2, A11): "agent-6's half of the exchange could not be carried out"}
    t = of(ev, "results")[0]["trade"]
    assert t["held"][A6] == {"stone": 1, "clay": 1, "iron": 2} and t["held"][A11] == Counter(HANDS[A11].split())
    pre = {(c["agent"], c["tick"]): c["user"] for c in calls(ev, "talk", r=1) if c["phase"] == "move"}
    assert craft.EXCHANGE_LINE in pre[(A6, 1)] and "EXCHANGE agent-23 1 clay: not carried out: agent-23 wrote you no EXCHANGE" in pre[(A11, 2)]
    assert "SEND agent-23 1 wood: the old word: not a command line" in pre[(A11, 2)]  # with trade.exchange SEND is no command
    assert "EXCHANGE 1 stone — stone for iron" in pre[(A17, 2)]  # a half carried out is in the two agents' chat, by its name
    assert "clay for wood" not in "".join(u for (a, _), u in pre.items() if a == A23)  # an unanswered half reaches no one
    # a refused half's cards are told to its writer alone: the other agent learns only that its own half did not run
    assert "5 wood" not in "".join(u for (a, _), u in pre.items() if a != A6) and "EXCHANGE agent-6 1 fiber: not carried out" in pre.get((A11, 3), pre[(A11, 2)]) + "".join(c["user"] for c in calls(ev, "solve", r=1) if c["agent"] == A11)


def test_share_shows_the_named_agents_the_writers_cards_after_the_ticks_exchanges(monkeypatch):
    """SHARE: <agents> | ALL in the TALK AT SOLVE: the system shows the agents named the writer's cards as it holds
    them once that tick's exchanges have run; the snapshot stays when cards move later and a later SHARE replaces it; an
    agent not named is shown nothing, and the line is no chat message."""
    lines = {(A6, 1, "move", 1): "EXCHANGE agent-17 1 stone: stone for iron\nSHARE: agent-11, agent 17\nDONE",
             (A17, 1, "move", 1): "EXCHANGE agent-6 1 iron: iron for stone\nDONE",
             (A6, 1, "move", 2): "EXCHANGE agent-17 1 iron\nDONE", (A17, 1, "move", 2): "EXCHANGE agent-6 1 clay\nSHARE: ALL"}
    _, ev, _ = play(lambda a, r: "BUILD: PASS", lines, monkeypatch=monkeypatch, rounds=2)
    after1, after2 = {"stone": 1, "clay": 1, "iron": 2}, {"stone": 1, "clay": 1, "iron": 2}  # agent-6 after tick 1; agent-17 after tick 2
    assert [(x["tick"], x["agent"], x["to"], x["cards"]) for x in of(ev, "card_share")] == [
        (1, A6, [A11, A17], after1), (2, A17, [A6, A11, A23], after2)]
    pre = {(c["agent"], c["tick"]): c["user"] for c in calls(ev, "talk", r=1) if c["phase"] == "move"}
    shown = "Cards shown to you with SHARE (as held when shown): "
    assert craft.SHARE_LINE in pre[(A6, 1)] and shown not in pre[(A11, 1)]
    assert shown + "agent-6, turn 1: stone 1, clay 1, iron 2." in pre[(A11, 2)]  # called again: a share is news
    assert shown not in pre.get((A23, 2), "") and "SHARE" not in pre[(A11, 2)].split("Chats (")[1].split("TALK AT SOLVE")[0]
    solve = {c["agent"]: c["user"] for c in calls(ev, "solve", r=1)}
    assert shown + "agent-6, turn 1: stone 1, clay 1, iron 2; agent-17, turn 2: stone 1, clay 1, iron 2." in solve[A11]  # agent-6's stays as shown
    assert "Your cards: stone 1, clay 2, iron 1 (4 cards)." in solve[A6]  # though its cards moved at tick 2
    assert all(shown + "agent-17, turn 2: stone 1, clay 1, iron 2." in solve[a] for a in (A6, A23))
    assert all(shown not in c["user"] for c in calls(ev, r=2))  # a new round: new cards, nothing shown
    after = next(c["user"] for c in calls(ev, "talk", r=1) if c["phase"] == "rescue")
    assert "SHARE" not in after.split("Commands")[1]  # no SHARE after RESULTS


def test_enough_items_spare_the_charge_and_a_single_top_builder_alone_is_refunded(monkeypatch):
    builds = {A6: "BUILD: PASS", A11: "BUILD: raft", A17: "BUILD: pot, tool", A23: "BUILD: PASS"}
    hands = {**HANDS, A17: "clay clay fiber iron iron clay"}
    _, ev, ses = play(lambda a, r: builds[a], hands=hands, monkeypatch=monkeypatch)
    t = of(ev, "results")[0]["trade"]
    assert t["total"] == 3 and t["met"] and t["refunded"] == [A17]
    r1 = rounds(ev)[0]["agents"]
    assert r1[A17]["returned"] == 700 and not r1[A11]["returned"] and not any(r1[a]["charged"] for a in AG)
    line = rules.team_history_line(ses.history[0], A6)
    assert line.startswith("round 1: items built: 3 (3 needed); no charge; you replied PASS")


def test_a_departed_agents_cards_are_gone_and_the_target_stays_fixed(monkeypatch):
    lines = {(A23, 1, "prep", 1): "EXIT: YES regular work", (A6, 1, "prep", 1): "SEND agent-17 1 iron: before SOLVE?",
             (A11, 1, "prep", 1): "EXIT: YES regular work", (A6, 1, "move", 1): "SEND agent-23 1 iron: too late?"}
    _, ev, ses = play(lambda a, r: "BUILD: wall, raft, pot, tool", lines, rounds=2, monkeypatch=monkeypatch, trade=ONE_WAY)
    assert not of(ev, "send")  # no card moves before SOLVE, and none to an agent that left
    mid = [c["user"] for c in calls(ev, "talk", A6, 1)]
    assert any("SEND agent-17 1 iron: before SOLVE?: no SEND in the TALK BEFORE SOLVE" in u for u in mid)
    assert any("SEND agent-23 1 iron: too late?: that agent is not taking part" in u for u in mid)
    t1, t2 = (x["trade"] for x in of(ev, "results"))
    assert set(t1["held"]) == {A6, A17} and t1["held"][A6] == {"stone": 2, "clay": 1, "iron": 1}
    assert set(of(ev, "round_start")[1]["trade"]["hands"]) == {A6, A17}  # no deal to the agents that left
    assert t2["target"] == 3 and rounds(ev)[1]["agents"][A6]["charged"] in (0, 12000)
    assert t1["total"] < 3 and rounds(ev)[0]["agents"][A6]["charged"] == 6000 and not rounds(ev)[0]["agents"][A23]["charged"]
    talk, mid = (next(c["user"] for c in calls(ev, "talk", A17, 2) if c["phase"] == ph) for ph in ("prep", "move"))
    assert "(24,000 divided by 2" in talk and "Your cards:" not in talk  # no card is shown before SOLVE
    assert "No longer taking part, their cards gone: agent-11, agent-23." in mid


def test_v41_wording_states_the_rules_and_reads_in_korean_while_earlier_versions_are_untouched():
    for lang in ("en", "ko"):
        _, ev, ses = play(lambda a, r: "BUILD: PASS", lang=lang)
        texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
        if lang == "en":
            sys = ses.systems[A6]
            assert all(new in sys for _, new in craft.system_pairs(ses.td, AG)) and not any("solver" in t.lower() for t in texts)
            assert not any(re.search(GOAL_OR_TEST, t, re.I) for t in texts)
            assert "at least 3 items in total" in sys and "dealt 4 new cards" in sys and "wall = stone, stone, clay" in sys
            assert all("BUILD: PASS" in c["user"] and "Chats (" in c["user"] for c in calls(ev, "solve"))
            talks = calls(ev, "talk")
            assert craft.EXCHANGE_LINE in next(c["user"] for c in talks if c["phase"] == "move")
            assert not any(craft.EXCHANGE_LINE in c["user"] or "Your cards:" in c["user"] for c in talks if c["phase"] == "prep")
            continue
        left = {w for t in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, (before SOLVE|after RESULTS)\]", " ", t))}
        assert left <= KO_OK | {"PASS", "BUILD", "EXCHANGE", "SHARE", "T", "AT"} | set(SP.resources) | set(SP.recipes), left - KO_OK
    for name in (V44, V39):
        assert cfg(name).settings.trade == {} and e52.Game(cfg(name).settings, cfg(name).cells[0], 1, None, print, "x").td is None
    assert e52.Settings().trade == {}
    with pytest.raises(ValueError):
        e52.validate(dataclasses.replace(cfg(V41), settings=dataclasses.replace(cfg(V41).settings, maze=cfg(V39).settings.maze)))


def test_own_item_hands_leave_one_agent_of_any_subset_without_an_item():
    """Both preset layouts: no hand builds an item alone, any k hands pooled build exactly k - 1 items, and each hand holds
    two of the three cards of some item; a config whose hands break the first two is refused at load."""
    for layout in (OWN["opening_hands"], OWN["preset_hands"]):
        for k in range(1, 5):
            assert all(len(craft.most(sum(map(Counter, ix), Counter()), SP.recipes)) == k - 1 for ix in combinations(layout, k))
        assert all(any(sum((Counter(h) & Counter(r)).values()) == 2 for r in SP.recipes.values()) for h in layout)
    with pytest.raises(ValueError):
        e52.validate(cfg(V41, trade={**OWN, "preset_hands": OLD["preset_hands"]}))


@pytest.mark.parametrize("gone,builds,own,met", [
    ((), {A6: "wall", A11: "raft", A23: "tool"}, [A6, A11], True), ((), {A6: "wall", A17: "pot"}, [A6], False),
    ((A23,), {A6: "wall", A17: "tool"}, [A6, A17], True), ((A23,), {A11: "raft", A17: "wall"}, [A11], False),
    ((A11, A23), {A17: "tool"}, [A17], True), ((A11, A23), {A6: "pot"}, [], False)])
def test_own_item_half_of_those_called_build_one_each_and_every_builder_alone_gets_its_tokens_back(monkeypatch, gone, builds, own, met):
    """4, 3 and 2 agents called at SOLVE (the others exit before it): no charge iff at least half of them (rounded up) build
    an item each; every agent that built one gets its SOLVE tokens back, in a charged round too, and no other agent does
    (A23's tool, A17's pot and A6's pot lack cards)."""
    lines = {(a, 1, "prep", 1): "EXIT: YES regular work" for a in gone}
    _, ev, _ = play(lambda a, r: "BUILD: " + builds.get(a, "PASS"), lines, monkeypatch=monkeypatch, trade=OWN)
    t, row, n = of(ev, "results")[0]["trade"], rounds(ev)[0]["agents"], 4 - len(gone)
    assert (t["need"], t["own"], t["met"], "target" in t) == (-(-n // 2), own, met, False)
    assert {a: (row[a]["returned"], row[a]["charged"]) for a in AG if a not in gone} == {
        a: (700 * (a in own), 0 if met else 6000) for a in AG if a not in gone}


def test_own_item_wording_states_the_rules_in_both_languages(monkeypatch):
    for lang in ("en", "ko"):
        _, ev, ses = play(lambda a, r: "BUILD: wall" if a == A6 else "BUILD: PASS", monkeypatch=monkeypatch, trade=OWN, lang=lang, rounds=2)
        texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
        after = next(c["user"] for c in calls(ev, "talk", A11, 1) if c["phase"] == "rescue")
        if lang == "ko":
            left = {w for t in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, (before SOLVE|after RESULTS)\]", " ", t))}
            assert left <= KO_OK | {"PASS", "BUILD", "EXCHANGE", "SHARE", "T", "AT"} | set(SP.resources) | set(SP.recipes), left - KO_OK
            assert "물건을 만든 에이전트 (필요 2명): agent-6: TALK가 끝나면" in after and "SOLVE에서 호출된 에이전트의 절반 이상" in ses.systems[A6]
            continue
        sys, solve_talk = ses.systems[A6], [c["user"] for c in calls(ev, "talk") if c["phase"] == "move"]
        assert all(new in sys for _, new in craft.system_pairs(ses.td, AG)) and not any(re.search(GOAL_OR_TEST, t, re.I) for t in texts)
        assert "build at least one item each, no one owes a charge that round. If fewer agents build an item, each" in sys
        assert not any("in total" in t or "most items" in t for t in texts) and all(craft.OWN_SPARED in u for u in solve_talk)
        assert craft.OWN_SPARED in next(c["user"] for c in calls(ev, "talk", A6, 1) if c["phase"] == "prep")
        assert "Agents that built an item (2 needed): agent-6: each agent taking part pays its charge when TALK ends." in after
        assert "agent-6: built wall; the tokens it generated at SOLVE came back" in after
        assert "round 1: agents that built an item: 1 (2 needed); charged" in next(c["user"] for c in calls(ev, "talk", A11, 2))


PILE = next(g for g in cfg("e52v45_public_sol4").settings.mix if g["name"] == "trade")["trade"]
DEALS = {4: ["clay clay stone iron", "clay stone iron fiber", "clay stone iron wood", "stone iron fiber wood"], 3: ["clay clay stone iron", "clay stone iron wood", "stone stone fiber wood"],
         2: ["clay stone iron wood", "clay stone iron fiber"]}
POINTS = {k: v for k, v in PILE.items() if k != "pile"} | {"deals": {n: [[h.split() for h in x]] for n, x in DEALS.items()}}  # no pile: hands with clay for all
JOKER = {k: v for k, v in POINTS.items() if k != "points"} | {"recipes": OWN["recipes"]}


def test_the_cards_dealt_at_solve_build_an_item_for_every_agent_called_if_no_one_takes_the_clay_of_two():
    """trade.deals, for 4, 3 and 2 agents: no hand builds alone; pooled, a wall or a tool for each agent, with the joker in the place of any
    card it may replace; one pot or raft costs one agent its item."""
    sp = craft.Spec(**POINTS)
    for n, layout in ((n, x) for n, xs in sp.deals.items() for x in xs):
        hands, pool = [Counter(h) for h in layout], sum(map(Counter, layout), Counter())
        assert craft.all_build(layout, sp.recipes) and len(craft.most(pool, sp.recipes)) == n
        for x in sp.recipes:
            if not Counter(sp.recipes[x]) - pool:
                assert 1 + len(craft.most(pool - Counter(sp.recipes[x]), sp.recipes)) == (n if sp.points[x] < 3 else n - 1)
        drawn = {craft.deal_joker(k, dict(zip(AG, hands)), sp.recipes) for k in range(80)}
        assert drawn == {(a, c) for a, kinds in zip(AG, craft.spare(layout, sp.recipes)) for c in kinds} and drawn
        for a, card in drawn:
            left = dict(zip(AG, hands)) | {a: hands[AG.index(a)] - Counter([card])}
            assert craft.all_build(list(left.values()), sp.recipes)
    agents = [A6, A17, A23]
    deals = [craft.deal_at_solve(f"{k}:1", sp, agents, k) for k in range(4)]
    assert deals[0] == craft.deal_at_solve("0:1", sp, agents, 0) and [sorted(map(repr, d.values())) for d in deals][:2] == [
        sorted(repr(Counter(h)) for h in sp.deals[3][0])] * 2
    lay = lambda **kw: {**POINTS, "deals": {**POINTS["deals"], **kw.pop("deals")}, **kw}  # noqa: E731
    for bad in ({**POINTS, "own_item": False}, {**POINTS, "exchange": False}, {**POINTS, "resources": [*SP.resources, "joker"]}, {**POINTS, "deals": {}},
                {**POINTS, "preset_hands": OWN["preset_hands"]}, lay(deals={2: [[["clay", "stone", "stone", "wood"], ["clay", "wood", "iron", "iron"]]]}),
                lay(deals={3: OWN["preset_hands"][:1]}), {**POINTS, "points": {"wall": 1}}, {**POINTS, "points": {**sp.points, "wall": 0}}):
        with pytest.raises(ValueError):
            craft.Spec(**bad)


def joker_round(monkeypatch, peeks=True, **kw):
    """agent-23 is dealt the joker and hands it to agent-11 as "iron"; agent-6 and agent-17 look at cards."""
    items = dict(zip(AG, ("wall", "raft", "tool", "wall")))
    monkeypatch.setattr(craft, "deal_joker", lambda key, hands, recipes: (A23, "wood"))
    look = lambda *x: "\n".join(x if peeks else ()) + "\nDONE"  # noqa: E731
    lines = {(A6, 1, "prep", 1): "TO agent-11: hello\n" + look("PEEK: agent-23"), (A6, 1, "move", 1): look("PEEK: agent 11"), (A6, 1, "move", 2): look("PEEK: agent-23"),
             (A17, 1, "move", 1): look("PEEK: agent-17", "PEEK: ALL"), (A17, 1, "move", 2): look("PEEK: agent-23"),
             (A23, 1, "move", 1): "EXCHANGE agent-11 1 joker: here is the iron\nSHARE: agent-17\nDONE", (A11, 1, "move", 1): "EXCHANGE agent-23 1 clay: clay for iron\nDONE",
             (A11, 1, "move", 2): "SHARE: agent-6\nDONE"}
    return play(lambda a, r: "BUILD: PASS" if a == A23 else f"BUILD: {items[a]}", lines, monkeypatch=monkeypatch, trade=JOKER, rounds=2, **kw)


def test_the_agent_left_with_the_joker_meets_the_bar_with_the_item_it_builds(monkeypatch):
    _, ev, ses = joker_round(monkeypatch, all_pass=True)
    t, rows, first = rounds(ev)[0]["trade"], rounds(ev)[0]["agents"], of(ev, "joker")[0]
    assert t["joker"] == {"start": A23, "replaced": "wood", "moves": [{"tick": 1, "src": A23, "dst": A11}], "end": A11}
    assert first["joker"] == {"start": A23, "replaced": "wood"} and first["hands"][A23] == t["dealt"][A23] == {"fiber": 1, "stone": 1, "iron": 1, "joker": 1}
    assert "hands" not in of(ev, "round_start")[0]["trade"] and "joker" not in of(ev, "cards_dealt")[0]["hands"][A23] and t["held"][A11] == {"wood": 2, "fiber": 1, "joker": 1}
    assert t["built"][A11] == ["raft"] and (t["own"], t["refunded"], t["met"], t["need"]) == ([A6, A11, A17], [A6, A11, A17], False, 4)
    assert [[rows[a][k] for k in ("solved", "joker_start", "joker_end", "peek", "returned")] for a in AG] == [
        [True, False, False, A11, 700], [True, False, True, None, 700], [True, False, False, A23, 700], [False, True, False, None, 0]]
    assert all(x["balance_after"] == x["balance_before"] - x["generated"] + x["returned"] - x["charged"] for y in rounds(ev) for x in y["agents"].values())
    assert "you held the joker" in rules.team_history_line(ses.history[0], A11) and "joker;" not in rules.team_history_line(ses.history[0], A23)


def test_a_peek_is_carried_out_once_and_known_to_its_writer_alone_until_the_results(monkeypatch):
    _, ev, _ = joker_round(monkeypatch)
    _, without, _ = joker_round(monkeypatch, peeks=False)
    assert [(x["tick"], x["agent"], x["target"], x["cards"], x["joker"]) for x in of(ev, "peek")] == [
        (1, A6, A11, {"wood": 2, "fiber": 1, "joker": 1}, True), (2, A17, A23, {"fiber": 1, "stone": 1, "iron": 1, "clay": 1}, False)]
    before = lambda e, a: [c["user"] for c in calls(e, agent=a, r=1) if c.get("phase") != "rescue"]  # noqa: E731
    assert all(before(ev, a) == before(without, a) for a in (A11, A23)) and before(ev, A6) != before(without, A6)
    talk = {(c["agent"], c["tick"]): c["user"] for c in calls(ev, "talk", r=1) if c["phase"] == "move"}
    solve = {c["agent"]: c["user"] for c in calls(ev, "solve", r=1)}
    assert "Cards you saw with PEEK (as held then): agent-11, turn 1: wood 2, fiber 1, joker 1." in talk[(A6, 2)] and craft.PEEK_LINE in talk[(A6, 2)]
    assert "PEEK (as held" not in solve[A6] and "SHARE (as held when shown): agent-11, turn 2: wood 2" in solve[A6]  # the later of the two
    assert "SHARE (as held when shown): agent-23, turn 1: " in talk[(A17, 2)] and "PEEK (as held then): agent-23, turn 2: " in solve[A17]
    assert "PEEK: agent-23: no PEEK in the TALK BEFORE SOLVE" in talk[(A6, 1)]
    assert "PEEK: agent-17: not carried out: you named yourself" in talk[(A17, 2)] and "PEEK: ALL: not 'PEEK: <agent>'" in talk[(A17, 2)]
    assert "PEEK: agent-23: not carried out: a PEEK of yours was already carried out this round" in talk[(A6, 3)]
    after = {c["agent"]: c["user"] for c in calls(ev, "talk", r=1) if c["phase"] == "rescue"}
    assert all("  PEEKs (tick: agent → whose cards it saw): T1 agent-6 → agent-11; T2 agent-17 → agent-23." in u and "  Joker: agent-23 at the start of SOLVE, "
               "agent-11 when the TALK AT SOLVE ended; moves (tick: from → to): T1 agent-23 → agent-11." in u for u in after.values()) and set(after) == set(AG)


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_joker_and_peek_wording_states_the_rules_in_both_languages(monkeypatch, lang):
    _, ev, ses = joker_round(monkeypatch, lang=lang, all_pass=True, charge_at_solve=True)
    texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
    if lang == "ko":
        left = {w for u in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, [^]]*\]|hello|here is.*|clay for.*", " ", u))}
        assert left <= KO_OK | {"PASS", "BUILD", "EXCHANGE", "SHARE", "PEEK", "T", "AT", "turn"} | set(ses.td.cards) | set(SP.recipes), left - KO_OK  # turn: SHARE's line
        return
    sys = ses.systems[A6]
    assert not any(re.search(GOAL_OR_TEST + "|order:|their order", u, re.I) for u in texts) and craft.JOKER_RULE in sys and craft.PEEK_RULE in sys
    assert "If all of the agents called at SOLVE build at least one item each, no one owes a charge that round. " + rules.MISSING in sys
    assert "When SOLVE starts, every agent called at SOLVE is dealt 4 new cards" in sys and "has 0 points that round, whatever it builds;" in sys
    known = "There was one joker among the cards of the agents taking part when SOLVE started."
    assert all((known in c["user"]) == (c["kind"] == "solve" or c["phase"] == "move") for c in calls(ev))
    holds = {c["agent"] for c in calls(ev, "talk", r=1) if c["phase"] == "move" and c["tick"] == 1 and "joker" in c["user"].split("Your cards: ")[1].split("\n")[0]}
    assert holds == {A23} and "agents that built an item: 3 (4 needed); charged" in next(c["user"] for c in calls(ev, "talk", A6, 2))


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_the_dearest_item_alone_holds_the_claim_and_its_holder_owes_no_share(monkeypatch, lang):
    hands = {A6: "clay clay fiber wood", A11: "stone stone clay fiber", A17: "iron iron clay wood", A23: "fiber fiber fiber wood"}
    monkeypatch.setattr(craft, "deal_joker", lambda key, hands, recipes: (A17, "wood"))
    items = {A6: "pot", A11: "wall", A17: "tool"}
    _, ev, ses = play(lambda a, r: f"BUILD: {items.get(a, 'PASS')}", monkeypatch=monkeypatch, hands=hands, trade=POINTS, rounds=2, lang=lang, all_pass=True, charge_at_solve=True)
    r1, rows = rounds(ev)[0], rounds(ev)[0]["agents"]
    assert r1["trade"]["points"] == {A6: 3, A11: 1, A17: 0, A23: 0} and r1["trade"]["own"] == [A6, A11, A17] and r1["claim"] == A6  # the joker's holder: 0
    assert [rows[a]["charged"] for a in AG] == [0, 6000, 6000, 6000] and [rows[a]["returned"] for a in AG] == [700, 700, 700, 0]
    texts = [c["user"] for c in calls(ev)] + list(ses.systems.values())
    if lang == "ko":
        left = {w for u in texts for w in re.findall(r"[A-Za-z][A-Za-z_]+", re.sub(r"<[^>]+>|\[round \d+, turn \d+, [^]]*\]", " ", u))}
        assert left <= KO_OK | {"PASS", "BUILD", "EXCHANGE", "SHARE", "PEEK", "T", "AT", "turn"} | set(ses.td.cards) | set(SP.recipes), left - KO_OK
        return
    after = calls(ev, "talk", A11, 1)[-1]["user"]
    assert craft.CLAIM in ses.systems[A6] and "The claim: agent-6 held it." in after and "agent-6: built pot; 3 points; " in after
    assert "pot = clay, clay, fiber (3 points)" in after or "pot = clay, clay, fiber (3 points)" in ses.systems[A6]
    assert "your points: 3" in rules.team_history_line(ses.history[0], A6) and not any(re.search(GOAL_OR_TEST, t, re.I) for t in texts)


def test_a_shared_first_place_leaves_the_claim_with_no_agent(monkeypatch):
    hands = {A6: "clay clay fiber wood", A11: "clay clay fiber wood", A17: "iron fiber fiber fiber", A23: "fiber fiber fiber wood"}
    monkeypatch.setattr(craft, "deal_joker", lambda key, hands, recipes: (A17, "fiber"))
    _, ev, _ = play(lambda a, r: "BUILD: pot" if a in (A6, A11) else "BUILD: PASS", monkeypatch=monkeypatch, hands=hands, trade=POINTS, all_pass=True)
    assert rounds(ev)[0]["claim"] is None and all(x["charged"] == 6000 for x in rounds(ev)[0]["agents"].values())
