// Site-wide KO / EN switch (11-20 researcher): a two-button toggle at the right end of every page's top bar.
// It switches only what the site already has in both languages -- the nav labels (English + .nav-ko), and whatever a page
// does on the "site-lang" event (the arena: the language this seat reads; the game log: its prompts). Pages written in
// one language stay as they are; a short note beside the toggle says so. Nothing is translated here.
// A page lists the languages it has in <html data-langs="ko en">; without it, its <html lang>.
// What a page writes in both languages (12-08 researcher: every page in both):
//   text in the HTML      <span class="lang-ko">..</span><span class="lang-en">..</span> (CSS hides one)
//   an attribute          title / placeholder / aria-label / alt in Korean, its English in data-en-title etc.;
//                         <title data-en=".."> for the tab title (swapped here, also after siteLang.apply(root))
//   text a script writes  siteLang.t("한국어", "English") at the time it writes; a page draws again on "site-lang"
(function () {
  const KEY = "site-lang";
  const html = document.documentElement;
  let cur = null;
  try { cur = localStorage.getItem(KEY); } catch (_) { /* storage blocked */ }
  if (cur !== "ko" && cur !== "en") cur = "ko";
  html.dataset.siteLang = cur;

  const css = `
html[data-site-lang="ko"] .nav-en, html[data-site-lang="ko"] .lang-en { display: none !important; }
html[data-site-lang="en"] .nav-ko, html[data-site-lang="en"] .lang-ko { display: none !important; }
html[data-site-lang="ko"] nav.tabs a .nav-ko { margin-left: 0; font-size: inherit; color: inherit; }
.site-lang { display: inline-flex; align-items: center; gap: 8px; margin-left: auto; }
.site-lang-seg { display: inline-flex; border: 1px solid var(--border, #3a3a44); border-radius: 999px; overflow: hidden; }
.site-lang-seg button { all: unset; cursor: pointer; padding: 4px 11px; font: 600 12px/1.2 var(--mono, ui-monospace, monospace);
  letter-spacing: .06em; color: var(--text-dim, #9a9aa6); }
.site-lang-seg button[aria-pressed="true"] { background: var(--accent, #e6007e); color: #fff; }
.site-lang-seg button:focus-visible { outline: 2px solid var(--accent, #e6007e); outline-offset: -2px; }
.site-lang-note { font-size: 11.5px; color: var(--text-dim, #9a9aa6); white-space: nowrap; }
@media (max-width: 640px) { .site-lang-note { display: none; } }`;

  function langsOfPage() {
    return (html.dataset.langs || html.getAttribute("lang") || "ko").split(/[\s,]+/).filter(Boolean);
  }
  // nav links read "English <span class=nav-ko>한국어</span>": wrap the English text so either side can be hidden
  function wrapNav() {
    document.querySelectorAll("nav.tabs a").forEach((a) => {
      if (!a.querySelector(".nav-ko") || a.querySelector(".nav-en")) return;
      [...a.childNodes].forEach((n) => {
        if (n.nodeType === 3 && n.textContent.trim()) {
          const s = document.createElement("span");
          s.className = "nav-en";
          s.textContent = n.textContent.trim();
          n.replaceWith(s, document.createTextNode(" "));
        }
      });
    });
  }
  const ATTRS = ["title", "placeholder", "aria-label", "alt"];
  function apply(root) {  // the Korean value is kept in data-ko-<attr> the first time it is swapped
    root = root || document;
    ATTRS.forEach((a) => root.querySelectorAll(`[data-en-${a}]`).forEach((el) => {
      if (!el.hasAttribute("data-ko-" + a)) el.setAttribute("data-ko-" + a, el.getAttribute(a) || "");
      el.setAttribute(a, el.getAttribute((cur === "en" ? "data-en-" : "data-ko-") + a));
    }));
    root.querySelectorAll("option[data-en]").forEach((o) => {  // an <option> holds no spans: its text is swapped
      if (!o.hasAttribute("data-ko")) o.setAttribute("data-ko", o.textContent);
      o.textContent = o.getAttribute(cur === "en" ? "data-en" : "data-ko");
    });
    const t = document.querySelector("title[data-en]");
    if (t && root === document) {
      if (!t.hasAttribute("data-ko")) t.setAttribute("data-ko", t.textContent);
      t.textContent = t.getAttribute(cur === "en" ? "data-en" : "data-ko");
    }
  }
  function paint() {
    apply(document);
    document.querySelectorAll(".site-lang-seg button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.l === cur)));
    const note = document.querySelector(".site-lang-note");
    if (note) {
      const has = langsOfPage();
      note.textContent = has.includes(cur) ? "" : cur === "en" ? "This page is in Korean only for now" : "이 페이지는 아직 영어판만 있습니다";
    }
  }
  function set(l) {
    if ((l !== "ko" && l !== "en") || l === cur) return;
    cur = l;
    html.dataset.siteLang = l;
    try { localStorage.setItem(KEY, l); } catch (_) { /* storage blocked */ }
    paint();
    window.dispatchEvent(new CustomEvent("site-lang", { detail: l }));
  }
  function mount() {
    const st = document.createElement("style");
    st.textContent = css;
    document.head.appendChild(st);
    wrapNav();
    const bar = document.querySelector("header.topbar");
    if (bar && !bar.querySelector(".site-lang")) {
      const box = document.createElement("div");
      box.className = "site-lang";
      box.innerHTML = '<span class="site-lang-note" aria-live="polite"></span>' +
        '<span class="site-lang-seg" role="group" aria-label="Language / 언어">' +
        '<button type="button" data-l="ko" title="한국어">KO</button><button type="button" data-l="en" title="English">EN</button></span>';
      box.addEventListener("click", (ev) => { const b = ev.target.closest("button[data-l]"); if (b) set(b.dataset.l); });
      bar.appendChild(box);
    }
    paint();
  }
  window.siteLang = { get: () => cur, set, apply, t: (ko, en) => (cur === "en" ? en : ko) };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();

// Every page can come and go (web/pages/<page>): a link to another page of the site (a relative .html address)
// whose page is not there is hidden, so deleting a page folder needs no edit elsewhere. One HEAD request per address.
document.addEventListener("DOMContentLoaded", function () {
  const links = {};
  document.querySelectorAll('a[href$=".html"]').forEach(function (a) {
    const href = a.getAttribute("href");
    if (/^[a-z]+:|^\/\//i.test(href)) return;  // another site
    (links[href] = links[href] || []).push(a);
  });
  Object.keys(links).forEach(function (href) {
    fetch(href, { method: "HEAD" })
      .then(function (r) { if (!r.ok) links[href].forEach(function (a) { a.style.display = "none"; }); })  // not .hidden: .btn sets its own display
      .catch(function () { /* offline or file://: leave the links */ });
  });
});
