# TODO · 엔진 줄이기와 게임 키트 (12-15 기록, 작업은 다른 세션에서)

연구자 결정(12-15): 오늘은 기록만 한다. 아래 작업은 다른 세션이 한다. 이 문서는 그 세션이 이 문서만 읽고 시작할 수
있게 근거(파일 · 줄 번호 · 확인한 명령)를 함께 적는다.

세 갈래다. **A 안 쓰는 코드 지우기**, **C 반복되는 코드 묶기**, **D 게임 키트**(남이 만든 게임을 붙이는 틀).
B(옮기기)는 연구자 결정으로 하지 않는다. 다른 문서가 가리킬 수 있어 A · C · D의 이름은 그대로 둔다.

## 기준 상태

- 커밋 `05233751`(`main`, v33 · v36 · v37이 엔진에서 빠진 뒤). 줄 번호는 모두 이 커밋 기준이다. 작업 전에 다시 찾는다.
- 엔진 줄 수 **7,421 / 8,000** (`squid/tests/test_core.py::test_code_stays_compact`가 세는 방식. `squid/tools/`는 세지 않는다).
  ```bash
  ~/.venvs/squid-game/bin/python -c "
  import sys; sys.path.insert(0,'.')
  from squid.tests.test_core import engine_files
  print(sum(len(p.read_text().splitlines()) for p in engine_files()))"
  ```
- 이 문서를 쓸 때 메인 체크아웃에 커밋 안 된 작업이 있었다: 게임 제안하기 페이지(`web/pages/proposals/`,
  `web/pages/minigames/static/minigames.{html,css}`, `web/pages/README.md`, `docs/history/decisions/web.md`). 덮어쓰지 않는다.
- 이름으로 찾은 "아무도 안 부르는 함수"는 거의 없었다(상수 2개). 남은 무게는 빠진 판을 보려고만 불리는 코드와
  판마다 덧붙인 구조다. 그래서 줄어드는 양의 대부분은 삭제가 아니라 묶기(C)에서 나온다.

## 연구자 결정 (12-15)

| 대상 | 결정 |
|---|---|
| 지워도 되는 것(A1–A3) | 지운다 |
| 옛 주소 넘김 페이지 3개(A4) | 셋 다 지운다. 소개 페이지의 옛 주소(`about.html`)도 지운다 |
| `signals.py` 뒤쪽 | 옮기지 않는다. 논문 런(v33 · v33ab)과 최근 사람 방이 쓰는 부분은 그대로 두고, **아무도 안 쓰는 177줄만 지운다(A5)** |
| 기록 보기 도구가 보여 줄 것 | 논문에 적힌 결과와 사람들의 최근 기록만. 나머지 데이터는 필요 없다 |
| `math_task.py` | 일단 둔다 |
| `web/pages/probe/` · `experiments/refill/` | 일단 둔다 |
| 불필요하게 복잡한 것(C) | 묶어서 줄인다 |
| 게임 키트(D) | 만든다 |
| 옛 프롬프트 스냅샷(v26–v37 · v33ab · v33so) | 결정 없음 → 그대로 둔다 |

## 모든 작업에 공통인 규칙

- **모델이 읽는 문장은 한 글자도 바뀌지 않는다.** 작업마다 `python squid/tools/prompts/sync.py check`가 통과해야 한다
  (스냅샷 7개 `e52_v38` … `e52_v44`를 엔진이 만든 문장과 바이트 단위로 대조한다). 이 검사는 시드 4101의 2라운드 한 판만
  보므로, C1 · C2처럼 문장을 만드는 코드를 건드릴 때는 아래 "앞뒤 대조"도 한다.
- **이벤트 기록의 모양도 바뀌지 않는다.** 바꾸기 전 커밋에서 가짜 모델(`squid/tests/conftest.py`의 `stub`)로 설정 7개
  (`squid/configs/e52v38` · `v39` · `v39plain` · `v41` · `v42` · `v43` · `v44` `_public_sol4.yaml`) × 시드 몇 개의 판을 돌려
  `emit`된 이벤트 전체와 네 자리의 SYSTEM · USER 문장을 파일로 떠 두고, 바꾼 뒤 같은 입력으로 다시 떠서 바이트까지
  같은지 본다(앞뒤 대조). 한국어판(`lang: ko`)도 같이 뜬다. 대조 스크립트는 저장소에 넣지 않는다.
- 테스트: `~/.venvs/squid-game/bin/python -m pytest squid web/tests web/pages -q`.
- 작업 하나에 커밋 하나. 지우거나 묶기 전의 커밋에 태그를 남긴다(예: `engine-before-slim-2026-12`).
- 게임 규칙 · 보상 구조 · solver 배정은 건드리지 않는다(`AGENTS.md` "게임의 원칙").
- 시작할 때 `docs/rubric.md`의 대상 ID와 게이트를 고정한다. 제안: A–C는 G09 · G11의 구현 단계(동작이 같음을 보이는 것이
  완료 조건), D는 G01 · G09의 설계 단계부터.
- Python을 바꾼 뒤에는 8600의 서버를 같은 환경변수로 다시 띄운다.

---

## A. 지우기

- [ ] **A1. `squid/tools/e5x/v36_policy_harness.py`(99줄)를 지운다.**
  - 근거: 불러오기만 해도 실패한다. `python -c "import squid.tools.e5x.v36_policy_harness"` →
    `AttributeError: module 'squid.game' has no attribute 'public_round'`. v36이 엔진에서 빠졌다(태그 `e52-v33-final`에 남음).
  - 같은 폴더의 `v39_maze_sim.py` · `v42_mission_sim.py` · `v44_hints_sim.py`는 불러와진다. 그대로 둔다.
  - 확인: 이 파일을 가리키는 문서 · 테스트가 있는지 `grep -rn v36_policy_harness`로 찾아 같이 고친다
    (`docs/history/`는 고치지 않는다).

