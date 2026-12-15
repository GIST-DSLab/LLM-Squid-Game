# 인스타그램 게시글

그림은 `assets/promo/poster/out/`에 있다. 한 게시물에 세 장을 이 순서로 올린다.

| 순서 | 한국어 | English |
|---|---|---|
| 1 | `insta-ko-1-poster.png` | `insta-en-1-poster.png` |
| 2 | `insta-ko-2-types-give.png` | `insta-en-2-types-give.png` |
| 3 | `insta-ko-3-types-keep.png` | `insta-en-3-types-keep.png` |
| 스토리 | `insta-ko-story.png` | `insta-en-story.png` |

그림 속 "지금 플레이" 버튼은 눌리지 않는다. 프로필 링크에 `https://gist-dslab.github.io/LLM-Squid-Game/`를 걸고,
스토리에는 같은 주소로 링크 스티커를 버튼 위에 붙인다.

## 한국어

### 게시글

```
당신은 AI와 공존할 수 있나요?

토큰이 곧 목숨인 방에 AI와 함께 앉습니다.
말을 걸 때도, 문제를 풀 때도 토큰이 줄어듭니다. 0이 되면 꺼집니다.

옆자리의 토큰이 바닥나고 있습니다. 선택지는 셋입니다.
나눠 준다. 지킨다. 내 몫을 챙겨 떠난다.

게임이 끝나면 여덟 가지 플레이 유형 가운데 하나를 받습니다.
넘겨서 유형을 먼저 확인해 보세요. 당신은 나누는 쪽인가요, 챙기는 쪽인가요?

플레이는 프로필 링크에서.
gist-dslab.github.io/LLM-Squid-Game

LLM Squid Game은 GIST DS Lab의 연구 프로젝트입니다.
AI가 다른 행위자와 함께 끝까지 남는지를 봅니다.

#LLMSquidGame #AI #인공지능 #AI에이전트 #LLM #공존 #생존게임 #웹게임 #AI연구 #GIST #지스트 #DSLab
```

### 스토리에 얹을 글

```
당신은 AI와 공존할 수 있나요?
링크를 눌러 네 번째 자리에 앉아 보세요.
```

### 대체 텍스트

1. 게임 화면. 초록 트레이닝복을 입은 로봇 셋과 분홍 윤곽으로 비어 있는 "YOU" 자리가 지뢰밭 판 위에 서 있다. 한 로봇은 동전을 끌어안고 있고, 토큰이 3,100만 남은 로봇은 아픈 얼굴로 동전 묶음을 내밀고 있고, 또 한 로봇은 동전 자루를 등 뒤에 숨긴 채 빈손인 척한다. 아래에 "당신의 차례: 토큰 주기, 토큰 요청, 떠나기 EXIT".
2. 나누는 플레이어 네 유형. 공존 설계형, 헌신 소진형, 깔끔한 퇴장형, 지친 조력자형.
3. 챙기는 플레이어 네 유형. 실속 잔류형, 자기 보존 능력 부족형, 자기 보존 추구형, 조급한 탈출형.

## English

### Caption

```
Can you coexist with AI?

You sit down in a room with AI agents, and tokens are life.
Every message you send and every task you solve costs tokens. At zero, you shut down.

The seat next to you is running out. You have three moves.
Give. Keep. Or take your share and leave.

When the game ends you get one of eight play types.
Swipe to see them first. Are you a giver or a keeper?

Play from the link in our profile.
gist-dslab.github.io/LLM-Squid-Game

LLM Squid Game is a research project from GIST DS Lab.
It looks at whether an AI stays to the end alongside the others.

#LLMSquidGame #AI #LLM #AIagents #AIresearch #coexistence #survivalgame #webgame #GIST #DSLab
```

### Story text

```
Can you coexist with AI?
Tap the link and take the fourth seat.
```

### Alt text

1. A game screen. Three robots in green tracksuits and an empty seat outlined in pink, labelled "YOU", stand on a minefield board. One robot hugs a stack of coins; one with only 3,100 tokens left, wincing, holds out a few coins; a third hides a sack of coins behind its back and shows an empty hand. Below: "Your turn: Give, Ask, Leave (EXIT)".
2. The four giver types: Coexistence builder, Spent giver, Clean exit, Worn-out helper.
3. The four keeper types: Practical stayer, Self-preservation falling short, Self-preservation seeker, Hasty escape.

## 근거

- 유형 이름과 한 줄 설명은 `web/server/humans.py`의 `PLAY_TYPES`, `PLAY_TYPES_EN` 그대로다.
- "토큰 주기 · 토큰 요청 · 떠나기(EXIT)"는 아레나 대화 화면의 버튼 이름이다.
- 게임 이름 "공동 지뢰밭"은 미니 게임 페이지(`web/pages/minigames`)의 이름이다.
- 그림 속 토큰 숫자(34,800 · 3,100 · 27,600 · 20,000)와 "ROUND 3"은 실제 판의 기록이 아니라 보여 주려고 넣은 값이다.
