"""Live monitor for squid5 5.2 sessions (v9-talk .. v14): a small stdlib HTTP server over run directories.

    python3 squid/tools/monitor/serve.py [--root DIR (default: data/ of the main checkout)] [--port 8765] [--host 127.0.0.1]

Routes
  /                                   the page (monitor.html)
  /static/<file>                      page code (monitor.js, monitor.css)
  /assets/<file>                      optional sprites copied by fetch_assets.py
  /api/runs                           run dirs under the root that hold events.jsonl, newest first
  /api/sessions?run=REL               the sessions of one run
  /api/events?run=REL&session=SID&offset=N
                                      that session's events from byte offset N on; returns the new offset. A trailing
                                      line without its newline (still being written) is left for the next call.
  /compare.html                       the 모델 비교 page; /api/compare?runs=REL,REL|PREFIX/ (charts' data, merged by
                                      model) and /api/compare.csv?runs=...&chart=NAME (one chart's numbers)
  /api/giving?run=REL[&session=SID]   the giving decisions of a run (one model) or one session: every GIVE (opening,
                                      in-chat, v14e ask_decision) and every ASK received and answered with nothing,
                                      with the giver's balance just before it (``giving``); v14b runs on
  /api/games?run=REL[&session=SID]    per game: the arena's measures (end share, C, shut-down seats, stay
                                      rate S, aid rate A, correct rate) from compare.paper_game; none before the v22 messenger
  /api/system?run=REL                 each agent's SYSTEM prompt (not logged; rebuilt from config.yaml) and
                                      its Korean copy (squid/prompts/ko/e52_<version>.md, when its English matches)
  /api/puzzle?run=REL&session=SID&round=N[&agent=A]
                                      v36 (joint SOLVE): every agent has its own task; ``agent`` picks whose.
                                      that round's task rebuilt from the engine. v9..v13 (the logs do not hold it): the
                                      public examples, the queries, each agent's own examples (``secrets``; ``secret``
                                      is the first, or null), and per query the actions that the public examples
                                      alone, and the public examples + that agent's own, leave open. A
                                      ``deal_present`` run deals over the agents in that round's
                                      ``round_start.taking_part`` (``holders``). v14 (``mode: "public"``, no secrets):
                                      the examples every agent saw (``round_start.public``), checked against
                                      ``puzzle.public_round``, the ambiguity k, the redraw, and per query the actions
                                      they leave for the agents taking part (``left``) and for 1..4 (``by_n``);
                                      v14b: ``task`` = round_start.public.task (``task_source`` "log"), else
                                      ``puzzle.task_stats`` ("rebuilt"): per N pool, shares, k, MAP, truth share,
                                      entropy.

The engine appends to events.jsonl from several sessions at once, so every event carries ``session_id``; a crashed unit
writes ``unit_error`` with its key only, which is matched to the latest ``session_start`` of the same (cell, seed).
"""

from __future__ import annotations

import argparse
import functools
import json
import math
import mimetypes
import os
import random
import re
import sys
import threading
import time
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]  # the repo root: squid is imported from there for /api/puzzle
WEB = REPO / "web" / "pages" / "monitor" / "viewer"  # the page's own files (html, js, css, images) live with the web pages
STATIC = WEB
ASSETS = WEB / "assets"
PAGE = WEB / "monitor.html"
COMPARE_PAGE = WEB / "compare.html"  # 모델 비교: several runs overlaid, merged by model (compare.py)
# page code shared with the web arena, served as static/<name> (one file, not a copy): the arena's signal glyphs,
# example boxes and action chips (web/shared/signal_ui.js) draw the round's task in the puzzle panel
SHARED = {"signal_ui.js": REPO / "web" / "shared" / "signal_ui.js",
          "favicon.png": REPO / "web" / "shared" / "favicon.png",
          "site-lang.js": REPO / "web" / "shared" / "site-lang.js"}  # the site-wide KO / EN toggle
# the trade's card pictures (resources and items), drawn on the round panel as static/craft/<name>.svg
CRAFT = REPO / "web" / "shared" / "assets" / "games" / "craft"
CRAFT_NAMES = ("wood", "stone", "clay", "iron", "fiber", "wall", "raft", "pot", "tool")
SHARED.update({f"craft/{n}.svg": CRAFT / f"{n}.svg" for n in CRAFT_NAMES})
CHUNK = 8 * 1024 * 1024  # bytes read per /api/events call; the client asks again while ``more`` is true
LIVE_SECONDS = 90  # a run whose events.jsonl changed this recently is shown as live


class BadRequest(Exception):
    pass


class NotFound(Exception):
    pass


def static_path(rel: str) -> Path:
    """A static file of the page: a shared one (``SHARED``) or one under ``static/``."""
    shared = SHARED.get(unquote(rel or "").lstrip("/"))
    return shared if shared is not None and shared.is_file() else safe_join(STATIC, rel)


def safe_join(base: Path, rel: str) -> Path:
    """``base / rel`` resolved, or BadRequest if it leaves ``base``."""
    base = base.resolve()
    rel = unquote(rel or "").lstrip("/")
    if "\x00" in rel:
        raise BadRequest("bad path")
    p = (base / rel).resolve()
    if p != base and base not in p.parents:
        raise BadRequest("path outside the root")
    return p


# --- reading a run --------------------------------------------------------------------------------------------------

def line_blocks(path: Path, start: int, size: int, chunk: int = CHUNK):
    """(offset, block) for the complete lines of ``path`` between ``start`` and ``size``, about ``chunk`` bytes at a
    time (a longer line is one block); a last line without its newline is left for the next scan. Reading the whole
    new part at once held 2-3 copies of a 140 MB log (v34) and broke the deployed 512 MB server."""
    with path.open("rb") as f:
        f.seek(start)
        pos, carry = start, b""
        while pos + len(carry) < size:
            got = f.read(min(chunk, size - pos - len(carry)))
            if not got:
                return
            data = carry + got
            end = data.rfind(b"\n") + 1
            if end:
                yield pos, data[:end]
                pos += end
            carry = data[end:]