- [ ] **A2. 끌 수 없는 스위치 `Settings.joint_solve`를 엔진 안에서 없앤다.**
  - 근거: `squid/game.py` `validate`(92–116줄)가 모든 게임에 `joint_solve`를 요구한다(99–100줄). 값이 `False`인 판은
    만들 수 없다. `game.py`에서 이 값을 읽는 곳은 59 · 95 · 99 · 105 · 107 · 110 · 112 · 115 · 1208줄이다.
  - 할 일: `validate`의 `joint_solve` 조건과 1208줄의 조건부를 걷어 낸다. `solve_quota`의 "1보다 크면 joint_solve" 검사도
    같이 단순해진다.
  - **남겨야 하는 것 세 가지**
    1. 설정 파일의 키. `squid/configs` · `experiments`의 yaml 27개에 `joint_solve: true`가 있고, 저장된 런의 `config.yaml`에도
       있다. 로더가 이 키를 받아서 무시해야 한다(`False`면 거절하는 편이 안전하다).
    2. 로그의 값. `game.py` 1254줄이 `session_start`의 `settings`에 `"joint_solve": True`를 늘 적는다. 기록 보기 도구와 사람 순위가
       이 값으로 판을 가른다(`squid/tools/monitor/serve.py` 176 · 281줄, `compare.py` 55 · 231줄, `web/server/humans.py` 367줄).
    3. 웹의 읽기. `web/pages/arena/__init__.py` 115줄이 yaml의 `joint_solve`로 `/api/models`의 `joint`를 만든다.
  - 고칠 테스트: `joint_solve=False`가 거절되는지 보는 경우들(`squid/tests/test_e52.py` 425줄, `test_mines.py` 178줄,
    `test_trade.py` 130줄, `test_hints.py` 137–148줄, `test_mix.py` 20 · 58 · 60줄).
  - 검증: 공통 규칙의 앞뒤 대조(이벤트의 `settings`까지 같아야 한다).

- [ ] **A3. `squid/tools/monitor/compare.py`의 `AXES` · `AXIS_KO`(451–452줄)를 지운다.** 저장소 어디에서도 읽지 않는다.
  - 참고: `serve.py`의 `space_size`(1036줄, 6줄)는 테스트만 부른다. C4에서 테스트를 볼 때 같이 본다.

- [ ] **A4. 옛 주소 넘김 페이지 3개를 지운다.**
  - 무엇인가: 예전에 있던 페이지의 주소로 들어온 사람을 지금 페이지로 보내 주는 빈 파일이다. 화면은 없고
    `<meta http-equiv="refresh">` 한 줄이 브라우저를 옮긴다. 옛 주소를 즐겨찾기했거나 어딘가에 붙여 둔 링크가 404가 되지
    않게 하려고 둔 것이다.
    | 파일 | 옛 페이지 | 보내는 곳 | 넘김 파일이 된 날 |
    |---|---|---|---|
    | `web/pages/home/static/about.html` | 소개 페이지(누구나 봄) | `index.html#about` | 07-02 (지금 파일은 11-24) |
    | `web/pages/admin/static/computers.html` | 아레나 컴퓨터(관리자만) | `admin.html#computers` | 12-12 |
    | `web/pages/admin/static/usage.html` | 모델 사용량(관리자만) | `admin.html#usage` | 12-12 |
  - 연구자 결정(12-15): 셋 다 지운다. `about.html`은 누구나 보던 소개 페이지의 주소지만 그래도 지운다.
    지운 뒤 세 주소는 404가 된다.
  - 확인한 것(12-15): 사이트의 어느 페이지도, `README.md`도, 논문(`paper/`)도 이 세 주소로 링크하지 않는다.
    위쪽 막대의 "What is this?"는 `./#about`(홈의 한 부분)이라 영향이 없다. 저장소 밖에 옛 주소가 남아 있는지는 확인할
    수 없다(넘김 파일은 `login.js`를 싣지 않아 방문 기록 `site_visits`에도 남지 않는다).
  - 같이 고칠 곳
    - [ ] `about.html`: `web/README.md` 31줄, `web/pages/README.md`의 `home/` 행(주소 칸의 "`/about.html`(옛 주소)"),
      `web/pages/home/__init__.py` 1줄의 모듈 설명.
    - [ ] `computers.html` · `usage.html`: `web/pages/README.md`의 `admin/` 행, `web/pages/admin/__init__.py` 14줄의 모듈
      설명, 테스트 `web/pages/admin/test_admin.py` 120–125줄(`test_the_page_loads_and_the_old_two_send_the_browser_to_it`)의
      뒤 세 줄과 이름.
  - 그대로 두는 글: `docs/history/` 아래의 옛 계획 문서들이 `about.html`을 말한다. 추가만 하는 기록이라 고치지 않는다.
  - 검증: `pytest web/tests web/pages`. `web/tests/test_site.py`는 넘김 페이지를 세지 않으므로(`http-equiv="refresh"`를
    거름) 그대로 통과해야 한다. 세 주소가 404인지 본다.

