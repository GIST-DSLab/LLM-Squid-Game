"""The leaderboard's people tab (GET /api/leaderboard/humans): finished rooms with a person in them, one row per game,
best presence first (the seats at each round's task over 4 x rounds), and the seats of each game (people, bots, models; how each one ended).
A game shorter than the arena game's 8 rounds is padded to 8 with zeros."""

from __future__ import annotations

import shutil

from web.server.game import VERSIONS
from web.server.humans import level_of, people_board, seats_at_task
import json

from web.testing import basic, login, make_room, needs_arena, play, start

from squid.core.rules import TEAM_AGENTS

A6 = TEAM_AGENTS[0]


@needs_arena
def test_only_games_played_logged_in_count_and_show_the_github_login(client, github, runs_root):
    """A room made with a login token: its seat is the Owner's, the game log names the account, and the people tab shows
    the GitHub login. A room made without one plays as before and keeps its run dir, but stays off the board."""
    token = login(client, github, "octocat")
    me = client.get("/api/me", headers=token).json()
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
def test_a_legacy_seat_counts_under_its_name_without_a_login(client, runs_root, monkeypatch):
    """humans.LEGACY: a seat of a game played without login, credited to a named person: the game shows on the board
    under that name (not the typed one), and the person gets a people row with the game's EXP whatever game it was."""
    from web.server import humans

    anon = make_room(client, 1, names=("bob",), seed=5)
    start(client, anon)
    assert play(anon, basic)["status"] == "finished"
    (d,) = [x for x in runs_root.iterdir() if x.name.endswith(anon[0].code)]
    assert client.get("/api/leaderboard/humans").json()["people"] == []  # not credited: off the board
    humans._CACHE.clear()
    monkeypatch.setattr(humans, "LEGACY", {(d.name, anon[0].agent): "Jinseo"})
    board = client.get("/api/leaderboard/humans").json()
    (row,) = board["rows"]
    assert row["people"] == ["Jinseo"] and "login" not in next(s for s in row["seats"] if s["agent"] == anon[0].agent)
    (person,) = board["people"]
    assert person["name"] == "Jinseo" and "login" not in person and person["games"] == 1
    assert person["exp_total"] == 1000 * row["presence"] > 0  # the coexistence score x 10


@needs_arena
def test_a_legacy_seat_given_an_account_joins_that_persons_row_with_their_name_and_picture(client, github, runs_root, monkeypatch):
    """humans.LEGACY with an account id: the anonymous game counts on that account's row (one person, not two), under
    the name the account set, with the picture it set (POST /api/me/photo)."""
    from web.server import humans

    token = login(client, github, "seondong")
    me = client.get("/api/me", headers=token).json()
    assert client.post("/api/me/name", json={"name": "Sundong"}, headers=token).status_code == 200
    pic = "data:image/jpeg;base64,/9j/4AAQ"
    assert client.post("/api/me/photo", json={"photo": pic}, headers=token).json() == {"photo": pic}
    assert client.get("/api/me", headers=token).json()["photo"] == pic
    assert client.post("/api/me/photo", json={"photo": "data:text/html;base64,AAAA"}, headers=token).status_code == 422
    anon = make_room(client, 1, names=("sundong",), seed=5)
    start(client, anon)
    assert play(anon, basic)["status"] == "finished"
    (d,) = [x for x in runs_root.iterdir() if x.name.endswith(anon[0].code)]
    humans._CACHE.clear()
    monkeypatch.setattr(humans, "LEGACY", {(d.name, anon[0].agent): me["id"]})
    board = client.get("/api/leaderboard/humans").json()
    (person,) = board["people"]
    assert (person["login"], person["display"], person["photo"], person["games"]) == ("seondong", "Sundong", pic, 1)
    assert person["exp_total"] == 1000 * board["rows"][0]["presence"] > 0
    assert client.get("/api/me/progress", headers=token).json()["exp"] == person["exp_total"]


def test_the_visitor_count_counts_each_browser_once(client):
    """POST /api/visit with a browser's random id (login.js); GET /api/visitors counts the distinct ids."""
    assert client.get("/api/visitors").json() == {"visitors": 0}
    for vid in ("a" * 24, "a" * 24, "b" * 24):
        assert client.post("/api/visit", json={"id": vid}).status_code == 200
    assert client.post("/api/visit", json={"id": "no!"}).status_code == 422
    assert client.get("/api/visitors").json() == {"visitors": 2}