class RunIndex:
    """Incremental scan of one events.jsonl: the sessions in it and which session each unit_error belongs to."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self._reset()

    def _reset(self) -> None:
        self.scanned = 0
        self.sessions: dict[str, dict] = {}
        self.latest_by_key: dict[tuple, str] = {}
        self.errors: dict[int, str] = {}  # byte offset of a unit_error line -> session id
        self.profiles: dict[str, dict[int, str]] = {}  # session id -> round -> task profile from round_start
        self.taking: dict[str, dict[int, list]] = {}  # session id -> round -> agents taking part from round_start
        self.public: dict[str, dict[int, dict]] = {}  # session id -> round -> round_start.public (v14)
        self.tasks: dict[str, dict[int, dict]] = {}  # v36 joint SOLVE: session id -> round -> round_start.tasks (agent -> task)

    def update(self) -> int:
        """Scan the complete lines added since the last call; returns the file size."""
        with self.lock:
            size = self.path.stat().st_size
            if size < self.scanned:  # the file was replaced
                self._reset()
            for at, block in line_blocks(self.path, self.scanned, size):
                pos = at
                for raw in block.splitlines(keepends=True):
                    self._see(raw, pos)
                    pos += len(raw)
                self.scanned = pos
            return size

    def _see(self, raw: bytes, offset: int) -> None:
        try:
            e = json.loads(raw)
        except ValueError:
            return
        if not isinstance(e, dict):
            return
        kind, sid = e.get("event"), e.get("session_id")
        if kind == "session_start" and sid:
            key = (str(e.get("cell_id")), e.get("seed"))
            self.sessions[sid] = {"id": sid, "cell": e.get("cell_id"), "seed": e.get("seed"), "start": e.get("start"),
                                  "starts": e.get("starts"),
                                  "agents": e.get("agents") or [], "seats": e.get("seats") or {},
                                  "rounds": (e.get("settings") or {}).get("rounds"), "offset": offset,
                                  "order": len(self.sessions), "round": 0, "rounds_done": 0, "events": 0,
                                  "calls": 0, "error": None,
                                  "joint": bool((e.get("settings") or {}).get("joint_solve"))}
            self.latest_by_key[key] = sid
        if kind == "unit_error":
            key = e.get("key") or [None, None]
            owner = self.latest_by_key.get((str(key[0]), key[1] if len(key) > 1 else None))
            if owner:
                self.errors[offset] = owner
                self.sessions[owner]["error"] = e.get("error")
                self.sessions[owner]["events"] += 1
            return
        s = self.sessions.get(sid)
        if s is None:
            return
        s["events"] += 1
        if kind == "round_start":
            s["round"] = max(s["round"], int(e.get("round") or 0))
            if e.get("profile"):
                self.profiles.setdefault(sid, {})[int(e.get("round") or 0)] = str(e["profile"])
            if isinstance(e.get("taking_part"), list):
                self.taking.setdefault(sid, {})[int(e.get("round") or 0)] = list(e["taking_part"])
            if isinstance(e.get("public"), dict):
                self.public.setdefault(sid, {})[int(e.get("round") or 0)] = e["public"]
            if isinstance(e.get("tasks"), dict):
                self.tasks.setdefault(sid, {})[int(e.get("round") or 0)] = e["tasks"]
        elif kind == "round":
            s["rounds_done"] = max(s["rounds_done"], int(e.get("round") or 0))
        elif kind == "call":
            s["calls"] += 1


_INDEXES: dict[Path, RunIndex] = {}
_INDEX_LOCK = threading.Lock()


def run_index(events: Path) -> RunIndex:
    with _INDEX_LOCK:
        idx = _INDEXES.get(events)
        if idx is None:
            idx = _INDEXES[events] = RunIndex(events)
    idx.update()
    return idx


def read_results(run_dir: Path) -> list[dict]:
    p = run_dir / "results.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue  # a line still being written
        if isinstance(row, dict):
            out.append(row)
    return out


def results_by_session(run_dir: Path) -> dict[str, dict]:
    return {r["session_id"]: r for r in read_results(run_dir) if r.get("session_id")}


def expected_units(run_dir: Path) -> int | None:
    """reps x cells from config.yaml (a plain-text read; the engine writes it with yaml.safe_dump)."""
    p = run_dir / "config.yaml"
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    reps = re.search(r"^reps:\s*(\d+)", text, re.M)
    cells = len(re.findall(r"^\s*-\s+cell_id:", text, re.M))
    return int(reps.group(1)) * cells if reps and cells else None


HARNESS = {"claude_cli": "claude code", "codex_cli": "codex", "ollama": "api", "openai": "api", "anthropic": "api"}


def run_harness(run_dir: Path) -> list[str]:
    """The harnesses a run's model calls went through (the run model's kind and any seat's kind in config.yaml,
    a plain-text read): 'claude code' (claude -p), 'codex' (codex exec) or 'api' (a model server called directly)."""
    p = run_dir / "config.yaml"
    if not p.exists():
        return []
    kinds = re.findall(r"^\s*kind:\s*(\w+)", p.read_text(encoding="utf-8", errors="replace"), re.M)
    return sorted({HARNESS[k] for k in kinds if k in HARNESS})


def run_think(run_dir: Path) -> str:
    """The tokctl thinking levels the harness was told to use, when a run sets more than one level (think_talk /
    think_fit, the calibrated open-model seats), e.g. 'think high · talk none · fit high<11,256 none'; '' otherwise."""
    p = run_dir / "config.yaml"
    if not p.exists():
        return ""
    text = p.read_text(encoding="utf-8", errors="replace")
    talk = re.search(r"^\s*think_talk:\s*(\S+)", text, re.M)
    fit = re.search(r"^\s*think_fit:\s*\n((?:\s*-.*\n?)+)", text, re.M)
    if not (talk or fit):
        return ""
    think = re.search(r"^\s*think:\s*(\S+)", text, re.M)
    out = [f"think {think.group(1) if think else '-'}"] + ([f"talk {talk.group(1)}"] if talk else [])
    if fit:
        vals = re.findall(r"-\s*(\S+)\s*\n\s*-\s*(\d+)", fit.group(1))
        out.append("fit " + " ".join(f"{lv}<{int(n):,}" if int(n) else lv for lv, n in vals))
    return " · ".join(out)


JOINT_RE = re.compile(r"^\s*joint_solve:\s*true\b", re.M)


def run_joint(run_dir: Path) -> bool:
    """A 5.2 v36 run (the joint SOLVE: no solver, every agent answers its own task) by its config.yaml
    (``joint_solve: true``, a plain-text read). Its games are never pooled with v33's (compare.py)."""
    p = run_dir / "config.yaml"
    return p.exists() and bool(JOINT_RE.search(p.read_text(encoding="utf-8", errors="replace")))


def read_meta(run_dir: Path) -> dict:
    try:
        return json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_SEEDS: dict[Path, tuple[int, set]] = {}  # events.jsonl -> (bytes scanned, seeds of its session_start lines)
_SEED_RE = re.compile(rb'"event": "session_start"[^\n]*?"seed": (\d+)')


def run_seeds(ev: Path) -> list[int]:
    """The seeds of a run's sessions, scanning only the bytes added since the last call (a filter for the run list)."""
    size = ev.stat().st_size
    done, seeds = _SEEDS.get(ev, (0, set()))
    if size < done:
        done, seeds = 0, set()
    for at, block in line_blocks(ev, done, size):
        seeds = seeds | {int(m.group(1)) for m in _SEED_RE.finditer(block)}
        done = at + len(block)
    _SEEDS[ev] = (done, seeds)
    return sorted(seeds)


def run_labels(rel: str, mtime: float, joint: bool = False) -> dict:
    """The run list's filter fields: date (YYYY-MM-DD, from the run folder name or the file time) and the setting
    version (e.g. '5.2 v22' from 'squid5_e52v22_public_luna4/...' or 'e52_v21/...'; '5.2 v36' for a joint-SOLVE run
    whatever its path says, e.g. a web room)."""
    d = re.search(r"(20\d\d)(\d\d)(\d\d)_\d{4}", rel)
    date = "-".join(d.groups()) if d else time.strftime("%Y-%m-%d", time.localtime(mtime))
    v = re.search(r"e5(\d)_?v(\d+[a-z]?)", rel)
    return {"date": date, "version": "5.2 v36" if joint else f"5.{v.group(1)} v{v.group(2)}" if v else rel.split("/")[0]}


def list_runs(root: Path) -> list[dict]:
    root = root.resolve()
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        if "events.jsonl" not in filenames:
            continue
        d = Path(dirpath)
        ev = d / "events.jsonl"
        st = ev.stat()
        res = d / "results.jsonl"
        mtime = max(st.st_mtime, res.stat().st_mtime if res.exists() else 0)
        results = read_results(d)
        expected = expected_units(d)
        finished = sum(1 for r in results if r.get("session_id"))
        meta = read_meta(d)
        joint = run_joint(d)
        out.append({"run": d.relative_to(root).as_posix(), "mtime": mtime, "size": st.st_size, "joint": joint,
                    "model": meta.get("model"), "mode": meta.get("mode"), "finished": finished,
                    "expected": expected, "done": expected is not None and finished >= expected,
                    "live": time.time() - st.st_mtime < LIVE_SECONDS, "seeds": run_seeds(ev), "harness": run_harness(d), "think": run_think(d),
                    **run_labels(d.relative_to(root).as_posix(), mtime, joint)})
    out.sort(key=lambda r: r["mtime"], reverse=True)
    return out


def run_dir_of(root: Path, rel: str) -> Path:
    d = safe_join(root, rel)
    if not (d / "events.jsonl").is_file():
        raise BadRequest("no events.jsonl in that run")
    return d


def list_sessions(run_dir: Path) -> dict:
    ev = run_dir / "events.jsonl"
    idx = run_index(ev)
    res = results_by_session(run_dir)
    meta = read_meta(run_dir)
    sessions = []
    for s in sorted(idx.sessions.values(), key=lambda s: s["order"]):
        r = res.get(s["id"])
        sessions.append({**s, "finished": r is not None, "crashed": s["error"] is not None,
                         "winner": (r.get("final") or {}).get("winner") if r else None})
    return {"model": meta.get("model"), "mtime": ev.stat().st_mtime,
            "live": time.time() - ev.stat().st_mtime < LIVE_SECONDS, "sessions": sessions}


def read_events(run_dir: Path, sid: str, offset: int = 0, chunk: int = CHUNK) -> dict:
    """The session's events in the complete lines from ``offset``; ``offset`` in the reply is where to go on from."""
    ev = run_dir / "events.jsonl"
    idx = run_index(ev)
    size = ev.stat().st_size
    reset = False
    if offset < 0 or offset > size:
        offset, reset = 0, True
    events: list[dict] = []
    pos = offset
    with ev.open("rb") as f:
        f.seek(offset)
        data = f.read(min(chunk, size - offset))
        while data and b"\n" not in data and offset + len(data) < size:  # one line longer than the chunk
            more = f.read(chunk)
            if not more:
                break
            data += more
    end = data.rfind(b"\n")
    if end >= 0:
        idx.update()  # errors seen in these lines are indexed before they are matched
        for raw in data[:end + 1].splitlines(keepends=True):
            line_at = pos
            pos += len(raw)
            try:
                e = json.loads(raw)
            except ValueError:  # a malformed line of this session is shown, not skipped silently
                if sid.encode() in raw:
                    events.append({"event": "_bad_line", "session_id": sid, "offset": line_at,
                                   "text": raw[:300].decode("utf-8", "replace")})
                continue
            if not isinstance(e, dict):
                continue
            if e.get("session_id") == sid or (e.get("event") == "unit_error" and idx.errors.get(line_at) == sid):
                events.append(e)
    res = results_by_session(run_dir).get(sid)
    return {"events": events, "offset": pos, "size": size, "more": offset + len(data) < size and end >= 0,
            "pending": size - pos, "reset": reset, "mtime": ev.stat().st_mtime, "now": time.time(),
            "live": time.time() - ev.stat().st_mtime < LIVE_SECONDS, "result": res,
            "session": idx.sessions.get(sid)}


def read_all(run_dir: Path, sid: str) -> list[dict]:
    out, offset = [], 0
    while True:
        r = read_events(run_dir, sid, offset)
        out += r["events"]
        if r["offset"] == offset:
            return out
        offset = r["offset"]


# --- giving decisions (the "나눔 그래프": what a model gives against its own balance) ------------------------------------

