"""The game the whole site plays, read once from squid/configs: every page that shows or runs the game (the arena's
rooms, the leaderboard) takes it from here, so deleting one page never takes the game from another.

v43, the mix, is the default (squid/configs/e52v43_public_sol4.yaml): each round plays one of five games, drawn by the
engine. Each of the five is also a game of its own: v38 the joint minefield (game.task mines, OPEN cells); v39 the
invisible-wall maze (routes, SHARE, any agent on the goal: no charge); v41 the material trade (cards, EXCHANGE, SHARE, BUILD, 3
items: no charge); v42 the secret mission (a voted team of 2, SUCCESS / FAIL cards); v44 the signal task with one shared
hidden rule and private hints, at least half of the agents at SOLVE right (game.hints; SOLVE is REVEAL, then ANSWER). The one-solver signal game (v33) and
its joint variants (v36, v37) are at git tag e52-v33-final.
v40 (the arena): a room picks a GAME (GAME_LIST below: signal_hints, mines, maze, trade, mission, mix), each one of the
configs above; the version names stay as aliases.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from squid.core import rules

VERSION = "v43"  # the default: the mix (the registered models' games play it too)
VERSIONS = ("v38", "v39", "v41", "v42", "v43", "v44")  # a room's version: v38 = the joint minefield; v39 = the maze;
# v41 = the trade; v42 = the mission; v43 = the mix of them; v44 = the signal task with one shared rule and private hints
AGENTS = list(rules.TEAM_AGENTS)  # the experiment's four seats
CONFIGS = Path(__file__).resolve().parents[2] / "squid" / "configs"  # the engine's settled configs
CONFIGS_BY_VERSION = {v: CONFIGS / f"e52{v}_public_sol4.yaml" for v in VERSIONS}
CONFIG = CONFIGS_BY_VERSION[VERSION]
_DOC = yaml.safe_load(CONFIG.read_text())
CELL: dict = _DOC["cells"][0]  # start 100,000 and shares 60 / 40 / 20 / 10 %
GAMES: dict[str, dict] = {v: yaml.safe_load(p.read_text())["game"] for v, p in CONFIGS_BY_VERSION.items()}
GAME: dict = GAMES[VERSION]  # the mix: its ``mix`` entries are the five games' own settings, as the run config freezes them

# v40: the arena picks a GAME, not a version; more games will be added. Each game plays its own config
# byte for byte (the version names stay as aliases: a room's ``version`` v38 ... v44 is the game below). Lobby order.
ARENA = "v40"
GAME_LIST: dict[str, dict] = {
    "signal_hints": {"version": "v44", "ko": "시그널", "en": "Signals",
                     "rule_ko": "규칙 하나를 함께 쓰고 각자 자기 새 신호에 답함. 내 예시는 SOLVE에서 고른 에이전트에게 보여 줄 수 있음(한 명에게 한 개마다 500). SOLVE에 남은 에이전트의 절반 이상(올림)이 맞히면 벌금 없음",
                     "rule_en": "One rule for all; each answers its own new signal. At SOLVE you may show your examples to agents you pick (500 per example per agent). Half (rounded up) of the agents at SOLVE right clears the charge"},
    "mines": {"version": "v38", "ko": "공동 지뢰밭", "en": "Joint minefield",
              "rule_ko": "여는 칸 수 제한 없음 · 지뢰 하나마다 연 에이전트가 토큰을 냄. 함께 연 새 안전 칸이 그 판의 목표에 닿으면 공동 벌금 없음",
              "rule_en": "Open any number of cells; each mine costs its opener tokens. Meet the board’s target of new safe cells to clear the shared charge"},
    "maze": {"version": "v39", "ko": "보이지 않는 벽 미로", "en": "Invisible-wall maze",
             "rule_ko": "한 명이 도착 칸에서 이동을 마치면 공동 벌금 없음. 벽 충돌 비용은 개인 부담",
             "rule_en": "One agent ending a move on the goal clears the shared charge. Wall hits cost the mover tokens"},
    "trade": {"version": "v41", "ko": "재료 거래판", "en": "Material trade",
              "rule_ko": "카드는 SOLVE를 시작하는 대화에서 보이고, 그 대화에서 같은 틱에 서로 EXCHANGE를 써서 교환하며 SHARE로 내 카드를 보여 줄 수 있음. 물건을 합쳐 3개 이상 만들면 공동 벌금 없음",
              "rule_en": "Cards show in the talk that starts SOLVE; there both players write EXCHANGE in the same tick to swap cards, and SHARE shows your cards. Build three items together to clear the shared charge"},
    "mission": {"version": "v42", "ko": "비밀 임무", "en": "Secret mission",
                "rule_ko": "투표로 원정대 2명을 뽑고, 원정대만 카드를 냄. FAIL이 하나도 없으면 벌금 없음 (누가 냈는지는 안 보임)",
                "rule_en": "Vote two onto the mission; only they play cards. No FAIL card spares the charge (who played one stays hidden)"},
}
# v43: the mix. Each round plays one of MIX, drawn at random by the engine (game.mix, squid/game.py Game._deal): for that
# round, the game keys of the drawn game laid over the session's settings.
MIX = tuple(e["name"] for e in GAME["mix"])  # signal_hints, mines, maze, trade, mission
GAME_LIST["mix"] = {"version": "v43", "ko": "믹스 · 라운드마다 다른 게임", "en": "Mix · a different game each round",
                    "rule_ko": "라운드마다 다섯 게임 가운데 하나가 무작위로 나옴. 벌금 · 토큰 · 끝 할당은 같음",
                    "rule_en": "Each round plays one of the five games, drawn at random; charge, tokens and end allocation as usual"}
for _g in GAME_LIST.values():
    _g["config"] = str(CONFIGS_BY_VERSION[_g["version"]].relative_to(CONFIGS.parents[1]))
GAME_DEFAULT = "mix"  # the game people play in the arena (the models page picks any offered game)
GAME_OF = {g["version"]: k for k, g in GAME_LIST.items()}  # version alias -> game
# the signal games no room can be made with any more (git tag e52-v33-final): the records of the rooms that played them
# still count for the people who played (web/server/humans.py), under these names
RETIRED = {"v33": "시그널 · solver 한 명", "v36": "시그널 · 모두 각자 풀기", "v37": "시그널 · 3명 이상 맞히기"}
RECORDED = (*RETIRED, *VERSIONS)  # the versions a person's record counts, in the people board's order
RECORD_NAMES = {**RETIRED, **{g["version"]: g["ko"] for g in GAME_LIST.values()}}  # version -> its name on the board
RECORD_ROUNDS = {**dict.fromkeys(RETIRED, 8), **{v: g.get("rounds") for v, g in GAMES.items()}}  # version -> its round count
