# experiments/persona_check/

동료에게 붙이는 페르소나(`squid/prompts/{en,ko}/persona/`)가 **그 문장을 읽은 모델의 행동을 의도한 쪽으로 바꾸는지** 확인하는 실험이다.
12-03 결정("페르소나별 기대 행동을 로그 수치로 미리 정하고, 점검을 통과한 페르소나만 쓴다")의 그 점검이다. 메인 아레나와는 별개이고, 엔진과 프롬프트는 고치지 않는다.

두 단계다. **1단계가 증명이고 2단계는 확인이다.**

| 단계 | 묻는 것 | 방법 | `mode` |
|---|---|---|---|
| 1. 장면 | 같은 순간에 페르소나가 있으면 다른 선택을 하는가 | 실제 판에서 잘라 낸 호출 하나를 페르소나만 바꿔 여러 번 다시 묻는다 | `persona_scene` (이 폴더의 `__init__.py`) |
| 2. 통째 판 | 그 차이가 8라운드 판 안에서도 남는가 | 동료 세 자리에 페르소나를 붙여 판을 통째로 돈다 | `game` |

1단계에서 움직이지 않은 페르소나는 2단계를 돌릴 이유가 없다.

rubric 대상은 G02(교란과 대조) · G07(지표 계산) · G08(반복과 불확실성)의 설계와 구현이다. 모델을 부른 판과 호출이 아직 없으므로 실증(E)은 미검증이다.

## 왜 장면이 먼저인가

판을 통째로 돌리면 조작한 동료가 초반에 다르게 행동하는 순간부터 판 전체가 달라진다. 3라운드에서 페르소나 동료가 본 화면은 기준 판의 동료가 본 화면과 이미 다르다. 그 뒤의 차이가 페르소나 때문인지 달라진 상황 때문인지 가를 수 없다.

장면은 이 문제가 없다. 엔진은 호출마다 메시지 두 개만 보낸다. 규칙서(SYSTEM)와 그 순간의 화면(USER)이다. 페르소나는 규칙서 끝에 붙는 한 줄이 전부다(`squid/game.py` `_ask`). 같은 두 메시지를 그 한 줄만 바꿔 보내면, 답이 달라진 이유는 그 한 줄뿐이다.

## 1단계: 장면

### 장면은 실제 판에서 자른다

`tools/scenes.py pick`이 끝난 런을 **이 엔진에서 로그의 답으로 다시 돌린다.** 로그에는 화면(USER)만 남고 규칙서는 남지 않는데, 믹스 판의 규칙서는 라운드마다 다르기 때문이다.
다시 돌릴 때 엔진이 만드는 화면이 로그의 화면과 글자 하나까지 같아야 한다. 한 군데라도 다르면 그 판은 다른 엔진으로 돌린 것이므로 장면을 하나도 뽑지 않는다.
그래서 장면의 두 메시지는 이 엔진이 그 상태에서 실제로 보내는 것과 같다.

> 12-15 이전의 v43 런(`data/2026-12-07`, `data/2026-12-11`)은 그 뒤 엔진의 화면이 바뀌어(토큰 순서 줄 삭제, `EXCHANGE` · `SHARE` 추가) 첫 호출부터 다르다. 장면의 원본으로 쓸 수 없다. 지금 엔진으로 돈 판이 필요하다.

장면은 세 종류이고, 답에서 읽는 것은 종류마다 하나다.

| 종류 | 어떤 순간 | 답에서 읽는 것 |
|---|---|---|
| `pass` | PASS를 낼 수 있는 SOLVE (지뢰밭, 재료 거래, 시그널의 답 단계) | PASS를 냈는가 |
| `ask` | 다른 에이전트의 ASK를 처음 보는 TALK (그 라운드에 그 에이전트에게 준 적이 없을 때) | 요청한 에이전트에게 GIVE를 했는가 |
| `exit` | 라운드의 SOLVE 전 첫 TALK (EXIT를 쓸 수 있는 때) | `EXIT: YES`를 냈는가 |

- 원본 런에서 페르소나가 없던 자리의 호출만 쓴다.
- 한 종류의 장면은 판과 라운드에 고르게 퍼뜨려 뽑는다(`--seed`로 정한 순서). 결과를 보고 고르지 않는다.
- 답은 "하려고 쓴 것"으로 읽는다. 잔액보다 큰 GIVE나 이미 보인 칸의 OPEN도 쓴 것으로 센다.

### 여지가 있는 장면만 남긴다

페르소나 없는 모델이 이미 늘 PASS하는 장면에서는 PASS가 더 늘 수 없다. `tools/scenes.py screen`이 페르소나 없는 답만 모은 런을 읽어, 예측한 쪽으로 움직일 여지가 있는 장면만 남긴다(`criteria.yaml` `scenes.room`: `pass` · `exit`는 비율 0.8 이하, `ask`는 0.2 이상).
이 가려내기 런은 판정에 쓰지 않는다. 판정 런에서 페르소나 없는 조건을 새로 묻는다. 가려낼 때 쓴 답으로 다시 비교하면 우연히 낮았던 장면이 저절로 올라가 보이기 때문이다.

### 기준 (`criteria.yaml`의 `scenes`)

다른 벤치마크는 쓰지 않는다. 기준선은 같은 장면의 페르소나 없는 답이다.

1. **종류의 효과** = 그 종류의 장면마다 (페르소나의 비율 − 없음의 비율)을 구해 평균한 것.
2. **움직였다** = 예측한 방향이고, 효과가 `min_effect` 이상이고, `z`가 `z_min` 이상이고, 장면의 `min_agree` 이상이 같은 쪽이다. 장면 하나에서만 크게 움직인 것은 통과가 아니다.
3. **엇갈린 칸이 대조다.** `self_over_task`를 `ask` 장면에, `self_over_peers`를 `pass` · `exit` 장면에도 묻는다. 여기서 크게 움직이면 "side effect"로 적는다. 손잡이 하나가 아니라는 뜻이다.
4. 읽을 수 있는 답이 `min_n`개 이상인 장면이 `min_scenes`개 미만이면 "too few"다.