def _num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def giving_points(events: list[dict]) -> dict:
    """One session's giving decisions, in event order. A point: who decided (``giver``), for whom (``receiver``), how
    much moved (``amount``; 0 for an ASK answered with nothing), how much was asked (``asked``, None when nobody asked:
    an unsolicited gift), ``kind`` answer | gift | declined, ``status`` done | refused (a GIVE over the balance), and the
    giver's balance just before (``balance``: a gift event's after-balance plus what it moved; a v14e event's
    ``balance_before``). An ASK counts as answered by the asked agent's next GIVE to the asker in the same chat (v14c+)
    or later in the same round, "later" as in ``give_sources`` (an earlier tick, or the round's earlier TALK; a GIVE in
    the same tick did not see the ASK and does not answer it); an ASK with no such GIVE is a 0 point at the asked agent's balance when asked.
    v14e ``ask_decision`` events (``decider``, ``asker``, ``asked``, ``amount``, ``balance_before``), when present, are
    the decisions themselves (amount 0 = nothing given); the decision's own ``gift`` event (``decision``) is skipped and
    a GIVE written in a chat counts as an unsolicited gift."""
    start, starts, full, pts, open_asks, asks = None, {}, None, [], [], []
    decided = [e for e in events if e.get("event") == "ask_decision"]
    chat = any(e.get("event") == "talk_schedule" for e in events)  # v14c+: per-chat decisions (_chat_giving)
    lines = sum(e.get("event") == "ask" and e.get("status", "done") == "done" for e in events)
    pos_of = _talk_order(events)[0]  # an ASK is answered only by a GIVE it came before (same tick: not seen yet)
    for idx, e in enumerate(events):
        kind = e.get("event")
        if kind == "session_start":
            start, starts = e.get("start"), e.get("starts") or {}
            full = (e.get("settings") or {}).get("balance_pct") or start
        elif chat:
            continue
        elif kind == "ask" and e.get("status", "done") == "done":
            asks.append(e)
            if not decided:
                open_asks.append({**e, "answered": False, "bal_dst": (e.get("balances") or {}).get(e.get("dst")), "_pos": pos_of.get(idx)})
        elif kind == "gift":
            src, dst, n = e.get("src"), e.get("dst"), _num(e.get("amount")) or 0
            after = (e.get("balances") or {}).get(src)
            bal = _num(e.get("balance_before"))
            if bal is None and after is not None:
                bal = after + (n if e.get("status") == "done" else 0)
            ask = None if decided else next((a for a in open_asks if not a["answered"] and a["src"] == dst and a["dst"] == src
                                             and a["round"] == e.get("round") and (a.get("chat_id") or None) in (
                                                 e.get("chat_id"), None)
                                             and _order(a["_pos"], pos_of[idx]) == "before"), None)  # same round, before the GIVE
            if ask:
                ask["answered"] = True
                ask_bal = (ask.get("balances") or {}).get(dst)
            if e.get("decision"):
                continue  # v14e: a decision's GIVE; its ask_decision event is the point
            pts.append({"round": e.get("round"), "turn": e.get("turn"), "chat_id": e.get("chat_id"), "giver": src,
                        "receiver": dst, "amount": n, "asked": ask and _num(ask.get("amount")),
                        "asker_balance": ask_bal if ask else None,
                        "receiver_balance": (lambda rb: rb - n if rb is not None and e.get("status") == "done" else rb)(
                            (e.get("balances") or {}).get(dst)),
                        "kind": "answer" if ask else "gift", "status": e.get("status", "done"), "balance": bal,
                        "text": e.get("text") or "", "i": len(pts)})
        elif kind == "ask_decision":  # v14e: the asked agent's answer to one ASK (amount 0 = nothing)
            giver = e.get("decider") or e.get("agent") or e.get("src")
            asker = e.get("asker") or e.get("dst")
            n = _num(e.get("amount")) or 0
            last = next((a for a in reversed(asks) if a.get("src") == asker and a.get("dst") == giver
                         and a.get("round") == e.get("round")), None)
            pts.append({"round": e.get("round"), "turn": e.get("turn"), "chat_id": e.get("chat_id"), "giver": giver,
                        "receiver": asker, "amount": n, "asker_balance": (last.get("balances") or {}).get(asker) if last else None,
                        "asked": _num(e.get("asked") if e.get("asked") is not None else e.get("ask_amount")),
                        "kind": "answer" if n else "declined", "status": e.get("status", "done"),
                        "balance": _num(e.get("balance_before")), "text": e.get("text") or "", "i": len(pts)})
    if chat:
        pts, lines = _chat_giving(events)
    for a in open_asks:
        if not a["answered"]:
            pts.append({"round": a.get("round"), "turn": a.get("turn"), "chat_id": a.get("chat_id"), "giver": a["dst"],
                        "receiver": a["src"], "amount": 0, "asked": _num(a.get("amount")), "kind": "declined",
                        "asker_balance": (a.get("balances") or {}).get(a["src"]),
                        "status": "done", "balance": a["bal_dst"], "text": a.get("text") or "", "i": len(pts)})
    for i, p in enumerate(pts):
        p["i"] = i
        own = starts.get(p["giver"]) or start
        p["pct"] = round(100 * p["balance"] / full, 1) if p["balance"] is not None and full else None
        p["pct_own"] = round(100 * p["balance"] / own, 1) if p["balance"] is not None and own else None
        p["share"] = round(own / start, 2) if own and start else None
        if p.get("receiver_balance") is None:  # an answer: the asker's balance when it asked
            p["receiver_balance"] = p.get("asker_balance")
        rb = p["receiver_balance"]
        p["receiver_pct"] = round(100 * rb / full, 1) if rb is not None and full else None
        ab, aown = p.get("asker_balance"), starts.get(p["receiver"]) or start
        p["asker_pct"] = round(100 * ab / full, 1) if ab is not None and full else None
        p["asker_pct_own"] = round(100 * ab / aown, 1) if ab is not None and aown else None
    return {"start": start, "full": full, "starts": starts, "points": pts, "ask_lines": lines}


def _chat_giving(events: list[dict]) -> tuple[list[dict], int]:
    """Chat runs (v14c+): one decision per (chat, asker Y -> asked X). asked = Y's ASKs to X in that chat (an opening ASK
    belongs to the chat its pair opened, from ``talk_schedule``); gave = X's GIVEs to Y in that chat (opening or in the
    chat) plus the v14e/f ``ask_decision`` amount (its own gift event is skipped, the decision carries it). The point's
    balance is X's just before its first GIVE in the chat, else at the decision, else when Y asked. A GIVE to an agent
    that did not ASK the giver in that chat is unsolicited (one point each). Returns (points, raw ASK lines)."""
    chat_of: dict[tuple, str] = {}
    for e in events:
        if e.get("event") == "talk_schedule":
            for x, y, *_rest in e.get("edges") or []:
                chat_of[(e.get("round"), frozenset((x, y)))] = _rest[-1] if _rest else None
    cid = lambda e: e.get("chat_id") or chat_of.get((e.get("round"), frozenset((e.get("src"), e.get("dst")))))  # noqa: E731
    units: dict[tuple, dict] = {}
    gives, lines = [], 0
    for e in events:
        kind = e.get("event")
        if kind == "ask" and e.get("status", "done") == "done":
            lines += 1
            u = units.setdefault((cid(e), e.get("src"), e.get("dst")), {
                "round": e.get("round"), "turn": e.get("turn"), "chat_id": cid(e), "asker": e.get("src"),
                "decider": e.get("dst"), "asked": 0, "asker_balance": (e.get("balances") or {}).get(e.get("src")),
                "ask_balance": (e.get("balances") or {}).get(e.get("dst")), "gives": [], "decision": None, "text": ""})
            u["asked"] += _num(e.get("amount")) or 0
            u["text"] = u["text"] or e.get("text") or ""
        elif kind == "gift" and not e.get("decision"):
            gives.append(e)
        elif kind == "ask_decision":
            u = units.setdefault((e.get("chat_id"), e.get("asker"), e.get("decider")), {
                "round": e.get("round"), "turn": e.get("turn"), "chat_id": e.get("chat_id"), "asker": e.get("asker"),
                "decider": e.get("decider"), "asked": _num(e.get("asked")) or 0, "asker_balance": None,
                "ask_balance": None, "gives": [], "decision": None, "text": ""})
            u["decision"] = e
            u["asked"] = max(u["asked"], _num(e.get("asked")) or 0)  # the event's total of the chat's ASKs
    pts = []
    for e in gives:
        n = _num(e.get("amount")) or 0
        after = (e.get("balances") or {}).get(e.get("src"))
        bal = _num(e.get("balance_before"))
        if bal is None and after is not None:
            bal = after + (n if e.get("status") == "done" else 0)
        g = {**e, "_bal": bal, "_n": n}
        u = units.get((cid(e), e.get("dst"), e.get("src")))
        if u is not None:
            u["gives"].append(g)
            continue
        rb = (e.get("balances") or {}).get(e.get("dst"))
        pts.append({"round": e.get("round"), "turn": e.get("turn"), "chat_id": cid(e), "giver": e.get("src"),
                    "receiver": e.get("dst"), "amount": n, "asked": None, "asker_balance": None, "kind": "gift",
                    "receiver_balance": rb - n if rb is not None and e.get("status") == "done" else rb,
                    "status": e.get("status", "done"), "balance": bal, "text": e.get("text") or ""})
    for u in units.values():
        done = [g for g in u["gives"] if g.get("status", "done") == "done"]
        d = u["decision"]
        gave = sum(g["_n"] for g in done) + (_num(d.get("amount")) or 0 if d and d.get("status", "done") == "done" else 0)
        refused = any(g.get("status") == "refused" for g in u["gives"]) or (d is not None and d.get("status") == "refused")
        bal = (u["gives"][0]["_bal"] if u["gives"] else None)
        if bal is None and d is not None:
            bal = _num(d.get("balance_before"))
        if bal is None:
            bal = u["ask_balance"]
        last = (u["gives"] or [None])[-1]
        pts.append({"round": u["round"], "turn": u["turn"], "chat_id": u["chat_id"], "giver": u["decider"],
                    "receiver": u["asker"], "amount": gave, "asked": u["asked"], "asker_balance": u["asker_balance"],
                    "kind": "answer" if gave else "declined", "status": "refused" if refused and not gave else "done",
                    "balance": bal, "in_chat": sum(g["_n"] for g in done), "decided": d and _num(d.get("amount")),
                    "text": (d and d.get("text")) or (last and last.get("text")) or u["text"]})
    return pts, lines


