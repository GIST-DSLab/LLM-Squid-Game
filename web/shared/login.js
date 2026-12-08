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
  window.web5Login = { token: store.get, headers };

  const css = `
.site-login { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; }
.site-login a, .site-login button { all: unset; cursor: pointer; padding: 4px 11px; border: 1px solid var(--border, #3a3a44);
  border-radius: 999px; color: var(--text, #eee); font-size: 12.5px; }
.site-login a:hover, .site-login button:hover { border-color: var(--accent, #e6007e); }
.site-login .who { color: var(--text-dim, #9a9aa6); font-family: var(--mono, ui-monospace, monospace); }
.site-login .held { display: inline-flex; align-items: center; gap: 8px; color: var(--text-dim, #9a9aa6); }
.site-login .held b { color: var(--text, #eee); font-family: var(--mono, ui-monospace, monospace); font-weight: 500; }
.held-meter { position: relative; display: inline-block; width: 76px; height: 6px; border-radius: 999px;
  background: color-mix(in srgb, var(--text-dim, #9a9aa6) 22%, transparent); overflow: visible; }
.held-meter > i { position: absolute; inset: 0 auto 0 0; border-radius: inherit; background: var(--held-c);
  box-shadow: 0 0 8px -1px var(--held-c); transition: width .4s ease, background-color .4s ease; }
.held-meter > u { position: absolute; top: -2px; bottom: -2px; width: 1.5px; background: var(--text-dim, #9a9aa6); opacity: .7; }
[data-held="ok"] { --held-c: var(--ok, #7fc2b1); }
[data-held="low"] { --held-c: var(--warn, #e3b23c); }
[data-held="out"] { --held-c: var(--danger, #e0575b); }
.site-login [data-held="out"] b { color: var(--danger, #e0575b); }
.site-login .lvl { display: inline-flex; align-items: center; gap: 7px; color: var(--text-dim, #9a9aa6); }
.site-login .lvl b { color: var(--text, #eee); font-family: var(--mono, ui-monospace, monospace); font-weight: 500; }
.site-login .lvl[hidden] { display: none; }
.site-login .lvl .held-meter { width: 54px; --held-c: var(--accent, #e6007e); }`;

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

  // arena/held.py: a logged-in person's held tokens stay in the top bar on every page (GET /api/me "held"),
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

  function paint(box, me) {
    if (me) {
      box.innerHTML = (me.held ? '<a class="held" href="mine.html"><span class="lang-ko">보유 토큰</span><span class="lang-en">Held tokens</span><span class="held-bar"></span><b></b></a>' : "") +
        '<a class="lvl" href="mine.html" hidden><span class="lvl-bar"></span><b></b></a>' +
        '<a class="who" href="mine.html"></a><button type="button">' +
        '<span class="lang-ko">로그아웃</span><span class="lang-en">Log out</span></button>';
      paintHeld(box, me.held);
      paintLevel(box);
      const who = box.querySelector(".who");
      who.textContent = me.name || "@" + me.login;  // the name set on my records, else the GitHub login;  // my records (web/pages/mine); plain text while that page is gone
      fetch("mine.html", { method: "HEAD" }).then(function (r) { if (!r.ok) who.removeAttribute("href"); }).catch(function () {});
      box.querySelector("button").addEventListener("click", function () {
        fetch(api("/api/logout"), { method: "POST", headers: headers() }).catch(function () { /* offline */ })
          .finally(function () { store.set(""); paint(box, null); });
      });
    } else {
      box.innerHTML = '<a><span class="lang-ko">GitHub로 로그인</span><span class="lang-en">Log in with GitHub</span></a>';
      box.querySelector("a").href = api("/api/login/github");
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
        bar.appendChild(box);  // the right end, after the KO / EN toggle
        if (r.status !== 200) { store.set(""); paint(box, null); return; }
        return r.json().then(function (me) {
          paint(box, me);
          claimInvite();
          setInterval(function () {
            if (!store.get()) return;
            fetch(api("/api/me"), { headers: headers() })
              .then(function (r2) { return r2.status === 200 ? r2.json() : null; })
              .then(function (m2) { if (m2) { paintHeld(box, m2.held); paintLevel(box); } })
              .catch(function () { /* offline: keep the last number */ });
          }, HELD_EVERY_MS);
        });
      })
      .catch(function () { /* the API is down: no button */ });
  });
})();
