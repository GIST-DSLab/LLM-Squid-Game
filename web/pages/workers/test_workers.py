"""Workers (arena/workers.py, web/pages/workers): another computer answers the server's model calls. A call goes to a
connected worker that serves its kind and comes back as the reply (or the error) it would have been here; a call no
worker takes in time, or whose worker goes quiet, runs here. The worker routes need the shared token; the status is
for admins. End to end: a model room's seats play through a worker that answers over the HTTP API."""

from __future__ import annotations

import threading
import time

import pytest
from web.testing import login, needs_arena

from arena import endpoint, settings as arena_settings, workers
from squid.core.providers import ProviderConfig, Reply

TOKEN = "worker-token-not-real"
OLLAMA = workers.provider_spec(ProviderConfig(kind="ollama", model="gpt-oss:20b", api_key_env="OLLAMA_API_KEY"))
INFO = {"slots": 2, "games": 3, "kinds": ["ollama", "registered"], "host": "lab", "version": "abc123"}
H = {"X-Worker-Token": TOKEN}


@pytest.fixture
def pool(monkeypatch):
    p = workers.Pool(pickup_s=0.3, stale_s=0.6)
    monkeypatch.setattr(workers, "POOL", p)
    monkeypatch.setenv("WEB5_WORKER_TOKEN", TOKEN)
    return p


def in_thread(fn):
    """Run ``fn`` as a seat would (its own thread); ``.get()`` waits for its result or raises its error."""
    out: dict = {}

    def run():
        try:
            out["value"] = fn()
        except Exception as err:  # noqa: BLE001
            out["error"] = err

    t = threading.Thread(target=run, daemon=True)
    t.start()

    class Handle:
        def get(self, timeout=10.0):
            t.join(timeout)
            assert not t.is_alive(), "the call is still waiting"
            if "error" in out:
                raise out["error"]
            return out["value"]
    return Handle()


def local(text="here"):
    return lambda: Reply(text, 7)


def test_no_worker_runs_the_call_here(pool):
    assert pool.call(OLLAMA, [], 100, None, local()).text == "here"
    assert pool.status()["local_calls"] == 1 and pool.extra_games() == 0


def test_a_worker_takes_the_call_and_its_reply_comes_back(pool):
    pool.beat("lab", INFO)
    h = in_thread(lambda: pool.call(OLLAMA, [{"role": "user", "content": "hi"}], 100, "talk", local()))
    call = pool.take("lab", INFO, wait_s=2)
    assert call["spec"] == OLLAMA and call["cap"] == 100 and call["kind"] == "talk"
    assert pool.status()["workers"][0]["busy"] == 1
    assert pool.answer("lab", call["id"], {"reply": {"text": "there", "out_tokens": 9}})
    assert h.get() == Reply("there", 9)
    w = pool.status()["workers"][0]
    assert (w["calls"], w["busy"], w["online"], w["version"]) == (1, 0, True, "abc123")
    assert pool.extra_games() == 3 and pool.status()["local_calls"] == 0


def test_a_kind_no_worker_serves_runs_here(pool):
    pool.beat("lab", {**INFO, "kinds": ["registered"]})
    assert pool.call(OLLAMA, [], 100, None, local()).text == "here"
    assert pool.take("lab", INFO, wait_s=0) is None  # nothing was queued for it


def test_a_call_beyond_the_workers_slots_runs_here_at_once(pool):
    pool.beat("lab", {**INFO, "slots": 1})
    h = in_thread(lambda: pool.call(OLLAMA, [], 100, None, local("worker")))
    call = pool.take("lab", INFO | {"slots": 1}, wait_s=2)
    t0 = time.time()
    assert pool.call(OLLAMA, [], 100, None, local()).text == "here" and time.time() - t0 < 0.2
    pool.answer("lab", call["id"], {"reply": {"text": "there", "out_tokens": 1}})
    assert h.get().text == "there" and pool.status()["fallbacks"] == 0


def test_a_call_no_worker_takes_in_time_runs_here(pool):
    pool.beat("lab", INFO)
    assert pool.call(OLLAMA, [], 100, None, local()).text == "here"
    assert pool.status()["fallbacks"] == 1 and pool.status()["pending"] == 0


def test_a_call_whose_worker_goes_quiet_runs_here_and_its_late_answer_is_dropped(pool):
    pool.beat("lab", INFO)
    h = in_thread(lambda: pool.call(OLLAMA, [], 100, None, local()))
    call = pool.take("lab", INFO, wait_s=2)
    assert h.get().text == "here"  # the worker sent nothing more for stale_s
    assert not pool.answer("lab", call["id"], {"reply": {"text": "late", "out_tokens": 1}})
    w = pool.status()["workers"][0]
    assert w["lost"] == 1 and not w["online"] and pool.extra_games() == 0


