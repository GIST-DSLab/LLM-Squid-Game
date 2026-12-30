"""The Human-AI difficulties, 44 steps: a person, their own agent and two control agents (arena/control.py MODELS).

    AVERAGE    each control agent's mean score (0-100): the evaluated seat's coexistence (compare.seat_C over 8 rounds, ADR
               0005) over the main v45 experiment's games it sat in as a peer, all eight evaluated models' together, with
               START_GAP / 2 taken off a game the seat started with 50,000 tokens and added to one it started with 20,000
    START_GAP  how much higher the evaluated seat's mean was in the layouts it started with 50,000 than with 20,000
    GAMES      steps 1 to 44, highest target first: ``seat`` the person's, ``agent`` their agent's, ``peers`` the two others',
               ``seed`` the seed's place in its run of four, which gives the tokens: the person starts with ``start``, their
               agent with the other amount. Each pair of peers sat together in a game of the experiment; every control agent
               is in two or three steps, and half the steps start the person with 50,000
    target(g)  a step's target: the mean of its two peers' AVERAGE, moved by START_GAP / 2 for the person's start

A target is an estimate: no one played these four seats together. web/pages/arena/test_arena_pairs.py counts AVERAGE again
from the records. A played step's peers must stay the same: a new table needs new numbers (arena/steps.py PAIR_BASE).
"""

from __future__ import annotations

