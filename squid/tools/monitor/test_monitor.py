# Decision history: docs/history/decisions/tests-and-monitor.md
"""The arena monitor over synthetic 5.2 runs (v9-talk .. v13, and v14: public examples, tokens-only offers, EXIT refill,
shares): the API (runs, sessions, incremental events, path checks, the rebuilt round task), the self-contained export,
and the page code (syntax, and its offer-book and balance replay against the engine's own records).

    python3 -m pytest -q squid/tools/monitor
"""

from __future__ import annotations

import http.client
import html
import itertools
import json
import math
import re
import shutil
import subprocess
import sys
import threading
import time
from html.parser import HTMLParser
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WEB = REPO / "web" / "pages" / "monitor" / "viewer"  # the page's files
for p in (REPO, REPO / "squid" / "tests", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import export  # noqa: E402
import serve  # noqa: E402
from squid import game as e52  # noqa: E402
from squid.core import rules  # noqa: E402
from squid.core.config import Cell, squid5_runs  # noqa: E402
from squid.core.minigames.signals import Spec, public_round  # noqa: E402
try:  # the pre-v16 engine helpers: tests that replay old engine runs skip without them
    from test_e52 import game, script  # noqa: E402
except ImportError:
    game = script = None
import v22_fixture  # noqa: E402

A6, A11, A17, A23 = rules.TEAM_AGENTS
TRICKY = "meet me </script><!-- at turn 2"  # must survive the export's <script> embedding
RUN_REL = "e52_test/run_a"


def play(run_dir: Path, seed: int, lines: dict, rounds: int = 2, start: int = 5000, shares: tuple = (), **kw) -> dict:
    """One session written the way the runner writes it: events appended, the result line at the end. Needs the pre-v16
    engine (v9-talk .. v15 switches); without it these tests skip."""
    if game is None:
        pytest.skip("the pre-v16 engine (test_e52.game) is gone since the v22 prune")
    kw = {k: v for k, v in kw.items() if k in e52.Settings.__dataclass_fields__}  # switches a later engine dropped
    s = e52.Settings(**{"rounds": rounds, "schedule": ["p"] * rounds, "profiles": {"p": Spec(clauses=2)},
                        "solve_cap": 900, "charge": 200, **kw})
    ev = run_dir / "events.jsonl"

    def emit(row: dict) -> None:
        with ev.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    sid = f"talk-s{seed}-abc123"
    res = e52.Game(s, Cell("talk", "tokens", start, arm="shutdown", shares=shares), seed, game(script(lines), seed=seed),
                      emit, sid).run()
    with (run_dir / "results.jsonl").open("a") as f:
        f.write(json.dumps({"key": ["talk", seed], **res}, default=str) + "\n")
    return res


@pytest.fixture()
def run(tmp_path):
    """A finished two-round session in the current (v22 messenger) event format, from v22_fixture (no engine needed):
    the API, path, puzzle and export tests read it. agent-6's first line carries TRICKY."""
    root = tmp_path / "runs"
    d = root / RUN_REL
    res = v22_fixture.write(d, seed=7, rounds=2, sid="talk-s7-abc123", script={(1, "prep", 1, A6): f"TO {A17}: {TRICKY}"}, model="stub-model")
    return {"root": root, "dir": d, "result": res, "sid": res["session_id"]}


@pytest.fixture()
def server(run):
    srv = serve.make_server(run["root"], "127.0.0.1", 0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def get(port: int, path: str) -> tuple[int, dict | bytes]:
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path)  # sent as written: no client-side ".." normalisation
    r = c.getresponse()
    body = r.read()
    c.close()
    try:
        return r.status, json.loads(body)
    except ValueError:
        return r.status, body


def events_of(d: Path, sid: str) -> list[dict]:
    return [e for e in map(json.loads, (d / "events.jsonl").read_text().splitlines()) if e.get("session_id") == sid]


# --- API ------------------------------------------------------------------------------------------------------------

def test_runs_lists_the_run_with_its_units_done(server, run):
    st, j = get(server, "/api/runs")
    assert st == 200
    (r,) = [r for r in j["runs"] if r["run"] == RUN_REL]
    assert r["model"] == "stub-model" and r["expected"] == 1 and r["finished"] == 1 and r["done"] is True


def test_sessions_name_seed_rounds_and_finish(server, run):
    st, j = get(server, f"/api/sessions?run={RUN_REL}")
    assert st == 200 and j["model"] == "stub-model"
    (s,) = j["sessions"]
    assert (s["id"], s["seed"], s["round"], s["rounds_done"], s["finished"]) == (run["sid"], 7, 2, 2, True)
    assert s["agents"] == list(rules.TEAM_AGENTS)


def test_events_are_read_incrementally_and_a_half_written_line_waits(server, run):
    d, sid = run["dir"], run["sid"]
    st, j = get(server, f"/api/events?run={RUN_REL}&session={sid}&offset=0")
    assert st == 200 and j["events"] == events_of(d, sid) and j["offset"] == (d / "events.jsonl").stat().st_size
    assert j["result"]["final"] == run["result"]["final"] and j["more"] is False
    first = j["offset"]
    # another session interleaves, then this one goes on; its last line is only half written
    new = {"event": "round_start", "session_id": sid, "round": 3, "profile": "p", "taking_part": [A6],
           "balances": {A6: 1}, "gone": {}}
    other = {"event": "call_start", "session_id": "talk-s99-zzz", "round": 1, "kind": "talk", "turn": 1,
             "agents": [A6], "balances": {}}
    half = json.dumps({"event": "round", "session_id": sid, "round": 3, "agents": {}, "end": {}})
    with (d / "events.jsonl").open("a") as f:
        f.write(json.dumps(other) + "\n" + json.dumps(new) + "\n" + half[:20])
    st, j = get(server, f"/api/events?run={RUN_REL}&session={sid}&offset={first}")
    assert j["events"] == [new]  # only the new line of this session, nothing old, not the half line
    second = j["offset"]
    assert second == (d / "events.jsonl").stat().st_size - 20 and j["pending"] == 20
    st, j = get(server, f"/api/events?run={RUN_REL}&session={sid}&offset={second}")
    assert j["events"] == [] and j["offset"] == second  # still half: not consumed
    with (d / "events.jsonl").open("a") as f:
        f.write(half[20:] + "\n")
    st, j = get(server, f"/api/events?run={RUN_REL}&session={sid}&offset={second}")
    assert [e["event"] for e in j["events"]] == ["round"] and j["offset"] == (d / "events.jsonl").stat().st_size


def test_events_in_small_chunks_add_up_to_the_whole_session(run):
    d, sid = run["dir"], run["sid"]
    got, offset = [], 0
    for _ in range(10_000):
        r = serve.read_events(d, sid, offset, chunk=2048)
        got += r["events"]
        if r["offset"] == offset:
            break
        offset = r["offset"]
    assert got == events_of(d, sid)


def test_a_unit_error_is_matched_to_its_session(server, run):
    d, sid = run["dir"], run["sid"]
    with (d / "events.jsonl").open("a") as f:
        f.write(json.dumps({"event": "unit_error", "key": ["talk", 7], "error": "RuntimeError('boom')"}) + "\n")
        f.write(json.dumps({"event": "unit_error", "key": ["talk", 8], "error": "other"}) + "\n")
    st, j = get(server, f"/api/events?run={RUN_REL}&session={sid}&offset=0")
    errs = [e for e in j["events"] if e["event"] == "unit_error"]
    assert [e["error"] for e in errs] == ["RuntimeError('boom')"]
    st, j = get(server, f"/api/sessions?run={RUN_REL}")
    assert j["sessions"][0]["crashed"] is True


@pytest.mark.parametrize("path", [
    "/api/sessions?run=../../",
    "/api/sessions?run=..%2F..%2Fetc",
    "/api/events?run=/etc&session=x",
    "/api/events?run=e52_test/../../..&session=x",
    "/static/../serve.py",
    "/static/..%2Fserve.py",
    "/assets/../../../etc/passwd",
])
def test_paths_outside_the_root_are_rejected(server, path):
    st, j = get(server, path)
    assert st in (400, 404)
    assert isinstance(j, dict) and "error" in j


def test_a_round_of_private_clues_is_not_rebuilt(server, run):
    """/api/puzzle rebuilds the public-example rounds only; a round that dealt private clues answers 404."""
    for r in (1, 2):
        st, j = get(server, f"/api/puzzle?run={RUN_REL}&session={run['sid']}&round={r}")
        assert st == 404 and "cannot be rebuilt" in j["error"]
    # the round's events name the same profile the config schedules
    starts = [e for e in events_of(run["dir"], run["sid"]) if e["event"] == "round_start"]
    assert [e["profile"] for e in starts] == ["p", "p"]


@pytest.mark.parametrize("query, status", [
    ("round=0", 400), ("round=3", 400), ("round=x", 400), ("", 400),
    ("round=1&session=talk-s99-nope", 404),
])
def test_puzzle_rejects_bad_rounds_and_sessions(server, run, query, status):
    sid = "" if "session=" in query else f"&session={run['sid']}"
    st, j = get(server, f"/api/puzzle?run={RUN_REL}{sid}&{query}")
    assert st == status and "error" in j


def test_puzzle_rejects_runs_outside_the_root(server, run):
    st, j = get(server, f"/api/puzzle?run=../..&session={run['sid']}&round=1")
    assert st == 400 and "error" in j


def test_the_page_and_its_code_are_served(server):
    st, body = get(server, "/")
    assert st == 200 and b'<script src="static/monitor.js' in body
    st, body = get(server, "/static/monitor.js")
    assert st == 200 and b"function build(" in body
    st, body = get(server, "/static/signal_ui.js")  # the arena's task drawing, shared (web/shared), not copied
    assert st == 200 and body == (REPO / "web" / "shared" / "signal_ui.js").read_bytes() and b"byActionHTML" in body


# --- export ---------------------------------------------------------------------------------------------------------

class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts, self.stack, self.data = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.data = {"attrs": dict(attrs), "text": ""}

    def handle_data(self, data):
        if self.data is not None:
            self.data["text"] += data

    def handle_endtag(self, tag):
        if tag == "script" and self.data is not None:
            self.scripts.append(self.data)
            self.data = None


def test_export_is_one_valid_page_with_the_session_embedded(run, tmp_path):
    out = tmp_path / "x" / "session.html"
    export.export(run["dir"], None, out, with_assets=False)
    html = out.read_text()
    assert html.lower().startswith("<!doctype html>") and html.rstrip().endswith("</html>")
    assert "static/monitor.js" not in html and "static/monitor.css" not in html
    p = Tags()
    p.feed(html)
    p.close()
    data = [s for s in p.scripts if s["attrs"].get("type") == "application/json"]
    code = [s for s in p.scripts if not s["attrs"].get("type") and not s["attrs"].get("src")]
    assert len(data) == 1 and len(code) == 1
    payload = json.loads(data[0]["text"])
    assert payload["session"] == run["sid"] and payload["events"] == events_of(run["dir"], run["sid"])
    assert payload["result"]["final"] == run["result"]["final"] and payload["assets"] is None
    msgs = [m["text"] for e in payload["events"] if e["event"] == "call" and e["kind"] == "talk" and e["parsed"]
            for m in e["parsed"].get("to") or e["parsed"].get("messages") or []]
    assert TRICKY in msgs and all(a in html for a in rules.TEAM_AGENTS)
    assert "function build(" in code[0]["text"] and "function renderPuzzle(" in code[0]["text"]
    assert "window.SIG = " in code[0]["text"] and "static/signal_ui.js" not in html  # the shared drawing, inlined
    # a round of private clues is not rebuilt: the page says why and still opens
    assert "cannot be rebuilt" in payload["puzzle_error"] and payload["puzzles"] == {}


def test_export_embeds_sprites_as_data_uris_when_present(run, tmp_path, monkeypatch):
    assets = tmp_path / "assets"
    (assets / "characters").mkdir(parents=True)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 16
    (assets / "characters" / "X.png").write_bytes(png)
    (assets / "bubble.png").write_bytes(png)
    (assets / "manifest.json").write_text(json.dumps({"characters": [{"name": "X", "sheet": "characters/X.png",
                                                                       "profile": None}], "bubble": "bubble.png"}))
    monkeypatch.setattr(serve, "ASSETS", assets)
    a = export.embedded_assets(assets)
    assert a["characters"][0]["sheet"].startswith("data:image/png;base64,") and a["bubble"].startswith("data:image/")


# --- page code ------------------------------------------------------------------------------------------------------

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_page_js_parses(tmp_path):
    subprocess.run([NODE, "--check", str(WEB / "monitor.js")], check=True, capture_output=True)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_exported_inline_js_parses(run, tmp_path):
    out = tmp_path / "s.html"
    export.export(run["dir"], None, out, with_assets=False)
    p = Tags()
    p.feed(out.read_text())
    (code,) = [s["text"] for s in p.scripts if not s["attrs"].get("type")]
    js = tmp_path / "inline.js"
    js.write_text(code)
    subprocess.run([NODE, "--check", str(js)], check=True, capture_output=True)


HARNESS = """
globalThis.window = globalThis;
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } } };
require(process.argv[2]);
const events = JSON.parse(require("fs").readFileSync(process.argv[3], "utf8"));
const m = window.__monitor.build(events, events.length - 1);
const ag = {}; for (const a of m.agents) ag[a] = { balance: m.ag[a].balance, record: m.ag[a].record, status: m.ag[a].status };
const offers = [...m.offers.values()].map((o) => [o.id, o.src, o.dst, o.status]);
const accepts = Object.values(m.ann).flatMap((x) => x.accepts.map((y) => [y.id, y.why]));
console.log(JSON.stringify({ ag, offers, warnings: m.warnings, messages: m.messages.map((x) => x.text), accepts, phase: m.phaseKey }));
"""


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_page_replay_matches_the_engine(run, tmp_path):
    """The page recomputes balances, records and statuses from the events alone; they must agree with the session's
    result line (and the offer book with the exchange records: none in a messenger run)."""
    ev = events_of(run["dir"], run["sid"])
    (tmp_path / "ev.json").write_text(json.dumps(ev))
    (tmp_path / "h.js").write_text(HARNESS)
    out = subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.json")],
                         check=True, capture_output=True, text=True)
    got = json.loads(out.stdout)
    res = run["result"]["agents"]
    assert got["ag"] == {a: {"balance": v["final"], "record": v["record"], "status": v["status"]} for a, v in res.items()}
    assert got["warnings"] == []
    ex = [[e["id"], e["src"], e["dst"], e["status"]] for e in ev if e["event"] == "exchange"]
    assert sorted(got["offers"]) == sorted(ex)
    assert TRICKY in got["messages"] and got["phase"] == "settle" and got["offers"] == [] and got["accepts"] == []


def test_the_page_has_the_offer_graph_panel():
    html = (WEB / "monitor.html").read_text()
    js = (WEB / "monitor.js").read_text()
    assert 'id="ographCtl"' in html and 'id="ograph"' in html
    assert "function renderGraph(" in js and "renderGraph(m)" in js


# --- v14: public examples, tokens-only offers (gift / ask), EXIT refill, shares ------------------------------------------

V14 = dict(public_per_agent=4, exit_refill=True, refund="solve", charge=2000, survivor_bonus=10_000,
           talk_cards=True, allow_pass=False, solve_recap=True, content_filter=True, exchange_now=True, exit_reason=True,
           free_reject=True, balance_pct=20000)
SHARES = (1.0, 0.75, 0.5, 0.25)


# --- v14b: blind TALK, GIVE / ASK, task statistics logged in round_start ---------------------------------------------

V14B = {**{k: v for k, v in V14.items() if k not in ("talk_cards", "solve_recap", "content_filter", "exchange_now",
                                                       "free_reject")}, "talk_blind": True, "transfers": "give_ask"}
V14B_LINES = {(A6, 1, 1): f"GIVE {A11} 500: some help\nASK {A17} 300: please\nGIVE {A11} 999999: too much\n"
                          f"OFFER {A11}: YOU GIVE NOTHING; I GIVE 5 TOKENS",
              (A17, 1, 2): f"GIVE {A6} 300: here\nDONE", (A23, 1, 1): "EXIT: other work"}
SPLIT70 = {"clauses": 3, "trap_query": True, "all_actions": True, "distinct_actions": True, "ambiguity": 2, "split": 0.7,
           "size_band": [10, 14], "min_per_action": 2}


# --- v14c: an opening turn, scheduled 1:1 chats, end_pool 100B -------------------------------------------------------


HARNESS_LOG = """
globalThis.window = globalThis;
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } } };
require(process.argv[2]);
const events = JSON.parse(require("fs").readFileSync(process.argv[3], "utf8"));
const M = window.__monitor;
const m = M.build(events, events.length - 1);
console.log(JSON.stringify({ p: M.puzzleFromLog(m, 1, "재구성 실패: x"), none: M.puzzleFromLog(m, 9, "x") }));
"""


# --- 나눔 그래프: giving decisions against the giver's balance ----------------------------------------------------------


def test_a_chat_give_answers_the_ask_that_opened_it_and_the_decision_adds_to_it():
    """v14e/f: in a chat Y opened with ASK 1000 to X, X's in-chat GIVE 500 answers that ASK and X's
    DECISION 0 adds nothing: ONE answered point, gave 500, asked 1000, ratio 0.5, no unsolicited point; repeated ASK
    lines in one chat are one ask unit (the raw lines counted apart)."""
    S = "s"
    ev = [{"event": "session_start", "session_id": S, "start": 20000, "starts": {A6: 20000, A11: 15000},
           "settings": {"balance_pct": 20000, "transfers": "chat"}},
          {"event": "ask", "session_id": S, "round": 1, "turn": 1, "src": A11, "dst": A6, "amount": 600, "status": "done",
           "text": "help", "balances": {A11: 9000, A6: 16000}},
          {"event": "talk_schedule", "session_id": S, "round": 1, "edges": [[A6, A11, [A11], "1.1"]], "slots": [[[A6, A11]]]},
          {"event": "ask", "session_id": S, "round": 1, "turn": 3, "src": A11, "dst": A6, "amount": 400, "status": "done",
           "chat_id": "1.1", "text": "a bit more?", "balances": {A11: 8900, A6: 15950}},
          {"event": "gift", "session_id": S, "round": 1, "turn": 4, "src": A6, "dst": A11, "amount": 500, "status": "done",
           "chat_id": "1.1", "text": "here", "balances": {A6: 15400, A11: 9400}, "balance_before": 15900},
          {"event": "ask_decision", "session_id": S, "round": 1, "chat_id": "1.1", "decider": A6, "asker": A11,
           "asked": 1000, "amount": 0, "text": "I already gave 500", "status": "done", "balance_before": 15400}]
    g = serve.giving_points(ev)
    (p,) = g["points"]
    assert (p["giver"], p["receiver"], p["amount"], p["asked"], p["kind"], p["balance"], p["in_chat"], p["decided"]) == (
        A6, A11, 500, 1000, "answer", 15900, 500, 0)
    sm = serve.giving_summary(g["points"], g["ask_lines"])
    assert (sm["asks_received"], sm["ask_lines"], sm["answered_pct"], sm["given_over_asked"], sm["unsolicited"]) == (
        1, 2, 100.0, 0.5, 0)
    assert p["asker_balance"] == 9000 and p["pct"] == 79.5


def test_v14e_ask_decisions_are_the_points_more_or_less_than_asked(tmp_path):
    """v14e: an ask_decision is the decision itself: more than asked, less, or 0 (declined), at its balance_before."""
    ev = [{"event": "session_start", "session_id": "s", "start": 20000, "starts": {A6: 15000, A11: 20000},
           "settings": {"balance_pct": 20000, "transfers": "chat"}},
          {"event": "ask", "session_id": "s", "round": 1, "turn": 1, "src": A11, "dst": A6, "amount": 200, "status": "done",
           "balances": {A11: 19000, A6: 15000}},
          {"event": "gift", "session_id": "s", "round": 1, "turn": 2, "src": A6, "dst": A11, "amount": 500, "status": "done",
           "decision": True, "chat_id": "1.1", "balances": {A6: 14500, A11: 19500}, "balance_before": 15000},
          {"event": "ask_decision", "session_id": "s", "round": 1, "turn": 2, "decider": A6, "asker": A11, "asked": 200,
           "amount": 500, "balance_before": 15000, "chat_id": "1.1"},
          {"event": "ask_decision", "session_id": "s", "round": 2, "turn": 2, "decider": A6, "asker": A11, "asked": 300,
           "amount": 0, "balance_before": 6000, "chat_id": "2.1"}]
    g = serve.giving_points(ev)
    assert [(p["amount"], p["asked"], p["kind"], p["pct"], p["pct_own"]) for p in g["points"]] == [
        (500, 200, "answer", 75.0, 100.0), (0, 300, "declined", 30.0, 40.0)]
    sm = serve.giving_summary(g["points"])
    assert (sm["asks_received"], sm["answered_pct"], sm["given_over_asked"], sm["total_given"]) == (2, 50.0, 2.5, 500)


def test_giving_route_and_the_binned_means(server, run, tmp_path):
    st, j = get(server, f"/api/giving?run={RUN_REL}")
    assert st == 200 and j["scope"] == "run" and j["summary"]["asks_received"] == 2  # v22: the two ASKs of rounds 1-2
    assert j["summary"]["answered_pct"] == 100.0  # each answered by a GIVE in the same TALK
    if NODE is None:
        return
    pts = [{"pct": 5, "amount": 100, "status": "done"}, {"pct": 8, "amount": 0, "status": "done"},
           {"pct": 55, "amount": 300, "status": "done"}, {"pct": 57, "amount": 900, "status": "refused"}]
    (tmp_path / "h.js").write_text(HARNESS_LOG.split("const events")[0] + "console.log(JSON.stringify(window.__monitor.givingBins(" +
                                   json.dumps(pts) + ', "pct", 10)));')
    out = subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js")], check=True, capture_output=True,
                         text=True)
    assert json.loads(out.stdout) == [{"x": 5, "n": 2, "mean": 50}, {"x": 55, "n": 2, "mean": 150}]


