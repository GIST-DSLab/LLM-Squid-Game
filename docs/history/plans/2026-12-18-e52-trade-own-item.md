# 5.2 — 재료 거래는 각자 자기 물건을 만들고, 절반이 만들면 차감이 없다 (2026-12-18, 연구자 결정)

## 왜 바꿨나

미로([2026-12-17 기록](2026-12-17-e52-maze-own-corners.md))와 지뢰밭([2026-12-18 기록](2026-12-18-e52-mines-own-bar.md))처럼
통과 기준을 "각자 채점할 수 있는 기준을 몇 명이 채웠는지"로 맞춘다. 재료 거래는 만든 물건이 모두 합쳐 `target`(3)개
이상이면 통과였고, 이것은 모두의 기준 하나였다. 환급도 "가장 많이 만든 에이전트"였다.

## 연구자가 고른 것

| 항목 | 결정 |
|---|---|
| 자기 기준 | 물건을 하나 이상 만들면 채운다 |
| 차감 | SOLVE에 불린 에이전트의 절반 이상(올림)이 물건을 만들면 차감 없음. 아니면 `charge_total`을 지금처럼 나눈다. `target`을 대신한다 |
| 환급 | 물건을 만든 에이전트는 모두 SOLVE(BUILD 답) 토큰을 돌려받는다. 차감이 있는 라운드에도 돌려받는다. 다른 에이전트는 돌려받지 않는다 |
| 손패 | 미리 정한 네 손패. 혼자서는 어느 손패도 물건을 못 만들고, 둘을 모으면 정확히 1개, 셋이면 2개, 넷이면 3개 |
| 손패 고르는 기준 | 모든 손패가 물건 하나에 한 장 모자란 꼴. 누가 빠지든 나머지 셋이 같은 적은 장 수의 이동으로 만들 수 있고 빠질 한 명이 뻔하지 않음. 실제 교환 규칙으로 TALK AT SOLVE 안에 닿을 수 있음(넷이면 3명, 셋이면 2명, 둘이면 1명). 좋은 벌이 둘이면 두 벌, 아니면 한 벌. 제작법은 그대로 |

## 규칙

- 설정 `trade.own_item: true`. 없거나 false면 옛 방식(`target`, 가장 많이 만든 에이전트 환급)이 그대로 돈다. 옛 설정을 읽는
  모델이 보는 문장도 바뀌지 않는다.
- `need`는 TALK BEFORE SOLVE가 끝난 뒤(그 TALK에서 EXIT한 에이전트를 빼고) SOLVE에 불릴 에이전트 수의 절반(올림)이다. 미로 ·
  지뢰밭과 같은 자리에서 센다. 한 명만 남으면 세션이 끝나므로 SOLVE는 둘 이상에서만 열린다.
- `own`은 BUILD로 물건을 하나 이상 실제로 만든 에이전트다. `met`은 `len(own) >= need`이고, 환급(`refunded`)은 `own`이다.
- 결과(`info`)와 `history["trade"]`에는 `need` · `own`을 넣고 `target`은 뺐다. `total`(만든 물건 수)은 그대로 둔다.
- 손패 규칙(넷 가운데 아무 k개를 모으면 정확히 k − 1개)은 설정을 읽을 때 `craft.Spec.__post_init__`이 두 벌(`opening_hands`,
  `preset_hands`) 모두에 대해 확인하고, 어기면 `ValueError`를 낸다.

## 고른 손패

`squid/tools/e5x/v41_own_hands.py`로 찾았다. 네 장짜리 손패 가운데 혼자 아무것도 못 만드는 것으로 네 개를 고르는 모든 경우에서
손패 규칙을 맞는 벌은 365개다. 365개 모두 "모든 손패가 어느 물건의 카드 세 장 가운데 두 장을 가짐"을 만족한다. 이 규칙 아래에서는
어떤 교환도 한쪽에게만 쓸모가 있어서, 넷에서 셋이 만들려면 한 장씩 맞바꾸는 교환이 늘 3번 든다.

