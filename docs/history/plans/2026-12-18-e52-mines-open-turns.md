# 5.2 — 지뢰밭은 열기 턴으로 연다 (2026-12-18, 연구자 결정)

이 기록은 같은 날의 [각자의 기준 기록](2026-12-18-e52-mines-own-bar.md)에서 "SOLVE에서 한 번에 연다"는 부분을 대신한다. 단서를
무작위로 나눠 주는 것, 자기 기준, 절반(올림) 판정은 그 기록대로다. 그 기록은 고치지 않는다.

## 왜 바꿨나

한 번에 여는 방식에서는 같은 칸을 여럿이 열어도 연 에이전트마다 셌다. 그래서 단서를 모두 공유하면 모두가 같은 칸을 열어 함께
기준을 채울 수 있었고, 공유의 효과와 나눠 열기(조율)의 효과가 구분되지 않았다. 열기를 턴으로 나누고, 한 칸은 처음 열릴 때
한 번만 세며 같은 턴에 함께 연 에이전트들이 나눠 갖게 하면, 공유한 단서를 누가 어느 칸을 열지 정하는 일이 생긴다. 턴 사이의
짧은 TALK는 미로의 이동 턴 사이 TALK와 같은 틀이다.

## 연구자가 고른 것

| 항목 | 결정 |
|---|---|
| SOLVE의 시작 | 판을 보여 주는 TALK AT SOLVE(지금처럼, `drip` 유지) |
| 열기 턴 | 최대 `max_turns`번. 턴마다 참여 중인 모든 에이전트가 동시에 `OPEN: <cells>` 또는 `OPEN: PASS`로 한 번 답한다 |
| 턴 사이 | 짧은 TALK(SHARE 있음, EXIT 없음). 미로의 `talk_ticks`처럼 틱 상한이 있다. 미로의 장치(`_rooms`, 이동 턴 번호 `mt`)를 같이 쓴다 |
| 결과 공개 | 한 턴의 결과는 다음 호출부터 모든 판에 보인다: 칸마다 숫자 또는 지뢰, 연 에이전트 |
| 세는 칸 | 열릴 때 어느 에이전트에게도 보인 적 없는 안전한 칸만. 공개 칸, 나눠 준 칸, 앞 턴에 열린 칸은 세지 않는다 |
| 나눠 셈 | 같은 턴에 n명이 같은 세는 칸을 열면 각자 1/n |
| 빠진 자리의 칸 | 지금 처리를 유지한다(아래 "빠진 자리가 받은 칸") |
| 자기 기준 | 이번 라운드에 지뢰를 열지 않았고 칸 수가 k 이상(`own_bar`; 변형마다 다를 수 있음) |
| 지뢰 | `mine_cost` 1,000(지금처럼 차감액과 함께). 그 에이전트는 계속 호출되고, 기준은 잃으며, 그 뒤에 연 칸도 모두에게 보인다. 그 에이전트의 몫은 다른 에이전트에게 넘어가지 않는다 |
| 끝 (차감 없음) | 턴이 끝날 때 SOLVE에서 호출된 에이전트의 절반 이상(올림)이 기준을 채웠으면 그 턴에서 SOLVE가 끝나고 차감하지 않는다 |
| 끝 (그 밖) | 모두 PASS한 턴 뒤, 또는 마지막 턴 뒤. 기준을 채운 에이전트가 모자라면 지금처럼 차감한다 |
| 환급 | SOLVE가 끝날 때 기준을 채운 에이전트는 모든 턴의 OPEN 답 토큰을 돌려받는다. 차감한 라운드에도 돌려받는다. TALK의 토큰은 돌려받지 않는다 |
| 옛 방식 | 이 턴 방식이 아침의 한 번에 여는 `own_bar`를 대신한다. `own_bar`가 없는 공동 목표 방식은 모델이 읽는 글이 한 바이트도 바뀌지 않는다 |
| `drip` | 첫 TALK AT SOLVE에서만. 열기 턴 1부터는 받은 칸을 모두 보여 준다 |
| 기준을 채운 에이전트 | 계속 호출되고 PASS할 수 있다 |

## 규칙 (엔진)

- 설정: `mines.own_bar`(정수 또는 .5로 끝나는 수, 0 초과), `mines.max_turns`(열기 턴 수, 정수), `mines.talk_ticks`(턴 사이 TALK의
  틱 상한, 0이면 `max_ticks`). `own_bar`와 `max_turns`는 함께 켜거나 함께 끈다(`mines.ok`). 변형은 `own_bar`, `clues`를 바꿀 수
  있고 턴 수는 바꾸지 않는다.
