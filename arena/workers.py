"""Model calls handed to other computers (워커): the arena server keeps every game, its ledger and its records; a worker
only answers model calls. A worker (arena/worker.py, e.g. in Docker on a lab desktop) connects to the server itself and
asks for calls, so it needs no open port.

    POOL.call(spec, messages, cap, kind, local)
        a seat's call: given to a connected worker that serves ``spec``'s kind and has a free slot (calls waiting or
        in hand < the slots of the workers serving it), else run here with ``local()`` at once.
        A call no worker picks up within ``pickup_s`` runs here; so does one whose worker stops asking (gone for
        ``stale_s``) before it answers. A worker's error comes back as the error the call would have raised here.
    POOL.take(name, info, wait_s) -> payload | None     a worker's ask (also a heartbeat)
    POOL.beat(name, info)                               a worker's heartbeat (sent while its slots are all busy too)
    POOL.answer(name, call_id, result)                  a worker's answer
    POOL.extra_games()                                  games the connected workers add (``info["games"]`` each)
    POOL.status()                                       every worker seen: connected or not, its calls, its last error

    spec    {"type": "provider", "cfg": <squid ProviderConfig as a dict>}  an experiment seat, a public model seat
            {"type": "registered", "conn": <arena.registered connection>}  a registered model (its API key included)
    info    {"slots": calls at once, "games": games it adds, "kinds": provider kinds it serves (+ "registered"),
             "version": its build, "host": its machine}

Workers are trusted (researcher decision): a registered model's key travels to them over HTTPS and stays in their
memory for the one call. ``WEB5_WORKER_TOKEN`` is the one shared secret a worker shows; without it no worker is
accepted and every call runs here.
"""

from __future__ import annotations

import dataclasses
import hmac
import itertools
import os
import threading
import time
from typing import Callable

from squid.core.providers import ProviderConfig, Reply, make_provider

from . import endpoint

PICKUP_S = 20.0  # a call no worker took by then runs here
STALE_S = 45.0  # a worker silent this long is gone: its calls in hand run here
MAX_EXTRA_GAMES = 8  # games the workers may add, however many they offer


def token_ok(given: str | None) -> bool:
    want = os.environ.get("WEB5_WORKER_TOKEN", "")
    return bool(want) and hmac.compare_digest(str(given or "").encode(), want.encode())


def spec_kind(spec: dict) -> str:
    return "registered" if spec["type"] == "registered" else spec["cfg"]["kind"]


def provider_spec(cfg: ProviderConfig) -> dict:
    return {"type": "provider", "cfg": dataclasses.asdict(cfg)}


class RemoteError(RuntimeError):
    """A worker's call failed: ``kind`` is the endpoint error's kind when the call was a registered model's."""


def run_call(payload: dict) -> dict:
    """On the worker: one call as the server would have made it -> {"reply": ...} or {"error", "kind"}."""
    spec, messages, cap, kind = payload["spec"], payload["messages"], payload["cap"], payload.get("kind")
    try:
        if spec["type"] == "registered":
            reply = endpoint.complete(spec["conn"], messages, cap)
        else:
            cfg = ProviderConfig(**{k: v for k, v in spec["cfg"].items() if k in ProviderConfig.__dataclass_fields__})
            reply = make_provider(cfg).complete(messages, cap, kind)
        return {"reply": dataclasses.asdict(reply)}
    except endpoint.EndpointError as err:
        return {"error": str(err), "kind": err.kind}
    except Exception as err:  # noqa: BLE001 - every failure goes back to the server, which decides
        return {"error": f"{type(err).__name__}: {err}"[:2000], "kind": None}


class _Call:
    def __init__(self, cid: int, spec: dict, messages: list, cap: int, kind: str | None):
        self.id, self.spec, self.messages, self.cap, self.kind = cid, spec, messages, cap, kind
        self.worker: str | None = None
        self.result: dict | None = None
        self.done = threading.Event()

    def payload(self) -> dict:
        return {"id": self.id, "spec": self.spec, "messages": self.messages, "cap": self.cap, "kind": self.kind}