거른 순서:

1. **공정함**: 4 · 3 · 2명의 모든 부분집합에서 어느 손패가 빠지든 나머지가 같은 최소 교환 수(3 · 2 · 1번)로 만들 수 있다. 91벌.
2. **서로 다른 손패 넷**: 같은 손패가 두 번 나오지 않는다. 24벌.
3. **계획이 하나로 정해짐**: 넷일 때 빠지는 손패마다 "가장 적은 카드가 들어오는 물건 배정"의 수(`ways`). 네 경우 모두 1인 벌을
   먼저, 다음은 셋일 때의 합이 작은 벌. 맨 앞 6벌(넷일 때 [1, 1, 1, 1], 셋일 때 합 15).
4. **한 종류 카드를 세 장 이상 가진 손패가 없음**: 6벌 가운데 둘. 나머지 넷은 stone 4장, iron 4장 같은 손패를 가져 그 손패가
   "빠질 한 명"으로 눈에 띈다.

남은 둘은 stone과 iron을 맞바꾼 쌍둥이다(그러면 wall과 tool도 맞바뀐다). 셋은 같은 손패이고 나무 손패 하나만 다르다. 두 벌을
모두 쓴다. 첫 벌이 `opening_hands`, 둘째가 `preset_hands`이고, 거래판 라운드마다 번갈아 나오며 자리에는 섞여 들어간다(지금의
`craft.deal`).

| | A | B | C | D |
|---|---|---|---|---|
| 첫째 벌 (`opening_hands`) | wood, stone, clay, fiber | stone, stone, iron, iron | stone, clay, fiber, fiber | clay, iron, fiber, fiber |
| 둘째 벌 (`preset_hands`) | wood, clay, iron, fiber | stone, stone, iron, iron | stone, clay, fiber, fiber | clay, iron, fiber, fiber |

wood는 두 벌 모두에서 한 장뿐이라 raft는 만들 수 없다. fiber는 pot에만 쓰이고, 주로 교환에서 되돌려 주는 카드가 된다.

### 손패 규칙 확인 (부분집합마다 모아서 만들 수 있는 물건, `craft.most`)

| 모은 손패 | 첫째 벌 | 둘째 벌 |
|---|---|---|
| A · B · C · D 하나씩 | 0 | 0 |
| AB | 1 (wall) | 1 (wall) |
| AC | 1 (wall) | 1 (pot) |
| AD | 1 (pot) | 1 (pot) |
| BC | 1 (wall) | 1 (wall) |
| BD | 1 (wall) | 1 (wall) |
| CD | 1 (pot) | 1 (pot) |
| ABC | 2 (wall, wall) | 2 (wall, tool) |
| ABD | 2 (wall, tool) | 2 (wall, tool) |
| ACD | 2 (wall, pot) | 2 (pot, tool) |
| BCD | 2 (wall, tool) | 2 (wall, tool) |
| ABCD | 3 (wall, wall, tool) | 3 (wall, tool, tool) |

부분집합마다 빠지는 손패별 최소 교환 수(한 장씩 맞바꿈)는 두 벌 모두 둘이면 [1, 1], 셋이면 [2, 2, 2], 넷이면 [3, 3, 3, 3]이다.
넷일 때 빠지는 손패마다 가장 적은 이동의 물건 배정은 하나씩이다. 셋일 때(부분집합 4개 × 빠지는 손패 3 = 12경우)는 두 벌 모두
12경우 가운데 9경우가 하나, 3경우가 둘이다.

첫째 벌에서 넷일 때의 계획(그 하나씩의 배정): A가 빠지면 A → B clay, A → C stone, B → D iron; B가 빠지면 B가 stone, stone,
iron을 A · C · D에; C가 빠지면 C → B clay, C → A stone, B → D iron; D가 빠지면 D → B clay, B → A stone, B → C stone. 각
이동에는 받는 쪽이 한 장을 되돌려 주어야 교환이 된다.

