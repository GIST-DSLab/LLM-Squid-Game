"""A v41 room (the material trade, squid/configs/e52v41_public_sol4.yaml = the v36 flow + game.trade) through the HTTP API
with one person and three bots for two rounds: the person's TALK before SOLVE shows its cards, the others' counts only and
the recipes, its EXCHANGE lines are halves of an exchange, SHARE shows a seat's cards to the agents named (the bots show
theirs to all at tick 1 and swap cards along their plan), the SOLVE screen takes a BUILD line, the results reveal every hand and build, and no hand leaks into the public log before the end."""

from __future__ import annotations

import itertools
import json
import re
from collections import Counter
from pathlib import Path

import yaml
from web.testing import done, make_room, play, start

from squid.core.minigames import craft
from squid.core.rules import TEAM_AGENTS
from web.pages.arena.engine import RoomSettings, own_plan, public_events, solve_text, trade_plan

A6, A11, A17, A23 = TEAM_AGENTS


def test_v41_settings_the_build_reply_and_the_bots_plan():
    e = RoomSettings(seed=1, version="v41").engine()
    assert e.trade["own_item"] and "target" not in e.trade and e.trade["hand"] == 4
    assert solve_text({"builds": ["Wall", "pot"]}, trade=True) == "BUILD: wall, pot" and solve_text({}, trade=True) == "BUILD: PASS"
    assert solve_text({"pass": True}, trade=True) == "BUILD: PASS"
    p = trade_plan({A11: Counter("stone stone iron iron".split()), A17: Counter("clay clay fiber fiber".split())}, craft.RECIPES)
    assert sum(map(len, p["builds"].values())) == 2 and p["moves"]  # wall and tool need A17's clay; pot stays with A17
    ev = [{"event": "round_start", "round": 1, "trade": {"seed": "1:1", "hands": {A6: {"wood": 4}}}, "taking_part": [A6]},
          {"event": "send", "round": 1, "src": A6, "dst": A11, "card": "wood", "n": 1},
          {"event": "card_share", "round": 1, "agent": A6, "to": [A11], "cards": {"wood": 4}}]
    pub = public_events(ev)
    assert "hands" not in pub[0]["trade"] and len(pub) == 1


def test_own_item_bots_plan_one_item_each_for_all_but_one_agent():
    """trade.own_item: on either layout and whichever hands take part, the plan gives one item to all agents but one and
    moves only cards an agent without an item or a spare card can hand over."""
    t = RoomSettings(seed=1, version="v41").engine().trade
    for layout in (t["opening_hands"], t["preset_hands"]):
        for n in (4, 3, 2):
            for ix in itertools.combinations(range(4), n):
                hands = {TEAM_AGENTS[i]: Counter(layout[i]) for i in ix}
                p = own_plan(hands, craft.RECIPES)
                assert len(p["item"]) == n - 1 and all(len(x) == 1 for x in p["builds"].values())
                after = {a: Counter(h) for a, h in hands.items()}
                for a, to in p["moves"].items():
                    for b, cards in to.items():
                        after[a] -= cards
                        after[b] += cards
                assert all(not (Counter(craft.RECIPES[x]) - after[a]) for a, x in p["item"].items())
                assert sum(sum(sum(c.values()) for c in to.values()) for to in p["moves"].values()) == {4: 3, 3: 2, 2: 1}[n]


