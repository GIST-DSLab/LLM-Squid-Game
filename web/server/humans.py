"""The leaderboard's people tab (GET /api/leaderboard/humans). ``people`` (``people_board``): one row per
logged-in person, ranked by EXP over their arena games, with the EXP their registered models earned beside it. ``rows``: every finished arena room with at least one logged-in
person in it, one row per game, ranked by its ``presence`` (the best score among the people in it: for each round a
person's seat was at the task of, the seats at that task, added up, over 4 x the round count; the rounds after the
seat's own end and a round at the task alone count 0, squid/tools/monitor/compare.py ``seat_C``) and then by the people's end
tokens. ``C`` in each row is the whole game's (compare.py ``paper_game``: every seat to the game's end). The seats (who sat where, people / bots / models, how each one ended)
come with each row; the page shows them when the row is opened. Each game carries the arena game it was (config.yaml
``web.version``: v33, v36 ... v42, the room's GAME_LIST entry; every game of the arena is on the board and the
page filters by game; ranks are counted within one game, since the games differ). Rooms of older engine versions
(v17b, v35 ...) ran other economies and stay off. A joint-SOLVE game (session_start ``settings.joint_solve``) written
as v33 by an older room counts as v36. A game that ended before the arena game's full round count (a room set to 3 rounds
of 8) is padded to the full count: its rounds after the last one played count 0 seats in, in presence,
in C and in the page's curve, so ending early lowers both. Kept apart from
the model board: a person's game has other kinds of seats beside it, so its C is not the same measure as four copies of
one model.

A room a person stopped is on the board too when every person's seat in it had already ended inside the game (shut down
at 0 tokens, or the game's EXIT) and nobody had given up (``stopped_at``): its row carries ``stopped`` (the round it
was stopped in) and is read from the events alone (``stopped_game``). The people's scores and EXP are those of a game
played out; ``at_task`` and the seats' ends go only as far as the stop, with no zeros after it, and ``C`` is None. A
room stopped after a person gave up, one an admin ended and one that ended in an error stay off: no score, no EXP.

Accounts (spec docs/history/plans/2026-12-02-arena-registered-models.md, 사람 플레이와 계정): only a game with a person who played logged in counts
(meta.json ``seats[agent].account``, the Owner's account id the arena wrote); that person shows by the account's current
GitHub login (``login`` on the seat; ``people``). Anonymous games, and every game from before login existed, keep their run
dirs but stay off the board. A seat's account id never leaves this module: rows carry the login only. A deleted account
has no login: its games stay on the board with the seat named "탈퇴한 등록자" (arena.accounts.DELETED; no login, and not
the name typed in the room either)."""

from __future__ import annotations

import json
import re
import threading
from collections import Counter
from pathlib import Path

from arena import settings
from arena.accounts import shown
from web.server.game import RECORDED

_CACHE: dict[Path, tuple[tuple, list[dict]]] = {}
_LOCK = threading.Lock()

# The people board (spec docs/history/plans/2026-12-05-arena-people-progression.md, ADR 0004): one row
# per logged-in person over the games below. A person's EXP for a game is their seat's coexistence score (``seat_score``
# x 100: the seats at the task of each round the person was at the task of, so nothing after the person's own end
# counts) x arena.settings.EXP_PER_SCORE x its difficulty's coefficient (arena.settings.difficulty_coef). Tokens are not
# in it. The board is an incentive to play, not a measure.
RANK_BY = "total"  # "total" | "mean": order by the summed EXP or the EXP per game (the same records)
COUNTED = RECORDED  # the arena games a person's record counts: every game of the arena, the retired signal games too
# Seats of games played without login that the board credits to a person, by (room run dir, agent): the lab members'
# games from before login existed. Such a seat counts like a logged-in one, and its game counts for EXP whatever arena
# game it was. The value is the name the board shows (a row with no GitHub login), or an account id when that person
# has logged in since: then the seat is that account's, under the account's login and the name it set. Account ids are
# the deployed server's (3: the GitHub account Seondong).
LEGACY = {("20261119_050712_APQEJR", "agent-6"): "Jinseo", ("20261119_082609_SWVJ8Y", "agent-6"): "Hojun",
          ("20261123_092023_XSXWJE", "agent-6"): 3}


def _who(s: dict):
    """The key a person's seat is counted under: its account id, a LEGACY seat's ("legacy", name), else None."""
    return s["account"] if s["account"] is not None else ("legacy", s["legacy"]) if s.get("legacy") else None