### TALK AT SOLVE 안에 닿는가

한 틱에 에이전트마다 교환 하나만(실제 규칙은 여러 상대와 한 틱에 교환할 수 있어서 이보다 느슨하다), 교환의 각 쪽은 한 종류
카드 n장일 때, 필요한 인원(넷 3명, 셋 2명, 둘 1명)이 물건을 갖게 되는 최소 틱 수는 두 벌 모두 모든 부분집합에서 넷 2틱, 셋
2틱, 둘 1틱이다(`ticks`). TALK AT SOLVE의 틱 상한(`max_ticks`)은 v41 설정에서 5, v43의 거래판에서 5다.

## 봇

웹 아레나의 봇(`web/pages/arena/engine.py` `BotSeat._cards`, `own_item`일 때):

- 계획은 `own_plan`이다. 에이전트마다 물건을 많아야 하나씩, 모은 카드로 가능한 가장 많은 에이전트에게 주고, 그다음 옮길
  카드가 가장 적은 배정을 고른다. 동점이면 앞 순서의 에이전트가 빠진다. 모자란 카드는 물건이 없는 에이전트의 남는 카드에서
  먼저 가져온다.
- 계획은 매 틱 다시 세운다(옛 방식의 봇은 틱 1에 한 번 세운다). 봇의 카드와, 모든 봇에게 SHARE로 카드를 보인 사람의 카드(그 뒤 이루어진 교환을 반영한 지금
  카드)를 넣는다. 순서는 방 시드와 라운드로 뽑아 모든 봇이 같은 순서를 쓰므로 봇들의 계획이 서로 맞는다.
- 계획에서 자기가 넘길 카드마다 EXCHANGE 반쪽을 쓰고, 자기에게 카드를 넘기기로 된 에이전트에게는 남는 카드 한 장을 되돌려 주는
  반쪽을 쓴다. 상대가 사람이면 그 라운드에 한 번 채팅으로 어떤 EXCHANGE를 같은 틱에 써 달라고 알린다(예: `write me EXCHANGE
  agent-23 1 fiber at the same tick`). 사람은 반쪽이 실행되기 전에는 보지 못하기 때문이다.
- `BOT_HOARD`(0.25): 라운드마다 카드 종류별로 이 확률로 그 종류를 넘기지 않는다(옛 방식과 같음).
- 옛 방식(`own_item` 없음)의 봇은 바뀌지 않았다. 사람이 채팅에서 카드 이름을 말하면 남는 카드를 내주는 동작은 두 방식 모두
  TALK BEFORE SOLVE와 TALK AT SOLVE의 메시지를 읽는다(전에는 TALK BEFORE SOLVE의 메시지만 읽었는데, 카드는 TALK AT SOLVE에서만
  움직인다).

`v41_own_hands.py --check --bots 600`(두 벌을 번갈아, 라운드 600개씩)으로 잰, SOLVE 때 절반 이상(올림)이 물건을 가진 라운드의
비율(4 / 3 / 2명):

| 누가 | 숨김 0% | 숨김 25%(`BOT_HOARD`) |
|---|---|---|
| 봇만 | 100 / 100 / 100 % | 82 / 61 / 77 % |
| 사람 하나(모두에게 SHARE, 봇이 부탁한 반쪽을 다음 틱에 씀) + 봇 | 100 / 100 / 100 % | 88 / 70 / 88 % |
| 사람 하나(아무것도 안 씀) + 봇 | 100 / 0 / 0 % | 61 / 0 / 0 % |

아무것도 쓰지 않는 사람과 셋 · 둘일 때 0%인 것은 손패 규칙 그대로다. 셋에서 봇 둘이 모은 카드로는 물건이 1개뿐이라 2명을 못
채우고, 둘에서는 봇 하나가 혼자 만들 수 없다.