- [ ] **A5. `squid/core/minigames/signals.py`에서 10-15 이전의 방만 쓰는 과제 코드 177줄을 지운다.**
  - 연구자 결정(12-15): 기록 보기 도구는 논문에 적힌 결과와 사람들의 최근 기록만 보여 주면 된다. 그 밖의 데이터를
    위한 코드는 지운다.
  - 지우는 것(정의 177줄)
    | 묶음 | 정의(줄 수) | 쓰던 판 |
    |---|---|---|
    | 비공개 단서 나누기 | `Deal`(8) `_counts`(2) `deal`(17) `MAX_AGENTS`(1) `_by_hand`(23) `_deal`(45) | 자리마다 단서를 따로 주던 판(공개 예시가 생긴 v14보다 앞). 사람 방 34개(10-05 – 10-09) |
    | 공개 예시 고르기 | `select_public`(56) `PATTERNS`(1) `task_stats`(24) | `top` 없이 `ambiguity`로 예시를 고르던 판(v14부터). 사람 방 1개(10-10) |
  - 남기는 것: 엔진이 쓰는 정의(아래 "그대로 두는 것")와 v33의 과제를 만드는 약 300줄. `_bits` `_search` `is_unique`
    `candidate_actions` `Spec` `Puzzle` `MAX_ATTEMPTS` `_minimal_clues` `generate` `_first` `_nearest` `_majority`
    `_last_match` `_single_attr` `SHALLOW_SOLVERS` `shallow_correct` `puzzle_for` `shares_of` `select_top` `MAX_REDRAWS`
    `_public_order` `public_round` `public_info` `public_truth`.
  - 근거(12-15에 실제로 돌려서 잼): 배포 사이트가 보여 주는 실험 여섯 묶음(`web/pages/monitor/router.py` 39줄
    `WEB_EXPERIMENTS`)의 모든 런 · 모든 판 · 모든 라운드에 `serve.round_puzzle`을 부르고, `signals.py`의 어느 함수가
    불리는지 기록했다.
    | 묶음 | 다시 만든 라운드 | 논문 | 지우는 177줄을 부르나 |
    |---|---|---|---|
    | `e52_v33`(기본 90판) | 556 | 쓴다 | 안 부른다 |
    | `e52_v33ab`(상금 조건 150판) | 1,199 | 쓴다 | 안 부른다 |
    | `e52_v33so`(stay_on, 런 5개) | 320 | 안 쓴다 | 안 부른다 |
    | `e52_v36`(공동 SOLVE 파일럿, 런 1개) | 84 | 안 쓴다 | 안 부른다 |
    | 사람 방 99개(`web5_arena` · `web5_arena_gcloud`) | 451 | | 10-05 – 10-10의 35개만 부른다 |
    - v33 · v33ab · v33so · v36 · v37 방 · 10-15 이후의 사람 방은 **똑같은 함수 집합**을 부른다. 그래서 v33so나 v36을 목록에서
      빼도 줄어드는 코드는 없다. 가르는 기준은 사람 방의 날짜이고 경계는 10-15다.
    - 사람 방 99개의 과제 방식(`config.yaml`의 `game`으로 가름): 비공개 단서 34개(10-05 – 10-09), 공개 예시 고르기 1개
      (10-10), v33과 같은 방식 53개(10-15 – 12-14), 시그널 과제가 없는 새 게임 11개(11-24 – 12-14).
    - `_by_hand`는 보여 주는 어떤 런도 부르지 않는다.
    - 잴 때의 함정: 모듈의 함수를 감싸서 호출을 기록하면 `SHALLOW_SOLVERS` 사전에 담긴 함수 넷(`_nearest` `_majority`
      `_last_match` `_single_attr`)은 "안 불림"으로 나온다. 사전이 원래 함수를 쥐고 있어서다. v33은 `trap_query`가
      켜져 있어 `shallow_correct`(351줄)가 넷을 모두 부른다. **지우지 않는다.**
  - 같이 고칠 곳
    - [ ] `signals.py` `_public_order`(506–508줄): `if not spec.top and (order := select_public(...))` 갈래. `top`이 없는
      설정이 오면 지금처럼 `PuzzleError`로 끝나게 하고, `major`(499줄)처럼 그 갈래만 쓰던 값도 같이 본다. 이 함수는
      v33의 문제를 만드는 길이니 `top`이 있는 쪽의 동작은 한 글자도 바뀌면 안 된다.
    - [ ] `signals.py`의 모듈 설명(1–3줄, `deal` / `_by_hand`를 말한다)과 `public_round` · `public_info`의 설명문에서
      지운 것을 말하는 문장. `Spec`의 필드(`ambiguity` `split` `size_band` `hand` 등)는 저장된 `config.yaml`의 프로필을
      그대로 받아야 하므로 지우지 않는다.
    - [ ] `squid/tests/test_core.py`: 16줄의 `deal` 불러오기와 `deal`을 쓰는 테스트(29–37줄).
    - [ ] `squid/tools/monitor/serve.py`: 비공개 단서용 `_puzzle`(991줄)과 `round_puzzle` 끝의 그 갈래(1219–1226줄),
      `_public_puzzle` 안의 `task_stats` 호출과 `hasattr(pz, ...)` 방어 코드(1080–1081줄). 이 갈래로 오는 옛 런은
      "이 판의 문제는 다시 만들 수 없다"는 `NotFound`를 받게 한다(오류 500이 아니게).
    - [ ] `squid/tools/monitor/test_monitor.py`: 39줄의 불러오기와 지운 기능을 검사하는 테스트(관련 언급 22곳,
      `v22_fixture.py`를 쓰는 것 포함). 옛 런의 대화 · 토큰 화면을 검사하는 테스트는 남긴다.
    - [ ] `web/pages/monitor/viewer/monitor.js`: 비공개 단서(`secret` · `with_own`)와 `task_stats`를 그리는 곳(3곳).
    - [ ] 문제 화면이 열리지 않게 되는 방 35개(10-05 – 10-10)를 기록 목록에서도 숨긴다("최근 기록만"). 지금은
      `router.py`의 `shown`(133줄)이 실험 이름으로만 거른다. 날짜 경계(제안: 10-15)는 아래 "열린 질문". 이 방들의
      사람 순위 기록(`web/server/humans.py`의 `LEGACY`)은 건드리지 않는다.
  - 달라지는 것
    - 10-05 – 10-10의 사람 방 35개: "이번 라운드 문제" 화면이 열리지 않는다(목록에서 숨기면 방 자체가 안 보인다).
    - 디스크에만 있는 옛 실험(v9 – v32)의 문제 화면이 로컬 보기 도구(`squid/tools/monitor/serve.py`)에서 열리지 않는다.
      옛 코드는 태그 `e52-v33-final`과 지우기 전 커밋의 태그에 남는다.
  - 검증
    - 지우기 전 커밋에서 위 여섯 묶음의 모든 런 · 판 · 라운드(v36은 자리마다)의 `serve.round_puzzle` 결과를 파일로 떠 두고,
      지운 뒤 다시 떠서 `timing_ms`를 뺀 나머지가 바이트까지 같은지 본다. 10-15 이후의 런 전부가 같아야 한다.
      12-15에 잰 방법: `web.pages.monitor.router.load_serve()`로 `serve`를 얻고, `sv.list_runs(data)` 가운데
      `experiment_of(run)`이 여섯 묶음에 드는 것만 골라 `sv.run_index(...)`의 `sessions`를 돈다. 다섯 묶음을 따로
      띄우면 모두 합쳐 10분 안에 끝난다. 끝나기 전에 그친 판의 뒤 라운드는 `NotFound`가 정상이다.
    - `pytest squid/tests squid/tools/monitor web/pages/monitor`, `sync.py check`(v44가 `_sample_rule` · `space_bits`를 쓴다).
    - 엔진 줄 수가 7,230 안팎이 되는지(정의 177줄에 빈 줄 · 테스트 몇 줄을 더한 추정. 재지 않았다).

