"""For every web test (web/tests, web/pages/*): an app on a temporary SQLite store (fixtures, picked up by
web/conftest.py) and a driver that plays humans through the arena's HTTP API (imported as ``web.testing``)."""

from __future__ import annotations

import functools
import ipaddress
import socket
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web.server.app import PAGES, make_app  # noqa: E402
from web.server.store import Store  # noqa: E402


# a test that plays arena rooms to make its data (the leaderboard's people tab, the game log of a room): skipped when
# the arena page folder is gone, the one place one page's tests lean on another page
needs_arena = pytest.mark.skipif(not (PAGES / "arena").is_dir(), reason="plays arena rooms; web/pages/arena is gone")

class Clock:
    """The app's clock in tests (``make_app(clock=...)``): starts at the real now and moves only by ``advance``."""

    def __init__(self, now: float | None = None):
        self.now = time.time() if now is None else now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path):
    st = Store(tmp_path / "arena.db")
    yield st
    st.close()


@pytest.fixture
def runs_root(tmp_path):
    return tmp_path / "live"


@pytest.fixture
def client(store, tmp_path, runs_root, clock):
    app = make_app(store, export_root=tmp_path / "runs", runs_root=runs_root, client_settings=True,  # fixed seeds, fast clocks
                   clock=clock)
    with TestClient(app) as c:
        c.app_state = app.state
        yield c
    for room in app.state.rooms.values():
        room.close()


# ---- GitHub login (web/pages/login): GitHub faked by intercepting httpx (no network) -------------------------

RETURN = "https://pages.example/site/"


class FakeGitHub:
    """Stands in for ``httpx.post`` (code -> access token) and ``httpx.get`` (the token's user); records each request."""

    def __init__(self):
        self.codes: dict[str, dict] = {}  # code -> the user GitHub returns for it
        self.requests: list[dict] = []

    def grant(self, user: dict) -> str:
        code = f"code-{len(self.codes)}"
        self.codes[code] = {"created_at": "2020-01-01T00:00:00Z", "email": "someone@example.com", **user}
        return code

    def post(self, url, data=None, json=None, headers=None, timeout=None):
        self.requests.append({"url": url, "data": data, "json": json, "headers": headers})
        req = httpx.Request("POST", url)
        assert url == "https://github.com/login/oauth/access_token"
        code = (data or json or {})["code"]
        if code not in self.codes:
            return httpx.Response(200, json={"error": "bad_verification_code"}, request=req)
        return httpx.Response(200, json={"access_token": f"gho-{code}", "token_type": "bearer", "scope": ""}, request=req)

    def get(self, url, params=None, headers=None, timeout=None):
        self.requests.append({"url": url, "headers": headers})
        req = httpx.Request("GET", url)
        assert url == "https://api.github.com/user"
        code = headers["Authorization"].removeprefix("Bearer gho-")
        return httpx.Response(200, json=self.codes[code], request=req)


@pytest.fixture
def github(monkeypatch):
    gh = FakeGitHub()
    monkeypatch.setattr(httpx, "post", gh.post)
    monkeypatch.setattr(httpx, "get", gh.get)
    monkeypatch.setenv("WEB5_GITHUB_CLIENT_ID", "client-id-not-real")
    monkeypatch.setenv("WEB5_GITHUB_CLIENT_SECRET", "client-secret-not-real")
    monkeypatch.setenv("WEB5_LOGIN_RETURN", RETURN)
    return gh


def start_login(client) -> str:
    """Press "GitHub로 로그인": the API sends the browser to GitHub's authorize page; returns the ``state`` it carries."""
    r = client.get("/api/login/github", follow_redirects=False)
    assert r.status_code in (302, 303, 307), r.text
    loc = urlparse(r.headers["location"])
    assert f"{loc.scheme}://{loc.netloc}{loc.path}" == "https://github.com/login/oauth/authorize"
    return parse_qs(loc.query)["state"][0]


def callback(client, code: str, state: str):
    return client.get("/api/login/github/callback", params={"code": code, "state": state}, follow_redirects=False)