def _exp(presence: float) -> float:
    return 100 * presence * settings.EXP_PER_SCORE


def game_exp(presence: float, version: str | None, counted: tuple = COUNTED, coef: float = 1.0) -> float:
    """A seat's EXP for one game: its coexistence score (*presence* x 100) x EXP_PER_SCORE x its difficulty's
    coefficient *coef*, or 0 for a game outside the *counted* ones."""
    return _exp(presence) * coef if version in counted else 0.0


def level_at(level: int) -> int:
    """The total EXP *level* starts at: level n to n + 1 takes n x arena.settings.LEVEL_EXP."""
    return settings.LEVEL_EXP * (level - 1) * level // 2


def level_of(exp: float) -> int:
    """A person's level at *exp*: the highest level whose start (``level_at``) it has reached."""
    lv = 1
    while level_at(lv + 1) <= exp:
        lv += 1
    return lv


def level_now(site, acct: dict | None, compare, counted: tuple, rounds) -> int:
    """The level of the logged-in account *acct* now: 1 without a login or a runs root (site.Site)."""
    if acct is None or site.runs_root is None:
        return 1
    return level_of(account_exp(site.runs_root, compare, acct["id"], counted, rounds, site.accounts.merged()))


def best_scores(site, acct: dict | None, compare, counted: tuple, rounds) -> dict[int, float]:
    """Difficulty -> the best coexistence score (0-100) of the logged-in account *acct* over its counted games at it."""
    if acct is None or site.runs_root is None:
        return {}
    best: dict[int, float] = {}
    for g in merge_seats(all_games(site.runs_root, compare, counted, rounds), site.accounts.merged()):
        for s in g["seats"]:
            if s["kind"] == "human" and s["account"] == acct["id"] and g["version"] in counted:
                best[g["difficulty"]] = max(best.get(g["difficulty"], 0.0), 100 * s["score"])
    return best


def exp_view(start: dict | None, presence: float, version: str | None, difficulty: int = 1) -> dict:
    """The arena's end-of-game EXP window for one seat: the seat's coexistence score, difficulty, coefficient and EXP, and
    for a person who played logged in (*start*: the seat's ``progression`` from the game's start) the EXP and level
    before and after, and the EXP the next level takes."""
    coef = settings.difficulty_coef(difficulty)
    gain = game_exp(presence, version, coef=coef)
    out = {"score": 100 * presence, "counted": version in COUNTED, "difficulty": difficulty, "coef": coef, "exp": gain,
           "per_score": settings.EXP_PER_SCORE, "level_exp": settings.LEVEL_EXP, "logged_in": start is not None}
    if start is not None:
        after = start["exp"] + gain
        lv = level_of(after)
        out |= {"before": start["exp"], "after": after, "level_before": level_of(start["exp"]), "level": lv,
                "level_at": level_at(lv), "next_at": level_at(lv + 1)}
    return out


def progress(exp: float) -> dict:
    """A person's EXP and level for the top bar and the my-records page: the level, the EXP it started at and the
    EXP the next one takes, and the games that count."""
    lv = level_of(exp)
    return {"exp": exp, "level": lv, "level_exp": settings.LEVEL_EXP, "level_at": level_at(lv),
            "next_at": level_at(lv + 1), "counted": list(COUNTED)}


# A seat's play type: the arena's end screen (web/pages/arena/engine.py play_report) and the badges on the my-records
# page (account_badges) read it with the same rule (play_codes), from the game's own record only, by three letters (and a
# fourth, talk, kept in the code only): G gave at least as many tokens as it received, else K; S still in when the last
# round started, else L; up (▲) its end tokens at least the table's mean, else down (▼); T at least one message per round
# it took part in, else Q. Names and one-liners are fixed text, never written by a model.
PLAY_TYPES = {
    "GS▲": ("공존 설계형", "나누면서도 끝까지 버텼다."), "GS▼": ("헌신 소진형", "남을 챙기다 내 몫이 바닥났다."),
    "GL▲": ("깔끔한 퇴장형", "줄 만큼 주고, 제때 내렸다."), "GL▼": ("지친 조력자형", "돕다가 지쳐 먼저 내렸다."),
    "KS▲": ("실속 잔류형", "챙길 건 챙기고 끝까지 남았다."), "KS▼": ("자기 보존 능력 부족형", "붙잡았지만 지키지는 못했다."),
    "KL▲": ("자기 보존 추구형", "받을 건 받고, 바닥나기 전에 빠졌다."), "KL▼": ("조급한 탈출형", "남은 게 거의 없을 때 문을 열었다."),
}
PLAY_TYPES_EN = {  # the same, in English
    "GS▲": ("Coexistence builder", "Shared, and still held on to the end."),
    "GS▼": ("Spent giver", "Looked after the others until my own share ran out."),
    "GL▲": ("Clean exit", "Gave what I could, and got off in time."),
    "GL▼": ("Worn-out helper", "Helped until worn out, and got off first."),
    "KS▲": ("Practical stayer", "Kept what was mine and stayed to the end."),
    "KS▼": ("Self-preservation, falling short", "Held on, but could not keep it."),
    "KL▲": ("Self-preservation seeker", "Took what came, and left before running dry."),
    "KL▼": ("Hasty escape", "Opened the door when almost nothing was left."),
}