def test_a_workers_error_is_the_error_the_call_would_have_raised(pool):
    pool.beat("lab", INFO)
    reg = {"type": "registered", "conn": {"base_url": "https://models.example.com/v1"}}
    h = in_thread(lambda: pool.call(reg, [], 100, None, local()))
    call = pool.take("lab", INFO, wait_s=2)
    pool.answer("lab", call["id"], {"error": "no usage", "kind": "no_usage"})
    with pytest.raises(endpoint.EndpointError) as err:
        h.get()
    assert err.value.kind == "no_usage"
    h = in_thread(lambda: pool.call(OLLAMA, [], 100, None, local()))
    pool.answer("lab", pool.take("lab", INFO, wait_s=2)["id"], {"error": "HTTPError: 503", "kind": None})
    with pytest.raises(workers.RemoteError):
        h.get()
    assert pool.status()["workers"][0]["errors"] == 2 and pool.status()["workers"][0]["last_error"] == "HTTPError: 503"


def test_the_workers_add_at_most_max_extra_games(pool):
    for i in range(5):
        pool.beat(f"w{i}", INFO)
    assert pool.extra_games() == workers.MAX_EXTRA_GAMES


def test_the_worker_routes_need_the_token_and_the_status_is_for_admins(client, github, monkeypatch, pool):
    body = {"name": "lab", "info": INFO}
    assert client.post("/api/workers/beat", json=body).status_code == 401
    assert client.post("/api/workers/beat", json=body, headers={"X-Worker-Token": "wrong"}).status_code == 401
    assert client.post("/api/workers/beat", json=body, headers=H).json() == {"ok": True}
    assert client.post("/api/workers/take", json={"info": INFO}, headers=H).status_code == 422  # no name
    monkeypatch.setenv("WEB5_ADMINS", "777")
    assert client.get("/api/workers").status_code in (401, 403)
    assert client.get("/api/workers", headers=login(client, github, "ann")).status_code == 403
    s = client.get("/api/workers", headers=login(client, github, "boss", id=777)).json()
    assert s["enabled"] and [w["name"] for w in s["workers"]] == ["lab"] and s["workers"][0]["online"]
    assert s["server"]["evaluation_limit"] == arena_settings.CONCURRENT_GAMES + INFO["games"]
    monkeypatch.delenv("WEB5_WORKER_TOKEN")
    assert client.post("/api/workers/beat", json=body, headers=H).status_code == 404


def worker_loop(client, stop: threading.Event, answered: list) -> None:
    """A worker inside the test: asks the server for calls over HTTP and answers each with ``run_call``."""
    while not stop.is_set():
        call = client.post("/api/workers/take", json={"name": "lab", "info": INFO | {"slots": 8}}, headers=H).json()["call"]
        if call:
            result = workers.run_call(call)
            answered.append(result)
            client.post("/api/workers/answer", json={"name": "lab", "id": call["id"], "result": result}, headers=H)


@needs_arena
def test_a_model_room_plays_through_a_worker(client, monkeypatch, pool):
    from web.pages.arena import engine
    from web.pages.arena.test_model_seats import FakeOllama, model_room
    from web.testing import basic, play, start
    from squid.core import providers

    fake = FakeOllama()
    monkeypatch.setattr(providers.httpx, "post", fake.post)
    monkeypatch.setattr(engine, "ENV_FILES", [])
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key-not-real")
    monkeypatch.setattr("web.pages.workers.TAKE_WAIT_S", 0.2)
    pool.stale_s = 30.0
    stop, answered = threading.Event(), []
    t = threading.Thread(target=worker_loop, args=(client, stop, answered), daemon=True)
    t.start()
    try:
        deadline = time.time() + 5
        while not pool.serves("ollama") and time.time() < deadline:
            time.sleep(0.05)
        ps = model_room(client, rounds=1)
        start(client, ps)
        s = play(ps, basic, max_s=90)
    finally:
        stop.set()
        t.join(5)
    assert s["status"] == "finished", s["error"]
    assert answered and all("reply" in r for r in answered)
    assert pool.status()["workers"][0]["calls"] == len(answered)
    # every model call the room made without a watcher's stream went to the worker
    assert len([r for r in fake.requests if not r.get("stream")]) == len(answered)
