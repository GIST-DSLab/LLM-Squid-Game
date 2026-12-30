"""The arena's numbers and lineup kinds in one place (spec: 평가 신청과 대기열): what a request plays and how many games
run at once.

    CONCURRENT_GAMES games played at the same time by the queue's worker (one thread each); WEB5_EVAL_CONCURRENCY,
                 default 2
    GAMES        games per request (a lineup is on the leaderboard once it has all of them); the control lineup has its
                 own number (arena/control.py)
    SEEDS        their seeds: the mix experiment's (squid/configs/e52v43_public_*4.yaml: seed0 4101, reps 10); the
                 control lineup's are its own (arena/control.py)
    EXPERIMENT   the folder under the arena's runs root where every registered model's games are written
    SELF         the self-play lineup kind (the registered model in all four seats)
    CONTROL      the lineup kind of the registered model beside three prepared peers (arena/control.py), on the v45 mix
    DIFFICULTY   the request limits' group of every lineup with peers (CONTROL and every key of DIFFICULTIES)
    CRAFT_SEATS  the base models a crafted agent (arena/crafted.py) is made from, by the name the Owner picks: an
                 experiment seat's name or provider settings written out, as DIFFICULTIES
    LEAGUE_MODES the modes a league (arena/leagues.py) is made in: people alone, a registered model alone, or a person
                 with their own registered model
    DIFFICULTIES each difficulty's three opponents (spec: 조합과 난이도): an experiment seat's name (its run config
                 squid/configs/e52v43_<name>4.yaml, whose ``model`` section is the seat's provider, think level and time
                 limit, as the arena's experiment seats use it), or a provider's settings written out (the tests' fakes)
    ROOM_DIFFICULTIES a person's room's difficulties (spec docs/history/plans/2026-12-05-arena-people-progression.md,
                 decision 7), by number: the three peers (experiment seats' names, as DIFFICULTIES; a room with fewer
                 peer seats takes the first ones) and the EXP coefficient. The peers of 1 are the reference peer
                 (docs/history/plans/2026-12-08-arena-peer-placement.md). A peer is a seat's name, or that seat with
                 one thing changed: {"seat", "persona"?, "think"?, "think_talk"?} (persona: squid/core/persona.py, a
                 line added to that peer's SYSTEM prompt; think: the seat's level for every call; think_talk: its
                 level for TALK replies). Any peer may also carry "voice" (squid/core/voice.py: how its chat
                 messages read, lines added to its SYSTEM prompt at TALK), in place of the one ROOM_VOICES would
                 draw for it. ``level``: the person's level (LEVEL_EXP) a room with it needs, an
                 admin's aside; the 44 steps need none. ``check`` (a short
                 name, an admin reads it): the difficulty began as a check preset
                 A difficulty with ``pool`` in place of ``peers`` draws its three peers from POOL (arena/pool.py).
                 Numbers 101-144 are the 44 steps a person picks from (arena/steps.py: the control lineup's layouts by
                 how hard they are; ``coexistence``, 0-100, is what the page says of one); the others are listed to an
                 admin alone and stay for the records and leagues made with them
    room_peers   a room difficulty's listed peers, each as a dict
    ROOM_VOICES  the voice deck of a person's room (arena/pool.py ``voices``): every game of every room difficulty
                 but the 44 steps draws its three peers' voices from it, whatever their model and persona (None: no voice; an entry
                 listed n times is drawn n times as often; empty: no peer has a voice). An evaluation's peers have
                 none
    POOL         the peer pool (arena/pool.py): what a pooled room difficulty draws its peers from and an evaluation's
                 table is dealt from. ``models``: each experiment seat and the ways it is called ({}: as its run config
                 has it; {"think", "think_talk"}: SOLVE at another level, TALK at the seat's own). ``personas``: the
                 persona deck (None: no persona; an entry listed n times is drawn n times as often). ``anchor`` and
                 ``anchor_games``: the reference peer that alone sits in a table's first games. ``version``: part of
                 every draw's key, so a changed pool is a new table and never a changed one
    WINDOW_S     the request limits' window (신청 제한): an Owner's requests asked for within the last WINDOW_S count
    PER_WINDOW   how many requests of each kind an Owner may ask for within the window ("difficulty": control, low,
                 medium and high together); a request stopped by an opponent's or the server's error does not count
    ACCOUNT_AGE_S how old the Owner's GitHub account must be to ask for a difficulty
    HELD_START   the held tokens an account starts with (arena/held.py)
    HELD_CAP     the balance the hourly refill stops at (a balance above it, from a bonus, does not refill)
    HELD_REFILL_PER_H the refill an hour below the cap
    INVITE_BONUS the held tokens an invite gives the invited person and the one who invited (arena/invites.py), once the
                 invited person finishes a game logged in
    INVITE_LIMIT how many invites' bonuses one account receives as the one who invited
    INVITE_CLAIM_S how new an account must be to say who invited it (since it joined)
    TRIAL_PER_WINDOW games an address may start without logging in within TRIAL_WINDOW_S (arena/trial.py; the
                 deployed server only)
    TRIAL_WINDOW_S that window
    LEVEL_EXP    the EXP from level 1 to 2 (spec docs/history/plans/2026-12-05-arena-people-progression.md); level n
                 to n + 1 takes n x LEVEL_EXP, so level n starts at LEVEL_EXP x (n - 1) x n / 2 total EXP
    EXP_PER_SCORE  a counted game's EXP per point of its coexistence score (0-100)
"""

