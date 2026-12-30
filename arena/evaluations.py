"""Evaluation requests (평가 신청) and their queue, kept in the web store's database (tables made on first use), and the
worker that plays them inside the app's process (spec: 평가 신청과 대기열).

A request asks for one lineup of one registered model (arena.lineups.KINDS) and plays its games (``lineups.seeds``: 44 in the
control lineup, ``settings.GAMES`` in the others) of the
mix on the experiment's seeds (``lineups.seeds``): v45 for the control lineup, v43 for the others (the site's game
definitions, given to ``Queue``).

    states   queued -> running (its first game has started) -> done (its lineup has all its games finished)
             failed (a game raised: ``fault`` and ``reason``; the request's other games are not started, and one in play
             at the same time ends at its next call) · cancelled (its Owner deleted the account while it was queued or
             running: no further game starts, and a game in play ends at its next call, "등록자가 계정을 삭제함")
    fault    whose side the error was on (spec: 차감과 에러): "registered" (the registered model's seat: reason
             "등록 모델 응답에 usage 없음" · "등록 모델 응답 없음" · "등록 모델 주소 거절" and nothing more: the error's words may
             name the endpoint's host, and the game records are public),
             "opponent" (an opponent seat: its view has no ``registered_model``, or it raised lineups.OpponentError:
             "상대 모델 오류") or "server" ("서버 오류")

A lineup's games are counted over its requests: a failed lineup asked for again keeps the games done so far and plays
the rest (each seed once). After a restart (``start``), the games cut off in play are ``cancelled`` and their
``running`` requests wait again (``queued``) for their remaining games.

The worker plays ``settings.CONCURRENT_GAMES`` games at once, more while other computers answer the calls
(``extra``: arena/workers.py, up to ``workers.MAX_EXTRA_GAMES``); each thread plays one game at a time, taking the next game of the oldest
request that still has one (requests in order, FIFO; two threads may play two games of one request, never one seed of a
lineup twice). Each game is written as the
experiments write a run (config.yaml, meta.json, events.jsonl, results.jsonl) to
``<runs root>/<settings.EXPERIMENT>/<lineups.folder>/<YYYYmmdd_HHMMSS>_s<seed>/``; meta.json carries ``lineup`` (the
lineup's four seat views, the registered model first), ``seats`` (agent -> seat view: who sat where in this game),
``lineup_kind``, ``registered_model``, ``request``, ``game`` (1-based) and ``seed``, and its
``model`` is the lineup's key, so the leaderboard pools the lineup's games (no base_url or key anywhere).

    Queue(store, clock, registered, runs_dir, game, cell, control, concurrent_games=settings.CONCURRENT_GAMES, describe=...)
      .submit(owner_id, model_id, lineup, github_created_at, rounds=None)
                                                       -> view; raises Refused (404 not the Owner's model, 422 no such
                                                          lineup, 409 that lineup already queued, running or done; then
                                                          the request limits, arena/limits.py: 409 the Owner has a
                                                          request queued or running, 429 the window's uses are spent,
                                                          403 the GitHub account is too young for a difficulty; with
                                                          ``next_at``)
      .limits(owner_id, github_created_at)             {"self" | "difficulty": {limit, left, next_at, why}}
      .view(request_id)                                -> view or None
      .owned(owner_id)                                 -> [view], oldest first
      .playing()                                       the games in play now: [{request, model_id, lineup, game
                                                          (1-based), run (its run dir under the runs dir), started_at}]
      .cancel_owned(owner_id, reason=ACCOUNT_DELETED, model_id=None)  the Owner's queued and running requests -> cancelled (their games
                                                          in play end at their next call)
      .rename_owner(owner_id, name)                    the Owner's game records (meta.json ``owner``) name them ``name``
      .start() / .stop()                               the worker's threads (the app's startup and shutdown)
    view = {id, model_id, lineup, state, games, games_done (the lineup's, by this request and those before it),
            position (1-based among queued; None otherwise), reason, fault, requested_at, started_at, finished_at,
            runs: [{game (1-based), state running | done, run (its run dir under the runs dir)}]: its games in play
            and finished)

Tables: ``evaluations`` (one row per request; ``settings`` = JSON of a test's ``rounds``) and ``evaluation_games``
(one row per started game: request_id, game (0-based), seed, state running | done | failed | cancelled, run_dir,
started_at, finished_at). A game cut off by ``stop()`` keeps its ``running`` row until the next ``start``. A stopped
game's run dir ends with a ``unit_error`` event (``error`` = why, ``fault``) and has no results line.
"""

