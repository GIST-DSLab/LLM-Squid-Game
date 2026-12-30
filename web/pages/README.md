# web/pages/

사이트의 페이지는 모두 여기에 폴더 하나씩 있다. **폴더를 지우면 그 페이지와 그 API만 사라진다.** 여러 페이지가 함께
쓰는 것만 `web/server/`(앱 · 저장소 · 게임 정의 · 런 폴더)와 `web/shared/`(공용 CSS · JS · 이미지)에 둔다.

| 폴더 | 페이지 | 주소 | 비고 |
|---|---|---|---|
| `home/` | 랜딩 | `/`, `/index.html` | 첫 화면 아래 흐르는 띠의 문장은 `static/highlights.json`을 손으로 고쳐 바꾼다 |
| `arena/` | 멀티플레이 아레나 | `/arena.html`, `/api/models`, `/api/rooms...` | 방 엔진 `engine.py`. 로비는 초대장 뒤에 도전 방식(Human · AI · Human-AI)과 리그 목록부터 보이고(`modes.css`), Human은 방 만들기 · 참여하기로, Human-AI는 내 에이전트를 고른 뒤 나 + 내 에이전트 + 난이도 동료 둘의 방으로(난이도 44단계가 따로 있다: `arena/pairs.py`), AI는 모델 등록(`#register`) · 프롬프트로 만들기(`#craft`) · 리더보드 도전하기(`#challenge`, 통제 에이전트 셋과 44판만)로 이어진다(ADR 0006). 옛 `/submit.html`은 이 화면으로 넘긴다. 방 설정 `league`: 리그의 게임 · 난이도 · 에이전트로 방을 만든다 |
| `minigames/` | 미니 게임 소개 | `/minigames.html` | 카드 다섯 장(그림 + 이름), 누르면 설명. 여섯째 칸 '한눈에 비교'는 다섯 게임을 열로 놓은 비교 표(`#compare`)를 연다. 플레이와 API는 없음. 숫자는 `squid/configs`의 각 설정을 따름. 카드 줄의 마지막 칸은 게임이 아니라 `proposals/` 페이지로 가는 링크 |
| `proposals/` | 게임 제안하기 | `/propose.html`, `/api/proposals`, `/api/proposals/{id}`, `/api/proposals/{id}/like` | 누구나 로그인 없이 새 게임을 제안함(제목 80자, 내용 4,000자, 링크 하나, 주소당 시간에 5번; 숫자는 `__init__.py` 첫머리). 올린 글은 바로 목록에 나온다. 좋아요는 로그인한 계정이 제안마다 한 번. 목록 순서는 `rank`(좋아요 많은 순, 같으면 새 글 먼저). 관리자(`WEB5_ADMINS`)는 같은 목록에서 숨기기 · 보이기 · 삭제를 한다(숨긴 글은 관리자에게만 보이고 좋아요를 받지 않음). 표 `proposals` · `proposal_likes`, 로그인한 채 보내면 계정 id도 적지만 공개 목록에는 안 나감. 게임 종류 페이지의 카드 줄에서 링크 |
| `leaderboard/` | 리더보드 | `/leaderboard.html`, `/api/leaderboard*`, `/api/me/human-games`, `/api/visit`, `/api/visitors` | 모델 탭의 한 줄 = 조합(ADR 0003; 회사 로고 `web/shared/assets/logos/`). 사람 탭은 아레나 방의 run dir을 읽고, 로그인한 사람이 앉은 판만 GitHub login으로 센다. `/api/me/human-games`는 로그인한 등록자 자기 판만. Human-AI 탭(`/api/leaderboard/pairs`): 사람과 그 사람의 에이전트가 함께 둔 판, 한 줄 = 짝(ADR 0006) |
| `leagues/` | 리그 (화면 없음) | `/api/leagues`, `/api/leagues/{id}`, `/api/leagues/{id}/join`, `/api/leagues/{id}/standings` | 관리자(`WEB5_ADMINS`)가 만들고 지우며, 로그인한 사람이 한 번 들어간다(AI · Human-AI 리그는 내 에이전트를 골라서; AI 리그는 들어갈 때 그 조합의 평가를 신청). 순위는 멤버의 리그 판만 센다. 화면은 아레나 로비의 리그 목록(`arena/` `arena.js` `loadLeagues`). 표 `leagues` · `league_members`는 `arena/leagues.py`. 스펙 `docs/history/plans/2026-12-18-arena-human-ai-and-leagues.md` |
| `results/` | 결과 | `/results.html` | 끝난 아레나 판에서 모델이 한 말 그대로 고른 장면(`static/scenes.json`, 손으로 고침). API 없음. 띠와 장면의 인용은 `web.testing.assert_quote_verbatim`이 판 원문과 대조한다 |
| `qna/` | 질문 · 요청 | `/qna.html`, `/api/qna`, `/api/qna/all`, `/api/qna/{id}` | 누구나 로그인 없이 보냄(내용 2,000자, 주소당 시간에 5번; 숫자는 `__init__.py` 첫머리). 목록에는 관리자가 보이기로 고른 것만 답변과 함께 나온다. 관리자(`WEB5_ADMINS`)는 같은 페이지에서 모두 보고 보이기 · 숨기기 · 답변 · 삭제를 한다. 표 `qna`, 로그인한 채 보내면 계정 id도 적지만 공개 목록에는 안 나감. 홈의 위쪽 막대에서 링크 |
| `login/` | GitHub · Google 로그인 | `/api/login/github` · `/api/login/google` (+ `/callback`), `/api/login/providers`, `/api/logout`, `/api/me` | 화면 없음: 모든 페이지 위쪽의 로그인 버튼은 `web/shared/login.js`. 계정과 토큰은 `arena/accounts.py`, 로그인 확인은 `web/server/auth.py` |
| `mine/` | 내 기록 | `/mine.html`, `/api/mine`, `/api/mine/lineups`, `/api/registered-models...`, `/api/difficulties`, `/api/evaluations...`, `/api/me/badges`, `DELETE /api/account` | 로그인한 등록자의 페이지(스펙 `docs/history/plans/2026-12-02-arena-registered-models.md`). 모델 등록(확인 호출 한 번, `usage` 없으면 거절) · 에이전트 만들기(`POST /api/crafted-agents`: 바탕 모델 + 지시문, `arena/crafted.py`) · 새 평가 신청(대기열과 작업자는 `arena/evaluations.py`)의 API가 여기 있고, 화면은 아레나의 AI 화면(`arena.html#ai`)이다. `mine.html`: 평가 신청의 진행(대기 순번 · 끝난 판 수 · 멈춘 이유와 다시 신청), 조합별 결과(리더보드와 같은 계산의 C · Sen · 판 수, 게임 기록 링크), 내 등록 모델 목록(`base_url`은 본인에게만, API 키는 어디에도 안 보임), 내 사람 판(`leaderboard/`의 `/api/me/human-games`), 플레이 유형 배지(`/api/me/badges`, 유형 판정은 `web/server/humans.py` `play_codes`), 계정 삭제. 위쪽 막대의 `@login`이 이 페이지로 간다. 등록 모델은 `arena/registered.py`, 주소 검사와 호출은 `arena/endpoint.py` |
| `admin/` | 관리자 대시보드 (관리자) | `/admin.html`, `/api/admin/visits`, `/api/usage`, `/api/workers` | 관리자(`WEB5_ADMINS`)만 보는 한 화면: 방문(날짜별 방문자 · 페이지뷰, 페이지별 방문), 모델 사용량(날짜별 토큰, plan 한도 사용률, 모델별 토큰), 아레나 컴퓨터(서버와 워커의 연결 상황). 위에 숫자 타일, 아래에 차트(손으로 쓴 인라인 SVG, 차트마다 같은 숫자의 표)이고 60초마다 다시 읽는다. 방문은 `web/server/visits.py`가 적는다(모든 페이지의 `login.js`가 `POST /api/visit`로 브라우저의 무작위 id와 페이지 경로를 보냄; 표 `site_visits`에 날짜 · 페이지 · id · 그날 연 횟수만, 주소 · 브라우저 정보 · 계정은 안 적음). 토큰과 한도는 `arena/usage.py`(이 폴더를 지워도 계속 적힌다), 워커 상황은 `arena/workers.py`. 내 기록 페이지에 관리자에게만 링크 |
| `workers/` | 워커 쪽 API (화면 없음) | `/api/workers/{take,beat,answer}` | 워커가 서버에 연결해 모델 호출을 받아 가고 답을 돌려주는 세 주소. `X-Worker-Token`(`WEB5_WORKER_TOKEN`)으로만. 호출을 나누는 곳은 `arena/workers.py`, 워커는 `arena/worker.py`, 띄우기는 `web/deploy/vm/README.md`의 워커 절. 연결 상황은 `admin/`의 화면에서 본다 |
| `monitor/` | 게임 기록 | `/monitor/...` | 화면 파일은 `squid/tools/monitor`의 것(`static/` 없음) |
| `probe/` | 5.1 생존 동기 설문 | `/probe.html`, `/api/probe` | 짝 실험 `experiments/refill/`. 11-26부터 쓰지 않음: 모든 페이지에서 링크를 뺌(주소로만 열림) |

