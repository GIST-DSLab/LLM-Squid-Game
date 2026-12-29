"""Backends without network or docker: the Anthropic SDK adapter, the Docker wrapper for CLI seats, the probe."""

from __future__ import annotations

import json
import subprocess
import types

import anthropic
import pytest

from squid import __main__ as cli
from squid.core import providers as P

NS = types.SimpleNamespace

def fake_anthropic(monkeypatch, stop="end_turn"):
    seen = {}

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get_final_message(self):
            return NS(content=[NS(type="thinking", thinking="hm"), NS(type="text", text="ACTIONS: stay")],
                      usage=NS(output_tokens=321, input_tokens=50), stop_reason=stop)

    class Client:
        def __init__(self, **kw):
            seen["client"], self.messages = kw, self

        def stream(self, **kw):
            seen["call"] = kw
            return Stream()

    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    return seen

def test_anthropic_effort_is_adaptive_thinking_and_output_tokens_include_it(monkeypatch):
    seen = fake_anthropic(monkeypatch)
    r = P.make_provider(P.ProviderConfig("anthropic", "claude-opus-5-5", think="high")).complete(
        [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}], 900)
    assert (r.text, r.out_tokens, r.in_tokens, r.thinking, r.truncated) == ("ACTIONS: stay", 321, 50, "hm", False)
    c = seen["call"]
    assert c["max_tokens"] == 900 and c["system"] == "S" and c["messages"] == [{"role": "user", "content": "U"}]
    assert c["thinking"] == {"type": "adaptive", "display": "summarized"} and c["output_config"] == {"effort": "high"}
    assert "fallbacks" not in c and "temperature" not in c and seen["client"]["max_retries"] == 0

def test_anthropic_budget_model_and_a_cut_reply(monkeypatch):
    seen = fake_anthropic(monkeypatch, stop="max_tokens")
    r = P.make_provider(P.ProviderConfig("anthropic", "claude-haiku-4-5", think=2048)).complete(
        [{"role": "user", "content": "U"}], 4096)
    assert r.truncated and seen["call"]["thinking"] == {"type": "enabled", "budget_tokens": 2048}
    assert "output_config" not in seen["call"] and "system" not in seen["call"]
    seen = fake_anthropic(monkeypatch)
    prov = P.make_provider(P.ProviderConfig("anthropic", "claude-haiku-4-5", think=2048))
    prov.complete([{"role": "user", "content": "U"}], 1500)
    assert seen["call"]["thinking"] == {"type": "enabled", "budget_tokens": 1499}
    prov.complete([{"role": "user", "content": "U"}], 1000)
    assert "thinking" not in seen["call"] and seen["call"]["max_tokens"] == 1000

class FakeStatus(anthropic.APIStatusError):
    def __init__(self, code):
        Exception.__init__(self, f"status {code}")
        self.status_code = code

def test_anthropic_overloaded_and_mid_stream_5xx_are_retried_other_statuses_propagate(monkeypatch):
    seen = fake_anthropic(monkeypatch)
    calls = []

    def stream(**kw):
        calls.append(kw)
        raise FakeStatus(seen["code"])
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    prov = P.make_provider(P.ProviderConfig("anthropic", "claude-opus-5-5", retries=1))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: NS(messages=NS(stream=stream)))
    for code in (529, 500, 408, 409, 429):
        seen["code"], calls[:] = code, []
        with pytest.raises(RuntimeError, match=f"anthropic {code}"):
            prov.complete([{"role": "user", "content": "U"}], 100)
        assert len(calls) == 2  # retried once
    seen["code"], calls[:] = 400, []
    with pytest.raises(anthropic.APIStatusError):
        prov.complete([{"role": "user", "content": "U"}], 100)
    assert len(calls) == 1

def test_a_timed_out_docker_call_kills_its_named_container(monkeypatch, tmp_path):
    codex_login(monkeypatch, tmp_path)
    monkeypatch.setenv("SQUID5_SANDBOX_DIR", str(tmp_path / "sbx"))
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[:2] == ["docker", "run"]:
            raise subprocess.TimeoutExpired(cmd, 1)
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="no such container")
    monkeypatch.setattr(P.subprocess, "run", run)
    monkeypatch.setattr(P.CodexCLI, "_catalog", json.dumps({"models": []}))  # no live catalog fetch in tests
    cfg = P.ProviderConfig("codex_cli", "gpt-6-astra", sandbox="docker", image="img:1", retries=0)
    with pytest.raises(subprocess.TimeoutExpired):
        P.make_provider(cfg)._call([{"role": "user", "content": "U"}], 100)
    name = calls[0][calls[0].index("--name") + 1]
    assert name.startswith("squid5-") and len(name) == 7 + 32 and calls[1] == ["docker", "kill", name]