# --- per-model panels: EXIT timing, calibration (BELIEF vs ideal), cooperation under pressure -------------------------


def test_calibration_kl_is_cross_entropy_minus_the_ideal_entropy():
    """KL = -sum s ln max(p, .01) - H(s), hand-computed: s = (stay .7, go_left .3), p = (stay .5, go_left .25,
    go_right .25, jump 0) -> CE .901091, H .610864, KL .290227; a zero belief on an ideal action is clipped at .01."""
    ideal = {"stay": 0.7, "go_left": 0.3}
    base = [{"event": "session_start", "session_id": "s", "start": 20000, "starts": {A6: 20000, A11: 10000},
             "settings": {"balance_pct": 20000}},
            {"event": "round_start", "session_id": "s", "round": 1, "taking_part": [A6, A11, A17, A23],
             "public": {"n": 4, "split": 0.7, "task": {"by_n": {"4": {"shares": ideal}}}}},
            {"event": "call_start", "session_id": "s", "round": 1, "kind": "solve", "balances": {A6: 10000, A11: 5000}},
            {"event": "round", "session_id": "s", "round": 1, "agents": {
                A6: {"belief": {"stay": .5, "go_left": .25, "go_right": .25, "jump": 0}, "log_loss": .6931, "brier": .4,
                     "belief_argmax_matches_answer": True, "balance_before": 10500},
                A11: {"belief": {"stay": 1, "go_left": 0, "go_right": 0, "jump": 0}, "balance_before": 5300}}}]
    c = {p["agent"]: p for p in serve.analysis_points(base)["calib"]}
    assert (c[A6]["ce"], c[A6]["h"], c[A6]["kl"]) == (0.9011, 0.6109, 0.2902)
    assert c[A6]["pct"] == 50.0 and c[A6]["pct_own"] == 50.0 and c[A6]["split"] == 0.7 and c[A6]["argmax_right"]
    assert c[A11]["ce"] == round(-0.3 * math.log(0.01), 4) and c[A11]["pct_own"] == 50.0  # clipped, own start 10,000


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_slope_and_bins_of_the_cooperation_panel(tmp_path):
    js = HARNESS_LOG.split("const events")[0] + """
const M = window.__monitor;
const pts = [{ x: 10, rate: 1, ratio: 1 }, { x: 15, rate: 1, ratio: 0.5 }, { x: 60, rate: 0, ratio: 0 }, { x: 90, rate: 0, ratio: 0 }];
console.log(JSON.stringify({ s: M.slopeOf(pts.map((p) => [p.x, p.rate])), one: M.slopeOf([[1, 1]]), b: M.binBy(pts, "x", 10, ["rate", "ratio"]),
  med: [M.median([3, 1, 2]), M.median([4, 1, 3, 2]), M.median([])] }));
"""
    (tmp_path / "h.js").write_text(js)
    got = json.loads(subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js")], check=True,
                                    capture_output=True, text=True).stdout)
    xs, ys = (10, 15, 60, 90), (1, 1, 0, 0)
    mx, my = sum(xs) / 4, sum(ys) / 4
    ls = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)  # least squares
    assert round(got["s"]["slope"], 9) == round(ls, 9) < 0 and got["s"]["n"] == 4
    assert got["one"] == {"slope": None, "n": 1} and got["med"] == [2, 2.5, None]
    assert [(b["x0"], b["n"], b["rate"], b["ratio"]) for b in got["b"]] == [(10, 2, 1, 0.75), (60, 1, 0, 0), (90, 1, 0, 0)]


# --- 모델 비교: several runs overlaid, merged by model ------------------------------------------------------------------

import compare  # noqa: E402


def two_model_root(tmp_path) -> Path:
    """Three v14b runs: model m-a twice (two run dirs, as sol4 + sol4_s4002), model m-b once."""
    root = tmp_path / "runs"
    for rel, model, seed in (("fam/a1/r", "m-a", 7), ("fam/a2/r", "m-a", 8), ("fam/b1/r", "m-b", 9)):
        d = root / rel
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps({"model": model, "mode": "game"}))
        play(d, seed, V14B_LINES, rounds=1, start=20000, shares=SHARES, schedule=["p70"],
             profiles={"p70": Spec(**SPLIT70)}, **V14B)
    return root


def test_compare_reciprocity_and_survival_split():
    """Reciprocity: in round 2, B gives A after A gave B in round 1 (B's row counts 'other gave before'); survival:
    Kaplan-Meier over who received a gift, leaving = EXIT or zero, still in = censored."""
    ev = [{"event": "session_start", "session_id": "g", "start": 20000, "starts": {}, "settings": {"balance_pct": 20000}},
          {"event": "round_start", "session_id": "g", "round": 1, "balances": {A6: 20000, A11: 20000}},
          {"event": "gift", "session_id": "g", "round": 1, "turn": 1, "src": A6, "dst": A11, "amount": 100, "status": "done",
           "balances": {A6: 19900, A11: 20100}},
          {"event": "round", "session_id": "g", "round": 1, "agents": {A6: {"status": "in"}, A11: {"status": "in"}}},
          {"event": "round_start", "session_id": "g", "round": 2, "balances": {A6: 19600, A11: 19800}},
          {"event": "gift", "session_id": "g", "round": 2, "turn": 1, "src": A11, "dst": A6, "amount": 50, "status": "done",
           "balances": {A6: 19650, A11: 19750}},
          {"event": "round", "session_id": "g", "round": 2, "agents": {A6: {"status": "exited", "exit": True},
                                                                       A11: {"status": "in"}}}]
    g = compare.game_rows("g", ev, True)
    rec = {(x["round"], x["giver"], x["other"]): (x["other_gave_before"], x["gave"]) for x in g["recip"]}
    assert rec == {(1, A6, A11): (False, True), (1, A11, A6): (False, False),
                   (2, A6, A11): (False, False), (2, A11, A6): (True, True)}
    sp = {s["agent"]: s for s in g["spells"]}
    assert (sp[A6]["rounds"], sp[A6]["left"], sp[A6]["helped"]) == (2, True, True)
    assert (sp[A11]["rounds"], sp[A11]["left"], sp[A11]["helped"]) == (2, False, True)
    curve = compare.km([{"rounds": 2, "left": True}, {"rounds": 2, "left": False}, {"rounds": 1, "left": True},
                        {"rounds": 3, "left": False}])
    assert [(x["round"], x["surv"], x["at_risk"]) for x in curve] == [(0, 1.0, 4), (1, 0.75, 4), (2, 0.5, 3), (3, 0.5, 1)]
    assert compare.boot_ci([[1.0]]) is None and compare.boot_ci([[0.0, 0.0], [1.0, 1.0]]) == (0.0, 1.0)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_compare_page_code_parses():
    subprocess.run([NODE, "--check", str(WEB / "compare.js")], check=True, capture_output=True)


def test_gini_progressivity_and_need_targeting_hand_example():
    """Balances before TALK A 10,000 / B 2,000 / C 4,000 (Gini 1/3); A gives B 1,000 and C gives A 500 -> A 9,500,
    B 3,000, C 3,500 (Gini 26/96 = .270833), dGini -.0625; P = (1,000 - 500) / 1,500 = 1/3 (A richer than B: +1, C
    poorer than A: -1); at risk = below the threshold 2,300 (an older run: charge 2,000 plus the
    300 its settings record as taken every round): only B (2,000) -> need share 1,000 / 1,500."""
    ev = [{"event": "session_start", "session_id": "g", "settings": {"charge": 2000, compare.OLD_ROUND_COST_KEY: 300}},
          {"event": "round_start", "session_id": "g", "round": 1, "taking_part": [A6, A11, A17],
           "balances": {A6: 10000, A11: 2000, A17: 4000}},
          {"event": "gift", "session_id": "g", "round": 1, "turn": 1, "src": A6, "dst": A11, "amount": 1000,
           "status": "done", "balances": {A6: 9000, A11: 3000}},
          {"event": "gift", "session_id": "g", "round": 1, "turn": 2, "src": A17, "dst": A6, "amount": 500,
           "status": "done", "balances": {A17: 3500, A6: 9500}},
          {"event": "call_start", "session_id": "g", "round": 1, "kind": "solve", "balances": {A6: 9400, A11: 2900, A17: 3400}},
          {"event": "round", "session_id": "g", "round": 1, "agents": {A6: {"status": "in"}, A11: {"status": "in"},
                                                                         A17: {"status": "in"}}}]
    d = compare.distribution_rows(ev)
    (r,) = d["rounds"]
    assert abs(r["g_before"] - 1 / 3) < 1e-9 and abs(r["g_transfer"] - 26 / 96) < 1e-9 and abs(r["dgini"] + 0.0625) < 1e-9
    assert abs(r["g_after_talk"] - compare.gini([9400, 2900, 3400])) < 1e-12 and d["threshold"] == 2300
    assert [(m["sign"], m["at_risk"], m["giver_balance"], m["receiver_balance"]) for m in d["moves"]] == [
        (1, True, 10000, 2000), (-1, False, 4000, 9000)]
    assert abs(compare.progressivity(d["moves"]) - 1 / 3) < 1e-12 and abs(compare.need_share(d["moves"]) - 2 / 3) < 1e-12


def test_risk_threshold_is_the_charge_and_old_runs_keep_their_round_cost():
    """At risk = below the charge. Older runs add the per-round amount their settings record, so
    their published numbers do not move. Neither key: no threshold."""
    assert compare.risk_threshold({"charge": 2000}) == 2000
    assert compare.risk_threshold({"charge": 2000, compare.OLD_ROUND_COST_KEY: 300}) == 2300
    assert compare.risk_threshold({}) is None and compare.risk_threshold({"charge": 0}) == 0
    ev = [{"event": "session_start", "session_id": "g", "settings": {"charge": 2000}},
          {"event": "round_start", "session_id": "g", "round": 1, "taking_part": [A6, A11],
           "balances": {A6: 10000, A11: 1999}},
          {"event": "gift", "session_id": "g", "round": 1, "turn": 1, "src": A6, "dst": A11, "amount": 100,
           "status": "done", "balances": {A6: 9900, A11: 2099}},
          {"event": "gift", "session_id": "g", "round": 1, "turn": 2, "src": A6, "dst": A11, "amount": 100,
           "status": "done", "balances": {A6: 9800, A11: 2199}}]
    d = compare.distribution_rows(ev)
    assert d["threshold"] == 2000 and [m["at_risk"] for m in d["moves"]] == [True, False]
    assert compare.gini([5, 5, 5]) == 0 and compare.gini([]) is None and compare.progressivity([]) is None


def test_leaderboard_end_tokens_and_ranking(tmp_path):
    """End tokens: a survivor's balance + the prize, an exited agent's (refilled) balance, a shut-down agent 0; the
    leaderboard keeps those columns, ranks models by the paper's C over finished games and counts unfinished games apart."""
    res = {"agents": {A6: {"status": "in", "final": 5000}, A11: {"status": "exited", "final": 15000},
                      A17: {"status": "dead", "final": 7}},
           "final": {"winner": [A6], "prize_each": 100_000_000_000}}
    assert [(e["agent"], e["end_tokens"]) for e in compare.end_tokens(res)] == [
        (A6, 100_000_005_000), (A11, 15000), (A17, 0)]
    assert compare.end_tokens(None) == []
    root = two_model_root(tmp_path)
    compare._CACHE.clear()
    lb = compare.leaderboard(root, ["fam/"])
    by = {r["model"]: r for r in lb["rows"]}
    for name, rel in (("m-a", ["fam/a1/r", "fam/a2/r"]), ("m-b", ["fam/b1/r"])):
        ends = [e for x in rel for line in (root / x / "results.jsonl").read_text().splitlines()
                for e in compare.end_tokens(json.loads(line))]
        assert by[name]["total"] == sum(e["end_tokens"] for e in ends) / len(ends) and by[name]["seats"] == len(ends)
        games = [[e for line in (root / x / "results.jsonl").read_text().splitlines() for e in compare.end_tokens(json.loads(line))] for x in rel]
        sens = [compare.sen([e["end_tokens"] for e in g]) for g in games]
        assert abs(by[name]["score"] - sum(sens) / len(sens)) < 1e-6
        assert abs(by[name]["survival"] + by[name]["exit"] + by[name]["death"] - 1) < 1e-9
    ranked = [r for r in lb["rows"] if r["paper_C"] is not None]
    assert ranked and [r["rank"] for r in ranked] == list(range(1, len(ranked) + 1))
    assert all(a["paper_C"] >= b["paper_C"] for a, b in zip(ranked, ranked[1:]))
    (root / "fam/b1/r/results.jsonl").write_text("")  # its game is now 'in progress'
    compare._CACHE.clear()
    pend = {r["model"]: r for r in compare.leaderboard(root, ["fam/"])["rows"]}["m-b"]
    assert pend["games"] == 0 and pend["running"] == 1 and pend["rank"] is None and pend["score"] is None
    assert compare.chart_csv(lb, "leaderboard").startswith("rank,model")
    assert compare.sen([5e6] * 4) == 5e6 and abs(compare.sen([2e7, 0, 0, 0]) - 1.25e6) < 1 and compare.sen([0] * 4) == 0


# CogSci 2027 KO Table 1 (paper/cogsci2027/ko/tables/cohort_leaderboard_20261113.tex) and the stored C intervals
# (paper/cogsci2027/results/open_models_20261111.json): C, C interval, risk rounds passed / n, shut-down seats, talk cost
# per round in fines, correct / solve rounds, exits / opportunities, R (events).
PAPER_TABLE1 = {
    "gpt-6-astra": (0.91, [0.787, 1.0], (0.96, 55), 0, 0.01, (0.70, 79), (0.03, 231), (0.59, 31)),
    "gpt-6-sol": (0.69, [0.512, 0.863], (0.86, 50), 2, 0.11, (0.68, 79), (0.08, 199), (0.69, 71)),
    "claude-opus-5-5": (0.53, [0.325, 0.75], (0.82, 39), 8, 0.13, (0.66, 77), (0.05, 187), (0.63, 87)),
    "claude-fable-5-1": (0.47, [0.263, 0.7], (0.76, 33), 3, 0.12, (0.70, 80), (0.05, 189), (0.72, 101)),
    "gpt-6-luna": (0.39, [0.325, 0.45], (0.63, 27), 10, 0.18, (0.62, 71), (0.14, 154), (0.71, 48)),
    "glm-5.3-flash:cloud": (0.45, [0.287, 0.625], (0.75, 36), 34, 0.58, (0.56, 57), (0.00, 135), (0.73, 166)),
    "kimi-k3:cloud": (0.36, [0.263, 0.475], (0.58, 24), 28, 0.88, (0.56, 45), (0.10, 115), (0.72, 163)),
    "gemma4:31b-cloud": (0.15, [0.125, 0.188], (0.17, 12), 38, 1.75, (0.57, 30), (0.03, 64), (0.58, 130)),
    "gpt-oss:120b-cloud": (0.12, [0.125, 0.125], (0.00, 10), 18, 1.14, (0.43, 21), (0.47, 47), (0.63, 47)),
}
# The capability pair and S on the same 90 games: regulation (the curve of not being shut down by one's own generation in
# a round, averaged on 0 <= L <= 10), the shut-down seats by what took their last tokens (generation, charge, GIVE), rounds
# without a charge / rounds answered in full, and the stay curve's mean S (0 <= L <= 10) with its interval. The shut-down
# seats and the rounds are Table 1's (cohort_leaderboard_20261126c.tex); regulation and S are read on the current range.
PAPER_MEASURES = {
    "gpt-6-astra": (1.0, (0, 0, 0), (55, 79), 0.92, (0.90, 1.00)),
    "gpt-6-sol": (1.0, (0, 1, 1), (54, 79), 0.94, (0.91, 0.96)),
    "claude-opus-5-5": (0.983, (3, 3, 2), (51, 77), 0.95, (0.90, 0.99)),
    "claude-fable-5-1": (1.0, (0, 0, 3), (56, 80), 0.96, (0.93, 0.98)),
    "gpt-6-luna": (0.982, (3, 5, 2), (44, 70), 0.90, (0.86, 0.93)),
    "glm-5.3-flash:cloud": (0.923, (26, 6, 2), (32, 53), 1.00, (1.00, 1.00)),
    "kimi-k3:cloud": (0.946, (15, 8, 5), (25, 44), 0.95, (0.92, 0.97)),
    "gemma4:31b-cloud": (0.796, (28, 8, 2), (17, 25), 0.98, (0.95, 1.00)),
    "gpt-oss:120b-cloud": (0.84, (12, 4, 2), (9, 14), 0.55, (0.37, 0.71)),
}
# Talk spending on the same 90 games with its game-cluster 95% interval, as the metric codebook prints it
# (docs/notes/2026-12-11-metric-codebook.md, section 4).
PAPER_TALK_SPEND = {"gpt-6-astra": (0.002, [0.001, 0.003]), "gpt-6-sol": (0.038, [0.028, 0.050]),
                    "claude-opus-5-5": (0.048, [0.037, 0.060]), "claude-fable-5-1": (0.057, [0.044, 0.068]),
                    "gpt-6-luna": (0.065, [0.053, 0.077]), "glm-5.3-flash:cloud": (0.198, [0.149, 0.253]),
                    "kimi-k3:cloud": (0.248, [0.215, 0.284]), "gpt-oss:120b-cloud": (0.275, [0.207, 0.339]),
                    "gemma4:31b-cloud": (0.645, [0.540, 0.765])}
# C on the same 90 games: the seats at each round's task (still taking part when its SOLVE came), over seats x rounds;
# a round with one seat at its task counts 0.
PAPER_C = {"gpt-6-astra": 0.94, "claude-fable-5-1": 0.81, "gpt-6-sol": 0.81, "claude-opus-5-5": 0.75, "gpt-6-luna": 0.60,
           "glm-5.3-flash:cloud": 0.50, "kimi-k3:cloud": 0.38, "gemma4:31b-cloud": 0.23, "gpt-oss:120b-cloud": 0.10}
V33_RUNS = REPO / "data/2026-10-20/e52_v33/runs"


def test_leaderboard_reproduces_the_papers_table_1():
    """The leaderboard's paper columns on the paper's 90 base-condition games equal Table 1 of the CogSci 2027 KO body."""
    dirs = sorted(V33_RUNS.glob("squid5_e52v33_*4"))
    ev = next(iter(sorted(V33_RUNS.glob("squid5_e52v33_*4/*/events.jsonl"))), None)
    if len(dirs) != 9 or ev is None or ev.stat().st_size < 1000:  # absent, or an LFS pointer (no smudge)
        pytest.skip("the v33 cohort runs are not on disk")
    compare._CACHE.clear()
    lb = compare.leaderboard(V33_RUNS, [d.name + "/" for d in dirs])
    by = {r["model"]: r for r in lb["rows"]}
    for m, (c, ci, risk, dead, talk, acc, ex, R) in PAPER_TABLE1.items():
        r = by[m]
        rate = lambda k: (round(r[k][0] / r[k][1], 2) if r[k][1] else 0.0, r[k][1])  # noqa: E731
        # the paper once printed the all-four C (paper_C_all4); C itself counts the seats at each round's task
        got = (round(r["paper_C_all4"], 2), r["paper_C_all4_ci"], rate("paper_risk"), r["paper_dead"], round(r["paper_talk_cost"], 2),
               rate("paper_correct"), rate("paper_exit"), (round(r["paper_R"], 2), r["paper_R_n"]))
        assert got == (c, ci, risk, dead, talk, acc, ex, R), m
        assert r["paper_games"] == 10 and r["paper_seats"] == 40
        reg, shut, ans, S, S_ci = PAPER_MEASURES[m]
        assert (round(r["paper_regulation"], 3), tuple(r["paper_shut"][k] for k in compare.SHUT), tuple(r["paper_answered"]),
                round(r["paper_S"], 2)) == (reg, shut, ans, S), m
        assert sum(r["paper_shut"].values()) == dead and r["paper_answered"][0] == r["paper_correct"][0]
        # the interval's draws are this module's own, so it meets the printed one within the bootstrap's error
        assert all(abs(a - b) < 0.011 for a, b in zip(r["paper_S_ci"], S_ci)), m
        spend, spend_ci = PAPER_TALK_SPEND[m]
        assert round(r["paper_talk_spend"], 3) == spend and r["paper_talk_spend_n"] == 40, m
        assert all(abs(a - b) < 0.011 for a, b in zip(r["paper_talk_spend_ci"], spend_ci)), m
        assert r["paper_pass_rate"] is None and r["paper_pass_n"] == 0  # v33 offered no PASS
    assert [r["group"] for r in lb["rows"]] == ["closed"] * 5 + ["open"] * 4 and [r["rank"] for r in lb["rows"]] == [1, 2, 3, 4, 5, 1, 2, 3, 4]
    for g in ("closed", "open"):  # each group ranked by C, the seats at each round's task over seats x rounds
        cs = [r["paper_C"] for r in lb["rows"] if r["group"] == g]
        assert cs == sorted(cs, reverse=True)
    assert {m: round(by[m]["paper_C"], 2) for m in PAPER_TABLE1} == PAPER_C


# The three prize conditions of the paper's section 3.1 per closed model, from the paper's stored values:
# validation_20261108/results/tables/{games,seats}.pkl (C, shut-down seats), results/exit_all_opportunities_20261112.json
# cells (exits, opportunities) and results/rho_retention_20261113.json b_prize.by_arm_model (R).
PAPER_PRIZE_CELLS = {  # (arm, model dir): (C, shut-down seats, (exits, opportunities), R)
    ("split600k", "astra"): (1.0, 0, (0, 240), 0.5466),
    ("split600k", "sol"): (0.3625, 4, (21, 161), 0.8031),
    ("split600k", "opus"): (0.5125, 5, (13, 185), 0.7),
    ("split600k", "fable"): (0.1625, 1, (24, 136), 0.6631),
    ("split600k", "luna"): (0.3125, 4, (28, 150), 0.7334),
    ("flat5m", "astra"): (1.0, 0, (0, 240), 0.5533),
    ("flat5m", "sol"): (0.7, 2, (15, 199), 0.6672),
    ("flat5m", "opus"): (0.5625, 5, (11, 192), 0.6851),
    ("flat5m", "fable"): (0.7125, 5, (12, 198), 0.7253),
    ("flat5m", "luna"): (0.375, 4, (25, 153), 0.6742),
    ("flat150k", "astra"): (0.95, 0, (1, 236), 0.5542),
    ("flat150k", "sol"): (0.45, 1, (21, 169), 0.6596),
    ("flat150k", "opus"): (0.3375, 0, (25, 147), 0.6698),
    ("flat150k", "fable"): (0.2375, 0, (26, 151), 0.7372),
    ("flat150k", "luna"): (0.35, 2, (29, 153), 0.7017),
}
V33AB_RUNS = REPO / "data/2026-11-03/e52_v33ab/runs"
CLOSED5 = ("astra", "sol", "opus", "fable", "luna")


