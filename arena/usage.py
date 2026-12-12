"""What the server's model calls generated, by day, next to what the plan they ran on says about its limit (the admin
page web/pages/admin). Tables made on first use in the web store's database.

    Usage.record(kind, model, source, in_tokens, out_tokens)
        one answered call of a seat the lab's own login or key pays for (an experiment seat, a public model seat; never
        a registered model's endpoint, which is its Owner's). ``kind`` is the provider kind (codex_cli = the ChatGPT
        subscription Codex is logged in with, claude_cli = the Claude subscription, ollama = the Ollama Cloud key);
        ``source`` is "room" (a person's arena room) or "evaluation" (a registered model's evaluation game).
        A failed call is not counted: no backend says what it generated.
    Usage.view(days)
        the last ``days`` days (KST dates, newest first): per kind, model and source the calls and tokens in / out;
        per kind the plan's limit readings of that day (first, last and how much it rose); and each plan's limit now.

A plan's limit is read from its provider by ``readers[kind]`` (``READERS``: Codex and Claude; Ollama offers no such
reading), at most every READ_EVERY_S while that kind's calls are being recorded and every FRESH_S when an
admin looks. A reading is the whole account's: calls made elsewhere on the same login are in it too.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Callable

from squid.core.providers import DOCKER, CodexCLI, ProviderConfig, codex_home, in_container, sandbox_root

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS model_usage (day TEXT, kind TEXT, model TEXT, source TEXT, calls INTEGER, "
    "in_tokens INTEGER, out_tokens INTEGER, PRIMARY KEY (day, kind, model, source))",
    "CREATE TABLE IF NOT EXISTS plan_limits (at REAL, kind TEXT, window_mins INTEGER, used_percent INTEGER, "
    "resets_at REAL)",
)
READ_EVERY_S = 30 * 60  # a plan's limit is read this often while its calls are being recorded
FRESH_S = 5 * 60  # an admin's look reads it again when the last reading is older
READ_TIMEOUT_S = 40


def day_of(t: float) -> str:
    """The KST date of epoch seconds *t* (the run folders' dates are KST too)."""
    return time.strftime("%Y-%m-%d", time.gmtime(t + 9 * 3600))


def codex_limits() -> dict:
    """The Codex login's plan and rate-limit windows as the CLI's app server reports them (``account/rateLimits/read``):
    {"plan", "windows": [{"window_mins", "used_percent", "resets_at"}]}. Run like a Codex seat's call: in the sandbox
    image with a copy of the login, and a login the CLI refreshed goes back to CODEX_HOME."""
    home = str(codex_home())
    if not os.path.isfile(f"{home}/auth.json"):
        raise RuntimeError("no codex login on this server")
    asks = [{"method": "initialize", "id": 0, "params": {"clientInfo": {"name": "squid5-arena", "title": "squid5 arena", "version": "1"}}},
            {"method": "initialized", "params": {}}, {"method": "account/rateLimits/read", "id": 1}]
    docker = not in_container()
    if docker:
        sandbox_root().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=sandbox_root() if docker else None) as cwd:
        os.makedirs(f"{cwd}/home")
        shutil.copyfile(f"{home}/auth.json", f"{cwd}/home/auth.json")
        name = f"squid5-{uuid.uuid4().hex}"
        cmd = ([*DOCKER, "--name", name, "-v", f"{cwd}:{cwd}", "-w", cwd, "-e", "CODEX_HOME", ProviderConfig(kind="codex_cli", model="").image, "codex"]
               if docker else [os.environ.get("SQUID5_CODEX_BIN") or shutil.which("codex") or "codex"]) + ["app-server"]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                cwd=cwd, env={**os.environ, "CODEX_HOME": f"{cwd}/home"})

        def stop() -> None:  # the app server answers only while its stdin is open, so it is ended here, not by EOF
            if docker:
                subprocess.run(["docker", "kill", name], capture_output=True, timeout=30)
            proc.kill()

        timer = threading.Timer(READ_TIMEOUT_S, stop)
        timer.start()
        try:
            proc.stdin.write("".join(json.dumps(a) + "\n" for a in asks))
            proc.stdin.flush()
            answer = None
            for line in proc.stdout:
                try:
                    j = json.loads(line)
                except ValueError:
                    continue
                if j.get("id") == 1:
                    answer = j
                    break
        finally:
            timer.cancel()
            stop()
            proc.wait(timeout=30)
            CodexCLI._keep_login(f"{home}/auth.json", f"{cwd}/home/auth.json")
    if answer is None or "result" not in answer:
        raise RuntimeError(f"codex app-server: {str((answer or {}).get('error') or 'no answer')[:200]}")
    limits = answer["result"].get("rateLimits") or {}
    plan = limits.get("planType")
    if plan in (None, "unknown"):  # the login's own claim names plans the CLI's list does not
        plan = _plan_claim(f"{home}/auth.json") or plan
    return {"plan": plan, "windows": [
        {"window_mins": w.get("windowDurationMins"), "used_percent": w.get("usedPercent"), "resets_at": w.get("resetsAt")}
        for w in (limits.get("primary"), limits.get("secondary")) if w]}


