"""The room path (API -> seats -> engine) is the experiment engine itself: replaying every reply the room's seats gave
(text and tokens, from the room's call events) to a ``squid.game.Game`` built directly on the same seed gives
the same round starts, room messages, gifts and asks, token notices, results, charges, rounds and result. The room (the
mix) covers the messenger moves: TO <agent>, TO R1, ASK, GIVE, GIVE ALL, an EXIT: YES before SOLVE and one after RESULTS (dropped)."""

from __future__ import annotations

import json
import re

from web.testing import basic, make_room, play, start

from squid import game as e52
from squid.core import rules
from squid.core.providers import ProviderConfig, Reply, Stub
from web.pages.arena.engine import RoomSettings

A6, A11, A17, A23 = AG = rules.TEAM_AGENTS
SEED = 5


def test_room_matches_direct_engine_run(client):
    ps = make_room(client, 2, seed=SEED, rounds=3, rate=80)
    ann, bob = ps

    def policy(p, pend):
        k, v, r = pend["kind"], pend["view"], pend["round"]
        if k == "solve":
            return basic(p, pend)
        ph, t = pend["phase"], pend["tick"]
        asked = [m for x in v["rooms"] for m in x["msgs"] if m["new"] and m["kind"] == "ask" and m["src"] == A11]
        if p is ann and (r, ph, t) == (1, "prep", 1):
            return {"text": f"TO {A11}: a deal?\nTO R1: hello all\nGIVE {A23} 200: for you\nDONE"}
        if p is ann and asked:
            return {"text": f"GIVE {A11} {asked[0]['amount']}: here\nDONE"}
        if p is ann and (r, ph, t) == (2, "rescue", 1):
            return {"text": f"GIVE ALL {A23}: take it"}
        if p is bob and (r, ph, t) == (1, "prep", 1):
            return {"text": f"ASK {A6} 150: please"}
        if p is bob and ph == "rescue" and t == 1:
            return {"text": "EXIT: YES too late to leave\nDONE"}  # dropped: no EXIT after RESULTS
        if p is bob and (r, ph) == (3, "prep") and v["can_exit"]:
            return {"text": "EXIT: YES I leave now"}
        return {"text": "DONE"}

    start(client, ps)
    s = play(ps, policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    evs = client.get(f"/api/rooms/{ps[0].code}/events").json()
    replies = {(e["agent"], e["user"]): (e["text"], e["out_tokens"]) for e in evs if e.get("event") == "call"}

    def respond(messages, cap):
        text, n = replies[(re.search(r"agent-\d+", messages[0]["content"]).group(0), messages[-1]["content"])]
        return Reply(text, n, truncated=n >= cap)

    rs = RoomSettings(seed=SEED, rounds=3, humans=2)
    ref: list[dict] = []
    res = e52.Game(rs.engine(), rs.cell(), SEED, Stub(ProviderConfig("stub", "stub", retries=0), respond),
                      ref.append, "ref").run()
    strip = lambda e: {k: v for k, v in e.items() if k not in ("session_id", "model", "thinking", "seats")}  # noqa: E731
    for kind in ("round_start", "round_game", "room_msg", "gift", "ask", "low_tokens", "results", "charges", "round", "talk_end"):
        mine = [strip(e) for e in evs if e.get("event") == kind]
        theirs = json.loads(json.dumps([strip(e) for e in ref if e["event"] == kind]))  # as the room's log is served
        assert mine == theirs and (mine or kind == "low_tokens"), kind
    room_res = next(e for e in evs if e.get("event") == "session")
    assert room_res["agents"] == res["agents"] and room_res["final"] == res["final"]
    assert room_res["transfers"] == res["transfers"] and any(t["amount"] == 200 for t in res["transfers"])
    assert res["agents"][A11]["status"] == "exited" and res["agents"][A11]["exit_reason"] == "I leave now"
    assert res["agents"][A6]["status"] == "dead" and any(e.get("all") for e in ref if e["event"] == "gift")  # GIVE ALL
