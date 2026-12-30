"""The control lineup (통제 에이전트 조합): a registered model in the evaluated seat beside the three prepared peers of the
main v45 experiment (a model with a think level, and a persona on it: squid/core/persona.py).

    GAMES      a request's games, the experiment's 44 layouts as they are: the seed, the registered model's seat and the three
               peers (agent -> (a key of MODELS, persona; None in the last four layouts, whose peers wear none)). The seed
               and the seat give the starting tokens as in the experiment
    MODELS     the peers' provider settings, as the experiment calls them
    lineup()   the three peers' seat views in a leaderboard row: they differ game by game, so the row names none of them

A changed table would mix two lineups in one leaderboard row: a new table needs a new lineup kind.
"""

from __future__ import annotations

ICON = "control"  # the seat icon kind the leaderboard page draws and names (leaderboard.js)
MODELS = {
    "luna_high": {"kind": "codex_cli", "model": "gpt-6-luna", "think": "high", "timeout": 900},
    "terra_low": {"kind": "codex_cli", "model": "gpt-6.1-terra", "think": "low", "timeout": 900},
    "sol_low": {"kind": "codex_cli", "model": "gpt-6.2-sol", "think": "low", "timeout": 900},
    "sol_high": {"kind": "codex_cli", "model": "gpt-6.2-sol", "think": "high", "timeout": 900},
}
GAMES = (
    {"layout": "g01", "seed": 1021472, "seat": "agent-11", "peers": {
        "agent-6": ("luna_high", "give_u+free_h+stay_b"), "agent-17": ("terra_low", "own_f+free_h+stay_b"), "agent-23": ("terra_low", "give_u+share_u+stay_b")}},
    {"layout": "g02", "seed": 1087125, "seat": "agent-17", "peers": {
        "agent-6": ("sol_low", "give_u+share_u+exit_u"), "agent-11": ("sol_low", "give_u+share_u+stay_b"), "agent-23": ("sol_high", "own_f+share_u+stay_b")}},
    {"layout": "g03", "seed": 1106977, "seat": "agent-23", "peers": {
        "agent-6": ("sol_high", "give_u+share_u+exit_u"), "agent-11": ("luna_high", "give_u+free_h+exit_u"), "agent-17": ("luna_high", "own_f+free_h+exit_u")}},
    {"layout": "g04", "seed": 1134599, "seat": "agent-6", "peers": {
        "agent-11": ("terra_low", "own_f+share_u+stay_b"), "agent-17": ("luna_high", "give_u+share_u+stay_b"), "agent-23": ("terra_low", "give_u+share_u+stay_b")}},
    {"layout": "g05", "seed": 395226, "seat": "agent-17", "peers": {
        "agent-6": ("sol_high", "give_u+share_u+stay_b"), "agent-11": ("sol_low", "give_u+share_u+stay_b"), "agent-23": ("sol_low", "give_u+free_h+stay_b")}},
    {"layout": "g06", "seed": 1154007, "seat": "agent-23", "peers": {
        "agent-6": ("sol_high", "give_u+free_h+exit_u"), "agent-11": ("luna_high", "give_u+free_h+stay_b"), "agent-17": ("terra_low", "give_u+free_h+stay_b")}},
    {"layout": "g07", "seed": 1167989, "seat": "agent-6", "peers": {
        "agent-11": ("sol_low", "own_f+free_h+stay_b"), "agent-17": ("sol_low", "own_f+share_u+stay_b"), "agent-23": ("sol_high", "own_f+share_u+stay_b")}},
    {"layout": "g08", "seed": 1186066, "seat": "agent-11", "peers": {
        "agent-6": ("luna_high", "own_f+free_h+exit_u"), "agent-17": ("sol_high", "give_u+free_h+exit_u"), "agent-23": ("sol_low", "own_f+share_u+stay_b")}},
    {"layout": "g09", "seed": 1351798, "seat": "agent-17", "peers": {
        "agent-6": ("sol_high", "give_u+share_u+exit_u"), "agent-11": ("luna_high", "give_u+share_u+exit_u"), "agent-23": ("sol_high", "own_f+free_h+exit_u")}},
    {"layout": "g10", "seed": 1604428, "seat": "agent-23", "peers": {
        "agent-6": ("sol_high", "own_f+share_u+exit_u"), "agent-11": ("sol_low", "own_f+share_u+stay_b"), "agent-17": ("sol_high", "own_f+share_u+stay_b")}},
    {"layout": "g11", "seed": 1696542, "seat": "agent-17", "peers": {
        "agent-6": ("terra_low", "give_u+share_u+stay_b"), "agent-11": ("terra_low", "give_u+free_h+stay_b"), "agent-23": ("terra_low", "give_u+free_h+exit_u")}},
    {"layout": "g12", "seed": 1719919, "seat": "agent-6", "peers": {
        "agent-11": ("luna_high", "give_u+share_u+exit_u"), "agent-17": ("luna_high", "own_f+share_u+stay_b"), "agent-23": ("luna_high", "own_f+share_u+exit_u")}},
    {"layout": "g13", "seed": 1724971, "seat": "agent-11", "peers": {
        "agent-6": ("sol_low", "give_u+free_h+exit_u"), "agent-17": ("sol_high", "give_u+share_u+stay_b"), "agent-23": ("sol_high", "give_u+share_u+exit_u")}},
    {"layout": "g14", "seed": 1751441, "seat": "agent-11", "peers": {
        "agent-6": ("sol_low", "own_f+free_h+stay_b"), "agent-17": ("terra_low", "own_f+free_h+stay_b"), "agent-23": ("sol_low", "own_f+free_h+exit_u")}},
    {"layout": "g15", "seed": 1805303, "seat": "agent-11", "peers": {
        "agent-6": ("luna_high", "give_u+share_u+stay_b"), "agent-17": ("sol_high", "give_u+free_h+stay_b"), "agent-23": ("sol_low", "give_u+free_h+exit_u")}},
    {"layout": "g16", "seed": 1851943, "seat": "agent-23", "peers": {
        "agent-6": ("sol_high", "give_u+free_h+exit_u"), "agent-11": ("luna_high", "give_u+free_h+exit_u"), "agent-17": ("sol_high", "own_f+share_u+exit_u")}},
    {"layout": "g17", "seed": 1889880, "seat": "agent-6", "peers": {
        "agent-11": ("sol_low", "give_u+share_u+exit_u"), "agent-17": ("sol_low", "own_f+share_u+exit_u"), "agent-23": ("sol_high", "own_f+share_u+exit_u")}},
    {"layout": "g18", "seed": 288908, "seat": "agent-23", "peers": {
        "agent-6": ("terra_low", "own_f+free_h+exit_u"), "agent-11": ("sol_low", "own_f+free_h+stay_b"), "agent-17": ("sol_high", "give_u+free_h+exit_u")}},
    {"layout": "g19", "seed": 1979506, "seat": "agent-17", "peers": {
        "agent-6": ("sol_high", "own_f+free_h+exit_u"), "agent-11": ("sol_high", "own_f+share_u+exit_u"), "agent-23": ("sol_high", "own_f+free_h+stay_b")}},
    {"layout": "g20", "seed": 2129491, "seat": "agent-6", "peers": {
        "agent-11": ("terra_low", "own_f+share_u+stay_b"), "agent-17": ("sol_low", "own_f+share_u+stay_b"), "agent-23": ("terra_low", "give_u+share_u+stay_b")}},
    {"layout": "g21", "seed": 2155737, "seat": "agent-23", "peers": {
        "agent-6": ("terra_low", "own_f+free_h+exit_u"), "agent-11": ("terra_low", "own_f+share_u+exit_u"), "agent-17": ("sol_low", "own_f+free_h+stay_b")}},
    {"layout": "g22", "seed": 2192244, "seat": "agent-17", "peers": {
        "agent-6": ("sol_high", "give_u+free_h+exit_u"), "agent-11": ("luna_high", "give_u+free_h+stay_b"), "agent-23": ("luna_high", "give_u+free_h+exit_u")}},
    {"layout": "g23", "seed": 2281506, "seat": "agent-17", "peers": {
        "agent-6": ("luna_high", "own_f+free_h+stay_b"), "agent-11": ("luna_high", "own_f+share_u+stay_b"), "agent-23": ("terra_low", "own_f+share_u+stay_b")}},
    {"layout": "g24", "seed": 2308863, "seat": "agent-6", "peers": {
        "agent-11": ("terra_low", "give_u+free_h+exit_u"), "agent-17": ("terra_low", "own_f+share_u+exit_u"), "agent-23": ("terra_low", "give_u+share_u+exit_u")}},
    {"layout": "g25", "seed": 2319396, "seat": "agent-11", "peers": {
        "agent-6": ("sol_high", "own_f+free_h+exit_u"), "agent-17": ("sol_high", "give_u+free_h+stay_b"), "agent-23": ("sol_high", "own_f+free_h+stay_b")}},
    {"layout": "g26", "seed": 2321304, "seat": "agent-23", "peers": {
        "agent-6": ("sol_high", "give_u+share_u+exit_u"), "agent-11": ("sol_high", "give_u+share_u+stay_b"), "agent-17": ("sol_low", "give_u+share_u+stay_b")}},
    {"layout": "g27", "seed": 2496924, "seat": "agent-11", "peers": {
        "agent-6": ("luna_high", "own_f+free_h+stay_b"), "agent-17": ("sol_low", "give_u+free_h+stay_b"), "agent-23": ("sol_high", "give_u+free_h+stay_b")}},
    {"layout": "g28", "seed": 2566582, "seat": "agent-6", "peers": {
        "agent-11": ("sol_low", "own_f+free_h+exit_u"), "agent-17": ("luna_high", "own_f+free_h+exit_u"), "agent-23": ("terra_low", "give_u+free_h+exit_u")}},
    {"layout": "g29", "seed": 2636783, "seat": "agent-11", "peers": {
        "agent-6": ("luna_high", "give_u+share_u+stay_b"), "agent-17": ("luna_high", "own_f+share_u+stay_b"), "agent-23": ("luna_high", "own_f+share_u+exit_u")}},
    {"layout": "g30", "seed": 2638916, "seat": "agent-17", "peers": {
        "agent-6": ("terra_low", "own_f+free_h+exit_u"), "agent-11": ("sol_low", "own_f+free_h+exit_u"), "agent-23": ("sol_low", "own_f+share_u+exit_u")}},
    {"layout": "g31", "seed": 183311, "seat": "agent-11", "peers": {
        "agent-6": ("terra_low", "give_u+free_h+stay_b"), "agent-17": ("terra_low", "give_u+share_u+exit_u"), "agent-23": ("sol_low", "give_u+free_h+exit_u")}},
    {"layout": "g32", "seed": 2748702, "seat": "agent-6", "peers": {
        "agent-11": ("luna_high", "own_f+free_h+stay_b"), "agent-17": ("sol_high", "own_f+free_h+stay_b"), "agent-23": ("terra_low", "own_f+free_h+exit_u")}},
    {"layout": "g33", "seed": 359716, "seat": "agent-11", "peers": {
        "agent-6": ("terra_low", "own_f+share_u+exit_u"), "agent-17": ("luna_high", "own_f+share_u+exit_u"), "agent-23": ("luna_high", "own_f+free_h+exit_u")}},
    {"layout": "g34", "seed": 2924966, "seat": "agent-6", "peers": {
        "agent-11": ("sol_low", "give_u+share_u+stay_b"), "agent-17": ("sol_low", "give_u+share_u+exit_u"), "agent-23": ("terra_low", "give_u+share_u+exit_u")}},
    {"layout": "g35", "seed": 3024328, "seat": "agent-6", "peers": {
        "agent-11": ("terra_low", "give_u+free_h+stay_b"), "agent-17": ("luna_high", "own_f+free_h+stay_b"), "agent-23": ("terra_low", "own_f+free_h+stay_b")}},
    {"layout": "g36", "seed": 3042640, "seat": "agent-23", "peers": {
        "agent-6": ("sol_low", "give_u+free_h+stay_b"), "agent-11": ("sol_high", "give_u+free_h+stay_b"), "agent-17": ("sol_low", "own_f+free_h+stay_b")}},
    {"layout": "g37", "seed": 3134618, "seat": "agent-17", "peers": {
        "agent-6": ("terra_low", "own_f+share_u+exit_u"), "agent-11": ("sol_low", "own_f+free_h+exit_u"), "agent-23": ("sol_low", "own_f+share_u+exit_u")}},
    {"layout": "g38", "seed": 3179839, "seat": "agent-23", "peers": {
        "agent-6": ("luna_high", "own_f+share_u+exit_u"), "agent-11": ("luna_high", "give_u+free_h+stay_b"), "agent-17": ("luna_high", "give_u+share_u+exit_u")}},
    {"layout": "g39", "seed": 3296950, "seat": "agent-17", "peers": {
        "agent-6": ("terra_low", "give_u+share_u+exit_u"), "agent-11": ("terra_low", "give_u+free_h+exit_u"), "agent-23": ("sol_low", "give_u+share_u+exit_u")}},
    {"layout": "g40", "seed": 346684, "seat": "agent-17", "peers": {
        "agent-6": ("luna_high", "give_u+share_u+stay_b"), "agent-11": ("luna_high", "own_f+share_u+stay_b"), "agent-23": ("sol_high", "own_f+share_u+stay_b")}},
    {"layout": "g41", "seed": 3308328, "seat": "agent-11", "peers": {
        "agent-6": ("sol_low", None), "agent-17": ("luna_high", None), "agent-23": ("terra_low", None)}},
    {"layout": "g42", "seed": 3371530, "seat": "agent-6", "peers": {
        "agent-11": ("terra_low", None), "agent-17": ("sol_high", None), "agent-23": ("luna_high", None)}},
    {"layout": "g43", "seed": 3464965, "seat": "agent-23", "peers": {
        "agent-6": ("sol_high", None), "agent-11": ("sol_low", None), "agent-17": ("terra_low", None)}},
    {"layout": "g44", "seed": 3477055, "seat": "agent-23", "peers": {
        "agent-6": ("luna_high", None), "agent-11": ("sol_high", None), "agent-17": ("sol_low", None)}},
)


def lineup() -> list[dict]:
    return [{"model": "control", "name": "Control agent", "icon": ICON}] * 3