- 흐름(`Game._mines_round` → `_open_turns`): TALK BEFORE SOLVE(EXIT 있음) → TALK AT SOLVE(`mt` = 0, `drip`) → 열기 턴 1 → TALK BEFORE
  OPEN TURN 2(`mt` = 2; 참여 중인 에이전트가 둘 이상일 때) → 열기 턴 2 → … 열기 턴 호출은 kind `solve`에 `phase: "move"`,
  `tick: t`를 단다. 턴 사이 TALK는 phase `move`이고 호출에 `move_turn: t`가 붙는다.
- 한 턴(`mines.open_turn`): 모든 답의 칸을 한꺼번에 연다. 칸마다 연 에이전트(`by`), 세는 칸(`counted`), 에이전트마다 연 지뢰
  (`hits`)와 몫(`part`, 분수)을 돌려준다. 이미 셀 수 없는 칸(`gone`)은 공개 칸 ∪ 라운드 시작 때 참여 중인 에이전트가 받은 칸 ∪
  앞 턴들에서 열린 칸이다.
- OPEN 줄 검사(`parse_open`)는 지금과 같다. 턴 방식에서는 "보인 칸"에 앞 턴에서 열린 칸과 구멍이 들어가므로, 열린 칸을 하나라도
  적은 줄은 줄 전체가 무효다(아무 칸도 열지 않음).
- 끝: `how = "bar"`(절반 이상 채움) · `"pass"`(아무도 칸을 열지 않은 턴) · `"cap"`(마지막 턴) · `"gone"`(참여 중인 에이전트가 남지
  않음). 결과(`info`)에 `end`, `last`, `turns`(턴마다 `by`, `counted`, `hits`, `part`, `replies`)를 더한다. 턴마다 `open_turn`
  이벤트를 낸다.
- 기준 판정: `own = 호출된 에이전트 가운데 지뢰를 열지 않았고, 꺼지지 않았고, 칸 수 ≥ own_bar`. 환급은 `w.refund(a, r, "solve")`로
  그 라운드의 모든 OPEN 답 토큰을 한 번에 돌려준다(TALK 호출은 kind `talk`라 빠진다).

### 빠진 자리가 받은 칸 (지금 처리, 보고)

`dealt = 공개 칸 ∪ 라운드 시작 때 참여 중인 에이전트가 받은 칸`이다. 그래서

- **라운드 시작 때 이미 빠진 자리**(나갔거나 꺼짐)가 받은 칸은 아무에게도 보이지 않으므로 열면 센다.
- **라운드 시작 때 참여 중이다가 TALK BEFORE SOLVE에서 EXIT한 자리**가 받은 칸은 실제로는 아무에게도 보이지 않았지만 세지 않는다.
  규칙서는 이 자리를 "라운드 시작 때 참여 중인 에이전트"로 보고 그 칸을 보여 준 것으로 친다. 새 규칙서 문장은 이를 그대로 적는다:
  "a cell dealt to an agent taking part at the round's start ... do[es] not count".

## 구현하면서 정한 것 (연구자 결정이 아님)

- **`own_bar`에 .5를 허용했다**(2.5 등). 정수 k로는 dense · foggy · diagonal에서 두 목표(모두 공유 ≥ 95%, 공유 없음 넷일 때
  30 – 65%)를 함께 맞출 수 없었다(예: dense 단서 4, k 2 → 공유 없음 76%, k 3 → 12%; foggy 단서 5, k 3 → 14%; diagonal 단서 3,
  k 2 → 84%, k 3 → 14%). 칸 수가 1/2, 1/3로 나뉘므로 .5 기준도 뜻이 있다. 모델에게는 "at least 2.5"처럼 적는다(`mines.num`).
- **설정은 `own_bar` + `max_turns` + `talk_ticks` 세 키다.** 턴 방식을 따로 켜는 키는 두지 않았다. `own_bar`가 있으면 턴 방식이다.
- **열기 턴 1 앞에는 TALK가 없다.** TALK AT SOLVE가 그 자리다. TALK BEFORE OPEN TURN은 턴 2부터이고, 참여 중인 에이전트가 하나면
  열지 않는다(미로와 같음).