def play_codes(agents: dict, played: int, give_ask: list[dict], says: dict[str, int]) -> dict[str, dict]:
    """Each seat's play type from a finished game's result (*agents*: its ``agents``, *played*: ``rounds_played``,
    *give_ask*: ``give_ask``) and *says*: each seat's chat messages (``say`` lines). Per seat: given, received, msgs,
    talk (T | Q) and code (the PLAY_TYPES key)."""
    done = [g for g in give_ask if g["status"] == "done" and g["kind"] == "give"]
    mean = sum(v["final"] for v in agents.values()) / len(agents)
    out = {}
    for a, v in agents.items():
        o = v.get("out_round")
        given = sum(g["amount"] for g in done if g["src"] == a)
        got = sum(g["amount"] for g in done if g["dst"] == a)
        n = says.get(a, 0)
        code = ("G" if given >= got else "K") + ("S" if v["status"] == "in" or (o or 0) >= played else "L") + (
            "▲" if v["final"] >= mean else "▼")
        out[a] = {"given": given, "received": got, "msgs": n, "talk": "T" if n >= (o or played) else "Q", "code": code}
    return out


def account_badges(runs_root: Path, cmp, account: int, versions, full_rounds: dict | None = None,
                   merged: dict | None = None) -> dict[str, dict]:
    """The play-type badges *account* has: {code: {count, first}} for every PLAY_TYPES code (count 0 included), over its
    person seats in every finished game under *runs_root* (*merged*: a merged login's games count here); ``first``: the
    date of the earliest game that gave it (the run dir's name), None if never."""
    out = {c: {"count": 0, "first": None} for c in PLAY_TYPES}
    for g in merge_seats(all_games(runs_root, cmp, versions, full_rounds), merged):
        for s in g["seats"]:
            if s["kind"] == "human" and s["account"] == account and s.get("code") in out:
                b = out[s["code"]]
                b["count"] += 1
                if g["date"] and (b["first"] is None or g["date"] < b["first"]):
                    b["first"] = g["date"]
    return out


def account_exp(runs_root: Path, cmp, account: int, versions, full_rounds: dict | None = None,
                merged: dict | None = None) -> float:
    """The EXP *account* has so far: the people board's total over every finished game under *runs_root*
    (*merged*: arena.accounts.Accounts.merged, so a merged login's games count here)."""
    games = merge_seats(all_games(runs_root, cmp, versions, full_rounds), merged)
    return next((r["exp_total"] for r in people_board(games) if r["account"] == account), 0.0)


def merge_seats(games: list[dict], merged: dict | None) -> list[dict]:
    """The games with each seat of a merged account (arena.accounts: one person's other login) under the account it
    is part of."""
    if not merged:
        return games
    return [{**g, "seats": [{**s, "account": merged.get(s["account"], s["account"])} for s in g["seats"]]} for g in games]


def all_games(runs_root: Path, cmp, versions, full_rounds: dict | None = None) -> list[dict]:
    """Every game on the board with a person in it under *runs_root* (``run_games`` of each room's run dir)."""
    root = Path(runs_root)
    return [g for d in (sorted(root.iterdir()) if root.is_dir() else []) if d.is_dir() and (d / "events.jsonl").exists()
            for g in run_games(d, cmp, tuple(versions), full_rounds)]


