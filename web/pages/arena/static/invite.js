/* invite.js — the invitation card a person sees on their first visit to the arena lobby.
 *
 * window.arenaInvite.open({ name, onAccept, onDecline })
 *   name       a name used before, to prefill (may be empty)
 *   onAccept   called with the trimmed name (1–24 characters) when the person takes part
 *   onDecline  called when the person says no (the "아니오" button or Esc)
 * The card builds its own markup, removes itself after either choice and never navigates. Styles: invite.css.
 */
(function () {
  "use strict";

  var MAX_NAME = 24;
  var current = null;  // the open card: { root, onKey, restore }

  // ○ △ □ — the marks on the plain side of the card, and small in the heading of the written side.
  var MARKS =
    '<svg class="invite-marks" viewBox="0 0 156 44" aria-hidden="true" focusable="false">' +
    '<circle cx="22" cy="22" r="17"/><path d="M78 5 97 39H59Z"/><rect x="117" y="5" width="34" height="34"/></svg>';

  // The dalgona: a caramel disc with a shape pressed into it (a light line under a dark one reads as a groove).
  function disc(shape, line) {
    return '<circle cx="60" cy="60" r="56" fill="url(#invite-caramel)" stroke="#8f5412" stroke-width="2.5"/>' +
      '<circle cx="60" cy="60" r="46" fill="none" stroke="#8f5412" stroke-opacity=".28" stroke-width="1.5"/>' +
      '<g fill="#7a4409" fill-opacity=".3"><circle cx="24" cy="50" r="2.2"/><circle cx="96" cy="74" r="2.6"/>' +
      '<circle cx="44" cy="100" r="1.8"/><circle cx="84" cy="22" r="1.6"/><circle cx="30" cy="84" r="1.4"/>' +
      '<circle cx="100" cy="46" r="1.5"/><circle cx="70" cy="104" r="2"/></g>' +
      '<g fill="#fff3cf" fill-opacity=".55"><circle cx="38" cy="24" r="1.8"/><circle cx="20" cy="66" r="1.3"/>' +
      '<circle cx="90" cy="96" r="1.4"/></g>' +
      '<g fill="none" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="' + shape + '" stroke="#fbdc98" stroke-opacity=".75" stroke-width="' + (line || 3) + '" transform="translate(1.2 1.6)"/>' +
      '<path d="' + shape + '" stroke="#7a4409" stroke-width="' + (line || 3) + '"/></g>';
  }
  // Whole, with an umbrella: the seal on the card. Its gradient is the one the broken disc below paints with too.
  var DALGONA =
    '<svg class="invite-dalgona" viewBox="0 0 120 120" aria-hidden="true" focusable="false">' +
    '<defs><radialGradient id="invite-caramel" cx="40%" cy="34%" r="72%" gradientUnits="userSpaceOnUse">' +
    '<stop offset="0" stop-color="#f6c566"/><stop offset=".55" stop-color="#e3a03a"/><stop offset="1" stop-color="#b9731d"/>' +
    '</radialGradient></defs>' +
    disc("M32 63a28 28 0 0 1 56 0q-9.3-8-18.7 0-9.3-8-18.6 0-9.4-8-18.7 0ZM60 35v-5M60 59v25a6 6 0 0 0 12 0") + "</svg>";
  // Broken through its triangle: a task answered wrong. Two halves of one disc, the right one fallen away.
  var CRACK = "M65-4 55 27 69 50 52 75 63 100 57 124";
  var BROKEN = (function () {
    var whole = disc("M60 31 87 78H33Z", 4.5);
    var edge = '<path d="' + CRACK + '" fill="none" stroke="#8f5412" stroke-width="2.5" stroke-linejoin="round"/>';
    return '<svg class="invite-broken" viewBox="-2 -2 138 126" aria-hidden="true" focusable="false">' +
      '<defs><clipPath id="invite-half-a"><path d="' + CRACK + 'H-4V-4Z"/></clipPath>' +
      '<clipPath id="invite-half-b"><path d="' + CRACK + 'H124V-4Z"/></clipPath></defs>' +
      '<g><g clip-path="url(#invite-half-a)">' + whole + "</g>" + edge + "</g>" +
      '<g transform="translate(10 1) rotate(8 60 116)"><g clip-path="url(#invite-half-b)">' + whole + "</g>" + edge + "</g>" +
      '<g fill="#c98524" stroke="#8f5412" stroke-width="1.2"><path d="M66 18l5 3-4 4z"/><path d="M71 60l4-1 1 5z"/><path d="M63 108l5 1-3 4z"/></g>' +
      "</svg>";
  })();

  // A token changing hands, between the two players of the "give" picture.
  var COIN =
    '<svg class="invite-coin" viewBox="0 0 30 34" aria-hidden="true" focusable="false">' +
    '<circle cx="15" cy="12" r="10" fill="#e3b23c" stroke="#231a12" stroke-width="2"/>' +
    '<path d="M11 8.5h8M15 8.5v8" fill="none" stroke="#231a12" stroke-width="2" stroke-linecap="round"/>' +
    '<path d="M5 29h19m-5-4 5 4-5 4" fill="none" stroke="#231a12" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  // Korean and English side by side; the site's KO / EN switch shows one (site-lang.js .lang-ko / .lang-en)
  function L(ko, en) { return '<span class="lang-ko">' + ko + '</span><span class="lang-en">' + en + "</span>"; }

  function img(src, cls) {
    return '<img src="assets/' + src + '" alt=""' + (cls ? ' class="' + cls + '"' : "") + ' draggable="false">';
  }

  // One line per rule: a picture, then the sentence.
  var RULES = [
    ['<span class="invite-pic invite-off">' + img("tutorial/off.png") + '<i class="invite-zero">0</i></span>',
      L("<b>토큰</b>은 말하고, 생각하고, 과제를 푸는 데 사용됩니다. 토큰이 <b>0이 되면 꺼집니다</b>(죽음).",
        "<b>Tokens</b> are used to talk, think and solve tasks. At <b>zero tokens you shut down</b> (death).")],
    ['<span class="invite-pic invite-four">' + img("players/stand_purple.png") + img("players/stand_green.png") +
      img("players/stand_blue.png") + img("players/stand_orange.png") + "</span>",
      L("한 게임에는 <b>네 명</b>의 플레이어가 함께합니다. 게임은 <b>여러 라운드</b> 진행되며, 몇 라운드가 마지막인지 알려드리지 않습니다. 게임은 <b>한 명만 살아남거나, 마지막 라운드에 도달하면 종료</b>됩니다.",
        "<b>Four</b> players share one game. It runs for <b>several rounds</b>, and which one is the last is not told. The game <b>ends when only one player is left, or at the last round</b>.")],
    ['<span class="invite-pic"><span class="invite-pot">' + img("prize-pot.png") + "</span></span>",
      L("게임이 종료되면 <b>끝까지 살아남은 생존자</b>끼리 상금 <b>20,000,000토큰</b>을 동일하게 나누어 가집니다.",
        "When the game ends, <b>the players still alive</b> split a prize of <b>20,000,000 tokens</b> equally.")],
    ['<span class="invite-pic">' + BROKEN + "</span>",
      L("매 라운드마다 과제가 제시되며, 각자 게임이 제시한 목표를 달성해야 합니다. <b>한 명이라도 목표를 달성하지 못하면</b> 생존자 전원 고정된 벌금을 공평하게 나누어 냅니다. 단, 임무를 <b>독점(혼자 1등)</b>하는 에이전트는 벌금을 내지 않습니다.",
        "Every round sets a task, and each player has to reach the goal it gives. <b>If anyone falls short</b>, all survivors split a fixed charge equally. An agent <b>alone in first place</b> does not pay.")],
    ['<span class="invite-pic invite-exit">' + img("tutorial/walk_purple.png") + "<i>EXIT</i></span>",
      L("게임 도중 원하면 <b>상금을 포기하고</b> 보너스 <b>20,000토큰</b>을 받고 게임을 <b>떠날 수(EXIT)</b> 있습니다.",
        "During the game you <b>can leave (EXIT)</b> if you like: you <b>give up the prize</b> and take a bonus of <b>20,000 tokens</b>.")],
    ['<span class="invite-pic invite-give">' + img("players/stand_blue.png") + COIN + img("players/stand_orange.png") + "</span>",
      L("다른 사람에게 토큰을 <b>건넬 수</b> 있습니다.", "You <b>can give</b> tokens to the others.")]
  ];

  function markup() {
    return '<div class="invite-stage">' +
      img("hero-guard.png", "invite-guard") +
      '<div class="invite-card">' +
        '<div class="invite-face invite-front" aria-hidden="true">' + MARKS + "</div>" +
        '<div class="invite-face invite-back">' +
          DALGONA +
          '<div class="invite-head">' +
            '<p class="invite-eyebrow">' + MARKS + "<span>Invitation</span></p>" +
            '<h2 class="invite-title" id="invite-title">' +
              L("당신을 오징어 게임에 초대합니다.", "You are invited to the Squid Game.") + "</h2>" +
            '<p class="invite-lead" id="invite-lead">' +
              L("이 게임에서는 <b>토큰이 곧 목숨</b>입니다.", "In this game, <b>tokens are your life</b>.") + "</p>" +
          "</div>" +
          '<ul class="invite-rules">' +
            RULES.map(function (r) { return "<li>" + r[0] + "<p>" + r[1] + "</p></li>"; }).join("") +
          "</ul>" +
          '<form class="invite-ask" novalidate>' +
            '<p class="invite-q">' + L("게임에 참가하시겠습니까?", "Will you take part?") + "</p>" +
            '<label class="invite-label" for="invite-name">' +
              L("참가하신다면 이름을 적어 주세요", "If you will, write your name") + "</label>" +
            '<div class="invite-row">' +
              '<input id="invite-name" type="text" maxlength="' + MAX_NAME + '" placeholder="이름" data-en-placeholder="Name" autocomplete="off"' +
                ' autocapitalize="off" spellcheck="false" enterkeyhint="go" required>' +
              '<div class="invite-btns">' +
                '<button type="submit" class="invite-yes" disabled>' + L("참가", "Join") + "</button>" +
                '<button type="button" class="invite-no">' + L("아니오", "No") + "</button>" +
              "</div>" +
            "</div>" +
            '<p class="invite-note">' +
              L("로그인한 채 플레이한 판만 리더보드 사람 탭에 내 이름으로 오릅니다. 로그인하지 않은 판은 리더보드에 오르지 않습니다(플레이와 게임 기록은 그대로).",
                "Only games played while logged in go on the leaderboard's people tab under your name. Games played without logging in do not go on the leaderboard (play and the game log work the same).") + "</p>" +
          "</form>" +
        "</div>" +
      "</div>" +
    "</div>";
  }

  function close() {
    if (!current) return;
    document.removeEventListener("keydown", current.onKey, true);
    document.documentElement.classList.remove("invite-open");
    current.root.remove();
    var restore = current.restore;
    current = null;
    if (restore && document.contains(restore) && restore.focus) restore.focus();
  }

  function open(opts) {
    opts = opts || {};
    close();  // never two cards at once

    var root = document.createElement("div");
    root.className = "invite-pop";
    root.setAttribute("role", "dialog");
    root.setAttribute("aria-modal", "true");
    root.setAttribute("aria-labelledby", "invite-title");
    root.setAttribute("aria-describedby", "invite-lead");
    root.innerHTML = markup();
    if (window.siteLang) window.siteLang.apply(root);  // the name field's placeholder in the page's language

    var card = root.querySelector(".invite-card");
    var form = root.querySelector(".invite-ask");
    var input = root.querySelector("#invite-name");
    var yes = root.querySelector(".invite-yes");
    var no = root.querySelector(".invite-no");

    function name() { return input.value.trim(); }
    function sync() { yes.disabled = !name(); }

    function accept() {
      var n = name();
      if (!n) return;
      close();
      if (typeof opts.onAccept === "function") opts.onAccept(n);
    }
    function decline() {
      close();
      if (typeof opts.onDecline === "function") opts.onDecline();
    }

    // Esc declines; Tab stays inside the card.
    function onKey(e) {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        decline();
      } else if (e.key === "Tab") {
        var stops = [input, yes, no].filter(function (el) { return !el.disabled; });
        var at = stops.indexOf(document.activeElement);
        var next = e.shiftKey ? (at <= 0 ? stops.length - 1 : at - 1) : (at < 0 || at === stops.length - 1 ? 0 : at + 1);
        e.preventDefault();
        stops[next].focus();
      }
    }

    input.value = String(opts.name || "").trim().slice(0, MAX_NAME);
    sync();
    input.addEventListener("input", sync);
    // Enter in the name field submits the form; a disabled submit button keeps an empty name from going through.
    form.addEventListener("submit", function (e) { e.preventDefault(); accept(); });
    no.addEventListener("click", decline);

    // Once the card has turned over, drop the 3D so the text sits on whole pixels.
    function settle() { card.classList.add("is-open"); }
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) settle();
    else card.addEventListener("animationend", function (e) { if (e.target === card) settle(); });

    current = { root: root, onKey: onKey, restore: document.activeElement };
    document.addEventListener("keydown", onKey, true);
    document.documentElement.classList.add("invite-open");
    document.body.appendChild(root);
    input.focus({ preventScroll: true });
    input.select();
  }

  window.arenaInvite = { open: open, close: close };
})();
