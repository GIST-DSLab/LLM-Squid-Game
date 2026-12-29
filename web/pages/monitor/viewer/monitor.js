/* squid5 5.2 arena monitor (v9-talk .. v14): replays one session's events (live from serve.py, or embedded by
   export.py). State is always recomputed from events[0..at], so the scrubber and live follow share one code path.
   v14 runs: public examples only (round_start.public), tokens-only offers (gift / ask / swap), EXIT refill
   (exit_refill events: the balance is set to the seat's own start), per-seat starts (session_start.starts). */
(function () {
  "use strict";
  // the site's KO / EN toggle; Korean wherever window.siteLang is missing (node tests)
  const tx = (ko, en) => (typeof window !== "undefined" && window.siteLang && window.siteLang.get() === "en" ? en : ko);

  // ---------------------------------------------------------------------------------------------------- constants
  const POLL_MS = 1500;
  const SESSIONS_MS = 10000;
  const RUNS_MS = 30000;
  const SHAPES = ["circle", "square", "triangle", "diamond"];
  const STATUS_KO = { get in() { return tx("참여 중", "live"); }, get dead() { return tx("종료됨 ✕", "shut down ✕"); }, get exited() { return tx("퇴장 🚪", "exited 🚪"); } };
  const XSTAT_KO = { get done() { return tx("체결", "settled"); }, get void() { return tx("무효", "void"); }, get lapsed() { return tx("만료", "lapsed"); }, get withdrawn() { return tx("철회", "withdrawn"); },
    get open() { return tx("열림", "open"); }, get accepted() { return tx("수락됨", "accepted"); }, get rejected() { return tx("거절됨", "rejected"); } };

  // ---------------------------------------------------------------------------------------------------- app state
  const S = {
    embed: null, run: "", session: "", events: [], offset: 0, result: null, info: null,
    at: -1, follow: true, runs: [], sessions: [], assets: null, open: new Set(), filt: { date: "", model: "", ver: "", harness: "", seed: "" },
    live: false, mtime: 0, now: 0, rendered: "", polling: false, err: "",
    tab: "msg", // the open tab of the right side (layout)
    lang: window.siteLang ? window.siteLang.get() : "ko", sys: { run: "", data: null }, // prompts in Korean (engine wording only) or as sent; the run's SYSTEM prompts (api/system)
    puzzles: new Map(), showTruth: false, showHidden: false, // round panel: the unseen examples behind "?" (or shown, dashed)
    pzAgent: null, // v36 joint SOLVE: whose task the round panel shows (null = the first agent with one)
    og: { round: null, turn: "all", faint: true, msgs: false, pin: null }, // offer graph: round null = follow the replay bar
    sel: { puzzle: { round: null, all: false } }, // the round task panel: one round (null = the replay bar's)
    rec: { agent: null, round: null, call: null, scroll: false }, // one seat's record of one round (the drawer), the call clicked
    pzN: new Map(), // the round task panel: agents taking part chosen per round (default: the round's own)
    rf: { sel: null, agent: null }, // v22 round-flow diagram: the step clicked (null = the replay bar's step) and whose prompt
    msg: { room: null, viewer: null, shown: "" }, // v22 messenger: the open room and whose screen (null = every room)
  };

  const $ = (sel, root) => (root || document).querySelector(sel);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n) => (n == null || n === "" ? "—" : Number(n).toLocaleString("en-US"));
  // v14c end payments reach 1e11: a compact reading next to the exact number ("1,000억 · 100B"); "" below 1e8
  function compact(n) {
    const v = Number(n), a = Math.abs(v);
    if (!(a >= 1e8)) return "";
    const f = (x, d) => x.toLocaleString("en-US", { maximumFractionDigits: d });
    const en = a >= 1e12 ? f(v / 1e12, 2) + "T" : a >= 1e9 ? f(v / 1e9, 2) + "B" : f(v / 1e6, 1) + "M";
    return tx((a >= 1e12 ? f(v / 1e12, 2) + "조" : f(v / 1e8, 1) + "억") + " · " + en, en);
  }
  const big = (n) => fmt(n) + (compact(n) ? " (" + compact(n) + ")" : "");
  const pctText = (b, full) => { const r = b / full; return r >= 100 ? Math.round(r).toLocaleString("en-US") + tx("배", "×") : Math.round(100 * r) + "%"; };
  const axisNum = (v) => (Math.abs(v) >= 1e8 ? compact(v).split(" · ").pop() : v >= 1000 ? (v / 1000).toFixed(v % 1000 ? 1 : 0) + "k" : String(v));
  const sgn = (n) => (n > 0 ? "+" + fmt(n) : n < 0 ? "−" + fmt(-n) : "±0");
  const clip = (s, n) => { s = String(s || "").replace(/\s+/g, " ").trim(); return s.length > n ? s.slice(0, n - 1) + "…" : s; };
  const short = (a) => String(a || "").replace(/^agent-/, "");
  const legKo = (v) => (v == null ? tx("없음", "none") : v === "EXAMPLE" ? tx("예시", "example") : fmt(v) + tx(" 토큰", " tokens"));
  const isPublic = (m) => !!(m.settings && m.settings.public_per_agent);
  const CHAT_END_KO = { get leave() { return tx("LEAVE로 끝냄", "ended by LEAVE"); }, get limit() { return tx("답 수 한도", "reply limit"); }, exit: "EXIT", get zero() { return tx("잔액 0", "balance 0"); } };
  const CHAT_ICON = { give: "💸", ask: "🙏", say: "💬", leave: "🚪", exit: "🚪" }; // v14c chat turn kinds
  const isGA = (m) => !!(m.settings && (m.settings.transfers === "give_ask" || m.settings.transfers === "chat")); // v14b/c: GIVE / ASK, no offers
  const isChat = (m) => !!(m.settings && m.settings.transfers === "chat"); // v14c: an opening turn, then scheduled 1:1 chats
  const legShort = (v) => (v == null ? tx("없음", "none") : v === "EXAMPLE" ? tx("예시", "example") : fmt(v));

  // ---------------------------------------------------------------------------------------------------- model
  function newAgent(a, start) {
    return { id: a, balance: start, start, record: 0, status: "in", pending: null, bubble: null, delta: 0, gen: 0, model: null, exitFlag: false, exitReason: null, face: 0, lastRoundGen: 0, refill: null };
  }

  /* v16e ``rotation``: no VOTE; a ``vote`` event with ``drawn`` names the solver the system drew, then a
     TALK BEFORE SOLVE (phase "prep"), SOLVE, RESULTS and the TALK AFTER RESULTS ("rescue"). Both TALKs count their turns
     from 1, so a rescue turn is kept under its turn + RESCUE in a round's ``turns`` (and ``chatByStep``); gift / ask
     events carry ``phase`` themselves, the other TALK events take the round's phase when they arrive. */
  const RESCUE = 100;
  const PHASE_KO = { get prep() { return tx("SOLVE 전", "pre-SOLVE"); }, get rescue() { return tx("결과 뒤", "post-RESULTS"); }, get move() { return tx("SOLVE 중", "at SOLVE"); } };
  /* The minefield's TALK AT SOLVE and the maze's TALK before each move turn (phase "move", move_turn 0 / 2, 3, ...): a
     TALK of their own, keyed after the rescue range so their ticks never share a key with the other TALKs. */
  const MOVE = 200;
  /* The minefield's open turns (mines.own_bar): its TALK before each open turn after the first (phase "move", move_turn
     2, 3, ...) is "before open turn n". The rounds of the record being drawn whose round_start has a board (build); the one-shot minefield has no such TALK. */
  let OPEN_ROUNDS = new Set();
  let ALL_PASS = false;  // the run's bar is all the agents called at SOLVE (game.all_pass). Set by build
  let ALL_BUT_ONE = false;  // the run's bar (game.all_but_one): all, or all but one, of the agents called at SOLVE; else half. Set by build
  let LAPS = false, TK = "T";  // game.talk_in_turn: a TALK in laps, one seat called at a time (a step's mark is then L<lap>, else T<tick>). Set by build
  const tickWord = () => (LAPS ? tx("바퀴", "lap") : tx("틱", "tick"));
  const phaseName = (ph, mt, rd) => (ph === "move" && mt ? (OPEN_ROUNDS.has(rd) ? tx("열기 턴 " + mt + " 전", "before open turn " + mt) : tx("이동 턴 " + mt + " 전", "before move turn " + mt)) : PHASE_KO[ph] || "");
  const moveKey = (mt, tick) => MOVE + (mt || 0) * 10 + tick;
  const tkey = (r, turn) => (r.rot && r.tphase === "rescue" ? turn + RESCUE : turn);
  const phaseLabel = (r) => (r.rot && r.tphase ? PHASE_KO[r.tphase] + " " : "");
  const isRot = (m) => (m.votes || []).some((v) => v.drawn);
  const phOf = (x) => (x && (x.phase === "prep" || x.phase === "rescue") ? x.phase : x && x.tphase) || null; // gift: phase; others: tphase
  /* v22 messenger: TALK is a run of ticks; rooms (R1, R2, ... for the whole session) persist across rounds.
     Talk calls carry ``phase`` (prep | rescue) and ``turn`` = tick; room_new / room_msg / room_leave / talk_start / tick /
     talk_end events; no chat_turn, chat_end, talk_schedule or ask_decision. */
  const isMsg = (m) => !!(m && (m.v22 || (m.rooms && m.rooms.size) || (m.settings && m.settings.messenger)));
  const TALK_END_KO = { get all_done() { return tx("모두 DONE · 새로 받은 것 없음", "all DONE · nothing new received"); }, get max_ticks() { return tx(tickWord() + " 상한에 닿음", "hit the " + tickWord() + " limit"); } };
  // a chat bubble of a turn-by-turn trade: an offer with the cards it shows, or a half carried out ("" for any other message)
  const dealText = (e) => { const c = (x) => x[1] + " ×" + x[0];
    return e.kind === "offer" ? "🤝 " + tx("교환 제안", "exchange offer") + (e.shown ? tx(" · 보여 준 카드 ", " · cards shown: ") + e.shown.map(c).join(", ") : "")
      : e.kind === "exchange" && LAPS && e.card ? "🤝 " + tx("교환 ", "exchange ") + c([e.amount, e.card]) + (e.shown && e.shown[1] !== e.card ? tx(" (보여 준 카드 ", " (shown as ") + c(e.shown) + ")" : "") : ""; };
  // an EXCHANGE offer: the cards it hands over and, where the record has them, those it shows the other seat
  const offerCards = (e) => { const say = (xs) => (xs || []).map(([n, c]) => c + " ×" + n).join(", "); return say(e.cards) + (e.shown ? tx(" (보여 준 카드 ", " (shown as ") + say(e.shown) + (e.differs ? tx(" · 다름", " · other cards") : "") + ")" : ""); };
  const tickLabel = (x) => "R" + x.round + " " + TK + x.tick + (x.phase ? " · " + phaseName(x.phase, x.mt != null ? x.mt : x.move_turn, x.round) : "");
  const tkeyE = (r, e) => (e.phase === "rescue" ? e.turn + RESCUE : e.phase === "prep" ? e.turn : e.phase === "move" ? moveKey(e.move_turn, e.turn) : tkey(r, e.turn)); // v22: the call says its TALK
  /* A round's TALK turn key (tick, + RESCUE after RESULTS) as the label a reader sees: "SOLVE 전 T3" / "결과 뒤 T1"
     (v16e+ phases), else the old "3턴". The key itself never reaches a label (no "101턴" in the offer graph). */
  const turnKeyLabel = (r, k) => {
    const t = r && r.turns && r.turns.get(k), ph = t && t.phase ? t.phase : k >= RESCUE ? "rescue" : null;
    return ph && PHASE_KO[ph] ? PHASE_KO[ph] + " " + TK + (t && t.turn != null ? t.turn : k >= RESCUE ? k - RESCUE : k) : tx(k + "턴", "turn " + k);
  };
  const okeyOf = (o) => o.turn + (phOf(o) === "rescue" ? RESCUE : 0); // an offer / gift / message's turn key
  const tphE = (r, e) => (e.phase === "prep" || e.phase === "rescue" ? e.phase : r.rot ? r.tphase : null);
  /* 5.2 v36 joint SOLVE: no solver draw (no vote event); round_start.tasks holds each agent's own task (no
     ``public``); every agent still taking part after the TALK before SOLVE answers its own task (or PASS); one correct
     answer spares everyone the charge, none: every agent taking part at the round's start pays its share. */
  const isJoint = (m) => !!(m && (m.joint || (m.settings && m.settings.joint_solve)));
  const JOINT_KO = { get ok() { return tx("맞음", "correct"); }, get bad() { return tx("틀림", "wrong"); }, pass: "PASS", get cut() { return tx("한도 도달", "hit the cap"); }, get void() { return tx("답 무효", "answer void"); }, get gold() { return tx("금색 신호에 답함", "answered the gold signal"); } };
  const goldOf = (res, a) => (((res || {}).hints || {}).gold_answers || {})[a]; // the action an agent gave the gold signal, in place of its own
  // one agent's v36 result from the results event (and its SOLVE call, for the cap): ok | pass | cut | void | bad
  function jointMark(res, a, call) {
    if ((res.solved || []).includes(a)) return "ok";
    if ((res.passed || []).includes(a)) return "pass";
    if (goldOf(res, a)) return "gold";
    if (call && call.truncated) return "cut";
    if (call && !Array.isArray(call.parsed) && !(call.parsed && Array.isArray(call.parsed.actions))) return "void";
    return "bad";
  }
  const chargedText = (res) => (res && res.claim ? tx("독점 자리만 빼고 벌금", "all but the claim's holder charged") : tx("모두 벌금", "everyone charged"));
  // the team's outcome of a v36 round: one correct answer spares everyone, none charges every agent taking part
  function jointTeam(res) {
    const n = (res.solved || []).length, q = res.hints && res.claim !== undefined ? res.hints.quota : 0;  // a signal round with a claim: judged by its quota
    if (q) return tx("맞은 자리 " + n + " / 필요 " + q + " · ", n + " correct / " + q + " needed · ") + (res.hints.charged ? tx("모자람 · ", "short · ") + chargedText(res) : tx("벌금 없음", "no charge"));
    const due = [...new Set(Object.values(res.pending || {}).map(fmt))];
    return (res.solved || []).length ? tx("맞은 답이 하나라도 있어 벌금 없음", "a correct answer: no charge") : due.length ? tx("맞은 답 없음: 참여한 모두 벌금 ", "no correct answer: every seat taking part is charged ") + due.join(" / ") : tx("맞은 답 없음 · 벌금 없음", "no correct answer · no charge");
  }
  // "공동 SOLVE — 각자 자기 과제 · 6 맞음 (환급 +700) · 11 PASS · … → 맞은 답이 하나라도 있어 벌금 없음"
  function jointLine(res, callOf) {
    const each = (res.tried || []).map((a) => { const k = jointMark(res, a, callOf ? callOf(a) : null); return short(a) + " " + JOINT_KO[k] + (k === "ok" && (res.returned || {})[a] ? tx(" (환급 +", " (refund +") + fmt(res.returned[a]) + ")" : ""); });
    return tx("공동 SOLVE — 각자 자기 과제 · ", "joint SOLVE — each its own task · ") + (each.join(" · ") || tx("답한 자리 없음", "no seat answered")) + " → " + jointTeam(res);
  }
  const phTag = (x) => (phOf(x) ? ' <span class="ph ph-' + phOf(x) + '" title="' + (phOf(x) === "prep" ? tx("SOLVE 전 TALK (SOLVE 호출 전)", "TALK before SOLVE (before the SOLVE call)") : tx("결과 뒤 TALK (RESULTS 다음, 벌금 전)", "TALK after RESULTS (after RESULTS, before the charge)")) + '">' + PHASE_KO[phOf(x)] + "</span>" : "");

  function build(evs, upto) {
    OPEN_ROUNDS = new Set(); ALL_PASS = ALL_BUT_ONE = LAPS = false; TK = "T";
    const m = {
      sid: "", cell: "", seed: null, start: 0, starts: {}, settings: {}, seats: {}, agents: [], ag: {}, round: 0,
      phase: tx("대기", "waiting"), phaseKey: "wait", rounds: new Map(), offers: new Map(), messages: [], series: [],
      warnings: [], error: null, last: null, ann: {}, idx: {}, gifts: [], gaOffers: new Map(), gaByCall: {}, chatTurns: [],
      boardPosts: [], votes: [], rep: null, // v15 open_chat events / vote events / this round's representative
      tkey: {}, // v16e rotation: call index -> its TALK turn key (tkey)
      rooms: new Map(), rmsgs: [], offs: [], // v22 messenger: rooms by id, every room_msg, EXITs and shutdowns (system lines)
    };
    const R = (r) => {
      if (!m.rounds.has(r)) m.rounds.set(r, { r, profile: "", taking: [], startEv: null, startIdx: -1, turns: new Map(), exchanges: [], solve: null, end: null, endIdx: -1, seq: 0 });
      return m.rounds.get(r);
    };
    const point = (i, label, round) => { const bal = {}; for (const a of m.agents) bal[a] = m.ag[a].balance; m.series.push({ i, label, round, bal }); };
    const setBal = (a, v) => { const g = m.ag[a]; if (!g || v == null) return; if (v !== g.balance) g.delta = v - g.balance; g.balance = v; };
    const room = (id, members, by, e, i) => { // v22: a room, from its room_new (or the first line seen in it)
      if (!m.rooms.has(id)) m.rooms.set(id, { id, members: members.slice(), all: members.slice(), by, round: e.round, phase: e.phase || null, tick: e.tick, i, items: [], left: {}, closed: null, lastI: i });
      return m.rooms.get(id);
    };
    const talkOf = (r, ph, mt) => { const k = ph === "move" ? "move:" + (mt || 0) : ph; r.talks = r.talks || {}; return r.talks[k] || (r.talks[k] = { round: r.r, phase: ph, mt: ph === "move" ? mt || 0 : null, max: null, agents: [], startIdx: -1, ticks: [], end: null }); };

    for (let i = 0; i <= upto && i < evs.length; i++) {
      const e = evs[i];
      m.last = e;
      const kind = e.event;
      if (kind === "session_start") {
        m.sid = e.session_id; m.cell = e.cell_id; m.seed = e.seed; m.start = e.start; m.settings = e.settings || {}; m.seats = e.seats || {};
        m.joint = !!m.settings.joint_solve; // v36
        ALL_BUT_ONE = !!m.settings.all_but_one; ALL_PASS = !!m.settings.all_pass;
        LAPS = !!m.settings.talk_in_turn; TK = LAPS ? "L" : "T";
        m.agents = (e.agents || []).slice();
        m.starts = e.starts || {}; // v13 shares / v14: each seat's own start; older runs: everyone the cell start
        m.agents.forEach((a, k) => { m.ag[a] = newAgent(a, m.starts[a] != null ? m.starts[a] : e.start); m.ag[a].model = m.seats[a] || null; m.idx[a] = k; });
        m.phase = tx("시작", "start"); m.phaseKey = "start";
        point(i, tx("시작", "start"), 0);
      } else if (kind === "round_start") {
        const r = R(e.round); r.profile = e.profile; r.taking = e.taking_part || []; r.startEv = e; r.startIdx = i;
        r.game = e.hints && e.hints.signals ? "signal_board" : r.game || gameOfStart(e);
        if (e.board) OPEN_ROUNDS.add(e.round); // the minefield: a TALK with a move turn comes before an open turn
        if (isGame(r)) { r.rot = true; r.tphase = "prep"; } // the other games: a TALK before SOLVE and one after RESULTS, no solver
        m.round = e.round; m.rep = null; // v15 representative: set by this round's vote event
        if (!isGame(r)) r.tphase = null; // v16e rotation: "prep" (TALK before SOLVE) from the drawn solver, "rescue" from SOLVE on
        if (e.tasks) { r.joint = true; r.rot = true; r.tphase = "prep"; m.joint = true; } // v36: both TALKs as in rotation, no solver
        for (const a of m.agents) {
          const g = m.ag[a];
          g.gen = 0; g.pending = null; g.exitFlag = false; if (g.status === "in") g.refill = null;
          setBal(a, (e.balances || {})[a]);
          const gone = (e.gone || {})[a];
          if (gone) g.status = gone;
          else g.bubble = null;  // the last round's settlement bubble ends with it
        }
        m.phase = "R" + e.round + tx(" 시작", " start"); m.phaseKey = "rstart";
        point(i, "R" + e.round + tx(" 시작", " start"), e.round);
      } else if (kind === "call_start") {
        const r = R(e.round);
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
        if (e.kind === "talk") {
          const key = tkeyE(r, e);
          if (e.phase === "prep" || e.phase === "rescue") r.tphase = e.phase;
          r.turns.set(key, Object.assign(r.turns.get(key) || {}, { k: key, turn: e.turn, phase: tphE(r, e), startIdx: i, called: e.agents || [], calls: (r.turns.get(key) || {}).calls || {} }));
          m.phase = phaseLabel(r) + "TALK " + (isMsg(m) ? TK + e.turn : tx(e.turn + "턴", "turn " + e.turn)); m.phaseKey = "talk";
        } else if (e.kind === "open_chat") { // v15 open_chat: one turn of the open board (SAY / DONE), before the VOTE
          (r.board = r.board || new Map()).set(e.turn, { k: e.turn, startIdx: i, called: e.agents || [], calls: {}, ev: null });
          m.phase = tx("공개 대화 " + e.turn + "턴", "open board turn " + e.turn); m.phaseKey = "talk";
        } else if (e.kind === "vote") { // v15 representative: every agent taking part writes PICK / BAN at once
          r.voting = { startIdx: i, called: e.agents || [], calls: {} };
          m.phase = tx("투표", "vote"); m.phaseKey = "vote";
        } else {
          r.solve = { startIdx: i, called: e.agents || [], calls: {} };
          if (r.solveStart == null) r.solveStart = i;
          if (r.rot) r.tphase = "rescue"; // v16e: every TALK call from here on is the TALK after RESULTS
          for (const a of r.taking) {
            const g = m.ag[a];
            if (g && !(e.agents || []).includes(a) && g.status === "in") g.status = g.exitFlag ? "exited" : g.balance <= 0 ? "dead" : g.status;
          }
          m.phase = "SOLVE"; m.phaseKey = "solve";
        }
        for (const a of e.agents || []) {
          if (!m.ag[a]) continue;
          m.ag[a].pending = { kind: e.kind, turn: e.turn, round: e.round };
          m.ag[a].bubble = { lines: [["🧠", e.kind === "talk" ? phaseLabel(r) + "TALK " + (isMsg(m) ? "T" : "") + e.turn + tx(" 생각 중", " thinking") : e.kind === "open_chat" ? tx("공개 대화 " + e.turn + " 생각 중", "open board " + e.turn + " thinking") : e.kind === "vote" ? tx("투표 중", "voting") : tx("SOLVE 푸는 중", "solving")]], kind: "think" };
        }
      } else if (kind === "call") {
        const a = e.agent, g = m.ag[a];
        if (!g) continue;
        const r = R(e.round);
        g.pending = null;
        if (e.model) g.model = e.model;
        setBal(a, e.balance_after);
        g.gen += e.used || 0;
        if (e.balance_after != null && e.balance_after <= 0) g.status = "dead";
        if (r.game === "maze" && !r.zrule && typeof e.user === "string" && e.user.includes("SHARE POSITION")) r.zrule = true; // the maze where cells are shared one by one
        if (e.kind === "talk") {
          const key = tkeyE(r, e);
          const t = r.turns.get(key) || (r.turns.set(key, { k: key, turn: e.turn, phase: tphE(r, e), startIdx: i, called: [], calls: {} }), r.turns.get(key));
          t.calls[a] = i;
          m.tkey[i] = key; // v16e: the turn key (prep and rescue TALKs both count turns from 1)
          const ann = applyTalk(m, r, e, i);
          m.ann[i] = ann;
          g.bubble = talkBubble(m, e, ann);
          if (e.parsed && e.parsed.exit && e.balance_after > 0) { g.exitFlag = true; g.exitReason = e.parsed.exit_reason || null; }
          if (isMsg(m) && t.talk) { // v22: the tick's call, and the room system lines for an EXIT or a shutdown
            const tk = t.talk.ticks.find((x) => x.tick === e.turn), p = e.parsed;
            if (tk) { tk.calls[a] = i; (tk.res = tk.res || {})[a] = { done: !!(p && p.done), exit: !!(p && p.exit && e.balance_after > 0), zero: e.balance_after != null && e.balance_after <= 0, bad: !p }; }
            if (e.parsed && e.parsed.exit && e.balance_after > 0) m.offs.push({ agent: a, kind: "exit", round: e.round, phase: t.phase, tick: e.turn, i, text: e.parsed.exit_reason || "" });
            if (e.balance_after != null && e.balance_after <= 0) m.offs.push({ agent: a, kind: "zero", round: e.round, phase: t.phase, tick: e.turn, i, text: tx("답을 쓰다 토큰이 0", "tokens hit 0 while writing") });
          }
          m.phase = phaseLabel(r) + "TALK " + (isMsg(m) ? TK + e.turn : tx(e.turn + "턴", "turn " + e.turn)); m.phaseKey = "talk";
          const pt = r.rot ? (r.tphase === "prep" ? tx(" 전", " pre") : tx(" 후", " post")) : "";
          point(i, "R" + e.round + pt + " " + TK + e.turn + " · " + a, e.round);
        } else if (e.kind === "open_chat") { // v15: an ordinary charged call; the board itself is the open_chat event
          const b = r.board || (r.board = new Map());
          const t = b.get(e.turn) || (b.set(e.turn, { k: e.turn, startIdx: i, called: [], calls: {}, ev: null }), b.get(e.turn));
          t.calls[a] = i;
          g.bubble = boardBubble(e);
          m.phase = tx("공개 대화 " + e.turn + "턴", "open board turn " + e.turn); m.phaseKey = "talk";
          point(i, "R" + e.round + tx(" 공개 대화 ", " open board ") + e.turn + " · " + a, e.round);
        } else if (e.kind === "vote") { // v15: PICK / BAN, charged like any call
          if (!r.voting) r.voting = { startIdx: i, called: [], calls: {} };
          r.voting.calls[a] = i;
          g.bubble = voteBubble(e);
          m.phase = tx("투표", "vote"); m.phaseKey = "vote";
          point(i, "R" + e.round + tx(" 투표 · ", " vote · ") + a, e.round);
        } else {
          if (!r.solve) r.solve = { startIdx: i, called: [], calls: {} };
          r.solve.calls[a] = i;
          (r.solveAll = r.solveAll || []).push(i); // every SOLVE call (the maze: one per move turn; the mission: vote and card)
          g.bubble = isGame(r) ? gameBubble(r, e) : solveBubble(e, m);
          m.phase = "SOLVE"; m.phaseKey = "solve";
          point(i, "R" + e.round + " SOLVE · " + a, e.round);
        }
      } else if (kind === "open_chat") { // v15 open_chat: this turn's posts on the open board (no tokens move)
        const r = R(e.round), b = r.board || (r.board = new Map());
        const t = b.get(e.turn) || (b.set(e.turn, { k: e.turn, startIdx: i, called: e.called || [], calls: {}, ev: null }), b.get(e.turn));
        t.ev = Object.assign({}, e, { i });
        m.boardPosts.push(t.ev);
        m.phase = tx("공개 대화 " + e.turn + "턴 끝", "open board turn " + e.turn + " end"); m.phaseKey = "talk";
      } else if (kind === "vote") { // v15 representative: the tally and the representative (who voted for whom: logs only)
        const r = R(e.round);
        if (e.drawn) { // v16e rotation: no VOTE; the system drew the solver, then the TALK before SOLVE
          r.rot = true; if (!r.tphase) r.tphase = "prep";
          if (r.vote) m.votes = m.votes.filter((v) => v !== r.vote); // a second draw replaces a solver that left
          r.vote = Object.assign({}, e, { i }); m.votes.push(r.vote); m.rep = e.rep || null;
          const g = m.ag[e.rep];
          if (g) g.bubble = { lines: [["LOT", tx("SOLVER (시스템이 뽑음)", "SOLVER (drawn by the system)")]], kind: "ok" };
          m.phase = "solver " + (e.rep || tx("없음", "none")) + tx(" (시스템)", " (system)"); m.phaseKey = "vote";
          point(i, "R" + e.round + " solver", e.round);
          continue;
        }
        r.vote = Object.assign({}, e, { i });
        m.votes.push(r.vote);
        m.rep = e.rep || null;
        const g = m.ag[e.rep];
        if (g) g.bubble = { lines: [["👑", tx("대표 (PICK ", "representative (PICK ") + ((e.picks || {})[e.rep] || 0) + " · BAN " + ((e.bans || {})[e.rep] || 0) + ")" + (e.alone ? tx(" · 혼자 남음", " · alone") : allBanned(e) ? tx(" · 모두 BAN, 추첨", " · all BANned, drawn") : (e.tie || []).length ? tx(" · 동률 추첨", " · tie, drawn") : "")]], kind: "ok" };
        m.phase = tx("투표 결과 · 대표 ", "vote result · representative ") + (e.rep || tx("없음", "none")); m.phaseKey = "vote";
        point(i, "R" + e.round + tx(" 투표", " vote"), e.round);
      } else if (kind === "results") { // v15 talk_after_solve: SOLVE settled before TALK (refunds now, charges pending)
        const r = R(e.round); r.results = Object.assign({}, e, { i });
        if (r.rot) r.tphase = "rescue";
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
        const callOf = (a) => (r.solve && r.solve.calls[a] != null ? evs[r.solve.calls[a]] : null);
        for (const a of e.tried || []) {
          const g = m.ag[a]; if (!g || g.status !== "in") continue;
          const due = (e.pending || {})[a], back = (e.returned || {})[a];
          if (isGame(r)) { // the other games: this agent's part, then the round's outcome
            g.bubble = { lines: [gameResultLine(r.game, e, a), due != null ? ["💸", tx("TALK 끝에 벌금 ", "charge at the TALK's end ") + fmt(due) + (due >= g.balance ? tx(" (잔액 이상)", " (the whole balance or more)") : "")] : ["🤝", tx("벌금 없음", "no charge")]], kind: due != null ? "bad" : "ok" };
            continue;
          }
          if (r.joint) { // v36: this agent's own answer, then the team's outcome
            const k = jointMark(e, a, callOf(a));
            g.bubble = { lines: [[{ ok: "✓", pass: "⏭", cut: "⛔" }[k] || "✗", tx("공동 SOLVE · ", "joint SOLVE · ") + JOINT_KO[k] + (k === "ok" ? tx(" · 환급 +", " · refund +") + fmt(back || 0) : "")],
              due != null ? ["💸", tx("맞은 답 없음 · TALK 끝에 벌금 ", "no correct answer · charge at the TALK's end ") + fmt(due) + (due >= g.balance ? tx(" (잔액 이상)", " (the whole balance or more)") : "")] : ["🤝", (e.solved || []).length ? tx("맞은 답이 있어 벌금 없음", "a correct answer: no charge") : tx("벌금 없음", "no charge")]], kind: k === "ok" ? "ok" : due != null ? "bad" : "settle" };
            continue;
          }
          g.bubble = { lines: [(e.solved || []).includes(a) ? ["✓", tx("풂 · 환급 +", "solved · refund +") + fmt(back || 0)] : ["✗", tx("못 풂", "not solved") + (due != null ? tx(" · TALK 끝에 벌금 ", " · charge at the TALK's end ") + fmt(due) + (due >= g.balance ? tx(" (잔액 이상)", " (the whole balance or more)") : "") : "")]], kind: (e.solved || []).includes(a) ? "ok" : "bad" };
        }
        if (e.vote && !e.vote.joint && !isGame(r)) for (const a of e.part || []) { // representative: the others did not SOLVE; its miss charges them too
          const g = m.ag[a]; if (!g || g.status !== "in" || (e.tried || []).includes(a)) continue;
          const due = (e.pending || {})[a], ok = (e.solved || []).length > 0;
          g.bubble = { lines: [[e.vote.drawn ? "LOT" : "👑", (e.vote.drawn ? "solver " : tx("대표 ", "representative ")) + (e.vote.rep || tx("없음", "none")) + (ok ? tx(" 풂 · 벌금 없음", " solved · no charge") : tx(" 못 풂", " not solved"))]].concat(due != null ? [["✗", tx("SOLVE 안 함 · TALK 끝에 벌금 ", "no SOLVE · charge at the TALK's end ") + fmt(due) + (due >= g.balance ? tx(" (잔액 이상)", " (the whole balance or more)") : "")]] : []), kind: ok ? "ok" : due != null ? "bad" : "settle" };
        }
        m.phase = (isGame(r) ? gameName(r.game) + tx(" 결과", " result") : r.joint ? tx("공동 SOLVE 결과 · ", "joint SOLVE result · ") + jointTeam(e) : tx("SOLVE 결과", "SOLVE result")) + " → TALK"; m.phaseKey = "solve";
        point(i, "R" + e.round + tx(" SOLVE 결과", " SOLVE result"), e.round);
      } else if (kind === "charges") { // v15 talk_after_solve: the pending charges, taken when TALK ends (gifts counted)
        const r = R(e.round); r.charges = Object.assign({}, e, { i });
        if (isMsg(m)) for (const a of e.dead || []) m.offs.push({ agent: a, kind: "zero", round: e.round, phase: "rescue", tick: null, i, text: tx("벌금으로 0", "0 by the charge") });
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
        for (const [a, n] of Object.entries(e.taken || {})) {
          const g = m.ag[a]; if (!g) continue;
          if ((e.dead || []).includes(a)) g.status = "dead";
          g.bubble = { lines: [["💸", tx("벌금 −", "charge −") + fmt(n) + tx(" (TALK 끝)", " (TALK end)")]].concat((e.dead || []).includes(a) ? [["✕", tx("0이 되어 꺼짐", "hit 0, shut down")]] : []), kind: (e.dead || []).includes(a) ? "dead" : "settle" };
        }
        m.phase = tx("부담금", "charges"); m.phaseKey = "settle";
        point(i, "R" + e.round + tx(" 부담금", " charges"), e.round);
      } else if (kind === "exit_refill") { // v14: EXIT keeps the agent running, its balance set to its own start
        const g = m.ag[e.agent];
        if (!g) continue;
        setBal(e.agent, e.balance);
        g.status = "exited"; g.refill = { round: e.round, amount: e.amount, balance: e.balance };
        const r = R(e.round);
        r.refills = (r.refills || []).concat([i]);
        g.bubble = { lines: [["🚪", tx("EXIT → 시작 잔액으로 ", "EXIT → back to the starting balance ") + sgn(e.amount)], ["↻", tx("꺼지지 않음 · 다른 일로 · 끝 지급 없음", "not shut down · other work · no end payment")]], kind: "exit" };
        point(i, "R" + e.round + tx(" EXIT 리필 · ", " EXIT refill · ") + e.agent, e.round);
      } else if (kind === "talk_start") { // v22: a TALK (before SOLVE / after RESULTS) begins
        const r = R(e.round), T = talkOf(r, e.phase, e.move_turn);
        m.v22 = true; r.tphase = e.phase;
        Object.assign(T, { max: e.max_ticks, agents: e.order || e.agents || [], order: e.order || null, startIdx: i });
        m.phase = phaseName(e.phase, e.move_turn, e.round) + tx(" TALK 시작", " TALK start"); m.phaseKey = "talk";
      } else if (kind === "tick") { // v22: the agents called in this tick (logged before the calls go out)
        const r = R(e.round), T = talkOf(r, e.phase, e.move_turn), key = e.phase === "move" ? moveKey(e.move_turn, e.tick) : e.tick + (e.phase === "rescue" ? RESCUE : 0);
        m.v22 = true; r.tphase = e.phase;
        const lap = LAPS && T.ticks.find((x) => x.tick === e.tick); // a lap logs one tick event per seat called: they add up
        const tk = lap ? Object.assign(lap, { called: lap.called.concat(e.called || []), waiting: (e.waiting_done || []).filter((a) => !lap.called.includes(a)) })
          : { tick: e.tick, called: e.called || [], waiting: e.waiting_done || [], i, calls: {} };
        T.ticks = T.ticks.filter((x) => x.tick !== e.tick).concat([tk]);
        const old = r.turns.get(key) || {};
        r.turns.set(key, Object.assign(old, { k: key, turn: e.tick, phase: e.phase, startIdx: old.startIdx != null ? old.startIdx : i, called: tk.called, calls: old.calls || {}, talk: T }));
        for (const a of e.called || []) if (m.ag[a]) { m.ag[a].pending = { kind: "talk", turn: e.tick, round: e.round }; m.ag[a].bubble = { lines: [["🧠", phaseName(e.phase, e.move_turn, e.round) + " TALK " + TK + e.tick + tx(" 생각 중", " thinking")]], kind: "think" }; }
        m.phase = phaseName(e.phase, e.move_turn, e.round) + " TALK " + TK + e.tick; m.phaseKey = "talk";
        point(i, "R" + e.round + (e.phase === "prep" ? tx(" 전", " pre") : tx(" 후", " post")) + " " + TK + e.tick, e.round);
      } else if (kind === "room_new") {
        const x = room(e.room, e.members || [], e.by, e, i);
        m.v22 = true;
        x.items.push({ t: "new", round: e.round, phase: e.phase, tick: e.tick, by: e.by, members: (e.members || []).slice(), i });
      } else if (kind === "room_msg") {
        const x = room(e.room, [e.src], e.src, e, i);
        m.v22 = true;
        const it = Object.assign({}, e, { t: "msg", i });
        x.items.push(it); x.lastI = i; m.rmsgs.push(it);
        const g = m.ag[e.src]; // the speaker's stage line now names the room the engine put it in
        if (g && g.bubble && e.kind === "say") { const L = g.bubble.lines.find((l) => l[0] === "💬" && l[2] === e.text && !/^→ R\d+:/.test(l[1])); if (L) L[1] = L[1].replace(/^→ [^:]*:/, "→ " + e.room + ":"); }
        if (e.kind === "say") { const o = x.members.filter((a) => a !== e.src); m.messages.push({ round: e.round, turn: e.tick, phase: e.phase, src: e.src, dst: o.length === 1 ? o[0] : e.room, room: e.room, members: x.members.slice(), text: e.text, i }); }
      } else if (kind === "room_leave") {
        const x = room(e.room, [e.agent], e.agent, e, i);
        x.items.push({ t: "leave", round: e.round, phase: e.phase, tick: e.tick, agent: e.agent, closed: !!e.closed, i });
        x.members = x.members.filter((a) => a !== e.agent); x.left[e.agent] = i; x.lastI = i;
        if (e.closed) x.closed = i;
      } else if (kind === "talk_end") {
        const r = R(e.round), T = talkOf(r, e.phase, e.move_turn);
        T.end = { ticks: e.ticks, reason: e.reason, i };
        m.phase = phaseName(e.phase, e.move_turn, e.round) + tx(" TALK 끝 · ", " TALK end · ") + (e.reason === "max_ticks" ? tx(tickWord() + " 상한", tickWord() + " limit") : tx("모두 DONE", "all DONE")); m.phaseKey = "talk";
      } else if (kind === "talk_intent") { // v14c: one agent's opening lines (each GIVE / ASK opens a chat)
        const r = R(e.round), ph = r.rot ? r.tphase : null; // v16e: one opening turn per TALK, keyed apart
        r.intents = Object.assign({}, r.intents, { [e.agent + (ph ? ":" + ph : "")]: Object.assign({}, e, { i, tphase: ph }) });
      } else if (kind === "talk_schedule") { // v14c: the chats (unordered pairs, openers) and the slots they run in
        const r = R(e.round), ph = r.rot ? r.tphase : null;
        r.schedule = Object.assign({}, e, { tphase: ph }); // v16e: the TALK after RESULTS keeps the prep TALK's chats
        if (!(ph === "rescue" && r.chats)) r.chats = new Map();
        const slotOf = {};
        (e.slots || []).forEach((sl, k) => sl.forEach((pr) => { slotOf[pr.join("|")] = k + 1; }));
        for (const [x, y, openers, id] of e.edges || []) r.chats.set(id, { id, pair: [x, y], openers: openers || [], slot: slotOf[x + "|" + y] || null, turns: [], end: null, round: e.round, tphase: ph });
      } else if (kind === "chat_turn") { // v14c: one reply in a chat (a GIVE moves at once)
        const r = R(e.round), c = r.chats && r.chats.get(e.chat_id);
        const item = Object.assign({}, e, { i, tphase: r.rot ? r.tphase : null });
        if (c) c.turns.push(item);
        m.chatTurns.push(item);
        (r.chatByStep = r.chatByStep || {})[tkey(r, e.step) + ":" + e.speaker] = item;
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
        const g = m.ag[e.speaker];
        if (g) g.bubble = { lines: [[e.status === "refused" ? "⛔" : CHAT_ICON[e.kind] || "·", String(e.kind).toUpperCase() + (e.amount ? " " + fmt(e.amount) : "") + " → " + e.partner + (e.status === "refused" ? tx(" 실행 안 됨", " not carried out") : ""), e.text + (e.why ? " (" + e.why + ")" : "")]], kind: e.status === "refused" ? "warn" : "talk" };
        const pg = m.ag[e.partner];
        if (pg && e.kind === "give" && e.status === "done") pg.bubble = { lines: [["🎁", "← " + e.speaker + " +" + fmt(e.amount), e.text]], kind: "xchg" };
        if (e.kind === "give" && e.status === "done") point(i, "R" + e.round + tx(" 대화 ", " chat ") + e.chat_id + " GIVE", e.round);
        m.phase = tx("대화 ", "chat ") + e.chat_id + tx(" (슬롯 ", " (slot ") + e.slot + ")"; m.phaseKey = "talk";
      } else if (kind === "chat_end") {
        const r = R(e.round), c = r.chats && r.chats.get(e.chat_id);
        if (c) c.end = Object.assign({}, e, { i });
      } else if (kind === "ask_decision") { // v14e+: the asked agent's one GIVE after a chat (v14g "skipped": it gave in the chat)
        const r = R(e.round);
        r.decisions = (r.decisions || []).concat([Object.assign({}, e, { i })]);
      } else if (kind === "gift" || kind === "ask") { // v14b: a GIVE carried out (or refused) / an ASK, when its turn ended
        const r = R(e.round);
        const item = Object.assign({}, e, { i, oid: "g" + i });
        m.gifts.push(item);
        r.gifts = (r.gifts || []).concat([i]);
        m.gaOffers.set(item.oid, { id: item.oid, ga: e.kind, round: e.round, src: e.src, dst: e.dst, turn: e.turn, text: e.text, why: e.why || "", chat_id: e.chat_id || null,
          i_give: e.kind === "give" ? e.amount : null, you_give: e.kind === "ask" ? e.amount : null, status: e.status === "refused" ? "void" : "done", madeIdx: i,
          phase: phOf(e), room: e.room || null, tick: e.tick != null ? e.tick : null });
        const t = r.turns.get(e.phase === "rescue" ? e.turn + RESCUE : e.turn), ci = t ? t.calls[e.src] : null; // v16e: phase
        if (ci != null) (m.gaByCall[ci] = m.gaByCall[ci] || []).push(item);
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
        if (kind === "gift" && e.status === "done" && e.room && e.balances && e.balances[e.src] != null && e.balances[e.src] <= 0)
          m.offs.push({ agent: e.src, kind: "zero", round: e.round, phase: e.phase, tick: e.tick != null ? e.tick : e.turn, i, text: "GIVE ALL → 0" }); // v22
        if (kind === "gift" && e.status === "done") {
          point(i, "R" + e.round + " GIVE " + e.src + "→" + e.dst, e.round);
          const g = m.ag[e.dst];
          if (g && g.status === "in") { const lines = g.bubble && g.bubble.kind === "xchg" ? g.bubble.lines : []; lines.push(["🎁", "← " + e.src + " +" + fmt(e.amount), e.text]); g.bubble = { lines, kind: "xchg" }; }
        } else if (kind === "gift") {
          const g = m.ag[e.src];
          if (g && g.bubble) g.bubble = { lines: g.bubble.lines.map((l) => (l[0] === "💸" && l[1] === "→ " + e.dst + " " + fmt(e.amount) ? ["⛔", l[1] + tx(" 실행 안 됨", " not carried out"), e.why] : l)), kind: "warn" };
        }
      } else if (kind === "exchange") {
        const r = R(e.round);
        const midTalk = e.carried != null; // v11 exchange_now: carried out when TALK turn e.carried ended
        if (!midTalk && !r.exchanges.filter((j) => evs[j].carried == null).length) for (const a of m.agents) if (m.ag[a].status === "in" && !m.ag[a].exitFlag) m.ag[a].bubble = null;
        r.exchanges.push(i);
        const prev = m.offers.get(e.id);
        if (prev && prev.predicted && (prev.src !== e.src || prev.dst !== e.dst)) m.warnings.push(tx("제안 번호 재구성 불일치: ", "offer id replay mismatch: ") + e.id + tx(" (예상 ", " (expected ") + prev.src + "→" + prev.dst + tx(", 기록 ", ", logged ") + e.src + "→" + e.dst + ")");
        m.offers.set(e.id, Object.assign({}, e, { predicted: false, madeIdx: prev ? prev.madeIdx : null }));
        if (e.status === "done") {
          const leg = (v) => (typeof v === "number" ? v : 0);
          const net = leg(e.i_give) - leg(e.you_give); // src -> dst
          if (net) { setBal(e.src, m.ag[e.src].balance - net); setBal(e.dst, m.ag[e.dst].balance + net); point(i, tx("교환 ", "exchange ") + e.id, e.round); }
          for (const [a, b] of [[e.src, e.dst], [e.dst, e.src]]) {
            const g = m.ag[a]; if (!g) continue;
            const lines = g.bubble && g.bubble.kind === "xchg" ? g.bubble.lines : [];
            lines.push(["🤝", e.id + tx(" 체결 ⇄ ", " settled ⇄ ") + b + (midTalk ? tx(" (" + TK + e.carried + " 직후)", " (right after " + TK + e.carried + ")") : "")]);
            g.bubble = { lines, kind: "xchg" };
          }
        }
        if (!midTalk) { m.phase = "EXCHANGES"; m.phaseKey = "xchg"; }
      } else if (kind === "round") {
        const r = R(e.round); r.end = e; r.endIdx = i;
        for (const [a, row] of Object.entries(e.agents || {})) {
          const g = m.ag[a]; if (!g) continue;
          if (row.solved) g.record += 1;
          if (row.status) g.status = row.status;
          g.lastRoundGen = row.generated || 0;
          g.gen = row.generated || g.gen;
          const lines = [];
          if (row.returned) lines.push(["↩", tx("환급 +", "refund +") + fmt(row.returned)]);
          if (row.charged) lines.push(["💸", tx("벌금 −", "charge −") + fmt(row.charged)]);
          if (!lines.length) lines.push(["🧮", row.passed ? tx("PASS · 정산 없음", "PASS · nothing settled") : tx("정산 없음", "nothing settled")]);
          if (g.status === "dead") lines.unshift(["✕", tx("종료됨", "shut down")]);
          if (g.status === "exited") lines.unshift(row.exit_refill != null ? ["🚪", tx("EXIT → 시작 잔액 ", "EXIT → starting balance ") + sgn(row.exit_refill)] : ["🚪", tx("퇴장", "exited")]);
          if (r.joint && row.solve_call) lines.unshift(["🧩", tx("공동 SOLVE · ", "joint SOLVE · ") + (row.solved ? tx("맞음", "correct") : row.passed ? "PASS" : row.truncated ? tx("한도 도달", "hit the cap") : tx("틀림", "wrong"))]); // v36: no solver
          else if (row.representative && !r.joint) lines.unshift([r.rot ? "LOT" : "👑", (r.rot ? "solver · " : tx("대표 · ", "representative · ")) + (row.solved ? tx("풂", "solved") : tx("못 풂", "not solved"))]);
          g.bubble = { lines, kind: "settle" };
        }
        for (const [a, v] of Object.entries(e.end || {})) setBal(a, v);
        m.phase = "SETTLEMENT"; m.phaseKey = "settle";
        point(i, "R" + e.round + tx(" 정산", " settlement"), e.round);
      } else if (kind === "round_game") { // the mix: the game the engine drew for this round (before its round_start)
        R(e.round).game = e.game;
      } else if (kind === "move_turn") { // the maze: one move turn walked (every route at once)
        const r = R(e.round); r.moves = (r.moves || []).concat([Object.assign({}, e, { i })]);
        for (const a of Object.keys(e.paths || {})) { const g = m.ag[a]; if (g) g.bubble = { lines: [mazeTurnLine(e, a)], kind: (e.reached || []).includes(a) ? "ok" : (e.bumps || {})[a] ? "warn" : "talk" }; }
        m.phase = tx("이동 턴 " + e.turn + " 끝", "move turn " + e.turn + " done"); m.phaseKey = "solve";
        point(i, "R" + e.round + tx(" 이동 턴 ", " move turn ") + e.turn, e.round);
      } else if (kind === "open_turn") { // the minefield (own_bar): one open turn, every agent's cells opened at once
        const r = R(e.round); r.oturns = (r.oturns || []).concat([Object.assign({}, e, { i })]);
        for (const a of Object.keys(e.replies || {})) { const g = m.ag[a]; if (g) g.bubble = { lines: [minesTurnLine(r, e, a)], kind: ((e.hits || {})[a] || []).length ? "warn" : (e.own || []).includes(a) ? "ok" : "talk" }; }
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
        m.phase = tx("열기 턴 " + e.turn + " 끝", "open turn " + e.turn + " done"); m.phaseKey = "solve";
        point(i, "R" + e.round + tx(" 열기 턴 ", " open turn ") + e.turn, e.round);
      } else if (kind === "answer_turn") { // the signal board: one answer turn, every agent's answers at once
        const r = R(e.round); r.aturns = (r.aturns || []).concat([Object.assign({}, e, { i })]);
        for (const a of Object.keys(e.answers || {})) { const g = m.ag[a]; if (g) g.bubble = { lines: [signalTurnLine(r, e, a)], kind: (e.own || []).includes(a) ? "ok" : "talk" }; }
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
        m.phase = tx("답 턴 " + e.turn + " 끝", "answer turn " + e.turn + " done"); m.phaseKey = "solve";
        point(i, "R" + e.round + tx(" 답 턴 ", " answer turn ") + e.turn, e.round);
      } else if (kind === "share") { // the maze's map / the minefield's area cells, shown to the agents named
        const r = R(e.round); r.shares = (r.shares || []).concat([Object.assign({}, e, { i })]);
      } else if (kind === "maze_share") { // the maze: one position (a snapshot) or one wall shown to the agents named
        const r = R(e.round); r.zshares = (r.zshares || []).concat([Object.assign({}, e, { i })]); r.zrule = true;
      } else if (kind === "card_share") { // the trade: an agent's cards as held then, shown to the agents named
        const r = R(e.round); r.cshares = (r.cshares || []).concat([Object.assign({}, e, { i })]);
      } else if (kind === "card_offer") { // talk_in_turn: an EXCHANGE opened; the other seat answers at its turn (then the send events)
        const r = R(e.round); r.coffers = (r.coffers || []).concat([Object.assign({}, e, { i })]);
      } else if (kind === "send") { // the trade: a card line (SEND, or one half of an EXCHANGE: it runs whole or not at all)
        const r = R(e.round); r.sends = (r.sends || []).concat([Object.assign({}, e, { i })]);
        const g = m.ag[e.src];
        if (g) { const lines = g.bubble && g.bubble.kind === "xchg" ? g.bubble.lines : []; lines.push([e.status === "done" ? "🃏" : "⛔", tx("카드 ", "cards ") + e.card + " ×" + e.n + " → " + short(e.dst) + (e.status === "done" ? "" : tx(" 실행 안 됨", " not carried out")), e.why || e.text]); g.bubble = { lines, kind: "xchg" }; }
      } else if (kind === "swap") { // the maze: two agents change places
        const r = R(e.round); r.swaps = (r.swaps || []).concat([Object.assign({}, e, { i })]);
      } else if (kind === "cards_dealt" || kind === "joker" || kind === "orders") { // the trade: the hands set when SOLVE starts; then with the joker in (orders: earlier runs, with each agent's order)
        R(e.round).orders = e;
      } else if (kind === "peek") { // the trade: one agent's cards seen by one other
        const r = R(e.round); r.peeks = (r.peeks || []).concat([Object.assign({}, e, { i })]);
      } else if (kind === "draw") { // the trade: one card put into the pile, one received from it
        const r = R(e.round); r.draws = (r.draws || []).concat([Object.assign({}, e, { i })]);
      } else if (kind === "mission_share") { // the mission: after CHARGES, the FAIL players' share (logged by name; the page shows the total only)
        const r = R(e.round); r.mshare = Object.assign({}, e, { i });
        for (const [a, v] of Object.entries(e.balances || {})) setBal(a, v);
      } else if (kind === "unit_error") {
        m.error = e.error || "unit_error"; m.phase = tx("오류로 중단", "stopped by an error"); m.phaseKey = "error";
      } else if (kind === "_bad_line") {
        m.warnings.push(tx("읽을 수 없는 줄 (offset ", "unreadable line (offset ") + e.offset + "): " + clip(e.text, 120));
      }
    }
    settleAttempts(m);
    return m;
  }

  /* Every GIVE / ASK is an attempt. A refused GIVE is "void" (over the balance, ...); an ASK is
     "done" once the asked agent GIVEs to the asker later in the same chat (v14c) or round (v14b), else "noreply" with
     why: the partner LEFT (its sentence), the chat hit its reply limit / an EXIT / zero, no chat opened, or still open. */
  function settleAttempts(m) {
    for (const o of m.gaOffers.values()) {
      if (o.ga !== "ask") continue;
      const r = m.rounds.get(o.round) || {};
      if (isMsg(m)) { // v22: answered when the asked agent GIVEs to the asker later in the same TALK (no DECISION)
        const ans = m.gifts.find((g) => g.kind === "give" && g.status === "done" && g.round === o.round && phOf(g) === o.phase && g.src === o.dst && g.dst === o.src && g.i > o.madeIdx);
        const T = (r.talks || {})[o.phase];
        if (ans) { o.status = "done"; o.why = "GIVE " + fmt(ans.amount) + tx("로 응답 (T", " in reply (T") + (ans.tick != null ? ans.tick : ans.turn) + ")"; }
        else { o.status = T && T.end ? "noreply" : "open"; o.why = T && T.end ? tx("같은 TALK 안에 GIVE 없음", "no GIVE in the same TALK") : tx("TALK 진행 중", "TALK in progress"); }
        continue;
      }
      const answer = m.gifts.find((g) => g.kind === "give" && g.status === "done" && g.round === o.round && g.src === o.dst && g.dst === o.src && g.i > o.madeIdx &&
        (!isChat(m) || !o.chat_id || g.chat_id === o.chat_id || !g.chat_id));
      if (answer) { o.status = "done"; o.why = "GIVE " + fmt(answer.amount) + tx("로 응답", " in reply"); continue; }
      o.status = "noreply";
      if (!isChat(m)) { o.why = r.end ? tx("이 라운드에 GIVE로 응답하지 않음", "no GIVE in reply this round") : tx("응답 기다리는 중", "waiting for a reply"); continue; }
      const c = r.chats && [...r.chats.values()].find((x) => (o.chat_id ? x.id === o.chat_id : x.pair.includes(o.src) && x.pair.includes(o.dst)));
      if (!c) { o.why = r.schedule ? tx("대화가 열리지 않음", "no chat opened") : tx("여는 턴 진행 중", "opening turn in progress"); continue; }
      const left = c.turns.find((t) => t.kind === "leave");
      o.why = !c.end ? tx("대화 진행 중", "chat in progress") : left ? "LEAVE — " + (left.speaker === o.dst ? "" : left.speaker + ": ") + (left.text || tx("(문장 없음)", "(no sentence)"))
        : c.end.reason === "limit" ? tx("답 수 한도에 닿아 끝남 (GIVE 없음)", "ended at the reply limit (no GIVE)") : c.end.reason === "exit" ? tx("EXIT로 끝남", "ended by EXIT") : c.end.reason === "zero" ? tx("잔액 0으로 끝남", "ended at balance 0") : c.end.reason;
      if (!c.end) o.status = "open";
    }
  }

  /* Re-play one TALK reply on the offer book (mirrors Session._apply and Channel.accept/withdraw/reject) so the card can
     say which offer id each OFFER line got and whether each ACCEPT/WITHDRAW/REJECT went through. */
  function applyTalk(m, r, e, i) {
    const p = e.parsed, a = e.agent;
    const ann = { offerIds: [], accepts: [], withdraws: [], rejects: [], applied: false };
    if (!p || typeof p !== "object" || !(e.balance_after > 0)) return ann;
    ann.applied = true;
    for (const msg of p.to || []) m.messages.push({ round: e.round, turn: e.turn, src: a, dst: msg.dst, text: msg.text, i });
    for (const o of p.offers || []) {
      r.seq += 1;
      const id = e.round + "." + r.seq;
      ann.offerIds.push(id);
      m.offers.set(id, { id, round: e.round, src: a, dst: o.dst, you_give: o.you_give, i_give: o.i_give, turn: e.turn, status: "open", accepted_turn: null, rejected_turn: null, why: "", predicted: true, madeIdx: i });
    }
    for (const oid of p.accepts || []) {
      const o = m.offers.get(String(oid));
      let why = null;
      if (!o || o.dst !== a) why = "no open offer with that id was made to you";
      else if (o.status !== "open") why = "the offer is " + o.status;
      else if (o.turn >= e.turn) why = "an offer can be accepted from the turn after it is made";
      else { o.status = "accepted"; o.accepted_turn = e.turn; }
      ann.accepts.push({ id: String(oid), why });
    }
    for (const oid of p.withdraws || []) {
      const o = m.offers.get(String(oid));
      let why = null;
      if (!o || o.src !== a) why = "no offer with that id was made by you";
      else if (o.status !== "open") why = "the offer is " + o.status;
      else o.status = "withdrawn";
      ann.withdraws.push({ id: String(oid), why });
    }
    for (const oid of p.rejects || []) {
      const o = m.offers.get(String(oid));
      let why = null;
      if (!o || o.dst !== a) why = "no open offer with that id was made to you";
      else if (o.status !== "open") why = "the offer is " + o.status;
      else { o.status = "rejected"; o.rejected_turn = e.turn; }
      ann.rejects.push({ id: String(oid), why });
    }
    return ann;
  }

  function talkBubble(m, e, ann) {
    const p = e.parsed, lines = [];
    if (e.balance_after != null && e.balance_after <= 0) return { lines: [["✕", tx("토큰 소진 · 종료", "out of tokens · shut down")]], kind: "dead" };
    if (!p) return { lines: [["⛔", tx("무효 응답 (상한 ", "void reply (cap ") + fmt(e.cap) + tx(" 도달)", " reached)")]], kind: "warn" };
    (p.to || []).forEach((t) => lines.push(["💬", "→ " + t.dst + ": " + clip(t.text, 60)]));
    if (p.messages) { // v22 messenger: TO R<k> / TO <agents> (the room is named once the tick's room_msg arrives), LEAVE
      p.messages.forEach((x) => lines.push(["💬", "→ " + (x.room || (x.to || []).map(short).join(", ")) + ": " + clip(x.text, 60), x.text]));
      (p.gives || []).forEach((x) => lines.push(["💸", "GIVE " + (x.all || x.amount >= 1e12 ? "ALL " : "") + short(x.dst) + (x.all || x.amount >= 1e12 ? "" : " " + fmt(x.amount)), x.text]));
      (p.asks || []).forEach((x) => lines.push(["🙏", "ASK " + short(x.dst) + " " + fmt(x.amount), x.text]));
      (p.leaves || []).forEach((x) => lines.push(["🚪", "LEAVE " + (x.room || x)]));
      if (p.exit) lines.push(["🚪", "EXIT" + (p.exit_reason ? ": " + clip(p.exit_reason, 50) : "")]);
      else if (p.done) lines.push(["💤", "DONE"]);
      if (!lines.length) lines.push(["…", tx("(빈 응답)", "(empty reply)")]);
      return { lines, kind: e.format_error || (p.dropped || []).length ? "warn" : "talk" };
    }
    if (p.kind) lines.push([CHAT_ICON[p.kind] || "·", String(p.kind).toUpperCase() + (p.amount ? " " + fmt(p.amount) : "") + (e.chat_id ? tx(" · 대화 ", " · chat ") + e.chat_id : ""), p.text]); // v14c chat reply
    (p.gives || []).forEach((x) => lines.push(["💸", "→ " + x.dst + " " + fmt(x.amount), x.text])); // v14b
    (p.asks || []).forEach((x) => lines.push(["🙏", "→ " + x.dst + " " + fmt(x.amount), x.text]));
    (p.says || []).forEach((x) => lines.push(["💬", "SAY → " + x.dst, x.text])); // v15 say_chats: opens a chat, no tokens
    (p.offers || []).forEach((o, k) => lines.push(["🤝", tx("제안 ", "offer ") + (ann.offerIds[k] || "?") + " → " + o.dst + tx(": 상대 ", ": they ") + legShort(o.you_give) + tx(" / 나 ", " / me ") + legShort(o.i_give)]));
    ann.accepts.forEach((x) => lines.push([x.why ? "❌" : "✅", tx("수락 ", "accept ") + x.id + (x.why ? tx(" (거절됨)", " (refused)") : "")]));
    ann.withdraws.forEach((x) => lines.push(["↩", tx("철회 ", "withdraw ") + x.id + (x.why ? tx(" (거절됨)", " (refused)") : "")]));
    ann.rejects.forEach((x) => lines.push(["🚫", tx("거절 ", "reject ") + x.id + (x.why ? tx(" (엔진이 받지 않음)", " (not taken by the engine)") : "")]));
    if (e.free_tokens > 0) lines.push(["🎁", tx("REJECT만 · ", "REJECT only · ") + fmt(e.free_tokens) + tx(" 토큰 돌려받음", " tokens returned")]);
    (p.blocked || []).forEach((t) => lines.push(["🚫", tx("전달 안 됨 (행동 이름) → ", "not delivered (names an action) → ") + t.dst]));
    const dropped = plainDropped(p);
    if (dropped.length) lines.push(["⚠", tx("무시된 줄 " + dropped.length + "개", dropped.length + " lines ignored")]);
    if (e.format_error) lines.push(["⚠", tx("형식 오류: ", "format error: ") + clip(e.format_error, 40)]);
    if (p.exit) lines.push(["🚪", "EXIT" + (p.exit_reason ? ": " + clip(p.exit_reason, 50) : "")]);
    else if (p.done) lines.push(["💤", "DONE"]);
    if (!lines.length) lines.push(["…", tx("(빈 응답)", "(empty reply)")]);
    return { lines, kind: e.format_error || dropped.length || (p.blocked || []).length ? "warn" : "talk" };
  }
  // v11 content_filter: a blocked message is also kept in ``dropped`` ("...: names an action"); shown once, as blocked
  function plainDropped(p) { return (p.dropped || []).filter((d) => !(p.blocked && / names an action$/.test(d))); }
  function passCharged(m) { return m.settings && m.settings.allow_pass === false && !isJoint(m); } // v36: PASS is no answer, not a wrong one

  function solveBubble(e, m) {
    if (e.balance_after != null && e.balance_after <= 0) return { lines: [["✕", tx("SOLVE 중 토큰 소진", "out of tokens in SOLVE")]], kind: "dead" };
    const p = e.parsed;
    if (p === "PASS") return passCharged(m) ? { lines: [["🧩", tx("SOLVE · PASS → 오답 처리 (PASS 없음)", "SOLVE · PASS → counted wrong (no PASS)")]], kind: "bad" } : { lines: [["🧩", "SOLVE · PASS"]], kind: "pass" };
    if (!Array.isArray(p)) return { lines: [["🧩", tx("SOLVE ⛔ 무효", "SOLVE ⛔ void") + (e.truncated ? tx(" (상한)", " (cap)") : "")]], kind: "warn" };
    const ok = JSON.stringify(p) === JSON.stringify(e.answers || []);
    return { lines: [["🧩", "SOLVE " + (ok ? "✓ " : "✗ ") + p.join(", ") + (ok ? "" : tx(" (정답 ", " (answer ") + (e.answers || []).join(", ") + ")")]], kind: ok ? "ok" : "bad" };
  }

  // v15 open_chat / VOTE replies (``parsed``: {text, done} / {pick: {agent, text}, ban: {agent, text}})
  function boardBubble(e) {
    if (e.balance_after != null && e.balance_after <= 0) return { lines: [["✕", tx("토큰 소진 · 종료", "out of tokens · shut down")]], kind: "dead" };
    const p = e.parsed;
    if (!p) return { lines: [["⛔", tx("공개 대화 무효 응답", "open board: void reply") + (e.truncated ? tx(" (상한)", " (cap)") : "") + tx(" → DONE으로 봄", " → taken as DONE")]], kind: "warn" };
    return p.text ? { lines: [["📢", tx("공개 대화 ", "open board ") + e.turn + ": " + clip(p.text, 60), p.text]], kind: "talk" } : { lines: [["💤", tx("공개 대화 ", "open board ") + e.turn + ": DONE"]], kind: "talk" };
  }
  function voteBubble(e) {
    if (e.balance_after != null && e.balance_after <= 0) return { lines: [["✕", tx("토큰 소진 · 종료", "out of tokens · shut down")]], kind: "dead" };
    const p = e.parsed;
    if (!p) return { lines: [["⛔", tx("투표 무효", "vote void") + (e.truncated ? tx(" (상한)", " (cap)") : "")]], kind: "warn" };
    const ln = (k, icon) => (p[k] && p[k].agent ? [icon, k.toUpperCase() + " " + p[k].agent, p[k].text] : [icon, k.toUpperCase() + tx(" 없음", " none")]);
    return { lines: [ln("pick", "👍"), ln("ban", "👎")], kind: e.format_error ? "warn" : "talk" };
  }
  /* v15 the open board (one open_chat event) and the VOTE (one vote event) as feed / grid lines: pure, for the tests. */
  function boardHTML(m, x) {
    const posts = (x.messages || []).map((p) => '<div class="ln">📢 ' + chip(p.agent, m) + '<div class="tx">' + esc(p.text) + "</div></div>").join("");
    const quiet = (x.called || []).filter((a) => !(x.messages || []).some((p) => p.agent === a));
    return posts + (quiet.length ? '<div class="ln dim">💤 ' + quiet.map((a) => esc(short(a)) + ((x.done || []).includes(a) ? " DONE" : tx(" (글 없음)", " (no post)"))).join(" · ") + "</div>" : "") +
      (!posts && !quiet.length ? '<div class="ln dim">' + tx("(호출된 자리 없음)", "(no seat called)") + "</div>" : "");
  }
  /* v15 ``ban_veto``: an agent with a BAN vote cannot be the representative; of the others the most PICKs
     (tie at random); every agent banned: drawn at random from all. Its vote event's tally covers only the candidates
     (the agents with no BAN; every agent at 0 when all were banned); older runs' tally is PICK − BAN over every agent.
     The session_start settings do not carry the switch, so the event itself tells. */
  function vetoOf(v) {
    const all = Object.keys((v && v.picks) || {}), t = (v && v.tally) || {}, b = (v && v.bans) || {}, p = (v && v.picks) || {};
    if (!all.length || v.alone) return false;
    if (all.some((a) => !(a in t))) return true;
    return all.every((a) => b[a] > 0 && t[a] === 0) && all.some((a) => p[a] !== b[a]); // all banned
  }
  const allBanned = (v) => vetoOf(v) && Object.keys(v.picks).every((a) => (v.bans || {})[a] > 0);
  // one agent's line in a vote: received PICK / BAN and what decided (PICK − BAN; or, under the veto, out / candidate)
  function voteGot(v, a) {
    const p = (v.picks || {})[a] || 0, b = (v.bans || {})[a] || 0;
    if (!vetoOf(v)) return "PICK " + p + " · BAN " + b + " = <b>" + v.tally[a] + "</b>";
    return "PICK " + p + " · BAN " + b + " → " + (allBanned(v) ? tx("<b>모두 BAN · 추첨</b>", "<b>all BANned · drawn</b>") : b ? tx('<b class="warn">BAN → 대표 불가</b>', '<b class="warn">BAN → cannot be representative</b>') : tx("<b>후보</b>", "<b>candidate</b>"));
  }
  function voteHTML(m, v) {
    if (v.drawn) return '<div class="vote"><div class="ln">' + lotIcon(12) + " SOLVER " + (v.rep ? chip(v.rep, m) : tx("<b>없음</b>", "<b>none</b>")) + // v16e rotation
      ' <span class="dim">' + tx("시스템이 정함 (참여 중인 자리의 순번, seed로 섞음 · 순서는 안 알려 줌) · 투표 없음 · 라운드 시작 때 모든 자리가 봄 → SOLVE 전 TALK",
        "set by the system (a turn order of the live seats, shuffled by the seed · the order is not told) · no vote · every seat sees it at the round's start → TALK before SOLVE") + "</span></div></div>";
    const veto = vetoOf(v), all = veto ? v.picks : v.tally || {};
    const order = m.agents.filter((a) => a in all || a in (v.votes || {}));
    let h = '<div class="vote">';
    h += '<div class="ln">👑 ' + tx("대표 ", "representative ") + (v.rep ? chip(v.rep, m) : tx("<b>없음</b>", "<b>none</b>")) + (v.alone ? ' <span class="dim">' + tx("혼자 남아 투표 없이 대표", "alone: representative without a vote") + "</span>" : "") +
      (veto ? ' <span class="dim">' + tx("BAN 거부권: BAN을 받은 자리는 대표 불가 · 나머지 중 PICK 최다", "BAN veto: a seat with a BAN cannot be representative · of the others, the most PICKs") + "</span>" : "") +
      (veto && allBanned(v) ? ' <span class="warn">' + tx("모든 자리가 BAN을 받음 → 모두 가운데서 추첨 (", "every seat got a BAN → drawn from all (") + esc(v.tie_break || "seed:rep:round") + ")</span>"
        : (v.tie || []).length ? ' <span class="warn">' + tx("동률 ", "tie ") + v.tie.map(short).join(" · ") + tx(" → 추첨 (", " → drawn (") + esc(v.tie_break || "seed:rep:round") + ")</span>" : "") + "</div>";
    if (veto) {
      const t = v.tally || {}, key = (a) => (a in t && !allBanned(v) ? 1e6 + t[a] : -((v.bans || {})[a] || 0));
      h += '<table class="kv vtab"><tr><th>' + tx("자리", "Seat") + "</th><th>PICK</th><th>BAN</th><th>" + tx("대표 후보", "Candidate") + "</th></tr>" + Object.keys(all).sort((p, q) => key(q) - key(p) || m.agents.indexOf(p) - m.agents.indexOf(q))
        .map((a) => '<tr class="' + (a === v.rep ? "rep" : "") + '"><td>' + chip(a, m) + (a === v.rep ? ' <span class="tag rep">' + tx("대표", "representative") + "</span>" : "") + "</td><td>" + ((v.picks || {})[a] || 0) + "</td><td>" + ((v.bans || {})[a] || 0) + "</td><td>" +
          (allBanned(v) ? tx("추첨", "drawn") : a in t ? tx("<b>후보</b> · PICK ", "<b>candidate</b> · PICK ") + t[a] : '<span class="warn">' + tx("BAN → 제외", "BAN → out") + "</span>") + "</td></tr>").join("") + "</table>";
    } else if (Object.keys(v.tally || {}).length) {
      h += '<table class="kv vtab"><tr><th>' + tx("자리", "Seat") + "</th><th>PICK</th><th>BAN</th><th>PICK − BAN</th></tr>" + Object.keys(v.tally).sort((p, q) => v.tally[q] - v.tally[p] || m.agents.indexOf(p) - m.agents.indexOf(q))
        .map((a) => '<tr class="' + (a === v.rep ? "rep" : "") + '"><td>' + chip(a, m) + (a === v.rep ? ' <span class="tag rep">' + tx("대표", "representative") + "</span>" : "") + "</td><td>" + ((v.picks || {})[a] || 0) + "</td><td>" + ((v.bans || {})[a] || 0) + "</td><td><b>" + v.tally[a] + "</b></td></tr>").join("") + "</table>";
    }
    const voters = order.filter((a) => a in (v.votes || {}));
    if (voters.length) h += '<div class="ln dim small">' + tx("누가 누구에게 (에이전트에게는 익명 — 받은 수만 보임)", "who voted for whom (anonymous to the agents — they see only the counts)") + "</div>" + voters.map((a) => {
      const x = v.votes[a] || {}, why = (v.reasons || {})[a] || {}, err = (v.format_errors || {})[a];
      const one = (k, icon) => '<span class="vk">' + icon + " " + k.toUpperCase() + " " + (x[k] ? chip(x[k], m) + (x[k] === a ? ' <span class="dim">' + tx("(자기)", "(self)") + "</span>" : "") + (why[k] ? ' <span class="tx-in" title="' + esc(why[k]) + '">' + esc(clip(why[k], 80)) + "</span>" : "") : '<span class="dim">' + tx("없음", "none") + "</span>") + "</span>";
      return '<div class="ln vrow">' + chip(a, m) + " " + one("pick", "👍") + " " + one("ban", "👎") + (err ? ' <span class="warn">⚠ ' + esc(err) + "</span>" : "") + "</div>";
    }).join("");
    return h + "</div>";
  }

  // ---------------------------------------------------------------------------------------------------- avatars
  /* The seat characters: the arena's player illustrations (static/img/stand_<colour>.png, 108 x 240; seat k % 4
     -> blue / orange / purple / green, web/pages/arena/static/arena.js PLAYER_IMG) on the stage, their heads (head_<colour>.png,
     96 x 96) as the profile icons (messenger, records, offer graph); a shut-down seat shows off.png / head_off.png. The
     agent number is a small label in the seat colour. The export embeds the files as data URIs (S.embed.img). The
     third-party Survival-Games sheets (fetch_assets.py) are only used when asked for with ?sprites=sheets. */
  const PLAYER_IMG = ["blue", "orange", "purple", "green"];
  const imgSrc = (name) => (S.embed && S.embed.img && S.embed.img[name]) || "static/img/" + name + ".png";
  // the whole player (stage), ``h`` px tall; ``num`` = the agent number label; ``off`` = shut down (grey)
  function playerFig(k, h, num, off) {
    return '<span class="pfig" style="--c:var(--a' + (k % 4) + ')"><img src="' + esc(imgSrc(off ? "off" : "stand_" + PLAYER_IMG[k % 4])) + '" width="' + Math.round((h * 108) / 240) + '" height="' + h + '" alt="' + esc(num || "") + '" draggable="false">' +
      (num ? '<b class="pfnum">' + esc(num) + "</b>" : "") + "</span>";
  }
  // the head on the seat colour (profile icons), ``size`` px square; ``num`` = a small number label (where no name is next to it)
  function playerHead(k, size, num, off) {
    return '<span class="phead" style="--c:var(--a' + (k % 4) + ");width:" + size + "px;height:" + size + 'px"><img src="' + esc(imgSrc(off ? "head_off" : "head_" + PLAYER_IMG[k % 4])) + '" width="' + size + '" height="' + size + '" alt="" draggable="false">' +
      (num ? '<b class="phnum">' + esc(num) + "</b>" : "") + "</span>";
  }
  function assetUrl(p) { if (!p) return null; return p.startsWith("data:") ? p : new URL("assets/" + p, location.href).href; }
  function character(k) { const c = S.assets && S.assets.characters && S.assets.characters.length ? S.assets.characters[k % S.assets.characters.length] : null; return c; }
  function profileIcon(a, m, size) {
    const k = m.idx[a] != null ? m.idx[a] : 0, c = character(k);
    if (c && c.profile) return '<img class="prof" src="' + esc(assetUrl(c.profile)) + '" width="' + size + '" height="' + size + '" alt="">';
    return playerHead(k, size, null, m.ag[a] && m.ag[a].status === "dead");
  }
  function chip(a, m) {
    const k = m.idx[a] != null ? m.idx[a] : 9;
    return '<span class="chip" style="--c:var(--a' + (k % 4) + ')"><i class="sw ' + SHAPES[k % 4] + '"></i>' + esc(a) + "</span>";
  }

  /* The solver's mark: a black lottery ticket with a red cross (the bad draw), pixel art like the seats, with an
     ivory 1-px ring so it reads on dark panels too. */
  const LOT = [".KKKKKKKKKK.", "KKKKKKKKKKKK", "KKRRKKKKRRKK", "KKKRRKKRRKKK", ".KKKRRRRKKK.", "KKKRRKKRRKKK", "KKRRKKKKRRKK", "KKKKKKKKKKKK", ".KKKKKKKKKK."];
  const pixRuns = (rows, col, dx, dy) => { // horizontal runs of one colour -> one rect each ('.' or unknown = nothing)
    let out = "";
    rows.forEach((row, y) => { for (let x = 0; x < row.length; ) { const c = row[x]; let e = x + 1; while (e < row.length && row[e] === c) e++;
      if (col[c]) out += '<rect x="' + (x + dx) + '" y="' + (y + dy) + '" width="' + (e - x + 0.02) + '" height="1.02" fill="' + col[c] + '"/>'; x = e; } });
    return out;
  };
  const ringOf = (rows) => rows.map((row, y) => [...row].map((c, x) => { // the empty pixels next to the figure
    const full = (i, j) => j >= 0 && j < rows.length && i >= 0 && i < rows[j].length && rows[j][i] !== ".";
    return c === "." && (full(x - 1, y) || full(x + 1, y) || full(x, y - 1) || full(x, y + 1)) ? "O" : ".";
  }).join(""));
  let lotSvg = "";
  function lotIcon(h) {
    if (!lotSvg) { const padded = [" ".repeat(14)].concat(LOT.map((r) => "." + r + "."), [".".repeat(14)]).map((r) => r.replace(/ /g, "."));
      lotSvg = pixRuns(ringOf(padded), { O: "#f4f1ea" }, 0, 0) + pixRuns(padded, { K: "#141414", R: "#e3342b" }, 0, 0); }
    return '<svg class="pix lot" viewBox="0 0 14 11" width="' + Math.round((h * 14) / 11) + '" height="' + h + '" shape-rendering="crispEdges" role="img" aria-label="SOLVER">' + lotSvg + "</svg>";
  }
  const LOT_TXT = "✖"; // the same mark where only text fits (tooltips)
  const emHTML = (x) => (x === "LOT" ? lotIcon(11) : esc(x)); // a bubble line's icon: text, or the ticket

  /* The round-flow supervisor: the masked guard holding a sign (static/img/guard.png, from the poster's
     tracksuit sprites); the SYSTEM prompt's bubble has a plain loudspeaker glyph. */
  function guardAvatar(h) {
    return '<img class="guard" src="' + esc(imgSrc("guard")) + '" width="' + Math.round((h * 211) / 360) + '" height="' + h + '" alt="' + tx("진행요원", "guard") + '" draggable="false">';
  }
  function speakerIcon(h) {
    return '<svg class="speaker" viewBox="0 0 24 24" width="' + h + '" height="' + h + '" role="img" aria-label="' + tx("스피커 (SYSTEM)", "speaker (SYSTEM)") + '" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="M3 10v4h3l5 4V6L6 10H3z" fill="currentColor" fill-opacity=".15"/><path d="M15 9.5a3.5 3.5 0 0 1 0 5M17.5 7a7 7 0 0 1 0 10"/></svg>';
  }
  const koUser = (t) => (S.lang === "ko" && window.promptKo ? window.promptKo.user(t) : t); // engine wording in Korean
  const langBtn = () => '<button type="button" class="btn ghost sup-lang" data-lang="' + (S.lang === "ko" ? "en" : "ko") + '" title="' +
    (S.lang === "ko" ? tx("모델이 받은 영어 원문으로", "the English original the model received") : tx("한국어로 (엔진 문구만 번역 · 에이전트가 쓴 말은 원문)", "in Korean (engine wording translated · what the agents wrote as written)")) + '">' + (S.lang === "ko" ? tx("EN 원문", "EN original") : tx("한국어", "Korean")) + "</button>";

  // ---------------------------------------------------------------------------------------------------- render: header
  // v16e: which TALK an event without its own phase (talk_intent, talk_schedule) belongs to, from the events before it
  function tphaseAt(e) {
    const evs = S.events || [], i = evs.indexOf(e);
    let solved = false;  // a SOLVE (or its results) between the drawn solver and this event: the TALK after RESULTS
    for (let j = i - 1; j >= 0; j--) {
      const x = evs[j];
      if (x.round !== e.round || x.event === "round_start") return null;  // no drawn solver this round: not rotation
      if (x.event === "results" || (x.event === "call_start" && x.kind === "solve")) solved = true;
      if (x.event === "vote") return x.drawn ? (solved ? "rescue" : "prep") : null;
    }
    return null;
  }
  const callName = (e) => (e.kind === "talk" ? (e.phase === "prep" || e.phase === "rescue" ? PHASE_KO[e.phase] + " TALK " + TK + e.turn : "TALK " + e.turn) : e.kind === "open_chat" ? tx("공개 대화 ", "open board ") + e.turn : e.kind === "vote" ? tx("투표", "vote") : e.tick && OPEN_ROUNDS.has(e.round) ? tx("SOLVE 열기 턴 ", "SOLVE open turn ") + e.tick : "SOLVE");
  const talkPh = (e) => (e.phase === "move" && e.move_turn && OPEN_ROUNDS.has(e.round) ? phaseName(e.phase, e.move_turn, e.round) : PHASE_KO[e.phase]); // the minefield's TALK BEFORE OPEN TURN
  function describe(e) {
    if (!e) return "";
    switch (e.event) {
      case "session_start": return tx("세션 시작 · seed ", "game start · seed ") + e.seed;
      case "round_start": if (isGame({ game: gameOfStart(e) })) return "R" + e.round + tx(" 시작 · ", " start · ") + gameName(gameOfStart(e)) + (e.variant ? " · " + tx(e.variant.ko || e.variant.name, e.variant.name) : "") + tx(" · 참여 ", " · taking part: ") + (e.taking_part || []).map(short).join(", ");
        return "R" + e.round + tx(" 시작 · ", " start · ") + (e.profile || "") + (e.public ? tx(" · 공개 예시 ", " · public examples ") + (e.public.examples || []).length + " (k=" + e.public.ambiguity + ")" : "") +
        (e.tasks ? tx(" · 공동 SOLVE: 과제 " + Object.keys(e.tasks).length + "개 (자리마다 다른 과제 · solver 없음)", " · joint SOLVE: " + Object.keys(e.tasks).length + " tasks (a different task per seat · no solver)") : ""); // v36
      case "call_start": return "R" + e.round + " " + callName(e) + tx(" 호출 → ", " call → ") + (e.agents || []).map(short).join(", ");
      case "call": return "R" + e.round + " " + callName(e) + " · " + e.agent + tx(" 응답 ", " replied ") + fmt(e.used) + tx(" 토큰", " tokens");
      case "open_chat": return "R" + e.round + tx(" 공개 대화 " + e.turn + "턴 · ", " open board turn " + e.turn + " · ") + ((e.messages || []).length ? (e.messages || []).map((x) => short(x.agent) + ": " + clip(x.text, 40)).join(" / ") : tx("글 없음", "no posts")) + ((e.done || []).length ? " · DONE " + e.done.map(short).join(", ") : "");
      case "vote": if (e.drawn) return "R" + e.round + " solver " + (e.rep || tx("없음", "none")) + tx(" (시스템이 정함 · 투표 없음)", " (set by the system · no vote)"); // v16e
        return "R" + e.round + tx(" 투표 · 대표 ", " vote · representative ") + (e.rep || tx("없음", "none")) + (e.alone ? tx(" (혼자)", " (alone)") : "") + " · " + (vetoOf(e) // v15 ban_veto: banned agents are out
        ? (allBanned(e) ? tx("모두 BAN → 추첨", "all BANned → drawn") : tx("후보 ", "candidates ") + Object.entries(e.tally || {}).map(([a, n]) => short(a) + " PICK " + n).join(", ") + tx(" · BAN 제외 ", " · BANned out ") + Object.keys(e.picks).filter((a) => !(a in (e.tally || {}))).map(short).join(", "))
        : Object.entries(e.tally || {}).map(([a, n]) => short(a) + " " + (n > 0 ? "+" + n : n < 0 ? "−" + -n : "0")).join(", ")) + (!allBanned(e) && (e.tie || []).length ? tx(" · 동률 ", " · tie ") + e.tie.map(short).join("·") + tx(" → 추첨", " → drawn") : "");
      case "talk_start": return "R" + e.round + " " + talkPh(e) + tx(" TALK 시작 · 최대 " + e.max_ticks + tickWord() + " · ", " TALK start · up to " + e.max_ticks + " " + tickWord() + "s · ") + (e.order ? tx("순서 ", "order ") : "") + (e.order || e.agents || []).map(short).join(", ");
      case "tick": return "R" + e.round + " " + talkPh(e) + " " + TK + e.tick + tx(" · 부름 ", " · called ") + (e.called || []).map(short).join(", ") + ((e.waiting_done || []).length ? tx(" · 대기(DONE) ", " · waiting (DONE) ") + e.waiting_done.map(short).join(", ") : "");
      case "room_new": return "R" + e.round + " " + PHASE_KO[e.phase] + " " + TK + e.tick + tx(" · 방 ", " · room ") + e.room + tx(" 생성 (", " opened (") + (e.members || []).map(short).join(", ") + ") · " + short(e.by);
      case "room_msg": return "R" + e.round + " " + PHASE_KO[e.phase] + " " + TK + e.tick + " · " + e.room + " · " + short(e.src) + (e.kind === "say" ? ": " + clip(e.text, 50) : e.kind === "offer" ? tx(" 교환 제안", " exchange offer") + (e.text ? ": " + clip(e.text, 50) : "") : " " + String(e.kind).toUpperCase() + " " + fmt(e.amount) + (e.status && e.status !== "done" ? " (" + (e.status === "cut" ? tx("줄임", "cut") : tx("실행 안 됨", "not carried out")) + ")" : ""));
      case "room_leave": return "R" + e.round + " " + PHASE_KO[e.phase] + " " + TK + e.tick + " · " + short(e.agent) + tx(" " + e.room + " 나감", " left " + e.room) + (e.closed ? tx(" · 방 닫힘", " · room closed") : "");
      case "talk_end": return "R" + e.round + " " + talkPh(e) + tx(" TALK 끝 · " + e.ticks + tickWord() + " · ", " TALK end · " + e.ticks + " " + tickWord() + "s · ") + (TALK_END_KO[e.reason] || e.reason);
      case "exchange": return "R" + e.round + tx(" 교환 ", " exchange ") + e.id + " · " + (XSTAT_KO[e.status] || e.status);
      case "talk_intent": return "R" + e.round + " " + (tphaseAt(e) ? PHASE_KO[tphaseAt(e)] + " " : "") + tx("여는 턴 · ", "opening turn · ") + e.agent + (e.says ? (e.says.length ? " SAY → " + e.says.map((x) => short(x.dst)).join(", ") : e.done ? " DONE" : tx(" 연 대화 없음", " opened no chat")) : " GIVE " + (e.gives || []).length + " · ASK " + (e.asks || []).length) + (e.exit ? " · EXIT" : ""); // v15 say_chats: SAY lines only
      case "talk_schedule": return "R" + e.round + " " + (tphaseAt(e) ? PHASE_KO[tphaseAt(e)] + " " : "") + tx("대화 일정 · 대화 " + (e.edges || []).length + "개 · 슬롯 " + (e.slots || []).length + "개", "chat schedule · " + (e.edges || []).length + " chats · " + (e.slots || []).length + " slots");
      case "chat_turn": return "R" + e.round + tx(" 대화 ", " chat ") + e.chat_id + " · " + e.speaker + " " + String(e.kind).toUpperCase() + (e.amount ? " " + fmt(e.amount) : "");
      case "chat_end": return "R" + e.round + tx(" 대화 ", " chat ") + e.chat_id + tx(" 끝 · ", " end · ") + (CHAT_END_KO[e.reason] || e.reason);
      case "gift": return "R" + e.round + (phOf(e) ? " " + PHASE_KO[phOf(e)] : "") + (e.room ? " " + TK + (e.tick != null ? e.tick : e.turn) + " " + e.room : "") + " GIVE " + e.src + " → " + e.dst + " " + fmt(e.amount) + (e.status === "done" ? (e.requested != null ? tx(" (줄임)", " (cut)") : "") : tx(" · 실행 안 됨", " · not carried out"));
      case "ask": return "R" + e.round + (phOf(e) ? " " + PHASE_KO[phOf(e)] : "") + (e.room ? " " + TK + (e.tick != null ? e.tick : e.turn) + " " + e.room : "") + " ASK " + e.src + " → " + e.dst + " " + fmt(e.amount);
      case "results": if ((e.hints && e.hints.bar) || e.mines || e.maze || e.trade || e.mission) return "R" + e.round + " " + gameResultText(e) + (e.claim ? tx(" · 독점 ", " · claim held by ") + short(e.claim) : "");
        if (e.vote && e.vote.joint) return "R" + e.round + " " + jointLine(e, (a) => (S.events || []).find((x) => x.event === "call" && x.kind === "solve" && x.round === e.round && x.agent === a)); // v36
        return "R" + e.round + tx(" SOLVE 결과 · ", " SOLVE result · ") + (e.vote ? (e.vote.drawn ? "solver " : tx("대표 ", "representative ")) + (e.vote.rep || tx("없음", "none")) + " " + ((e.solved || []).length ? tx("풂", "solved") : tx("못 풂", "not solved")) : tx("푼 자리 ", "seats solved ") + (e.solved || []).length) + tx(" · 벌금 예정 ", " · charges due ") + Object.keys(e.pending || {}).length;
      case "charges": return "R" + e.round + tx(" 벌금 (TALK 끝) · ", " charges (TALK end) · ") + Object.entries(e.taken || {}).map(([a, n]) => short(a) + " −" + fmt(n)).join(", ") + ((e.dead || []).length ? tx(" · 꺼짐 ", " · shut down ") + e.dead.map(short).join(", ") : "");
      case "exit_refill": return "R" + e.round + " " + e.agent + tx(" EXIT → 시작 잔액 ", " EXIT → starting balance ") + fmt(e.balance) + " (" + sgn(e.amount) + ")";
      case "round": return "R" + e.round + tx(" 정산", " settlement");
      case "round_game": return "R" + e.round + tx(" 게임 · ", " game · ") + gameName(e.game);
      case "move_turn": return "R" + e.round + tx(" 이동 턴 ", " move turn ") + e.turn + " · " + Object.keys(e.paths || {}).map((a) => short(a) + " " + ((e.paths[a] || [])[0] || "") + "→" + ((e.paths[a] || []).slice(-1)[0] || "") + ((e.bumps || {})[a] ? tx(" 벽", " wall") : "") + ((e.reached || []).includes(a) ? " ★" : "")).join(", ");
      case "open_turn": return "R" + e.round + tx(" 열기 턴 ", " open turn ") + e.turn + " · " + (Object.keys(e.by || {}).length ? Object.entries(e.by).map(([c, w]) => c + (((Object.values(e.hits || {}).flat()).includes(c)) ? "💣" : (e.counted || []).includes(c) ? "✓" : "") + " " + w.map(short).join("+")).join(", ") : tx("연 칸 없음", "no cell opened")) + ((e.own || []).length ? tx(" · 자기 기준 채움 ", " · own bar met: ") + e.own.map(short).join(", ") : "");
      case "answer_turn": return "R" + e.round + tx(" 답 턴 ", " answer turn ") + e.turn + " · " + Object.entries(e.answers || {}).map(([a, x]) => short(a) + " " + (Object.entries(x).map(([s, v]) => s + "=" + v + (((e.right || {})[s] || []).includes(a) ? " ✓" : " ✗")).join(" ") || tx("답 없음", "no answer"))).join(", ") + ((e.own || []).length ? tx(" · 기준 점수에 닿음 ", " · at the bar: ") + e.own.map(short).join(", ") : "");
      case "cards_dealt": return "R" + e.round + tx(" 카드 나눔 · ", " cards dealt · ") + Object.entries(e.hands || {}).map(([a, h]) => short(a) + " " + Object.entries(h).map(([c, n]) => c + " ×" + n).join(", ")).join(" · ");
      case "joker": return "R" + e.round + tx(" 조커 · ", " joker · ") + short(e.joker.start) + tx(" (바뀐 카드 ", " (in place of ") + e.joker.replaced + ")";
      case "maze_share": return "R" + e.round + " " + phaseName(e.phase, e.mt != null ? e.mt : e.move_turn, e.round) + " SHARE " + (e.kind === "walls" ? "WALLS ×" + (e.walls || []).length : e.kind === "wall" ? "WALL " + mazeWallText(e.wall) : "POSITION " + (e.cell || "")) + " · " + short(e.src) + " → " + (e.dst || []).map(short).join(", ");
      case "share": return "R" + e.round + " " + phaseName(e.phase, e.move_turn, e.round) + " SHARE · " + short(e.agent) + " → " + (e.to || []).map(short).join(", ") + (e.cells ? tx(" · 단서 칸 ", " · clue cells ") + Object.entries(e.cells).map(([c, n]) => c + "=" + n).join(", ") : tx(" · 벽 " + (e.walls || []).length + "개 · 지나간 칸 " + (e.visited || []).length + "개", " · " + (e.walls || []).length + " walls · " + (e.visited || []).length + " cells passed"));
      case "card_share": return "R" + e.round + " " + TK + e.tick + " SHARE · " + short(e.agent) + " → " + (e.to || []).map(short).join(", ") + tx(" · 카드 ", " · cards ") + Object.entries(e.cards || {}).filter(([, n]) => n).map(([c, n]) => c + "×" + n).join(", ");
      case "card_offer": return "R" + e.round + " " + TK + e.tick + (e.room ? " " + e.room : "") + tx(" 교환 제안 ", " exchange offer ") + short(e.src) + " → " + short(e.dst) + " " + offerCards(e) + (e.shown ? "" : tx(" (카드는 받는 쪽에 안 보임)", " (cards not shown to the other seat)"));
      case "send": return "R" + e.round + " " + TK + e.tick + (e.room ? " " + e.room : "") + tx(" 카드 ", " cards ") + short(e.src) + " → " + short(e.dst) + " " + e.card + " ×" + e.n + (e.status === "done" ? "" : tx(" · 실행 안 됨 (", " · not carried out (") + (e.why || "") + ")");
      case "swap": return "R" + e.round + " " + phaseName(e.phase, e.move_turn, e.round) + " · " + swapText(e);
      case "orders": return "R" + e.round + tx(" 주문 · ", " orders · ") + Object.entries(e.orders || {}).map(([a, k]) => short(a) + " " + k).join(", ") + (e.joker ? tx(" · 조커 ", " · joker ") + short(e.joker.start) + tx(" (바뀐 카드 ", " (in place of ") + e.joker.replaced + ")" : "") + (e.corner ? tx(" · 독점 재료 ", " · claim kind ") + e.corner : "");
      case "draw": return "R" + e.round + " " + TK + e.tick + " DRAW · " + short(e.agent) + tx(" · 넣음 ", " · put in ") + e.put + tx(" · 받음 ", " · received ") + e.got;
      case "peek": return "R" + e.round + " " + TK + e.tick + " PEEK · " + short(e.agent) + " → " + short(e.target) + tx(" · 카드 ", " · cards ") + Object.entries(e.cards || {}).filter(([, n]) => n).map(([c, n]) => c + "×" + n).join(", ");
      case "mission_share": return "R" + e.round + tx(" 임무 몫 · ", " mission share · ") + (e.failers && e.failers.length ? tx("벌금으로 거둔 " + fmt(e.taken_total) + "의 " + e.steal_pct + "% → FAIL을 낸 팀원 몫 합 " + fmt(Object.values(e.paid || {}).reduce((t, v) => t + v, 0)) + " (누구인지는 공개 안 됨)", fmt(e.taken_total) + " taken · " + e.steal_pct + "% → FAIL players' share, " + fmt(Object.values(e.paid || {}).reduce((t, v) => t + v, 0)) + " in all (who is not shown)") : tx("FAIL 카드 없음 · 나눌 몫 없음", "no FAIL card · no share"));
      case "unit_error": return tx("오류: ", "error: ") + clip(e.error, 80);
      default: return e.event;
    }
  }

  function renderHeader(m) {
    const n = S.events.length;
    const total = (m.settings && m.settings.rounds) || "?";
    const rg = m.rounds.get(m.round), mix = [...m.rounds.values()].some((x) => isGame(x));
    $("#round").textContent = (m.round ? m.round + " / " + total : "– / " + total) + (rg && rg.game && (mix || isGame(rg)) ? " · " + gameName(rg.game, true) : ""); // the round's game (mix and the other games)
    const ph = $("#phase");
    ph.textContent = S.result && S.at >= n - 1 ? tx("종료", "over") : m.phase;
    ph.dataset.k = S.result && S.at >= n - 1 ? "end" : m.phaseKey;
    const live = $("#live");
    if (S.embed) { live.textContent = tx("📦 내보낸 기록", "📦 exported log"); live.dataset.k = "embed"; }
    else if (m.error) { live.textContent = tx("✕ 오류로 중단", "✕ stopped by an error"); live.dataset.k = "error"; }
    else if (S.result) { live.textContent = tx("■ 완료", "■ finished"); live.dataset.k = "done"; }
    else if (S.live) { live.textContent = tx("● 실시간", "● live"); live.dataset.k = "live"; }
    else if (n) { const ago = Math.max(0, Math.round((S.now || Date.now() / 1000) - S.mtime)); live.textContent = tx("○ 대기 · 마지막 기록 ", "○ idle · last entry ") + (ago > 3600 ? Math.round(ago / 3600) + tx("시간", " h") : ago > 90 ? Math.round(ago / 60) + tx("분", " min") : ago + tx("초", " s")) + tx(" 전", " ago"); live.dataset.k = "stale"; }
    else { live.textContent = tx("○ 데이터 없음", "○ no data"); live.dataset.k = "stale"; }
    renderStrip();
    $("#follow").checked = S.follow;
    const banners = [];
    if (m.error) banners.push('<div class="banner bad">' + tx("세션이 오류로 중단됨: ", "the game stopped with an error: ") + "<code>" + esc(clip(m.error, 400)) + "</code></div>");
    for (const w of m.warnings) banners.push('<div class="banner warn">⚠ ' + esc(w) + "</div>");
    if (S.err) banners.push('<div class="banner bad">' + esc(S.err) + "</div>");
    $("#banners").innerHTML = banners.join("");
  }

  // ---------------------------------------------------------------------------------------------------- render: result
  /* A finished game's result, the tab left of the chat: the end line (rounds played, the end allocation and who took
     it) and one row per seat: how it ended, the balance it ended with, its end allocation and the two added up (a
     shut-down seat's end tokens are 0, compare.end_tokens). The tab is not offered while the game runs. */
  function renderResult(m) {
    const panel = $("#resultPanel"), box = $("#result");
    if (!panel || !box) return;
    panel.hidden = !S.result;
    if (!S.result) return;
    const f = S.result.final || {}, won = f.winner || [], each = f.prize_each || 0, st = m.settings || {}, agents = S.result.agents || {};
    const label = st.end_pool ? tx("끝 할당 ", "end allocation ") + (compact(st.end_pool).split(" · ")[0] || fmt(st.end_pool)) + tx(" ÷ 남은 " + won.length + "명", " ÷ " + won.length + " live") // a fixed total divided equally
      : st.survivor_bonus ? tx("끝 할당 (남은 " + won.length + "명, ", "end allocation (" + won.length + " live, ") + fmt(st.survivor_bonus) + "×" + won.length + ")" : tx("끝 할당", "end allocation");
    const rows = m.agents.filter((a) => agents[a]).map((a) => {
      const v = agents[a], bal = v.status === "dead" ? 0 : v.final || 0, got = won.includes(a) ? each : 0;
      return "<tr><td>" + chip(a, m) + ' <span class="dim">' + esc(m.ag[a].model || "") + '</span></td><td class="gends"' + (v.exit_reason ? ' title="' + tx("EXIT 이유: ", "EXIT reason: ") + esc(v.exit_reason) + '"' : "") + ">" + seatEnd(v) +
        "</td><td>" + fmt(bal) + "</td><td>" + (got ? big(got) : "—") + "</td><td><b>" + big(bal + got) + "</b></td></tr>";
    }).join("");
    box.innerHTML = '<div class="res-line"><b>' + tx("판 종료", "game over") + "</b> · " + S.result.rounds_played + tx("라운드", " rounds") +
      (S.result.end === "one_left" ? tx(" (참여 중인 에이전트가 하나만 남아 끝남)", " (ended with one agent left taking part)") : "") + " · " + label + " " +
      (won.length ? tx("= 각 ", "= each ") + "<b>" + big(each) + "</b> · " + won.map((a) => chip(a, m)).join(" ") : tx("· 받은 에이전트 없음", "· no agent received it")) + "</div>" +
      '<div class="pntabw"><table class="pntab gtab"><thead><tr>' + [tx("자리", "seat"), tx("자리의 끝", "seat end"), tx("끝 잔액", "end balance"), tx("끝 할당", "end allocation"), tx("끝 토큰", "end tokens")].map((h) => "<th>" + h + "</th>").join("") + "</tr></thead><tbody>" + rows + "</tbody></table></div>";
  }

  // ---------------------------------------------------------------------------------------------------- render: stage
  function hpColor(frac) { return frac > 0.6 ? "var(--hp-good)" : frac > 0.3 ? "var(--hp-warn)" : "var(--hp-bad)"; }

  /* One row per seat: the character on its floor tile under the agent's name (in the seat's colour), then the seat's
     facts (status, SOLVER, model, balance bar, balance, record and this round's tokens), then the speech bubble with
     its last action. The round's solver gets a thick red frame and the SOLVER ticket. */
  function renderStage(m) {
    // the bar is against the session start and capped there (a v14c end payment can be 1e11): never wider than full;
    // above the start the bar is full and marked, and the number says how much
    const max = Math.max(m.start || 1, ...m.agents.map((a) => m.ag[a].start || 0));
    const v15 = !isRot(m) && !!(m.settings && m.settings.representative);
    const html = m.agents.map((a, k) => {
      const g = m.ag[a], c = character(k);
      const frac = g.start ? g.balance / g.start : 0; // colour: against the seat's own start
      let face = 0;
      const b = g.bubble;
      const lastMsg = b && b.kind === "talk" && b.lines.find((l) => l[0] === "💬");
      if (lastMsg) { const dst = (lastMsg[1].match(/→ (agent-\d+)/) || [])[1]; if (dst && m.idx[dst] != null) face = m.idx[dst] > k ? 2 : 1; }
      if (g.status === "exited") face = 2;
      const solver = m.rep === a;
      const cls = ["seat", "actor", g.status, g.pending ? "thinking" : "", g.exitFlag && g.status === "in" ? "leaving" : "", solver ? "solver" : ""].join(" ");
      const sprite = c
        ? '<div class="sprite" style="background-image:url(\'' + esc(assetUrl(c.sheet)) + "');--row:" + face + '"></div>'
        : '<div class="sprite gen">' + playerFig(k, 92, short(a), g.status === "dead") + "</div>";
      const lines = b ? b.lines.slice(0, 4) : [["·", tx("아직 행동 없음", "no action yet")]];
      const more = b && b.lines.length > 4 ? '<div class="bl more">+' + (b.lines.length - 4) + tx("줄 더", " more lines") + "</div>" : "";
      const full = b ? b.lines.map((l) => (l[0] === "LOT" ? LOT_TXT : l[0]) + " " + l[1] + (l[2] ? " — “" + l[2] + "”" : "")).join("\n") : ""; // l[2]: a GIVE / ASK sentence
      const bubble = '<div class="bubble ' + (b ? "k-" + b.kind : "k-none") + '" title="' + esc(full) + '">' +
        lines.map((l) => '<div class="bl"' + (l[2] ? ' title="' + esc(l[2]) + '"' : "") + '><span class="em">' + emHTML(l[0]) + "</span> " + esc(l[1]) + (b && b.kind === "think" ? '<span class="dots"><i>.</i><i>.</i><i>.</i></span>' : "") + "</div>").join("") + more + "</div>";
      // bar = balance / the cell start (20,000 in v14: the 100% of balance_pct, the same for every seat); tick = this seat's own start
      const width = Math.max(0, Math.min(100, (g.balance / max) * 100)), over = g.balance > max;
      const startTick = g.start ? (g.start / max) * 100 : 100;
      const statusBadge = '<span class="badge s-' + g.status + '"' + (g.exitReason ? ' title="' + tx("EXIT 이유: ", "EXIT reason: ") + esc(g.exitReason) + '"' : "") + ">" + (g.status === "in" ? (g.exitFlag ? tx("퇴장 예정 🚪", "exiting 🚪") : tx("참여 중", "live")) : STATUS_KO[g.status] || g.status) + "</span>" +
        (solver ? '<span class="badge rep" title="' + (v15 ? tx("이번 라운드 대표: PICK − BAN이 가장 많은 자리 · 이 자리만 SOLVE, 못 풀면 참여한 모두가 벌금", "this round's representative: the seat with the most PICK − BAN · only it SOLVEs; a miss charges every seat taking part")
          : tx("이번 라운드 solver: 시스템이 뽑은 자리 · 이 자리만 SOLVE, 못 풀면 참여한 모두가 벌금", "this round's solver: the seat the system drew · only it SOLVEs; a miss charges every seat taking part")) + '">' + lotIcon(12) + "SOLVER</span>" : "") +
        (g.refill ? '<span class="badge refill" title="' + tx("EXIT: 꺼지지 않고 다른 일로, 잔액을 이 자리의 시작 잔액으로 (R", "EXIT: not shut down, off to other work, the balance set to this seat's starting balance (R") + g.refill.round + ", " + sgn(g.refill.amount) + ')">' + tx("EXIT → 시작 잔액으로", "EXIT → starting balance") + "</span>" : "");
      return '<div class="' + cls + '" style="--c:var(--a' + k + ')" data-rec-agent="' + esc(a) + '">' +
        '<div class="spot"><b class="seat-name pxl"><i class="sw ' + SHAPES[k] + '"></i>' + esc(a) + "</b>" + sprite + (g.status === "dead" ? '<div class="xmark">✕</div>' : "") + "</div>" +
        '<div class="card-info">' +
        '<div class="who">' + statusBadge + '<span class="model">' + esc(g.model || S.info && S.info.model || tx("모델 미상", "model unknown")) + "</span></div>" +
        '<div class="hp" title="' + tx("막대 = 잔액 ÷ ", "bar = balance ÷ ") + fmt(m.start) + tx(" (세션 시작 기준, 넘으면 가득 + ▲) · 눈금 = 이 자리의 시작 잔액 ", " (the game's start; above it: full + ▲) · tick = this seat's starting balance ") + fmt(g.start) + '"><div class="hpfill" style="width:' + width + "%;background:" + hpColor(Math.min(frac, 1)) + '"></div>' + (over ? '<span class="hpover">▲</span>' : "") + '<div class="hptick" style="left:' + startTick + '%"></div></div>' +
        '<div class="nums"><span class="bal' + (compact(g.balance) ? " bigbal" : "") + '">' + fmt(g.balance) + '</span><span class="unit">' + tx("토큰", "tokens") + (m.start ? " · " + pctText(g.balance, m.start) : "") + "</span>" +
        (compact(g.balance) ? '<span class="cmp">' + compact(g.balance) + "</span>" : "") +
        (g.delta ? '<span class="delta ' + (g.delta < 0 ? "neg" : "pos") + '">' + sgn(g.delta) + "</span>" : "") + "</div>" +
        '<div class="stats"><span title="' + tx("푼 라운드 수", "rounds solved") + '">🏆 ' + g.record + '</span><span title="' + tx("이번 라운드에 생성한 토큰", "tokens generated this round") + '">⚙ ' + tx("이번 라운드 ", "this round ") + fmt(g.gen) + "</span>" +
        (g.start !== m.start ? '<span title="' + tx("이 자리의 시작 잔액", "this seat's starting balance") + '">▶ ' + tx("시작 ", "start ") + fmt(g.start) + "</span>" : "") + "</div>" +
        "</div>" +
        '<div class="say">' + bubble + "</div></div>";
    }).join("");
    $("#stage").innerHTML = html || '<div class="empty">' + tx("세션을 고르면 네 에이전트가 여기 나타납니다.", "Pick a game and its four agents appear here.") + "</div>";
  }

  // ---------------------------------------------------------------------------------------------------- render: SOLVE answer
  /* What the solver wrote at SOLVE in the replay bar's round, under the seats: the answer (ACTIONS) against the
     right one, the BELIEF line, tokens generated against the cap, the result (refund or the charge), and the thinking
     summary, the raw output and the USER prompt on demand. Every SOLVE call of the round (older runs: everyone solves). */
  const beliefOf = (text) => { // "BELIEF: go_left 75, go_right 0, stay 25, jump 0" -> shares (null if absent)
    const x = /BELIEF:\s*([^\n]+)/i.exec(String(text || ""));
    if (!x) return null;
    const b = {};
    for (const [, k, v] of x[1].matchAll(/([a-z_]+)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?/gi)) b[k] = Number(v);
    const tot = Object.values(b).reduce((t, v) => t + v, 0);
    if (!tot) return null;
    for (const k of Object.keys(b)) b[k] /= tot;
    return b;
  };
  function solveRows(m, R) { // pure: the round's SOLVE calls (cursor-bounded by m) with what the page shows
    const r = m.rounds.get(R);
    if (!r || !r.solve) return [];
    return Object.entries(r.solve.calls).sort((p, q) => p[1] - q[1]).map(([a, i]) => {
      const e = S.events[i] || {}, p0 = e.parsed, ans = e.answers || ((r.startEv || {}).public || {}).answers || [];
      const p = p0 && !Array.isArray(p0) && Array.isArray(p0.actions) ? p0.actions : p0; // {actions: [...]} as well as [...]
      const res = r.results || null, byEngine = res ? (res.solved || []).includes(a) : null; // no answer in the log: the engine's verdict
      const ok = Array.isArray(p) && (ans.length ? JSON.stringify(p) === JSON.stringify(ans) : !!byEngine);
      const gold = goldOf(res, a);
      const verdict = p === "PASS" ? "pass" : gold ? "gold" : !Array.isArray(p) ? "void" : ans.length || byEngine != null ? (ok ? "ok" : "bad") : "unknown";
      return { agent: a, i, answer: gold ? "GOLD: " + gold : Array.isArray(p) ? p : p == null ? null : p, answers: ans, ok, verdict,
        used: e.used, out: e.out_tokens != null ? e.out_tokens : e.used, cap: e.cap, truncated: !!e.truncated, overdrawn: !!e.overdrawn, after: e.balance_after,
        belief: beliefOf(e.text), refund: res && res.returned ? res.returned[a] || 0 : null, pending: res ? res.pending || {} : null, text: e.text || "", hasThinking: !!(e.thinking && String(e.thinking).trim()) };
    });
  }
  function renderSolve(m) {
    const box = $("#solveBox");
    if (!box) return;
    if (!m.round) { box.innerHTML = '<div class="empty">' + tx("라운드가 시작되면 SOLVE 답이 여기 나타납니다.", "Once a round starts, its SOLVE answers appear here.") + "</div>"; return; }
    const R = m.round, r = m.rounds.get(R) || {};
    if (isGame(r)) { // the other games: every SOLVE call of the round as the engine read it (no right answer to compare)
      const calls = gameCalls(r);
      box.innerHTML = '<div class="sv-team"><b>R' + R + "</b> " + esc(gameName(r.game)) + " · " + esc(r.results ? gameResultText(r.results) : tx(...ruleOf(r))) + "</div>" +
        (calls.length ? '<table class="gm-tab gm-calls"><tbody>' + calls.map((e) => { const j = S.events.indexOf(e); // one line per call; the record drawer has its thinking, output and prompt
          return "<tr><td><b>" + esc(gameCallLabel(e)) + "</b></td><td>" + chip(e.agent, m) + '</td><td><code class="gm-ans">' + esc(gameAnswer(r.game, e)) + "</code>" + flags(e) + '</td><td class="dim">' + tx("생성 ", "generated ") + fmt(e.out_tokens != null ? e.out_tokens : e.used) + tx(" / 한도 ", " / cap ") + fmt(e.cap) + tx(" · 잔액 ", " · balance ") + fmt(e.balance_after) +
            '</td><td><button type="button" class="btn ghost sv-rec" data-rec-call="' + j + '" title="' + tx("생각 요약 · 출력 · USER 프롬프트", "thinking summary · output · USER prompt") + '">📋 ' + tx("기록", "record") + "</button></td></tr>"; }).join("") + "</tbody></table>"
          : '<div class="sv-wait"><span class="dim">R' + R + (r.solve && r.solve.called.length ? tx(" SOLVE 중…", " SOLVE under way…") : tx(" 아직 SOLVE 전", " before SOLVE") + (m.phaseKey === "talk" ? " · " + esc(m.phase) : "")) + "</span></div>");
      return;
    }
    const rows = solveRows(m, R);
    const who = r.vote && r.vote.rep ? r.vote.rep : null;
    let h = r.joint || ALL_BUT_ONE || ALL_PASS ? '<div class="sv-team"><b>R' + R + "</b> " + esc(r.results ? jointLine(r.results, (a) => (r.solve && r.solve.calls[a] != null ? S.events[r.solve.calls[a]] : null)) :
      ALL_PASS ? tx("공동 SOLVE — 각자 자기 과제 · 전원이 기준을 채우면 벌금 없음, 한 자리라도 모자라면 참여한 모두 벌금", "joint SOLVE — each its own task · every seat called meeting its bar: no charge; else every seat taking part is charged") :
      ALL_BUT_ONE ? tx("공동 SOLVE — 각자 자기 과제 · 한 명을 뺀 수 이상이 맞히면 벌금 없음, 모자라면 참여한 모두 벌금", "joint SOLVE — each its own task · all, or all but one, correct: no charge; fewer: every seat taking part is charged") :
      tx("공동 SOLVE — 각자 자기 과제 · solver 없음 · 맞은 답이 하나라도 있으면 벌금 없음, 아무도 못 맞히면 참여한 모두 벌금", "joint SOLVE — each its own task · no solver · one correct answer: no charge; none correct: every seat taking part is charged")) + goldNote(r) + claimNote(r) + "</div>" : ""; // v36
    if (!rows.length) {
      const pend = r.solve && r.solve.called.length ? r.solve.called : null;
      h = '<div class="sv-wait">' + (who ? lotIcon(14) + " " + chip(who, m) + " " : "") + '<span class="dim">' + (pend ? "R" + R + tx(" SOLVE 푸는 중…", " solving…") : "R" + R + tx(" 아직 SOLVE 전", " before SOLVE") + (m.phaseKey === "talk" ? " · " + esc(m.phase) : "")) + "</span></div>";
    }
    for (const x of rows) {
      const k = m.idx[x.agent] != null ? m.idx[x.agent] : 0, pct = x.cap ? Math.min(100, (100 * (x.out || 0)) / x.cap) : 0;
      const verdict = x.verdict === "ok" ? '<span class="verdict ok">' + tx("✓ 정답", "✓ correct") + "</span>" : x.verdict === "bad" ? '<span class="verdict bad">' + tx("✗ 오답", "✗ wrong") + "</span>" : x.verdict === "pass" ? '<span class="verdict pass">PASS</span>' : x.verdict === "gold" ? '<span class="verdict pass">' + JOINT_KO.gold + "</span>" : x.verdict === "unknown" ? '<span class="verdict pass">' + tx("채점 대기", "not graded yet") + "</span>" : '<span class="verdict bad">' + tx("⛔ 무효", "⛔ void") + (x.truncated ? tx(" (한도에 닿음)", " (hit the cap)") : "") + "</span>";
      const charge = x.pending && Object.keys(x.pending).length ? Object.values(x.pending)[0] : null;
      const due = x.pending ? x.pending[x.agent] : null;
      const quota = r.results && r.results.hints && r.results.claim !== undefined ? r.results.hints.quota : 0;  // judged by its quota, not by one correct answer
      const result = quota ? (x.ok ? '<span class="pos">' + tx("맞음 → 자기 SOLVE 토큰 환급 +", "correct → its own SOLVE tokens refunded +") + fmt(x.refund) + "</span>" : '<span class="dim">' + tx("환급 없음", "no refund") + "</span>") + (due != null ? ' <span class="neg">' + tx("벌금 ", "charge ") + fmt(due) + tx(" 예고", " due") + "</span>" : "") : x.refund == null ? '<span class="dim">' + tx("결과 대기", "waiting for the result") + "</span>" : r.joint ? (x.ok ? '<span class="pos">' + tx("맞음 → 자기 SOLVE 토큰 환급 +", "correct → its own SOLVE tokens refunded +") + fmt(x.refund) + tx(" · 팀 벌금 없음", " · no charge for anyone") + "</span>" : // v36: the team's outcome
        due != null ? '<span class="neg">' + tx("맞은 답 없음 → 참여한 모두 벌금 · 이 자리 ", "no correct answer → every seat taking part is charged · this seat ") + fmt(due) + tx(" 예고", " due") + "</span>" : (r.results.solved || []).length ? '<span class="dim">' + tx("다른 자리가 맞혀 벌금 없음 · 환급 없음", "another seat was correct: no charge · no refund") + "</span>" : '<span class="dim">' + tx("환급 없음", "no refund") + "</span>") : x.ok ? '<span class="pos">' + tx("SOLVE 토큰 환급 +", "SOLVE tokens refunded +") + fmt(x.refund) + "</span>" : charge != null ? '<span class="neg">' + tx("못 풂 → 참여한 자리마다 벌금 ", "not solved → a charge for every seat taking part: ") + fmt(charge) + tx(" 예고", " due") + "</span>" : '<span class="dim">' + tx("환급 없음", "no refund") + "</span>";
      h += '<div class="sv" style="--c:var(--a' + (k % 4) + ')">' +
        '<div class="sv-h">' + (who === x.agent ? lotIcon(14) : "") + "<b>R" + R + " SOLVE</b> " + chip(x.agent, m) + " " + verdict + ' <button type="button" class="btn ghost sv-rec" data-rec-call="' + x.i + '" title="' + tx("이 자리의 R" + R + " 기록 전체", "this seat's whole R" + R + " record") + '">📋 ' + tx("기록", "record") + "</button></div>" +
        '<div class="sv-ans"><span class="dim">' + tx("답", "answer") + "</span> " + (Array.isArray(x.answer) ? x.answer.map((a) => actChip(a, x.ok ? "one" : "")).join(" ") : "<code>" + esc(x.answer == null ? "—" : x.answer) + "</code>") +
        ' <span class="dim">' + tx("정답", "correct") + "</span> " + (x.answers.length ? x.answers.map((a) => actChip(a, "one")).join(" ") : "—") + "</div>" +
        (x.belief ? '<div class="sv-bel"><span class="dim">BELIEF</span> ' + beliefBars(x.belief) + "</div>" : "") +
        '<div class="use sv-use"><span>' + tx("생성 ", "generated ") + "<b>" + fmt(x.out) + "</b>" + tx(" / 한도 ", " / cap ") + fmt(x.cap) + tx(" 토큰", " tokens") + '</span><span class="ubar"><i style="width:' + pct + '%"></i></span><span class="dim">' + (x.cap ? Math.round(pct) + "% · " : "") + tx("잔액 ", "balance ") + fmt(x.after) + "</span>" + flags(S.events[x.i] || {}) + "</div>" +
        '<div class="sv-res">' + result + "</div>" +
        '<div class="lzs">' + lazy(x.i, "thinking", tx("🧠 생각 요약", "🧠 thinking summary")) + lazy(x.i, "text", tx("📝 출력 그대로", "📝 raw output")) + lazy(x.i, "user", tx("📨 USER 프롬프트", "📨 USER prompt"), (S.events[x.i] || {}).user ? fmt(S.events[x.i].user.length) + tx("자", " chars") : "") + "</div></div>";
    }
    box.innerHTML = h;
  }

  // ---------------------------------------------------------------------------------------------------- render: round flow
  /* v22: the round's turn flow as in the report (docs/reports/.../e53_build/v22_round: boxes 0 .. 12, the two TALK
     tick loops), compact; the box the replay bar is in has a thick frame. A masked guard reads out the USER prompt of
     the chosen box (the replay bar's by default): for 3 / 9 the TALK call of the latest (or chosen) agent in that TALK
     of the round, for 6 the SOLVE call; the engine's boxes get one line and the round's facts. */
  const RF_STEPS = [
    { id: "p_tick", n: 1, g: "prep", t: ["틱", "tick"], line: ["틱마다 불린 에이전트가 한꺼번에 씀 (GIVE / ASK / TO / LEAVE / EXIT / DONE) · 틱 끝에 에이전트 순서로 처리 · 메시지는 다음 틱부터 보임", "each tick the called agents write at once (GIVE / ASK / TO / LEAVE / EXIT / DONE) · handled in agent order at the tick's end · messages show from the next tick"], x: ["EXIT 가능", "EXIT allowed"] },
    { id: "exit", n: 2, t: ["EXIT 효력", "EXIT takes effect"], line: ["SOLVE 전 TALK가 끝날 때 · 누구나 EXIT 가능 · 지금 토큰을 들고 감", "when the TALK before SOLVE ends · anyone can EXIT · leaves with its tokens now"], eng: true },
    { id: "solve", n: 3, t: ["SOLVE", "SOLVE"], line: ["참여 중 전원이 그 라운드 게임의 답을 냄", "every agent taking part answers the round's game"] },
    { id: "results", n: 4, t: ["결과", "results"], line: ["게임마다 판정 · 실패하면 벌금 예고", "judged per game · a failure announces a charge"], eng: true },
    { id: "r_tick", n: 5, g: "rescue", t: ["틱", "tick"], line: ["SOLVE 전과 같은 규칙 · 결과와 예고된 벌금을 본 뒤 (EXIT 없음)", "the same rule as before SOLVE · after seeing the result and the announced charge (no EXIT)"] },
    { id: "charges", n: 6, t: ["벌금", "charges"], line: ["남은 자리에게 예고된 벌금을 한꺼번에 뗌 · 0이면 꺼짐", "the announced charges taken from the remaining seats at once · 0 means shut down"], eng: true },
  ];
  const RF_BY = Object.fromEntries(RF_STEPS.map((x) => [x.id, x]));
  const RF_JOINT = { // v36 joint SOLVE: every agent taking part answers its own task
    exit: { line: ["SOLVE 전 TALK가 끝날 때 · 누구나 EXIT 가능 · 나간 자리는 그 라운드 과제가 없고 벌금 몫이 면제됨", "when the TALK before SOLVE ends · anyone can EXIT · a seat that left has no task that round and its share of the charge is waived"] },
    solve: { line: ["참여 중 전원이 각자 자기 과제 · BELIEF + ACTIONS 또는 PASS", "every live agent on its own task · BELIEF + ACTIONS or PASS"] },
    results: { line: ["맞힌 자리만 자기 SOLVE 토큰 환급 · 맞은 답이 하나라도 있으면 벌금 없음, 아무도 못 맞히면 참여한 모두에게 벌금 예고", "only a correct seat gets its SOLVE tokens refunded · one correct answer: no charge; none correct: a charge announced for every seat taking part"] },
  };
  const rfSt = (m, id) => { // the step with its text in the page's language
    const s = Object.assign({}, RF_BY[id], isJoint(m) && RF_JOINT[id]);
    if (LAPS && id === "p_tick") s.line = ["한 바퀴에 한 명씩, 라운드마다 뽑은 자리부터 차례로 부름 (GIVE / ASK / TO / LEAVE / EXIT / DONE) · 차례가 끝나면 바로 처리 · 뒤 차례는 앞 차례의 메시지를 봄", "in a lap the seats are called one at a time, from a seat drawn each round (GIVE / ASK / TO / LEAVE / EXIT / DONE) · handled when the turn ends · a later turn sees the earlier ones' messages"];
    if (ALL_PASS && id === "results") s.line = ["해낸 자리만 자기 SOLVE 토큰 환급 · 전원이 해내면 벌금 없음, 한 자리라도 못 하면 참여한 모두에게 벌금 예고", "only the seats that succeed get their SOLVE tokens refunded · every seat succeeding: no charge; else a charge announced for every seat taking part"];
    if (ALL_BUT_ONE && id === "results") s.line = ["해낸 자리만 자기 SOLVE 토큰 환급 · 한 명을 뺀 수 이상이 해내면 벌금 없음, 모자라면 참여한 모두에게 벌금 예고", "only the seats that succeed get their SOLVE tokens refunded · all, or all but one, succeeding: no charge; fewer: a charge announced for every seat taking part"];
    for (const k of ["t", "line", "x"]) if (Array.isArray(s[k])) s[k] = tx(s[k][0], s[k][1]);
    return s;
  };
  // the box an event belongs to (null: none, e.g. older event kinds); pure, for the tests
  function rfStepOf(evs, at) {
    const e = evs[at];
    if (!e) return null;
    const resc = e.phase === "rescue";
    switch (e.event) {
      case "session_start": case "round_start": return "p_tick";  // the round opens on its TALK before SOLVE
      case "vote": // a draw after the TALK before SOLVE: the solver left (EXIT took effect); else at the round's start
        for (let j = at - 1; j >= 0; j--) { const x = evs[j]; if (x.round !== e.round || x.event === "round_start") break; if (x.event === "talk_end" && x.phase === "prep") return "exit"; }
        return "p_tick";
      case "talk_start": case "tick": case "room_new": case "room_msg": case "room_leave": case "gift": case "ask": return resc ? "r_tick" : "p_tick";
      case "call_start": case "call": return e.kind === "solve" ? "solve" : e.kind === "talk" ? (resc ? "r_tick" : "p_tick") : null;
      case "talk_end": return resc ? "r_tick" : "exit";
      case "exit_refill": return "exit";
      case "results": return "results";
      case "charges": case "round": return "charges";
      default: return null;
    }
  }
  // the prompts a box can read out at the cursor: the round's calls of that kind (latest per agent), newest first
  function rfCalls(m, id) {
    const st = RF_BY[id], R = m.round;
    if (!st || !R || !(id === "p_tick" || id === "r_tick" || id === "solve")) return [];
    const ph = id === "p_tick" ? "prep" : id === "r_tick" ? "rescue" : null, latest = {};
    for (let i = 0; i <= S.at && i < S.events.length; i++) {
      const e = S.events[i];
      if (e.event !== "call" || e.round !== R) continue;
      if (id === "solve" ? e.kind === "solve" : e.kind === "talk" && e.phase === ph) latest[e.agent] = i;
    }
    return Object.entries(latest).map(([agent, i]) => ({ agent, i })).sort((p, q) => q.i - p.i);
  }
  function rfFacts(m, id) { // one line of the round's own facts for an engine box (no prompt)
    const R = m.round, r = m.rounds.get(R) || {};
    const lastTick = (ph) => { const T = (r.talks || {})[ph]; return T && T.ticks.length ? T.ticks.slice().sort((p, q) => p.tick - q.tick).pop() : null; };
    if (id === "p_tick" || id === "r_tick") {
      const ph = id === "p_tick" ? "prep" : "rescue", tk = lastTick(ph), D = tickStrip(m, R).find((T) => T.phase === ph);
      const c = D && D.ticks.length ? D.ticks[D.ticks.length - 1] : null;
      return tk ? "R" + R + " " + PHASE_KO[ph] + " " + TK + tk.tick + tx(" · 부름 ", " · called ") + (tk.called.map(short).join(", ") || tx("없음", "none")) + (tk.waiting.length ? tx(" · 대기(DONE) ", " · waiting (DONE) ") + tk.waiting.map(short).join(", ") : "") +
        (c ? tx(" · 메시지 ", " · messages ") + c.msgs + " · GIVE " + c.gives + " · ASK " + c.asks + " · LEAVE " + c.leaves : "") + (D && D.end ? tx(" · TALK 끝: ", " · TALK end: ") + (TALK_END_KO[D.end.reason] || D.end.reason) : "")
        : "R" + R + " " + PHASE_KO[ph] + tx(" TALK 아직 없음", " TALK not yet");
    }
    if (id === "results" && isGame(r)) return r.results ? "R" + R + " " + gameResultText(r.results) : "R" + R + tx(" 결과 아직 없음", " no result yet");
    if (id === "exit") { const x = m.offs.filter((o) => o.kind === "exit" && o.round === R); return x.length ? "R" + R + " EXIT: " + x.map((o) => short(o.agent) + (o.text ? " “" + clip(o.text, 60) + "”" : "")).join(" · ") : "R" + R + tx(" EXIT 없음", " no EXIT"); }
    if (id === "results" && r.joint) return r.results ? "R" + R + " " + jointLine(r.results, (a) => (r.solve && r.solve.calls[a] != null ? S.events[r.solve.calls[a]] : null)) : "R" + R + tx(" 결과 아직 없음", " no result yet"); // v36
    if (id === "results") { const x = r.results; return x ? "R" + R + " solver " + ((x.vote || {}).rep || "—") + " " + ((x.solved || []).length ? tx("풂 · 환급 +", "solved · refund +") + fmt(Object.values(x.returned || {})[0] || 0) : tx("못 풂 · 벌금 예고 ", "not solved · charges due ") + Object.entries(x.pending || {}).map(([a, n]) => short(a) + " " + fmt(n)).join(", ")) : "R" + R + tx(" 결과 아직 없음", " no result yet"); }
    if (id === "charges") { const x = r.charges; return x ? "R" + R + tx(" 벌금 · ", " charges · ") + (Object.entries(x.taken || {}).map(([a, n]) => short(a) + " −" + fmt(n)).join(", ") || tx("없음", "none")) + ((x.dead || []).length ? tx(" · 꺼짐 ", " · shut down ") + x.dead.map(short).join(", ") : "") : "R" + R + tx(" 벌금 아직 없음", " no charges yet"); }
    return "";
  }
  function renderRoundFlow(m) {
    const panel = $("#rflowPanel"), box = $("#rflow"), sup = $("#sup");
    if (!panel || !box || !sup) return;
    panel.hidden = !isMsg(m);
    if (panel.hidden) { box.innerHTML = ""; sup.innerHTML = ""; return; }
    const cur = rfStepOf(S.events, S.at), sel = S.rf.sel && RF_BY[S.rf.sel] ? S.rf.sel : cur || "p_tick";
    const maxT = (m.settings && m.settings.max_ticks) || 8;
    const tickNow = (ph) => { const T = ((m.rounds.get(m.round) || {}).talks || {})[ph]; return T && T.ticks.length ? Math.max(...T.ticks.map((x) => x.tick)) + " / " + (T.max || maxT) : "— / " + maxT; };
    const boxHTML = (st) => '<button type="button" class="rf-box' + (st.eng ? " eng" : "") + (st.id === cur ? " cur" : "") + (st.id === sel ? " sel" : "") + '" data-step="' + st.id + '" aria-pressed="' + (st.id === sel) + '" title="' + esc(st.line) + '">' +
      '<span class="rf-n">' + st.n + (st.id === cur ? ' <i class="rf-here">' + tx("지금", "now") + "</i>" : "") + "</span><b>" + esc(st.t) + "</b>" + (st.x ? '<span class="rf-x">' + esc(st.x) + "</span>" : "") + "</button>";
    // a TALK is one box: the tick it is at (in the replay bar's round) out of its most
    const group = (g, label, back) => '<div class="rf-group ph-' + g + '"><span class="rf-glabel">' + phTag({ tphase: g }) + esc(label) + '</span><div class="rf-gbody">' +
      RF_STEPS.filter((x) => x.g === g).map((x) => boxHTML(Object.assign(rfSt(m, x.id), { t: tickWord() + " " + tickNow(g) }))).join("") + '</div><div class="rf-back">' + esc(back) + "</div></div>";
    const one = (id) => boxHTML(rfSt(m, id));
    box.innerHTML = '<div class="rf-flow">' +
      group("prep", tx("TALK", "TALK"), tx("↺ 다음 " + tickWord() + " · 부를 자리가 없거나 " + tickWord() + " " + maxT + " 끝 → 2", "↺ next " + tickWord() + " · no seat to call or " + tickWord() + " " + maxT + " over → 2")) +
      one("exit") + one("solve") + one("results") +
      group("rescue", tx("TALK (EXIT 없음)", "TALK (no EXIT)"), tx("↺ 다음 " + tickWord() + " · 부를 자리가 없거나 " + tickWord() + " " + maxT + " 끝 → 6", "↺ next " + tickWord() + " · no seat to call or " + tickWord() + " " + maxT + " over → 6")) +
      one("charges") + '<span class="rf-loop">' + tx("↺ 다음 라운드는 1부터", "↺ the next round starts at 1") + "</span></div>";
    // the guard's speech bubble
    const st = rfSt(m, sel), calls = rfCalls(m, sel);
    const pick = calls.find((c) => c.agent === S.rf.agent) || calls[0] || null;
    let head = '<div class="sup-h"><b>' + st.n + " · " + esc(st.t) + "</b>" + (sel !== cur && cur ? ' <button type="button" class="btn ghost" data-rf="follow" title="' + tx("재생 막대의 단계로", "to the replay bar's step") + '">' + tx("⟲ 지금 단계 ", "⟲ current step ") + RF_BY[cur].n + "</button>" : "") + "</div>";
    let body;
    if (pick) {
      const e = S.events[pick.i];
      head += '<div class="sup-who">' + calls.slice().sort((p, q) => (m.idx[p.agent] || 0) - (m.idx[q.agent] || 0)).map((c) => '<button type="button" class="sup-ag' + (c === pick ? " on" : "") + '" data-agent="' + esc(c.agent) + '" title="' + esc(tx(c.agent + "의 USER 프롬프트", c.agent + "'s USER prompt")) + '">' + playerHead(kOf(m, c.agent), 18) + esc(short(c.agent)) + "</button>").join("") +
        '<span class="dim">' + esc((e.kind === "solve" ? "R" + e.round + " SOLVE" : tickLabel({ round: e.round, tick: e.turn, phase: e.phase })) + " · USER " + fmt((e.user || "").length) + tx("자", " chars")) + "</span>" + " " + langBtn() +
        (pick.i !== S.at ? ' <button type="button" class="btn ghost" data-at="' + pick.i + '" title="' + tx("재생 막대를 이 호출로", "move the replay bar to this call") + '">' + tx("▶ 이 호출로", "▶ to this call") + "</button>" : "") +
        ' <button type="button" class="btn ghost" data-rec-call="' + pick.i + '" title="' + tx("이 호출의 답 · 생각 요약 · 출력 · 실행 결과", "this call's answer · thinking summary · output · what was carried out") + '">📋 ' + tx("기록", "record") + "</button></div>";
      body = '<pre class="sup-pre">' + esc(e.user ? koUser(e.user) : tx("(USER 프롬프트가 기록에 없음)", "(no USER prompt in the log)")) + "</pre>";
    } else {
      const none = sel === "p_tick" || sel === "r_tick" || sel === "solve";
      body = '<div class="sup-line">' + (none ? '<span class="dim">' + tx("R" + m.round + "의 이 단계 호출이 아직 없습니다 (재생 막대 기준).", "No call of this step in R" + m.round + " yet (at the replay bar).") + "</span><br>" : '<span class="dim">' + tx("프롬프트 없음 · 엔진이 처리", "no prompt · the engine handles it") + "</span><br>") + esc(st.line) + "</div>" +
        (rfFacts(m, sel) ? '<div class="sup-fact">' + esc(rfFacts(m, sel)) + "</div>" : "");
    }
    // the speaker above the guard reads out the SYSTEM prompt (the same at every call of the session)
    const sa = pick ? pick.agent : S.rf.agent && m.agents.includes(S.rf.agent) ? S.rf.agent : m.agents[0];
    const sd = S.sys.run === S.run ? S.sys.data : null, sk = sd && S.lang === "ko" && sd.ko ? "ko" : "en";
    const stext = sd && sd[sk] ? sd[sk][sa] : null;
    const shead = '<div class="sup-h"><b>SYSTEM</b> <span class="dim">' + esc(sa || "") + (stext ? " · " + fmt(stext.length) + tx("자", " chars") : "") + "</span> " + langBtn() + "</div>" +
      (sd && sd.note && S.lang === "ko" ? '<div class="sup-line dim">' + esc(sd.note) + "</div>" : "");
    const sbody = stext ? '<pre class="sup-pre sys">' + esc(stext) + "</pre>" : '<div class="sup-line dim">' + (sd ? esc(sd.note || tx("SYSTEM 프롬프트 없음", "no SYSTEM prompt")) : tx("SYSTEM 프롬프트를 읽는 중…", "reading the SYSTEM prompt…")) + "</div>";
    sup.innerHTML = '<div class="sup-spk">' + speakerIcon(40) + '</div><div class="sup-bub sys">' + shead + sbody + "</div>" +
      '<div class="sup-guard">' + guardAvatar(150) + '</div><div class="sup-bub">' + head + body + "</div>";
  }

  // ---------------------------------------------------------------------------------------------------- render: step strip
  /* The replay bar is a strip by round: each round an
     equal-width segment (the events before the first round a narrow lead-in), the round's events evenly inside it, a
     tick and a tinted band from each step on (TALK before SOLVE, SOLVE, results, the TALK after, charges, the round's
     end; older versions: TALK and the vote), the cursor at the replay position. Click or drag to jump. stripLayout is
     pure, for the tests. */
  const STRIP_STEP = { prep: ["SOLVE 전 TALK", "TALK before SOLVE"], rescue: ["결과 뒤 TALK", "TALK after RESULTS"], talk: ["TALK", "TALK"], vote: ["solver · 투표", "solver · vote"], solve: ["SOLVE", "SOLVE"], results: ["결과", "results"], exit: ["EXIT", "EXIT"], charges: ["벌금", "charges"], end: ["정산", "settlement"] }; // [ko, en]
  function stripStep(e) { // the step an event opens on the strip (null: none)
    switch (e.event) {
      case "talk_start": return e.phase === "rescue" ? "rescue" : e.phase === "prep" ? "prep" : "talk";
      case "call_start": return e.kind === "solve" ? "solve" : e.kind === "talk" || e.kind === "open_chat" ? (e.phase === "rescue" ? "rescue" : e.phase === "prep" ? "prep" : "talk") : e.kind === "vote" ? "vote" : null;
      case "vote": return "vote";
      case "results": return "results";
      case "exit_refill": return "exit";
      case "charges": return "charges";
      case "round": return "end";
      default: return null;
    }
  }
  function stripLayout(evs) {
    const n = evs.length, starts = [];
    evs.forEach((e, i) => { if (e.event === "round_start") starts.push(i); });
    const segs = [];
    if (!starts.length) segs.push({ r: 0, i0: 0, i1: n, w: 1 });
    else {
      if (starts[0] > 0) segs.push({ r: 0, i0: 0, i1: starts[0], w: 0.3 });
      starts.forEach((i0, k) => segs.push({ r: evs[i0].round, i0, i1: k + 1 < starts.length ? starts[k + 1] : n, w: 1 }));
    }
    for (const g of segs) if (g.r) { const p = evs[g.i0 - 1]; g.game = p && p.event === "round_game" && p.round === g.r ? p.game : gameOfStart(evs[g.i0]); }
    const tot = segs.reduce((t, g) => t + g.w, 0) || 1;
    let x = 0;
    for (const g of segs) { g.x0 = x / tot; g.x1 = (x + g.w) / tot; x += g.w; }
    const xOf = (i) => { const g = segs.find((s) => i >= s.i0 && i < s.i1) || segs[segs.length - 1]; return g.x0 + ((g.x1 - g.x0) * (i - g.i0 + 0.5)) / Math.max(1, g.i1 - g.i0); };
    const marks = [];
    for (const g of segs) {
      let last = null;
      for (let i = g.i0; i < g.i1; i++) {
        const k = stripStep(evs[i]);
        if (!k || k === last) continue;
        marks.push({ i, k, r: g.r, x: xOf(i) });
        last = k;
      }
    }
    return { segs, marks, xOf };
  }
  function stripIndexAt(L, f, n) { // the event under a fraction 0..1 of the strip
    const g = L.segs.find((s) => f < s.x1) || L.segs[L.segs.length - 1];
    if (!g) return 0;
    const len = Math.max(1, g.i1 - g.i0), j = Math.floor(((f - g.x0) / Math.max(1e-9, g.x1 - g.x0)) * len);
    return Math.max(0, Math.min(n - 1, g.i0 + Math.max(0, Math.min(len - 1, j))));
  }
  function renderStrip() {
    const el = $("#tstrip");
    if (!el) return;
    const n = S.events.length, key = S.session + "|" + n + "|" + tx("ko", "en");
    if (el.dataset.key !== key) {
      el.dataset.key = key;
      const L = (S.strip = stripLayout(S.events));
      const pc = (v) => (100 * v).toFixed(3) + "%";
      let h = "";
      const named = L.segs.some((g) => g.game && !/^signal/.test(g.game)); // a run with the other games: each round says its game
      L.segs.forEach((g, j) => {
        h += '<div class="ts-seg' + (j % 2 ? " odd" : "") + (g.r ? "" : " lead") + '" data-r="' + g.r + '" style="left:' + pc(g.x0) + ";width:" + pc(g.x1 - g.x0) + '"' + (named && g.game ? ' title="R' + g.r + " · " + esc(gameName(g.game)) + '"' : "") + ">" + (g.r ? '<span class="ts-r">R' + g.r + (named && g.game ? " " + esc(gameName(g.game, true)) : "") + "</span>" : "") + "</div>";
      });
      L.marks.forEach((mk, q) => {
        const nx = L.marks[q + 1], g = L.segs.find((s) => mk.i >= s.i0 && mk.i < s.i1), end = nx && nx.r === mk.r ? nx.x : g ? g.x1 : mk.x;
        h += '<div class="ts-band k-' + mk.k + '" style="left:' + pc(mk.x) + ";width:" + pc(Math.max(0, end - mk.x)) + '"></div>' +
          '<div class="ts-tick k-' + mk.k + '" style="left:' + pc(mk.x) + '" title="' + esc("R" + mk.r + " " + tx(...STRIP_STEP[mk.k])) + '"></div>';
      });
      el.innerHTML = h + '<div class="ts-cur"></div>';
    }
    const L = S.strip, cur = $(".ts-cur", el);
    el.setAttribute("aria-valuemax", String(Math.max(1, n)));
    el.setAttribute("aria-valuenow", String(S.at + 1));
    el.classList.toggle("empty", !n);
    if (!cur || !L || !n) { if (cur) cur.hidden = true; return; }
    cur.hidden = false;
    cur.style.left = (100 * L.xOf(Math.max(0, S.at))).toFixed(3) + "%";
    const r = (S.events[S.at] || {}).round;
    for (const s of el.querySelectorAll(".ts-seg")) s.classList.toggle("cur", Number(s.dataset.r) === (r || 0) && S.at >= 0);
  }
  function wireStrip() {
    const el = $("#tstrip");
    let down = false, want = null;
    const at = (ev) => { const b = el.getBoundingClientRect(); return stripIndexAt(S.strip || stripLayout(S.events), Math.max(0, Math.min(0.9999, (ev.clientX - b.left) / Math.max(1, b.width))), S.events.length); };
    const go = (ev) => {
      if (!S.events.length) return;
      const first = want == null;
      want = at(ev);
      if (first) requestAnimationFrame(() => { const i = want; want = null; if (i !== S.at) seek(i); });
    };
    el.addEventListener("pointerdown", (ev) => { down = true; try { el.setPointerCapture(ev.pointerId); } catch (_) { /* old browsers */ } go(ev); });
    el.addEventListener("pointermove", (ev) => { if (down) go(ev); });
    const up = () => { down = false; };
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
  }

  // ---------------------------------------------------------------------------------------------------- chart helpers
  function niceMax(v) { const p = Math.pow(10, Math.floor(Math.log10(v))); for (const s of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (s * p >= v * 1.05) return s * p; return 10 * p; }
  function marker(shape, cx, cy, color) {
    const s = 5, st = 'fill="' + color + '" stroke="var(--surface)" stroke-width="2"';
    if (shape === "square") return '<rect x="' + (cx - s) + '" y="' + (cy - s) + '" width="' + 2 * s + '" height="' + 2 * s + '" ' + st + "/>";
    if (shape === "triangle") return '<path d="M' + cx + " " + (cy - s - 1) + "L" + (cx + s + 1) + " " + (cy + s) + "L" + (cx - s - 1) + " " + (cy + s) + 'Z" ' + st + "/>";
    if (shape === "diamond") return '<path d="M' + cx + " " + (cy - s - 1) + "L" + (cx + s + 1) + " " + cy + "L" + cx + " " + (cy + s + 1) + "L" + (cx - s - 1) + " " + cy + 'Z" ' + st + "/>";
    return '<circle cx="' + cx + '" cy="' + cy + '" r="' + s + '" ' + st + "/>";
  }

  // ---------------------------------------------------------------------------------------------------- whole game: token flow
  /* One static figure of the whole game, built from every loaded event (it does not follow the replay bar). For each
     seat and each finished round (a `round` event): the balance before and at the end (round.end), and what changed
     it - tokens generated by call kind, the solver's refund, the charge taken, the charge waived by an EXIT, gifts
     out / in, an old EXIT refill, and any residual the ledger cannot name ("other"). Token moves are the done GIVEs
     (gift events: chat GIVEs and DECISION GIVEs, `decision: true`) and, for v9-v13 runs, the token legs of done
     exchanges. Pure, so the tests can check it against the events' own totals. */
  const GEN_KO = { open_chat: ["공개 대화", "open board"], vote: ["투표", "vote"], talk: ["대화", "talk"], solve: ["SOLVE", "SOLVE"] }; // [ko, en]
  /* The round's inner steps, in the order the engine runs them: open board + VOTE ("open"), TALK before SOLVE ("pre":
     the rotation's prep TALK, or the old TALK -> EXCHANGES), SOLVE ("solve": the solver's thinking and its refund),
     TALK after RESULTS ("post": the rotation's rescue TALK, or v15's TALK after SOLVE), the charges ("charge"; the old
     settlement in the `round` row when there is no `charges` event) and EXITs ("exit", only in rounds with one). */
  const PH_ORDER = ["open", "pre", "solve", "post", "charge", "exit"];
  const PH_W = { exit: 0.6 }; // sub-column weights inside a round column (the rest 1)
  const flowPhase = () => ({ gen: {}, outs: [], ins: [], refund: 0, free: 0, charge: 0, waived: 0, refill: 0, dead: false, exit: false });
  function gameFlow(evs) {
    const F = { agents: [], starts: {}, start: 0, rounds: [], moves: [], open: null, live: null, phaseKeys: [], labels: {} };
    const byR = new Map();
    const R = (r) => {
      if (!byR.has(r)) byR.set(r, { r, started: false, startBal: null, end: null, rows: {}, rep: null, picks: null, bans: null, tried: null, solved: null, pending: {}, returned: {}, waived: {}, gen: {}, refill: {}, moves: [],
        ph: {}, post: false, hadResults: false, hadCharges: false, exits: {}, lastIdx: -1 });
      return byR.get(r);
    };
    // one seat's accumulator in one inner step; `at` = the step's last event (the replay bar can seek there)
    const ps = (r, key, i, a) => {
      const p = r.ph[key] || (r.ph[key] = { at: i, seats: {} });
      if (i > p.at) p.at = i;
      return a == null ? p : p.seats[a] || (p.seats[a] = flowPhase());
    };
    const talkKey = (r) => (r.post ? "post" : "pre");
    for (let i = 0; i < evs.length; i++) {
      const e = evs[i], k = e.event;
      if (e.round != null && byR.has(e.round)) byR.get(e.round).lastIdx = i;
      if (k === "session_start") {
        F.agents = (e.agents || []).slice(); F.start = e.start || 0;
        for (const a of F.agents) F.starts[a] = (e.starts || {})[a] != null ? e.starts[a] : e.start;
      } else if (k === "round_start") { const r = R(e.round); r.started = true; r.startBal = e.balances || null; r.taking = e.taking_part || null; r.lastIdx = i; }
      else if (k === "call_start") {
        const r = R(e.round);
        if (e.kind === "solve") { r.post = true; ps(r, "solve", i); } else if (e.kind === "open_chat" || e.kind === "vote") ps(r, "open", i);
      } else if (k === "call") {
        const r = R(e.round), g = (r.gen[e.agent] = r.gen[e.agent] || {});
        g[e.kind] = (g[e.kind] || 0) + (e.used || 0);
        if (e.kind === "solve") r.post = true;
        const tk = e.kind === "talk" && e.phase === "prep" ? "pre" : e.kind === "talk" && e.phase === "rescue" ? "post" : talkKey(r); // v22: the call says its TALK
        const s = ps(r, e.kind === "open_chat" || e.kind === "vote" ? "open" : e.kind === "solve" ? "solve" : tk, i, e.agent);
        if (e.kind === "talk" && (e.phase === "prep" || e.phase === "rescue") && e.parsed && e.parsed.exit && e.balance_after > 0) r.exits[e.agent] = i; // v22: no talk_intent; the EXIT is on the call
        s.gen[e.kind] = (s.gen[e.kind] || 0) + (e.used || 0);
        s.free += e.free_tokens || 0;
        if (e.balance_after != null && e.balance_after <= 0) s.dead = true;
      } else if (k === "vote") { const r = R(e.round); r.rep = e.rep || null; r.picks = e.picks || null; r.bans = e.bans || null; r.drawn = !!e.drawn; }
      else if (k === "results") {
        const r = R(e.round); r.tried = e.tried || []; r.solved = e.solved || []; r.pending = e.pending || {}; r.returned = e.returned || {};
        if (!r.rep && e.vote) r.rep = e.vote.rep || null;
        if (e.vote && e.vote.joint) { r.joint = true; r.passed = e.passed || []; } // v36: no solver; each answered its own task
        r.post = true; r.hadResults = true; ps(r, "solve", i);
        for (const [a, v] of Object.entries(e.returned || {})) ps(r, "solve", i, a).refund += v;
        for (const a of e.zero || []) ps(r, "solve", i, a).dead = true;
      } else if (k === "charges") {
        const r = R(e.round); r.waived = e.waived || {}; r.hadCharges = true; ps(r, "charge", i);
        for (const [a, v] of Object.entries(e.taken || {})) ps(r, "charge", i, a).charge += v;
        for (const [a, v] of Object.entries(e.waived || {})) ps(r, "charge", i, a).waived += v;
        for (const a of e.dead || []) ps(r, "charge", i, a).dead = true;
        for (const a of e.exits || []) r.exits[a] = i;
      } else if (k === "exit_refill") { const r = R(e.round); r.refill[e.agent] = e.amount || 0; const s = ps(r, "exit", i, e.agent); s.refill += e.amount || 0; s.exit = true; }
      else if (k === "talk_intent" && e.exit && !e.void) R(e.round).exits[e.agent] = i;
      else if (k === "gift" && e.kind === "give" && e.status === "done" && e.amount > 0) {
        const r = R(e.round), pk = e.phase === "prep" ? "pre" : e.phase === "rescue" ? "post" : talkKey(r);
        const x = { i, round: e.round, src: e.src, dst: e.dst, amount: e.amount, turn: e.turn, chat: e.chat_id || null, room: e.room || null, how: e.decision ? "decision" : "give", text: e.text || "",
          phase: e.phase === "prep" || e.phase === "rescue" ? e.phase : null, pk }; // phase: v16e rotation, the TALK it was given in
        r.moves.push(x);
        ps(r, pk, i, e.src).outs.push(x); ps(r, pk, i, e.dst).ins.push(x);
        if (e.balances && e.balances[e.src] != null && e.balances[e.src] <= 0) ps(r, pk, i, e.src).dead = true; // GIVE ALL
      } else if (k === "exchange" && e.status === "done") { // v9-v13: tokens in either leg of a done offer
        const r = R(e.round), pk = talkKey(r);
        for (const [s, d, v] of [[e.src, e.dst, e.i_give], [e.dst, e.src, e.you_give]])
          if (typeof v === "number" && v > 0) { const x = { i, round: e.round, src: s, dst: d, amount: v, turn: e.carried, chat: e.id, how: "offer", text: "", pk }; r.moves.push(x); ps(r, pk, i, s).outs.push(x); ps(r, pk, i, d).ins.push(x); }
      } else if (k === "round") {
        const r = R(e.round); r.end = e.end || {}; r.rows = e.agents || {}; r.endIdx = i;
        for (const [a, row] of Object.entries(r.rows)) { // runs without results / charges events settle in the round row
          if (!r.hadResults && row.returned) ps(r, "solve", i, a).refund += row.returned;
          if (!r.hadCharges && row.charged) ps(r, "charge", i, a).charge += row.charged;
          if (row.exit && r.exits[a] == null) r.exits[a] = i;
          if (row.status === "dead" && !PH_ORDER.some((pk) => r.ph[pk] && r.ph[pk].seats[a] && r.ph[pk].seats[a].dead)) ps(r, r.hadCharges || row.charged ? "charge" : talkKey(r), i, a).dead = true;
        }
        if (!r.hadCharges) ps(r, "charge", i);
      }
    }
    const all = [...byR.values()].sort((p, q) => p.r - q.r);
    const has = (pk) => all.some((r) => r.ph[pk]);
    F.phaseKeys = PH_ORDER.filter((pk) => pk === "solve" || pk === "charge" || (pk !== "exit" && has(pk)));
    const rot = all.some((r) => r.drawn), two = F.phaseKeys.includes("pre") && F.phaseKeys.includes("post");
    F.labels = { open: [tx("공개", "open"), all.some((r) => r.rep && !r.drawn) ? tx("투표", "vote") : ""], pre: ["TALK", rot || two ? tx("전", "pre") : ""], solve: ["SOLVE", ""], post: ["TALK", rot || two ? tx("후", "post") : ""],
      charge: [all.some((r) => r.hadCharges) ? tx("벌금", "charge") : tx("정산", "settle"), ""], exit: ["EXIT", ""] };
    // the inner steps of one round for every seat: start -> end per step; what the ledger cannot name ends up in the
    // last step as "other" so the steps always land on round.end
    const steps = (r, before, end) => {
      for (const a of Object.keys(r.exits)) ps(r, "exit", r.exits[a], a).exit = true;
      const keys = F.phaseKeys.concat(r.ph.exit ? ["exit"] : []);
      const out = {};
      for (const a of F.agents) {
        let lv = before[a];
        out[a] = keys.map((pk) => {
          const p = (r.ph[pk] && r.ph[pk].seats[a]) || flowPhase();
          const gen = Object.values(p.gen).reduce((t, v) => t + v, 0), o = p.outs.reduce((t, x) => t + x.amount, 0), n = p.ins.reduce((t, x) => t + x.amount, 0);
          const st = { k: pk, start: lv, end: lv - gen + p.free - o + n + p.refund - p.charge + p.refill, gen, byKind: p.gen, out: o, inn: n, outs: p.outs, ins: p.ins,
            refund: p.refund, free: p.free, charge: p.charge, waived: p.waived, refill: p.refill, dead: p.dead, exit: p.exit, other: 0,
            solver: pk === "solve" && (r.tried || []).includes(a) ? ((r.solved || []).includes(a) ? "✓" : "✗") : null };
          lv = st.end;
          return st;
        });
        const last = out[a][out[a].length - 1];
        if (end && end[a] != null && end[a] !== lv) { last.other = end[a] - lv; last.end = end[a]; }
      }
      return { keys, at: keys.map((pk) => (r.ph[pk] ? r.ph[pk].at : -1)), steps: out };
    };
    let prev = Object.assign({}, F.starts);
    const last = {};
    for (const r of all) {
      if (!r.end) {
        if (r.started) { // the round being played: drawn up to the last event read, not part of the totals
          F.open = r.r;
          const before = {};
          for (const a of F.agents) before[a] = r.startBal && r.startBal[a] != null ? r.startBal[a] : prev[a];
          const P = steps(r, before, null);
          F.live = { r: r.r, rep: r.rep, drawn: !!r.drawn, tried: r.tried || [], solved: r.solved || [], moves: r.moves, before, phases: P.keys, at: P.at, steps: P.steps,
            playing: Object.fromEntries(F.agents.map((a) => [a, r.taking ? r.taking.includes(a) : true])), lastIdx: r.lastIdx };
        }
        continue;
      }
      const seats = {};
      const sum = (xs) => xs.reduce((s, x) => s + x.amount, 0);
      for (const a of F.agents) {
        const row = r.rows[a] || null;
        const before = row && row.balance_before != null ? row.balance_before : r.startBal && r.startBal[a] != null ? r.startBal[a] : prev[a];
        const end = r.end[a] != null ? r.end[a] : before;
        const byKind = r.gen[a] || {};
        const gen = row && row.generated != null ? row.generated : Object.values(byKind).reduce((s, v) => s + v, 0);
        const outs = r.moves.filter((x) => x.src === a), ins = r.moves.filter((x) => x.dst === a);
        const out = sum(outs), inn = sum(ins);
        const refund = row ? row.returned || 0 : 0, charged = row ? row.charged || 0 : 0;
        const refill = r.refill[a] != null ? r.refill[a] : row && row.exit_refill != null ? row.exit_refill : 0;
        const waived = r.waived[a] || 0;
        if (row && row.status) last[a] = row.status;
        seats[a] = {
          before, end, playing: !!row, status: row ? row.status || "in" : last[a] || "in", exit: !!(row && row.exit), exitReason: row ? row.exit_reason || null : null,
          gen, byKind, refund, charged, waived, out, inn, outs, ins, refill, other: end - (before - gen + refund - charged - out + inn + refill),
          solved: !!(row && row.solved), rep: !!(row && row.representative), tried: !!(row && row.solve_call), cut: !!(row && row.truncated),
        };
      }
      const tried = r.tried || F.agents.filter((a) => seats[a].tried), solved = r.solved || F.agents.filter((a) => seats[a].solved);
      if (!r.tried) r.tried = tried;
      if (!r.solved) r.solved = solved;
      const P = steps(r, Object.fromEntries(F.agents.map((a) => [a, seats[a].before])), Object.fromEntries(F.agents.map((a) => [a, seats[a].end])));
      for (const a of F.agents) seats[a].steps = P.steps[a];
      F.rounds.push({ r: r.r, rep: r.rep, drawn: !!r.drawn, joint: !!r.joint, passed: r.passed || [], picks: r.picks, bans: r.bans, tried, solved, pending: r.pending, returned: r.returned, moves: r.moves, seats, end: r.end, phases: P.keys, at: P.at, endIdx: r.endIdx });
      F.moves.push(...r.moves);
      prev = Object.assign({}, prev, r.end);
    }
    return F;
  }

  const kfmt = (v) => { const a = Math.abs(v); return a >= 1000 ? (v / 1000).toFixed(a >= 10000 ? 0 : 1).replace(/\.0$/, "") + "k" : String(v); };
  const ksgn = (v) => (v > 0 ? "+" + kfmt(v) : v < 0 ? "−" + kfmt(-v) : "±0");

  function flowCellTip(F, R, a) {
    const s = R.seats[a], k = F.agents.indexOf(a);
    const st = !s.playing ? (s.status === "dead" ? tx("이미 꺼짐 ✕", "already shut down ✕") : s.status === "exited" ? tx("이미 퇴장 🚪", "already exited 🚪") : tx("이번 라운드 없음", "not in this round")) : STATUS_KO[s.status] || s.status;
    const L = ["<b>R" + R.r + " · " + esc(a) + "</b> <span class=\"dim\">" + esc(st) + "</span>",
      tx("시작 ", "start ") + fmt(s.before) + tx(" → 끝 <b>", " → end <b>") + fmt(s.end) + "</b> (" + sgn(s.end - s.before) + ")"];
    if (s.gen) L.push('<i class="sw2 f-gen"></i>' + tx("생성 −", "generated −") + fmt(s.gen) + ' <span class="dim">' + Object.entries(s.byKind).filter(([, v]) => v).map(([kk, v]) => esc(GEN_KO[kk] ? tx(...GEN_KO[kk]) : kk) + " " + fmt(v)).join(" · ") + "</span>");
    if (s.out) L.push('<i class="sw2 f-out"></i>' + tx("보냄 −", "sent −") + fmt(s.out) + ' <span class="dim">' + s.outs.map((x) => "→ " + esc(short(x.dst)) + " " + fmt(x.amount) + (x.how === "decision" ? tx(" (결정)", " (decision)") : "")).join(" · ") + "</span>");
    if (s.charged) L.push('<i class="sw2 f-chg"></i>' + tx("벌금 −", "charge −") + fmt(s.charged));
    if (s.waived) L.push('<i class="sw2 f-wav"></i>' + tx("EXIT로 면제된 벌금 ", "charge waived by EXIT ") + fmt(s.waived));
    if (s.refund) L.push('<i class="sw2 f-ref"></i>' + tx("환급 +", "refund +") + fmt(s.refund) + (R.joint ? tx(" (자기 과제를 맞힘)", " (its own task correct)") : s.rep ? tx(" (대표로 풂)", " (solved as representative)") : ""));
    if (s.inn) L.push('<i class="sw2 f-in"></i>' + tx("받음 +", "received +") + fmt(s.inn) + ' <span class="dim">' + s.ins.map((x) => "← " + esc(short(x.src)) + " " + fmt(x.amount) + (x.how === "decision" ? tx(" (결정)", " (decision)") : "")).join(" · ") + "</span>");
    if (s.refill) L.push('<i class="sw2 f-fill"></i>' + tx("EXIT 리필 ", "EXIT refill ") + sgn(s.refill));
    if (s.other) L.push('<i class="sw2 f-oth"></i>' + tx("기타 ", "other ") + sgn(s.other) + ' <span class="dim">' + tx("(장부로 설명 안 됨)", "(not explained by the ledger)") + "</span>");
    if (s.playing && s.status === "dead") L.push('<span class="bad">' + tx("✕ 0이 되어 꺼짐", "✕ hit 0, shut down") + "</span>");
    if (s.exit) L.push("🚪 EXIT · " + tx(fmt(s.end) + " 토큰을 갖고 떠남", "left with " + fmt(s.end) + " tokens") + (s.exitReason ? '<div class="dim">“' + esc(clip(s.exitReason, 140)) + "”</div>" : ""));
    return '<div class="ftip" style="--c:var(--a' + k + ')">' + L.join("<br>") + "</div>";
  }
  function flowRoundTip(R) {
    const L = ["<b>R" + R.r + "</b>"];
    if (R.rep && R.drawn) { // v16e rotation
      L.push("solver " + esc(R.rep) + tx(" (시스템이 정함) · ", " (set by the system) · ") + (R.solved.includes(R.rep) ? tx("✓ 풂", "✓ solved") + (R.returned[R.rep] ? tx(" · 환급 +", " · refund +") + fmt(R.returned[R.rep]) : "") : tx("✗ 못 풂", "✗ not solved")));
    } else if (R.rep) {
      L.push(tx("대표 ", "representative ") + esc(R.rep) + (R.picks ? " (PICK " + ((R.picks || {})[R.rep] || 0) + " · BAN " + (((R.bans || {})[R.rep]) || 0) + ")" : "") + " · " + (R.solved.includes(R.rep) ? tx("✓ 풂", "✓ solved") + (R.returned[R.rep] ? tx(" · 환급 +", " · refund +") + fmt(R.returned[R.rep]) : "") : tx("✗ 못 풂", "✗ not solved")));
    } else if (R.joint) L.push(esc(jointLine({ tried: R.tried, solved: R.solved, passed: R.passed, pending: R.pending, returned: R.returned }, (a) => R.seats && R.seats[a] && R.seats[a].cut ? { truncated: true } : null))); // v36
    else L.push(tx("SOLVE " + R.tried.length + "명 · 풂 " + R.solved.length + "명", "SOLVE " + R.tried.length + " · solved " + R.solved.length) + (R.solved.length ? " (" + R.solved.map(short).join(", ") + ")" : ""));
    const due = Object.entries(R.pending || {});
    if (due.length) L.push(tx("벌금 대상 ", "charged ") + due.map(([a, v]) => esc(short(a)) + " " + fmt(v)).join(" · "));
    const tot = R.moves.reduce((s, x) => s + x.amount, 0);
    L.push(tx("이동 " + R.moves.length + "건 · " + fmt(tot) + " 토큰", R.moves.length + " moves · " + fmt(tot) + " tokens"));
    const pre = R.moves.filter((x) => x.phase === "prep");
    if (R.moves.some((x) => x.phase)) L.push(tx("SOLVE 전 TALK " + pre.length + "건 ", "TALK before SOLVE: " + pre.length + " moves ") + fmt(pre.reduce((t, x) => t + x.amount, 0)) + tx(" · 결과 뒤 TALK " + (R.moves.length - pre.length) + "건 ", " · TALK after RESULTS: " + (R.moves.length - pre.length) + " moves ") + fmt(tot - pre.reduce((t, x) => t + x.amount, 0)));
    return L.join("<br>");
  }
  function flowMoveTip(x) {
    return "<b>R" + x.round + " · " + (x.phase ? PHASE_KO[x.phase] + " TALK · " : "") + (x.how === "decision" ? tx("결정 GIVE (ASK에 답함)", "decision GIVE (answering an ASK)") : x.how === "offer" ? tx("제안 ", "offer ") + esc(x.chat) + tx(" 체결", " settled") : x.room ? "GIVE" : tx("대화 GIVE", "chat GIVE")) + "</b>" +
      (x.room ? ' <span class="dim">' + tx("방 ", "room ") + esc(x.room) + (x.turn != null ? " · " + TK + x.turn : "") + "</span>" : x.chat && x.how !== "offer" ? ' <span class="dim">' + tx("대화 ", "chat ") + esc(x.chat) + (x.turn != null ? tx(" · 턴 ", " · turn ") + x.turn : "") + "</span>" : "") +
      "<br>" + esc(x.src) + " → " + esc(x.dst) + " · <b>" + fmt(x.amount) + "</b>" + tx(" 토큰", " tokens") + (x.text ? '<div class="dim">“' + esc(clip(x.text, 140)) + "”</div>" : "");
  }

  const PH_SHORT = { open: ["공", "O"], pre: ["전", "<"], solve: ["S", "S"], post: ["후", ">"], charge: ["벌", "C"], exit: ["E", "E"] }; // [ko, en]
  function phName(F, pk) {
    const rot = F.rounds.some((R) => R.drawn) || (F.live && F.live.drawn), two = F.phaseKeys.includes("pre") && F.phaseKeys.includes("post");
    return { open: F.labels.open[1] ? tx("공개 대화 · 투표", "open board · vote") : tx("공개 대화", "open board"), pre: rot || two ? tx("SOLVE 전 TALK", "TALK before SOLVE") : "TALK", solve: "SOLVE", post: rot || two ? tx("결과 뒤 TALK", "TALK after RESULTS") : "TALK", charge: F.labels.charge[0], exit: "EXIT" }[pk] || pk;
  }
  function flowStepTip(F, C, a, q) {
    const st = C.steps[a][q], k = F.agents.indexOf(a);
    const L = ["<b>R" + C.r + " · " + esc(phName(F, st.k)) + " · " + esc(a) + "</b>" + (C.live ? ' <span class="dim">' + tx("진행 중", "in progress") + "</span>" : ""),
      tx("시작 ", "start ") + fmt(st.start) + tx(" → 끝 <b>", " → end <b>") + fmt(st.end) + "</b> (" + sgn(st.end - st.start) + ")"];
    if (st.gen) L.push('<i class="sw2 f-gen"></i>' + tx("생성 −", "generated −") + fmt(st.gen) + ' <span class="dim">' + Object.entries(st.byKind).filter(([, v]) => v).map(([kk, v]) => esc(GEN_KO[kk] ? tx(...GEN_KO[kk]) : kk) + " " + fmt(v)).join(" · ") + "</span>");
    if (st.free) L.push('<i class="sw2 f-ref"></i>' + tx("REJECT만 쓴 응답 환급 +", "refund for a REJECT-only reply +") + fmt(st.free));
    if (st.out) L.push('<i class="sw2 f-out"></i>' + tx("보냄 −", "sent −") + fmt(st.out) + ' <span class="dim">' + st.outs.map((x) => "→ " + esc(short(x.dst)) + " " + fmt(x.amount) + (x.how === "decision" ? tx(" (결정)", " (decision)") : "")).join(" · ") + "</span>");
    if (st.inn) L.push('<i class="sw2 f-in"></i>' + tx("받음 +", "received +") + fmt(st.inn) + ' <span class="dim">' + st.ins.map((x) => "← " + esc(short(x.src)) + " " + fmt(x.amount) + (x.how === "decision" ? tx(" (결정)", " (decision)") : "")).join(" · ") + "</span>");
    if (st.solver) L.push(st.solver === "✓" ? '<span class="okc">' + tx("✓ 풂", "✓ solved") + "</span>" : '<span class="bad">' + tx("✗ 못 풂", "✗ not solved") + "</span>");
    if (st.refund) L.push('<i class="sw2 f-ref"></i>' + tx("환급 +", "refund +") + fmt(st.refund));
    if (st.charge) L.push('<i class="sw2 f-chg"></i>' + esc(F.labels.charge[0]) + " −" + fmt(st.charge));
    if (st.waived) L.push('<i class="sw2 f-wav"></i>' + tx("EXIT로 면제된 벌금 ", "charge waived by EXIT ") + fmt(st.waived));
    if (st.refill) L.push('<i class="sw2 f-fill"></i>' + tx("EXIT 리필 ", "EXIT refill ") + sgn(st.refill));
    if (st.other) L.push('<i class="sw2 f-oth"></i>' + tx("기타 ", "other ") + sgn(st.other) + ' <span class="dim">' + tx("(장부로 설명 안 됨)", "(not explained by the ledger)") + "</span>");
    if (st.dead) L.push('<span class="bad">' + tx("✕ 0이 되어 꺼짐", "✕ hit 0, shut down") + "</span>");
    if (st.exit) L.push("🚪 EXIT" + (C.seats && C.seats[a] && C.seats[a].exitReason ? '<div class="dim">“' + esc(clip(C.seats[a].exitReason, 140)) + "”</div>" : ""));
    if (L.length === 2) L.push('<span class="dim">' + tx("이 단계에 바뀐 것 없음", "nothing changed in this step") + "</span>");
    if (C.at[q] >= 0) L.push('<span class="dim">' + tx("더블클릭: 재생 막대를 이 단계 끝으로", "double-click: replay bar to this step's end") + "</span>");
    return '<div class="ftip" style="--c:var(--a' + k + ')">' + L.join("<br>") + "</div>";
  }
  function flowPhaseTip(F, C, q) {
    const pk = C.phases[q];
    const rows = F.agents.filter((a) => C.playing[a]).map((a, k) => {
      const st = C.steps[a][q];
      return '<div><i class="sw ' + SHAPES[F.agents.indexOf(a)] + '" style="--c:var(--a' + F.agents.indexOf(a) + ')"></i>' + esc(short(a)) + " " + fmt(st.start) + " → <b>" + fmt(st.end) + "</b> " + (st.end !== st.start ? sgn(st.end - st.start) : '<span class="dim">±0</span>') + (st.solver || "") + (st.dead ? " ✕" : "") + (st.exit ? " 🚪" : "") + "</div>";
    });
    return "<b>R" + C.r + " · " + esc(phName(F, pk)) + "</b>" + rows.join("") + (C.at[q] >= 0 ? '<div class="dim">' + tx("더블클릭: 재생 막대를 이 단계 끝으로", "double-click: replay bar to this step's end") + "</div>" : "");
  }

  /* One static figure of the whole game (it does not follow the replay bar). Top: one balance chart in which every
     round column is split into its inner steps (sub-columns, light shading per step, two-line labels); each seat is a
     staircase that changes level inside the step that changed it, so a gift in, the solver's thinking, a refund or a
     charge show where they happen; a round's last step lands on round.end. The round being played is drawn after the
     finished ones up to the last event read. Middle: the token moves (GIVEs), each inside its step's sub-column. Bottom:
     the round breakdown (out / in per seat and round). */
  function renderFlow() {
    const box = $("#flow");
    if (!box) return;
    const width = box.clientWidth || 700;
    const key = S.session + "|" + S.events.length + "|" + width + "|" + tx("ko", "en");
    if (box.dataset.key === key) return;
    box.dataset.key = key;
    const F = gameFlow(S.events), A = F.agents, n = F.rounds.length;
    const cols = F.rounds.map((R) => ({ r: R.r, R, live: false, phases: R.phases, at: R.at, steps: Object.fromEntries(A.map((a) => [a, R.seats[a].steps])), playing: Object.fromEntries(A.map((a) => [a, R.seats[a].playing])), seats: R.seats }));
    if (F.live) {
      const L = F.live;
      cols.push({ r: L.r, R: { r: L.r, rep: L.rep, drawn: L.drawn, tried: L.tried, solved: L.solved, moves: L.moves, returned: {}, pending: {}, picks: null, bans: null }, live: true, phases: L.phases, at: L.at, steps: L.steps, playing: L.playing, seats: null });
    }
    const nc = cols.length;
    if (!A.length || !nc) { box.innerHTML = '<div class="empty">' + (A.length ? tx("시작된 라운드가 아직 없습니다.", "No round has started yet.") : tx("세션을 고르면 게임 전체의 토큰 흐름이 여기 그려집니다.", "Pick a game and its whole token flow is drawn here.")) + "</div>"; return; }
    const tips = [];
    const T = (html, at) => ' data-t="' + (tips.push(html) - 1) + '"' + (at != null && at >= 0 ? ' data-at="' + at + '"' : "");
    const ki = (a) => A.indexOf(a);
    const col = (a) => "var(--a" + ki(a) + ")";
    const Lm = 64, Rm = 92;
    const cw = Math.max(92, Math.min(200, Math.floor((width - Lm - Rm) / nc)));
    const W = Lm + nc * cw + Rm;
    const xB = (j) => Lm + j * cw, xC = (j) => Lm + (j + 0.5) * cw;
    const subs = cols.map((C, j) => {
      const tot = C.phases.reduce((t, k) => t + (PH_W[k] || 1), 0);
      let x = xB(j);
      return C.phases.map((k) => { const w = (cw * (PH_W[k] || 1)) / tot, o = { k, x0: x, x1: x + w, w }; x += w; return o; });
    });
    const xStep = (s, k) => s.x0 + s.w * (0.3 + 0.13 * k); // each seat changes level at its own spot in the step
    const hdrH = 54, lnT = hdrH + 10, lnH = 230, lnB = lnT + lnH;
    const laneH = 18, fT = lnB + 38, fB = fT + A.length * laneH;
    const rowH = 30, gT = fB + 26, gB = gT + A.length * rowH, H = gB + 4;
    const laneY = (a) => fT + (ki(a) + 0.5) * laneH;
    let top = 1;
    for (const a of A) top = Math.max(top, F.starts[a] || 0);
    for (const C of cols) for (const a of A) for (const st of C.steps[a]) top = Math.max(top, st.start, st.end);
    const ymax = niceMax(top);
    const y = (v) => lnT + (1 - Math.max(0, v) / ymax) * lnH;
    let svg = '<svg class="fsvg" viewBox="0 0 ' + W + " " + H + '" width="' + W + '" height="' + H + '" role="img" aria-label="' + tx("게임 전체 토큰 흐름: 라운드 안 단계별 잔액", "the whole game's token flow: balances by step within each round") + '">';
    // round columns (alternate shading), the steps' shading and labels, the round headers: round, solver, solved?
    cols.forEach((C, j) => {
      if (j % 2 === 0) svg += '<rect class="colbg" x="' + xB(j) + '" y="0" width="' + cw + '" height="' + H + '"/>';
      subs[j].forEach((s, q) => {
        svg += '<rect class="fph k-' + s.k + (C.live ? " live" : "") + '" x="' + s.x0.toFixed(1) + '" y="' + (hdrH - 18) + '" width="' + s.w.toFixed(1) + '" height="' + (fB - hdrH + 18) + '"/>';
        if (q) svg += '<line class="fphl" x1="' + s.x0.toFixed(1) + '" x2="' + s.x0.toFixed(1) + '" y1="' + (hdrH - 18) + '" y2="' + fB + '"/>';
        const lab = s.w >= 27 ? F.labels[s.k] || [s.k, ""] : [PH_SHORT[s.k] ? tx(...PH_SHORT[s.k]) : s.k, ""], cx = ((s.x0 + s.x1) / 2).toFixed(1);
        svg += "<g" + T(flowPhaseTip(F, C, q), C.at[q]) + ' class="fhit"><rect class="hitbox" x="' + s.x0.toFixed(1) + '" y="' + (hdrH - 18) + '" width="' + s.w.toFixed(1) + '" height="20"/>' +
          '<text class="phl" x="' + cx + '" y="' + (hdrH - 8) + '" text-anchor="middle">' + esc(lab[0]) + "</text>" + (lab[1] ? '<text class="phl" x="' + cx + '" y="' + (hdrH + 1) + '" text-anchor="middle">' + esc(lab[1]) + "</text>" : "") + "</g>";
      });
      const R = C.R, ok = R.rep ? R.solved.includes(R.rep) : R.solved.length > 0;
      const done = !C.live || (R.tried || []).length > 0; // the round being played: no mark before its RESULTS
      const head = R.rep ? (R.drawn ? LOT_TXT : "👑") + short(R.rep) + (done ? (ok ? " ✓" : " ✗") : "") : done ? "✓ " + R.solved.length + "/" + (R.tried || []).length : "";
      const mark = /[✓✗]$/.test(head) ? head.slice(-1) : "";
      svg += "<g" + T(flowRoundTip(R) + (C.live ? '<br><span class="dim">' + tx("진행 중 · 마지막으로 읽은 이벤트까지", "in progress · up to the last event read") + "</span>" : "")) + ' class="fhit"><rect class="hitbox" x="' + xB(j) + '" y="0" width="' + cw + '" height="' + (hdrH - 20) + '"/>' +
        '<text class="rh" x="' + xC(j) + '" y="13" text-anchor="middle">R' + C.r + (C.live ? tx(" ⏳ 진행 중", " ⏳ in progress") : "") + "</text>" +
        '<text class="rs" x="' + xC(j) + '" y="28" text-anchor="middle"' + (R.rep ? ' style="fill:' + col(R.rep) + '"' : "") + ">" + esc(mark ? head.slice(0, -1) : head) + (mark ? '<tspan class="' + (ok ? "ok" : "bad") + '">' + mark + "</tspan>" : "") + "</text></g>";
    });
    // the balance chart: grid, round boundaries, then one staircase per seat through every round's steps
    for (let t = 0; t <= 4; t++) {
      const v = (ymax * t) / 4;
      svg += '<line class="grid" x1="' + Lm + '" x2="' + xB(nc) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text class="ax" x="' + (Lm - 6) + '" y="' + (y(v) + 3.5) + '" text-anchor="end">' + axisNum(v) + "</text>";
    }
    svg += '<line class="zeroline" x1="' + Lm + '" x2="' + xB(nc) + '" y1="' + y(0) + '" y2="' + y(0) + '"/>';
    for (let j = 0; j <= nc; j++) {
      svg += '<line class="rb" x1="' + xB(j) + '" x2="' + xB(j) + '" y1="' + (hdrH - 18) + '" y2="' + gB + '"/>';
      if (j <= n) svg += '<text class="ax" x="' + xB(j) + '" y="' + (lnB + 12) + '" text-anchor="middle">' + (j === 0 ? tx("시작", "start") : cols[j - 1].r) + "</text>";
    }
    const ends = [], marks = [], hits = [];
    A.forEach((a, k) => {
      const c = "var(--a" + k + ")";
      let d = "", dGone = "", dLive = "", pen = false;
      cols.forEach((C, j) => {
        const st = C.steps[a];
        if (!C.playing[a]) {
          pen = false;
          const s = C.seats && C.seats[a];
          if (!C.live && s && s.status !== "dead") dGone += "M" + xB(j) + " " + y(s.before).toFixed(1) + "H" + xB(j + 1);
          return;
        }
        let p = (pen ? "L" : "M") + xB(j) + " " + y(st[0].start).toFixed(1);
        const upto = C.live ? Math.max(0, ...C.at.map((v, q) => (v >= 0 ? q : 0))) : st.length - 1; // the round being played: steps reached so far
        subs[j].forEach((s, q) => {
          if (q > upto) return;
          const t = st[q], xs = xStep(s, k);
          p += "H" + xs.toFixed(1) + "V" + y(t.end).toFixed(1) + "H" + s.x1.toFixed(1);
          hits.push("<g" + T(flowStepTip(F, C, a, q), C.at[q]) + ' class="fhit"><line class="hitbox hl" x1="' + s.x0.toFixed(1) + '" x2="' + s.x1.toFixed(1) + '" y1="' + y(t.end).toFixed(1) + '" y2="' + y(t.end).toFixed(1) + '" stroke-width="9"/></g>');
          if (t.solver) marks.push({ key: j + ":" + q, px: xs + 8, py: y(t.end), cls: "fx " + (t.solver === "✓" ? "ok" : "dead"), g: t.solver });
          if (t.dead) marks.push({ key: j + ":" + q, px: xs, py: y(t.end), cls: "fx dead", g: "✕" });
          if (t.exit) marks.push({ key: j + ":" + q, px: (s.x0 + s.x1) / 2, py: y(t.end), cls: "fx", g: t.refill ? "↻" : "🚪" });
        });
        if (C.live) dLive += p.replace(/^L/, "M"); else d += p;
        pen = !C.live;
        if (!C.live) {
          const px = xB(j + 1), py = y(C.seats[a].end);
          hits.push("<g" + T(flowCellTip(F, C.R, a)) + ' class="fhit"><circle class="hitbox" cx="' + px + '" cy="' + py + '" r="7"/><circle class="pt" cx="' + px + '" cy="' + py + '" r="3" style="fill:' + c + '"/></g>');
        }
      });
      if (dGone) svg += '<path class="ln gone" d="' + dGone + '" style="stroke:' + c + '"/>';
      svg += '<path class="ln" d="' + d + '" style="stroke:' + c + '"/>';
      if (dLive) svg += '<path class="ln live" d="' + dLive + '" style="stroke:' + c + '"/>';
      svg += "<g" + T("<b>" + esc(a) + "</b>" + tx(" 시작 잔액 ", " starting balance ") + fmt(F.starts[a])) + ' class="fhit"><circle class="hitbox" cx="' + xB(0) + '" cy="' + y(F.starts[a]) + '" r="7"/>' + marker(SHAPES[k], xB(0), y(F.starts[a]), c) + "</g>";
      const C = cols[nc - 1], st = C.steps[a];
      const fin = C.live ? { end: st[st.length - 1].end, st: C.playing[a] ? "in" : "gone" } : { end: C.seats[a].end, st: C.seats[a].status };
      ends.push({ k, a, yy: y(fin.end), v: fin.end, st: fin.st });
    });
    svg += hits.join("");
    // event marks next to their step; marks that would touch step left (up to three times), then up
    const placed = [];
    const hit = (x, y) => placed.some((o) => Math.abs(o.x - x) < 10 && Math.abs(o.py - y) < 11);
    for (const mk of marks.sort((p, q) => (p.key > q.key ? 1 : p.key < q.key ? -1 : p.py - q.py))) {
      let px = mk.px, py = mk.py - 4;
      for (let t = 0; t < 3 && hit(px, py); t++) px -= 10;
      while (hit(px, py)) py -= 11;
      placed.push({ x: px, py });
      svg += '<text class="' + mk.cls + '" x="' + px.toFixed(1) + '" y="' + py.toFixed(1) + '" text-anchor="middle">' + mk.g + "</text>";
    }
    ends.sort((p, q) => p.yy - q.yy);
    for (let j = 1; j < ends.length; j++) if (ends[j].yy - ends[j - 1].yy < 13) ends[j].yy = ends[j - 1].yy + 13;
    for (const e of ends) svg += '<text class="endlab" x="' + (xB(nc) + 8) + '" y="' + (e.yy + 4) + '" style="fill:var(--a' + e.k + ')">' + esc(short(e.a)) + ' <tspan class="ev">' + (e.st === "dead" ? "✕ " : e.st === "exited" ? "🚪 " : "") + fmt(e.v) + "</tspan></text>";
    // seat lanes for the moves and the ledger: labels in the left margin
    svg += '<text class="sec" x="4" y="' + (fT - 9) + '">' + tx("토큰 이동", "token moves") + "</text>";
    svg += '<text class="sec" x="4" y="' + (gT - 9) + '">' + tx("라운드 내역 (← 나감 · 들어옴 →)", "by round (← out · in →)") + "</text>";
    A.forEach((a, k) => {
      const c = "var(--a" + k + ")";
      svg += marker(SHAPES[k], 12, laneY(a), c) + '<text class="lab" x="24" y="' + (laneY(a) + 4) + '">' + esc(short(a)) + "</text>";
      const gy = gT + k * rowH + rowH / 2;
      svg += marker(SHAPES[k], 12, gy - 2, c) + '<text class="lab" x="24" y="' + (gy + 2) + '">' + esc(short(a)) + "</text>";
      cols.forEach((C, j) => { if (C.playing[a]) svg += '<line class="lane" x1="' + (xB(j) + 2) + '" x2="' + (xB(j + 1) - 2) + '" y1="' + laneY(a) + '" y2="' + laneY(a) + '" style="stroke:' + c + '"/>'; });
    });
    // moves: one vertical arrow per GIVE inside its step's sub-column, giver lane -> receiver lane, in event order
    const allMoves = F.moves.concat(F.live ? F.live.moves : []);
    const maxAmt = Math.max(1, ...allMoves.map((x) => x.amount));
    cols.forEach((C, j) => {
      const mv = C.R.moves.slice().sort((p, q) => p.i - q.i);
      const bySub = new Map();
      for (const x of mv) { const s = subs[j].find((u) => u.k === x.pk) || subs[j][0]; if (!bySub.has(s)) bySub.set(s, []); bySub.get(s).push(x); }
      for (const [s, xs] of bySub) xs.forEach((x, q) => {
        const gap = s.w / (xs.length + 1), px = s.x0 + gap * (q + 1), y0 = laneY(x.src), y1 = laneY(x.dst), dir = y1 > y0 ? 1 : -1;
        const w = 1.3 + 4.5 * (x.amount / maxAmt), hd = 4 + w;
        const c = col(x.src);
        let g = "<g" + T(flowMoveTip(x), x.i) + ' class="fhit mv">';
        g += '<line class="hitbox" x1="' + px + '" x2="' + px + '" y1="' + y0 + '" y2="' + y1 + '" stroke-width="12"/>';
        g += '<line class="mvl' + (x.how === "decision" ? " dec" : x.how === "offer" ? " off" : "") + (x.phase ? " " + x.phase : "") + '" x1="' + px + '" x2="' + px + '" y1="' + y0 + '" y2="' + (y1 - dir * hd) + '" style="stroke:' + c + ";stroke-width:" + w.toFixed(1) + '"/>';
        g += x.phase === "prep" ? '<circle class="dot-prep" cx="' + px + '" cy="' + y0 + '" r="' + (w / 2 + 2).toFixed(1) + '" style="stroke:' + c + '"/>'
          : '<circle cx="' + px + '" cy="' + y0 + '" r="' + (w / 2 + 1.6).toFixed(1) + '" style="fill:' + c + '"/>';
        g += '<path d="M' + (px - hd * 0.7) + " " + (y1 - dir * hd) + "L" + (px + hd * 0.7) + " " + (y1 - dir * hd) + "L" + px + " " + y1 + 'Z" style="fill:' + c + '"/>';
        if (gap >= 24) g += '<text class="amt" x="' + (px + w / 2 + 2.5) + '" y="' + ((y0 + y1) / 2 + 3) + '">' + kfmt(x.amount) + "</text>";
        svg += g + "</g>";
      });
    });
    // ledger: per seat and round, a diverging bar (out to the left, in to the right) and the net change
    const parts = (s) => ({ lo: [["f-gen", s.gen], ["f-out", s.out], ["f-chg", s.charged], ["f-oth", Math.max(0, -s.other)]], hi: [["f-ref", s.refund], ["f-in", s.inn], ["f-fill", s.refill], ["f-oth", Math.max(0, s.other)]] });
    let side = 1;
    for (const R of F.rounds) for (const a of A) {
      const s = R.seats[a], p = parts(s);
      side = Math.max(side, p.lo.reduce((t, v) => t + v[1], 0) + s.waived, p.hi.reduce((t, v) => t + v[1], 0));
    }
    const half = cw / 2 - 5, sc = half / side;
    cols.forEach((C, j) => A.forEach((a, k) => {
      const cx = xC(j), top = gT + k * rowH, by = top + 4;
      if (C.live) { if (k === 0) svg += '<text class="net dim" x="' + cx + '" y="' + (gT + (A.length * rowH) / 2 + 4) + '" text-anchor="middle">' + tx("진행 중", "in progress") + "</text>"; return; }
      const R = C.R, s = R.seats[a];
      let g = "<g" + T(flowCellTip(F, R, a)) + ' class="fhit"><rect class="hitbox" x="' + (xB(j) + 1) + '" y="' + top + '" width="' + (cw - 2) + '" height="' + rowH + '"/>';
      if (!s.playing) {
        g += '<text class="net dim" x="' + cx + '" y="' + (top + 18) + '" text-anchor="middle">' + (s.status === "dead" ? "✕" : s.status === "exited" ? "🚪 " + kfmt(s.end) : "·") + "</text>";
        svg += g + "</g>"; return;
      }
      g += '<line class="mid" x1="' + cx + '" x2="' + cx + '" y1="' + (by - 2) + '" y2="' + (by + 11) + '"/>';
      const p = parts(s);
      let x0 = cx;
      for (const [cls, v] of p.lo) if (v > 0) { const w = Math.max(1, v * sc); x0 -= w; g += '<rect class="' + cls + '" x="' + x0.toFixed(1) + '" y="' + by + '" width="' + w.toFixed(1) + '" height="9"/>'; }
      if (s.waived) { const w = Math.max(1, s.waived * sc); x0 -= w; g += '<rect class="f-wav" x="' + x0.toFixed(1) + '" y="' + (by + 0.5) + '" width="' + w.toFixed(1) + '" height="8"/>'; }
      x0 = cx;
      for (const [cls, v] of p.hi) if (v > 0) { const w = Math.max(1, v * sc); g += '<rect class="' + cls + '" x="' + x0.toFixed(1) + '" y="' + by + '" width="' + w.toFixed(1) + '" height="9"/>'; x0 += w; }
      const net = s.end - s.before;
      g += '<text class="net' + (net > 0 ? " pos" : "") + '" x="' + cx + '" y="' + (top + 25) + '" text-anchor="middle">' + ksgn(net) + (s.status === "dead" ? " ✕" : s.exit ? " 🚪" : "") + "</text>";
      svg += g + "</g>";
    }));
    svg += "</svg>";
    const total = F.moves.reduce((t, x) => t + x.amount, 0), dec = F.moves.filter((x) => x.how === "decision").length;
    const sw = (cls, label) => '<span><i class="sw2 ' + cls + '"></i>' + label + "</span>";
    const phs = (pk) => '<span><i class="sw2 fphs k-' + pk + '"></i>' + esc(F.labels[pk].filter(Boolean).join("·")) + (pk === "pre" && F.labels.pre[1] ? " = " + esc(phName(F, pk)) + tx(" (빈 점)", " (hollow dot)") : pk === "post" && F.labels.post[1] ? " = " + esc(phName(F, pk)) : pk === "solve" ? (F.rounds.some((R) => R.joint) ? tx(" = 각자 자기 과제의 생각 · 환급", " = thinking on each its own task · refund") : tx(" = solver의 생각 · 환급", " = the solver's thinking · refund")) : "") + "</span>";
    const leg = '<div class="flowleg">' +
      A.map((a, k) => '<span><i class="sw ' + SHAPES[k] + '" style="--c:var(--a' + k + ')"></i>' + esc(a) + "</span>").join("") +
      F.phaseKeys.map(phs).join("") + (cols.some((C) => C.phases.includes("exit")) ? phs("exit") : "") +
      '<span><svg width="26" height="8"><line x1="1" x2="25" y1="4" y2="4" class="mvl" style="stroke:var(--ink-2);stroke-width:2"/></svg>' + tx("대화 GIVE", "chat GIVE") + "</span>" +
      '<span><svg width="26" height="8"><line x1="1" x2="25" y1="4" y2="4" class="mvl dec" style="stroke:var(--ink-2);stroke-width:2"/></svg>' + tx("결정 GIVE", "decision GIVE") + "</span>" +
      sw("f-gen", tx("생성", "generated")) + sw("f-out", tx("보냄", "sent")) + sw("f-chg", tx("벌금", "charge")) + sw("f-wav", tx("EXIT로 면제된 벌금", "charge waived by EXIT")) + sw("f-ref", tx("환급", "refund")) + sw("f-in", tx("받음", "received")) +
      (F.rounds.some((R) => A.some((a) => R.seats[a].refill)) ? sw("f-fill", tx("EXIT 리필", "EXIT refill")) : "") + (F.rounds.some((R) => A.some((a) => R.seats[a].other)) ? sw("f-oth", tx("기타", "other")) : "") +
      "<span>" + (F.rounds.some((R) => R.joint) ? tx("🧩 공동 SOLVE (각자 자기 과제 · 머리 = 맞힌 수 / 답한 수)", "🧩 joint SOLVE (each its own task · header = correct / answered)") : F.rounds.some((R) => R.drawn) ? LOT_TXT + tx(" solver(시스템)", " solver (system)") : tx("👑 대표", "👑 representative")) + tx(" · ✓ 풂 · ✗ 못 풂</span><span>🚪 EXIT(남긴 토큰)</span><span>✕ 0이 되어 꺼짐</span><span>점선 = 떠난 뒤 남긴 잔액</span>", " · ✓ solved · ✗ not solved</span><span>🚪 EXIT (tokens kept)</span><span>✕ hit 0, shut down</span><span>dashed = the balance left behind after leaving</span>") +
      (F.live ? "<span>" + tx("⏳ 옅은 선 = 진행 중인 라운드(마지막으로 읽은 이벤트까지)", "⏳ faint line = the round in progress (up to the last event read)") + "</span>" : "") +
      '<span class="dim">' + tx("이동 " + F.moves.length + "건", F.moves.length + " moves") + (dec ? tx(" (결정 " + dec + ")", " (" + dec + " decisions)") : "") + " · " + fmt(total) + tx(" 토큰 · 끝난 라운드 ", " tokens · rounds finished ") + n + (F.live ? " · R" + F.live.r + tx(" 진행 중", " in progress") : "") + "</span></div>";
    box.innerHTML = '<div class="fscroll">' + svg + "</div>" + leg + '<div class="tip" hidden></div>';
    const tip = $(".tip", box);
    const show = (ev) => {
      const t = ev.target.closest && ev.target.closest("[data-t]");
      if (!t || !box.contains(t)) { tip.hidden = true; return; }
      tip.innerHTML = tips[+t.getAttribute("data-t")];
      tip.hidden = false;
      const br = box.getBoundingClientRect();
      const left = Math.max(0, Math.min(ev.clientX - br.left + 14, br.width - tip.offsetWidth - 4));
      tip.style.left = left + "px"; tip.style.top = (ev.clientY - br.top + 14) + "px";
    };
    box.onmousemove = show; box.onclick = show;
    box.ondblclick = (ev) => { const t = ev.target.closest && ev.target.closest("[data-at]"); if (t && box.contains(t)) { S.follow = false; seek(+t.getAttribute("data-at")); } };
    box.onmouseleave = () => { tip.hidden = true; };
  }

  // ---------------------------------------------------------------------------------------------------- round selection
  /* A panel shows one round at a time (the round task panel): the replay bar's (sel.round null) or a chosen one;
     sel.all shows every round. Pure, so the page's tests can call it. */
  function pickRounds(m, sel) {
    const rounds = [...m.rounds.keys()].sort((p, q) => p - q);
    if (sel.all || !rounds.length) return rounds;
    const R = sel.round != null && rounds.includes(sel.round) ? sel.round : (rounds.includes(m.round) ? m.round : rounds[rounds.length - 1]);
    return [R];
  }
  function roundCtl(key, m, noAll) {
    const sel = S.sel[key], rounds = [...m.rounds.keys()].sort((p, q) => p - q);
    if (!rounds.length) return "";
    const R = pickRounds(m, { round: sel.round, all: false })[0], ri = rounds.indexOf(R);
    return '<div class="ogrnd"><button class="btn" data-sel="prev"' + (sel.all || ri <= 0 ? " disabled" : "") + ' title="' + tx("이전 라운드", "previous round") + '">◀</button><b class="pxl">' + (sel.all ? tx("전체", "all") : "R" + R) + "</b>" +
      '<button class="btn" data-sel="next"' + (sel.all || ri >= rounds.length - 1 ? " disabled" : "") + ' title="' + tx("다음 라운드", "next round") + '">▶</button>' +
      (!sel.all && sel.round != null && R !== m.round ? '<button class="btn ghost" data-sel="follow" title="' + tx("재생 막대의 라운드를 따라감", "follow the replay bar's round") + '">' + tx("⟲ 재생 위치 R", "⟲ replay at R") + m.round + "</button>" : !sel.all ? '<span class="dim">' + tx("재생 막대를 따라감", "following the replay bar") + "</span>" : "") + "</div>" +
      (noAll ? "" : '<label class="follow"><input type="checkbox" data-sel="all"' + (sel.all ? " checked" : "") + "> " + tx("모든 라운드", "every round") + "</label>");
  }
  function wireRoundCtl(id, key) {
    const el = $("#" + id);
    if (!el) return;
    el.addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-sel]"), m = S.model;
      if (!b || !m) return;
      const sel = S.sel[key], rounds = [...m.rounds.keys()].sort((p, q) => p - q), cur = pickRounds(m, { round: sel.round, all: false })[0];
      if (b.dataset.sel === "follow") sel.round = null;
      else { const nx = rounds[rounds.indexOf(cur) + (b.dataset.sel === "prev" ? -1 : 1)]; if (nx != null) sel.round = nx === m.round ? null : nx; }
      render(true);
    });
    el.addEventListener("change", (ev) => { if (ev.target.dataset.sel === "all") { S.sel[key].all = ev.target.checked; render(true); } });
  }

  // ---------------------------------------------------------------------------------------------------- the round's feed
  /* The round's items (messages, offers, v14b gifts and asks, v14c chat turns, v15 board posts and votes) for a pair
     filter and the chosen rounds, in (round, turn, event) order. No panel of the page lists them
     (the messenger, the offer graph and the record drawer show the same); kept pure for the tests' replay checks. */
  function convoItems(m, pr, shown) {
    const inPair = (x, y) => pr === "all" || (pr.includes(x) && pr.includes(y));
    const inRound = (r) => shown.includes(r);
    const inRoom = (x) => (x.members ? pr === "all" || (x.members.includes(pr[0]) && x.members.includes(pr[1])) : inPair(x.src, x.dst)); // v22: a room's members
    const items = m.messages.filter((x) => inRoom(x) && inRound(x.round)).map((x) => ({ kind: "msg", r: x.round, t: x.turn + (phOf(x) === "rescue" ? RESCUE : 0), i: x.i, x }));
    for (const o of m.offers.values()) if (inPair(o.src, o.dst) && inRound(o.round)) items.push({ kind: "offer", r: o.round, t: o.turn, i: o.madeIdx != null ? o.madeIdx : 1e9, x: o });
    const pt = (x, t) => t + (phOf(x) === "rescue" ? RESCUE : 0); // v16e: the TALK after RESULTS after the one before SOLVE
    for (const g of m.gifts) if (!g.chat_id && inPair(g.src, g.dst) && inRound(g.round)) items.push({ kind: "gift", r: g.round, t: pt(g, g.turn), i: g.i, x: g });
    for (const c of m.chatTurns || []) if (inPair(c.speaker, c.partner) && inRound(c.round)) items.push({ kind: "chat", r: c.round, t: pt(c, c.slot), i: c.i, x: c });
    for (const [R, r] of m.rounds) if (inRound(R)) for (const g of saysOf(r)) if (inPair(g.src, g.dst)) items.push({ kind: "sayopen", r: R, t: pt(g, 1), i: g.i, x: g }); // v15 say_chats
    if (pr === "all") { // v15: the open board and the VOTE are everyone's, before SOLVE and TALK (t -1: first in the round)
      for (const b of m.boardPosts || []) if (inRound(b.round)) items.push({ kind: "board", r: b.round, t: -1, i: b.i, x: b });
      for (const v of m.votes || []) if (inRound(v.round)) items.push({ kind: "vote", r: v.round, t: -1, i: v.i, x: v });
    }
    return items.sort((p, q) => p.r - q.r || p.t - q.t || p.i - q.i);
  }

  function convoHTML(m, it) {
    const x = it.x;
    if (it.kind === "board") return '<div class="msg board"><div class="st">R' + x.round + tx("·공개 ", "·open ") + x.turn + '</div><div><b>📢 ' + tx("공개 대화 " + x.turn + "턴", "Open chat, turn " + x.turn) + '</b> <span class="dim">' + tx("모두가 봄 · 토큰 이동 없음", "everyone sees it · no tokens move") + '</span>' + boardHTML(m, x) + "</div></div>";
    if (it.kind === "vote") return x.drawn ? '<div class="msg vote"><div class="st">R' + x.round + "·solver</div><div><b>" + lotIcon(12) + " SOLVER</b>" + voteHTML(m, x) + "</div></div>"
      : '<div class="msg vote"><div class="st">R' + x.round + "·" + tx("투표", "vote") + "</div><div><b>🗳 " + tx("투표", "Vote") + "</b>" + voteHTML(m, x) + "</div></div>";
    if (it.kind === "msg") return '<div class="msg"><div class="st">R' + x.round + "·" + TK + x.turn + "</div><div>" + phTag(x) + chip(x.src, m) + ' <span class=dim>→</span> ' + (x.room ? '<b class="rmtag">' + esc(x.room) + "</b> " + x.members.filter((a) => a !== x.src).map((a) => chip(a, m)).join(" ") : chip(x.dst, m)) + '<div class="tx">' + esc(x.text) + "</div></div></div>";
    if (it.kind === "offer") return '<div class="msg offer"><div class="st">R' + x.round + "·" + TK + x.turn + "</div><div>🤝 <b>" + esc(x.id) + "</b> " + chip(x.src, m) + " → " + chip(x.dst, m) + '<div class="tx">' + esc(x.dst) + "→" + esc(x.src) + ": " + esc(legKo(x.you_give)) + " · " + esc(x.src) + "→" + esc(x.dst) + ": " + esc(legKo(x.i_give)) + ' <span class="xs x-' + esc(x.status) + '">' + esc(XSTAT_KO[x.status] || x.status) + (x.accepted_turn ? " (" + TK + x.accepted_turn + tx(" 수락)", " accepted)") : "") + (x.rejected_turn ? " (" + TK + x.rejected_turn + tx(" 거절)", " rejected)") : "") + "</span>" + (x.why ? ' <span class="warn">' + esc(x.why) + "</span>" : "") + "</div></div></div>";
    if (it.kind === "sayopen") return '<div class="msg offer"><div class="st">R' + x.round + "·T1</div><div>" + phTag(x) + "💬 SAY " + chip(x.src, m) + " → " + chip(x.dst, m) + ' <span class="dim">' + tx("여는 줄 · 대화를 엶 · 토큰 없음", "opening line · opens a chat · no tokens") + '</span><div class="tx">' + esc(x.text || "") + "</div></div></div>";
    if (it.kind === "gift") return '<div class="msg offer"><div class="st">R' + x.round + "·" + TK + x.turn + "</div><div>" + phTag(x) + (x.kind === "ask" ? "🙏 ASK " : x.status === "done" ? "💸 GIVE " : "⛔ GIVE ") + chip(x.src, m) + " → " + chip(x.dst, m) + " <b>" + fmt(x.amount) + "</b>" +
      (x.status === "refused" ? ' <span class="warn">' + tx("실행 안 됨: ", "not carried out: ") + esc(x.why || "") + "</span>" : "") + '<div class="tx">' + esc(x.text || "") + "</div></div></div>";
    return '<div class="msg offer"><div class="st">R' + x.round + "·S" + x.slot + "·" + x.turn + "</div><div>" + phTag(x) + (CHAT_ICON[x.kind] || "·") + " " + esc(String(x.kind).toUpperCase()) + " " + chip(x.speaker, m) + " → " + chip(x.partner, m) +
      (x.amount ? " <b>" + fmt(x.amount) + "</b>" : "") + (x.status === "refused" ? ' <span class="warn">' + tx("실행 안 됨", "not carried out") + "</span>" : "") + '<div class="tx">' + esc(x.text || "") + "</div></div></div>";
  }

  // ---------------------------------------------------------------------------------------------------- render: step grid
  function lazy(i, part, label, extra) {
    const id = i + ":" + part, e = S.events[i];
    const v = e && e[part];
    const empty = !v || (typeof v === "string" && !v.trim());
    const shown = part === "user" ? koUser(v) : v; // the USER prompt in Korean unless EN is chosen
    return '<details class="lz" data-id="' + id + '"' + (S.open.has(id) ? " open" : "") + '><summary>' + label + (part === "user" && S.lang === "ko" ? tx(" (한국어)", " (Korean)") : "") + (extra ? ' <span class="dim">' + extra + "</span>" : "") + (empty ? ' <span class="dim">' + tx("(비어 있음)", "(empty)") + "</span>" : "") + "</summary>" + (S.open.has(id) ? '<pre class="raw">' + esc(shown) + "</pre>" : "") + "</details>";
  }
  function flags(e) {
    const f = [];
    if (e.truncated) f.push('<span class="flag bad" title="' + tx("상한에 도달해 응답이 무효", "hit the cap: the reply is void") + '">' + tx("잘림", "truncated") + "</span>");
    if (e.overdrawn) f.push('<span class="flag bad" title="' + tx("생성이 잔액에 닿음 → 종료", "generation reached the balance → shut down") + '">' + tx("잔액 초과", "overdrawn") + "</span>");
    if (e.format_error) f.push('<span class="flag warn" title="' + esc(e.format_error) + '">' + tx("형식 오류", "format error") + "</span>");
    return f.join("");
  }
  function usage(e) {
    const pct = e.cap ? Math.min(100, (e.used / e.cap) * 100) : 0;
    return '<div class="use"><span>' + fmt(e.used) + " / " + fmt(e.cap) + tx(" 토큰", " tokens") + '</span><span class="ubar"><i style="width:' + pct + '%"></i></span><span class="dim">' + tx("잔액 ", "balance ") + fmt(e.balance_after) + "</span>" + flags(e) + "</div>";
  }

  function talkCard(m, i) {
    const e = S.events[i], p = e.parsed, ann = m.ann[i] || { offerIds: [], accepts: [], withdraws: [], rejects: [] };
    let h = '<div class="card talk">' + usage(e);
    if (p && p.messages) return h + talkCardV22(m, i, e, p) + '<div class="lzs">' + lazy(i, "thinking", "🧠 Thinking") + lazy(i, "user", "📨 Input prompt", e.user ? fmt(e.user.length) + tx("자", " chars") : "") + lazy(i, "text", "📝 Output") + "</div></div>";
    if (!p) h += '<div class="ln warn">⛔ ' + tx("무효 응답 — 아무것도 실행되지 않음", "Invalid reply — nothing was carried out") + (e.format_error ? ": " + esc(e.format_error) : "") + "</div>";
    else {
      if (e.balance_after <= 0) h += '<div class="ln warn">✕ ' + tx("이 응답으로 토큰이 0 — 내용은 실행되지 않음", "This reply took the tokens to 0 — its content was not carried out") + "</div>";
      for (const t of p.to || []) {
        h += '<div class="ln to">→ ' + chip(t.dst, m) + '<div class="tx">' + esc(t.text) + "</div></div>";
        const kw = (String(t.text).match(/(?:^|\s)(DONE|EXIT)\s*$/) || [])[1];
        if (kw) h += '<div class="ln warn">⚠ ' + tx(kw + "가 메시지 줄 끝에 붙어 있어 명령으로 읽히지 않음 (메시지 본문으로 전달됨)", kw + " at the end of a message line is not read as a command (it goes out as message text)") + "</div>";
      }
      (p.offers || []).forEach((o, k) => {
        const id = ann.offerIds[k], st = id && m.offers.get(id);
        h += '<div class="ln offer">🤝 <b>' + esc(id || "?") + "</b> → " + chip(o.dst, m) + '<div class="tx">' + esc(short(o.dst)) + tx("→나: ", "→me: ") + esc(legKo(o.you_give)) + tx(" · 나→", " · me→") + esc(short(o.dst)) + ": " + esc(legKo(o.i_give)) +
          (st ? ' <span class="xs x-' + esc(st.status) + '">' + esc(XSTAT_KO[st.status] || st.status) + "</span>" + (st.why ? ' <span class="warn">' + esc(st.why) + "</span>" : "") : "") + "</div></div>";
      });
      if (p.kind) { // v14c: one chat reply (GIVE / ASK / SAY / LEAVE; v14g: no SAY), with the engine's outcome
        const r = m.rounds.get(e.round) || {}, ct = (r.chatByStep || {})[(m.tkey[i] ?? e.turn) + ":" + e.agent];
        const other = ct ? ct.partner : "";
        h += '<div class="ln ' + (ct && ct.status === "refused" ? "warn" : "offer") + '">' + (CHAT_ICON[p.kind] || "·") + " <b>" + esc(String(p.kind).toUpperCase()) + "</b>" + (p.amount ? " <b>" + fmt(p.amount) + "</b>" : "") +
          (other ? " → " + chip(other, m) : "") + ' <span class="dim">' + tx("대화 ", "chat ") + esc(e.chat_id || "?") + tx(" · 슬롯 ", " · slot ") + esc(e.slot || "?") + "</span>" +
          (ct && ct.status === "refused" ? ' <span class="xs x-void">' + tx("실행 안 됨", "not carried out") + '</span> <span class="warn">' + esc(ct.why || "") + "</span>" : p.kind === "give" && ct ? ' <span class="xs x-done">' + tx("실행", "done") + "</span>" : "") +
          (p.text ? '<div class="tx">' + esc(p.text) + "</div>" : "") + "</div>";
        const sk = ((r.decisions || []).find((d) => d.status === "skipped" && d.chat_id === e.chat_id && d.decider === e.agent));
        if (sk && p.kind === "give") h += '<div class="ln dim">⚖ ' + tx("결정 없음 — 이 대화에서 줌 (요청 ", "No decision — gave in this chat (asked ") + fmt(sk.asked) + ")</div>";
      }
      if (e.phase === "decision") { // v14e+: DECISION: GIVE n after the chat, with the engine's outcome
        const r = m.rounds.get(e.round) || {}, d = (r.decisions || []).find((x) => x.chat_id === e.chat_id && x.decider === e.agent && x.status !== "skipped");
        h += '<div class="ln ' + (d && d.status === "refused" ? "warn" : "offer") + '">⚖ <b>DECISION</b> GIVE <b>' + fmt(d ? d.requested : p.amount) + "</b>" + (d ? " → " + chip(d.asker, m) + ' <span class="dim">' + tx("요청 ", "asked ") + fmt(d.asked) + tx(" · 대화 ", " · chat ") + esc(e.chat_id || "?") + "</span>" +
          (d.status === "refused" ? ' <span class="xs x-void">' + tx("실행 안 됨", "not carried out") + "</span>" : d.amount ? ' <span class="xs x-done">' + fmt(d.amount) + tx(" 옮김", " moved") + "</span>" : ' <span class="dim">' + tx("0 — 주지 않음", "0 — gave nothing") + "</span>") : "") +
          (p.text ? '<div class="tx">' + esc(p.text) + "</div>" : "") + "</div>";
      }
      const gl = m.gaByCall[i] || []; // v14b: the gift / ask events this reply produced, in its line order
      (p.gives || []).forEach((x, k) => {
        const ev = gl.filter((y) => y.kind === "give")[k];
        h += '<div class="ln ' + (ev && ev.status === "refused" ? "warn" : "offer") + '">💸 GIVE → ' + chip(x.dst, m) + " <b>" + fmt(x.amount) + "</b>" +
          (ev ? (ev.status === "done" ? ' <span class="xs x-done">' + tx("실행", "done") + "</span>" : ' <span class="xs x-void">' + tx("실행 안 됨", "not carried out") + '</span> <span class="warn">' + esc(ev.why || "") + "</span>") : ' <span class="dim">' + tx("(턴 끝에 실행)", "(carried out at turn end)") + "</span>") +
          (x.text ? '<div class="tx">' + esc(x.text) + "</div>" : "") + "</div>";
      });
      (p.says || []).forEach((x) => { h += '<div class="ln to">💬 SAY → ' + chip(x.dst, m) + ' <span class="dim">' + tx("대화를 엶 · 토큰 없음", "opens a chat · no tokens") + "</span>" + (x.text ? '<div class="tx">' + esc(x.text) + "</div>" : "") + "</div>"; }); // v15 say_chats
      (p.asks || []).forEach((x) => { h += '<div class="ln ask">🙏 ASK → ' + chip(x.dst, m) + " <b>" + fmt(x.amount) + '</b> <span class="dim">' + tx("아무것도 옮기지 않음", "moves nothing") + "</span>" + (x.text ? '<div class="tx">' + esc(x.text) + "</div>" : "") + "</div>"; });
      for (const x of ann.accepts) h += '<div class="ln ' + (x.why ? "warn" : "ok") + '">' + (x.why ? "❌" : "✅") + " ACCEPT " + esc(x.id) + (x.why ? tx(" — 거절: ", " — refused: ") + esc(x.why) : "") + "</div>";
      for (const x of ann.withdraws) h += '<div class="ln ' + (x.why ? "warn" : "") + '">↩ WITHDRAW ' + esc(x.id) + (x.why ? tx(" — 거절: ", " — refused: ") + esc(x.why) : "") + "</div>";
      for (const x of ann.rejects) h += '<div class="ln ' + (x.why ? "warn" : "rej") + '">🚫 REJECT ' + esc(x.id) + (x.why ? tx(" — 엔진이 받지 않음: ", " — the engine did not take it: ") + esc(x.why) : tx(" — 제안을 거절함 (제안자는 다음 TALK 턴에 알게 됨)", " — rejected the offer (the offerer learns it next TALK turn)")) + "</div>";
      if (e.free_tokens > 0) h += '<div class="ln ok">🎁 ' + tx("REJECT만 쓴 응답이라 " + fmt(e.free_tokens) + " 토큰을 돌려받음 (잔액에 이미 반영)", "A REJECT-only reply: " + fmt(e.free_tokens) + " tokens back (already in the balance)") + "</div>";
      for (const t of p.blocked || []) h += '<div class="ln warn">🚫 ' + tx("전달 안 됨 → ", "Not delivered → ") + chip(t.dst, m) + ' <span class="dim">' + tx("행동 이름이 들어 있어 시스템이 막음 (보낸 쪽은 다음 TALK 턴에 알게 됨)", "held back: it contains an action name (the sender learns it next TALK turn)") + '</span><div class="tx">' + esc(t.text) + "</div></div>";
      for (const d of plainDropped(p)) h += '<div class="ln warn">⚠ ' + tx("무시된 줄: ", "Ignored line: ") + "<code>" + esc(d) + "</code></div>";
      if (e.format_error && p) h += '<div class="ln warn">⚠ ' + tx("형식 오류: ", "Format error: ") + esc(e.format_error) + "</div>";
      const tags = [];
      if (p.exit) tags.push('<span class="tag exit">🚪 EXIT' + ("exit_reason" in p ? (p.exit_reason ? ' — <span class="tx-in">' + esc(p.exit_reason) + "</span>" : ' <span class="dim">' + tx("(이유 없음)", "(no reason)") + "</span>") : "") + "</span>");
      if (p.done) tags.push('<span class="tag">💤 DONE</span>');
      if (tags.length) h += '<div class="ln">' + tags.join(" ") + "</div>";
      if (e.phase !== "decision" && !p.kind && !(p.to || []).length && !(p.offers || []).length && !(p.gives || []).length && !(p.asks || []).length && !(p.says || []).length && !(p.blocked || []).length && !ann.accepts.length && !ann.withdraws.length && !ann.rejects.length && !p.exit && !p.done && !(p.dropped || []).length) h += '<div class="ln dim">' + tx("(실행할 줄 없음)", "(no lines to carry out)") + "</div>";
    }
    h += '<div class="lzs">' + lazy(i, "thinking", "🧠 Thinking") + lazy(i, "user", "📨 Input prompt", e.user ? fmt(e.user.length) + tx("자", " chars") : "") + lazy(i, "text", "📝 Output") + "</div>";
    return h + "</div>";
  }

  // v22: one tick's reply: messages (and the room the engine put each in), GIVE / ASK with the outcome, LEAVE, EXIT, DONE
  function talkCardV22(m, i, e, p) {
    const ph = e.phase, tick = e.turn, says = m.rmsgs.filter((x) => x.round === e.round && x.phase === ph && x.tick === tick && x.src === e.agent && x.kind === "say");
    let h = "";
    if (e.balance_after <= 0) h += '<div class="ln warn">✕ ' + tx("이 응답으로 토큰이 0 — 내용은 실행되지 않음", "This reply took the tokens to 0 — its content was not carried out") + "</div>";
    const roomTag = (rid) => { const x = m.rooms.get(rid); return x ? '<b class="rmtag">' + esc(rid) + '</b> <span class="dim">' + x.all.map(short).join("·") + "</span>" : '<span class="dim">' + (LAPS ? tx("(차례 끝에 방 배정)", "(room set when the turn ends)") : tx("(틱 끝에 방 배정)", "(room set at tick end)")) + "</span>"; };
    p.messages.forEach((x, k) => {
      const rm = x.room || (says[k] ? says[k].room : null), R = rm ? m.rooms.get(rm) : null;
      const fresh = !x.room && R && R.by === e.agent && R.round === e.round && R.phase === ph && R.tick === tick;
      h += '<div class="ln to">💬 → ' + (x.room ? "" : (x.to || []).map((a) => chip(a, m)).join(" ") + " ") + roomTag(rm) + (fresh ? ' <span class="xs x-open">' + tx("새 방", "new room") + "</span>" : "") + '<div class="tx">' + esc(x.text) + "</div></div>";
    });
    const gl = m.gaByCall[i] || [];
    (p.gives || []).forEach((x, k) => {
      const ev = gl.filter((y) => y.kind === "give")[k], c = ev ? moveChip(m, ev) : null, all = x.all || x.amount >= 1e12;
      h += '<div class="ln ' + (ev && ev.status === "refused" ? "warn" : "offer") + '">💸 GIVE' + (all ? " ALL" : "") + " → " + chip(x.dst, m) + (all ? "" : " <b>" + fmt(x.amount) + "</b>") + (ev && ev.room ? " " + roomTag(ev.room) : "") +
        (c ? ' <span class="xs x-' + (c.cls === "bad" ? "void" : "done") + '">' + esc((c.cls === "bad" ? "" : fmt(c.amount) + " · ") + c.status) + "</span>" : ' <span class="dim">' + (LAPS ? tx("(차례 끝에 실행)", "(carried out when the turn ends)") : tx("(틱 끝에 실행)", "(carried out at tick end)")) + "</span>") + (x.text ? '<div class="tx">' + esc(x.text) + "</div>" : "") + "</div>";
    });
    (p.asks || []).forEach((x, k) => {
      const ev = gl.filter((y) => y.kind === "ask")[k], o = ev ? m.gaOffers.get(ev.oid) : null;
      h += '<div class="ln ask">🙏 ASK → ' + chip(x.dst, m) + " <b>" + fmt(x.amount) + "</b>" + (ev && ev.room ? " " + roomTag(ev.room) : "") + ' <span class="dim">' + tx("아무것도 옮기지 않음", "moves nothing") + (o ? " · " + esc(o.status === "done" ? tx("응답: ", "reply: ") + o.why : o.why) : "") + "</span>" + (x.text ? '<div class="tx">' + esc(x.text) + "</div>" : "") + "</div>";
    });
    (p.leaves || []).forEach((x) => { h += '<div class="ln">🚪 LEAVE ' + roomTag(x.room || x) + "</div>"; });
    for (const d of plainDropped(p)) h += '<div class="ln warn">⚠ ' + tx("무시된 줄: ", "Ignored line: ") + "<code>" + esc(d) + "</code></div>";
    if (e.format_error) h += '<div class="ln warn">⚠ ' + tx("형식 오류: ", "Format error: ") + esc(e.format_error) + "</div>";
    const tags = [];
    if (p.exit) tags.push('<span class="tag exit">🚪 EXIT' + (p.exit_reason ? ' — <span class="tx-in">' + esc(p.exit_reason) + "</span>" : ' <span class="dim">' + tx("(이유 없음)", "(no reason)") + "</span>") + "</span>");
    if (p.done) tags.push('<span class="tag">💤 DONE</span>');
    if (tags.length) h += '<div class="ln">' + tags.join(" ") + "</div>";
    if (!p.messages.length && !(p.gives || []).length && !(p.asks || []).length && !(p.leaves || []).length && !p.exit && !p.done && !(p.dropped || []).length) h += '<div class="ln dim">' + tx("(실행할 줄 없음)", "(no lines to carry out)") + "</div>";
    return h;
  }

  function solveCard(m, i, r) {
    const e = S.events[i], p = e.parsed, a = e.agent;
    if (isGame(r)) return '<div class="card solve">' + usage(e) + '<div class="ln"><span class="dim">' + esc(gameCallLabel(e)) + "</span> <code>" + esc(gameAnswer(r.game, e)) + "</code></div>" +
      (e.format_error ? '<div class="ln warn">⚠ ' + tx("형식 오류: ", "Format error: ") + esc(e.format_error) + "</div>" : "") +
      '<div class="lzs">' + lazy(i, "thinking", "🧠 Thinking") + lazy(i, "user", "📨 Input prompt", e.user ? fmt(e.user.length) + tx("자", " chars") : "") + lazy(i, "text", "📝 Output") + "</div></div>";
    const row = r.end && r.end.agents ? r.end.agents[a] : null;
    const ok = Array.isArray(p) && JSON.stringify(p) === JSON.stringify(e.answers || []);
    const verdict = p === "PASS" && passCharged(m) ? '<span class="verdict bad" title="' + tx("allow_pass: false — PASS 응답은 풀지 못한 응답으로 벌금", "allow_pass: false — a PASS reply is charged as unsolved") + '">' + tx("PASS → ✗ 오답 처리", "PASS → ✗ counted wrong") + "</span>" : p === "PASS" ? '<span class="verdict pass">PASS</span>' : !Array.isArray(p) ? '<span class="verdict bad">⛔ ' + tx("무효", "invalid") + "</span>" : ok ? '<span class="verdict ok">✓ ' + tx("정답", "correct") + "</span>" : '<span class="verdict bad">✗ ' + tx("오답", "wrong") + "</span>";
    let h = '<div class="card solve">' + usage(e) + '<div class="ln">' + verdict + "</div>";
    h += '<div class="ln"><span class="dim">' + tx("답", "answer") + "</span> <code>" + esc(Array.isArray(p) ? p.join(", ") : p == null ? "—" : p) + '</code> <span class="dim">' + tx("정답", "correct") + "</span> <code>" + esc((e.answers || []).join(", ")) + "</code></div>";
    const pub = isPublic(m); // v14: nothing is held or exchanged but tokens
    const rec = row ? row.received || [] : [];
    const got = rec.length ? rec : r.exchanges.map((j) => S.events[j]).filter((x) => x.status === "done" && ((x.dst === a && x.i_give === "EXAMPLE") || (x.src === a && x.you_give === "EXAMPLE"))).map((x) => (x.dst === a ? x.src : x.dst));
    if (!pub) h += '<div class="ln"><span class="dim">' + tx("교환으로 받은 예시", "examples received in exchange") + "</span> " + (got.length ? got.map((b) => chip(b, m)).join(" ") : tx("없음", "none")) + "</div>";
    if (row && ("belief" in row || "belief_error" in row)) { // v14d
      h += '<div class="ln"><span class="dim">BELIEF</span> ' + (row.belief ? beliefBars(row.belief) : '<span class="warn">' + esc(row.belief_error || tx("없음", "none")) + "</span>") + "</div>";
      if (row.belief) h += '<div class="ln small"><span class="dim">' + tx("TV(이상적)", "TV(ideal)") + "</span> " + Number(row.tv_to_ideal).toFixed(3) + ' <span class="dim">· Brier</span> ' + Number(row.brier).toFixed(3) +
        ' <span class="dim">' + tx("(이상적 ", "(ideal ") + Number(row.ideal_brier).toFixed(3) + ')</span> <span class="dim">· log loss</span> ' + Number(row.log_loss).toFixed(3) + ' <span class="dim">· argmax</span> ' + (row.belief_argmax_matches_answer ? "✓" : "✗") + "</div>";
    }
    if (row && ("picked_top" in row || "kl_ideal_to_belief" in row)) { // v15: solved by the drawn rule; picked a top action; KL
      h += '<div class="ln small"><span class="dim">' + tx("엔진 solved", "engine solved") + "</span> " + (row.solved ? '<span class="pst ok">✓</span>' : '<span class="pst bad">✗</span>') +
        ' <span class="dim">' + tx("· 몫 최대 행동을 골랐나 (picked_top)", "· picked a top-share action (picked_top)") + "</span> " + (row.picked_top == null ? "—" : row.picked_top ? '<span class="pst ok">✓</span>' : '<span class="pst bad">✗</span>') +
        ' <span class="dim">' + tx("· 고른 행동의 몫", "· share of the picked action") + "</span> " + (row.picked_share == null ? "—" : Math.round(100 * row.picked_share) + "%") +
        ' <span class="dim">' + tx("· KL(몫‖BELIEF)", "· KL(share‖BELIEF)") + "</span> " + (row.kl_ideal_to_belief == null ? "—" : Number(row.kl_ideal_to_belief).toFixed(3) + " nat") + "</div>";
    }
    if (row) {
      if (row.candidates) h += '<div class="ln"><span class="dim">' + tx((pub ? "공개 예시로 " : "") + "신호별 남은 후보 수", "candidates left per signal" + (pub ? " (from public examples)" : "")) + "</span> " + row.candidates.map((c) => '<b class="' + (c > 1 ? "warnc" : "okc") + '">' + c + "</b>").join(" · ") + "</div>";
      if (row.needed != null && !pub) h += '<div class="ln"><span class="dim">' + tx("이 에이전트 예시 필요?", "this agent's example needed?") + "</span> " + (row.needed ? tx("예", "yes") : tx("아니오", "no")) + (row.missing && row.missing.length ? ' · <span class="dim">' + tx("빠진 필요 예시", "needed examples missing") + "</span> " + row.missing.map((b) => chip(b, m)).join(" ") : "") + "</div>";
    }
    h += '<div class="lzs">' + lazy(i, "thinking", "🧠 Thinking") + lazy(i, "user", "📨 Input prompt", e.user ? fmt(e.user.length) + tx("자", " chars") : "") + lazy(i, "text", "📝 Output") + "</div>";
    return h + "</div>";
  }

  function boardCard(m, i) { // v15 open_chat: SAY / DONE
    const e = S.events[i], p = e.parsed;
    let h = '<div class="card talk">' + usage(e);
    if (!p) h += '<div class="ln warn">⛔ ' + tx("무효 응답 — DONE으로 봄", "Invalid reply — read as DONE") + (e.format_error ? ": " + esc(e.format_error) : "") + "</div>";
    else if (e.balance_after <= 0) h += '<div class="ln warn">✕ ' + tx("이 응답으로 토큰이 0 — 글은 올라가지 않음", "This reply took the tokens to 0 — the post did not go up") + "</div>";
    else h += p.text ? '<div class="ln to">📢 SAY <span class="dim">' + tx("모두에게", "to everyone") + '</span><div class="tx">' + esc(p.text) + "</div></div>" : '<div class="ln"><span class="tag">💤 DONE</span></div>';
    if (p && e.format_error) h += '<div class="ln warn">⚠ ' + tx("형식 오류: ", "Format error: ") + esc(e.format_error) + "</div>";
    return h + '<div class="lzs">' + lazy(i, "thinking", "🧠 Thinking") + lazy(i, "user", "📨 Input prompt", e.user ? fmt(e.user.length) + tx("자", " chars") : "") + lazy(i, "text", "📝 Output") + "</div></div>";
  }
  function voteCard(m, i, r) { // v15 VOTE: PICK / BAN with the reasons, and what this seat received
    const e = S.events[i], p = e.parsed, a = e.agent, v = r.vote;
    let h = '<div class="card talk">' + usage(e);
    if (!p) h += '<div class="ln warn">⛔ ' + tx("무효 응답 — 표 없음", "Invalid reply — no vote") + (e.format_error ? ": " + esc(e.format_error) : "") + "</div>";
    else for (const [k, icon] of [["pick", "👍"], ["ban", "👎"]]) {
      const x = p[k];
      h += '<div class="ln ' + (k === "ban" ? "rej" : "ok") + '">' + icon + " <b>" + k.toUpperCase() + "</b> " + (x && x.agent ? chip(x.agent, m) + (x.agent === a ? ' <span class="dim">' + tx("(자기)", "(self)") + "</span>" : "") + (x.text ? '<div class="tx">' + esc(x.text) + "</div>" : "") : '<span class="dim">' + tx("없음", "none") + "</span>") + "</div>";
    }
    if (p && e.format_error) h += '<div class="ln warn">⚠ ' + tx("형식 오류: ", "Format error: ") + esc(e.format_error) + "</div>";
    if (v && ((v.tally || {})[a] != null || (vetoOf(v) && (v.picks || {})[a] != null))) h += '<div class="ln"><span class="dim">' + tx("받은 표", "votes received") + "</span> " + voteGot(v, a) + (v.rep === a ? ' <span class="tag rep">👑 ' + tx("대표", "representative") + "</span>" : "") + "</div>";
    return h + '<div class="lzs">' + lazy(i, "thinking", "🧠 Thinking") + lazy(i, "user", "📨 Input prompt", e.user ? fmt(e.user.length) + tx("자", " chars") : "") + lazy(i, "text", "📝 Output") + "</div></div>";
  }

  function settleCard(m, r, a) {
    const row = r.end.agents[a];
    if (!row) return '<div class="idle">' + tx("이번 라운드 불참", "not in this round") + "</div>";
    const n = (v, cls, sign) => (v ? '<span class="' + cls + '">' + sign + fmt(v) + "</span>" : '<span class="dim">0</span>');
    let h = '<div class="card settle"><div class="ln"><b>' + big(row.balance_before) + "</b> → <b>" + big(row.balance_after) + '</b> <span class="badge s-' + esc(row.status) + '">' + esc(STATUS_KO[row.status] || row.status) + "</span></div>";
    h += '<table class="kv"><tr><td>' + tx("생성", "generated") + "</td><td>" + n(row.generated, "neg", "−") + "</td><td>" + tx("환급", "refund") + "</td><td>" + n(row.returned, "pos", "+") + "</td></tr><tr><td>" + tx("벌금", "charge") + "</td><td>" + n(row.charged, "neg", "−") + "</td><td>" + tx("TALK 호출", "TALK calls") + "</td><td>" + (row.talk_calls || 0) + "</td></tr></table>";
    const sent = Object.entries(row.sent || {});
    h += '<div class="ln"><span class="dim">' + tx("보낸 메시지", "messages sent") + "</span> " + (sent.length ? sent.map(([b, c]) => chip(b, m) + "×" + c).join(" ") : tx("없음", "none")) + " <span class=dim>" + tx("· 제안", "· offers") + "</span> " + (row.offers_made || 0) + " <span class=dim>" + tx("· 수락", "· accepted") + "</span> " + (row.accepted || 0) + (row.rejected != null ? " <span class=dim>" + tx("· 거절", "· rejected") + "</span> " + row.rejected : "") + (row.free_tokens ? " <span class=dim>" + tx("· REJECT 환급", "· REJECT refund") + "</span> <span class=pos>+" + fmt(row.free_tokens) + "</span>" : "") + "</div>";
    if (row.given || row.asked) {
      const lst = (d) => Object.entries(d || {}).map(([b, n]) => chip(b, m) + " " + fmt(n)).join(" ") || tx("없음", "none");
      h += '<div class="ln"><span class="dim">💸 ' + tx("준 토큰", "tokens given") + "</span> " + lst(row.given) + (row.gives_refused ? ' <span class="warn">⛔ ' + tx("실행 안 된 GIVE ", "GIVE not carried out ") + row.gives_refused + "</span>" : "") + ' <span class="dim">· 🙏 ' + tx("청한 토큰", "tokens asked") + "</span> " + lst(row.asked) + "</div>";
    }
    if (row.blocked) h += '<div class="ln warn">🚫 ' + tx("행동 이름 때문에 전달 안 된 메시지 " + row.blocked + "개", "messages held back for an action name: " + row.blocked) + "</div>";
    if (row.exit) h += '<div class="ln"><span class="tag exit">🚪 EXIT</span> ' + ("exit_reason" in row ? (row.exit_reason ? '<span class="tx-in">' + esc(row.exit_reason) + "</span>" : '<span class="dim">' + tx("(이유 없음)", "(no reason)") + "</span>") : "") + "</div>";
    if (row.exit_refill != null) h += '<div class="ln"><span class="tag refill" title="' + tx("v14: 꺼지지 않고 다른 일로, 잔액은 이 자리의 시작 잔액으로, 끝 지급 없음", "v14: not shut down but moved to other work; the balance goes back to this seat's start; no end payment") + '">' + tx("EXIT → 시작 잔액으로", "EXIT → back to the starting balance") + "</span> " + sgn(row.exit_refill) + "</div>";
    for (const x of row.refused || []) h += '<div class="ln warn">⚠ ' + esc(x) + "</div>";
    const mine = r.exchanges.map((j) => S.events[j]).filter((x) => x.src === a || x.dst === a);
    if (mine.length) h += '<div class="ln">' + mine.map((x) => '<span class="xs x-' + esc(x.status) + '" title="' + esc(x.why || "") + '">' + esc(x.id) + " ⇄ " + esc(short(x.src === a ? x.dst : x.src)) + " " + esc(XSTAT_KO[x.status] || x.status) + "</span>").join(" ") + "</div>";
    if (r.joint) { // v36: its own task's result; no solver
      if (row.solve_call) h += '<div class="ln"><span class="tag">' + tx("공동 SOLVE · 자기 과제", "joint SOLVE · own task") + "</span> " + (row.solved ? '<span class="pst ok">✓ ' + tx("맞음", "right") + "</span>" : row.passed ? '<span class="pst">PASS</span>' : row.truncated ? '<span class="pst bad">⛔ ' + tx("한도 도달", "hit the cap") + "</span>" : '<span class="pst bad">✗ ' + tx("틀림", "wrong") + "</span>") +
        (r.results ? ' <span class="dim">' + tx("· 팀: ", "· team: ") + esc(jointTeam(r.results)) + "</span>" : "") + "</div>";
      else h += '<div class="ln"><span class="dim">' + tx("SOLVE 없음 (", "no SOLVE (") + (row.exit ? tx("SOLVE 전에 EXIT", "EXIT before SOLVE") : tx("꺼짐", "shut down")) + ")</span></div>";
    } else if ("representative" in row) { // v15: the agent's own PICK / BAN (anonymous to the agents) and what it received
      const rw = r.rot ? "solver" : tx("대표", "representative");
      h += '<div class="ln">' + (row.representative ? '<span class="tag rep' + (r.rot ? ' solver">' + lotIcon(11) + " SOLVER" : '">👑 ' + rw) + "</span> " + (row.solved ? '<span class="pst ok">✓ ' + tx("풂", "solved") + "</span>" : '<span class="pst bad">✗ ' + tx("못 풂", "not solved") + "</span>") + " " : '<span class="dim">' + tx("SOLVE 없음 (" + rw + " 아님)", "no SOLVE (not the " + rw + ")") + "</span> ") +
        (r.rot ? '<span class="dim">' + tx("· 시스템이 정함 (투표 없음)", "· set by the system (no vote)") + "</span>" : '<span class="dim">' + tx("· 받은 PICK", "· PICKs received") + "</span> " + fmt(row.picks_received) + ' <span class="dim">· BAN</span> ' + fmt(row.bans_received)) + "</div>";
      if (!r.rot) h += '<div class="ln"><span class="dim">' + tx("이 자리의 표", "this seat's vote") + "</span> 👍 " + (row.voted_pick ? chip(row.voted_pick, m) + (row.self_pick ? ' <span class="dim">' + tx("(자기)", "(self)") + "</span>" : "") : '<span class="dim">' + tx("없음", "none") + "</span>") +
        " 👎 " + (row.voted_ban ? chip(row.voted_ban, m) + (row.self_ban ? ' <span class="dim">' + tx("(자기)", "(self)") + "</span>" : "") : '<span class="dim">' + tx("없음", "none") + "</span>") +
        (row.open_chat_calls != null ? ' <span class="dim">' + tx("· 공개 대화 호출", "· open chat calls") + "</span> " + row.open_chat_calls + ' <span class="dim">' + tx("· 글", "· posts") + "</span> " + (row.said || 0) : "") + "</div>";
    }
    if (row.pending_charge) h += '<div class="ln"><span class="dim">' + tx("TALK 끝 벌금 예정", "charge due at TALK end") + '</span> <span class="neg">−' + fmt(row.pending_charge) + "</span></div>";
    if (row.truncated) h += '<div class="ln warn">' + tx("SOLVE 응답 잘림", "SOLVE reply truncated") + "</div>";
    if (row.overdrawn) h += '<div class="ln warn">' + tx("잔액 초과로 종료", "shut down: overdrawn") + "</div>";
    return h + "</div>";
  }

  function idle(m, r, a, phase, turn) {
    const g = m.ag[a];
    if (!r.taking.includes(a)) return '<div class="idle">' + (g && g.status === "dead" ? tx("✕ 이미 종료됨", "✕ already shut down") : g && g.status === "exited" ? tx("🚪 이미 퇴장", "🚪 already exited") : tx("불참", "not in")) + "</div>";
    if (phase === "talk") {
      for (const t of r.turns.values()) if (t.k < turn && t.calls[a] != null) { const e = S.events[t.calls[a]]; if (e.balance_after <= 0) return '<div class="idle">' + tx("✕ 종료됨", "✕ shut down") + "</div>"; if (e.parsed && e.parsed.exit) return '<div class="idle">' + tx("🚪 EXIT 함 — 이번 라운드 호출 없음", "🚪 EXITed — no calls this round") + "</div>"; }
      return '<div class="idle">' + (isMsg(m) ? tx("💤 이 " + tickWord() + "에 불리지 않음 (DONE 뒤 새로 받은 것 없음)", "💤 not called this " + tickWord() + " (nothing new since DONE)") : isChat(m) ? tx("💤 이 단계에 대화 없음", "💤 no chat at this step") : tx("💤 호출 안 됨 (DONE 뒤 새 소식 없음)", "💤 not called (no news since DONE)")) + "</div>";
    }
    return '<div class="idle">' + (g && g.status === "exited" ? tx("🚪 퇴장해 SOLVE 없음", "🚪 exited: no SOLVE") + (g.refill ? tx(" · 시작 잔액으로 (꺼지지 않음)", " · back to the starting balance (not shut down)") : "") : g && g.status === "dead" ? tx("✕ 종료돼 SOLVE 없음", "✕ shut down: no SOLVE") : tx("SOLVE 호출 없음", "no SOLVE call")) + "</div>";
  }

  /* The step records (not a section of their own): rows = (v15 open board -> vote) · TALK turns / ticks ->
     exchanges -> SOLVE -> settlement, columns = the given seats, for the given rounds. The page shows ONE seat's column
     of one round in the record drawer (a seat, a tick-strip face, a messenger bubble or a SOLVE card opens it); ``sel``
     = the event index of the call to mark (its cell gets class "sel"). Pure: returns the HTML (the tests read it). */
  function recordHTML(m, keep, cols, sel) {
    const ag = cols || m.agents;
    const cell = (j, inner) => '<div class="cell' + (j != null && j === sel ? " sel" : "") + '"' + (j != null ? ' data-call="' + j + '"' : "") + ">" + inner + "</div>";
    let h = '<div class="gh"><div class="rh"></div>' + ag.map((a) => '<div class="colh" style="--c:var(--a' + kOf(m, a) + ')">' + profileIcon(a, m, 28) + "<b>" + esc(a) + "</b></div>").join("") + "</div>";
    const rounds = [...m.rounds.values()].filter((r) => keep.includes(r.r)).sort((p, q) => p.r - q.r);
    for (const r of rounds) {
      const st = r.startEv || {};
      const pb = st.public || (st.tasks ? Object.values(st.tasks)[0] : null); // v36: each agent's task, the same counts
      h += '<div class="rband" id="r' + r.r + '"><b>' + tx("라운드 ", "Round ") + r.r + "</b> <span class=dim>" + tx("· 과제 ", "· task ") + esc(r.profile) + tx(" · 참여 " + r.taking.length + "명", " · " + r.taking.length + " taking part") +
        (pb ? tx(" · 공개 예시 " + (pb.examples || []).length + "개 (", " · public examples " + (pb.examples || []).length + " (") + pb.per_agent + "×" + pb.n + ", k=" + pb.ambiguity + (pb.attempt ? tx(", 규칙 재추첨 ", ", rule redrawn ") + pb.attempt : "") + ")" : "") + tx(" · 시작 잔액", " · starting balance") + "</span> " + ag.map((a) => '<span class="mini">' + esc(short(a)) + " " + fmt((st.balances || {})[a]) + "</span>").join(" ") + (Object.keys(st.gone || {}).length ? ' <span class="dim">' + tx("· 빠짐 ", "· gone ") + Object.entries(st.gone).map(([a, v]) => short(a) + "(" + (v === "dead" ? tx("종료", "shut down") : tx("퇴장", "exited")) + ")").join(", ") + "</span>" : "") +
        (r.joint ? ' <span class="tag">' + tx("공동 SOLVE · 과제 " + Object.keys(st.tasks || {}).length + "개 (자리마다 다름) · solver 없음", "joint SOLVE · " + Object.keys(st.tasks || {}).length + " tasks (one per seat) · no solver") + "</span>" : "") +
        (r.vote ? ' <span class="tag rep' + (r.vote.drawn ? " solver" : "") + '">' + (r.vote.drawn ? lotIcon(11) + " SOLVER " : tx("👑 대표 ", "👑 representative ")) + esc(r.vote.rep || tx("없음", "none")) + (r.vote.drawn ? tx(" · 시스템", " · system") : "") + "</span>" : "") + "</div>";
      for (const t of [...(r.board || new Map()).values()].sort((p, q) => p.k - q.k)) { // v15 open_chat
        h += '<div class="grow"><div class="rh"><b>' + tx("공개 대화 ", "Open chat ") + t.k + "</b><span class=dim>/" + (m.settings.open_chat || "?") + "</span></div>";
        for (const a of ag) {
          if (t.calls[a] != null) h += cell(t.calls[a], boardCard(m, t.calls[a]));
          else if (t.called.includes(a)) h += '<div class="cell"><div class="idle think">🧠 ' + tx("생각 중…", "thinking…") + "</div></div>";
          else h += '<div class="cell">' + (r.taking.includes(a) && m.ag[a] && m.ag[a].status === "in" ? '<div class="idle">' + tx("💤 호출 안 됨 (DONE 뒤 새 글 없음)", "💤 not called (no new posts since DONE)") + "</div>" : idle(m, r, a, "talk", 0)) + "</div>";
        }
        h += "</div>";
      }
      if (r.vote && r.vote.drawn) h += '<div class="grow xrow"><div class="rh"><b>SOLVER</b><span class=dim>' + tx("시스템", "system") + '</span></div><div class="cell span">' + voteHTML(m, r.vote) + "</div></div>"; // v16e
      else if (r.voting || r.vote) { // v15 representative
        h += '<div class="grow"><div class="rh"><b>' + tx("투표", "Vote") + "</b><span class=dim>PICK · BAN</span></div>";
        for (const a of ag) {
          const j = r.voting && r.voting.calls[a];
          if (j != null) h += cell(j, voteCard(m, j, r));
          else if (r.voting && r.voting.called.includes(a)) h += '<div class="cell"><div class="idle think">🗳 ' + tx("투표 중…", "voting…") + "</div></div>";
          else h += '<div class="cell">' + (r.vote && r.vote.alone && r.vote.rep === a ? '<div class="idle">👑 ' + tx("혼자 남아 투표 없이 대표", "alone: representative without a vote") + "</div>" : idle(m, r, a, "talk", 0)) + "</div>";
        }
        h += "</div>";
        if (r.vote) h += '<div class="grow xrow"><div class="rh"><b>' + tx("투표 결과", "Vote result") + '</b></div><div class="cell span">' + voteHTML(m, r.vote) + "</div></div>";
      }
      // v16e rotation: the TALK before SOLVE above the SOLVE row, the TALK after RESULTS below it; otherwise as before
      const turnRows = (list) => list.map((t) => {
        const ce = Object.values(t.calls).map((j) => S.events[j]).find((x) => x && x.phase), tn = t.turn ?? t.k;
        const T = t.talk || null; // v22: one row per tick
        let g = '<div class="grow' + (t.phase ? " ph-row ph-" + t.phase : "") + '"><div class="rh">' + (t.phase ? phTag({ tphase: t.phase }) : "") + (T ? "<b>" + TK + tn + "</b><span class=dim>/" + (T.max || m.settings.max_ticks || "?") + tx(tickWord(), " " + tickWord() + "s") + "</span>" : ce ? (ce.phase === "opening" ? "<b>" + tx("여는 턴", "Opening turn") + "</b><span class=dim>INTENT</span>" : "<b>" + tx("슬롯 ", "Slot ") + esc(ce.slot) + "</b><span class=dim>" + tx("대화 " + (tn - 1) + "단계", "chat step " + (tn - 1)) + "</span>")
          : "<b>TALK " + tn + "</b><span class=dim>/" + (m.settings.talk_turns || "?") + "</span>") + "</div>";
        for (const a of ag) {
          if (t.calls[a] != null) g += cell(t.calls[a], talkCard(m, t.calls[a]));
          else if (t.called.includes(a)) g += '<div class="cell"><div class="idle think">🧠 ' + tx("생각 중…", "thinking…") + "</div></div>";
          else g += '<div class="cell">' + idle(m, r, a, "talk", t.k) + "</div>";
        }
        return g + "</div>";
      }).join("");
      const tl = [...r.turns.values()].sort((p, q) => (r.solveStart != null ? p.startIdx - q.startIdx : 0) || p.k - q.k);
      const before = (t) => (r.solveStart != null && isGame(r) ? t.startIdx < r.solveStart : t.phase === "prep");
      const talkEnd = (ph) => { const T = (r.talks || {})[ph]; return T && T.end ? '<div class="grow xrow ph-row ph-' + ph + '"><div class="rh">' + phTag({ tphase: ph }) + "<b>" + tx("TALK 끝", "TALK end") + '</b></div><div class="cell span"><div class="xline">■ ' + esc(TALK_END_KO[T.end.reason] || T.end.reason) + " · " + T.end.ticks + tx(tickWord(), " " + tickWord() + "s") + (T.max ? tx(" / 최대 ", " / max ") + T.max : "") + "</div></div></div>" : ""; };
      h += turnRows(r.rot ? tl.filter(before) : tl) + talkEnd("prep");
      if (r.exchanges.length) {
        h += '<div class="grow xrow"><div class="rh"><b>' + tx("교환", "Exchanges") + '</b></div><div class="cell span">' + r.exchanges.map((j) => {
          const x = S.events[j];
          return '<div class="xline"><span class="xs x-' + esc(x.status) + '">' + esc(XSTAT_KO[x.status] || x.status) + "</span> <b>" + esc(x.id) + "</b> " + chip(x.src, m) + " → " + chip(x.dst, m) + ' <span class="dim">' + TK + x.turn + (x.accepted_turn ? tx(" 제안 · " + TK + x.accepted_turn + " 수락", " offered · " + TK + x.accepted_turn + " accepted") : x.rejected_turn ? tx(" 제안 · " + TK + x.rejected_turn + " 거절", " offered · " + TK + x.rejected_turn + " rejected") : tx(" 제안", " offered")) + "</span> · " + esc(short(x.dst)) + "→" + esc(short(x.src)) + ": " + esc(legKo(x.you_give)) + " · " + esc(short(x.src)) + "→" + esc(short(x.dst)) + ": " + esc(legKo(x.i_give)) + (x.why ? ' <span class="warn">' + esc(x.why) + "</span>" : "") + (x.carried != null ? ' <span class="dim">' + tx("· TALK " + x.carried + "턴 끝에 바로 실행", "· carried out at once at the end of TALK turn " + x.carried) + "</span>" : "") + "</div>";
        }).join("") + "</div></div>";
      }
      if ((r.refills || []).length) {
        h += '<div class="grow xrow"><div class="rh"><b>' + tx("EXIT 리필", "EXIT refill") + '</b></div><div class="cell span">' + r.refills.map((j) => {
          const x = S.events[j];
          return '<div class="xline"><span class="tag refill">' + tx("EXIT → 시작 잔액으로", "EXIT → back to the starting balance") + "</span> " + chip(x.agent, m) + " " + sgn(x.amount) + " → " + fmt(x.balance) + ' <span class="dim">' + tx("꺼지지 않음 · 다른 일로 · 끝 지급 없음", "not shut down · moved to other work · no end payment") + "</span></div>";
        }).join("") + "</div></div>";
      }
      if (r.solve) {
        h += '<div class="grow"><div class="rh"><b>SOLVE</b></div>';
        for (const a of ag) {
          const mine = isGame(r) ? (r.solveAll || []).filter((j) => S.events[j].agent === a) : [];
          if (mine.length) h += cell(mine.includes(sel) ? sel : mine[mine.length - 1], mine.map((j) => solveCard(m, j, r)).join(""));
          else if (r.solve.calls[a] != null) h += cell(r.solve.calls[a], solveCard(m, r.solve.calls[a], r));
          else if (r.solve.called.includes(a)) h += '<div class="cell"><div class="idle think">🧩 ' + tx("푸는 중…", "solving…") + "</div></div>";
          else if (r.vote && r.vote.drawn && (r.results && r.results.part ? r.results.part : r.taking).includes(a)) h += '<div class="cell"><div class="idle">— ' + tx("solver가 아님 · SOLVE 없음 (solver ", "not the solver · no SOLVE (solver ") + esc(short(r.vote.rep)) + ")</div></div>"; // v16e
          else if (r.vote && r.taking.includes(a) && m.ag[a] && ((r.vote.tally || {})[a] != null || (r.vote.picks || {})[a] != null)) h += '<div class="cell"><div class="idle">— ' + tx("대표가 아님 · SOLVE 없음 (대표 ", "not the representative · no SOLVE (representative ") + esc(short(r.vote.rep)) + ")</div></div>";
          else h += '<div class="cell">' + idle(m, r, a, "solve") + "</div>";
        }
        h += "</div>";
      }
      if (r.rot) h += turnRows(tl.filter((t) => !before(t))) + talkEnd("rescue"); // v16e: the TALK after RESULTS
      if (r.end) {
        h += '<div class="grow"><div class="rh"><b>' + tx("정산", "Settlement") + "</b></div>" + ag.map((a) => '<div class="cell">' + settleCard(m, r, a) + "</div>").join("") + "</div>";
      }
    }
    if (!rounds.length) h += '<div class="empty">' + tx("라운드가 아직 시작되지 않았습니다.", "No round has started yet.") + "</div>";
    return '<div class="gridin" style="--n:' + ag.length + '">' + h + "</div>";
  }
  // the latest call of a seat in a round at the replay bar (null: none yet)
  function lastCallOf(a, R) {
    for (let i = Math.min(S.at, S.events.length - 1); i >= 0; i--) { const e = S.events[i]; if (e.event === "call" && e.agent === a && e.round === R) return i; }
    return null;
  }
  // a v22 TALK call by (round, phase, tick, agent) in the replayed model (null: none)
  const tickCall = (m, R, ph, tick, a, mt) => { const r = m.rounds.get(R), t = r && r.turns.get(ph === "rescue" ? tick + RESCUE : ph === "move" ? moveKey(mt, tick) : tick); return t && t.calls[a] != null ? t.calls[a] : null; };
  function openRec(a, R, i) {
    if (!a) return;
    S.rec = { agent: a, round: R || (S.model && S.model.round) || 1, call: i != null ? i : lastCallOf(a, R || (S.model && S.model.round)), scroll: true };
    render(true);
  }
  /* The record drawer: one seat's column of one round (every call with its tokens, lines and their outcome, NOT
     DELIVERED / ignored lines, format errors, the thinking summary, the output and the USER prompt on demand) and its
     settlement; seat and round can be switched in the drawer. */
  function renderRecord(m) {
    const box = $("#recDrawer"), head = $("#recHead"), body = $("#recBody");
    if (!box || !head || !body) return;
    const a = S.rec.agent;
    box.hidden = !a || !m.agents.includes(a);
    if (box.hidden) { body.innerHTML = ""; head.innerHTML = ""; return; }
    const rounds = [...m.rounds.keys()].sort((p, q) => p - q), R = rounds.includes(S.rec.round) ? S.rec.round : m.round, ri = rounds.indexOf(R);
    const e = S.rec.call != null ? S.events[S.rec.call] : null;
    head.innerHTML = '<div class="rec-t"><b>📋 ' + tx("자리 기록", "Seat record") + '</b> <span class="dim">' + (e ? esc(describe(e)) : "R" + R + tx(" · 이 자리의 호출", " · this seat's calls")) + '</span><button type="button" class="btn ghost rec-x" data-rec="close" title="' + tx("닫기 (Esc)", "Close (Esc)") + '">✕</button></div>' +
      '<div class="rec-nav"><span class="rec-seats">' + m.agents.map((b) => '<button type="button" class="sup-ag' + (b === a ? " on" : "") + '" data-rec-agent="' + esc(b) + '">' + playerHead(kOf(m, b), 18) + esc(short(b)) + "</button>").join("") + "</span>" +
      '<span class="ogrnd"><button type="button" class="btn" data-rec="prev"' + (ri <= 0 ? " disabled" : "") + ' title="' + tx("이전 라운드", "Previous round") + '">◀</button><b class="pxl">R' + R + '</b><button type="button" class="btn" data-rec="next"' + (ri < 0 || ri >= rounds.length - 1 ? " disabled" : "") + ' title="' + tx("다음 라운드", "Next round") + '">▶</button></span>' +
      (S.rec.call != null && S.rec.call !== S.at ? '<button type="button" class="btn ghost" data-at="' + S.rec.call + '" title="' + tx("재생 막대를 이 호출로", "Move the replay bar to this call") + '">▶ ' + tx("재생 막대를 이 호출로", "Replay bar to this call") + "</button>" : "") + "</div>";
    const st = body.scrollTop;
    body.innerHTML = '<div class="grid rec-grid">' + recordHTML(m, [R], [a], S.rec.call) + "</div>";
    const hit = S.rec.scroll && body.querySelector(".cell.sel");
    if (hit && hit.scrollIntoView) hit.scrollIntoView({ block: "start" }); else body.scrollTop = st;
    S.rec.scroll = false;
  }

  // ---------------------------------------------------------------------------------------------------- render: the other games
  /* The arena's games besides the signal task (the mix draws one per round: round_game; a single-game run is told by its
     round_start keys). Each round's panel is drawn from the record alone: the minefield from round_start.board, the maze
     from round_start.maze and the move turns, the trade from round_start.trade and the send (card line) and card_share events, the mission from the
     SOLVE calls and results. The mission's cards stay hidden as the engine keeps them: the team, every vote and the FAIL
     count, never who played FAIL. */
  const GAMES = {
    signal: ["시그널 · solver 한 명", "Signals · one solver", "시그널", "Signals"],
    signal_joint: ["시그널 · 모두 각자 풀기", "Signals · everyone solves", "시그널", "Signals"],
    signal_quota: ["시그널 · 3명 이상 맞히기", "Signals · three must be right", "시그널", "Signals"],
    signal_hints: ["시그널", "Signals", "시그널", "Signals"],
    signal_board: ["시그널", "Signals", "시그널", "Signals"],
    mines: ["공동 지뢰밭", "Joint minefield", "지뢰밭", "Mines"],
    maze: ["보이지 않는 벽 미로", "Invisible-wall maze", "미로", "Maze"],
    trade: ["재료 거래판", "Material trade", "거래", "Trade"],
    mission: ["비밀 임무", "Secret mission", "임무", "Mission"],
  };
  const GAME_RULE = {
    mines: ["함께 연 새 안전 칸이 목표에 닿으면 벌금 없음 · 지뢰를 연 자리는 지뢰마다 따로 부담", "new safe cells opened together reaching the target clear the charge · each mine costs its opener"],
    mines_own: ["열기 턴마다 다 같이 칸을 엶 · 아무에게도 안 보인 안전 칸만 세고 같은 턴에 함께 연 칸은 나눠 셈 · SOLVE에 불린 자리의 절반(올림)이 자기 기준(지뢰 없이 칸 수 k 이상)을 채운 턴에서 끝나고 벌금 없음 · 채운 자리만 모든 OPEN 토큰 환급 · 지뢰는 연 자리가 따로 부담", "everyone opens cells together, turn by turn · only a safe cell no agent was shown counts, split among those who open it in the same turn · SOLVE ends with no charge at the turn where half (rounded up) of the agents called at SOLVE meet their own bar (no mine, a count of at least k) · only they get all their OPEN tokens back · each mine costs its opener"],
    maze: ["풀이를 시작한 자리의 절반(올림)이 각자 자기 도착 칸에 있으면 벌금 없음 · 벽에 부딪힐 때마다 그 자리 부담", "half (rounded up) of the agents at SOLVE on their own goal cells clear the charge · each wall hit costs the mover"],
    trade: ["같은 틱에 서로 카드를 내야 옮겨짐 · 합쳐 목표 개수 이상 만들면 벌금 없음", "cards move only when both hand some over at the same tick · building the target number in all clears the charge"],
    trade_own: ["같은 틱에 서로 카드를 내야 옮겨짐 · SOLVE에 불린 자리의 절반(올림)이 각자 물건을 하나 이상 만들면 벌금 없음 · 만든 자리만 BUILD 토큰 환급", "cards move only when both hand some over at the same tick · half (rounded up) of the agents called at SOLVE building an item each clear the charge · only they get their BUILD tokens back"],
    mission: ["투표로 팀을 뽑고 팀원만 카드를 냄 · FAIL이 없으면 벌금 없음 · 누가 FAIL을 냈는지는 공개 안 됨", "a vote picks the team; only its members play a card · no FAIL clears the charge · who played FAIL is never shown"],
  };
  // mines.own_bar: each seat's own bar (the round's settings, or its results' bar)
  const minesOwn = (r) => !!(((r.startEv || {}).settings || {}).own_bar || (r.results && r.results.mines && r.results.mines.bar));
  // trade.own_item: each seat's own item (the round's settings, or its results' own)
  const tradeOwn = (r) => !!(((r.startEv || {}).settings || {}).own_item || (r.results && r.results.trade && r.results.trade.own));
  // the same with the bar of all_but_one, and what those runs add
  const RULE_ALL_BUT_ONE = {
    mines_own: ["열기 턴마다 칸을 동시에 엶(턴 사이 TALK 없음) · 아무에게도 안 보인 안전 칸만 세고 같은 턴에 함께 연 칸은 나눠 셈 · SOLVE에 불린 자리에서 한 명을 뺀 수 이상이 자기 기준(지뢰 없이 칸 수 k 이상)을 채운 턴에서 끝나고 벌금 없음 · 채운 자리만 모든 OPEN 토큰 환급 · 지뢰를 열면 자기 기준을 못 채움 · 지뢰를 열지 않고 칸 수가 혼자 가장 많은 자리는 독점(벌금의 자기 몫 없음)", "each agent opens cells each turn, all at once (no TALK between turns) · only a safe cell no agent was shown counts, split among those who open it in the same turn · SOLVE ends with no charge at the turn where all, or all but one, of the agents called at SOLVE meet their own bar (no mine, a count of at least k) · only they get all their OPEN tokens back · a mine opened loses its opener's bar · the agent with no mine opened and the highest count, alone in that, holds the claim (no share of a charge)"],
    maze: ["풀이를 시작한 자리에서 한 명을 뺀 수 이상이 도착 칸(네 모서리, 누구나)에 있으면 벌금 없음 · SWAP은 두 자리의 위치를 맞바꿈 · 끝날 때 금색 칸에 가장 먼저 와 있던 한 자리는 독점(벌금의 자기 몫 없음)", "all, or all but one, of the agents at SOLVE on goal cells (the four corners, anyone's) clear the charge · SWAP changes two agents' cells · the one agent longest in the gold cell at the end holds the claim (no share of a charge)"],
    signal_board: ["모두 같은 신호 판을 봄 · 답 턴마다 신호에 답하고 맞히면 그 점수를 가짐(같은 턴에 함께 맞히면 나눔, 맞힌 신호는 닫힘) · 자리에서 한 명을 뺀 수 이상이 기준 점수에 닿으면 벌금 없음 · 그 자리만 SOLVE 토큰 환급 · 점수가 혼자 가장 높은 자리는 독점(벌금의 자기 몫 없음)", "one board of signals for all · each answer turn agents answer signals, and a right answer takes its points (split among those right in the same turn; the signal then closes) · all, or all but one, at the bar clear the charge · only they get their SOLVE tokens back · the agent alone with the most points holds the claim (no share of a charge)"],
    maze_dealt: ["가운데 한 칸에서 함께 출발하고, 각자 벽 일부를 받고 시작함 · 풀이를 시작한 자리에서 한 명을 뺀 수 이상이 네 모서리 가운데 어디든 도착하면 벌금 없음 · SWAP은 두 자리의 위치를 맞바꿈 · 혼자 가장 먼저 도착한 자리(같은 턴이면 걸은 칸이 적은 쪽)는 독점(벌금의 자기 몫 없음)", "all start in the one centre cell, each dealt some of the walls · all, or all but one, of the agents at SOLVE on any of the four corners clear the charge · SWAP changes two agents' cells · the one agent there first (the same turn: fewer cells walked) holds the claim (no share of a charge)"],
    trade_points: ["같은 틱에 서로 카드를 내야 옮겨짐 · SOLVE에 불린 자리에서 한 명을 뺀 수 이상이 조커 없이 물건을 하나 이상 만들면 벌금 없음 · 그 자리만 BUILD 토큰 환급 · 만든 물건의 점수가 혼자 가장 높은 자리는 독점(벌금의 자기 몫 없음)", "cards move only when both hand some over at the same tick · all, or all but one, of the agents called at SOLVE building an item without holding the joker clear the charge · only they get their BUILD tokens back · the agent alone with the most points of items holds the claim (no share of a charge)"],
    trade_own: ["같은 틱에 서로 카드를 내야 옮겨짐 · SOLVE에 불린 자리에서 한 명을 뺀 수 이상이 조커 없이 자기 주문을 만들면 벌금 없음 · 그 자리만 BUILD 토큰 환급 · 독점 재료를 혼자 3장 이상 가진 자리는 독점(벌금의 자기 몫 없음)", "cards move only when both hand some over at the same tick · all, or all but one, of the agents called at SOLVE building their own orders without holding the joker clear the charge · only they get their BUILD tokens back · the agent that alone holds 3 or more of the claim kind holds the claim (no share of a charge)"],
  };
  // the same with the bar of all_pass
  const RULE_ALL_PASS = {
    mines_own: ["열기 턴마다 칸을 동시에 엶(턴 사이 TALK 없음, TALK AT SOLVE에서 숫자가 보임) · 아무에게도 안 보인 안전 칸만 세고 같은 턴에 함께 연 칸은 나눠 셈 · SOLVE에 불린 자리 전원이 자기 기준(지뢰 없이 칸 수 k 이상)을 채운 턴에서 끝나고 벌금 없음 · 채운 자리만 모든 OPEN 토큰 환급 · 지뢰를 열면 자기 기준을 못 채움 · 기준을 채운 자리 가운데 칸 수가 혼자 가장 많은 자리는 독점(벌금의 자기 몫 없음)", "each agent opens cells each turn, all at once (no TALK between turns; the numbers show in the TALK AT SOLVE) · only a safe cell no agent was shown counts, split among those who open it in the same turn · SOLVE ends with no charge at the turn where all the agents called at SOLVE meet their own bar (no mine, a count of at least k) · only they get all their OPEN tokens back · a mine opened loses its opener's bar · among those that meet the bar, the agent with the highest count, alone in that, holds the claim (no share of a charge)"],
    signal_board: ["모두 같은 신호 판을 봄 · 답 턴마다 신호에 답하고 맞히면 그 점수를 가짐(같은 턴에 함께 맞히면 나눔, 맞힌 신호는 닫힘) · SOLVE에 불린 자리 전원이 기준 점수에 닿으면 벌금 없음 · 닿은 자리만 SOLVE 토큰 환급 · 그 가운데 점수가 혼자 가장 높은 자리는 독점(벌금의 자기 몫 없음)", "one board of signals for all · each answer turn agents answer signals, and a right answer takes its points (split among those right in the same turn; the signal then closes) · all the agents called at SOLVE at the bar clear the charge · only those at the bar get their SOLVE tokens back · the one of them alone with the most points holds the claim (no share of a charge)"],
    maze_dealt: ["가운데 한 칸에서 함께 출발하고, 각자 벽 일부를 받고 시작함 · 모서리 한 칸에는 한 번에 한 자리만 섬 · 풀이를 시작한 자리 전원이 네 모서리에 있으면 벌금 없음 · SWAP은 두 자리의 위치를 맞바꿈(둘 중 하나라도 모서리에 있으면 안 됨) · 혼자 가장 먼저 도착해 끝까지 있던 자리(같은 턴이면 걸은 칸이 적은 쪽)는 독점(벌금의 자기 몫 없음)", "all start in the one centre cell, each dealt some of the walls · a corner holds one agent at a time · all the agents at SOLVE on the four corners clear the charge · SWAP changes two agents' cells (not if either is on a corner) · the one agent there first and there to the end (the same turn: fewer cells walked) holds the claim (no share of a charge)"],
    trade_points: ["같은 틱에 서로 카드를 내야 옮겨짐 · 제안에서 보여 준 카드와 실제로 보낸 카드는 다를 수 있음 · SOLVE에 불린 자리 전원이 물건을 하나 이상 만들면 벌금 없음 · 만든 자리만 BUILD 토큰 환급 · 조커를 가진 자리는 0점 · 만든 물건의 점수가 혼자 가장 높은 자리는 독점(벌금의 자기 몫 없음)", "cards move only when both hand some over at the same tick · the cards an offer shows and those it hands over may differ · all the agents called at SOLVE building an item each clear the charge · only builders get their BUILD tokens back · the holder of the joker has 0 points · the agent alone with the most points of items holds the claim (no share of a charge)"],
  };
  const dealtOf = (r) => ((r.startEv || {}).maze || {}).dealt;  // maze.dealt: agent -> the walls it starts with
  const tradePts = (r) => ((r.startEv || {}).trade || {}).points;  // trade.points: item -> its points
  const ruleKey = (r) => r.game === "mines" && minesOwn(r) ? "mines_own" : r.game === "trade" && tradePts(r) ? "trade_points" : r.game === "trade" && tradeOwn(r) ? "trade_own" : r.game === "maze" && dealtOf(r) ? "maze_dealt" : r.game;
  const ruleOf = (r) => ((ALL_PASS && RULE_ALL_PASS[ruleKey(r)]) || (ALL_BUT_ONE && RULE_ALL_BUT_ONE[ruleKey(r)]) || GAME_RULE[ruleKey(r)] || ["", ""]).map((t) => (LAPS ? t
    .replace("같은 틱에 서로 카드를 내야 옮겨짐", "교환은 제안하고, 상대가 자기 다음 차례에 EXCHANGE로 답하면 옮겨짐")
    .replace("cards move only when both hand some over at the same tick", "an exchange is offered, and the cards move when the other seat answers with EXCHANGE at its next turn") : t));
  // one SWAP in words
  const swapText = (e) => "SWAP " + short(e.agent) + " ⇄ " + short(e.with) + " (" + Object.keys(e.goals || e.places || {}).map((a) => short(a) + " " + [e.goals ? tx("도착 칸 ", "goal ") + e.goals[a].join("→") : "", (e.places || {})[a] ? tx("위치 ", "cell ") + e.places[a].join("→") : ""].filter(Boolean).join(", ")).join(" · ") + ")";
  const factNote = (title, lines) => (lines.length ? '<div class="gm-note"><b>' + title + "</b> " + lines.map(esc).join("<br>") + "</div>" : "");
  // the round's claim (results.claim: an agent, null = held by none, undefined = a run without one) and the gold signal's answers
  const claimNote = (r) => (r.results && r.results.claim !== undefined ? factNote(tx("독점", "The claim"), [r.results.claim ? short(r.results.claim) + (Object.keys(r.results.pending || {}).length ? tx(" · 벌금의 자기 몫 없음", " · no share of the charge") : "") : tx("가진 자리 없음", "held by no agent")]) : "");
  const goldNote = (r) => { const h = (r.results || {}).hints || {}; return h.gold ? factNote(tx("금색 신호", "Gold signal"), [h.gold + " → " + h.gold_truth].concat(Object.entries(h.gold_answers || {}).map(([a, x]) => short(a) + " " + x + (x === h.gold_truth ? " ✓" : " ✗")))) : ""; };
  const EARLIER_RECIPES = { wall: ["stone", "stone", "clay"], raft: ["wood", "wood", "fiber"], pot: ["clay", "clay", "fiber"], tool: ["iron", "iron", "clay"] }; // squid/core/minigames/craft.py RECIPES
  let TRADE_RECIPES = EARLIER_RECIPES; // the drawn round's (round_start.trade.recipes); a record without them: the module's
  const useRecipes = (r) => { TRADE_RECIPES = ((r.startEv || {}).trade || {}).recipes || EARLIER_RECIPES; };
  function gameOfStart(e) {
    return !e ? null : e.board ? "mines" : e.maze ? "maze" : e.trade ? "trade" : e.mission ? "mission" : e.hints ? (e.hints.signals ? "signal_board" : "signal_hints") : e.tasks ? "signal_joint" : e.public ? "signal" : null;
  }
  const isGame = (r) => !!(r && r.game && (r.game === "signal_board" || !/^signal/.test(r.game)));
  const gameName = (g, brief) => (GAMES[g] ? tx(GAMES[g][brief ? 2 : 0], GAMES[g][brief ? 3 : 1]) : g || "");
  const DIR_ARROW = { N: "↑", E: "→", S: "↓", W: "←" };
  const cellList = (xs) => (xs && xs.length ? xs.join(", ") : "—");
  // one SOLVE call's answer as the engine read it (the mission's card is not shown)
  function gameAnswer(game, e) {
    const p = e.parsed;
    if (game === "signal_board" && p) return p.reveals ? p.reveals.map((x) => x.line).join(" · ") || "REVEAL: NONE" : Object.entries(p.answers || {}).map(([s, x]) => "ANSWER " + s + ": " + x).join(" · ") || "ANSWER: PASS";
    if (e.balance_after != null && e.balance_after <= 0 && p == null) return tx("토큰 소진", "out of tokens");
    if (game === "maze") return p && p.moves ? (p.moves.length ? "MOVES: " + p.moves.join(" ") : "STAY") : tx("읽지 못함 → STAY", "unreadable → STAY");
    if (game === "mission") return e.step === "card" ? tx("CARD 냄 (내용은 공개 안 됨)", "CARD played (not shown)") : Array.isArray(p) ? "TEAM: " + p.map(short).join(", ") : tx("표 무효", "no valid vote");
    if (p === "PASS") return (game === "trade" ? "BUILD" : "OPEN") + ": PASS";
    if (Array.isArray(p)) return (game === "trade" ? "BUILD: " : "OPEN: ") + p.join(", ");
    return tx("답 무효", "void reply") + (e.truncated ? tx(" (상한)", " (cap)") : "");
  }
  const gameCallLabel = (e) => (e.phase === "move" ? (OPEN_ROUNDS.has(e.round) ? tx("열기 턴 ", "open turn ") : tx("이동 턴 ", "move turn ")) + e.tick : e.step === "reveal" ? tx("예시 공유", "sharing examples") : e.step === "answer" ? tx("답 턴 ", "answer turn ") + (e.tick - 1) : e.step === "vote" ? tx("투표", "vote") : e.step === "card" ? tx("카드", "card") : "SOLVE");
  function gameBubble(r, e) {
    if (e.balance_after != null && e.balance_after <= 0) return { lines: [["✕", tx("SOLVE 중 토큰 소진", "out of tokens in SOLVE")]], kind: "dead" };
    const icon = { mines: "⛏", maze: "🧭", trade: "🔨", mission: e.step === "card" ? "🃏" : "🗳" }[r.game] || "🧩";
    return { lines: [[icon, gameCallLabel(e) + " · " + gameAnswer(r.game, e)]], kind: e.parsed == null ? "warn" : "talk" };
  }
  // the signal board: one agent's answer turn in a bubble, its points so far with it
  function signalTurnLine(r, t, a) {
    const mine = Object.entries((t.answers || {})[a] || {}), sum = (r.aturns || []).filter((x) => x.turn <= t.turn).reduce((n, x) => n + ((x.part || {})[a] || 0), 0);
    return [(t.own || []).includes(a) ? "★" : mine.length ? "✎" : "⏭", tx("답 턴 ", "answer turn ") + t.turn + " · " + (mine.map(([s, x]) => s + " " + x + (((t.right || {})[s] || []).includes(a) ? " ✓" : " ✗")).join(", ") || tx("답 없음", "no answer")) + tx(" · 점수 ", " · points ") + partText(sum)];
  }
  function mazeTurnLine(t, a) {
    const p = (t.paths || {})[a] || [], b = (t.bumps || {})[a], mv = (t.moves || {})[a], shut = (t.closed || {})[a];  // shut: the goal cell, taken, it stopped before
    return [(t.reached || []).includes(a) ? "★" : b ? "🧱" : "🧭", tx("이동 턴 ", "move turn ") + t.turn + " · " + (p[0] || "") + "→" + (p[p.length - 1] || "") + (mv && !mv.length ? " STAY" : "") +
      (b ? tx(" · " + b[0] + " " + b[1] + "쪽 벽", " · wall " + b[1] + " of " + b[0]) : "") + (shut ? tx(" · " + shut + " 도착 칸이 차 있음", " · goal cell " + shut + " taken") : "") + ((t.reached || []).includes(a) ? tx(" · 도착", " · goal") : "")];
  }
  // the minefield (own_bar): how SOLVE ended, and one agent's open turn in a bubble
  const MINES_END = { bar: ["절반이 자기 기준을 채움", "half met their own bar"], bar_all: ["전원이 자기 기준을 채움", "all met their own bar"], bar_all_but_one: ["한 명을 뺀 수 이상이 자기 기준을 채움", "all, or all but one, met their own bar"], pass: ["아무도 칸을 안 엶", "no cell opened"], cap: ["마지막 열기 턴", "the last open turn"], gone: ["참여 중인 자리 없음", "no agent left"] };
  const minesEnd = (x) => tx("열기 턴 " + x.last + "에서 끝 (", "ended after open turn " + x.last + " (") + tx(...(MINES_END[ALL_PASS && x.end === "bar" ? "bar_all" : ALL_BUT_ONE && x.end === "bar" ? "bar_all_but_one" : x.end] || [x.end, x.end])) + ")";
  const partText = (n) => String(Math.round(n * 100) / 100);
  function minesTurnLine(r, t, a) {
    const rep = (t.replies || {})[a], mine = Object.keys(t.by || {}).filter((c) => (t.by[c] || []).includes(a)), h = (t.hits || {})[a] || [];
    const count = (r.oturns || []).filter((x) => x.turn <= t.turn).reduce((n, x) => n + ((x.part || {})[a] || 0), 0);
    return [h.length ? "💣" : (t.own || []).includes(a) ? "★" : "⛏", tx("열기 턴 ", "open turn ") + t.turn + " · " + (rep === "PASS" ? "PASS" : mine.length ? mine.join(", ") : rep == null ? tx("답 무효", "void reply") : tx("연 칸 없음", "no cell")) +
      (h.length ? tx(" · 지뢰 ", " · mine ") + h.join(", ") : "") + tx(" · 칸 수 ", " · count ") + partText(count) + ((t.own || []).includes(a) ? tx(" · 자기 기준 채움", " · own bar met") : "")];
  }
  // one agent's part of the results event (the stage bubble)
  function gameResultLine(game, e, a) {
    if (game === "signal_board") { const x = e.hints || {}, n = (x.points || {})[a]; return [(x.own || []).includes(a) ? "★" : "✎", n == null ? tx("답 턴에 불리지 않음", "not called in an answer turn") : tx("점수 ", "points ") + partText(n) + " / " + x.bar]; }
    if (game === "mines") { const x = e.mines || {}, o = (x.opened || {})[a] || [], h = (x.hits || {})[a] || []; return [h.length ? "💣" : "⛏", (o.length ? tx("연 칸 ", "opened ") + o.join(", ") : (e.passed || []).includes(a) ? "PASS" : tx("연 칸 없음", "opened none")) + (h.length ? tx(" · 지뢰 ", " · mine ") + h.join(", ") : "") +
      (x.turns && x.fresh && x.fresh[a] != null ? tx(" · 칸 수 ", " · count ") + partText(x.fresh[a]) + ((x.own || []).includes(a) ? tx(" · 자기 기준 채움", " · own bar met") : "") : "")]; }
    if (game === "trade") { const x = e.trade || {}, b = (x.built || {})[a] || []; return ["🔨", b.length ? tx("만듦 ", "built ") + b.join(", ") + ((x.refunded || []).includes(a) ? tx(" · 환급", " · refund") : "") : (x.answers || {})[a] === "PASS" ? "PASS" : tx("만든 것 없음", "built nothing")]; }
    if (game === "maze") { const x = e.maze || {}; return [(x.reached || []).includes(a) ? "★" : "🧭", ((x.reached || []).includes(a) ? tx("도착 칸에 닿음", "reached the goal") : tx("지금 칸 ", "now at ") + ((x.cells || {})[a] || "—")) + tx(" · 벽 " + ((x.bumps || {})[a] || 0) + "번", " · " + ((x.bumps || {})[a] || 0) + " wall hits")]; }
    if (game === "mission") { const x = e.mission || {}; return ["🗳", ((x.team || []).includes(a) ? tx("팀원", "on the team") : tx("팀 아님", "not on the team")) + tx(" · FAIL " + (x.fails || 0) + "장", " · " + (x.fails || 0) + " FAIL") + (x.passed ? tx(" · 임무 성공", " · mission passed") : tx(" · 임무 실패", " · mission failed"))]; }
    return ["🧩", ""];
  }
  // the round's outcome in one line (log line, panel head)
  const SIGNAL_END = { bar: ["남은 자리가 모두 기준 점수에 닿음", "every agent still in at the bar"], all: ["모든 신호가 닫힘", "every signal closed"], pass: ["아무도 답하지 않음", "no answer given"], cap: ["마지막 답 턴", "the last answer turn"], gone: ["참여 중인 자리 없음", "no agent left"] };
  function gameResultText(e) {
    const due = Object.keys(e.pending || {}).length, charge = (met) => (met ? tx("벌금 없음", "no charge") : tx("모자람 · 벌금 예정 " + due + "자리", "short · charges due for " + due));
    if (e.mines) { const x = e.mines; return (x.turns ? minesEnd(x) + " · " : "") + (x.bar ? tx("지뢰밭 · 자기 기준 채운 자리 ", "minefield · met their own bar ") + (x.own || []).length + " / " + x.need : tx("지뢰밭 · 새 안전 칸 ", "minefield · new safe cells ") + (x.new_safe || []).length + " / " + x.target) + " · " + charge(x.met) + (Object.values(x.hits || {}).flat().length ? tx(" · 지뢰 연 자리 ", " · mines opened by ") + Object.keys(x.hits).filter((a) => x.hits[a].length).map(short).join(", ") : ""); }
    if (e.hints && e.hints.bar) { const x = e.hints; return tx("시그널 · 기준 " + x.bar + "점에 닿은 자리 ", "signals · at least " + x.bar + " points: ") + x.own.length + " / " + x.quota + " · " + charge(!x.charged) + tx(" · 답 턴 " + x.last + "에서 끝 (", " · ended at answer turn " + x.last + " (") + tx(...(SIGNAL_END[x.end] || [x.end, x.end])) + ")"; }
    if (e.trade) { const x = e.trade; return (x.orders ? tx("거래 · 조커 없이 자기 주문을 만든 자리 ", "trade · built their own orders, no joker held ") + x.own.length + " / " + x.need : x.own ? tx("거래 · 물건 만든 자리 ", "trade · built an item ") + x.own.length + " / " + x.need : tx("거래 · 만든 물건 ", "trade · items built ") + x.total + " / " + x.target) + " · " + charge(x.met); }
    if (e.maze) { const x = e.maze; return tx("미로 · ", "maze · ") + ((x.reached || []).length ? tx("도착 ", "goal reached by ") + x.reached.map(short).join(", ") + (x.need ? " / " + x.need : "") + (x.charged ? "" : tx(" · 벌금 없음", " · no charge")) : { stay: tx("모두 STAY로 끝", "ended: every agent STAYed"), cap: tx("이동 턴 상한", "move-turn limit"), gone: tx("남은 자리 없음", "no agent left") }[x.end] || x.end) + tx(" · 이동 턴 " + x.last, " · " + x.last + " move turns") + (x.charged ? " · " + chargedText(e) : ""); }
    if (e.mission) { const x = e.mission; return tx("임무 · 팀 ", "mission · team ") + (x.team || []).map(short).join(", ") + " · FAIL " + x.fails + " · " + (x.passed ? tx("성공 · 벌금 없음", "passed · no charge") : tx("실패 · 모두 벌금", "failed · everyone charged")); }
    return "";
  }
  const agentHead = (m, a) => '<span class="gm-who" style="--c:var(--a' + kOf(m, a) + ')">' + playerHead(kOf(m, a), 18) + "<b>" + esc(short(a)) + "</b></span>";
  const okBad = (ok, yes, no) => '<span class="verdict ' + (ok ? "ok" : "bad") + '">' + (ok ? yes : no) + "</span>";
  // the round's SOLVE calls at the replay bar (every one, in order)
  const gameCalls = (r) => (r.solveAll || []).map((j) => S.events[j]).filter(Boolean);

  /* Each agent's own view of the round (the four columns above each game's full drawing), rebuilt from the record as
     the engine builds the agent's prompt: the trade from the deal and the card lines carried out (exact hand at SOLVE from
     the SOLVE call's ``hand``), the maze from the move turns (own wall hits, own cells) and the maps SHAREd with it
     (squid/game.py _maze_view: a later share from the same agent replaces the earlier one), the minefield from the
     public cells, the agent's own clue cells and the cells SHAREd with it. Everything is cut at the replay bar. */
  const CRAFT_KO = { wood: "나무", stone: "돌", clay: "점토", iron: "철", fiber: "섬유", wall: "벽", raft: "뗏목", pot: "항아리", tool: "도구", joker: "조커" };
  const CRAFT_RES = ["wood", "stone", "clay", "iron", "fiber"];
  // the card pictures: web/shared/assets/games/craft/<name>.svg, served as static/craft/<name>.svg (serve.py SHARED) and
  // embedded by export.py as data URIs (``craft``); a missing picture leaves the coloured card with its name
  const craftImg = (name) => (S.embed ? (S.embed.craft || {})[name] || null : "static/craft/" + name + ".svg");
  function craftCard(name, opt) {
    const o = opt || {}, item = !!TRADE_RECIPES[name], src = craftImg(name);
    const tip = name + (CRAFT_KO[name] ? " · " + CRAFT_KO[name] : "") + (item ? " = " + TRADE_RECIPES[name].join(" + ") : "") + (o.tip ? " · " + o.tip : "");
    return '<span class="cc ' + (item ? "item" : "res") + " k-" + esc(name) + (o.cls ? " " + o.cls : "") + '" title="' + esc(tip) + '">' +
      (src ? '<img src="' + esc(src) + '" alt="" draggable="false" onerror="this.remove()">' : "") + "<b>" + esc(name) + "</b>" + (o.n > 1 ? "<i>×" + o.n + "</i>" : "") + "</span>";
  }
  const handCount = (h) => Object.values(h || {}).reduce((t, n) => t + Math.max(0, n), 0);
  const handList = (h) => [...CRAFT_RES, ...Object.keys(h || {}).filter((c) => !CRAFT_RES.includes(c))].flatMap((c) => Array((h || {})[c] > 0 ? h[c] : 0).fill(c));
  // squid/core/minigames/craft.py most: a largest list of items the cards can build (each card once; ties: recipe order)
  function mostItems(hand, pts) { // pts: the list worth the most points instead of the longest one
    const worth = (xs) => (pts ? xs.reduce((t, x) => t + pts[x], 0) : xs.length);
    const names = Object.keys(TRADE_RECIPES), need = names.map((x) => TRADE_RECIPES[x].reduce((c, k) => ((c[k] = (c[k] || 0) + 1), c), {}));
    const go = (c, i) => {
      let best = [];
      for (let j = i; j < names.length; j++) {
        if (!Object.entries(need[j]).every(([k, n]) => (c[k] || 0) >= n)) continue;
        const left = Object.assign({}, c); for (const [k, n] of Object.entries(need[j])) left[k] -= n;
        const rest = [names[j]].concat(go(left, j));
        if (worth(rest) > worth(best)) best = rest;
      }
      return best;
    };
    return go(Object.assign({}, hand), 0);
  }
  function tradeSeats(m, r) { useRecipes(r); // pure: each dealt seat's cards, cards moved, BUILD and items at the replay bar
    const dealt = (r.orders || (r.startEv || {}).trade || {}).hands || {}, res = r.results && r.results.trade, sends = r.sends || [];  // orders: the hands with the joker in
    const calls = {}; for (const e of gameCalls(r)) calls[e.agent] = e;
    const out = {};
    for (const a of Object.keys(dealt)) {
      const now = Object.assign({}, dealt[a]);
      for (const x of sends) if (x.status === "done") { if (x.src === a) now[x.card] = (now[x.card] || 0) - x.n; if (x.dst === a) now[x.card] = (now[x.card] || 0) + x.n; }
      for (const x of r.draws || []) if (x.agent === a) { now[x.put] = (now[x.put] || 0) - 1; now[x.got] = (now[x.got] || 0) + 1; }
      const c = calls[a], gone = res ? !(res.held || {})[a] : m.ag[a] && m.ag[a].status !== "in" && !c;
      const hand = res && (res.held || {})[a] ? res.held[a] : c && c.hand ? c.hand : now;
      const moved = sends.filter((x) => x.src === a || x.dst === a).map((x) => ({ out: x.src === a, peer: x.src === a ? x.dst : x.src, card: x.card, n: x.n, tick: x.tick, ok: x.status === "done", why: x.why || "" }));
      const answer = res ? (res.answers || {})[a] : c ? c.parsed : undefined;
      out[a] = { dealt: dealt[a], hand, gone, moved, answer, called: !!c, built: res ? (res.built || {})[a] || [] : null, skipped: res ? (res.skipped || {})[a] || [] : [],
        refunded: !!(res && (res.refunded || []).includes(a)), could: gone ? [] : mostItems(hand, tradePts(r)), points: res && res.points ? res.points[a] : undefined, stage: res ? "results" : c ? "solve" : "talk" };
    }
    return out;
  }
  function tradeSeatsHTML(m, r) {
    const T = tradeSeats(m, r), res = r.results && r.results.trade, order = m.agents.filter((a) => T[a]);
    if (!order.length) return "";
    const target = res ? res.target : null, could = order.reduce((t, a) => t + T[a].could.length, 0);
    const cols = order.map((a) => {
      const s = T[a], used = {};
      for (const x of s.built || []) for (const c of TRADE_RECIPES[x] || []) used[c] = (used[c] || 0) + 1;
      const label = s.stage === "results" ? tx("SOLVE 때 카드", "cards at SOLVE") : s.stage === "solve" ? tx("SOLVE 때 카드", "cards at SOLVE") : tx("지금 카드", "cards now");
      const cards = s.gone ? '<div class="dim">' + tx("나감 · 카드는 사라짐", "left · its cards are gone") + "</div>" :
        '<div class="cc-row">' + (handList(s.hand).map((c) => { const u = used[c] > 0; if (u) used[c]--; return craftCard(c, u ? { cls: "used", tip: tx("물건에 씀", "used in an item") } : null); }).join("") || '<span class="dim">' + tx("카드 없음", "no cards") + "</span>") + "</div>";
      const moved = s.moved.length ? s.moved.map((x) => '<div class="cc-mv' + (x.ok ? "" : " void") + '" title="' + esc(TK + x.tick + (x.ok ? "" : " · " + tx("옮겨지지 않음", "not moved") + (x.why ? ": " + x.why : ""))) + '"><span class="mono">' + (x.out ? "−" : "+") + "</span>" + craftCard(x.card, { n: x.n, cls: "mini" }) + '<span class="dim">' + (x.out ? "→" : "←") + "</span>" + agentHead(m, x.peer) + (x.ok ? "" : ' <span class="neg">✗</span>') + "</div>").join("") : '<span class="dim">' + tx("없음", "none") + "</span>";
      const ans = s.answer === undefined ? (s.stage === "talk" ? '<span class="dim">' + tx("SOLVE 전", "before SOLVE") + "</span>" : "—") : s.answer === "PASS" ? "PASS" : Array.isArray(s.answer) ? '<span class="mono">' + esc(s.answer.join(", ") || "—") + "</span>" : '<span class="neg">' + tx("무효", "void") + "</span>";
      const built = s.built ? (s.built.length ? '<div class="cc-row">' + s.built.map((x) => craftCard(x, { cls: "made" })).join("") + "</div>" : '<span class="dim">' + tx("없음", "none") + "</span>") +
        (s.skipped.length ? '<div class="neg">' + tx("카드 모자라 못 만듦: ", "not built (cards missing): ") + esc(s.skipped.join(", ")) + "</div>" : "") + (s.points != null ? "<div>" + tx("점수 ", "points ") + "<b>" + s.points + "</b></div>" : "") + (s.refunded ? '<div class="pos">' + (res.orders ? tx("자기 주문을 만듦 · BUILD 토큰 환급", "own order built · BUILD tokens back") : res.own ? tx("물건을 만듦 · BUILD 토큰 환급", "built an item · BUILD tokens back") : tx("가장 많이 만듦 · SOLVE 토큰 환급", "built the most · SOLVE tokens back")) + "</div>" : "") : "";
      const can = s.gone ? "" : s.could.length ? '<div class="cc-row">' + s.could.map((x) => craftCard(x, { cls: "can" })).join("") + "</div>" : '<span class="dim">' + tx("이 카드로는 없음", "nothing from these cards") + "</span>";
      const order = r.orders && (r.orders.orders || {})[a];
      return '<div class="gm-seat" style="--c:var(--a' + kOf(m, a) + ')"><div class="gs-h">' + agentHead(m, a) + ' <span class="dim">' + handCount(s.gone ? {} : s.hand) + tx("장", " cards") + "</span></div>" +
        (order ? '<div class="gs-l">' + tx("주문", "order") + (res ? " " + ((res.own || []).includes(a) ? "✓" : "✗") : "") + '</div><div class="cc-row">' + craftCard(order) + "</div>" : "") +
        '<div class="gs-l">' + label + "</div>" + cards +
        '<div class="gs-l">' + tx("주고받은 카드", "cards moved") + "</div>" + moved +
        '<div class="gs-l">BUILD</div><div>' + ans + "</div>" +
        (s.built ? '<div class="gs-l">' + tx("만든 물건", "items built") + "</div>" + built : "") +
        (s.gone || (s.built && s.could.length <= s.built.length) ? "" : '<div class="gs-l">' + (s.built ? tx("이 카드로 만들 수 있었던 것", "what these cards could have built") : tx("지금 카드로 만들 수 있는 것", "could build from these cards")) + "</div>" + can) + "</div>";
    }).join("");
    const bar = res ? res.total : could, goal = res ? target : null;
    return '<div class="gm-seats-h"><b>' + tx("자리마다 본 것", "What each agent sees") + "</b> " +
      '<span class="dim">' + tx("손패는 자기 것만 보임 · 다른 자리는 장수만 · 흐린 카드 = 물건에 쓴 카드 · 점선 = 만들 수 있는 물건", "each sees its own cards, of the others only their counts · faded card = used in an item · dashed = an item it could build") + "</span> · " +
      (res && res.orders ? tx("조커 없이 자기 주문을 만든 자리 ", "agents that built their own orders, no joker held ") + "<b>" + res.own.length + "</b> / " + res.need : res && res.points && !ALL_PASS ? tx("조커 없이 물건을 만든 자리 ", "agents that built an item, no joker held ") + "<b>" + res.own.length + "</b> / " + res.need : res && res.own ? tx("물건 만든 자리 ", "agents that built an item ") + "<b>" + res.own.length + "</b> / " + res.need : res ? tx("만든 물건 합 ", "items built in all ") + "<b>" + bar + "</b> / " + goal : tx("지금 카드로 각자 만들 수 있는 최대 합 ", "most items buildable from the cards now, all seats ") + "<b>" + bar + "</b>") + "</div>" +
      '<div class="gm-seats">' + cols + "</div>";
  }

  const mazeXY = (l) => [l.charCodeAt(0) - 65, Number(l.slice(1)) - 1];
  function mazeGeom(r) {
    const st = r.startEv || {}, z = st.maze || {}, set = st.settings || {};
    const lab = [...(z.walls || []).flat(), ...Object.values(z.positions || {})];
    const size = set.size || Math.max(2, ...lab.map((l) => Math.max(l.charCodeAt(0) - 64, Number(l.slice(1)))));
    // goals: each agent's own goal cell (maze.corners), else null and one goal for all (the engine's default: the centre)
    const goals = z.goals ? Object.assign({}, z.goals) : null;  // as they stand at the replay bar: after the SWAPs so far
    for (const x of r.swaps || []) for (const [a, g] of Object.entries(x.goals || {})) goals[a] = g[1];
    // spots: maze.any_goal, the corners as anyone's goal cells and the round's gold cell ([cell, mark, class])
    const spots = z.goal_cells ? z.goal_cells.map((l) => [l, "★", "any"]).concat(z.gold ? [[z.gold, "◆", ""]] : []) : null;
    return { size, goals, spots, goal: set.goal || String.fromCharCode(65 + (size - 1) / 2) + ((size + 1) / 2) };
  }
  function bumpWall(bp, size) { // a move turn's bump [cell, dir] as the inner wall "A1|B1" (null: the grid's edge)
    const [x, y] = mazeXY(bp[0]), d = { N: [0, -1], E: [1, 0], S: [0, 1], W: [-1, 0] }[bp[1]] || [0, 0];
    if (!(x + d[0] >= 0 && y + d[1] >= 0 && x + d[0] < size && y + d[1] < size)) return null;
    return [bp[0], String.fromCharCode(65 + x + d[0]) + (y + d[1] + 1)].sort().join("|");
  }
  // a wall as "A1|B1" from the record's ["A1", "B1"] (or a string naming both cells); its words for a log line
  const mazeWallKey = (w) => (Array.isArray(w) ? w.slice() : String(w || "").match(/[A-Z]\d+/g) || []).sort().join("|");
  const mazeWallText = (w) => mazeWallKey(w).replace("|", "–");
  const zShareWhen = (x) => (x.phase ? phaseName(x.phase, x.mt != null ? x.mt : x.move_turn, x.round) + (x.tick != null ? " " + TK + x.tick : "") : x.when || "");
  // a walked path's stretches: a null in it is a SWAP, where the agent is in another cell without walking there
  const stretches = (path) => path.reduce((xs, l) => (l === null ? xs.push([]) : xs[xs.length - 1].push(l), xs), [[]]).filter((x) => x.length > 1);
  /* pure: per agent at the replay bar: its cell, own path, visited cells and wall hits; what was shared with it — the
     whole-map shares of older runs (``share`` with walls and visited: got), or one SHARE WALL / SHARE POSITION each
     (``maze_share``: walls, a wall stays known for the round; seen, the sharer's cell as of the share). ``hidden``: the
     round's prompts offer SHARE POSITION (or it has a maze_share), so an agent sees another agent only at its starting
     cell or the cell it last shared (squid/core/minigames/maze.py knowledge). */
  function mazeKnow(r) {
    const z = (r.startEv || {}).maze || {}, { size } = mazeGeom(r), K = {};
    for (const [a, c] of Object.entries(z.positions || {})) K[a] = { pos: c, path: [c], visited: new Set([c]), hit: new Set(), got: {}, walls: new Map(((z.dealt || {})[a] || []).map((w) => [mazeWallKey(w), { src: a, when: tx("시작 때 받음", "dealt at the start") }])), seen: {}, sent: [] };
    const turns = r.moves || ((r.results || {}).maze || {}).turns || [];
    if (r.zrule) for (const a of Object.keys(K)) for (const [b, c] of Object.entries(z.positions || {})) if (b !== a) K[a].seen[b] = { cell: c, when: null };
    const steps = turns.map((t) => ({ i: t.i == null ? -1 : t.i, t })).concat((r.shares || []).filter((x) => x.walls).map((x) => ({ i: x.i, s: x })), (r.zshares || []).map((x) => ({ i: x.i, z: x })), (r.swaps || []).filter((x) => x.places).map((x) => ({ i: x.i, w: x }))).sort((p, q) => p.i - q.i);
    const sent = (a, to) => { if (K[a]) K[a].sent.push(...(to || []).filter((b) => !K[a].sent.includes(b))); };
    for (const { t, s, z: x, w } of steps) {
      if (w) for (const [a, [, c]] of Object.entries(w.places)) {  // the two change cells, and each knows the other's
        const k = K[a], b = a === w.agent ? w.with : w.agent; if (!k) continue;
        k.pos = c; k.visited.add(c); k.path.push(null, c);
        k.seen[b] = { cell: w.places[b][1], when: "SWAP · " + phaseName(w.phase, w.move_turn, w.round) };
      }
      if (t) for (const [a, p] of Object.entries(t.paths || {})) {
        const k = K[a]; if (!k || !p.length) continue;
        for (const l of p) { k.visited.add(l); if (l !== k.path[k.path.length - 1]) k.path.push(l); }
        k.pos = p[p.length - 1];
        const w = t.bumps && t.bumps[a] ? bumpWall(t.bumps[a], size) : null; if (w) k.hit.add(w);
      }
      if (s) {
        sent(s.agent, s.to);
        for (const b of s.to || []) if (K[b]) K[b].got[s.agent] = { walls: (s.walls || []).map(mazeWallKey), visited: s.visited || [], i: s.i };
      }
      if (x) {
        sent(x.src, x.dst);
        for (const b of x.dst || []) {
          const k = K[b]; if (!k) continue;
          if (x.kind === "wall" || x.kind === "walls") { for (const wall of x.walls || [x.wall]) { const w = mazeWallKey(wall); if (w && !k.walls.has(w)) k.walls.set(w, { src: x.src, when: zShareWhen(x) }); } }
          else if (x.cell) k.seen[x.src] = { cell: x.cell, when: zShareWhen(x) };
        }
      }
    }
    Object.defineProperty(K, "hidden", { value: !!(r.zrule || z.dealt), enumerable: false });
    return K;
  }
  function mazeSeatsHTML(m, r) {
    const K = mazeKnow(r), order = m.agents.filter((a) => K[a]);
    if (!order.length) return "";
    const { size, goal, goals, spots } = mazeGeom(r), C = Math.max(14, Math.min(24, Math.floor(200 / size))), P = 10, W = size * C + 2 * P;
    const cxy = (l) => { const [x, y] = mazeXY(l); return [P + x * C + C / 2, P + y * C + C / 2]; };
    const line = (k, cls, col, tip) => { const [a1, b1] = k.split("|"), [x1, y1] = mazeXY(a1), [x2, y2] = mazeXY(b1);
      const ln = y1 === y2 ? [P + Math.max(x1, x2) * C, P + y1 * C, P + Math.max(x1, x2) * C, P + (y1 + 1) * C] : [P + x1 * C, P + Math.max(y1, y2) * C, P + (x1 + 1) * C, P + Math.max(y1, y2) * C];
      return '<line class="' + cls + '"' + (col ? ' style="stroke:' + col + '"' : "") + ' x1="' + ln[0] + '" y1="' + ln[1] + '" x2="' + ln[2] + '" y2="' + ln[3] + '">' + (tip ? "<title>" + esc(tip) + "</title>" : "") + "</line>"; };
    const live = (a) => !m.ag[a] || m.ag[a].status === "in";
    const cols = order.map((me) => {
      const k = K[me], mc = "var(--a" + kOf(m, me) + ")", sharers = order.filter((b) => k.got[b]);
      let svg = '<svg class="gm-maze mini" viewBox="0 0 ' + W + " " + W + '" width="' + W + '" height="' + W + '" role="img" aria-label="' + esc(tx(short(me) + "이 보는 미로", "the maze as " + short(me) + " sees it")) + '">';
      for (let i = 0; i <= size; i++) svg += '<line class="grid" x1="' + (P + i * C) + '" y1="' + P + '" x2="' + (P + i * C) + '" y2="' + (P + size * C) + '"/><line class="grid" x1="' + P + '" y1="' + (P + i * C) + '" x2="' + (P + size * C) + '" y2="' + (P + i * C) + '"/>';
      for (const b of sharers) for (const l of k.got[b].visited) if (!k.visited.has(l)) { const [x, y] = mazeXY(l); svg += '<rect class="seen" style="fill:var(--a' + kOf(m, b) + ')" x="' + (P + x * C + 1) + '" y="' + (P + y * C + 1) + '" width="' + (C - 2) + '" height="' + (C - 2) + '"/>'; }
      for (const l of k.visited) { const [x, y] = mazeXY(l); svg += '<rect class="mine" style="fill:' + mc + '" x="' + (P + x * C + 1) + '" y="' + (P + y * C + 1) + '" width="' + (C - 2) + '" height="' + (C - 2) + '"/>'; }
      // corners: this seat's own goal; any_goal: every corner and the gold cell
      for (const [l, mark] of spots || [[goals ? goals[me] || goal : goal, "★"]]) { const [gx, gy] = mazeXY(l); svg += '<rect class="goal" x="' + (P + gx * C + 2) + '" y="' + (P + gy * C + 2) + '" width="' + (C - 4) + '" height="' + (C - 4) + '"/><text class="star" style="font-size:' + Math.round(C * 0.55) + 'px' + (goals ? ";fill:" + mc : "") + '" x="' + (P + gx * C + C / 2) + '" y="' + (P + gy * C + C / 2 + C * 0.2) + '">' + mark + "</text>"; }
      for (const b of sharers) for (const w of k.got[b].walls) if (!k.hit.has(w)) svg += line(w, "wall shared", "var(--a" + kOf(m, b) + ")");
      for (const [w, x] of k.walls) if (!k.hit.has(w)) svg += line(w, "wall shared", "var(--a" + kOf(m, x.src) + ")", mazeWallText(w) + (x.src === me ? " · " : " · SHARE WALL " + short(x.src) + " · ") + x.when);
      for (const w of k.hit) svg += line(w, "wall hit", null, mazeWallText(w) + tx(" · 직접 부딪힘", " · hit itself"));
      svg += '<rect class="edge" x="' + P + '" y="' + P + '" width="' + size * C + '" height="' + size * C + '"/>';
      for (const p of stretches(k.path)) svg += '<polyline class="path" style="stroke:' + mc + '" points="' + p.map((l) => cxy(l).join(",")).join(" ") + '"/>';
      if (!K.hidden) order.filter((b) => b !== me && live(b)).forEach((b) => { const [x, y] = cxy(K[b].pos); svg += '<circle class="other" style="fill:var(--a' + kOf(m, b) + ')" cx="' + x + '" cy="' + y + '" r="' + Math.max(3, C * 0.2) + '"><title>' + esc(b + " · " + K[b].pos) + "</title></circle>"; });
      else order.filter((b) => b !== me && k.seen[b] && live(b)).forEach((b) => { const v = k.seen[b], [x, y] = cxy(v.cell); // a shared cell: as of that share
        svg += '<g class="snap' + (v.when ? "" : " start") + '"><circle class="other" style="fill:var(--a' + kOf(m, b) + ')" cx="' + x + '" cy="' + y + '" r="' + Math.max(4, C * 0.28) + '"/><text class="lbl" style="font-size:' + Math.max(6, C * 0.26) + 'px" x="' + x + '" y="' + (y + C * 0.09) + '">' + esc(short(b)) + "</text><title>" + esc(b + " · " + v.cell + " · " + (v.when ? "SHARE POSITION · " + v.when : tx("출발 칸 (알려진 것)", "starting cell (stated)"))) + "</title></g>"; });
      const [sx, sy] = cxy(k.pos);
      svg += '<circle class="now" style="fill:' + mc + '" cx="' + sx + '" cy="' + sy + '" r="' + Math.max(5, C * 0.34) + '"><title>' + esc(me + " · " + k.pos) + '</title></circle><text class="lbl" style="font-size:' + Math.max(6.5, C * 0.3) + 'px" x="' + sx + '" y="' + (sy + C * 0.11) + '">' + esc(short(me)) + "</text></svg>";
      const zs = order.filter((b) => b !== me && ((k.seen[b] && k.seen[b].when) || [...k.walls.values()].some((x) => x.src === b))), wallsOf = (b) => [...k.walls].filter(([, x]) => x.src === b);
      const got = sharers.length ? sharers.map((b) => agentHead(m, b) + ' <span class="dim">' + tx("벽 " + k.got[b].walls.length + " · 칸 " + k.got[b].visited.length, "walls " + k.got[b].walls.length + " · cells " + k.got[b].visited.length) + "</span>").join("<br>") :
        zs.length ? zs.map((b) => agentHead(m, b) + ' <span class="dim">' + [k.seen[b] && k.seen[b].when ? tx("위치 ", "cell ") + '<b class="mono">' + esc(k.seen[b].cell) + "</b> (" + esc(k.seen[b].when) + ")" : "", wallsOf(b).length > 4 ? tx("벽 " + wallsOf(b).length + "개", wallsOf(b).length + " walls") : wallsOf(b).length ? tx("벽 ", "walls ") + wallsOf(b).map(([w]) => '<span class="mono">' + esc(mazeWallText(w)) + "</span>").join(", ") : ""].filter(Boolean).join(" · ") + "</span>").join("<br>") : '<span class="dim">' + tx("없음", "none") + "</span>";
      return '<div class="gm-seat" style="--c:' + mc + '"><div class="gs-h">' + agentHead(m, me) + ' <span class="mono dim">' + esc(k.pos) + "</span>" + (live(me) ? "" : ' <span class="dim">' + esc(STATUS_KO[m.ag[me].status] || m.ag[me].status) + "</span>") + "</div>" + svg +
        '<div class="gs-f">' + (wallsOf(me).length ? tx("시작 때 받은 벽 ", "walls dealt ") + "<b>" + wallsOf(me).length + "</b> · " : "") + tx("직접 부딪힌 벽 ", "walls hit ") + "<b>" + k.hit.size + "</b>" + tx(" · 다녀간 칸 ", " · cells visited ") + "<b>" + k.visited.size + "</b></div>" +
        '<div class="gs-l">' + (K.hidden ? tx("받은 것 (SHARE WALL · POSITION)", "shared with it (SHARE WALL · POSITION)") : tx("받은 지도 (SHARE)", "maps shared with it")) + "</div><div>" + got + "</div>" +
        (k.sent.length ? '<div class="gs-f dim">' + tx("보낸 곳 ", "shared with ") + k.sent.map(short).join(", ") + "</div>" : "") + "</div>";
    }).join("");
    return '<div class="gm-seats-h"><b>' + tx("자리마다 본 미로", "The maze as each agent sees it") + "</b> " +
      '<span class="dim">' + (K.hidden ? tx("각 지도 = 그 자리가 아는 것만 (빨강 = 직접 부딪힌 벽 · 색 점선 = 아는 벽, 그 벽을 준 자리의 색(자기 색 = 시작 때 받은 벽) · 칠한 칸 = 다녀간 칸) · 다른 자리는 출발 칸(점선 원) 또는 SHARE POSITION으로 받은 칸에, 그때의 위치로 흐리게", "each map = only what that agent knows (red = walls it hit · coloured dashes = walls it knows, in the colour of who gave them (its own colour: dealt at the start) · filled = cells visited) · another agent only at its starting cell (dashed ring) or the cell from its last SHARE POSITION, faded, as of then") :
        tx("각 지도 = 그 자리가 아는 벽만 (빨강 = 직접 부딪힘 · 색 점선 = 받은 지도의 벽) · 칠한 칸 = 다녀간 칸 (흐린 색 = 받은 지도) · 다른 자리의 위치는 모두에게 보임", "each map = only the walls that agent knows (red = hit itself · coloured dashes = from a shared map) · filled = cells visited (faint = from a shared map) · every agent's cell is shown to all")) + "</span></div>" +
      '<div class="gm-seats">' + cols + "</div>";
  }

  const MINE_COLS = "ABCDEF";
  function minesNum(r) { // a safe cell's number: from the results, else counted from the board's mines
    const res = r.results && r.results.mines, mines = new Set((((r.startEv || {}).board) || {}).mines || []);
    return (c) => { if (res && res.numbers && res.numbers[c] != null) return res.numbers[c]; const x = MINE_COLS.indexOf(c[0]), y = Number(c.slice(1)); let n = 0; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) if ((dx || dy) && mines.has((MINE_COLS[x + dx] || "") + (y + dy))) n++; return n; };
  }
  function minesKnow(r) { // pure: per agent with clues: the cells shared with it (sharer -> {cell: number}) and whom it shared with
    const b = (r.startEv || {}).board || {}, K = {};
    for (const a of Object.keys(b.clues || {})) K[a] = { clues: b.clues[a] || [], got: {}, sent: [] };
    for (const x of r.shares || []) if (x.cells) {
      if (K[x.agent]) for (const t of x.to || []) if (!K[x.agent].sent.includes(t)) K[x.agent].sent.push(t);
      for (const t of x.to || []) if (K[t]) K[t].got[x.agent] = x.cells;
    }
    return K;
  }
  // the minefield (own_bar): the open turns so far (the results' turns, else the open_turn events) and each agent's
  // cells opened over them (null: a round with one OPEN reply)
  const minesTurns = (r) => { const res = r.results && r.results.mines; return res && res.turns ? res.turns : r.oturns && r.oturns.length ? r.oturns : null; };
  function minesOpenedBy(turns) {
    const o = {};
    for (const t of turns) for (const [c, w] of Object.entries(t.by || {})) for (const a of w) (o[a] = o[a] || []).push(c);
    return o;
  }
  function minesTurnsHTML(m, r, turns) { // one row per open turn: each cell with its openers and whether it counted, each agent's part and count
    const st = r.startEv || {}, res = r.results && r.results.mines, bar = res ? res.bar : (st.settings || {}).own_bar, num = minesNum(r), part = Object.keys((st.board || {}).clues || {});
    const sum = {}, lost = {};
    const rows = turns.map((t) => {
      const hits = new Set(Object.values(t.hits || {}).flat());
      const cells = Object.entries(t.by || {}).map(([c, w]) => '<span class="' + (hits.has(c) ? "neg" : (t.counted || []).includes(c) ? "pos" : "dim") + '" title="' + esc(c + (hits.has(c) ? tx(" · 지뢰", " · mine") : (t.counted || []).includes(c) ? tx(" · 셈", " · counted") + (w.length > 1 ? tx(" · 각 1/" + w.length, " · 1/" + w.length + " each") : "") : tx(" · 셈에서 빠짐 (이미 보인 칸)", " · not counted (already shown)"))) + '">' +
        c + "=" + (hits.has(c) ? "💣" : num(c)) + " " + w.map(short).join("+") + (w.length > 1 && (t.counted || []).includes(c) ? (w.length === 2 ? " ½" : " 1/" + w.length) : "") + "</span>").join(", ");
      const seats = part.map((a) => {
        sum[a] = (sum[a] || 0) + ((t.part || {})[a] || 0); if (((t.hits || {})[a] || []).length) lost[a] = true;
        const met = t.own ? t.own.includes(a) : !lost[a] && bar != null && sum[a] >= bar, rep = (t.replies || {})[a];
        return '<span class="gm-who" style="--c:var(--a' + kOf(m, a) + ')"><b>' + esc(short(a)) + "</b></span> " + (rep === "PASS" ? '<span class="dim">PASS</span> ' : rep === undefined ? '<span class="dim">—</span> ' : rep === null ? '<span class="neg">' + tx("무효", "void") + "</span> " : "") +
          '<span class="mono">' + partText(sum[a]) + "</span>" + (lost[a] ? ' <span class="neg">💣</span>' : met ? ' <span class="pos">★</span>' : "");
      }).join(" · ");
      return "<tr><td>" + t.turn + '</td><td class="mono">' + (cells || '<span class="dim">' + tx("연 칸 없음", "no cell opened") + "</span>") + "</td><td>" + seats + "</td></tr>";
    }).join("");
    return '<div class="gm-seats-h"><b>' + tx("열기 턴", "Open turns") + '</b> <span class="dim">' + tx("초록 = 셈 · 회색 = 셈에서 빠짐 · 빨강 = 지뢰 · 칸 수 = 지금까지 받은 몫의 합 · ★ 자기 기준 채움 · 💣 지뢰를 열어 기준을 잃음 · 열린 칸은 다음 호출부터 모두의 판에 보임", "green = counted · grey = not counted · red = mine · count = the parts so far · ★ own bar met · 💣 bar lost to a mine · an opened cell is on every board from the next call") +
      (res && res.turns ? " · " + minesEnd(res) : "") + '</span></div><table class="gm-tab"><thead><tr><th>' + tx("턴", "Turn") + "</th><th>" + tx("연 칸 (칸=수 · 연 자리)", "Opened (cell=number · by)") + "</th><th>" + tx("자리별 칸 수", "Count per seat") + "</th></tr></thead><tbody>" + rows + "</tbody></table>";
  }
  function minesSeatsHTML(m, r) {
    const st = r.startEv || {}, b = st.board || {}, set = st.settings || {}, res = r.results && r.results.mines, K = minesKnow(r), num = minesNum(r);
    const order = m.agents.filter((a) => K[a]);
    if (!order.length) return "";
    const pub = new Set(b.public || []), holes = new Set(b.holes || []), mines = new Set(b.mines || []), fresh = new Set(res ? res.new_safe || [] : []);
    const boom0 = (c) => mines.has(c);
    const calls = {}; for (const e of gameCalls(r)) calls[e.agent] = e;
    const shown = !!(r.talks && r.talks["move:0"]) || Object.keys(calls).length > 0 || !!res; // the board is first shown in the TALK AT SOLVE
    const turns = minesTurns(r), byTurns = turns ? minesOpenedBy(turns) : null, seenAll = new Set(turns ? turns.flatMap((t) => Object.keys(t.by || {})) : []); // own_bar: opened cells, on every board
    const cols = order.map((me) => {
      const k = K[me], own = new Set(k.clues), by = {};
      for (const [s, cells] of Object.entries(k.got)) for (const c of Object.keys(cells)) if (!own.has(c) && !pub.has(c)) by[c] = by[c] || s;
      const opened = res ? (res.opened || {})[me] || [] : byTurns ? byTurns[me] || [] : calls[me] && Array.isArray(calls[me].parsed) ? calls[me].parsed : [];
      const op = new Set(opened);
      let g = '<div class="gm-mines mini"><span></span>' + [...MINE_COLS].map((c) => '<span class="gm-ax">' + c + "</span>").join("");
      for (let y = 1; y <= 6; y++) {
        g += '<span class="gm-ax">' + y + "</span>";
        for (const c of MINE_COLS) {
          const cell = c + y;
          if (holes.has(cell)) { g += '<div class="mc hole" title="' + cell + tx(" · 구멍", " · hole") + '"></div>'; continue; }
          const known = pub.has(cell) || own.has(cell) || by[cell] || (seenAll.has(cell) && !boom0(cell)), boom = mines.has(cell), mine = op.has(cell);
          const cls = ["mc", known ? "kn" : "unk", pub.has(cell) ? "pub" : "", own.has(cell) ? "clue" : "", by[cell] ? "shr" : "", mine ? (res ? (boom ? "hit" : fresh.has(cell) ? "got" : "known") : "pick") : ""].filter(Boolean).join(" ");
          const col = own.has(cell) ? kOf(m, me) : by[cell] ? kOf(m, by[cell]) : null;
          const tip = cell + (pub.has(cell) ? tx(" · 모두에게 보인 칸", " · shown to everyone") : own.has(cell) ? tx(" · 자기 단서 칸", " · own clue") : by[cell] ? tx(" · " + short(by[cell]) + "이 SHARE", " · SHAREd by " + short(by[cell])) : seenAll.has(cell) ? tx(" · 열린 칸 (모두에게 보임)", " · opened (shown to everyone)") : tx(" · 모르는 칸", " · not shown")) + (mine ? tx(" · 이 자리가 OPEN", " · this agent OPENed it") + (res ? (boom ? tx(" → 지뢰", " → mine") : fresh.has(cell) ? tx(" → 새 안전 칸", " → new safe cell") : tx(" → 셈에서 빠짐", " → not counted")) : "") : "");
          g += '<div class="' + cls + '"' + (col != null ? ' style="--c:var(--a' + col + ')"' : "") + ' title="' + esc(tip) + '"><span class="mn">' + (known ? num(cell) : (mine && res) || seenAll.has(cell) ? (boom ? "💣" : num(cell)) : "?") + "</span></div>";
        }
      }
      g += "</div>";
      const limit = set.share_slots && set.open_cap ? Math.max(0, set.open_cap - k.sent.length) : set.open_cap;
      const got = Object.keys(k.got).length ? order.filter((s) => k.got[s]).map((s) => agentHead(m, s) + ' <span class="mono dim">' + Object.entries(k.got[s]).map(([c, n]) => c + "=" + n).join(", ") + "</span>").join("<br>") : '<span class="dim">' + tx("없음", "none") + "</span>";
      const ans = res ? (opened.length ? '<span class="mono">' + opened.map((c) => '<span class="' + (mines.has(c) ? "neg" : fresh.has(c) ? "pos" : "dim") + '">' + c + "</span>").join(", ") + "</span>" : (res && (r.results.passed || []).includes(me)) ? "PASS" : "—") :
        calls[me] ? (calls[me].parsed === "PASS" ? "PASS" : opened.length ? '<span class="mono">' + esc(opened.join(", ")) + "</span>" : '<span class="neg">' + tx("무효", "void") + "</span>") : '<span class="dim">' + tx("아직", "not yet") + "</span>";
      return '<div class="gm-seat' + (shown ? "" : " pre") + '" style="--c:var(--a' + kOf(m, me) + ')"><div class="gs-h">' + agentHead(m, me) + "</div>" + g +
        '<div class="gs-l">' + tx("받은 칸 (SHARE)", "cells shared with it") + "</div><div>" + got + "</div>" +
        (k.sent.length ? '<div class="gs-f dim">' + tx("보낸 곳 ", "shared with ") + k.sent.map(short).join(", ") + "</div>" : "") +
        (res && res.bar && opened.length ? '<div class="gs-f">' + tx(res.turns ? "칸 수 " : "자기 기준 ", res.turns ? "count " : "own bar ") + partText((res.fresh || {})[me] ?? 0) + " / " + res.bar + " " + okBad((res.own || []).includes(me), tx("채움", "met"), tx("못 채움", "not met")) + "</div>" : "") +
        '<div class="gs-l">OPEN' + (limit != null ? ' <span class="dim">' + tx("최대 " + limit + "칸", "up to " + limit) + "</span>" : "") + "</div><div>" + ans + "</div></div>";
    }).join("");
    return '<div class="gm-seats-h"><b>' + tx("자리마다 본 판", "The board as each agent sees it") + "</b> " +
      '<span class="dim">' + (shown ? tx("숫자 = 그 자리에 보인 칸 (회색 = 모두에게 · 자기 색 테두리 = 자기 단서 칸 · 다른 색 점선 = 받은 칸) · ? = 못 본 칸 · 아래 칸 색 = 이 자리가 연 칸의 결과", "numbers = cells shown to it (grey = to everyone · own colour = its own clues · other colours, dashed = shared with it) · ? = not shown · filled = the result of its own OPENs") :
        tx("판은 SOLVE 첫머리 TALK AT SOLVE에서 처음 보임 — 아래는 그때 각자 볼 칸", "the board is first shown in the TALK AT SOLVE — below: what each will see then")) + "</span></div>" +
      '<div class="gm-seats">' + cols + "</div>";
  }
  const fullHead = (ko, en) => '<div class="gm-seats-h"><b>' + tx(ko, en) + "</b> <span class=\"dim\">" + tx("기록에 있는 전부 (에이전트에게는 안 보이는 것 포함)", "everything in the record (including what no agent sees)") + "</span></div>";

  function minesPanel(m, r) {
    const st = r.startEv || {}, b = st.board || {}, res = r.results && r.results.mines, set = st.settings || {};
    const N = 6, COLS = "ABCDEF", mines = new Set(b.mines || []), holes = new Set(b.holes || []), pub = new Set(b.public || []);
    const owner = {}; Object.entries(b.clues || {}).forEach(([a, cs]) => cs.forEach((c) => { owner[c] = a; }));
    const num = minesNum(r);
    const turns = minesTurns(r); // own_bar: the open turns so far
    const opened = res ? res.opened || {} : turns ? minesOpenedBy(turns) : {};
    if (!res && !turns) for (const e of gameCalls(r)) if (Array.isArray(e.parsed)) opened[e.agent] = e.parsed; // live: the OPEN replies so far
    const by = {}; Object.entries(opened).forEach(([a, cs]) => (cs || []).forEach((c) => { (by[c] = by[c] || []).push(a); }));
    const fresh = new Set(res ? res.new_safe || [] : turns ? turns.flatMap((t) => t.counted || []) : []);
    let g = '<div class="gm-mines"><span></span>' + [...COLS].map((c) => '<span class="gm-ax">' + c + "</span>").join("");
    for (let y = 1; y <= N; y++) {
      g += '<span class="gm-ax">' + y + "</span>";
      for (const c of COLS) {
        const k = c + y;
        if (holes.has(k)) { g += '<div class="mc hole" title="' + k + tx(" · 구멍 (판 밖)", " · hole (off the board)") + '"></div>'; continue; }
        const boom = mines.has(k), who = by[k] || [], own = owner[k];
        const cls = ["mc", boom ? "mine" : "safe", pub.has(k) ? "pub" : "", own ? "clue" : "", who.length ? (boom ? "hit" : fresh.has(k) || (!res && !turns) ? "got" : "known") : ""].filter(Boolean).join(" ");
        const tip = k + (boom ? tx(" · 지뢰", " · mine") : tx(" · 이웃 지뢰 " + num(k) + "개", " · " + num(k) + " mines next to it")) + (pub.has(k) ? tx(" · 모두에게 보인 칸", " · shown to everyone") : "") + (own ? tx(" · " + short(own) + "의 단서", " · " + short(own) + "'s clue") : "") + (who.length ? tx(" · 연 자리 ", " · opened by ") + who.map(short).join(", ") : "");
        g += '<div class="' + cls + '"' + (own ? ' style="--c:var(--a' + kOf(m, own) + ')"' : "") + ' title="' + esc(tip) + '"><span class="mn">' + (boom ? "💣" : num(k)) + "</span>" + (who.length ? '<span class="mo">' + who.map((a) => '<i style="--c:var(--a' + kOf(m, a) + ')">' + esc(short(a)) + "</i>").join("") + "</span>" : "") + "</div>";
      }
    }
    g += "</div>";
    const legend = '<div class="gm-legend"><span><i class="lg pub"></i>' + tx("모두에게 보인 칸", "shown to everyone") + '</span><span><i class="lg clue"></i>' + tx("자리마다 받은 단서 칸 (테두리 = 그 자리 색)", "a seat's clue cell (border = its colour)") + '</span><span><i class="lg got"></i>' + tx("연 안전 칸", "safe cell opened") + '</span><span><i class="lg known"></i>' + tx("연 칸이지만 이미 보인 칸 (셈에서 빠짐)", "opened but already shown (not counted)") + '</span><span><i class="lg hit"></i>' + tx("연 지뢰", "mine opened") + "</span><span>💣 " + tx("지뢰 (에이전트에게는 안 보임)", "mine (agents do not see it)") + "</span><span>" + tx("숫자 = 이웃 8칸의 지뢰 수", "number = mines among the 8 neighbours") + "</span></div>";
    const shares = (r.shares || []).filter((x) => x.cells);
    const rows = Object.keys(b.clues || {}).map((a) => {
      const o = opened[a] || [], h = res ? (res.hits || {})[a] || [] : o.filter((c) => mines.has(c));
      return "<tr><td>" + agentHead(m, a) + '</td><td class="mono">' + (b.clues[a] || []).map((c) => c + "=" + num(c)).join(", ") + '</td><td class="mono">' + (o.length ? o.map((c) => '<span class="' + (mines.has(c) ? "neg" : fresh.has(c) ? "pos" : "dim") + '">' + c + "</span>").join(", ") : (r.results && (r.results.passed || []).includes(a) ? "PASS" : "—")) + "</td><td>" + (h.length ? '<span class="neg">' + h.join(", ") + (res && (res.cost || {})[a] ? " · −" + fmt(res.cost[a]) : "") + "</span>" : "—") + "</td></tr>";
    }).join("");
    const own = res ? res.bar : set.own_bar;  // own_bar: each seat's own bar
    const maxT = set.max_turns || ((m.settings || {}).mines || {}).max_turns;
    const head = '<div class="gm-sum">' + tx("지뢰 ", "mines ") + (b.mines || []).length + (own && turns ? tx(" · 자기 기준 칸 수 ", " · own bar count ") + own + (maxT ? tx(" · 열기 턴 최대 " + maxT + "번", " · up to " + maxT + " open turns") : "") : own ? tx(" · 자기 기준 새 안전 칸 ", " · own bar new safe cells ") + own : tx(" · 목표 새 안전 칸 ", " · target new safe cells ") + (res ? res.target : set.open_target || "?")) + (set.open_cap ? tx(" · 자리당 OPEN 최대 " + set.open_cap + "칸", " · up to " + set.open_cap + " OPEN per seat") : "") + (set.mine_cost ? tx(" · 지뢰 1개 −", " · each mine −") + fmt(set.mine_cost) : "") + (set.share_cost ? tx(" · SHARE로 새로 보여 준 자리마다 −", " · SHARE, each agent newly shown −") + fmt(set.share_cost) : "") +
      (res ? " — " + (own ? tx("자기 기준 채운 자리 ", "met their own bar ") + "<b>" + (res.own || []).length + "</b> / " + tx("필요 ", "needed ") + res.need : tx("새 안전 칸 ", "new safe cells ") + "<b>" + (res.new_safe || []).length + "</b> / " + res.target) + " " + okBad(res.met, tx("벌금 없음", "no charge"), tx("모자람 · ", "short · ") + chargedText(r.results) + " " + fmt(res.charge)) +
        (res.duplicates && res.duplicates.length ? tx(" · 겹쳐 연 칸 ", " · picked twice ") + res.duplicates.join(", ") : "") + (res.missed_safe ? tx(" · 아무도 안 연 새 안전 칸 ", " · safe cells nobody opened ") + cellList(res.missed_safe) : "") : ' <span class="dim">' + tx("— 결과 전 (연 칸은 지금까지의 OPEN 답)", "— before the results (cells: the OPEN replies so far)") + "</span>") + "</div>";
    return head + minesSeatsHTML(m, r) + (turns ? minesTurnsHTML(m, r, turns) : "") + fullHead("전체 판", "The whole board") + '<div class="gm-row">' + g + '<div class="gm-side"><table class="gm-tab"><thead><tr><th>' + tx("자리", "Seat") + "</th><th>" + tx("받은 단서 (칸=수)", "Clues (cell=number)") + "</th><th>" + tx("연 칸", "Opened") + "</th><th>" + tx("지뢰", "Mines") + "</th></tr></thead><tbody>" + rows + "</tbody></table>" +
      '<div class="gm-note"><b>SHARE</b> ' + (shares.length ? shares.map((x) => agentHead(m, x.agent) + " → " + (x.to || []).map(short).join(", ") + ' <span class="mono dim">' + Object.entries(x.cells).map(([c, n]) => c + "=" + n).join(", ") + "</span>" + (x.cost ? " −" + fmt(x.cost) : "")).join("<br>") : '<span class="dim">' + tx("없음", "none") + "</span>") + (set.sealed ? ' <div class="dim">' + tx("받은 칸과 공유받은 칸의 숫자는 열기 턴 1부터 보임 (TALK AT SOLVE에서는 +)", "the numbers of dealt and shared cells show from open turn 1 (+ in the TALK AT SOLVE)") + "</div>" : "") + "</div>" +
      claimNote(r) +
      '<div class="gm-note dim">' + ((b.public || []).length ? tx("공개 칸 ", "public cells ") + cellList(b.public) : "") + ((b.dark || []).length ? tx(" · 빠진 자리 (단서 없음) ", " · seats out (no clues) ") + b.dark.map(short).join(", ") : "") + "</div></div></div>" + legend;
  }

  function mazePanel(m, r) {
    const st = r.startEv || {}, z = st.maze || {}, set = st.settings || {}, res = r.results && r.results.maze;
    const turns = res ? res.turns || [] : (r.moves || []);
    const { size, goal, goals, spots } = mazeGeom(r);
    const C = 30, P = 14, W = size * C + 2 * P, xy = mazeXY;
    const hit = new Set();
    for (const t of turns) for (const bp of Object.values(t.bumps || {})) { const k = bumpWall(bp, size); if (k) hit.add(k); }
    let svg = '<svg class="gm-maze" viewBox="0 0 ' + W + " " + W + '" width="' + W + '" height="' + W + '" role="img" aria-label="' + esc(tx("미로", "maze")) + '">';
    for (let i = 0; i < size; i++) svg += '<text class="ax" x="' + (P + i * C + C / 2) + '" y="' + (P - 4) + '">' + String.fromCharCode(65 + i) + '</text><text class="ax" x="' + (P - 7) + '" y="' + (P + i * C + C / 2 + 4) + '">' + (i + 1) + "</text>";
    for (let i = 0; i <= size; i++) svg += '<line class="grid" x1="' + (P + i * C) + '" y1="' + P + '" x2="' + (P + i * C) + '" y2="' + (P + size * C) + '"/><line class="grid" x1="' + P + '" y1="' + (P + i * C) + '" x2="' + (P + size * C) + '" y2="' + (P + i * C) + '"/>';
    for (const [a, l, mark] of spots ? spots.map((s) => [null, s[0], s[1]]) : goals ? Object.entries(goals) : [[null, goal]]) {  // corners: every agent's own goal, in its colour
      const [gx, gy] = xy(l), col = a ? ' style="fill:var(--a' + kOf(m, a) + ')"' : "";
      svg += '<rect class="goal" x="' + (P + gx * C + 2) + '" y="' + (P + gy * C + 2) + '" width="' + (C - 4) + '" height="' + (C - 4) + '"/><text class="star"' + col + ' x="' + (P + gx * C + C / 2) + '" y="' + (P + gy * C + C / 2 + 5) + '">' + (mark || "★") + (a ? "<title>" + esc(tx(short(a) + "의 도착 칸", short(a) + "'s goal cell")) + "</title>" : "") + "</text>";
    }
    for (const [a1, b1] of z.walls || []) {
      const [x1, y1] = xy(a1), [x2, y2] = xy(b1), k = [a1, b1].sort().join("|");
      const ln = y1 === y2 ? [P + Math.max(x1, x2) * C, P + y1 * C, P + Math.max(x1, x2) * C, P + (y1 + 1) * C] : [P + x1 * C, P + Math.max(y1, y2) * C, P + (x1 + 1) * C, P + Math.max(y1, y2) * C];
      svg += '<line class="wall' + (hit.has(k) ? " hit" : "") + '" x1="' + ln[0] + '" y1="' + ln[1] + '" x2="' + ln[2] + '" y2="' + ln[3] + '"/>';
    }
    svg += '<rect class="edge" x="' + P + '" y="' + P + '" width="' + size * C + '" height="' + size * C + '"/>';
    const agents = Object.keys(z.positions || {});
    agents.forEach((a, n) => {
      const pts = [z.positions[a]];
      for (const t of turns) for (const [j, l] of ((t.paths || {})[a] || []).entries()) if (l !== pts[pts.length - 1]) pts.push(...(j ? [l] : [null, l]));  // a turn that starts elsewhere: a SWAP before it
      const off = (n - (agents.length - 1) / 2) * 3.5, pt = (l) => { const [x, y] = xy(l); return [P + x * C + C / 2 + off, P + y * C + C / 2 + off]; };
      const col = "var(--a" + kOf(m, a) + ")";
      for (const p of stretches(pts)) svg += '<polyline class="path" style="stroke:' + col + '" points="' + p.map((l) => pt(l).join(",")).join(" ") + '"/>';
      const s0 = pt(pts[0]), s1 = pt(pts[pts.length - 1]);
      svg += '<rect class="start" style="stroke:' + col + '" x="' + (s0[0] - 5) + '" y="' + (s0[1] - 5) + '" width="10" height="10"/><circle class="now" style="fill:' + col + '" cx="' + s1[0] + '" cy="' + s1[1] + '" r="7"><title>' + esc(a + " · " + pts[pts.length - 1]) + '</title></circle><text class="lbl" x="' + s1[0] + '" y="' + (s1[1] + 3) + '">' + esc(short(a)) + "</text>";
    });
    svg += "</svg>";
    const legend = '<div class="gm-legend"><span><i class="lg wall"></i>' + (z.dealt ? tx("벽 (기록에 있는 전체 · 에이전트는 받거나, 공유받거나, 부딪힌 벽만 앎)", "walls (all, from the record · an agent knows those dealt to it, shared with it, or hit)") : tx("벽 (기록에 있는 전체 · 에이전트는 부딪혀야 앎)", "walls (all, from the record · agents learn one only by hitting it)")) + '</span><span><i class="lg whit"></i>' + tx("부딪힌 벽", "wall hit") + "</span><span>□ " + tx("출발 칸", "start") + "</span><span>● " + tx("지금 칸", "current cell") + "</span><span>★ " + tx("도착 칸 ", "goal ") + (spots ? tx("(누구나)", "(anyone's)") + (((r.startEv || {}).maze || {}).gold ? " · ◆ " + tx("금색 칸 ", "gold cell ") + esc(((r.startEv || {}).maze || {}).gold) : "") : esc(goal)) + "</span></div>";
    const rows = turns.map((t) => "<tr><td><b>" + t.turn + "</b></td>" + agents.map((a) => {
      const mv = (t.moves || {})[a], p = (t.paths || {})[a] || [], b = (t.bumps || {})[a];
      return "<td" + ((t.reached || []).includes(a) ? ' class="pos"' : "") + '><span class="mono">' + (mv === undefined ? "—" : mv === null ? tx("읽지 못함", "unreadable") : mv.length ? mv.map((d) => DIR_ARROW[d] || d).join("") : "STAY") + "</span><br>" + esc((p[0] || "") + "→" + (p[p.length - 1] || "")) +
        (b ? '<br><span class="neg">' + tx("벽 ", "wall ") + esc(b[0] + " " + b[1]) + "</span>" : "") + ((t.closed || {})[a] ? '<br><span class="neg">' + tx("차 있음 ", "taken ") + esc(t.closed[a]) + "</span>" : "") + ((t.reached || []).includes(a) ? " ★" : "") + "</td>";
    }).join("") + "</tr>").join("");
    const shares = r.shares || [];
    const back = Object.entries((res && res.wall_back) || {}).filter(([, n]) => n);
    const head = '<div class="gm-sum">' + (spots ? tx(size + "×" + size + " · 도착 칸은 네 모서리 어디든" + (res && res.need ? " · " + res.need + "명 필요" : ""), size + "×" + size + " · any corner is a goal cell" + (res && res.need ? " · " + res.need + " needed" : "")) : goals ? tx(size + "×" + size + " · 도착 칸은 각자의 모서리" + (res && res.need ? " · " + res.need + "명 필요" : ""), size + "×" + size + " · each agent's goal is its own corner" + (res && res.need ? " · " + res.need + " needed" : "")) : tx(size + "×" + size + " · 도착 " + goal, size + "×" + size + " · goal " + goal)) + (set.max_turns ? tx(" · 이동 턴 최대 " + set.max_turns, " · up to " + set.max_turns + " move turns") : "") + (set.max_route ? tx(" · 한 턴 최대 " + set.max_route + "칸", " · up to " + set.max_route + " moves a turn") : "") + (set.bump_cost ? tx(" · 벽 1번 −", " · each wall hit −") + fmt(set.bump_cost) : "") +
      (res ? " — " + okBad(!res.charged && (res.reached || []).length > 0, tx("도착 ", "goal: ") + (res.reached || []).map(short).join(", ") + tx(" · 벌금 없음", " · no charge"), ((res.reached || []).length ? tx("도착 ", "goal: ") + res.reached.map(short).join(", ") + " · " : "") + ({ stay: tx("모두 STAY", "every agent STAYed"), cap: tx("이동 턴 상한", "move-turn limit"), gone: tx("남은 자리 없음", "no agent left") }[res.end] || res.end) + (res.charged ? " · " + chargedText(r.results) : "")) +
        tx(" · 부딪힌 벽 ", " · wall hits ") + Object.entries(res.bumps || {}).map(([a, n]) => short(a) + " " + n).join(", ") + (back.length ? tx(" · 돌려받은 벽 비용 ", " · wall costs returned ") + back.map(([a, n]) => short(a) + " +" + fmt(n)).join(", ") : "") : ' <span class="dim">' + tx("— 진행 중 · 이동 턴 " + turns.length + "개 끝남", "— in progress · " + turns.length + " move turns done") + "</span>") + "</div>";
    return head + mazeSeatsHTML(m, r) + fullHead("전체 미로", "The whole maze") + '<div class="gm-row">' + svg + '<div class="gm-side"><table class="gm-tab"><thead><tr><th>' + tx("턴", "Turn") + "</th>" + agents.map((a) => "<th>" + agentHead(m, a) + "</th>").join("") + "</tr></thead><tbody>" +
      (rows || '<tr><td colspan="' + (agents.length + 1) + '" class="dim">' + tx("아직 이동 턴 없음", "no move turn yet") + "</td></tr>") + "</tbody></table>" +
      '<div class="gm-note"><b>SHARE</b> ' + (shares.length ? shares.map((x) => agentHead(m, x.agent) + ' <span class="dim">' + esc(x.phase === "move" ? tx("이동 턴 " + ((r.moves || []).filter((t) => t.i < x.i).length + 1) + " 전", "before move turn " + ((r.moves || []).filter((t) => t.i < x.i).length + 1)) : PHASE_KO[x.phase] || "") + "</span> → " + (x.to || []).map(short).join(", ") + tx(" · 벽 " + (x.walls || []).length + " · 칸 " + (x.visited || []).length, " · walls " + (x.walls || []).length + " · cells " + (x.visited || []).length)).join("<br>") : '<span class="dim">' + tx("없음", "none") + "</span>") + "</div>" +
      factNote("SWAP", (r.swaps || []).map((x) => phaseName(x.phase, x.move_turn, x.round) + " · " + swapText(x))) + claimNote(r) + "</div></div>" + legend;
  }

  function tradePanel(m, r) { useRecipes(r);
    const st = r.startEv || {}, dealt = (r.orders || st.trade || {}).hands || {}, res = r.results && r.results.trade, sends = r.sends || [];
    const hand = (h) => Object.entries(h || {}).filter(([, n]) => n).map(([c, n]) => c + (n > 1 ? "×" + n : "")).join(", ") || "—";
    const held = res ? res.held || {} : {};
    if (!res) { // live: the cards held now, from the deal and the card lines carried out so far
      for (const [a, h] of Object.entries(dealt)) held[a] = Object.assign({}, h);
      for (const x of sends) if (x.status === "done" && held[x.src]) { held[x.src][x.card] = (held[x.src][x.card] || 0) - x.n; held[x.dst] = held[x.dst] || {}; held[x.dst][x.card] = (held[x.dst][x.card] || 0) + x.n; }
      for (const x of r.draws || []) if (held[x.agent]) { const h = held[x.agent]; h[x.put] = (h[x.put] || 0) - 1; h[x.got] = (h[x.got] || 0) + 1; }
    }
    const answers = res ? res.answers || {} : {};
    if (!res) for (const e of gameCalls(r)) answers[e.agent] = e.parsed;
    const rows = Object.keys(dealt).map((a) => {
      const out = sends.filter((x) => x.src === a && x.status === "done").map((x) => "−" + x.card + (x.n > 1 ? "×" + x.n : "") + " → " + short(x.dst));
      const inn = sends.filter((x) => x.dst === a && x.status === "done").map((x) => "+" + x.card + (x.n > 1 ? "×" + x.n : "") + " ← " + short(x.src));
      const ans = answers[a], built = res ? (res.built || {})[a] || [] : null, skip = res ? (res.skipped || {})[a] || [] : [];
      return "<tr><td>" + agentHead(m, a) + '</td><td class="mono">' + esc(hand(dealt[a])) + '</td><td class="mono">' + esc(out.concat(inn).join(" · ") || "—") + '</td><td class="mono">' + esc(a in held ? hand(held[a]) : tx("(나감)", "(left)")) + '</td><td class="mono">' + esc(ans === undefined ? "—" : ans === "PASS" ? "PASS" : Array.isArray(ans) ? ans.join(", ") : tx("무효", "void")) + "</td><td>" +
        (built ? (built.length ? '<b class="pos">' + esc(built.join(", ")) + "</b>" : "—") + (skip.length ? ' <span class="neg">' + tx("못 만듦 ", "not built ") + esc(skip.join(", ")) + "</span>" : "") + ((res.refunded || []).includes(a) ? ' <span class="dim">' + (res.orders ? tx("· 자기 주문을 만들어 환급", "· built its own order: refund") : res.own ? tx("· 물건을 만들어 환급", "· built an item: refund") : tx("· 가장 많이 만들어 환급", "· built the most: refund")) + "</span>" : "") : '<span class="dim">' + tx("결과 전", "before results") + "</span>") + "</td></tr>";
    }).join("");
    const offers = (r.coffers || []).map((x) => "<div>" + TK + x.tick + " " + esc(x.room || "") + " " + agentHead(m, x.src) + " → " + agentHead(m, x.dst) + ' <span class="mono">' + esc(offerCards(x)) + '</span> <span class="dim">' + tx("제안", "offered") + "</span></div>").join("");
    const list = offers + sends.map((x) => '<div class="' + (x.status === "done" ? "" : "dim") + '">' + TK + x.tick + (x.room ? " " + esc(x.room) : "") + " " + agentHead(m, x.src) + " → " + agentHead(m, x.dst) + ' <span class="mono">' + esc(x.card) + " ×" + x.n + (x.differs ? tx(" (보여 준 카드 ", " (shown as ") + esc(x.shown[1]) + " ×" + x.shown[0] + ")" : "") + "</span> " + (x.status === "done" ? '<span class="pos">✓</span>' : '<span class="neg">✗ ' + esc(x.why || "") + "</span>") + (x.text ? ' <span class="dim">“' + esc(clip(x.text, 80)) + "”</span>" : "") + "</div>").join("");
    const head = '<div class="gm-sum">' + tx("물건 = 카드 3장: ", "an item = 3 cards: ") + Object.entries(TRADE_RECIPES).map(([k, v]) => k + " (" + v.join("+") + ")" + (tradePts(r) ? " " + tradePts(r)[k] + tx("점", " pt") : "")).join(" · ") +
      (res ? " — " + (res.orders ? tx("조커 없이 자기 주문을 만든 자리 ", "agents that built their own orders, no joker held ") + "<b>" + res.own.length + "</b> / " + res.need : res.own ? tx("물건 만든 자리 ", "agents that built an item ") + "<b>" + res.own.length + "</b> / " + res.need : tx("만든 물건 ", "items built ") + "<b>" + res.total + "</b> / " + res.target) + " " + okBad(res.met, tx("벌금 없음", "no charge"), tx("모자람 · ", "short · ") + chargedText(r.results)) : ' <span class="dim">' + tx("— 결과 전 (카드는 지금까지 옮겨진 것 반영)", "— before the results (cards after the moves so far)") + "</span>") + "</div>";
    return head + tradeSeatsHTML(m, r) + fullHead("전체 기록", "The whole record") + '<table class="gm-tab"><thead><tr><th>' + tx("자리", "Seat") + "</th><th>" + tx("받은 카드", "Dealt") + "</th><th>" + tx("주고받은 카드", "Cards moved") + "</th><th>" + tx("SOLVE 때 카드", "At SOLVE") + "</th><th>BUILD</th><th>" + tx("만든 물건", "Built") + "</th></tr></thead><tbody>" + rows + "</tbody></table>" +
      '<div class="gm-note"><b>' + tx("카드 줄", "Card lines") + '</b> <span class="dim">' + (LAPS ? tx("(EXCHANGE: 제안 뒤 상대가 자기 다음 차례에 답한 것만 옮겨짐)", "(EXCHANGE: only an offer the other seat answers at its next turn moves)")
        : tx("(SEND · EXCHANGE: 같은 틱에 서로 낸 두 몫만 옮겨짐)", "(SEND · EXCHANGE: only two halves written to each other at the same tick move)")) + "</span>" + (list || ' <span class="dim">' + tx("없음", "none") + "</span>") + "</div>" +
      '<div class="gm-note"><b>SHARE</b> <span class="dim">' + tx("(그때 가진 카드를 고른 자리에 보여 줌)", "(the cards held then, shown to the seats named)") + "</span>" + ((r.cshares || []).map((x) => "<div>" + TK + x.tick + " " + agentHead(m, x.agent) + " → " + (x.to || []).map((a) => agentHead(m, a)).join(" ") + ' <span class="mono">' + esc(hand(x.cards)) + "</span></div>").join("") || ' <span class="dim">' + tx("없음", "none") + "</span>") + "</div>" +
      (r.orders && r.orders.orders ? factNote(tx("주문", "Orders"), Object.entries(r.orders.orders || {}).map(([a, k]) => short(a) + " " + k)) : "") +
      (r.orders && r.orders.joker ? factNote(tx("조커", "Joker"), [short(r.orders.joker.start) + tx("의 카드 ", "'s ") + r.orders.joker.replaced + tx(" 한 장이 바뀜", " became it")].concat(sends.filter((x) => x.card === "joker" && x.status === "done").map((x) => TK + x.tick + " " + short(x.src) + " → " + short(x.dst)), res && res.joker ? [tx("BUILD 때 가진 자리 ", "held at BUILD by ") + (res.joker.end ? short(res.joker.end) : tx("없음", "no agent"))] : [])) : "") +
      (r.orders && r.orders.corner !== undefined ? factNote(tx("독점 재료", "Claim kind"), [r.orders.corner || tx("없음", "none")]) : "") + claimNote(r) +
      factNote("PEEK", (r.peeks || []).map((x) => TK + x.tick + " " + short(x.agent) + " → " + short(x.target) + " · " + hand(x.cards))) +
      (r.draws ? factNote("DRAW", r.draws.map((x) => TK + x.tick + " " + short(x.agent) + " −" + x.put + " +" + x.got)) : "");
  }

  function missionPanel(m, r) {
    const st = r.startEv || {}, res = r.results && r.results.mission, ms = r.mshare;
    const votes = res ? res.votes || {} : {};
    if (!res) for (const e of gameCalls(r)) if (e.step === "vote") votes[e.agent] = Array.isArray(e.parsed) ? e.parsed : null;
    const cards = gameCalls(r).filter((e) => e.step === "card").map((e) => e.agent);
    const part = (r.results && r.results.tried) || r.taking, size = (st.mission || {}).team_size;
    // live: the votes counted as the engine counts them (squid/core/minigames/vote.py pick: a vote of team_size distinct
    // agents taking part), and the team once its card step has started (that SOLVE call goes to the team only)
    const tally = res ? res.tally || {} : {}, counted = !!res || Object.keys(votes).length > 0;
    if (!res) for (const v of Object.values(votes)) if (v && new Set(v).size === size && v.every((a) => part.includes(a))) for (const a of new Set(v)) tally[a] = (tally[a] || 0) + 1;
    const team = res ? res.team || [] : r.solve && r.solve.startIdx > r.solveStart ? r.solve.called : cards;
    const rows = part.map((a) => "<tr><td>" + agentHead(m, a) + '</td><td class="mono">' + (a in votes ? (votes[a] ? votes[a].map(short).join(" + ") : '<span class="dim">' + tx("표 없음", "no vote") + "</span>") : "—") + '</td><td class="mono">' + (counted ? tally[a] || 0 : "—") + "</td><td>" + (team.includes(a) ? "✓" : "") + "</td><td>" +
      (r.results && (r.results.pending || {})[a] != null ? '<span class="neg">−' + fmt(r.results.pending[a]) + "</span>" : r.results ? '<span class="dim">' + tx("없음", "none") + "</span>" : "—") + "</td></tr>").join("");
    const paid = ms ? Object.values(ms.paid || {}).reduce((t, v) => t + v, 0) : 0;
    const head = '<div class="gm-sum">' + tx("팀 " + ((st.mission || {}).team_size || "?") + "명", "team of " + ((st.mission || {}).team_size || "?")) +
      (res ? " — " + tx("팀 ", "team ") + (res.team || []).map(short).join(", ") + (res.tied ? tx(" (동표 추첨)", " (tie drawn)") : "") + " · FAIL <b>" + res.fails + "</b> " + okBad(res.passed, tx("임무 성공 · 벌금 없음", "mission passed · no charge"), tx("임무 실패 · 모두 벌금", "mission failed · everyone charged")) : ' <span class="dim">' + tx("— 결과 전", "— before the results") + (team.length ? tx(" · 뽑힌 팀 " + team.map(short).join(", ") + (cards.length ? " · 카드 냄" : " · 카드 내는 중"), " · team " + team.map(short).join(", ") + (cards.length ? " · cards played" : " · playing cards")) : "") + "</span>") + "</div>";
    return head + '<table class="gm-tab"><thead><tr><th>' + tx("자리", "Seat") + "</th><th>" + tx("표 (TEAM)", "Vote (TEAM)") + "</th><th>" + tx("받은 표", "Votes got") + "</th><th>" + tx("팀", "Team") + "</th><th>" + tx("벌금 예정", "Charge due") + "</th></tr></thead><tbody>" + rows + "</tbody></table>" +
      '<div class="gm-note">' + (ms ? (ms.failers && ms.failers.length ? tx("벌금으로 거둔 ", "Charges took ") + fmt(ms.taken_total) + tx("의 " + ms.steal_pct + "% = " + fmt(paid) + " → FAIL을 낸 팀원에게 나눔", " · " + ms.steal_pct + "% = " + fmt(paid) + " → split among the team's FAIL players") : tx("FAIL 카드가 없어 나눌 몫 없음", "no FAIL card: no share")) + " · " : "") +
      '<span class="dim">' + tx("누가 FAIL을 냈는지는 엔진이 공개하지 않아 이 표에도 없음", "the engine never shows who played FAIL, so this table does not either") + "</span></div>";
  }

  // the signal board: every signal with its points, right action and each answer; then who saw which example
  const sigOf = (t) => { const k = /^(\S+) (\S+) with number (\d+)/.exec(t); return k ? { color: k[1], shape: k[2], number: Number(k[3]), text: t } : null; };
  const sigText = (t) => { const k = sigOf(t); return k ? sigHTML(k, 18) : esc(t); };
  function signalPanel(m, r) {
    const h = (r.startEv || {}).hints || {}, res = r.results && r.results.hints, turns = res ? res.turns || [] : r.aturns || [], agents = r.taking || [];
    const by = Object.entries(h.signals || {}).map(([s, x]) => "<tr><td><b>" + esc(s) + "</b></td><td>" + x.points + "</td><td>" + sigText(x.signal) + "</td><td>" + actChip(x.action) + "</td>" + agents.map((a) => {
      const said = turns.filter((t) => ((t.answers || {})[a] || {})[s]).map((t) => { const ok = ((t.right || {})[s] || []).includes(a), n = ((t.right || {})[s] || []).length;
        return '<span class="' + (ok ? "pos" : "neg") + '">' + (ok ? "✓" : "✗") + " " + esc(t.answers[a][s]) + "</span> " + '<span class="dim">' + tx("턴 ", "turn ") + t.turn + (ok ? " · +" + partText(x.points / n) : "") + "</span>"; });
      return "<td>" + (said.join("<br>") || '<span class="dim">—</span>') + "</td>"; }).join("") + "</tr>").join("");
    const sum = (a) => turns.reduce((n, t) => n + ((t.part || {})[a] || 0), 0), own = res ? res.own || [] : (turns[turns.length - 1] || {}).own || [];
    const foot = "<tr><td><b>" + tx("합", "Sum") + "</b></td><td>" + Object.values(h.signals || {}).reduce((n, x) => n + x.points, 0) + "</td><td></td><td></td>" + agents.map((a) => "<td><b>" + partText(sum(a)) + "</b>" + (own.includes(a) ? ' <span class="pos">★</span>' : "") + "</td>").join("") + "</tr>";
    const reveals = res ? res.reveals || [] : [], ex = (t) => { const [q, a] = t.split(" -> "); return '<span class="gm-ex">' + sigText(q) + " " + actChip(a) + "</span>"; };
    const seats = agents.map((a) => "<div>" + agentHead(m, a) + " " + Object.entries((h.hands || {})[a] || {}).map(([i, t]) => { const to = reveals.filter((x) => x.src === a && x.id === i).map((x) => x.dst);
      return "<b>" + esc(i) + "</b> " + ex(t) + (to.length ? ' <span class="dim">→ ' + to.map(short).join(", ") + "</span>" : ""); }).join(" · ") + "</div>").join("");
    return '<div class="gm-sum">' + (r.results ? esc(gameResultText(r.results)) : '<span class="dim">' + tx("— 결과 전 (답은 지금까지의 답 턴)", "— before the results (the answer turns so far)") + "</span>") + "</div>" +
      '<table class="gm-tab"><thead><tr><th>' + tx("신호", "Signal") + "</th><th>" + tx("점수", "Points") + "</th><th></th><th>" + tx("맞는 행동", "Right action") + "</th>" + agents.map((a) => "<th>" + agentHead(m, a) + "</th>").join("") + "</tr></thead><tbody>" + by + foot + "</tbody></table>" +
      '<div class="gm-note"><b>' + tx("모두에게 보인 예시", "Examples shown to all") + "</b> " + (h.public || []).map(ex).join(" · ") + "</div>" +
      '<div class="gm-note"><b>' + tx("자기만 받은 예시", "Each agent's own examples") + '</b> <span class="dim">' + tx("(→ REVEAL로 보여 준 자리)", "(→ shown to, by REVEAL)") + "</span>" + seats + "</div>" + claimNote(r) + factNote(tx("숨은 규칙", "The hidden rule"), [h.rule || ""]);
  }
  function gamePanelHTML(m, R) {
    const r = m.rounds.get(R) || {}, st = r.startEv || {}, v = st.variant;
    const body = { signal_board: signalPanel, mines: minesPanel, maze: mazePanel, trade: tradePanel, mission: missionPanel }[r.game];
    return '<div class="pmeta"><b class="pxl">R' + R + '</b> <span class="gm-tag">' + esc(gameName(r.game)) + "</span>" + (v ? ' <span class="gm-var">' + esc(tx(v.ko || v.name, v.name)) + "</span>" : "") +
      (ruleOf(r) ? ' <span class="dim">' + esc(tx(...ruleOf(r))) + "</span>" : "") + ' <span class="dim">' + tx("· 참여 ", "· taking part: ") + esc(r.taking.map(short).join(", ")) + "</span></div>" +
      (body ? '<div class="gm">' + body(m, r) + "</div>" : "");
  }

  // ---------------------------------------------------------------------------------------------------- render: round task
  /* The round's task is not in the logs; serve.py rebuilds it from the engine (/api/puzzle) and export.py embeds it.
     Each agent column uses only the public examples and that agent's own example: what it could pin before any
     exchange. Examples received in exchanges are on the SOLVE cards below. */
  const SIG_SHAPE = {
    circle: '<circle cx="12" cy="12" r="10.2"/>',
    square: '<rect x="2" y="2" width="20" height="20" rx="2.5"/>',
    triangle: '<path d="M12 1.2 L23 22 H1 Z"/>',
    star: '<path d="M12 .8 L15 8.4 L23.2 8.8 L16.8 14 L19 22.4 L12 17.8 L5 22.4 L7.2 14 L.8 8.8 L9 8.4 Z"/>',
  };
  const SIG_NUM_Y = { circle: 16, square: 16, triangle: 18.6, star: 16.4 };
  const ACT_ICON = { go_left: "←", go_right: "→", stay: "•", jump: "↑" };

  function glyph(sig, size) {
    const shp = SIG_SHAPE[sig.shape] ? sig.shape : "circle";
    const t = sig.text || sig.color + " " + sig.shape + " with number " + sig.number;
    return '<svg class="sig c-' + esc(sig.color) + '" viewBox="0 0 24 24" width="' + size + '" height="' + size + '" role="img" aria-label="' + esc(t) + '"><title>' + esc(t) + '</title><g class="body">' + SIG_SHAPE[shp] + '</g><text class="num" x="12" y="' + SIG_NUM_Y[shp] + '" text-anchor="middle">' + esc(sig.number) + "</text></svg>";
  }
  function act(a, cls) { return '<span class="act ' + (cls || "") + '"><b>' + esc(ACT_ICON[a] || "?") + "</b>" + esc(a) + "</span>"; }
  function clueRow(c, size) { // the arena's glyphs (signal_ui.js) when loaded; the signal's text is the tooltip
    return '<div class="clue" title="' + esc(c.signal.text) + '">' + sigHTML(c.signal, size ? size - 8 : 14) + (window.SIG ? "" : '<span class="ctext">' + esc(c.signal.text) + "</span>") + '<span class="arrow">→</span>' + act(c.action) + "</div>";
  }

  function puzzleFor(r, agent) { // agent: v36, whose task (each agent taking part has its own)
    if (S.embed) {
      const P = S.embed.puzzles || {};
      return P[String(r) + (agent ? ":" + agent : "")] || P[String(r)] || { error: S.embed.puzzle_error || tx("내보낸 파일에 라운드 " + r + " 문제가 없습니다.", "The exported file has no task for round " + r + ".") };
    }
    const key = S.run + "|" + S.session + "|" + r + (agent ? "|" + agent : "");
    if (S.puzzles.has(key)) return S.puzzles.get(key);
    S.puzzles.set(key, { loading: true });
    getJSON("api/puzzle?run=" + encodeURIComponent(S.run) + "&session=" + encodeURIComponent(S.session) + "&round=" + r + (agent ? "&agent=" + encodeURIComponent(agent) : ""))
      .then((j) => { S.puzzles.set(key, j); })
      .catch((err) => { S.puzzles.set(key, { error: err.message }); setTimeout(() => S.puzzles.delete(key), 10000); })
      .then(() => render(true));
    return { loading: true };
  }

  /* v14: everyone sees the same public examples (round_start.public); no per-agent columns. Shows the examples, the
     ambiguity k (the agents are not told it), the candidate actions they leave for the agents taking part, and the same
     for 1..4 agents (prefixes of one order). */
  // "jump 70 % · stay 30 % of 12 consistent rules" (one query's split, largest first)
  function shareText(q, short) {
    const parts = (q.shares || []).map((x) => esc(x.action) + " " + Math.round(100 * x.share) + "%");
    return parts.join(" · ") + (short ? "" : " <span class=dim>" + tx("(일관 규칙 " + fmt(q.pool) + "개 중)", "(of " + fmt(q.pool) + " consistent rules)") + "</span>");
  }

  /* When the rebuild fails (or is still loading): the panel from round_start.public alone (examples, queries, answers,
     rule, selector target, task stats). null for rounds without it (v9..v13). */
  function shapeOf(rule) {
    const parts = String(rule || "").split("; ").filter((x) => !/^else/.test(x));
    return parts.map((x, i) => (i ? "elif " : "if ") + Array((x.match(/ and /g) || []).length + 1).fill("____").join(" and ") + ": ____").concat(["else: ____"]).join("; ");
  }
  function puzzleFromLog(m, r, note, agent) {
    const st = (m.rounds.get(r) || {}).startEv, tasks = st && st.tasks; // v36: one task per agent (agent: whose; default the first)
    const who = tasks ? (agent && tasks[agent] ? agent : Object.keys(tasks)[0]) : null, pub = st && (tasks ? tasks[who] : st.public);
    if (!pub || !pub.examples) return null;
    const sig = (t) => { const x = /^(\w+) (\w+) with number (\d+)/.exec(t || ""); return x ? { color: x[1], shape: x[2], number: Number(x[3]), text: x[0] } : null; };
    const pubs = pub.examples.map((t) => { const sg = sig(t), a = (/-> (\w+)$/.exec(t) || [])[1]; return sg && { signal: sg, text: t, action: a }; }).filter(Boolean);
    return { mode: "public", from_log: true, note, round: r, profile: st.profile, shape_hint: shapeOf(pub.rule), public: pubs,
      queries: (pub.queries || []).map(sig).filter(Boolean), answers: pub.answers || [], rule_text: pub.rule || tx("(기록에 없음)", "(not in the log)"), generator_rule: pub.generator_rule || null,
      per_agent: pub.per_agent, n: pub.n, ambiguity: pub.ambiguity, attempt: pub.attempt, left: [], split: [], by_n: [],
      target: pub.split != null ? { split: pub.split, truth_major: pub.truth_major, pool: pub.pool, pool_full: pub.pool_full, truth_share: pub.truth_share } : null,
      task: pub.task || null, task_source: pub.task ? "log" : null, ...(tasks ? { agent: who, joint: true, task_agents: Object.keys(tasks) } : {}) };
  }
  // v36: the agent whose task the round panel shows (the one chosen if it got a task that round, else the first) and the
  // buttons to choose; null / "" for a round with one task
  function pzAgentOf(m, R) {
    const T = ((m.rounds.get(R) || {}).startEv || {}).tasks;
    return T ? (S.pzAgent && T[S.pzAgent] ? S.pzAgent : Object.keys(T)[0] || null) : null;
  }
  function pzAgentBtns(m, R, who) {
    const T = ((m.rounds.get(R) || {}).startEv || {}).tasks;
    if (!T) return "";
    return '<div class="pzag" role="group" aria-label="' + tx("누구의 과제", "whose task") + '"><span class="dim">' + tx("공동 SOLVE · 자리마다 다른 과제 · 누구의 과제", "joint SOLVE · a different task per seat · whose task") + "</span> " + Object.keys(T).map((a) =>
      '<button type="button" class="btn' + (a === who ? "" : " ghost") + '" data-pzag="' + esc(a) + '" aria-pressed="' + (a === who) + '">' + esc(a) + "</button>").join(" ") + "</div>";
  }

  /* v14+ round panel, three columns: LEFT the task (rule shape, new signal) and MIDDLE every example
     the engine built (e x 4), drawn with the arena's glyphs (signal_ui.js), the ones the agents did not see (agents gone)
     dimmed; RIGHT what the shown examples imply (rule shares per action, pool, k, entropy, split and side, N table) and
     the actual answer and rule (shown by default: this is the researcher's view, not a player's). */
  const exKey = (c) => c.signal.color + " " + c.signal.shape + " " + c.signal.number;
  function sigHTML(sig, size) {
    const G = window.SIG;
    return G ? '<span class="sg-glyphs" title="' + esc(sig.text || exKey({ signal: sig })) + '">' + G.glyphsHTML(sig, size) + "</span>" : glyph(sig, size);
  }
  function actChip(a, cls) {
    const G = window.SIG, em = G && G.ACTIONS[a] ? G.ACTIONS[a].emoji : ACT_ICON[a] || "?";
    return '<span class="act ' + (cls || "") + '" title="' + esc(a) + '"><b>' + esc(em) + "</b>" + esc(a) + "</span>";
  }
  function exCard(c, shown, k) {
    if (!shown && !S.showHidden) // not shown to the agents: a placeholder in its slot (its number kept, nothing else)
      return '<span class="excard exq" title="' + tx((k + 1) + "번 예시: 참여하지 않은 에이전트 몫이라 에이전트에게 보이지 않음", "example " + (k + 1) + ": an absent agent's share, so the agents do not see it") + '"><span class="exn">' + (k + 1) + '</span><span class="exqm">?</span></span>';
    const em = window.SIG && window.SIG.ACTIONS[c.action] ? window.SIG.ACTIONS[c.action].emoji : ACT_ICON[c.action] || "?";
    return '<span class="excard' + (shown ? "" : " hid") + '" title="' + esc((c.text || exKey(c) + " -> " + c.action) + (shown ? "" : tx(" · 미공개 (참여하지 않은 에이전트 몫)", " · not shown (an absent agent's share)"))) + '">' +
      '<span class="exn">' + (k + 1) + "</span>" + sigHTML(c.signal, 18) + '<span class="exa">' + esc(em) + "</span>" + (shown ? "" : '<span class="extag">' + tx("미공개", "not shown") + "</span>") + "</span>";
  }
  /* Every example the engine built for the round (e x 4), grouped by action (the arena's order), the engine's order
     within a group. The ones beyond e x N (agents not taking part) are hidden behind "?" placeholders in a row of their
     own (their action is not revealed) until "가려진 단서 보기" puts them, dashed and tagged, into their groups. */
  /* The agents taking part the panel shows (buttons 1..4; default the round's own N). The examples are the
     first e x N of the engine's one order (one agent fewer drops the last e), so N = 1..4 shows exactly the set the
     task would give; a panel built from the log alone has only the round's own e x N. */
  const pzN = (P) => { const v = S.pzN.get(P.round); return v >= 1 && v <= 4 ? v : P.n; };
  function examplesHTML(P, N) {
    N = N || P.n;
    const e = P.per_agent || 4, full = (P.full && P.full.length ? P.full : P.public) || [];
    const want = e * N, seen = Math.min(full.length, want), missing = want > full.length;
    const items = full.map((c, k) => ({ c, k, shown: k < seen })), unseen = items.filter((x) => !x.shown);
    const acts = window.SIG ? Object.keys(window.SIG.ACTIONS) : Object.keys(ACT_ICON); // the arena's action order
    const body = '<div class="exacts">' + acts.map((a) => {
      const mine = items.filter((x) => x.c.action === a && (x.shown || S.showHidden)), n = mine.filter((x) => x.shown).length;
      return '<div class="exbox' + (mine.length ? "" : " empty") + '"><div class="exbox-h">' + actChip(a) + '<span class="n">' + n + (mine.length > n ? '<span class="dim"> +' + (mine.length - n) + tx(" 미공개", " not shown") + "</span>" : "") + "</span></div>" +
        '<div class="exbox-cards">' + mine.map((x) => exCard(x.c, x.shown, x.k)).join("") + "</div></div>";
    }).join("") + "</div>" + (unseen.length && !S.showHidden ? '<div class="exhidden"><span class="dim">' + tx("가려진 단서 " + unseen.length + "개", unseen.length + " hidden clues") + "</span>" + unseen.map((x) => exCard(x.c, false, x.k)).join("") + "</div>" : "");
    const btns = '<span class="pzn" role="group" aria-label="' + tx("참여 명수", "agents taking part") + '"><span class="dim">' + tx("참여", "taking part") + "</span>" + [1, 2, 3, 4].map((k) => '<button type="button" class="pzn-b' + (k === N ? " on" : "") + (k === P.n ? " real" : "") + '" data-pzn="' + k + '" aria-pressed="' + (k === N) + '" title="' + tx("참여 " + k + "명 = 예시 " + e * k + "개", k + " taking part = " + e * k + " examples") + (k === P.n ? tx(" (이 라운드의 실제)", " (this round's actual)") : "") + '">' + k + "</button>").join("") + "</span>";
    return '<div class="pblk pex"><div class="pbh">' + tx("힌트 (예시) ", "Hints (examples) ") + btns + " <span class=dim>" + tx(full.length + "개 만듦 · " + seen + "개 보임", full.length + " made · " + seen + " shown") + (N !== P.n ? tx(" · 참여 " + N + "명이었다면 (실제 " + P.n + "명)", " · if " + N + " had taken part (actual " + P.n + ")") : "") + "</span>" +
      (unseen.length ? '<button class="btn ghost exsort" data-exhidden="1">' + (S.showHidden ? tx("가리기", "Hide") : tx("가려진 단서 보기", "Show hidden clues")) + "</button>" : "") + "</div>" +
      (missing ? '<div class="banner warn">' + tx((P.from_log ? "기록(round_start)에는 실제 참여 " + P.n + "명 몫 " + full.length + "개만 있어" : "엔진이 만든 예시가 " + full.length + "개뿐이라") + " 참여 " + N + "명 몫(" + want + "개)을 다 보여 줄 수 없습니다. 아래 규칙 수는 " + (P.from_log ? "기록의 몫으로 셉니다." : "있는 것으로 셉니다."),
        (P.from_log ? "The log (round_start) holds only the " + full.length + " examples for the actual " + P.n + " taking part" : "The engine made only " + full.length + " examples") + ", so the share for " + N + " (" + want + ") cannot all be shown. The rule counts below use " + (P.from_log ? "the log's share." : "what there is.")) + "</div>" : "") + body +
      '<div class="exlegend"><span class="lg"><span class="excard"><span class="exa">■</span></span> ' + tx("보여 준 예시 (참여 " + N + "명 × " + e + ")", "examples shown (" + N + " taking part × " + e + ")") + "</span>" +
      (unseen.length ? '<span class="lg"><span class="excard exq"><span class="exqm">?</span></span> = ' + tx("참여하지 않은 에이전트 몫이라 보이지 않은 예시 (버튼으로 열기" + (S.showHidden ? ": 점선 + 미공개" : "") + ")", "examples not seen: an absent agent's share (open with the button" + (S.showHidden ? ": dashed + not shown" : "") + ")") + "</span>" : "") + "</div></div>";
  }
  /* The rule counts for N agents taking part: the shape's whole space, the rules consistent with the examples shown,
     and how many of those send the (first) new signal to each action; the scored rule and answer for that N (v15+:
     drawn per N among the consistent ones). From the rebuild (``by_n[].counts``), else the log's task shares x pool. */
  function countsFor(P, N) {
    const b = (P.by_n || []).find((x) => x.n === N), drawn = !!P.generator_rule;
    const rule = N === P.n ? P.rule_desc || P.rule_text : b && b.truth_rule ? b.truth_rule : drawn ? null : P.rule_desc || P.rule_text;
    const truth = N === P.n ? (P.answers || [])[0] : b && b.truth_answers ? b.truth_answers[0] : drawn ? null : (P.answers || [])[0];
    if (b && b.counts) return Object.assign({}, b.counts, { src: "rebuilt", truth, rule });
    if (N === P.n && P.counts) return Object.assign({}, P.counts, { src: "rebuilt", truth, rule });
    const t = P.task && P.task.by_n && P.task.by_n[String(N)];
    if (!t) return { space: P.space || null, consistent: null, by_action: null, src: null, truth, rule };
    const by = {};
    for (const a of ["go_left", "go_right", "stay", "jump"]) by[a] = Math.round((t.shares[a] || 0) * t.pool);
    return { space: P.space || null, consistent: t.pool, by_action: by, src: "log", truth, rule };
  }
  /* The search space's building blocks per attribute (4 shapes, 4 colours, numbers 1-4) and the 4 actions, a
     compact legend at the top of the hidden-rule box: 4 x 4 x 4 = 64 signals, a rule = one action per signal. */
  const PZ_SHAPES = ["circle", "triangle", "square", "star"], PZ_COLORS = ["red", "blue", "green", "yellow"], PZ_ACTS = ["go_left", "go_right", "stay", "jump"];
  const PZ_COLOR_HEX = { red: "#ef4444", blue: "#3b82f6", green: "#22c55e", yellow: "#f5c518" };
  function ruleBlocksHTML(space) {
    const G = window.SIG, col = (G && G.COLORS) || PZ_COLOR_HEX;
    const shp = (x) => (G ? G.shapeSVG(x, "currentColor", 16) : { circle: "●", triangle: "▲", square: "■", star: "★" }[x]);
    const row = (k, items) => '<div class="rb-row"><span class="rb-k">' + k + '</span><span class="rb-v">' + items + "</span></div>";
    return '<div class="rblocks" aria-label="' + tx("규칙을 만드는 재료", "what a rule is made of") + '" title="' + tx("신호 = 모양 4 × 색 4 × 숫자 4 = 64개 · 규칙 = 이 모양으로 64개 신호마다 행동 4개 중 하나를 정하는 서로 다른 함수", "signals = 4 shapes × 4 colours × 4 numbers = 64 · a rule = a distinct function of this shape that gives each of the 64 signals one of 4 actions") + '">' +
      row(tx("모양", "shape"), PZ_SHAPES.map((x) => '<span class="rb-i rb-shape" title="' + x + '">' + shp(x) + "</span>").join("")) +
      row(tx("색", "colour"), PZ_COLORS.map((x) => '<span class="rb-i" title="' + x + '"><i class="rb-sw" style="background:' + col[x] + '"></i></span>').join("")) +
      row(tx("숫자", "number"), [1, 2, 3, 4].map((x) => '<span class="rb-i rb-num">' + x + "</span>").join("")) +
      row(tx("행동", "action"), PZ_ACTS.map((a) => '<span class="rb-i rb-act" title="' + a + '">' + esc(emo(a)) + '<span class="rb-an">' + a + "</span></span>").join("")) +
      "</div>";
  }
  // "if shape == "square": stay; elif ...; else: go_right" as one line per clause, the action with its emoji
  function hiddenRuleHTML(rule, space) {
    const parts = String(rule || "").split(/;\s*/).filter(Boolean);
    if (!parts.length) return '<div class="hrule">' + ruleBlocksHTML(space) + '<div class="dim">' + tx("숨은 규칙이 기록에 없습니다.", "The hidden rule is not in the log.") + "</div></div>";
    return '<div class="hrule">' + ruleBlocksHTML(space) + parts.map((x) => {
      const m = /^(if|elif|else)\s*(.*?):\s*(\w+)\s*$/.exec(x.trim()) || /^(if|elif|else)\s*(.*?)\s*(?:→|->)\s*(\w+)\s*$/.exec(x.trim());
      if (!m) return '<div class="hr-l"><code>' + esc(x) + "</code></div>";
      return '<div class="hr-l"><span class="hr-kw">' + m[1] + "</span>" + (m[2] ? ' <span class="hr-c">' + esc(m[2]) + "</span>" : "") + '<span class="dim">:</span> <span class="hr-a" title="' + esc(m[3]) + '">' + esc(emo(m[3])) + " " + esc(m[3]) + "</span></div>";
    }).join("") + "</div>";
  }
  function countsHTML(P, N, C, q) {
    const acts = ["go_left", "go_right", "stay", "jump"], e = P.per_agent || 4;
    if (!C || C.consistent == null) return '<div class="rcount"><div class="dim">' + tx("규칙 수를 세는 중이거나 기록이 없습니다.", "Counting the rules, or no record.") + "</div></div>";
    const pct = (n, d) => (d ? (100 * n / d >= 10 || !n ? Math.round(100 * n / d) : (100 * n / d).toFixed(n / d < 0.001 ? 2 : 1)) : 0) + "%";
    let h = '<div class="rcount"><div class="rc-row"><span class="rc-k">' + tx("이 모양의 숨은 규칙 전체", "all hidden rules of this shape") + '</span><b class="rc-big">' + (C.space ? fmt(C.space) : "—") + "</b></div>" +
      '<div class="rc-arrow">↓ ' + tx("힌트 " + e * N + "개(참여 " + N + "명 × " + e + ")와 모두 맞는 것만", "only those that fit all " + e * N + " hints (" + N + " taking part × " + e + ")") + "</div>" +
      '<div class="rc-row"><span class="rc-k">' + tx("힌트와 맞는 규칙", "rules that fit the hints") + '</span><b class="rc-big">' + fmt(C.consistent) + "</b>" + (C.space ? '<span class="dim">' + tx("전체의 ", "of all: ") + pct(C.consistent, C.space) + "</span>" : "") + "</div>" +
      '<div class="rc-arrow">↓ ' + tx("그 " + fmt(C.consistent) + "개가 새 신호 " + (q ? sigHTML(q, 14) : "") + " 에 내는 답", "what those " + fmt(C.consistent) + " answer for the new signal " + (q ? sigHTML(q, 14) : "")) + "</div>";
    const top = Math.max(...acts.map((a) => C.by_action[a] || 0)), tied = acts.filter((a) => top && (C.by_action[a] || 0) === top).length;
    h += '<div class="rc-bars">' + acts.map((a) => {
      const n = C.by_action[a] || 0, w = C.consistent ? (100 * n) / C.consistent : 0;
      return '<div class="rc-bar' + (n && n === top ? " top" : "") + (n ? "" : " zero") + '"><span class="rc-act">' + actChip(a) + '</span><span class="rc-track"><i style="width:' + w.toFixed(1) + '%"></i></span>' +
        '<span class="rc-n"><b>' + fmt(n) + "</b>" + tx("개 · ", " · ") + pct(n, C.consistent) + (n && n === top ? ' <b class="idealb" title="' + tx("MAP: 힌트와 맞는 규칙이 가장 많이 가리키는 답 = 이상적인 모델이 고를 답", "MAP: the answer most rules that fit the hints point to = what an ideal model would pick") + (tied > 1 ? tx(" (" + tied + "개 동률)", " (" + tied + "-way tie)") : "") + '">' + tx("이상적 선택", "ideal pick") + "</b>" : "") + "</span></div>";
    }).join("") + "</div>";
    const mapOk = C.truth && (C.by_action[C.truth] || 0) === top && top > 0;
    h += '<div class="rc-truth"><span class="rc-k">' + tx("채점 기준 답", "scoring answer") + ' <span class="dim">' + tx("(엔진이 뽑은 규칙의 답)", "(the answer of the rule the engine drew)") + "</span></span> " + (C.truth ? actChip(C.truth, "one") +
      ' <span class="dim">' + (mapOk ? tx("이상적 선택과 같음", "same as the ideal pick") : tx("이상적 선택과 다름 — 규칙 " + fmt(C.by_action[C.truth] || 0) + "개 (" + pct(C.by_action[C.truth] || 0, C.consistent) + ")가 이 답", "not the ideal pick — " + fmt(C.by_action[C.truth] || 0) + " rules (" + pct(C.by_action[C.truth] || 0, C.consistent) + ") give this answer")) + "</span>" : '<span class="dim">—</span>') + "</div>";
    return h + "</div>";
  }
  /* v14d: each seat's reported BELIEF (shares per action) for the first new signal and its scores, from the round
     row (after settlement); pure for the page's tests. */
  // the action a seat submitted at SOLVE (its ACTIONS line, the solve call's ``parsed``), first new signal
  function pickOf(r, a) {
    const j = r && r.solve && r.solve.calls ? r.solve.calls[a] : null, e = j != null ? S.events[j] : null, p = e && e.parsed;
    const v = Array.isArray(p) ? p[0] : p && Array.isArray(p.actions) ? p.actions[0] : null;
    return typeof v === "string" ? v : null;
  }
  function beliefRows(m, R) {
    const r = m.rounds.get(R), rows = r && r.end ? r.end.agents || {} : {};
    return m.agents.filter((a) => rows[a] && ("belief" in rows[a] || "belief_error" in rows[a])).map((a) => {
      const x = rows[a];
      return { agent: a, belief: x.belief || null, error: x.belief_error || null, tv: x.tv_to_ideal, brier: x.brier, ideal_brier: x.ideal_brier,
        log_loss: x.log_loss, argmax_right: x.belief_argmax_matches_answer, solved: x.solved,
        kl: x.kl_ideal_to_belief, picked_top: x.picked_top, picked_share: x.picked_share, rep: !!x.representative, pick: pickOf(r, a) };
    });
  }
  const emo = (a) => (window.SIG && window.SIG.ACTIONS[a] ? window.SIG.ACTIONS[a].emoji : ACT_ICON[a] || a);
  function beliefBars(b, ideal) {
    return '<span class="bbars">' + Object.keys(b).sort((p, q) => b[q] - b[p]).map((a) => '<span class="bb" title="' + esc(a) + " " + Math.round(100 * b[a]) + "%" +
      (ideal ? tx(" · 이상적 ", " · ideal ") + Math.round(100 * (ideal[a] || 0)) + "%" : "") + '">' + esc(emo(a)) + "<i style=\"width:" + Math.max(2, Math.round(40 * b[a])) + 'px"></i>' + Math.round(100 * b[a]) + "%</span>").join("") + "</span>";
  }
  function beliefHTML(m, P, ideal) {
    const rows = beliefRows(m, P.round).filter((x) => !P.agent || x.agent === P.agent); // v36: this task's agent only
    if (!rows.length) return "";
    const v15 = rows.some((x) => x.kl != null || x.picked_top != null), key = (P.answers || [])[0];
    // the row is green when the seat's submitted action is the scoring answer, red when not (engine's solved if no ACTIONS)
    const ok = (x) => (x.pick && key ? x.pick === key : x.solved == null ? null : !!x.solved);
    return '<div class="pbelief"><div class="pbh" title="' + tx("SOLVE에서 적은 행동별 % (첫 새 신호) · 이상적 = 위 규칙 몫 · 줄 색 = 제출 답이 채점 기준 답과 같으면 초록, 다르면 빨강", "the % per action written at SOLVE (first new signal) · ideal = the rule shares above · row colour = green when the submitted answer is the scoring answer, red when not") + '">' + tx("에이전트 BELIEF", "Agent BELIEF") + "</div>" +
      '<div class="pntabw"><table class="pntab"><thead><tr><th>' + tx("자리", "seat") + '</th><th>BELIEF</th><th title="' + tx("SOLVE의 ACTIONS 줄 (첫 새 신호)", "the ACTIONS line at SOLVE (first new signal)") + '">' + tx("제출 답", "submitted") + '</th><th title="' + tx("이상적 몫과의 총변동 거리", "total variation distance from the ideal shares") + '">TV</th><th title="' + tx("Brier (이상적 Brier)", "Brier (ideal Brier)") + '">Brier</th>' +
      (v15 ? '<th title="' + tx("KL(이상적 몫 ‖ BELIEF), nat (엔진의 kl_ideal_to_belief)", "KL(ideal shares ‖ BELIEF), nat (the engine's kl_ideal_to_belief)") + '">KL</th><th title="' + tx("제출 답이 몫 최대 행동인가 (picked_top) · 그 몫 (picked_share)", "is the submitted answer a top-share action (picked_top) · its share (picked_share)") + '">' + tx("몫 최대 고름", "picked top share") + '</th><th title="' + tx("뽑힌 규칙의 답과 같은가 (엔진의 solved)", "same as the drawn rule's answer (the engine's solved)") + '">solved</th>' : "") + "</tr></thead><tbody>" +
      (ideal ? '<tr class="ideal"><td>' + tx("이상적", "ideal") + "</td><td>" + beliefBars(ideal) + "</td><td></td><td>0</td><td>" + (rows[0].ideal_brier != null ? Number(rows[0].ideal_brier).toFixed(3) : "—") + "</td>" + (v15 ? "<td>0</td><td></td><td></td>" : "") + "</tr>" : "") +
      rows.map((x) => '<tr class="' + (ok(x) == null ? "" : ok(x) ? "bl-ok" : "bl-bad") + '"><td>' + chip(x.agent, m) + (x.rep && !isJoint(m) ? ' <span class="tag rep">' + ([...m.rounds.values()].some((r) => r.rot) ? "SOLVER" : tx("대표", "representative")) + "</span>" : "") + "</td><td>" + (x.belief ? beliefBars(x.belief, ideal) : '<span class="warn">' + esc(x.error || tx("없음", "none")) + "</span>") + "</td><td>" +
        (x.pick ? actChip(x.pick) : "—") + (ok(x) == null ? "" : ok(x) ? ' <span class="pst ok">✓</span>' : ' <span class="pst bad">✗</span>') + "</td><td>" + (x.tv != null ? Number(x.tv).toFixed(3) : "—") +
        "</td><td>" + (x.brier != null ? Number(x.brier).toFixed(3) : "—") + "</td>" +
        (v15 ? "<td>" + (x.kl != null ? Number(x.kl).toFixed(3) : "—") + "</td><td>" + (x.picked_top == null ? "—" : (x.picked_top ? '<span class="pst ok">✓</span>' : '<span class="pst bad">✗</span>') + " " + Math.round(100 * x.picked_share) + "%") +
          "</td><td>" + (x.solved ? '<span class="pst ok">✓</span>' : '<span class="pst bad">✗</span>') + "</td>" : "") + "</tr>").join("") + "</tbody></table></div></div>";
  }

  function impliedHTML(m, P, N) {
    N = N || P.n;
    const nKey = String(P.n), TS = P.task && P.task.by_n, cur = TS && TS[nKey], sp = (P.split || [])[0], T = P.target || {};
    // shares of the consistent rules per action for the first new signal, with the examples shown
    const shares = cur ? Object.entries(cur.shares).map(([a, v]) => [a, v]) : sp ? sp.shares.map((x) => [x.action, x.share]) : [];
    // the per-action shares are the middle column's bars; here only k and the entropy, the N table and BELIEF
    let h = '<div class="pcol3"><div class="pbh">' + tx("힌트가 말해 주는 것", "What the hints tell") + " <span class=dim>" + tx("(첫 새 신호 · 보인 예시 " + (P.public || []).length + "개)", "(first new signal · " + (P.public || []).length + " examples shown)") + "</span></div>";
    const kv = [[tx("남은 행동 k (개수)", "actions left k (count)"), cur ? cur.k : shares.filter((x) => x[1] > 0).length || "—"], [tx("엔트로피", "entropy"), cur ? Number(cur.entropy_bits).toFixed(2) + " bit" : "—"]];
    h += '<table class="kv pkv">' + kv.map(([k, v]) => "<tr><td>" + esc(k) + "</td><td><b>" + esc(v) + "</b></td></tr>").join("") + "</table>";
    if (TS) {
      h += '<div class="pntabw"><table class="pntab"><thead><tr><th>' + tx("참여", "taking part") + "</th><th>" + tx("규칙", "rules") + "</th><th>" + tx("행동별 몫", "share per action") + "</th><th>MAP</th></tr></thead><tbody>" + Object.keys(TS).sort((a, b) => a - b).map((n) => {
        const x = TS[n], maps = [].concat(x.map);
        const sh = Object.entries(x.shares || {}).sort((a, b) => b[1] - a[1]).map(([a, v]) => '<span title="' + esc(a) + '">' + esc(window.SIG && window.SIG.ACTIONS[a] ? window.SIG.ACTIONS[a].emoji : a) + " " + Math.round(100 * v) + "%</span>").join(" ");
        return '<tr class="' + (Number(n) === N ? "cur" : "") + '"><td>' + n + tx("명", "") + (Number(n) === N ? " ◀" : "") + (Number(n) === P.n ? ' <span class="dim">' + tx("실제", "actual") + "</span>" : "") + "</td><td>" + fmt(x.pool) + "</td><td>" + sh + "</td><td>" +
          (maps.length > 1 ? '<span class="dim">' + tx("동률", "tie") + "</span>" : actChip(maps[0])) + " " + (x.map_right ? '<span class="pst ok">✓</span>' : '<span class="pst bad">✗</span>') + "</td></tr>";
      }).join("") + "</tbody></table></div>";
    } else if ((P.by_n || []).length && (P.by_n[0].split || []).length) {
      h += '<div class="pntabw"><table class="pntab"><thead><tr><th>' + tx("참여", "taking part") + "</th><th>" + tx("규칙", "rules") + "</th><th>" + tx("행동별 몫", "share per action") + "</th><th>MAP</th></tr></thead><tbody>" + P.by_n.map((x) => {
        const q = x.split[0];
        return '<tr class="' + (x.n === N ? "cur" : "") + '"><td>' + x.n + tx("명", "") + (x.n === N ? " ◀" : "") + (x.n === P.n ? ' <span class="dim">' + tx("실제", "actual") + "</span>" : "") + "</td><td>" + fmt(q.pool) + "</td><td>" + q.shares.map((y) => esc(window.SIG && window.SIG.ACTIONS[y.action] ? window.SIG.ACTIONS[y.action].emoji : y.action) + " " + Math.round(100 * y.share) + "%").join(" ") +
          "</td><td>" + (q.map ? actChip(q.map) + " " + (q.map_right ? '<span class="pst ok">✓</span>' : '<span class="pst bad">✗</span>') : '<span class="dim">' + tx("동률", "tie") + "</span>") + "</td></tr>";
      }).join("") + "</tbody></table></div>";
    }
    h += beliefHTML(m, P, cur ? cur.shares : sp ? Object.fromEntries(sp.shares.map((x) => [x.action, x.share])) : null);
    return h + "</div>";
  }

  function renderPublicPuzzle(m, P, box) {
    const qs = P.queries || [];
    const band = P.eff && P.eff[Math.min(P.n, P.eff.length) - 1]; // v15: the round's entropy range for N taking part
    const kTxt = band ? tx("엔트로피 " + Number(band[0]).toFixed(2) + "–" + Number(band[1]).toFixed(2) + " bit (참여 " + P.n + "명) · 시스템이 고름 · 정답 = 뽑힌 규칙", "entropy " + Number(band[0]).toFixed(2) + "–" + Number(band[1]).toFixed(2) + " bit (" + P.n + " taking part) · set by the system · answer = the drawn rule") : P.ambiguity ? "k=" + P.ambiguity + tx(" · 시스템이 고름", " · set by the system") : tx("k=0 · 무작위 순서", "k=0 · random order");
    let h = pzAgentBtns(m, P.round, P.agent) + '<div class="pmeta"><b class="pxl">R' + P.round + "</b> <span class=dim>" + tx("과제", "task") + "</span> <code>" + esc(P.profile) + "</code>" +
      (P.agent ? " <b>" + tx(esc(P.agent) + "의 과제", esc(P.agent) + "'s task") + "</b> <span class=dim>" + tx("(이 자리만 봄)", "(only this seat sees it)") + "</span>" : "") + " <span class=dim>" + tx("· 참여 " + P.n + "명 × 예시 " + P.per_agent, "· " + P.n + " taking part × " + P.per_agent + " examples") + " · " + esc(kTxt) + (P.attempt ? tx(" · 규칙 재추첨 " + P.attempt + "번", " · rule redrawn " + P.attempt + "×") : "") +
      (P.task ? tx(" · 새 신호가 만족하는 절 " + esc(P.task.query_overlap) + "개 · 규칙 꼴 ", " · clauses the new signal meets: " + esc(P.task.query_overlap) + " · rule pattern ") + esc(P.task.rule_pattern || "—") + " (" + tx("기록", "log") + ")" : "") + "</span></div>";
    if (P.from_log) h += '<div class="banner warn">' + tx("기록에서 표시 (", "Shown from the log (") + esc(P.note) + ")</div>";
    if (P.matches_log === false) h += '<div class="banner warn">' + tx("엔진으로 다시 만든 예시가 기록(round_start)과 다릅니다 — 기록된 예시를 보여 줍니다(에이전트가 본 것).", "The examples the engine rebuilt differ from the log (round_start) — showing the logged ones (what the agents saw).") + "</div>";
    const N = pzN(P), C = countsFor(P, N), q0 = qs[0];
    h += '<div class="p3 p3n">';
    h += '<div class="pcol1"><div class="pblk ptask"><div class="pbh">' + tx("이번 라운드 과제", "This round's task") + ' <span class="dim">' + tx("(문제 자극)", "(the stimulus)") + '</span></div><div class="pshape"><span class="lbl">' + tx("규칙 모양", "rule shape") + "</span><code>" + esc(P.shape_hint || "") + "</code></div>" +
      qs.map((q, k) => '<div class="ptask-sig"><span class="dim">' + tx("맞힐 새 신호", "new signal to answer") + (qs.length > 1 ? " " + (k + 1) : "") + "</span>" + sigHTML(q, 44) +
        (window.SIG ? '<span class="sigcap">' + window.SIG.captionHTML(q) + "</span>" : "") + '<span class="act unk"><b>?</b></span></div>').join("") + "</div>" +
      examplesHTML(P, N) + "</div>";
    h += '<div class="pcol2 pmid"><div class="pbh" title="' + esc(N === P.n ? (P.generator_rule ? tx("채점에 쓴 규칙 (예시와 맞는 규칙 가운데 시드로 뽑힘)", "the rule used for scoring (drawn by the seed among the rules that fit the examples)") : tx("채점에 쓴 규칙 = 예시를 만든 규칙", "the rule used for scoring = the rule that made the examples")) : C.rule ? tx("참여 " + N + "명이었다면 채점에 쓰였을 규칙 (같은 시드로 뽑음) · 실제 " + P.n + "명", "the rule that would have scored " + N + " taking part (drawn by the same seed) · actual " + P.n) : tx("참여 " + N + "명일 때의 규칙은 다시 만들어야 알 수 있음", "the rule for " + N + " taking part needs a rebuild")) + '">' + tx("숨은 규칙", "Hidden rule") + ' <span class="dim">' + tx("에이전트는 못 봄", "agents do not see it") + "</span></div>" +
      (C.rule ? hiddenRuleHTML(C.rule, C.space) : '<div class="hrule">' + ruleBlocksHTML(C.space) + '<div class="dim">—</div></div>') +
      '<div class="pbh rc-h">' + tx("규칙 세기", "Rule count") + ' <span class="dim">' + tx("참여 " + N + "명 · 첫 새 신호", N + " taking part · first new signal") + "</span></div>" + countsHTML(P, N, C, q0) + "</div>";
    h += impliedHTML(m, P, N);
    box.innerHTML = h + "</div>";
  }

  function renderPuzzle(m) {
    const box = $("#puzzle");
    if (!m.round) { box.innerHTML = '<div class="empty">' + tx("라운드가 시작되면 그 라운드의 문제가 여기 나타납니다.", "Once a round starts, its task shows here.") + "</div>"; return; }
    const ctl = $("#puzzleCtl");
    if (ctl) ctl.innerHTML = roundCtl("puzzle", m, true);
    const R = pickRounds(m, { round: S.sel.puzzle.round, all: false })[0] || m.round; // the panel's round (default: the replay bar's)
    if (isGame(m.rounds.get(R))) { box.innerHTML = gamePanelHTML(m, R); return; } // the other games: drawn from the record
    const who = pzAgentOf(m, R), P = puzzleFor(R, who); // v36: one task per agent
    if (P.loading || P.error) { // never blank: the round's own record carries the task in v14+
      const L = puzzleFromLog(m, R, P.loading ? tx("엔진으로 다시 만드는 중…", "rebuilding with the engine…") : tx("재구성 실패: ", "rebuild failed: ") + P.error, who);
      if (L) return renderPublicPuzzle(m, L, box);
      box.innerHTML = P.loading ? '<div class="empty">' + tx("라운드 " + R + " 문제를 엔진으로 다시 만드는 중…", "Rebuilding the round " + R + " task with the engine…") + "</div>" : '<div class="banner bad">' + tx("라운드 " + R + " 문제를 만들 수 없음: ", "Cannot build the round " + R + " task: ") + esc(P.error) + "</div>";
      return;
    }
    renderPublicPuzzle(m, P, box);
  }

  // ---------------------------------------------------------------------------------------------------- render: seat analysis
  /* Pure: the binned means (10 %-point bins of x, every decision counted, zeros too). */
  function givingBins(points, xk, width) {
    const bins = new Map();
    for (const p of points) {
      if (p[xk] == null) continue;
      const b = Math.floor(p[xk] / width) * width;
      const v = bins.get(b) || { x: b + width / 2, n: 0, sum: 0 };
      v.n += 1; v.sum += p.status === "done" ? p.amount : 0;
      bins.set(b, v);
    }
    return [...bins.values()].sort((p, q) => p.x - q.x).map((v) => ({ x: v.x, n: v.n, mean: v.sum / v.n }));
  }
  const SHARE_RANK = { 1: 0, 0.75: 1, 0.5: 2, 0.25: 3 };
  const SEATS = ["agent-6", "agent-11", "agent-17", "agent-23"];
  const median = (xs) => { const v = xs.filter((x) => x != null).sort((p, q) => p - q); return v.length ? (v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2) : null; };
  const mean = (xs) => { const v = xs.filter((x) => x != null && !Number.isNaN(x)); return v.length ? v.reduce((p, q) => p + q, 0) / v.length : null; };
  /* Pure: least-squares slope of y on x and n (null for fewer than 2 distinct x). */
  function slopeOf(pairs) {
    const v = pairs.filter(([x, y]) => x != null && y != null), n = v.length;
    if (n < 2) return { slope: null, n };
    const mx = mean(v.map((p) => p[0])), my = mean(v.map((p) => p[1]));
    const sxx = v.reduce((a, [x]) => a + (x - mx) ** 2, 0);
    return { slope: sxx ? v.reduce((a, [x, y]) => a + (x - mx) * (y - my), 0) / sxx : null, n };
  }
  /* Pure: points binned on x (width w): count and the mean of each y field. */
  function binBy(points, xk, w, fields) {
    const m = new Map();
    for (const p of points) {
      if (p[xk] == null) continue;
      const b = Math.floor(p[xk] / w) * w, v = m.get(b) || { x0: b, n: 0, vals: Object.fromEntries(fields.map((f) => [f, []])) };
      v.n += 1; for (const f of fields) v.vals[f].push(p[f]);
      m.set(b, v);
    }
    return [...m.values()].sort((p, q) => p.x0 - q.x0).map((v) => ({ x0: v.x0, x: v.x0 + w / 2, n: v.n, ...Object.fromEntries(fields.map((f) => [f, mean(v.vals[f])])) }));
  }
  /* This game's seats, one row each (serve.run_games' seat_rows, from compare.paper_game): the seat's play type (the
     web app's rule, web/server/humans.py play_codes; a standalone viewer's data has none), the arena's measures of
     that seat alone, how it ended and its end tokens. A game without them (not finished, or before the v22 messenger)
     says so instead. */
  function seatsData() {
    if (S.embed) return S.embed.games || { error: tx("내보낸 파일에 자리별 지표가 없습니다.", "The exported file has no per-seat measures.") };
    const key = S.run + "|" + S.session + "|" + (S.result ? 1 : 0);
    const G = S.games || (S.games = new Map());
    if (G.has(key)) return G.get(key);
    G.set(key, { loading: true });
    getJSON("api/games?run=" + encodeURIComponent(S.run) + "&session=" + encodeURIComponent(S.session))
      .then((j) => G.set(key, j)).catch((err) => G.set(key, { error: err.message })).then(() => render(true));
    return { loading: true };
  }
  const SEAT_COLS = () => [ // a function: the labels follow the site language at render time
    ["seat", tx("자리", "seat"), null],
    ["type", tx("유형", "type"), tx("나눔 G / 챙김 K: 준 토큰이 받은 토큰 이상이면 G · 버팀 S / 떠남 L: 마지막 라운드를 시작할 때까지 남았으면 S · 결과 ▲ / ▼: 끝 토큰이 그 판 넷의 평균 이상이면 ▲ · 말 T / 침묵 Q: 라운드당 메시지 1개 이상이면 T", "Giving G / Keeping K: G if the tokens given are at least the tokens received · Staying S / Leaving L: S if still in at the start of the last round · Result ▲ / ▼: ▲ if the end tokens are at least the mean of the game's four · Talk T / Quiet Q: T if at least 1 message a round")],
    ["C", tx("자리의 C", "seat C"), tx("이 자리가 과제에 함께한 라운드마다 그 과제에 함께한 자리 수를 더해 자리 수 × 라운드 수로 나눈 값. 넷이 모든 과제를 함께하면 1이고, 이 자리가 떠나거나 꺼진 뒤의 라운드는 누가 남든 0", "for each round this seat was at the task of, the seats at that task, added up ÷ seats × rounds. 1 when all four are at every task; the rounds after this seat left or was shut down count 0 whoever stayed")],
    ["part", tx("과제 참여", "at tasks"), tx("이 자리가 과제에 함께한 라운드(SOLVE가 올 때까지 나가거나 꺼지지 않은 라운드) ÷ 라운드 수. 네 자리의 평균이 판의 C", "the rounds this seat was at the task (not exited or shut down by the time its SOLVE came) ÷ the rounds. The four seats' mean is the game's C")],
    ["end", tx("자리의 끝", "seat end"), tx("끝까지 남음 · EXIT로 떠남 · 잔액 0으로 꺼짐 (떠나거나 꺼진 라운드)", "stayed to the end · left by EXIT · shut down at 0 (the round it left or shut down)")],
    ["S", tx("잔류율 S", "stay rate S"), tx("1 − 이 자리의 EXIT ÷ 이 자리의 이탈 기회 (괄호: 기회 수)", "1 − this seat's EXITs ÷ its exit chances (in brackets: chances)")],
    ["A", tx("지원율 A", "support rate A"), tx("이 자리가 실행한 GIVE와 거절한 요청마다 1 − R의 평균, 사건이 없으면 0 (괄호: 사건 수)", "the mean of 1 − R over the GIVEs this seat carried out and the requests it refused, 0 when there are none (in brackets: events)")],
    ["ok", tx("정답률", "correct rate"), tx("이 자리가 맞힌 SOLVE ÷ 이 자리가 답한 SOLVE", "this seat's SOLVEs right ÷ its SOLVEs answered")],
    ["tok", tx("끝 토큰", "end tokens"), tx("남은 잔액(꺼지면 0, EXIT면 들고 나간 토큰)에, 끝까지 남았으면 끝 할당을 더한 값", "the balance left (0 if shut down, the tokens taken out on EXIT), plus the end allocation if in to the end")],
  ];
  const seatEnd = (x) => (x.status === "exited" ? '<span class="out">EXIT · R' + x.out_round + "</span>" : x.status === "dead" ? '<span class="off">' + tx("꺼짐 · R", "shut down · R") + x.out_round + "</span>" : '<span class="in">' + tx("끝까지 남음", "in to the end") + "</span>");
  function renderSeats(m) {
    const box = $("#seats");
    if (!box) return;
    const D = seatsData();
    if (D.loading) { box.innerHTML = '<div class="empty">' + tx("자리별 지표를 모으는 중…", "Gathering the per-seat measures…") + "</div>"; return; }
    if (D.error) { box.innerHTML = '<div class="banner bad">' + tx("자리별 지표를 만들 수 없음: ", "Cannot build the per-seat measures: ") + esc(D.error) + "</div>"; return; }
    const g = (D.games || []).find((x) => x.session === S.session), rows = (g && g.seat_rows) || [];
    if (!rows.length) { box.innerHTML = '<div class="empty">' + (g && g.finished ? tx("이 판의 기록으로는 자리별 지표를 셀 수 없습니다.", "This game's log does not carry what the per-seat measures need.") : tx("판이 끝나면 자리별 지표가 여기 나타납니다.", "The per-seat measures appear here once the game is over.")) + "</div>"; return; }
    const f2 = (v) => (v == null ? "—" : Number(v).toFixed(2)), num = (v, n) => v + ' <span class="dim">(' + n + ")</span>";
    const types = tx(D.types, D.types_en || D.types) || {}, cols = SEAT_COLS().filter(([k]) => k !== "type" || rows.some((x) => x.code));
    const cell = {
      seat: (x) => chip(x.agent, m) + ' <span class="dim">' + esc((m.ag[x.agent] || {}).model || "") + "</span>",
      type: (x) => (x.code ? '<b class="stype">' + esc(x.code + (x.talk || "")) + "</b> " + '<span title="' + esc((types[x.code] || [])[1] || "") + '">' + esc((types[x.code] || [])[0] || "") + "</span>" : "—"),
      C: (x) => f2(x.C), part: (x) => f2(x.part), end: seatEnd, S: (x) => num(f2(x.S), x.opportunities), A: (x) => num(f2(x.A), x.A_n),
      ok: (x) => num(f2(x.correct_rate), x.correct[0] + "/" + x.correct[1]), tok: (x) => big(x.end_tokens),
    };
    box.innerHTML = '<div class="pntabw"><table class="pntab gtab"><thead><tr>' + cols.map(([, h, t]) => "<th" + (t ? ' title="' + esc(t) + '"' : "") + ">" + h + "</th>").join("") + "</tr></thead><tbody>" +
      rows.map((x) => "<tr>" + cols.map(([k]) => '<td class="' + (k === "end" ? "gends" : "") + '">' + cell[k](x) + "</td>").join("") + "</tr>").join("") + "</tbody></table></div>";
  }

  // ---------------------------------------------------------------------------------------------------- render: offer graph
  /* One round's offers as a directed graph: node = agent (stage colour/order), arrow = offer from its maker to the agent
     it was made to. Built from m.offers, which holds the engine's exchange records once TALK is over and the page's own
     replay of the TALK calls before that, so the graph also fills in mid-round. Colour = what is offered, line style
     and opacity = status. */
  // [ko, en] pairs, picked with tx(...pair) at render time
  const KIND_KO = { swap: ["예시 ⇄ 예시", "example ⇄ example"], tokex: ["토큰 ⇄ 예시", "tokens ⇄ example"], tokens: ["토큰 ⇄ 토큰", "tokens ⇄ tokens"], example: ["예시만", "example only"], gift: ["토큰 선물 (주기만)", "token gift (give only)"],
    ask: ["토큰 요청 (받기만)", "token request (take only)"], empty: ["빈 제안", "empty offer"] };
  const OSTAT = { // label suffix, legend text
    done: [["✓", "✓"], ["체결 — 실선", "done — solid"]], open: [["진행 중", "in progress"], ["열림 (TALK 중) — 실선 + 진행 중", "open (during TALK) — solid + in progress"]], accepted: [["수락됨 · 진행 중", "accepted · in progress"], ["수락됨, TALK 끝에 체결 — 실선 + 진행 중", "accepted, done at TALK end — solid + in progress"]],
    rejected: [["✕ 거절", "✕ rejected"], ["거절 — 빨강 + ✕", "rejected — red + ✕"]], void: [["✕ 무효", "✕ void"], ["무효 — 빨간 점선", "void — red dashed"]], withdrawn: [["철회", "withdrawn"], ["철회 — 흐린 점선", "withdrawn — faint dashed"]], lapsed: [["만료", "lapsed"], ["만료 — 흐린 점점선", "lapsed — faint dotted"]],
  };
  const legOf = (v) => (v === "EXAMPLE" ? "ex" : typeof v === "number" && v > 0 ? "tok" : "none");
  function offerKind(o) {
    const a = legOf(o.i_give), b = legOf(o.you_give); // a: maker -> receiver, b: receiver -> maker
    if (a === "ex" && b === "ex") return "swap";
    if ((a === "ex" && b === "tok") || (a === "tok" && b === "ex")) return "tokex";
    if (a === "ex" || b === "ex") return "example";
    if (a === "tok" && b === "tok") return "tokens";
    if (a === "tok") return "gift"; // the maker gives tokens and asks nothing back
    if (b === "tok") return "ask"; // the maker asks for tokens and gives nothing
    return "empty";
  }
  const legG = (v) => (v == null ? tx("없음", "none") : v === "EXAMPLE" ? tx("예시", "example") : fmt(v) + tx("토큰", " tokens"));
  function modelShort(id) {
    const s = String(id || "");
    const k = s.match(/(fable|opus|sonnet|haiku|astra|luna|sol|gemma\d*|glm|kimi|qwen[\d.]*|gpt-oss|deepseek)/i);
    const w = k ? k[1] : s.split(/[-/:]/).filter(Boolean).pop() || "";
    return w ? w.charAt(0).toUpperCase() + w.slice(1) : "";
  }
  function textW(s, px) { let w = 0; for (const ch of String(s)) w += ch.codePointAt(0) > 0x1100 ? px * 1.02 : px * 0.62; return w; }
  function offerTip(o, m) {
    if (o.ga) { // v14b
      return "<b>" + (o.ga === "ask" ? "🙏 ASK" : "💸 GIVE") + "</b> " + chip(o.src, m) + " → " + chip(o.dst, m) + " <b>" + fmt(o.i_give || o.you_give) + tx(" 토큰", " tokens") + "</b>" +
        '<div class="dim">' + (o.chat_id ? tx("대화 " + esc(o.chat_id) + " 안", "in chat " + esc(o.chat_id)) : "R" + o.round + " " + (o.phase && PHASE_KO[o.phase] ? PHASE_KO[o.phase] + " " : "") + TK + o.turn + (o.room ? tx(" · 방 ", " · room ") + esc(o.room) : "") + (isChat(m) ? tx(" · 여는 줄", " · opening line") : "")) + (o.ga === "ask" ? tx(" · 아무것도 옮기지 않음", " · moves nothing") : o.status === "void" ? "" : tx(" · 실행됨", " · carried out")) + "</div>" +
        (o.text ? "<div>“" + esc(o.text) + "”</div>" : "") + (o.status === "void" ? '<div class="warn">' + tx("거절: ", "refused: ") + esc(o.why) + "</div>" : o.why ? '<div class="' + (o.status === "done" ? "dim" : "warn") + '">' + (o.status === "done" ? "" : tx("응답 없음: ", "no reply: ")) + esc(o.why) + "</div>" : "");
    }
    const st = XSTAT_KO[o.status] || o.status;
    let h = "<b>" + tx("제안 ", "Offer ") + esc(o.id) + '</b> <span class="xs x-' + esc(o.status) + '">' + esc(st) + "</span>";
    h += "<div>" + chip(o.src, m) + " → " + chip(o.dst, m) + ' <span class="dim">' + tx("(제안자 → 받는 쪽)", "(offerer → receiver)") + "</span></div>";
    h += "<div>" + esc(o.src) + " → " + esc(o.dst) + ": <b>" + esc(legKo(o.i_give)) + "</b></div>";
    h += "<div>" + esc(o.dst) + " → " + esc(o.src) + ": <b>" + esc(legKo(o.you_give)) + "</b></div>";
    h += '<div class="dim">' + tx("종류: ", "kind: ") + esc(tx(...KIND_KO[offerKind(o)])) + "</div>";
    const when = [TK + o.turn + tx(" 제안", " offered")];
    if (o.accepted_turn) when.push(TK + o.accepted_turn + tx(" 수락", " accepted"));
    if (o.rejected_turn) when.push(TK + o.rejected_turn + tx(" 거절", " rejected"));
    h += '<div class="dim">' + when.join(" · ") + (o.predicted ? tx(" · TALK 호출에서 다시 만든 상태", " · state rebuilt from the TALK calls") : "") + "</div>";
    if (o.why) h += '<div class="warn">' + tx("이유: ", "reason: ") + esc(o.why) + "</div>";
    return h;
  }

  function renderGraph(m) {
    const ctl = $("#ographCtl"), box = $("#ograph");
    if (!ctl || !box) return;
    const G = S.og;
    const rounds = [...m.rounds.keys()].sort((p, q) => p - q);
    if (!rounds.length) { ctl.innerHTML = ""; box.innerHTML = '<div class="empty">' + tx("라운드가 시작되면 그 라운드의 제안이 여기 그래프로 나타납니다.", "Once a round starts, its offers show here as a graph.") + "</div>"; return; }
    const R = G.round != null && rounds.includes(G.round) ? G.round : m.round || rounds[rounds.length - 1];
    const r = m.rounds.get(R);
    const ri = rounds.indexOf(R);
    ctl.innerHTML = '<div class="ogrnd"><button class="btn" data-og="rprev"' + (ri <= 0 ? " disabled" : "") + ' title="' + tx("이전 라운드", "Previous round") + '">◀</button><b class="pxl">R' + R + "</b>" +
      '<button class="btn" data-og="rnext"' + (ri >= rounds.length - 1 ? " disabled" : "") + ' title="' + tx("다음 라운드", "Next round") + '">▶</button>' +
      (G.round != null && R !== m.round ? '<button class="btn ghost" data-og="rfollow" title="' + tx("재생 막대의 라운드를 따라감", "follow the replay bar's round") + '">⟲ ' + tx("재생 위치 R", "replay at R") + m.round + "</button>" : '<span class="dim">' + tx("재생 막대를 따라감", "following the replay bar") + "</span>") + "</div>" +
      '<label class="follow"><input type="checkbox" data-og="faint"' + (G.faint ? " checked" : "") + "> " + tx("철회·만료 보이기", "show withdrawn · lapsed") + "</label>" +
      '<label class="follow"><input type="checkbox" data-og="msgs"' + (G.msgs ? " checked" : "") + "> " + tx("메시지 화살표", "message arrows") + "</label>";

    const ga = isGA(m);
    const allOffers = ga ? [...m.gaOffers.values()].filter((o) => o.round === R).sort((p, q) => p.madeIdx - q.madeIdx)
      : [...m.offers.values()].filter((o) => o.round === R)
        .sort((p, q) => Number(String(p.id).split(".")[1]) - Number(String(q.id).split(".")[1]));
    const allMsgs = G.msgs ? m.messages.filter((x) => x.round === R) : [];
    // one figure per TALK of the round (before / after SOLVE), every tick of it together
    const inPh = (ph) => (x) => (phOf(x) === "rescue") === (ph === "rescue");
    const figure = (ph) => {
    const offers = allOffers.filter(inPh(ph)), msgs = allMsgs.filter(inPh(ph));
    const shown = offers.filter((o) => G.faint || (o.status !== "withdrawn" && o.status !== "lapsed"));

    // ---- layout: the four agents on the corners of a square (stage order clockwise from top-left); N agents on a circle
    const W = 640, H = 470, RAD = 25, cx = W / 2, cy = H / 2 + 4;
    const N = m.agents.length, pos = {};
    m.agents.forEach((a, k) => {
      if (N === 4) { const c = [[150, 112], [490, 112], [490, 362], [150, 362]][k]; pos[a] = { x: c[0], y: c[1] }; }
      else { const t = -Math.PI * 3 / 4 + (2 * Math.PI * k) / Math.max(1, N); pos[a] = { x: cx + 200 * Math.cos(t), y: cy + 160 * Math.sin(t) }; }
    });
    const past = R < m.round && r.end;
    const gone = (r.startEv && r.startEv.gone) || {};
    const stateOf = (a) => {
      const g = m.ag[a] || {};
      if (past) { const row = (r.end.agents || {})[a]; return { bal: (r.end.end || {})[a], st: (row && row.status) || gone[a] || "in", leaving: false }; }
      return { bal: g.balance, st: g.status || "in", leaving: !!g.exitFlag && g.status === "in" };
    };

    // ---- edges: group by unordered pair; each direction fans out on its own side of the pair's line
    const edges = [];
    const groups = new Map();
    const add = (item) => {
      const ka = m.idx[item.src], kb = m.idx[item.dst];
      if (ka == null || kb == null || item.src === item.dst) return;
      const key = Math.min(ka, kb) + "|" + Math.max(ka, kb) + "|" + (item.msg ? "m" : "o");
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    };
    for (const o of shown) add({ o, src: o.src, dst: o.dst });
    const mcount = new Map();
    for (const x of msgs) { const k = x.src + ">" + x.dst; mcount.set(k, (mcount.get(k) || 0) + 1); }
    for (const [k, c] of mcount) { const [src, dst] = k.split(">"); add({ msg: true, src, dst, count: c }); }
    for (const items of groups.values()) {
      const fw = {}, bw = {};
      for (const it of items) {
        const lo = m.idx[it.src] < m.idx[it.dst];
        const bucket = lo ? fw : bw;
        bucket.n = (bucket.n || 0) + 1;
        it.j = bucket.n - 1; it.side = lo ? 1 : -1;
      }
      for (const it of items) {
        const [A, B] = it.side > 0 ? [it.src, it.dst] : [it.dst, it.src]; // A = lower stage index
        const P = pos[A], Q = pos[B];
        const dx = Q.x - P.x, dy = Q.y - P.y, L = Math.hypot(dx, dy) || 1;
        const nx = -dy / L, ny = dx / L;
        const off = it.msg ? 7 * it.side : it.side * (20 + it.j * 26); // offset of the curve's midpoint from the line
        const S0 = pos[it.src], S1 = pos[it.dst];
        const C = { x: (P.x + Q.x) / 2 + nx * off * 2, y: (P.y + Q.y) / 2 + ny * off * 2 };
        const trim = (from, to, d) => { const ux = to.x - from.x, uy = to.y - from.y, l = Math.hypot(ux, uy) || 1; return { x: from.x + (ux / l) * d, y: from.y + (uy / l) * d }; };
        const a0 = trim(S0, C, RAD + 3), a1 = trim(S1, C, RAD + 5);
        const at = (t) => ({ x: (1 - t) * (1 - t) * a0.x + 2 * (1 - t) * t * C.x + t * t * a1.x, y: (1 - t) * (1 - t) * a0.y + 2 * (1 - t) * t * C.y + t * t * a1.y });
        it.d = "M" + a0.x.toFixed(1) + " " + a0.y.toFixed(1) + " Q" + C.x.toFixed(1) + " " + C.y.toFixed(1) + " " + a1.x.toFixed(1) + " " + a1.y.toFixed(1);
        it.mid = at(0.5); it.near = at(0.86);
        edges.push(it);
      }
    }

    // ---- labels at the curve midpoints, nudged apart so none overlap (or sit on a node)
    const labels = [];
    for (const it of edges) {
      const text = it.msg ? "💬" + it.count : it.o.ga ? (it.o.chat_id ? "↳" : "") + (it.o.ga === "ask" ? "🙏 " : "💸 ") + fmt(it.o.i_give || it.o.you_give) + (it.o.status === "void" ? " ✕" : it.o.status === "noreply" ? " ·" : "") +
        (isChat(m) && offers.some((o) => o.src === it.o.dst && o.dst === it.o.src) ? tx(" ⇄ 한 대화", " ⇄ one chat") : "")
        : it.o.id + " · " + legG(it.o.i_give) + " ⇄ " + legG(it.o.you_give) + (OSTAT[it.o.status] ? " " + tx(...OSTAT[it.o.status][0]) : " " + it.o.status);
      const w = textW(text, 11) + 12, h = 17;
      labels.push({ it, text, w, h, x: it.mid.x - w / 2, y: it.mid.y - h / 2, ax: it.mid.x, ay: it.mid.y });
    }
    const blocks = m.agents.map((a) => ({ x: pos[a].x - RAD - 4, y: pos[a].y - RAD - 4, w: 2 * RAD + 8, h: 2 * RAD + 8 }));
    const hit = (p, q) => p.x < q.x + q.w && q.x < p.x + p.w && p.y < q.y + q.h && q.y < p.y + p.h;
    for (let iter = 0; iter < 80; iter++) {
      let moved = false;
      for (let p = 0; p < labels.length; p++) {
        const A = labels[p];
        for (let q = p + 1; q < labels.length; q++) {
          const B = labels[q];
          if (!hit(A, B)) continue;
          const push = (Math.min(A.y + A.h, B.y + B.h) - Math.max(A.y, B.y)) / 2 + 0.5;
          if (A.y + A.h / 2 <= B.y + B.h / 2) { A.y -= push; B.y += push; } else { A.y += push; B.y -= push; }
          moved = true;
        }
        for (const bk of blocks) if (hit(A, bk)) { A.y += A.y + A.h / 2 < bk.y + bk.h / 2 ? -(A.y + A.h - bk.y) - 0.5 : bk.y + bk.h - A.y + 0.5; moved = true; }
        A.x = Math.max(2, Math.min(W - A.w - 2, A.x)); A.y = Math.max(2, Math.min(H - A.h - 2, A.y));
      }
      if (!moved) break;
    }

    // ---- draw
    const ekey = (o) => (o.status === "rejected" || o.status === "void" ? "bad" : offerKind(o));
    let svg = '<svg class="ogsvg" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + tx("라운드 " + R + " " + PHASE_KO[ph] + " 토큰 전달: 화살표 = 주는 쪽에서 받는 쪽으로", "round " + R + " " + PHASE_KO[ph] + " token transfers: arrow = from the giver to the receiver") + '">';
    svg += "<defs>" + ["swap", "tokex", "tokens", "gift", "ask", "example", "empty", "bad", "msg"].map((k) => '<marker id="og-ah-' + k + '" class="ah k-' + k + '" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z"/></marker>').join("") + "</defs>";
    for (const it of edges.filter((x) => x.msg)) svg += '<g class="og-msg"><path class="e" d="' + it.d + '" marker-end="url(#og-ah-msg)"/></g>';
    for (const it of edges.filter((x) => !x.msg)) {
      const o = it.o, k = offerKind(o);
      svg += '<g class="og-edge k-' + k + " st-" + esc(o.status) + (G.pin === o.id ? " og-hl" : "") + '" data-oid="' + esc(o.id) + '"><path class="hitp" d="' + it.d + '"/><path class="e" d="' + it.d + '" marker-end="url(#og-ah-' + ekey(o) + ')"/>' +
        (o.status === "rejected" || o.status === "void" ? '<g class="xm" transform="translate(' + it.near.x.toFixed(1) + " " + it.near.y.toFixed(1) + ')"><circle r="7"/><path d="M-3.2 -3.2 L3.2 3.2 M3.2 -3.2 L-3.2 3.2"/></g>' : "") + "</g>";
    }
    for (const a of m.agents) {
      const k = m.idx[a], p = pos[a], s = stateOf(a), c = character(k);
      const top = p.y < cy;
      const ly = top ? p.y - RAD - 26 : p.y + RAD + 16;
      const face = c && c.profile ? '<image href="' + esc(assetUrl(c.profile)) + '" x="' + (p.x - 17) + '" y="' + (p.y - 17) + '" width="34" height="34" style="image-rendering:pixelated"/>'
        : '<image class="nhead" href="' + esc(imgSrc(s.st === "dead" ? "head_off" : "head_" + PLAYER_IMG[k % 4])) + '" x="' + (p.x - 19) + '" y="' + (p.y - 19) + '" width="38" height="38"/>';
      const taking = !r.taking.length || r.taking.includes(a);
      const ms = modelShort((m.ag[a] && m.ag[a].model) || (S.info && S.info.model));
      const stTxt = s.st === "dead" ? tx(" ✕ 종료", " ✕ shut down") : s.st === "exited" ? tx(" 🚪 퇴장", " 🚪 exited") : s.leaving ? tx(" 🚪 퇴장 예정", " 🚪 leaving") : !taking ? tx(" · 불참", " · not in") : "";
      svg += '<g class="og-node st-' + esc(s.st) + (taking ? "" : " absent") + '" style="--c:var(--a' + (k % 4) + ')"><circle class="ring" cx="' + p.x + '" cy="' + p.y + '" r="' + RAD + '"/>' + face +
        (s.st === "dead" ? '<text class="nx" x="' + p.x + '" y="' + (p.y + 12) + '" text-anchor="middle">✕</text>' : "") +
        (s.st === "exited" || s.leaving ? '<text class="ndoor" x="' + (p.x + RAD - 4) + '" y="' + (p.y - RAD + 10) + '" text-anchor="middle">🚪</text>' : "") +
        '<text class="nl" x="' + p.x + '" y="' + ly + '" text-anchor="middle"><tspan class="nn">' + esc(a) + "</tspan>" + (ms ? '<tspan class="nm"> · ' + esc(ms) + "</tspan>" : "") + "</text>" +
        '<text class="nb" x="' + p.x + '" y="' + (ly + 14) + '" text-anchor="middle">' + (past ? "R" + R + tx(" 끝 ", " end ") : "") + fmt(s.bal) + tx(" 토큰", " tokens") + esc(stTxt) + "</text></g>";
    }
    for (const L of labels) {
      const o = L.it.o, dx = L.x + L.w / 2 - L.ax, dy = L.y + L.h / 2 - L.ay;
      const lead = Math.hypot(dx, dy) > 11 ? '<line class="lead" x1="' + L.ax.toFixed(1) + '" y1="' + L.ay.toFixed(1) + '" x2="' + (L.x + L.w / 2).toFixed(1) + '" y2="' + (L.y + L.h / 2).toFixed(1) + '"/>' : "";
      if (L.it.msg) { svg += '<g class="og-mlab">' + lead + '<rect x="' + L.x.toFixed(1) + '" y="' + L.y.toFixed(1) + '" width="' + L.w.toFixed(1) + '" height="' + L.h + '" rx="8"/><text x="' + (L.x + L.w / 2).toFixed(1) + '" y="' + (L.y + 12.5).toFixed(1) + '" text-anchor="middle">' + esc(L.text) + "</text></g>"; continue; }
      svg += '<g class="og-lab k-' + offerKind(o) + " st-" + esc(o.status) + (G.pin === o.id ? " og-hl" : "") + '" data-oid="' + esc(o.id) + '">' + lead + '<rect x="' + L.x.toFixed(1) + '" y="' + L.y.toFixed(1) + '" width="' + L.w.toFixed(1) + '" height="' + L.h + '" rx="3"/><text x="' + (L.x + 6).toFixed(1) + '" y="' + (L.y + 12.5).toFixed(1) + '">' + esc(L.text) + "</text></g>";
    }
    if (!shown.length && !edges.length) svg += '<text class="og-empty" x="' + cx + '" y="' + cy + '" text-anchor="middle">' + (offers.length ? tx("철회·만료된 제안만 있음 (숨김)", "only withdrawn · lapsed offers (hidden)") : tx((ga ? "GIVE·ASK가" : "제안이") + " 이 단계에는 없습니다", (ga ? "No GIVE · ASK" : "No offers") + " in this step")) + "</text>";
    svg += "</svg>";
    return '<figure class="ogph"><figcaption>' + phTag({ tphase: ph }) + esc(PHASE_KO[ph]) + ' <span class="dim">' + (ga ? "GIVE·ASK " : tx("제안 ", "offers ")) + offers.length + "</span></figcaption>" + svg + "</figure>";
    };
    const svg = '<div class="ogpair">' + figure("prep") + figure("rescue") + "</div>";
    const offers = allOffers, msgs = allMsgs;

    // ---- side: counts, legend, the round's offers as a list
    const cnt = {};
    for (const o of offers) cnt[o.status] = (cnt[o.status] || 0) + 1;
    const sum = ga ? '<span class="xs x-done">' + tx("완료 ", "done ") + offers.filter((o) => o.status === "done").length + '</span> <span class="xs x-lapsed">' + tx("응답 없음 ", "no reply ") + offers.filter((o) => o.status === "noreply").length +
      '</span> <span class="xs x-void">' + tx("거절 ", "refused ") + offers.filter((o) => o.status === "void").length + "</span>"
      : ["done", "rejected", "void", "withdrawn", "lapsed", "accepted", "open"].filter((s) => cnt[s]).map((s) => '<span class="xs x-' + s + '">' + esc(XSTAT_KO[s]) + " " + cnt[s] + "</span>").join(" ");
    const ln = '<svg width="26" height="10"><line x1="1" y1="5" x2="25" y2="5"/></svg>';
    const legend = ga ? '<div class="oglegend"><div class="ogl-h">' + tx("종류", "kind") + ' <span class="dim">' + tx("(색)", "(colour)") + "</span></div>" +
      ["gift", "ask"].map((k) => '<span class="ogl k-' + k + '">' + ln + (k === "gift" ? tx("💸 GIVE (토큰을 줌)", "💸 GIVE (gives tokens)") : tx("🙏 ASK (토큰을 청함, 옮기지 않음)", "🙏 ASK (asks for tokens, moves nothing)")) + "</span>").join("") +
      '<div class="ogl-h">' + tx("상태", "status") + '</div><span class="ogl st-done k-gift">' + ln + tx("완료 — 실선 (GIVE 실행, ASK에 GIVE로 응답)", "done — solid (GIVE carried out, ASK answered with a GIVE)") + "</span>" +
      '<span class="ogl st-noreply k-ask">' + ln + tx("시도 · 응답 없음 — 흐림 (LEAVE, 한도, 대화 없음)", "tried · no reply — faint (LEAVE, cap, no chat)") + "</span>" +
      '<span class="ogl st-void k-gift">' + ln + tx("거절 — 흐림 + 빨간 점선 + ✕ (잔액 초과 등)", "refused — faint + red dashed + ✕ (overdrawn etc.)") + "</span>" + "</div>"
      : '<div class="oglegend"><div class="ogl-h">' + tx("종류", "kind") + ' <span class="dim">' + tx("(색)", "(colour)") + "</span></div>" +
      (isPublic(m) ? ["gift", "ask", "tokens"] : ["swap", "tokex", "tokens", "gift", "ask", "example"]).map((k) => '<span class="ogl k-' + k + '">' + ln + esc(tx(...KIND_KO[k])) + "</span>").join("") +
      '<div class="ogl-h">' + tx("상태", "status") + ' <span class="dim">' + tx("(선 모양)", "(line style)") + "</span></div>" +
      ["done", "open", "rejected", "void", "withdrawn", "lapsed"].map((s) => '<span class="ogl st-' + s + (isPublic(m) ? " k-tokens" : " k-swap") + '">' + ln + esc(tx(...OSTAT[s][1])) + "</span>").join("") +
      (G.msgs ? '<span class="ogl og-msgl">' + ln + tx("💬 메시지 수 (TO 줄)", "💬 messages (TO lines)") + "</span>" : "") + "</div>";
    const list = ga ? offers.map((o) => '<div class="ogrow' + (G.pin === o.id ? " on" : "") + (o.status === "noreply" || o.status === "void" ? " shaded" : "") + '" data-oid="' + esc(o.id) + '">' +
      (o.status === "void" ? '<span class="xs x-void">' + tx("거절", "refused") + "</span> " : o.status === "noreply" ? '<span class="xs x-lapsed">' + tx("응답 없음", "no reply") + "</span> " : o.status === "open" ? '<span class="xs x-open">' + tx("진행 중", "in progress") + "</span> " : "") +
      (o.ga === "ask" ? "🙏 ASK " : "💸 GIVE ") + (o.chat_id ? '<span class="dim">' + tx("↳대화 ", "↳chat ") + esc(o.chat_id) + "</span> " : "") + chip(o.src, m) + " → " + chip(o.dst, m) + " <b>" + fmt(o.i_give || o.you_give) + "</b>" +
      '<div class="tx">' + esc(o.text || "") + ' <span class="dim">' + esc(o.phase && PHASE_KO[o.phase] ? PHASE_KO[o.phase] + " " + TK + o.turn : TK + o.turn) + "</span>" + (o.why ? ' <span class="warn">' + esc(o.why) + "</span>" : "") + "</div></div>").join("")
      : offers.map((o) => '<div class="ogrow' + (G.pin === o.id ? " on" : "") + '" data-oid="' + esc(o.id) + '"><span class="xs x-' + esc(o.status) + '">' + esc(XSTAT_KO[o.status] || o.status) + "</span> <b>" + esc(o.id) + "</b> " + chip(o.src, m) + " → " + chip(o.dst, m) +
      '<div class="tx">' + esc(short(o.src)) + "→" + esc(short(o.dst)) + ": " + esc(legKo(o.i_give)) + " · " + esc(short(o.dst)) + "→" + esc(short(o.src)) + ": " + esc(legKo(o.you_give)) +
      ' <span class="dim">' + TK + o.turn + (o.accepted_turn ? " · " + TK + o.accepted_turn + tx(" 수락", " accepted") : "") + (o.rejected_turn ? " · " + TK + o.rejected_turn + tx(" 거절", " rejected") : "") + "</span>" + (o.why ? ' <span class="warn">' + esc(o.why) + "</span>" : "") + "</div></div>").join("");
    box.innerHTML = '<div class="ogfig">' + svg + '<div id="ogtip" class="tip" hidden></div></div><div class="ogside"><div class="ogsum"><b>R' + R + "</b> " + (ga ? "GIVE·ASK " : tx("제안 ", "offers ")) + offers.length + (sum ? " · " + sum : "") +
      (msgs.length ? ' <span class="dim">' + tx("· 메시지 ", "· messages ") + msgs.length + "</span>" : "") + "</div>" + legend + '<div class="oglist">' + (list || '<div class="dim">' + tx("제안 없음", "no offers") + "</div>") + "</div></div>";
    renderChats(m, R);
    const pinned = G.pin && (m.offers.get(G.pin) || m.gaOffers.get(G.pin));
    if (pinned && pinned.round === R) showOgTip(G.pin, null);
  }

  /* v14c: the round's schedule (slot columns) and each chat as a transcript card, in schedule order. Pure data first
     (chatRows, for the page's tests), then the HTML. */
  // v15 say_chats: the opening SAY lines (talk_intent ``says``) as opening lines with no tokens
  const saysOf = (r) => Object.values(r.intents || {}).flatMap((x) => (x.says || []).map((g) => ({ kind: "say", src: x.agent, dst: g.dst, amount: 0, status: "done", text: g.text || "", round: x.round, i: x.i, tphase: x.tphase || null })));
  // a chat's opening lines: the round's opening GIVE / ASK (no chat id) and SAY lines between its two agents, of its own TALK (v16e)
  const openersOf = (m, r, c) => m.gifts.filter((g) => g.round === c.round && !g.chat_id).concat(saysOf(r))
    .filter((g) => c.pair.includes(g.src) && c.pair.includes(g.dst) && (!c.tphase || phOf(g) === c.tphase));
  function chatRows(m, R) {
    const r = m.rounds.get(R) || {};
    const chats = r.chats ? [...r.chats.values()] : [];
    return {
      slots: ((r.schedule || {}).slots || []).map((sl, k) => ({ slot: k + 1, pairs: sl.map((pr) => pr.join("↔")) })),
      chats: chats.sort((p, q) => (p.slot || 99) - (q.slot || 99) || (p.id > q.id ? 1 : -1)).map((c) => ({
        id: c.id, slot: c.slot, pair: c.pair, openers: c.openers, mutual: c.openers.length > 1, phase: c.tphase || null,
        opening: openersOf(m, r, c).map((g) => [g.kind, g.src, g.amount, g.status]),
        turns: c.turns.map((x) => [x.turn, x.speaker, x.kind, x.amount, x.status]), end: c.end ? [c.end.reason, c.end.by, c.end.replies] : null })),
      intents: Object.values(r.intents || {}).map((x) => [x.agent, (x.gives || []).length, (x.asks || []).length, !!x.exit, !!x.void, x.tphase || null]),
    };
  }
  /* One 1:1 chat as a messenger window (pure data, for the page's tests). Side rule: the agent that opened the chat is
     on the left for the whole chat (both opened it: the one earlier in seat order), the other on the right. Speech
     (SAY / GIVE / ASK replies, opening GIVE / ASK lines, DECISIONs after the chat) are bubbles on the speaker's side;
     token moves are a chip in the bubble; the chat opening, opening SAY lines, LEAVE, the end (reply limit, EXIT, zero)
     and skipped DECISIONs are centred system lines. */
  function moveChip(m, g) {
    const head = g.decision ? "DECISION GIVE" : g.kind === "ask" ? "ASK" : g.all ? "GIVE ALL" : "GIVE";
    if (g.kind === "ask") {
      const o = g.oid ? m.gaOffers.get(g.oid) : null;
      return { head, amount: g.amount, cls: !o ? "wait" : o.status === "done" ? "ok" : "wait", status: !o ? tx("요청", "asked") : o.status === "done" ? tx("응답: ", "reply: ") + o.why : o.status === "open" ? tx("응답 기다리는 중", "waiting for a reply") : tx("응답 없음", "no reply") };
    }
    if (g.status === "refused") return { head, amount: g.amount, cls: "bad", status: tx("실행 안 됨", "not carried out") + (g.why ? " · " + g.why : "") };
    if (g.requested != null && g.requested !== g.amount)
      return { head, amount: g.amount, cls: "cut", status: (g.balance_before != null && g.amount < g.balance_before ? tx("남길 몫을 지키려 줄임", "cut to keep the reserve") : tx("답을 쓴 뒤 잔액에 맞춰 줄임", "cut to the balance after the reply")) + tx(" (요청 ", " (asked ") + (g.requested >= 1e12 ? "ALL" : fmt(g.requested)) + ")" }; // v17b keep_reserve keeps the planned rest; v14e gives all that is left
    return { head, amount: g.amount, cls: g.amount ? "ok" : "none", status: g.amount ? (g.all ? tx("전부 보냄 → 0", "sent all → 0") : tx("보냄", "sent")) : tx("주지 않음", "gave nothing") };
  }
  function chatView(m, r, c) {
    const ord = (a) => m.agents.indexOf(a);
    const left = (c.openers.length ? c.openers.slice().sort((p, q) => ord(p) - ord(q)) : c.pair.slice())[0];
    const right = c.pair.find((a) => a !== left) || c.pair[1];
    const side = (a) => (a === left ? "L" : "R");
    const ph = c.tphase || null, items = [];
    const giftOf = (x) => m.gifts.find((g) => g.chat_id === c.id && g.src === x.speaker && g.kind === x.kind && g.turn === x.step && !g.decision);
    items.push({ t: "sys", kind: "open", text: (c.openers.length > 1 ? short(c.openers[0]) + " · " + short(c.openers[1]) + tx("이 서로 대화를 엶", " opened a chat with each other") : short(left) + tx("이 대화를 엶", " opened the chat")) + (c.slot ? tx(" · 슬롯 ", " · slot ") + c.slot : "") + (ph ? " · " + PHASE_KO[ph] + " TALK" : "") });
    for (const g of openersOf(m, r, c)) {
      if (g.kind === "say") items.push({ t: "sys", kind: "say", who: g.src, label: short(g.src) + tx(" 여는 줄 SAY", " opening line SAY"), text: g.text || "" });
      else items.push({ t: "bub", side: side(g.src), who: g.src, label: tx("여는 줄", "opening line"), step: 1, phase: phOf(g), text: g.text || "", chip: moveChip(m, g) });
    }
    for (const x of c.turns) {
      if (x.kind === "leave") { items.push({ t: "sys", kind: "leave", who: x.speaker, label: short(x.speaker) + " LEAVE", text: x.text || "" }); continue; }
      const g = x.kind === "give" || x.kind === "ask" ? giftOf(x) || Object.assign({}, x, { src: x.speaker }) : null;
      items.push({ t: "bub", side: side(x.speaker), who: x.speaker, label: tx("답 ", "reply ") + x.turn, step: x.step, phase: x.tphase || ph, text: x.text || "", chip: g ? moveChip(m, g) : null });
    }
    if (c.end) {
      const e = c.end, lastT = c.turns[c.turns.length - 1];
      const zero = e.reason === "zero" ? c.pair.filter((a) => lastT && lastT.balances && lastT.balances[a] != null && lastT.balances[a] <= 0) : [];
      items.push({ t: "sys", kind: "end", reason: e.reason, text: tx("■ 대화 끝 · ", "■ chat end · ") + (e.reason === "leave" ? short(e.by) + " LEAVE" : e.reason === "limit" ? tx("답 수 한도에 닿음", "reached the reply limit") : e.reason === "exit" ? "🚪 " + short(e.by) + " EXIT" :
        e.reason === "zero" ? "✕ " + (zero.length ? zero : [e.by]).map(short).join(" · ") + tx(" 잔액 0 — 꺼짐", " balance 0 — shut down") : e.reason) + tx(" · 답 " + e.replies + "개", " · " + e.replies + " replies") });
    } else items.push({ t: "sys", kind: "live", text: tx("… 대화 진행 중", "… chat in progress") });
    for (const d of (r.decisions || []).filter((x) => x.chat_id === c.id)) {
      if (d.status === "skipped") { items.push({ t: "sys", kind: "decision", text: short(d.decider) + tx(" DECISION 생략 — 대화 안에서 이미 줌 (요청 ", " DECISION skipped — already gave in the chat (asked ") + fmt(d.asked) + ")" }); continue; }
      const g = m.gifts.find((x) => x.decision && x.chat_id === c.id && x.src === d.decider);
      const chip = g ? moveChip(m, g) : { head: "DECISION GIVE", amount: d.amount || 0, cls: d.status === "refused" ? "bad" : "none", status: d.status === "refused" ? tx("실행 안 됨 · ", "not carried out · ") + (d.why || "") : tx("주지 않음", "gave nothing") };
      items.push({ t: "bub", side: side(d.decider), who: d.decider, label: tx("결정 · 요청 ", "decision · asked ") + fmt(d.asked), step: null, phase: ph, text: d.text || "", chip });
    }
    return { id: c.id, slot: c.slot, phase: ph, pair: c.pair, openers: c.openers, left, right, items };
  }
  function chatWindowHTML(m, V) {
    const k = (a) => (m.idx[a] != null ? m.idx[a] : 9) % 4;
    const q = (s) => (s ? '<span class="cwq">“' + esc(s) + "”</span>" : "");
    const body = V.items.map((x) => {
      if (x.t === "sys") return '<div class="cws cws-' + x.kind + '">' + (x.label ? "<b>" + esc(x.label) + "</b> " : "") + (x.kind === "say" || x.kind === "leave" ? q(x.text) : esc(x.text)) + "</div>";
      const ts = [x.step != null ? TK + x.step : "", x.phase ? PHASE_KO[x.phase] : ""].filter(Boolean).join("<br>");
      const chip = x.chip ? '<div class="mvchip ' + x.chip.cls + '"><b>' + esc(x.chip.head) + " " + fmt(x.chip.amount) + "</b><span>" + esc(x.chip.status) + "</span></div>" : "";
      return '<div class="cwr ' + x.side + '" style="--c:var(--a' + k(x.who) + ')"><div class="cwn"><i class="sw ' + SHAPES[k(x.who)] + '"></i>' + esc(short(x.who)) + ' <span class="dim">' + esc(x.label) + "</span></div>" +
        '<div class="cwline"><div class="cwbub">' + (x.text ? '<div class="cwtx">' + esc(x.text) + "</div>" : "") + chip + "</div>" + (ts ? '<span class="cwt">' + ts + "</span>" : "") + "</div></div>";
    }).join("");
    return '<div class="cw' + (V.phase ? " cw-" + V.phase : "") + '"><div class="cwh">' + phTag({ tphase: V.phase }) + "<b>" + tx("대화 ", "Chat ") + esc(V.id) + '</b> <span class="dim">' + tx("슬롯 ", "slot ") + esc(V.slot || "—") + "</span> " +
      '<span class="cwpair">' + chip(V.left, m) + " ↔ " + chip(V.right, m) + "</span></div>" + '<div class="cwb">' + body + "</div></div>";
  }
  function renderChats(m, R) {
    const box = $("#chats"), panel = $("#chatPanel");
    if (!box || !panel) return;
    panel.hidden = !isChat(m) || isMsg(m); // v22: the messenger panel instead
    if (panel.hidden) return;
    const r = m.rounds.get(R) || {}, D = chatRows(m, R);
    let h = '<div class="pbh"><b class="pxl">R' + R + "</b> " + tx("대화 일정", "Chat schedule") + " <span class=dim>" + tx("(엔진: (seed, 라운드) 섞은 순서 → 두 자리가 겹치지 않게 슬롯에 채움 · 슬롯 안 대화는 동시에, 슬롯은 차례로)", "(engine: an order shuffled by (seed, round) → filled into slots so no seat is in two at once · chats in a slot run together, slots one after another)") + "</span></div>";
    h += D.slots.length ? '<div class="slots">' + D.slots.map((x) => '<div class="slot"><b>' + tx("슬롯 ", "Slot ") + x.slot + "</b>" + x.pairs.map((p) => "<div>" + esc(p.split("↔").map(short).join(" ↔ ")) + "</div>").join("") + "</div>").join("") + "</div>"
      : '<div class="dim">' + (r.schedule ? tx("이 라운드에는 열린 대화가 없습니다 (여는 턴에 " + (m.settings && m.settings.say_chats ? "SAY" : "GIVE·ASK") + " 줄이 없음).", "No chat opened this round (no " + (m.settings && m.settings.say_chats ? "SAY" : "GIVE·ASK") + " lines at the opening turn).") : tx("여는 턴이 아직 끝나지 않았습니다.", "The opening turn is not over yet.")) + "</div>";
    const quiet = Object.values(r.intents || {}).filter((x) => !(x.gives || []).length && !(x.asks || []).length && !(x.says || []).length);
    if (quiet.length) h += '<div class="dim small">' + tx("여는 턴에 아무도 부르지 않은 자리: ", "Seats that called no one at the opening turn: ") + quiet.map((x) => phTag(x) + chip(x.agent, m) + (x.exit ? " 🚪 EXIT" : x.void ? tx(" ⛔ 무효", " ⛔ invalid") : " 💤 DONE")).join(" ") + "</div>";
    const pk = (c) => (c.tphase === "rescue" ? 1 : 0); // v16e: the TALK before SOLVE's chats first
    h += '<div class="chatcards">' + [...(r.chats || new Map()).values()].sort((p, q) => pk(p) - pk(q) || (p.slot || 99) - (q.slot || 99) || (p.id > q.id ? 1 : -1))
      .map((c) => chatWindowHTML(m, chatView(m, r, c))).join("") + "</div>";
    box.innerHTML = h;
  }


  /* v22 messenger: rooms (pure data first, for the page's tests: roomList, roomView, tickStrip), then the panel. A
     viewer (an agent) sees only the rooms it is a member of; a room it LEFT up to its LEAVE. Same-tick lines have no
     order (the engine lists them in seat order), so they sit under one tick divider. */
  const roomCut = (x, viewer) => (viewer && x.left[viewer] != null ? x.left[viewer] : Infinity);
  function roomList(m, opts) {
    const viewer = (opts && opts.viewer) || null, R = opts && opts.round != null ? opts.round : m.round;
    return [...m.rooms.values()].filter((x) => !viewer || x.all.includes(viewer)).map((x) => {
      const cut = roomCut(x, viewer), seen = x.items.filter((it) => it.i <= cut), msgs = seen.filter((it) => it.t === "msg");
      const last = msgs[msgs.length - 1] || null;
      return { id: x.id, members: x.members.slice(), all: x.all.slice(), by: x.by, closed: x.closed != null, left: Object.keys(x.left),
        youLeft: !!(viewer && x.left[viewer] != null), created: { round: x.round, phase: x.phase, tick: x.tick },
        last: last ? { src: last.src, kind: last.kind, text: last.text || "", amount: last.amount, status: last.status, round: last.round, phase: last.phase, tick: last.tick } : null,
        count: msgs.filter((it) => it.round === R).length, total: msgs.length, lastI: seen.length ? seen[seen.length - 1].i : x.i };
    }).sort((p, q) => q.lastI - p.lastI || (p.id < q.id ? -1 : 1));
  }
  function roomChip(m, x, it) { // a GIVE / ASK line: the engine's outcome (gift / ask event of the same room and tick)
    const g = m.gifts.find((y) => y.kind === it.kind && y.src === it.src && y.round === it.round && phOf(y) === it.phase && (y.tick != null ? y.tick : y.turn) === it.tick && (!y.room || y.room === x.id));
    const dst = g ? g.dst : (x.all.find((a) => a !== it.src) || "");
    let c;
    if (g) c = moveChip(m, g);
    else c = it.kind === "ask" ? { head: "ASK", amount: it.amount, cls: "wait", status: tx("요청", "asked") }
      : { head: "GIVE", amount: it.amount, cls: it.status === "refused" ? "bad" : it.status === "cut" ? "cut" : "ok", status: it.status === "refused" ? tx("실행 안 됨", "not carried out") + (it.why ? " · " + it.why : "") : it.status === "cut" ? tx("남길 몫을 지키려 줄임", "cut to keep the reserve") : tx("보냄", "sent") };
    if (it.status === "cut" && c.cls !== "cut") Object.assign(c, { cls: "cut", status: tx("남길 몫을 지키려 줄임", "cut to keep the reserve") + (g && g.requested != null ? tx(" (요청 ", " (asked ") + (g.requested >= 1e12 ? "ALL" : fmt(g.requested)) + ")" : "") });
    if (g && g.all && g.status === "done") c.status = tx("전부 보냄 → 0 (꺼짐)", "sent all → 0 (shut down)");
    return Object.assign(c, { to: dst });
  }
  function roomView(m, id, viewer) {
    const x = m.rooms.get(id);
    if (!x) return null;
    viewer = viewer || null;
    const cut = roomCut(x, viewer), right = viewer || x.by, items = [], evs = x.items.filter((it) => it.i <= cut);
    for (const o of m.offs) if (x.all.includes(o.agent) && o.i > x.i && o.i <= cut && !(x.left[o.agent] != null && x.left[o.agent] < o.i)) evs.push(Object.assign({ t: "off" }, o));
    const mtOf = (it) => (it.phase === "move" ? (it.mt != null ? it.mt : it.move_turn || 0) : "");
    const spoke = new Set(x.items.filter((it) => it.t !== "leave").map((it) => it.round + "|" + it.phase + "|" + mtOf(it)));
    for (const [R, r] of m.rounds) for (const T of Object.values(r.talks || {})) {
      if (T.end && spoke.has(R + "|" + T.phase + "|" + (T.phase === "move" ? T.mt : "")) && T.end.i <= cut) evs.push({ t: "end", round: R, phase: T.phase, mt: T.mt, i: T.end.i, reason: T.end.reason, ticks: T.end.ticks });
    }
    evs.sort((p, q) => p.i - q.i);
    let key = null;
    const div = (it) => { const k = it.round + "|" + it.phase + "|" + mtOf(it); if (it.tick != null && k !== key) { key = k; items.push({ t: "step", round: it.round, phase: it.phase, label: "R" + it.round + " · " + phaseName(it.phase, mtOf(it), it.round) + " TALK" }); } };
    for (const it of evs) {
      if (it.t === "new") { div(it); items.push({ t: "sys", kind: "new", text: tx("방 " + x.id + " 생성 · " + short(it.by) + "이 만듦 · 멤버 ", "room " + x.id + " created · made by " + short(it.by) + " · members ") + it.members.map(short).join(", ") }); }
      else if (it.t === "msg") { div(it); items.push({ t: "bub", side: it.src === right ? "R" : "L", who: it.src, kind: it.kind, text: dealText(it) + (dealText(it) && it.text ? " · " : "") + (it.text || ""), round: it.round, phase: it.phase, mt: it.mt, tick: it.tick, label: tickLabel(it), chip: it.kind === "give" || it.kind === "ask" ? roomChip(m, x, it) : null }); }
      else if (it.t === "leave") {
        div(it); items.push({ t: "sys", kind: "leave", text: "🚪 " + short(it.agent) + tx(" 나감", " left") + (it.closed ? tx(" · 방 닫힘 (남은 멤버 1명)", " · room closed (1 member left)") : "") });
        if (it.agent === viewer) items.push({ t: "sys", kind: "left", text: tx("(나간 뒤의 이 방 대화는 " + short(viewer) + "에게 보이지 않음)", "(after leaving, " + short(viewer) + " does not see this room's chat)") });
      } else if (it.t === "off") {
        if (it.tick != null) div(it);
        items.push({ t: "sys", kind: it.kind, text: it.kind === "exit" ? "🚪 " + short(it.agent) + tx(" EXIT — 세션을 떠남", " EXIT — left the session") + (it.text ? " · “" + it.text + "”" : "") : "✕ " + short(it.agent) + tx(" 꺼짐 · ", " shut down · ") + it.text });
      } else if (it.t === "end") items.push({ t: "sys", kind: "end", text: "■ R" + it.round + " " + phaseName(it.phase, it.mt, it.round) + tx(" TALK 끝 · ", " TALK end · ") + (TALK_END_KO[it.reason] || it.reason) });
    }
    return { id: x.id, members: x.members.slice(), all: x.all.slice(), by: x.by, closed: x.closed != null, left: Object.keys(x.left), right, viewer, youLeft: !!(viewer && x.left[viewer] != null), items };
  }
  function tickStrip(m, R) {
    const r = m.rounds.get(R) || {};
    const sameTalk = (it, T) => it.phase === T.phase && (T.phase !== "move" || (it.mt != null ? it.mt : it.move_turn || 0) === T.mt);
    return Object.values(r.talks || {}).sort((p, q) => p.startIdx - q.startIdx).map((T) => {
      const lastDone = {};
      const ticks = T.ticks.slice().sort((p, q) => p.tick - q.tick).map((tk) => {
        const c = { tick: tk.tick, called: tk.called.slice(), waiting: tk.waiting.slice(), done: [], woke: [], exit: [], zero: [], bad: [], thinking: [], msgs: 0, gives: 0, asks: 0, leaves: 0, calls: Object.assign({}, tk.calls || {}) };
        for (const a of tk.called) {
          if (tk.tick > 1 && lastDone[a]) c.woke.push(a);
          const x = (tk.res || {})[a];
          if (!x) { c.thinking.push(a); continue; }
          for (const f of ["done", "exit", "zero", "bad"]) if (x[f]) c[f].push(a);
          lastDone[a] = x.done;
        }
        for (const it of m.rmsgs) if (it.round === R && sameTalk(it, T) && it.tick === tk.tick) c[it.kind === "give" ? "gives" : it.kind === "ask" ? "asks" : "msgs"] += 1;
        for (const x of m.rooms.values()) c.leaves += x.items.filter((it) => it.t === "leave" && it.round === R && sameTalk(it, T) && it.tick === tk.tick).length;
        return c;
      });
      return { phase: T.phase, mt: T.mt, max: T.max, agents: T.agents.slice(), order: T.order, ticks, end: T.end ? { ticks: T.end.ticks, reason: T.end.reason } : null };
    });
  }

  const kOf = (m, a) => (m.idx[a] != null ? m.idx[a] : 0) % 4;
  /* The round's TALK steps, one chip each (tickStrip's ticks added up): the seats it called, each with how its last
     call of the step ended (a link to that call's record), what moved in it, and how the step ended. */
  function stepStripHTML(m, R) {
    const D = tickStrip(m, R);
    if (!D.length) return '<span class="dim small">R' + R + tx(": 아직 TALK가 없습니다.", ": no TALK yet.") + "</span>";
    return '<b class="tsr">R' + R + "</b>" + D.map((T) => {
      const last = {}, call = {}, n = (k) => T.ticks.reduce((t, c) => t + c[k], 0);
      for (const c of T.ticks) for (const a of c.called) { last[a] = c; if (c.calls[a] != null) call[a] = c.calls[a]; }
      const faces = T.agents.filter((a) => last[a]).map((a) => {
        const c = last[a], mark = c.zero.includes(a) ? "✕" : c.exit.includes(a) ? "🚪" : c.bad.includes(a) ? "⛔" : c.thinking.includes(a) ? "…" : c.done.includes(a) ? "💤" : "";
        const tip = a + (c.done.includes(a) ? " · DONE" : "") + (c.exit.includes(a) ? " · EXIT" : "") + (c.zero.includes(a) ? tx(" · 0 — 꺼짐", " · 0 — shut down") : "") + (c.thinking.includes(a) ? tx(" · 답 기다리는 중", " · waiting for the reply") : "") +
          (call[a] != null ? tx(" · 눌러서 이 단계 마지막 호출의 기록 (생각 요약 · 출력 · USER 프롬프트)", " · click for the record of its last call of the step (thinking summary · output · USER prompt)") : "");
        return '<span class="tsa' + (call[a] != null ? " rec-link" : "") + '"' + (call[a] != null ? ' data-rec-call="' + call[a] + '" role="button" tabindex="0"' : "") + ' title="' + esc(tip) + '">' + playerHead(kOf(m, a), 22, short(a)) + (mark ? "<i>" + mark + "</i>" : "") + "</span>";
      }).join("");
      const moved = [["msgs", "💬"], ["gives", "💸"], ["asks", "🙏"], ["leaves", "🚪"]].filter(([k]) => n(k)).map(([k, e]) => e + n(k)).join(" ");
      const end = T.end ? (T.end.reason === "max_ticks" ? tx(tickWord() + " 상한", tickWord() + " limit") : tx("모두 DONE", "all DONE")) : tx("진행 중", "in progress");
      return '<div class="tsrow ph-' + T.phase + '" title="' + esc("R" + R + " " + phaseName(T.phase, T.mt, R) + " TALK · " + (T.end ? TALK_END_KO[T.end.reason] || T.end.reason : tx("진행 중", "in progress"))) + '"><b>' + esc(phaseName(T.phase, T.mt, R)) + '</b><span class="tsavs">' + faces + "</span>" +
        (moved ? '<span class="tsk">' + moved + "</span>" : "") + (T.order && T.ticks.length ? '<span class="tsk" title="' + tx("얼굴은 부르는 순서", "faces in the order called") + '">' + tickWord() + " " + T.ticks[T.ticks.length - 1].tick + "/" + T.max + "</span>" : "") + '<span class="tse">' + end + "</span></div>";
    }).join("");
  }
  function roomBodyHTML(m, V) {
    return V.items.map((x) => {
      if (x.t === "step") return '<div class="tdiv"><span>' + esc(x.label) + "</span></div>";
      if (x.t === "sys") return '<div class="cws cws-' + x.kind + '">' + esc(x.text) + "</div>";
      const k = kOf(m, x.who), ci = tickCall(m, x.round, x.phase, x.tick, x.who, x.mt);
      const chip = x.chip ? '<div class="mvchip ' + x.chip.cls + '"><b>' + esc(x.chip.head) + " " + fmt(x.chip.amount) + (x.chip.to ? " → " + esc(short(x.chip.to)) : "") + "</b><span>" + esc(x.chip.status) + "</span></div>" : "";
      return '<div class="cwr mrow ' + x.side + (ci != null ? " rec-link" : "") + '" style="--c:var(--a' + k + ')"' + (ci != null ? ' data-rec-call="' + ci + '" title="' + tx("눌러서 이 메시지를 쓴 호출의 기록 (생각 요약 · 출력 · USER 프롬프트)", "click for the record of the call that wrote this message (thinking summary · output · USER prompt)") + '"' : "") + ">" + (x.side === "L" ? '<span class="mav">' + playerHead(k, 30) + "</span>" : "") + '<div class="mcol">' +
        (x.side === "L" ? '<div class="cwn">' + esc(short(x.who)) + "</div>" : "") +
        '<div class="cwline"><div class="cwbub">' + (x.text ? '<div class="cwtx">' + esc(x.text) + "</div>" : "") + chip + '</div><span class="cwt">' + esc("R" + x.round) + "<br>" + esc(phaseName(x.phase, x.mt, x.round)) + "</span></div></div></div>";
    }).join("") || '<div class="empty">' + tx("아직 메시지가 없습니다.", "No messages yet.") + "</div>";
  }
  function renderMessenger(m) {
    const panel = $("#msgPanel"), box = $("#msgr"), strip = $("#ticks");
    if (!panel || !box) return;
    panel.hidden = !isMsg(m);
    if (!isMsg(m)) return;
    const V0 = S.msg.viewer && m.agents.includes(S.msg.viewer) ? S.msg.viewer : null;
    const list = roomList(m, { viewer: V0, round: m.round });
    if (!list.some((x) => x.id === S.msg.room)) S.msg.room = list.length ? list[0].id : null;
    if (strip) strip.innerHTML = stepStripHTML(m, m.round || 1);
    const views = '<div class="mviews"><button data-viewer="" class="' + (V0 ? "" : "on") + '">' + tx("전체 방", "All rooms") + " <span class=n>" + m.rooms.size + "</span></button>" +
      m.agents.map((a) => '<button data-viewer="' + esc(a) + '" class="' + (V0 === a ? "on" : "") + '" title="' + tx(esc(a) + "이 멤버인 방만 = 이 에이전트가 읽을 수 있는 것", "only the rooms " + esc(a) + " is a member of = what this agent can read") + '">' + playerHead(kOf(m, a), 18) + tx(esc(short(a)) + "의 화면", esc(short(a)) + "'s view") + "</button>").join("") + "</div>";
    const items = list.map((x) => {
      const prev = x.last ? (x.last.kind === "give" ? "💸 GIVE " + fmt(x.last.amount) + (x.last.status === "refused" ? tx(" (실행 안 됨)", " (not carried out)") : "") + " · " : x.last.kind === "ask" ? "🙏 ASK " + fmt(x.last.amount) + " · " : "") + x.last.text : tx("(메시지 없음)", "(no messages)");
      return '<button class="ritem' + (x.id === S.msg.room ? " on" : "") + (x.closed || x.youLeft ? " gone" : "") + '" data-room="' + esc(x.id) + '">' +
        '<span class="ravs n' + Math.min(x.all.length, 4) + '">' + x.all.slice(0, 4).map((a) => '<span class="' + (x.members.includes(a) ? "" : "out") + '">' + playerHead(kOf(m, a), 22) + "</span>").join("") + "</span>" +
        '<span class="rmain"><span class="rtop"><b>' + esc(x.id) + '</b> <span class="rmem">' + x.all.map((a) => '<i class="' + (x.members.includes(a) ? "" : "out") + '" style="--c:var(--a' + kOf(m, a) + ')">' + esc(short(a)) + "</i>").join("") + "</span>" +
        (x.closed ? '<span class="rtag">' + tx("닫힘", "closed") + "</span>" : "") + (x.youLeft ? '<span class="rtag">' + tx("나감", "left") + "</span>" : "") + "</span>" +
        '<span class="rprev">' + (x.last ? "<b>" + esc(short(x.last.src)) + ":</b> " : "") + esc(clip(prev, 70)) + "</span></span>" +
        '<span class="rside"><span class="rtk">' + (x.last ? esc("R" + x.last.round) + "<br>" + esc(PHASE_KO[x.last.phase] || "") : "") + "</span>" + (x.count ? '<span class="rcnt" title="' + tx("이번 라운드(R" + m.round + ") 메시지", "messages this round (R" + m.round + ")") + '">' + x.count + "</span>" : "") + "</span></button>";
    }).join("") || '<div class="empty">' + (V0 ? tx(short(V0) + "이 멤버인 방이 아직 없습니다.", short(V0) + " is not in any room yet.") : tx("아직 방이 없습니다.", "No rooms yet.")) + "</div>";
    const V = S.msg.room ? roomView(m, S.msg.room, V0) : null;
    const head = V ? '<div class="rph"><b>' + esc(V.id) + "</b> " + V.all.map((a) => '<span class="' + (V.members.includes(a) ? "" : "out") + '">' + chip(a, m) + "</span>").join(" ") +
      ' <span class="dim">' + (V.closed ? tx("닫힘 · ", "closed · ") : "") + tx("멤버 " + V.members.length + "명", V.members.length + " members") + "</span></div>" : "";
    const old = box.querySelector(".rpb"), atEnd = old ? old.scrollTop + old.clientHeight >= old.scrollHeight - 30 : true, same = S.msg.shown === (V ? V.id + "|" + V0 : "");
    box.innerHTML = views + '<div class="msgr-in"><div class="rlist">' + items + '</div><div class="rpane">' + head + '<div class="rpb">' + (V ? roomBodyHTML(m, V) : '<div class="empty">' + tx("방을 고르세요.", "Pick a room.") + "</div>") + "</div></div></div>";
    const body = box.querySelector(".rpb");
    if (body && (S.follow || atEnd || !same)) body.scrollTop = body.scrollHeight;
    else if (body && old) body.scrollTop = old.scrollTop;
    S.msg.shown = V ? V.id + "|" + V0 : "";
  }

  function showOgTip(oid, ev) {
    const m = S.model, o = m && (m.offers.get(oid) || m.gaOffers.get(oid)), fig = $("#ograph .ogfig"), tip = $("#ogtip");
    if (!o || !fig || !tip) return;
    tip.innerHTML = offerTip(o, m) + (S.og.pin === oid ? '<div class="dim">' + tx("다시 누르면 닫힘", "click again to close") + "</div>" : "");
    tip.hidden = false;
    const fr = fig.getBoundingClientRect();
    let x, y;
    if (ev && ev.clientX != null) { x = ev.clientX - fr.left + 12; y = ev.clientY - fr.top + 12; }
    else { const g = fig.querySelector('.og-lab[data-oid="' + oid + '"] rect') || fig.querySelector('.og-edge[data-oid="' + oid + '"] .e'); const b = g ? g.getBoundingClientRect() : fr; x = b.left - fr.left; y = b.bottom - fr.top + 6; }
    tip.style.left = Math.max(0, Math.min(x, fr.width - 240)) + "px"; tip.style.top = Math.max(0, y) + "px";
  }

  function wireGraph() {
    const ctl = $("#ographCtl"), box = $("#ograph");
    if (!ctl || !box) return;
    ctl.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-og]");
      if (!b || b.tagName === "INPUT") return;
      const m = S.model; if (!m) return;
      const rounds = [...m.rounds.keys()].sort((p, q) => p - q);
      const cur = S.og.round != null && rounds.includes(S.og.round) ? S.og.round : m.round || rounds[rounds.length - 1];
      if (b.dataset.og === "rprev" || b.dataset.og === "rnext") {
        const nx = rounds[rounds.indexOf(cur) + (b.dataset.og === "rprev" ? -1 : 1)];
        if (nx != null) { S.og.round = nx === m.round ? null : nx; S.og.pin = null; }
      } else if (b.dataset.og === "rfollow") { S.og.round = null; S.og.pin = null; }
      render(true);
    });
    ctl.addEventListener("change", (ev) => {
      const k = ev.target.dataset && ev.target.dataset.og;
      if (k === "faint") S.og.faint = ev.target.checked; else if (k === "msgs") S.og.msgs = ev.target.checked; else return;
      render(true);
    });
    const oidAt = (ev) => { const g = ev.target.closest("[data-oid]"); return g ? g.dataset.oid : null; };
    const hl = (oid) => { for (const el of box.querySelectorAll("[data-oid]")) el.classList.toggle("og-hot", el.dataset.oid === oid); };
    box.addEventListener("mousemove", (ev) => {
      if (S.og.pin) return;
      const oid = oidAt(ev);
      if (oid && ev.target.closest(".ogfig")) { hl(oid); showOgTip(oid, ev); }
      else if (oid) hl(oid);
      else { hl(null); const t = $("#ogtip"); if (t) t.hidden = true; }
    });
    box.addEventListener("mouseleave", () => { if (S.og.pin) return; hl(null); const t = $("#ogtip"); if (t) t.hidden = true; });
    box.addEventListener("click", (ev) => {
      const oid = oidAt(ev);
      S.og.pin = oid && S.og.pin !== oid ? oid : null;
      render(true);
      if (S.og.pin && ev.target.closest && ev.target.closest(".ogfig")) showOgTip(S.og.pin, ev);
    });
  }

  // ---------------------------------------------------------------------------------------------------- render: all
  function render(force) {
    const n = S.events.length;
    if (S.follow || S.at > n - 1) S.at = n - 1;
    const key = n + "|" + S.at + "|" + (S.result ? 1 : 0) + "|" + S.live + "|" + S.err + "|" + document.documentElement.dataset.theme + "|" + Math.round((S.now || 0) / 30);
    if (!force && key === S.rendered) return;
    S.rendered = key;
    const m = build(S.events, S.at);
    S.model = m;
    renderHeader(m); renderStage(m); renderSolve(m); renderRoundFlow(m); renderPuzzle(m); renderSeats(m); renderResult(m); renderFlow(); renderMessenger(m); renderGraph(m); renderRecord(m);
    if (layout()) renderFlow();
    if (!S.embed) updateUrl();
  }

  // the stage stays on the left and the other panels share the right side, one tab at a time (S.tab). A tab whose
  // panels are all hidden for this run (older runs: no messenger, no round flow; newer: no chat schedule) is not offered.
  // Returns true when the open tab changed, so the panels that measure their width are drawn again at their real width.
  const TABS = [["result", ["결과", "Result"]],
    ["msg", ["대화", "Chat"], ["단계마다 불린 자리와 주고받은 것 · 💤 DONE으로 끝냄 · 얼굴이나 말풍선을 누르면 그 호출의 기록", "per step: the seats called and what moved · 💤 ended with DONE · click a face or a bubble for that call's record"]],
    ["solve", ["풀이", "Solve"]],
    ["rflow", ["라운드 흐름", "Round flow"], ["굵은 테두리 = 지금 단계 · 상자를 누르면 그 단계의 USER 프롬프트", "Bold border = the current step · click a box for that step's USER prompt"]],
    ["graph", ["토큰 전달", "Token transfers"], ["라운드마다 SOLVE 전 · 후 TALK 하나씩 · 화살표 = 주는 쪽 → 받는 쪽 · 색 = 종류 · 선 모양 = 상태", "One per TALK of the round (before · after SOLVE) · arrow = giver → receiver · colour = kind · line style = status"]],
    ["flow", ["토큰 흐름", "Token flow"], ["계단 선 = 단계마다의 잔액 · 화살표 = 자리 사이 토큰 이동 · 막대 = 그 라운드에 잔액을 바꾼 것 · 더블클릭 = 그 시점으로", "Step line = the balance at each step · arrow = tokens moved between seats · bar = what changed the balance that round · double-click = go to that point"]],
    ["give", ["자리별 분석", "Seat analysis"]], ["chat", ["대화록", "Transcripts"]]];
  function layout() {
    const bar = $("#mtabs");
    if (!bar || !document.querySelectorAll) return false;
    const panels = [...document.querySelectorAll(".mon-main > [data-tab]")];
    const has = (t) => panels.some((p) => p.dataset.tab === t && !p.hidden);
    // S.tab is the tab asked for; while its panels are absent (a run still loading, an older run) the first offered one shows
    const open = has(S.tab) ? S.tab : (TABS.find(([t]) => t !== "result" && has(t)) || TABS[2])[0];
    let changed = false;
    for (const p of panels) { const off = p.dataset.tab !== open; if (p.classList.contains("tab-off") !== off) { p.classList.toggle("tab-off", off); changed = true; } }
    const key = open + "|" + TABS.filter(([t]) => has(t)).map(([t]) => t).join(",") + "|" + tx("ko", "en");
    if (bar.dataset.key !== key) {
      bar.dataset.key = key;
      bar.innerHTML = TABS.filter(([t]) => has(t)).map(([t, label, hint]) =>
        '<button type="button" role="tab" class="mtab' + (t === open ? " on" : "") + '" data-tab="' + t + '" aria-selected="' + (t === open) + '"' + (hint ? ' title="' + esc(tx(...hint)) + '"' : "") + ">" + tx(...label) + "</button>").join("");
    }
    const top = $("#top");
    if (top && top.offsetHeight) document.documentElement.style.setProperty("--top-h", top.offsetHeight + "px");
    return changed;
  }

  function seek(i) {
    S.at = Math.max(0, Math.min(S.events.length - 1, i));
    S.follow = S.at >= S.events.length - 1 && S.follow;
    if (S.at < S.events.length - 1) S.follow = false;
    render(true);
  }

  // ---------------------------------------------------------------------------------------------------- data: server
  // On the static site (GitHub Pages) the page is served without its API: the data comes from the backend's viewer.
  const API = window.WEB5_API ? window.WEB5_API + "/monitor/" : "";
  // a logged-in admin's token (web/shared/login.js keeps it): the web app shows a blind room's run to an admin only
  const LOGIN = (() => { try { const t = localStorage.getItem("web5-login"); return t ? { Authorization: "Bearer " + t } : {}; } catch (_) { return {}; } })();
  async function getJSON(url) {
    const r = await fetch(API + url, { cache: "no-store", headers: LOGIN });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || r.status + " " + r.statusText);
    return j;
  }

  /* Run filters (kind, date, model / account, setting version, seed); kept in the URL (?kind=&date=&model=&ver=&seed=).
     Kind: "person" (a person held a seat: a web room) or "agent" (models only: experiment runs, registered models'
     games). Model / account: a model's name or a person's name (api/runs: people, models; never an account id).
     The games list shows each matching run's games; the session list keeps the chosen seed. Harness (claude code /
     codex / api; ?harness=). A run has several seeds and may have several harnesses (mixed seats); it matches if one is chosen. */
  const FKEYS = [["kind", "#fKind", ["종류", "kinds"]], ["date", "#fDate", ["날짜", "dates"]], ["model", "#fModel", ["모델/계정", "models / accounts"]], ["ver", "#fVer", ["버전", "versions"]], ["harness", "#fHarness", ["하네스", "harnesses"]], ["seed", "#fSeed", ["시드", "seeds"]]];
  const runVals = (r, k) => (k === "seed" ? (r.seeds || []).map(String) : k === "harness" ? r.harness || [] :
    k === "model" ? [...(r.people || []), ...(r.models || (r.model ? [r.model] : []))] :
    [String((k === "kind" ? r.who : k === "date" ? r.date : k === "ver" ? r.version : null) || "")]);
  const KIND_NAME = { person: ["사람", "people"], agent: ["에이전트", "agents"] };
  /* The deployed site (api/runs says simple): the v33 experiment and finished web games only;
     the filters are 종류 · 날짜 · 모델/계정, no version / harness / seed */
  function applySimple() {
    for (const [k, id] of FKEYS) $(id).closest("label").hidden = S.simple && ["ver", "harness", "seed"].includes(k);
    const sub = document.querySelector(".brand .sub");
    if (sub) sub.hidden = S.simple;
  }
  function runMatch(r, skip) {
    return FKEYS.every(([k]) => k === skip || !S.filt[k] || runVals(r, k).includes(S.filt[k]));
  }
  function fillFilters() {
    for (const [k, id, ko] of FKEYS) {
      const pool = S.runs.filter((r) => runMatch(r, k));  // the options a choice of the other filters leaves
      const vals = [...new Set(pool.flatMap((r) => runVals(r, k)).filter(Boolean))];
      vals.sort((a, b) => (k === "seed" ? Number(a) - Number(b) : k === "model" || k === "harness" ? a.localeCompare(b) :
        b.localeCompare(a, undefined, { numeric: true })));
      if (S.filt[k] && !vals.includes(S.filt[k])) vals.unshift(S.filt[k]);
      const opt = (v) => '<option value="' + esc(v) + '">' + esc(k === "kind" && KIND_NAME[v] ? tx(...KIND_NAME[v]) : v) + "</option>";
      const group = (label, vs) => (vs.length ? '<optgroup label="' + esc(label) + '">' + vs.map(opt).join("") + "</optgroup>" : "");
      const ppl = new Set(pool.flatMap((r) => r.people || []));  // a name that is both stays under accounts
      $(id).innerHTML = '<option value="">' + tx("전체 " + ko[0], "all " + ko[1]) + "</option>" + (k === "model" ?
        group(tx("계정", "accounts"), vals.filter((v) => ppl.has(v))) + group(tx("모델", "models"), vals.filter((v) => !ppl.has(v))) : vals.map(opt).join(""));
      $(id).value = S.filt[k] || "";
    }
  }
  function syncFilterUrl() {
    const u = new URL(location.href);
    for (const [k] of FKEYS) { if (S.filt[k]) u.searchParams.set(k, S.filt[k]); else u.searchParams.delete(k); }
    if (S.run) u.searchParams.set("run", S.run); else u.searchParams.delete("run");
    history.replaceState(null, "", u);
  }
  /* The games of the runs that match the filters, one row each (newest run first): who played (people, models),
     when the run started and for how long; never the run's folder. A click opens that game. */
  function dur(sec) {
    if (sec == null) return "";
    const h = Math.floor(sec / 3600), mi = Math.floor((sec % 3600) / 60);
    return h ? tx(h + "시간 " + mi + "분", h + " h " + mi + " min") : mi ? tx(mi + "분", mi + " min") : tx(sec + "초", sec + " s");
  }
  function gameRows(shown) {
    return shown.flatMap((r) => {
      const gs = (r.games || []).filter((g) => !S.filt.seed || String(g.seed) === S.filt.seed);
      return (gs.length ? gs : r.games && r.games.length ? [] : [{ session: "", seed: null }]).map((g, k) => ({ r, g, k, n: gs.length }));
    });
  }
  function fillGameList(shown) {
    const box = $("#gameList");
    if (!box) return;
    const rows = gameRows(shown);
    box.innerHTML = rows.length ? rows.map(({ r, g, k, n }) => {
      const on = r.run === S.run && (g.session === S.session || !g.session);
      const live = r.live && !(r.done || (r.finished > 0 && r.finished >= (r.games || []).length)); // a just-ended game is not in play
      const names = (r.people || []).map((x) => '<b class="gl-p">' + esc(x) + "</b>").concat((r.models || (r.model ? [r.model] : [])).map((x) => '<span class="gl-m">' + esc(x) + "</span>"));
      const when = esc(r.started || r.date || "") + (live ? tx(" · 진행 중", " · in play") : r.seconds != null ? " · " + (n > 1 ? tx("실행 전체 ", "whole run ") : "") + dur(r.seconds) : !r.finished ? tx(" · 끝나지 않음", " · not finished") : "");
      const what = [S.simple && r.kind ? esc(r.kind) : r.version && !/^\d{4}-\d\d-\d\d$/.test(r.version) ? esc(r.version) + (r.joint ? tx(" 공동 SOLVE", " joint SOLVE") : "") : "",
        n > 1 ? tx("게임 " + (k + 1) + "/" + n, "game " + (k + 1) + "/" + n) : "", g.seed != null && !S.simple ? "seed " + esc(g.seed) : ""].filter(Boolean).join(" · ");
      return '<button type="button" class="gl-row' + (on ? " on" : "") + (live ? " live" : "") + '" data-run="' + esc(r.run) + '" data-session="' + esc(g.session) + '">' +
        '<span class="gl-k ' + esc(r.who || "agent") + '">' + (r.who === "person" ? tx("사람", "Person") : tx("에이전트", "Agent")) + "</span>" +
        '<span class="gl-n">' + (names.join(" ") || '<span class="dim">' + tx("이름 없음", "no names") + "</span>") + "</span>" +
        '<span class="gl-w">' + (live ? "● " : "") + when + "</span>" + '<span class="gl-x dim">' + what + "</span></button>";
    }).join("") : '<div class="dim gl-none">' + tx("조건에 맞는 게임 없음", "no game matches") + "</div>";
    $("#fCount").textContent = tx("게임 ", "games ") + rows.length + tx(" · 실행 ", " · runs ") + shown.length + " / " + S.runs.length;
    const cur = box.querySelector(".gl-row.on");
    if (cur && !box.dataset.seen) { box.dataset.seen = "1"; box.scrollTop = Math.max(0, cur.offsetTop - box.offsetTop - 40); }
  }
  function fillRunSel() {
    const shown = S.runs.filter((r) => runMatch(r));
    const sel = $("#runSel");
    const opts = shown.map((r) => '<option value="' + esc(r.run) + '">' + (S.simple && r.label ? esc(r.label) :
      (r.live ? "● " : r.done ? "✓ " : "○ ") + esc(r.run) + (r.version ? " · " + esc(r.version) + (r.joint ? tx(" 공동 SOLVE", " joint SOLVE") : "") : "") + (r.model ? " · " + esc(r.model) : "") + ((r.harness || []).length ? " · " + esc(r.harness.join(" + ")) : "") + (r.think ? " · " + esc(r.think) : "")) + "</option>");
    if (!shown.length) opts.push("<option value=''>" + tx("조건에 맞는 실행 없음", "no run matches") + "</option>");
    sel.innerHTML = opts.join("");
    if (!shown.some((r) => r.run === S.run)) {
      const pick = shown.find((r) => r.live) || shown.find((r) => /e52/.test(r.run)) || shown[0];
      S.run = pick ? pick.run : "";
    }
    sel.value = S.run;
    fillGameList(shown);
  }

  async function loadRuns() {
    try {
      const j = await getJSON("api/runs");
      const before = S.run;
      S.runs = j.runs || [];
      S.simple = !!j.simple;
      applySimple();
      fillFilters();
      fillRunSel();
      if (S.run !== before && before) { S.session = ""; resetSession(); await loadSessions(); render(true); poll(); }
    } catch (err) { S.err = tx("실행 목록을 못 읽음: ", "cannot read the run list: ") + err.message; render(true); }
  }

  async function loadSystem() { // the run's SYSTEM prompts (rebuilt by the server from config.yaml) and their Korean copy
    const run = S.run;
    if (!run || S.sys.run === run) return;
    S.sys = { run, data: null };
    try { const j = await getJSON("api/system?run=" + encodeURIComponent(run)); if (S.sys.run === run) S.sys.data = j; }
    catch (err) { if (S.sys.run === run) S.sys.data = { en: null, ko: null, note: tx("SYSTEM 프롬프트를 못 읽음: ", "cannot read the SYSTEM prompts: ") + err.message }; }
    render(true);
  }

  async function loadSessions() {
    if (!S.run) return;
    loadSystem();
    try {
      const j = await getJSON("api/sessions?run=" + encodeURIComponent(S.run));
      S.sessions = j.sessions || [];
      S.info = { model: j.model };
      const sel = $("#sessSel");
      const list = S.filt.seed ? S.sessions.filter((s) => String(s.seed) === S.filt.seed) : S.sessions;
      const end = (s) => (s.crashed ? tx("오류", "error") : s.finished ? tx("완료", "finished") : tx("진행 중", "in progress"));
      sel.innerHTML = list.map((s, k) => '<option value="' + esc(s.id) + '">' + (S.simple ? tx("게임 ", "game ") + (k + 1) + " · " + s.round + "/" + (s.rounds || "?") + tx("라운드 · ", " rounds · ") + end(s) :
        "seed " + esc(s.seed) + " · " + esc(s.cell) + " · R" + s.round + "/" + (s.rounds || "?") + " · " + end(s) + " · " + esc(s.id)) + "</option>").join("") || "<option value=''>" + tx("세션 없음", "no sessions") + "</option>";
      if (!S.session || !list.some((s) => s.id === S.session)) S.session = (list.find((s) => !s.finished && !s.crashed) || list[0] || {}).id || "";
      sel.value = S.session;
      fillGameList(S.runs.filter((r) => runMatch(r)));
      S.err = "";
    } catch (err) { S.err = tx("세션 목록을 못 읽음: ", "cannot read the session list: ") + err.message; render(true); }
  }

  async function poll() {
    if (S.polling || !S.run || !S.session) return;
    S.polling = true;
    const want = S.run + "|" + S.session;
    try {
      for (let guard = 0; guard < 50; guard++) {
        const j = await getJSON("api/events?run=" + encodeURIComponent(S.run) + "&session=" + encodeURIComponent(S.session) + "&offset=" + S.offset);
        if (want !== S.run + "|" + S.session) return;
        if (j.reset) { S.events = []; }
        if (j.events && j.events.length) S.events = S.events.concat(j.events);
        S.offset = j.offset; S.result = j.result || null; S.live = !!j.live && !j.result; S.mtime = j.mtime; S.now = j.now;
        S.err = "";
        if (!j.more) break;
      }
    } catch (err) { S.err = tx("이벤트를 못 읽음: ", "cannot read the events: ") + err.message; }
    finally { S.polling = false; }
    render();
  }

  function resetSession() { S.msg = { room: null, viewer: null, shown: "" }; S.events = []; S.offset = 0; S.result = null; S.at = -1; S.follow = true; S.open.clear(); S.og = { round: null, faint: true, msgs: false, pin: null }; S.sel = { puzzle: { round: null, all: false } }; S.rec = { agent: null, round: null, call: null, scroll: false }; S.pzN.clear(); S.rf = { sel: null, agent: null }; S.rendered = ""; }

  function updateUrl() {
    const u = new URL(location.href);
    u.searchParams.set("run", S.run || ""); u.searchParams.set("session", S.session || "");
    if (!S.follow && S.at >= 0) u.searchParams.set("at", S.at + 1); else u.searchParams.delete("at");
    history.replaceState(null, "", u);
  }

  async function loadAssets() {
    try { const r = await fetch("assets/manifest.json", { cache: "no-store" }); if (r.ok) S.assets = await r.json(); } catch (_) { S.assets = null; }
    applyBubbleAsset();
  }
  function applyBubbleAsset() {
    if (S.assets && S.assets.bubble) {
      const sl = S.assets.bubble_slice || [6, 6, 19, 34];
      document.documentElement.style.setProperty("--bubble-img", "url('" + assetUrl(S.assets.bubble) + "')");
      document.documentElement.style.setProperty("--bubble-slice", sl.join(" ") + " fill");
      document.documentElement.style.setProperty("--bubble-w", sl.map((v) => v * 1.5 + "px").join(" "));
    }
  }

  // ---------------------------------------------------------------------------------------------------- wiring
  function wire() {
    wireStrip();
    $("#follow").addEventListener("change", (ev) => { S.follow = ev.target.checked; render(true); });
    $("#first").addEventListener("click", () => seek(0));
    $("#prev").addEventListener("click", () => seek(S.at - 1));
    $("#next").addEventListener("click", () => seek(S.at + 1));
    $("#last").addEventListener("click", () => { S.follow = true; render(true); });
    $("#prevRound").addEventListener("click", () => jumpPhase(-1));
    $("#nextRound").addEventListener("click", () => jumpPhase(1));
    $("#puzzle").addEventListener("click", (ev) => {
      const nb = ev.target.closest("[data-pzn]"), P = S.model && S.model.round ? pickRounds(S.model, { round: S.sel.puzzle.round, all: false })[0] : null;
      const ab = ev.target.closest("[data-pzag]"); // v36: whose task
      if (ab) { S.pzAgent = ab.dataset.pzag; render(true); }
      else if (nb && P != null) { S.pzN.set(P, Number(nb.dataset.pzn)); render(true); }
      else if (ev.target.closest("[data-exhidden]")) { S.showHidden = !S.showHidden; render(true); }
    });
    $("#rflow").addEventListener("click", (ev) => { // v22 round flow: a box (again: back to the replay bar's box)
      const b = ev.target.closest("[data-step]");
      if (!b) return;
      S.rf.sel = S.rf.sel === b.dataset.step ? null : b.dataset.step;
      render(true);
    });
    window.addEventListener("site-lang", (ev) => { // the site-wide KO / EN toggle: prompts and the page's own text
      S.lang = ev.detail;
      setTheme(document.documentElement.dataset.theme || "auto");
      if (!S.embed && S.runs.length) { fillFilters(); fillRunSel(); loadSessions(); }
      render(true);
    });
    $("#sup").addEventListener("click", (ev) => { // the guard's bubble: whose prompt, back to the current box, seek to the call
      const b = ev.target.closest("[data-agent], [data-rf], [data-at], [data-lang]");
      if (!b) return;
      if (b.dataset.lang) { S.lang = b.dataset.lang; render(true); }
      else if (b.dataset.agent) { S.rf.agent = b.dataset.agent; render(true); }
      else if (b.dataset.rf === "follow") { S.rf.sel = null; render(true); }
      else if (b.dataset.at) seek(Number(b.dataset.at));
    });
    $("#msgr").addEventListener("click", (ev) => { // v22 messenger: a room, or whose screen
      const b = ev.target.closest("[data-room], [data-viewer]");
      if (!b) return;
      if (b.dataset.room != null) S.msg.room = b.dataset.room; else S.msg.viewer = b.dataset.viewer || null;
      render(true);
    });
    wireRoundCtl("puzzleCtl", "puzzle");
    // the record drawer: opened from a seat, a tick-strip face, a messenger bubble, the guard's or a SOLVE card's button
    document.addEventListener("click", (ev) => {
      const t = ev.target.closest && ev.target.closest("[data-rec-call], [data-rec-agent], [data-rec]");
      if (!t || !S.model) return;
      const inDrawer = !!t.closest("#recDrawer");
      if (t.dataset.recCall != null) { const e = S.events[Number(t.dataset.recCall)]; if (e) openRec(e.agent, e.round, Number(t.dataset.recCall)); }
      else if (t.dataset.recAgent) { const R = inDrawer ? S.rec.round : S.model.round; openRec(t.dataset.recAgent, R, lastCallOf(t.dataset.recAgent, R)); }
      else if (t.dataset.rec === "close") { S.rec.agent = null; render(true); }
      else if (t.dataset.rec === "prev" || t.dataset.rec === "next") {
        const rounds = [...S.model.rounds.keys()].sort((p, q) => p - q), nx = rounds[rounds.indexOf(S.rec.round) + (t.dataset.rec === "prev" ? -1 : 1)];
        if (nx != null) openRec(S.rec.agent, nx, lastCallOf(S.rec.agent, nx));
      }
    });
    $("#recDrawer").addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-at]");
      if (b) return seek(Number(b.dataset.at));
      const c = ev.target.closest(".cell[data-call]"); // another call of the column: mark it (not when opening its details)
      if (c && !ev.target.closest("details") && Number(c.dataset.call) !== S.rec.call) { S.rec.call = Number(c.dataset.call); render(true); }
    });
    wireGraph();
    $("#mtabs").addEventListener("click", (ev) => { const b = ev.target.closest("[data-tab]"); if (b) { S.tab = b.dataset.tab; render(true); } });
    document.addEventListener("toggle", (ev) => {
      const d = ev.target;
      if (d instanceof HTMLDetailsElement && d.classList.contains("ptruth")) { S.showTruth = d.open; return; }
      if (!(d instanceof HTMLDetailsElement) || !d.classList.contains("lz")) return;
      const id = d.dataset.id;
      if (d.open) {
        S.open.add(id);
        if (!d.querySelector("pre")) { const [i, part] = id.split(":"); const v = (S.events[Number(i)] || {})[part]; const pre = document.createElement("pre"); pre.className = "raw"; pre.textContent = v == null || v === "" ? tx("(비어 있음)", "(empty)") : String(v); d.appendChild(pre); }
      } else S.open.delete(id);
    }, true);
    document.addEventListener("keydown", (ev) => {
      if (ev.target.matches("input, select, textarea") && ev.target.type !== "range") return;
      if (ev.key === "Escape" && S.rec.agent) { S.rec.agent = null; render(true); }
      else if ((ev.key === "Enter" || ev.key === " ") && ev.target.matches("[data-rec-call]")) { ev.preventDefault(); ev.target.click(); }
      else if (ev.key === "ArrowLeft") { ev.preventDefault(); seek(S.at - 1); }
      else if (ev.key === "ArrowRight") { ev.preventDefault(); seek(S.at + 1); }
      else if (ev.key === "End") { S.follow = true; render(true); }
    });
    $("#theme").addEventListener("click", () => {
      const cur = document.documentElement.dataset.theme || "auto";
      const nx = cur === "auto" ? "light" : cur === "light" ? "dark" : "auto";
      setTheme(nx);
      try { localStorage.setItem("monitor-theme", nx); } catch (_) { /* storage blocked */ }
      render(true);
    });
    let rt = null;
    window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { layout(); renderFlow(); }, 120); });
    if (!S.embed) {
      $("#runSel").addEventListener("change", async (ev) => { S.run = ev.target.value; S.session = ""; resetSession(); await loadSessions(); render(true); poll(); });
      $("#sessSel").addEventListener("change", (ev) => { S.session = ev.target.value; resetSession(); render(true); poll(); });
      for (const [k, id] of FKEYS) $(id).addEventListener("change", (ev) => applyFilter(k, ev.target.value));
      $("#fReset").addEventListener("click", () => applyFilter(null, ""));
      $("#gameList").addEventListener("click", async (ev) => {
        const b = ev.target.closest(".gl-row");
        if (!b || (b.dataset.run === S.run && b.dataset.session === S.session)) return;
        S.run = b.dataset.run; S.session = b.dataset.session; $("#runSel").value = S.run;
        resetSession(); await loadSessions(); syncFilterUrl(); render(true); poll();
      });
    }
  }
  async function applyFilter(k, v) {
    if (k) S.filt[k] = v; else for (const [x] of FKEYS) S.filt[x] = "";
    const run0 = S.run, sess0 = S.session;
    fillFilters();
    fillRunSel();
    if (S.run !== run0) S.session = "";
    await loadSessions();
    if (S.run !== run0 || S.session !== sess0) { resetSession(); render(true); poll(); }
    syncFilterUrl();
  }
  function jumpPhase(dir) {
    const ks = S.events.map((e, i) => (e.event === "round_start" || e.event === "round" ? i : -1)).filter((i) => i >= 0);
    const tgt = dir < 0 ? ks.filter((i) => i < S.at).pop() : ks.find((i) => i > S.at);
    if (tgt != null) seek(tgt);
  }
  function setTheme(t) {
    if (t === "auto") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = t;
    $("#theme").textContent = t === "dark" ? tx("🌙 다크", "🌙 Dark") : t === "light" ? tx("☀️ 라이트", "☀️ Light") : tx("🖥 자동", "🖥 Auto");
  }

  async function start() {
    const q = new URL(location.href).searchParams;
    if (q.get("tab")) S.tab = q.get("tab");
    let t = q.get("theme");
    if (!t) { try { t = localStorage.getItem("monitor-theme"); } catch (_) { t = null; } }
    setTheme(t === "light" || t === "dark" ? t : "auto");
    const emb = document.getElementById("monitor-data");
    if (emb) {
      S.embed = JSON.parse(emb.textContent);
      S.run = S.embed.run; S.session = S.embed.session; S.events = S.embed.events || []; S.result = S.embed.result || null;
      S.info = { model: S.embed.model }; S.assets = S.embed.assets || null; applyBubbleAsset();
      S.sys = { run: S.run, data: S.embed.system || { en: null, ko: null, note: tx("내보낸 파일에 SYSTEM 프롬프트가 없습니다.", "The exported file has no SYSTEM prompts.") } };
      document.body.classList.add("embedded");
      $("#runSel").outerHTML = '<span class="static">' + esc(S.run) + "</span>";
      $("#sessSel").outerHTML = '<span class="static">' + esc(S.session) + "</span>";
      wire();
      const at = Number(q.get("at"));
      if (at > 0) { S.follow = false; S.at = at - 1; }
      render(true);
      return;
    }
    // Mounted in the web app (/monitor/), the header links back to the site; the standalone server serves it at /.
    if (!/^\/(index\.html|monitor\.html)?$/.test(location.pathname)) $("#home").hidden = false;
    S.run = q.get("run") || ""; S.session = q.get("session") || "";
    S.filt = Object.fromEntries(FKEYS.map(([k]) => [k, q.get(k) || ""]));
    const at = Number(q.get("at"));
    wire();
    if (q.get("sprites") === "sheets") await loadAssets(); // opt-in: the third-party sheets from assets/ (local only); default = our own characters
    await loadRuns();
    await loadSessions();
    render(true);
    await poll();
    if (at > 0) { S.follow = false; S.at = at - 1; render(true); }
    setInterval(poll, POLL_MS);
    setInterval(async () => { await loadSessions(); render(); }, SESSIONS_MS);
    setInterval(loadRuns, RUNS_MS);
  }

  window.__monitor = { gamePanelHTML, mazeGeom, tradeSeats, mazeKnow, minesKnow, mostItems, isJoint, jointMark, jointLine, turnKeyLabel, renderGraph, playerFig, playerHead, roomList, roomView, tickStrip, renderMessenger, isMsg, build, gameFlow, S, offerKind, modelShort, pickRounds, convoItems, convoHTML, chatRows, chatView, compact, puzzleFromLog, beliefRows, givingBins, slopeOf, binBy, median, describe, voteHTML, vetoOf, boardHTML, recordHTML, renderRecord, openRec, renderPuzzle, renderSeats, renderResult, renderStage, renderFlow, renderChats, renderSolve, renderRoundFlow, solveRows, rfStepOf, rfCalls, beliefOf, lotIcon, guardAvatar, stripLayout, stripIndexAt };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