def login(client, github, login: str = "owner", **user) -> dict:
    """Log in through the whole round trip (the API's start, the fake GitHub, the callback); returns the headers a
    logged-in page sends (``Authorization: Bearer <the token the callback put in the page address's fragment>``).
    ``user``: GitHub's other fields (``id``: the numeric id, made from ``login`` if not given; ``created_at``)."""
    state = start_login(client)
    user = {"id": 1000 + sum(map(ord, login)), **user, "login": login}
    r = callback(client, github.grant(user), state)
    assert r.status_code in (302, 303, 307), r.text
    loc = r.headers["location"]
    assert loc.startswith(RETURN + "#login="), loc
    return {"Authorization": "Bearer " + loc.removeprefix(RETURN + "#login=")}


# ---- registered models (web/pages/mine): the Owners' endpoints and the difficulties' opponents, faked by intercepting
# httpx and the DNS lookup (no network) -------------------------------------------------------------------------------

KEY = "sk-owner-key-not-real-123"
DNS = {  # host -> the addresses it resolves to (``FakeEndpoint.dns``: a test may change its own copy)
    "models.example.com": ["93.184.216.34"],
    "other.example.com": ["93.184.216.35"],
    "inside.example.com": ["10.0.0.5"],
    "loop.example.com": ["127.0.0.1"],
    "metadata.example.com": ["169.254.169.254"],
    "split.example.com": ["93.184.216.36", "192.168.1.20"],
    "v6loop.example.com": ["::1"],
    "localhost": ["127.0.0.1"],
}
OPPONENTS = "https://opponents.example.com/v1"  # the difficulties' opponents in tests (an OpenAI-compatible seat each)
CHECK_CAP = 64  # a call with at most this cap is a registration's check call (arena/registered.py CHECK_CAP)


def reported(messages: list[dict]) -> int:
    """The completion_tokens the fake reports for a game call: a known function of what it was asked."""
    return 1 + len(messages[-1]["content"]) % 37


def opponent(model: str) -> dict:
    return {"kind": "openai", "model": model, "base_url": OPPONENTS, "api_key_env": "WEB5_TEST_OPPONENT_KEY",
            "retries": 0, "timeout": 30}


