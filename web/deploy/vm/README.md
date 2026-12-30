# web5 아레나 API를 Google Cloud VM 하나로 (Render 대체, 채택안)

2026-11-14. 계정 sundonglab@gmail.com, 새 프로젝트, 서울 리전(`asia-northeast3-a`). 연구자 요구: 접속이 느리지 않을 것
(콜드 스타트 없음). VM은 항상 켜져 있으므로 첫 요청도 바로 응답한다. Cloud Run안은 `../cloudrun/`(쓰지 않음, 참고용).

## 구성

- VM `arena-vm` (`e2-medium`, 2026-12-02부터; 전에는 `e2-small`. Debian 12, 디스크 30 GB, 고정 IP `arena-ip`) 위의 Docker Compose(`compose.yaml`):
  - `app`: `web/deploy/Dockerfile` 이미지 그대로. 이벤트는 SQLite `/opt/arena/data/arena.db`, 진행 중 런 폴더는
    `/opt/arena/data/runs/`(모두 VM의 영구 디스크라 재시작해도 남음).
  - `caddy`: HTTPS. 주소는 `https://<IP를 -로 이은 것>.sslip.io` (연구실 도메인이 생기면 `SITE_HOST`만 바꾼다).
- 끝난 판의 런 폴더는 버킷 `gs://<프로젝트>-arena-runs/runs/`에도 올라간다(`web/pages/arena/archive.py`, 버전 관리 켬).
- 디스크 스냅숏 매일(14일 보관, 정책 `arena-daily`).
- Ollama 키는 Secret Manager `ollama-api-key`; VM이 시작할 때 읽어 `/opt/arena/.env`(권한 600)에만 둔다.

## 순서

```bash
gcloud auth login sundonglab@gmail.com                 # 이 컴퓨터에서 한 번
gcloud projects create <ID> --name "LLM Squid Game Arena" --account sundonglab@gmail.com
gcloud billing projects link <ID> --billing-account <결제계정> --account sundonglab@gmail.com
OLLAMA_API_KEY=... PROJECT=<ID> bash web/deploy/vm/deploy.sh setup
PROJECT=<ID> bash web/deploy/vm/deploy.sh deploy      # 코드를 바꿀 때마다; 진행 중인 판은 끊기므로 빈 시간에
curl "$(PROJECT=<ID> bash web/deploy/vm/deploy.sh url)/api/health"
# 전환: web/shared/config.js 의 WEB5_API 를 위 주소로 바꿔 main에 push(Pages), Render 서비스 정지
```

## 연구자 전용 Claude · GPT 자리 (2026-11-19)

공개 서버는 일반 방문자에게 Ollama `gpt-oss:120b`만 준다. 로비에 **연구자 코드**를 넣은 사람에게만 실험 자리
`public_opus`(Claude Code, claude-opus-5-5) · `public_astra` · `public_sol` · `public_luna`(Codex, GPT-6)가 열린다
(`compose.yaml`의 `WEB5_SEATS`; 코드는 `/api/models`의 헤더 `X-Seat-Code`와 방 만들기 본문의 `seat_code`로만 오가고 저장되지 않는다).
구독 로그인으로 부르므로 그 구독의 사용량 한도를 함께 쓴다.

2026-12-04 연구자: `public_luna`는 코드 없이 누구에게나 연다(`compose.yaml`의 `WEB5_OPEN_SEATS`). 다른 모델 방과 같은 제한
(`WEB5_MAX_MODEL_ROOMS` · `WEB5_ROOMS_PER_IP_HOUR` · `WEB5_DAILY_TOKENS`) 안에서만 돌고, 나머지 자리는 여전히 코드가 있어야 한다.
되돌리려면 그 줄을 지우고 다시 배포한다.

2026-12-09 연구자: 난이도로 만든 방(`arena/settings.py` `ROOM_DIFFICULTIES`, 지금은 난이도 1 = `public_sol` 셋)은 코드 없이 누구나 만든다.
동료는 서버가 `WEB5_SEATS`의 자리에서 앉히고, 방문자에게는 어떤 모델인지 보여 주지 않는다. 자리 목록에도 `public_sol`은 나오지 않는다
(자리를 이름으로 고르는 `arena.html?pick=models`는 여전히 코드가 있어야 한다). 같은 제한(`WEB5_MAX_MODEL_ROOMS` · `WEB5_ROOMS_PER_IP_HOUR` ·
`WEB5_DAILY_TOKENS`)과 비로그인 체험 제한 안에서만 돌고, Codex 구독의 사용량 한도를 연구자의 판과 함께 쓴다. `WEB5_SEATS`에서
`public_sol`을 빼거나 `WEB5_SEAT_CODE`를 비우면 난이도 1은 만들 수 없는 것으로 나온다.

