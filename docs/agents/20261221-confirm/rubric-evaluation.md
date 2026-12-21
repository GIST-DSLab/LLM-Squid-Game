# 라운드 결과 확인 · 2026-12-21

main `8ebc915c`에서 사람이 참여하는 방의 G05·G06·G09·G11을 검토했다. `docs/rubric.md` SHA-256은 `51a489c44826bee2775e8cc2783df204f5aa79bd0b8bba1f819fef9c21d6aac4`다. Codex GPT-6의 `/root`가 구현하고 `/root/arena_verifier`가 최종 파일을 독립 검토했다. 유료 모델을 호출하지 않았다.

| 목표 | D | E | 근거 및 한계 |
|---|---|---|---|
| G05 | 1 | 1 | 데스크톱과 모바일에서 새로고침 뒤에도 결과 확인이 남고, Esc와 창 밖 클릭은 확인으로 집계되지 않는다. 초보자 평가는 미검증이다. |
| G06 | 1 | U | 정산 화면은 참여 좌석별 결과를 돌려준다. 실제 모델 방의 가림은 미검증이다. |
| G09 | 1 | 1 | 성공과 실패, 마지막 라운드, 전원 확인, 잘못된 라운드 번호와 토큰, 접속이 끊긴 경우의 대기 한도를 검사했다. 전 게임 장부 대조는 미검증이다. |
| G11 | 1 | 1 | 구형 클라이언트는 확인 대기 대상에서 빠진다. 재배포 전 방·평가가 비었는지 점검하고 배포 뒤 웹 파일과 VM 이미지를 확인한다. 전체 운영 실증은 미검증이다. |
| 나머지 목표 | N/A | N/A | 이번 수정의 범위 밖이다. |

로컬 근거는 `.scratch/20261221-confirm/`의 `before.log`, `node.log`, `confirm.log`, `held-*.png`, `final.log`다. 독립 검토에서 새 치명적 결함을 발견하지 못했다. 마지막 실행에서 Python 297건과 Node 4건이 통과했다. 1366px와 390px 브라우저에서 테스트 서버로 두 판의 결과를 확인한 뒤 세션 종료까지 검증했다.

확인을 지원하는 참가자가 모두 확인하거나 120초가 지나면 세션을 진행한다. 다음 문제의 제한 시간과 토큰 사용은 이 대기 중 시작되지 않는다. 전체 게이트는 REVISE다. 게임 설계 담당의 초보자 검증과 운영 담당의 실서비스 실증 등 전체 프로젝트의 완료 판정에 필요한 근거는 별도로 남아 있다.

## 검토 파일 SHA-256

```text
d7d9ccdaef8c927322c7d7677258ed9a4d0ef40b74bb406f8d2e99acf7ec824e  squid/game.py
fb86fac55f86f8d62d1505043bf5bc9a5bcaeffd70806071b53dc6f8963f97fc  web/pages/arena/__init__.py
33ffa9fe88ff00e3c0970ef23da0b96a5b1b737f61c6452efd7639f4f3694668  web/pages/arena/engine.py
b8cd96297134b6d794a75fc4cf80b2bf0af210d0eb0e21d5225af7dd48e0e7ce  web/pages/arena/static/arena.html
5d275731def64c8022679177fb707a08f6cdc263aa38a3322b235d52bfb684fd  web/pages/arena/static/arena.js
9cae33b3e2a8d49228d2287737de92e3fc064171a4041bf68a4f83b5f6f2ed19  web/pages/arena/static/games.css
0264eead0c05b1bdf2a7e7043f31dbf6c1fa19482e9fdc994348104ff93cd219  web/pages/arena/static/maze.css
b22cb8411b48d25047d53650f42766f861af4cdcac302ffea1b7e17ab2128e99  web/pages/arena/static/mines.css
3fe424f24124233bdd0b923af6df01cd1cf210806dfcc0801e561c6598624539  web/pages/arena/static/tutorial.js
8b1252ae106527e8e501cfd7324a9d1665e92c828a4c5ea8b950736f17fb0f8f  web/pages/arena/test_arena_guide.py
cb16dc156809a33b827d3ba3aac1603b77596b066efe546bcfa1ae7c7335fdf6  web/pages/arena/test_arena_v38.py
873fb6a35830bf46efa08661f108ebafed99dd906fd8a1f6496a5e115df807c1  web/pages/arena/test_arena_v39.py
93e15b6feea887c89d302965f395a3c4c9a983af4ad578b95d7c62f3e08e5d4b  web/pages/arena/test_arena_v40.py
75ec657703881b0739792304ef15112a49ee0dc3feb849e7addbf19f979cc321  web/pages/arena/test_arena_v44.py
b123bb4b5f670a8474d03d23be7365d16c21719704b64d2a962c1caa5f5f9b53  web/pages/arena/test_mines_result.mjs
```