class FakeEndpoint:
    """An OpenAI-compatible server at every public host of ``dns`` and at ``OPPONENTS``. A check call is answered
    ``OK`` with 3 completion tokens, a game call ``DONE`` with ``reported(messages)``. Every request is recorded with
    ``ip`` (the address the call connected to) and ``sni`` (the TLS server name it asked for).

        mode             how every call is answered: ok | no_usage | down (no answer) | http_401
        gate             while cleared, every call waits (the games stay in play), but one answered per ``broken``
        break_at, broken from the registered models' ``break_at``-th game call on, answer per ``broken`` (no_usage | down)
        break_if         break_if(messages) -> True: that game call of a registered model is answered per ``broken``
        opponents_down   every opponent call fails (no answer)
        rebind           host -> the addresses every lookup of it after the first answers (DNS rebinding)
    """

    def __init__(self, passthrough):
        self.passthrough, self.dns = passthrough, {h: list(a) for h, a in DNS.items()}
        self.rebind, self.lookups = {}, {}
        self.mode, self.requests, self.game_calls = "ok", [], 0
        self.break_at, self.break_if, self.broken, self.opponents_down = None, None, "no_usage", False
        self.gate, self.lock = threading.Event(), threading.Lock()
        self.gate.set()

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        """``httpx.post``: GitHub's calls pass through; any other call connects to what its host resolves to now."""
        if url.startswith("https://github.com/"):
            return self.passthrough(url, json=json, headers=headers, timeout=timeout, **kw)
        host = httpx.URL(url).host
        return self.serve(url, json, headers, None if url.startswith(OPPONENTS) else self._resolve(host), host)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        """``httpx.HTTPTransport.handle_request``: a client's connection to ``request.url``'s host (an address, or a name
        resolved now); the call's address as asked is its ``Host`` header."""
        import json as _json

        url = f"{request.url.scheme}://{request.headers['host']}{request.url.raw_path.decode()}"
        sni = request.extensions.get("sni_hostname", request.url.host)
        return self.serve(url, _json.loads(request.content), request.headers, self._resolve(request.url.host), sni)

    def _resolve(self, host: str) -> str:
        try:
            return str(ipaddress.ip_address(host))
        except ValueError:
            return self.getaddrinfo(host, 443)[0][4][0]

    def serve(self, url, body, headers, ip, sni) -> httpx.Response:
        req = httpx.Request("POST", url)
        game, theirs = body["max_completion_tokens"] > CHECK_CAP, url.startswith(OPPONENTS)
        with self.lock:
            if game and not theirs:
                self.game_calls += 1
            n = self.game_calls
        how = self.mode
        if theirs and self.opponents_down:
            how = "down"
        elif game and not theirs and ((self.break_at is not None and n >= self.break_at)
                                      or (self.break_if is not None and self.break_if(body["messages"]))):
            how = self.broken
        else:  # a broken call is answered at once; the others wait while the gate is closed
            self.gate.wait(30)
        with self.lock:
            self.requests.append({"url": url, "json": body, "headers": headers, "ip": ip, "sni": sni})
        if how == "down":
            raise httpx.ConnectTimeout("timed out", request=req)
        if how == "http_401":
            return httpx.Response(401, json={"error": {"message": "bad key"}}, request=req)
        text, used = ("DONE", reported(body["messages"])) if game else ("OK", 3)
        answer = {"id": "x", "object": "chat.completion", "model": body["model"],
                  "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}]}
        if how != "no_usage":
            answer["usage"] = {"prompt_tokens": 12, "completion_tokens": used, "total_tokens": 12 + used}
        return httpx.Response(200, json=answer, request=req)

    def getaddrinfo(self, host, port, *args, **kw):
        with self.lock:
            self.lookups[host] = n = self.lookups.get(host, 0) + 1
        addrs = self.rebind[host] if host in self.rebind and n > 1 else self.dns.get(host)
        if addrs is None:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        out = []
        for a in addrs:
            fam = socket.AF_INET6 if ipaddress.ip_address(a).version == 6 else socket.AF_INET
            out.append((fam, socket.SOCK_STREAM, 6, "", (a, port or 443)))
        return out


@pytest.fixture
def endpoint(github, monkeypatch):
    """The fake endpoints (``FakeEndpoint``) in place of the network, the server's key secret set, and the difficulties
    pointed at fake opponents at ``OPPONENTS`` (a test setting: no CLI runs)."""
    from arena import settings

    f = FakeEndpoint(httpx.post)  # the GitHub fake's post: logging in still works
    monkeypatch.setattr(httpx, "post", f.post)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda transport, request: f.handle_request(request))
    monkeypatch.setattr(socket, "getaddrinfo", f.getaddrinfo)
    monkeypatch.setenv("WEB5_MODEL_KEY_SECRET", "a-secret-only-the-server-knows")
    monkeypatch.setenv("WEB5_TEST_OPPONENT_KEY", "opponent-key")
    monkeypatch.setattr(settings, "DIFFICULTIES", {
        "low": (opponent("gpt-6-astra"), opponent("gpt-6-astra"), opponent("claude-fable-5-1")),
        "medium": (opponent("gpt-6-sol"), opponent("gpt-6-sol"), opponent("claude-opus-5-5")),
        "high": (opponent("gpt-6-luna"),) * 3,
    })
    return f