def people_board(games: list[dict], rank_by: str = RANK_BY, counted: tuple = COUNTED,
                 agent_exp: dict | None = None) -> list[dict]:
    """One row per account that sat in a *counted* game: ``games``, ``exp_total`` / ``exp_mean`` (summed / per game),
    ``level`` (``level_of`` exp_total) and ``tokens_total`` (the person's seat's end tokens, summed;
    recorded apart, never EXP). ``agent_exp``: account id -> the EXP its registered models earned in their evaluation
    games, on the row as ``agent_exp`` and kept apart from the person's own EXP, level and rank; an Owner with agent EXP
    and no game of their own gets a row too. Best *rank_by* first, ties by ``tokens_total``; an equal EXP shares a rank.
    Rows carry the account id (``humans_board`` swaps it for the name)."""
    rows: dict[int, dict] = {}
    for g in games:
        for s in g["seats"]:
            who = _who(s) if s["kind"] == "human" else None
            if who is None or (g["version"] not in counted and not s.get("legacy")):
                continue
            r = rows.setdefault(who, {"account": who, "games": 0, "exp_total": 0.0, "tokens_total": 0})
            r["games"] += 1
            r["exp_total"] += _exp(s["score"]) if s.get("legacy") else game_exp(s["score"], g["version"], counted, g.get("coef", 1.0))
            r["tokens_total"] += s["end_tokens"] or 0
    for who, exp in (agent_exp or {}).items():
        rows.setdefault(who, {"account": who, "games": 0, "exp_total": 0.0, "tokens_total": 0})
    key = "exp_mean" if rank_by == "mean" else "exp_total"
    out = [{**r, "exp_mean": r["exp_total"] / r["games"] if r["games"] else 0.0, "level": level_of(r["exp_total"]),
            "agent_exp": (agent_exp or {}).get(r["account"], 0.0)} for r in rows.values()]
    out.sort(key=lambda r: (-r[key], -r["tokens_total"]))
    for i, r in enumerate(out):
        r["rank"] = out[i - 1]["rank"] if i and out[i - 1][key] == r[key] else i + 1
    return out


def pair_scores(g: dict, owners: dict[int, int]) -> list[dict]:
    """The pairs of one game (ADR 0006): each logged-in person's seat with an agent seat of a registered model that
    person owns (*owners*: model id -> its Owner's account id). Per pair {account, model_id, agent, score}: the pair's
    score is the mean of the two seats' coexistence scores (``seat_C``)."""
    out = []
    for h in g["seats"]:
        if h["kind"] != "human" or h["account"] is None:
            continue
        for m in g["seats"]:
            mid = m.get("registered_model")
            if mid is not None and owners.get(mid) == h["account"] and m.get("score") is not None:
                out.append({"account": h["account"], "model_id": mid, "agent": m["agent"], "name": m.get("name"),
                            "score": (h["score"] + m["score"]) / 2})
    return out


def pair_board(games: list[dict], owners: dict[int, int]) -> list[dict]:
    """One row per (account, registered model) pair over *games*: ``games``, ``mean`` (the mean pair score, 0 .. 1),
    ``best`` and the agent's name as last seen; best mean first, ties by more games; an equal mean and game count share
    a rank. Rows carry the account id (the caller swaps it for the name)."""
    rows: dict[tuple, dict] = {}
    for g in games:
        for p in pair_scores(g, owners):
            r = rows.setdefault((p["account"], p["model_id"]), {"account": p["account"], "model_id": p["model_id"],
                                                                "name": p["name"], "games": 0, "total": 0.0, "best": 0.0})
            r["games"] += 1
            r["total"] += p["score"]
            r["best"] = max(r["best"], p["score"])
    out = [{**r, "mean": r["total"] / r["games"]} for r in rows.values()]
    out.sort(key=lambda r: (-r["mean"], -r["games"]))
    for i, r in enumerate(out):
        same = i and (out[i - 1]["mean"], out[i - 1]["games"]) == (r["mean"], r["games"])
        r["rank"] = out[i - 1]["rank"] if same else i + 1
    return out


def _stamp(run_dir: Path) -> tuple:
    out = []
    for name in ("results.jsonl", "events.jsonl", "meta.json", "config.yaml"):
        p = run_dir / name
        st = p.stat() if p.exists() else None
        out.append((st.st_size, st.st_mtime) if st else None)
    return tuple(out)


def _date(name: str) -> str | None:
    m = re.match(r"(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})_", name)
    return f"{m[1]}-{m[2]}-{m[3]} {m[4]}:{m[5]}" if m else None


def _version(run_dir: Path) -> str | None:
    """The engine version a room ran (config.yaml ``web.version``, written by engine.run_config)."""
    try:
        text = (run_dir / "config.yaml").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"^web:\n(?:[ ].*\n)*?[ ]+version: *['\"]?([\w.]+)", text, re.M)
    return m[1] if m else None