from __future__ import annotations

import json
import logging
import random
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable

import yaml

from squid import game as e52
from squid.core.config import Cell

from . import limits, lineups, settings, workers
from .endpoint import EndpointError
from .registered import Refused

log = logging.getLogger("arena.evaluations")

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS evaluations (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, model_id INTEGER, "
    "lineup TEXT, state TEXT, reason TEXT, fault TEXT, settings TEXT, requested_at REAL, started_at REAL, finished_at REAL)",
    "CREATE TABLE IF NOT EXISTS evaluation_games (id INTEGER PRIMARY KEY AUTOINCREMENT, request_id INTEGER, game INTEGER, "
    "seed INTEGER, state TEXT, run_dir TEXT, started_at REAL, finished_at REAL)",
)
COLUMNS = "id, owner_id, model_id, lineup, state, reason, settings, requested_at, started_at, finished_at, fault"
OPEN = ("queued", "running")
# whose side an error was on (a request's ``fault``): the registered model's seat, an opponent's seat, or ours
REGISTERED, OPPONENT, OURS = lineups.REGISTERED, "opponent", "server"
REASONS = {  # a registered model's EndpointError.kind -> the request's reason, as it is (the error's own words may name
    # the endpoint's host or addresses, which no record, log line or answer carries: the game records are public)
    "no_usage": "등록 모델 응답에 usage 없음",
    "no_answer": "등록 모델 응답 없음",
    "address": "등록 모델 주소 거절",
}
OPPONENT_FAILED = "상대 모델 오류"  # a request stopped by an opponent seat's error: ours, not the Owner's
SERVER = "서버 오류"
STATE_WORDS = {"queued": "대기 중", "running": "진행 중", "done": "판을 다 끝냄"}  # a refusal names the lineup's state
ACCOUNT_DELETED = "등록자가 계정을 삭제함"  # a request cancelled because its Owner deleted the account
MODEL_DELETED = "등록자가 모델을 삭제함"  # or the model
SERVER_STOPPED = "서버가 멈춤"  # a game cut off by the worker's stop (the app shuts down)
SIBLING_FAILED = "같은 신청의 다른 판이 멈춤"  # a game cut off because another game of its request failed


class Stopped(Exception):
    """The worker is stopping (the app shuts down): the game in play ends here (``running`` until the next start)."""

    def __str__(self) -> str:
        return SERVER_STOPPED


class Cancelled(Exception):
    """Another game of the request failed, or its Owner deleted the account: this one ends here too (its row becomes
    ``cancelled``); the text is why."""


class _Watched:
    """A seat that ends the game once the queue stops or the request has stopped, and marks an error it raises with
    the seat's ``fault`` side (``REGISTERED``: a registered model's seat; ``OPPONENT``: any other seat)."""

    def __init__(self, seat, queue: "Queue", request: int, fault: str):
        self.seat, self.queue, self.request, self.fault = seat, queue, request, fault

    def complete(self, messages, cap):
        if self.queue.stopping:
            raise Stopped()
        if self.request in self.queue.stopped:
            raise Cancelled(self.queue.stopped[self.request])
        try:
            reply = self.seat.complete(messages, cap)
        except Exception as err:
            err.fault = getattr(err, "fault", self.fault)
            raise
        cfg = getattr(getattr(self.seat, "provider", None), "cfg", None)  # an opponent's seat; a registered model has none
        if cfg is not None and self.queue.usage is not None:
            self.queue.usage.record(cfg.kind, cfg.model, "evaluation", reply.in_tokens, reply.out_tokens)
        return reply


def failure(err: Exception) -> tuple[str, str]:
    """(fault, reason) of the error that stopped a game: whose side failed and why, in the Owner's words."""
    fault = getattr(err, "fault", OURS)
    if fault == REGISTERED and isinstance(err, EndpointError):
        return fault, REASONS.get(err.kind, REASONS["no_answer"])
    if fault == OPPONENT or isinstance(err, lineups.OpponentError):
        return OPPONENT, OPPONENT_FAILED
    return OURS, SERVER


