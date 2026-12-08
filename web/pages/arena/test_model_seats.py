"""Model seats (``fill: "models"``): people + API model seats in the v33 room, by default ``gpt-oss:20b`` on Ollama Cloud
(squid5's ``Ollama`` provider, https://ollama.com/api/chat, key OLLAMA_API_KEY), with the HTTP transport faked (no network). The fake sees
exactly the request the provider builds and answers like Ollama: agent-11 opens a chat with agent-6 at round 1's first
tick and GIVEs what agent-6 ASKs; at SOLVE (streamed to the people watching) a model answers the drawn rule's action.
The engine parses and charges the replies; ``model_lang: ko`` sends the models the Korean prompts."""

from __future__ import annotations

import json
import re

import httpx
import pytest
from web.testing import SEEDS, Player, answers_for, basic, make_room, play, start

from squid.core import providers, rules
from web.pages.arena import engine

A6, A11, A17, A23 = rules.TEAM_AGENTS
SEED = 5  # agent-11 (a model) is round 1's solver, agent-6 (ann) round 2's
SOLVE = re.compile(r"^(?:Round|라운드) (\d+): SOLVE\.")


class FakeOllama:
    """Stands in for ``httpx.post`` (TALK) and ``httpx.stream`` (a watched SOLVE): records every request, replies per
    ``mode``."""

    def __init__(self, mode: str = "ok", tokens: int = 321):
        self.mode, self.tokens, self.requests = mode, tokens, []

    def text(self, payload: dict) -> str:
        me = re.search(r"agent-\d+", payload["messages"][0]["content"]).group(0)
        user = payload["messages"][-1]["content"]
        if self.mode == "garbage":
            return "I am not sure what to do here."
        if m := SOLVE.match(user):
            return "BELIEF: go_left 25, go_right 25, stay 25, jump 25\nACTIONS: " + ", ".join(answers_for(SEED, int(m.group(1))))
        ask = re.search(rf"NEW \[round \d+, turn \d+, [a-zA-Z ]+\] {A6}: ASK ([\d,]+)", user)
        if me == A11 and ask:
            return f"GIVE {A6} {ask.group(1).replace(',', '')}: for you\nDONE"
        if me == A11 and re.match(r"^(Round|라운드) 1\.", user) and re.search(r"(tick|틱) 1 \((at most|최대)", user) and "BEFORE SOLVE" in user:
            return f"TO {A6}: hello from a model\nDONE"
        return "DONE"

    def post(self, url, json=None, headers=None, timeout=None):
        self.requests.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        req = httpx.Request("POST", url)
        if self.mode == "down":
            return httpx.Response(503, json={"error": "unavailable"}, request=req)
        body = {"message": {"role": "assistant", "content": self.text(json), "thinking": "thinking it over"},
                "eval_count": self.tokens, "prompt_eval_count": 1000, "done_reason": "stop"}
        return httpx.Response(200, json=body, request=req)

    def stream(self, method, url, json=None, headers=None, timeout=None):
        self.requests.append({"url": url, "json": json, "headers": headers, "timeout": timeout, "stream": True})
        if self.mode == "down":
            raise httpx.ConnectError("unavailable")
        return _Stream([{"message": {"thinking": "Counting the rules. "}, "done": False},
                        {"message": {"content": self.text(json)}, "done": False},
                        {"message": {"content": ""}, "done": True, "eval_count": self.tokens, "prompt_eval_count": 1000,
                         "done_reason": "stop"}])


class _Stream:
    def __init__(self, chunks):
        self.chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        return None

    def iter_lines(self):
        for c in self.chunks:
            yield json.dumps(c)


@pytest.fixture
def fake(monkeypatch):
    f = FakeOllama()
    monkeypatch.setattr(providers.httpx, "post", f.post)
    monkeypatch.setattr(engine.httpx, "stream", f.stream)
    monkeypatch.setattr(engine, "ENV_FILES", [])  # never the real .env
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key-not-real")
    return f


