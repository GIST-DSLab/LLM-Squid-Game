# 웹 아레나 VM 디스크 백업 (2026-12-01)

VM의 `/opt/arena/data/runs/`(`web/deploy/vm/README.md`)에서 받은 것 가운데 끝나지 않은 방. 끝난 판은 `../web5_arena_gcloud/`에 있다.

| 위치 | 내용 |
|---|---|
| `runs/20261130_080358_VAMBLC/` | v38 지뢰밭, 사람 + claude-opus-5-5 · gpt-6-astra · gpt-6-sol, 방 설정 3라운드. 사람이 11-30 11:12 UTC 뒤로 답하지 않아 대화 틱마다 한 시간 제한을 채우며 진행하다가, 12-01 00:35 UTC 배포(b1ab1e16)로 앱이 다시 시작되며 3라운드 첫 틱에서 끊겼다(이벤트 217줄, 결과 없음) |

웹 게임 기록에는 이 실험이 나오지 않는다(`WEB_EXPERIMENTS` 밖).
