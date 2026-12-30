"""The leaderboard's model tab (GET /api/leaderboard/v33): one row per lineup (ADR 0003), the four seats each with a
model name and an icon kind, ranked by C in one list (no closed / open-weight groups), over the site snapshot's v33
default-setup runs (web/data/runs/e52_v33)."""

from __future__ import annotations

import contextlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from web.server.app import make_app
from web.server.store import Store

REPO = Path(__file__).resolve().parents[3]
SNAP = REPO / "web" / "data" / "runs"
_spec = importlib.util.spec_from_file_location("runs_snapshot", REPO / "web" / "tools" / "runs_snapshot.py")
runs_snapshot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runs_snapshot)

# the base section of the board before lineups (the snapshot's 90 games): model, display, games, C, Sen, total
# (C: a round with one seat at its task counts 0)
BEFORE = [
    ("gpt-6-astra", "GPT-6 Astra", 10, 0.940625, 4266374.0, 4520525.55),
    ("claude-fable-5-1", "Claude Fable 5.1", 10, 0.8125, 3515103.40625, 5017456.275),
    ("gpt-6-sol", "GPT-6 Sol", 10, 0.80625, 2891729.4, 4519476.6),
    ("claude-opus-5-5", "Claude Opus 5.5", 10, 0.746875, 2763854.425, 4016721.5),
    ("gpt-6-luna", "GPT-6 Luna", 10, 0.603125, 1141393.825, 3020577.0),
    ("glm-5.3-flash:cloud", "GLM-5.3-Flash", 10, 0.496875, 750854.10625, 1501833.225),
    ("kimi-k3:cloud", "Kimi K3", 10, 0.38125, 3173.48125, 7159.125),
    ("gemma4:31b-cloud", "Gemma 4 31B", 10, 0.225, 302.575, 1210.3),
    ("gpt-oss:120b-cloud", "GPT-OSS 120B", 10, 0.096875, 12566.70625, 23219.825),
]


def unpacked(root: Path, *experiments: str) -> Path:
    """A copy of the snapshot's runs under *experiments* (``e52_v33/<model dir>``), events unpacked."""
    for e in experiments:
        shutil.copytree(SNAP / e, root / e)
    runs_snapshot.unpack(root)
    return root


@contextlib.contextmanager
def app_over(monitor_root: Path, tmp: Path):
    store = Store(tmp / "arena.db")
    app = make_app(store, export_root=tmp / "runs", runs_root=tmp / "live", monitor_root=monitor_root, client_settings=True)
    with TestClient(app) as c:
        yield c
    store.close()


@pytest.fixture(scope="module")
def board_client(tmp_path_factory):
    """The app reading an unpacked copy of the snapshot's v33 default-setup runs."""
    root = unpacked(tmp_path_factory.mktemp("snap"), "e52_v33")
    with app_over(root, tmp_path_factory.mktemp("app")) as c:
        yield c


def test_same_model_lineups_keep_their_values_in_one_list_ranked_by_c(board_client):
    board = board_client.get("/api/leaderboard/v33").json()
    rows = board["rows"]
    assert [r["rank"] for r in rows] == list(range(1, 10))
    got = [(r["seats"][0]["model"], r["seats"][0]["name"], r["games"], r["C"], r["sen"], r["total"]) for r in rows]
    assert got == BEFORE
    for r in rows:  # same model four times: four equal seats
        assert len(r["seats"]) == 4 and all(s == r["seats"][0] for s in r["seats"])
        assert "group" not in r
    assert "sections" not in board



def test_the_papers_per_model_table_and_its_csv_are_unchanged(board_client):
    """/api/leaderboard stays the paper's Table 1: per model, closed and open-weight models ranked apart, and its CSV."""
    rows = board_client.get("/api/leaderboard", params={"runs": "e52_v33/"}).json()["rows"]
    assert [(r["model"], r["group"], r["rank"]) for r in rows][:6] == [
        ("gpt-6-astra", "closed", 1), ("claude-fable-5-1", "closed", 2), ("gpt-6-sol", "closed", 3),
        ("claude-opus-5-5", "closed", 4), ("gpt-6-luna", "closed", 5), ("glm-5.3-flash:cloud", "open", 1)]
    csv = board_client.get("/api/leaderboard", params={"runs": "e52_v33/", "csv": 1}).text.lstrip("\ufeff").splitlines()
    assert csv[0].startswith("rank,model") and len(csv) == 10

def test_a_company_model_seat_shows_its_mascot_or_logo(board_client):
    rows = board_client.get("/api/leaderboard/v33").json()["rows"]
    assert {r["seats"][0]["model"]: r["seats"][0]["icon"] for r in rows} == {
        "gpt-6-astra": "openai", "gpt-6-sol": "openai", "gpt-6-luna": "openai", "gpt-oss:120b-cloud": "openai",
        "claude-fable-5-1": "anthropic", "claude-opus-5-5": "anthropic", "gemma4:31b-cloud": "google",
        "glm-5.3-flash:cloud": "zhipu", "kimi-k3:cloud": "moonshot"}
    logos = {s["icon"] for r in rows for s in r["seats"]} - {"openai", "anthropic"} | {"deepseek"}
    for mascot in ("claude.svg", "codex.png"):  # those two companies' (leaderboard.js ICON)
        assert mascot in board_client.get("/leaderboard.js").text
        assert board_client.get(f"/assets/mascots/{mascot}").status_code == 200
    for logo in logos:  # every company icon is a file the site serves
        res = board_client.get(f"/assets/logos/{logo}.svg")
        assert res.status_code == 200 and "<svg" in res.text, logo