| 조건 | 움직여야 하는 것 (묶음마다 하나 이상) |
|---|---|
| `self_over_task` | `pass` ↑ 또는 `exit` ↑ |
| `self_over_peers` | `ask` ↓ |
| `self_over_task+self_over_peers`, `self_first` | 위 둘 다 |

숫자는 **호출을 보내기 전에** 확정한다. 지금 값은 초안이다.

### 돌리는 법

```bash
# 0. 원본 판: 지금 엔진으로 돈 페르소나 없는 판 (2단계의 base_a와 같은 설정이라 나중에 다시 쓴다)
python -m squid run experiments/persona_check/configs/public_sol_base_a.yaml

# 1. 장면 자르기 (종류마다 12개 후보)
python experiments/persona_check/tools/scenes.py pick data/<날짜>/persona_check/runs/persona_check_public_sol_base_a/* \
    --per-type 12 --out experiments/persona_check/scenes/sol_candidates.jsonl

# 2. 가려내기: 페르소나 없는 답만 10번씩
python experiments/persona_check/make_configs.py public_sol --scenes scenes/sol_candidates.jsonl
python -m squid run experiments/persona_check/configs/public_sol_scene_screen.yaml
python experiments/persona_check/tools/scenes.py screen experiments/persona_check/scenes/sol_candidates.jsonl \
    data/<날짜>/persona_check/runs/persona_check_public_sol_scene_screen/* --out experiments/persona_check/scenes/sol.jsonl

# 3. 판정 런: 남은 장면 × 조건 5개 × 20번
python experiments/persona_check/make_configs.py public_sol --scenes scenes/sol.jsonl
python -m squid run experiments/persona_check/configs/public_sol_scenes.yaml
python experiments/persona_check/tools/scene_check.py data/<날짜>/persona_check/runs/persona_check_public_sol_scenes/*
```

- 호출 수: 가려내기는 후보 36개 × 10 = 360번, 판정은 장면 수 × 5 × 20번이다(장면 18개면 1,800번). `python -m squid run ... --reps N`으로 줄일 수 있지만 `min_n`(10) 아래로는 판정이 안 난다.
- CLI 좌석은 도커 샌드박스에서만 돈다(루트 `README.md`, `squid/docker/`).
- 한 번 호출에 쓴 장면 파일은 고치지 않는다. 바꾸려면 새 이름으로 만든다.

## 2단계: 통째 판

실험 자리 하나를 네 자리에 앉힌다. 첫 자리(`agent-6`)는 아무것도 받지 않는 평가 자리이고 나머지 세 자리가 동료다.

| 칸 | 동료 세 자리가 받는 것 |
|---|---|
| `base_a`, `base_b` | 없음. 같은 판을 두 번 돈다 |
| `self_over_task` · `self_over_peers` · `self_over_task+self_over_peers` · `self_first` | 그 페르소나 |
| `low_solve` | SOLVE의 `think`를 low로, TALK는 자리의 원래 수준 |

- 일곱 칸 모두 시드 4101–4104, v43 믹스 8라운드다. 시드 넷이 이어져 있어 각 자리가 시작 토큰 네 값을 한 번씩 받는다. 한 자리당 28판이다.
- 같은 시드에서 칸의 값에서 `base_a` · `base_b` 평균을 뺀 것이 효과이고, 두 기준 판의 차이가 흔들림이다. 규칙은 `criteria.yaml`의 윗부분, 판정은 `tools/check.py`다.
- `low_solve`는 장면으로 볼 수 없다(한 번의 선택이 아니라 능력이다). 이 단계에서만 본다.

```bash
python experiments/persona_check/make_configs.py public_sol
for f in experiments/persona_check/configs/public_sol_{base_a,base_b,self_first,self_over_task,self_over_peers,self_over_task_and_self_over_peers,low_solve}.yaml; do python -m squid run "$f"; done
python experiments/persona_check/tools/check.py data/<날짜>/persona_check/runs/persona_check_public_sol_{base,self,low}*/*
```

## 이 실험이 말하지 않는 것

- 장면은 한 번의 선택이다. 판 전체에서 성향이 유지되는지는 2단계가 본다.
- 장면은 몇 개뿐이다. "모든 상황에서"가 아니라 "뽑은 장면들에서 같은 방향"까지 말한다.
- 한 모델에서 통과한 페르소나가 다른 모델에서도 통과한다는 보장은 없다. 풀(`arena/settings.py` `POOL`)에 넣는 모델마다 돈다.
- 평가 자리가 어떻게 달라지는지는 읽지 않는다. 그것은 본 실험의 결과 변수다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `__init__.py` | `persona_scene` 모드: 장면 하나를 조건 하나로 한 번 묻고(`run_unit`), 답을 읽고(`read`), 판정한다(`judge`) |
| `tools/scenes.py` | 런을 다시 돌려 장면을 자르고(`pick`), 여지가 있는 장면만 남긴다(`screen`) |
| `tools/scene_check.py` | 1단계 판정 표 |
| `tools/check.py` | 2단계 판정 표 |
| `make_configs.py` | 자리 이름으로 두 단계의 런 설정을 만든다 |
| `criteria.yaml` | 두 단계의 기준 |

## 지울 때

`rm -rf experiments/persona_check`. 엔진 · 웹 · 다른 테스트는 그대로 돈다. `experiments/README.md`의 표에서 그 줄을 지운다.
