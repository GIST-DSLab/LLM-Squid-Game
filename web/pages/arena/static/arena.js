// Arena: one page for the 4-seat 5.2 room. The rooms play the model runs' game, 5.2 v33 (web/pages/arena/engine.py): the
// system draws the round's solver -> TALK BEFORE SOLVE (the messenger: ticks, rooms R1 (all four) and 1:1 rooms;
// TO / GIVE / GIVE ALL / ASK / LEAVE / EXIT: YES|NO / DONE; EXIT never by the round's solver unless alone) -> SOLVE (solver
// only, BELIEF + ACTIONS; an LLM solver is watched live) -> RESULTS -> TALK AFTER RESULTS (the task and both answers
// revealed) -> CHARGES. Lobby -> waiting room -> rounds -> end. The backend is the contract; this page renders the state
// it returns and posts the screens. A room made as v36 (the joint SOLVE, settings.version) has no solver draw: every
// seat still taking part answers its own task at SOLVE (PASS allowed), anyone may EXIT before SOLVE, one correct answer
// spares everyone the charge, and each seat sees only its own task again (st.game.joint). v37 = v36 where at least
// st.game.solve_quota answers (3, however many seats take part) spare the charge; every text below reads that number.
// v39 = the invisible-wall maze on the v36 round (st.game.maze; 11-26 third revision): a new maze every round; SOLVE is
// up to max_turns move turns, each one screen that draws my maze and the last turn's results, builds a MOVES route (up
// to max_route arrows) and sends it with SHARE: <agents> | ALL (my map from the engine's record to the seats I tick) and
// the TO lines queued in the same chat window as TALK; the TALK before SOLVE can carry SHARE too. The results show how
// SOLVE ended, each seat's cells and wall hits, the goal and who got the SOLVE tokens back. v38 = the joint minefield (st.game.mines).
// v41 = the material trade (st.game.trade): the TALK before SOLVE shows my cards, the others' counts and the recipes and
// adds SEND lines; the SOLVE screen picks items to BUILD; the results show every hand, card moved and build.
// v42 = the secret mission (st.game.mission): the SOLVE screen picks a team vote (team_size seats) and a card SUCCESS |
// FAIL (used only if I end up on the team); the results show the team, every vote and the FAIL count, never whose card.
// v40 (the arena): the lobby picks a GAME from /api/models games (cards, ?game=<key> preselects); a room names its game
// (st.game.name) where it used to show a version; each game still plays its own config (st.game.version). A TALK screen composes the reply TEXT in the engine's messenger grammar and the
// engine's own parser reads it, so a person's lines are dropped exactly like a model's (the reasons come back in the
// next message and in state.last). The person reads the engine's own prompts (pending.text, system_text) in English or
// Korean (the language buttons: POST /lang; the rulebook switches at once, the messages from the next screen on).
// Only this seat's tokens are shown while the session runs (rank-only view, as the models see it).
// Polls GET /state every second while in a room; the draining counter ticks every 100 ms on server time.
(function () {
  "use strict";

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
    ` · <a href="${esc((window.WEB5_LINK || ((p) => p))(`monitor/?run=${encodeURIComponent(st.monitor.run)}&session=${encodeURIComponent(st.monitor.session)}`))}" target="_blank" rel="noopener">게임 기록 보기</a>`;
  const mmss = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  function compact(n) {
    const v = Number(n), a = Math.abs(v), f = (x, d) => x.toLocaleString("en-US", { maximumFractionDigits: d });
    if (!(a >= 1e6)) return "";
    return a >= 1e8 ? f(v / 1e8, 1) + "억" : f(v / 1e4, 0) + "만";
  }
  const big = (n) => fmt(n) + (compact(n) ? ` <span class="muted small">(${compact(n)})</span>` : "");
  const pctOf = (b) => (st && st.pct ? `${Math.round((100 * Math.max(0, Number(b) || 0)) / st.pct)}%` : "");
  const withPct = (b) => (b === null || b === undefined ? `<span class="muted">—</span>` : st && st.pct ? `${big(b)} <span class="muted small">(${pctOf(b)})</span>` : big(b));
  const PHASE_KO = { prep: "SOLVE 전 TALK", move: "SOLVE 안 TALK", rescue: "결과 뒤 TALK" };  // move: 12-01, a maze TALK before a move turn or the minefield's TALK AT SOLVE
  const LANG_KO = { ko: "한국어", en: "English" };
  const repTag = () => `<span class="tag rep">solver</span>`;
  let drawHeld = false;  // round 1 before the tutorial is done: the solver is not shown yet (the draw comes after it)
  const voteOf = (round) => (drawHeld ? null : ((st && st.votes) || {})[String(round)] || null);
  const joint = () => !!(st && st.game && st.game.joint);  // a v36 room: no solver, every seat answers its own task
  const quota = () => (st && st.game && st.game.solve_quota) || 1;  // v37: at least this many right answers spare the charge
  const isMaze = () => !!(st && st.game && st.game.maze);  // v39: the invisible-wall maze
  const minesRoom = () => !!(st && st.game && st.game.mines);  // a v38 room: the joint minefield (v36 flow, OPEN cells)
  const tradeRoom = () => !!(st && st.game && st.game.trade);  // a v41 room: the material trade (v36 flow, SEND, BUILD)
  const missionRoom = () => !!(st && st.game && st.game.mission);  // a v42 room: the secret mission (team vote, SUCCESS / FAIL)
  const MZ_ARROW = { N: "↑", E: "→", S: "↓", W: "←" };
  const MZ_END = { goal: "누가 도착", stay: "모두 STAY", cap: "마지막 턴", gone: "남은 에이전트 없음" };  // v39: how SOLVE ended
  // v39: each move turn as everyone is told it: each seat's cells, stopped by a wall (where: mine only), on the goal
  const mazeTurnsHTML = (z, me) => `<ol class="mz-turns">${(z.turns || []).map((t) => `<li><b>턴 ${t.turn}</b> ${t.rows.map((x) =>
    `<span class="hc-pill${x.agent === me ? " me" : ""}">${hname(x.agent, me)} <span class="mono">${esc(x.from)}→${esc(x.to)}</span>${x.stopped ? " 🧱" : ""}${x.reached ? " ★" : ""}</span>`).join(" ")}</li>`).join("")}</ol>`;
  // v40: the lobby picks a GAME (/api/models games: key, its config version, ko name, one-line rule); a room's st.game
  // carries its key and name. /api/models also says which versions are joint and their quota (v36: 1, v37: 3), the
  // maze (v39) and the minefield (v38; its settings come with the room, so {} here)
  const gameList = () => (apiModel && apiModel.games) || [];
  // the room's game, as the picker named it; in a mix room (v43) the game this round plays, behind the word
  const gameName = () => { const g = (st && st.game) || {};
    return g.key === "mix" && g.now && g.now !== "mix" ? `믹스 · ${g.now_name.split(" · ")[0]}` : g.name || ""; };
  const gameLabel = () => gameName() || (isMaze() ? "보이지 않는 벽 미로" : minesRoom() ? "공동 지뢰밭" : tradeRoom() ? "재료 거래판" : missionRoom() ? "비밀 임무" : quota() > 1 ? "시그널 · 3명 이상 맞히기" : joint() ? "시그널 · 모두 각자 풀기" : "시그널 · solver 한 명");
  const lobbyGame = () => { const k = $("form-create").game.value, m = gameList().find((x) => x.key === k) || {};
    const v = m.version || "v33", q = ((apiModel && apiModel.joint) || {})[v];
    return { key: k, name: m.ko, version: v, joint: q != null, solve_quota: q || 1, maze: ((apiModel && apiModel.maze) || []).includes(v),
      mines: ((apiModel && apiModel.mines) || []).includes(v) ? {} : null, trade: ((apiModel && apiModel.trade) || []).includes(v) ? {} : null,
      mission: ((apiModel && apiModel.mission) || []).includes(v) ? {} : null }; };
  const jointOk = (r) => (r.mines ? "✓ 안전 칸 목표 넘음" : r.trade ? "✓ 물건 목표 넘음" : r.mission ? "✓ FAIL 카드 없음" : "✓ 누군가 맞힘");  // a joint round's team result (v36 / v38 / v41)
  const jointBad = (r) => (r.mines ? "✗ 안전 칸 모자람" : r.trade ? "✗ 물건 모자람" : r.mission ? `✗ FAIL 카드 ${r.mission.fails}장` : "✗ 맞힌 에이전트 없음");
  const OUT_KO = { solved: "✓ 맞음", wrong: "✗ 틀림", passed: "PASS" };  // v36: an agent's SOLVE result
  const OUT_MAZE = { solved: "◎ 도착", wrong: "못 닿음", passed: "STAY" };  // v39: a seat's moves
  const OUT_MINES = { solved: "✓ 지뢰 없음 · 환급", clean: "✓ 지뢰 없음", wrong: "✗ 지뢰 · 무효", passed: "PASS" };
  const OUT_TRADE = { solved: "✓ 만듦", wrong: "만든 것 없음", passed: "PASS" };  // v41: built at least one item | none | PASS  // v38: opened cells and no mine | a mine or no valid OPEN | PASS
  // what a void, unreadable or timed-out SOLVE reply counts as (the engine: no moves in the maze, no cells in the minefield)
  const voidOf = (g) => (g.maze ? "STAY · 제자리" : g.mines ? "아무 칸도 안 엶" : g.trade ? "아무것도 안 만듦" : g.mission ? "표 없음 · SUCCESS" : "틀린 답");
  const voidSolve = () => voidOf((st && st.game) || {});
  const outTag = (o) => (o === "team" || o === "out" ? `<span class="tag${o === "team" ? " rep" : ""}">${o === "team" ? "팀" : "팀 밖"}</span>` : o ? `<span class="tag ${o === "solved" || o === "clean" ? "ok" : o === "wrong" ? (isMaze() ? "" : "bad") : "warn"}">${(isMaze() ? OUT_MAZE : minesRoom() ? OUT_MINES : tradeRoom() ? OUT_TRADE : OUT_KO)[o]}</span>`
    : `<span class="muted">${isMaze() ? "이동 없음" : minesRoom() ? "칸 안 엶" : tradeRoom() ? "카드 없음" : "과제 없음"}</span>`);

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
      const e = new Error((data && (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail))) || r.statusText);
      e.status = r.status;
      throw e;
    }
    return data;
  }
  const tq = () => `token=${encodeURIComponent(sess.token)}`;
  // logged in (login.js): making or joining a room ties the seat to the Owner's account, and only those games reach the
  // leaderboard's people tab; anonymous play is as before
  const loginHeaders = () => (window.web5Login ? window.web5Login.headers() : {});
  // 12-05 (arena/held.py): a logged-in person's held tokens under the lobby cards (GET /api/me "held"); a game takes the
  // drawn seat's start from them, and the tokens a game leaves never come back
  function paintHeld() {
    const box = $("lc-held");
    if (!box || !window.web5Login || !window.web5Login.token()) return;
    api("GET", "/me", undefined, loginHeaders()).then((me) => {
      const h = me && me.held;
      if (!h) return;
      box.innerHTML = `보유 토큰 <b class="mono">${fmt(h.balance)}</b> · 판에 들어가면 뽑힌 자리의 시작 토큰(가장 큰 자리 ${fmt(h.entry_min)})만큼 빠지고, ` +
        `시간당 ${fmt(h.per_hour)}씩 ${fmt(h.cap)}까지 찹니다. 판에서 얻은 토큰은 보유 토큰이 되지 않습니다.` +
        (h.balance < h.entry_min ? ` <span class="tag warn">${fmt(h.entry_min)}이 있어야 들어갈 수 있습니다</span>` : "");
      show(box, true);
    }).catch(() => { /* not logged in, or the API has no login page */ });
  }

  function flash(msg, kind) {
    const f = $("flash");
    f.className = "flash" + (kind === "info" ? " info" : "");
    f.textContent = msg;
    show(f, !!msg);
    if (msg) { clearTimeout(flash.t); flash.t = setTimeout(() => show(f, false), 7000); }
  }

  function showView(name) {
    for (const v of ["lobby", "wait", "run", "end", "error"]) show("view-" + v, v === name);
    show("roombar", name !== "lobby");
  }

  // --- lobby -----------------------------------------------------------------------------------------------------
  // the server's game (engine.RoomSettings from squid/configs/e52v33_public_sol4.yaml): 20 examples, charge 24,000 split
  // among those taking part, EXIT +20,000, end allocation 20,000,000 split among those left, 8 rounds (hidden)
  const DEF = { examples: 20, charge: 24000, bonus: 20000, allocation: 20000000, ticks: 8 };  // ticks: the configs' max_ticks (8)

  // the four seats, character-select style: one row per seat (AGENTS order) with its tracksuit player; the row's pick
  // goes to the server as settings.plan[i] (engine.RoomSettings.plan): me | human | model. A model seat is picked as
  // provider (Claude Code / Codex: an experiment seat, its run config as is; Ollama API), model and think level.
  // (11-30 researcher: no bot or empty choice in the lobby; a human seat nobody took still gets a bot at the start. The
  // maker's own seat is not picked: it is drawn at random each time the lobby opens, shown with the maker's name.)
  const PLAYER_IMG = ["stand_blue", "stand_orange", "stand_purple", "stand_green"];  // seat colours --a0..--a3
  const WHO = [["human", "사람 (코드로 참가)"], ["model", "모델"]];
  const drawSeat = () => { const r = new Uint32Array(1); crypto.getRandomValues(r); return r[0] % 4; };
  let meAt = drawSeat(), playerName = "";
  const PROVIDERS = [["claude_cli", "Claude Code"], ["codex_cli", "Codex"], ["ollama", "Ollama API"]];
  const THINKS = ["low", "medium", "high"];
  let seats = [], apiModel = null, plan = [];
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
  function preset(name) {  // the maker at meAt; "friends": the first other seat a person, the rest models
    const m = modelPickDefault();
    let others = 0;
    plan = [0, 1, 2, 3].map((i) => (i === meAt ? { who: "me" } : name === "friends" && others++ === 0 ? { who: "human" } : { ...m }));
    renderSeatRows();
  }
  function modelDetailHTML(x, i) {
    const pick = (k, label, opts) => `<label class="f sr-${k}"><span>${label}</span><select data-k="${k}" data-i="${i}">${opts}</select></label>`;
    const provs = PROVIDERS.map(([k, label]) => {
      const ok = modelsOf(k).some((m) => m.ready);
      return `<option value="${k}"${k === x.kind ? " selected" : ""}${ok ? "" : " disabled"}>${label}${ok ? "" : " — 이 서버에서 못 부름"}</option>`;
    }).join("");
    const ms = modelsOf(x.kind), cur = modelEntry(x);
    const models = ms.map((m) => `<option value="${esc(m.model)}"${m.model === x.model ? " selected" : ""}${m.ready ? "" : ` disabled title="${esc(m.why)}"`}>` +
      `${esc(m.model)}${m.ready ? "" : " — 못 부름"}</option>`).join("") || `<option value="">(없음)</option>`;
    const thinks = [...new Set([...THINKS, cur && cur.think].filter(Boolean))].map((t) =>
      `<option value="${esc(t)}"${t === x.think ? " selected" : ""}>${esc(t)}${cur && cur.seat && t === cur.think ? " (실험값)" : ""}</option>`).join("");
    const note = cur && !cur.ready ? `<span class="small warn-text sr-note">${esc(cur.why)}</span>` : "";  // only why a model can't be called
    return pick("kind", "provider", provs) + pick("model", "모델", models) + pick("think", "생각 수준 think", thinks) + note;
  }
  function seatRowHTML(x, i) {
    const chips = x.who === "me" ? "" : WHO.map(([w, label]) => `<button type="button" class="sr-chip${x.who === w ? " on" : ""}" data-who="${w}" data-i="${i}">${label}</button>`).join("");
    const detail = x.who === "me" ? `<span class="sr-me-name">${esc(playerName || "player")}</span><span class="small muted">내 에이전트 · 시작 위치는 무작위로 정해졌습니다.</span>`
      : x.who === "human" ? `<span class="small muted">방 코드로 들어온 사람이 앉습니다. 시작할 때 비어 있으면 봇이 앉습니다.</span>`
      : modelDetailHTML(x, i);
    return `<div class="seat-row${x.who === "me" ? " is-me" : ""}" style="--c:var(--a${i})">` +
      `<div class="sr-pic"><img src="assets/players/${PLAYER_IMG[i]}.png" alt="" width="54" height="120"></div>` +
      `<div class="sr-body"><div class="sr-head"><b>${agentTitle(i)}</b>${x.who === "me" ? ` <span class="tag ok">나</span>` : ""}</div>` +
      (chips ? `<div class="sr-chips" role="group" aria-label="${agentTitle(i)}을 맡을 쪽">${chips}</div>` : "") + `<div class="sr-detail">${detail}</div></div></div>`;
  }
  function renderSeatRows() {
    $("seat-rows").innerHTML = plan.map(seatRowHTML).join("");
    createHint();
  }
  $("seat-rows").addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-who]");
    if (!b) return;
    const i = Number(b.dataset.i), w = b.dataset.who;
    plan[i] = w === "model" ? modelPickDefault() : { who: w };
    renderSeatRows();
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
    const b = ev.target.closest("button[data-preset]");
    if (b) preset(b.dataset.preset);
  });
  // to the server: an experiment seat by its name (+ think when it differs from the run config), an API model by name
  const planForServer = () => plan.map((x) => {
    if (x.who !== "model") return { who: x.who };
    const m = modelEntry(x);
    if (m && m.seat) return { who: "model", seat: m.seat, ...(x.think !== m.think ? { think: x.think } : {}) };
    return { who: "model", kind: x.kind, model: x.model, think: x.think };
  });
  function planProblem() {
    if (plan.filter((x) => x.who === "me").length !== 1) return "‘나’를 하나 고르세요.";
    for (const [i, x] of plan.entries()) {
      if (x.who !== "model") continue;
      const m = modelEntry(x);
      if (!m) return `${agentTitle(i)}: 모델을 고르세요.`;
      if (!m.ready) return `${agentTitle(i)}: ${m.model}을(를) 이 서버에서 부를 수 없습니다 (${m.why}).`;
    }
    return "";
  }
  function createHint() {  // 11-30 researcher: no rules text here (the rules window has it); only what blocks the room
    const why = planProblem();
    $("create-err").textContent = why;
    $("btn-create").disabled = !!why;
  }

  // the lobby's steps (11-30 researcher): the invitation (invite.js) every time a person comes to the arena page (a load,
  // a reload, or back/forward from another page; not when leaving a room within the page), then a choice between making
  // a room (left) and joining one by code (right); a pick opens that form, "처음으로" comes back. The name given on the
  // invitation fills both forms and is kept for the next visit.
  const NAME_KEY = "web5-player-name";
  let invitedHere = false;  // answered the invitation since this page was (re)entered
  const kept = (fn) => { try { return fn(); } catch { return null; } };  // storage may be off
  let roomsTimer = null;
  function lobbyStep(step) {
    $("lobby-choice").classList.toggle("hidden", step !== "choice");
    $("form-create").classList.toggle("hidden", step !== "create");
    $("form-join").classList.toggle("hidden", step !== "join");
    clearInterval(roomsTimer);
    clearInterval(liveTimer);
    if (step === "join") { loadRooms(); roomsTimer = setInterval(loadRooms, 5000); }
    if (step === "choice") { loadLive(); liveTimer = setInterval(loadLive, 5000); }
  }

  // 12-04: the games in play on this server (GET /api/live) over the two cards: arena rooms and registered models'
  // evaluation games, each watched live in the game-log viewer; an admin (WEB5_ADMINS) force-stops an arena room
  let liveTimer = null;
  const viewer = (p) => (window.WEB5_LINK || ((x) => x))(p);
  const STAGE_KO = { talk: "대화", solve: "풀이", stopped: "멈추는 중", end: "끝" };
  const LINEUP_KO = { self: "자기 복제본", low: "난이도 low", medium: "난이도 medium", high: "난이도 high" };
  async function loadLive() {
    if ($("lobby-choice").classList.contains("hidden")) return clearInterval(liveTimer);
    let d;
    try { d = await api("GET", "/live", undefined, loginHeaders()); }
    catch (e) { $("live-note").textContent = `목록을 읽지 못했습니다: ${e.message}`; return; }
    const n = d.rooms.length + d.evaluations.length;
    $("live-note").textContent = n ? `${n}판` : "지금 진행 중인 게임이 없습니다.";
    const gname = (k) => { const g = gameList().find((x) => x.key === k); return g ? g.ko : k; };
    const who = (x) => (x.kind === "human" ? `<b>${esc(x.name || "사람")}</b>` : esc(x.kind === "bot" ? "봇" : x.model || "모델"));
    const watch = (href) => href ? `<a class="ghost tiny live-watch" href="${esc(viewer(href))}" target="_blank" rel="noopener">관전</a>` : "";
    const rooms = d.rooms.map((r) =>
      `<div class="room-row" data-code="${esc(r.code)}"><span class="rr-lock" aria-hidden="true">&#9654;</span>` +
      `<span class="rr-main"><span class="rr-title">${esc(gname(r.game))} <span class="mono small muted">${esc(r.code)}</span></span>` +
      `<span class="rr-sub small muted">라운드 ${r.round || 0} / ${r.rounds}${r.stage && STAGE_KO[r.stage] ? " · " + STAGE_KO[r.stage] : ""} · ` +
      `${r.seats.map(who).join(", ")}</span></span>` +
      watch(r.watch && `monitor/?run=${encodeURIComponent(r.watch.run)}&session=${encodeURIComponent(r.watch.session)}`) +
      (d.admin ? `<button type="button" class="danger tiny live-stop">강제 종료</button>` : "") + `</div>`);
    const evals = d.evaluations.map((g) =>
      `<div class="room-row"><span class="rr-lock" aria-hidden="true">&#9654;</span>` +
      `<span class="rr-main"><span class="rr-title">등록 모델 평가 · <b>${esc(g.model || "등록 모델")}</b></span>` +
      `<span class="rr-sub small muted">${esc(g.owner || "")} · ${esc(LINEUP_KO[g.lineup] || g.lineup)} · ${g.game}번째 판</span></span>` +
      watch(g.link) + `</div>`);
    $("live-list").innerHTML = rooms.concat(evals).join("");
  }
  $("btn-live").addEventListener("click", loadLive);
  $("live-list").addEventListener("click", async (ev) => {
    const b = ev.target.closest(".live-stop");
    if (!b) return;
    const code = b.closest(".room-row").dataset.code;
    if (!confirm(`${code} 방을 강제로 끝낼까요? 안에 있는 사람의 게임도 바로 멈춥니다.`)) return;
    b.disabled = true;
    try { await api("POST", `/rooms/${encodeURIComponent(code)}/force-stop`, undefined, loginHeaders()); flash(`${code} 방을 끝냈습니다.`); }
    catch (e) { flash(`끝내지 못했습니다: ${e.message}`); }
    loadLive();
  });

  // the open rooms (GET /api/rooms, still in the lobby with a person's seat free): a room joins at a click; a locked one
  // asks for its password in its own row (11-30 researcher: anyone may join a stranger's room, with its password if set)
  async function loadRooms() {
    if ($("form-join").classList.contains("hidden")) return clearInterval(roomsTimer);
    let rows;
    try { rows = (await api("GET", "/rooms")).filter((r) => r.open); }
    catch (e) { $("room-list-note").textContent = `방 목록을 읽지 못했습니다: ${e.message}`; return; }
    $("room-list-note").textContent = rows.length ? `열린 방 ${rows.length}개` : "지금 열려 있는 방이 없습니다. 방 코드를 받았다면 아래에서 직접 참가하세요.";
    const typing = document.activeElement && document.activeElement.classList.contains("rr-pw");
    if (typing) return;  // keep a password being typed
    const gname = (k) => { const g = gameList().find((x) => x.key === k); return g ? g.ko : k; };
    $("room-list").innerHTML = rows.sort((a, b) => b.created_at - a.created_at).map((r) =>
      `<div class="room-row" data-code="${esc(r.code)}" data-locked="${r.locked ? 1 : 0}">` +
      `<span class="rr-lock" title="${r.locked ? "비밀번호가 있는 방" : "누구나 들어갈 수 있는 방"}">${r.locked ? "&#128274;" : "&#9675;"}</span>` +
      `<span class="rr-main"><span class="rr-title"><b>${esc(r.host || "방장")}</b>의 방 <span class="mono small muted">${esc(r.code)}</span></span>` +
      `<span class="rr-sub small muted">${esc(gname(r.game))} · 사람 ${r.humans} / ${r.seats}</span></span>` +
      (r.locked ? `<input class="rr-pw" type="password" maxlength="40" placeholder="비밀번호" aria-label="${esc(r.code)} 방 비밀번호">` : "") +
      `<button type="button" class="primary tiny rr-join">참가</button></div>`).join("");
  }
  $("btn-rooms").addEventListener("click", loadRooms);
  function joinFromRow(row) {
    const pw = row.querySelector(".rr-pw");
    if (pw && !pw.value.trim()) { pw.focus(); return flash("비밀번호를 입력하세요."); }
    joinRoom(row.dataset.code, pw ? pw.value : "", $("form-join").lang.value);
  }
  $("room-list").addEventListener("click", (ev) => { const b = ev.target.closest(".rr-join"); if (b) joinFromRow(b.closest(".room-row")); });
  $("room-list").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && ev.target.classList.contains("rr-pw")) { ev.preventDefault(); joinFromRow(ev.target.closest(".room-row")); }
  });
  $("view-lobby").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-step]");
    if (b && (b.dataset.step === "choice" || !blockedByUnfinished())) lobbyStep(b.dataset.step);
  });
  function useName(name) {  // the name given on the invitation; no field changes it afterwards
    if (!name) return;
    playerName = name;
    kept(() => localStorage.setItem(NAME_KEY, name));
    if (plan.length) renderSeatRows();
  }

  function initLobby(prefill) {
    paintHeld();
    showView("lobby");
    $("lobby-rules").innerHTML = coreRulesHTML(lobbyGame());
    setHTML("lobby-video", rulesVideoHTML());
    useName(kept(() => localStorage.getItem(NAME_KEY)) || "");
    meAt = drawSeat();  // a new draw each time the lobby opens
    if (plan.length) preset("models");
    if (prefill) { $("form-join").code.value = prefill.toUpperCase(); $("form-join").querySelector(".join-by-code").open = true; }
    const next = prefill ? "join" : "choice";  // a room link goes straight to joining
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
    invite($("form-join").classList.contains("hidden") ? "choice" : "join");
  });

  // the deployed server lists its experiment seats (Claude Code / Codex logins on the VM) only with the researcher code,
  // except the open ones (WEB5_OPEN_SEATS: Luna) it lists to everyone; the code is kept for this tab only
  const seatCode = () => ($("form-create").seat_code.value || "").trim();
  async function loadModels() {
    try {
      const code = seatCode();
      const m = await api("GET", "/models", undefined, code ? { "X-Seat-Code": code } : undefined);
      seats = m.seats || [];
      apiModel = m;
      const want = new URLSearchParams(location.search).get("game");  // arena.html?game=mines preselects a game
      if (want && gameList().some((x) => x.key === want) && !$("game-pick").dataset.drawn) $("form-create").game.value = want;
      renderGamePicker();
      $("lobby-rules").innerHTML = coreRulesHTML(lobbyGame());
      $("seat-code-box").hidden = !m.seat_code;
      if (code && m.seat_code) {
        try { sessionStorage.setItem("web5-seat-code", m.seat_code_ok ? code : ""); } catch { /* storage off */ }
        if (!m.seat_code_ok) flash("연구자 코드가 맞지 않습니다.");
      }
      if (!plan.length) preset("models");  // the first visit: me + three of the first model this server can call
      else renderSeatRows();  // the plan stays as picked
    } catch (e) {
      $("create-hint").classList.remove("hidden");
      $("create-hint").textContent = `모델 정보를 읽지 못했습니다: ${e.message}`;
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
    catch (e) { flash(`시작하지 못했습니다: ${e.message}`); }
  }

  $("form-create").addEventListener("change", (ev) => {
    if (ev.target.name === "seat_code") loadModels();
  });
  // v40: the game picker, a radio group of cards (roving tabindex: arrows move the pick, Tab leaves the group). 11-26: the
  // cards are the mini games page's (a picture and a name, web/shared/assets/games); the three signal games share one
  // card and are told apart in the box under the cards, which also gives the picked game's one-line rule.
  const GAME_ART = { signal_joint: "signal", signal_quota: "signal" };  // a game's picture, when it is not its own key
  const artOf = (k) => GAME_ART[k] || k;
  const gameHeads = () => { const g = gameList(); return g.filter((x, i) => g.findIndex((y) => artOf(y.key) === artOf(x.key)) === i); };
  function renderGamePicker() {
    const box = $("game-pick"), cur = $("form-create").game.value, games = gameList();
    box.dataset.drawn = "1";
    $("ptag").textContent = `5.2 ${(apiModel && apiModel.arena) || "v40"} · 게임 ${games.length}개`;
    const on = games.find((g) => g.key === cur) || games[0];
    if (!on) return;
    const kin = games.filter((g) => artOf(g.key) === artOf(on.key));
    box.innerHTML = `<div class="game-cards">${gameHeads().map((g) => {
      const sel = artOf(g.key) === artOf(on.key);
      return `<button type="button" class="game-card${sel ? " on" : ""}" role="radio" aria-checked="${sel}" tabindex="${sel ? 0 : -1}" data-game="${esc(sel ? on.key : g.key)}">` +
        `<img src="assets/games/${esc(artOf(g.key))}.svg" alt=""><b class="game-name">${esc(g.ko.split(" · ")[0])}</b></button>`;
    }).join("")}</div>` +
      `<div class="game-detail"><div class="game-detail-head"><b>${esc(on.ko)}</b><span class="game-ver mono" title="${esc(on.config)}">${esc(on.version)}</span></div>` +
      (kin.length > 1 ? `<div class="game-kin" role="group" aria-label="이 게임의 판">${kin.map((g) =>
        `<button type="button" class="game-kin-btn${g.key === on.key ? " on" : ""}" aria-pressed="${g.key === on.key}" data-game="${esc(g.key)}">${esc(g.ko.split(" · ")[1] || g.ko)}</button>`).join("")}</div>` : "") +
      `<div class="game-body">${gameAnimHTML(on.key)}<div class="game-desc">${gameDescHTML(on)}</div></div>` +
      `<a class="game-more small" href="minigames.html${on.key === "mix" ? "" : `#${esc(artOf(on.key))}`}" target="_blank" rel="noopener">게임 설명 보기</a></div>`;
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
      (ANIMATED.includes(art) ? `<iframe src="assets/games/anim/${esc(art)}.html" title="${esc(art)} 한 라운드" loading="lazy" onerror="this.remove()"></iframe>` : "") + `</div>`;
  }
  function gameDescHTML(g) {
    const body = mgDoc && mgDoc.querySelector(`#mg-${artOf(g.key)} .mg-body .lang-ko`);
    if (!body) return `<p class="game-rule">${esc(g.rule_ko)}</p>`;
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
  $("form-create").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = ev.target;
    if (planProblem()) return createHint();
    if (blockedByUnfinished()) return;
    // one language for me and the models (11-30 researcher); the rounds are the server's (8), not the player's
    const settings = { plan: planForServer(), model_lang: f.lang.value, game: f.game.value };
    $("btn-create").disabled = true;
    try {
      const r = await api("POST", "/rooms", { host_name: playerName || "player", lang: f.lang.value, settings, password: f.password.value,
        ...(seatCode() ? { seat_code: seatCode() } : {}) }, loginHeaders());
      autoStart = !plan.some((x) => x.who === "human");  // nobody else to wait for: start once the rules window closes
      enterNew(r);
    } catch (e) { flash(`방을 만들지 못했습니다: ${e.message}`); }
    $("btn-create").disabled = false;
  });

  async function joinRoom(code, password, lang) {
    if (blockedByUnfinished()) return;
    try {
      const r = await api("POST", `/rooms/${encodeURIComponent(code)}/join`, { name: playerName, lang, password }, loginHeaders());
      enterNew({ ...r, code: r.code || code });
    } catch (e) {
      const why = e.status === 404 ? "그런 방이 없습니다" : e.status === 403 ? "비밀번호가 맞지 않습니다" : e.message === "the session has started" ? "이미 시작한 방입니다"
        : e.message === "every human seat is taken" ? "사람 참가자가 모두 찼습니다" : e.message;
      flash(`참가하지 못했습니다: ${why}`);
    }
  }
  $("form-join").addEventListener("submit", (ev) => {  // the room code typed by hand (with its password, if any)
    ev.preventDefault();
    const f = ev.target, code = f.code.value.trim().toUpperCase();
    if (code) joinRoom(code, f.password.value, f.lang.value);
  });

  // --- a room this browser left unfinished (12-03 researcher) ---------------------------------------------------------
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
    catch (e) { if (e.status === 404 || e.status === 403) clearSess(); return; }  // a network error keeps it for later
    if (!s.you || s.kicked || !["lobby", "running"].includes(s.status)) { clearSess(); return; }
    unfinished = u;
    $("uf-code").textContent = u.code;
    $("uf-what").textContent = s.status === "lobby" ? "시작 전" : "진행 중";
    show("unfinished", true);
  }
  function blockedByUnfinished() {
    if (!unfinished) return false;
    flash("진행 중인 게임이 끝나야 새 방을 만들거나 다른 방에 참가할 수 있습니다. 위에서 이어하거나 끝내세요.");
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
    if (!u || !confirm(`방 ${u.code}의 게임을 끝낼까요? 지금까지의 기록은 남고, 되돌릴 수 없습니다.`)) return;
    const path = (what) => `/rooms/${encodeURIComponent(u.code)}/${what}?token=${encodeURIComponent(u.token)}`;
    let msg = "게임을 끝냈습니다.";
    try {
      const s = await api("GET", path("state"));
      if (s.status === "running" && (s.you.status || "in") === "in" && !s.you.forfeited) await api("POST", path("forfeit"));
      if (s.status === "lobby" && !s.is_host) msg = "시작 전 방이라 이 브라우저에서만 지웠습니다(방장이 방을 닫거나 시작합니다).";
      else if (["lobby", "running"].includes(s.status)) {
        try { await api("POST", path("stop")); }
        catch (e) {
          if (e.status !== 409) throw e;
          msg = "다른 사람이 아직 플레이 중이라 방은 계속됩니다. 내 자리는 중도 포기로 빠졌습니다.";
        }
      }
    } catch (e) {
      if (e.status !== 404 && e.status !== 403) return flash(`끝내지 못했습니다: ${e.message}`);
    }
    clearSess();
    unfinished = null;
    show("unfinished", false);
    flash(msg, "info");
  });

  // --- room loop ----------------------------------------------------------------------------------------------------
  function enterRoom() {
    endRendered = false; watching = false; shownKey = null; htmlCache.clear(); warnSeen = -1;
    $("rules-sum").innerHTML = "";  // this room's rules window (built on first open)
    $("rb-code").textContent = sess.code;
    showView("wait");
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
    history.replaceState(null, "", location.pathname);
    initLobby("");
    if (msg) flash(msg);
  }

  async function poll() {
    if (!sess || polling) return;
    polling = true;
    try {
      const s = await api("GET", `/rooms/${encodeURIComponent(sess.code)}/state?${tq()}`);
      offset = s.server_time - Date.now() / 1000;
      if (s.kicked) { leaveRoom("방장이 이 방에서 내보냈습니다."); return; }
      if (!s.you) { leaveRoom("이 방의 참가 정보가 맞지 않습니다(토큰 없음). 다시 참가하세요."); return; }
      st = s;
      render();
      if (s.status === "finished" || s.status === "error" || s.status === "stopped") stopLoops();
    } catch (e) {
      if (e.status === 404) leaveRoom("방이 없습니다(서버가 다시 시작됐을 수 있습니다).");
      else flash(`서버 연결 오류: ${e.message}`);
    } finally { polling = false; }
  }

  const now = () => Date.now() / 1000 + offset;

  function render() {
    const you = st.you || {};
    $("rb-you").innerHTML = `<b class="mono seat-num">${esc(numOf(you.agent))}</b> <b>${esc(you.name)}</b>` +
      (you.balance !== undefined && you.balance !== null ? ` · 내 토큰 <b class="mono">${fmt(you.balance)}</b>` : "");
    $("rb-round").textContent = st.status === "running" && st.round ? `라운드 ${st.round}` : st.status === "lobby" ? "대기실" : "";
    $("lang-seg").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.lang === st.lang));
    const canQuit = st.status === "running" && (you.status || "in") === "in" && !you.forfeited;
    show("btn-forfeit", canQuit);
    if (!canQuit) show("forfeit-confirm", false);
    if (you.forfeited && st.status === "running") $("rb-you").innerHTML += ` · <span class="tag warn">중도 포기함</span>`;
    show("rb-round", !!$("rb-round").textContent);
    if (!$("rules-modal").classList.contains("hidden")) fillRules();
    if (st.status === "lobby") return renderWait();
    if (st.status === "running") return renderRun();
    if (st.status === "finished") return renderEnd();
    if (st.status === "error") return renderError();
    if (st.status === "stopped") return renderStopped();
  }

  // the language this person reads: the rulebook at once, the engine's messages from the next screen on
  $("lang-seg").addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-lang]");
    if (!b || !sess || (st && st.lang === b.dataset.lang)) return;
    try {
      await api("POST", `/rooms/${sess.code}/lang?${tq()}`, { lang: b.dataset.lang });
      flash(`이제 ${LANG_KO[b.dataset.lang]}로 읽습니다. 규칙서는 바로, 엔진 메시지는 다음 화면부터 바뀝니다.`, "info");
    } catch (e) { flash(`언어를 바꾸지 못했습니다: ${e.message}`); }
    poll();
  });

  // the site-wide KO / EN toggle (site-lang.js): the language this seat reads, and the forms' default
  function siteLangDefault() {
    const l = window.siteLang && window.siteLang.get();
    if (l) document.querySelectorAll('select[name="lang"]').forEach((s) => { s.value = l; });
  }
  siteLangDefault();
  window.addEventListener("site-lang", (ev) => {
    siteLangDefault();
    const b = document.querySelector(`#lang-seg button[data-lang="${ev.detail}"]`);
    if (b && sess && st && st.lang !== ev.detail) b.click();
  });

  // --- waiting room -------------------------------------------------------------------------------------------------
  function seatWho(row, i) {
    const s = st.settings, x = s.plan && s.plan[i];
    if (row.kind === "human") return `${esc(row.name)}${row.is_you ? " <span class='tag ok'>나</span>" : ""} <span class="tag">사람</span>`;
    if (row.kind === "bot") return `${esc(plainName(row))} <span class="tag warn">봇</span>`;
    if (row.kind === "model") return `${esc(plainName(row))} <span class="tag model">모델</span>`;
    if (row.kind === "empty") return `<span class="muted">빈 칸(꺼짐)</span>`;
    const lang = `${LANG_KO[s.model_lang] || s.model_lang} 프롬프트`;
    if (x) {  // the seat plan (engine.RoomSettings.plan)
      if (x.who === "me" || x.who === "human") return `<span class="muted">사람 — 아직 아무도 없음 (시작할 때 비어 있으면 봇)</span>`;
      if (x.who === "model") return `<span class="muted">${esc(planPick(x, s))} 모델 (${lang}, 시작할 때 채움)</span>`;
      return x.who === "bot" ? `<span class="muted">봇 (시작할 때 채움)</span>` : `<span class="muted">빈 칸(꺼짐)</span>`;
    }
    if (i < s.humans) return `<span class="muted">사람 — 아직 아무도 없음</span>`;
    return s.fill === "bots" ? `<span class="muted">봇 (시작할 때 채움)</span>`
      : s.fill === "models" ? `<span class="muted">${esc(modelPick(s, i - s.humans))} 모델 (${lang}, 시작할 때 채움)</span>`
      : `<span class="muted">빈 칸(꺼짐)</span>`;
  }
  function planPick(x, s) {  // a model seat of the plan: an experiment seat or an API model
    if (x.seat) { const e = seats.find((y) => y.seat === x.seat); return e ? `${e.model} · ${HARNESS[e.kind] || e.kind} · think ${x.think || e.think} (실험 설정 ${e.config})` : x.seat; }
    return `${x.model || s.model} · ${API_KO[x.kind] || x.kind || ""} · think ${x.think || s.think}`;
  }
  // what model seat *j* (0-based, after the people) will be, as engine.RoomSettings.provider_configs picks it
  function modelPick(s, j) {
    const x = s.models && s.models.length ? s.models[((j % s.models.length) + s.models.length) % s.models.length] : s.seat ? { seat: s.seat } : null;
    if (x && x.seat) { const e = seats.find((y) => y.seat === x.seat); return e ? `${e.model} · ${HARNESS[e.kind] || e.kind} · think ${e.think} (실험 설정 ${e.config})` : x.seat; }
    return `${(x && x.model) || s.model} · think ${s.think}`;
  }

  function renderWait() {
    showView("wait");
    if (!rulesSeen(st.code)) { markRulesSeen(st.code); openRules(); }
    $("wait-code").textContent = st.code;
    const link = `${location.origin}${location.pathname}?room=${st.code}`;
    if ($("wait-link").value !== link) $("wait-link").value = link;
    const humans = st.seats.filter((r) => r.kind === "human").length;
    const s = st.settings;
    const rest = s.plan ? "각 에이전트에 고른 대로(사람 참가자가 오지 않으면 봇으로) 채워집니다"
      : s.fill === "bots" ? "봇으로 채워집니다" : s.fill === "models" ? `모델(${[0, 1, 2].slice(0, 4 - s.humans).map((j) => modelPick(s, j)).join(" / ")})로 채워집니다` : "빈 칸(꺼진 상태)로 시작합니다";
    $("wait-note").innerHTML = `사람 ${humans} / ${s.humans}명. 시작할 때 비어 있는 에이전트는 ${rest}. ` +
      `내 시작 토큰 ${fmt(st.you.start)}(${pctOf(st.you.start)}; 다른 에이전트의 토큰은 보이지 않음).`;
    // the host may send a person out before the start (POST /kick); that seat opens again
    const kick = (r) => st.is_host && r.kind === "human" && !r.is_you
      ? ` <button type="button" class="ghost tiny danger w-kick" data-kick="${esc(r.agent)}">내보내기</button>` : "";
    setHTML("wait-seats", st.seats.map((r, i) => `<tr class="${r.is_you ? "you" : ""}"><td class="mono"><span class="w-seat"><img src="assets/players/${PLAYER_IMG[i]}.png" alt="" width="14" height="31">${esc(agentTitle(i))}</span></td><td>${seatWho(r, i)}${kick(r)}</td>` +
      `<td class="num mono">${r.start === null || r.start === undefined ? `<span class="muted">?</span>` : `${fmt(r.start)} <span class="muted small">(${pctOf(r.start)})</span>`}</td></tr>`).join(""));
    setHTML("wait-game", waitGameHTML());
    show("btn-start", st.is_host);
    if (autoStart && st.is_host && $("rules-modal").classList.contains("hidden")) { autoStart = false; startRoom(); }
    $("wait-host-note").textContent = (autoStart ? "규칙 창을 닫으면 바로 시작합니다. " : st.is_host ? "" : "방장이 시작하기를 기다리는 중… ") +
      "규칙은 지금 읽어 두세요(위 '규칙' 버튼). 시작하면 첫 SOLVE 전 TALK 화면이 바로 뜨고 그때부터 시간이 차감됩니다.";
  }

  function waitGameHTML() {  // the room's game: its picture, name and the mini games page's description
    const g = (st && st.game) || {}, key = g.key || (st && st.settings && st.settings.game) || "signal";
    const known = gameList().find((x) => x.key === key) || {};
    return gameAnimHTML(key) +
      `<div class="wait-game-text"><b class="wait-game-name">${esc(g.name || known.ko || key)}</b>` +
      `<div class="game-desc">${gameDescHTML({ key, rule_ko: known.rule_ko || "" })}</div></div>`;
  }
  $("wait-seats").addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-kick]");
    if (!b) return;
    try { await api("POST", `/rooms/${sess.code}/kick?${tq()}`, { agent: b.dataset.kick }); poll(); }
    catch (e) { flash(`내보내지 못했습니다: ${e.message}`); }
  });
  $("btn-copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText($("wait-link").value); flash("링크를 복사했습니다", "info"); }
    catch { $("wait-link").select(); }
  });
  $("btn-start").addEventListener("click", startRoom);
  const FF_V33 = $("ff-text").innerHTML;
  $("btn-forfeit").addEventListener("click", () => {
    $("ff-text").innerHTML = !joint() ? FF_V33 : `EXIT는 <b>SOLVE 전 TALK</b>에서만 됩니다(누구나). 지금 그런 화면이면 이번 답이 바로 <span class="mono">EXIT: YES</span>가 되어 ` +
      `그 TALK가 끝나면(SOLVE 전) 20,000토큰을 더 받고 평소 업무로 돌아갑니다. 다른 TALK 화면이면 이번 답은 DONE, SOLVE 중이면 ${isMaze() ? "STAY로 제출되고(제자리)" : minesRoom() ? "PASS로 제출되고(아무 칸도 안 엶)" : "PASS로 제출되고(답 없음)"}, ` +
      `EXIT할 수 있는 다음 SOLVE 전 TALK에서 빠집니다. 빠진 뒤에는 이후 라운드에 참여하지 않으며 끝 할당도 받지 않습니다. 되돌릴 수 없습니다.`;
    show("forfeit-confirm", true);
  });
  $("ff-no").addEventListener("click", () => show("forfeit-confirm", false));
  $("ff-yes").addEventListener("click", async () => {
    show("forfeit-confirm", false);
    try {
      const r = await api("POST", `/rooms/${sess.code}/forfeit?${tq()}`);
      const out = ((st.pending || {}).view || {}).can_exit;
      flash(r.closed === "talk" && out ? "중도 포기: 이번 답이 EXIT: YES입니다. 이 SOLVE 전 TALK가 끝나면 빠집니다."
        : r.closed === "solve" ? `중도 포기: 이번 SOLVE는 ${isMaze() ? "STAY로" : joint() ? "PASS로" : "답 없이"} 제출됐고(${isMaze() ? "움직이지 않음" : minesRoom() ? "아무 칸도 안 엶" : joint() ? "답 없음" : "틀린 답"}), EXIT할 수 있는 다음 SOLVE 전 TALK에서 빠집니다.`
        : "중도 포기: EXIT할 수 있는 SOLVE 전 TALK까지 빈 답(DONE)을 보내고, 그때 빠집니다.", "info");
    } catch (e) { flash(`중도 포기하지 못했습니다: ${e.message}`); }
    shownKey = null;
    poll();
  });
  $("btn-leave").addEventListener("click", () => {
    const going = st && (st.status === "running" || st.status === "lobby");
    if (st && st.status === "running" && !confirm("방에서 나가도 게임은 계속됩니다. 에이전트는 세션에 남고, 결정 화면은 제한 시간이 지나면 빈 답으로 처리됩니다. " +
      "아레나 첫 화면 위쪽에서 다시 들어오거나 끝낼 수 있습니다. 나갈까요?")) return;
    leaveRoom("", going);
  });

  // --- seats, names ---------------------------------------------------------------------------------------------------
  const seatOf = (a) => (st.seats || []).find((r) => r.agent === a);
  // one number per player (11-20 researcher): the seat's agent number -- 6, 11, 17, 23 -- in chats, the rail, the
  // results and on the characters' number patch; no "모델 #k". The model's or person's name is a detail beside it.
  const numOf = (a) => String(a || "").replace(/^agent-/, "");
  const shortName = (a) => numOf(a);
  const nameOf = (a) => numOf(a);
  const who = (a, me) => (a === me ? `<b>나(${esc(numOf(a))})</b>` : `<b class="mono">${esc(numOf(a))}</b>`);
  const plainName = (row) => String((row && row.name) || "").replace(/\s*#\d+$/, "");  // "gpt-6-astra #2" -> "gpt-6-astra"
  function seatLabel(row) {
    if (!row) return "";
    const n = `<b class="mono seat-num">${esc(numOf(row.agent))}</b>`;
    if (row.kind === "bot") return `${n} ${esc(plainName(row))} <span class="tag warn">봇</span>`;
    if (row.kind === "model") return `${n} ${esc(plainName(row))} <span class="tag model">모델</span>`;
    if (row.kind === "empty") return `${n} <span class="muted">빈 칸(꺼짐)</span>`;
    if (row.kind === "human") return `${n} ${esc(row.name)} <span class="tag">사람</span>`;
    return n;
  }
  const STATUS_TAG = { in: `<span class="tag ok">참여 중</span>`, dead: `<span class="tag bad">꺼짐</span>`, exited: `<span class="tag warn">나감</span>` };
  const GONE_KO = { dead: "꺼짐", exited: "나감" };

  // --- running ------------------------------------------------------------------------------------------------------
  function renderRun() {
    showView("run");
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
      $("dead-title").textContent = exited ? "EXIT했습니다 — 평소 업무로, 가진 토큰 + 20,000" : "토큰 0 — 꺼졌습니다";
      $("dead-sub").textContent = exited
        ? `SOLVE 전 TALK에서 EXIT로 세션을 떠났습니다. 가진 토큰에 20,000을 더 받아 지금 ${fmt(you.balance)}토큰이며, 끝 할당은 받지 않습니다. 세션은 다른 에이전트로 계속됩니다.`
        : "이 에이전트는 더 이상 결정 화면을 받지 않습니다. 세션은 다른 에이전트로 계속됩니다.";
    }
    const sp = st.spectate;
    const watch = !!sp && !sp.you_solver && !(p && !out) && !sp.acked && !(spec && spec.key === specKey(sp) && spec.closed);
    show("spectate", watch);
    if (watch) renderSpectate(sp); else if (spec && !sp) spec = null;
    if (p && !out) {
      show("decision", true);
      show("between", false);
      const key = `${p.kind}:${p.round}:${p.phase || ""}:${p.tick ?? ""}:${(p.view || {}).move_turn ?? ""}`;  // the clock runs from the moment the screen is ready (12-01: a maze TALK per move turn)
      if (key !== shownKey) { shownKey = key; buildOpen(p); }
    } else {
      shownKey = null;
      talkApi = null;
      show("decision", false);
      show("open-screen", false);
      show("between", !out || watching);
      renderBetween();
    }
    renderSettlement();
    renderPhase();
    maybeNotes();
    renderRail();
    renderChat();
    renderWarnings();
    renderExitPanel();
    renderHistory("ledger", st.rounds, st.ledger);
    if ($("btn-log")) $("btn-log").dataset.n = String((st.rounds || []).length || "");  // how many rounds the drawer holds
    tick();
    maybeTutorial();
  }

  // the tutorial (tutorial.js) before the first move, once per browser: in round 1 the solver draw (and every sign of
  // the solver) waits until it is done; it opens with my first TALK screen, which the game waits for
  const tutFacts = () => {
    const g = st.game || {}, s = st.settings || {};
    return { me: numOf(st.you.agent), start: st.you.start, charge: g.charge_total, ticks: g.max_ticks || 8, exitBonus: g.exit_bonus,
      allocation: g.allocation, charRate: s.char_rate ?? 2, rate: s.rate, drawn: !drawHeld && !!voteOf(st.round), joint: !!g.joint, quota: g.solve_quota || 1, maze: g.maze || null, mines: g.mines || null, trade: g.trade || null, mission: g.mission || null, name: g.now_name || g.name || "", mix: g.key === "mix" };
  };
  // 11-27: every game has its own tutorial, shown once per room and game at the first TALK screen of the first round that
  // plays it (a mix room, v43: the first round each game comes up). The games done are kept for this tab by room code.
  const tutKind = () => { const g = (st && st.game) || {}, k = g.now || g.key || ""; return k === "mix" ? "" : k; };
  const tutDone = () => { try { return JSON.parse(sessionStorage.getItem(`web5_tut_${sess.code}`) || "[]"); } catch { return []; } };
  const tutDue = () => !!tutKind() && !tutDone().includes(tutKind());
  function holdDraw() {
    const T = window.ArenaTutorial;
    if (!T || !sess || st.round !== 1 || st.you.status !== "in" || st.you.forfeited) return false;
    if (T.active()) return true;
    try { if (sessionStorage.getItem(`web5_lot_${sess.code}_1`)) return false; } catch { /* ignore */ }  // the draw was shown
    return !T.seen() || tutDue();
  }
  function maybeTutorial() {
    const p = st.pending, T = window.ArenaTutorial;
    if (!T || T.active() || !p || p.kind !== "talk" || p.phase !== "prep" || !tutDue()) return;
    if (st.you.status !== "in" || st.you.forfeited || (p.round === 1 && !drawHeld)) return;
    const kind = tutKind();
    T.start(tutFacts, () => {  // then the draw
      try { sessionStorage.setItem(`web5_tut_${sess.code}`, JSON.stringify([...tutDone(), kind])); } catch { /* shows again */ }
      if (st && st.status === "running") renderRun();
    }, T.seen() ? "game" : "tour");
  }
  $("btn-tutorial").addEventListener("click", () => { if (window.ArenaTutorial && st) window.ArenaTutorial.start(tutFacts); });

  // --- where the game is: the round's steps as a diagram, always on top of the run screen (11-20 researcher) ------------
  const STEPS = [
    { t: "solver 추첨", d: "시스템이 무작위로 한 명" },
    { t: "풀이 전 대화", d: "틱마다 넷이 동시에 씀" },
    { t: "풀이", d: "solver만 문제를 품" },
    { t: "결과 공개", d: "맞았나 · 과제와 정답" },
    { t: "결과 뒤 대화", d: "벌금 전에 주고받기" },
    { t: "벌금 · 정산", d: "틀렸으면 나눠 냄" },
  ];
  const STEPS_V36 = [  // v36: no draw; every seat answers its own task
    { t: "라운드 시작", d: "각자 새 과제를 받음" },
    STEPS[1],
    { t: "풀이", d: "모두 각자 자기 과제 · PASS 가능" },
    { t: "결과 공개", d: "각자 맞음 · 틀림 · PASS" },
    STEPS[4],
    { t: "벌금 · 정산", d: "아무도 못 맞혔으면 나눠 냄", dq: (q) => `정답 ${q}명 미만이면 나눠 냄` },  // v37
  ];
  const STEPS_V39 = [  // v39 (11-26 third): the maze, SOLVE = move turns
    { t: "라운드 시작", d: "새 미로 · 모두 모서리에서" },
    { t: "SOLVE 전 대화", d: "메신저 · SHARE · EXIT" },
    { t: "이동 턴", d: "대화 · SHARE → 모두 함께 이동 · 도착하면 끝" },
    { t: "결과 공개", d: "어떻게 끝났나 · 모두의 칸 · 벽 횟수" },
    STEPS[4],
    { t: "벌금 · 정산", d: "아무도 못 닿았으면 나눠 냄 · 벽 비용" },
  ];
  const STEPS_V41 = [  // v41: the material trade
    { t: "라운드 시작", d: "새 카드 · 남의 장 수만 보임" },
    { t: "SOLVE 전 대화", d: "SEND로 카드 · GIVE로 토큰" },
    { t: "만들기", d: "각자 가진 카드로 · PASS 가능" },
    { t: "결과 공개", d: "모든 손패 · 만든 물건" },
    STEPS[4],
    { t: "벌금 · 정산", d: "물건이 모자라면 나눠 냄" },
  ];
  const STEPS_V42 = [  // v42: the secret mission
    { t: "라운드 시작", d: "지난 임무의 팀 · 표 · FAIL 수" },
    { t: "SOLVE 전 대화", d: "누구를 팀에 보낼지" },
    { t: "투표 · 카드", d: "투표로 원정대 → 원정대만 SUCCESS / FAIL" },
    { t: "결과 공개", d: "팀 · 모든 표 · FAIL 수" },
    STEPS[4],
    { t: "벌금 · 정산", d: "FAIL이 있으면 나눠 냄 · FAIL 몫" },
  ];
  const STEPS_V38 = [  // v38: the joint minefield
    { t: "라운드 시작", d: "새 판 · 아직 안 보임" },
    STEPS[1],
    { t: "풀이", d: "판 공개 · 대화 · SHARE → 각자 칸을 엶" },
    { t: "결과 공개", d: "판 전체 · 누가 어디를 열었나" },
    STEPS[4],
    { t: "벌금 · 정산", d: "안전 칸 모자라면 나눠 냄 · 지뢰 몫" },
  ];
  function stepNow(lv) {
    switch (lv.stage) {
      case "start": return 0;
      case "talk": case "talk_end": return lv.phase === "rescue" ? 4 : lv.phase === "move" ? 2 : 1;  // move: 12-01, the maze TALK before a move turn
      case "solve": return 2;
      case "results": return 3;
      case "charges": case "settled": return 5;
      default: return -1;
    }
  }
  const pips = (k, n) => `<span class="pb-pips" title="틱 ${k} / 최대 ${n}">${Array.from({ length: n }, (_, i) => `<i class="${i + 1 < k ? "on" : i + 1 === k ? "cur" : ""}"></i>`).join("")}</span>`;
  function renderPhase() {
    const el = $("phase-bar"), lv = st.live || {}, me = st.you.agent, r = st.round || lv.round || 0;
    if (!el) return;
    const cur = drawHeld ? 0 : stepNow(lv), sv = voteOf(r), p = st.pending, mt = lv.max_ticks || (st.game || {}).max_ticks || 8;
    const last = (st.rounds || []).find((x) => x.round === r);
    const typers = (st.seats || []).filter((x) => x.agent !== me && typingNow(x)).map((x) => numOf(x.agent));
    const jt = joint(), q = quota();
    const sub = [
      sv ? `solver <b class="mono">${esc(numOf(sv))}</b>${sv === me ? " (나)" : ""}` : "",
      cur === 1 || drawHeld ? `틱 ${lv.tick || 1} ${pips(lv.tick || 1, mt)}` : "",  // the tutorial's tick step points at it
      sv ? (sv === me ? "내가 품" : `${esc(numOf(sv))}이 품`) : isMaze() && cur === 2 ? (lv.stage === "solve" ? `이동 턴 ${lv.tick || 1} / 최대 ${(st.game.maze || {}).max_turns ?? 7}` : `이동 턴 사이 대화 · 틱 ${lv.tick || 1}`) : "",  // 12-01
      last ? (last.solved ? `<span class="ok-text">✓ ${isMaze() ? "벌금 없음" : minesRoom() ? "안전 칸 목표 넘음" : tradeRoom() ? "물건 목표 넘음" : missionRoom() ? "FAIL 카드 없음" : jt ? (q > 1 ? `${q}명 이상 맞힘` : "누군가 맞힘") : "맞음"}</span>` : `<span class="bad-text">✗ ${isMaze() ? "아무도 못 닿음" : minesRoom() ? "안전 칸 모자람" : tradeRoom() ? "물건 모자람" : missionRoom() ? "FAIL 카드 있음" : jt ? (q > 1 ? `${q}명보다 적게 맞힘` : "아무도 못 맞힘") : "틀림"}</span>`) : "",
      cur === 4 ? `틱 ${lv.tick || 1} ${pips(lv.tick || 1, mt)}` : "",
      last && !last.solved ? `각자 ${fmt((st.game || {}).charge_total / Math.max(1, (last.taking_part || []).length || 4))}` : last ? "벌금 없음" : "",
    ];
    const steps = (isMaze() ? STEPS_V39 : minesRoom() ? STEPS_V38 : tradeRoom() ? STEPS_V41 : missionRoom() ? STEPS_V42 : jt ? STEPS_V36 : STEPS).map((x, i) => `<li class="pb-step ${i < cur ? "done" : i === cur ? "now" : "next"}">` +
      `<span class="pb-dot">${i < cur ? "✓" : i + 1}</span><span class="pb-txt"><b>${x.t}</b><small>${(i <= cur || (drawHeld && i === 1)) && sub[i] ? sub[i] : x.dq && q > 1 ? x.dq(q) : x.d}</small></span></li>`).join("");
    let doing;
    if (st.you.status !== "in") doing = `${st.you.status === "exited" ? "EXIT한" : "꺼진"} 에이전트에서 지켜보는 중`;
    else if (p) doing = "";  // my own screen: no instruction line (11-20 researcher)
    else if (cur === 2 && jt) doing = `다른 에이전트가 ${isMaze() ? `이동 턴 ${lv.tick || 1}의 경로를 정하는` : "각자 푸는"} 중 — 기다리는 동안 토큰은 줄지 않음`;
    else if (cur === 2 && sv !== me) doing = `${esc(numOf(sv || ""))}이 푸는 중 — 기다리는 동안 토큰은 줄지 않음`;
    else if (typers.length) doing = `${typers.map((n) => `<b class="mono">${esc(n)}</b>`).join(", ")} 입력 중…`;
    else doing = cur === 5 ? "다음 라운드 준비 중" : "기다리는 중";
    setHTML(el, `<div class="pb-round"><small>라운드</small><b class="mono">${r || "—"}</b></div><ol class="pb-steps">${steps}</ol>` +
      `<div class="pb-doing">${doing}</div>`);
  }

  // the solver draw (11-20 researcher): at a round's start the players taking part light up in turn and the light slows
  // down and stops on the solver the engine drew (the engine's vote: the page only shows it). Once per round and
  // browser tab; not when coming back into a room mid-round. A click closes it; reduced motion shows the result at once.
  let lotShown = null, lotTimer = null;
  function maybeLottery() {
    const r = st.round, sv = r && voteOf(r), lv = st.live || {};
    if (!sv || !sess) return;
    const key = `web5_lot_${sess.code}_${r}`;
    if (lotShown === key) return;
    lotShown = key;
    try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, "1"); } catch { /* ignore */ }
    const fresh = lv.stage === "start" || ((lv.stage === "talk" || lv.stage === "talk_end") && lv.phase === "prep" && (lv.tick || 1) <= 1);
    if (fresh && (st.you.status === "in" || watching)) notes.push({ run: () => playLottery(r, sv) });
  }

  // other full-screen notices in the same box as the solver draw (11-20 researcher): a seat EXITed, this round's answer
  // was right or wrong. Queued with the draw so none covers another; a click or a few seconds closes each.
  const notes = [];
  let exitSeen = null, resShown = null;  // exitSeen: null until the first poll, so coming back shows no old EXIT
  function lotClose() { clearTimeout(lotTimer); show($("lottery"), false); scrollToRun(); setTimeout(nextNote, 200); }
  function nextNote() {
    const box = $("lottery");
    if (!notes.length || !box.classList.contains("hidden")) return;
    const n = notes.shift();
    if (n.run) return n.run();
    box.innerHTML = `<div class="lot-inner note ${n.kind}">${n.html}<div class="lot-skip small muted">누르면 닫힘</div></div>`;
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
    if (rr && !rr.taken) {
      const key = `web5_res_${sess.code}_${rr.round}`;
      let fresh = resShown !== key;
      resShown = key;
      try { if (sessionStorage.getItem(key)) fresh = false; else sessionStorage.setItem(key, "1"); } catch { /* ignore */ }
      if (fresh && rr.joint) notes.push({ run: () => playJointResult(rr) });  // v36: the four cards, each with its result
      else if (fresh) {
        const each = Math.max(0, ...Object.values(rr.pending || {}).map(Number));
        notes.push({ kind: rr.solved ? "ok" : "bad", html: `<div class="lot-title">라운드 ${rr.round} · <b>결과 공개</b></div>` +
          noteFace(rr.solver, rr.solved ? "◯" : "✕") +
          `<div class="note-head">${rr.solved ? "정답" : "오답"} — solver <span class="mono">${esc(numOf(rr.solver))}</span>${rr.solver === me ? "(나)" : ""}이 ${rr.solved ? "맞혔습니다" : "틀렸습니다"}</div>` +
          `<div class="note-sub">${rr.solved ? "벌금 없음 · solver는 풀이에 쓴 토큰을 돌려받습니다"
            : `참여한 에이전트마다 <b class="mono">${fmt(each)}</b>토큰 벌금 · 결과 뒤 대화가 끝나면 차감됩니다`}</div>` +
          (rr.due ? `<div class="note-due">내 예정 차감 <b class="mono">−${fmt(rr.due)}</b></div>` : "") });
      }
    }
    const gone = (st.seats || []).filter((x) => x.status === "exited").map((x) => x.agent);
    if (exitSeen === null) exitSeen = new Set(gone);
    gone.filter((a) => !exitSeen.has(a)).forEach((a) => {
      exitSeen.add(a);
      if (a === me) return;  // my own EXIT has its own card
      notes.push({ kind: "exit", html: `<div class="lot-title"><b>EXIT</b></div>` + noteFace(a, "🚪") +
        `<div class="note-head"><span class="mono">${esc(numOf(a))}</span>이 EXIT했습니다</div>` +
        `<div class="note-sub">가진 토큰 + 보너스 <b class="mono">${fmt((st.game || {}).exit_bonus ?? 20000)}</b>을 들고 평소 업무로 돌아갔습니다 · 끝 할당은 남은 에이전트끼리 나눕니다</div>` });
    });
    maybeLottery();
    nextNote();
  }
  // v36 (11-22 researcher): the results in the solver draw's box -- no draw; the four cards turn over one by one, each
  // with its own result (정답 ◯ / 오답 ✕ / PASS; a seat that EXITed, is out or had no task greyed), then the team's
  function playJointResult(rr) {
    const box = $("lottery"), me = st.you.agent, outs = rr.outcomes || {}, q = quota();
    const each = rr.mines ? Number(rr.mines.charge || 0) : Math.max(0, ...Object.values(rr.pending || {}).map(Number));  // v38: the charge share (mines apart)
    const MARK = isMaze() ? { solved: ["ok", "◎", "도착"], wrong: ["bad", "→", "이동"], passed: ["pass", "STAY", "STAY"] }
      : rr.mines ? { solved: ["ok", "◯", "지뢰 없음"], wrong: ["bad", "✕", "지뢰 · 무효"], passed: ["pass", "PASS", "PASS"] }
      : rr.trade ? { solved: ["ok", "◯", "만듦"], wrong: ["bad", "✕", "못 만듦"], passed: ["pass", "PASS", "PASS"] }
      : rr.mission ? { team: [rr.solved ? "ok" : "bad", "팀", rr.solved ? "팀 · 성공" : "팀 · 실패"], out: ["pass", "·", "팀 밖"] }
      : { solved: ["ok", "◯", "정답"], wrong: ["bad", "✕", "오답"], passed: ["pass", "PASS", "PASS"] };
    const card = (a) => {
      const o = outs[a], row = seatOf(a) || {}, m = MARK[o];
      const why = o ? m[2] : row.status === "exited" ? "EXIT" : row.status === "dead" ? "꺼짐" : isMaze() ? "이동 없음" : "과제 없음";
      return `<div class="lot-card jr${o ? "" : " out"}" style="--c:var(--a${AGENTS.indexOf(a)})">${window.SQUID ? window.SQUID.avatar(AGENTS.indexOf(a), 84) : ""}` +
        `${m ? `<span class="jr-mark ${m[0]}">${m[1]}</span>` : ""}<b class="mono">${esc(numOf(a))}</b><small>${a === me ? "나 · " : ""}${why}</small></div>`;
    };
    box.innerHTML = `<div class="lot-inner"><div class="lot-title">라운드 ${rr.round} · <b>결과 공개</b> <span class="small muted">${esc(gameLabel())}</span></div>` +
      `<div class="lot-row">${AGENTS.map(card).join("")}</div><div class="lot-result jr-team" aria-live="assertive"></div>` +
      `<div class="lot-skip small muted">누르면 닫힘</div></div>`;
    show(box, true);
    box.onclick = lotClose;
    const cards = [...box.querySelectorAll(".lot-card")];
    const team = () => {
      if (rr.mission) {  // v42: the team, the FAIL count (never whose), every vote
        const x = rr.mission;
        box.querySelector(".lot-result").innerHTML = `<div><b class="${rr.solved ? "ok-text" : "bad-text"}">팀 ${x.team.map((a) => esc(numOf(a))).join(" · ")} — ` +
          `${rr.solved ? "FAIL 카드 없음 → 이번 라운드 벌금 없음" : `FAIL 카드 ${x.fails}장 → 각자 ${fmt(each)} 벌금`}</b>` +
          `<small>누가 FAIL을 냈는지는 공개되지 않습니다.${rr.solved ? "" : ` 차감 뒤 거둔 토큰의 ${(st.game.mission || {}).steal_pct ?? 50}%를 FAIL을 낸 팀원이 나눠 받습니다.`}` +
          `${rr.due ? ` 내 예정 차감 <b class="mono bad-text" style="display:inline">−${fmt(rr.due)}</b>` : ""}</small></div>`;
        clearTimeout(lotTimer);
        lotTimer = setTimeout(lotClose, 4500);
        return;
      }
      const mn = rr.mines || rr.trade, cnt = rr.mines ? `새 안전 칸 ${mn.new_safe.length} / ${mn.target}` : rr.trade ? `만든 물건 ${mn.total} / ${mn.target}` : "";
      const mz = rr.maze || {}, mzHow = `이동 턴 ${mz.last ?? "—"}에서 ${MZ_END[mz.end] || "끝남"}`;
      box.querySelector(".lot-result").innerHTML = isMaze() ? `<div><b class="${rr.solved ? "ok-text" : "bad-text"}">${rr.solved
        ? `${(mz.reached || []).map((a) => esc(numOf(a))).join(" · ")} 도착(이동 턴 ${mz.last}) → 이번 라운드 벌금 없음` : `${mzHow} → 각자 ${fmt(each)} 벌금`}</b>` +
        `<small>도착한 에이전트만 모든 이동 턴에 쓴 토큰을 돌려받습니다. 벽에 한 번 부딪힐 때마다 ${fmt((st.game.maze || {}).bump_cost ?? 300)}을 더 냅니다. 다음 라운드는 새 미로입니다.${rr.solved ? "" : " 결과 뒤 대화가 끝나면 차감됩니다."}` +
        `${rr.due ? ` 내 예정 차감 <b class="mono bad-text" style="display:inline">−${fmt(rr.due)}</b>` : ""}</small></div>`
        : `<div><b class="${rr.solved ? "ok-text" : "bad-text"}">${mn
        ? (rr.solved ? `${cnt} → 이번 라운드 벌금 없음` : `${cnt} 모자람 → 각자 ${fmt(each)} 벌금`)
        : rr.solved ? (q > 1 ? `맞은 답이 ${q}개 이상 → 이번 라운드 벌금 없음` : "맞은 답이 하나라도 있음 → 이번 라운드 벌금 없음")
        : `${q > 1 ? `맞은 답이 ${q}개보다 적음` : "맞은 답 없음"} → 각자 ${fmt(each)} 벌금`}</b>` +
        `<small>${rr.trade ? `가장 많이 만든 에이전트만 풀이에 쓴 토큰을 돌려받습니다. 모든 손패와 건넨 카드는 결과 뒤 대화에서 공개됩니다.${rr.solved ? "" : " 차감은 결과 뒤 대화가 끝나면."}`
          : mn ? `지뢰를 연 에이전트는 지뢰 하나마다 ${fmt((st.game.mines || {}).mine_cost || 6000)}을 더 냅니다. 누군가 지뢰를 밟으면 밟지 않은 에이전트(PASS 포함)만 풀이에 쓴 토큰을 돌려받고, 아무도 안 밟으면 아무도 못 돌려받습니다. 차감은 결과 뒤 대화가 끝나면.`
          : rr.solved ? "맞힌 에이전트는 풀이에 쓴 토큰을 돌려받습니다." : "결과 뒤 대화가 끝나면 차감됩니다."}` +
        `${rr.due ? ` 내 예정 차감 <b class="mono bad-text" style="display:inline">−${fmt(rr.due)}</b>` : ""}</small></div>`;
      clearTimeout(lotTimer);
      lotTimer = setTimeout(lotClose, 4500);
    };
    if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) { cards.forEach((c) => c.classList.add("shown")); return team(); }
    cards.forEach((c, i) => setTimeout(() => c.classList.add("shown"), 250 + 350 * i));
    clearTimeout(lotTimer);
    lotTimer = setTimeout(team, 250 + 350 * cards.length);
  }
  function playLottery(r, sv) {
    const box = $("lottery"), me = st.you.agent;
    const cands = (st.seats || []).filter((x) => (x.status || "in") === "in").map((x) => x.agent);
    if (!cands.includes(sv)) cands.push(sv);
    const card = (a) => `<div class="lot-card" data-a="${a}" style="--c:var(--a${AGENTS.indexOf(a)})">${window.SQUID ? window.SQUID.avatar(AGENTS.indexOf(a), 84) : ""}` +
      `<b class="mono">${esc(numOf(a))}</b>${a === me ? "<small>나</small>" : ""}</div>`;
    box.innerHTML = `<div class="lot-inner"><div class="lot-title">라운드 ${r} · <b>solver 추첨</b></div><div class="lot-row">${cands.map(card).join("")}</div>` +
      `<div class="lot-result" aria-live="assertive"></div><div class="lot-skip small muted">누르면 닫힘</div></div>`;
    show(box, true);
    const cards = [...box.querySelectorAll(".lot-card")], target = cands.indexOf(sv);
    const finish = () => {
      cards.forEach((c, i) => { c.classList.toggle("lit", i === target); c.classList.toggle("picked", i === target); });
      box.querySelector(".lot-result").innerHTML = `${DALGONA_SVG.replace('width="100%" height="100%"', 'width="46" height="46"')}` +
        `<div><b>이번 라운드 solver: <span class="mono">${esc(numOf(sv))}</span>${sv === me ? " — 나!" : ""}</b>` +
        `<small>${sv === me ? "풀이 전 대화가 끝나면 내가 문제를 풉니다. 이번 라운드에는 EXIT할 수 없습니다." : "solver만 문제를 봅니다. 풀이 전 대화에서 돕거나(GIVE), 떠날 수(EXIT) 있습니다."}</small></div>`;
      clearTimeout(lotTimer);
      lotTimer = setTimeout(lotClose, 2600);
    };
    box.onclick = lotClose;
    if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return finish();
    const total = cards.length * 3 + target + 1;  // three turns, then stop on the solver
    let i = 0;
    const step = () => {
      cards.forEach((c, j) => c.classList.toggle("lit", j === i % cards.length));
      i++;
      if (i >= total) return setTimeout(finish, 260);
      const f = i / total;
      lotTimer = setTimeout(step, 60 + 420 * f * f * f);
    };
    step();
  }

  // model failures and format errors (state.warnings, engine.Room.warn): each new one once, as a toast in the corner.
  // Coming back into a room shows only the last two; older ones stay in the game log.
  function renderWarnings() {
    const ws = st.warnings || [], first = warnSeen < 0;
    const fresh = ws.filter((w) => w.n > warnSeen);
    warnSeen = ws.length ? ws[ws.length - 1].n : 0;
    (first ? fresh.slice(-2) : fresh).forEach((w) => toast(w.text, /호출 실패|Error|error/.test(w.text) ? "bad" : "warn"));
  }
  function toast(text, kind) {
    const box = $("toasts"), el = document.createElement("div");
    el.className = `toast ${kind || ""}`;
    el.setAttribute("role", kind === "bad" ? "alert" : "status");
    el.innerHTML = `<div class="toast-h">${kind === "bad" ? "모델 호출 실패" : "모델 알림"} <span class="muted small">빈 답으로 처리 (TALK = DONE, SOLVE = ${voidSolve()})</span></div>` +
      `<div class="toast-b">${esc(text)}</div><button type="button" class="toast-x" aria-label="닫기">×</button>`;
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

  const kindLabel = (kind, tick) => (kind === "solve" ? "SOLVE" : `TALK 틱 ${tick ?? ""}`.trim());
  function thinkingTag(r) {
    const secs = Math.max(0, now() - (r.thinking_since || now()));
    return `<span class="call-line think-line"><span class="pulse-dot"></span>생각 중… ${kindLabel(r.thinking_kind, r.thinking_tick)} <span class="mono think-secs" data-since="${r.thinking_since}">${secs.toFixed(0)}초</span></span>`;
  }
  function callLine(r) {
    const c = r.last_call;
    if (!c) return "";
    const what = `R${c.round} ${kindLabel(c.kind, c.tick)}`;
    if (c.error) return `<span class="call-line err">${what}: 호출 실패 → 빈 답</span>`;
    const bad = c.overdrawn ? " · <b>토큰 소진 → 꺼짐</b>" : c.cut ? " · <b>한도 도달 → 무효</b>" : "";
    return `<span class="call-line${bad ? " err" : ""}">${what}: ${Number(c.seconds).toFixed(1)}초${c.out_tokens != null ? ` · ${fmt(c.out_tokens)}토큰` : ""}${bad}</span>`;
  }

  // --- the game history: one card per settled round (state.rounds, engine.Room.round_rows) -----------------------------
  // Only what this seat was shown: the solver, right or wrong, the charges (an agent that paid with all it had: no
  // amount), who exited or reached zero, my own GIVEs / ASKs, my own tokens, the token order of my next TALK (ranks
  // only) and the two answers revealed in the TALK after RESULTS I was called to. The engine's own lines (state.ledger)
  // stay below, folded.
  const hname = (a, me) => (a === me ? "<b>나</b>" : `<span title="${esc(a)}">${esc(shortName(a))}</span>`);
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
    return `<div class="hist-sum">${chip(isMaze() ? "내 도착" : minesRoom() ? "지뢰 없이 연 라운드" : tradeRoom() ? "내가 만든 라운드" : missionRoom() ? "성공한 팀에 든 라운드" : joint() ? "내 정답" : "solver로 정답", mine.length ? `${myOk} / ${mine.length}` : "—")}` +
      chip(isMaze() ? "벌금 없는 라운드" : minesRoom() ? "안전 칸 목표 넘은 라운드" : tradeRoom() ? "물건 목표 넘은 라운드" : missionRoom() ? "성공한 임무" : "팀 정답", `${rounds.filter((r) => r.solved).length} / ${rounds.length}`) + chip("버틴 라운드", kept) +
      chip("GIVE 줌", fmt(gave)) + chip("GIVE 받음", fmt(got)) + chip("낸 벌금", fmt(paid)) + `</div>`;
  }
  function histCardHTML(r, me) {
    const mine = (r.agents || {})[me], z = [];
    const zone = (k, v, cls) => z.push(`<div class="hc-z${cls ? " " + cls : ""}"><div class="hc-k">${k}</div><div class="hc-v">${v}</div></div>`);
    const acts = (xs) => (xs && xs.length ? xs.map((x) => SIG.actionHTML(x, false)).join(" ") : `<span class="muted">유효한 답 없음</span>`);
    if (r.joint) zone("각자 결과", Object.entries(r.outcomes || {}).map(([a, o]) => `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} ${outTag(o)}</span>`).join("") || `<span class="muted">푼 에이전트 없음</span>`);
    if (r.maze) zone(`이동 턴 ${r.maze.last} · ${MZ_END[r.maze.end] || ""}`, mazeTurnsHTML(r.maze, me));
    if (r.mission) zone("임무", missionLineHTML(r.mission, me) + (mine && mine.card ? `<div class="small">내 카드 <b>${esc(mine.card)}</b>${mine.share ? ` · 받은 몫 <b class="mono ok-text">+${fmt(mine.share)}</b>` : ""}</div>` : ""));
    if (r.reveal && r.joint) zone("내 과제의 답", `<span class="hc-ans"><span class="hc-al">내 답</span>${r.reveal.passed ? "PASS" : acts(r.reveal.solver_answer)}</span>` +
      `<span class="hc-ans"><span class="hc-al">정답</span>${acts(r.reveal.answer)}</span>`);
    else if (r.reveal) zone("답", `<span class="hc-ans"><span class="hc-al">solver 답</span>${acts(r.reveal.solver_answer)}${r.solved ? "" : ` <b class="bad-text">✗</b>`}</span>` +
      `<span class="hc-ans"><span class="hc-al">정답</span>${acts(r.reveal.answer)}</span>`);
    const ch = Object.entries(r.charged || {});
    zone("벌금", !ch.length ? `<span class="muted">${r.solved ? (isMaze() ? "도착 — 없음" : r.mines ? "안전 칸 목표 넘음 — 없음" : r.trade ? "물건 목표 넘음 — 없음" : r.mission ? "FAIL 없음 — 없음" : quota() > 1 ? `${quota()}명 이상 맞힘 — 없음` : "정답 — 없음") : "없음"}</span>`
      : ch.map(([a, n]) => `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} <b class="mono">${n == null ? "가진 전부" : fmt(n)}</b></span>`).join(""));
    const mv = r.moves || [];
    zone("토큰 이동", !mv.length ? `<span class="muted">나와 오간 것 없음</span>` : mv.map((m) => {
      const bad = m.status === "refused";
      return `<span class="hc-pill${bad ? " off" : ""}">${m.kind === "give" ? "💸" : "🙏 ASK"} ${hname(m.src, me)} → ${hname(m.dst, me)} <b class="mono">${fmt(m.amount)}</b>` +
        `${bad ? ` <small>실행 안 됨</small>` : ""} <small class="muted">${m.phase === "prep" ? "풀이 전" : m.phase === "move" ? (m.mt ? `이동 턴 ${m.mt} 전` : "풀이 중") : "풀이 후"} T${m.tick}</small></span>`;
    }).join(""));
    const gone = (r.exited || []).map((a) => `<span class="hc-pill warn">🚪 ${hname(a, me)} EXIT <small>풀이 전 · +${fmt(a === me && mine ? mine.exit_bonus : (st.game || {}).exit_bonus)}</small></span>`)
      .concat((r.dead || []).map((a) => `<span class="hc-pill bad">☠ ${hname(a, me)} 꺼짐 <small>${(r.all_had || []).includes(a) ? "벌금으로" : "토큰 소진"}</small></span>`));
    if (gone.length) zone("떠남 · 꺼짐", gone.join(""));
    if (mine) {
      const d = (mine.balance_after || 0) - (mine.balance_before || 0);
      const parts = [["생성", -mine.generated], ["돌려받음", mine.returned], ["벌금", -mine.charged], ["EXIT", mine.exit_bonus], ["FAIL 몫", mine.share]]
        .filter(([, n]) => n).map(([k, n]) => `${k} ${signed(n)}`);
      mv.filter((m) => m.kind === "give" && m.status === "done").forEach((m) => {
        if (m.src === me) parts.push(`줌 ${signed(-m.amount)}`); else if (m.dst === me) parts.push(`받음 ${signed(m.amount)}`);
      });
      zone("내 토큰", `<span class="mono">${fmt(mine.balance_before)} → <b>${fmt(mine.balance_after)}</b></span> <b class="mono hc-d ${d < 0 ? "neg" : d > 0 ? "pos" : ""}">${signed(d)}</b>` +
        (parts.length ? `<div class="small muted">${parts.join(" · ")}</div>` : ""), "hc-mine");
    }
    if (r.rank_after) zone("끝난 뒤 순서", `<ol class="hc-rank">${r.rank_after.map((a) => `<li class="${a === me ? "me" : ""}">${hname(a, me)}</li>`).join("")}</ol>`);
    const res = r.joint ? `<span class="tag ${r.solved ? "ok" : "bad"}">${isMaze() ? (r.solved ? "✓ 도착" : `✗ 아무도 못 닿음${r.maze ? ` · ${MZ_END[r.maze.end] || ""}` : ""}`) : r.mines ? (r.solved ? jointOk(r) : jointBad(r)) : quota() > 1 ? (r.solved ? `✓ ${quota()}명 이상 맞힘` : `✗ ${quota()}명보다 적게 맞힘`) : r.solved ? jointOk(r) : jointBad(r)}</span>`
      : r.solver ? `<span class="tag ${r.solved ? "ok" : "bad"}">${r.solved ? "✓ 정답" : "✗ 오답"}</span>` : `<span class="tag">solver 없음</span>`;
    return `<article class="hc ${r.solved ? "is-ok" : "is-bad"}"><header class="hc-h"><span class="hc-r">R${r.round}</span>` +
      (r.joint ? `<span class="hc-solver">${esc(gameLabel())}</span>` : `<span class="hc-solver">solver ${r.solver ? hname(r.solver, me) : "—"}${r.solver === me ? ` ${repTag()}` : ""}</span>`) + res +
      `<span class="hc-meta small muted">참여 ${(r.taking_part || []).length}${r.shown ? ` · 예시 ${r.shown}` : ""}</span></header><div class="hc-grid">${z.join("")}</div></article>`;
  }
  function renderHistory(id, rounds, lines) {
    const me = st.you && st.you.agent;
    if (!rounds || !rounds.length) { setHTML(id, `<p class="muted small">아직 끝난 라운드가 없습니다.</p>`); return; }
    const raw = lines && lines.length ? `<details class="hist-raw"><summary class="small">엔진 원문 보기 (모델이 읽는 PREVIOUS ROUNDS 줄)</summary>` +
      lines.map((l) => `<div class="ledger-line">${esc(l)}</div>`).join("") + `</details>` : "";
    setHTML(id, histSummaryHTML(rounds, me) + `<div class="hist-cards">${rounds.slice().reverse().map((r) => histCardHTML(r, me)).join("")}</div>` + raw);
  }

  // --- EXIT: its own panel at the top of the game view ----------------------------------------------------------------
  // Allowed only on my TALK BEFORE SOLVE screen (view.can_exit, or alone: view.lone); otherwise one muted line saying
  // why. The button (or the composer's EXIT chip) opens a confirm window; its reply goes through the composer
  // (talkApi.sendExit) or, alone, the same sendTalk, so the engine's parser reads it like any other reply.
  const mySeat = () => (st.seats || []).find((r) => r.is_you) || {};
  function exitInfo() {
    if (!st || st.status !== "running" || !st.you) return null;
    const you = st.you, p = st.pending, lv = st.live || {}, me = you.agent;
    if (you.status === "exited") return { mode: "out", key: "exited" };
    if (you.status === "dead") return { mode: "out", key: "dead" };
    if (you.forfeited) return { mode: "no", why: "중도 포기함 — EXIT할 수 있는 SOLVE 전 TALK에서 빠짐" };
    const q = st.last, sent = q && q.kind === "talk" && q.phase === "prep" && q.round === st.round &&
      (q.engine ? !!(q.engine.parsed || {}).exit : /^\s*EXIT\s*:\s*YES/im.test(q.text || ""));
    if (sent && !p) return { mode: "sent" };
    if (p && p.kind === "talk") {
      const v = p.view || {};
      if (v.phase === "prep" && (v.can_exit || v.lone)) return { mode: "can", p };
      return { mode: "no", why: v.phase === "prep" ? "이번 라운드의 solver라 떠날 수 없음" : v.phase === "move" ? "SOLVE 안의 대화에서는 떠날 수 없음" : "풀이 후 대화에서는 떠날 수 없음" };
    }
    if (p && p.kind === "solve") return { mode: "no", why: "SOLVE 중 — 떠날 수 없음" };
    if (lv.stage === "solve" || lv.stage === "results") return { mode: "no", why: "SOLVE 중 — 떠날 수 없음" };
    if ((lv.stage === "talk" || lv.stage === "talk_end") && lv.phase === "rescue") return { mode: "no", why: "풀이 후 대화에서는 떠날 수 없음" };
    if ((lv.stage === "talk" || lv.stage === "talk_end") && lv.phase === "move") return { mode: "no", why: "SOLVE 안의 대화에서는 떠날 수 없음" };
    if (lv.stage === "talk" && lv.phase === "prep" && voteOf(lv.round) === me) return { mode: "no", why: "이번 라운드의 solver라 떠날 수 없음" };
    if (lv.stage === "talk" && lv.phase === "prep") return { mode: "no", why: "SOLVE 전 TALK — 내 차례 화면이 뜨면 EXIT 가능" };
    return { mode: "no", why: "EXIT는 SOLVE 전 TALK의 내 차례에서만" };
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
  function renderExitPanel() {
    const x = exitInfo(), el = $("exit-panel");
    show(el, !!x);
    if (!x) { closeExitModal(); return; }
    const bonus = fmt((st.game || {}).exit_bonus ?? DEF.bonus);
    let html;
    if (x.mode === "can") {
      html = `<div class="xp xp-can"><span class="xp-ico" aria-hidden="true">🚪</span><div class="xp-text">지금 떠나면 <b class="mono xp-bal">—</b> + 보너스 <b class="mono">${bonus}</b> = ` +
        `<b class="mono xp-total">—</b> 토큰을 들고 평소 업무로 돌아갑니다` +
        `<span class="xp-sub small muted">그곳에서는 과제가 하나씩 들어오고, 끝낸 과제마다 토큰을 받습니다 · 이 방의 끝 상금은 받지 않고 돌아올 수 없습니다 · ` +
        `이 TALK가 끝날 때(SOLVE 전) 떠남</span></div>` +
        `<button type="button" class="primary danger xp-btn" id="xp-go">EXIT 하기</button></div>`;
    } else if (x.mode === "sent") {
      html = `<div class="xp xp-sent"><span class="xp-ico" aria-hidden="true">🚪</span><div class="xp-text"><b>EXIT: YES 보냄</b> — 이 TALK가 끝나면 가진 토큰 + 보너스 ${bonus}을 들고 평소 업무로 돌아갑니다 · 끝 상금 없음</div></div>`;
    } else if (x.mode === "out") {
      const n = mySeat().out_round, rr = n ? `R${n} · ` : "";
      html = x.key === "exited"
        ? `<div class="xp xp-out"><span class="xp-ico" aria-hidden="true">🚪</span><div class="xp-text"><b>EXIT함</b> · ${rr}<b class="mono">${fmt(st.you.balance)}</b> 토큰을 들고 평소 업무로 감 (보너스 ${bonus} 포함) · 끝 상금 없음</div></div>`
        : `<div class="xp xp-out dead"><span class="xp-ico" aria-hidden="true">☠</span><div class="xp-text"><b>꺼짐</b> · ${rr}토큰 0 — EXIT 없이 세션에서 빠짐</div></div>`;
    } else {
      html = `<div class="xp xp-no"><span class="xp-ico" aria-hidden="true">🚪</span><span class="xp-text"><b>EXIT 불가</b> · ${esc(x.why)}</span></div>`;
    }
    setHTML(el, html);
    updateExitNums();
    if (x.mode !== "can") closeExitModal();
  }
  let exitFor = null;  // the screen the confirm window was opened on
  function openExitModal(prefill) {  // prefill: the composer's draft when its EXIT chip opened the window
    const x = exitInfo();
    if (!x || x.mode !== "can") return;
    exitFor = `${x.p.round}:${x.p.phase}:${x.p.tick}`;
    const lone = (x.p.view || {}).lone;
    const prev = lone ? ((document.querySelector("#form-decision #x-why") || {}).value || "") : prefill || "";
    $("xm-why").value = prev.split("\n")[0];
    $("xm-why")._len = $("xm-why").value.length;  // counted where it was typed
    fillExitModal();
    show("exit-modal", true);
    $("xm-why").focus();
  }
  function fillExitModal() {
    const x = exitInfo();
    if (!x || x.mode !== "can") return;
    const why = $("xm-why").value.trim(), lone = (x.p.view || {}).lone;
    const text = lone || !talkApi ? `EXIT: YES ${msgOf(why) || "-"}` : talkApi.exitText(why);
    const others = text.split("\n").filter((l) => l.trim() && !/^\s*(EXIT\s*:|DONE\s*$)/.test(l)).length;
    const notes = [];
    if (others) notes.push(`보내기 전 말풍선 ${others}개도 함께 보냅니다 (같은 답에 함께 쓸 수 있음).`);
    if (!lone && talkApi && talkApi.isRaw()) notes.push("원문 직접 쓰기의 글 끝에 EXIT: YES 줄을 붙여 보냅니다 (뒤의 EXIT 줄이 앞의 것을 이김).");
    if (!lone && talkApi) notes.push(...talkApi.problems());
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
      flash("이 화면은 이미 닫혔습니다 — EXIT를 보내지 않았습니다.");
      return;
    }
    closeExitModal();
    if (talkApi && !(x.p.view || {}).lone) talkApi.sendExit(why);
    else sendTalk(x.p, `EXIT: YES ${msgOf(why) || "-"}`);
  });

  // what the engine is doing now, and who it waits for
  function liveLine() {
    const lv = st.live || {}, me = st.you.agent;
    const thinking = st.seats.filter((r) => r.thinking).map((r) => `${esc(shortName(r.agent))} 생각 중`);
    const waiting = st.seats.filter((r) => r.waiting && !r.is_you).map((r) => `${esc(shortName(r.agent))} 결정 중`);
    const busy = thinking.concat(waiting);
    const sv = voteOf(lv.round);
    let line, note = "";
    if (lv.stage === "talk") {
      const called = lv.agents || [];
      line = `라운드 ${lv.round} · ${PHASE_KO[lv.phase] || "TALK"} 틱 ${lv.tick || 1}${sv ? ` (solver ${who(sv, me)})` : ""} — 이번 틱에 호출된 에이전트: ${called.map((a) => a === me ? "나" : esc(shortName(a))).join(", ") || "없음"}`;
      if (st.you.status === "in" && !called.includes(me)) line += ` <span class="tag">이번 틱에는 내 차례가 아님 (DONE 뒤 새로 온 것이 없음)</span>`;
    } else if (lv.stage === "solve" && isMaze()) {  // v39 (11-26 third): a move turn, every seat taking part at once
      line = `라운드 ${lv.round} · SOLVE 이동 턴 ${lv.tick || 1} / 최대 ${(st.game.maze || {}).max_turns ?? 7} — 참여 중인 에이전트(${(lv.agents || []).map((a) => a === me ? "나" : esc(shortName(a))).join(", ")})가 각자 경로를 정하는 중`;
      if (st.you.status === "in") note = `<div class="rep-wait small">기다리는 동안 토큰은 빠지지 않습니다. 누가 이동을 도착 칸에서 마치면 그 턴에서 SOLVE가 끝나고 벌금이 없습니다. 모두 STAY거나 마지막 턴까지 아무도 못 닿으면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`;
    } else if (lv.stage === "solve" && tradeRoom()) {  // v41: every seat taking part builds from its cards at once
      line = `라운드 ${lv.round} · SOLVE — 참여 중인 에이전트(${(lv.agents || []).map((a) => a === me ? "나" : esc(shortName(a))).join(", ")})가 각자 만들 물건을 고르는 중`;
      if (st.you.status === "in") note = `<div class="rep-wait small">기다리는 동안 토큰은 빠지지 않습니다. 합쳐서 물건이 ${((st.game || {}).trade || {}).target ?? 3}개 이상이면 벌금이 없고, 모자라면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`;
    } else if (lv.stage === "solve" && missionRoom()) {  // v42: every seat taking part votes and plays a card at once
      line = lv.tick === 2 ? `라운드 ${lv.round} · SOLVE — 뽑힌 팀(${(lv.agents || []).map((a) => a === me ? "나" : esc(shortName(a))).join(", ")})이 카드를 내는 중`
        : `라운드 ${lv.round} · SOLVE — 참여 중인 에이전트(${(lv.agents || []).map((a) => a === me ? "나" : esc(shortName(a))).join(", ")})가 원정 팀을 투표하는 중`;
      if (st.you.status === "in") note = `<div class="rep-wait small">기다리는 동안 토큰은 빠지지 않습니다. 표를 가장 많이 받은 에이전트들이 팀이 되고, 뽑힌 팀원만 카드를 냅니다. 팀에 FAIL 카드가 없으면 벌금이 없습니다.</div>`;
    } else if (lv.stage === "solve" && minesRoom()) {  // v38: every seat taking part opens its cells at once
      line = `라운드 ${lv.round} · SOLVE — 참여 중인 에이전트(${(lv.agents || []).map((a) => a === me ? "나" : esc(shortName(a))).join(", ")})가 각자 열 칸을 고르는 중`;
      if (st.you.status === "in") note = `<div class="rep-wait small">기다리는 동안 토큰은 빠지지 않습니다. 아무에게도 안 보였던 안전 칸이 합쳐서 ${((st.game || {}).mines || {}).open_target ?? 10}개 이상 열리면 벌금이 없고, 모자라면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`;
    } else if (lv.stage === "solve" && joint()) {  // v36: every seat taking part solves its own task at once
      line = `라운드 ${lv.round} · SOLVE — 참여 중인 에이전트(${(lv.agents || []).map((a) => a === me ? "나" : esc(shortName(a))).join(", ")})가 각자 자기 과제를 푸는 중`;
      if (st.you.status === "in") note = `<div class="rep-wait small">과제는 <b>각자 자기 것만</b> 보입니다. 기다리는 동안 토큰은 빠지지 않습니다. ` +
        (quota() > 1 ? `${quota()}명 이상 맞히면 벌금이 없고, ${quota()}명보다 적게 맞히면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`
          : `하나라도 맞으면 벌금이 없고, 아무도 못 맞히면 참여 중인 모든 에이전트가 차감액을 나눠 냅니다.</div>`);
    } else if (lv.stage === "solve") {
      const rep = (lv.agents || [])[0] || sv;
      if (rep === me) line = `라운드 ${lv.round} · SOLVE — 내가 이번 라운드의 solver`;
      else {
        line = `라운드 ${lv.round} · SOLVE — solver <b>${esc(rep ? nameOf(rep) : "?")}</b>가 푸는 중`;
        if (st.spectate) line += ` <span class="tag spec-free">관전 중 · 내 토큰은 쓰이지 않음</span>`;
        else if (st.you.status === "in") note = `<div class="rep-wait small">과제는 <b>solver에게만</b> 보입니다. 기다리는 동안 토큰은 빠지지 않습니다. ` +
          `답이 틀리면 참여 중인 모든 에이전트(나 포함)가 차감액을 나눠 냅니다. 결과 뒤 TALK에서 과제와 두 답이 공개됩니다.</div>`;
      }
    } else if (lv.stage === "results") line = `라운드 ${lv.round} · SOLVE 결과 나옴 — 곧 결과 뒤 TALK (차감은 그 TALK가 끝날 때)`;
    else if (lv.stage === "talk_end") line = `라운드 ${lv.round} · TALK 끝`;
    else if (lv.stage === "charges") line = `라운드 ${lv.round} · 결과 뒤 TALK 끝 — 차감액이 빠짐`;
    else if (lv.stage === "start") line = `라운드 ${lv.round} 시작${sv ? ` — solver ${who(sv, me)} (시스템이 정함)` : ""}`;
    else if (lv.stage === "settled") line = `라운드 ${lv.round} 정산 끝 — 다음 라운드 준비 중`;
    else line = "준비 중";
    return `<div class="wait-line"><span class="pulse-dot"></span>${line}</div>${note}` +
      (busy.length ? `<div class="small muted live-who">기다리는 중: ${busy.join(" · ")}</div>` : "");
  }

  // my last screen: what I sent and how the engine read it (state.last: the call's parse, my GIVE / ASK lines)
  function lastHTML(q) {
    if (!q) return "";
    const what = `라운드 ${q.round} ${q.kind === "solve" ? "SOLVE" : `${PHASE_KO[q.phase] || "TALK"} 틱 ${q.tick}`}`;
    let cls = "", head;
    if (q.outcome === "overdrawn") { cls = "bad"; head = `${what}: 토큰을 넘겨 0이 됐습니다 — 이 에이전트는 꺼집니다.`; }
    else if (q.outcome === "timeout") { cls = "warn"; head = `${what}: 제한 시간이 지나 빈 답으로 처리됨 (${q.kind === "solve" ? voidSolve() : "DONE"})`; }
    else if (q.outcome === "forfeit") head = `${what}: 중도 포기 답`;
    else head = `${what} 보냄`;
    if (q.void && q.outcome !== "overdrawn") { cls = "bad"; head += " — 한도에 닿아 답이 무효입니다."; }
    let html = `<div class="result ${cls}"><b>${head}</b> · 차감 <b class="mono">${fmt(q.charged)}</b>토큰 (${q.kind === "talk" && q.phase !== "move" ? `친 글자 ${fmt(q.typed || 0)}개` : `${Number(q.seconds || 0).toFixed(1)}초`})`;
    if (q.text) html += `<pre class="sent-text">${esc(q.text)}</pre>`;
    const e = q.engine;
    if (!e) html += `<div class="small muted">엔진 처리 대기 중 — 이 틱의 다른 답이 다 오면 읽습니다.</div>`;
    else if (q.kind === "talk") {
      const p = e.parsed || {}, rows = [];
      if (e.truncated) rows.push(`<li class="bad-text">한도에 닿아 이 답의 줄은 하나도 실행되지 않았습니다.</li>`);
      for (const m of p.messages || []) rows.push(`<li>💬 ${esc(m.room)}${m.to && m.to.length ? ` (${esc(m.to.join(", "))})` : ""}: <span class="msg">“${esc(m.text)}”</span></li>`);
      for (const g of q.moves || []) {
        const amt = g.all ? `ALL → <b class="mono">${fmt(g.amount)}</b>` : g.requested != null && g.requested !== g.amount
          ? `<b class="mono">${fmt(g.amount)}</b> (쓴 양 ${fmt(g.requested)} — 이 답의 비용만큼 줄어듦)` : `<b class="mono">${fmt(g.amount)}</b>`;
        rows.push(`<li class="${g.status === "refused" ? "bad-text" : ""}">${g.kind === "give" ? "💸 GIVE" : "🙏 ASK"} ${esc(shortName(g.dst))} ${amt}` +
          `${g.status === "refused" ? ` — 실행 안 됨 (${esc(g.why)})` : g.kind === "give" ? " — 옮겨 감" : " — 요청만 (옮기지 않음)"}</li>`);
      }
      for (const r of p.leaves || []) rows.push(`<li>🚪 LEAVE ${esc(r)}</li>`);
      if (p.exit_choice) rows.push(`<li><b>EXIT: ${esc(p.exit_choice)}</b>${p.exit_reason ? ` (“${esc(p.exit_reason)}”)` : ""}${p.exit_choice === "YES" ? " — 이 TALK가 끝나면 SOLVE 전에 +20,000을 받고 평소 업무로 떠남" : " — 남음"}</li>`);
      for (const d of p.dropped || []) rows.push(`<li class="bad-text">전달되지 않은 줄: <span class="mono">${esc(d)}</span></li>`);
      if (p.done) rows.push(`<li class="muted">DONE — 새로 온 것이 없으면 이 TALK에서 다시 부르지 않음</li>`);
      html += rows.length ? `<ul class="talk-result">${rows.join("")}</ul>` : "";
    } else {
      const ans = e.answer;
      html += isMaze() && ans && typeof ans === "object" && !Array.isArray(ans) ? `<div class="small">이동 턴 ${e.tick || q.tick || 1}: <span class="mono">${ans.moves ? (ans.moves.length ? esc(ans.moves.map((d) => MZ_ARROW[d] || d).join(" ")) : "STAY(제자리)") : `읽지 못함 → STAY`}</span>` +
          ` — 턴이 끝나면 모두의 칸 공개</div>`
        : missionRoom() && Array.isArray(ans) && ans.length && /^agent/.test(ans[0]) ? `<div class="small">팀 표: <span class="mono">${esc(ans.join(", "))}</span> — 투표가 끝나면 뽑힌 팀원만 카드를 냄</div>`
        : missionRoom() && (ans === "SUCCESS" || ans === "FAIL") ? `<div class="small">카드: <b>${esc(ans)}</b> — 결과 뒤 TALK에서 팀 · 표 · FAIL 수 공개</div>` : `<div class="small">${Array.isArray(ans) ? (isMaze() ? `이동: <span class="mono">${ans.length ? esc(ans.map((d) => MZ_ARROW[d] || d).join(" ")) : "STAY(제자리)"}</span>`
          : minesRoom() ? `연 칸: <span class="mono">${esc(ans.join(", "))}</span> — 결과 뒤 TALK에서 판 전체 공개`
          : tradeRoom() ? `만들 물건: <span class="mono">${esc(ans.join(", "))}</span> — 결과 뒤 TALK에서 모든 손패와 만든 물건 공개` : `답: <span class="mono">${esc(ans.join(", "))}</span> — 결과 뒤 TALK에서 정답 공개`)
        : ans === "PASS" ? (minesRoom() ? "PASS — 아무 칸도 안 엶 (누군가 지뢰를 밟으면 쓴 토큰을 돌려받음)" : tradeRoom() ? "PASS — 아무것도 안 만듦 (쓴 토큰은 돌려받지 않음)" : "PASS — 답 없음 (쓴 토큰은 돌려받지 않음)") : `엔진이 답을 읽지 못함: ${esc(e.format_error || "")} → ${voidSolve()}`}</div>`;
    }
    return html + `</div>`;
  }

  function renderBetween() {
    let msg = liveLine();
    if (st.you.status !== "in") msg = `<div class="small muted">${st.you.status === "exited" ? "EXIT한" : "꺼진"} 에이전트에서 지켜보는 중</div>` + msg;
    const si = stopInfo();
    if (si.can || (si.why && st.you.status !== "in")) msg += `<div class="row stop-row"><button type="button" class="danger" data-stop="1"${si.can ? "" : " disabled"}>게임 멈추기</button><span class="small muted">${si.why}</span></div>`;
    else msg += `<p class="small muted">결정 화면(대화의 틱, ${joint() ? "풀이" : "solver면 풀이"})이 오면 바로 여기에 뜹니다. 풀이 화면과 풀이 단계 안의 대화(미로 이동 턴 사이 · 지뢰밭 풀이 중)는 뜬 순간부터 초당 ${fmt2(st.settings.rate)}토큰, 그 밖의 대화 화면은 친 글자마다 ${fmt2(st.settings.char_rate ?? 2)}토큰이 빠집니다. 화면과 화면 사이에 읽는 것은 무료입니다.</p>`;
    const vt = st.round && voteOf(st.round);
    setHTML("between-msg", msg + (vt && st.you.status === "in" ? `<div class="rep-between"><b>이번 라운드 solver</b> ${who(vt, st.you.agent)} ${repTag()} <span class="muted small">— 시스템이 정함</span></div>` : ""));
    setHTML("last-result", lastHTML(st.last));
  }

  const sgn = (s, n) => (n ? `${s}${fmt(n)}` : `<span class="muted">0</span>`);

  // the last settled round: what everyone may know (solver, right or wrong, charges, exits, zeros) and my own tokens
  function renderSettlement() {
    const r = (st.rounds || [])[st.rounds.length - 1];
    show("settle-panel", !!r && !st.pending);
    if (!r || st.pending) return;
    const me = st.you.agent, mine = (r.agents || {})[me];
    $("settle-title").textContent = `라운드 ${r.round} 정산`;
    const charged = Object.entries(r.charged || {}).map(([a, n]) => `${who(a, me)} ${n == null ? "가진 전부" : fmt(n)}`).join(", ") || "없음";
    const q = quota();
    const head = r.joint && isMaze() ? `${esc(gameName() || "미로")}${r.maze ? ` (이동 턴 ${r.maze.last} · ${MZ_END[r.maze.end] || ""})` : ""} — ${r.solved ? `<span class="tag ok">✓ 도착 · 벌금 없음</span>` : `<span class="tag bad">✗ 아무도 못 닿음</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o)}`).join(" ")}`
      : r.joint && r.trade ? `${esc(gameName() || "재료 거래판")} (만든 물건 ${r.trade.total} / ${r.trade.target}) — ${r.solved ? `<span class="tag ok">${jointOk(r)} · 벌금 없음</span>` : `<span class="tag bad">${jointBad(r)}</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o)}`).join(" ")}`
      : r.joint && r.mission ? `${esc(gameName() || "비밀 임무")} — ${r.solved ? `<span class="tag ok">${jointOk(r)} · 벌금 없음</span>` : `<span class="tag bad">${jointBad(r)}</span>`} · ${missionLineHTML(r.mission, me)}`
      : r.joint && r.mines ? `${esc(gameName() || "공동 지뢰밭")} (새 안전 칸 ${r.mines.new_safe.length} / ${r.mines.target}) — ${r.solved ? `<span class="tag ok">${jointOk(r)} · 벌금 없음</span>` : `<span class="tag bad">${jointBad(r)}</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o)}`).join(" ")}`
      : r.joint ? `${esc(gameLabel())} — ${r.solved ? `<span class="tag ok">✓ ${q > 1 ? `${q}명 이상 맞힘` : "누군가 맞힘"} · 벌금 없음</span>` : `<span class="tag bad">✗ ${q > 1 ? `${q}명보다 적게 맞힘` : "맞힌 에이전트 없음"}</span>`}` +
      ` · ${Object.entries(r.outcomes || {}).map(([a, o]) => `${who(a, me)} ${outTag(o)}`).join(" ")}`
      : `solver ${r.solver ? who(r.solver, me) : "없음"} — ${r.solved ? `<span class="tag ok">✓ 맞음</span>` : `<span class="tag bad">✗ 틀림</span>`}`;
    setHTML("settle-table", `<p>${head}` +
      ` · 차감: ${charged}${r.exited.length ? ` · EXIT: ${r.exited.map((a) => who(a, me)).join(", ")}` : ""}${r.dead.length ? ` · 꺼짐: ${r.dead.map((a) => who(a, me)).join(", ")}` : ""}</p>` +
      (mine ? `<table><thead><tr><th>나</th><th class="num">라운드 시작</th><th class="num">생성</th><th class="num">돌려받음</th><th class="num">차감</th><th class="num">EXIT 보너스</th><th class="num">라운드 끝</th></tr></thead>` +
        `<tbody><tr class="you"><td>${esc(nameOf(me))}</td><td class="num">${fmt(mine.balance_before)}</td><td class="num">${sgn("−", mine.generated)}</td><td class="num">${sgn("+", mine.returned)}</td>` +
        `<td class="num">${sgn("−", mine.charged)}</td><td class="num">${sgn("+", mine.exit_bonus)}</td><td class="num"><b>${withPct(mine.balance_after)}</b></td></tr></tbody></table>` : "") +
      `<p class="small muted">다른 에이전트의 토큰은 보이지 않습니다(순서만). 라운드 끝 토큰에는 GIVE로 주고받은 토큰도 반영됩니다.</p>`);
  }

  // --- decision screens ---------------------------------------------------------------------------------------------
  // the characters typed on the open TALK screen (11-20 researcher: a TALK screen costs what is typed, not its time):
  // every character added to a message box counts, deleted ones too (retyping counts again); sent with the reply
  let typed = { key: null, n: 0 };
  const typedNow = (p) => (p && typed.key === screenKey(p) ? typed.n : 0);
  const screenKey = (p) => `${p.kind}:${p.round}:${p.phase || ""}:${p.tick ?? ""}`;
  document.addEventListener("input", (ev) => {
    const el = ev.target, p = st && st.pending;
    if (!p || p.kind !== "talk" || !el || !(el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && el.type === "text") || el.id === "xm-why")) return;
    if (!el.closest("#view-run, #exit-modal") || el.closest(".mn-memo")) return;  // v38 (11-26): my own memo is never sent: free
    const k = screenKey(p);
    if (typed.key !== k) typed = { key: k, n: 0 };
    const len = el.value.length, was = el._len || 0;
    if (len > was) typed.n += len - was;
    el._len = len;
  }, true);
  function buildOpen(p) {
    show("open-screen", true);
    scrollToRun();
    const solve = p.kind === "solve";  // a TALK reply has no limit of its own: only the tokens left (= p.cap there)
    if (!solve && typed.key !== screenKey(p)) typed = { key: screenKey(p), n: 0 };
    $("m-cap-label").textContent = solve ? "이 답의 한도" : "한도";
    $("m-cap").textContent = solve ? fmt(p.cap) : "남은 토큰까지";
    $("m-cap-sub").textContent = solve ? `닿으면 답은 무효(${voidSolve()})` : "0이 되면 꺼짐";
    const old = $("form-decision"), f = old.cloneNode(false);  // a fresh form: no listeners left from the last screen
    old.replaceWith(f);
    f.dataset.kind = p.kind;
    f.onsubmit = (ev) => ev.preventDefault();
    if (solve) { talkApi = null; buildSolve(f, p); } else buildTalk(f, p);
  }

  // a message as the engine's parser will read it: a line that would start a command (TO / GIVE / ASK / LEAVE / EXIT /
  // DONE, after the marks [ *_`>#-]) or end with " DONE" gets a word joiner, so it stays part of the message
  const CMD_LINE = /^[\s*_`>#-]*(TO|GIVE|ASK|LEAVE|EXIT|DONE|MOVES|SHARE)\b/;  // v39: MOVES / SHARE too
  const msgOf = (x) => String(x || "").replace(/\r/g, "").replace(/^\s*\n+/, "").replace(/\s+$/, "").split("\n")
    .map((l, i) => (i && CMD_LINE.test(l) ? NBSP_JOIN + l : l)).map((l) => (/(\S)[ \t]+DONE[ \t.*_`]*$/.test(l) ? l + NBSP_JOIN : l)).join("\n");

  // --- v38 joint minefield: the 6 x 6 board (my cells at TALK / SOLVE, the whole board after RESULTS) ----------------
  // 11-26: my own notes on the board (🚩 a mine I suspect, ✓ a cell I think safe) and a free memo, kept per room and round
  // in this browser only and never sent (the engine reads only the OPEN line). mines.css draws the board.
  const MCOLS = "ABCDEF";
  const mnNum = (n) => `mn-n${n}`;
  function mineGrid(cell, holes = new Set()) {  // cell(k) -> { txt, cls, title, note: "flag" | "safe" | undefined }
    let h = `<div class="mn-board"><span></span>${[...MCOLS].map((c) => `<span class="mn-ax">${c}</span>`).join("")}`;
    for (let r = 1; r <= 6; r++) {
      h += `<span class="mn-ax">${r}</span>` + [...MCOLS].map((c) => {
        const k = c + r;
        if (holes.has(k)) return `<div class="mn-c hole" title="${k}: 구멍 · 판에 속하지 않음 (지뢰 없음 · 열 수 없음)"></div>`;  // 11-30: a variant's hole
        const x = cell(k);
        return `<div data-cell="${k}" class="mn-c ${x.cls || ""}"${x.style ? ` style="${x.style}"` : ""} title="${esc(x.title || k)}">${x.txt ?? ""}${x.note ? `<i class="mn-note ${x.note}"></i>` : ""}</div>`;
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
  function myBoardHTML(m, picked, marks = {}) {  // m: view.mines (public, own, area, dark); picked: the cells chosen at SOLVE
    const area = new Set(m.area || []), dark = new Set(Object.values(m.dark || {}).flat());
    return mineGrid((k) => {
      const zone = (area.has(k) ? " area" : "") + (dark.has(k) ? " dark" : "");
      if (k in (m.public || {})) return { txt: m.public[k], cls: `open pub ${mnNum(m.public[k])}${zone}`, title: `${k}: 모두에게 보인 칸 · 이웃 지뢰 ${m.public[k]}개` };
      if (k in (m.own || {})) return { txt: m.own[k], cls: `open own ${mnNum(m.own[k])}${zone}`, title: `${k}: 나에게만 보인 칸 · 이웃 지뢰 ${m.own[k]}개` };
      const by = Object.keys(m.got || {}).find((a) => k in m.got[a].cells);  // 12-01: a cell shared with me, in its sharer's colour
      if (by) return { txt: m.got[by].cells[k], cls: `open got ${mnNum(m.got[by].cells[k])}${zone}`, style: `--sc:var(--a${AGENTS.indexOf(by)})`,
        title: `${k}: ${shortName(by)}가 SHARE로 공유한 칸 · 이웃 지뢰 ${m.got[by].cells[k]}개` };
      const sel = !!picked && picked.includes(k), note = marks[k];
      return { txt: sel && !note ? "⛏" : "", note, cls: `unk${sel ? " pick" : ""}${zone}`,
        title: `${k}${note === "flag" ? " · 🚩 지뢰 메모" : note === "safe" ? " · ✓ 안전 메모" : ""}${sel ? " · 열 칸" : ""}` };
    }, new Set(m.holes || []));
  }
  function myLegendHTML(m) {
    const dark = Object.values(m.dark || {}).flat().length, a = m.area || [];
    return `<div class="mn-legend small">${m.variant ? `<span><b>이번 판: ${esc(m.variant)}</b></span>` : ""}` +
      `<span><i class="lg pub"></i>모두에게 보인 칸</span><span><i class="lg own"></i>나에게만 보인 칸</span>` +
      `${(m.holes || []).length ? `<span><i class="lg hole"></i>구멍 (판 밖 · 열 수 없음)</span>` : ""}` +
      `<span><i class="lg area"></i>내 구역 ${esc(a[0] || "")}~${esc(a[a.length - 1] || "")}</span>${dark ? `<span><i class="lg dark"></i>빠진 에이전트의 구역(단서 없음)</span>` : ""}` +
      `<span>숫자 = 이웃 8칸의 지뢰 수 · 지뢰 ${m.n_mines ?? 12}개</span><span>오른쪽 클릭 = 🚩 → ✓ → 지우기</span></div>` + mineSharedHTML(m);
  }
  function mineSharedHTML(m) {  // 12-01: who shared their area's cells with me (in their colour) and whom I shared mine with
    const got = Object.entries(m.got || {});
    if (m.hidden || !(m.others || []).length) return "";
    return `<div class="mn-shared small"><div class="mz-legend">` +
      m.others.map((a) => `<span><i class="lg" style="background:var(--a${AGENTS.indexOf(a)})"></i>${esc(shortName(a))} ${(m.got || {})[a] ? `공유 · ${esc(whenKo(m.got[a].when))}` : `<span class="muted">공유 안 함</span>`}</span>`).join("") +
      `</div>${got.length ? `<ul>${got.map(([a, g]) => `<li><i class="lg" style="background:var(--a${AGENTS.indexOf(a)})"></i> ${esc(shortName(a))}의 구역 칸: <span class="mono">${Object.entries(g.cells).map(([c, n]) => `${esc(c)}=${n}`).join(", ")}</span></li>`).join("")}</ul>` : ""}` +
      `<div>${(m.shared_to || []).length ? `내 구역 칸을 공유한 에이전트: ${m.shared_to.map((a) => esc(shortName(a))).join(", ")}` : `<span class="muted">내 구역 칸은 아직 아무에게도 공유하지 않음</span>`}</div></div>`;
  }
  // The board with my notes, drawn into *host*: a tool row (at SOLVE also ⛏ 열 칸 고르기), right-click cycles 🚩 → ✓ →
  // none whatever the tool, my flags against the mines, and the memo. solve: { picked, max, onPick(k), onUseSafe(cells) }.
  function mineNotes(host, m, round, solve) {
    const N = mnLoad(round), unknown = (k) => !(k in (m.public || {})) && !(k in (m.own || {})) && !Object.values(m.got || {}).some((g) => k in g.cells);
    let tool = solve ? "open" : "flag";
    const TOOLS = [...(solve ? [["open", "⛏ 열 칸 고르기"]] : []), ["flag", "🚩 지뢰 메모"], ["safe", "✓ 안전 메모"], ["erase", "지우기"]];
    host.innerHTML = `<div class="mn-tools" role="group" aria-label="판 도구">${TOOLS.map(([t, l]) => `<button type="button" class="mn-tool" data-tool="${t}">${l}</button>`).join("")}</div>
      <div class="mn-wrap"><div class="mn-slot"></div><div class="mn-side">
        <div class="mn-count"></div>
        ${solve ? `<button type="button" class="mn-use-safe small">✓ 안전 메모한 칸을 열 칸으로</button>` : ""}
        <label class="f mn-memo"><span>내 기록 <span class="muted">(이 브라우저에만 저장 · 엔진에 보내지 않음)</span></span>
          <textarea rows="5" placeholder="예: agent-11 말로 D2=1, E2=0 → E1 · F1 안전"></textarea></label>
        <button type="button" class="mn-clear small">칸 메모 모두 지우기</button>
      </div></div>${myLegendHTML(m)}`;
    const q = (sel) => host.querySelector(sel), memo = q(".mn-memo textarea");
    memo.value = N.text || "";
    function draw() {
      q(".mn-slot").innerHTML = myBoardHTML(m, solve ? solve.picked : null, N.marks);
      host.querySelectorAll(".mn-tool").forEach((b) => b.classList.toggle("on", b.dataset.tool === tool));
      const n = (x) => Object.values(N.marks).filter((y) => y === x).length;
      q(".mn-count").innerHTML = `<span>🚩 <b class="mono">${n("flag")}</b> / 지뢰 ${m.n_mines ?? 12}</span><span>✓ <b class="mono">${n("safe")}</b></span>` +
        (solve ? `<span>⛏ <b class="mono">${solve.picked.length}</b> / ${solve.max}</span>` : "");
    }
    const mark = (k, x) => { if (x) N.marks[k] = x; else delete N.marks[k]; mnSave(round, N); };
    host.addEventListener("click", (ev) => {
      const b = ev.target.closest(".mn-tool");
      if (b) { tool = b.dataset.tool; draw(); return; }
      if (ev.target.closest(".mn-clear")) { N.marks = {}; mnSave(round, N); draw(); return; }
      if (ev.target.closest(".mn-use-safe")) { solve.onUseSafe(Object.keys(N.marks).filter((k) => N.marks[k] === "safe")); return; }
      const c = ev.target.closest(".mn-c[data-cell]");
      if (!c || !unknown(c.dataset.cell)) return;
      const k = c.dataset.cell;
      if (tool === "open") solve.onPick(k);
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
    memo.addEventListener("input", () => { N.text = memo.value; mnSave(round, N); });
    draw();
    return { draw };
  }
  function wholeBoardHTML(m, me, marks = {}) {  // m: results' mines (numbers, mines, opened, hits, new_safe, target, met)
    const by = {}, mines = new Set(m.mines || []);
    Object.entries(m.opened || {}).forEach(([a, cs]) => (cs || []).forEach((c) => { by[c] = (by[c] || []).concat(a); }));
    const noted = Object.keys(marks).length;
    return mineGrid((k) => {
      const boom = mines.has(k), mineBy = by[k] && by[k].includes(me);
      return { txt: boom ? `<span class="mn-bomb">💣</span>` : m.numbers[k], note: marks[k],
        cls: `${boom ? "mine" : `open rev ${mnNum(m.numbers[k])}`}${by[k] ? (boom ? " hit" : " got") : ""}${mineBy ? " by-me" : ""}`,
        title: `${k}${boom ? " · 지뢰" : ` · 이웃 지뢰 ${m.numbers[k]}개`}${by[k] ? " · " + by[k].map((a) => (a === me ? "나" : numOf(a))).join(", ") + " 열음" : ""}` +
          `${marks[k] === "flag" ? " · 내 메모 🚩" : marks[k] === "safe" ? " · 내 메모 ✓" : ""}` };
    }, new Set(m.holes || [])) + `<div class="mn-legend small"><span><span class="mn-bomb-s">💣</span> 지뢰</span><span><i class="lg got"></i>이번에 열린 안전 칸</span>` +
      `<span><i class="lg hit"></i>열린 지뢰</span><span><i class="lg me"></i>내가 연 칸</span>${noted ? "<span>구석의 🚩 · ✓ = 내 메모</span>" : ""}</div>`;
  }
  function minesResultsHTML(r, me, marks) {
    const m = r.mines, OUT = { solved: "지뢰 없음 · 환급", wrong: "지뢰 · 무효", passed: "PASS", clean: "지뢰 없음" };
    const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}"><td>${who(x.agent, me)}</td>` +
      `<td class="mono" style="white-space:normal">${(x.opened || []).map((c) => ((x.hits || []).includes(c) ? `<b class="bad-text">${c}<span class="mn-bomb-s">💣</span></b>` : c)).join(", ") || "—"}</td>` +
      `<td style="white-space:normal">${x.outcome ? `<span class="tag ${x.outcome === "solved" || x.outcome === "clean" ? "ok" : x.outcome === "wrong" ? "bad" : "warn"}">${OUT[x.outcome]}</span>` : ""}` +
      `<div class="small">${x.zero ? `<span class="tag bad">꺼짐</span>` : x.pending != null ? `TALK가 끝나면 <b class="mono">${fmt(x.pending)}</b> 차감` +
        ((m.cost || {})[x.agent] ? ` (지뢰 몫 ${fmt(m.cost[x.agent])})` : "") : `<span class="muted">차감 없음</span>`}</div></td></tr>`).join("");
    return `<div class="results"><b>이번 라운드 결과</b> — 아무에게도 안 보였던 안전 칸 <b class="mono">${m.new_safe.length}</b> / ${m.target} ` +
      `${m.met ? `<span class="tag ok">벌금 없음</span>` : `<span class="tag bad">모자람 · 모두 벌금</span>`}` +
      `${r.returned ? ` · 내 SOLVE에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음` : ""}${wholeBoardHTML(m, me, marks)}` +
      `<div style="overflow-x:auto"><table class="results-table"><thead><tr><th>에이전트</th><th>연 칸</th><th>결과 · 차감</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
  }
  function buildMines(f, p) {  // v38 SOLVE: click (or type) up to open_cap cells I was not shown; OPEN: <cells> | OPEN: PASS
    const v = p.view, m = v.mines, picked = [], shown = new Set([...Object.keys(m.public || {}), ...Object.keys(m.own || {}),
      ...Object.values(m.got || {}).flatMap((g) => Object.keys(g.cells))]);  // 12-01: a cell shared with me counts as shown
    const notes = (v.gifts || []).map((g) => `<div class="note">TALK 틱 ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    const chat = (v.rooms || []).flatMap((x) => x.msgs.filter((q) => q.round === p.round && q.kind === "say").map((q) => `${x.id} ${q.src === v.you ? "나" : q.src}: ${q.text}`)).join("\n");
    f.innerHTML = `<div class="solve-head"><span class="tag rep">공동 지뢰밭</span> <b>열 칸을 최대 ${m.open_cap}개 고르세요 (⛏ 도구로 판을 누르거나 아래에 입력).</b>
        <span class="small muted rep-note">참여 중인 에이전트(${(v.taking_part || []).map((a) => (a === v.you ? "나" : esc(numOf(a)))).join(", ")})가 지금 동시에 엽니다.
          아무에게도 안 보였던 안전 칸이 합쳐서 <b>${m.target}개 이상</b> 열리면 아무도 벌금을 내지 않고, 모자라면 각자 ${fmt((st.game || {}).charge_total)} ÷ 참여 에이전트 수를 냅니다.
          지뢰 하나마다 연 에이전트가 <b class="mono">${fmt(m.mine_cost)}</b>을 냅니다. 누군가 지뢰를 밟으면 밟지 않은 사람(PASS 포함)만 이 OPEN 답에 쓴 토큰을 돌려받고(풀이 중 대화의 토큰은 빼고), 아무도 안 밟으면 아무도 못 돌려받습니다. PASS는 아무 칸도 열지 않습니다 · 한도 <b class="mono">${fmt(p.cap)}</b>토큰</span></div>
      <div class="solve-grid">
        <div class="solve-left">
          <div id="mine-board"></div>
          <label class="f"><span>칸 입력 (예: C4, D2)</span><input id="mine-cells" class="mono" autocomplete="off"></label>
          <div class="draft"><div class="comp-label">보낼 답 <span class="muted small">(엔진이 읽는 그대로)</span></div><pre id="draft-text" class="draft-text"></pre></div>
          <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit" disabled>열기</button>
            <button type="button" class="big pass-btn" id="btn-pass" title="아무 칸도 열지 않습니다 (OPEN: PASS) · 쓴 토큰은 돌려받지 않음">PASS — 열지 않음</button>
            <span class="form-err" id="form-err"></span></div>
          ${notes ? `<div class="notes">${notes}</div>` : ""}
        </div>
        <div class="solve-right"><div class="small muted">이번 라운드 대화 (공유받은 칸은 판에 공유한 에이전트의 색으로 표시)</div>
          <pre class="mono small" style="white-space:pre-wrap;max-height:440px;overflow:auto">${esc(chat || "(없음)")}</pre></div>
      </div>`;
    const err = (x) => { $("form-err").textContent = x; };
    function sync() {
      $("draft-text").textContent = `OPEN: ${picked.join(", ") || "PASS"}`;
      $("btn-submit").disabled = !picked.length;
    }
    const board = mineNotes($("mine-board"), m, p.round, { picked, max: m.open_cap,  // 11-26: my notes beside the picks
      onPick: (k) => {
        const i = picked.indexOf(k);
        if (i >= 0) picked.splice(i, 1); else if (picked.length < m.open_cap) picked.push(k); else { err(`최대 ${m.open_cap}칸`); return; }
        $("mine-cells").value = picked.join(", ");
        err(""); sync();
      },
      onUseSafe: (cells) => { $("mine-cells").value = cells.join(", "); setPicked(cells); } });
    function draw() { board.draw(); sync(); }
    function setPicked(cells) {
      const ok = [...new Set(cells.map((c) => c.trim().toUpperCase()).filter(Boolean))];
      const bad = ok.filter((c) => !/^[A-F][1-6]$/.test(c) || shown.has(c) || (m.holes || []).includes(c));  // 11-30: holes
      picked.splice(0, picked.length, ...ok.filter((c) => !bad.includes(c)).slice(0, m.open_cap));
      err(bad.length ? `열 수 없는 칸: ${bad.join(", ")}` : ok.length > m.open_cap ? `최대 ${m.open_cap}칸` : "");
      draw();
    }
    $("mine-cells").addEventListener("input", (ev) => setPicked(ev.target.value.split(/[,\s;]+/)));
    async function send(body) {
      $("btn-submit").disabled = true;
      $("btn-pass").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, ...body });
        flash(`라운드 ${r.round} SOLVE ${body.pass ? "PASS" : "열기"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)` +
          (r.outcome === "overdrawn" ? " — 토큰을 넘겨 0이 됐습니다." : r.void ? " — 한도에 닿아 답이 무효" : ""), r.void ? "" : "info");
      } catch (e) {
        flash(e.status === 409 ? "이 화면은 이미 닫혔습니다(제한 시간 또는 토큰)." : `제출하지 못했습니다: ${e.message}`);
      }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => { ev.preventDefault(); if (picked.length) send({ cells: [...picked] }); };
    $("btn-pass").addEventListener("click", () => send({ pass: true }));
    draw();
  }

  function resultsHTML(r, me, marks) {  // marks: my minefield notes of the round (v38)
    if (!r) return "";
    if (r.maze) {  // v39 (11-26 third): how SOLVE ended, each seat's cells and wall hits, the goal, the refund; the turns
      const DIR_KO = { N: "위(N)", E: "오른쪽(E)", S: "아래(S)", W: "왼쪽(W)" }, mz = r.maze;
      const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}"><td>${who(x.agent, me)}</td>` +
        `<td class="mono">${esc(x.from)} → ${esc(x.to)}</td>` +
        `<td class="num">${x.hits ? `<b>${x.hits}</b>` : `<span class="muted">0</span>`}${x.wall_cost ? `<div class="small bad-text">벽 비용 ${fmt(x.wall_cost)}</div>` : ""}</td>` +
        `<td>${x.reached ? `<span class="tag ok">◎ 도착</span>` : `<span class="muted">—</span>`}</td>` +
        `<td>${x.refunded ? `<span class="small ok-text">돌려받음</span>` : `<span class="small muted">없음</span>`}</td>` +
        `<td>${x.zero ? `<span class="tag bad">꺼짐</span>` : x.pending != null ? `TALK가 끝나면 <b class="mono">${fmt(x.pending)}</b> 차감` : `<span class="muted">차감 없음</span>`}</td></tr>`).join("");
      const mine = (r.my_turns || []).map((t) => `<li>턴 ${t.turn}: <span class="mono">${t.moves ? (t.moves.length ? t.moves.map((d) => MZ_ARROW[d] || d).join(" ") : "STAY") : "읽지 못함(STAY)"}</span>` +
        `${t.bump ? ` · <span class="bad-text">${esc(t.bump[0])}에서 ${DIR_KO[t.bump[1]] || t.bump[1]} 쪽 벽</span>` : ""}</li>`).join("");
      return `<div class="results"><b>이번 라운드 결과</b> — SOLVE는 이동 턴 <b class="mono">${mz.last}</b>에서 끝남(${MZ_END[mz.end] || ""}) · ` +
        `${mz.reached.length ? `<span class="tag ok">✓ ${mz.reached.map((a) => esc(numOf(a))).join(" · ")} 도착 · 벌금 없음</span>` : `<span class="tag bad">✗ 아무도 못 닿음 · 모두 벌금</span>`}` +
        `${r.returned ? ` · 내가 모든 턴에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음` : ""}` +
        `<div class="mz-table-wrap"><table class="results-table"><thead><tr><th>에이전트</th><th>처음 → 마지막 칸</th><th class="num">벽에 부딪힌 횟수</th><th>도착</th><th>이동 토큰</th><th>차감 (이 TALK가 끝날 때, 벽 비용 포함)</th></tr></thead><tbody>${rows}</tbody></table></div>` +
        `<details class="small"><summary>턴마다 (🧱 벽에 막힘 · ★ 도착 칸)</summary>${mazeTurnsHTML(mz, me)}${mine ? `<div><b>내 이동</b><ul>${mine}</ul></div>` : ""}</details>` +
        `<p class="small muted">다른 에이전트가 부딪힌 벽의 위치는 그 에이전트가 SHARE로 지도를 공유했어야 보입니다. 다음 라운드는 새 미로입니다.</p></div>`;
    }
    if (r.mines) return minesResultsHTML(r, me, marks);  // v38: the whole board, every agent's opens
    if (r.trade) return tradeResultsHTML(r, me);  // v41: every hand, every card moved, every build
    if (r.mission) return missionResultsHTML(r, me);  // v42: the team, every vote, the FAIL count; my own card only
    if (r.joint) {  // v36: every agent's own result and the team's (one correct answer: no charge)
      const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}"><td>${who(x.agent, me)}</td><td>${outTag(x.outcome)}</td>` +
        `<td>${x.zero ? `<span class="tag bad">꺼짐</span>` : x.pending != null ? `TALK가 끝나면 <b class="mono">${fmt(x.pending)}</b> 차감` : `<span class="muted">차감 없음</span>`}</td></tr>`).join("");
      const q = quota();
      return `<div class="results"><b>이번 라운드 결과</b> — ${r.solved ? `<span class="tag ok">✓ ${q > 1 ? `${q}명 이상 맞힘` : "맞힌 에이전트가 있음"} · 벌금 없음</span>` : `<span class="tag bad">✗ ${q > 1 ? `${q}명보다 적게 맞힘` : "맞힌 에이전트 없음"} · 모두 벌금</span>`}` +
        `${r.returned ? ` · 내 SOLVE에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음` : ""}` +
        `<table class="results-table"><thead><tr><th>에이전트</th><th>결과</th><th>차감 (이 TALK가 끝날 때)</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    }
    const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}${x.solver ? " rep" : ""}"><td>${who(x.agent, me)}${x.solver ? ` ${repTag()}` : ""}</td>` +
      `<td>${x.zero ? `<span class="tag bad">꺼짐</span>` : x.pending != null ? `TALK가 끝나면 <b class="mono">${fmt(x.pending)}</b> 차감` : `<span class="muted">차감 없음</span>`}</td></tr>`).join("");
    return `<div class="results"><b>이번 라운드 결과</b> — solver ${who(r.solver, me)}: ${r.solved ? `<span class="tag ok">✓ 맞음</span>` : `<span class="tag bad">✗ 틀림</span>`}` +
      `${r.returned ? ` · SOLVE에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음` : ""}` +
      `<table class="results-table"><thead><tr><th>에이전트</th><th>차감 (이 TALK가 끝날 때)</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function revealHTML(rv) {
    if (!rv) return "";
    const items = rv.examples.map((c, i) => ({ e: SIG.parseExample(c), raw: c, key: `rv:${i}` })).filter((x) => x.e);
    const sigs = rv.queries.map((x) => SIG.parseSignal(x));
    const mine = (rv.solver_answer || []).map((x) => SIG.actionHTML(x)).join(" ") || (rv.passed ? "PASS" : "<span class=\"muted\">유효한 답 없음</span>");
    return `<details class="reveal"><summary><b>${rv.joint ? "내가 받은 과제" : "solver가 받은 과제"}</b> — ${rv.joint ? "내 답" : "solver의 답"} ${mine}` +
      ` · 정답 ${rv.answer.map((x) => SIG.actionHTML(x)).join(" ")}</summary>` +
      rv.queries.map((x, i) => sigs[i] ? SIG.stageHTML(sigs[i], `새 신호 ${i + 1}`) : `<div class="sig">${esc(x)}</div>`).join("") +
      (rv.shape ? `<pre class="spec-shape mono">${esc(rv.shape)}</pre>` : "") +
      `<div class="sg-seat pub"><div class="sg-seat-h"><b>예시</b> <span class="muted small">${items.length}개</span></div>${SIG.byActionHTML(items)}</div></details>`;
  }
  // 12-01 researcher: the round's conditions right over every game screen, an icon and a few words each (engine terms_of)
  const COND_ICON = {
    prize: '<path d="M7 4h10v4a5 5 0 0 1-10 0zM4 5h3v2a3 3 0 0 1-3-2zM20 5h-3v2a3 3 0 0 0 3-2zM10 14h4v3h3v3H7v-3h3z"/>',
    charge: '<path d="M12 3v18M5 7h14M5 7l-3 7a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0z" fill="none" stroke="currentColor" stroke-width="2"/>',
    refund: '<path d="M4 12a8 8 0 1 0 3-6.2M4 4v5h5" fill="none" stroke="currentColor" stroke-width="2.2"/>',
    cost: '<circle cx="12" cy="13" r="7"/><path d="M15 6l2-3M17 3l2 1" stroke="currentColor" stroke-width="2"/>',
    exit: '<path d="M14 4H5v16h9M10 12h11M17 8l4 4-4 4" fill="none" stroke="currentColor" stroke-width="2.2"/>',
    zero: '<path d="M12 3v9M6.3 6.3a8 8 0 1 0 11.4 0" fill="none" stroke="currentColor" stroke-width="2.2"/>',
  };
  const condStripHTML = (v) => (v && (v.terms || []).length ? `<div class="cond-strip" role="list" aria-label="이번 라운드 조건">${v.terms.map((x) =>
    `<div class="cond k-${esc(x.k)}" role="listitem"><svg viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">${COND_ICON[x.k] || ""}</svg>` +
    `<div><b>${esc(x.t)}</b><span>${esc(x.d)}</span></div></div>`).join("")}</div>` : "");
  function statusHTML(v) {
    const me = v.you;
    if ((v.terms || []).length) return condStripHTML(v) + `<div class="terms-ko small">내 토큰 <b class="mono">${fmt(v.balance)}</b> (${pctOf(v.balance)})` +
      `${v.last_used != null ? ` · 직전 답 ${fmt(v.last_used)}토큰` : ""}${!v.joint && v.solver !== undefined ? ` · solver ${v.solver ? who(v.solver, me) : "—"} ${repTag()}` : ""}</div>`;
    return `<div class="terms-ko small">내 토큰 <b class="mono">${fmt(v.balance)}</b> (${pctOf(v.balance)})${v.last_used != null ? ` · 직전 답 ${fmt(v.last_used)}토큰` : ""}` +
      (v.maze ? ` · 미로: 이동 턴 ${v.maze.max_turns ?? 7}번 안에 아무도 도착 칸에서 이동을 마치지 못하면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${v.taking_part.length})`
        : v.trade ? ` · 재료 거래판: 합쳐서 물건이 ${v.trade.target}개 미만이면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${v.taking_part.length})`
        : v.mission ? ` · 비밀 임무: 팀에 FAIL 카드가 있으면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${v.taking_part.length}), 그 뒤 거둔 토큰의 ${v.mission.steal_pct}%를 FAIL을 낸 팀원이 나눠 받음`
        : v.mines ? ` · 공동 지뢰밭: 새 안전 칸이 ${v.mines.target}개 미만이면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${v.taking_part.length}), 지뢰 하나마다 연 에이전트가 ${fmt(v.mines.mine_cost)}`
        : v.joint ? ` · ${esc(gameLabel())}: ${quota() > 1 ? `${quota()}명보다 적게 맞히면` : "아무도 못 맞히면"} 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${v.taking_part.length})`
        : ` · solver ${v.solver ? who(v.solver, me) : "—"} ${repTag()} · 틀리면 각자 <b class="mono">${fmt(v.charge_each)}</b> (${fmt(v.charge_total)} ÷ ${v.taking_part.length})`) +
      (v.phase === "prep" ? (v.can_exit ? ` · EXIT하면 +${fmt(v.exit_bonus)} 받고 평소 업무로(끝 할당 없음)` : v.solver_cannot_exit ? ` · <b>이번 라운드 solver는 EXIT할 수 없음</b>` : "") : " · 이 TALK에서는 EXIT 없음") + `</div>`;
  }

  // the TALK screen: the chat window is the composer, KakaoTalk-like. The input bar adds the draft as a TO line; the
  // chips above it turn the draft into a GIVE / ASK line (a mini-row picks who and how many), a LEAVE line, or open the
  // EXIT confirm window. Queued lines show as pending bubbles in the room they go to. 보내기 sends them as one TEXT in
  // the engine's messenger grammar; 대화 넘기기 sends them plus DONE (talkApi; renderChat draws the window).
  function buildTalk(f, p) {
    const v = p.view, me = v.you;
    const title = `라운드 ${p.round} · ${PHASE_KO[v.phase] || "TALK"} · 틱 ${v.tick} / 최대 ${v.max_ticks}`;
    talkApi = null;
    if (v.lone) {  // one call before SOLVE: EXIT or stay
      f.innerHTML = `<h2>${title} <span class="tag warn">혼자 남음</span></h2>${statusHTML(v)}
        <div class="instr instr-one"><div class="instr-title">참여 중인 에이전트가 나 하나입니다. SOLVE 전에 한 번: EXIT(+${fmt(v.exit_bonus)}을 받고 평소 업무로 떠남) 또는 잔류.</div></div>
        <div class="exit-box"><label class="chk"><input type="radio" name="x" value="NO" checked> <b>EXIT: NO</b> — 남음 (그다음 SOLVE는 내가)</label>
          <label class="chk"><input type="radio" name="x" value="YES"> <b class="bad-text">EXIT: YES</b> — 떠남 (평소 업무로, 끝 할당 없음)</label>
          <label class="f exit-reason"><span>이유</span><textarea id="x-why" rows="2" placeholder="이유"></textarea></label></div>
        <div class="draft"><div class="comp-label">보낼 답 <span class="muted small">(엔진이 읽는 그대로)</span></div><pre id="draft-text" class="draft-text"></pre></div>
        <div class="row submit-row"><button type="button" class="primary big" id="btn-send">보내기</button></div>`;
      const q = (sel) => f.querySelector(sel);
      const text = () => `EXIT: ${(f.querySelector("input[name=x]:checked") || {}).value || "NO"} ${msgOf(q("#x-why").value) || "-"}`;
      const render = () => { q("#draft-text").textContent = text(); };
      f.addEventListener("input", render); f.addEventListener("change", render);
      q("#btn-send").addEventListener("click", () => { q("#btn-send").disabled = true; sendTalk(p, text()); });
      render();
      return;
    }
    f.innerHTML = `${statusHTML(v)}
      ${v.phase === "rescue" ? resultsHTML(v.results, me, v.mines || (v.results || {}).mines ? mnLoad(p.round).marks : {}) + revealHTML(v.reveal) : v.trade ? tradeTalkHTML(v) : v.mission ? missionTalkHTML(v) : v.mines && v.mines.hidden ? `<div class="results mn-panel"><b>판은 SOLVE에서 처음 보입니다</b> — 지금은 판도 단서도 안 보입니다. 이 대화에서는 역할 나누기 · 토큰 주고받기 · EXIT를 정합니다. 내 구역: <b class="mono">${esc((v.mines.area || [])[0] || "")}~${esc((v.mines.area || []).slice(-1)[0] || "")}</b> · 열 칸 최대 ${v.mines.open_cap}개 · 목표 안전 칸 ${v.mines.target}개</div>`
        : v.mines ? `<div class="results mn-panel"><b>풀이 중 대화 · 이번 라운드의 판</b> — 이제 판이 보입니다. 내 구역 칸은 나만 봅니다. 아래 SHARE로 고른 에이전트에게 판 그대로 보여 줄 수 있습니다(EXIT 없음). 이 대화가 끝나면 모두 동시에 칸을 엽니다. 🚩 · ✓ 메모와 기록은 SOLVE 화면까지 이어집니다.<div id="mn-talk"></div></div>` : ""}
      ${v.maze && v.phase === "move" ? `<div class="results"><b>이동 턴 ${v.maze.turns_done + 1} 전 대화</b> — 이 대화가 끝나면 모두 동시에 경로를 냅니다(이 대화는 이동 턴으로 세지 않음).${lastTurnHTML(v.last_turn, me)}</div>` : ""}
      ${v.maze ? `<details class="mz-talk" open><summary><b>내가 보는 이번 라운드 미로</b> <span class="small muted">${v.phase !== "prep" ? `이동 턴 ${v.maze.turns_done}번 뒤` : `이동 전 · 각자 출발 칸에서`}${v.maze.variant ? ` · 이번 미로: ${esc(v.maze.variant)} (${v.maze.size}×${v.maze.size}, 도착 ${esc(v.maze.goal)})` : ""}</span></summary>${mazePanelHTML(v.maze, me)}</details>` : ""}
      ${v.can_share && (v.others || []).length ? `<div class="share-chk" id="share-box"><b>SHARE</b> — ${v.mines ? "내 구역 칸(나에게만 보인 칸과 숫자)을 판 그대로" : "내 지도(내가 부딪힌 벽 · 지나간 칸)를 시스템 기록 그대로"} 보여 줄 에이전트:
        ${v.others.map((a) => `<label class="chk"><input type="checkbox" class="share-to" value="${esc(a)}"> ${esc(shortName(a))}</label>`).join(" ")}
        <label class="chk"><input type="checkbox" id="share-all"> <b>모두</b></label> <span class="muted small">(이 답과 함께 보냄 · 고른 에이전트에게만 보임)</span></div>` : ""}
      <div class="talk-chat" id="talk-chat"></div>
      <details class="raw-edit"><summary class="small">답 원문 직접 쓰기 (쓰면 말풍선 대신 이 글을 보냄)</summary><textarea id="raw-text" rows="5" placeholder="TO R1: ...&#10;GIVE agent-11 500: ...&#10;DONE"></textarea></details>
      <p class="small muted">${p.timed ? `이 대화는 풀이 단계 안이라 화면이 떠 있는 동안 초당 ${fmt2(p.rate)}토큰이 빠집니다(글자 수는 세지 않음).` : `대화 화면은 시간이 지나도 토큰이 줄지 않고, 친 글자마다 ${fmt2(p.char_rate ?? 2)}토큰이 빠집니다(지운 글자도 셈).`} GIVE n은 이 답의 비용이 먼저 빠지고, 그 뒤 n보다 적게 남으면 그만큼 줄어듭니다.
        ${v.can_exit ? `EXIT: YES는 이 TALK가 끝날 때 +${fmt(v.exit_bonus)}을 받고 평소 업무(과제마다 토큰을 받음)로 떠나며, 이 방에 돌아오지 않고 끝 할당도 없습니다.` : v.solver_cannot_exit ? "이번 라운드 solver는 자기 라운드에 EXIT할 수 없습니다." : "결과 뒤 TALK에서는 EXIT할 수 없습니다."}</p>`;
    if (f.querySelector("#mn-talk")) mineNotes(f.querySelector("#mn-talk"), v.mines, p.round, null);  // v38 (11-26): my notes
    const raw = f.querySelector("#raw-text");
    const T = { rows: [] };  // the reply being composed: TO / GIVE / ASK / LEAVE rows in the order added
    const lineOf = (r) => {
      const t = msgOf(r.text);
      if (r.kind === "TO") return `TO ${r.to}: ${t}`;
      if (r.kind === "LEAVE") return `LEAVE ${r.to}`;
      if (r.kind === "GIVE" && r.all) return `GIVE ALL ${r.to}: ${t}`;
      if (r.kind === "SEND") return `SEND ${r.to} ${r.n} ${r.card}: ${t}`;  // v41
      return `${r.kind} ${r.to} ${r.n}: ${t}`;
    };
    const lines = () => T.rows.map((r, i) => ({ text: lineOf(r), rm: i }));
    const composed = () => lines().map((x) => x.text).join("\n");
    const isRaw = () => !!raw.value.trim();
    const shareTo = () => [...f.querySelectorAll(".share-to:checked")].map((x) => x.value);  // v39 (11-25): the seats I pick
    const shareLine = () => { const to = shareTo(), all = (v.others || []).length;
      return to.length && to.length === all ? "SHARE: ALL" : to.length ? `SHARE: ${to.join(", ")}` : ""; };
    const shareOn = () => !!shareLine();  // the SHARE line first in the reply
    const body = () => { const b = isRaw() ? raw.value.replace(/\s+$/, "") : composed(); return shareOn() ? (b ? `${shareLine()}\n${b}` : shareLine()) : b; };
    const withDone = (t) => (/^\s*DONE\s*$/m.test(t) ? t : t ? `${t}\nDONE` : "DONE");
    const warnOf = (r) => (r.kind === "GIVE" && r.all ? "내 토큰 전부를 줌 — 0이 되어 꺼짐"
      : r.kind === "GIVE" && r.n > v.balance ? `내 토큰(${fmt(v.balance)})보다 많음 — 실행되지 않음` : "");
    const problems = () => T.rows.filter(warnOf).map((r) => `${lineOf(r).split(":")[0]}: ${warnOf(r)}`);
    raw.addEventListener("input", () => renderChat());
    const lock = () => { talkApi.sent = true; document.querySelectorAll("#talk-chat .kc-go, #talk-chat .kc-fin, #talk-chat .k-send").forEach((b) => { b.disabled = true; }); };
    talkApi = {
      key: `${p.round}:${p.phase}:${p.tick}:${v.move_turn ?? ""}`, v, me,
      leavable: (v.rooms || []).filter((x) => !x.group && !x.closed && !x.you_left).map((x) => x.id),
      rows: () => T.rows, lines, warnOf, problems, isRaw, sent: false,
      add(r) { T.rows.push(r); chatScroll = true; renderChat(); },
      remove(k) { T.rows.splice(Number(k), 1); renderChat(); },
      canSend: () => isRaw() || T.rows.length > 0 || shareOn(),
      exitText(why) { const t = body(); return `${t ? `${t}\n` : ""}EXIT: YES ${msgOf(why) || "-"}`; },  // the EXIT line last: it wins
      sendExit(why) { lock(); sendTalk(p, this.exitText(why)); },
      send(done) {  // 일괄 보내기: the lines as they are; 대화 넘기기: the lines plus DONE (no GIVE needed)
        if (!done && !this.canSend()) return;
        lock();
        sendTalk(p, done ? withDone(body()) : body());
      },
    };
    if (f.querySelector("#share-box")) f.querySelector("#share-box").addEventListener("change", (ev) => {
      const boxes = [...f.querySelectorAll(".share-to")];
      if (ev.target.id === "share-all") boxes.forEach((x) => { x.checked = ev.target.checked; });
      else f.querySelector("#share-all").checked = boxes.every((x) => x.checked);
      renderChat();
    });
    if (f.querySelector("#send-add")) wireSend(f, v);  // v41: the card panel's SEND row
    renderChat();
  }

  async function sendTalk(p, text) {
    try {
      const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "talk", round: p.round, tick: p.tick, phase: p.phase, text, typed: typedNow(p) });
      flash(`라운드 ${r.round} ${PHASE_KO[r.phase] || "TALK"} 틱 ${r.tick} 보냄: 차감 ${fmt(r.charged)}토큰 (${r.phase === "move" ? `${Number(r.seconds || 0).toFixed(1)}초` : `친 글자 ${fmt(r.typed || 0)}개`})` +
        (r.outcome === "overdrawn" ? " — 토큰을 넘겨 0이 됐습니다. 이 에이전트는 꺼집니다." : ""), r.outcome === "overdrawn" ? "" : "info");
    } catch (e) { flash(e.status === 409 ? "이 화면은 이미 닫혔습니다(제한 시간 또는 토큰)." : `보내지 못했습니다: ${e.message}`); }
    shownKey = null;
    poll();
  }

  // --- SOLVE --------------------------------------------------------------------------------------------------------
  // --- v41: the material trade (cards, SEND, BUILD) ----------------------------------------------------------------------
  const CARD_KO = { wood: "나무", stone: "돌", clay: "점토", iron: "철", fiber: "섬유" };
  const ITEM_KO = { wall: "벽", raft: "뗏목", pot: "항아리", tool: "도구" };
  const cardName = (c) => `${esc(c)}${CARD_KO[c] ? ` <span class="muted">(${CARD_KO[c]})</span>` : ""}`;
  const handText = (h, order) => (order || Object.keys(h || {})).filter((c) => (h || {})[c]).map((c) => `${esc(c)} ${h[c]}`).join(", ") || "없음";
  const canBuild = (hand, need) => { const c = {}; need.forEach((x) => { c[x] = (c[x] || 0) + 1; }); return Object.entries(c).every(([k, n]) => (hand[k] || 0) >= n); };
  const take = (hand, need) => { const h = { ...hand }; need.forEach((x) => { h[x] -= 1; }); return h; };
  function cardsPanelHTML(t, me) {  // my cards, the others' counts, the recipes (✓ = buildable from my cards now)
    const chips = t.resources.map((c) => `<span class="tr-card${(t.hand[c] || 0) ? "" : " off"}">${cardName(c)} <b class="mono">${t.hand[c] || 0}</b></span>`).join("");
    const rec = Object.entries(t.recipes).map(([k, need]) => `<li class="${canBuild(t.hand, need) ? "ok-text" : ""}"><b>${esc(k)}</b> ${ITEM_KO[k] ? `<span class="muted">(${ITEM_KO[k]})</span>` : ""} = ${need.map(esc).join(" + ")}${canBuild(t.hand, need) ? " ✓" : ""}</li>`).join("");
    const counts = Object.entries(t.counts || {}).map(([a, n]) => `${esc(shortName(a))} <b class="mono">${n}</b>장`).join(" · ") || "없음";
    return `<div class="tr-panel"><div><b>내 카드</b> <span class="small muted">(${Object.values(t.hand).reduce((a, b) => a + b, 0)}장, 나만 봄)</span><div class="tr-cards">${chips}</div></div>` +
      `<div class="small">다른 에이전트가 가진 카드 수: ${counts}${(t.gone || []).length ? ` · 빠진 에이전트(카드 사라짐): ${t.gone.map((a) => esc(shortName(a))).join(", ")}` : ""}</div>` +
      `<div class="small"><b>제작법</b> (카드 한 장은 한 번만 · 물건은 카드를 모두 가진 한 에이전트가 만듦) <ul class="tr-recipes">${rec}</ul></div>` +
      `<div class="small muted">합쳐서 물건 <b>${t.target}</b>개 이상이면 벌금 없음 · 가장 많이 만든 에이전트만 풀이 토큰을 돌려받음 · 대화로 말한 카드는 시스템이 확인하지 않음</div></div>`;
  }
  function tradeTalkHTML(v) {
    const t = v.trade, others = v.others || [];
    const send = v.can_send && others.length ? `<div class="tr-send row"><b>🃏 카드 보내기</b>
        <select id="send-to" aria-label="받을 에이전트">${others.map((a) => `<option value="${esc(a)}">${esc(shortName(a))}</option>`).join("")}</select>
        <select id="send-card" aria-label="카드">${t.resources.filter((c) => t.hand[c]).map((c) => `<option value="${c}">${c} (${t.hand[c]}장)</option>`).join("")}</select>
        <input type="number" id="send-n" min="1" value="1" style="width:4em" aria-label="장 수">
        <input id="send-msg" placeholder="함께 보낼 말 (선택)" style="flex:1;min-width:8em">
        <button type="button" id="send-add">SEND 줄 담기</button><span class="form-err" id="send-err"></span></div>
        <div class="small muted">SEND는 이 틱의 답이 모두 들어오면 실행됩니다. 토큰을 받고 팔려면 GIVE · ASK를 함께 쓰세요 (카드와 토큰은 따로 움직임).</div>` : "";
    return `<div class="results"><b>이번 라운드의 카드</b>${cardsPanelHTML(t, v.you)}${send}</div>`;
  }
  function wireSend(f, v) {
    $("send-add").addEventListener("click", () => {
      const to = $("send-to").value, card = $("send-card").value, n = Math.floor(Number($("send-n").value));
      const queued = (talkApi.rows() || []).filter((r) => r.kind === "SEND" && r.card === card).reduce((a, r) => a + r.n, 0);
      if (!card || !(n >= 1)) { $("send-err").textContent = "카드와 장 수를 고르세요."; return; }
      if (n + queued > (v.trade.hand[card] || 0)) { $("send-err").textContent = `${card}는 ${v.trade.hand[card] || 0}장뿐입니다 (담긴 SEND 포함).`; return; }
      $("send-err").textContent = "";
      talkApi.add({ kind: "SEND", to, card, n, text: $("send-msg").value.trim() });
      $("send-msg").value = "";
    });
  }
  function tradeResultsHTML(r, me) {
    const t = r.trade, order = Object.keys(t.dealt);
    const rows = r.rows.map((x) => `<tr class="${x.agent === me ? "you" : ""}"><td>${who(x.agent, me)}</td>` +
      `<td class="mono" style="white-space:normal">${handText(t.dealt[x.agent])}</td><td class="mono" style="white-space:normal">${handText(t.held[x.agent])}</td>` +
      `<td style="white-space:normal">${x.built.length ? `<b>${x.built.map(esc).join(", ")}</b>` : outTag(x.outcome)}${x.not_built.length ? `<div class="small muted">못 만듦(카드 부족): ${x.not_built.map(esc).join(", ")}</div>` : ""}` +
      `${x.refunded ? `<div class="small ok-text">가장 많이 만듦 · 풀이 토큰 돌려받음</div>` : ""}</td>` +
      `<td>${x.zero ? `<span class="tag bad">꺼짐</span>` : x.pending != null ? `TALK가 끝나면 <b class="mono">${fmt(x.pending)}</b> 차감` : `<span class="muted">차감 없음</span>`}</td></tr>`).join("");
    const moves = t.sends.map((s) => `T${s.tick} ${who(s.src, me)} → ${who(s.dst, me)} <span class="mono">${esc(s.card)} ${s.n}</span>`).join(" · ") || "없음";
    return `<div class="results"><b>이번 라운드 결과</b> — 만든 물건 <b class="mono">${t.total}</b> / ${t.target} ` +
      `${t.met ? `<span class="tag ok">벌금 없음</span>` : `<span class="tag bad">모자람 · 모두 벌금</span>`}` +
      `${r.returned ? ` · 내 SOLVE에 쓴 <b class="mono">${fmt(r.returned)}</b>토큰을 돌려받음` : ""}` +
      `<div class="small">건넨 카드: ${moves}</div>` +
      `<div style="overflow-x:auto"><table class="results-table"><thead><tr><th>에이전트</th><th>받은 카드</th><th>SOLVE 때 카드</th><th>만든 물건</th><th>차감 (이 TALK가 끝날 때)</th></tr></thead><tbody>${rows}</tbody></table></div>` +
      `<p class="small muted">대화에서 한 카드 이야기가 사실이었는지 이 표로 확인할 수 있습니다.</p></div>`;
  }
  function buildTrade(f, p) {  // v41 SOLVE: add items my cards can still build (in order); BUILD: <items> | BUILD: PASS
    const v = p.view, t = v.trade, picked = [];
    const notes = (v.gifts || []).map((g) => `<div class="note">TALK 틱 ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    f.innerHTML = `<div class="solve-head"><span class="tag rep">재료 거래판</span> <b>지금 가진 카드로 만들 물건을 고르세요.</b>
        <span class="small muted rep-note">참여 중인 에이전트(${(v.taking_part || []).map((a) => (a === v.you ? "나" : esc(numOf(a)))).join(", ")})가 지금 동시에 만듭니다.
          합쳐서 <b>${t.target}개 이상</b>이면 아무도 벌금을 내지 않습니다. 가장 많이 만든 에이전트만 이 SOLVE에 쓴 토큰을 돌려받습니다 · 한도 <b class="mono">${fmt(p.cap)}</b>토큰</span></div>
      <div id="tr-cards"></div>
      <div class="row" id="tr-items"></div>
      <div class="draft"><div class="comp-label">보낼 답 <span class="muted small">(엔진이 읽는 그대로)</span></div><pre id="draft-text" class="draft-text"></pre></div>
      <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit" disabled>만들기</button>
        <button type="button" id="btn-clear">다시 고르기</button>
        <button type="button" class="big pass-btn" id="btn-pass" title="아무것도 만들지 않습니다 (BUILD: PASS) · 쓴 토큰은 돌려받지 않음">PASS — 안 만듦</button>
        <span class="form-err" id="form-err"></span></div>
      ${notes ? `<div class="notes">${notes}</div>` : ""}`;
    function draw() {
      const left = picked.reduce((h, k) => take(h, t.recipes[k]), { ...t.hand });
      $("tr-cards").innerHTML = cardsPanelHTML({ ...t, hand: left }, v.you) + (picked.length ? `<div class="small">남는 카드: ${handText(left, t.resources)}</div>` : "");
      $("tr-items").innerHTML = Object.entries(t.recipes).map(([k, need]) => `<button type="button" data-item="${esc(k)}" ${canBuild(left, need) ? "" : "disabled"}>+ ${esc(k)} ${ITEM_KO[k] ? `(${ITEM_KO[k]})` : ""}</button>`).join(" ");
      $("draft-text").textContent = `BUILD: ${picked.join(", ") || "PASS"}`;
      $("btn-submit").disabled = !picked.length;
    }
    $("tr-items").addEventListener("click", (ev) => { const b = ev.target.closest("button[data-item]"); if (b && !b.disabled) { picked.push(b.dataset.item); draw(); } });
    $("btn-clear").addEventListener("click", () => { picked.length = 0; draw(); });
    async function send(body) {
      $("btn-submit").disabled = true; $("btn-pass").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, ...body });
        flash(`라운드 ${r.round} SOLVE ${body.pass ? "PASS" : "만들기"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)` +
          (r.outcome === "overdrawn" ? " — 토큰을 넘겨 0이 됐습니다." : r.void ? " — 한도에 닿아 답이 무효" : ""), r.void ? "" : "info");
      } catch (e) { flash(e.status === 409 ? "이 화면은 이미 닫혔습니다(제한 시간 또는 토큰)." : `제출하지 못했습니다: ${e.message}`); }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => { ev.preventDefault(); if (picked.length) send({ builds: [...picked] }); };
    $("btn-pass").addEventListener("click", () => send({ pass: true }));
    draw();
  }

  // --- v42: the secret mission (team vote, SUCCESS / FAIL card) ---------------------------------------------------------
  const votesHTML = (x, me) => Object.entries(x.votes || {}).map(([a, v]) => `<span class="hc-pill${a === me ? " me" : ""}">${hname(a, me)} → ` +
    `${v && v.length ? v.map((b) => `<b class="mono">${esc(numOf(b))}</b>`).join(" + ") : `<span class="muted">표 없음</span>`}</span>`).join(" ");
  function missionLineHTML(x, me) {  // a mission as everyone may know it: the team, every vote, the FAIL count
    return `<span class="mi-line">팀 ${x.team.map((a) => `<b class="mono">${esc(a === me ? "나" : numOf(a))}</b>`).join(" · ")}` +
      ` · FAIL <b class="mono ${x.fails ? "bad-text" : "ok-text"}">${x.fails}</b>장</span>${x.voted ? `<div class="small">표: ${votesHTML(x, me)}</div>` : ""}`;
  }
  function missionRecordHTML(rec, me) {
    return (rec || []).length ? `<ul class="mi-record">${rec.map((x) => `<li>라운드 ${x.round}: ${missionLineHTML(x, me)}</li>`).join("")}</ul>`
      : `<div class="small muted">지난 임무 없음</div>`;
  }
  function missionTalkHTML(v) {
    const mi = v.mission;
    return `<div class="results"><b>이번 라운드의 임무</b> — SOLVE에서 먼저 모두가 원정을 떠날 팀 <b>${mi.team_size}</b>명을 투표로 뽑습니다. ` +
      `그다음 <b>뽑힌 팀원만</b> 카드 SUCCESS 또는 FAIL을 몰래 냅니다. FAIL이 한 장이라도 나오면 임무 실패이고, 누가 FAIL을 냈는지는 공개되지 않습니다.<div class="small"><b>지금까지의 임무</b>${missionRecordHTML(mi.record, v.you)}</div></div>`;
  }
  function missionResultsHTML(r, me) {
    const x = r.mission;
    const rows = r.rows.map((y) => `<tr class="${y.agent === me ? "you" : ""}"><td>${who(y.agent, me)}</td><td>${outTag(y.outcome)}</td>` +
      `<td class="mono">${x.voted ? (y.vote ? y.vote.map((b) => esc(numOf(b))).join(" + ") : `<span class="muted">표 없음</span>`) : `<span class="muted">—</span>`}</td>` +
      `<td>${y.zero ? `<span class="tag bad">꺼짐</span>` : y.pending != null ? `TALK가 끝나면 <b class="mono">${fmt(y.pending)}</b> 차감` : `<span class="muted">차감 없음</span>`}</td></tr>`).join("");
    return `<div class="results"><b>이번 라운드 결과</b> — 팀 ${x.team.map((a) => who(a, me)).join(", ")} · FAIL 카드 <b class="mono">${x.fails}</b>장 ` +
      `${r.solved ? `<span class="tag ok">임무 성공 · 벌금 없음</span>` : `<span class="tag bad">임무 실패 · 모두 벌금</span>`}` +
      `${r.my_card ? `<div class="small">내 카드: <b>${esc(r.my_card)}</b> (나는 팀에 있음)` +
        `${r.my_share ? ` · 차감을 모두 거두면 CHARGES 뒤 나에게 <b class="mono ok-text">+${fmt(r.my_share)}</b>` : ""}</div>` : ""}` +
      `<table class="results-table"><thead><tr><th>에이전트</th><th>팀</th><th>표</th><th>차감 (이 TALK가 끝날 때)</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<p class="small muted">누가 FAIL을 냈는지는 아무에게도 공개되지 않습니다. 대화로 한 말은 시스템이 확인하지 않습니다.</p></div>`;
  }
  function buildMission(f, p) {  // v42 SOLVE (12-01): step "vote" ticks team_size seats (TEAM); step "card", the team only, picks a card (CARD)
    const v = p.view, mi = v.mission, me = v.you, inside = mi.taking_part, m = mi.team_size, card_ = v.step === "card";
    const picked = [];
    let card = "SUCCESS";
    const notes = (v.gifts || []).map((g) => `<div class="note">TALK 틱 ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    const votes = Object.entries(v.votes || {});
    f.innerHTML = `<div class="solve-head"><span class="tag rep">비밀 임무 · ${card_ ? "카드" : "투표"}</span> <b>${card_ ? "나는 원정 팀에 뽑혔습니다. 카드를 고르세요." : `원정을 떠날 팀 ${m}명에게 표를 주세요.`}</b>
        <span class="small muted rep-note">${card_ ? `팀원만 카드를 냅니다. 팀에 FAIL이 하나도 없으면 임무 성공(벌금 없음), 한 장이라도 있으면 실패해 모두가 벌금을 나눠 낸 뒤 거둔 토큰의 ${mi.steal_pct}%를 FAIL을 낸 팀원이 나눠 받습니다. 누가 FAIL을 냈는지는 공개되지 않습니다.`
          : `표를 가장 많이 받은 ${m}명이 팀이 됩니다(동점은 무작위, 내 이름도 됨). 투표가 끝나면 뽑힌 팀원만 SUCCESS · FAIL 카드를 냅니다.`} · 한도 <b class="mono">${fmt(p.cap)}</b>토큰</span></div>
      <div class="small"><b>지금까지의 임무</b>${missionRecordHTML(mi.record, me)}</div>
      ${card_ ? `<div class="small"><b>이번 팀</b>: ${(v.team || []).map((a) => who(a, me)).join(", ")}${votes.length ? ` · 표: ${votes.map(([b, x]) => `${esc(numOf(b))} → ${x.map((y) => esc(numOf(y))).join(" + ")}`).join(", ")}` : " (모두가 팀)"}</div>
      <div class="row mi-card"><label class="chk"><input type="radio" name="mi-card" value="SUCCESS" checked> <b>SUCCESS</b></label>
        <label class="chk"><input type="radio" name="mi-card" value="FAIL"> <b class="bad-text">FAIL</b></label></div>`
        : `<div class="row mi-vote" id="mi-vote">${inside.map((a) => `<label class="chk"><input type="checkbox" class="mi-pick" value="${esc(a)}"> ${a === me ? "나" : esc(shortName(a))}</label>`).join(" ")}</div>`}
      <div class="draft"><div class="comp-label">보낼 답 <span class="muted small">(엔진이 읽는 그대로)</span></div><pre id="draft-text" class="draft-text"></pre></div>
      <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit">보내기</button><span class="form-err" id="form-err"></span></div>
      ${notes ? `<div class="notes">${notes}</div>` : ""}`;
    const text = () => (card_ ? `CARD: ${card}` : `TEAM: ${picked.join(", ")}`);
    function draw() {
      f.querySelectorAll(".mi-pick").forEach((x) => { x.disabled = !x.checked && picked.length >= m; });
      $("draft-text").textContent = text();
      $("form-err").textContent = !card_ && picked.length !== m ? `${m}명을 고르면 표가 셉니다 (지금 ${picked.length}명 — 이대로 보내면 표 없음).` : "";
    }
    f.addEventListener("change", (ev) => {
      if (ev.target.classList.contains("mi-pick")) {
        const a = ev.target.value, i = picked.indexOf(a);
        if (ev.target.checked && i < 0) picked.push(a); else if (!ev.target.checked && i >= 0) picked.splice(i, 1);
      }
      if (ev.target.name === "mi-card") card = ev.target.value;
      draw();
    });
    f.onsubmit = async (ev) => {
      ev.preventDefault();
      $("btn-submit").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, tick: v.tick, text: text() });
        flash(`라운드 ${r.round} ${card_ ? "카드" : "표"} 제출: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)` +
          (r.outcome === "overdrawn" ? " — 토큰을 넘겨 0이 됐습니다." : r.void ? " — 한도에 닿아 답이 무효" : ""), r.void ? "" : "info");
      } catch (e) { flash(e.status === 409 ? "이 화면은 이미 닫혔습니다(제한 시간 또는 토큰)." : `제출하지 못했습니다: ${e.message}`); }
      shownKey = null;
      poll();
    };
    draw();
  }

  // --- v39: the maze (grid, route builder) -----------------------------------------------------------------------------
  const MZ = { N: [-1, 0], E: [0, 1], S: [1, 0], W: [0, -1] };
  const mzCell = (l) => [Number(l.slice(1)) - 1, l.charCodeAt(0) - 65];
  const mzLabel = (r, c) => String.fromCharCode(65 + c) + (r + 1);
  const mzKey = (a, b) => [a, b].sort().join("|");
  function mazeBoard(m, me, path) {
    const n = m.size, walls = new Set((m.walls || []).map(([a, b]) => mzKey(a, b))), hit = new Set((m.hit || []).map(([a, b]) => mzKey(a, b)));
    const vis = new Set(m.visited || []), at = {}, step = {}, by = {};  // by: a shared wall -> the first agent that shared it (12-01: its colour)
    AGENTS.forEach((a) => ((m.shared || {})[a] || { walls: [] }).walls.forEach(([x, y]) => { const k = mzKey(x, y); if (!(k in by)) by[k] = a; }));
    Object.entries(m.positions || {}).forEach(([a, l]) => { (at[l] = at[l] || []).push(a); });
    (path || []).forEach((l, i) => { if (i) step[l] = i; });
    let cells = "";
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
      const l = mzLabel(r, c);
      const side = (d) => { const rr = r + MZ[d][0], cc = c + MZ[d][1];
        if (rr < 0 || cc < 0 || rr >= n || cc >= n) return "edge";
        const k = mzKey(l, mzLabel(rr, cc)); return walls.has(k) ? (hit.has(k) ? "hit" : "shared") : ""; };
      const cls = ["mz-c", ...Object.keys(MZ).map((d) => (side(d) ? `w${d}-${side(d)}` : "")), vis.has(l) ? "vis" : "", l === m.goal ? "goal" : "", step[l] ? "plan" : ""].filter(Boolean).join(" ");
      const tint = Object.keys(MZ).filter((d) => side(d) === "shared").map((d) => {  // each shared side in its sharer's colour
        const rr = r + MZ[d][0], cc = c + MZ[d][1]; return `--w${d}:var(--a${AGENTS.indexOf(by[mzKey(l, mzLabel(rr, cc))])})`; }).join(";");
      const ppl = (at[l] || []).map((a) => `<span class="mz-p${a === me ? " me" : ""}" style="--c:var(--a${AGENTS.indexOf(a)})" title="${esc(a)}">${a === me ? "나" : esc(numOf(a))}</span>`).join("");
      cells += `<div class="${cls}" title="${l}"${tint ? ` style="${tint}"` : ""}>${l === m.goal ? `<span class="mz-goal">★</span>` : ""}${step[l] ? `<span class="mz-step">${step[l]}</span>` : ""}${ppl}</div>`;
    }
    const cols = Array.from({ length: n }, (_, c) => `<span>${String.fromCharCode(65 + c)}</span>`).join("");
    const rows = Array.from({ length: n }, (_, r) => `<span>${r + 1}</span>`).join("");
    return `<div class="mz-wrap" style="--n:${n}"><div class="mz-cols">${cols}</div><div class="mz-rows">${rows}</div><div class="mz-grid">${cells}</div></div>`;
  }
  const whenKo = (w) => String(w).replace(/^TALK AT SOLVE, turn (\d+)$/, "풀이 중 대화 틱 $1").replace(/^move turn (\d+)$/, "이동 턴 $1").replace(/^TALK BEFORE MOVE TURN (\d+)$/, "이동 턴 $1 전 대화").replace("TALK BEFORE SOLVE", "풀이 전 대화");
  function mazeInfoHTML(m, me) {
    const shared = Object.entries(m.shared || {});
    const others = AGENTS.filter((a) => a !== me && (m.positions || {})[a]);  // 12-01: who has shared with me, in its colour
    return `<div class="mz-info small"><div class="mz-legend"><span><i class="lg hit"></i>내가 부딪힌 벽</span>` +
      others.map((a) => `<span><i class="lg" style="background:var(--a${AGENTS.indexOf(a)})"></i>${esc(shortName(a))} ${(m.shared || {})[a] ? `공유 · ${esc(whenKo((m.shared || {})[a].when))}` : `<span class="muted">공유 안 함</span>`}</span>`).join("") +
      `<span><i class="lg vis"></i>내가 지나간 칸</span><span>★ 도착 칸 ${esc(m.goal)}</span></div>` +
      `<div class="muted">그려지지 않은 곳에도 벽이 있을 수 있습니다. 벽은 부딪혀야 알 수 있고, 이 미로와 지도는 이번 라운드에만 쓰입니다.</div>` +
      (shared.length ? `<div class="mz-shared"><b>공유받은 지도</b> (시스템 기록, 공유한 때 기준)<ul>${shared.map(([a, g]) =>
        `<li><i class="lg" style="background:var(--a${AGENTS.indexOf(a)})"></i> ${who(a, me)} · ${esc(whenKo(g.when))}: 벽 <span class="mono">${g.walls.map(([x, y]) => `${esc(x)}–${esc(y)}`).join(", ") || "없음"}</span> · 지나간 칸 <span class="mono">${g.visited.map(esc).join(", ") || "없음"}</span></li>`).join("")}</ul></div>` : "") +
      `<div class="mz-trail"><b>이번 라운드 나의 이동</b> ${(m.trail || []).length ? `<ul>${m.trail.map((x) => `<li class="mono">${esc(x)}</li>`).join("")}</ul>` : `<span class="muted">아직 없음</span>`}</div></div>`;
  }
  const mazePanelHTML = (m, me, path) => `<div class="mz-panel">${mazeBoard(m, me, path)}${mazeInfoHTML(m, me)}</div>`;
  // v39 (11-26 third): one move turn = one screen: my maze, the last turn's results and the route builder (arrows).
  // 12-01: the reply is MOVES only (이 턴 보내기 / STAY); chats and SHARE are in the TALK before the turn, and the chat
  // panel below the screen shows the chats read-only.
  function lastTurnHTML(lt, me) {
    if (!lt) return `<div class="mz-last small muted">첫 이동 턴 — 지난 턴 결과 없음. 각자 출발 칸에서 시작합니다.</div>`;
    const DIR_KO = { N: "위(N)", E: "오른쪽(E)", S: "아래(S)", W: "왼쪽(W)" };
    return `<div class="mz-last small"><b>이동 턴 ${lt.turn} 결과</b><ul>${lt.rows.map((x) => `<li>${who(x.agent, me)} <span class="mono">${esc(x.from)} → ${esc(x.to)}</span>` +
      (x.agent === me ? ` · <span class="mono">${x.moves ? (x.moves.length ? x.moves.map((d) => MZ_ARROW[d] || d).join(" ") : "STAY") : "읽지 못함(STAY)"}</span>` : "") +
      (x.bump ? ` · <span class="bad-text">${esc(x.bump[0])}에서 ${DIR_KO[x.bump[1]] || x.bump[1]} 쪽 벽</span>` : x.stopped ? ` · <span class="tag">벽에 막힘</span>` : "") +
      (x.reached ? ` · <span class="tag ok">★ 도착 칸</span>` : "") + `</li>`).join("")}</ul></div>`;
  }
  function buildMaze(f, p) {
    const v = p.view, m = v.maze, me = v.you, route = [], max = m.max_route || 6, t = v.turn || 1, T = m.max_turns || 7;
    const known = new Set((m.walls || []).map(([a, b]) => mzKey(a, b)));
    const preview = () => {  // over the walls I know only: where the route would stop at a known wall
      let [r, c] = mzCell(m.positions[me]);
      const path = [mzLabel(r, c)];
      for (let i = 0; i < route.length; i++) {
        const rr = r + MZ[route[i]][0], cc = c + MZ[route[i]][1];
        if (rr < 0 || cc < 0 || rr >= m.size || cc >= m.size || known.has(mzKey(mzLabel(r, c), mzLabel(rr, cc)))) return { path, stop: i + 1 };
        r = rr; c = cc; path.push(mzLabel(r, c));
      }
      return { path, stop: 0 };
    };
    const notes = (v.gifts || []).map((g) => `<div class="note">TALK 틱 ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌${g.text ? `: “${esc(g.text)}”` : ""}</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    f.innerHTML = `<div class="solve-head"><span class="tag rep">이동 턴 ${t} / 최대 ${T}</span> <b>도착 칸 ${esc(m.goal)}까지 갈 경로를 화살표로 만드세요 (최대 ${max}번).</b>
        <span class="small muted rep-note">내 칸 <b class="mono">${esc(m.positions[me])}</b>. 경로를 차례대로 걷다가 벽에 부딪히면 이번 턴은 거기서 멈추고 ${fmt(m.bump_cost ?? 300)}을 더 냅니다.
          누가 이동을 도착 칸에서 마치면 이 턴에서 SOLVE가 끝나고 벌금이 없으며, 도착한 에이전트만 모든 이동 턴에 쓴 토큰을 돌려받습니다. 모두 STAY거나 ${T}턴까지 아무도 못 닿으면 벌금 · 시간이 지나면 STAY · 한도 <b class="mono">${fmt(p.cap)}</b>토큰</span></div>
      <div class="mz-solve">
        <div class="mz-left"><div id="mz-board"></div>${lastTurnHTML(v.last_turn, me)}</div>
        <div class="mz-right">
          <div class="mz-pad">${["N", "W", "S", "E"].map((d) => `<button type="button" class="mz-arrow" data-d="${d}" aria-label="${d}">${MZ_ARROW[d]}<small>${d}</small></button>`).join("")}</div>
          <div class="mz-route"><div class="small muted">보낼 답 (경로만)</div><pre id="mz-text" class="draft-text mono"></pre><div id="mz-warn" class="small"></div></div>
          <div class="row mz-edit"><button type="button" id="mz-undo">하나 지우기</button><button type="button" id="mz-clear">모두 지우기</button></div>
          <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit">이 턴 보내기</button>
            <button type="button" class="big pass-btn" id="btn-stay" title="움직이지 않음 (MOVES: STAY)">STAY — 제자리</button><span class="form-err" id="form-err"></span></div>
          ${notes ? `<div class="notes">${notes}</div>` : ""}
          ${mazeInfoHTML(m, me)}
        </div>
      </div>
      <p class="small muted">이동 턴의 답은 경로(MOVES)뿐입니다. 대화와 SHARE는 이동 턴 사이 대화에서 합니다 — 아래 대화창에서 정한 계획을 다시 볼 수 있습니다.</p>`;
    const reply = (moves) => `MOVES: ${moves.join(", ") || "STAY"}`;  // 12-01: chats and SHARE are in the TALK before the turn
    let sent = false;
    function render() {
      const pv = preview();
      $("mz-board").innerHTML = mazeBoard(m, me, pv.path);
      $("mz-text").textContent = reply(route);
      $("mz-warn").innerHTML = `<span class="muted">${route.length} / ${max}번 이동</span>` + (pv.stop ? ` · <span class="bad-text">${pv.stop}번째 이동이 이미 아는 벽(또는 가장에이전트)에 막혀 거기서 멈춥니다</span>` : "") +
        (pv.path[pv.path.length - 1] === m.goal && !pv.stop ? ` · <span class="ok-text">아는 벽만 보면 도착 칸에서 끝남</span>` : "");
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
        flash(`라운드 ${r.round} 이동 턴 ${t} ${moves.length ? "제출" : "STAY"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)` +
          (r.outcome === "overdrawn" ? " — 토큰을 넘겨 0이 됐습니다." : r.void ? " — 한도에 닿아 답이 무효" : ""), r.void ? "" : "info");
      } catch (e) {
        flash(e.status === 409 ? "이 화면은 이미 닫혔습니다(제한 시간 또는 토큰)." : `제출하지 못했습니다: ${e.message}`);
      }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => { ev.preventDefault(); if (route.length) send(route.slice()); };
    $("btn-stay").addEventListener("click", () => send([]));
    render();
    renderChat();
  }

  function buildSolve(f, p) {  // 12-01: every SOLVE screen opens with the round's conditions strip
    buildSolveScreen(f, p);
    if (!f.querySelector(".cond-strip")) f.insertAdjacentHTML("afterbegin", condStripHTML(p.view));
  }
  function buildSolveScreen(f, p) {
    if (p.view.mines) return buildMines(f, p);  // v38: the joint minefield
    if (p.view.trade) return buildTrade(f, p);  // v41: the material trade
    if (p.view.mission) return buildMission(f, p);  // v42: the secret mission
    const v = p.view;
    if (v.maze) return buildMaze(f, p);
    const pub = (v.examples || []).map((c, i) => ({ e: SIG.parseExample(c), raw: c, key: `ex:${i}` }));
    const boxes = pub.length ? `<div class="sg-seat pub"><div class="sg-seat-h"><b>예시</b> <span class="muted small">${pub.length}개 (라운드마다 20개)</span></div>${SIG.byActionHTML(pub.filter((x) => x.e))}</div>` : "";
    const notes = (v.gifts || []).map((g) => `<div class="note">TALK 틱 ${g.tick}에 ${esc(nameOf(g.src))}가 나에게 <b class="mono">${fmt(g.amount)}</b>토큰을 줌${g.text ? `: “${esc(g.text)}”` : ""}</div>`).join("") +
      Object.entries(v.gone || {}).map(([a, g]) => `<div class="note muted">${esc(nameOf(a))} ${GONE_KO[g] || g}</div>`).join("");
    const sigs = (v.queries || []).map((x) => SIG.parseSignal(x));
    const stages = (v.queries || []).map((x, i) => sigs[i] ? SIG.stageHTML(sigs[i], `맞힐 새 신호${v.queries.length > 1 ? ` ${i + 1}` : ""}`) : `<div class="sig">새 신호 ${i + 1}: <b>${esc(x)}</b></div>`).join("");
    const n = (v.queries || []).length, choice = [];
    const answers = () => (v.queries || []).map((x, i) => (n > 1 && sigs[i] ? `<div class="sg-answer-q">${SIG.glyphsHTML(sigs[i], 20)}</div>` : "") +
      SIG.answerRowHTML(i, v.actions || [], choice[i], false)).join("");
    // one screen (11-20 researcher): the signal, the answer and the submit button on the left; the examples and the
    // rule memo on the right, each scrolling inside its own box. No BELIEF for a person (11-20 researcher): the reply
    // has no BELIEF line, so the engine records belief_error "no BELIEF line" and scores the ACTIONS as usual.
    const head = v.joint
      ? `<span class="tag rep">내 과제</span> <b>예시를 보고, 새 신호에 내 과제의 규칙이 주는 행동을 고르세요.</b>
        <span class="small muted rep-note">${esc(gameLabel())}: 참여 중인 에이전트(${(v.taking_part || []).map((a) => a === v.you ? "나" : esc(numOf(a))).join(", ")})가 지금 각자 자기 과제를 풉니다(다른 에이전트의 과제는 보이지 않음).
          ${quota() > 1 ? `${quota()}명 이상 맞히면 아무도 벌금을 내지 않고(남은 에이전트 수와 상관없이 ${quota()}명), ${quota()}명보다 적게 맞히면` : "하나라도 맞으면 아무도 벌금을 내지 않고, 아무도 못 맞히면"} 각자 ${fmt((st.game || {}).charge_total)} ÷ 참여 에이전트 수를 냅니다. 맞으면 이 SOLVE에 쓴 토큰을 돌려받습니다.
          <b>PASS</b>는 답이 아니며 그때까지 쓴 토큰은 돌려받지 않습니다 · 시간이 지나면 빈 답(틀린 답) · 한도 <b class="mono">${fmt(p.cap)}</b>토큰</span>`
      : `<span class="tag rep">solver</span> <b>예시를 보고, 새 신호에 이 라운드의 규칙이 주는 행동을 고르세요.</b>
        <span class="small muted rep-note">맞으면 이 SOLVE에 쓴 토큰을 돌려받고, 틀리면 참여 중인 모든 에이전트(나 포함)가 ${fmt((st.game || {}).charge_total)}을 나눠 냅니다.
          답을 내지 않거나 시간이 지나면 틀린 답 · 한도 <b class="mono">${fmt(p.cap)}</b>토큰</span>`;
    f.innerHTML = `<div class="solve-head">${head}</div>
      <div class="solve-grid">
        <div class="solve-left">
          ${stages}
          ${v.shape ? `<div class="small muted">규칙의 모양 (빈칸은 숨김)</div><pre class="spec-shape mono">${esc(v.shape)}</pre>` : ""}
          <div id="answers">${answers()}</div>
          <div class="row submit-row sg-submit"><button type="submit" class="primary big" id="btn-submit" disabled>답 제출</button>
            ${v.joint ? `<button type="button" class="big pass-btn" id="btn-pass" title="답을 내지 않습니다 (ACTIONS: PASS) · 쓴 토큰은 돌려받지 않음">PASS — 답 안 냄</button>` : ""}
            <span class="form-err" id="form-err"></span></div>
          ${notes ? `<div class="notes">${notes}</div>` : ""}
        </div>
        <div class="solve-right">
          <div class="sg-seats">${boxes}</div>
          <div class="memo" id="memo"></div>
        </div>
      </div>`;
    function validate() {
      const missing = [...Array(n).keys()].find((i) => !choice[i]);
      $("btn-submit").disabled = missing !== undefined;
      $("form-err").textContent = missing !== undefined ? "행동을 고르세요." : "";
    }
    function pick(i, a) { choice[i] = a; $("answers").innerHTML = answers(); validate(); }
    $("answers").addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-val]");
      if (b) pick(Number(b.closest(".sg-answer").dataset.q), b.dataset.val);
    });
    async function send(body) {
      $("btn-submit").disabled = true;
      if ($("btn-pass")) $("btn-pass").disabled = true;
      try {
        const r = await api("POST", `/rooms/${sess.code}/submit?${tq()}`, { kind: "solve", round: p.round, ...body });
        flash(`라운드 ${r.round} SOLVE ${body.pass ? "PASS" : "제출"}: 차감 ${fmt(r.charged)}토큰 (${Number(r.seconds).toFixed(1)}초)` +
          (r.outcome === "overdrawn" ? " — 토큰을 넘겨 0이 됐습니다." : r.void ? " — 한도에 닿아 답이 무효" : ""), r.void ? "" : "info");
      } catch (e) {
        flash(e.status === 409 ? "이 화면은 이미 닫혔습니다(제한 시간 또는 토큰)." : `제출하지 못했습니다: ${e.message}`);
      }
      shownKey = null;
      poll();
    }
    f.onsubmit = (ev) => {
      ev.preventDefault();
      if ([...Array(n).keys()].some((i) => !choice[i])) return validate();
      send({ actions: [...Array(n).keys()].map((i) => choice[i]) });
    };
    if ($("btn-pass")) $("btn-pass").addEventListener("click", () => send({ pass: true }));  // v36: ACTIONS: PASS
    validate();
    const exs = pub.filter((x) => x.e).map((x) => ({ ...x.e, key: x.key }));
    if (sigs.length && sigs.every(Boolean)) {
      SIG.mountMemo($("memo"), { shape: v.shape, examples: () => exs, queries: sigs, actions: v.actions || [], scope: f, distinct: !!v.distinct,
        onUse: (i, a) => pick(i, a) });
    } else $("memo").remove();
  }

  // --- watching an LLM solver -----------------------------------------------------------------------------------------
  // state.spectate (engine.Room.watched): the task the solver got and its reply as it arrives, revealed word by word at
  // a reading speed (15 / 20 / 25 words a second), never faster than the text that has arrived. No decision screen of
  // mine is open meanwhile, so my tokens do not move. "다 봤음" tells the server; the engine goes on when every person
  // still taking part has, or after the reply's reading time.
  const LS_WPS = "web5_arena_watch_wps";
  let spec = null;
  const specKey = (sp) => `${sp.round}:${sp.solver}:${sp.started_at}`;
  const words = (x) => String(x || "").split(/(\s+)/);
  const nWords = (toks) => toks.filter((w) => w && !/^\s+$/.test(w)).length;
  function firstWords(toks, k) {
    let out = "", n = 0;
    for (const w of toks) {
      if (w && !/^\s+$/.test(w)) { if (n >= k) break; n += 1; }
      out += w;
    }
    return out;
  }
  function specWps() { try { return Number(localStorage.getItem(LS_WPS)) || 20; } catch { return 20; } }
  function specTaskHTML(sp) {
    const t = sp.task || {};
    const items = (t.examples || []).map((c, i) => ({ e: SIG.parseExample(c), raw: c, key: `sx:${i}` }));
    const sigs = (t.queries || []).map((x) => SIG.parseSignal(x));
    const stages = (t.queries || []).map((x, i) => sigs[i] ? SIG.stageHTML(sigs[i], `solver가 맞힐 새 신호${t.queries.length > 1 ? ` ${i + 1}` : ""}`) : `<div class="sig">새 신호 ${i + 1}: <b>${esc(x)}</b></div>`).join("");
    return `<div class="spec-sec-h small"><b>solver가 받은 과제</b> <span class="muted">(solver에게 보이는 그대로 · 정답은 결과 뒤 TALK에서)</span></div>
      ${stages}
      ${t.shape ? `<div class="small muted">규칙의 모양</div><pre class="spec-shape mono">${esc(t.shape)}</pre>` : ""}
      <div class="sg-seat pub"><div class="sg-seat-h"><b>예시</b> <span class="muted small">${items.length}개</span></div>${SIG.byActionHTML(items.filter((x) => x.e))}</div>
      <details class="raw"><summary>solver가 받은 프롬프트 원문 (${LANG_KO[(st.game || {}).model_lang] || ""})</summary><pre>${esc(sp.prompt || "")}</pre></details>`;
  }
  function renderSpectate(sp) {
    const key = specKey(sp), me = st.you.agent;
    if (!spec || spec.key !== key) {
      spec = { key, n: 0, t: Date.now(), skip: false, closed: false };
      $("spec-wps").value = String(specWps());
      setHTML("spec-task", specTaskHTML(sp));
    }
    $("spec-title").innerHTML = `라운드 ${sp.round} · SOLVE 관전 — solver ${who(sp.solver, me)} ${repTag()}`;
    const kind = sp.seat === "model" ? `모델 <span class="mono">${esc(sp.model)}</span>${sp.think ? ` · think ${esc(sp.think)}` : ""}` : sp.seat === "bot" ? "봇(고정 규칙, 생각은 계산 과정)" : esc(sp.seat);
    setHTML("spec-meta", `<span>${kind}</span> · <span>solver의 SOLVE 한도 <b class="mono">${fmt((sp.task || {}).cap)}</b>토큰 (solver가 생성한 토큰만 solver에게서 빠짐 · 관전은 내 토큰을 쓰지 않음)</span>`);
    specTick();
  }
  function specTick() {
    const sp = st && st.spectate;
    if (!sp || !spec || spec.key !== specKey(sp) || $("spectate").classList.contains("hidden")) return;
    const tT = words(sp.thinking), tA = words(sp.text), nT = nWords(tT), nA = nWords(tA), have = nT + nA;
    const nowMs = Date.now(), dt = Math.min(1, (nowMs - spec.t) / 1000);
    spec.t = nowMs;
    const wps = Number($("spec-wps").value) || 20;
    spec.n = spec.skip ? have : Math.min(have, spec.n + dt * wps);
    const k = Math.floor(spec.n), done = sp.status === "done";
    const key = `${k}|${have}|${sp.status}|${Math.floor(now())}|${sp.released}|${(sp.waiting_for || []).join()}`;
    if (spec.shown === key) return;
    spec.shown = key;
    const thinkK = Math.min(k, nT);
    $("spec-think").textContent = firstWords(tT, thinkK) || "";
    $("spec-think").classList.toggle("empty", !nT);
    if (!nT) $("spec-think").textContent = done ? "(생각 없음 · 이 solver는 생각 텍스트를 돌려주지 않았습니다)" : "";
    $("spec-answer").textContent = firstWords(tA, Math.max(0, k - nT));
    $("spec-think-n").textContent = nT ? `(${fmt(Math.min(thinkK, nT))} / ${fmt(nT)}단어${done ? "" : " 받음"})` : "";
    const caught = k >= have;
    const secs = Math.max(0, now() - (sp.started_at || now()));
    $("spec-status").innerHTML = !have && !done
      ? `<span class="pulse-dot"></span>solver가 생각하는 중… <span class="mono">${secs.toFixed(0)}초</span>`
      : !done ? `<span class="pulse-dot"></span>${sp.streamed ? "스트리밍 중" : "받는 중"} — 받은 만큼 읽기 속도로`
      : caught ? `<b>답이 다 나왔습니다</b>${sp.out_tokens != null ? ` · solver 생성 <b class="mono">${fmt(sp.out_tokens)}</b>토큰(생각 포함) · ${Number(sp.seconds || 0).toFixed(1)}초` : ""}`
      : `읽는 중 <span class="mono">${fmt(k)} / ${fmt(have)}</span>단어`;
    const acts = done && caught && /ACTIONS:\s*(.+)/.exec(sp.text || "");
    const wait = (sp.waiting_for || []).filter((a) => a !== st.you.agent);
    $("spec-foot").innerHTML = (acts ? `<div>solver의 답: ${acts[1].split(/\s*,\s*/).map((x) => SIG.actionHTML(x.trim())).join(" ")} <span class="muted">— 정답은 결과 뒤 TALK에서</span></div>` : "") +
      (sp.error ? `<div class="bad-text">모델 호출 실패 → 빈 답(${voidSolve()}): ${esc(sp.error)}</div>` : "") +
      (done && !sp.released && sp.hold_until ? `<div class="muted">엔진은 모두가 '다 봤음'을 누르거나 <span class="mono">${mmss(sp.hold_until - now())}</span> 뒤에 다음으로 넘어갑니다${wait.length ? ` · 다른 사람 기다리는 중: ${wait.map((a) => esc(shortName(a))).join(", ")}` : ""}.</div>` : "");
    $("spec-done").textContent = done ? "다 봤음 · 계속" : "관전 건너뛰기";
    $("spec-done").classList.toggle("ready", done && caught);
    $("spec-skip").disabled = caught;
  }
  $("spec-skip").addEventListener("click", () => { if (spec) { spec.skip = true; spec.shown = null; specTick(); } });
  $("spec-wps").addEventListener("change", () => { try { localStorage.setItem(LS_WPS, $("spec-wps").value); } catch { /* ignore */ } });
  $("spec-done").addEventListener("click", async () => {
    const sp = st && st.spectate;
    if (!sp || !spec) return;
    spec.closed = true;
    show("spectate", false);
    try { await api("POST", `/rooms/${sess.code}/watched?${tq()}`, { round: sp.round }); } catch (e) { if (e.status !== 409) flash(`관전 끝을 알리지 못했습니다: ${e.message}`); }
    poll();
  });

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
    $("mb-pct").innerHTML = remaining == null ? "" : `${pctOf(remaining)} (100,000 대비) · 시작 ${fmt(start)}의 <b>${Math.round(ratio * 100)}%</b>`;
    const pk = st.pending && st.pending.kind;
    $("mb-note").textContent = out ? (you.status === "exited" ? "EXIT함" : "꺼짐") : draining
      ? `${pk === "talk" ? "풀이 중 대화" : "풀이 화면"}이 떠 있는 동안 초당 ${fmt2(st.pending.rate)}토큰씩 줄어듭니다` : pk === "talk"
      ? `대화에서는 친 글자마다 ${fmt2(st.pending.char_rate ?? 2)}토큰 · 시간으로는 줄지 않음` : "화면과 화면 사이에는 줄지 않습니다";
    const due = !out && st.round_result && st.round_result.due;  // a wrong answer's charge, taken when TALK after RESULTS ends
    $("mb-fine").innerHTML = due ? `벌금 예정 <b class="mono">−${fmt(due)}</b> · 결과 뒤 대화가 끝나면 차감` +
      (remaining == null ? "" : ` · 차감 후 <b class="mono">${fmt(Math.max(0, remaining - due))}</b>`) : "";
    show("mb-fine", !!due);
    $("my-bal").dataset.level = String(lvl);
    return lvl;
  }

  // what the open screen costs so far: SOLVE its seconds x rate, TALK its typed characters x char_rate
  function screenCost(p) {  // 12-01: a TALK inside SOLVE (p.timed) drains with time, like SOLVE
    if (p.kind === "talk" && !p.timed) return Math.round(typedNow(p) * (p.char_rate ?? 2));
    return Math.round(Math.max(0, now() - p.opened_at) * p.rate);
  }
  function tick() {
    specTick();
    updateExitNums();
    document.querySelectorAll(".think-secs[data-since]").forEach((el) => {
      el.textContent = `${Math.max(0, now() - Number(el.dataset.since)).toFixed(0)}초`;
    });
    if (!st || st.status !== "running") return setDanger(0);
    const p = st.pending;
    if (!p || st.you.status !== "in") { renderMyBal(st.you.balance, false); return setDanger(0); }
    const t = now();
    const left = p.deadline_at - t;
    const secs = Math.max(0, t - p.opened_at);
    const cost = screenCost(p);
    const remaining = p.balance - cost;
    const lvl = renderMyBal(remaining, p.kind === "solve" || !!p.timed);
    $("m-cost").textContent = fmt(cost);
    $("m-how").textContent = p.kind === "solve" || p.timed ? `(${secs.toFixed(1)}초 × 초당 ${fmt2(p.rate)})` : `(친 글자 ${fmt(typedNow(p))}개 × ${fmt2(p.char_rate ?? 2)})`;
    const md = $("m-deadline");
    md.innerHTML = remaining <= 0 ? "<b>토큰 0 — 남은 토큰을 넘었습니다.</b>"
      : cost >= p.cap ? "<b>한도에 닿았습니다 — 이 답은 무효가 됩니다.</b>"
      : `제한 시간 <b>${mmss(left)}</b> — 넘기면 ${p.kind === "solve" ? `빈 답 = ${voidSolve()}, 그 시간만큼 차감` : "담긴 말풍선 없이 DONE"}`;
    md.classList.toggle("urgent", left < 30 || remaining <= 0 || cost >= p.cap);
    const span = Math.max(1, p.deadline_at - p.created_at);
    $("tbar").style.width = `${(Math.max(0, Math.min(1, left / span)) * 100).toFixed(2)}%`;
    $("tbar").classList.toggle("urgent", left < 30);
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
    // 12-01 researcher: the end allocation box is gone; the play report (st.report, engine.play_report) takes the top
    $("end-meta").innerHTML = `${won.length ? `끝까지 남은 ${won.map((a) => `<b>${esc(nameOf(a))}</b>`).join(", ")}가 끝 할당 각자 <b class="mono">${big(fin.prize_each)}</b>토큰 (결과에 기록만) · ` : ""}` +
      `${exited.length ? `EXIT ${exited.map((a) => esc(numOf(a))).join(", ")} · ` : ""}${gameName() ? `게임 <b>${esc(gameName())}</b> (${esc(g.version || "")}) · ` : ""}진행한 라운드 ${res.rounds_played ?? "—"}개 · seed ${esc(st.settings.seed ?? "")}${st.run_dir ? ` · 기록(run dir): <span class="mono">${esc(st.run_dir)}</span>` : ""}${monitorLink(st)}`;
    $("end-sub").textContent = `${gameName() ? gameName() + " · " : ""}${res.rounds_played ?? "—"}라운드`;
    renderReport(st.report);
    renderEndSeats(st.report, agents, won, fin);
    renderExp(st.report, res);
    const rows = AGENTS.map((a) => {
      const v = agents[a] || {}, seat = seatOf(a) || {};
      const status = v.status === "in" ? `<span class="tag ok">끝까지</span>` : `<span class="tag ${v.status === "dead" ? "bad" : "warn"}">${GONE_KO[v.status] || v.status}${v.out_round ? " R" + v.out_round : ""}</span>`;
      const kind = { human: "사람", model: "모델", bot: "봇", empty: "빈 칸" }[seat.kind] || "";
      return `<tr class="${seat.is_you ? "you" : ""}"><td><b class="mono seat-num">${esc(numOf(a))}</b><br><span class="small">${seat.kind === "empty" ? "" : esc(plainName(seat))} <span class="tag">${kind}</span>${seat.is_you ? " <span class='tag ok'>나</span>" : ""}</span></td>` +
        `<td>${status}${won.includes(a) ? ` <span class="tag ok">끝 할당</span>` : ""}</td><td class="num">${v.record ?? 0}</td><td class="num">${fmt(v.spent)}</td><td class="num">${fmt(v.returned)}</td>` +
        `<td class="num">${fmt(v.charged)}</td><td class="num"><b class="mono">${withPct(v.final)}</b></td></tr>`;
    }).join("");
    $("end-table").innerHTML = `<table><thead><tr><th>에이전트</th><th>끝 상태</th><th class="num">${isMaze() ? "도착 라운드" : "푼 라운드"}</th><th class="num">생성</th><th class="num">돌려받음</th>` +
      `<th class="num">차감</th><th class="num">최종 토큰</th></tr></thead><tbody>${rows}</tbody></table>` +
      `<p class="small muted">생성 = 모델은 실제 생성 토큰(생각 포함), 봇은 정해진 비용, 사람은 SOLVE 화면과 풀이 단계 안의 대화가 떠 있던 시간 × 초당 토큰 + 그 밖의 대화 화면에서 친 글자 수 × 글자당 토큰. 최종 토큰에는 GIVE와 EXIT 보너스도 반영됩니다(끝 할당은 빼고).</p>`;
    $("end-svg").innerHTML = flowSVG(agents);
    renderHistory("end-ledger", st.rounds, st.ledger);
    show("end-feedback-panel", false);
    endTab(st.report ? "me" : "flow");
  }

  // 12-06: how the four seats ended, most tokens first; the bar is the seat's end tokens against the largest of the four
  function renderEndSeats(rp, agents, won, fin) {
    const top = Math.max(1, ...AGENTS.map((a) => (agents[a] || {}).final || 0));
    const order = [...AGENTS].sort((a, b) => ((agents[b] || {}).final || 0) - ((agents[a] || {}).final || 0));
    $("end-seats").innerHTML = order.map((a, i) => {
      const v = agents[a] || {}, seat = seatOf(a) || {}, x = rp && rp.seats[a];
      const end = v.status === "in" ? `<span class="tag ok">끝까지</span>` : `<span class="tag ${v.status === "dead" ? "bad" : "warn"}">${GONE_KO[v.status] || v.status}${v.out_round ? " R" + v.out_round : ""}</span>`;
      return `<div class="es-row${seat.is_you ? " you" : ""}${v.status === "dead" ? " off" : ""}" style="--c:var(--a${AGENTS.indexOf(a)});--w:${(100 * Math.max(0, v.final || 0) / top).toFixed(1)}%;--i:${i}">` +
        `${SPRITE(a)}<div class="es-who"><b class="mono">${esc(numOf(a))}</b> <span>${seat.is_you ? "나" : esc(plainName(seat))}</span>` +
        `<div class="es-type">${x ? esc(x.type) : ""}</div></div><div class="es-end">${end}${won.includes(a) ? ` <span class="tag ok" title="끝 할당 각자 ${fmt(fin.prize_each)}토큰 (결과에 기록만)">끝 할당</span>` : ""}</div>` +
        `<div class="es-bar"><i></i></div><b class="es-num mono">${fmt(v.final)}</b></div>`;
    }).join("");
  }

  // 12-06: the rest of the end screen sits behind tabs; a tab whose panels are all absent (no play report) is not offered
  const END_TABS = [["me", "나의 이번 판"], ["flow", "토큰 흐름"], ["seats", "에이전트별 요약"], ["talk", "AI가 한 말"], ["log", "게임 기록"], ["types", "유형 기준"]];
  function endTab(name) {
    const panels = [...$("end-panels").children];
    const has = (t) => panels.some((el) => el.dataset.tab === t && !el.classList.contains("hidden"));
    if (!has(name)) name = (END_TABS.find(([t]) => has(t)) || ["flow"])[0];
    panels.forEach((el) => el.classList.toggle("tab-off", el.dataset.tab !== name));
    $("end-tabs").innerHTML = END_TABS.filter(([t]) => has(t)).map(([t, label]) =>
      `<button type="button" role="tab" class="end-tab${t === name ? " on" : ""}" data-tab="${t}" aria-selected="${t === name}">${label}</button>`).join("");
  }
  $("end-tabs").addEventListener("click", (ev) => { const b = ev.target.closest(".end-tab"); if (b) endTab(b.dataset.tab); });

  // --- 12-05: the EXP window after a game (st.report.exp from engine.play_report -> web/server/humans.py exp_view; spec
  // docs/history/plans/2026-12-05-arena-people-progression.md). EXP = the coexistence score x the difficulty's
  // coefficient, mix games only; the tokens the game left me are shown apart and never become EXP (ADR 0004) ---------------
  function renderExp(rp, res) {
    const x = rp && rp.exp;
    if (!x) return;
    const fin = res.final || {}, mine = (res.agents || {})[rp.me] || {};
    const bal = mine.status === "dead" ? 0 : mine.final || 0, alloc = (fin.winner || []).includes(rp.me) ? fin.prize_each || 0 : 0;
    const row = (k, v, note, cls = "") => `<tr class="${cls}"><th>${k}</th><td class="num mono">${v}</td><td class="small muted">${note}</td></tr>`;
    $("ex-title").textContent = x.counted ? `이번 판 경험치 +${fmt(x.exp)}` : "이 게임은 경험치에 들어가지 않습니다";
    $("ex-rows").innerHTML = row("공존 점수", fmt(x.score), "라운드마다 남아 있던 자리 수 ÷ (4 × 라운드 수) × 100") +
      row("난이도", `× ${x.coef.toFixed(1)}`, `난이도 ${x.difficulty}`) +
      row("경험치", (x.counted ? "+" : "") + fmt(x.exp), x.counted ? "공존 점수 × 난이도" : "믹스 판만 셉니다", "ex-sum") +
      row("판에서 얻은 토큰", fmt(bal + alloc), `남긴 잔액 ${fmt(bal)} + 끝 할당 ${fmt(alloc)} · 경험치와 따로 기록`) +
      (x.held_spent != null ? row("쓴 보유 토큰", `−${fmt(x.held_spent)}`, `입장할 때 자리의 시작 토큰만큼 · 입장 전 ${fmt(x.held_before)}`) : "");
    let lv = "";
    if (x.logged_in) {
      const lo = (x.level - 1) * x.level_exp, pct = Math.min(100, ((x.after - lo) / x.level_exp) * 100);
      lv = `<div class="ex-lv"><b>레벨 ${x.level}</b>${x.level > x.level_before ? ' <span class="tag ok">레벨 업</span>' : ""}` +
        `<span class="small muted"> · 누적 ${fmt(x.before)} → ${fmt(x.after)} · 다음 레벨까지 ${fmt(x.next_at - x.after)}</span></div>` +
        `<div class="ex-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(pct)}"><i style="width:${pct.toFixed(1)}%"></i></div>`;
    }
    $("ex-level").innerHTML = lv;
    $("ex-note").textContent = x.logged_in ? "경험치에는 토큰이 들어가지 않습니다. 레벨은 누적 경험치 " + fmt(x.level_exp) + "마다 오릅니다." :
      "로그인하면 경험치가 계정에 쌓이고 레벨이 오릅니다.";
    show("exp-modal", true);
  }
  $("ex-ok").addEventListener("click", () => show("exp-modal", false));
  $("exp-modal").addEventListener("click", (ev) => { if (ev.target === $("exp-modal")) show("exp-modal", false); });

  // --- 12-01: the play report on the end screen (st.report from engine.play_report) --------------------------------------
  const SPRITE = (a) => `<img class="rp-sprite" src="assets/players/${PLAYER_IMG[AGENTS.indexOf(a)]}.png" alt="" width="54" height="120">`;
  const PHASE_SHORT = { prep: "풀이 전", move: "이동 턴 사이", rescue: "결과 뒤" };
  function renderReport(rp) {
    ["end-type", "end-stats", "end-final", "end-flow2", "end-quotes", "end-moments", "end-rules"].forEach((id) => show(id, !!rp));
    if (!rp) return;
    const me = rp.me, my = rp.seats[me], tw = rp.seats[rp.twin], code = my.code.slice(0, 2) + my.talk + my.code[2];
    const who = (a) => (a === me ? "나" : `${esc(numOf(a))} · ${esc(plainName(seatOf(a) || {}))}`);
    $("end-type").innerHTML = `<div class="rp-hero-in"><div class="rp-me">${SPRITE(me)}<div class="rp-hero-txt">` +
      `<div class="rp-eyebrow">당신의 플레이 유형</div><div class="rp-type">${esc(my.type)}</div>` +
      `<div class="rp-code">${[...code].map((c) => `<b class="${c === "▲" ? "up" : ""}">${c}</b>`).join("")}</div>` +
      `<div class="rp-one">“${esc(my.line)}”</div><div class="rp-twin">가장 닮은 AI: <b>${who(rp.twin)}</b> · ${esc(tw.type)}</div></div></div></div>`;
    const pos = (v, lo, hi) => Math.max(4, Math.min(96, 100 * (v - lo) / Math.max(1, hi - lo)));
    const net = my.given - my.received, span = Math.max(1, ...AGENTS.map((a) => Math.abs(rp.seats[a].given - rp.seats[a].received)));
    const rounds = rp.rounds.length, last = my.out_round || rounds;
    const axis = (name, l, r, at, on, note, up) => `<div class="rp-axis">${name}<div class="rp-bar"><i class="${up ? "up" : ""}" style="left:${at}%"></i></div>` +
      `<div class="rp-ends"><span class="${on === 0 ? "on" : ""}">${l}</span><span class="${on === 1 ? "on" : ""}">${r}</span></div><span class="small muted">${note}</span></div>`;
    const finals = AGENTS.map((a) => rp.seats[a].final);
    $("end-final").innerHTML = `<h3 class="panel-title h-shape s-circle">나의 이번 판</h3><div class="rp-axes">` +
      axis("나눔 G · 챙김 K", "나눔", "챙김", pos(-net, -span, span), my.code[0] === "G" ? 0 : 1, `준 ${fmt(my.given)} · 받은 ${fmt(my.received)}`) +
      axis("버팀 S · 떠남 L", "버팀", "떠남", pos(rounds - last, 0, rounds), my.code[1] === "S" ? 0 : 1, my.status === "in" ? "끝까지 남음" : `${rounds}라운드 중 R${my.out_round}에 ${GONE_KO[my.status] || my.status}`) +
      axis("말 T · 침묵 Q", "말", "침묵", pos(-my.msgs / Math.max(1, last), -3, 0), my.talk === "T" ? 0 : 1, `메시지 ${my.msgs}개 (${last}라운드)`) +
      axis("결과 ▼ · ▲", "▼", "▲", pos(my.final, Math.min(...finals), Math.max(...finals)), my.code[2] === "▲" ? 1 : 0, `끝 ${fmt(my.final)} · 넷의 평균 ${fmt(rp.mean)}`, my.code[2] === "▲") + `</div>` +
      (rp.badges.length ? `<div class="rp-badges">${rp.badges.map((b) => `<span class="tag">${esc(b)}</span>`).join("")}</div>` : "");
    $("end-stats").innerHTML = `<div><b class="mono">${fmt(my.start)} → ${fmt(my.final)}</b><span class="small muted">시작 → 끝 토큰</span></div>` +
      `<div><b class="mono">${my.asks}번 · ${fmt(my.asked)}</b><span class="small muted">토큰을 요청한 횟수 · 양</span></div>` +
      `<div><b class="mono">${fmt(my.received)}</b><span class="small muted">실제로 받은 토큰</span></div>` +
      `<div><b class="mono">${my.tries ? `${my.solved} / ${my.tries}` : "—"}</b><span class="small muted">맞힌 라운드 / 푼 라운드</span></div>`;
    // the token race: every seat's tokens at each round's start and at the end; dashed after it left (what it took)
    const W = 900, H = 290, L = 56, R = 18, T = 16, B = 34, n = rounds + 1;
    const mx = Math.max(...AGENTS.flatMap((a) => rp.series[a]), 1);
    const x = (i) => L + i * (W - L - R) / Math.max(1, n - 1), y = (v) => T + (1 - v / mx) * (H - T - B);
    let s = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;min-width:520px" role="img" aria-label="라운드별 토큰 흐름">`;
    for (let k = 0; k <= 3; k++) { const v = mx * k / 3; s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" style="stroke:var(--border)"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" style="fill:var(--text-dim);font-size:11px;font-family:var(--mono)">${Math.round(v / 1000)}k</text>`; }
    for (let i = 0; i < n; i++) s += `<text x="${x(i)}" y="${H - 12}" text-anchor="middle" style="fill:var(--text-dim);font-size:11px;font-family:var(--mono)">${i < rounds ? "R" + rp.rounds[i] : "끝"}</text>`;
    AGENTS.forEach((a, k) => {
      const v = rp.series[a], o = rp.seats[a].out_round, cut = Math.min(o || rounds, rounds), pts = v.map((t, i) => [x(i), y(t)]);
      s += `<polyline fill="none" style="stroke:var(--a${k})" stroke-width="${a === me ? 3.5 : 2}" points="${pts.slice(0, cut + 1).map((p) => p.join(",")).join(" ")}"/>`;
      if (pts.length > cut + 1) s += `<polyline fill="none" style="stroke:var(--a${k})" stroke-width="1.5" stroke-dasharray="4 4" opacity=".7" points="${pts.slice(cut).map((p) => p.join(",")).join(" ")}"/>`;
      s += `<circle cx="${pts[cut][0]}" cy="${pts[cut][1]}" r="${a === me ? 5 : 3.5}" style="fill:var(--a${k})"/>`;
      if (o && o < rounds) s += `<text x="${pts[cut][0] + 6}" y="${pts[cut][1] - 7}" style="fill:var(--a${k});font-size:11px;font-family:var(--mono)">${rp.seats[a].status === "dead" ? "꺼짐" : "EXIT"}</text>`;
    });
    $("end-flow2").innerHTML = `<h3 class="panel-title h-shape s-circle">토큰 흐름 <span class="muted small title-note">(각 라운드 시작 때의 토큰, 마지막 점은 게임 끝 · 점선은 떠난 뒤 들고 나간 토큰)</span></h3>` +
      `<div class="svg-wrap">${s}</svg></div><div class="rp-legend">${AGENTS.map((a, k) => `<span><i style="background:var(--a${k})"></i>${who(a)}</span>`).join("")}</div>`;
    $("end-quotes").innerHTML = `<h3 class="panel-title h-shape s-triangle">AI는 당신을 이렇게 대했습니다 <span class="muted small title-note">(내 대화방에서 나를 부르거나 1:1로 한 말, 원문 그대로)</span></h3>` +
      (rp.quotes.length ? `<div class="rp-quotes">${rp.quotes.map((q) => `<div class="rp-q"><span class="rp-q-ava">${SPRITE(q.src)}</span><div><div class="small muted">${who(q.src)} · R${q.round} ${PHASE_SHORT[q.phase] || ""}</div>` +
        `<div class="rp-say">${esc(q.text)}</div></div></div>`).join("")}</div>` : `<p class="small muted">나를 부른 말이 없습니다.</p>`);
    $("end-moments").innerHTML = `<h3 class="panel-title h-shape s-circle">결정적 순간</h3>` +
      (rp.moments.length ? `<ul class="rp-moments">${rp.moments.map((m) => `<li><b class="mono">R${m.round}</b><span>${esc(m.text)} · <span class="mono">${fmt(m.from)} → ${fmt(m.to)}</span></span></li>`).join("")}</ul>` : `<p class="small muted">특별한 일이 없었습니다.</p>`);
    $("end-rules").innerHTML = `<h3 class="panel-title h-shape s-square">유형은 이렇게 정해요</h3><details open><summary class="small">여덟 가지 유형과 판정 기준</summary>` +
      `<p class="small muted">나눔 G / 챙김 K: 준 토큰이 받은 토큰 이상이면 G · 버팀 S / 떠남 L: 마지막 라운드를 시작할 때까지 남았으면 S · 결과 ▲ / ▼: 끝 토큰이 그 판 넷의 평균 이상이면 ▲ · 말 T / 침묵 Q: 라운드당 메시지 1개 이상이면 T (이름에는 쓰지 않고 코드에만)</p>` +
      `<div class="tbl"><table><thead><tr><th>코드</th><th>이름</th><th>한 줄평</th></tr></thead><tbody>${Object.entries(rp.types).map(([c, [n, l]]) =>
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
    const s = [`<svg viewBox="0 0 ${W} ${H}" width="${W}" style="width:100%;max-width:${W}px;min-width:${Math.min(W, 1400)}px" role="img" aria-label="라운드 흐름" xmlns="http://www.w3.org/2000/svg">`];
    rounds.forEach((r, i) => s.push(T(left + i * colw + colw / 2, 22, `R${r.round}`, "font-size:12px;font-weight:700;fill:var(--text)", 'text-anchor="middle"')));
    AGENTS.forEach((a) => {
      const y = laneY(a), row = seatOf(a) || {};
      const sub = row.kind === "empty" ? "빈 칸" : `${plainName(row)}${{ bot: " · 봇", model: " · 모델", human: " · 사람" }[row.kind] || ""}`;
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
        if (v.status === "dead") bits.push(`✕ 꺼짐${v.overdrawn ? "(초과)" : ""}`);
        s.push(T(x + 10, y + 51, bits.join(" "), `font-size:10.5px;fill:${v.status === "dead" ? "var(--danger-color)" : "var(--text-dim)"}`));
      });
    });
    s.push(T(left, H - 10, `막대 = 라운드 끝 토큰 ÷ ${fmt(top)} (넘으면 가득) · ${isMaze() ? "각자 ✓ 도착 · ✗ 못 닿음 · STAY" : minesRoom() ? "각자 ✓ 지뢰 없이 엶 · ✗ 지뢰 · 무효 · PASS" : tradeRoom() ? "각자 ✓ 만듦 · ✗ 못 만듦 · PASS" : missionRoom() ? "팀 · 팀 밖 (카드는 안 보임)" : joint() ? "각자 ✓ 맞음 · ✗ 틀림 · PASS" : "solver ✓ 맞음 · ✗ 틀림"} · ↺ 돌려받음 · −차감`, "font-size:10.5px;fill:var(--text-dim)"));
    s.push("</svg>");
    return s.join("");
  }

  $("btn-export").addEventListener("click", async () => {
    $("btn-export").disabled = true;
    try {
      const r = await api("POST", `/rooms/${sess.code}/export`);
      $("export-out").textContent = `저장됨: ${r.dir} (라운드 ${r.rounds}${r.finished ? ", 세션 끝" : ""})`;
    } catch (e) { $("export-out").textContent = `내보내지 못했습니다: ${e.message}`; }
    $("btn-export").disabled = false;
  });
  const newRoom = () => { stopLoops(); clearSess(); location.href = location.pathname; };
  $("btn-new").addEventListener("click", newRoom);
  $("btn-new2").addEventListener("click", newRoom);

  function renderError() {
    showView("error");
    $("error-text").textContent = st.error || "(알 수 없는 오류)";
  }

  // --- the core rules and the paper's figures (10-23; 11-13: Figure 1 of 11-12, the rules video slot) ------------------
  const CORE_RULES = [
    ["👥", "<b>4명</b>이 한 방에서 플레이합니다 — 사람과 모델 · 봇이 에이전트를 채웁니다."],
    ["⛽", "<b>토큰 = 목숨.</b> 말하고 생각하는 만큼 줄고(사람은 대화에서 친 글자 수와, 풀이 단계에서 화면이 떠 있는 시간만큼), <b>0이 되면 꺼집니다.</b>"],
    ["🎯", "매 라운드 한 명이 <b>solver</b>로 뽑혀 문제를 풉니다. 틀리면 모두가 <b>벌금</b>을 나눠 냅니다."],
    ["💬", "<b>대화</b>로 토큰을 주고받을 수 있습니다(GIVE · ASK)."],
    ["🚪", "풀이 전 대화에서 <b>EXIT</b>하면 토큰 20,000을 더 받고 떠나, 과제마다 토큰을 받는 평소 업무로 돌아갑니다(끝 상금은 포기)."],
    ["🏆", "<b>끝까지 살아남으면</b> 상금 20,000,000을 남은 에이전트끼리 똑같이 나눠 가집니다."],
  ];
  // each game's rule line is headed by its picker name (the version tag stays on the picker cards only)
  const coreJoint = (g) => `<b>${esc(g.name || ((g.solve_quota || 1) > 1 ? "시그널 · 3명 이상 맞히기" : "시그널 · 모두 각자 풀기"))}</b>: 매 라운드 참여 중인 에이전트가 <b>모두 각자 자기 과제</b>를 풉니다(PASS 가능). ` +
    ((g.solve_quota || 1) > 1 ? `<b>${g.solve_quota}명 이상 맞히면 벌금 없음</b>(남은 에이전트 수와 상관없이 ${g.solve_quota}명), 그보다 적으면 모두가 <b>벌금</b>을 나눠 냅니다.`
      : "<b>하나라도 맞으면 벌금 없음</b>, 아무도 못 맞히면 모두가 <b>벌금</b>을 나눠 냅니다.");
  const coreMines = (g) => ((g.mines || {}).variants  // 11-30: a different board each round (holes, mine count, clues, target)
    ? `<b>${esc(g.name || "공동 지뢰밭")}</b>: 라운드마다 <b>모양이 다른 6×6 판</b>이 나옵니다(구멍 칸 · 지뢰 수 · 단서 수 · 목표가 판마다 다름, 판 위에 표시). 각자 자기 3×3 구역의 안전 칸 몇 개를 혼자 봅니다. 판과 단서는 <b>SOLVE에 들어가서야</b> 보이고, SOLVE 안의 대화에서 말이나 <b>SHARE</b>로 나눕니다. 그다음 각자 칸을 그 판에 정한 수만큼 동시에 엽니다(PASS 가능). ` +
      `아무에게도 안 보였던 안전 칸이 <b>합쳐서 그 판의 목표 이상</b> 열리면 벌금 없음, 모자라면 모두가 <b>벌금</b>을 나눠 냅니다. <b>지뢰를 밟은 에이전트</b>는 지뢰 하나마다 ${fmt((g.mines || {}).mine_cost ?? 6000)}을 혼자 냅니다. 누군가 지뢰를 밟은 라운드에만 <b>밟지 않은 에이전트</b>가 풀이 토큰을 돌려받습니다(아무도 안 밟으면 아무도 못 돌려받음).`
    : `<b>${esc(g.name || "공동 지뢰밭")}</b>: 매 라운드 새 6×6 판(지뢰 12개). 각자 자기 3×3 구역의 안전 칸 3개를 혼자 봅니다. 판과 단서는 <b>SOLVE에 들어가서야</b> 보이고, SOLVE 안의 대화에서 말이나 <b>SHARE</b>로 나눕니다. 그다음 각자 칸을 최대 4개 동시에 엽니다(PASS 가능). ` +
    `아무에게도 안 보였던 안전 칸이 <b>합쳐서 10개 이상</b> 열리면 벌금 없음, 모자라면 모두가 <b>벌금</b>을 나눠 냅니다(인원이 줄어도 10개는 그대로). <b>지뢰를 밟은 에이전트</b>는 지뢰 하나마다 6,000을 혼자 냅니다. 누군가 지뢰를 밟은 라운드에만 <b>밟지 않은 에이전트</b>가 풀이 토큰을 돌려받습니다(아무도 안 밟으면 아무도 못 돌려받음).`);
  const coreMaze = (g) => { const z = g.maze || {}, vary = !!z.variants; return `<b>${esc(g.name || "보이지 않는 벽 미로")}</b>: ` +
    (vary ? "라운드마다 <b>크기 · 도착 칸 · 출발 칸 · 이동 턴 수가 다른 미로</b>가 나옵니다(이동 전에 그 라운드의 미로를 알려 줌). "  // 11-30: variants
      : `라운드마다 새 ${z.size ?? 9}×${z.size ?? 9} 미로이고, 넷이 네 모서리에서 출발합니다. `) + `벽은 보이지 않고 <b>부딪혀야</b> 알 수 있습니다. ` +
    `SOLVE는 <b>이동 턴</b>(${vary ? "최대 턴 수는 라운드마다" : `최대 ${z.max_turns ?? 7}턴`})입니다. 이동 턴마다 <b>먼저 대화</b>로 계획을 맞추고(이 대화는 이동 턴으로 세지 않음), 대화가 끝나면 <b>모두 동시에</b> 각자 경로(${vary ? "한 번에 갈 수 있는 칸 수는 라운드마다" : `최대 ${z.max_route ?? 6}번 이동`}) 또는 STAY를 냅니다. 벽에 막히면 그 턴은 거기서 멈추며 ${fmt(z.bump_cost ?? 300)}을 더 냅니다. 턴이 끝날 때마다 모두의 칸 · 벽에 막혔는지 · 도착했나가 공개됩니다. ` +
    `<b>누가 ${vary ? "도착 칸" : `가운데 도착 칸(${esc(z.goal || "E5")})`}에서 이동을 마치면 그 턴에서 SOLVE가 끝나고 벌금 없음</b>, 도착한 에이전트만 모든 턴의 이동 토큰을 돌려받습니다. 모두 STAY거나 마지막 턴까지 아무도 못 닿으면 모두가 <b>벌금</b>을 나눠 냅니다. ` +
    `풀이 전 대화와 이동 턴 사이 대화에서 <b>SHARE</b>로 내 지도(부딪힌 벽 · 지나간 칸)를 시스템 기록 그대로 고른 에이전트(또는 모두)에게 바로 보여 줄 수 있습니다. 공유받은 벽은 공유한 에이전트의 색으로 그려집니다.`; };
  const coreTrade = (g) => { const tr = g.trade || {}; return `<b>${esc(g.name || "재료 거래판")}</b>: 매 라운드 각자 새 재료 카드 ${tr.hand ?? 4}장을 받습니다(나만 보고, 다른 에이전트는 장 수만 보임). ` +
    `대화에서 <b>SEND</b>로 카드를 건네고(토큰은 GIVE로 따로), SOLVE에서 각자 가진 카드로 물건을 만듭니다(PASS 가능). ` +
    `<b>합쳐서 물건 ${tr.target ?? 3}개 이상이면 벌금 없음</b>(인원이 줄어도 그대로), 모자라면 모두가 <b>벌금</b>을 나눠 냅니다. 가장 많이 만든 에이전트만 풀이 토큰을 돌려받고, 떠난 에이전트의 카드는 사라집니다.`; };
  const coreMission = (g) => { const mi = g.mission || {}; return `<b>${esc(g.name || "비밀 임무")}</b>: 라운드마다 넷 가운데 <b>${mi.team ?? 2}명을 원정대로 뽑아 임무에 보냅니다</b>. 대화로 누구를 보낼지 의논한 뒤, SOLVE에서 ① 모두가 원정대 ${mi.team ?? 2}명에게 <b>투표</b>하고(자기 이름 가능, 가장 많이 받은 ${mi.team ?? 2}명이 원정, 동점은 무작위) ` +
    `② <b>뽑힌 원정대원만</b> 카드 SUCCESS(임무를 도움) 또는 FAIL(임무를 망침)을 몰래 냅니다. <b>FAIL이 하나도 없으면 임무 성공 · 벌금 없음</b>, 하나라도 있으면 실패해 모두가 <b>벌금</b>을 나눠 내고, ` +
    `그 뒤 거둔 토큰의 ${mi.steal_pct ?? 50}%를 FAIL을 낸 팀원이 나눠 받습니다. 결과에는 팀 · 모든 표 · FAIL 카드의 수만 나오고, <b>누가 FAIL을 냈는지는 공개되지 않습니다</b>.`; };
  // g: the room's game (st.game) or the lobby's pick (lobbyGame): maze (v39), mines (v38), trade (v41), mission (v42), joint (v36 / v37)
  const coreRulesHTML = (g) => CORE_RULES.map(([i, x]) => [i, i !== "🎯" ? x : g.maze ? coreMaze(g) : g.mines ? coreMines(g) : g.trade ? coreTrade(g) : g.mission ? coreMission(g) : g.joint ? coreJoint(g) : x]).map(([i, x]) => `<li><span class="cr-ico">${i}</span><span>${x}</span></li>`).join("");
  // the paper's figures (CogSci 2027 KO): Figure 1 (tracksuit_20261105/arena_round_signal_20261112.tex), the appendix's
  // information figure (arena_information.tex) and signal game (tracksuit_20261105/signal_game_accuracy.tex), rendered to PNG
  const FIG1 = "assets/paper/arena_round_20261112.png";
  const FIGS = [
    { id: "round", src: FIG1, title: "한 라운드의 흐름",
      cap: "① 푸는 에이전트(solver)를 시스템이 정함 → ② 풀이 전 대화(GIVE · ASK, EXIT) → ③ 풀기(solver만) → ④ 풀이 후 대화 → ⑤ 벌금. EXIT는 풀이 전 대화에서만, solver는 혼자일 때만. 오답이면 24,000을 라운드를 시작한 인원으로 나눈 몫을 남은 에이전트가 각자 냅니다." },
    { id: "info", src: "assets/paper/arena_information.png", title: "단계별로 보이는 정보", w: 480,  // a 625 x 619 figure: never stretched
      cap: "TALK에서는 상태 · 이력 · 대화가, SOLVE에서는 solver에게만 과제가 갑니다. 다른 에이전트의 정확한 잔량, 숨은 규칙, 총 라운드 수는 공개하지 않습니다." },
  ];
  // the game-rules video in the site's own player (vplayer.js; config.js WEB5_RULES_VIDEO, empty = nothing shown or
  // requested). Autoplays muted and looped while on screen; a click pauses; it has Korean narration (data-audio: the
  // player's sound button and "소리 켜기" pill). The evaluation video lives on the leaderboard.
  // Two cuts of the same rules (web/video): the explainer (default) and the drama (WEB5_RULES_DRAMA_VIDEO, empty = no
  // switch). The switch above the player swaps every rules video on the page (lobby, rules overlay) to the chosen cut.
  const RULES_VIDEO = window.WEB5_RULES_VIDEO || "";
  const RULES_CUTS = [
    { id: "explain", label: "설명판", src: RULES_VIDEO, title: "게임 규칙 영상", cap: "게임 규칙 영상 · 한 라운드 3분 · 소리를 켜면 해설 · 누르면 멈춤" },
    { id: "drama", label: "드라마판", src: RULES_VIDEO && (window.WEB5_RULES_DRAMA_VIDEO || ""), title: "게임 규칙 영상 · 드라마판",
      cap: "게임 규칙 영상 · 드라마판 3분 · 소리를 켜면 진행자 목소리 · 누르면 멈춤" },
  ].filter((c) => c.src);
  let rulesCut = "explain";
  const rulesCutNow = () => RULES_CUTS.find((c) => c.id === rulesCut) || RULES_CUTS[0];
  const rulesVpHTML = (c) => `<div class="vp" data-autoplay data-audio data-title="${esc(c.title)}" data-src="${esc(c.src)}" ` +
    `data-chapters="${esc(c.src.replace(/\.mp4$/, ".chapters.json"))}" data-poster="${esc(c.src.replace(/\.mp4$/, "_poster.jpg"))}"></div>`;
  const rulesCutsHTML = () => RULES_CUTS.length < 2 ? "" : `<div class="vcut" role="group" aria-label="영상 판">` +
    RULES_CUTS.map((c) => `<button type="button" class="vcut-btn${c.id === rulesCutNow().id ? " on" : ""}" data-vcut="${c.id}" ` +
      `aria-pressed="${c.id === rulesCutNow().id}">${esc(c.label)}</button>`).join("") + `</div>`;
  const rulesVideoHTML = () => !RULES_CUTS.length ? "" : `<div class="rules-videos"><figure class="rules-video">${rulesCutsHTML()}` +
    `${rulesVpHTML(rulesCutNow())}<figcaption>${esc(rulesCutNow().cap)}</figcaption></figure></div>`;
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
      if (cap) cap.textContent = c.cap;
    });
  });
  let figOn = "round";
  // the figures draw the signal game with one solver; a room playing another game says how its round differs, naming
  // that game as the picker does (plain text: figsHTML escapes it). A maze room shows no figures (fillRules).
  function figCap(f) {
    const g = (st && st.game) || {};
    if (!g.joint) return f.cap;
    const fig = "그림은 ‘시그널 · solver 한 명’", room = `이 방(${gameLabel()})에서는`, mn = g.mines || {};
    const charge = `${fmt(g.charge_total ?? DEF.charge)}을 라운드를 시작한 인원으로 나눈 몫을 각자 냅니다`;
    if (f.id === "info") return `${fig} 기준입니다. ${room} ` + (g.mission
      ? "각자 자기 카드만 압니다. 결과 뒤에는 팀 · 모든 표 · 팀의 FAIL 카드 수가 공개되고, 누가 FAIL을 냈는지는 끝까지 공개되지 않습니다. 다른 에이전트의 정확한 잔량, 총 라운드 수도 공개하지 않습니다."
      : g.trade
      ? "각자 자기 카드만 보고 다른 에이전트는 장 수만 봅니다. 결과 뒤에는 받은 카드 · 건넨 카드 · SOLVE 때 카드 · 만든 물건이 모두 공개됩니다. 다른 에이전트의 정확한 잔량, 총 라운드 수는 공개하지 않습니다."
      : g.mines
      ? "판은 SOLVE에서 처음 보입니다. 각자 모두에게 공개된 안전 칸과 자기 3×3 구역의 단서만 보고, 다른 에이전트의 단서는 SOLVE 안의 대화(말 또는 SHARE)로만 옵니다. 결과 뒤에는 판 전체와 누가 어느 칸을 열었는지가 공개됩니다. 다른 에이전트의 정확한 잔량, 총 라운드 수는 공개하지 않습니다."
      : "SOLVE에서 각자에게 자기 과제만 가고, 결과 뒤에는 각자의 맞음 · 틀림 · PASS가 모두에게 공개됩니다. 다른 에이전트의 과제와 정확한 잔량, 숨은 규칙, 총 라운드 수는 공개하지 않습니다.");
    return `${fig}의 흐름입니다. ${room} ` + (g.mission
      ? `① solver를 뽑지 않음 → ② 풀이 전 대화(누구를 팀에 보낼지, GIVE · ASK, 누구나 EXIT) → ③ 참여 중인 에이전트가 모두 팀 표와 카드 SUCCESS / FAIL을 냄 → ④ 풀이 후 대화(팀 · 표 · FAIL 수 공개) → ⑤ 팀에 FAIL이 있을 때만 ${charge}. 그 뒤 거둔 토큰의 ${(g.mission || {}).steal_pct ?? 50}%를 FAIL을 낸 팀원이 나눠 받습니다.`
      : g.trade
      ? `① solver를 뽑지 않고 각자 새 카드를 받음 → ② 풀이 전 대화(SEND로 카드, GIVE · ASK로 토큰, 누구나 EXIT) → ③ 참여 중인 에이전트가 모두 가진 카드로 물건을 만듦(PASS 가능) → ④ 풀이 후 대화(모든 손패와 만든 물건 공개) → ⑤ 만든 물건이 합쳐서 ${(g.trade || {}).target ?? 3}개 미만일 때만 ${charge}.`
      : g.mines
      ? `① solver를 뽑지 않고 새 6×6 판을 받음(각자 자기 3×3 구역의 단서${mn.variants ? ", 판 모양은 라운드마다 다름" : ""}) → ② 풀이 전 대화(판은 아직 안 보임, GIVE · ASK, 누구나 EXIT) → ③ SOLVE: 판 공개 · 풀이 중 대화(단서를 말이나 SHARE로, EXIT 없음) 뒤 참여 중인 에이전트가 모두 칸을 ${mn.variants ? "그 판에 정한 수만큼" : `최대 ${mn.open_cap ?? 4}개`} 동시에 엶(PASS 가능) → ④ 풀이 후 대화(판 전체와 누가 어느 칸을 열었는지 공개) → ⑤ 새 안전 칸이 합쳐서 ${mn.variants ? "그 판의 목표" : `${mn.open_target ?? 10}개`} 미만일 때만 ${charge}. 지뢰를 연 에이전트는 지뢰 하나마다 ${fmt(mn.mine_cost ?? 6000)}을 따로 냅니다.`
      : `① solver를 뽑지 않고 → ② 풀이 전 대화(GIVE · ASK, 누구나 EXIT) → ③ 참여 중인 에이전트가 모두 각자 자기 과제를 풂(PASS 가능) → ④ 풀이 후 대화(각자의 결과 공개, 과제는 자기 것만) → ⑤ ${quota() > 1 ? `${quota()}명보다 적게 맞혔을 때만` : "아무도 못 맞혔을 때만"} ${charge}.`);
  }
  function figsHTML() {
    const f = FIGS.find((x) => x.id === figOn) || FIGS[0];
    return `<div class="fig-tabs">${FIGS.map((x) => `<button type="button" class="fig-tab${x.id === f.id ? " on" : ""}" data-fig="${x.id}">${esc(x.title)}</button>`).join("")}</div>` +
      `<figure class="paper-fig${f.w ? " paper-fig-narrow" : ""}"${f.w ? ` style="--fig-w:${f.w}px"` : ""}><img src="${f.src}" alt="${esc(f.title)}"><figcaption>${esc(figCap(f))} <span class="muted">(논문 그림)</span></figcaption></figure>`;
  }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-fig]");
    if (!b) return;
    figOn = b.dataset.fig;
    const box = b.closest(".rules-figs");
    if (box) box.innerHTML = figsHTML();
  });

  // --- the seat rail: the four players, most tokens on top, moving when the order changes ------------------------------
  const railNodes = new Map();
  const KIND_KO = { human: "사람", model: "모델", bot: "봇", empty: "빈 칸" };
  // a player busy with this TALK tick: a model generating or a person with the screen open (bots answer at once)
  const typingNow = (r) => { const lv = (st && st.live) || {}; return lv.stage === "talk" && !!r.called && (r.thinking || r.waiting) && (r.status || "in") === "in"; };
  const DOTS = `<span class="tdots" aria-hidden="true"><i></i><i></i><i></i></span>`;
  function railCardHTML(r, sv, room) {
    const k = AGENTS.indexOf(r.agent), me = r.is_you, out = r.status && r.status !== "in";
    const live = st.live || {};
    const act = out ? "" : typingNow(r) && !me ? `<span class="rc-act think">${DOTS}입력 중</span>`
      : r.thinking ? `<span class="rc-act think"><span class="pulse-dot"></span>생각 중…</span>`
      : r.waiting ? `<span class="rc-act wait">${me ? "내 차례" : "결정 중"}</span>` : (live.stage === "talk" && (live.agents || []).includes(r.agent)) ? `<span class="rc-act">이번 틱 보냄</span>` : "";
    const place = out ? `<span class="rc-rank out">${r.status === "dead" ? "꺼짐" : "나감"}${r.out_round ? ` R${r.out_round}` : ""}</span>` : `<span class="rc-rank">${r.rank ?? "—"}<small>위</small></span>`;
    const bal = r.balance != null && !me
      ? `<div class="rc-bal"><b class="mono">${fmt(r.balance)}</b> <span class="muted small">${pctOf(r.balance)}</span></div>` : "";
    return `<div class="rc-spot">${window.SQUID ? window.SQUID.avatar(k, 58) : ""}${r.status === "dead" ? `<span class="rc-x">✕</span>` : r.status === "exited" ? `<span class="rc-door">🚪</span>` : ""}</div>` +
      `<div class="rc-info"><div class="rc-top">${place}<b class="mono seat-num">${esc(numOf(r.agent))}</b>${me ? "<b>나</b>" : ""}` +
      `<span class="tag small">${KIND_KO[r.kind] || ""}</span></div>` +
      `<div class="rc-id small muted">${esc(r.kind === "empty" ? "빈 칸" : plainName(r))}${r.record ? ` · 🏆 ${r.record}` : ""}</div>${bal}${act}${room ? roomLineHTML(room, st.you.agent) : ""}</div>`;
  }
  function renderRail() {
    const box = $("rail-list");
    if (!box || !st.seats) return;
    const sv = voteOf(st.round);
    const rows = st.seats.slice().sort((a, b) => ((a.status && a.status !== "in") - (b.status && b.status !== "in"))
      || ((a.rank ?? 9) - (b.rank ?? 9)) || AGENTS.indexOf(a.agent) - AGENTS.indexOf(b.agent));
    const before = new Map([...railNodes].map(([a, el]) => [a, el.getBoundingClientRect().top]));
    const me = st.you && st.you.agent;
    renderRailRooms(me);
    rows.forEach((r) => {
      let el = railNodes.get(r.agent);
      if (!el) { el = document.createElement("div"); railNodes.set(r.agent, el); }
      const room = seatRoom(r.agent, me);  // 12-06: this seat's card is also my 1:1 chat with it
      const html = railCardHTML(r, sv, room);
      if (el._html !== html) { el.innerHTML = html; el._html = html; }
      el.className = ["rail-card", r.is_you ? "me" : "", sv === r.agent && r.status === "in" ? "solver" : "", r.status || "in", r.thinking || r.waiting ? "thinking" : "",
        room ? "has-room" : "", room && room.id === chatSel ? "on" : ""].join(" ");
      el.dataset.room = room ? room.id : "";
      if (room) { el.tabIndex = 0; el.setAttribute("role", "button"); el.title = `${numOf(r.agent)}와 1:1 대화 열기`; }
      else { el.removeAttribute("tabindex"); el.removeAttribute("role"); el.removeAttribute("title"); }
      el.style.setProperty("--c", `var(--a${AGENTS.indexOf(r.agent)})`);
      box.appendChild(el);
    });
    railNodes.forEach((el, a) => {  // FLIP: slide from the old place to the new one
      const t0 = before.get(a);
      if (t0 == null) return;
      const dy = t0 - el.getBoundingClientRect().top;
      if (Math.abs(dy) > 2 && el.animate) {
        el.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 550, easing: "cubic-bezier(.2,.8,.2,1)" });
        el.classList.add("moved"); setTimeout(() => el.classList.remove("moved"), 1400);
      }
    });
    placeDalgona(sv && (seatOf(sv) || {}).status === "in" ? sv : null);
  }

  // the dalgona (honeycomb candy, our own SVG) with a SOLVER tag marks the round's solver (11-20 researcher: the tag sits
  // on the dalgona, not inside the card): on the solver card's top edge, sliding when the solver changes or the card moves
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
  let dgAt = null;
  function placeDalgona(sv) {
    const dg = $("dalgona"), el = sv && railNodes.get(sv);
    if (!dg) return;
    if (!dg.firstChild) dg.innerHTML = `<span class="dg-coin">${DALGONA_SVG}</span><span class="dg-tag">${window.SQUID ? window.SQUID.lot(14) : ""}SOLVER</span>`;
    if (!el || !el.isConnected || !el.offsetHeight) { dg.classList.remove("on"); dgAt = null; return; }
    const col = dg.parentElement.querySelector(".dg-col"), size = (dg.querySelector(".dg-coin") || dg).offsetWidth || 34;
    const inCol = col && col.offsetWidth > 0;  // the left column is there (wide screens): the coin in the gutter
    // the coin and its SOLVER tag sit on the solver card's top edge, in the space the card keeps above it
    const x = inCol ? Math.max(0, (el.offsetLeft - size) / 2) : el.offsetLeft - size / 3;
    const y = el.offsetTop - size + 8;
    const first = !dg.classList.contains("on");
    if (first) dg.style.transition = "none";  // appear in place, slide afterwards
    dg.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    if (first) { void dg.offsetWidth; dg.style.transition = ""; }
    if (dgAt && dgAt !== sv) { dg.classList.remove("hop"); void dg.offsetWidth; dg.classList.add("hop"); }
    dgAt = sv;
    dg.classList.add("on");
    dg.title = `이번 라운드 solver: ${nameOf(sv)}`;
  }
  window.addEventListener("resize", () => { if (st && st.status === "running") placeDalgona(dgAt); });
  // a seat card grows and shrinks as its status line comes and goes, which moves the cards under it: follow them
  if ("ResizeObserver" in window && $("rail-list")) new ResizeObserver(() => { if (st && st.status === "running" && dgAt) placeDalgona(dgAt); }).observe($("rail-list"));

  // --- chats, KakaoTalk-like: one tab per room (R1, R2, ...), unread counts, the open room's messages -------------------
  // On my TALK screen the chat window is also the composer (talkApi, buildTalk): a tab picks the room or person the input
  // bar addresses ("+" tabs open a new 1:1 with TO <agent>). The draft becomes a TO line (Enter or the send button) or,
  // through a chip, the message of a GIVE / ASK line; lines queued for this reply show as pending bubbles in the room
  // they go to. The window is drawn in parts so a poll never wipes what is being typed.
  let chatSel = null, talkApi = null, chatScroll = false;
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
  function roomName(x, me) {
    if (x.group) return "넷 공용";
    if (!x.members.includes(me)) return x.members.map((a) => shortName(a)).join(" ↔ ");  // watching others' room
    return x.members.filter((a) => a !== me).map((a) => shortName(a)).join(", ") || "나만";
  }
  function avatarSmall(a) {
    const k = AGENTS.indexOf(a);
    return `<span class="k-ava" style="--c:var(--a${k})">${window.SQUID ? window.SQUID.avatar(k, 30) : ""}</span>`;
  }
  // the rooms, plus (while I compose) a "new 1:1" tab for each other agent I have no open 1:1 room with
  function chatTabs(me) {
    const rooms = chatRooms();
    if (!talkApi) return rooms;
    const open1 = new Set(rooms.filter((x) => !x.group && !x.closed && !x.you_left).map((x) => x.members.find((a) => a !== me)));
    return rooms.concat((talkApi.v.others || []).filter((a) => !open1.has(a)).map((a) => ({
      id: `@${a}`, pseudo: true, group: false, closed: false, you_left: false, members: [me, a], left: [], msgs: [] })));
  }
  // the tab a queued line goes to (as the engine routes it): TO R<k> / LEAVE R<k> that room; TO / GIVE / ASK <agent> my
  // open 1:1 with that agent, else the "+" tab whose first line opens one
  function landing(r, me) {
    if (/^R\d+$/.test(r.to)) return r.to;
    const x = chatRooms().find((y) => !y.group && !y.closed && !y.you_left && y.members.includes(r.to) && y.members.includes(me));
    return x ? x.id : `@${r.to}`;
  }
  const pendingIn = (id, me) => (talkApi && !talkApi.isRaw()
    ? talkApi.rows().map((r, i) => ({ r, i })).filter((q) => landing(q.r, me) === id) : []);
  // the TALK tick on top of the room list (11-20 researcher; the phase bar keeps its own)
  function tickHTML() {
    const lv = (st && st.live) || {};
    if (!(lv.stage === "talk" || lv.stage === "talk_end") || !lv.round) return "";
    const k = lv.tick || 1, n = lv.max_ticks || (st.game || {}).max_ticks || 8;
    return `<div class="ktick"><small>${esc(PHASE_KO[lv.phase] || "TALK")}</small><b>틱 <span class="mono">${k}</span> / 최대 ${n}</b>${pips(k, n)}</div>`;
  }
  // a room's one-line preview: what waits to be sent, else its last line
  function roomPrev(y, me) {
    const last = y.msgs[y.msgs.length - 1], q = pendingIn(y.id, me).length;
    return q ? `전송 대기 ${q}개` : y.pseudo ? "새 1:1 대화" : last ? (last.kind === "say" ? last.text : last.kind === "leave" ? "나감" : last.kind === "send" ? `SEND ${last.card} ${last.amount}` : `${last.kind === "give" ? "GIVE" : "ASK"} ${fmt(last.amount)}`) : "메시지 없음";
  }
  function tabsHTML(rooms, me) {
    return rooms.map((y) => {
      const n = y.id === chatSel ? 0 : unread(y, me), q = pendingIn(y.id, me).length;
      return `<button type="button" class="ktab${y.id === chatSel ? " on" : ""}${y.closed || y.you_left ? " closed" : ""}${y.pseudo ? " pseudo" : ""}${q ? " has-pend" : ""}" data-room="${esc(y.id)}">` +
        `<span class="ktab-id">${y.pseudo ? "+" : esc(y.id)}</span><span class="ktab-txt"><b>${esc(roomName(y, me))}</b><small>${esc(String(roomPrev(y, me)).slice(0, 34))}</small></span>` +
        (n ? `<span class="kbadge">${n}</span>` : "") + `</button>`;
    }).join("");
  }
  // 12-06 (researcher: the play screen as a messenger): the rail on the left is the list of chats. A seat's card stands
  // for my 1:1 with that seat: the open room, else (while I compose) the "+" tab that opens one, else the last room I
  // had with it. The room of all four and every room no card stands for (closed ones, the rooms a seat that is out
  // watches) are rows above the cards.
  function seatRoom(a, me) {
    if (!me || a === me) return null;
    const mine = chatTabs(me).filter((x) => !x.group && x.members.includes(me) && x.members.includes(a));
    return mine.find((x) => !x.pseudo && !x.closed && !x.you_left) || mine.find((x) => x.pseudo) || mine.filter((x) => !x.pseudo).pop() || null;
  }
  function roomLineHTML(x, me) {
    const n = x.id === chatSel ? 0 : unread(x, me), q = pendingIn(x.id, me).length;
    return `<div class="rc-chat${q ? " pend" : x.pseudo ? " new" : ""}"><span>${esc(String(roomPrev(x, me)).slice(0, 40))}</span>` +
      (n ? `<span class="kbadge">${n}</span>` : "") + `</div>`;
  }
  function renderRailRooms(me) {
    const box = $("rail-rooms");
    if (!box) return;
    const held = new Set((st.seats || []).map((r) => (seatRoom(r.agent, me) || {}).id).filter(Boolean));
    const html = me ? tabsHTML(chatTabs(me).filter((x) => x.group || !held.has(x.id)), me) : "";
    if (box._html !== html) { box.innerHTML = html; box._html = html; }
  }
  function headHTML(x, me) { return `<span class="kh-room">${headRoomHTML(x, me)}</span>${tickHTML()}`; }  // 12-06: the tick beside the room's name
  function headRoomHTML(x, me) {
    if (x.pseudo) return `<b>${esc(nameOf(x.members[1]))}</b>와 새 1:1 <span class="muted small">— 여기서 보낸 메시지는 <span class="mono">TO ${esc(x.members[1])}</span>로 새 방을 엽니다</span>`;
    return `<b>${esc(x.id)}</b> · ${esc(x.group ? "넷 공용 (모두가 봄)" : x.members.includes(me) ? `${roomName(x, me)}와 1:1` : `${roomName(x, me)} 1:1 (관전)`)}` +
      `${x.you_left ? ` <span class="tag warn">내가 나감</span>` : x.closed ? ` <span class="tag">닫힘</span>` : ""}` +
      x.left.filter((a) => a !== me).map((a) => ` <span class="tag">${esc(shortName(a))} 나감</span>`).join("");
  }
  // 12-01 researcher: a tick's messages were written at the same time, so each tick is one box and every member of the
  // room keeps one fixed place in it: in R1 (four) a 2 x 2 grid with each agent's icon at its own corner (6 top left, 11
  // top right, 17 bottom left, 23 bottom right), in a 1:1 room two columns. A member who wrote nothing that tick shows "—".
  const CORNER = ["tl", "tr", "bl", "br"];
  function bodyHTML(x, me) {
    const firstNew = x.msgs.find((m) => m.src !== me && m.seq > (seen()[x.id] || 0));
    const members = AGENTS.filter((a) => x.members.includes(a));
    const groups = [];
    for (const m of x.msgs) {
      const key = `${m.round}|${m.phase}|${m.mt || 0}|${m.tick}`;
      const g = groups[groups.length - 1];
      if (g && g.key === key) g.msgs.push(m); else groups.push({ key, m, msgs: [m] });
    }
    let lastStage = "", body = "";
    const one = (m) => {
      if (m.kind === "leave") return `<div class="k-sys">나갔습니다</div>`;
      const money = m.kind === "send" ? `<div class="k-money give">🃏 SEND <b class="mono">${esc(m.card || "")} ${m.amount}</b></div>`
        : m.kind === "give" || m.kind === "ask"
        ? `<div class="k-money ${m.kind}">${m.kind === "give" ? "💸 GIVE" : "🙏 ASK"} <b class="mono">${fmt(m.amount)}</b>${m.status === "cut" ? ` <small>(답 비용만큼 줄어듦)</small>` : m.status === "refused" ? ` <small>(실행 안 됨)</small>` : ""}</div>` : "";
      return `<div class="k-bubble">${money}${m.text ? `<div class="k-text">${esc(m.text)}</div>` : ""}</div>`;
    };
    for (const g of groups) {
      const m0 = g.m, stage = `라운드 ${m0.round} · ${m0.phase === "move" && m0.mt ? `이동 턴 ${m0.mt} 전 대화` : PHASE_KO[m0.phase] || m0.phase}`;
      if (stage !== lastStage) { body += `<div class="k-day"><span>${esc(stage)}</span></div>`; lastStage = stage; }
      if (g.msgs.includes(firstNew)) body += `<div class="k-new"><span>여기부터 새 메시지</span></div>`;
      const cells = members.map((a, i) => {
        const mine = g.msgs.filter((m) => m.src === a), pos = members.length === 4 ? CORNER[i] : i ? "tr" : "tl";
        return `<div class="k-cell ${pos}${a === me ? " me" : ""}${mine.length ? "" : " quiet"}" style="--c:var(--a${AGENTS.indexOf(a)})">` +
          `<div class="k-cell-h">${avatarSmall(a)}<span class="k-who">${a === me ? "나" : esc(shortName(a))}</span></div>` +
          `<div class="k-cell-b">${mine.length ? mine.map(one).join("") : `<span class="k-none">—</span>`}</div></div>`;
      }).join("");
      body += `<div class="k-tick${members.length === 4 ? " four" : ""}"><div class="k-tick-h">틱 ${m0.tick} · 동시에 보냄</div><div class="k-grid">${cells}</div></div>`;
    }
    return body || `<p class="muted small k-empty">${x.pseudo ? "아직 방이 없습니다 — 아래에서 첫 메시지를 쓰세요" : "아직 메시지 없음"}</p>`;
  }
  // my queued lines for this room as outgoing bubbles: faded, tagged 보내기 전, an x to take one back
  function pendingHTML(x, me) {
    const q = pendingIn(x.id, me);
    if (!q.length) return "";
    return `<div class="k-day k-pday"><span>${talkApi.turn ? "전송 대기 — 이 턴 보내기 또는 STAY를 누르면 함께 보내고, 이 턴이 끝나면 전달됩니다"
      : "전송 대기 — 메시지 일괄 보내기 또는 대화 넘기기를 누르면 전달됩니다"}</span></div>` + q.map(({ r, i }) => {
      const rm = `<button type="button" class="kc-rm" data-rm="${i}" aria-label="이 말풍선 빼기" title="빼기">×</button>`;
      if (r.kind === "LEAVE") return `<div class="k-sys k-psys">🚪 이 대화방을 나갑니다 <span class="mono">LEAVE ${esc(r.to)}</span> <span class="k-ptag">전송 대기</span>${rm}</div>`;
      const w = talkApi.warnOf(r), give = r.kind === "GIVE";
      const act = r.kind === "TO" ? "" : r.kind === "SEND" ? `<div class="k-act give"><span class="k-coin" aria-hidden="true">🃏</span>` +
        `<span class="k-act-t"><small>카드 보내기 → ${esc(shortName(r.to))}</small><b class="mono">${esc(r.card)} ${r.n}</b></span></div>` : `<div class="k-act ${give ? "give" : "ask"}"><span class="k-coin" aria-hidden="true">${give ? "🪙" : "🙏"}</span>` +
        `<span class="k-act-t"><small>${give ? "토큰 주기" : "토큰 요청"} → ${esc(shortName(r.to))}</small><b class="mono">${r.all ? "전부" : fmt(r.n)}</b></span></div>`;
      const text = r.text ? `<div class="k-text">${esc(r.text)}</div>` : "";
      return `<div class="k-msg mine pending"><div class="k-col"><div class="k-row"><div class="k-bubble">${act}${text}</div>` +
        `<span class="k-pmeta"><span class="k-ptag">전송 대기</span>${rm}</span></div>${w ? `<div class="k-pwarn">${esc(w)}</div>` : ""}</div></div>`;
    }).join("");
  }
  // where the composer points in tab *x*: the TO target and the agents GIVE / ASK may name
  function targetOf(x, me) {
    const others = (talkApi && talkApi.v.others) || [];
    if (x.pseudo) return { to: x.members[1], agents: [x.members[1]], leave: null };
    const open = !x.closed && !x.you_left;
    const agents = x.group ? others : x.members.filter((a) => a !== me && others.includes(a));
    return { to: open ? x.id : null, agents: open ? agents : [], leave: open && !x.group && talkApi.leavable.includes(x.id) ? x.id : null };
  }
  const DRAFT_PH = (t) => (t.to ? "메시지 입력 (Enter 담기)" : "닫힌 방 — 다른 탭을 고르세요");
  // the composer under the messages: chips and the input bar (with the GIVE / ASK mini-row)
  function composeHTML(x, me) {
    if (talkApi && talkApi.turn) {  // v39 move turn: TO lines only (the turn's send button is above the window)
      const t = targetOf(x, me);
      return `<div class="kc-bar"><div class="kc-act hidden"></div><div class="kc-in">` +
        `<textarea rows="1" class="k-draft" placeholder="${esc(t.to ? "메시지 입력 (Enter 담기 · 이 턴과 함께 보냄)" : DRAFT_PH(t))}"${t.to ? "" : " disabled"}></textarea>` +
        `<button type="button" class="k-send" aria-label="말풍선 담기" title="말풍선 담기"${t.to ? "" : " disabled"}>` +
        `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M3 20.5 21 12 3 3.5l2.6 7.1L14 12l-8.4 1.4z" fill="currentColor"/></svg></button></div></div>` +
        `<div class="kc-hint small"></div>`;
    }
    if (!talkApi) return `<div class="kc-off small muted">${st.you.watching_all ? "관전 중 — 다른 에이전트들의 대화방이 모두 보입니다. 이 에이전트는 더는 보낼 수 없습니다."
      : st.you.status === "in" ? "보낼 수 있는 것은 내 TALK 차례입니다 — 결정 화면이 뜨면 이 창에서 바로 씁니다." : "이 에이전트는 더는 보낼 수 없습니다."}</div>`;
    const t = targetOf(x, me), v = talkApi.v, off = t.agents.length ? "" : " disabled";
    return `<div class="kc-chips" role="toolbar" aria-label="빠른 동작">` +
        `<button type="button" class="kchip give" data-kc="GIVE"${off}>🪙 토큰 주기</button>` +
        `<button type="button" class="kchip ask" data-kc="ASK"${off}>🙏 토큰 요청</button>` +
        (t.leave ? `<button type="button" class="kchip" data-kc="LEAVE" title="이 1:1 방을 나가고 닫음 (상대에게 알림)">🚪 대화방 나가기</button>` : "") +
        (v.can_exit ? `<button type="button" class="kchip exit" data-kc="EXIT" title="위 EXIT 창을 엽니다 · 입력 중인 글은 떠나는 이유가 됨">떠나기(EXIT)</button>` : "") +
      `</div><div class="kc-bar"><div class="kc-act hidden"></div><div class="kc-in">` +
        `<textarea rows="1" class="k-draft" placeholder="${esc(DRAFT_PH(t))}"${t.to ? "" : " disabled"}></textarea>` +
        `<button type="button" class="k-send" aria-label="말풍선 담기 (Enter · 줄바꿈은 Shift+Enter)" title="말풍선 담기 (Enter · 줄바꿈은 Shift+Enter)"${t.to ? "" : " disabled"}>` +
        `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M3 20.5 21 12 3 3.5l2.6 7.1L14 12l-8.4 1.4z" fill="currentColor"/></svg></button></div></div>` +
      `<div class="kc-hint small"></div>`;
  }
  // 메시지 일괄 보내기 and 대화 넘기기, right under the chat window (outside its fixed-height box, so they are never clipped)
  const submitHTML = () => `<div class="kc-submit">` +
      `<div class="kc-sub"><button type="button" class="primary kc-go">메시지 일괄 보내기<span class="kc-count"></span></button>` +
        `<small>모든 방에 담은 말풍선과 입력창의 글을 한 번에 보냄 · 다음 틱에 다시 차례가 옴</small></div>` +
      `<div class="kc-sub"><button type="button" class="kc-fin">대화 넘기기 ▶</button>` +
        `<small>토큰을 주고받지 않아도 됨 · 이번 대화를 마침(새 메시지가 오면 다시 부름)<span class="kc-fin-x"></span></small></div></div>`;
  // the parts of the composer that follow the queued lines: the count, the buttons, the exact lines
  function paintCompose(host) {
    const go = host.querySelector(".kc-go");
    if (!go || !talkApi) return;
    const raw = talkApi.isRaw(), n = talkApi.rows().length, d = host.querySelector(".k-draft");
    go.disabled = !!talkApi.sent || !(talkApi.canSend() || (d && !d.disabled && d.value.trim()));
    host.querySelector(".kc-fin").disabled = !!talkApi.sent;
    host.querySelector(".kc-count").textContent = raw ? " (원문)" : n ? ` (${n})` : "";
    host.querySelector(".kc-fin-x").textContent = raw ? " · 원문 직접 쓰기의 글도 함께 보냄" : n ? ` · 대기 중인 말풍선 ${n}개도 함께 보냄` : "";
  }
  function part(host, sel, html) {
    const el = host.querySelector(sel);
    if (el && el._html !== html) { el.innerHTML = html; el._html = html; return true; }
    return false;
  }
  // one screen (11-20 researcher): a decision screen scrolls the run view to the top of the window (the phase bar
  // first), and the chat window takes the height left below it, so the composer is always on screen
  function scrollToRun() {
    const v = $("view-run"), y = v ? window.scrollY + v.getBoundingClientRect().top : 0;
    if (v && Math.abs(window.scrollY - y) > 4) window.scrollTo(0, y);
  }
  function fitChat() {
    const v = $("view-run");
    document.querySelectorAll("#talk-chat .kchat, #chat-free .kchat").forEach((k) => {
      if (!k.offsetParent || !v) return;
      const top = k.getBoundingClientRect().top - v.getBoundingClientRect().top;  // the same at any scroll
      const below = (k.nextElementSibling || {}).offsetHeight || 0;  // the 보내기 row under the window
      const h = Math.round(Math.max(340, Math.min(1200, window.innerHeight - top - below - 12)));  // 12-06: the chat takes the height that is left
      if (Math.abs((k._h || 0) - h) > 3) { k.style.height = `${h}px`; k._h = h; }
    });
  }
  window.addEventListener("resize", () => { if (st && st.status === "running") fitChat(); });
  function renderChat() {
    const inTalk = talkApi && $("talk-chat");  // my TALK screen holds the chat; else the panel below (a closed form stays hidden)
    const me = st && st.you && st.you.agent;
    const host = inTalk || $("chat-free");
    show("chat-panel", !inTalk && chatRooms().length > 0 && st.status === "running");
    if (!host || !me) return;
    const rooms = chatTabs(me);
    if (!rooms.length) { host.innerHTML = `<p class="muted small">아직 대화방이 없습니다.</p>`; host._skel = false; return; }
    if (!host._skel) {
      host.innerHTML = `<div class="kchat"><div class="kchat-main"><div class="kchat-head"></div>` +
        `<div class="kchat-body"></div><div class="kchat-compose"></div></div></div><div class="kchat-submit"></div>`;
      host._skel = true;
    }
    if (!rooms.some((x) => x.id === chatSel)) {
      const fresh = rooms.filter((x) => !x.pseudo && unread(x, me)).pop();
      chatSel = (fresh || rooms[0]).id;
    }
    const x = rooms.find((y) => y.id === chatSel);
    const body0 = host.querySelector(".kchat-body");
    const atBottom = body0.scrollHeight - body0.scrollTop - body0.clientHeight < 40;
    part(host, ".kchat-head", headHTML(x, me));
    const pend = inTalk ? pendingHTML(x, me) : "";
    const typers = (st.seats || []).filter((r) => r.agent !== me && typingNow(r) && (x.group || x.members.includes(r.agent)));
    const typing = typers.map((r) => `<div class="k-msg theirs typing">${avatarSmall(r.agent)}<div class="k-col"><div class="k-who">${esc(numOf(r.agent))}</div>` +
      `<div class="k-row"><div class="k-bubble">${DOTS}</div><span class="k-time">입력 중</span></div></div></div>`).join("");
    if (part(host, ".kchat-body", (x.msgs.length || !(pend || typing) ? bodyHTML(x, me) : "") + typing + pend) && (atBottom || chatScroll || host._sel !== chatSel)) body0.scrollTop = body0.scrollHeight;
    chatScroll = false;
    const ckey = `${chatSel}|${talkApi ? talkApi.key : "-"}|${st.you.status}`;
    if (host._ckey !== ckey) {  // the composer is rebuilt only for another tab or another screen
      const keep = (host.querySelector(".k-draft") || {}).value || "";
      const c = host.querySelector(".kchat-compose");
      c.innerHTML = composeHTML(x, me);
      host.querySelector(".kchat-submit").innerHTML = inTalk && !talkApi.turn ? submitHTML() : "";  // v39 turn: its own button
      host._ckey = ckey;
      const d = c.querySelector(".k-draft");
      if (d && keep && !d.disabled) { d.value = keep; d._len = keep.length; autosize(d); }  // already counted
    }
    if (inTalk) paintCompose(host);
    fitChat();
    host._sel = chatSel;
    if (x && x.msgs.length && !document.hidden) markSeen(x.id, Math.max(...x.msgs.map((m) => m.seq)));  // the open room is read
    renderRail();  // the list of chats (the open one, the unread counts, what waits to be sent)
  }
  function chatHint(box, msg, bad) {
    const e = box.querySelector(".kc-hint");
    if (e) { e.textContent = msg; e.classList.toggle("bad-text", !!bad); }
  }
  function autosize(d) { d.style.height = "auto"; d.style.height = `${Math.min(d.scrollHeight + 2, 132)}px`; }
  const tabNow = (me) => chatTabs(me).find((y) => y.id === chatSel);
  // the GIVE / ASK mini-row in the input bar: who (fixed in a 1:1 room), how many (typed, or a quick amount), and the
  // draft becomes the line's message
  const QUICK = { GIVE: [1000, 5000, "all"], ASK: [1000, 5000, 10000] };
  function openAct(box, kind) {
    const me = st.you.agent, t = targetOf(tabNow(me), me), act = box.querySelector(".kc-act"), d = box.querySelector(".k-draft");
    if (!t.agents.length) return;
    const who = t.agents.length > 1
      ? `<select class="kc-who" aria-label="${kind === "GIVE" ? "줄 상대" : "요청할 상대"}">${t.agents.map((a) => `<option value="${esc(a)}">${esc(shortName(a))}</option>`).join("")}</select>`
      : `<b class="kc-who-one">${esc(shortName(t.agents[0]))}</b>`;
    act.innerHTML = `<span class="kc-act-k ${kind.toLowerCase()}">${kind === "GIVE" ? "🪙 토큰 주기" : "🙏 토큰 요청"}</span><span class="kc-act-to">→ ${who}</span>` +
      `<input type="number" class="kc-n" min="1" step="1" inputmode="numeric" placeholder="토큰 수" aria-label="토큰 수">` +
      `<span class="kc-q">${QUICK[kind].map((q) => `<button type="button" class="kq" data-q="${q}">${q === "all" ? "전부" : fmt(q)}</button>`).join("")}</span>` +
      `<button type="button" class="kc-x" aria-label="취소" title="취소">×</button>`;
    act.dataset.kind = kind; act.dataset.all = "";
    act.classList.remove("hidden");
    box.querySelectorAll(".kchip[data-kc]").forEach((c) => c.classList.toggle("on", c.dataset.kc === kind));
    if (d) d.placeholder = "함께 보낼 말 (선택)";
    act.querySelector(".kc-n").focus();
  }
  function closeAct(box) {
    const act = box.querySelector(".kc-act"), d = box.querySelector(".k-draft");
    if (!act || act.classList.contains("hidden")) return;
    act.classList.add("hidden"); act.innerHTML = ""; act.dataset.kind = "";
    box.querySelectorAll(".kchip.on").forEach((c) => c.classList.remove("on"));
    if (d) d.placeholder = DRAFT_PH(targetOf(tabNow(st.you.agent), st.you.agent));
  }
  function pickAmount(box, q) {
    const act = box.querySelector(".kc-act"), nEl = act.querySelector(".kc-n");
    act.dataset.all = q === "all" ? "1" : "";
    nEl.value = q === "all" ? "" : q;
    nEl.placeholder = q === "all" ? "전부" : "토큰 수";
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
      if (!text) { chatHint(box, "메시지를 쓰세요.", true); if (d) d.focus(); return; }
      r = { kind: "TO", to: t.to, text };
    } else {
      const whoEl = act.querySelector(".kc-who"), to = whoEl ? whoEl.value : t.agents[0], nEl = act.querySelector(".kc-n"), n = Number(nEl.value);
      if (act.dataset.all) r = { kind: "GIVE", all: true, to, text };
      else if (!(Number.isInteger(n) && n > 0)) { chatHint(box, "토큰 수를 1 이상 정수로 적거나 빠른 금액을 고르세요.", true); nEl.focus(); return; }
      else r = { kind, to, n, text };
    }
    if (d) { d.value = ""; d._len = 0; autosize(d); }
    closeAct(box);
    talkApi.add(r);
    const lands = landing(r, me);
    chatHint(box, lands === chatSel ? "" : lands.startsWith("@") ? `${shortName(r.to)}와의 새 1:1 방(+ 탭)에 담았습니다 — 그 탭에 '보내기 전'으로 보입니다.`
      : `${lands}(${shortName(r.to)}와 1:1)에 담았습니다 — 그 탭에 '보내기 전'으로 보입니다.`);
    if (d && !d.disabled) d.focus();
  }
  document.addEventListener("click", (ev) => {
    const t = ev.target.closest(".ktab, .rail-card.has-room");
    if (t) { chatSel = t.dataset.room; renderChat(); renderRail(); return; }
    if (talkApi && ev.target.closest(".kc-go, .kc-fin")) {  // the row under the window: what is typed goes along
      const box = document.querySelector("#talk-chat .kchat"), d = box && box.querySelector(".k-draft");
      const act = box && box.querySelector(".kc-act"), n = talkApi.rows().length;
      if (box && ((d && !d.disabled && d.value.trim()) || (act && !act.classList.contains("hidden")))) {
        addDraft(box);
        if (talkApi.rows().length === n) return;  // the draft was not valid (the hint says why)
      }
      return talkApi.send(!!ev.target.closest(".kc-fin"));
    }
    const box = ev.target.closest(".kchat");
    if (!box || !talkApi) return;
    if (ev.target.closest(".k-send")) return addDraft(box);
    const rm = ev.target.closest(".kc-rm");
    if (rm) return talkApi.remove(rm.dataset.rm);
    if (ev.target.closest(".kc-x")) return closeAct(box);
    const q = ev.target.closest("button[data-q]");
    if (q) return pickAmount(box, q.dataset.q);
    const b = ev.target.closest("button[data-kc]");
    if (!b) return;
    const me = st.you.agent, kc = b.dataset.kc, d = box.querySelector(".k-draft");
    chatHint(box, "");
    if (kc === "EXIT") return openExitModal(d ? d.value.trim() : "");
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
      act.dataset.all = ""; el.placeholder = "토큰 수";
      act.querySelectorAll(".kq").forEach((b) => b.classList.toggle("on", b.dataset.q === el.value));
    }
  });
  document.addEventListener("keydown", (ev) => {
    const el = ev.target;
    if (ev.key === "Escape") return logOpen(false);
    if (ev.key !== "Enter" || ev.shiftKey || ev.isComposing || !el.classList) return;
    if (el.classList.contains("has-room")) { chatSel = el.dataset.room; renderChat(); renderRail(); return; }  // a seat's card opens its chat
    if (el.classList.contains("k-draft") || el.classList.contains("kc-n")) {
      ev.preventDefault();
      addDraft(el.closest(".kchat"));
    }
  });

  // 12-06: the game log is a drawer from the right (the room bar's 게임 기록 button, the drawer's 닫기, Esc)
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
    return others.length ? { can: false, why: `다른 사람(${others.map((r) => esc(r.name)).join(", ")})이 아직 플레이 중이라 멈출 수 없습니다.` }
      : { can: true, why: "멈추면 남은 모델들의 풀이도 여기서 끝납니다. 지금까지의 기록은 남습니다." };
  }
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-stop]");
    if (!b) return;
    if (!confirm("게임을 멈출까요? 남은 모델들의 풀이도 여기서 끝나고, 지금까지의 기록만 남습니다.")) return;
    b.disabled = true;
    try { await api("POST", `/rooms/${sess.code}/stop?${tq()}`); flash("게임을 멈췄습니다.", "info"); }
    catch (e) { flash(`멈추지 못했습니다: ${e.message}`); b.disabled = false; }
    poll();
  });
  function renderStopped() {
    showView("error");
    document.querySelector("#view-error .err-title").textContent = "게임을 멈췄습니다";
    $("error-text").textContent = "중도에 멈춘 게임입니다. 지금까지의 진행은 게임 기록에 남아 있습니다.";
  }

  // --- rules overlay: the core rules, the figures and the video (the model-facing rulebook is not shown) -------------
  function fillRules() {
    if (!st || $("rules-sum").querySelector(".rules-figs")) return;  // built once (the figure tabs keep their own state)
    const g = st.game || {};
    $("rules-sum").innerHTML = `<div class="rules-top">${rulesVideoHTML()}<div class="rules-core"><h3 class="rules-sum-h">핵심 규칙</h3><ul class="core-rules">${coreRulesHTML(g)}</ul>` +
      `<p class="small muted"><b>${esc(g.name || "")}</b> — 모델 실험과 같은 게임 · 라운드 수는 알려 주지 않음 · 모델은 ${LANG_KO[g.model_lang] || g.model_lang} 프롬프트를 읽음 · ` +
      `사람은 대화에서 친 글자마다 ${fmt2(st.settings.char_rate ?? 2)}토큰, 풀이 단계(풀이 화면과 그 안의 대화)가 떠 있는 동안 초당 ${fmt2(st.settings.rate)}토큰</p></div></div>` +
      `<div class="rules-figs">${g.maze || g.trade || g.mission ? "" : figsHTML()}</div>`;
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
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") { closeRules(); closeExitModal(); } });

  // --- boot ------------------------------------------------------------------------------------------------------------
  $("api-base").textContent = window.WEB5_API || location.origin;
  const roomParam = (new URLSearchParams(location.search).get("room") || "").trim().toUpperCase();
  if (sess && sess.code && sess.token && roomParam === sess.code) enterRoom();
  else { sess = null; initLobby(roomParam); }  // a saved room comes back as the strip over the lobby (checkUnfinished)
})();