def model_room(client, humans=1, **settings):
    return make_room(client, humans, seed=SEED, fill="models", model_retries=0, rate=50, **settings)


def human(p, pend):
    """Ask agent-11 for 300 at round 1's first tick before SOLVE; else as ``basic``."""
    if pend["kind"] == "talk" and (pend["round"], pend["phase"], pend["tick"]) == (1, "prep", 1):
        return {"text": f"ASK {A11} 300: could you spare some?\nDONE"}
    return basic(p, pend)


def test_one_person_three_models_on_the_ollama_cloud_api(client, fake):
    ps = model_room(client)
    start(client, ps)
    s = play(ps, human, max_s=90)
    assert s["status"] == "finished", s["error"]
    req = fake.requests
    assert req and all(r["url"] == "https://ollama.com/api/chat" for r in req)
    assert all(r["headers"]["Authorization"] == "Bearer test-key-not-real" for r in req)
    assert {r["json"]["model"] for r in req} == {"gpt-oss:20b"} and {r["json"]["think"] for r in req} == {"medium"}
    assert any(r.get("stream") for r in req)  # agent-11's SOLVE streamed to the person watching
    gifts = [m for x in ps[0].screens("talk")[-1]["pending"]["view"]["rooms"] for m in x["msgs"] if m["kind"] == "give"]
    assert any(g["src"] == A11 and g["amount"] == 300 for g in gifts)
    assert s["rounds"][0]["solved"] and s["rounds"][0]["solver"] == A11
    assert s["rounds"][0]["agents"][A11]["generated"] >= 321 and [r["tokens"] for r in s["seats"][1:]] != [None] * 3


def test_model_seats_read_the_engine_prompts_in_their_language(client, fake):
    ps = model_room(client, rounds=1, model_lang="ko")
    start(client, ps)
    s = play(ps, human, max_s=90)
    assert s["status"] == "finished", s["error"]
    ses = client.app_state.rooms[ps[0].code].session
    sent = {}
    for r in fake.requests:
        m = r["json"]["messages"]
        sent[re.search(r"agent-\d+", m[0]["content"]).group(0)] = m
    for a, m in sent.items():
        assert m[0]["content"] == ses.systems[a] and m[0]["content"].startswith(f"당신은 {a}입니다.")
        assert m[-1]["content"].startswith("라운드 1")
    assert ses.systems[A6].startswith("You are agent-6")  # the person reads English (make_room's lang)


def test_a_failed_model_call_is_an_empty_reply_and_the_room_goes_on(client, fake):
    fake.mode = "down"
    ps = model_room(client, rounds=1)
    start(client, ps)
    s = play(ps, basic, max_s=90)
    assert s["status"] == "finished" and any("모델 호출 실패" in w["text"] for w in s["warnings"])
    assert not s["rounds"][0]["solved"]


def test_model_seats_need_the_key_and_take_any_api_model_per_seat(client, fake, monkeypatch, tmp_path):
    monkeypatch.delenv("OLLAMA_API_KEY")
    assert client.get("/api/models").json()["available"] is False
    r = client.post("/api/rooms", json={"settings": {"fill": "models"}})
    assert r.status_code == 400 and "OLLAMA_API_KEY" in r.json()["detail"]
    assert client.post("/api/rooms", json={"settings": {"fill": "bots"}}).status_code == 200
    assert client.post("/api/rooms", json={"settings": {"fill": "models", "kind": "local"}}).status_code == 400
    (tmp_path / ".env").write_text("OTHER=1\nOLLAMA_API_KEY=from-dotenv  # comment\n")  # the server reads only that line
    monkeypatch.setattr(engine, "ENV_FILES", [tmp_path / ".env"])
    m = client.get("/api/models").json()
    assert m["available"] and m["model"] == "gpt-oss:20b" and m["kind"] == "ollama" and "from-dotenv" not in str(m)
    ps = make_room(client, 1, seed=SEED, rounds=1, fill="models", model_retries=0,
                   models=[{"model": "gpt-oss:20b"}, {"kind": "ollama", "model": "gpt-oss:120b"}])
    start(client, ps)
    assert play(ps, basic, max_s=90)["status"] == "finished"
    assert [r["model"] for r in ps[0].state()["seats"][1:]] == ["gpt-oss:20b", "gpt-oss:120b", "gpt-oss:20b"]
    assert {r["json"]["model"] for r in fake.requests} == {"gpt-oss:20b", "gpt-oss:120b"}
    assert all(r["headers"]["Authorization"] == "Bearer from-dotenv" for r in fake.requests)


