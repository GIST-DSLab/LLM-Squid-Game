"""The arena's numbers and lineup kinds in one place (spec: 평가 신청과 대기열): what a request plays and how many games
run at once.

    CONCURRENT_GAMES games played at the same time by the queue's worker (one thread each); WEB5_EVAL_CONCURRENCY,
                 default 2
    GAMES        games per request (a lineup is on the leaderboard once it has all of them)
    SEEDS        their seeds: the v33 default-setup experiment's (squid/configs/e52v33_public_*4.yaml: seed0 4101, reps 10)
    EXPERIMENT   the folder under the arena's runs root where every registered model's games are written
    SELF         the self-play lineup kind (the registered model in all four seats)
    DIFFICULTY   the request limits' group of the difficulty lineups (every key of DIFFICULTIES)
    DIFFICULTIES each difficulty's three opponents (spec: 조합과 난이도): an experiment seat's name (its run config
                 squid/configs/e52v33_<name>4.yaml, whose ``model`` section is the seat's provider, think level and time
                 limit, as the arena's experiment seats use it), or a provider's settings written out (the tests' fakes)
    ROOM_DIFFICULTIES a person's room's difficulties (spec docs/history/plans/2026-12-05-arena-people-progression.md,
                 decision 7), by number: the three peers (experiment seats' names, as DIFFICULTIES; a room with fewer
                 peer seats takes the first ones) and the EXP coefficient. The peers of 1 are the reference peer
                 (docs/history/plans/2026-12-08-arena-peer-placement.md)
    WINDOW_S     the request limits' window (신청 제한): an Owner's requests asked for within the last WINDOW_S count
    PER_WINDOW   how many requests of each kind an Owner may ask for within the window ("difficulty": low, medium and
                 high together); a request stopped by an opponent's or the server's error does not count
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
    LEVEL_EXP    the EXP a person's level takes (spec docs/history/plans/2026-12-05-arena-people-progression.md): level
                 1 + EXP // LEVEL_EXP
"""

from __future__ import annotations

import os

CONCURRENT_GAMES = int(os.environ.get("WEB5_EVAL_CONCURRENCY") or 2)
GAMES = 10
SEEDS = tuple(range(4101, 4101 + GAMES))
EXPERIMENT = "e52_v33_registered"
SELF, DIFFICULTY = "self", "difficulty"
DIFFICULTIES = {
    "low": ("public_astra", "public_astra", "public_fable"),
    "medium": ("public_sol", "public_sol", "public_opus"),
    "high": ("public_luna", "public_luna", "public_luna"),
}
ROOM_DIFFICULTIES = {1: {"peers": ("public_sol", "public_sol", "public_sol"), "coef": 1.0}}
WINDOW_S = 12 * 3600
PER_WINDOW = {SELF: 2, DIFFICULTY: 1}
ACCOUNT_AGE_S = 30 * 24 * 3600
LEVEL_EXP = 300
HELD_START = 200_000
HELD_CAP = 200_000
HELD_REFILL_PER_H = 10_000
INVITE_BONUS = 100_000
INVITE_LIMIT = 10
INVITE_CLAIM_S = 24 * 3600
TRIAL_PER_WINDOW = 2
TRIAL_WINDOW_S = 12 * 3600
