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

  // 12-05 (arena/invites.py): an invite link (?invite=<code>) is kept until the visitor logs in, then sent once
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
.site-login .who { color: var(--text-dim, #9a9aa6); font-family: var(--mono, ui-monospace, monospace); }`;

  function paint(box, me) {
    if (me) {
      box.innerHTML = '<a class="who" href="mine.html"></a><button type="button">' +
        '<span class="lang-ko">로그아웃</span><span class="lang-en">Log out</span></button>';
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
        return r.json().then(function (me) { paint(box, me); claimInvite(); });
      })
      .catch(function () { /* the API is down: no button */ });
  });
})();
