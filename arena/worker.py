"""A worker: answers the arena server's model calls (arena/workers.py) from another computer. Run it in its image
(web/deploy/worker/), where the Claude and Codex CLIs run in place as on the server:

    WEB5_SERVER=https://<arena api> WEB5_WORKER_TOKEN=... WEB5_WORKER_NAME=dslab-desktop python -m arena.worker

    WEB5_WORKER_SLOTS   calls at once (default 8): one thread each, asking the server for a call and answering it
    WEB5_WORKER_GAMES   games it adds to the server's limits while it is connected (default 2)
    WEB5_WORKER_KINDS   the kinds it offers (default: what this machine can call: "registered" always, "ollama" with
                        OLLAMA_API_KEY, "claude_cli" with SQUID5_CLAUDE_OAUTH_TOKEN, "codex_cli" with a codex login at
                        CODEX_HOME). A kind it offers but cannot call fails the call (the server does not run it again).

It keeps nothing: a call's messages and a registered model's key live only in memory for that call. When the server
is unreachable it waits and asks again; the server runs every call itself meanwhile.
"""

from __future__ import annotations

import logging
import os
import shutil
import socket
import threading
import time

import httpx

from squid.core.providers import codex_home

from .workers import run_call

log = logging.getLogger("arena.worker")


def kinds() -> list[str]:
    if os.environ.get("WEB5_WORKER_KINDS"):
        return [k.strip() for k in os.environ["WEB5_WORKER_KINDS"].split(",") if k.strip()]
    out = ["registered"]
    if os.environ.get("OLLAMA_API_KEY"):
        out.append("ollama")
    if os.environ.get("SQUID5_CLAUDE_OAUTH_TOKEN") and shutil.which("claude"):
        out.append("claude_cli")
    if (codex_home() / "auth.json").is_file() and shutil.which("codex"):
        out.append("codex_cli")
    return out


class Worker:
    def __init__(self, server: str, token: str, name: str, slots: int, games: int):
        self.server, self.name = server.rstrip("/"), name
        self.headers = {"X-Worker-Token": token}
        self.info = {"slots": slots, "games": games, "kinds": kinds(), "host": socket.gethostname(),
                     "version": os.environ.get("WEB5_WORKER_VERSION", "")}
        self.slots, self.stopping = slots, threading.Event()

    def _post(self, path: str, body: dict, timeout: float = 40.0) -> httpx.Response:
        return httpx.post(f"{self.server}{path}", json={"name": self.name, **body}, headers=self.headers,
                          timeout=timeout)

    def beat(self) -> None:
        while not self.stopping.wait(10.0):
            try:
                self._post("/api/workers/beat", {"info": self.info}, timeout=15.0)
            except httpx.HTTPError:
                pass

    def slot(self, i: int) -> None:
        wait = 2.0
        while not self.stopping.is_set():
            try:
                r = self._post("/api/workers/take", {"info": self.info})
                r.raise_for_status()
                call = r.json().get("call")
                wait = 2.0
            except httpx.HTTPError as err:
                log.warning("slot %s: server unreachable (%s); again in %.0f s", i, type(err).__name__, wait)
                self.stopping.wait(wait)
                wait = min(60.0, wait * 2)
                continue
            if not call:
                continue
            t0 = time.time()
            result = run_call(call)
            log.info("call %s (%s) %s in %.1f s", call["id"], call["spec"]["type"],
                     "ok" if "reply" in result else "failed", time.time() - t0)
            for attempt in range(5):  # the answer matters: a lost one makes the server run the call again
                try:
                    self._post("/api/workers/answer", {"id": call["id"], "result": result}, timeout=30.0)
                    break
                except httpx.HTTPError:
                    self.stopping.wait(2.0 * (attempt + 1))

    def run(self) -> None:
        log.info("worker %s -> %s: %s slots, kinds %s", self.name, self.server, self.slots, ", ".join(self.info["kinds"]))
        threads = [threading.Thread(target=self.beat, daemon=True)]
        threads += [threading.Thread(target=self.slot, args=(i + 1,), daemon=True) for i in range(self.slots)]
        for t in threads:
            t.start()
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            self.stopping.set()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # not a line per long-poll
    Worker(os.environ["WEB5_SERVER"], os.environ["WEB5_WORKER_TOKEN"],
           os.environ.get("WEB5_WORKER_NAME") or socket.gethostname(),
           int(os.environ.get("WEB5_WORKER_SLOTS") or 8), int(os.environ.get("WEB5_WORKER_GAMES") or 2)).run()


if __name__ == "__main__":
    main()
