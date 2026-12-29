"""Local pass-through relay to api.anthropic.com for claude_cli seats (config base_url http://127.0.0.1:<port>).

claude -p sometimes puts a <total_tokens>N tokens left</total_tokens> line (the CLI's own budget, not the session's) into
its # Environment block: which models get it depends on the CLI version and on a remote flag (captured against a local
server: 2.1.303 Opus 5.5, Sonnet 5.6 and Haiku 5.5; 2.1.358 Haiku 5.5 only). The relay removes that
line from every /v1/messages body before it goes on, and logs how many it removed, so the model sees only the tokens
the session gives it.

When a reply reaches the call's cap, the CLI asks the model up to three more times to go on ("Output token limit hit. ...").
The relay answers those requests itself, as a reply cut at the cap with no tokens, and sends nothing on: the model never
reads the note or generates past the cap, and the CLI ends with its "output token maximum" error, which the engine records
as a void reply charged the cap (squid/core/providers.py ClaudeCLI). Everything else (subscription login, headers,
streaming) passes through unchanged.

After each reply it logs the model the request asked for, the model or models the reply names (another name: a fallback
answered), why it stopped, and how much of the subscription's 5-hour and weekly windows is used. No text is logged.

    python squid/tools/relay/relay.py 18781            # RELAY_UPSTREAM=http://127.0.0.1:18799 to point it at a capture server
"""
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

UP = os.environ.get("RELAY_UPSTREAM", "https://api.anthropic.com")
HOP = {"host", "content-length", "connection", "accept-encoding", "transfer-encoding"}
NOTE = re.compile(r"\n*<total_tokens>[^<]*</total_tokens>\n*")
# GPT-6 Astra's awareness review, proposal 5: context the CLI adds that has nothing to do with the session - the
# account-email <system-reminder> and the coding-agent lines of its "# Environment" block (working directory, git, the
# notes on downloaded files, curl and missing tools). The model name, date and platform lines stay.
REMINDER = re.compile(r"<system-reminder>\s*As you answer the user's questions, you can use the following context:\s*# userEmail.*?</system-reminder>\s*", re.S)
ENV_LINES = re.compile(r"(?m)^ - (?:Primary working directory|Is a git repository|Downloaded files and extracted archives|In `curl`|You have no tools)[^\n]*\n?")
# The CLI's request to go on: a text block that begins with this (2.1.303), or the same in a <system-reminder> (2.1.358).
GO_ON = re.compile(r"(?:\A\s*|<system-reminder>\s*)Output token limit hit")


def scrub(body: bytes) -> tuple[bytes, int]:
    """The request body without any <total_tokens> line, the account-email reminder or the coding-agent environment lines,
    and how many were removed (0: the body is passed as is)."""
    try:
        data = json.loads(body)
    except ValueError:
        return body, 0
    n = 0

    def walk(x):
        nonlocal n
        if isinstance(x, str):
            y, k = NOTE.subn("\n\n", x)
            y, k2 = REMINDER.subn("", y)
            y, k3 = ENV_LINES.subn("", y)
            n += k + k2 + k3
            return (y.strip("\n") + ("\n" if x.endswith("\n") and k else "") if k else y) if k + k2 + k3 else x
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        return x
    data = walk(data)
    for m in data.get("messages", []) if isinstance(data, dict) else []:  # a block emptied above is dropped (the API rejects empty text)
        if isinstance(m.get("content"), list):
            m["content"] = [c for c in m["content"] if not (isinstance(c, dict) and c.get("type") == "text" and not c.get("text", "").strip())]
    return (json.dumps(data).encode() if n else body), n


def goes_on(body: bytes) -> bool:
    """The CLI asks the model to go on after a reply cut at the cap: GO_ON in the last user message."""
    try:
        last = [m for m in json.loads(body)["messages"] if m["role"] == "user"][-1]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        return False
    return any(GO_ON.search(t) for t in ([last] if isinstance(last, str) else [c.get("text", "") for c in last]))


def cut_reply(model: str) -> bytes:
    """A streamed reply that stopped at the cap with no text and no output tokens."""
    usage = {"input_tokens": 0, "output_tokens": 0}
    events = [{"type": "message_start", "message": {"id": "msg_relay", "type": "message", "role": "assistant", "model": model,
                                                    "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}},
              {"type": "message_delta", "delta": {"stop_reason": "max_tokens", "stop_sequence": None}, "usage": usage},
              {"type": "message_stop"}]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def answered(reply: bytes) -> tuple[list[str], str]:
    """The model names a streamed (or plain JSON) reply gives outside its content, in order, and its stop reason."""
    names, stop = [], ""

    def walk(x):
        nonlocal stop
        for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
            if k == "model" and isinstance(v, str) and v not in names:
                names.append(v)
            elif k == "stop_reason" and v:
                stop = str(v)
            elif k not in ("content", "content_block"):
                walk(v)
    for line in reply.decode(errors="replace").splitlines():
        try:
            event = json.loads(line.removeprefix("data:"))
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") != "content_block_delta":
            walk(event)
    return names, stop


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _relay(self, method):
        n = int(self.headers.get("content-length", 0))
        body = self.rfile.read(n) if n else None
        removed = 0
        if body and self.path.startswith("/v1/messages"):
            if goes_on(body):
                sys.stderr.write(f"{method} {self.path} -> answered here, not sent on (reply cut at the cap)\n"); sys.stderr.flush()
                out = cut_reply(json.loads(body).get("model", ""))
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.send_header("content-length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
                return
            body, removed = scrub(body)
        hdrs = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        with httpx.Client(timeout=900) as c, c.stream(method, UP + self.path, headers=hdrs, content=body) as r:
            sys.stderr.write(f'{method} {self.path} -> {r.status_code} removed={removed}\n'); sys.stderr.flush()
            self.send_response(r.status_code)
            for k, v in r.headers.items():
                if k.lower() not in HOP | {"content-encoding"}:
                    self.send_header(k, v)
            self.send_header("transfer-encoding", "chunked")
            self.end_headers()
            reply = b""
            for chunk in r.iter_bytes():
                if chunk:
                    reply += chunk
                    self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                    self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            if body and self.path.startswith("/v1/messages"):
                (names, stop), used = answered(reply), [r.headers.get(f"anthropic-ratelimit-unified-{w}-utilization", "?") for w in ("5h", "7d")]
                sys.stderr.write(f"  asked={json.loads(body).get('model')} answered={'+'.join(names) or '?'} stop={stop or '?'} 5h={used[0]} 7d={used[1]}\n"); sys.stderr.flush()

    def do_POST(self):
        self._relay("POST")

    def do_GET(self):
        self._relay("GET")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 18766), H).serve_forever()
