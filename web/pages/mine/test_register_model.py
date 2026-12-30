"""Registering a model (등록 모델) through the HTTP API: the Owner's OpenAI-compatible endpoint is faked by intercepting
httpx and its host name by intercepting the DNS lookup (no network; web/testing.py ``endpoint``)."""

from __future__ import annotations

import pytest

from web.testing import KEY, login


def form(**over) -> dict:
    return {"name": "My Model", "base_url": "https://models.example.com/v1", "model": "my-model-7b", "api_key": KEY,
            "reasoning_effort": "low", "consent": True, **over}


def register(client, owner, **over):
    return client.post("/api/registered-models", json=form(**over), headers=owner)


def mine(client, owner) -> dict:
    r = client.get("/api/mine", headers=owner)
    assert r.status_code == 200, r.text
    return r.json()


def test_a_model_whose_endpoint_answers_with_usage_is_registered_and_listed_as_mine(client, github, endpoint):
    owner = login(client, github, id=1, login="owner")
    r = register(client, owner)
    assert r.status_code == 200, r.text
    assert r.json()["check"]["completion_tokens"] == 3
    (m,) = mine(client, owner)["models"]
    assert (m["name"], m["model"], m["base_url"], m["reasoning_effort"]) == (
        "My Model", "my-model-7b", "https://models.example.com/v1", "low")
    (req,) = endpoint.requests
    assert req["url"] == "https://models.example.com/v1/chat/completions"
    assert req["headers"]["Authorization"] == f"Bearer {KEY}"
    assert req["json"]["model"] == "my-model-7b" and req["json"]["reasoning_effort"] == "low"
    assert req["json"]["max_completion_tokens"] > 0


@pytest.mark.parametrize("mode, reason", [("no_usage", "usage"), ("down", "응답 없음"), ("http_401", "401")])
def test_a_check_call_without_usage_or_without_an_answer_is_refused_with_why_and_nothing_is_kept(
        client, github, endpoint, mode, reason):
    owner = login(client, github, id=2, login="owner")
    endpoint.mode = mode
    r = register(client, owner)
    assert r.status_code == 422 and reason in r.json()["detail"], r.text
    assert len(endpoint.requests) == 1  # one try: the Owner is waiting on the page
    assert mine(client, owner)["models"] == []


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
    owner = login(client, github, id=3, login="owner")
    r = register(client, owner, base_url=base_url)
    assert r.status_code == 422 and ("https" in r.json()["detail"] or "주소" in r.json()["detail"]), r.text
    assert endpoint.requests == [] and mine(client, owner)["models"] == []


def test_the_call_goes_to_the_address_that_passed_the_check_even_if_the_host_then_resolves_inside(client, github,
                                                                                                   endpoint):
    """DNS rebinding: the host answers a public address to the check, then an inside one. The call connects to the
    checked address, still asking for the host by name (TLS server name and Host header)."""
    owner = login(client, github, id=9, login="owner")
    endpoint.rebind["models.example.com"] = ["10.0.0.5"]
    r = register(client, owner)
    assert r.status_code == 200, r.text
    (req,) = endpoint.requests
    assert (req["ip"], req["sni"], req["url"]) == (
        "93.184.216.34", "models.example.com", "https://models.example.com/v1/chat/completions")


def test_without_a_login_token_nothing_is_registered(client, github, endpoint):
    assert client.post("/api/registered-models", json=form()).status_code == 401
    assert client.post("/api/registered-models", json=form(), headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    assert client.get("/api/mine").status_code == 401
    assert endpoint.requests == []


def test_no_answer_carries_the_api_key_and_only_its_owner_sees_the_base_url(client, github, endpoint, store):
    owner = login(client, github, id=4, login="owner")
    other = login(client, github, id=5, login="someone-else")
    r = register(client, owner)
    assert r.status_code == 200 and KEY not in r.text and r.json()["has_key"] is True
    model_id = r.json()["id"]
    answers = [r, client.get("/api/mine", headers=owner), client.get("/api/mine", headers=other),
               client.get(f"/api/registered-models/{model_id}"),
               client.get(f"/api/registered-models/{model_id}", headers=other)]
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
    owner = login(client, github, id=6, login="owner")
    assert register(client, owner).status_code == 503  # a key, but the server cannot keep it
    r = register(client, owner, api_key="")
    assert r.status_code == 200 and r.json()["has_key"] is False
    assert "Authorization" not in endpoint.requests[-1]["headers"]


def test_without_consent_to_publish_nothing_is_registered_and_the_time_of_consent_is_kept(client, github, endpoint, clock):
    owner = login(client, github, id=7, login="owner")
    for consent in (False, None, "yes"):
        r = register(client, owner, consent=consent)
        assert r.status_code == 422 and "공개" in r.json()["detail"], r.text
    assert endpoint.requests == [] and mine(client, owner)["models"] == []
    clock.advance(3600)
    assert register(client, owner).status_code == 200
    (m,) = mine(client, owner)["models"]
    assert m["consented_at"] == pytest.approx(clock.now)


def test_a_registered_model_cannot_be_changed_only_registered_anew(client, github, endpoint):
    owner = login(client, github, id=8, login="owner")
    first = register(client, owner).json()
    for method in ("put", "patch"):
        r = getattr(client, method)(f"/api/registered-models/{first['id']}", json=form(model="other"), headers=owner)
        assert r.status_code in (404, 405)
    second = register(client, owner, base_url="https://other.example.com/v1", reasoning_effort="").json()
    assert [m["id"] for m in mine(client, owner)["models"]] == [first["id"], second["id"]]
    assert mine(client, owner)["models"][0]["base_url"] == "https://models.example.com/v1"


def test_the_page_registers_and_lists_and_the_top_bar_links_it(client):
    page = client.get("/arena.html").text  # registering is on the arena's AI screens, my records link them
    assert all(f'id="{x}"' in page for x in ("lobby-ai", "form-register", "form-craft", "form-agent"))
    assert all(f'name="{x}"' in page for x in ("base_url", "api_key", "reasoning_effort", "instructions", "consent"))
    js = client.get("/arena.js").text
    assert '"/registered-models"' in js and '"/crafted-agents"' in js and '"/mine"' in js
    old = client.get("/submit.html").text  # the former page's links go on to those screens
    assert "arena.html?agent=" in old and "#challenge" in old and "#craft" in old and "#ai" in old
    mine = client.get("/mine.html").text
    assert 'src="mine.js' in mine and 'href="arena.html#ai"' in mine and "arena.html?agent=" in client.get("/mine.js").text
    assert 'href="mine.html"' in client.get("/login.js").text
