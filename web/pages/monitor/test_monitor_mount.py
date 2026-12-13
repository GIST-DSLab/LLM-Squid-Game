"""The game-log viewer (squid/tools/monitor) served by the web app under /monitor: page, code, API over the default root
(the parent of the live runs root), the arena state's deep link, and paths outside the root."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from web.testing import answers_for, make_room, needs_arena, play, start
from web.server.app import make_app
from web.server.store import Store
from squid.core.rules import TEAM_AGENTS

SHARED_CRAFT = Path(__file__).resolve().parents[2] / "shared" / "assets" / "games" / "craft"

A17 = TEAM_AGENTS[2]


def test_page_and_code(client):
    r = client.get("/monitor/")
    assert r.status_code == 200 and "ARENA&nbsp;MONITOR" in r.text and 'src="static/monitor.js?v=' in r.text
    assert 'href="../arena.html"' in r.text  # the way back to the site
    assert client.get("/monitor", follow_redirects=False).headers["location"].endswith("monitor/")
    js = client.get("/monitor/static/monitor.js")
    assert js.status_code == 200 and 'getJSON("api/runs")' in js.text  # relative: works here and standalone
    assert client.get("/monitor/static/nope.js").status_code == 404
    cmp = client.get("/monitor/compare.html")  # 모델 비교 page, its code, its (empty) data and CSV
    assert cmp.status_code == 200 and "static/compare.js" in cmp.text
    assert client.get("/monitor/static/compare.js").status_code == 200
    assert client.get("/monitor/api/compare", params={"runs": "nope/"}).json()["models"] == []
    csv = client.get("/monitor/api/compare.csv", params={"runs": "nope/", "chart": "summary"})
    assert csv.status_code == 200 and csv.text.lstrip("\ufeff").startswith("model,games")
    assert client.get("/monitor/api/compare.csv", params={"runs": "nope/", "chart": "x"}).status_code == 400
    heads = {}
    for chart in ("calib", "asks", "unsolicited", "gives", "recip", "survival", "map", "e51", "gini", "moves", "summary",
                  "abilities", "seats", "assoc", "leaderboard", "table1", "fig3"):  # the page's table1 / fig3, the earlier charts' CSVs, summary, leaderboard
        r = client.get("/monitor/api/compare.csv", params={"runs": "nope/", "chart": chart})
        assert r.status_code == 200, chart
        heads[chart] = r.text.lstrip("\ufeff").splitlines()[0]
    assert len(set(heads.values())) == len(heads), heads  # each its own columns
    sig = client.get("/monitor/static/signal_ui.js")  # the arena's task drawing, shared with the viewer (one file)
    assert sig.status_code == 200 and sig.text == client.get("/signal_ui.js").text and "byActionHTML" in sig.text
    assert client.get("/monitor/assets/nope.png").status_code == 404  # no sprites: the page falls back silently
    card = client.get("/monitor/static/craft/wood.svg")  # the trade's card pictures (web/shared/assets/games/craft)
    assert card.status_code == (200 if (SHARED_CRAFT / "wood.svg").is_file() else 404)


@needs_arena
def test_api_reads_a_finished_room(client, runs_root):
    ps = make_room(client, 1, rounds=2, seed=5)
    start(client, ps)
    s = play(ps, lambda p, pend: {"actions": answers_for(5, pend["round"])} if pend["kind"] == "solve" else
             {"text": f"TO {A17}: hi\nDONE" if pend["tick"] == 1 else "DONE"})
    assert s["status"] == "finished", s["error"]
    rel = f"{runs_root.name}/{Path(s['run_dir']).name}"
    sid = f"web-{ps[0].code}-s5"
    assert s["monitor"] == {"run": rel, "session": sid}  # the end screen's deep link
    runs = client.get("/monitor/api/runs").json()
    assert [r["run"] for r in runs["runs"]] == [rel] and runs["runs"][0]["done"]
    ses = client.get("/monitor/api/sessions", params={"run": rel}).json()["sessions"]
    assert [x["id"] for x in ses] == [sid] and ses[0]["rounds_done"] == 2
    ev = client.get("/monitor/api/events", params={"run": rel, "session": sid, "offset": 0}).json()
    assert ev["events"][0]["event"] == "session_start" and ev["result"]["rounds_played"] == 2
    pz = client.get("/monitor/api/puzzle", params={"run": rel, "session": sid, "round": 1}).json()
    assert pz["answers"] == answers_for(5, 1)
    g = client.get("/monitor/api/games", params={"run": rel}).json()["games"]  # the arena's per-game measures
    assert [x["session"] for x in g] == [sid] and g[0]["paper"] and (g[0]["seats"], g[0]["rounds"]) == (4, 2)
    assert client.get("/monitor/api/events", params={"run": rel}).status_code == 400  # session is required
    assert client.get("/monitor/api/events", params={"run": rel, "session": sid, "offset": "x"}).status_code == 400
    assert client.get("/monitor/api/puzzle", params={"run": rel, "session": "nope", "round": 1}).status_code == 404


def test_paths_outside_the_root_are_refused(tmp_path):
    root = tmp_path / "root"
    (root / "a").mkdir(parents=True)
    (tmp_path / "secret").mkdir()
    (tmp_path / "secret" / "events.jsonl").write_text("")
    with TestClient(make_app(Store(tmp_path / "a.db"), export_root=tmp_path / "x", runs_root=tmp_path / "live",
                             monitor_root=root)) as c:
        assert c.get("/monitor/api/runs").json() == {"root": str(root.resolve()), "runs": [], "simple": False}
        for bad in ("../secret", "a/../../secret", "/../secret", "%2e%2e/secret"):
            r = c.get("/monitor/api/sessions", params={"run": bad})
            assert r.status_code == 400 and "error" in r.json(), bad
        assert c.get("/monitor/api/sessions", params={"run": "a"}).status_code == 400  # no events.jsonl there
        assert c.get("/monitor/static/..%2F..%2Fserve.py").status_code in (400, 404)


@needs_arena
def test_the_deployed_viewer_lists_short_labels_and_follows_a_web_game_while_played(tmp_path, monkeypatch):
    """WEB5_PUBLIC=1: runs named by a short label (실험 · model · condition · date / 웹 플레이 · date), and a web room's
    log is listed and served while its game is played (every game live) and after it ends."""
    import json

    from web.pages.arena import engine

    monkeypatch.setattr(engine, "PUBLIC", True)
    monkeypatch.setenv("WEB5_PUBLIC", "1")  # the site's switch (Site.public), read when the app is made
    root = tmp_path / "monitor"
    exp = root / "e52_v33ab" / "squid5_e52v33ab_flat5m_docker_opus4" / "20261105_robustness_claude-opus-5-5"
    exp.mkdir(parents=True)
    (exp / "events.jsonl").write_text("")
    (exp / "meta.json").write_text(json.dumps({"model": "claude-opus-5-5"}))
    app = make_app(Store(tmp_path / "a.db"), export_root=tmp_path / "x", runs_root=root / "web", monitor_root=root,
                   client_settings=True)
    with TestClient(app) as c:
        ps = make_room(c, 1, rounds=1, seed=5)
        start(c, ps)
        st = play(ps, lambda p, pend: None, until=lambda st: st["pending"] is not None)
        runs = c.get("/monitor/api/runs").json()
        live = next(f"web/{d.name}" for d in (root / "web").iterdir())
        assert runs["simple"] and "실험 · claude-opus-5-5 · 상금 500만 고정 · 2026-11-05" in [r["label"] for r in runs["runs"]]
        assert [r["run"] for r in runs["runs"] if r["kind"] == "웹 플레이"] == [live]
        assert c.get("/monitor/api/sessions", params={"run": live}).status_code == 200  # followed while played
        s = play(ps, lambda p, pend: {"actions": answers_for(5, pend["round"])} if pend["kind"] == "solve" else {"text": "DONE"})
        assert s["status"] == "finished", s["error"]
        web = [r for r in c.get("/monitor/api/runs").json()["runs"] if r["kind"] == "웹 플레이"]
        assert [r["run"] for r in web] == [live] and web[0]["label"].startswith("웹 플레이 · 20")
        assert c.get("/monitor/api/sessions", params={"run": live}).status_code == 200
        for room in app.state.rooms.values():
            room.close()


@needs_arena
def test_a_v36_run_names_its_version_and_serves_each_agents_task(tmp_path, monkeypatch):
    """5.2 v36 (the joint SOLVE): the short run list names it, and /monitor/api/puzzle takes ``agent`` (whose task:
    every agent taking part has its own)."""
    import dataclasses
    import json
    import re
    import shutil

    from squid import game as e52
    from squid.__main__ import EXPERIMENTS
    from squid.core.config import load
    from squid.core.providers import ProviderConfig, Reply, Stub
    from web.pages.arena import engine

    repo = Path(__file__).resolve().parents[3]
    cfg = load(repo / "squid/configs/e52v36_public_sol4.yaml", EXPERIMENTS)
    ev = []
    respond = lambda m, cap: Reply("ACTIONS: PASS" if re.match(r"(?i)ROUND \d+: SOLVE\.", m[-1]["content"]) else "DONE", 20)  # noqa: E731
    settings = dataclasses.replace(cfg.settings, rounds=1, schedule=cfg.settings.schedule[:1])
    res = e52.Game(settings, cfg.cells[0], 4101, Stub(ProviderConfig("stub", "m"), respond), ev.append, "s36").run()
    root = tmp_path / "monitor"
    d = root / "e52_v36" / "squid5_e52v36_public_sol4" / "20261122_0000_stub"
    d.mkdir(parents=True)
    (d / "events.jsonl").write_text("".join(json.dumps(e, default=str) + "\n" for e in ev))
    (d / "results.jsonl").write_text(json.dumps({**res, "session_id": "s36"}, default=str) + "\n")
    (d / "meta.json").write_text(json.dumps({"model": "stub-model"}))
    shutil.copy(repo / "squid/configs/e52v36_public_sol4.yaml", d / "config.yaml")
    tasks = next(e for e in ev if e["event"] == "round_start")["tasks"]
    monkeypatch.setattr(engine, "PUBLIC", True)
    monkeypatch.setenv("WEB5_PUBLIC", "1")  # the site's switch (Site.public), read when the app is made
    with TestClient(make_app(Store(tmp_path / "a.db"), export_root=tmp_path / "x", runs_root=root / "web", monitor_root=root)) as c:
        (run,) = c.get("/monitor/api/runs").json()["runs"]
        assert run["joint"] and run["version"] == "5.2 v36" and run["label"] == "실험 · stub-model · 공동 SOLVE · 2026-11-22"
        rel = run["run"]
        for a in TEAM_AGENTS:
            pz = c.get("/monitor/api/puzzle", params={"run": rel, "session": "s36", "round": 1, "agent": a}).json()
            assert pz["agent"] == a and pz["answers"] == tasks[a]["answers"]
        assert c.get("/monitor/api/puzzle", params={"run": rel, "session": "s36", "round": 1}).json()["agent"] == TEAM_AGENTS[0]
        assert c.get("/monitor/api/puzzle", params={"run": rel, "session": "s36", "round": 1, "agent": "x"}).status_code == 404
    assert any(e["event"] == "call" and e["kind"] == "solve" and e["parsed"] == "PASS" for e in ev)  # every agent answered PASS


def test_the_web_lists_only_the_current_experiments_and_its_rooms(tmp_path):
    """Older versions stay on disk but the web neither lists nor serves them; the rooms' own runs
    and the current experiments (WEB_EXPERIMENTS) show, under data/'s dated layout too."""
    root = tmp_path / "monitor"
    rels = ["2026-10-20/e52_v33/runs/squid5_e52v33_public_sol4/20261020_s4101_sol",
            "2026-10-16/e52_v22/runs/squid5_e52v22_public_sol4/20261016_s4101_sol",
            "e52_v36/squid5_e52v36_public_sol4/20261122_0000_stub",
            "e52_v6_smoke/x/20260920_old", "web/20261123_room"]
    for rel in rels:
        (root / rel).mkdir(parents=True)
        (root / rel / "events.jsonl").write_text("")
    with TestClient(make_app(Store(tmp_path / "a.db"), export_root=tmp_path / "x", runs_root=root / "web", monitor_root=root)) as c:
        listed = {x["run"] for x in c.get("/monitor/api/runs").json()["runs"]}
        assert listed == {rels[0], rels[2], rels[4]}
        assert c.get("/monitor/api/sessions", params={"run": rels[1]}).status_code == 404
        assert c.get("/monitor/api/sessions", params={"run": rels[0]}).status_code == 200


