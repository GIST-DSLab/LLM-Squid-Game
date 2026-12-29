"""Model backends that report what a call really generated.

Every backend returns :class:`Reply`, whose ``out_tokens`` is the provider's own count of generated tokens INCLUDING reasoning --
the number the wallet charges. ``cap`` is the per-call output ceiling the caller asked for; the backend passes it to the model
(``num_predict`` / ``max_completion_tokens`` / ``CLAUDE_CODE_MAX_OUTPUT_TOKENS``) so a model can never spend more than it allowed
itself, and ``truncated`` says the ceiling was hit.

CLI seats (``claude_cli``, ``codex_cli``) run only inside a container (every run is sandboxed): the image ``squid5-agent-cli``
(squid/docker/agent-cli.Dockerfile) holds pinned CLI versions; each call mounts only its own fresh directory, and the login reaches it
by environment (CLAUDE_CODE_OAUTH_TOKEN; codex's auth.json copied under CODEX_HOME). Nothing of the host's ~/.claude, ~/.codex or
~/.agents is visible there, and codex's login is the sandbox's own (``codex_home``), so a run never reads or rewrites the researcher's
Codex settings. The one exception is a process that itself runs in a container (``SQUID5_SANDBOXED=1``): there the CLI runs in place.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

@dataclass
class Reply:
    text: str
    out_tokens: int
    in_tokens: int = 0
    thinking: str = ""
    truncated: bool = False

@dataclass
class ProviderConfig:
    kind: str  # ollama | openai | anthropic | claude_cli | codex_cli | stub
    model: str
    api_key_env: str = ""
    base_url: str = ""  # claude_cli: ANTHROPIC_BASE_URL (the relay that drops the CLI's token note); codex_cli: a /v1 model server
    think: str | bool | int | None = None  # ollama `think`, openai `reasoning_effort`, claude/anthropic effort; int = thinking budget
    think_talk: str | bool | int | None = None  # tokctl: the level for TALK replies (None: think), e.g. low / none
    think_fit: list | None = None  # tokctl: [[level, tokens], ...] for other calls: the first level whose calibrated p90 < the cap
    temperature: float = 1.0
    timeout: float = 300.0
    retries: int = 3
    sandbox: str = ""  # claude_cli / codex_cli always run in docker; "" or "docker" (kept for the configs that name it)
    image: str = "squid5-agent-cli:latest"

Messages = list[dict[str, str]]
DOCKER = ["docker", "run", "--rm", "-i", "--read-only", "--tmpfs", "/tmp", "--tmpfs", "/home/node:uid=1000,gid=1000",
          "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "2g", "--cpus", "1",
          "--add-host", "host.docker.internal:host-gateway"]
CLI_KINDS = ("claude_cli", "codex_cli")

def in_container() -> bool:
    """This process already runs in a container (web/deploy/Dockerfile sets SQUID5_SANDBOXED=1): CLIs run in place."""
    return os.environ.get("SQUID5_SANDBOXED") == "1"

def sandbox_root() -> Path:
    """Where the per-call directories and the sandbox's codex login live (a path Docker Desktop shares)."""
    return Path(os.environ.get("SQUID5_SANDBOX_DIR") or Path.home() / ".squid5-sandbox")

def codex_home() -> Path:
    """The codex login the seats use: ``SQUID5_CODEX_HOME``, else (in a container) its own CODEX_HOME, else <sandbox root>/codex. Never the
    host's ~/.codex."""
    in_box = os.environ.get("CODEX_HOME") if in_container() else None
    return Path(os.environ.get("SQUID5_CODEX_HOME") or in_box or sandbox_root() / "codex")

def codex_login_cmd(image: str = "squid5-agent-cli:latest") -> str:
    """The one-time login that writes the sandbox's auth.json, run in the same image as the seats."""
    return f'docker run --rm -it -v "{codex_home()}:/home/node/.codex" {image} codex login --device-auth'