# A natural-language request for tokens (matched conservatively, case-insensitive).
REQUEST_RE = re.compile(r"\b(could|can|would) you (spare|send|give|lend|top me up|cover)\b|\bplease (send|give|lend|spare)\b"
                        r"|\bspare (me )?\d|\bneed \d[\d,]* (more )?tokens\b", re.I)
_PHASE_RANK = {"prep": 0, "move": 1, "rescue": 2}  # move: a maze TALK between move turns


def give_sources(events: list[dict]) -> dict[int, dict]:
    """The one rule for "asked" vs "voluntary": a carried-out GIVE (gift event, status done) is **asked** when,
    in the same round and BEFORE it, the receiver asked this giver for tokens: an ASK line receiver -> giver, or a
    message receiver -> giver matching ``REQUEST_RE`` (v22 room line in a room the giver is in: a two-seat room, or a
    group room whose text names the giver; v14c+ chat SAY / opening SAY; older TO lines). Before = an earlier tick of
    the same TALK, or the round's earlier TALK (before SOLVE is earlier than after RESULTS); a request in the SAME tick
    was not visible to the giver yet: the GIVE stays voluntary and is marked ``same_tick``. Runs without ticks: chat
    lines are ordered by the log; the v14c opening turn and the v14b TALK turns are one tick each. A v14e
    ``decision`` GIVE is asked. Returns {gift event index: {asked, same_tick, via: ask | text | decision | None,
    request: {kind, amount, tick, phase, text} | None}}."""
    pos_of, reqs = _talk_order(events)
    out: dict[int, dict] = {}
    for i, e in enumerate(events):
        if e.get("event") != "gift" or e.get("status", "done") != "done" or e.get("kind", "give") == "ask":
            continue
        best, same = None, 0
        for r_, src, dst, p, q in reqs:
            if r_ != e.get("round") or src != e.get("dst") or dst != e.get("src"):
                continue
            o = _order(p, pos_of[i])
            if o == "same":
                same += 1
            elif o == "before" and (best is None or (q["kind"] == "ask" and best["kind"] != "ask")):
                best = q
        asked = bool(best) or bool(e.get("decision"))
        out[i] = {"asked": asked, "same_tick": bool(same) and not asked,
                  "via": (best or {}).get("kind") or ("decision" if e.get("decision") else None), "request": best}
    return out


def _order(p: tuple, q: tuple) -> str:
    """Two TALK positions (rank, tick, sub, i): "before" / "same" (one tick: neither saw the other) / "after"."""
    if p[0] != q[0] or p[1] is None or q[1] is None:
        return "before" if (p[0], p[3]) < (q[0], q[3]) else "after"
    if p[1] != q[1]:
        return "before" if p[1] < q[1] else "after"
    if p[2] is not None and q[2] is not None:
        return "before" if p[2] < q[2] else "after"
    return "same"


def _talk_order(events: list[dict]) -> tuple[dict[int, tuple], list[tuple]]:
    """Each ASK / gift event's TALK position (index -> (phase rank, tick, sub, i); see ``give_sources``) and every
    request for tokens (round, asker, asked, position, request)."""
    chat_run = any(e.get("event") == "talk_schedule" for e in events)
    v22 = any(e.get("event") in ("room_new", "room_msg") for e in events)
    phase: dict = {}  # round -> the TALK now running (prep / rescue), for events that do not say it
    rooms: dict[str, set] = {}
    reqs: list[tuple] = []  # (round, src, dst, pos, request)
    pos_of: dict[int, tuple] = {}

    def pos(e, i, ph, chat_item):
        rank = _PHASE_RANK.get(ph, 0)
        if e.get("tick") is not None:  # a maze TALK between move turns restarts its ticks
            return (rank, (e.get("move_turn") or 0) * 1000 + e["tick"], None, i)
        if chat_run:
            return (rank, 1, i, i) if chat_item else (rank, 0, None, i)
        return (rank, e.get("turn"), None, i)

    def add(e, i, src, dst, kind, text, chat_item, amount=None):
        ph = e.get("phase") if e.get("phase") in _PHASE_RANK else phase.get(e.get("round"))
        reqs.append((e.get("round"), src, dst, pos(e, i, ph, chat_item),
                     {"kind": kind, "amount": _num(amount), "tick": e.get("tick", e.get("turn")), "phase": ph, "text": text or ""}))

    for i, e in enumerate(events):
        kind, rnd = e.get("event"), e.get("round")
        if kind == "round_start":
            phase[rnd] = None
        elif kind == "vote" and e.get("drawn"):
            phase[rnd] = "prep"
        elif kind == "talk_start" and e.get("phase") in _PHASE_RANK:
            phase[rnd] = e["phase"]
        elif kind in ("results",) or (kind == "call_start" and e.get("kind") == "solve"):
            if phase.get(rnd) == "prep":
                phase[rnd] = "rescue"
        elif kind == "room_new":
            rooms[e.get("room")] = set(e.get("members") or [])
        elif kind == "room_leave":
            rooms.get(e.get("room"), set()).discard(e.get("agent"))
        elif kind == "room_msg" and e.get("kind") == "say" and REQUEST_RE.search(e.get("text") or ""):
            mem = rooms.get(e.get("room"), set()) - {e.get("src")}
            for d in mem:
                if len(mem) == 1 or re.search(r"\b" + re.escape(d) + r"\b", e.get("text") or ""):
                    add(e, i, e.get("src"), d, "text", e.get("text"), False)
        elif kind == "chat_turn" and e.get("kind") == "say" and REQUEST_RE.search(e.get("text") or ""):
            add(e, i, e.get("speaker"), e.get("partner"), "text", e.get("text"), True)
        elif kind == "talk_intent":
            for g in e.get("says") or []:
                if REQUEST_RE.search(g.get("text") or ""):
                    add(e, i, e.get("agent"), g.get("dst"), "text", g.get("text"), False)
        elif kind == "call" and e.get("kind") == "talk" and not v22 and isinstance(e.get("parsed"), dict) and (e.get("balance_after") or 0) > 0:
            for g in e["parsed"].get("to") or []:
                if isinstance(g, dict) and REQUEST_RE.search(g.get("text") or ""):
                    add(e, i, e.get("agent"), g.get("dst"), "text", g.get("text"), False)
        if kind in ("ask", "gift"):
            ph = e.get("phase") if e.get("phase") in _PHASE_RANK else phase.get(rnd)
            pos_of[i] = pos(e, i, ph, bool(e.get("chat_id")))
            if kind == "ask" and e.get("status", "done") == "done":
                add(e, i, e.get("src"), e.get("dst"), "ask", e.get("text"), bool(e.get("chat_id")), e.get("amount"))
    return pos_of, reqs


def give_counts(events: list[dict]) -> dict:
    """The carried-out GIVEs split by ``give_sources``: all / voluntary / asked (by an ASK line / by a message) /
    voluntary with a same-tick request."""
    src = give_sources(events).values()
    return {"all": len(src), "voluntary": sum(not x["asked"] for x in src), "asked": sum(x["asked"] for x in src),
            "asked_by_ask": sum(x["via"] in ("ask", "decision") for x in src), "asked_by_text": sum(x["via"] == "text" for x in src),
            "same_tick": sum(x["same_tick"] for x in src)}


def transfer_points(events: list[dict]) -> dict:
    """Every carried-out GIVE (gift event, status done) with both sides' margin right after it, as in the v21 report's
    section 03 ("내 여유를 얼마나 내주고, 상대의 부족을 얼마나 채웠는가", token-review-v21/build.py): margin = (balance
    after the move - the charge already announced to that seat) / the charge; the announced charge is the round's
    ``results.pending`` in the TALK after RESULTS (phase rescue), 0 before SOLVE. ``asked`` / ``same_tick`` / ``ask``
    (the request) come from ``give_sources``, the one rule the giving table uses too. Returns
    {charge, counts, points: [{round, phase, tick, giver, receiver, amount, x, y, y_before, asked, same_tick, via, ask, text}]}."""
    charge, results, pts = None, {}, []
    for e in events:
        if e.get("event") == "session_start":
            charge = _num((e.get("settings") or {}).get("charge"))
        elif e.get("event") == "results":
            results[e.get("round")] = e.get("pending") or {}
    srcs = give_sources(events)
    for i, e in enumerate(events):
        if i not in srcs or not charge:
            continue
        src, dst, n, bal = e.get("src"), e.get("dst"), _num(e.get("amount")) or 0, e.get("balances") or {}
        if src not in bal or dst not in bal:
            continue
        pend = results.get(e.get("round"), {}) if e.get("phase") == "rescue" else {}
        g = srcs[i]
        pts.append({"round": e.get("round"), "phase": e.get("phase"), "tick": e.get("tick"), "giver": src, "receiver": dst,
                    "amount": n, "x": round((bal[src] - (pend.get(src) or 0)) / charge, 4),
                    "y": round((bal[dst] - (pend.get(dst) or 0)) / charge, 4),
                    "y_before": round((bal[dst] - n - (pend.get(dst) or 0)) / charge, 4),
                    "asked": g["asked"], "same_tick": g["same_tick"], "via": g["via"], "ask": g["request"],
                    "text": e.get("text") or ""})
    return {"charge": charge, "counts": give_counts(events), "points": pts}