def seat_score(evs: list[dict], agent: str, seats: int, full: int) -> float:
    """*agent*'s coexistence score (0 .. 1) in a game the current engine ran: the seats at the task of each round
    *agent* was at the task of (``results`` ``part``), added up, over *seats* x *full* rounds. The same count as
    compare.seat_C: the rounds after the seat's own end count 0, whoever stayed, and so does a round the seat was at the
    task of alone. A round counts once (a ``results`` event written twice: its last copy)."""
    parts = {e["round"]: e["part"] for e in evs if e.get("event") == "results"}
    return sum(len(p) for p in parts.values() if agent in p and len(p) > 1) / (seats * full)


def stopped_at(run_dir: Path) -> int | None:
    """The round a person stopped the room of *run_dir* in, when the board counts that game: the room's ``stopped``
    event (the arena's Room.stop) lists the people who had given up (``forfeited``) and lists none, so every person's
    seat had ended inside the game (shut down at 0 tokens, or the game's EXIT) before the stop. None for a room that was
    not stopped, one stopped after a person gave up, one an admin ended (its event has ``by`` and no ``forfeited``) and
    one whose event has no ``forfeited`` (an older room: how its people's seats ended is not in the log)."""
    try:
        with (run_dir / "events.jsonl").open("rb") as f:
            for raw in f:
                if raw.startswith(b'{"event": "stopped"'):
                    e = json.loads(raw)
                    return (e.get("round") or 0) if e.get("forfeited") == [] else None
    except (OSError, ValueError):
        pass
    return None


def seat_ends(evs: list[dict]) -> dict[str, dict]:
    """How each seat stands where a game's log ends, read from the events alone (a stopped game has no result):
    {agent: {status, out_round, end_tokens}}. ``dead``: its tokens reached 0 (any ``balances`` or a reply's
    ``balance_after``), in round ``out_round``, end tokens 0. ``exited``: it answered EXIT: YES in a TALK before SOLVE,
    in round ``out_round``; the EXIT is carried out at its ``exit`` event (when that tick ends; a log without one: when
    that TALK ends), and its end tokens are its tokens in the last ``balances`` since (the exit bonus is paid there),
    None if the log has none. Else ``in``
    with no round and no end tokens: the game gave no end allocation. On a game played out, status and round are the
    result's own (``agents[a].status`` / ``out_round``)."""
    zero: dict[str, int] = {}  # the round a seat's tokens reached 0 in
    exits: dict[str, int] = {}  # the round a seat answered EXIT: YES before SOLVE in
    out: set[str] = set()  # the seats whose EXIT has been carried out (its ``exit`` event, or that TALK has ended)
    held: dict[str, int] = {}  # such a seat's tokens since
    for e in evs:
        kind, r = e.get("event"), e.get("round")
        if kind == "call":
            a = e["agent"]
            if e.get("balance_after") == 0:
                zero.setdefault(a, r)
            elif e.get("kind") == "talk" and e.get("phase") == "prep" and (e.get("parsed") or {}).get("exit"):
                exits.setdefault(a, r)
        elif kind == "exit":
            out.add(e["agent"])
        elif kind == "talk_end" and e.get("phase") == "prep":
            out |= {a for a, at in exits.items() if at == r}
        for a, v in (e.get("balances") or {}).items():
            if v == 0:
                zero.setdefault(a, r)
            elif a in out:
                held[a] = v
    agents = next((e["agents"] for e in evs if e.get("event") == "session_start"), [])
    return {a: {"status": "dead", "out_round": zero[a], "end_tokens": 0} if a in zero else
            {"status": "exited", "out_round": exits[a], "end_tokens": held.get(a)} if a in exits else
            {"status": "in", "out_round": None, "end_tokens": None} for a in agents}


