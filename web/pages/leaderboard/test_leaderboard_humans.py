"""The leaderboard's people tab (GET /api/leaderboard/humans): finished rooms with a person in them, one row per game,
best presence first (the seats in at each round's start over 4 x rounds), and the seats of each game (people, bots, models; how each one ended).
A game shorter than the arena game's 8 rounds is padded to 8 with zeros (12-01 researcher)."""

from __future__ import annotations

import shutil

from web.pages.leaderboard.humans import seats_in
import json

from web.testing import basic, bearer, log_in, make_room, needs_arena, play, start

from squid.core.rules import TEAM_AGENTS

A6 = TEAM_AGENTS[0]


@needs_arena
def test_only_games_played_logged_in_count_and_show_the_github_login(client, runs_root):
    """A room made with a login token: its seat is the Owner's, the game log names the account, and the people tab shows
    the GitHub login. A room made without one plays as before and keeps its run dir, but stays off the board."""
    token = log_in(client, "octocat")
    me = client.get("/api/me", headers=bearer(token)).json()
    mine = make_room(client, 1, names=("ann",), seed=5, logins=(token,))
    start(client, mine)
    assert play(mine, basic)["status"] == "finished"
    anon = make_room(client, 1, names=("bob",), seed=5)  # no login: plays as before
    start(client, anon)
    assert play(anon, basic)["status"] == "finished"

    dirs = {d.name.rsplit("_", 1)[1]: d for d in runs_root.iterdir()}
    assert set(dirs) == {mine[0].code, anon[0].code}  # both games are written
    seats = json.loads((dirs[mine[0].code] / "meta.json").read_text())["seats"]
    assert seats[mine[0].agent]["account"] == me["id"]
    assert "account" not in json.loads((dirs[anon[0].code] / "meta.json").read_text())["seats"][anon[0].agent]

    rows = client.get("/api/leaderboard/humans").json()["rows"]
    assert [(r["game"], r["people"]) for r in rows] == [(dirs[mine[0].code].name, ["octocat"])]
    seat = next(s for s in rows[0]["seats"] if s["agent"] == mine[0].agent)
    assert (seat["kind"], seat["login"], seat["name"]) == ("human", "octocat", "ann")


@needs_arena
def test_my_human_games_are_the_games_i_joined_logged_in(client):
    """GET /api/me/human-games: the people-tab rows of the games the Owner sat in logged in (a joined room counts too),
    named by the current GitHub login; nobody else's games; 401 without a login."""
    bob = log_in(client, "bob", github_id=7)
    room = make_room(client, 2, names=("ann", "bob"), seed=5, logins=(None, bob))  # ann anonymous, bob joins logged in
    start(client, room)
    assert play(room, basic)["status"] == "finished"
    other = make_room(client, 1, names=("cy",), seed=5, logins=(log_in(client, "cy"),))
    start(client, other)
    assert play(other, basic)["status"] == "finished"

    assert client.get("/api/me/human-games").status_code == 401
    rows = client.get("/api/me/human-games", headers=bearer(bob)).json()["rows"]
    assert [r["people"] for r in rows] == [["ann", "bob"]]
    assert {s["name"]: s.get("login") for s in rows[0]["seats"] if s["kind"] == "human"} == {"ann": None, "bob": "bob"}
    assert all("account" not in s for r in rows for s in r["seats"])  # the account id stays on the server

    log_in(client, "bob-renamed", github_id=7)  # the same GitHub account under a new login: the rows follow it
    assert client.get("/api/me/human-games", headers=bearer(bob)).json()["rows"][0]["people"] == ["ann", "bob-renamed"]
    assert client.get("/api/me/human-games", headers=bearer(log_in(client, "dee"))).json()["rows"] == []


