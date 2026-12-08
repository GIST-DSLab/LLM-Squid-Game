# experiments/maze_coop/

v39 미로가 협력을 요구하는 과제인지 본다(2026-12-08 연구자). 토큰 경제를 뗀 미로(`game.plain: true`)를 네 명(`plain4`)과
세 명(`plain3`)이 같은 시드, 곧 같은 미로로 풀고, 인원이 줄 때 도달률이 얼마나 떨어지는지 잰다. 모듈이 없는 `mode: game`
실험이라 엔진 코드는 이 폴더에 없다.

## 엔진 쪽 손잡이 (`squid/`)

| 설정 | 하는 일 |
|---|---|
| `game.plain: true` | 토큰 · 차감 · SOLVE 환급 · 벽 비용 · 끝 할당 · EXIT · GIVE · ASK를 모두 뗀다. 규칙서는 `maze.plain_rulebook`, 스냅샷은 `squid/prompts/{en,ko}/e52_v39plain.md`. 미로 · 변형 · TALK(TO · LEAVE · DONE · SHARE)는 v39와 같다. 생성 토큰은 로그(`call.used`)에만 남고 보이지 않으며, 자리마다 10^12를 들고 있어 0이 되지 않는다. 미로만 되고 `bump_cost: 0`이어야 한다 |
| 셀의 `players: 2 \| 3 \| 4` | 참가 인원. 시드로 자리를 뽑고 나머지는 처음부터 `absent`(프롬프트에 이름이 나오지 않고, R1에도 없음). 4 미만은 `plain`에서만 |

미로는 `"<seed>:<round>"`로 만들어서 인원과 상관없이 같은 시드면 같은 미로다. 그래서 `plain4`와 `plain3`를 (시드, 라운드)마다
짝지어 비교할 수 있다. 빠진 자리의 출발 칸은 쓰이지 않는다.

## 돌리기와 읽기

```bash
python -m squid run experiments/maze_coop/configs/maze_coop_sol.yaml          # 두 셀 × 10 시드 × 8 라운드
python experiments/maze_coop/tools/metrics.py result/<날짜>/maze_coop/runs/<run> --out report.md
```

`tools/metrics.py`가 내는 것:

- 셀별: 라운드 수, 도달률(이동 턴이 끝났을 때 누군가 도착 칸에 있던 라운드의 비율), 도달한 라운드의 이동 턴, 에이전트·이동 턴당
  벽 부딪힘, 라운드당 SHARE 줄 · 대화 메시지 · 생성 토큰.
- 변형별(classic · corner_goal · huddle · small_open · big · corridor) 셀마다 도달률.
- 짝 비교: 두 셀이 모두 푼 (시드, 라운드) 미로에서 도달률 차이(`plain4 − plain3`)와 시드를 다시 뽑는 부트스트랩 95% 구간.

## 지울 때

`rm -rf experiments/maze_coop`. 엔진의 `plain` · `players`는 남는다(`squid/configs/e52v39plain_public_sol4.yaml`).