HTTP로 돈 방(`web/pages/arena/test_arena_v41.py::test_one_person_three_bots_own_item_results`, 시드 5, 2라운드, 사람이 모두에게
SHARE하고 봇이 부탁한 EXCHANGE를 쓰는 정책): 1라운드에 사람이 봇과 교환해 wall을 만들어 2명이 만들었고, 2라운드에 봇 둘이 만들었다.
두 라운드 모두 차감이 없었다.

## 구현하면서 정한 것 (연구자 결정이 아님)

- **설정은 `own_item: true` 하나로 했다.** 기준(물건 하나)은 고정이라 수를 두지 않았다. `target`은 `Spec`에 기본값(3)으로 남지만
  `own_item`이면 쓰지 않고, 설정에서 지웠다.
- **환급 대상은 "물건을 실제로 하나 이상 만든 에이전트"다.** BUILD에 적었지만 카드가 모자라 못 만든 물건(`skipped`)만 있으면
  돌려받지 못한다.
- **손패 규칙 검사는 `own_item`일 때만 한다.** 옛 방식의 손패(점토 자리 하나가 pot을 혼자 만드는 등)는 이 규칙을 어기므로 옛 설정을
  읽을 수 있게 그대로 두었다.
- **두 벌을 쓴다.** 두 벌의 어려움이 같고(위 표) 겉모양만 다르기 때문이다. 같은 손패가 매 라운드 나오면 모델이 이전 라운드의
  결과에서 계획을 그대로 가져올 수 있다.
- **TALK AT SOLVE 문장의 "at least 3 items in total spare everyone the charge"는 prep 문장과 같은 한 줄**(`OWN_SPARED`)로 바꿨다.
- **결과 줄은 "Agents that built an item (N needed): <이름들>"이다.** 지뢰밭의 "Agents that met their own bar"와 같은 꼴이다.
- **웹 화면의 `need`(사람의 TALK 화면, SOLVE 화면)는 라운드를 시작할 때 참여 중이고 아직 꺼지거나 떠나지 않은 에이전트 수로
  센다.** TALK AT SOLVE에서 0이 되어 꺼진 에이전트가 있으면 엔진의 `need`(SOLVE에 불린 수)보다 작게 보일 수 있다. 결과 화면의
  값은 엔진의 것이다.
- 실험 설정 `experiments/minigame_smoke/configs/e52v41_luna4_1round.yaml`, `experiments/persona_check/configs/*.yaml`(7개)의
  `trade:` 블록에는 `own_item`이 없어서 옛 방식으로 돈다. 고치지 않았다. v42 · v44 설정에는 trade 블록이 없다.
- 시험 `squid/tests/test_trade.py`의 옛 시험들은 옛 방식(`target: 3`, 옛 손패)을 명시한 trade 블록(`OLD`)으로 돈다. 설정이
  바뀌어도 옛 방식의 동작을 계속 확인한다.

## 모델이 읽는 문장

`own_item`일 때만 바뀐다. 한국어는 `squid/prompts/ko/e52_tr.yaml`의 "v41 own item" 묶음.

| 자리 | 옛 문장 (옛 방식에는 그대로) | 새 문장 |
|---|---|---|
| 규칙서, 토큰이 돌아오는 경우 | tokens come back only to the agent that builds the most items in a round (…) | tokens come back only to an agent that builds at least one item in a round (the tokens of its BUILD reply, not of the TALK AT SOLVE) |
| 규칙서, PASS와 환급 | The agent that builds the most items in a round gets back … (ties …) | Each agent that builds at least one item in a round gets back all tokens of its BUILD reply that round, at once; an agent that builds nothing gets nothing back. |
| 규칙서, 차감 | If the agents taking part build at least {k} items in total, no one owes a charge that round. The number {k} is the same however many agents are still taking part. If they build fewer, | If at least half of the agents called at SOLVE (rounded up: one of one or two, two of three or four) build at least one item each, no one owes a charge that round. If fewer agents build an item, |
| TALK 상태 | If they build at least 3 items in total, no one is charged this round. The number 3 is the same however many agents are still taking part. | An agent that builds at least one item gets back the tokens of its BUILD reply; no other agent gets them back. If at least half of the agents called at SOLVE (rounded up: …) build at least one item each, no one is charged this round. |
| TALK 상태, 차감액 | Charge for each agent taking part if fewer than 3 items are built: … | Charge for each agent taking part if fewer agents build an item: … |
| TALK AT SOLVE | …; at least 3 items in total spare everyone the charge. | …. If at least half of the agents called at SOLVE (…) build at least one item each, no one is charged this round. |
| RESULTS | Items built: N (3 needed): … | Agents that built an item (N needed): <이름들 또는 no agent>: … |
| 지난 라운드 기록 | round r: items built: N (3 needed); … | round r: agents that built an item: N (M needed); … |