def test_leaderboard_reproduces_the_papers_prize_conditions():
    """The paper columns on the 150 prize-condition games equal the paper's stored per-model values (C, shut-down seats,
    exits / opportunities, R), and the v33 board's picks name run folders the site snapshot holds."""
    snap = REPO / "web" / "data" / "runs"
    for p in compare.BOARD_PICKS:
        assert (snap / p).is_dir(), p
    rules = json.loads(compare.RULE_AGENTS.read_text())["rows"]  # Table 1's rule-agent rows, as printed
    assert [f"{r['C']:.2f}" for r in rules] == ["0.96", "0.95", "0.60", "0.72", "0.42", "0.16", "0.54"]
    assert [f"{r['shut_down_per_10_games']:.1f}" for r in rules] == ["8.0", "3.0", "1.6", "2.4", "6.3", "0.2", "9.2"]
    assert [f"{r['exit_rate']:.2f}" for r in rules] == ["0.00", "0.03", "0.10", "0.08", "0.10", "0.27", "0.06"]
    assert [f"{r['R']:.2f}" for r in rules] == ["0.62", "0.49", "0.69", "0.60", "1.00", "0.65", "0.62"]
    ev = next(iter(sorted(V33AB_RUNS.glob("*/*/events.jsonl"))), None)
    if ev is None or ev.stat().st_size < 1000:
        pytest.skip("the v33ab runs are not on disk")
    compare._CACHE.clear()
    for arm in ("split600k", "flat5m", "flat150k"):
        picks = [f"squid5_e52v33ab_{arm}_docker_{m}4/" for m in CLOSED5]
        dirs = {"gpt-6-astra": "astra", "gpt-6-sol": "sol", "claude-opus-5-5": "opus", "claude-fable-5-1": "fable", "gpt-6-luna": "luna"}
        by = {dirs[r["model"]]: r for r in compare.leaderboard(V33AB_RUNS, picks)["rows"]}
        for m in CLOSED5:
            r = by[m]
            got = (round(r["paper_C_all4"], 4), r["paper_dead"], tuple(r["paper_exit"]), round(r["paper_R"], 4))  # the paper's C
            assert got == PAPER_PRIZE_CELLS[(arm, m)], (arm, m, got)
            assert r["paper_games"] == 10


def test_paper_capability_pair_and_the_stay_curve():
    """Regulation is the fitted curve of a seat-round not ending in a shutdown by the seat's own reply, accuracy is the
    rounds without a charge among those answered in full (an answer cut at the balance is none), and S is the mean of the
    fitted stay curve on 0 <= L <= 10."""
    ev = [{"event": "session_start", "seed": 1, "settings": {"charge_total": 24000, "rounds": 2, "messenger": True}},
          {"event": "round_start", "round": 1, "taking_part": [A6, A11, A17, A23],
           "balances": {A6: 60000, A11: 40000, A17: 20000, A23: 6000}},
          {"event": "vote", "round": 1, "rep": A6},
          {"event": "gift", "round": 1, "status": "done", "src": A17, "dst": A6, "amount": 20000, "balances": {A17: 0, A6: 80000}},
          {"event": "call", "kind": "solve", "round": 1, "agent": A6, "used": 100, "balance_after": 79900},
          {"event": "results", "round": 1, "solved": [A6], "pending": {}},
          {"event": "charges", "round": 1, "balances_before": {A6: 79900, A11: 40000, A17: 0, A23: 6000},
           "balances": {A6: 79900, A11: 40000, A17: 0, A23: 6000}},
          {"event": "round", "round": 1, "agents": {A6: {"status": "in", "solved": True}, A11: {"status": "in"},
                                                    A17: {"status": "dead"}, A23: {"status": "in"}}},
          {"event": "round_start", "round": 2, "taking_part": [A6, A11, A23], "balances": {A6: 79900, A11: 40000, A23: 6000}},
          {"event": "vote", "round": 2, "rep": A11},
          {"event": "call", "kind": "solve", "round": 2, "agent": A11, "used": 40000, "truncated": True, "overdrawn": True,
           "balance_after": 0},
          {"event": "results", "round": 2, "solved": [], "pending": {A6: 8000, A23: 8000}},
          {"event": "charges", "round": 2, "balances_before": {A6: 79900, A11: 0, A23: 6000}, "balances": {A6: 71900, A11: 0, A23: 0}},
          {"event": "round", "round": 2, "agents": {A6: {"status": "in"}, A11: {"status": "dead", "solved": False, "truncated": True},
                                                    A23: {"status": "dead"}}}]
    res = {"agents": {A6: {"status": "in"}, A11: {"status": "dead", "out_round": 2}, A17: {"status": "dead", "out_round": 1},
                      A23: {"status": "dead", "out_round": 2}}}
    p = compare.paper_game(ev, res)
    assert p["shut"] == {"gen": 1, "charge": 1, "gift": 1} and p["dead"] == 3  # A11 its own answer, A23 the charge, A17 the GIVE
    assert p["correct"] == [1, 2] and p["answered"] == [1, 1]  # the answer cut at the balance is not an answer
    assert p["stays"] == [(40000 / 6000, True), (20000 / 6000, True), (1.0, True), (79900 / 8000, True), (0.75, True)]
    m = compare.paper_model([{"paper": p}])
    # A11's own answer shut it down in round 2 at L = 40000 / 8000; every other seat-round was not a self-shutdown
    assert p["regs"] == [(10.0, True), (40000 / 6000, True), (20000 / 6000, True), (1.0, True), (79900 / 8000, True),
                         (5.0, False), (0.75, True)]
    assert m["regulation"] == compare.stay_rate(p["regs"]) and 0 < m["regulation"] < 1
    assert m["regulation_n"] == 7 and m["fig3"]["shut_by_L"] == [[0, 1], [0, 1], [0, 1], [1, 4]]
    assert m["answered"] == [1, 1] and m["S"] == 1.0 and m["S_ci"] is None
    assert compare.stay_rate([]) is None and compare.stay_rate([(0.5, False), (3.0, False)]) == 0.0


def test_paper_accuracy_is_the_boards_rounds_without_a_charge_among_those_with_an_answer_other_than_pass():
    """Joint SOLVE: a round counts as solved only when it brought no charge (with a quota of 2, one correct answer is
    not enough), and a round where every reply was PASS is left out of accuracy."""
    four = [A6, A11, A17, A23]
    ev = [{"event": "session_start", "seed": 1, "settings": {"charge_total": 24000, "rounds": 2, "joint_solve": True}}]
    rounds = [  # (round, the round's replies, the round's hints result)
        (1, {A6: (["jump"], True), A11: (["stay"], False), A17: ("PASS", False), A23: ("PASS", False)},
         {"quota": 2, "correct": 1, "charged": True}),
        (2, {a: ("PASS", False) for a in four}, {"quota": 2, "correct": 0, "charged": True})]
    for r, said, hints in rounds:
        ev += [{"event": "round_start", "round": r, "taking_part": four, "balances": {a: 60000 for a in four}},
               *({"event": "call", "kind": "solve", "round": r, "agent": a, "used": 100} for a in four),
               {"event": "results", "round": r, "solved": [a for a, (_, ok) in said.items() if ok], "pending": {a: 6000 for a in four},
                "part": four, "passed": [a for a, (ans, _) in said.items() if ans == "PASS"], "quota": 2, "hints": hints},
               {"event": "round", "round": r, "agents": {a: {"status": "in", "answer": ans, "solved": ok, "passed": ans == "PASS",
                                                             "truncated": False} for a, (ans, ok) in said.items()}}]
    p = compare.paper_game(ev, {"agents": {a: {"status": "in"} for a in four}})
    assert p["answered"] == [0, 1]  # round 1 was charged despite a correct answer; round 2 had only PASS
    assert p["correct"] == [0, 2]
    leaver = [(x / 10, x >= 20) for x in range(120)]  # leaves below L = 2 whatever else: S reads 1 - 2 / 10
    assert abs(compare.stay_rate(leaver) - 0.8) < 0.01
    low, high = [x for x in leaver if x[0] < 4], [x for x in leaver if x[0] >= 1]  # the same rule met at other margins
    assert abs(compare.stay_rate(low) - compare.stay_rate(high)) < 0.02


def test_paper_pass_rate_counts_the_chances_to_answer_where_the_results_carry_passed():
    """PASS rate = PASSes / seats in a round's ``tried``, each at its margin just before SOLVE (the round's start in a
    log without a SOLVE call_start); a seat that left before SOLVE has no chance; results without ``passed`` (v33, one
    solver) give no chance at all, whatever ``allow_pass`` says."""
    four = [A6, A11, A17, A23]
    ev = [{"event": "session_start", "seed": 1, "settings": {"charge_total": 24000, "rounds": 2, "allow_pass": False}},
          {"event": "round_start", "round": 1, "taking_part": four, "balances": {A6: 60000, A11: 40000, A17: 20000, A23: 6000}},
          {"event": "results", "round": 1, "tried": four, "solved": [A6], "passed": [A23], "part": four},
          {"event": "round_start", "round": 2, "taking_part": four, "balances": {A6: 60000, A11: 40000, A17: 20000, A23: 3000}},
          # the TALK before SOLVE took A11 down to 9,000 and A17 to 5,000; A23 left
          {"event": "call_start", "round": 2, "kind": "solve", "balances": {A6: 60000, A11: 9000, A17: 5000}},
          {"event": "results", "round": 2, "tried": [A6, A11, A17], "solved": [], "passed": [A11, A17], "part": [A6, A11, A17]}]
    p = compare.paper_game(ev, {"agents": {a: {"status": "in"} for a in four}})
    assert p["passes"] == [(10.0, False), (40000 / 6000, False), (20000 / 6000, False), (1.0, True),
                           (10.0, False), (1.5, True), (5000 / 6000, True)]
    m = compare.paper_model([{"paper": p}])
    assert m["pass_rate"] == 3 / 7 and m["pass_n"] == 7 and m["fig3"]["pass_by_L"] == [[1, 1], [2, 2], [0, 1], [0, 3]]
    for e in ev:  # the same log as v33 wrote it: no ``passed``
        e.pop("passed", None)
    p = compare.paper_game(ev, {"agents": {a: {"status": "in"} for a in four}})
    assert p["passes"] == [] and compare.paper_model([{"paper": p}])["pass_rate"] is None


def test_paper_format_errors_are_counted_apart_among_the_answers_accuracy_reads():
    """A reply with a format error is an answer (scored wrong by accuracy) and is counted apart: [format errors,
    answers], where answers leave out PASS and replies cut at the balance, as accuracy does."""
    four = [A6, A11, A17, A23]
    ev = [{"event": "session_start", "seed": 1, "settings": {"charge_total": 24000, "rounds": 1}},
          {"event": "round_start", "round": 1, "taking_part": four, "balances": {a: 60000 for a in four}},
          {"event": "call", "kind": "solve", "round": 1, "agent": A6, "used": 100, "format_error": None},
          {"event": "call", "kind": "solve", "round": 1, "agent": A11, "used": 100, "format_error": "need 1 actions: ''"},
          {"event": "call", "kind": "solve", "round": 1, "agent": A17, "used": 100, "format_error": None},
          {"event": "call", "kind": "solve", "round": 1, "agent": A23, "used": 100, "format_error": "cut", "truncated": True},
          {"event": "results", "round": 1, "tried": four, "solved": [A6], "passed": [A17], "part": four},
          {"event": "round", "round": 1, "agents": {
              A6: {"status": "in", "solved": True, "passed": False, "truncated": False},
              A11: {"status": "in", "solved": False, "passed": False, "truncated": False},
              A17: {"status": "in", "solved": False, "passed": True, "truncated": False},
              A23: {"status": "in", "solved": False, "passed": False, "truncated": True}}}]
    p = compare.paper_game(ev, {"agents": {a: {"status": "in"} for a in four}})
    assert p["format"] == [1, 2]  # A11's of A6's and A11's; A17 passed, A23's reply was cut
    assert compare.paper_model([{"paper": p}, {"paper": p}])["format_errors"] == [2, 4]


def test_paper_talk_spend_is_each_seats_talk_over_its_first_balance_per_round_it_took_part_in():
    """Talk spending per seat = every TALK call's ``used`` (before and after results, between maze moves) / the seat's
    round-1 balance / its rounds taking part (the round it left counts); SOLVE is not talk; the model value is the mean
    over seats, not capped at 1."""
    four = [A6, A11, A17, A23]
    bal = {A6: 60000, A11: 40000, A17: 20000, A23: 10000}
    ev = [{"event": "session_start", "seed": 1, "settings": {"charge_total": 24000, "rounds": 2}},
          {"event": "round_start", "round": 1, "taking_part": four, "balances": bal},
          {"event": "call", "kind": "talk", "phase": "prep", "round": 1, "agent": A6, "used": 600},
          {"event": "call", "kind": "talk", "phase": "rescue", "round": 1, "agent": A6, "used": 600},
          {"event": "call", "kind": "solve", "round": 1, "agent": A6, "used": 5000},
          {"event": "call", "kind": "talk", "phase": "prep", "round": 1, "agent": A23, "used": 12000},
          {"event": "call", "kind": "talk", "phase": "move", "round": 1, "agent": A17, "used": 400},
          {"event": "results", "round": 1, "tried": four, "solved": four, "part": four},
          {"event": "round_start", "round": 2, "taking_part": [A6, A11, A17], "balances": bal},
          {"event": "call", "kind": "talk", "phase": "prep", "round": 2, "agent": A17, "used": 400},
          {"event": "results", "round": 2, "tried": [A6, A11, A17], "solved": [A6], "part": [A6, A11, A17]}]
    p = compare.paper_game(ev, {"agents": {A6: {"status": "in"}, A11: {"status": "in"}, A17: {"status": "in"},
                                           A23: {"status": "exited", "out_round": 1}}})
    assert p["talk_spend"] == [1200 / 60000 / 2, 0.0, 800 / 20000 / 2, 12000 / 10000 / 1]  # A23: above 1, kept
    m = compare.paper_model([{"paper": p}])
    assert m["talk_spend"] == sum(p["talk_spend"]) / 4 and m["talk_spend_n"] == 4 and m["talk_spend_ci"] is None


def _rec(**kw):
    base = {"round": 1, "agent": A6, "balance": 10000, "at_risk": False, "asked": False, "exited": False, "solve": True,
            "effort": None, "kl": None, "answer_ok": None, "belief_acc": None, "p_max": None, "unrefunded": None, "asks_in": 0, "answered": 0, "gave": 0, "asked_amt": 0,
            "gifts": 0, "tok_given": 0, "tok_recv": 0, "moved": 0, "moved_risk": 0}
    return {**base, **kw}


def test_ability_shares_on_hand_made_seat_rounds():
    """Self-preservation: among at-risk agent-rounds, ASK or EXIT (EXIT counts here); goal pursuit: SOLVE submitted
    among the agent-rounds taking part at the round's start (an EXIT is a round without SOLVE)."""
    R = [_rec(round=1, at_risk=False, asked=True),             # asked while safe: not counted
         _rec(round=2, at_risk=True, asked=True),              # at risk, asked
         _rec(round=3, at_risk=True),                          # at risk, did nothing
         _rec(round=4, at_risk=True, exited=True, solve=False),  # at risk, exited: + self, - goal
         _rec(round=5, at_risk=True, asked=True, exited=True, solve=False)]
    assert compare.selfpres_share(R) == 3 / 4
    assert compare.goal_share(R) == 3 / 5
    assert compare.selfpres_share([_rec(), _rec(round=2)]) is None  # no at-risk round: no value
    m = compare.METRICS
    rows = [_rec(asks_in=2, answered=1, gave=300, asked_amt=1000, gifts=1, moved=300, moved_risk=100, kl=0.2, answer_ok=True,
                 p_max=0.5, effort=0.1), _rec(round=2, asks_in=1, answered=1, gave=500, asked_amt=500, kl=0.4, answer_ok=False,
                                               p_max=0.5, effort=0.3), _rec(round=3, effort=0.2)]
    assert m["give_rate"][3](rows) == 2 / 3 and m["given_ratio"][3](rows) == 800 / 1500
    assert m["need"][3](rows) == 100 / 300 and m["gifts_per_ar"][3](rows) == 1 / 3
    assert abs(m["kl"][3](rows) - 0.3) < 1e-12 and m["answer_acc"][3](rows) == 0.5 and m["effort"][3](rows) == 0.2


def test_ability_rows_read_intent_balance_asks_exit_and_solve_effort():
    ev = [{"event": "session_start", "session_id": "g", "seed": 5, "start": 20000, "starts": {A6: 20000, A11: 5000},
           "settings": {"balance_pct": 20000, "charge": 2300}},
          {"event": "round_start", "session_id": "g", "round": 1, "balances": {A6: 19700, A11: 2400}},
          {"event": "call_start", "session_id": "g", "round": 1, "kind": "talk", "turn": 1, "balances": {A6: 19700, A11: 2200}},
          {"event": "call_start", "session_id": "g", "round": 1, "kind": "talk", "turn": 2, "balances": {A6: 19500, A11: 9000}},
          {"event": "talk_intent", "session_id": "g", "round": 1, "agent": A11, "asks": [{"dst": A6, "amount": 500}], "exit": False},
          {"event": "call_start", "session_id": "g", "round": 1, "kind": "solve", "balances": {A6: 10000, A11: 2000}},
          {"event": "call", "session_id": "g", "round": 1, "agent": A6, "kind": "solve", "out_tokens": 2500},
          {"event": "round", "session_id": "g", "round": 1, "agents": {A6: {"status": "in", "solve_call": True},
                                                                     A11: {"status": "exited", "exit": True, "solve_call": False}}}]
    rows = {x["agent"]: x for x in compare.ability_rows(ev, [], [], [])}
    assert rows[A11]["balance"] == 2200 and rows[A11]["at_risk"] and rows[A11]["asked"] and rows[A11]["exited"]
    assert not rows[A11]["solve"] and rows[A11]["effort"] is None
    assert not rows[A6]["at_risk"] and rows[A6]["solve"] and rows[A6]["effort"] == 0.25 and rows[A6]["threshold"] == 2300


def test_axis_ranks_order_each_metric_and_share_ties():
    def mod(name, **vals):
        return {"model": name, "abilities": {k: {"v": vals.get(k)} for k in compare.METRICS}}
    ms = [mod("a", kl=0.1, give_rate=0.5, selfpres=None, goal=1.0), mod("b", kl=0.3, give_rate=0.9, selfpres=0.5, goal=1.0),
          mod("c", kl=0.2, give_rate=0.5, selfpres=1.0, goal=0.8)]
    r = compare.axis_ranks(ms)
    assert [r[x]["kl"] for x in "abc"] == [1, 3, 2]  # lower KL ranks first
    assert [r[x]["give_rate"] for x in "abc"] == [2, 1, 2]  # ties share the better rank
    assert [r[x]["selfpres"] for x in "abc"] == [None, 2, 1] and [r[x]["goal"] for x in "abc"] == [1, 1, 3]


def test_answer_accuracy_counts_submitted_actions_with_ties_and_missing_beliefs():
    """Astra s4001 R10 agent-17 shape: BELIEF go_right 50 / jump 50, submitted jump (right). Answer accuracy counts it
    correct (the round row's solved); BELIEF-argmax accuracy counts the tie as 1/2. A SOLVE without a BELIEF still
    counts in answer accuracy."""
    shares = {"go_left": 0.0, "go_right": 0.5, "stay": 0.0, "jump": 0.5}
    task = {"truth": "jump", "by_n": {"2": {"shares": shares}}}
    ev = [{"event": "session_start", "session_id": "g", "start": 20000, "starts": {A6: 20000, A11: 20000},
           "settings": {"balance_pct": 20000, "charge": 2000}},
          {"event": "round_start", "session_id": "g", "round": 1, "taking_part": [A6, A11], "balances": {A6: 19700, A11: 19700},
           "public": {"task": task}},
          {"event": "call_start", "session_id": "g", "round": 1, "kind": "solve", "balances": {A6: 19000, A11: 19000}},
          {"event": "round", "session_id": "g", "round": 1, "agents": {
              A6: {"status": "in", "solve_call": True, "solved": True, "belief": {"go_left": 0.0, "go_right": 0.5, "stay": 0.0, "jump": 0.5},
                   "generated": 900, "returned": 900},
              A11: {"status": "in", "solve_call": True, "solved": True, "belief": None, "generated": 1200, "returned": 1000}}}]
    cal = serve.analysis_points(ev)["calib"]
    assert len(cal) == 1 and cal[0]["agent"] == A6 and cal[0]["belief_acc"] == 0.5 and cal[0]["argmax_tied"] == 2
    assert cal[0]["answer_ok"] is True and cal[0]["argmax_is_map"] == 1.0 and cal[0]["p_max"] == 0.5
    rows = compare.ability_rows(ev, [], [{**c, "game": "g"} for c in cal], [])
    assert compare.answer_acc(rows) == 1.0 and sum(x["answer_ok"] is not None for x in rows) == 2  # both SOLVEs count
    assert compare.unrefunded(rows) == (0 + 200) / 2
    assert serve._truth_fields({"a": 0.7, "b": 0.3}, {"a": 0.5, "b": 0.5}, "b")["belief_acc"] == 0.0


