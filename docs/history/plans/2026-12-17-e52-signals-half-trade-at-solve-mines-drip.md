# 2026-12-17 시그널 절반 기준 · 재료 거래 카드 대화를 SOLVE 안으로 · 지뢰밭 단서 틱마다 공개

같은 날 연구자 요청으로 세 게임의 규칙을 바꿨다. 셋 다 설정 키로 켜고, 키가 없는 옛 설정의 문장 · 동작은 그대로다(재료
거래는 예외, 아래).

## 1. 시그널(v44): 통과 기준 = SOLVE에 남은 에이전트의 절반 이상

- 요청: "통과 기준은 과반수 이상 맞췄을 때로. 1명 있을 때에도, 2명일 때에도 통과 가능하게." 선택지 가운데 "절반 이상"과
  "SOLVE에 남은 에이전트"를 골랐다.
- 기준: SOLVE에서 부른 에이전트 수(TALK BEFORE SOLVE의 EXIT 뒤)의 절반, 올림. 1명 → 1, 2명 → 1, 3명 → 2, 4명 → 2.
  이전 `solve_quota: 2`는 혼자 남거나 둘 중 하나가 틀리면 통과할 수 없었다.
- 설정: `solve_half: true`(hints 전용, `solve_quota` 1과 함께). `e52v44_public_sol4` · `e52v43_*`의 signal_hints 블록에 켬.
- 문구: 규칙서는 "If at least half of the agents called at SOLVE (rounded up: one of one or two, two of three or four)
  answer their own task correctly, no one owes a charge that round." 숫자를 단어로 쓴 것은 번역 템플릿이 숫자를 `{n}`으로
  바꾸기 때문이다.
- 기록: 라운드 결과의 `hints.quota`가 그 라운드에 필요한 수, `hints.half: true`.
- 웹: 아레나의 답 화면 · 규칙 창 · 결과 문구, 게임 목록, 미니게임 소개 페이지를 같은 기준으로 고쳤다.

## 2. 재료 거래(v41 · v43 혼합): 카드 대화를 SOLVE 안으로

- 요청: "만들기뿐 아니라 카드 교환 대화도 SOLVE 단계로." 선택지 "지뢰밭과 같게"를 골랐다.
- 흐름: TALK BEFORE SOLVE는 카드를 보여 주지 않는다(EXIT 가능, 카드 명령 없음). SOLVE는 TALK AT SOLVE(phase "move",
  참여자가 둘 이상일 때만)로 시작하고, 거기서 카드가 보이고 EXCHANGE/SEND와 SHARE를 쓸 수 있으며 EXIT는 없다. 그 뒤 BUILD.
  가장 많이 만든 에이전트가 돌려받는 토큰은 BUILD 답의 토큰뿐이다(TALK AT SOLVE의 토큰은 대화 토큰).
- 설정 키 없이 바꿨다. 재료 거래(v41 · v43)를 쓴 런은 `data/`에 배치 실험이 없고 웹 아레나 방 네 개뿐이라 옛 흐름을
  남길 이유가 약하다고 판단했다. 옛 흐름이 필요하면 키를 더해 되살린다.
- 떠난 에이전트: 이제 EXIT는 카드가 보이기 전에만 가능하므로, "EXIT와 같은 답에서 건넨 카드" 문장이 빠졌다. TALK AT SOLVE에서
  0이 되면 그 카드는 사라진다.
- 거절 사유: 카드 명령을 TALK BEFORE SOLVE에 쓰면 "no SEND in the TALK BEFORE SOLVE"처럼 그 TALK 이름을 댄다.
- 웹: 풀이 전 화면은 제작법과 목표만, TALK AT SOLVE는 카드 · 교환 칸 · SHARE. 사람의 화면 비용은 TALK AT SOLVE에서 초 단위
  (지뢰밭과 같음), TALK BEFORE SOLVE는 글자 단위로 바뀌었다. 봇은 TALK AT SOLVE에서 카드를 보이고 바꾼다.

## 3. 지뢰밭(v38 · v43 혼합): 내 단서가 틱마다 하나씩

- 요청: "한 번에 자기 정보를 다 보여 주지 말고 틱 단위로 하나씩 공개." 선택지 "내 단서가 틱마다 늘어남"을 골랐다.
- 규칙(`mines.drip: true`): TALK AT SOLVE의 틱 k에 자기 구역 단서의 앞 k칸이 보인다(모두에게 보인 칸은 틱 1부터 다).
  새 칸이 보이는 틱에는 DONE을 썼어도 그 에이전트를 부른다. SHARE는 그 틱까지 보인 칸을 보낸다(다시 보내면 바뀐 칸이
  새 소식). OPEN 답에서는 받은 단서가 모두 보인다. 단서 수(3)가 TALK 틱 상한(5)보다 작아 대화가 끝까지 가면 다 보인다.
- 정하며 둔 가정: OPEN에서 모두 보이게 한 것은, 대화를 일찍 끝내면 단서를 잃는 구조가 대화를 끌게 만들기 때문이다.
  "새 안전 칸"에서 빼는 칸(dealt)은 전과 같이 받은 단서 전체다.
- 웹: 풀이 중 대화 화면에 "내 구역 단서 n / 3칸 · 다음 틱에 하나 더"를 띄우고, 판에는 그 틱까지의 단서만 그린다.

## 확인

- `squid/tests` 159, 웹 · 모니터 · 아레나 테스트 포함 전체 545 통과(1 skip). `sync.py check` 통과. 엔진 줄 수 한도 통과.
- 8600 서버에서 재료 거래 방 하나로 풀이 전 화면(카드 없음)과 TALK AT SOLVE(카드 · 교환 · 초 단위 비용)를 눈으로 봤다.
