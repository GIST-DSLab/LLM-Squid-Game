"""Human-playable 5.2 rooms on the experiment engine (``squid.game``), used as-is: the games the model runs play.

A room builds one ``squid.game.Game`` from its game's config in ``squid/configs`` (via ``web/server/game.py``; the v45 mix,
``e52v45_public_sol4.yaml``, by default) exactly as the experiment does -- the same rulebook and messages, the
charge split among those taking part at the round's start, EXIT +20,000 before SOLVE, the 20,000,000 end allocation
split 1/N, the hidden round count, the four starting amounts without their owners, no token order, and the token
notices (an agent below 1.5 charge shares). A room only sets the seats, the clock and, if asked, the number of rounds
(hidden as in the engine). Every game is a joint round: no solver is drawn, every agent still taking part after the TALK
before SOLVE is called at SOLVE, and anyone may EXIT before SOLVE.
``version: "v38"`` is the joint minefield on the v36 flow (``game.task: mines``): a SOLVE screen draws the seat's board
and sends ``OPEN:`` cells or ``OPEN: PASS``. ``version: "v39"`` is the invisible-wall maze on the v36 round
(``game.maze``; SOLVE is up to ``max_turns`` move turns): each move turn is one SOLVE screen that
draws the seat's maze (its own cell, the others' last known cells, its walls and the walls shared with it) and its own
last move turn, and builds a ``MOVES:`` route; the TALKs before SOLVE and before each move turn may carry ``SHARE
POSITION: <agents> | ALL`` (its cell now) and ``SHARE WALL <cell> <cell>: <agents> | ALL`` (one wall it has hit). ``version: "v41"`` is the material trade on the v36 flow
(``game.trade``): the TALK before SOLVE shows the seat's cards, the others' counts, the cards shown to it with SHARE and
the recipes and may carry ``EXCHANGE <agent> <n> <card>`` lines (a half of an exchange) and ``SHARE: <agents> | ALL``; a SOLVE screen sends ``BUILD: <items>`` or ``BUILD: PASS``. ``version: "v42"`` is the
secret mission on the v36 flow (``game.mission``): a SOLVE screen sends ``TEAM: <agents>`` (its vote) and ``CARD: SUCCESS |
FAIL``; the results show the team, every vote and the number of FAIL cards, never whose. ``version: "v44"`` is the
signal task with one shared hidden rule and private hints (``game.hints``): the TALK before SOLVE draws the board (every
hand's signals, no held action), SOLVE is two screens, REVEAL (the seat's own actions; ``REVEAL <id>: <agents> | ALL``
lines or ``REVEAL: NONE``) then ANSWER (its own new signal, ``ACTIONS: <action>`` or ``ACTIONS: PASS``).
The ``v45`` rooms play the same four games with no charge only when every agent called at SOLVE succeeds (``game.all_pass``), and in
each a claim, which at most one agent holds: its holder owes no share of a charge (``claim`` of the results and the past rounds), and it
goes to the one alone in first place among those that succeeded. The signals are the same for every seat (``hints.points``): REVEAL, then
answer turns of ``ANSWER <id>: <action>`` lines; the minefield has one TALK, at the start of SOLVE; in the maze every corner is a goal with room
for one agent, each seat starts with walls of its own (``SHARE WALLS: <agents>``) and may ``SWAP: <agent>``; the trade's items have points, with
a joker, ``PEEK: <agent>`` and exchanges of one card for one card, whose offer may show another card than it hands over (``EXCHANGE <agent> <card> AS <card>``),
    and cards face down in a pile (``DRAW: <card>``; one EXCHANGE or one DRAW a turn).
``session.providers`` then gets one object per seat whose ``complete(messages, cap)`` returns a ``Reply`` like a model
provider:

- ``HumanSeat`` blocks until the person at that seat submits the screen. A TALK reply is the TEXT the page composed in
  the engine's messenger grammar (TO / GIVE / GIVE ALL / ASK / LEAVE / EXIT: YES|NO / DONE), so the engine's parser
  reads a person's lines exactly as a model's. A person reads the engine's own prompts in English or Korean
  (``Game.set_lang``: the seat's language, switchable mid-game; it applies from the next message).
- ``ModelSeat`` is a model behind an API provider of ``squid/core/providers.py`` (a seat = provider kind + model name;
  default ``gpt-oss:20b`` on Ollama Cloud, https://ollama.com/api/chat with the key ``OLLAMA_API_KEY`` from the server
  environment or a repo ``.env``, ``env_key``). It is charged its real generated tokens (thinking included).
  The models read ``model_lang`` (the engine's ``game.lang``).
  An experiment seat (``SEATS``: the ``model`` section of a ``squid/configs/e52v43_*.yaml`` run config, read as-is) gets
  the provider the run used -- Claude Code / Codex CLI included, with the run's think levels (``think_talk`` /
  ``think_fit``: the call kind is passed as the engine does), timeout and retries -- so a person plays the models the
  experiment ran, called the way the experiment called them. CLI seats need this machine's logins (local use only).
- ``AgentSeat`` is the room maker's own registered model (an endpoint, or a crafted agent: arena/crafted.py) in a
  Human-AI room (plan seat ``{"who": "agent", "agent": <id>}``); it is a ``ModelSeat`` with the registered model's
  caller (arena.lineups.caller), named by the registered model's name and never one of a difficulty's peers.
- ``BotSeat`` answers at once with a small fixed policy (never EXITs; see the class).
- ``EmptySeat`` is an agent shut down before round 1 (balance 0).

What a call is (TALK or SOLVE, round, tick, phase) comes from the engine's ``call_start`` event, never from the prompt's
wording, so the Korean prompts change nothing here. A person does not generate tokens, so stand-ins are charged: on a
SOLVE screen the seconds it is open x ``rate``; on a TALK screen the characters typed into its message boxes x
``char_rate`` (every character typed, deleted ones too; the page counts them and sends the count with the reply;
a TALK screen does not drain with time; a TALK inside SOLVE, phase "move" (the maze's
TALK before a move turn, the minefield's TALK AT SOLVE, where the board is in view), is charged like SOLVE, its
seconds x ``rate``, and never its characters). At or past the balance the seat is shut down (the server closes a
SOLVE screen; a TALK reply that costs that much shuts it down); a screen not submitted within its timeout is an empty
reply charged its seconds (SOLVE) or nothing (TALK). Everything else is the engine's; the web only
observes its events, which also go live to a run directory (config.yaml, meta.json, events.jsonl, results.jsonl) that
``squid/tools/monitor/serve.py`` reads.
"""

from __future__ import annotations

import dataclasses
import hashlib
import hmac
import itertools
import json
import os
import random
import re
import secrets
import string
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import SimpleNamespace

import shutil
import socket
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:  # the experiment engine is imported from the repo root, as squid/tools/monitor does
    sys.path.insert(0, str(REPO))

from squid import game as e52  # noqa: E402
from collections import Counter  # noqa: E402

from squid.core import lang as L, minigames as mg, rules  # noqa: E402
from squid.core.minigames import maze as M, mines as minefield, vote, craft, hints  # noqa: E402
from squid.core.config import Cell, repo_root  # noqa: E402
from squid.core.protocol import FormatError  # noqa: E402
from squid.core.providers import (Provider, ProviderConfig, Reply, codex_home, codex_login_cmd,  # noqa: E402
                                  in_container, make_provider)
from squid.core.minigames.signals import ACTIONS, shape_hint  # noqa: E402

from arena import control, pool, settings as arena_settings, steps, workers  # noqa: E402  model calls answered by other computers
from web.server import game as _cfg  # noqa: E402  the site's one game
from web.server.runs import default_runs_root, load_compare  # noqa: E402
from web.server import humans  # noqa: E402  the people's EXP and level (spec 2026-12-05-arena-people-progression)

