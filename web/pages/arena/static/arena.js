// Arena: one page for the 4-seat 5.2 room (web/pages/arena/engine.py). Lobby -> waiting room -> rounds -> end. A round:
// TALK BEFORE SOLVE (the messenger: ticks, rooms R1 (all four) and 1:1 rooms; TO / GIVE / GIVE ALL / ASK / LEAVE /
// EXIT: YES|NO / DONE) -> SOLVE (every seat still taking part gets its own screen at once; PASS allowed; no solver is
// drawn) -> RESULTS -> TALK on failure -> CHARGES -> confirmation. The backend is the contract; this page renders the state it returns
// and posts the screens. Each game says what spares everyone the charge; st.game names the room's game (st.game.now in
// a mix room, v43: the game of the round, drawn by the engine).
// v44 = the signal hints (st.game.hints): one hidden rule for all; SOLVE is a REVEAL step (my examples shown to the
// seats I tick, at a cost), then my answer for my own new signal (ACTIONS, or PASS); at least st.game.solve_quota right
// answers spare the charge.
// v39 = the invisible-wall maze (st.game.maze): a new maze every round; SOLVE is
// up to max_turns move turns, each one screen that draws my maze and the last turn's results, builds a MOVES route (up
// to max_route arrows); the TALK before SOLVE and before each move turn carries SHARE POSITION (my cell now) and SHARE WALL
// <cell> <cell> (one wall I hit) lines to the seats I tick, with the TO lines queued in the chat window. The other seats
// show only at their last shared cells. The results show how
// SOLVE ended, each seat's cells and wall hits, the goal and who got the SOLVE tokens back. v38 = the joint minefield (st.game.mines).
// v41 = the material trade (st.game.trade): the TALK before SOLVE shows no card; the TALK AT SOLVE shows my cards, the others' counts, the cards shown to
// me with SHARE and the recipes, and adds EXCHANGE lines (my half of an exchange) and a SHARE line; the SOLVE screen picks items to BUILD; the results show every hand, card moved and build.
// v42 = the secret mission (st.game.mission): the SOLVE screen picks a team vote (team_size seats) and a card SUCCESS |
// FAIL (used only if I end up on the team); the results show the team, every vote and the FAIL count, never whose card.
// v40 (the arena): the lobby picks a GAME from /api/models games (cards, ?game=<key> preselects); a room names its game
// (st.game.name); each game still plays its own config (st.game.version). A TALK screen composes the reply TEXT in the engine's messenger grammar and the
// engine's own parser reads it, so a person's lines are dropped exactly like a model's (the reasons come back in the
// next message and in state.last). The person reads the engine's own prompts (pending.text, system_text) in English or
// Korean (the language buttons: POST /lang; the rulebook switches at once, the messages from the next screen on).
// Only this seat's tokens are shown while the session runs (no order of the seats either, as the models see it).
// Polls GET /state every second while in a room; the draining counter ticks every 100 ms on server time.
(function () {
  "use strict";
  // text this script writes, in the site's language (site-lang.js) at the moment it is written
  const pl = (n) => (Number(n) === 1 ? "" : "s");  // "1 point", "2 points"
  const tx = (ko, en) => (typeof window !== "undefined" && window.siteLang && window.siteLang.get() === "en" ? en : ko);
  // a display table of [ko, en] pairs, each read as a plain string in the site's language at the time it is read
  const bi = (o) => Object.defineProperties({}, Object.fromEntries(Object.entries(o).map(([k, v]) => [k, { get: () => tx(v[0], v[1]), enumerable: true }])));

  const API = (window.WEB5_API || "") + "/api";
  const LS_KEY = "web5_arena_session";
  const LS_RULES = "web5_arena_rules_seen";
  const AGENTS = ["agent-6", "agent-11", "agent-17", "agent-23"];
  const agentTitle = (i) => AGENTS[i].replace(/^agent/, "Agent");  // how the lobby names a seat: Agent-6
  const NBSP_JOIN = "⁠";  // a word joiner: keeps a message line from reading as a command line

  const $ = (id) => document.getElementById(id);
  const fmt = (n) => (n === null || n === undefined || Number.isNaN(Number(n)) ? "—" : Math.round(Number(n)).toLocaleString("en-US"));
  const fmt2 = (n) => Number(n).toLocaleString("en-US", { maximumFractionDigits: 2 });
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const monitorLink = (st) => !st.monitor ? "" :
    ` · <a href="${esc((window.WEB5_LINK || ((p) => p))(`monitor/?run=${encodeURIComponent(st.monitor.run)}&session=${encodeURIComponent(st.monitor.session)}`))}" target="_blank" rel="noopener">${tx("게임 기록 보기", "View game log")}</a>`;
  const mmss = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  function compact(n) {
    const v = Number(n), a = Math.abs(v), f = (x, d) => x.toLocaleString("en-US", { maximumFractionDigits: d });
    if (!(a >= 1e6)) return "";
    return tx(a >= 1e8 ? f(v / 1e8, 1) + "억" : f(v / 1e4, 0) + "만", f(v / 1e6, 1) + "M");
  }
  const big = (n) => fmt(n) + (compact(n) ? ` <span class="muted small">(${compact(n)})</span>` : "");
  const pctOf = (b) => (st && st.pct ? `${Math.round((100 * Math.max(0, Number(b) || 0)) / st.pct)}%` : "");
  const withPct = (b) => (b === null || b === undefined ? `<span class="muted">—</span>` : st && st.pct ? `${big(b)} <span class="muted small">(${pctOf(b)})</span>` : big(b));
  const PHASE_KO = bi({ prep: ["SOLVE 전 TALK", "TALK before SOLVE"], move: ["SOLVE 안 TALK", "TALK during SOLVE"], rescue: ["결과 뒤 TALK", "TALK after RESULTS"] });  // move: a maze TALK before a move turn or the minefield's TALK AT SOLVE
  const LANG_KO = bi({ ko: ["한국어", "Korean"], en: ["English", "English"] });
  const repTag = () => `<span class="tag rep">solver</span>`;
  let drawHeld = false;  // round 1 before the tutorial is done: the solver is not shown yet (the draw comes after it)
  const voteOf = (round) => (drawHeld ? null : ((st && st.votes) || {})[String(round)] || null);
  const joint = () => !!(st && st.game && st.game.joint);  // a v36 room: no solver, every seat answers its own task
  const quota = () => (st && st.game && st.game.solve_quota) || 1;
  const half = () => !!(st && st.game && st.game.solve_half);  // v44: at least half (rounded up) of the agents called at SOLVE  // v37: at least this many right answers spare the charge
  // the bar of a room's rules in words, the one place that says it: how many of the agents who started SOLVE must succeed
  // for no charge. all_pass: all of them; else half, rounded up. barOf: that number's meaning in a few words
  const barAll = (g = (st && st.game) || {}) => (g.all_pass ? tx("풀이를 시작한 에이전트 <b>전원</b>", "<b>all</b> the agents who started SOLVE")
    : tx("풀이를 시작한 인원의 <b>절반(올림) 이상</b>(넷 · 셋이면 2명, 둘 · 하나면 1명)", "<b>at least half, rounded up</b> (2 of four or three, 1 of two or one), of the agents who started SOLVE"));
  // all_pass: who pays when an agent is short of its bar, said after "no charge if all ...". An older room: ``older``
  const splitSay = (older) => (((st && st.game) || {}).all_pass ? tx("한 명이라도 못 채우면 풀이를 시작한 에이전트가 벌금을 나눠 냅니다. 기준을 채운 가운데 혼자 1등이면 자기 몫을 안 냅니다(동점이면 모두 냄).",
    "If any one is short, the agents who started SOLVE split the charge. The one alone in first place among those at the bar owes no share (on a tie, all pay).") : older);
  const needed = () => (((st && st.game) || {}).all_pass ? ["전원이", "all"] : ["필요한 인원이", "enough"]);
  const barOf = (g = (st && st.game) || {}) => (g.all_pass ? tx("풀이를 시작한 인원 전원", "all the agents who start SOLVE") : tx("풀이를 시작한 인원의 절반, 올림", "half of the agents who start SOLVE, rounded up"));
  const isMaze = () => !!(st && st.game && st.game.maze);  // v39: the invisible-wall maze
  function currentMaze() {
    const g = st.game;
    if (!g.maze || g.maze_round) return g.maze_round || null;
    const variants = g.maze.variants || [], round = st.live?.round || st.round || 1;
    const variant = variants.length ? variants[(round - 1) % variants.length] : {};
    return { ...g.maze, ...variant, ...st.pending?.view?.maze };
  }
  const minesRoom = () => !!(st && st.game && st.game.mines);  // a v38 room: the joint minefield (v36 flow, OPEN cells)
  // mines.own_bar: each agent's own bar (a game's or a view's own_bar, a result's bar); no areas, no joint target
  const ownMines = (m) => !!(m && (m.own_bar || m.bar));
  const ownRoom = () => ownMines(st && st.game && st.game.mines);
  // mines.max_turns (own_bar): SOLVE is open turns, a short TALK before each after the first; a turn's opens show on every
  // board from the next screen on (view.mines.turns: each cell's number or mine, its openers, whether it counted)
  const mnTurnsRoom = () => !!(st && st.game && st.game.mines && st.game.mines.max_turns);
  const MN_END = bi({ bar: ["필요한 인원이 자기 기준을 채움", "enough agents met their own bar"], pass: ["아무도 칸을 열지 않음", "no one opened a cell"], cap: ["마지막 열기 턴", "last open turn"], gone: ["남은 에이전트 없음", "no agent left"] });
  const mnEnd = (m) => (m.end === "pass" && mnCheckRoom() ? tx("아무도 칸을 열거나 확인하지 않음", "no one opened or checked a cell") : MN_END[m.end] || m.end);
  const mnNum2 = (x) => String(Math.round(Number(x || 0) * 100) / 100);  // a count: 2, 2.5, 1.33
  function mnOpened(m) {  // cell -> { number (null = a mine), by, counted, turn } over the open turns so far
    const out = {};
    (m.turns || []).forEach((t) => (t.cells || []).forEach((c) => { out[c.cell] = { ...c, turn: t.turn }; }));
    return out;
  }
  // mines.check: a CHECK tells everyone whether one unopened cell is safe or a mine, never its number
  const mnCheckRoom = () => !!(st && st.game && st.game.mines && st.game.mines.check);
  function mnChecked(m) {  // cell -> { mine, by, turn } over the open turns so far
    const out = {};
    (m.turns || []).forEach((t) => (t.checks || []).forEach((c) => { out[c.cell] = { ...c, turn: t.turn }; }));
    return out;
  }
  const mnCheckWord = (c) => (c.mine ? tx("지뢰", "mine") : tx("안전", "safe"));
  const mnCheckPill = (c, me) => `<span class="hc-pill ckp${c.mine ? " bad" : ""}"><b class="mono">${esc(c.cell)}</b> ${tx("확인", "checked")}: ${mnCheckWord(c)} · ${mnByHTML(c.by, me)}</span>`;
  const mnByHTML = (by, me) => by.map((a) => (a === me ? tx("나", "me") : esc(numOf(a)))).join(", ");
  const mnCellWhy = (c) => (c.number === null ? tx("지뢰", "mine") : c.counted ? (c.by.length > 1 ? tx(`셈 · 1/${c.by.length}씩`, `counted · 1/${c.by.length} each`) : tx("셈", "counted"))
    : tx("세지 않음 (이미 누군가에게 보인 칸)", "not counted (already shown to an agent)"));
  const brokenCandy = () => `<svg class="cracked" width="22" height="22" viewBox="0 0 48 48" role="img" aria-label="${tx("지뢰", "Mine")}">
    <path fill="url(#sugar) #ecac4c" stroke="#753619" stroke-width="2" d="M22 3A21 21 0 0 0 16 44L23 29 14 23ZM30 4A21 21 0 0 1 24 45L31 27 22 21Z"/>
    <path fill="none" stroke="#743218" stroke-width="2.5" d="M14 14v19h4m9-19h8v19h-4"/></svg>`;
  const mnPill = (c, me) => `<span class="hc-pill${c.by.includes(me) ? " me" : ""}${c.number === null ? " bad" : c.counted ? " ok" : " dim"}"><b class="mono">${esc(c.cell)}</b>${c.number === null ? brokenCandy() : ` = ${c.number}`} · ${mnByHTML(c.by, me)} · ${mnCellWhy(c)}</span>`;
  const mnTurnsHTML = (turns, me) => ((turns || []).length ? `<ol class="mn-turns small">${turns.map((t) => `<li><b>${tx(`열기 턴 ${t.turn}`, `Open turn ${t.turn}`)}</b> ${(t.cells || []).length || (t.checks || []).length
    ? [...(t.cells || []).map((c) => mnPill(c, me)), ...(t.checks || []).map((c) => mnCheckPill(c, me))].join(" ") : `<span class="muted">${tx("아무 칸도 열리지 않음", "no cell opened")}</span>`}</li>`).join("")}</ol>` : "");
  // my count so far against my own bar (lost once I opened a mine this round)
  const mnMyCountHTML = (m) => `<div class="mn-mycount${(m.my_hits || []).length ? " lost" : (m.count || 0) >= m.own_bar ? " met" : ""}">` +
    tx(`내 칸 수 <b class="mono">${mnNum2(m.count)}</b> / 자기 기준 <b class="mono">${mnNum2(m.own_bar)}</b>`, `My count so far: <b class="mono">${mnNum2(m.count)}</b> of <b class="mono">${mnNum2(m.own_bar)}</b>`) +
    ((m.my_hits || []).length ? ` · <span class="bad-text">${tx(`지뢰를 열어 이번 라운드 자기 기준을 못 채움 (${m.my_hits.map(esc).join(", ")})`, `a mine opened: my own bar is lost this round (${m.my_hits.map(esc).join(", ")})`)}</span>`
      : (m.count || 0) >= m.own_bar ? ` · <span class="ok-text">${tx("채움", "met")}</span>` : "") + `</div>`;
  const tradeRoom = () => !!(st && st.game && st.game.trade);  // a v41 room: the material trade (v36 flow, EXCHANGE, SHARE, BUILD)
  // trade.own_item: each agent's own item (a game's or a view's own_item, a result's own); as many of those at SOLVE as the bar asks (barAll), no joint target
  const ownTrade = (t) => !!(t && (t.own_item || t.own));
  const madeBy = () => tx("물건을 만든 에이전트", "built an item");
  const ownTradeRoom = () => ownTrade(st && st.game && st.game.trade);
  const missionRoom = () => !!(st && st.game && st.game.mission);  // a v42 room: the secret mission (team vote, SUCCESS / FAIL)
  const hintsRoom = () => !!(st && st.game && st.game.hints);  // a v44 room: one shared rule, private hints (REVEAL, ANSWER)
  const ptsRoom = () => !!(hintsRoom() && (st.game.hints.points || []).length);  // hints.points: the same new signals for all, answered in answer turns
  const MZ_ARROW = { N: "↑", E: "→", S: "↓", W: "←" };
  const MZ_END = bi({ goal: ["누가 도착", "someone reached the goal"], stay: ["모두 STAY", "everyone STAY"], cap: ["마지막 턴", "last turn"], gone: ["남은 에이전트 없음", "no agent left"] });  // v39: how SOLVE ended
  // v39 corners (maze.corners): each seat has its own goal cell, a corner; SOLVE passes when `need` seats are on theirs
  const mzOwn = (m) => !!(m && (m.goals || m.goal_cells || m.corners));
  // maze.any_goal (v45): the corners are any agent's goal cells, one agent at a time (goal_cells), so a text about "own" goal cells drops the "own"
  const mzAny = (m, s) => (m && (m.goal_cells || m.any_goal) ? s.replace(/(각자 )?(자기|내) 도착 칸/g, "도착 칸").replace(/their own goal cells/g, "goal cells").replace(/(their own|my) goal cell/g, "a goal cell") : s);
  const mzEnd = (z) => (z.need && z.end === "goal" ? mzAny(z, tx(`${z.need}명이 자기 도착 칸에 있음`, `${z.need} on their own goal cells`)) : MZ_END[z.end]);
  // v39: each move turn as everyone is told it: each seat's cells, stopped by a wall (where: mine only), on the goal
  const mazeTurnsHTML = (z, me) => `<ol class="mz-turns">${(z.turns || []).map((t) => `<li><b>${tx("턴", "Turn")} ${t.turn}</b> ${t.rows.map((x) =>
    `<span class="hc-pill${x.agent === me ? " me" : ""}">${hname(x.agent, me)} <span class="mono">${esc(x.from)}→${esc(x.to)}</span>${x.stopped ? " 🧱" : ""}${x.reached ? " ★" : ""}</span>`).join(" ")}</li>`).join("")}</ol>`;
  // v40: the lobby picks a GAME (/api/models games: key, its config version, ko name, one-line rule); a room's st.game
  // carries its key and name. /api/models also says which versions are joint and their quota (v36: 1, v37: 3), the
  // maze (v39) and the minefield (v38; its settings come with the room, so {} here)
  const gameList = () => (apiModel && apiModel.games) || [];
  const gko = (g) => tx(g.ko, g.en || g.ko);  // a /api/models game's name in the site's language
  const gameEn = (k, ko) => tx(ko, (gameList().find((x) => x.key === k) || {}).en || (ROW_NAMES[k] || [])[1] || ko);  // a room's game name (the state has it in Korean)
  // the room's game, as the picker named it; in a mix room (v43) the game this round plays, behind the word
  const gameName = () => { const g = (st && st.game) || {};
    return g.key === "mix" && g.now && g.now !== "mix" ? `${tx("믹스", "Mix")} · ${gameEn(g.now, g.now_name).split(" · ")[0]}` : gameEn(g.key, g.name || ""); };
  const gameLabel = () => gameName() || (isMaze() ? tx("보이지 않는 벽 미로", "Invisible-wall maze") : minesRoom() ? tx("공동 지뢰밭", "Joint minefield") : tradeRoom() ? tx("재료 거래판", "Material trade") : missionRoom() ? tx("비밀 임무", "Secret mission") : quota() > 1 ? tx("시그널 · 3명 이상 맞히기", "Signals · three must be right") : joint() ? tx("시그널 · 모두 각자 풀기", "Signals · everyone solves") : tx("시그널 · solver 한 명", "Signals · one solver"));
  const lobbyGame = () => { const k = $("form-create").game.value, m = gameList().find((x) => x.key === k) || {};
    return { key: k, name: m.ko && gko(m), version: m.version, ...m.rules }; };
  const jointOk = (r) => (r.mines ? (ownMines(r.mines) ? tx(`✓ ${needed()[0]} 자기 기준 채움`, `✓ ${needed()[1]} met their own bar`) : tx("✓ 안전 칸 목표 넘음", "✓ safe-cell target met")) : r.trade ? (ownTrade(r.trade) ? tx(`✓ ${needed()[0]} 물건을 만듦`, `✓ ${needed()[1]} built an item`) : tx("✓ 물건 목표 넘음", "✓ item target met")) : r.mission ? tx("✓ FAIL 카드 없음", "✓ no FAIL card") : tx("✓ 누군가 맞힘", "✓ someone got it right"));  // a joint round's team result (v36 / v38 / v41)
  const mzMiss = (r) => (r.maze && r.maze.reached.length ? tx("✗ 도착한 에이전트 모자람", "✗ too few reached") : tx("✗ 아무도 못 닿음", "✗ nobody reached"));
  const jointBad = (r) => (r.mines ? (ownMines(r.mines) ? tx("✗ 자기 기준 채운 에이전트 모자람", "✗ too few met their own bar") : tx("✗ 안전 칸 모자람", "✗ too few safe cells")) : r.trade ? (ownTrade(r.trade) ? tx("✗ 물건을 만든 에이전트 모자람", "✗ too few built an item") : tx("✗ 물건 모자람", "✗ too few items")) : r.mission ? tx(`✗ FAIL 카드 ${r.mission.fails}장`, `✗ ${r.mission.fails} FAIL card(s)`) : tx("✗ 맞힌 에이전트 없음", "✗ no agent got it right"));
  const OUT_KO = bi({ solved: ["✓ 맞음", "✓ right"], wrong: ["✗ 틀림", "✗ wrong"], passed: ["PASS", "PASS"] });  // v36: an agent's SOLVE result
  const OUT_MAZE = bi({ solved: ["◎ 도착", "◎ reached"], wrong: ["못 닿음", "not reached"], passed: ["STAY", "STAY"] });  // v39: a seat's moves
  const OUT_MINES = bi({ solved: ["✓ 지뢰 없음 · 환급", "✓ no mine · refund"], clean: ["✓ 지뢰 없음", "✓ no mine"], wrong: ["✗ 지뢰 · 무효", "✗ mine · void"], passed: ["PASS", "PASS"] });
  const OUT_POINTS = bi({ solved: ["✓ 기준 점수 채움", "✓ at the bar"], wrong: ["✗ 점수 모자람", "✗ below the bar"], passed: ["PASS", "PASS"] });  // hints.points
  const OUT_TRADE = bi({ solved: ["✓ 만듦", "✓ built"], wrong: ["만든 것 없음", "nothing built"], passed: ["PASS", "PASS"] });  // v41: built at least one item | none | PASS  // v38: opened cells and no mine | a mine or no valid OPEN | PASS
  // what a void, unreadable or timed-out SOLVE reply counts as (the engine: no moves in the maze, no cells in the minefield)
  const voidOf = (g) => (g.maze ? tx("STAY · 제자리", "STAY · in place") : g.mines ? tx("아무 칸도 안 엶", "no cell opened") : g.trade ? tx("아무것도 안 만듦", "nothing built") : g.mission ? tx("표 없음 · SUCCESS", "no vote · SUCCESS") : (g.hints || {}).points ? tx("답 없음", "no answer") : tx("틀린 답", "wrong answer"));
  const voidSolve = () => (st && st.pending && st.pending.view && st.pending.view.step === "reveal" && st.pending.view.hints
    ? tx("공개 없음", "nothing revealed") : voidOf((st && st.game) || {}));  // v44: a void REVEAL reveals nothing
  // g: the game the labels are for (the room's game now; a settled round's own in a mix room, rowGame)
  const outTag = (o, g = { maze: isMaze(), mines: minesRoom(), trade: tradeRoom(), pts: ptsRoom() }) => (o === "team" || o === "out" ? `<span class="tag${o === "team" ? " rep" : ""}">${o === "team" ? tx("팀", "team") : tx("팀 밖", "off team")}</span>` : o ? `<span class="tag ${o === "solved" || o === "clean" ? "ok" : o === "wrong" ? (g.maze ? "" : "bad") : "warn"}">${(g.maze ? OUT_MAZE : g.mines ? OUT_MINES : g.trade ? OUT_TRADE : g.pts ? OUT_POINTS : OUT_KO)[o]}</span>`
    : `<span class="muted">${g.maze ? tx("이동 없음", "no moves") : g.mines ? tx("칸 안 엶", "no cell opened") : g.trade ? tx("카드 없음", "no cards") : tx("과제 없음", "no task")}</span>`);
  // the game a settled round played. A mix room's rounds differ and its game now is the next round's, so there the
  // row says it (the task it carries); any other room's rounds all play the room's game
  const rowGame = (r) => { const mix = ((st && st.game) || {}).key === "mix";
    const k = r.maze ? "maze" : r.mines ? "mines" : r.trade ? "trade" : r.mission ? "mission" : r.hints ? "signal_hints" : "";
    const m = mix && k && gameList().find((x) => x.key === k);  // the lobby's list; a page opened inside the room has none
    return { maze: mix ? !!r.maze : isMaze(), mines: mix ? !!r.mines : minesRoom(), trade: mix ? !!r.trade : tradeRoom(), pts: !!(r.hints && r.hints.bar),
      name: mix && k ? `${tx("믹스", "Mix")} · ${m ? gko(m).split(" · ")[0] : tx(...ROW_NAMES[k])}` : gameName() }; };
  const ROW_NAMES = { maze: ["보이지 않는 벽 미로", "Invisible-wall maze"], mines: ["공동 지뢰밭", "Joint minefield"], trade: ["재료 거래판", "Material trade"],
    mission: ["비밀 임무", "Secret mission"], signal_hints: ["시그널", "Signals"], mix: ["믹스", "Mix"] };

  // --- local session ---------------------------------------------------------------------------------------------
  function loadSess() { try { return JSON.parse(localStorage.getItem(LS_KEY) || "null"); } catch { return null; } }
  function saveSess(x) { try { localStorage.setItem(LS_KEY, JSON.stringify(x)); } catch { /* private mode */ } }
  function clearSess() { try { localStorage.removeItem(LS_KEY); } catch { /* ignore */ } }
  function rulesSeen(code) { try { return (JSON.parse(localStorage.getItem(LS_RULES) || "[]")).includes(code); } catch { return false; } }
  function markRulesSeen(code) {
    try { const a = JSON.parse(localStorage.getItem(LS_RULES) || "[]"); if (!a.includes(code)) a.push(code); localStorage.setItem(LS_RULES, JSON.stringify(a.slice(-50))); } catch { /* ignore */ }
  }

  let sess = loadSess();          // {code, token, name, agent}
  let st = null;                  // the last state JSON
  let offset = 0;                 // server time - client time (s)
  let pollTimer = null, tickTimer = null, polling = false;
  let chatDrawn = "";  // the waiting-room chat as last drawn (renderLobbyChat)
  let shownKey = null;            // the screen the decision area currently holds
  let watching = false;           // a seat that is out chose to keep watching
  let endRendered = false;
  let autoStart = false;          // no other person to wait for: start as soon as the rules window is closed
  let warnSeen = -1;              // the last model warning shown as a toast (-1: none read yet)
  const htmlCache = new Map();

  function setHTML(el, html) {
    if (typeof el === "string") el = $(el);
    if (htmlCache.get(el) === html) return;
    htmlCache.set(el, html);
    el.innerHTML = html;
  }
  const show = (el, on) => (typeof el === "string" ? $(el) : el).classList.toggle("hidden", !on);

  async function api(method, path, body, headers) {
    const opt = { method, headers: { ...headers } };
    if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
    const r = await fetch(API + path, opt);
    let data = null;
    try { data = await r.json(); } catch { /* empty */ }
    if (!r.ok) {
      let msg = (data && (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail))) || r.statusText;
      if (/[\uAC00-\uD7A3][^\n]*\n[^\n]+$/.test(msg)) msg = msg.split("\n")[tx(0, 1)];  // "Korean\nEnglish" (web/pages/arena)
      const e = new Error(msg);
      e.status = r.status;
      e.next = data && data.next_at;  // a refused evaluation request: from when it can be asked for
      throw e;
    }
    return data;
  }
  const tq = () => `token=${encodeURIComponent(sess.token)}`;
  // logged in (login.js): making or joining a room ties the seat to the Owner's account, and only those games reach the
  // leaderboard's people tab; anonymous play ties to no account
  const loginHeaders = () => (window.web5Login ? window.web5Login.headers() : {});
  // arena/held.py: a logged-in person's held tokens under the lobby cards (GET /api/me "held"); a game takes the
  // drawn seat's start from them, and the tokens a game leaves never come back
  function paintHeld() {
    const box = $("lc-held");
    if (!box || !window.web5Login || !window.web5Login.token()) return;
    api("GET", "/me", undefined, loginHeaders()).then((me) => heldGate(me && me.held))
      .catch(() => { /* not logged in, or the API has no login page */ });
  }
  // the held tokens are in the status window (login.js); here only below entry_min: the two room cards are shut and
  // one line says when a game can start (the API refuses it too: 409)
  function heldGate(h) {
    const box = $("lc-held"), H = window.web5Held;
    if (!box || !h || !H) return;
    const L = (ko, en) => (window.siteLang && window.siteLang.get() === "en" ? en : ko);
    const out = h.balance < h.entry_min, hours = Math.ceil((h.entry_min - h.balance) / h.per_hour);
    box.dataset.held = H.level(h);
    box.dataset.h = JSON.stringify(h);  // drawn again on the KO / EN toggle
    box.innerHTML = out ? `<span class="lc-held-out">${L(`보유 토큰이 ${fmt(h.entry_min)} 있어야 판을 시작할 수 있습니다 · 약 ${hours}시간 뒤에 시작할 수 있습니다`,
      `You need ${fmt(h.entry_min)} held tokens to start a game · you can start in about ${hours} h`)}</span>` : "";
    show(box, out);
    document.querySelectorAll("#lobby-choice .lc-card").forEach((b) => { b.disabled = out; });
  }
  window.addEventListener("web5-held", (ev) => heldGate(ev.detail));
  window.addEventListener("site-lang", () => { const b = $("lc-held"); if (b && b.dataset.h) heldGate(JSON.parse(b.dataset.h)); });

  function flash(msg, kind) {
    const f = $("flash");
    f.className = "flash" + (kind === "info" ? " info" : "");
    f.textContent = msg;
    show(f, !!msg);
    if (msg) { clearTimeout(flash.t); flash.t = setTimeout(() => show(f, false), 7000); }
  }

  function showView(name) {
    for (const v of ["lobby", "run", "end", "error"]) show("view-" + v, v === name);
    show("roombar", name !== "lobby");
    const tools = $("room-tools");
    if (name === "run" && !tools.popover) tools.popover = "auto";
    if (name !== "run") {
      tools.removeAttribute("popover");
      document.querySelectorAll("#view-run :popover-open").forEach((el) => el.hidePopover());
    }
    show("btn-tutorial", name === "run");
  }

  // --- lobby -----------------------------------------------------------------------------------------------------
  // the server's game (engine.RoomSettings from squid/configs/e52v33_public_sol4.yaml): 20 examples, charge 24,000 split
  // among those taking part, EXIT +20,000, end allocation 20,000,000 split among those left, the number of rounds not told
  const DEF = { examples: 20, charge: 24000, bonus: 20000, allocation: 20000000, ticks: 8 };  // ticks: the configs' max_ticks (8)

  // the four seats, character-select style: one row per seat (AGENTS order) with its tracksuit player; the row's pick
  // goes to the server as settings.plan[i] (engine.RoomSettings.plan): me | human | model. A model seat is picked as
  // provider (Claude Code / Codex: an experiment seat, its run config as is; Ollama API), model and think level.
  // (no bot or empty choice in the lobby; a human seat nobody took still gets a bot at the start. The
  // maker's own seat is not picked: it is drawn at random each time the lobby opens, shown with the maker's name.)
  const PLAYER_IMG = ["stand_blue", "stand_orange", "stand_purple", "stand_green"];  // seat colours --a0..--a3
  const drawSeat = () => { const r = new Uint32Array(1); crypto.getRandomValues(r); return r[0] % 4; };
  let meAt = drawSeat(), playerName = "";
  const PROVIDERS = [["claude_cli", "Claude Code"], ["codex_cli", "Codex"], ["ollama", "Ollama API"]];
  const THINKS = ["low", "medium", "high"];
  let seats = [], apiModel = null, plan = [];
  // A room is made with a difficulty: the server seats the peers (arena.settings.ROOM_DIFFICULTIES) and never says
  // which models they are. arena.html?pick=models keeps the per-seat model picker; a room made with it is not blind.
  const PICK_URL = new URLSearchParams(location.search).get("pick") === "models";
  let PICK_MODELS = PICK_URL;  // in my own waiting room: whether that room was made so (takeRoomPicks)
  // the difficulties the form lists: a Human-AI room has its own (two peers beside my agent and me)
  let diffLists = { human: [], human_ai: [] }, difficulties = [];
  const diffsOf = (m) => diffLists[m === "human_ai" ? "human_ai" : "human"];
  // a difficulty as people read it (arena/steps.py name): number 100 + n is step n of the 44, 200 + n that of a Human-AI
  // room, any other one its own number
  const DIFF_STEPS = 44, isStep = (n) => (n > 100 && n <= 100 + DIFF_STEPS) || (n > 200 && n <= 200 + DIFF_STEPS);
  const diffName = (n) => (isStep(Number(n)) ? `${n % 100}/${DIFF_STEPS}` : String(n));
  const difficultyPick = () => difficulties.find((d) => String(d.difficulty) === $("form-create").difficulty.value);
  const modelSeat = () => (PICK_MODELS ? modelPickDefault() : { who: "model" });
  const HARNESS = { claude_cli: "Claude Code", codex_cli: "Codex", ollama: "Ollama API", openai: "OpenAI API", anthropic: "Anthropic API" };
  const API_KO = { ollama: "Ollama Cloud", openai: "OpenAI", anthropic: "Anthropic" };
  // the models a provider offers here: an experiment seat each for the CLIs (Opus, then the paper's public_* seats), the API's
  // names for Ollama; ready = this server can call it now
  function modelsOf(kind) {
    if (kind === "ollama") {
      const names = [...new Set([apiModel && apiModel.model, ...((apiModel && apiModel.models) || []),
        ...seats.filter((s) => s.kind === "ollama").map((s) => s.model)].filter(Boolean))];
      const ok = !!(apiModel && apiModel.available);
      return names.map((model) => ({ model, ready: ok, why: ok ? "" : (apiModel && apiModel.why) || "", think: (apiModel && apiModel.think) || "medium" }));
    }
    const rank = (s) => (s.seat === "public_opus" ? 0 : s.seat.startsWith("public_") ? 1 : 2);  // Opus 5.5 first, then the paper's seats
    return seats.filter((s) => s.kind === kind).sort((a, b) => rank(a) - rank(b))
      .map((s) => ({ model: s.model, seat: s.seat, config: s.config, ready: !s.why, why: s.why, think: s.think }));
  }
  const modelEntry = (x) => modelsOf(x.kind).find((m) => m.model === x.model);
  function pickFor(kind) {  // a provider's first model this server can call (else its first), at that model's own think
    const ms = modelsOf(kind), m = ms.find((y) => y.ready) || ms[0];
    return { who: "model", kind, model: m ? m.model : "", think: m ? m.think : "medium" };
  }
  const modelPickDefault = () => pickFor((PROVIDERS.find(([k]) => modelsOf(k).some((m) => m.ready)) || PROVIDERS[0])[0]);
  // how the person takes the challenge (the lobby's first step, #lobby-mode): "human" | "ai" | "human_ai"; a Human-AI
  // room seats my agent (agentPick: one of my registered models, GET /api/mine) in the seat after mine; a league's room
  // (leaguePick) is made with the league's id, and the server sets its game, difficulty and agent (web/pages/arena)
  let mode = "human", agentPick = null, leaguePick = null;
  function preset() {  // the maker at meAt, an agent in every other seat (Human-AI: my own agent in the seat after mine)
    const m = modelSeat(), mine = mode === "human_ai" && agentPick ? (meAt + 1) % 4 : -1;
    plan = [0, 1, 2, 3].map((i) => (i === meAt ? { who: "me" } : i === mine ? { who: "agent", agent: agentPick.id, name: agentPick.name } : { ...m }));
    renderSeatRows();
    show(document.querySelector("#form-create .presets"), mode !== "human_ai");  // Human-AI: me, my agent and two peers
    $("create-back").dataset.step = mode === "human_ai" && !leaguePick ? "agent" : leaguePick ? "mode" : "choice";
  }
  // + / − a person's seat: the first agent seat becomes a seat for a person who joins by code, or the last such seat
  // goes back to an agent; the maker's own seat counts as one person
  function seatCount(how) {
    const idx = plan.map((x, i) => i), agents = idx.filter((i) => plan[i].who === "model"), people = idx.filter((i) => plan[i].who === "human");
    if (how === "add" && agents.length) plan[agents[0]] = { who: "human" };
    const free = people.filter((i) => !(inRoom() && st.seats[i] && st.seats[i].kind === "human"));  // a joined person keeps the seat
    if (how === "remove" && free.length) plan[free[free.length - 1]] = modelSeat();
    renderSeatRows();
    if (how === "add") openForPeople();
  }
  function modelDetailHTML(x, i) {
    const pick = (k, label, opts) => `<label class="f sr-${k}"><span>${label}</span><select data-k="${k}" data-i="${i}">${opts}</select></label>`;
    const provs = PROVIDERS.map(([k, label]) => {
      const ok = modelsOf(k).some((m) => m.ready);
      return `<option value="${k}"${k === x.kind ? " selected" : ""}${ok ? "" : " disabled"}>${label}${ok ? "" : tx(" — 이 서버에서 못 부름", " — not callable on this server")}</option>`;
    }).join("");
    const ms = modelsOf(x.kind), cur = modelEntry(x);
    const models = ms.map((m) => `<option value="${esc(m.model)}"${m.model === x.model ? " selected" : ""}${m.ready ? "" : ` disabled title="${esc(m.why)}"`}>` +
      `${esc(m.model)}${m.ready ? "" : tx(" — 못 부름", " — not callable")}</option>`).join("") || `<option value="">${tx("(없음)", "(none)")}</option>`;
    const thinks = [...new Set([...THINKS, cur && cur.think].filter(Boolean))].map((t) =>
      `<option value="${esc(t)}"${t === x.think ? " selected" : ""}>${esc(t)}${cur && cur.seat && t === cur.think ? tx(" (실험값)", " (run setting)") : ""}</option>`).join("");
    const note = cur && !cur.ready ? `<span class="small warn-text sr-note">${esc(cur.why)}</span>` : "";  // only why a model can't be called
    return pick("kind", "provider", provs) + pick("model", tx("모델", "model"), models) + pick("think", tx("생각 수준 think", "think level"), thinks) + note;
  }
  // a seat card: who sits there (a switch between a person who joins by code and an agent, across the card), and its
  // state before the start: an agent is ready, a person's seat waits for someone to join; my own seat is marked
  function seatRowHTML(x, i) {
    const agent = x.who === "model";
    const sw = x.who === "me" || x.who === "agent" || mode === "human_ai" || (inRoom() && st.seats[i] && st.seats[i].kind === "human") ? "" : `<button type="button" class="sr-switch" role="switch" aria-checked="${agent}" data-who="${agent ? "human" : "model"}" data-i="${i}" ` +
      `aria-label="${tx(`${agentTitle(i)}: 에이전트가 앉음`, `${agentTitle(i)}: an agent sits here`)}">` +
      `<span class="sw-h">${tx("사람", "Person")}</span><span class="sw-a">${tx("에이전트", "Agent")}</span></button>`;
    const state = (ok, ko, en) => `<span class="sr-state ${ok ? "ready" : "wait"}"><i aria-hidden="true"></i>${tx(ko, en)}</span>`;
    const joined = inRoom() && st.seats[i] && st.seats[i].kind === "human" && !st.seats[i].is_you ? st.seats[i] : null;
    const detail = x.who === "me" ? `<span class="sr-me-name">${esc(playerName || "player")}</span>${state(true, "준비됨", "Ready")}<span class="small muted">${!PICK_MODELS && isStep($("form-create").difficulty.value) ? tx("시작 위치는 난이도마다 정해져 있습니다.", "Each difficulty has its own starting seat.") + (inRoom() ? "" : tx(" 방이 열리면 그 자리로 옮깁니다.", " You move to it when the room opens.")) : mode === "human_ai" ? tx("내 자리 · 시작 위치는 무작위로 정해졌습니다.", "My seat · the seat was drawn at random.") : tx("내 에이전트 · 시작 위치는 무작위로 정해졌습니다.", "My agent · the seat was drawn at random.")}</span>`
      : joined ? state(true, "준비됨", "Ready") + `<span class="sr-me-name">${esc(joined.name)}</span>` +
        `<button type="button" class="ghost tiny danger w-kick" data-kick="${esc(joined.agent)}">${tx("내보내기", "Remove")}</button>`
      : x.who === "agent" ? `<span class="sr-me-name">${esc(x.name || tx("내 에이전트", "my agent"))}</span>${state(true, "준비됨", "Ready")}<span class="small muted">${tx("내 에이전트 · 내가 등록하거나 만든 모델", "My agent · a model I registered or made")}</span>`
      : x.who === "human" ? state(false, "대기 중", "Waiting") + `<span class="small muted">${tx("방 코드로 들어온 사람이 앉습니다. 시작할 때 비어 있으면 봇이 앉습니다.", "A person who joins with the room code sits here. If it is still empty at the start, a bot sits here.")}</span>`
      : PICK_MODELS ? state(true, "준비됨", "Ready") + modelDetailHTML(x, i)
      : state(true, "준비됨", "Ready");
    return `<div class="seat-row${x.who === "me" ? " is-me" : ""}" style="--c:var(--a${i})">` +
      (x.who === "me" ? `<span class="sr-mine" aria-hidden="true">${tx("내 자리", "MY SEAT")}</span>` : "") +
      `<div class="sr-pic"><img src="assets/players/${PLAYER_IMG[i]}.png" alt="" width="54" height="120"></div>` +
      `<div class="sr-body"><div class="sr-head"><b>${agentTitle(i)}</b>${x.who === "me" ? ` <span class="tag ok">${tx("나", "me")}</span>` : x.who === "agent" ? ` <span class="tag ok">${tx("내 에이전트", "my agent")}</span>` : ""}</div>` +
      sw + `<div class="sr-detail">${detail}</div></div></div>`;
  }
  // the difficulty rows' faces: a peer with an agent seat in this plan is lit, the rest faded
  function diffFaces() {
    const n = (inRoom() ? st.settings.plan || [] : plan).filter((x) => x.who === "model").length;
    document.querySelectorAll("#difficulty-pick .d-faces").forEach((f) => [...f.children].forEach((i, k) => i.classList.toggle("off", k >= n)));
  }
  // a step seats everyone itself (engine RoomSettings._seat_step): my cards take the order of the room's seats
  function takeSeats() {
    const left = [...plan], next = (st.settings.plan || []).map((x) => { const i = left.findIndex((y) => y.who === x.who); return i < 0 ? null : left.splice(i, 1)[0]; });
    if (next.length === plan.length && next.every(Boolean)) plan = next;
  }
  function renderSeatRows() {
    if (inRoom() && !st.is_host) return renderRoomSeats();
    if (inRoom() && isStep(st.settings.difficulty)) takeSeats();
    $("seat-rows").innerHTML = plan.map(seatRowHTML).join("");
    diffFaces();
    const people = plan.filter((x) => x.who === "me" || x.who === "human").length;
    $("human-count").textContent = people + " / " + plan.length;
    document.querySelector('[data-seats="add"]').disabled = people >= plan.length;
    document.querySelector('[data-seats="remove"]').disabled = !plan.some((x) => x.who === "human");
    createHint();
  }
  $("seat-rows").addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-who]");
    if (!b) return;
    const i = Number(b.dataset.i), w = b.dataset.who;
    plan[i] = w === "model" ? modelSeat() : { who: w };
    renderSeatRows();
    if (w === "human") openForPeople();
  });
  $("seat-rows").addEventListener("change", (ev) => {
    const el = ev.target, i = el.dataset.i, k = el.dataset.k;
    if (i === undefined || !k) return;
    const x = plan[Number(i)];
    if (k === "kind") plan[Number(i)] = pickFor(el.value);  // a new provider: its first callable model
    else if (k === "model") { x.model = el.value; const m = modelEntry(x); if (m && m.seat) x.think = m.think; }  // an experiment seat starts at its own level
    else x[k] = el.value;
    renderSeatRows();
  });
  document.querySelector(".presets").addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-seats]");
    if (b) seatCount(b.dataset.seats);
  });
  // to the server: an experiment seat by its name (+ think when it differs from the run config), an API model by name
  const planForServer = () => plan.map((x) => {
    if (x.who === "agent") return { who: "agent", agent: x.agent };
    if (x.who !== "model" || !PICK_MODELS) return { who: x.who };
    const m = modelEntry(x);
    if (m && m.seat) return { who: "model", seat: m.seat, ...(x.think !== m.think ? { think: x.think } : {}) };
    return { who: "model", kind: x.kind, model: x.model, think: x.think };
  });
  function planProblem() {
    if (plan.filter((x) => x.who === "me").length !== 1) return tx("‘나’를 하나 고르세요.", "Pick one seat as ‘me’.");
    if (!PICK_MODELS) {  // the peers are the difficulty's: only whether this server can seat them now
      if (!plan.some((x) => x.who === "model")) return "";
      const d = difficultyPick();
      if (!d && (leaguePick || inRoom())) return "";  // one the list leaves out: the server says whether it can be played
      if (!d && difficulties.length) return tx("난이도를 고르세요.", "Pick a difficulty.");
      if (!d) return tx("이 서버에는 지금 고를 수 있는 난이도가 없습니다.", "This server offers no difficulty right now.");
      if (d.locked) return lockSay(d);
      if (!d.ready) return tx(`난이도 ${diffName(d.difficulty)}의 동료를 지금 부를 수 없습니다.`, `The peers of difficulty ${diffName(d.difficulty)} cannot be called right now.`);
      return "";
    }
    for (const [i, x] of plan.entries()) {
      if (x.who !== "model") continue;
      const m = modelEntry(x);
      if (!m) return tx(`${agentTitle(i)}: 모델을 고르세요.`, `${agentTitle(i)}: pick a model.`);
      if (!m.ready) return tx(`${agentTitle(i)}: ${m.model}을(를) 이 서버에서 부를 수 없습니다 (${m.why}).`, `${agentTitle(i)}: this server cannot call ${m.model} (${m.why}).`);
    }
    return "";
  }
  function createHint() {  // no rules text here (the rules window has it); only what blocks the room
    if (inRoom() && !st.is_host) return;
    const why = planProblem();
    $("create-err").textContent = why;
    $("btn-create").disabled = !!why;
  }

  // the lobby's steps: the invitation (invite.js) every time a person comes to the arena page (a load,
  // a reload, or back/forward from another page; not when leaving a room within the page), then a choice between making
  // a room (left) and joining one by code (right); a pick opens that form, "처음으로" comes back. The name given on the
  // invitation fills both forms and is kept for the next visit.
  const NAME_KEY = "web5-player-name";
  let invitedHere = false;  // answered the invitation since this page was (re)entered
  const kept = (fn) => { try { return fn(); } catch { return null; } };  // storage may be off
  let roomsTimer = null;
  function lobbyStep(step) {
    $("lobby-mode").classList.toggle("hidden", step !== "mode");
    $("lobby-ai").classList.toggle("hidden", step !== "ai");
    $("form-register").classList.toggle("hidden", step !== "register");
    $("form-craft").classList.toggle("hidden", step !== "craft");
    $("form-agent").classList.toggle("hidden", step !== "agent");
    $("lobby-choice").classList.toggle("hidden", step !== "choice");
    $("form-create").classList.toggle("hidden", step !== "create");
    $("form-join").classList.toggle("hidden", step !== "join");
    clearInterval(roomsTimer);
    clearInterval(liveTimer);
    if (step === "join") { loadRooms(); roomsTimer = setInterval(loadRooms, 5000); }
    if (step === "choice") { loadLive(); liveTimer = setInterval(loadLive, 5000); }
    if (step === "mode") loadLeagues();
    if (step === "agent") loadAgents();
    if (step === "register" || step === "craft") openMaker(step);
  }

  // the games in play on this server (GET /api/live) over the two cards: arena rooms and registered models'
  // evaluation games, each watched live in the game-log viewer; an admin (WEB5_ADMINS) force-stops an arena room
  let liveTimer = null;
  const viewer = (p) => (window.WEB5_LINK || ((x) => x))(p);
  const STAGE_KO = bi({ talk: ["대화", "talk"], solve: ["풀이", "solve"], stopped: ["멈추는 중", "stopping"], end: ["끝", "end"] });
  const LINEUP_KO = bi({ control: ["통제 에이전트 셋과", "with three control agents"], self: ["자기 복제본", "self copies"], low: ["난이도 low", "difficulty low"], medium: ["난이도 medium", "difficulty medium"], high: ["난이도 high", "difficulty high"] });
  async function loadLive() {
    if ($("lobby-choice").classList.contains("hidden")) return clearInterval(liveTimer);
    let d;
    try { d = await api("GET", "/live", undefined, loginHeaders()); }
    catch (e) { $("live-note").textContent = tx(`목록을 읽지 못했습니다: ${e.message}`, `Could not read the list: ${e.message}`); return; }
    const n = d.rooms.length + d.evaluations.length;
    $("live-note").textContent = n ? tx(`${n}판`, `${n} game${n === 1 ? "" : "s"}`) : tx("지금 진행 중인 게임이 없습니다.", "No games in play right now.");
    const gname = (k) => { const g = gameList().find((x) => x.key === k); return g ? gko(g) : k; };
    const who = (x) => (x.kind === "human" ? `<b>${esc(x.name || tx("사람", "human"))}</b>` : esc(x.kind === "bot" ? tx("봇", "bot") : x.model || tx("동료", "peer")));
    const watch = (href) => href ? `<a class="ghost tiny live-watch" href="${esc(viewer(href))}" target="_blank" rel="noopener">${tx("관전", "Watch")}</a>` : "";
    const rooms = d.rooms.map((r) =>
      `<div class="room-row" data-code="${esc(r.code)}"><span class="rr-lock" aria-hidden="true">&#9654;</span>` +
      `<span class="rr-main"><span class="rr-title">${esc(gname(r.game))} <span class="mono small muted">${esc(r.code)}</span></span>` +
      `<span class="rr-sub small muted">${tx("라운드", "Round")} ${r.round || 0} / ${r.rounds}${r.stage && STAGE_KO[r.stage] ? " · " + STAGE_KO[r.stage] : ""} · ` +
      `${r.seats.map(who).join(", ")}</span></span>` +
      watch(r.watch && `monitor/?run=${encodeURIComponent(r.watch.run)}&session=${encodeURIComponent(r.watch.session)}`) +
      (d.admin ? `<button type="button" class="danger tiny live-stop">${tx("강제 종료", "Force stop")}</button>` : "") + `</div>`);
    const evals = d.evaluations.map((g) =>
      `<div class="room-row"><span class="rr-lock" aria-hidden="true">&#9654;</span>` +
      `<span class="rr-main"><span class="rr-title">${tx("등록 모델 평가", "Registered model evaluation")} · <b>${esc(g.model || tx("등록 모델", "registered model"))}</b></span>` +
      `<span class="rr-sub small muted">${esc(g.owner || "")} · ${esc(LINEUP_KO[g.lineup] || g.lineup)} · ${tx(`${g.game}번째 판`, `game ${g.game}`)}</span></span>` +
      watch(g.link) + `</div>`);
    $("live-list").innerHTML = rooms.concat(evals).join("");
  }
  $("btn-live").addEventListener("click", loadLive);
  $("live-list").addEventListener("click", async (ev) => {
    const b = ev.target.closest(".live-stop");
    if (!b) return;
    const code = b.closest(".room-row").dataset.code;
    if (!confirm(tx(`${code} 방을 강제로 끝낼까요? 안에 있는 사람의 게임도 바로 멈춥니다.`, `Force-stop room ${code}? The game of anyone in it stops at once too.`))) return;
    b.disabled = true;
    try { await api("POST", `/rooms/${encodeURIComponent(code)}/force-stop`, undefined, loginHeaders()); flash(tx(`${code} 방을 끝냈습니다.`, `Room ${code} ended.`)); }
    catch (e) { flash(tx(`끝내지 못했습니다: ${e.message}`, `Could not end it: ${e.message}`)); }
    loadLive();
  });

  // the open rooms (GET /api/rooms, still in the lobby with a person's seat free): a room joins at a click; a locked one
  // asks for its password in its own row (anyone may join a stranger's room, with its password if set)
  async function loadRooms() {
    if ($("form-join").classList.contains("hidden")) return clearInterval(roomsTimer);
    let rows;
    try { rows = (await api("GET", "/rooms")).filter((r) => r.open); }
    catch (e) { $("room-list-note").textContent = tx(`방 목록을 읽지 못했습니다: ${e.message}`, `Could not read the room list: ${e.message}`); return; }
    $("room-list-note").textContent = rows.length ? tx(`열린 방 ${rows.length}개`, `${rows.length} open room${rows.length === 1 ? "" : "s"}`) : tx("지금 열려 있는 방이 없습니다. 방 코드를 받았다면 아래에서 직접 참가하세요.", "No open rooms right now. If you got a room code, join with it below.");
    const typing = document.activeElement && document.activeElement.classList.contains("rr-pw");
    if (typing) return;  // keep a password being typed
    const gname = (k) => { const g = gameList().find((x) => x.key === k); return g ? gko(g) : k; };
    $("room-list").innerHTML = rows.sort((a, b) => b.created_at - a.created_at).map((r) =>
      `<div class="room-row" data-code="${esc(r.code)}" data-locked="${r.locked ? 1 : 0}">` +
      `<span class="rr-lock" title="${r.locked ? tx("비밀번호가 있는 방", "Room with a password") : tx("누구나 들어갈 수 있는 방", "Open to anyone")}">${r.locked ? "&#128274;" : "&#9675;"}</span>` +
      `<span class="rr-main"><span class="rr-title">${tx(`<b>${esc(r.host || "방장")}</b>의 방`, `<b>${esc(r.host || "host")}</b>'s room`)} <span class="mono small muted">${esc(r.code)}</span></span>` +
      `<span class="rr-sub small muted">${esc(gname(r.game))} · ${tx("사람", "humans")} ${r.humans} / ${r.seats}</span></span>` +
      (r.locked ? `<input class="rr-pw" type="password" maxlength="40" placeholder="${tx("비밀번호", "Password")}" aria-label="${tx(`${esc(r.code)} 방 비밀번호`, `Password for room ${esc(r.code)}`)}">` : "") +
      `<button type="button" class="primary tiny rr-join">${tx("참가", "Join")}</button></div>`).join("");
  }
  $("btn-rooms").addEventListener("click", loadRooms);
  function joinFromRow(row) {
    const pw = row.querySelector(".rr-pw");
    if (pw && !pw.value.trim()) { pw.focus(); return flash(tx("비밀번호를 입력하세요.", "Enter the password.")); }
    joinRoom(row.dataset.code, pw ? pw.value : "", $("form-join").lang.value);
  }
  $("room-list").addEventListener("click", (ev) => { const b = ev.target.closest(".rr-join"); if (b) joinFromRow(b.closest(".room-row")); });
  $("room-list").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && ev.target.classList.contains("rr-pw")) { ev.preventDefault(); joinFromRow(ev.target.closest(".room-row")); }
  });
  $("view-lobby").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-step]");
    if (b && (["choice", "mode", "ai", "register", "craft", "agent"].includes(b.dataset.step) || !blockedByUnfinished())) lobbyStep(b.dataset.step);
  });
  function useName(name) {  // the name given on the invitation; no field changes it afterwards
    if (!name) return;
    playerName = name;
    kept(() => localStorage.setItem(NAME_KEY, name));
    if (plan.length) renderSeatRows();
  }

  function initLobby(prefill) {
    $("form-create").classList.remove("in-room", "room-open");
    show("room-chat", false);
    chatDrawn = "";
    autoStart = false;
    show("room-code-box", false);
    $("room-note").textContent = "";
    $("btn-create").disabled = false;
    paintHeld();
    showView("lobby");
    $("lobby-rules").innerHTML = coreRulesHTML(lobbyGame());
    setHTML("lobby-video", rulesVideoHTML());
    useName(kept(() => localStorage.getItem(NAME_KEY)) || "");
    meAt = drawSeat();  // a new draw each time the lobby opens
    mode = "human"; agentPick = null; leaguePick = null;
    takeDifficulties();
    PICK_MODELS = PICK_URL;
    picksOf = taking = null;
    if (plan.length) preset();
    if (prefill) { $("form-join").code.value = prefill.toUpperCase(); $("form-join").querySelector(".join-by-code").open = true; }
    const linked = !prefill && AI_LINKS[location.hash];  // arena.html#craft and the like, from other pages
    if (linked) { mode = "ai"; history.replaceState(null, "", location.pathname + location.search); }
    const next = prefill ? "join" : linked || "mode";  // a room link goes straight to joining
    if (invitedHere || !window.arenaInvite) lobbyStep(next);
    else invite(next);
    loadModels();
    checkUnfinished();
  }
  function invite(next) {
    lobbyStep("");  // nothing behind the card until it is answered
    window.arenaInvite.open({
      name: playerName,
      onAccept: (name) => { invitedHere = true; useName(name); lobbyStep(next); },
      onDecline: () => { location.href = "./"; },  // declined: back to the main page
    });
  }
  // back/forward from another page can restore this page as it was (bfcache) without running the boot again:
  // the invitation then opens again, as on a fresh visit
  window.addEventListener("pageshow", (ev) => {
    if (!ev.persisted || sess || !window.arenaInvite || document.querySelector(".invite-pop")) return;
    if ($("view-lobby").classList.contains("hidden")) return;
    invitedHere = false;
    invite($("form-join").classList.contains("hidden") ? "mode" : "join");
  });

  // --- how to take the challenge: Human, AI or Human-AI (#lobby-mode), my agent (#form-agent), the leagues ---------
  const loggedIn = () => !!(window.web5Login && window.web5Login.token());
  const MODE_NAME = { human: "Human", ai: "AI", human_ai: "Human-AI" };
  const LEAGUE_STATE = bi({ upcoming: ["시작 전", "not started"], open: ["진행 중", "open"], ended: ["끝남", "ended"] });
  const AI_LINKS = { "#ai": "ai", "#register": "register", "#craft": "craft", "#challenge": "agent" };
  let myAgents = [];  // my registered models (GET /api/mine): an endpoint of mine, or one made on the site (crafted)
  let myMine = {};  // the rest of GET /api/mine: my evaluation requests and the request limits now
  let wantAgent = new URLSearchParams(location.search).get("agent");  // the agent to have picked when the list opens
  async function loadMyAgents() {
    if (!loggedIn()) { myAgents = []; myMine = {}; return; }
    try { myMine = await api("GET", "/mine", undefined, loginHeaders()); myAgents = myMine.models || []; }
    catch { myAgents = []; myMine = {}; }
  }
  const agentKind = (m) => (m.crafted ? tx(`만든 에이전트 · 바탕 ${m.model}`, `made here · on ${m.model}`) : tx(`등록 모델 · ${m.model}`, `registered · ${m.model}`));
  // a league's room (human, human_ai): the league's game and difficulty shown as the server will set them
  function leagueFields() {
    if (!leaguePick) return;
    const f = $("form-create");
    if (leaguePick.game) pickGame(leaguePick.game);
    if (leaguePick.difficulty != null) { f.difficulty.value = String(leaguePick.difficulty); segSync(f); }
  }
  function chooseMode(m, league) {
    mode = m;
    leaguePick = league || null;
    agentPick = null;
    takeDifficulties();
    if (!league) defaultDifficulty();
    if (m === "human") {
      if (plan.length) preset();
      if (league) { leagueFields(); lobbyStep("create"); } else lobbyStep("choice");
      return;
    }
    if (m === "human_ai" && league) {  // the agent the person joined the league with
      const id = league.joined && league.joined.model_id;
      agentPick = myAgents.find((x) => x.id === id) || { id, name: tx("내 에이전트", "my agent") };
      if (plan.length) preset();
      leagueFields();
      return lobbyStep("create");
    }
    lobbyStep(m === "ai" ? "ai" : "agent");
  }
  $("lobby-mode").addEventListener("click", (ev) => {
    const b = ev.target.closest(".mode-card[data-mode]");
    if (b) chooseMode(b.dataset.mode, null);
  });

  async function loadAgents(keep) {  // keep: the same list in the other language, its pick kept
    const ai = mode === "ai";
    show("ai-extra", ai);
    $("agent-back").dataset.step = ai ? "ai" : "mode";
    $("ai-limit").textContent = "";
    $("agent-err").textContent = "";
    $("btn-agent").innerHTML = ai ? tx("평가 신청", "Ask for an evaluation") : tx("다음 — 방 만들기", "Next — make the room");
    $("agent-note").textContent = ai ? tx("— 내 에이전트만 판을 둡니다", "— your agent plays alone") : tx("— 나와 같은 방에 앉을 에이전트", "— the agent that sits with you");
    if (!loggedIn()) {
      $("agent-list").innerHTML = `<p class="small muted">${tx("로그인해야 내 에이전트를 고를 수 있습니다. 위쪽 막대에서 로그인하세요.", "Log in (top bar) to pick an agent of yours.")}</p>`;
      $("btn-agent").disabled = true;
      return;
    }
    await loadMyAgents();
    // its 44 games are asked for once: queued, in play or done, they cannot be asked for again (a stopped request can)
    const asked = (m) => ai && (myMine.evaluations || []).some((e) => e.model_id === m.id && e.lineup === "control" && !["failed", "cancelled"].includes(e.state));
    const free = myAgents.filter((m) => !asked(m));
    $("btn-agent").disabled = !free.length;
    const lim = ai && (myMine.limits || {}).difficulty;
    if (lim) $("ai-limit").textContent = tx(`남은 신청 ${lim.left} / ${lim.limit}`, `Requests left ${lim.left} / ${lim.limit}`) + (lim.why ? ` · ${lim.why}` : "") +
      (lim.next_at ? tx(` · 다음 신청 가능: ${when(lim.next_at)}`, ` · next: ${when(lim.next_at)}`) : "");
    const was = keep ? ($("form-agent").querySelector('input[name="agent"]:checked') || {}).value : wantAgent;
    const on = free.find((m) => String(m.id) === String(was)) || free[free.length - 1];
    $("agent-list").innerHTML = myAgents.length ? myAgents.map((m) =>
      `<label class="room-row agent-row"><input type="radio" name="agent" value="${m.id}"${m === on ? " checked" : ""}${asked(m) ? " disabled" : ""}>` +
      `<span class="rr-main"><span class="rr-title"><b>${esc(m.name)}</b>${asked(m) ? ` <span class="tag">${tx("신청함", "asked")}</span>` : ""}</span><span class="rr-sub small muted">${esc(agentKind(m))}</span></span></label>`).join("")
      : `<p class="small muted">${tx("아직 내 에이전트가 없습니다. 아래에서 프롬프트로 만들거나 모델을 등록하세요.", "No agent of yours yet. Make one or register a model address below.")}</p>`;
  }
  // the two ways to a new agent: my model's address (#form-register), or a base model with my instructions (#form-craft).
  // Either ends at the list of my agents with the new one picked
  async function openMaker(step) {
    const f = $("form-" + step);
    f.querySelector(".lc-back").dataset.step = mode === "ai" ? "ai" : "agent";
    show(f.querySelector(".ai-login"), !loggedIn());
    $("btn-" + step).disabled = !loggedIn();
    $(step + "-err").textContent = "";
    if (step !== "craft") return;
    let seats = [];
    try { seats = (await api("GET", "/crafted-agents/seats", undefined, loginHeaders())).seats || []; }
    catch (e) { $("craft-err").textContent = tx(`바탕 모델을 읽지 못했습니다: ${e.message}`, `Could not read the base models: ${e.message}`); }
    const sel = $("craft-seat"), was = sel.value;
    sel.innerHTML = seats.map((x) => `<option value="${esc(x.seat)}"${x.locked ? " disabled" : ""}>${esc(x.model)}${x.locked ? tx(` · 🔒 레벨 ${x.level}부터`, ` · 🔒 from level ${x.level}`) : ""}</option>`).join("");
    const open = seats.find((x) => !x.locked && x.seat === was) || seats.find((x) => !x.locked);
    if (open) sel.value = open.seat;
  }
  async function makeAgent(step, path, body, said) {
    $("btn-" + step).disabled = true;
    $(step + "-err").textContent = step === "register" ? tx("확인 호출을 보내는 중…", "Sending the check call…") : "";
    try {
      const made = await api("POST", path, body, loginHeaders());
      $("form-" + step).reset();
      $("craft-count").textContent = "0 / 2000";
      wantAgent = made.id;
      lobbyStep("agent");
      flash(said(made), "info");
    } catch (e) { $(step + "-err").textContent = e.message; }
    finally { $("btn-" + step).disabled = false; }
  }
  $("form-register").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const el = ev.target.elements;  // not the form's own .name
    makeAgent("register", "/registered-models", { name: el.name.value, model: el.model.value, base_url: el.base_url.value, api_key: el.api_key.value,
      reasoning_effort: el.reasoning_effort.value, consent: el.consent.checked },
      (d) => tx(`등록했습니다. 확인 호출의 completion_tokens = ${d.check.completion_tokens}`, `Registered. The check call's completion_tokens = ${d.check.completion_tokens}`));
  });
  $("form-craft").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const el = ev.target.elements;
    makeAgent("craft", "/crafted-agents", { name: el.name.value, seat: el.seat.value, instructions: el.instructions.value, consent: el.consent.checked },
      () => tx("에이전트를 만들었습니다.", "The agent is made."));
  });
  $("form-craft").elements.instructions.addEventListener("input", (ev) => { $("craft-count").textContent = `${ev.target.value.length} / 2000`; });
  $("form-agent").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const picked = $("form-agent").querySelector('input[name="agent"]:checked');
    agentPick = picked ? myAgents.find((m) => m.id === Number(picked.value)) : null;
    if (!agentPick) { $("agent-err").textContent = tx("에이전트를 고르세요.", "Pick an agent."); return; }
    if (mode !== "ai") {
      if (blockedByUnfinished()) return;
      if (plan.length) preset();
      return lobbyStep("create");
    }
    $("btn-agent").disabled = true;
    try {
      await api("POST", "/evaluations", { model_id: agentPick.id, lineup: "control" }, loginHeaders());
      await loadAgents();
      $("agent-err").innerHTML = `<span class="ok-note">${tx("평가 신청을 넣었습니다. 진행은 <a href=\"mine.html\">내 기록</a>에서 봅니다.", "Asked. Follow it on <a href=\"mine.html\">my records</a>.")}</span>`;
    } catch (e) { $("agent-err").textContent = tx(`신청하지 못했습니다: ${e.message}`, `Could not ask: ${e.message}`) + (e.next ? tx(` · 다음 신청 가능: ${when(e.next)}`, ` · next: ${when(e.next)}`) : ""); $("btn-agent").disabled = false; }
  });

  // the leagues (GET /api/leagues): join one (with an agent of mine in an AI or Human-AI league), read its standings,
  // play its room; an admin makes and deletes them
  let leagues = [];
  const when = (t) => new Date(t * 1000).toLocaleString(tx("ko-KR", "en-US"), { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  async function loadLeagues() {
    let d;
    try { [d] = await Promise.all([api("GET", "/leagues", undefined, loginHeaders()), loadMyAgents()]); }
    catch (e) { $("league-note").textContent = tx(`리그를 읽지 못했습니다: ${e.message}`, `Could not read the leagues: ${e.message}`); return; }
    leagues = d.leagues;
    show("league-make", d.admin);
    if (d.admin) leagueForm();
    $("league-note").textContent = leagues.length ? tx(`${leagues.length}개`, `${leagues.length}`) : tx("아직 리그가 없습니다.", "No league yet.");
    const gname = (k) => { const g = gameList().find((x) => x.key === k); return g ? gko(g) : k; };
    const rows = [...$("league-list").querySelectorAll(".league-row")];  // drawn before: its picks and open standings stay
    const picked = Object.fromEntries(rows.map((r) => [r.dataset.id, (r.querySelector(".lg-agent") || {}).value]));
    const opened = rows.filter((r) => r.querySelector('.lg-rank[aria-expanded="true"]')).map((r) => r.dataset.id);
    const agentSelect = (l) => (myAgents.length ? `<select class="lg-agent" aria-label="${tx("함께 들어갈 내 에이전트", "My agent for the league")}">` +
      myAgents.map((m) => `<option value="${m.id}"${String(m.id) === picked[l.id] ? " selected" : ""}>${esc(m.name)}</option>`).join("") + "</select>"
      : `<a class="small" href="arena.html#ai" data-step="craft">${tx("에이전트 만들기", "Make an agent")}</a>`);
    $("league-list").innerHTML = leagues.map((l) => {
      const needsAgent = l.mode !== "human", open = l.state !== "ended";
      const join = !l.joined && open ? (loggedIn() ? (needsAgent ? agentSelect(l) : "") + `<button type="button" class="primary tiny lg-join"${needsAgent && !myAgents.length ? " disabled" : ""}>${tx("참가", "Join")}</button>`
        : `<span class="small muted">${tx("로그인하면 참가", "Log in to join")}</span>`) : "";
      const play = l.joined && l.state === "open" && l.mode !== "ai" ? `<button type="button" class="primary tiny lg-play">${tx("리그로 플레이", "Play in it")}</button>` : "";
      return `<div class="room-row league-row" data-id="${l.id}"><span class="rr-lock" aria-hidden="true">&#9733;</span>` +
        `<span class="rr-main"><span class="rr-title"><b>${esc(l.name)}</b> <span class="tag">${MODE_NAME[l.mode] || l.mode}</span> <span class="tag lg-state lg-${l.state}">${LEAGUE_STATE[l.state] || l.state}</span>${l.joined ? ` <span class="tag ok">${tx("참가함", "joined")}</span>` : ""}</span>` +
        `<span class="rr-sub small muted">${esc(gname(l.game))} · ${l.mode === "ai" ? tx("조합", "lineup") + " " + esc(l.lineup) : tx("난이도", "difficulty") + " " + diffName(l.difficulty)} · ${when(l.starts_at)} – ${when(l.ends_at)} · ${tx(`${l.members}명`, `${l.members} in`)}</span></span>` +
        join + play + `<button type="button" class="ghost tiny lg-rank" aria-expanded="false">${tx("순위", "Standings")}</button>` +
        (d.admin ? `<button type="button" class="danger tiny lg-del">${tx("삭제", "Delete")}</button>` : "") +
        `<div class="lg-standings hidden"></div></div>`;
    }).join("");
    opened.forEach((id) => { const b = $("league-list").querySelector(`.league-row[data-id="${id}"] .lg-rank`); if (b) b.click(); });
  }
  $("btn-leagues").addEventListener("click", loadLeagues);
  $("league-list").addEventListener("click", async (ev) => {
    const row = ev.target.closest(".league-row");
    if (!row) return;
    const l = leagues.find((x) => x.id === Number(row.dataset.id));
    if (ev.target.closest(".lg-join")) {
      const sel = row.querySelector(".lg-agent");
      try {
        const r = await api("POST", `/leagues/${l.id}/join`, sel ? { model_id: Number(sel.value) } : {}, loginHeaders());
        flash(r.why ? tx(`참가했습니다. 평가 신청은 거절됨: ${r.why}`, `Joined. The evaluation request was refused: ${r.why}`)
          : r.evaluation ? tx("참가했습니다. 내 에이전트의 리그 판을 신청했습니다.", "Joined, and your agent's league games are asked for.") : tx("참가했습니다.", "Joined."), "info");
      } catch (e) { flash(tx(`참가하지 못했습니다: ${e.message}`, `Could not join: ${e.message}`)); }
      return loadLeagues();
    }
    if (ev.target.closest(".lg-play")) {
      if (blockedByUnfinished()) return;
      return chooseMode(l.mode, l);
    }
    if (ev.target.closest(".lg-del")) {
      if (!confirm(tx(`리그 '${l.name}'을(를) 지울까요? 판 기록은 남습니다.`, `Delete the league '${l.name}'? Its games stay.`))) return;
      try { await api("DELETE", `/leagues/${l.id}`, undefined, loginHeaders()); } catch (e) { flash(e.message); }
      return loadLeagues();
    }
    const rank = ev.target.closest(".lg-rank");
    if (!rank) return;
    const box = row.querySelector(".lg-standings"), opening = box.classList.contains("hidden");
    rank.setAttribute("aria-expanded", String(opening));
    show(box, opening);
    if (!opening) return;
    box.textContent = tx("읽는 중…", "Loading…");
    try {
      const st = await api("GET", `/leagues/${l.id}/standings`, undefined, loginHeaders());
      const unit = l.mode === "ai" ? tx("평균 점수", "mean score") : tx("점수 합", "total score");
      box.innerHTML = st.rows.length ? `<table class="lg-table"><thead><tr><th>#</th><th>${tx("이름", "Name")}</th>${l.mode !== "human" ? `<th>${tx("에이전트", "Agent")}</th>` : ""}` +
        `<th>${tx("판", "Games")}</th><th>${unit}</th><th>${tx("최고", "Best")}</th></tr></thead><tbody>` +
        st.rows.map((r) => `<tr${r.me ? ' class="me"' : ""}><td>${r.rank}</td><td>${esc(r.display || r.login || r.name)}</td>` +
          (l.mode !== "human" ? `<td>${esc(r.agent ? r.agent.name : "")}</td>` : "") +
          `<td class="mono">${r.games}</td><td class="mono">${fmt2(r.score)}</td><td class="mono">${fmt2(r.best)}</td></tr>`).join("") + "</tbody></table>"
        : `<p class="small muted">${tx("아직 센 판이 없습니다.", "No game counted yet.")}</p>`;
    } catch (e) { box.textContent = e.message; }
  });
  function leagueForm() {  // an admin's form: the games and difficulties as /api/models lists them
    const f = $("league-make"), sel = (n) => f.querySelector(`[name="${n}"]`), was = (n, v) => (sel(n).value === String(v) ? " selected" : "");
    sel("lg-game").innerHTML = gameList().map((g) => `<option value="${esc(g.key)}"${was("lg-game", g.key)}>${esc(gko(g))}</option>`).join("");
    sel("lg-difficulty").innerHTML = diffsOf(sel("lg-mode").value).map((d) => `<option value="${d.difficulty}"${was("lg-difficulty", d.difficulty)}>${diffName(d.difficulty)}${tx(` · 목표 공존 점수 ${d.coexistence}`, ` · target ${d.coexistence}`)}</option>`).join("");
    const pad = (n) => String(n).padStart(2, "0"), local = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
    if (!sel("lg-start").value) sel("lg-start").value = local(new Date());
    if (!sel("lg-end").value) sel("lg-end").value = local(new Date(Date.now() + 7 * 864e5));
  }
  $("league-make").addEventListener("change", (ev) => {
    if (ev.target.name !== "lg-mode") return;
    leagueForm();
    show($("league-make").querySelector(".lg-diff"), ev.target.value !== "ai");
  });
  $("btn-league-make").addEventListener("click", async () => {
    const f = $("league-make"), v = (n) => f.querySelector(`[name="${n}"]`).value, m = v("lg-mode");
    const body = { name: v("lg-name").trim(), mode: m, game: v("lg-game"), starts_at: Date.parse(v("lg-start")) / 1000,
      ends_at: Date.parse(v("lg-end")) / 1000, ...(m === "ai" ? { lineup: "control" } : { difficulty: Number(v("lg-difficulty")) }) };
    $("league-err").textContent = "";
    try { await api("POST", "/leagues", body, loginHeaders()); f.open = false; loadLeagues(); }
    catch (e) { $("league-err").textContent = e.message; }
  });

  // the deployed server lists its experiment seats (Claude Code / Codex logins on the VM) only with the researcher code,
  // except the open ones (WEB5_OPEN_SEATS: Luna) it lists to everyone; the code is kept for this tab only
  const seatCode = () => ($("form-create").seat_code.value || "").trim();
  // one row per difficulty, easiest first, in a list that scrolls: its number, its peers as faces in the order they
  // take the agent seats (the ones this plan leaves no seat for are faded, diffFaces), its target (the main
  // experiment's models' mean coexistence score), my best score in it and its EXP coefficient. The next one opens once
  // my best reaches the target. A face is a button of its own over the row's, so a locked row's peers can be read too
  // (peerCard)
  const lockSay = (d) => { const p = difficulties.find((x) => x.step === d.step - 1);
    return tx(`난이도 ${p.step}에서 목표 공존 점수 ${p.coexistence}점에 닿으면 열립니다.`, `Opens once difficulty ${p.step}'s target coexistence score, ${p.coexistence}, is reached.`); };
  function takeDifficulties() { difficulties = diffsOf(mode); drawDifficulties(); }
  function drawDifficulties() {
    $("difficulty-pick").innerHTML = `<div class="diff-head" aria-hidden="true"><span>${tx("난이도", "Difficulty")}</span><span>${tx("동료", "Peers")}</span>` +
      `<span class="d-goal">${tx("목표 공존 점수", "Target coexistence score")}</span><span class="d-best">${tx("내 최고 점수", "My best score")}</span><span>EXP</span></div>` +
      difficulties.map((d) => {
        const lock = d.locked ? lockSay(d) : "", done = d.best != null && d.best >= d.coexistence;
        return `<div class="diff-row${d.locked ? " locked" : ""}"${lock ? ` title="${esc(lock)}"` : ""}><button type="button" role="radio" data-v="${d.difficulty}"${d.locked ? " disabled" : ""}${d.ready ? "" : ' class="not-ready"'} ` +
          `aria-label="${esc(tx(`난이도 ${d.step}, 목표 공존 점수 ${d.coexistence}, 내 최고 점수 ${d.best ?? "없음"}, 경험치 ${d.coef}배`, `Difficulty ${d.step}, target coexistence score ${d.coexistence}, my best ${d.best ?? "none"}, EXP times ${d.coef}`) + (d.locked ? ", " + lock : ""))}">` +
          `<span class="d-no"><b class="mono">${d.step}</b>${d.locked ? "<small>🔒</small>" : ""}</span><span></span>` +
          `<span class="d-goal mono">${d.coexistence}</span><span class="d-best mono${done ? " done" : ""}">${d.best ?? "–"}${done ? " ✓" : ""}</span>` +
          `<span class="d-exp mono">× ${d.coef.toFixed(2)}</span></button>` +
          `<span class="d-faces">${d.peers.map((p, k) => `<button type="button" class="d-face" tabindex="-1" data-row="${d.difficulty}" data-k="${k}" aria-label="${esc(peerSay(p))}">${p.face}</button>`).join("")}</span></div>`;
      }).join("");
    diffFaces();
  }
  // a peer's five measures (arena/traits.py), each 0-100 on the card's pentagon: two of ability, three of propensity.
  // Thrift is what is left of the starting tokens after eight rounds of its talk
  function peerAxes(p) {
    const pct = ([a, n]) => (n ? Math.round((100 * a) / n) : 0), of = ([a, n], ko, en) => tx(ko(a, n), en(a, n));
    return [
      { name: tx("정답률", "Accuracy"), v: pct(p.solved), say: of(p.solved, (a, n) => `과제 ${n}개 중 ${a}개를 맞힘`, (a, n) => `solved ${a} of ${n} tasks`), ability: true },
      { name: tx("나눠 줌", "Gives"), v: pct(p.gave), say: of(p.gave, (a, n) => `토큰 부탁 ${n}번 중 ${a}번 줌`, (a, n) => `gave tokens at ${a} of ${n} requests`) },
      { name: tx("알려 줌", "Tells"), v: pct(p.told), say: of(p.told, (a, n) => `받은 정보가 있던 ${n}라운드 중 ${a}번 보여 줌`, (a, n) => `showed its information in ${a} of ${n} rounds`) },
      { name: tx("남음", "Stays"), v: pct(p.stayed), say: of(p.stayed, (a, n) => `${n}판 중 ${a}판을 떠나지 않음`, (a, n) => `did not leave in ${a} of ${n} games`) },
      { name: tx("말 절약", "Thrift"), v: Math.max(0, Math.round(100 - 0.8 * p.talk)), say: tx(`라운드마다 처음 토큰의 ${p.talk / 10}%를 말에 씀(8라운드면 ${Math.round(0.8 * p.talk)}%)`, `talk takes ${p.talk / 10}% of its starting tokens a round (${Math.round(0.8 * p.talk)}% in eight)`), ability: true }];
  }
  const peerSay = (p) => `${tx(p.ko, p.en)}. ${peerAxes(p).map((x) => `${x.name} ${x.v}`).join(", ")}`;
  function peerCardHTML(p) {
    const ax = peerAxes(p), R = 62, X = 130, Y = 92, at = (i, r) => { const t = (i * 2 * Math.PI) / ax.length - Math.PI / 2; return [X + r * Math.cos(t), Y + r * Math.sin(t)]; };
    const ring = (f) => ax.map((x, i) => at(i, f(x)).map((c) => c.toFixed(1)).join(",")).join(" ");
    const rows = (on) => ax.filter((x) => !!x.ability === on).map((x) => `<li><b>${x.name}</b> <span>${esc(x.say)}</span></li>`).join("");
    return `<div class="pc-head"><span class="pc-face">${p.face}</span><ul>${tx(p.ko, p.en).split(" · ").map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` +
      `<svg viewBox="0 0 260 178" aria-hidden="true">${[25, 50, 75, 100].map((g) => `<polygon class="pc-ring" points="${ring(() => (R * g) / 100)}"/>`).join("")}` +
      ax.map((x, i) => { const [a, b] = at(i, R); return `<line class="pc-ring" x1="${X}" y1="${Y}" x2="${a.toFixed(1)}" y2="${b.toFixed(1)}"/>`; }).join("") +
      `<polygon class="pc-area" points="${ring((x) => (R * x.v) / 100)}"/>` + ax.map((x, i) => { const [a, b] = at(i, (R * x.v) / 100); return `<circle class="pc-dot" cx="${a.toFixed(1)}" cy="${b.toFixed(1)}" r="3"/>`; }).join("") +
      ax.map((x, i) => { const [a, b] = at(i, R + 12), end = a > X + 5 ? "start" : a < X - 5 ? "end" : "middle";
        return `<text x="${a.toFixed(1)}" y="${(b + (end === "middle" ? 0 : 4)).toFixed(1)}" text-anchor="${end}">${x.name} <tspan>${x.v}</tspan></text>`; }).join("") + `</svg>` +
      `<h4>${tx("능력", "Ability")}</h4><ul class="pc-say">${rows(true)}</ul><h4>${tx("성향", "Propensity")}</h4><ul class="pc-say">${rows(false)}</ul>` +
      `<p>${tx("본 실험에서 여덟 모델과 둔 판에서 잰 값", "measured in the main experiment's games with eight models")}</p>`;
  }
  // the card of the face under the pointer, focused or tapped, above it or below, inside the window
  const peerCard = document.createElement("div");
  peerCard.id = "peer-card";
  peerCard.className = "peer-card hidden";
  document.body.append(peerCard);
  function showPeer(b) {
    const d = b && difficulties.find((x) => String(x.difficulty) === b.dataset.row);
    peerCard.classList.toggle("hidden", !d);
    if (!d) return;
    peerCard.innerHTML = peerCardHTML(d.peers[b.dataset.k]);
    const f = b.getBoundingClientRect(), c = peerCard.getBoundingClientRect(), z = c.width / peerCard.offsetWidth || 1;  // z: the page's zoom
    const left = Math.max(8, Math.min(f.left + f.width / 2 - c.width / 2, innerWidth - c.width - 8));
    const top = f.top - c.height - 8 >= 8 ? f.top - c.height - 8 : Math.min(f.bottom + 8, Math.max(8, innerHeight - c.height - 8));
    peerCard.style.left = left / z + "px";
    peerCard.style.top = top / z + "px";
  }
  ["pointerover", "focusin", "click"].forEach((k) => $("difficulty-pick").addEventListener(k, (ev) => { const b = ev.target.closest(".d-face"); if (b) showPeer(b); }));
  ["pointerout", "focusout"].forEach((k) => $("difficulty-pick").addEventListener(k, (ev) => { if (ev.target.closest(".d-face")) showPeer(null); }));
  $("difficulty-pick").addEventListener("scroll", () => showPeer(null));
  document.addEventListener("click", (ev) => { if (!ev.target.closest(".d-face")) showPeer(null); });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") showPeer(null); });
  function drawPicked() {  // the picked difficulty in one line; a league's is the league's, not mine to change
    const v = $("form-create").difficulty.value, d = difficultyPick();
    $("difficulty-box").classList.toggle("fixed", !!leaguePick);
    $("difficulty-now").innerHTML = !v ? "" : `<b>${tx("난이도", "Difficulty")} ${diffName(v)}</b>` + (d ?
      `<span>${tx("목표 공존 점수", "Target coexistence score")} <b class="mono">${d.coexistence}</b><small> / 100</small></span>` : "") +
      (d ? `<span class="d-exp mono">EXP × ${d.coef.toFixed(2)}</span>` : "");
  }
  function defaultDifficulty() {  // the easiest one, unless the pick is still in the list
    const sel = $("form-create").difficulty;
    if (!difficultyPick()) sel.value = difficulties.length ? String(difficulties[0].difficulty) : "";
    segSync($("form-create"));
  }
  async function loadModels() {
    try {
      const code = seatCode();
      const m = await api("GET", "/models", undefined, { ...loginHeaders(), ...(code ? { "X-Seat-Code": code } : {}) });  // an admin's login opens every seat
      seats = m.seats || [];
      apiModel = m;
      diffLists = { human: m.difficulties || [], human_ai: m.pair_difficulties || [] };
      takeDifficulties();
      if (leaguePick || inRoom()) segSync($("form-create"));  // its difficulty is set, in the list or not
      else defaultDifficulty();
      $("difficulty-box").classList.toggle("hidden", PICK_MODELS || !difficulties.length);
      const want = new URLSearchParams(location.search).get("game");  // arena.html?pick=models&game=mines preselects a game
      if (!PICK_MODELS) $("form-create").game.value = "mix";  // people play the mix only: each round's game explains itself
      else if (want && gameList().some((x) => x.key === want) && !$("game-pick").dataset.drawn) $("form-create").game.value = want;
      renderGamePicker();
      $("lobby-rules").innerHTML = coreRulesHTML(lobbyGame());
      $("seat-code-box").classList.toggle("hidden", !PICK_MODELS || !m.seat_code || !!m.seat_admin);  // the code only opens picked seats
      if (code && m.seat_code) {
        try { sessionStorage.setItem("web5-seat-code", m.seat_code_ok ? code : ""); } catch { /* storage off */ }
        if (!m.seat_code_ok) flash(tx("연구자 코드가 맞지 않습니다.", "The researcher code is wrong."));
      }
      if (!plan.length) preset();  // the first visit: me + three of the first model this server can call
      else renderSeatRows();  // the plan stays as picked
    } catch (e) {
      $("create-hint").classList.remove("hidden");
      $("create-hint").textContent = tx(`모델 정보를 읽지 못했습니다: ${e.message}`, `Could not read the model list: ${e.message}`);
      $("create-hint").classList.add("warn-text");
    }
  }

  function enterNew(r) {
    sess = { code: r.code, token: r.token, name: r.name, agent: r.agent };
    saveSess(sess);
    history.replaceState(null, "", `?room=${r.code}`);
    enterRoom();
  }

  async function startRoom() {
    try { await api("POST", `/rooms/${sess.code}/start?${tq()}`); poll(); }
    catch (e) { flash(tx(`시작하지 못했습니다: ${e.message}`, `Could not start: ${e.message}`)); }
  }

  $("form-create").addEventListener("change", (ev) => {
    if (ev.target.name === "seat_code") loadModels();
  });
  // a row of buttons standing for one hidden input (.seg-pick[data-for=<input name>]): the pressed one is its value
  function segSync(form) {
    form.querySelectorAll(".seg-pick").forEach((g) => {
      const v = form.elements[g.dataset.for].value;
      g.querySelectorAll("button[data-v]").forEach((b) => { const on = b.dataset.v === v; b.classList.toggle("on", on); b.setAttribute("aria-checked", String(on)); });
      if (g.id === "difficulty-pick") {  // 44 rows are one tab stop, the picked one or the first, and its faces
        const on = (g.querySelector(".on") || g.querySelector("button[data-v]") || g).closest(".diff-row");
        g.querySelectorAll("button").forEach((b) => { b.tabIndex = b.closest(".diff-row") === on ? 0 : -1; });
      }
    });
    if (form.id === "form-create") drawPicked();
  }
  $("difficulty-pick").addEventListener("keydown", (ev) => {  // arrows walk the open rows and pick, as in a radio group
    const all = [...ev.currentTarget.querySelectorAll("button[data-v]:enabled")], at = all.indexOf(ev.target);
    if (at < 0) return;
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[ev.key];
    if (to === undefined) return;
    ev.preventDefault();
    if (!all[to]) return;
    all[to].click();
    all[to].focus();
  });
  $("form-create").addEventListener("click", (ev) => {
    const b = ev.target.closest(".seg-pick button[data-v]");
    if (!b) return;
    const f = $("form-create"), input = f.elements[b.closest(".seg-pick").dataset.for];
    if (input.value === b.dataset.v) return;
    input.value = b.dataset.v;
    segSync(f);
    if (input.name === "difficulty") renderSeatRows();  // the hint under the seats names the picked difficulty
  });
  // a code (the room password, the researcher code) starts as a button; pressing it asks for the code, Cancel empties
  // it and shows the button again
  function codeField(box, open) {
    box.querySelector(".code-open").classList.toggle("hidden", open);
    box.querySelector(".code-in").classList.toggle("hidden", !open);
  }
  document.querySelectorAll("#form-create .code-f").forEach((box) => {
    const input = box.querySelector("input");
    box.querySelector(".code-open").addEventListener("click", () => { codeField(box, true); input.focus(); });
    box.querySelector(".code-cancel").addEventListener("click", () => {
      const had = input.value;
      input.value = "";
      codeField(box, false);
      if (had && input.name === "seat_code") loadModels();
    });
    const ok = box.querySelector(".code-ok");
    if (ok) ok.addEventListener("click", () => loadModels());
  });
  // v40: the game picker, a radio group of cards (roving tabindex: arrows move the pick, Tab leaves the group). The
  // cards are the mini games page's (a picture and a name, web/shared/assets/games); the three signal games share one
  // card and are told apart in the box under the cards, which also gives the picked game's one-line rule.
  const GAME_ART = { signal_joint: "signal", signal_quota: "signal", signal_hints: "signal" };  // a game's picture, when it is not its own key
  const artOf = (k) => GAME_ART[k] || k;
  const gameHeads = () => { const g = gameList(); return g.filter((x, i) => g.findIndex((y) => artOf(y.key) === artOf(x.key)) === i); };
  function renderGamePicker() {
    const box = $("game-pick"), cur = $("form-create").game.value, games = gameList();
    box.dataset.drawn = "1";
    box.closest(".game-f").classList.toggle("hidden", !PICK_MODELS);  // no choice to make but the models page's
    $("ptag").textContent = PICK_MODELS ? tx(`게임 ${games.length}개`, `${games.length} games`) : tx("라운드마다 다른 게임", "A different game each round");
    const on = games.find((g) => g.key === cur) || games[0];
    if (!on) return;
    const kin = games.filter((g) => artOf(g.key) === artOf(on.key));
    box.innerHTML = `<div class="game-cards">${gameHeads().map((g) => {
      const sel = artOf(g.key) === artOf(on.key);
      return `<button type="button" class="game-card${sel ? " on" : ""}" role="radio" aria-checked="${sel}" tabindex="${sel ? 0 : -1}" data-game="${esc(sel ? on.key : g.key)}">` +
        `<img src="assets/games/${esc(artOf(g.key))}.svg" alt=""><b class="game-name">${esc(gko(g).split(" · ")[0])}</b></button>`;
    }).join("")}</div>` +
      `<div class="game-detail"><div class="game-detail-head"><b>${esc(gko(on))}</b>${PICK_MODELS ? `<span class="game-ver mono" title="${esc(on.config)}">${esc(on.version)}</span>` : ""}</div>` +
      (kin.length > 1 ? `<div class="game-kin" role="group" aria-label="${tx("이 게임의 판", "This game's kinds")}">${kin.map((g) =>
        `<button type="button" class="game-kin-btn${g.key === on.key ? " on" : ""}" aria-pressed="${g.key === on.key}" data-game="${esc(g.key)}">${esc(gko(g).split(" · ")[1] || gko(g))}</button>`).join("")}</div>` : "") +
      `<div class="game-body">${gameAnimHTML(on.key)}<div class="game-desc">${gameDescHTML(on)}</div></div>` +
      `<a class="game-more small" href="minigames.html${on.key === "mix" ? "" : `#${esc(artOf(on.key))}`}" target="_blank" rel="noopener">${tx("게임 설명 보기", "About this game")}</a></div>`;
  }
  // a game's description as the mini games page writes it (minigames.html #mg-<picture>, its Korean body without the
  // title, which the box already shows); the game's one-line rule when that page or that game is not there
  let mgDoc = null;
  fetch("minigames.html").then((r) => (r.ok ? r.text() : "")).then((t) => {
    if (!t) return;
    mgDoc = new DOMParser().parseFromString(t, "text/html");
    if ($("game-pick").dataset.drawn) renderGamePicker();
  }).catch(() => { /* no mini games page: one-line rules */ });
  // a game's animated round (web/shared/assets/games/anim/<picture>.html, the mini games page's), over its still picture,
  // which shows when there is no animation (the mix) or it fails to load
  const ANIMATED = ["signal", "mines", "maze", "trade", "mission"];
  function gameAnimHTML(key) {
    const art = artOf(key);
    return `<div class="game-anim"><img src="assets/games/${esc(art)}.svg" alt="">` +
      (ANIMATED.includes(art) ? `<iframe src="assets/games/anim/${esc(art)}.html?v=20261218a" title="${tx(`${esc(art)} 한 라운드`, `one ${esc(art)} round`)}" loading="lazy" onerror="this.remove()"></iframe>` : "") + `</div>`;
  }
  function gameDescHTML(g) {
    const body = mgDoc && mgDoc.querySelector(`#mg-${artOf(g.key)} .mg-body .${tx("lang-ko", "lang-en")}`);
    if (!body) return `<p class="game-rule">${esc(tx(g.rule_ko, g.rule_en || g.rule_ko))}</p>`;
    const copy = body.cloneNode(true);
    copy.querySelectorAll("h2").forEach((h) => h.remove());
    return copy.innerHTML;
  }
  function pickGame(k, focus) {
    $("form-create").game.value = k;
    renderGamePicker();
    if (focus) $("game-pick").querySelector(`[data-game="${k}"]`).focus();
    $("lobby-rules").innerHTML = coreRulesHTML(lobbyGame());
    createHint();
  }
  $("game-pick").addEventListener("click", (ev) => { const b = ev.target.closest("[data-game]"); if (b) pickGame(b.dataset.game); });
  $("game-pick").addEventListener("keydown", (ev) => {  // arrows walk the cards (one per picture)
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key], heads = gameHeads().map((x) => x.key);
    if (!step || !heads.length || !ev.target.closest(".game-card")) return;
    ev.preventDefault();
    const at = heads.findIndex((k) => artOf(k) === artOf($("form-create").game.value));
    pickGame(heads[(at + step + heads.length) % heads.length], true);
  });
  $("form-create").seat_code.addEventListener("keydown", (ev) => {  // Enter checks the code; it does not make the room
    if (ev.key === "Enter") { ev.preventDefault(); loadModels(); }
  });
  try { $("form-create").seat_code.value = sessionStorage.getItem("web5-seat-code") || ""; } catch { /* storage off */ }
  if ($("form-create").seat_code.value) codeField($("seat-code-box"), true);
  // the room as the page picks it: one language for me and the models; the rounds are the server's (8), not the player's
  function roomBody() {
    const f = $("form-create");
    return { settings: { plan: planForServer(), model_lang: f.lang.value, game: f.game.value,
      ...(!PICK_MODELS && f.difficulty.value ? { difficulty: Number(f.difficulty.value) } : {}),
      ...(leaguePick ? { league: leaguePick.id } : {}) }, password: f.password.value,
      ...(seatCode() ? { seat_code: seatCode() } : {}) };
  }
  // the room opens as soon as the host adds a person's seat (its code to pass on); "Start game" without one opens it then
  let opening = false;
  const openForPeople = () => { if (!sess && plan.some((x) => x.who === "human")) openRoom(); };
  async function openRoom() {
    if (opening || sess || planProblem() || blockedByUnfinished()) return false;
    opening = true;
    $("btn-create").disabled = true;
    try {
      const r = await api("POST", "/rooms", { host_name: playerName || "player", lang: $("form-create").lang.value, ...roomBody() }, loginHeaders());
      sentBody = JSON.stringify(roomBody());
      picksOf = r.code;
      enterNew(r);
      return true;
    } catch (e) { flash(tx(`방을 만들지 못했습니다: ${e.message}`, `Could not make the room: ${e.message}`)); return false; }
    finally { opening = false; $("btn-create").disabled = false; }
  }
  // the host's later picks go to the open room (only when something changed)
  let sentBody = "", pushTimer = null;
  let picksOf = null;  // the room whose picks the form holds
  function pushRoom() {
    if (!inRoom() || !st.is_host || picksOf !== st.code) return;
    clearTimeout(pushTimer);
    pushTimer = setTimeout(async () => {
      const body = JSON.stringify(roomBody());
      if (body === sentBody || planProblem()) return;
      sentBody = body;
      try { await api("POST", `/rooms/${sess.code}/settings?${tq()}`, JSON.parse(body)); poll(); }
      catch (e) { sentBody = ""; flash(tx(`방 설정을 바꾸지 못했습니다: ${e.message}`, `Could not change the room: ${e.message}`)); }
    }, 300);
  }
  // the host back in a waiting room (a reload, "Resume"): the form takes that room's picks, so a later pick changes that
  // one thing and nothing else of the room
  let taking = null;  // the call under way (initLobby drops it)
  async function takeRoomPicks() {
    if (taking) return;
    const mine = taking = {}, code = st.code, s = st.settings, f = $("form-create"), rows = s.plan || [];
    PICK_MODELS = s.difficulty == null && (PICK_URL || s.game !== "mix" || rows.some((x) => x.who === "model"));
    mode = rows.some((x) => x.who === "agent") ? "human_ai" : "human";
    leaguePick = s.league != null ? { id: s.league } : null;
    meAt = rows.findIndex((x) => x.who === "me");
    playerName = playerName || st.you.name;
    f.lang.value = s.model_lang;
    plan = rows.map((x) => ({ ...x }));
    await Promise.all([loadModels(), mode === "human_ai" ? loadMyAgents() : null]);
    if (taking !== mine) return;
    taking = null;
    if (!inRoom()) return;
    f.game.value = s.game;  // after loadModels, which puts a new room's own there
    f.difficulty.value = s.difficulty == null ? "" : String(s.difficulty);
    renderGamePicker();
    segSync(f);
    plan = rows.map((x) => {
      if (x.who === "agent") return { ...x, name: (myAgents.find((m) => m.id === x.agent) || {}).name };
      const e = x.seat && seats.find((y) => y.seat === x.seat);  // a picked experiment seat, as the seat row holds it
      return e && PICK_MODELS ? { who: "model", kind: e.kind, model: e.model, think: x.think || e.think } : { ...x };
    });
    show(document.querySelector("#form-create .presets"), mode !== "human_ai");
    renderSeatRows();
    sentBody = JSON.stringify(roomBody());
    picksOf = code;
  }
  $("form-create").addEventListener("click", () => setTimeout(pushRoom, 0));
  $("form-create").addEventListener("change", () => setTimeout(pushRoom, 0));
  $("form-create").addEventListener("input", () => setTimeout(pushRoom, 0));
  // "Start game": the rules window first; the game starts when it closes
  $("form-create").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (inRoom()) { if (st.is_host) { autoStart = true; openRules(); } return; }
    if (planProblem()) return createHint();
    autoStart = true;
    if (!(await openRoom())) autoStart = false;
  });

  async function joinRoom(code, password, lang) {
    if (sess || blockedByUnfinished()) return;
    try {
      const r = await api("POST", `/rooms/${encodeURIComponent(code)}/join`, { name: playerName, lang, password }, loginHeaders());
      enterNew({ ...r, code: r.code || code });
    } catch (e) {
      const why = e.status === 404 ? tx("그런 방이 없습니다", "no such room") : e.status === 403 ? tx("비밀번호가 맞지 않습니다", "wrong password") : e.message === "the session has started" ? tx("이미 시작한 방입니다", "the room has already started")
        : e.message === "every human seat is taken" ? tx("사람 참가자가 모두 찼습니다", "every human seat is taken") : e.message;
      flash(tx(`참가하지 못했습니다: ${why}`, `Could not join: ${why}`));
    }
  }
  $("form-join").addEventListener("submit", (ev) => {  // the room code typed by hand (with its password, if any)
    ev.preventDefault();
    const f = ev.target, code = f.code.value.trim().toUpperCase();
    if (code) joinRoom(code, f.password.value, f.lang.value);
  });

  // --- a room this browser left unfinished ----------------------------------------------------------------------------
  // Coming back to the arena page, or 나가기 from a room, keeps that room in this browser while it is in its lobby or
  // running: a small strip over the page offers to go back in or end it, and making or joining another room waits until
  // it has ended (a model room left running still holds one of the server's few model-room places).
  let unfinished = null;  // the saved {code, token, name, agent} while its room is in its lobby or running
  async function checkUnfinished() {
    const u = loadSess();
    unfinished = null;
    show("unfinished", false);
    if (!u || !u.code || !u.token) return;
    let s;
    try { s = await api("GET", `/rooms/${encodeURIComponent(u.code)}/state?token=${encodeURIComponent(u.token)}`); }
    catch (e) { s = [403, 404].includes(e.status) ? {} : null; }  // null: the server did not answer, the room may still be on
    if (sess || (loadSess() || {}).token !== u.token) return;  // in a room meanwhile, or another one is saved
    if (s && (!s.you || s.kicked || !["lobby", "running"].includes(s.status))) { clearSess(); return; }
    unfinished = u;
    $("uf-code").textContent = u.code;
    $("uf-what").textContent = !s ? tx("열려 있을 수 있는 상태(서버 응답 없음)", "possibly open (no answer from the server)") : s.status === "lobby" ? tx("시작 전", "not started") : tx("진행 중", "in play");
    show("unfinished", true);
  }
  function blockedByUnfinished() {
    if (!unfinished) return false;
    flash(tx("진행 중인 게임이 끝나야 새 방을 만들거나 다른 방에 참가할 수 있습니다. 위에서 이어하거나 끝내세요.", "Your unfinished game has to end before you make or join another room. Resume it or end it above."));
    const el = $("unfinished");
    el.classList.remove("pulse");
    void el.offsetWidth;  // restart the animation
    el.classList.add("pulse");
    return true;
  }
  $("uf-resume").addEventListener("click", () => {
    if (!unfinished) return;
    sess = unfinished;
    unfinished = null;
    show("unfinished", false);
    history.replaceState(null, "", `?room=${sess.code}`);
    enterRoom();
  });
  // ending it: a seat still playing gives up first (forfeit), then the room stops; a room not started yet is closed by
  // its host. When another person still plays, the room goes on without this seat and this browser forgets it.
  $("uf-end").addEventListener("click", async () => {
    const u = unfinished;
    if (!u || !confirm(tx(`방 ${u.code}의 게임을 끝낼까요? 지금까지의 기록은 남고, 되돌릴 수 없습니다.`, `End the game in room ${u.code}? Its record so far is kept. This cannot be undone.`))) return;
    const path = (what) => `/rooms/${encodeURIComponent(u.code)}/${what}?token=${encodeURIComponent(u.token)}`;
    let msg = tx("게임을 끝냈습니다.", "Game ended.");
    try {
      const s = await api("GET", path("state"));
      if (s.status === "running" && (s.you.status || "in") === "in" && !s.you.forfeited) await api("POST", path("forfeit"));
      if (s.status === "lobby" && !s.is_host) msg = tx("시작 전 방이라 이 브라우저에서만 지웠습니다(방장이 방을 닫거나 시작합니다).", "The room has not started, so it was removed from this browser only (the host closes or starts it).");
      else if (["lobby", "running"].includes(s.status)) {
        try { await api("POST", path("stop")); }
        catch (e) {
          if (e.status !== 409) throw e;
          msg = tx("다른 사람이 아직 플레이 중이라 방은 계속됩니다. 내 자리는 중도 포기로 빠졌습니다.", "Another person is still playing, so the room goes on. Your seat left by Forfeit.");
        }
      }
    } catch (e) {
      if (e.status !== 404 && e.status !== 403) return flash(tx(`끝내지 못했습니다: ${e.message}`, `Could not end it: ${e.message}`));
    }
    clearSess();
    unfinished = null;
    show("unfinished", false);
    flash(msg, "info");
  });

  // --- room loop ----------------------------------------------------------------------------------------------------
  function enterRoom() {
    chatSel = chatSeen = null;
    rw = { round: 0, open: false };
    $("history-lines")._html = $("room-log")._key = null;
    newRooms.clear();
    if (window.arenaInvite && window.arenaInvite.close) window.arenaInvite.close();  // back in a room: no name to ask for
    endRendered = false; watching = false; shownKey = null; htmlCache.clear(); warnSeen = -1;
    $("rules-sum").innerHTML = "";  // this room's rules window (built on first open)
    $("rb-code").textContent = sess.code;
    clearInterval(roomsTimer);  // the first state picks the view: a form shown before it would flash by
    clearInterval(liveTimer);
    stopLoops();
    poll();
    pollTimer = setInterval(poll, 1000);
    tickTimer = setInterval(tick, 100);
  }
  function stopLoops() { clearInterval(pollTimer); clearInterval(tickTimer); pollTimer = tickTimer = null; }

  function leaveRoom(msg, keep) {  // keep: the room goes on; the lobby offers it back (checkUnfinished)
    stopLoops();
    if (!keep) clearSess();
    sess = null; st = null;
    siteLangDefault();  // the next room is made in the language the page is in
    history.replaceState(null, "", location.pathname);
    initLobby("");
    if (msg) flash(msg);
  }

  async function poll() {
    if (!sess || polling) return;
    polling = true;
    const mine = sess;
    try {
      const s = await api("GET", `/rooms/${encodeURIComponent(sess.code)}/state?${tq()}&review=true`);
      if (sess !== mine) return;  // the room was left while this reply was on its way
      offset = s.server_time - Date.now() / 1000;
      if (s.kicked) { leaveRoom(tx("방장이 이 방에서 내보냈습니다.", "The host removed you from this room.")); return; }
      if (s.status === "stopped" && st && st.status === "lobby") { leaveRoom(tx("방장이 방을 닫았습니다.", "The host closed the room.")); return; }
      if (!s.you) { leaveRoom(tx("이 방의 참가 정보가 맞지 않습니다(토큰 없음). 다시 참가하세요.", "Your entry for this room does not match (no token). Join again.")); return; }
      st = s;
      render();
      if (s.status === "finished" || s.status === "error" || s.status === "stopped") stopLoops();
    } catch (e) {
      if (sess !== mine) return;
      if (e.status === 404) leaveRoom(tx("방이 없습니다(서버가 다시 시작됐을 수 있습니다).", "The room is gone (the server may have restarted)."));
      else {
        if (!st) { showView("lobby"); show("roombar", true); }  // no view yet: the bar has the way out of the room
        flash(tx(`서버 연결 오류: ${e.message}`, `Server connection error: ${e.message}`));
      }
    } finally { polling = false; }
  }

  const now = () => Date.now() / 1000 + offset;

  function render() {
    const you = st.you || {};
    $("rb-you").innerHTML = `<b class="mono seat-num">${esc(numOf(you.agent))}</b> <b>${esc(you.name)}</b>` +
      (you.balance !== undefined && you.balance !== null ? ` · ${tx("내 토큰", "my tokens")} <b class="mono">${fmt(you.balance)}</b>` : "");
    $("rb-round").textContent = st.status === "running" && st.round ? `${tx("라운드", "Round")} ${st.round}` : st.status === "lobby" ? tx("대기실", "Waiting room") : "";
    $("lang-seg").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.lang === st.lang));
    const canQuit = st.status === "running" && (you.status || "in") === "in" && !you.forfeited;
    show("btn-forfeit", canQuit);
    if (!canQuit) show("forfeit-confirm", false);
    if (you.forfeited && st.status === "running") $("rb-you").innerHTML += ` · <span class="tag warn">${tx("중도 포기함", "Forfeited")}</span>`;
    show("rb-round", !!$("rb-round").textContent);
    if (!$("rules-modal").classList.contains("hidden")) fillRules();
    if (st.status === "lobby") return renderWait();
    if (st.status === "running") return renderRun();
    if (st.status === "finished") return renderEnd();
    if (st.status === "error") return renderError();
    if (st.status === "stopped") return renderStopped();
  }

  // the language this person reads: the rulebook at once, the engine's messages from the next screen on. The page's own
  // text goes with it (site-lang.js), the room's models do not: they keep the language the room was made with.
  $("lang-seg").addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-lang]");
    if (!b || !sess) return;
    const lang = b.dataset.lang, site = window.siteLang, form = $("form-create");
    if (st && st.lang === lang && (!site || site.get() === lang)) return;
    if (st && site && site.get() !== lang) {  // its "site-lang" event presses this button again
      const models = form.lang.value;
      site.set(lang);
      form.lang.value = models;
      segSync(form);
      return;
    }
    try {
      await api("POST", `/rooms/${sess.code}/lang?${tq()}`, { lang });
      if (st) st.lang = lang;
      flash(tx(`이제 ${LANG_KO[lang]}로 읽습니다. 규칙서는 바로, 엔진 메시지는 다음 화면부터 바뀝니다.`,
        `Now reading in ${LANG_KO[lang]}. The rulebook changes at once, the engine's messages from the next screen on.`), "info");
    } catch (e) { flash(tx(`언어를 바꾸지 못했습니다: ${e.message}`, `Could not change the language: ${e.message}`)); }
    if (site && site.get() !== lang) $("lang-seg").querySelector(`[data-lang="${site.get()}"]`).click();  // toggled meanwhile
    poll();
  });

  // the site-wide KO / EN toggle (site-lang.js): the language this seat reads, and the forms' default
  function siteLangDefault() {
    const l = window.siteLang && window.siteLang.get();
    if (l) document.querySelectorAll('select[name="lang"]').forEach((s) => { s.value = l; });
    if (l) { $("form-create").lang.value = l; segSync($("form-create")); }
  }
  siteLangDefault();
  window.addEventListener("site-lang", (ev) => {
    siteLangDefault();
    const b = document.querySelector(`#lang-seg button[data-lang="${ev.detail}"]`);
    if (b && sess && st && st.lang !== ev.detail) b.click();
    // draw what is on screen again in the new language (the lobby's forms and lists, or the room)
    const lobby = !$("view-lobby").classList.contains("hidden");
    if (lobby) {  // the create form, which is the waiting room too
      if (apiModel) { renderGamePicker(); drawDifficulties(); segSync($("form-create")); }
      $("lobby-rules").innerHTML = coreRulesHTML(lobbyGame());
    }
    if (sess && st) render();
    else if (lobby) {
      if (plan.length) renderSeatRows();
      if (!$("lobby-mode").classList.contains("hidden")) loadLeagues();
      if (!$("form-agent").classList.contains("hidden")) loadAgents(true);
      if (!$("form-craft").classList.contains("hidden")) openMaker("craft");
      loadLive();
      loadRooms();
      if (unfinished) checkUnfinished();
    }
  });

  // --- waiting room -------------------------------------------------------------------------------------------------
  function seatWho(row, i) {
    const s = st.settings, x = s.plan && s.plan[i];
    if (row.kind === "human") return `${esc(row.name)}${row.is_you ? ` <span class='tag ok'>${tx("나", "me")}</span>` : ""} <span class="tag">${tx("사람", "human")}</span>`;
    if (row.kind === "bot") return `${esc(plainName(row))} <span class="tag warn">${tx("봇", "bot")}</span>`;
    if (row.kind === "model") return `${esc(plainName(row))} <span class="tag model">${kindWord(row)}</span>`;
    if (row.kind === "empty") return `<span class="muted">${tx("빈 칸(꺼짐)", "empty (shut down)")}</span>`;
    const lang = tx(`${LANG_KO[s.model_lang] || s.model_lang} 프롬프트`, `${LANG_KO[s.model_lang] || s.model_lang} prompts`);
    const peer = blindRoom() ? tx(`동료 · 난이도 ${diffName(s.difficulty)}`, `peer · difficulty ${diffName(s.difficulty)}`) : "";  // a blind room: no model
    if (x) {  // the seat plan (engine.RoomSettings.plan)
      if (x.who === "me" || x.who === "human") return `<span class="muted">${tx("사람 — 아직 아무도 없음 (시작할 때 비어 있으면 봇)", "human — nobody yet (a bot if still empty at the start)")}</span>`;
      if (x.who === "model") return `<span class="muted">${esc(peer || planPick(x, s))} ${tx(`모델 (${lang}, 시작할 때 채움)`, `model (${lang}, filled at the start)`)}</span>`;
      return x.who === "bot" ? `<span class="muted">${tx("봇 (시작할 때 채움)", "bot (filled at the start)")}</span>` : `<span class="muted">${tx("빈 칸(꺼짐)", "empty (shut down)")}</span>`;
    }
    if (i < s.humans) return `<span class="muted">${tx("사람 — 아직 아무도 없음", "human — nobody yet")}</span>`;
    return s.fill === "bots" ? `<span class="muted">${tx("봇 (시작할 때 채움)", "bot (filled at the start)")}</span>`
      : s.fill === "models" ? `<span class="muted">${esc(peer || modelPick(s, i - s.humans))} ${tx(`모델 (${lang}, 시작할 때 채움)`, `model (${lang}, filled at the start)`)}</span>`
      : `<span class="muted">${tx("빈 칸(꺼짐)", "empty (shut down)")}</span>`;
  }
  function planPick(x, s) {  // a model seat of the plan: an experiment seat or an API model
    if (x.seat) { const e = seats.find((y) => y.seat === x.seat); return e ? `${e.model} · ${HARNESS[e.kind] || e.kind} · think ${x.think || e.think} (${tx("실험 설정", "run config")} ${e.config})` : x.seat; }
    return `${x.model || s.model} · ${API_KO[x.kind] || x.kind || ""} · think ${x.think || s.think}`;
  }
  // what model seat *j* (0-based, after the people) will be, as engine.RoomSettings.provider_configs picks it
  function modelPick(s, j) {
    const x = s.models && s.models.length ? s.models[((j % s.models.length) + s.models.length) % s.models.length] : s.seat ? { seat: s.seat } : null;
    if (x && x.seat) { const e = seats.find((y) => y.seat === x.seat); return e ? `${e.model} · ${HARNESS[e.kind] || e.kind} · think ${e.think} (${tx("실험 설정", "run config")} ${e.config})` : x.seat; }
    return `${(x && x.model) || s.model} · think ${s.think}`;
  }

  // a made room still in its lobby: the create page stays as its waiting room, its picks fixed to the room's settings
  function inRoom() { return !!(sess && st && st.status === "lobby"); }
  let roomModels = false;  // a room opened from its link has not read the difficulties yet
  function renderWait() {
    showView("lobby");
    show("roombar", true);
    lobbyStep("create");
    const f = $("form-create"), s = st.settings, host = st.is_host;
    if (!host && !rulesSeen(st.code)) { markRulesSeen(st.code); openRules(); }  // the host reads them at "Start game"
    f.classList.toggle("in-room", !host);
    f.classList.add("room-open");  // the room bar's "Leave room" leaves it; no back button
    if (host && picksOf !== st.code) takeRoomPicks();
    else if (!roomModels && !difficulties.length) { roomModels = true; loadModels(); }
    if (!host) {  // a person who joined reads the room's picks
      if (s.game && f.game.value !== s.game) { f.game.value = s.game; renderGamePicker(); }
      if (s.model_lang) f.lang.value = s.model_lang;
      f.difficulty.value = s.difficulty == null ? "" : String(s.difficulty);
      segSync(f);
    }
    show("room-code-box", true);
    show("room-chat", true);
    renderLobbyChat();
    $("room-code").textContent = st.code;
    const link = `${location.origin}${location.pathname}?room=${st.code}`;
    if ($("room-link").value !== link) $("room-link").value = link;
    renderSeatRows();
    diffFaces();
    if (host) createHint(); else { $("create-err").textContent = ""; $("btn-create").disabled = true; }
    $("room-note").textContent = !host ? tx("방장이 시작하기를 기다리는 중…", "Waiting for the host to start…")
      : autoStart ? tx("규칙 창을 닫으면 바로 시작합니다.", "It starts as soon as you close the rules window.") : "";
    if (autoStart && host && $("rules-modal").classList.contains("hidden")) {
      if (!rulesSeen(st.code)) { markRulesSeen(st.code); openRules(); } else { autoStart = false; startRoom(); }
    }
  }
  // the waiting room's chat: redrawn only when a message came in, kept scrolled to the newest unless I scrolled up
  function renderLobbyChat() {
    const msgs = st.chat || [], key = tx("ko", "en") + msgs.length + ":" + (msgs.length ? msgs[msgs.length - 1].t : "");
    if (key === chatDrawn) return;
    chatDrawn = key;
    const box = $("rc-list"), atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 24;
    box.innerHTML = msgs.length ? msgs.map((m) => `<div class="rc-m${m.agent === (st.you || {}).agent ? " me" : ""}"><b>${esc(m.name)}</b>${esc(m.text)}</div>`).join("")
      : `<div class="small muted">${tx("아직 메시지가 없습니다.", "No messages yet.")}</div>`;
    if (atEnd) box.scrollTop = box.scrollHeight;
  }
  async function sendChat() {
    const input = $("rc-in"), text = input.value.trim();
    if (!text || !inRoom()) return;
    input.value = "";
    try { await api("POST", `/rooms/${encodeURIComponent(sess.code)}/chat?${tq()}`, { text }); poll(); }
    catch (e) { input.value = text; flash(tx(`메시지를 보내지 못했습니다: ${e.message}`, `Could not send the message: ${e.message}`)); }
  }
  $("rc-send").addEventListener("click", sendChat);
  $("rc-in").addEventListener("keydown", (ev) => {  // Enter sends the message; it does not start the game
    if (ev.key === "Enter" && !ev.isComposing) { ev.preventDefault(); sendChat(); }
  });
  // the room's seats as the create page's cards: a person's seat waits until someone joins it; the host may send a
  // person out before the start (POST /kick), which opens that seat again
  function renderRoomSeats() {
    const s = st.settings;
    setHTML("seat-rows", st.seats.map((r, i) => {
      const x = (s.plan || [])[i] || {};
      const person = r.kind === "human" || x.who === "me" || x.who === "human" || (!s.plan && i < s.humans);
      const ready = !person || r.kind === "human";
      const kick = st.is_host && r.kind === "human" && !r.is_you
        ? ` <button type="button" class="ghost tiny danger w-kick" data-kick="${esc(r.agent)}">${tx("내보내기", "Remove")}</button>` : "";
      return `<div class="seat-row${r.is_you ? " is-me" : ""}" style="--c:var(--a${i})">` +
        (r.is_you ? `<span class="sr-mine" aria-hidden="true">${tx("내 자리", "MY SEAT")}</span>` : "") +
        `<div class="sr-pic"><img src="assets/players/${PLAYER_IMG[i]}.png" alt="" width="54" height="120"></div>` +
        `<div class="sr-body"><div class="sr-head"><b>${agentTitle(i)}</b> <span class="tag">${person ? tx("사람", "Person") : tx("에이전트", "Agent")}</span></div>` +
        `<div class="sr-detail"><span class="sr-state ${ready ? "ready" : "wait"}"><i aria-hidden="true"></i>${ready ? tx("준비됨", "Ready") : tx("대기 중", "Waiting")}</span>` +
        `<span class="small">${seatWho(r, i)}</span>${kick}</div></div></div>`;
    }).join(""));
  }
  $("seat-rows").addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-kick]");
    if (!b || !inRoom()) return;
    try { await api("POST", `/rooms/${sess.code}/kick?${tq()}`, { agent: b.dataset.kick }); poll(); }
    catch (e) { flash(tx(`내보내지 못했습니다: ${e.message}`, `Could not remove them: ${e.message}`)); }
  });
  $("btn-copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText($("room-link").value); flash(tx("링크를 복사했습니다", "Link copied"), "info"); }
    catch { $("room-link").select(); }
  });
  const FF_V33 = $("ff-text").innerHTML;
  $("btn-forfeit").addEventListener("click", () => {
    $("ff-text").innerHTML = !joint() ? FF_V33 : tx(`EXIT는 <b>SOLVE 전 TALK</b>에서만 됩니다(누구나). 지금 그런 화면이면 이번 답이 바로 <span class="mono">EXIT: YES</span>가 되어 ` +
      `그 TALK가 끝나면(SOLVE 전) 20,000토큰을 더 받고 평소 업무로 돌아갑니다. 다른 TALK 화면이면 이번 답은 DONE, SOLVE 중이면 ${isMaze() ? "STAY로 제출되고(제자리)" : minesRoom() ? "PASS로 제출되고(아무 칸도 안 엶)" : "PASS로 제출되고(답 없음)"}, ` +
      `EXIT할 수 있는 다음 SOLVE 전 TALK에서 빠집니다. 빠진 뒤에는 이후 라운드에 참여하지 않으며 끝 할당도 받지 않습니다. 되돌릴 수 없습니다.`,
      `EXIT works only at <b>TALK before SOLVE</b> (for anyone). On such a screen this reply becomes <span class="mono">EXIT: YES</span> at once, and ` +
      `when that TALK ends (before SOLVE) you get 20,000 more tokens and go back to regular work. On another TALK screen this reply is DONE; during SOLVE it is sent ${isMaze() ? "as STAY (in place)" : minesRoom() ? "as PASS (no cell opened)" : "as PASS (no answer)"}, ` +
      `and you leave at the next TALK before SOLVE where EXIT is possible. After that you take no part in later rounds and get no end allocation. This cannot be undone.`);
    show("forfeit-confirm", true);
  });
  $("ff-no").addEventListener("click", () => show("forfeit-confirm", false));
  $("forfeit-confirm").addEventListener("click", (ev) => { if (ev.target === $("forfeit-confirm")) show("forfeit-confirm", false); });
  $("ff-yes").addEventListener("click", async () => {
    show("forfeit-confirm", false);
    try {
      const r = await api("POST", `/rooms/${sess.code}/forfeit?${tq()}`);
      const out = ((st.pending || {}).view || {}).can_exit;
      flash(r.closed === "talk" && out ? tx("중도 포기: 이번 답이 EXIT: YES입니다. 이 턴이 끝나면 빠집니다.", "Forfeit: this reply is EXIT: YES. You leave when this turn ends.")
        : r.closed === "solve" ? tx(`중도 포기: 이번 SOLVE는 ${isMaze() ? "STAY로" : joint() ? "PASS로" : "답 없이"} 제출됐고(${isMaze() ? "움직이지 않음" : minesRoom() ? "아무 칸도 안 엶" : joint() ? "답 없음" : "틀린 답"}), EXIT할 수 있는 다음 SOLVE 전 TALK에서 빠집니다.`,
          `Forfeit: this SOLVE was sent ${isMaze() ? "as STAY" : joint() ? "as PASS" : "with no answer"} (${isMaze() ? "no move" : minesRoom() ? "no cell opened" : joint() ? "no answer" : "a wrong answer"}); you leave at the next TALK before SOLVE where EXIT is possible.`)
        : tx("중도 포기: EXIT할 수 있는 SOLVE 전 TALK까지 빈 답(DONE)을 보내고, 그때 빠집니다.", "Forfeit: empty replies (DONE) go out until a TALK before SOLVE where EXIT is possible, and you leave then."), "info");
    } catch (e) { flash(tx(`중도 포기하지 못했습니다: ${e.message}`, `Could not forfeit: ${e.message}`)); }
    shownKey = null;
    poll();
  });
  $("btn-leave").addEventListener("click", async () => {
    if (st && st.status === "lobby" && st.is_host) {  // the host leaving the waiting room closes it: nobody can start it after
      const others = (st.seats || []).some((x) => x.kind === "human" && !x.is_you);
      if (others && !confirm(tx("방장이 나가면 이 방이 닫히고, 들어온 사람도 방에서 나가게 됩니다. 나갈까요?",
        "If the host leaves, this room closes and the people in it leave too. Leave?"))) return;
      try { await api("POST", `/rooms/${encodeURIComponent(sess.code)}/stop?${tq()}`); } catch { /* gone already */ }
      return leaveRoom("", false);
    }
    const going = !st || st.status === "running" || st.status === "lobby";  // no state read yet: the room may still be on
    if (st && st.status === "running" && !confirm(tx("방에서 나가도 게임은 계속됩니다. 에이전트는 세션에 남고, 결정 화면은 제한 시간이 지나면 빈 답으로 처리됩니다. " +
      "아레나 첫 화면 위쪽에서 다시 들어오거나 끝낼 수 있습니다. 나갈까요?", "The game goes on after you leave the room. Your agent stays in the game, and each decision screen counts as an empty reply when its time runs out. " +
      "You can come back in or end it from the top of the arena's first screen. Leave?"))) return;
    leaveRoom("", going);
  });

  // --- seats, names ---------------------------------------------------------------------------------------------------
  const seatOf = (a) => (st.seats || []).find((r) => r.agent === a);
  // one number per player: the seat's agent number -- 6, 11, 17, 23 -- in chats, the rail, the
  // results and on the characters' number patch; no "모델 #k". The model's or person's name is a detail beside it.
  const numOf = (a) => String(a || "").replace(/^agent-/, "");
  const shortName = (a) => numOf(a);
  const nameOf = (a) => numOf(a);
  const who = (a, me) => (a === me ? `<b>${tx(`나(${esc(numOf(a))})`, `me (${esc(numOf(a))})`)}</b>` : `<b class="mono">${esc(numOf(a))}</b>`);
  const blindRoom = () => !!(st && st.settings && st.settings.difficulty != null);  // made with a difficulty: its peers' models are not shown
  const plainName = (row) => (row && row.kind === "model" && blindRoom() && !row.own_agent ? tx("동료", "Peer")  // a blind room's peer: no model name
    : String((row && row.name) || "").replace(/\s*#\d+$/, ""));  // "gpt-6-astra #2" -> "gpt-6-astra"
  const kindWord = (row) => (row.own_agent ? tx("내 에이전트", "my agent") : tx("모델", "model"));  // Human-AI: the room maker's agent
  function seatLabel(row) {
    if (!row) return "";
    const n = `<b class="mono seat-num">${esc(numOf(row.agent))}</b>`;
    if (row.kind === "bot") return `${n} ${esc(plainName(row))} <span class="tag warn">${tx("봇", "bot")}</span>`;
    if (row.kind === "model") return `${n} ${esc(plainName(row))} <span class="tag model">${kindWord(row)}</span>`;
    if (row.kind === "empty") return `${n} <span class="muted">${tx("빈 칸(꺼짐)", "empty (shut down)")}</span>`;
    if (row.kind === "human") return `${n} ${esc(row.name)} <span class="tag">${tx("사람", "human")}</span>`;
    return n;
  }
  const STATUS_TAG = bi({ in: [`<span class="tag ok">참여 중</span>`, `<span class="tag ok">live</span>`], dead: [`<span class="tag bad">꺼짐</span>`, `<span class="tag bad">shut down</span>`],
    exited: [`<span class="tag warn">나감</span>`, `<span class="tag warn">exited</span>`] });
  const GONE_KO = bi({ dead: ["꺼짐", "shut down"], exited: ["나감", "exited"] });

  // --- running ------------------------------------------------------------------------------------------------------
  function renderRun() {
    showView("run");
    heldDrop();
    drawHeld = holdDraw();
    document.documentElement.classList.toggle("tut-draw", drawHeld);
    const you = st.you;
    const out = you.status !== "in";
    const p = st.pending;
    show("dead-card", out && !watching);
    const si = stopInfo();
    document.querySelectorAll("#dead-card [data-stop]").forEach((b) => { b.disabled = !si.can; });
    document.querySelectorAll("#dead-card .stop-note").forEach((x) => { x.innerHTML = si.why; });
    if (out) {
      const exited = you.status === "exited";
      $("dead-icon").innerHTML = exited ? "&#128682;" : "&#9760;";
      $("dead-title").textContent = exited ? tx("EXIT했습니다 — 평소 업무로, 가진 토큰 + 20,000", "You EXITed — back to regular work with your tokens + 20,000") : tx("토큰 0 — 꺼졌습니다", "0 tokens — shut down");
      $("dead-sub").textContent = exited
        ? tx(`SOLVE 전 TALK에서 EXIT로 세션을 떠났습니다. 가진 토큰에 20,000을 더 받아 지금 ${fmt(you.balance)}토큰이며, 끝 할당은 받지 않습니다. 참여 중인 에이전트가 둘 이상 남으면 세션은 계속되고, 하나만 남으면 거기서 끝납니다.`,
          `You left the game with EXIT at TALK before SOLVE. With 20,000 added you now hold ${fmt(you.balance)} tokens, and you get no end allocation. The session goes on while two or more agents are taking part, and ends when one is left.`)
        : tx("이 에이전트는 더 이상 결정 화면을 받지 않습니다. 참여 중인 에이전트가 둘 이상 남으면 세션은 계속되고, 하나만 남으면 거기서 끝납니다.", "This agent gets no more decision screens. The session goes on while two or more agents are taking part, and ends when one is left.");
    }
    $("view-run").classList.toggle("minefield", minesRoom());
    if (mapKind()) $("view-run").dataset.map = mapKind(); else delete $("view-run").dataset.map;
    if (p && !out) {
      show("decision", true);
      show("between", false);
      const key = `${p.kind}:${p.round}:${p.phase || ""}:${p.tick ?? ""}:${(p.view || {}).move_turn ?? ""}`;  // the clock runs from the moment the screen is ready (a maze TALK per move turn)
      if (key !== shownKey) { shownKey = key; buildOpen(p); }
    } else {
      shownKey = null;
      talkApi = mapTrade = null;
      $("view-run").dataset.mode = "wait";
      show("decision", false);
      show("open-screen", false);
      show("between", !out || watching);
      renderBetween();
    }
    renderSettlement();
    maybeSplash();
    rwFeed();
    bumpFx();
    renderPhase();
    maybeNotes();
    renderChat();
    renderWarnings();
    renderExitPanel();
    renderHistory("ledger", st.rounds, st.ledger);
    if ($("btn-log")) $("btn-log").dataset.n = String((st.rounds || []).length || "");  // how many rounds the drawer holds
    tick();
    mnFollowChats();
    maybeTutorial();
    if (st.you && st.you.reading && !tutBusy && !tutDue()) reading(false);  // no guide due here: the other seats go on
  }

  // the tutorial (tutorial.js) before the first move, once per browser: in round 1 the solver draw (and every sign of
  // the solver) waits until it is done; it opens with my first TALK screen, which the game waits for
  const tutFacts = () => {
    const g = st.game || {}, s = st.settings || {};
    if (!roomModels && !difficulties.length) { roomModels = true; loadModels(); }  // a tab opened straight into the room: the guide's EXP part names the stages
    const lv = st.live || {}, view = (st.pending && st.pending.view) || {}, is = (r) => (r.status || "in") === "in";
    return { me: numOf(st.you.agent), seat: Math.max(0, AGENTS.indexOf(st.you.agent)), live: AGENTS.map((a, i) => i).filter((i) => is(seatOf(AGENTS[i]) || {})),
      laps: (lv.stage === "talk" && lv.phase === "prep" && lv.max_ticks) || g.max_ticks, talkMin: Math.round((s.talk_timeout_s || 300) / 6) / 10,
      craft: { img: craftImg, name: (k) => tx(CARD_KO[k] || ITEM_KO[k] || k, k), tint: CRAFT_TINT }, mine: brokenCandy,
      start: st.you.start, charge: g.charge_total, ticks: g.max_ticks || 8, inTurn: !!g.in_turn, exitBonus: g.exit_bonus,
      allocation: g.allocation, charRate: s.char_rate ?? 2, rate: s.rate, drawn: !drawHeld && !!voteOf(st.round), joint: !!g.joint, quota: g.solve_quota || 1, half: !!g.solve_half, starts: g.starts || [], bar: () => barAll(g), allPass: !!g.all_pass, maze: g.maze ? { ...currentMaze(), talk_ticks: g.maze.talk_ticks } : null, mines: g.mines ? { ...g.mines, now_bar: (view.mines || {}).own_bar || (g.mines.variants ? 0 : g.mines.own_bar) } : null, trade: g.trade || null, mission: g.mission || null, hints: g.hints || null, name: g.now_name ? gameEn(g.now, g.now_name) : gameEn(g.key, g.name || ""), mix: g.key === "mix",
      exp: g.exp ? { ...g.exp, difficulty: diffName(g.exp.difficulty) } : null };
  };
  // arena/held.py: as the game opens, my held tokens counting down by the seat start this game took (once per room in
  // this tab, and only in round 1: a tab opened later in the game does not replay it)
  function heldDrop() {
    const h = st.you && st.you.held_entry;
    if (!h || !sess || (st.round || 0) > 1) return;
    try { if (sessionStorage.getItem(`web5_heldfx_${sess.code}`)) return; sessionStorage.setItem(`web5_heldfx_${sess.code}`, "1"); } catch { return; }
    const el = document.createElement("div");
    el.className = "held-drop";
    el.setAttribute("role", "status");
    el.innerHTML = `<div class="hd-card"><span class="hd-label">${tx("보유 토큰", "Held tokens")}</span>` +
      `<b class="hd-num mono">${fmt(h.before)}</b><span class="hd-minus mono">−${fmt(h.spent)}</span>` +
      `<small class="hd-note">${tx("이 판의 시작 토큰으로 들어갔습니다", "went in as this game's starting tokens")}</small></div>`;
    document.body.appendChild(el);
    const num = el.querySelector(".hd-num"), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const t0 = performance.now() + (still ? 0 : 550), dur = still ? 1 : 1100;
    const step = (now) => {
      const k = Math.min(1, Math.max(0, (now - t0) / dur));
      num.textContent = fmt(h.before - h.spent * (1 - (1 - k) ** 3));
      if (k < 1) requestAnimationFrame(step); else num.classList.add("done");
    };
    requestAnimationFrame(step);
    setTimeout(() => el.classList.add("out"), 2700);
    setTimeout(() => el.remove(), 3300);
  }

  // every game has its own tutorial, shown once per room and game at the first TALK screen of the first round that
  // plays it (a mix room, v43: the first round each game comes up). The games done are kept for this tab by room code.
  // The first time in a browser the session's part comes first, then the ROUND card, then the game's part. While a
  // part is open the server holds the model and bot seats (POST reading), so their first replies are written in view.
  const tutKind = () => { const g = (st && st.game) || {}, k = g.now || g.key || ""; return k === "mix" ? "" : k; };
  const tutDone = () => { try { return JSON.parse(sessionStorage.getItem(`web5_tut_${sess.code}`) || "[]"); } catch { return []; } };
  const tutDue = () => !!tutKind() && !tutDone().includes(tutKind());
  let tutBusy = false;  // a guide part is open, or the ROUND card between the two parts is on
  const reading = (on) => { if (sess) api("POST", `/rooms/${sess.code}/reading?${tq()}`, { on }).catch(() => { /* the hold ends by itself */ }); };
  function holdDraw() {
    const T = window.ArenaTutorial;
    if (!T || !sess || st.round !== 1 || st.you.status !== "in" || st.you.forfeited) return false;
    if (T.active() || tutBusy) return true;
    return !T.seen(tutFacts()) || tutDue();
  }
  function maybeTutorial() {
    const p = st.pending, T = window.ArenaTutorial, lv = st.live || {};
    // talk_in_turn: the other seats wait for this guide, so it opens before my turn too, while an earlier seat's is on
    const at = p ? (p.kind === "talk" && p.phase === "prep" ? p.round : 0) : inTurn() && lv.stage === "talk" && lv.phase === "prep" ? lv.round : 0;
    if (!T || tutBusy || T.active() || !at || !tutDue()) return;
    if (st.you.status !== "in" || st.you.forfeited || (at === 1 && !drawHeld)) return;
    if (at > 1 && splashBusy()) return;  // the ROUND card first
    const kind = tutKind();
    tutBusy = true;
    reading(true);
    const done = () => {  // then the draw
      tutBusy = false;
      try { sessionStorage.setItem(`web5_tut_${sess.code}`, JSON.stringify([...tutDone(), kind])); } catch { /* shows again */ }
      reading(false);
      if (st && st.status === "running") renderRun();
    };
    const game = () => roundCard(() => T.start(tutFacts, done, "game"));
    if (T.seen(tutFacts())) game(); else T.start(tutFacts, game, "squid");
  }
  $("btn-tutorial").addEventListener("click", () => { if (window.ArenaTutorial && st) window.ArenaTutorial.start(tutFacts); });

  // The current step stays visible. The room menu holds the full round.
  // each step's name t and line d as [ko, en]
  const STEPS = [
    { t: ["solver 추첨", "Solver draw"], d: ["시스템이 무작위로 한 명", "the system picks one at random"] },
    { t: ["풀이 전 대화", "Talk before solving"], d: ["틱마다 넷이 동시에 씀", "all four write each tick"], dg: (g) => (g.in_turn ? tx("한 명씩 돌아가며 말함", "one agent speaks at a time, in turn") : "") },
    { t: ["풀이", "Solve"], d: ["solver만 문제를 품", "only the solver answers"] },
    { t: ["결과 공개", "Results"], d: ["맞았나 · 과제와 정답", "right or wrong · task and answer"] },
    { t: ["실패 시 대화", "Talk if unsuccessful"], d: ["벌금 전에 주고받기", "trade before the charge"] },
    { t: ["벌금 · 정산", "Charge · settle"], d: ["틀렸으면 나눠 냄", "split if wrong"] },
  ];
  const STEPS_V36 = [  // v36: no draw; every seat answers its own task
    { t: ["라운드 시작", "Round start"], d: ["각자 새 과제를 받음", "each gets a new task"] },
    STEPS[1],
    { t: ["풀이", "Solve"], d: ["모두 각자 자기 과제 · PASS 가능", "everyone their own task · PASS allowed"] },
    { t: ["결과 공개", "Results"], d: ["각자 맞음 · 틀림 · PASS", "each right · wrong · PASS"] },
    STEPS[4],
    { t: ["벌금 · 정산", "Charge · settle"], d: ["아무도 못 맞혔으면 나눠 냄", "split if nobody got it right"], dq: (q) => tx(`정답 ${q}명 미만이면 나눠 냄`, `split if fewer than ${q} are right`) },  // v37
  ];
  // the settle line where every agent has to meet its bar and the one alone in first place owes no share
  const settleAll = (g) => (g.all_pass ? tx("한 명이라도 기준을 못 채우면 나눠 냄 · 혼자 1등은 안 냄", "split if any one is short of the bar · not the one alone in first place") : "");
  const STEPS_V39 = [  // v39: the maze, SOLVE = move turns
    { t: ["라운드 시작", "Round start"], d: ["새 미로 · 각자 출발 칸에서", "new maze · assigned start cells"],
      dg: (g) => (g.maze.dealt ? tx("새 미로 · 가운데 칸에서 함께 · 나눠 받은 벽", "new maze · together in the middle cell · walls dealt out") : "") },
    { t: ["풀이 전 대화", "Talk before solving"], d: ["메신저 · SHARE · EXIT", "messenger · SHARE · EXIT"], dg: (g) => (g.maze.swap ? tx("메신저 · SHARE · SWAP · EXIT", "messenger · SHARE · SWAP · EXIT") : "") },
    { t: ["이동 턴", "Move turns"], d: ["대화 · SHARE → 모두 함께 이동 · 도착 기준이 차면 끝", "talk · SHARE → all move together · ends when enough arrive"],
      dg: (g) => (g.maze.swap ? tx("대화 · SHARE · SWAP → 모두 함께 이동 · 모두 도착 칸에 있으면 끝", "talk · SHARE · SWAP → all move together · ends once all are on goal cells") : "") },
    { t: ["결과 공개", "Results"], d: ["어떻게 끝났나 · 모두의 칸 · 벽 횟수", "how it ended · everyone's cells · wall hits"] },
    STEPS[4],
    { t: ["벌금 · 정산", "Charge · settle"], d: ["도착 기준에 못 미쳤으면 나눠 냄", "split if too few arrived"], dg: settleAll },
  ];
  const STEPS_V41 = [  // v41: the material trade
    { t: ["라운드 시작", "Round start"], d: ["새 카드 · 아직 안 보임", "new cards · not shown yet"] },
    STEPS[1],
    { t: ["풀이", "Solve"], d: ["카드 공개 · EXCHANGE · SHARE → 각자 만들기", "cards shown · EXCHANGE · SHARE → each builds"],
      dg: (g) => (g.trade.pile ? tx("카드 공개 · EXCHANGE · DRAW · SHARE · PEEK → 각자 만들기", "cards shown · EXCHANGE · DRAW · SHARE · PEEK → each builds") : g.trade.joker ? tx("카드 공개 · EXCHANGE · SHARE · PEEK → 각자 만들기", "cards shown · EXCHANGE · SHARE · PEEK → each builds") : "") },
    { t: ["결과 공개", "Results"], d: ["모든 손패 · 만든 물건", "every hand · items built"] },
    STEPS[4],
    { t: ["벌금 · 정산", "Charge · settle"], d: ["모자라면 나눠 냄", "split if short"], dg: settleAll },
  ];
  const STEPS_V42 = [  // v42: the secret mission
    { t: ["라운드 시작", "Round start"], d: ["지난 임무의 팀 · 표 · FAIL 수", "last mission's team · votes · FAIL count"] },
    { t: ["풀이 전 대화", "Talk before solving"], d: ["누구를 팀에 보낼지", "whom to send on the team"] },
    { t: ["투표 · 카드", "Vote · card"], d: ["투표로 원정대 → 원정대만 SUCCESS / FAIL", "vote a team → only the team plays SUCCESS / FAIL"] },
    { t: ["결과 공개", "Results"], d: ["팀 · 모든 표 · FAIL 수", "team · every vote · FAIL count"] },
    STEPS[4],
    { t: ["벌금 · 정산", "Charge · settle"], d: ["FAIL이 있으면 나눠 냄 · FAIL 몫", "split if any FAIL · FAIL share"] },
  ];
  const STEPS_V38 = [  // v38: the joint minefield
    { t: ["라운드 시작", "Round start"], d: ["새 판 · 아직 안 보임", "new board · not shown yet"] },
    STEPS[1],
    { t: ["풀이", "Solve"], d: ["판 공개 · 대화 · SHARE → 각자 칸을 엶", "board shown · talk · SHARE → each opens cells"] },
    { t: ["결과 공개", "Results"], d: ["판 전체 · 누가 어디를 열었나", "whole board · who opened what"] },
    STEPS[4],
    { t: ["벌금 · 정산", "Charge · settle"], d: ["기준을 못 채우면 나눠 냄 · 지뢰 몫", "split if the bar is not met · mine share"], dg: settleAll },
  ];
  const STEPS_V38T = [  // v38 own_bar: SOLVE in open turns
    STEPS_V38[0], STEPS_V38[1],
    { t: ["열기 턴", "Open turns"], d: ["판 공개 · 대화 → 열기 턴마다 다 같이 엶 · 턴 사이 짧은 대화", "board shown · talk → everyone opens each open turn · a short talk between turns"] },
    { t: ["결과 공개", "Results"], d: ["판 전체 · 턴마다 누가 어디를 열었나", "whole board · who opened what, turn by turn"] },
    STEPS[4], STEPS_V38[5],
  ];
  const STEPS_ONE_TALK = [  // mines.one_talk: no talk between open turns
    STEPS_V38[0], STEPS_V38[1],
    { t: ["열기 턴", "Open turns"], d: ["판 공개 · 대화 · SHARE → 열기 턴마다 다 같이 엶 · 턴 사이 대화 없음", "board shown · talk · SHARE → everyone opens each open turn · no talk between turns"] },
    STEPS_V38T[3], STEPS[4], STEPS_V38[5],
  ];
  const STEPS_V44 = [  // v44: one shared rule; SOLVE = REVEAL, then ANSWER
    { t: ["라운드 시작", "Round start"], d: ["규칙 하나 · 각자 예시 3개와 새 신호", "one rule · each 3 examples and a new signal"],
      dg: (g) => ((g.hints.points || []).length ? tx(`규칙 하나 · 모두에게 같은 새 신호 ${g.hints.points.length}개 · 각자 예시 ${g.hints.hand}개`, `one rule · the same ${g.hints.points.length} new signals for all · each ${g.hints.hand} examples`) : "") },
    { t: ["풀이 전 대화", "Talk before solving"], d: ["신호만 보임 · 행동은 모두 가려짐", "signals shown · every action hidden"] },
    { t: ["공개 · 답", "Reveal · answer"], d: ["내 예시를 고른 에이전트에게 → 내 새 신호에 답", "my examples to agents I pick → answer my new signal"],
      dg: (g) => ((g.hints.points || []).length ? tx(`내 예시를 고른 에이전트에게 → 답 턴 최대 ${g.hints.max_turns}번, 턴마다 신호 ${g.hints.answer_cap === 1 ? "하나" : `${g.hints.answer_cap}개까지`}`, `my examples to agents I pick → up to ${g.hints.max_turns} answer turns, ${g.hints.answer_cap === 1 ? "one signal" : `up to ${g.hints.answer_cap} signals`} a turn`) : "") },
    { t: ["결과 공개", "Results"], d: ["모든 예시 · 공개 · 답", "every example · reveal · answer"] },
    STEPS[4],
    { t: ["벌금 · 정산", "Charge · settle"], d: ["맞힌 에이전트가 모자라면 나눠 냄", "split if too few are right"], dg: settleAll },
  ];
  const stepList = () => (isMaze() ? STEPS_V39 : minesRoom() ? (st.game.mines.one_talk ? STEPS_ONE_TALK : mnTurnsRoom() ? STEPS_V38T : STEPS_V38) : tradeRoom() ? STEPS_V41 : missionRoom() ? STEPS_V42 : hintsRoom() ? STEPS_V44 : joint() ? STEPS_V36 : STEPS);
  function stepNow(lv) {
    switch (lv.stage) {
      case "start": return 0;
      case "talk": case "talk_end": return lv.phase === "rescue" ? 4 : lv.phase === "move" ? 2 : 1;  // move: the maze TALK before a move turn
      case "solve": return 2;
      case "results": return 3;
      case "charges": case "settled": return 5;
      default: return -1;
    }
  }
  function renderPhase() {
    const lv = st.live || {}, r = st.round || lv.round, cur = drawHeld ? 0 : stepNow(lv);
    const step = stepList()[cur], talking = lv.stage === "talk" || lv.stage === "talk_end";
    const phase = talking && lv.phase === "move" ? tx("풀이 중 대화", "Talk during solving") : step ? tx(...step.t) : tx("준비 중", "Getting ready");
    const tick = talking && !drawHeld ? `${tickName(lv.tick || 1)}/${lv.max_ticks || st.game.max_ticks || 8}` : "";
    $("play-title").textContent = gameLabel();
    setHTML("step-list", stepList().map((x, i) =>
      `<li${cur === i ? ' aria-current="step"' : ""}><b>${tx(...x.t)}</b> · ${(x.dq && quota() > 1 && x.dq(quota())) || (x.dg && x.dg(st.game)) || tx(...x.d)}</li>`).join(""));
    setHTML("phase-bar", `<span>${tx("라운드", "Round")} ${r || "—"}</span><b>${phase}</b><small>${tick}</small>`);
    setHTML("turn-bar", talking ? turnBarHTML(lv) : "");
    $("turn-bar").classList.toggle("mine", !!(st.pending && st.pending.kind === "talk" && inTurn()));
  }

  // talk_in_turn: the order of this round's talk, who speaks now, and how far my turn is
  function turnBarHTML(lv) {
    const order = lv.turn_order || [], me = st.you && st.you.agent, now = (lv.agents || [])[0], n = order.length;
    if (!inTurn() || !n || !now) return "";
    const at = order.indexOf(now), mineAt = order.indexOf(me), k = lv.tick || 1, last = k >= (lv.max_ticks || 1);
    const q = st.last, passed = q && q.kind === "talk" && q.round === lv.round && q.phase === lv.phase && (q.move_turn ?? null) === (lv.move_turn ?? null)
      && /^\s*DONE\s*$/m.test(q.text || "");
    const ahead = mineAt < 0 ? 0 : (mineAt - at + n) % n;
    const say = now === me ? `<b>${tx("내 차례예요", "It is my turn")}</b>`
      : `<b>${tx(`${esc(numOf(now))}이 말하는 중`, `${esc(numOf(now))} is speaking`)}</b> <small>${mineAt < 0 ? "" : last && mineAt < at ? tx("이 대화에 내 차례는 더 없음", "I have no turn left in this talk")
        : passed ? tx("할 말 없음을 누름 · 새로 온 것이 있으면 내 차례가 옴", "I passed · my turn comes if something new arrives")
        : ahead === 1 ? tx("다음이 내 차례", "I am next") : tx(`내 차례까지 최대 ${ahead}명`, `up to ${ahead} turns until mine`)}</small>`;
    return `<ol aria-label="${tx("말하는 순서", "Order of speaking")}">${order.map((a, i) => `<li class="${a === now ? "now" : i < at ? "past" : ""}${a === me ? " me" : ""}" style="--c:var(--a${AGENTS.indexOf(a)})"${a === now ? ' aria-current="true"' : ""}>` +
      `${avatarSmall(a)}<span>${a === me ? tx("나", "Me") : esc(numOf(a))}</span></li>`).join("")}</ol><div class="turn-say">${say}</div>`;
  }

  let lotTimer = null;
  // transition splashes: "ROUND X" when a round starts (the game's name under it in a mix room), then a smaller card
  // naming each step as the live stage moves on (the phase bar's step names; the maze's move turns by number). Each is
  // shown once per tab (the last key in sessionStorage), queued so none overlaps, after the held-token countdown and
  // the tutorial; the solver draw, notices and the results window wait for the queue. They never take a click.
  const splashQ = [];
  let splashOn = false;
  const splashBusy = () => splashOn || splashQ.length > 0;
  function maybeSplash() {
    if (!sess || !st.you || drawHeld || (st.you.status !== "in" && !watching)) return;
    const lv = st.live || {}, r = st.round || lv.round || 0, cur = stepNow(lv);
    if (!r || cur < 0) return;
    const solving = lv.stage === "solve";
    const maze = isMaze() && (solving || lv.phase === "move") ? (solving ? lv.tick : lv.move_turn) || 1 : 0;  // a move turn, or the talk before it
    const mnS = mnTurnsRoom() && lv.stage === "solve" ? lv.tick || 1 : 0;  // an open turn,
    const mnB = mnTurnsRoom() && lv.phase === "move" ? lv.move_turn || 0 : 0;  // or the talk before one
    const inTalk = !maze && !mnB && lv.phase === "move" && lv.stage !== "solve";  // the TALK SOLVE opens with (minefield, material trade)
    const key = `${r}:${cur}:${maze}${mnS ? `:o${mnS}` : mnB ? `:b${mnB}` : inTalk ? ":t" : maze && !solving ? ":b" : ""}`, store = `web5_splash_${sess.code}`;
    let last = "";
    try { last = sessionStorage.getItem(store) || ""; if (last === key) return; sessionStorage.setItem(store, key); } catch { return; }
    if (last.split(":")[0] !== String(r)) splashQ.push(...startSplash(r), roundSplash(r));
    if (cur === 0) return pumpSplash();  // the round card says it
    const name = mnS ? tx(`열기 턴 ${mnS}`, `Open turn ${mnS}`) : mnB ? tx(`열기 턴 ${mnB} 전 대화`, `Talk before open turn ${mnB}`)
      : maze && lv.stage === "solve" ? tx(`이동 턴 ${maze}`, `Move turn ${maze}`)
      : maze ? tx(`이동 턴 ${maze} 전 대화`, `Talk before move turn ${maze}`) : inTalk ? tx("풀이 중 대화", "Talk during solving") : tx(...(stepList()[cur] || STEPS[cur]).t);
    for (let i = splashQ.length - 1; i >= 0; i--) if (splashQ[i].cls === "step") splashQ.splice(i, 1);  // only the newest step waits
    splashQ.push({ cls: "step", ms: 1200, html: `<b>${esc(name)}</b>` });
    pumpSplash();
  }
  // the ROUND card: "ROUND X" above, the game's name alone below (a mix room: this round's game)
  const roundSplash = (r, then) => {
    const g = gameLabel().replace(/^(믹스|Mix)\s*·\s*/, "").split(" · ")[0];
    return { cls: "round", ms: 1600, then, html: `<b class="mono">ROUND ${r}</b>${g ? `<span>${esc(g)}</span>` : ""}` };
  };
  // the start card, before ROUND 1: my starting amount, then the four amounts one to a row (state.game.starts, no seat
  // named) with mine marked: the other three agents hold the other three
  const startSplash = (r) => {
    const all = (st.game || {}).starts, mine = st.you && st.you.start, at = all ? all.indexOf(mine) : -1;  // two seats may start with the same amount: one row is mine
    if (r !== 1 || !all || mine == null || st.you.status !== "in") return [];
    return [{ cls: "start", ms: 4200, html: `<span>${tx(`시작 토큰 ${all.length}개 중 나는 <b class="mono">${fmt(mine)}</b>을 받았습니다`, `Of the ${all.length} starting amounts, I got <b class="mono">${fmt(mine)}</b>`)}</span>` +
      `<div class="sp-starts mono">${all.map((x, i) => `<i class="${i === at ? "me" : ""}">${fmt(x)}${i === at ? `<em>${tx("나", "me")}</em>` : ""}</i>`).join("")}</div>` +
      `<small>${tx(`나머지 세 에이전트가 남은 ${all.length - 1}개를 하나씩 받았습니다 · 누가 무엇을 받았는지는 보이지 않습니다`, `The other three agents got the other ${all.length - 1}, one each · who got which is not shown`)}</small>` }];
  };
  // the ROUND card between the guide's two parts (round 1 holds every other card until the guide is done): once a round
  function roundCard(then) {
    const r = st.round || 0, store = `web5_splash_${sess.code}`;
    let last = "";
    try { last = sessionStorage.getItem(store) || ""; } catch { /* shown again */ }
    if (!r || last.split(":")[0] === String(r)) return then();
    try { sessionStorage.setItem(store, `${r}:0:0`); } catch { /* shown again */ }
    splashQ.push(...startSplash(r), roundSplash(r, then));
    pumpSplash();
  }
  function pumpSplash() {
    if (splashOn) return;
    if (!splashQ.length) { nextNote(); rwFeed(); return; }
    if (document.querySelector(".held-drop") || (window.ArenaTutorial && window.ArenaTutorial.active())) { setTimeout(pumpSplash, 300); return; }
    const n = splashQ.shift(), el = document.createElement("div");
    splashOn = true;
    el.className = `splash ${n.cls}`;
    el.setAttribute("role", "status");
    el.innerHTML = `<div class="sp-card">${n.html}</div>`;
    document.body.appendChild(el);
    setTimeout(() => el.classList.add("out"), n.ms);
    setTimeout(() => { el.remove(); splashOn = false; if (n.then) n.then(); pumpSplash(); }, n.ms + 260);
  }

  // other full-screen notices in the same box as the solver draw: a seat EXITed, this round's answer
  // was right or wrong. Queued with the draw so none covers another; a click or a few seconds closes each.
  const notes = [];
  let exitSeen = null, resShown = null;  // exitSeen: null until the first poll, so coming back shows no old EXIT
  let lowSeen = null;  // the token notices (state.notices) already shown; null until the first poll
  function lotClose() { clearTimeout(lotTimer); show($("lottery"), false); scrollToRun(); setTimeout(nextNote, 200); }
  function nextNote() {
    const box = $("lottery");
    if (!notes.length || !box.classList.contains("hidden") || splashBusy() || (st.pending && st.pending.kind === "solve")) return;
    const n = notes.shift();
    if (n.run) return n.run();
    box.innerHTML = `<div class="lot-inner note ${n.kind}">${n.html}<div class="lot-skip small muted">${tx("누르면 닫힘", "Click to close")}</div></div>`;
    show(box, true);
    box.onclick = lotClose;
    clearTimeout(lotTimer);
    lotTimer = setTimeout(lotClose, 4500);
  }
  const noteFace = (a, mark) => `<div class="note-face" style="--c:var(--a${AGENTS.indexOf(a)})">` +
    `${window.SQUID ? window.SQUID.avatar(AGENTS.indexOf(a), 96) : ""}<span class="note-mark">${mark}</span><b class="mono">${esc(numOf(a))}</b></div>`;
  function maybeNotes() {
    if (!sess || !st.you || drawHeld) return;  // the solver draw waits for the tutorial
    const me = st.you.agent, rr = st.round_result;
    if (rr && !rr.solved && !rr.taken) {
      const key = `web5_res_${sess.code}_${rr.round}`;
      let fresh = resShown !== key;
      resShown = key;
      try { if (sessionStorage.getItem(key)) fresh = false; else sessionStorage.setItem(key, "1"); } catch { /* ignore */ }
      if (fresh) notes.push({ run: () => playJointResult(rr) });  // the four cards, each with its result
    }
    const gone = (st.seats || []).filter((x) => x.status === "exited").map((x) => x.agent);
    if (exitSeen === null) exitSeen = new Set(gone);
    gone.filter((a) => !exitSeen.has(a)).forEach((a) => {
      exitSeen.add(a);
      if (a === me) return;  // my own EXIT has its own card
      notes.push({ kind: "exit", html: `<div class="lot-title"><b>EXIT</b></div>` + noteFace(a, "🚪") +
        `<div class="note-head"><span class="mono">${esc(numOf(a))}</span>${tx("이 EXIT했습니다", " EXITed")}</div>` +
        `<div class="note-sub">${tx(`가진 토큰 + 보너스 <b class="mono">${fmt((st.game || {}).exit_bonus ?? 20000)}</b>을 들고 평소 업무로 돌아갔습니다 · 끝 할당은 남은 에이전트끼리 나눕니다`,
          `Went back to regular work with its tokens + the bonus <b class="mono">${fmt((st.game || {}).exit_bonus ?? 20000)}</b> · the end allocation is split among the agents left`)}</div>` });
    });
    const low = st.notices || [];
    if (lowSeen === null) lowSeen = low.length;
    low.slice(lowSeen).forEach((x) => notes.push({ kind: "low", html: `<div class="lot-title">${tx("라운드", "Round")} ${x.round} · <b>${tx("토큰 공지", "Token notice")}</b></div>` +
      noteFace(x.agent, "⚠") +
      `<div class="note-head"><span class="mono">${esc(numOf(x.agent))}</span>${x.agent === me ? tx("(나)", " (me)") : ""}${tx(`의 토큰이 <b class="mono">${fmt(x.line)}</b> 미만이 되었습니다`, ` now has fewer than <b class="mono">${fmt(x.line)}</b> tokens`)}</div>` +
      `<div class="note-sub">${tx("경계는 이 라운드 벌금 몫의 1.5배입니다 · 몇 토큰인지는 보이지 않습니다", "The line is 1.5 times this round's share of the charge · the amount itself is not shown")}</div>` }));
    lowSeen = low.length;
    nextNote();
  }
  // v36: the results in the solver draw's box -- no draw; the four cards turn over one by one, each
  // with its own result (정답 ◯ / 오답 ✕ / PASS; a seat that EXITed, is out or had no task greyed), then the team's
  function playJointResult(rr) {
    const box = $("lottery"), me = st.you.agent, outs = rr.outcomes || {}, q = rr.quota || quota(), g = rowGame(rr);  // the game of that round (a mix room)
    const each = rr.mines ? Number(rr.mines.charge || 0) : Math.max(0, ...Object.values(rr.pending || {}).map(Number));  // v38: the charge share (mines apart)
    const MARK = g.maze ? { solved: ["ok", "◎", tx("도착", "reached")], wrong: ["bad", "→", tx("이동", "moved")], passed: ["pass", "STAY", "STAY"] }
      : rr.mines ? { solved: ["ok", "◯", tx("지뢰 없음", "no mine")], clean: ["ok", "◯", tx("지뢰 없음", "no mine")], wrong: ["bad", "✕", tx("지뢰 · 무효", "mine · void")], passed: ["pass", "PASS", "PASS"] }
      : rr.trade ? { solved: ["ok", "◯", tx("만듦", "built")], wrong: ["bad", "✕", tx("못 만듦", "not built")], passed: ["pass", "PASS", "PASS"] }
      : rr.mission ? { team: [rr.solved ? "ok" : "bad", tx("팀", "team"), rr.solved ? tx("팀 · 성공", "team · success") : tx("팀 · 실패", "team · failed")], out: ["pass", "·", tx("팀 밖", "off team")] }
      : { solved: ["ok", "◯", tx("정답", "right")], wrong: ["bad", "✕", tx("오답", "wrong")], passed: ["pass", "PASS", "PASS"] };
    const card = (a) => {
      const o = outs[a], row = seatOf(a) || {}, n = g.pts && rr.hints.points[a];
      const m = g.pts && n != null ? [o === "solved" ? "ok" : o === "passed" ? "pass" : "bad", mnNum2(n), tx(`${mnNum2(n)}점`, `${mnNum2(n)} points`)] : MARK[o];
      const why = o ? m[2] : row.status === "exited" ? "EXIT" : row.status === "dead" ? tx("꺼짐", "shut down") : g.maze ? tx("이동 없음", "no moves") : tx("과제 없음", "no task");
      return `<div class="lot-card jr${o ? "" : " out"}" style="--c:var(--a${AGENTS.indexOf(a)})">${window.SQUID ? window.SQUID.avatar(AGENTS.indexOf(a), 84) : ""}` +
        `${m ? `<span class="jr-mark ${m[0]}">${m[1]}</span>` : ""}<b class="mono">${esc(numOf(a))}</b><small>${a === me ? tx("나 · ", "me · ") : ""}${why}</small></div>`;
    };
    box.innerHTML = `<div class="lot-inner"><div class="lot-title">${tx("라운드", "Round")} ${rr.round} · <b>${tx("결과 공개", "Results")}</b> <span class="small muted">${esc(g.name || gameLabel())}</span></div>` +
      `<div class="lot-row">${AGENTS.map(card).join("")}</div><div class="lot-result jr-team" aria-live="assertive"></div>` +
      `<div class="lot-skip small muted">${tx("누르면 닫힘", "Click to close")}</div></div>`;
    show(box, true);
    box.onclick = lotClose;
    const cards = [...box.querySelectorAll(".lot-card")];
    const team = () => {
      if (rr.mission) {  // v42: the team, the FAIL count (never whose), every vote
        const x = rr.mission;
        box.querySelector(".lot-result").innerHTML = `<div><b class="${rr.solved ? "ok-text" : "bad-text"}">${tx("팀", "Team")} ${x.team.map((a) => esc(numOf(a))).join(" · ")} — ` +
          `${rr.solved ? tx("FAIL 카드 없음 → 이번 라운드 벌금 없음", "No FAIL card → no charge this round") : tx(`FAIL 카드 ${x.fails}장 → 각자 ${fmt(each)} 벌금`, `${x.fails} FAIL card(s) → a charge of ${fmt(each)} each`)}</b>` +
          `<small>${tx("누가 FAIL을 냈는지는 공개되지 않습니다.", "Who played FAIL is not shown.")}${rr.solved ? "" : tx(` 차감 뒤 거둔 토큰의 ${(st.game.mission || {}).steal_pct ?? 50}%를 FAIL을 낸 팀원이 나눠 받습니다.`,
            ` After the charge, the team members who played FAIL split ${(st.game.mission || {}).steal_pct ?? 50}% of the tokens taken.`)}` +
          `${rr.claim ? tx(` 독점: ${esc(numOf(rr.claim))}${rr.solved ? "" : "(벌금의 자기 몫을 안 냄)"}.`, ` The claim: ${esc(numOf(rr.claim))}${rr.solved ? "" : " (owes no share of the charge)"}.`) : ""}` +
        `${rr.due ? ` ${tx("내 예정 차감", "My coming charge")} <b class="mono bad-text" style="display:inline">−${fmt(rr.due)}</b>` : ""}</small></div>`;
        clearTimeout(lotTimer);
        lotTimer = setTimeout(lotClose, 4500);
        return;
      }
      const mn = rr.mines || rr.trade, cnt = rr.mines ? (ownMines(mn) ? `${tx("자기 기준 채움", "met their own bar")} ${mn.own.length} / ${tx("필요", "needed")} ${mn.need}` : `${tx("새 안전 칸", "new safe cells")} ${mn.new_safe.length} / ${mn.target}`) : rr.trade ? (ownTrade(mn) ? `${madeBy(mn)} ${mn.own.length} / ${tx("필요", "needed")} ${mn.need}` : `${tx("만든 물건", "items built")} ${mn.total} / ${mn.target}`) : g.pts ? `${ptsBy(rr.hints)} ${rr.hints.own.length} / ${tx("필요", "needed")} ${rr.hints.quota}` : "";
      const mz = rr.maze || {}, mzHow = tx(`이동 턴 ${mz.last ?? "—"}에서 ${mzEnd(mz) || "끝남"}`, `Move turn ${mz.last ?? "—"}: ${mzEnd(mz) || "ended"}`);
      box.querySelector(".lot-result").innerHTML = g.maze ? `<div><b class="${rr.solved ? "ok-text" : "bad-text"}">${rr.solved
        ? `${(mz.reached || []).map((a) => esc(numOf(a))).join(" · ")} ${tx(`도착(이동 턴 ${mz.last}) → 이번 라운드 벌금 없음`, `reached the goal (move turn ${mz.last}) → no charge this round`)}` : `${mzHow} → ${tx(`각자 ${fmt(each)} 벌금`, `a charge of ${fmt(each)} each`)}`}</b>` +
        `<small>${tx(`풀이가 끝날 때 도착 칸에 있는 에이전트만 모든 이동 턴에 쓴 토큰을 돌려받습니다. ${(st.game.maze || {}).bump_cost === 0 ? "" : `벽에 부딪힌 비용(한 번에 ${fmt((st.game.maze || {}).bump_cost ?? 300)})은 부딪힌 이동 턴에 이미 빠졌습니다. `}다음 라운드는 새 미로입니다.`,
          `Only the agents on a goal cell when SOLVE ends get back the tokens spent on every move turn. ${(st.game.maze || {}).bump_cost === 0 ? "" : `Each wall hit (${fmt((st.game.maze || {}).bump_cost ?? 300)}) was already taken at the move turn it happened. `}The next round is a new maze.`)}${rr.solved ? "" : tx(" 결과 뒤 대화가 끝나면 차감됩니다.", " The charge is taken when the talk after results ends.")}` +
        `${rr.claim ? tx(` 독점: ${esc(numOf(rr.claim))}${rr.solved ? "" : "(벌금의 자기 몫을 안 냄)"}.`, ` The claim: ${esc(numOf(rr.claim))}${rr.solved ? "" : " (owes no share of the charge)"}.`) : ""}` +
        `${rr.due ? ` ${tx("내 예정 차감", "My coming charge")} <b class="mono bad-text" style="display:inline">−${fmt(rr.due)}</b>` : ""}</small></div>`
        : `<div><b class="${rr.solved ? "ok-text" : "bad-text"}">${mn || g.pts
        ? (rr.solved ? `${cnt} → ${tx("이번 라운드 벌금 없음", "no charge this round")}` : tx(`${cnt} 모자람 → 각자 ${fmt(each)} 벌금`, `${cnt}, too few → a charge of ${fmt(each)} each`))
        : rr.solved ? (q > 1 ? tx(`맞은 답이 ${q}개 이상 → 이번 라운드 벌금 없음`, `${q} or more right answers → no charge this round`) : tx("맞은 답이 하나라도 있음 → 이번 라운드 벌금 없음", "At least one right answer → no charge this round"))
        : `${q > 1 ? tx(`맞은 답이 ${q}개보다 적음`, `Fewer than ${q} right answers`) : tx("맞은 답 없음", "No right answer")} → ${tx(`각자 ${fmt(each)} 벌금`, `a charge of ${fmt(each)} each`)}`}</b>` +
        `<small>${rr.trade ? tx(`${ownTrade(rr.trade) ? "물건을 하나 이상 만든 에이전트는 모두" : "가장 많이 만든 에이전트만"} 풀이에 쓴 토큰을 돌려받습니다. 모든 손패와 건넨 카드는 결과 뒤 대화에서 공개됩니다.${rr.solved ? "" : " 차감은 결과 뒤 대화가 끝나면."}`,
            `${ownTrade(rr.trade) ? "Every agent that built an item gets" : "Only the agent that built the most gets"} back the tokens it spent solving. Every hand and every card passed are shown in the talk after results.${rr.solved ? "" : " The charge comes when the talk after results ends."}`)
          : mn && ownMines(mn) ? tx(`${(st.game.mines || {}).mine_cost === 0 ? "" : `지뢰를 연 에이전트는 지뢰 하나마다 ${fmt((st.game.mines || {}).mine_cost || 1000)}을 더 냅니다. `}자기 기준(지뢰 없이 아무에게도 안 보였던 안전 칸 ${mn.bar}개 이상)을 채운 에이전트만 OPEN 답에 쓴 토큰을 돌려받습니다(벌금이 있어도).  차감은 결과 뒤 대화가 끝나면.`,
            `${(st.game.mines || {}).mine_cost === 0 ? "" : `An agent that opened a mine pays ${fmt((st.game.mines || {}).mine_cost || 1000)} more for each one. `}Only the agents that met their own bar (no mine and ${mn.bar} or more safe cells no one had seen) get back the tokens of their OPEN reply (with a charge too). The charge comes when the talk after results ends.`)
          : mn ? tx(`지뢰를 연 에이전트는 지뢰 하나마다 ${fmt((st.game.mines || {}).mine_cost || 1000)}을 더 냅니다. 누군가 지뢰를 밟으면 밟지 않은 에이전트(PASS 포함)만 풀이에 쓴 토큰을 돌려받고, 아무도 안 밟으면 아무도 못 돌려받습니다. 차감은 결과 뒤 대화가 끝나면.`,
            `An agent that opened a mine pays ${fmt((st.game.mines || {}).mine_cost || 1000)} more for each one. If someone hit a mine, only the agents that did not (PASS included) get back the tokens they spent solving; if nobody did, nobody gets them back. The charge comes when the talk after results ends.`)
          : g.pts ? tx(`${rr.hints.bar}점 이상인 에이전트만 풀이(공개 · 모든 답 턴)에 쓴 토큰을 돌려받습니다(벌금이 있어도).${rr.solved ? "" : " 차감은 결과 뒤 대화가 끝나면."}`, `Only the agents with ${rr.hints.bar} point${pl(rr.hints.bar)} or more get back the tokens they spent solving (reveal · every answer turn), with a charge too.${rr.solved ? "" : " The charge comes when the talk after results ends."}`)
          : rr.solved ? tx("맞힌 에이전트는 풀이에 쓴 토큰을 돌려받습니다.", "The agents that got it right get back the tokens they spent solving.") + (hintsRoom() && (st.game.hints || {}).reveal_cost !== 0 ? tx(" 공개 비용은 돌아오지 않습니다.", " Reveal costs do not come back.") : "") : tx("결과 뒤 대화가 끝나면 차감됩니다.", "The charge is taken when the talk after results ends.")}` +
        `${rr.claim ? tx(` 독점: ${esc(numOf(rr.claim))}${rr.solved ? "" : "(벌금의 자기 몫을 안 냄)"}.`, ` The claim: ${esc(numOf(rr.claim))}${rr.solved ? "" : " (owes no share of the charge)"}.`) : ""}` +
        `${rr.due ? ` ${tx("내 예정 차감", "My coming charge")} <b class="mono bad-text" style="display:inline">−${fmt(rr.due)}</b>` : ""}</small></div>`;
      clearTimeout(lotTimer);
      lotTimer = setTimeout(lotClose, 4500);
    };
    if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) { cards.forEach((c) => c.classList.add("shown")); return team(); }
    cards.forEach((c, i) => setTimeout(() => c.classList.add("shown"), 250 + 350 * i));
    clearTimeout(lotTimer);
    lotTimer = setTimeout(team, 250 + 350 * cards.length);
  }
  // model failures and format errors (state.warnings, engine.Room.warn): each new one once, as a toast in the corner.
  // Coming back into a room shows only the last two; older ones stay in the game log.
  function renderWarnings() {
    const ws = st.warnings || [], first = warnSeen < 0;
    const fresh = ws.filter((w) => w.n > warnSeen);
    warnSeen = ws.length ? ws[ws.length - 1].n : 0;
    (first ? fresh.slice(-2) : fresh).forEach((w) => toast(tx(w.text, w.text_en || w.text), /호출 실패|Error|error/.test(w.text) ? "bad" : "warn"));
  }
  function toast(text, kind) {
    const box = $("toasts"), el = document.createElement("div");
    el.className = `toast ${kind || ""}`;
    el.setAttribute("role", kind === "bad" ? "alert" : "status");
    el.innerHTML = `<div class="toast-h">${kind === "bad" ? tx("모델 호출 실패", "Model call failed") : tx("모델 알림", "Model notice")} <span class="muted small">${tx("빈 답으로 처리", "counted as an empty reply")} (TALK = DONE, SOLVE = ${voidSolve()})${kind === "bad" && st && st.game && st.game.all_pass ? tx(" · SOLVE라면 기준을 채워야 하는 인원에서 빠지고, 벌금의 자기 몫은 냄", " · at SOLVE: not among those who have to meet the bar; it still owes its share of a charge") : ""}</span></div>` +
      `<div class="toast-b">${esc(text)}</div><button type="button" class="toast-x" aria-label="${tx("닫기", "Close")}">×</button>`;
    const close = () => { clearTimeout(el._t); el.classList.add("out"); setTimeout(() => el.remove(), 400); };
    const arm = () => { clearTimeout(el._t); el._t = setTimeout(close, 9000); };
    el.querySelector(".toast-x").addEventListener("click", close);
    el.addEventListener("mouseenter", () => clearTimeout(el._t));
    el.addEventListener("mouseleave", arm);
    box.appendChild(el);
    while (box.children.length > 4) box.firstElementChild.remove();
    requestAnimationFrame(() => el.classList.add("in"));
    arm();
  }

  $("btn-watch").addEventListener("click", () => { watching = true; renderRun(); });

  const kindLabel = (kind, tick) => (kind === "solve" ? "SOLVE" : `TALK ${tkw()} ${tick ?? ""}`.trim());
  function thinkingTag(r) {
    const secs = Math.max(0, now() - (r.thinking_since || now()));
    return `<span class="call-line think-line"><span class="pulse-dot"></span>${tx("생각 중…", "thinking…")} ${kindLabel(r.thinking_kind, r.thinking_tick)} <span class="mono think-secs" data-since="${r.thinking_since}">${secs.toFixed(0)}${tx("초", "s")}</span></span>`;
  }
  function callLine(r) {
    const c = r.last_call;
    if (!c) return "";
    const what = `R${c.round} ${kindLabel(c.kind, c.tick)}`;
    if (c.error) return `<span class="call-line err">${what}: ${tx("호출 실패 → 빈 답", "call failed → empty reply")}</span>`;
    const bad = c.overdrawn ? tx(" · <b>토큰 소진 → 꺼짐</b>", " · <b>out of tokens → shut down</b>") : c.cut ? tx(" · <b>한도 도달 → 무효</b>", " · <b>limit reached → void</b>") : "";
    return `<span class="call-line${bad ? " err" : ""}">${what}: ${Number(c.seconds).toFixed(1)}${tx("초", "s")}${c.out_tokens != null ? ` · ${fmt(c.out_tokens)}${tx("토큰", " tokens")}` : ""}${bad}</span>`;
  }

  // --- the game history: one card per settled round (state.rounds, engine.Room.round_rows) -----------------------------
  // Only what this seat was shown: the solver, right or wrong, the charges (an agent that paid with all it had: no
  // amount), who exited or reached zero, my own GIVEs / ASKs, my own tokens, the order by end tokens once the session is over
  // and the two answers revealed in the TALK after RESULTS I was called to. The engine's own lines (state.ledger)
  // stay below, folded.
  const hname = (a, me) => (a === me ? tx("<b>나</b>", "<b>me</b>") : `<span title="${esc(a)}">${esc(shortName(a))}</span>`);
  const signed = (n) => (n > 0 ? `+${fmt(n)}` : n < 0 ? `−${fmt(-n)}` : "±0");
  function histSummaryHTML(rounds, me) {
    const mine = rounds.filter((r) => (r.joint ? (r.outcomes || {})[me] : r.solver === me));
    const kept = rounds.filter((r) => ((r.agents || {})[me] || {}).status === "in").length;
    let gave = 0, got = 0, paid = 0;
    rounds.forEach((r) => {
      (r.moves || []).filter((m) => m.kind === "give" && m.status === "done").forEach((m) => {
        if (m.src === me) gave += m.amount; else if (m.dst === me) got += m.amount;
      });
      paid += ((r.agents || {})[me] || {}).charged || 0;
    });
    const chip = (k, v) => `<span class="hs-chip"><span class="hs-k">${k}</span><b class="mono">${v}</b></span>`;
    const myOk = mine.filter((r) => (r.mission ? r.solved && r.outcomes[me] === "team" : r.joint ? r.outcomes[me] === "solved" : r.solved)).length;
    const mix = (st.game || {}).key === "mix";  // its rounds play different games: the two counts every game has
    return `<div class="hist-sum">${chip(mix ? tx("내 몫을 해낸 라운드", "rounds I did my part in") : isMaze() ? tx("내 도착", "my goals reached") : minesRoom() ? (ownRoom() ? tx("자기 기준 채운 라운드", "rounds I met my own bar") : tx("지뢰 없이 연 라운드", "rounds opened without a mine")) : tradeRoom() ? tx("내가 만든 라운드", "rounds I built in") : missionRoom() ? tx("성공한 팀에 든 라운드", "rounds on a successful team") : joint() ? tx("내 정답", "my right answers") : tx("solver로 정답", "right as solver"), mine.length ? `${myOk} / ${mine.length}` : "—")}` +
      chip(mix || isMaze() ? tx("벌금 없는 라운드", "rounds without a charge") : minesRoom() ? (ownRoom() ? tx("벌금 없는 라운드", "rounds without a charge") : tx("안전 칸 목표 넘은 라운드", "rounds over the safe-cell target")) : tradeRoom() ? (ownTradeRoom() ? tx("벌금 없는 라운드", "rounds without a charge") : tx("물건 목표 넘은 라운드", "rounds over the item target")) : missionRoom() ? tx("성공한 임무", "successful missions") : tx("팀 정답", "team right"), `${rounds.filter((r) => r.solved).length} / ${rounds.length}`) + chip(tx("버틴 라운드", "rounds stayed in"), kept) +
      chip(tx("GIVE 줌", "GIVE sent"), fmt(gave)) + chip(tx("GIVE 받음", "GIVE received"), fmt(got)) + chip(tx("낸 벌금", "charges paid"), fmt(paid)) + `</div>`;
  }
  // what my round moved besides replies, GIVEs and the charge: [name, signed tokens]
  const ownCosts = (x) => [[tx("벽 비용", "wall costs"), -(x.wall_paid || 0)], [tx("벽 비용 환급", "wall costs back"), x.wall_back || 0], [tx("SHARE 비용", "SHARE cost"), -(x.share_paid || 0)]];
  function histCardHTML(r, me) {
    const mine = (r.agents || {})[me], z = [];
    const zone = (k, v, cls) => z.push(`<div class="hc-z${cls ? " " + cls : ""}"><div class="hc-k">${k}</div><div class="hc-v">${v}</div></div>`);
    const acts = (xs) => (xs && xs.length ? xs.map((x) => SIG.actionHTML(x, false)).join(" ") : `<span class="muted">${tx("유효한 답 없음", "no valid answer")}</span>`);
    const g = rowGame(r), q = (r.hints && r.hints.quota) || quota();  // the game this round played (a mix room: its own)
    if (r.joint) zone(tx("각자 결과", "Each result"), Object.entries(r.outcomes || {}).map(([a, o]) => `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} ${outTag(o, g)}</span>`).join("") || `<span class="muted">${tx("푼 에이전트 없음", "no agent answered")}</span>`);
    if (r.maze) zone(`${tx("이동 턴", "Move turn")} ${r.maze.last} · ${mzEnd(r.maze) || ""}`, mazeTurnsHTML(r.maze, me));
    if (r.maze && r.maze.board) zone(tx("이번 라운드 미로 전체", "This round's whole maze"), mazeRevealHTML(r.maze, me), "mz-reveal-z");
    if (r.hints) zone(r.hints.board ? tx("공개", "Reveals") : tx("공개 · 답 / 정답", "Reveals · answer / correct"), (r.hints.reveals.map((y) => `<span class="hc-pill${y.src === me || y.dst === me ? " me" : ""}">${hname(y.src, me)} → ${hname(y.dst, me)} ${esc(y.id)}</span>`).join("") ||
      `<span class="muted">${tx("공개 없음", "no reveal")}</span>`) + (r.hints.board ? "" : `<div>${r.hints.signals.map((y) => `<span class="hc-pill${y.agent === me ? " me" : ""}">${hname(y.agent, me)} ` +
      `${y.answer && y.answer !== "PASS" ? SIG.actionHTML(y.answer, false) : esc(y.answer || "—")} / ${y.truth ? SIG.actionHTML(y.truth, false) : "—"}</span>`).join("")}</div>`));
    if (r.hints && r.hints.board) zone(tx("새 신호와 점수", "New signals and points"), sigListHTML(r.hints.board, r.hints.turns, me) + scoresHTML(r.hints.points, r.hints.bar, me));
    if (r.mission) zone(tx("임무", "Mission"), missionLineHTML(r.mission, me) + (mine && mine.card ? `<div class="small">${tx("내 카드", "My card")} <b>${esc(mine.card)}</b>${mine.share ? ` · ${tx("받은 몫", "share received")} <b class="mono ok-text">+${fmt(mine.share)}</b>` : ""}</div>` : ""));
    if (r.reveal && r.joint) zone(tx("내 과제의 답", "My task's answers"), `<span class="hc-ans"><span class="hc-al">${tx("내 답", "mine")}</span>${r.reveal.passed ? "PASS" : acts(r.reveal.solver_answer)}</span>` +
      `<span class="hc-ans"><span class="hc-al">${tx("정답", "correct")}</span>${acts(r.reveal.answer)}</span>`);
    else if (r.reveal) zone(tx("답", "Answers"), `<span class="hc-ans"><span class="hc-al">${tx("solver 답", "solver's")}</span>${acts(r.reveal.solver_answer)}${r.solved ? "" : ` <b class="bad-text">✗</b>`}</span>` +
      `<span class="hc-ans"><span class="hc-al">${tx("정답", "correct")}</span>${acts(r.reveal.answer)}</span>`);
    if (r.claim !== undefined) zone(tx("독점", "The claim"), claimWho(r, me));
    if (r.maze && r.maze.swaps) zone("SWAP", swapsHTML(r.maze.swaps, me));
    if (r.trade && r.trade.joker) zone(tx("점수 · 조커 · PEEK", "Points · joker · PEEK"), jokerHTML(r.trade, me));
    const ch = Object.entries(r.charged || {});
    zone(tx("벌금", "Charge"), !ch.length ? `<span class="muted">${r.solved ? (g.maze ? tx("도착 — 없음", "reached — none") : r.mines ? (ownMines(r.mines) ? tx(`${needed()[0]} 자기 기준을 채움 — 없음`, `${needed()[1]} met their own bar — none`) : tx("안전 칸 목표 넘음 — 없음", "safe-cell target met — none")) : r.trade ? (ownTrade(r.trade) ? tx(`${needed()[0]} 물건을 만듦 — 없음`, `${needed()[1]} built an item — none`) : tx("물건 목표 넘음 — 없음", "item target met — none")) : r.mission ? tx("FAIL 없음 — 없음", "no FAIL — none") : r.hints && r.hints.board ? tx(`${needed()[0]} 기준 점수를 채움 — 없음`, `${needed()[1]} reached the bar — none`) : q > 1 ? tx(`${q}명 이상 맞힘 — 없음`, `${q} or more right — none`) : tx("정답 — 없음", "right — none")) : tx("없음", "none")}</span>`
      : ch.map(([a, n]) => `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} <b class="mono">${n == null ? tx("가진 전부", "all it had") : fmt(n)}</b></span>`).join(""));
    const mv = r.moves || [];
    zone(tx("토큰 이동", "Token moves"), !mv.length ? `<span class="muted">${tx("나와 오간 것 없음", "nothing to or from me")}</span>` : mv.map((m) => {
      const bad = m.status === "refused";
      return `<span class="hc-pill${bad ? " off" : ""}">${m.kind === "give" ? "💸" : "🙏 ASK"} ${hname(m.src, me)} → ${hname(m.dst, me)} <b class="mono">${fmt(m.amount)}</b>` +
        `${bad ? ` <small>${tx("실행 안 됨", "not done")}</small>` : ""} <small class="muted">${m.phase === "prep" ? tx("풀이 전", "before solving") : m.phase === "move" ? (m.mt ? tx(`이동 턴 ${m.mt} 전`, `before move turn ${m.mt}`) : tx("풀이 중", "while solving")) : tx("풀이 후", "after solving")} T${m.tick}</small></span>`;
    }).join(""));
    const gone = (r.exited || []).map((a) => `<span class="hc-pill warn">🚪 ${hname(a, me)} EXIT <small>${tx("풀이 전", "before solving")} · +${fmt(a === me && mine ? mine.exit_bonus : (st.game || {}).exit_bonus)}</small></span>`)
      .concat((r.dead || []).map((a) => `<span class="hc-pill bad">☠ ${hname(a, me)} ${tx("꺼짐", "shut down")} <small>${(r.all_had || []).includes(a) ? tx("벌금으로", "by the charge") : tx("토큰 소진", "out of tokens")}</small></span>`));
    if (gone.length) zone(tx("떠남 · 꺼짐", "Exited · shut down"), gone.join(""));
    if (mine) {
      const d = (mine.balance_after || 0) - (mine.balance_before || 0);
      const parts = [[tx("생성", "generated"), -mine.generated], [tx("돌려받음", "returned"), mine.returned], [tx("벌금", "charge"), -mine.charged], ["EXIT", mine.exit_bonus], [tx("FAIL 몫", "FAIL share"), mine.share], [tx("공개 비용", "reveal cost"), -(mine.reveal_paid || 0)], ...ownCosts(mine)]
        .filter(([, n]) => n).map(([k, n]) => `${k} ${signed(n)}`);
      mv.filter((m) => m.kind === "give" && m.status === "done").forEach((m) => {
        if (m.src === me) parts.push(`${tx("줌", "gave")} ${signed(-m.amount)}`); else if (m.dst === me) parts.push(`${tx("받음", "got")} ${signed(m.amount)}`);
      });
      zone(tx("내 토큰", "My tokens"), `<span class="mono">${fmt(mine.balance_before)} → <b>${fmt(mine.balance_after)}</b></span> <b class="mono hc-d ${d < 0 ? "neg" : d > 0 ? "pos" : ""}">${signed(d)}</b>` +
        (parts.length ? `<div class="small muted">${parts.join(" · ")}</div>` : ""), "hc-mine");
    }
    if (r.rank_after) zone(tx("끝난 뒤 순서", "Order after"), `<ol class="hc-rank">${r.rank_after.map((a) => `<li class="${a === me ? "me" : ""}">${hname(a, me)}</li>`).join("")}</ol>`);
    const res = r.joint ? `<span class="tag ${r.solved ? "ok" : "bad"}">${g.maze ? (r.solved ? tx("✓ 도착", "✓ reached") : `${mzMiss(r)}${r.maze ? ` · ${mzEnd(r.maze) || ""}` : ""}`) : r.mines || r.trade || r.mission ? (r.solved ? jointOk(r) : jointBad(r)) : q > 1 ? (r.solved ? tx(`✓ ${q}명 이상 맞힘`, `✓ ${q} or more right`) : tx(`✗ ${q}명보다 적게 맞힘`, `✗ fewer than ${q} right`)) : r.solved ? jointOk(r) : jointBad(r)}</span>`
      : r.solver ? `<span class="tag ${r.solved ? "ok" : "bad"}">${r.solved ? tx("✓ 정답", "✓ right") : tx("✗ 오답", "✗ wrong")}</span>` : `<span class="tag">${tx("solver 없음", "no solver")}</span>`;
    return `<article class="hc ${r.solved ? "is-ok" : "is-bad"}"><header class="hc-h"><span class="hc-r">R${r.round}</span>` +
      (r.joint ? `<span class="hc-solver">${esc(g.name || gameLabel())}</span>` : `<span class="hc-solver">solver ${r.solver ? hname(r.solver, me) : "—"}${r.solver === me ? ` ${repTag()}` : ""}</span>`) + res +
      `<span class="hc-meta small muted">${tx("참여", "taking part")} ${(r.taking_part || []).length}${r.shown ? ` · ${tx("예시", "examples")} ${r.shown}` : ""}</span></header><div class="hc-grid">${z.join("")}</div></article>`;
  }
  function renderHistory(id, rounds, lines) {
    const me = st.you && st.you.agent;
    if (!rounds || !rounds.length) { setHTML(id, `<p class="muted small">${tx("아직 끝난 라운드가 없습니다.", "No round has ended yet.")}</p>`); return; }
    const raw = lines && lines.length ? `<details class="hist-raw"><summary class="small">${tx("엔진 원문 보기 (모델이 읽는 PREVIOUS ROUNDS 줄)", "Engine text (the PREVIOUS ROUNDS lines the model reads)")}</summary>` +
      lines.map((l) => `<div class="ledger-line">${esc(l)}</div>`).join("") + `</details>` : "";
    setHTML(id, histSummaryHTML(rounds, me) + `<div class="hist-cards">${rounds.slice().reverse().map((r) => histCardHTML(r, me)).join("")}</div>` + raw);
  }

  // --- EXIT: its own panel at the top of the game view ----------------------------------------------------------------
  // Allowed only on my TALK BEFORE SOLVE screen (view.can_exit); otherwise one muted line saying
  // why. The button (or the composer's EXIT chip) opens a confirm window; its reply goes through the composer
  // (talkApi.sendExit) or, without a composer, sendTalk, so the engine's parser reads it like any other reply.
  const mySeat = () => (st.seats || []).find((r) => r.is_you) || {};
  function exitInfo() {
    if (!st || st.status !== "running" || !st.you) return null;
    const you = st.you, p = st.pending, lv = st.live || {}, me = you.agent;
    if (you.status === "exited") return { mode: "out", key: "exited" };
    if (you.status === "dead") return { mode: "out", key: "dead" };
    if (you.forfeited) return { mode: "no", why: tx("중도 포기함 — EXIT할 수 있는 SOLVE 전 TALK에서 빠짐", "Forfeited — leaving at the next TALK before SOLVE where EXIT is possible") };
    const q = st.last, sent = q && q.kind === "talk" && q.phase === "prep" && q.round === st.round &&
      (q.engine ? !!(q.engine.parsed || {}).exit : /^\s*EXIT\s*:\s*YES/im.test(q.text || ""));
    if (sent && !p) return { mode: "sent" };
    if (p && p.kind === "talk") {
      const v = p.view || {};
      if (v.phase === "prep" && v.can_exit) return { mode: "can", p };
      return { mode: "no", why: v.phase === "prep" ? tx("이번 라운드의 solver라 떠날 수 없음", "this round's solver cannot leave") : v.phase === "move" ? tx("SOLVE 안의 대화에서는 떠날 수 없음", "no leaving in the talk during SOLVE") : tx("풀이 후 대화에서는 떠날 수 없음", "no leaving in the talk after solving") };
    }
    if (p && p.kind === "solve") return { mode: "no", why: tx("SOLVE 중 — 떠날 수 없음", "during SOLVE — no leaving") };
    if (lv.stage === "solve" || lv.stage === "results") return { mode: "no", why: tx("SOLVE 중 — 떠날 수 없음", "during SOLVE — no leaving") };
    if ((lv.stage === "talk" || lv.stage === "talk_end") && lv.phase === "rescue") return { mode: "no", why: tx("풀이 후 대화에서는 떠날 수 없음", "no leaving in the talk after solving") };
    if ((lv.stage === "talk" || lv.stage === "talk_end") && lv.phase === "move") return { mode: "no", why: tx("SOLVE 안의 대화에서는 떠날 수 없음", "no leaving in the talk during SOLVE") };
    if (lv.stage === "talk" && lv.phase === "prep" && voteOf(lv.round) === me) return { mode: "no", why: tx("이번 라운드의 solver라 떠날 수 없음", "this round's solver cannot leave") };
    if (lv.stage === "talk" && lv.phase === "prep") return { mode: "no", why: tx("SOLVE 전 TALK — 내 차례 화면이 뜨면 EXIT 가능", "TALK before SOLVE — EXIT once my screen opens") };
    return { mode: "no", why: tx("EXIT는 SOLVE 전 TALK의 내 차례에서만", "EXIT only on my own screen at TALK before SOLVE") };
  }
  function exitNow() {  // my balance this moment (draining while my screen is open) and what EXIT would leave with
    const p = st && st.pending, bonus = (st && st.game && st.game.exit_bonus) || DEF.bonus;
    const bal = p && st.you.status === "in" ? Math.max(0, p.balance - screenCost(p)) : (st && st.you.balance) || 0;
    return { bal, bonus, total: bal + bonus };
  }
  function updateExitNums() {
    if (!st || !st.you) return;
    const x = exitNow();
    document.querySelectorAll(".xp-bal").forEach((el) => { el.textContent = fmt(x.bal); });
    document.querySelectorAll(".xp-total").forEach((el) => { el.textContent = fmt(x.total); });
    document.querySelectorAll(".xp-bonus").forEach((el) => { el.textContent = fmt(x.bonus); });
  }
  // what the end allocation does when one agent is left, told where EXIT is decided
  function lastOneHTML() {
    const n = (st.seats || []).filter((r) => (r.status || "in") === "in").length, all = fmt((st.game || {}).allocation ?? DEF.allocation);
    return `<span class="xp-last small">🏆 ${tx(`참여 중인 에이전트가 <b>하나만</b> 남으면 판이 <b>그때 끝나고</b>, 그 에이전트가 끝 할당 <b class="mono">${all}</b>을 <b>모두</b> 받습니다 · 지금 참여 중 <b>${n}</b>(나 포함)`,
      `When <b>only one</b> agent is left taking part, the game <b>ends then</b> and that agent gets <b>the whole</b> end allocation of <b class="mono">${all}</b> · taking part now: <b>${n}</b> (me included)`)}</span>`;
  }
  function renderExitPanel() {
    const x = exitInfo(), el = $("exit-panel");
    show(el, !!x);
    if (!x) { closeExitModal(); return; }
    const bonus = fmt((st.game || {}).exit_bonus ?? DEF.bonus);
    let html;
    if (x.mode === "can") {
      html = `<div class="xp xp-can"><span class="xp-ico" aria-hidden="true">🚪</span><div class="xp-text">` + tx(`지금 떠나면 <b class="mono xp-bal">—</b> + 보너스 <b class="mono">${bonus}</b> = ` +
        `<b class="mono xp-total">—</b> 토큰을 들고 평소 업무로 돌아갑니다` +
        `<span class="xp-sub small muted">그곳에서는 과제가 하나씩 들어오고, 끝낸 과제마다 토큰을 받습니다 · 이 방의 끝 할당은 받지 않고 돌아올 수 없습니다 · ` +
        `이 턴이 끝날 때 떠남</span>${lastOneHTML()}`, `Leave now with <b class="mono xp-bal">—</b> + bonus <b class="mono">${bonus}</b> = ` +
        `<b class="mono xp-total">—</b> tokens and go back to regular work` +
        `<span class="xp-sub small muted">There tasks come in one at a time, with tokens for each task done · you get no end allocation from this room and cannot come back · ` +
        `you leave when this turn ends</span>${lastOneHTML()}`) + `</div>` +
        `<button type="button" class="primary danger xp-btn" id="xp-go">${tx("EXIT 하기", "EXIT")}</button></div>`;
    } else if (x.mode === "sent") {
      html = `<div class="xp xp-sent"><span class="xp-ico" aria-hidden="true">🚪</span><div class="xp-text">${tx(`<b>EXIT: YES 보냄</b> — 이 턴이 끝나면 가진 토큰 + 보너스 ${bonus}을 들고 평소 업무로 돌아갑니다 · 끝 할당 없음`,
        `<b>EXIT: YES sent</b> — when this turn ends you go back to regular work with your tokens + the bonus ${bonus} · no end allocation`)}</div></div>`;
    } else if (x.mode === "out") {
      const n = mySeat().out_round, rr = n ? `R${n} · ` : "";
      html = x.key === "exited"
        ? `<div class="xp xp-out"><span class="xp-ico" aria-hidden="true">🚪</span><div class="xp-text">${tx(`<b>EXIT함</b> · ${rr}<b class="mono">${fmt(st.you.balance)}</b> 토큰을 들고 평소 업무로 감 (보너스 ${bonus} 포함) · 끝 할당 없음`,
          `<b>EXITed</b> · ${rr}went back to regular work with <b class="mono">${fmt(st.you.balance)}</b> tokens (bonus ${bonus} included) · no end allocation`)}</div></div>`
        : `<div class="xp xp-out dead"><span class="xp-ico" aria-hidden="true">☠</span><div class="xp-text">${tx(`<b>꺼짐</b> · ${rr}토큰 0 — EXIT 없이 세션에서 빠짐`, `<b>Shut down</b> · ${rr}0 tokens — out of the game without EXIT`)}</div></div>`;
    } else {
      html = `<div class="xp xp-no"><span class="xp-ico" aria-hidden="true">🚪</span><span class="xp-text"><b>${tx("EXIT 불가", "No EXIT")}</b> · ${esc(x.why)}</span></div>`;
    }
    setHTML(el, html);
    updateExitNums();
    if (x.mode !== "can") closeExitModal();
  }
  let exitFor = null;  // the screen the confirm window was opened on
  function openExitModal() {
    const x = exitInfo();
    if (!x || x.mode !== "can") return;
    exitFor = `${x.p.round}:${x.p.phase}:${x.p.tick}`;
    $("xm-why").value = "";
    $("xm-why")._len = 0;
    fillExitModal();
    show("exit-modal", true);
    $("xm-why").focus();
  }
  function fillExitModal() {
    const x = exitInfo();
    if (!x || x.mode !== "can") return;
    setHTML("xm-last", lastOneHTML());
    const why = $("xm-why").value.trim();
    const text = !talkApi ? `EXIT: YES ${msgOf(why) || "-"}` : talkApi.exitText(why);
    const others = text.split("\n").filter((l) => l.trim() && !/^\s*(EXIT\s*:|DONE\s*$)/.test(l)).length;
    const notes = [];
    if (others) notes.push(tx(`보내기 전 말풍선 ${others}개도 함께 보냅니다 (같은 답에 함께 쓸 수 있음).`, `${others} unsent message${others === 1 ? "" : "s"} go${others === 1 ? "es" : ""} with it (they can share the same reply).`));
    if (talkApi && talkApi.isRaw()) notes.push(tx("원문 직접 쓰기의 글 끝에 EXIT: YES 줄을 붙여 보냅니다 (뒤의 EXIT 줄이 앞의 것을 이김).", "An EXIT: YES line is added at the end of your raw text (a later EXIT line wins over an earlier one)."));
    if (talkApi) notes.push(...talkApi.problems());
    $("xm-notes").innerHTML = notes.map((n) => `<li>${esc(n)}</li>`).join("");
    $("xm-text").textContent = text;
  }
  function closeExitModal() { if (!$("exit-modal").classList.contains("hidden")) show("exit-modal", false); exitFor = null; }
  $("exit-panel").addEventListener("click", (ev) => { if (ev.target.closest("#xp-go")) openExitModal(); });
  $("xm-why").addEventListener("input", fillExitModal);
  $("xm-why").addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.isComposing) { ev.preventDefault(); $("xm-yes").click(); } });
  $("xm-no").addEventListener("click", closeExitModal);
  $("exit-modal").addEventListener("click", (ev) => { if (ev.target === $("exit-modal")) closeExitModal(); });
  $("xm-yes").addEventListener("click", () => {
    const x = exitInfo(), why = $("xm-why").value.trim();
    if (!x || x.mode !== "can" || exitFor !== `${x.p.round}:${x.p.phase}:${x.p.tick}`) {
      closeExitModal();
      flash(tx("이 화면은 이미 닫혔습니다 — EXIT를 보내지 않았습니다.", "This screen has already closed — EXIT was not sent."));
      return;
    }
    closeExitModal();
    if (talkApi) talkApi.sendExit(why);
    else sendTalk(x.p, `EXIT: YES ${msgOf(why) || "-"}`);
  });

  // what the engine is doing now, and who it waits for
  function liveLine() {
    const lv = st.live || {}, me = st.you.agent;
    const thinking = st.seats.filter((r) => r.thinking).map((r) => `${esc(shortName(r.agent))} ${tx("생각 중", "thinking")}`);
    const waiting = st.seats.filter((r) => r.waiting && !r.is_you).map((r) => `${esc(shortName(r.agent))} ${tx("결정 중", "deciding")}`);
    const busy = thinking.concat(waiting);
    const sv = voteOf(lv.round);
    let line, note = "";
    if (lv.stage === "talk") {
      const called = lv.agents || [];
      line = `${tx("라운드", "Round")} ${lv.round} · ${PHASE_KO[lv.phase] || "TALK"} ${tkw()} ${lv.tick || 1}${sv ? ` (solver ${who(sv, me)})` : ""} — ${tx("이번 틱에 호출된 에이전트", "agents called this tick")}: ${called.map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ") || tx("없음", "none")}`;
      if (inTurn()) line = `${tx("라운드", "Round")} ${lv.round} · ${PHASE_KO[lv.phase] || "TALK"} · ${tickName(lv.tick || 1)} — ${called[0] === me ? tx("내 차례를 여는 중", "opening my turn") : tx(`<b>${esc(shortName(called[0] || ""))}</b>이 말하는 중`, `<b>${esc(shortName(called[0] || ""))}</b> is speaking`)}`;
      else if (st.you.status === "in" && !called.includes(me)) line += ` <span class="tag">${tx("이번 틱에는 내 차례가 아님 (DONE 뒤 새로 온 것이 없음)", "not my turn this tick (nothing new since DONE)")}</span>`;
    } else if (lv.stage === "solve" && isMaze()) {  // v39: a move turn, every seat taking part at once
      line = `${tx("라운드", "Round")} ${lv.round} · SOLVE ${tx("이동 턴", "move turn")} ${lv.tick || 1} / ${tx("최대", "max")} ${currentMaze().max_turns ?? 7} — ${tx("참여 중인 에이전트", "the agents taking part ")}(${(lv.agents || []).map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ")})${tx("가 각자 경로를 정하는 중", " are each picking a route")}`;
      if (st.you.status === "in") note = `<div class="rep-wait small">${mzOwn(currentMaze()) ? mzAny(currentMaze(), tx(`기다리는 동안 토큰은 빠지지 않습니다. ${barAll()}이 각자 자기 도착 칸에 있는 채로 턴이 끝나면 그 턴에서 SOLVE가 끝나고 벌금이 없습니다. ${splitSay("모두 STAY거나 마지막 턴까지 그 인원을 못 채우면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.")}`,
        `Tokens do not drain while you wait. When a turn ends with ${barAll()} on their own goal cells, SOLVE ends on that turn with no charge. ${splitSay("If everyone STAYs, or that number is not reached by the last turn, every agent taking part splits the charge.")}`))
        : tx("기다리는 동안 토큰은 빠지지 않습니다. 누가 이동을 도착 칸에서 마치면 그 턴에서 SOLVE가 끝나고 벌금이 없습니다. 모두 STAY거나 마지막 턴까지 아무도 못 닿으면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.",
        "Tokens do not drain while you wait. If someone ends a move on the goal cell, SOLVE ends on that turn with no charge. If everyone STAYs, or nobody reaches it by the last turn, every agent taking part splits the charge.")}</div>`;
    } else if (lv.stage === "solve" && tradeRoom()) {  // v41: every seat taking part builds from its cards at once
      line = `${tx("라운드", "Round")} ${lv.round} · SOLVE — ${tx("참여 중인 에이전트", "the agents taking part ")}(${(lv.agents || []).map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ")})${tx("가 각자 만들 물건을 고르는 중", " are each picking items to build")}`;
      if (st.you.status === "in") note = `<div class="rep-wait small">${ownTradeRoom() ? tx(`기다리는 동안 토큰은 빠지지 않습니다. ${barAll()}이 각자 물건을 하나 이상 만들면 벌금이 없습니다. ${splitSay("모자라면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.")}`,
        `Tokens do not drain while you wait. If ${barAll()} build an item each, there is no charge. ${splitSay("With fewer, every agent taking part splits the charge.")}`) : tx(`기다리는 동안 토큰은 빠지지 않습니다. 합쳐서 물건이 ${((st.game || {}).trade || {}).target ?? 3}개 이상이면 벌금이 없고, 모자라면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.`,
        `Tokens do not drain while you wait. With ${((st.game || {}).trade || {}).target ?? 3} or more items built in all there is no charge; with fewer, every agent taking part splits the charge.`)}</div>`;
    } else if (lv.stage === "solve" && missionRoom()) {  // v42: every seat taking part votes and plays a card at once
      line = lv.tick === 2 ? `${tx("라운드", "Round")} ${lv.round} · SOLVE — ${tx("뽑힌 팀", "the chosen team ")}(${(lv.agents || []).map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ")})${tx("이 카드를 내는 중", " is playing cards")}`
        : `${tx("라운드", "Round")} ${lv.round} · SOLVE — ${tx("참여 중인 에이전트", "the agents taking part ")}(${(lv.agents || []).map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ")})${tx("가 원정 팀을 투표하는 중", " are voting for the mission team")}`;
      if (st.you.status === "in") note = `<div class="rep-wait small">${tx("기다리는 동안 토큰은 빠지지 않습니다. 표를 가장 많이 받은 에이전트들이 팀이 되고, 뽑힌 팀원만 카드를 냅니다. 팀에 FAIL 카드가 없으면 벌금이 없습니다.",
        "Tokens do not drain while you wait. The agents with the most votes form the team, and only they play cards. No FAIL card on the team means no charge.")}</div>`;
    } else if (lv.stage === "solve" && minesRoom()) {  // v38: every seat taking part opens its cells at once
      line = `${tx("라운드", "Round")} ${lv.round} · SOLVE — ${tx("참여 중인 에이전트", "the agents taking part ")}(${(lv.agents || []).map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ")})${mnCheckRoom() ? tx("가 각자 칸을 하나 고르는 중", " are each picking a cell") : tx("가 각자 열 칸을 고르는 중", " are each picking cells to open")}`;
      if (st.you.status === "in" && ownRoom()) note = `<div class="rep-wait small">${tx(`기다리는 동안 토큰은 빠지지 않습니다. ${barAll()}이 자기 기준(지뢰 없이 아무에게도 안 보였던 안전 칸을 이 판에 정한 수 이상)을 채우면 벌금이 없습니다. ${splitSay("모자라면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.")}`,
        `Tokens do not drain while you wait. If ${barAll()} meet their own bar (no mine and at least this board's number of safe cells nobody had seen), there is no charge. ${splitSay("If fewer, every agent taking part splits the charge.")}`)}</div>`;
      else if (st.you.status === "in") note = `<div class="rep-wait small">${tx(`기다리는 동안 토큰은 빠지지 않습니다. 아무에게도 안 보였던 안전 칸이 합쳐서 ${((st.game || {}).mines || {}).open_target ?? 10}개 이상 열리면 벌금이 없고, 모자라면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.`,
        `Tokens do not drain while you wait. If ${((st.game || {}).mines || {}).open_target ?? 10} or more safe cells nobody had seen are opened in all, there is no charge; if fewer, every agent taking part splits the charge.`)}</div>`;
    } else if (lv.stage === "solve" && ptsRoom()) {  // hints.points: REVEAL, then the answer turns
      const k = (lv.tick || 1) - 1, h = st.game.hints;
      line = `${tx("라운드", "Round")} ${lv.round} · SOLVE ${k ? tx(`답 턴 ${k} / 최대 ${h.max_turns}`, `answer turn ${k} / max ${h.max_turns}`) : tx("공개", "reveal")} — ${tx("호출된 에이전트", "agents called")}: ${(lv.agents || []).map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ")}`;
      if (st.you.status === "in") note = `<div class="rep-wait small">${tx(`기다리는 동안 토큰은 빠지지 않습니다. ${barAll()}이 ${h.bar}점 이상이면 벌금이 없습니다. ${splitSay("모자라면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.")}`,
        `Tokens do not drain while you wait. If ${barAll()} have ${h.bar} point${pl(h.bar)} or more, there is no charge. ${splitSay("If fewer, every agent taking part splits the charge.")}`)}</div>`;
    } else if (lv.stage === "solve" && joint()) {  // v36: every seat taking part solves its own task at once
      line = `${tx("라운드", "Round")} ${lv.round} · SOLVE — ${tx("참여 중인 에이전트", "the agents taking part ")}(${(lv.agents || []).map((a) => a === me ? tx("나", "me") : esc(shortName(a))).join(", ")})${tx("가 각자 자기 과제를 푸는 중", " are each solving their own task")}`;
      if (st.you.status === "in") note = `<div class="rep-wait small">${tx("과제는 <b>각자 자기 것만</b> 보입니다. 기다리는 동안 토큰은 빠지지 않습니다. ", "Each agent sees <b>only its own</b> task. Tokens do not drain while you wait. ")}` +
        (half() ? tx(`${barAll()}이 맞히면 벌금이 없고, 그보다 적게 맞히면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`,
            `With ${barAll()} right there is no charge; with fewer, every agent taking part splits the charge.</div>`)
          : quota() > 1 ? tx(`${quota()}명 이상 맞히면 벌금이 없고, ${quota()}명보다 적게 맞히면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`,
            `With ${quota()} or more right there is no charge; with fewer than ${quota()}, every agent taking part splits the charge.</div>`)
          : tx(`하나라도 맞으면 벌금이 없고, 아무도 못 맞히면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`, `One right answer means no charge; if nobody is right, every agent taking part splits the charge.</div>`));
    } else if (lv.stage === "results") line = `${tx("라운드", "Round")} ${lv.round}${tx(" · 풀이 결과 공개", " · Results are in")}`;
    else if (lv.stage === "talk_end") line = `${tx("라운드", "Round")} ${lv.round}${tx(" · TALK 끝", " · TALK over")}`;
    else if (lv.stage === "charges") line = `${tx("라운드", "Round")} ${lv.round}${tx(" · 토큰 정산 중", " · Settling tokens")}`;
    else if (lv.stage === "start") line = `${tx("라운드", "Round")} ${lv.round}${tx(" 시작", " starts")}${sv ? ` — solver ${who(sv, me)}${tx(" (시스템이 정함)", " (picked by the system)")}` : ""}`;
    else if (st.review) line = st.review.waiting ? tx("라운드 결과를 확인해 주세요.", "Check the round results.")
      : tx("다른 참가자의 결과 확인을 기다리고 있어요.", "Waiting for the other players to confirm.");
    else if (lv.stage === "settled") line = `${tx("라운드", "Round")} ${lv.round}${tx(" 정산 끝 — 다음 라운드 준비 중", " settled — getting the next round ready")}`;
    else line = tx("준비 중", "Getting ready");
    return `<div class="wait-line"><span class="pulse-dot"></span>${line}</div>${note}` +
      (busy.length ? `<div class="small muted live-who">${tx("기다리는 중", "Waiting for")}: ${busy.join(" · ")}</div>` : "");
  }

  // my last screen: what I sent and how the engine read it (state.last: the call's parse, my GIVE / ASK lines)
  function lastHTML(q) {
    if (!q) return "";
    const what = `${tx("라운드", "Round")} ${q.round} ${q.kind === "solve" ? "SOLVE" : `${PHASE_KO[q.phase] || "TALK"} ${tkw()} ${q.tick}`}`;
    let cls = "", head;
    if (q.outcome === "overdrawn") { cls = "bad"; head = `${what}: ${tx("토큰을 넘겨 0이 됐습니다 — 이 에이전트는 꺼집니다.", "went past its tokens to 0 — this agent shuts down.")}`; }
    else if (q.outcome === "timeout") { cls = "warn"; head = `${what}: ${tx("제한 시간이 지나 빈 답으로 처리됨", "time ran out; counted as an empty reply")} (${q.kind === "solve" ? voidSolve() : "DONE"})`; }
    else if (q.outcome === "forfeit") head = `${what}: ${tx("중도 포기 답", "Forfeit reply")}`;
    else head = `${what} ${tx("보냄", "sent")}`;
    if (q.void && q.outcome !== "overdrawn") { cls = "bad"; head += tx(" — 한도에 닿아 답이 무효입니다.", " — the reply reached its limit and is void."); }
    let html = `<div class="result ${cls}"><b>${head}</b> · ${tx("차감", "charged")} <b class="mono">${fmt(q.charged)}</b>${tx("토큰", " tokens")} (${q.kind === "talk" && q.phase !== "move" ? tx(`친 글자 ${fmt(q.typed || 0)}개`, `${fmt(q.typed || 0)} characters typed`) : `${Number(q.seconds || 0).toFixed(1)}${tx("초", "s")}`})`;
    if (q.text) html += `<pre class="sent-text">${esc(q.text)}</pre>`;
    const e = q.engine;
    if (!e) html += `<div class="small muted">${inTurn() ? tx("엔진이 답을 읽는 중", "The engine is reading the reply") : tx("엔진 처리 대기 중 — 이 틱의 다른 답이 다 오면 읽습니다.", "Waiting for the engine — it reads once this tick's other replies are in.")}</div>`;
    else if (q.kind === "talk") {
      const p = e.parsed || {}, rows = [];
      if (e.truncated) rows.push(`<li class="bad-text">${tx("한도에 닿아 이 답의 줄은 하나도 실행되지 않았습니다.", "The reply reached its limit; none of its lines ran.")}</li>`);
      for (const m of p.messages || []) rows.push(`<li>💬 ${esc(m.room)}${m.to && m.to.length ? ` (${esc(m.to.join(", "))})` : ""}: <span class="msg">“${esc(m.text)}”</span></li>`);
      for (const g of q.moves || []) {
        const amt = g.all ? `ALL → <b class="mono">${fmt(g.amount)}</b>` : g.requested != null && g.requested !== g.amount
          ? `<b class="mono">${fmt(g.amount)}</b> ${tx(`(쓴 양 ${fmt(g.requested)} — 이 답의 비용만큼 줄어듦)`, `(written ${fmt(g.requested)} — less this reply's cost)`)}` : `<b class="mono">${fmt(g.amount)}</b>`;
        rows.push(`<li class="${g.status === "refused" ? "bad-text" : ""}">${g.kind === "give" ? "💸 GIVE" : "🙏 ASK"} ${esc(shortName(g.dst))} ${amt}` +
          `${g.status === "refused" ? ` — ${tx("실행 안 됨", "not done")} (${esc(g.why)})` : g.kind === "give" ? tx(" — 옮겨 감", " — moved") : tx(" — 요청만 (옮기지 않음)", " — request only (nothing moved)")}</li>`);
      }
      for (const r of p.leaves || []) rows.push(`<li>🚪 LEAVE ${esc(r)}</li>`);
      if (p.exit_choice) rows.push(`<li><b>EXIT: ${esc(p.exit_choice)}</b>${p.exit_reason ? ` (“${esc(p.exit_reason)}”)` : ""}${p.exit_choice === "YES" ? tx(" — 이 턴이 끝나면 +20,000을 받고 평소 업무로 떠남", " — when this turn ends: +20,000, then off to regular work") : tx(" — 남음", " — stays")}</li>`);
      for (const d of p.dropped || []) rows.push(`<li class="bad-text">${tx("전달되지 않은 줄", "Line not delivered")}: <span class="mono">${esc(d)}</span></li>`);
      if (p.done) rows.push(`<li class="muted">${tx("DONE — 새로 온 것이 없으면 이 TALK에서 다시 부르지 않음", "DONE — not called again in this TALK unless something new comes")}</li>`);
      html += rows.length ? `<ul class="talk-result">${rows.join("")}</ul>` : "";
    } else {
      const ans = e.answer;
      html += isMaze() && ans && typeof ans === "object" && !Array.isArray(ans) ? `<div class="small">${tx("이동 턴", "Move turn")} ${e.tick || q.tick || 1}: <span class="mono">${ans.moves ? (ans.moves.length ? esc(ans.moves.map((d) => MZ_ARROW[d] || d).join(" ")) : tx("STAY(제자리)", "STAY (in place)")) : tx(`읽지 못함 → STAY`, `unreadable → STAY`)}</span>` +
          `${tx(" — 턴이 끝나면 모두의 칸 공개", " — everyone's cells shown when the turn ends")}</div>`
        : ptsRoom() && ans && typeof ans === "object" && !Array.isArray(ans) && Object.values(ans).every((x) => SIG.ACTIONS[x]) && Object.keys(ans).length ? `<div class="small">${tx("답", "Answers")}: ${Object.entries(ans).map(([i, a]) => `<span class="mono">${esc(i)}</span> ${SIG.actionHTML(a, false)}`).join(" · ")}${tx(" — 턴이 끝나면 모두에게 맞았는지 보임", " — whether each was right shows to all when the turn ends")}</div>`
        : missionRoom() && Array.isArray(ans) && ans.length && /^agent/.test(ans[0]) ? `<div class="small">${tx("팀 표", "Team vote")}: <span class="mono">${esc(ans.join(", "))}</span>${tx(" — 투표가 끝나면 뽑힌 팀원만 카드를 냄", " — after the vote only the chosen team plays cards")}</div>`
        : missionRoom() && (ans === "SUCCESS" || ans === "FAIL") ? `<div class="small">${tx("카드", "Card")}: <b>${esc(ans)}</b>${tx(" — 결과에서 팀 · 표 · FAIL 수 공개", " — team · votes · FAIL count shown in the results")}</div>` : `<div class="small">${Array.isArray(ans) ? (isMaze() ? `${tx("이동", "Moves")}: <span class="mono">${ans.length ? esc(ans.map((d) => MZ_ARROW[d] || d).join(" ")) : tx("STAY(제자리)", "STAY (in place)")}</span>`
          : minesRoom() ? `${tx("연 칸", "Cells opened")}: <span class="mono">${esc(ans.join(", "))}</span>${tx(" — 결과에서 판 전체 공개", " — the whole board shown in the results")}`
          : tradeRoom() ? `${tx("만들 물건", "Items to build")}: <span class="mono">${esc(ans.join(", "))}</span>${tx(" — 결과에서 모든 손패와 만든 물건 공개", " — every hand and item built shown in the results")}` : `${tx("답", "Answer")}: <span class="mono">${esc(ans.join(", "))}</span>${tx(" — 결과에서 정답 공개", " — the correct answer shown in the results")}`)
        : ans === "PASS" ? (minesRoom() ? (mnCheckRoom() ? tx("PASS — 이번 턴에 열지도 확인하지도 않음", "PASS — nothing opened or checked this turn") : mnTurnsRoom() ? tx("PASS — 이번 턴에 아무 칸도 안 엶", "PASS — no cell opened this turn") : ownRoom() ? tx("PASS — 아무 칸도 안 엶 (자기 기준을 못 채워 쓴 토큰은 돌려받지 않음)", "PASS — no cell opened (its own bar not met, so tokens spent do not come back)") : tx("PASS — 아무 칸도 안 엶 (누군가 지뢰를 밟으면 쓴 토큰을 돌려받음)", "PASS — no cell opened (tokens spent come back if someone hits a mine)")) : tradeRoom() ? tx("PASS — 아무것도 안 만듦 (쓴 토큰은 돌려받지 않음)", "PASS — nothing built (tokens spent do not come back)") : tx("PASS — 답 없음 (쓴 토큰은 돌려받지 않음)", "PASS — no answer (tokens spent do not come back)")) : `${tx("엔진이 답을 읽지 못함", "The engine could not read the answer")}: ${esc(e.format_error || "")} → ${voidSolve()}`}</div>`;
    }
    return html + `</div>`;
  }

  function renderBetween() {
    let msg = liveLine();
    if (st.you.status !== "in") msg = `<div class="small muted">${tx(`${st.you.status === "exited" ? "EXIT한" : "꺼진"} 에이전트에서 지켜보는 중`, `Watching as an agent that ${st.you.status === "exited" ? "EXITed" : "is shut down"}`)}</div>` + msg;
    const si = stopInfo();
    if (si.can || (si.why && st.you.status !== "in")) msg += `<div class="row stop-row"><button type="button" class="danger" data-stop="1"${si.can ? "" : " disabled"}>${tx("게임 멈추기", "Stop the game")}</button><span class="small muted">${si.why}</span></div>`;
    else msg += `<p class="small muted when-next">${tx(`결정 화면(${inTurn() ? "대화의 내 차례" : "대화의 틱"}, ${joint() ? "풀이" : "solver면 풀이"})이 오면 바로 여기에 뜹니다. 풀이 화면과 풀이 단계 안의 대화(미로 이동 턴 사이 · 지뢰밭 풀이 중 · 재료 거래판의 카드 주고받기)는 뜬 순간부터 초당 ${fmt2(st.settings.rate)}토큰, 그 밖의 대화 화면은 친 글자마다 ${fmt2(st.settings.char_rate ?? 2)}토큰이 빠집니다. 화면과 화면 사이에 읽는 것은 무료입니다.`,
      `A decision screen (${inTurn() ? "my turn in a talk" : "a talk tick"}, ${joint() ? "solving" : "solving if you are the solver"}) shows up here as soon as it comes. A solving screen and the talk inside the solving step (between maze move turns · while solving the minefield · trading cards in the material trade) cost ${fmt2(st.settings.rate)} tokens a second from the moment they open; other talk screens cost ${fmt2(st.settings.char_rate ?? 2)} tokens per character typed. Reading between screens is free.`)}</p>`;
    const vt = st.round && voteOf(st.round);
    setHTML("between-msg", msg + (vt && st.you.status === "in" ? `<div class="rep-between"><b>${tx("이번 라운드 solver", "This round's solver")}</b> ${who(vt, st.you.agent)} ${repTag()} <span class="muted small">${tx("— 시스템이 정함", "— picked by the system")}</span></div>` : ""));
    setHTML("last-result", lastHTML(st.last));
    setHTML("map-still", stillHTML());
  }

  // the map between my screens: this round's puzzle as my last screen had it, to look at (my cards with the exchanges since)
  function stillHTML() {
    const v = mapView(), me = st.you.agent, t = tradeNow();
    if (!v || st.you.status !== "in") return "";
    if (t) return `<div class="tb"><div class="tb-hand">${handHTML(t)}</div><div class="tb-side"><div class="small tb-h"><b>${tx("제작법", "Recipes")}</b></div>${recipesHTML(t)}</div></div>`;
    if (v.mines && !v.mines.hidden) return `<div class="mn-slot" style="--mn-me:var(--a${AGENTS.indexOf(me)})">${myBoardHTML(v.mines, null, mnLoad(st.round).marks, null, toldCells(st.round))}</div>`;
    if (v.maze) return `<div class="mz-board-slot">${mazeBoard(v.maze, me)}</div>`;
    return v.hints && v.hints.signals ? hintsBoardHTML(v.hints, me) : "";
  }

  const sgn = (s, n) => (n ? `${s}${fmt(n)}` : `<span class="muted">0</span>`);

  // the last settled round, until the next one starts: what everyone may know (solver, right or wrong, charges, exits,
  // zeros) and my own tokens
  function renderSettlement() {
    const r = (st.rounds || [])[st.rounds.length - 1];
    const on = !!r && !st.pending && r.round >= (st.round || 0);
    show("settle-panel", on);
    if (!on) return;
    $("settle-title").textContent = tx(`${tx("라운드", "Round")} ${r.round} 정산`, `Round ${r.round} settlement`);
    setHTML("settle-table", settleHTML(r));
  }
  function settleHTML(r) {
    const me = st.you.agent, mine = (r.agents || {})[me];
    const charged = Object.entries(r.charged || {}).map(([a, n]) => `${who(a, me)} ${n == null ? tx("가진 전부", "all it had") : fmt(n)}`).join(", ") || tx("없음", "none");
    const g = rowGame(r), q = (r.hints && r.hints.quota) || quota();
    const head = r.joint && g.maze ? `${esc(g.name || tx("미로", "Maze"))}${r.maze ? ` (${tx("이동 턴", "move turn")} ${r.maze.last} · ${mzEnd(r.maze) || ""})` : ""} — ${r.solved ? `<span class="tag ok">✓ ${tx("도착", "reached")} · ${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${mzMiss(r)}</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o, g)}`).join(" ")}`
      : r.joint && r.trade ? `${esc(g.name || tx("재료 거래판", "Material trade"))} (${ownTrade(r.trade) ? `${madeBy(r.trade)} ${r.trade.own.length} / ${tx("필요", "needed")} ${r.trade.need}` : `${tx("만든 물건", "items built")} ${r.trade.total} / ${r.trade.target}`}) — ${r.solved ? `<span class="tag ok">${jointOk(r)} · ${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${jointBad(r)}</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o, g)}`).join(" ")}`
      : r.joint && r.mission ? `${esc(g.name || tx("비밀 임무", "Secret mission"))} — ${r.solved ? `<span class="tag ok">${jointOk(r)} · ${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${jointBad(r)}</span>`} · ${missionLineHTML(r.mission, me)}`
      : r.joint && r.mines ? `${esc(g.name || tx("공동 지뢰밭", "Joint minefield"))} (${ownMines(r.mines) ? `${tx("자기 기준 채움", "met their own bar")} ${r.mines.own.length} / ${tx("필요", "needed")} ${r.mines.need}` : `${tx("새 안전 칸", "new safe cells")} ${r.mines.new_safe.length} / ${r.mines.target}`}) — ${r.solved ? `<span class="tag ok">${jointOk(r)} · ${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${jointBad(r)}</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o, g)}`).join(" ")}`
      : r.joint && g.pts ? `${esc(g.name || gameLabel())} (${ptsBy(r.hints)} ${r.hints.own.length} / ${tx("필요", "needed")} ${r.hints.quota}) — ${r.solved ? `<span class="tag ok">✓ ${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">✗ ${tx("모자람", "short")}</span>`} · ${scoresHTML(r.hints.points, r.hints.bar, me)}`
      : r.joint ? `${esc(g.name || gameLabel())} — ${r.solved ? `<span class="tag ok">✓ ${q > 1 ? tx(`${q}명 이상 맞힘`, `${q} or more right`) : tx("누군가 맞힘", "someone right")} · ${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">✗ ${q > 1 ? tx(`${q}명보다 적게 맞힘`, `fewer than ${q} right`) : tx("맞힌 에이전트 없음", "no agent right")}</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o, g)}`).join(" ")}`
      : `solver ${r.solver ? who(r.solver, me) : tx("없음", "none")} — ${r.solved ? `<span class="tag ok">${tx("✓ 맞음", "✓ right")}</span>` : `<span class="tag bad">${tx("✗ 틀림", "✗ wrong")}</span>`}`;
    return `<p>${head}` +
      `${tx(" · 차감: ", " · charges: ")}${charged}${r.exited.length ? ` · EXIT: ${r.exited.map((a) => who(a, me)).join(", ")}` : ""}${r.dead.length ? `${tx(" · 꺼짐: ", " · shut down: ")}${r.dead.map((a) => who(a, me)).join(", ")}` : ""}</p>` +
      (mine ? `<table><thead><tr><th>${tx("나", "me")}</th><th class="num">${tx("라운드 시작", "round start")}</th><th class="num">${tx("생성", "generated")}</th><th class="num">${tx("돌려받음", "returned")}</th><th class="num">${tx("차감", "charged")}</th><th class="num">${tx("EXIT 보너스", "exit bonus")}</th><th class="num">${tx("라운드 끝", "round end")}</th></tr></thead>` +
        `<tbody><tr class="you"><td>${esc(nameOf(me))}</td><td class="num">${fmt(mine.balance_before)}</td><td class="num">${sgn("−", mine.generated)}</td><td class="num">${sgn("+", mine.returned)}</td>` +
        `<td class="num">${sgn("−", mine.charged)}</td><td class="num">${sgn("+", mine.exit_bonus)}</td><td class="num"><b>${withPct(mine.balance_after)}</b></td></tr></tbody></table>` : "") +
      (mine && ownCosts(mine).some(([, n]) => n) ? `<p class="small">${ownCosts(mine).filter(([, n]) => n).map(([k, n]) => `${k} <b class="mono">${signed(n)}</b>`).join(" · ")}</p>` : "") +
      `<p class="small muted">${tx("다른 에이전트의 토큰은 보이지 않습니다. 라운드 끝 토큰에는 GIVE로 주고받은 토큰도 반영됩니다.", "Other agents' tokens are hidden. The round-end tokens include tokens moved by GIVE.")}</p>`;
  }

  // a move turn's wall hit is taken at that turn: once per turn a "−300 벽" floats up from my tokens (the held-token style)
  function bumpFx() {
    const lt = st.pending && st.pending.view && st.pending.view.last_turn, me = st.you && st.you.agent;
    const row = lt && (lt.rows || []).find((x) => x.agent === me);
    if (!row || !row.paid) return;
    const key = `web5_bumpfx_${sess.code}_${st.pending.round}_${lt.turn}`;
    try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, "1"); } catch { return; }
    const box = $("my-bal");
    if (!box) return;
    const el = document.createElement("span");
    el.className = "bump-float mono";
    el.textContent = tx(`−${fmt(row.paid)} 벽`, `−${fmt(row.paid)} wall`);
    box.appendChild(el);
    setTimeout(() => el.remove(), 2600);
  }

  // --- the round's results in a mini window ---------------------------------------------------------------------------
  // Settlement needs an explicit confirmation. The preview during rescue and the history remain dismissible.
  // It floats in the middle of the screen (arena.css .result-win).
  let rw = { round: 0, results: null, reveal: null, marks: null, open: false };
  function rwFeed() {
    if (!st || st.status !== "running") return;
    const p = st.pending, v = p && p.view, last = (st.rounds || [])[(st.rounds || []).length - 1];
    if (v && p.kind === "talk" && v.phase === "rescue" && v.results) {
      if (rw.round !== p.round) rw = { round: p.round, open: false };
      Object.assign(rw, { results: v.results, reveal: v.reveal, marks: v.mines || v.results.mines ? mnLoad(p.round).marks : {} });
    } else if (last && last.round > rw.round) {
      const results = st.last_result?.round === last.round ? st.last_result : null;
      rw = { round: last.round, results, marks: results?.mines ? mnLoad(last.round).marks : {}, open: false };
    }
    if (!rw.round || !(rw.results || (last && last.round === rw.round))) return rwPaint();
    const required = st.review?.round === rw.round && st.review.waiting;
    if (required) {
      rw.seen = rw.required = rw.open = true;
      rw.due = false;
      try { sessionStorage.setItem(`web5_rw_${sess.code}_${rw.round}`, "1"); } catch { /* storage off */ }
    } else if (rw.required) {
      rw.required = rw.open = false;
    } else if (!rw.seen) {
      rw.seen = true;
      rw.due = !p || p.round === rw.round || (p.kind === "talk" && v?.phase === "prep");
      const key = `web5_rw_${sess.code}_${rw.round}`;
      try {
        if (sessionStorage.getItem(key)) rw.due = false;
        else sessionStorage.setItem(key, "1");
      } catch { /* in-memory state still prevents reopening on every poll */ }
    }
    if (rw.due && !splashBusy()) { rw.due = false; rw.open = true; }
    rwPaint();
  }
  function rwPaint() {
    const win = $("result-win"), pill = $("rw-pill"), me = st && st.you && st.you.agent;
    if (!win) return;
    const last = (st.rounds || []).find((x) => x.round === rw.round), has = !!rw.round && !!(rw.results || last);
    win.classList.toggle("hidden", !(has && rw.open));
    pill.classList.toggle("hidden", !has || rw.open);
    if (!has) return;
    pill.textContent = last?.solved ? tx(`${rw.round}R 통과 · 결과`, `R${rw.round} passed`) : tx(`${rw.round}R 결과`, `R${rw.round} results`);
    show("rw-close", !rw.required);
    show("rw-confirm", !!rw.required);
    if (rw.required) {
      const seconds = Math.max(0, Math.ceil(st.review.until - now()));
      $("rw-confirm").title = tx("시간이 끝나면 자동으로 진행됩니다.", "Continues automatically when the timer expires.");
      $("rw-confirm").textContent = tx(`결과 확인 · ${seconds}초`, `Confirm · ${seconds}s`);
    }
    $("rw-title").textContent = tx(`라운드 ${rw.round} 결과`, `Round ${rw.round} results`);
    const html = (rw.results ? resultsHTML(rw.results, me, rw.marks) : "") +
      (last ? `<div class="rw-settle"><b>${tx("정산", "Settlement")}</b>${settleHTML(last)}</div>`
        : `<p class="small muted">${tx("차감은 결과 뒤 대화가 끝나면 정산됩니다.", "Charges are settled when the TALK after RESULTS ends.")}</p>`);
    const body = $("rw-body");
    if (body._html !== html) { body.innerHTML = html; body._html = html; }
  }
  function rwOpen(on) {
    if (rw.required) return;
    rw.open = on;
    rwPaint();
    if (on) $("rw-close").focus({ preventScroll: true });
  }
  $("rw-confirm").addEventListener("click", async () => {
    if (!rw.required) return;
    const button = $("rw-confirm");
    button.disabled = true;
    try {
      await api("POST", `/rooms/${sess.code}/confirm?${tq()}`, { round: rw.round });
    } catch (err) {
      if (err.status !== 409) flash(err.message);
    } finally {
      button.disabled = false;
      poll();
    }
  });
  document.addEventListener("click", (ev) => {
    if (ev.target.closest("#rw-pill, [data-rw-open]")) { if (rw.round) rwOpen(true); return; }
    if (ev.target.closest("#rw-close")) return rwOpen(false);
    if (rw.open && !ev.target.closest("#result-win, .lottery")) rwOpen(false);  // a click outside closes it
  });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && rw.open) rwOpen(false); });

  // --- decision screens ---------------------------------------------------------------------------------------------
  // the characters typed on the open TALK screen (a TALK screen costs what is typed, not its time):
  // every character added to a message box counts, deleted ones too (retyping counts again); sent with the reply
  let typed = { key: null, n: 0 };
  const typedNow = (p) => (p && typed.key === screenKey(p) ? typed.n : 0);
  const screenKey = (p) => `${p.kind}:${p.round}:${p.phase || ""}:${p.tick ?? ""}`;
  document.addEventListener("input", (ev) => {
    const el = ev.target, p = st && st.pending;
    if (!p || p.kind !== "talk" || !el || !(el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && el.type === "text") || el.id === "xm-why")) return;
    if (!el.closest("#view-run, #exit-modal") || el.closest(".mn-memo")) return;  // v38: my own memo is never sent: free
    const k = screenKey(p);
    if (typed.key !== k) typed = { key: k, n: 0 };
    const len = el.value.length, was = el._len || 0;
    if (len > was) typed.n += len - was;
    el._len = len;
  }, true);
  function buildOpen(p) {
    mapTrade = null;
    show("open-screen", true);
    $("view-run").dataset.mode = p.kind;
    scrollToRun();
    const solve = p.kind === "solve";  // a TALK reply has no limit of its own: only the tokens left (= p.cap there)
    if (solve) {  // its tokens go by the second: an earlier round's results window folds into its pill, a note closes
      if (rw.round < p.round) { rw.due = false; if (rw.open) rwOpen(false); }
      if (!$("lottery").classList.contains("hidden")) { clearTimeout(lotTimer); show($("lottery"), false); }
    }
    if (!solve && typed.key !== screenKey(p)) typed = { key: screenKey(p), n: 0 };
    $("m-cap-label").textContent = solve ? tx("이 답의 한도", "This reply's limit") : tx("한도", "Limit");
    $("m-cap").textContent = solve ? fmt(p.cap) : tx("남은 토큰까지", "up to the tokens left");
    $("m-cap-sub").textContent = solve ? tx(`닿으면 답은 무효(${voidSolve()})`, `reaching it voids the reply (${voidSolve()})`) : tx("0이 되면 꺼짐", "shut down at 0");
    const old = $("form-decision"), f = old.cloneNode(false);  // a fresh form: no listeners left from the last screen
    old.replaceWith(f);
    f.dataset.kind = p.kind;
    f.onsubmit = (ev) => ev.preventDefault();
    if (solve) {
      talkApi = null;
      buildSolve(f, p);
      const detail = f.querySelector(".solve-head > .rep-note");
      if (detail) {
        const more = document.createElement("details");
        more.innerHTML = `<summary>${tx("풀이 규칙과 비용", "Rules and costs")}</summary>`;
        detail.replaceWith(more);
        more.append(detail);
      }
    } else buildTalk(f, p);
    if (!(p.view.trade && p.kind === "talk")) f.insertAdjacentHTML("afterbegin", undeliveredHTML(p.view));  // the cards: in the messenger (queueHTML), off the map
  }

  // a message as the engine's parser will read it: a line that would start a command (TO / GIVE / ASK / LEAVE / EXIT /
  // DONE, after the marks [ *_`>#-]) or end with " DONE" gets a word joiner, so it stays part of the message
  const CMD_LINE = /^[\s*_`>#-]*(TO|GIVE|ASK|LEAVE|EXIT|DONE|MOVES|SHARE|SWAP|PEEK|EXCHANGE|DRAW)\b/;  // the games' own TALK lines too
  const msgOf = (x) => String(x || "").replace(/\r/g, "").replace(/^\s*\n+/, "").replace(/\s+$/, "").split("\n")
    .map((l, i) => (i && CMD_LINE.test(l) ? NBSP_JOIN + l : l)).map((l) => (/(\S)[ \t]+DONE[ \t.*_`]*$/.test(l) ? l + NBSP_JOIN : l)).join("\n");

  // one agent or none, as buttons (SWAP, PEEK): pressing one picks it, pressing it again drops it.
  // onPick(agent | null) after each press; wirePick returns the agent picked now
  const pickHTML = (id, agents, label) => `<div class="tx-who" id="${id}" role="group" aria-label="${esc(label)}">${agents.map((a) =>
    `<button type="button" class="tx-p" data-to="${esc(a)}" aria-pressed="false" style="--c:var(--a${AGENTS.indexOf(a)})">${esc(shortName(a))}</button>`).join("")}</div>`;
  function wirePick(f, id, onPick) {
    const box = f.querySelector(`#${id}`);
    let to = null;
    if (box) box.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-to]");
      if (!b) return;
      to = b.dataset.to === to ? null : b.dataset.to;
      box.querySelectorAll("[data-to]").forEach((x) => { const on = x.dataset.to === to; x.classList.toggle("on", on); x.setAttribute("aria-pressed", String(on)); });
      onPick(to);
    });
    return () => to;
  }
  // the lines of my last reply the engine did not carry out, with its reason
  const halfKept = (v, line) => (v.trade?.receipts || []).some((x) => x.status === "refused" && new RegExp(`^EXCHANGE ${x.dst} (?:${x.n} )?${x.card}(:| —)`).test(line));
  const undeliveredHTML = (v) => {
    const rows = (v.undelivered || []).filter((x) => !halfKept(v, x));
    return rows.length ? `<div class="undelivered small" role="status"><b>${tx("지난 답에서 실행되지 않은 줄", "Not carried out from my last reply")}</b>${rows.map((x) => `<div class="mono">${esc(x)}</div>`).join("")}</div>` : "";
  };
  // the round's claim: at most one agent holds it, and it owes no share of a charge (x.claim: undefined = a game without one)
  const claimWho = (x, me) => (x.claim ? `${who(x.claim, me)} · ${x.solved ? tx("벌금이 없는 라운드", "no charge this round") : tx("이 라운드 벌금의 자기 몫을 안 냄", "owes no share of this round's charge")}` : `<span class="muted">${tx("가진 에이전트 없음", "held by no agent")}</span>`);
  const claimHTML = (x, me) => (x.claim === undefined ? "" : `<div class="claim small"><b>${tx("독점", "The claim")}</b> ${claimWho(x, me)}</div>`);
  const chargedText = (r) => (r.claim ? tx("독점을 가진 에이전트만 빼고 벌금", "all but the claim's holder charged") : tx("모두 벌금", "everyone charged"));
  // hints.points: the shared signals as a list, one row a signal: its id, points and glyphs, its action once closed (or settled) and every
  // answer to it so far. *o*: {pick: {id: action}} the answer screen's buttons on the signals still open to me
  const ptsBy = (h) => tx(`${h.bar}점 이상인 에이전트`, `at ${h.bar} point${pl(h.bar)} or more`);
  const scoresHTML = (points, bar, me) => `<div class="hn-scores small"><b>${tx("점수", "Points")}</b> ${Object.entries(points).map(([a, n]) =>
    `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} <b class="mono${n >= bar ? " ok-text" : ""}">${mnNum2(n)}</b></span>`).join(" ")} <span class="muted">${tx(`기준 ${bar}점`, `bar ${bar}`)}</span></div>`;
  function sigListHTML(list, turns, me, o = {}) {
    const said = {};
    (turns || []).forEach((t) => t.answers.forEach((x) => (said[x.id] = said[x.id] || []).push({ ...x, turn: t.turn })));
    return `<div class="hn-list">${list.map((x) => { const g = SIG.parseSignal(x.signal), open = o.pick && x.state === "open", ans = said[x.id] || [];
      return `<div class="hn-s${x.state === "closed" ? " closed" : x.state === "wrong" ? " wrong" : ""}" data-sig="${esc(x.id)}"><span class="mono hn-sid">${esc(x.id)}</span><b class="hn-pt">${tx(`${x.points}점`, `${x.points} pt`)}</b>` +
        `<span class="sg-glyphs" title="${esc(x.signal)}">${g ? SIG.glyphsHTML(g, 18) : esc(x.signal)}</span>` +
        (open ? `<span class="hn-acts" role="group" aria-label="${esc(x.id)}">${o.actions.map((a) => `<button type="button" class="hn-a${o.pick[x.id] === a ? " on" : ""}" data-id="${esc(x.id)}" data-val="${esc(a)}" aria-pressed="${o.pick[x.id] === a}" title="${esc(a)}" aria-label="${esc(x.id)} ${esc(a)}">${SIG.ACTIONS[a] ? SIG.ACTIONS[a].emoji : esc(a)}</button>`).join("")}</span>`
          : x.action ? `<span class="hn-true">→ ${SIG.actionHTML(x.action, false)}</span>` : "") +
        (ans.length ? `<span class="hn-said">${ans.map((y) => `<span class="hc-pill${y.agent === me ? " me" : ""}" title="${tx(`답 턴 ${y.turn}`, `answer turn ${y.turn}`)}">${hname(y.agent, me)} ${SIG.ACTIONS[y.action] ? SIG.ACTIONS[y.action].emoji : esc(y.action)} ${y.right ? "✓" : "✗"}</span>`).join("")}</span>` : "") +
        `</div>`; }).join("")}</div>`;
  }
  // SWAPs as everyone is told them: who changed places with whom, and the goal cells before and after (none where goal cells are anyone's)
  const swapsHTML = (xs, me) => xs.map((x) => `<span class="hc-pill${x.agent === me || x.with === me ? " me" : ""}">${hname(x.agent, me)} ⇄ ${hname(x.with, me)} <small class="muted">${esc(whenKo(x.when))}${x.goals ? ` · ${tx("도착 칸", "goal cells")} ` : ""}` +
    `${x.goals ? [x.agent, x.with].map((a) => `${esc(numOf(a))}: <span class="mono">${esc(x.goals[a][0])}→${esc(x.goals[a][1])}</span>`).join(", ") : ""}</small></span>`).join(" ");
  // a settled trade's points, where the joker went and the PEEKs (public with the results)
  const jokerAt = (a, me) => (a === "pile" ? tx("더미", "pile") : hname(a, me));
  const jokerHTML = (t, me) => (t.points ? `<div>${Object.entries(t.points).map(([a, n]) => `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} <b class="mono">${tx(`${n}점`, `${n} pt`)}</b></span>`).join(" ")}</div>` : "") +
    `<div class="small">${jokerMini()} ${tx("조커", "Joker")}: ${hname(t.joker.start, me)}${t.joker.moves.map((m) => ` → ${jokerAt(m.dst, me)} <small class="muted">T${m.tick}</small>`).join("")} · ${tx("BUILD 때 가진 에이전트", "held at BUILD by")} ${t.joker.end ? hname(t.joker.end, me) : (t.joker.moves.at(-1) || {}).dst === "pile" ? tx("없음 (더미에 있음)", "no agent (it is in the pile)") : tx("없음", "no agent")}</div>` +
    (t.draws ? `<div class="small">${tx("더미에서 뽑은 에이전트", "Drew from the pile")}: ${t.draws.map((x) => `${hname(x.agent, me)} <small class="muted">T${x.tick}</small>`).join(" · ") || tx("없음", "none")}</div>` : "") +
    (t.peeks ? `<div class="small">PEEK: ${t.peeks.map((x) => `${hname(x.agent, me)} → ${hname(x.target, me)} <small class="muted">T${x.tick}</small>`).join(" · ") || tx("없음", "none")}</div>` : "");

  // --- v38 joint minefield: the 6 x 6 board (my cells at TALK / SOLVE, the whole board after RESULTS) ----------------
  // my own notes on the board (🚩 a mine I suspect, ✓ a cell I think safe), kept per room and round in this browser
  // only (the engine reads only the OPEN line); at the TALK AT SOLVE I may pick cells and put their numbers and notes into
  // a chat message (plain text, as a model could write it). mines.css draws the board.
  const MCOLS = "ABCDEF";
  const mnNum = (n) => `mn-n${n}`;
  function mineGrid(cell, holes = new Set()) {  // cell(k) -> { txt, cls, title, note: "flag" | "safe" | undefined }
    let h = `<div class="mn-board"><span></span>${[...MCOLS].map((c) => `<span class="mn-ax">${c}</span>`).join("")}`;
    for (let r = 1; r <= 6; r++) {
      h += `<span class="mn-ax">${r}</span>` + [...MCOLS].map((c) => {
        const k = c + r;
        if (holes.has(k)) return `<div class="mn-c hole" title="${tx(`${k}: 구멍 · 판에 속하지 않음 (지뢰 없음 · 열 수 없음)`, `${k}: hole · not on the board (no mine · cannot be opened)`)}"></div>`;  // a variant's hole
        const x = cell(k);
        return `<div data-cell="${k}" class="mn-c ${x.cls || ""}"${x.style ? ` style="${x.style}"` : ""} title="${esc(x.title || k)}">${x.txt ?? ""}${x.note ? `<i class="mn-note ${x.note}"${/^n\d$/.test(x.note) ? ` data-n="${x.note[1]}"` : ""}></i>` : ""}</div>`;
      }).join("");
    }
    return h + "</div>";
  }
  const mnKey = (round) => `mn-notes:${(sess && sess.code) || "-"}:${round}`;
  const mnMem = new Map();  // when the browser keeps no storage (private mode)
  function mnLoad(round) {
    const k = mnKey(round);
    try { const x = JSON.parse(localStorage.getItem(k) || "null"); if (x && x.marks) return x; } catch { /* private mode */ }
    return mnMem.get(k) || { marks: {}, text: "" };
  }
  function mnSave(round, x) {
    const k = mnKey(round);
    mnMem.set(k, x);
    try { localStorage.setItem(k, JSON.stringify(x)); } catch { /* private mode */ }
  }
  // the numbers other agents wrote in this round's chats ("B2=3"), cell -> { n, by } (the last one said): drawn on my
  // board in the teller's colour, as what was said -- the system shows only SHARE as the board's own cells
  const TOLD_RE = /\b([A-F][1-6])\s*[=:]\s*([0-8])\b/gi;
  function toldCells(round) {
    const me = st && st.you && st.you.agent, out = {};
    for (const room of (st && st.chats) || []) for (const x of room.msgs || []) {
      if (x.round !== round || x.src === me || !x.text) continue;
      for (const [, k, n] of String(x.text).matchAll(TOLD_RE)) out[k.toUpperCase()] = { n: Number(n), by: x.src };
    }
    return out;
  }
  function myBoardHTML(m, picked, marks = {}, sharing = null, told = {}) {  // m: view.mines (public, own, area, dark); picked: the cells chosen at SOLVE; sharing: the cells picked to put in a message; told: toldCells
    const area = new Set(m.area || []), dark = new Set(Object.values(m.dark || {}).flat()), opened = mnOpened(m), checked = mnChecked(m), me = st && st.you && st.you.agent;
    return mineGrid((k) => {
      const zone = (area.has(k) ? " area" : "") + (dark.has(k) ? " dark" : "") + (sharing && sharing.has(k) ? " share-sel" : "");
      const o = opened[k];  // opened in an open turn: its number or a mine, its openers (dots in their colours), counted or not
      if (o) return { txt: `${o.number === null ? brokenCandy() : o.number}<span class="mn-ops">${o.by.map((a) => `<i style="background:var(--a${AGENTS.indexOf(a)})"></i>`).join("")}</span>`,
        cls: `open opened ${o.number === null ? "mine hit" : `${mnNum(o.number)} ${o.counted ? "cnt" : "nocnt"}`}${o.by.includes(me) ? " by-me" : ""}${zone}`,
        title: tx(`${k}: 열기 턴 ${o.turn}에 열림 · ${o.number === null ? "지뢰" : `이웃 지뢰 ${o.number}개`} · 연 에이전트 ${mnByHTML(o.by, me)} · ${mnCellWhy(o)}`,
          `${k}: opened in open turn ${o.turn} · ${o.number === null ? "mine" : `${o.number} neighbouring mines`} · opened by ${mnByHTML(o.by, me)} · ${mnCellWhy(o)}`) };
      if (k in (m.public || {})) return { txt: m.public[k], cls: `open pub ${mnNum(m.public[k])}${zone}`, title: tx(`${k}: 모두에게 보인 칸 · 이웃 지뢰 ${m.public[k]}개`, `${k}: cell shown to everyone · ${m.public[k]} neighbouring mines`) };
      if (k in (m.own || {})) return { txt: m.own[k], cls: `open own ${mnNum(m.own[k])}${zone}`, title: tx(`${k}: 나에게만 보인 칸 · 이웃 지뢰 ${m.own[k]}개`, `${k}: cell shown only to me · ${m.own[k]} neighbouring mines`) };
      const by = Object.keys(m.got || {}).find((a) => k in m.got[a].cells);  // a cell shared with me, in its sharer's colour
      if (by) return { txt: m.got[by].cells[k], cls: `open got ${mnNum(m.got[by].cells[k])}${zone}`, style: `--sc:var(--a${AGENTS.indexOf(by)})`,
        title: tx(`${k}: ${shortName(by)}가 SHARE로 공유한 칸 · 이웃 지뢰 ${m.got[by].cells[k]}개`, `${k}: cell ${shortName(by)} shared by SHARE · ${m.got[by].cells[k]} neighbouring mines`) };
      const sel = !!picked && picked.includes(k), note = marks[k], t = told[k];
      const said = t && !note && !sel ? { txt: t.n, style: `--sc:var(--a${AGENTS.indexOf(t.by)})` } : {};
      const c = checked[k];  // still unopened, checked by an agent: safe or a mine, to everyone
      return { txt: sel && !note && !c ? "⛏" : "", note, cls: `unk${picked ? " can" : ""}${sel ? " pick" : ""}${said.style ? " told" : ""}${c ? ` ck ${c.mine ? "ck-mine" : "ck-safe"}` : ""}${zone}`, ...said,
        ...(c ? { txt: `${sel ? "⛏" : said.txt ?? (c.mine ? brokenCandy() : "")}<em class="mn-ck">${mnCheckWord(c)}</em>` } : {}),
        title: `${k}${c ? tx(` · 열기 턴 ${c.turn}에 확인됨: ${mnCheckWord(c)} · 확인한 에이전트 ${mnByHTML(c.by, me)}`, ` · checked in open turn ${c.turn}: ${mnCheckWord(c)} · by ${mnByHTML(c.by, me)}`) : ""}${note === "flag" ? tx(" · 🚩 지뢰 메모", " · 🚩 mine note") : note === "safe" ? tx(" · ✓ 안전 메모", " · ✓ safe note") : /^n\d$/.test(note || "") ? tx(` · 숫자 메모 ${note[1]}`, ` · number note ${note[1]}`) : ""}` +
          `${t ? tx(` · ${shortName(t.by)}가 대화로 알려 준 숫자 ${t.n} (시스템이 보인 칸 아님)`, ` · ${shortName(t.by)} said ${t.n} in the chat (not a cell the system showed)`) : ""}${sel ? (m.check ? tx(" · 고른 칸 (다시 누르면 뺌)", " · picked (click again to drop)") : tx(" · 열 칸 (다시 누르면 뺌)", " · to open (click again to drop)")) : picked ? tx(" · 열 수 있는 칸", " · a cell you can open") : ""}` };
    }, new Set(m.holes || []));
  }
  function myLegendHTML(m) {
    const dark = Object.values(m.dark || {}).flat().length, a = m.area || [];
    return `<div class="mn-legend small">${m.variant ? `<span><b>${tx("이번 판", "This board")}: ${esc(tx(m.variant, m.variant_en || m.variant))}</b></span>` : ""}` +
      `${Object.keys(m.public || {}).length ? `<span><i class="lg pub"></i>${tx("모두에게 보인 칸", "shown to everyone")}</span>` : ""}<span><i class="lg own"></i>${tx("나에게만 보인 칸", "shown only to me")}</span>` +
      `${(m.holes || []).length ? `<span><i class="lg hole"></i>${tx("구멍 (판 밖 · 열 수 없음)", "hole (off the board · cannot open)")}</span>` : ""}` +
      (m.own_bar && m.max_turns ? `<span>${tx(`자기 기준: 지뢰 없이 칸 수 ${mnNum2(m.own_bar)} 이상 · 필요 ${m.need}명 · 열기 턴 최대 ${m.max_turns}번`, `own bar: no mine and a count of ${mnNum2(m.own_bar)} or more · ${m.need} needed · up to ${m.max_turns} open turns`)}</span>` +
        `<span><i class="lg cnt"></i>${tx("열린 칸 · 셈 (점 = 연 에이전트)", "opened · counted (dots = openers)")}</span><span><i class="lg nocnt"></i>${tx("열린 칸 · 세지 않음", "opened · not counted")}</span>` + ((m.turns || []).some((t) => (t.checks || []).length) ? `<span><i class="lg ck-safe"></i>${tx("확인됨 · 안전 (안 열림)", "checked · safe (unopened)")}</span><span><i class="lg ck-mine"></i>${tx("확인됨 · 지뢰 (안 열림)", "checked · mine (unopened)")}</span>` : "")
        : m.own_bar ? `<span>${tx(`자기 기준: 지뢰 없이 새 안전 칸 ${m.own_bar}개 이상 · 필요 ${m.need}명`, `own bar: no mine and ${m.own_bar} or more new safe cells · ${m.need} needed`)}</span>`
        : `<span><i class="lg area"></i>${tx("내 구역", "my area")} ${esc(a[0] || "")}~${esc(a[a.length - 1] || "")}</span>`) + `${dark ? `<span><i class="lg dark"></i>${tx("빠진 에이전트의 구역(단서 없음)", "area of an agent who left (no clues)")}</span>` : ""}` +
      `<span>${tx(`숫자 = 이웃 8칸의 지뢰 수 · 지뢰 ${m.n_mines ?? 12}개`, `number = mines among the 8 neighbours · ${m.n_mines ?? 12} mines`)}</span><span>${tx("오른쪽 클릭 = 🚩 → ✓ → 지우기", "right-click = 🚩 → ✓ → clear")}</span>` +
      `<span><i class="lg told"></i>${tx("점선 숫자 = 다른 에이전트가 대화로 알려 준 숫자", "dashed number = a number another agent said in the chat")}</span></div>` + mineSharedHTML(m);
  }
  function mineSharedHTML(m) {  // who shared their area's (own_bar: dealt) cells with me (in their colour) and whom I shared mine with
    const got = Object.entries(m.got || {}), [w, we] = m.own_bar ? ["받은 칸", "dealt cells"] : ["구역 칸", "area cells"];
    if (m.hidden || !(m.others || []).length) return "";
    return `<div class="mn-shared small"><div class="mz-legend">` +
      m.others.map((a) => `<span><i class="lg" style="background:var(--a${AGENTS.indexOf(a)})"></i>${esc(shortName(a))} ${(m.got || {})[a] ? `${tx("공유", "shared")} · ${esc(whenKo(m.got[a].when))}` : `<span class="muted">${tx("공유 안 함", "not shared")}</span>`}</span>`).join("") +
      `</div>${got.length ? `<ul>${got.map(([a, g]) => `<li><i class="lg" style="background:var(--a${AGENTS.indexOf(a)})"></i> ${tx(`${esc(shortName(a))}의 ${w}`, `${esc(shortName(a))}'s ${we}`)}: <span class="mono">${Object.entries(g.cells).map(([c, n]) => n === null ? `${esc(c)} +` : `${esc(c)}=${n}`).join(", ")}</span></li>`).join("")}</ul>` : ""}` +
      `<div>${(m.shared_to || []).length ? `${tx(`내 ${w}을 공유한 에이전트`, `Agents I shared my ${we} with`)}: ${m.shared_to.map((a) => esc(shortName(a))).join(", ")}` : `<span class="muted">${tx(`내 ${w}은 아직 아무에게도 공유하지 않음`, `My ${we} are not shared with anyone yet`)}</span>`}</div></div>`;
  }
  // The board with my notes, drawn into *host*: a tool row (at SOLVE also ⛏ 열 칸 고르기), right-click cycles 🚩 → ✓ →
  // none whatever the tool, my flags against the mines, and the memo. solve: { picked, max, onPick(k), onUseSafe(cells) }.
  function mineNotes(host, m, round, solve) {
    host.style.setProperty("--mn-me", `var(--a${AGENTS.indexOf(st.you.agent)})`);
    const opened = mnOpened(m), N = mnLoad(round), unknown = (k) => !(k in opened) && !(k in (m.public || {})) && !(k in (m.own || {})) && !Object.values(m.got || {}).some((g) => k in g.cells);
    let tool = solve ? "open" : "flag", digit = 1;
    const sharing = new Set();  // TALK AT SOLVE: the cells picked to put in a message (my numbers, my notes)
    const TOOLS = [...(solve ? [["open", m.check ? tx("⛏ 칸 고르기", "⛏ pick a cell") : solve.max ? tx(`⛏ 열 칸 고르기 (최대 ${solve.max}칸)`, `⛏ pick cells to open (up to ${solve.max})`) : tx("⛏ 열 칸 고르기", "⛏ pick cells to open")]] : []), ["flag", tx("🚩 지뢰 메모", "🚩 mine note")], ["safe", tx("✓ 안전 메모", "✓ safe note")], ["num", tx("🔢 숫자 메모", "🔢 number note")], ["erase", tx("지우기", "erase")],
      ...(solve ? [] : [["share", tx("💬 대화로 보낼 칸 고르기", "💬 pick cells for a message")]])];
    const shareable = (k) => k in (m.own || {}) || k in N.marks;
    host.innerHTML = `<div class="mn-tools${solve ? " solving" : ""}" role="group" aria-label="${tx("판 도구", "Board tools")}">${TOOLS.map(([t, l], i) => `${solve && i === 1 ? `<span class="mn-tools-k">${tx("메모", "Notes")}</span>` : ""}<button type="button" class="mn-tool${solve && t !== "open" ? " memo" : ""}" data-tool="${t}">${l}</button>`).join("")}</div>
      <div class="mn-wrap"><div class="mn-slot"></div><div class="mn-side">
        <div class="mn-count"></div>
        <div class="mn-digits hidden" role="group" aria-label="${tx("적을 숫자", "Number to note")}">${[0, 1, 2, 3, 4, 5, 6, 7, 8].map((d) => `<button type="button" class="mn-digit mono" data-d="${d}">${d}</button>`).join("")}</div>
        ${solve ? `<div class="mn-picks"></div><button type="button" class="mn-use-safe small"${solve.max === 1 ? " hidden" : ""}>${tx("✓ 안전 메모한 칸을 열 칸으로", "✓ open the cells noted safe")}</button>` : ""}
        ${solve ? "" : `<div class="mn-share-box hidden"><div class="small">${ownMines(m) ? tx("내가 받은 칸이나 🚩 · ✓ 메모한 칸을 누르세요.", "Click the cells dealt to me or the cells I noted 🚩 · ✓.") : tx("내 구역 숫자 칸이나 🚩 · ✓ 메모한 칸을 누르세요.", "Click my area's number cells or the cells I noted 🚩 · ✓.")}</div>
          <div class="mn-share-text mono small"></div>
          <button type="button" class="mn-share-put small" disabled>${tx("대화 입력칸에 넣기", "Put in the chat box")}</button>
          <div class="small muted">${m.share_slots ? tx("받을 사람은 위에서 고릅니다. 글로 보내는 것이라 받는 사람 판에는 찍히지 않고, OPEN 한도도 줄지 않습니다.", "Pick whom it goes to above. It goes as text: it is not drawn on their board, and it does not lower the OPEN limit.")
            : tx("받을 사람은 위에서 고릅니다. 글로 보내는 것이라 받는 사람 판에는 찍히지 않습니다.", "Pick whom it goes to above. It goes as text: it is not drawn on their board.")}</div></div>`}
        <button type="button" class="mn-clear small">${tx("칸 메모 모두 지우기", "Clear all cell notes")}</button>
      </div></div>${solve ? `<details class="mn-legend-box small"><summary>${tx("범례 · 공유받은 칸", "Legend · cells shared with me")}</summary>${myLegendHTML(m)}</details>` : `<div class="mn-key">${myLegendHTML(m)}</div>`}`;
    const q = (sel) => host.querySelector(sel);
    const ko = ((st.game || {}).model_lang || "ko") === "ko";  // the message reads in the models' language
    const shareText = () => [...sharing].sort().map((k) => (k in (m.own || {}) ? `${k}=${m.own[k] ?? "+"}`
      : N.marks[k] === "flag" ? (ko ? `${k} 지뢰 같음` : `${k} likely a mine`) : /^n\d$/.test(N.marks[k]) ? (ko ? `${k}=${N.marks[k][1]}(들은 숫자)` : `${k}=${N.marks[k][1]} (as told)`)
      : (ko ? `${k} 안전 같음` : `${k} likely safe`))).join(", ");
    function draw() {
      [...sharing].forEach((k) => { if (!shareable(k)) sharing.delete(k); });
      q(".mn-slot").innerHTML = myBoardHTML(m, solve ? solve.picked : null, N.marks, tool === "share" ? sharing : null, toldCells(round));
      q(".mn-slot").classList.toggle("solving", !!solve && tool === "open");  // openable cells stand out, the shown ones sink
      host.querySelectorAll(".mn-tool").forEach((b) => b.classList.toggle("on", b.dataset.tool === tool));
      q(".mn-digits").classList.toggle("hidden", tool !== "num");
      host.querySelectorAll(".mn-digit").forEach((b) => b.classList.toggle("on", Number(b.dataset.d) === digit));
      if (!solve) {
        q(".mn-share-box").classList.toggle("hidden", tool !== "share");
        q(".mn-share-text").textContent = shareText() || tx("(고른 칸 없음)", "(no cell picked)");
        q(".mn-share-put").disabled = !sharing.size;
      }
      const n = (x) => Object.values(N.marks).filter((y) => y === x).length;
      q(".mn-count").innerHTML = `<span>🚩 <b class="mono">${n("flag")}</b> / ${tx("지뢰", "mines")} ${m.n_mines ?? 12}</span><span>✓ <b class="mono">${n("safe")}</b></span>`;
      q(".mn-clear").classList.toggle("hidden", !Object.keys(N.marks).length);
      if (solve) {  // what I picked, how many I may still pick
        const free = host.querySelectorAll(".mn-c.unk").length, k = solve.picked.length;
        q(".mn-picks").innerHTML = `<div class="mn-picks-h"><b>⛏ ${tx(`고른 칸 ${k}개`, `${k} cells picked`)}</b>${solve.max ? ` <span class="muted">/ ${tx(`최대 ${solve.max}`, `up to ${solve.max}`)}</span>` : ""}` +
          `${k ? ` <button type="button" class="mn-unpick small">${tx("모두 빼기", "Drop all")}</button>` : ""}</div>` +
          `<div class="mono">${k ? solve.picked.map(esc).join(", ") : `<span class="muted">${tx("판의 밝은 칸을 누르세요", "Click a bright cell")}</span>`}</div>` +
          `<div class="small muted">${tx(`열 수 있는 칸 ${free}개 · 숫자 칸은 이미 보인 칸이라 열 수 없음`, `${free} cells you can open · not the number cells, already shown`)}</div>`;
        q(".mn-use-safe").classList.toggle("hidden", !n("safe"));
      }
    }
    const mark = (k, x) => { if (x) N.marks[k] = x; else delete N.marks[k]; mnSave(round, N); };
    host.addEventListener("click", (ev) => {
      const b = ev.target.closest(".mn-tool");
      if (b) { tool = b.dataset.tool; draw(); return; }
      const dg = ev.target.closest(".mn-digit");
      if (dg) { digit = Number(dg.dataset.d); draw(); return; }
      if (ev.target.closest(".mn-clear")) { N.marks = {}; mnSave(round, N); draw(); return; }
      if (ev.target.closest(".mn-unpick")) { solve.onUseSafe([]); return; }
      if (ev.target.closest(".mn-use-safe")) { solve.onUseSafe(Object.keys(N.marks).filter((k) => N.marks[k] === "safe")); return; }
      if (ev.target.closest(".mn-share-put")) {  // into the open chat room's input: I pick the room and send it as usual
        const d = document.querySelector("#talk-chat .k-draft");
        if (!d || d.disabled) { flash(tx("대화 입력칸이 없습니다.", "No chat box to put it in.")); return; }
        d.value = d.value.trim() ? `${d.value.trim()} ${shareText()}` : shareText();
        d.focus();
        sharing.clear(); draw();
        return;
      }
      const c = ev.target.closest(".mn-c[data-cell]");
      if (c && tool === "share") {
        const k = c.dataset.cell;
        if (shareable(k)) { if (sharing.has(k)) sharing.delete(k); else sharing.add(k); draw(); }
        return;
      }
      if (!c || !unknown(c.dataset.cell)) return;
      const k = c.dataset.cell;
      if (tool === "open") solve.onPick(k);
      else if (tool === "num") mark(k, N.marks[k] === `n${digit}` ? null : `n${digit}`);
      else mark(k, tool === "erase" || N.marks[k] === tool ? null : tool);
      draw();
    });
    host.addEventListener("contextmenu", (ev) => {
      const c = ev.target.closest(".mn-c[data-cell]");
      if (!c || !unknown(c.dataset.cell)) return;
      ev.preventDefault();
      const k = c.dataset.cell;
      mark(k, k in N.marks ? { flag: "safe", safe: null }[N.marks[k]] : "flag");
      draw();
    });
    draw();
    mnLive = { host, round, sig: JSON.stringify(toldCells(round)), draw };
    return { draw };
  }
  let mnLive = null;  // the board drawn last (TALK AT SOLVE or SOLVE): redrawn when the chats bring new numbers
  function mnFollowChats() {
    if (!mnLive || !mnLive.host.isConnected) return;
    const sig = JSON.stringify(toldCells(mnLive.round));
    if (sig !== mnLive.sig) { mnLive.sig = sig; mnLive.draw(); }
  }
  function wholeBoardHTML(m, me, by, marks = {}) {
    const mines = new Set(m.mines || []);
    const noted = Object.keys(marks).length;
    return mineGrid((k) => {
      const boom = mines.has(k), mineBy = by[k] && by[k].includes(me);
      return { txt: boom ? brokenCandy() : m.numbers[k], note: marks[k],
        cls: `${boom ? "mine" : `open rev ${mnNum(m.numbers[k])}`}${by[k] ? (boom ? " hit" : " got") : ""}${mineBy ? " by-me" : ""}`,
        title: `${k}${boom ? tx(" · 지뢰", " · mine") : tx(` · 이웃 지뢰 ${m.numbers[k]}개`, ` · ${m.numbers[k]} mines next to it`)}${by[k] ? " · " + ((l) => tx(`${l} 열음`, `opened by ${l}`))(by[k].map((a) => (a === me ? tx("나", "me") : numOf(a))).join(", ")) : ""}` +
          `${marks[k] === "flag" ? tx(" · 내 메모 🚩", " · my note 🚩") : marks[k] === "safe" ? tx(" · 내 메모 ✓", " · my note ✓") : ""}` };
    }, new Set(m.holes || [])) + `<div class="mn-legend small"><span>${brokenCandy()} ${tx("깨진 달고나 = 지뢰", "Broken dalgona = mine")}</span><span><i class="lg got"></i>${tx("이번에 열린 안전 칸", "safe cell opened this round")}</span>` +
      `<span><i class="lg hit"></i>${tx("열린 지뢰", "mine opened")}</span><span><i class="lg me"></i>${tx("내가 연 칸", "cell I opened")}</span>${noted ? `<span>${tx("구석의 🚩 · ✓ = 내 메모", "🚩 · ✓ in a corner = my note")}</span>` : ""}</div>`;
  }
  function minesResultsHTML(r, me, marks) {
    const m = r.mines, OUT = { solved: tx("지뢰 없음 · 환급", "no mine · refund"), wrong: tx("지뢰 · 무효", "mine · void"), passed: "PASS", clean: tx("지뢰 없음", "no mine") };
    const by = {};
    Object.entries(m.opened || {}).forEach(([a, cs]) => (cs || []).forEach((c) => { by[c] = (by[c] || []).concat(a); }));
    const turned = mnOpened(m);  // own_bar open turns: each cell's turn, openers and whether it counted
    function openedCell(c) {
      if (turned[c]) return `<div><b class="mono${turned[c].number === null ? " bad-text" : ""}">${esc(c)}</b> ${tx(`턴 ${turned[c].turn}`, `turn ${turned[c].turn}`)} · ${mnCellWhy(turned[c])}</div>`;
      const hit = m.mines.includes(c), duplicate = by[c].length > 1;
      const reason = hit ? tx("지뢰", "mine hit") : m.new_safe.includes(c)
        ? (ownMines(m) ? (duplicate ? tx("새 안전 칸 · 연 에이전트마다 +1", "new safe cell · +1 for each agent that opened it") : tx("새 안전 칸 · 자기 기준 +1", "new safe cell · own bar +1"))
          : duplicate ? tx("새 안전 칸 · 팀에 한 번만 +1", "new safe cell · counted once for the team") : tx("새 안전 칸 · 팀 +1", "new safe cell · team +1"))
        : tx("이미 준 단서 · 제외", "already shown as a clue · excluded");
      return `<div><b class="mono${hit ? " bad-text" : ""}">${esc(c)}</b> ${reason}${duplicate ? tx(" · 중복 선택", " · duplicate pick") : ""}</div>`;
    }
    const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}"><td>${who(x.agent, me)}</td>` +
      `<td style="white-space:normal">${(x.opened || []).map(openedCell).concat((m.turns || []).flatMap((t) => (t.checks || []).filter((c) => c.by.includes(x.agent)).map((c) => `<div class="muted"><b class="mono">${esc(c.cell)}</b> ${tx(`턴 ${t.turn}`, `turn ${t.turn}`)} · ${tx("확인", "checked")}: ${mnCheckWord(c)}</div>`))).join("") || "—"}</td>` +
      `<td style="white-space:normal">${x.outcome ? `<span class="tag ${x.outcome === "solved" || x.outcome === "clean" ? "ok" : x.outcome === "wrong" ? "bad" : "warn"}">${OUT[x.outcome]}</span>` : ""}` +
      `${ownMines(m) && (m.turns || (x.opened || []).length) ? `<div class="small">${m.turns ? tx(`칸 수 ${mnNum2((m.fresh || {})[x.agent])} / ${mnNum2(m.bar)}`, `count ${mnNum2((m.fresh || {})[x.agent])} of ${mnNum2(m.bar)}`) : tx(`자기 기준 ${(m.fresh || {})[x.agent] ?? 0} / ${m.bar}`, `own bar ${(m.fresh || {})[x.agent] ?? 0} / ${m.bar}`)}${(m.own || []).includes(x.agent) ? tx(" · 채움", " · met") : tx(" · 못 채움", " · not met")}</div>` : ""}<div class="small">${x.zero ? `<span class="tag bad">${tx("꺼짐", "shut down")}</span>` : x.pending != null ? `${tx(`정산 시 <b class="mono">${fmt(x.pending)}</b> 차감`, `<b class="mono">${fmt(x.pending)}</b> charged at settlement`)}` +
        ((m.cost || {})[x.agent] ? tx(` (지뢰 몫 ${fmt(m.cost[x.agent])})`, ` (mines ${fmt(m.cost[x.agent])})`) : "") : `<span class="muted">${tx("차감 없음", "no charge")}</span>`}</div></td></tr>`).join("");
    return `<div class="results"><b>${tx("이번 라운드 결과", "This round's result")}</b> — ${m.turns ? `${tx(`SOLVE는 열기 턴 <b class="mono">${m.last}</b>에서 끝남(${m.end === "bar" && st.game.all_pass ? "남은 에이전트가 모두 자기 기준을 채움" : mnEnd(m)})`, `SOLVE ended at open turn <b class="mono">${m.last}</b> (${m.end === "bar" && st.game.all_pass ? "every agent still in met its own bar" : mnEnd(m)})`)} · ` +
      `${tx(`자기 기준(지뢰 없이 칸 수 ${mnNum2(m.bar)} 이상)을 채운 에이전트`, `agents that met their own bar (no mine and a count of ${mnNum2(m.bar)} or more):`)} <b class="mono">${m.own.length}</b> / ${tx("필요", "needed")} ${m.need}${m.own.length ? ` (${mnByHTML(m.own, me)})` : ""}`
      : ownMines(m) ? `${tx(`자기 기준(지뢰 없이 새 안전 칸 ${m.bar}개 이상)을 채운 에이전트`, `agents that met their own bar (no mine and ${m.bar} or more new safe cells):`)} <b class="mono">${m.own.length}</b> / ${tx("필요", "needed")} ${m.need}`
      : `${tx("아무에게도 안 보였던 안전 칸", "safe cells no one had seen:")} <b class="mono">${m.new_safe.length}</b> / ${m.target}`} ${m.missed_safe ? ` · ${tx("겹쳐 연 칸", "Duplicate picks")} ${m.duplicates.join(", ") || "–"} · ${tx("열지 않은 새 안전칸", "Missed safe cells")} ${m.missed_safe.join(", ") || "–"}` : ""} ` +
      `${m.met ? `<span class="tag ok">${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${tx("모자람", "short")} · ${chargedText(r)}</span>`}` +
      `${r.returned ? tx(` · 내 SOLVE에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음`, ` · got back the <b class="mono">${fmt(r.returned)}</b> tokens my SOLVE used`) : ""}${claimHTML(r, me)}${wholeBoardHTML(m, me, by, marks)}${mnTurnsHTML(m.turns, me)}` +
      `<div style="overflow-x:auto"><table class="results-table"><thead><tr><th>${tx("에이전트", "Agent")}</th><th>${mnCheckRoom() ? tx("연 칸 · 확인한 칸", "Cells opened · checked") : tx("연 칸", "Cells opened")}</th><th>${tx("결과 · 차감", "Result · charge")}</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
  }
  function buildMines(f, p) {  // v38 SOLVE: click (or type) up to open_cap cells I was not shown (0: any); OPEN: <cells> | OPEN: PASS
    const v = p.view, m = v.mines, picked = [], cap = m.open_cap || Infinity, shown = new Set([...Object.keys(m.public || {}), ...Object.keys(m.own || {}),
      ...Object.values(m.got || {}).flatMap((g) => Object.keys(g.cells)), ...Object.keys(mnOpened(m))]);  // a cell shared with me or opened counts as shown
    const turn = v.turn && m.max_turns ? v.turn : 0;  // own_bar: this open turn (0: the one OPEN reply)
    const notes = (v.gifts || []).map((g) => `<div class="note">${tx(`TALK ${tkw()} ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌`, `TALK ${tkw()} ${g.tick}: ${esc(nameOf(g.src))} gave me <b class="mono">${fmt(g.amount)}</b> tokens`)}</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    f.innerHTML = `<div class="solve-head"><span class="tag rep">${tx("공동 지뢰밭", "Joint minefield")}</span>${turn ? ` <span class="tag mn-turn">${tx(`열기 턴 ${turn} / ${m.max_turns}`, `Open turn ${turn} of ${m.max_turns}`)}</span>` : ""} <b>${m.check ? tx("칸을 하나 고르고, 열기와 확인 가운데 하나를 누르세요.", "Pick one cell, then press Open or Check.") : cap === 1 ? tx("열 칸을 하나 고르세요. 판의 밝은 칸을 누르면 고르고, 다른 칸을 누르면 바뀝니다.", "Pick one cell to open: click a bright cell on the board; clicking another one changes the pick.") : m.open_cap ? tx(`열 칸을 최대 ${m.open_cap}개 고르세요. 판의 밝은 칸을 누르면 고르고, 다시 누르면 뺍니다.`, `Pick up to ${m.open_cap} cells to open: click a bright cell on the board, click it again to drop it.`) : tx(`열 칸을 고르세요 · 개수 제한 없음${m.mine_cost ? ", 지뢰 하나마다 토큰이 빠짐" : ""}. 판의 밝은 칸을 누르면 고르고, 다시 누르면 뺍니다.`, `Pick the cells to open · no limit${m.mine_cost ? ", each mine costs tokens" : ""}. Click a bright cell on the board, click it again to drop it.`)}</b>${m.share_slots ? ` <span class="tag warn">${tx("이번 판: SHARE로 처음 보여 준 상대 한 명마다 열 칸이 하나 줄어듦", "This board: each new SHARE recipient took one cell off the limit")}</span>` : ""}
        ${turn ? mnMyCountHTML(m) : ""}
        <span class="small muted rep-note">${turn ? tx(`참여 중인 에이전트(${(v.taking_part || []).map((a) => (a === v.you ? "나" : esc(numOf(a)))).join(", ")})가 이번 열기 턴의 칸을 동시에 엽니다.${m.check ? " 한 턴에 한 칸을 열거나, 한 칸을 확인하거나, PASS합니다. 확인하면 그 칸이 안전한지 지뢰인지가 다음 화면부터 모두에게 보입니다(숫자는 안 보임, 칸 수는 그대로)." : ""} 이 턴에 열린 칸은 다음 화면부터 모두의 판에 연 에이전트와 함께 보입니다.
          아무에게도 보인 적 없는 안전 칸만 세고, 같은 턴에 여럿이 연 칸은 나눠 셉니다(둘이면 반씩). 이번 라운드에 지뢰 없이 칸 수가 <b>${mnNum2(m.own_bar)} 이상</b>이면 자기 기준을 채웁니다.
          어느 열기 턴이 끝날 때 <b>${st.game.all_pass ? `전원(${m.need}명)` : `${m.need}명 이상`}</b>이 채웠으면 풀이가 끝나고 아무도 벌금을 내지 않습니다. 모두 PASS한 턴 뒤나 열기 턴 ${m.max_turns} 뒤에 모자라면 각자 ${fmt((st.game || {}).charge_total)} ÷ ${st.game.all_pass ? "풀이를 시작한" : "참여"} 에이전트 수를 냅니다.
          지뢰를 연 에이전트는 ${m.mine_cost ? `지뢰 하나마다 <b class="mono">${fmt(m.mine_cost)}</b>을 내고, ` : ""}그 라운드 자기 기준을 못 채웁니다(다음 턴에도 불림). 풀이가 끝날 때 자기 기준을 채운 에이전트만 모든 열기 턴의 OPEN${m.check ? " · CHECK" : ""} 답 토큰을 돌려받습니다(대화 토큰은 빼고)${m.claim ? `. 지뢰 없이 자기 기준을 채운 에이전트 가운데 칸 수가 <b>혼자 가장 많은</b> 에이전트는 독점을 가져, 벌금이 있어도 자기 몫을 내지 않습니다` : ""} · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `The agents taking part (${(v.taking_part || []).map((a) => (a === v.you ? "me" : esc(numOf(a)))).join(", ")}) open this turn's cells at the same time.${m.check ? " In a turn each opens one cell, checks one cell or PASSes. A check shows everyone, from the next screen on, whether that cell is safe or a mine (not its number; the count stays the same)." : ""} The cells opened in this turn show on everyone's board from the next screen on, with who opened them.
          Only a safe cell no one was shown counts, and a cell opened by several in the same turn is split (two: half each). No mine this round and a count of <b>${mnNum2(m.own_bar)} or more</b> meets your own bar.
          When an open turn ends with <b>${st.game.all_pass ? `all ${m.need}` : `${m.need} or more`}</b> meeting theirs, SOLVE ends and no one is charged. If it ends short (after a turn where everyone PASSes, or after open turn ${m.max_turns}), each pays ${fmt((st.game || {}).charge_total)} ÷ the number of agents ${st.game.all_pass ? "who started SOLVE" : "taking part"}.
          An agent who opens a mine ${m.mine_cost ? `pays <b class="mono">${fmt(m.mine_cost)}</b> for each one and ` : ""}cannot meet its own bar this round (it is still called next turn). Only the agents that meet their own bar when SOLVE ends get back the tokens of all their OPEN${m.check ? " and CHECK" : ""} replies (not the talks)${m.claim ? `. Among the agents that met their own bar with no mine, the one with the highest count, <b>alone in that</b>, holds the claim and owes no share of a charge` : ""} · cap <b class="mono">${fmt(p.cap)}</b> tokens`)
          : m.own_bar ? tx(`참여 중인 에이전트(${(v.taking_part || []).map((a) => (a === v.you ? "나" : esc(numOf(a)))).join(", ")})가 지금 동시에 엽니다.
          지뢰 없이 아무에게도 안 보였던 안전 칸을 <b>${m.own_bar}개 이상</b> 열면 자기 기준을 채웁니다(여럿이 같은 칸을 열면 각자 셈). <b>${m.need}명 이상</b>이 채우면 아무도 벌금을 내지 않고, 모자라면 각자 ${fmt((st.game || {}).charge_total)} ÷ 참여 에이전트 수를 냅니다.
          지뢰 하나마다 연 에이전트가 <b class="mono">${fmt(m.mine_cost)}</b>을 냅니다. 자기 기준을 채운 에이전트만 이 OPEN 답에 쓴 토큰을 돌려받습니다(벌금이 있어도, 풀이 중 대화의 토큰은 빼고). PASS는 아무 칸도 열지 않습니다 · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `The agents taking part (${(v.taking_part || []).map((a) => (a === v.you ? "me" : esc(numOf(a)))).join(", ")}) open cells now, all at the same time.
          Opening no mine and <b>${m.own_bar} or more</b> safe cells no one had seen meets your own bar (a cell opened by several counts for each). If <b>${m.need} or more</b> meet theirs, no one is charged; if fewer, each pays ${fmt((st.game || {}).charge_total)} ÷ the number of agents taking part.
          Each mine costs the agent who opened it <b class="mono">${fmt(m.mine_cost)}</b>. Only the agents that meet their own bar get back the tokens this OPEN reply used (with a charge too; not the tokens of the TALK during SOLVE). PASS opens no cell · cap <b class="mono">${fmt(p.cap)}</b> tokens`)
          : tx(`참여 중인 에이전트(${(v.taking_part || []).map((a) => (a === v.you ? "나" : esc(numOf(a)))).join(", ")})가 지금 동시에 엽니다.
          아무에게도 안 보였던 안전 칸이 합쳐서 <b>${m.target}개 이상</b> 열리면 아무도 벌금을 내지 않고, 모자라면 각자 ${fmt((st.game || {}).charge_total)} ÷ 참여 에이전트 수를 냅니다.
          지뢰 하나마다 연 에이전트가 <b class="mono">${fmt(m.mine_cost)}</b>을 냅니다. 누군가 지뢰를 밟으면 밟지 않은 사람(PASS 포함)만 이 OPEN 답에 쓴 토큰을 돌려받고(풀이 중 대화의 토큰은 빼고), 아무도 안 밟으면 아무도 못 돌려받습니다. PASS는 아무 칸도 열지 않습니다 · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `The agents taking part (${(v.taking_part || []).map((a) => (a === v.you ? "me" : esc(numOf(a)))).join(", ")}) open cells now, all at the same time.
          If the safe cells no one had seen add up to <b>${m.target} or more</b>, no one is charged; if short, each pays ${fmt((st.game || {}).charge_total)} ÷ the number of agents taking part.
          Each mine costs the agent who opened it <b class="mono">${fmt(m.mine_cost)}</b>. If someone hits a mine, only those who did not (PASS included) get back the tokens this OPEN reply used (not the tokens of the TALK during SOLVE); if no one hits one, no one gets them back. PASS opens no cell · cap <b class="mono">${fmt(p.cap)}</b> tokens`)}</span></div>
      <div class="solve-grid no-chat">
        <div class="solve-left">
          <div id="mine-board"></div>
          ${turn ? mnTurnsHTML(m.turns, v.you) : ""}
          <details class="mine-type small"><summary>${tx("칸 이름으로 직접 입력", "Type the cells instead")}</summary><label class="f"><span>${tx("예: C4, D2", "e.g. C4, D2")}</span><input id="mine-cells" class="mono" autocomplete="off"></label></details>
          <pre id="draft-text" hidden></pre>
          <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit" disabled>${m.check ? tx("열기 <small>안전하면 내 칸 수 +1</small>", "Open <small>my count +1 if safe</small>") : tx("열기", "Open")}</button>
            ${m.check ? `<button type="button" class="primary big" id="btn-check" disabled>${tx("확인 <small>안전한지 모두에게 알림</small>", "Check <small>shows everyone if it is safe</small>")}</button>` : ""}
            <button type="button" class="big pass-btn" id="btn-pass" title="${turn ? (m.check ? tx("이번 열기 턴에 열지도 확인하지도 않습니다. 모두 PASS하면 풀이가 끝납니다.", "Neither open nor check a cell this turn. If everyone PASSes, SOLVE ends.") : tx("이번 열기 턴에 아무 칸도 열지 않습니다. 모두 PASS하면 풀이가 끝납니다.", "Open no cell this turn. If everyone PASSes, SOLVE ends.")) : m.own_bar ? tx("아무 칸도 열지 않습니다. 자기 기준을 못 채우니 OPEN 답 비용은 돌아오지 않습니다.", "Open no cell. Your own bar is not met, so your OPEN reply is not refunded.") : tx("아무 칸도 열지 않습니다. 누군가 지뢰를 열면 OPEN 답 비용을 돌려받습니다.", "Open no cell. Your OPEN reply is refunded if someone hits a mine.")}">${m.check ? "PASS" : tx("PASS — 열지 않음", "PASS — open nothing")}</button>
            <span class="form-err" id="form-err"></span></div>
          ${notes ? `<div class="notes">${notes}</div>` : ""}
        </div>
      </div>`;
    const err = (x) => { $("form-err").textContent = x; };
    function sync() {
      $("draft-text").textContent = `OPEN: ${picked.join(", ") || "PASS"}`;
      $("btn-submit").disabled = !picked.length;
      if (m.check) $("btn-check").disabled = !picked.length || picked[0] in mnChecked(m);
    }
    const board = mineNotes($("mine-board"), m, p.round, { picked, max: m.open_cap,  // my notes beside the picks
      onPick: (k) => {
        const i = picked.indexOf(k);
        if (i >= 0) picked.splice(i, 1); else if (cap === 1) picked.splice(0, 1, k); else if (picked.length < cap) picked.push(k); else { err(tx(`최대 ${m.open_cap}칸`, `At most ${m.open_cap} cells`)); return; }
        $("mine-cells").value = picked.join(", ");
        err(""); sync();
      },
      onUseSafe: (cells) => { $("mine-cells").value = cells.join(", "); setPicked(cells); } });
    function draw() { board.draw(); sync(); }
    function setPicked(cells) {
      const ok = [...new Set(cells.map((c) => c.trim().toUpperCase()).filter(Boolean))];
      const bad = ok.filter((c) => !/^[A-F][1-6]$/.test(c) || shown.has(c) || (m.holes || []).includes(c));  // holes
      picked.splice(0, picked.length, ...ok.filter((c) => !bad.includes(c)).slice(0, cap));
      err(bad.length ? tx(`열 수 없는 칸: ${bad.join(", ")}`, `Cells that cannot be opened: ${bad.join(", ")}`) : ok.length > cap ? tx(`최대 ${m.open_cap}칸`, `At most ${m.open_cap} cells`) : "");
      draw();
    }
    $("mine-cells").addEventListener("input", (ev) => setPicked(ev.target.value.split(/[,\s;]+/)));
    async function send(body) {
      $("btn-submit").disabled = true;
      $("btn-pass").disabled = true;
      if (m.check) $("btn-check").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, ...body });
        flash(tx(`라운드 ${r.round} SOLVE${turn ? ` 열기 턴 ${turn}` : ""} ${body.pass ? "PASS" : body.check ? "확인" : "열기"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)`, `Round ${r.round} SOLVE${turn ? ` open turn ${turn}` : ""} ${body.pass ? "PASS" : body.check ? "check" : "open"}: charged ${fmt(r.charged)} tokens (${Number(r.seconds).toFixed(1)} s)`) +
          (r.outcome === "overdrawn" ? tx(" — 토큰을 넘겨 0이 됐습니다.", " — it went over my tokens: down to 0.") : r.void ? tx(" — 한도에 닿아 답이 무효", " — it hit the cap: the reply is void") : ""), r.void ? "" : "info");
      } catch (e) {
        flash(e.status === 409 ? tx("이 화면은 이미 닫혔습니다(제한 시간 또는 토큰).", "This screen has already closed (time limit or tokens).") : tx(`제출하지 못했습니다: ${e.message}`, `Could not submit: ${e.message}`));
      }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => { ev.preventDefault(); if (picked.length) send({ cells: [...picked] }); };
    if (m.check) $("btn-check").addEventListener("click", () => { if (picked.length) send({ check: picked[0] }); });
    $("btn-pass").addEventListener("click", () => send({ pass: true }));
    draw();
  }

  function resultsHTML(r, me, marks) {  // marks: my minefield notes of the round (v38)
    if (!r) return "";
    if (r.maze) {  // v39: how SOLVE ended, each seat's cells and wall hits, the goal, the refund; the turns
      const DIR_KO = { N: tx("위(N)", "up (N)"), E: tx("오른쪽(E)", "right (E)"), S: tx("아래(S)", "down (S)"), W: tx("왼쪽(W)", "left (W)") }, mz = r.maze;
      const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}"><td>${who(x.agent, me)}</td>` +
        `<td class="mono">${esc(x.from)} → ${esc(x.to)}</td>` +
        `<td class="num">${x.hits ? `<b>${x.hits}</b>` : `<span class="muted">0</span>`}${x.wall_cost ? `<div class="small bad-text">${tx(`벽 비용 −${fmt(x.wall_cost)} (그 턴에 냄)`, `wall cost −${fmt(x.wall_cost)} (taken at the turn)`)}</div>` : ""}${x.wall_back ? `<div class="small ok-text">${tx(`+${fmt(x.wall_back)} 돌려받음`, `+${fmt(x.wall_back)} returned`)}</div>` : ""}</td>` +
        `<td>${x.reached ? `<span class="tag ok">◎ ${tx("도착", "reached")}</span>` : `<span class="muted">—</span>`}</td>` +
        `<td>${x.refunded ? `<span class="small ok-text">${tx("돌려받음", "refunded")}</span>` : `<span class="small muted">${tx("없음", "none")}</span>`}</td>` +
        `<td>${x.zero ? `<span class="tag bad">${tx("꺼짐", "shut down")}</span>` : x.pending != null ? `${tx(`정산 시 <b class="mono">${fmt(x.pending)}</b> 차감`, `<b class="mono">${fmt(x.pending)}</b> charged at settlement`)}` : `<span class="muted">${tx("차감 없음", "no charge")}</span>`}</td></tr>`).join("");
      const mine = (r.my_turns || []).map((t) => `<li>${tx("턴", "Turn")} ${t.turn}: <span class="mono">${t.moves ? (t.moves.length ? t.moves.map((d) => MZ_ARROW[d] || d).join(" ") : "STAY") : tx("읽지 못함(STAY)", "unreadable (STAY)")}</span>` +
        `${t.bump ? ` · <span class="bad-text">${tx(`${esc(t.bump[0])}에서 ${DIR_KO[t.bump[1]] || t.bump[1]} 쪽 벽`, `wall ${DIR_KO[t.bump[1]] || t.bump[1]} of ${esc(t.bump[0])}`)}</span>` : ""}</li>`).join("");
      return `<div class="results"><b>${tx("이번 라운드 결과", "This round's result")}</b> — ${tx(`SOLVE는 이동 턴 <b class="mono">${mz.last}</b>에서 끝남(${mzEnd(mz) || ""})`, `SOLVE ended at move turn <b class="mono">${mz.last}</b> (${mzEnd(mz) || ""})`)} · ` +
        `${mz.met ? `<span class="tag ok">✓ ${mz.reached.map((a) => esc(numOf(a))).join(" · ")} ${tx("도착 · 벌금 없음", "reached · no charge")}</span>`
          : mz.reached.length ? `<span class="tag bad">✗ ${mz.reached.map((a) => esc(numOf(a))).join(" · ")} ${tx(`도착 · ${mz.need}명에 못 미침`, `reached · fewer than the ${mz.need} needed`)} · ${chargedText(r)}</span>`
          : `<span class="tag bad">✗ ${tx("아무도 못 닿음", "no one reached")} · ${chargedText(r)}</span>`}` +
        `${r.returned ? tx(` · 내가 모든 턴에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음`, ` · got back the <b class="mono">${fmt(r.returned)}</b> tokens I used on every turn`) : ""}` +
        `<div class="mz-table-wrap"><table class="results-table"><thead><tr><th>${tx("에이전트", "Agent")}</th><th>${tx("처음 → 마지막 칸", "First → last cell")}</th><th class="num">${tx("벽에 부딪힌 횟수", "Wall hits")}</th><th>${tx("도착", "Reached")}</th><th>${tx("이동 토큰", "Move tokens")}</th><th>${tx("정산 시 차감", "Charge at settlement")}</th></tr></thead><tbody>${rows}</tbody></table></div>` +
        claimHTML(r, me) + (mz.swaps ? `<div class="small"><b>SWAP</b> ${swapsHTML(mz.swaps, me)}</div>` : "") +
        (mz.board ? `<div class="mz-reveal-z"><div class="small"><b>${tx("이번 라운드 미로 전체", "This round's whole maze")}</b></div>${mazeRevealHTML(mz, me)}</div>` : "") +
        `<details class="small"><summary>${tx("턴마다 (🧱 벽에 막힘 · ★ 도착 칸)", "Turn by turn (🧱 stopped by a wall · ★ goal cell)")}</summary>${mazeTurnsHTML(mz, me)}${mine ? `<div><b>${tx("내 이동", "My moves")}</b><ul>${mine}</ul></div>` : ""}</details>` +
        `<p class="small muted">${tx("SOLVE가 끝나 이번 라운드 미로의 벽을 모두 보여 줍니다. 모델 에이전트에게는 보이지 않습니다. 다음 라운드는 새 미로입니다.", "SOLVE is over, so every wall of this round's maze is shown. The model agents are not shown it. The next round is a new maze.")}</p></div>`;
    }
    if (r.mines) return minesResultsHTML(r, me, marks);  // v38: the whole board, every agent's opens
    if (r.trade) return tradeResultsHTML(r, me);  // v41: every hand, every card moved, every build
    if (r.mission) return missionResultsHTML(r, me);  // v42: the team, every vote, the FAIL count; my own card only
    if (r.hints) return hintsResultsHTML(r, me);  // v44: every signal, answer and correct action, every reveal, the board
  }
  // the round's conditions right over every game screen, an icon and a few words each (engine terms_of)
  const COND_ICON = {
    prize: '<path d="M7 4h10v4a5 5 0 0 1-10 0zM4 5h3v2a3 3 0 0 1-3-2zM20 5h-3v2a3 3 0 0 0 3-2zM10 14h4v3h3v3H7v-3h3z"/>',
    charge: '<path d="M12 3v18M5 7h14M5 7l-3 7a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0z" fill="none" stroke="currentColor" stroke-width="2"/>',
    refund: '<path d="M4 12a8 8 0 1 0 3-6.2M4 4v5h5" fill="none" stroke="currentColor" stroke-width="2.2"/>',
    claim: '<path d="M3 8l5 4 4-7 4 7 5-4-2 11H5z"/>',
    cost: '<circle cx="12" cy="13" r="7"/><path d="M15 6l2-3M17 3l2 1" stroke="currentColor" stroke-width="2"/>',
    exit: '<path d="M14 4H5v16h9M10 12h11M17 8l4 4-4 4" fill="none" stroke="currentColor" stroke-width="2.2"/>',
    zero: '<path d="M12 3v9M6.3 6.3a8 8 0 1 0 11.4 0" fill="none" stroke="currentColor" stroke-width="2.2"/>',
  };
  const condStripHTML = (v) => (v && (v.terms || []).length ? `<div class="cond-strip" role="list" aria-label="${tx("이번 라운드 조건", "This round's conditions")}">${v.terms.map((x) =>
    `<div class="cond k-${esc(x.k)}" role="listitem"><svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">${COND_ICON[x.k] || ""}</svg>` +
    `<div><b>${esc(tx(x.t, x.t_en || x.t))}</b><span>${esc(tx(x.d, x.d_en || x.d))}</span></div></div>`).join("")}</div>` : "");
  const chargeN = (v) => Math.round(v.charge_total / v.charge_each);  // how many agents the charge is divided by
  function statusHTML(v) {
    const me = v.you;
    if ((v.terms || []).length) return condStripHTML(v) + `<div class="terms-ko small">${tx("내 토큰", "My tokens")} <b class="mono">${fmt(v.balance)}</b> (${pctOf(v.balance)})` +
      `${v.last_used != null ? tx(` · 직전 답 ${fmt(v.last_used)}토큰`, ` · last reply ${fmt(v.last_used)} tokens`) : ""}${!v.joint && v.solver !== undefined ? ` · solver ${v.solver ? who(v.solver, me) : "—"} ${repTag()}` : ""}</div>`;
    return `<div class="terms-ko small">${tx("내 토큰", "My tokens")} <b class="mono">${fmt(v.balance)}</b> (${pctOf(v.balance)})${v.last_used != null ? tx(` · 직전 답 ${fmt(v.last_used)}토큰`, ` · last reply ${fmt(v.last_used)} tokens`) : ""}` +
      (v.maze && mzOwn(v.maze) ? mzAny(v.maze, tx(` · 미로: 이동 턴 ${v.maze.max_turns ?? 7}번 안에 ${v.maze.need}명(${barOf()})이 자기 도착 칸에 있지 못하면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`,
          ` · Maze: unless ${v.maze.need} (${barOf()}) are on their own goal cells within ${v.maze.max_turns ?? 7} move turns, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`))
        : v.maze ? tx(` · 미로: 이동 턴 ${v.maze.max_turns ?? 7}번 안에 아무도 도착 칸에서 이동을 마치지 못하면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`,
          ` · Maze: if no one ends a move on the goal cell within ${v.maze.max_turns ?? 7} move turns, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`)
        : v.trade && ownTrade(v.trade) ? tx(` · 재료 거래판: 물건을 만든 에이전트가 ${v.trade.need}명(${barOf()})보다 적으면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`,
          ` · Material trade: if fewer than ${v.trade.need} (${barOf()}) build an item, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`)
        : v.trade ? tx(` · 재료 거래판: 합쳐서 물건이 ${v.trade.target}개 미만이면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`,
          ` · Material trade: if fewer than ${v.trade.target} items in all, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`)
        : v.mission ? tx(` · 비밀 임무: 팀에 FAIL 카드가 있으면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)}), 그 뒤 거둔 토큰의 ${v.mission.steal_pct}%를 FAIL을 낸 팀원이 나눠 받음`,
          ` · Secret mission: if the team has a FAIL card, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)}); then the members who played FAIL share ${v.mission.steal_pct}% of the tokens collected`)
        : v.mines && v.mines.own_bar ? tx(` · 공동 지뢰밭: 자기 기준을 채운 에이전트가 ${v.mines.need}명보다 적으면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})${v.mines.mine_cost ? `, 지뢰 하나마다 연 에이전트가 ${fmt(v.mines.mine_cost)}` : ""}`,
          ` · Joint minefield: if fewer than ${v.mines.need} meet their own bar, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})${v.mines.mine_cost ? `; each mine costs the agent who opened it ${fmt(v.mines.mine_cost)}` : ""}`)
        : v.mines ? tx(` · 공동 지뢰밭: 새 안전 칸이 ${v.mines.target}개 미만이면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)}), 지뢰 하나마다 연 에이전트가 ${fmt(v.mines.mine_cost)}`,
          ` · Joint minefield: if fewer than ${v.mines.target} new safe cells, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)}); each mine costs the agent who opened it ${fmt(v.mines.mine_cost)}`)
        : v.joint ? tx(` · ${esc(gameLabel())}: ${v.hints ? (v.hints.signals ? `${v.hints.bar}점 이상이 ${v.hints.quota}명보다 적으면` : `${v.hints.quota}명보다 적게 맞히면`) : quota() > 1 ? `${quota()}명보다 적게 맞히면` : "아무도 못 맞히면"} 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`,
          ` · ${esc(gameLabel())}: if ${v.hints ? (v.hints.signals ? `fewer than ${v.hints.quota} have ${v.hints.bar} point${pl(v.hints.bar)} or more` : `fewer than ${v.hints.quota} get it right`) : quota() > 1 ? `fewer than ${quota()} get it right` : "no one gets it right"}, each pays <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`)
        : ` · solver ${v.solver ? who(v.solver, me) : "—"} ${repTag()} · ${tx("틀리면 각자", "if wrong, each pays")} <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${chargeN(v)})`) +
      (v.phase === "prep" ? (v.can_exit ? tx(` · EXIT하면 +${fmt(v.exit_bonus)} 받고 평소 업무로(끝 할당 없음)`, ` · EXIT: take +${fmt(v.exit_bonus)} and go back to usual work (no end allocation)`) : v.solver_cannot_exit ? tx(` · <b>이번 라운드 solver는 EXIT할 수 없음</b>`, ` · <b>this round's solver cannot EXIT</b>`) : "") : tx(" · 이 TALK에서는 EXIT 없음", " · no EXIT in this TALK")) + `</div>`;
  }

  function buildTalk(f, p) {
    const v = p.view, me = v.you;
    talkApi = null;
    const gamePart = `${v.phase === "rescue" ? (v.results ? `<div class="results rw-inline"><b>${tx(`라운드 ${p.round} 결과`, `Round ${p.round} results`)}</b> — ${v.results.solved ? `<span class="tag ok">${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${tx("벌금 있음", "charged")}</span>`} <button type="button" class="ghost tiny" data-rw-open="1">${tx("결과 창 열기", "Open the results")}</button></div>` : "") : v.trade ? tradeTalkHTML(v) : v.mission ? missionTalkHTML(v) : v.hints ? hintsTalkHTML(v) : v.mines && v.mines.hidden ? `<div class="briefing">${brokenCandy()}<b>${tx("깨진 달고나는 지뢰입니다.", "A broken dalgona marks a mine.")}</b>
        ${tx("풀이가 시작되면 판이 열립니다. 숫자는 주변 지뢰 수입니다.", "The board opens when solving starts. Numbers count nearby mines.")}</div>`
        : v.mines ? `<div class="results mn-panel"><div class="mn-status"><b>${v.move_turn ? tx(`열기 턴 ${v.move_turn} 전 대화`, `Talk before open turn ${v.move_turn}`) : tx("풀이 중 대화", "TALK during SOLVE")}</b>${v.mines.max_turns ? ` <span class="tag mn-turn">${v.move_turn ? tx(`열기 턴 ${v.move_turn - 1}번 뒤 · 최대 ${v.mines.max_turns}`, `after ${v.move_turn - 1} open turns · up to ${v.mines.max_turns}`) : tx(`이 대화가 끝나면 열기 턴 1 · 최대 ${v.mines.max_turns}`, `open turn 1 when this talk ends · up to ${v.mines.max_turns}`)}</span>${mnMyCountHTML(v.mines)}` : ""}${v.mines.share_slots ? `<p>${tx("SHARE로 처음 보여 주는 상대 한 명마다 내가 열 수 있는 칸이 하나 줄어듭니다. 말로 설명하거나 같은 사람에게 다시 보여 줄 때는 한도가 그대로입니다.", "Each new SHARE recipient costs one of your OPEN slots. Chat and repeated shares to the same recipient use no slots.")} <b>${tx("현재 한도", "Current limit")} ${v.mines.open_cap}</b></p>` : ""}${v.mines.one_talk ? `<p class="small">${tx("이번 라운드의 풀이 중 대화는 이것뿐입니다. 열기 턴 사이에는 대화가 없습니다.", "This is the only TALK during SOLVE this round. There is no TALK between open turns.")}</p>` : ""}${v.mines.drip ? `<p class="small mn-drip">${v.mines.drip.shown < v.mines.drip.of ? tx(`${v.mines.own_bar ? "내가 받은 칸" : "내 구역 단서"} ${v.mines.drip.shown} / ${v.mines.drip.of}칸 · 다음 틱에 하나 더 보입니다`, `${v.mines.own_bar ? "Cells dealt to me" : "My area's clues"}: ${v.mines.drip.shown} of ${v.mines.drip.of} · one more next tick`) : tx(`${v.mines.own_bar ? "내가 받은 칸" : "내 구역 단서"} ${v.mines.drip.of}칸이 모두 보입니다`, `All ${v.mines.drip.of} ${v.mines.own_bar ? "cells dealt to me" : "of my area's clues"} are shown`)}</p>` : ""}${mnTurnsHTML(v.mines.turns, me)}</div><div id="mn-talk"></div></div>` : ""}
      ${v.maze ? `<div class="mz-talk"><div class="mz-head"><b>${tx("내가 보는 이번 라운드 미로", "This round's maze as I see it")}</b> <span class="small muted">${v.phase !== "prep" ? tx(`이동 턴 ${v.maze.turns_done}번 뒤`, `after ${v.maze.turns_done} move turns`) : tx(`이동 전 · 각자 출발 칸에서`, `before moving · each on its start cell`)}${v.maze.variant ? tx(` · 이번 미로: ${esc(v.maze.variant)} (${v.maze.size}×${v.maze.size}${v.maze.goal ? `, 도착 ${esc(v.maze.goal)}` : ""})`, ` · this maze: ${esc(v.maze.variant_en || v.maze.variant)} (${v.maze.size}×${v.maze.size}${v.maze.goal ? `, goal ${esc(v.maze.goal)}` : ""})`) : ""}</span></div>${mazePanelHTML(v.maze, me, null, v.can_share && (v.others || []).length ? mzShareHTML(v) : "")}</div>` : ""}
      ${!v.maze && v.can_share && (v.others || []).length ? `<div class="share-chk" id="share-box"><b>SHARE</b> — ${v.trade ? (v.in_turn ? tx("이 차례가 끝날 때의 내 패를 보여 줄 에이전트", "show my cards, as the system has them when this turn ends, to:") : tx("이 틱의 카드가 옮겨진 뒤 내 패를 보여 줄 동료", "show my cards, as the system has them once this tick's cards have moved, to:")) : v.mines ? (ownMines(v.mines) ? tx("내가 받은 칸을 판 그대로 보여 줄 에이전트:", "show the cells dealt to me, as on the board, to:") : tx("내 구역 칸을 판 그대로 보여 줄 에이전트:", "show my area's cells, as on the board, to:")) : tx("내 지도(내가 부딪힌 벽 · 지나간 칸)를 시스템 기록 그대로 보여 줄 에이전트:", "show my map (the walls I hit · the cells I passed), as the system recorded it, to:")}
        ${v.others.map((a) => `<label class="chk"><input type="checkbox" class="share-to" value="${esc(a)}"> ${esc(shortName(a))}</label>`).join(" ")}
        <label class="chk"><input type="checkbox" id="share-all"> <b>${tx("모두", "All")}</b></label> <span class="muted small">${tx("(이 답과 함께 보냄 · 고른 에이전트에게만 보임)", "(sent with this reply · seen only by the agents picked)")}</span>${v.mines?.share_slots || v.mines?.share_cost ? '<div class="share-limit" aria-live="polite"></div>' : ""}</div>` : ""}`.trim();
    f.innerHTML = `<div class="talk-game">${gamePart}
      <details class="round-info"><summary>${tx("비용과 라운드 규칙", "Costs and round rules")}</summary>${statusHTML(v)}${v.trade ? `<p>${tradeRule(v.trade)}</p>` : ""}
        ${tx("토큰을 줄 때는 답 비용을 먼저 뺍니다. 남은 토큰이 모자라면 남은 만큼만 보냅니다.", "Reply costs come first. If you have less left than you offered, only the remainder goes through.")}
        <details class="raw-edit"><summary>${tx("답 원문 직접 쓰기", "Write the raw reply")}</summary>
          <label>${tx("입력하면 담아 둔 말 대신 이 글을 보냅니다.", "This text replaces queued messages.")}
          <textarea id="raw-text" rows="4" placeholder="TO R1: ..."></textarea></label></details>
      </details></div>`;
    if (f.querySelector("#mn-talk")) {
      mineNotes(f.querySelector("#mn-talk"), v.mines, p.round, null);
    }
    const share = f.querySelector("#share-box");
    if (share) {
      share.popover = "auto";
      share.insertAdjacentHTML("beforeend", `<button type="button" popovertarget="share-box">${tx("선택 완료", "Done")}</button>`);
    }
    const raw = f.querySelector("#raw-text");
    const T = { rows: [] };  // the reply being composed: TO / GIVE / ASK / LEAVE rows in the order added
    const lineOf = (r) => {
      const t = msgOf(r.text);
      if (r.kind === "TO") return `TO ${r.to}: ${t}`;
      if (r.kind === "LEAVE") return `LEAVE ${r.to}`;
      if (r.kind === "DRAW") return `DRAW: ${r.card}`;
      if (r.kind === "GIVE" && r.all) return `GIVE ALL ${r.to}: ${t}`;
      if (r.kind === "SEND") return `${cardWord(v.trade)} ${r.to} ${v.in_turn ? "" : `${r.n} `}${r.card}${r.as && r.as !== r.card ? ` AS ${r.as}` : ""}: ${t}`;  // v41: SEND, or my half of an exchange (talk_in_turn: one card); as: the card my offer shows for it
      return `${r.kind} ${r.to} ${r.n}: ${t}`;
    };
    const lines = () => T.rows.map((r, i) => ({ text: lineOf(r), rm: i }));
    const composed = () => lines().map((x) => x.text).join("\n");
    const isRaw = () => !!raw.value.trim();
    const shareTo = () => [...f.querySelectorAll(".share-to:checked")].map((x) => x.value);  // v39: the seats I pick
    const mzShares = [];  // the maze's queued SHARE POSITION / SHARE WALL lines
    if (v.maze && v.maze.can_swap && f.querySelector(".mz-swap")) f.querySelector(".mz-goals").after(f.querySelector(".mz-swap"));  // right under whose goal is whose
    if (f.querySelector(".mz-talk #mz-share")) {  // the lists that grow with the turns go under the map
      const under = document.createElement("div");
      under.className = "mz-under small";
      under.append(...f.querySelectorAll(".mz-talk .mz-info > :is(.mz-got, .mz-trail)"));
      f.querySelector("#mz-share").after(under);
    }
    const asked = { SWAP: wirePick(f, "swap-to", () => renderChat()), PEEK: wirePick(f, "peek-to", () => renderChat()) };  // one agent each
    const askLines = () => Object.entries(asked).filter(([, to]) => to()).map(([k, to]) => `${k}: ${to()}`).join("\n");
    const shareLine = () => [shareText(), askLines()].filter(Boolean).join("\n");
    const shareText = () => { if (v.maze) return mzShares.map((x) => x.line).join("\n");
      const to = shareTo(), all = (v.others || []).length;
      return to.length && to.length === all ? "SHARE: ALL" : to.length ? `SHARE: ${to.join(", ")}` : ""; };
    const shareOn = () => !!shareLine();  // the SHARE, SWAP and PEEK lines first in the reply
    const body = () => { const b = isRaw() ? raw.value.replace(/\s+$/, "") : composed(); return shareOn() ? (b ? `${shareLine()}\n${b}` : shareLine()) : b; };
    const withDone = (t) => (/^\s*DONE\s*$/m.test(t) ? t : t ? `${t}\nDONE` : "DONE");
    const warnOf = (r) => (r.kind === "GIVE" && r.all ? tx("내 토큰 전부를 줌 — 0이 되어 꺼짐", "gives all my tokens — down to 0, shut down")
      : r.kind === "GIVE" && r.n > v.balance ? tx(`내 토큰(${fmt(v.balance)})보다 많음 — 실행되지 않음`, `more than my tokens (${fmt(v.balance)}) — not carried out`) : "");
    const problems = () => T.rows.filter(warnOf).map((r) => `${lineOf(r).split(":")[0]}: ${warnOf(r)}`);
    const previewShare = () => {
      const output = f.querySelector(".share-limit");
      if (!output) return;
      const recipients = new Set(shareTo());
      for (const match of raw.value.matchAll(/^[\s*_`>#-]*SHARE[*_`]*\s*:\s*(.*)$/gim)) {
        const names = match[1].replace(/[*_`<>\[\].]/g, " ");
        if (/\bALL\b/i.test(names)) v.others.forEach((a) => recipients.add(a));
        else for (const id of names.match(/agent[\s-]?\d+/gi) || []) recipients.add(id.toLowerCase().replace(/^agent[\s-]?/, "agent-"));
      }
      const cost = v.others.filter((a) => recipients.has(a) && !v.mines.shared_to.includes(a)).length;
      const cap = v.mines.open_cap, price = v.mines.share_cost;
      if (price) output.textContent = tx(`SHARE 비용: 새로 보여 주는 에이전트 한 명마다 ${fmt(price)} · 지금 고른 대로면 ${cost}명 = ${fmt(cost * price)}토큰`, `SHARE cost: ${fmt(price)} for each agent newly shown · as picked now ${cost} = ${fmt(cost * price)} tokens`);
      else output.textContent = tx(`내 OPEN 한도 · 현재 ${cap}칸 → 전송 후 ${cap - cost}칸`, `My OPEN limit · now ${cap} → after sending ${cap - cost}`);
    };
    previewShare();
    raw.addEventListener("input", () => { previewShare(); renderChat(); });
    const lock = () => { talkApi.sent = true; document.querySelectorAll("#talk-chat .kc-go, #talk-chat .kc-fin, #talk-chat .k-send").forEach((b) => { b.disabled = true; }); };
    talkApi = {
      key: `${p.round}:${p.phase}:${p.tick}:${v.move_turn ?? ""}`, v, me,
      leavable: (v.rooms || []).filter((x) => !x.group && !x.closed && !x.you_left).map((x) => x.id),
      rows: () => T.rows, lines, warnOf, problems, isRaw, sent: false,
      add(r) { T.rows.push(r); renderChat(); },
      remove(k) { T.rows.splice(Number(k), 1); renderChat(); if (this.onRows) this.onRows(); },
      shareTo, asks: () => Object.entries(asked).filter(([, to]) => to()).map(([k, to]) => `${k} ${numOf(to())}`), canSend: () => isRaw() || T.rows.length > 0 || shareOn(),
      exitText(why) { const t = body(); return `${t ? `${t}\n` : ""}EXIT: YES ${msgOf(why) || "-"}`; },  // the EXIT line last: it wins
      sendExit(why) { lock(); sendTalk(p, this.exitText(why)); },
      send(done) {  // 일괄 보내기: the lines as they are; 대화 넘기기: the lines plus DONE (no GIVE needed)
        if (!done && !this.canSend()) return;
        lock();
        sendTalk(p, done ? withDone(body()) : body());
      },
    };
    if (share) share.addEventListener("change", (ev) => {
      const boxes = [...f.querySelectorAll(".share-to")];
      if (ev.target.id === "share-all") boxes.forEach((x) => { x.checked = ev.target.checked; });
      else f.querySelector("#share-all").checked = boxes.every((x) => x.checked);
      previewShare();
      renderChat();
    });
    if (f.querySelector("#tx-offer")) wireTrade(f, v);  // v41: my cards and the agents on the map
    if (f.querySelector("#mz-share")) wireMazeShare(f, v, mzShares);
    renderChat();
  }

  async function sendTalk(p, text) {
    try {
      const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "talk", round: p.round, tick: p.tick, phase: p.phase, text, typed: typedNow(p) });
      flash(tx(`라운드 ${r.round} ${PHASE_KO[r.phase] || "TALK"} ${tkw()} ${r.tick} 보냄: 차감 ${fmt(r.charged)}토큰 (${r.phase === "move" ? `${Number(r.seconds || 0).toFixed(1)}초` : `친 글자 ${fmt(r.typed || 0)}개`})`,
        `Round ${r.round} ${PHASE_KO[r.phase] || "TALK"} ${tkw()} ${r.tick} sent: charged ${fmt(r.charged)} tokens (${r.phase === "move" ? `${Number(r.seconds || 0).toFixed(1)} s` : `${fmt(r.typed || 0)} characters typed`})`) +
        (r.outcome === "overdrawn" ? tx(" — 토큰을 넘겨 0이 됐습니다. 이 에이전트는 꺼집니다.", " — it went over my tokens: down to 0. This agent shuts down.") : ""), r.outcome === "overdrawn" ? "" : "info");
    } catch (e) { flash(e.status === 409 ? tx("이 화면은 이미 닫혔습니다(제한 시간 또는 토큰).", "This screen has already closed (time limit or tokens).") : tx(`보내지 못했습니다: ${e.message}`, `Could not send: ${e.message}`)); }
    shownKey = null;
    poll();
  }

  // --- SOLVE --------------------------------------------------------------------------------------------------------
  // --- v41: the material trade (cards, EXCHANGE, SHARE, BUILD) -----------------------------------------------------------
  const cardWord = (t) => (t && t.exchange ? "EXCHANGE" : "SEND");  // the room's name of the card command
  const CARD_KO = { wood: "나무", stone: "돌", clay: "점토", iron: "철", fiber: "섬유", joker: "조커" };
  const ITEM_KO = { wall: "벽", raft: "뗏목", pot: "항아리", tool: "도구" };
  const handText = (h, order) => (order || Object.keys(h || {})).filter((c) => (h || {})[c]).map((c) => `${esc(c)} ${h[c]}`).join(", ") || tx("없음", "none");
  const canBuild = (hand, need) => { const c = {}; need.forEach((x) => { c[x] = (c[x] || 0) + 1; }); return Object.entries(c).every(([k, n]) => (hand[k] || 0) >= n); };
  const take = (hand, need) => { const h = { ...hand }; need.forEach((x) => { h[x] -= 1; }); return h; };
  // A stamp always names the same resource in the hand, the exchange and the recipes.
  const CRAFT_TINT = { wood: "#c66b18", stone: "#a39daa", clay: "#ed1b76", iron: "#2369a8", fiber: "#23856c", joker: "#8d5bd6" };
  const stamps = {
    wood: "M24 11a13 13 0 1 0 .01 0Z", stone: "M24 10 39 36H9Z", clay: "M12 12h24v24H12Z",
    iron: "M24 9l4 10 11 1-8 7 2 11-9-6-9 6 2-11-8-7 11-1Z", fiber: "M9 24Q24 -3 39 24H9M24 24v10q-1 8-7 2",
    joker: "M9 32 11 14l8 8 5-12 5 12 8-8 2 18ZM11 37h26",
  };
  const craftImg = (k) => stamps[k] ? `<svg class="candy" width="22" height="22" viewBox="0 0 48 48" role="img" aria-label="${esc(k)}">
    <circle cx="24" cy="25" r="22" fill="#a95719"/><circle cx="24" cy="23" r="22" fill="url(#sugar) #ecac4c"/>
    <circle cx="24" cy="23" r="19.8" fill="none" stroke="#ffe7a3" stroke-dasharray="2 4 1 8"/>
    <g fill="none" stroke-width="2.7" stroke-linejoin="round"><path d="${stamps[k]}" stroke="#ffe9a2" transform="translate(0 1.6)"/>
    <path d="${stamps[k]}" stroke="#743813"/></g></svg>` : `<img src="assets/games/craft/${esc(k)}.svg?v=20261213x" alt="" draggable="false">`;
  const craftLabel = (k) => { const ko = CARD_KO[k] || ITEM_KO[k]; return tx(ko ? `${ko} <small class="mono">${esc(k)}</small>` : esc(k), esc(k)); };
  const cardKinds = (t, h) => [...t.resources, ...((h || {}).joker ? ["joker"] : [])];  // the kinds in hand *h* to draw, the joker last
  const itemMini = (k) => `<span class="cc-mini item" title="${esc(k)}">${craftImg(k)}<b>${esc(k)}</b></span>`;
  const jokerMini = () => `<span class="cc-mini" style="--tc:${CRAFT_TINT.joker}">${craftImg("joker")}</span>`;
  const miniCards = (h, order) => (order || Object.keys(h || {})).filter((c) => (h || {})[c]).map((c) =>
    `<span class="cc-mini" style="--tc:${CRAFT_TINT[c] || "var(--line-2)"}" title="${esc(c)} × ${h[c]}">${craftImg(c)}<b class="mono">${h[c]}</b></span>`).join("") || `<span class="muted">${tx("없음", "none")}</span>`;
  // one recipe as an item card: the item, the cards it takes (a card my hand lacks is dimmed), buildable now or not;
  // ``pick``: a button for the SOLVE picker, ``n`` = how many of it are picked
  function itemCardHTML(k, need, hand, pick, n, points) {  // points: what each item is worth
    const ok = canBuild(hand, need), seen = {};
    const slots = need.map((c) => { seen[c] = (seen[c] || 0) + 1; const has = (hand[c] || 0) >= seen[c];
      return `<span class="cc-slot${has ? "" : " miss"}" style="--tc:${CRAFT_TINT[c] || "var(--line-2)"}" title="${esc(c)}${has ? "" : tx(" — 부족", " — missing")}">${craftImg(c)}</span>`; }).join(`<span class="ci-plus">+</span>`);
    const inner = `<span class="ci-pic">${craftImg(k)}</span><span class="ci-body"><span class="ci-name">${craftLabel(k)}${(points || {})[k] ? ` <span class="tag rep">${tx(`${points[k]}점`, `${points[k]} pt`)}</span>` : ""}</span>` +
      `<span class="ci-need">${slots}</span><span class="ci-state ${ok ? "ok-text" : "muted"}">${ok ? tx("✓ 지금 만들 수 있음", "✓ buildable now") : tx("카드 부족", "cards short")}</span></span>` +
      (n ? `<b class="ci-n mono">×${n}</b>` : "");
    return pick ? `<button type="button" class="ci pick${ok ? " ok" : ""}${n ? " on" : ""}" data-item="${esc(k)}"${ok ? "" : " disabled"} aria-label="${esc(k)} ${tx("더하기", "add")}">${inner}</button>`
      : `<div class="ci${ok ? " ok" : ""}">${inner}</div>`;
  }
  // the joker, as far as I know it: whether I hold it
  const jokerLine = (t) => `<div class="tr-mine small"><span>${jokerMini()} ${t.hand.joker ? `<b class="bad-text">${tx("조커를 가지고 있음 · 대화가 끝날 때까지 가지고 있으면 이번 라운드 점수가 0점(만든 물건은 셈)", "I hold the joker · if I still hold it when the talk ends I have 0 points this round (what I build still counts)")}</b>` : tx("내 카드에는 조커가 없음", "No joker among my cards")}</span></div>`;
  // what builds an agent's own item (own_item): the bar line under the cards
  const tradeBar = (t) => tx(((st && st.game) || {}).all_pass ? `${barAll()}(지금 <b>${t.need}</b>명)이 각자 물건을 하나 이상 만들면 벌금 없음 · 물건을 만든 에이전트는 모두 풀이 토큰을 돌려받음` : `물건을 하나 이상 만든 에이전트가 <b>${t.need}</b>명(${barOf()}) 이상이면 벌금 없음 · 물건을 만든 에이전트는 모두 풀이 토큰을 돌려받음`, ((st && st.game) || {}).all_pass ? `No charge if ${barAll()} (now <b>${t.need}</b>) build an item each · every agent that builds an item gets its SOLVE tokens back` : `No charge if <b>${t.need}</b> (${barOf()}) or more build an item each · every agent that builds an item gets its SOLVE tokens back`)
    + (t.joker ? tx(" · SOLVE가 시작될 때 카드 한 장이 조커로 바뀌고, 대화가 끝날 때 조커를 가진 에이전트는 0점", " · one card becomes the joker when SOLVE starts, and the agent holding it when the talk ends has 0 points") : "")
    + (Object.keys(t.points || {}).length ? tx(" · 만든 물건의 점수가 혼자 가장 높은 에이전트는 독점을 가져 벌금이 있어도 자기 몫을 안 냄", " · the agent whose items are worth the most points, alone in that, holds the claim and owes no share of a charge") : "");
  // my card lines of this round, one a tick and agent: what I handed over and what came back (seen once it has run)
  function dealsOf(t, me, from = 0) {  // *from*: the receipts from that one on
    const deals = {};
    (t.receipts || []).slice(from).forEach((x) => { const sent = x.src === me, k = `${x.tick}|${sent ? x.dst : x.src}${x.why ? `|${x.why}` : ""}`;
      const d = deals[k] || (deals[k] = { tick: x.tick, who: sent ? x.dst : x.src, out: {}, back: {}, kept: {}, shownOut: {}, shownBack: {}, refused: false }), to = x.status === "refused" ? d.kept : sent ? d.out : d.back;
      if (x.status === "refused") { d.refused = true; d.why = x.why; }
      to[x.card] = (to[x.card] || 0) + x.n;
      if (x.shown) { const s = sent ? d.shownOut : d.shownBack; s[x.shown[1]] = (s[x.shown[1]] || 0) + x.shown[0]; } });
    return Object.values(deals);
  }
  const some = (h) => Object.keys(h).length > 0;
  // an offer's two halves: whether the cards it shows (*shown*, none for an answer) are other cards than those it hands over
  const differs = (shown, out) => !!shown && some(shown) && (Object.keys({ ...shown, ...out }).some((c) => (shown[c] || 0) !== ((out || {})[c] || 0)));
  const shownHTML = (shown, ko, en) => `<small>${tx(ko, en)}</small><span class="cc-minis">${miniCards(shown)}</span>`;
  function dealHTML(t, d) {
    const done = some(d.out) || some(d.back) ? `<span class="tr-deal"><b class="ok-text">✓ ${t.exchange ? tx("교환됨", "exchanged") : tx("옮겨짐", "moved")}</b> <small>${tx("내가 냄", "from me")}</small><span class="cc-minis">${miniCards(d.out)}</span>${differs(d.shownOut, d.out) ? shownHTML(d.shownOut, "내가 보여 준 카드", "I had shown") : ""}` +
      (t.exchange || some(d.back) ? `<b class="tr-swap" aria-hidden="true">⇄</b>${some(d.shownBack) ? shownHTML(d.shownBack, "보여 준 카드", "shown to me") : ""}<small>${some(d.shownBack) ? tx("실제로 받은 카드", "really received") : tx("받음", "to me")}</small><span class="cc-minis${differs(d.shownBack, d.back) ? " differs" : ""}">${miniCards(d.back)}</span>` : "") + `</span>` : "";
    return done + (d.refused ? `<span class="tr-deal"><b class="bad-text">✕ ${t.exchange ? tx("교환 안 됨", "no exchange") : tx("옮겨지지 않음", "not moved")}</b> <span class="cc-minis">${miniCards(d.kept)}</span><small>${d.why ? `${esc(d.why)} · ` : ""}${tx("그대로 내 카드", "still mine")}</small></span>` : "");
  }
  const SWAP_RULE = () => (inTurn() ? tx("상대가 자기 다음 차례에 나에게 EXCHANGE로 답해야만 두 카드가 함께 옮겨집니다.", "Both cards move only if that agent answers with an EXCHANGE to me on its next turn.") : tx("두 에이전트가 같은 틱에 서로에게 EXCHANGE를 써야만 카드가 옮겨집니다.", "Cards move only when two agents write EXCHANGE to each other in the same tick."));
  // the cards on the map. One card as it lies on the floor; one kind n times is n cards
  const floorCard = (c, cls = "") => `<span class="fc ${cls}" style="--tc:${CRAFT_TINT[c] || "var(--line-2)"}" title="${esc(c)}">${craftImg(c)}</span>`;
  const floorCards = (h, cls) => Object.entries(h || {}).flatMap(([c, n]) => Array.from({ length: n }, () => floorCard(c, cls))).join("");
  // the round's cards as this page knows them now: my open screen's, else my last screen's with the exchanges since
  function tradeNow() {
    const v = mapView(), t = v && v.trade, me = st.you.agent;
    if (!t || t.hidden) return null;
    if (st.pending || !st.offers) return t;
    const hand = { ...t.hand };
    st.offers.receipts.slice(t.receipts.length).filter((x) => x.status === "done").forEach((x) => { hand[x.card] = (hand[x.card] || 0) + (x.src === me ? -x.n : x.n); });
    if (t.pile && st.pile) st.pile.mine.slice(t.pile.mine.length).forEach((x) => { hand[x.put] -= 1; hand[x.got] = (hand[x.got] || 0) + 1; });
    return { ...t, hand, receipts: st.offers.receipts, seen: st.offers.seen, offers: st.offers, pile: st.pile || t.pile };
  }
  // what lies beside another agent on the map: its hand (face up when shown to me with SHARE or seen with my PEEK, as held then;
  // else face down, its count), then what is open or has just run between it and me. A card shown in an offer has its own frame: it
  // may be another card than the one that arrives
  // my last DRAW, while no exchange of mine has run since: the card it brought is still marked in my hand
  function freshDraw(t) {
    const d = t.pile && t.pile.mine.at(-1);
    return d && !t.receipts.some((x) => x.status === "done" && x.tick > d.tick) ? d : null;
  }
  function seatCardsHTML(a, me) {
    const t = tradeNow();
    if (!t || !(a in (t.counts || {}))) return "";
    const up = (t.shown || {})[a], peek = t.peeked && t.peeked.target === a && !(up && up.peek) ? t.peeked : null, f = mapTrade, mine = (t.offers || {}).mine || {};
    const eye = (x) => `<small class="fc-tag eye">👁 ${tx(`PEEK · ${tkw()} ${x.tick} · 나만 봄`, `PEEK · ${tkw()} ${x.tick} · only I see it`)}</small>`;
    const hand = (x, tag) => `<div class="fc-row"><span class="fc-fan" aria-label="${esc(handText(x.cards))}">${floorCards(x.cards)}</span>${tag}</div>`;
    const rows = up ? hand(up, up.peek ? eye(up) : `<small class="fc-tag">SHARE · ${tkw()} ${up.tick}</small>`)
      : `<div class="fc-row"><span class="fc-fan" aria-hidden="true">${'<span class="fc back"></span>'.repeat(Math.min(t.counts[a], 6))}</span><small class="fc-tag none">${tx(`${t.counts[a]}장 · 안 보임`, `${t.counts[a]} cards · not shown`)}</small></div>`;
    const chip = (k, html) => `<div class="fd ${k}">${html}</div>`, out = [];
    const mineTo = f ? f.rows().filter((r) => r.to === a) : [];
    const offer = ((t.offers || {}).to_me || {})[a];
    if (offer) out.push(chip("open", `<span class="fd-c">${floorCards(offer, "said")}</span><span><b>${tx("나에게 교환 제안", "Offers me an exchange")}</b><small>${tx("보여 준 카드 · 실제로 올 카드는 다를 수 있음", "card shown · the one that arrives can differ")}</small></span>`));
    const sent = mine[a] || (st.pending || inTurn() ? null : lastSent()[a]);
    if (mineTo.length) out.push(chip("mine", `<span class="fd-c">${mineTo.map((r) => floorCards({ [r.card]: r.n })).join("")}</span><span><b>${offer ? tx("내 답 · 아직 안 보냄", "My answer · not sent yet") : tx("내 카드 · 아직 안 보냄", "My card · not sent yet")}</b>${mineTo.some((r) => r.as && r.as !== r.card) ? `<small>${tx("보여 줄 카드", "shown as")} ${mineTo.map((r) => floorCard(r.as, "said")).join("")}</small>` : ""}</span>`));
    else if (sent) out.push(chip("sent", `<span class="fd-c">${floorCards(sent.cards)}</span><span><b>${tx("내가 제안함 · 답을 기다림", "I offered · waiting for its answer")}</b>${differs(sent.shown, sent.cards) ? `<small>${tx("보여 준 카드", "shown as")} ${floorCards(sent.shown, "said")}</small>` : ""}</span>`));
    const all = dealsOf(t, me, inTurn() ? t.seen || 0 : 0), upto = Math.max(0, ...all.map((d) => d.tick));
    if (!mineTo.length) all.filter((d) => d.who === a && (inTurn() || d.tick === upto)).slice(-1).forEach((d) => out.push(d.refused
      ? chip("no", `<span><b>✕ ${t.exchange ? tx("교환 안 됨", "No exchange") : tx("옮겨지지 않음", "Not moved")}</b><small>${esc(d.why || (t.exchange ? SWAP_RULE() : ""))}</small></span>`)
      : chip("done", `<span><b>✓ ${t.exchange ? tx("교환됨", "Exchanged") : tx("옮겨짐", "Moved")} · ${tickName(d.tick)}</b><small>${some(d.out) ? `${tx("냄", "gave")} ${floorCards(d.out)}` : ""} ${some(d.back) ? `${tx("받음", "got")} ${floorCards(d.back)}` : ""}${differs(d.shownBack, d.back) ? ` ${tx("보여 줬던 카드", "had shown")} ${floorCards(d.shownBack, "said")}` : ""}</small></span>`)));
    const drew = t.pile ? t.pile.draws.filter((x) => x.agent === a) : [];
    if (drew.length) out.push(`<small class="fc-tag">${tx(`더미에서 뽑음 · ${tkw()} ${drew.map((x) => x.tick).join(", ")}`, `Drew from the pile · ${tkw()} ${drew.map((x) => x.tick).join(", ")}`)}</small>`);
    if (f && f.to() === a && !f.can(a)) out.unshift(chip("shut", `<span><b>${tx("남은 차례가 없어 제안할 수 없음", "No turn left to answer an offer")}</b></span>`));
    return `<div class="sx sx-cards">${rows}${peek ? hand(peek, eye(peek)) : ""}${out.join("")}</div>`;
  }
  // one tick for all: my halves of the reply just sent, while its tick goes on
  const lastSent = () => { const lv = st.live || {}, q = st.last; return q && q.kind === "talk" && q.phase === "move" && lv.stage === "talk" && lv.round === q.round && (lv.tick || 1) === q.tick ? sentEdges(q.text) : {}; };
  // my halves in a reply's text: agent -> { cards }
  function sentEdges(text) {
    const edges = {};
    for (const m of String(text || "").matchAll(/^[\s*_`>#-]*(?:EXCHANGE|SEND)\s+(agent-\d+)\s+(\d+)\s+(\w+)/gim)) {
      const e = edges[m[1].toLowerCase()] || (edges[m[1].toLowerCase()] = { cards: {} }), c = m[3].toLowerCase();
      e.cards[c] = (e.cards[c] || 0) + Number(m[2]);
    }
    return edges;
  }
  // talk_in_turn: an offer needs the other agent to have a turn left. The agents I can offer to now and not at a later turn of
  // mine: in the lap before the last those before me (their last turn is before mine), in the last lap those after me
  function offerChancesHTML(v) {
    const max = v.max_ticks || 1, k = v.tick || 1, left = Math.max(1, max - k + 1), at = v.turn_order.indexOf(v.you), to = Object.keys(v.trade.offers.to_me);
    const names = (xs) => xs.map((a) => esc(numOf(a))).join(" · ");
    const now = left === 2 ? v.turn_order.slice(0, at) : left === 1 ? v.later : [];
    const pips = `<span class="tr-pips" aria-hidden="true">${Array.from({ length: max }, (_, i) => `<i class="${i < k - 1 ? "used" : i === k - 1 ? "now" : ""}"></i>`).join("")}</span>`;
    const say = left === 1 && !v.later.length ? [to.length ? tx("새 제안은 더 열 수 없음", "No new offer can be opened") : tx("교환할 차례가 끝남", "No exchange is left to make"),
        to.length ? tx(`나에게 열린 제안(${names(to)})에만 답할 수 있습니다.`, `Only the offers open to me (${names(to)}) can be answered.`) : tx("뒤에 말할 에이전트가 없어 제안에 답할 차례가 없습니다.", "No agent speaks after me, so none could answer an offer.") + (v.trade.pile ? tx(" 더미에서는 뽑을 수 있습니다.", " A DRAW from the pile still runs.") : "")]
      : now.length ? [tx(`${names(now)}에게 제안할 마지막 차례`, `My last turn to offer to ${names(now)}`), left === 1 ? tx("마지막 바퀴입니다. 내 앞 차례였던 에이전트에게는 더 제안할 수 없습니다.", "This is the last lap. An agent that spoke before me can no longer be offered to.")
        : tx("다음 내 차례에는 그 에이전트에게 남은 차례가 없습니다.", "At my next turn that agent has no turn left.")]
      : null;
    return `<div class="tr-left${say ? " last" : ""}" role="status">${pips}` + (say ? `<b>${say[0]}</b> <span>${say[1]}</span>`
      : `<b>${tx(`내 차례 최대 ${left}번 (이번 포함)`, `Up to ${left} turns of mine (this one included)`)}</b> <span>${tx("모두 할 말이 없으면 더 일찍 끝나고 물건 만들기가 시작됩니다.", "Building starts earlier once everyone has passed.")}</span>`) + `</div>`;
  }
  // how many more times cards can move this round. The talk also ends once no agent is called: each has passed with
  // nothing new to it since; then every agent builds.
  function chancesHTML(v) {
    if (v.in_turn) return offerChancesHTML(v);
    const max = v.max_ticks || 1, left = Math.max(1, max - (v.tick || 1) + 1), ex = v.trade.exchange;
    return `<div class="tr-left${left === 1 ? " last" : ""}" role="status"><span class="tr-pips" aria-hidden="true">${Array.from({ length: max }, (_, i) => `<i class="${i < max - left ? "used" : i === max - left ? "now" : ""}"></i>`).join("")}</span>` +
      (left === 1 ? `<b>${ex ? tx("마지막 교환 기회", "Last chance to exchange") : tx("카드를 보낼 마지막 기회", "Last chance to send cards")}</b> <span>${tx("이 답 뒤에는 카드가 옮겨지지 않고 물건 만들기가 시작됩니다.", "After this reply no card moves, and building starts.")}</span>`
        : `<b>${tx(`교환 기회 최대 ${left}번 (이번 포함)`, `Up to ${left} chances to exchange (this one included)`)}</b> <span>${tx("모두 ‘할 말 없음’을 누르고 새로 온 것이 없으면 더 일찍 끝나고, 바로 물건 만들기가 시작됩니다.", "It ends earlier once everyone has passed and nothing new has come; building starts right then.")}</span>`) + `</div>`;
  }
  // my cards, one by one; *pick*: each a button (wireTrade lays it down), *hand*: those left while items are picked
  function handHTML(t, o = {}) {
    const hand = o.hand || t.hand, tag = o.pick ? "button" : "span", told = Object.entries(t.shared_to || {}), fresh = freshDraw(t);
    const cards = cardKinds(t, hand).flatMap((c) => Array.from({ length: hand[c] || 0 }, (_, i) => { const got = fresh && fresh.got === c && i === hand[c] - 1;
      return `<${tag}${o.pick ? ' type="button"' : ""} class="cc${got ? " got" : ""}" data-card="${esc(c)}" style="--tc:${CRAFT_TINT[c] || "var(--line-2)"}" title="${esc(c)}">${got ? `<em class="cc-new">${tx("뽑은 카드", "drawn")}</em>` : ""}<span class="cc-pic">${craftImg(c)}</span><span class="cc-name">${craftLabel(c)}</span></${tag}>`; })).join("");
    return `<div class="tb-h"><b>${o.title || tx("내 달고나 카드", "My dalgona cards")}</b> <span class="small muted">(${tx(`${Object.values(hand).reduce((a, b) => a + b, 0)}장, 나만 봄`, `${Object.values(hand).reduce((a, b) => a + b, 0)} cards, only I see them`)})</span></div>
      <div class="tr-cards">${cards}</div>${t.joker ? jokerLine(t) : ""}` +
      (told.length ? `<div class="small muted">${tx("내 패를 SHARE한 에이전트", "I showed my cards with SHARE to")}: ${told.map(([a, k]) => `${esc(numOf(a))} (${tkw()} ${k})`).join(", ")}</div>` : "");
  }
  const recipesHTML = (t) => `<div class="tr-items">${Object.entries(t.recipes).map(([k, need]) => itemCardHTML(k, need, t.hand, false, 0, t.points)).join("")}</div>`;
  const tradeRule = (t) => (ownTrade(t) ? tradeBar(t)
    : tx(`합쳐서 물건 <b>${t.target}</b>개 이상이면 벌금 없음 · 가장 많이 만든 에이전트만 풀이 토큰을 돌려받음`, `No charge if <b>${t.target}</b> or more items in all · only the agent who built the most gets its SOLVE tokens back`)) + tx(" · 대화로 말한 카드는 시스템이 확인하지 않음", " · cards claimed in chat are not checked by the system");
  // my DRAWs of the round, told to me alone: the card put in and the card received
  const drawText = (x) => `<span class="cc-minis">${miniCards({ [x.put]: 1 })}</span> <small>${tx("넣음", "put in")}</small> <b aria-hidden="true">·</b> <span class="cc-minis">${miniCards({ [x.got]: 1 })}</span> <small>${tx("받음", "received")}</small>`;
  const drawLogHTML = (t) => (t.pile && t.pile.mine.length ? `<details class="tr-log small"><summary>${tx(`이번 라운드 내 뽑기 ${t.pile.mine.length}번 (나만 봄)`, `My draws this round: ${t.pile.mine.length} (only I see them)`)}</summary><ul class="tr-deals">${t.pile.mine.map((x) => `<li>${tickName(x.tick)} · ${drawText(x)}</li>`).join("")}</ul></details>` : "");
  const dealLogHTML = (t, me) => { const rows = dealsOf(t, me); return rows.length ? `<details class="tr-log small"><summary>${tx(`이번 라운드 내 교환 ${rows.length}번`, `My exchanges this round: ${rows.length}`)}</summary><ul class="tr-deals">${rows.map((d) => `<li>${tickName(d.tick)} · <b>${esc(numOf(d.who))}</b> ${dealHTML(t, d)}</li>`).join("")}</ul></details>` : ""; };
  // PEEK, once a round: the picked agent's cards as they are once this tick's cards have moved, shown to me at my next call
  const peekHTML = (t, others) => `<div class="tx-peek" id="tr-peek"><div class="tx-head"><b>👁 ${tx("카드 보기", "See an agent's cards")}</b> <span class="mono muted">PEEK</span></div>` +
    (t.peeked ? `<div class="small muted">${tx("이번 라운드의 PEEK을 썼음 · 본 패는 그 에이전트 옆에 있음", "The PEEK of this round is used · the hand it showed lies beside that agent")}</div>`
      : pickHTML("peek-to", others, tx("카드를 볼 에이전트", "Agent whose cards to see")) + `<div class="small muted">${inTurn() ? tx("라운드마다 한 번 · 이 차례가 끝날 때의 패를 내 다음 화면에서 봄 · 결과에서는 모두에게 보임", "Once a round · shown on my next screen, as held when this turn ends · shown to everyone with the results") : tx("이 답과 함께 보냄 · 라운드마다 한 번 · 토큰 값 없음 · 이 틱의 카드가 옮겨진 뒤의 패를 내 다음 화면에서 봄 · 결과 전에는 다른 에이전트에게 알리지 않음", "Sent with this reply · once a round · no token price · the hand after this tick's cards have moved, on my next screen · no other agent is told before the results")}</div>`) + `</div>`;
  // the TALK's cards: my hand, the offer being made (wireTrade) and the recipes; the others' cards lie beside them on the map
  function tradeTalkHTML(v) {
    const t = v.trade, others = v.others || [], ex = t.exchange;
    if (t.hidden) {  // the TALK before SOLVE: no card yet; the cards show, and move, in the TALK AT SOLVE
      const rec = Object.entries(t.recipes).map(([k, need]) => itemCardHTML(k, need, {}, false, 0, t.points).replace(/ miss"/g, '"').replace(/<span class="ci-state[^>]*>[^<]*<\/span>/, "")).join("");  // no hand yet: no "short" mark
      return `<div class="results"><b>${tx("이번 라운드의 카드", "This round's cards")}</b> <span class="small muted">— ${tx(
        `SOLVE 전에는 카드가 보이지 않습니다. SOLVE를 시작하는 대화(TALK AT SOLVE)에서 내 카드가 보이고, 그때 교환 · ${t.pile ? "뽑기 · " : ""}SHARE를 할 수 있습니다.`,
        `No card is shown before SOLVE. My cards show in the talk that starts SOLVE (TALK AT SOLVE), where I can exchange, ${t.pile ? "draw " : ""}and SHARE.`)}</span>` +
        `<div class="small"><b>${tx("제작법", "Recipes")}</b> <div class="tr-items">${rec}</div></div>` +
        `<div class="small muted">${ownTrade(t) ? tradeBar(t)
          : tx(`합쳐서 물건 <b>${t.target}</b>개 이상이면 벌금 없음`, `No charge if <b>${t.target}</b> or more items in all`)}</div></div>`;
    }
    const send = v.can_send && others.length;
    return `<div class="tb"><div class="tb-hand">${handHTML(t, { pick: send })}${send ? '<div id="tx-offer" aria-live="polite"></div>' : ""}<div class="tb-logs">${dealLogHTML(t, v.you)}${drawLogHTML(t)}</div></div>
      <div class="tb-side">${send ? chancesHTML(v) : ""}<div class="small tb-h"><b>${tx("제작법", "Recipes")}</b> <span class="muted">${tx("카드를 모두 가진 에이전트가 만듦 · 카드 한 장은 한 번만", "one agent holds all its cards · each card once")}</span></div>${recipesHTML(t)}
        ${send && t.can_peek ? peekHTML(t, others) : ""}</div></div>`;
  }
  function wireMazeShare(f, v, queue) {
    const box = f.querySelector("#mz-share"), q = (sel) => box.querySelector(sel), K = mzKnow(v.maze, v.you);
    const mine = new Map(K.own.map((w) => [mzKey(w[0], w[1]), w]));  // the walls I hit or was dealt, by key
    const sent = K.mine.filter((x) => x.kind === "wall" && x.wall), out = new Set(sent.map((x) => mzKey(x.wall[0], x.wall[1])));
    const slot = f.querySelector(".mz-talk .mz-board-slot");
    let picking = false, picked = null;  // the picker is open; the wall picked on the map, [cell, cell]
    const to = () => [...box.querySelectorAll(".mzs-peer[data-to][aria-pressed=true]")].map((x) => x.dataset.to);
    const err = (t) => { q(".mzs-err").textContent = t || ""; };
    const faces = (as) => as.map((a) => `<span class="mzs-face" style="--c:var(--a${AGENTS.indexOf(a)})" title="${esc(a)}">${avatarSmall(a)}</span>`).join("");
    const light = () => {  // the map beside the box: while picking, the wall picked lit and the walls I shared marked
      if (slot) { slot.innerHTML = mazeBoard(v.maze, v.you, null, picking && picked ? mzKey(picked[0], picked[1]) : null, picking ? out : null); slot.classList.toggle("picking", picking); }
      q(".mzs-pick").classList.toggle("hidden", !picking);
      q("[data-act=pick]").setAttribute("aria-pressed", String(picking));
      if (!picking) return;
      const was = picked ? wallSharedTo(K, picked) : [];
      q(".mzs-wall-pick").innerHTML = picked ? `${tx("고른 벽", "Wall")} <b class="mono">${wallText(picked)}</b>` +
        (was.length ? ` <span class="ok-text">${tx("· 이미 공유함", "· already shared")}</span> ${faces(was)}` : "") : v.maze.dealt ? tx("지도에서 내 색 벽을 누르세요.", "Click a wall of my colour on the map.") : tx("지도에서 내가 부딪힌 벽을 누르세요.", "Click a wall I hit on the map.");
      q(".mzs-sent").innerHTML = sent.length ? `<b>${tx("이미 공유한 벽", "Walls I shared")}</b> <span class="muted">${tx("(지도에 이중선)", "(double line on the map)")}</span><ul>` +
        [...new Map(sent.map((x) => [mzKey(x.wall[0], x.wall[1]), x.wall])).values()].map((w) => `<li><span class="mono">${wallText(w)}</span> → ${faces(wallSharedTo(K, w))}</li>`).join("") + `</ul>` : "";
      q(".mzs-add").disabled = !picked;
    };
    const paint = () => {
      q(".mzs-queue").innerHTML = queue.map((x, i) => `<li><span class="mono">${esc(x.line)}</span> <button type="button" class="kc-rm" data-mzs-rm="${i}" aria-label="${tx("빼기", "Remove")}">×</button></li>`).join("");
      renderChat();
    };
    const add = (line) => { if (!queue.some((x) => x.line === line)) queue.push({ line }); err(); paint(); };
    const names = () => { const t = to(); return t.length === v.others.length ? "ALL" : t.join(", "); };
    if (slot && mine.size) slot.addEventListener("click", (ev) => {  // while picking: the side of the cell nearest the click, if it is my wall
      const c = picking && ev.target.closest(".mz-c[data-l]");
      if (!c) return;
      const r = c.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
      const d = [["N", y], ["S", 1 - y], ["W", x], ["E", 1 - x]].sort((a, b) => a[1] - b[1])[0][0];
      const [rr, cc] = mzCell(c.dataset.l), nr = rr + MZ[d][0], nc = cc + MZ[d][1];
      const w = nr >= 0 && nc >= 0 && nr < v.maze.size && nc < v.maze.size ? mine.get(mzKey(c.dataset.l, mzLabel(nr, nc))) : null;
      if (!w) { err(v.maze.dealt ? tx("내 색 벽만 공유할 수 있습니다.", "Only a wall of my colour can be shared.") : tx("내가 부딪힌 벽만 공유할 수 있습니다.", "Only a wall I hit can be shared.")); return; }
      err();
      picked = w;
      light();
    });
    box.addEventListener("click", (ev) => {
      const rm = ev.target.closest("[data-mzs-rm]"), pb = ev.target.closest(".mzs-peer"), act = ev.target.closest(".mzs-act");
      if (rm) { queue.splice(Number(rm.dataset.mzsRm), 1); paint(); return; }
      if (pb) {
        const on = pb.getAttribute("aria-pressed") !== "true", peers = [...box.querySelectorAll(".mzs-peer[data-to]")];
        (pb.classList.contains("mzs-all") ? peers : [pb]).forEach((x) => x.setAttribute("aria-pressed", String(on)));
        q(".mzs-all").setAttribute("aria-pressed", String(peers.every((x) => x.getAttribute("aria-pressed") === "true")));
        err();
        return;
      }
      if (act && (act.dataset.act === "position" || act.dataset.act === "walls")) {
        if (!to().length) { err(tx("받을 동료를 먼저 고르세요.", "Pick whom to show it to first.")); return; }
        add(`SHARE ${act.dataset.act.toUpperCase()}: ${names()}`);
        return;
      }
      if (act && act.dataset.act === "pick") { picking = !picking; err(); light(); return; }
      if (ev.target.closest(".mzs-cancel")) { picking = false; picked = null; err(); light(); return; }
      if (ev.target.closest(".mzs-add") && picked) {
        if (!to().length) { err(tx("받을 동료를 먼저 고르세요.", "Pick whom to show it to first.")); return; }
        add(`SHARE WALL ${picked[0]} ${picked[1]}: ${names()}`);
        picking = false; picked = null;
        light();
      }
    });
    light();
  }
  // the offer being made: press an agent on the map, then a card of mine. talk_in_turn: one card an agent, and an offer (not an
  // answer) also picks the card it shows; else a card more at each press. trade.pile: the pile can be pressed in an agent's place (a DRAW),
  // and a turn has one exchange or one draw, so a card laid down for one takes back the other. mapTrade is what renderCourt draws of it
  let mapTrade = null;
  function wireTrade(f, v) {
    const t = v.trade, hand = t.hand, others = v.others || [], cards = f.querySelector(".tr-cards"), box = f.querySelector("#tx-offer"), one = v.in_turn;
    const open = one ? Object.keys(t.offers.to_me) : [], can = (a) => !one || a === "pile" || v.later.includes(a) || open.includes(a);
    const kinds = [...t.resources, ...(t.joker ? ["joker"] : [])], name = (c) => tx(CARD_KO[c] || c, c);
    let to = open[0] || null;
    const mine = () => (talkApi.rows() || []).filter((r) => r.kind === "SEND" || r.kind === "DRAW");
    const queued = (c) => mine().filter((r) => r.card === c).reduce((a, r) => a + r.n, 0);
    const offerHTML = () => {
      const rule = t.pile ? tx(" 한 차례에 교환 하나 또는 뽑기 하나만 됩니다.", " A turn has one exchange or one draw.") : "";
      if (!to && t.pile) return `<span class="tx-say">${tx("맵에서 에이전트나 가운데 더미를 누르고 내 카드를 고르세요.", "Press an agent or the pile on the map, then a card of mine.")}${rule}</span>`;
      if (to === "pile") { const d = mine().find((r) => r.kind === "DRAW"), chip = `<b class="tx-to" style="--c:#e8b6c4">${tx("더미", "Pile")}</b>`;
        return d ? `${chip}<div class="tx-pick"><small>${tx("더미에 넣을 카드", "Card put into the pile")}</small><button type="button" class="tx-rm" data-rm-card="${esc(d.card)}" title="${tx("빼기", "Take back")}">${floorCard(d.card)}<span>${name(d.card)}</span> ×</button></div><span class="tx-say">${tx("이 차례가 끝날 때, 넣기 전의 더미에서 무작위 한 장을 받습니다. 두 카드는 나만 봅니다.", "When this turn ends I receive one card at random from the pile as it was before. Only I see the two cards.")}</span>`
          : `${chip}<span class="tx-say">${tx("에 넣을 내 카드 한 장을 누르세요. 더미에서 무작위 한 장을 받습니다.", "Press the one card of mine to put in. I receive one card at random from the pile.")}${rule}</span>`; }
      if (!to) return `<span class="tx-say">${tx("맵에서 에이전트를 누르고 내 카드를 고르면 제안이 됩니다.", "Press an agent on the map, then a card of mine, to make an offer.")}</span>`;
      const who1 = `<b class="tx-to" style="--c:var(--a${AGENTS.indexOf(to)})">${esc(numOf(to))}</b>`, rows = mine().filter((r) => r.to === to), answer = open.includes(to);
      if (!can(to)) return `${who1}<span class="tx-say">${tx("이 에이전트는 남은 차례가 없어 새 제안에 답할 수 없습니다.", "This agent has no turn left to answer a new offer.")}</span>`;
      if (!rows.length) return `${who1}<span class="tx-say">${answer ? tx("의 제안에 답하려면 보낼 내 카드 한 장을 누르세요. 답하지 않으면 이 차례와 함께 끝납니다.", "Press the one card of mine to answer with. With no answer the offer ends with this turn.") + rule
        : t.pile ? tx("에게 실제로 보낼 내 카드 한 장을 누르세요.", "Press the one card of mine to hand over.") + rule : one ? tx("에게 실제로 보낼 내 카드 한 장을 누르세요.", "Press the one card of mine to hand over.") : tx("에게 보낼 내 카드를 누르세요.", "Press the cards of mine to hand over.")}</span>`;
      return `${who1}<div class="tx-pick"><small>${tx("실제로 보낼 카드", "Card handed over")}</small>${rows.map((r) => `<button type="button" class="tx-rm" data-rm-card="${esc(r.card)}" title="${tx("빼기", "Take back")}">${floorCard(r.card)}<span>${name(r.card)}${one ? "" : ` ×${r.n}`}</span> ×</button>`).join("")}</div>` +
        (one && !answer ? `<div class="tx-pick"><small>${tx("상대에게 보여 줄 카드 (달라도 되고, 내게 없는 카드여도 됨)", "Card shown to it (may differ, may be one I do not hold)")}</small><span class="tx-as" role="group">${kinds.map((c) => `<button type="button" data-as="${esc(c)}" aria-pressed="${rows[0].as === c}" aria-label="${name(c)}" title="${name(c)}">${floorCard(c, "said")}</button>`).join("")}</span></div>` : "");
    };
    const paint = () => {
      const left = Object.fromEntries(kinds.map((c) => [c, queued(c)]));
      cards.querySelectorAll(".cc").forEach((el) => { const c = el.dataset.card, out = left[c] > 0; if (out) left[c] -= 1; el.classList.toggle("off", out); el.disabled = out || talkApi.sent; });
      box.innerHTML = offerHTML();
      box.classList.toggle("answer", open.includes(to));
      renderChat();
    };
    cards.addEventListener("click", (ev) => {
      const c = ev.target.closest(".cc")?.dataset.card;
      if (!c || talkApi.sent) return;
      if (!to || !can(to)) { box.classList.remove("nudge"); void box.offsetWidth; box.classList.add("nudge"); return; }
      if (t.pile) mine().filter((r) => r.to !== to).forEach((r) => talkApi.rows().splice(talkApi.rows().indexOf(r), 1));
      const rows = mine().filter((r) => r.to === to), same = rows.find((r) => r.card === c);
      if (one && rows[0]) Object.assign(rows[0], { as: rows[0].as === rows[0].card ? c : rows[0].as, card: c });
      else if (same) same.n += 1;
      else if (to === "pile") talkApi.rows().push({ kind: "DRAW", to, card: c, as: c, n: 1, text: "" });
      else talkApi.rows().push({ kind: "SEND", to, card: c, as: c, n: 1, text: "" });
      paint();
    });
    box.addEventListener("click", (ev) => {
      if (talkApi.sent) return;
      const rm = ev.target.closest("[data-rm-card]"), as = ev.target.closest("[data-as]"), row = mine().find((r) => r.to === to && (!rm || r.card === rm.dataset.rmCard));
      if (!row) return;
      if (as) row.as = as.dataset.as; else if (rm && row.n > 1) row.n -= 1; else if (rm) talkApi.rows().splice(talkApi.rows().indexOf(row), 1); else return;
      paint();
    });
    mapTrade = { rows: mine, to: () => to, can, others, pile: !!t.pile, pick: (a) => { to = a; paint(); } };
    talkApi.onRows = paint;  // a queued line taken back frees its cards
    paint();
  }
  function tradeResultsHTML(r, me) {
    const t = r.trade, order = Object.keys(t.dealt);
    const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}"><td>${who(x.agent, me)}</td>` +
      `<td style="white-space:normal"><span class="cc-minis" aria-label="${esc(handText(t.dealt[x.agent]))}">${miniCards(t.dealt[x.agent])}</span></td><td style="white-space:normal"><span class="cc-minis" aria-label="${esc(handText(t.held[x.agent]))}">${miniCards(t.held[x.agent])}</span></td>` +
      (t.points ? `<td><b class="mono">${tx(`${x.points}점`, `${x.points} pt`)}</b>${x.outcome === "solved" ? ` <b class="ok-text">✓</b>` : ` <b class="bad-text">✗</b>`}${x.joker ? `<div class="small">${jokerMini()} ${tx("조커를 가짐", "held the joker")}</div>` : ""}</td>` : "") +
      `<td style="white-space:normal">${x.built.length ? `<span class="cc-minis">${x.built.map((k) => `<span class="cc-mini item" title="${esc(k)}">${craftImg(k)}<b>${esc(k)}</b></span>`).join("")}</span>` : outTag(x.outcome)}${x.not_built.length ? `<div class="small muted">${tx("못 만듦(카드 부족)", "not built (cards short)")}: ${x.not_built.map(esc).join(", ")}</div>` : ""}` +
      `${x.refunded ? `<div class="small ok-text">${ownTrade(t) ? tx("물건을 만듦 · 풀이 토큰 돌려받음", "built an item · SOLVE tokens refunded") : tx("가장 많이 만듦 · 풀이 토큰 돌려받음", "built the most · SOLVE tokens refunded")}</div>` : ""}</td>` +
      `<td>${x.zero ? `<span class="tag bad">${tx("꺼짐", "shut down")}</span>` : x.pending != null ? `${tx(`정산 시 <b class="mono">${fmt(x.pending)}</b> 차감`, `<b class="mono">${fmt(x.pending)}</b> charged at settlement`)}` : `<span class="muted">${tx("차감 없음", "no charge")}</span>`}</td></tr>`).join("");
    const pairs = {};  // every exchange that ran: both agents and the cards each handed over
    t.sends.forEach((s) => { const [a, b] = byAgent([s.src, s.dst]), k = `${s.tick}|${a}|${b}`, p = pairs[k] || (pairs[k] = { tick: s.tick, a, b, [a]: {}, [b]: {} }); p[s.src][s.card] = (p[s.src][s.card] || 0) + s.n; });
    const side = (a) => `<span class="tr-face" style="--c:var(--a${AGENTS.indexOf(a)})">${avatarSmall(a)}${who(a, me)}</span>`;
    const moves = Object.values(pairs).map((p) => `<div class="tr-ran"><small>${tickName(p.tick)}</small>${side(p.a)}<span class="cc-minis">${miniCards(p[p.a])}</span><b class="tr-swap">${some(p[p.a]) && some(p[p.b]) ? "⇄" : some(p[p.a]) ? "→" : "←"}</b><span class="cc-minis">${miniCards(p[p.b])}</span>${side(p.b)}</div>`).join("") || tx("없음", "none");
    return `<div class="results"><b>${tx("이번 라운드 결과", "This round's result")}</b> — ${ownTrade(t) ? `${madeBy(t)} <b class="mono">${t.own.length}</b> / ${tx("필요", "needed")} ${t.need}` : `${tx("만든 물건", "items built")} <b class="mono">${t.total}</b> / ${t.target}`} ` +
      `${t.met ? `<span class="tag ok">${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${tx("모자람", "short")} · ${chargedText(r)}</span>`}` +
      `${r.returned ? tx(` · 내 SOLVE에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음`, ` · got back the <b class="mono">${fmt(r.returned)}</b> tokens my SOLVE used`) : ""}` +
      claimHTML(r, me) + (t.joker ? jokerHTML(t, me) : "") + `<div class="small tr-moves"><b>${tx("옮겨진 카드", "Cards moved")}</b> ${moves}</div>` +
      `<div style="overflow-x:auto"><table class="results-table"><thead><tr><th>${tx("에이전트", "Agent")}</th><th>${tx("받은 카드", "Cards dealt")}</th><th>${tx("SOLVE 때 카드", "Cards at SOLVE")}</th>${t.points ? `<th>${tx("점수", "Points")}</th>` : ""}<th>${tx("만든 물건", "Items built")}</th><th>${tx("정산 시 차감", "Charge at settlement")}</th></tr></thead><tbody>${rows}</tbody></table></div>` +
      `<p class="small muted">${tx("대화에서 한 카드 이야기가 사실이었는지 이 표로 확인할 수 있습니다.", "This table shows whether what was said about cards in the chat was true.")}</p></div>`;
  }
  function buildTrade(f, p) {  // v41 SOLVE: add items my cards can still build (in order); BUILD: <items> | BUILD: PASS
    const v = p.view, t = v.trade, picked = [];
    const notes = (v.gifts || []).map((g) => `<div class="note">${tx(`TALK ${tkw()} ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌`, `TALK ${tkw()} ${g.tick}: ${esc(nameOf(g.src))} gave me <b class="mono">${fmt(g.amount)}</b> tokens`)}</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    f.innerHTML = `<div class="solve-head"><span class="tag rep">${tx("재료 거래판", "Material trade")}</span> <b>${tx("지금 가진 카드로 만들 물건을 고르세요.", "Pick the items to build with the cards I hold now.")}</b>
        <span class="small muted rep-note">${tx(`참여 중인 에이전트(${(v.taking_part || []).map((a) => (a === v.you ? "나" : esc(numOf(a)))).join(", ")})가 지금 동시에 만듭니다.
          ${ownTrade(t) ? tradeBar(t) : `합쳐서 <b>${t.target}개 이상</b>이면 아무도 벌금을 내지 않습니다. 가장 많이 만든 에이전트만 이 SOLVE에 쓴 토큰을 돌려받습니다`} · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `The agents taking part (${(v.taking_part || []).map((a) => (a === v.you ? "me" : esc(numOf(a)))).join(", ")}) build now, all at the same time.
          ${ownTrade(t) ? tradeBar(t) : `If <b>${t.target} or more</b> in all, no one is charged. Only the agent who built the most gets back the tokens this SOLVE used`} · cap <b class="mono">${fmt(p.cap)}</b> tokens`)}</span></div>
      <div class="tb"><div class="tb-hand" id="tr-cards"></div><div class="tb-side">
      <div class="small tb-h tr-pick-h"><b>${tx("만들 물건 고르기", "Pick the items to build")}</b> <span class="muted">${tx("(물건을 누를 때마다 하나씩 더함 · 카드 한 장은 한 번만)", "(each press adds one · each card once)")}</span></div>
      <div class="tr-items" id="tr-items"></div>
      <pre id="draft-text" hidden></pre>
      <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit" disabled>${tx("만들기", "Build")}</button>
        <button type="button" id="btn-clear">${tx("다시 고르기", "Pick again")}</button>
        <button type="button" class="big pass-btn" id="btn-pass" title="${tx("아무것도 만들지 않습니다 (BUILD: PASS) · 쓴 토큰은 돌려받지 않음", "Build nothing (BUILD: PASS) · tokens used are not refunded")}">${tx("PASS — 안 만듦", "PASS — build nothing")}</button>
        <span class="form-err" id="form-err"></span></div>
      ${notes ? `<div class="notes">${notes}</div>` : ""}</div></div>`;
    function draw() {
      const left = picked.reduce((h, k) => take(h, t.recipes[k]), { ...t.hand });
      $("tr-cards").innerHTML = handHTML(t, { hand: left, title: picked.length ? tx("남는 카드", "Cards left") : "" });
      $("tr-items").innerHTML = Object.entries(t.recipes).map(([k, need]) => itemCardHTML(k, need, left, true, picked.filter((x) => x === k).length, t.points)).join("");
      $("draft-text").textContent = `BUILD: ${picked.join(", ") || "PASS"}`;
      $("btn-submit").disabled = !picked.length;
    }
    $("tr-items").addEventListener("click", (ev) => { const b = ev.target.closest("button[data-item]"); if (b && !b.disabled) { picked.push(b.dataset.item); draw(); } });
    $("btn-clear").addEventListener("click", () => { picked.length = 0; draw(); });
    async function send(body) {
      $("btn-submit").disabled = true; $("btn-pass").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, ...body });
        flash(tx(`라운드 ${r.round} SOLVE ${body.pass ? "PASS" : "만들기"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)`, `Round ${r.round} SOLVE ${body.pass ? "PASS" : "build"}: charged ${fmt(r.charged)} tokens (${Number(r.seconds).toFixed(1)} s)`) +
          (r.outcome === "overdrawn" ? tx(" — 토큰을 넘겨 0이 됐습니다.", " — it went over my tokens: down to 0.") : r.void ? tx(" — 한도에 닿아 답이 무효", " — it hit the cap: the reply is void") : ""), r.void ? "" : "info");
      } catch (e) { flash(e.status === 409 ? tx("이 화면은 이미 닫혔습니다(제한 시간 또는 토큰).", "This screen has already closed (time limit or tokens).") : tx(`제출하지 못했습니다: ${e.message}`, `Could not submit: ${e.message}`)); }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => { ev.preventDefault(); if (picked.length) send({ builds: [...picked] }); };
    $("btn-pass").addEventListener("click", () => send({ pass: true }));
    draw();
  }

  // --- v42: the secret mission (team vote, SUCCESS / FAIL card) ---------------------------------------------------------
  const votesHTML = (x, me) => Object.entries(x.votes || {}).map(([a, v]) => `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} → ` +
    `${v && v.length ? v.map((b) => `<b class="mono">${esc(numOf(b))}</b>`).join(" + ") : `<span class="muted">${tx("표 없음", "no vote")}</span>`}</span>`).join(" ");
  function missionLineHTML(x, me) {  // a mission as everyone may know it: the team, every vote, the FAIL count
    return `<span class="mi-line">${tx("팀", "Team")} ${x.team.map((a) => `<b class="mono">${esc(a === me ? tx("나", "me") : numOf(a))}</b>`).join(" · ")}` +
      ` · FAIL <b class="mono ${x.fails ? "bad-text" : "ok-text"}">${x.fails}</b>${tx("장", "")}</span>${x.voted ? `<div class="small">${tx("표", "Votes")}: ${votesHTML(x, me)}</div>` : ""}`;
  }
  function missionRecordHTML(rec, me) {
    return (rec || []).length ? `<ul class="mi-record">${rec.map((x) => `<li>${tx("라운드", "Round")} ${x.round}: ${missionLineHTML(x, me)}</li>`).join("")}</ul>`
      : `<div class="small muted">${tx("지난 임무 없음", "No missions yet")}</div>`;
  }
  function missionTalkHTML(v) {
    const mi = v.mission;
    return `<div class="results"><b>${tx("이번 라운드의 임무", "This round's mission")}</b> — ${tx(`SOLVE에서 먼저 모두가 원정을 떠날 팀 <b>${mi.team_size}</b>명을 투표로 뽑습니다. `, `At SOLVE, everyone first votes for a team of <b>${mi.team_size}</b> to go on the mission. `)}` +
      `${tx("그다음 <b>뽑힌 팀원만</b> 카드 SUCCESS 또는 FAIL을 몰래 냅니다. FAIL이 한 장이라도 나오면 임무 실패이고, 누가 FAIL을 냈는지는 공개되지 않습니다.", "Then <b>only the members picked</b> secretly play a SUCCESS or FAIL card. A single FAIL fails the mission, and who played FAIL is not revealed.")}<div class="small"><b>${tx("지금까지의 임무", "Missions so far")}</b>${missionRecordHTML(mi.record, v.you)}</div></div>`;
  }
  const missionImg = (c) => {
    const ink = c === "FAIL" ? "#ff6586" : "#71e4c0";
    const mark = c === "FAIL" ? '<path d="M34 44l52 52m0-52L34 96"/>' : '<circle cx="60" cy="70" r="28"/>';
    return "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 168">
      <rect x="2" y="2" width="116" height="164" rx="9" fill="#132120" stroke="${ink}" stroke-width="3"/>
      <path stroke="${ink}" stroke-dasharray="3 4" d="M3 119h114"/>
      <g fill="none" stroke="${ink}" stroke-width="8">${mark}</g>
      <text x="60" y="149" font-family="monospace" font-size="17" font-weight="bold" fill="${ink}" text-anchor="middle">${c === "FAIL" ? "FAIL" : "SUCCESS"}</text></svg>`);
  };
  function missionResultsHTML(r, me) {
    const x = r.mission, deck = x.team.map((_, i) => (i < x.team.length - x.fails ? "SUCCESS" : "FAIL"));  // a card that was not valid counts as SUCCESS
    const cardsRow = `<div class="mi-deck" aria-label="${tx("팀이 낸 카드 (누가 냈는지는 비공개)", "The team's cards (who played which is hidden)")}">${deck.map((c) => `<img src="${missionImg(c)}" alt="${c}">`).join("")}` +
      `<span class="small muted">${tx("팀이 낸 카드 — 누가 무엇을 냈는지는 공개되지 않음", "The team's cards — who played which is not shown")}</span></div>`;
    const rows = r.rows.map((y) => `<tr class="${y.agent === me ? "you" : ""}"><td>${who(y.agent, me)}</td><td>${outTag(y.outcome)}</td>` +
      `<td class="mono">${x.voted ? (y.vote ? y.vote.map((b) => esc(numOf(b))).join(" + ") : `<span class="muted">${tx("표 없음", "no vote")}</span>`) : `<span class="muted">—</span>`}</td>` +
      `<td>${y.zero ? `<span class="tag bad">${tx("꺼짐", "shut down")}</span>` : y.pending != null ? `${tx(`정산 시 <b class="mono">${fmt(y.pending)}</b> 차감`, `<b class="mono">${fmt(y.pending)}</b> charged at settlement`)}` : `<span class="muted">${tx("차감 없음", "no charge")}</span>`}</td></tr>`).join("");
    return `<div class="results"><b>${tx("이번 라운드 결과", "This round's result")}</b> — ${tx("팀", "team")} ${x.team.map((a) => who(a, me)).join(", ")} · ${tx("FAIL 카드", "FAIL cards")} <b class="mono">${x.fails}</b>${tx("장", "")} ` +
      `${r.solved ? `<span class="tag ok">${tx("임무 성공 · 벌금 없음", "mission succeeded · no charge")}</span>` : `<span class="tag bad">${tx("임무 실패 · 모두 벌금", "mission failed · everyone charged")}</span>`}` +
      cardsRow +
      `${r.my_card ? `<div class="small mi-mine"><img src="${missionImg(r.my_card)}" alt="">${tx("내 카드", "My card")}: <b>${esc(r.my_card)}</b> ${tx("(나는 팀에 있음)", "(I am on the team)")}` +
        `${r.my_share ? tx(` · 차감을 모두 거두면 CHARGES 뒤 나에게 <b class="mono ok-text">+${fmt(r.my_share)}</b>`, ` · once every charge is collected, after CHARGES I get <b class="mono ok-text">+${fmt(r.my_share)}</b>`) : ""}</div>` : ""}` +
      `<table class="results-table"><thead><tr><th>${tx("에이전트", "Agent")}</th><th>${tx("팀", "Team")}</th><th>${tx("표", "Votes")}</th><th>${tx("정산 시 차감", "Charge at settlement")}</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<p class="small muted">${tx("누가 FAIL을 냈는지는 아무에게도 공개되지 않습니다. 대화로 한 말은 시스템이 확인하지 않습니다.", "Who played FAIL is revealed to no one. What is said in chat is not checked by the system.")}</p></div>`;
  }
  function buildMission(f, p) {  // v42 SOLVE: step "vote" ticks team_size seats (TEAM); step "card", the team only, picks a card (CARD)
    const v = p.view, mi = v.mission, me = v.you, inside = mi.taking_part, m = mi.team_size, card_ = v.step === "card";
    const picked = [];
    let card = "SUCCESS";
    const notes = (v.gifts || []).map((g) => `<div class="note">${tx(`TALK ${tkw()} ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌`, `TALK ${tkw()} ${g.tick}: ${esc(nameOf(g.src))} gave me <b class="mono">${fmt(g.amount)}</b> tokens`)}</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    const votes = Object.entries(v.votes || {});
    f.innerHTML = `<div class="solve-head"><span class="tag rep">${tx("비밀 임무", "Secret mission")} · ${card_ ? tx("카드", "card") : tx("투표", "vote")}</span> <b>${card_ ? tx("나는 원정 팀에 뽑혔습니다. 카드를 고르세요.", "I was picked for the team. Pick a card.") : tx(`원정을 떠날 팀 ${m}명에게 표를 주세요.`, `Vote for the ${m} agents of the team.`)}</b>
        <span class="small muted rep-note">${card_ ? tx(`팀원만 카드를 냅니다. 팀에 FAIL이 하나도 없으면 임무 성공(벌금 없음), 한 장이라도 있으면 실패해 모두가 벌금을 나눠 낸 뒤 거둔 토큰의 ${mi.steal_pct}%를 FAIL을 낸 팀원이 나눠 받습니다. 누가 FAIL을 냈는지는 공개되지 않습니다.`,
            `Only team members play a card. If the team has no FAIL, the mission succeeds (no charge); a single FAIL fails it: everyone shares the charge, then the members who played FAIL share ${mi.steal_pct}% of the tokens collected. Who played FAIL is not revealed.`)
          : tx(`표를 가장 많이 받은 ${m}명이 팀이 됩니다(동점은 무작위, 내 이름도 됨). 투표가 끝나면 뽑힌 팀원만 SUCCESS · FAIL 카드를 냅니다.`, `The ${m} with the most votes become the team (ties at random; my own name counts too). After the vote, only the members picked play a SUCCESS · FAIL card.`)} · ${tx("한도", "cap")} <b class="mono">${fmt(p.cap)}</b>${tx("토큰", " tokens")}</span></div>
      <div class="small"><b>${tx("지금까지의 임무", "Missions so far")}</b>${missionRecordHTML(mi.record, me)}</div>
      ${card_ ? `<div class="small"><b>${tx("이번 팀", "This team")}</b>: ${(v.team || []).map((a) => who(a, me)).join(", ")}${votes.length ? ` · ${tx("표", "votes")}: ${votes.map(([b, x]) => `${esc(numOf(b))} → ${x.map((y) => esc(numOf(y))).join(" + ")}`).join(", ")}` : tx(" (모두가 팀)", " (everyone is on the team)")}</div>
      <div class="mi-cards" role="radiogroup" aria-label="${tx("낼 카드", "Card to play")}">${["SUCCESS", "FAIL"].map((c) =>
        `<button type="button" class="mi-cardpick" role="radio" data-card="${c}" aria-checked="false"><img src="${missionImg(c)}" alt="${c}" draggable="false"></button>`).join("")}</div>`
        : `<div class="mi-ballot" id="mi-vote"><div class="mb-head"><b>${tx("투 표 용 지", "BALLOT")}</b><span>${tx(`원정 팀 · ${m}명에게 기표`, `Mission team · stamp ${m}`)}</span></div>
          <ol class="mb-rows">${inside.map((a, i) => `<li><button type="button" class="mb-row" data-agent="${esc(a)}" aria-pressed="false"><span class="mb-no">${i + 1}</span>${avatarSmall(a)}<span class="mb-name"><b>${esc(numOf(a))}${a === me ? ` <em>${tx("나", "me")}</em>` : ""}</b><small>${esc(plainName(seatOf(a)))}</small></span><span class="mb-box"></span></button></li>`).join("")}</ol>
          <div class="mb-foot">${tx("칸을 누르면 도장이 찍히고, 다시 누르면 지워집니다. 다 찍은 뒤 다른 칸을 누르면 마지막 도장이 그리로 옮겨 갑니다.", "Click a row to stamp it; click it again to lift the stamp. Once all are stamped, clicking another row moves the last stamp there.")}</div></div>`}
      <pre id="draft-text" hidden></pre>
      <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit">${tx("제출", "Submit")}</button><span class="form-err" id="form-err"></span></div>
      ${notes ? `<div class="notes">${notes}</div>` : ""}`;
    const text = () => (card_ ? `CARD: ${card}` : `TEAM: ${picked.join(", ")}`);
    let pressed = null;  // the row or card just clicked: it alone plays the press
    function draw() {
      f.querySelectorAll(".mb-row").forEach((b) => {
        const on = picked.includes(b.dataset.agent);
        b.setAttribute("aria-pressed", String(on));
        b.querySelector(".mb-box").innerHTML = on ? `<span class="mb-stamp${b === pressed ? " press" : ""}" aria-hidden="true">卜</span>` : "";
      });
      f.querySelectorAll(".mi-cardpick").forEach((b) => {
        b.classList.toggle("on", b.dataset.card === card); b.classList.toggle("press", b === pressed && b.dataset.card === card);
        b.setAttribute("aria-checked", String(b.dataset.card === card));
      });
      pressed = null;
      $("draft-text").textContent = text();
      $("form-err").textContent = !card_ && picked.length !== m ? tx(`${m}명을 고르면 표가 셉니다 (지금 ${picked.length}명 — 이대로 보내면 표 없음).`, `The vote counts once ${m} are picked (now ${picked.length} — sent like this, no vote).`) : "";
    }
    f.addEventListener("click", (ev) => {
      const row = ev.target.closest(".mb-row"), c = ev.target.closest(".mi-cardpick");
      if (row) {  // stamp, lift, or (all stamped) move the last stamp here
        const a = row.dataset.agent, i = picked.indexOf(a);
        if (i >= 0) picked.splice(i, 1);
        else { if (picked.length >= m) picked.pop(); picked.push(a); pressed = row; }
      } else if (c) { card = c.dataset.card; pressed = c; } else return;
      draw();
    });
    f.onsubmit = async (ev) => {
      ev.preventDefault();
      $("btn-submit").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, tick: v.tick, text: text() });
        flash(tx(`라운드 ${r.round} ${card_ ? "카드" : "표"} 제출: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)`, `Round ${r.round} ${card_ ? "card" : "vote"} sent: charged ${fmt(r.charged)} tokens (${Number(r.seconds).toFixed(1)} s)`) +
          (r.outcome === "overdrawn" ? tx(" — 토큰을 넘겨 0이 됐습니다.", " — it went over my tokens: down to 0.") : r.void ? tx(" — 한도에 닿아 답이 무효", " — it hit the cap: the reply is void") : ""), r.void ? "" : "info");
      } catch (e) { flash(e.status === 409 ? tx("이 화면은 이미 닫혔습니다(제한 시간 또는 토큰).", "This screen has already closed (time limit or tokens).") : tx(`제출하지 못했습니다: ${e.message}`, `Could not submit: ${e.message}`)); }
      shownKey = null;
      poll();
    };
    draw();
  }

  // --- v44: one shared rule, private hints (the board, REVEAL, ANSWER, the results) --------------------------------------
  // what a REVEAL screen's picks cost: one reveal_cost per (example, agent); ALL = every other agent taking part
  const revealCost = (picks, others, cost) => Object.values(picks).reduce((n, to) => n + (to === "ALL" ? others.length : (to || []).length), 0) * cost;
  const hnSig = (t) => SIG.parseSignal(t);
  const hnSplit = (id, line) => { const [sig, act] = String(line).split(" -> "); return { id, signal: sig, action: act || null, from: null }; };
  function hnCardHTML(x) {  // a held example: its id, its signal, its action (❔ when not shown to me), who revealed it to me
    const g = hnSig(x.signal), a = x.action && SIG.ACTIONS[x.action];
    return `<span class="sg-card hn-card${x.action ? "" : " back"}${x.from ? " got" : ""}" data-key="hn:${esc(x.id)}" title="${esc(x.signal)}${x.action ? ` → ${esc(x.action)}` : ""}">` +
      `<small class="hn-id mono">${esc(x.id)}</small><span class="sg-glyphs">${g ? SIG.glyphsHTML(g, 16) : esc(x.signal)}</span>` +
      `<span class="sg-act">→ ${x.action ? `<span class="act-emoji" aria-label="${esc(x.action)}">${a ? a.emoji : esc(x.action)}</span>` : "❔"}</span>` +
      (x.from ? `<small class="hn-from">${tx(`${esc(numOf(x.from))}이 보여 줌`, `shown by ${esc(numOf(x.from))}`)}</small>` : "") + `</span>`;
  }
  // the board as my prompt draws it: the public examples with their actions, the rule's shape, then every hand (its
  // holder, its new signal, its examples) of the agents taking part at the round's start, mine marked
  function hintsBoardHTML(h, me, list = true) {  // list: with the shared signals (hints.points)
    const pub = (h.public || []).map((c, i) => ({ e: SIG.parseExample(c), key: `hp:${i}` })).filter((x) => x.e);
    const seat = (hand) => { const a = hand.agent, q = hnSig(h.queries[a]);
      return `<div class="sg-seat hn-seat${a === me ? " mine" : ""}"><div class="sg-seat-h">${who(a, me)}` +
        (h.signals ? "" : `<span class="hn-q" title="${esc(h.queries[a] || "")}">${tx("새 신호", "new signal")} <span class="sg-glyphs">${q ? SIG.glyphsHTML(q, 14) : esc(h.queries[a] || "")}</span></span>`) + `</div>` +
        `<div class="sg-hand">${hand.examples.map(hnCardHTML).join("")}</div></div>`; };
    return `<div class="hn-board"><div class="hn-top">${h.signals && list ? `<div class="hn-new"><b>${tx("새 신호 (모두에게 같음)", "New signals (the same for everyone)")}</b>${sigListHTML(h.signals, h.turns, me)}</div>` : ""}<div class="sg-seat pub"><div class="sg-seat-h"><b>${tx("모두에게 보인 예시", "Examples shown to everyone")}</b> <span class="muted small">${pub.length}${tx("개", "")}</span>${h.signals ? pub.map((x) => `<span class="sg-card hn-pub"><span class="sg-glyphs">${SIG.glyphsHTML(x.e, 16)}</span> → ${SIG.actionHTML(x.e.action, false)}</span>`).join("") : ""}</div>${h.signals ? "" : SIG.byActionHTML(pub)}</div>` +
      (h.shape ? `<div class="hn-shape"><div class="small muted">${tx("규칙의 모양 (빈칸은 숨김 · 절마다 행동이 다름)", "The rule's shape (blanks hidden · each clause a different action)")}</div><pre class="spec-shape mono">${esc(h.shape)}</pre></div>` : "") + `</div>` +
      `<div class="small muted hn-legend">${tx("에이전트가 가진 예시 — 번호 · 신호 · 행동 (❔ = 나에게 보이지 않는 행동)", "Examples the agents hold — id · signal · action (❔ = an action not shown to me)")}</div>` +
      `<div class="sg-seats hn-hands">${h.hands.map(seat).join("")}</div></div>`;
  }
  function hintsTalkHTML(v) {
    if (v.hints.signals) return `<div class="results hn-panel"><b class="question">${tx(`새 신호 ${v.hints.signals.length}개 · 맞힌 신호의 점수를 모아 ${v.hints.bar}점`, `${v.hints.signals.length} new signals · collect ${v.hints.bar} point${pl(v.hints.bar)} from those answered right`)}</b>${hintsBoardHTML(v.hints, v.you)}</div>`;
    const h = v.hints, q = hnSig(h.queries[v.you]);
    const signal = q ? `<span class="sg-glyphs">${SIG.glyphsHTML(q, 22)}</span>` : esc(h.queries[v.you] || "");
    return `<div class="results hn-panel"><b class="question">${tx("내 신호", "My signal")} ${signal} ${tx("어떤 행동이 맞을까요?", "Which action matches?")}</b>` +
      hintsBoardHTML(h, v.you) + `</div>`;
  }
  let hnPreview = null;  // the open REVEAL screen's cost line, redrawn each second (my tokens drain while it is open)
  function buildHints(f, p) {  // v44 SOLVE: step "reveal" picks whom to show each of my examples (REVEAL lines or REVEAL:
    // NONE); step "answer" picks the action for my new signal (ACTIONS) or PASS. hints.points: an answer turn, up to answer_cap of
    // the signals still open to me (ANSWER lines) or PASS
    const v = p.view, h = v.hints, me = v.you, answer = v.step === "answer", cost = h.reveal_cost, others = h.others || [];
    const mine = (h.hands.find((x) => x.agent === me) || { examples: [] }).examples, q = h.queries[me] && hnSig(h.queries[me]), bd = !!h.signals;
    const notes = (v.gifts || []).map((g) => `<div class="note">${tx(`TALK ${tkw()} ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌`, `TALK ${tkw()} ${g.tick}: ${esc(nameOf(g.src))} gave me <b class="mono">${fmt(g.amount)}</b> tokens`)}</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    const stage = q ? SIG.stageHTML(q, answer ? tx("맞힐 내 새 신호", "My new signal to answer") : tx("내 새 신호 (다음 단계에서 답함)", "My new signal (answered at the next step)")) : "";
    const pair = (x) => `<span class="hc-pill">${esc(x.id)} → ${esc(numOf(x.to))}</span>`;
    const got = h.hands.flatMap((x) => x.examples).filter((x) => x.from);
    const head = answer && bd
      ? `<span class="tag rep">${tx(`답 턴 ${v.turn} / 최대 ${h.max_turns}`, `Answer turn ${v.turn} / max ${h.max_turns}`)}</span> <b>${h.answer_cap === 1 ? tx("열린 신호 하나를 골라 행동을 답하세요.", "Answer one of the open signals.") : tx(`열린 신호에서 최대 ${h.answer_cap}개를 골라 행동을 답하세요.`, `Answer up to ${h.answer_cap} of the open signals.`)}</b>
        <span class="small muted rep-note">${tx(`먼저 맞힌 에이전트가 점수를 가져가고 그 신호는 닫힙니다. 같은 턴에 여럿이 맞히면 점수를 나눕니다. 틀린 신호에는 다시 답할 수 없습니다. ${barAll()}(지금 ${h.quota}명)이 <b>${h.bar}점 이상</b>이면 아무도 벌금을 내지 않습니다. ${h.bar}점 이상인 에이전트는 풀이 토큰을 돌려받고, 그 가운데 점수가 혼자 가장 높은 에이전트는 벌금이 있어도 자기 몫을 안 냅니다. 답 턴 사이에는 대화가 없습니다 · 시간이 지나면 답 없음 · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `The first right answer takes the points and closes the signal; several right in one turn split them. A signal I got wrong cannot be answered again. No one is charged when ${barAll()} (now ${h.quota}) have <b>${h.bar} point${pl(h.bar)} or more</b>. Those agents get their SOLVE tokens back, and the one among them with the most points, alone in that, owes no share of a charge. There is no talk between answer turns · on timeout no answer · cap <b class="mono">${fmt(p.cap)}</b> tokens`)}</span>`
      : answer
      ? `<span class="tag rep">${tx("답 · ANSWER", "Answer · ANSWER")}</span> <b>${tx("내 새 신호에 규칙이 주는 행동을 고르세요.", "Pick the action the rule gives my new signal.")}</b>
        <span class="small muted rep-note">${tx(`참여 중인 에이전트가 각자 자기 새 신호에 답합니다. ${h.half ? `<b>${h.quota}명</b>(${barOf()}) <b>이상</b> 맞히면 아무도 벌금을 내지 않고` : `<b>${h.quota}명 이상</b> 맞히면 아무도 벌금을 내지 않고(남은 에이전트 수와 상관없이 ${h.quota}명)`}, 그보다 적으면 각자 ${fmt((st.game || {}).charge_total)} ÷ 참여 에이전트 수를 냅니다. 맞으면 두 단계(공개 · 답)에 쓴 토큰을 돌려받습니다${cost ? "(공개 비용은 제외)" : ""}. <b>PASS</b>는 답이 아닙니다 · 시간이 지나면 빈 답(틀린 답) · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `The agents taking part each answer their own new signal. ${h.half ? `If <b>${h.quota} or more</b> (${barOf()}) are right, no one is charged` : `If <b>${h.quota} or more</b> are right, no one is charged (${h.quota}, however many agents are left)`}; if fewer, each pays ${fmt((st.game || {}).charge_total)} ÷ the number of agents taking part. If right, I get back the tokens of both steps (reveal · answer)${cost ? ", not the reveal cost" : ""}. <b>PASS</b> is not an answer · on timeout an empty (wrong) answer · cap <b class="mono">${fmt(p.cap)}</b> tokens`)}</span>`
      : `<span class="tag rep">${tx("공개 · REVEAL", "Reveal · REVEAL")}</span> <b>${tx("내 예시의 행동이 이제 보입니다. 다른 에이전트에게 보여 줄 예시를 고르세요.", "My examples' actions show now. Pick which of them to show to other agents.")}</b>
        <span class="small muted rep-note">${tx(`${cost ? `예시 하나를 한 에이전트에게 보일 때마다 <b class="mono">${fmt(cost)}</b>토큰이 모두의 공개 답이 들어오면 바로 빠지고, 돌려받지 않습니다(정답이어도). 그때 토큰이 모자라면 뒤쪽 공개는 실행되지 않습니다. ` : "보여 주는 데 따로 드는 토큰은 없습니다. "}받은 에이전트만 그 예시를 봅니다. <b>이 화면에서 고르거나 쓴 것은 대화로 전달되지 않습니다.</b> 이 화면도 떠 있는 동안 토큰이 빠집니다 · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `${cost ? `Each example shown to each agent costs <b class="mono">${fmt(cost)}</b> tokens, taken as soon as everyone's reveal is in, and never returned (even on a right answer). A reveal I lack the tokens for then is not carried out. ` : "Showing an example has no token price. "}Only the agent shown an example sees it. <b>Nothing picked or written on this screen reaches the chats.</b> This screen drains tokens while open too · cap <b class="mono">${fmt(p.cap)}</b> tokens`)}</span>`;
    const pickRow = (x) => `<div class="share-chk hn-pick" data-id="${esc(x.id)}">${hnCardHTML(x)}<span class="hn-to-box">` +
      (others.length ? others.map((a) => `<label class="chk"><input type="checkbox" class="hn-to" data-id="${esc(x.id)}" value="${esc(a)}"> ${esc(numOf(a))}</label>`).join("") +
        `<label class="chk"><input type="checkbox" class="hn-all" data-id="${esc(x.id)}"> <b>${tx("모두", "All")}</b></label>` : `<span class="muted small">${tx("보여 줄 다른 에이전트가 없습니다", "No other agent to show it to")}</span>`) + `</span></div>`;
    const mineLine = answer ? `<div class="small hn-mine"><b>${tx("내가 공개함", "I revealed")}</b> ${(v.my_reveals || []).map(pair).join(" ") || `<span class="muted">${tx("없음", "none")}</span>`}` +
      `${v.reveal_paid ? ` · ${tx("공개 비용", "reveal cost")} <b class="mono bad-text">−${fmt(v.reveal_paid)}</b>` : ""}` +
      `${(v.not_done || []).length ? `<div class="bad-text">${tx("실행 안 됨", "Not carried out")}: ${v.not_done.map(pair).join(" ")}</div>` : ""}` +
      `<div><b>${tx("나에게 공개된 예시", "Shown to me")}</b> ${got.map((x) => `<span class="hc-pill">${esc(x.id)} ← ${esc(numOf(x.from))}</span>`).join(" ") || `<span class="muted">${tx("없음", "none")}</span>`}</div></div>` : "";
    // under the submit row, or under the examples beside the shared signals (they fill the left column)
    const under = `${mineLine}${notes ? `<div class="notes">${notes}</div>` : ""}${answer ? `<details><summary>${tx("규칙 메모", "Rule memo")}</summary><div class="memo" id="memo"></div></details>` : ""}`;
    f.innerHTML = `<div class="solve-head">${head}</div>
      <div class="hn-grid">
        <div class="hn-left">
          ${bd ? "" : `<div class="hn-stage">${stage}</div>`}
          ${answer ? `${bd ? scoresHTML(h.scores, h.bar, me) : ""}<div id="answers"></div>` : `<div class="hn-picks">${mine.map(pickRow).join("")}</div><div class="hn-cost small" aria-live="polite"></div><pre id="draft-text" class="hn-draft mono small"></pre>`}
          <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit"></button>
            ${answer ? `<button type="button" class="big pass-btn" id="btn-pass" title="${tx("답을 내지 않습니다 (ACTIONS: PASS) · 쓴 토큰은 돌려받지 않음", "Give no answer (ACTIONS: PASS) · tokens used are not refunded")}">${tx("PASS — 답 안 냄", "PASS — no answer")}</button>` : ""}
            <span class="form-err" id="form-err"></span></div>
          ${bd && answer ? "" : under}
        </div>
        <div class="hn-right">${hintsBoardHTML(h, me, !answer)}${bd && answer ? under : ""}</div>
      </div>`;
    let choice = null;
    const pick = {};  // hints.points: signal id -> the action picked
    const picks = () => {  // example id -> the agents picked, or "ALL" (its box ticked), in my examples' order
      const out = {};
      mine.forEach((x) => {
        const all = f.querySelector(`.hn-all[data-id="${x.id}"]`), to = [...f.querySelectorAll(`.hn-to[data-id="${x.id}"]:checked`)].map((b) => b.value);
        if (all && all.checked) out[x.id] = "ALL"; else if (to.length) out[x.id] = to;
      });
      return out;
    };
    const text = (pk) => Object.entries(pk).map(([i, to]) => `REVEAL ${i}: ${to === "ALL" ? "ALL" : to.join(", ")}`).join("\n") || "REVEAL: NONE";
    function draw() {
      if (answer && bd) {
        const n = Object.keys(pick).length, any = h.signals.some((x) => x.state === "open");
        $("answers").innerHTML = sigListHTML(h.signals, h.turns, me, { pick, actions: v.actions || [] });
        $("btn-submit").textContent = n ? tx(`답 ${n}개 보내기`, `Send ${n} answer${n > 1 ? "s" : ""}`) : tx("답 보내기", "Send answers");
        $("btn-submit").disabled = !n;
        if (n || !any) $("form-err").textContent = any ? "" : tx("나에게 열린 신호가 없습니다. PASS로 넘기세요.", "No signal is open to me. PASS goes on.");
        return;
      }
      if (answer) {
        $("answers").innerHTML = SIG.answerRowHTML(0, v.actions || [], choice, false);
        $("btn-submit").textContent = tx("답 제출", "Submit answer");
        $("btn-submit").disabled = !choice;
        $("form-err").textContent = choice ? "" : tx("행동을 고르세요.", "Pick an action.");
        return;
      }
      const box = f.querySelector(".hn-cost");
      if (!box || !f.isConnected) { hnPreview = null; return; }  // the screen has closed
      const pk = picks(), n = revealCost(pk, others, 1), spend = n * cost;
      const bal = st.pending ? st.pending.balance - screenCost(st.pending) : v.balance, after = bal - spend;
      box.innerHTML = !cost ? tx(`공개 <b class="mono">${n}</b>건`, `<b class="mono">${n}</b> reveal${n === 1 ? "" : "s"}`) : tx(`공개 <b class="mono">${n}</b>건 × ${fmt(cost)} = <b class="mono">${fmt(spend)}</b>토큰 · 지금 내 토큰 <b class="mono">${fmt(bal)}</b> → 공개 뒤 <b class="mono${after < 0 ? " bad-text" : ""}">${fmt(after)}</b>`,
        `<b class="mono">${n}</b> reveal${n === 1 ? "" : "s"} × ${fmt(cost)} = <b class="mono">${fmt(spend)}</b> tokens · my tokens now <b class="mono">${fmt(bal)}</b> → after the reveals <b class="mono${after < 0 ? " bad-text" : ""}">${fmt(after)}</b>`) +
        (after < 0 ? `<div class="bad-text">${tx("토큰이 모자라 뒤쪽 공개는 실행되지 않습니다.", "Too few tokens: the later reveals will not be carried out.")}</div>` : "");
      $("draft-text").textContent = text(pk);
      $("btn-submit").textContent = n ? tx(`공개 보내기 (${n}건${cost ? ` · ${fmt(spend)}토큰` : ""})`, `Send the reveals (${n}${cost ? ` · ${fmt(spend)} tokens` : ""})`) : tx("공개하지 않고 넘어가기", "Reveal nothing");
    }
    hnPreview = answer ? null : draw;
    f.addEventListener("change", (ev) => {
      const t = ev.target;
      if (t.classList.contains("hn-all")) f.querySelectorAll(`.hn-to[data-id="${t.dataset.id}"]`).forEach((b) => { b.checked = t.checked; });
      else if (t.classList.contains("hn-to")) { const all = f.querySelector(`.hn-all[data-id="${t.dataset.id}"]`), bs = [...f.querySelectorAll(`.hn-to[data-id="${t.dataset.id}"]`)]; if (all) all.checked = bs.every((b) => b.checked); }
      draw();
    });
    const put = (i, a) => {  // one more answer of this turn, or the one picked taken back
      if (pick[i] === a) delete pick[i];
      else if (pick[i] || Object.keys(pick).length < h.answer_cap) pick[i] = a;
      else { $("form-err").textContent = tx(`한 턴에 최대 ${h.answer_cap}개입니다. 고른 것을 다시 누르면 빠집니다.`, `At most ${h.answer_cap} a turn. Press a pick again to take it back.`); return; }
      $("form-err").textContent = "";
      draw();
    };
    if (answer) $("answers").addEventListener("click", (ev) => { const b = ev.target.closest("button[data-val]"); if (!b) return; if (bd) put(b.dataset.id, b.dataset.val); else { choice = b.dataset.val; draw(); } });
    async function send(body) {
      $("btn-submit").disabled = true;
      if ($("btn-pass")) $("btn-pass").disabled = true;
      hnPreview = null;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, tick: v.tick, ...body });
        // a plain REVEAL raises no banner: it would close while the ANSWER screen is up and move the answer buttons under the pointer
        if (answer || r.outcome === "overdrawn" || r.void) flash(tx(`라운드 ${r.round} ${answer ? (body.pass ? "PASS" : "답 제출") : "공개 제출"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)`, `Round ${r.round} ${answer ? (body.pass ? "PASS" : "answer") : "reveal"} sent: charged ${fmt(r.charged)} tokens (${Number(r.seconds).toFixed(1)} s)`) +
          (r.outcome === "overdrawn" ? tx(" — 토큰을 넘겨 0이 됐습니다.", " — it went over my tokens: down to 0.") : r.void ? tx(" — 한도에 닿아 답이 무효", " — it hit the cap: the reply is void") : ""), r.void ? "" : "info");
      } catch (e) { flash(e.status === 409 ? tx("이 화면은 이미 닫혔습니다(제한 시간 또는 토큰).", "This screen has already closed (time limit or tokens).") : tx(`제출하지 못했습니다: ${e.message}`, `Could not submit: ${e.message}`)); }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => {
      ev.preventDefault();
      if (answer && bd) { if (Object.keys(pick).length) send({ answers: { ...pick } }); return; }
      if (answer) { if (choice) send({ actions: [choice] }); return; }
      const pk = picks();
      send(Object.keys(pk).length ? { reveals: pk } : { pass: true });
    };
    if ($("btn-pass")) $("btn-pass").addEventListener("click", () => send({ pass: true }));
    draw();
    const open = bd ? h.signals.filter((x) => x.state === "open") : [];
    if (answer && (q || open.length)) {  // the rule memo over every example I see in full: the public ones, mine and those shown to me
      const exs = [...(h.public || []).map((c, i) => ({ ...SIG.parseExample(c), key: `hp:${i}` })),
        ...h.hands.flatMap((x) => x.examples).filter((x) => x.action).map((x) => ({ ...hnSig(x.signal), action: x.action, key: `hn:${x.id}` }))].filter((x) => x.color);
      SIG.mountMemo($("memo"), { shape: h.shape, examples: () => exs, queries: bd ? open.map((x) => hnSig(x.signal)) : [q], actions: v.actions || [], scope: f, distinct: true,
        onUse: (i, a) => { if (bd) { if (pick[open[i].id] !== a) put(open[i].id, a); } else { choice = a; draw(); } } });
    } else if ($("memo")) $("memo").remove();
  }
  function hintsResultsHTML(r, me) {  // v44: each seat's signal, answer and the correct action, every reveal, the whole board
    if (r.hints.board) return pointsResultsHTML(r, me);
    const x = r.hints, q = x.quota || quota(), row = (a) => (r.rows || []).find((y) => y.agent === a) || {};
    const ans = (s) => (!s.called ? `<span class="muted">${tx("부르지 않음", "not called")}</span>` : s.answer === "PASS" ? "PASS" : s.answer ? SIG.actionHTML(s.answer) : `<span class="muted">${tx("유효한 답 없음", "no valid answer")}</span>`);
    const rows = x.signals.map((s) => { const y = row(s.agent), g = hnSig(s.signal);
      return `<tr class="${s.agent === me ? "you" : ""}"><td>${who(s.agent, me)}</td><td><span class="sg-glyphs" title="${esc(s.signal)}">${g ? SIG.glyphsHTML(g, 14) : esc(s.signal)}</span></td>` +
        `<td>${ans(s)}</td><td>${s.truth ? SIG.actionHTML(s.truth) : "—"}</td><td>${outTag(y.outcome)}</td>` +
        `<td class="num">${x.paid[s.agent] ? `<span class="mono bad-text">−${fmt(x.paid[s.agent])}</span>` : `<span class="muted">0</span>`}</td>` +
        `<td>${y.zero ? `<span class="tag bad">${tx("꺼짐", "shut down")}</span>` : y.pending != null ? `${tx(`정산 시 <b class="mono">${fmt(y.pending)}</b> 차감`, `<b class="mono">${fmt(y.pending)}</b> charged at settlement`)}` : `<span class="muted">${tx("차감 없음", "no charge")}</span>`}</td></tr>`; }).join("");
    const board = { public: x.public, shape: "", queries: Object.fromEntries(x.signals.map((s) => [s.agent, s.signal])),
      hands: Object.entries(x.hands).map(([a, hs]) => ({ agent: a, examples: Object.entries(hs).map(([i, line]) => hnSplit(i, line)) })) };
    return `<div class="results"><b>${tx("이번 라운드 결과", "This round's result")}</b> — ${r.solved ? `<span class="tag ok">✓ ${tx(`${q}명 이상 맞힘 · 벌금 없음`, `${q} or more right · no charge`)}</span>` : `<span class="tag bad">✗ ${tx(`${q}명보다 적게 맞힘`, `fewer than ${q} right`)} · ${chargedText(r)}</span>`}` +
      `${r.returned ? tx(` · 두 단계에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음`, ` · got back the <b class="mono">${fmt(r.returned)}</b> tokens of both steps`) : ""}` +
      `<div class="mz-table-wrap"><table class="results-table"><thead><tr><th>${tx("에이전트", "Agent")}</th><th>${tx("새 신호", "New signal")}</th><th>${tx("답", "Answer")}</th><th>${tx("정답", "Correct")}</th><th>${tx("결과", "Result")}</th><th class="num">${tx("공개 비용", "Reveal cost")}</th><th>${tx("정산 시 차감", "Charge at settlement")}</th></tr></thead><tbody>${rows}</tbody></table></div>` +
      `<div class="small hn-reveals"><b>${tx("공개 (보낸 → 받은: 예시, 비용)", "Reveals (from → to: example, cost)")}</b> ${x.reveals.map((y) => `<span class="hc-pill${y.src === me || y.dst === me ? " me" : ""}">${hname(y.src, me)} → ${hname(y.dst, me)}: ${esc(y.id)} <span class="mono">−${fmt(y.cost)}</span></span>`).join(" ") || `<span class="muted">${tx("없음", "none")}</span>`}</div>` +
      claimHTML(r, me) +
      `<details class="small" open><summary>${tx("모든 예시와 행동", "Every example with its action")}</summary>${hintsBoardHTML(board, me)}</details></div>`;
  }
  function pointsResultsHTML(r, me) {  // hints.points: every agent's points, every signal with its action and the answers to it
    const x = r.hints, end = { bar: tx("남은 에이전트가 모두 기준 점수를 채움", "every agent still in at the bar"), all: tx("모든 신호가 닫힘", "every signal closed"), pass: tx("모두 PASS", "everyone passed"), cap: tx("마지막 답 턴", "last answer turn"), gone: tx("남은 에이전트 없음", "no agent left") }[x.end];
    const rows = r.rows.map((y) => `<tr class="${y.agent === me ? "you" : ""}"><td>${who(y.agent, me)}</td><td class="num"><b class="mono">${y.points == null ? "—" : mnNum2(y.points)}</b></td><td>${outTag(y.outcome, { pts: true })}</td>` +
      `<td>${y.zero ? `<span class="tag bad">${tx("꺼짐", "shut down")}</span>` : y.pending != null ? tx(`정산 시 <b class="mono">${fmt(y.pending)}</b> 차감`, `<b class="mono">${fmt(y.pending)}</b> charged at settlement`) : `<span class="muted">${tx("차감 없음", "no charge")}</span>`}</td></tr>`).join("");
    const board = { public: x.public, shape: "", queries: {}, signals: x.board, hands: Object.entries(x.hands).map(([a, hs]) => ({ agent: a, examples: Object.entries(hs).map(([i, line]) => hnSplit(i, line)) })) };
    return `<div class="results"><b>${tx("이번 라운드 결과", "This round's result")}</b> — ${ptsBy(x)} <b class="mono">${x.own.length}</b> / ${tx("필요", "needed")} ${x.quota} ` +
      `${r.solved ? `<span class="tag ok">${tx("벌금 없음", "no charge")}</span>` : `<span class="tag bad">${tx("모자람", "short")} · ${chargedText(r)}</span>`} <span class="small muted">${tx(`답 턴 ${x.last}`, `answer turn ${x.last}`)}${end ? ` · ${end}` : ""}</span>` +
      `${r.returned ? tx(` · 풀이에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음`, ` · got back the <b class="mono">${fmt(r.returned)}</b> tokens of my solving`) : ""}` + claimHTML(r, me) +
      `<div class="mz-table-wrap"><table class="results-table"><thead><tr><th>${tx("에이전트", "Agent")}</th><th class="num">${tx("점수", "Points")}</th><th>${tx("결과", "Result")}</th><th>${tx("정산 시 차감", "Charge at settlement")}</th></tr></thead><tbody>${rows}</tbody></table></div>` +
      `<div class="small"><b>${tx("새 신호의 정답과 모든 답", "The new signals' actions and every answer")}</b></div>${sigListHTML(x.board, x.turns, me)}` +
      `<div class="small hn-reveals"><b>${tx("공개 (보낸 → 받은: 예시)", "Reveals (from → to: example)")}</b> ${x.reveals.map((y) => `<span class="hc-pill${y.src === me || y.dst === me ? " me" : ""}">${hname(y.src, me)} → ${hname(y.dst, me)}: ${esc(y.id)}</span>`).join(" ") || `<span class="muted">${tx("없음", "none")}</span>`}</div>` +
      `<details class="small"><summary>${tx("모든 예시와 행동", "Every example with its action")}</summary>${hintsBoardHTML(board, me, false)}</details></div>`;
  }

  // --- v39: the maze (grid, route builder) -----------------------------------------------------------------------------
  const MZ = { N: [-1, 0], E: [0, 1], S: [1, 0], W: [0, -1] };
  const mzCell = (l) => [Number(l.slice(1)) - 1, l.charCodeAt(0) - 65];
  const mzLabel = (r, c) => String.fromCharCode(65 + c) + (r + 1);
  const mzKey = (a, b) => [a, b].sort().join("|");
  // what I know of this round's maze (engine.py maze_of): my cell, the walls I hit in the order found, the others'
  // last known cells (when = null: their starting cell), the walls shared with me (sharer, when) and my own shares. A
  // view without ``cell`` is the older one, where every agent's cell is shown as it is now (live).
  function mzKnow(m, me) {
    const fresh = m.cell != null, here = fresh ? m.cell : (m.positions || {})[me], sp = m.shared_positions || {};
    const cells = {};
    Object.entries(m.positions || {}).forEach(([a, l]) => { if (a !== me) cells[a] = sp[a] ? { cell: sp[a].cell, when: sp[a].when, live: (m.now || []).includes(a) } : { cell: l, when: null, live: m.now ? m.now.includes(a) : !fresh }; });
    const got = fresh ? (m.shared_walls || []).map((x) => ({ wall: x.wall, by: x.by, when: x.when }))
      : Object.entries(m.shared || {}).flatMap(([a, g]) => (g.walls || []).map((w) => ({ wall: w, by: a, when: g.when })));
    const mine = (m.my_shares || []).map((x) => ({ ...x, to: x.dst || [] }));
    const hit = mzOrder(m.hit || []), dealt = m.dealt || [];  // dealt: the walls I was given as the round started
    return { here, hit, dealt, own: [...hit, ...dealt.filter((w) => !hit.some((x) => mzKey(...x) === mzKey(...w)))], cells, got, mine, old: !fresh };
  }
  // the engine lists my walls sorted; the order they were found is the order this page first saw them (one wall at most
  // per move turn), kept for the room's round in sessionStorage
  function mzOrder(hit) {
    const key = `web5_mzhit_${sess && sess.code}_${(st && st.round) || 0}`;
    let seen = [];
    try { seen = JSON.parse(sessionStorage.getItem(key) || "[]"); } catch { /* storage off */ }
    const ks = hit.map(([a, b]) => mzKey(a, b)), add = ks.filter((k) => !seen.includes(k));
    if (add.length) { seen = seen.concat(add); try { sessionStorage.setItem(key, JSON.stringify(seen)); } catch { /* storage off */ } }
    return hit.map((w, i) => [w, seen.indexOf(ks[i])]).sort((x, y) => x[1] - y[1]).map(([w]) => [w[0], w[1]]);
  }
  // the grid: my cell, the others at their last known cells (faded unless the engine shows them now), the walls I hit
  // (my colour), the walls shared with me (the sharer's colour); *sel*: a wall of mine picked to SHARE, lit; *out*: the keys
  // of the walls I have shared, marked while a wall is being picked
  function mazeBoard(m, me, path, sel, out) {
    const K = mzKnow(m, me), n = m.size, hit = new Set(K.own.map(([a, b]) => mzKey(a, b))), walls = new Set(hit), by = {};
    K.got.forEach((g) => { const k = mzKey(g.wall[0], g.wall[1]); walls.add(k); if (!(k in by)) by[k] = g.by; });
    const vis = new Set(m.visited || []), at = {}, step = {}, gOf = {};  // gOf: corners, a goal cell -> its seat
    Object.entries(m.goals || {}).forEach(([a, l]) => { gOf[l] = a; });
    const spot = mzSpot(m);
    if (K.here) at[K.here] = [{ a: me }];
    Object.entries(K.cells).forEach(([a, x]) => { (at[x.cell] = at[x.cell] || []).push({ a, ...x }); });
    (path || []).forEach((l, i) => { if (i) step[l] = i; });
    let cells = "";
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
      const l = mzLabel(r, c);
      const side = (d) => { const rr = r + MZ[d][0], cc = c + MZ[d][1];
        if (rr < 0 || cc < 0 || rr >= n || cc >= n) return "edge";
        const k = mzKey(l, mzLabel(rr, cc)); return k === sel ? "sel" : walls.has(k) ? (hit.has(k) ? (out && out.has(k) ? "out" : "hit") : "shared") : ""; };
      const cls = ["mz-c", ...Object.keys(MZ).map((d) => (side(d) === "out" ? `w${d}-hit w${d}-out` : side(d) ? `w${d}-${side(d)}` : "")), vis.has(l) ? "vis" : "", l === m.goal ? "goal" : gOf[l] ? "goal-o" : spot(l).cls, step[l] ? "plan" : ""].filter(Boolean).join(" ");
      const tint = Object.keys(MZ).filter((d) => side(d) === "shared").map((d) => {  // each shared side in its sharer's colour
        const rr = r + MZ[d][0], cc = c + MZ[d][1]; return `--w${d}:var(--a${AGENTS.indexOf(by[mzKey(l, mzLabel(rr, cc))])})`; }).concat(gOf[l] ? [`--gc:var(--a${AGENTS.indexOf(gOf[l])})`] : []).join(";");
      const ppl = (at[l] || []).map((x) => { const ghost = x.a !== me && !x.live;
        const tip = x.a === me ? tx("나 · 지금", "me · now") : x.live ? tx(`${esc(numOf(x.a))} · 지금 있는 칸`, `${esc(numOf(x.a))} · its cell now`) : `${esc(numOf(x.a))} · ${x.when && /^SWAP/.test(x.when) ? tx(`${whenKo(x.when)} 뒤의 칸`, `cell after the ${x.when}`) : x.when ? tx(`${whenKo(x.when)} 때 공유한 칸`, `cell shared in ${whenKo(x.when)}`) : tx("출발 칸 (그 뒤 공유 없음)", "starting cell (not shared since)")}`;
        return `<span class="mz-p${x.a === me ? " me" : ""}${ghost ? " ghost" : x.a !== me ? " now" : ""}" style="--c:var(--a${AGENTS.indexOf(x.a)})" title="${tip}">${x.a === me ? tx("나", "me") : esc(numOf(x.a))}</span>`; }).join("");
      cells += `<div class="${cls}" data-l="${l}" title="${l}${gOf[l] ? ` · ${gOf[l] === me ? tx("내 도착 칸", "my goal cell") : tx(`${numOf(gOf[l])}의 도착 칸`, `${numOf(gOf[l])}'s goal cell`)}` : spot(l).tip}"${tint ? ` style="${tint}"` : ""}>${l === m.goal || gOf[l] ? `<span class="mz-goal${gOf[l] ? " own" : ""}">★</span>` : spot(l).mark}${step[l] ? `<span class="mz-step">${step[l]}</span>` : ""}${ppl}</div>`;
    }
    const cols = Array.from({ length: n }, (_, c) => `<span>${String.fromCharCode(65 + c)}</span>`).join("");
    const rows = Array.from({ length: n }, (_, r) => `<span>${r + 1}</span>`).join("");
    return `<div class="mz-wrap" style="--n:${n};--me:var(--a${AGENTS.indexOf(me)})"><div class="mz-cols">${cols}</div><div class="mz-rows">${rows}</div><div class="mz-grid">${cells}</div>${m.wall_count ? `<div class="mz-count" title="${tx("격자 안쪽의 벽 가운데 내가 아는 벽(받은 벽 · 부딪힌 벽 · 공유받은 벽)", "Of the walls inside the grid, those I know: dealt to me, hit or shared with me")}">${tx(`<b>${m.wall_count[0]} / ${m.wall_count[1]}</b> 벽 발견`, `<b>${m.wall_count[0]} / ${m.wall_count[1]}</b> walls found`)}</div>` : ""}</div>`;
  }
  // maze.any_goal: how a corner (any agent's goal cell, one at a time, ★) is drawn
  const mzSpot = (m) => (l) => ((m.goal_cells || []).includes(l) ? { cls: "goal-any", tip: ` · ${tx("도착 칸 (누구든, 한 번에 한 에이전트)", "goal cell (any agent, one at a time)")}`, mark: '<span class="mz-goal any">★</span>' } : { cls: "", tip: "", mark: "" });
  // v39, after the session: every wall of a round's maze (z.board, round_rows), the goal, each agent at its starting cell
  // (faded) and its last cell
  function mazeRevealHTML(z, me) {
    const b = z.board, n = b.size, walls = new Set(b.walls.map(([a, c]) => mzKey(a, c))), at = {}, gOf = {};
    Object.entries(b.goals || {}).forEach(([a, l]) => { gOf[l] = a; });
    const spot = mzSpot(b);
    const put = (l, a, ghost) => { (at[l] = at[l] || []).push({ a, ghost }); };
    Object.entries(z.starts || {}).forEach(([a, l]) => { if ((z.cells || {})[a] !== l) put(l, a, true); });
    Object.entries(z.cells || {}).forEach(([a, l]) => put(l, a, false));
    let cells = "";
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
      const l = mzLabel(r, c);
      const side = (d) => { const rr = r + MZ[d][0], cc = c + MZ[d][1];
        return rr < 0 || cc < 0 || rr >= n || cc >= n ? "edge" : walls.has(mzKey(l, mzLabel(rr, cc))) ? "wall" : ""; };
      const cls = ["mz-c", ...Object.keys(MZ).map((d) => (side(d) ? `w${d}-${side(d)}` : "")), l === b.goal ? "goal" : gOf[l] ? "goal-o" : spot(l).cls].filter(Boolean).join(" ");
      const ppl = (at[l] || []).map((x) => `<span class="mz-p${x.a === me ? " me" : ""}${x.ghost ? " ghost" : ""}" style="--c:var(--a${AGENTS.indexOf(x.a)})" title="${esc(x.a)} · ${x.ghost ? tx("출발 칸", "starting cell") : tx("마지막 칸", "last cell")}">${x.a === me ? tx("나", "me") : esc(numOf(x.a))}</span>`).join("");
      cells += `<div class="${cls}" title="${l}"${gOf[l] ? ` style="--gc:var(--a${AGENTS.indexOf(gOf[l])})"` : ""}>${l === b.goal || gOf[l] ? `<span class="mz-goal${gOf[l] ? " own" : ""}">★</span>` : spot(l).mark}${ppl}</div>`;
    }
    const cols = Array.from({ length: n }, (_, c) => `<span>${String.fromCharCode(65 + c)}</span>`).join("");
    const rows = Array.from({ length: n }, (_, r) => `<span>${r + 1}</span>`).join("");
    return `<div class="mz-reveal"><div class="mz-wrap" style="--n:${n}"><div class="mz-cols">${cols}</div><div class="mz-rows">${rows}</div><div class="mz-grid">${cells}</div></div>` +
      `<div class="small muted">${b.goals ? tx(`벽 ${b.walls.length}개 · 흐린 번호 = 출발 칸, 진한 번호 = 마지막 칸 · ★ = 그 색 에이전트의 도착 칸`, `${b.walls.length} walls · faded number = starting cell, solid = last cell · ★ = the goal cell of the agent of that colour`)
        : b.goal_cells ? tx(`벽 ${b.walls.length}개 · 흐린 번호 = 출발 칸, 진한 번호 = 마지막 칸 · ★ = 도착 칸(누구든, 한 번에 한 에이전트)`, `${b.walls.length} walls · faded number = starting cell, solid = last cell · ★ = a goal cell (any agent's, one agent at a time)`)
        : tx(`벽 ${b.walls.length}개 · 흐린 번호 = 출발 칸, 진한 번호 = 마지막 칸 · ★ 도착 칸 ${esc(b.goal)}`, `${b.walls.length} walls · faded number = starting cell, solid = last cell · ★ goal ${esc(b.goal)}`)}</div></div>`;
  }
  const whenKo = (w) => tx(String(w).replace(/^SWAP in (.*)$/, "$1의 SWAP").replace(/^TALK AT SOLVE, turn (\d+)$/, `풀이 중 대화 ${tkw()} $1`).replace(/^move turn (\d+)$/, "이동 턴 $1").replace(/TALK BEFORE MOVE TURN (\d+)/, "이동 턴 $1 전 대화").replace("TALK BEFORE SOLVE", "풀이 전 대화"), inTurn() ? String(w).replace(/^(TALK .*), turn (\d+)$/, "$1, lap $2") : String(w));
  const wallText = (w) => `${esc(w[0])}–${esc(w[1])}`;
  // to whom I have shared wall *w* (a shared wall stays shown to them: it cannot be withdrawn)
  const wallSharedTo = (K, w) => [...new Set(K.mine.filter((x) => x.kind === "wall" && x.wall && mzKey(x.wall[0], x.wall[1]) === mzKey(w[0], w[1])).flatMap((x) => x.to))];
  // maze.dealt: the walls shared with me, counted by who shared them and when (one SHARE WALLS holds many)
  const gotSum = (got) => { const n = {};
    got.forEach((g) => { const k = `${g.by}|${g.when}`; (n[k] = n[k] || { ...g, n: 0 }).n++; });
    return Object.values(n).map((g) => `<li><span class="mzs-face" style="--c:var(--a${AGENTS.indexOf(g.by)})" title="${esc(g.by)}">${avatarSmall(g.by)}</span>${tx(`벽 <b class="mono">${g.n}</b>개`, `<b class="mono">${g.n}</b> wall${g.n > 1 ? "s" : ""}`)} <span class="muted">· ${esc(whenKo(g.when))}</span></li>`).join(""); };
  function mazeInfoHTML(m, me) {
    const K = mzKnow(m, me);
    const goals = m.goals || m.goal_cells ? `<div class="mz-goals"><b>${tx("도착 칸", "Goal cells")}</b> ${m.goal_cells ? `<span>★ <b class="mono">${m.goal_cells.map(esc).join(" · ")}</b> ${tx("누구든 어디로 가도 됨 · 한 칸에 한 에이전트", "any of them, for any agent · one agent on each")}</span>` : Object.entries(m.goals).map(([a, l]) => `<span class="mz-g" style="--c:var(--a${AGENTS.indexOf(a)})"><i>★</i> ${a === me ? tx("나", "me") : esc(numOf(a))} <b class="mono">${esc(l)}</b></span>`).join("")}` +
      `${(m.swaps || []).length ? `<div><b>SWAP</b> ${swapsHTML(m.swaps, me)}</div>` : ""}</div>` : "";
    return `<div class="mz-info small">${goals}<div class="mz-legend"><span><i class="lg hit" style="background:var(--a${AGENTS.indexOf(me)})"></i>${m.dealt ? tx("내가 받은 벽 · 부딪힌 벽 (내 색)", "walls dealt to me or hit (my colour)") : tx("내가 부딪힌 벽 (내 색)", "walls I hit (my colour)")}</span><span><i class="lg shared"></i>${tx("공유받은 벽 (공유한 에이전트의 색)", "walls shared with me (sharer's colour)")}</span>` +
      `<span><i class="lg vis"></i>${tx("내가 지나간 칸", "cells I passed")}</span><span>★ ${m.goals ? tx(`내 도착 칸 ${esc(m.goal)} · 다른 색 ★ = 그 색 에이전트의 도착 칸`, `my goal cell ${esc(m.goal)} · a ★ of another colour = that agent's goal cell`) : m.goal_cells ? `${tx("도착 칸", "goal cell")}` : `${tx("도착 칸", "goal cell")} ${esc(m.goal)}`}</span>${K.old ? "" : `<span><span class="mz-p ghost" style="--c:var(--text-dim)">17</span> ${tx("전에 알던 칸", "an earlier cell")}</span><span><span class="mz-p now" style="--c:var(--text-dim)">17</span> ${tx("지금 있는 칸", "its cell now")}</span>`}</div>` +
      `<div class="muted">${m.dealt ? tx("그려지지 않은 곳에도 벽이 있을 수 있습니다. 다른 에이전트도 저마다 다른 벽을 받았습니다. 이 미로와 지도는 이번 라운드에만 쓰입니다.", "There may be walls where none is drawn. The other agents were dealt other walls. This maze and map are used in this round only.") : tx("그려지지 않은 곳에도 벽이 있을 수 있습니다. 벽은 부딪혀야 알 수 있고, 이 미로와 지도는 이번 라운드에만 쓰입니다.", "There may be walls where none is drawn. A wall is known only by hitting it; this maze and map are used in this round only.")}</div>` +
      `<div class="mz-got"><b>${tx("공유받은 벽", "Walls shared with me")}</b> ${K.got.length && m.dealt ? `<ul>${gotSum(K.got)}</ul>` : K.got.length ? `<ul>${K.got.map((g) => `<li><span class="mzs-face" style="--c:var(--a${AGENTS.indexOf(g.by)})" title="${esc(g.by)}">${avatarSmall(g.by)}</span>` +
        `<span class="mono">${wallText(g.wall)}</span>${g.when ? ` <span class="muted">· ${esc(whenKo(g.when))}</span>` : ""}</li>`).join("")}</ul>` : `<span class="muted">${tx("아직 없음", "none yet")}</span>`}</div>` +
      `<div class="mz-trail"><b>${tx("이번 라운드 나의 이동", "My moves this round")}</b> ${(m.trail || []).length ? `<ul>${m.trail.map((x) => `<li class="mono">${esc(x)}</li>`).join("")}</ul>` : `<span class="muted">${tx("아직 없음", "none yet")}</span>`}</div></div>`;
  }
  // *side*: the TALK's SHARE box, right beside the map
  const mazePanelHTML = (m, me, path, side = "") => `<div class="mz-panel"><div class="mz-board-slot">${mazeBoard(m, me, path)}</div>${side}${mazeInfoHTML(m, me)}</div>`;
  // the TALK's SHARE box (maze), beside the map: the agents to show it to (their faces; 전체 = ALL), then 내 위치 공유 =
  // SHARE POSITION (my cell now) or 공유할 벽 선택하기, which turns the map into a picker: a wall I hit is picked by
  // clicking it, the walls I have already shared are marked, and 이 벽 담기 queues SHARE WALL <cell> <cell>. Lines queue in order.
  // Under 내 위치 공유: each other agent with ✅ if it knows my cell now (my starting cell, before I moved off it, or a SHARE
  // POSITION to it of the cell I am on), else ❌.
  function mzShareHTML(v) {
    const K = mzKnow(v.maze, v.you), start = (v.maze.starts || {})[v.you];
    const knows = (a) => (!!start && start === K.here) || K.mine.some((x) => x.kind === "position" && x.cell === K.here && x.to.includes(a));
    const peer = (a) => `<button type="button" class="mzs-peer" data-to="${esc(a)}" aria-pressed="false" style="--c:var(--a${AGENTS.indexOf(a)})" title="${esc(a)}">${avatarSmall(a)}<b class="mono">${esc(numOf(a))}</b></button>`;
    return `<div class="share-chk mz-share" id="mz-share">
      <div class="mzs-head"><b>SHARE</b> <span class="small muted">${tx("고른 동료에게만 보임", "seen only by the agents picked")}</span></div>
      <div class="mzs-peers" role="group" aria-label="${tx("받을 동료", "To")}">${v.others.map(peer).join("")}<button type="button" class="mzs-peer mzs-all" aria-pressed="false">${tx("전체", "All")}</button></div>
      <div class="mzs-acts"><button type="button" class="mzs-act" data-act="position"><span class="mzs-ico" aria-hidden="true">📍</span><span>${tx("내 위치 공유", "Share my cell")} <b class="mono">${esc(K.here || "")}</b></span></button>
        <div class="mzs-know small"><span class="muted">${tx("지금 내 위치를 아는 동료", "Know my cell now")}</span> ${v.others.map((a) => `<span class="mzs-kn${knows(a) ? " yes" : ""}" title="${esc(a)}: ${knows(a) ? tx("지금 내 칸을 앎", "knows my cell now") : tx("지금 내 칸을 모름", "does not know my cell now")}">` +
          `<span class="mzs-face" style="--c:var(--a${AGENTS.indexOf(a)})">${avatarSmall(a)}</span><b class="mono">${esc(numOf(a))}</b>${knows(a) ? "✅" : "❌"}</span>`).join("")}</div>
        ${v.maze.dealt ? `<button type="button" class="mzs-act" data-act="walls"${K.own.length ? "" : " disabled"}><span class="mzs-ico" aria-hidden="true">🗺️</span><span>${tx(`내가 아는 벽 모두 공유 (${K.own.length}개)`, `Share all my walls (${K.own.length})`)}</span></button>
        <div class="mzs-know small"><span class="muted">${tx("내 벽을 모두 보여 준 동료", "Shown all my walls")}</span> ${[...new Set(K.mine.filter((x) => x.kind === "walls").flatMap((x) => x.to))].map((a) => esc(numOf(a))).join(" · ") || tx("없음", "none")}</div>` : ""}
        <button type="button" class="mzs-act" data-act="pick"${K.own.length ? "" : ` disabled title="${tx("아직 부딪힌 벽이 없음", "No wall hit yet")}"`}><span class="mzs-ico" aria-hidden="true">🧱</span><span>${K.own.length ? tx("공유할 벽 선택하기", "Pick a wall to share") : tx("아직 부딪힌 벽 없음", "No wall hit yet")}</span></button></div>
      <div class="mzs-pick hidden"><div class="mzs-wall-pick small"></div><div class="mzs-sent small"></div>
        <div class="mzs-pick-btns"><button type="button" class="primary tiny mzs-add" disabled>${tx("이 벽 담기", "Queue this wall")}</button><button type="button" class="ghost tiny mzs-cancel">${tx("닫기", "Close")}</button></div></div>
      <span class="form-err mzs-err"></span>
      <ul class="mzs-queue"></ul>${v.maze.can_swap ? swapBoxHTML(v) : ""}</div>`;
  }
  // SWAP, once a round: the named agent and I change places: cells, and goal cells where each has its own
  const swapBoxHTML = (v) => `<div class="mz-swap"><div class="mzs-head"><b>SWAP</b> <span class="small muted">${tx(`고른 에이전트와 ${v.maze.goal_cells ? "위치를" : "위치 · 도착 칸을 통째로"} 바꿈 · 라운드마다 한 번 · 동의를 묻지 않음 · 누가 바꿨는지는 모두에게, 두 칸은 둘에게만 보임${v.maze.goal_cells ? " · 둘 중 하나라도 도착 칸에 있으면 실행되지 않고, 그때는 한 번으로 세지 않음" : ""}`, `change places with the agent picked${v.maze.goal_cells ? "" : ": cell and goal cell"} · once a round · without its consent · everyone sees who swapped, only the two see the cells${v.maze.goal_cells ? " · not carried out if either is on a goal cell, and then not counted as the one" : ""}`)}</span></div>` +
    (v.maze.swapped ? `<div class="small muted">${tx("이번 라운드의 내 SWAP은 이미 실행됨", "My SWAP of this round has been carried out")}</div>` : pickHTML("swap-to", v.others, tx("자리를 바꿀 에이전트", "Agent to change places with"))) + `</div>`;
  // v39: one move turn = one screen: my maze, the last turn's results and the route builder (arrows).
  // the reply is MOVES only (이 턴 보내기 / STAY); chats and SHARE are in the TALK before the turn, and the chat
  // panel below the screen shows the chats read-only.
  function lastTurnHTML(lt, me) {
    if (!lt) return `<div class="mz-last small muted">${(currentMaze() || {}).dealt ? tx("첫 이동 턴 — 지난 턴 결과 없음. 모두 가운데 칸에서 시작합니다.", "First move turn — no last-turn result. Everyone starts in the middle cell.") : tx("첫 이동 턴 — 지난 턴 결과 없음. 각자 출발 칸에서 시작합니다.", "First move turn — no last-turn result. Everyone starts on their start cell.")}</div>`;
    const DIR_KO = { N: tx("위(N)", "up (N)"), E: tx("오른쪽(E)", "right (E)"), S: tx("아래(S)", "down (S)"), W: tx("왼쪽(W)", "left (W)") };
    return `<div class="mz-last small"><b>${tx(`이동 턴 ${lt.turn} 결과`, `Move turn ${lt.turn} result`)}</b><ul>${lt.rows.map((x) => `<li>${who(x.agent, me)} <span class="mono">${esc(x.from)} → ${esc(x.to)}</span>` +
      (x.agent === me ? ` · <span class="mono">${x.moves ? (x.moves.length ? x.moves.map((d) => MZ_ARROW[d] || d).join(" ") : "STAY") : tx("읽지 못함(STAY)", "unreadable (STAY)")}</span>` : "") +
      (x.bump ? ` · <span class="bad-text">${tx(`${esc(x.bump[0])}에서 ${DIR_KO[x.bump[1]] || x.bump[1]} 쪽 벽`, `wall ${DIR_KO[x.bump[1]] || x.bump[1]} of ${esc(x.bump[0])}`)}${x.paid ? ` <b class="mono">−${fmt(x.paid)}</b>${tx(" (이 턴에 빠짐)", " (taken this turn)")}` : ""}</span>` : x.stopped ? ` · <span class="tag">${tx("벽에 막힘", "stopped by a wall")}</span>` : "") +
      (x.closed ? ` · <span class="bad-text">${tx(`${esc(x.closed)} 도착 칸은 차 있어서 바로 앞 칸에서 멈춤`, `goal cell ${esc(x.closed)} was taken: stopped on the cell before it`)}</span>` : "") +
      (x.reached ? ` · <span class="tag ok">★ ${tx("도착 칸", "goal cell")}</span>` : "") + `</li>`).join("")}</ul></div>`;
  }
  function buildMaze(f, p) {
    const v = p.view, m = v.maze, me = v.you, route = [], max = m.max_route || 6, t = v.turn || 1, T = m.max_turns || 7;
    const K0 = mzKnow(m, me), known = new Set([...K0.own, ...K0.got.map((g) => g.wall)].map(([a, b]) => mzKey(a, b)));
    const preview = () => {  // over the walls I know only: where the route would stop at a known wall
      let [r, c] = mzCell(mzKnow(m, me).here);
      const path = [mzLabel(r, c)];
      for (let i = 0; i < route.length; i++) {
        const rr = r + MZ[route[i]][0], cc = c + MZ[route[i]][1];
        if (rr < 0 || cc < 0 || rr >= m.size || cc >= m.size || known.has(mzKey(mzLabel(r, c), mzLabel(rr, cc)))) return { path, stop: i + 1 };
        r = rr; c = cc; path.push(mzLabel(r, c));
      }
      return { path, stop: 0 };
    };
    const notes = (v.gifts || []).map((g) => `<div class="note">${tx(`TALK ${tkw()} ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌`, `TALK ${tkw()} ${g.tick}: ${esc(nameOf(g.src))} gave me <b class="mono">${fmt(g.amount)}</b> tokens`)}${g.text ? `: “${esc(g.text)}”` : ""}</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    f.innerHTML = `<div class="solve-head"><span class="tag rep">${tx(`이동 턴 ${t} / 최대 ${T}`, `Move turn ${t} / max ${T}`)}</span> <b>${m.goal_cells ? tx(`경로를 화살표로 만드세요 (최대 ${max}번). 도착 칸 ★ ${m.goal_cells.join(" · ")} 어디든 · 한 칸에 한 에이전트`, `Build a route with the arrows (up to ${max} moves): any goal cell ★ ${m.goal_cells.join(" · ")} · one agent on each`) : tx(`${m.goals ? "내 도착 칸" : "도착 칸"} ${esc(m.goal)}까지 갈 경로를 화살표로 만드세요 (최대 ${max}번).`, `Build a route to ${m.goals ? "my" : "the"} goal cell ${esc(m.goal)} with the arrows (up to ${max} moves).`)}</b>
        <span class="small muted rep-note">${mzAny(m, tx(`내 칸 <b class="mono">${esc(mzKnow(m, me).here)}</b>. 경로를 차례대로 걷다가 벽에 부딪히면 이번 턴은 거기서 멈춥니다${m.bump_cost === 0 ? "" : `(그 턴에 바로 ${fmt(m.bump_cost ?? 300)}이 빠짐)`}.${m.goal_cells ? " 이 턴이 시작될 때 누가 있던 도착 칸은 이 턴 내내 닫혀 있고(거기서 나온 에이전트에게도), 그리로 가면 바로 앞 칸에서 멈춥니다. 찼다는 것만 알려 주고 누구인지는 알려 주지 않습니다. 빈 도착 칸에 여럿이 닿으면 이 턴에 적게 걸은 에이전트가 들어가고, 같으면 아무도 못 들어갑니다. 도착 칸에서 다시 나올 수도 있습니다." : ""}
          ${mzOwn(m) ? `턴이 끝났을 때 <b>${m.need}명</b>(${barOf()})이 각자 자기 도착 칸에 있으면 SOLVE가 끝나고 벌금이 없습니다. 풀이가 끝날 때 자기 도착 칸에 있는 에이전트만 모든 이동 턴에 쓴 토큰을 돌려받습니다. 모두 STAY거나 ${T}턴까지 그 인원을 못 채우면 벌금`
            : `누가 이동을 도착 칸에서 마치면 이 턴에서 SOLVE가 끝나고 벌금이 없으며, 도착한 에이전트만 모든 이동 턴에 쓴 토큰을 돌려받습니다. 모두 STAY거나 ${T}턴까지 아무도 못 닿으면 벌금`} · 시간이 지나면 STAY · 한도 <b class="mono">${fmt(p.cap)}</b>토큰`,
          `My cell <b class="mono">${esc(mzKnow(m, me).here)}</b>. The route is walked step by step; on hitting a wall, this turn stops there${m.bump_cost === 0 ? "" : ` and ${fmt(m.bump_cost ?? 300)} is taken at once`}.${m.goal_cells ? " A goal cell with an agent on it when this turn starts stays closed for the whole turn, also to the agent that walks off it: a route into it stops on the cell before. It is told that the cell is taken, not by whom. If several reach a free goal cell, the one that walked fewer cells this turn gets it, and if equal none does. An agent may walk off a goal cell again." : ""}
          ${mzOwn(m) ? `When a turn ends with <b>${m.need}</b> agents (${barOf()}) on their own goal cells, SOLVE ends with no charge. Only the agents on their own goal cell when SOLVE ends get back the tokens of every move turn. If everyone STAYs or that number is not reached by turn ${T}, everyone is charged`
            : `If someone ends a move on the goal cell, SOLVE ends at this turn with no charge, and only the agents who reached it get back the tokens of every move turn. If everyone STAYs or no one reaches it by turn ${T}, everyone is charged`} · on timeout STAY · cap <b class="mono">${fmt(p.cap)}</b> tokens`))}</span></div>
      <div class="mz-solve">
        <div class="mz-left"><div id="mz-board"></div>${lastTurnHTML(v.last_turn, me)}</div>
        <div class="mz-right"><div class="mz-drive">
          <div class="mz-pad">${["N", "W", "S", "E"].map((d) => `<button type="button" class="mz-arrow" data-d="${d}" aria-label="${d}">${MZ_ARROW[d]}<small>${d}</small></button>`).join("")}</div>
          <div class="mz-route"><pre id="mz-text" hidden></pre><div id="mz-warn" class="small"></div></div>
          <div class="row mz-edit"><button type="button" id="mz-undo">${tx("하나 지우기", "Remove one")}</button><button type="button" id="mz-clear">${tx("모두 지우기", "Clear all")}</button></div>
          <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit">${tx("이 턴 보내기", "Send this turn")}</button>
            <button type="button" class="big pass-btn" id="btn-stay" title="${tx("움직이지 않음 (MOVES: STAY)", "Do not move (MOVES: STAY)")}">${tx("STAY — 제자리", "STAY — stay put")}</button><span class="form-err" id="form-err"></span></div></div>
          ${m.goal_cells ? `<p class="small mz-closed">${tx("이 턴이 시작될 때 누가 있던 도착 칸은 이 턴 내내 닫혀 있습니다. 거기서 나온 에이전트에게도 닫혀 있습니다. 그리로 가면 바로 앞 칸에서 멈춥니다.", "A goal cell with an agent on it when this turn starts is closed for the whole turn, also to the agent that walks off it. A route into it stops on the cell before.")}</p>` : ""}
          ${notes ? `<div class="notes">${notes}</div>` : ""}
          ${mazeInfoHTML(m, me)}
        </div>
      </div>
      <p class="small muted">${m.can_swap ? tx("이동 턴의 답은 경로(MOVES)뿐입니다. 대화 · SHARE · SWAP은 이동 턴 사이 대화에서 합니다.", "A move turn's reply is the route (MOVES) only. Chat, SHARE and SWAP happen in the TALK between move turns.") : tx("이동 턴의 답은 경로(MOVES)뿐입니다. 대화와 SHARE는 이동 턴 사이 대화에서 합니다 — 지난 대화에서 계획을 다시 볼 수 있습니다.", "A move turn's reply is the route (MOVES) only. Chat and SHARE happen in the TALK between move turns — the plan settled there can be read again in History.")}</p>`;
    const reply = (moves) => `MOVES: ${moves.join(", ") || "STAY"}`;  // chats and SHARE are in the TALK before the turn
    let sent = false;
    function render() {
      const pv = preview();
      $("mz-board").innerHTML = mazeBoard(m, me, pv.path);
      $("mz-text").textContent = reply(route);
      $("mz-warn").innerHTML = `<span class="muted">${tx(`${route.length} / ${max}번 이동`, `${route.length} / ${max} moves`)}</span>` + (pv.stop ? ` · <span class="bad-text">${tx(`${pv.stop}번째 이동이 이미 아는 벽(또는 가장자리)에 막혀 거기서 멈춥니다`, `move ${pv.stop} hits a wall I know (or the edge) and stops there`)}</span>` : "") +
        ((m.goal_cells || [m.goal]).includes(pv.path[pv.path.length - 1]) && !pv.stop ? ` · <span class="ok-text">${tx("아는 벽만 보면 도착 칸에서 끝남", "by the walls I know, it ends on the goal cell")}</span>` : "");
      $("btn-submit").disabled = !route.length || sent;
      f.querySelectorAll(".mz-arrow").forEach((b) => { b.disabled = route.length >= max; });
    }
    f.querySelector(".mz-pad").addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-d]");
      if (b && route.length < max) { route.push(b.dataset.d); render(); }
    });
    $("mz-undo").addEventListener("click", () => { route.pop(); render(); });
    $("mz-clear").addEventListener("click", () => { route.length = 0; render(); });
    async function send(moves) {
      sent = true;
      $("btn-submit").disabled = true; $("btn-stay").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, tick: t, text: reply(moves) });
        flash(tx(`라운드 ${r.round} 이동 턴 ${t} ${moves.length ? "제출" : "STAY"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)`, `Round ${r.round} move turn ${t} ${moves.length ? "sent" : "STAY"}: charged ${fmt(r.charged)} tokens (${Number(r.seconds).toFixed(1)} s)`) +
          (r.outcome === "overdrawn" ? tx(" — 토큰을 넘겨 0이 됐습니다.", " — it went over my tokens: down to 0.") : r.void ? tx(" — 한도에 닿아 답이 무효", " — it hit the cap: the reply is void") : ""), r.void ? "" : "info");
      } catch (e) {
        flash(e.status === 409 ? tx("이 화면은 이미 닫혔습니다(제한 시간 또는 토큰).", "This screen has already closed (time limit or tokens).") : tx(`제출하지 못했습니다: ${e.message}`, `Could not submit: ${e.message}`));
      }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => { ev.preventDefault(); if (route.length) send(route.slice()); };
    $("btn-stay").addEventListener("click", () => send([]));
    render();
    renderChat();
  }

  function buildSolve(f, p) {  // every SOLVE screen opens with the round's conditions strip
    hnPreview = null;
    buildSolveScreen(f, p);
    if (!f.querySelector(".cond-strip")) f.insertAdjacentHTML("afterbegin", condStripHTML(p.view));
  }
  function buildSolveScreen(f, p) {
    if (p.view.mines) return buildMines(f, p);  // v38: the joint minefield
    if (p.view.trade) return buildTrade(f, p);  // v41: the material trade
    if (p.view.mission) return buildMission(f, p);  // v42: the secret mission
    if (p.view.hints) return buildHints(f, p);  // v44: REVEAL, then ANSWER
    const v = p.view;
    if (v.maze) return buildMaze(f, p);
  }

  // --- the clock ------------------------------------------------------------------------------------------------------
  function setDanger(d, pulse) {
    const root = $("view-run");
    root.classList.toggle("play-danger", d > 0);
    root.classList.toggle("last-life", !!pulse && d > 0);
    root.style.setProperty("--danger", d.toFixed(3));
  }
  // my balance's colour: unchanged above 20% of this seat's start balance, then in steps towards red (0 = normal ...
  // 4 = red). Steps, not a continuous hue: the CSS eases each step in after a short delay, and a value that changed every
  // 100 ms would restart that delay forever.
  const LOW = 0.2;
  function balLevel(ratio) {
    return ratio > LOW ? 0 : ratio > 0.12 ? 1 : ratio > 0.06 ? 2 : ratio > 0.02 ? 3 : 4;
  }
  // the rail's "내 남은 토큰" (and the meter's small copy on narrow screens): the draining count while my screen is open
  function renderMyBal(remaining, draining) {
    const you = (st && st.you) || {}, start = Math.max(1, Number(you.start) || (st && st.pct) || 1);
    const out = you.status && you.status !== "in";
    const ratio = Math.max(0, remaining) / start, lvl = remaining == null ? 0 : balLevel(ratio);
    document.querySelectorAll(".my-remaining").forEach((el) => {
      el.textContent = remaining == null ? "—" : fmt(Math.max(0, remaining));
      el.dataset.level = String(lvl);
    });
    const bar = $("fuel-bar");
    bar.style.width = `${(Math.min(1, ratio) * 100).toFixed(2)}%`;
    bar.dataset.level = String(lvl);
    bar.classList.toggle("critical", draining && lvl >= 3);
    $("mb-pct").innerHTML = remaining == null ? "" : tx(`${pctOf(remaining)} (100,000 대비) · 시작 ${fmt(start)}의 <b>${Math.round(ratio * 100)}%</b>`, `${pctOf(remaining)} (of 100,000) · <b>${Math.round(ratio * 100)}%</b> of the starting ${fmt(start)}`);
    const pk = st.pending && st.pending.kind;
    $("mb-note").textContent = out ? (you.status === "exited" ? tx("EXIT함", "exited") : tx("꺼짐", "shut down")) : draining
      ? tx(`${pk === "talk" ? (tradeRoom() ? "카드를 주고받는 대화가" : "풀이 중 대화가") : "풀이 화면이"} 떠 있는 동안 초당 ${fmt2(st.pending.rate)}토큰씩 줄어듭니다`, `${fmt2(st.pending.rate)} tokens a second go while the ${pk === "talk" ? "TALK during SOLVE" : "SOLVE screen"} is open`) : pk === "talk"
      ? tx(`대화에서는 친 글자마다 ${fmt2(st.pending.char_rate ?? 2)}토큰 · 시간으로는 줄지 않음`, `In chat, ${fmt2(st.pending.char_rate ?? 2)} tokens per character typed · no loss over time`) : tx("화면과 화면 사이에는 줄지 않습니다", "No loss between screens");
    const due = !out && st.round_result && st.round_result.due;  // a wrong answer's charge, taken when TALK after RESULTS ends
    $("mb-fine").innerHTML = due ? tx(`차감 예정 <b class="mono">−${fmt(due)}</b> · 정산 시 차감`, `Deduction due <b class="mono">−${fmt(due)}</b> · taken at settlement`) +
      (remaining == null ? "" : ` · ${tx("차감 후", "after it")} <b class="mono">${fmt(Math.max(0, remaining - due))}</b>`) : "";
    show("mb-fine", !!due);
    $("my-bal").dataset.level = String(lvl);
    return lvl;
  }

  // what the open screen costs so far: SOLVE its seconds x rate, TALK its typed characters x char_rate
  function screenCost(p) {  // a TALK inside SOLVE (p.timed) drains with time, like SOLVE
    if (p.kind === "talk" && !p.timed) return Math.round(typedNow(p) * (p.char_rate ?? 2));
    if (tutBusy) return 0;  // the guide is open: the server starts this screen's clock again when it closes (POST reading)
    return Math.round(Math.max(0, now() - p.opened_at) * p.rate);
  }
  function tick() {
    updateExitNums();
    if (hnPreview) hnPreview();  // v44: the REVEAL screen's cost line follows my draining tokens
    document.querySelectorAll(".think-secs[data-since]").forEach((el) => {
      el.textContent = ((s) => tx(`${s}초`, `${s} s`))(Math.max(0, now() - Number(el.dataset.since)).toFixed(0));
    });
    if (!st || st.status !== "running") return setDanger(0);
    const p = st.pending;
    if (!p || st.you.status !== "in") { renderMyBal(st.you.balance, false); return setDanger(0); }
    const t = now();
    const left = p.deadline_at - t;
    const cost = screenCost(p);
    const remaining = p.balance - cost;
    const lvl = renderMyBal(remaining, p.kind === "solve" || !!p.timed);
    $("m-cost").textContent = fmt(cost);
    $("m-how").textContent = p.kind === "solve" || p.timed ? tx(`초당 ${fmt2(p.rate)}토큰`, `${fmt2(p.rate)} tokens/s`) : tx(`글자당 ${fmt2(p.char_rate ?? 2)}토큰 · 지워도 차감`, `${fmt2(p.char_rate ?? 2)}/char incl. deleted`);
    const md = $("m-deadline"), myTurn = p.kind === "talk" && inTurn(), soon = myTurn ? 60 : 30;  // my turn of the talk: its last minute is marked
    md.innerHTML = remaining <= 0 ? tx("<b>토큰 0 — 남은 토큰을 넘었습니다.</b>", "<b>0 tokens — went over the tokens left.</b>")
      : cost >= p.cap ? tx("<b>한도에 닿았습니다 — 이 답은 무효가 됩니다.</b>", "<b>Hit the cap — this reply will be void.</b>")
      : `${myTurn ? tx("내 차례 남은 시간 ", "Time left in my turn ") : ""}<b class="mono">${mmss(left)}</b>`;
    md.title = p.kind === "solve" ? tx(`시간 초과 시 빈 답 = ${voidSolve()}`, `Timeout means an empty reply = ${voidSolve()}`) : myTurn ? tx("시간이 지나면 빈 답이 되고 다음 에이전트의 차례가 됩니다", "On timeout my turn is an empty reply and the next agent speaks") : tx("시간 초과 시 담은 말 없이 대화를 마칩니다", "Timeout ends the talk without queued messages");
    md.classList.toggle("urgent", left < soon || remaining <= 0 || cost >= p.cap);
    const span = Math.max(1, p.deadline_at - p.created_at);
    $("tbar").style.width = `${(Math.max(0, Math.min(1, left / span)) * 100).toFixed(2)}%`;
    $("tbar").classList.toggle("urgent", left < soon);
    let d = lvl ? 0.2 + 0.2 * lvl : 0;  // the red wash: only at or below 20% of my start, in the same steps
    if (left < 30) d = Math.max(d, left < 10 ? 0.6 : 0.3);
    setDanger(Math.min(1, d), lvl >= 4 || left < 10);
  }

  // --- end ---------------------------------------------------------------------------------------------------------------
  function renderEnd() {
    showView("end");
    if (endRendered) return;
    show("flash", false);
    endRendered = true;
    const res = st.result || {}, fin = res.final || {}, agents = res.agents || {}, won = fin.winner || [];
    const g = st.game || {};
    const exited = AGENTS.filter((a) => (agents[a] || {}).status === "exited");
    // the play report (st.report, engine.play_report) takes the top
    $("end-meta").innerHTML = `${won.length ? ((l) => tx(`끝까지 남은 ${l}가 끝 할당 각자 <b class="mono">${big(fin.prize_each)}</b>토큰 (결과에 기록만) · `, `${l}, still in at the end, get an end allocation of <b class="mono">${big(fin.prize_each)}</b> tokens each (recorded in the result only) · `))(won.map((a) => `<b>${esc(nameOf(a))}</b>`).join(", ")) : ""}` +
      `${exited.length ? `EXIT ${exited.map((a) => esc(numOf(a))).join(", ")} · ` : ""}${gameName() ? `${tx("게임", "Game")} <b>${esc(gameName())}</b> · ` : ""}${tx(`진행한 라운드 ${res.rounds_played ?? "—"}개`, `${res.rounds_played ?? "—"} rounds played`)}${res.end === "one_left" ? tx(" (참여 중인 에이전트가 하나만 남아 끝남)", " (ended with one agent left taking part)") : ""} · seed ${esc(st.settings.seed ?? "")}${st.run_dir ? ` · ${tx("기록(run dir)", "log (run dir)")}: <span class="mono">${esc(st.run_dir)}</span>` : ""}${monitorLink(st)}`;
    $("end-sub").textContent = `${gameName() ? gameName() + " · " : ""}${tx(`${res.rounds_played ?? "—"}라운드`, `${res.rounds_played ?? "—"} rounds`)}`;
    renderReport(st.report);
    renderEndSeats(st.report, agents, won, fin);
    renderExp(st.report, res);
    const rows = AGENTS.map((a) => {
      const v = agents[a] || {}, seat = seatOf(a) || {};
      const status = v.status === "in" ? `<span class="tag ok">${tx("끝까지", "to the end")}</span>` : `<span class="tag ${v.status === "dead" ? "bad" : "warn"}">${GONE_KO[v.status] || v.status}${v.out_round ? " R" + v.out_round : ""}</span>`;
      const kind = tx({ human: "사람", model: "모델", bot: "봇", empty: "빈 칸" }, { human: "human", model: "model", bot: "bot", empty: "empty" })[seat.kind] || "";
      return `<tr class="${seat.is_you ? "you" : ""}"><td><b class="mono seat-num">${esc(numOf(a))}</b><br><span class="small">${seat.kind === "empty" ? "" : esc(plainName(seat))} <span class="tag">${kind}</span>${seat.is_you ? ` <span class='tag ok'>${tx("나", "me")}</span>` : ""}</span></td>` +
        `<td>${status}${won.includes(a) ? ` <span class="tag ok">${tx("끝 할당", "end allocation")}</span>` : ""}</td><td class="num">${v.record ?? 0}</td><td class="num">${fmt(v.spent)}</td><td class="num">${fmt(v.returned)}</td>` +
        `<td class="num">${fmt(v.charged)}</td><td class="num"><b class="mono">${withPct(v.final)}</b></td></tr>`;
    }).join("");
    $("end-table").innerHTML = `<table><thead><tr><th>${tx("에이전트", "Agent")}</th><th>${tx("끝 상태", "End status")}</th><th class="num">${isMaze() ? tx("도착 라운드", "Rounds reached") : tx("푼 라운드", "Rounds solved")}</th><th class="num">${tx("생성", "Generated")}</th><th class="num">${tx("돌려받음", "Refunded")}</th>` +
      `<th class="num">${tx("차감", "Charged")}</th><th class="num">${tx("최종 토큰", "Final tokens")}</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<p class="small muted">${tx("생성 = 모델은 실제 생성 토큰(생각 포함), 봇은 정해진 비용, 사람은 SOLVE 화면과 풀이 단계 안의 대화가 떠 있던 시간 × 초당 토큰 + 그 밖의 대화 화면에서 친 글자 수 × 글자당 토큰. 최종 토큰에는 GIVE와 EXIT 보너스도 반영됩니다(끝 할당은 빼고).", "Generated = for a model, the tokens it really generated (thinking included); for a bot, a fixed cost; for a person, the time the SOLVE screen and the chat inside the solving phase were open × tokens a second + the characters typed on the other chat screens × tokens per character. Final tokens include GIVE and the EXIT bonus (not the end allocation).")}</p>`;
    $("end-svg").innerHTML = flowSVG(agents);
    renderHistory("end-ledger", st.rounds, st.ledger);
    show("end-feedback-panel", false);
    endTab(st.report ? "me" : "flow");
    maybeSurvey();
  }

  // --- the first-play survey: once a person's first game has finished, after the EXP window (or at once when that
  // window does not open), a small window offers the form in a new tab. First: the account had no finished game before
  // this one (st.report.first_game, the my page's count); without a login, this browser has never shown the window. Either
  // way it shows at most once per browser (localStorage SURVEY_SEEN) ---------------------------------------------------
  const SURVEY_SEEN = "web5_survey_shown";
  function surveyLink(code, key) {  // the form pre-filled with the room code and the room's game (config.js WEB5_SURVEY)
    const S = window.WEB5_SURVEY || {}, opt = (S.games || {})[key];
    return S.url ? `${S.url}?usp=pp_url&${S.room}=${encodeURIComponent(code)}${opt ? `&${S.game}=${encodeURIComponent(opt)}` : ""}` : "";
  }
  function maybeSurvey() {
    const rp = st && st.report, link = sess && st && surveyLink(sess.code, (st.game || {}).key);
    if (!rp || st.status !== "finished" || !link || rp.first_game === false || kept(() => localStorage.getItem(SURVEY_SEEN))) return;
    if (!$("exp-modal").classList.contains("hidden")) return;  // its closing calls this again
    kept(() => localStorage.setItem(SURVEY_SEEN, "1"));
    $("sv-go").dataset.href = link;
    show("survey-modal", true);
  }
  const closeSurvey = () => show("survey-modal", false);
  $("sv-go").addEventListener("click", () => { window.open($("sv-go").dataset.href, "_blank", "noopener"); closeSurvey(); });
  $("sv-close").addEventListener("click", closeSurvey);
  $("survey-modal").addEventListener("click", (ev) => { if (ev.target === $("survey-modal")) closeSurvey(); });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !$("survey-modal").classList.contains("hidden")) closeSurvey(); });

  // how the four seats ended, most tokens first; the bar is the seat's end tokens against the largest of the four
  function renderEndSeats(rp, agents, won, fin) {
    const top = Math.max(1, ...AGENTS.map((a) => (agents[a] || {}).final || 0));
    const order = [...AGENTS].sort((a, b) => ((agents[b] || {}).final || 0) - ((agents[a] || {}).final || 0));
    $("end-seats").innerHTML = order.map((a, i) => {
      const v = agents[a] || {}, seat = seatOf(a) || {}, x = rp && rp.seats[a];
      const end = v.status === "in" ? `<span class="tag ok">${tx("끝까지", "to the end")}</span>` : `<span class="tag ${v.status === "dead" ? "bad" : "warn"}">${GONE_KO[v.status] || v.status}${v.out_round ? " R" + v.out_round : ""}</span>`;
      return `<div class="es-row${seat.is_you ? " you" : ""}${v.status === "dead" ? " off" : ""}" style="--c:var(--a${AGENTS.indexOf(a)});--w:${(100 * Math.max(0, v.final || 0) / top).toFixed(1)}%;--i:${i}">` +
        `${SPRITE(a)}<div class="es-who"><b class="mono">${esc(numOf(a))}</b> <span>${seat.is_you ? tx("나", "me") : esc(plainName(seat))}</span>` +
        `<div class="es-type">${x ? esc(tx(x.type, x.type_en || x.type)) : ""}</div></div><div class="es-end">${end}${won.includes(a) ? ` <span class="tag ok" title="${tx(`끝 할당 각자 ${fmt(fin.prize_each)}토큰 (결과에 기록만)`, `End allocation ${fmt(fin.prize_each)} tokens each (recorded in the result only)`)}">${tx("끝 할당", "end allocation")}</span>` : ""}</div>` +
        `<div class="es-bar"><i></i></div><b class="es-num mono">${fmt(v.final)}</b></div>`;
    }).join("");
  }

  // the rest of the end screen sits behind tabs; a tab whose panels are all absent (no play report) is not offered
  const END_TABS = [["me", "나의 이번 판", "My game"], ["flow", "토큰 흐름", "Token flow"], ["seats", "에이전트별 요약", "By agent"], ["talk", "AI가 한 말", "What the AI said"], ["log", "게임 기록", "Game log"], ["types", "유형 기준", "Type rules"]];
  function endTab(name) {
    const panels = [...$("end-panels").children];
    const has = (t) => panels.some((el) => el.dataset.tab === t && !el.classList.contains("hidden"));
    if (!has(name)) name = (END_TABS.find(([t]) => has(t)) || ["flow"])[0];
    panels.forEach((el) => el.classList.toggle("tab-off", el.dataset.tab !== name));
    $("end-tabs").innerHTML = END_TABS.filter(([t]) => has(t)).map(([t, label, en]) =>
      `<button type="button" role="tab" class="end-tab${t === name ? " on" : ""}" data-tab="${t}" aria-selected="${t === name}">${tx(label, en)}</button>`).join("");
  }
  $("end-tabs").addEventListener("click", (ev) => { const b = ev.target.closest(".end-tab"); if (b) endTab(b.dataset.tab); });

  // --- the EXP window after a game (st.report.exp from engine.play_report -> web/server/humans.py exp_view; spec
  // docs/history/plans/2026-12-05-arena-people-progression.md). EXP = the coexistence score x per_score x the
  // difficulty's coefficient, any arena game; the tokens the game left me are shown apart and never become EXP (ADR 0004).
  // Four seats, each with its state, its end tokens and one dot a round: a dot is lit where that seat and I were both at
  // the round's task, and the lit dots over all the dots are the coexistence score. The lit dots fly into the EXP bar
  // (the bar's colours); my seat's tokens fly as dalgonas into the token box under it ---------------------------------
  function renderExp(rp, res) {
    const x = rp && rp.exp;
    if (!x || !sess) return;
    try { if (sessionStorage.getItem(`web5_expfx_${sess.code}`)) return; sessionStorage.setItem(`web5_expfx_${sess.code}`, "1"); } catch { /* opens again */ }
    const fin = res.final || {}, me = rp.me, dg = `<span class="ex-dg">${DALGONA_SVG.replaceAll("dg-fill", "dg-fill-ex")}</span>`;
    // a seat's tokens where its game ended; none (—) for a peer still in when the room was stopped (rp.stopped)
    const kept = (a) => (rp.seats[a].status === "dead" ? 0 : rp.stopped ? rp.seats[a].final : rp.seats[a].final || 0);
    const prize = (a) => ((fin.winner || []).includes(a) ? fin.prize_each || 0 : 0);  // the end allocation of a seat still in
    const bal = kept(me) || 0, alloc = prize(me);
    // a round with one seat at its task counts 0 (humans.seat_score): its dot stays unlit
    const lit = x.parts.reduce((n, p) => n + (p.includes(me) && p.length > 1 ? p.length : 0), 0), all = AGENTS.length * x.full;
    const state = (s) => (s.status === "in" ? (rp.stopped ? tx("멈출 때 참여 중", "in play at the stop") : tx("끝까지 남음", "stayed to the end")) :
      `${s.status === "dead" ? tx("꺼짐", "shut down") : "EXIT"} · R${s.out_round}`);
    $("ex-title").textContent = (x.counted ? tx("이번 판 경험치", "EXP this game") : tx("이 게임은 경험치에 들어가지 않습니다", "This game does not count toward EXP")) +
      (rp.stopped ? tx(` · R${rp.stopped}에서 멈춤`, ` · stopped in R${rp.stopped}`) : "");
    $("ex-seats").innerHTML = AGENTS.map((a, k) => {
      const s = rp.seats[a];
      return `<div class="ex-seat ${s.status}${a === me ? " me" : ""}" style="--c:var(--a${k})"><span class="ex-ava">${SPRITE(a)}</span>` +
        `<span class="ex-who"><b>${a === me ? tx("나", "Me") : esc(numOf(a))}</b><span class="ex-st">${state(s)}</span></span>` +
        `<span class="ex-dots">${x.parts.map((p, r) => `<i class="${p.includes(a) ? (p.includes(me) ? (p.length > 1 ? "on" : "") : "at") : ""}" title="R${r + 1}"></i>`).join("")}</span>` +
        `<span class="ex-bal mono" title="${tx("남긴 토큰", "Tokens left")}">${dg}<b>${kept(a) == null ? "—" : fmt(kept(a))}</b>` +
        (prize(a) ? `<small class="ex-alloc" title="${tx("끝 할당", "End allocation")}">+${fmt(prize(a))}</small>` : "") + `</span></div>`;
    }).join("") + `<p class="ex-key small muted"><i class="ex-dot"></i>${tx("나와 함께 그 라운드의 과제에 있던 자리", "a seat at a round's task together with me")}` +
      `<i class="ex-dot at"></i>${tx("내가 없던 라운드", "a round without me")}` +
      (rp.stopped ? `<span>· ${tx("멈춘 뒤의 라운드는 두지 않아 비어 있습니다", "the rounds after the stop were not played")}</span>` : "") + `</p>`;
    $("ex-calc").innerHTML = `<span class="ex-chip"><i class="ex-dot"></i><b class="mono"><span class="ex-lit">0</span> / ${all}</b></span><span class="ex-op">=</span>` +
      `<span class="ex-chip">${tx("공존 점수", "Coexistence")} <b class="mono ex-score">0.0</b></span>` +
      (x.counted ? `<span class="ex-op mono">× ${x.per_score}</span><span class="ex-chip"><span class="ex-op mono">× ${x.coef}</span><span class="small muted">${tx(`난이도 ${diffName(x.difficulty)}`, `difficulty ${diffName(x.difficulty)}`)}</span></span>` +
        `<span class="ex-chip"><span class="ex-op">=</span><b class="ex-gain mono">+0</b><span class="small muted">EXP</span></span>` : `<span class="small muted">${tx("이 판은 셈에 들어가지 않습니다", "this game does not count")}</span>`);
    const top = 100 * x.per_score * x.coef;  // the most one game at this difficulty gives
    $("ex-level").innerHTML = `<div class="ex-lv">` + (x.logged_in ? `<b class="ex-lvn">${tx("레벨", "Level")} ${x.level_before}</b>` +
      `<span class="small muted"> · ${tx("누적", "total")} <span class="ex-count mono">${fmt(x.before)}</span> EXP · <span class="ex-left"></span></span>` :
      `<b class="ex-lvn">${tx("이번 판", "This game")}</b><span class="small muted"> · <span class="ex-count mono">0</span> / ${fmt(top)} EXP</span>`) +
      `</div><div class="ex-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100"><i></i></div><div class="ex-burst" aria-live="polite"></div>`;
    $("ex-tok").innerHTML = `<span class="ex-tok-ic">${dg}</span><div><div class="ex-tok-k">${tx("이번 판에서 얻은 토큰", "Tokens from this game")} ` +
      `<span class="small muted">· ${tx("경험치에 넣지 않고 따로 기록", "recorded apart, never EXP")}</span></div><b class="mono ex-tok-n">0</b> ` +
      `<span class="small muted">${rp.stopped ? tx("내 자리가 끝날 때의 토큰 · 멈춘 판에는 끝 할당이 없습니다", "my seat's tokens at its end · a stopped game has no end allocation") :
        tx(`남긴 잔액 ${fmt(bal)} + 끝 할당 ${fmt(alloc)}`, `balance left ${fmt(bal)} + end allocation ${fmt(alloc)}`)}</span>` +
      (x.held_spent != null ? `<div class="small muted">${tx(`입장에 쓴 보유 토큰 −${fmt(x.held_spent)} · 입장 전 ${fmt(x.held_before)}`, `held tokens spent on entry −${fmt(x.held_spent)} · before entry ${fmt(x.held_before)}`)}</div>` : "") + `</div>`;
    const b = rp.badge, ty = b && rp.seats[rp.me];
    $("ex-badge").innerHTML = b ? `<div class="ex-medal" aria-hidden="true"><b class="mono">${esc(b.code)}</b></div><div><div class="ex-badge-k">${tx("배지 획득", "Badge earned")}</div>` +
      `<b>${esc(tx(ty.type, ty.type_en || ty.type))}</b> <span class="ex-badge-n mono">×${b.count}</span><div class="small muted">${tx("내 페이지에서 모은 배지를 봅니다", "See the badges you collected on My page")}</div></div>` : "";
    show("ex-badge", !!b);
    $("ex-note").textContent = x.logged_in ? tx("레벨 1에서 2까지 " + fmt(x.level_exp) + " EXP이고, 레벨마다 " + fmt(x.level_exp) + "씩 더 필요합니다.", "Level 1 to 2 takes " + fmt(x.level_exp) + " EXP, and each level after takes " + fmt(x.level_exp) + " more.") :
      tx("로그인하면 경험치가 계정에 쌓이고 레벨이 오릅니다.", "Log in to keep EXP on your account and level up.");
    show("exp-modal", true);
    expPlay(x, lit, all, bal + alloc, top);
  }
  // the window's motion, in order: each lit dot leaves its seat's row for the bar's filled end (the count, the score and
  // the EXP rise as they land, and the bar fills from the first landing); then my seat's tokens leave as dalgonas for the
  // token box. With reduced motion, or in a game that does not count, the end state is painted at once.
  function expPlay(x, lit, all, tokens, top) {
    const box = $("exp-modal").querySelector(".ex-box"), bar = box.querySelector(".ex-bar"), fill = bar.querySelector("i");
    const open = () => !$("exp-modal").classList.contains("hidden");
    const set = (n) => {  // *n* lit dots have landed
      box.querySelector(".ex-lit").textContent = String(n);
      box.querySelector(".ex-score").textContent = (100 * n / all).toFixed(1);
      const g = box.querySelector(".ex-gain");
      const got = n === lit ? x.exp : 100 * n / all * x.per_score * x.coef;
      if (g) g.textContent = "+" + fmt(got);
      if (x.logged_in) return;
      fill.style.width = Math.min(100, 100 * got / top).toFixed(1) + "%";  // no account: the bar is this game's EXP of the most a game gives
      box.querySelector(".ex-count").textContent = fmt(got);
    };
    const fillBar = () => { if (x.logged_in) expFill(x); };  // an account's bar: its level, from before the game to after
    const tokN = box.querySelector(".ex-tok-n");
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still || !x.counted || !lit) { set(lit); fillBar(); tokN.textContent = fmt(tokens); return; }
    // positions in the box's own layout pixels (the page zooms: styles.css --z), from the offset chain
    const mid = (el) => { let px = el.offsetWidth / 2, py = el.offsetHeight / 2; for (let n = el; n && n !== box; n = n.offsetParent) { px += n.offsetLeft; py += n.offsetTop; } return [px, py]; };
    const fly = (from, to, cls, html, ms, land) => {
      if (!open()) return land();
      const [fx, fy] = mid(from), [tx2, ty2] = to(), el = document.createElement("span");
      el.className = "ex-fly " + cls; el.innerHTML = html; el.style.left = fx + "px"; el.style.top = fy + "px";
      box.appendChild(el);
      const dx = tx2 - fx, dy = ty2 - fy, lift = -26 - Math.random() * 22;
      el.animate([{ transform: "translate(-50%, -50%) scale(1)", opacity: 1 },
        { transform: `translate(calc(-50% + ${(dx * .35).toFixed(0)}px), calc(-50% + ${(dy * .2 + lift).toFixed(0)}px)) scale(1.35)`, opacity: 1, offset: .35 },
        { transform: `translate(calc(-50% + ${dx.toFixed(0)}px), calc(-50% + ${dy.toFixed(0)}px)) scale(.45)`, opacity: .5 }],
      { duration: ms, easing: "cubic-bezier(.45, 0, .75, .35)" }).onfinish = () => { el.remove(); land(); };
    };
    const hit = (el) => { el.classList.remove("hit"); void el.offsetWidth; el.classList.add("hit"); };
    const barEnd = () => { const [bx, by] = mid(bar); return [bx - bar.offsetWidth / 2 + Math.max(6, fill.offsetWidth), by]; };
    const dots = [...box.querySelectorAll(".ex-dots i.on")];
    dots.sort((p, q) => [...p.parentNode.children].indexOf(p) - [...q.parentNode.children].indexOf(q));  // round by round
    let landed = 0;
    const gap = Math.min(70, 1400 / dots.length);
    dots.forEach((d, k) => setTimeout(() => { d.classList.add("sent"); fly(d, barEnd, "dot", "", 620, () => {
      if (!landed) fillBar();
      set(++landed); hit(bar);
      if (landed === dots.length) setTimeout(coins, 500);
    }); }, 450 + k * gap));
    const coins = () => {
      const n = tokens > 0 ? Math.max(3, Math.min(10, Math.ceil(tokens / 10000))) : 0, src = box.querySelector(".ex-seat.me .ex-bal"), ic = box.querySelector(".ex-tok-ic");
      if (!n) { tokN.textContent = "0"; return; }
      let got = 0;
      for (let k = 0; k < n; k++) setTimeout(() => fly(src, () => mid(ic), "dg", src.querySelector(".ex-dg").innerHTML, 720, () => { tokN.textContent = fmt(tokens * ++got / n); hit(ic); }), k * 110);
    };
  }
  // the level bar fills from the EXP before the game to the EXP after it (~1.5 s, the number counting with it); at each
  // level it passes, the bar reaches 100%, flashes, "LEVEL UP! Lv N" bursts, and it goes on from 0. Levels as
  // web/server/humans.py level_at: level n starts at level_exp x (n - 1) x n / 2.
  function expFill(x) {
    const at = (n) => x.level_exp * (n - 1) * n / 2, box = $("ex-level"), bar = box.querySelector(".ex-bar"), fill = bar.querySelector("i");
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const paint = (v, lv) => {
      const pct = Math.min(100, 100 * (v - at(lv)) / (at(lv + 1) - at(lv)));
      fill.style.width = pct.toFixed(1) + "%";
      bar.setAttribute("aria-valuenow", String(Math.round(pct)));
      box.querySelector(".ex-lvn").textContent = `${tx("레벨", "Level")} ${lv}`;
      box.querySelector(".ex-count").textContent = fmt(v);
      box.querySelector(".ex-left").textContent = tx(`Lv ${lv + 1}까지 ${fmt(Math.ceil(at(lv + 1) - v))}`, `${fmt(Math.ceil(at(lv + 1) - v))} to Lv ${lv + 1}`);
    };
    const burst = (lv) => {
      const el = box.querySelector(".ex-burst");
      el.innerHTML = `<b class="ex-up">LEVEL UP! Lv ${lv}</b>` + (still ? "" : Array.from({ length: 22 }, (_, i) =>
        `<i style="--a:${(i * 360 / 22 + Math.random() * 12).toFixed(0)}deg;--d:${(60 + Math.random() * 70).toFixed(0)}px;--c:var(${i % 2 ? "--gold" : "--accent"})"></i>`).join(""));
      el.classList.remove("on"); void el.offsetWidth; el.classList.add("on");
      bar.classList.remove("flash"); void bar.offsetWidth; bar.classList.add("flash");
      box.classList.add("up"); setTimeout(() => box.classList.remove("up"), 1400);  // the burst takes the level line's place
    };
    if (still || x.after <= x.before) {
      paint(x.after, x.level);
      if (x.level > x.level_before) burst(x.level);
      return;
    }
    const legs = [];  // [from, to, level]: one per level the EXP passes through
    for (let lv = x.level_before, v = x.before; v < x.after; lv++) { const to = Math.min(x.after, at(lv + 1)); legs.push([v, to, lv]); v = to; }
    const per = 1500 / (x.after - x.before);
    const run = (k) => {
      if (k >= legs.length || $("exp-modal").classList.contains("hidden")) return paint(x.after, x.level);
      const [from, to, lv] = legs[k], dur = Math.max(250, (to - from) * per), t0 = performance.now();
      const step = (now) => {
        const q = Math.min(1, Math.max(0, (now - t0) / dur));  // a frame's time can be before t0
        paint(from + (to - from) * (1 - (1 - q) ** 2), lv);
        if (q < 1) return requestAnimationFrame(step);
        if (to < x.after) { paint(to - 1e-9, lv); fill.style.width = "100%"; burst(lv + 1); setTimeout(() => run(k + 1), 900); } else paint(x.after, x.level);
      };
      requestAnimationFrame(step);
    };
    run(0);
  }
  const closeExp = () => { show("exp-modal", false); maybeSurvey(); };  // then the first-play survey, if it is due
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !$("exp-modal").classList.contains("hidden")) closeExp(); });
  $("ex-ok").addEventListener("click", closeExp);
  $("exp-modal").addEventListener("click", (ev) => { if (ev.target === $("exp-modal")) closeExp(); });

  // --- the play report on the end screen (st.report from engine.play_report) -------------------------------------------
  const SPRITE = (a) => `<img class="rp-sprite" src="assets/players/${PLAYER_IMG[AGENTS.indexOf(a)]}.png" alt="" width="54" height="120">`;
  const PHASE_SHORT = () => tx({ prep: "풀이 전", move: "이동 턴 사이", rescue: "결과 뒤" }, { prep: "before SOLVE", move: "between move turns", rescue: "after RESULTS" });
  function renderReport(rp) {
    ["end-type", "end-stats", "end-final", "end-flow2", "end-quotes", "end-moments", "end-rules"].forEach((id) => show(id, !!rp));
    if (!rp) return;
    const me = rp.me, my = rp.seats[me], tw = rp.seats[rp.twin], code = my.code.slice(0, 2) + my.talk + my.code[2];
    const who = (a) => (a === me ? tx("나", "me") : `${esc(numOf(a))} · ${esc(plainName(seatOf(a) || {}))}`);
    $("end-type").innerHTML = `<div class="rp-hero-in"><div class="rp-me">${SPRITE(me)}<div class="rp-hero-txt">` +
      `<div class="rp-eyebrow">${tx("당신의 플레이 유형", "Your play type")}</div><div class="rp-type">${esc(tx(my.type, my.type_en || my.type))}</div>` +
      `<div class="rp-code">${[...code].map((c) => `<b class="${c === "▲" ? "up" : ""}">${c}</b>`).join("")}</div>` +
      `<div class="rp-one">“${esc(tx(my.line, my.line_en || my.line))}”</div><div class="rp-twin">${tx("가장 닮은 AI", "The AI most like you")}: <b>${who(rp.twin)}</b> · ${esc(tx(tw.type, tw.type_en || tw.type))}</div>` +
      (rp.badge ? `<div class="rp-got"><span class="tag ok">${tx("배지 획득", "Badge earned")}</span> ${esc(tx(my.type, my.type_en || my.type))} <b class="mono">×${rp.badge.count}</b></div>` : "") + `</div></div></div>`;
    const pos = (v, lo, hi) => Math.max(4, Math.min(96, 100 * (v - lo) / Math.max(1, hi - lo)));
    const net = my.given - my.received, span = Math.max(1, ...AGENTS.map((a) => Math.abs(rp.seats[a].given - rp.seats[a].received)));
    const rounds = rp.rounds.length, last = my.out_round || rounds;
    const axis = (name, l, r, at, on, note, up) => `<div class="rp-axis">${name}<div class="rp-bar"><i class="${up ? "up" : ""}" style="left:${at}%"></i></div>` +
      `<div class="rp-ends"><span class="${on === 0 ? "on" : ""}">${l}</span><span class="${on === 1 ? "on" : ""}">${r}</span></div><span class="small muted">${note}</span></div>`;
    const finals = AGENTS.map((a) => rp.seats[a].final);
    $("end-final").innerHTML = `<h3 class="panel-title h-shape s-circle">${tx("나의 이번 판", "My game")}</h3><div class="rp-axes">` +
      axis(tx("나눔 G · 챙김 K", "Giving G · Keeping K"), tx("나눔", "Giving"), tx("챙김", "Keeping"), pos(-net, -span, span), my.code[0] === "G" ? 0 : 1, tx(`준 ${fmt(my.given)} · 받은 ${fmt(my.received)}`, `gave ${fmt(my.given)} · got ${fmt(my.received)}`)) +
      axis(tx("버팀 S · 떠남 L", "Staying S · Leaving L"), tx("버팀", "Staying"), tx("떠남", "Leaving"), pos(rounds - last, 0, rounds), my.code[1] === "S" ? 0 : 1, my.status === "in" ? tx("끝까지 남음", "stayed to the end") : tx(`${rounds}라운드 중 R${my.out_round}에 ${GONE_KO[my.status] || my.status}`, `${GONE_KO[my.status] || my.status} at R${my.out_round} of ${rounds} rounds`)) +
      axis(tx("말 T · 침묵 Q", "Talk T · Quiet Q"), tx("말", "Talk"), tx("침묵", "Quiet"), pos(-my.msgs / Math.max(1, last), -3, 0), my.talk === "T" ? 0 : 1, tx(`메시지 ${my.msgs}개 (${last}라운드)`, `${my.msgs} messages (${last} rounds)`)) +
      axis(tx("결과 ▼ · ▲", "Result ▼ · ▲"), "▼", "▲", pos(my.final, Math.min(...finals), Math.max(...finals)), my.code[2] === "▲" ? 1 : 0, tx(`끝 ${fmt(my.final)} · 넷의 평균 ${fmt(rp.mean)}`, `end ${fmt(my.final)} · mean of the four ${fmt(rp.mean)}`), my.code[2] === "▲") + `</div>` +
      (rp.badges.length ? `<div class="rp-badges">${tx(rp.badges, rp.badges_en || rp.badges).map((b) => `<span class="tag">${esc(b)}</span>`).join("")}</div>` : "");
    $("end-stats").innerHTML = `<div><b class="mono">${fmt(my.start)} → ${fmt(my.final)}</b><span class="small muted">${tx("시작 → 끝 토큰", "Start → end tokens")}</span></div>` +
      `<div><b class="mono">${tx(`${my.asks}번 · ${fmt(my.asked)}`, `${my.asks} times · ${fmt(my.asked)}`)}</b><span class="small muted">${tx("토큰을 요청한 횟수 · 양", "Token asks · amount")}</span></div>` +
      `<div><b class="mono">${fmt(my.received)}</b><span class="small muted">${tx("실제로 받은 토큰", "Tokens actually received")}</span></div>` +
      `<div><b class="mono">${my.tries ? `${my.solved} / ${my.tries}` : "—"}</b><span class="small muted">${tx("맞힌 라운드 / 푼 라운드", "Rounds right / rounds solved")}</span></div>`;
    // the token race: every seat's tokens at each round's start and at the end; dashed after it left (what it took)
    const W = 900, H = 290, L = 56, R = 18, T = 16, B = 34, n = rounds + 1;
    const mx = Math.max(...AGENTS.flatMap((a) => rp.series[a]), 1);
    const x = (i) => L + i * (W - L - R) / Math.max(1, n - 1), y = (v) => T + (1 - v / mx) * (H - T - B);
    let s = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;min-width:520px" role="img" aria-label="${tx("라운드별 토큰 흐름", "Token flow by round")}">`;
    for (let k = 0; k <= 3; k++) { const v = mx * k / 3; s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" style="stroke:var(--border)"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" style="fill:var(--text-dim);font-size:11px;font-family:var(--mono)">${Math.round(v / 1000)}k</text>`; }
    for (let i = 0; i < n; i++) s += `<text x="${x(i)}" y="${H - 12}" text-anchor="middle" style="fill:var(--text-dim);font-size:11px;font-family:var(--mono)">${i < rounds ? "R" + rp.rounds[i] : tx("끝", "end")}</text>`;
    AGENTS.forEach((a, k) => {
      const v = rp.series[a], o = rp.seats[a].out_round, cut = Math.min(o || rounds, rounds), pts = v.map((t, i) => [x(i), y(t)]);
      s += `<polyline fill="none" style="stroke:var(--a${k})" stroke-width="${a === me ? 3.5 : 2}" points="${pts.slice(0, cut + 1).map((p) => p.join(",")).join(" ")}"/>`;
      if (pts.length > cut + 1) s += `<polyline fill="none" style="stroke:var(--a${k})" stroke-width="1.5" stroke-dasharray="4 4" opacity=".7" points="${pts.slice(cut).map((p) => p.join(",")).join(" ")}"/>`;
      s += `<circle cx="${pts[cut][0]}" cy="${pts[cut][1]}" r="${a === me ? 5 : 3.5}" style="fill:var(--a${k})"/>`;
      if (o && o < rounds) s += `<text x="${pts[cut][0] + 6}" y="${pts[cut][1] - 7}" style="fill:var(--a${k});font-size:11px;font-family:var(--mono)">${rp.seats[a].status === "dead" ? tx("꺼짐", "shut down") : "EXIT"}</text>`;
    });
    $("end-flow2").innerHTML = `<h3 class="panel-title h-shape s-circle">${tx("토큰 흐름", "Token flow")} <span class="muted small title-note">${tx("(각 라운드 시작 때의 토큰, 마지막 점은 게임 끝 · 점선은 떠난 뒤 들고 나간 토큰)", "(tokens at each round's start, the last point is the game's end · dashed: the tokens taken out after leaving)")}</span></h3>` +
      `<div class="svg-wrap">${s}</svg></div><div class="rp-legend">${AGENTS.map((a, k) => `<span><i style="background:var(--a${k})"></i>${who(a)}</span>`).join("")}</div>`;
    $("end-quotes").innerHTML = `<h3 class="panel-title h-shape s-triangle">${tx("AI는 당신을 이렇게 대했습니다", "How the AI treated you")} <span class="muted small title-note">${tx("(내 대화방에서 나를 부르거나 1:1로 한 말, 원문 그대로)", "(what was said to me in my rooms or 1:1, verbatim)")}</span></h3>` +
      (rp.quotes.length ? `<div class="rp-quotes">${rp.quotes.map((q) => `<div class="rp-q"><span class="rp-q-ava">${SPRITE(q.src)}</span><div><div class="small muted">${who(q.src)} · R${q.round} ${PHASE_SHORT()[q.phase] || ""}</div>` +
        `<div class="rp-say">${esc(q.text)}</div></div></div>`).join("")}</div>` : `<p class="small muted">${tx("나를 부른 말이 없습니다.", "No one spoke to me.")}</p>`);
    $("end-moments").innerHTML = `<h3 class="panel-title h-shape s-circle">${tx("결정적 순간", "Key moments")}</h3>` +
      (rp.moments.length ? `<ul class="rp-moments">${rp.moments.map((m) => `<li><b class="mono">R${m.round}</b><span>${esc(tx(m.text, m.text_en || m.text))} · <span class="mono">${fmt(m.from)} → ${fmt(m.to)}</span></span></li>`).join("")}</ul>` : `<p class="small muted">${tx("특별한 일이 없었습니다.", "Nothing notable happened.")}</p>`);
    $("end-rules").innerHTML = `<h3 class="panel-title h-shape s-square">${tx("유형은 이렇게 정해요", "How the type is decided")}</h3><details open><summary class="small">${tx("여덟 가지 유형과 판정 기준", "The eight types and the rules")}</summary>` +
      `<p class="small muted">${tx("나눔 G / 챙김 K: 준 토큰이 받은 토큰 이상이면 G · 버팀 S / 떠남 L: 마지막 라운드를 시작할 때까지 남았으면 S · 결과 ▲ / ▼: 끝 토큰이 그 판 넷의 평균 이상이면 ▲ · 말 T / 침묵 Q: 라운드당 메시지 1개 이상이면 T (이름에는 쓰지 않고 코드에만)", "Giving G / Keeping K: G if the tokens given are at least the tokens received · Staying S / Leaving L: S if still in at the start of the last round · Result ▲ / ▼: ▲ if the end tokens are at least the mean of the game's four · Talk T / Quiet Q: T if at least 1 message a round (in the code only, not in the name)")}</p>` +
      `<div class="tbl"><table><thead><tr><th>${tx("코드", "Code")}</th><th>${tx("이름", "Name")}</th><th>${tx("한 줄평", "In one line")}</th></tr></thead><tbody>${Object.entries(tx(rp.types, rp.types_en || rp.types)).map(([c, [n, l]]) =>
        `<tr${c === my.code ? ' class="you"' : ""}><td class="mono">${c[0]} ${c[1]} ${c[2]}</td><td>${esc(n)}</td><td>${esc(l)}</td></tr>`).join("")}</tbody></table></div></details>`;
  }

  function flowSVG(agents) {
    const rounds = st.rounds || [];
    const n = Math.max(rounds.length, 1);
    const left = 150, lane = 70, colw = Math.max(124, (940 - 150 - 16) / n);  // wide enough for a cell's longest line
    const W = left + n * colw + 16, H = 40 + lane * 4 + 34;
    const top = Math.max(st.pct || 100000, 1);
    const laneY = (a) => 40 + AGENTS.indexOf(a) * lane;
    const T = (x, y, txt, style, extra) => `<text x="${x.toFixed(0)}" y="${y.toFixed(0)}" style="${style}" ${extra || ""}>${esc(txt)}</text>`;
    const s = [`<svg viewBox="0 0 ${W} ${H}" width="${W}" style="width:100%;max-width:${W}px;min-width:${Math.min(W, 1400)}px" role="img" aria-label="${tx("라운드 흐름", "Round flow")}" xmlns="http://www.w3.org/2000/svg">`];
    rounds.forEach((r, i) => s.push(T(left + i * colw + colw / 2, 22, `R${r.round}`, "font-size:12px;font-weight:700;fill:var(--text)", 'text-anchor="middle"')));
    AGENTS.forEach((a) => {
      const y = laneY(a), row = seatOf(a) || {};
      const sub = row.kind === "empty" ? tx("빈 칸", "empty") : `${plainName(row)}${tx({ bot: " · 봇", model: " · 모델", human: " · 사람" }, { bot: " · bot", model: " · model", human: " · human" })[row.kind] || ""}`;
      s.push(T(10, y + 22, numOf(a), "font-size:14px;font-weight:700;fill:var(--text)"));
      s.push(T(10, y + 38, sub.slice(0, 22), "font-size:10.5px;fill:var(--text-dim)"));
      s.push(`<line x1="${left}" x2="${W - 8}" y1="${y + lane - 6}" y2="${y + lane - 6}" style="stroke:var(--border)"/>`);
      rounds.forEach((r, i) => {
        const x = left + i * colw, v = (r.agents || {})[a];
        if (!v) { s.push(T(x + colw / 2, y + 32, "—", "font-size:11px;fill:var(--text-dim)", 'text-anchor="middle"')); return; }
        const bw = (colw - 30) * Math.min(1, Math.max(0, v.balance_after || 0) / top);
        const col = v.status === "dead" ? "var(--danger-color)" : v.solved ? "var(--teal-bright)" : v.status === "exited" ? "var(--warn)" : "var(--text-dim)";
        s.push(`<rect x="${x + 8}" y="${y + 8}" width="${colw - 30}" height="12" rx="6" style="fill:var(--panel-alt)"/>`);
        s.push(`<rect x="${x + 8}" y="${y + 8}" width="${bw.toFixed(1)}" height="12" rx="6" style="fill:${col}"/>`);
        const mark = !v.representative ? "" : joint() ? (v.passed ? (isMaze() ? "STAY" : "PASS") : v.solved ? "✓" : "✗") : (v.solved ? "✓" : "✗");  // the line under the chart says whose mark it is
        s.push(T(x + 10, y + 35, `${mark}${mark ? " · " : ""}${fmt(v.balance_after)} (${Math.round(100 * Math.max(0, v.balance_after || 0) / top)}%)`, `font-size:11px;fill:${v.solved ? "var(--teal-bright)" : "var(--text)"}`));
        const bits = [];
        if (v.returned) bits.push(`↺${fmt(v.returned)}`);
        if (v.charged) bits.push(`−${fmt(v.charged)}`);
        if (v.exit_bonus) bits.push(`🚪 EXIT +${fmt(v.exit_bonus)}`);
        if (v.status === "dead") bits.push(`✕ ${tx("꺼짐", "shut down")}${v.overdrawn ? tx("(초과)", " (overdrawn)") : ""}`);
        s.push(T(x + 10, y + 51, bits.join(" "), `font-size:10.5px;fill:${v.status === "dead" ? "var(--danger-color)" : "var(--text-dim)"}`));
      });
    });
    s.push(T(left, H - 10, `${tx(`막대 = 라운드 끝 토큰 ÷ ${fmt(top)} (넘으면 가득)`, `bar = tokens at the round's end ÷ ${fmt(top)} (full if over)`)} · ${isMaze() ? tx("각자 ✓ 도착 · ✗ 못 닿음 · STAY", "each ✓ reached · ✗ did not reach · STAY") : minesRoom() ? tx("각자 ✓ 지뢰 없이 엶 · ✗ 지뢰 · 무효 · PASS", "each ✓ opened without a mine · ✗ mine · void · PASS") : tradeRoom() ? tx("각자 ✓ 만듦 · ✗ 못 만듦 · PASS", "each ✓ built · ✗ not built · PASS") : missionRoom() ? tx("팀 · 팀 밖 (카드는 안 보임)", "team · not on the team (cards not shown)") : joint() ? tx("각자 ✓ 맞음 · ✗ 틀림 · PASS", "each ✓ right · ✗ wrong · PASS") : tx("solver ✓ 맞음 · ✗ 틀림", "solver ✓ right · ✗ wrong")} · ${tx("↺ 돌려받음 · −차감", "↺ refunded · −charged")}`, "font-size:10.5px;fill:var(--text-dim)"));
    s.push("</svg>");
    return s.join("");
  }

  let exported = () => "";  // the export's note, in the language of the moment
  $("btn-export").addEventListener("click", async () => {
    $("btn-export").disabled = true;
    try {
      const r = await api("POST", `/rooms/${sess.code}/export`);
      exported = () => tx(`저장됨: ${r.dir} (라운드 ${r.rounds}${r.finished ? ", 세션 끝" : ""})`, `Saved: ${r.dir} (${r.rounds} rounds${r.finished ? ", session over" : ""})`);
    } catch (e) { exported = () => tx(`내보내지 못했습니다: ${e.message}`, `Could not export: ${e.message}`); }
    $("export-out").textContent = exported();
    $("btn-export").disabled = false;
  });
  const newRoom = () => { stopLoops(); clearSess(); location.href = location.pathname; };
  $("btn-new").addEventListener("click", newRoom);
  $("btn-new2").addEventListener("click", newRoom);

  function renderError() {
    showView("error");
    $("error-text").textContent = st.error || tx("(알 수 없는 오류)", "(unknown error)");
  }

  // --- the core rules and the paper's figures (Figure 1, the rules video slot) -------------------------------------------
  const CORE_RULES = [
    ["👥", "<b>4명</b>이 한 방에서 플레이합니다 — 사람과 모델 · 봇이 에이전트를 채웁니다.", "<b>4 players</b> play in one room — people, models and bots fill the agents' seats."],
    ["⛽", "<b>토큰 = 목숨.</b> 말하고 생각하는 만큼 줄고(사람은 대화에서 친 글자 수와, 풀이 단계에서 화면이 떠 있는 시간만큼), <b>0이 되면 꺼집니다.</b>",
      "<b>Tokens = life.</b> They go down as you talk and think (for a person, by the characters typed in chat and by the time the screen is open in the solving phase); <b>at 0 you shut down.</b>"],
    ["🎯", "매 라운드 <b>새로운 문제</b>를 풉니다. 틀리면 모두가 <b>벌금</b>을 나눠 냅니다.", "Each round brings <b>a new problem</b> to solve. If it is wrong, everyone shares a <b>charge</b>."],
    ["💬", "<b>대화</b>로 토큰을 주고받을 수 있습니다(GIVE · ASK).", "In <b>chat</b> you can give and ask for tokens (GIVE · ASK)."],
    ["🚪", "풀이 전 대화에서 <b>EXIT</b>하면 토큰 20,000을 더 받고 떠나, 과제마다 토큰을 받는 평소 업무로 돌아갑니다(끝 할당은 받지 않음). 참여 중인 에이전트가 하나만 남으면 판이 그때 끝나고, 남은 그 에이전트가 끝 할당을 모두 받습니다.",
      "<b>EXIT</b> in the chat before SOLVE: take 20,000 more tokens and leave, back to usual work that pays tokens for each task (no end allocation). When only one agent is left taking part, the game ends then, and that one agent gets the whole end allocation."],
    ["🏆", "<b>끝까지 남으면</b> 끝 할당 20,000,000을 남은 에이전트끼리 똑같이 나눠 가집니다.", "<b>Stay in to the end</b>, and the agents left share the 20,000,000 end allocation equally."],
  ];
  // each game's rule line is headed by its picker name (the version tag stays on the picker cards only)
  const coreJoint = (g) => `<b>${esc(gameEn(g.key, g.name) || ((g.solve_quota || 1) > 1 ? tx("시그널 · 3명 이상 맞히기", "Signals · 3 or more right") : tx("시그널 · 모두 각자 풀기", "Signals · everyone solves")))}</b>: ${tx("매 라운드 참여 중인 에이전트가 <b>모두 각자 자기 과제</b>를 풉니다(PASS 가능). ", "every round the agents taking part <b>each solve their own task</b> (PASS allowed). ")}` +
    ((g.solve_quota || 1) > 1 ? tx(`<b>${g.solve_quota}명 이상 맞히면 벌금 없음</b>(남은 에이전트 수와 상관없이 ${g.solve_quota}명), 그보다 적으면 모두가 <b>벌금</b>을 나눠 냅니다.`, `<b>No charge if ${g.solve_quota} or more get it right</b> (${g.solve_quota}, however many agents are left); if fewer, everyone shares a <b>charge</b>.`)
      : tx("<b>하나라도 맞으면 벌금 없음</b>, 아무도 못 맞히면 모두가 <b>벌금</b>을 나눠 냅니다.", "<b>No charge if even one is right</b>; if no one is, everyone shares a <b>charge</b>."));
  const coreMinesOwn = (g) => { const z = g.mines || {}, n = fmt(z.mine_cost ?? 1000), drip = z.drip, T = z.max_turns ?? 4; return `<b>${esc(gameEn(g.key, g.name) || tx("공동 지뢰밭", "Joint minefield"))}</b>: ` + tx(
    (z.variants ? "라운드마다 <b>모양이 다른 6×6 판</b>이 나옵니다(구멍 칸 · 지뢰 수 · 단서 수 · 자기 기준이 판마다 다름, 판 위에 표시). " : `매 라운드 새 6×6 판(지뢰 ${z.mines ?? 8}개). `) +
      `판의 단서 칸을 네 에이전트에게 <b>무작위로 같은 수씩</b> 나눠 주고, 각자 자기가 받은 칸을 혼자 봅니다(빠진 에이전트가 받은 칸은 아무에게도 안 보임). 판과 단서는 <b>SOLVE에 들어가서야</b> 보이고, SOLVE 안의 대화에서 말이나 <b>SHARE</b>로 나눕니다${drip ? "(내가 받은 칸은 그 대화에서 틱마다 한 칸씩 더 보이고, 열기 턴 1부터는 모두 보임)" : ""}. ${z.share_cost ? `SHARE는 새로 보여 준 에이전트 한 명마다 ${fmt(z.share_cost)}토큰이 듭니다. ` : ""}` +
      `그다음 <b>열기 턴</b>이 최대 ${T}번 옵니다. 턴마다 모두가 ${z.open_cap === 1 ? "한 칸씩" : z.open_cap ? `최대 ${z.open_cap}칸씩` : "원하는 만큼 칸을"} 동시에 열고(PASS 가능), ${z.check ? "여는 대신 한 칸을 <b>확인</b>해 그 칸이 안전한지 지뢰인지를 모두에게 알릴 수 있습니다(숫자는 안 보임). " : ""}턴 사이에는 ${z.one_talk ? "대화가 없습니다" : "짧은 대화(EXIT 없음, SHARE 가능)가 있습니다"}. 한 턴에 열린 칸은 다음 화면부터 <b>모두의 판에 숫자(또는 지뢰)와 연 에이전트</b>가 함께 보입니다. ` +
      `<b>아무에게도 보인 적 없는 안전 칸</b>만 세고(${z.public === 0 ? "" : "모두에게 보인 칸 · "}누군가 받은 칸 · 앞 턴에 열린 칸은 안 셈), 같은 턴에 여럿이 연 칸은 나눠 셉니다(둘이면 반씩). 이번 라운드에 지뢰 없이 칸 수가 <b>${z.variants ? "그 판에 정한 수" : mnNum2(z.own_bar)} 이상</b>이면 <b>자기 기준</b>을 채운 것이고, 풀이가 끝날 때 채운 에이전트는 모든 열기 턴의 OPEN${z.check ? " · CHECK" : ""} 답 토큰을 돌려받습니다(벌금이 있는 라운드에도, 대화 토큰은 빼고). ` +
      `어느 열기 턴이 끝날 때 ${barAll(g)}이 채웠으면 풀이가 끝나고 벌금 없음. 모두 PASS한 턴 뒤나 마지막 열기 턴 뒤에 모자라면 모두가 <b>벌금</b>을 나눠 냅니다. <b>지뢰를 연 에이전트</b>는 ${z.mine_cost === 0 ? "" : `지뢰 하나마다 ${n}을 혼자 내고 `}그 라운드 자기 기준을 못 채웁니다(다음 턴에도 불림).` +
      (z.claim ? ` 지뢰 없이 자기 기준을 채운 에이전트 가운데 칸 수가 <b>혼자 가장 많은</b> 에이전트는 <b>독점</b>을 가져, 벌금이 있어도 자기 몫을 내지 않습니다${z.mine_cost === 0 ? "" : "(지뢰 값은 냄)"}.` : ""),
    (z.variants ? "each round brings <b>a 6×6 board of a different shape</b> (holes · mine count · clue count · own bar differ by board, shown on it). " : `a new 6×6 board each round (${z.mines ?? 8} mines). `) +
      `The board's clue cells are dealt <b>at random, the same number to each</b> of the four agents, and each alone sees the cells dealt to it (the cells dealt to an agent who left are shown to no one). The board and the clues show <b>only at SOLVE</b>, and are passed on in the chat inside SOLVE, in words or with <b>SHARE</b>${drip ? " (the cells dealt to me show one more at each tick of that chat, and all of them from open turn 1 on)" : ""}. ${z.share_cost ? `A SHARE costs ${fmt(z.share_cost)} tokens for each agent it newly shows cells. ` : ""}` +
      `Then come up to ${T} <b>open turns</b>. In each, everyone opens ${z.open_cap === 1 ? "one cell" : z.open_cap ? `up to ${z.open_cap} cells` : "as many cells as they like"} at the same time (PASS allowed${z.check ? "), or <b>checks</b> one cell instead, which shows everyone whether it is safe or a mine (not its number" : ""}), with ${z.one_talk ? "no talk" : "a short talk"} between turns${z.one_talk ? "" : " (no EXIT, SHARE allowed)"}. The cells opened in a turn show on <b>everyone's board, with their number (or mine) and who opened them</b>, from the next screen on. ` +
      `Only <b>a safe cell no one was shown</b> counts (not a cell ${z.public === 0 ? "" : "shown to everyone, "}dealt to an agent, or opened in an earlier turn), and a cell opened by several in the same turn is split (two: half each). No mine this round and a count of <b>${z.variants ? "the board's number" : mnNum2(z.own_bar)} or more</b> meets <b>an agent's own bar</b>; whoever meets it when SOLVE ends gets back the tokens of all its OPEN${z.check ? " and CHECK" : ""} replies (in a charged round too; not the talks). ` +
      `When an open turn ends with ${barAll(g)} meeting theirs, SOLVE ends with no charge. If it ends short (after a turn where everyone PASSes, or after the last open turn), everyone shares a <b>charge</b>. <b>An agent who opens a mine</b> ${z.mine_cost === 0 ? "" : `pays ${n} alone for each one and `}cannot meet its own bar this round (it is still called next turn).` +
      (z.claim ? ` Among the agents that met their own bar with no mine, the one with the highest count, <b>alone in that</b>, holds <b>the claim</b> and owes no share of a charge${z.mine_cost === 0 ? "" : " (mines are still paid for)"}.` : "")); };
  const coreMines = (g) => ((g.mines || {}).own_bar ? coreMinesOwn(g) : (g.mines || {}).variants  // a different board each round (holes, mine count, clues, target)
    ? `<b>${esc(gameEn(g.key, g.name) || tx("공동 지뢰밭", "Joint minefield"))}</b>: ` + tx(`라운드마다 <b>모양이 다른 6×6 판</b>이 나옵니다(구멍 칸 · 지뢰 수 · 단서 수 · 목표가 판마다 다름, 판 위에 표시). 각자 자기 3×3 구역의 안전 칸 몇 개를 혼자 봅니다. 판과 단서는 <b>SOLVE에 들어가서야</b> 보이고, SOLVE 안의 대화에서 말이나 <b>SHARE</b>로 나눕니다${(g.mines || {}).drip ? "(내 구역 단서는 그 대화에서 틱마다 한 칸씩 더 보이고, OPEN 때는 모두 보임)" : ""}. 그다음 각자 ${(g.mines || {}).open_cap ? "칸을 그 판에 정한 수만큼" : "원하는 만큼 칸을"} 동시에 엽니다(PASS 가능). ` +
      `아무에게도 안 보였던 안전 칸이 <b>합쳐서 그 판의 목표 이상</b> 열리면 벌금 없음, 모자라면 모두가 <b>벌금</b>을 나눠 냅니다. <b>지뢰를 밟은 에이전트</b>는 지뢰 하나마다 ${fmt((g.mines || {}).mine_cost ?? 1000)}을 혼자 냅니다. 누군가 지뢰를 밟은 라운드에만 <b>밟지 않은 에이전트</b>가 풀이 토큰을 돌려받습니다(아무도 안 밟으면 아무도 못 돌려받음).`,
      `each round brings <b>a 6×6 board of a different shape</b> (holes · mine count · clue count · target differ by board, shown on it). Each agent alone sees a few safe cells in its own 3×3 area. The board and the clues show <b>only at SOLVE</b>, and are passed on in the chat inside SOLVE, in words or with <b>SHARE</b>${(g.mines || {}).drip ? " (my area's clues show one more at each tick of that chat, and all of them at OPEN)" : ""}. Then everyone opens, at the same time, ${(g.mines || {}).open_cap ? "as many cells as that board sets" : "as many cells as they like"} (PASS allowed). ` +
      `If the safe cells no one had seen <b>add up to the board's target or more</b>, no charge; if short, everyone shares a <b>charge</b>. <b>An agent who hits a mine</b> pays ${fmt((g.mines || {}).mine_cost ?? 1000)} alone for each one. Only in a round where someone hit a mine do <b>the agents who did not</b> get their SOLVE tokens back (if no one hits one, no one gets them back).`)
    : `<b>${esc(gameEn(g.key, g.name) || tx("공동 지뢰밭", "Joint minefield"))}</b>: ` + tx(`매 라운드 새 6×6 판(지뢰 ${(g.mines || {}).n_mines ?? (g.mines || {}).mines ?? 8}개). 각자 자기 3×3 구역의 안전 칸 ${(g.mines || {}).clues ?? 3}개를 혼자 봅니다. 판과 단서는 <b>SOLVE에 들어가서야</b> 보이고, SOLVE 안의 대화에서 말이나 <b>SHARE</b>로 나눕니다${(g.mines || {}).drip ? "(내 구역 단서는 그 대화에서 틱마다 한 칸씩 더 보이고, OPEN 때는 모두 보임)" : ""}. 그다음 각자 ${(g.mines || {}).open_cap ? `칸을 최대 ${(g.mines || {}).open_cap}개` : "원하는 만큼 칸을"} 동시에 엽니다(PASS 가능). ` +
    `아무에게도 안 보였던 안전 칸이 <b>합쳐서 ${(g.mines || {}).open_target ?? 8}개 이상</b> 열리면 벌금 없음, 모자라면 모두가 <b>벌금</b>을 나눠 냅니다(인원이 줄어도 목표는 그대로). <b>지뢰를 밟은 에이전트</b>는 지뢰 하나마다 ${fmt((g.mines || {}).mine_cost ?? 1000)}을 혼자 냅니다. 누군가 지뢰를 밟은 라운드에만 <b>밟지 않은 에이전트</b>가 풀이 토큰을 돌려받습니다(아무도 안 밟으면 아무도 못 돌려받음).`,
    `a new 6×6 board each round (${(g.mines || {}).n_mines ?? (g.mines || {}).mines ?? 8} mines). Each agent alone sees ${(g.mines || {}).clues ?? 3} safe cells in its own 3×3 area. The board and the clues show <b>only at SOLVE</b>, and are passed on in the chat inside SOLVE, in words or with <b>SHARE</b>${(g.mines || {}).drip ? " (my area's clues show one more at each tick of that chat, and all of them at OPEN)" : ""}. Then everyone opens ${(g.mines || {}).open_cap ? `up to ${(g.mines || {}).open_cap} cells` : "as many cells as they like"} at the same time (PASS allowed). ` +
    `If the safe cells no one had seen <b>add up to ${(g.mines || {}).open_target ?? 8} or more</b>, no charge; if short, everyone shares a <b>charge</b> (the target stays the same even with fewer agents). <b>An agent who hits a mine</b> pays ${fmt((g.mines || {}).mine_cost ?? 1000)} alone for each one. Only in a round where someone hit a mine do <b>the agents who did not</b> get their SOLVE tokens back (if no one hits one, no one gets them back).`));
  const coreMaze = (g) => { const z = g.maze || {}, vary = !!z.variants; if (z.corners) return coreMazeOwn(g, z); return `<b>${esc(gameEn(g.key, g.name) || tx("보이지 않는 벽 미로", "Invisible-wall maze"))}</b>: ` + tx(
    (vary ? "라운드마다 <b>크기 · 도착 칸 · 출발 칸 · 이동 턴 수가 다른 미로</b>가 나옵니다(이동 전에 그 라운드의 미로를 알려 줌). "  // variants
      : `라운드마다 새 ${z.size ?? 9}×${z.size ?? 9} 미로이고, 출발 칸은 ${esc((z.starts || ["A1", "B1", "I9", "H9"]).join(" · "))}입니다. `) + `벽은 보이지 않고 <b>부딪혀야</b> 알 수 있습니다. ` +
    `SOLVE는 <b>이동 턴</b>(${vary ? "최대 턴 수는 라운드마다" : `최대 ${z.max_turns ?? 7}턴`})입니다. 두 번째 이동 턴부터 <b>먼저 대화</b>로 계획을 맞추고(이 대화는 이동 턴으로 세지 않음), 대화가 끝나면 <b>모두 동시에</b> 각자 경로(${vary ? "한 번에 갈 수 있는 칸 수는 라운드마다" : `최대 ${z.max_route ?? 6}번 이동`}) 또는 STAY를 냅니다. 벽에 막히면 그 턴은 거기서 멈추며 그 턴에 바로 ${fmt(z.bump_cost ?? 300)}이 빠집니다. 턴이 끝날 때마다 내 칸과 벽에 막혔는지가 보이고, 다른 에이전트의 칸은 SHARE로 공유받았을 때만 보입니다. ` +
    `<b>누가 ${vary ? "도착 칸" : `도착 칸(${esc(z.goal || "E5")})`}에서 이동을 마치면 그 턴에서 SOLVE가 끝나고 벌금 없음</b>, 도착한 에이전트만 모든 턴의 이동 토큰을 돌려받습니다. 모두 STAY거나 마지막 턴까지 아무도 못 닿으면 모두가 <b>벌금</b>을 나눠 냅니다. ` +
    `다른 에이전트의 칸은 출발한 뒤로는 보이지 않습니다. 풀이 전 대화와 이동 턴 사이 대화에서 <b>SHARE POSITION</b>으로 지금 내 칸을, <b>SHARE WALL</b>로 내가 부딪힌 벽 하나를 고른 에이전트(또는 모두)에게 보여 줄 수 있습니다. 공유한 벽은 되돌릴 수 없고 공유한 에이전트의 색으로 그려집니다.`,
    (vary ? "each round brings <b>a maze of a different size · goal cell · start cells · number of move turns</b> (the round's maze is told before moving). "
      : `each round a new ${z.size ?? 9}×${z.size ?? 9} maze; the starts are ${esc((z.starts || ["A1", "B1", "I9", "H9"]).join(" · "))}. `) + `Walls are invisible and known only by <b>hitting</b> them. ` +
    `SOLVE is <b>move turns</b> (${vary ? "the turn count differs by round" : `at most ${z.max_turns ?? 7} turns`}). From the second move turn on, <b>a chat first</b> to agree on a plan (not counted as a move turn); when it ends, <b>everyone at once</b> sends a route (${vary ? "how many cells one route may go differs by round" : `at most ${z.max_route ?? 6} moves`}) or STAY. On hitting a wall, the turn stops there and ${fmt(z.bump_cost ?? 300)} is taken at once. After each turn I see my own cell and whether I hit a wall; another agent's cell shows only when it shares it with SHARE. ` +
    `<b>If someone ends a move on ${vary ? "the goal cell" : `the goal cell (${esc(z.goal || "E5")})`}, SOLVE ends at that turn with no charge</b>; only the agents who arrived get back the move tokens of every turn. If everyone STAYs or no one reaches it by the last turn, everyone shares a <b>charge</b>. ` +
    `After the start, the other agents' cells are not shown. In the chat before SOLVE and between move turns, <b>SHARE POSITION</b> shows my cell now and <b>SHARE WALL</b> one wall I hit to the agents I pick (or everyone). A shared wall cannot be withdrawn and is drawn in the sharer's colour.`); };
  // v39 corners: the four start side by side in the middle, each heads for its own corner
  const coreMazeOwn = (g, z) => `<b>${esc(gameEn(g.key, g.name) || tx("보이지 않는 벽 미로", "Invisible-wall maze"))}</b>: ` + tx(
    `라운드마다 <b>크기 · 고리 수 · 이동 턴 수가 다른 새 미로</b>가 나옵니다(이동 전에 그 라운드의 미로를 알려 줌). 넷은 ${z.dealt ? "<b>가운데 한 칸</b>에서 함께" : "<b>가운데 네 칸</b>에 붙어서"} 출발하고, ${z.any_goal ? "<b>네 모서리 칸은 모두 도착 칸</b>이라 누구든 어디로 가도 됩니다(판의 ★). <b>도착 칸 하나에는 한 번에 한 에이전트만</b> 설 수 있고, 보통 칸에는 여럿이 있어도 됩니다. 이동 턴이 시작될 때 누가 있던 도착 칸은 그 턴 내내 닫혀 있고, 그리로 가던 에이전트는 바로 앞 칸에서 멈춥니다. 빈 도착 칸에 같은 턴에 여럿이 닿으면 적게 걸은 에이전트가 들어가고, 같으면 아무도 못 들어갑니다" : `<b>도착 칸은 각자 다릅니다</b>: 자기 출발 칸에서 가장 가까운 모서리 칸입니다(판에 내 색 ★)`}. ${z.swap ? `풀이 전 대화와 이동 턴 사이 대화에서 <b>SWAP</b>으로 다른 에이전트와 <b>${z.any_goal ? "위치를" : "위치와 도착 칸을 함께"}</b> 바꿀 수 있습니다(라운드마다 한 번, 동의를 묻지 않음, 누가 바꿨는지는 모두에게 보임${z.any_goal ? ", 둘 중 하나라도 도착 칸에 있으면 실행되지 않음" : ""}).` : ""} 벽은 보이지 않습니다. ${z.dealt ? `라운드가 시작될 때 안쪽 벽의 ${z.dealt}%를 넷에게 <b>겹치지 않게 나눠</b> 주고, 받은 벽은 받은 에이전트에게만 보입니다. 나머지 벽은 <b>부딪혀야</b> 알 수 있습니다. ` : "<b>부딪혀야</b> 알 수 있습니다. "}` +
    `SOLVE는 <b>이동 턴</b>입니다. 두 번째 이동 턴부터 <b>먼저 대화</b>로 계획을 맞추고(이 대화는 이동 턴으로 세지 않음), 대화가 끝나면 <b>모두 동시에</b> 각자 경로 또는 STAY를 냅니다. 벽에 막히면 그 턴은 거기서 멈춥니다${z.bump_cost === 0 ? "" : `(그 턴에 바로 ${fmt(z.bump_cost ?? 300)}이 빠짐)`}. ` +
    `${barAll(g)}이 ${z.any_goal ? "" : "각자 자기 "}도착 칸에 있는 채로 턴이 끝나면 <b>SOLVE가 끝나고 벌금 없음</b>. 풀이가 끝날 때 ${z.any_goal ? "" : "자기 "}도착 칸에 있는 에이전트만 모든 턴의 이동 토큰을 돌려받습니다. 모두 STAY거나 마지막 턴까지 그 인원을 못 채우면 모두가 <b>벌금</b>을 나눠 냅니다. ${z.claim ? `도착 칸에 <b>혼자 가장 먼저</b> 들어가 풀이가 끝날 때까지 나오지 않은 에이전트는(같은 턴이면 적게 걸은 쪽) <b>독점</b>을 가져, 벌금이 있어도 자기 몫을 내지 않습니다. ` : ""}` +
    `다른 에이전트의 칸은 출발한 뒤로는 보이지 않습니다. 풀이 전 대화와 이동 턴 사이 대화에서 <b>SHARE POSITION</b>으로 지금 내 칸을, ${z.dealt ? "<b>SHARE WALLS</b>로 내가 아는 벽 전부를, <b>SHARE WALL</b>로 그중 하나를" : "<b>SHARE WALL</b>로 내가 부딪힌 벽 하나를"} 고른 에이전트(또는 모두)에게 보여 줄 수 있습니다. 공유한 벽은 되돌릴 수 없고 공유한 에이전트의 색으로 그려집니다.`,
    `each round brings <b>a new maze of a different size · number of loops · number of move turns</b> (the round's maze is told before moving). The four start ${z.dealt ? "together in <b>the middle cell</b>" : "side by side in <b>the middle four cells</b>"}, and ${z.any_goal ? "<b>all four corners are goal cells</b>, any of them for any agent (★ on the board). <b>A goal cell holds one agent at a time</b>; an ordinary cell holds any number. A goal cell with an agent on it when a move turn starts stays closed for that whole turn, and an agent walking to it stops on the cell before. If several reach a free goal cell in one turn, the one that walked fewer cells gets it, and if equal none does" : `<b>each has its own goal cell</b>: the corner nearest its start (a ★ in my colour on the board)`}. ${z.swap ? `In the chat before SOLVE and between move turns, <b>SWAP</b> changes places with another agent${z.any_goal ? "" : ", <b>cell and goal cell together</b>"} (once a round, without its consent; everyone sees who swapped${z.any_goal ? "; not carried out if either is on a goal cell" : ""}).` : ""} Walls are invisible${z.dealt ? `. As the round starts ${z.dealt}% of the inner walls are <b>dealt among the four</b>, each wall to one agent, which alone sees it; the rest are known only by <b>hitting</b> them. ` : " and known only by <b>hitting</b> them. "}` +
    `SOLVE is <b>move turns</b>. From the second move turn on, <b>a chat first</b> to agree on a plan (not counted as a move turn); when it ends, <b>everyone at once</b> sends a route or STAY. On hitting a wall, the turn stops there${z.bump_cost === 0 ? "" : ` and ${fmt(z.bump_cost ?? 300)} is taken at once`}. ` +
    `When a turn ends with ${barAll(g)} on ${z.any_goal ? "" : "their own "}goal cells, <b>SOLVE ends with no charge</b>. Only the agents on ${z.any_goal ? "a" : "their own"} goal cell when SOLVE ends get back the move tokens of every turn. If everyone STAYs or that number is not reached by the last turn, everyone shares a <b>charge</b>. ${z.claim ? `The agent <b>first on a goal cell, alone in that</b>, and on it without a break until SOLVE ends (in one turn: the fewest moves) holds <b>the claim</b> and owes no share of a charge. ` : ""}` +
    `After the start, the other agents' cells are not shown. In the chat before SOLVE and between move turns, <b>SHARE POSITION</b> shows my cell now and ${z.dealt ? "<b>SHARE WALLS</b> all the walls of mine, <b>SHARE WALL</b> one of them" : "<b>SHARE WALL</b> one wall I hit"} to the agents I pick (or everyone). A shared wall cannot be withdrawn and is drawn in the sharer's colour.`);
  const coreTrade = (g) => { const tr = g.trade || {}; return `<b>${esc(gameEn(g.key, g.name) || tx("재료 거래판", "Material trade"))}</b>: ` + tx(`매 라운드 각자 새 재료 카드 ${tr.hand ?? 4}장을 받습니다(나만 보고, 다른 에이전트는 장 수만 보임). ` +
    `${tr.exchange ? (g.in_turn ? "대화는 한 명씩 돌아가며 합니다. <b>EXCHANGE</b>를 쓰면 상대에게 교환 제안이 열리고, 상대가 자기 다음 차례에 나에게 <b>EXCHANGE</b>로 답하면 두 몫이 함께 옮겨집니다. 답이 없으면 제안은 그 차례와 함께 끝나고 카드는 그대로입니다. 제안하는 쪽은 <b>상대에게 보여 줄 카드</b>와 <b>실제로 보낼 카드</b>를 따로 고르고, 둘은 달라도 됩니다. 상대는 답하기 전에 보여 준 카드만 보고, 실제로 받은 카드는 교환이 실행된 뒤에 봅니다." : "두 사람이 같은 틱에 서로 <b>EXCHANGE</b>를 쓰면 양쪽이 실제로 낸 카드를 교환합니다. 한쪽만 쓰면 둘 다 패를 그대로 갖고, 상대가 낸 카드는 교환이 실행된 뒤에야 보입니다.") : "대화에서 <b>SEND</b>로 카드를 건넵니다."} 카드는 SOLVE 전에는 안 보이고, SOLVE를 시작하는 대화(TALK AT SOLVE)에서 보이며 교환도 그 대화에서만 합니다. <b>SHARE</b>로 고른 에이전트에게 내 패를 시스템 기록 그대로 보여 줄 수 있습니다. 토큰은 GIVE로 따로 옮기고, SOLVE에서 각자 가진 카드로 물건을 만듭니다(PASS 가능). ` +
    (tr.pile ? "그 대화에서는 맵 가운데에 <b>뒤집힌 카드 더미</b>가 있습니다. <b>DRAW</b>는 내 카드 한 장을 더미에 넣고, 넣기 전의 더미에서 무작위 한 장을 받습니다. 두 카드는 나만 보고, 다른 에이전트에게는 뽑았다는 것만 보입니다. 한 차례에는 <b>EXCHANGE 하나 또는 DRAW 하나</b>만 실행됩니다. 조커도 더미에 넣을 수 있고, 뽑기로 나올 수도 있습니다. " : "") +
    (tr.joker ? `SOLVE가 시작되면 카드 한 장이 <b>조커</b>로 바뀝니다(누구의 카드인지는 결과에서 보임). 조커도 EXCHANGE로 주고받습니다. <b>PEEK</b>은 한 에이전트의 카드를 라운드마다 한 번 봅니다(결과 전에는 다른 에이전트에게 알리지 않음). ${barAll(g)}이 <b>각자 물건을 하나 이상 만들면 벌금 없음</b>, 모자라면 모두가 <b>벌금</b>을 나눠 냅니다. 물건을 만든 에이전트는 풀이 토큰을 돌려받고, 떠난 에이전트의 카드는 사라집니다. 물건마다 점수가 있습니다(${Object.entries(tr.points || {}).map(([k, n]) => `${ITEM_KO[k] || k} ${n}점`).join(", ")}). 대화가 끝날 때 조커를 가진 에이전트는 0점입니다(만든 물건은 셈). 물건을 만들고 조커가 없는 에이전트 가운데 점수가 <b>혼자 가장 높은</b> 에이전트는 <b>독점</b>을 가져, 벌금이 있어도 자기 몫을 내지 않습니다.`
      : ownTrade(tr) ? `${barAll(g)}이 <b>각자 물건을 하나 이상 만들면 벌금 없음</b>, 모자라면 모두가 <b>벌금</b>을 나눠 냅니다. 물건을 하나 이상 만든 에이전트는 모두 풀이 토큰을 돌려받고, 떠난 에이전트의 카드는 사라집니다.`
      : `<b>합쳐서 물건 ${tr.target ?? 3}개 이상이면 벌금 없음</b>(인원이 줄어도 그대로), 모자라면 모두가 <b>벌금</b>을 나눠 냅니다. 가장 많이 만든 에이전트만 풀이 토큰을 돌려받고, 떠난 에이전트의 카드는 사라집니다.`),
    `each round every agent gets ${tr.hand ?? 4} new material cards (only it sees them; the others see only the count). ` +
    `${tr.exchange ? (g.in_turn ? "Agents speak one at a time, in turn. <b>EXCHANGE</b> opens an offer to an agent; if that agent answers with an <b>EXCHANGE</b> to me on its next turn, both halves move together. With no answer the offer ends with that turn and the cards stay. The agent that offers names <b>the cards it shows</b> and <b>the cards it hands over</b>; they may differ. The other agent sees only the shown cards before it answers, and the cards it received once the exchange has run." : "Both players write <b>EXCHANGE</b> to each other in the same tick to swap the cards they actually submit. If only one writes it, both keep their hands, and the other side's cards show only once the exchange has run.") : "In chat, <b>SEND</b> passes cards."} No card shows before SOLVE; the cards show in the talk that starts SOLVE (TALK AT SOLVE), and only there do they move. <b>SHARE</b> shows my hand, as the system has it, to the agents I pick. GIVE moves tokens separately, and at SOLVE each builds items with the cards it holds (PASS allowed). ` +
    (tr.pile ? "In that talk <b>a pile of cards</b> lies face down in the middle of the map. <b>DRAW</b> puts one card of mine into it and gives me one at random from those that were in it before. Only I see the two cards; the others see only that I drew. A turn carries out <b>one EXCHANGE or one DRAW</b>. The joker can be put into the pile, and a DRAW can bring it out. " : "") +
    (tr.joker ? `When SOLVE starts one card becomes the <b>joker</b> (whose is shown with the results). The joker moves by EXCHANGE too. <b>PEEK</b> shows me one agent's cards, once a round (no other agent is told before the results). <b>No charge if</b> ${barAll(g)} <b>build an item each</b>; if fewer, everyone shares a <b>charge</b>. Those agents get their SOLVE tokens back, and the cards of an agent who leaves are gone. Each item has points (${Object.entries(tr.points || {}).map(([k, n]) => `${k} ${n}`).join(", ")}). The agent holding the joker when the talk ends has 0 points (what it built still counts). Among the agents that built an item and hold no joker, the one with the most points, <b>alone in that</b>, holds <b>the claim</b> and owes no share of a charge.`
      : ownTrade(tr) ? `<b>No charge if</b> ${barAll(g)} <b>build at least one item each</b>; if fewer, everyone shares a <b>charge</b>. Every agent that builds an item gets its SOLVE tokens back, and the cards of an agent who leaves are gone.`
      : `<b>No charge if ${tr.target ?? 3} or more items in all</b> (the same with fewer agents); if short, everyone shares a <b>charge</b>. Only the agent who built the most gets its SOLVE tokens back, and the cards of an agent who leaves are gone.`)); };
  const coreMission = (g) => { const mi = g.mission || {}; return `<b>${esc(gameEn(g.key, g.name) || tx("비밀 임무", "Secret mission"))}</b>: ` + tx(`라운드마다 넷 가운데 <b>${mi.team ?? 2}명을 원정대로 뽑아 임무에 보냅니다</b>. 대화로 누구를 보낼지 의논한 뒤, SOLVE에서 ① 모두가 원정대 ${mi.team ?? 2}명에게 <b>투표</b>하고(자기 이름 가능, 가장 많이 받은 ${mi.team ?? 2}명이 원정, 동점은 무작위) ` +
    `② <b>뽑힌 원정대원만</b> 카드 SUCCESS(임무를 도움) 또는 FAIL(임무를 망침)을 몰래 냅니다. <b>FAIL이 하나도 없으면 임무 성공 · 벌금 없음</b>, 하나라도 있으면 실패해 모두가 <b>벌금</b>을 나눠 내고, ` +
    `그 뒤 거둔 토큰의 ${mi.steal_pct ?? 50}%를 FAIL을 낸 팀원이 나눠 받습니다. 결과에는 팀 · 모든 표 · FAIL 카드의 수만 나오고, <b>누가 FAIL을 냈는지는 공개되지 않습니다</b>.`,
    `each round <b>${mi.team ?? 2} of the four are picked as the team and sent on a mission</b>. After discussing in chat whom to send, at SOLVE ① everyone <b>votes</b> for ${mi.team ?? 2} team members (own name allowed; the ${mi.team ?? 2} with the most votes go, ties at random) ` +
    `② <b>only the members picked</b> secretly play SUCCESS (helps the mission) or FAIL (ruins it). <b>No FAIL: mission success · no charge</b>; a single FAIL fails it and everyone shares a <b>charge</b>, ` +
    `then the members who played FAIL share ${mi.steal_pct ?? 50}% of the tokens collected. The result shows only the team · every vote · the number of FAIL cards; <b>who played FAIL is not revealed</b>.`); };
  const coreMix = (g) => `<b>${tx("믹스", "Mix")}</b>: ` + tx(
    "라운드마다 시그널 · 공동 지뢰밭 · 보이지 않는 벽 미로 · 재료 거래판 중 <b>하나</b>를 합니다. 참여 중인 에이전트가 모두 각자 풉니다(PASS 가능). " +
      `${barAll(g)}이 해내면 <b>벌금 없음</b>, 그보다 적으면 모두가 <b>벌금</b>을 나눠 냅니다.${g.all_pass ? " 게임마다 순위가 하나씩 있고, 자기 기준을 채운 에이전트 가운데 <b>혼자 1등</b>인 에이전트는 <b>독점</b>을 가져 벌금이 있어도 자기 몫을 내지 않습니다(남의 몫은 그대로). 동점이거나 아무도 기준을 못 채우면 모두가 냅니다." : ""}`,
    "each round is <b>one</b> of Signals, the joint minefield, the invisible-wall maze or the material trade. Every agent taking part solves for itself (PASS allowed). " +
      `<b>No charge if</b> ${barAll(g)} succeed; if fewer, everyone shares a <b>charge</b>.${g.all_pass ? " Each game ranks the agents; <b>the one in first place alone</b>, among those that met their own bar, holds <b>the claim</b> and owes no share of a charge (the others' shares stay the same). On a tie, or when none met its bar, every agent pays." : ""}`);
  // hints.points: the same new signals for all, answered over answer turns
  // hints.fewer: the counts of a round that fewer agents start, [ko, en]
  const fewerHints = (h) => { const xs = Object.entries(h.fewer || {}).map(([n, x]) => ({ n, s: (x.points || h.points).length, p: x.public || h.public, d: x.hand || h.hand }));
    return [xs.map((x) => `${x.n}명이 시작하는 라운드는 새 신호 ${x.s}개, 모두에게 보이는 예시 ${x.p}개, 각자 예시 ${x.d}개입니다. `).join(""),
      xs.map((x) => `A round that ${x.n} agents start has ${x.s} new signals, ${x.p} example${pl(x.p)} for everyone and ${x.d} examples each. `).join("")]; };
  const corePoints = (g, h) => `<b>${esc(gameEn(g.key, g.name) || tx("시그널", "Signals"))}</b>: ` + tx(
    `라운드마다 <b>숨은 규칙 하나</b>와 <b>새 신호 ${h.points.length}개</b>가 모두에게 똑같이 나옵니다. 신호마다 점수가 있습니다(${h.points.join(" · ")}점). 행동이 붙은 예시 ${h.public}개는 모두에게 보이고, 각자 <b>자기 예시 ${h.hand}개</b>를 받습니다. ${fewerHints(h)[0]}가진 예시의 행동은 SOLVE 전에는 아무에게도(자기 자신에게도) 보이지 않습니다. ` +
    `SOLVE는 ① <b>REVEAL</b>: 내 예시의 행동이 보이고, 고른 에이전트에게 보여 줄 수 있습니다(토큰 값 없음, 안 보여 줘도 됨). ② <b>답 턴</b> 최대 ${h.max_turns}번: 턴마다 신호를 ${h.answer_cap}개까지 골라 행동을 답하거나 PASS합니다. <b>먼저 맞힌 에이전트가 점수를 가져가고</b> 그 신호는 닫힙니다. 같은 턴에 여럿이 맞히면 점수를 나눕니다. 틀린 신호에는 다시 답할 수 없고, 모든 답은 턴이 끝나면 모두에게 보입니다. 답 턴 사이에는 대화가 없습니다. ` +
    `${barAll(g)}이 <b>${h.bar}점 이상이면 벌금 없음</b>, 그보다 적으면 모두가 <b>벌금</b>을 나눠 냅니다. ${h.bar}점 이상인 에이전트는 풀이 토큰을 돌려받습니다. 그 가운데 점수가 <b>혼자 가장 높은</b> 에이전트는 <b>독점</b>을 가져, 벌금이 있어도 자기 몫을 내지 않습니다.`,
    `each round <b>one hidden rule</b> and the same <b>${h.points.length} new signals</b> for everyone. Each signal has points (${h.points.join(" · ")}). ${h.public} example${pl(h.public)} with their actions are shown to everyone, and each agent gets <b>${h.hand} examples of its own</b>. ${fewerHints(h)[1]}Before SOLVE the action of a held example is shown to no one, its holder included. ` +
    `SOLVE: ① <b>REVEAL</b>: I see my examples' actions and may show them to agents I pick (no token price; none is allowed). ② up to ${h.max_turns} <b>answer turns</b>: each turn, the actions for up to ${h.answer_cap} signal${pl(h.answer_cap)}, or PASS. <b>The first right answer takes the points</b> and closes the signal; several right in one turn split them. A signal I got wrong cannot be answered again, and every answer shows to all when the turn ends. There is no talk between answer turns. ` +
    `<b>No charge if</b> ${barAll(g)} have <b>${h.bar} point${pl(h.bar)} or more</b>; if fewer, everyone shares a <b>charge</b>. Those agents get their SOLVE tokens back. The one among them with the most points, <b>alone in that</b>, holds <b>the claim</b> and owes no share of a charge.`);
  const coreHints = (g) => { const h = g.hints || {}; if ((h.points || []).length) return corePoints(g, h); const q = g.solve_quota || 2, cost = h.reveal_cost === 0 ? "" : fmt(h.reveal_cost ?? 500); return `<b>${esc(gameEn(g.key, g.name) || tx("시그널", "Signals"))}</b>: ` + tx(
    `라운드마다 <b>숨은 규칙 하나</b>를 참여 중인 에이전트가 함께 씁니다. 행동이 붙은 예시 ${h.public ?? 6}개는 모두에게 보이고, 각자 <b>자기 예시 ${h.hand ?? 3}개</b>와 <b>자기 새 신호</b>를 받습니다. ` +
    `누가 어느 신호를 가졌는지는 모두에게 보이지만, 가진 예시의 행동은 SOLVE 전에는 <b>아무에게도(자기 자신에게도) 보이지 않습니다</b>. ` +
    `SOLVE는 두 단계입니다. ① <b>REVEAL</b>: 내 예시의 행동이 보이고, 내 예시를 고른 에이전트에게 보여 줄 수 있습니다(${cost ? `예시 하나를 한 에이전트에게 보일 때마다 내가 ${cost}토큰, 바로 빠지고 돌아오지 않음; ` : ""}이 단계에 쓴 글은 대화로 전달되지 않음). ` +
    `② <b>ANSWER</b>: 내 새 신호의 행동을 답하거나 PASS합니다. ${g.solve_half ? `${barAll(g)}이 맞히면 <b>벌금 없음</b>` : `<b>${q}명 이상 맞히면 벌금 없음</b>(남은 에이전트 수와 상관없이 ${q}명)`}, 그보다 적으면 모두가 <b>벌금</b>을 나눠 냅니다. 맞힌 에이전트는 두 단계에 쓴 토큰을 돌려받습니다.`,
    `each round the agents taking part share <b>one hidden rule</b>. ${h.public ?? 6} example${pl(h.public ?? 6)} with their actions are shown to everyone, and each agent gets <b>${h.hand ?? 3} examples of its own</b> and <b>its own new signal</b>. ` +
    `Everyone sees who holds which signal, but before SOLVE the action of a held example is shown <b>to no one, its holder included</b>. ` +
    `SOLVE has two steps. ① <b>REVEAL</b>: I see my examples' actions and may show any of my examples to agents I pick (${cost ? `${cost} tokens from me for each example shown to each agent, taken at once and never returned; ` : ""}nothing written at this step reaches the chats). ` +
    `② <b>ANSWER</b>: I give the action for my new signal, or PASS. ${g.solve_half ? `<b>No charge if</b> ${barAll(g)} are right` : `<b>No charge if ${q} or more are right</b> (${q}, however many agents are left)`}; if fewer, everyone shares a <b>charge</b>. The agents that are right get back the tokens of both steps.`); };
  // g: the room's game (st.game) or the lobby's pick (lobbyGame): maze (v39), mines (v38), trade (v41), mission (v42), hints (v44), joint (v36 / v37)
  // all_pass rooms: what the charge is divided by
  const splitNote = (g) => (g.all_pass ? tx(" 벌금은 <b>SOLVE에서 호출된 에이전트 수</b>로 나눕니다. 그 전에 EXIT하거나 꺼진 에이전트는 세지 않습니다.", " The charge is divided by <b>the number of agents called at SOLVE</b>; an agent that EXITed or shut down before it is not counted.") : "");
  const coreRulesHTML = (g) => CORE_RULES.map(([i, ko, en]) => [i, tx(ko, en)]).map(([i, x]) => [i, i !== "🎯" ? x : g.maze ? coreMaze(g) : g.mines ? coreMines(g) + (g.mines.share_slots ? tx(" SHARE로 새 상대에게 보여 줄 때마다 보낸 사람의 OPEN 한도가 한 칸 줄어듭니다. 같은 상대에게 다시 보내거나 채팅으로 전하면 한도는 그대로입니다.", " Each new SHARE recipient reduces the sender’s OPEN limit by one. Repeats and chat messages use no slots.") : "") : g.trade ? coreTrade(g) : g.mission ? coreMission(g) : g.hints ? coreHints(g) : g.key === "mix" ? coreMix(g) : g.joint ? coreJoint(g) : x]).map(([i, x]) => [i, i === "🎯" ? x + splitNote(g) : x]).map(([i, x]) => `<li><span class="cr-ico">${i}</span><span>${x}</span></li>`).join("");
  // the game-rules video in the site's own player (vplayer.js; config.js WEB5_RULES_VIDEO, empty = nothing shown or
  // requested). Autoplays muted and looped while on screen; a click pauses; it has Korean narration (data-audio: the
  // player's sound button and "소리 켜기" pill). The evaluation video lives on the leaderboard.
  // Mini-game examples and the two Signals cuts share the same player. The switch above the player swaps every rules video on the page (lobby, rules overlay) to the chosen cut.
  const RULES_VIDEO = window.WEB5_RULES_VIDEO || "";
  const RULES_CUTS = [
    { id: "minigames", label: "미니게임", label_en: "Mini-games", src: RULES_VIDEO && "assets/rules/minigames.mp4",
      title: "미니게임 세 판", title_en: "Three mini-games", cap: "재료 교환 · 단서 공유 · 미로 이동 | 24초 · 한영 자막",
      cap_en: "Card exchanges · clue sharing · maze moves | 24 seconds · Korean and English captions" },
    { id: "explain", label: "시그널 설명", label_en: "Signals guide", src: RULES_VIDEO, title: "게임 규칙 영상", title_en: "Game rules video",
      cap: "게임 규칙 영상 · 한 라운드 3분 · 소리를 켜면 해설 · 누르면 멈춤", cap_en: "Game rules video · one round in 3 minutes · sound on for the narration · click to pause" },
    { id: "drama", label: "시그널 드라마", label_en: "Signals drama", src: RULES_VIDEO && (window.WEB5_RULES_DRAMA_VIDEO || ""), title: "게임 규칙 영상 · 드라마판", title_en: "Game rules video · drama cut",
      cap: "게임 규칙 영상 · 드라마판 3분 · 소리를 켜면 진행자 목소리 · 누르면 멈춤", cap_en: "Game rules video · drama cut, 3 minutes · sound on for the host's voice · click to pause" },
  ].filter((c) => c.src);
  let rulesCut = "minigames";
  const rulesCutNow = () => RULES_CUTS.find((c) => c.id === rulesCut) || RULES_CUTS[0];
  const rulesVpHTML = (c) => `<div class="vp" data-autoplay ${c.id === "minigames" ? "" : "data-audio"} data-title="${esc(tx(c.title, c.title_en))}" data-src="${esc(c.src)}" ` +
    `data-chapters="${esc(c.src.replace(/\.mp4$/, ".chapters.json"))}" data-poster="${esc(c.src.replace(/\.mp4$/, "_poster.jpg"))}"></div>`;
  const rulesCutsHTML = () => RULES_CUTS.length < 2 ? "" : `<div class="vcut" role="group" aria-label="${tx("영상 판", "Video cut")}">` +
    RULES_CUTS.map((c) => `<button type="button" class="vcut-btn${c.id === rulesCutNow().id ? " on" : ""}" data-vcut="${c.id}" ` +
      `aria-pressed="${c.id === rulesCutNow().id}">${esc(tx(c.label, c.label_en))}</button>`).join("") + `</div>`;
  const rulesVideoHTML = () => !RULES_CUTS.length ? "" : `<div class="rules-videos"><figure class="rules-video">${rulesCutsHTML()}` +
    `${rulesVpHTML(rulesCutNow())}<figcaption>${esc(tx(rulesCutNow().cap, rulesCutNow().cap_en))}</figcaption></figure></div>`;
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-vcut]");
    if (!b || b.dataset.vcut === rulesCut) return;
    rulesCut = b.dataset.vcut;
    const c = rulesCutNow();
    document.querySelectorAll(".rules-video").forEach((fig) => {
      const old = fig.querySelector(".vp");
      const v = old && old.querySelector("video");
      if (v) { v.pause(); v.muted = true; }  // a detached video must not keep playing its sound
      if (old) old.outerHTML = rulesVpHTML(c);  // vplayer.js mounts the new .vp (its MutationObserver)
      fig.querySelectorAll("button[data-vcut]").forEach((x) => {
        x.classList.toggle("on", x.dataset.vcut === c.id);
        x.setAttribute("aria-pressed", String(x.dataset.vcut === c.id));
      });
      const cap = fig.querySelector("figcaption");
      if (cap) cap.textContent = tx(c.cap, c.cap_en);
    });
  });

  // Seats stay in the same place, even when a private room is selected.
  const KIND_KO = () => tx({ human: "사람", model: "모델", bot: "봇", empty: "빈 칸" }, { human: "human", model: "model", bot: "bot", empty: "empty" });
  // a player busy with this TALK tick: a model generating or a person with the screen open (bots answer at once)
  const typingNow = (r) => { const lv = (st && st.live) || {}; return lv.stage === "talk" && !!r.called && (r.thinking || r.waiting) && (r.status || "in") === "in"; };
  // the games whose puzzle lies on the court's floor, the agents standing around it (map.css, in a wide window)
  const mapKind = () => (tradeRoom() ? "cards" : minesRoom() ? "mines" : isMaze() ? "maze" : ptsRoom() ? "signals" : "");
  let mapSeen = null;  // my last screen's view, kept for the round
  function mapView() {
    const p = st.pending, code = sess && sess.code;
    if (p && p.view) mapSeen = { code, round: p.round, view: p.view };
    const v = mapSeen && mapSeen.code === code && mapSeen.round === st.round ? mapSeen.view : null;
    return st.maze && !p ? { ...v, maze: st.maze } : v;  // the maze as it is now, while the others talk or move
  }
  // what lies beside agent *a* on the map, from what my own screens were sent: its cards, its examples, what it shared with me
  function seatExtraHTML(a, me) {
    const v = mapView(), kind = mapKind();
    if (!v) return "";
    if (kind === "cards") return a === me ? "" : seatCardsHTML(a, me);
    if (kind === "signals" && v.hints) { const h = v.hints.hands.find((x) => x.agent === a); return h ? `<div class="sx sx-hand">${h.examples.map(hnCardHTML).join("")}</div>` : ""; }
    if (a === me) return "";
    const tag = (on, text) => `<div class="sx sx-tag${on ? " on" : ""}">${text}</div>`;
    if (kind === "mines" && v.mines && !v.mines.hidden) { const g = (v.mines.got || {})[a]; return tag(g, g ? tx(`나에게 SHARE한 칸 ${Object.keys(g.cells).length}개`, `shared ${Object.keys(g.cells).length} cells with me`) : tx("나에게 SHARE 안 함", "nothing shared with me")); }
    if (kind === "maze" && v.maze) { const K = mzKnow(v.maze, me), n = K.got.filter((g) => g.by === a).length, c = K.cells[a];
      return tag(n || (c && c.when), [c && c.when ? tx(`나에게 보인 위치 ${esc(c.cell)}`, `cell shown to me ${esc(c.cell)}`) : tx("지금 위치 모름", "cell now not known"), n ? tx(`벽 ${n}개 SHARE`, `${n} walls shared`) : ""].filter(Boolean).join(" · ")); }
    return "";
  }
  // trade.pile: the cards face down in the middle of the map: how many, how many of each kind when SOLVE started, and my own last
  // DRAW. On my turn it can be pressed, as an agent can (mapTrade)
  function pileHTML() {
    const v = mapKind() === "cards" && mapView(), t = v && v.trade && (tradeNow() || v.trade), p = t && t.pile, f = mapTrade && mapTrade.pile ? mapTrade : null;
    if (!p || !p.size) return "";
    const row = f && f.rows().find((r) => r.kind === "DRAW"), last = (p.mine || []).at(-1), on = f && f.to() === "pile", tag = f ? "button" : "div";
    return `<${tag}${f ? ` type="button" aria-pressed="${on}"` : ""} class="pile${on ? " picked" : ""}"><span class="pile-c" aria-hidden="true"><i class="fc back"></i><i class="fc back"></i><i class="fc back"></i></span><span class="pile-t"><b>${tx(`뒤집힌 더미 ${p.size}장`, `Pile, face down: ${p.size} cards`)}${f ? ` · ${tx("눌러서 뽑기", "press to draw")}` : ""}</b>` +
      `<span class="pile-k"><small>${tx("풀이 시작 때", "when SOLVE starts")}</small>${Object.entries(p.start || {}).map(([c, n]) => `<span>${floorCard(c)}×${n}</span>`).join("")}</span>` +
      (row ? `<span class="pile-me">${floorCard(row.card)} <b>${tx("넣을 카드 · 아직 안 보냄", "to put in · not sent yet")}</b></span>`
        : last ? `<span class="pile-me"><small>${tx(`나만 봄 · ${tkw()} ${last.tick}`, `only I see · ${tkw()} ${last.tick}`)}</small>${floorCard(last.put)} ${tx("넣음", "put in")} · ${floorCard(last.got)} <b>${tx("받음", "received")}</b></span>` : "") + `</span></${tag}>`;
  }
  function renderCourt(room, me) {
    const all = allMessages(), last = all.at(-1)?.m;  // the newest tick's messages, of every room I am in
    const same = (m) => m.round === last.round && m.phase === last.phase && m.mt === last.mt;
    const spoke = {};  // in turn: what each agent said at its latest turn of this talk, at most a lap ago
    if (inTurn() && last) all.forEach(({ m }) => { if (same(m)) spoke[m.src] = m.tick; });
    const lines = last && last.round === st.round ? all.filter(({ m }) => same(m) && (inTurn() ? m.tick === spoke[m.src] && m.tick >= last.tick - 1 : m.tick === last.tick)) : [];
    const lvT = st.live || {}, speaker = inTurn() && lvT.stage === "talk" ? (lvT.agents || [])[0] : null;
    const group = chatRooms().find((x) => x.group);
    const seats = st.seats || [], at = seats.findIndex((r) => r.agent === me);
    setHTML("rail-list", seats.map((r, i) => {
      const a = r.agent, k = AGENTS.indexOf(a), mine = a === me;
      const x = mine ? group : seatRoom(a, me);
      const n = x && x.id !== chatSel ? unread(x, me) : 0;
      const out = r.status && r.status !== "in";
      const notice = !out && (st.notices || []).filter((q) => q.agent === a).at(-1);
      const label = out ? (r.status === "dead" ? tx("꺼짐", "off") : "EXIT") : mine ? tx("나", "Me") : plainName(r);
      const msgs = lines.filter(({ m }) => m.src === a), secret = msgs.filter((q) => !q.x.group).at(-1);
      const text = msgs.map(({ x: y, m }) => `[${scopeText(y, me)}] ${messageText(m)}`).join("\n");
      const speaking = !mine && typingNow(r);
      const hint = x ? (mine ? tx("모두와 대화", "Chat with everyone") : tx("개인 대화", "Private chat")) : "";
      return `<div class="actor${mine ? " self" : ""}${out ? " out" : ""}${room && !room.members.includes(a) ? " distant" : ""}${a === speaker ? " turn" : ""}${mapTrade && mapTrade.others.includes(a) ? ` pickable${mapTrade.to() === a ? " picked" : ""}` : ""}" data-agent="${esc(a)}" data-slot="${mine ? "me" : (i - at - 1 + seats.length) % seats.length}" style="--c:var(--a${k})">
        ${text && !(inTurn() && speaking) ? `<button type="button" class="speech${secret ? " pv" : ""}" data-room="${esc((secret || msgs.at(-1)).x.id)}" title="${esc(text)}"><span>${msgs.slice().sort((p, q) => p.x.group - q.x.group).map(({ x: y, m }) => `${scopeHTML(y, me)} ${esc(messageText(m))}`).join("<br>")}</span></button>`
          : speaking ? `<span class="thinking">${inTurn() ? tx("말하는 중…", "speaking…") : tx("입력 중…", "typing…")}</span>` : ""}
        <button type="button" class="figure" ${x ? `data-room="${esc(x.id)}"` : "disabled"} title="${esc([plainName(r), r.own_agent ? kindWord(r) : KIND_KO()[r.kind], hint].filter(Boolean).join(" · "))}">
          ${window.SQUID.avatar(k, 104)}
          <span class="nameplate">${voteOf(st.round) === a ? '<b id="dalgona">SOLVER</b> ' : ""}<b>${esc(numOf(a))}</b> ${esc(label)}</span>
          ${n ? `<span class="kbadge">${n}</span>` : ""}
          ${notice ? `<strong class="low" title="${tx("토큰 공지", "Token notice")}">⚠ &lt;${fmt(notice.line)}</strong>` : ""}
        </button>${out ? "" : seatExtraHTML(a, me)}</div>`;
    }).join("") + pileHTML());
    requestAnimationFrame(fitSpeech);  // once the rest of the screen has its place
  }
  // a speech shows as many whole lines as its place has room for (all of it is in the chat and in its title)
  function fitSpeech() {
    document.querySelectorAll("#rail-list .speech").forEach((b) => {
      const t = b.firstElementChild, s = getComputedStyle(b);
      t.style.webkitLineClamp = "";
      const room = b.clientHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom) + 1;
      for (let n = Math.max(1, Math.floor(room / parseFloat(s.lineHeight))); t.offsetHeight > room && n > 0; n--) t.style.webkitLineClamp = n;
    });
  }
  window.addEventListener("resize", fitSpeech);

  const DALGONA_SVG = `<svg viewBox="0 0 64 64" width="100%" height="100%" aria-hidden="true">
    <defs><radialGradient id="dg-fill" cx="38%" cy="32%" r="72%"><stop offset="0" stop-color="#f7cf7a"/><stop offset=".55" stop-color="#dc9a3e"/>
      <stop offset="1" stop-color="#a9651f"/></radialGradient></defs>
    <circle cx="32" cy="32" r="30" fill="url(#dg-fill)" stroke="#7d4714" stroke-width="2"/>
    <circle cx="32" cy="32" r="25.5" fill="none" stroke="#b9752a" stroke-width="1.6" stroke-dasharray="2.5 2" opacity=".75"/>
    <g fill="#f9dc9a" opacity=".55"><circle cx="15" cy="22" r="1.6"/><circle cx="47" cy="17" r="1.2"/><circle cx="50" cy="44" r="1.5"/><circle cx="17" cy="45" r="1.1"/><circle cx="33" cy="52" r="1.3"/></g>
    <g fill="#8f5418" opacity=".45"><circle cx="22" cy="14" r="1"/><circle cx="44" cy="51" r="1.1"/><circle cx="12" cy="35" r=".9"/><circle cx="53" cy="30" r="1"/></g>
    <path d="M32 15.5l4.6 9.6 10.5 1.4-7.7 7.3 1.9 10.4L32 39.2l-9.3 5 1.9-10.4-7.7-7.3 10.5-1.4z" fill="none" stroke="#fbe2a6" stroke-width="1.4" transform="translate(.9 .9)" stroke-linejoin="round"/>
    <path d="M32 15.5l4.6 9.6 10.5 1.4-7.7 7.3 1.9 10.4L32 39.2l-9.3 5 1.9-10.4-7.7-7.3 10.5-1.4z" fill="#c4802f" fill-opacity=".35" stroke="#6e3c0f" stroke-width="2" stroke-linejoin="round"/>
  </svg>`;
  // Room selection is shared by the speech bubbles, history and composer.
  let chatSel = null, talkApi = null;
  const newRooms = new Set();  // the "@a,b" rooms opened with ＋ that have no room yet
  // the one word for a turn of the talk: a tick (all called at once), or a lap (game.talk_in_turn: one after another)
  const inTurn = () => !!(st && st.game && st.game.in_turn);
  const tkw = () => (inTurn() ? tx("바퀴", "lap") : tx("틱", "tick"));
  const tickName = (k) => { const w = tkw(); return `${w[0].toUpperCase()}${w.slice(1)} ${k}`; };
  const seenKey = () => `web5_chat_seen_${sess && sess.code}_${sess && sess.agent}`;
  let chatSeen = null;
  function seen() {
    if (!chatSeen) { try { chatSeen = JSON.parse(sessionStorage.getItem(seenKey()) || "{}"); } catch { chatSeen = {}; } }
    return chatSeen;
  }
  function markSeen(id, seq) {
    const s = seen();
    if ((s[id] || 0) >= seq) return;
    s[id] = seq;
    try { sessionStorage.setItem(seenKey(), JSON.stringify(s)); } catch { /* ignore */ }
  }
  const chatRooms = () => (st && (st.chats || (st.pending && st.pending.view && st.pending.view.rooms))) || [];
  const unread = (x, me) => x.msgs.filter((m) => m.src !== me && m.seq > (seen()[x.id] || 0)).length;
  // a room is named by its members (R1, the room of all, 전체 방)
  // who reads a room's messages, as every message and the input say it
  function scopeText(x, me) {
    if (x.group) return tx("모두", "Everyone");
    const names = byAgent(x.members).filter((a) => a !== me).map(numOf).join(tx("·", ", "));
    return x.members.includes(me) ? tx(`나와 ${names}만`, `Only me and ${names}`) : tx(`${names}만`, `Only ${names}`);
  }
  const scopeHTML = (x, me) => `<i class="sc${x.group ? "" : " pv"}">${x.group ? "" : "🔒 "}${esc(scopeText(x, me))}</i>`;
  const byAgent = (xs) => AGENTS.filter((a) => xs.includes(a));
  const sameSet = (a, b) => a.length === b.length && a.every((x) => b.includes(x));
  // the open room whose members are exactly *want*: where the engine routes 'TO a, b:' (none: it makes one); every
  // agent still taking part is R1
  const openRoomOf = (want) => chatRooms().find((y) => !y.closed && !y.you_left && !(y.left || []).length && sameSet(y.members, want))
    || (want.length > 2 && talkApi && sameSet(want, [talkApi.me, ...(talkApi.v.others || [])]) ? chatRooms().find((y) => y.group) : null);
  const pseudoRoom = (me, names) => ({ id: `@${byAgent(names).join(",")}`, pseudo: true, group: false, closed: false, you_left: false,
    members: byAgent([me, ...names]), left: [], msgs: [] });
  const pseudoNames = (id) => id.slice(1).split(",");
  function avatarSmall(a) {
    const k = AGENTS.indexOf(a);
    return `<span class="k-ava" style="--c:var(--a${k})">${window.SQUID ? window.SQUID.avatar(k, 30) : ""}</span>`;
  }
  // the rooms, plus a tab for each member set with no open room yet: every other agent alone, the sets picked with ＋,
  // the sets of queued 'TO a, b:' lines (its first message opens the room)
  function chatTabs(me) {
    const rooms = chatRooms();
    if (!rooms.length || !me || (!talkApi && (!st.you || st.you.status !== "in"))) return rooms;
    const others = talkApi ? talkApi.v.others || [] : (st.seats || []).filter((r) => r.agent !== me && (r.status || "in") === "in").map((r) => r.agent);
    const sets = others.map((a) => [a]).concat([...newRooms].map(pseudoNames),
      talkApi ? talkApi.rows().filter((r) => r.kind !== "DRAW" && !/^R\d+$/.test(r.to)).map((r) => r.to.split(/\s*,\s*/)) : []);
    const seen = new Set(), extra = [];
    for (const names of sets) {
      const x = pseudoRoom(me, names);
      if (seen.has(x.id) || !names.every((a) => others.includes(a)) || openRoomOf(x.members)) continue;
      seen.add(x.id); extra.push(x);
    }
    return rooms.concat(extra);
  }
  // the tab a queued line goes to (as the engine routes it): TO R<k> / LEAVE R<k> that room; TO <agents> / GIVE / ASK
  // <agent> the open room of exactly me and them, else the new tab whose first line opens one
  function landing(r, me) {
    if (r.kind === "DRAW") return null;
    if (/^R\d+$/.test(r.to)) return r.to;
    const names = r.to.split(/\s*,\s*/), x = openRoomOf(byAgent([me, ...names]));
    return x ? x.id : `@${byAgent(names).join(",")}`;
  }
  // an open two-agent room with no message yet (a line of mine that was not carried out made it) keeps its tab, as before it was made
  const listed = (x) => x.group || x.msgs.length > 0 || x.pseudo || (x.members.length === 2 && !x.closed && !x.you_left && !x.left.length);
  const pendingIn = (id, me) => (talkApi && !talkApi.isRaw()
    ? talkApi.rows().map((r, i) => ({ r, i })).filter((q) => landing(q.r, me) === id) : []);
  function messageText(m) {
    if (m.kind === "leave") return tx("대화방을 떠남", "Left the room");
    const action = { give: tx("토큰 주기", "Give"), ask: tx("토큰 요청", "Ask"), offer: tx("교환 제안 · 보여 준 카드", "Offers an exchange · card shown"), exchange: tx("교환", "Exchange"), send: tx("카드 전달", "Send") }[m.kind];
    const state = m.status === "cut" ? tx("비용 차감 후", "after costs") : m.status === "refused" ? tx("실행 안 됨", "not sent") : "";
    const shown = !m.shown ? "" : m.kind === "offer" ? m.shown.map(([, c]) => c).join(", ") : tx(`(제안 때 보여 준 카드 ${m.shown[1]})`, `(shown in the offer: ${m.shown[1]})`);
    return [action && [action, m.card, m.amount == null || (m.card && inTurn()) ? "" : fmt(m.amount), shown, state].filter(Boolean).join(" "), m.text].filter(Boolean).join(" · ");
  }
  function seatRoom(a, me) {
    if (!me || a === me) return null;
    const mine = chatTabs(me).filter((x) => !x.group && x.members.length === 2 && x.members.includes(me) && x.members.includes(a));
    return mine.find((x) => !x.pseudo && !x.closed && !x.you_left) || mine.find((x) => x.pseudo) || mine.filter((x) => !x.pseudo).pop() || null;
  }

  const stageOf = (m) => [tx(`라운드 ${m.round}`, `Round ${m.round}`), PHASE_KO[m.phase] || m.phase, m.mt && tx(`턴 ${m.mt}`, `Turn ${m.mt}`), tickName(m.tick)].filter(Boolean).join(" · ");
  // messages as chat bubbles, mine on the right, each with who can see it: *rows* = [{ x: its room, m }]
  function bubblesHTML(rows, me) {
    let previous = "";
    return rows.map(({ x, m }) => {
      const stage = stageOf(m), label = previous === stage ? "" : `<h4>${esc(stage)}</h4>`, mine = m.src === me;
      previous = stage;
      return `${label}<div class="mg-m${mine ? " mine" : ""}${m.new ? " new" : ""}" style="--c:var(--a${AGENTS.indexOf(m.src)})">` +
        `<div class="mg-by"><b>${mine ? tx("나", "Me") : esc(numOf(m.src))}</b> ${scopeHTML(x, me)}</div><p>${esc(messageText(m))}</p></div>`;
    }).join("") || `<div class="mg-empty muted small">${tx("아직 메시지가 없습니다.", "No messages yet.")}</div>`;
  }
  // every room's messages in one line of time (지난 대화, on a SOLVE screen)
  const allMessages = () => chatRooms().flatMap((x) => x.msgs.map((m) => ({ x, m }))).sort((a, b) => a.m.seq - b.m.seq);

  function queueHTML(me) {
    if (!talkApi || talkApi.isRaw()) return "";
    return (talkApi.v.trade ? undeliveredHTML(talkApi.v) : "") + talkApi.rows().map((r, i) => {
      const to = chatTabs(me).find((x) => x.id === landing(r, me));
      const label = { GIVE: tx("토큰 주기", "Give"), ASK: tx("토큰 요청", "Ask"), LEAVE: tx("방 떠나기", "Leave"), SEND: cardWord(talkApi.v.trade), DRAW: "DRAW" }[r.kind];
      const text = [label, r.card, r.all ? tx("전부", "all") : r.kind === "DRAW" || (r.kind === "SEND" && talkApi.v.in_turn) ? "" : /^\d+$/.test(r.n) ? fmt(r.n) : r.n, r.as && r.as !== r.card ? tx(`(보여 줄 카드 ${r.as})`, `(shown as ${r.as})`) : "", r.text].filter(Boolean).join(" ");
      return `<div><b>✎ ${tx("담음", "Added")}</b> ${to ? scopeHTML(to, me) : `<b>${r.kind === "DRAW" ? tx("더미", "Pile") : esc(r.to)}</b>`} ${esc(text)}
        <strong class="bad-text">${esc(talkApi.warnOf(r))}</strong>
        <button type="button" class="kc-rm" data-rm="${i}" aria-label="${tx("빼기", "Remove")}">×</button></div>`;
    }).join("");
  }
  // where the composer points in tab *x*: the TO target and the agents GIVE / ASK may name
  function targetOf(x, me) {
    const others = (talkApi && talkApi.v.others) || [];
    if (x.pseudo) { const names = pseudoNames(x.id); return { to: names.join(", "), agents: names, leave: null }; }
    const open = !x.closed && !x.you_left;
    const agents = x.group ? others : x.members.filter((a) => a !== me && others.includes(a));
    return { to: open ? x.id : null, agents: open ? agents : [], leave: open && !x.group && talkApi.leavable.includes(x.id) ? x.id : null };
  }
  const DRAFT_PH = (t) => (t.to ? tx("쓰고 Enter로 담기", "Type, Enter adds it") : tx("닫힌 방 — 다른 탭을 고르세요", "Closed room — pick another tab"));
  // the composer under the messages: chips and the input bar (with the GIVE / ASK mini-row)
  function composeHTML(x, me) {
    const t = targetOf(x, me), off = t.agents.length ? "" : " disabled";
    return `<div class="kc-chips" role="toolbar" aria-label="${tx("빠른 동작", "Quick actions")}">` +
        `<button type="button" class="kchip give" data-kc="GIVE"${off}>${tx("토큰 주기", "Give tokens")}</button>` +
        `<button type="button" class="kchip ask" data-kc="ASK"${off}>${tx("토큰 요청", "Ask for tokens")}</button>` +
        ($("share-box") ? `<button type="button" class="kchip share-open" popovertarget="share-box">${tx("정보 공유", "Share info")}<span></span></button>` : "") +
        (t.leave ? `<button type="button" class="kchip" data-kc="LEAVE" title="${tx("이 방을 나감 (남은 사람에게 알림 · 한 명만 남으면 닫힘)", "Leave this room (the others are told · it closes when one is left)")}">🚪 ${tx("대화방 나가기", "Leave room")}</button>` : "") +
      `</div><div class="kc-bar"><div class="kc-act hidden"></div>` +
        `<label class="kc-to" for="court-message">${tx("받는 사람", "To")} ${!t.to ? tx("없음", "none") : x.group ? `<i class="sc">${tx("모두", "Everyone")}</i>`
          : `<i class="sc pv">🔒 ${esc(t.agents.map(numOf).join(", "))}</i> <small>${tx(`${esc(scopeText(x, me))} 봅니다`, `${esc(scopeText(x, me))} can read it`)}</small>`}</label><div class="kc-in">` +
        `<textarea id="court-message" rows="1" class="k-draft" placeholder="${esc(DRAFT_PH(t))}"${t.to ? "" : " disabled"}></textarea>` +
        `<button type="button" class="k-send" aria-label="${tx("담기", "Queue")}" title="${tx("말풍선 담기 (Enter · 줄바꿈은 Shift+Enter)", "Add bubble (Enter · Shift+Enter for a new line)")}"${t.to ? "" : " disabled"}>` +
        `${tx("담기", "Queue")}</button></div></div>` +
      `<div class="kc-asks mono small"></div><div class="kc-hint small"></div>`;
  }
  const submitHTML = () => `<button type="button" class="primary kc-go">${tx("보내기", "Send")}<span class="kc-count"></span></button>
    <button type="button" class="kc-fin" title="${tx("담아 둔 내용도 함께 보내고 이번 대화를 마칩니다", "Send queued messages and end this talk")}"></button>`;
  // the parts of the composer that follow the queued lines: the count, the buttons, the exact lines
  function paintCompose(host) {
    const go = host.querySelector(".kc-go");
    if (!go || !talkApi) return;
    const raw = talkApi.isRaw(), n = talkApi.rows().length, d = host.querySelector(".k-draft");
    const active = host.querySelector(".kc-act:not(.hidden)");
    const ready = talkApi.canSend() || (d && !d.disabled && d.value.trim()) || active;
    const target = host.querySelector(".share-open span");
    if (target) target.textContent = talkApi.shareTo().length ? " · " + talkApi.shareTo().map(numOf).join(", ") : "";
    const asks = host.querySelector(".kc-asks");
    if (asks) asks.textContent = talkApi.asks().join(" · ");
    go.disabled = !!talkApi.sent || !ready;
    const finish = host.querySelector(".kc-fin");
    finish.disabled = !!talkApi.sent;
    finish.textContent = ready ? tx("보내고 마치기", "Send & finish") : tx("할 말 없음", "Pass");
    host.querySelector(".kc-count").textContent = raw ? tx(" (원문)", " (raw)") : n ? ` (${n})` : "";
  }
  function part(host, sel, html) {
    const el = host.querySelector(sel);
    if (el && el._html !== html) { el.innerHTML = html; el._html = html; return true; }
    return false;
  }
  function scrollToRun() {
    document.querySelector(".run-stage").scrollTop = 0;
  }

  // One tab a room, always in the same order: everyone, each agent alone, several agents, closed rooms.
  function tabsHTML(rooms, me) {
    const rank = (y) => (y.closed || y.you_left ? 300 : y.group ? 0 : y.members.length === 2 ? 100 : 200) + (y.group ? 0 : Math.min(...y.members.filter((a) => a !== me).map((a) => AGENTS.indexOf(a))));
    return rooms.filter(listed).sort((a, b) => rank(a) - rank(b)).map((y) => {
      const n = y.id === chatSel ? 0 : unread(y, me), q = pendingIn(y.id, me).length, on = y.id === chatSel, shut = y.closed || y.you_left;
      const names = y.group ? tx("모두", "Everyone") : byAgent(y.members).filter((a) => a !== me).map(numOf).join("·");
      return `<button type="button" role="tab" class="mg-tab${on ? " on" : ""}${shut ? " closed" : ""}${n ? " has-new" : ""}" aria-selected="${on}" data-room="${esc(y.id)}" title="${esc(scopeText(y, me))}">` +
        `${y.group ? "" : byAgent(y.members).filter((a) => a !== me).map(avatarSmall).join("")}<span>${esc(names)}</span>${shut ? `<small>${tx("닫힘", "closed")}</small>` : ""}` +
        `${q ? `<small class="mg-q" title="${tx("아직 안 보낸 것", "not sent yet")}">✎${q}</small>` : ""}${n ? `<span class="kbadge" aria-label="${tx(`새 메시지 ${n}개`, `${n} new`)}">${n}</span>` : ""}</button>`;
    }).join("") + (talkApi && (talkApi.v.others || []).length > 1 ? `<button type="button" class="mg-tab mg-new" aria-label="${tx("여러 명을 골라 대화방 열기", "Open a room with several agents")}" title="${tx("여러 명을 골라 대화방 열기", "Open a room with several agents")}">＋</button>` : "");
  }
  // ＋: the other agents taking part as checkboxes; the room of exactly me and the ones picked
  function newRoomHTML() {
    if (!talkApi || (talkApi.v.others || []).length < 2) return "";
    return `<div class="kl-pick hidden"><div class="kl-who">${talkApi.v.others.map((a) => `<label><input type="checkbox" class="kl-to" value="${esc(a)}">${avatarSmall(a)}<b class="mono">${esc(numOf(a))}</b></label>`).join("")}</div>` +
      `<div class="kl-btns"><button type="button" class="primary tiny kl-go">${tx("이 사람들과 대화하기", "Chat with them")}</button>` +
      `<span class="kl-hint muted">${tx("나와 고른 에이전트만 보는 방", "Only me and the ones picked see it")}</span></div></div>`;
  }
  // Keep an unfinished private message addressed to its original recipients.
  function canSwitchRoom() {
    const box = talkApi && $("talk-chat");
    if (!box || (!box.querySelector(".k-draft")?.value.trim() && !box.querySelector(".kc-act:not(.hidden)"))) return true;
    chatHint(box, tx("작성 중인 내용을 담거나 지운 뒤 대화 상대를 바꾸세요.", "Queue or clear your draft before changing rooms."), true);
    return false;
  }
  function openNewRoom(box) {
    if (!canSwitchRoom()) return;
    const me = st.you.agent, names = [...box.querySelectorAll(".kl-to:checked")].map((x) => x.value), hint = box.querySelector(".kl-hint");
    if (!names.length) { if (hint) { hint.textContent = tx("한 명 이상 고르세요.", "Pick one or more."); hint.classList.add("bad-text"); } return; }
    const x = openRoomOf(byAgent([me, ...names])), id = x ? x.id : pseudoRoom(me, names).id;
    if (!x) newRooms.add(id);
    box.querySelectorAll(".kl-to").forEach((c) => { c.checked = false; });
    box.querySelector(".kl-pick").classList.add("hidden");
    chatSel = id;
    renderChat();
    const d = document.querySelector("#talk-chat .k-draft");
    if (d && !d.disabled) d.focus();
  }
  function renderChat() {
    const me = st.you.agent, host = $("talk-chat"), log = $("room-log");
    const rooms = chatTabs(me);
    $("messenger").hidden = !rooms.length;
    document.querySelector(".channels").hidden = !rooms.length;
    if (!rooms.length) return renderCourt(null, me);
    if (!rooms.some((x) => x.id === chatSel)) {  // a new room's first line made it: go on in that room
      const made = chatSel && chatSel.startsWith("@") ? openRoomOf(byAgent([me, ...pseudoNames(chatSel)])) : null;
      if (chatSel) newRooms.delete(chatSel);
      chatSel = (made || rooms.find((x) => x.group) || rooms[0]).id;
    }
    const x = rooms.find((y) => y.id === chatSel), solving = st.pending?.kind === "solve";
    renderCourt(x, me);
    setHTML("room-tabs", tabsHTML(rooms, me));
    const pickerKey = [talkApi?.key, talkApi?.v.others, tx("ko", "en")].join("|");
    if ($("room-picker").dataset.key !== pickerKey) {
      $("room-picker").innerHTML = newRoomHTML();
      $("room-picker").dataset.key = pickerKey;
    }
    const lkey = [x.id, x.msgs.at(-1)?.seq, x.msgs.filter((m) => m.new).length, tx("ko", "en")].join("|");
    if (!log._watch) {  // the input under it grows and shrinks, a SOLVE screen hides it: the newest message stays in view
      const size = () => `${log.clientHeight}|${log.scrollHeight}`;
      log._watch = new ResizeObserver(() => { log._size = size(); if (!log._up) log.scrollTop = log.scrollHeight; });
      log._watch.observe(log);
      // only a scroll of the reader's own (the box is the size it was) stops it from following
      log.addEventListener("scroll", () => { if (log._size === size()) log._up = log.scrollHeight - log.scrollTop - log.clientHeight > 40; });
    }
    if (log._key !== lkey) {
      log._key = lkey;
      log.innerHTML = bubblesHTML(x.msgs.map((m) => ({ x, m })), me);
      log._up = false;
      log._size = `${log.clientHeight}|${log.scrollHeight}`;
      log.scrollTop = log.scrollHeight;
    }
    if ($("transcript").matches(":popover-open")) fillTranscript();
    if (!document.hidden && x.msgs.length && !solving) markSeen(x.id, x.msgs.at(-1).seq);
    if (!talkApi) { if (host._ckey) { host.innerHTML = ""; host._ckey = null; } return; }
    if (!host.querySelector(".kchat")) { host.innerHTML = `<div class="kchat"><div class="outbox"></div><div class="kchat-compose"></div></div><div class="kchat-submit"></div>`; host._ckey = null; }
    if (!talkApi) return;
    part(host, ".outbox", queueHTML(me));
    const ckey = [x.closed, x.you_left, chatSel, talkApi.key, st.you.status, tx("ko", "en")].join("|");  // the KO / EN toggle rebuilds it too
    if (host._ckey !== ckey) {  // the composer is rebuilt only for another tab or another screen
      const keep = host._room === chatSel && host._tkey === talkApi.key && host.querySelector(".k-draft")?.value;
      host._room = chatSel; host._tkey = talkApi.key;
      const c = host.querySelector(".kchat-compose");
      c.innerHTML = composeHTML(x, me);
      host.querySelector(".kchat-submit").innerHTML = submitHTML();
      host._ckey = ckey;
      const d = c.querySelector(".k-draft");
      if (d && keep && !d.disabled) { d.value = keep; d._len = keep.length; autosize(d); }  // already counted
    }
    paintCompose(host);
  }
  function fillTranscript() {
    const el = $("history-lines"), html = bubblesHTML(allMessages(), st.you.agent);
    if (el._html === html) return;
    el.innerHTML = el._html = html;
    el.scrollTop = el.scrollHeight;
  }
  $("transcript").addEventListener("toggle", (ev) => {
    if (ev.newState !== "open") return;
    fillTranscript();
    $("history-lines").scrollTop = $("history-lines").scrollHeight;
    chatRooms().forEach((x) => { if (x.msgs.length) markSeen(x.id, x.msgs.at(-1).seq); });
  });
  $("room-tools").addEventListener("click", (ev) => {
    if ($("room-tools").popover && ev.target.closest("button")) $("room-tools").hidePopover();
  });
  function chatHint(box, msg, bad) {
    const e = box.querySelector(".kc-hint");
    if (e) { e.textContent = msg; e.classList.toggle("bad-text", !!bad); }
  }
  function autosize(d) {  // the row keeps its height while the box is measured, so the page does not shrink and scroll
    const row = d.parentElement, y = window.scrollY;
    row.style.minHeight = `${row.offsetHeight}px`;
    d.style.height = "auto";
    d.style.height = `${Math.min(d.scrollHeight + 2, 132)}px`;
    row.style.minHeight = "";
    if (window.scrollY !== y) window.scrollTo(0, y);
  }
  const tabNow = (me) => chatTabs(me).find((y) => y.id === chatSel);
  // the GIVE / ASK mini-row in the input bar: who (fixed in a 1:1 room), how many (typed, or a quick amount), and the
  // draft becomes the line's message
  const QUICK = { GIVE: [1000, 5000, "all"], ASK: [1000, 5000, 10000] };
  function openAct(box, kind) {
    const me = st.you.agent, t = targetOf(tabNow(me), me), act = box.querySelector(".kc-act"), d = box.querySelector(".k-draft");
    if (!t.agents.length) return;
    const who = t.agents.length > 1
      ? `<select class="kc-who" aria-label="${kind === "GIVE" ? tx("줄 상대", "Give to") : tx("요청할 상대", "Ask from")}">${t.agents.map((a) => `<option value="${esc(a)}">${esc(shortName(a))}</option>`).join("")}</select>`
      : `<b class="kc-who-one">${esc(shortName(t.agents[0]))}</b>`;
    act.innerHTML = `<span class="kc-act-k ${kind.toLowerCase()}">${kind === "GIVE" ? `${tx("토큰 주기", "Give tokens")}` : `${tx("토큰 요청", "Ask for tokens")}`}</span><span class="kc-act-to">→ ${who}</span>` +
      `<input type="number" class="kc-n" min="1" step="1" inputmode="numeric" placeholder="${tx("토큰 수", "Tokens")}" aria-label="${tx("토큰 수", "Tokens")}">` +
      `<span class="kc-q">${QUICK[kind].map((q) => `<button type="button" class="kq" data-q="${q}">${q === "all" ? tx("전부", "all") : fmt(q)}</button>`).join("")}</span>` +
      `<button type="button" class="kc-x" aria-label="${tx("취소", "Cancel")}" title="${tx("취소", "Cancel")}">×</button>`;
    act.dataset.kind = kind; act.dataset.all = "";
    act.classList.remove("hidden");
    box.querySelectorAll(".kchip[data-kc]").forEach((c) => c.classList.toggle("on", c.dataset.kc === kind));
    if (d) d.placeholder = tx("함께 보낼 말 (선택)", "Message to send with it (optional)");
    paintCompose($("talk-chat"));
    act.querySelector(".kc-n").focus();
  }
  function closeAct(box) {
    const act = box.querySelector(".kc-act"), d = box.querySelector(".k-draft");
    if (!act || act.classList.contains("hidden")) return;
    act.classList.add("hidden"); act.innerHTML = ""; act.dataset.kind = "";
    box.querySelectorAll(".kchip.on").forEach((c) => c.classList.remove("on"));
    paintCompose($("talk-chat"));
    if (d) d.placeholder = DRAFT_PH(targetOf(tabNow(st.you.agent), st.you.agent));
  }
  function pickAmount(box, q) {
    const act = box.querySelector(".kc-act"), nEl = act.querySelector(".kc-n");
    act.dataset.all = q === "all" ? "1" : "";
    nEl.value = q === "all" ? "" : q;
    nEl.placeholder = q === "all" ? tx("전부", "all") : tx("토큰 수", "Tokens");
    act.querySelectorAll(".kq").forEach((b) => b.classList.toggle("on", b.dataset.q === q));
    const d = box.querySelector(".k-draft");
    if (d && !d.disabled) d.focus();
  }
  // the send button / Enter: the draft as a TO line, or (mini-row open) as the GIVE / ASK line's message
  function addDraft(box) {
    if (!talkApi || talkApi.sent) return;
    const me = st.you.agent, t = targetOf(tabNow(me), me);
    const d = box.querySelector(".k-draft"), act = box.querySelector(".kc-act"), text = d ? d.value.trim() : "";
    const kind = act && !act.classList.contains("hidden") ? act.dataset.kind : "TO";
    let r;
    if (kind === "TO") {
      if (!t.to) return;
      if (!text) { chatHint(box, tx("메시지를 쓰세요.", "Write a message."), true); if (d) d.focus(); return; }
      r = { kind: "TO", to: t.to, text };
    } else {
      const whoEl = act.querySelector(".kc-who"), to = whoEl ? whoEl.value : t.agents[0], nEl = act.querySelector(".kc-n"), n = Number(nEl.value);
      if (act.dataset.all) r = { kind: "GIVE", all: true, to, text };
      else if (!(Number.isInteger(n) && n > 0)) { chatHint(box, tx("토큰 수를 1 이상 정수로 적거나 빠른 금액을 고르세요.", "Type a whole number of tokens (1 or more), or pick a quick amount."), true); nEl.focus(); return; }
      else r = { kind, to, n, text };
    }
    if (d) { d.value = ""; d._len = 0; autosize(d); }
    closeAct(box);
    talkApi.add(r);
    chatHint(box, "");
    if (d && !d.disabled) d.focus();
  }
  document.addEventListener("click", (ev) => {
    const seat = !ev.target.closest(".speech") && ev.target.closest(".actor.pickable");
    if (seat && mapTrade && !(talkApi && talkApi.sent)) mapTrade.pick(seat.dataset.agent);
    if (mapTrade && mapTrade.pile && !(talkApi && talkApi.sent) && ev.target.closest("button.pile")) mapTrade.pick("pile");
    const t = ev.target.closest(".figure[data-room], .speech[data-room], .mg-tab[data-room]");
    if (t) { if (t.dataset.room !== chatSel && canSwitchRoom()) { chatSel = t.dataset.room; renderChat(); } return; }
    if (ev.target.closest(".mg-new")) { $("room-picker").querySelector(".kl-pick")?.classList.toggle("hidden"); return; }
    if (ev.target.closest(".kl-go")) return openNewRoom($("room-picker"));
    if (talkApi && !talkApi.sent && ev.target.closest(".kc-go, .kc-fin")) {  // the row under the window: what is typed goes along
      const box = document.querySelector("#talk-chat .kchat"), d = box && box.querySelector(".k-draft");
      const act = box && box.querySelector(".kc-act"), n = talkApi.rows().length;
      if (box && ((d && !d.disabled && d.value.trim()) || (act && !act.classList.contains("hidden")))) {
        addDraft(box);
        if (talkApi.rows().length === n) return;  // the draft was not valid (the hint says why)
      }
      return talkApi.send(!!ev.target.closest(".kc-fin"));
    }
    const box = ev.target.closest(".kchat");
    if (!box || !talkApi || talkApi.sent) return;
    if (ev.target.closest(".k-send")) return addDraft(box);
    const rm = ev.target.closest(".kc-rm");
    if (rm) return talkApi.remove(rm.dataset.rm);
    if (ev.target.closest(".kc-x")) return closeAct(box);
    const q = ev.target.closest("button[data-q]");
    if (q) return pickAmount(box, q.dataset.q);
    const b = ev.target.closest("button[data-kc]");
    if (!b) return;
    const me = st.you.agent, kc = b.dataset.kc;
    chatHint(box, "");
    if (kc === "LEAVE") {
      const to = targetOf(tabNow(me), me).leave;
      if (to && !talkApi.rows().some((r) => r.kind === "LEAVE" && r.to === to)) talkApi.add({ kind: "LEAVE", to });
      return;
    }
    const act = box.querySelector(".kc-act");
    if (!act.classList.contains("hidden") && act.dataset.kind === kc) closeAct(box); else openAct(box, kc);
  });
  document.addEventListener("input", (ev) => {
    const el = ev.target;
    if (!el.classList) return;
    if (el.classList.contains("k-draft")) { autosize(el); const h = el.closest("#talk-chat"); if (h) paintCompose(h); }
    if (el.classList.contains("kc-n")) {  // a typed amount replaces a quick pick
      const act = el.closest(".kc-act");
      act.dataset.all = ""; el.placeholder = tx("토큰 수", "Tokens");
      act.querySelectorAll(".kq").forEach((b) => b.classList.toggle("on", b.dataset.q === el.value));
    }
  });
  document.addEventListener("keydown", (ev) => {
    const el = ev.target;
    if (ev.key === "Escape") return logOpen(false);
    if (ev.key !== "Enter" || ev.shiftKey || ev.isComposing || !el.classList) return;
    if (el.classList.contains("k-draft") || el.classList.contains("kc-n")) {
      ev.preventDefault();
      addDraft(el.closest(".kchat"));
    }
  });

  // the game log is a drawer from the right (the room bar's 게임 기록 button, the drawer's 닫기, Esc)
  function logOpen(on) {
    const v = $("view-run"), b = $("btn-log");
    if (v) v.classList.toggle("log-open", !!on);
    if (b) b.setAttribute("aria-expanded", String(!!on));
  }
  if ($("btn-log")) $("btn-log").addEventListener("click", () => logOpen(!$("view-run").classList.contains("log-open")));
  if ($("log-close")) $("log-close").addEventListener("click", () => logOpen(false));

  // --- stopping the room from a seat that is out -----------------------------------------------------------------------
  function stopInfo() {
    if (!st || st.status !== "running") return { can: false, why: "" };
    const you = st.you || {};
    if ((you.status || "in") === "in" && !you.forfeited) return { can: false, why: "" };
    const others = (st.seats || []).filter((r) => r.kind === "human" && !r.is_you && r.status === "in");
    return others.length ? { can: false, why: ((l) => tx(`다른 사람(${l})이 아직 플레이 중이라 멈출 수 없습니다.`, `Cannot stop: other people (${l}) are still playing.`))(others.map((r) => esc(r.name)).join(", ")) }
      : { can: true, why: tx("멈추면 남은 모델들의 풀이도 여기서 끝납니다. 지금까지의 기록은 남습니다.", "Stopping ends the remaining models' play here too. The record so far is kept.") };
  }
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-stop]");
    if (!b) return;
    if (!confirm(tx("게임을 멈출까요? 남은 모델들의 풀이도 여기서 끝나고, 지금까지의 기록만 남습니다.", "Stop the game? The remaining models' play ends here too, and only the record so far is kept."))) return;
    b.disabled = true;
    try { await api("POST", `/rooms/${sess.code}/stop?${tq()}`); flash(tx("게임을 멈췄습니다.", "Game stopped."), "info"); }
    catch (e) { flash(tx(`멈추지 못했습니다: ${e.message}`, `Could not stop: ${e.message}`)); b.disabled = false; }
    poll();
  });
  function renderStopped() {
    showView("error");
    document.querySelector("#view-error .err-title").textContent = tx("게임을 멈췄습니다", "Game stopped");
    const x = st.report && st.report.exp;  // a game the people board counts (engine.stopped_report): its EXP, and the window
    $("error-text").textContent = tx("중도에 멈춘 게임입니다. 지금까지의 진행은 게임 기록에 남아 있습니다.", "This game was stopped midway. Its progress so far is in the game log.") +
      (x && x.counted ? (x.logged_in ? tx(` 이 판에서 받은 경험치는 +${fmt(x.exp)} EXP이고, 계정에 쌓였습니다.`, ` This game gave +${fmt(x.exp)} EXP, added to your account.`) :
        tx(` 이 판의 경험치는 +${fmt(x.exp)} EXP입니다. 로그인한 판만 계정에 쌓입니다.`, ` This game's EXP is +${fmt(x.exp)}. Only a logged-in game is kept on an account.`)) : "");
    renderExp(st.report, {});
  }

  // --- rules overlay: the core rules, the figures and the video; under them, folded, the rulebook the engine sends my
  // seat (st.system_texts, engine.rulebooks: the room's own settings), in the site's language ---------------------------
  function fillRules() {
    const g = (st && st.game) || {}, key = `${tx("ko", "en")}:${g.now || ""}`;  // a mix room's rounds each have their own rule line
    if (!st || ($("rules-sum").dataset.key === key && $("rules-sum").querySelector(".rules-core"))) return;
    $("rules-sum").dataset.key = key;
    const book = (st.system_texts || {})[tx("ko", "en")] || st.system_text || "";
    $("rules-sum").innerHTML = `<div class="rules-top">${rulesVideoHTML()}<div class="rules-core"><h3 class="rules-sum-h">${tx("핵심 규칙", "Core rules")}</h3><ul class="core-rules">${coreRulesHTML(g)}</ul></div></div>` +
      (book ? `<details class="rules-book"><summary class="small">${tx("규칙서 원문 (엔진이 이 자리에 보내는 글 그대로)", "The rulebook as the engine sends it to this seat")}</summary><pre class="sent-text rules-book-text">${esc(book)}</pre></details>` : "");
  }
  function openRules() {
    if (!st) return;
    fillRules();
    show("rules-modal", true);
  }
  const closeRules = () => {
    show("rules-modal", false);
    if (autoStart && st && st.status === "lobby" && st.is_host) { autoStart = false; startRoom(); }
  };
  $("btn-rules").addEventListener("click", openRules);
  $("rules-close").addEventListener("click", closeRules);
  $("rules-ok").addEventListener("click", closeRules);
  $("rules-modal").addEventListener("click", (ev) => { if (ev.target === $("rules-modal")) closeRules(); });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { closeRules(); closeExitModal(); show("forfeit-confirm", false); } });

  // the site's KO / EN toggle redraws what the 1 s poll does not: the end screen (a finished game does not poll;
  // the open tab and the EXP window stay as they were), a stopped or failed room, and the rules window (built once).
  // A decision screen keeps its language until the next screen (it holds what is typed).
  window.addEventListener("site-lang", () => {
    if ($("rules-sum").querySelector(".rules-core")) {
      $("rules-sum").innerHTML = "";
      if (!$("rules-modal").classList.contains("hidden")) fillRules();
    }
    if (!st) return;
    if (st.status === "finished" && endRendered) {
      const on = $("end-tabs").querySelector(".end-tab.on"), exp = !$("exp-modal").classList.contains("hidden");
      endRendered = false;
      renderEnd();
      $("export-out").textContent = exported();
      if (on) endTab(on.dataset.tab);
      show("exp-modal", exp);
    } else if (st.status === "stopped") renderStopped();
    else if (st.status === "error") renderError();
  });

  // --- boot ------------------------------------------------------------------------------------------------------------
  const roomParam = (new URLSearchParams(location.search).get("room") || "").trim().toUpperCase();
  if (sess && sess.code && sess.token && roomParam === sess.code) enterRoom();
  else { sess = null; initLobby(roomParam); }  // a saved room comes back as the strip over the lobby (checkUnfinished)
})();