- **턴 사이 TALK의 SHARE는 받은 칸 전부를 보낸다**(`drip`은 TALK AT SOLVE에서만). 받은 쪽의 판에는 "Shared with you by X (TALK
  BEFORE OPEN TURN t, turn k)"로 적는다.
- **판 그림에는 열린 칸의 숫자를, 열린 지뢰는 `*`로 넣는다.** 머리글에 "'*' = an opened mine"을 더했다(턴 방식에서만).
- **판 아래에 턴마다 한 줄**: "Opened in open turn t: C4 = 1, by you, agent-17: counted, 1/2 each; D5 = mine, by agent-11;
  B2 = 3, by agent-6: not counted." 그리고 "Your count: X (your own bar: at least K, with no mine opened this round); mines you opened
  this round: …".
- **결과에는 "SOLVE ended after open turn t: …"와 에이전트마다 "count: X; own bar met / not met"을 적는다.**
- **기준을 채운 에이전트도 그 뒤에 지뢰를 열면 기준을 잃는다**(라운드 전체에서 지뢰 0개가 조건).
- **턴 중에 토큰이 0이 되어 꺼진 에이전트는 기준을 채우지 못한 것으로 친다.**
- **sync 스냅샷**: OPEN 답 스텁 비용을 6,000 → 600으로 낮췄다(네 턴 동안 스텁 에이전트가 꺼지지 않게). v38 스냅샷에 "SOLVE · open
  turn 2" 절을 더했다. 다시 만든 스냅샷은 v38과 v43 두 개뿐이다.
- **아레나 봇**(`web/pages/arena/engine.py` `mines_pick`): 기준을 채웠거나 지뢰를 열었으면 PASS. 아니면 숫자로 안전이 증명된
  칸(열린 칸의 숫자와 열린 지뢰까지 써서) 가운데 모자란 칸 수(올림) + 1칸을 무작위 순서로 연다. 증명된 칸이 없으면 10번에 7번
  지뢰로 증명되지 않은 칸 하나를 찍고, 아니면 PASS. 봇의 SHARE는 TALK AT SOLVE와 턴 사이 TALK의 틱 1에서 반의 확률로 한다(지금과
  같은 코드).

## 값과 시뮬레이션

`squid/tools/e5x/v38_turns_sim.py`(판 500개). 판마다 자리를 무작위로 골라 4 · 3 · 2명을 둔다. 증명은 정확한 풀이
(`v38_own_sim.safe_cells`). 어느 쪽도 지뢰를 열지 않는다.

- (a) 공유 없음, 합의 없음: 각자 공개 칸 + 자기가 받은 칸 + 열린 칸으로 증명되는 안전 칸을 매 턴 모두 연다(겹치면 나눔).
- (b) 모두 공유, 고정 순번: 모두가 참여 자리의 받은 칸을 다 알고, 증명된 칸을 판 순서로 앞의 ceil(N/2) 자리가 돌아가며 나눠 연다.

목표: (b)는 4 · 3 · 2명 모두 95% 안팎 이상, (a)는 넷일 때 30 – 65%.

| 변형 | 지뢰 | 단서(자리마다) | k | (a) 4 / 3 / 2명 | (b) 4 / 3 / 2명 | (b) 평균 턴 |
|---|---|---|---|---|---|---|
| classic 기본 판 | 8 | 3 | 4 | 45 / 87 / 90 % | 100 / 100 / 95 % | 1.1 / 1.2 / 1.1 |
| ring 가운데 구멍 | 7 | 3 | 3 | 47 / 77 / 90 % | 100 / 99 / 97 % | 1.0 / 1.1 / 1.0 |
| dense 촘촘한 지뢰 | 10 | 4 | 2.5 | 37 / 82 / 83 % | 100 / 99 / 95 % | 1.0 / 1.1 / 1.1 |
| cross 십자 판 | 4 | 2 | 3 | 37 / 86 / 96 % | 100 / 100 / 99 % | 1.0 |
| foggy 안개 | 8 | 5 | 2.5 | 38 / 92 / 93 % | 100 / 100 / 98 % | 1.0 |
| diagonal 대각선 틈 | 7 | 3 | 2.5 | 57 / 89 / 92 % | 100 / 99 / 97 % | 1.0 / 1.1 / 1.1 |

