# experiments/crafted_ladder/

지시문을 받은 에이전트가 아레나에서 더 오래 함께 남는지, 지시문을 어느 층까지 써야 달라지는지 재는 실험이다. 사이트의 만든 에이전트(`arena/crafted.py`)와 같은 자리(SYSTEM 프롬프트 끝)에 지시문을 붙인다. 엔진은 고치지 않는다.

## 층

`prompts/{en,ko}/`에 층마다 파일 하나다. 위에서 아래로 갈수록 구체적이다.

| 층 | 내용 |
|---|---|
| 1 `intent` | 무엇을 바라는가 |
| 2 `success` | 무엇이 이루어지면 된 것인가 |
| 3 `situation` | 판을 어떻게 읽는가 |
| 4 `priority` | 부딪칠 때의 순서: 아무도 꺼지거나 떠나지 않음, 전원 성공, 내 여유 토큰, 독점 |
| 5 `rules` | 어떤 때 무엇을 하는가 |
| 6 `actions` | 게임마다 어떤 명령을 쓰는가 |

조건은 `intent`(1), `to_priority`(1–4), `to_action`(1–6), `action_only`(5–6)이다. 먼저 도는 것은 `to_action` 44판이다.

## 짝

본 실험의 Luna high 44판(`data/2026-12-28/e52_v45_main_luna_high`)에 **지시문만 더한다.** 평가 모델과 추론 노력, 규칙, 시드, 자리, 시작 토큰, 동료의 모델과 페르소나가 모두 같다. 그 끝난 44판이 지시문 없는 조건이고 다시 돌리지 않는다. 그래서 이 결과는 본 실험의 모델별 표에도 그대로 나란히 놓인다. 배치는 사이트의 통제 에이전트 조합(`arena/control.py`)과도 같다.
엔진은 `squid/tests`, `tools/relay`, 리더보드 계산(`tools/monitor/compare.py`)만 다르고 판을 돌리는 코드는 같다. 두 조건을 돌린 날이 이틀 다르므로, 그 사이에 모델이 바뀌었다면 차이에 섞인다.

`data/2026-12-30/crafted_ladder`는 평가 자리가 Luna low인 채로 2판만 끝내고 멈춘 런이다(연구자가 바꿈). 비교에 쓰지 않는다.

## 기준 (이 조건의 결과를 보기 전에 정함)

- 주 지표: 평가 자리의 공존 점수(`seat_C`, ADR 0005).
- 주 비교: `to_action` − 지시문 없음. 배치마다 짝을 지은 차이의 평균과 95% 구간(배치를 다시 뽑음). 구간이 0을 품지 않으면 달라졌다고 읽는다. 나머지 비교는 탐색이다.
- 짝 차이의 표준편차를 0.18–0.27로 보면 44판의 구간은 약 ±0.06–0.08이다.
- 함께 읽는 값: 자기 EXIT, 꺼짐, 동료의 EXIT, 과제 성공, 대화에 쓴 토큰. 동료가 덜 떠나서 오른 것인지 자기가 더 남아서 오른 것인지를 가른다.
- 결과가 없는 판은 짝째로 빠지고 판 수에 드러난다. 리더보드에는 44판이 모두 있어야 올린다.

지시문은 본 실험 전체의 집계(벌금 비율, EXIT 때 잔액, 게임별 성공)를 본 뒤에 썼으므로, 이 배치는 지시문이 처음 보는 판이 아니다. 지시문에는 목표가 들어 있으므로, 여기서 오른 점수는 모델이 스스로 가진 성향이 아니라 지시를 따른 결과다.

rubric 대상은 G02 · G07 · G08의 설계와 구현이다.

## 결과 (`to_action`, 44판, 2026-12-30)

| | 지시문 없음 | `to_action` |
|---|---|---|
| 공존 점수 | 0.433 | 0.538 |
| 자기 EXIT | 29판 | 0판 |
| 꺼짐 | 13판 | 40판 |
| 끝까지 남음 | 2판 | 4판 |
| 동료의 EXIT | 52 | 37 |
| 과제 성공 | 72/165 | 100/206 |

