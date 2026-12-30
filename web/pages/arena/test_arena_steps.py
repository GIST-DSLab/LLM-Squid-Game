"""The 44 steps a person picks from (arena/steps.py): their order is counted again from the main experiment's records,
a step's room seats the person and the peers where they sat there with the same starting tokens and a puzzle of its
own, nobody but an admin reads who the peers are, and the difficulties of older records keep what they were."""

from __future__ import annotations

import json
import lzma
import re
from pathlib import Path
from statistics import mean

import pytest

from arena import control, steps, pool, settings
from web.pages.arena import engine
from web.pages.arena.test_arena_difficulty import peers, room  # noqa: F401 (fixture)
from web.pages.arena.test_arena_v40 import answer
from web.pages.arena.test_model_seats import FakeCli, fake  # noqa: F401 (fixture)
from web.server import humans
from web.testing import login, play, start

RECORDS = Path(__file__).resolve().parents[2] / "data" / "runs" / "e52_v45_control"
MODELS = ("astra", "terra", "sol", "fable", "opus55", "luna", "sonnet", "haiku")  # the main experiment's (not the crafted agents)
STEPS = range(steps.BASE + 1, steps.BASE + 45)
SECRET = re.compile(r"luna|terra|sol_(low|high)|gpt-6|give_u|own_f|share_u|free_h|exit_u|stay_b|\bg\d\d\b", re.I)  # a model, a persona, a layout


def record(model: str, g: dict) -> tuple[float, float, dict]:
    """A main game: the evaluated seat's coexistence, the game's C, the starting tokens."""
    (path,) = (RECORDS / model / g["layout"]).glob("*/events.jsonl.xz")
    with lzma.open(path, "rt", encoding="utf-8") as f:
        evs = [json.loads(x) for x in f if x.startswith(('{"event": "results"', '{"event": "session_start"'))]
    parts = [e["part"] for e in evs if e["event"] == "results"]
    return (humans.seat_score(evs, g["seat"], 4, 8), sum(len(p) for p in parts if len(p) > 1) / 32,
            next(e["starts"] for e in evs if e["event"] == "session_start"))


@pytest.mark.skipif(not RECORDS.is_dir(), reason="the main experiment's packed records are not here")
def test_the_order_is_what_the_records_give():
    rows = []
    for g in control.GAMES:
        seat, game, starts = zip(*(record(m, g) for m in MODELS))
        rows.append((-mean(seat), -mean(game), g["layout"]))
        assert steps_room(g["layout"]).preview_starts == starts[0]  # and a step's seats start with the layout's tokens
    assert [(name, round(-m, 4)) for m, _, name in sorted(rows)] == list(steps.ORDER)


class steps_room:
    """A room of *layout*'s step with a seed of its own, as the engine would start it."""

    def __init__(self, layout: str):
        self.settings = s = engine.RoomSettings(difficulty=steps.BASE + 1 + [x for x, _ in steps.ORDER].index(layout))
        self.preview_starts = engine.e52.Game(s.engine(), s.cell(), s.seed, None, lambda e: None, "x").starts


def test_a_step_is_worth_more_exp_the_harder_it_is_and_old_difficulties_keep_theirs():
    assert sorted(x for x, _ in steps.ORDER) == [g["layout"] for g in control.GAMES]
    coefs = [settings.difficulty_coef(n) for n in STEPS]
    assert (coefs[0], coefs[1], coefs[-1]) == (1.0, 1.02, 2.0) and coefs == sorted(coefs)
    assert [settings.difficulty_coef(n) for n in (None, 1, *range(90, 97))] == [1.0, 1.0] + [2.0] * 7
    assert humans.exp_view(None, 0.5, engine.VERSION, 1)["exp"] == 500 and humans.exp_view(None, 0.5, engine.VERSION, 144)["exp"] == 1000
    assert pool.peers(1, 5) == [{"seat": "public_sol"}] * 3  # difficulty 1 is not step 1
    assert [steps.name(n) for n in (1, 90, 101, 144, 145)] == ["1", "90", "1/44", "44/44", "145"]


@pytest.mark.parametrize("d", STEPS)
def test_a_step_seats_the_person_and_the_peers_as_its_layout_did(d):
    g = steps.layout(d)
    at = {a: control.MODELS[m] for a, (m, _) in g["peers"].items()}
    seeds = set()
    for me in range(4):
        s = engine.RoomSettings(difficulty=d, plan=[{"who": "me"} if i == me else {"who": "model"} for i in range(4)])
        assert [engine.AGENTS[i] for i in s.human_slots()] == [g["seat"]]
        assert {a: {k: getattr(c, k) for k in at[a]} for a, c in zip(at, s.provider_configs())} == at
        assert s.peer_personas(list(at)) == {a: p for a, (_, p) in g["peers"].items() if p} and s.peer_voices(list(at)) == {}
        before = s.seed
        s.deal(me)  # the person's turn at the four shares does not move a step's tokens
        assert s.seed == before and s.seed % 4 == g["seed"] % 4
        assert engine.RoomSettings.from_stored(engine.asdict(s)) == s
        seeds.add(s.seed)
    assert len(seeds) > 1 and g["seed"] not in seeds  # a new puzzle every game