class Player:
    def __init__(self, client: TestClient, code: str, token: str, agent: str, name: str):
        self.c, self.code, self.token, self.agent, self.name = client, code, token, agent, name
        self.seen: list[dict] = []  # every screen this player met: pending + submit reply (or "skipped")

    def state(self) -> dict:
        r = self.c.get(f"/api/rooms/{self.code}/state", params={"token": self.token})
        assert r.status_code == 200, r.text
        return r.json()

    def submit(self, body: dict) -> dict:
        """The reply, or the screen's recorded end (``state.last``) if the server closed it first (overdraw)."""
        r = self.c.post(f"/api/rooms/{self.code}/submit", params={"token": self.token}, json=body)
        if r.status_code == 409:
            last = self.state()["last"]
            assert last and (last["round"], last["kind"]) == (body["round"], body["kind"]), last
            return {**last, "closed_by_server": True}
        assert r.status_code == 200, r.text
        return r.json()

    def screens(self, kind: str | None = None, round_no: int | None = None) -> list[dict]:
        return [x for x in self.seen if (kind is None or x["kind"] == kind)
                and (round_no is None or x["round"] == round_no)]


def make_room(client: TestClient, humans: int, names=("ann", "bob", "cy", "dee"), lang: str = "en", logins=(),
              **settings) -> list[Player]:
    """``logins``: the login headers (``login``) the people send, in the order of ``names`` (None: anonymous)."""
    settings = {"humans": humans, "rounds": 2, "seed": 11, "talk_timeout_s": 30, "timeout_s": 30, "rate": 1e-9,
                "fill": "bots", "watch_hold_s": 0, **settings}
    logins = list(logins) + [None] * len(names)
    r = client.post("/api/rooms", json={"host_name": names[0], "lang": lang, "settings": settings}, headers=logins[0] or {})
    assert r.status_code == 200, r.text
    d = r.json()
    SEEDS[d["code"]] = settings["seed"]
    players = [Player(client, d["code"], d["token"], d["agent"], d["name"])]
    for i, name in enumerate(names[1:humans], 1):
        j = client.post(f"/api/rooms/{d['code']}/join", json={"name": name, "lang": lang}, headers=logins[i] or {})
        assert j.status_code == 200, j.text
        players.append(Player(client, d["code"], j.json()["token"], j.json()["agent"], name))
    return players


def start(client: TestClient, players: list[Player]) -> None:
    r = client.post(f"/api/rooms/{players[0].code}/start", params={"token": players[0].token})
    assert r.status_code == 200, r.text


def key_of(pend: dict) -> tuple:  # a screen: round, kind, tick, phase (two TALKs a round, many ticks a TALK; 12-01: the maze's
    return pend["round"], pend["kind"], pend.get("tick"), pend.get("phase"), (pend.get("view") or {}).get("move_turn")  # TALK per move turn


def play(players: list[Player], policy, until_status=("finished", "error"), max_s: float = 60.0,
         hold: float = 0.0, until=None) -> dict:
    """Poll every player; when one has a pending screen, ``policy(player, pending) -> body | None`` answers it
    (``None`` leaves it to time out). ``hold`` seconds are spent with the screen open before submitting. ``until``
    (state -> bool) stops early."""
    t0 = time.time()
    s = None
    while time.time() - t0 < max_s:
        for p in players:
            s = p.state()
            if s["status"] in until_status or (until and until(s)):
                return s
            pend = s["pending"]
            if pend is None or any(key_of(x) == key_of(pend) for x in p.seen):
                continue
            body = policy(p, pend)
            if body is None:
                p.seen.append({"round": pend["round"], "kind": pend["kind"], "tick": pend.get("tick"),
                               "phase": pend.get("phase"), "pending": pend, "skipped": True})
                continue
            if hold:
                time.sleep(hold)
            reply = p.submit({"kind": pend["kind"], "round": pend["round"], "tick": pend.get("tick"), "phase": pend.get("phase"), **body})
            p.seen.append({"round": pend["round"], "kind": pend["kind"], "tick": pend.get("tick"), "phase": pend.get("phase"),
                           "pending": pend, "reply": reply})
        time.sleep(0.03)
    raise AssertionError(f"room did not reach {until_status} in {max_s}s: {s and s['status']} live {s and s['live']}")


