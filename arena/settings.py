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
    WINDOW_S     the request limits' window (신청 제한): an Owner's requests asked for within the last WINDOW_S count
    PER_WINDOW   how many requests of each kind an Owner may ask for within the window ("difficulty": low, medium and
                 high together); a request stopped by an opponent's or the server's error does not count
    ACCOUNT_AGE_S how old the Owner's GitHub account must be to ask for a difficulty
    HELD_START   the held tokens an account starts with (spec 2026-12-05: arena/held.py)
    HELD_CAP     the balance the hourly refill stops at (a balance above it, from a bonus, does not refill)
    HELD_REFILL_PER_H the refill an hour below the cap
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
WINDOW_S = 12 * 3600
PER_WINDOW = {SELF: 2, DIFFICULTY: 1}
ACCOUNT_AGE_S = 30 * 24 * 3600
LEVEL_EXP = 300
HELD_START = 200_000
HELD_CAP = 200_000
HELD_REFILL_PER_H = 10_000
