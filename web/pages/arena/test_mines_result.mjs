import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("./static/arena.js", import.meta.url), "utf8");
const helpers = script.slice(script.indexOf("  const ownMines ="), script.indexOf("  const ownRoom =")) +
  script.slice(script.indexOf("  function mnOpened("), script.indexOf("  // my count so far"));
const renderer = helpers + script.slice(script.indexOf("  function minesResultsHTML("), script.indexOf("  function buildMines("));
const opened = { A: ["A1", "B1", "C3", "D4"], B: ["B1", "C3", "D4", "E4"], C: [] };
const rows = Object.entries(opened).map(([agent, cells]) => ({ agent, opened: cells }));

for (const lang of ["en", "ko"]) {
  test(`minefield results explain each opened cell in ${lang}, including historical rounds`, () => {
    const tx = (ko, en) => lang === "ko" ? ko : en;
    const render = runInNewContext(renderer + "\nminesResultsHTML", {
      tx, who: String, esc: String, wholeBoardHTML: () => "",
    });
    const duplicate = tx(" · 중복 선택", " · duplicate pick");
    const clue = tx("이미 준 단서 · 제외", "already shown as a clue · excluded");
    const expected = [
      ["A1", tx("새 안전 칸 · 팀 +1", "new safe cell · team +1"), 1],
      ["B1", tx("새 안전 칸 · 팀에 한 번만 +1", "new safe cell · counted once for the team") + duplicate, 2],
      ["C3", clue + duplicate, 2],
      ["D4", tx("지뢰", "mine hit") + duplicate, 2],
      ["E4", clue, 1],
    ];
    for (const recap of [{}, { duplicates: ["B1", "C3", "D4"], missed_safe: [] }]) {
      const mines = { opened, new_safe: ["A1", "B1"], mines: ["D4"], target: 3, met: false, ...recap };
      const html = render({ mines, rows }, "A");
      for (const [cell, label, times] of expected) {
        assert.equal(html.split(`>${cell}</b> ${label}</div>`).length - 1, times);
      }
    }
  });
}

test("a mine is marked by a broken dalgona, with an accessible name", () => {
  const pill = runInNewContext(helpers + "\nmnPill", { tx: (_, en) => en, esc: String });
  const html = pill({ cell: "A1", by: ["A"], number: null }, "A");
  assert.match(html, /class="cracked".*aria-label="Mine"/);
  assert.doesNotMatch(pill({ cell: "A2", by: ["A"], number: 0 }, "A"), /class="cracked"/);
});

test("a passed round opens its board once during the next round's prep", () => {
  const feed = script.slice(script.indexOf("  let rw ="), script.indexOf("  function rwPaint()"));
  const st = { status: "running", last_result: { round: 1, mines: {} }, rounds: [{ round: 1, solved: true }],
    pending: { kind: "talk", round: 2, view: { phase: "prep" } } };
  const stored = new Map();
  const read = runInNewContext(feed + "\n() => { rwFeed(); return rw; }", {
    sessionStorage: { getItem: k => stored.get(k), setItem: (k, v) => stored.set(k, v) },
    st, sess: { code: "TEST" }, mnLoad: () => ({ marks: { A1: "flag" } }), rwPaint() {}, splashBusy: () => false,
  });
  const passed = read();
  assert.equal(passed.open, true);
  assert.equal(passed.results, st.last_result);
  assert.equal(passed.marks.A1, "flag");
  passed.open = false;
  assert.equal(read().open, false);
  st.pending.view = { phase: "rescue", results: { solved: false } };
  const failed = read();
  assert.equal(failed.round, 2);
  assert.equal(failed.open, true);
  failed.open = false;
  st.pending = null;
  st.rounds.push({ round: 2, solved: false });
  st.review = { round: 2, waiting: true };
  assert.equal(read().open, true);
  assert.equal(read().required, true);
  assert.ok(stored.has("web5_rw_TEST_2"));  // a reload after the confirmation does not open it again
  st.review.waiting = false;
  assert.equal(read().open, false);
  delete st.review;
  st.rounds.push({ round: 3, solved: true });
  st.pending = { kind: "solve", round: 4 };
  assert.equal(read().open, false);
});