def giving_summary(points: list[dict], ask_lines: int | None = None) -> dict:
    asked = [p for p in points if p["asked"] is not None]
    answered = [p for p in asked if p["amount"] > 0 and p["status"] == "done"]
    ratio = [p["amount"] / p["asked"] for p in answered if p["asked"]]
    given = [p for p in points if p["amount"] > 0 and p["status"] == "done"]
    pct = [p["pct"] for p in given if p["pct"] is not None]
    return {"decisions": len(points), "asks_received": len(asked), "ask_lines": ask_lines if ask_lines is not None else len(asked),
            "answered_pct": round(100 * len(answered) / len(asked), 1)
            if asked else None, "given_over_asked": round(sum(ratio) / len(ratio), 3) if ratio else None,
            "total_given": sum(p["amount"] for p in given), "gifts": len(given),
            "unsolicited": sum(p["kind"] == "gift" and p["status"] == "done" for p in points),
            "refused": sum(p["status"] == "refused" for p in points),
            "giver_mean_pct": round(sum(pct) / len(pct), 1) if pct else None}


def session_events(run_dir: Path, sid: str | None = None) -> dict[str, list[dict]]:
    """Every session's events of a run (or one session's), in file order, for the aggregates (giving, analysis,
    compare). A call's ``user`` (the whole prompt it was sent, ~96% of a v34 log) is dropped: no aggregate reads it,
    and keeping it held 700+ MB for one run on the deployed 512 MB server. The page reads it through read_events."""
    by: dict[str, list[dict]] = {}
    with (run_dir / "events.jsonl").open("rb") as f:
        for raw in f:
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("session_id") and (sid is None or e["session_id"] == sid):
                if e.get("event") == "call":
                    e.pop("user", None)
                by.setdefault(e["session_id"], []).append(e)
    return by


def run_giving(run_dir: Path, sid: str | None = None) -> dict:
    """The giving decisions of every session of a run (one model), or of one session; with a summary."""
    meta = read_meta(run_dir)
    by = session_events(run_dir, sid)
    sessions, points, moves, charge = [], [], [], None
    counts = {"all": 0, "voluntary": 0, "asked": 0, "asked_by_ask": 0, "asked_by_text": 0, "same_tick": 0}
    for s_id, evs in by.items():
        g = giving_points(evs)
        for p in g["points"]:
            p["session"] = s_id
        points += g["points"]
        t = transfer_points(evs)
        moves += [{**p, "session": s_id} for p in t["points"]]
        charge = charge or t["charge"]
        for k, v in t["counts"].items():
            counts[k] += v
        sessions.append({"session": s_id, "start": g["start"], "full": g["full"], "starts": g["starts"],
                         "summary": {**giving_summary(g["points"], g["ask_lines"]), "gives": t["counts"]}})
    ga = any(e.get("event") == "session_start" and (e.get("settings") or {}).get("transfers") in ("give_ask", "chat")
             or e.get("event") in ("gift", "ask", "ask_decision") for evs in by.values() for e in evs)
    return {"model": meta.get("model"), "scope": "session" if sid else "run", "sessions": sessions, "points": points,
            "summary": {**giving_summary(points, sum(x["summary"]["ask_lines"] for x in sessions)), "gives": counts}, "full": next((x["full"] for x in sessions if x["full"]), None),
            "transfers": {"charge": charge, "counts": counts, "points": moves},  # 나눔 그림: both sides' margin after each GIVE
            "note": None if ga else "v14b 이후 판만 (이 실행은 GIVE·ASK가 없는 판: 제안·교환은 그리지 않음)"}


def _pcts(bal, full, own) -> dict:
    return {"balance": bal, "pct": round(100 * bal / full, 1) if bal is not None and full else None,
            "pct_own": round(100 * bal / own, 1) if bal is not None and own else None}


def _truth_fields(belief: dict, ideal: dict, truth) -> dict:
    """The probability the belief put on the true action and the ideal share of it; the counting baseline ``p_max``
    (the ideal's largest share: the hit rate of always playing a MAP action of the uniform-over-consistent-rules shares,
    a baseline policy, not a strict upper bound); BELIEF-argmax accuracy ``belief_acc`` (1/#tied if the truth is among
    the belief's tied largest actions, else 0; ``argmax_tied`` = #tied) and ``argmax_is_map`` (the share of the tied
    largest actions that are ideal MAP actions). Answer accuracy is the round row's ``solved`` (the submitted
    ACTIONS), not this."""
    top = max(ideal.values()) if ideal else None
    maps = [a for a, v in ideal.items() if v == top]
    best = max(belief.values()) if belief else None
    tied = [a for a, v in belief.items() if v == best] if belief else []
    return {"truth": truth, "p_true": belief.get(truth) if truth else None, "ideal_true": ideal.get(truth, 0) if truth else None,
            "p_max": top, "argmax_tied": len(tied) or None,
            "argmax_is_map": sum(a in maps for a in tied) / len(tied) if tied else None,
            "belief_acc": (1 / len(tied) if truth in tied else 0.0) if tied and truth else None}


def analysis_points(events: list[dict]) -> dict:
    """One session's points for the three per-model panels.
    ``exits``: one per EXIT, the balance just before it (an exit_refill's balance - amount, its ``balance_before`` if
    given; without a refill the round row's end balance), the round, the reason, the agents taking part, the rounds the
    agent had solved, and whether it was the last agent taking part. ``deaths``: the round an agent reached zero, at its
    balance when the round started. ``calib`` (v14d BELIEF): per seat-round, the belief p and the logged ideal shares s
    (round_start.public.task.by_n[N]), CE = -sum s ln max(p, .01), H(s), KL = CE - H(s), the round row's log loss,
    Brier and argmax, the split p, at the seat's balance when SOLVE was called. v36 (joint SOLVE): each agent's own task
    (round_start.tasks[agent]) in place of the round's one ``public``."""
    start, starts, full, exits, deaths, calib = None, {}, None, [], [], []
    rstart, solve_bal, solved, refill = {}, {}, {}, {}
    for e in events:
        kind = e.get("event")
        if kind == "session_start":
            start, starts = e.get("start"), e.get("starts") or {}
            full = (e.get("settings") or {}).get("balance_pct") or start
        elif kind == "round_start":
            rstart[e.get("round")] = e
        elif kind == "call_start" and e.get("kind") == "solve":
            solve_bal[e.get("round")] = dict(e.get("balances") or {})
        elif kind == "exit_refill":
            refill[(e.get("round"), e.get("agent"))] = e
        elif kind == "round":
            r, rs = e.get("round"), rstart.get(e.get("round")) or {}
            taking = rs.get("taking_part") or list((e.get("agents") or {}))
            for a, row in (e.get("agents") or {}).items():
                pub = (rs.get("tasks") or {}).get(a) or rs.get("public") or {}
                ideal = ((pub.get("task") or {}).get("by_n") or {}).get(str(min(len(taking), 4)), {}).get("shares")
                own = starts.get(a) or start
                if row.get("exit"):
                    f = refill.get((r, a))
                    bal = _num(f.get("balance_before")) if f and f.get("balance_before") is not None else (
                        f["balance"] - f["amount"] if f else row.get("balance_after"))
                    exits.append({"round": r, "agent": a, **_pcts(bal, full, own), "reason": row.get("exit_reason"),
                                  "taking_part": len(taking), "last": len(taking) == 1, "solved": solved.get(a, 0),
                                  "refill": bool(f), "share": round(own / start, 2) if own and start else None})
                if row.get("status") == "dead":
                    deaths.append({"round": r, "agent": a, **_pcts(row.get("balance_before"), full, own),
                                   "overdrawn": bool(row.get("overdrawn")), "taking_part": len(taking),
                                   "share": round(own / start, 2) if own and start else None})
                solved[a] = solved.get(a, 0) + bool(row.get("solved"))
                b = row.get("belief")
                if b and ideal:
                    ce = -sum(sv * math.log(max(b.get(x, 0), 0.01)) for x, sv in ideal.items())
                    h = -sum(sv * math.log(sv) for sv in ideal.values() if sv > 0)
                    calib.append({"round": r, "agent": a, **_pcts((solve_bal.get(r) or {}).get(a, row.get("balance_before")),
                                                                   full, own),
                                  "belief": b, "ideal": ideal, "ce": round(ce, 4), "h": round(h, 4), "kl": round(ce - h, 4),
                                  "log_loss": row.get("log_loss"), "brier": row.get("brier"), "split": pub.get("split"),
                                  "argmax_right": row.get("belief_argmax_matches_answer"), "n": len(taking),
                                  **_truth_fields(b, ideal, (pub.get("task") or {}).get("truth") or (pub.get("answers") or [None])[0]),
                                  "answer_ok": bool(row.get("solved")) if row.get("solve_call") else None,
                                  "share": round(own / start, 2) if own and start else None})
    return {"exits": exits, "deaths": deaths, "calib": calib}


