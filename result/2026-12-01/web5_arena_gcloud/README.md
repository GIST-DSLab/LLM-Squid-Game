# 웹 아레나 VM의 끝난 판 (2026-12-01 백업)

Google Cloud VM(`web/deploy/vm/`)의 `/opt/arena/data/runs`에서 받은 판 가운데 `../../2026-11-23/web5_arena_gcloud/`
(11-23 백업)에 없는 것만 둔다. 앞 백업에 있던 판 8개는 VM의 것과 바이트가 같았다.
웹의 게임 기록 페이지는 이 실험 이름(`web5_arena_gcloud`)을 보여 준다(`web/pages/monitor/router.py`의 `WEB_EXPERIMENTS`).

| 판 | 게임 | 자리 (사람 이름 · 나머지 셋) | 라운드 |
|---|---|---|---|
| `20261124_051237_TW8HCT` | v33 | player · gpt-6-astra ×3 | 8/8 |
| `20261126_102724_GWMAL5` | v33 | player · gpt-oss:120b ×3 | 8/8 |
| `20261127_005438_PFB9JB` | v38 지뢰밭 | deploy-check · 봇 ×3 (배포 확인용 1라운드 방) | 1 |
| `20261127_015347_ULWED2` | v33 | player · 봇 ×3 | 8/8 |
| `20261127_015832_57PRNG` | v38 지뢰밭 | player · gpt-oss:120b ×3 | 8/8 |
| `20261127_020052_SEV3XJ` | v38 지뢰밭 | player · 봇 ×3 | 8/8 |
| `20261128_101100_HVGFZ2` | v39 미로 | player · 봇 ×3 | 4 (방 설정 4라운드) |
| `20261128_125923_V2TKTG` | v41 재료 거래 | player · 봇 ×3 | 8/8 |

- 모두 `results.jsonl`이 있는 끝난 판이다. 실험 run dir와 같은 꼴(`config.yaml` · `events.jsonl` · `results.jsonl` · `meta.json`).
- 시각은 VM의 UTC다(로컬 방 `web5_arena`는 KST).
- 받은 날 진행 중이던 방 `20261130_080358_VAMBLC`(v38, 사람 + opus · astra · sol, 3라운드 방; 사람이 11-30 11:12 UTC 뒤로
  답하지 않아 대화 틱마다 한 시간 제한을 채우며 진행)는 끝나지 않은 판이라 여기 두지 않았다.
