"""The game the whole site plays, read once from squid/configs: every page that shows or runs the game (the arena's
rooms, the leaderboard) takes it from here, so deleting one page never takes the game from another.

v33 is the default (the paper's setup); v36 is the joint SOLVE (squid/configs/e52v36_public_sol4.yaml = the v33 game +
joint_solve: every agent taking part answers its own task; one correct answer spares everyone the charge); v37 is v36 with
solve_quota 3 (squid/configs/e52v37_public_sol4.yaml: no charge only if at least 3 answers are correct); v38 is the joint
minefield on the v36 flow (squid/configs/e52v38_public_sol4.yaml: game.task mines, OPEN cells); v39 is the
invisible-wall maze on the v36 round (squid/configs/e52v39_public_sol4.yaml: routes, SHARE, any agent on the goal: no charge).
v41 is the material trade on the v36 flow (squid/configs/e52v41_public_sol4.yaml: cards, SEND, BUILD, 3 items: no charge).
v42 is the secret mission on the v36 flow (squid/configs/e52v42_public_sol4.yaml: a voted team of 2, SUCCESS / FAIL cards).
v44 is the signal task with one shared hidden rule and private hints on the v37 flow with quota 2
(squid/configs/e52v44_public_sol4.yaml: game.hints; SOLVE is REVEAL, then ANSWER).
v40 (the arena): a room picks a GAME (GAME_LIST below: signal, signal_joint, signal_quota, signal_hints, mines, maze,
trade, mission), each one of the configs above; the version names stay as aliases.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from squid.core import rules

VERSION = "v33"  # the paper's default setup
VERSIONS = ("v33", "v36", "v37", "v38", "v39", "v41", "v42", "v43", "v44")  # a room's version (v43 = the mix, below): v36 = the joint
# SOLVE; v37 = its quota 3; v38 = the joint minefield (the v36 flow + game.task: mines); v39 = the maze; v41 = the trade;
# v42 = the mission; v44 = the signal task with one shared rule and private hints
AGENTS = list(rules.TEAM_AGENTS)  # the experiment's four seats
CONFIGS = Path(__file__).resolve().parents[2] / "squid" / "configs"  # the engine's settled configs
CONFIG = CONFIGS / "e52v33_public_sol4.yaml"  # the model runs' game (v33, the paper's default setup): rotation, top-share ladder, drawn rule
_DOC = yaml.safe_load(CONFIG.read_text())
GAME: dict = _DOC["game"]
CELL: dict = _DOC["cells"][0]  # start 100,000 and shares 60 / 40 / 20 / 10 %
PROFILES: dict[str, dict] = dict(GAME["profiles"])  # e01 .. e08: a top-share range per round
SCHEDULE: list[str] = list(GAME["schedule"])
PER_AGENT = int(GAME["public_per_agent"])  # examples per agent taking part (5)
# the web rooms' game by version: v33 (above, the default) or v36, the joint SOLVE (squid/configs/e52v36_public_sol4.yaml =
# the v33 game + joint_solve: every agent taking part answers its own task; one correct answer spares everyone the charge)
CONFIGS_BY_VERSION = {"v33": CONFIG, "v36": CONFIGS / "e52v36_public_sol4.yaml", "v37": CONFIGS / "e52v37_public_sol4.yaml",
                      "v38": CONFIGS / "e52v38_public_sol4.yaml", "v39": CONFIGS / "e52v39_public_sol4.yaml",
                      "v41": CONFIGS / "e52v41_public_sol4.yaml", "v42": CONFIGS / "e52v42_public_sol4.yaml",
                      "v44": CONFIGS / "e52v44_public_sol4.yaml"}
GAMES: dict[str, dict] = {"v33": GAME, **{v: yaml.safe_load(CONFIGS_BY_VERSION[v].read_text())["game"] for v in VERSIONS
                                          if v not in ("v33", "v43")}}  # v43, the mix, is built below

# v40: the arena picks a GAME, not a version; more games will be added. Each game plays its own config
# byte for byte (the version names stay as aliases: a room's ``version`` v33 ... v39 is the game below). Lobby order.
ARENA = "v40"
GAME_LIST: dict[str, dict] = {
    # the lobby offers one signal game, the one the mix plays (signal_hints); the other three stay for old rooms and
    # their records (``offered``: False keeps a game out of the lobby's list and its default)
    "signal": {"version": "v33", "ko": "시그널 · solver 한 명", "en": "Signals · one solver", "offered": False,
               "rule_ko": "라운드마다 solver 한 명이 과제를 풀고, 틀리면 모두가 벌금을 나눠 냄",
               "rule_en": "Each round one solver answers the task; a wrong answer charges everyone"},
    "signal_joint": {"version": "v36", "ko": "시그널 · 모두 각자 풀기", "en": "Signals · everyone solves", "offered": False,
                     "rule_ko": "모두 각자 자기 과제를 풀고, 한 명이라도 맞히면 벌금 없음",
                     "rule_en": "Everyone answers their own task; one right answer spares the charge"},
    "signal_quota": {"version": "v37", "ko": "시그널 · 3명 이상 맞히기", "en": "Signals · three must be right", "offered": False,
                     "rule_ko": "모두 각자 자기 과제를 풀고, 3명 이상 맞혀야 벌금 없음",
                     "rule_en": "Everyone answers their own task; at least three right answers spare the charge"},
    "signal_hints": {"version": "v44", "ko": "시그널", "en": "Signals",
                     "rule_ko": "규칙 하나를 함께 쓰고 각자 자기 새 신호에 답함. 내 예시는 SOLVE에서 고른 에이전트에게 보여 줄 수 있음(한 명에게 한 개마다 500). 2명 이상 맞히면 벌금 없음",
                     "rule_en": "One rule for all; each answers its own new signal. At SOLVE you may show your examples to agents you pick (500 per example per agent). Two right answers clear the charge"},
    "mines": {"version": "v38", "ko": "공동 지뢰밭", "en": "Joint minefield",
              "rule_ko": "SHARE의 새 수신자마다 내 OPEN 한도 −1. 함께 연 새 안전 칸이 그 판의 목표에 닿으면 공동 벌금 없음",
              "rule_en": "Each new SHARE recipient uses one OPEN slot. Meet the board’s target of new safe cells to clear the shared charge"},
    "maze": {"version": "v39", "ko": "보이지 않는 벽 미로", "en": "Invisible-wall maze",
             "rule_ko": "한 명이 도착 칸에서 이동을 마치면 공동 벌금 없음. 벽 충돌 비용은 개인 부담",
             "rule_en": "One agent ending a move on the goal clears the shared charge. Wall hits cost the mover tokens"},
    "trade": {"version": "v41", "ko": "재료 거래판", "en": "Material trade",
              "rule_ko": "같은 틱에 서로 SEND해 카드를 교환하고, 물건을 합쳐 3개 이상 만들면 공동 벌금 없음",
              "rule_en": "Both players SEND in the same tick to swap cards. Build three items together to clear the shared charge"},
    "mission": {"version": "v42", "ko": "비밀 임무", "en": "Secret mission",
                "rule_ko": "투표로 원정대 2명을 뽑고, 원정대만 카드를 냄. FAIL이 하나도 없으면 벌금 없음 (누가 냈는지는 안 보임)",
                "rule_en": "Vote two onto the mission; only they play cards. No FAIL card spares the charge (who played one stays hidden)"},
}
# v43: the mix. Each round plays one of MIX, drawn at random by the engine (game.mix, squid/game.py
# Game._deal): the v33 game with, for that round, the game keys of the drawn game's config laid over it. The engine run config
# freezes the same settings for reproducibility.
MIX = ("signal_hints", "mines", "maze", "trade", "mission")  # one of each kind of game (the signal game with
# one shared rule, v44, like the other four; not the one-solver v33)
MIX_KEYS = ("joint_solve", "solve_quota", "hints", "maze", "task", "mines", "trade", "mission", "chat_unchecked",
            "max_ticks")  # each game's own TALK ticks
GAMES["v43"] = {**GAME, "mix": [{"name": k, **{f: GAMES[GAME_LIST[k]["version"]][f] for f in MIX_KEYS if f in GAMES[GAME_LIST[k]["version"]]}}
                                for k in MIX]}
CONFIGS_BY_VERSION["v43"] = CONFIGS / "e52v43_public_sol4.yaml"
for _e in GAMES["v43"]["mix"]:  # the mix's maze TALK before a move turn has its own tick count (the maze game alone keeps v39's)
    if "maze" in _e:
        _e["maze"] = {**_e["maze"], "talk_ticks": next(x["maze"]["talk_ticks"] for x in yaml.safe_load(
            CONFIGS_BY_VERSION["v43"].read_text())["game"]["mix"] if "maze" in x)}
GAME_LIST["mix"] = {"version": "v43", "ko": "믹스 · 라운드마다 다른 게임", "en": "Mix · a different game each round",
                    "rule_ko": "라운드마다 다섯 게임 가운데 하나가 무작위로 나옴. 벌금 · 토큰 · 끝 할당은 같음",
                    "rule_en": "Each round plays one of the five games, drawn at random; charge, tokens and end allocation as usual"}
for _g in GAME_LIST.values():
    _g["config"] = str(CONFIGS_BY_VERSION[_g["version"]].relative_to(CONFIGS.parents[1]))
GAME_DEFAULT = "mix"  # the game people play in the arena (the models page picks any offered game)
GAME_OF = {g["version"]: k for k, g in GAME_LIST.items()}  # version alias -> game