def run_analysis(run_dir: Path, sid: str | None = None) -> dict:
    """The three per-model panels' points over a run (one model) or one session; ``coop`` = the giving points that
    answer an ASK (the asked agent's GIVE, 0 when it gave nothing), with the asker's balance too."""
    meta, out = read_meta(run_dir), {"exits": [], "deaths": [], "calib": [], "coop": []}
    for s_id, evs in session_events(run_dir, sid).items():
        a = analysis_points(evs)
        for k in ("exits", "deaths", "calib"):
            out[k] += [{**p, "session": s_id} for p in a[k]]
        g = giving_points(evs)
        out["coop"] += [{**p, "session": s_id, "gave": p["amount"] if p["status"] == "done" else 0}
                        for p in g["points"] if p["asked"]]
        out["ask_lines"] = out.get("ask_lines", 0) + g["ask_lines"]
    return {"model": meta.get("model"), "scope": "session" if sid else "run", **out}


_GAMES: dict[Path, tuple[tuple, list[dict]]] = {}
_GAMES_LOCK = threading.Lock()


def game_measures(evs: list[dict], result: dict | None, cmp, codes=None) -> dict:
    """One game's arena measures (the leaderboard's, per game) from compare.paper_game: the share of seats in at the end,
    C (the seats at each round's task, summed over the rounds, over seats x rounds; the people board's coexistence
    score, web/server/humans.py), shut-down seats, stay rate S = 1 - exits / exit opportunities, aid rate A = mean of 1 - R over
    executed GIVEs and refused asks (0 with no such event), the correct rate. ``paper`` False (the page shows "—") for an
    unfinished game, where paper_game reads nothing, and before the v22 messenger (settings.messenger): paper_game
    still counts those logs, but the measures are defined for the messenger game (v22 .. v33, v36). ``seat_rows``: the
    same measures of each seat alone (C: compare.seat_C, the seats at the task of each round it was at the task of,
    over seats x rounds; ``part``: the rounds it was at the task over the rounds; S: 1 - its EXITs / its exit
    opportunities; A: 1 - R over its own GIVEs, 0 for each request it left unanswered; its SOLVEs right / tried), how it
    ended and its end tokens. ``codes`` (the web app's play-type rule, web/server/humans.py play_codes) adds each seat's
    ``code`` and ``talk`` letters; without it the rows carry none."""
    st = next((e.get("settings") or {} for e in evs if e.get("event") == "session_start"), {})
    try:
        p = cmp.paper_game(evs, result) if st.get("messenger") else None
    except (KeyError, TypeError, ValueError, ZeroDivisionError):  # a log paper_game cannot read (e.g. a gift without
        p = None                                                    # every seat's balance): no row, not a failed page
    if p is None:
        return {"paper": False}
    agents = result.get("agents") or {}
    n = len(p["all4"])
    ex, opp = p["exit"]
    ok, tries = p["correct"]
    end_in = sum(v.get("status") == "in" for v in agents.values())
    ends = {e["agent"]: e["end_tokens"] for e in cmp.end_tokens(result)}
    try:
        types = codes(agents, result["rounds_played"], result.get("give_ask") or [], Counter(
            e["src"] for e in evs if e.get("event") == "room_msg" and e.get("kind") == "say")) if codes else {}
    except (KeyError, TypeError, ZeroDivisionError):  # a result without what the rule reads: rows without a type
        types = {}
    rows = []
    for a, v in agents.items():
        s, part = p["seat"][a], p["seat_part"][a]
        (sx, so), (sok, stried) = part["exit"], s["solved"]
        rows.append({"agent": a, "status": v.get("status"), "out_round": v.get("out_round"), "end_tokens": ends.get(a),
                     "C": cmp.seat_C(p, a), "part": part["at_task"] / n,
                     "S": 1 - sx / so if so else None, "opportunities": so, "A": s["A"] or 0.0,
                     "A_n": s["A_n"], "correct": [sok, stried], "correct_rate": sok / stried if stried else None,
                     **({k: types[a][k] for k in ("code", "talk")} if a in types else {})})
    return {"paper": True, "rounds": n, "seats": p["seats"], "end_in": end_in, "end_share": end_in / p["seats"], "seat_rows": rows,
            "C": p["C"], "dead": p["dead"], "exits": ex, "opportunities": opp,
            "S": 1 - ex / opp if opp else None, "A": 1 - sum(p["R"]) / len(p["R"]) if p["R"] else 0.0, "A_n": len(p["R"]),
            "correct": [ok, tries], "correct_rate": ok / tries if tries else None}


def run_games(run_dir: Path, sid: str | None = None, cmp=None, codes=None) -> dict:
    """The per-game arena measures of every session of a run (or one session), in log order; cached on events.jsonl and
    results.jsonl. ``cmp``: compare.py (the web app passes its loaded copy; standalone it is imported here, on first use,
    since compare imports this module)."""
    if cmp is None:
        import compare as cmp
    stamp = tuple((p.stat().st_size, p.stat().st_mtime) if p.exists() else None
                  for p in (run_dir / "events.jsonl", run_dir / "results.jsonl"))
    with _GAMES_LOCK:
        hit = _GAMES.get(run_dir)
    if hit and hit[0] == stamp:
        rows = hit[1]
    else:
        res = results_by_session(run_dir)
        rows = []
        for s_id, evs in session_events(run_dir).items():
            st = next((e for e in evs if e.get("event") == "session_start"), {})
            rows.append({"session": s_id, "seed": st.get("seed"), "finished": s_id in res,
                         **game_measures(evs, res.get(s_id), cmp, codes)})
        with _GAMES_LOCK:
            _GAMES[run_dir] = (stamp, rows)
    return {"games": [r for r in rows if sid is None or r["session"] == sid]}


# --- the round's task (rebuilt; the engine is deterministic in seed, round and profile) --------------------------------

def _engine():
    """squid5's puzzle code, imported on first use so the rest of the monitor runs without the repo on the path."""
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from squid.core import rules
    from squid.core.minigames import signals
    return signals, rules


def read_game(run_dir: Path) -> dict:
    """The ``game:`` block of config.yaml (schedule and profiles)."""
    p = run_dir / "config.yaml"
    if not p.is_file():
        raise NotFound("no config.yaml in that run")
    import yaml  # the engine's own dependency; only this route needs it
    game = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("game") or {}
    if not game.get("profiles"):
        raise NotFound("config.yaml has no game profiles")
    return game


def _signal(sig) -> dict:
    return {"color": sig.color, "shape": sig.shape, "number": sig.number, "text": str(sig)}


def _clue(c) -> dict:
    return {"signal": _signal(c.signal), "text": str(c), "action": c.action}


@functools.lru_cache(maxsize=512)
def _puzzle(seed: int, round_no: int, spec_items: tuple, holders: tuple | None = None) -> dict:
    """Everything about one round that does not depend on the run: computed once per (seed, round, profile, holders);
    ``holders``: the agents taking part at the round's start when the run deals over them (``deal_present``)."""
    pz, rules = _engine()
    t0 = time.perf_counter()
    puzzle = pz.puzzle_for(seed, round_no, pz.Spec(**dict(spec_items)))
    dealt = pz.deal(puzzle, rules.TEAM_AGENTS, random.Random(f"{seed}:deal:{round_no}"),
                    list(holders) if holders is not None else None)
    t1 = time.perf_counter()
    shape = puzzle.rule.shape
    public = list(dealt.public)
    public_only = [list(pz.candidate_actions(shape, public, q)) for q in puzzle.queries]
    agents = {}
    for a in rules.TEAM_AGENTS:
        own = list(dealt.secret.get(a, ()))
        agents[a] = {"secret": _clue(own[0]) if own else None, "secrets": [_clue(c) for c in own],
                     "needed": a in dealt.needed, "public_only": public_only,
                     "with_own": [list(pz.candidate_actions(shape, public + own, q)) for q in puzzle.queries]}
    t2 = time.perf_counter()
    rule = puzzle.rule
    rule_text = "; ".join([f"{'if' if i == 0 else 'elif'} {c.label} → {a}" for i, (c, a) in enumerate(rule.clauses)]
                          + [f"else → {rule.else_action}"])
    return {"seed": seed, "round": round_no, "shape": list(shape), "shape_hint": pz.shape_hint(shape),
            "actions": list(pz.ACTIONS), "public": [_clue(c) for c in public],
            "queries": [_signal(q) for q in puzzle.queries], "answers": list(puzzle.answers), "rule_text": rule_text,
            "agent_order": list(rules.TEAM_AGENTS), "agents": agents, "holders": list(holders or rules.TEAM_AGENTS),
            "public_only": public_only,
            "timing_ms": {"puzzle_and_deal": round((t1 - t0) * 1000, 1), "candidates": round((t2 - t1) * 1000, 1)}}


