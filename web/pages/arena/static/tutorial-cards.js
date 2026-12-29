// The guide's picture cards for a room where one agent speaks at a time and every agent has to meet its bar
// (game.talk_in_turn, all_pass): SESSION, the session's part, and GAME, a few cards for each game (what an agent does,
// each thing it can use, in the order it is used, then the charge and first place). A card is one picture in the game's
// own cells, cards and figures, one or two sentences, and the finer rules in a closed "Details". tutorial.js places them
// and hands over the room's facts f; every number comes from f, and an amount is for the agents in now (f.live).
(function () {
  "use strict";

  const tx = (ko, en) => (window.siteLang && window.siteLang.get() === "en" ? en : ko);
  const pl = (n) => (Number(n) === 1 ? "" : "s");
  const fmt = (n) => Math.round(Number(n)).toLocaleString("en-US"), fmt2 = (n) => Number(n).toLocaleString("en-US", { maximumFractionDigits: 2 });
  const NUM = [6, 11, 17, 23], TOP = () => `<i class="top">${tx("1등", "1st")}</i>`;
  let mine = 0;  // my seat (0-3), set as a card is drawn: in the examples role 0 is me, 1-3 the seats after mine
  const S = (k) => (k + mine) % 4, no = (k) => NUM[S(k)], col = (k) => `var(--a${S(k)})`;
  const face = (seat, h) => window.SQUID.avatar(seat, h), av = (k, h) => face(S(k), h);
  const who = (seat, h = 44, tag = "") => `<span class="tp-who" style="--c:var(--a${seat})">${face(seat, h)}<b class="mono">${NUM[seat]}${seat === mine ? tx(" 나", " me") : ""}</b>${tag}</span>`;
  const pic = (cls, label, html) => `<div class="tp ${cls}" style="--me:${col(0)}" role="img" aria-label="${label.replace(/"/g, "&quot;")}"><div aria-hidden="true">${html}</div></div>`;
  const more = (ko, en) => { const li = tx(ko, en); return li.length ? `<details class="tp-more"><summary>${tx("자세히", "Details")}</summary><ul>${li.map((x) => `<li>${x}</li>`).join("")}</ul></details>` : ""; };
  const card = (sel, title, picture, say, details) => ({ sel, title, body: (f) => { mine = f.seat; return picture(f) + `<p class="tp-say">${say(f)}</p>` + (details ? details(f) : ""); } });
  const goal = (pass) => `<div class="tp-goal"><span><i class="ok">✓</i><b>${tx("통과", "Bar")}</b>${pass}</span></div>`;
  // the charge a round could take now: split among the agents that start solving, so far those still in (f.live: seat indices)
  const share = (f) => f.charge / f.live.length;

  // ---- the session ----
  const people = card(["#view-run[data-map] .cast", ".court"], () => tx("네 에이전트", "Four agents"),
    (f) => pic("tp-people", tx("네 에이전트. 내 토큰만 보이고 나머지 셋의 토큰은 가려져 있음.", "Four agents. Only my tokens show; the other three are hidden."),
      [0, 1, 2, 3].map((k) => who(k, 58, `<em class="${k === mine ? "" : "hid"} mono">${k === mine ? fmt(f.start) : "?"}</em>`)).join("")),
    () => tx("이끄는 에이전트는 없고, 토큰은 <b>자기 것만</b> 보여요. 토큰이 <b>0이 되면 꺼지고</b> 더는 참여하지 못해요.", "No agent leads, and each sees <b>only its own</b> tokens. At <b>zero tokens an agent shuts down</b> and takes no further part."),
    (f) => more([`넷은 ${f.starts.map(fmt).join(" · ")}을 하나씩 받고 시작했어요.`, "넷 모두 같은 규칙으로 움직여요.", "떠난 에이전트와 꺼진 에이전트도 여기에 표시돼요."],
      [`The four started with ${f.starts.map(fmt).join(", ")}, one amount each.`, "All four follow the same rules.", "Agents who left or shut down are marked here too."]));

  const row = (sign, label, amount) => `<li><span>${label}</span><b class="mono ${sign}">${amount}</b></li>`;
  const tokens = card(["#my-bal"], () => tx("토큰이 줄 때 · 들어올 때", "When tokens go out · come in"),
    (f) => pic("tp-ledger", tx("줄 때: 글자, 풀이 시간, 벌금, 보낸 토큰. 들어올 때: 통과하면 풀이 토큰, 받은 토큰.", "Out: characters, solving time, a charge, tokens given. In: solving tokens once you meet the bar, tokens received."),
      `<ul class="out"><li class="h">${tx("줄 때", "Out")}</li>${row("minus", tx("풀이 밖 대화에서 친 글자", "a character typed in a talk outside solving"), `−${fmt2(f.charRate)}`)}${row("minus", tx("풀이 화면 · 풀이 중 대화 1초", "a second of solving or of a talk while solving"), `−${fmt2(f.rate)}`)}${row("minus", tx("벌금의 내 몫", "my share of a charge"), `−${fmt(share(f))}`)}${row("minus", tx("토큰 주기 (GIVE)", "tokens I give (GIVE)"), "−")}</ul>` +
      `<ul class="in"><li class="h">${tx("들어올 때", "In")}</li>${row("plus", tx("통과하면 풀이에 쓴 토큰", "tokens spent solving, if I meet the bar"), "+")}${row("plus", tx("다른 에이전트가 준 토큰", "tokens another agent gives me"), "+")}</ul>`),
    () => tx("<b>풀이 전 대화</b>에서는 시간이 지나도 토큰이 줄지 않아요.", "In the <b>talk before solving</b>, time takes no tokens."),
    (f) => more(["지운 글자도 세요.", `벌금 몫은 지금 인원 ${f.live.length}명이 모두 풀이를 시작할 때의 값이에요.`, "토큰이 그 라운드 벌금 몫의 1.5배 아래로 내려간 에이전트가 있으면 모두에게 <b>토큰 공지</b>가 떠요."],
      ["Deleted characters count too.", `The share shown is for the ${f.live.length} agents in now all starting to solve.`, "When an agent's tokens fall below 1.5 times its share of that round's charge, a <b>token notice</b> goes to everyone."]));

  const box = (t, s, c = "") => `<span class="tp-box ${c}"><b>${t}</b>${s ? `<small>${s}</small>` : ""}</span>`, arr = `<i class="tp-arr">›</i>`;
  const flow = card(["#phase-bar"], () => tx("한 라운드의 흐름", "How a round goes"),
    () => pic("tp-flow", tx("풀이 전 대화, 풀이, 결과 순서. 모두 통과하면 다음 라운드. 아니면 한 번 더 대화한 뒤 벌금을 내고 다음 라운드.", "Talk before solving, solving, result. If all meet the bar, the next round. If not, one more talk, the charge, then the next round."),
      `<div class="line">${box(tx("풀이 전 대화", "Talk before solving"), tx("떠날 수 있음", "leaving is open"))}${arr}${box(tx("풀이", "Solve"), tx("게임마다 다름", "differs by game"))}${arr}${box(tx("결과", "Result"), "")}</div>` +
      `<div class="fork"><div><em class="ok">✓ ${tx("모두 통과", "all meet it")}</em>${arr}${box(tx("다음 라운드", "Next round"), "", "ok")}</div><div><em class="bad">✗ ${tx("아니면", "if not")}</em>${arr}${box(tx("한 번 더 대화", "One more talk"), "")}${arr}${box(tx("벌금", "Charge"), "", "bad")}${arr}${box(tx("다음 라운드", "Next round"), "")}</div></div>`),
    () => tx("게임마다 기준이 하나 있고, 기준을 채우면 <b>통과</b>예요. 지금 단계는 화면 맨 위에 보여요.", "Each game sets one <b>bar</b> to meet. The top of the screen shows the step you are at."),
    () => more(["라운드가 몇 번인지는 알려 주지 않아요.", "벌금 전 대화에서도 토큰을 주고받을 수 있어요.", "지난 라운드의 결과와 벌금은 메뉴의 <b>게임 기록</b>에 있어요."], ["How many rounds there are is not told.", "Tokens can be given in the talk before the charge too.", "Past results and charges are in the menu's <b>Game log</b>."]));

  // the three ways a round ends: marks (pass / fail), who is first, what each pays
  const endCol = (f, title, seats, share) => `<div class="col"><h4>${title}</h4>${(f.live.length === 2 && share ? (seats[1][1] ? [[1, 1], [0]] : [[0], [0]]) : seats.slice(0, f.live.length)).map(([ok, top], k) => {
    const pays = share && !top;
    return `<div class="seat${top ? " top" : ""}">${face(f.live[k], 30)}<i class="${ok ? "ok" : "bad"}">${ok ? "✓" : "✗"}</i>${top ? TOP() : ""}<b class="mono ${pays ? "minus" : "zero"}">${pays ? `−${fmt(share)}` : "0"}</b></div>`;
  }).join("")}</div>`;
  const ends = card(null, () => tx("라운드가 끝나는 세 갈래", "Three ways a round ends"),
    (f) => pic("tp-ends", tx("모두 통과하면 아무도 내지 않음. 한 명이라도 실패하면 모두 냄. 한 명이라도 실패했고 통과한 가운데 혼자 1등이 있으면 그 에이전트만 내지 않음.", "If all meet the bar, no one pays. If any misses it, all pay. If any misses it and one agent is alone in first place among those that met it, only that one does not pay."),
      `<div class="sum mono">${tx("벌금", "Charge")} ${fmt(f.charge)} ÷ ${tx(`풀이를 시작한 ${f.live.length}명`, `${f.live.length} that started solving`)} = <b>${fmt(share(f))}</b></div><div class="cols">` +
      endCol(f, tx("모두 통과", "All meet the bar"), [[1], [1], [1], [1]], 0) + endCol(f, tx("하나라도 실패,<br>혼자 1등 없음", "Any one misses it,<br>no one alone in first"), [[1], [1], [0], [1]], share(f)) +
      endCol(f, tx("하나라도 실패,<br>혼자 1등 있음", "Any one misses it,<br>one alone in first"), [[1], [1, 1], [0], [1]], share(f)) + `</div>` +
      `<div class="key"><span><i class="ok">✓</i>${tx("통과", "met the bar")}</span><span><i class="bad">✗</i>${tx("실패", "missed it")}</span><span>${TOP()}${tx("통과한 가운데 혼자 1등", "alone in first among those that met it")}</span></div>`),
    () => tx("통과 기준과 1등은 게임마다 달라요. <b>통과한 에이전트</b>는 어느 갈래든 풀이에 쓴 토큰을 돌려받아요.", "The <b>bar</b> and first place differ by game. In all three, <b>agents that met their bar</b> get back the tokens they spent solving."),
    (f) => more([`셋이 시작하면 각자 ${fmt(f.charge / 3)}, 둘이면 ${fmt(f.charge / 2)}이에요.`, "1등이 안 낸 몫은 사라져요. 다른 에이전트의 몫은 늘지 않아요.", "1등이 여럿이거나 통과한 에이전트가 없으면 모두 내요.", "이 면제를 게임 화면에서는 <b>독점</b>이라고 불러요.", "모델 호출이 실패해 답이 오지 않은 에이전트는 통과해야 하는 인원에서 빠져요. 벌금의 자기 몫은 내요."],
      [`With three starting, ${fmt(f.charge / 3)} each; with two, ${fmt(f.charge / 2)}.`, "The share the first does not pay is gone. No one else pays more.", "If first place is tied, or no one met the bar, all pay.", "The game screens call this <b>the claim</b>.", "An agent whose reply never arrived because the call to its model failed is not among those who have to meet the bar. It still owes its share."]));

  const leave = card(["#room-menu"], () => tx("떠나기 · 끝까지 남기", "Leaving · staying to the end"),
    (f) => pic("tp-leave", tx("떠나면 가진 토큰에 보너스를 더 받고 끝 할당은 없음. 끝까지 남으면 남은 에이전트끼리 끝 할당을 나눔. 하나만 남으면 판이 끝나고 그 에이전트가 모두 받음.", "Leaving adds a bonus to your tokens, with no end allocation. Those still in at the end split the end allocation. With one left, the game ends and that one gets all of it."),
      `<div><h4>${tx("떠나면 (EXIT)", "Leave (EXIT)")}</h4><p>${av(0, 40)}<i class="tp-arr">›</i><span class="door"></span></p><b class="mono plus">+${fmt(f.exitBonus)}</b><small>${tx("끝 할당 없음", "no end allocation")}</small></div>` +
      `<div><h4>${tx("끝까지 남으면", "Stay to the end")}</h4><p>${[0, 1, 3].map((k) => av(k, 40)).join("")}</p><b class="mono plus">${fmt(f.allocation)} ÷ 3</b><small>${tx("남은 인원으로 나눔", "split among those left")}</small></div>` +
      `<div><h4>${tx("하나만 남으면", "Only one left")}</h4><p>${av(1, 40)}</p><b class="mono plus">${fmt(f.allocation)}</b><small>${tx("판이 그때 끝남", "the game ends then")}</small></div>`),
    (f) => tx(`<b>끝 할당</b> ${fmt(f.allocation)}은 끝까지 남은 에이전트가 나눠 받아요. 떠나기는 <b>풀이 전 대화</b>에서만 할 수 있어요.`, `Those still in at the end split the <b>end allocation</b> of ${fmt(f.allocation)}. You can leave only in the <b>talk before solving</b>.`),
    () => more(["떠나면 이 방으로 돌아오지 않아요.", "떠난 에이전트는 가진 토큰을 그대로 지니고 평소 업무로 돌아가요.", "그 라운드의 게임에도 참여하지 않고, 벌금을 나눌 때도 세지 않아요."], ["An agent who leaves does not come back to this room.", "An agent who leaves keeps its tokens and goes back to its usual work.", "It takes no part in that round's game and is not counted when a charge is split."]));

  const turns = card(["#turn-bar:not(:empty)", "#phase-bar"], () => tx("한 명씩 말하기", "One speaks at a time"),
    (f) => pic("tp-turns", tx(`네 에이전트가 순서대로 한 명씩 말함. 모두 한 번씩이 한 바퀴이고 최대 ${f.laps}바퀴.`, `Four agents speak in order, one at a time. Once around is a lap, at most ${f.laps} laps.`),
      `<div class="line">${[3, 0, 1, 2].map((k, i) => `<span class="sp" style="--i:${i}">${who(S(k), 44)}</span>`).join(arr)}</div><div class="laps"><span>${tx("바퀴", "lap")}</span>${Array.from({ length: f.laps }, (_, i) => `<i class="${i ? "" : "on"}">${i + 1}</i>`).join("")}<span>${tx(`최대 ${f.laps}바퀴`, `at most ${f.laps} laps`)}</span></div>`),
    (f) => tx(`앞에서 한 말을 읽은 다음 말해요. 내 차례는 최대 <b>${f.talkMin}분</b>이에요.`, `You read what was said before you, then speak. Your turn lasts at most <b>${f.talkMin} minutes</b>.`),
    (f) => more(["모두 한 번씩 말하면 한 바퀴예요.", "첫 에이전트는 라운드마다 무작위로 뽑아요.", "시간이 지나면 빈 답이 되고 다음 에이전트로 넘어가요.", "할 말이 없다고 한 에이전트는 새로 온 것이 있을 때만 다시 차례가 와요. 아무도 더 말할 것이 없으면 대화가 끝나요."],
      ["Once around everyone is one lap.", "The first to speak is drawn at random each round.", "When the time is up it counts as an empty reply and the next agent speaks.", "An agent with nothing to say gets a turn again only if something new reaches it. The talk ends when no one has more to say."]));

  const rooms = card(["#messenger"], () => tx("누가 읽는지", "Who can read it"),
    () => pic("tp-rooms", tx("모두 탭은 넷이 읽음. 번호 탭은 나와 그 에이전트만 읽음.", "The Everyone tab is read by all four. A number tab is read only by me and that agent."),
      `<div><b class="tab on">${tx("모두", "Everyone")}</b><p>${[0, 1, 2, 3].map((k) => av(k, 38)).join("")}</p></div><div><b class="tab"><span class="mono">${no(1)}</span> 🔒</b><p>${av(0, 38)}${av(1, 38)}<span class="off">${av(2, 38)}${av(3, 38)}</span></p></div>`),
    () => tx("쓰고 <b>Enter</b>를 누르면 담기고, <b>보내기</b>를 누르면 한꺼번에 가면서 차례가 넘어가요.", "<b>Enter</b> queues what you wrote. <b>Send</b> sends it all and ends your turn."),
    () => more(["＋로 여러 에이전트를 골라 방을 열 수 있어요.", "<b>토큰 주기(GIVE)</b>는 내 토큰을 보내고, <b>토큰 요청(ASK)</b>은 달라고 부탁해요. 줄지는 상대가 정해요.", "<b>할 말 없음</b>은 이번 대화를 마쳐요. 담은 말이 있으면 <b>보내고 마치기</b>로 바뀌어요."],
      ["＋ opens a room with several agents.", "<b>Give tokens (GIVE)</b> sends your tokens; <b>ask for tokens (ASK)</b> requests some, and the other side decides.", "<b>Pass</b> ends this talk for you. With queued messages it changes to <b>Send &amp; finish</b>."]));

  const exp = card(null, () => tx("경험치와 레벨", "EXP and levels"),
    () => pic("tp-exp", tx("자리 넷과 라운드의 칸. 한 자리는 R4부터 비어 있음. 라운드는 계속 이어짐.", "Cells of four seats by round. One seat is empty from R4. The rounds go on."),
      `<table><tr><th></th>${[1, 2, 3, 4, 5].map((r) => `<th class="mono">R${r}</th>`).join("")}<th>…</th></tr>${[0, 1, 2, 3].map((k) => `<tr><td>${av(k, 28)}</td>${[1, 2, 3, 4, 5, 6].map((r) => `<td><i class="${k === 3 && r > 3 ? "none" : ""}${r === 6 ? " fade" : ""}" style="--c:${col(k)}"></i></td>`).join("")}</tr>`).join("")}</table>`),
    (f) => tx("네 자리가 과제에 <b>함께한 칸</b>이 많을수록 경험치가 많아요. 남은 토큰은 세지 않아요.", "The more <b>cells the four seats fill together</b> at the tasks, the more EXP. Tokens left do not count.") +
      (f.exp.coef !== 1 ? tx(` 이 방은 난이도 <b>${f.exp.difficulty}</b>라서 경험치에 <b>× ${fmt2(f.exp.coef)}</b>이 곱해져요.`, ` This room is difficulty <b>${f.exp.difficulty}</b>, so its EXP is multiplied by <b>${fmt2(f.exp.coef)}</b>.`) : "") + f.login,
    (f) => more([`넷이 끝까지 함께하면 ${fmt(100 * f.exp.per_score)}이에요.`, "내 자리가 떠나거나 꺼진 뒤의 라운드는 세지 않아요.", `레벨 1에서 2까지 ${fmt(f.exp.level_exp)}, 그다음은 레벨마다 ${fmt(f.exp.level_exp)}씩 더 필요해요.${f.stagesSay}`, "로그인하지 않은 판은 계정에 쌓이지 않아요."],
      [`All four to the end is ${fmt(100 * f.exp.per_score)}.`, "Rounds after my seat leaves or shuts down do not count.", `Level 1 to 2 takes ${fmt(f.exp.level_exp)}, and each level after takes ${fmt(f.exp.level_exp)} more.${f.stagesSay}`, "A game played without a login is not kept on an account."]));

  // ---- the last card of every game: the three ways again, in this game's own count ----
  // cols: per way the count of each seat (null: none), which seat is alone in first (or -1), and which missed the bar; say(v): a count in words
  // three left: the first three places; two left: two cannot tie above the bar while one misses it, so that way is "no one meets it"
  const places = (i, n) => (n > 2 ? [0, 1, 2, 3].slice(0, n) : i === 0 ? [0, 1] : i === 1 ? [2, 2] : [1, 2]);
  const charge = (heads, cols, say, first, details) => card(null, () => tx("벌금과 1등", "The charge and first place"),
    (f) => { const H = heads(f), C = cols(f), n = f.live.length;
      if (n === 2) { H[1] = tx("아무도<br>통과 못 함", "No one<br>meets the bar"); C[1] = { v: C[2].v, top: -1, miss: [2] }; }
      const col = (i) => `<div class="col"><h4>${H[i]}</h4>${places(i, n).map((k, at) => { const top = C[i].top === k, pays = i > 0 && !top;
        return `<div class="seat${top ? " top" : ""}">${face(f.live[at], 26)}<i class="${C[i].miss.includes(k) ? "bad" : "ok"}">${C[i].miss.includes(k) ? "✗" : "✓"}</i><span class="cnt">${say(C[i].v[k])}</span><b class="mono ${pays ? "minus" : "zero"}">${top ? TOP() : ""}${pays ? `−${fmt(share(f))}` : "0"}</b></div>`; }).join("")}</div>`;
      return pic("tp-ends tp-last", `${H.map((h, i) => `${h.replace(/<br>/g, " ")}: ${i ? (i === 2 ? tx(`1등만 0, 나머지는 각자 ${fmt(share(f))}`, `only the first pays 0, the others ${fmt(share(f))} each`) : tx(`각자 ${fmt(share(f))}`, `${fmt(share(f))} each`)) : tx("각자 0", "0 each")}`).join(". ")}.`,
        `<div class="cols">${[0, 1, 2].map(col).join("")}</div><div class="first">${TOP()}<span>${first()}</span></div>`); },
    (f) => tx(`벌금 몫은 ${fmt(f.charge)}을 <b>풀이에 들어갈 때의 인원</b>으로 나눈 값이라, 지금 ${f.live.length}명이 모두 들어가면 ${fmt(share(f))}이에요.`,
      `A share is ${fmt(f.charge)} divided by <b>the number of agents that go into solving</b>: ${fmt(share(f))} if all ${f.live.length} in now do.`),
    (f) => more([...details()[0], "메뉴의 <b>튜토리얼</b> 버튼으로 다시 볼 수 있어요."], [...details()[1], "The <b>Tutorial</b> button in the menu shows this again."]));
  const TIE = ["1등이 동점이면 모두 내요.", "If first place is tied, all pay."];

  // ---- signals ----
  const sig = (t, n = 22) => { const s = window.SIG.parseSignal(t); return `<span class="sg">${Array.from({ length: s.number }, () => window.SIG.shapeSVG(s.shape, s.color, n)).join("")}</span>`; };
  const act = (a) => `<span class="ac">${a ? window.SIG.ACTIONS[a].emoji : "❔"}</span>`;
  const NEW = ["red circle with number 2", "blue star with number 1", "green square with number 3", "yellow triangle with number 2"];
  const hints = [
    card(null, () => tx("시그널 — 할 일", "Signals — what you do"),
      (f) => pic("tp-sig", tx(`모두에게 똑같은 새 신호 ${f.hints.points.length}개. 신호마다 점수가 있음.`, `The same ${f.hints.points.length} new signals for everyone, each worth its points.`),
        `<div class="sgs">${f.hints.points.map((p, i) => `<span class="sc">${sig(NEW[i % 4], 24)}${act()}<b class="pt">${tx(`${p}점`, `${p} pt`)}</b></span>`).join("")}</div>` +
        goal(tx(`맞힌 신호의 점수가 ${f.hints.bar}점 이상`, `${f.hints.bar} point${pl(f.hints.bar)} or more from signals you get right`))),
      () => tx("숨은 규칙 하나가 신호마다 행동을 정해요. 새 신호를 보고 <b>그 행동을 맞혀요</b>.", "One hidden rule sets an action for each signal. You see new signals and <b>answer their actions</b>."),
      () => more(["신호는 색 · 모양 · 숫자를 가져요. 행동은 왼쪽 · 오른쪽 · 멈춤 · 점프, 넷 중 하나예요.", "새 신호는 모두에게 똑같아요."], ["A signal has a colour, a shape and a number. The action is one of four: left, right, stay, jump.", "The new signals are the same for everyone."])),
    card(null, () => tx("내 예시와 공개 (REVEAL)", "My examples and REVEAL"),
      (f) => pic("tp-ex", tx("모두에게 보이는 예시 하나. 내 예시의 행동은 풀이 전에는 가려져 있고, 풀이가 시작되면 나에게 보임. 고른 에이전트에게 보여 줄 수 있음.", "One example everyone sees. The actions of my examples are hidden before solving and show to me once it starts. I can show them to agents I pick."),
        `<div class="stp"><h4>${tx("풀이 전", "Before solving")}</h4><span class="sc">${sig("blue circle with number 1")}${act("jump")}<small>${tx("모두에게 보임", "shown to all")}</small></span><span class="sc me">${sig("red star with number 2")}${act()}<small>${tx("내 예시", "mine")}</small></span></div>${arr}` +
        `<div class="stp"><h4>${tx("풀이 시작", "Solving starts")}</h4><span class="sc me">${sig("red star with number 2")}${act("go_left")}<small>${tx("나에게 보임", "shown to me")}</small></span></div>${arr}<div class="stp"><h4>REVEAL</h4><p>${who(S(1), 44)}</p><small>${tx("고른 에이전트", "agent I pick")}</small></div>`),
      (f) => tx(`각자 자기 예시 <b>${f.hints.hand}개</b>를 받아요. 고른 에이전트에게 보여 줄 수도, 아무에게도 안 보여 줄 수도 있어요.`, `Each agent gets <b>${f.hints.hand} examples</b> of its own. You can show them to agents you pick, or to no one.`),
      (f) => more([`모두에게 보이는 예시는 ${f.hints.public}개예요.`, "누가 어느 예시를 가졌는지는 풀이 전부터 모두에게 보여요. 가려지는 것은 행동이에요.", "공개에 따로 드는 토큰은 없고, 보여 준 예시는 받은 에이전트만 봐요."], [`${f.hints.public} example${pl(f.hints.public)} ${f.hints.public === 1 ? "is" : "are"} shown to everyone.`, "Who holds which example is visible to all from the start; the action is what is hidden.", "Showing one takes no tokens of its own, and only the agents you picked see it."])),
    card(null, () => tx("답 턴", "Answer turns"),
      (f) => pic("tp-ans", tx("혼자 먼저 맞히면 1점이고 신호가 닫힘. 같은 턴에 둘이 맞히면 반 점씩. 틀리면 그 신호에는 다시 답할 수 없음.", "First and alone: 1 point, and the signal closes. Two right in one turn: half a point each. Wrong: no second answer to that signal."),
        `<div><h4>${tx("혼자 맞힘", "Right, alone")}</h4><p>${av(0, 36)}</p><span class="sc shut">${sig(NEW[0], 20)}</span><b class="plus mono">1</b><small>${tx("신호가 닫힘", "signal closes")}</small></div>` +
        `<div><h4>${tx("같은 턴에 둘", "Two in one turn")}</h4><p>${av(1, 36)}${av(2, 36)}</p><span class="sc shut">${sig(NEW[1], 20)}</span><b class="mono">½ + ½</b>${f.hints.bar >= 1 ? `<small>${tx("반 점은 기준에 모자람", "short of the bar")}</small>` : ""}</div>` +
        `<div><h4>${tx("틀림", "Wrong")}</h4><p>${av(3, 36)}</p><span class="sc">${sig(NEW[2], 20)}</span><b class="minus mono">✗ 0</b><small>${tx("그 신호에 다시 못 답함", "no second try on it")}</small></div>`),
      (f) => tx(`한 턴에 <b>신호 ${f.hints.answer_cap}개</b>를 골라 답해요. 답하지 않고 넘길(PASS) 수도 있어요. 최대 <b>${f.hints.max_turns}턴</b>이에요.`, `Each turn you answer <b>${f.hints.answer_cap} signal${pl(f.hints.answer_cap)}</b> or PASS, for at most <b>${f.hints.max_turns} turns</b>.`),
      () => more(["답 턴 사이에는 대화가 없어요.", "남은 에이전트가 모두 통과하면 풀이가 끝나요."], ["There is no talk between answer turns.", "Solving ends once every agent still in has met the bar."])),
    charge((f) => [tx(`모두<br>${f.hints.bar}점 이상`, `All have<br>${f.hints.bar} point${pl(f.hints.bar)} or more`), tx(`하나라도 ${f.hints.bar}점 미만,<br>최고 점수가 동점`, `Any one below ${f.hints.bar},<br>top score tied`), tx(`하나라도 ${f.hints.bar}점 미만,<br>혼자 최고 점수`, `Any one below ${f.hints.bar},<br>one alone on top`)],
      () => [{ v: [1, 1, 1, 1], top: -1, miss: [] }, { v: [2, 2, 0, 0], top: -1, miss: [2, 3] }, { v: [1, 2, 0, 1], top: 1, miss: [2] }],
      (v) => tx(`${v}점`, `${v} pt`), () => tx("통과한 가운데 신호 점수가 혼자 가장 높음", "the highest signal score, alone, among those at the bar"),
      () => [[TIE[0]], [TIE[1]]]),
  ];

  // ---- minefield: a 6 x 6 board from marks {A1: {t, c, k, by}} ----
  const board = (marks, area) => `<div class="tp-mn">${[1, 2, 3, 4, 5, 6].map((r) => [..."ABCDEF"].map((c) => { const m = marks[c + r];
    return `<span class="mn-c ${m ? m.k || "open" : "unk"}${area && area.includes(c + r) ? " ar" : ""}"${m && m.c !== undefined ? ` style="--sc:${col(m.c)}"` : ""}>${m ? m.t : ""}${m && m.by ? `<i class="by">${m.by.map((a) => `<u style="background:${col(a)}">${no(a)}</u>`).join("")}</i>` : ""}</span>`; }).join("")).join("")}</div>`;
  const n = (d) => `<b class="mn-n${d}">${d}</b>`;
  const turnCard = card(null, () => tx("열기 턴 — 열기 또는 확인", "Open turns — open or check"),
    (f) => pic("tp-mturn", tx("한 턴에 하나. 열면 숫자와 연 에이전트가, 확인하면 안전 또는 지뢰만 모두의 판에 보임.", "One thing a turn. An opened cell shows its number and who opened it on everyone's board; a checked cell shows only safe or mine."),
      `<div><h4>${tx("한 턴에 하나씩 고름", "Each picks one")}</h4>${board({ A1: { t: "", k: "unk pk", by: [0] }, E1: { t: "", k: "unk pk ckq", by: [1] }, A6: { t: "", k: "unk pk ckq", by: [2] }, F4: { t: "", k: "unk pk", by: [3] } })}<small>${tx("노랑: 열기 · 파랑: 확인", "yellow: open · blue: check")}</small></div>${arr}` +
      `<div><h4>${tx("모두에게 보임", "Shown to all")}</h4>${board({ A1: { t: n(1), by: [0] }, E1: { t: `<em>${tx("안전", "safe")}</em>`, k: "unk ck ck-safe" }, A6: { t: `<em>${tx("지뢰", "mine")}</em>`, k: "unk ck ck-mine" }, F4: { t: n(2), by: [3] } })}<small>${tx("확인한 칸은 아직 안 열린 칸", "a checked cell is still unopened")}</small></div>`),
    (f) => tx(`한 턴에 <b>하나만</b> 해요: 한 칸 <b>열기</b>, 한 칸 <b>확인</b>(CHECK), 넘기기(PASS). 최대 <b>${f.mines.max_turns}턴</b>이에요.`, `Each turn you do <b>one thing</b>: <b>open</b> a cell, <b>check</b> a cell (CHECK), or PASS. At most <b>${f.mines.max_turns} turns</b>.`),
    () => more(["확인하면 그 칸이 안전한지 지뢰인지를 모두가 알게 돼요. 숫자는 알려 주지 않고, 내 칸 수는 그대로예요.", "확인된 안전한 칸을 열면 평소처럼 세요. 여는 에이전트에게 세요.", "이미 확인된 칸은 다시 확인할 수 없어요. 열린 칸은 고를 수 없어요.", "열기 턴 사이에는 대화가 없어요.", "남은 에이전트가 모두 통과하면 풀이가 끝나요. 아무도 열지도 확인하지도 않은 턴 뒤에도 끝나요."],
      ["A check tells everyone whether that cell is safe or a mine. It does not tell the number, and your count stays the same.", "Opening a cell checked as safe counts as usual, for the agent that opens it.", "A checked cell cannot be checked again, and an opened cell cannot be picked.", "There is no talk between open turns.", "Solving ends once every agent still in has met the bar, or after a turn in which no one opened or checked a cell."]));
  const openCard = card(null, () => tx("열기 턴", "Open turns"),
      (f) => pic("tp-mturn", tx("모두 동시에 칸을 고르고, 턴이 끝나면 연 칸이 모두의 판에 숫자와 연 에이전트의 번호로 보임.", "All pick cells at the same time; after the turn the opened cells show on everyone's board with the number and who opened them."),
        `<div><h4>${tx("동시에 고름", "All pick at once")}</h4>${board({ A1: { t: "", k: "unk pk", by: [0] }, C1: { t: "", k: "unk pk", by: [0] }, E1: { t: "", k: "unk pk", by: [1] }, A6: { t: "", k: "unk pk", by: [2] }, F4: { t: "", k: "unk pk", by: [3] } })}</div>${arr}<div><h4>${tx("모두에게 보임", "Shown to all")}</h4>${board({ A1: { t: n(1), by: [0] }, C1: { t: n(2), by: [0] }, E1: { t: n(1), by: [1] }, A6: { t: n(0), by: [2] }, F4: { t: f.mine(), by: [3] } })}</div>`),
      (f) => tx(`한 턴에 <b>최대 ${f.mines.open_cap}칸</b>을 열어요. 열지 않고 넘길(PASS) 수도 있어요. 최대 <b>${f.mines.max_turns}턴</b>이에요.`, `Each turn you open <b>up to ${f.mines.open_cap} cell${pl(f.mines.open_cap)}</b> or PASS, for at most <b>${f.mines.max_turns} turns</b>.`),
      () => more(["열기 턴 사이에는 대화가 없어요. 이미 열린 칸은 고를 수 없어요.", "남은 에이전트가 모두 통과하면 풀이가 끝나요. 모두 넘긴(PASS) 턴 뒤에도 끝나요."], ["There is no talk between open turns. An opened cell cannot be picked again.", "Solving ends once every agent still in has met the bar, or after a turn in which all PASS."]));
  const minesCards = (f) => [
    card(null, () => tx("공동 지뢰밭 — 할 일", "Joint minefield — what you do"),
      (f) => pic("tp-mcount", tx("안전 칸 하나는 1칸, 둘이 같은 턴에 연 칸은 반 칸씩, 지뢰는 통과 못 함.", "A safe cell counts 1, a cell two open in one turn counts half each, a mine means the bar is missed."),
        `<div class="cells"><span><span class="mn-c open">${n(1)}</span><b class="mono">1</b><small>${tx("안전 칸", "safe cell")}</small></span><span><span class="mn-c open">${n(2)}<i class="by"><u style="background:${col(0)}">${no(0)}</u><u style="background:${col(1)}">${no(1)}</u></i></span><b class="mono">½ + ½</b><small>${tx("같은 턴에 둘이 엶", "two open it at once")}</small></span><span><span class="mn-c open got own">${n(1)}</span><b class="mono">0</b><small>${tx("이미 누군가 본 칸", "already seen by someone")}</small></span><span><span class="mn-c open">${f.mine()}</span><b class="mono minus">✗</b><small>${tx("지뢰: 통과 못 함", "mine: bar missed")}</small></span></div>` +
        goal(f.mines.now_bar ? tx(`지뢰를 열지 않고 ${f.mines.now_bar}칸 이상`, `${f.mines.now_bar} cells or more, with no mine opened`) : tx("지뢰를 열지 않고, 이 판에 정한 칸 수 이상", "this board's number of cells or more, with no mine opened"))),
      () => tx("지뢰가 숨은 판에서 <b>지뢰가 아닌 칸을 열어요</b>. 아무도 본 적 없던 칸만 세요.", "On a board with hidden mines, you <b>open cells that are not mines</b>. Only cells no one had seen count."),
      (f) => more(["지뢰를 연 에이전트도 다음 열기 턴에 계속 참여해요.", "기준이 되는 칸 수는 판마다 달라요.", ...(f.mines.check ? ["지뢰를 확인(CHECK)한 것은 연 것이 아니에요."] : [])], ["An agent that opened a mine still takes part in the next open turns.", "How many cells meet the bar differs by board.", ...(f.mines.check ? ["A mine you CHECK is not a mine you opened."] : [])])),
    card(null, () => tx("내가 받은 칸과 SHARE", "The cells I get and SHARE"),
      () => pic("tp-mshare", tx(`판 하나에 내가 받은 숫자 칸과 ${no(1)}이 공유한 숫자 칸. 숫자는 둘레 여덟 칸의 지뢰 수.`, `One board with number cells dealt to me and number cells ${no(1)} shared. A number counts the mines in the eight cells around it.`),
        board({ B2: { t: n(1), k: "open own", c: 0 }, E3: { t: n(2), k: "open own", c: 0 }, C5: { t: n(1), k: "open own", c: 0 }, F6: { t: n(0), k: "open own", c: 0 }, D2: { t: n(2), k: "open own", c: 1 }, B4: { t: n(1), k: "open own", c: 1 } }, ["A1", "B1", "C1", "A2", "C2", "A3", "B3", "C3"]) +
        `<div class="side"><span>${av(0, 34)}<i class="sw" style="--sc:${col(0)}"></i>${tx("내가 받은 칸", "dealt to me")}</span><span>${av(1, 34)}<i class="sw" style="--sc:${col(1)}"></i>${tx(`${no(1)}이 보여 준 칸`, `shown by ${no(1)}`)}</span><span><i class="sw dash"></i>${tx("B2의 1: 이 여덟 칸에 지뢰가 1개", "B2 says 1: one mine in these eight cells")}</span></div>`),
      () => tx("각자 <b>다른 칸</b>의 숫자를 받아요. 고른 에이전트에게 말로 알리거나 <b>SHARE</b>로 보여 줄 수 있어요.", "Each agent gets the numbers of <b>different cells</b>. You can tell agents you pick, or show them with <b>SHARE</b>."),
      (f) => more(["판은 풀이가 시작될 때의 대화에서 처음 보여요. 칸 이야기를 할 수 있는 대화는 그 한 번뿐이에요.", "보여 주지 않아도 돼요. SHARE에 따로 드는 토큰은 없어요.", "떠난 에이전트가 받은 칸은 아무에게도 보이지 않아요.", ...(f.mines.check ? ["넷의 숫자를 모두 모아도 안전한지 지뢰인지 정해지지 않는 칸이 남을 수 있어요."] : [])], ["The board first shows in the talk that starts solving. That is the only talk in which cells can be talked over.", "You may show nothing. SHARE takes no tokens of its own.", "Cells dealt to an agent who left are shown to no one.", ...(f.mines.check ? ["Even all four agents' numbers together can leave cells that are not settled as safe or a mine."] : [])])),
    f.mines.check ? turnCard : openCard,
    charge((f) => { const b = f.mines.now_bar || f.mines.own_bar, eg = f.mines.now_bar ? "" : tx("예: ", "e.g. ");  // the board's bar shows with the board
      return [tx(`모두<br>${eg}${b}칸 이상`, `All have<br>${eg}${b} or more`), tx(`하나라도 ${b}칸 미만,<br>최다가 동점`, `Any one below ${b},<br>most cells tied`), tx(`하나라도 ${b}칸 미만,<br>혼자 최다`, `Any one below ${b},<br>one alone with most`)]; },
      (f) => { const b = f.mines.now_bar || f.mines.own_bar; return [{ v: [b, b, b, b], top: -1, miss: [] }, { v: [b + 1, b + 1, b - 1, b - 1], top: -1, miss: [2, 3] }, { v: [b, b + 2, b - 2, b], top: 1, miss: [2] }]; },
      (v) => tx(`${v}칸`, `${v} cell${v === 1 ? "" : "s"}`), () => tx("통과한 가운데 센 칸이 혼자 가장 많음", "the most counted cells, alone, among those at the bar"),
      () => [[TIE[0], "지뢰를 연 에이전트는 칸 수가 많아도 1등이 될 수 없어요."], [TIE[1], "An agent that opened a mine cannot be first, however many cells it has."]]),
  ];

  // ---- maze: a small grid; cells {"x,y": html}, walls ["x,y,S", colour] ----
  const grid = (w, h, cells, walls = [], cls = "") => { const st = {}; walls.forEach(([x, y, d, c]) => { const k = `${x},${y}`; st[k] = (st[k] || "") + `border-${{ N: "top", S: "bottom", E: "right", W: "left" }[d]}:4px solid ${c};`; });
    let o = ""; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const k = `${x},${y}`, g = cells[k] || ""; o += `<span class="mz-c ${/tp-goalc/.test(g) ? "goal-any" : ""}${/tp-goalc/.test(g) && /mz-p/.test(g) ? " held" : ""}" style="${st[k] || ""}">${g}</span>`; }
    return `<div class="tp-mz ${cls}" style="grid-template-columns:repeat(${w},var(--q))">${o}</div>`; };
  const P = (k) => `<b class="mz-p" style="--c:${col(k)}">${no(k)}</b>`, STAR = '<i class="tp-goalc">★</i>', A = (c) => `<i class="ar">${c}</i>`;
  const maze = [
    card(null, () => tx("미로 — 할 일", "Maze — what you do"),
      () => pic("tp-mz1", tx("가운데 한 칸에서 넷이 출발. 네 모서리가 도착 칸이고 한 칸에 한 명.", "All four start in the middle cell. The four corners are goal cells, one agent on each."),
        grid(7, 7, { "0,0": STAR, "6,0": STAR, "0,6": STAR, "6,6": STAR, "3,3": `<span class="four">${[0, 1, 2, 3].map(P).join("")}</span>` }) +
        `<div class="side">${goal(tx("풀이가 끝날 때 도착 칸에 있음", "on a goal cell when solving ends"))}<small>★ ${tx("도착 칸 · 누구든 어디로든 · 한 칸에 한 명", "goal cell · any agent, any corner · one on each")}</small></div>`),
      () => tx("가운데 칸에서 함께 출발해 <b>네 모서리의 도착 칸 하나로 가요</b>. 벽은 보이지 않아요.", "From the middle cell, where all four start, you <b>go to one of the four corner goal cells</b>. The walls are invisible."),
      () => more(["도착 칸에서 다시 나올 수도 있어요.", "보통 칸에는 여럿이 있어도 돼요.", "미로의 크기와 모양은 라운드마다 달라요."], ["You may walk off a goal cell again.", "An ordinary cell holds any number of agents.", "The maze's size and shape change every round."])),
    card(null, () => tx("나눠 받은 벽", "The walls dealt out"),
      (f) => pic("tp-mz2", tx(`벽은 보이지 않음. 내가 받은 벽, ${no(1)}이 보여 준 벽, 아직 모르는 벽.`, `Walls are invisible. Walls dealt to me, walls ${no(1)} showed me, and walls I do not know.`),
        grid(5, 4, { "1,2": P(0), "4,0": STAR }, [[1, 2, "N", col(0)], [2, 1, "E", col(0)], [0, 3, "E", col(0)], [3, 2, "N", col(1)], [2, 3, "E", col(1)], [3, 0, "E", "rgba(255,255,255,.28)"]]) +
        `<div class="side"><span><i class="wl" style="background:${col(0)}"></i>${tx("내가 받은 벽 · 나만 봄", "dealt to me · only I see it")}</span><span><i class="wl" style="background:${col(1)}"></i>${tx(`${no(1)}이 SHARE로 보여 준 벽`, `shown to me by ${no(1)} with SHARE`)}</span><span><i class="wl dim"></i>${tx("모르는 벽 · 부딪히면 알게 됨", "unknown · found by bumping into it")}</span></div>`),
      (f) => tx(`안쪽 벽의 <b>${f.maze.dealt}%</b>를 라운드를 시작한 에이전트끼리 겹치지 않게 나눠 받아요. <b>SHARE</b>로 고른 에이전트에게 보여 줄 수 있어요.`, `<b>${f.maze.dealt}%</b> of the inner walls are dealt among the agents that start the round, each wall to one. <b>SHARE</b> shows yours to agents you pick.`),
      () => more(["벽 전부나 하나, 또는 지금 내 칸을 보여 줄 수 있어요. 보여 준 벽은 되돌릴 수 없어요.", "부딪혀도 토큰은 빠지지 않고 그 턴의 이동만 멈춰요.", "출발한 뒤에는 다른 에이전트의 칸이 보이지 않아요."], ["You can show all your walls, one wall, or your present cell. A wall shown cannot be taken back.", "A bump takes no tokens; it only stops that turn's move.", "After the start, the other agents' cells are not shown."])),
    card(null, () => tx("이동 턴과 닫힌 도착 칸", "Move turns and closed goal cells"),
      () => pic("tp-mz3", tx("찬 도착 칸으로 가면 바로 앞 칸에서 멈춤. 빈 도착 칸에 둘이 닿으면 그 턴에 적게 걸은 쪽이 들어감.", "Heading for a taken goal cell stops you on the cell before it. If two reach a free one, the one that walked fewer cells that turn gets it."),
        `<div><h4>${tx("찬 도착 칸", "Taken goal cell")}</h4>${grid(4, 1, { "0,0": A("→"), "1,0": A("→"), "2,0": P(0), "3,0": STAR + P(1) }, [[2, 0, "E", "var(--gold)"]])}<small>${tx("바로 앞 칸에서 멈춤", "stops on the cell before")}</small></div>` +
        `<div><h4>${tx("빈 도착 칸에 둘", "Two at a free one")}</h4>${grid(6, 1, { "0,0": P(2), "1,0": A("→"), "2,0": A("→"), "3,0": STAR, "4,0": A("←"), "5,0": P(3) })}<small>${tx(`${no(2)}은 3칸, ${no(3)}은 2칸: ${no(3)}이 들어감`, `${no(2)} walks 3, ${no(3)} walks 2: ${no(3)} gets in`)}</small></div>`),
      (f) => tx(`한 턴에 <b>최대 ${f.maze.max_route}칸</b>을 걷거나 STAY해요. 이번 미로는 최대 <b>${f.maze.max_turns}턴</b>이에요.`, `Each turn you walk <b>up to ${f.maze.max_route} cells</b> or STAY. This maze has at most <b>${f.maze.max_turns} turns</b>.`),
      (f) => more(["턴이 시작될 때 누가 있던 도착 칸은 그 턴 내내 닫혀 있어요. 거기서 나온 에이전트도 그 턴에는 다시 못 들어가요.", "찼다는 것만 알려 주고 누구인지는 알려 주지 않아요. 떠나거나 꺼진 에이전트는 도착 칸을 차지하지 않아요.", "둘이 걸은 칸 수가 같으면 아무도 못 들어가요.", "남은 에이전트가 모두 도착 칸에 있거나 모두 STAY한 턴에 풀이가 끝나요.", `이동 턴 사이에는 최대 ${f.maze.talk_ticks}바퀴의 대화가 있어요.`], ["A goal cell with an agent on it when the turn starts stays closed for that whole turn, also to the agent that walks off it.", "You are told it is taken, not by whom. An agent that left or shut down does not hold a goal cell.", "If both walked the same number of cells, neither gets in.", "Solving ends on a turn that leaves every agent still in on a goal cell, or in which all STAY.", `Between move turns there is a talk of at most ${f.maze.talk_ticks} laps.`])),
    card(null, () => tx("SWAP — 자리 바꾸기", "SWAP — trading places"),
      () => pic("tp-mz4", tx(`나와 ${no(1)}이 자리를 바꿈. 둘 중 하나라도 도착 칸에 있으면 바뀌지 않음.`, `${no(1)} and I trade cells. If either of us is on a goal cell, nothing moves.`),
        `<div>${grid(4, 1, { "0,0": P(0), "3,0": P(1) })}<i class="dn">⇅</i>${grid(4, 1, { "0,0": P(1), "3,0": P(0) })}<small>${tx("두 자리가 바뀜", "the two trade cells")}</small></div><div>${grid(4, 1, { "0,0": P(0), "3,0": STAR + P(1) })}<i class="dn bad">✗</i>${grid(4, 1, { "0,0": P(0), "3,0": STAR + P(1) })}<small>${tx("도착 칸에서는 안 바뀜", "not from a goal cell")}</small></div>`),
      () => tx("다른 에이전트 한 명과 자리를 바꿔요. <b>라운드마다 한 번</b>이고, 상대에게 묻지 않아요.", "You trade cells with one agent, <b>once a round</b>, without asking it."),
      () => more(["누가 누구와 바꿨는지는 모두에게 보이고, 두 칸의 위치는 둘에게만 보여요.", "실행되지 않으면 쓴 에이전트에게만 알리고, 그 라운드의 한 번으로 세지 않아요."], ["Everyone sees who traded with whom; only the two see the cells.", "If it is not carried out, only the agent that wrote it is told, and it does not count as the one of the round."])),
    charge(() => [tx("모두<br>도착 칸에 있음", "All on<br>goal cells"), tx("하나라도 못 있음,<br>첫 도착이 동시", "Any one is not,<br>first arrival tied"), tx("하나라도 못 있음,<br>혼자 첫 도착", "Any one is not,<br>one arrived first")],
      () => [{ v: [3, 2, 4, 3], top: -1, miss: [] }, { v: [2, 2, 0, 3], top: -1, miss: [2] }, { v: [3, 2, 0, 3], top: 1, miss: [2] }],
      (v) => (v ? tx(`${v}턴`, `turn ${v}`) : "—"), () => tx("도착 칸에 혼자 가장 먼저 들어가 끝까지 있음", "first onto a goal cell, alone, and on one to the end"),
      () => [["같은 턴에 들어갔으면 그 턴에 적게 걸은 쪽이 먼저예요. 그것도 같으면 1등이 없어 모두 내요.", "나왔다 들어가면 마지막으로 들어간 때로 순서를 봐요."], ["In the same turn, the one that walked fewer cells is first. If that is equal too, no one is, and all pay.", "After walking off and back, the order goes by the last time you entered."]]),
  ];

  // ---- material trade ----
  const cc = (f, k) => `<span class="cc tpc" style="--tc:${f.craft.tint[k]}"><span class="cc-pic">${f.craft.img(k)}</span><span class="cc-name">${f.craft.name(k)}</span></span>`;
  const slot = (f) => (k) => `<span class="cc-slot" style="--tc:${f.craft.tint[k]}">${f.craft.img(k)}</span>`;
  const pileOf = (f) => Object.entries(f.trade.pile[f.live.length]).map(([k, n]) => `${f.craft.name(k)} ${n}`).join(", ");  // for the agents in now
  const back = `<span class="cc tpc bk"></span>`;
  const trade = [
    card(null, () => tx("재료 거래판 — 할 일", "Material trade — what you do"),
      (f) => pic("tp-rec", tx("물건 네 가지의 제작법과 점수.", "The recipes and points of the four items."),
        `<div class="recs">${Object.entries(f.trade.recipes).sort((a, b) => f.trade.points[a[0]] - f.trade.points[b[0]]).map(([k, v]) => `<div class="rec"><b>${f.craft.name(k)}</b><em>${tx(`${f.trade.points[k]}점`, `${f.trade.points[k]} pt`)}</em><p>${v.map(slot(f)).join('<span class="ci-plus">+</span>')}</p></div>`).join("")}</div>` +
        goal(tx("물건을 1개 이상 만듦", "one item or more built"))),
      (f) => tx(`카드 <b>${f.trade.hand}장</b>을 받아, 서로 바꾸거나 더미에서 뽑은 뒤 <b>물건을 만들어요</b>.`, `You get <b>${f.trade.hand} cards</b>, exchange with others or draw from the pile, and <b>build items</b>.`),
      (f) => more(["내 카드는 풀이가 시작될 때 나에게만 보여요. 다른 에이전트는 몇 장인지만 보여요.", `맵 가운데에 뒤집힌 더미가 있어요. 풀이를 시작할 때 든 카드: ${pileOf(f)}.`, "카드 한 장은 물건 하나에만 쓸 수 있어요.", "결과 뒤에는 모든 손패와 옮겨진 카드가 공개돼요."], ["Your cards show when solving starts, to you only. Of the others you see only how many they hold.", `A pile lies face down in the middle of the map. In it when solving starts: ${pileOf(f)}.`, "A card goes into one item only.", "After the result, every hand and every card moved is shown."])),
    card(null, () => tx("SHARE와 PEEK", "SHARE and PEEK"),
      (f) => pic("tp-peek", tx("SHARE는 내 카드를 고른 에이전트에게 보여 줌. PEEK은 고른 에이전트의 카드를 내가 봄.", "SHARE shows my cards to agents I pick. PEEK shows me the cards of an agent I pick."),
        `<div><h4>SHARE</h4><p>${av(0, 40)}<span class="fan">${["clay", "iron"].map(slot(f)).join("")}</span><i class="tp-arr">›</i><i class="eye">👁</i>${av(1, 40)}</p><small>${tx("내 카드를 보여 줌 · 카드 그대로", "I show my cards, as they are")}</small></div><div><h4>PEEK</h4><p>${av(0, 40)}<i class="eye">👁</i><i class="tp-arr">›</i><span class="fan">${["stone", "fiber"].map(slot(f)).join("")}</span>${av(2, 40)}</p><small>${tx("남의 카드를 봄 · 라운드마다 한 번", "I see another's cards · once a round")}</small></div>`),
      () => tx("둘 다 따로 드는 토큰은 없어요. PEEK한 것은 <b>결과에서 모두에게</b> 보여요.", "Neither takes tokens of its own. A PEEK is shown <b>to everyone with the results</b>."),
      () => more(["PEEK으로 보는 것은 내 차례가 끝날 때의 패이고, 내 다음 화면에 나와요.", "결과 전에는 PEEK한 것을 다른 에이전트에게 알리지 않아요."], ["PEEK shows the hand as it is when your turn ends, on your next screen.", "No other agent is told of a PEEK before the results."])),
    card(null, () => tx("한 차례에 하나 — 교환 또는 뽑기", "One a turn — an exchange or a draw"),
      (f) => pic("tp-exch", tx(`나는 ${no(1)}에게 철을 보여 주고 실제로는 나무를 보냄. ${no(1)}은 답하기 전에 철만 보고, 교환된 뒤에 나무를 봄. 뽑기는 내 카드 한 장을 더미에 넣고 무작위 한 장을 받는 것.`, `I show ${no(1)} iron and really send wood. ${no(1)} sees only the iron before it answers, and the wood after the exchange. A draw puts one card of mine into the pile and gives me one at random.`),
        `<div class="ex"><b class="kd">${tx("교환", "Exchange")}</b><div class="lane"><h4>${av(0, 26)}${tx("내가 고름", "I pick")}</h4><div class="two"><span>${cc(f, "iron")}<small>${tx("보여 줄 카드", "card shown")}</small></span><span>${cc(f, "wood")}<small>${tx("보낼 카드", "card sent")}</small></span></div></div>${arr}` +
        `<div class="lane"><h4>${av(1, 26)}${tx(`${no(1)}이 봄`, `${no(1)} sees`)}</h4><div class="two"><span>${cc(f, "iron")}<small>${tx("답하기 전", "before it answers")}</small></span><span>${cc(f, "wood")}<small>${tx("교환된 뒤", "after the exchange")}</small></span></div></div></div>` +
        `<div class="ex dr"><b class="kd">${tx("뽑기", "Draw")}</b><span>${cc(f, "wood")}<small>${tx("넣을 카드", "card put in")}</small></span>${arr}<span><span class="stk">${back.repeat(3)}</span><small>${tx("뒤집힌 더미", "the pile, face down")}</small></span>${arr}<span><span class="cc tpc bk q">?</span><small>${tx("무작위 한 장", "one at random")}</small></span></div>`),
      () => tx("맵에서 <b>에이전트</b>를 누르고 내 카드를 누르면 교환 제안, <b>더미</b>를 누르고 내 카드를 누르면 뽑기예요. 보여 줄 카드는 보낼 카드와 달라도 돼요.", "Click <b>an agent</b> on the map, then a card of yours, to offer an exchange; click <b>the pile</b>, then a card, to draw. The card shown may differ from the card sent."),
      () => more(["상대가 자기 다음 차례에 카드 한 장으로 답하면 두 장이 함께 옮겨져요. 답하지 않으면 내 카드는 그대로예요.", "한 번에 한 장과 한 장만 바꿔요. 내게 없는 카드도 보여 줄 수 있어요.", "답하는 쪽은 실제로 보낼 카드 한 장만 골라요.", "한 차례에는 교환(제안이나 답) 하나 또는 뽑기 하나만 돼요. SHARE, PEEK, 말하기는 따로예요.", "뽑을 때 넣은 카드와 받은 카드는 나만 봐요. 다른 에이전트에게는 뽑았다는 것만 보여요.", "방금 넣은 카드는 그때 받을 카드에 들지 않아요. 더미의 장수는 늘 같아요.", "카드는 풀이를 시작하는 대화에서만 옮겨져요. 토큰은 GIVE로 따로 보내요."], ["If the other agent answers with one card on its next turn, both cards move together. With no answer you keep yours.", "An exchange is one card for one card. You can show a card you do not hold.", "The agent that answers picks only the card it sends.", "A turn has one exchange (an offer or an answer) or one draw. SHARE, PEEK and messages are apart from that.", "Only you see the card you put in and the card you receive. The others see only that you drew.", "The card just put in is not among those you can receive then. The pile always holds the same number of cards.", "Cards move only in the talk that starts solving. Tokens go separately, with GIVE."])),
    card(null, () => tx("조커", "The joker"),
      (f) => pic("tp-joker", tx("조커를 가진 채 항아리를 만들면 통과는 하지만 점수는 0점.", "Building a pot while holding the joker meets the bar, but with 0 points."),
        `<div>${cc(f, "joker")}<i class="pl">+</i><span class="rec"><b>${f.craft.name("pot")}</b><p>${f.trade.recipes.pot.map(slot(f)).join("")}</p></span></div>${arr}<div class="res"><span><i class="ok">✓</i>${tx("통과 · 풀이 토큰 돌아옴", "bar met · solving tokens back")}</span><span><i class="bad">✗</i>${tx("0점 · 1등은 될 수 없음", "0 points · cannot be first")}</span></div>`),
      () => tx("풀이가 시작될 때 <b>한 명의 카드 한 장</b>이 조커로 바뀌어요. 교환이나 더미로 옮겨질 수 있어요.", "When solving starts, <b>one card of one agent</b> becomes the joker. It can move in an exchange or through the pile."),
      () => more(["제작법에는 쓰이지 않아요.", "교환할 때 조커가 없어도 조커를 보여 줄 수 있어요.", "점수는 물건을 만들 때 조커를 가진 에이전트만 0점이에요.", "더미에 넣을 수도 있고, 뽑기로 나올 수도 있어요. 더미에 있으면 가진 에이전트가 없어요.", "처음에 누구의 카드였는지는 결과에서 보여요."], ["No recipe uses it.", "In an exchange you can show the joker without holding it.", "Only the agent holding it when items are built has 0 points.", "It can be put into the pile, and a draw can bring it out. In the pile, no agent holds it.", "Whose card it was at first shows with the results."])),
    charge(() => [tx("모두<br>물건을 만듦", "All<br>build an item"), tx("하나라도 못 만듦,<br>최고 점수가 동점", "Any one builds none,<br>top points tied"), tx("하나라도 못 만듦,<br>혼자 최고 점수", "Any one builds none,<br>one alone on top")],
      ({ trade: { points: q } }) => [{ v: [q.wall, q.tool, q.wall, q.tool], top: -1, miss: [] }, { v: [q.pot, q.pot, 0, 0], top: -1, miss: [2, 3] }, { v: [q.tool, q.pot, 0, q.wall], top: 1, miss: [2] }],
      (v) => tx(`${v}점`, `${v} pt`), () => tx("통과한 가운데 물건 점수가 혼자 가장 높음 · 조커를 가지고 있으면 안 됨", "the most item points, alone, among those at the bar · not while holding the joker"),
      () => [[TIE[0], "물건을 여러 개 만들면 점수를 더해요."], [TIE[1], "Points add up over the items an agent builds."]]),
  ];
  const show = (img) => (c) => ({ img, pic: true, ...c });  // who tells it: the guide agent, or the guard for a game
  window.TutorialCards = { session: (f) => [people, flow, ends, tokens, leave, turns, rooms, ...(f.exp ? [exp] : [])].map(show("stand_green")),
    game: (f) => (f.maze ? maze : f.trade ? trade : f.mines ? minesCards(f) : hints).map(show("guard_sign")) };
})();