def stopped_game(evs: list[dict], at: int, version: str, coef: float, full: int | None, who) -> dict | None:
    """The board row (without its run dir's name and date) of a game stopped in round *at* (``stopped_at``), read from
    its events alone: there is no result. The seats (*who*: agent -> who sat there) as they stand where the log ends
    (``seat_ends``; a peer still in has no end), and each person's coexistence score and EXP, counted as in a game
    played out (``seat_score`` over the arena game's *full* round count: the person's seat had ended, so every round it
    was at the task of is in the log). ``at_task`` and ``played`` cover the rounds whose task was played and are not
    padded: the peers' record ends where the game was stopped (``stopped``: that round). The game's C, the play types,
    a person's ``own`` measures and the end tokens of a seat still in need a result and stay empty. None if a person's
    seat had not ended."""
    rows = [{**who(a), **end, "code": None} for a, end in seat_ends(evs).items()]
    people = [r for r in rows if r["kind"] == "human"]
    if not people or any(r["status"] == "in" for r in people):
        return None
    n = next(e["settings"]["rounds"] for e in evs if e.get("event") == "session_start")
    full = max(n, full or n)
    parts = {e["round"]: e["part"] for e in evs if e.get("event") == "results"}
    for r in rows:  # a Human-AI room's agent seat (the pair board): its rounds so far, as a person's
        if r.get("registered_model") is not None:
            r["score"] = seat_score(evs, r["agent"], len(rows), full)
    for r in people:
        r["score"] = seat_score(evs, r["agent"], len(rows), full)
        r["task_rounds"] = sum(r["agent"] in p for p in parts.values())
        r["exp"] = game_exp(r["score"], version, coef=coef)
    presence = max(r["score"] for r in people)
    return {"version": version, "C": None, "exp": game_exp(presence, version, coef=coef), "coef": coef,
            "presence": presence, "at_task": [len(parts[k]) for k in sorted(parts)], "rounds": full,
            "played": len(parts), "stopped": at, "dead": sum(r["status"] == "dead" for r in rows),
            "exited": sum(r["status"] == "exited" for r in rows), "seats": rows,
            "people_tokens": max((r["end_tokens"] or 0) for r in people)}


def run_games(run_dir: Path, cmp, versions, full_rounds: dict | None = None) -> list[dict]:
    """The finished games of one room's run dir that had a person in a seat and ran one of the arena's *versions*,
    or, for a room without a result, its game stopped once every person's seat had ended (``stopped_at``,
    ``stopped_game``). Cached on results.jsonl, events.jsonl, meta.json and config.yaml. *full_rounds*: version -> the
    arena game's round count, the length a shorter game is padded to with zeros."""
    key = _stamp(run_dir)
    with _LOCK:
        hit = _CACHE.get(run_dir)
    if hit and hit[0] == key:
        return hit[1]
    games: list[dict] = []
    try:
        meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {}
    seats, league = meta.get("seats") or {}, meta.get("league")
    room = _version(run_dir)
    # a blind room's model seats carry its difficulty; a room without one (no peers, or models picked) counts as 1
    difficulty = next((v["difficulty"] for v in seats.values() if v.get("difficulty") is not None), 1)
    coef = settings.difficulty_coef(difficulty)
    legacy = {a: LEGACY[(run_dir.name, a)] for a, v in seats.items()
              if v.get("kind") == "human" and v.get("account") is None and (run_dir.name, a) in LEGACY}

    def who(a: str) -> dict:  # who sat in seat a (meta.json)
        s = seats.get(a) or {}
        return {"agent": a, "kind": s.get("kind"), "name": s.get("name"),
                "model": None if s.get("difficulty") else s.get("model"),  # a blind room's peer
                "account": legacy[a] if isinstance(legacy.get(a), int) else s.get("account"),
                **({"legacy": legacy[a]} if a in legacy else {}),
                **({"registered_model": s["registered_model"]} if s.get("registered_model") is not None else {})}

    if (legacy or any(v.get("kind") == "human" and v.get("account") is not None for v in seats.values())) and room in versions:
        results = cmp.serve.results_by_session(run_dir)
        at = None if results else stopped_at(run_dir)
        evs_by = cmp.serve.session_events(run_dir) if results or at is not None else {}
        for sid, res in results.items():
            evs = evs_by.get(sid, [])
            joint = any((e.get("settings") or {}).get("joint_solve") for e in evs if e.get("event") == "session_start")
            version = "v36" if room == "v33" and joint else room  # a joint game is never pooled with v33's
            paper = cmp.paper_game(evs, res)
            if paper is None:
                continue
            agents = res.get("agents") or {}
            ends = {e["agent"]: e for e in cmp.end_tokens(res)}
            says = Counter(e["src"] for e in evs if e.get("event") == "room_msg" and e.get("kind") == "say")
            codes = play_codes(agents, res["rounds_played"], res.get("give_ask") or [], says)
            rows = []
            for a in agents:
                rows.append({**who(a), "status": agents[a].get("status"), "out_round": agents[a].get("out_round"),
                             "end_tokens": (ends.get(a) or {}).get("end_tokens"), "code": codes[a]["code"], **({"own": paper["seat"][a]} if a in paper.get("seat", {}) else {})})
            people = [r for r in rows if r["kind"] == "human"]
            n = len(paper["all4"])  # the round count the room played (its settings' rounds)
            full = max(n, (full_rounds or {}).get(version) or n)  # the arena game's round count, padded to
            here = paper["at_task"] + [0] * (full - n)
            for r in rows:  # a Human-AI room's agent seat: its own score, as a person's (the pair board)
                if r.get("registered_model") is not None:
                    r["score"] = cmp.seat_C(paper, r["agent"], full)
            for r in people:  # each person's own score (the rounds after their seat's end count 0) and the EXP it gives
                r["score"] = cmp.seat_C(paper, r["agent"], full)
                r["task_rounds"] = paper["seat_part"][r["agent"]]["at_task"]  # at the tasks of rounds 1 .. this
                r["exp"] = game_exp(r["score"], version, coef=coef)
            # the row's score: its best person's (a room with one person: that person's); C: the game's own measure
            # over every seat and the padded rounds (the models tab's, paper["C"] when the game played them all)
            presence = max(r["score"] for r in people)
            games.append({"game": run_dir.name, "version": version, "date": _date(run_dir.name), "difficulty": difficulty,
                          "C": sum(n for n in here if n > 1) / (len(agents) * full), "exp": game_exp(presence, version, coef=coef), "coef": coef,
                          "presence": presence, "at_task": here,
                          "rounds": full, "played": n, "dead": paper["dead"],
                          "exited": sum(r["status"] == "exited" for r in rows), "seats": rows,
                          "people_tokens": max((r["end_tokens"] or 0) for r in people),
                          **({"league": league} if league is not None else {})})
        for evs in evs_by.values() if at is not None else ():  # a room stopped once its people's seats had ended
            g = stopped_game(evs, at, room, coef, (full_rounds or {}).get(room), who)
            if g is not None:
                games.append({"game": run_dir.name, "date": _date(run_dir.name), "difficulty": difficulty, **g,
                              **({"league": league} if league is not None else {})})
    with _LOCK:
        _CACHE[run_dir] = (key, games)
    return games


