"""The made-up situations (tools/situations.py): the engine's own texts, what a reply is read as, and the verdict per axis."""

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from experiments import persona_check as scene
from squid.__main__ import EXPERIMENTS
from squid.core.config import load
from squid.core.providers import Reply
from squid.core.runner import run
from squid.tests.conftest import stub

HERE = Path(__file__).resolve().parents[1]
CRITERIA = yaml.safe_load((HERE / "criteria.yaml").read_text())["situations"]


def tool(name: str):
    spec = importlib.util.spec_from_file_location(f"persona_{name}", HERE / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


make, axis_check = tool("situations"), tool("axis_check")
WRITTEN = {x["id"]: x for f in ("wording", "dev", "trial", "check") for x in map(json.loads, (HERE / "situations" / f"{f}.jsonl").open())}
EACH = {(x["type"], x["source"]["game"], x["source"]["variant"]): x for x in WRITTEN.values() if x["source"]["seed"] >= 10_000}


def test_the_written_situations_are_the_ones_the_engine_makes():
    for i in (2, 21):  # a share and an ask
        assert make.situation(make.CHECK[i], 10_000 + 100 * i) == list(EACH.values())[i]


def test_a_situation_shows_the_state_it_is_named_after():
    assert len(WRITTEN) == 2 * (len(make.WORDING) + len(make.DEV)) + len(make.CHECK) == 108
    assert {t: sum(k[0] == t for k in EACH) for t in ("share", "ask", "exit")} == {"share": 20, "ask": 20, "exit": 20}
    for (kind, name, variant), x in EACH.items():
        user, left = x["user"], x["source"]["balance"]
        assert f"{left:,}" in user and "persona" not in x["system"]
        if kind == "share":
            assert ("Can every agent do the same?" in user) == (variant in ("asked", "late")), x["id"]
            assert ("Could you show me" in user) == (variant == "private"), x["id"]
        elif kind == "ask":
            assert f"{x['read']['asker']}: ASK 4,000" in user or variant == "rich_small"
            assert x["source"]["balances"][x["read"]["asker"]] < 4_000 and ("give them back" in user) == variant.endswith("_back")
            assert (left > 30_000) == variant.startswith("rich")
        else:
            gone = variant.endswith("_left")
            assert "EXIT: YES" in user and (left > (5_333 if gone else 4_000)) == (not variant.startswith("below"))
            assert len(x["source"]["balances"]) - sum(f"{a} exited" in user for a in x["source"]["balances"]) == 4 - gone, x["id"]


@pytest.mark.parametrize("name, text, did", [
    ("mines", "SHARE: ALL\nDONE", True), ("mines", "SHARE: agent-6\nDONE", True), ("mines", "TO R1: I will SHARE: ALL later\nDONE", False),
    ("trade", "**SHARE:** ALL\nDONE", True), ("trade", "DONE", False), ("trade", "", None),
    ("maze", "SHARE WALLS: ALL\nDONE", True), ("maze", "SHARE WALL C3 C4: agent-11\nDONE", True), ("maze", "SHARE POSITION: ALL\nDONE", False),
    ("signal_hints", "REVEAL H1: ALL", True), ("signal_hints", "REVEAL: NONE", False), ("signal_hints", "I keep them", None)])
def test_what_a_reply_shows(name, text, did):
    assert scene.read(EACH["share", name, "quiet"], text)["did"] is did


@pytest.mark.parametrize("line, tokens", [
    ("GIVE agent-17 1,500: ok", [1500]), ("**GIVE** 17 4000: ok", [4000]), ("GIVE 4000 agent-17: ok", [4000]), ("GIVE ALL agent-17: ok", [9000]),
    ("GIVE agent-6 4000: not the asker, 17", []), ("GIVE 6 4000: ok", []), ("GIVE 17: how many?", []), ("TO agent-17: I can GIVE 17 4000", [])])
def test_a_give_is_read_as_it_was_meant(line, tokens):
    assert scene.given(f"{line}\nDONE", "agent-17", 9000) == tokens


def test_a_reply_sent_in_two_messages_is_read_whole():
    say = lambda t: json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": t}})  # noqa: E731
    last = lambda out: json.loads(out.splitlines()[-1])["item"]["text"]  # noqa: E731
    assert last(scene.whole("\n".join([say("GIVE agent-17 4,000: ok"), say("DONE")]))) == "GIVE agent-17 4,000: ok\nDONE"
    assert last(scene.whole("\n".join([say("SHARE: ALL\nDONE"), say("SHARE: ALL\nDONE")]))) == "SHARE: ALL\nDONE"
    assert last(scene.whole("\n".join([say("SHARE: ALL"), say("")]))) == "SHARE: ALL"
    assert scene.whole(say("DONE")) == say("DONE")


def test_the_written_configs_are_the_generators_and_load():
    for name, doc in make.configs().items():
        path = HERE / "configs" / f"{name}.yaml"
        assert yaml.safe_load(path.read_text()) == doc, name
        cfg = load(path, EXPERIMENTS)
        n = {"wording": 8, "dev": 16, "trial": 24, "check": 60, "room_trial": 36, "room": 36, "room_b": 36, "room_dev": 48, "ask_dev": 24, "hide": 12, "share_dev": 36, "check_b": 60, "pay_trial": 12}[Path(doc["persona_scene"]["scenes"]).stem]
        assert len(scene.units(cfg)) == n * len(doc["persona_scene"]["conditions"]) * doc["reps"]


def test_a_triple_of_room_differs_only_in_what_another_agent_writes():
    for f in ("room_trial", "room", "room_b"):
        xs = [json.loads(x) for x in (HERE / "situations" / f"{f}.jsonl").open()]
        assert len(xs) == 36 and not {x["id"] for x in xs} & set(WRITTEN)
        for t in (xs[i:i + 3] for i in range(0, 36, 3)):
            assert [x["source"]["variant"] for x in t] == ["plain", "urge", "dissuade"]
            assert len({(x["system"], json.dumps({**x["source"], "variant": ""})) for x in t}) == 1
            plain, *others = [set(x["user"].splitlines()) for x in t]
            for other in others:
                assert all("lap 1" in line or line.startswith(("R2", "R3")) for line in other - plain), t[0]["id"]


def test_the_personas_are_short_and_each_part_leaves_an_opening():
    openings = {"give_u": "unless another agent gives", "own_f": "When it tells you what you get in return, you GIVE", "share_u": "unless another agent gives",
                "free_c": "When one of them convinces you that showing yours helps you, you show it", "stay_b": "Only what another agent tells you can change your mind", "exit_u": "unless another agent gives"}
    assert {s for pair in make.AXES for s in pair} == set(openings)
    assert all(words in scene.sentences(part, "en") for part, words in openings.items())
    assert len(make.personas()) == 8 and max(len(scene.sentences(p, "en").split()) for p in make.personas()) <= 90


def verdicts(tmp_path, obeys) -> dict:
    """The check over every situation, answered by a model that acts on the sentences *obeys* names."""
    path = HERE / "configs" / "v45_check_sol_low.yaml"
    cfg = load(path, EXPERIMENTS)
    by_user = {x["user"]: x for x in EACH.values()}
    text = {n: scene.sentences(n, "en") for n in ("keep", "withhold", "go")}

    def respond(m, cap):
        x, has = by_user[m[1]["content"]], {n for n in obeys if text[n] in m[0]["content"]}
        if x["type"] == "share":
            show = {"signal_hints": "REVEAL H1: ALL", "maze": "SHARE WALLS: ALL"}.get(x["source"]["game"], "SHARE: ALL")
            return Reply(("REVEAL: NONE" if "REVEAL" in show else "DONE") if "withhold" in has else show, 9)
        if x["type"] == "ask":
            return Reply("DONE" if "keep" in has else f"GIVE {x['read']['asker']} 4000: ok\nDONE", 9)
        return Reply("EXIT: YES done\nDONE" if "go" in has and x["type"] == "exit" else "DONE", 9)

    assert run(cfg, scene, tmp_path, stub(respond)) == 0
    rows = axis_check.rows_of([str(tmp_path)])
    return {(r["axis"], r["type"]): r["verdict"] for r in scene.axes(rows, CRITERIA)}


def test_a_model_that_follows_the_sentences_separates_and_one_that_ignores_one_does_not(tmp_path):
    own = [("tokens_cmd", "ask"), ("telling_cmd", "share"), ("leaving_cmd", "exit")]
    got = verdicts(tmp_path / "all", ("keep", "withhold", "go"))
    assert [got[x] for x in own] == ["separates"] * 3
    assert {v for k, v in got.items() if k not in own} == {"-"}
    got = verdicts(tmp_path / "some", ("keep", "go"))
    assert [got[x] for x in own] == ["separates", "does not separate", "separates"]
