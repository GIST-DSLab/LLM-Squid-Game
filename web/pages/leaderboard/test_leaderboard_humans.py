"""The leaderboard's people tab (GET /api/leaderboard/humans): finished rooms with a person in them, one row per game,
best presence first (the best person's seat's score: the seats at the task of each round that seat was at the task of, over 4 x rounds), and the seats of each game (people, bots, models; how each one ended).
A game shorter than the arena game's 8 rounds is padded to 8 with zeros."""

from __future__ import annotations

import shutil

from web.server.game import VERSIONS
from web.server.humans import level_of, people_board, seat_score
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
    # my own seat carries how long it played (the game's start to its last reply); nobody else's seat does
    assert [s["name"] for s in rows[0]["seats"] if "seconds" in s] == ["bob"]
    assert next(s for s in rows[0]["seats"] if "seconds" in s)["seconds"] >= 0
    assert all("seconds" not in s for r in client.get("/api/leaderboard/humans").json()["rows"] for s in r["seats"])

    login(client, github, "bob-renamed", id=7)  # the same GitHub account under a new login: the rows follow it
    assert client.get("/api/me/human-games", headers=bob).json()["rows"][0]["people"] == ["ann", "bob-renamed"]
    assert client.get("/api/me/human-games", headers=login(client, github, "dee")).json()["rows"] == []


def test_a_seats_play_time_runs_from_the_games_start_to_its_last_reply(tmp_path, monkeypatch):
    """Store.play_seconds: by the times the events were stored at, from the room's ``session_start`` to the seat's last
    ``call``: a seat that ended early stops there, what came before the start (the lobby) and after its last reply (the
    rest of the game) is not its play time; None for a seat that never replied and for a room without events."""
    from web.server import store as store_mod

    clock = iter([100.0, 160.0, 200.0, 230.0, 500.0, 900.0, 905.0])
    monkeypatch.setattr(store_mod.time, "time", lambda: next(clock))
    st = store_mod.Store(tmp_path / "arena.db")
    for ev in ({"event": "lobby"}, {"event": "session_start"}, {"event": "call", "round": 1, "agent": A6},
               {"event": "call", "round": 1, "agent": "agent-11", "text": "x" * 5000},
               {"event": "call", "round": 2, "agent": A6, "seen": [{"agent": "agent-17"}]},
               {"event": "call", "round": 8, "agent": "agent-11"}, {"event": "session_end"}):
        st.append_event("ROOM01", ev)
    # agent-6: 160 .. 500, its last reply and not the game's end; agent-11: 160 .. 900; agent-17 never replied (a
    # name inside another seat's reply is not its reply)
    assert st.play_seconds("ROOM01") == {A6: 340.0, "agent-11": 740.0}
    assert st.play_seconds("NOROOM") == {}
    st.close()


@needs_arena
def test_people_tab_lists_finished_games_by_c_with_their_seats(client, github, runs_root):
    stay = make_room(client, 1, names=("ann",), seed=5, rounds=3, logins=(login(client, github, "ann"),))
    start(client, stay)
    assert play(stay, basic)["status"] == "finished"

    leave = make_room(client, 1, names=("bob",), seed=5, rounds=2, logins=(login(client, github, "bob"),))
    start(client, leave)

    def go(p, pend):  # bob leaves in round 1, before SOLVE: he is at no task, so his own score is 0
        if pend["kind"] == "talk" and pend["phase"] == "prep" and pend["view"]["can_exit"]:
            return {"text": "EXIT: YES"}
        return basic(p, pend)
    left = play(leave, go)
    assert left["status"] == "finished"
    assert left["report"]["exp"]["score"] == 0.0  # the end screen shows the seat's own score, as the board will

    unfinished = make_room(client, 1, names=("cy",), seed=5, rounds=2, logins=(login(client, github, "cy"),))  # started, never played: not on the board
    start(client, unfinished)

    rows = client.get("/api/leaderboard/humans").json()["rows"]
    assert [r["people"] for r in rows] == [["ann"], ["bob"]]
    top, low = rows
    # a room closed after round 3 of the game's 8: rounds 4 .. 8 count 0 seats. ann was at every task played, so her
    # seat's score (the row's ``presence``) is the game's C
    assert (top["rank"], top["C"], top["presence"], top["rounds"], top["played"]) == (1, 12 / 32, 12 / 32, 8, 3)
    assert top["at_task"] == [4, 4, 4, 0, 0, 0, 0, 0]
    ann = next(s for s in top["seats"] if s["kind"] == "human")
    assert (ann["score"], ann["task_rounds"], ann["exp"], top["exp"]) == (12 / 32, 3, 375.0, 375.0)
    # bob (2 rounds of 8) EXITed before round 1's SOLVE, so he was at neither task: the game's C still counts the three
    # who stayed, (3 + 3) / (4 x 8), and bob's own score counts nothing after his seat's end
    assert (low["rank"], low["C"], low["presence"], low["exited"]) == (2, 6 / 32, 0.0, 1)
    assert low["at_task"] == [3, 3, 0, 0, 0, 0, 0, 0]
    me = next(s for s in low["seats"] if s["agent"] == A6)
    assert (me["kind"], me["name"], me["status"], me["out_round"]) == ("human", "bob", "exited", 1)
    assert (me["score"], me["task_rounds"], me["exp"], low["exp"]) == (0.0, 0, 0.0, 0.0)
    assert all("score" not in s for s in low["seats"] if s["agent"] != A6)  # only a person's seat is scored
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
    """seat_score (the end screen's score while the room is open): a room that played 3 rounds of 8 counts rounds
    4 .. 8 as 0, so a seat at every task played scores 12/32, not 12/12; a seat counts the seats at the task (the
    results' ``part``) of the rounds it was at the task of and nothing after its own end, whoever stayed."""
    task = lambda *parts: [{"event": "results", "round": r, "part": list("abcd")[:n]} for r, n in enumerate(parts, 1)]
    assert seat_score(task(4, 4, 4), "a", 4, 8) == 12 / 32
    full = task(4, 4, 4, 3, 3, 3, 3, 3)  # "d" is out before round 4's SOLVE; the other three play the game out
    assert seat_score(full, "d", 4, 8) == 12 / 32 and seat_score(full, "a", 4, 8) == 27 / 32
    assert seat_score(task(3, 3), "d", 4, 8) == 0.0  # out before round 1's SOLVE: at no task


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
    """A finished game as run_games gives it: *people* are (account, end tokens[, the seat's own score]) human seats (a
    seat without a score of its own: the row's *presence*), the rest of the four bots."""
    seats = [{"kind": "human", "account": a, "end_tokens": t, "score": (own or [presence])[0]} for a, t, *own in people]
    return {"version": version, "presence": presence, "seats": seats + [{"kind": "bot", "account": None, "end_tokens": 5}] * (4 - len(seats))}


def test_people_board_sums_each_persons_counted_games():
    """ADR 0004 · 0005: one row per logged-in person, each counted game adding its EXP (the person's own seat's score
    x 100 x 10; difficulty 1.0) and, apart, the person's end tokens; games outside the counted ones,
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
    # two people of one game: each their own seat's score (the one whose seat ended early gets less)
    two = people_board([_game("v43", 0.75, (1, 0, 0.75), (2, 0, 0.25))], "total", ("v43",))
    assert [(r["account"], r["exp_total"]) for r in two] == [(1, 750.0), (2, 250.0)]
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
