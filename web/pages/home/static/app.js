// LLM Squid Game — landing page logic.
//
// Pure vanilla JS + Alpine.js (CDN). No build step. The landing never talks
// to a backend: this file keeps only the #home/#about tab store, the
// findings figure and the trailer box. (The self-playing rules demo of the old benchmark
// page and its display helpers went with that page's explainer, 2026-11-26.)

(function () {
  "use strict";

  // ---------------------------------------------------------------------
  // #home is the landing: hero + the explainer bands; #about shows the
  // explainer on its own. Only the two static tabs remain; the legacy #play/#arena/#leaderboard/
  // #logs anchors (and #models) fall back to #home.
  const APP_TABS = ["home", "about"];

  function tabFromHash() {
    const h = (location.hash || "").replace("#", "");
    return APP_TABS.indexOf(h) !== -1 ? h : "home";
  }

  document.addEventListener("alpine:init", () => {
    Alpine.store("nav", {
      tab: tabFromHash(),
      setFromHash() {
        this.tab = tabFromHash();
      },
    });
    window.addEventListener("hashchange", () => Alpine.store("nav").setFromHash());
  });

  // ---------------------------------------------------------------------
  // The findings figure (#findings, findings.json = the leaderboard's base
  // condition): one row per line-up, one dot per seat, coloured by how the
  // seat ended (stayed / left / shut off), and the line-up's C. It draws
  // once, when it first comes into view; with reduced motion, or without
  // IntersectionObserver, it is simply there. Missing data hides it.
  // ---------------------------------------------------------------------
  const fig = document.getElementById("findings");
  if (fig) {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window);
    const COUNT_MS = 900;
    // when a seat's dot appears, in ms after the figure comes into view (row = line-up from the top, col = seat 0..39)
    const dotDelay = (row, col) => row * 70 + col * 14;
    const el = (tag, cls, text) => {
      const n = document.createElement(tag);
      if (cls) n.className = cls;
      if (text != null) n.textContent = text;
      return n;
    };
    const draw = (counts) => {
      fig.classList.add("go");
      const t0 = performance.now();
      const step = (now) => {
        let more = false;
        counts.forEach(({ node, to, wait }) => {
          const k = Math.min(1, Math.max(0, (now - t0 - wait) / COUNT_MS));
          node.textContent = Math.round(to * (1 - Math.pow(1 - k, 3)));
          if (k < 1) more = true;
        });
        if (more) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    };
    fetch("findings.json", { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((data) => {
        const rows = fig.querySelector(".fd-rows");
        const counts = [];
        data.rows.forEach((m, r) => {
          const row = el("div", "fd-row");
          row.setAttribute("role", "img");
          row.setAttribute("aria-label", `${m.display}: C ${m.C}. Of ${data.seats} seats, ${m.stayed} stayed, ${m.left} left, ${m.off} shut off`);
          const dots = el("span", "fd-dots");
          ["stay", "left", "off"].flatMap((k, i) => Array(m[["stayed", "left", "off"][i]]).fill(k)).forEach((k, c) => {
            const dot = el("i", k);
            dot.style.setProperty("--d", dotDelay(r, c) + "ms");
            dots.append(dot);
          });
          const c = el("span", "fd-c", m.C);
          counts.push({ node: c, to: m.C, wait: dotDelay(r, 0) });
          row.append(el("span", "fd-name", m.display), dots, c);
          rows.append(row);
        });
        fig.hidden = false;
        if (still) return;
        fig.classList.add("anim");
        const seen = new IntersectionObserver((entries) => {
          if (!entries.some((e) => e.isIntersecting)) return;
          seen.disconnect();
          draw(counts);
        }, { threshold: 0.35 });
        seen.observe(fig);
      })
      .catch(() => { fig.hidden = true; });
  }

  // ---------------------------------------------------------------------
  // The trailer: a small box over the page on the first visit of a browser
  // session. It starts muted (browsers refuse sound without a click); the
  // "Sound on" chip restarts it with sound. Closing it (the x, Esc, a click
  // outside the box) stops the video and shows the site; it does not open
  // by itself again until the tab's session ends. The guard beside the
  // buttons (#trailer-again) opens it again, from the start and with sound:
  // that click is the permission a browser wants.
  // ---------------------------------------------------------------------
  const pop = document.getElementById("trailer-pop");
  const video = document.getElementById("trailer-video");
  if (pop && video) {
    const sound = document.getElementById("trailer-sound");
    const x = document.getElementById("trailer-x");
    const again = document.getElementById("trailer-again");
    const open = (asked) => {
      video.muted = !asked;
      sound.hidden = asked;
      video.currentTime = 0;
      pop.hidden = false;
      document.documentElement.classList.add("trailer-open");
      if (asked || !window.matchMedia("(prefers-reduced-motion: reduce)").matches) video.play().catch(() => {});
      if (asked) x.focus();
    };
    const close = () => {
      video.pause();
      pop.hidden = true;
      document.documentElement.classList.remove("trailer-open");
      try { sessionStorage.setItem("trailer-seen", "1"); } catch (_) { /* fine without */ }
      if (again && pop.contains(document.activeElement)) again.focus();
    };
    x.addEventListener("click", close);
    pop.addEventListener("click", (e) => { if (e.target === pop) close(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !pop.hidden) close(); });
    video.addEventListener("ended", close);
    video.addEventListener("volumechange", () => { sound.hidden = !video.muted; });
    sound.addEventListener("click", () => { video.muted = false; video.currentTime = 0; video.play().catch(() => {}); });
    if (again) again.addEventListener("click", () => open(true));
    let seen = false;
    try { seen = sessionStorage.getItem("trailer-seen") === "1"; } catch (_) { /* storage blocked: show it */ }
    if (!seen) open(false);
  }
})();