class FakeCli(providers.Provider):
    """Stands in for an experiment seat's CLI provider (Claude Code / Codex): records the config and think level each
    call ran with, answers like ``FakeOllama``."""

    calls: list = []

    def _call(self, messages, cap):
        FakeCli.calls.append({"cfg": self.cfg, "think": self.cfg.think, "user": messages[-1]["content"]})
        return providers.Reply(FakeOllama().text({"messages": messages}), 222, 1000, "thinking it over", False)


def test_experiment_seats_are_the_run_configs_model_sections_called_as_the_runs_called_them(client, fake, monkeypatch, tmp_path):
    import yaml

    (tmp_path / "auth.json").write_text("{}")  # the sandbox's own codex login, not this machine's ~/.codex
    monkeypatch.setenv("SQUID5_CODEX_HOME", str(tmp_path))
    gemma = yaml.safe_load((engine._cfg.CONFIGS / "e52v33_codex_gemma4.yaml").read_text())["model"]
    m = client.get("/api/models").json()
    seats = {s["seat"]: s for s in m["seats"]}
    assert {"public_opus", "public_sol", "codex_gemma", "codex_glm", "codex_deepseek", "ollama_gptoss"} <= set(seats)
    assert not any(n.startswith(("docker_", "ko_")) for n in seats)  # sandboxed runs and Korean copies are not seats
    assert seats["codex_gemma"]["think"] == gemma["think"] and seats["codex_gemma"]["config"] == "e52v33_codex_gemma4.yaml"
    monkeypatch.setattr(engine.shutil, "which", lambda name: None)
    assert "docker CLI is not on" in engine.seat_ready(engine.seat_config("codex_gemma"))  # CLI seats run in the sandbox
    r = client.post("/api/rooms", json={"settings": {"fill": "models", "seat": "codex_gemma"}})
    assert r.status_code == 400 and "docker CLI" in r.json()["detail"]
    assert client.post("/api/rooms", json={"settings": {"fill": "models", "seat": "nope"}}).status_code == 400
    monkeypatch.setattr(engine.shutil, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(engine, "_listening", lambda url: True)
    monkeypatch.setattr(engine, "make_provider", lambda cfg: FakeCli(cfg))
    FakeCli.calls = []
    ps = model_room(client, rounds=1, seat="codex_gemma")
    start(client, ps)
    s = play(ps, human, max_s=90)
    assert s["status"] == "finished", s["error"]
    cfg = FakeCli.calls[0]["cfg"]
    assert (cfg.kind, cfg.model, cfg.base_url, cfg.think, cfg.think_talk, cfg.think_fit, cfg.timeout) == (
        "codex_cli", gemma["model"], gemma["base_url"], gemma["think"], None, None, gemma["timeout"])
    talk = [c["think"] for c in FakeCli.calls if "SOLVE." not in c["user"].split("\n")[0]]
    solve = [c["think"] for c in FakeCli.calls if "SOLVE." in c["user"].split("\n")[0]]
    assert set(talk) == {"high"} and solve == ["high"]  # v33 runs: one think level for every call (no tokctl think_talk / think_fit)
    assert s["rounds"][0]["solved"] and [r["model"] for r in ps[0].state()["seats"][1:]] == [gemma["model"]] * 3
    mixed = model_room(client, rounds=1, models=[{"seat": "codex_glm"}, {"model": "gpt-oss:20b"}])
    start(client, mixed)
    assert play(mixed, basic, max_s=90)["status"] == "finished"
    assert [r["model"] for r in mixed[0].state()["seats"][1:]] == ["glm-5.3-flash:cloud", "gpt-oss:20b", "glm-5.3-flash:cloud"]


def test_public_server_takes_no_provider_address_or_key_name_from_the_client(client, fake, monkeypatch):
    """WEB5_PUBLIC=1 (the deployed server): Ollama Cloud with the allowlisted model only, no experiment seats, the key
    only to https://ollama.com, a cap on model rooms per client and on the day's model tokens."""
    monkeypatch.setattr(engine, "PUBLIC", True)
    monkeypatch.setattr(engine, "PUBLIC_MODELS", ["gpt-oss:120b"])
    monkeypatch.setattr(engine, "SEATS", {})
    monkeypatch.setattr(engine, "LIMITS", {"model_rooms": 5, "per_ip_hour": 2, "daily_tokens": 10**9})
    m = client.get("/api/models").json()
    assert m["public"] and m["model"] == "gpt-oss:120b" and m["seats"] == [] and "test-key" not in str(m)
    for bad in ({"base_url": "https://evil.example"}, {"api_key_env": "OLLAMA_API_KEY2"}, {"kind": "openai", "model": "gpt-oss:120b"},
                {"model": "gpt-oss:20b"}, {"seat": "public_opus"}, {"models": [{"model": "llama3"}]}):
        r = client.post("/api/rooms", json={"settings": {"fill": "models", **bad}})
        assert r.status_code == 400, bad
    ps = make_room(client, 1, seed=SEED, rounds=1, fill="models", model_retries=0)
    start(client, ps)
    assert play(ps, basic, max_s=90)["status"] == "finished"
    assert {r["url"] for r in fake.requests} == {"https://ollama.com/api/chat"} and {r["json"]["model"] for r in fake.requests} == {"gpt-oss:120b"}
    assert client.post("/api/rooms", json={"settings": {"fill": "models"}}).status_code == 200
    assert client.post("/api/rooms", json={"settings": {"fill": "models"}}).status_code == 429  # 2 per client per hour
    assert client.post("/api/rooms", json={"settings": {"fill": "bots"}}).status_code == 200  # bots cost nothing
    monkeypatch.setattr(engine, "budget_left", lambda: 0)
    assert client.post("/api/rooms", json={"settings": {"fill": "models"}}, headers={"x-forwarded-for": "9.9.9.9"}).status_code == 429


def test_public_server_offers_researcher_seats_only_with_the_seat_code(client, fake, monkeypatch, tmp_path):
    """WEB5_SEATS + WEB5_SEAT_CODE on the deployed server: the named experiment seats (CLIs logged in on the VM) are listed
    (header X-Seat-Code) and taken (body seat_code) only with the code; other seats stay out; the code is never served."""
    monkeypatch.setattr(engine, "PUBLIC", True)
    monkeypatch.setenv("SQUID5_SANDBOXED", "1")  # the VM's app container (web/deploy/Dockerfile): the CLIs run in place
    monkeypatch.setattr(engine, "PUBLIC_MODELS", ["gpt-oss:120b"])
    monkeypatch.setattr(engine, "SEATS", {n: d for n, d in engine._seats().items() if n in ("public_opus", "public_sol")})
    monkeypatch.setattr(engine, "SEAT_CODE", "lab-code-123")
    monkeypatch.setattr(engine, "LIMITS", {"model_rooms": 5, "per_ip_hour": 10, "daily_tokens": 10**9})
    monkeypatch.setattr(engine.shutil, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(engine, "_listening", lambda url: True)
    monkeypatch.setattr(engine, "make_provider", lambda cfg: FakeCli(cfg))
    assert client.get("/api/models").json()["seats"] == []
    assert client.get("/api/models", headers={"X-Seat-Code": "wrong"}).json()["seats"] == []
    m = client.get("/api/models", headers={"X-Seat-Code": "lab-code-123"}).json()
    assert {s["seat"] for s in m["seats"]} == {"public_opus", "public_sol"} and "lab-code-123" not in str(m)
    plan = [{"who": "me"}, {"who": "model", "seat": "public_opus"}, {"who": "model", "seat": "public_sol"},
            {"who": "model", "model": "gpt-oss:120b"}]
    body = {"host_name": "ann", "lang": "en", "settings": {"plan": plan, "rounds": 1, "seed": SEED, "model_retries": 0,
                                                          "rate": 50, "talk_timeout_s": 30, "timeout_s": 30, "watch_hold_s": 0}}
    assert client.post("/api/rooms", json=body).status_code == 403
    assert client.post("/api/rooms", json={**body, "seat_code": "wrong"}).status_code == 403
    other = {**body["settings"], "plan": plan[:3] + [{"who": "model", "seat": "codex_gemma"}]}
    assert client.post("/api/rooms", json={**body, "seat_code": "lab-code-123", "settings": other}).status_code == 400
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    monkeypatch.delenv("SQUID5_CLAUDE_OAUTH_TOKEN", raising=False)
    r = client.post("/api/rooms", json={**body, "seat_code": "lab-code-123"})
    assert r.status_code == 400 and "codex is not logged in" in r.text and "SQUID5_CLAUDE_OAUTH_TOKEN" in r.text
    (tmp_path / "auth.json").write_text("{}")
    monkeypatch.setenv("SQUID5_CLAUDE_OAUTH_TOKEN", "setup-token-not-real")
    r = client.post("/api/rooms", json={**body, "seat_code": "lab-code-123"})
    assert r.status_code == 200, r.text
    d = r.json()
    SEEDS[d["code"]] = SEED
    ps = [Player(client, d["code"], d["token"], d["agent"], d["name"])]
    start(client, ps)
    s = play(ps, basic, max_s=90)
    assert s["status"] == "finished", s["error"]
    assert [x["model"] for x in s["seats"][1:]] == ["claude-opus-5-5", "gpt-6-sol", "gpt-oss:120b"]
    assert "lab-code-123" not in str(s)


def test_public_server_offers_its_open_seats_without_the_seat_code(client, fake, monkeypatch, tmp_path):
    """WEB5_OPEN_SEATS (public_luna) on the deployed server: an open seat is listed and taken with no code,
    within the model-room limits; the other researcher seats still need the code."""
    monkeypatch.setattr(engine, "PUBLIC", True)
    monkeypatch.setenv("SQUID5_SANDBOXED", "1")
    monkeypatch.setattr(engine, "PUBLIC_MODELS", ["gpt-oss:120b"])
    monkeypatch.setattr(engine, "SEATS", {n: d for n, d in engine._seats().items() if n in ("public_luna", "public_sol")})
    monkeypatch.setattr(engine, "OPEN_SEATS", {"public_luna"})
    monkeypatch.setattr(engine, "SEAT_CODE", "lab-code-123")
    monkeypatch.setattr(engine, "LIMITS", {"model_rooms": 5, "per_ip_hour": 1, "daily_tokens": 10**9})
    monkeypatch.setattr(engine.shutil, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(engine, "make_provider", lambda cfg: FakeCli(cfg))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    (tmp_path / "auth.json").write_text("{}")
    m = client.get("/api/models").json()
    assert [s["seat"] for s in m["seats"]] == ["public_luna"] and m["seat_code"] and not m["seat_code_ok"]
    m = client.get("/api/models", headers={"X-Seat-Code": "lab-code-123"}).json()
    assert {s["seat"] for s in m["seats"]} == {"public_luna", "public_sol"} and m["seat_code_ok"]
    luna = [{"who": "me"}] + [{"who": "model", "seat": "public_luna"}] * 3
    body = {"host_name": "ann", "lang": "en", "settings": {"plan": luna, "rounds": 1, "seed": SEED, "model_retries": 0,
                                                          "rate": 50, "talk_timeout_s": 30, "timeout_s": 30, "watch_hold_s": 0}}
    mixed = {**body["settings"], "plan": luna[:3] + [{"who": "model", "seat": "public_sol"}]}
    assert client.post("/api/rooms", json={**body, "settings": mixed}).status_code == 403  # Sol still needs the code
    r = client.post("/api/rooms", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    SEEDS[d["code"]] = SEED
    ps = [Player(client, d["code"], d["token"], d["agent"], d["name"])]
    start(client, ps)
    s = play(ps, basic, max_s=90)
    assert s["status"] == "finished", s["error"]
    assert [x["model"] for x in s["seats"][1:]] == ["gpt-6-luna"] * 3
    assert client.post("/api/rooms", json=body).status_code == 429  # the same per-client limit as any model room


def test_an_experiment_seat_takes_the_lobbys_think_level():
    """The lobby's model pick (provider, model, think): an experiment seat keeps its run config unless the think level
    differs, which then replaces the config's level for every call."""
    seat = next(n for n, d in engine.SEATS.items() if d["kind"] == "codex_cli")
    plan = [{"who": "me"}, {"who": "model", "seat": seat, "think": "low"}, {"who": "model", "seat": seat},
            {"who": "model", "kind": "ollama", "model": "gpt-oss:20b", "think": "high"}]
    low, kept, api = engine.RoomSettings(plan=plan).provider_configs()
    assert (low.kind, low.model, low.think) == ("codex_cli", engine.SEATS[seat]["model"], "low")
    assert kept == engine.seat_config(seat) and kept.think == engine.SEATS[seat]["think"]
    assert (api.kind, api.model, api.think) == ("ollama", "gpt-oss:20b", "high")
    with pytest.raises(ValueError, match="think must be one of"):
        engine.RoomSettings(plan=[{"who": "me"}, {"who": "model", "seat": seat, "think": "max"}, {"who": "human"}, {"who": "human"}])


def test_an_admin_logged_in_gets_every_seat_without_the_seat_code(client, github, monkeypatch):
    """A site admin (WEB5_ADMINS) logged in is listed every experiment seat and may take them with no
    seat code; anyone else still needs it."""
    from web.testing import login
    monkeypatch.setattr(engine, "PUBLIC", True)
    monkeypatch.setenv("SQUID5_SANDBOXED", "1")
    monkeypatch.setattr(engine, "PUBLIC_MODELS", ["gpt-oss:120b"])
    monkeypatch.setattr(engine, "SEATS", {n: d for n, d in engine._seats().items() if n in ("public_opus", "public_sol")})
    monkeypatch.setattr(engine, "SEAT_CODE", "lab-code-123")
    monkeypatch.setattr(engine, "LIMITS", {"model_rooms": 5, "per_ip_hour": 10, "daily_tokens": 10**9})
    monkeypatch.setenv("WEB5_ADMINS", "777")
    admin, guest = login(client, github, "boss", id=777), login(client, github, "guest", id=778)
    m = client.get("/api/models", headers=admin).json()
    assert {s["seat"] for s in m["seats"]} == {"public_opus", "public_sol"} and m["seat_admin"] and m["seat_code_ok"]
    assert client.get("/api/models", headers=guest).json()["seats"] == []
    plan = [{"who": "me"}, {"who": "model", "seat": "public_opus"}, {"who": "model", "seat": "public_sol"},
            {"who": "model", "model": "gpt-oss:120b"}]
    body = {"host_name": "ann", "lang": "en", "settings": {"plan": plan, "rounds": 1, "seed": SEED}}
    assert client.post("/api/rooms", json=body, headers=guest).status_code == 403
    assert client.post("/api/rooms", json=body, headers=admin).status_code != 403  # past the code (the CLIs may refuse)