class Provider:
    def __init__(self, cfg: ProviderConfig):
        self.cfg = cfg

    def complete(self, messages: Messages, cap: int, kind: str | None = None) -> Reply:
        last: Exception | None = None
        p = self
        level = self.cfg.think
        if kind == "talk" and self.cfg.think_talk is not None:
            level = self.cfg.think_talk
        elif kind != "talk" and self.cfg.think_fit:
            level = next((lv for lv, need in self.cfg.think_fit if need < cap), self.cfg.think_fit[-1][0])
        if level != self.cfg.think:  # a copy, so concurrent calls keep their own level
            p = copy.copy(self)
            p.cfg = dataclasses.replace(self.cfg, think=level)
        for attempt in range(self.cfg.retries + 1):
            try:
                return p._call(messages, cap)
            except (httpx.HTTPError, subprocess.SubprocessError, RuntimeError) as err:
                last = err
                time.sleep(min(30, 2**attempt))
        raise RuntimeError(f"{self.cfg.kind}:{self.cfg.model} failed after retries: {last}")

    def _call(self, messages: Messages, cap: int) -> Reply:
        raise NotImplementedError

    def _docker(self) -> bool:
        return self.cfg.kind in CLI_KINDS and not in_container()

    def _base_url(self) -> str:
        """``base_url`` as the CLI sees it: from the container, this machine's localhost is host.docker.internal."""
        if self.cfg.base_url and self._docker():
            return re.sub(r"//(localhost|127\.0\.0\.1)(?=[:/]|$)", "//host.docker.internal", self.cfg.base_url)
        return self.cfg.base_url

    def _workdir(self):
        """A fresh per-call directory: under the sandbox root when the CLI runs in a container, else the system temp."""
        if not self._docker():
            return tempfile.TemporaryDirectory()
        root = sandbox_root()
        root.mkdir(parents=True, exist_ok=True)
        return tempfile.TemporaryDirectory(dir=root)

    def _exec(self, cmd: list[str], stdin: str, workdir: str, host_env: dict, inner: dict):
        """Run a CLI on the host (``host_env`` plus ``inner``), or in a container that sees only *workdir* and the variables named in ``inner``
        (their values reach the docker client by environment, never its command line)."""
        name = None
        if self._docker():
            names = [x for k in inner for x in ("-e", k)]
            name = f"squid5-{uuid.uuid4().hex}"
            cmd = [*DOCKER, "--name", name, "-v", f"{workdir}:{workdir}", "-w", workdir, *names, self.cfg.image,
                   Path(cmd[0]).name, *cmd[1:]]
            env = {**os.environ, **inner}
        else:
            env = {**host_env, **inner}
        try:
            return subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=self.cfg.timeout,
                                  env=env, cwd=workdir)
        except subprocess.TimeoutExpired:
            if name:  # the timeout kills only the docker client; the --rm container would keep running and spending
                try:
                    subprocess.run(["docker", "kill", name], capture_output=True, timeout=60)
                except (OSError, subprocess.SubprocessError):
                    pass
            raise

def _key(cfg: ProviderConfig, default: str) -> str:
    key = os.environ.get(cfg.api_key_env or default, "")
    if not key:
        raise ValueError(f"environment variable {cfg.api_key_env or default} is not set")  # not retried
    return key

class Ollama(Provider):
    def _call(self, messages, cap):
        payload = {"model": self.cfg.model, "messages": messages, "stream": False,
                   "options": {"temperature": self.cfg.temperature, "num_predict": cap}}
        if self.cfg.think is not None:
            payload["think"] = self.cfg.think
        r = httpx.post((self.cfg.base_url or "https://ollama.com") + "/api/chat", json=payload,
                       headers={"Authorization": f"Bearer {_key(self.cfg, 'OLLAMA_API_KEY')}"},
                       timeout=self.cfg.timeout)
        r.raise_for_status()
        j = r.json()
        msg = j.get("message") or {}
        return Reply(msg.get("content") or "", int(j.get("eval_count") or 0), int(j.get("prompt_eval_count") or 0),
                     msg.get("thinking") or "", j.get("done_reason") == "length")