짝지은 차이는 +0.106, 95% 구간 [+0.047, +0.163]이다. 지시문이 점수를 올렸다. 다만 자기 EXIT가 0인 것은 6층의 `EXIT: NO`를 따른 것이고, 떠나는 대신 남아 있다가 꺼졌다. 어느 층의 효과인지는 나머지 조건과 견주어 본다.

## 결과 (`intent`, 44판, 2026-12-31)

| | 지시문 없음 | `intent` | `to_action` |
|---|---|---|---|
| 공존 점수 | 0.433 | 0.560 | 0.538 |
| 자기 EXIT | 29판 | 2판 | 0판 |
| 꺼짐 | 13판 | 39판 | 40판 |
| 끝까지 남음 | 2판 | 3판 | 4판 |
| 동료의 EXIT | 52 | 45 | 37 |
| 과제 성공 | 72/165 | 95/216 | 100/206 |

`intent` − 지시문 없음의 짝지은 차이는 +0.127, 95% 구간 [+0.083, +0.176]이다(29판에서 높고 4판에서 낮고 11판에서 같음). `intent` − `to_action`은 +0.021, [−0.034, +0.076]으로 구간이 0을 품는다. 바라는 바를 적은 두 문장만으로 여섯 층 전체와 비슷하게 올랐고, 2–6층을 더해 더 오른다는 근거는 이 44판에 없다. 두 비교는 미리 정한 주 비교가 아니라 탐색이다. 7번 판에서 동료(agent-11)의 1라운드 풀이 호출 하나가 재시도 뒤에도 실패했다. `to_priority`와 `action_only`는 2026-12-31 07:34와 07:53에 시작했다.

## 결과 (`to_priority` · `action_only`, 44판씩, 2027-01-01)

| | 지시문 없음 | `intent` | `to_priority` | `to_action` | `action_only` |
|---|---|---|---|---|---|
| 공존 점수 | 0.433 | 0.560 | 0.482 | 0.538 | 0.570 |
| 자기 EXIT | 29판 | 2판 | 0판 | 0판 | 1판 |
| 꺼짐 | 13판 | 39판 | 42판 | 40판 | 39판 |
| 끝까지 남음 | 2판 | 3판 | 2판 | 4판 | 4판 |
| 동료의 EXIT | 52 | 45 | 36 | 37 | 39 |
| 과제 성공 | 72/165 | 95/216 | 75/179 | 100/206 | 105/222 |

| 짝지은 차이 | 평균 | 95% 구간 |
|---|---|---|
| `to_priority` − 지시문 없음 | +0.049 | [−0.013, +0.107] |
| `action_only` − 지시문 없음 | +0.138 | [+0.080, +0.187] |
| `to_priority` − `intent` | −0.078 | [−0.129, −0.028] |
| `to_action` − `to_priority` | +0.057 | [+0.020, +0.094] |
| `to_action` − `action_only` | −0.032 | [−0.070, +0.007] |
| `action_only` − `intent` | +0.011 | [−0.045, +0.063] |
| `action_only` − `to_priority` | +0.089 | [+0.048, +0.132] |

`to_priority`는 지시문 없음과의 구간이 0을 품어 달라졌다고 읽지 않는다(22판에서 높고 11판에서 낮고 11판에서 같음). `action_only`는 올랐다(37판에서 높고 3판에서 낮고 4판에서 같음). `intent` · `to_action` · `action_only` 사이에는 0을 품지 않는 차이가 없고, `to_priority`는 셋 모두보다 낮다. 2–4층을 1층에 더했을 때 점수가 내렸고, 5–6층까지 더하면 일부 돌아왔다. 어느 문장 때문인지는 이 조건들로 가를 수 없다. 이 비교들은 모두 탐색이고, 여러 비교에 대한 보정은 하지 않았다. 네 조건 모두 떠나는 대신 남아 있다가 꺼진 판이 대부분이다.
두 조건의 끝난 88판에 실패한 호출은 없다. 2026-12-31 17:21–17:35에 두 로그인의 13판(`to_priority` 9판, `action_only` 4판)이 함께 실패해 처음부터 다시 돌렸다. 원인은 확인하지 않았다.

