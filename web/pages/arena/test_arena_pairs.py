"""The 44 steps of a Human-AI room (arena/pairs.py): what each control agent went with is counted again from the main
experiment's records, a room seats the person, their agent and the two peers with the tokens the table says, and the two
kinds of room take only their own steps."""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from statistics import mean

import pytest

from arena import control, pairs, settings, steps
from web.pages.arena import engine
from web.pages.arena.test_arena_steps import MODELS, RECORDS, SECRET, record
from web.pages.arena.test_human_ai import craft, crafting, human_ai_room, peers  # noqa: F401 (fixtures)
from web.testing import login

PAIR_STEPS = range(steps.PAIR_BASE + 1, steps.PAIR_BASE + 45)


@pytest.mark.skipif(not RECORDS.is_dir(), reason="the main experiment's packed records are not here")
def test_the_averages_are_what_the_records_give():
    rows = [(set(g["peers"].values()), 100 * mean(x[0] for x in got), got[0][2][g["seat"]] == 50_000)
            for g in control.GAMES for got in [[record(m, g) for m in MODELS]]]
    gap = mean(y for _, y, rich in rows if rich) - mean(y for _, y, rich in rows if not rich)
    assert round(gap, 1) == pairs.START_GAP
    want = {p: mean(y - gap / 2 if rich else y + gap / 2 for ps, y, rich in rows if p in ps) for p in pairs.AVERAGE}
    assert pairs.AVERAGE == pytest.approx(want, abs=0.051) and set().union(*(ps for ps, _, _ in rows)) == set(want)


def test_the_table_uses_every_agent_evenly_in_pairs_that_met():
    of = [frozenset(g["peers"].values()) for g in pairs.GAMES]
    met = {frozenset(c) for g in control.GAMES for c in combinations(g["peers"].values(), 2)}
    assert len(set(of)) == 44 and set(of) <= met
    assert set(Counter(p for x in of for p in x).values()) == {2, 3} and set().union(*of) == set(pairs.AVERAGE)
    assert Counter(g["start"] for g in pairs.GAMES) == {50_000: 22, 20_000: 22}
    targets = [settings.ROOM_DIFFICULTIES[d]["coexistence"] for d in PAIR_STEPS]
    assert targets == sorted(targets, reverse=True) and (targets[0], targets[-1]) == (74, 31)
    assert [settings.difficulty_coef(d) for d in PAIR_STEPS] == [round(1 + 0.35 * i, 2) for i in range(44)]
    assert [steps.name(d) for d in (200, 201, 244, 245)] == ["200", "1/44", "44/44", "245"]


@pytest.mark.parametrize("d", PAIR_STEPS)
def test_a_step_seats_the_person_their_agent_and_the_peers(d):
    g = steps.layout(d)
    for order in (1, -1):  # wherever the page put them
        plan = [{"who": "me"}, {"who": "agent", "agent": 7}, {"who": "model"}, {"who": "model"}][::order]
        s = engine.RoomSettings(difficulty=d, plan=plan)
        s.deal(3)  # the person's turn at the four shares does not move a step's tokens
        who = dict(zip(engine.AGENTS, (x["who"] for x in s.plan)))
        assert who == {g["seat"]: "me", g["agent"]: "agent", **dict.fromkeys(g["peers"], "model")} and s.agent == 7
        starts = engine.e52.Game(s.engine(), s.cell(), s.seed, None, lambda e: None, "x").starts
        assert starts[g["seat"]] == g["start"] and starts[g["agent"]] == 70_000 - g["start"]
        assert s.peer_personas(list(g["peers"])) == {a: p for a, (_, p) in g["peers"].items() if p} and s.peer_voices(list(g["peers"])) == {}
        assert [(c.model, c.think) for c in s.provider_configs(2)] == [(control.MODELS[m]["model"], control.MODELS[m]["think"]) for m, _ in g["peers"].values()]
        assert engine.RoomSettings.from_stored(engine.asdict(s)) == s
    with pytest.raises(ValueError, match="needs the maker's agent"):
        engine.RoomSettings(difficulty=d)


def test_each_kind_of_room_lists_and_takes_its_own_steps(client, github, endpoint, crafting, peers, monkeypatch):  # noqa: F811
    ann = login(client, github, "ann", id=11)
    mid = craft(client, ann).json()["id"]
    r = client.get("/api/models", headers=ann).json()
    listed = r["pair_difficulties"]
    assert [x["difficulty"] for x in listed] == list(PAIR_STEPS) and [x["step"] for x in listed] == list(range(1, 45))
    assert all(len(x["peers"]) == 2 and x["ready"] for x in listed) and not SECRET.search(str(listed))
    assert [x["step"] for x in listed if not x["locked"]] == [1]
    made = human_ai_room(client, ann, mid, difficulty=201)
    assert made.status_code == 200 and made.json()["agent"] == steps.layout(201)["seat"], made.text
    assert human_ai_room(client, ann, mid, difficulty=101).status_code == 400  # a people's step
    assert client.post("/api/rooms", json={"settings": {"difficulty": 201}}, headers=ann).status_code == 400
    assert "Difficulty 2/44 opens once difficulty 1/44's target coexistence score, 74," in human_ai_room(client, ann, mid, difficulty=202).text
    with monkeypatch.context() as m:  # a people's step reached opens none of these
        m.setattr("web.server.humans.best_scores", lambda *a: {101: 100.0})
        assert human_ai_room(client, ann, mid, difficulty=202).status_code == 403
        m.setattr("web.server.humans.best_scores", lambda *a: {201: 74.0})
        assert human_ai_room(client, ann, mid, difficulty=202).status_code == 200
        now = client.get("/api/models", headers=ann).json()
        assert [x["step"] for x in now["pair_difficulties"] if not x["locked"]] == [1, 2]
        assert [x["step"] for x in now["difficulties"] if not x["locked"]] == [1]
    monkeypatch.setenv("WEB5_ADMINS", "11")  # an admin: every step from the start
    assert not any(x["locked"] for x in client.get("/api/models", headers=ann).json()["pair_difficulties"])
    assert human_ai_room(client, ann, mid, difficulty=244).status_code == 200


def test_a_league_takes_the_steps_of_its_own_mode(client, github, monkeypatch):
    monkeypatch.setenv("WEB5_ADMINS", "777")
    boss = login(client, github, "boss", id=777)
    ask = lambda mode, d: client.post("/api/leagues", headers=boss, json={  # noqa: E731
        "name": "Cup", "mode": mode, "game": "mix", "difficulty": d, "starts_at": 1, "ends_at": 2}).status_code
    assert [ask("human_ai", 201), ask("human", 101)] == [200, 200]
    assert 200 not in (ask("human_ai", 101), ask("human", 201))
