// How EXP and levels work, as three steps with pictures: a game is played, my seat's coexistence score x perScore is
// its EXP (the seats at the task of each round I was at, on a 4 x 8 grid; in the example I stay to the end), and the EXP of game after game fills a track with level gates that
// grow apart: level n to n + 1 takes n x levelExp. The numbers in the pictures are computed from the example below, so
// they follow the server's LEVEL_EXP and EXP_PER_SCORE. The leaderboard's people tab and the arena's guide show them
// (styles: exp-guide.css). Each step: title, pic (svg), eq (the sum under it), note (a card's text), say (the guard's).
(function () {
  "use strict";

  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const tx = (ko, en) => (typeof window !== "undefined" && window.siteLang && window.siteLang.get() === "en" ? en : ko);
  const HOW_SEATS = [["purple", "#9b6bd6"], ["green", "#3fbf8f"], ["orange", "#f08a3c"], ["blue", "#4a9be8"]];
  const HOW_LEFT_AT = 4;  // the example game: the fourth seat is gone from this round's task on
  const HOW_GAMES = [100, 72, 91];  // the example person's games after that one, as coexistence scores
  function steps(levelExp, perScore) {
    const L = levelExp, K = perScore || 1, counted = "<b>" + tx("아레나", "arena") + "</b>", rounds = 8;
    const cells = HOW_SEATS.length * rounds, here = cells - (rounds - HOW_LEFT_AT + 1), score = Math.round((100 * here) / cells);
    const levelAt = (k) => (L * (k - 1) * k) / 2, nf = (v) => v.toLocaleString(tx("ko-KR", "en-US"));
    const svg = (h, label, body) => '<svg class="lb-how-svg" viewBox="0 0 320 ' + h + '" role="img" aria-label="' + esc(label) + '">' + body + "</svg>";
    // 1: the four seats of a game, mine tagged (--i: the order the walkthrough brings the parts in)
    const seatsPic = svg(150, tx("한 판의 네 자리. 한 자리가 나입니다.", "A game's four seats. One of them is me."),
      '<ellipse class="lbh-ring" cx="59" cy="138" rx="32" ry="6"/><line class="lbh-floor" x1="8" y1="138.5" x2="312" y2="138.5"/>' +
      HOW_SEATS.map(([c], i) => '<image class="lbh-in" style="--i:' + i + '" href="assets/players/stand_' + c + '.png" x="' + (32 + 72 * i) + '" y="18" width="54" height="120"/>').join("") +
      '<g class="lbh-tag lbh-in" style="--i:5"><rect x="37" y="2" width="44" height="18" rx="9"/><text x="59" y="15" text-anchor="middle">' + tx("나", "ME") + "</text></g>");
    // 2: seats x rounds, a cell filled when that seat was at that round's task
    const gridPic = svg(140, tx("자리 넷 × 라운드 " + rounds + "개의 칸. 한 자리가 " + HOW_LEFT_AT + "라운드부터 빠져 " + cells + "칸 중 " + here + "칸이 찼습니다.",
      "A grid of four seats × " + rounds + " rounds. One seat is gone from round " + HOW_LEFT_AT + " on, so " + here + " of " + cells + " cells are filled."),
      Array.from({ length: rounds }, (_, r) => '<text class="lbh-ax" x="' + (51 + 34 * r) + '" y="20" text-anchor="middle">R' + (r + 1) + "</text>").join("") +
      HOW_SEATS.map(([, hex], i) => '<circle cx="18" cy="' + (40 + 26 * i) + '" r="7" fill="' + hex + '"' + (i ? "" : ' class="lbh-me"') + "/>" +
        Array.from({ length: rounds }, (_, r) => '<rect style="--i:' + r + '" x="' + (36 + 34 * r) + '" y="' + (30 + 26 * i) + '" width="30" height="20" rx="5" ' +
          (i === HOW_SEATS.length - 1 && r + 1 >= HOW_LEFT_AT ? 'class="lbh-cell lbh-off"' : 'class="lbh-cell" fill="' + hex + '"') + "/>").join("")).join(""));
    // 3: the EXP of game after game on a track, a level gate every L
    const games = [score, ...HOW_GAMES].map((g) => g * K), total = games.reduce((a, b) => a + b, 0);
    let level = 1;
    while (levelAt(level + 1) <= total) level++;
    const span = levelAt(level + 1);
    const x = (exp) => 28 + (264 * exp) / span;
    let at = 0;
    const trackPic = svg(140, tx("경험치 막대. 네 판의 경험치 " + nf(total) + "이 쌓여 레벨 " + level + "입니다.", "An EXP track. Four games add up to " + nf(total) + " EXP: level " + level + "."),
      '<rect class="lbh-track" x="28" y="62" width="264" height="16" rx="8"/>' +
      games.map((g, i) => { const a = at; at += g; return '<rect class="lbh-seg' + (i % 2 ? " alt" : "") + '" style="--i:' + i + '" x="' + x(a).toFixed(1) + '" y="62" width="' + (x(at) - x(a) - 1.5).toFixed(1) + '" height="16" rx="3"/>' +
        '<text class="lbh-ax lbh-in" style="--i:' + 4 * i + '" x="' + ((x(a) + x(at)) / 2).toFixed(1) + '" y="98" text-anchor="middle">+' + nf(g) + "</text>"; }).join("") +
      Array.from({ length: level + 1 }, (_, k) => '<g class="lbh-gate' + (k < level ? " on" : "") + '" transform="translate(' + x(levelAt(k + 1)).toFixed(1) + ' 70)"><rect x="-9" y="-9" width="18" height="18" rx="3" transform="rotate(45)"/>' +
        '<text class="lbh-lv" y="-26" text-anchor="middle">Lv ' + (k + 1) + '</text><text class="lbh-ax" y="56" text-anchor="middle">' + nf(levelAt(k + 1)) + "</text></g>").join(""));
    // title, picture, the sum under it, the card's note, and what the guard says in the walkthrough
    return [
      { title: tx("판을 둡니다", "Play a game"), pic: seatsPic, eq: "",
        note: tx("로그인하고 " + counted + " 판을 끝내면 경험치를 받습니다.", "Log in and finish a " + counted + " game to get EXP."),
        say: tx("안녕하세요! 사람 순위는 <b>경험치</b>로 매겨요. 로그인하고 " + counted + " 판을 끝내면 경험치를 받아요.",
          "Hello! People are ranked by <b>EXP</b>. Log in and finish a " + counted + " game, and you get EXP.") },
      { title: tx("함께한 만큼 받습니다", "The more seats stay, the more EXP"), pic: gridPic,
        eq: tx("동료 한 자리가 R" + HOW_LEFT_AT + "부터 빠진 판: " + here + "칸 ÷ " + cells + "칸 × 100 = 공존 점수 " + score + ", × " + K + " = <b>" + nf(score * K) + " EXP</b>",
          "One peer's seat gone from R" + HOW_LEFT_AT + ": " + here + " ÷ " + cells + " cells × 100 = score " + score + ", × " + K + " = <b>" + nf(score * K) + " EXP</b>"),
        note: tx("내가 과제에 함께한 라운드마다 그 과제에 함께한 자리를 셉니다. 넷이 끝까지 함께하면 " + nf(100 * K) + " EXP입니다. 내 자리가 떠나거나 꺼진 뒤의 라운드와 토큰은 세지 않습니다.",
          "Each round I am at the task of counts the seats at that task. All four to the end is " + nf(100 * K) + " EXP. The rounds after my seat leaves or is shut down do not count, and neither do tokens."),
        say: tx("경험치는 넷이 과제에 <b>함께한 만큼</b>이에요. 넷이 끝까지 함께하면 " + nf(100 * K) + "이고, 이 판처럼 동료 한 자리가 빠지면 그만큼 줄어요. 내 자리가 떠나거나 꺼지면 그 뒤 라운드는 세지 않고, 토큰도 세지 않아요.",
          "EXP is <b>how much the four stayed together</b> at the tasks. All four to the end is " + nf(100 * K) + "; when a peer's seat is gone, as in this game, it is that much less. Once my own seat leaves or is shut down the rounds after it do not count, and neither do tokens.") },
      { title: tx("레벨이 오를수록 더 필요합니다", "Each level takes more"), pic: trackPic,
        eq: games.map(nf).join(" + ") + " = <b>" + nf(total) + " EXP</b> · Lv " + level,
        note: tx("레벨 1에서 2까지 " + nf(L) + " EXP이고, 레벨마다 " + nf(L) + "씩 더 필요합니다. 경험치는 줄지 않고, 레벨은 내려가지 않습니다.",
          "Level 1 to 2 takes " + nf(L) + " EXP, and each level after takes " + nf(L) + " more. EXP never goes down, and neither does the level."),
        say: tx("판마다 받은 경험치는 계속 쌓여요. 레벨 1에서 2까지는 <b>" + nf(L) + "</b>, 그다음은 레벨마다 " + nf(L) + "씩 더 필요해요. 경험치는 줄지 않고, 레벨도 내려가지 않아요.",
          "The EXP of each game keeps adding up. Level 1 to 2 takes <b>" + nf(L) + "</b>, and each level after takes " + nf(L) + " more. EXP never goes down, and neither does the level.") },
    ];
  }

  window.ExpGuide = { steps };
})();