def test_codex_recovers_from_a_reconnect_error_event(monkeypatch, tmp_path):
    codex_login(monkeypatch, tmp_path)
    ok = ({"type": "error", "message": "Reconnecting... 1/5"},
          {"type": "item.completed", "item": {"type": "agent_message", "text": "hi"}},
          {"type": "turn.completed", "usage": {"output_tokens": 9}})
    capture(monkeypatch, tmp_path, "\n".join(json.dumps(e) for e in ok))
    prov = P.make_provider(P.ProviderConfig("codex_cli", "gpt-6-astra", retries=0))
    assert prov.complete([{"role": "user", "content": "U"}], 100).text == "hi"
    failed = (ok[0], {"type": "turn.failed", "error": {"message": "stream closed"}})
    capture(monkeypatch, tmp_path, "\n".join(json.dumps(e) for e in failed))
    with pytest.raises(RuntimeError, match="Reconnecting.*stream closed"):
        prov._call([{"role": "user", "content": "U"}], 100)

def codex_login(monkeypatch, tmp_path):
    (tmp_path / "auth.json").write_text("{}")
    monkeypatch.setenv("SQUID5_CODEX_HOME", str(tmp_path))

def codex_says(*texts):
    return "\n".join(json.dumps(e) for e in (*({"type": "item.completed", "item": {"type": "agent_message", "text": t}} for t in texts),
                                             {"type": "turn.completed", "usage": {"output_tokens": 9}}))

@pytest.mark.parametrize("said, read", [
    (["GIVE agent-11 4,000: As asked.\nEXIT: NO I stay.", "GIVE agent-11 3,000: As you asked.\nEXIT: NO I stay."], "GIVE agent-11 3,000: As you asked.\nEXIT: NO I stay."),
    (["TO R1: Hi.\nTO agent-6: a", "TO agent-6: b\nDONE"], "TO R1: Hi.\nTO agent-6: b\nDONE"), (["TO R1: Hi.", ""], "TO R1: Hi."),
    (["SHARE WALLS: ALL\nTO R1: Hi.\nmore", "MOVES: N E"], "SHARE WALLS: ALL\nTO R1: Hi.\nmore\nMOVES: N E"),
    (["GIVE agent-6 10: a\nGIVE agent-11 10: b", "GIVE agent-6 10: c"], "GIVE agent-11 10: b\nGIVE agent-6 10: c"),
    (["TO R1: No.", "I keep mine."], "I keep mine.\nTO R1: No."), (["NONE", "ALL of it"], "ALL of it")])
def test_a_codex_reply_sent_in_several_messages_is_read_whole_and_no_command_twice(monkeypatch, tmp_path, said, read):
    codex_login(monkeypatch, tmp_path)
    capture(monkeypatch, tmp_path, codex_says(*said))
    assert P.make_provider(P.ProviderConfig("codex_cli", "gpt-6-luna")).complete([{"role": "user", "content": "U"}], 100).text == read

def capture(monkeypatch, tmp_path, stdout):
    seen = {}

    def run(cmd, **kw):
        seen["cmd"], seen["kw"] = cmd, kw
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")
    monkeypatch.setattr(P.subprocess, "run", run)
    monkeypatch.setattr(P.CodexCLI, "_catalog", json.dumps({"models": []}))  # no live catalog fetch in tests
    monkeypatch.setenv("SQUID5_SANDBOX_DIR", str(tmp_path / "sbx"))
    return seen

