# 5.2 — EXIT는 그 틱이 끝날 때 효력이 생긴다 (2026-12-17, 연구자 결정)

웹 아레나에서 에이전트가 TALK BEFORE SOLVE 도중에 EXIT: YES를 썼는데, 좌석과 채팅방에는 그 TALK가 끝날 때까지 남아 있는
것처럼 보였다. 엔진은 EXIT를 쓴 에이전트를 다음 틱부터 부르지 않았지만, '이탈'로 확정하는 일(좌석 상태 `exited`, 이탈
보너스 지급)은 TALK가 끝날 때 했기 때문이다. 연구자는 화면만이 아니라 엔진 규칙을 바꾸기로 했다: 중간에 나가면 다음
대화 틱에는 이미 나가 있어야 한다.

## 바뀐 규칙

- EXIT: YES는 **그 답을 쓴 틱이 끝날 때**, 그 틱의 GIVE가 처리된 뒤 효력이 생긴다. 그때 좌석이 `exited`가 되고 이탈
  보너스가 지급된다(`Game._rooms`가 틱마다 `Game._leave`를 부름). TALK 끝의 `_leave`는 이미 처리된 이탈을 건너뛴다.
- 같은 틱의 GIVE(나가는 에이전트가 쓴 것, 그에게 보낸 것)는 전처럼 처리된다. 다음 틱부터는 그에게 GIVE · SEND할 수 없다.
- 다른 에이전트의 TALK 머리에 `Exited in this TALK: <agent>.`가 붙는다(전에는 `EXIT: YES written in this TALK (leaving
  when this TALK ends): ...`).
- 새 이벤트 `exit`(round, phase, tick, agent, bonus, balances). `web/server/humans.py` `seat_ends`는 이 이벤트로 이탈 처리
  시점을 읽고, 이벤트가 없는 옛 기록은 전처럼 `talk_end`로 읽는다.

토큰으로 보면 거의 같다. 나가는 에이전트는 전에도 다음 틱부터 불리지 않았고 GIVE를 받을 수 없었다. 달라진 것은 상태가
확정되는 시점(좌석 · 토큰 공지 · 사람 방의 멈춤 판단)과 모델이 읽는 문구다.

## 문구

- 규칙서: `EXIT: YES stops further calls to that agent in that TALK. At TALK end, before SOLVE, the agent receives ...`
  → `EXIT: YES takes effect when that turn ends, after that turn's GIVEs: the agent is called no more, receives ...`
- 명령 안내(`rules.exit_effect`): `On EXIT, at the end of this TALK before SOLVE, you receive ...` → `On EXIT, when this
  turn ends, you receive ...`
- 스냅샷 `squid/prompts/{en,ko}/e52_v38.md` … `e52_v44.md`는 12-14 결정(토큰 순서 숨김)처럼 새 번호 없이 그 자리에 다시
  렌더했다. 옛 문장은 Git 기록에 있다. `ko/e52_tr.yaml`에는 새 문장을 더하고, 저장된 옛 방을 한국어로 다시 볼 수 있게
  옛 문장도 남겼다.
- 웹 화면의 EXIT 안내(`arena.html`, `arena.js`)도 "이 턴이 끝날 때"로 바꿨다.

## 남긴 것

- 게임 기록 화면의 라운드 흐름 그림(`web/pages/monitor/viewer/monitor.js` `RF_STEPS`)은 "SOLVE 전 TALK가 끝날 때"라고
  말한다. 그 화면은 대부분 옛 런을 보여 주므로 바꾸지 않았다.
- 이 변경 전후의 런은 이탈 시점의 기록 방식이 다르다(`exit` 이벤트 유무).