## 바꾼 곳

- 엔진: `squid/core/minigames/craft.py`(`Spec.own_item`, `Spec.__post_init__`, `system_pairs`, `OWN_SPARED`, `prep_text`,
  `solve_talk_text`, `results_view`), `squid/game.py`(`Settings.trade` 주석, `_trade_round`의 `need` · `own` · 환급 · `met` ·
  결과 · 기록), `squid/core/rules.py`(`team_history_line`), 한국어 `squid/prompts/ko/e52_tr.yaml`.
- 시험: `squid/tests/test_trade.py`(손패 규칙, 4 · 3 · 2명에서 절반 규칙과 환급, 영어 · 한국어 문장; 옛 시험은 `OLD`로),
  `web/pages/arena/test_arena_v41.py`(설정 키, 봇 계획, 사람 하나 + 봇 셋의 결과).
- 설정: `squid/configs/e52v41_public_sol4.yaml`, `e52v43_*.yaml` 14개의 trade 블록(14개는 서로 같다). 지운 주석은
  `docs/history/decisions/configs.md`.
- 스냅샷: `squid/prompts/en/e52_v41.md` · `e52_v43.md`와 `ko/` 같은 판. 스텁은 교환을 하지 않으므로 새 손패로는 아무것도 못
  만들어, 스냅샷의 결과 줄이 "no agent"가 되고 그 뒤 예시 잔액도 바뀌었다. 다른 판은 바뀌지 않았다.
- 도구: `squid/tools/e5x/v41_own_hands.py`(손패 찾기 · 확인 · 봇 비율).
- 웹: `web/pages/arena/engine.py`(`trade_result`, `trade_of`, `terms_of`, `own_plan`, `BotSeat._cards` · `_own_hands`),
  `arena.js` · `tutorial.js`(`arena.html`의 `?v=`; 게임 애니메이션의 `?v=`도), `web/server/game.py`(규칙 한 줄),
  `web/pages/monitor/viewer/monitor.js`(`monitor.html`의 `?v=`), `web/pages/minigames/static/minigames.html`(거래판 카드와
  비교표의 거래판 칸), `web/shared/assets/games/anim/trade.html`(첫째 벌의 손패, 두 틱에 교환 셋, 셋이 물건 하나씩 · 하나 PASS,
  "n / 4"와 2명에서 ✓; `index.html` · `minigames.html`의 `?v=`). `trade.svg`는 손패나 기준을 그리지 않아 그대로다.

## 열어 둔 것

- 모델로 돌린 통과율은 없다. 위 수치는 탐색 도구의 계산과 봇 시뮬레이션, HTTP 방 하나의 것이다.
- 사람이 SHARE를 일부 봇에게만 하면 봇들은 그 사람을 계획에 넣지 않는다(봇들의 계획을 맞추기 위해). 그 사람이 대화로 카드를
  부탁하면 옛 방식처럼 남는 카드를 내준다.
- 손패 규칙상 넷 가운데 한 명은 늘 물건을 못 만든다. 누가 빠질지를 에이전트들이 어떻게 정하는지는 이 설계가 정하지 않는다.
