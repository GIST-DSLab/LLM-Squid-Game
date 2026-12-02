"""Registering a model (등록 모델) through the HTTP API: the Owner's OpenAI-compatible endpoint is faked by intercepting
httpx and its host name by intercepting the DNS lookup (no network)."""

from __future__ import annotations

import ipaddress
import socket

import httpx
import pytest
from web.testing import login

KEY = "sk-owner-key-not-real-123"
DNS = {  # host -> the addresses it resolves to
    "models.example.com": ["93.184.216.34"],
    "other.example.com": ["93.184.216.35"],
    "inside.example.com": ["10.0.0.5"],
    "loop.example.com": ["127.0.0.1"],
    "metadata.example.com": ["169.254.169.254"],
    "split.example.com": ["93.184.216.36", "192.168.1.20"],
    "v6loop.example.com": ["::1"],
    "localhost": ["127.0.0.1"],
}


class FakeEndpoint:
    """An OpenAI-compatible server at every public host of ``DNS``: answers POST <base_url>/chat/completions per
    ``mode`` (``ok``, ``no_usage``, ``down`` = no answer, ``http_401``); records each request."""

    def __init__(self, passthrough):
        self.mode, self.requests, self.passthrough = "ok", [], passthrough

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        if url.startswith("https://github.com/"):
            return self.passthrough(url, json=json, headers=headers, timeout=timeout, **kw)
        self.requests.append({"url": url, "json": json, "headers": headers})
        req = httpx.Request("POST", url)
        if self.mode == "down":
            raise httpx.ConnectTimeout("timed out", request=req)
        if self.mode == "http_401":
            return httpx.Response(401, json={"error": {"message": "bad key"}}, request=req)
        body = {"id": "x", "object": "chat.completion", "model": json["model"],
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "OK"}}]}
        if self.mode != "no_usage":
            body["usage"] = {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}
        return httpx.Response(200, json=body, request=req)


def fake_getaddrinfo(host, port, *args, **kw):
    if host not in DNS:
        raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
    out = []
    for a in DNS[host]:
        fam = socket.AF_INET6 if ipaddress.ip_address(a).version == 6 else socket.AF_INET
        out.append((fam, socket.SOCK_STREAM, 6, "", (a, port or 443)))
    return out


@pytest.fixture
def endpoint(github, monkeypatch):
    f = FakeEndpoint(httpx.post)  # the GitHub fake's post: logging in still works
    monkeypatch.setattr(httpx, "post", f.post)
    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setenv("WEB5_MODEL_KEY_SECRET", "a-secret-only-the-server-knows")
    return f


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def form(**over) -> dict:
    return {"name": "My Model", "base_url": "https://models.example.com/v1", "model": "my-model-7b", "api_key": KEY,
            "reasoning_effort": "low", "consent": True, **over}


def register(client, token, **over):
    return client.post("/api/registered-models", json=form(**over), headers=auth(token))


