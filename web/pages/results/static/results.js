/* results.js — the results page's box of moments from finished arena games (scenes.json, checked by test_results.py):
 * one scene at a time, turning every ROTATE_MS; hover or focus pauses it. Captions carry both languages as
 * .lang-ko/.lang-en spans (site-lang.js hides one); quotes stay in the language the model used. Missing data hides the box. */
(function () {
  "use strict";
  const ROTATE_MS = 9000;

  const root = document.getElementById("scenes");
  if (!root) return;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const bi = (tag, cls, ko, en) => {
    const n = el(tag, cls);
    n.append(el("span", "lang-ko", ko), el("span", "lang-en", en || ko));
    return n;
  };
  const fmt = (n) => Number(n).toLocaleString("en-US");
  const family = (model) => (model.split(/[-:]/)[0] || "model").replace(/[^a-z0-9]/gi, "");

  function lineNode(line) {
    if (line.note) return bi("li", "rs-note", line.note, line.note_en);
    const li = el("li", "rs-line");
    const who = el("span", `rs-who fam-${family(line.model)}`);
    who.append(el("b", null, line.model), el("span", "rs-seat", line.seat));
    li.append(who);
    if (line.give) li.append(el("span", "rs-move rs-give", `GIVE ${fmt(line.give)}`));
    if (line.ask) li.append(el("span", "rs-move rs-ask", `ASK ${fmt(line.ask)}`));
    li.append(el("q", "rs-say", line.text));
    return li;
  }

  function build(scenes) {
    const stage = root.querySelector(".rs-stage");
    const dots = root.querySelector(".rs-dots");
    const cards = scenes.map((s, i) => {
      const card = el("article", "rs-card");
      card.hidden = i !== 0;
      const head = el("header", "rs-head");
      head.append(bi("h3", "rs-title", s.title, s.title_en), bi("span", "rs-where", s.where, s.where_en));
      const ul = el("ul", "rs-lines");
      s.lines.forEach((l) => ul.append(lineNode(l)));
      card.append(head, ul);
      if (s.after) card.append(bi("p", "rs-after", s.after, s.after_en));
      stage.append(card);
      const dot = el("button", "rs-dot");
      dot.type = "button";
      dot.setAttribute("aria-label", `${i + 1}: ${s.title_en || s.title}`);
      dot.addEventListener("click", () => { show(i); restart(); });
      dots.append(dot);
      return card;
    });

    let at = 0, timer = null, paused = false;
    function show(i) {
      at = (i + cards.length) % cards.length;
      cards.forEach((c, k) => { c.hidden = k !== at; });
      [...dots.children].forEach((d, k) => d.setAttribute("aria-current", k === at ? "true" : "false"));
    }
    function restart() {
      clearInterval(timer);
      timer = setInterval(() => { if (!paused && !document.hidden) show(at + 1); }, ROTATE_MS);
    }
    root.querySelector(".rs-prev").addEventListener("click", () => { show(at - 1); restart(); });
    root.querySelector(".rs-next").addEventListener("click", () => { show(at + 1); restart(); });
    root.addEventListener("mouseenter", () => { paused = true; });
    root.addEventListener("mouseleave", () => { paused = false; });
    root.addEventListener("focusin", () => { paused = true; });
    root.addEventListener("focusout", () => { paused = false; });
    show(0);
    restart();
  }

  fetch("scenes.json", { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((data) => {
      if (!data.scenes || !data.scenes.length) return;
      build(data.scenes);
      root.hidden = false;
    })
    .catch(() => { root.hidden = true; });
})();