class Pool:
    def __init__(self, clock: Callable[[], float] = time.time, pickup_s: float = PICKUP_S, stale_s: float = STALE_S):
        self.clock, self.pickup_s, self.stale_s = clock, pickup_s, stale_s
        self.cond = threading.Condition()
        self.pending: list[_Call] = []
        self.taken: dict[int, _Call] = {}
        self.workers: dict[str, dict] = {}
        self.ids = itertools.count(1)
        self.local = {"calls": 0, "fallbacks": 0}

    # -- the server's seats -----------------------------------------------------------------------------------------

    def online(self, name: str) -> bool:
        w = self.workers.get(name)
        return bool(w) and self.clock() - w["seen"] < self.stale_s

    def serves(self, kind: str) -> bool:
        """Whether a connected worker serves ``kind`` with a slot free (a full worker would make the call wait)."""
        slots = sum(w["slots"] for n, w in self.workers.items() if self.online(n) and kind in w["kinds"])
        return len(self.pending) + len(self.taken) < slots

    def call(self, spec: dict, messages: list, cap: int, kind: str | None, local: Callable[[], Reply]) -> Reply:
        with self.cond:
            c = None
            if self.serves(spec_kind(spec)):
                c = _Call(next(self.ids), spec, messages, cap, kind)
                self.pending.append(c)
                self.cond.notify_all()
            else:
                self.local["calls"] += 1
        if c is None:
            return local()
        if not self._wait(c):
            with self.cond:
                self.local["calls"] += 1
                self.local["fallbacks"] += 1
            return local()
        if "reply" in c.result:
            return Reply(**c.result["reply"])
        if c.result.get("kind"):
            raise endpoint.EndpointError(c.result["kind"], c.result["error"])
        raise RemoteError(c.result["error"])

    def _wait(self, c: _Call) -> bool:
        """Whether a worker answered ``c``: False when none took it in time or its worker went silent."""
        start = self.clock()
        while not c.done.wait(1.0):
            with self.cond:
                if c.worker is None and self.clock() - start > self.pickup_s:
                    self.pending.remove(c)
                    return False
                if c.worker is not None and not self.online(c.worker):
                    self.taken.pop(c.id, None)
                    self._worker(c.worker)["lost"] += 1
                    return False
        return True

    # -- the workers ------------------------------------------------------------------------------------------------

    def _worker(self, name: str) -> dict:
        return self.workers.setdefault(name, {
            "seen": 0.0, "since": self.clock(), "kinds": [], "slots": 0, "games": 0, "version": "", "host": "",
            "calls": 0, "errors": 0, "lost": 0, "last_error": None, "last_error_at": None})

    def _seen(self, name: str, info: dict) -> dict:  # callers hold self.cond
        w = self._worker(name)
        if not self.online(name):
            w["since"] = self.clock()
        w["seen"] = self.clock()
        w.update(kinds=list(info.get("kinds") or []), slots=int(info.get("slots") or 0),
                 games=int(info.get("games") or 0), version=str(info.get("version") or "")[:40],
                 host=str(info.get("host") or "")[:80])
        return w

    def beat(self, name: str, info: dict) -> None:
        """A worker's heartbeat (every few seconds, also while all its slots are busy with long calls)."""
        with self.cond:
            self._seen(name, info)

    def take(self, name: str, info: dict, wait_s: float = 20.0) -> dict | None:
        end = self.clock() + wait_s
        with self.cond:
            while True:
                w = self._seen(name, info)
                c = next((c for c in self.pending if spec_kind(c.spec) in w["kinds"]), None)
                if c is not None:
                    self.pending.remove(c)
                    c.worker = name
                    self.taken[c.id] = c
                    return c.payload()
                left = end - self.clock()
                if left <= 0:
                    return None
                self.cond.wait(min(left, 5.0))

    def answer(self, name: str, call_id: int, result: dict) -> bool:
        with self.cond:
            c = self.taken.pop(int(call_id), None)
            if c is None or c.worker != name:
                return False  # already run here (its worker had gone quiet) or not this worker's
            w = self._worker(name)
            w["seen"] = self.clock()
            w["calls"] += 1
            if "reply" not in result:
                w["errors"] += 1
                w["last_error"], w["last_error_at"] = str(result.get("error"))[:300], self.clock()
            c.result = result
            c.done.set()
            return True

    def extra_games(self) -> int:
        with self.cond:
            return min(MAX_EXTRA_GAMES, sum(w["games"] for n, w in self.workers.items() if self.online(n)))

    def status(self) -> dict:
        now = self.clock()
        with self.cond:
            busy: dict[str, int] = {}
            for c in self.taken.values():
                busy[c.worker] = busy.get(c.worker, 0) + 1
            rows = [{"name": n, "online": self.online(n), "seen_s": round(now - w["seen"], 1) if w["seen"] else None,
                     "since": w["since"], "busy": busy.get(n, 0), **{k: w[k] for k in (
                         "kinds", "slots", "games", "version", "host", "calls", "errors", "lost", "last_error",
                         "last_error_at")}} for n, w in sorted(self.workers.items())]
            return {"workers": rows, "pending": len(self.pending), "local_calls": self.local["calls"],
                    "fallbacks": self.local["fallbacks"], "extra_games": min(MAX_EXTRA_GAMES, sum(
                        w["games"] for n, w in self.workers.items() if self.online(n))),
                    "enabled": bool(os.environ.get("WEB5_WORKER_TOKEN"))}


POOL = Pool()