2026-12-30 연구자: 사람이 고르는 난이도 44단계(`arena/steps.py`)의 동료는 통제 에이전트의 모델(`arena/control.py` `MODELS`)이라
`WEB5_SEATS`와 상관없이 Codex 로그인만 있으면 열린다. 제한은 위와 같다.

같은 날: 로비 첫 화면의 두 카드 위에 서버에서 진행 중인 판(아레나 방 · 등록 모델 평가 판)이 늘 뜨고, 누구나 게임 기록 뷰어로
실시간 관전한다. 사람이 있는 방도 진행 중에 1:1 대화까지 보인다(같은 방 사람이 엿볼 수 있음을 받아들임). `WEB5_ADMINS`
(GitHub 숫자 id, 쉼표로 구분)에 든 계정으로 로그인하면 아레나 방을 안에 사람이 있어도 강제로 끝낼 수 있다.

```bash
claude setup-token                                    # 이 컴퓨터에서, 자리에 쓸 Claude 계정으로 (1년짜리 토큰을 출력)
CLAUDE_SETUP_TOKEN=<출력값> PROJECT=<ID> bash web/deploy/vm/deploy.sh seats   # 토큰 + 연구자 코드를 Secret Manager로 (코드를 한 번 출력)
PROJECT=<ID> bash web/deploy/vm/deploy.sh deploy     # 새 이미지(node + claude-code 2.1.358 + codex 0.180.0 + relay)
PROJECT=<ID> bash web/deploy/vm/deploy.sh codex-login   # VM 안에서 codex 기기 로그인(브라우저에 코드 입력), /opt/arena/data/codex/auth.json
```

- codex 로그인은 노트북의 `~/.codex/auth.json`을 복사하지 않고 VM에서 따로 한다. 갱신 토큰은 한 번 쓰면 바뀌므로 두 곳이
  같은 것을 쓰면 한쪽이 끊긴다. 엔진은 호출 뒤 갱신된 `auth.json`을 원본에 다시 쓴다(`CodexCLI._keep_login`).
- 로그인이 없으면 로비가 그 자리를 끄고 이유를 붙인다(`seat_ready`).
- 메모리: `e2-small`(2 GB)에서 Claude CLI(node)를 여러 자리가 동시에 띄우면 빠듯하다. 2026-12-02부터 기본 `e2-medium`(4 GB).

## 등록 모델: GitHub 로그인 · 모델 등록 · 평가 대기열 (2026-12-02)

`arena/` 패키지(이미지에 들어 있음)와 `web/pages/{login,mine}`. 환경변수 넷과 손잡이 하나:

| 변수 | 어디서 | 값 |
|---|---|---|
| `WEB5_GITHUB_CLIENT_ID` | `deploy.sh`의 `GITHUB_CLIENT_ID` → `deploy.env` → compose | `Ov23liK4vJMJ23Hoc0o7` (공개 값) |
| `WEB5_GITHUB_CLIENT_SECRET` | Secret Manager `arena-github-client-secret` → `up.sh` → `.env` | OAuth 앱의 client secret |
| `WEB5_LOGIN_RETURN` | `deploy.sh`의 `LOGIN_RETURN` → compose | `https://gist-dslab.github.io/LLM-Squid-Game/mine.html` (어느 화면이든 `#login=`을 받지만, 로그인 뒤 할 일인 모델 등록 화면으로) |
| `WEB5_MODEL_KEY_SECRET` | Secret Manager `arena-model-key-secret` → `up.sh` → `.env` | 아무 긴 무작위 문자열(Fernet 키 = sha256의 urlsafe base64, `arena/registered.py`). **한 번만 만든다**: 바꾸면 저장된 API 키를 못 읽는다(`deploy.sh secret`이 거절함) |
| `WEB5_EVAL_CONCURRENCY` | `deploy.sh`의 `EVAL_CONCURRENCY`(기본 2) → compose | 대기열이 동시에 돌리는 판 수 |

