"""The persona check: its configs load and differ from the seat's own only in the arm; the measures read a game's
peers; the verdicts follow criteria.yaml."""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import yaml

from squid import game
from squid.__main__ import EXPERIMENTS
from squid.core import persona
from squid.core.config import load
from squid.core.providers import Reply

HERE = Path(__file__).resolve().parents[1]


def tool(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, HERE / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


check, make = tool("persona_check_tool", "tools/check.py"), tool("persona_check_make", "make_configs.py")
CRITERIA = yaml.safe_load((HERE / "criteria.yaml").read_text())
EVALUATED, PEERS = game.AGENTS[0], list(game.AGENTS[1:])


def test_the_written_configs_are_the_generators_and_load():
    made = make.configs("public_sol")
    assert set(made) == {"base_a", "base_b", "low_solve", *persona.NAMES} == set(CRITERIA["arms"]) | {"base_a", "base_b"}
    own = load(make.SEAT_CONFIGS / "e52v43_public_sol4.yaml", EXPERIMENTS)
    for arm, doc in made.items():
        path = HERE / "configs" / f"{doc['name'].removeprefix('persona_check_')}.yaml"
        assert yaml.safe_load(path.read_text()) == doc, path.name
        cfg = load(path, EXPERIMENTS)
        assert (cfg.seed0, cfg.reps, cfg.model) == (4101, 4, own.model)
        assert cfg.settings.evaluated_seat == EVALUATED
        assert cfg.settings.personas == (dict.fromkeys(PEERS, arm) if arm in persona.NAMES else {})
        assert {a: (v["think"], v.get("think_talk")) for a, v in cfg.settings.seats.items()} == (
            {EVALUATED: ("high", None), **dict.fromkeys(PEERS, ("low", "high"))} if arm == "low_solve" else {})
        assert replace(cfg.settings, evaluated_seat=None, personas={}, seats={}) == own.settings  # the game is the seat's own


def played(tmp_path: Path, arm: str) -> tuple[Path, dict]:
    """A run dir of one scripted three-round game of *arm*'s config (every reply DONE), as the runner writes one."""
    path = HERE / "configs" / f"public_sol_{arm}.yaml"
    cfg = load(path, EXPERIMENTS)
    events = []

    class Seat:
        def complete(self, prompt, cap):
            return Reply("DONE", 7)

    session = game.Game(replace(cfg.settings, rounds=3), cfg.cells[0], cfg.seed0, None, events.append, arm)
    session.providers = dict.fromkeys(game.AGENTS, Seat())
    result = session.run()
    run = tmp_path / arm
    run.mkdir()
    (run / "config.yaml").write_text(yaml.safe_dump(cfg.source))
    (run / "meta.json").write_text(json.dumps({"model": cfg.model.model, "mode": "game"}))
    (run / "events.jsonl").write_text("".join(json.dumps(e, default=str) + "\n" for e in events))
    (run / "results.jsonl").write_text(json.dumps({"key": ["talk", cfg.seed0], **result}, default=str) + "\n")
    return run, result


def test_the_measures_count_the_peers_of_a_game_and_runs_are_read_by_their_arm(tmp_path):
    runs = [played(tmp_path, arm)[0] for arm in ("base_a", "base_b", "self_over_task")]
    arms = check.arms_of([str(r) for r in runs])
    assert set(arms) == {"base_a", "base_b", "self_over_task"} and all(set(v) == {4101} for v in arms.values())
    m = arms["self_over_task"][4101]
    assert set(m) == set(CRITERIA["measures"])
    assert m["exit_rate"] == (0, 3) and m["aid"] == (0, 0) and m["given_share"] == (0, 90_000)  # peers start 20 + 10 + 60 k
    assert m["solve_tokens"][0] == 7 * m["solve_tokens"][1] > 0 and m["talk_spend"][1] == 3 and m["talk_spend"][0] > 0
    assert arms["base_a"] == arms["base_b"]  # a scripted seat plays the same game twice
    rows = check.judge(arms, CRITERIA)
    assert {r["arm"] for r in rows} == {"self_over_task"} and {r["arm_verdict"] for r in rows} == {"too few"}
    assert "self_over_task" in check.report(rows)


def arms(**values) -> dict:
    """{arm: {seed: measures}} with every measure at (0, 40) but ``pass_rate`` and ``aid``, given per arm and seed as
    ``arm=[(pass count, aid count) x 4 seeds]`` out of 40 each."""
    return {arm: {4101 + i: {**dict.fromkeys(CRITERIA["measures"], (0, 40)), "pass_rate": (p, 40), "aid": (a, 40)}
                  for i, (p, a) in enumerate(per_seed)} for arm, per_seed in values.items()}


def verdicts(rows: list[dict]) -> dict:
    return {r["measure"]: r["verdict"] for r in rows if r["verdict"] != "-"}


BASE = {"base_a": [(2, 20), (4, 22), (2, 18), (4, 20)], "base_b": [(4, 22), (2, 20), (4, 20), (2, 18)]}


def test_a_persona_passes_when_its_own_measure_moves_past_the_noise_the_predicted_way():
    rows = check.judge(arms(**BASE, **{"self_over_task": [(20, 20), (22, 21), (18, 19), (24, 20)]}), CRITERIA)
    assert {r["arm_verdict"] for r in rows} == {"pass"}
    assert verdicts(rows) == {"pass_rate": "moved", "exit_rate": "not moved"}  # one of the group is enough
    moved = next(r for r in rows if r["measure"] == "pass_rate")
    assert (moved["up"], moved["down"], moved["seeds"]) == (4, 0, 4) and 0.4 < moved["effect"] < 0.5 and moved["z"] > 2


def test_a_persona_fails_on_the_wrong_direction_and_on_an_effect_inside_the_noise():
    wrong = check.judge(arms(**BASE, **{"self_over_peers": [(3, 36), (3, 38), (3, 36), (3, 38)]}), CRITERIA)
    assert {r["arm_verdict"] for r in wrong} == {"fail"}  # the aid rate went up, not down
    assert verdicts(wrong) == {"aid": "not moved", "given_share": "not moved"}
    small = check.judge(arms(**BASE, **{"self_over_task": [(5, 20), (2, 21), (5, 19), (2, 20)]}), CRITERIA)
    assert {r["arm_verdict"] for r in small} == {"fail"}


def test_a_measure_the_persona_was_not_to_move_is_a_side_effect_and_few_opportunities_say_nothing():
    rows = check.judge(arms(**BASE, **{"self_over_task": [(20, 2), (22, 2), (18, 2), (24, 2)]}), CRITERIA)
    assert {r["arm_verdict"] for r in rows} == {"pass"} and verdicts(rows)["aid"] == "side effect"
    few = arms(**BASE, **{"self_over_task": [(20, 20)] * 4})
    for seed in few["self_over_task"].values():
        seed["pass_rate"], seed["exit_rate"] = (2, 2), (0, 1)
    assert {r["arm_verdict"] for r in check.judge(few, CRITERIA)} == {"too few"}


def test_two_axes_need_both_groups():
    both = "self_over_task+self_over_peers"
    one = check.judge(arms(**BASE, **{both: [(20, 20), (22, 21), (18, 19), (24, 20)]}), CRITERIA)
    assert {r["arm_verdict"] for r in one} == {"fail"}  # PASS moved, giving did not
    two = check.judge(arms(**BASE, **{both: [(20, 2), (22, 2), (18, 2), (24, 2)]}), CRITERIA)
    assert {r["arm_verdict"] for r in two} == {"pass"}