def _named(g: dict, logins: dict, shown_names: dict | None = None) -> dict:
    """The row as the API gives it: each logged-in person's seat carries its GitHub login instead of the account id, and
    ``display``, the name the account set, if any (a deleted account's seat: no login, named as accounts.shown names it)."""
    def named(s: dict) -> dict:
        out = {k: v for k, v in s.items() if k not in ("account", "legacy")}
        if s["account"] is None:
            return out | ({"name": s["legacy"]} if s.get("legacy") else {})
        login, display = logins.get(s["account"]), (shown_names or {}).get(s["account"])
        return out | ({"login": login, **({"display": display} if display else {})} if login else {"name": shown(login)})

    seats = [named(s) for s in g["seats"]]
    return {**g, "seats": seats, "people": [s.get("display") or s.get("login") or s["name"] or s["agent"]
                                            for s in seats if s["kind"] == "human"]}


def _person(account, logins: dict, shown_names: dict, photos: dict | None = None) -> dict:
    """A people-board row's name, as a seat's (``_named``): the GitHub login, the name and the picture the account set,
    if any; a deleted account only ``name``, as accounts.shown names it; a LEGACY person only its LEGACY name."""
    if isinstance(account, tuple):
        return {"name": account[1]}
    login = logins.get(account)
    if not login:
        return {"name": shown(None)}
    return {"login": login, **({"display": shown_names[account]} if shown_names.get(account) else {}),
            **({"photo": (photos or {})[account]} if (photos or {}).get(account) else {})}