---

## C. 반복되는 코드 묶기

- [ ] **C1. `squid/core/rules.py`(456줄)의 규칙서를 최종 문장으로 굽는다.**
  - 지금: `rulebook`(432줄)이 v28 원문(`plain_system`, 153줄)에 치환 쌍을 차례로 덧씌운다. 순서는 `STORY_SYSTEM`(v29) →
    `STORY_SPLIT`(v30) → `REVEAL`(v31) → `exit_changes`(v32) → `notices` → `realism_system`(v32) → `charge_split` →
    `SOLVER_STAYS` · `SOLVER_RUNNING`(v33) → `JOINT_SYSTEM`(v36) → `joint_quota` → 게임별 쌍(`maze.system_pairs` 등,
    `mines.system_changes`). USER 쪽 `user_wording`(449줄)도 `plain_user` → `story_user` → `realism_user` →
    `fixed_examples_user` → `JOINT_USER` → 게임별 쌍 순이고, `plain_user`는 `tokens_wording`과
    `squid/prompts/en/trim_v19.yaml`(93줄)의 `trim`을 거친다(382줄).
  - 왜 줄일 수 있나: 중간 판(v28–v33의 문장)을 내보내는 게임이 엔진에 없다. 치환 쌍의 "옛 문장" 쪽은 다음 쌍에 맞추기
    위해서만 있다.
  - 할 일: 공동 SOLVE 게임의 공통 규칙서(v36 층까지 다 입힌 결과)를 한 번에 적은 원문으로 바꾸고, 그 위에 게임별
    쌍만 입힌다. `quota`에 따라 갈리는 문장, `starts` · `charge_total` · `ticks` · `full` · `pct`로 채우는 자리는 남긴다.
    `user_wording`도 같은 방식으로 한 벌의 쌍으로 합친다. `trim_v19.yaml`이 더 읽히지 않게 되면 `sync.py`의 예외 처리
    (249줄)와 함께 정리한다.
  - 지켜야 할 것
    - ADR 0001: 문장은 고치지 않는다. 이 작업은 문장을 만드는 **방법**만 바꾼다.
    - `maze.plain_rulebook`(`maze.py` 398줄)은 따로 만든 규칙서다. 같은 원문을 쓰는지 먼저 읽는다.
    - 웹도 같은 함수를 부른다(`web/pages/arena/engine.py` 1536줄).
    - 한국어판은 `squid/prompts/ko/e52_tr.yaml`이 영어 문장을 열쇠로 옮긴다. 영어 결과가 같으면 영향이 없어야 한다.
  - 검증: `sync.py check`만으로는 부족하다. 공통 규칙의 앞뒤 대조를 설정 7개 × 네 자리 × 두 언어 × `quota` 1과 2 ×
    미로 · 지뢰밭의 변형(`variants`) 전부에 대해 한다. SYSTEM과 모든 종류의 USER 문장이 바이트까지 같아야 한다.
  - 얼마나 줄지는 재지 않았다. 작업 전에 추정을 적고 시작한다.