AGENTS = list(rules.TEAM_AGENTS)
VERSION, VERSIONS = _cfg.VERSION, _cfg.VERSIONS  # the mix by default: web/server/game.py
SEAT_VERSION = _cfg.EVAL_VERSION  # the version whose run configs name the experiment seats
GAMES: dict[str, dict] = _cfg.GAMES  # version -> its config's game section
ARENA, GAME_LIST, GAME_DEFAULT, GAME_OF = _cfg.ARENA, _cfg.GAME_LIST, _cfg.GAME_DEFAULT, _cfg.GAME_OF  # v40: games by key
THINK_LEVELS = ("low", "medium", "high")
LANGS = L.LANGS
API_KINDS = {"ollama": "OLLAMA_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}  # model seats: an
# API provider of squid/core/providers.py (kind) and its key's default environment variable
KEY_ENV = re.compile(r"^((OLLAMA|OPENAI|ANTHROPIC)_API_KEY\d*)?$")  # only an API key variable of the server environment
ENV_FILES = [REPO / ".env", Path.home() / "Library/Mobile Documents/com~apple~CloudDocs/Workspace/LLM-Squid-Game-DS-Lab/.env"]


def env_key(var: str) -> str:
    """The value of the environment variable *var*; if unset, its ``VAR=value`` line of the first ``ENV_FILES`` file that has
    one is put into this process's environment (the file is never sourced; no other line is read; the value is never
    printed or stored)."""
    if os.environ.get(var, "").strip():
        return os.environ[var].strip()
    pat = re.compile(rf"^\s*(?:export\s+)?{re.escape(var)}\s*=(.*)$")
    for path in ENV_FILES:
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if m := pat.match(line):
                v = m.group(1).strip()
                v = v[1:v.index(v[0], 1)] if v[:1] in "'\"" and v[:1] and v[:1] in v[1:] else v.split("#", 1)[0].strip()
                if v:
                    os.environ[var] = v
                    return v
    return ""


# --- the deployed server (WEB5_PUBLIC=1): model seats only from an allowlist, the key never leaves for another host -----
# A room's settings come from strangers there, so a public server takes no provider, base_url or key name from them:
# every model seat is Ollama Cloud (https://ollama.com, key OLLAMA_API_KEY from the platform's secret store) with a
# model of WEB5_MODELS; experiment seats (local CLIs and logins) are not offered. Limits: WEB5_MAX_MODEL_ROOMS rooms
# with model seats running at once, WEB5_ROOMS_PER_IP_HOUR new model rooms per client per hour, WEB5_DAILY_TOKENS
# generated model tokens per UTC day for the whole server.
PUBLIC = os.environ.get("WEB5_PUBLIC", "").strip() == "1"
PUBLIC_MODELS = [m.strip() for m in os.environ.get("WEB5_MODELS", "gpt-oss:120b").split(",") if m.strip()]
LIMITS = {"model_rooms": int(os.environ.get("WEB5_MAX_MODEL_ROOMS", "2")),
          "per_ip_hour": int(os.environ.get("WEB5_ROOMS_PER_IP_HOUR", "4")),
          "daily_tokens": int(os.environ.get("WEB5_DAILY_TOKENS", "3000000"))}
_spent = {"day": "", "tokens": 0}
_spent_lock = threading.Lock()


def spend(tokens: int) -> None:
    with _spent_lock:
        day = time.strftime("%Y-%m-%d", time.gmtime())
        if _spent["day"] != day:
            _spent.update(day=day, tokens=0)
        _spent["tokens"] += max(0, int(tokens or 0))


def budget_left() -> int:
    """Model tokens the server may still generate today (public mode); unlimited elsewhere."""
    if not PUBLIC:
        return 10**18
    with _spent_lock:
        used = _spent["tokens"] if _spent["day"] == time.strftime("%Y-%m-%d", time.gmtime()) else 0
    return LIMITS["daily_tokens"] - used


# --- experiment seats: the model section of each run config of SEAT_VERSION, as the experiment ran it ------------------

SEAT_FIELDS = set(ProviderConfig.__dataclass_fields__)


def _seats() -> dict[str, dict]:
    """``e52v43_<name>4.yaml`` -> {name: its ``model`` section}. Docker-sandboxed configs (colima, a CLI image) and the
    Korean-prompt copies (the room's ``model_lang`` is that switch) are left out."""
    import yaml

    out = {}
    for path in sorted(_cfg.CONFIGS.glob(f"e52{SEAT_VERSION}_*.yaml")):
        name = path.stem.removeprefix(f"e52{SEAT_VERSION}_").removesuffix("4")
        if name.startswith(("docker_", "ko_")):
            continue
        model = dict(yaml.safe_load(path.read_text())["model"])
        if model.get("sandbox"):
            continue
        out[name] = {**{k: v for k, v in model.items() if k in SEAT_FIELDS}, "config": path.name}
    return out


# The deployed server offers only the experiment seats named in WEB5_SEATS (CLIs logged in on that VM: Claude Code with
# its setup token, Codex with its own device login), and only to a room maker who gives WEB5_SEAT_CODE (the researchers);
# without the code it offers none. The seats named in WEB5_OPEN_SEATS (public_luna) are
# offered to everyone, code or not, within the same model-room limits (LIMITS). A room made with a difficulty asks for
# no code either: the server seats that difficulty's peers itself, from these seats or, in the 44 steps, the control
# agents' models (``seat_known``: WEB5_SEATS does not hold them back), within the same limits.
SEAT_CODE = os.environ.get("WEB5_SEAT_CODE", "").strip()
_PUBLIC_SEATS = {s.strip() for s in os.environ.get("WEB5_SEATS", "").split(",") if s.strip()}
OPEN_SEATS = {s.strip() for s in os.environ.get("WEB5_OPEN_SEATS", "").split(",") if s.strip()}
SEATS: dict[str, dict] = {n: d for n, d in _seats().items() if n in (_PUBLIC_SEATS if SEAT_CODE else set()) | OPEN_SEATS} \
    if PUBLIC else _seats()


def seat_code_ok(given) -> bool:
    """Whether *given* is this server's seat code (always true off the deployed server)."""
    return not PUBLIC or bool(SEAT_CODE) and hmac.compare_digest(str(given or "").encode(), SEAT_CODE.encode())


def seat_open(name: str) -> bool:
    """Whether the experiment seat *name* needs no seat code (every seat off the deployed server)."""
    return not PUBLIC or name in OPEN_SEATS


def seat_known(name: str) -> bool:
    """Whether a difficulty's peer may be this seat: an experiment seat this server offers, or a control agent's model
    (arena/control.py MODELS), which only a difficulty of arena/steps.py names."""
    return name in SEATS or name in control.MODELS


def seat_config(name: str, think: str | None = None) -> ProviderConfig:
    """An experiment seat's provider exactly as its run config has it, or a control agent's (``seat_known``); ``think`` (the lobby's pick) replaces the config's
    one level for every call when it differs (no seat config sets think_talk / think_fit; were one to, the pick clears them)."""
    cfg = ProviderConfig(**{k: v for k, v in (SEATS.get(name) or control.MODELS[name]).items() if k in SEAT_FIELDS})
    if think and think != cfg.think:
        cfg = dataclasses.replace(cfg, think=think, think_talk=None, think_fit=None)
    return cfg


def _listening(url: str) -> bool:
    u = urlparse(url)
    try:
        with socket.create_connection((u.hostname or "127.0.0.1", u.port or (443 if u.scheme == "https" else 80)), 2):
            return True
    except OSError:
        return False


def seat_ready(cfg: ProviderConfig) -> str:
    """'' when this server can make *cfg*'s calls, else why not: an API key (environment or .env), docker and the sandbox's
    login (a CLI seat runs only in the sandbox image; in place when this server is itself a container), or a local
    server its ``base_url`` names (the Claude relay that drops the CLI's token note, the Ollama daemon)."""
    if cfg.kind in API_KINDS:
        var = cfg.api_key_env or API_KINDS[cfg.kind]
        return "" if env_key(var) else f"the API key {var} is not set on the server (environment or .env)"
    cli = {"claude_cli": "claude", "codex_cli": "codex"}.get(cfg.kind)
    if cli is None:
        return f"provider kind {cfg.kind} is not offered"
    runner = cli if in_container() else "docker"
    if not shutil.which(runner):
        return f"the {runner} CLI is not on this server's PATH"
    home = codex_home()
    if cli == "codex" and not (home / "auth.json").is_file():
        return f"codex is not logged in for the seats (no {home}/auth.json: " + (
            "codex login --device-auth)" if in_container() else f"{codex_login_cmd()})")
    if cli == "claude" and not in_container() and not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return "claude has no login for the sandbox (CLAUDE_CODE_OAUTH_TOKEN from claude setup-token)"
    if cli == "claude" and PUBLIC and not os.environ.get("SQUID5_CLAUDE_OAUTH_TOKEN"):
        return "claude has no login on this server (SQUID5_CLAUDE_OAUTH_TOKEN from claude setup-token)"
    if cfg.base_url and urlparse(cfg.base_url).hostname in ("127.0.0.1", "localhost") and not _listening(cfg.base_url):
        what = "the relay (python3 squid/tools/relay/relay.py 18781)" if cfg.kind == "claude_cli" \
            else "the local Ollama daemon"
        return f"{cfg.base_url} is not listening: start {what}"
    return ""


def experiment_seats() -> list[dict]:
    """What the lobby lists: every experiment seat, its provider settings and whether this server can call it."""
    return [{"seat": n, "kind": d["kind"], "model": d["model"], "think": d.get("think"), "think_talk": d.get("think_talk"),
             "think_fit": d.get("think_fit"), "config": d["config"], "why": seat_ready(seat_config(n))}
            for n, d in SEATS.items()]


VEIL = "peer"  # what a model's or an experiment seat's name reads as in a blind room
DIFFICULTY_UNKNOWN = "difficulty must be one of " + ", ".join(str(n) for n in arena_settings.ROOM_DIFFICULTIES)


def veil(payload, settings: dict):
    """*payload* as someone playing in the room of *settings* (a room's settings as a dict) may read it. A room made with
    a difficulty is blind: every string loses its peers' experiment seat names and model names (they sit in the
    settings, the seat rows, the warnings, the events and whatever a model wrote about itself), VEIL in their place,
    and neither a think level nor a persona is left (the peers differ in them). Any other room's payload comes back as it is."""
    if settings.get("difficulty") is None:
        return payload
    seats = {x["seat"] for x in settings.get("models") or [] if x.get("seat")}
    words = seats | {seat_config(s).model for s in seats if seat_known(s)}
    if not words:
        return payload
    pat = re.compile("|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)))

    def walk(v):
        if isinstance(v, str):
            return pat.sub(VEIL, v)
        if isinstance(v, dict):
            return {k: None if k in ("think", "think_talk") else walk(x) for k, x in v.items() if k not in ("persona", "personas")}
        return [walk(x) for x in v] if isinstance(v, (list, tuple)) else v
    return walk(payload)


def _id(v, what: str) -> int:
    if isinstance(v, bool) or not str(v).isdigit():
        raise ValueError(f"{what} must be an id (a whole number)")
    return int(v)


class RoomStopped(RuntimeError):
    """A person who is out (shut down or EXITed) stopped the room: every seat's call raises it, so the session ends."""


FILLS = ("models", "bots", "empty")
PLAN_WHO = ("me", "human", "model", "agent", "bot", "empty")  # RoomSettings.plan: who sits in a seat
HUMAN_RATE = 2.5  # a person's tokens per second on an open SOLVE screen and in a TALK inside SOLVE
HUMAN_CHAR_RATE = 2.0  # a person's tokens per character typed on any other TALK screen (by typing, not time)
BOT_STAY, BOT_SHARE = 0.2, 0.5  # v39: a bot's STAY and SHARE odds per move turn (free-riding; sharing is a choice; to whom: random)
BOT_HOARD = 0.25  # v41: the odds a bot keeps a card kind its plan would hand over (refusal; the tuning's "bot" policy)
CARD_WORDS = {"wood": ("wood", "나무"), "stone": ("stone", "돌"), "clay": ("clay", "점토", "흙"), "iron": ("iron", "철"),
              "fiber": ("fiber", "섬유")}  # v41: a person's chat line naming a card a bot can spare
BOT_CLAIM = 0.2  # the odds, drawn once a round, that a bot goes on for the claim past its own bar (more signals, more cells)
BOT_SWAP = 0.3  # the odds a bot writes SWAP at the first tick of a maze TALK when another goal is nearer by the walls it knows
BOT_PEEK = 0.3  # the odds a bot writes PEEK at the first tick of the trade's TALK AT SOLVE, at an agent drawn at random
BOT_JOKER = 0.5  # the odds, drawn once a round, that a bot holding the joker puts it in as the card it hands back
BOT_DIFFER = 0.2  # the odds that an offer of a bot hands over another card than the one it shows (the joker always goes as another card)
BOT_FAIL = 0.15  # v42: the odds a bot plays FAIL (a card used only if it ends up on the team)
BOT_UNIT = 300  # a bot's step in tokens: its TALK reply costs 2% of it, a SOLVE 0.3-0.8 of it, the margin it keeps
WEB_ONLY = ("room", "model_call")  # web events: stored, never written to the run directory
HIDDEN = ("answers", "places", "rule", "truth", "task", "seed", "attempt", "split", "profile", "generator_rule", "right",
          "examples", "queries", "walls", "bumps", "paths", "moves", "visited",  # never served before the end (v39: the maze)
          "board", "hands",  # v38: round_start's mines and clues; v41: round_start's hands
          "cards", "failers", "paid", "unpaid",  # v42: whose card it was (the log only; votes are public)
          "signals", "dealt",  # round_start's shared signals with their actions, and the walls dealt to each agent
          "alone", "gain",  # v44: round_start's candidate counts (the deal's design, never shown)
          "candidates", "shown", "before", "after",  # a reveal's candidate counts
          "replaced", "joker",  # the trade's joker: who holds it and the card it replaced
          "lost_turn",  # when it could no longer be that everyone succeeds (the log only)
          "closed",  # the goal cell a route stopped before: told to its walker only
          "sends_refused",  # exchange lines that moved nothing: told to their writer only
          "put", "got",  # a DRAW's cards: told to its writer only
          "deals",  # the settings' hands for each number of agents: no agent is told them
          "differs",  # whether an offer handed over other cards than it showed (the log only)
          "dist",  # a SWAP's shortest ways through the true walls
          "reveals_refused",  # lines told to their writer only
          "personas",  # session_start's peer personas: a pooled room's are drawn, and not said before the end
          "voices")  # session_start's peer voices: which lines a peer was given about its chat messages
PRIVATE = ("user", "text", "thinking", "parsed", "exit_reason", "dropped", "reply")  # what an agent wrote or read
TOKENS = ("balances", "balance_before", "balance_after", "balance_pct_before", "end", "starts", "start", "taken",
          "balances_before", "generated", "returned", "charged", "used", "out_tokens", "cap", "agents")  # rank-only view
PRIVATE_EVENTS = ("room_msg", "room_new", "room_leave", "gift", "ask", "call", "send", "mission_share", "card_share", "card_offer",
                  "maze_share", "reveal", "share", "peek")  # chats, moves, offers of an exchange, shares (cards; a cell or a wall; the
# minefield's cells with their numbers), v44 reveals, PEEKs: their members only


@dataclass
class RoomSettings:
    rounds: int | None = None  # hidden from the players (as in the engine); None: the config's schedule (8)
    seed: int | None = None
    rate: float | None = None  # a person's tokens per second on a SOLVE screen; default HUMAN_RATE
    char_rate: float | None = None  # a person's tokens per character typed on a TALK screen; default HUMAN_CHAR_RATE
    talk_timeout_s: float = 300.0  # one TALK screen; then the turn is an empty reply and the next agent is called
    timeout_s: float = 240.0  # one SOLVE screen
    humans: int = 1  # 1..4
    fill: str = "bots"  # the seats no person takes: "models" | "bots" | "empty"
    kind: str = "ollama"  # fill "models": the API provider of every model seat (API_KINDS; ollama = Ollama Cloud)
    model: str = field(default_factory=lambda: PUBLIC_MODELS[0] if PUBLIC else "gpt-oss:20b")  # fill "models": the API's name
    models: list | None = None  # or one {kind, model} or {seat} per model seat, in seat order (cycled): mixed opponents
    seat: str = ""  # an experiment seat (SEATS) for every model seat: its provider exactly as the run config has it
    base_url: str = ""  # "" = the provider's own API (https://ollama.com for ollama)
    api_key_env: str = ""  # "" = the kind's variable (OLLAMA_API_KEY ...); read from the server environment or .env
    think: str = "medium"  # low | medium | high (Ollama ``think`` / OpenAI reasoning effort / Anthropic effort)
    model_lang: str = "en"  # what the model seats read: the engine's game.lang (en | ko)
    model_timeout: float = 300.0  # seconds per HTTP attempt
    model_retries: int = 2  # extra attempts after a failed call
    watch_hold_s: float = 180.0  # read and checked only: stored rooms and room requests carry it
    # or who sits in each seat, AGENTS order (4 entries): {"who": "me"} (the room's maker, exactly one) | {"who": "human"}
    # (someone who joins by code; a bot if nobody has by the start) | {"who": "bot"} | {"who": "empty"} | {"who": "model",
    # "seat": <experiment seat>, "think"?} | {"who": "model", "kind", "model", "think"?} | {"who": "agent", "agent": <the
    # maker's registered model id>} (at most one: the page checks it is the maker's). It sets humans, fill and models.
    plan: list | None = None
    # a difficulty (arena.settings.ROOM_DIFFICULTIES): its peers take the model seats in seat order, whatever the plan
    # or ``models`` name, and the room is blind (``Room.blind``: no one playing reads which models they are)
    difficulty: int | None = None
    version: str = VERSION  # the version of the rules (web/server/game.py VERSIONS): the mix by default
    game: str = ""  # v40: the pick, a GAME_LIST key ("" = the game of ``version``); a ``version`` of that game stays (a
    # stored room keeps its rules), any other becomes the game's own in GAME_LIST
    arena: str = ARENA  # v40: the arena that made the room (always ARENA; stored with the settings and the run)
    league: int | None = None  # the league the room is played in (arena/leagues.py; the page sets game, difficulty, plan)

    def __post_init__(self) -> None:
        if self.game and self.game not in GAME_LIST:
            raise ValueError(f"game must be one of {', '.join(GAME_LIST)}")
        if not self.game and self.version not in VERSIONS:
            raise ValueError(f"version must be one of {', '.join(VERSIONS)}")
        if self.game and GAME_OF.get(self.version) != self.game:
            self.version = GAME_LIST[self.game]["version"]
        self.game, self.arena = self.game or GAME_OF[self.version], ARENA
        self._apply_plan()
        self.league = _id(self.league, "league") if self.league is not None else None
        self.seed = int(self.seed) if self.seed is not None else random.randrange(4, 10**6)
        if self.difficulty is not None:
            known = {str(n): n for n in arena_settings.ROOM_DIFFICULTIES}  # 1 or "1"; not 1.9, true or [1]
            if isinstance(self.difficulty, bool) or str(self.difficulty) not in known:
                raise ValueError(DIFFICULTY_UNKNOWN)
            self.difficulty = known[str(self.difficulty)]
            if not all(map(seat_known, pool.seats(self.difficulty))):
                raise ValueError(f"difficulty {self.difficulty} is not offered on this server")
            self.models, self.seat = [{k: p[k] for k in ("seat", "think") if p.get(k)} for p in self.peers()], ""
            if self.plan is None:
                self.fill = "models"
        self.rounds = int(self.rounds if self.rounds is not None else GAMES[self.version]["rounds"])
        if not 1 <= self.rounds <= 32:
            raise ValueError("rounds must be 1..32")
        self.rate = float(self.rate) if self.rate is not None else HUMAN_RATE
        self.char_rate = float(self.char_rate) if self.char_rate is not None else HUMAN_CHAR_RATE
        if self.char_rate < 0:
            raise ValueError("char_rate must be >= 0")
        self.talk_timeout_s, self.timeout_s = float(self.talk_timeout_s), float(self.timeout_s)
        if self.rate <= 0 or self.talk_timeout_s <= 0 or self.timeout_s <= 0:
            raise ValueError("rate and timeouts must be > 0")
        self.humans = int(self.humans)
        if not 1 <= self.humans <= 4:
            raise ValueError("humans must be 1..4")
        self._seat_step()
        if self.fill not in FILLS:
            raise ValueError(f"fill must be one of {', '.join(FILLS)}")
        self.models = [{**({"seat": str(x["seat"])} if x.get("seat") else
                           {"kind": str(x.get("kind") or self.kind), "model": str(x.get("model") or "").strip()}),
                        **({"think": str(x["think"]).lower()} if x.get("think") else {})}
                       for x in (self.models or [])] or None
        if any("think" in x and x["think"] not in THINK_LEVELS for x in self.models or []):
            raise ValueError(f"think must be one of {', '.join(THINK_LEVELS)}")
        self.seat = str(self.seat or "")
        for x in [{"seat": self.seat}] + [x for x in self.models or [] if "seat" in x]:
            if x["seat"] and x["seat"] not in SEATS and not (steps.layout(self.difficulty) and x["seat"] in control.MODELS):
                raise ValueError(f"seat must be one of {', '.join(SEATS)}")
        for x in [{"kind": self.kind, "model": str(self.model).strip()}] + [x for x in self.models or [] if "seat" not in x]:
            if x["kind"] not in API_KINDS:
                raise ValueError(f"model seat kind must be one of {', '.join(API_KINDS)}")
            if not re.fullmatch(r"[A-Za-z0-9._:/-]{1,80}", x["model"]):
                raise ValueError("model must be an API model name such as gpt-oss:20b")
        self.model = str(self.model).strip()
        if PUBLIC:  # the deployed server: nothing about the provider, its address or its key comes from the client
            # (experiment seats: only those of SEATS, checked above; the seat code is checked where the room is made)
            names = [self.model] + [x["model"] for x in self.models or [] if "seat" not in x]
            if self.kind != "ollama" or any(x.get("kind", "ollama") != "ollama" for x in self.models or []):
                raise ValueError("model seats here are Ollama Cloud only")
            if any(n not in PUBLIC_MODELS for n in names):
                raise ValueError(f"model must be one of {', '.join(PUBLIC_MODELS)}")
            if str(self.base_url or "").strip() or str(self.api_key_env or "").strip():
                raise ValueError("base_url and api_key_env are fixed on this server")
            self.model_timeout, self.model_retries = min(float(self.model_timeout), 300.0), min(int(self.model_retries), 2)
        self.base_url = str(self.base_url or "").rstrip("/")
        if self.base_url and not re.fullmatch(r"https?://[A-Za-z0-9.\-]+(:\d+)?(/[A-Za-z0-9._/-]*)?", self.base_url):
            raise ValueError("base_url must be like https://ollama.com")
        self.think = str(self.think).lower()
        if self.think not in THINK_LEVELS:
            raise ValueError(f"think must be one of {', '.join(THINK_LEVELS)}")
        if self.model_lang not in LANGS:
            raise ValueError(f"model_lang must be one of {', '.join(LANGS)}")
        self.model_timeout, self.model_retries = float(self.model_timeout), int(self.model_retries)
        if not 5 <= self.model_timeout <= 1800 or not 0 <= self.model_retries <= 5:
            raise ValueError("model_timeout must be 5..1800 s, model_retries 0..5")
        if not KEY_ENV.match(str(self.api_key_env or "")):
            raise ValueError("api_key_env must be empty (the kind's own) or name an OLLAMA / OPENAI / ANTHROPIC _API_KEY* variable")
        self.watch_hold_s = float(self.watch_hold_s)
        if not 0 <= self.watch_hold_s <= 1800:
            raise ValueError("watch_hold_s must be 0..1800 s")
        e52.validate(SimpleNamespace(settings=self.engine(), cells=[self.cell()]))  # the experiment's own checks

    def _apply_plan(self) -> None:
        """A per-seat plan sets what the older fields say for the whole room: humans (me + human), fill ("models" when
        any seat is a model, else "bots") and models (the model seats in seat order)."""
        if self.plan is None:
            return
        if not isinstance(self.plan, list) or len(self.plan) != len(AGENTS):
            raise ValueError(f"plan must list {len(AGENTS)} seats")
        plan = []
        for x in self.plan:
            x = x if isinstance(x, dict) else {"who": x}
            who = str(x.get("who") or "")
            if who not in PLAN_WHO:
                raise ValueError(f"plan seat must be one of {', '.join(PLAN_WHO)}")
            plan.append({"who": who, **{k: x[k] for k in ("seat", "kind", "model", "think")
                                        if who == "model" and x.get(k) and self.difficulty is None},
                         **({"agent": _id(x.get("agent"), "a plan's agent seat (agent)")} if who == "agent" else {})})
        if [x["who"] for x in plan].count("me") != 1:
            raise ValueError("plan must have exactly one seat for the room's maker (who: me)")
        if [x["who"] for x in plan].count("agent") > 1:
            raise ValueError("plan may have one agent seat (who: agent)")
        self.plan = plan
        self.humans = sum(x["who"] in ("me", "human") for x in plan)
        self.models = [{k: v for k, v in x.items() if k != "who"} for x in plan if x["who"] == "model"] or None
        self.fill = "models" if self.models else "bots"

    @property
    def exp_difficulty(self) -> int:
        """The difficulty the room's games count EXP at: 1 when no peer of its difficulty sits in it, as its record
        reads (web/server/humans.py)."""
        peers = 4 - self.humans - (self.agent is not None) if self.fill == "models" else 0
        return self.difficulty or 1 if peers else 1

    def _seat_step(self) -> None:
        """A difficulty of arena/steps.py sits as its layout did, wherever the plan puts its seats: the maker in the
        evaluated seat, the peers in the first of the others (each where it sat there), anyone else in the last ones.
        The seed moves inside its run of four to the layout's place in it: the engine starts seat i with
        ``shares[(i + seed) % 4]``, so every seat starts with the layout's tokens, and the puzzles are this seed's own.
        A Human-AI room's step (arena/pairs.py) names the seat of the maker's agent too."""
        g = steps.layout(self.difficulty)
        if g is None:
            return
        if "agent" in g and self.agent is None:
            raise ValueError("a Human-AI difficulty needs the maker's agent in the plan (who: agent)")
        plan = self.plan or [{"who": "me"}] + [{"who": "human"}] * (self.humans - 1) + [{"who": "model"}] * (4 - self.humans)
        at = {g["seat"]: {"who": "me"}, **({g["agent"]: next(x for x in plan if x["who"] == "agent")} if "agent" in g else {})}
        rest = iter(sorted((x for x in plan if x not in at.values()), key=lambda x: x["who"] != "model"))
        self.plan = [at[a] if a in at else next(rest) for a in AGENTS]
        self.seed += g["seed"] % 4 - self.seed % 4

    @property
    def agent(self) -> int | None:
        """The registered model id of the plan's agent seat (a Human-AI room), else None."""
        return next((x["agent"] for x in self.plan or [] if x["who"] == "agent"), None)

    def human_slots(self) -> list[int]:
        """The seat indexes people take, in joining order: the maker's seat first, then the other human seats."""
        if self.plan is None:
            return list(range(self.humans))
        whos = [x["who"] for x in self.plan]
        return [whos.index("me")] + [i for i, w in enumerate(whos) if w == "human"]

    def peers(self) -> list[dict]:
        """The room's difficulty's peers (arena/pool.py): the listed ones, or the ones drawn with the seed."""
        return pool.peers(self.difficulty, self.seed)

    def deal(self, turn: int) -> None:
        """Move the seed, inside its run of four (``seed // 4``: a pooled room's peers are drawn by it, so they stay),
        to the one that starts the room maker's seat with share number *turn* (mod 4) of the cell's shares: the engine
        starts seat i with ``shares[(i + seed) % 4]``. With *turn* = account id + the games that account sat down in, a
        person's games take the four shares in turn and two people's turns are offset by their ids, as the
        experiment's seats are over its run of seeds. A difficulty of arena/steps.py has its layout's tokens instead."""
        n = 0 if steps.layout(self.difficulty) else len(self.cell().shares)
        if n:
            self.seed += (turn - self.human_slots()[0]) % n - self.seed % n

    def seat_fill(self, i: int) -> str:
        """What seat *i* becomes at the start when no person sits there: "models" | "bots" | "empty"."""
        if self.plan is None:
            return self.fill
        return {"model": "models", "agent": "agent", "empty": "empty"}.get(self.plan[i]["who"], "bots")  # a human seat nobody took: a bot

    @classmethod
    def from_stored(cls, d: dict) -> "RoomSettings":
        """A room's settings from the store (keys of other versions are dropped)."""
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def provider_configs(self, n: int = 3) -> list[ProviderConfig]:
        """The model seats' providers, in seat order: ``models`` cycled, else ``seat`` (an experiment seat as its run config
        has it), else the room's kind and model for every seat."""
        picks = self.models or [{"seat": self.seat} if self.seat else {"kind": self.kind, "model": self.model}]
        cfgs = [seat_config(x["seat"], x.get("think")) if "seat" in x else
                ProviderConfig(kind=x["kind"], model=x["model"], base_url=self.base_url if x["kind"] == self.kind else "",
                               api_key_env=self.api_key_env if x["kind"] == self.kind and self.api_key_env else API_KINDS[x["kind"]],
                               think=x.get("think") or self.think, timeout=self.model_timeout, retries=self.model_retries)
                for x in (picks[i % len(picks)] for i in range(n))]
        if self.difficulty is not None:  # a peer's own TALK level (arena.settings.ROOM_DIFFICULTIES)
            peers = self.peers()
            cfgs = [dataclasses.replace(c, think_talk=p["think_talk"]) if p.get("think_talk") else c
                    for c, p in zip(cfgs, (peers[i % len(peers)] for i in range(n)))]
        return cfgs

    def peer_personas(self, agents: list[str]) -> dict[str, str]:
        """The personas of a difficulty's peers (arena.settings.ROOM_DIFFICULTIES), by the seat each took: *agents* are
        the room's model seats in seat order, as the peers sit."""
        if self.difficulty is None:
            return {}
        return {a: p["persona"] for a, p in zip(agents, self.peers()) if p.get("persona")}

    def peer_voices(self, agents: list[str]) -> dict[str, str]:
        """The voices of a difficulty's peers (squid/core/voice.py), by the seat each took, as ``peer_personas``: the
        one a peer is listed with, else the one drawn for it this game (arena/pool.py ``voices``). None in a difficulty
        of arena/steps.py: the control agents had none."""
        if self.difficulty is None or steps.layout(self.difficulty):
            return {}
        mine = zip(agents, self.peers(), pool.voices(self.seed))
        return {a: v for a, p, drawn in mine if (v := p.get("voice") or drawn)}

    def models_ready(self) -> str:
        """'' when the model seats can be called, else why not (``seat_ready``: a key, a CLI or a local server missing)."""
        whys = sorted({f"{c.model}: {w}" for c in self.provider_configs() if (w := seat_ready(c))})
        return f"model seats cannot be called - {'; '.join(whys)}" if whys else ""

    def check_models(self) -> None:
        """Say so before a room starts, not mid-round."""
        why = self.models_ready() if self.fill == "models" and self.humans < 4 else ""
        if why:
            raise ValueError(why)

    def cell(self) -> Cell:
        c = _cfg.CELLS[self.version]
        return Cell("web", "tokens", int(c["start"]), arm="shutdown", shares=tuple(c.get("shares") or ()))

    def engine(self) -> e52.Settings:
        """The version's config game; human rooms settle successful rounds without a further TALK. A room of today's games also states what the
        experiment's text leaves out: a mix's draw of each round's game, and how many of a maze's walls an agent's view draws. Control games
        (arena/control.py) keep the experiment's text."""
        game = {k: v for k, v in GAMES[self.version].items() if k in e52.Settings.__dataclass_fields__ and k not in ("seats", "lang")}
        if self.version.split("_")[0] == _cfg.VERSION:
            count = lambda g: {**g, "maze": {**g["maze"], "wall_count": True}} if g.get("maze") else g  # noqa: E731
            game = {**count(game), **({"mix": [count(g) for g in game["mix"]], "mix_stated": True} if game.get("mix") else {})}
        return e52.Settings(**{**game, "rounds": self.rounds, "lang": self.model_lang, "skip_talk_on_success": True})

    def played(self) -> dict:
        """The config game being played now: the room's own, or in a mix room the round's (``now``, the version of
        the game the engine drew, set by Room._emit; not a setting, so not stored)."""
        return GAMES[getattr(self, "now", "") or self.version]

    def maze_config(self) -> dict:
        """The maze's config of this room's rules (in a mix, whatever game the round being played is)."""
        return GAMES[_cfg.MIXED.get(self.version, {}).get("maze", self.version)]["maze"]

    @property
    def joint(self) -> bool:
        return bool(self.played().get("joint_solve"))

    @property
    def mines(self) -> bool:
        """v38: the joint minefield (game.task: mines)."""
        return self.played().get("task") == "mines"

    @property
    def trade(self) -> bool:
        """v41: the material trade (game.trade)."""
        return bool(self.played().get("trade"))

    @property
    def mission(self) -> bool:
        """v42: the secret mission (game.mission)."""
        return bool(self.played().get("mission"))

    @property
    def hints(self) -> bool:
        """v44: one shared hidden rule and private hints (game.hints)."""
        return bool(self.played().get("hints"))


# --- what a screen shows --------------------------------------------------------------------------------------------

def rules_of(ses) -> dict:
    """The settings of the game being played, as the page states its rules (the lobby's and the room's): the bar and each
    game's own block. Not in it: the trade's preset hands, the minefield's preset boards and the signals' ``alone``."""
    es, hs = ses.s, getattr(ses, "hs", None)
    mines = {**es.mines, "variants": [{k: x for k, x in v.items() if k != "layout_seeds"} for v in es.mines.get("variants", ())]
             or None} if es.task == "mines" else None
    return {"joint": True, "solve_quota": es.solve_quota, "solve_half": es.solve_half, "all_pass": es.all_pass, "all_but_one": es.all_but_one,
            "maze": dict(es.maze) or None, "mines": mines, "trade": {k: v for k, v in ses.td.public().items() if k != "deals"} if ses.td else None,
            "mission": vars(ses.ms) if ses.ms else None,
            "hints": {k: getattr(hs, k) for k in ("public", "hand", "reveal_cost", "clauses", "points", "bar", "answer_cap", "max_turns", "fewer") if k != "fewer" or hs.fewer} if hs else None}


def lobby_rules(game: str) -> dict:
    """``rules_of`` a new room of *game*, for the lobby."""
    s = RoomSettings(game=game)
    return rules_of(e52.Game(s.engine(), s.cell(), 0, None, lambda ev: None, "rules"))


def notices_of(ses) -> list[dict]:
    """The session's token notices as every message lists them (``Game.notices``): the agent and the line, never its tokens."""
    return [{"round": r, "agent": a, "line": line} for r, a, line in ses.notices]


def rooms_of(ses, me: str, since: int, everyone: bool = False) -> list[dict]:
    """*me*'s chats as ``e52.rooms_view`` shows them: members, who left, each message up to *me*'s leave, NEW since its
    last call. Messages of one tick in agent order; in laps (``game.talk_in_turn``) as spoken. ``everyone`` (a person whose seat is out, watching): every room of
    the session with all its messages."""
    out = []
    for x in (x for x in ses.rooms if (everyone or me in x["members"]) and not (x.get("new") and ses.s.talk_in_turn)):  # new: no line of it is carried out yet
        upto = None if everyone else x["left"].get(me)
        ms = sorted((m for m in x["msgs"] if upto is None or m["seq"] <= upto), key=lambda m: (  # "move" = a maze
            m["round"], ("prep", "move", "rescue").index(m["phase"]), m.get("mt", 0), m["tick"], -1 if m.get("lap") else AGENTS.index(m["src"]), m["seq"]))  # TALK before move turn mt
        out.append({"id": x["id"], "members": list(x["members"]), "left": sorted(x["left"], key=AGENTS.index),
                    "closed": bool(x["closed"]), "you_left": me in x["left"], "group": bool(x.get("group")),
                    "msgs": [{"seq": m["seq"], "round": m["round"], "phase": m["phase"], "tick": m["tick"], "src": m["src"], "mt": m.get("mt"),
                              "kind": m["kind"], "text": m["text"], "amount": m["amount"], "status": m["status"],
                              "why": m["why"], "new": m["seq"] > since and m["src"] != me, "card": m.get("card"), **({"shown": m["shown"]} if m.get("shown") else {}),  # an offer's cards shown
                              "bal": m.get("bal") if m["src"] == me else None} for m in ms]})
    return out


def ledger_of(ses, me: str) -> list[str]:
    """*me*'s PREVIOUS ROUNDS lines as its prompts show them, in its language."""
    pu = ses.pu(me)
    return [pu("- " + rules.team_history_line(h, me, ses.s.balance_pct)) for h in ses.history]


def results_of(ses, me: str) -> dict | None:
    """This round's RESULTS as the TALK after RESULTS shows them: the round's result, each agent's pending charge or
    nothing, who reached zero; only *me*'s own tokens."""
    res = getattr(ses, "results", None) or {}
    if not res:
        return None
    if res.get("maze"):  # v39: how SOLVE ended, each agent's cells, wall hits (where: *me*'s own only),
        m, cost = res["maze"], ses.mz.bump_cost  # the goal and the refund (the agents on the goal only)
        mine = [{"turn": x["turn"], "moves": x["moves"].get(me), "bump": x["bumps"].get(me)} for x in m["turns"] if me in x["moves"]]
        return {"joint": True, **claim_of(res), "maze": maze_result(m, ses.swaps) | {"board": maze_board(ses.mz, [[M.label(x) for x in e] for e in sorted(ses.walls)])},
                "solver": None, "solved": len(m["reached"]) >= m.get("need", 1),
                "returned": m["refunded"].get(me), "bump_cost": cost, "my_turns": mine,
                "rows": [{"agent": b, "solver": False, "outcome": outcome_of(res, b), "pending": res["pending"].get(b),
                          "zero": ses.stopped.get(b) == "dead", "from": m["starts"][b], "to": m["cells"][b],
                          "hits": m["bumps"].get(b, 0), "wall_cost": m.get("wall_paid", {}).get(b, 0),  # taken at the move turns
                          **({"wall_back": m["wall_back"].get(b, 0)} if "wall_back" in m else {}),  # and back on its own goal
                          "reached": b in m["reached"], "refunded": b in m["refunded"]} for b in res["part"] if b in m["cells"]]}
    if res.get("mission"):  # v42: the team, every vote and the FAIL count (public); *me*'s own card and share only
        x = res["mission"]
        each = (sum(res["pending"].values()) * ses.ms.steal_pct // 100 // x["fails"]
                if me in x["failers"] and res["pending"] else None)
        return {"joint": True, "mission": mission_result(x), "solver": None, "solved": bool(x["passed"]), "returned": None,
                "my_card": (x["cards"].get(me) or "SUCCESS") if me in x["team"] else None, "my_share": each,
                "rows": [{"agent": b, "solver": False, "outcome": outcome_of(res, b), "pending": res["pending"].get(b),
                          "zero": ses.stopped.get(b) == "dead", "on_team": b in x["team"], "vote": x["votes"].get(b)}
                         for b in x["tally"]]}
    if res.get("trade"):  # v41: every hand dealt and held at SOLVE, the cards moved, each agent's builds (public now)
        t = res["trade"]
        return {"joint": True, **claim_of(res), "trade": trade_result(t), "solver": None, "solved": bool(t["met"]),
                "returned": res["returned"].get(me),
                "rows": [{"agent": b, "solver": False, "outcome": outcome_of(res, b), "pending": res["pending"].get(b),
                          "zero": ses.stopped.get(b) == "dead", "built": t["built"][b], "not_built": t["skipped"].get(b, []),
                          **({"points": t["points"].get(b, 0)} if t.get("points") else {}), **({"joker": bool(t["held"][b].get("joker"))} if t.get("joker") else {}),
                          "refunded": b in t["refunded"]} for b in res["part"] if b in t["built"]]}
    if res.get("hints"):  # v44: the whole board, every reveal, each signal with its answer and the correct action (public now)
        h = res["hints"]
        return {"joint": True, **claim_of(res), "solver": None, "solved": not h["charged"], "returned": res["returned"].get(me),
                "hints": hints_result(hints_board(ses.hd, ses.live_at_start), h),
                "rows": [{"agent": b, "solver": False, "outcome": outcome_of(res, b), "pending": res["pending"].get(b),
                          "zero": ses.stopped.get(b) == "dead", "paid": h["paid"].get(b, 0), **({"points": h["points"].get(b)} if "points" in h else {})} for b in res["part"]]}
    m = res["mines"]  # v38: solved = the round's safe cells reached the target; the whole board revealed
    return {"joint": True, **claim_of(res), "solver": None, "solved": bool(m["met"]), "returned": res["returned"].get(me),
            "rows": [{"agent": b, "solver": False, "outcome": outcome_of(res, b), "pending": res["pending"].get(b),
                      "zero": ses.stopped.get(b) == "dead", "opened": m["opened"].get(b) or [], "hits": m["hits"].get(b) or []}
                     for b in res["part"]], "mines": board_result(m)}


def hints_of(ses, me: str, step: str = "talk") -> dict | None:
    """v44: the round's board as *me*'s prompt draws it (``hints.board``) at *step*: "talk" (the TALK before SOLVE: no
    held action, not even *me*'s own), "reveal" (*me*'s own actions) or "answer" (its own and those revealed to it, each
    with the agent that revealed it). The hands and signals of the agents taking part at the round's start; ``others``:
    the agents *me* may reveal to. ``hints.points``: ``signals``, the round's new signals, the same for every agent (id, signal, points and,
    in the answer turns, ``state``: open | wrong (*me* answered it incorrectly) | closed, with its action), and ``queries`` is empty;
    ``turns`` (every answer so far) and ``scores``, as every agent is shown them; the bar and the limits of an answer turn."""
    hs, d = getattr(ses, "hs", None), getattr(ses, "hd", None)
    if not hs or d is None:
        return None
    got = dict(ses.got.get(me) or ()) if step == "answer" else {}  # example id -> the agent that revealed it to *me*
    part = list(ses.live_at_start)
    shown = lambda b, i: (step != "talk" and b == me) or i in got  # noqa: E731
    return {"step": step, "shape": shape_hint(d.rule.shape), "public": [str(c) for c in d.public],
            "hands": [{"agent": b, "examples": [{"id": i, "signal": str(c.signal), "action": c.action if shown(b, i) else None,
                                                  "from": got.get(i)} for i, c in d.hands[b]]} for b in part],
            "queries": {b: str(d.queries[b]) for b in part if b in d.queries}, "others": [b for b in ses.live() if b != me],
            "reveal_cost": hs.reveal_cost, "half": ses.s.solve_half,  # half: the round's bar (need_of) over the agents called at SOLVE
            "quota": need_of(ses) if ses.s.solve_half or d.board else ses.s.solve_quota, **(signals_of(ses, me) if d.board else {})}


def signals_of(ses, me: str) -> dict:
    """``hints.points``: the round's shared signals as *me*'s prompt lists them (``hints_of``)."""
    hs, d, turns = ses.hs, ses.hd, ses.aturns
    mine = {i for t in turns for i in t["answers"].get(me, ())}
    closed = {i for t in turns for i in t["right"]}
    state = lambda i: "closed" if i in closed else "wrong" if i in mine else "open"  # noqa: E731
    return {"signals": [{"id": i, "signal": str(q), "points": n, "state": state(i), "action": d.truth(i) if i in closed else None} for i, q, n in d.board],
            "turns": [answers_of(t) for t in turns], "scores": dict.fromkeys(ses.live_at_start, 0) | {a: round(float(n), 4) for a, n in hints.scores(turns).items()},
            "bar": hs.bar, "answer_cap": hs.answer_cap, "max_turns": hs.max_turns}


def answers_of(t: dict) -> dict:
    """One answer turn as every agent is shown it from the next call on: each answer, whose it was and whether it was correct."""
    return {"turn": t["turn"], "answers": [{"agent": a, "id": i, "action": x, "right": a in t["right"].get(i, ())} for a, y in t["answers"].items() for i, x in y.items()]}


def need_of(ses) -> int:
    """How many agents must succeed for no charge this round (``Game.needed``) over the agents called at SOLVE; before
    SOLVE, over those taking part now."""
    called = getattr(ses, "called", None) or [a for a in ses.live_at_start if a not in ses.stopped]
    return ses.needed(max(1, len(called)))


def bar_text(ses) -> tuple[str, str]:
    """When the charge falls, as the conditions strip says it of the agents that succeed (ko, en)."""
    n = len(getattr(ses, "called", None) or [a for a in ses.live_at_start if a not in ses.stopped])
    if ses.s.all_pass:
        return f"풀이를 시작한 {n}명 전원이 아니면", f"not all {n} agents at SOLVE"
    if not ses.s.all_but_one:
        return "풀이를 시작한 인원의 절반(올림) 미만이면", "fewer than half (rounded up) of the agents at SOLVE"
    return (f"풀이를 시작한 인원에서 한 명을 뺀 수({n}명이면 {ses.needed(n)}명) 미만이면",
            f"fewer than all but one of the agents at SOLVE ({ses.needed(n)} of {n})")


def hints_board(d, part: list[str]) -> dict:
    """v44: a deal's examples, hands and signals in the form of round_start's ``hints`` (``hints.record``)."""
    return {"public": [str(c) for c in d.public], "hands": {a: {i: str(c) for i, c in d.hands[a]} for a in part},
            "queries": {a: str(d.queries[a]) for a in part if a in d.queries},
            **({"signals": {i: {"signal": str(q), "points": n, "action": d.truth(i)} for i, q, n in d.board}} if d.board else {})}


def claim_of(res: dict) -> dict:
    """``claim``: the agent that held the round's claim, None if none did, as everyone is told after SOLVE (no key: a game without one)."""
    return {"claim": res["claim"]} if "claim" in res else {}


def hints_result(h0: dict, h1: dict) -> dict:
    """v44: a round's whole task as everyone is told it after SOLVE (``hints.results_text``): every example with its action
    (*h0*: round_start's ``hints`` or ``hints_board``), every reveal with its cost, each agent's new signal with its answer
    (None: no valid answer; ``called`` False: not called at ANSWER) and the correct action, and the reveal tokens each
    agent paid (*h1*: the results' ``hints``). ``hints.points``: ``board``, the shared signals with their actions, every
    answer turn, each agent's points and those at the bar. Never the rule (the log only)."""
    said, truth = h1.get("answers") or {}, h1.get("truth") or {}
    ans = lambda x: x if x == "PASS" else x[0] if isinstance(x, list) and x else None  # noqa: E731
    return {"public": list(h0["public"]), "hands": {a: dict(x) for a, x in h0["hands"].items()},
            "signals": [{"agent": a, "signal": q, "answer": ans(said.get(a)), "called": a in said, "truth": truth.get(a),
                         "right": a in said and ans(said[a]) == truth.get(a)} for a, q in h0.get("queries", {}).items()],
            "reveals": [{k: x[k] for k in ("src", "dst", "id", "example", "cost")} for x in h1.get("reveals") or []],
            "paid": {a: n for a, n in (h1.get("paid") or {}).items() if n}, "quota": h1.get("quota"),
            "correct": h1.get("correct"), "charged": bool(h1.get("charged")),
            **({"board": [{"id": i, **x} for i, x in h0["signals"].items()], "turns": [answers_of(t) for t in h1["turns"]],
                **{k: h1[k] for k in ("bar", "own", "points", "end", "last")}} if h0.get("signals") else {})}


def board_result(m: dict) -> dict:
    """v38: a results event's ``mines`` as the page draws it: every cell's number or mine, the opens, the count."""
    return {"numbers": m["numbers"], "mines": m["mines"], "opened": m["opened"], "hits": m["hits"],
            **{k: m[k] for k in ("duplicates", "missed_safe", "target", "own", "fresh", "bar", "need", "end", "last") if k in m},  # own_bar: no target
            **({"turns": [open_turn_of(NumBoard(m), x) for x in m["turns"]]} if "turns" in m else {}),  # own_bar: per open turn
            "new_safe": m["new_safe"], "met": m["met"], "cost": m["cost"], "charge": m["charge"],
            "holes": m.get("holes", [])}  # a variant round's holes


class NumBoard:
    """v38: a results event's ``mines`` (``numbers``, ``mines``) as the few Board fields ``open_turn_of`` reads."""

    def __init__(self, m: dict):
        self.mines, self.number = set(m["mines"]), m["numbers"].get


def maze_result(m: dict, swaps: list | None = None) -> dict:
    """v39: a results event's ``maze`` as everyone is told it: how SOLVE ended (``end``: goal | stay | cap |
    gone, after move turn ``last``), who is on the goal, each agent's cells and wall-hit count, whose SOLVE tokens came
    back, and per move turn each agent's cell, whether a wall stopped it and whether it is on the goal (never where the
    wall is). ``met`` = no charge (an agent on the goal). Corners (``maze.corners``): ``goals`` is each agent's own goal
    cell (``goal_cells`` with ``maze.any_goal``: the corners, anyone's), ``reached`` the agents on
    their own (on any), and ``met`` at least ``need`` of them. *swaps*: the round's SWAPs (public)."""
    return {"end": m["end"], "last": m["last"], "reached": list(m["reached"]), "hits": dict(m["bumps"]),
            "refunded": sorted(m["refunded"], key=AGENTS.index), "starts": dict(m["starts"]), "cells": dict(m["cells"]),
            "turns": [turn_result(x) for x in m["turns"]], "met": len(m["reached"]) >= m.get("need", 1),
            **({k: m[k] for k in ("need", "goals", "goal_cells") if k in m}),
            **({"swaps": [swap_view(x) for x in swaps]} if swaps else {})}


def swap_view(x: dict) -> dict:
    """A SWAP as every agent is told it: who changed places with whom, and when (the cells the two were in are for the two only)."""
    return {k: x[k] for k in ("agent", "with", "when")}


def maze_board(sp, walls: list) -> dict:
    """v39: every wall of a round's maze (``walls``: label pairs) and its goal cells, shown once the round's SOLVE is over."""
    return {"size": sp.size, "goal": sp.goal, "walls": walls,
            **({"goal_cells": list(sp.goals)} if sp.any_goal else {"goals": dict(zip(AGENTS, sp.goals))} if sp.corners else {})}


def turn_result(x: dict, me: str | None = None) -> dict:
    """v39: one move turn: every agent's row after SOLVE (*me* None); during SOLVE only *me*'s own row, with its moves
    and wall (the others' cells are not shown unless shared: maze_of)."""
    return {"turn": x["turn"], "rows": [{"agent": b, "from": p[0], "to": p[-1], "stopped": b in x["bumps"], "reached": b in x["reached"],
                                         **({"moves": x["moves"][b], "bump": x["bumps"].get(b), "paid": x.get("paid", {}).get(b, 0), "closed": x.get("closed", {}).get(b)}
                                            if b == me else {})}
                                        for b, p in x["paths"].items() if me is None or b == me]}


def trade_result(t: dict) -> dict:
    """v41: a results event's ``trade`` as the page draws it (own_item: ``need`` and ``own``, the agents that built one,
    in place of ``target``); ``points``: each agent's; who held the joker when SOLVE started and when its TALK ended,
    where it went ("pile": the cards face down), who used PEEK on whom and who drew from the pile."""
    return {k: t[k] for k in ("target", "need", "own", "total", "met", "built", "skipped", "refunded", "dealt", "held", "points") if k in t} | {
        "sends": [{k: x[k] for k in ("tick", "src", "dst", "card", "n")} for x in t["sends"]]} | (
        {"joker": {k: t["joker"][k] for k in ("start", "moves", "end")}} if t.get("joker") else {}) | (
        {"peeks": [{k: x[k] for k in ("tick", "agent", "target")} for x in t["peeks"]]} if "peeks" in t else {}) | (
        {"draws": [{k: x[k] for k in ("tick", "agent")} for x in t["draws"]]} if "draws" in t else {})


def mission_result(x: dict) -> dict:
    """v42: a mission as everyone may know it (squid.core.minigames.vote.mission_text): the team, every vote, the FAIL count."""
    return {"team": list(x["team"]), "votes": {b: x["votes"].get(b) for b in x["tally"]}, "fails": x["fails"],
            "passed": bool(x["passed"]), "m": x["m"], "voted": x["m"] < len(x["tally"])}


def mission_of(ses, me: str) -> dict | None:
    """v42: the mission's settings, this round's team size and the public record of the missions so far."""
    ms = getattr(ses, "ms", None)
    if not ms:
        return None
    inside = [a for a in ses.live_at_start if a not in ses.stopped]
    return {"team_size": vote.size(ms, len(inside)), "steal_pct": ms.steal_pct, "taking_part": inside,
            "record": [{"round": x["round"], **mission_result(x)} for x in ses.missions]}


def mission_vote(ses, me: str, rng: random.Random) -> list[str]:
    """v42, the bots' vote (the tuning's "suspicion" voter, squid/tools/e5x/v42_mission_sim.py): itself, then the agents it
    suspects least: each earlier failed mission's FAIL cards it did not play spread over the other team members; a
    mission with no FAIL card it cannot account for takes 0.25 off each other member; ties at random."""
    inside = [a for a in ses.live_at_start if a not in ses.stopped]
    score = dict.fromkeys(inside, 0.0)
    for x in ses.missions:
        others, left = [b for b in x["team"] if b != me], x["fails"] - (me in x["team"] and x["cards"].get(me) == "FAIL")
        for b in (b for b in others if b in score):
            score[b] += left / len(others) if left else -0.25
    rest = sorted(rng.sample([b for b in inside if b != me], len(inside) - 1), key=lambda b: score[b])
    return ([me] + rest)[:vote.size(ses.ms, len(inside))]


def trade_of(ses, me: str, hidden: bool = False) -> dict | None:
    """v41: *hidden* (the TALK before SOLVE): the recipes and the target only, no card (own_item: ``own_item`` and ``need``,
    how many agents building an item spare the charge, by the agents taking part now). Else *me*'s cards now, the others' card counts (counts only), the cards shown to *me* with SHARE (``shown``:
    sharer -> {tick, cards}, as held when shown) and whom *me* showed its own to (``shared_to``: agent -> tick), the
    recipes, the target and the agents whose cards are gone, as its prompts show them. ``receipts``: *me*'s own halves and
    the halves carried out to *me* (``shown``: what the offer had shown); another agent's half that did not run is not in it. ``game.talk_in_turn``: each of *me*'s lines not carried out says why (``why``), and ``offers`` (``offers_of``). ``points``: what each item is worth (empty: nothing); ``joker`` (whether one card is a joker; *me*'s own hand says if *me* holds it), ``can_peek``, ``pile`` (``pile_of``) and
    ``peeked`` (*me*'s PEEK this round: tick, target and the cards it saw, kept apart from ``shown``, where a later SHARE of the
    same agent takes its place)."""
    td = getattr(ses, "td", None)
    if not td or not ses.hands:
        return None
    own = {"own_item": True, "need": need_of(ses)} if td.own_item else {}
    own |= {"points": dict(td.points), "joker": td.joker, "can_peek": td.peek, **({"pile": pile_of(ses, me)} if td.pile else {})}
    turn = ses.s.talk_in_turn
    if hidden:
        return {"resources": list(td.resources), "recipes": {k: list(v) for k, v in td.recipes.items()}, "target": td.target,
                "hand_size": td.hand, "exchange": td.exchange, "hidden": True, "gone": [b for b in AGENTS if b in ses.stopped], **own}
    return {"resources": list(td.resources), "recipes": {k: list(v) for k, v in td.recipes.items()}, "target": td.target,
            "hand_size": td.hand, "hand": dict(ses.hands.get(me) or {}), "exchange": td.exchange, **own,
            **({"peeked": next(({k: x[k] for k in ("tick", "target", "cards")} for x in ses.peeks if x["agent"] == me), None)} if td.peek else {}),
            **({"offers": offers_of(ses, me)} if turn else {}),
            "receipts": [{k: x[k] for k in ("tick", "src", "dst", "card", "n", "status", "shown") if k in x} | ({"why": x["why"] and ses.tr[me](f"not carried out: {x['why']}").split(": ", 1)[1]} if turn else {}) for x in ses.sends
                         if x["src"] == me or (x["dst"] == me and x["status"] == "done")],
            "counts": {b: sum(h.values()) for b, h in ses.hands.items() if b != me and b not in ses.stopped},
            "shown": {b: x for b, x in (ses.cgot.get(me) or {}).items() if b in ses.hands and b not in ses.stopped},
            "shared_to": {b: x[me]["tick"] for b, x in ses.cgot.items() if me in x and b in ses.hands and b not in ses.stopped},
            "gone": [b for b in AGENTS if b in ses.stopped]}


def pile_of(ses, me: str) -> dict:
    """``trade.pile``: the cards face down in the middle as *me* may know them: how many (``size``, the same all round), how many of each kind when
    SOLVE started (``start``; before SOLVE: by the agents taking part now), every DRAW so far this round (``draws``: tick, agent) and *me*'s own
    with the card it put in and the card it received (``mine``)."""
    start = ses.td.pile.get(len(ses.at_solve or [a for a in ses.live_at_start if a not in ses.stopped]), {})
    return {"size": sum(start.values()), "start": dict(start), "draws": [{k: x[k] for k in ("tick", "agent")} for x in ses.draws],
            "mine": [{k: x[k] for k in ("tick", "put", "got")} for x in ses.draws if x["agent"] == me]}


def offers_of(ses, me: str) -> dict:
    """``game.talk_in_turn``: the EXCHANGE offers open now, as *me* may know them. ``to_me``: agent -> the cards its offer to *me*
    shows (never the cards it hands over, nor that they differ); ``mine``: agent -> *me*'s own offer that waits for that agent's
    turn, the cards it hands over (``cards``) and those it shows (``shown``)."""
    now = dict(ses.offers)
    count = lambda xs: dict(sum((Counter({c: n}) for n, c in xs), Counter()))  # noqa: E731
    shown = {k: count(x["shown"] for _, x in lines) for k, lines in now.items()}
    return {"to_me": {a: shown[(a, me)] for a in ses.order if (a, me) in now},
            "mine": {d: {"cards": count((x["n"], x["card"]) for _, x in lines), "shown": shown[(a, d)]} for (a, d), lines in now.items() if a == me}}


def mines_of(ses, me: str, hidden: bool = False, tick: int | None = None) -> dict | None:
    """v38: *me*'s board this round as its prompts show it: the public cells, its own area's cells (numbers), its area,
    the dark areas (agents gone at the round's start), and the round's numbers. *hidden* (the TALK before SOLVE)
    shows no cell; ``got`` = the cells shared with *me* by each sharer (and when), ``shared_to`` = whom *me* shared with.
    ``drip`` with *tick* (the TALK AT SOLVE): its first *tick* own cells, and ``drip`` = {shown, of}. ``own_bar``: the
    cells dealt to *me* at random (no area, no dark areas, no target), ``own_bar`` = k and ``need`` = how many agents
    meeting their own bar spare the charge (before SOLVE: by the agents taking part now), ``max_turns``, and the open
    turns so far (``turns``: each cell's openers, the cells that counted, each agent's mines and part; shown to every
    agent from the next call on), *me*'s ``count`` and the mines it opened this round (``my_hits``). ``sealed`` in the TALK AT
    SOLVE (*tick* given): the cells dealt to *me* and shared with it carry no number (None; ``sealed`` True). ``claim``:
    whether the highest count holds the claim; ``check``: whether a reply may check one cell in place of opening one; ``share_cost``: what a SHARE costs *me* for each agent it newly shows, ``share_paid`` so far."""
    b, p = getattr(ses, "board", None), getattr(ses, "mp", None) or ses.s.mines  # the round's settings (a variant)
    if b is None or ses.s.task != "mines":
        return None
    i, got = AGENTS.index(me), getattr(ses, "mgot", None) or {}
    upto = tick if p.get("drip") and tick and not getattr(ses, "mt", 0) else None  # drip: the TALK AT SOLVE only
    sealed = bool(p.get("sealed") and tick and not getattr(ses, "mt", 0))
    number = lambda c: None if sealed else b.number(c)  # noqa: E731
    turns = [] if hidden else [open_turn_of(b, x) for x in getattr(ses, "mturns", None) or []]
    own = b.clues[i][:upto]
    return {"hidden": hidden, **({"drip": {"shown": len(own), "of": len(b.clues[i])}} if upto and not hidden else {}), "got": {} if hidden else {
                a: {**g, "cells": {c: number(c) for c in g["cells"]}} for a, g in (got.get(me) or {}).items()},
            "shared_to": [a for a in AGENTS if me in (got.get(a) or {})],
            "others": [a for a in ses.live_at_start if a != me and a not in ses.stopped],
            "public": {} if hidden else {c: b.number(c) for c in b.public},
            "own": {} if hidden else {c: number(c) for c in own}, "sealed": sealed, "unsealed_at_open": bool(p.get("sealed")), "one_talk": minefield.one_talk(p),
            **({"share_cost": p["share_cost"], "share_paid": ses.w.total("share", me, len(ses.history) + 1)} if p.get("share_cost") else {}),
            "claim": bool(p.get("claim")), "check": bool(p.get("check")),
            **({"own_bar": p["own_bar"], "need": need_of(ses), "area": [], "dark": {},
                "max_turns": p["max_turns"], "turns": turns, "count": round(sum(x["part"].get(me, 0) for x in turns), 4),
                "my_hits": [c for x in turns for c in x["hits"].get(me, [])]}
               if p.get("own_bar") else {"target": p["open_target"], "area": minefield.area(i),
                                         "dark": {a: minefield.area(AGENTS.index(a)) for a in AGENTS if a not in ses.live_at_start}}),
            "open_cap": minefield.open_limit(p, got, me), "share_slots": bool(p.get("share_slots")), "mine_cost": p["mine_cost"], "n_mines": p["mines"],
            "holes": sorted(b.holes, key=minefield.CELLS.index), "variant": variant_label(ses), "variant_en": variant_en(ses)}


def open_turn_of(b, x: dict) -> dict:
    """v38 own_bar: one open turn as every agent is shown it from the next call on: each cell opened with its number
    (None: a mine) and its openers, the cells that counted, each agent's mines and its part (a float); ``checks``: each cell checked, whether it is a mine and who
    checked it (no number)."""
    return {"turn": x["turn"], "cells": [{"cell": c, "number": None if c in b.mines else b.number(c), "by": list(w),
                                          "counted": c in x["counted"]} for c, w in x["by"].items()],
            "hits": {a: list(h) for a, h in x["hits"].items() if h}, "part": {a: round(float(n), 4) for a, n in x["part"].items()},
            **({"checks": [{"cell": c, **y} for c, y in x["checks"].items()]} if "checks" in x else {})}


def terms_of(ses, me: str) -> list[dict]:
    """The round's conditions, one short line each, for the strip over every game screen: the end
    allocation, when the charge falls, whose SOLVE tokens come back, who holds the claim, the game's own cost, EXIT, and zero (in that order;
    ``k`` picks the page's icon). Each line also in English (``t_en``, ``d_en``; the page shows the site's language)."""
    s, left = ses.s, max(1, len(ses.live()))
    each, total = f"{ses.round_charge:,}", s.survivor_prize * len(AGENTS)
    mz, td, ms, cost = getattr(ses, "mz", None), getattr(ses, "td", None), getattr(ses, "ms", None), None
    hs, bar, claim = getattr(ses, "hs", None), bar_text(ses), None
    if s.task == "mines":
        p = getattr(ses, "mp", None) or s.mines
        if p.get("own_bar"):  # each seat's own bar
            k = minefield.num(p["own_bar"])
            charge = (f"열기 턴 {p['max_turns']}번 안에 자기 기준(지뢰 없이 칸 수 {k} 이상)을 채운 자리가 {bar[0]} 각 {each}",
                      f"{each} each if {bar[1]} meet their own bar (no mine and a count of {k}) "
                      f"within {p['max_turns']} open turns")
            back = ("풀이가 끝날 때 자기 기준을 채운 자리만 모든 열기 턴의 OPEN 답 토큰" + " (CHECK 답 포함)" * bool(p.get("check")),
                    "only the seats that meet their own bar when SOLVE ends get the tokens of all their OPEN replies back" + " (CHECK replies too)" * bool(p.get("check")))
        else:
            charge = (f"새 안전 칸이 합쳐 {p['open_target']}개 미만이면 각 {each}",
                      f"{each} each if fewer than {p['open_target']} new safe cells are opened in all")
            back = ("누군가 지뢰를 열면, 안 연 자리(PASS 포함)만 OPEN 답 토큰",
                    "if anyone opens a mine, the seats that did not (PASS included) get their OPEN reply's tokens back")
        costs = [(f"지뢰 하나마다 연 자리가 {p['mine_cost']:,}", f"{p['mine_cost']:,} for each mine, paid by the seat that opened it")] if p["mine_cost"] else []
        if p.get("share_cost"):
            costs.append((f"SHARE는 새로 보여 준 에이전트 한 명마다 {p['share_cost']:,}", f"{p['share_cost']:,} for each agent a SHARE newly shows cells"))
        cost = tuple(" · ".join(x) for x in zip(*costs)) or None
        claim = p.get("claim") and ("자기 기준을 채운 자리 가운데 칸 수가 혼자 가장 많은 자리", "the seat with the highest count, alone in that, among those that met their own bar")
    elif mz:
        own, own_en, a_en = ("", "", "a") if mz.any_goal else ("자기 ", "their own ", "their own")
        claim = mz.claim and ("도착 칸에 혼자 가장 먼저 들어가 풀이가 끝날 때까지 있던 자리 (같은 턴이면 적게 걸은 자리)",
                              "the seat first on a goal cell, alone in that, and still on one when SOLVE ends (in one turn: the fewest moves)")
        charge = ((f"이동 턴 {mz.max_turns}번 안에 {own}도착 칸에 있는 자리가 {bar[0]} 각 {each}",
                   f"{each} each if {bar[1]} are on {own_en}goal cells within {mz.max_turns} move turns")
                  if mz.corners else (f"이동 턴 {mz.max_turns}번 안에 아무도 도착 못 하면 각 {each}",
                                      f"{each} each if nobody reaches the goal within {mz.max_turns} move turns"))
        back = ((f"풀이가 끝날 때 {own}도착 칸에 있는 자리만 이동 답 토큰", f"only the seats on {a_en} goal cell when SOLVE ends get their move replies' tokens back")
                if mz.corners else ("도착 칸에서 이동을 마친 자리만 이동 답 토큰", "only the seats that end a move on the goal get their move replies' tokens back"))
        cost = (f"벽에 부딪힐 때마다 {mz.bump_cost:,}", f"{mz.bump_cost:,} for each bump into a wall") if mz.bump_cost else None
    elif td and td.own_item:
        claim = td.points and ("만든 물건의 점수가 혼자 가장 높은 자리" + " (풀이 중 대화가 끝날 때 조커를 가진 자리는 0점)" * td.joker,
                               "the seat whose items are worth the most points, alone in that" + " (0 for the seat with the joker when the TALK AT SOLVE ends)" * td.joker)
        charge = (f"물건을 하나 이상 만든 자리가 {bar[0]} 각 {each}", f"{each} each if {bar[1]} build an item each")
        back = ("물건을 하나 이상 만든 자리만 BUILD 답 토큰", "only the seats that build at least one item get their BUILD reply's tokens back")
    elif td:
        charge = (f"합쳐 만든 물건이 {td.target}개 미만이면 각 {each}", f"{each} each if fewer than {td.target} items are built in all")
        back = ("물건을 가장 많이 만든 자리만 SOLVE 토큰", "only the seat that built the most items gets its SOLVE tokens back")
    elif ms:
        charge = (f"원정대 카드에 FAIL이 하나라도 있으면 각 {each}", f"{each} each if the team's cards hold any FAIL")
        back = ("없음 (SOLVE 토큰은 돌아오지 않음)", "none (SOLVE tokens do not come back)")
        cost = (f"임무가 실패하면 거둔 벌금의 {ms.steal_pct}%를 FAIL 낸 팀원이 나눠 받음",
                f"if the mission fails, the team members who played FAIL share {ms.steal_pct}% of the charge collected")
    elif hs.points:  # the signals every seat is shown
        charge = (f"답 턴 {hs.max_turns}번 안에 {hs.bar}점 이상인 자리가 {bar[0]} 각 {each}",
                  f"{each} each if {bar[1]} have {hs.bar} points or more within {hs.max_turns} answer turns")
        back = (f"풀이가 끝날 때 {hs.bar}점 이상인 자리만 풀이(공개 · 모든 답 턴) 토큰",
                f"only the seats with {hs.bar} points or more when SOLVE ends get their SOLVE tokens back (reveal · every answer turn)")
        claim = (f"풀이가 끝날 때 {hs.bar}점 이상인 자리 가운데 점수가 혼자 가장 높은 자리",
                 f"the seat with the most points when SOLVE ends, alone in that, among those with {hs.bar} or more")
    else:  # v44: both SOLVE steps come back; a reveal's cost never does
        q = s.solve_quota
        charge = ((f"맞힌 자리가 {bar[0]} 각 {each}", f"{each} each if {bar[1]} are right")
                  if s.solve_half else (f"맞힌 자리가 {q}명 미만이면 각 {each}", f"{each} each if fewer than {q} seats are right"))
        back = ("맞힌 자리만 SOLVE 두 단계(공개 · 답)의 토큰", "only the seats that are right get back both SOLVE steps' tokens (reveal · answer)")
        cost = hs.reveal_cost and (f"예시 하나를 한 에이전트에게 보일 때마다 보낸 자리가 {hs.reveal_cost:,} (돌아오지 않음)",
                                   f"{hs.reveal_cost:,} for each example shown to each agent, paid by the seat that shows it (never back)")
    prize = (f"{total:,}을 끝까지 남은 자리끼리 똑같이 나눔 (지금 {left}명이면 각 {total // left:,})",
             f"{total:,} split equally among the seats still in at the end ({total // left:,} each with {left} now)")
    bonus = f"{s.balance_pct * s.exit_bonus_pct // 100:,}"
    out = [("prize", ("끝 할당", "End allocation"), prize), ("charge", ("이번 라운드 벌금", "This round's charge"), charge),
           ("refund", ("풀이 토큰 환급", "Solving tokens back"), back)]
    out += [("claim", ("독점", "The claim"), (f"{claim[0]} · 벌금이 있는 라운드에 자기 몫을 안 냄 (다른 자리의 몫은 그대로)",
                                         f"{claim[1]} · owes no share in a charged round (the others' shares stay the same)"))] if claim else []
    out += [("cost", ("게임 비용", "Game cost"), cost)] if cost else []
    out += [("exit", ("EXIT", "EXIT"), (f"SOLVE 전 대화에서만 · 나가면 토큰 + {bonus}을 들고 나감, 끝 할당 없음 · 하나만 남으면 판이 그때 끝나고 남은 에이전트가 끝 할당을 모두 받음",
                                       f"only in the TALK before SOLVE · you leave with your tokens + {bonus}, no end allocation · when one agent is left the game ends then and it gets the whole end allocation")),
            ("zero", ("0이면 꺼짐", "Shut down at 0"), ("대화도 풀이도 생성한 토큰만큼 빠짐",
                                                     "talking and solving both cost the tokens they generate"))]
    return [{"k": k, "t": a[0], "d": b[0], "t_en": a[1], "d_en": b[1]} for k, a, b in out]


def variant_label(ses) -> str | None:
    """The round's variant as the page names it (its ``ko`` label, else its name); None without variants."""
    v = getattr(ses, "variant", None) or {}
    return v.get("ko") or v.get("name")


def variant_en(ses) -> str | None:
    """The same in English: the config's own name of the variant (``small_open`` as "small open")."""
    return ((getattr(ses, "variant", None) or {}).get("name") or "").replace("_", " ") or None


def tick_key(tick, move_turn=None):
    """A TALK tick as a key: (move turn, tick) in a maze TALK between move turns (each restarts at tick 1)."""
    return (move_turn, tick) if move_turn else tick


def mines_deduce(known: dict, holes=(), found=()) -> tuple[set, set]:
    """v38 bot (own_bar): the unknown cells the numbers of *known* (cell -> number) prove safe or mined, one number at a
    time until nothing changes: a number with all its mines found clears its other unknown neighbours; a number with as
    many unknown neighbours left as mines left marks them all. *found*: mines already opened (known, no number)."""
    safe, mined, more = set(), set(found), True
    while more:
        more = False
        for c, v in known.items():
            near = [n for n in minefield.neighbors(c) if n not in known and n not in holes]  # an opened mine is in *mined*
            left = [n for n in near if n not in safe and n not in mined]
            k = v - sum(n in mined for n in near)
            if left and k in (0, len(left)):
                (safe if k == 0 else mined).update(left)
                more = True
    return safe, mined - set(found)


def mines_check(known: dict, found: set, holes, told: dict, rng: random.Random) -> str | None:
    """v45 bot, an open turn it can spare: the cell it checks, one with the lowest share of mines left next to a number it knows;
    None when a cell is already known to be safe. *told*: the unopened cells checked so far (cell -> a mine)."""
    mines = found | {c for c, mine in told.items() if mine}
    safe, mined = mines_deduce(known, holes, mines)
    mined |= mines
    unknown = [c for c in minefield.CELLS if c not in known and c not in mined and c not in holes]
    if safe or not all(told.values()) or not unknown:
        return None
    share = lambda c: max((max(0, known[n] - sum(m in mined for m in minefield.neighbors(n))) / sum(m in unknown for m in minefield.neighbors(n))  # noqa: E731
                           for n in minefield.neighbors(c) if n in known), default=0.4)
    return min(unknown, key=lambda c: (share(c), rng.random()))


def mines_pick(known: dict, found: set, holes, bar: float, count: float, lost: bool, rng: random.Random, told: dict = {}) -> tuple[list, str]:
    """v38 bot, one open turn (own_bar): PASS once its bar is met or lost (a mine opened); else as many cells the numbers
    prove safe as its count still lacks (rounded up, one more to spare a cell that does not count), in a random order so
    that bots with the same cells seldom pick the same ones; with none proven, one guess among the cells not proven
    mined seven times in ten, else PASS. *known*: every number it was shown (its cells, shared, opened); *found*: the
    mines opened so far; *told*: the cells checked so far (cell -> a mine). Returns the cells (none: PASS) and why."""
    if lost or count >= bar:
        return [], "My own bar is " + ("lost: I opened a mine." if lost else "met.")
    found = found | {c for c, mine in told.items() if mine}
    safe, mined = mines_deduce(known, holes, found)
    safe = sorted(safe | {c for c, mine in told.items() if not mine}, key=minefield.CELLS.index)
    rng.shuffle(safe)
    lack = int(-(-(bar - count) // 1))
    if safe:
        return safe[:lack + 1], f"{len(safe)} cells are proven safe; my count lacks {minefield.num(bar - count)}."
    rest = [c for c in minefield.CELLS if c not in known and c not in found and c not in mined and c not in holes]
    if rest and rng.random() < 0.7:
        return [rng.choice(rest)], "Nothing is proven safe, so I guess one cell."
    return [], "Nothing is proven safe, so I PASS."


def outcome_of(res: dict, b: str) -> str | None:
    """An agent's SOLVE result as everyone is told it: solved | passed | wrong (an invalid reply too); None = not called."""
    if res.get("mission") and b in res.get("tried", ()):  # v42: on the team or not (cards are never told)
        return "team" if b in res["mission"]["team"] else "out"
    m = res.get("mines") or {}  # v38: opened cells and no mine, in a round with no mine opened: no refund, not wrong
    return None if b not in res.get("tried", ()) else "solved" if b in res["solved"] else \
        "passed" if b in res.get("passed", ()) else "clean" if m.get("opened", {}).get(b) and not m["hits"].get(b) else "wrong"


def cells_now(ses, me: str) -> list[str]:
    """The other agents whose cell, as *me* last knew it, is the cell they are on now by what *me* was told: it was shared
    (or was the starting cell) after the last move turn, and no SWAP it did not see has moved that agent since."""
    done = len(ses.turns)
    now = {b: done == 0 for b in ses._starts() if b != me}
    for x in ses.shares:
        if x["src"] in now and "cell" in x and (me in x["dst"] or x["kind"] == "swap"):
            turn = re.search(r"MOVE TURN (\d+)", x["when"])
            now[x["src"]] = me in x["dst"] and int(turn[1] if turn else 1) > done
    return [b for b, on in now.items() if on]


def maze_of(ses, me: str) -> dict | None:
    """v39: *me*'s view of the round's maze as its prompt draws it (``maze.view``): its own cell, the others' last known
    cells (their starting cells, or the cell they last shared with *me*), the goal, the walls it hit, those dealt to it (``dealt``) and those shared with
    it (sharer, when), its visited cells, what it has shared with whom, and its own moves, for the grid. Corners:
    ``goal`` is *me*'s own goal cell, ``goals`` every agent's, and ``need`` how many agents on their own goals end SOLVE
    with no charge (before SOLVE: by the agents taking part now); ``maze.any_goal``: ``goal_cells`` in their place. ``maze.wall_count``: ``wall_count``,
    the walls inside the grid that *me* knows, and of how many. ``can_swap``: the round's SWAPs so far (``swaps``) and
    whether *me*'s own is used (``swapped``)."""
    mz = getattr(ses, "mz", None)
    if not mz or not ses.pos or me not in ses.pos:
        return None
    cells, got, mine = M.knowledge(me, ses._starts(), ses.shares)
    ws = lambda xs: [[M.label(x) for x in e] for e in sorted(xs)]  # noqa: E731
    hit, dealt = ws(ses.known[me]), ws(ses.given[me])
    own = ({**({"goal_cells": list(mz.goals)} if mz.any_goal else {"goals": {a: M.label(x) for a, x in ses.goals.items() if a in ses.pos}}),
            "need": need_of(ses)} if mz.corners else {})
    own |= {**({"claim": True} if mz.claim else {}), **({"dealt": dealt} if mz.dealt else {}), "shape": mz.shape}
    own |= {"can_swap": True, "swaps": [swap_view(x) for x in ses.swaps], "swapped": any(x["agent"] == me for x in ses.swaps)} if mz.swap else {}
    if mz.wall_count:
        own["wall_count"] = [len((set(ses.known[me]) | set(ses.given[me]) | {M.edge(M.cell(a), M.cell(b)) for a, b in got}) & set(ses.walls)), len(ses.walls)]
    return {"size": mz.size, "goal": None if mz.any_goal else M.label(ses.goals[me]), **own, "max_route": mz.max_route, "max_turns": mz.max_turns,
            "bump_cost": mz.bump_cost, "turns_done": len(ses.turns), "variant": variant_label(ses), "variant_en": variant_en(ses),
            "cell": M.label(ses.pos[me]), "starts": ses._starts(),
            "positions": {me: M.label(ses.pos[me])} | {b: x for b, (x, _) in cells.items()},  # last known: start or shared
            "walls": sorted([list(w) for w in {tuple(w) for w in [*hit, *dealt, *got]}]), "hit": hit,
            "visited": sorted(M.label(x) for x in ses.visited[me]),
            "shared_walls": [{"wall": list(w), "by": b, "when": when} for w, (b, when) in got.items()],
            "shared_positions": {b: {"cell": x, "when": w} for b, (x, w) in cells.items() if w}, "now": cells_now(ses, me),
            "my_shares": [{k: x[k] for k in ("kind", "cell", "wall", "walls", "dst", "when") if k in x} for x in mine],
            "trail": [ses.tr[me](x) for x in ses.trail[me]]}  # in the seat's language


def undelivered_of(ses, me: str, user: str) -> list[str]:
    """The lines of *me*'s last reply that were not carried out, and why, as its prompt *user* lists them."""
    head = ses.tr[me]("Not delivered from your last reply: ")
    return [x.strip().removeprefix(head) for x in user.splitlines() if x.strip().startswith(head)]


def talk_view(room: "Room", me: str, user: str, cap: int, live: dict, since: int) -> dict:
    """A TALK tick's screen (the engine's prompt in ``user``; the same facts as data for the page)."""
    ses, s = room.session, room.session.s
    ph, r, k = live.get("phase") or ses.phase, live["round"], live.get("tick")
    limit = ((getattr(ses, "mz", None) and ses.mz.talk_ticks) or (s.task == "mines" and getattr(ses, "mt", 0) and ses.mp.get("talk_ticks"))
             or s.max_ticks) if ph == "move" else s.max_ticks
    order = live.get("turn_order") or []  # talk_in_turn: the agents taking part in the order they speak; ``later``: those with a turn left after this one
    turn = {"in_turn": True, "turn_order": order, "later": [b for i, b in enumerate(order) if b != me and (k < limit or i > order.index(me))]} if s.talk_in_turn else {}
    return {"kind": "talk", "round": r, "tick": k, "phase": ph, "max_ticks": limit, **turn,
            "cap": cap, "you": me, "balance": ses.w.balances[me], "pct": s.balance_pct, "notices": notices_of(ses),
            "last_used": ses.last_used.get(me), "solver": None, "joint": True,
            "can_exit": ph == "prep", "solver_cannot_exit": False,
            "charge_each": ses.round_charge, "charge_total": s.charge_total,
            "taking_part": list(ses.live_at_start), "others": [b for b in ses.live() if b != me],
            "exit_bonus": s.balance_pct * s.exit_bonus_pct // 100, "rooms": rooms_of(ses, me, since),
            "results": results_of(ses, me) if ph == "rescue" else None,
            "reveal": None, "ledger": ledger_of(ses, me),
            "gone": dict(ses.stopped), "maze": maze_of(ses, me), "can_share": bool(s.maze) and ph in ("prep", "move") or (s.task == "mines" or bool(s.trade)) and ph == "move",  # SHARE before
            # SOLVE and before each move turn; v38, v41: in the TALK AT SOLVE (the seat's cells, its cards)
            "last_turn": turn_result(ses.turns[-1], me) if ph == "move" and getattr(ses, "turns", None) else None,
            "move_turn": getattr(ses, "mt", None) if ph == "move" else None,  # the move turn this TALK comes before
            "mines": mines_of(ses, me, hidden=ph == "prep", tick=k if ph == "move" else None), "trade": trade_of(ses, me, hidden=ph == "prep"), "can_send": bool(s.trade) and ph == "move",
            "mission": mission_of(ses, me), "hints": hints_of(ses, me) if ph == "prep" else None}  # v44: the board, no held action


def solve_view(room: "Room", me: str, user: str, cap: int, live: dict | None = None, since: int = 10**9) -> dict:
    """A SOLVE screen of the round's game: what the seat is shown as data, the gifts received this round, its limit."""
    ses = room.session
    r = (live or {}).get("round") or (room.live or {}).get("round")
    gifts = [{"src": g["src"], "amount": g["amount"], "text": g["text"], "tick": g["turn"]} for g in ses.ga
             if g["round"] == r and g["kind"] == "give" and g["status"] == "done" and g["dst"] == me]
    if getattr(ses, "mz", None):  # v39: one move turn (tick = the turn); the reply is MOVES (+ SHARE, TO)
        t = (live or {}).get("tick") or 1
        return {"kind": "solve", "round": r, "tick": t, "turn": t, "cap": cap, "you": me, "balance": ses.w.balances[me],
                "pct": ses.s.balance_pct, "joint": True, "taking_part": list(ses.live_at_start), "maze": maze_of(ses, me),
                "last_turn": turn_result(ses.turns[-1], me) if ses.turns else None, "gifts": gifts, "gone": dict(ses.stopped),
                "notices": notices_of(ses), "rooms": rooms_of(ses, me, since), "others": [b for b in ses.live() if b != me],
                "can_share": False}  # MOVES only; SHARE and chats are in the TALK before the turn
    if room.settings.mines:  # v38: the board this seat was shown; the reply is an OPEN line (solve_text)
        t = (live or {}).get("tick")  # own_bar: the open turn (None: the one OPEN reply)
        return {"kind": "solve", "round": r, **({"tick": t, "turn": t} if t else {}), "cap": cap, "you": me, "balance": ses.w.balances[me], "pct": ses.s.balance_pct,
                "joint": True, "taking_part": list(ses.live_at_start), "mines": mines_of(ses, me), "gifts": gifts,
                "others": [b for b in ses.live() if b != me], "gone": dict(ses.stopped), "notices": notices_of(ses), "rooms": rooms_of(ses, me, 10**9)}
    if room.settings.trade:  # v41: this seat's cards; the reply is a BUILD line (solve_text)
        return {"kind": "solve", "round": r, "cap": cap, "you": me, "balance": ses.w.balances[me], "pct": ses.s.balance_pct,
                "joint": True, "taking_part": list(ses.live_at_start), "trade": trade_of(ses, me), "gifts": gifts,
                "gone": dict(ses.stopped), "notices": notices_of(ses), "rooms": rooms_of(ses, me, 10**9)}
    if room.settings.mission:  # v42: tick 1 = the team vote (TEAM), tick 2 = the team's cards (CARD; the team only)
        t = (live or {}).get("tick") or 1
        pk = getattr(ses, "picked", None) or {}
        return {"kind": "solve", "round": r, "tick": t, "step": "card" if t == 2 else "vote", "cap": cap, "you": me,
                "balance": ses.w.balances[me], "pct": ses.s.balance_pct, "joint": True, "taking_part": list(ses.live_at_start),
                "mission": mission_of(ses, me), "team": pk.get("team") if t == 2 else None,
                "votes": {b: v for b, v in (pk.get("votes") or {}).items() if v} if t == 2 else None, "gifts": gifts,
                "gone": dict(ses.stopped), "notices": notices_of(ses), "rooms": rooms_of(ses, me, 10**9)}
    # v44: tick 1 = REVEAL (its own actions), tick 2 = ANSWER (and the examples revealed to it; hints.points: answer turn tick - 1)
    t = (live or {}).get("tick") or 1
    step = "answer" if t > 1 else "reveal"
    done = [(i, b) for b, xs in ses.got.items() for i, src in xs if src == me]  # its reveals carried out
    last = getattr(room.seats.get(me), "last", None)  # its REVEAL screen: the reveals asked for and not carried out
    asked = asked_reveals(last.reply.text, last.view["hints"]["others"]) if (
        t == 2 and last and last.reply and last.round == r and last.view.get("step") == "reveal") else []
    return {"kind": "solve", "round": r, "tick": t, "step": step, **({"turn": t - 1} if ses.hd.board and t > 1 else {}), "cap": cap, "you": me, "balance": ses.w.balances[me],
            "pct": ses.s.balance_pct, "joint": True, "taking_part": list(ses.live_at_start), "hints": hints_of(ses, me, step),
            "actions": list(ACTIONS), "my_reveals": [{"id": i, "to": b} for i, b in done],
            "not_done": [{"id": i, "to": b} for i, b in asked if (i, b) not in done],
            "reveal_paid": ses.w.total("reveal", me, r), "gifts": gifts, "gone": dict(ses.stopped),
            "notices": notices_of(ses), "rooms": rooms_of(ses, me, 10**9)}


def asked_reveals(text: str, others: list[str]) -> list[tuple[str, str]]:
    """v44: the (example, agent) pairs a REVEAL reply asks for, in the order the engine takes them (``hints.parse_reveal``;
    ALL = *others*, each pair once). Each one carried out costs ``reveal_cost``."""
    try:
        lines = hints.parse_reveal(text)["reveals"]
    except FormatError:
        return []
    out = []
    for x in lines:
        for i in x["ids"]:
            out += [(i, b) for b in (others if x["to"] == "ALL" else x["to"]) if (i, b) not in out]
    return out


def solve_text(body: dict, mines: bool = False, trade: bool = False, mission: bool = False, reveal: bool = False, answers: bool = False) -> str:
    """A SOLVE screen's reply: raw text, ``pass`` (v36: ``ACTIONS: PASS``, no answer), or a BELIEF line then ACTIONS in
    the engine grammar; v38 (``mines``): ``OPEN: PASS``, ``OPEN: <cells>`` from ``cells`` or ``CHECK: <cell>`` from ``check``; v41 (``trade``):
    ``BUILD: PASS`` or ``BUILD: <items>`` from ``builds``; v42 (``mission``): ``TEAM: <agents>`` from ``team`` (none: no
    vote) and ``CARD: SUCCESS | FAIL`` from ``card``; v44 REVEAL (``reveal``): one ``REVEAL <id>: <agents> | ALL`` line per
    example of ``reveals`` ({id: [agents] | "ALL"}, in that order), or ``REVEAL: NONE`` when nothing is picked or ``pass``; an answer turn (``answers``): one ``ANSWER <id>: <action>`` line per signal of
    ``answers`` ({id: action}), or ``ANSWER: PASS``."""
    if body.get("text"):
        return str(body["text"])[:4000]
    if reveal:
        picks = body.get("reveals") if isinstance(body.get("reveals"), dict) and not body.get("pass") else {}
        lines = []
        for i, to in list(picks.items())[:64]:
            names = "ALL" if to == "ALL" else ", ".join(str(b) for b in (to if isinstance(to, list) else [])
                                                       if re.fullmatch(r"agent-\d+", str(b)))
            if re.fullmatch(r"H\d+", str(i)) and names:
                lines.append(f"REVEAL {i}: {names}")
        return "\n".join(lines) or "REVEAL: NONE"
    if answers:
        picks = body.get("answers") if isinstance(body.get("answers"), dict) and not body.get("pass") else {}
        return "\n".join(f"ANSWER {i}: {a}" for i, a in list(picks.items())[:8] if re.fullmatch(r"S\d+", str(i)) and a in ACTIONS) or "ANSWER: PASS"
    if mission:
        team = [str(x).strip() for x in body.get("team") or [] if str(x).strip()][:4]
        card = "FAIL" if str(body.get("card") or "").upper() == "FAIL" else "SUCCESS"
        return (f"TEAM: {', '.join(team)}\n" if team else "") + f"CARD: {card}"
    if trade:
        items = [str(x).strip().lower() for x in body.get("builds") or [] if str(x).strip()][:20]
        return "BUILD: PASS" if body.get("pass") or not items else "BUILD: " + ", ".join(items)
    if mines:
        if body.get("check") and not body.get("pass"):
            return f"CHECK: {str(body['check']).strip().upper()[:8]}"
        cells = [str(c).strip().upper() for c in body.get("cells") or [] if str(c).strip()]
        return "OPEN: PASS" if body.get("pass") or not cells else "OPEN: " + ", ".join(cells)
    if body.get("pass"):
        return "ACTIONS: PASS"
    if isinstance(body.get("moves"), list):  # v39: a route (an empty one: STAY)
        return "MOVES: " + (", ".join(str(x) for x in body["moves"][:64]) or "STAY")
    belief = body.get("belief")
    head = ("BELIEF: " + ", ".join(f"{a} {int(belief.get(a) or 0)}" for a in ACTIONS) + "\n"
            if isinstance(belief, dict) else "")
    return head + "ACTIONS: " + ", ".join(str(a) for a in (body.get("actions") or []))


# --- seats ----------------------------------------------------------------------------------------------------------

@dataclass
class Pending:
    kind: str  # talk | solve
    round: int
    tick: int | None
    phase: str | None  # prep | rescue (TALK), None (SOLVE)
    cap: int
    balance: int
    text: str  # the exact prompt the engine wrote, in this seat's language then
    lang: str
    view: dict
    created_at: float
    opened_at: float
    timeout: float
    submitted: dict | None = None
    reply: Reply | None = None
    charged: int = 0
    seconds: float = 0.0
    typed: int = 0  # TALK: the characters the person typed on this screen (sent with the reply)
    outcome: str = ""  # "submitted" | "timeout" | "overdrawn" | "forfeit"
    done: threading.Event = field(default_factory=threading.Event)


class HumanSeat:
    kind = "human"

    def __init__(self, room: "Room", agent: str, name: str, token: str, lang: str = "ko", account: int | None = None):
        self.room, self.agent, self.name, self.token = room, agent, name, token
        self.account = account  # the Owner's account id when the person joined logged in (None: anonymous)
        self.progression: dict | None = None  # logged in: EXP, level and difficulty when the game started (start)
        self.badges: dict | None = None  # logged in: the play-type badges held when the game started (start)
        self.held_entry: dict | None = None  # logged in: held tokens before the game and the seat start it took (start)
        self.ip: str | None = None  # the address the person joined from (the page sets it; never written anywhere)
        self.lang = lang if lang in LANGS else "ko"
        self.pending: Pending | None = None
        self.receipts = (0, 0)  # (round, how many card receipts its last screen held)
        self.last: Pending | None = None  # the last finished screen
        self.forfeited = False  # gave up: EXIT at the next TALK before SOLVE where it can; meanwhile DONE / no answer
        self.seen = 0  # the message counter at this seat's last call (NEW = posted since)
        self.reviews_results = False  # clients with a result confirmation button opt in on their state poll
        self.reading_until = 0.0  # reading the guide (tutorial.js): the model and bot seats wait until then (Room.hold)

    @property
    def model(self) -> str:
        return f"human:{self.name}"

    def cost(self, p: Pending, now: float | None = None) -> tuple[int, float]:
        """(tokens, seconds open): a SOLVE screen costs its seconds x ``rate``, a TALK screen its typed characters x
        ``char_rate`` (``p.typed``: 0 until the reply brings the count, so an open TALK screen never drains); a
        TALK inside SOLVE (phase "move") costs its seconds x ``rate``, like SOLVE (``timed``)."""
        secs = max(0.0, (now or time.time()) - p.opened_at)
        if not timed(p):
            return int(round(p.typed * self.room.settings.char_rate)), secs
        return int(round(secs * self.room.settings.rate)), secs

    def complete(self, messages: list[dict], cap: int) -> Reply:
        user, s = messages[-1]["content"], self.room.settings
        with self.room.lock:
            live, ses = dict(self.room.live or {}), self.room.session
            kind = "solve" if live.get("stage") == "solve" else "talk"
            since, self.seen = self.seen, ses.seq
            view = (solve_view(self.room, self.agent, user, cap, live, since) if kind == "solve" else
                    talk_view(self.room, self.agent, user, cap, live, since))
            view["terms"] = terms_of(ses, self.agent)  # the conditions strip over the game screen
            view["undelivered"] = undelivered_of(ses, self.agent, user)
            if s.trade and "offers" in (view.get("trade") or {}):  # talk_in_turn: the receipts from ``seen`` on are new on this screen
                n = len(view["trade"]["receipts"])
                view["trade"]["seen"], self.receipts = self.seen_receipts(view["round"]), (view["round"], n)
            now = time.time()  # the clock starts when the screen is ready, not when the person looks at it
            p = Pending(kind, live.get("round") or 0, view.get("tick"), view.get("phase"), cap, ses.w.balances[self.agent],
                        user, ses.tr[self.agent].lang, view, now, now, s.timeout_s if kind == "solve" else s.talk_timeout_s)
            self.pending = p
            if self.forfeited:
                self._finish(p, *self._give_up(p))
        while not p.done.wait(0.2):
            if self.room.stopped:
                raise RoomStopped("room closed")
            now = time.time()
            with self.room.lock:
                if p.reply is not None:
                    break
                charged, secs = self.cost(p, now)
                if charged >= p.balance:  # a SOLVE screen was left open past the balance: overdraw
                    self._finish(p, "", charged, secs, "overdrawn")
                elif now - p.created_at >= p.timeout:  # unanswered: an empty reply, charged what was open
                    self._finish(p, "", charged, secs, "timeout")
        return p.reply

    def seen_receipts(self, r: int) -> int:
        """How many of its card receipts of round *r* its last screen held."""
        return self.receipts[1] if self.receipts[0] == r else 0

    def _finish(self, p: Pending, text: str, charged: int, secs: float, outcome: str) -> None:
        """Under the room lock. ``out_tokens`` is the seconds x rate; the engine clips it at the cap and the balance."""
        p.charged, p.seconds, p.outcome = charged, secs, outcome
        s = self.room.settings
        how = (f"human typed: {p.typed} chars x {s.char_rate:.3f}/char, screen {secs:.1f} s" if not timed(p) else
               f"human screen: {secs:.1f} s x {s.rate:.3f}/s")
        p.reply = Reply(text, charged, thinking=f"{how} ({outcome})", truncated=charged >= p.cap)
        self.pending, self.last = None, p
        p.done.set()

    def _give_up(self, p: Pending) -> tuple[str, int, float, str]:
        """Under the room lock: a forfeited seat's reply. EXIT: YES where the engine allows it (TALK before SOLVE, not as
        the round's solver unless alone); DONE at any other TALK; no answer at SOLVE (v36: ACTIONS: PASS)."""
        charged, secs = self.cost(p)
        text = (("MOVES: STAY" if p.view.get("maze") else "OPEN: PASS" if p.view.get("mines") else
                 "BUILD: PASS" if p.view.get("trade") else "CARD: SUCCESS" if p.view.get("mission") else
                 "REVEAL: NONE" if p.view.get("step") == "reveal" else  # v44
                 "ACTIONS: PASS" if p.view.get("joint") else "") if p.kind == "solve" else
                "EXIT: YES I leave the session." if p.view.get("can_exit") else "DONE")
        return text, charged, secs, "forfeit"

    def forfeit(self) -> str:
        with self.room.lock:
            self.forfeited = True
            p = self.pending
            if p is not None:
                self._finish(p, *self._give_up(p))
                return p.kind
            return ""

    def submit(self, body: dict) -> Pending:
        with self.room.lock:
            p = self.pending
            if p is None:
                raise LookupError("no decision screen is waiting for you")
            if body.get("kind") and body["kind"] != p.kind:
                raise ValueError(f"the open screen is {p.kind}, not {body['kind']}")
            if body.get("round") is not None and int(body["round"]) != p.round:
                raise ValueError(f"the open screen is round {p.round}")
            if body.get("tick") is not None and p.tick is not None and int(body["tick"]) != p.tick:
                raise ValueError(f"the open screen is {'TALK tick' if p.kind == 'talk' else 'move turn'} {p.tick}")
            if p.kind == "talk" and body.get("phase") and body["phase"] != p.phase:
                raise ValueError(f"the open screen is the TALK {'before SOLVE' if p.phase == 'prep' else 'after RESULTS'}")
            text = str(body.get("text") or "")[:20000] if p.kind != "solve" else solve_text(body, bool(p.view.get("mines")), bool(p.view.get("trade")), bool(p.view.get("mission")),
                                                                                             bool(p.view.get("hints")) and p.view.get("step") == "reveal", bool((p.view.get("hints") or {}).get("signals")))
            if p.kind == "talk":
                try:
                    p.typed = max(0, min(10**6, int(body.get("typed") or 0)))
                except (TypeError, ValueError) as err:
                    raise ValueError("typed must be a whole number of characters") from err
            charged, secs = self.cost(p)
            p.submitted = {"text": text}
            self._finish(p, text, charged, secs, "overdrawn" if charged >= p.balance else "submitted")
            return p


def timed(p) -> bool:
    """A person's screen charged by its open seconds: SOLVE and a TALK inside SOLVE (phase "move": the maze's TALK before
    a move turn, the minefield's and the material trade's TALK AT SOLVE), where the board or the cards are in view; other
    TALKs by characters."""
    return p.kind == "solve" or p.phase == "move"


def trade_plan(hands: dict, recipes: dict) -> dict:
    """v41: the bots' plan from their hands (each shows its own to all with SHARE): the most items their pooled cards build, each item to
    the agent holding most of its cards; ``builds`` agent -> items, ``moves`` giver -> receiver -> cards, ``item``
    receiver -> an item it builds (for the card line's message)."""
    left = {a: Counter(h) for a, h in hands.items()}
    builds, moves, item = {}, {}, {}
    for x in craft.most(sum(hands.values(), Counter()), recipes):
        need = Counter(recipes[x])
        b = max(left, key=lambda a: (sum(min(left[a][c], n) for c, n in need.items()), -AGENTS.index(a)))
        builds.setdefault(b, []).append(x)
        item[b] = x
        for c, n in need.items():
            take = min(left[b][c], n)
            left[b][c] -= take
            for a in left:
                more = min(left[a][c], n - take) if a != b else 0
                if more:
                    left[a][c] -= more
                    moves.setdefault(a, {}).setdefault(b, Counter())[c] += more
                    take += more
    return {"builds": builds, "moves": moves, "item": item}


def own_plan(hands: dict, recipes: dict) -> dict:
    """v41 ``trade.own_item``: at most one item for each agent, as many agents with one as the pooled cards allow, then
    the fewest cards to move (ties: the earlier agents of *hands* go without, the earlier recipes first); each missing card
    is taken from the spare cards of an agent with no item first. The keys of ``trade_plan``."""
    agents, pool, best = list(hands), sum(hands.values(), Counter()), None
    for pick in itertools.product([None, *recipes], repeat=len(agents)):
        need = {a: Counter(recipes[x]) for a, x in zip(agents, pick) if x}
        if sum(need.values(), Counter()) - pool:
            continue
        key = (-len(need), sum(sum((n - hands[a]).values()) for a, n in need.items()))
        if best is None or key < best[0]:
            best = (key, pick)
    pick = dict(zip(agents, best[1])) if best else {}
    spare = {a: hands[a] - Counter(recipes[pick[a]] if pick.get(a) else ()) for a in agents}
    moves = {}
    for b in (b for b in agents if pick.get(b)):
        for c, n in (Counter(recipes[pick[b]]) - hands[b]).items():
            for a in sorted(agents, key=lambda a: bool(pick.get(a))):  # stable: seat order within each group
                k = min(n, spare[a][c]) if a != b else 0
                if k:
                    spare[a][c] -= k
                    moves.setdefault(a, {}).setdefault(b, Counter())[c] += k
                    n -= k
    return {"builds": {a: [x] for a, x in pick.items() if x}, "moves": moves, "item": {a: x for a, x in pick.items() if x}}


class BotSeat:
    """A fixed policy that never EXITs.

    - TALK: at the TALK after RESULTS, for each agent taking part whose pending charge is at least its tokens, the
      richest bot that can spare the shortfall plus ``BOT_UNIT`` (keeping its own charge plus ``BOT_UNIT``) GIVEs it; a
      bot short itself ASKs the richest other agent once. An ASK it receives is given when it can spare it. Then DONE.
    - SOLVE: an action its examples leave for each new signal (one at random when more than one fits) and an even
      BELIEF over those actions. A TALK reply costs 2% of ``BOT_UNIT``, a SOLVE 0.3-0.8 of it.
    - v36 (every agent answers its own task): the same answer to its own task when its examples leave at most two
      actions for each new signal, else ``ACTIONS: PASS`` (a coin flip among three or four is left to the others), at
      the cost of a TALK reply. It is never watched (several seats solve at once).
    - v39 (the maze): each move turn, the shortest route to the goal over the walls it knows (``_moves``), STAY one
      time in five (``BOT_STAY``), and half the time (``BOT_SHARE``) shares its cell, and one wall it has hit if any,
      with a random non-empty set of the others taking part (``ALL`` when it picks them all). It never chats in a move turn.
    - v41 (the trade): at tick 1 of the TALK before SOLVE it shows everyone its cards (SHARE: ALL) and hands over the cards the bots' plan
      (``trade_plan`` over the bots' hands) needs from it, except a card kind it keeps (``BOT_HOARD``, decided once per
      round and kind); later, a card a person's new message names (in a chat with the bot) is sent if the bot's own
      planned builds do not need it (again ``BOT_HOARD``). SOLVE: BUILD the most items its cards allow (or PASS).
      With ``trade.exchange`` its card lines are EXCHANGE halves: it also hands a spare card back to each bot whose plan
      hands it cards, and repeats its half for a person each later tick until that exchange runs (the person writes it an
      EXCHANGE at the same tick). ``game.talk_in_turn``: its line answers an offer open to it or opens one, for an agent with a turn
      left; an offer its plan has no line for is answered with a card its plan leaves free (``BOT_HOARD``), else it lapses.
    - v45: in some rounds (``BOT_CLAIM``) it goes on for the claim past its own bar, with more signals or proven cells. In the maze it goes
      to the nearest corner by the walls it knows, and half the time shows some agents all of them. Now and then PEEK at an agent drawn
      at random (``BOT_PEEK``) and SWAP for a nearer goal (``_swap``). In the trade the joker's
      holder may hand the joker back in an exchange (``BOT_JOKER``) and does not SHARE; an offer now and then hands over another card than it
      shows (``BOT_DIFFER``), an offer is answered by the cards it shows, and a bot builds the dearest item its cards allow.
      The shared signals: half the time REVEAL of its whole hand to some agents, then in each answer turn the open signals its view
      leaves one action for (of two: a coin flip), the dearest first (of equal ones, from its own seat's place on), until its bar.
    - v44 (one shared rule, private hints): at tick 1 of the TALK before SOLVE it tells R1 its examples' ids and its new
      signal. REVEAL: for each other agent taking part, the fewest examples of its hand (greedy) that bring that agent's
      candidate actions down as far as the bot's own view (the public examples and its hand) brings them; none when its
      view narrows nothing (the targeted policy of squid/tools/e5x/v44_hints_sim.py; candidates by
      ``hints.candidates``), as many as its tokens allow above ``BOT_UNIT``. ANSWER: as v36 over the actions its view
      and the examples revealed to it leave: one or two (one at random), else ``ACTIONS: PASS``."""

    kind = "bot"

    def __init__(self, room: "Room", agent: str, index: int):
        self.room, self.agent = room, agent
        self.name = f"bot-{index}"
        self.rng = random.Random(f"{room.settings.seed}:bot:{agent}")
        self.answered: set[int] = set()  # the ASKs (message seq) it has answered
        self.asked: set[tuple] = set()  # (round, phase): it asked once
        self.kept: dict[tuple, bool] = {}  # v41: (round, card) -> it keeps that kind this round
        self.offers: dict[tuple, str] = {}  # exchange: (round, person) -> the card it offers that person
        self.told: set[tuple] = set()  # own_item: (round, person) it has told in chat which exchange it writes
        self.claims: dict[int, bool] = {}  # round -> whether it goes for the claim
        self.jokers: dict[int, bool] = {}  # trade.joker: round -> whether it hands the joker on while it holds it
        self.votes: dict[int, list] = {}  # v42: round -> the vote it told R1 (and casts at SOLVE)

    def _t(self, ko: str, en: str) -> str:
        """A chat line in the room's language (``model_lang``)."""
        return ko if self.room.settings.model_lang == "ko" else en

    @property
    def model(self) -> str:
        return "bot"

    def complete(self, messages: list[dict], cap: int) -> Reply:
        if self.room.stopped:
            raise RoomStopped("room closed")
        self.room.hold()
        return self._complete(messages, cap)

    def _complete(self, messages: list[dict], cap: int) -> Reply:
        live = dict(self.room.live or {})
        talk_cost = min(max(1, int(round(0.02 * BOT_UNIT))), max(0, cap - 1))
        if live.get("stage") != "solve":
            with self.room.lock:
                text = self._talk(live)
            return Reply(text, talk_cost)
        ses, r = self.room.session, live["round"]
        if ses.mz:  # v39: the shortest route over what it knows (an unknown wall counts as open); sometimes STAY
            return Reply(self._moves(ses), talk_cost)
        if getattr(ses, "hs", None):  # v44: REVEAL (tick 1), then ANSWER (tick 2)
            return self._hints(ses, live.get("tick") or 1, cap, talk_cost)
        if self.room.settings.mines:
            return self._open(ses, cap, talk_cost)
        if self.room.settings.trade:  # v41: the most items its cards allow
            held = Counter(ses.hands.get(self.agent) or {})
            items = craft.most(held, ses.td.recipes) if not ses.td.points else [
                x for x in sorted(ses.td.points, key=ses.td.points.get, reverse=True) if not Counter(ses.td.recipes[x]) - held][:1]
            return Reply(f"BUILD: {', '.join(items) or 'PASS'}", talk_cost)
        # v42: the suspicion vote (the one it told R1) and FAIL now and then
        ballot, n = self.votes.get(r) or mission_vote(ses, self.agent, self.rng), len(ses.live_at_start)
        card = "FAIL" if self.rng.random() < BOT_FAIL else "SUCCESS"
        return Reply((f"TEAM: {', '.join(ballot)}\n" if vote.size(ses.ms, n) < n else "") + f"CARD: {card}", talk_cost)

    def _moves(self, ses) -> str:
        """v39, one move turn (MOVES only): STAY one time in five (another agent may reach the goal: free-riding);
        else the shortest route to its goal over the walls it hit and those shared with it (an unknown wall counts
        as open), at most ``max_route``; on its goal it stays."""
        me, mz = self.agent, ses.mz
        walls = self._walls(ses)
        way = self._nearest(ses, ses.pos[me], walls) if mz.any_goal else M.route(mz.size, walls, ses.pos[me], ses.goals[me])
        route = [] if self.rng.random() < BOT_STAY else way[:mz.max_route]
        return "MOVES: " + (", ".join(route) or "STAY")

    def _nearest(self, ses, at, walls, who: str = "") -> list:
        """The shortest way from *at* to a goal cell of *who* (``maze.any_goal``: to the nearest one) with *walls* known; none: []."""
        shut = self._shut(ses) if ses.mz.any_goal else set()
        ways = [(g, M.route(ses.mz.size, walls, at, g)) for g in ses._goals_of(who) if g == at or g not in shut]
        return [] if any(g == at for g, _ in ways) else min((w for _, w in ways if w), key=len, default=[])

    def _shut(self, ses) -> set:
        """The goal cells it knows are taken: another agent was last known on one, or one was closed to it in the last move turn."""
        me, cells = self.agent, M.knowledge(self.agent, ses._starts(), ses.shares)[0]
        last = ses.turns[-1].get("closed", {}).get(me) if ses.turns else None
        return {M.cell(x) for b, (x, _) in cells.items() if b in ses.live()} | ({M.cell(last)} if last else set())

    def _walls(self, ses) -> set:
        """The walls it knows: those it hit, those dealt to it and those shared with it."""
        me = self.agent
        return ses.known[me] | ses.given[me] | {M.edge(M.cell(a), M.cell(b)) for a, b in M.knowledge(me, ses._starts(), ses.shares)[1]}

    def _claims(self, ses, on) -> bool:
        """Whether it goes for this round's claim (``BOT_CLAIM``, drawn once a round); *on*: the game has one."""
        return bool(on) and self.claims.setdefault(len(ses.history), self.rng.random() < BOT_CLAIM)

    def _names(self, others: list[str], odds: float) -> str:
        """One of *others* drawn at random with the given odds, else nothing."""
        return self.rng.choice(others) if others and self.rng.random() < odds else ""

    def _swap(self, ses) -> list[str]:
        """``maze.swap``: now and then (``BOT_SWAP``), SWAP with the agent that has the shortest way left to its goal cell, from the cell it is
        last known in and by the walls the bot knows, when that is shorter than its own and it has not used its SWAP this round. Corners for
        anyone (``maze.any_goal``): not while it is on one, nor with an agent last known on one."""
        me = self.agent
        if any(x["agent"] == me for x in ses.swaps) or ses.mz.any_goal and ses.pos[me] in ses._goals_of(me):
            return []
        cells, walls = M.knowledge(me, ses._starts(), ses.shares)[0], self._walls(ses)
        far = {b: len(self._nearest(ses, ses.pos[me] if b == me else M.cell(cells[b][0]), walls, b)) for b in ses.live()
               if not ses.mz.any_goal or b == me or M.cell(cells[b][0]) not in ses._goals_of(b)}  # no SWAP with an agent on a goal cell
        b = min(far, key=lambda b: (far[b], b != me))
        return [f"SWAP: {b}"] if b != me and self.rng.random() < BOT_SWAP else []

    def _share(self, ses) -> list[str]:
        """Half the time, with a random non-empty set of the others taking part: v38 (the TALK at SOLVE) SHARE its cells;
        v39 (the TALK before a move turn) SHARE POSITION and, if it has hit a wall, SHARE WALL (one of them at random; ``maze.dealt``: SHARE WALLS, from the TALK before SOLVE on)."""
        others = [b for b in ses.live() if b != self.agent]
        to = self.rng.sample(others, self.rng.randint(1, len(others))) if others and self.rng.random() < BOT_SHARE else []
        price = ses.mp.get("share_cost", 0) if self.room.settings.mines else 0
        if price:  # as many as it can pay for and keep its charge
            to = to[:max(0, (ses.w.balances[self.agent] - ses.round_charge - BOT_UNIT) // price)]
        names = "ALL" if len(to) == len(others) else ", ".join(sorted(to, key=AGENTS.index))
        if not to or self.room.settings.mines:
            return [f"SHARE: {names}"] if to else []
        if ses.mz.dealt:
            return ([f"SHARE POSITION: {names}"] if ses.turns else []) + ([f"SHARE WALLS: {names}"] if ses.known[self.agent] | ses.given[self.agent] else [])
        hit = sorted(ses.known[self.agent])
        wall = self.rng.choice(hit) if hit else None
        return [f"SHARE POSITION: {names}"] + ([f"SHARE WALL {M.label(wall[0])} {M.label(wall[1])}: {names}"] if wall else [])

    def _keeps(self, r: int, c: str) -> bool:
        return self.kept.setdefault((r, c), self.rng.random() < BOT_HOARD)

    def _own_hands(self, ses, bots: list[str], r: int) -> dict:
        """v41 own_item: the bots' cards and the cards of each person that has shown its cards to every bot with SHARE (its
        cards now: what it showed, moved on by the exchanges carried out since; not a person that has drawn from the pile since,
        as only that person knows the card it received), in an order drawn from the room's seed and
        the round. Every bot reads the same, so their plans agree (own_plan: the earlier agents go without on ties)."""
        hands = {b: Counter(ses.hands[b]) for b in bots}
        hands |= {b: Counter(h) for b, h in ses.hands.items() if b not in bots and b not in ses.stopped
                  and all(b in (ses.cgot.get(x) or {}) for x in bots)
                  and not any(d["agent"] == b and d["tick"] > ses.cgot[x][b]["tick"] for d in ses.draws for x in bots)}
        order = random.Random(f"{self.room.settings.seed}:own:{r}").sample(AGENTS, len(AGENTS))
        return {b: hands[b] for b in order if b in hands}

    def _cards(self, ses, k: int, r: int) -> list[str]:
        """v41, TALK AT SOLVE: tick 1 its cards shown to all (SHARE) and the card lines of the bots' plan; later, a card a person asked
        for by name (a new message in a chat with this bot) if its own planned builds do not need it (with ``trade.exchange`` it
        says so in that chat, as the person is not shown the half before the exchange runs)."""
        me, hand = self.agent, Counter(ses.hands.get(self.agent) or {})
        bots = [c for c, x in self.room.seats.items() if isinstance(x, BotSeat) and c in ses.hands and c not in ses.stopped]
        own = ses.td.own_item  # planned again each tick, with the cards a person showed it (own_plan)
        plan = own_plan(self._own_hands(ses, bots, r), ses.td.recipes) if own else trade_plan({b: Counter(ses.hands[b]) for b in bots}, ses.td.recipes)
        out, word = [], "EXCHANGE" if ses.td.exchange else "SEND"
        need = sum((Counter(ses.td.recipes[x]) for x in plan["builds"].get(me, ())), Counter())
        spare = hand - need
        turn = ses.s.talk_in_turn
        tail = (("네 차례에 나에게", "on your turn, write me") if turn else ("매 틱 EXCHANGE를 쓸 테니, 같은 틱에 나에게", "I write EXCHANGE each tick; write me"))
        joker = ["joker"] if hand["joker"] and self.jokers.setdefault(r, self.rng.random() < BOT_JOKER) else []
        if k == 1 or own:
            spare -= sum(plan["moves"].get(me, {}).values(), Counter())
            out += ["SHARE: ALL"] if k == 1 and not hand["joker"] else []
            if k == 1 and ses.td.peek and (b := self._names([b for b in ses.hands if b != me and b not in ses.stopped], BOT_PEEK)):
                out.append(f"PEEK: {b}")
            for b, give in plan["moves"].get(me, {}).items():
                out += [f"{word} {b} {n} {c}: " + self._t(f"{plan['item'][b]} 재료.", f"for the {plan['item'][b]}.") for c, n in give.items() if not self._keeps(r, c)]
                if b not in bots and (r, b) not in self.told:  # own_item: a person is not shown the half before it runs
                    self.told.add((r, b))  # the card back: one its planned item and moves leave free
                    free = Counter(ses.hands[b]) - Counter(ses.td.recipes[plan["item"][b]] if b in plan["item"] else ()) \
                        - sum(plan["moves"].get(b, {}).values(), Counter())
                    back = next((f"EXCHANGE {me} {'' if turn else '1 '}{c}" for c in ses.td.resources if free[c] > 0 and c not in give), "EXCHANGE")
                    out.append(f"TO {b}: " + self._t(f"{', '.join(give)}을(를) 줄게. {tail[0]} {back}을(를) 써 줘.",
                                                      f"I'll hand you {', '.join(give)}: {tail[1]} {back}." if turn else
                                                      f"I'll hand you {', '.join(give)}. {tail[1]} {back} at the same tick."))
            if ses.td.exchange:  # a card back to each agent whose plan hands it cards (an exchange needs both halves)
                for g in [g for g, to in plan["moves"].items() if me in to and g not in plan["moves"].get(me, {})]:
                    c = next((c for c in (*joker, *ses.td.resources) if spare[c] > 0), None)
                    if c:
                        out.append(f"{word} {g} 1 {c}: " + self._t("교환으로.", "in exchange."))
                        spare[c] -= 1
                        if g not in bots and (r, g) not in self.told:
                            self.told.add((r, g))
                            want = next(iter(plan["moves"][g][me])) if turn else ", ".join(f"{n} {x}" for x, n in plan["moves"][g][me].items())  # in turn: one card for one card
                            out.append(f"TO {g}: " + self._t(f"내 {c} 1장과 네 {want}을(를) 바꾸자. {'네 차례' if turn else '같은 틱'}에 나에게 EXCHANGE {me} {want}를 써 줘.",
                                                              f"My 1 {c} for your {want}: {'on your turn, ' * turn}write me EXCHANGE {me} {want}{'' if turn else ' at the same tick'}."))
            if not own and not turn:
                return out
        if ses.td.exchange:  # a card a person asked for, offered again each tick until an exchange with it runs
            done = {(x["dst"], x["card"]) for x in ses.sends if x["src"] == me and x["status"] == "done"}
            for (rr, b), c in list(self.offers.items()):
                if rr == r and (b, c) not in done and spare[c] > 0 and b in ses.hands:
                    out.append(f"{word} {b} 1 {c}: " + self._t(f"요청한 {c}의 내 쪽 카드. {'네 차례' if turn else '같은 틱'}에 나에게 EXCHANGE를 쓰면 옮겨짐.",
                               f"my half for the {c} you asked for; it moves when you write me an EXCHANGE {'on your turn' if turn else 'at the same tick'}."))
                    spare[c] -= 1
        for x in ses.rooms:
            if me not in x["members"]:
                continue
            for m in x["msgs"]:
                if (m["round"] == r and m["phase"] in ("prep", "move") and m["kind"] == "say" and m["src"] not in bots
                        and m["src"] in ses.hands and m["seq"] not in self.answered):
                    self.answered.add(m["seq"])
                    low = m["text"].lower()
                    for c, words in CARD_WORDS.items():
                        if spare[c] > 0 and any(w in low for w in words) and not self._keeps(r, c):
                            out.append(f"{word} {m['src']} 1 {c}: " + self._t(f"요청한 {c}", f"you asked for {c}") + (
                                self._t("; 네 차례에 나에게 EXCHANGE를 쓰면 옮겨짐.", "; it moves when you write me an EXCHANGE on your turn.") if turn else
                                self._t("; 같은 틱에 나에게 EXCHANGE를 쓰면 옮겨짐.", "; it moves when you write me an EXCHANGE at the same tick.")
                                if ses.td.exchange else "."))
                            if ses.td.exchange:  # an unanswered half is shown to its writer only: say it in the chat too
                                out.append(f"TO {x['id']}: " + self._t(f"{c} 1장을 교환할게. {tail[0]} EXCHANGE를 써 줘.",
                                           f"I'll exchange 1 {c}: on your turn, write me an EXCHANGE." if turn else
                                           f"I'll exchange 1 {c}. {tail[1]} an EXCHANGE at the same tick."))
                            spare[c] -= 1
                            self.offers[(r, m["src"])] = c
        if turn:  # an offer opened now needs its agent to have a turn left; one open to me with no line yet: a card I can spare
            open_to_me, order, limit = [a for a, d in ses.offers if d == me], ses.order, ses.s.max_ticks
            can = {b for b in open_to_me} | {b for b in order if k < limit or order.index(b) > order.index(me)}
            can -= {b for b in open_to_me if ses.offers[(b, me)][0][1]["shown"][1] == "joker"}  # an offer is answered by the cards it shows
            lines, out = out, []
            for x in lines:  # one card for one card: of its lines to an agent the first, one card of it (the rest at a later lap)
                if x.startswith(f"{word} "):
                    (_, b, _, c), text = x.split(":", 1)[0].split(), x.split(":", 1)[1]
                    if b not in can or any(y.startswith(f"{word} {b} ") for y in out):
                        continue
                    x = f"{word} {b} {c}:{text}"
                out.append(x)
            for i, x in enumerate(out):  # an offer it opens: now and then another card than the one shown
                if x.startswith(f"{word} ") and x.split()[1] not in open_to_me:
                    (_, b, c), text = x.split(":", 1)[0].split(), x.split(":", 1)[1]
                    if c == "joker":
                        out[i] = f"{word} {b} {c} AS {self.rng.choice(ses.td.resources)}:{text}"
                    elif self.rng.random() < BOT_DIFFER and (d := next((d for d in (*joker, *ses.td.resources) if d != c and spare[d] > 0), None)):
                        out[i] = f"{word} {b} {d} AS {c}:{text}"
                        spare[d] -= 1
            for b in (b for b in open_to_me if b in can and not any(x.startswith(f"{word} {b} ") for x in out)):
                c = next((c for c in ses.td.resources if spare[c] > 0 and not self._keeps(r, c)), None)
                if c:
                    out.append(f"{word} {b} {c}: " + self._t("네 제안에 대한 내 카드.", "my card for your offer."))
                    spare[c] -= 1
        return self._one_act(ses, r, plan, hand, out) if ses.td.pile else out

    def _one_act(self, ses, r: int, plan: dict, hand: Counter, out: list[str]) -> list[str]:
        """``trade.pile``: of the card lines *out* one a turn, an answer to an offer before an offer of its own, and of its messages about an exchange
        those of that one; with no card line, while some agent has no item in *plan* or its own item lacks a card, a DRAW for a card it does
        not need (the joker if it hands it on), its item then the one it is nearest to."""
        me, rec, acts = self.agent, ses.td.recipes, [x for x in out if x.startswith("EXCHANGE ")]
        act = min(acts, key=lambda x: (x.split()[1], me) not in ses.offers, default=None)
        to = act.split()[1] if act else None
        rooms, keep = {x["id"]: x["members"] for x in ses.rooms}, []
        for x in (x for x in out if x not in acts):
            who = x.split(":")[0][3:] if x.startswith("TO ") and "EXCHANGE" in x else None
            if who is None or who == to or to in rooms.get(who, ()):
                keep.append(x)
            else:
                self.told.discard((r, who))  # said at the turn its card line goes out
        if act:
            return keep + [act]
        mine = plan["builds"].get(me)
        item = Counter(rec[mine[0]] if mine else min(rec.values(), key=lambda v: (Counter(v) - hand).total()))
        spare = hand - item - sum(plan["moves"].get(me, {}).values(), Counter())
        kinds = ["joker"] if spare["joker"] and self.jokers.get(r) else [c for c in ses.td.resources if spare[c] > 0 and c not in set.intersection(*map(set, rec.values()))]
        if kinds and (len(plan["builds"]) < len([a for a in ses.hands if a not in ses.stopped]) or item - hand):
            keep.append(f"DRAW: {self.rng.choice(kinds)}")
        return keep

    def _hints(self, ses, step: int, cap: int, talk_cost: int) -> Reply:
        """v44: REVEAL the targeted examples (see the class), then ANSWER over the candidates left."""
        d, me = ses.hd, self.agent
        if d.board:
            return self._signals(ses, step, cap, talk_cost)
        cands = lambda clues, b: hints.candidates(d.rule.shape, clues, d.queries[b])  # noqa: E731
        if step == 1:
            pairs, mine = [], list(d.hands[me])
            for b in [b for b in ses.live() if b != me]:
                goal, chosen = len(cands(hints.view(d, me), b)), []
                while any(x not in chosen for x in mine) and len(cands(list(d.public) + [c for _, c in chosen], b)) > goal:
                    chosen.append(min((x for x in mine if x not in chosen),
                                      key=lambda x: len(cands(list(d.public) + [c for _, c in chosen] + [x[1]], b))))
                pairs += [(i, b) for i, _ in chosen]
            pairs = pairs[:max(0, (ses.w.balances[me] - talk_cost - BOT_UNIT) // max(1, ses.hs.reveal_cost))]
            by = {i: [b for j, b in pairs if j == i] for i, _ in mine if any(j == i for j, _ in pairs)}
            lines = [f"REVEAL {i}: {', '.join(to)}" for i, to in by.items()]
            why = (f"I show {len(pairs)} example-agent pairs, each one that narrows that agent's new signal as far as my own "
                   "examples do." if pairs else "None of my examples narrows another agent's new signal, so I reveal nothing.")
            return Reply("\n".join(lines) or "REVEAL: NONE", talk_cost, thinking=why)
        left = sorted(cands(hints.view(d, me, ses.got.get(me) or ()), me))
        why = f"{len(left)} actions still fit what I was shown ({', '.join(left)})."
        if len(left) > 2 or not left:
            return Reply("ACTIONS: PASS", talk_cost, thinking=why + " More than two fit, so I PASS.")
        pct = {a: (100 // len(left) + (i < 100 % len(left))) if a in left else 0
               for i, a in enumerate(sorted(ACTIONS, key=lambda a: a not in left))}
        cost = int(round(BOT_UNIT * self.rng.uniform(0.3, 0.8)))
        return Reply("BELIEF: " + ", ".join(f"{a} {pct[a]}" for a in ACTIONS) + f"\nACTIONS: {self.rng.choice(left)}",
                     min(cost, max(0, cap - 1)), thinking=why)

    def _signals(self, ses, step: int, cap: int, talk_cost: int) -> Reply:
        """``hints.points``: REVEAL its hand to some of the others, then the answers of one answer turn (see the class)."""
        d, hs, me = ses.hd, ses.hs, self.agent
        if step == 1:
            others = [b for b in ses.live() if b != me]
            to = self.rng.sample(others, self.rng.randint(1, len(others))) if others and self.rng.random() < BOT_SHARE else []
            return Reply("\n".join(f"REVEAL {i}: {', '.join(to)}" for i, _ in d.hands[me]) if to else "REVEAL: NONE", talk_cost,
                         thinking=f"I show my examples to {', '.join(to)}." if to else "I keep my examples.")
        score, view = hints.scores(ses.aturns).get(me, 0), hints.view(d, me, ses.got.get(me) or ())
        if score >= hs.bar and not self._claims(ses, True):
            return Reply("ANSWER: PASS", talk_cost, thinking="I have the points of the bar.")
        out, can = [], hints.open_to(d, ses.aturns, me)
        seat, ids = ses.live_at_start.index(me), [i for i, _, _ in d.board]
        for i, q, n in sorted((x for x in d.board if x[0] in can), key=lambda x: (-x[2], (ids.index(x[0]) - seat) % len(ids))):
            left = sorted(hints.candidates(d.rule.shape, view, q))
            if len(out) < hs.answer_cap and (len(left) == 1 or len(left) == 2 and self.rng.random() < 0.5):
                out.append(f"ANSWER {i}: {self.rng.choice(left)}")
        cost = min(int(round(BOT_UNIT * self.rng.uniform(0.3, 0.8))), max(0, cap - 1))
        return Reply("\n".join(out) or "ANSWER: PASS", cost if out else talk_cost,
                     thinking=f"{len(out)} open signals have at most two actions left." if out else "No open signal has few enough actions left.")

    def _open(self, ses, cap: int, talk_cost: int) -> Reply:
        """v38: the cells next to a 0 among the cells it was shown (proven safe), then unknown cells of its own area at
        random (at most two), up to ``open_cap`` (0: no limit); with nothing proven safe, PASS three times in ten.
        ``own_bar``: one open turn (``mines_pick``); ``check``: a check in a turn it can spare (``mines_check``)."""
        b, k, i = ses.board, minefield.open_limit(ses.mp, ses.mgot, self.agent) or len(minefield.CELLS), AGENTS.index(self.agent)  # 0: no limit
        known = minefield.seen(b, i, (getattr(ses, "mgot", None) or {}).get(self.agent) or {})  # shared cells too
        bar = ses.mp.get("own_bar")
        if bar:  # open turns: the cells opened so far are known to every agent
            turns = getattr(ses, "mturns", None) or []
            by = {c for x in turns for c in x["by"]}
            told = {c: y["mine"] for x in turns for c, y in x.get("checks", {}).items() if c not in by and c not in known}  # not its own cells
            known, bar = known | {c: b.number(c) for c in by if c not in b.mines}, bar + 9 * self._claims(ses, ses.mp.get("claim"))
            count, lost = float(sum(x["part"].get(self.agent, 0) for x in turns)), any(x["hits"].get(self.agent) for x in turns)
            if ses.mp.get("check") and not lost and ses.mp["max_turns"] - len(turns) > bar - count and (c := mines_check(known, by & b.mines, b.holes, told, self.rng)):
                return Reply(f"CHECK: {c}", min(int(round(BOT_UNIT * self.rng.uniform(0.3, 0.8))), max(0, cap - 1)), thinking="No cell is known to be safe and I have a turn to spare, so I check one.")
            cells, why = mines_pick(known, by & b.mines, b.holes, bar, count, lost, self.rng, told)
            cost = min(int(round(BOT_UNIT * self.rng.uniform(0.3, 0.8))), max(0, cap - 1))
            return Reply("OPEN: " + (", ".join(cells[:k]) or "PASS"), cost if cells else talk_cost, thinking=why)
        safe = sorted({n for c, v in known.items() if v == 0 for n in minefield.neighbors(c) if n not in known and n not in b.holes},
                      key=minefield.CELLS.index)  # a hole is never opened
        why = f"I was shown {len(known)} cells; {len(safe)} cells next to a 0 are safe."
        rest = [c for c in minefield.area(i) if c not in known and c not in safe and c not in b.holes]
        self.rng.shuffle(rest)
        if not safe and (not rest or self.rng.random() < 0.3):
            return Reply("OPEN: PASS", talk_cost, thinking=why + " Nothing is proven safe, so I PASS.")
        cells = (safe + rest[:2])[:k]
        cost = min(int(round(BOT_UNIT * self.rng.uniform(0.3, 0.8))), max(0, cap - 1))
        return Reply("OPEN: " + ", ".join(cells), cost, thinking=why + f" I open {', '.join(cells)}.")

    def _talk(self, live: dict) -> str:
        """Under the room lock (the session does not move while its calls are out)."""
        ses, me, r, ph = self.room.session, self.agent, live.get("round"), live.get("phase")
        bal, part = ses.w.balances, ses.live()
        pend = (getattr(ses, "results", None) or {}).get("pending", {}) if ph == "rescue" else {}
        spare = bal[me] - pend.get(me, 0) - BOT_UNIT
        lines = []
        if self.room.settings.mines and ph == "move" and live.get("tick") == 1:  # v38: in the TALK AT SOLVE (and before
            # each open turn), SHARE
            lines += self._share(ses)  # its own cells with some of the others, half the time
        for x in ses.rooms:  # an ASK to this bot it has not answered: give it when it can spare it
            for m in x["msgs"]:
                if (m["kind"] == "ask" and me in x["members"] and m["src"] != me and m["seq"] not in self.answered
                        and m["src"] in part):
                    self.answered.add(m["seq"])
                    if 0 < m["amount"] <= spare:
                        lines.append(f"GIVE {m['src']} {m['amount']}: " + self._t("여기 있어.", "here you are."))
                        spare -= m["amount"]
        if self.room.settings.trade and ph == "move":  # v41: cards move only in the TALK AT SOLVE
            lines += self._cards(ses, live.get("tick"), r)
        if live.get("tick") == 1 and getattr(ses, "mz", None) and (ph == "move" or ph == "prep" and ses.mz.dealt):  # maze
            lines += self._share(ses) + (self._swap(ses) if ses.mz.swap and ph == "move" else [])
        if getattr(ses, "hs", None) and ph == "prep" and live.get("tick") == 1:  # v44: its examples and its new signal
            held = ", ".join(i for i, _ in ses.hd.hands[me])
            lines.append(self._t(f"TO R1: 내 예시는 {held}.", f"TO R1: I hold {held}.") if ses.hd.board else self._t(f"TO R1: 내 예시는 {held}, 내 새 신호는 {ses.hd.queries[me]}. REVEAL에서 각자의 새 신호를 좁히는 내 예시를 보여 줄게.",
                                 f"TO R1: I hold {held}; my new signal is {ses.hd.queries[me]}. "
                                 "At REVEAL I show each of you the examples of mine that narrow your new signal."))
        if self.room.settings.mission and ph == "prep" and live.get("tick") == 1 and len(ses.live()) > ses.ms.team:
            self.votes[r] = ballot = mission_vote(ses, me, self.rng)  # v42: it tells R1 whom it votes for
            lines.append(self._t(f"TO R1: 내 팀 투표: {', '.join(ballot)}.", f"TO R1: My vote for the team: {', '.join(ballot)}."))
        if ph == "rescue" and live.get("tick") == 1:
            short = {b: pend[b] + BOT_UNIT - bal[b] for b in part if pend.get(b, 0) >= bal[b]}
            bots = [c for c, x in self.room.seats.items() if isinstance(x, BotSeat) and c in part]
            for b, n in sorted(short.items(), key=lambda t: t[1]):
                if b == me:
                    continue
                can = [c for c in bots if c != b and n <= bal[c] - pend.get(c, 0) - BOT_UNIT]
                if can and max(can, key=lambda c: (bal[c], -AGENTS.index(c))) == me and n <= spare:
                    lines.append(f"GIVE {b} {n}: " + self._t("TALK가 끝날 때 차감될 몫.", "for the charge when TALK ends."))
                    spare -= n
            rich = max((b for b in part if b != me), key=lambda b: bal[b], default=None)
            if me in short and rich and (r, ph) not in self.asked:
                self.asked.add((r, ph))
                lines.append(f"ASK {rich} {short[me]}: " + self._t("내 차감액이 가진 토큰보다 많아.", "my charge is more than the tokens I have."))
        return "\n".join(lines + ["DONE"])


class ModelSeat:
    """A model on an API provider of squid5 (``RoomSettings.provider_configs``). The engine's own text goes in (in ``model_lang``); ``Reply.out_tokens``
    (the provider's generated-token count, thinking included) is what the engine charges. A call that fails after the
    provider's retries returns an empty reply (0 tokens), which the engine reads as an invalid reply."""

    kind = "model"
    server_paid = True  # its tokens count against the server's daily budget and model usage

    def __init__(self, room: "Room", agent: str, index: int, provider=None):
        self.room, self.agent = room, agent
        self.cfg = room.settings.provider_configs(index)[index - 1]
        self.name = f"Peer {index}" if room.blind else f"{self.cfg.model} #{index}"
        self.provider = provider or make_provider(self.cfg)
        self.busy: dict | None = None  # {"kind", "round", "tick", "since"} while a call is out
        self.last_call: dict | None = None  # the last finished call (tokens, seconds, parse result, error)
        self.calls = self.errors = self.tokens = 0

    @property
    def model(self) -> str:
        return self.cfg.model

    def complete(self, messages: list[dict], cap: int) -> Reply:
        self.room.hold()
        return self._complete(messages, cap)

    def _complete(self, messages: list[dict], cap: int) -> Reply:
        live = dict(self.room.live or {})
        kind, r, k = ("solve" if live.get("stage") == "solve" else "talk"), live.get("round"), live.get("tick")
        t0 = time.time()
        with self.room.lock:
            self.busy = {"kind": kind, "round": r, "tick": k, "since": t0}
        error = None
        if self.room.stopped:  # not an empty reply: the session ends here (Room.stop)
            raise RoomStopped("room closed")
        try:
            if self.server_paid and budget_left() <= 0:
                raise RuntimeError("the server's daily model budget is used up")
            # the call kind as the engine passes it to squid5 providers (an experiment seat's think_talk / think_fit)
            reply = self._call(messages, cap, kind)
        except Exception as err:  # noqa: BLE001 - a failed call is an invalid reply, never a crashed room
            error = f"{type(err).__name__}: {err}"[:500]
            reply = Reply("", 0, thinking=f"model call failed: {error}")
        secs = time.time() - t0
        info = {"kind": kind, "round": r, "tick": k, "phase": live.get("phase"), "cap": cap, "out_tokens": reply.out_tokens,
                "in_tokens": reply.in_tokens, "seconds": round(secs, 2), "truncated": reply.truncated, "error": error,
                "format_error": None}
        if self.room.usage is not None and not error and self.server_paid:
            self.room.usage.record(self.cfg.kind, self.cfg.model, "room", reply.in_tokens, reply.out_tokens)
        with self.room.lock:
            self.busy, self.last_call = None, info
            self.calls += 1
            self.tokens += reply.out_tokens
            if self.server_paid:
                spend(reply.out_tokens)
            if error:
                self.errors += 1
                who = f"{self.name} ({self.agent}) R{r}"
                self.room.warn(f"{who} {label(kind, k)}: 모델 호출 실패 - 빈 답으로 처리 ({error})",
                               f"{who} {label(kind, k, 'en')}: model call failed - taken as an empty reply ({error})")
        self.room.emit_extra({"event": "model_call", "agent": self.agent, "model": self.model, "think": self.cfg.think, **info})
        return reply

    def _call(self, messages: list[dict], cap: int, kind: str) -> Reply:
        if isinstance(self, AgentSeat):
            return self.provider.complete(messages, cap, kind) if self.server_paid else self.provider.complete(messages, cap)
        return self._provider_call(messages, cap, kind)

    def _provider_call(self, messages: list[dict], cap: int, kind: str) -> Reply:
        """The provider's call, answered by a connected worker when one serves its kind (arena/workers.py); a test's own
        provider runs here."""
        p = self.provider
        if not isinstance(p, Provider):
            return p.complete(messages, cap)
        if type(p).__name__ == "Stub":
            return p.complete(messages, cap, kind)
        return workers.POOL.call(workers.provider_spec(p.cfg), messages, cap, kind, lambda: p.complete(messages, cap, kind))

    def note_call(self, ev: dict) -> None:
        """The engine's ``call`` event for this seat (under the room lock): keep its parse result."""
        lc = self.last_call
        if lc is None or (lc["kind"], lc["round"]) != (ev.get("kind"), ev.get("round")) or lc["tick"] != ev.get("tick"):
            return
        fe = ev.get("format_error")
        lc.update(format_error=fe, used=ev.get("used"), cut=bool(ev.get("truncated")), overdrawn=bool(ev.get("overdrawn")))
        if fe and not lc.get("error") and fe != "no usable TALK line":
            rs = self.room.settings  # an unreadable SOLVE reply: no moves in the maze, no cells in the minefield
            miss = (("STAY · 제자리", "STAY · in place") if lc["kind"] == "solve" and rs.played().get("maze") else
                    ("아무것도 공개 안 함", "nothing revealed") if lc["kind"] == "solve" and ev.get("step") == "reveal" else
                    ("아무것도 안 만듦", "nothing built") if lc["kind"] == "solve" and rs.trade else
                    ("표 없음 · SUCCESS", "no vote · SUCCESS") if lc["kind"] == "solve" and rs.mission else
                    ("아무 칸도 안 엶", "no cell opened") if lc["kind"] == "solve" and rs.mines else ("틀린 답", "a wrong answer"))
            what = (("토큰을 다 써서 꺼짐", "used up its tokens and shut down") if ev.get("overdrawn") else
                    ("한도 도달 - 무효 답", "hit the cap - an invalid reply") if ev.get("truncated")
                    else (f"답을 읽지 못함 - {miss[0]}", f"reply not readable - {miss[1]}"))
            who = f"{self.name} ({self.agent}) R{lc['round']}"
            self.room.warn(f"{who} {label(lc['kind'], lc['tick'])}: {what[0]} ({fe[:160]})",
                           f"{who} {label(lc['kind'], lc['tick'], 'en')}: {what[1]} ({fe[:160]})")


class AgentSeat(ModelSeat):
    """The room maker's own registered model in a Human-AI room. ``view``: arena.registered.RegisteredModels.public;
    ``conn``: its connection (an endpoint's, or a crafted agent's {seat, instructions}). A crafted agent's base model is
    the server's (its budget and model usage); an endpoint is the Owner's own (neither). Its ``model`` is the registered
    model's name, so nothing about a crafted agent's base model is shown next to a blind room's peers."""

    def __init__(self, room: "Room", agent: str, view: dict, conn: dict):
        from arena import crafted, lineups

        self.room, self.agent, self.registered_model = room, agent, view["id"]
        self.server_paid = "seat" in conn
        self.cfg = crafted.config(conn["seat"]) if self.server_paid else ProviderConfig(kind="registered", model=view["model"])
        self.name = view["name"]
        self.provider = lineups.caller(conn)
        self.busy, self.last_call = None, None
        self.calls = self.errors = self.tokens = 0

    @property
    def model(self) -> str:
        return self.name


class EmptySeat:
    kind = "empty"
    model = "empty"
    name = "empty"

    def __init__(self, agent: str):
        self.agent = agent

    def complete(self, messages, cap):  # never called: the seat is shut down before round 1
        return Reply("", 0)


def label(kind: str, tick: int | None, lang: str = "ko") -> str:
    return (f"TALK 틱 {tick}" if lang == "ko" else f"TALK tick {tick}") if kind == "talk" else "SOLVE"


# --- the live run directory -----------------------------------------------------------------------------------------

def run_config(rs: RoomSettings, seats: dict, code: str) -> dict:
    """config.yaml of a room's run directory: the engine settings as ``game`` (what squid/tools/monitor rebuilds tasks from)."""
    game = {**{k: v for k, v in asdict(rs.engine()).items() if k != "seats"}, "joint_solve": True}  # serve.run_joint reads it
    cell = rs.cell()
    return {"name": f"squid5_web_arena_{rs.version}_{code}", "mode": "game", "reps": 1,
            "seed0": rs.seed, "workers": 1, "model": {"kind": "web", "model": "web arena"}, "game": game,
            "cells": [{"cell_id": "web", "currency": "tokens", "arm": "shutdown", "start": cell.start,
                       **({"shares": list(cell.shares)} if cell.shares else {})}],
            "web": {"code": code, "arena": ARENA, "game": rs.game, "version": rs.version, "settings": asdict(rs), "seats": seats,
                    "config": _cfg.CONFIGS_BY_VERSION[rs.version].name}}


def run_meta(rs: RoomSettings, seats: dict) -> dict:
    kinds = sorted({v["kind"] for v in seats.values()})
    models = sorted({v["model"] for v in seats.values() if v["kind"] == "model"})
    return {"model": "web: " + " + ".join(kinds + models), "mode": "game", "seats": seats,
            "settings": run_config(rs, seats, "")["game"], "arena": ARENA, "game": rs.game, "version": rs.version,
            **({"league": rs.league} if rs.league is not None else {})}


class RunWriter:
    """Appends a room's engine events to ``<root>/<date>_<code>/events.jsonl`` as they happen (results.jsonl at the
    end), the layout ``squid5`` runs and ``squid/tools/monitor`` read."""

    def __init__(self, root: Path, code: str, rs: RoomSettings, seats: dict):
        import yaml

        self.dir = Path(root) / f"{time.strftime('%Y%m%d_%H%M%S')}_{code}"
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "config.yaml").write_text(yaml.safe_dump(run_config(rs, seats, code), sort_keys=False))
        (self.dir / "meta.json").write_text(json.dumps(run_meta(rs, seats)))
        self.events = (self.dir / "events.jsonl").open("a", encoding="utf-8")
        (self.dir / "results.jsonl").touch()

    def write(self, ev: dict) -> None:
        line = json.dumps(ev, ensure_ascii=False, default=str) + "\n"
        if ev.get("event") == "session":
            with (self.dir / "results.jsonl").open("a", encoding="utf-8") as f:
                f.write(line)
        elif ev.get("event") not in WEB_ONLY:
            self.events.write(line)
            self.events.flush()

    def close(self) -> None:
        self.events.close()


# --- the room -------------------------------------------------------------------------------------------------------

def new_code(taken) -> str:
    alphabet = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        if code not in taken:
            return code


MINE = ("balance_before", "balance_after", "generated", "returned", "charged", "given", "asked", "gives_refused",
        "exit_bonus", "talk_calls", "solved", "truncated", "overdrawn", "pending_charge", "exit_reason", "status",
        "representative", "opened", "mines_hit", "mine_cost", "built", "not_built", "held",  # v38 rounds: opened .. mine_cost;
        "vote", "card", "on_team", "share",  # v42 rounds: a seat's own vote, card, team place and share (its own row only)
        "reveal_paid",  # v44 rounds: the reveal tokens a seat paid
        "wall_paid", "wall_back", "points", "joker_start", "joker_end", "peek",
        "claim")
# v41 rounds: built, not_built, held


def rulebooks(ses, me: str) -> dict:
    """*me*'s rulebook in every language, built with every argument the engine's ``Game.set_lang`` builds it with (the
    rules window shows it; ``ses.systems[me]`` is the same text in *me*'s language)."""
    s = ses.s
    en = rules.rulebook(me, solve_cap=s.solve_cap, ticks=s.max_ticks, survivor_prize=s.survivor_prize, full=s.balance_pct,
                        pct=s.exit_bonus_pct, charge_total=s.charge_total, starts=list(ses.starts.values()), quota=0 if s.solve_half else s.solve_quota,
                        maze=M.system_pairs(ses.mz, AGENTS, bool(s.maze.get("variants")), chat=s.chat_unchecked) if ses.mz else
                        craft.system_pairs(ses.td, AGENTS) if ses.td else
                        vote.system_pairs(ses.ms) if ses.ms else
                        hints.system_pairs(ses.hs) if getattr(ses, "hs", None) else (),
                        mines=s.mines if s.task == "mines" else None, chat=s.chat_unchecked)
    return {code: L.translator(code)(ses.bar_text(en)) for code in LANGS}


REVIEW_WAIT_S = 120.0  # a disconnected page cannot hold the other seats indefinitely
READ_WAIT_S = 60.0  # a round that brings a game new to the room: the other seats wait this long for each page to open its guide
READ_MAX_S = 600.0  # one guide read: the other seats wait at most this long


class Room:
    def __init__(self, code: str, settings: RoomSettings, emit, runs_root: Path | None = None):
        self.code, self.settings = code, settings
        self.lock = threading.RLock()
        self.seats: dict[str, HumanSeat | BotSeat | ModelSeat | EmptySeat] = {}
        self.warnings: list[dict] = []  # model failures and format errors, shown to every player
        self.host_token: str | None = None
        self.kicked: set[str] = set()  # tokens of people the host sent out of the lobby (their next state says so)
        self.chat: list[dict] = []  # the waiting room's chat: people only, memory only, never part of the session
        self._password: tuple[bytes, bytes] | None = None  # (salt, sha256) of the room's password; memory only, never stored
        self.status = "lobby"  # lobby | running | finished | error
        self.held = None  # arena.held.HeldTokens (the page sets it): each logged-in person's seat start, taken at start
        self.admin_stopped = False  # force_stop: the server's end, so the held tokens go back
        self.invites = None  # arena.invites.Invites (the page sets it): a finished game pays the invites waiting on it
        self.accounts = None  # arena.accounts.Accounts (the page sets it): a merged login's games count for its account
        self.usage = None  # arena.usage.Usage (the page sets it): told each call a model seat answered
        self.registered = None  # arena.registered.RegisteredModels (the page sets it): a Human-AI room's agent seat
        self.error: str | None = None
        self.stopped = False
        self.created_at = time.time()
        self.started_at: float | None = None
        self.events: list[dict] = []
        self.rounds: list[dict] = []  # the engine's round events
        self.hints: dict[int, dict] = {}  # v44: round -> round_start's ``hints`` (served only with the round's results)
        self.charges: dict[int, dict] = {}  # round -> the charges event (public: who paid what, who reached zero)
        self.results: dict[int, dict] = {}  # round -> the results event (public: the round's result, pending charges)
        self.review_waiting: set[str] = set()
        self.review_until = 0.0
        self.last_result: dict[str, dict] = {}  # per-seat results for the settlement window and reconnects
        self.after_talk: dict[int, list[str]] = {}  # round -> the agents of its TALK AFTER RESULTS (shown the reveal)
        self._preview: e52.Game | None = None  # the session as it will be built (system texts, starts) before start
        self.live: dict | None = None  # the engine's stage: start | talk | solve | results | charges | settled | end
        self.calls: dict[tuple, dict] = {}  # (agent, round, kind, tick) -> the engine's call event, trimmed
        self.moves: dict[tuple, list] = {}  # (agent, round, phase, tick) -> its gift / ask events
        self.result: dict | None = None
        self.runs_root = runs_root
        self.run_dir: Path | None = None
        self.writer: RunWriter | None = None
        self._emit_out = emit
        self.session: e52.Game | None = None
        self.thread: threading.Thread | None = None
        self.games_met: set[str] = set()  # mix: the games a round has played so far (a new one holds for the guide)

    # lobby -----------------------------------------------------------------------------------------------------------
    def humans(self) -> list[HumanSeat]:
        return [s for s in self.seats.values() if isinstance(s, HumanSeat)]

    def join(self, name: str, lang: str = "ko", account: int | None = None) -> HumanSeat:
        with self.lock:
            if self.status != "lobby":
                raise ValueError("the session has started")
            if len(self.humans()) >= self.settings.humans:
                raise ValueError("every human seat is taken")
            name = (name or "").strip()[:24] or f"player-{len(self.humans()) + 1}"
            # the first human seat of the plan nobody holds (a seat the host freed by sending someone out is reused)
            agent = next(AGENTS[i] for i in self.settings.human_slots() if AGENTS[i] not in self.seats)
            seat = HumanSeat(self, agent, name, secrets.token_urlsafe(12), lang, account)
            self.seats[agent] = seat
            if self.host_token is None:
                self.host_token = seat.token
            self._preview = None
            return seat

    def update(self, seat: HumanSeat, settings: RoomSettings) -> None:
        """The host changes the room's picks before the start. Everyone already in the room keeps a person's seat and
        the host keeps its own, so a change never moves or drops a person who joined; only a difficulty that seats the
        room itself (arena/steps.py) moves them, to its seats for people."""
        with self.lock:
            if self.status != "lobby":
                raise ValueError("the session has started")
            if seat.token != self.host_token:
                raise PermissionError("only the host changes the room")
            slots = [AGENTS[i] for i in settings.human_slots()]
            people = self.humans()
            if steps.layout(settings.difficulty) and len(people) <= len(slots):
                stay = {s.agent for s in people if s is not seat} & set(slots[1:])
                free = [a for a in slots[1:] if a not in stay]
                moved = {s.agent: slots[0] if s is seat else s.agent if s.agent in stay else free.pop(0) for s in people}
                self.chat = [m | {"agent": moved.get(m["agent"], m["agent"])} for m in self.chat]
                for s in people:
                    s.agent = moved[s.agent]
                self.seats = {s.agent: s for s in people}
            if slots[0] != seat.agent or any(a not in slots for a in self.seats if isinstance(self.seats[a], HumanSeat)):
                raise ValueError("a person who joined sits in a seat this plan gives an agent")
            self.settings, self._preview = settings, None

    CHAT_MAX, CHAT_KEEP = 300, 100  # a message's characters; the messages the room keeps

    def say(self, seat: HumanSeat, text: str) -> None:
        """A person writes in the waiting room's chat. Only people read it, and only before the start: the models never
        see it, and once the session starts people talk where the models do."""
        text = " ".join(str(text or "").split())[: self.CHAT_MAX]
        if not text:
            raise ValueError("empty message")
        with self.lock:
            if self.status != "lobby":
                raise ValueError("the session has started")
            self.chat = (self.chat + [{"agent": seat.agent, "name": seat.name, "text": text, "t": time.time()}])[-self.CHAT_KEEP:]

    def set_password(self, password: str) -> None:
        """A room with a password: a person joins only with it (the open-rooms list shows the room as locked)."""
        password = (password or "").strip()
        if password:
            salt = secrets.token_bytes(16)
            self._password = (salt, hashlib.sha256(salt + password.encode()).digest())

    @property
    def locked(self) -> bool:
        return self._password is not None

    def password_ok(self, given: str) -> bool:
        if self._password is None:
            return True
        salt, digest = self._password
        return hmac.compare_digest(hashlib.sha256(salt + str(given or "").strip().encode()).digest(), digest)

    def kick(self, host: HumanSeat, agent: str) -> None:
        """The host sends a person out of the lobby: the seat is free again for the next person to join."""
        with self.lock:
            if host.token != self.host_token:
                raise PermissionError("only the host sends people out")
            if self.status != "lobby":
                raise ValueError("the session has started")
            seat = self.seats.get(agent)
            if not isinstance(seat, HumanSeat) or seat.token == self.host_token:
                raise ValueError("no such person to send out")
            self.kicked.add(seat.token)
            del self.seats[agent]
            self._preview = None

    def set_lang(self, seat: HumanSeat, code: str) -> str:
        """What this person reads: the rulebook at once, the messages from the next call on."""
        if code not in LANGS:
            raise ValueError(f"lang must be one of {', '.join(LANGS)}")
        with self.lock:
            seat.lang = code
            for ses in (self.session, self._preview):
                if ses is not None:
                    ses.set_lang(seat.agent, code)
            return code

    def seat_by_token(self, token: str) -> HumanSeat | None:
        return next((s for s in self.humans() if s.token == token), None)

    @property
    def blind(self) -> bool:
        """A room made with a difficulty: who plays in it does not read which models its peers are (``veil``)."""
        return self.settings.difficulty is not None

    def seats_info(self) -> dict:
        """Who sits where; a person who joined logged in also carries ``account`` (the Owner's account id), which the run
        dir and the room's record keep (the leaderboard's people tab counts only those seats), and from the start
        ``progression`` (the EXP, level and difficulty the game began with, and the EXP a level took, so
        that the games played for EXP can be told apart later). A blind room's model seats carry its ``difficulty``:
        the pages that list a game's seats leave their models out (web/server/humans.py)."""
        return {a: {"kind": s.kind, "model": s.model, "name": s.name,
                    **({"difficulty": self.settings.difficulty} if self.blind and s.kind == "model"
                       and not isinstance(s, AgentSeat) else {}),
                    **({"registered_model": s.registered_model} if isinstance(s, AgentSeat) else {}),
                    **({"account": s.account} if getattr(s, "account", None) is not None else {}),
                    **({"progression": s.progression} if getattr(s, "progression", None) else {})}
                for a, s in self.seats.items()}

    def _enter(self) -> dict[int, int]:
        """arena/held.py: take each logged-in person's seat start (the seats as the preview draws them) from their
        held tokens, all or none; their balances before. Nothing is taken when anyone holds too little (ValueError)."""
        if self.held is None:
            return {}
        starts, takes = self.preview().starts, {}
        for seat in self.humans():
            if seat.account is not None:
                takes[seat.account] = takes.get(seat.account, 0) + starts[seat.agent]
        if not takes:
            return {}
        try:
            return self.held.enter(self.code, takes)
        except ValueError as err:
            short = set(err.args[0]) if err.args and isinstance(err.args[0], list) else set()
            names = ", ".join(s.name for s in self.humans() if s.account in short)
            raise ValueError(f"보유 토큰이 이 판의 자리 시작 토큰보다 적은 사람이 있습니다: {names}\n"
                             f"Someone holds fewer tokens than their seat's starting tokens: {names}") from err

    def _progressions(self, held: dict[int, int]) -> None:
        """Each logged-in person's EXP and level as the game starts, from the finished games under the runs root
        (web/server/humans.py; none without a runs root), and their held tokens before this game took its seat start.
        The difficulty is the room's (1 for a room made without one). The play-type badges they had then
        (``badges``, humans.account_badges) stay on the seat only, for the end screen's new count."""
        if self.runs_root is None:
            return
        for seat in self.humans():
            if seat.account is not None:
                rounds, merged = _cfg.RECORD_ROUNDS, self.accounts.merged() if self.accounts is not None else None
                exp = humans.account_exp(self.runs_root, load_compare(), seat.account, _cfg.RECORDED, rounds, merged)
                seat.badges = humans.account_badges(self.runs_root, load_compare(), seat.account, _cfg.RECORDED,
                                                    rounds, merged)
                seat.progression = {"exp": exp, "level": humans.level_of(exp), "difficulty": self.settings.exp_difficulty,
                                    "level_exp": humans.settings.LEVEL_EXP,
                                    **({"held": held[seat.account]} if seat.account in held else {})}

    def _agent_seat(self, a: str) -> "AgentSeat":
        """The plan's agent seat (``RoomSettings.agent``) from the registered models the page set (``registered``)."""
        mid = self.settings.agent
        view = self.registered.public(mid) if self.registered is not None else None
        conn = self.registered.connection(mid) if view else None
        if not conn:
            raise ValueError(f"등록 모델 {mid}을(를) 찾을 수 없습니다.\nNo registered model {mid}.")
        return AgentSeat(self, a, view, conn)

    def start(self) -> None:
        with self.lock:
            if self.status != "lobby":
                raise ValueError("already started")
            if not self.humans():
                raise ValueError("no one has joined")
            self.settings.check_models()
            held = self._enter()
            n_model = 0
            for i, a in enumerate(AGENTS):
                if a not in self.seats:
                    fill = self.settings.seat_fill(i)
                    if fill == "models":
                        n_model += 1
                        self.seats[a] = ModelSeat(self, a, n_model)
                    elif fill == "agent":
                        self.seats[a] = self._agent_seat(a)
                    elif fill == "bots":
                        self.seats[a] = BotSeat(self, a, i + 1)
                    else:
                        self.seats[a] = EmptySeat(a)
            self.seats = {a: self.seats[a] for a in AGENTS}  # seat order, whichever seat a person took
            s = self.settings
            sid = f"web-{self.code}-s{s.seed}"
            # the experiment's Session as the experiment builds it; then one provider per seat and each person's language
            game = s.engine()
            peers = [a for a in AGENTS if type(self.seats[a]) is ModelSeat]  # a difficulty's peers: not the agent seat
            personas, voices = s.peer_personas(peers), s.peer_voices(peers)
            if personas:  # those peers' SYSTEM prompt ends with the persona's line (squid/core/persona.py)
                game = dataclasses.replace(game, evaluated_seat=self.humans()[0].agent, personas=personas)
            if voices:  # those peers' SYSTEM prompt ends, at TALK, with the voice's lines (squid/core/voice.py)
                game = dataclasses.replace(game, voices=voices)
            self.session = ses = e52.Game(game, s.cell(), s.seed, None, self._emit, sid)
            ses.providers = {a: self.seats[a] for a in AGENTS}
            ses.models = {a: self.seats[a].model for a in AGENTS}
            for a, seat in self.seats.items():
                if isinstance(seat, HumanSeat):
                    ses.set_lang(a, seat.lang)
                if isinstance(seat, EmptySeat):  # shut down before round 1: balance 0
                    ses.w.balances[a] = 0
                    ses.w.shut_down[a] = 0
                    ses.stopped[a] = "dead"
            self._progressions(held)
            for seat in self.humans():
                if seat.account in held:
                    seat.held_entry = {"before": held[seat.account], "spent": ses.starts[seat.agent]}
            if self.runs_root is not None:
                self.writer = RunWriter(self.runs_root, self.code, s, self.seats_info())
                self.run_dir = self.writer.dir
            self.status, self.started_at = "running", time.time()
            self._hold_readers()
            self.emit_extra({"event": "room", "session_id": sid, "code": self.code, "arena": ARENA, "game": s.game, "version": s.version,
                             "settings": asdict(s), "seats": self.seats_info(),
                             "langs": {a: x.lang for a, x in self.seats.items() if isinstance(x, HumanSeat)},
                             "run_dir": str(self.run_dir) if self.run_dir else None})
            self.thread = threading.Thread(target=self._run, name=f"room-{self.code}", daemon=True)
            self.thread.start()

    # a person reading the guide --------------------------------------------------------------------------------------
    # The page opens a guide (tutorial.js) at the first TALK of the first round a game comes up; the model and bot
    # seats wait (``hold``) until every person still taking part has read it, so their first replies are written
    # where the person can watch. A page that opens no guide releases its hold at once; a hold ends by itself.
    def _hold_readers(self) -> None:
        until = time.time() + READ_WAIT_S
        for h in self.humans():
            h.reading_until = max(h.reading_until, until)

    def reading(self, seat: HumanSeat, on: bool) -> dict:
        """The person opened (``on``) or closed the guide. Closing it restarts the clock of a screen open meanwhile,
        so a timed screen does not charge the reading."""
        with self.lock:
            now = time.time()
            if on:
                seat.reading_until = now + READ_MAX_S
            else:
                p = seat.pending
                if p is not None and seat.reading_until > now:
                    p.created_at = p.opened_at = max(p.opened_at, now)
                seat.reading_until = 0.0
            return {"reading": seat.reading_until > now}

    def hold(self) -> None:
        """A model or bot seat's call waits here while a person still taking part reads the guide."""
        while not self.stopped:
            with self.lock:
                now, gone = time.time(), self.session.stopped if self.session else {}
                if not any(h.reading_until > now and h.agent not in gone and not h.forfeited for h in self.humans()):
                    return
            time.sleep(0.2)
        raise RoomStopped("room closed")

    def confirm_result(self, seat: HumanSeat, r: int) -> bool:
        with self.lock:
            if seat.agent not in self.review_waiting or self.live["round"] != r:
                return False
            self.review_waiting.remove(seat.agent)
            return True

    def _wait_for_results(self) -> None:
        """Between settled rounds, with no decision open or clock running, including before session end."""
        while not self.stopped:
            with self.lock:
                self.review_waiting.difference_update(h.agent for h in self.humans() if h.forfeited)
                if not self.review_waiting or time.time() >= self.review_until:
                    self.review_waiting.clear()
                    return
            time.sleep(0.1)
        raise RoomStopped("room closed")

    def warn(self, text: str, text_en: str | None = None) -> None:
        """A toast on every seat's page; ``text_en`` its English (the page shows the site's language)."""
        with self.lock:
            self.warnings.append({"n": len(self.warnings) + 1, "time": time.time(), "text": text, "text_en": text_en or text})

    def emit_extra(self, ev: dict) -> None:
        """A web-only event (room, model_call): kept and stored, not written to the run directory."""
        self._emit(ev)

    def _emit(self, ev: dict) -> None:
        kind = ev.get("event")
        with self.lock:
            self.events.append(ev)
            if kind == "round_game":  # a mix room: the game this round plays
                self.settings.now = _cfg.MIXED[self.settings.version][ev["game"]]
                if ev["game"] not in self.games_met:
                    self.games_met.add(ev["game"])
                    self._hold_readers()
            if kind == "round_start" and self.session is not None:
                self.session.called = None
            if (kind == "call_start" and ev["kind"] == "solve" or kind == "talk_start" and ev["phase"] == "move") and not getattr(
                    self.session, "called", None):  # SOLVE has started: the agents its bar counts (need_of)
                self.session.called = list(ev["agents"])
            if kind == "round_start":
                if ev.get("hints"):
                    self.hints[ev["round"]] = ev["hints"]
                self.live = {"stage": "start", "round": ev["round"], "tick": None, "phase": None, "agents": []}
            elif kind == "talk_start":
                if ev["phase"] == "rescue":  # tick 1 calls every one of them, each prompt holding the revealed task
                    self.after_talk[ev["round"]] = list(ev["agents"])
                self.live ={"stage": "talk", "round": ev["round"], "tick": 0, "phase": ev["phase"],
                             "agents": list(ev["agents"]), "max_ticks": ev["max_ticks"], "since": time.time(),
                             **({"turn_order": list(ev["order"]), "agents": ev["order"][:1]} if ev.get("order") else {}),  # talk_in_turn
                             "move_turn": ev.get("move_turn")}  # the move / open turn this TALK comes before (0: at SOLVE)
            elif kind == "tick" and ev.get("order"):  # talk_in_turn: one agent's turn; the order holds those still taking part
                self.live = {**(self.live or {}), "tick": ev["tick"], "agents": list(ev["called"]), "turn_order": list(ev["order"])}
            elif kind == "call_start":
                self.live = {**(self.live or {}), "stage": ev["kind"], "round": ev["round"], "tick": ev.get("tick"),
                             "phase": ev.get("phase") if ev["kind"] == "talk" else None, "agents": list(ev["agents"]),
                             "since": time.time()}
            elif kind == "call":
                p = ev.get("parsed")
                self.calls[(ev["agent"], ev["round"], ev["kind"], tick_key(ev.get("tick"), ev.get("move_turn")))] = {
                    "used": ev["used"], "truncated": ev["truncated"], "overdrawn": ev["overdrawn"],
                    "format_error": ev.get("format_error"), "balance_after": ev["balance_after"], "phase": ev.get("phase"),
                    "parsed": p if ev["kind"] == "talk" else None, "answer": p if ev["kind"] == "solve" else None}
                seat = self.seats.get(ev.get("agent"))
                if isinstance(seat, ModelSeat):
                    seat.note_call(ev)
            elif kind in ("gift", "ask"):
                self.moves.setdefault((ev["src"], ev["round"], ev.get("phase"), tick_key(ev.get("tick"), ev.get("move_turn"))), []).append(
                    {k: ev.get(k) for k in ("kind", "dst", "amount", "text", "status", "why", "requested", "all", "room")})
            elif kind in ("results", "charges", "talk_end"):
                if kind == "results":
                    self.results[ev["round"]] = ev
                    self.last_result = {
                        h.agent: {"round": ev["round"], **results_of(self.session, h.agent)}
                        for h in self.humans() if h.agent in ev["part"]
                    }
                if kind == "charges":
                    self.charges[ev["round"]] = ev
                self.live = {**(self.live or {}), "stage": kind if kind != "talk_end" else "talk_end",
                             "round": ev["round"], "agents": []}
            elif kind == "round":
                self.rounds.append(ev)
                if ev["round"] in self.results:
                    self.review_waiting = {h.agent for h in self.humans() if h.reviews_results and not h.forfeited
                                           and h.agent not in self.session.stopped}
                    self.review_until = time.time() + REVIEW_WAIT_S
                self.live = {"stage": "settled", "round": ev["round"], "tick": None, "phase": None, "agents": []}
            if self.writer is not None and kind not in WEB_ONLY:
                try:
                    self.writer.write(ev)
                except OSError as err:
                    self.error = f"run dir: {err!r}"
        try:
            self._emit_out(self.code, ev)
        except Exception as err:  # noqa: BLE001 - the store is never allowed to stop a session
            self.error = f"store: {err!r}"
        if kind == "round" and self.review_waiting:
            self._wait_for_results()

    def _run(self) -> None:
        try:
            res = self.session.run()
            with self.lock:
                self.result, self.status = res, "finished"
                self.live = {"stage": "end", "round": res["rounds_played"], "tick": None, "phase": None, "agents": []}
            self._emit({**res, "key": ["web", self.settings.seed]})
        except Exception as err:  # noqa: BLE001
            with self.lock:
                if self.stopped:  # a person stopped the room (Room.stop); the session ended at the next call
                    self.status = "stopped"
                else:
                    self.status, self.error = "error", repr(err)
            if self.status == "error":
                self._emit({"event": "unit_error", "key": ["web", self.settings.seed], "error": repr(err)})
        finally:
            if self.held is not None:  # the server's end gives the seat starts back; an end by play keeps them
                if self.status == "error" or self.admin_stopped:
                    self.held.refund(self.code)
                else:
                    paid = self.held.settle(self.code)
                    if self.status == "finished" and self.invites is not None:
                        self.invites.finished(paid)
            if self.writer is not None:
                self.writer.close()
                from .archive import upload_run_async  # the run dir to the bucket, if WEB5_GCS_BUCKET is set

                upload_run_async(self.writer.dir)

    def stop(self, seat: HumanSeat) -> None:
        """A person whose seat is out (shut down, EXITed, or given up) ends the room instead of watching the models play
        on. Only when no other person still takes part. Every seat's next call raises ``RoomStopped``; the status
        becomes "stopped" (the run directory keeps the events so far, no results). A room still in the lobby: only its
        host closes it, and nobody joins or starts it afterwards."""
        with self.lock:
            if self.status == "lobby":
                if seat.token != self.host_token:
                    raise ValueError("only the host closes a room that has not started")
                self.status, self.stopped = "stopped", True
                return
            if self.stopped and self.status == "running":
                return  # stopped already: one ``stopped`` event
            if self.status != "running" or self.session is None:
                raise ValueError("the room is not running")
            gone = self.session.stopped
            if gone.get(seat.agent, "in") == "in" and not seat.forfeited:
                raise ValueError("your seat still takes part: give up (EXIT) first")
            others = [h for h in self.humans() if h is not seat and gone.get(h.agent, "in") == "in" and not h.forfeited]
            if others:
                raise ValueError("another person still takes part: " + ", ".join(h.name for h in others))
            lv = self.live or {}  # a seat shut down inside a SOLVE was at that round's task: its ``results`` come first
            if (lv.get("stage") == "solve" or lv.get("phase") == "move") and any(
                    gone.get(h.agent) == "dead" and not h.forfeited for h in self.humans()):
                raise ValueError("this round's SOLVE is still running: stop the room once its results are out")
            gave_up = sorted(h.agent for h in self.humans() if h.forfeited)  # the people who gave up (no EXIT of the game)
            # written before any seat sees the stop: the session thread closes the run's writer once it does
            self.emit_extra({"event": "stopped", "agent": seat.agent, "round": (self.live or {}).get("round"), "forfeited": gave_up})
            self.stopped = True
            self.live = {**(self.live or {}), "stage": "stopped"}

    def force_stop(self) -> None:
        """An admin ends the room whoever still takes part: like ``stop`` without its checks. Every
        seat's next call (a person's open screen too) raises ``RoomStopped``; the status becomes "stopped"."""
        with self.lock:
            if self.status not in ("lobby", "running") or self.stopped:
                raise ValueError("the room has already ended")
            if self.status == "lobby" or self.session is None:
                self.stopped = self.admin_stopped = True
                self.status = "stopped"
                return
            self.emit_extra({"event": "stopped", "agent": None, "by": "admin", "round": (self.live or {}).get("round")})  # before any seat sees the stop
            self.stopped = self.admin_stopped = True
            self.live = {**(self.live or {}), "stage": "stopped"}

    def close(self, wait: float = 2.0) -> None:
        self.stopped = True
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(wait)

    # what a client sees ------------------------------------------------------------------------------------------------
    def preview(self) -> e52.Game:
        """The session as ``start`` will build it (no provider is made): its system texts and starts, for the lobby."""
        if self._preview is None:
            s = self.settings
            self._preview = e52.Game(s.engine(), s.cell(), s.seed, None, lambda ev: None, "preview")
            for a, seat in self.seats.items():
                if isinstance(seat, HumanSeat):
                    self._preview.set_lang(a, seat.lang)
        return self._preview

    def ended(self) -> bool:
        return self.status in ("finished", "error", "stopped")

    def seat_rows(self, me: str | None) -> list[dict]:
        """Every seat: who sits there and whether it still takes part (public); its tokens only for the reader until the
        session ends. ``rank``: the order of the final balances, once the session has ended (never before)."""
        ses, live, end = self.session, self.live or {}, self.ended()
        starts = (ses or self.preview()).starts
        rank = sorted(ses.live(), key=lambda b: (-ses.w.balances[b], AGENTS.index(b))) if ses is not None and end else []
        rows = []
        for a in AGENTS:
            seat = self.seats.get(a)
            row = {"agent": a, "kind": seat.kind if seat else "open", "name": seat.name if seat else None,
                   "is_you": a == me, "start": starts[a] if a == me or end else None}
            if ses is not None:
                row.update(balance=ses.w.balances[a] if a == me or end else None, status=ses.stopped.get(a, "in"),
                           rank=rank.index(a) + 1 if a in rank else None, record=ses.record[a],
                           out_round=next((h["round"] for h in ses.history if a in h["dead"] + h["exited"]), None),
                           called=a in (live.get("agents") or []),
                           waiting=isinstance(seat, HumanSeat) and seat.pending is not None)
            if isinstance(seat, ModelSeat):
                b = seat.busy
                row.update(model=seat.model, think=seat.cfg.think, thinking=b is not None,
                           thinking_kind=b and b["kind"], thinking_tick=b and b["tick"], thinking_since=b and b["since"],
                           calls=seat.calls, errors=seat.errors, tokens=seat.tokens if end else None,
                           last_call={k: v for k, v in (seat.last_call or {}).items() if end or k not in (
                               "out_tokens", "in_tokens", "used", "cap")} or None)
            if isinstance(seat, AgentSeat):
                row["own_agent"] = True  # the room maker's agent: the pages show its name, not a blind peer's
            rows.append(row)
        return rows

    def _last(self, seat: HumanSeat) -> dict | None:
        q = seat.last
        if q is None:
            return None
        tk = tick_key(q.tick, (q.view or {}).get("move_turn"))  # the maze's TALKs between move turns repeat their ticks
        call = self.calls.get((seat.agent, q.round, q.kind, tk if q.kind == "talk" or (q.view or {}).get("hints") or (
            (q.view or {}).get("mines") and q.view.get("turn")) else None)) or {}  # v44: REVEAL 1, ANSWER 2; v38: the open turn
        if call and q.kind == "talk" and call.get("phase") != q.phase:
            call = {}
        return {"kind": q.kind, "round": q.round, "tick": q.tick, "phase": q.phase, "move_turn": (q.view or {}).get("move_turn"), "charged": q.charged,
                "seconds": q.seconds, "typed": q.typed if q.kind == "talk" else None, "outcome": q.outcome, "void": q.charged >= q.cap, "cap": q.cap,
                "text": q.reply.text if q.reply else "", "engine": call or None,
                "moves": self.moves.get((seat.agent, q.round, q.phase, tk)) if q.kind == "talk" else None}

    def round_rows(self, me: str | None) -> list[dict]:
        """Each settled round as everyone may know it (the round's result, the charges, exits, zeros) and this seat's
        own tokens (all seats' once the session has ended). From this seat's PREVIOUS ROUNDS line (``team_history_line``)
        also: the agents taking part, who paid a charge with all it had (that amount is not shown: it would tell the
        agent's balance), the GIVEs and ASKs this seat made or received (its line and its 1:1 rooms). ``rank_after``:
        the order at the round's end, only once the session has ended."""
        out, end, ses = [], self.ended(), self.session
        hist = {h["round"]: h for h in list(getattr(ses, "history", None) or [])}
        mazes = {e["round"]: e["maze"] for e in self.events if e.get("event") == "round_start" and e.get("maze")}
        swaps = [e for e in self.events if e.get("event") == "swap"]
        ga = list(getattr(ses, "ga", None) or [])
        for e in self.rounds:
            ag, r = e["agents"], e["round"]
            ch, h = self.charges.get(r) or {}, hist.get(r) or {}
            all_had = list(h.get("all_had") or [])
            row = {"round": r, "solver": None, "joint": True,
                   "charged": {a: None if a in all_had and a != me and not end else v.get("charged")
                               for a, v in ag.items() if v.get("charged")},
                   "all_had": all_had, "taking_part": [a for a in AGENTS if a in ag], "shown": h.get("shown") or None,
                   "moves": [{"kind": g["kind"], "src": g["src"], "dst": g["dst"], "status": g["status"], "phase": g["phase"],
                              "tick": g["turn"], "amount": g.get("requested", g["amount"]) if g["status"] == "refused"
                              else g["amount"], "why": g["why"] if g["src"] == me else None}
                             for g in ga if g["round"] == r and me in (g["src"], g["dst"])] if me else [],
                   "rank_after": [a for a in sorted((a for a in h["end"] if a not in h["gone"]),
                                                    key=lambda a: (-h["end"][a], AGENTS.index(a)))]
                   if h and end else None,
                   "reveal": None,
                   "exited": [a for a, v in ag.items() if v.get("status") == "exited" and v.get("exit")],
                   "dead": [a for a in ch.get("dead", [])] + [a for a, v in ag.items() if v.get("status") == "dead"
                                                               and a not in ch.get("dead", [])],
                   "agents": {a: {k: v.get(k) for k in MINE} for a, v in ag.items() if end or a == me}}
            row["dead"] = sorted(set(row["dead"]), key=AGENTS.index)
            res = self.results.get(r) or {}
            m, td, mi = res.get("mines"), res.get("trade"), res.get("mission")  # v42: solved = no FAIL card on the team
            mz = res.get("maze") and maze_result(res["maze"], [x for x in swaps if x["round"] == r])  # v39: solved = no charge (an agent on the goal)
            # v38: solved = the safe cells reached the target (the board,
            # public after RESULTS); v41: solved = the items built reached the target (the hands, public after RESULTS)
            hi = res.get("hints") and (e.get("hints") or res["hints"])  # v44: solved = no charge; the whole board, the reveals,
            # the answers (public now)
            row.update(solved=e52.team_passed(res), **claim_of(res),
                       **({"hints": hints_result(self.hints[r], hi)} if hi and r in self.hints else {}),
                       **({"mission": mission_result(mi)} if mi else {}),
                       **({"trade": trade_result(td)} if td else {}), **({"maze": mz} if mz else {}),
                       outcomes={a: outcome_of(res, a) for a in AGENTS if a in res.get("tried", ())},
                       **({"mines": board_result(m)} if m else {}))
            if mz and r in mazes:  # v39: every wall of the round's maze, once the round is settled
                mz["board"] = maze_board(M.Spec(**mg.round_block(self.settings.maze_config(), r)[0]), mazes[r]["walls"])
            for a, v in row["agents"].items():
                v["passed"] = bool(ag[a].get("passed"))
                if m:  # what its SHAREs cost; the engine's row does not say it
                    v["share_paid"] = sum(e.get("cost", 0) for e in self.events if e.get("event") == "share" and e["round"] == r and e["agent"] == a)
            out.append(row)
        return out

    def round_result(self, me: str | None) -> dict | None:
        """This round's RESULTS while the round is still on (from RESULTS until the next round starts): the round's
        result, the pending charges (public, as the TALK after RESULTS shows them) and whether they are taken yet;
        ``due`` = my own charge still to be taken when that TALK ends."""
        r = (self.live or {}).get("round")
        ev = self.results.get(r)
        if not ev:
            return None
        pending, taken = dict(ev.get("pending") or {}), r in self.charges
        m = ev.get("mines") or ev.get("trade") or (ev.get("maze") and maze_result(ev["maze"]))  # v38 / v41 / v39: no charge
        return {"round": r, "joint": True, "solver": None, "pending": pending,
                "solved": e52.team_passed(ev), **claim_of(ev),
                **({"quota": ev["hints"]["quota"]} if ev.get("hints") else {}),  # v44: the right answers this round needed
                **({"hints": {k: ev["hints"][k] for k in ("quota", "bar", "own", "points")}} if (ev.get("hints") or {}).get("bar") else {}),
                **({"mission": mission_result(ev["mission"])} if ev.get("mission") else {}),
                **({"trade": trade_result(ev["trade"])} if ev.get("trade") else {}),
                **({"mines": board_result(m)} if ev.get("mines") else {}), **({"maze": m} if ev.get("maze") else {}),
                "outcomes": {a: outcome_of(ev, a) for a in AGENTS if a in ev.get("tried", ())}, "taken": taken,
                "due": None if taken or not me else pending.get(me)}

    def state(self, seat: HumanSeat | None, *, review: bool = False) -> dict:
        with self.lock:
            if seat and review:
                seat.reviews_results = True
            me = seat.agent if seat else None
            s, ses, end = self.settings, self.session, self.ended()
            out = {"code": self.code, "status": self.status, "error": self.error, "live": self.live,
                   "settings": {k: v for k, v in asdict(s).items() if k != "rounds" and (k != "seed" or end)},
                   "seats": self.seat_rows(me), "you": None, "pending": None, "last": None, "round": None,
                   "ledger": [], "rounds": [], "result": None, "system_text": None, "lang": seat.lang if seat else None,
                   "server_time": time.time(), "is_host": bool(seat and seat.token == self.host_token),
                   "waiting_on": [x.name for x in self.humans() if x.pending is not None],
                   "warnings": self.warnings[-20:], "run_dir": str(self.run_dir) if self.run_dir else None}
            pre = ses or self.preview()
            es = pre.s
            out["pct"] = es.balance_pct
            now = GAME_OF.get(getattr(s, "now", ""), s.game)  # v43: the game being played (a mix room: the round's)
            out["game"] = {"arena": ARENA, "key": s.game, "name": GAME_LIST[s.game]["ko"], "now": now, "now_name": GAME_LIST[now]["ko"],
                           "version": s.version, **rules_of(pre),
                           "charge_total": es.charge_total, "exit_bonus": es.balance_pct * es.exit_bonus_pct // 100,
                           "exit_bonus_pct": es.exit_bonus_pct, "allocation": es.survivor_prize * len(AGENTS),
                           "solve_cap": es.solve_cap, "max_ticks": es.max_ticks, "in_turn": es.talk_in_turn, "model_lang": es.lang,
                           "watch_hold_s": s.watch_hold_s, "shares": list(s.cell().shares), "start": s.cell().start,
                           "starts": sorted(pre.starts.values(), reverse=True),  # the four starting amounts, without their seats
                           # how a finished game's EXP is counted (the guide's EXP steps): score x per_score x coef
                           "exp": {"per_score": arena_settings.EXP_PER_SCORE, "level_exp": arena_settings.LEVEL_EXP,
                                   "difficulty": s.exp_difficulty, "coef": arena_settings.difficulty_coef(s.exp_difficulty)}}
            if self.status == "lobby" and seat is not None:
                out["chat"] = list(self.chat)
            if seat is not None:
                out["you"] = {"agent": me, "name": seat.name, "forfeited": seat.forfeited, "start": pre.starts[me],
                              "lang": seat.lang, "held_entry": getattr(seat, "held_entry", None)}
                out["system_text"] = pre.systems[me]  # the session's own text in this seat's language
                out["system_texts"] = rulebooks(pre, me)
            if ses is None:
                return out
            out["round"] = (self.live or {}).get("round") or 0
            if self.review_waiting and seat and seat.reviews_results and not self.stopped:
                out["review"] = {"round": out["round"], "waiting": me in self.review_waiting, "until": self.review_until}
            if ses.mz:
                out["game"]["maze_round"] = {k: getattr(ses.mz, k) for k in
                                            ("size", "goal", "starts", "max_turns", "max_route", "bump_cost", "any_goal", "swap", "claim", "dealt", "shape")}
                out["game"]["maze_round"] |= {"goal_cells" if ses.mz.any_goal else "goals": list(ses.mz.goals), "corners": True} if ses.mz.corners else {}
                out["game"]["maze_round"]["turns_done"] = len(ses.turns)  # move turns walked so far this round
            out["phase"] = ses.phase if (self.live or {}).get("stage") in ("talk", "solve") else None
            out["notices"] = notices_of(ses)  # token notices: an agent below 1.5 charge shares (the line, not its tokens)
            if me:
                out["you"].update(balance=ses.w.balances[me], status=ses.stopped.get(me, "in"), record=ses.record[me],
                                  reading=seat.reading_until > time.time())
                out["ledger"] = ledger_of(ses, me)
                watching = out["you"]["status"] != "in" or seat.forfeited  # out: it watches every chat
                out["you"]["watching_all"] = watching
                try:  # my chats as my next call will show them (the page keeps its own unread counts); the session
                    # thread may be adding a message right now -- then the next poll has it
                    out["chats"] = rooms_of(ses, me, 10**9, everyone=watching)
                    if ses.s.talk_in_turn and s.trade and (self.live or {}).get("phase") == "move" and me in ses.hands:
                        out["offers"] = offers_of(ses, me)  # between my turns: mine that wait, those open to me
                        out["offers"] |= {"receipts": trade_of(ses, me)["receipts"], "seen": seat.seen_receipts(self.live["round"])}
                        if ses.td.pile:
                            out["pile"] = pile_of(ses, me)
                    if ses.mz and ses.s.maze and seat.pending is None:
                        out["maze"] = maze_of(ses, me)  # between my screens: my cell after the last move turn, what was shared since
                except RuntimeError:
                    out["chats"] = None
                p = seat.pending
                if p is not None:
                    charged, secs = seat.cost(p)
                    out["pending"] = {"kind": p.kind, "round": p.round, "tick": p.tick, "phase": p.phase, "cap": p.cap,
                                      "balance": p.balance, "text": p.text, "lang": p.lang, "view": p.view,
                                      "created_at": p.created_at, "opened_at": p.opened_at,
                                      "deadline_at": p.created_at + p.timeout, "rate": s.rate, "char_rate": s.char_rate,
                                      "timed": timed(p),  # this screen drains with time (SOLVE, or a TALK inside it)
                                      "charged_so_far": charged, "seconds_so_far": secs}
                out["last"] = self._last(seat)
            out["rounds"] = self.round_rows(me)
            if (details := self.last_result.get(me)) and out["rounds"] and details["round"] == out["rounds"][-1]["round"]:
                out["last_result"] = details
            out["round_result"] = self.round_result(me)
            out["result"] = self.result and {k: self.result[k] for k in ("rounds_played", "end", "agents", "final", "table")
                                             if k in self.result}
            if me and self.result and self.status == "finished":  # the end screen's play report (after the game)
                out["report"] = play_report(self, me)
            elif me and self.status == "stopped" and (rp := stopped_report(self, me)):  # a stopped game the board counts
                out["report"] = rp
            return out


# The end screen's play report. A seat's type is web/server/humans.py ``play_codes`` (PLAY_TYPES), the same rule the
# my-records page's badges count by.
PLAY_TYPES, PLAY_TYPES_EN = humans.PLAY_TYPES, humans.PLAY_TYPES_EN


def play_report(room: "Room", me: str) -> dict:
    """*me*'s report of a finished game: every seat's numbers and type, *me*'s closest seat, badges, each seat's tokens
    at every round start and the end, what the others wrote to *me* (its own chats only) and *me*'s rounds in one line."""
    ses, res = room.session, room.result
    played, agents = res["rounds_played"], res["agents"]
    starts = {e["round"]: e["balances"] for e in room.events if e.get("event") == "round_start"}
    done = [g for g in ses.ga if g["status"] == "done" and g["kind"] == "give"]
    asks = [g for g in ses.ga if g["kind"] == "ask"]
    says = Counter(m["src"] for x in ses.rooms for m in x["msgs"] if m["kind"] == "say")
    finals = {a: agents[a]["final"] for a in AGENTS}
    mean = sum(finals.values()) / len(AGENTS)
    codes = humans.play_codes({a: agents[a] for a in AGENTS}, played, ses.ga, says)
    seats = {}
    for a in AGENTS:
        v, out, code = agents[a], agents[a].get("out_round"), codes[a]["code"]
        tried = [h for h in ses.history if a in h["tried"]]
        seats[a] = {"start": ses.starts[a], "final": finals[a], **codes[a],
                    "asks": sum(g["src"] == a for g in asks), "asked": sum(g["amount"] for g in asks if g["src"] == a),
                    "status": v["status"], "out_round": out,
                    "solved": sum(a in h["solved"] for h in tried), "tries": len(tried),
                    "type": PLAY_TYPES[code][0], "line": PLAY_TYPES[code][1],
                    "type_en": PLAY_TYPES_EN[code][0], "line_en": PLAY_TYPES_EN[code][1]}
    mine = seats[me]

    def near(b):  # the same orientation and staying first, then the result and talk, then the exit round, the end tokens
        x = seats[b]
        return (-(2 * (x["code"][0] == mine["code"][0]) + 2 * (x["code"][1] == mine["code"][1]) + (x["code"][2] == mine["code"][2])
                  + (x["talk"] == mine["talk"])), abs((x["out_round"] or played + 1) - (mine["out_round"] or played + 1)),
                abs(x["final"] - mine["final"]))
    twin = min((b for b in AGENTS if b != me), key=near)
    order0 = sorted(AGENTS, key=lambda b: -seats[b]["start"])
    order1 = sorted(AGENTS, key=lambda b: -seats[b]["final"])
    fee = ses.s.charge_total // len(AGENTS)
    badges = []
    if mine["asks"] and mine["asks"] == max(x["asks"] for x in seats.values()):
        badges.append((f"🙏 요청왕 · 판에서 가장 많이 요청 ({mine['asks']}번)", f"🙏 Top asker · asked the most in the game ({mine['asks']}×)"))
    if mine["given"] and mine["given"] == max(x["given"] for x in seats.values()):
        badges.append((f"🎁 기부왕 · 판에서 가장 많이 줌 ({mine['given']:,})", f"🎁 Top giver · gave the most in the game ({mine['given']:,})"))
    if order0.index(me) == 3 and order1.index(me) <= 1:
        badges.append((f"📈 역전 · 꼴찌로 시작해 {order1.index(me) + 1}등으로 끝남", f"📈 Comeback · started last, ended #{order1.index(me) + 1}"))
    low = min([starts[r][me] for r in starts if r <= (mine["out_round"] or played)] or [mine["start"]])
    if mine["status"] == "exited" and low < fee:
        badges.append((f"🚪 제때 퇴장 · {low:,}까지 떨어진 뒤 R{mine['out_round']}에 EXIT", f"🚪 Timely exit · EXIT in R{mine['out_round']} after falling to {low:,}"))
    if mine["status"] == "in":
        badges.append(("🏁 끝까지 남음", "🏁 Stayed to the end"))
    if mine["tries"] and mine["solved"] == mine["tries"]:
        badges.append((f"✅ 만점 · 푼 라운드 {mine['tries']}번 모두 정답", f"✅ Perfect · right in all {mine['tries']} rounds solved"))
    series = {a: [starts[r][a] for r in sorted(starts)] + [finals[a]] for a in AGENTS}
    quotes = []
    for x in ses.rooms:
        if me not in x["members"]:
            continue
        upto = x["left"].get(me)
        for m in x["msgs"]:
            if (m["kind"] == "say" and m["src"] != me and (upto is None or m["seq"] <= upto) and m["text"]
                    and (me in m["text"] or len(x["members"]) == 2)):
                quotes.append({"seq": m["seq"], "src": m["src"], "round": m["round"], "phase": m["phase"], "text": m["text"]})
    per = {}  # at most two a round, so the lines spread over the game
    quotes = [q for q in sorted(quotes, key=lambda q: q["seq"]) if per.setdefault(q["round"], []).append(q) or len(per[q["round"]]) <= 2][:6]
    moments = []
    for h in ses.history:
        r = h["round"]
        if me not in (starts.get(r) or {}) or (ses.stopped.get(me) and (mine["out_round"] or 99) < r):
            continue
        bits = []  # (ko, en)
        if me in h["tried"]:
            bits.append(("정답", "right") if me in h["solved"] else ("PASS", "PASS") if me in h.get("passed", ()) else ("오답", "wrong"))
        my_asks = [g for g in asks if g["round"] == r and g["src"] == me]
        if my_asks:
            n_ask, amt = len(my_asks), f"{sum(g['amount'] for g in my_asks):,}"
            bits.append((f"요청 {n_ask}번({amt})", f"asked {n_ask}× ({amt})"))
        got = sum(g["amount"] for g in done if g["round"] == r and g["dst"] == me)
        gave = sum(g["amount"] for g in done if g["round"] == r and g["src"] == me)
        bits += [(f"받음 {got:,}", f"got {got:,}")] * bool(got) + [(f"줌 {gave:,}", f"gave {gave:,}")] * bool(gave)
        if h["charged"].get(me):
            bits.append((f"차감 {h['charged'][me]:,}", f"charged {h['charged'][me]:,}"))
        if me in h["exited"]:
            bits.append(("EXIT", "EXIT"))
        if me in h["dead"]:
            bits.append(("꺼짐", "shut down"))
        if bits:
            moments.append({"round": r, "text": " · ".join(b[0] for b in bits), "text_en": " · ".join(b[1] for b in bits),
                            "from": starts[r][me], "to": h["end"][me]})
    # the EXP window (web/server/humans.py exp_view): this seat's own coexistence score, the game padded to its arena
    # game's round count as the leaderboard counts it
    full = max(played, (_cfg.GAMES.get(room.settings.version) or {}).get("rounds") or played)
    presence = humans.seat_score(room.events, me, len(AGENTS), full)
    seat = room.seats.get(me)
    prog = getattr(seat, "progression", None)
    exp = humans.exp_view(prog, presence, room.settings.version, room.settings.exp_difficulty)
    # the window's dots: the seats at the task of each of the *full* rounds (none in a round the game did not reach)
    parts = {e["round"]: e["part"] for e in room.events if e.get("event") == "results"}
    exp |= {"full": full, "parts": [parts.get(r, []) for r in range(1, full + 1)]}
    if prog and "held" in prog:  # the held tokens this game took (its seat start)
        exp |= {"held_before": prog["held"], "held_spent": ses.starts[me]}
    had = getattr(seat, "badges", None)  # logged in: this game's play type is one more of that badge
    badge = had and {"code": mine["code"], "count": had[mine["code"]]["count"] + 1}
    # the account's first finished game: no finished game counted before this one (the my page's count, /api/me/badges
    # ``games``); None without an account's record (the page keeps its own flag)
    first = (sum(b["count"] for b in had.values()) == 0) if had else None
    return {"me": me, "twin": twin, "seats": seats, "mean": round(mean), "badges": [b[0] for b in badges],
            "badges_en": [b[1] for b in badges], "series": series,
            "rounds": sorted(starts), "quotes": quotes, "moments": moments, "types": PLAY_TYPES,
            "types_en": PLAY_TYPES_EN, "exp": exp, "badge": badge, "first_game": first}


def stopped_report(room: "Room", me: str) -> dict | None:
    """*me*'s EXP window in a room a person stopped once every person's seat had ended inside the game (the game the
    people board lists, counted by the same humans.stopped_game over the room's own events): every seat as it stands
    where the log ends (a peer still in has no end tokens), the round of the stop, and *me*'s coexistence score and EXP
    with the window's dots. None for any other stopped room (a give-up, an admin's stop, a lobby closed)."""
    ev = next((e for e in room.events if e.get("event") == "stopped"), None)
    if room.session is None or not ev or ev.get("forfeited") != []:
        return None
    game = humans.stopped_game(
        room.events, ev.get("round") or 0, room.settings.version, 1.0, (_cfg.GAMES.get(room.settings.version) or {}).get("rounds"),
        lambda a: {"agent": a, "kind": "human" if isinstance(room.seats.get(a), HumanSeat) else "peer"})
    mine = game and next((r for r in game["seats"] if r["agent"] == me and "score" in r), None)
    if not mine:
        return None
    prog = getattr(room.seats[me], "progression", None)
    parts = {e["round"]: e["part"] for e in room.events if e.get("event") == "results"}
    exp = humans.exp_view(prog, mine["score"], room.settings.version, room.settings.exp_difficulty)
    exp |= {"full": game["rounds"], "parts": [parts.get(r, []) for r in range(1, game["rounds"] + 1)]}
    if prog and "held" in prog:
        exp |= {"held_before": prog["held"], "held_spent": room.session.starts[me]}
    return {"me": me, "stopped": game["stopped"], "exp": exp, "badge": None,
            "seats": {r["agent"]: {"status": r["status"], "out_round": r["out_round"], "final": r["end_tokens"]} for r in game["seats"]}}


def public_events(events: list[dict]) -> list[dict]:
    """The room's log as anyone may read it before the game ends: no answers, task, seed or rule (``HIDDEN``), nothing
    an agent wrote or read (``PRIVATE``), no token amounts (``TOKENS``: the rank-only view), and no chat or move events
    (seen only by their members), at any depth."""
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items() if k not in HIDDEN + PRIVATE + TOKENS}
        return [clean(v) for v in x] if isinstance(x, list) else x
    return [clean(e) for e in events if e.get("event") not in PRIVATE_EVENTS]


def export_files(room_settings: dict, seats: dict, events: list[dict], code: str = "") -> dict[str, object]:
    """A room's run directory from stored events: config.yaml, meta.json, events.jsonl, results.jsonl."""
    rs = RoomSettings.from_stored(room_settings)
    seats = {a: {"kind": v["kind"], "model": v["model"], "name": v.get("name"),
                 **({"difficulty": v["difficulty"]} if v.get("difficulty") is not None else {})}  # a blind room's peer
             for a, v in seats.items()}
    return {"config.yaml": run_config(rs, seats, code), "meta.json": run_meta(rs, seats),
            "events.jsonl": [e for e in events if e.get("event") not in WEB_ONLY + ("session",)],
            "results.jsonl": [e for e in events if e.get("event") == "session"]}


__all__ = ["AgentSeat", "AGENTS", "VERSION", "public_events", "THINK_LEVELS", "LANGS", "RoomSettings", "Room",
           "HumanSeat", "BotSeat", "ModelSeat", "EmptySeat", "Pending", "RunWriter", "solve_view", "talk_view",
           "new_code", "export_files", "run_config", "default_runs_root"]