test("each talk and move turn of a maze shows its own card once, by its move turn", () => {
  const source = script.slice(script.indexOf("  const splashQ = [];"), script.indexOf("  // the ROUND card:"));
  const stored = new Map([["web5_splash_TEST", "1:0:0"]]), live = {}, cards = [];
  const { show, queue } = runInNewContext(source + "\n({ show: maybeSplash, queue: splashQ })", {
    sess: { code: "TEST" }, st: { you: { status: "in" }, round: 1, live }, drawHeld: false, watching: false,
    isMaze: () => true, mnTurnsRoom: () => false, stepNow: (lv) => (lv.phase === "prep" ? 1 : 2),
    stepList: () => [null, { t: ["풀이 전 대화"] }], tx: (ko) => ko, esc: String, pumpSplash() {},
    sessionStorage: { getItem: (k) => stored.get(k), setItem: (k, v) => stored.set(k, v) },
  });
  for (const now of [
    { stage: "talk", phase: "prep", tick: 1, move_turn: null }, { stage: "solve", phase: "move", tick: 1, move_turn: null },
    { stage: "talk", phase: "move", tick: 1, move_turn: 2 }, { stage: "talk", phase: "move", tick: 2, move_turn: 2 },
    { stage: "solve", phase: "move", tick: 2, move_turn: null }, { stage: "talk", phase: "move", tick: 1, move_turn: 3 },
  ]) {
    Object.assign(live, now);
    show();
    cards.push(...queue.splice(0).map((x) => x.html.replace(/<[^>]+>/g, "")));
  }
  assert.deepEqual(cards, ["풀이 전 대화", "이동 턴 1", "이동 턴 2 전 대화", "이동 턴 2", "이동 턴 3 전 대화"]);
});

test("a room's late reply after leaving it draws nothing", async () => {
  const source = script.slice(script.indexOf("  async function poll() {"), script.indexOf("  const now = () => Date.now()"));
  const box = { sess: { code: "TEST" }, polling: false, st: null, offset: 0, drawn: 0, tq: () => "", render() { box.drawn += 1; }, encodeURIComponent,
    api: async () => { box.sess = null; return { status: "running", you: {}, server_time: 0 }; } };
  await runInNewContext(source + "\npoll()", box);
  assert.equal(box.drawn, 0);
  assert.equal(box.st, null);
});

test("the room's language buttons follow the last pick and leave the models' language alone", async () => {
  const source = script.slice(script.indexOf('  $("lang-seg").addEventListener('), script.indexOf("  // the site-wide KO / EN toggle (site-lang.js): the language this seat reads"));
  let click, cur = "ko", replies = [], fail = false;
  const posted = [], form = { lang: { value: "ko" } }, st = { lang: "ko" };
  const press = (lang) => click({ target: { closest: () => ({ dataset: { lang } }) } });
  const seg = { addEventListener: (_, fn) => { click = fn; }, querySelector: (q) => ({ click: () => press(q.match(/"(..)"/)[1]) }) };
  // site-lang.js and the page's "site-lang" listener: the forms' default, then the seat's button
  const siteLang = { get: () => cur, set(l) { cur = l; form.lang.value = l; if (st.lang !== l) press(l); } };
  runInNewContext(source, { window: { siteLang }, $: (id) => (id === "lang-seg" ? seg : form), sess: { code: "TEST" }, st, LANG_KO: {}, tx: (ko) => ko, tq: () => "",
    segSync() {}, flash() {}, poll() {}, api: (_m, _p, body) => { posted.push(body.lang); return new Promise((done, no) => replies.push(() => (fail ? no(new Error("offline")) : done()))); } });
  const settle = async () => { while (replies.length) { replies.shift()(); await new Promise((r) => setTimeout(r)); } };
  press("en");
  await settle();
  assert.deepEqual([posted, st.lang, cur, form.lang.value], [["en"], "en", "en", "ko"]);
  press("ko");
  siteLang.set("en");  // back again before the server answered
  await settle();
  assert.deepEqual([posted, st.lang, cur], [["en", "ko", "en"], "en", "en"]);
  fail = true;
  press("ko");  // the server did not answer: the page is in Korean, the seat still reads English
  await settle();
  assert.deepEqual([st.lang, cur], ["en", "ko"]);
  press("en");
  assert.deepEqual([st.lang, cur, replies.length], ["en", "en", 0]);
});