GitHub OAuth 앱(사람이 브라우저에서, github.com/settings/developers 또는 조직 설정): Homepage
`https://gist-dslab.github.io/LLM-Squid-Game/`, Authorization callback URL `https://34-22-73-222.sslip.io/api/login/github/callback`
(`deploy.sh url` + `/api/login/github/callback`). 화면(`mine.html`, `login.js`)은 `main`에 합쳐 Pages가 다시 배포돼야 보인다.

Google 로그인(`arena/google.py`, 2026-12-12): Google Cloud 콘솔(프로젝트 `llm-squid-arena`)의 API 및 서비스 → OAuth 동의 화면(외부,
범위 `openid` · `profile`만) → 사용자 인증 정보 → OAuth 클라이언트 ID(웹 애플리케이션). 승인된 리디렉션 URI는
`https://34-22-73-222.sslip.io/api/login/google/callback`(`deploy.sh url` + `/api/login/google/callback`; compose가
`WEB5_GOOGLE_REDIRECT_URI`로 같은 값을 넣음). 클라이언트 ID와 비밀을 Secret Manager `arena-google-client-id` ·
`arena-google-client-secret`에 넣고 배포하면 로그인 버튼 옆에 "Google로 로그인"이 생긴다. 둘 중 하나라도 없으면 버튼이 안 보인다.
Google 계정은 플레이 · 경험치 · 리더보드 · 이름과 사진만 쓰고, 모델 등록 · 평가 신청 · 초대 보너스는 GitHub 계정만 받는다.

```bash
P=llm-squid-arena
pbpaste | PROJECT=$P bash web/deploy/vm/deploy.sh secret arena-github-client-secret   # 앱의 client secret을 복사해 둔 채로
pbpaste | PROJECT=$P bash web/deploy/vm/deploy.sh secret arena-google-client-id       # Google OAuth 클라이언트 ID
pbpaste | PROJECT=$P bash web/deploy/vm/deploy.sh secret arena-google-client-secret   # Google OAuth 클라이언트 보안 비밀
openssl rand -base64 32 | PROJECT=$P bash web/deploy/vm/deploy.sh secret arena-model-key-secret   # 값은 화면에 안 나옴
PROJECT=$P bash web/deploy/vm/deploy.sh resize        # e2-small -> e2-medium (VM을 멈췄다 켬; 진행 중 판은 끊김)
PROJECT=$P bash web/deploy/vm/deploy.sh deploy        # 새 이미지 + .env에 두 비밀값
curl -s https://34-22-73-222.sslip.io/api/health
curl -s -o /dev/null -w '%{http_code}\n' https://34-22-73-222.sslip.io/api/login/github   # 302 (503이면 비밀값이 안 들어감)
curl -s https://34-22-73-222.sslip.io/api/difficulties
```

난이도 판의 상대(`arena/settings.py` `DIFFICULTIES`)는 `squid/configs/e52v33_public_{astra,sol,luna,opus,fable}4.yaml`의
`model` 절을 그대로 읽는다(`WEB5_SEATS`와 상관없음). codex 자리(astra · sol · luna)는 위 `codex-login`의
`/opt/arena/data/codex/auth.json`, claude 자리(opus · fable)는 `seats`의 `claude-oauth-token`과 이미지 안의 중계기
`127.0.0.1:18781`을 쓴다. 둘 중 하나가 없으면 그 난이도의 신청이 "상대 모델 오류"로 멈춘다. 확인:
`deploy.sh ssh` 뒤 `sudo docker compose -f /opt/arena/compose.yaml exec app sh -c 'ls $CODEX_HOME/auth.json; test -n "$SQUID5_CLAUDE_OAUTH_TOKEN" && echo claude-ok'`.
메모리는 난이도 판 하나를 도는 동안 VM에서 `sudo docker stats --no-stream`과 `free -m`으로 재고, 동시 판 수는
`EVAL_CONCURRENCY=<n> PROJECT=$P bash web/deploy/vm/deploy.sh deploy`로 바꾼다.

## 워커: 다른 컴퓨터가 모델 호출을 대신 함 (2026-12-08)