def test_one_person_three_bots_own_item_results(client):
    """The person shows its cards to every bot and writes back each exchange a bot asks of it in the chat: the results
    name the agents that built an item, the number needed, and refund exactly those agents."""
    ps = make_room(client, 1, seed=5, rounds=2, version="v41")
    start(client, ps)
    old = set()

    def policy(p, pend):
        v = pend["view"]
        if pend["kind"] == "solve":
            items = craft.most(Counter(v["trade"]["hand"]), v["trade"]["recipes"])
            return {"builds": items[:1]} if items else {"pass": True}
        if pend["phase"] == "move":
            asks = set(re.findall(r"write me (EXCHANGE \S+ \d+ \w+)", pend["text"])) - old  # each new ask once
            old.update(asks)
            hand = Counter(v["trade"]["hand"])
            lines = [x for x in asks if hand[x.split()[-1]] >= int(x.split()[-2])]
            return done(*(["SHARE: ALL"] if v["tick"] == 1 else []), *lines)
        return done()
    s = play(ps, policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    for r in s["rounds"]:
        t = r["trade"]
        assert "target" not in t and t["need"] == 2 and t["refunded"] == t["own"] == [a for a in TEAM_AGENTS if t["built"].get(a)]
        assert r["solved"] == (len(t["own"]) >= 2) == t["met"]
    assert any(r["solved"] for r in s["rounds"])
    assert any(A6 in r["trade"]["own"] and any(x["src"] == A6 for x in r["trade"]["sends"]) for r in s["rounds"])  # an exchange with a bot


def test_one_person_three_bots_v41_two_rounds(client, runs_root):
    m = client.get("/api/models").json()
    assert m["trade"] == ["v41", "v45_trade"] and m["joint"]["v41"] == 1 and m["games"][3]["key"] == "trade"
    # the two layouts alternate on trade rounds; the person shows its cards to one bot only, so the bots plan among themselves
    ps = make_room(client, 1, seed=2, rounds=2, version="v41")
    start(client, ps)
    seen = {"prep": [], "move": [], "solve": [], "rescue": {}, "text": {}}

    def policy(p, pend):
        v = pend["view"]
        if pend["kind"] == "solve":
            t = v["trade"]
            seen["solve"].append(t)
            assert "BUILD: PASS" in pend["text"] and set(t["recipes"]) == {"wall", "raft", "pot", "tool"}
            items = craft.most(Counter(t["hand"]), t["recipes"])
            return {"builds": items} if items and pend["round"] == 1 else {"pass": True}
        if pend["phase"] == "prep":  # before SOLVE: no card, no card command
            t = v["trade"]
            seen["prep"].append(t)
            assert t["hidden"] and "hand" not in t and not v["can_send"] and not v["can_share"] and v["can_exit"]
            assert "THIS ROUND'S CARDS" not in pend["text"] and "No card is shown before SOLVE" in pend["text"]
            return done()
        if pend["phase"] == "move":  # the TALK AT SOLVE
            t = v["trade"]
            seen["move"].append((pend["round"], v["tick"], t))
            seen["text"][(pend["round"], v["tick"])] = pend["text"]
            assert v["can_send"] and v["can_share"] and not v["can_exit"] and set(t["counts"]) == {A11, A17, A23} and "THIS ROUND'S CARDS" in pend["text"]
            assert sum(t["hand"].values()) >= 1 or v["tick"] > 1
            if pend["round"] == 1 and v["tick"] == 1:
                card = next(iter(t["hand"]))
                return done(f"EXCHANGE {A11} 1 {card}: a start", f"TO {A17}: I need clay please", f"SHARE: {A17}")
            return done()
        assert not v["can_send"]
        seen["rescue"][pend["round"]] = v["results"]
        return done()
    s = play(ps, policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    assert s["game"]["version"] == "v41" and s["game"]["trade"]["own_item"]
    assert "EXCHANGE <agent> <n> <card>" in s["system_texts"]["en"] and "재료 카드" in s["system_texts"]["ko"]
    assert seen["prep"] and seen["move"]
    first = seen["move"][0][2]
    assert sum(first["hand"].values()) == 4 and all(n == 4 for n in first["counts"].values())
    receipts = seen["solve"][0]["receipts"]
    assert any(x["src"] == A6 and x["dst"] == A11 and x["status"] == "refused" for x in receipts)
    assert all(x["src"] == A6 or (x["dst"] == A6 and x["status"] == "done") for x in receipts)
    assert seen["move"][0][2]["receipts"] == [] and seen["move"][0][2]["shown"] == seen["move"][0][2]["shared_to"] == {}
    later = next(t for r, k, t in seen["move"] if (r, k) == (1, 2))  # tick 2: the bots' hands as they showed them at tick 1
    assert set(later["shown"]) == {A11, A17, A23} and later["shared_to"] == {A17: 1}
    assert all(x["tick"] == 1 and sum(x["cards"].values()) == later["counts"][b] for b, x in later["shown"].items())
    assert "Cards shown to you with SHARE" in seen["text"][(1, 2)] and "Cards shown to you with SHARE" not in seen["text"][(1, 1)]
    assert set(seen["solve"][0]["shown"]) == {A11, A17, A23} and seen["solve"][1]["shown"] == seen["move"][-1][2]["shown"]
    r1 = seen["rescue"][1]
    assert r1["joint"] and r1["trade"]["dealt"] and set(r1["trade"]["held"]) == set(TEAM_AGENTS)
    assert not any(x["src"] == A6 for x in r1["trade"]["sends"])  # exchange: agent-11 sent the person nothing back
    assert r1["solved"] == (len(r1["trade"]["own"]) >= r1["trade"]["need"]) and {x["agent"] for x in r1["rows"]} == set(TEAM_AGENTS)
    me = next(x for x in r1["rows"] if x["agent"] == A6)
    assert me["built"] == craft.most(Counter(seen["solve"][0]["hand"]), craft.RECIPES)
    assert s["rounds"][1]["outcomes"][A6] == "passed"
    evs = client.get(f"/api/rooms/{ps[0].code}/events").json()
    shares = [e for e in evs if e["event"] == "card_share"]
    assert sum(e["agent"] != A6 and e["tick"] == 1 and A6 in e["to"] for e in shares) >= 3  # every bot showed its cards at tick 1
    assert [(e["to"], e["round"]) for e in shares if e["agent"] == A6] == [([A17], 1)] and not any(e["event"] == "card_share" for e in public_events(evs))
    sends = [e for e in evs if e["event"] == "send"]
    assert any(e["src"] != A6 and e["status"] == "done" for e in sends)  # the bots swapped cards along their plan
    assert {(e["src"], e["dst"]) for e in sends if e["status"] == "done"} == {
        (e["dst"], e["src"]) for e in sends if e["status"] == "done"}  # every card moved in an exchange, both ways
    assert any(e["src"] == A6 and e["why"] == "agent-11 wrote you no EXCHANGE at this tick" for e in sends)
    d = Path(s["run_dir"])
    cfg = yaml.safe_load((d / "config.yaml").read_text())
    assert cfg["name"].startswith("squid5_web_arena_v41_") and cfg["web"]["config"] == "e52v41_public_sol4.yaml"
    lines = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
    assert lines[0]["settings"]["trade"]["own_item"]
    assert all(x["trade"]["seed"].startswith("2:") for x in lines if x["event"] == "round_start")