def mine(client, token) -> dict:
    r = client.get("/api/mine", headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


def test_a_model_whose_endpoint_answers_with_usage_is_registered_and_listed_as_mine(client, github, endpoint):
    token = login(client, github, id=1, login="owner")
    r = register(client, token)
    assert r.status_code == 200, r.text
    assert r.json()["check"]["completion_tokens"] == 3
    (m,) = mine(client, token)["models"]
    assert (m["name"], m["model"], m["base_url"], m["reasoning_effort"]) == (
        "My Model", "my-model-7b", "https://models.example.com/v1", "low")
    (req,) = endpoint.requests
    assert req["url"] == "https://models.example.com/v1/chat/completions"
    assert req["headers"]["Authorization"] == f"Bearer {KEY}"
    assert req["json"]["model"] == "my-model-7b" and req["json"]["reasoning_effort"] == "low"
    assert req["json"]["max_completion_tokens"] > 0


@pytest.mark.parametrize("mode, reason", [("no_usage", "usage"), ("down", "no answer"), ("http_401", "401")])
def test_a_check_call_without_usage_or_without_an_answer_is_refused_with_why_and_nothing_is_kept(
        client, github, endpoint, mode, reason):
    token = login(client, github, id=2, login="owner")
    endpoint.mode = mode
    r = register(client, token)
    assert r.status_code == 422 and reason in r.json()["detail"], r.text
    assert len(endpoint.requests) == 1  # one try: the Owner is waiting on the page
    assert mine(client, token)["models"] == []


@pytest.mark.parametrize("base_url", [
    "http://models.example.com/v1",          # not https
    "https://loop.example.com/v1",           # resolves to loopback
    "https://inside.example.com/v1",         # a private address
    "https://metadata.example.com",          # link-local (the cloud metadata server)
    "https://split.example.com/v1",          # one public and one private address
    "https://v6loop.example.com/v1",         # IPv6 loopback
    "https://127.0.0.1/v1",
    "https://[::ffff:10.0.0.1]/v1",          # an IPv4-mapped private address
    "https://localhost/v1",
    "https://nowhere.example.com/v1",        # does not resolve
])
def test_an_address_that_is_not_public_https_is_refused_before_any_call(client, github, endpoint, base_url):
    token = login(client, github, id=3, login="owner")
    r = register(client, token, base_url=base_url)
    assert r.status_code == 422 and ("https" in r.json()["detail"] or "address" in r.json()["detail"]
                                     or "resolve" in r.json()["detail"]), r.text
    assert endpoint.requests == [] and mine(client, token)["models"] == []


def test_without_a_login_token_nothing_is_registered(client, github, endpoint):
    assert client.post("/api/registered-models", json=form()).status_code == 401
    assert client.post("/api/registered-models", json=form(), headers=auth("not-a-token")).status_code == 401
    assert client.get("/api/mine").status_code == 401
    assert endpoint.requests == []


def test_no_answer_carries_the_api_key_and_only_its_owner_sees_the_base_url(client, github, endpoint, store):
    token = login(client, github, id=4, login="owner")
    other = login(client, github, id=5, login="someone-else")
    r = register(client, token)
    assert r.status_code == 200 and KEY not in r.text and r.json()["has_key"] is True
    model_id = r.json()["id"]
    answers = [r, client.get("/api/mine", headers=auth(token)), client.get("/api/mine", headers=auth(other)),
               client.get(f"/api/registered-models/{model_id}"),
               client.get(f"/api/registered-models/{model_id}", headers=auth(other))]
    assert all(a.status_code == 200 and KEY not in a.text for a in answers)
    assert "models.example.com" in answers[1].text
    assert all("models.example.com" not in a.text for a in answers[2:])
    assert answers[2].json()["models"] == []
    pub = answers[3].json()
    assert (pub["name"], pub["model"], pub["owner"]) == ("My Model", "my-model-7b", "owner")
    assert KEY.encode() not in store.path.read_bytes()  # kept encrypted
    assert client.get("/api/registered-models/999").status_code == 404


def test_a_model_without_a_key_needs_no_server_secret(client, github, endpoint, monkeypatch):
    monkeypatch.delenv("WEB5_MODEL_KEY_SECRET")
    token = login(client, github, id=6, login="owner")
    assert register(client, token).status_code == 503  # a key, but the server cannot keep it
    r = register(client, token, api_key="")
    assert r.status_code == 200 and r.json()["has_key"] is False
    assert "Authorization" not in endpoint.requests[-1]["headers"]


def test_without_consent_to_publish_nothing_is_registered_and_the_time_of_consent_is_kept(client, github, endpoint, clock):
    token = login(client, github, id=7, login="owner")
    for consent in (False, None, "yes"):
        r = register(client, token, consent=consent)
        assert r.status_code == 422 and "publish" in r.json()["detail"], r.text
    assert endpoint.requests == [] and mine(client, token)["models"] == []
    clock.advance(3600)
    assert register(client, token).status_code == 200
    (m,) = mine(client, token)["models"]
    assert m["consented_at"] == pytest.approx(clock.now)


def test_a_registered_model_cannot_be_changed_only_registered_anew(client, github, endpoint):
    token = login(client, github, id=8, login="owner")
    first = register(client, token).json()
    for method in ("put", "patch"):
        r = getattr(client, method)(f"/api/registered-models/{first['id']}", json=form(model="other"), headers=auth(token))
        assert r.status_code in (404, 405)
    second = register(client, token, base_url="https://other.example.com/v1", reasoning_effort="").json()
    assert [m["id"] for m in mine(client, token)["models"]] == [first["id"], second["id"]]
    assert mine(client, token)["models"][0]["base_url"] == "https://models.example.com/v1"


def test_the_page_registers_and_lists_and_the_top_bar_links_it(client):
    page = client.get("/mine.html")
    assert page.status_code == 200 and 'src="mine.js"' in page.text and 'name="consent"' in page.text
    js = client.get("/mine.js").text
    assert "/api/registered-models" in js and "/api/mine" in js and "web5Login.headers()" in js
    assert 'href="mine.html"' in client.get("/login.js").text
