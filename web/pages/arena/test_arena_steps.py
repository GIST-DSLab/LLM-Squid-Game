"""The 44 steps a person picks from (arena/steps.py): their order is counted again from the main experiment's records,
a step's room seats the person and the peers where they sat there with the same starting tokens and a puzzle of its
own, the list says each peer's face and what it did but nobody except an admin reads which model it is, and the difficulties of older records keep what they were."""

from __future__ import annotations

import json
import lzma
import re
from pathlib import Path
from statistics import mean

import pytest

from arena import control, steps, pool, settings, traits
from squid.tools.monitor import compare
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
        rows.append((-mean(seat), -mean(game), g["layout"], tuple(round(32 * x, 6) for x in seat)))
        assert steps_room(g["layout"]).preview_starts == starts[0]  # and a step's seats start with the layout's tokens
    assert [(name, scores) for _, _, name, scores in sorted(rows)] == list(steps.ORDER)


class steps_room:
    """A room of *layout*'s step with a seed of its own, as the engine would start it."""

    def __init__(self, layout: str):
        self.settings = s = engine.RoomSettings(difficulty=steps.BASE + 1 + [x for x, _ in steps.ORDER].index(layout))
        self.preview_starts = engine.e52.Game(s.engine(), s.cell(), s.seed, None, lambda e: None, "x").starts


def test_exp_rises_evenly_by_step_and_old_difficulties_keep_theirs():
    assert sorted(x for x, _ in steps.ORDER) == [g["layout"] for g in control.GAMES]
    assert [settings.difficulty_coef(n) for n in STEPS] == [round(1 + 0.35 * i, 2) for i in range(44)]
    assert [settings.difficulty_coef(n) for n in (None, 1, *range(90, 97))] == [1.0, 1.0] + [2.0] * 7
    assert humans.exp_view(None, 0.5, engine.VERSION, 1)["exp"] == 500 and humans.exp_view(None, 0.5, engine.VERSION, 144)["exp"] == pytest.approx(8025)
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


def reached(n: int) -> dict[int, float]:
    """The best scores of a person who has just reached the targets of steps 1 .. n."""
    return {d: settings.ROOM_DIFFICULTIES[d]["coexistence"] for d in STEPS[:n]}


def test_a_step_opens_once_the_one_before_it_is_reached():
    assert [steps.opened(reached(n)) - steps.BASE for n in (0, 1, 7, 43, 44)] == [1, 2, 8, 44, 44]
    assert steps.opened(reached(3) | {102: settings.ROOM_DIFFICULTIES[102]["coexistence"] - 1}) == 102
    assert steps.opened({130: 100.0, 1: 100.0}) == 101  # a later step, or an old difficulty, opens nothing on its own


def test_the_list_says_the_target_my_best_and_peers_but_no_model_and_locks_by_score(client, peers, github, monkeypatch):  # noqa: F811
    r = client.get("/api/models").json()
    listed = r["difficulties"]
    assert [d["difficulty"] for d in listed] == list(STEPS) and [d["step"] for d in listed] == list(range(1, 45))
    assert {k: v for k, v in listed[0].items() if k != "peers"} == {
        "difficulty": 101, "step": 1, "coef": 1.0, "best": None, "locked": False, "ready": True, "coexistence": 77}
    assert all(len(d["peers"]) == 3 for d in listed)
    assert [d["coexistence"] for d in listed] == sorted((d["coexistence"] for d in listed), reverse=True)
    assert [d["step"] for d in listed if not d["locked"]] == [1]  # no login: no score kept
    assert not SECRET.search(json.dumps(listed))
    ann = login(client, github, "ann")
    asked = {"host_name": "ann", "settings": {"difficulty": 104}}
    locked = client.post("/api/rooms", json=asked, headers=ann)
    assert locked.status_code == 403 and "Difficulty 4/44 opens once difficulty 3/44's target coexistence score, 70, is reached" in locked.text
    with monkeypatch.context() as m:
        m.setattr("web.server.humans.best_scores", lambda *a: reached(3))
        mine = client.get("/api/models", headers=ann).json()["difficulties"]
        assert [d["step"] for d in mine if not d["locked"]] == [1, 2, 3, 4] and [d["best"] for d in mine[:4]] == [77, 73, 70, None]
        assert client.post("/api/rooms", json=asked, headers=ann).status_code == 200
    monkeypatch.setenv("WEB5_ADMINS", "777")
    full = client.get("/api/models", headers=login(client, github, "boss", id=777)).json()["difficulties"]
    assert full == [d | {"locked": False} for d in listed]  # an admin's: every step open, and no other difficulty


