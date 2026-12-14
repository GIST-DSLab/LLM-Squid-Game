# experiments/minigame_smoke/

5.2의 미니 게임 다섯 개(v37 공동 할당량 · v38 지뢰밭 · v39 보이지 않는 미로 · v41 교환 · v42 비밀 임무)가 처음부터 끝까지
도는지 보는 연기 시험(2026-11-28 연구자). 각 설정은 `squid/configs/e52v{37,38,39,41,42}_public_sol4.yaml`과 같고
좌석만 Luna(`codex_cli` `gpt-6-luna`)로, 판 수(`reps`)와 라운드 수(`rounds`)를 1로 줄였다(`schedule`도 첫 프로필 하나만).
모듈이 없는 `mode: game` 설정뿐이라 이 폴더를 지워도 엔진·웹·테스트는 그대로 돈다.
2026-12-14부터 엔진이 v37을 돌리지 않아 `e52v37_luna4_1round.yaml`은 지금 엔진에서 읽히지 않는다(태그 `e52-v33-final`의 엔진으로만 돈다).
나머지 넷은 엔진에서 없어진 설정 키(`public_per_agent`, 미로의 `schedule` · `profiles`)를 뺐다.

```bash
experiments/minigame_smoke/run.sh                 # 다섯 개를 동시에, 로그는 data/<KST 날짜>/minigame_smoke/logs/
python -m squid run experiments/minigame_smoke/configs/e52v38_luna4_1round.yaml   # 하나만
```

런은 `data/<KST 날짜>/minigame_smoke/runs/<name>/`에 쌓인다.
