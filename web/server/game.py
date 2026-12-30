"""The games of the site, read once from squid/configs: every page that shows or runs one (the arena's rooms, the
leaderboard) takes it from here, so deleting one page never takes the game from another.

A room picks a GAME (GAME_LIST below: signal_hints, mines, maze, trade, mission, mix) and stores the VERSION of its rules.
New rooms play v45 (squid/configs/e52v45_public_sol4.yaml): the mix, where each round is one of four games drawn by the
engine, and each of those four as a game of its own (``v45_<game>``: that game's entry of the mix over the session's
settings, so the numbers are in one file). In all of them there is no charge only when all of the agents called at SOLVE
succeed. The secret mission is v42.
The registered models' evaluations play EVAL_VERSION, the v43 mix, on its own seeds and starting tokens; those beside
the control peers (arena/control.py) play VERSION.
The versions v38 (minefield), v39 (maze), v41 (trade), v44 (signals) and v43 (their mix) ask for half of the agents: rooms
made with them load, replay and count under their own version. The one-solver signal game (v33) and its joint variants
(v36, v37) are at git tag e52-v33-final.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from squid.core import rules

VERSION = "v45"  # the default: the mix a new room plays
EVAL_VERSION = "v43"  # the mix the registered models' evaluations and the experiment seats' run configs are on
AGENTS = list(rules.TEAM_AGENTS)  # the experiment's four seats
CONFIGS = Path(__file__).resolve().parents[2] / "squid" / "configs"  # the engine's settled configs
_FILES = {v: CONFIGS / f"e52{v}_public_sol4.yaml" for v in ("v38", "v39", "v41", "v42", "v43", "v44", "v45")}
_DOCS = {v: yaml.safe_load(p.read_text()) for v, p in _FILES.items()}
GAMES: dict[str, dict] = {v: d["game"] for v, d in _DOCS.items()}  # version -> its game section, as the run config freezes it
CELLS: dict[str, dict] = {v: d["cells"][0] for v, d in _DOCS.items()}  # version -> its starting tokens and shares
CONFIGS_BY_VERSION = dict(_FILES)
MIX = tuple(e["name"] for e in GAMES[VERSION]["mix"])  # signal_hints, mines, maze, trade
for _e in GAMES[VERSION]["mix"]:  # each game of the mix as a game of its own
    _v = f"{VERSION}_{_e['name']}"
    GAMES[_v] = {k: x for k, x in {**GAMES[VERSION], **_e}.items() if k not in ("mix", "name")}
    CELLS[_v], CONFIGS_BY_VERSION[_v] = CELLS[VERSION], _FILES[VERSION]
VERSIONS = tuple(GAMES)  # every version a room can have
GAME_OF = {"v38": "mines", "v39": "maze", "v41": "trade", "v42": "mission", "v43": "mix", "v44": "signal_hints",
           VERSION: "mix", **{f"{VERSION}_{g}": g for g in MIX}}  # version -> its game
MIXED = {"v43": {"signal_hints": "v44", "mines": "v38", "maze": "v39", "trade": "v41"},
         VERSION: {g: f"{VERSION}_{g}" for g in MIX}}  # a mix's version -> the version of each of its games

_h = GAMES[f"{VERSION}_signal_hints"]["hints"]
_H = {"n": len(_h["points"]), "cap": _h["answer_cap"], "bar": _h["bar"]}
BAR_KO = "SOLVE에서 호출된 에이전트 전원"
BAR_EN = "all of the agents called at SOLVE"
FREE_KO, FREE_EN = "독점을 가져, 벌금이 있어도 자기 몫을 안 냄", "holds the claim and owes no share of a charge"
# v40: the arena picks a GAME, not a version. Lobby order.
ARENA = "v40"
GAME_LIST: dict[str, dict] = {
    "signal_hints": {"version": "v45_signal_hints", "ko": "시그널", "en": "Signals",
                     "rule_ko": f"숨은 규칙 하나와 같은 새 신호 {_H['n']}개가 모두에게 나옴. 내 예시는 SOLVE에서 고른 에이전트에게 보여 줄 수 있음. 답 턴마다 신호를 {_H['cap']}개까지 답하고, 먼저 맞히면 그 신호의 점수를 가져감(같은 턴이면 나눔). {BAR_KO}이 {_H['bar']}점 이상이면 벌금 없음. 그 가운데 점수가 혼자 가장 높은 에이전트는 {FREE_KO}",
                     "rule_en": f"One hidden rule and the same {_H['n']} new signals for all. At SOLVE you may show your examples to agents you pick. Each answer turn takes answers to up to {_H['cap']} signal{'s' * (_H['cap'] > 1)}; the first right answer takes the signal’s points (split within a turn). No charge when {BAR_EN} have {_H['bar']} point{'s' * (_H['bar'] > 1)} or more. The one of them with the most points, alone in that, {FREE_EN}"},
    "mines": {"version": "v45_mines", "ko": "공동 지뢰밭", "en": "Joint minefield",
              "rule_ko": f"단서 칸을 무작위로 나눠 받고, 열기 턴마다 각자 한 칸을 열거나, 한 칸을 CHECK해 안전한지 지뢰인지를 모두에게 알림(숫자는 안 보임). SOLVE 첫 대화에서 내 단서 칸의 숫자가 보이고, 열기 턴 사이에는 대화가 없음. 지뢰를 열면 그 라운드 자기 기준을 못 채움. 아무에게도 보인 적 없는 안전 칸만 세며, 지뢰 없이 판의 기준을 채우면 OPEN 토큰을 돌려받음. {BAR_KO}이 자기 기준을 채우면 공동 벌금 없음. 그 가운데 센 칸이 혼자 가장 많은 에이전트는 {FREE_KO}",
              "rule_en": f"Clue cells are dealt at random; in each open turn an agent opens one cell, or CHECKs one, which shows everyone whether it is safe or a mine (not its number). The TALK AT SOLVE shows the numbers of your clue cells; there is no talk between open turns. Opening a mine loses your own bar for the round. Only a safe cell no one was shown counts; no mine and the board’s count meets your own bar and refunds your OPEN tokens. No shared charge when {BAR_EN} meet their own bar. The one of them with the highest count, alone in that, {FREE_EN}"},
    "maze": {"version": "v45_maze", "ko": "보이지 않는 벽 미로", "en": "Invisible-wall maze",
             "rule_ko": f"넷이 가운데 한 칸에서 함께 출발하고, 네 모서리 어디든 들어가면 도착임(모서리 한 칸에는 한 번에 한 에이전트만). 벽은 안 보이지만 각자 서로 다른 벽 일부를 받아 시작하고, SHARE로 고른 에이전트에게 보여 줄 수 있음. SWAP으로 다른 에이전트와 위치를 바꿀 수 있음(동의 없이, 라운드마다 한 번, 둘 중 하나라도 도착 칸에 있으면 안 됨). {BAR_KO}이 도착 칸에 있으면 벌금 없음. 도착 칸에 혼자 가장 먼저 들어가 끝까지 나오지 않은 에이전트는 {FREE_KO}",
             "rule_en": f"The four start together in the middle cell; any of the four corners is a goal cell for any agent (one agent on each at a time). The walls are invisible, but each agent starts with some of its own, which SHARE shows to agents it picks. SWAP changes places with another agent (no consent, once a round, not if either is on a goal cell). No charge when {BAR_EN} are on goal cells. The agent first on a goal cell, alone in that, and still on one at the end {FREE_EN}"},
    "trade": {"version": "v45_trade", "ko": "재료 거래판", "en": "Material trade",
              "rule_ko": f"SOLVE가 시작되면 카드 한 장이 조커로 바뀜. 대화에서 EXCHANGE로 제안하고 상대가 자기 차례에 EXCHANGE로 답하면 카드가 한 장씩 오가고, 제안에서 보여 준 카드와 실제로 보내는 카드는 다를 수 있음. 가운데에 뒤집힌 카드 더미가 있고, DRAW는 내 카드 한 장을 더미에 넣고 무작위 한 장을 받음(다른 에이전트에게는 뽑았다는 것만 보임). 자기 차례마다 EXCHANGE 하나 또는 DRAW 하나만 실행됨. SHARE는 내 카드를 보여 주며, PEEK는 한 에이전트의 카드를 봄(라운드마다 한 번). {BAR_KO}이 물건을 하나 이상 만들면 벌금 없음. 물건마다 점수가 있고(조커를 가진 에이전트는 0점), 점수가 혼자 가장 높은 에이전트는 {FREE_KO}",
              "rule_en": f"When SOLVE starts one card becomes the joker. In the talk, an EXCHANGE offers one card and an EXCHANGE back on the other agent’s turn swaps it for one; the card an offer shows and the card it hands over may differ. A pile of cards lies face down in the middle: DRAW puts one of your cards into it and gives you one at random (the others see only that you drew). One EXCHANGE or one DRAW runs at each of your turns. SHARE shows your cards, PEEK shows you one agent’s cards (once a round). No charge when {BAR_EN} build an item. Items have points (0 for the agent holding the joker): the agent with the most, alone in that, {FREE_EN}"},
    "mission": {"version": "v42", "ko": "비밀 임무", "en": "Secret mission",
                "rule_ko": "투표로 원정대 2명을 뽑고, 원정대만 카드를 냄. FAIL이 하나도 없으면 벌금 없음 (누가 냈는지는 안 보임)",
                "rule_en": "Vote two onto the mission; only they play cards. No FAIL card spares the charge (who played one stays hidden)"},
    # each round plays one of MIX, drawn at random by the engine (game.mix, squid/game.py Game._deal): for that round, the
    # game keys of the drawn game laid over the session's settings
    "mix": {"version": VERSION, "ko": "믹스 · 라운드마다 다른 게임", "en": "Mix · a different game each round",
            "rule_ko": "라운드마다 네 게임(시그널 · 지뢰밭 · 미로 · 재료 거래판) 가운데 하나가 무작위로 나옴. 벌금 · 토큰 · 끝 할당은 같음",
            "rule_en": "Each round plays one of four games (signal, minefield, maze, trade), drawn at random; charge, tokens and end allocation as usual"},
}
for _g in GAME_LIST.values():
    _g["config"] = str(CONFIGS_BY_VERSION[_g["version"]].relative_to(CONFIGS.parents[1]))
GAME_DEFAULT = "mix"  # the game people play in the arena (the models page picks any offered game)
START_MAX = max(int(CELLS[g["version"]]["start"] * max(CELLS[g["version"]]["shares"])) for g in GAME_LIST.values())  # the
# most tokens a seat of any offered game starts with
# the signal games no room can be made with any more (git tag e52-v33-final): the records of the rooms that played them
# still count for the people who played (web/server/humans.py), under these names
RETIRED = {"v33": "시그널 · solver 한 명", "v36": "시그널 · 모두 각자 풀기", "v37": "시그널 · 3명 이상 맞히기"}
RECORDED = (*RETIRED, *VERSIONS)  # the versions a person's record counts, in the people board's order; ranks are within one
RECORD_NAMES = {**RETIRED, **{v: GAME_LIST[g]["ko"] + (" · v45" if v.startswith(VERSION) else "")
                              for v, g in GAME_OF.items()}}  # version -> its name on the board
RECORD_ROUNDS = {**dict.fromkeys(RETIRED, 8), **{v: g.get("rounds") for v, g in GAMES.items()}}  # version -> its round count
