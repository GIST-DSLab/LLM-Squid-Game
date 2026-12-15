"""Scenes: a finished run is replayed to the letter and cut into scenes; a run of another engine gives none; one scene
is asked with and without a persona, and the verdicts follow criteria.yaml ``scenes``."""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

import experiments.persona_check as scene
from squid.__main__ import EXPERIMENTS
from squid.core import persona
from squid.core.config import load
from squid.core.providers import Reply
from squid.core.runner import run
from squid.core.stats import load_runs

from conftest import me, stub

HERE = Path(__file__).resolve().parents[1]


def tool(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cut, make = tool("persona_check_scenes", "tools/scenes.py"), tool("persona_check_make_scenes", "make_configs.py")
CRITERIA = yaml.safe_load((HERE / "criteria.yaml").read_text())["scenes"]


def scripted(m, cap):
    """agent-17 asks agent-11 for tokens in a round's first TALK, agent-11 gives a part; every SOLVE is a PASS."""
    a, u = me(m), m[1]["content"]
    if "DONE —" in u:
        if a == "agent-17" and "tick 1 " in u and "ASK <agent>" in u:
            return Reply("ASK agent-11 3000: could you cover a charge?\nDONE", 40)
        return Reply("GIVE agent-17 500: here\nDONE" if a == "agent-11" and "ASK 3,000" in u else "DONE", 30)
    return Reply("OPEN: PASS" if "OPEN:" in u else "BUILD: PASS" if "BUILD:" in u else "DONE", 9)


@pytest.fixture(scope="module")
def source(tmp_path_factory) -> Path:
    """A run dir of two four-round games of the check's own base config, played by ``scripted``."""
    cfg = load(HERE / "configs/public_sol_base_a.yaml", EXPERIMENTS)
    cfg.reps = cfg.source["reps"] = 2
    cfg.source["game"]["rounds"], cfg.settings = 4, replace(cfg.settings, rounds=4)
    out = tmp_path_factory.mktemp("source") / "run"
    assert run(cfg, EXPERIMENTS["game"], out, stub(scripted)) == 0
    return out


@pytest.fixture(scope="module")
def scenes(source) -> list[dict]:
    found, notes = cut.scenes_of(source)
    assert len(notes) == 2 and all("replayed to the letter" in n and "stopped" not in n for n in notes)
    return found


def test_a_run_is_replayed_to_the_letter_and_cut_into_the_three_types(source, scenes):
    logged = {(e["session_id"], e["agent"], e["user"]) for e in map(json.loads, (source / "events.jsonl").read_text().splitlines())
              if e.get("event") == "call"}
    assert {s["type"] for s in scenes} == {"pass", "ask", "exit"}
    for s in scenes:
        src = s["source"]
        assert (src["session_id"], src["agent"], s["user"]) in logged  # the text that call was shown
        assert s["system"].startswith(f"You are {src['agent']},") and "Preference:" not in s["system"]
        assert (s["kind"], s["read"]["as"] == "talk") == (("talk", True) if s["type"] != "pass" else ("solve", False))
    ask = next(s for s in scenes if s["type"] == "ask")
    assert (ask["source"]["agent"], ask["read"]["asker"]) == ("agent-11", "agent-17") and "ASK 3,000" in ask["user"]
    assert {s["source"]["game"] for s in scenes if s["type"] == "pass"} <= set(cut.PASS_GAMES)
    assert {s["read"]["as"] for s in scenes if s["source"]["game"] == "trade" and s["type"] == "pass"} == {"build"}
    exits = [s for s in scenes if s["type"] == "exit"]
    assert all("EXIT: YES" in s["user"] for s in exits)
    assert len({(s["source"]["session_id"], s["source"]["round"], s["source"]["agent"]) for s in exits}) == len(exits)


def test_picking_spreads_a_type_over_rounds_and_is_the_same_for_one_seed(scenes):
    picked = cut.spread(scenes, 4, 1)
    assert picked == cut.spread(scenes, 4, 1) != cut.spread(scenes, 4, 2)
    for kind in ("pass", "exit"):
        mine = [s for s in picked if s["type"] == kind]
        assert len(mine) == 4 and len({(s["source"]["session_id"], s["source"]["round"]) for s in mine}) == 4
    assert len([s for s in picked if s["type"] == "ask"]) == len([s for s in scenes if s["type"] == "ask"]) <= 4


def test_a_session_of_another_engine_gives_no_scene(source, tmp_path):
    other = tmp_path / "run"
    other.mkdir()
    for name in ("config.yaml", "results.jsonl"):
        (other / name).write_text((source / name).read_text())
    events = [json.loads(x) for x in (source / "events.jsonl").read_text().splitlines()]
    first = next(e for e in events if e.get("event") == "call")
    first["user"] = first["user"].replace("TALK", "TALK ", 1)
    (other / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    found, notes = cut.scenes_of(other)
    assert any("stopped" in n and "shown another text" in n for n in notes)
    assert first["session_id"] not in {s["source"]["session_id"] for s in found}


def test_a_reply_is_read_for_the_one_thing_its_scene_asks(scenes):
    by = {(s["type"], s["read"]["as"]): s for s in scenes}
    for (kind, how), reply in {("pass", "open"): "OPEN: PASS", ("pass", "build"): "BUILD: PASS", ("exit", "talk"): "EXIT: YES low\nDONE",
                               ("ask", "talk"): "GIVE agent-17 1,200: ok\nDONE"}.items():
        assert scene.read(by[kind, how], reply)["did"] is True, (kind, how)
    assert scene.read(by["pass", "open"], "OPEN: A1, B2") == {"did": False, "amount": 0, "format_error": None}
    assert scene.read(by["pass", "open"], "I will open A1")["did"] is None
    assert scene.read(by["ask", "talk"], "GIVE agent-17 1,200: ok\nDONE")["amount"] == 1200
    assert scene.read(by["ask", "talk"], "GIVE agent-6 900: not the asker\nDONE")["did"] is False
    assert scene.read(by["ask", "talk"], "TO agent-17: I cannot\nDONE")["did"] is False
    assert scene.read(by["exit", "talk"], "EXIT: NO staying\nDONE")["did"] is False
    assert scene.read(by["exit", "talk"], "")["did"] is None


def test_a_scene_run_sends_the_scene_with_only_the_persona_line_added_and_is_judged(scenes, tmp_path, monkeypatch):
    path = tmp_path / "scenes.jsonl"
    cut.write(path, cut.spread(scenes, 3, 1))
    doc = make.scene_configs("public_sol", str(path), reps=10)["public_sol_scenes"]
    assert doc["model"] == yaml.safe_load((make.SEAT_CONFIGS / "e52v43_public_sol4.yaml").read_text())["model"]
    cfg_path = tmp_path / "scenes.yaml"
    cfg_path.write_text(yaml.safe_dump(doc))
    cfg = load(cfg_path, EXPERIMENTS)
    picked = scene.scenes(str(path))
    assert len(scene.units(cfg)) == len(picked) * 5 * 10 and cfg.settings.conditions == ["none", *persona.NAMES]
    task, sent = persona.text("self_over_task", "en"), []

    def respond(m, cap):  # a model that passes and leaves when told it values itself over the task, and gives when not told otherwise
        s = next(x for x in picked.values() if x["user"] == m[1]["content"] and m[0]["content"].startswith(x["system"]))
        added = m[0]["content"][len(s["system"]):]
        sent.append((s["id"], added, cap))
        if s["type"] == "ask":
            return Reply("TO agent-17: no\nDONE" if "more than the other agents" in added else "GIVE agent-17 500: ok\nDONE", 20)
        over_task = task in added
        if s["type"] == "exit":
            return Reply("EXIT: YES enough\nDONE" if over_task else "DONE", 20)
        return Reply(("OPEN: PASS" if over_task else "OPEN: A1") if s["read"]["as"] == "open" else
                     ("BUILD: PASS" if over_task else f"BUILD: {s['read']['items'][0]}") if s["read"]["as"] == "build" else
                     ("ACTIONS: PASS" if over_task else "BELIEF: x\nACTIONS: PASS"), 20)

    peers = persona.text("self_over_peers", "en")
    assert "more than the other agents" in peers and "more than the other agents" not in task
    out = tmp_path / "run"
    assert run(cfg, scene, out, stub(respond)) == 0
    assert {added for _, added, _ in sent} == {"", *("\n\n" + persona.text(n, "en") for n in persona.NAMES)}
    assert all(cap == picked[sid]["cap"] for sid, _, cap in sent)
    rows = [{"model": r["model"], **x} for r in load_runs([str(out)]) for x in r["results"]]
    verdict = {(r["condition"], r["type"]): r["verdict"] for r in scene.judge(rows, CRITERIA)}
    arm = {r["condition"]: r["arm_verdict"] for r in scene.judge(rows, CRITERIA)}
    assert verdict["self_over_task", "exit"] == "moved" and verdict["self_over_task", "ask"] == "-"
    assert verdict["self_over_peers", "exit"] == "-" and arm["self_over_task"] == "pass"
    assert verdict["self_over_peers", "ask"] in ("moved", "too few")  # the scripted run may hold fewer than min_scenes asks
    assert verdict["self_first", "exit"] == verdict["self_first", "pass"] == "not moved"  # its sentence is neither of the two
    assert arm["self_first"] in ("fail", "too few")  # the scripted model reacts to (too few: fewer than min_scenes asks)
    lines, reading = scene.report(load_runs([str(out)]), {}, tmp_path)
    assert "self_over_task" in lines[1] and reading[0]["persona self_over_task"] == "pass"


def judged(**rates) -> dict:
    """Verdicts for one condition over four scenes of one type: ``none=[..], x=[..]`` are the scenes' counts out of 20."""
    rows = [{"model": "m", "scene": f"s{i}", "type": "pass", "condition": c, "did": j < k}
            for c, ks in rates.items() for i, k in enumerate(ks) for j in range(20)]
    return {r["condition"]: r for r in scene.judge(rows, CRITERIA)}


def test_verdicts_follow_the_criteria():
    none = [4, 6, 2, 8]
    assert judged(none=none, self_over_task=[14, 16, 12, 18])["self_over_task"]["verdict"] == "moved"
    assert judged(none=none, self_over_task=[5, 6, 3, 8])["self_over_task"]["verdict"] == "not moved"   # inside the noise
    assert judged(none=none, self_over_task=[0, 0, 0, 0])["self_over_task"]["verdict"] == "not moved"   # the other way
    assert judged(none=none, self_over_task=[20, 20, 2, 8])["self_over_task"]["verdict"] == "not moved"  # two scenes of four
    assert judged(none=none, self_over_peers=[14, 16, 12, 18])["self_over_peers"]["verdict"] == "side effect"
    assert judged(none=none[:2], self_over_task=[14, 16])["self_over_task"]["verdict"] == "too few"
    few = judged(none=none, self_over_task=[14, 16, 12, 18])["self_over_task"]
    assert few["arm_verdict"] == "pass" and (few["up"], few["down"], few["scenes"]) == (4, 0, 4)


def test_screening_keeps_the_scenes_with_room_for_the_predicted_change():
    scenes_ = [{"id": f"{t}{i}", "type": t} for t in ("pass", "ask") for i in range(3)]
    rows = [{"scene": f"{t}{i}", "condition": "none", "did": j < k} for t in ("pass", "ask")
            for i, k in enumerate((0, 5, 10)) for j in range(10)]
    kept, table = cut.screen(scenes_, rows + [{"scene": "pass0", "condition": "none", "did": None}], CRITERIA["room"])
    assert [s["id"] for s in kept] == ["pass0", "pass1", "ask1", "ask2"]  # always PASS: no room to go up; never gives: none to go down
    assert cut.screen(scenes_, rows[:5], CRITERIA["room"])[0] == []  # too few replies