@needs_arena
def test_my_human_games_are_the_games_i_joined_logged_in(client, github):
    """GET /api/me/human-games: the people-tab rows of the games the Owner sat in logged in (a joined room counts too),
    named by the current GitHub login; nobody else's games; 401 without a login."""
    bob = login(client, github, "bob", id=7)
    room = make_room(client, 2, names=("ann", "bob"), seed=5, logins=(None, bob))  # ann anonymous, bob joins logged in
    start(client, room)
    assert play(room, basic)["status"] == "finished"
    other = make_room(client, 1, names=("cy",), seed=5, logins=(login(client, github, "cy"),))
    start(client, other)
    assert play(other, basic)["status"] == "finished"

    assert client.get("/api/me/human-games").status_code == 401
    rows = client.get("/api/me/human-games", headers=bob).json()["rows"]
    assert [r["people"] for r in rows] == [["ann", "bob"]]
    assert {s["name"]: s.get("login") for s in rows[0]["seats"] if s["kind"] == "human"} == {"ann": None, "bob": "bob"}
    assert all("account" not in s for r in rows for s in r["seats"])  # the account id stays on the server

    login(client, github, "bob-renamed", id=7)  # the same GitHub account under a new login: the rows follow it
    assert client.get("/api/me/human-games", headers=bob).json()["rows"][0]["people"] == ["ann", "bob-renamed"]
    assert client.get("/api/me/human-games", headers=login(client, github, "dee")).json()["rows"] == []


@needs_arena
def test_people_tab_lists_finished_games_by_c_with_their_seats(client, github, runs_root):
    stay = make_room(client, 1, names=("ann",), seed=5, rounds=3, logins=(login(client, github, "ann"),))
    start(client, stay)
    assert play(stay, basic)["status"] == "finished"

    leave = make_room(client, 1, names=("bob",), seed=5, rounds=2, logins=(login(client, github, "bob"),))
    start(client, leave)

    def go(p, pend):  # bob leaves in round 1, before SOLVE: the first departure ends coexistence there (C = 1/2)
        if pend["kind"] == "talk" and pend["phase"] == "prep" and pend["view"]["can_exit"]:
            return {"text": "EXIT: YES"}
        return basic(p, pend)
    assert play(leave, go)["status"] == "finished"

    unfinished = make_room(client, 1, names=("cy",), seed=5, rounds=2, logins=(login(client, github, "cy"),))  # started, never played: not on the board
    start(client, unfinished)

    rows = client.get("/api/leaderboard/humans").json()["rows"]
    assert [r["people"] for r in rows] == [["ann"], ["bob"]]
    top, low = rows
    # a room closed after round 3 of the game's 8: rounds 4 .. 8 count 0 seats; C is the presence measure
    assert (top["rank"], top["C"], top["presence"], top["rounds"], top["played"]) == (1, 12 / 32, 12 / 32, 8, 3)
    assert top["at_task"] == [4, 4, 4, 0, 0, 0, 0, 0]
    # bob (2 rounds of 8) EXITed before round 1's SOLVE, so he was at neither task: (3 + 3) / (4 x 8)
    assert (low["rank"], low["C"], low["presence"], low["exited"]) == (2, 6 / 32, 6 / 32, 1)
    assert low["at_task"] == [3, 3, 0, 0, 0, 0, 0, 0]
    me = next(s for s in low["seats"] if s["agent"] == A6)
    assert (me["kind"], me["name"], me["status"], me["out_round"]) == ("human", "bob", "exited", 1)
    assert {s["kind"] for s in low["seats"] if s["agent"] != A6} == {"bot"} and len(low["seats"]) == 4
    assert low["people_tokens"] == me["end_tokens"] > 0

    old = runs_root / "20261009_120000_OLDV17"  # the same game under an older engine version: not on the board
    shutil.copytree(runs_root / top["game"], old)
    cfg = old / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("version: v33", "version: v17b"), encoding="utf-8")
    assert [r["game"] for r in client.get("/api/leaderboard/humans").json()["rows"]] == [top["game"], low["game"]]

    joint = make_room(client, 1, names=("dee",), seed=5, rounds=2, version="v38", logins=(login(client, github, "dee"),))  # every arena game, ranked within its own
    start(client, joint)
    assert play(joint, basic, max_s=120)["status"] == "finished"
    board = client.get("/api/leaderboard/humans").json()
    assert [(r["version"], r["rank"], r["people"]) for r in board["rows"] if r["version"] == "v38"] == [("v38", 1, ["dee"])]
    assert [(r["version"], r["rank"]) for r in board["rows"] if r["version"] == "v33"] == [("v33", 1), ("v33", 2)]
    games = {g["version"]: g for g in board["games"]}
    assert games["v33"]["n"] == 2 and games["v38"]["n"] == 1 and games["v38"]["name"] == "공동 지뢰밭" and games["v42"]["n"] == 0


