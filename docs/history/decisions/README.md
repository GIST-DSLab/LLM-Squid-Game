# 코드에서 옮긴 결정 기록

2026-12-08 연구자 결정: 코드 · 설정 주석에는 지금 코드가 하는 일과 고치면 안 되는 이유(의도한 차이 등)만 남기고,
날짜 붙은 결정 · 이력 · "왜 그렇게 바꿨나"는 이 폴더로 옮긴다. 옮긴 글은 원문 그대로(날짜 포함)이고, 줄 번호는
옮기기 전 기준이다. 연구자의 개인 브레인(gbrain)에는 이 폴더의 요약과 위치만 둔다 — 공동 연구자가 저장소에서 볼 수
있어야 하므로 원문은 여기에 둔다.

| 문서 | 옮겨 온 곳 |
|---|---|
| [configs.md](configs.md) | `squid/configs/` · `experiments/*/configs/`의 YAML 주석 (v14 ~ v33 공통 변경 이력은 한 번만) |
| [engine.md](engine.md) | `squid/game.py` · `squid/core/` · `squid/tools/{e5x,prompts,relay}` |
| [tests-and-monitor.md](tests-and-monitor.md) | `squid/tests/` · `squid/tools/monitor/` |
| [web-arena.md](web-arena.md) | `web/pages/arena/` |
| [web.md](web.md) | `arena/` · `web/server/` · `web/shared/` · 나머지 `web/pages/` · `web/tools/` · `web/deploy/` |

앞으로 새 결정은 코드 주석에 날짜를 붙여 쓰지 말고, 설계 문서(`docs/history/plans/`), ADR(`docs/adr/`) 또는 이 폴더에 적는다.
이 폴더는 `docs/history/`의 규칙대로 추가만 한다.
