/* highlights.js — the landing's strip of one-liners from finished arena games (highlights.json, checked by
 * test_highlights.py), scrolling right to left; hover pauses it. Quotes stay in the language the model used. Missing data
 * hides the strip. The full scenes are on the results page (web/pages/results). */
(function () {
  "use strict";
  const STRIP_PX_PER_S = 60;
  const SHAPES = ["○", "△", "□"];

  const root = document.getElementById("highlights");
  if (!root) return;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const family = (model) => (model.split(/[-:]/)[0] || "model").replace(/[^a-z0-9]/gi, "");

  function stripItems(ticker) {
    const frag = document.createDocumentFragment();
    ticker.forEach((q, i) => {
      const item = el("span", "hl-strip-item");
      item.append(el("span", `hl-strip-who fam-${family(q.model)}`, q.model), el("span", "hl-strip-say", `“${q.text}”`));
      frag.append(item, el("span", "hl-strip-sep", SHAPES[i % SHAPES.length]));
    });
    return frag;
  }

  function buildStrip(ticker) {
    const track = root.querySelector(".hl-strip-track");
    // two copies side by side: the animation moves the track by exactly one copy, so the loop has no seam
    const a = el("span", "hl-strip-copy"), b = el("span", "hl-strip-copy");
    a.append(stripItems(ticker));
    b.append(stripItems(ticker));
    b.setAttribute("aria-hidden", "true");
    track.append(a, b);
    // the landing section is display:none until Alpine starts (x-cloak), so measure whenever the width is known
    const pace = () => {
      if (a.offsetWidth) track.style.setProperty("--hl-dur", `${a.offsetWidth / STRIP_PX_PER_S}s`);
    };
    if ("ResizeObserver" in window) new ResizeObserver(pace).observe(a);
    else window.addEventListener("load", pace);
  }

  fetch("highlights.json", { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((data) => {
      if (!data.ticker || !data.ticker.length) return;
      buildStrip(data.ticker);
      root.hidden = false;
    })
    .catch(() => { root.hidden = true; });
})();