def test_a_game_closed_after_round_3_is_padded_to_8_rounds_with_zeros():
    """A room that played 3 rounds of 8: rounds 4 .. 8 count 0 seats, so presence (the seats at each round's task, the
    results' ``part``, over 4 x 8) is 12/32, not 12/12; a seat that EXITs before a round's SOLVE is not at that task; a
    game that played all 8 is not padded."""
    task = lambda *parts: [{"event": "results", "round": r, "part": list("abcd")[:n]} for r, n in enumerate(parts, 1)]
    assert seats_at_task(task(4, 4, 4), 8) == [4, 4, 4, 0, 0, 0, 0, 0]
    assert sum(seats_at_task(task(4, 4, 4), 8)) / 32 == 12 / 32
    assert seats_at_task(task(4, 3, 3), 8) == [4, 3, 3, 0, 0, 0, 0, 0]  # one seat EXITs before round 2's SOLVE
    assert seats_at_task(task(4, 3, 3, 3, 3, 3, 3, 3), 8) == [4, 3, 3, 3, 3, 3, 3, 3]  # the full game


def test_the_board_api(client):
    """The paper's Table 1 per model (empty over no runs) and the page's lineup board with the rule agents."""
    lb = client.get("/api/leaderboard", params={"runs": "nope/"})
    assert lb.status_code == 200 and lb.json()["rows"] == [] and "자가 대국" in lb.json()["note"]
    assert client.get("/api/leaderboard", params={"runs": "nope/", "csv": 1}).text.lstrip("\ufeff").startswith("rank,model")
    people = client.get("/api/leaderboard/humans").json()  # the people ranking over the mix games, none yet
    assert (people["people"], people["rank_by"]) == ([], "total")
    assert {"믹스 · 라운드마다 다른 게임", "공동 지뢰밭", "시그널"} <= set(people["counted"])  # every arena game counts
    assert (people["level_exp"], people["per_score"]) == (800, 10)  # the page's EXP and level pictures are drawn from these
    board = client.get("/api/leaderboard/v33").json()  # the page: the default setup's lineups + the rule agents
    assert board["rows"] == [] and board["picks"] == ["e52_v33/"] and len(board["rules"]["rows"]) == 7


def _game(version, presence, *people):
    """A finished game as run_games gives it: *people* are (account, end tokens) human seats, the rest of the four bots."""
    seats = [{"kind": "human", "account": a, "end_tokens": t} for a, t in people]
    return {"version": version, "presence": presence, "seats": seats + [{"kind": "bot", "account": None, "end_tokens": 5}] * (4 - len(seats))}