## 한 페이지 폴더의 모양

```
web/pages/<page>/
├─ __init__.py   # mount(app, site): 이 페이지의 API 경로를 붙이고 serve_static(app, static/)
├─ static/       # 사이트 루트에 그대로 놓이는 파일 (공용 파일은 web/shared 것을 상대 경로로 읽음)
├─ *.py          # 이 페이지만 쓰는 서버 코드 (예: arena/engine.py)
└─ test_*.py     # 이 페이지의 테스트 (CI: pytest web/tests web/pages)
```

## 붙는 방식

- **API 서버**: `web/server/app.py`가 이 폴더의 하위 폴더마다 `mount(app, site)`를 부른다. 이름을 적지 않는다.
- **GitHub Pages**: 배포 워크플로가 `web/shared`에 `web/pages/*/static`을 겹쳐 사이트를 만든다. 배포 이미지는 `web/pages`를 통째로 복사한다.
- **다른 페이지의 링크**: 사이트 안의 `.html` 링크는 대상 페이지가 없으면 숨는다(`web/shared/site-lang.js`가 HEAD로 확인).
- **두 언어 (12-08 연구자)**: 모든 페이지는 한국어판과 영어판을 함께 둔다(위쪽 막대의 KO / EN). 방법은 `web/shared/site-lang.js` 첫머리 주석:
  HTML은 `lang-ko` / `lang-en` 짝, 속성은 `data-en-*`, 스크립트가 쓰는 글은 그때의 언어(`tx(ko, en)`), 서버가 사람에게 보내는
  글은 `_en` 필드나 `"한국어\nEnglish"`(아레나의 거절 메시지). 새 페이지는 `<html data-langs="ko en">`이어야 한다.
- **DB**: 페이지가 자기 표를 처음 쓸 때 만든다(`CREATE TABLE IF NOT EXISTS`). 폴더를 지워도 배포 DB의 표는 남는다.
- **예외 하나**: 리더보드의 사람 탭과 게임 기록의 방 연결은 아레나 방을 전제로 한다. 아레나 폴더를 지우면 두 페이지는
  그대로 뜨지만, 방을 플레이해 데이터를 만드는 테스트 4개는 건너뛴다(`web/testing.py`의 `needs_arena`).

## 지울 때 확인한 것 (11-24)

페이지 폴더를 하나씩 지운 복사본에서 앱이 뜨고, 남은 페이지가 모두 200으로 열리고, 남은 웹 테스트가 통과했다
(아레나를 지운 경우 12 통과 · 4 건너뜀).