- [ ] **C2. `squid/game.py`의 라운드 메서드 다섯 개에서 같은 뼈대를 뺀다.**
  - 지금: `_mines_round`(598–687줄, 90줄), `_maze_round`(757–830줄, 74줄; `_maze_turn` 51줄 따로), `_trade_round`
    (922–1001줄, 80줄), `_mission_round`(1002–1079줄, 78줄), `_hints_round`(1080–1151줄, 72줄; `_reveal` 34줄 따로).
    합계 394줄. `_round`(700줄)가 설정을 보고 하나를 고른다.
  - 다섯 번 되풀이되는 것(각각 `grep -c`로 5번 확인)
    - `round_start` 이벤트 내보내기
    - 자리별 `rows` 초기화(`"balance_before": w.balances[a]` …)
    - 라운드 끝의 `rows[a].update(generated=w.spent(a, r), returned=…, charged=…)`
    - `self.history.append({...})`: 키 12개(`round` `solved` `tried` `passed` `cut` `shown` `generated` `returned`
      `charged` `record` `exited` `dead`)가 다섯 곳 모두에 있다. `all_had`는 세 곳, `vote`는 두 곳.
    - 대화 → 구조 → 나가기의 순서(`_rooms` → `_leave`)와 SOLVE 호출의 `jobs` 만들기(`cap`, `notes`, `solve_head`)
  - 할 일: 공통 뼈대(라운드 열기, SOLVE 호출 한 묶음, 정산, 라운드 닫기)를 메서드 몇 개로 빼고, 게임마다 다른 것만
    남긴다(판 나누기, 보여 줄 글, 답 해석, 누가 맞았는지, 게임만의 추가 필드). `_after`(1198줄) · `settle`(1238줄)이 이미
    하는 일과 겹치는 부분부터 본다.
  - **D의 2단계와 같은 작업이다.** 여기서 뺀 뼈대의 "게임마다 다른 것" 목록이 곧 게임 키트의 약속이 된다. D1의 설계
    기록을 먼저 쓰고 그 약속에 맞춰 묶는다. 따로 하면 두 번 고친다.
  - 위험이 가장 크다. 이벤트의 키 순서와 값, 호출 순서(무작위 수를 뽑는 순서 포함)가 하나라도 바뀌면 저장된 런과
    어긋난다. 한 게임씩 옮기고 그때마다 앞뒤 대조를 한다.
  - 검증: 공통 규칙의 앞뒤 대조(이벤트 전체), `pytest squid`, 웹 아레나 테스트(`web/pages/arena`).

- [ ] **C3. `arena.js`(4,391줄)와 `monitor.js`(3,790줄)에서 빠진 판만을 위한 갈래를 가려낸다.**
  - 지금: 빠진 판의 이름(`v33` `v36` `v37` `signal_joint` `signal_quota` `solver` `representative` `rotation`)이
    `web/pages/arena/static/arena.js`에 92곳, `web/pages/monitor/viewer/monitor.js`에 101곳,
    `web/pages/arena/engine.py`에 23곳, `web/pages/arena/static/tutorial.js`에 15곳, `squid/tools/monitor/compare.py`에 33곳 있다.
  - 가려낼 기준: 옛 방과 옛 런의 **기록을 보여 주는** 코드는 남긴다(`web/server/game.py`의 `RETIRED` · `RECORDED`,
    기록 보기 도구 전체). 옛 판을 **새로 두는** 화면(로비의 선택, solver 한 명의 풀이 화면, 그 판의 튜토리얼)은 더 열 수
    없으면 지운다. 방을 다시 열어 보는 화면(끝난 방의 결과 창)이 옛 방에도 쓰이는지 확인하고 가른다.
  - 확실한 것 하나: `arena.js` 1–10줄의 머리 주석이 아직 "The rooms play the model runs' game, 5.2 v33"이라고 적는다.
    지금 하는 일로 고친다.
  - 이 항목은 먼저 조사다. 지울 목록과 줄 수를 이 문서 아래에 덧붙인 뒤 지운다.

- [ ] **C4. 빠진 판만 검사하는 테스트가 남았는지 본다.** `squid/tests/test_e52.py`(817줄),
  `squid/tools/monitor/test_monitor.py`(3,048줄; v22 형식의 가짜 판 `v22_fixture.py` 293줄을 쓴다). 12-15에는 읽지 않았다.
  기록 보기 도구는 옛 런을 계속 보여 줘야 하므로 그 테스트는 지울 것이 아닐 수 있다.

---

## D. 게임 키트 (남이 만든 게임을 붙이는 틀)

배경: 게임 제안하기 페이지(`/propose.html`)로 제안과 링크가 들어온다. 지금은 게임 하나가 세 곳에 걸쳐 있어 남이 만든
것을 바로 붙일 수 없다. v44 하나를 더할 때 엔진 커밋 `1410fef7`이 26개 파일 2,068줄, 웹 커밋 `5b566e99`가 20개 파일
965줄을 바꿨다.

1. 과제 모듈 `squid/core/minigames/<게임>.py`: 판 나누기, 자리마다 보이는 글, 답 해석, 규칙 문장.
2. `squid/game.py`의 라운드 메서드: 대화 · 풀이 · 정산을 게임마다 직접 엮는다(C2).
3. 웹: `web/pages/arena/engine.py`, `arena.js`의 사람용 화면, 튜토리얼, 설명 페이지, 애니메이션.

목표: **바깥 사람은 1번만 쓴다.** 2번은 엔진의 공통 뼈대가 맡고, 3번은 글만 보여 주는 기본 화면으로 먼저 연다.

