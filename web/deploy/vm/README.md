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

같은 날: 로비 첫 화면의 두 카드 위에 서버에서 진행 중인 판(아레나 방 · 등록 모델 평가 판)이 늘 뜨고, 누구나 게임 기록 뷰어로
실시간 관전한다. 사람이 있는 방도 진행 중에 1:1 대화까지 보인다(같은 방 사람이 엿볼 수 있음을 받아들임). `WEB5_ADMINS`
(GitHub 숫자 id, 쉼표로 구분)에 든 계정으로 로그인하면 아레나 방을 안에 사람이 있어도 강제로 끝낼 수 있다.

```bash
claude setup-token                                    # 이 컴퓨터에서, 자리에 쓸 Claude 계정으로 (1년짜리 토큰을 출력)
CLAUDE_SETUP_TOKEN=<출력값> PROJECT=<ID> bash web/deploy/vm/deploy.sh seats   # 토큰 + 연구자 코드를 Secret Manager로 (코드를 한 번 출력)
PROJECT=<ID> bash web/deploy/vm/deploy.sh deploy     # 새 이미지(node + claude-code 2.1.303 + codex 0.162.1 + relay)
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

```bash
P=llm-squid-arena
pbpaste | PROJECT=$P bash web/deploy/vm/deploy.sh secret arena-github-client-secret   # 앱의 client secret을 복사해 둔 채로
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

## 데이터

```bash
gcloud storage rsync -r gs://<ID>-arena-runs/runs result/<KST 날짜>/web5_arena_gcloud/runs   # 끝난 판
PROJECT=<ID> bash web/deploy/vm/deploy.sh ssh   # VM 안: /opt/arena/data/arena.db, /opt/arena/data/runs/
```

## 비용 (대략, 확인 필요)

`e2-medium` 상시 + 디스크 30 GB + 고정 IP + 스냅숏 + 버킷: 월 $35~45(`e2-small`이면 $15 안팎 적음). 사양은
`MACHINE=<형식> PROJECT=<ID> bash web/deploy/vm/deploy.sh resize`로 바꾼다.
