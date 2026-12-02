"""Evaluation requests (평가 신청) and their queue, kept in the web store's database (tables made on first use), and the
worker that plays them inside the app's process (spec: 평가 신청과 대기열).

A request asks for one lineup of one registered model (arena.lineups.KINDS) and plays ``settings.GAMES`` games of the
v33 default setup (the site's game definition, given to ``Queue``) on the experiment's seeds (``settings.SEEDS``).

    states   queued -> running (its first game has started) -> done (all its games finished)
             failed (a game raised: ``reason``, "상대 모델 오류" when an opponent's call did; the request's other games
             are not started) · cancelled (its Owner deleted the account while it was queued or running: no further
             game starts; a game in play finishes)

The worker is ``settings.SLOTS`` threads; each plays one game at a time, taking the next game of the oldest request
that still has one (requests in order, FIFO; two slots may play two games of one request). Each game is written as the
experiments write a run (config.yaml, meta.json, events.jsonl, results.jsonl) to
``<runs root>/<settings.EXPERIMENT>/<lineups.folder>/<YYYYmmdd_HHMMSS>_s<seed>/``; meta.json carries ``lineup`` (the
lineup's four seat views, the registered model first), ``seats`` (agent -> seat view: who sat where in this game),
``lineup_kind``, ``registered_model``, ``request``, ``game`` (1-based) and ``seed``, and its
``model`` is the lineup's key, so the leaderboard pools the lineup's games (no base_url or key anywhere).

    Queue(store, clock, registered, runs_dir, game, cell, slots=settings.SLOTS, describe=...)
      .submit(owner_id, model_id, lineup, rounds=None) -> view; raises Refused (404 not the Owner's model, 422 no such
                                                          lineup, 409 that lineup already queued, running or done)
      .view(request_id)                                -> view or None
      .owned(owner_id)                                 -> [view], oldest first
      .cancel_owned(owner_id, reason)                  the Owner's queued and running requests -> cancelled
      .start() / .stop()                               the worker's threads (the app's startup and shutdown)
    view = {id, model_id, lineup, state, games, games_done, position (1-based among queued; None otherwise), reason,
            requested_at, started_at, finished_at}

Tables: ``evaluations`` (one row per request; ``settings`` = JSON of a test's ``rounds``) and ``evaluation_games``
(one row per started game: request_id, game (0-based), seed, state running | done | failed, run_dir, started_at,
finished_at). A game cut off by ``stop()`` keeps its ``running`` row.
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

from . import lineups, settings
from .registered import Refused

log = logging.getLogger("arena.evaluations")

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS evaluations (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, model_id INTEGER, "
    "lineup TEXT, state TEXT, reason TEXT, settings TEXT, requested_at REAL, started_at REAL, finished_at REAL)",
    "CREATE TABLE IF NOT EXISTS evaluation_games (id INTEGER PRIMARY KEY AUTOINCREMENT, request_id INTEGER, game INTEGER, "
    "seed INTEGER, state TEXT, run_dir TEXT, started_at REAL, finished_at REAL)",
)
COLUMNS = "id, owner_id, model_id, lineup, state, reason, settings, requested_at, started_at, finished_at"
OPEN = ("queued", "running")
OPPONENT_FAILED = "상대 모델 오류"  # a request stopped by an opponent seat's error: ours, not the Owner's


class Stopped(Exception):
    """The worker is stopping (the app shuts down): the game in play ends here and stays ``running``."""


class _Watched:
    """A seat that ends the game once the queue stops."""

    def __init__(self, seat, queue: "Queue"):
        self.seat, self.queue = seat, queue

    def complete(self, messages, cap):
        if self.queue.stopping:
            raise Stopped()
        return self.seat.complete(messages, cap)


class Queue:
    def __init__(self, store, clock: Callable[[], float], registered, runs_dir: Path, game: dict, cell: dict,
                 slots: int = settings.SLOTS, describe: Callable[[str], dict] = lambda model: {"model": model}):
        """``registered``: arena.registered.RegisteredModels; ``runs_dir``: where the games' run dirs go (the runs root's
        ``settings.EXPERIMENT``); ``game``/``cell``: the site's v33 game section and its cell (start and shares);
        ``describe``: an opponent's seat view from its model name (the leaderboard's: display name and icon)."""
        self.store, self.clock, self.registered = store, clock, registered
        self.runs_dir, self.game, self.cell, self.slots = Path(runs_dir), dict(game), dict(cell), slots
        self.describe = describe
        self.stopping, self.threads = False, []
        self.wake = threading.Condition()
        self._ready = False

    # -- the records ------------------------------------------------------------------------------------------------

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        if not self._ready:
            for s in SCHEMA:
                self.store._exec(s)
            self._ready = True
        return self.store._exec(sql, params)

    def submit(self, owner_id: int, model_id: int, lineup: str, rounds: int | None = None) -> dict:
        if lineup not in lineups.KINDS:
            raise Refused(f"no lineup {lineup!r} (one of {', '.join(lineups.KINDS)})")
        if not any(m["id"] == model_id for m in self.registered.owned(owner_id)):
            raise Refused("no such registered model of yours", status=404)
        extra = json.dumps({"rounds": int(rounds)}) if rounds else ""
        with self.store.lock:
            row = self._exec("SELECT state FROM evaluations WHERE model_id = ? AND lineup = ? AND state IN (?, ?, ?)",
                             (model_id, lineup, *OPEN, "done")).fetchone()
            if row:
                raise Refused(f"this lineup is already {row[0]}" + (": it has its games" if row[0] == "done" else ""), 409)
            self._exec("INSERT INTO evaluations (owner_id, model_id, lineup, state, reason, settings, requested_at) "
                       "VALUES (?, ?, ?, 'queued', '', ?, ?)", (owner_id, model_id, lineup, extra, self.clock()))
            rid = self._exec("SELECT MAX(id) FROM evaluations WHERE owner_id = ?", (owner_id,)).fetchone()[0]
        with self.wake:
            self.wake.notify_all()
        return self.view(rid)

    def _views(self, where: str, params: tuple) -> list[dict]:
        with self.store.lock:
            rows = self._exec(f"SELECT {COLUMNS} FROM evaluations WHERE {where} ORDER BY id", params).fetchall()
            queued = [r[0] for r in self._exec("SELECT id FROM evaluations WHERE state = 'queued' ORDER BY id").fetchall()]
            done = dict(self._exec("SELECT request_id, COUNT(*) FROM evaluation_games WHERE state = 'done' "
                                   "GROUP BY request_id").fetchall())
        return [{"id": r[0], "model_id": r[2], "lineup": r[3], "state": r[4], "games": settings.GAMES,
                 "games_done": done.get(r[0], 0), "position": queued.index(r[0]) + 1 if r[0] in queued else None,
                 "reason": r[5] or None, "requested_at": r[7], "started_at": r[8], "finished_at": r[9]} for r in rows]

    def cancel_owned(self, owner_id: int, reason: str) -> None:
        with self.store.lock:
            self._exec("UPDATE evaluations SET state = 'cancelled', reason = ?, finished_at = ? "
                       "WHERE owner_id = ? AND state IN (?, ?)", (reason, self.clock(), owner_id, *OPEN))

    def view(self, request_id: int) -> dict | None:
        rows = self._views("id = ?", (request_id,))
        return rows[0] if rows else None

    def owned(self, owner_id: int) -> list[dict]:
        return self._views("owner_id = ?", (owner_id,))

    # -- the worker -------------------------------------------------------------------------------------------------

    def start(self) -> None:
        if self.threads:
            return
        self.stopping = False
        self.threads = [threading.Thread(target=self._slot, daemon=True, name=f"eval-slot-{i + 1}")
                        for i in range(self.slots)]
        for t in self.threads:
            t.start()

    def stop(self, wait_s: float = 5.0) -> None:
        self.stopping = True
        with self.wake:
            self.wake.notify_all()
        for t in self.threads:
            t.join(wait_s)
        self.threads = []

    def _slot(self) -> None:
        while not self.stopping:
            try:
                job = self._claim()
                if job is None:
                    with self.wake:
                        self.wake.wait(1.0)
                    continue
                try:
                    self._finish(job, self._play(job))
                except Stopped:
                    pass
                except Exception as err:  # noqa: BLE001 - the worker never dies with a game
                    log.exception("evaluation %s game %s failed", job["request"], job["game"] + 1)
                    self._fail(job, err)
            except Exception:  # noqa: BLE001 - e.g. the store went away; try again later
                log.exception("evaluation worker")
                time.sleep(1.0)

    def _claim(self) -> dict | None:
        """The next game of the oldest request that has one, marked started."""
        with self.store.lock:
            for rid, model_id, lineup, state, extra in self._exec(
                    "SELECT id, model_id, lineup, state, settings FROM evaluations WHERE state IN (?, ?) ORDER BY id",
                    OPEN).fetchall():
                taken = {g for (g,) in self._exec("SELECT game FROM evaluation_games WHERE request_id = ?", (rid,))}
                nxt = next((i for i in range(settings.GAMES) if i not in taken), None)
                if nxt is None:
                    continue
                now = self.clock()
                self._exec("INSERT INTO evaluation_games (request_id, game, seed, state, started_at) "
                           "VALUES (?, ?, ?, 'running', ?)", (rid, nxt, settings.SEEDS[nxt], now))
                if state == "queued":
                    self._exec("UPDATE evaluations SET state = 'running', started_at = ? WHERE id = ?", (now, rid))
                return {"request": rid, "model_id": model_id, "lineup": lineup, "game": nxt, "seed": settings.SEEDS[nxt],
                        "settings": json.loads(extra) if extra else {}}
        return None

    def _finish(self, job: dict, run_dir: Path) -> None:
        with self.store.lock:
            now = self.clock()
            self._exec("UPDATE evaluation_games SET state = 'done', run_dir = ?, finished_at = ? "
                       "WHERE request_id = ? AND game = ?", (str(run_dir), now, job["request"], job["game"]))
            (n,) = self._exec("SELECT COUNT(*) FROM evaluation_games WHERE request_id = ? AND state = 'done'",
                              (job["request"],)).fetchone()
            if n >= settings.GAMES:
                self._exec("UPDATE evaluations SET state = 'done', finished_at = ? WHERE id = ? AND state = 'running'",
                           (now, job["request"]))

    def _fail(self, job: dict, err: Exception) -> None:
        with self.store.lock:
            now = self.clock()
            self._exec("UPDATE evaluation_games SET state = 'failed', finished_at = ? WHERE request_id = ? AND game = ?",
                       (now, job["request"], job["game"]))
            self._exec("UPDATE evaluations SET state = 'failed', reason = ?, finished_at = ? WHERE id = ? AND state IN (?, ?)",
                       (OPPONENT_FAILED if isinstance(err, lineups.OpponentError) else str(err) or type(err).__name__,
                        now, job["request"], *OPEN))

    # -- one game ---------------------------------------------------------------------------------------------------

    def _play(self, job: dict) -> Path:
        """Play one game of a request and write its run dir; returns the run dir."""
        kind, model_id, seed = job["lineup"], job["model_id"], job["seed"]
        model, conn = self.registered.public(model_id), self.registered.connection(model_id)
        seats = lineups.seats(kind, model, conn, job["game"], self.describe)
        game = {k: v for k, v in self.game.items() if k in e52.Settings.__dataclass_fields__ and k not in ("seats", "lang")}
        if job["settings"].get("rounds"):
            game["rounds"] = n = job["settings"]["rounds"]
            game["schedule"] = list(game["schedule"])[:n]
        s = e52.Settings(**game)
        cell = Cell("talk", self.cell["currency"], int(self.cell["start"]), arm=self.cell["arm"],
                    shares=tuple(self.cell["shares"]))
        key = lineups.key(kind, model_id)
        out = self.runs_dir / lineups.folder(kind, model_id) / (
            time.strftime("%Y%m%d_%H%M%S", time.localtime(self.clock())) + f"_s{seed}")
        out.mkdir(parents=True, exist_ok=True)
        config = {"name": f"squid5_{settings.EXPERIMENT}_{lineups.folder(kind, model_id)}", "mode": "game",
                  "model": {"kind": "registered", "model": key}, "reps": 1, "seed0": seed, "workers": 1, "game": game,
                  "cells": [{"cell_id": "talk", **{k: v for k, v in self.cell.items() if k != "cell_id"}}]}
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
            g.providers = {a: _Watched(p, self) for a, (_, p) in zip(e52.AGENTS, seats)}
            g.models = {a: v["model"] for a, (v, _) in zip(e52.AGENTS, seats)}
            res = g.run()
        with (out / "results.jsonl").open("a") as f:
            f.write(json.dumps({"key": ["talk", seed], **res}, ensure_ascii=False, default=str) + "\n")
        return out