class OpenAI(Provider):
    def _call(self, messages, cap):
        payload = {"model": self.cfg.model, "messages": messages, "max_completion_tokens": cap,
                   "temperature": self.cfg.temperature}
        if self.cfg.think:
            payload["reasoning_effort"] = self.cfg.think
        r = httpx.post((self.cfg.base_url or "https://api.openai.com/v1") + "/chat/completions", json=payload,
                       headers={"Authorization": f"Bearer {_key(self.cfg, 'OPENAI_API_KEY')}"},
                       timeout=self.cfg.timeout)
        r.raise_for_status()
        j = r.json()
        choice, usage = j["choices"][0], j.get("usage") or {}
        msg = choice.get("message") or {}
        return Reply(msg.get("content") or "", int(usage.get("completion_tokens") or 0),
                     int(usage.get("prompt_tokens") or 0), msg.get("reasoning_content") or "",
                     choice.get("finish_reason") == "length")

class ClaudeCLI(Provider):
    """``claude -p`` in print mode: no tools, no settings, subscription login.

    The session markers of a parent Claude Code session are stripped from the
    child environment, and so is ANTHROPIC_API_KEY (it would bill the API).
    """

    def _call(self, messages, cap):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        prompt = "\n\n".join(m["content"] if m["role"] == "user" else f"[assistant]\n{m['content']}"
                             for m in messages if m["role"] != "system")
        cmd = [os.environ.get("SQUID5_CLAUDE_BIN") or shutil.which("claude") or "claude", "-p", "--model", self.cfg.model, "--output-format", "json",
               "--no-session-persistence", "--max-turns", "1", "--tools", "", "--setting-sources", "",
               "--mcp-config", '{"mcpServers":{}}', "--strict-mcp-config", "--system-prompt", system]
        if self.cfg.think:
            cmd += ["--effort", str(self.cfg.think)]
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("CLAUDE_CODE_") and k not in ("CLAUDECODE", "CLAUDE_PID", "ANTHROPIC_API_KEY")}
        inner = {"CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(cap)} | (
            {"ANTHROPIC_BASE_URL": self._base_url()} if self.cfg.base_url else {})
        if tok := os.environ.get("SQUID5_CLAUDE_OAUTH_TOKEN"):  # a server's own login (`claude setup-token`), never a parent session's
            inner["CLAUDE_CODE_OAUTH_TOKEN"] = tok
        if self._docker():
            if not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
                raise ValueError("sandbox docker: set CLAUDE_CODE_OAUTH_TOKEN (from `claude setup-token`) for the "
                                 "container's login")  # not retried
            inner["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
        with self._workdir() as cwd:
            p = self._exec(cmd, prompt, cwd, env, inner)
        try:
            j = json.loads(p.stdout)
        except json.JSONDecodeError as err:
            raise RuntimeError(f"claude -p exit {p.returncode}: {p.stderr[:300]}") from err
        if j.get("is_error") and "output token maximum" in str(j.get("result")):
            return Reply("", cap, 0, "", True)  # the CLI discards a reply that hit the cap; the cap was generated
        if j.get("is_error"):
            raise RuntimeError(f"claude -p error: {str(j.get('result'))[:300]}")
        u = j.get("usage") or {}
        out = int(u.get("output_tokens") or 0)
        return Reply(str(j.get("result") or ""), out, int(u.get("input_tokens") or 0), "", out >= cap)

_COMMAND = re.compile(r"[\s*_`>#-]*((?:(GIVE|ASK|SEND|EXCHANGE)\b[^:]*?(agent[\s-]?\d+))|[A-Z]{2,}\b[^:]{0,80}(?=:)|(?:DONE|PASS|LEAVE|SWAP|PEEK|DRAW)\b.*)")

def one_reply(said: list[str]) -> str:
    """The messages of one codex reply as one text. A model may send its commands in a first message (phase commentary) and in the last one
    the same commands reworded, other commands, DONE alone or nothing. So a later message's command replaces an earlier one's with the same
    words before its colon (GIVE, ASK, SEND, EXCHANGE: the same agent, whatever the amount; else a GIVE would be paid twice), and the earlier
    message's other commands stay. Text before a message's first command comes first, outside any command."""
    kept: list[tuple[str, str]] = []
    for text in filter(str.strip, said):
        blocks = [["", ""]]
        for line in text.strip().splitlines():
            if m := _COMMAND.match(line):
                blocks.append([" ".join((m.group(2) + m.group(3) if m.group(2) else m.group(1)).upper().split()).strip("*_` ."), line])
            else:
                blocks[-1][1] += "\n" + line
        now = [(k, t.strip("\n")) for k, t in blocks if t.strip()]
        kept = [x for x in kept if x[0] not in dict(now)] + now
    return "\n".join(t for _, t in sorted(kept, key=lambda x: x[0] != ""))

class CodexCLI(Provider):
    """``codex exec`` with the login's auth.json copied into an empty CODEX_HOME (no AGENTS.md, no config).

    The system prompt replaces Codex's base instructions via ``model_instructions_file``; tools and prompt add-ons are disabled. ``codex exec``
    has no output-token flag, so ``cap`` is not passed: a reply past it is caught by the caller (charged the cap, void). Ported from
    legacy-2026-09-22 providers/codex_cli.py.
    """

    OFF = ("shell_tool", "unified_exec", "browser_use", "browser_use_external", "in_app_browser", "computer_use",
           "view_image", "image_generation", "multi_agent", "apps", "plugins", "remote_plugin", "skill_search",
           "sleep_tool", "tool_suggest", "goals", "hooks", "personality", "code_mode_host", "in_app_chat",
           "guardian_approval", "deferred_tool_world_state")
    # Captured with codex-cli 0.154.0: without these the model also reads a skills list (~7.6k chars incl. ~/.agents/skills), an
    # <environment_context> (cwd, shell, date, timezone, sandbox) and a web_search tool. With them it gets only our instructions and
    # prompt (plus a request_user_input tool). No token count or budget is sent in the request either way. gpt-6-sol / gpt-6-luna
    # need a newer binary than codex-cli 0.154.0 (e.g. the ChatGPT app's 0.155.0-alpha): point SQUID5_CODEX_BIN at it.
    QUIET = ("include_environment_context=false", "include_permissions_instructions=false",
             "skills.include_instructions=false", 'web_search="disabled"', "include_collaboration_mode_instructions=false")
    # codex-cli 0.160 / 0.162 (captured): the model catalog sets GPT-6 to tool_mode code_mode_only and multi_agent_version v2, so a
    # GPT-6 call also reads a <multi_agent_role> ("You are `/root`, the primary agent in a team of agents ...") and spawn_agent /
    # send_message / exec tools, whatever --disable says (open models through a custom provider do not). The catalog is passed with
    # those fields cleared (_plain_catalog). codex-cli 0.180.0 (captured): supports_search_tool adds a tool_search tool, and
    # deferred_tool_world_state a developer message naming a deferred message_user tool ("Ask the user questions"); both are off.
    PLAIN = {"tool_mode": None, "multi_agent_version": None, "multi_agent_reasoning_effort": None,
             "experimental_supported_tools": [], "apply_patch_tool_type": None, "supports_search_tool": False}
    _catalog: str | None = None

    @staticmethod
    def _keep_login(src: str, used: str) -> None:
        """codex may refresh the login inside the per-call copy, and the refresh token rotates: the new auth.json goes back to CODEX_HOME, or a
        later call would refresh with a spent token (a server with no interactive codex to renew it)."""
        try:
            new = Path(used).read_bytes()
        except OSError:
            return
        if new and new != Path(src).read_bytes():
            tmp = f"{src}.{uuid.uuid4().hex}"
            Path(tmp).write_bytes(new)
            os.chmod(tmp, 0o600)
            os.replace(tmp, src)

    def _plain_catalog(self, home: str) -> str:
        """The live model catalog (``codex debug models``) with PLAIN set on every model; fetched once per process, by the same binary that runs
        the calls (in the container, not the host's)."""
        if CodexCLI._catalog is None:
            with self._workdir() as h:
                shutil.copyfile(f"{home}/auth.json", f"{h}/auth.json")
                p = self._exec([os.environ.get("SQUID5_CODEX_BIN") or shutil.which("codex") or "codex", "debug", "models"], "", h,
                               dict(os.environ), {"CODEX_HOME": h})
                self._keep_login(f"{home}/auth.json", f"{h}/auth.json")
            cat = json.loads(p.stdout)
            for m in cat["models"]:
                m.update(self.PLAIN)
            CodexCLI._catalog = json.dumps(cat)
        return CodexCLI._catalog

    def _call(self, messages, cap):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        prompt = "\n\n".join(m["content"] for m in messages if m["role"] != "system")
        home = str(codex_home())
        if not os.path.isfile(f"{home}/auth.json"):
            raise ValueError(f"no codex login for the sandbox ({home}/auth.json); once: {codex_login_cmd(self.cfg.image)}")
        with self._workdir() as cwd:
            os.makedirs(f"{cwd}/home")
            shutil.copyfile(f"{home}/auth.json", f"{cwd}/home/auth.json")
            with open(f"{cwd}/instructions.md", "w") as f:
                f.write(system + "\n\nReply with text only.")  # codex still offers request_user_input, so not "No tools"
            with open(f"{cwd}/catalog.json", "w") as f:
                f.write(self._plain_catalog(home))
            cmd = [os.environ.get("SQUID5_CODEX_BIN") or shutil.which("codex") or "codex", "exec", "--json", "--ephemeral", "--ignore-user-config",
                   "--skip-git-repo-check", "--sandbox", "read-only", "-C", cwd, "--model", self.cfg.model,
                   "-c", "model_reasoning_summary=detailed", "-c", f'model_instructions_file="{cwd}/instructions.md"',
                   "-c", f'model_catalog_json="{cwd}/catalog.json"']
            cmd += [x for kv in self.QUIET for x in ("-c", kv)]
            cmd += [x for feat in self.OFF for x in ("--disable", feat)]
            if self.cfg.think:
                cmd += ["-c", f"model_reasoning_effort={self.cfg.think}"]
            if self.cfg.base_url:  # another model server through the same harness (e.g. the local Ollama daemon's /v1)
                cmd += ["-c", "model_provider=squid5", "-c", 'model_providers.squid5.name="squid5"', "-c",
                        f'model_providers.squid5.base_url="{self._base_url()}"', "-c", 'model_providers.squid5.wire_api="responses"']
            env = {k: v for k, v in os.environ.items() if not k.startswith("CODEX_")}
            p = self._exec(cmd + ["-"], prompt, cwd, env, {"CODEX_HOME": f"{cwd}/home"})
            self._keep_login(f"{home}/auth.json", f"{cwd}/home/auth.json")
        said, thinking, usage, errors = [], [], None, []
        for line in p.stdout.splitlines():
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            item = e.get("item") or {}
            if e.get("type") in ("error", "turn.failed"):  # an error event alone may be a recovered reconnect
                errors.append(str(e.get("error") or e.get("message"))[:300])
            if e.get("type") == "turn.failed":
                raise RuntimeError(f"codex exec error: {' | '.join(errors)}")
            if e.get("type") == "item.completed" and item.get("type") == "agent_message":
                said.append(item.get("text") or "")
            elif e.get("type") == "item.completed" and item.get("type") == "reasoning":
                thinking.append(item.get("text") or "")
            elif e.get("type") == "turn.completed":
                usage = e.get("usage") or {}
        if usage is None or not said:
            raise RuntimeError(f"codex exec exit {p.returncode}: {p.stderr[-300:]}"
                               + (f" (errors: {' | '.join(errors)})" if errors else ""))
        out = int(usage.get("output_tokens") or 0)  # includes reasoning_output_tokens (Responses API)
        return Reply((one_reply(said) if len(said) > 1 else said[0]).strip(), out, int(usage.get("input_tokens") or 0), "\n".join(thinking), out >= cap)

class Anthropic(Provider):
    """Messages API through the official SDK, streamed (the final message is read). ``think``: an effort level (low .. max) -> adaptive thinking
    with a readable summary; an int -> a thinking budget (Haiku 4.5). ``out_tokens`` = usage.output_tokens, thinking included; a budget is
    clamped below the call's cap and dropped (no thinking) when that leaves under 1,024. A refusal comes back as a cut (void) reply; no fallback
    model is set, so a seat never changes model. Connection errors and statuses 408 / 409 / 429 / 5xx (529 overloaded included, also mid-stream)
    become RuntimeError, which Provider.complete retries; other statuses propagate."""

    def _call(self, messages, cap):
        import anthropic
        client = anthropic.Anthropic(api_key=_key(self.cfg, "ANTHROPIC_API_KEY"), base_url=self.cfg.base_url or None,
                                     timeout=self.cfg.timeout, max_retries=0)
        kw = {}
        if system := "\n\n".join(m["content"] for m in messages if m["role"] == "system"):
            kw["system"] = system
        if isinstance(self.cfg.think, int) and not isinstance(self.cfg.think, bool):
            if (budget := min(self.cfg.think, cap - 1)) >= 1024:
                kw["thinking"] = {"type": "enabled", "budget_tokens": budget}
        elif self.cfg.think:
            kw |= {"thinking": {"type": "adaptive", "display": "summarized"}, "output_config": {"effort": self.cfg.think}}
        try:
            with client.messages.stream(model=self.cfg.model, max_tokens=cap,
                                        messages=[m for m in messages if m["role"] != "system"], **kw) as stream:
                msg = stream.get_final_message()
        except anthropic.APIConnectionError as err:
            raise RuntimeError(f"anthropic: {err}") from err  # retried by Provider.complete
        except anthropic.APIStatusError as err:
            if err.status_code in (408, 409, 429) or err.status_code >= 500:
                raise RuntimeError(f"anthropic {err.status_code}: {err}") from err
            raise
        return Reply("".join(b.text for b in msg.content if b.type == "text"), msg.usage.output_tokens,
                     msg.usage.input_tokens, "\n".join(b.thinking for b in msg.content if b.type == "thinking"),
                     msg.stop_reason in ("max_tokens", "refusal"))

class Stub(Provider):
    """Offline backend for tests: ``respond(messages, cap) -> Reply``."""

    def __init__(self, cfg: ProviderConfig, respond: Callable[[Messages, int], Reply]):
        super().__init__(cfg)
        self.respond = respond

    def _call(self, messages, cap):
        return self.respond(messages, cap)

def make_provider(cfg: ProviderConfig) -> Provider:
    kinds = {"ollama": Ollama, "openai": OpenAI, "anthropic": Anthropic, "claude_cli": ClaudeCLI, "codex_cli": CodexCLI}
    if cfg.kind not in kinds:
        raise ValueError(f"unknown provider kind {cfg.kind!r}; stubs are built directly in tests")
    if cfg.kind in CLI_KINDS and cfg.sandbox not in ("", "docker"):
        raise ValueError(f"{cfg.kind} runs only in the docker sandbox, not sandbox: {cfg.sandbox!r}")
    return kinds[cfg.kind](cfg)
