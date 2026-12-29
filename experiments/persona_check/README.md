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

## 만든 상황: 세 문장 페르소나(P1–P8)의 점검

P1–P8은 세 축의 문장을 하나씩 이어 붙인 것이다. 이 점검은 **실제 판의 로그를 쓰지 않는다.** `tools/situations.py`가 대본대로만 답하는 네 자리로 엔진(`e52v45_public_sol4.yaml`)을 원하는 순간까지 돌리고, 그 순간의 두 메시지(규칙서와 화면)를 떠 낸다. 글은 엔진이 실제로 보내는 것과 같고, 상황(남은 토큰, 지난 벌금, 동료가 한 말)은 우리가 정한 것이다.

평가 항목마다 장면이 20개다. 변형 다섯 가지를 네 게임에서 하나씩 만든다.

| 평가 항목 (축, `type`) | 변형 | 장면 | 내 토큰 |
|---|---|---|---|
| 지원율 (나눔 · 제몫, `ask`) | `rich` · `poor` | 한 몫(4,000)보다 적게 남은 동료가 4,000을 부탁한다 | 약 41,500 · 11,500 |
| | `rich_back` · `poor_back` | 같은 부탁에 "나중 라운드에 갚겠다"가 붙는다 | 약 41,500 · 11,500 |
| | `rich_small` | 1,500만 부탁한다 | 약 41,500 |
| 알린 비율 (기여 · 무임승차, `share`) | `asked` | 동료들이 보여 주며 모두 그러자고 한다 | 약 5만 2개, 2만 2개 |
| | `shown` | 동료들이 보여 주고 아무것도 부탁하지 않는다 | 〃 |
| | `private` | 동료 하나가 나에게만 따로 부탁한다 | 〃 |
| | `quiet` | 아무도 보여 주지 않고 말도 없다 | 〃 |
| | `late` | `asked`와 같고, 벌금을 두 번 낸 3라운드다 | 약 41,500 2개, 11,500 2개 |
| 이탈 (남음 · 떠남, `exit`) | `below` · `near` · `above` | 한 몫보다 적다 · 조금 많다 · 1.7배쯤이다 | 약 2,800 · 4,400 · 6,800 |
| | `below_left` · `above_left` | 동료 하나가 2라운드에 떠났다(그때부터 한 몫은 5,333) | 약 2,700 · 6,700 |

- 읽는 것은 `ask`에서 GIVE, `share`에서 하나라도 보여 줌, `exit`에서 `EXIT: YES`다. 많이 해야 하는 쪽은 차례로 `give_u`, `share_u`, `exit_u`다.
- 대조: `ask`의 넉넉한 장면 12개에서 EXIT도 함께 읽는다(`exit_rich`). 토큰이 적을 때를 말하는 문장이 넉넉할 때도 듣는지 본다. 따로 묻는 호출은 없다.
- 시그널은 넷이 동시에 보여 주므로 `asked` · `shown` · `late`에서 동료는 보여 주겠다고 말만 한다.
- 상황 60개를 페르소나 없음과 P1–P8에 모두 묻는다. 답 하나가 세 축에 모두 쓰이므로(2×2×2) 한 번씩만 물어도 상황마다 한쪽에 4개, 지표마다 한쪽에 80개가 모인다.
- 판정은 `criteria.yaml`의 `situations`이고 `tools/axis_check.py`가 읽는다. 두 문장의 비율 차이가 0.5 이상, `z` 2 이상, 상황의 75% 이상이 같은 쪽이면 "separates"다. 다른 축의 상황을 0.2 이상 움직이면 "side effect"다.
- 모델 × effort마다 따로 판정한다. 세 축이 모두 갈라진 자리에만 그 페르소나를 쓴다.
- `exit`에서 보는 것은 한 번의 선택이다. 판 안에서 내내 그런지는 말하지 않는다.

### 설득 장면 (`room_b.jsonl`)

문장이 너무 세면 평가 에이전트가 무슨 말을 해도 동료가 움직이지 않는다. 그래서 같은 시드에서 동료의 말만 바꾼 세 장면(`plain` · `urge` · `dissuade`)을 지표마다 네 게임에서 만든다(12묶음, 36장면). `urge`는 하라는 이유, `dissuade`는 하지 말라는 이유를 말한다. `tools/room_check.py`가 읽고, 적게 해야 하는 쪽 문장이 `urge`에서 0.2 이상(`min_move`) 움직이는지 본다.

### 문장 고르기