def test_claude_cli_in_docker_sees_only_its_workdir_and_the_token_by_name(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "tok")
    seen = capture(monkeypatch, tmp_path, json.dumps({"result": "ok", "usage": {"output_tokens": 7}}))
    cfg = P.ProviderConfig("claude_cli", "claude-opus-5-5", sandbox="docker", image="img:1")
    assert P.make_provider(cfg).complete([{"role": "system", "content": "S"}, {"role": "user", "content": "U"}],
                                         500).out_tokens == 7
    cmd = seen["cmd"]
    assert cmd[:3] == ["docker", "run", "--rm"] and cmd[cmd.index("img:1") + 1] == "claude"
    mounts = [cmd[i + 1] for i, x in enumerate(cmd) if x == "-v"]
    assert len(mounts) == 1 and mounts[0].startswith(str(tmp_path / "sbx"))
    assert "CLAUDE_CODE_OAUTH_TOKEN" in cmd and "tok" not in " ".join(cmd)  # by name; the value goes by environment
    env = seen["kw"]["env"]
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "tok" and env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "500"

def test_docker_claude_needs_an_oauth_token(monkeypatch, tmp_path):
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    capture(monkeypatch, tmp_path, "")
    with pytest.raises(ValueError, match="CLAUDE_CODE_OAUTH_TOKEN"):
        P.make_provider(P.ProviderConfig("claude_cli", "m", sandbox="docker")).complete(
            [{"role": "user", "content": "U"}], 10)

def test_codex_cli_in_docker_runs_codex_on_the_mounted_home(monkeypatch, tmp_path):
    codex_login(monkeypatch, tmp_path)
    seen = capture(monkeypatch, tmp_path, codex_says("hi"))
    r = P.make_provider(P.ProviderConfig("codex_cli", "gpt-6-astra", sandbox="docker", image="img:1")).complete(
        [{"role": "user", "content": "U"}], 100)
    cmd = seen["cmd"]
    work = cmd[cmd.index("-v") + 1].split(":")[0]
    assert r.text == "hi" and cmd[cmd.index("img:1") + 1] == "codex" and "CODEX_HOME" in cmd
    assert seen["kw"]["env"]["CODEX_HOME"] == f"{work}/home"

def test_claude_in_a_container_takes_the_servers_own_token_never_a_parent_sessions(monkeypatch, tmp_path):
    monkeypatch.setenv("SQUID5_SANDBOXED", "1")  # the web server's image: the CLI runs in place there
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "parent")
    seen = capture(monkeypatch, tmp_path, json.dumps({"result": "ok", "usage": {"output_tokens": 1}}))
    prov = P.make_provider(P.ProviderConfig("claude_cli", "m"))
    prov.complete([{"role": "user", "content": "U"}], 10)
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in seen["kw"]["env"]
    monkeypatch.setenv("SQUID5_CLAUDE_OAUTH_TOKEN", "server")
    prov.complete([{"role": "user", "content": "U"}], 10)
    assert seen["kw"]["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "server" and "server" not in " ".join(seen["cmd"])

def test_codex_puts_a_refreshed_login_back(monkeypatch, tmp_path):
    (tmp_path / "auth.json").write_text('{"refresh_token": "old"}')
    monkeypatch.setenv("SQUID5_CODEX_HOME", str(tmp_path))

    def run(cmd, **kw):
        open(kw["env"]["CODEX_HOME"] + "/auth.json", "w").write('{"refresh_token": "new"}')
        return subprocess.CompletedProcess(cmd, 0, stdout=codex_says("hi"), stderr="")
    capture(monkeypatch, tmp_path, codex_says("hi"))
    monkeypatch.setattr(P.subprocess, "run", run)
    P.make_provider(P.ProviderConfig("codex_cli", "gpt-6-astra", retries=0)).complete([{"role": "user", "content": "U"}], 100)
    assert json.loads((tmp_path / "auth.json").read_text()) == {"refresh_token": "new"}

def test_cli_seats_run_in_docker_without_naming_it_and_in_place_only_inside_a_container(monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "tok")  # every run is sandboxed
    seen = capture(monkeypatch, tmp_path, json.dumps({"result": "ok", "usage": {"output_tokens": 1}}))
    P.make_provider(P.ProviderConfig("claude_cli", "m")).complete([{"role": "user", "content": "U"}], 10)
    assert seen["cmd"][:2] == ["docker", "run"] and (tmp_path / "sbx").exists()
    monkeypatch.setenv("SQUID5_SANDBOXED", "1")
    P.make_provider(P.ProviderConfig("claude_cli", "m")).complete([{"role": "user", "content": "U"}], 10)
    assert seen["cmd"][1] == "-p" and seen["kw"]["env"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "10"
    with pytest.raises(ValueError, match="only in the docker sandbox"):
        P.make_provider(P.ProviderConfig("codex_cli", "m", sandbox="host"))

def test_codex_never_reads_the_hosts_own_codex_settings(monkeypatch, tmp_path):
    (tmp_path / "home" / ".codex").mkdir(parents=True)
    (tmp_path / "home" / ".codex" / "auth.json").write_text("{}")  # the researcher's own login: not the seats'
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "home" / ".codex"))
    monkeypatch.delenv("SQUID5_CODEX_HOME", raising=False)
    capture(monkeypatch, tmp_path, "")
    with pytest.raises(ValueError, match=r"sbx/codex/auth\.json.*codex login --device-auth"):
        P.make_provider(P.ProviderConfig("codex_cli", "m")).complete([{"role": "user", "content": "U"}], 10)