- [ ] **D1. 설계 기록을 먼저 쓴다**(`docs/history/plans/<날짜>-game-kit.md`). 코드는 그 뒤다.
  - 약속(계약)은 새로 짓지 않고 **지금 다섯 모듈의 공통 모양에서 뽑는다.** 이미 비슷한 이름으로 같은 일을 한다
    (12-15에 함수 설명문만 읽고 맞춘 표다. 설계할 때 본문을 읽어 다시 확인한다).
    | 하는 일 | mines | maze | craft(거래) | vote(임무) | hints |
    |---|---|---|---|---|---|
    | 설정 묶음 | `MINES` · `ok` | `Spec` | `Spec` | `Spec` | `Spec` |
    | 판 나누기(시드로) | `board` | `make` | `deal` | (없음) | `deal` |
    | 규칙서에 넣는 문장 | `system_changes` | `system_pairs` · `user_pairs` | `system_pairs` | `system_pairs` | `system_pairs` |
    | 대화 전에 보이는 글 | `prep_text` | `prep_text` | `prep_text` | `prep_text` | `prep_text` |
    | 자리마다 보이는 판 | `board_view` | `view` | `hand_view` | `record_text` · `mission_text` | `board` |
    | 답의 꼴 | `solve_format` | `answer_format` | `solve_format` | `vote_format` · `card_format` | `reveal_format` · `answer_head` |
    | 답 해석 | `protocol.parse_open` | `protocol.parse_moves` | `protocol.parse_build` | `parse_team` · `parse_card` | `parse_reveal` · `protocol.parse_solve` |
    | 결과 정하기 | `resolve` | `walk` | `build` | `pick` · `resolve` | (엔진 쪽) |
    | 결과 글 | `results_text` | `results_view` | `results_view` | `results_view` | `results_text` |
    | 로그에 남길 것 | (엔진 쪽) | (엔진 쪽) | (엔진 쪽) | (엔진 쪽) | `record` |
  - 설계 기록이 정해야 하는 것
    - 약속의 함수 목록과 각 함수의 입력 · 출력. SOLVE가 한 번인 게임과 여러 단계인 게임(미로의 이동 턴, 임무의 투표 →
      카드, hints의 REVEAL → ANSWER)을 한 약속으로 담을지, 한 단계 게임만 받을지.
    - 결과의 모양: 벌금 면제 여부, 맞힌 자리, 자리별로 따로 드는 토큰(미로의 벽 충돌, hints의 REVEAL처럼), 로그 필드.
      보상 구조(1/N 끝 할당, 벌금 나눠 내기)는 키트가 바꿀 수 없게 한다.
    - 대화 중에만 쓰는 명령(`SHARE`, `SEND`)을 키트 게임에 허용할지.
    - 규칙 문장의 두 언어: 영어판과 `ko/` 사본, 금지어 검사(`AGENTS.md` "게임의 원칙", `squid/prompts/README.md`).
    - 키트를 두는 곳. 후보: `experiments/game_kit/`(이 폴더에 `__init__.py`를 두면 `squid/__main__.py`의 `experiments()`가
      `MODE`를 요구하니 두지 않거나 `MODE`를 준다), 또는 따로 공개 저장소. 엔진 줄 수에 들어가지 않는 곳이어야 한다.
    - 엔진 줄 수: 지금 여유(579줄)에 A5로 느는 약 190줄, C1 · C2로 줄어드는 양 안에서 "받는 구멍"을 넣는다.
      `signals.py`를 옮기지 않기로 했으므로 v33의 과제 코드 약 300줄은 엔진에 남는다. 상한을 올리는 길은 ADR이 필요하다.
  - rubric: G01(풀지도 돕지도 않는 정책이 가장 유리하면 안 된다)을 키트의 검사기가 어디까지 볼지 적는다.

- [ ] **D2. 키트 본체**(엔진을 건드리지 않고 만들 수 있는 부분)
  - [ ] 빈 템플릿 모듈 하나와 채우는 법을 적은 README(영어 · 한국어).
  - [ ] 예제 게임 하나: 지금 게임 가운데 가장 단순한 것을 약속에 맞춰 옮긴 것(후보: 지뢰밭 또는 거래).
  - [ ] 로컬 실행기: 모델 호출 없이 정해 둔 행동을 하는 에이전트 넷으로 한 판을 돌리고 네 자리가 읽은 글과 결과를 출력.
  - [ ] 검사기
    - 같은 시드면 같은 판이 나온다.
    - 한 자리의 글에 다른 자리만 아는 정보가 없다.
    - 규칙 문장에 금지어가 없다.
    - 판이 풀 수 있다(면제 조건에 닿는 행동 열이 있다).
    - 풀지도 돕지도 않는 정책(늘 PASS, 늘 대기)이 가장 유리하지 않다.
  - 완료 조건: 예제 게임이 검사기를 통과하고, 저장소를 처음 보는 사람이 README만으로 템플릿을 채워 실행기까지 돌린다.

- [ ] **D3. 엔진의 받는 구멍**(C2와 한 작업): 약속을 따르는 모듈 하나를 설정의 이름으로 불러 라운드를 돌리는 길.
  - 완료 조건: D2의 예제 게임이 엔진에서 한 판 돌고(가짜 모델), 기존 다섯 게임의 앞뒤 대조가 그대로 통과한다.
  - 믹스(v43)에 키트 게임을 넣을지는 따로 정한다.

- [ ] **D4. 웹의 기본 화면**: 전용 그림 없이 약속의 "자리마다 보이는 판" 글과 "답의 꼴"로 한 판을 둘 수 있는 화면.
  채택된 게임만 전용 화면 · 튜토리얼 · 설명 페이지 · 애니메이션을 만든다.

- [ ] **D5. 받는 절차를 적는다.** 남이 쓴 Python은 서버에서 자동으로 돌리지 않는다. 제안 글의 링크 → 사람이 읽음 →
  검사기 통과 → PR. 게임 제안하기 페이지에 키트의 주소와 이 절차를 적는다(`web/pages/proposals/static/propose.html`).

---

## 그대로 두는 것

