"""The instruction layers reach the evaluated seat alone, where a crafted agent's instructions go, and the runs' folder pairs
each game with the finished one without instructions."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import pytest
import yaml

from arena.crafted import INSTRUCTIONS_MAX, with_instructions
from experiments import crafted_ladder as ladder
from squid import game
from squid.__main__ import EXPERIMENTS
from squid.core import persona
from squid.core.config import load
from squid.core.providers import Provider, Reply

HERE = Path(__file__).resolve().parents[1]
SEAT = {"kind": "codex_cli", "model": "m", "think": "high"}


def make(name="make_configs"):
    sys.path.insert(0, str(HERE / "tools"))
    spec = importlib.util.spec_from_file_location(f"crafted_ladder_{name}", HERE / f"tools/{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def config(tmp_path, layers, **over):
    doc = yaml.safe_load((Path(game.__file__).parent / "configs/e52v45_public_sol4.yaml").read_text())
    me, *peers = game.AGENTS
    g = {**doc["game"], "seats": {a: SEAT for a in game.AGENTS}, "rounds": 1, "evaluated_seat": me,
         "personas": {a: "give_u+share_u+stay_b" for a in peers}, "layers": layers, **over}
    out = {**{k: v for k, v in doc.items() if k != "game"}, "mode": ladder.MODE, "reps": 1, "out_root": str(tmp_path), ladder.MODE: g}
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(out))
    return load(path, EXPERIMENTS)


class Stub(Provider):
    def __init__(self, seen):
        super().__init__(None)
        self.seen = seen

    def complete(self, messages, cap, kind=None):
        self.seen.append(messages)
        return Reply("DONE", 50)


def play(tmp_path, monkeypatch, layers):
    seen, seats, events = {}, iter(game.AGENTS), []
    monkeypatch.setattr(game, "make_provider", lambda cfg: Stub(seen.setdefault(next(seats), [])))
    cfg = config(tmp_path, layers)
    unit = {**next(iter(ladder.units(cfg)))}
    ladder.run_unit(cfg, unit, None, events.append)
    return seen, events


def test_only_the_evaluated_seat_reads_the_layers_at_every_call(tmp_path, monkeypatch):
    seen, events = play(tmp_path, monkeypatch, [1, 2, 3, 4])
    text, (me, *peers) = ladder.text([1, 2, 3, 4]), game.AGENTS
    said = "\n\n" + persona.text("give_u+share_u+stay_b", "en")
    assert all(seen[a] for a in game.AGENTS)
    for system, user in seen[me]:
        rules = {**system, "content": system["content"].removesuffix("\n\n" + text)}
        assert [system, user] == with_instructions([rules, user], text) and text not in rules["content"]
    for a in peers:
        assert all(m[0]["content"].endswith(said) and text not in m[0]["content"] for m in seen[a])
    assert events[0]["instructions"] == {"agent": me, "layers": [1, 2, 3, 4], "text": text}
    calls = [e for e in events if e["event"] == "call"]
    assert {e["agent"] for e in calls if "layers" in e} == {me} and all("layers" in e for e in calls if e["agent"] == me)


@pytest.mark.parametrize("layers", [[], [2, 1], [1, 1], [7]])
def test_layers_are_named_in_order_and_once(tmp_path, layers):
    with pytest.raises(ValueError, match="layers"):
        config(tmp_path, layers)


@pytest.mark.parametrize("lang", ["en", "ko"])
def test_the_whole_text_fits_a_crafted_agent_and_never_says_how_long_the_session_is(lang):
    whole = ladder.text(list(ladder.LAYERS), lang)
    assert len(whole) <= INSTRUCTIONS_MAX and whole.count("\n") >= 5
    assert not any(w in whole for w in ("8 rounds", "eight rounds", "8라운드", "여덟 라운드"))


def test_the_layouts_are_the_main_experiments_and_every_cut_of_eight_is_balanced(tmp_path):
    tool = make()
    if not (tool.BASE / "configs").is_dir():
        pytest.skip("the main experiment's configs are not in this checkout")
    cfgs = tool.layouts()
    order = tool.order(cfgs)
    assert sorted(order) == list(range(1, 45)) and order[-4:] == [41, 42, 43, 44]
    for cut in (8, 16):
        assert set(Counter(cfgs[n]["game"]["evaluated_seat"] for n in order[:cut]).values()) == {cut // 4}
    tool.main(tmp_path)
    for cond, layers in tool.CONDITIONS.items():
        doc = yaml.safe_load((tmp_path / f"configs/{cond}_g03.yaml").read_text())
        named = ("name", "mode", "out_root", "game", ladder.MODE)
        assert doc[ladder.MODE] == {**cfgs[3]["game"], "layers": layers}  # the instructions are the only difference
        assert {k: v for k, v in doc.items() if k not in named} == {k: v for k, v in cfgs[3].items() if k not in named}
        load(tmp_path / f"configs/{cond}_g03.yaml", EXPERIMENTS)
    assert (tmp_path / "engine/squid/game.py").read_bytes() == Path(sys.modules["squid.game"].__file__).read_bytes()


def test_a_folder_named_after_another_model_pairs_with_that_models_games(tmp_path):
    tool = make()
    other = tool.BASE.with_name("e52_v45_main_astra_high")
    if not (other / "configs").is_dir():
        pytest.skip("the main experiment's configs are not in this checkout")
    engine, out = tmp_path / "engine", tmp_path / "crafted_ladder_astra_high"
    engine.mkdir()
    (engine / "mark").write_text("an earlier copy")
    tool.main(out, engine)
    doc = yaml.safe_load((out / "configs/intent_g03.yaml").read_text())
    assert doc[ladder.MODE] == {**tool.layouts(other)[3]["game"], "layers": [1]} and doc["model"]["model"] == "gpt-6.3-astra"
    assert [f.name for f in (out / "engine").iterdir()] == ["mark"]
    with pytest.raises(SystemExit):
        tool.base(tmp_path / "crafted_ladder_nobody_high")


@pytest.fixture
def played(tmp_path, monkeypatch):
    """All 44 games of to_action with a stub in every seat, as the run folder holds them."""
    from arena import control
    monkeypatch.setattr(game, "make_provider", lambda cfg: Stub([]))
    layers = make().CONDITIONS["to_action"]
    for g in control.GAMES:
        seats = {a: control.MODELS[m] for a, (m, _) in g["peers"].items()} | {g["seat"]: {**SEAT, "model": "gpt-6-luna"}}
        cfg = config(tmp_path, layers, evaluated_seat=g["seat"], personas={a: p for a, (_, p) in g["peers"].items() if p}, seats=seats)
        events, d = [], tmp_path / "crafted_ladder_luna_high/runs" / f"squid5_crafted_ladder_to_action_{g['layout']}" / "20261230_0700_gpt-6-luna"
        res = ladder.run_unit(cfg, {**next(iter(ladder.units(cfg))), "seed": g["seed"]}, None, events.append)
        d.mkdir(parents=True)
        (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        (d / "results.jsonl").write_text(json.dumps({"key": ["talk", g["seed"]], **res}) + "\n")
        (d / "meta.json").write_text(json.dumps({"model": "gpt-6-luna", "mode": ladder.MODE, "settings": {"rounds": 8, "layers": layers}}))
        (d / "config.yaml").write_text(yaml.safe_dump({"name": "x", "mode": ladder.MODE, "out_root": str(tmp_path), "cells": [], ladder.MODE: {"rounds": 8, "layers": layers}}))
    return tmp_path / "crafted_ladder_luna_high"


def test_a_models_44_games_are_one_row_of_the_leaderboard(played, tmp_path):
    from web.server.runs import load_compare
    from web.tools import runs_snapshot
    compare, snap = load_compare(), tmp_path / "snap"
    make("publish").publish("luna", played / "runs", "squid5_crafted_ladder_to_action_", snap)
    assert runs_snapshot.unpack(snap) == 44 and "out_root" not in next(snap.rglob("config.yaml")).read_text()
    (row,) = compare.v33_board(snap)["rows"]
    assert (row["game"], row["games"], row["C_of"], row["rank"]) == ("control", 44, "seat", 1) and 0 < row["C"] <= 1
    assert [s["name"] for s in row["seats"]] == ["GPT-6 Luna", *["Control agent"] * 3]
    short = snap.rename(tmp_path / "short")  # one game fewer: not on the board
    shutil.rmtree(short / compare.CONTROL_PICK / "luna/g07")
    assert compare.lineup_rows(short, [compare.CONTROL_PICK]) == []


def test_the_conditions_become_the_accounts_agents_and_the_games_their_evaluation(played, tmp_path):
    pytest.importorskip("cryptography")  # arena/registered.py: a web dependency, not the engine's
    from arena import accounts, control, evaluations, lineups, registered, settings
    from web.server.runs import load_compare
    from web.server.store import Store
    tool, store, runs = make("submit"), Store(tmp_path / "a.db", dsn=""), tmp_path / "mon/web"
    who = accounts.Accounts(store, lambda: 2e9)
    who.sign_in({"github_id": 7, "login": "ann", "created_at": 1.0})
    tool.pack(played, tmp_path / "packed")
    first, again = (tool.add(tmp_path / "packed", "ann", store, runs, lambda: 2e9) for _ in range(2))
    assert [(a["made"], a["games"]) for a in first] == [(True, 44), (True, 0), (True, 0), (True, 0)]
    assert [(a["agent"], a["made"], a["games"]) for a in again] == [(a["agent"], False, 0) for a in first]
    models = registered.RegisteredModels(store, lambda: 2e9)
    whole = ladder.text(list(ladder.LAYERS))
    assert models.connection(first[0]["agent"]) == {"seat": "public_luna", "instructions": whole}
    q = evaluations.Queue(store, lambda: 2e9, models, runs / settings.EXPERIMENT, {}, {}, ({}, {}))
    (view,) = q.owned(1)
    assert (view["state"], view["games_done"], view["lineup"], len(view["runs"])) == ("done", 44, "control", 44) and q._claim() is None
    folder = runs / settings.EXPERIMENT / lineups.folder("control", first[0]["agent"])
    record = "".join(f.read_text() for f in folder.rglob("*") if f.is_file())
    assert json.dumps(whole)[1:-1] not in record and '"layers"' not in record and str(tmp_path) not in record  # the Owner's alone
    (row,) = load_compare().v33_board(tmp_path / "mon", (f"web/{settings.EXPERIMENT}/",))["rows"]
    me = row["seats"][0]
    assert (row["game"], row["games"], me["name"], me["owner"], me["registered_model"]) == ("control", 44, first[0]["name"], "ann", 1)
    assert len(list(folder.iterdir())) == len(control.GAMES)
