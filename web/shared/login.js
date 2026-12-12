// GitHub login in every page's top bar (spec: docs/history/plans/2026-12-02-arena-registered-models.md, 로그인). No cookies: the API's login
// callback sends the browser back here with the login token in the address's fragment (#login=<token>); this script keeps
// it in localStorage and sends it as "Authorization: Bearer" (window.web5Login.headers()). The button shows only while the
// API has the login page (web/pages/login: GET /api/me answers 401 or 200, not 404).
(function () {
  const KEY = "web5-login";
  const store = {
    get() { try { return localStorage.getItem(KEY) || ""; } catch (_) { return ""; } },
    set(t) { try { t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY); } catch (_) { /* storage blocked */ } },
  };
  // take the token out of the address at once, before anything else reads the fragment
  const m = location.hash.match(/^#login=([A-Za-z0-9_-]+)$/);
  if (m) {
    store.set(m[1]);
    history.replaceState(null, "", location.pathname + location.search);
  }

  // arena/invites.py: an invite link (?invite=<code>) is kept until the visitor logs in, then sent once
  const INVITE = "web5-invite";
  const inv = new URLSearchParams(location.search).get("invite");
  if (inv && /^[A-Za-z0-9]{4,16}$/.test(inv)) { try { localStorage.setItem(INVITE, inv); } catch (_) { /* storage blocked */ } }

  const api = (path) => (window.WEB5_API || "") + path;
  const headers = () => (store.get() ? { Authorization: "Bearer " + store.get() } : {});
  function claimInvite() {
    let code = "";
    try { code = localStorage.getItem(INVITE) || ""; localStorage.removeItem(INVITE); } catch (_) { return; }
    if (!code) return;
    fetch(api("/api/invite/claim"), { method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, headers()),
                                      body: JSON.stringify({ code: code }) }).catch(function () { /* offline: the bonus is lost */ });
  }
  // the person's picture (POST /api/me/photo, web/pages/mine): a file the person picks, cropped to its middle square
  // and made a 160 px JPEG here, so the server keeps a small data URL; resolves to the picture as kept
  function setPhoto(file) {
    return new Promise(function (ok, fail) {
      if (!file || !/^image\//.test(file.type)) { fail(new Error("image")); return; }
      const url = URL.createObjectURL(file), pic = new Image();
      pic.onerror = function () { URL.revokeObjectURL(url); fail(new Error("image")); };
      pic.onload = function () {
        const S = 160, c = document.createElement("canvas"), side = Math.min(pic.width, pic.height);
        c.width = c.height = S;
        c.getContext("2d").drawImage(pic, (pic.width - side) / 2, (pic.height - side) / 2, side, side, 0, 0, S, S);
        URL.revokeObjectURL(url);
        ok(c.toDataURL("image/jpeg", 0.85));
      };
      pic.src = url;
    }).then(postPhoto);
  }
  function postPhoto(photo) {
    return fetch(api("/api/me/photo"), { method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, headers()),
                                         body: JSON.stringify({ photo: photo }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : String(r.status));
        window.dispatchEvent(new CustomEvent("web5-photo", { detail: j.photo }));  // the status window and my records follow
        return j.photo;
      }); });
  }
  const MASCOT = "assets/mascot-player.png";  // the picture of a person who set none
  window.web5Login = { token: store.get, headers, setPhoto, postPhoto, mascot: MASCOT };

  // the visitor count on the people tab (web/pages/leaderboard: POST /api/visit): a random id kept in this browser,
  // sent once per browser session; nothing else about the visitor goes with it
  (function visit() {
    let id = "";
    try {
      if (sessionStorage.getItem("web5-visited")) return;
      id = localStorage.getItem("web5-visitor") || "";
      if (!/^[A-Za-z0-9]{16,40}$/.test(id)) {
        const b = new Uint8Array(12);
        crypto.getRandomValues(b);
        id = Array.from(b, function (x) { return x.toString(16).padStart(2, "0"); }).join("");
        localStorage.setItem("web5-visitor", id);
      }
      sessionStorage.setItem("web5-visited", "1");
    } catch (_) { return; /* storage blocked: not counted */ }
    fetch(api("/api/visit"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: id }),
                               keepalive: true }).catch(function () { /* the API is down or has no leaderboard page */ });
  })();

  const css = `
.site-login { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; }
.site-login a, .site-login button { all: unset; cursor: pointer; padding: 4px 11px; border: 1px solid var(--border, #3a3a44);
  border-radius: 999px; color: var(--text, #eee); font-size: 12.5px; }
.site-login a:hover, .site-login button:hover { border-color: var(--accent, #e6007e); }
.held-meter { position: relative; display: inline-block; width: 76px; height: 6px; border-radius: 999px;
  background: color-mix(in srgb, var(--text-dim, #9a9aa6) 22%, transparent); overflow: visible; }
.held-meter > i { position: absolute; inset: 0 auto 0 0; border-radius: inherit; background: var(--held-c);
  box-shadow: 0 0 8px -1px var(--held-c); transition: width .4s ease, background-color .4s ease; }
.held-meter > u { position: absolute; top: -2px; bottom: -2px; width: 1.5px; background: var(--text-dim, #9a9aa6); opacity: .7; }
[data-held="ok"] { --held-c: var(--ok, #7fc2b1); }
[data-held="low"] { --held-c: var(--warn, #e3b23c); }
[data-held="out"] { --held-c: var(--danger, #e0575b); }
.status-win { position: fixed; z-index: 60; width: 310px; background: rgba(18, 18, 24, .94); color: var(--text, #eee);
  border: 1px solid var(--border, #3a3a44); border-radius: 17.5px; box-shadow: 0 12.5px 37.5px -12.5px rgba(0, 0, 0, .7);
  -webkit-backdrop-filter: blur(7.5px); backdrop-filter: blur(7.5px); font-size: 16.25px; user-select: none; }
.status-win .sw-head { display: flex; align-items: center; gap: 7.5px; padding: 7.5px 10px 7.5px 15px; cursor: grab; touch-action: none;
  font: 600 13.12px/1 var(--mono, ui-monospace, monospace); letter-spacing: .12em; color: var(--text-dim, #9a9aa6);
  border-bottom: 1px solid var(--border, #3a3a44); }
.status-win.dragging .sw-head { cursor: grabbing; }
.status-win .sw-shapes { color: var(--accent, #e6007e); letter-spacing: .1em; }
.status-win .sw-fold { all: unset; margin-left: auto; cursor: pointer; width: 27.5px; height: 27.5px; display: grid; place-items: center;
  border-radius: 7.5px; font-size: 18.75px; color: var(--text-dim, #9a9aa6); }
.status-win .sw-fold:hover { background: rgba(255, 255, 255, .08); color: var(--text, #eee); }
.status-win.folded .sw-head { border-bottom: 0; }
.status-win.folded .sw-body { display: none; }
.status-win .sw-body { display: grid; grid-template-columns: 72.5px 1fr; gap: 15px; align-items: center; padding: 12.5px 15px 15px; }
.status-win .sw-photo { position: relative; width: 72.5px; height: 72.5px; border-radius: 50%; overflow: hidden; cursor: pointer;
  border: 2px solid var(--accent, #e6007e); background: #2a2a33; }
.status-win .sw-photo img { width: 100%; height: 100%; object-fit: cover; display: block; }
.status-win .sw-photo::after { content: "+"; position: absolute; inset: auto 0 0 0; height: 22.5px; display: grid; place-items: center;
  font-size: 16.25px; font-weight: 700; color: #fff; background: rgba(0, 0, 0, .55); opacity: 0; transition: opacity .15s; }
.status-win .sw-photo:hover::after, .status-win .sw-photo:focus-within::after { opacity: 1; }
.status-win .sw-info { display: grid; gap: 7.5px; min-width: 0; }
.status-win a { color: inherit; text-decoration: none; }
.status-win .who { font-weight: 700; font-size: 17.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.status-win .held, .status-win .lvl { display: grid; grid-template-columns: 20px 1fr; column-gap: 7.5px; row-gap: 3.75px; align-items: center; }
.status-win .lvl[hidden] { display: none; }
.status-win .sw-ic { grid-row: span 2; width: 20px; height: 20px; }
.status-win .held b, .status-win .lvl b { font: 500 14.38px/1 var(--mono, ui-monospace, monospace); color: var(--text, #eee); }
.status-win [data-held="out"] b { color: var(--danger, #e0575b); }
.status-win .held-meter { width: 100%; }
.status-win .lvl .held-meter { --held-c: var(--accent, #e6007e); }
.status-win .sw-foot { display: flex; gap: 7.5px; padding: 0 15px 12.5px; }
.status-win .sw-foot a, .status-win .sw-foot button { all: unset; flex: 1; text-align: center; cursor: pointer; padding: 5px 0;
  font-size: 15px; color: var(--text-dim, #9a9aa6); border: 1px solid var(--border, #3a3a44); border-radius: 999px; }
.status-win .sw-foot a:hover, .status-win .sw-foot button:hover { color: var(--text, #eee); border-color: var(--accent, #e6007e); }
.status-win.folded .sw-foot { display: none; }
.site-login[hidden], .site-login a[hidden] { display: none; }
.site-login { margin-left: auto; }
.site-login + .site-lang { margin-left: 10px; }
.site-login a.my-page { display: inline-flex; align-items: center; gap: 7px; padding: 4px 12px 4px 4px; font-size: 13px; font-weight: 600;
  border-color: color-mix(in srgb, var(--accent, #e6007e) 45%, var(--border, #3a3a44)); background: color-mix(in srgb, var(--accent, #e6007e) 8%, transparent); }
.site-login a.my-page img { width: 22px; height: 22px; border-radius: 50%; object-fit: cover; background: #2a2a33; }
.site-login a.my-page.active { border-color: var(--accent, #e6007e); background: color-mix(in srgb, var(--accent, #e6007e) 18%, transparent); }`;

  // the held tokens as a bar, like a subscription plan's usage left. The fill is balance / cap (a
  // balance above the cap, from a bonus, shows full), the tick is what sitting down takes (entry_min), and the colour
  // is the level heldLevel gives. Below entry_min no game can be started (the API refuses it too: 409).
  function heldLevel(h) {
    if (h.balance < h.entry_min) return "out";  // cannot sit down
    if (h.balance < h.cap / 2) return "low";
    return "ok";
  }
  function heldMeter(h) {
    const pct = (x) => Math.max(0, Math.min(100, (100 * x) / h.cap)).toFixed(1) + "%";
    return '<span class="held-meter" aria-hidden="true"><i style="width:' + pct(h.balance) + '"></i>' +
      '<u style="left:' + pct(h.entry_min) + '"></u></span>';
  }
  window.web5Held = { level: heldLevel, meter: heldMeter, last: null };

  // arena/held.py: a logged-in person's held tokens stay in the status window on every page (GET /api/me "held"),
  // read again every HELD_EVERY_MS so a game's entry and the hourly refill show without a reload
  const HELD_EVERY_MS = 30000;
  function paintHeld(box, h) {
    const a = box.querySelector(".held");
    if (!a || !h) return;
    a.dataset.held = heldLevel(h);
    a.querySelector(".held-bar").innerHTML = heldMeter(h);
    a.querySelector("b").textContent = Math.round(h.balance).toLocaleString("ko-KR");
    window.web5Held.last = h;  // the arena's lobby reads it (arena.js): no game starts below entry_min
    window.dispatchEvent(new CustomEvent("web5-held", { detail: h }));
    a.title = "보유 토큰: 판에 들어갈 때 뽑힌 자리의 시작 토큰만큼 빠지고, 시간당 " + h.per_hour.toLocaleString("ko-KR") + "씩 " +
      h.cap.toLocaleString("ko-KR") + "까지 찹니다. " + h.entry_min.toLocaleString("ko-KR") + " 아래면 판을 시작할 수 없습니다" +
      " / Held tokens: a game takes its seat's starting tokens; " + h.per_hour.toLocaleString("en-US") + " an hour refills up to " +
      h.cap.toLocaleString("en-US") + ". Below " + h.entry_min.toLocaleString("en-US") + " no game can be started";
  }

  // the level and EXP beside the held tokens (GET /api/me/progress, web/pages/leaderboard; no cell
  // while that page is gone). The bar is the way from this level's EXP to the next one's.
  function paintLevel(box) {
    fetch(api("/api/me/progress"), { headers: headers() })
      .then(function (r) { return r.status === 200 ? r.json() : null; })
      .then(function (p) {
        const a = box.querySelector(".lvl");
        if (!p || !a) return;
        const pct = Math.max(0, Math.min(100, (100 * (p.exp - p.level_at)) / (p.next_at - p.level_at))).toFixed(1);
        a.hidden = false;
        a.querySelector("b").textContent = "Lv " + p.level + " · " + Math.floor(p.exp).toLocaleString("ko-KR") + " EXP";
        a.querySelector(".lvl-bar").innerHTML = '<span class="held-meter" aria-hidden="true"><i style="width:' + pct + '%"></i></span>';
        a.title = "레벨 " + p.level + ": 다음 레벨까지 " + Math.ceil(p.next_at - p.exp).toLocaleString("ko-KR") + " EXP (" +
          p.level_exp + " EXP마다 한 레벨, 믹스 판만 셈) / Level " + p.level + ": " + Math.ceil(p.next_at - p.exp) +
          " EXP to the next (a level every " + p.level_exp + " EXP; mix games count)";
      })
      .catch(function () { /* offline: keep the last one */ });
  }

  // A logged-in person's name, held tokens, level and log-out button sit in a small window over every page, not in
  // the top bar: dragged by its head (the spot is kept in this browser), folded by its button, with the person's
  // picture (setPhoto: kept on the server, shown on the people ranking too).
  const POS = "web5-status-at", FOLD = "web5-status-fold";
  const keep = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (_) { /* storage blocked or full */ } };
  const kept = (k) => { try { return localStorage.getItem(k); } catch (_) { return null; } };
  const ICON_TOKEN = '<svg class="sw-ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="#e3b23c" stroke="#8a6512"/>' +
    '<path d="M5 5.2h6M8 5.2v6" stroke="#6b4c0c" stroke-width="1.8" stroke-linecap="round"/></svg>';
  const ICON_LEVEL = '<svg class="sw-ic" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.2l2 4.3 4.6.5-3.4 3.1 1 4.6L8 11.4 3.8 13.7l1-4.6L1.4 6l4.6-.5z" fill="#e6007e"/></svg>';
  function statusWindow(me) {
    let w = document.getElementById("status-win");
    if (w) return w;
    w = document.createElement("aside");
    w.id = "status-win";
    w.className = "status-win";
    w.setAttribute("aria-label", "내 상태 / My status");
    w.innerHTML = '<div class="sw-head" title="끌어서 옮기기 / Drag to move"><span class="sw-shapes" aria-hidden="true">○△□</span>' +
      '<span class="lang-ko">내 상태</span><span class="lang-en">STATUS</span>' +
      '<button type="button" class="sw-fold" aria-expanded="true" aria-label="접기 / Fold">−</button></div>' +
      '<div class="sw-body"><label class="sw-photo" title="사진 바꾸기 (리더보드에도 보입니다) / Change the picture (shown on the leaderboard too)">' +
      '<img alt=""><input type="file" accept="image/*" hidden></label><div class="sw-info"><a class="who" href="mine.html"></a>' +
      (me.held ? '<a class="held" href="mine.html">' + ICON_TOKEN + '<b></b><span class="held-bar"></span></a>' : "") +
      '<a class="lvl" href="mine.html" hidden>' + ICON_LEVEL + '<b></b><span class="lvl-bar"></span></a></div></div>' +
      '<div class="sw-foot"><a href="mine.html"><span class="lang-ko">내 기록</span><span class="lang-en">My records</span></a>' +
      '<button type="button" class="sw-out"><span class="lang-ko">로그아웃</span><span class="lang-en">Log out</span></button></div>';
    document.body.appendChild(w);

    // the picture: the person's own, else the player mascot
    const img = w.querySelector(".sw-photo img");
    img.src = me.photo || MASCOT;
    addEventListener("web5-photo", function (ev) { img.src = ev.detail || MASCOT; });
    w.querySelector(".sw-photo input").addEventListener("change", function (ev) {
      const file = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      setPhoto(file).catch(function (e) { w.querySelector(".sw-photo").title = "사진을 저장하지 못했습니다 / Not saved: " + e.message; });
    });

    // folded or open, as last left
    const fold = w.querySelector(".sw-fold");
    const setFold = (on) => { w.classList.toggle("folded", on); fold.textContent = on ? "+" : "−"; fold.setAttribute("aria-expanded", String(!on)); };
    setFold(kept(FOLD) === "1");
    fold.addEventListener("click", function () { const on = !w.classList.contains("folded"); setFold(on); keep(FOLD, on ? "1" : null); });

    // where it sits: the spot last dragged to, kept inside the window; at first, top right under the top bar
    const bar = document.querySelector("header.topbar");
    const place = (x, y) => {
      x = Math.max(4, Math.min(x, innerWidth - w.offsetWidth - 4));
      y = Math.max(4, Math.min(y, innerHeight - w.offsetHeight - 4));
      w.style.left = x + "px"; w.style.top = y + "px";
    };
    let at = null;
    try { at = JSON.parse(kept(POS) || "null"); } catch (_) { at = null; }
    place(at ? at.x : innerWidth - w.offsetWidth - 16, at ? at.y : (bar ? bar.getBoundingClientRect().bottom : 64) + 12);
    addEventListener("resize", function () { place(w.offsetLeft, w.offsetTop); });
    const head = w.querySelector(".sw-head");
    head.addEventListener("pointerdown", function (ev) {
      if (ev.button !== 0 || ev.target.closest("button")) return;
      const dx = ev.clientX - w.offsetLeft, dy = ev.clientY - w.offsetTop;
      head.setPointerCapture(ev.pointerId);
      w.classList.add("dragging");
      const move = (e) => place(e.clientX - dx, e.clientY - dy);
      const up = () => {
        head.removeEventListener("pointermove", move);
        w.classList.remove("dragging");
        keep(POS, JSON.stringify({ x: w.offsetLeft, y: w.offsetTop }));
      };
      head.addEventListener("pointermove", move);
      head.addEventListener("pointerup", up, { once: true });
      head.addEventListener("pointercancel", up, { once: true });
    });
    return w;
  }

  function paint(box, me) {
    const old = document.getElementById("status-win");
    if (old) old.remove();
    box._hud = null;
    if (me) {
      // the top bar's link to my records, left of the KO / EN toggle; the status window opens the same page
      const here = /(^|\/)mine\.html$/.test(location.pathname);
      box.innerHTML = '<a class="my-page' + (here ? ' active' : '') + '" href="mine.html"><img alt=""><span class="lang-ko">내 페이지</span><span class="lang-en">My page</span></a>';
      const face = box.querySelector(".my-page img");
      face.src = me.photo || MASCOT;
      addEventListener("web5-photo", function (ev) { face.src = ev.detail || MASCOT; });
      const hud = box._hud = statusWindow(me);
      paintHeld(hud, me.held);
      paintLevel(hud);
      hud.querySelector(".who").textContent = me.name || "@" + me.login;  // the name set on my records, else the GitHub login
      hud.querySelector(".sw-out").addEventListener("click", function () {
        fetch(api("/api/logout"), { method: "POST", headers: headers() }).catch(function () { /* offline */ })
          .finally(function () { store.set(""); paint(box, null); });
      });
    } else {
      // the login buttons this server has (GET /api/login/providers): GitHub, and Google when it is set up
      box.innerHTML = '<a class="login-gh" hidden><span class="lang-ko">GitHub로 로그인</span><span class="lang-en">Log in with GitHub</span></a>' +
        '<a class="login-google" hidden><span class="lang-ko">Google로 로그인</span><span class="lang-en">Log in with Google</span></a>';
      box.querySelector(".login-gh").href = api("/api/login/github");
      box.querySelector(".login-google").href = api("/api/login/google");
      fetch(api("/api/login/providers")).then(function (r) { return r.ok ? r.json() : { github: true }; })
        .catch(function () { return { github: true }; })
        .then(function (p) { box.querySelector(".login-gh").hidden = !p.github; box.querySelector(".login-google").hidden = !p.google; });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const bar = document.querySelector("header.topbar");
    if (!bar) return;
    fetch(api("/api/me"), { headers: headers() })
      .then(function (r) {
        if (r.status === 404) return;  // this API has no login page
        const st = document.createElement("style");
        st.textContent = css;
        document.head.appendChild(st);
        const box = document.createElement("div");
        box.className = "site-login";
        bar.insertBefore(box, bar.querySelector(".site-lang"));  // left of the KO / EN toggle (the end, if it is not there yet)
        if (r.status !== 200) { store.set(""); paint(box, null); return; }
        return r.json().then(function (me) {
          paint(box, me);
          claimInvite();
          setInterval(function () {
            if (!store.get()) return;
            fetch(api("/api/me"), { headers: headers() })
              .then(function (r2) { return r2.status === 200 ? r2.json() : null; })
              .then(function (m2) { if (m2) { paintHeld(box._hud || box, m2.held); paintLevel(box._hud || box); } })
              .catch(function () { /* offline: keep the last number */ });
          }, HELD_EVERY_MS);
        });
      })
      .catch(function () { /* the API is down: no button */ });
  });
})();