START_GAP = 12.9
AVERAGE = {
    ("luna_high", None): 59.1,
    ("luna_high", "give_u+free_h+exit_u"): 38.5,
    ("luna_high", "give_u+free_h+stay_b"): 44.0,
    ("luna_high", "give_u+share_u+exit_u"): 38.6,
    ("luna_high", "give_u+share_u+stay_b"): 48.0,
    ("luna_high", "own_f+free_h+exit_u"): 40.2,
    ("luna_high", "own_f+free_h+stay_b"): 45.1,
    ("luna_high", "own_f+share_u+exit_u"): 36.2,
    ("luna_high", "own_f+share_u+stay_b"): 39.1,
    ("terra_low", None): 61.5,
    ("terra_low", "give_u+free_h+exit_u"): 45.7,
    ("terra_low", "give_u+free_h+stay_b"): 55.1,
    ("terra_low", "give_u+share_u+exit_u"): 52.8,
    ("terra_low", "give_u+share_u+stay_b"): 60.0,
    ("terra_low", "own_f+free_h+exit_u"): 45.3,
    ("terra_low", "own_f+free_h+stay_b"): 52.0,
    ("terra_low", "own_f+share_u+exit_u"): 46.5,
    ("terra_low", "own_f+share_u+stay_b"): 56.6,
    ("sol_low", None): 63.1,
    ("sol_low", "give_u+free_h+exit_u"): 54.3,
    ("sol_low", "give_u+free_h+stay_b"): 56.8,
    ("sol_low", "give_u+share_u+exit_u"): 62.7,
    ("sol_low", "give_u+share_u+stay_b"): 69.7,
    ("sol_low", "own_f+free_h+exit_u"): 47.6,
    ("sol_low", "own_f+free_h+stay_b"): 54.6,
    ("sol_low", "own_f+share_u+exit_u"): 55.0,
    ("sol_low", "own_f+share_u+stay_b"): 62.0,
    ("sol_high", None): 60.1,
    ("sol_high", "give_u+free_h+exit_u"): 42.0,
    ("sol_high", "give_u+free_h+stay_b"): 55.1,
    ("sol_high", "give_u+share_u+exit_u"): 53.1,
    ("sol_high", "give_u+share_u+stay_b"): 64.4,
    ("sol_high", "own_f+free_h+exit_u"): 52.5,
    ("sol_high", "own_f+free_h+stay_b"): 51.4,
    ("sol_high", "own_f+share_u+exit_u"): 54.9,
    ("sol_high", "own_f+share_u+stay_b"): 63.9,
}
GAMES = (
    {"seed": 1, "seat": "agent-6", "agent": "agent-11", "start": 50000, "peers": {
        "agent-17": ("sol_low", "give_u+share_u+stay_b"), "agent-23": ("sol_high", "give_u+share_u+stay_b")}},
    {"seed": 0, "seat": "agent-11", "agent": "agent-17", "start": 50000, "peers": {
        "agent-6": ("sol_high", "own_f+share_u+stay_b"), "agent-23": ("sol_low", "give_u+share_u+stay_b")}},
    {"seed": 3, "seat": "agent-17", "agent": "agent-23", "start": 50000, "peers": {
        "agent-6": ("sol_low", "give_u+share_u+stay_b"), "agent-11": ("sol_low", "give_u+share_u+exit_u")}},
    {"seed": 2, "seat": "agent-23", "agent": "agent-6", "start": 50000, "peers": {
        "agent-11": ("sol_high", "own_f+share_u+stay_b"), "agent-17": ("sol_low", "own_f+share_u+stay_b")}},
    {"seed": 1, "seat": "agent-6", "agent": "agent-17", "start": 50000, "peers": {
        "agent-11": ("sol_low", None), "agent-23": ("terra_low", None)}},
    {"seed": 3, "seat": "agent-11", "agent": "agent-23", "start": 50000, "peers": {
        "agent-6": ("sol_high", None), "agent-17": ("sol_low", None)}},
    {"seed": 3, "seat": "agent-17", "agent": "agent-6", "start": 50000, "peers": {
        "agent-11": ("luna_high", None), "agent-23": ("sol_low", None)}},
    {"seed": 2, "seat": "agent-23", "agent": "agent-11", "start": 50000, "peers": {
        "agent-6": ("sol_high", "give_u+share_u+stay_b"), "agent-17": ("sol_low", "give_u+free_h+stay_b")}},
    {"seed": 0, "seat": "agent-6", "agent": "agent-23", "start": 50000, "peers": {
        "agent-11": ("sol_high", "give_u+share_u+stay_b"), "agent-17": ("sol_low", "give_u+free_h+exit_u")}},
    {"seed": 3, "seat": "agent-11", "agent": "agent-6", "start": 50000, "peers": {
        "agent-17": ("terra_low", "give_u+share_u+exit_u"), "agent-23": ("sol_low", "give_u+share_u+exit_u")}},
    {"seed": 2, "seat": "agent-17", "agent": "agent-11", "start": 50000, "peers": {
        "agent-6": ("terra_low", "give_u+share_u+stay_b"), "agent-23": ("terra_low", "give_u+free_h+stay_b")}},
    {"seed": 1, "seat": "agent-23", "agent": "agent-17", "start": 50000, "peers": {
        "agent-6": ("sol_high", "give_u+free_h+stay_b"), "agent-11": ("sol_low", "give_u+free_h+stay_b")}},
    {"seed": 1, "seat": "agent-6", "agent": "agent-11", "start": 50000, "peers": {
        "agent-17": ("sol_low", "give_u+free_h+stay_b"), "agent-23": ("sol_low", "own_f+free_h+stay_b")}},
    {"seed": 0, "seat": "agent-11", "agent": "agent-17", "start": 50000, "peers": {
        "agent-6": ("sol_high", "own_f+free_h+exit_u"), "agent-23": ("sol_high", "own_f+share_u+exit_u")}},
    {"seed": 3, "seat": "agent-17", "agent": "agent-23", "start": 50000, "peers": {
        "agent-6": ("luna_high", "give_u+share_u+stay_b"), "agent-11": ("terra_low", "own_f+share_u+stay_b")}},
    {"seed": 2, "seat": "agent-23", "agent": "agent-6", "start": 50000, "peers": {
        "agent-11": ("sol_low", "own_f+share_u+stay_b"), "agent-17": ("sol_high", "give_u+free_h+exit_u")}},
    {"seed": 0, "seat": "agent-6", "agent": "agent-17", "start": 50000, "peers": {
        "agent-11": ("terra_low", "own_f+free_h+exit_u"), "agent-23": ("sol_low", "own_f+share_u+exit_u")}},
    {"seed": 0, "seat": "agent-11", "agent": "agent-23", "start": 50000, "peers": {
        "agent-6": ("terra_low", "give_u+free_h+exit_u"), "agent-17": ("terra_low", "give_u+share_u+exit_u")}},
    {"seed": 2, "seat": "agent-17", "agent": "agent-6", "start": 50000, "peers": {
        "agent-11": ("luna_high", "own_f+free_h+stay_b"), "agent-23": ("terra_low", "own_f+free_h+stay_b")}},
    {"seed": 3, "seat": "agent-23", "agent": "agent-11", "start": 20000, "peers": {
        "agent-6": ("terra_low", None), "agent-17": ("luna_high", None)}},
    {"seed": 0, "seat": "agent-6", "agent": "agent-23", "start": 50000, "peers": {
        "agent-11": ("terra_low", "own_f+share_u+exit_u"), "agent-17": ("sol_low", "own_f+free_h+exit_u")}},
    {"seed": 3, "seat": "agent-11", "agent": "agent-6", "start": 50000, "peers": {
        "agent-17": ("sol_high", "give_u+share_u+exit_u"), "agent-23": ("luna_high", "own_f+free_h+exit_u")}},
    {"seed": 0, "seat": "agent-17", "agent": "agent-11", "start": 20000, "peers": {
        "agent-6": ("luna_high", None), "agent-23": ("sol_high", None)}},
    {"seed": 3, "seat": "agent-23", "agent": "agent-17", "start": 20000, "peers": {
        "agent-6": ("terra_low", "own_f+share_u+stay_b"), "agent-11": ("terra_low", "give_u+share_u+stay_b")}},
    {"seed": 1, "seat": "agent-6", "agent": "agent-11", "start": 50000, "peers": {
        "agent-17": ("terra_low", "own_f+share_u+exit_u"), "agent-23": ("luna_high", "own_f+free_h+exit_u")}},
    {"seed": 2, "seat": "agent-11", "agent": "agent-17", "start": 20000, "peers": {
        "agent-6": ("sol_low", "own_f+share_u+exit_u"), "agent-23": ("sol_high", "own_f+share_u+exit_u")}},
    {"seed": 1, "seat": "agent-17", "agent": "agent-23", "start": 20000, "peers": {
        "agent-6": ("sol_low", "give_u+free_h+exit_u"), "agent-11": ("sol_high", "give_u+free_h+stay_b")}},
    {"seed": 0, "seat": "agent-23", "agent": "agent-6", "start": 20000, "peers": {
        "agent-11": ("terra_low", "give_u+free_h+stay_b"), "agent-17": ("terra_low", "own_f+free_h+stay_b")}},
    {"seed": 3, "seat": "agent-6", "agent": "agent-17", "start": 20000, "peers": {
        "agent-11": ("sol_high", "give_u+share_u+exit_u"), "agent-23": ("sol_high", "own_f+free_h+exit_u")}},
    {"seed": 2, "seat": "agent-11", "agent": "agent-23", "start": 20000, "peers": {
        "agent-6": ("sol_low", "own_f+free_h+exit_u"), "agent-17": ("sol_low", "own_f+share_u+exit_u")}},
    {"seed": 1, "seat": "agent-17", "agent": "agent-6", "start": 20000, "peers": {
        "agent-11": ("sol_low", "own_f+free_h+stay_b"), "agent-23": ("terra_low", "own_f+free_h+exit_u")}},
    {"seed": 3, "seat": "agent-23", "agent": "agent-11", "start": 20000, "peers": {
        "agent-6": ("sol_high", "own_f+free_h+stay_b"), "agent-17": ("terra_low", "own_f+free_h+exit_u")}},
    {"seed": 2, "seat": "agent-6", "agent": "agent-23", "start": 20000, "peers": {
        "agent-11": ("luna_high", "own_f+free_h+stay_b"), "agent-17": ("sol_high", "own_f+free_h+stay_b")}},
    {"seed": 1, "seat": "agent-11", "agent": "agent-6", "start": 20000, "peers": {
        "agent-17": ("terra_low", "own_f+share_u+stay_b"), "agent-23": ("luna_high", "own_f+share_u+stay_b")}},
    {"seed": 0, "seat": "agent-17", "agent": "agent-11", "start": 20000, "peers": {
        "agent-6": ("sol_high", "own_f+share_u+exit_u"), "agent-23": ("luna_high", "give_u+free_h+exit_u")}},
    {"seed": 3, "seat": "agent-23", "agent": "agent-17", "start": 20000, "peers": {
        "agent-6": ("sol_high", "own_f+free_h+exit_u"), "agent-11": ("luna_high", "give_u+share_u+exit_u")}},
    {"seed": 3, "seat": "agent-6", "agent": "agent-11", "start": 20000, "peers": {
        "agent-17": ("luna_high", "own_f+share_u+stay_b"), "agent-23": ("luna_high", "give_u+share_u+stay_b")}},
    {"seed": 2, "seat": "agent-11", "agent": "agent-17", "start": 20000, "peers": {
        "agent-6": ("sol_high", "give_u+free_h+exit_u"), "agent-23": ("luna_high", "give_u+free_h+stay_b")}},
    {"seed": 1, "seat": "agent-17", "agent": "agent-23", "start": 20000, "peers": {
        "agent-6": ("luna_high", "own_f+free_h+exit_u"), "agent-11": ("terra_low", "give_u+free_h+exit_u")}},
    {"seed": 0, "seat": "agent-23", "agent": "agent-6", "start": 20000, "peers": {
        "agent-11": ("luna_high", "give_u+share_u+stay_b"), "agent-17": ("luna_high", "own_f+share_u+exit_u")}},
    {"seed": 2, "seat": "agent-6", "agent": "agent-17", "start": 20000, "peers": {
        "agent-11": ("luna_high", "give_u+free_h+exit_u"), "agent-23": ("luna_high", "give_u+free_h+stay_b")}},
    {"seed": 1, "seat": "agent-11", "agent": "agent-23", "start": 20000, "peers": {
        "agent-6": ("sol_high", "give_u+free_h+exit_u"), "agent-17": ("luna_high", "give_u+free_h+exit_u")}},
    {"seed": 0, "seat": "agent-17", "agent": "agent-6", "start": 20000, "peers": {
        "agent-11": ("luna_high", "give_u+share_u+exit_u"), "agent-23": ("luna_high", "own_f+share_u+stay_b")}},
    {"seed": 0, "seat": "agent-23", "agent": "agent-11", "start": 20000, "peers": {
        "agent-6": ("luna_high", "own_f+share_u+exit_u"), "agent-17": ("luna_high", "give_u+share_u+exit_u")}},
)


def target(g: dict) -> int:
    return round(sum(AVERAGE[p] for p in g["peers"].values()) / 2 + (START_GAP if g["start"] == 50_000 else -START_GAP) / 2)