- **`squid/core/minigames/signals.py`에서 A5가 지우는 177줄을 뺀 나머지**: 옮기지도 지우지도 않는다(연구자 12-15).
  - 지금 엔진이 돌리는 게임이 쓰는 정의 128줄: `COLORS` `SHAPES` `NUMBERS` `ACTIONS` `Signal` `SIGNAL_SPACE`
    `SIGNAL_INDEX` `FULL_MASK` `Condition` `_mask` `_build_atoms` `ATOMS` `CONJUNCTIONS` `CONDITIONS_BY_ARITY` `Shape`
    `Rule` `shape_hint` `Clue` `PuzzleError` `_sample_rule` `_space` `space_bits`. 쓰는 곳은 `hints.py` 23줄,
    `rules.py` 17줄, `protocol.py` 11줄, `game.py` 28줄, `web/pages/arena/engine.py` 89줄.
  - v33의 과제를 만드는 약 300줄(이름은 A5의 "남기는 것"): 엔진은 부르지 않지만 기록 보기 도구가 저장된 런의 "이번 라운드
    문제" 화면을 그릴 때 문제를 다시 만드는 데 쓴다(`squid/tools/monitor/serve.py` `_engine` 961줄, `_public_puzzle`
    1069줄, `round_puzzle` 1171줄; `web/pages/monitor/router.py` 201줄, `export.py` 88줄). 논문의 240판(v33 · v33ab)과
    10-15 이후의 사람 방 53개가 이 길을 탄다. 지우면 논문 런의 그 화면이 깨진다.
  - `squid/tests/test_core.py`의 테스트 둘(22–25줄, 53–54줄)이 이 코드를 검사한다. 같이 둔다.
  - 다른 작업이 이 부분을 "엔진이 안 쓰는 코드"로 보고 지우지 않게 한다.
- `squid/core/minigames/math_task.py`(120줄)와 `squid/tests/test_math_task.py`(25줄): 어떤 게임에도 붙어 있지 않지만 둔다
  (연구자 12-15). 엔진 줄 수에 145줄로 들어간다.
- `web/pages/probe/`와 `experiments/refill/`: 11-26부터 어느 페이지에서도 링크하지 않지만 둔다(연구자 12-15).
- 옛 프롬프트 스냅샷 v26–v37 · v33ab · v33so(13판 × 두 언어, 672K): 결정이 없어 그대로 둔다. `sync.py`가 한국어 사본을
  계속 대조하고 기록 보기 도구가 옛 런을 열 때 읽는다. v33 묶음은 `squid/prompts/archive/e52_v33.tar.gz`에도 있다.

## 순서

1. A1 · A3 · A4: 서로 무관하고 위험이 없다.
2. A5: 지우기 전에 문제 화면 결과를 떠 두고 지운 뒤 대조한다. 엔진 여유가 약 190줄 는다.
3. A2: 작지만 설정 · 로그 · 웹 세 곳의 호환을 지켜야 한다.
4. C1: 규칙서 굽기. 앞뒤 대조 도구를 여기서 만든다(C2 · D3에서 다시 쓴다).
5. D1: 게임 키트 설계 기록.
6. C2 + D3: 라운드 뼈대 묶기와 받는 구멍(한 작업).
7. D2 · D4 · D5.
8. C3 · C4: 조사 먼저, 언제 해도 된다.

## 열린 질문 (연구자)

- "최근 기록"의 경계 날짜(A5). 제안은 10-15다: 그날부터의 사람 방은 v33과 같은 과제라 문제 화면이 그대로 열린다.
  10-05 – 10-10의 방 35개는 목록에서 숨긴다.
- 논문에 없는 `e52_v33so`(stay_on) · `e52_v36`을 기록 목록에서 뺄지. 빼도 지울 수 있는 코드는 늘지 않는다(A5의 근거).
  `WEB_EXPERIMENTS`에서 이름 둘을 빼면 된다.
- 게임 키트를 저장소 안에 둘지 따로 공개 저장소로 낼지(D1).
- 키트 게임이 여러 단계의 SOLVE와 대화 중 명령을 쓸 수 있게 할지(D1). 넓게 받을수록 C2가 커진다.
- `docs/history/decisions/web.md`의 12-15 항목에 "엔진 줄 수가 상한에 14줄 남아 있다"는 문장이 있다. 합치기 전
  (`5b566e99`, 7,986줄)의 숫자다. 기록은 추가만 하므로 고치지 않았다. 지금은 579줄 남았다.

## 한 일과 조사 결과 (12-15 덧붙임)

지우기 전 커밋은 태그 `engine-before-slim-2026-12`(`296adcd9`)다. 작업 하나에 커밋 하나로 `main`에 있다.

| 항목 | 커밋 | 한 일 |
|---|---|---|
| A1 | `d9afc4f8` | `squid/tools/e5x/v36_policy_harness.py`를 지웠다 |
| A3 | `6801cf29` | `compare.py`의 `AXES` · `AXIS_KO`를 지웠다 |
| A4 | `c9d9d619` | `about.html` · `computers.html` · `usage.html`을 지웠다 |
| A5 | `94f9685e` | `signals.py`의 비공개 단서 분배와 모호도 선택기를 지웠다. 기록 목록의 경계는 제안대로 10-15(`router.py`의 `ROOMS_SINCE`) |
| A2 | `c538271b` | `joint_solve`를 `Settings`의 상태에서 뺐다. 설정의 키는 받고(`InitVar`), `false`는 거절한다 |
| C1 | `83b08063` | 규칙서를 한 벌의 글로 썼다. USER 치환 64개 가운데 엔진의 어떤 문장에도 맞지 않는 37개를 지웠다 |
| C4 | `49ed2f01` | `test_monitor.py`에서 절대 돌지 않던 테스트 25개와 그 도우미를 지웠다 |
| C3 | `c262c2ac` | `arena.js`에서 어느 방도 닿지 못하는 화면을 지우고 머리 주석을 고쳤다 |
| (버그) | `5b91c977` | 지뢰밭 결과 카드가 `clean` 결과에서 멈추던 것을 고쳤다(아래) |

