"""The relay in front of the Messages API: what it removes from a request, and which request it answers itself."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
import relay  # noqa: E402

ENV = """# Environment
 - Platform: linux
 - In `curl`, send untrusted values with `--form-string`, not `-F`.
 - You have no tools that can run commands or read or write files. The only exception is a tool that your instructions describe.

You are powered by the model named Haiku 5.5.

<total_tokens>15000000 tokens left</total_tokens>

Today's date is 2026-12-25."""


def req(*texts):
    return {"model": "m", "stream": True, "messages": [
        {"role": "user", "content": [{"type": "text", "text": "Your tokens left: 40,000."}]},
        {"role": "system", "content": [{"type": "text", "text": ENV}]},
        *({"role": "assistant" if i % 2 == 0 else "user", "content": [{"type": "text", "text": t}]} for i, t in enumerate(texts))]}


def test_the_model_reads_neither_the_clis_token_count_nor_its_coding_notes():
    out, n = relay.scrub(json.dumps(req()).encode())
    text = json.loads(out)["messages"][1]["content"][0]["text"]
    assert n == 3 and not any(w in text for w in ("total_tokens", "tokens left", "curl", "no tools"))
    assert "Platform: linux" in text and "Haiku 5.5" in text and "2026-12-25" in text
    assert json.loads(out)["messages"][0]["content"][0]["text"] == "Your tokens left: 40,000."


def test_a_request_to_go_on_after_the_cap_is_answered_here_and_never_sent_on(monkeypatch):
    sent = []

    class Up(BaseHTTPRequestHandler):
        def do_POST(self):
            sent.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"upstream")

        def log_message(self, *a):
            pass
    servers = [ThreadingHTTPServer(("127.0.0.1", 0), h) for h in (Up, relay.H)]
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(relay, "UP", f"http://127.0.0.1:{servers[0].server_port}")

    def post(body):
        return httpx.post(f"http://127.0.0.1:{servers[1].server_port}/v1/messages", json=body, timeout=10).text
    try:
        assert post(req()) == "upstream" and len(sent) == 1
        for note in ("Output token limit hit. Resume directly", "Output token limit hit while you were still reasoning",
                     "<system-reminder>\nOutput token limit hit. Resume directly\n</system-reminder>"):
            r = post(req("half an ans", note))
            assert '"stop_reason": "max_tokens"' in r and '"output_tokens": 0' in r and len(sent) == 1
        merged = req()  # nothing of the cut reply was kept: the note follows the prompt in the same user message
        merged["messages"][0]["content"].append({"type": "text", "text": "Output token limit hit while you were still reasoning"})
        assert "max_tokens" in post(merged) and len(sent) == 1
        quoted = req("ok", "An agent wrote: Output token limit hit")  # only the CLI's own note begins with it
        assert post(quoted) == "upstream" and len(sent) == 2
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()


def test_the_log_names_the_model_that_answered_and_not_what_the_text_says():
    events = [{"type": "message_start", "message": {"model": "claude-a", "content": [], "stop_reason": None}},
              {"type": "content_block_delta", "delta": {"type": "text_delta", "text": '{"model": "claude-x"}'}},
              {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"iterations": [{"model": "claude-b"}]}}]
    sse = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()
    assert relay.answered(sse) == (["claude-a", "claude-b"], "end_turn")
    assert relay.answered(b'{"model": "claude-a", "stop_reason": "refusal"}') == (["claude-a"], "refusal")
    assert relay.answered(b"upstream") == ([], "")