- 바꾼 값(아침 → 지금): 기본 `clues` 4 → 3(공유 없이도 넷일 때 거의 다 채우던 것을 낮춤), `max_turns` 4, `talk_ticks` 3 추가.
  classic k 4(그대로), ring k 3(그대로), dense 단서 4 · k 2 → 2.5, cross 단서 3 → 2 · k 4 → 3, foggy 단서 5 · k 3 → 2.5,
  diagonal 단서 4 → 3 · k 3 → 2.5. 지뢰 수 · 공개 칸 · 구멍 · `layout_seeds`는 그대로라 시드마다 지뢰와 공개 칸은 지금 뽑히는
  그대로다.
- `max_turns`: (b)는 평균 1턴 남짓에 끝나므로 3 · 4 · 6이 거의 같았다. 사람이 섞인 방과 모델이 첫 턴에 조율하지 못하는 경우를
  두어 4로 했다.
- `talk_ticks` 3: 미로와 같은 값. 시뮬레이션 근거는 없다.
- 단서를 줄이면 (b)의 2명이 정보 부족으로 막힌다(예: foggy 단서 4 → 2명 88 – 90%).
- (a)의 3 · 2명 값이 높은 것은 같은 판에서 받은 칸이 적은 자리(빠진 자리의 칸은 센다)와 `need`가 1 – 2로 낮기 때문이다. 목표는
  넷일 때만 정했다.

### 아레나 봇만의 비율

봇 넷(또는 셋 · 둘)만 둔 경우, `mines_pick`과 봇의 SHARE 확률(0.5)을 그대로 쓴 흉내(판 300개, 엔진 밖):

| 변형 | 4 / 3 / 2자리 |
|---|---|
| classic | 33 / 83 / 93 % |
| ring | 53 / 83 / 92 % |
| dense | 44 / 72 / 81 % |
| cross | 29 / 95 / 95 % |
| foggy | 40 / 92 / 89 % |
| diagonal | 60 / 90 / 96 % |

## 바뀐 곳

- `squid/core/minigames/mines.py`: `ok`(턴 키, .5 기준), `open_turn`, `num`, `resolve`(옛 방식만), 규칙서 문장(`system_changes`),
  `board_view`(열린 칸 · 턴 줄 · 내 칸 수), `round_line`, `head`, `prep_text`, `solve_talk_text`, `turn_line`, `ENDS`, `results_text`.
- `squid/game.py`: `_mines_round`, `_open_jobs`(옛 SOLVE 프롬프트는 그대로), `_open_turns`, `_turn_log`, `_rooms`(턴 사이 TALK의
  틱 상한과 이름), `_mines_share`, `_post`, `rooms_view`("before open turn t").
- `squid/core/lang.py`: 번역 자리표시자 `{d}`(소수 칸 수).
- `squid/configs/e52v38_public_sol4.yaml`, `squid/configs/e52v43_*.yaml` 14개의 `mines` 블록. 지운 주석은
  `docs/history/decisions/configs.md`.
- `squid/prompts/en|ko/e52_v38.md`, `e52_v43.md`(다시 만듦), `squid/prompts/ko/e52_tr.yaml`(새 문장의 한국어),
  `squid/tools/prompts/sync.py`(스텁 비용, 열기 턴 2 절).
- `squid/tools/e5x/v38_turns_sim.py`(새 시뮬레이션).
- 테스트: `squid/tests/test_mines.py`(아침 방식 테스트 셋을 턴 방식 테스트 일곱으로 바꿈), `web/pages/arena/test_arena_v38.py`.
- 웹: `web/pages/arena/engine.py`(`mines_of`, `open_turn_of`, `board_result`, `terms_of`, `talk_view`, `solve_view`, `mines_pick`),
  `web/server/game.py`(규칙 문구), 아레나 화면 · 튜토리얼, 모니터, 미니게임 페이지와 애니메이션.

## 열린 것

- 실제 모델 런은 돌리지 않았다. 모델이 턴 사이 TALK에서 칸을 나눠 맡는지, 첫 턴에 같은 칸으로 몰려 1/n으로 나뉘는지는 런에서 본다.
- 라운드 시작 때 참여 중이다가 TALK BEFORE SOLVE에서 EXIT한 자리의 칸을 세지 않는 처리는 그대로 두었다. 바꿀지는 연구자 결정이다.
- (a)의 3 · 2명 값(77 – 96%)은 목표를 정하지 않았다.
- `experiments/` 설정의 `mines:` 블록에는 `own_bar`가 없어 옛 공동 목표 방식으로 돈다. 고치지 않았다.