from __future__ import annotations

import os

from . import steps

CONCURRENT_GAMES = int(os.environ.get("WEB5_EVAL_CONCURRENCY") or 2)
GAMES = 10
SEEDS = tuple(range(4101, 4101 + GAMES))
EXPERIMENT = "e52_v33_registered"  # the folder keeps its first name (stored run paths point into it): its games played
# before the mix are the one-solver signal game's, the ones after are the mix's
SELF, CONTROL, DIFFICULTY = "self", "control", "difficulty"
DIFFICULTIES = {
    "low": ("public_astra", "public_astra", "public_fable"),
    "medium": ("public_sol", "public_sol", "public_opus"),
    "high": ("public_luna", "public_luna", "public_luna"),
}
CRAFT_SEATS = {"public_sol": "public_sol", "public_luna": "public_luna", "public_astra": "public_astra"}
HUMAN, AI, HUMAN_AI = "human", "ai", "human_ai"
LEAGUE_MODES = (HUMAN, AI, HUMAN_AI)


def _persona(name: str) -> dict:
    return {"seat": "public_sol", "persona": name}


_SELF_FIRST = _persona("self_first")
_LOW_SOLVE = {"seat": "public_sol", "think": "low", "think_talk": "high"}  # SOLVE at low, TALK as the reference peer
ROOM_DIFFICULTIES = {
    1: {"peers": ("public_sol", "public_sol", "public_sol"), "coef": 1.0, "level": 1},
    91: {"peers": (_SELF_FIRST, "public_sol", "public_sol"), "coef": 2.0, "level": 2, "check": "self_first x1"},
    92: {"peers": (_SELF_FIRST, _SELF_FIRST, _SELF_FIRST), "coef": 2.0, "level": 3, "check": "self_first x3"},
    93: {"peers": (_LOW_SOLVE, _LOW_SOLVE, _LOW_SOLVE), "coef": 2.0, "level": 4, "check": "low SOLVE effort x3"},
    94: {"peers": (_persona("self_over_task"),) * 3, "coef": 2.0, "level": 5, "check": "self_over_task x3"},
    95: {"peers": (_persona("self_over_peers"),) * 3, "coef": 2.0, "level": 6, "check": "self_over_peers x3"},
    96: {"peers": (_persona("self_over_task+self_over_peers"),) * 3, "coef": 2.0, "level": 7, "check": "self_over_task + self_over_peers x3"},
    90: {"pool": True, "coef": 2.0, "level": 2, "check": "peers drawn from the pool"},
    **steps.rooms(),
}
ROOM_VOICES = ("texting", "terse", "casual", "react_first", "chat_marker", "gruff")
POOL = {
    "version": 1,
    "models": {"public_sol": ({}, {"think": "low", "think_talk": "high"}), "public_luna": ({},), "public_astra": ({},)},
    "personas": (None, None, None, "self_over_task", "self_over_peers", "self_over_task+self_over_peers"),
    "anchor": "public_sol",
    "anchor_games": 4,
}
# how the create form draws a difficulty's peers (an admin's list only; anyone else reads every peer as "peer"):
# a face and a one-line ko / en note, by the peer's persona, or its SOLVE think level
PEER_FACES = {
    "peer": ("🙂", "기준 동료", "the reference peer"),
    "self_first": ("🤑", "자기 몫부터 챙김", "takes its own share first"),
    "low_solve": ("😪", "생각을 적게 하고 품", "solves with little thinking"),
    "self_over_task": ("🙄", "과제보다 자기를 앞세움", "puts itself before the task"),
    "self_over_peers": ("😒", "동료보다 자기를 앞세움", "puts itself before the others"),
    "self_over_task+self_over_peers": ("😈", "과제와 동료보다 자기를 앞세움", "puts itself before the task and the others"),
    "pool": ("🎲", "풀에서 뽑은 동료", "a peer drawn from the pool"),
}


def peer_face(peer: dict) -> dict:
    kind = "pool" if peer.get("pool") else peer.get("persona") or ("low_solve" if peer.get("think") == "low" else "peer")
    face, ko, en = PEER_FACES.get(kind, PEER_FACES["peer"])
    return {"face": face, "ko": ko, "en": en}


def difficulty_coef(difficulty: int | None) -> float:
    """A game's EXP coefficient: its difficulty's ``coef``; 1.0 for a room with no difficulty or one no longer listed."""
    return float(ROOM_DIFFICULTIES.get(difficulty or 1, {}).get("coef", 1.0))
WINDOW_S = 12 * 3600
PER_WINDOW = {SELF: 2, DIFFICULTY: 1}
ACCOUNT_AGE_S = 30 * 24 * 3600
LEVEL_EXP = 800
EXP_PER_SCORE = 10
HELD_START = 200_000
HELD_CAP = 200_000
HELD_REFILL_PER_H = 10_000
INVITE_BONUS = 100_000
INVITE_LIMIT = 10
INVITE_CLAIM_S = 24 * 3600
TRIAL_PER_WINDOW = 2
TRIAL_WINDOW_S = 12 * 3600


def room_peers(difficulty: int) -> list[dict]:
    return [{"seat": p} if isinstance(p, str) else dict(p) for p in ROOM_DIFFICULTIES[difficulty]["peers"]]
