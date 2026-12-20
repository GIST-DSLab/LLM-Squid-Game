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