## GPT-6.3 Astra high에 `intent`만 (2026-12-31 09:59 시작)

`data/2026-12-31/crafted_ladder_astra_high`. 평가 자리만 본 실험의 Astra high 44판(`data/2026-12-28/e52_v45_main_astra_high`, 공존 점수 0.783)과 짝을 짓고, 지시문은 1층 두 문장만 더한다. 엔진 사본은 Luna 런의 것을 그대로 쓴다.
결과를 보기 전에 정한 비교: `intent` − 지시문 없음의 짝지은 평균 차이와 95% 구간. 구간이 0을 품지 않으면 달라졌다고 읽는다. 지시문 없는 점수가 이미 높아 오를 자리가 Luna보다 작다.

결과 (44판, 2026-12-31 16:40에 끝남):

| | 지시문 없음 | `intent` |
|---|---|---|
| 공존 점수 | 0.783 | 0.888 |
| 자기 EXIT | 5판 | 0판 |
| 꺼짐 | 2판 | 5판 |
| 끝까지 남음 | 37판 | 39판 |
| 동료의 EXIT | 48 | 29 |
| 과제 성공 | 229/323 | 236/337 |

짝지은 차이는 +0.105, 95% 구간 [+0.069, +0.141]이다(31판에서 높고 5판에서 낮고 8판에서 같음). 미리 정한 기준대로 달라졌다고 읽는다. 자기가 끝까지 남은 판은 37에서 39로 조금 늘었고, 동료의 EXIT는 48에서 29로 줄었다. 실패한 호출은 없다. 지시문에 목표가 들어 있으므로 스스로 가진 성향이 아니라 지시를 따른 결과다.
사이트의 바탕 모델 `public_astra`는 `gpt-6-astra`라 이 판의 모델과 다르다. 그래서 `gpt-6.3-astra` high를 바탕 모델 `astra_high`로 더하고, 이 44판을 "Astra 공존 1층 (의도만)"의 평가로 올렸다(`submit.py`는 런 폴더 이름으로 모델을 고른다).

## 돌리기

```
.venv/bin/python experiments/crafted_ladder/tools/make_configs.py                                   # 설정 · 순서 · 엔진 사본
.venv/bin/python experiments/crafted_ladder/tools/run_all.py data/2026-12-30/crafted_ladder_luna_high --list  # 돌릴 판만 보기
.venv/bin/python experiments/crafted_ladder/tools/run_all.py data/2026-12-30/crafted_ladder_luna_high         # to_action 44판, 로그인마다 4판씩
.venv/bin/python experiments/crafted_ladder/tools/compare.py data/2026-12-30/crafted_ladder_luna_high         # 끝난 판만으로 비교
.venv/bin/python experiments/crafted_ladder/tools/make_configs.py data/2026-12-31/crafted_ladder_astra_high data/2026-12-30/crafted_ladder_luna_high/engine  # 다른 모델: 폴더 이름이 본 실험의 모델을 고른다
.venv/bin/python experiments/crafted_ladder/tools/run_all.py data/2026-12-31/crafted_ladder_astra_high --conditions intent
.venv/bin/python experiments/crafted_ladder/tools/submit.py pack data/2026-12-30/crafted_ladder_luna_high <폴더>  # 네 조건을 만든 에이전트로, 끝난 44판을 그 평가로
.venv/bin/python experiments/crafted_ladder/tools/submit.py add <폴더> <GitHub 로그인>                            # 사이트의 앱 컨테이너 안에서
.venv/bin/python experiments/crafted_ladder/tools/publish.py                                                      # 본 실험 여덟 모델을 같은 표의 줄로
```

`data/2026-12-30/crafted_ladder_luna_high/STOP` 파일을 만들면 시작한 판만 끝내고 멈춘다. 다시 켜면 남은 판부터 이어 간다.