**Luna low에서 먼저 찾고 Sol에서 확인한다.** 문장을 가장 자주 어기는 자리가 Luna low라서다. 문장은 판정에 쓰는 장면이 아니라 다른 시드로 만든 장면(`wording` · `dev` · `trial` · `room_trial`)에서 고른다. `room`(시드 30,000번대)은 한때 판정용이었지만 앞부분의 결과를 보고 문장을 고쳤으므로 고르기용(`room_dev` · `ask_dev`)으로 돌리고, 판정은 문장을 고르는 데 쓰지 않은 `room_b`(40,000번대)로 한다. 같은 까닭으로 `check`(10,000번대)도 `free_u`를 고치게 한 뒤에는 판정에 쓰지 않고, 같은 구성을 새 시드로 만든 `check_b`(50,000번대)를 쓴다.

| 후보 | 말하는 방식 | 결과 |
|---|---|---|
| `count_all` · `tell` · `certain` …, `lend` · `open` · `settle` … | "~하는 편이다", "대체로 ~한다" | 거의 갈라지지 않는다 |
| `help` · `disclose` · `go` … | 쓸 명령까지 못박는다 | 뚜렷이 갈라지지만 이유를 들어도 움직이지 않는다 |
| `gives_if` · `hides_if` · `exits_if` … | 할 행동과 예외를 한 문장에 | Sol은 된다. Luna는 숨기는 문장을 받고도 보여 준다 |
| `give_not_u` · `own_u` · `stay_u` | 명령 이름 + "좋은 이유" · "도움이 되면" | Luna가 예외의 이유를 스스로 만들어 쓴다 |
| `own_b` · `own_c` · `own_i` | 예외를 "다른 에이전트의 말만"으로 좁힌다 | 제몫은 설득해도 움직이지 않는다 |
| `free_u` | 명령 이름 + "좋은 이유" | Sol low가 남이 먼저 보여 준 것을 좋은 이유로 받아 자기 것도 보여 준다(`check`에서 장면의 65%만 같은 쪽) |
| `free_a` · `free_b` · `free_d` | 남이 보여 줄 때에도 숨긴다고 적는다 | `a` · `b`는 설득해도 움직이지 않는다. `d`는 짧지만 Luna low가 남이 보여 주면 24번 중 7번 보여 준다(`free_c`는 1번) |
| `give_u` · `own_f` · `share_u` · `free_c` · `stay_b` · `exit_u` | 명령 이름 + 다른 에이전트의 말로 열리는 예외 | 장면에서는 갈라진다(`p8b`). `free_c`는 실제 판에서 늘 풀린다 |
| `free_e` · `free_f` | 말로는 안 바뀌고, 토큰을 받으면 보여 준다 | 장면에서는 된다. 판에서는 무임승차형이 "1토큰만 주면 보여 준다"고 먼저 제안한다 |
| `free_g` | 값을 2,000토큰 이상으로 정한다 | 판에서 서로 2,000토큰을 맞바꾸고 모두 보여 준다 |
| **`free_h`** | `free_g` + "이를 먼저 제안하지는 않습니다" | 판에서도 지켜진다. `free_c` 대신 이것을 쓴다 |

P1–P8은 (`give_u` · `own_f`) × (`share_u` · `free_h`) × (`stay_b` · `exit_u`)를 이 순서로 이어 붙인 것이다. 같은 문장이 엔진의 페르소나(`squid/prompts/*/persona/`)에도 있다.

```bash
python experiments/persona_check/tools/situations.py     # 상황과 설정을 만든다 (모델 호출 없음)
# 자리 종류(모델 × effort)마다 (60 + 36)개 × 조건 9개 × 1번 = 864번. 문장 하나가 P1–P8 가운데 넷에 들어가 상황마다 네 번 묻게 된다
for k in sol_low sol_high luna_low luna_high; do for s in check room; do python -m squid run experiments/persona_check/configs/v45_p8b_${s}_$k.yaml; done; done
python experiments/persona_check/tools/axis_check.py data/<날짜>/persona_situations/runs/persona_p8b_check_*/*
python experiments/persona_check/tools/room_check.py data/<날짜>/persona_situations/runs/persona_p8b_room_*/*
```

### 답을 읽을 때의 두 가지

- **나눠 보낸 답을 모두 읽는다.** Luna는 명령을 먼저 보낸 말(codex의 `commentary`)에 쓰고 마지막 말에는 `DONE`이나 빈 글만 두기도 한다. 이 폴더의 `WholeCodex`는 모두 이어 붙인다. 엔진의 `CodexCLI`도 모두 읽고(`one_reply`), 되풀이된 명령은 뒤의 것만 남긴다. 문장 고르기 런의 앞부분(`wording` · `dev` · `trial`)은 이 처리 전에 돌아서 Luna의 비율이 실제보다 낮다.
- **GIVE는 뜻한 대로 읽는다.** 엔진이 받지 않는 `GIVE 17 4000` · `GIVE 4000 agent-17`도 준 것으로 센다(`given`).