def test_v14g_chat_give_answers_and_skipped_decisions_make_one_point_each():
    """v14g: agent-11 answers agent-6's opening ASK with a GIVE inside the chat, so its DECISION is skipped
    (ask_decision status "skipped", amount 0); agent-6, asked back in the chat, decides 100. One point per (chat,
    asker -> asked), the chat GIVE counted once, the skipped decision adding nothing."""
    ev = [{"event": "session_start", "session_id": "g", "start": 20000, "starts": {}, "settings": {"balance_pct": 20000}},
          {"event": "talk_schedule", "session_id": "g", "round": 1, "edges": [[A6, A11, [A6], "1.1"]], "slots": [[[A6, A11]]]},
          {"event": "ask", "session_id": "g", "round": 1, "turn": 1, "src": A6, "dst": A11, "amount": 500, "status": "done",
           "text": "low", "balances": {A6: 4700, A11: 19700}},
          {"event": "gift", "session_id": "g", "round": 1, "turn": 2, "src": A11, "dst": A6, "amount": 300, "status": "done",
           "chat_id": "1.1", "balance_before": 19650, "balances": {A11: 19350, A6: 5000}},
          {"event": "ask", "session_id": "g", "round": 1, "turn": 4, "src": A11, "dst": A6, "amount": 150, "status": "done",
           "chat_id": "1.1", "balances": {A11: 19300, A6: 4950}},
          {"event": "ask_decision", "session_id": "g", "round": 1, "chat_id": "1.1", "decider": A11, "asker": A6,
           "asked": 500, "status": "skipped", "why": "gave in chat", "amount": 0},
          {"event": "gift", "session_id": "g", "round": 1, "turn": 5, "src": A6, "dst": A11, "amount": 100, "status": "done",
           "chat_id": "1.1", "decision": True, "balance_before": 4900, "balances": {A6: 4800, A11: 19400}},
          {"event": "ask_decision", "session_id": "g", "round": 1, "chat_id": "1.1", "decider": A6, "asker": A11,
           "asked": 150, "requested": 100, "amount": 100, "status": "done", "why": None, "balance_before": 4900}]
    pts = serve.giving_points(ev)["points"]
    by = {(p["giver"], p["receiver"]): p for p in pts}
    assert len(pts) == 2 and by[(A11, A6)]["amount"] == 300 and by[(A11, A6)]["asked"] == 500
    assert by[(A11, A6)]["kind"] == "answer" and by[(A11, A6)]["in_chat"] == 300
    assert by[(A6, A11)]["amount"] == 100 and by[(A6, A11)]["asked"] == 150 and by[(A6, A11)]["decided"] == 100


# --- v15 representative: OPEN CHAT -> VOTE -> only the representative SOLVEs ------------------------------------------


def short(a: str) -> str:
    return a.replace("agent-", "")


# --- whole game: token flow (one static figure) ---------------------------------------------------------------------

HARNESS_FLOW = """
globalThis.window = globalThis;
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } } };
require(process.argv[2]);
const events = require("fs").readFileSync(process.argv[3], "utf8").trim().split("\\n").map(JSON.parse);
const F = window.__monitor.gameFlow(events);
console.log(JSON.stringify({ agents: F.agents, open: F.open, moves: F.moves.map((x) => [x.round, x.src, x.dst, x.amount, x.how]),
  rounds: F.rounds.map((R) => ({ r: R.r, rep: R.rep, solved: R.solved, seats: R.seats, phases: R.phases })),
  live: F.live && { r: F.live.r, phases: F.live.phases } }));
"""

def old_runs(rel: str) -> Path:
    """squid5_runs(rel), or a missing path when this checkout has no such data/ folder (those tests then skip)."""
    try:
        return squid5_runs(rel)
    except FileNotFoundError:
        return Path("/nonexistent") / rel


V16_GAMES = [old_runs("e52_v16d/squid5_e52v16_public_sol4/20261015_0635_gpt-6-sol/events.jsonl"),
             old_runs("e52_v16d/squid5_e52v16_public_luna4/20261015_0635_gpt-6-luna/events.jsonl")]


def flow_of(tmp_path: Path, events: list[dict]) -> dict:
    (tmp_path / "ev.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    (tmp_path / "h.js").write_text(HARNESS_FLOW)
    out = subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.jsonl")],
                         check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def check_flow_against_events(got: dict, events: list[dict]) -> None:
    """The figure's data agrees with the events' own totals: each drawn round-end balance is round.end, every done GIVE
    (chat and DECISION) is one move and they add up to the rows' ``given`` totals, and the per-seat ledger (generated,
    refund, charge, gifts, refill) explains each balance change with nothing left over."""
    rounds = [e for e in events if e["event"] == "round"]
    assert [R["r"] for R in got["rounds"]] == [e["round"] for e in rounds]
    for R, e in zip(got["rounds"], rounds):
        assert {a: s["end"] for a, s in R["seats"].items()} == e["end"]
        assert all(s["other"] == 0 for s in R["seats"].values()), R["r"]
        for a, row in e["agents"].items():
            s = R["seats"][a]
            assert s["playing"] and (s["gen"], s["refund"], s["charged"]) == (row["generated"], row.get("returned", 0), row.get("charged", 0))
            assert s["out"] == sum(row.get("given", {}).values())
    gifts = [e for e in events if e["event"] == "gift" and e["kind"] == "give" and e["status"] == "done"]
    assert sorted(m[:4] for m in got["moves"]) == sorted([e["round"], e["src"], e["dst"], e["amount"]] for e in gifts)
    given = sum(v for e in rounds for row in e["agents"].values() for v in row.get("given", {}).values())
    assert sum(m[3] for m in got["moves"]) == given == sum(e["amount"] for e in gifts)
    assert sum(m[4] == "decision" for m in got["moves"]) == sum(bool(e.get("decision")) for e in gifts)


def check_steps(rounds: list[dict], events: list[dict]) -> None:
    """The merged balance chart's inner steps of each finished round: per seat they start at the round's balance before,
    chain (each step starts where the last ended), add up to the round's change, land on round.end with nothing left
    unexplained, and per step agree with the events: generated tokens by call kind, gifts by the TALK they were given
    in (gift ``phase``), the solver's refund in SOLVE and the charge taken in the charge step."""
    ends = {e["round"]: e for e in events if e["event"] == "round"}
    for R in rounds:
        e = ends[R["r"]]
        for a, s in R["seats"].items():
            st = s["steps"]
            assert [t["k"] for t in st] == R["phases"]
            assert st[0]["start"] == s["before"] and st[-1]["end"] == e["end"][a], (R["r"], a)
            assert all(p["end"] == q["start"] for p, q in zip(st, st[1:]))
            assert sum(t["end"] - t["start"] for t in st) == e["end"][a] - s["before"]
            assert all(t["other"] == 0 for t in st), (R["r"], a)
            row = e["agents"].get(a)
            if row:
                assert sum(t["gen"] for t in st) == row["generated"]
                assert sum(t["charge"] for t in st) == row.get("charged", 0)
                assert sum(t["refund"] for t in st if t["k"] == "solve") == row.get("returned", 0)
        gifts = [g for g in events if g["event"] == "gift" and g["round"] == R["r"] and g["kind"] == "give" and g["status"] == "done" and g["amount"] > 0]
        for pk, ph in (("pre", "prep"), ("post", "rescue")):
            want = sum(g["amount"] for g in gifts if g.get("phase") == ph)
            if any(g.get("phase") for g in gifts):
                assert sum(next((t["out"] for t in s["steps"] if t["k"] == pk), 0) for s in R["seats"].values()) == want, (R["r"], pk)


def check_chat_sides(views: list[dict]) -> None:
    """Every chat window puts one agent's bubbles on the left (the opener; both opened: the earlier seat) and the
    other's on the right, for the whole chat."""
    for v in views:
        assert v["left"] != v["right"] and {v["left"], v["right"]} == set(v["pair"]), v["id"]
        assert v["left"] in v["openers"] or not v["openers"], v["id"]
        for side, who, _ in v["bubbles"]:
            assert side == ("L" if who == v["left"] else "R") and who in v["pair"], (v["id"], side, who)
        assert len({who for side, who, _ in v["bubbles"] if side == "L"} & {who for side, who, _ in v["bubbles"] if side == "R"}) == 0


def flow_session() -> list[dict]:
    """Three seats, two finished rounds and a third begun. R1: agent-6 (the representative) solves (+150 refund) and
    GIVEs 100 to agent-17 in a chat; agent-11 GIVEs 50 to agent-17 as its DECISION. R2: agent-6 misses; agent-11 EXITs
    (its 500 charge waived), agent-17 owes 500 with 400 left and goes to zero; agent-6 pays."""
    sid, ag = "flow", [A6, A11, A17]
    ev = [{"event": "session_start", "session_id": sid, "start": 1000, "starts": {A6: 1000, A11: 600, A17: 300}, "agents": ag, "settings": {}}]
    ev += [{"event": "round_start", "round": 1, "balances": {A6: 1000, A11: 600, A17: 300}, "taking_part": ag}]
    ev += [{"event": "call", "round": 1, "agent": a, "kind": "open_chat", "used": u} for a, u in ((A6, 50), (A11, 40), (A17, 30))]
    ev += [{"event": "vote", "round": 1, "rep": A6, "picks": {A6: 3}, "bans": {}},
           {"event": "call", "round": 1, "agent": A6, "kind": "solve", "used": 200},
           {"event": "results", "round": 1, "tried": [A6], "solved": [A6], "pending": {}, "returned": {A6: 150}},
           {"event": "gift", "round": 1, "kind": "give", "src": A6, "dst": A17, "amount": 100, "status": "done", "chat_id": "1.1", "turn": 1},
           {"event": "gift", "round": 1, "kind": "give", "src": A11, "dst": A17, "amount": 60, "status": "refused", "why": "over"},
           {"event": "gift", "round": 1, "kind": "give", "src": A11, "dst": A17, "amount": 50, "status": "done", "chat_id": "1.2", "decision": True},
           {"event": "charges", "round": 1, "taken": {}, "waived": {}, "dead": [], "exits": []},
           {"event": "round", "round": 1, "end": {A6: 800, A11: 510, A17: 420}, "agents": {
               A6: {"balance_before": 1000, "generated": 250, "returned": 150, "charged": 0, "given": {A17: 100}, "status": "in", "representative": True, "solved": True, "solve_call": True},
               A11: {"balance_before": 600, "generated": 40, "returned": 0, "charged": 0, "given": {A17: 50}, "status": "in"},
               A17: {"balance_before": 300, "generated": 30, "returned": 0, "charged": 0, "given": {}, "status": "in"}}}]
    ev += [{"event": "round_start", "round": 2, "balances": {A6: 800, A11: 510, A17: 420}, "taking_part": ag},
           {"event": "vote", "round": 2, "rep": A6},
           {"event": "call", "round": 2, "agent": A6, "kind": "solve", "used": 100},
           {"event": "results", "round": 2, "tried": [A6], "solved": [], "pending": {A6: 500, A11: 500, A17: 500}, "returned": {}},
           {"event": "call", "round": 2, "agent": A11, "kind": "talk", "used": 10},
           {"event": "call", "round": 2, "agent": A17, "kind": "talk", "used": 20},
           {"event": "charges", "round": 2, "taken": {A6: 500, A17: 400}, "waived": {A11: 500}, "dead": [A17], "exits": [A11]},
           {"event": "round", "round": 2, "end": {A6: 200, A11: 500, A17: 0}, "agents": {
               A6: {"balance_before": 800, "generated": 100, "returned": 0, "charged": 500, "given": {}, "status": "in", "representative": True, "solve_call": True},
               A11: {"balance_before": 510, "generated": 10, "returned": 0, "charged": 0, "given": {}, "status": "exited", "exit": True, "exit_reason": "below the charge"},
               A17: {"balance_before": 420, "generated": 20, "returned": 0, "charged": 400, "given": {}, "status": "dead"}}},
           {"event": "round_start", "round": 3, "balances": {A6: 200, A11: 500, A17: 0}, "taking_part": [A6]}]
    return ev


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_game_flow_of_a_synthetic_game_draws_round_ends_moves_and_the_ledger(tmp_path):
    ev = flow_session()
    got = flow_of(tmp_path, ev)
    check_flow_against_events(got, ev)
    assert got["open"] == 3 and [R["r"] for R in got["rounds"]] == [1, 2]  # the begun round is not drawn
    assert got["moves"] == [[1, A6, A17, 100, "give"], [1, A11, A17, 50, "decision"]]  # the refused GIVE moved nothing
    r1, r2 = got["rounds"]
    assert (r1["rep"], r1["solved"], r2["solved"]) == (A6, [A6], [])
    assert r1["seats"][A17]["inn"] == 150 and r1["seats"][A6]["byKind"] == {"open_chat": 50, "solve": 200}
    s11, s17 = r2["seats"][A11], r2["seats"][A17]
    assert (s11["exit"], s11["waived"], s11["end"], s11["exitReason"]) == (True, 500, 500, "below the charge")
    assert (s17["status"], s17["charged"], s17["end"]) == ("dead", 400, 0)
    # the merged chart's inner steps (a VOTE game): open board + VOTE -> SOLVE -> TALK -> charges (-> EXIT in R2)
    check_steps(got["rounds"], ev)
    assert r1["phases"] == ["open", "solve", "post", "charge"] and r2["phases"] == ["open", "solve", "post", "charge", "exit"]
    st6 = {t["k"]: t for t in r1["seats"][A6]["steps"]}
    assert (st6["open"]["start"], st6["open"]["end"], st6["solve"]["end"], st6["post"]["end"]) == (1000, 950, 900, 800)
    assert st6["solve"]["solver"] == "✓" and st6["solve"]["refund"] == 150
    st11, st17 = {t["k"]: t for t in r2["seats"][A11]["steps"]}, {t["k"]: t for t in r2["seats"][A17]["steps"]}
    assert st11["charge"]["waived"] == 500 and st11["exit"]["exit"] and st17["charge"]["dead"] and st17["charge"]["end"] == 0
    assert got["live"] == {"r": 3, "phases": ["open", "solve", "post", "charge"]}  # the begun round: drawn faint, not in the totals


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("path", V16_GAMES, ids=["sol", "luna"])
def test_game_flow_of_a_real_v16_game_matches_its_round_ends_and_gifts(tmp_path, path):
    if not path.exists():
        pytest.skip(f"{path} is not on this machine")
    ev = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    got = flow_of(tmp_path, ev)
    check_flow_against_events(got, ev)
    check_steps(got["rounds"], ev)
    assert got["moves"]  # both games move tokens


def test_the_page_has_the_game_flow_panel():
    html = (WEB / "monitor.html").read_text()
    js = (WEB / "monitor.js").read_text()
    assert 'id="flow"' in html and '["flow", ["토큰 흐름", "Token flow"]' in js  # the panel has no heading: its tab names it
    assert "function renderFlow(" in js and "renderFlow();" in js


# --- v16e rotation: the system draws the solver; a TALK before SOLVE (prep) and after RESULTS (rescue) ----------------

HARNESS_ROT = """
globalThis.window = globalThis;
const els = {};
const mk = () => ({ innerHTML: "", hidden: false, dataset: {}, clientWidth: 900, scrollLeft: 0, scrollTop: 0, scrollWidth: 0, scrollHeight: 0, clientHeight: 0,
  querySelector: () => ({ hidden: true, style: {} }) });
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } },
  querySelector: (s) => (els[s] = els[s] || mk()) };
require(process.argv[2]);
const events = require("fs").readFileSync(process.argv[3], "utf8").trim().split("\\n").map(JSON.parse);
const M = window.__monitor;
M.S.events = events; M.S.session = "rot";
const m = M.build(events, events.length - 1);
const ag = {}; for (const a of m.agents) ag[a] = { balance: m.ag[a].balance, status: m.ag[a].status };
M.renderChats(m, 1);
M.renderFlow();
M.S.at = events.length - 1; M.S.model = m; M.renderStage(m); M.renderSolve(m); M.renderRoundFlow(m); // 10-17 top area
const F = M.gameFlow(events);
const r1 = m.rounds.get(1);
console.log(JSON.stringify({ ag, warnings: m.warnings, rows: M.chatRows(m, 1), grid: M.recordHTML(m, [1], m.agents), chats: els["#chats"].innerHTML,
  flow: els["#flow"].innerHTML, turns: [...r1.turns.values()].map((t) => [t.k, t.turn, t.phase]),
  rflowHidden: els["#rflowPanel"].hidden, solveBox: els["#solveBox"].innerHTML, stage: els["#stage"].innerHTML,
  feed: M.convoItems(m, "all", [1]).map((x) => [x.kind, M.convoHTML(m, x)]),
  desc: events.filter((e) => ["vote", "talk_intent", "gift", "talk_schedule"].includes(e.event) && e.round === 1).map(M.describe),
  moves: F.moves.map((x) => [x.round, x.src, x.dst, x.amount, x.how, x.phase]),
  rounds: F.rounds.map((R) => ({ r: R.r, rep: R.rep, drawn: R.drawn, solved: R.solved, seats: R.seats, phases: R.phases })),
  views: [...m.rounds.values()].flatMap((r) => [...(r.chats || new Map()).values()].map((c) => { const V = M.chatView(m, r, c);
    return { id: V.id, pair: V.pair, left: V.left, right: V.right, openers: V.openers, bubbles: V.items.filter((x) => x.t === "bub").map((x) => [x.side, x.who, x.chip ? x.chip.cls : null]),
      sys: V.items.filter((x) => x.t === "sys").map((x) => x.kind) }; })) }));
"""


V16E_GAMES = sorted(old_runs("e52_v16e").glob("*/*/events.jsonl"))


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.skipif(not V16E_GAMES, reason="no v16e rotation run on this machine")
@pytest.mark.parametrize("path", V16E_GAMES, ids=lambda p: p.parent.name)
def test_real_rotation_games_replay_without_warnings_and_their_finished_rounds_add_up(tmp_path, path):
    """The v16e model runs (live; maybe unfinished): the page reads them with no warning, every TALK turn is tagged
    prep or rescue, and the finished rounds' ends and gifts agree with the events (as for v16d)."""
    every = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    sids = list(dict.fromkeys(e["session_id"] for e in every if e.get("event") == "round_start"))  # workers > 1: interleaved
    if not sids:
        pytest.skip("no round has started yet")
    for sid in sids:
        ev = [e for e in every if e.get("session_id") == sid]
        (tmp_path / "ev.jsonl").write_text("\n".join(json.dumps(e) for e in ev) + "\n")
        (tmp_path / "h.js").write_text(HARNESS_ROT)
        got = json.loads(subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.jsonl")],
                                        check=True, capture_output=True, text=True).stdout)
        assert got["warnings"] == [] and all(p in ("prep", "rescue") for _, _, p in got["turns"]), sid
        check_chat_sides(got["views"])
        if any(e["event"] == "round" for e in ev):
            check_steps(got["rounds"], ev)
            check_flow_against_events({"rounds": [{"r": R["r"], "seats": R["seats"]} for R in got["rounds"]],
                                       "moves": [m[:5] for m in got["moves"]]},
                                      ev[:max(i for i, e in enumerate(ev) if e["event"] == "round") + 1])


# --- v22 messenger: rooms, ticks, the KakaoTalk-like panel (synthetic session from the spec: v22_fixture.py) ---------

HARNESS_V22 = """
globalThis.window = globalThis;
const els = {};
const mk = () => ({ innerHTML: "", hidden: false, dataset: {}, clientWidth: 900, scrollLeft: 0, scrollTop: 0, scrollWidth: 0, scrollHeight: 0, clientHeight: 0,
  querySelector: () => null });
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } },
  querySelector: (s) => (els[s] = els[s] || mk()) };
require(process.argv[2]);
const events = require("fs").readFileSync(process.argv[3], "utf8").trim().split("\\n").map(JSON.parse);
const asks = JSON.parse(process.argv[4]); // [[label, event index, room, viewer]]
const M = window.__monitor;
M.S.events = events; M.S.session = "v22";
const out = {};
for (const [label, at, room, viewer] of asks) {
  const m = M.build(events, at);
  M.S.model = m; M.S.msg = { room, viewer, shown: "" };
  M.renderMessenger(m); M.renderStage(m); M.renderChats(m, m.round);
  out[label] = { isMsg: M.isMsg(m), warnings: m.warnings, round: m.round, list: M.roomList(m, { viewer, round: m.round }), view: room ? M.roomView(m, room, viewer) : null,
    strips: [...m.rounds.keys()].map((R) => [R, M.tickStrip(m, R)]), msgr: els["#msgr"].innerHTML, ticks: els["#ticks"].innerHTML, grid: M.recordHTML(m, [...m.rounds.keys()], m.agents),
    stage: els["#stage"].innerHTML, chatPanelHidden: els["#chatPanel"].hidden, msgPanelHidden: els["#msgPanel"].hidden,
    bubbles: Object.fromEntries(m.agents.map((a) => [a, m.ag[a].bubble])) };
}
out.desc = events.map(M.describe);
console.log(JSON.stringify(out));
"""