test("leaving before the room's first state could be read keeps the room to come back to", async () => {
  const source = script.slice(script.indexOf('  $("btn-leave").addEventListener('), script.indexOf("  });\n", script.indexOf('  $("btn-leave").addEventListener(')) + 6);
  const left = async (st) => {
    let click;
    const kept = [];
    runInNewContext(source, { $: () => ({ addEventListener: (_, fn) => { click = fn; } }), st, sess: { code: "TEST" }, confirm: () => true, tx: (ko) => ko, leaveRoom: (_msg, keep) => kept.push(!!keep) });
    await click();
    return kept;
  };
  assert.deepEqual([await left(null), await left({ status: "running" }), await left({ status: "finished" })], [[true], [true], [false]]);
});

test("the host back in a waiting room gets that room's picks in the form, not a new room's", async () => {
  const source = script.slice(script.indexOf("  let taking = null;"), script.indexOf('  $("form-create").addEventListener("click", () => setTimeout(pushRoom, 0));'));
  const take = async (settings) => {
    const box = { st: { code: "TEST", settings, you: { name: "ann" } }, form: { lang: {}, game: {}, difficulty: {} }, PICK_URL: false, PICK_MODELS: false,
      mode: "", leaguePick: null, meAt: 0, playerName: "", plan: [{ who: "me" }, { who: "model" }, { who: "model" }, { who: "model" }], myAgents: [], sentBody: "", picksOf: null,
      seats: [{ seat: "s1", kind: "codex_cli", model: "m1", think: "low" }], inRoom: () => true, loadMyAgents: async () => {}, segSync() {}, renderGamePicker() {},
      loadModels: async () => { box.form.game.value = "mix"; box.form.difficulty.value = "1"; }, show() {}, renderSeatRows() {}, roomBody: () => "sent", document: { querySelector: () => null } };
    box.$ = () => box.form;
    await runInNewContext(source + "\ntakeRoomPicks()", box);
    return JSON.parse(JSON.stringify(box));
  };
  const people = await take({ plan: [{ who: "human" }, { who: "human" }, { who: "human" }, { who: "me" }], difficulty: 91, game: "mix", model_lang: "en", league: null });
  assert.deepEqual([people.plan.map((x) => x.who), people.meAt, people.PICK_MODELS, people.playerName], [["human", "human", "human", "me"], 3, false, "ann"]);
  assert.deepEqual([people.form.lang.value, people.form.difficulty.value, people.sentBody, people.picksOf], ["en", "91", '"sent"', "TEST"]);
  const picked = await take({ plan: [{ who: "me" }, { who: "human" }, { who: "model", seat: "s1" }, { who: "model", kind: "ollama", model: "m2", think: "high" }], difficulty: null, game: "mines", model_lang: "ko", league: null });
  assert.deepEqual([picked.PICK_MODELS, picked.form.game.value, picked.form.difficulty.value], [true, "mines", ""]);
  assert.deepEqual(picked.plan.slice(2), [{ who: "model", kind: "codex_cli", model: "m1", think: "low" }, { who: "model", kind: "ollama", model: "m2", think: "high" }]);
});

test("a saved room the server does not answer for is still offered, and only a room that is gone is forgotten", async () => {
  const source = script.slice(script.indexOf("  async function checkUnfinished() {"), script.indexOf("  function blockedByUnfinished() {"));
  const check = async (reply, meanwhile) => {
    let saved = { code: "TEST", token: "t" };
    const shown = [], els = {};
    const box = { sess: null, unfinished: null, loadSess: () => saved, clearSess() { saved = null; }, show: (_id, on) => shown.push(on), $: (id) => (els[id] = els[id] || {}), tx: (ko) => ko, encodeURIComponent,
      api: async () => { if (meanwhile) saved = meanwhile; if (reply instanceof Error) throw reply; return reply; } };
    await runInNewContext(source + "\ncheckUnfinished()", box);
    return [!!box.unfinished, shown.at(-1), saved && saved.code];
  };
  const err = (status) => Object.assign(new Error("no"), { status });
  assert.deepEqual(await check(err(undefined)), [true, true, "TEST"]);
  assert.deepEqual(await check(err(404)), [false, false, null]);
  assert.deepEqual(await check({ you: {}, status: "running" }), [true, true, "TEST"]);
  assert.deepEqual(await check({ you: {}, status: "finished" }), [false, false, null]);
  assert.deepEqual(await check(err(404), { code: "NEXT", token: "n" }), [false, false, "NEXT"]);
});
