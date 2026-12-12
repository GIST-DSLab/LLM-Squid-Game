// The admins' page (admin.html): reads GET /api/admin/visits, /api/usage and /api/workers (web/pages/admin) when the page
// opens and every 60 s while its tab is in view, and draws them - number tiles, then one chart per card as inline SVG
// (colours are the roles of admin.css), each with a readout under the pointer or the arrow keys and a table of the same
// numbers behind its "table" button. Everything is drawn again when the language or the width changes. The login token
// comes from web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const ko = () => document.documentElement.getAttribute("data-site-lang") !== "en";
  const tx = (k, e) => (ko() ? k : e);
  const SVG = "http://www.w3.org/2000/svg";
  const DAYS = 30, EVERY_MS = 60000, SPARK = 14;
  const state = { visits: null, usage: null, workers: null, at: 0, stale: false };

  // ---- words and numbers -------------------------------------------------------------------------------------------
  const n = (x) => Math.round(Number(x || 0)).toLocaleString("en-US");
  // 1,284 / 12.9K / 4.2M: in full under 10,000
  function compact(x) {
    x = Number(x || 0);
    if (x < 1e4) return n(x);
    const unit = x >= 1e9 ? [1e9, "B"] : x >= 1e6 ? [1e6, "M"] : [1e3, "K"], v = x / unit[0];
    return (v >= 100 ? Math.round(v) : Math.round(v * 10) / 10) + unit[1];
  }
  const utc = (day) => Date.UTC(+day.slice(0, 4), +day.slice(5, 7) - 1, +day.slice(8, 10));
  const dayAdd = (day, k) => new Date(utc(day) + k * 864e5).toISOString().slice(0, 10);
  const md = (day) => +day.slice(5, 7) + "/" + +day.slice(8, 10);
  const longDay = (day) => new Date(utc(day)).toLocaleDateString(ko() ? "ko-KR" : "en-US", { timeZone: "UTC", month: "short", day: "numeric", weekday: "short" });
  const when = (t) => (t ? new Date(t * 1000).toLocaleString(ko() ? "ko-KR" : "en-US", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "-");
  const span = (mins) => (mins == null ? "-" : mins >= 1440 ? tx(Math.round(mins / 1440) + "일", Math.round(mins / 1440) + " d")
    : tx(Math.round(mins / 60) + "시간", Math.round(mins / 60) + " h"));
  function ago(s) {
    if (s == null) return "-";
    if (s < 60) return tx(Math.round(s) + "초 전", Math.round(s) + " s ago");
    if (s < 3600) return tx(Math.round(s / 60) + "분 전", Math.round(s / 60) + " min ago");
    return tx(Math.round(s / 3600) + "시간 전", Math.round(s / 3600) + " h ago");
  }
  const pageName = (page) => (page === "index.html" ? "/" : page === "other" ? tx("그 밖", "other") : "/" + page);

  // the logins the model calls run on: each keeps its colour (admin.css k1..k3); any other login is k0
  const LOGINS = {
    codex_cli: ["k1", "Codex · ChatGPT 구독", "Codex · ChatGPT subscription"],
    claude_cli: ["k2", "Claude Code · Claude 구독", "Claude Code · Claude subscription"],
    ollama: ["k3", "Ollama Cloud · API 키", "Ollama Cloud · API key"],
  };
  const SLOTS = ["k1", "k2", "k3", "k0"];
  const slot = (kind) => (LOGINS[kind] ? LOGINS[kind][0] : "k0");
  const loginName = (kind) => (LOGINS[kind] ? tx(LOGINS[kind][1], LOGINS[kind][2]) : kind + tx(" · API 키", " · API key"));
  function slotName(s) {
    for (const kind in LOGINS) if (LOGINS[kind][0] === s) return loginName(kind);
    return tx("그 밖의 로그인", "Other logins");
  }

  // ---- elements ----------------------------------------------------------------------------------------------------
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function sv(tag, attrs, text) {
    const e = document.createElementNS(SVG, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  }
  function empty(box, text) {
    box.textContent = "";
    box.appendChild(el("p", "adm-empty", text));
  }
  // heads: [text, "num" for a number column]; rows: cells as text or [text, class]
  function table(id, heads, rows) {
    const t = el("table"), hr = el("tr"), body = el("tbody");
    heads.forEach(function (h) { hr.appendChild(el("th", h[1] || "", h[0])); });
    rows.forEach(function (r) {
      const tr = el("tr");
      r.forEach(function (c, i) {
        const cell = Array.isArray(c) ? c : [c, heads[i][1] || ""];
        tr.appendChild(el("td", cell[1], cell[0]));
      });
      body.appendChild(tr);
    });
    t.appendChild(el("thead")).appendChild(hr);
    t.appendChild(body);
    $(id).textContent = "";
    $(id).appendChild(t);
  }
  function legend(id, slots) {
    const box = $(id);
    box.textContent = "";
    slots.forEach(function (s) {
      const item = el("span");
      item.appendChild(el("i", "key " + s));
      item.appendChild(el("span", "", slotName(s)));
      box.appendChild(item);
    });
  }
  function meter(share, cls, label) {
    const pct = Math.max(0, Math.min(100, share * 100));
    const m = el("span", "adm-meter " + cls + (pct ? "" : " zero")), fill = el("i");
    fill.style.width = pct + "%";
    m.appendChild(fill);
    m.setAttribute("role", "meter");
    m.setAttribute("aria-valuemin", "0");
    m.setAttribute("aria-valuemax", "100");
    m.setAttribute("aria-valuenow", String(Math.round(pct)));
    m.setAttribute("aria-label", label);
    return m;
  }
  const level = (share) => (share >= 0.9 ? "st-bad" : share >= 0.7 ? "st-warn" : "st-ok");

  // ---- the readout under the pointer -------------------------------------------------------------------------------
  const tip = $("adm-tip");
  // rows: {key: the mark's class or "", value, label}; (x, y) in the window
  function showTip(x, y, title, rows, note) {
    tip.textContent = "";
    tip.appendChild(el("p", "tip-title", title));
    rows.forEach(function (r) {
      const row = el("div", "tip-row");
      row.appendChild(el("i", "key " + (r.key || "none")));
      row.appendChild(el("b", "", r.value));
      row.appendChild(el("span", "", r.label));
      tip.appendChild(row);
    });
    if (note) tip.appendChild(el("p", "tip-note", note));
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let left = x + 14, top = y - h - 10;
    if (left + w > window.innerWidth / zoom() - 8) left = x - w - 14;
    if (top < 8) top = y + 16;
    tip.style.left = Math.max(8, left) + "px";
    tip.style.top = top + "px";
  }
  function hideTip() { tip.hidden = true; }
  // the page's zoom (styles.css): pointer and box positions are on the screen, the plots and the tip are in the page
  function zoom() { return parseFloat(getComputedStyle(document.documentElement).zoom) || 1; }
  function inPage(ev, r) {
    const z = zoom();
    return [{ clientX: ev.clientX / z, clientY: ev.clientY / z }, { left: r.left / z, top: r.top / z, width: r.width / z, height: r.height / z }];
  }

  // A plot whose marks sit at 0..count-1: the pointer picks the nearest (indexAt), the arrow keys step through them.
  // show(i) marks it and returns where its readout goes, in the plot's own coordinates, with the readout's content.
  function reader(svg, count, indexAt, show, clear) {
    let cur = -1;
    function at(i) {
      cur = Math.max(0, Math.min(count - 1, i));
      const r = show(cur), box = inPage({ clientX: 0, clientY: 0 }, svg.getBoundingClientRect())[1];
      showTip(box.left + r.x, box.top + r.y, r.title, r.rows, r.note);
    }
    function off() { cur = -1; clear(); hideTip(); }
    svg.setAttribute("tabindex", "0");
    svg.style.touchAction = "pan-y";
    svg.addEventListener("pointermove", function (ev) { at(indexAt.apply(null, inPage(ev, svg.getBoundingClientRect()))); });
    svg.addEventListener("pointerdown", function (ev) { at(indexAt.apply(null, inPage(ev, svg.getBoundingClientRect()))); });
    svg.addEventListener("pointerleave", off);
    svg.addEventListener("blur", off);
    svg.addEventListener("focus", function () { if (cur < 0) at(count - 1); });
    svg.addEventListener("keydown", function (ev) {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key];
      if (!step) return;
      ev.preventDefault();
      at(cur + step);
    });
  }

  // ---- plot frames -------------------------------------------------------------------------------------------------
  // clean steps from 0, at most four above it
  function ticks(max) {
    max = Math.max(max, 1);
    const raw = max / 4, pow = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = Math.max(1, [1, 2, 5, 10].map(function (m) { return m * pow; }).find(function (s) { return s >= raw; }));
    const out = [];
    for (let v = 0; v < max + step; v += step) out.push(v);
    return out;
  }
  // one style per axis: in full under 10,000, else all in the top's unit
  function axisText(top) {
    if (top < 1e4) return n;
    const unit = top >= 1e9 ? [1e9, "B"] : top >= 1e6 ? [1e6, "M"] : [1e3, "K"];
    return function (v) { return v ? Math.round((v / unit[0]) * 10) / 10 + unit[1] : "0"; };
  }
  // an svg as wide as its box with a y axis from 0: gridlines, tick labels, the baseline
  function frame(box, height, m, max, label) {
    const W = Math.max(240, box.clientWidth), tk = ticks(max), top = tk[tk.length - 1], text = axisText(top);
    const pw = W - m.l - m.r, ph = height - m.t - m.b;
    const y = function (v) { return m.t + ph - (v / top) * ph; };
    const svg = sv("svg", { viewBox: "0 0 " + W + " " + height, height: height, role: "img", "aria-label": label });
    tk.forEach(function (v) {
      svg.appendChild(sv("line", { class: v ? "grid" : "axis", x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }));
      svg.appendChild(sv("text", { x: m.l - 8, y: y(v) + 3.5, "text-anchor": "end" }, text(v)));
    });
    box.textContent = "";
    box.appendChild(svg);
    return { svg: svg, W: W, pw: pw, ph: ph, y: y, m: m, base: y(0), height: height };
  }
  // month/day under the x axis: as many as fit, today always
  function dayLabels(f, days, x) {
    const every = Math.max(1, Math.ceil(days.length / Math.max(2, Math.floor(f.pw / 52))));
    for (let i = days.length - 1; i >= 0; i -= every) {
      f.svg.appendChild(sv("text", { x: x(i), y: f.base + 17, "text-anchor": "middle" }, md(days[i].day)));
    }
  }
  const roundTop = (x, y, w, h, r) => "M" + x + " " + (y + h) + "V" + (y + r) + "Q" + x + " " + y + " " + (x + r) + " " + y + "H" + (x + w - r) +
    "Q" + (x + w) + " " + y + " " + (x + w) + " " + (y + r) + "V" + (y + h) + "Z";
  const roundRight = (x, y, w, h, r) => "M" + x + " " + y + "H" + (x + w - r) + "Q" + (x + w) + " " + y + " " + (x + w) + " " + (y + r) + "V" + (y + h - r) +
    "Q" + (x + w) + " " + (y + h) + " " + (x + w - r) + " " + (y + h) + "H" + x + "Z";
  // Ranked rows: a name, then one bar per measure from a shared baseline, square there and round at its value, with the
  // number at its tip. The name sits beside the bars, or above them in a narrow box. rows: {name, bars: [[class, value,
  // text]], tip: {rows, note}}; the pointer or the arrow keys pick a row.
  function ranked(box, rows, max, label) {
    const W = Math.max(220, box.clientWidth), beside = W >= 380, BAR = 9, GAP = 2, nb = rows[0].bars.length, barsH = nb * BAR + (nb - 1) * GAP;
    const x0 = beside ? Math.min(150, Math.round(W * 0.34)) : 0, room = W - x0 - 52;
    const ROW = beside ? Math.max(28, barsH + 12) : barsH + 32, top = beside ? (ROW - barsH) / 2 : 22;
    const chars = Math.floor((beside ? x0 - 10 : W) / 7.3);
    const svg = sv("svg", { viewBox: "0 0 " + W + " " + rows.length * ROW, height: rows.length * ROW, role: "img", "aria-label": label });
    const bands = rows.map(function (r, i) {
      const y = i * ROW;
      const band = svg.appendChild(sv("rect", { class: "band", x: -8, y: y + 1, width: W + 16, height: ROW - 2, rx: 6, visibility: "hidden" }));
      svg.appendChild(sv("text", { class: "name", x: 0, y: beside ? y + ROW / 2 + 4 : y + 15 }, r.name.length > chars ? r.name.slice(0, chars - 1) + "…" : r.name));
      r.bars.forEach(function (bar, k) {
        const by = y + top + k * (BAR + GAP), w = Math.max(2, (bar[1] / max) * room);
        svg.appendChild(sv("path", { class: "bar " + bar[0], d: roundRight(x0, by, w, BAR, Math.min(4, BAR / 2, w)) }));
        svg.appendChild(sv("text", { class: "val", x: x0 + w + 7, y: by + BAR - 1 }, bar[2]));
      });
      return band;
    });
    svg.appendChild(sv("rect", { class: "hit", x: -8, y: 0, width: W + 16, height: rows.length * ROW }));
    box.textContent = "";
    box.appendChild(svg);
    reader(svg, rows.length, function (ev, r) { return Math.floor((ev.clientY - r.top) / ROW); }, function (i) {
      bands.forEach(function (band, k) { band.setAttribute("visibility", k === i ? "visible" : "hidden"); });
      return { x: Math.min(W - 40, x0 + (rows[i].bars[0][1] / max) * room), y: i * ROW + 4, title: rows[i].name, rows: rows[i].tip.rows, note: rows[i].tip.note };
    }, function () { bands.forEach(function (band) { band.setAttribute("visibility", "hidden"); }); });
  }

  // ---- visits ------------------------------------------------------------------------------------------------------
  function paintDaily(v) {
    const box = $("plot-daily"), days = v.days, N = days.length;
    table("tbl-daily", [[tx("날짜", "Day")], [tx("방문자", "Visitors"), "num"], [tx("페이지뷰", "Page views"), "num"], [tx("새 브라우저", "New browsers"), "num"]],
      days.slice().reverse().map(function (d) { return [[d.day, "mono"], n(d.visitors), n(d.views), n(d.new)]; }));
    if (!days.some(function (d) { return d.views || d.visitors; })) {
      return empty(box, tx("아직 기록된 방문이 없습니다. 이 화면을 넣은 뒤의 방문부터 셉니다.", "No visit recorded yet. Counting starts with the visits after this page was added."));
    }
    const f = frame(box, 280, { l: 42, r: 16, t: 12, b: 28 }, Math.max.apply(null, days.map(function (d) { return d.views; })),
      tx("날짜별 페이지뷰와 방문자", "Page views and visitors by day"));
    const x = function (i) { return f.m.l + (N > 1 ? (i * f.pw) / (N - 1) : f.pw / 2); };
    dayLabels(f, days, x);
    const cross = f.svg.appendChild(sv("line", { class: "cross", y1: f.m.t, y2: f.base, visibility: "hidden" }));
    const series = [["views", "s-views"], ["visitors", "s-visitors"]], marks = [];
    series.forEach(function (s) {
      const d = days.map(function (p, i) { return (i ? "L" : "M") + x(i).toFixed(1) + " " + f.y(p[s[0]]).toFixed(1); }).join("");
      f.svg.appendChild(sv("path", { class: "line " + s[1], d: d }));
    });
    series.forEach(function (s) {  // today's point, and the one under the pointer
      f.svg.appendChild(sv("circle", { class: "dot " + s[1], cx: x(N - 1), cy: f.y(days[N - 1][s[0]]), r: 4 }));
      marks.push(f.svg.appendChild(sv("circle", { class: "dot " + s[1], r: 4.5, visibility: "hidden" })));
    });
    f.svg.appendChild(sv("rect", { class: "hit", x: f.m.l - 10, y: 0, width: f.pw + 20, height: f.height }));
    reader(f.svg, N, function (ev, r) { return Math.round(((ev.clientX - r.left - f.m.l) / f.pw) * (N - 1)); }, function (i) {
      const d = days[i];
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      series.forEach(function (s, k) {
        marks[k].setAttribute("cx", x(i)); marks[k].setAttribute("cy", f.y(d[s[0]])); marks[k].setAttribute("visibility", "visible");
      });
      return { x: x(i), y: f.y(d.views), title: longDay(d.day) + (i === N - 1 ? tx(" · 오늘", " · today") : ""), rows: [
        { key: "line s-views", value: n(d.views), label: tx("페이지뷰", "page views") },
        { key: "line s-visitors", value: n(d.visitors), label: tx("방문자", "visitors") },
        { value: n(d.new), label: tx("새 브라우저", "new browsers") }] };
    }, function () {
      cross.setAttribute("visibility", "hidden");
      marks.forEach(function (c) { c.setAttribute("visibility", "hidden"); });
    });
  }

  function paintPages(v) {
    const box = $("plot-pages"), rows = v.pages.filter(function (p) { return p.views > 0; });
    table("tbl-pages", [[tx("페이지", "Page")], [tx("페이지뷰 (30일)", "Page views (30 d)"), "num"], [tx("방문자 (30일)", "Visitors (30 d)"), "num"],
      [tx("오늘 페이지뷰", "Page views today"), "num"], [tx("오늘 방문자", "Visitors today"), "num"]],
      v.pages.map(function (p) { return [[pageName(p.page), "mono"], n(p.views), n(p.visitors), n(p.views_today), n(p.visitors_today)]; }));
    if (!rows.length) return empty(box, tx("아직 기록된 방문이 없습니다.", "No visit recorded yet."));
    ranked(box, rows.map(function (p) {
      return { name: pageName(p.page), bars: [["s-views", p.views, n(p.views)], ["s-visitors", p.visitors, n(p.visitors)]], tip: { rows: [
        { key: "s-views", value: n(p.views), label: tx("페이지뷰 · 30일", "page views · 30 d") },
        { key: "s-visitors", value: n(p.visitors), label: tx("방문자 · 30일", "visitors · 30 d") },
        { value: n(p.views_today), label: tx("오늘 페이지뷰", "page views today") },
        { value: n(p.visitors_today), label: tx("오늘 방문자", "visitors today") }] } };
    }), rows[0].views, tx("페이지별 페이지뷰와 방문자", "Page views and visitors by page"));
  }

  // ---- model use ---------------------------------------------------------------------------------------------------
  // every day of the window, oldest first: the day's tokens (in + out), calls, in and out per login colour
  function tokenDays(u) {
    const by = {}, out = [];
    u.days.forEach(function (d) { by[d.day] = d.rows; });
    for (let i = DAYS - 1; i >= 0; i--) {
      const day = dayAdd(u.today, -i), d = { day: day, slots: {}, total: 0, calls: 0, in: 0, out: 0 };
      SLOTS.forEach(function (s) { d.slots[s] = { tokens: 0, calls: 0 }; });
      (by[day] || []).forEach(function (r) {
        const s = d.slots[slot(r.kind)];
        s.tokens += r.in_tokens + r.out_tokens; s.calls += r.calls;
        d.total += r.in_tokens + r.out_tokens; d.calls += r.calls; d.in += r.in_tokens; d.out += r.out_tokens;
      });
      out.push(d);
    }
    return out;
  }

  function paintTokens(u, days) {
    const box = $("plot-tokens"), N = days.length;
    const where = (r) => (r.source === "room" ? tx("방", "room") : tx("평가", "evaluation"));
    const tableRows = [];
    u.days.forEach(function (d) {  // per day and login: calls, tokens, the models behind them, the plan's limit that day
      const kinds = [];
      d.rows.concat(d.limits).forEach(function (x) { if (kinds.indexOf(x.kind) < 0) kinds.push(x.kind); });
      kinds.forEach(function (kind) {
        const rows = d.rows.filter(function (r) { return r.kind === kind; });
        const sum = function (k) { return rows.reduce(function (a, r) { return a + r[k]; }, 0); };
        tableRows.push([[d.day, "mono"], loginName(kind), n(sum("calls")), n(sum("in_tokens")), n(sum("out_tokens")),
          [rows.map(function (r) { return r.model + " · " + where(r) + " (" + n(r.calls) + " · " + n(r.out_tokens) + ")"; }).join(", ") || "-", "small"],
          [d.limits.filter(function (l) { return l.kind === kind; }).map(function (l) {
            return span(l.window_mins) + tx(" 창 ", " window ") + l.first + "% → " + l.last + "% (+" + l.rise + "%p)";
          }).join(", ") || "-", "small"]]);
      });
    });
    table("tbl-tokens", [[tx("날짜", "Day")], [tx("로그인", "Login")], [tx("호출", "Calls"), "num"], [tx("입력 토큰", "Tokens in"), "num"],
      [tx("출력 토큰", "Tokens out"), "num"], [tx("모델 · 쓴 곳 (호출 · 출력 토큰)", "Model · where (calls · tokens out)")],
      [tx("그날 plan 한도 (오른 양)", "Plan limit that day (rise)")]], tableRows);
    const used = SLOTS.filter(function (s) { return days.some(function (d) { return d.slots[s].tokens > 0; }); });
    legend("lg-tokens", used);
    if (!used.length) {
      return empty(box, tx("최근 30일에 센 호출이 없습니다.", "No call counted in the last 30 days."));
    }
    const f = frame(box, 280, { l: 46, r: 8, t: 12, b: 28 }, Math.max.apply(null, days.map(function (d) { return d.total; })),
      tx("날짜별 토큰, 로그인별로 쌓음", "Tokens by day, stacked by login"));
    const slotW = f.pw / N, bw = Math.max(2, Math.min(24, slotW - 2)), x = function (i) { return f.m.l + i * slotW + slotW / 2; };
    dayLabels(f, days, x);
    const bands = days.map(function (d, i) {
      const band = f.svg.appendChild(sv("rect", { class: "band", x: x(i) - slotW / 2, y: f.m.t, width: slotW, height: f.ph, visibility: "hidden" }));
      const present = SLOTS.filter(function (s) { return d.slots[s].tokens > 0; });
      let acc = 0;
      present.forEach(function (s, k) {
        const y1 = f.y(acc), y0 = f.y(acc += d.slots[s].tokens), top = k === present.length - 1;
        const h = y1 - y0 - (top ? 0 : 2);  // 2 px of the surface between two segments
        if (h < 0.5) return;
        f.svg.appendChild(top ? sv("path", { class: "bar " + s, d: roundTop(x(i) - bw / 2, y0, bw, h, Math.min(4, bw / 2, h)) })
          : sv("rect", { class: "bar " + s, x: x(i) - bw / 2, y: y0 + 2, width: bw, height: h }));
      });
      return band;
    });
    f.svg.appendChild(sv("rect", { class: "hit", x: f.m.l, y: 0, width: f.pw, height: f.height }));
    reader(f.svg, N, function (ev, r) { return Math.floor((ev.clientX - r.left - f.m.l) / slotW); }, function (i) {
      const d = days[i];
      bands.forEach(function (b, k) { b.setAttribute("visibility", k === i ? "visible" : "hidden"); });
      const rows = [{ value: n(d.total), label: tx("토큰 (입력 + 출력)", "tokens (in + out)") }];
      SLOTS.forEach(function (s) {
        if (d.slots[s].tokens > 0) rows.push({ key: s, value: n(d.slots[s].tokens), label: slotName(s) + " · " + tx(n(d.slots[s].calls) + "회 호출", n(d.slots[s].calls) + " calls") });
      });
      return { x: x(i), y: f.y(d.total), title: longDay(d.day) + (i === N - 1 ? tx(" · 오늘", " · today") : ""), rows: rows,
        note: d.total ? tx("입력 ", "in ") + n(d.in) + " · " + tx("출력 ", "out ") + n(d.out) : "" };
    }, function () { bands.forEach(function (b) { b.setAttribute("visibility", "hidden"); }); });
  }

  // the window's calls by model, most tokens first
  function modelRows(u) {
    const by = {};
    u.days.forEach(function (d) {
      d.rows.forEach(function (r) {
        const key = r.kind + "\n" + r.model;
        const m = by[key] || (by[key] = { kind: r.kind, model: r.model, calls: 0, in: 0, out: 0, room: 0, evaluation: 0 });
        m.calls += r.calls; m.in += r.in_tokens; m.out += r.out_tokens;
        m[r.source === "room" ? "room" : "evaluation"] += r.in_tokens + r.out_tokens;
      });
    });
    return Object.keys(by).map(function (k) { return by[k]; }).sort(function (a, b) { return b.in + b.out - (a.in + a.out); });
  }

  function paintModels(u) {
    const box = $("plot-models"), all = modelRows(u), TOP = 6;
    table("tbl-models", [[tx("모델", "Model")], [tx("로그인", "Login")], [tx("호출", "Calls"), "num"], [tx("입력 토큰", "Tokens in"), "num"],
      [tx("출력 토큰", "Tokens out"), "num"], [tx("방에서", "In rooms"), "num"], [tx("평가에서", "In evaluations"), "num"]],
      all.map(function (m) { return [[m.model, "mono"], loginName(m.kind), n(m.calls), n(m.in), n(m.out), n(m.room), n(m.evaluation)]; }));
    legend("lg-models", SLOTS.filter(function (s) { return all.slice(0, TOP).some(function (m) { return slot(m.kind) === s; }); }));
    if (!all.length) return empty(box, tx("최근 30일에 센 호출이 없습니다.", "No call counted in the last 30 days."));
    const rows = all.slice(0, TOP).map(function (m) { return Object.assign({ cls: slot(m.kind), name: m.model, login: loginName(m.kind) }, m); });
    if (all.length > TOP) {  // the tail as one bar
      const rest = { cls: "k0", name: tx("그 밖 " + (all.length - TOP) + "개 모델", (all.length - TOP) + " other models"), login: "", calls: 0, in: 0, out: 0, room: 0, evaluation: 0 };
      all.slice(TOP).forEach(function (m) { ["calls", "in", "out", "room", "evaluation"].forEach(function (k) { rest[k] += m[k]; }); });
      rows.push(rest);
    }
    ranked(box, rows.map(function (m) {
      return { name: m.name, bars: [[m.cls, m.in + m.out, compact(m.in + m.out)]], tip: { note: m.login, rows: [
        { key: m.cls, value: n(m.in + m.out), label: tx("토큰 (입력 + 출력)", "tokens (in + out)") },
        { value: n(m.calls), label: tx("호출", "calls") },
        { value: n(m.in), label: tx("입력", "in") }, { value: n(m.out), label: tx("출력 (생각 포함)", "out (with thinking)") },
        { value: n(m.room), label: tx("방에서", "in rooms") }, { value: n(m.evaluation), label: tx("평가에서", "in evaluations") }] } };
    }), Math.max.apply(null, rows.map(function (m) { return m.in + m.out; })) || 1, tx("모델별 토큰", "Tokens by model"));
  }

  // how much of the plan the counted tokens come to, roughly: the window's tokens against the rise of the plan's
  // longest limit over the same days
  function estimate(u, kind) {
    let tokens = 0, rise = 0, mins = 0;
    u.days.forEach(function (day) { day.limits.forEach(function (l) { if (l.kind === kind && l.window_mins > mins) mins = l.window_mins; }); });
    u.days.forEach(function (day) {
      day.rows.forEach(function (r) { if (r.kind === kind) tokens += r.in_tokens + r.out_tokens; });
      day.limits.forEach(function (l) { if (l.kind === kind && l.window_mins === mins) rise += l.rise; });
    });
    if (!tokens || !rise) return "";
    return tx("최근 30일에 이 서버가 쓴 " + compact(tokens) + " 토큰 동안 " + span(mins) + " 한도가 " + rise + "%p 올랐습니다. 다른 곳에서 이 로그인을 쓰지 않았다면 1%p는 약 " + compact(tokens / rise) + " 토큰입니다.",
      "Over the last 30 days this server used " + compact(tokens) + " tokens while the " + span(mins) + " limit rose by " + rise + " points. If nothing else used this login, 1 point is about " + compact(tokens / rise) + " tokens.");
  }

  function paintPlans(u) {
    const box = $("plot-plans");
    if (!u.plans.length) return empty(box, tx("이 서버에는 한도를 읽을 수 있는 로그인이 없습니다.", "This server has no login whose limit can be read."));
    const WORDS = { "st-ok": ["여유 있음", "plenty left"], "st-warn": ["많이 씀", "running high"], "st-bad": ["한도에 가까움", "near the limit"] };
    box.textContent = "";
    u.plans.forEach(function (p) {
      const wrap = box.appendChild(el("div", "adm-plan")), head = wrap.appendChild(el("p", "adm-plan-head"));
      head.appendChild(el("i", "key " + slot(p.kind)));
      head.appendChild(el("b", "", loginName(p.kind)));
      if (p.plan) head.appendChild(el("span", "mono", "plan " + p.plan));
      if (p.error) { wrap.appendChild(el("p", "adm-err", tx("읽지 못함: ", "Could not read: ") + p.error)); return; }
      if (!(p.windows || []).length) {
        wrap.appendChild(el("p", "adm-note", p.at ? tx("이 plan은 한도를 알려 주지 않았습니다.", "This plan reported no limit.") : tx("아직 읽은 값이 없습니다.", "No reading yet.")));
        return;
      }
      const windows = wrap.appendChild(el("div", "adm-limits"));
      p.windows.forEach(function (w) {
        const pct = Math.max(0, Math.min(100, Number(w.used_percent) || 0)), st = level(pct / 100);
        const row = windows.appendChild(el("div", "adm-limit " + st)), top = row.appendChild(el("div", "adm-limit-top"));
        top.appendChild(el("span", "", span(w.window_mins) + tx(" 창", " window")));
        top.appendChild(el("span", "adm-state " + st, tx(WORDS[st][0], WORDS[st][1])));
        const big = row.appendChild(el("div", "adm-limit-pct", String(Math.round(pct))));
        big.appendChild(el("small", "", "%"));
        row.appendChild(meter(pct / 100, st, span(w.window_mins) + tx(" 창 사용률", " window used")));
        row.appendChild(el("div", "adm-limit-foot", tx("다시 0이 되는 때 ", "resets ") + when(w.resets_at)));
      });
      const est = estimate(u, p.kind);
      wrap.appendChild(el("p", "adm-note", tx("읽은 때 ", "Read ") + when(p.at) + (est ? " · " + est : "")));
    });
  }

  // ---- the server and its workers ----------------------------------------------------------------------------------
  function gauge(card, label, value, share, cls) {
    const g = card.appendChild(el("div", "adm-gauge")), top = g.appendChild(el("div", "adm-gauge-top"));
    top.appendChild(el("span", "", label));
    top.appendChild(el("b", "", value));
    g.appendChild(meter(share, cls, label));
  }
  // so many places, so many taken: squares up to 16, a meter beyond
  function slots(card, label, busy, total) {
    if (total > 16) return gauge(card, label, busy + " / " + total, total ? busy / total : 0, "");
    const g = card.appendChild(el("div", "adm-gauge")), top = g.appendChild(el("div", "adm-gauge-top"));
    top.appendChild(el("span", "", label));
    top.appendChild(el("b", "", busy + " / " + total));
    const row = g.appendChild(el("div", "adm-slots"));
    row.setAttribute("role", "img");
    row.setAttribute("aria-label", label + " " + busy + " / " + total);
    for (let i = 0; i < total; i++) row.appendChild(el("i", i < busy ? "on" : ""));
  }
  function facts(card, pairs) {
    const dl = card.appendChild(el("dl", "adm-facts"));
    pairs.forEach(function (p) {
      const d = dl.appendChild(el("div"));
      d.appendChild(el("dt", "", p[0]));
      d.appendChild(el("dd", "", p[1]));
    });
  }
  function machineHead(card, kind, name, st, word, meta) {
    card.appendChild(el("span", "adm-machine-kind", kind));
    const head = card.appendChild(el("div", "adm-machine-head"));
    head.appendChild(el("b", "", name)).title = name;
    head.appendChild(el("span", "adm-state " + st, word));
    card.appendChild(el("p", "adm-machine-meta", meta)).title = meta;
  }

  function paintMachines(d) {
    const box = $("plot-machines"), s = d.server;
    box.textContent = "";
    const card = box.appendChild(el("section", "adm-machine server"));
    machineHead(card, tx("서버", "Server"), s.host, "st-ok", tx("응답 중", "up"), (s.version ? s.version + " · " : "") + s.cpus + " CPU");
    if ((s.load || []).length && s.cpus) {
      gauge(card, tx("CPU 부하 (1분)", "CPU load (1 min)"), s.load[0].toFixed(2) + " / " + s.cpus, s.load[0] / s.cpus, level(s.load[0] / s.cpus));
    }
    if (s.total_mb) {
      const usedMb = s.total_mb - s.available_mb;
      gauge(card, tx("메모리", "Memory"), (usedMb / 1024).toFixed(1) + " / " + (s.total_mb / 1024).toFixed(1) + " GB", usedMb / s.total_mb, level(usedMb / s.total_mb));
    }
    slots(card, tx("진행 중인 평가 판 / 한도", "Evaluation games playing / limit"), s.evaluations, s.evaluation_limit);
    facts(card, [[tx("열린 방", "Rooms open"), n(s.rooms)], [tx("그중 모델 방", "With models"), n(s.model_rooms)],
      [tx("대기 중인 호출", "Calls waiting"), n(d.pending)], [tx("서버가 직접 한 호출", "Calls made here"), n(d.local_calls)],
      [tx("워커에서 되가져옴", "Taken back"), n(d.fallbacks)], [tx("워커가 더하는 판", "Games workers add"), n(d.extra_games)]]);

    d.workers.forEach(function (w) {
      const st = !w.online ? "st-bad" : w.busy ? "st-ok" : "st-idle";
      const word = !w.online ? tx("끊김", "gone") : w.busy ? tx("처리 중", "busy") : tx("대기", "idle");
      const c = box.appendChild(el("section", "adm-machine" + (w.online ? "" : " gone")));
      machineHead(c, tx("워커", "Worker"), w.name, st, word, (w.version || "-") + " · " + (w.host || "-") + " · " + ago(w.seen_s));
      slots(c, tx("처리 중 / 동시", "Busy / slots"), w.busy, w.slots || 0);
      facts(c, [[tx("처리한 호출", "Calls"), n(w.calls)], [tx("오류", "Errors"), n(w.errors)], [tx("끊겨 서버가 맡음", "Taken back"), n(w.lost)],
        [tx("더하는 판", "Games added"), n(w.games)]]);
      if ((w.kinds || []).length) {
        const chips = c.appendChild(el("div", "adm-chips"));
        w.kinds.forEach(function (k) { chips.appendChild(el("span", "", k)); });
      }
      if (w.last_error) {
        c.appendChild(el("p", "adm-err", w.last_error)).appendChild(el("small", "", tx("마지막 오류 · ", "last error · ") + ago(Date.now() / 1000 - w.last_error_at)));
      }
    });
    if (!d.enabled) {
      box.appendChild(el("p", "adm-empty", tx("이 서버에는 워커 토큰(WEB5_WORKER_TOKEN)이 없어 워커를 받지 않습니다.", "This server has no worker token (WEB5_WORKER_TOKEN): it takes no workers.")));
    } else if (!d.workers.length) {
      box.appendChild(el("p", "adm-empty", tx("아직 연결된 적 있는 워커가 없습니다.", "No worker has connected yet.")));
    }
  }

  // ---- number tiles ------------------------------------------------------------------------------------------------
  // series: the last days' values for the small line (its last point in the tile's colour)
  function tile(label, value, unit, sub, color, series) {
    const t = el("div", "adm-kpi");
    if (color) t.style.setProperty("--kpi-c", "var(" + color + ")");
    t.appendChild(el("p", "adm-kpi-label", label));
    const v = t.appendChild(el("p", "adm-kpi-value", value));
    if (unit) v.appendChild(el("small", "", unit));
    t.appendChild(el("p", "adm-kpi-sub", sub));
    if (series && series.some(Boolean)) {
      const W = 72, H = 24, max = Math.max.apply(null, series) || 1;
      const x = function (i) { return (i * W) / (series.length - 1); }, y = function (val) { return H - 2 - (val / max) * (H - 4); };
      const s = sv("svg", { class: "spark", width: W, height: H, viewBox: "0 0 " + W + " " + H, "aria-hidden": "true" });
      s.appendChild(sv("path", { d: series.map(function (val, i) { return (i ? "L" : "M") + x(i).toFixed(1) + " " + y(val).toFixed(1); }).join("") }));
      s.appendChild(sv("circle", { cx: W, cy: y(series[series.length - 1]), r: 3.5 }));
      t.appendChild(s);
    }
    return t;
  }

  function paintTiles(days) {
    const box = $("adm-kpis"), v = state.visits, w = state.workers;
    box.textContent = "";
    if (v) {
      const d = v.days, t = d[d.length - 1], y = d[d.length - 2] || { visitors: 0, views: 0 }, tail = d.slice(-SPARK);
      box.appendChild(tile(tx("오늘 방문자", "Visitors today"), n(t.visitors), "", tx("어제 ", "yesterday ") + n(y.visitors), "--s-visitors", tail.map(function (x) { return x.visitors; })));
      box.appendChild(tile(tx("오늘 페이지뷰", "Page views today"), n(t.views), "", tx("어제 ", "yesterday ") + n(y.views), "--s-views", tail.map(function (x) { return x.views; })));
      box.appendChild(tile(tx("누적 브라우저", "Browsers ever"), n(v.browsers), "", tx("오늘 새로 +" + n(t.new) + " · 30일 방문자 " + n(v.visitors), "+" + n(t.new) + " new today · " + n(v.visitors) + " in 30 d"), "", null));
    }
    if (days) {
      const t = days[days.length - 1], y = days[days.length - 2] || { total: 0 };
      box.appendChild(tile(tx("오늘 토큰", "Tokens today"), compact(t.total), "", tx(n(t.calls) + "회 호출 · 어제 " + compact(y.total), n(t.calls) + " calls · yesterday " + compact(y.total)), "--k1",
        days.slice(-SPARK).map(function (x) { return x.total; })));
    }
    if (w) {
      const on = w.workers.filter(function (x) { return x.online; }), busy = on.reduce(function (a, x) { return a + x.busy; }, 0), all = on.reduce(function (a, x) { return a + (x.slots || 0); }, 0);
      box.appendChild(tile(tx("연결된 워커", "Workers connected"), String(on.length), " / " + w.workers.length,
        w.enabled ? tx("처리 중 " + busy + " / 동시 " + all, "busy " + busy + " / slots " + all) : tx("워커를 받지 않는 서버", "this server takes no workers"),
        on.length ? "--st-ok" : w.workers.length ? "--st-bad" : "", null));
      box.appendChild(tile(tx("진행 중인 판", "Games in play"), String(w.server.rooms + w.server.evaluations), "",
        tx("방 " + w.server.rooms + " · 평가 " + w.server.evaluations + " / " + w.server.evaluation_limit, "rooms " + w.server.rooms + " · evaluations " + w.server.evaluations + " / " + w.server.evaluation_limit), "", null));
    }
  }

  // ---- reading and drawing -----------------------------------------------------------------------------------------
  function paintFresh() {
    const at = state.at ? new Date(state.at).toTimeString().slice(0, 8) : "-";
    $("adm-pulse").classList.toggle("stale", state.stale);
    $("adm-updated").textContent = state.stale ? tx("연결이 끊겼습니다 · 마지막으로 읽은 때 " + at, "connection lost · last read " + at)
      : tx(at + " 갱신 · 60초마다", "read " + at + " · every 60 s");
  }

  function paint() {
    hideTip();
    paintFresh();
    const days = state.usage ? tokenDays(state.usage) : null;
    paintTiles(days);
    if (state.visits) { paintDaily(state.visits); paintPages(state.visits); }
    if (state.usage) { paintTokens(state.usage, days); paintModels(state.usage); paintPlans(state.usage); }
    if (state.workers) paintMachines(state.workers);
  }

  function get(path) {
    return fetch(api(path), { headers: window.web5Login.headers(), cache: "no-store" }).then(function (r) {
      return r.ok ? r.json().then(function (d) { return { status: r.status, data: d }; }) : { status: r.status, data: null };
    });
  }

  let timer = null, first = true;
  function denied() {
    $("adm-denied").hidden = false;
    $("adm-body").hidden = $("adm-fresh").hidden = true;
    clearInterval(timer);
  }
  function load() {
    $("adm").classList.add("loading");
    return Promise.all([get("/api/admin/visits?days=" + DAYS), get("/api/usage?days=" + DAYS), get("/api/workers")]).then(function (rs) {
      if (rs.some(function (r) { return r.status === 401 || r.status === 403; }) || rs.every(function (r) { return !r.data; })) return denied();
      ["visits", "usage", "workers"].forEach(function (k, i) { if (rs[i].data) state[k] = rs[i].data; });
      state.at = Date.now();
      state.stale = false;
      $("adm-denied").hidden = true;
      $("adm-body").hidden = $("adm-fresh").hidden = false;
      paint();
      if (first && location.hash.length > 1 && $(location.hash.slice(1))) $(location.hash.slice(1)).scrollIntoView();  // a link to one part
      first = false;
    }).catch(function () {
      if (!state.at) return denied();
      state.stale = true;
      paintFresh();
    }).then(function () { $("adm").classList.remove("loading"); });
  }

  document.querySelectorAll(".adm-tbtn").forEach(function (b) {
    b.addEventListener("click", function () {
      const t = $(b.dataset.table);
      t.hidden = !t.hidden;
      b.setAttribute("aria-pressed", String(!t.hidden));
    });
  });
  $("adm-reload").addEventListener("click", load);
  new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ["data-site-lang"] });
  let width = 0, again = null;
  new ResizeObserver(function () {  // the plots are drawn at their box's width
    const w = $("adm-body").clientWidth;
    if (!w || w === width) return;
    width = w;
    clearTimeout(again);
    again = setTimeout(paint, 120);
  }).observe($("adm-body"));
  document.addEventListener("visibilitychange", function () {  // back in view after a while: read at once
    if (!document.hidden && state.at && Date.now() - state.at > EVERY_MS) load();
  });

  timer = setInterval(function () { if (!document.hidden) load(); }, EVERY_MS);
  load();
})();