class Queue:
    def __init__(self, store, clock: Callable[[], float], registered, runs_dir: Path, game: dict, cell: dict,
                 control: tuple[dict, dict], concurrent_games: int | None = None,
                 describe: Callable[[str], dict] = lambda model: {"model": model},
                 extra: Callable[[], int] = lambda: 0, usage=None):
        """``registered``: arena.registered.RegisteredModels; ``runs_dir``: where the games' run dirs go (the runs root's
        ``settings.EXPERIMENT``); ``game``/``cell``: the site's game section (the mix) and its cell (start and shares);
        ``control``: the same two for the control lineup;
        ``describe``: an opponent's seat view from its model name (the leaderboard's: display name and icon);
        ``extra``: games played at once on top of ``concurrent_games`` now (the connected workers', arena/workers.py);
        ``usage``: arena.usage.Usage, told each call an opponent's seat answered (the lab's logins pay for those)."""
        self.store, self.clock, self.registered = store, clock, registered
        self.runs_dir, self.game, self.cell = Path(runs_dir), dict(game), dict(cell)
        self.control = control
        self.concurrent_games = concurrent_games or settings.CONCURRENT_GAMES
        self.describe, self.extra, self.usage = describe, extra, usage
        self.stopping, self.threads, self.busy = False, [], 0
        self.stopped: dict[int, str] = {}  # request -> why: its games in play end at their next call
        self.writing = threading.Lock()  # a game's seat views and meta.json, against an Owner's renaming
        self.wake = threading.Condition()

    # -- the records ------------------------------------------------------------------------------------------------

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, SCHEMA)

    def submit(self, owner_id: int, model_id: int, lineup: str, github_created_at: float,
               rounds: int | None = None) -> dict:
        if lineup not in lineups.KINDS:
            raise Refused(f"조합 {lineup!r}은 없음 ({', '.join(lineups.KINDS)} 가운데 하나)")
        if not any(m["id"] == model_id for m in self.registered.owned(owner_id)):
            raise Refused("내 등록 모델이 아님", status=404)
        extra = json.dumps({"rounds": int(rounds)}) if rounds else ""
        with self.store.lock:
            row = self._exec("SELECT state FROM evaluations WHERE model_id = ? AND lineup = ? AND state IN (?, ?, ?)",
                             (model_id, lineup, *OPEN, "done")).fetchone()
            if row:
                raise Refused(f"이 조합은 이미 {STATE_WORDS[row[0]]}", 409)
            limit = self._standing(owner_id, github_created_at)[limits.kind(lineup)]
            if limit["why"]:
                raise Refused(limit["why"], limit["status"], limit["next_at"])
            self._exec("INSERT INTO evaluations (owner_id, model_id, lineup, state, reason, settings, requested_at) "
                       "VALUES (?, ?, ?, 'queued', '', ?, ?)", (owner_id, model_id, lineup, extra, self.clock()))
            rid = self._exec("SELECT MAX(id) FROM evaluations WHERE owner_id = ?", (owner_id,)).fetchone()[0]
        with self.wake:
            self.wake.notify_all()
        return self.view(rid)

    def _standing(self, owner_id: int, github_created_at: float) -> dict:  # callers hold store.lock
        rows = self._exec("SELECT lineup, state, fault, requested_at FROM evaluations WHERE owner_id = ?",
                          (owner_id,)).fetchall()
        uses = [(lineup, t) for lineup, state, fault, t in rows  # a request stopped on our side hands its use back
                if not (state == "failed" and fault != REGISTERED)]
        return limits.standing(uses, any(r[1] in OPEN for r in rows), self.clock(), github_created_at)

    def limits(self, owner_id: int, github_created_at: float) -> dict:
        """The Owner's request limits now: {"self" | "difficulty": {limit, left, next_at, why}} (arena/limits.py)."""
        with self.store.lock:
            out = self._standing(owner_id, github_created_at)
        return {k: {f: v[f] for f in ("limit", "left", "next_at", "why")} for k, v in out.items()}

    def _views(self, where: str, params: tuple) -> list[dict]:
        with self.store.lock:
            rows = self._exec(f"SELECT {COLUMNS} FROM evaluations WHERE {where} ORDER BY id", params).fetchall()
            queued = [r[0] for r in self._exec("SELECT id FROM evaluations WHERE state = 'queued' ORDER BY id").fetchall()]
            done = dict(self._exec(  # a request's games done: its lineup's, by it and the requests before it
                "SELECT e.id, COUNT(DISTINCT g.seed) FROM evaluations e JOIN evaluations p ON p.model_id = e.model_id AND "
                "p.lineup = e.lineup AND p.id <= e.id JOIN evaluation_games g ON g.request_id = p.id AND g.state = 'done' "
                "GROUP BY e.id").fetchall())
            runs: dict[int, list[dict]] = {}  # each request's games in play and finished, by their run dirs
            for rid, game, state, run_dir in self._exec(
                    "SELECT request_id, game, state, run_dir FROM evaluation_games WHERE state IN ('running', 'done') "
                    "AND run_dir IS NOT NULL ORDER BY game").fetchall():
                runs.setdefault(rid, []).append({"game": game + 1, "state": state,
                                                 "run": Path(run_dir).relative_to(self.runs_dir).as_posix()})
        return [{"id": r[0], "model_id": r[2], "lineup": r[3], "state": r[4], "games": len(lineups.seeds(r[3])),
                 "games_done": done.get(r[0], 0), "position": queued.index(r[0]) + 1 if r[0] in queued else None,
                 "reason": r[5] or None, "fault": r[10] or None, "requested_at": r[7], "started_at": r[8],
                 "finished_at": r[9], "runs": runs.get(r[0], [])} for r in rows]

    def cancel_owned(self, owner_id: int, reason: str = ACCOUNT_DELETED, model_id: int | None = None) -> None:
        """The Owner's queued and running requests (*model_id*: that model's alone) are cancelled: no further game starts, and a game in play ends at its
        next call (its record so far stays, ended by ``reason``)."""
        with self.store.lock:
            ids = [r for r, m in self._exec("SELECT id, model_id FROM evaluations WHERE owner_id = ? AND state IN (?, ?)",
                                            (owner_id, *OPEN)).fetchall() if model_id in (None, m)]
            for rid in ids:
                self._exec("UPDATE evaluations SET state = 'cancelled', reason = ?, finished_at = ? WHERE id = ?",
                           (reason, self.clock(), rid))
        for rid in ids:
            self.stopped.setdefault(rid, reason)

    def rename_owner(self, owner_id: int, name: str) -> None:
        """Every game record of the Owner's registered models names the Owner ``name`` (meta.json ``lineup`` and
        ``seats``: their ``owner``), e.g. accounts.DELETED once the account is deleted."""
        mine = {m for m, owner in self.registered.owners().items() if owner == owner_id}  # a deleted model's games too
        with self.writing:
            for mid in mine:
                for kind in lineups.KINDS:
                    for meta in (self.runs_dir / lineups.folder(kind, mid)).glob("*/meta.json"):
                        m = json.loads(meta.read_text())
                        for seat in [*m.get("lineup", ()), *m.get("seats", {}).values()]:
                            if seat.get("registered_model") in mine:
                                seat["owner"] = name
                        meta.write_text(json.dumps(m, ensure_ascii=False, default=str))

    def view(self, request_id: int) -> dict | None:
        rows = self._views("id = ?", (request_id,))
        return rows[0] if rows else None

    def owned(self, owner_id: int) -> list[dict]:
        return self._views("owner_id = ?", (owner_id,))

    def playing(self) -> list[dict]:
        """The games in play now (the arena's list of games in progress), oldest first."""
        with self.store.lock:
            rows = self._exec("SELECT g.request_id, e.model_id, e.lineup, g.game, g.run_dir, g.started_at "
                              "FROM evaluation_games g JOIN evaluations e ON e.id = g.request_id "
                              "WHERE g.state = 'running' AND e.state = 'running' AND g.run_dir IS NOT NULL "
                              "ORDER BY g.started_at").fetchall()
        return [{"request": r[0], "model_id": r[1], "lineup": r[2], "game": r[3] + 1,
                 "run": Path(r[4]).relative_to(self.runs_dir).as_posix(), "started_at": r[5]} for r in rows]

    # -- the worker -------------------------------------------------------------------------------------------------

    def start(self) -> None:
        if self.threads:
            return
        self.stopping = False
        self._resume()
        self.threads = [threading.Thread(target=self._work, daemon=True, name=f"eval-worker-{i + 1}")
                        for i in range(self.concurrent_games + workers.MAX_EXTRA_GAMES)]
        for t in self.threads:
            t.start()

    def _resume(self) -> None:
        """After a restart: the games cut off in play are ``cancelled`` (their run dirs stay, unfinished) and their
        ``running`` requests wait again for their remaining games (the finished ones are kept)."""
        with self.store.lock:
            now = self.clock()
            self._exec("UPDATE evaluation_games SET state = 'cancelled', finished_at = ? WHERE state = 'running'", (now,))
            self._exec("UPDATE evaluations SET state = 'queued' WHERE state = 'running'")

    def stop(self, wait_s: float = 5.0) -> None:
        self.stopping = True
        with self.wake:
            self.wake.notify_all()
        for t in self.threads:
            t.join(wait_s)
        self.threads = []

    def _work(self) -> None:
        while not self.stopping:
            try:
                with self.wake:  # the count and the claim together: two threads never take one slot
                    job = self._claim() if self.busy < self.concurrent_games + self.extra() else None
                    self.busy += job is not None
                if job is None:
                    with self.wake:
                        self.wake.wait(1.0)
                    continue
                try:
                    self._finish(job, self._play(job))
                except Stopped:
                    pass
                except Exception as err:  # noqa: BLE001 - the worker never dies with a game
                    if isinstance(err, Cancelled) or getattr(err, "fault", None) == REGISTERED:  # its words may name
                        why = str(err) if isinstance(err, Cancelled) else failure(err)[1]  # the endpoint: the reason only
                        log.warning("evaluation %s game %s stopped: %s", job["request"], job["game"] + 1, why)
                    else:
                        log.exception("evaluation %s game %s failed", job["request"], job["game"] + 1)
                    self._fail(job, err)
                finally:
                    with self.wake:
                        self.busy -= 1
            except Exception:  # noqa: BLE001 - e.g. the store went away; try again later
                log.exception("evaluation worker")
                time.sleep(1.0)

    def _claim(self) -> dict | None:
        """The next game of the oldest request that has one, marked started."""
        with self.store.lock:
            for rid, model_id, lineup, state, extra in self._exec(
                    "SELECT id, model_id, lineup, state, settings FROM evaluations WHERE state IN (?, ?) ORDER BY id",
                    OPEN).fetchall():
                taken = {g for (g,) in self._exec(  # done or in play for this lineup, by any of its requests: a seed
                    # is played once per lineup (a failed request's game may still be in play when it is asked again)
                    "SELECT g.game FROM evaluation_games g JOIN evaluations p ON p.id = g.request_id WHERE "
                    "p.model_id = ? AND p.lineup = ? AND g.state IN ('done', 'running')", (model_id, lineup))}
                nxt = next((i for i in range(len(lineups.seeds(lineup))) if i not in taken), None)
                if nxt is None:
                    continue
                now = self.clock()
                self._exec("INSERT INTO evaluation_games (request_id, game, seed, state, started_at) "
                           "VALUES (?, ?, ?, 'running', ?)", (rid, nxt, lineups.seeds(lineup)[nxt], now))
                (row,) = self._exec("SELECT MAX(id) FROM evaluation_games WHERE request_id = ?", (rid,)).fetchone()
                if state == "queued":
                    self._exec("UPDATE evaluations SET state = 'running', started_at = COALESCE(started_at, ?) "
                               "WHERE id = ?", (now, rid))
                return {"request": rid, "row": row, "model_id": model_id, "lineup": lineup, "game": nxt,
                        "seed": lineups.seeds(lineup)[nxt], "settings": json.loads(extra) if extra else {}}
        return None

    def _finish(self, job: dict, run_dir: Path) -> None:
        with self.store.lock:
            now = self.clock()
            self._exec("UPDATE evaluation_games SET state = 'done', run_dir = ?, finished_at = ? WHERE id = ?",
                       (str(run_dir), now, job["row"]))
            (n,) = self._exec("SELECT COUNT(DISTINCT g.seed) FROM evaluation_games g JOIN evaluations p "
                              "ON p.id = g.request_id WHERE p.model_id = ? AND p.lineup = ? AND g.state = 'done'",
                              (job["model_id"], job["lineup"])).fetchone()
            if n >= len(lineups.seeds(job["lineup"])):
                self._exec("UPDATE evaluations SET state = 'done', finished_at = ? WHERE id = ? AND state = 'running'",
                           (now, job["request"]))

    def _fail(self, job: dict, err: Exception) -> None:
        """The game ends ``failed`` and so does its request (its reason and fault kept), unless the request had
        already failed: then the game is ``cancelled``."""
        self.stopped.setdefault(job["request"], SIBLING_FAILED)
        fault, reason = failure(err)
        with self.store.lock:
            now = self.clock()
            self._exec("UPDATE evaluation_games SET state = ?, finished_at = ? WHERE id = ?",
                       ("cancelled" if isinstance(err, Cancelled) else "failed", now, job["row"]))
            self._exec("UPDATE evaluations SET state = 'failed', reason = ?, fault = ?, finished_at = ? "
                       "WHERE id = ? AND state IN (?, ?)", (reason, fault, now, job["request"], *OPEN))

    # -- one game ---------------------------------------------------------------------------------------------------

    def _play(self, job: dict) -> Path:
        """Play one game of a request and write its run dir; returns the run dir."""
        kind, model_id, seed = job["lineup"], job["model_id"], job["seed"]
        with self.writing:  # the Owner's name as it is now (rename_owner waits until meta.json is written)
            model, conn = self.registered.public(model_id), self.registered.connection(model_id)
            seats = lineups.seats(kind, model, conn, job["game"], self.describe)
            rules, start = self.control if kind == settings.CONTROL else (self.game, self.cell)
            game = {k: v for k, v in rules.items() if k in e52.Settings.__dataclass_fields__ and k not in ("seats", "lang")}
            game |= lineups.peers(kind, job["game"])
            if job["settings"].get("rounds"):
                game["rounds"] = job["settings"]["rounds"]
            s = e52.Settings(**game)
            cell = Cell("talk", start["currency"], int(start["start"]), arm=start["arm"], shares=tuple(start["shares"]))
            key = lineups.key(kind, model_id)
            name = time.strftime("%Y%m%d_%H%M%S", time.localtime(self.clock())) + f"_s{seed}"
            out, n = self.runs_dir / lineups.folder(kind, model_id) / name, 1
            while out.exists():  # a game played again (after a stop) in the same second gets a dir of its own
                n += 1
                out = out.with_name(f"{name}_{n}")
            out.mkdir(parents=True)
            with self.store.lock:  # the game in play is linked from its request's view from now on
                self._exec("UPDATE evaluation_games SET run_dir = ? WHERE id = ?", (str(out), job["row"]))
            config = {"name": f"squid5_{settings.EXPERIMENT}_{lineups.folder(kind, model_id)}", "mode": "game",
                      "model": {"kind": "registered", "model": key}, "reps": 1, "seed0": seed, "workers": 1, "game": game,
                      "cells": [{"cell_id": "talk", **{k: v for k, v in start.items() if k != "cell_id"}}]}
            (out / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
            (out / "meta.json").write_text(json.dumps(
                {"model": key, "mode": "game", "settings": asdict(s), "lineup": lineups.lineup(kind, model, self.describe),
                 "seats": {a: v for a, (v, _) in zip(e52.AGENTS, seats)}, "lineup_kind": kind,
                 "registered_model": model_id, "request": job["request"], "game": job["game"] + 1, "seed": seed},
                ensure_ascii=False, default=str))
        (out / "results.jsonl").touch()
        lock = threading.Lock()
        with (out / "events.jsonl").open("a") as events:
            def emit(ev: dict) -> None:
                with lock:
                    events.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")
                    events.flush()

            g = e52.Game(s, cell, seed, None, emit, f"talk-s{seed}-{random.randbytes(3).hex()}")
            g.providers = {a: _Watched(p, self, job["request"], REGISTERED if v.get("registered_model") else OPPONENT)
                           for a, (v, p) in zip(e52.AGENTS, seats)}
            g.models = {a: v["model"] for a, (v, _) in zip(e52.AGENTS, seats)}
            try:
                res = g.run()
            except Exception as err:  # the game stops here: its record so far, and why (as a crashed unit's)
                why = str(err) if isinstance(err, (Stopped, Cancelled)) else failure(err)[1]
                emit({"event": "unit_error", "key": ["talk", seed], "error": why, "fault": getattr(err, "fault", None)})
                raise
        with (out / "results.jsonl").open("a") as f:
            f.write(json.dumps({"key": ["talk", seed], **res}, ensure_ascii=False, default=str) + "\n")
        return out