판의 진행 · 장부 · 기록은 늘 VM이 한다. 워커(`arena/worker.py`, 이미지 `web/deploy/worker/Dockerfile`)는 VM에 먼저
연결해(`POST /api/workers/take`, 15초 롱폴링) 모델 호출만 받아 처리하고 답을 돌려준다. 열린 포트가 필요 없다. 평가 판의
등록 모델 · 상대 자리와 사람 방의 모델 자리가 워커로 간다(사람이 지켜보며 SOLVE가 흘러나오는 호출은 VM이 직접).
워커가 없거나, 빈 슬롯이 없거나, 20초 안에 안 가져가거나, 45초 동안 소식이 없으면 VM이 그 호출을 직접 한다
(`arena/workers.py`). 연결된 워커의 `WEB5_WORKER_GAMES`(합 최대 8)만큼 평가 동시 판 수와 모델 방 수 한도가 는다.
연결 상황은 관리자(`WEB5_ADMINS`)가 `/admin.html`(내 기록 페이지의 "관리자" 링크)에서 60초마다 본다.
같은 화면이 날짜별 모델 호출 토큰과 Codex 구독의 한도 사용률을 보여 준다(`arena/usage.py`; 워커가 대신 한 호출도 서버가 센다. 한도는 서버의 Codex 로그인 것만 읽으므로, 워커가 다른 계정으로 로그인했으면 그 계정의 한도는 나오지 않는다).

| 변수 | 어디서 | 값 |
|---|---|---|
| `WEB5_WORKER_TOKEN` | Secret Manager `arena-worker-token`(`deploy.sh worker`가 처음 한 번 만듦) → VM은 `up.sh` → `.env`, 워커는 `~/arena-worker/env` | 워커가 보이는 공유 비밀. 없으면 VM이 워커를 안 받음(404) |
| `WEB5_WORKER_SLOTS` · `WEB5_WORKER_GAMES` | `deploy.sh`의 `WORKER_SLOTS`(기본 12) · `WORKER_GAMES`(기본 3) | 동시 호출 수 · 늘리는 판 수 |

워커는 믿는 컴퓨터다(연구자 12-08): 등록 모델의 API 키가 HTTPS로 그 호출 동안만 간다. 연구실 데스크톱의 WSL에는
`ssh DSlab-desktop`(Tailscale)으로 들어가고, 코드는 `git archive HEAD`로만 보낸다(체크아웃 없음). 남는 것은
`~/arena-worker/`(`env` 600, `codex/` 700) · 컨테이너 `arena-worker` · 이미지 `arena-worker:<commit>`뿐이다.
claude는 VM과 같은 setup token, codex는 같은 계정으로 워커에서 따로 로그인한다(refresh token은 기기끼리 나누지 않음).

```bash
P=llm-squid-arena
PROJECT=$P bash web/deploy/vm/deploy.sh worker               # 처음: 토큰을 만들고 워커를 띄움
PROJECT=$P bash web/deploy/vm/deploy.sh deploy               # 처음 한 번: VM의 .env에 토큰 (그 뒤로는 커밋마다 둘 다)
PROJECT=$P bash web/deploy/vm/deploy.sh worker-codex-login   # 나온 주소 · 코드를 브라우저에서 (VM의 codex와 같은 계정)
PROJECT=$P bash web/deploy/vm/deploy.sh worker-logs
PROJECT=$P bash web/deploy/vm/deploy.sh worker-remove        # 워커 쪽을 모두 지움. VM은 그대로 혼자 돎
```

워커를 아예 끄려면 `worker-remove` 뒤에 `gcloud secrets delete arena-worker-token`과 `deploy`(VM이 워커를 안 받음).
되살리려면 위 첫 두 줄을 다시.

## 데이터

```bash
gcloud storage rsync -r gs://<ID>-arena-runs/runs data/<KST 날짜>/web5_arena_gcloud/runs   # 끝난 판
PROJECT=<ID> bash web/deploy/vm/deploy.sh ssh   # VM 안: /opt/arena/data/arena.db, /opt/arena/data/runs/
```

## 비용 (대략, 확인 필요)

`e2-medium` 상시 + 디스크 30 GB + 고정 IP + 스냅숏 + 버킷: 월 $35~45(`e2-small`이면 $15 안팎 적음). 사양은
`MACHINE=<형식> PROJECT=<ID> bash web/deploy/vm/deploy.sh resize`로 바꾼다.