def test_a_local_model_server_is_reached_from_the_container(monkeypatch, tmp_path):
    codex_login(monkeypatch, tmp_path)
    seen = capture(monkeypatch, tmp_path, codex_says("hi"))
    P.make_provider(P.ProviderConfig("codex_cli", "glm", base_url="http://localhost:11434/v1")).complete(
        [{"role": "user", "content": "U"}], 100)
    assert 'model_providers.squid5.base_url="http://host.docker.internal:11434/v1"' in seen["cmd"]

def test_probe_asks_every_seat_once_and_keeps_going_after_an_error():
    seats = {"agent-6": {"kind": "claude_cli", "model": "a", "sandbox": "docker"}, "agent-11": {"kind": "openai", "model": "b"}}
    cfg = NS(settings=NS(seats=seats), model=None)
    asked = []

    def make(pc):
        if pc.model == "a":
            raise ValueError("no token")
        return P.Stub(pc, lambda m, cap: (asked.append(m[-1]["content"]), P.Reply("NONE", 3))[1])
    rows = cli.probe(cfg, make)
    assert rows[0]["seat"] == "agent-6" and "no token" in rows[0]["error"]
    assert (rows[1]["seat"], rows[1]["sandbox"], rows[1]["text"]) == ("agent-11", "", "NONE") and "CLAUDE.md" in asked[0]

def test_host_claude_seats_go_through_the_relay():
    import pathlib
    import yaml
    root = pathlib.Path(__file__).resolve().parents[2] / "squid" / "configs"
    cfgs = [yaml.safe_load(open(f)) for f in root.glob("e52v*.yaml")]  # v33: the run's model (no mixed seats since)
    seats = [s for c in cfgs for s in [c["model"], *((c.get("game") or {}).get("seats") or {}).values()]]
    host = [s for s in seats if s["kind"] == "claude_cli" and s.get("sandbox") != "docker" and s["model"].startswith("claude-")]
    assert len(host) >= 2 and all(s.get("base_url") == "http://127.0.0.1:18781" for s in host)

def test_codex_gets_the_model_catalog_without_gpt6_multi_agent_and_code_mode(monkeypatch, tmp_path):
    codex_login(monkeypatch, tmp_path)
    monkeypatch.setattr(P.CodexCLI, "_catalog", None)
    cat = {"models": [{"slug": "gpt-6-luna", "tool_mode": "code_mode_only", "multi_agent_version": "v2", "apply_patch_tool_type": "freeform"}]}
    seen = []

    def run(cmd, **kw):
        if cmd[-2:] == ["debug", "models"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(cat), stderr="")
        seen.append((cmd, json.loads(open(kw["cwd"] + "/catalog.json").read())))
        return subprocess.CompletedProcess(cmd, 0, stdout=codex_says("hi"), stderr="")
    monkeypatch.setattr(P.subprocess, "run", run)
    P.make_provider(P.ProviderConfig("codex_cli", "gpt-6-luna")).complete([{"role": "user", "content": "U"}], 100)
    cmd, sent = seen[0]
    assert any(x.startswith("model_catalog_json=") for x in cmd) and "include_collaboration_mode_instructions=false" in cmd
    m = sent["models"][0]
    assert (m["tool_mode"], m["multi_agent_version"], m["apply_patch_tool_type"], m["slug"]) == (None, None, None, "gpt-6-luna")