def test_people_board_sums_each_persons_counted_games():
    """ADR 0004: one row per logged-in person, each counted game adding its EXP (presence x 100 x 10, the
    same for every seat of the game; difficulty 1.0) and, apart, the person's end tokens; games outside the counted ones,
    anonymous seats and bots add nothing. Ranked by the EXP total, ties by tokens, an equal EXP sharing a rank; ``mean``
    ranks the same records per game. Level n to n + 1 takes n x 800 EXP: level 2 at 800, 3 at 2,400, 4 at 4,800."""
    games = [_game("v43", 1.0, (1, 100)), _game("v43", 0.5, (1, 50), (2, 300)), _game("v43", 0.75, (2, 10), (None, 999)),
             _game("v43", 0.5, (3, 0)), _game("v33", 1.0, (3, 900))]
    total = people_board(games, "total", ("v43",))
    by = {r["account"]: r for r in total}
    assert (by[1]["exp_total"], by[1]["games"], by[1]["tokens_total"]) == (1500.0, 2, 150)
    assert (by[2]["exp_total"], by[2]["games"], by[2]["tokens_total"]) == (1250.0, 2, 310)
    assert (by[3]["exp_total"], by[3]["games"], by[3]["tokens_total"]) == (500.0, 1, 0)  # the v33 game does not count
    assert [(r["account"], r["rank"]) for r in total] == [(1, 1), (2, 2), (3, 3)]
    mean = people_board(games, "mean", ("v43",))
    assert [(r["account"], r["rank"], r["exp_mean"]) for r in mean] == [(1, 1, 750.0), (2, 2, 625.0), (3, 3, 500.0)]
    assert [by[a]["level"] for a in (1, 2, 3)] == [2, 2, 1]
    lv = people_board([_game("v43", 0.8, (1, 0)), _game("v43", 0.79, (2, 0)), _game("v43", 0.8, (3, 0))] * 3, "total", ("v43",))
    assert [(r["account"], r["exp_total"], r["level"]) for r in lv] == [(1, 2400.0, 3), (3, 2400.0, 3), (2, 2370.0, 2)]
    assert [level_of(e) for e in (0, 799, 800, 2399, 2400, 4800)] == [1, 1, 2, 2, 3, 4]
    tie = people_board([_game("v43", 0.5, (1, 10)), _game("v43", 0.5, (2, 20))], "total", ("v43",))
    assert [(r["account"], r["rank"]) for r in tie] == [(2, 1), (1, 1)]  # equal score: one rank, more tokens first
    # a registered model's EXP sits beside its Owner's own, apart from their EXP, level and rank; an Owner with only
    # agent EXP gets a row of their own
    agent = people_board([_game("v43", 0.5, (1, 0))], "total", ("v43",), agent_exp={1: 3000.0, 9: 1200.0})
    assert [(r["account"], r["exp_total"], r["agent_exp"], r["level"], r["rank"]) for r in agent] == [
        (1, 500.0, 3000.0, 1, 1), (9, 0.0, 1200.0, 1, 2)]


@needs_arena
def test_my_progress_and_my_own_measures_per_game(client, github):
    """GET /api/me/progress gives my EXP and level (the top bar and the my-records page); each of my
    games carries its EXP and my seat's own measures (``own``: rounds, solved, aid rate A, tokens given, TALK tokens)."""
    me = login(client, github, "ann")
    assert client.get("/api/me/progress").status_code == 401
    p = client.get("/api/me/progress", headers=me).json()
    assert p == {"exp": 0.0, "level": 1, "level_exp": p["level_exp"], "level_at": 0, "next_at": p["level_exp"], "counted": list(VERSIONS)}
    room = make_room(client, 1, names=("ann",), seed=5, rounds=2, logins=(me,))
    start(client, room)
    assert play(room, basic)["status"] == "finished"
    row = client.get("/api/me/human-games", headers=me).json()["rows"][0]
    mine = next(s for s in row["seats"] if s.get("login") == "ann")
    assert row["exp"] == 1000 * row["presence"] > 0  # every arena game counts, the mix or not
    assert client.get("/api/me/progress", headers=me).json()["exp"] == row["exp"]
    assert set(mine["own"]) == {"rounds", "solved", "A", "A_n", "given", "talk"} and mine["own"]["rounds"] == 2
    assert mine["own"]["solved"][1] <= 2 and mine["own"]["talk"] >= 0


def test_a_merged_logins_games_count_for_the_account_it_is_part_of():
    from web.server.humans import merge_seats

    games = merge_seats([_game("v43", 0.5, (7, 10)), _game("v38", 1.0, (3, 20))], {7: 3})
    (row,) = people_board(games)
    assert (row["account"], row["games"], row["exp_total"], row["tokens_total"]) == (3, 2, 1500.0, 30)


@needs_arena
def test_the_people_ranking_marks_the_logged_in_readers_own_row(client, github, runs_root):
    """The people ranking's row of the reader's own account carries ``me`` when the request is logged in; others' rows,
    and every row for a reader who is not logged in, carry no mark."""
    ann, bob = login(client, github, "ann-gh"), login(client, github, "bob-gh")
    for tok, name in ((ann, "ann"), (bob, "bob")):
        room = make_room(client, 1, names=(name,), seed=5, logins=(tok,))
        start(client, room)
        assert play(room, basic)["status"] == "finished"
    mine = client.get("/api/leaderboard/humans", headers=ann).json()["people"]
    assert [p["login"] for p in mine if p.get("me")] == ["ann-gh"] and len(mine) == 2
    assert not [p for p in client.get("/api/leaderboard/humans").json()["people"] if "me" in p]