def test_a_room_with_no_peer_counts_exp_as_its_record_does():
    people = [{"who": "me"}, {"who": "human"}, {"who": "human"}]
    assert engine.RoomSettings(difficulty=144, plan=people + [{"who": "human"}]).exp_difficulty == 1
    assert engine.RoomSettings(difficulty=144, plan=people + [{"who": "model"}]).exp_difficulty == 144


def did(evs: list[dict], a: str) -> list[float]:
    """What peer *a* did in one game, as arena/traits.py MEASURED adds it up."""
    of = lambda *k: [e for e in evs if e["event"] in k]  # noqa: E731
    starts, res = {e["round"]: e for e in of("round_start")}, {e["round"]: e for e in of("results")}
    asks = [x for x in compare._ask_decisions(evs, [e for e in of("gift") if e["status"] == "done"], starts, res, 16_000) if x["asked"] == a]
    tasks = [e for e in res.values() if a in e["part"]]
    told = {e["round"] for e in of("share", "reveal") if (e.get("src") or e["agent"]) == a}
    could = [e["round"] for e in of("round") if (e.get("mines") or e.get("hints")) and a in e["agents"]]
    talk = sum(e["used"] or 0 for e in of("call") if e["agent"] == a and e["kind"] == "talk")
    return [sum(a in e["solved"] for e in tasks), len(tasks),
            talk / of("session_start")[0]["starts"][a] / sum(a in e["taking_part"] for e in starts.values()),
            sum(x["outcome"] != "refuse" for x in asks), len(asks), sum(r in told for r in could), len(could),
            not any(e["agent"] == a for e in of("exit")), 1]


@pytest.mark.skipif(not RECORDS.is_dir(), reason="the main experiment's packed records are not here")
def test_what_a_face_says_is_what_the_records_give():
    got: dict = {}
    for g in control.GAMES:
        for m in MODELS:
            (path,) = (RECORDS / m / g["layout"]).glob("*/events.jsonl.xz")
            with lzma.open(path, "rt", encoding="utf-8") as f:
                evs = [json.loads(x) for x in f]
            for a, who in g["peers"].items():
                got[who] = [x + y for x, y in zip(got.get(who, [0] * 9), did(evs, a))]
    assert traits.MEASURED == {w: ((v[0], v[1]), round(1000 * v[2] / v[8]), (v[3], v[4]), (v[5], v[6]), (v[7], v[8])) for w, v in got.items()}
    assert len(set(traits.FACES.values())) == len(traits.FACES) == 9


def test_only_a_step_may_name_a_control_agents_model():
    with pytest.raises(ValueError, match="seat must be one of"):
        engine.RoomSettings(models=[{"seat": "luna_high"}], fill="models")


def test_a_steps_room_keeps_its_peers_secret_to_the_end(client, peers, github, monkeypatch, runs_root):  # noqa: F811
    ann = login(client, github, "ann")
    with monkeypatch.context() as m:
        m.setattr("web.server.humans.best_scores", lambda *a: reached(43))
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
    assert (x["difficulty"], x["coef"]) == (144, 16.05) and x["exp"] == pytest.approx(160.5 * x["score"]) and x["exp"] > 0
    (row,) = client.get("/api/leaderboard/humans").json()["people"]
    assert row["exp_total"] == x["exp"]
    assert client.get("/api/models", headers=ann).json()["difficulties"][43]["best"] == round(x["score"])
    monkeypatch.setenv("WEB5_ADMINS", "777")
    log = client.get(f"/api/rooms/{me.code}/events", headers=login(client, github, "boss", id=777)).text
    assert "give_u" in log and "gpt-6.2-sol" in log


def test_errors_name_the_step_and_not_its_peers(client, peers, monkeypatch):  # noqa: F811
    monkeypatch.setattr("web.server.humans.best_scores", lambda *a: reached(43))
    monkeypatch.setattr(engine.shutil, "which", lambda name: None)
    r = client.post("/api/rooms", json={"host_name": "ann", "settings": {"difficulty": 144}})
    assert r.status_code == 400 and "The peers of difficulty 44/44 cannot be called right now." in r.text
    assert not SECRET.search(r.text)
    assert not client.get("/api/models").json()["difficulties"][0]["ready"]


def test_a_new_pick_in_the_waiting_room_moves_everyone_to_the_steps_seats(client, peers, monkeypatch):  # noqa: F811
    monkeypatch.setattr("web.server.humans.best_scores", lambda *a: reached(43))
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