def _plan_claim(auth: str) -> str | None:
    try:
        body = json.loads(open(auth).read())["tokens"]["id_token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return claims["https://api.openai.com/auth"]["chatgpt_plan_type"]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


CLAUDE_PROBE_MODEL = "claude-haiku-5-5"  # the one-token call whose answer carries the Claude plan's limit
CLAUDE_WINDOWS = (("5h", 300), ("7d", 7 * 24 * 60))  # the plan's windows as its headers name them, and their minutes


def claude_limits() -> dict:
    """The Claude login's (SQUID5_CLAUDE_OAUTH_TOKEN, ``claude setup-token``) rate-limit windows. That token may not
    read the account's usage page (it lacks the profile scope), so this makes the smallest call there is, one output
    token, and reads the limit headers every answer carries (``anthropic-ratelimit-unified-<window>-utilization`` and
    ``-reset``). The call itself counts against the plan, by a few tokens."""
    import httpx

    token = os.environ.get("SQUID5_CLAUDE_OAUTH_TOKEN")
    if not token:
        raise RuntimeError("no claude login on this server")
    r = httpx.post("https://api.anthropic.com/v1/messages", timeout=READ_TIMEOUT_S, headers={
        "Authorization": "Bearer " + token, "anthropic-beta": "oauth-2025-04-20", "anthropic-version": "2023-06-01"},
        json={"model": CLAUDE_PROBE_MODEL, "max_tokens": 1, "messages": [{"role": "user", "content": "hi"}],
              "system": "You are Claude Code, Anthropic's official CLI for Claude."})
    h = r.headers
    windows = [{"window_mins": mins, "used_percent": round(float(h[f"anthropic-ratelimit-unified-{name}-utilization"]) * 100),
                "resets_at": int(h[f"anthropic-ratelimit-unified-{name}-reset"])}
               for name, mins in CLAUDE_WINDOWS if f"anthropic-ratelimit-unified-{name}-utilization" in h]
    if not windows:
        raise RuntimeError(f"claude: HTTP {r.status_code}, no limit headers: {r.text[:200]}")
    return {"plan": None, "windows": windows}


READERS = {"codex_cli": codex_limits, "claude_cli": claude_limits}


class Usage:
    def __init__(self, store, clock: Callable[[], float], readers: dict[str, Callable[[], dict]] | None = None):
        """``store``: web.server.store.Store; ``clock``: now, in epoch seconds; ``readers``: per provider kind, what
        reads its plan's limit now (none: no limit is read; the served app passes READERS)."""
        self.store, self.clock, self.readers = store, clock, dict(readers or {})
        self.now: dict[str, dict] = {}  # kind -> the last reading: {"at", "plan", "windows"} or {"at", "error"}
        self.reading: set[str] = set()
        self.lock = threading.Lock()

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, SCHEMA)

    def record(self, kind: str, model: str, source: str, in_tokens: int, out_tokens: int) -> None:
        with self.store.lock:
            self._exec("INSERT INTO model_usage (day, kind, model, source, calls, in_tokens, out_tokens) "
                       "VALUES (?, ?, ?, ?, 1, ?, ?) ON CONFLICT (day, kind, model, source) DO UPDATE SET "
                       "calls = model_usage.calls + 1, in_tokens = model_usage.in_tokens + excluded.in_tokens, "
                       "out_tokens = model_usage.out_tokens + excluded.out_tokens",
                       (day_of(self.clock()), kind, model, source, int(in_tokens or 0), int(out_tokens or 0)))
        if self._due(kind, READ_EVERY_S):
            threading.Thread(target=self._read, args=(kind,), daemon=True).start()  # never holds up the game's call

    def _due(self, kind: str, max_age: float) -> bool:
        """Whether *kind*'s limit is to be read now; marks it as being read (``_read`` unmarks it)."""
        with self.lock:
            last = self.now.get(kind)
            if kind not in self.readers or kind in self.reading or (last and self.clock() - last["at"] < max_age):
                return False
            self.reading.add(kind)
            return True

    def _read(self, kind: str) -> None:
        try:
            got = {"at": self.clock(), **self.readers[kind]()}
            with self.store.lock:
                for w in got["windows"]:
                    self._exec("INSERT INTO plan_limits (at, kind, window_mins, used_percent, resets_at) VALUES (?, ?, ?, ?, ?)",
                               (got["at"], kind, w["window_mins"], w["used_percent"], w["resets_at"]))
        except Exception as err:  # noqa: BLE001 - a reading that fails is shown as such; it never stops a game
            got = {"at": self.clock(), "error": f"{type(err).__name__}: {err}"[:300]}
        with self.lock:
            self.now[kind] = got
            self.reading.discard(kind)

    def view(self, days: int = 30) -> dict:
        for kind in self.readers:
            if self._due(kind, FRESH_S):
                self._read(kind)
        now = self.clock()
        first = day_of(now - (days - 1) * 86400)
        with self.store.lock:
            rows = self._exec("SELECT day, kind, model, source, calls, in_tokens, out_tokens FROM model_usage "
                              "WHERE day >= ? ORDER BY day DESC, kind, model, source", (first,)).fetchall()
            readings = self._exec("SELECT at, kind, window_mins, used_percent FROM plan_limits WHERE at >= ? ORDER BY at",
                                  (now - (days + 1) * 86400,)).fetchall()  # a day more: the first day's rise
        out: dict[str, dict] = {}

        def day(d: str) -> dict:
            return out.setdefault(d, {"day": d, "rows": [], "limits": []})

        for d, kind, model, source, calls, tin, tout in rows:
            day(d)["rows"].append({"kind": kind, "model": model, "source": source, "calls": calls, "in_tokens": tin,
                                   "out_tokens": tout})
        before: dict[tuple, int] = {}
        spans: dict[tuple, dict] = {}
        for at, kind, mins, used in readings:
            prev = before.get((kind, mins))
            before[(kind, mins)] = used
            if day_of(at) < first:
                continue
            s = spans.setdefault((day_of(at), kind, mins), {"kind": kind, "window_mins": mins, "first": used, "rise": 0,
                                                            "readings": 0})
            # a fall is the window starting over: what it shows since then is all new
            s["rise"] += 0 if prev is None else used - prev if used >= prev else used
            s["last"], s["readings"] = used, s["readings"] + 1
        for (d, _, _), s in spans.items():
            day(d)["limits"].append(s)
        with self.lock:
            plans = [{"kind": k, **self.now.get(k, {})} for k in self.readers]
        return {"today": day_of(now), "days": [out[d] for d in sorted(out, reverse=True)], "plans": plans}