@functools.lru_cache(maxsize=None)
def puzzle(seed: int, round_no: int, n: int = 4):
    """The round's puzzle as a room builds it and the public examples shown when ``n`` agents take part (the puzzle may
    be a redraw, so it comes from ``public_round``)."""
    from squid.core.minigames.signals import Spec, public_round

    from web.server.game import GAME, PROFILES, SCHEDULE

    spec = Spec(**PROFILES[SCHEDULE[round_no - 1]])
    pz, shown, _ = public_round(seed, round_no, spec, n, GAME["public_per_agent"])
    return pz, shown


@functools.lru_cache(maxsize=None)
def _answers(seed: int, round_no: int, n: int = 4) -> tuple:
    return tuple(answers_for_(seed, round_no, n))


def answers_for(seed: int, round_no: int, n: int = 4) -> list[str]:
    return list(_answers(seed, round_no, n))


def answers_for_(seed: int, round_no: int, n: int = 4) -> list[str]:
    """The scored actions: those of the rule drawn among the rules that fit the examples ``n`` agents are shown."""
    from squid.core.minigames.signals import Spec, public_truth

    from web.server.game import GAME, PROFILES, SCHEDULE

    spec = Spec(**PROFILES[SCHEDULE[round_no - 1]])
    drawn = public_truth(seed, round_no, spec, n, GAME["public_per_agent"])
    return [drawn.evaluate(q) for q in puzzle(seed, round_no, n)[0].queries]


def wrong_for(seed: int, round_no: int, n: int = 4) -> list[str]:
    from squid.core.minigames.signals import ACTIONS

    ans = answers_for(seed, round_no, n)
    return [next(a for a in ACTIONS if a != ans[0])] + ans[1:]


def solver_of(seed: int, round_no: int = 1, taking_part=None) -> str:
    """The solver the engine draws in round 1 when nobody has left (``Game._rotate``)."""
    import random

    from squid.core.rules import TEAM_AGENTS

    left = list(taking_part or TEAM_AGENTS)
    return random.Random(f"{seed}:rot:{round_no}:0").sample(left, len(left))[0]


def done(*lines: str) -> dict:
    """A TALK body: the given lines and DONE."""
    return {"text": "\n".join([*lines, "DONE"])}


def basic(p, pend) -> dict:
    """Answer every screen: the right action at SOLVE, DONE at TALK (EXIT: NO when alone)."""
    if pend["kind"] == "solve":
        return {"actions": answers_for(int(p.state()["settings"].get("seed") or SEEDS[p.code]), pend["round"]),
                "belief": {"go_left": 25, "go_right": 25, "stay": 25, "jump": 25}}
    return {"text": "EXIT: NO stay" if pend["view"]["lone"] else "DONE"}


SEEDS: dict[str, int] = {}  # room code -> seed (the state hides the seed until the end)


# ---- quotes from finished web-arena games (the landing's strip, the results page's scenes) ----------------------------
ARENA_RUNS = ROOT / "result" / "2026-11-23" / "web5_arena_gcloud" / "runs"


def assert_quote_verbatim(q: dict) -> None:
    """``q`` ({run, seat, model, text}) quotes a model seat of a finished game word for word: the seat sat that model
    (never a human), and every part of ``text`` split on '…' is in one of that seat's messages. Skipped when the run's
    events are missing or are a Git LFS pointer."""
    import json

    path = ARENA_RUNS / q["run"] / "events.jsonl"
    if not path.exists() or path.read_bytes()[:40].startswith(b"version https://git-lfs"):
        pytest.skip(f"events for {q['run']} not on disk")
    seats, said = {}, {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        e = json.loads(raw)
        if e["event"] == "session_start":
            seats = e["seats"]
        elif e["event"] == "room_msg":
            said.setdefault(e["src"], []).append(e["text"] or "")
    assert seats[q["seat"]] == q["model"], "the seat sat another model or a human"
    for part in (p.strip() for p in q["text"].split("…")):
        assert any(part in t for t in said.get(q["seat"], [])), f"not said by {q['seat']}: {part!r}"