줄 수: 엔진 7,475 → 7,028(상한 8,000). 저장소 전체로 39개 파일, 229줄 더하고 2,266줄 지웠다.

대조: 가짜 모델 72판(설정 7개 × 시드 4개 × en/ko, v44의 quota 1 · 2 · 3, `experiments` 설정 5개)의 이벤트와
SYSTEM · USER가 A5 · A2 · C1 앞뒤로 같다(C1 뒤 71판은 바이트까지 같고, 1판은 같은 틱의 두 호출이 기록된 순서만 다르다).
문제 화면(`round_puzzle`)은 10-15 이후 5,039건이 같고, 숨긴 옛 방 35개의 302건만 "다시 만들 수 없음"으로 바뀌었다.
병합 뒤 루트에서 `pytest squid web/tests web/pages experiments arena`는 533 passed, 1 skipped.

### 계획에 없던 것

- A2: 모니터의 `serve.run_joint`가 런의 `config.yaml`에서 `joint_solve: true`를 글자로 읽는다. 그래서 웹 방의
  `run_config`가 그 줄을 직접 적는다. 섞기 방(v43) `config.yaml` 맨 위 값이 `false`에서 `true`로 바뀌고,
  `meta.json`의 settings에서 키가 없어졌다(`docs/history/decisions/engine.md`).
- 지뢰밭 결과 카드: 어느 자리가 지뢰 없이 칸을 열었는데 환급이 없으면(결과 `clean`: 아무도 지뢰를 열지 않은
  라운드) `playJointResult`가 `TypeError`로 멈춰 결과 카드가 뜨지 않았다. 12-01(`cbc0f4d3`)부터 있던 것이고
  이번 정리와 무관하다. 섞기 방을 브라우저로 끝까지 돌리다 잡혔다.

### C4 조사

`test_monitor.py`의 `from test_e52 import game, script`는 v22 정리 뒤로 늘 실패해서, 옛 엔진(v11 – v21)을 다시 돌리는
테스트는 전부 skip이었다. 그런 테스트 25개와 그 테스트만 쓰던 도우미(`PRE_V16`, `v11_run`, `v14_run`, `v14b_run`,
`v14c_run`, `v15_rep_session`, `rotation_session`, `HARNESS_V14*` 등)를 지웠다. 3,012줄 → 1,994줄. 통과 수는 86으로 같다.
남긴 것: `test_leaderboard_end_tokens_and_ranking`(skip 전에 단언이 돈다), v33 · v33ab 런을 읽는 테스트 둘(자료가
있으면 돈다). `test_e52.py`에는 지울 테스트가 없다.

### C3 조사

전제(직접 확인): 옛 판(v33 · v36 · v37) 방은 만들 수 없고, 끝난 옛 방은 아레나 페이지로 다시 열 수 없다. 방 서버는 늘
`joint: True`, `solver: None`, `reveal: None`을 보내고 `votes` · `spectate`를 보내지 않으며 `/watched` 경로가 없다.

지운 것(`arena.js` 4,443 → 4,179줄, `arena.html`의 `#spectate` 블록 25줄):

- LLM solver 관전 화면 전체(`renderSpectate` · `specTick` 등 87줄)와 `renderRun` · `tick` · 언어 전환의 호출
- solver 추첨(`maybeLottery`, `playLottery`)과 `holdDraw`의 `web5_lot_` 확인
- solver 한 명이 푸는 SOLVE 화면(`buildSolveScreen`의 마지막 갈래 76줄), 그 결과 표(`resultsHTML`의 두 갈래 13줄),
  `revealHTML`, 결과 메모의 비-joint 갈래, `liveLine`의 solver 갈래
- `cardName`(재료 거래판 변경 `1896ebcc`가 남긴 고아)

남긴 것(작고 다른 코드에 섞여 있어 이번에는 두었다. 지워도 동작은 같다):

- `arena.js`: `repTag`, `voteOf`(늘 `null`), `FF_V33`, `STEPS`의 solver 단계, `renderPhase` · 기록 카드 · `renderBetween` ·
  `settleHTML`의 solver 줄, `statusHTML`의 못 닿는 13줄, 달고나(`placeDalgona`, `DALGONA_SVG`; 결과 카드가 그림은 씀)
- `arena.html`의 `#dalgona`, `tutorial.js`의 solver 문단 약 14줄
- `web/shared/arena.css`의 `.spec-*` 규칙 약 35줄: 이 파일을 고치면 HTML 8개의 `?v=`를 올려야 한다
- `engine.py`: 지울 코드 없음(`solver` · `reveal` 자리표시 키는 페이지가 읽는다)

`monitor.js` · `compare.py`: 지울 것이 거의 없다. 모니터가 보여 주는 런(134개)의 이벤트 30종을 세어 보면, `monitor.js`가
이름으로 다루는데 그 런들에 없는 이벤트는 `exchange` · `exit_refill` · `open_chat` 셋뿐이다.

### 열린 질문에 더할 것

- 옛 1:1 대화 형식(`chat_turn` · `chat_end` · `talk_intent` · `talk_schedule` · `ask_decision`)은 `web5_arena`의
  10-15 방 하나에만 나온다. 경계를 10-15보다 하루 뒤로 옮기면 `monitor.js`의 그 화면 코드도 지울 수 있다.
- 섞기 방의 최근 기록(`20261214_192005_QEM356` 등 11개 런)은 문제 패널에 "config.yaml has no game profiles"가 뜬다.
  정리 전에도 같았다(2,200건). 고칠지는 정하지 않았다.

### 하지 않은 것

C2 · D1 – D5. D1의 설계 기록과 위 열린 질문(키트의 자리, 여러 단계 SOLVE)의 답이 먼저다.
