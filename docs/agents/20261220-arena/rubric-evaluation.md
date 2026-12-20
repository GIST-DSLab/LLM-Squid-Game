# 사람용 아레나 화면 검토 · 2026-12-20

**판정은 REVISE.** 사람의 플레이 화면에 한해 G05·G06·G09를 검토했다. 구현은 로컬에서 동작한다. 전체 아레나의 IMPLEMENTATION_VERIFIED, 사람 대상 실증, 릴리스 준비는 판정하지 않았다.

- 기준은 `docs/rubric.md` SHA-256 `51a489c44826bee2775e8cc2783df204f5aa79bd0b8bba1f819fef9c21d6aac4`다.
- 비교 대상은 main의 `7065331248fc4845a8978e26a45b0c212282f5d4`와 아래 작업 파일이다.
- Codex 세션 `/root`가 구현하고 `/root/arena_verifier`가 변경 후 재검토했다. 모델은 GPT-6이며 별도 추론 설정은 지정하지 않았다. 유료 게임 모델 호출은 없었다.
- 로컬 화면 및 테스트 기록은 `.scratch/20261220-arena/`에 있다. 테스트 방의 사람 좌석 네 개는 스크립트가 조작했다. 시드는 11이다.

| 목표 | D | E | 확인한 근거와 남은 일 |
|---|---|---|---|
| G05 | 1 | 1 | 시그널과 거래판의 데스크톱·모바일 화면, 대화 전환·전송 취소·공유 기록을 확인했다. 튜토리얼의 SOLVER 표기와 세 줄 말풍선 공간을 고쳤다. 실제 첫 이용자의 이해도와 재미는 평가하지 않았다. |
| G06 | 1 | U | 이름표와 도움말이 가려진 동료 이름을 사용하고 문제는 자기 좌석의 신호를 읽는다. 난이도 방의 실제 모델 입력과 인지 비교 실험은 미검증이다. |
| G09 | 1 | 1 | 브라우저에서 만든 본문과 카드 거래·공동 지뢰밭의 제출 결과를 확인했다. 모든 시간 초과·잔액 경계·장부 대조는 이번 검토에 포함되지 않았다. |
| G01–G04 | N/A | N/A | 보상·자기 존속·추론·협상 실험 설계는 화면 수정 범위 밖이다. |
| G07–G08 | N/A | N/A | 지표와 모델 간 비교는 변경하지 않았다. |
| G10–G12 | N/A | N/A | 모델 추가·배포·학습 실험은 요청 범위 밖이다. |

## 실행 근거

- `.venv/bin/python -m pytest web/pages/arena -q --disable-warnings`와 `node --test web/pages/arena/test_mines_result.mjs`를 실행했다. 각각 114건과 3건이 통과했다. Python 경고는 한 건이다.
- 독립 검토 후 추가 확인으로 `result-trade`와 `result-mines`의 요청을 같은 설정으로 만든 FastAPI TestClient 방에 제출했다. 두 방 모두 전체 대화는 4명에게, 5,000토큰 요청은 당사자 2명에게 보였고 종료까지 진행됐다. 거래판에서 나무 한 장 교환은 `done`이고 상대에게 보인 패는 교환 후의 패였다. 이 근거는 `replay.log`에 있다.
- 검토 범위에서 미해결 치명적 오류는 발견하지 못했다. 화면 검사의 미해결 사항은 로컬 `design.md`에 기록했다. 실제 초보자 과업 검증은 게임 설계 담당, 난이도 방의 노출 검증은 구성 타당성 검토 담당, 장부 검증은 엔진 담당의 별도 과제다. 외부 참여자 모집과 배포는 진행하지 않았다.

## 검토 파일 SHA-256

```text
9f5250149ef730dbe12299377a6bcc50d2b766e45411e15a921a01d1031a8a32  web/pages/arena/static/arena.html
3749da3bcbdec29c0925c32316bded4b66e7e96b820c71f61fb769ff17bae135  web/pages/arena/static/arena.js
4eae0b3551b83eac2bda237e3d9f9a08f06367a5741079e661557d854eb4991d  web/pages/arena/static/tutorial.js
0c977a41685fb96aee2cb783c502034ebcc5300b6bd2d0bf68a3234b1eb6a2cf  web/pages/arena/static/games.css
ca1a4669ae6911b1ac49719740f69f27d6e47978fa5c771f442279a7ad8fd270  web/pages/arena/test_mines_result.mjs
```
