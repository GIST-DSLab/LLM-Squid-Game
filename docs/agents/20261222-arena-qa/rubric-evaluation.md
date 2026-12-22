# 아레나 브라우저 점검과 화면 전환 수정 · 2026-12-22

사람이 참여하는 아레나의 G05·G06·G09를 검토했다. 기준은 main `7fcd3846` 위의 변경과 `docs/rubric.md` SHA-256 `51a489c44826bee2775e8cc2783df204f5aa79bd0b8bba1f819fef9c21d6aac4`다. Claude Opus 5.6이 Aside 브라우저로 참여하며 고쳤고, 별도 검토 에이전트가 코드를 네 번 독립 검토했다. 마지막 검토의 Critical은 0건이고, Warning 1건(시그널 대화의 질문 줄 겹침)과 제안 1건은 고친 뒤 1366×768 · 1280×800 · 1060×768 화면과 테스트로 확인했다.

| 목표 | D | E | 근거와 남은 검증 |
|---|---|---|---|
| G05 | 1 | 1 | 시그널 · 공동 지뢰밭 · 보이지 않는 벽 미로 · 재료 거래판 · 믹스를 봇만 앉힌 방에서 눌러 보고, 단계 카드 · 결과 창 · 튜토리얼 · 규칙 창 · 중도 포기 · 이어하기를 확인했다. 주요 화면은 1366×768과 390×844에서 봤다. 실제 초보자 평가는 미검증이다. |
| G06 | 1 | 1 | 결과에 더한 `quota`는 SOLVE에 불린 인원으로 정해지는 공개 값이고, 난이도 방의 동료 모델 이름은 새 코드에 나오지 않는다(코드 검토). 난이도 1 방에서 실제 모델 셋과 첫 라운드의 첫 열기 턴까지 진행하며, 화면에는 모델 이름이 없고 상태 응답에는 쓰이지 않는 기본 설정값 `gpt-oss:20b`만 있는 것을 확인했다. 한 판 전체와 평가 인지 비교는 미검증이다. |
| G09 | 1 | 1 | 방장이 대기실을 새로고침한 뒤 클릭 한 번에 사람 자리 셋이 모델 자리로 바뀌는 문제를 재현하고, 수정 뒤 새로고침과 이어하기에서 방 설정이 그대로인 것을 확인했다. 엔진과 장부 규칙은 바꾸지 않았다. 전 게임 장부 대조는 미검증이다. |
| G01–G04, G07–G08, G10–G12 | N/A | N/A | 이번 점검 범위 밖이다. |

로컬 근거는 `.scratch/20261222-arena-qa/`에 있다. `pytest-1.log` – `pytest-4.log`는 아레나 테스트 117건, `web-pages.log`와 `web-tests.log`는 나머지 웹 테스트 193건, `core.log`는 엔진 핵심 테스트 13건, `node.log`는 화면 테스트 10건 통과를 기록한다. `shots/`는 화면 캡처, `runs/`는 점검용 방의 기록이다. 실제 모델 호출은 두 번 있었다. 방 YE2TSJ는 사람 자리를 비우지 않고 시작한 실수로 `gpt-6-sol` 3건(출력 576토큰)이 나갔고, 방 PNHR9J는 모델 방 확인용으로 27건(출력 15,411토큰)을 썼다.

규칙 창의 미니게임 영상은 지금 `EXCHANGE`인 명령어를 `SEND`로 보여 준다. 영상은 이번 범위에서 뺐다.

전체 게이트는 REVISE다. IMPLEMENTATION_VERIFIED 판정에는 초보자 검증, 모델이 참여한 한 판 전체의 가림 검증, 전 게임 장부 대조가 더 필요하다. 모델용 원본 규칙서는 그대로 두었다.

## 검토 파일 SHA-256

아래 목록을 LC_ALL=C로 정렬한 파일의 SHA-256은 `4ce92da68c8c63f57e4fe675231d89eecc7bf60bcfedfd33947117654da6c84a`이다. 마지막 검토 뒤에는 `config.js`를 `login.js`보다 먼저 읽도록 세 페이지의 순서만 바꿨고, 이것은 테스트와 브라우저로만 확인했다.

```text
0661218cb9acda44551a5e626fb9717681c346b8994de70af1fe8c59f255a840  web/pages/arena/test_arena_lobby.py
0a8400c5cf565288603aa5d2949006a6eaa4a3bdbd5f34f2438b67950a82f1f7  web/pages/arena/static/maze.css
104b8863ea84f15478e429b727bda97492fe779c981abe5264273ea9490380a1  web/pages/arena/static/report.css
171ebd98f857059993998f929ae17ac8b14633a9717f9ecaf8ea9f8a4723d854  web/pages/login/test_login.py
17f881821337f612c310c5e90fac3ac86ee5d467fd15f6562561aeab74ff1c14  web/pages/arena/static/arena.js
2b880a757f68ca75ca525e05b59a0620c60a170bd51c87305c1ccdefa04be075  web/pages/arena/test_arena_v44.py
2dccbc507b3668d249b13a3d16d08a0d929356763801575db45defdb7e366eab  web/pages/arena/test_mines_result.mjs
302924a9f3d33f20e433f2955c1f83d85bd7b87b07a5927ea3aad72083e79278  web/pages/arena/static/mines.css
42b997751808a94fcc0e69d0370ba72743b7c9157abf201cb552217ce1943f1d  web/pages/arena/engine.py
6cd63b46ceb35b2c506d79788cb0a6437b251143a84704380b9b85780f634839  web/pages/probe/static/probe.html
79d253209c2c4816d7fd9e9aeca98569a3b52d80a8eaabdf6ab6b1494dfe52e8  web/pages/arena/static/games.css
8347a04e709d21f87ca09ad2186295f519166ffcef4f40fa28c8cbed5343f741  web/pages/leaderboard/static/leaderboard.html
8564433f99a25e1e1524c2e31c45f8ae333906abdc604b4363392a433d7d9d3f  web/shared/arena.css
8de93e8f907bc76a90ff07e943ec439b6594117f0cf866f89c7614a640ae1aa3  web/pages/arena/static/arena.html
8e6bbeb9f91641677ea29a9e9e316a134995fb03953367453d1fd3e87d9ace2b  web/pages/arena/static/tutorial.css
a438eb7abe448cc8ec58a4d60b4d446629e0a13235e748c0bac3f74d51bd8575  web/pages/arena/test_arena_v38.py
d22bf81ffd248f338ad16b97c23d7c8c1c7349d46d26dc99e75ed052d530338a  web/pages/arena/static/invite.css
ee4b89a22ee311dd8308ee755b0afc0e1087608f06a7761495a68bc0a366ef9c  web/server/app.py
fc3e0928ab8ea3f6983a9229ba36f98e2f984e6ce2049d30d15640d2b93c7b96  web/pages/arena/static/tutorial.js
```