def test_with_fewer_peers_the_first_ones_keep_their_seats():
    d = 144
    g = steps.layout(d)
    for others in (["agent"], ["human"], ["human", "human"], ["bot"]):
        for order in (0, 1):  # wherever the page put them
            plan = [{"who": "me"}, *({"who": w, **({"agent": 7} if w == "agent" else {})} for w in others)]
            plan += [{"who": "model"}] * (4 - len(plan))
            s = engine.RoomSettings(difficulty=d, plan=plan[::-1] if order else plan)
            who = dict(zip(engine.AGENTS, (x["who"] for x in s.plan)))
            seats = list(g["peers"])
            assert who[g["seat"]] == "me" and [who[a] for a in seats] == ["model"] * (3 - len(others)) + others
            models = [a for a in seats if who[a] == "model"]
            assert s.peer_personas(models) == {a: g["peers"][a][1] for a in models}
            assert [c.model for c in s.provider_configs(len(models))] == [control.MODELS[g["peers"][a][0]]["model"] for a in models]
    two = engine.RoomSettings(difficulty=d, humans=2)  # a room asked for without a plan
    assert [engine.AGENTS[i] for i in two.human_slots()] == [g["seat"], list(g["peers"])[2]]


def test_the_list_says_a_steps_number_and_its_coexistence_only(client, peers, github, monkeypatch):  # noqa: F811
    r = client.get("/api/models").json()
    listed = r["difficulties"]
    assert [d["difficulty"] for d in listed] == list(STEPS)
    assert listed[0] == {"difficulty": 101, "coef": 1.0, "ready": True, "step": 1, "coexistence": 77}
    assert listed[-1] == {"difficulty": 144, "coef": 2.0, "ready": True, "step": 44, "coexistence": 28}
    assert [d["coexistence"] for d in listed] == sorted((d["coexistence"] for d in listed), reverse=True)
    assert not SECRET.search(json.dumps(listed))
    monkeypatch.setenv("WEB5_ADMINS", "777")
    full = client.get("/api/models", headers=login(client, github, "boss", id=777)).json()["difficulties"]
    assert full[:44] == listed and [d["difficulty"] for d in full[44:]] == [1, 91, 92, 93, 94, 95, 96, 90]


def test_only_a_step_may_name_a_control_agents_model():
    with pytest.raises(ValueError, match="seat must be one of"):
        engine.RoomSettings(models=[{"seat": "luna_high"}], fill="models")


def test_a_steps_room_keeps_its_peers_secret_to_the_end(client, peers, github, monkeypatch, runs_root):  # noqa: F811
    ann = login(client, github, "ann")
    me = room(client, ann, difficulty=144)
    g = steps.layout(144)
    assert me.agent == g["seat"]
    start(client, [me])
    seen = []

    def read(p):
        return json.dumps(p.state()) + client.get("/api/live").text + client.get(f"/api/rooms/{p.code}/events").text \
            + client.get("/api/rooms").text

    def policy(p, pend):
        seen.append(read(p))
        return answer(p, pend)

    s = play([me], policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    called = {c["cfg"].model for c in FakeCli.calls}
    assert called == {"gpt-6.1-terra", "gpt-6.2-sol"}
    out = "".join(seen) + read(me) + client.get("/api/leaderboard/humans").text
    assert not SECRET.search(out), SECRET.findall(out)[:5]
    first = json.loads((Path(s["run_dir"]) / "events.jsonl").read_text().splitlines()[0])
    assert first["settings"]["personas"] == {a: p for a, (_, p) in g["peers"].items()}  # the record has them
    x = s["report"]["exp"]
    assert (x["difficulty"], x["coef"]) == (144, 2.0) and x["exp"] == 20 * x["score"] > 0
    (row,) = client.get("/api/leaderboard/humans").json()["people"]
    assert row["exp_total"] == x["exp"]
    monkeypatch.setenv("WEB5_ADMINS", "777")
    log = client.get(f"/api/rooms/{me.code}/events", headers=login(client, github, "boss", id=777)).text
    assert "give_u" in log and "gpt-6.2-sol" in log


def test_errors_name_the_step_and_not_its_peers(client, peers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(engine.shutil, "which", lambda name: None)
    r = client.post("/api/rooms", json={"host_name": "ann", "settings": {"difficulty": 144}})
    assert r.status_code == 400 and "The peers of difficulty 44/44 cannot be called right now." in r.text
    assert not SECRET.search(r.text)
    assert not client.get("/api/models").json()["difficulties"][0]["ready"]


def test_a_new_pick_in_the_waiting_room_moves_everyone_to_the_steps_seats(client, peers):  # noqa: F811
    plan = [{"who": "me"}, {"who": "human"}, {"who": "model"}, {"who": "model"}]
    me = room(client, difficulty=101, plan=plan)
    assert me.agent == steps.layout(101)["seat"]
    bob = client.post(f"/api/rooms/{me.code}/join", json={"name": "bob"}).json()
    r = client.post(f"/api/rooms/{me.code}/chat", params={"token": bob["token"]}, json={"text": "hi"})
    assert r.status_code == 200
    for d in (144, 110, 101):
        r = client.post(f"/api/rooms/{me.code}/settings", params={"token": me.token},
                        json={"settings": {"plan": plan, "difficulty": d, "game": "mix"}})
        assert r.status_code == 200, r.text
        host = me.state()
        theirs = client.get(f"/api/rooms/{me.code}/state", params={"token": bob["token"]}).json()
        assert host["you"]["agent"] == steps.layout(d)["seat"] and host["is_host"]
        assert theirs["you"]["agent"] == list(steps.layout(d)["peers"])[2] == theirs["chat"][0]["agent"]
        rows = {x["agent"]: x["name"] for x in host["seats"] if x["kind"] == "human"}
        assert rows == {host["you"]["agent"]: "ann", theirs["you"]["agent"]: "bob"}
