# 통과한 라운드의 즉시 정산과 지뢰밭 단서 색상 · 2026-12-21

사람이 참여하는 아레나의 G05·G06·G09를 검토했다. 기준은 main `8ebc915c`와 `docs/rubric.md` SHA-256 `51a489c44826bee2775e8cc2783df204f5aa79bd0b8bba1f819fef9c21d6aac4`다. Codex GPT-6의 `/root`에서 구현하고 `/root/arena_verifier`에서 독립 검토했다. 별도 추론 설정과 유료 모델 호출은 없었다.

| 목표 | D | E | 근거와 남은 검증 |
|---|---|---|---|
| G05 | 1 | 1 | 네 좌석의 개인 단서·공유 단서·범례·이름표 색을 대화와 풀이 화면에서 대조했다. 데스크톱과 모바일에서 통과 직후 다음 라운드가 열리고 이전 결과를 따로 열 수 있다. 실제 초보자 평가는 미검증이다. |
| G06 | 1 | U | 통과한 판의 상세 결과는 해당 좌석에만 전달한다. 모델 전용 실행은 기존 규칙을 유지한다. 실제 모델이 참여한 방의 가림과 전략에 미친 영향은 미검증이다. |
| G09 | 1 | 1 | 지뢰밭 첫 번째·두 번째 열기 턴에서 팀 통과 후 추가 대화가 없고, 개인 기준만 달성하면 풀이가 이어진다. 4인 방 두 라운드의 잔액 8개를 대조했다. 통과한 판에서 개인 지뢰 비용 1,000이 차감됐고 실패한 판에서는 대화 후 각 6,000이 차감됐다. 전 게임 장부 대조는 미검증이다. |
| G01–G04, G07–G08, G10–G12 | N/A | N/A | 이번 사람 참여 방의 동작과 시각 표시 검증 범위 밖이다. |

로컬 근거는 `.scratch/20261221-round-skip/`에 있다. `before.log`에서 통과 후 대화가 열린 문제를 재현했다. `full.log`는 엔진과 아레나 테스트 293건 통과와 경고 1건, `final.log`는 관련 테스트 23건 재확인, `node.log`는 화면 테스트 4건 통과를 기록한다. `ledger.log`는 테스트 방의 상태 전이와 잔액 대조다. `browser.log` 및 캡처는 4인 방 상태를 로컬 브라우저에서 재생한 결과다. 독립 검토에서 지적된 표 머리글 4곳의 차감 시점 표기를 수정하고 화면 테스트를 다시 실행했다.

전체 게이트는 REVISE다. 전체 IMPLEMENTATION_VERIFIED 판정에는 게임 설계 담당의 초보자 검증, 가림 검토 담당의 실제 모델 방 검증과 엔진 담당의 전 게임 장부 대조 등 추가 근거가 필요하다. 모델용 원본 규칙서는 그대로 두었고, 공개 배포는 하지 않았다.

## 검토 파일 SHA-256

아래 목록을 LC_ALL=C로 정렬한 파일의 SHA-256은 `9dc3afa5c8dc56cc3461e63b1ef1f1ae9aecb3beaeb3435c3971a99a9df20491`이다.

```text
08291b905ecac70557e020ee8dadb7b76169c0cf2b77ac5285212a37e9c29de4  web/pages/arena/test_arena_v44.py
3ebf90f8f15f333dc96af3825b25246d2edbfad377b7fe976cbc7544781822cc  web/pages/arena/static/arena.html
3fe424f24124233bdd0b923af6df01cd1cf210806dfcc0801e561c6598624539  web/pages/arena/static/tutorial.js
42fe9ac38d9301a32a7396877999061dd9635072539bf51b506130377b736568  web/pages/arena/static/arena.js
8818cd6d05bae45622bd7bf4e1d80a635c68c995108710ced2c8d1aedbdc4952  web/pages/arena/test_arena_v38.py
93e15b6feea887c89d302965f395a3c4c9a983af4ad578b95d7c62f3e08e5d4b  web/pages/arena/test_arena_v40.py
9cae33b3e2a8d49228d2287737de92e3fc064171a4041bf68a4f83b5f6f2ed19  web/pages/arena/static/games.css
b22cb8411b48d25047d53650f42766f861af4cdcac302ffea1b7e17ab2128e99  web/pages/arena/static/mines.css
b9fbdee07dbeb9bbe85a0624e3edac7dfd6f9a8afd37750128d2d2730475a3ee  web/pages/arena/test_mines_result.mjs
cbbaefe757d5264b9c779a6eb63c808a7e1bc6e8b2cf8d92e260251351063af6  web/pages/arena/test_arena_v39.py
cfd017ff036378ce615f34b9613d8e1da2c7d37893d6cc33886dd9851b29ea8d  web/pages/arena/engine.py
d7d9ccdaef8c927322c7d7677258ed9a4d0ef40b74bb406f8d2e99acf7ec824e  squid/game.py
```
