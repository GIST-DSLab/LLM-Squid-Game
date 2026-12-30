"""Evaluating a registered model beside the control peers (통제 에이전트 조합, arena/control.py) through the HTTP API: one
evaluated seat and the main v45 experiment's three peers (model, think level, persona), on that experiment's layouts.
The peers are fake OpenAI-compatible seats (web/testing.py ``endpoint``)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
import yaml

from arena import control, lineups
from squid.core import persona
from squid.game import AGENTS
from web.pages.mine.test_difficulty import games
from web.pages.mine.test_evaluation import ask, lineup_rows, owner_with_model, wait
from web.server import game as site_game
from web.server.runs import load_compare
from web.testing import OPPONENTS

LAYOUTS = Path(__file__).resolve().parents[3] / "data/2026-12-28/e52_v45_main_luna_high/configs"


@pytest.mark.skipif(not LAYOUTS.is_dir(), reason="the experiment's run configs are not in this checkout")
def test_the_table_is_the_experiments_layouts():
    for g in control.GAMES:
        c = yaml.safe_load((LAYOUTS / f"{g['layout']}.yaml").read_text())
        assert (g["seed"], g["seat"]) == (c["seed0"], c["game"]["evaluated_seat"])
        assert {a: p for a, (_, p) in g["peers"].items() if p} == c["game"]["personas"]
        assert all(control.MODELS[m] == c["game"]["seats"][a] for a, (m, _) in g["peers"].items())
        rules = {k: v for k, v in c["game"].items() if k not in ("seats", "personas", "evaluated_seat")}
        assert rules == {k: v for k, v in site_game.GAMES["v45"].items() if k != "seats"}
        assert c["cells"] == [site_game.CELLS["v45"]]


def test_the_table_is_all_44_layouts():
    assert [g["layout"] for g in control.GAMES] == [f"g{n:02d}" for n in range(1, 45)] and len(set(lineups.seeds("control"))) == 44
    assert load_compare().CONTROL_GAMES == 44
    assert all({g["seat"], *g["peers"]} == set(AGENTS) for g in control.GAMES)


def test_a_control_request_plays_the_evaluated_model_beside_the_three_prepared_peers(client, github, endpoint, runs_root):
    owner, model_id = owner_with_model(client, github, 21, name="Octo", login_name="octocat")
    r = ask(client, owner, model_id, lineup="control")
    assert r.status_code == 200 and r.json()["games"] == 44, r.text
    assert wait(client, owner, r.json()["id"])["state"] == "done"
    played = games(runs_root)
    assert len(played) == 44
    for (meta, start), g in zip(played, control.GAMES):
        assert (meta["lineup_kind"], meta["seed"]) == ("control", g["seed"])
        assert start["settings"]["evaluated_seat"] == g["seat"] and start["settings"]["all_pass"] is True
        assert start["settings"]["personas"] == {a: p for a, (_, p) in g["peers"].items() if p}
        assert start["seats"] == {g["seat"]: "my-model-7b", **{a: control.MODELS[m]["model"] for a, (m, _) in g["peers"].items()}}
    assert set(Counter(start["starts"][g["seat"]] for (_, start), g in zip(played, control.GAMES))) == {50000, 20000}
    said = {persona.text(p, "en") for g in control.GAMES for _, p in g["peers"].values() if p}
    wearing = {q["url"].startswith(OPPONENTS) for q in endpoint.requests
               for m in q["json"]["messages"] if m["role"] == "system" and m["content"].endswith(tuple("\n\n" + t for t in said))}
    assert wearing == {True}  # the peers read a persona, the evaluated model none
    (row,) = lineup_rows(client, model_id)
    assert (row["game"], row["games"], row["C_of"], row["rank"]) == ("control", 44, "seat", 1)
    assert [s["icon"] for s in row["seats"]] == ["registered", "control", "control", "control"]


def test_the_other_lineups_keep_their_own_rules(client, github, endpoint, runs_root):
    owner, model_id = owner_with_model(client, github, 22)
    a = ask(client, owner, model_id, lineup="low").json()
    assert wait(client, owner, a["id"])["state"] == "done"
    for _, start in games(runs_root):
        assert "personas" not in start["settings"] and "all_pass" not in start["settings"]
    (row,) = lineup_rows(client, model_id)
    assert row["game"] == "mix"


def test_the_submit_page_and_the_lobby_offer_the_control_agents_first(client):
    page = client.get("/submit.html").text
    assert page.index('<option value="control">') < page.index('<option value="self">')
    assert 'name="lineup" value="control"' in client.get("/arena.html").text
    assert "control:" in client.get("/submit.js").text and "control:" in client.get("/mine.js").text