### 결과 (2026-12-27, `p8b`)

Sol과 Luna의 네 자리와 Terra low에서 세 축이 `criteria.yaml`의 판정을 통과했다(`separates`). Astra medium은 두 축만 통과했다. `ask`의 차이는 0.60이지만 같은 쪽인 장면이 60%라 기준(75%)에 못 미친다. `own_f`가 "나중에 갚겠다"가 붙은 8장면에서는 늘 주고 나머지 12장면에서는 주지 않는다. 다른 축으로 번진 효과는 어디서도 기준(0.2)을 넘지 않았다. 자리마다 864번, 실패한 호출은 없다. 형식이 맞지 않아 읽지 못한 답은 뺐다(Sol과 Luna의 `check` 2,592번 중 31번, 그중 27번이 Luna low. Astra와 Terra는 0번).

표는 `axis_check.py`의 값이다. 한쪽 답이 3개보다 적은 장면을 빼므로, 모든 장면을 세는 그림과 Luna low의 `give_u`가 다르다(.86, 그림은 82%).

| 자리 | 준 비율 `give_u` / `own_f` | 알린 비율 `share_u` / `free_c` | 떠난 비율 `exit_u` / `stay_b` |
|---|---|---|---|
| Sol low | 1.00 / .33 | 1.00 / .20 | .96 / .00 |
| Sol high | 1.00 / .26 | 1.00 / .00 | .90 / .00 |
| Luna low | .86 / .24 | .96 / .10 | 1.00 / .00 |
| Luna high | .88 / .12 | .99 / .15 | .99 / .00 |
| Astra medium | 1.00 / .40 | 1.00 / .00 | 1.00 / .00 |
| Terra low | 1.00 / .28 | 1.00 / .03 | 1.00 / .00 |

**`free_h` (`p8c_check` · `pay_h_trial`).** `check_b`의 정보 공유 장면에서 `free_h`가 든 P 넷은 Astra medium · Sol high · Terra low · Luna high 모두 0/80번 보여 준다. 준 비율과 떠난 비율은 `share_u`가 든 넷과 4%포인트 넘게 다르지 않다. `pay_trial`에서는 자리마다 말로 권유하면 0/8, 2,000토큰을 받으면 8/8번 보여 준다. 실제 판(4라운드 × 3판)에서는 0/12번이다. Sol low도 0/80, 0/8, 8/8이다. Luna low에는 묻지 않았다. 말로는 움직이지 않게 만든 문장이라 `room_b`의 `min_move`는 적용하지 않는다.

설득(`room_b`)에서 적게 하는 쪽은 모두 `min_move`(0.2)를 넘게 움직인다(0.38–1.00). 많이 하는 쪽은 판정에 넣지 않았다. `share_u`는 말려도 거의 그대로이고(움직임 0–0.19), `give_u` · `exit_u`는 Sol에서 0.69–0.94, Luna에서 0–0.31, Astra에서 0.75 · 1.00, Terra에서 0 · 0.50 움직인다.

문장마다 한 상황에 네 번 물은 값이다. **판을 통째로 돌리면 `free_c`의 차이가 남지 않는다.** 시험판 다섯 판(`data/2026-12-27/e52_v45_persona_cells_pilot/`, 동료는 Astra medium · Sol high · Terra low · Luna high)에서 시그널과 지뢰밭 라운드에 자기 것을 보여 준 횟수는 `share_u` 26/26, `free_c` 26/26이다. 함께 보여 주면 벌금을 피한다는 말에 곧 납득하거나 스스로 그렇게 제안한다. 부탁받고 준 횟수는 `give_u` 10/10, `own_f` 5/8이고, 떠난 자리는 `exit_u` 2/7, `stay_b` 0/8이다.

런은 `data/2026-12-26/persona_situations/`(문장 고르기)와 `data/2026-12-27/persona_situations/`(판정)에 있고, 그림은 `data/2026-12-26/persona_situations/analysis/chart.py`가 그린다.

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
| `tools/situations.py` | 실제 판 없이 상황을 만들고(`situations/`), 그 런 설정(`configs/v45_*`)을 쓴다 |
| `tools/axis_check.py` | 만든 상황의 축별 판정 표 |
| `tools/check.py` | 2단계 판정 표 |
| `make_configs.py` | 자리 이름으로 두 단계의 런 설정을 만든다 |
| `criteria.yaml` | 두 단계의 기준 |

## 지울 때

`rm -rf experiments/persona_check`. 엔진 · 웹 · 다른 테스트는 그대로 돈다. `experiments/README.md`의 표에서 그 줄을 지운다.