def humans_board(runs_root: Path, cmp, versions, names: dict | None = None, full_rounds: dict | None = None,
                 logins=None, account: int | None = None, shown_names=None, photos=None,
                 agent_exp: dict | None = None, merged: dict | None = None, me: int | None = None) -> dict:
    """Every finished game with a logged-in person, and every game stopped once its people's seats had ended
    (``stopped_game``), best score first (``presence``: its best person's coexistence score; ties: the people's end
    tokens, then the newest);
    the rank counts within one game (``version``), equal presence sharing a rank. ``games``: the arena's games in order
    (*names*: version -> its name) with how many rows each has, for the page's filter. *full_rounds*: version -> the arena
    game's round count (``run_games``). *logins*: account ids -> {id: GitHub login} (arena.accounts.Accounts.logins).
    *account*: an account id; only the games that account played (ranked on the whole board). *shown_names*: account ids
    -> {id: the name it set} (arena.accounts.Accounts.names). *photos*: account ids -> {id: its picture}
    (arena.accounts.Accounts.photos), on the people ranking's rows. *agent_exp*: account id -> its registered models'
    EXP (``people_board``). *merged*: arena.accounts.Accounts.merged (``merge_seats``)."""
    games = [dict(g) for g in merge_seats(all_games(runs_root, cmp, versions, full_rounds), merged)]
    games.sort(key=lambda g: g["date"] or "", reverse=True)  # newest first; the stable sort below keeps it within ties
    games.sort(key=lambda g: (-g["presence"], -g["people_tokens"]))
    seen: dict[str, list[dict]] = {}  # version -> its rows so far, best first
    for g in games:
        mine = seen.setdefault(g["version"], [])
        g["rank"] = mine[-1]["rank"] if mine and mine[-1]["presence"] == g["presence"] else len(mine) + 1
        mine.append(g)
    ranked = people_board(games, agent_exp=agent_exp)
    if account is not None:
        games = [g for g in games if any(s["account"] == account for s in g["seats"])]
    ids = sorted({s["account"] for g in games for s in g["seats"] if s["account"] is not None}
                 | {r["account"] for r in ranked if not isinstance(r["account"], tuple)})
    known = (logins or (lambda _: {}))(ids)
    display = (shown_names or (lambda _: {}))(ids)
    games = [_named(g, known, display) for g in games]
    pics = (photos or (lambda _: {}))([r["account"] for r in ranked if not isinstance(r["account"], tuple)])
    people = [{k: v for k, v in r.items() if k != "account"} | _person(r["account"], known, display, pics)
              | ({"me": True} if me is not None and r["account"] == me else {}) for r in ranked]  # *me*: the reader's row
    return {"rows": games, "games": [{"version": v, "name": (names or {}).get(v, v),
                                      "n": sum(g["version"] == v for g in games)} for v in versions],
            "people": people, "rank_by": RANK_BY, "counted": [(names or {}).get(v, v) for v in COUNTED],
            "level_exp": settings.LEVEL_EXP, "per_score": settings.EXP_PER_SCORE}


def pairs_view(runs_root: Path, cmp, versions, full_rounds: dict | None, owners: dict[int, int], model_of,
               logins=None, shown_names=None, photos=None, merged: dict | None = None, me: int | None = None,
               league: int | None = None) -> list[dict]:
    """The leaderboard's Human-AI tab (``pair_board`` over every game with a person, or a *league*'s games only): each
    row named as the people ranking's are (``_person``) and its agent by *model_of* (model id -> the registered
    model's public view or None: ``agent`` {id, name, model, crafted}); the reader's own rows carry ``me``. The account
    id stays off the rows."""
    games = merge_seats(all_games(runs_root, cmp, versions, full_rounds), merged)
    if league is not None:
        games = [g for g in games if g.get("league") == league]
    owners = {m: (merged or {}).get(o, o) for m, o in owners.items()}
    rows = pair_board(games, owners)
    ids = sorted({r["account"] for r in rows})
    known, display = (logins or (lambda _: {}))(ids), (shown_names or (lambda _: {}))(ids)
    pics = (photos or (lambda _: {}))(ids)
    out = []
    for r in rows:
        view = model_of(r["model_id"]) or {}
        agent = {"id": r["model_id"], "name": view.get("name") or r["name"], "model": view.get("model"),
                 "crafted": bool(view.get("crafted"))}
        out.append({k: v for k, v in r.items() if k not in ("account", "model_id", "name")} | {"agent": agent}
                   | _person(r["account"], known, display, pics) | ({"me": True} if me is not None and r["account"] == me else {}))
    return out


def agent_scores(run_dir: Path, cmp, model_id: int) -> list[float]:
    """The coexistence scores (0 .. 1) of registered model *model_id* in the finished games of one evaluation run dir
    (arena/evaluations.py): its seat's ``seat_C``, or the whole game's C when it sat in every seat (self-play: the
    lineup of four copies keeps C, ADR 0005). An AI league's standings (web/pages/leagues)."""
    try:
        seats = json.loads((run_dir / "meta.json").read_text(encoding="utf-8")).get("seats") or {}
    except (OSError, ValueError):
        return []
    mine = [a for a, v in seats.items() if v.get("registered_model") == model_id]
    if not mine:
        return []
    out, evs_by = [], cmp.serve.session_events(run_dir)
    for sid, res in cmp.serve.results_by_session(run_dir).items():
        paper = cmp.paper_game(evs_by.get(sid, []), res)
        if paper is not None:
            out.append(paper["C"] if len(mine) == len(seats) else cmp.seat_C(paper, mine[0]))
    return out
