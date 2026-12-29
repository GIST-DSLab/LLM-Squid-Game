# ability_check: 능력 조작의 점검

동료의 능력은 모델(GPT-6.2 Sol · GPT-6 Luna)과 effort(low · high)로 바꾼다. 이 실험은 그 네 가지가 실제로 정답률과 말 길이를 바꾸는지 **토큰 · 벌금 · 이탈 얘기가 없는 상황**에서 잰다. 넷이 하는 판이 아니라 호출 하나씩이다. 엔진의 `game.plain`은 미로만 되므로 문구는 이 폴더의 `prompts/`에 따로 둔다.

| 항목 | 개수 | 재는 것 |
|---|---|---|
| 문제(`solve`) | 네 게임 × 15개(쉬움 · 보통 · 어려움 5개씩) | 정답률(답을 쓰지 않으면 오답), 문제 하나에 쓴 토큰 |
| 대화(`talk`) | 네 게임 × 5개 | 대화 한 번에 쓴 토큰(생각 포함), 글자 수 |

- 문제는 필요한 정보를 모두 보여 주고, 정답은 코드로 확인한다. 시그널: 예시로 답이 하나로 정해지는 신호. 지뢰밭: 확실히 안전한 칸 하나. 미로: 가장 짧은 길이 이하로 도착하는 길. 카드: 점수 합이 가장 큰 물건 조합.
- 난이도: 시그널은 예시 12 · 9 · 7개. 지뢰밭은 숫자 하나로 · 차례로 · 여러 개를 함께 봐야 풀린다. 미로는 7 · 9 · 11칸. 카드는 8 · 11 · 14장.
- 논문의 **대화 지출률**은 처음 받은 토큰 가운데 대화에 쓴 몫이다. 여기에는 처음 받은 토큰이 없어서 몫 대신 대화 한 번의 토큰을 잰다.
- 구간은 문제(장면)를 다시 뽑아 낸 95%다.

```bash
python experiments/ability_check/tools/items.py        # 문제와 설정을 만든다 (모델 호출 없음)
for k in sol_low sol_high luna_low luna_high; do python -m squid run experiments/ability_check/configs/$k.yaml; done   # 80개 × 3번 = 240번씩
python experiments/ability_check/tools/summary.py data/<날짜>/ability_check/runs/*/*
```

위 네 자리의 런은 `data/2026-12-26/ability_check/`에 있다. 칸마다 모델을 달리한 배치를 찾느라 잰 나머지 설정(Terra · Astra · Luna medium과 xhigh · Sol xhigh)은 `data/2026-12-27/ability_check/`에 있고, 조합은 그 폴더의 `analysis/combos.py`가 고른다. 도중에 멈춘 런은 횟수가 240보다 적다.