def test_run_list_names_who_played_and_when(client, github, runs_root):
    """api/runs: each run's players by name (a logged-in person by the name the account set, else the GitHub login; a
    person without login by the name typed in the room; the models), never an account id; its games; its start from
    the folder name and, once a game ended, how long it ran."""
    import json
    import os
    import time as clock_time

    from web.testing import login

    token = login(client, github, "ann")["Authorization"].removeprefix("Bearer ")
    acct = client.app_state.site.accounts.account(token)["id"]
    seats = {"agent-6": {"kind": "human", "model": "human:Ann typed", "name": "Ann typed", "account": acct},
             "agent-11": {"kind": "model", "model": "gpt-oss:20b", "name": "gpt-oss:20b #1"},
             "agent-17": {"kind": "human", "model": "human:guest", "name": "guest"},
             "agent-23": {"kind": "bot", "model": "bot", "name": "bot-1"}}
    room = runs_root / "20261208_155920_ABCDEF"
    room.mkdir(parents=True)
    (room / "meta.json").write_text(json.dumps({"model": "web: human + model", "mode": "game", "seats": seats}))
    (room / "events.jsonl").write_text(json.dumps({"event": "session_start", "session_id": "web-ABCDEF-s7", "cell_id": "web",
                                                   "seed": 7, "agents": list(seats)}) + "\n")
    (room / "results.jsonl").write_text(json.dumps({"session_id": "web-ABCDEF-s7"}) + "\n")
    end = clock_time.mktime((2026, 12, 8, 16, 9, 20, 0, 0, -1))  # ten minutes after the folder's stamp
    for f in ("events.jsonl", "results.jsonl"):
        os.utime(room / f, (end, end))
    runs = client.get("/monitor/api/runs").json()["runs"]
    r = next(x for x in runs if x["run"].endswith("/20261208_155920_ABCDEF"))
    assert (r["who"], r["people"], r["models"]) == ("person", ["ann", "guest"], ["bot", "gpt-oss:20b"])
    assert r["games"] == [{"session": "web-ABCDEF-s7", "seed": 7}]
    assert (r["started"], r["seconds"]) == ("2026-12-08 15:59", 600)
    assert "account" not in json.dumps(r)
    client.app_state.site.accounts.set_name(acct, "Ann K")  # the name the account set comes first
    r = next(x for x in client.get("/monitor/api/runs").json()["runs"] if x["run"].endswith("/20261208_155920_ABCDEF"))
    assert r["people"] == ["Ann K", "guest"]
    (room / "results.jsonl").write_text("")  # no game ended: the last write says nothing about how long
    r = next(x for x in client.get("/monitor/api/runs").json()["runs"] if x["run"].endswith("/20261208_155920_ABCDEF"))
    assert (r["started"], r["seconds"]) == ("2026-12-08 15:59", None)
