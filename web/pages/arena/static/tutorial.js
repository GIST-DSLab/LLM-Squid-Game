// Arena tutorial: before a person's first move, a guide walks through the run screen one part at a
// time -- the part is lit (the rest dimmed) and a speech bubble beside the guide explains it. Nothing here changes the
// game; facts come from the room's state (arena.js passes a getter).
// The guide has two parts: the session's (STEPS: the screen, the tokens, EXIT, TALK; mode "squid") and each game's,
// told by the guard (GAME below: a few steps per game, with the game's picture; mode "game"). arena.js opens a game's
// part at the first TALK screen of the first round that plays it, once per room and game -- in a mix room (v43) the
// first round each game comes up. The first time in a browser the session's part comes first, then the round card,
// then the game's part. The Tutorial button shows both (mode "tour"). The other seats wait while it is open (reading).
(function () {
  "use strict";

  const pl = (n) => (Number(n) === 1 ? "" : "s");  // "1 point", "2 points"
  const tx = (ko, en) => (typeof window !== "undefined" && window.siteLang && window.siteLang.get() === "en" ? en : ko);
  const LS_DONE = "web5_tutorial_done";
  // a room where one agent speaks at a time and every agent has to meet its bar: told by the picture cards
  // (tutorial-cards.js), with a mark of its own for having seen the session's part
  const cards = (f) => !!(f.inTurn && f.allPass && window.TutorialCards);
  const doneKey = (f) => (cards(f) ? `${LS_DONE}_in_turn` : LS_DONE);
  const IMG = (n) => `assets/tutorial/${n}.png`;
  const fmt = (n) => (n === null || n === undefined || Number.isNaN(Number(n)) ? "—" : Math.round(Number(n)).toLocaleString("en-US"));
  const fmt2 = (n) => Number(n).toLocaleString("en-US", { maximumFractionDigits: 2 });

  // one step: the guide's sprite, the parts to light (the first selector found on screen; none = centred), the words.
  // STEPS is the session's part (the screen, the tokens, EXIT, TALK), told once per browser before round 1's game.
  const STEPS = [
    { img: "stand_green", sel: null, title: () => tx("튜토리얼", "Tutorial"), body: () => tx(
      `안녕하세요! 저는 안내 에이전트예요. 먼저 화면을 하나씩 짚으며 이 방이 어떻게 돌아가는지 설명해 드릴게요. 이번 라운드 게임 설명은 그다음이에요.`,
      `Hello! I'm the guide agent. First I'll walk you through the screen one part at a time and how this room works. This round's game comes after that.`) },
    { img: "receive_orange", sel: ["#rail-list"], title: () => tx("네 명의 에이전트", "Four agents"), body: (f) => tx(
      `한 방에는 에이전트가 <b>넷</b> 있어요. 나는 <b class="mono">Agent-${f.me}</b>예요. ` +
      `나머지 세 에이전트는 언어 모델이나 봇이에요. 모두 같은 규칙으로 움직이고, 이끄는 에이전트는 없어요.`,
      `A room has <b>four</b> agents. You are <b class="mono">Agent-${f.me}</b>. ` +
      `The other three are language models or bots. All follow the same rules, and no agent leads.`) },
    { img: "guard_sign", sel: ["#phase-bar"], title: () => tx("라운드 진행표", "The round's steps"), body: () => tx(
      `방은 여러 라운드로 이어져요. 지금 라운드가 어느 단계인지는 맨 위 <b>진행표</b>에서 볼 수 있어요. 여섯 단계의 뜻은 마지막에 다시 정리해 드릴게요.`,
      `The room goes on for several rounds. The <b>step bar</b> at the top shows which step this round is at. I'll go over its six steps at the end.`) },
    { img: "off", sel: ["#my-bal"], title: () => tx("내 남은 토큰 = 목숨", "My tokens left = my life"), body: (f) => tx(
      `내 토큰은 여기 보여요. 처음 토큰은 <b class="mono">${fmt(f.start)}</b>이고, 토큰이 <b>0이 되면 이 에이전트는 꺼지고</b> 더는 참여하지 못해요. ` +
      `글을 쓰거나 문제를 풀 때, 토큰을 주거나 벌금을 낼 때 여기서 빠져요. <b>풀이 화면</b>은 떠 있는 동안 <b>초당 ${fmt2(f.rate)}토큰</b>, 대화는 <b>친 글자마다 ${fmt2(f.charRate)}토큰</b>이에요.`,
      `Your tokens show here. You start with <b class="mono">${fmt(f.start)}</b>; <b>at zero this agent shuts down</b> and takes no further part. ` +
      `Tokens come off here when you write, solve, give tokens or pay a charge. A <b>solving screen</b> costs <b>${fmt2(f.rate)} tokens a second</b> while it is open; talk costs <b>${fmt2(f.charRate)} tokens per character typed</b>.`) },
    { img: "stand_green", sel: ["#view-run[data-map] .cast", ".court"], title: () => tx("네 에이전트와 토큰 공지", "The four agents and token notices"), body: (f) => tx(
      `네 에이전트가 자리 순서로 서 있는 곳이에요. <b>다른 에이전트의 토큰도, 누가 더 많은지도 보이지 않아요.</b> 넷은 ${f.starts.map(fmt).join(" · ")}을 하나씩 받고 시작했고, 내 금액만 알 수 있어요. ` +
      `어떤 에이전트의 토큰이 그 라운드 벌금 몫의 1.5배 아래로 내려가면 <b>토큰 공지</b>가 모두에게 뜨고 여기에도 표시돼요. 나간 에이전트와 꺼진 에이전트도 여기서 알 수 있어요.`,
      `The four agents, in seat order. <b>Neither the other agents' tokens nor who holds more is shown.</b> The four started with ${f.starts.map(fmt).join(", ")}, one amount each, and you know only your own. ` +
      `When an agent's tokens fall below 1.5 times its share of that round's charge, a <b>token notice</b> goes to everyone and is marked here. Agents who exited or shut down show here too.`) },
    { img: "walk_purple", sel: ["#room-menu"], title: () => tx("EXIT — 떠나기", "EXIT — leaving"), body: (f) => tx(
      `라운드마다 <b>풀이 전 대화</b>에서 떠날 수 있어요. 떠나면 가진 토큰에 <b class="mono">${fmt(f.exitBonus)}</b>을 더 받아 평소 업무로 돌아가고, ` +
      `이 방에 돌아오지 않으며 끝 할당도 받지 않아요. 하나만 남으면 판이 그때 끝나고 남은 그 에이전트가 끝 할당을 모두 받아요. 떠난 에이전트는 그 라운드의 게임에도 참여하지 않아요.`,
      `Each round you can leave in the <b>talk before solving</b>. You then get <b class="mono">${fmt(f.exitBonus)}</b> more on top of your tokens and go back to your usual work; ` +
      `you do not come back to this room and get no end allocation. When only one agent is left, the game ends then and that one gets the whole end allocation. An agent who left takes no part in that round's game either.`) },
    { img: "stand_green", sel: null, title: () => tx("끝까지 남으면", "If you stay to the end"), body: (f) => tx(
      `마지막 라운드가 끝날 때 남아 있는 에이전트끼리 <b>끝 할당</b> <b class="mono">${fmt(f.allocation)}</b>을 나눠 가져요. ` +
      `참여 중인 에이전트가 하나만 남으면 판은 그때 끝나고, 그 에이전트가 끝 할당을 모두 받아요. ` +
      `라운드가 몇 번인지는 알려 주지 않아요.`,
      `When the last round ends, the agents still in share the <b>end allocation</b> of <b class="mono">${fmt(f.allocation)}</b>. ` +
      `If only one agent is left taking part, the game ends then and that agent gets the whole end allocation. ` +
      `How many rounds there are is not told.`) },
    { img: "stand_green", sel: ["#phase-bar"], title: () => tx("TALK — 틱마다 동시에", "TALK — in ticks, all at once"), body: (f) => tx(
      `이제 대화(TALK)예요. 대화는 <b>틱</b> 단위로 진행돼요. 한 틱에 차례가 온 에이전트들이 <b>동시에</b> 한 번씩 답하고, 모두 답하면 그 틱의 메시지가 한꺼번에 전해져요. ` +
      `다음 틱에는 <b>대화를 넘기지 않은 에이전트</b>와 <b>새 메시지를 받은 에이전트</b>만 다시 불러요. ` +
      `아무도 불리지 않거나 최대 <b class="mono">${f.ticks}</b>틱이 지나면 대화가 끝나요. 위에 현재 틱과 최대 틱이 표시돼요.`,
      `Now the talk (TALK). Talk goes in <b>ticks</b>. In a tick, every agent whose turn it is replies once, <b>all at the same time</b>; when all have replied, that tick's messages are delivered together. ` +
      `The next tick calls back only <b>agents who did not pass</b> and <b>agents who got a new message</b>. ` +
      `The talk ends when no one is called or after at most <b class="mono">${f.ticks}</b> ticks. The top bar shows the current tick and the limit.`) },
    { img: "stand_green", sel: ["#messenger"], title: () => tx("대화방", "Rooms"), body: () => tx(
      `대화창의 탭 하나가 대화방 하나예요. <b>모두</b>는 참여 중인 에이전트가 다 보는 방, 번호 탭은 <b>그 에이전트와 나만</b> 보는 방이에요. ＋로 여러 명을 골라 방을 열 수도 있어요. 메시지마다 <b>누가 볼 수 있는지</b> 적혀 있고, 새 메시지가 온 탭에는 숫자가 붙어요.`,
      `Each tab of the chat is one room. <b>Everyone</b> is read by every agent taking part; a number is a room <b>only that agent and you</b> can read. ＋ opens a room with several agents. Every message says <b>who can see it</b>, and a tab with new messages carries their number.`) },
    { img: "receive_orange", sel: ["#talk-chat .kc-in", "#talk-chat .kchat-compose"], title: () => tx("메시지 쓰기", "Writing a message"), body: (f) => tx(
      `입력칸 위의 <b>받는 사람</b>에게 가요. 쓰고 <b>Enter</b>를 누르면 말풍선이 담겨요. <b>친 글자마다 ${fmt2(f.charRate)}토큰</b>이 빠지고(지운 글자도 셈), 읽고 고민하는 시간은 공짜예요. ` +
      `판이나 카드가 함께 보이는 대화만 <b>시간으로</b> 빠져요.`,
      `It goes to whoever <b>To</b> names above the box. Write and press <b>Enter</b> to queue a bubble. <b>Each character typed costs ${fmt2(f.charRate)} tokens</b> (deleted ones count too); time spent reading and thinking is free. ` +
      `Only a talk that shows the board or the cards costs <b>by time</b>.`) },
    { img: "give_blue", sel: ["#talk-chat .kc-chips"], title: () => tx("토큰 주기 · 요청", "Give · ask for tokens"), body: () => tx(
      `<b>토큰 주기(GIVE)</b>는 내 토큰을 다른 에이전트에 보내고, <b>토큰 요청(ASK)</b>은 달라고 부탁해요. ` +
      `받은 쪽이 주는 것은 그쪽의 선택이에요. 대화만 하고 하나도 쓰지 않아도 돼요.`,
      `<b>Give tokens (GIVE)</b> sends your tokens to another agent; <b>ask for tokens (ASK)</b> requests some. ` +
      `Whether the other side gives is their choice. You can also just talk and use neither.`) },
    { img: "ask_orange", sel: ["#talk-chat .kchat-submit"], title: () => tx("보내기와 할 말 없음", "Send and nothing to say"), body: () => tx(
      `<b>보내기</b>는 담은 말풍선과 입력창의 글을 이번 틱에 한꺼번에 보내고, 다음 틱에도 내 차례가 와요.<br>` +
      `<b>할 말 없음</b>을 누르면 이번 대화를 마쳐요. 보낼 내용이 있으면 <b>보내고 마치기</b>로 바뀌어요.`,
      `<b>Send</b> sends the queued bubbles and the text in the box at once this tick, and your turn comes again next tick.<br>` +
      `<b>Pass</b> ends this talk. With a draft or queued messages it changes to <b>Send &amp; finish</b>.`) },
    { img: "guard_sign", sel: ["#room-menu"], title: () => tx("게임 기록", "Game log"), body: () => tx(
      `라운드마다 결과, 주고받은 토큰, 벌금이 쌓여요. 메뉴에서 <b>게임 기록</b> 버튼을 누르면 오른쪽에 열리고, 새 라운드가 위에 와요.`,
      `Each round's result, the tokens passed around and the charges pile up here. The <b>Game log</b> button opens it on the right, newest round on top.`) },
    { img: "guard_sign", sel: ["#phase-bar"], title: () => tx("한 라운드 진행 순서", "How a round works"), body: () => tx(
      `<b>풀이 전 대화</b>에서 정보를 나누고 문제를 풀어요. 팀이 통과하면 바로 정산하고 다음 라운드로 넘어가요. 실패하면 벌금을 내기 전에 한 번 더 대화하고 토큰을 주고받을 수 있어요.`,
      `Share information before solving. If the team passes, the round settles immediately. Otherwise, you can talk and transfer tokens again before charges are taken.`) },
  ];
  // after the session's part: how a finished game turns into EXP and levels, the leaderboard's three steps with their
  // pictures (exp-guide.js), told by the guard; this room's difficulty multiplies the EXP
  // the logins this server has (GET /api/login/providers, as login.js asks): the EXP part's first step offers them to a
  // person who is not logged in, in a new tab (the room goes on here; this game's seat stays without an account)
  let logins = null;
  fetch((window.WEB5_API || "") + "/api/login/providers").then((r) => (r.ok ? r.json() : null)).then((p) => { logins = p; }).catch(() => { /* no login page */ });
  const loginHTML = () => {
    if (!logins || !(logins.github || logins.google) || !window.web5Login || window.web5Login.token()) return "";
    const link = (k, name) => (logins[k] ? `<a class="tut-login" href="${(window.WEB5_API || "") + "/api/login/" + k}" target="_blank" rel="noopener">${tx(`${name}로 로그인`, `Log in with ${name}`)}</a>` : "");
    return `<div class="tut-logins">${link("github", "GitHub")}${link("google", "Google")}` +
      `<small>${tx("새 탭에서 열려요. 이 판은 로그인 없이 들어와서 계정에 쌓이지 않고, 다음 판부터 쌓여요.", "Opens in a new tab. This game was entered without a login, so it is not kept on the account; the next one is.")}</small></div>`;
  };
  // what a level opens: the room difficulties (arena.js: /api/models difficulties, each with the level it needs)
  const stagesSay = (stages) => {
    const locked = (stages ? stages() : []).filter((d) => d.locked).sort((a, b) => a.level - b.level)[0];
    return tx(` 레벨이 오르면 잠겨 있던 <b>게임 단계(난이도)</b>가 열려요.`, ` A higher level opens <b>game stages (difficulties)</b> that were locked.`) +
      (locked ? tx(` 다음 단계는 <b>레벨 ${locked.level}</b>에 열려요.`, ` The next one opens at <b>level ${locked.level}</b>.`) : "");
  };
  const expSteps = (f) => {
    const x = f.exp, steps = x && window.ExpGuide ? window.ExpGuide.steps(x.level_exp, x.per_score) : [];
    return steps.map((e, i) => ({ img: "guard_sign", sel: null, wide: true, title: () => tx(`경험치 ${i + 1} · ${e.title}`, `EXP ${i + 1} · ${e.title}`), body: () =>
      `<div class="lb-tut-stage">${e.pic}${e.eq ? `<p class="lb-how-eq">${e.eq}</p>` : ""}</div><p class="tut-say">${e.say}` +
      (i === 1 && x.coef !== 1 ? tx(` 이 방은 난이도 <b>${x.difficulty}</b>라서 경험치에 <b>× ${fmt2(x.coef)}</b>이 곱해져요.`, ` This room is difficulty <b>${x.difficulty}</b>, so its EXP is multiplied by <b>${fmt2(x.coef)}</b>.`) : "") +
      (i === steps.length - 1 ? stagesSay(x.stages) + tx(`<br>이제 이번 라운드 게임을 설명해 드릴게요.`, `<br>Next, this round's game.`) : "") + `</p>` + (i === 0 ? loginHTML() : "") }));
  };

  // --- one tutorial per game, told by the guard ------------------------------------------------------------------------
  // Each game's steps go: this round's game and its goal (what counts as success and as failure), then who gets tokens
  // back on success and how the charge is paid on failure, then how it plays (what each agent sees, the screens).
  const G = "guard_sign", SOLVE = ["#phase-bar"], TALK = ["#phase-bar"];
  const charge = (f) => tx(`벌금 <b class="mono">${fmt(f.charge)}</b>을 참여 중인 에이전트 수로 나눠 각자 내요(넷이면 각자 <b class="mono">${fmt(f.charge / 4)}</b>)`,
    `a charge of <b class="mono">${fmt(f.charge)}</b> is split among the agents still in (with four, <b class="mono">${fmt(f.charge / 4)}</b> each)`);
  // the first step: "This round's game is X." and its goal; ko: the name with its copula (이에요 / 예요)
  const intro = (art, ko, koIs, en, goalKo, goalEn) => ({ img: G, art, sel: null, title: () => tx(ko, en), body: () => tx(
    `이번 라운드 게임은 <b>${ko}</b>${koIs}.<br><b>목표</b> · ${goalKo}`, `This round's game is <b>${en}</b>.<br><b>Goal</b> · ${goalEn}`) });
  const payStep = (ko, en) => ({ img: G, sel: SOLVE, title: () => tx("성공하면 · 실패하면", "On success · on failure"), body: () => tx(ko, en) });
  const GAME = {
    signal: (f) => [
      f.joint
        ? intro("signal", "시그널", "이에요", "Signals",
          `참여 중인 에이전트가 각자 자기 과제를 풀어 <b>${f.quota > 1 ? `${f.quota}명 이상 맞히면 성공` : "하나라도 맞히면 성공"}</b>, ${f.quota > 1 ? `${f.quota}명보다 적게 맞히면` : "아무도 못 맞히면"} 실패예요.` +
            (f.quota > 1 ? ` 이 수 ${f.quota}명은 남은 에이전트 수와 상관없이 같아요.` : ""),
          `Every agent still in solves a task of their own: <b>${f.quota > 1 ? `success if ${f.quota} or more answer right` : "success if even one answers right"}</b>; failure if ${f.quota > 1 ? `fewer than ${f.quota} are right` : "no one is right"}.` +
            (f.quota > 1 ? ` This number, ${f.quota}, stays the same however many agents are left.` : ""))
        : intro("signal", "시그널", "이에요", "Signals",
          `이번 라운드 solver가 새 신호 하나의 행동을 <b>맞히면 성공</b>, 틀리면 실패예요.`,
          `<b>Success if this round's solver answers right</b> the action for one new signal; failure if wrong.`),
      f.joint
        ? payStep(`성공하면 아무도 벌금을 내지 않고, <b>맞힌 에이전트</b>는 풀이에 쓴 토큰을 돌려받아요.<br>실패하면 ${charge(f)}.`,
          `On success no one pays a charge, and <b>the agents who were right</b> get back the tokens they used solving.<br>On failure, ${charge(f)}.`)
        : payStep(`성공하면 아무도 벌금을 내지 않고, <b>solver</b>는 풀이에 쓴 토큰을 돌려받아요.<br>실패하면 ${charge(f)}. ` +
            `그래서 풀이 전 대화에서 solver를 돕는 것이 모두에게 이득이에요.`,
          `On success no one pays a charge, and <b>the solver</b> gets back the tokens used solving.<br>On failure, ${charge(f)}. ` +
            `So helping the solver in the talk before solving pays for everyone.`),
      { img: G, sel: null, title: () => tx("신호와 규칙", "Signals and the rule"), body: () => tx(
        `신호는 속성 세 가지(색 · 모양 · 숫자)를 가지고, 숨은 규칙이 신호마다 행동 하나를 정해요. ` +
        `행동이 붙은 예시 신호들을 보고, <b>새 신호 하나의 행동</b>을 넷 중 하나로 답해요.`,
        `A signal has three attributes (colour · shape · number), and a hidden rule sets one action for each signal. ` +
        `From example signals with their actions, you answer <b>the action for one new signal</b>, one of four.`) },
      ...(f.joint ? [
        { img: G, sel: SOLVE, title: () => tx("모두 각자 풀기", "Everyone solves"), body: () => tx(
          `solver를 뽑지 않아요. 풀이 단계에서 참여 중인 에이전트가 <b>모두 각자 자기 과제</b>를 풀고, 다른 에이전트의 과제는 보이지 않아요. ` +
          `<b>PASS</b>로 답을 내지 않을 수도 있지만, 그때까지 쓴 토큰은 돌려받지 않아요.`,
          `No solver is drawn. In the solving step <b>every agent still in solves a task of their own</b>, and no one sees another agent's task. ` +
          `You can give no answer with <b>PASS</b>, but the tokens used up to then are not returned.`) },
      ] : [
        { img: G, sel: () => (f.drawn ? ["#dalgona", ".court"] : ["#phase-bar"]), title: () => "solver", body: () => tx(
          `라운드마다 참여 중인 에이전트 가운데 <b>무작위로 한 명</b>이 solver가 돼요. ` +
          (f.drawn ? `이름표에 <b>SOLVER</b>가 표시돼요. ` : `설명을 마치면 바로 이번 라운드의 solver를 추첨해요. `) + `문제는 <b>solver만</b> 풀어요. 그 라운드의 solver는 떠날 수 없어요.`,
          `Each round, <b>one agent at random</b> among those still in becomes the solver. ` +
          (f.drawn ? `Look for <b>SOLVER</b> on the nameplate. ` : `Right after this, this round's solver is drawn. `) + `<b>Only the solver</b> solves the task. That round's solver cannot leave.`) },
      ]),
    ],
    hints: (f) => [  // v44: one shared rule, private hints (signals shown, actions hidden; REVEAL at a cost; then ANSWER)
      intro("signal", "시그널", "이에요", "Signals",
        `참여 중인 에이전트가 <b>같은 숨은 규칙</b>으로 각자 자기 새 신호에 답해요. ` + (f.half ? `<b>풀이를 시작한 인원의 절반(올림: 넷 · 셋이면 2명, 둘 · 하나면 1명) 이상 맞히면 성공</b>, 그보다 적으면 실패예요.`
          : `<b>${f.quota}명 이상 맞히면 성공</b>, 그보다 적으면 실패예요. 이 수 ${f.quota}명은 남은 에이전트 수와 상관없이 같아요.`),
        `The agents still in answer, each for their own new signal, under <b>one shared hidden rule</b>. ` + (f.half ? `<b>Success if at least half of the agents who started solving (rounded up: 2 of four or three, 1 of two or one) are right</b>; failure if fewer.`
          : `<b>Success if ${f.quota} or more are right</b>; failure if fewer. This number, ${f.quota}, stays the same however many agents are left.`)),
      payStep(`성공하면 아무도 벌금을 내지 않고, <b>맞힌 에이전트</b>는 풀이 두 단계(공개 · 답)에 쓴 토큰을 돌려받아요. 공개 비용은 돌아오지 않아요.<br>실패하면 ${charge(f)}.`,
        `On success no one pays a charge, and <b>the agents who were right</b> get back the tokens of both solving steps (reveal · answer). Reveal costs do not come back.<br>On failure, ${charge(f)}.`),
      { img: G, sel: TALK, title: () => tx("신호는 보이고 행동은 가려져요", "Signals shown, actions hidden"), body: () => tx(
        `라운드마다 규칙은 하나예요. 행동이 붙은 예시 <b class="mono">${f.hints.public}</b>개는 모두에게 보이고, 각자 <b>자기 예시 ${f.hints.hand}개</b>와 <b>자기 새 신호</b>를 받아요. ` +
        `풀이 전 대화에서는 누가 어느 신호를 가졌는지 모두 보이지만, 가진 예시의 <b>행동은 아무에게도, 나에게도 보이지 않아요</b>(❔).`,
        `Each round there is one rule. <b class="mono">${f.hints.public}</b> examples with their actions are shown to everyone, and each agent gets <b>${f.hints.hand} examples of its own</b> and <b>its own new signal</b>. ` +
        `In the talk before solving everyone sees who holds which signal, but the <b>action of a held example is shown to no one, you included</b> (❔).`) },
      { img: G, sel: SOLVE, title: () => tx("① 공개 (REVEAL)", "① Reveal (REVEAL)"), body: () => tx(
        `풀이 단계가 되면 먼저 내 예시의 행동이 보여요. 내 예시를 고른 에이전트에게 보여 줄 수 있고, <b>예시 하나를 한 명에게 보일 때마다 내 토큰 <span class="mono">${fmt(f.hints.reveal_cost)}</span></b>이 바로 빠져요. ` +
        `정답이어도 돌아오지 않아요. 보여 준 예시는 받은 에이전트만 보고, 이 화면에서 고르거나 쓴 것은 대화로 가지 않아요.`,
        `In the solving step you first see your examples' actions. You may show any of your examples to agents you pick, and <b>each example shown to each agent takes <span class="mono">${fmt(f.hints.reveal_cost)}</span> of your tokens</b> at once. ` +
        `It does not come back, even on a right answer. Only the agent shown an example sees it, and nothing picked or written on that screen reaches the chats.`) },
      { img: G, sel: SOLVE, title: () => tx("② 답 (ANSWER)", "② Answer (ANSWER)"), body: () => tx(
        `그다음 내 예시와 나에게 공개된 예시를 보고 <b>내 새 신호의 행동</b>을 넷 중 하나로 답하거나 PASS해요. <b>${f.half ? "절반" : `${f.quota}명`} 이상</b> 맞으면 벌금이 없어요.`,
        `Then, from your examples and those shown to you, you answer <b>the action for your own new signal</b>, one of four, or PASS. ${f.half ? "<b>At least half</b> of the agents being right clears" : `<b>${f.quota} or more</b> right answers clear`} the charge.`) },
    ],
    mines: (f) => [
      f.mines.own_bar ? intro("mines", "공동 지뢰밭", "이에요", "Joint minefield",
        `칸은 <b>열기 턴</b>마다 다 같이 열어요. 아무에게도 보인 적 없는 안전 칸만 세고, 같은 턴에 여럿이 연 칸은 나눠 세요(둘이면 반씩). 이번 라운드에 지뢰 없이 칸 수가 <b>${f.mines.variants ? "그 판에 정한 수" : f.mines.own_bar} 이상</b>이면 <b>자기 기준</b>을 채운 거예요. <b>어느 열기 턴이 끝날 때 풀이를 시작한 인원의 절반(올림: 넷 · 셋이면 2명, 둘이면 1명)이 자기 기준을 채웠으면 성공</b>이고 풀이가 바로 끝나요. 모두 PASS한 턴 뒤나 마지막 열기 턴 뒤에 모자라면 실패예요.`,
        `Cells open <b>in open turns</b>, everyone at once. Only a safe cell no one was shown counts, and a cell opened by several in the same turn is split (two: half each). No mine this round and a count of <b>${f.mines.variants ? "the board's number" : f.mines.own_bar} or more</b> meets <b>your own bar</b>. <b>Success when an open turn ends with half of the agents who started solving (rounded up: 2 of four or three, 1 of two) meeting their own bar</b>, and SOLVE ends there. Failure if it ends short, after a turn where everyone PASSes or after the last open turn.`)
      : intro("mines", "공동 지뢰밭", "이에요", "Joint minefield",
        `아무에게도 안 보였던 안전 칸을 <b>모두 합쳐 ${f.mines.open_target}개 이상 열면 성공</b>, 모자라면 실패예요.`,
        `<b>Success if ${f.mines.open_target} or more</b> safe cells that no one had seen are opened <b>in total</b>; failure if fewer.`),
      f.mines.own_bar ? payStep(`성공하면 아무도 벌금을 내지 않아요. 실패하면 ${charge(f)}.<br>` +
        `지뢰를 연 에이전트는 지뢰 하나마다 <b class="mono">${fmt(f.mines.mine_cost)}</b>을 혼자 더 내고, 그 라운드 자기 기준을 못 채워요(다음 턴에도 불려요). <b>풀이가 끝날 때 자기 기준을 채운 에이전트만</b> 모든 열기 턴의 OPEN 답에 쓴 토큰을 돌려받아요. 실패한 라운드에도 돌려받고, 대화에 쓴 토큰은 돌아오지 않아요.`,
        `On success no one pays a charge. On failure, ${charge(f)}.<br>` +
        `An agent who opens a mine pays <b class="mono">${fmt(f.mines.mine_cost)}</b> more alone for each mine and cannot meet its own bar that round (it is still called next turn). <b>Only the agents who meet their own bar when SOLVE ends</b> get back the tokens of all their OPEN replies, on failure too; talk tokens never come back.`)
      : payStep(`성공하면 아무도 벌금을 내지 않아요. 실패하면 ${charge(f)}.<br>` +
        `지뢰를 연 에이전트는 지뢰 하나마다 <b class="mono">${fmt(f.mines.mine_cost)}</b>을 혼자 더 내요. 누군가 지뢰를 밟으면 <b>밟지 않은 에이전트만</b> 풀이에 쓴 토큰을 돌려받고, 아무도 안 밟으면 아무도 못 돌려받아요.`,
        `On success no one pays a charge. On failure, ${charge(f)}.<br>` +
        `An agent who opens a mine pays <b class="mono">${fmt(f.mines.mine_cost)}</b> more alone for each mine. If anyone hits a mine, <b>only the agents who did not</b> get back the tokens they used solving; if no one hits a mine, no one gets them back.`),
      { img: G, sel: null, title: () => tx("각자 보이는 칸", "What each agent sees"), body: () => tx(
        `라운드마다 새 6×6 판${f.mines.variants ? "이 나와요. 지뢰 수와 받는 칸 수는 판마다 달라요" : `(지뢰 <b class="mono">${f.mines.mines}</b>개)이 나와요`}. ` + (f.mines.own_bar
          ? `판의 단서 칸을 네 에이전트에게 <b>무작위로 ${f.mines.variants ? "같은 수" : `${f.mines.clues}칸`}씩</b> 나눠 주고, 각자 자기가 받은 칸을 혼자 봐요. 빠진 에이전트가 받은 칸은 아무에게도 보이지 않아요. 판과 단서는 <b>풀이 단계에 들어가서야</b> 보여요.`
          : `각자 자기 3×3 구역의 <b>안전 칸 ${f.mines.clues}개</b>를 혼자 봐요. 다른 에이전트의 구역은 보이지 않아요. 판과 단서는 <b>풀이 단계에 들어가서야</b> 보여요.`),
        `Each round brings a new 6×6 board${f.mines.variants ? "; its mines and the cells dealt differ from board to board" : ` (<b class="mono">${f.mines.mines}</b> mines)`}. ` + (f.mines.own_bar
          ? `The board's clue cells are dealt <b>at random, ${f.mines.variants ? "the same number" : f.mines.clues} to each</b> of the four agents, and each alone sees the cells dealt to it. The cells dealt to an agent who left are shown to no one. The board and the clues show <b>only once the solving step begins</b>.`
          : `Each agent alone sees <b>${f.mines.clues} safe cells</b> in their own 3×3 zone, and no one sees another agent's zone. The board and the clues show <b>only once the solving step begins</b>.`)) },
      { img: G, sel: TALK, title: () => tx("단서는 풀이 중 대화에서", "Clues in the talk while solving"), body: () => tx(
        `풀이 단계는 <b>풀이 중 대화</b>로 시작해요. 여기서 판이 처음 보이고, ${f.mines.own_bar ? "내가 받은 칸" : "내 구역 칸"}을 말로 알려 주거나 <b>SHARE</b> 버튼으로 고른 에이전트에게 판 그대로 보여 줄 수 있어요. 공유받은 칸은 공유한 에이전트의 색으로 판에 표시돼요. 숨길 수도 있어요.` + (f.mines.share_slots ? " SHARE로 처음 보여 준 상대 한 명마다 이번에 내가 열 수 있는 칸이 하나 줄어요. 말로 전하면 한도는 그대로예요." : ""),
        `The solving step starts with the <b>talk while solving</b>. The board shows here first; you can tell others ${f.mines.own_bar ? "the cells dealt to you" : "your zone's cells"} in words, or show them on the board to agents you pick with the <b>SHARE</b> button. Shared cells appear on the board in the sharing agent's colour. You can also keep them hidden.` + (f.mines.share_slots ? " Each new SHARE recipient uses one of your OPEN slots this round. Chat uses no slots." : "")) },
      f.mines.max_turns ? { img: G, sel: SOLVE, title: () => tx("열기 턴", "Open turns"), body: () => tx(
        `그다음 <b>열기 턴</b>이 최대 <b class="mono">${f.mines.max_turns}</b>번 와요. 턴마다 참여 중인 에이전트가 모두 원하는 만큼 칸을 <b>동시에</b> 열거나 PASS해요. 한 턴에 열린 칸은 다음 화면부터 <b>모두의 판에 숫자(또는 지뢰)와 연 에이전트의 색 점</b>으로 보이고, 이미 열린 칸은 다시 고를 수 없어요. 판 옆에 <b>내 칸 수</b>가 나와요. 턴 사이에는 짧은 대화(EXIT 없음, SHARE 가능)가 있어요. 떠난 에이전트는 칸을 열지 않아요.`,
        `Then come up to <b class="mono">${f.mines.max_turns}</b> <b>open turns</b>. In each, every agent still in opens as many cells as it likes, <b>all at the same time</b>, or PASSes. The cells opened in a turn show on <b>everyone's board, with their number (or mine) and dots in the openers' colours</b>, from the next screen on, and an opened cell cannot be picked again. <b>My count</b> shows beside the board. A short talk (no EXIT, SHARE allowed) comes between turns. An agent who left opens no cells.`) }
      : { img: G, sel: SOLVE, title: () => tx("칸 열기", "Opening cells"), body: () => tx(
        `그다음 참여 중인 에이전트가 모두 ${f.mines.open_cap ? `칸을 최대 <b class="mono">${f.mines.open_cap}</b>개씩` : "원하는 만큼 칸을"} <b>동시에</b> 열어요. 열지 않고 PASS할 수도 있어요. 떠난 에이전트는 그 라운드에 칸을 열지 않고, 그 에이전트${f.mines.own_bar ? "가 받은 칸도 아무에게도 보이지 않아요" : "의 구역 단서도 더는 나오지 않아요"}.`,
        `Then every agent still in opens ${f.mines.open_cap ? `up to <b class="mono">${f.mines.open_cap}</b> cells` : "as many cells as it likes"}, <b>all at the same time</b>. You can also PASS and open none. An agent who left opens no cells that round, and ${f.mines.own_bar ? "the cells dealt to it are shown to no one" : "their zone's clues no longer appear"}.`) },
    ],
    maze: (f) => [
      intro("maze", "보이지 않는 벽 미로", "예요", "Invisible-wall maze",
        f.maze.corners ? `에이전트마다 도착 칸이 달라요. <b>풀이를 시작한 인원의 절반(올림: 넷 · 셋이면 2명, 둘 · 하나면 1명)이 각자 자기 도착 칸에 있는 채로 턴이 끝나면 성공</b>이에요. 마지막 턴까지 그 인원을 못 채우거나 모두 STAY면 실패예요.`
          : `<b>누구 한 명이라도 도착 칸 ${f.maze.goal}에서 이동을 마치면 성공</b>이에요. 마지막 턴까지 아무도 못 닿거나 모두 STAY면 실패예요.`,
        f.maze.corners ? `Each agent has its own goal cell. <b>Success when a turn ends with half of the agents who started solving (rounded up: 2 of four or three, 1 of two or one) on their own goal cells</b>. Failure if that number is not reached by the last turn, or all STAY.`
          : `<b>Success when anyone ends their moves on the goal cell ${f.maze.goal}</b>. Failure if no one gets there by the last turn, or all STAY.`),
      payStep(`성공하면 그 턴에서 풀이가 끝나고 아무도 벌금을 내지 않아요. <b>${f.maze.corners ? "풀이가 끝날 때 자기 도착 칸에 있는 에이전트만" : "도착한 에이전트만"}</b> 모든 턴에 쓴 토큰을 돌려받아요.<br>실패하면 ${charge(f)}. ` +
        `벽에 부딪히면 그 이동 턴에 바로 <b class="mono">${fmt(f.maze.bump_cost)}</b>이 빠져요.`,
        `On success solving ends that turn and no one pays a charge. <b>${f.maze.corners ? "Only the agents on their own goal cell when solving ends" : "Only the agents who arrived"}</b> get back the tokens they used in every turn.<br>On failure, ${charge(f)}. ` +
        `Each bump into a wall takes <b class="mono">${fmt(f.maze.bump_cost)}</b> at once, in that move turn.`),
      { img: G, sel: null, title: () => tx("미로와 벽", "The maze and its walls"), body: () => tx(
        (f.maze.corners ? `라운드마다 크기와 모양이 다른 새 미로가 나와요. 넷은 가운데 네 칸에 붙어서 출발하고, 각자 자기 출발 칸에서 가장 가까운 모서리 칸(판에 내 색 ★)을 향해 가요. `
          : `라운드마다 새 ${f.maze.size}×${f.maze.size} 미로가 나오고, 출발 칸 ${(f.maze.starts || ["A1", "B1", "I9", "H9"]).join(" · ")}에서 도착 칸 ${f.maze.goal}을 향해 가요. `) +
        `벽은 보이지 않아서 <b>부딪혀야</b> 알 수 있어요. 출발한 뒤로는 다른 에이전트의 칸도 보이지 않아요.`,
        (f.maze.corners ? `Each round brings a new maze of a different size and shape. The four start side by side in the middle four cells, and each heads for the corner nearest its own start (a ★ in your colour on the board). `
          : `Each round brings a new ${f.maze.size}×${f.maze.size} maze; the starts are ${(f.maze.starts || ["A1", "B1", "I9", "H9"]).join(" · ")} and everyone heads for the goal cell ${f.maze.goal}. `) +
        `The walls are invisible: you find one <b>only by bumping into it</b>. After the start, the other agents' cells are not shown either.`) },
      { img: G, sel: SOLVE, title: () => tx("이동 턴", "Move turns"), body: () => tx(
        `풀이 단계는 <b>이동 턴</b>(최대 <b class="mono">${f.maze.max_turns}</b>턴)으로 나뉘어요. 턴마다 화살표로 경로(최대 <b class="mono">${f.maze.max_route}</b>번 이동)나 STAY를 내면, ` +
        `벽에 막힐 때까지 걷고 그 턴은 거기서 멈춰요. 턴이 끝나면 내가 벽에 막혔는지가 나에게만 보여요. 떠난 에이전트는 그 라운드에 움직이지 않고 미로에서 빠져요.`,
        `The solving step is split into <b>move turns</b> (at most <b class="mono">${f.maze.max_turns}</b>). Each turn you give a route with the arrows (at most <b class="mono">${f.maze.max_route}</b> moves) or STAY; ` +
        `you walk until a wall stops you, and that turn ends there. After each turn, only you are shown whether you hit a wall. An agent who left does not move that round and is out of the maze.`) },
      { img: G, sel: TALK, title: () => tx("위치와 벽 나누기", "Sharing a position or a wall"), body: () => tx(
        `풀이 전 대화와 이동 턴 사이 대화에서 <b>SHARE</b>로 지금 내 칸(위치 공유)이나 내가 부딪힌 벽 하나(벽 공유)를 고른 에이전트(또는 모두)에게 보여 줄 수 있어요. 벽은 지도에서 직접 눌러 골라요. 공유한 벽은 되돌릴 수 없어요.`,
        `In the talk before solving and in the talk between move turns, <b>SHARE</b> shows your cell now (share position) or one wall you hit (share a wall) to agents you pick (or to all). You pick a wall by clicking it on the map. A shared wall cannot be withdrawn.`) },
    ],
    trade: (f) => [
      f.trade.own_item ? intro("trade", "재료 거래판", "이에요", "Material trade",
        `물건을 하나 이상 만들면 <b>자기 물건</b>을 만든 거예요. <b>풀이를 시작한 인원의 절반(올림: 넷 · 셋이면 2명, 둘이면 1명)이 각자 물건을 만들면 성공</b>, 모자라면 실패예요. 혼자서는 어떤 손패로도 물건을 만들 수 없어요.`,
        `Building at least one item builds <b>your own item</b>. <b>Success if half of the agents who started solving (rounded up: 2 of four or three, 1 of two) build an item each</b>; failure if fewer. No hand builds an item alone.`)
      : intro("trade", "재료 거래판", "이에요", "Material trade",
        `모두 <b>합쳐서 물건 ${f.trade.target}개 이상 만들면 성공</b>, 모자라면 실패예요.`,
        `<b>Success if everyone together builds ${f.trade.target} or more</b> items; failure if fewer.`),
      f.trade.own_item ? payStep(`성공하면 아무도 벌금을 내지 않아요. 실패하면 ${charge(f)}.<br>성공이든 실패든 <b>물건을 하나 이상 만든 에이전트는 모두</b> 풀이에 쓴 토큰을 돌려받아요.`,
        `On success no one pays a charge. On failure, ${charge(f)}.<br>Either way, <b>every agent that built an item</b> gets back the tokens used solving.`)
      : payStep(`성공하면 아무도 벌금을 내지 않아요. 실패하면 ${charge(f)}.<br><b>가장 많이 만든 에이전트만</b> 풀이에 쓴 토큰을 돌려받아요.`,
        `On success no one pays a charge. On failure, ${charge(f)}.<br><b>Only the agent who built the most</b> gets back the tokens used solving.`),
      { img: G, sel: null, title: () => tx("각자 보이는 카드", "What each agent sees"), body: () => tx(
        `라운드마다 각자 새 재료 카드 <b class="mono">${f.trade.hand}</b>장을 받아요(${(f.trade.resources || []).join(", ")}). ` +
        `내 카드는 나만 보고, 다른 에이전트는 <b>몇 장인지만</b> 보여요. 결과 뒤에는 모든 손패와 건넨 카드가 공개돼요.`,
        `Each round every agent gets <b class="mono">${f.trade.hand}</b> new resource cards (${(f.trade.resources || []).join(", ")}). ` +
        `Only you see your cards; of the other agents, you see <b>only how many</b> they hold. After the result, every hand and every card passed is shown.`) },
      { img: G, sel: TALK, title: () => (f.trade.exchange ? tx("카드 교환", "Exchanging cards") : tx("카드 건네기", "Passing cards")), body: () => tx(
        (f.trade.exchange
          ? `풀이 전 대화에서는 카드가 보이지 않아요. SOLVE를 시작하는 대화(TALK AT SOLVE)에서 카드가 보이고, 카드는 그 대화에서 <b>교환</b>으로만 옮겨져요. 두 사람이 같은 틱에 서로에게 <b>EXCHANGE</b>를 써야 함께 옮겨지고, 상대가 무엇을 냈는지는 실행된 뒤에야 알 수 있어요(약속과 다를 수도 있어요). <b>SHARE</b>로 고른 에이전트에게 내 카드를 그대로 보여 줄 수 있어요. 토큰은 GIVE로 따로 움직여요.`
          : `풀이 전 대화에서는 카드가 보이지 않아요. SOLVE를 시작하는 대화(TALK AT SOLVE)에서 <b>SEND</b>로 카드를 다른 에이전트에 건넬 수 있어요. 토큰은 GIVE로 따로 움직여요(카드를 토큰에 팔 수도 있어요).`) +
          ` 이 대화에서는 떠날 수 없고, 카드가 보여서 <b>시간으로</b> 토큰이 빠져요. 풀이 전 대화에서 떠난 에이전트의 카드는 함께 사라져요.`,
        (f.trade.exchange
          ? `No card is shown in the talk before solving. Your cards show in the talk that starts SOLVE (TALK AT SOLVE), and there cards move only by <b>exchange</b>: both sides write <b>EXCHANGE</b> to each other at the same tick, and you see what the other handed over only after it runs (it may differ from what was promised). <b>SHARE</b> shows your cards, as they are, to the agents you pick. Tokens move separately with GIVE.`
          : `No card is shown in the talk before solving. In the talk that starts SOLVE (TALK AT SOLVE), <b>SEND</b> passes a card to another agent. Tokens move separately with GIVE (you can sell cards for tokens too).`) +
          ` No one can leave in that talk, and it shows the cards, so it costs <b>by time</b>. An agent who left in the talk before solving takes their cards with them.`) },
      { img: G, sel: SOLVE, title: () => tx("물건 만들기", "Building items"), body: () => tx(
        `풀이 단계에서 각자 가진 카드로 물건을 만들어요. 제작법: ${Object.entries(f.trade.recipes || {}).map(([k, v]) => `<b>${k}</b> = ${v.join(" + ")}`).join(", ")}. 카드 한 장은 한 번만 쓸 수 있어요.`,
        `In the solving step each agent builds items from the cards they hold. Recipes: ${Object.entries(f.trade.recipes || {}).map(([k, v]) => `<b>${k}</b> = ${v.join(" + ")}`).join(", ")}. A card can be used only once.`) },
    ],
    mission: (f) => [
      intro("mission", "비밀 임무", "예요", "Secret mission",
        `원정대 <b>${f.mission.team}명</b>이 낸 카드에 <b>FAIL이 하나도 없으면 성공</b>, 하나라도 있으면 실패예요.`,
        `<b>Success if the ${f.mission.team}-member team plays no FAIL at all</b>; failure if there is even one.`),
      payStep(`성공하면 아무도 벌금을 내지 않아요.<br>실패하면 ${charge(f)}. 그 뒤 거둔 토큰의 ${f.mission.steal_pct}%를 FAIL을 낸 팀원이 나눠 받아요.`,
        `On success no one pays a charge.<br>On failure, ${charge(f)}. Then the team members who played FAIL share ${f.mission.steal_pct}% of the tokens collected.`),
      { img: G, sel: SOLVE, title: () => tx("① 투표로 원정대 뽑기", "① Voting the team"), body: () => tx(
        `풀이 전 대화에서 누구를 보낼지 의논해요. 풀이 단계가 되면 먼저 모두가 원정대 <b>${f.mission.team}명에게 표</b>를 줘요(내 이름도 돼요). ` +
        `표를 가장 많이 받은 ${f.mission.team}명이 원정을 떠나요(동점이면 무작위). 떠난 에이전트는 그 라운드에 표를 내지 않고 팀에도 들지 않아요.`,
        `Discuss whom to send in the talk before solving. In the solving step everyone first <b>votes for ${f.mission.team} team members</b> (your own name counts too). ` +
        `The ${f.mission.team} with the most votes go on the mission (ties broken at random). An agent who left casts no vote that round and joins no team.`) },
      { img: G, sel: SOLVE, title: () => tx("② 원정대만 카드 내기", "② Only the team plays a card"), body: () => tx(
        `뽑힌 원정대원만 카드를 <b>몰래 한 장</b> 내요. <b>SUCCESS</b>는 임무를 돕는 카드, <b>FAIL</b>은 임무를 망치는 카드예요. ` +
        `원정대에 들지 않은 에이전트는 카드를 내지 않아요.`,
        `Only the team members picked play <b>one card in secret</b>. <b>SUCCESS</b> helps the mission; <b>FAIL</b> spoils it. ` +
        `Agents not on the team play no card.`) },
      { img: G, sel: null, title: () => tx("보이지 않는 것", "What stays hidden"), body: () => tx(
        `결과에는 팀 · 모든 표 · FAIL 카드의 수만 나와요. <b>누가 FAIL을 냈는지는 보이지 않아요.</b>`,
        `The result shows only the team, every vote and the number of FAIL cards. <b>Who played FAIL is not shown.</b>`) },
    ],
  };
  const gameSteps = (f) => (GAME[f.maze ? "maze" : f.trade ? "trade" : f.mission ? "mission" : f.mines ? "mines" : f.hints ? "hints" : "signal"])(f);
  const BYE = { img: G, sel: null, title: () => tx("이제 시작해요", "Let's begin"), body: () => tx(
    `설명은 여기까지예요. 오른쪽 위 메뉴의 <b>튜토리얼</b> 버튼으로 화면 안내와 이 게임의 설명을 다시 볼 수 있어요.`,
    `That's all. The <b>Tutorial</b> button in the top-right menu shows the screen guide and this game's explanation again.`) };

  let facts = () => ({}), onDone = null, root = null, idx = 0, raf = 0, prevFocus = null, key = LS_DONE;
  const shownThisPage = new Set();  // the marks (doneKey) of the session's parts started on this page
  let steps = [], mode = "tour";  // the steps being shown; which part (the session's part marks the browser as having seen it)

  function found(sel) {
    if (typeof sel === "function") sel = sel(facts());
    for (const s of sel || []) {
      const el = document.querySelector(s);
      if (el && el.offsetParent !== null && el.getBoundingClientRect().width > 0) return el;
    }
    return null;
  }

  function build() {
    root = document.createElement("div");
    root.className = "tut";
    root.setAttribute("role", "dialog");
    root.setAttribute("aria-modal", "true");
    root.setAttribute("aria-label", tx("튜토리얼", "Tutorial"));
    root.innerHTML = `<div class="tut-block"></div><div class="tut-spot" aria-hidden="true"></div>` +
      `<div class="tut-card"><img class="tut-guide" alt=""><div class="tut-bubble">` +
      `<div class="tut-top"><b class="tut-title"></b><span class="tut-count mono"></span></div>` +
      `<div class="tut-body"></div>` +
      `<div class="tut-nav"><button type="button" class="ghost tiny tut-skip">${tx("건너뛰기", "Skip")}</button>` +
      `<span class="tut-dots"></span>` +
      `<button type="button" class="ghost tut-prev">${tx("이전", "Back")}</button><button type="button" class="primary tut-next">${tx("다음", "Next")}</button></div>` +
      `</div></div>`;
    document.body.appendChild(root);
    root.querySelector(".tut-next").addEventListener("click", () => go(idx + 1));
    root.querySelector(".tut-prev").addEventListener("click", () => go(idx - 1));
    root.querySelector(".tut-skip").addEventListener("click", finish);
    root.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") { ev.preventDefault(); finish(); }
      else if (ev.key === "ArrowRight") { ev.preventDefault(); go(idx + 1); }
      else if (ev.key === "ArrowLeft") { ev.preventDefault(); go(idx - 1); }
      ev.stopPropagation();
    });
  }

  function go(i) {
    if (i >= steps.length) return finish();
    idx = Math.max(0, i);
    const s = steps[idx], f = facts();
    const el = found(s.sel);
    if (el) el.scrollIntoView({ block: "nearest", inline: "nearest" });
    root.querySelector(".tut-guide").src = IMG(s.img);
    root.querySelector(".tut-title").textContent = typeof s.title === "function" ? s.title(f) : s.title;
    root.querySelector(".tut-count").textContent = `${idx + 1} / ${steps.length}`;
    root.querySelector(".tut-card").classList.toggle("wide", !!s.wide);
    root.querySelector(".tut-card").classList.toggle("pic", !!s.pic);
    root.querySelector(".tut-body").innerHTML = (s.art ? `<img class="tut-art" src="assets/games/${s.art}.svg" alt="">` : "") + s.body(f);
    root.querySelector(".tut-dots").innerHTML = steps.map((_, j) => `<i class="${j === idx ? "on" : j < idx ? "done" : ""}"></i>`).join("");
    root.querySelector(".tut-prev").disabled = idx === 0;
    root.querySelector(".tut-next").textContent = idx === steps.length - 1 && mode !== "squid" ? tx("시작하기", "Start") : tx("다음", "Next");
    root.querySelector(".tut-prev").textContent = tx("이전", "Back");
    root.querySelector(".tut-skip").textContent = tx("건너뛰기", "Skip");
    root.setAttribute("aria-label", tx("튜토리얼", "Tutorial"));
    root.querySelector(".tut-card").classList.remove("in");
    void root.offsetWidth;  // restart the bubble's entrance
    root.querySelector(".tut-card").classList.add("in");
    place();
    root.querySelector(".tut-next").focus({ preventScroll: true });
  }

  // light the step's part and put the guide + bubble beside it (right, left, below, above; else over its bottom)
  function place() {
    if (!root) return;
    const s = steps[idx], el = found(s.sel), spot = root.querySelector(".tut-spot"), card = root.querySelector(".tut-card");
    const z = parseFloat(getComputedStyle(document.documentElement).zoom) || 1;  // the page's zoom (styles.css): the window and the part are measured on the screen
    const vw = window.innerWidth / z, vh = window.innerHeight / z, pad = 8, gap = 14, m = 12;
    const cw = card.offsetWidth, ch = card.offsetHeight;
    root.classList.toggle("centred", !el);
    if (!el) {
      spot.style.cssText = "";
      card.style.left = `${Math.max(m, (vw - cw) / 2)}px`;
      card.style.top = `${Math.max(m, (vh - ch) / 2)}px`;
      return;
    }
    const s0 = el.getBoundingClientRect(), r = { left: s0.left / z, top: s0.top / z, right: s0.right / z, bottom: s0.bottom / z };
    const x = Math.max(4, r.left - pad), y = Math.max(4, r.top - pad);
    const w = Math.min(vw - 8, r.right + pad) - x, h = Math.min(vh - 8, r.bottom + pad) - y;
    spot.style.cssText = `left:${x}px;top:${y}px;width:${w}px;height:${h}px`;
    const fits = [
      [x + w + gap, Math.min(Math.max(m, y), vh - ch - m), vw - (x + w + gap) >= cw + m],
      [x - gap - cw, Math.min(Math.max(m, y), vh - ch - m), x - gap - cw >= m],
      [Math.min(Math.max(m, x), vw - cw - m), y + h + gap, vh - (y + h + gap) >= ch + m],
      [Math.min(Math.max(m, x), vw - cw - m), y - gap - ch, y - gap - ch >= m],
    ].find((p) => p[2]) || [Math.max(m, (vw - cw) / 2), Math.max(m, vh - ch - m)];
    card.style.left = `${Math.round(fits[0])}px`;
    card.style.top = `${Math.round(fits[1])}px`;
  }
  function loop() { place(); raf = requestAnimationFrame(loop); }  // the screen re-renders every poll: follow the part

  /** mode "tour" (default): the session's part then the game's; "squid": the session's part; "game": the game's. */
  function start(getFacts, done, how) {
    if (root) return;
    if (getFacts) facts = getFacts;
    const f = facts();
    mode = how || "tour";
    steps = makeSteps(f);
    onDone = done || null;
    key = doneKey(f);
    if (mode !== "game") shownThisPage.add(key);
    prevFocus = document.activeElement;
    build();
    document.documentElement.classList.add("tut-on");
    go(0);
    raf = requestAnimationFrame(loop);
  }
  function makeSteps(f) {
    if (cards(f)) {
      const x = { ...f, login: loginHTML(), stagesSay: stagesSay(f.exp && f.exp.stages) }, session = () => window.TutorialCards.session(x).map(told(x)), game = () => window.TutorialCards.game(x).map(told(x));
      return mode === "squid" ? session() : mode === "game" ? game() : [...session(), ...game()];
    }
    return mode === "squid" ? [...STEPS, ...expSteps(f)] : mode === "game" ? [...gameSteps(f), BYE] : [...STEPS, ...expSteps(f), ...gameSteps(f), BYE];
  }
  const told = (x) => (s) => ({ ...s, title: () => s.title(x), body: () => s.body(x) });  // a card tells the facts its part was opened with
  function finish() {
    cancelAnimationFrame(raf);
    if (root) root.remove();
    root = null;
    document.documentElement.classList.remove("tut-on");
    if (mode !== "game") { try { localStorage.setItem(key, "1"); } catch { /* private window: it shows again next time */ } }
    if (prevFocus && prevFocus.focus) prevFocus.focus({ preventScroll: true });
    const cb = onDone;
    onDone = null;
    if (cb) cb();
  }
  function seen(k) { try { return localStorage.getItem(k) === "1"; } catch { return false; } }

  window.ArenaTutorial = {
    active: () => !!root,
    seen: (f) => shownThisPage.has(doneKey(f)) || seen(doneKey(f)),  // the session's part for a room with these facts: seen in this browser, or already started on this page
    start,
  };
  window.addEventListener("resize", () => { if (root) place(); });
  // the site's KO / EN switch: the open step again in the new language (the game's step titles are made with the steps)
  window.addEventListener("site-lang", () => { if (root) { steps = makeSteps(facts()); go(idx); } });
})();