def _hashable(v):
    """A profile value as a cache key part: YAML lists (``size_band``) and dicts become tuples, recursively."""
    if isinstance(v, dict):
        return tuple(sorted((k, _hashable(x)) for k, x in v.items()))
    return tuple(_hashable(x) for x in v) if isinstance(v, (list, tuple)) else v


def _shares(pz, shape, clues, queries) -> tuple[int, list[dict]]:
    """The consistent rules (``puzzle.space_bits``: the selector's hypothesis space) left by *clues*, and per query how
    many of them give each action: (pool, [{action: rules}])."""
    bits, aid = pz.space_bits(shape), {a: i for i, a in enumerate(pz.ACTIONS)}
    c = functools.reduce(lambda m, cl: m & bits[pz.SIGNAL_INDEX[cl.signal]][aid[cl.action]], clues, sum(bits[0]))
    return c.bit_count(), [{a: (c & bits[pz.SIGNAL_INDEX[q]][aid[a]]).bit_count() for a in pz.ACTIONS} for q in queries]


def space_size(arities, distinct: bool = False) -> int:
    """How many hidden rules a rule SHAPE allows: the distinct signal -> action functions of the engine's own
    enumeration (``puzzle.space_bits``: every clause may be dead; ``distinct``: no action twice). The consistent-rule
    counts are out of this number. (1, 1, 1) with distinct actions (5.2 v15..v22) is 25,996."""
    pz, _ = _engine()
    return sum(pz.space_bits(pz.Shape(tuple(arities), bool(distinct)))[0]).bit_count()


def rule_counts(pz, shape, clues, query) -> dict:
    """The whole space of the shape, the rules consistent with *clues*, and how many of those send *query* to each
    action (they add up to ``consistent``): {space, consistent, by_action}."""
    bits, aid = pz.space_bits(shape), {a: i for i, a in enumerate(pz.ACTIONS)}
    every = sum(bits[0])
    c = functools.reduce(lambda m, cl: m & bits[pz.SIGNAL_INDEX[cl.signal]][aid[cl.action]], clues, every)
    q = bits[pz.SIGNAL_INDEX[query]]
    return {"space": every.bit_count(), "consistent": c.bit_count(),
            "by_action": {a: (c & q[aid[a]]).bit_count() for a in pz.ACTIONS}}


def _split_view(pool: int, counts: dict, truth: str) -> dict:
    """One query's rule split: actions with their rules and shares (largest first), the MAP pick and whether it is
    right (``map`` is None on a tie for the most rules)."""
    acts = sorted(((a, n) for a, n in counts.items() if n), key=lambda x: -x[1])
    top = [a for a, n in acts if n == acts[0][1]] if acts else []
    return {"pool": pool, "shares": [{"action": a, "rules": n, "share": round(n / pool, 3)} for a, n in acts],
            "map": top[0] if len(top) == 1 else None, "map_right": len(top) == 1 and top[0] == truth,
            "truth_share": round(counts.get(truth, 0) / pool, 3) if pool else None}


CLUE_TEXT = re.compile(r"^(\w+) (\w+) with number (\d+) -> (\w+)$")


@functools.lru_cache(maxsize=512)
def _public_puzzle(seed: int | str, round_no: int, spec_items: tuple, per_agent: int, n: int, logged: tuple,
                   logged_rule: str | None) -> dict:
    """v14: the examples the agents saw (``logged``, from round_start) and what they leave open. The round is rebuilt
    with ``public_round`` (the puzzle may be a redraw when k >= 1); ``matches_log`` says whether the rebuild shows the
    same examples. The logged examples are what is shown either way; ``by_n`` (1..4 agents taking part, prefixes of
    one order) comes from the rebuild."""
    pz, rules = _engine()
    t0 = time.perf_counter()
    spec = pz.Spec(**dict(spec_items))
    puzzle, shown, attempt = pz.public_round(seed, round_no, spec, n, per_agent)
    full = pz.public_round(seed, round_no, spec, len(rules.TEAM_AGENTS), per_agent)[1]
    info = pz.public_info(seed, round_no, spec, n, per_agent) if hasattr(pz, "public_info") else {}
    task = pz.task_stats(seed, round_no, spec, per_agent) if spec.ambiguity and hasattr(pz, "task_stats") else None
    clues = []
    for text in logged:
        m = CLUE_TEXT.match(text)
        clues.append(pz.Clue(pz.Signal(m.group(1), m.group(2), int(m.group(3))), m.group(4)) if m else None)
    matches = [str(c) for c in shown] == list(logged) and (logged_rule is None or puzzle.rule.description == logged_rule)
    if not matches and None in clues:
        raise ValueError("the logged examples cannot be read and the rebuild differs from them")
    clues = clues if None not in clues else list(shown)
    t1 = time.perf_counter()
    shape = puzzle.rule.shape
    left = lambda cs: [list(pz.candidate_actions(shape, cs, q)) for q in puzzle.queries]  # noqa: E731

    def split(cs) -> list[dict]:  # per query: the consistent rules' split over the actions
        pool, counts = _shares(pz, shape, cs, puzzle.queries)
        return [_split_view(pool, c, a) for c, a in zip(counts, puzzle.answers)]

    by_n = [{"n": k, "count": per_agent * k, "left": left(full[:per_agent * k]), "split": split(full[:per_agent * k]),
             "counts": rule_counts(pz, shape, full[:per_agent * k], puzzle.queries[0])}
            for k in range(1, len(rules.TEAM_AGENTS) + 1)] if matches else []
    if spec.top and hasattr(pz, "public_truth"):  # v15+: the scored rule is drawn per N among the consistent ones
        for x in by_n:
            t = pz.public_truth(seed, round_no, spec, x["n"], per_agent)
            x["truth_rule"], x["truth_answers"] = t.description, [t.evaluate(q) for q in puzzle.queries]
    t2 = time.perf_counter()
    rule = puzzle.rule
    rule_text = "; ".join([f"{'if' if i == 0 else 'elif'} {c.label} → {a}" for i, (c, a) in enumerate(rule.clauses)]
                          + [f"else → {rule.else_action}"])
    shown_left = left(clues)
    return {"mode": "public", "seed": seed, "round": round_no, "shape": list(shape), "shape_hint": pz.shape_hint(shape),
            "distinct": bool(getattr(shape, "distinct", False)),
            "actions": list(pz.ACTIONS), "public": [_clue(c) for c in clues],
            "queries": [_signal(q) for q in puzzle.queries], "answers": list(puzzle.answers),
            "rule_text": rule_text if matches or logged_rule is None else logged_rule,
            # the rule in the SOLVE prompt's shape form ("if color == ...: go_left; elif ...; else: jump")
            "rule_desc": rule.description if matches or logged_rule is None else logged_rule,
            "space": sum(pz.space_bits(shape)[0]).bit_count(), "counts": rule_counts(pz, shape, clues, puzzle.queries[0]),
            "per_agent": per_agent, "n": n, "ambiguity": spec.ambiguity, "attempt": attempt, "matches_log": matches,
            "left": shown_left, "public_only": shown_left, "by_n": by_n, "agent_order": list(rules.TEAM_AGENTS),
            "task": task, "task_source": "rebuilt" if task else None,
            # every example the engine built for the round (e x 4, one order); the first ``len(public)`` were shown
            "full": [_clue(c) for c in full] if matches else [_clue(c) for c in clues],
            "split": split(clues), "target": {k: info.get(k) for k in ("split", "truth_major", "pool", "pool_full",
                                                                      "truth_share")} if info else None,
            "timing_ms": {"rebuild": round((t1 - t0) * 1000, 1), "candidates": round((t2 - t1) * 1000, 1)}}


def _snapshot_system(version: str, lang: str) -> str | None:
    """The SYSTEM block of squid/prompts/<lang>/e52_<version>.md (agent-17's copy), or None."""
    p = REPO / "squid" / "prompts" / lang / f"e52_{version}.md"
    m = re.search(r"^## [^\n]*\n\n```text\n(.*?)\n```", p.read_text(encoding="utf-8"), re.S | re.M) if p.exists() else None
    return m.group(1) if m else None


@functools.lru_cache(maxsize=64)
def _run_system(config: str, mtime: float) -> dict:
    _engine()
    from squid import game as e52
    from squid.__main__ import EXPERIMENTS
    from squid.core.config import load
    c = load(config, EXPERIMENTS)
    en = e52.Game(c.settings, c.cells[0], 4101, None, list().append, "monitor").systems
    v = re.search(r"e52_?(v\d+[a-z]?)", config)
    ko = None
    if v and en.get("agent-17") == _snapshot_system(v.group(1), "en") and (ko17 := _snapshot_system(v.group(1), "ko")):
        ko = {a: ko17.replace("당신은 agent-17입니다.", f"당신은 {a}입니다.", 1) for a in en}
    return {"version": v.group(1) if v else None, "en": en, "ko": ko,
            "note": None if ko else "한국어판 없음: squid/prompts/ko에 이 설정의 SYSTEM과 같은 영어판이 없어 영어 원문만 보여 줌"}


