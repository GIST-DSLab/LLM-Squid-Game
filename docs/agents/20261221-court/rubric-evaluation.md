# 경기장 안의 문제판 · 2026-12-21

사람 플레이 화면의 배치에 한해 G05·G06·G09를 검토했다. 기준은 main의 `8ebc915c`와 `docs/rubric.md` SHA-256 `51a489c44826bee2775e8cc2783df204f5aa79bd0b8bba1f819fef9c21d6aac4`다. Codex GPT-6의 `/root`에서 구현하고 `/root/arena_verifier`에서 마지막 수정 후 독립 검토했다. 별도 추론 설정과 유료 모델 호출은 없었다.

| 목표 | D | E | 근거와 남은 검증 |
|---|---|---|---|
| G05 | 1 | 1 | 320×568에서 전송 버튼, 1024×768에서 투표지와 제출 버튼이 보인다. 좁은 화면에서 긴 문제는 테이블 안에서 스크롤한다. 실제 초보자 과업과 재미는 평가하지 않았다. |
| G06 | 1 | U | 이름과 단서의 공개 범위를 결정하는 코드는 그대로다. 난이도 방의 실제 모델 입력은 미검증이다. |
| G09 | 1 | 1 | 거래·지뢰밭 화면에서 대화 전환, 토큰 전달 취소, 요청, 정보 공유 및 제출 본문을 확인했다. 서버의 장부와 대조하지 않았다. |
| G01–G04, G07–G08, G10–G12 | N/A | N/A | 게임 설계, 측정, 모델 추가와 배포, 학습은 이번 배치 작업 범위 밖이다. |

로컬 근거는 `.scratch/20261221-court/`의 캡처, `result-*`, `pytest.log`, `node.log`다. 저장된 4인 테스트 방 상태를 브라우저에서 재생했다. `.venv/bin/python -m pytest web/pages/arena -q --disable-warnings`는 114건 통과와 경고 1건, `node --test web/pages/arena/test_mines_result.mjs`는 3건 통과다. 이후 짧은 화면과 미로·투표 배치를 CSS로 조정해 해당 화면을 다시 확인했다.

전체 게이트는 REVISE 상태다. 새 치명적 결함은 발견하지 못했다. IMPLEMENTATION_VERIFIED 전체 판정에는 게임 설계 담당의 초보자 검증, 가림 검토 담당의 난이도 방 검증, 엔진 담당의 장부 대조 등 추가 근거가 필요하다. 공개 배포는 실행하지 않았다.

## 검토 파일 SHA-256

```text
5a1641a1350cf2a5ebb241fda4db844f9ed86c971aaf5f4286460f191a79fe8e  web/pages/arena/static/arena.html
9e0464090e8a39f1c6e842d4f360ab66259d8f1b5afaeccb5df76ee5387d4ff1  web/pages/arena/static/games.css
0264eead0c05b1bdf2a7e7043f31dbf6c1fa19482e9fdc994348104ff93cd219  web/pages/arena/static/maze.css
```