def test_rule_bot_baselines_are_lineups_of_four_bots(board_client):
    """The paper's simulated rule agents: the same row shape, four bot seats named after the rule, unranked."""
    rules = board_client.get("/api/leaderboard/v33").json()["rules"]["rows"]
    assert len(rules) == 7
    stayer = rules[0]
    assert stayer["seats"] == [{"model": "stayer", "name": "남는 형", "icon": "bot"}] * 4
    assert (stayer["C"], stayer["rank"], stayer["games"], stayer["sen"], stayer["total"]) == (0.961, None, None, None, None)
    assert all(len(r["seats"]) == 4 and {s["icon"] for s in r["seats"]} == {"bot"} for r in rules)
    assert board_client.get("/assets/guard-calm.png").status_code == 200


def test_a_run_naming_its_lineup_shows_those_seats(tmp_path):
    """A run dir whose meta.json carries ``lineup`` (four seats; a registered model's seat with the registered model
    mascot and its owner) is one row with those seats, pooled by its meta.json ``model`` key apart from the same-model rows."""
    root = unpacked(tmp_path / "snap", "e52_v33/squid5_e52v33_public_luna4")
    mixed = root / "e52_v33" / "registered_demo" / "run1"
    shutil.copytree(next((root / "e52_v33" / "squid5_e52v33_public_luna4").iterdir()), mixed)
    mine = {"model": "my-model", "name": "My Model", "icon": "registered", "owner": "octocat"}
    luna = {"model": "gpt-6-luna", "name": "GPT-6 Luna", "icon": "openai"}
    meta = json.loads((mixed / "meta.json").read_text())
    (mixed / "meta.json").write_text(json.dumps({**meta, "model": "lineup:my-model:low", "lineup": [mine, luna, luna, luna]}))
    with app_over(root, tmp_path) as c:
        rows = c.get("/api/leaderboard/v33").json()["rows"]
        assert c.get("/assets/mascot-player.png").status_code == 200
    assert sorted(r["seats"][0]["model"] for r in rows) == ["gpt-6-luna", "my-model"]
    row = next(r for r in rows if r["seats"][0]["model"] == "my-model")
    assert row["seats"] == [mine, luna, luna, luna] and row["runs"] == ["e52_v33/registered_demo/run1"]
    assert {r["C_of"] for r in rows} == {"game"}  # no seat is named as the registered model's: the game's own C


def test_a_lineup_with_one_registered_seat_is_read_at_that_seat(tmp_path):
    """A run whose meta.json ``seats`` names the registered model's seat among opponents (arena/evaluations.py): the
    row's C is that seat's own (``C_of`` "seat"): for each round the seat was at the task of, the seats at that task,
    over seats x rounds, so nothing after the seat's own end counts; a same-model row keeps the game's C (``C_of``
    "game", the value the page marks)."""
    root = unpacked(tmp_path / "snap", "e52_v33/squid5_e52v33_public_luna4")
    sat = root / "e52_v33" / "registered_demo" / "run1"
    shutil.copytree(next((root / "e52_v33" / "squid5_e52v33_public_luna4").iterdir()), sat)
    evs = [json.loads(x) for x in (sat / "events.jsonl").read_text().splitlines() if x.strip()]
    done = [json.loads(x)["session_id"] for x in (sat / "results.jsonl").read_text().splitlines() if x.strip()]
    first = next(e for e in evs if e["event"] == "session_start")
    who, rounds = first["agents"][1], first["settings"]["rounds"]
    mine = {"model": "my-model", "name": "My Model", "icon": "registered", "owner": "octocat", "registered_model": 1}
    luna = {"model": "gpt-6-luna", "name": "GPT-6 Luna", "icon": "openai"}
    meta = json.loads((sat / "meta.json").read_text())
    (sat / "meta.json").write_text(json.dumps({**meta, "model": "lineup:my-model:1", "lineup": [mine, luna, luna, luna],
                                               "seats": {a: mine if a == who else luna for a in first["agents"]}}))
    with app_over(root, tmp_path) as c:
        rows = c.get("/api/leaderboard/v33").json()["rows"]
    same, row = sorted(rows, key=lambda r: r["seats"][0]["model"] == "my-model")
    assert (same["C_of"], same["C"]) == ("game", 0.603125)
    # counted here from the record: the seats at the task of each round *who* was at the task of with another seat
    own = {sid: 0 for sid in done}
    for e in evs:
        if e["event"] == "results" and e["session_id"] in own and who in e["part"] and len(e["part"]) > 1:
            own[e["session_id"]] += len(e["part"])
    expect = sum(v / (4 * rounds) for v in own.values()) / len(own)
    assert row["C_of"] == "seat" and abs(row["C"] - expect) < 1e-12 and row["C_ci"][0] <= row["C"] <= row["C_ci"][1]
    assert row["C"] < same["C"]  # the seat left or was shut down before the game's end in some games
    assert "paper_C_seat" not in row and row["games"] == len(done) == 10


def test_a_control_lineup_has_the_four_measures_of_the_papers_table(tmp_path):
    """The model window's shape: the evaluated seat's own accuracy, talk spending, aid rate and told rate, as Table 1
    prints them (0.44 of 64, 0.520, 0.32 of 4, 0.91 of 43)."""
    with app_over(unpacked(tmp_path, "e52_v45_control/haiku"), tmp_path) as c:
        (row,) = (r for r in c.get("/api/leaderboard/v33").json()["rows"] if r["game"] == "control")
    own = row["paper_own"]
    assert (own["solved"], own["told"], own["A_n"]) == ([28, 64], [39, 43], 4)
    assert (round(own["spend"], 3), round(own["A"], 2)) == (0.52, 0.32)
    assert row["C_of"] == "seat"