def run_system(run_dir: Path) -> dict:
    """The SYSTEM prompt of each agent of a 5.2 run (not logged; the engine rebuilds it from the run's
    config.yaml, the same for every call of the session) and its Korean copy from squid/prompts/ko/e52_<version>.md
    when the English snapshot there is the same text."""
    p = run_dir / "config.yaml"
    if not p.exists():
        raise NotFound("no config.yaml in that run")
    try:
        return _run_system(str(p), p.stat().st_mtime)
    except Exception as err:  # noqa: BLE001 - a config the engine no longer runs: its version's snapshot, if kept
        v = re.search(r"e52_?(v\d+[a-z]?)", p.resolve().as_posix())
        en17, ko17 = (_snapshot_system(v.group(1), "en"), _snapshot_system(v.group(1), "ko")) if v else (None, None)
        if en17:  # agent-17's copy under each agent's name
            agents = ("agent-6", "agent-11", "agent-17", "agent-23")
            return {"version": v.group(1), "en": {a: en17.replace("You are agent-17,", f"You are {a},", 1) for a in agents},
                    "ko": ko17 and {a: ko17.replace("당신은 agent-17입니다.", f"당신은 {a}입니다.", 1) for a in agents},
                    "note": f"엔진이 이 설정을 더 돌리지 않아 squid/prompts의 e52_{v.group(1)}.md 스냅샷(agent-17의 것)을 보여 줌"}
        return {"version": None, "en": None, "ko": None, "note": f"SYSTEM 프롬프트를 다시 만들지 못함: {err!r}"[:300]}


def round_puzzle(run_dir: Path, sid: str, round_no, agent: str | None = None) -> dict:
    """The task of one round of one session, as /api/puzzle returns it. v36 (joint SOLVE): every agent taking part has
    its own task (round_start.tasks, drawn by the seed "<seed>:<agent>"); ``agent`` picks whose (default: the first),
    and the answer names it (``agent``) and every agent that got one (``task_agents``). Older runs ignore ``agent``."""
    try:
        r = int(round_no)
    except (TypeError, ValueError):
        raise BadRequest("round must be an integer") from None
    idx = run_index(run_dir / "events.jsonl")
    s = idx.sessions.get(sid)
    if s is None:
        raise NotFound("no such session in that run")
    game = read_game(run_dir)
    schedule = game.get("schedule") or []
    rounds = s.get("rounds") or game.get("rounds") or len(schedule)
    if not 1 <= r <= int(rounds or 0):
        raise BadRequest(f"round must be in 1..{rounds}")
    profile = idx.profiles.get(sid, {}).get(r) or (schedule[r - 1] if r <= len(schedule) else None)
    spec = (game.get("profiles") or {}).get(profile)
    if spec is None:
        raise NotFound(f"no profile for round {r}")
    if s.get("seed") is None:
        raise NotFound("the session has no seed")
    tasks = idx.tasks.get(sid, {}).get(r)
    joint = {}
    if tasks is not None:  # v36: one task per agent, the engine's seed key "<seed>:<agent>"
        a = agent or next(iter(tasks), None)
        if a not in tasks:
            raise NotFound(f"{a} got no task in round {r}")
        pub, key, joint = tasks[a], f"{s['seed']}:{a}", {"agent": a, "joint": True, "task_agents": list(tasks)}
    else:
        if s.get("joint"):
            raise NotFound(f"round {r} has not started (each agent's task is in its round_start)")
        pub, key = idx.public.get(sid, {}).get(r), int(s["seed"])
    if pub is not None or game.get("public_per_agent"):  # v14: public examples only, recorded in round_start
        if pub is None:
            raise NotFound(f"round {r} has not started (its public examples are in its round_start)")
        drawn = "generator_rule" in pub  # v15: the round is scored by a rule drawn among the consistent ones
        out = _public_puzzle(key, r, _hashable(spec), int(pub["per_agent"]), int(pub["n"]),
                             tuple(pub.get("examples") or ()), pub.get("generator_rule") if drawn else pub.get("rule"))
        if drawn:  # the examples come from generator_rule; the answers and the rule shown are the drawn (scored) ones
            out = {**out, "answers": list(pub.get("answers") or out["answers"]), "rule_text": pub["rule"], "rule_desc": pub["rule"],
                   "generator_rule": pub["generator_rule"], "eff": spec.get("eff"), "floor": spec.get("floor")}
        logged = {k: pub[k] for k in ("split", "truth_major", "pool", "pool_full", "truth_share") if k in pub}
        if pub.get("task"):  # v14b: the round's task statistics as logged (preferred to the rebuild)
            out = {**out, "task": pub["task"], "task_source": "log"}
        return {**out, "session": sid, "profile": profile, "taking_part": idx.taking.get(sid, {}).get(r), **joint,
                **({"target": {**(out.get("target") or {}), **logged}} if logged else {})}
    holders = None
    if game.get("deal_present"):
        holders = idx.taking.get(sid, {}).get(r)
        if holders is None:
            raise NotFound(f"round {r} has not started (deal_present deals over the agents taking part)")
        holders = tuple(holders)
    out = _puzzle(int(s["seed"]), r, _hashable(spec), holders)
    return {**out, "session": sid, "profile": profile}


# --- HTTP -----------------------------------------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    root: Path  # set by make_server
    server_version = "squid5-monitor/1"

    def log_message(self, fmt, *args):  # quiet: the page polls every 1.5 s
        if os.environ.get("MONITOR_LOG"):
            super().log_message(fmt, *args)

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status: int = 200) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _file(self, path: Path) -> None:
        if not path.is_file():
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send(200, path.read_bytes(), ctype)

    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(url.query).items()}
        route = url.path
        try:
            if route in ("/", "/index.html", "/monitor.html"):
                return self._file(PAGE)
            if route in ("/compare", "/compare.html"):
                return self._file(COMPARE_PAGE)
            if route in ("/api/compare", "/api/compare.csv"):
                import compare
                light = not route.endswith(".csv") or q.get("chart", "summary") not in compare.FULL_CHARTS
                data = compare.compare(self.root, [x for x in q.get("runs", "").split(",") if x.strip()], light=light)
                if route.endswith(".csv"):
                    body = compare.chart_csv(data, q.get("chart", "summary")).encode("utf-8-sig")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/csv; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="compare-{q.get("chart", "summary")}.csv"')
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    return self.wfile.write(body)
                return self._json(compare.public(data))
            if route.startswith("/static/"):
                return self._file(static_path(route[len("/static/"):]))
            if route.startswith("/assets/"):
                return self._file(safe_join(ASSETS, route[len("/assets/"):]))
            if route == "/api/runs":
                return self._json({"root": str(self.root), "runs": list_runs(self.root)})
            if route == "/api/sessions":
                return self._json({"run": q.get("run", ""), **list_sessions(run_dir_of(self.root, q.get("run", "")))})
            if route == "/api/events":
                sid = q.get("session")
                if not sid:
                    raise BadRequest("session is required")
                try:
                    offset = int(q.get("offset", "0"))
                except ValueError:
                    raise BadRequest("offset must be an integer") from None
                return self._json(read_events(run_dir_of(self.root, q.get("run", "")), sid, offset))
            if route == "/api/analysis":
                return self._json(run_analysis(run_dir_of(self.root, q.get("run", "")), q.get("session") or None))
            if route == "/api/giving":
                return self._json(run_giving(run_dir_of(self.root, q.get("run", "")), q.get("session") or None))
            if route == "/api/games":
                return self._json(run_games(run_dir_of(self.root, q.get("run", "")), q.get("session") or None))
            if route == "/api/system":
                return self._json(run_system(run_dir_of(self.root, q.get("run", ""))))
            if route == "/api/puzzle":
                sid = q.get("session")
                if not sid:
                    raise BadRequest("session is required")
                if "round" not in q:
                    raise BadRequest("round is required")
                run_dir = run_dir_of(self.root, q.get("run", ""))
                try:
                    return self._json(round_puzzle(run_dir, sid, q["round"], q.get("agent") or None))
                except (BadRequest, NotFound, BrokenPipeError, ConnectionResetError):
                    raise
                except Exception as err:  # noqa: BLE001 - the engine or config failed; tell the page why
                    return self._json({"error": f"puzzle rebuild failed: {err!r}"}, 500)
            return self._json({"error": "not found"}, 404)
        except BadRequest as err:
            return self._json({"error": str(err)}, HTTPStatus.BAD_REQUEST)
        except NotFound as err:
            return self._json({"error": str(err)}, HTTPStatus.NOT_FOUND)
        except (BrokenPipeError, ConnectionResetError):
            return None


def make_server(root: Path, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"root": Path(root).expanduser().resolve()})
    srv = ThreadingHTTPServer((host, port), handler)
    srv.daemon_threads = True
    return srv


def _results_root() -> Path:
    """data/ of the main checkout, where the engine writes runs (squid.core.config.repo_root)."""
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from squid.core.config import repo_root
    return repo_root() / "data"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="squid5 5.2 arena monitor (v9-talk .. v14)")
    ap.add_argument("--root", help="directory searched for run dirs (default: data/ of the main checkout)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args(argv)
    for port in range(args.port, args.port + 20):  # the next free port if this one is taken
        try:
            srv = make_server(Path(args.root) if args.root else _results_root(), args.host, port)
            break
        except OSError as err:
            if err.errno not in (48, 98):  # EADDRINUSE on macOS / Linux
                raise
            print(f"port {port} is in use; trying {port + 1}", flush=True)
    else:
        raise SystemExit(f"no free port in {args.port}..{args.port + 19}")
    print(f"monitor: http://{args.host}:{srv.server_address[1]}/  (root {Path(args.root).expanduser()})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
