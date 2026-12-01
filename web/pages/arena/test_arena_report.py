"""12-01 researcher: the end screen's play report (engine.play_report): each seat's type from the game's own record."""

from __future__ import annotations

from web.pages.arena.engine import PLAY_TYPES
from web.testing import make_room, play, start
from web.pages.arena.test_arena_v40 import answer


def test_a_finished_game_reports_every_seats_type_my_closest_seat_and_my_rounds(client, runs_root):
    ps = make_room(client, 1, seed=5, rounds=2, game="signal_joint")
    start(client, ps)
    s = play(ps, answer, max_s=120)
    assert s["status"] == "finished", s["error"]
    rp = s["report"]
    me = ps[0].agent
    assert rp["me"] == me and rp["twin"] != me and set(rp["seats"]) == {"agent-6", "agent-11", "agent-17", "agent-23"}
    finals = [x["final"] for x in rp["seats"].values()]
    for a, x in rp["seats"].items():
        assert x["code"][0] == ("G" if x["given"] >= x["received"] else "K")
        assert x["code"][2] == ("▲" if x["final"] >= sum(finals) / 4 else "▼") and x["talk"] in "TQ"
        assert (x["type"], x["line"]) == PLAY_TYPES[x["code"]] and x["final"] == s["result"]["agents"][a]["final"]
        assert len(rp["series"][a]) == len(rp["rounds"]) + 1 and rp["series"][a][-1] == x["final"]
    assert all(q["src"] != me for q in rp["quotes"]) and all(m["round"] in rp["rounds"] for m in rp["moments"])
    assert len(PLAY_TYPES) == 8


def test_no_report_while_the_game_runs(client, runs_root):
    ps = make_room(client, 1, seed=5, rounds=2, game="signal_joint")
    start(client, ps)
    assert "report" not in ps[0].state()