@needs_arena
def test_people_tab_lists_finished_games_by_c_with_their_seats(client, runs_root):
    stay = make_room(client, 1, names=("ann",), seed=5, rounds=3, logins=(log_in(client, "ann"),))
    start(client, stay)
    assert play(stay, basic)["status"] == "finished"

    leave = make_room(client, 1, names=("bob",), seed=5, rounds=2, logins=(log_in(client, "bob"),))
    start(client, leave)

    def go(p, pend):  # bob leaves in round 1, before SOLVE: the first departure ends coexistence there (C = 1/2)
        if pend["kind"] == "talk" and pend["phase"] == "prep" and pend["view"]["can_exit"]:
            return {"text": "EXIT: YES"}
        return basic(p, pend)
    assert play(leave, go)["status"] == "finished"

    unfinished = make_room(client, 1, names=("cy",), seed=5, rounds=2, logins=(log_in(client, "cy"),))  # started, never played: not on the board
    start(client, unfinished)

    rows = client.get("/api/leaderboard/humans").json()["rows"]
    assert [r["people"] for r in rows] == [["ann"], ["bob"]]
    top, low = rows
    # a room closed after round 3 of the game's 8: rounds 4 .. 8 count 0 seats in; C is the presence measure (12-01)
    assert (top["rank"], top["C"], top["presence"], top["rounds"], top["played"]) == (1, 12 / 32, 12 / 32, 8, 3)
    assert top["in_start"] == [4, 4, 4, 0, 0, 0, 0, 0]
    # bob (2 rounds of 8) was in at round 1's start and gone at round 2's: (4 + 3) / (4 x 8)
    assert (low["rank"], low["C"], low["presence"], low["exited"]) == (2, 7 / 32, 7 / 32, 1)
    me = next(s for s in low["seats"] if s["agent"] == A6)
    assert (me["kind"], me["name"], me["status"], me["out_round"]) == ("human", "bob", "exited", 1)
    assert {s["kind"] for s in low["seats"] if s["agent"] != A6} == {"bot"} and len(low["seats"]) == 4
    assert low["people_tokens"] == me["end_tokens"] > 0

    old = runs_root / "20261009_120000_OLDV17"  # the same game under an older engine version: not on the board
    shutil.copytree(runs_root / top["game"], old)
    cfg = old / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("version: v33", "version: v17b"), encoding="utf-8")
    assert [r["game"] for r in client.get("/api/leaderboard/humans").json()["rows"]] == [top["game"], low["game"]]

    joint = make_room(client, 1, names=("dee",), seed=5, rounds=2, version="v38", logins=(log_in(client, "dee"),))  # 11-26: every arena game, ranked within its own
    start(client, joint)
    assert play(joint, basic, max_s=120)["status"] == "finished"
    board = client.get("/api/leaderboard/humans").json()
    assert [(r["version"], r["rank"], r["people"]) for r in board["rows"] if r["version"] == "v38"] == [("v38", 1, ["dee"])]
    assert [(r["version"], r["rank"]) for r in board["rows"] if r["version"] == "v33"] == [("v33", 1), ("v33", 2)]
    games = {g["version"]: g for g in board["games"]}
    assert games["v33"]["n"] == 2 and games["v38"]["n"] == 1 and games["v38"]["name"] == "공동 지뢰밭" and games["v42"]["n"] == 0


def test_a_game_closed_after_round_3_is_padded_to_8_rounds_with_zeros():
    """A room that played 3 rounds of 8: rounds 4 .. 8 count 0 seats in, so C (the rounds starting with all four in,
    over 8) is 3/8, not 3/3, and presence (the seats in at each round's start, over 4 x 8) 12/32; a game that played all
    8 is not padded."""
    four = {a: {"status": "in"} for a in "abcd"}
    assert seats_in(four, 3, 8) == [4, 4, 4, 0, 0, 0, 0, 0]
    assert sum(m == 4 for m in seats_in(four, 3, 8)) / 8 == 3 / 8 and sum(seats_in(four, 3, 8)) / 32 == 12 / 32
    left = {**four, "a": {"status": "exited", "out_round": 2}}  # one seat EXITs in round 2
    assert seats_in(left, 3, 8) == [4, 4, 3, 0, 0, 0, 0, 0]
    assert seats_in(left, 8, 8) == [4, 4, 3, 3, 3, 3, 3, 3]  # the full game: as before


def test_the_board_api(client):
    """The paper's Table 1 per model (empty over no runs) and the page's every-v33-condition board with the rule agents."""
    lb = client.get("/api/leaderboard", params={"runs": "nope/"})
    assert lb.status_code == 200 and lb.json()["rows"] == [] and "자가 대국" in lb.json()["note"]
    assert client.get("/api/leaderboard", params={"runs": "nope/", "csv": 1}).text.lstrip("\ufeff").startswith("rank,model")
    board = client.get("/api/leaderboard/v33").json()  # the page: every v33 condition + the rule agents
    assert [s["key"] for s in board["sections"]] == ["base", "split600k", "flat5m", "flat150k", "stayon"]
    assert all(s["title"] and s["note"] and s["picks"] for s in board["sections"]) and len(board["rules"]["rows"]) == 7
