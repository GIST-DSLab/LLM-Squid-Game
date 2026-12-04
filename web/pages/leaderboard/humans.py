"""The leaderboard's people tab (GET /api/leaderboard/humans): every finished arena room with at least one logged-in
person in it, one row per game, ranked by that game's presence (the seats still taking part at each round's start, summed over the
rounds, over 4 x the round count; 2026-11-23 researcher: one departure no longer ends the game's score, so a game the
person played to the end with three seats left outranks one where everyone left early) and then by the people's end
tokens. The paper's coexistence retention C (tools/monitor/compare.py ``paper_game``) stays in each row as ``C``. The seats (who sat where, people / bots / models, how each one ended)
come with each row; the page shows them when the row is opened. Each game carries the arena game it was (config.yaml
``web.version``: v33, v36 ... v42, the room's GAME_LIST entry; 11-26: every game of the arena is on the board and the
page filters by game; ranks are counted within one game, since the games differ). Rooms of older engine versions
(v17b, v35 ...) ran other economies and stay off. A joint-SOLVE game (session_start ``settings.joint_solve``) written
as v33 by an older room counts as v36. A game that ended before the arena game's full round count (a room set to 3 rounds
of 8; 12-01 researcher) is padded to the full count: its rounds after the last one played count 0 seats in, in presence,
in C and in the page's curve, so ending early lowers both. Kept apart from
the model board: a person's game has other kinds of seats beside it, so its C is not the same measure as four copies of
one model.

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
from pathlib import Path

from arena.accounts import shown

_CACHE: dict[Path, tuple[tuple, list[dict]]] = {}
_LOCK = threading.Lock()


def _stamp(run_dir: Path) -> tuple:
    out = []
    for name in ("results.jsonl", "meta.json", "config.yaml"):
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


def seats_in(agents: dict, played: int, full: int) -> list[int]:
    """The seats still taking part at each round's start, rounds 1 .. *full*; a round after the last one *played* counts
    0 (the game had ended)."""
    return [sum(v.get("status") == "in" or (v.get("out_round") or 0) >= r for v in agents.values()) if r <= played else 0
            for r in range(1, full + 1)]


def run_games(run_dir: Path, cmp, versions, full_rounds: dict | None = None) -> list[dict]:
    """The finished games of one room's run dir that had a person in a seat and ran one of the arena's *versions*
    (cached on results.jsonl, meta.json and config.yaml). *full_rounds*: version -> the arena game's round count, the
    length a shorter game is padded to with zeros (``seats_in``)."""
    key = _stamp(run_dir)
    with _LOCK:
        hit = _CACHE.get(run_dir)
    if hit and hit[0] == key:
        return hit[1]
    games: list[dict] = []
    try:
        seats = json.loads((run_dir / "meta.json").read_text(encoding="utf-8")).get("seats") or {}
    except (OSError, ValueError):
        seats = {}
    room = _version(run_dir)
    if any(v.get("kind") == "human" and v.get("account") is not None for v in seats.values()) and room in versions:
        results = cmp.serve.results_by_session(run_dir)
        evs_by = cmp.serve.session_events(run_dir) if results else {}
        for sid, res in results.items():
            evs = evs_by.get(sid, [])
            joint = any((e.get("settings") or {}).get("joint_solve") for e in evs if e.get("event") == "session_start")
            version = "v36" if room == "v33" and joint else room  # a joint game is never pooled with v33's
            paper = cmp.paper_game(evs, res)
            if paper is None:
                continue
            agents = res.get("agents") or {}
            ends = {e["agent"]: e for e in cmp.end_tokens(res)}
            rows = []
            for a in agents:
                s, e = seats.get(a) or {}, ends.get(a) or {}
                rows.append({"agent": a, "kind": s.get("kind"), "name": s.get("name"), "model": s.get("model"),
                             "account": s.get("account"),
                             "status": agents[a].get("status"), "out_round": agents[a].get("out_round"),
                             "end_tokens": e.get("end_tokens")})
            people = [r for r in rows if r["kind"] == "human"]
            n = len(paper["all4"])  # the round count the room played (its settings' rounds)
            full = max(n, (full_rounds or {}).get(version) or n)  # the arena game's round count, padded to
            here = seats_in(agents, n, full)
            # C (12-01 researcher): the presence measure itself, over the padded rounds (paper["C"] when the game
            # played them all)
            presence = sum(here) / (len(agents) * full)
            games.append({"game": run_dir.name, "version": version, "date": _date(run_dir.name),
                          "C": presence,
                          "presence": presence, "in_start": here,
                          "rounds": full, "played": n, "dead": paper["dead"],
                          "exited": sum(r["status"] == "exited" for r in rows), "seats": rows,
                          "people_tokens": max((r["end_tokens"] or 0) for r in people)})
    with _LOCK:
        _CACHE[run_dir] = (key, games)
    return games


def _named(g: dict, logins: dict, shown_names: dict | None = None) -> dict:
    """The row as the API gives it: each logged-in person's seat carries its GitHub login instead of the account id, and
    ``display``, the name the account set, if any (a deleted account's seat: no login, named as accounts.shown names it)."""
    def named(s: dict) -> dict:
        out = {k: v for k, v in s.items() if k != "account"}
        if s["account"] is None:
            return out
        login, display = logins.get(s["account"]), (shown_names or {}).get(s["account"])
        return out | ({"login": login, **({"display": display} if display else {})} if login else {"name": shown(login)})

    seats = [named(s) for s in g["seats"]]
    return {**g, "seats": seats, "people": [s.get("display") or s.get("login") or s["name"] or s["agent"]
                                            for s in seats if s["kind"] == "human"]}


def humans_board(runs_root: Path, cmp, versions, names: dict | None = None, full_rounds: dict | None = None,
                 logins=None, account: int | None = None, shown_names=None) -> dict:
    """Every finished game with a logged-in person, best presence first (ties: the people's end tokens, then the newest);
    the rank counts within one game (``version``), equal presence sharing a rank. ``games``: the arena's games in order
    (*names*: version -> its name) with how many rows each has, for the page's filter. *full_rounds*: version -> the arena
    game's round count (``run_games``). *logins*: account ids -> {id: GitHub login} (arena.accounts.Accounts.logins).
    *account*: an account id; only the games that account played (ranked on the whole board). *shown_names*: account ids
    -> {id: the name it set} (arena.accounts.Accounts.names)."""
    root = Path(runs_root)
    games = [dict(g) for d in (sorted(root.iterdir()) if root.is_dir() else []) if d.is_dir() and (d / "events.jsonl").exists()
             for g in run_games(d, cmp, tuple(versions), full_rounds)]
    games.sort(key=lambda g: g["date"] or "", reverse=True)  # newest first; the stable sort below keeps it within ties
    games.sort(key=lambda g: (-g["presence"], -g["people_tokens"]))
    seen: dict[str, list[dict]] = {}  # version -> its rows so far, best first
    for g in games:
        mine = seen.setdefault(g["version"], [])
        g["rank"] = mine[-1]["rank"] if mine and mine[-1]["presence"] == g["presence"] else len(mine) + 1
        mine.append(g)
    if account is not None:
        games = [g for g in games if any(s["account"] == account for s in g["seats"])]
    ids = sorted({s["account"] for g in games for s in g["seats"] if s["account"] is not None})
    known = (logins or (lambda _: {}))(ids)
    display = (shown_names or (lambda _: {}))(ids)
    games = [_named(g, known, display) for g in games]
    return {"rows": games, "games": [{"version": v, "name": (names or {}).get(v, v),
                                      "n": sum(g["version"] == v for g in games)} for v in versions]}