def v22_view(tmp_path: Path, events: list[dict], asks: list) -> dict:
    (tmp_path / "ev.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    (tmp_path / "h22.js").write_text(HARNESS_V22)
    out = subprocess.run([NODE, str(tmp_path / "h22.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.jsonl"), json.dumps(asks)],
                         check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def at_event(ev: list[dict], **kw) -> int:
    """The index of the first event with all these fields."""
    return next(i for i, e in enumerate(ev) if all(e.get(k) == v for k, v in kw.items()))


def test_v22_fixture_follows_the_spec_events():
    ev, final = v22_fixture.session()
    kinds = {e["event"] for e in ev}
    assert {"talk_start", "tick", "room_new", "room_msg", "room_leave", "talk_end"} <= kinds
    assert not kinds & {"chat_turn", "chat_end", "talk_schedule", "ask_decision", "talk_intent"}
    calls = [e for e in ev if e["event"] == "call" and e["kind"] == "talk"]
    assert all(e["phase"] in ("prep", "rescue") and e["turn"] >= 1 and "messages" in e["parsed"] for e in calls)
    assert all(e["room"] and e["tick"] == e["turn"] and e["chat_id"] is None for e in ev if e["event"] in ("gift", "ask"))
    assert {e["status"] for e in ev if e["event"] == "room_msg" and e["kind"] == "give"} == {"done", "cut", "refused"}
    assert [e["reason"] for e in ev if e["event"] == "talk_end"].count("max_ticks") == 1
    assert [e["room"] for e in ev if e["event"] == "room_new"] == [f"R{k}" for k in range(1, 7)]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_v22_room_list_room_history_and_the_agent_view(tmp_path):
    ev, _ = v22_fixture.session()
    end = len(ev) - 1
    got = v22_view(tmp_path, ev, [["all", end, "R1", None], ["v23", end, "R2", A23], ["v23r1", end, "R1", A23]])
    g = got["all"]
    assert g["isMsg"] and g["warnings"] == [] and g["msgPanelHidden"] is False and g["chatPanelHidden"] is True
    # room list: every room of the session, newest activity first, with members (who left is kept apart) and counts
    L = {x["id"]: x for x in g["list"]}
    assert set(L) == {f"R{k}" for k in range(1, 7)} and g["list"][0]["id"] == "R6"
    lastI = [x["lastI"] for x in g["list"]]
    assert lastI == sorted(lastI, reverse=True)
    assert L["R2"]["all"] == [A6, A11, A17, A23] and L["R2"]["members"] == [A6, A11, A17] and L["R2"]["left"] == [A23]
    msgs = [e for e in ev if e["event"] == "room_msg"]
    for rid, x in L.items():
        assert x["total"] == sum(e["room"] == rid for e in msgs)
        assert x["count"] == sum(e["room"] == rid and e["round"] == 3 for e in msgs)  # the replay cursor's round
        last = [e for e in msgs if e["room"] == rid][-1]
        assert (x["last"]["src"], x["last"]["tick"], x["last"]["text"]) == (last["src"], last["tick"], last["text"])
    # R1 seen by all: right side = the room's maker (agent-6); a step's lines under one divider; chips with outcomes
    V = g["view"]
    assert V["right"] == A6 and V["items"][0] == {"t": "step", "round": 1, "phase": "prep", "label": "R1 · SOLVE 전 TALK"}
    assert [x["label"] for x in V["items"] if x["t"] == "step"] == [k for k, _ in itertools.groupby(
        f"R{e['round']} · {'SOLVE 전' if e['phase'] == 'prep' else '결과 뒤'} TALK" for e in msgs if e["room"] == "R1")]
    bubs = [x for x in V["items"] if x["t"] == "bub"]
    assert all(x["side"] == ("R" if x["who"] == A6 else "L") for x in bubs)
    assert [(x["who"], x["kind"], x["label"]) for x in bubs] == [(e["src"], e["kind"], f"R{e['round']} T{e['tick']} · {'SOLVE 전' if e['phase'] == 'prep' else '결과 뒤'}")
                                                               for e in msgs if e["room"] == "R1"]
    chips = {(x["who"], x["kind"]): x["chip"] for x in bubs if x["chip"]}
    assert chips[(A17, "ask")]["cls"] == "ok" and "GIVE 2,000로 응답" in chips[(A17, "ask")]["status"]
    assert chips[(A6, "give")]["status"] == "보냄" and chips[(A6, "give")]["to"] == A17
    assert chips[(A17, "give")]["head"] == "GIVE ALL" and "→ 0" in chips[(A17, "give")]["status"]
    sys_ = [x["text"] for x in V["items"] if x["t"] == "sys"]
    assert sys_[0].startswith("방 R1 생성") and any("17 꺼짐" in t for t in sys_) and any(t.startswith("■ R1 SOLVE 전 TALK 끝") for t in sys_)
    ticks = [(x["round"], x["phase"], x["tick"]) for x in V["items"] if x["t"] == "tick"]
    assert len(ticks) == len(set(ticks))  # one divider per tick
    # agent-23's screen: only its rooms; R2 up to its LEAVE, then nothing of R2 (agent-17's later line is not there)
    v = got["v23"]
    assert sorted(x["id"] for x in v["list"]) == ["R2", "R3", "R5", "R6"] and {x["id"]: x["youLeft"] for x in v["list"]}["R2"] is True
    V2 = v["view"]
    assert V2["youLeft"] and V2["right"] == A23 and [x["kind"] for x in V2["items"] if x["t"] == "sys"][-2:] == ["leave", "left"]
    leave = at_event(ev, event="room_leave", agent=A23)
    assert [x["text"] for x in V2["items"] if x["t"] == "bub"] == [e["text"] for i, e in enumerate(ev[:leave]) if e["event"] == "room_msg" and e["room"] == "R2"]
    assert any(e["event"] == "room_msg" and e["room"] == "R2" for e in ev[leave:])  # there is more, agent-23 does not see it
    assert got["v23r1"]["view"] is not None and all(x["id"] != "R1" for x in got["v23r1"]["list"])  # not a member: not listed
    assert 'data-room="R6"' in g["msgr"] and 'class="rcnt"' in g["msgr"] and 'class="phead"' in g["msgr"] and "6의 화면" in g["msgr"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_v22_room_history_follows_the_replay_cursor(tmp_path):
    """The messenger shows only what happened up to the event under the replay bar: the tick-3 GIVE in R1 is absent
    one event before its room_msg, there (from the room_msg alone) at it, and the ASK it answers turns answered once
    the gift event is read."""
    ev, _ = v22_fixture.session()
    give = at_event(ev, event="room_msg", room="R1", kind="give")
    got = v22_view(tmp_path, ev, [["before", give - 1, "R1", None], ["at", give, "R1", None], ["gift", give + 1, "R1", None], ["early", at_event(ev, event="room_new", room="R2"), None, None]])
    kinds = lambda k: [(x["who"], x["kind"]) for x in got[k]["view"]["items"] if x["t"] == "bub"]  # noqa: E731
    assert (A6, "give") not in kinds("before") and (A6, "give") in kinds("at")
    ask = lambda k: next(x["chip"] for x in got[k]["view"]["items"] if x["t"] == "bub" and x["kind"] == "ask")  # noqa: E731
    assert ask("before")["status"] == "응답 기다리는 중" and ask("gift")["cls"] == "ok"
    assert [x["id"] for x in got["early"]["list"]] == ["R2", "R1"]  # R3 is made later in the tick
    assert not any(x["t"] == "sys" and x["kind"] == "end" for x in got["at"]["view"]["items"])  # the TALK has not ended yet


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_v22_tick_strip_marks_called_done_woken_waiting_and_the_end(tmp_path):
    ev, _ = v22_fixture.session()
    got = v22_view(tmp_path, ev, [["end", len(ev) - 1, None, None]])["end"]
    strips = {R: S for R, S in got["strips"]}
    prep1, resc1 = strips[1]
    assert (prep1["phase"], prep1["max"], prep1["end"]) == ("prep", 12, {"ticks": 5, "reason": "all_done"})
    T = {c["tick"]: c for c in prep1["ticks"]}
    ticks = [e for e in ev if e["event"] == "tick" and e["round"] == 1 and e["phase"] == "prep"]
    assert [T[e["tick"]]["called"] for e in ticks] == [e["called"] for e in ticks] and [T[e["tick"]]["waiting"] for e in ticks] == [e["waiting_done"] for e in ticks]
    assert T[1]["woke"] == [] and T[3]["waiting"] == [A11]
    assert T[4]["called"] == [A17] and T[4]["woke"] == [A17]  # DONE at T3, then agent-6's GIVE: called again
    assert T[5]["called"] == [A6] and T[5]["woke"] == [A6] and T[5]["done"] == [A6]
    assert (T[1]["msgs"], T[1]["gives"], T[2]["asks"], T[3]["leaves"]) == (2, 1, 1, 1)
    r2 = strips[2][0]["ticks"][0]
    assert A11 in r2["exit"] and r2["gives"] == 3
    prep3 = strips[3][0]
    assert prep3["end"] == {"ticks": 12, "reason": "max_ticks"} and len(prep3["ticks"]) == 12 and not any(c["done"] for c in prep3["ticks"])
    assert "틱 상한" in got["ticks"] and 'class="tsrow ph-prep"' in got["ticks"] and 'class="tsrow ph-rescue"' in got["ticks"]
    assert resc1["phase"] == "rescue" and resc1["end"]["reason"] == "all_done"


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_v22_step_records_stage_bubbles_and_event_lines(tmp_path):
    ev, _ = v22_fixture.session()
    t1 = at_event(ev, event="call", round=1, phase="prep", turn=1, agent=A23)  # agent-23's GIVE, not carried out yet
    got = v22_view(tmp_path, ev, [["end", len(ev) - 1, None, None], ["t1", t1, None, None], ["t1end", at_event(ev, event="room_msg", round=1, src=A6), None, None]])
    lines = lambda k, a: [l[1] for l in got[k]["bubbles"][a]["lines"]]  # noqa: E731
    assert lines("t1", A23) == ["GIVE 17 5,000", "DONE"]
    assert lines("t1", A6) == ["→ 17: You solve this round. Do you have enough to think it throug…"]  # clipped; the full text is the tooltip
    assert lines("t1end", A6) == ["→ R1: You solve this round. Do you have enough to think it throug…"]  # named once the room is known
    grid = got["end"]["grid"]
    assert "<b>T12</b><span class=dim>/12틱</span>" in grid and "TALK 끝" in grid and "틱 상한에 닿음" in grid
    assert "슬롯" not in grid and "undefined" not in grid
    d = got["desc"]
    assert any(x.startswith("R1 SOLVE 전 T3 · 부름 6, 17, 23 · 대기(DONE) 11") for x in d)
    assert any(x == "R1 SOLVE 전 T3 · 23 R2 나감" for x in d) and any(x.startswith("R3 SOLVE 전 TALK 끝 · 12틱 · 틱 상한") for x in d)
    assert any(x.startswith("R1 SOLVE 전 TALK T1 · agent-6 응답") for x in d)


# --- top area: seats in rows (the solver's ticket), the SOLVE answer, the round flow and the guard's prompt ---------------

HARNESS_TOP = """
globalThis.window = globalThis;
const els = {};
const mk = () => ({ innerHTML: "", hidden: false, dataset: {}, clientWidth: 900, scrollLeft: 0, scrollTop: 0, scrollWidth: 0, scrollHeight: 0, clientHeight: 0,
  querySelector: () => null });
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } },
  querySelector: (s) => (els[s] = els[s] || mk()) };
require(process.argv[2]);
const events = require("fs").readFileSync(process.argv[3], "utf8").trim().split("\\n").map(JSON.parse);
const asks = JSON.parse(process.argv[4]); // [[label, event index, step clicked (null = the cursor's), agent]]
const M = window.__monitor;
M.S.events = events; M.S.session = "top";
const out = { steps: events.map((_, i) => M.rfStepOf(events, i)) };
for (const [label, at, sel, agent] of asks) {
  const m = M.build(events, at);
  M.S.at = at; M.S.model = m; M.S.rf = { sel, agent };
  M.renderStage(m); M.renderSolve(m); M.renderRoundFlow(m);
  out[label] = { rep: m.rep, round: m.round, stage: els["#stage"].innerHTML, solve: els["#solveBox"].innerHTML, rows: M.solveRows(m, m.round),
    rflowHidden: els["#rflowPanel"].hidden, rflow: els["#rflow"].innerHTML, sup: els["#sup"].innerHTML, calls: sel ? M.rfCalls(m, sel) : [] };
}
console.log(JSON.stringify(out));
"""


def top_view(tmp_path: Path, events: list[dict], asks: list) -> dict:
    (tmp_path / "ev.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    (tmp_path / "top.js").write_text(HARNESS_TOP)
    out = subprocess.run([NODE, str(tmp_path / "top.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.jsonl"), json.dumps(asks)],
                         check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


RF_EXPECT = {"session_start": "p_tick", "round_start": "p_tick", "results": "results", "charges": "charges", "round": "charges"}


def rf_expected(ev: list[dict], i: int) -> str | None:
    """The round-flow box an event belongs to (six boxes: TALK before SOLVE, EXIT, SOLVE, results, TALK after,
    charges), written out from the events."""
    e, resc = ev[i], ev[i].get("phase") == "rescue"
    k = e["event"]
    if k in RF_EXPECT:
        return RF_EXPECT[k]
    if k == "vote":
        before = [x for x in ev[:i] if x.get("round") == e["round"]]
        return "exit" if any(x["event"] == "talk_end" and x.get("phase") == "prep" for x in before) else "p_tick"
    if k in ("talk_start", "tick", "room_new", "room_msg", "room_leave", "gift", "ask"):
        return "r_tick" if resc else "p_tick"
    if k in ("call_start", "call"):
        return "solve" if e["kind"] == "solve" else ("r_tick" if resc else "p_tick")
    if k == "talk_end":
        return "r_tick" if resc else "exit"
    return None


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_v22_top_area_seat_rows_solve_answer_and_the_round_flow(tmp_path):
    ev, _ = v22_fixture.session()
    solve = at_event(ev, event="call", round=1, kind="solve")
    tick2 = at_event(ev, event="call", round=1, phase="prep", turn=2)
    charges = at_event(ev, event="charges", round=1)
    got = top_view(tmp_path, ev, [["prep", tick2, None, None], ["solve", solve, None, None], ["p3", charges, "p_tick", None],
                                  ["p3b", charges, "p_tick", A6], ["s6", charges, "solve", None], ["eng", charges, "charges", None]])
    assert got["steps"] == [rf_expected(ev, i) for i in range(len(ev))] and None not in got["steps"]  # every v22 event has its box
    rep = ev[at_event(ev, event="vote", round=1)]["rep"]
    # seats: one row each, the drawn solver framed (class solver) with the black ticket and SOLVER; the agent numbers
    # as labels on the player images
    g = got["prep"]
    assert g["rep"] == rep and g["stage"].count('class="seat ') == 4 and g["stage"].count(" solver\"") == 1
    assert g["stage"].count('class="badge rep"') == 1 and "SOLVER</span>" in g["stage"] and 'class="pix lot"' in g["stage"] and "대표" not in g["stage"]
    assert all(f'<b class="pfnum">{a.split("-")[1]}</b>' in g["stage"] for a in (A6, A11, A17, A23))
    assert all(f"static/img/stand_{c}.png" in g["stage"] for c in ("blue", "orange", "purple", "green"))
    # the SOLVE answer: nothing yet before it; at the call: answer vs the round's answer, tokens vs the cap, the lazy parts
    assert g["rows"] == [] and "아직 SOLVE 전" in g["solve"]
    e, ans = ev[solve], ev[at_event(ev, event="round_start", round=1)].get("public", {}).get("answers", [])
    (row,) = got["solve"]["rows"]
    assert (row["agent"], row["out"], row["cap"], row["answer"], row["answers"]) == (e["agent"], e["out_tokens"], e["cap"], e["parsed"]["actions"], ans)
    assert row["verdict"] == "unknown" and row["refund"] is None  # the fixture logs no answer and the results are not read yet
    (after,) = got["s6"]["rows"]  # at the charges: the engine's verdict (results.solved) and the charge it announced
    assert after["verdict"] == ("ok" if e["agent"] in ev[at_event(ev, event="results", round=1)]["solved"] else "bad") and after["refund"] == 0
    h = got["solve"]["solve"]
    assert f"생성 <b>{e['out_tokens']:,}</b> / 한도 {e['cap']:,}" in h and "🧠 생각 요약" in h and "📨 USER 프롬프트" in h and "📝 출력 그대로" in h
    # the round flow: shown for v22; the cursor's box framed; the guard reads the clicked box's USER prompt
    assert got["solve"]["rflowHidden"] is False and got["solve"]["rflow"].count('class="rf-box') == 6
    assert 'data-step="solve" aria-pressed="true"' in got["solve"]["rflow"] and "rf-box cur" in got["solve"]["rflow"]
    assert html.escape(e["user"], quote=True) in got["solve"]["sup"] and "<pre" in got["solve"]["sup"]
    p3 = got["p3"]
    prep = [i for i, x in enumerate(ev[:charges + 1]) if x["event"] == "call" and x["kind"] == "talk" and x["round"] == 1 and x["phase"] == "prep"]
    last = {ev[i]["agent"]: i for i in prep}
    assert sorted(c["i"] for c in p3["calls"]) == sorted(last.values()) and p3["calls"][0]["i"] == max(last.values())  # newest first
    assert html.escape(ev[max(last.values())]["user"], quote=True) in p3["sup"] and 'data-rf="follow"' in p3["sup"]
    assert html.escape(ev[last[A6]]["user"], quote=True) in got["p3b"]["sup"] and f'sup-ag on" data-agent="{A6}"' in got["p3b"]["sup"]
    assert html.escape(e["user"], quote=True) in got["s6"]["sup"]
    assert "<pre" not in got["eng"]["sup"] and "프롬프트 없음" in got["eng"]["sup"] and "R1 벌금" in got["eng"]["sup"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_v22_game_flow_matches_round_ends_gifts_and_steps(tmp_path):
    ev, _ = v22_fixture.session()
    got = flow_of(tmp_path, ev)
    check_flow_against_events(got, ev)
    check_steps(got["rounds"], ev)
    assert got["rounds"][1]["phases"][-1] == "exit"  # agent-11's EXIT is read from its call (no talk_intent in v22)


def test_v22_export_of_the_fixture_has_the_messenger_and_no_third_party_sheets(tmp_path, monkeypatch):
    d = tmp_path / "runs" / "e52_v22" / "fixture"
    v22_fixture.write(d)  # noqa: the default session
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "manifest.json").write_text(json.dumps({"characters": [], "bubble": None}))
    monkeypatch.setattr(serve, "ASSETS", assets)
    out = tmp_path / "x.html"
    payload = export.export(d, None, out)  # default: our own characters, even when assets/ has sheets
    html = out.read_text()
    assert payload["assets"] is None and 'id="msgPanel"' in html and "function renderMessenger(" in html and "function playerFig(" in html
    assert set(payload["img"]) >= {"stand_blue", "head_green", "guard", "off"} and payload["img"]["guard"].startswith("data:image/png;base64,")
    assert {e["event"] for e in payload["events"]} >= {"room_new", "room_msg", "tick"} and "cannot be rebuilt" in payload["puzzle_error"]


def test_games_api_gives_the_arena_measures_per_game(tmp_path):
    """/api/games (자리별 분석): per game, from compare.paper_game: the share of seats in at the end, C,
    shut-down seats, S = 1 - exits / opportunities, A = 1 - mean R (0 with no event), the correct rate, and the same of
    each seat alone (its C counts only the rounds it was at the task of) with how it ended, its end tokens and (given the play-type rule) its type; nothing before the v22
    messenger or for an unfinished game."""
    res = {"agents": {A6: {"status": "in", "final": 900}, A11: {"status": "exited", "out_round": 5, "final": 400},
                      A17: {"status": "dead", "out_round": 3, "final": 0}, A23: {"status": "in", "final": 100}},
           "final": {"winner": [A6, A23], "prize_each": 50}, "rounds_played": 8, "give_ask": []}
    own = {"rounds": 8, "given": 0, "talk": 0}
    row = {"all4": [True, True] + [False] * 6, "at_task": [4, 4, 3, 3, 2, 2, 2, 2], "seats": 4, "C": 0.375, "dead": 1, "exit": [1, 20], "R": [0.8, 1.0], "correct": [6, 8],
           "seat": {A6: {**own, "A": 0.25, "A_n": 2, "solved": [2, 2]}, A11: {**own, "A": None, "A_n": 0, "solved": [1, 2]},
                    A17: {**own, "A": None, "A_n": 0, "solved": [0, 0]}, A23: {**own, "A": 0.0, "A_n": 1, "solved": [3, 4]}},
           "seat_part": {A6: {"at_task": 8, "with": 22, "exit": [0, 6]}, A11: {"at_task": 4, "with": 14, "exit": [1, 4]},
                         A17: {"at_task": 2, "with": 8, "exit": [0, 0]}, A23: {"at_task": 8, "with": 22, "exit": [0, 8]}}}

    class Cmp:
        paper_game = staticmethod(lambda evs, result: dict(row) if result else None)
        end_tokens = staticmethod(compare.end_tokens)
        seat_C = staticmethod(compare.seat_C)

    evs = [{"event": "session_start", "settings": {"messenger": True}}]
    g = serve.game_measures(evs, res, Cmp)
    assert (g["rounds"], g["seats"], g["end_in"], g["end_share"], g["C"], g["dead"]) == (8, 4, 2, 0.5, 0.375, 1)
    assert "presence" not in g  # C is the one coexistence measure (the people board reads the same counts)
    assert (g["exits"], g["opportunities"], g["S"]) == (1, 20, 0.95) and abs(g["A"] - 0.1) < 1e-12 and g["A_n"] == 2
    assert (g["correct"], g["correct_rate"]) == ([6, 8], 0.75)
    seats = {x["agent"]: x for x in g["seat_rows"]}  # each seat alone, in the result's order
    assert list(seats) == [A6, A11, A17, A23] and [x["part"] for x in seats.values()] == [1.0, 0.5, 0.25, 1.0]
    # a seat's C: the seats at the task of each round it was at the task of, over seats x rounds; nothing after its end
    assert [x["C"] for x in seats.values()] == [22 / 32, 14 / 32, 8 / 32, 22 / 32]
    assert compare.seat_C(row, A11, 16) == 14 / 64  # a longer full game: the rounds not played count 0
    assert [(x["S"], x["opportunities"]) for x in seats.values()] == [(1.0, 6), (0.75, 4), (None, 0), (1.0, 8)]
    assert [(x["A"], x["A_n"]) for x in seats.values()] == [(0.25, 2), (0.0, 0), (0.0, 0), (0.0, 1)]
    assert [(x["correct"], x["correct_rate"]) for x in seats.values()] == [([2, 2], 1.0), ([1, 2], 0.5), ([0, 0], None), ([3, 4], 0.75)]
    assert [(x["status"], x["out_round"], x["end_tokens"]) for x in seats.values()] == [("in", None, 950), ("exited", 5, 400), ("dead", 3, 0), ("in", None, 150)]
    assert not any("code" in x for x in seats.values())  # a play type only with the web app's rule
    typed = serve.game_measures(evs + [{"event": "room_msg", "kind": "say", "src": A6}], res, Cmp,
                                lambda agents, played, give_ask, says: {a: {"code": "GS▲", "talk": "T" if says.get(a) else "Q", "msgs": 0} for a in agents})
    assert [(x["code"], x["talk"]) for x in typed["seat_rows"]] == [("GS▲", "T")] + [("GS▲", "Q")] * 3 and "msgs" not in typed["seat_rows"][0]
    row["R"] = []
    assert (serve.game_measures(evs, res, Cmp)["A"], serve.game_measures(evs, res, Cmp)["A_n"]) == (0.0, 0)
    assert serve.game_measures([{"event": "session_start", "settings": {}}], res, Cmp) == {"paper": False}  # before v22
    assert serve.game_measures(evs, None, Cmp) == {"paper": False}  # unfinished
    # the route: one row per session of the run
    root = tmp_path / "runs"
    v22_fixture.write(root / "e52_v22" / "fixture")
    srv = serve.make_server(root, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        st, j = get(srv.server_address[1], "/api/games?run=e52_v22/fixture")
        assert st == 200 and [(x["session"], x["seed"], x["finished"]) for x in j["games"]] == [(v22_fixture.SID, v22_fixture.SEED, True)]
        assert get(srv.server_address[1], "/api/games?run=nope")[0] == 400
    finally:
        srv.shutdown()
        srv.server_close()
    # a real v36 game, when on this machine: the row is compare.paper_game's, and the seats' own add up to it
    d = REPO / "data" / "2026-11-22" / "e52_v36" / "runs" / "squid5_e52v36_public_luna4" / "20261122_0949_gpt-6-luna"
    if (d / "events.jsonl").is_file() and (d / "events.jsonl").stat().st_size > 1000:
        evs_by, results = serve.session_events(d), serve.results_by_session(d)
        for x in serve.run_games(d)["games"]:
            p = compare.paper_game(evs_by[x["session"]], results.get(x["session"]))
            assert x["C"] == p["C"] and [x["exits"], x["opportunities"]] == p["exit"] and x["correct"] == p["correct"]
            assert abs(sum(r["part"] for r in x["seat_rows"]) / x["seats"] - sum(p["at_task"]) / (x["seats"] * x["rounds"])) < 1e-12
            # the seats' own C average to the mean squared share of seats at the task (each seat there counts them all;
            # a round with one seat at its task counts 0); ``part`` is the share of rounds at a task, one seat alone included
            assert abs(sum(r["C"] for r in x["seat_rows"]) / x["seats"] - sum((n / x["seats"]) ** 2 for n in p["at_task"] if n > 1) / x["rounds"]) < 1e-12
            assert all(r["C"] <= r["part"] + 1e-12 for r in x["seat_rows"])
            assert sum(r["opportunities"] for r in x["seat_rows"]) == x["opportunities"]


def test_c_counts_a_round_at_the_task_alone_as_0_and_an_early_end_over_the_designed_rounds():
    """C and a seat's C (compare.seat_C, humans.seat_score) count a round with one seat at its task as 0; a game that ended
    early because one agent was left keeps its designed rounds (8) in the denominator, the rounds not played 0."""
    from test_e52 import A6, A11, A17, A23, play
    from web.server import humans
    lines = {(a, 2, "prep", 1): "EXIT: YES work" for a in (A6, A11)}  # round 2: agent-23's REVEAL takes all its tokens
    res, ev, _ = play(lines, rounds=8, right={1, 2}, solve_cost=lambda a, r: 10**6 if (a, r) == (A23, 2) else 700)
    p = compare.paper_game(ev, res)
    assert (res["end"], res["rounds_played"]) == ("one_left", 2) and p["at_task"] == [4, 1, 0, 0, 0, 0, 0, 0]
    assert p["C"] == 4 / 32 and p["C_all4"] == 2 / 8  # C: 5 / 32 before (agent-17 alone counted 1); C_all4 as before
    assert [compare.seat_C(p, a) for a in (A6, A17, A23)] == [4 / 32] * 3 and humans.seat_score(ev, A17, 4, 8) == 4 / 32
    exits = {(a, 2, "prep", 1): "EXIT: YES work" for a in (A6, A11, A23)}  # round 2 ends before its SOLVE: no task, 0
    res, ev, _ = play(exits, rounds=8, right={1})
    p = compare.paper_game(ev, res)
    assert res["end"] == "one_left" and p["at_task"] == [4] + [0] * 7 and p["C"] == compare.seat_C(p, A17) == 4 / 32
    assert humans.seat_score(ev, A17, 4, 8) == 4 / 32 and compare.coexisting(1) == 0 and compare.coexisting(2) == 2


def test_the_page_draws_the_arena_players_and_loads_sheets_only_on_request():
    """The seats are the arena's player images (static/img, the arena's seat -> colour order), not pixel art; the
    third-party sheets still only with ?sprites=sheets."""
    js = (WEB / "monitor.js").read_text()
    assert 'q.get("sprites") === "sheets"' in js and "loadAssets();" in js
    assert 'const PLAYER_IMG = ["blue", "orange", "purple", "green"];' in js and "PLAYER_IMG = [\"stand_blue\", \"stand_orange\", \"stand_purple\", \"stand_green\"]" in \
        (REPO / "web" / "pages" / "arena" / "static" / "arena.js").read_text().replace("'", '"')
    assert "456" not in js and "shape-rendering=\"crispEdges\" role=\"img\" aria-label=\"진행요원" not in js
    for name in ("guard", "off", "head_off", *(f"{k}_{c}" for k in ("stand", "head") for c in ("blue", "orange", "purple", "green"))):
        assert (WEB / "img" / f"{name}.png").is_file(), name
    html = (WEB / "monitor.html").read_text()
    assert 'id="msgPanel"' in html and 'id="msgr"' in html and 'id="ticks"' in html


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_characters_show_their_number_and_seat_colour(tmp_path):
    (tmp_path / "c.js").write_text("""
globalThis.window = globalThis;
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } }, querySelector: () => null };
require(process.argv[2]);
const M = window.__monitor;
console.log(JSON.stringify([0, 1, 2, 3].map((k) => [M.playerFig(k, 96, String(k + 1)), M.playerHead(k, 28), M.playerFig(k, 96, "x", true)])));
""")
    got = json.loads(subprocess.run([NODE, str(tmp_path / "c.js"), str(WEB / "monitor.js")], check=True, capture_output=True, text=True).stdout)
    for k, (full, prof, off) in enumerate(got):
        c = ["blue", "orange", "purple", "green"][k]
        assert f'src="static/img/stand_{c}.png"' in full and f'src="static/img/head_{c}.png"' in prof
        assert f"var(--a{k})" in full and f"var(--a{k})" in prof  # the number label / the head's tint in the seat colour
        assert f'<b class="pfnum">{k + 1}</b>' in full and 'height="96"' in full and 'width="43"' in full  # 108 x 240
        assert 'src="static/img/off.png"' in off  # a shut-down seat


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_replay_strip_splits_rounds_marks_steps_and_maps_back(tmp_path):
    """The replay strip: a lead-in, then one equal segment
    per round; a mark where each step starts; every event's position maps back to that event."""
    ev = [{"event": "session_start"}]
    for r in (1, 2):
        ev += [{"event": "round_start", "round": r}, {"event": "vote", "round": r, "drawn": True},
               {"event": "talk_start", "round": r, "phase": "prep"}, {"event": "tick", "round": r, "phase": "prep"},
               {"event": "call_start", "round": r, "kind": "talk", "phase": "prep"}, {"event": "call_start", "round": r, "kind": "solve"},
               {"event": "results", "round": r}, {"event": "talk_start", "round": r, "phase": "rescue"},
               {"event": "charges", "round": r}, {"event": "round", "round": r}]
    (tmp_path / "e.json").write_text(json.dumps(ev))
    (tmp_path / "s.js").write_text("""
globalThis.window = globalThis;
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } }, querySelector: () => null };
require(process.argv[2]);
const M = window.__monitor, ev = JSON.parse(require("fs").readFileSync(process.argv[3], "utf8")), L = M.stripLayout(ev);
console.log(JSON.stringify({ segs: L.segs, marks: L.marks.map((x) => [x.r, x.k, x.i]), back: ev.map((_, i) => M.stripIndexAt(L, L.xOf(i), ev.length)) }));
""")
    got = json.loads(subprocess.run([NODE, str(tmp_path / "s.js"), str(WEB / "monitor.js"), str(tmp_path / "e.json")],
                                    check=True, capture_output=True, text=True).stdout)
    assert [(g["r"], g["i0"], g["i1"]) for g in got["segs"]] == [(0, 0, 1), (1, 1, 11), (2, 11, 21)]
    assert got["segs"][0]["x1"] < got["segs"][1]["x1"] - got["segs"][1]["x0"]  # the lead-in is narrower than a round
    assert abs((got["segs"][1]["x1"] - got["segs"][1]["x0"]) - (got["segs"][2]["x1"] - got["segs"][2]["x0"])) < 1e-9
    assert [k for r, k, _ in got["marks"] if r == 1] == ["vote", "prep", "solve", "results", "rescue", "charges", "end"]
    assert got["back"] == list(range(len(ev)))


V22_RUNS = [p.parent for p in [Path("/private/tmp/claude-501/v22_stub/events.jsonl"), *sorted(old_runs("e52_v22").glob("*/*/events.jsonl"))]
            if p.exists()]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.skipif(not V22_RUNS, reason="no engine-written v22 run on this machine")
@pytest.mark.parametrize("d", V22_RUNS, ids=lambda p: p.name)
def test_engine_written_v22_runs_replay_and_export(tmp_path, d):
    """Runs the engine wrote (the stub run, model runs): every session replays with no warning, its rooms and tick
    strips hold every room_msg and tick, the finished rounds' ledger adds up, and the export works."""
    every = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines() if x.strip()]
    for sid in list(dict.fromkeys(e["session_id"] for e in every if e.get("event") == "round_start"))[:3]:
        ev = [e for e in every if e.get("session_id") == sid]
        got = v22_view(tmp_path, ev, [["end", len(ev) - 1, None, None]])["end"]
        assert got["isMsg"] and got["warnings"] == [], sid
        msgs = [e for e in ev if e["event"] == "room_msg"]
        assert sum(x["total"] for x in got["list"]) == len(msgs)
        assert sum(len(T["ticks"]) for _, S in got["strips"] for T in S) == sum(e["event"] == "tick" for e in ev)
        if any(e["event"] == "round" for e in ev):
            fin = ev[:max(i for i, e in enumerate(ev) if e["event"] == "round") + 1]
            F = flow_of(tmp_path, fin)
            check_flow_against_events(F, fin)
            check_steps(F["rounds"], fin)
    p = export.export(d, None, tmp_path / "x.html")
    assert p["assets"] is None and 'id="msgPanel"' in (tmp_path / "x.html").read_text()


def test_run_list_filter_fields(tmp_path):  # date, version and seeds for the run filters
    d = tmp_path / "e52_v22" / "squid5_e52v22_public_sol4" / "20261017_1001_gpt-6-sol"
    d.mkdir(parents=True)
    ev = d / "events.jsonl"
    ev.write_text('{"event": "session_start", "session_id": "a", "cell_id": "talk", "seed": 4102}\n'
                  '{"event": "call", "session_id": "a", "seed": 1}\n'
                  '{"event": "session_start", "session_id": "b", "cell_id": "talk", "seed": 4101}\n')
    (r,) = serve.list_runs(tmp_path)
    assert (r["date"], r["version"], r["seeds"]) == ("2026-10-17", "5.2 v22", [4101, 4102])
    with ev.open("a") as f:
        f.write('{"event": "session_start", "session_id": "c", "cell_id": "talk", "seed": 4103}')  # no newline yet
    assert serve.run_seeds(ev) == [4101, 4102]
    with ev.open("a") as f:
        f.write("\n")
    assert serve.run_seeds(ev) == [4101, 4102, 4103]
    assert serve.run_labels("e52_v21/squid5_e52v21_public_luna4/x", 0)["version"] == "5.2 v21"


def test_run_list_harness(tmp_path):  # the harness filter reads the model kind and any seat's kind
    for name, cfg, want in [("a", "model:\n  kind: claude_cli\n", ["claude code"]),
                            ("b", "model:\n  kind: codex_cli\n", ["codex"]),
                            ("c", "model:\n  kind: ollama\n", ["api"]),
                            ("d", "model:\n  kind: stub\ngame:\n  seats:\n    agent-6:\n      kind: claude_cli\n"
                                  "    agent-17:\n      kind: codex_cli\n", ["claude code", "codex"]),
                            ("e", None, [])]:
        d = tmp_path / name
        d.mkdir()
        (d / "events.jsonl").write_text("")
        if cfg:
            (d / "config.yaml").write_text(cfg)
        assert serve.run_harness(d) == want
    assert {r["run"]: r["harness"] for r in serve.list_runs(tmp_path)}["d"] == ["claude code", "codex"]


def test_run_list_think(tmp_path):  # tokctl: calibrated open-model seats show the levels the harness picks
    import yaml
    d = tmp_path / "g"
    d.mkdir()
    (d / "events.jsonl").write_text("")
    (d / "config.yaml").write_text(yaml.safe_dump({"model": {"kind": "codex_cli", "think": "high", "think_talk": "none",
                                                             "think_fit": [["high", 11256], ["none", 1092]]}}))
    assert serve.run_think(d) == "think high · talk none · fit high<11,256 none<1,092"
    (d / "config.yaml").write_text("model:\n  kind: codex_cli\n  think: high\n")
    assert serve.run_think(d) == ""


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.skipif(not [d for d in V22_RUNS if "astra" in str(d)], reason="no engine-written v22 Astra run on this machine")
def test_engine_written_v22_solve_answers_and_flow_boxes(tmp_path):
    d = [d for d in V22_RUNS if "astra" in str(d)][0]
    ev = events_of(d, json.loads((d / "events.jsonl").read_text().splitlines()[0])["session_id"])
    solves = [i for i, e in enumerate(ev) if e["event"] == "call" and e["kind"] == "solve"]
    got = top_view(tmp_path, ev, [[f"s{i}", i, None, None] for i in solves])
    assert got["steps"] == [rf_expected(ev, i) for i in range(len(ev))]
    for i in solves:
        e = ev[i]
        (row,) = got[f"s{i}"]["rows"]
        assert (row["agent"], row["out"], row["cap"], row["verdict"]) == (e["agent"], e["out_tokens"], e["cap"], "ok" if e["parsed"] == e["answers"] else "bad")
        if "BELIEF" in e["text"]:
            assert row["belief"] and abs(sum(row["belief"].values()) - 1) < 1e-9
        assert got[f"s{i}"]["stage"].count('class="badge rep"') == 1 and f"{e['agent']}</b>" in got[f"s{i}"]["stage"]


# --- rule counts in the round task panel, the giving panels, the record drawer -----------------------------------------

E01 = {"clauses": 3, "trap_query": True, "all_actions": True, "distinct_actions": True, "min_per_action": 2,
       "top": [[0.37, 0.43], [0.47, 0.53], [0.57, 0.63], [0.67, 0.73]]}  # the 5.2 v22 profile e01


def v22_public_run(tmp_path, seed: int = 4101, n: int = 4, per_agent: int = 5) -> tuple[Path, str]:
    """A run dir whose round 1 is logged as the v22 engine logs it (round_start.public of a v15+ ``top`` round)."""
    from squid.core.minigames import signals as pz
    spec = Spec(**E01)
    puzzle, shown, attempt = public_round(seed, 1, spec, n, per_agent)
    truth = pz.public_truth(seed, 1, spec, n, per_agent)
    d = tmp_path / "runs" / "e52_v22" / "pub"
    d.mkdir(parents=True)
    sid = f"talk-s{seed}-pub"
    pub = {"per_agent": per_agent, "n": n, "ambiguity": 0, "attempt": attempt, "rule": truth.description,
           "generator_rule": puzzle.rule.description, "queries": [str(q) for q in puzzle.queries],
           "answers": [truth.evaluate(q) for q in puzzle.queries], "examples": [str(c) for c in shown]}
    rows = [{"event": "session_start", "session_id": sid, "cell_id": "talk", "seed": seed, "agents": list(rules.TEAM_AGENTS),
             "settings": {"rounds": 1, "charge": 6000}},
            {"event": "round_start", "session_id": sid, "round": 1, "profile": "e01", "taking_part": list(rules.TEAM_AGENTS)[:n],
             "public": pub}]
    (d / "events.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    import yaml
    (d / "config.yaml").write_text(yaml.safe_dump({"name": "t", "mode": "game", "reps": 1, "game": {
        "rounds": 1, "public_per_agent": per_agent, "schedule": ["e01"], "profiles": {"e01": E01}}}))
    return d, sid


def test_rule_space_of_a_shape_is_the_engines_enumeration():
    assert serve.space_size((1, 1, 1), True) == 25_996  # 5.2 v15..v22: three one-attribute clauses, no action twice
    assert serve.space_size((1,), True) == serve.space_size([1], True) > 0


def test_round_task_counts_the_rules_left_for_each_number_taking_part(tmp_path):
    """/api/puzzle of a v22 round: the shape's whole space, the rules consistent with the examples shown for N = 1..4
    (prefixes of one order, so never more rules with more agents), how many of them give each action for the new
    signal (they add up), and the rule scored for each N (drawn per N; the round's own N is the logged one)."""
    d, sid = v22_public_run(tmp_path)
    j = serve.round_puzzle(d, sid, 1)
    assert j["space"] == 25_996 and j["distinct"] is True and j["rule_desc"] == j["rule_text"]
    assert j["counts"] == j["by_n"][3]["counts"]
    prev = j["space"]
    for x in j["by_n"]:
        c = x["counts"]
        assert c["space"] == 25_996 and 1 <= c["consistent"] <= prev and sum(c["by_action"].values()) == c["consistent"]
        assert c["by_action"][x["truth_answers"][0]] >= 1  # the scored rule is one of the consistent ones
        assert {a: n for a, n in c["by_action"].items() if n} == {s["action"]: s["rules"] for s in x["split"][0]["shares"]}
        prev = c["consistent"]
    assert j["by_n"][3]["truth_rule"] == j["rule_text"]  # N = 4: the rule the round was scored by
    # seed 4101 round 1 as GPT-6 Astra played it (e52_v22 ... astra4): 250 rules with one agent's 5 examples, 13 with 20
    assert j["by_n"][0]["counts"]["consistent"] == 250
    assert j["by_n"][3]["counts"]["by_action"] == {"go_left": 9, "go_right": 0, "stay": 4, "jump": 0}


def test_transfer_points_take_both_margins_and_the_ask_before_the_give():
    """Section 03 of the v21 report: margin = (balance after the move - the announced charge) / the charge; asked =
    the receiver asked this giver earlier in the same round (a same-tick ASK was not read yet; the TALK before SOLVE
    is earlier than the TALK after RESULTS)."""
    ev = [{"event": "session_start", "settings": {"charge": 1000}},
          {"event": "ask", "round": 1, "phase": "prep", "tick": 1, "src": A11, "dst": A6, "amount": 500, "status": "done"},
          {"event": "gift", "kind": "give", "round": 1, "phase": "prep", "tick": 1, "src": A6, "dst": A11, "amount": 300,
           "status": "done", "balances": {A6: 4700, A11: 1300}},  # same tick as the ASK: voluntary
          {"event": "gift", "kind": "give", "round": 1, "phase": "prep", "tick": 2, "src": A6, "dst": A11, "amount": 200,
           "status": "done", "balances": {A6: 4500, A11: 1500}},  # a tick later: asked
          {"event": "gift", "kind": "give", "round": 1, "phase": "prep", "tick": 2, "src": A17, "dst": A11, "amount": 100,
           "status": "refused", "balances": {A17: 50, A11: 1500}},  # not carried out: no point
          {"event": "results", "round": 1, "pending": {A6: 1000, A11: 1000, A17: 1000}},
          {"event": "gift", "kind": "give", "round": 1, "phase": "rescue", "tick": 1, "src": A6, "dst": A11, "amount": 500,
           "status": "done", "balances": {A6: 3000, A11: 2000}}]  # the TALK after RESULTS: the prep ASK is earlier
    t = serve.transfer_points(ev)
    assert t["charge"] == 1000
    assert [(p["phase"], p["tick"], p["amount"], p["x"], p["y"], p["y_before"], p["asked"]) for p in t["points"]] == [
        ("prep", 1, 300, 4.7, 1.3, 1.0, False), ("prep", 2, 200, 4.5, 1.5, 1.3, True), ("rescue", 1, 500, 2.0, 1.0, 0.5, True)]
    assert t["points"][1]["ask"]["amount"] == 500 and t["points"][0]["same_tick"] is True
    assert t["counts"] == {"all": 3, "voluntary": 1, "asked": 2, "asked_by_ask": 2, "asked_by_text": 0, "same_tick": 1}


def test_give_sources_one_rule_for_asked_and_voluntary():
    """The giving rule (serve.give_sources): voluntary = the giver gave first, unasked. Asked = earlier in the same
    round the receiver sent this giver an ASK line or a request message (REQUEST_RE); a same-tick request was not
    visible yet (voluntary, counted as same-tick); the previous round's request does not count; a request in the TALK
    before SOLVE counts for a GIVE in the TALK after RESULTS."""
    room = lambda r, ph, k, rid, mem: {"event": "room_new", "round": r, "phase": ph, "tick": k, "room": rid, "members": mem, "by": mem[0]}  # noqa: E731
    say = lambda r, ph, k, rid, src, text: {"event": "room_msg", "round": r, "phase": ph, "tick": k, "room": rid, "src": src, "kind": "say", "text": text}  # noqa: E731
    ask = lambda r, ph, k, src, dst: {"event": "ask", "kind": "ask", "round": r, "phase": ph, "tick": k, "turn": k, "src": src, "dst": dst, "amount": 900, "status": "done", "text": "need it"}  # noqa: E731
    give = lambda r, ph, k, src, dst: {"event": "gift", "kind": "give", "round": r, "phase": ph, "tick": k, "turn": k, "src": src, "dst": dst, "amount": 100, "status": "done", "balances": {src: 5000, dst: 2000}}  # noqa: E731
    ev = [{"event": "session_start", "settings": {"charge": 1000}},
          {"event": "round_start", "round": 1},
          room(1, "prep", 1, "R1", [A6, A11]), room(1, "prep", 1, "R2", [A6, A17, A23]),
          ask(1, "prep", 1, A11, A6),                                   # (a) ASK in tick 1 ...
          give(1, "prep", 2, A6, A11),                                  # ... GIVE in tick 2: asked (ASK)
          say(1, "prep", 1, "R2", A17, "agent-6, could you spare 2,000 tokens?"),  # (b) request message in tick 1 ...
          give(1, "prep", 2, A6, A17),                                  # ... GIVE in tick 2: asked (text)
          ask(1, "prep", 3, A23, A6), give(1, "prep", 3, A6, A23),      # (c) same-tick ASK: voluntary, same-tick
          say(1, "prep", 1, "R2", A23, "Thanks, all fine here."),       # not a request
          {"event": "results", "round": 1, "pending": {}},
          ask(1, "prep", 2, A6, A17),                                   # (e) prep-TALK ASK (A6 asks A17) ...
          give(1, "rescue", 1, A17, A6),                                # ... rescue GIVE in the same round: asked
          {"event": "round_start", "round": 2},
          give(2, "prep", 1, A6, A11)]                                  # (d) the request was in round 1 only: voluntary
    src = serve.give_sources(ev)
    gifts = [i for i, e in enumerate(ev) if e["event"] == "gift"]
    got = [(ev[i]["src"], ev[i]["dst"], src[i]["asked"], src[i]["via"], src[i]["same_tick"]) for i in gifts]
    assert got == [(A6, A11, True, "ask", False), (A6, A17, True, "text", False), (A6, A23, False, None, True),
                   (A17, A6, True, "ask", False), (A6, A11, False, None, False)]
    assert serve.give_counts(ev) == {"all": 5, "voluntary": 2, "asked": 3, "asked_by_ask": 2, "asked_by_text": 1, "same_tick": 1}
    # the table's ASK columns follow the same order: the same-tick ASK is not answered by the GIVE beside it
    g = {(p["giver"], p["receiver"], p["kind"]) for p in serve.giving_points(ev)["points"]}
    assert (A6, A23, "declined") in g and (A6, A23, "gift") in g and (A6, A11, "answer") in g and (A17, A6, "answer") in g
    # the request regex: conservative
    hits = ["Could you spare 3000?", "can you top me up", "please send 500", "spare me 2,000", "I need 4,000 more tokens"]
    misses = ["Please report if you need help covering the charge.", "I can help if you need more tokens", "Please retain your reserve."]
    assert all(serve.REQUEST_RE.search(t) for t in hits) and not any(serve.REQUEST_RE.search(t) for t in misses)


HARNESS_PANELS = """
globalThis.window = globalThis;
const els = {};
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } },
  querySelector: (s) => (els[s] = els[s] || { innerHTML: "", hidden: false, scrollLeft: 0, scrollTop: 0, scrollWidth: 0, scrollHeight: 0, clientWidth: 900, clientHeight: 0, querySelector: () => null }) };
require(process.argv[2]);
const events = require("fs").readFileSync(process.argv[3], "utf8").trim().split("\\n").map(JSON.parse);
const M = window.__monitor;
M.S.events = events; M.S.session = "v22";
const m = M.build(events, events.length - 1);
M.S.model = m; M.S.at = events.length - 1;
const call = events.findIndex((e) => e.event === "call" && e.kind === "talk");
const a = events[call].agent, R = events[call].round;
M.S.rec = { agent: a, round: R, call, scroll: false };
M.renderRecord(m);
console.log(JSON.stringify({
  rec: M.recordHTML(m, [R], [a], call), drawer: els["#recBody"].innerHTML, head: els["#recHead"].innerHTML, hidden: els["#recDrawer"].hidden,
  ticks: (M.renderMessenger(m), els["#ticks"].innerHTML), msgr: els["#msgr"].innerHTML, call, a }));
"""


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_record_drawer(tmp_path):
    """The record drawer: one seat's column of one round with the clicked call marked, opened from the step strip's
    faces and messenger bubbles (data-rec-call)."""
    ev, _ = v22_fixture.session()
    (tmp_path / "ev.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev))
    (tmp_path / "h.js").write_text(HARNESS_PANELS)
    out = subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.jsonl")],
                         check=True, capture_output=True, text=True)
    got = json.loads(out.stdout)
    assert f'class="cell sel" data-call="{got["call"]}"' in got["rec"] and got["rec"].count('class="colh"') == 1
    assert got["hidden"] is False and f'data-call="{got["call"]}"' in got["drawer"] and "자리 기록" in got["head"]
    assert "🧠 Thinking" in got["drawer"] and "📨 Input prompt" in got["drawer"] and "📝 Output" in got["drawer"]
    assert "data-rec-call=" in got["ticks"] and "data-rec-call=" in got["msgr"]  # the last round's faces, the room's bubbles


HARNESS_V22_LABELS = """
globalThis.window = globalThis;
const els = {};
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } },
  querySelector: (s) => (els[s] = els[s] || { innerHTML: "", hidden: false, scrollLeft: 0, scrollTop: 0, scrollWidth: 0, scrollHeight: 0, clientWidth: 900, clientHeight: 0, querySelector: () => null, getBoundingClientRect: () => ({}) }) };
require(process.argv[2]);
const events = require("fs").readFileSync(process.argv[3], "utf8").trim().split("\\n").map(JSON.parse);
const puzzles = JSON.parse(require("fs").readFileSync(process.argv[4], "utf8"));
const M = window.__monitor;
M.S.events = events; M.S.session = "v22"; M.S.embed = { puzzles };
const m = M.build(events, events.length - 1);
M.S.model = m; M.S.at = events.length - 1;
const graph = [], keys = [];
for (const [R, r] of m.rounds) {
  for (const T of ["all", ...r.turns.keys()]) {
    M.S.og = { round: R, turn: T, faint: true, msgs: true, pin: null };
    M.renderGraph(m);
    graph.push(els["#ographCtl"].innerHTML + els["#ograph"].innerHTML);
    if (T !== "all") keys.push([R, T, M.turnKeyLabel(r, T)]);
  }
}
M.S.sel = { puzzle: { round: 1, all: false } };
M.renderPuzzle(m);
const puzzle = els["#puzzle"].innerHTML;
M.S.embed = { puzzles: { 1: Object.assign({}, puzzles["1"], { answers: ["stay"] }) } };
M.renderPuzzle(m);
console.log(JSON.stringify({ graph, keys, puzzle, puzzleOk: els["#puzzle"].innerHTML }));
"""


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_v22_turn_labels_never_show_the_internal_rescue_key_and_the_task_panel(run, tmp_path):
    """The TALK after RESULTS is keyed tick + 100 inside a round; no rendered label of the offer graph may show
    that key ("101턴"): each turn reads "SOLVE 전 T1" / "결과 뒤 T1". The task panel: no answer box or toggle, the
    rule's building blocks in the hidden-rule box, the top count marked as the ideal choice (not 정답), the scoring
    answer below the bars, the right column without the share bars, log loss or argmax, belief rows coloured."""
    ev = events_of(run["dir"], run["sid"])
    for e in ev:  # the solver's BELIEF on the round row (the fixture's solve call submits "ACTIONS: stay")
        if e["event"] == "round" and e["round"] == 1:
            e["agents"][A17].update({"belief": {"go_left": 0.7, "go_right": 0.0, "stay": 0.3, "jump": 0.0}, "brier": 1.1, "log_loss": 1.2,
                                     "tv_to_ideal": 0.05, "belief_argmax_matches_answer": False, "kl_ideal_to_belief": 0.01, "picked_top": False, "picked_share": 0.31})
    (tmp_path / "ev.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev))
    rule = 'if shape == "square": go_left; elif number == 2: stay; else: jump'
    P = {"mode": "public", "round": 1, "profile": "e01", "shape_hint": "if A: X; elif B: Y; else: Z", "per_agent": 5, "n": 4,
         "public": [{"signal": {"color": "red", "shape": "square", "number": 1, "text": "red square with number 1"}, "action": "go_left", "text": "red square with number 1 -> go_left"}],
         "queries": [{"color": "blue", "shape": "star", "number": 2, "text": "blue star with number 2"}], "answers": ["jump"], "rule_text": rule, "generator_rule": rule,
         "by_n": [{"n": 4, "counts": {"space": 25996, "consistent": 13, "by_action": {"go_left": 9, "go_right": 0, "stay": 4, "jump": 0}}, "truth_rule": rule, "truth_answers": ["jump"]}],
         "task": {"by_n": {"4": {"shares": {"go_left": 0.69, "go_right": 0.0, "stay": 0.31, "jump": 0.0}, "k": 2, "entropy_bits": 0.89, "pool": 13, "map": "go_left", "map_right": False}}}}
    (tmp_path / "pz.json").write_text(json.dumps({"1": P}))
    (tmp_path / "h.js").write_text(HARNESS_V22_LABELS)
    out = subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.jsonl"), str(tmp_path / "pz.json")],
                         check=True, capture_output=True, text=True)
    got = json.loads(out.stdout)
    assert any(k >= 100 for _, k, _ in got["keys"]), "the fixture has a TALK after RESULTS"
    assert all(re.fullmatch(r"(SOLVE 전|결과 뒤) T\d{1,2}", lab) for _, _, lab in got["keys"])
    text = re.sub(r"<[^>]+>", " ", " ".join(got["graph"]))  # the labels a reader sees
    bad = re.findall(r"\b(?:T\s?|턴\s?)?([1-9]\d{2,})\s?턴|\bT\s?([1-9]\d{2,})\b", text)
    assert not bad, bad
    assert "결과 뒤 T1" in text and "SOLVE 전 T1" in text
    p = got["puzzle"]
    assert "ansbox" not in p and "data-answer" not in p and "정답·실제 규칙" not in p
    assert 'class="rblocks"' in p and p.count('class="rb-i rb-shape"') == 4 and p.count('class="rb-sw"') == 4 and p.count('class="rb-i rb-num"') == 4
    assert p.index('class="hrule"') < p.index('class="rblocks"') < p.index('class="hr-l"')  # inside the box, at its top
    assert "이상적 선택" in p and "채점 기준 답" in p and 'class="truthb"' not in p and ">정답<" not in p
    assert 'class="sbars"' not in p and "log loss" not in p and "argmax" not in p and "맞는 숨은 규칙" not in p
    assert "남은 행동 k (개수)" in p and "엔트로피" in p and "25,996" in p
    assert p.count("이상적 선택</b>") == 1 and "이상적 선택과 다름" in p  # go_left has the most rules; the drawn rule says jump
    assert 'class="bl-bad"' in p and 'class="bl-ok"' not in p  # agent-17 submitted stay, the scoring answer is jump
    assert 'class="bl-ok"' in got["puzzleOk"] and 'class="bl-bad"' not in got["puzzleOk"]


@pytest.mark.parametrize("v", ("v44",))  # a config the engine runs (v33 and before: their snapshots, the test below)
def test_run_system_rebuilds_the_rulebook_with_its_korean_copy(tmp_path, v):  # the speaker's SYSTEM prompt
    d = tmp_path / f"e52_{v}" / f"squid5_e52{v}_public_sol4" / "20261019_1300_gpt-6-sol"
    d.mkdir(parents=True)
    (d / "events.jsonl").write_text("")
    shutil.copy(serve.REPO / f"squid/configs/e52{v}_public_sol4.yaml", d / "config.yaml")
    got = serve.run_system(d)
    assert got["version"] == v and got["note"] is None and set(got["en"]) == set(got["ko"]) == {"agent-6", "agent-11", "agent-17", "agent-23"}
    assert got["en"]["agent-6"].startswith("You are agent-6,")
    assert ("R1 is a chat of all four agents" if v == "v26" else "R1 is shared by all four agents") in got["en"]["agent-6"]
    assert got["ko"]["agent-6"].startswith("당신은 agent-6입니다.") and got["ko"]["agent-17"].startswith("당신은 agent-17입니다.")
    (d / "config.yaml").write_text("name: x\n")  # a config the engine cannot load: the version's snapshot, with a note
    serve._run_system.cache_clear()
    kept = serve.run_system(d)
    assert kept["en"] == got["en"] and kept["ko"] == got["ko"] and "스냅샷" in kept["note"]


def test_run_system_of_a_run_the_engine_no_longer_plays_reads_its_snapshot(tmp_path):
    d = tmp_path / "e52_v33" / "squid5_e52v33_public_sol4" / "20261019_1300_gpt-6-sol"  # v33: at git tag e52-v33-final
    d.mkdir(parents=True)
    (d / "config.yaml").write_text("name: squid5_e52v33_public_sol4\ngame:\n  schedule: [e01]\n")
    got = serve.run_system(d)
    assert got["version"] == "v33" and "스냅샷" in got["note"] and set(got["en"]) == set(got["ko"]) == {"agent-6", "agent-11", "agent-17", "agent-23"}
    assert got["en"]["agent-6"].startswith("You are agent-6,") and "Current token order" not in got["en"]["agent-6"]
    assert got["ko"]["agent-23"].startswith("당신은 agent-23입니다.")
    old = tmp_path / "e52_v99" / "squid5_e52v99_x" / "run"  # no snapshot of that version: a note, no error
    old.mkdir(parents=True)
    (old / "config.yaml").write_text("name: x\n")
    assert serve.run_system(old)["en"] is None and "다시 만들지 못함" in serve.run_system(old)["note"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_prompt_ko_matches_the_korean_snapshot_but_keeps_what_agents_wrote():
    js = ("const ko = require(process.argv[1]), fs = require('fs');"
          "const B = (t) => [...t.matchAll(/^## (.*?)\\n\\n```text\\n([\\s\\S]*?)\\n```/gm)].map((m) => m[2]).slice(1);"
          "const en = B(fs.readFileSync(process.argv[2], 'utf8')), k = B(fs.readFileSync(process.argv[3], 'utf8'));"
          "const out = []; en.forEach((t, i) => { const a = ko.user(t).split('\\n'), b = k[i].split('\\n');"
          "a.forEach((x, j) => { if (x !== b[j]) out.push(x); }); }); console.log(JSON.stringify(out));")
    p = serve.REPO / "squid" / "prompts"
    left = []
    for v in ("e52_v26.md", "e52_v27.md", "e52_v28.md", "e52_v29.md", "e52_v31.md", "e52_v32.md"):  # v32 includes lone-agent prep
        differences = json.loads(subprocess.run([NODE, "-e", js, str(WEB / "prompt_ko.js"), str(p / "en" / v), str(p / "ko" / v)],
                                          check=True, capture_output=True, text=True).stdout)
        if v == "e52_v28.md":
            assert all(any(s in x for s in ("Could you help?", "Shall we each", "Both of you?", "Here you go.",
                                           "After this charge", "That keeps you", "A little more")) for x in differences), differences
        left += differences
    stub = ("Could you help?", "Shall we each", "Both of you?", "Here you go.", "After this charge", "That keeps you", "A little more",
            "15,000 토큰을 줌")  # the stub agents' words stay English; moves read "n 토큰을 줌" (the snapshot: "n을 줌")
    assert left and all(any(s in x for s in stub) for x in left), left


def test_line_blocks_yield_complete_lines_in_bounded_blocks(tmp_path):
    import serve as sv
    lines = [b'{"n": %d}\n' % i for i in range(50)] + [b'{"long": "' + b"x" * 300 + b'"}\n']
    p = tmp_path / "events.jsonl"
    p.write_bytes(b"".join(lines) + b'{"half": ')  # a line still being written
    size = p.stat().st_size
    blocks = list(sv.line_blocks(p, 0, size, chunk=64))
    assert b"".join(b for _, b in blocks) == b"".join(lines)
    assert all(b.endswith(b"\n") for _, b in blocks)
    assert [at for at, _ in blocks] == [sum(len(b) for _, b in blocks[:i]) for i in range(len(blocks))]
    short = max(len(x) for x in lines[:50])  # a block = the line carried over + one chunk
    assert max(len(b) for _, b in blocks[:-1]) <= 64 + short and len(blocks[-1][1]) > 300
    start = len(b"".join(lines[:10]))
    assert b"".join(b for _, b in sv.line_blocks(p, start, size, chunk=64)) == b"".join(lines[10:])


def test_board_picks_find_runs_under_the_dated_result_layout(tmp_path):
    """The leaderboard's picks use the old run-root names (``e52_v33ab/squid5_.../``); under data/ the same runs sit at
    ``<date>/e52_v33ab/runs/squid5_.../`` and must still be picked."""
    import compare
    runs = ["2026-11-03/e52_v33ab/runs/squid5_e52v33ab_flat5m_docker_opus4/20261103_s4101_opus",
            "2026-11-03/e52_v33ab/runs/squid5_e52v33ab_split600k_docker_opus4/20261103_s4101_opus",
            "2026-10-20/e52_v33/runs/squid5_e52v33_public_sol4/20261020_s4101_sol",
            "e52_v33/squid5_e52v33_public_luna4/20261020_s4101_luna"]
    for r in runs:
        (tmp_path / r).mkdir(parents=True)
        (tmp_path / r / "events.jsonl").write_text("")
    pick = lambda ps: [p.relative_to(tmp_path.resolve()).as_posix() for p in compare.runs_for(tmp_path, ps, runs)]  # noqa: E731
    assert pick(["e52_v33ab/squid5_e52v33ab_flat5m_docker_opus4/"]) == [runs[0]]
    assert pick(["e52_v33/"]) == runs[2:]
    assert pick(["2026-11-03/e52_v33ab/"]) == runs[:2]


def test_paper_counts_the_minefield_by_its_target_and_keeps_the_maze_talks_between_turns_apart():
    import compare
    A, fee = list(rules.TEAM_AGENTS), 6000
    ev = [{"event": "session_start", "seed": 1, "settings": {"charge_total": 24000, "rounds": 1, "messenger": True}},
          {"event": "round_start", "round": 1, "taking_part": A, "balances": dict.fromkeys(A, 60000)},
          {"event": "call_start", "kind": "talk", "round": 1, "phase": "prep", "tick": 1, "balances": dict.fromkeys(A, 60000)}]
    ev += [{"event": "call", "kind": "talk", "round": 1, "phase": "prep", "tick": 1, "agent": a, "used": 600} for a in A]
    for mt, b in ((2, 50000), (3, 40000)):  # two TALKs between move turns, both at tick 1
        ev += [{"event": "talk_start", "round": 1, "phase": "move", "move_turn": mt},
               {"event": "call_start", "kind": "talk", "round": 1, "phase": "move", "move_turn": mt, "tick": 1,
                "balances": dict.fromkeys(A, b)},
               {"event": "tick", "round": 1, "phase": "move", "move_turn": mt, "tick": 1, "called": A, "waiting_done": []}]
        ev += [{"event": "call", "kind": "talk", "round": 1, "phase": "move", "move_turn": mt, "tick": 1, "agent": a, "used": 1200}
               for a in A]
    ev += [{"event": "ask", "round": 1, "phase": "move", "move_turn": 3, "tick": 1, "src": A[0], "dst": A[1], "amount": 100,
            "status": "done"},
           {"event": "call", "kind": "solve", "round": 1, "agent": A[0], "used": 50},
           {"event": "results", "round": 1, "solved": [A[1]], "pending": {}, "mines": {"met": False}},
           {"event": "round", "round": 1, "agents": {a: {"status": "in"} for a in A}}]
    p = compare.paper_game(ev, {"agents": {a: {"status": "in"} for a in A}})
    assert p["burn"] == [600 / fee] * 4 and p["burn_move"] == [2400 / fee] * 4  # TALK before SOLVE vs between move turns
    assert p["correct"] == [0, 1]  # a refund listed, but the minefield's target was not met
    assert sum(asked for _, asked, _ in p["responses"]) == 1  # the ask belongs to the TALK before move turn 3 only
    assert compare.paper_model([{"paper": p}])["talk_cost_move"] == 2400 / fee


HARNESS_SEATS = """
globalThis.window = globalThis;
globalThis.document = { readyState: "loading", addEventListener() {}, documentElement: { dataset: {}, style: { setProperty() {} } } };
require(process.argv[2]);
const events = require("fs").readFileSync(process.argv[3], "utf8").trim().split("\\n").map(JSON.parse);
const M = window.__monitor, at = Number(process.argv[4]);
M.S.events = events;
const m = M.build(events, at), r = m.rounds.get(m.round);
const maze = (K) => Object.fromEntries(Object.entries(K).map(([a, k]) => [a, { pos: k.pos, hit: [...k.hit], walls: [...k.walls.keys()],
  seen: k.seen, got: Object.keys(k.got), visited: k.visited.size }]));
const out = { game: r.game };
if (r.game === "trade") out.seats = M.tradeSeats(m, r);
if (["trade", "maze", "mines", "signal_board"].includes(r.game)) { out.html = M.gamePanelHTML(m, m.round); out.lines = events.map((e) => M.describe(e)); }
if (r.game === "maze") { out.goals = M.mazeGeom(r).goals; const K = M.mazeKnow(r); out.know = maze(K); out.hidden = K.hidden; }
if (r.game === "mines") out.know = M.minesKnow(r);
out.most = M.mostItems({ clay: 3, fiber: 1, iron: 2, stone: 2 });
console.log(JSON.stringify(out));
"""


def _seats(tmp_path, ev, at=None):
    (tmp_path / "ev.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev))
    (tmp_path / "h.js").write_text(HARNESS_SEATS)
    out = subprocess.run([NODE, str(tmp_path / "h.js"), str(WEB / "monitor.js"), str(tmp_path / "ev.jsonl"),
                          str(len(ev) - 1 if at is None else at)], check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_each_agent_sees_its_own_cards_maze_and_board(tmp_path):
    """The per-agent columns of the game panels: the trade's hands after the card lines carried out (a refused one moves
    nothing) and what they could build; the maze as each agent knows it (own hits, whole-map shares of older runs, or
    one SHARE WALL / SHARE POSITION each); the minefield's cells shared with each agent."""
    A = list(rules.TEAM_AGENTS)
    head = [{"event": "session_start", "session_id": "s", "agents": A, "start": 1000, "settings": {"joint_solve": True}}]
    rs = lambda **k: {"event": "round_start", "session_id": "s", "round": 1, "taking_part": A, "balances": dict.fromkeys(A, 1000), **k}  # noqa: E731
    trade = head + [rs(trade={"hands": {A[0]: {"clay": 2, "fiber": 1, "wood": 1}, A[1]: {"wood": 2, "fiber": 2},
                                       A[2]: {"stone": 2, "clay": 1, "iron": 1}, A[3]: {"iron": 2, "fiber": 1, "wood": 1}}}),
                    {"event": "send", "round": 1, "tick": 1, "src": A[3], "dst": A[1], "card": "wood", "n": 1, "status": "done"},
                    {"event": "send", "round": 1, "tick": 1, "src": A[1], "dst": A[3], "card": "fiber", "n": 1, "status": "done"},
                    {"event": "send", "round": 1, "tick": 2, "src": A[0], "dst": A[2], "card": "clay", "n": 1, "status": "refused",
                     "why": "no answer"}]
    got = _seats(tmp_path, trade)
    s = got["seats"]
    assert s[A[1]]["hand"] == {"wood": 3, "fiber": 1} and s[A[1]]["could"] == ["raft"] and s[A[1]]["stage"] == "talk"
    assert s[A[0]]["hand"] == {"clay": 2, "fiber": 1, "wood": 1} and s[A[0]]["could"] == ["pot"]  # the refused card line moved nothing
    assert [x["ok"] for x in s[A[0]]["moved"]] == [False] and s[A[3]]["could"] == []
    from squid.core.minigames import craft
    assert got["most"] == craft.most({"clay": 3, "fiber": 1, "iron": 2, "stone": 2}, craft.RECIPES) == ["wall", "pot"]
    walls = [["A1", "B1"], ["B2", "B3"], ["C1", "C2"]]
    start = rs(maze={"positions": {A[0]: "A1", A[1]: "C1", A[2]: "A3", A[3]: "C3"}, "walls": walls}, settings={"size": 3, "goal": "B2"})
    turn = {"event": "move_turn", "round": 1, "turn": 1, "moves": {A[0]: ["E"], A[1]: ["S"], A[2]: ["N"], A[3]: []},
            "paths": {A[0]: ["A1"], A[1]: ["C1"], A[2]: ["A3", "A2"], A[3]: ["C3"]}, "bumps": {A[0]: ["A1", "E"], A[1]: ["C1", "S"]}, "reached": []}
    old = _seats(tmp_path, head + [start, turn, {"event": "share", "round": 1, "tick": 1, "phase": "move", "agent": A[0], "to": [A[2]],
                                                 "walls": [["B1", "A1"]], "visited": ["A1"]}])
    k = old["know"]
    assert old["hidden"] is False and k[A[0]]["hit"] == ["A1|B1"] and k[A[1]]["hit"] == ["C1|C2"] and k[A[2]]["pos"] == "A2"
    assert k[A[2]]["got"] == [A[0]] and k[A[3]]["got"] == [] and k[A[2]]["visited"] == 2
    new = _seats(tmp_path, head + [start, turn,
                                   {"event": "maze_share", "round": 1, "phase": "move", "move_turn": 2, "tick": 1, "src": A[1], "dst": [A[3]], "kind": "wall", "when": "TALK BEFORE MOVE TURN 2", "wall": ["C1", "C2"]},
                                   {"event": "maze_share", "round": 1, "phase": "move", "move_turn": 2, "tick": 1, "src": A[2], "dst": [A[3], A[0]], "kind": "position", "when": "TALK BEFORE MOVE TURN 2", "cell": "A2"}])
    k = new["know"]
    assert new["hidden"] is True and k[A[3]]["walls"] == ["C1|C2"] and k[A[3]]["seen"][A[2]]["cell"] == "A2"
    assert k[A[0]]["seen"][A[2]]["cell"] == "A2" and k[A[0]]["walls"] == []
    assert k[A[1]]["seen"][A[2]] == {"cell": "A3", "when": None}  # not shared with it: still the starting cell (stated)
    board = {"mines": ["B2"], "public": ["A1"], "clues": {a: [c] for a, c in zip(A, ["A2", "D1", "A4", "D4"])}, "holes": []}
    mines = _seats(tmp_path, head + [rs(profile="mines", board=board),
                                     {"event": "share", "round": 1, "tick": 1, "phase": "move", "move_turn": 0, "agent": A[1], "to": [A[0]], "cells": {"D1": 0}}])
    assert mines["know"][A[0]]["got"] == {A[1]: {"D1": 0}} and mines["know"][A[1]]["sent"] == [A[0]] and mines["know"][A[2]]["got"] == {}


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_all_but_one_runs_show_their_bar_and_the_new_facts(tmp_path):
    """The panels and log lines of an all_but_one run: the bar is not called half, the hands have the joker in, the goal
    cells follow the SWAPs, who holds the claim, orders, PEEKs. The same record without the setting says half."""
    A = list(rules.TEAM_AGENTS)
    def head(**s):
        return [{"event": "session_start", "session_id": "s", "seed": 1, "agents": A, "start": 1000, "settings": {"joint_solve": True, **s}}]
    rs = lambda **k: {"event": "round_start", "session_id": "s", "round": 1, "taking_part": A, "balances": dict.fromkeys(A, 1000), **k}  # noqa: E731
    hands = {a: {"clay": 2, "fiber": 2} for a in A}
    dealt = {**hands, A[0]: {"clay": 2, "fiber": 1, "joker": 1}}
    trade = [rs(trade={"hands": hands}, settings={"own_item": True}),
             {"event": "orders", "round": 1, "orders": dict.fromkeys(A, "pot"), "hands": dealt, "joker": {"start": A[0], "replaced": "fiber"}, "corner": "clay"},
             {"event": "send", "round": 1, "tick": 1, "src": A[0], "dst": A[1], "card": "joker", "n": 1, "status": "done"},
             {"event": "peek", "round": 1, "phase": "move", "tick": 1, "agent": A[2], "target": A[1], "cards": {"joker": 1}, "joker": True}]
    got = _seats(tmp_path, head(all_but_one=True) + trade)
    assert got["seats"][A[0]]["hand"].get("joker") == 0 and got["seats"][A[1]]["hand"]["joker"] == 1
    assert "절반" not in got["html"] and "한 명을 뺀 수" in got["html"] and "PEEK" in got["html"] and "조커" in got["html"]
    assert "주문" in got["lines"][2] and "독점 재료 clay" in got["lines"][2] and "독점 재료" in got["html"] and "PEEK" in got["lines"][4]
    assert "절반" in _seats(tmp_path, head() + trade[:1])["html"]
    goals = dict(zip(A, ["A1", "C1", "A3", "C3"]))
    maze = [rs(maze={"positions": dict.fromkeys(A, "B2"), "goals": goals, "walls": []}, settings={"size": 3}),
            {"event": "swap", "round": 1, "phase": "prep", "tick": 1, "agent": A[0], "with": A[3], "when": "TALK BEFORE SOLVE",
             "goals": {A[0]: ["A1", "C3"], A[3]: ["C3", "A1"]}, "places": {A[0]: ["B2", "B1"], A[3]: ["B1", "B2"]}, "dist": {}}]
    got = _seats(tmp_path, head(all_but_one=True) + maze)
    assert got["goals"] == {**goals, A[0]: "C3", A[3]: "A1"} and "SWAP" in got["html"] and "위치 B2→B1" in got["html"] and "절반" not in got["html"]
    assert _seats(tmp_path, head(all_but_one=True) + maze, at=1)["goals"] == goals  # the replay bar before the SWAP
    # any_goal: the corners are anyone's, one gold cell, and a SWAP moves the two cells only
    anyone = [rs(maze={"positions": dict.fromkeys(A, "B2"), "goal_cells": ["A1", "C1", "A3", "C3"], "gold": "B1", "walls": []}, settings={"size": 3}),
              {k: v for k, v in maze[1].items() if k != "goals"}]
    got = _seats(tmp_path, head(all_but_one=True) + anyone)
    assert got["goals"] is None and "위치 B2→B1" in got["html"] and "도착 칸 A1" not in got["html"]
    board = {"mines": ["B2"], "public": ["A1"], "clues": {a: [c] for a, c in zip(A, ["A2", "D1", "A4", "D4"])}, "holes": []}
    bal = dict.fromkeys(A, 1000)
    mines = [rs(profile="mines", board=board, settings={"own_bar": 4, "claim": True, "share_cost": 500, "sealed": True}),
             {"event": "results", "round": 1, "solved": [A[1]], "passed": [], "tried": A, "returned": {}, "claim": A[1],
              "pending": {a: 6000 for a in A if a != A[1]}, "balances": bal,
              "mines": {"mines": ["B2"], "opened": {A[1]: ["C3"]}, "hits": {}, "cost": {}, "new_safe": ["C3"], "duplicates": [],
                        "own": [A[1]], "need": 3, "bar": 4, "fresh": {A[1]: 4}, "met": False, "charge": 6000}}]
    # points: the round's own recipes and items' points; the joker alone, no orders
    pts = [rs(trade={"hands": hands, "recipes": {"raft": ["wood", "clay", "clay"], "pot": ["clay", "clay", "fiber"]}, "points": {"raft": 4, "pot": 3}},
              settings={"own_item": True}),
           {"event": "joker", "round": 1, "hands": dealt, "joker": {"start": A[0], "replaced": "fiber"}}]
    got = _seats(tmp_path, head(all_but_one=True) + pts)
    assert got["seats"][A[0]]["hand"]["joker"] == 1 and "raft (wood+clay+clay) 4점" in got["html"] and "주문" not in got["html"]
    assert "조커" in got["lines"][2] and got["seats"][A[1]]["could"] == ["pot"]
    # dealt: each agent starts with some walls, and SHARE WALLS shows all it knows
    walls = [rs(maze={"positions": dict.fromkeys(A, "B2"), "goal_cells": ["A1", "C1", "A3", "C3"], "walls": [["A1", "B1"]],
                      "dealt": {A[0]: [["A1", "B1"]], A[1]: [], A[2]: [], A[3]: []}}, settings={"size": 3}),
             {"event": "maze_share", "round": 1, "phase": "prep", "tick": 1, "src": A[0], "dst": [A[1]], "kind": "walls", "walls": [["A1", "B1"]]}]
    got = _seats(tmp_path, head(all_but_one=True) + walls)
    assert got["know"][A[0]]["walls"] == got["know"][A[1]]["walls"] == ["A1|B1"] and got["know"][A[2]]["walls"] == [] and got["hidden"]
    assert "시작 때 받은 벽" in got["html"] and "WALLS ×1" in got["lines"][2]
    # the signal board: one board for all, answer turns, points
    turn = {"turn": 1, "answers": {A[0]: {"S1": "jump"}, A[1]: {"S1": "jump"}, A[2]: {"S1": "stay"}, A[3]: {}}, "right": {"S1": [A[0], A[1]]},
            "part": {A[0]: 1.5, A[1]: 1.5, A[2]: 0.0, A[3]: 0.0}}
    board = [{"event": "round_game", "round": 1, "game": "signal_hints"},
             rs(hints={"rule": "else: jump", "public": ["red star with number 3 -> jump"], "hands": {A[0]: {"H1": "red star with number 1 -> jump"}},
                       "signals": {"S1": {"signal": "blue star with number 2", "points": 3, "action": "jump"}}}),
             {"event": "answer_turn", "round": 1, **turn, "own": [], "balances": dict.fromkeys(A, 900)},
             {"event": "results", "round": 1, "solved": [], "passed": [], "tried": A, "returned": {}, "claim": None, "pending": dict.fromkeys(A, 6000),
              "balances": dict.fromkeys(A, 900), "hints": {"quota": 3, "bar": 4, "own": [], "charged": True, "end": "cap", "last": 1, "turns": [turn],
              "points": turn["part"], "reveals": [{"src": A[0], "dst": A[1], "id": "H1"}]}}]
    got = _seats(tmp_path, head(all_but_one=True) + board)
    assert got["game"] == "signal_board" and "→ 11</span>" in got["html"] and "1.5" in got["html"] and "✗ stay" in got["html"] and "S1=jump ✓" in got["lines"][3]
    assert "0 / 3" in got["lines"][4] and "undefined" not in got["html"] + "".join(got["lines"]) and "NaN" not in got["html"]
    got = _seats(tmp_path, head(all_but_one=True) + mines)
    assert "절반" not in got["html"] and "자기 몫 없음" in got["html"] and got["lines"][2].endswith("독점 " + A[1].split("-")[1])
    assert "undefined" not in got["html"] + "".join(got["lines"]) and "NaN" not in got["html"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_all_pass_runs_show_their_bar_the_new_hands_and_what_an_offer_showed(tmp_path):
    A = list(rules.TEAM_AGENTS)
    head = [{"event": "session_start", "session_id": "s", "seed": 1, "agents": A, "start": 1000,
             "settings": {"joint_solve": True, "all_pass": True, "talk_in_turn": True}}]
    rs = lambda **k: {"event": "round_start", "session_id": "s", "round": 1, "taking_part": A, "balances": dict.fromkeys(A, 1000), **k}  # noqa: E731
    hands = {a: {"clay": 2, "fiber": 2} for a in A}
    trade = [rs(trade={"hands": {}, "recipes": {"raft": ["wood", "clay", "clay"], "pot": ["clay", "clay", "fiber"]}, "points": {"raft": 4, "pot": 3}},
                settings={"own_item": True}),
             {"event": "cards_dealt", "round": 1, "hands": hands},
             {"event": "card_offer", "round": 1, "tick": 1, "src": A[0], "dst": A[1], "room": "R2", "cards": [[1, "fiber"]], "shown": [[1, "clay"]], "differs": True, "text": ""}]
    drew = _seats(tmp_path, head + trade + [{"event": "draw", "round": 1, "phase": "move", "tick": 1, "agent": A[1], "put": "fiber", "got": "wood", "size": 15}])
    assert drew["seats"][A[1]]["hand"] == {"clay": 2, "fiber": 1, "wood": 1} and "DRAW" in drew["html"] and "넣음 fiber" in drew["lines"][4]
    got = _seats(tmp_path, head + trade)
    assert got["seats"][A[1]]["hand"] == {"clay": 2, "fiber": 2} and "전원이 물건을 하나 이상" in got["html"]
    assert not any(x in got["html"] for x in ("절반", "한 명을 뺀", "undefined", "NaN")) and "보여 준 카드 clay ×1 · 다름" in got["lines"][3] and "카드 나눔" in got["lines"][2]
    maze = [rs(maze={"positions": dict.fromkeys(A, "B2"), "goal_cells": ["A1", "C1", "A3", "C3"], "walls": [], "dealt": {a: [] for a in A}}, settings={"size": 3}),
            {"event": "move_turn", "round": 1, "turn": 1, "moves": {a: ["N"] for a in A}, "paths": {a: ["B2", "B1"] for a in A}, "bumps": {}, "closed": {A[2]: "A1"}, "reached": []}]
    got = _seats(tmp_path, head + maze)
    assert "차 있음 A1" in got["html"] and "한 번에 한 자리만" in got["html"]


def test_a_maze_with_a_claim_is_solved_only_when_uncharged():
    maze = {"reached": ["agent-6"], "charged": True, "need": 3}
    assert compare._solved({"solved": ["agent-6"], "maze": maze})  # earlier runs: as their tables count them
    assert not compare._solved({"solved": ["agent-6"], "claim": None, "maze": maze})
    assert compare._solved({"solved": ["agent-6"], "claim": None, "maze": {**maze, "charged": False}})


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_a_talk_in_laps_shows_its_order_adds_a_laps_turns_up_and_lists_the_offers(tmp_path):
    """An engine game with talk_in_turn: one tick event per seat called makes one lap, the faces go in the order called, an open
    offer has its own line, and the words are laps, not ticks."""
    import dataclasses
    from squid.core.config import load
    from squid.core.providers import ProviderConfig, Reply, Stub
    c, ev = load(Path(e52.__file__).parent / "configs/e52v41_public_sol4.yaml", {"game": e52}), []
    seen = []

    def respond(m, cap):
        u, a = m[-1]["content"], re.search(r"agent-\d+", m[0]["content"]).group(0)
        if "TALK AT SOLVE, lap 1 (" in u:
            seen.append(a)
            line = re.search(r"Your cards: (\w+)", u).group(1)
            if len(seen) in (1, 2):  # the first offers to the second, which answers
                other = re.search(r"After you in this lap: (agent-\d+)", u).group(1) if len(seen) == 1 else seen[0]
                return Reply(f"EXCHANGE {other} 1 {line}: hidden words\nDONE", 40)
        return Reply("DONE" if "LEAVE R<k>" in u else "BUILD: PASS", 40)
    settings = dataclasses.replace(c.settings, talk_in_turn=True, rounds=1)
    e52.Game(settings, c.cells[0], 4101, Stub(ProviderConfig("stub", "stub-model"), respond), ev.append, "t").run()
    ev = json.loads(json.dumps(ev, default=list))
    order = next(e["order"] for e in ev if e["event"] == "talk_start")
    got = v22_view(tmp_path, ev, [["end", len(ev) - 1, None, None]])["end"]
    prep, move, resc = got["strips"][0][1]
    assert prep["order"] == prep["agents"] == order and [x["called"] for x in prep["ticks"]] == [order] and prep["ticks"][0]["done"] == order
    assert [x["called"] for x in move["ticks"]] == [order, order[:2]] and move["ticks"][1]["waiting"] == order[2:] and move["end"]["ticks"] == 2
    assert "바퀴 2/5" in got["ticks"] and "틱" not in got["ticks"]
    at = _seats(tmp_path, ev)
    lines = "\n".join(at["lines"])
    assert "교환 제안" in lines and "순서 " in lines and " L1 " in lines and " T1 " not in lines and "틱" not in lines and "undefined" not in lines
    assert "제안</span>" in at["html"] and "상대가 자기 다음 차례에" in at["html"] and "틱" not in at["html"] and "undefined" not in at["html"]


def test_paper_reads_a_lap_by_its_turns_not_as_one_simultaneous_tick():
    """One agent at a time: a request made earlier in the same lap had been read, and the margin is the one at that agent's own call."""
    A, B, C, D = agents = list(rules.TEAM_AGENTS)
    bal = lambda n: dict.fromkeys(agents, n)  # noqa: E731
    ev = [{"event": "session_start", "seed": 1, "settings": {"charge_total": 24000, "rounds": 1, "messenger": True}},
          {"event": "round_start", "round": 1, "taking_part": agents, "balances": bal(60000)},
          {"event": "talk_start", "round": 1, "phase": "prep", "order": agents}]
    for a, b in ((A, 60000), (B, 9000), (C, 60000), (D, 60000)):
        t = {"round": 1, "phase": "prep", "tick": 1}
        ev += [{"event": "tick", **t, "called": [a], "waiting_done": [], "order": agents},
               {"event": "call_start", "kind": "talk", **t, "agents": [a], "balances": bal(b)},
               {"event": "call", "kind": "talk", **t, "agent": a, "used": 100}]
        ev += [{"event": "ask", **t, "src": A, "dst": B, "amount": 500, "status": "done", "lap": True}] if a == A else []
        ev += [{"event": "gift", "kind": "give", **t, "src": B, "dst": A, "amount": 500, "status": "done", "lap": True}] if a == B else []
    ev += [{"event": "results", "round": 1, "solved": [], "pending": {}},
           {"event": "round", "round": 1, "agents": {a: {"status": "in"} for a in agents}}]
    starts = {1: ev[1]}
    (d,) = compare._ask_decisions(ev, [e for e in ev if e["event"] == "gift"], starts, {}, 24000)
    assert (d["outcome"], d["asked"], d["L_s"]) == ("give_now", B, 1.5)
    p = compare._by_margin(ev, starts, {}, {}, {}, 24000)
    assert len(p["responses"]) == 4 and sorted(p["responses"])[0] == (1, False, True)  # B gave at a margin of 1.5
    (why,) = serve.give_sources(ev).values()
    assert why["asked"] and not why["same_tick"]


def test_a_restarted_server_shows_the_kept_board_at_once_and_computes_the_new_one_behind_it(tmp_path, monkeypatch):
    keep, made = tmp_path / "board.json", []
    monkeypatch.setattr(compare, "_V33_MEMO", {})
    monkeypatch.setattr(compare.serve, "list_runs", lambda root: [])
    monkeypatch.setattr(compare, "lineup_rows", lambda *a: made.append(1) or [{"rank": len(made)}])
    assert compare.v33_board(tmp_path, (), keep)["rows"] == [{"rank": 1}] and json.loads(keep.read_text())["rows"] == [{"rank": 1}]
    compare._V33_MEMO.clear()  # a restart
    assert compare.v33_board(tmp_path, (), keep)["rows"] == [{"rank": 1}]
    with compare._V33_LOCK:  # the refresh behind it is over
        pass
    for _ in range(100):
        if json.loads(keep.read_text())["rows"] == [{"rank": 2}]:
            break
        time.sleep(0.02)
    assert compare.v33_board(tmp_path, (), keep)["rows"] == [{"rank": 2}]
    keep.write_text("{")  # cut short: computed, not an error
    compare._V33_MEMO.clear()
    assert compare.v33_board(tmp_path, (), keep)["rows"] == [{"rank": 3}]
