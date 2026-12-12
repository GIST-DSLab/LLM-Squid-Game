// Model use (usage.html, admins only): GET /api/usage (web/pages/usage) - by day, the calls and tokens of each login
// the server's model seats ran on, and what the plan behind that login says about its limit. The login token comes
// from web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const ko = () => document.documentElement.getAttribute("data-site-lang") !== "en";
  const tx = (k, e) => (ko() ? k : e);
  const n = (x) => Number(x || 0).toLocaleString("en-US");
  const LOGINS = {
    codex_cli: ["Codex · ChatGPT 구독", "Codex · ChatGPT subscription"],
    claude_cli: ["Claude Code · Claude 구독", "Claude Code · Claude subscription"],
    ollama: ["Ollama Cloud · API 키", "Ollama Cloud · API key"],
  };
  const login = (kind) => (LOGINS[kind] ? tx(LOGINS[kind][0], LOGINS[kind][1]) : kind + tx(" · API 키", " · API key"));
  const span = (mins) => (mins == null ? "-" : mins >= 1440 ? tx(Math.round(mins / 1440) + "일", Math.round(mins / 1440) + " d")
    : tx(Math.round(mins / 60) + "시간", Math.round(mins / 60) + " h"));
  const when = (t) => (t ? new Date(t * 1000).toLocaleString(ko() ? "ko-KR" : "en-US", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "-");

  function td(text, cls, rows) {
    const c = document.createElement("td");
    c.textContent = text;
    if (cls) c.className = cls;
    if (rows > 1) c.rowSpan = rows;
    return c;
  }

  function paintPlans(plans) {
    const body = $("us-plans").querySelector("tbody");
    body.textContent = "";
    plans.forEach(function (p) {
      const windows = p.windows && p.windows.length ? p.windows : [null];
      windows.forEach(function (w, i) {
        const tr = document.createElement("tr");
        if (i === 0) {
          tr.appendChild(td(login(p.kind), "", windows.length));
          tr.appendChild(td(p.plan || "-", "mono", windows.length));
        }
        if (w) {
          tr.appendChild(td(span(w.window_mins)));
          tr.appendChild(td(w.used_percent + "%", "mono"));
          tr.appendChild(td(when(w.resets_at), "mono small"));
        } else {
          const c = td(p.error ? tx("읽지 못함: ", "Could not read: ") + p.error : tx("이 plan은 한도를 알려 주지 않았습니다.", "This plan reported no limit."), "small");
          c.colSpan = 3;
          tr.appendChild(c);
        }
        if (i === 0) tr.appendChild(td(when(p.at), "mono small", windows.length));
        body.appendChild(tr);
      });
    });
  }

  function paintDays(days) {
    const body = $("us-days").querySelector("tbody");
    body.textContent = "";
    $("us-none").hidden = days.length > 0;
    $("us-days").hidden = days.length === 0;
    days.forEach(function (d) {
      const kinds = [];
      d.rows.concat(d.limits).forEach(function (x) { if (kinds.indexOf(x.kind) < 0) kinds.push(x.kind); });
      kinds.forEach(function (kind, i) {
        const rows = d.rows.filter(function (r) { return r.kind === kind; });
        const sum = (k) => rows.reduce(function (a, r) { return a + r[k]; }, 0);
        const tr = document.createElement("tr");
        if (i === 0) tr.appendChild(td(d.day, "mono", kinds.length));
        tr.appendChild(td(login(kind)));
        tr.appendChild(td(n(sum("calls")), "mono"));
        tr.appendChild(td(n(sum("in_tokens")), "mono"));
        tr.appendChild(td(n(sum("out_tokens")), "mono"));
        tr.appendChild(td(rows.map(function (r) {
          return r.model + " · " + (r.source === "room" ? tx("방", "room") : tx("평가", "evaluation")) + " (" + n(r.calls) + " · " + n(r.out_tokens) + ")";
        }).join(", ") || "-", "small"));
        tr.appendChild(td(d.limits.filter(function (l) { return l.kind === kind; }).map(function (l) {
          return span(l.window_mins) + tx(" 창 ", " window ") + l.first + "% → " + l.last + "% (" + tx("오른 양 ", "rise ") + "+" + l.rise + "%p)";
        }).join(", ") || tx("읽은 값 없음", "no reading"), "small"));
        body.appendChild(tr);
      });
    });
  }

  // how much of the plan the counted tokens come to, roughly: the tokens of the days shown against the rise of the
  // longest window's readings over the same days
  function paintEstimate(d) {
    const lines = d.plans.map(function (p) {
      let tokens = 0, rise = 0, mins = 0;
      d.days.forEach(function (day) {
        day.limits.forEach(function (l) { if (l.kind === p.kind && l.window_mins > mins) mins = l.window_mins; });
      });
      d.days.forEach(function (day) {
        day.rows.forEach(function (r) { if (r.kind === p.kind) tokens += r.in_tokens + r.out_tokens; });
        day.limits.forEach(function (l) { if (l.kind === p.kind && l.window_mins === mins) rise += l.rise; });
      });
      if (!tokens || !rise) return "";
      const per = n(Math.round(tokens / rise));
      return tx(login(p.kind) + ": 아래 날짜에 이 서버가 쓴 토큰은 입력과 출력을 합쳐 " + n(tokens) + "개이고, 그 사이 " + span(mins) + " 한도 사용률은 " + rise + "%p 올랐습니다. 이 로그인을 다른 곳에서 쓰지 않았다면 1%p가 약 " + per + "토큰입니다(다른 곳에서도 썼다면 이보다 큽니다).",
        login(p.kind) + ": over the days below this server used " + n(tokens) + " tokens (in + out), and the " + span(mins) + " limit rose by " + rise + " points. If nothing else used this login, 1 point is about " + per + " tokens (more if something else did).");
    }).filter(Boolean);
    $("us-estimate").textContent = lines.join(" ");
  }

  let last = null;
  function paint() {
    if (!last) return;
    paintPlans(last.plans);
    paintDays(last.days);
    paintEstimate(last);
  }

  fetch(api("/api/usage"), { headers: window.web5Login.headers() }).then(function (r) {
    $("us-denied").hidden = r.ok;
    $("us-body").hidden = !r.ok;
    if (!r.ok) return;
    return r.json().then(function (d) { last = d; paint(); });
  }).catch(function () { $("us-denied").hidden = false; });
  new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ["data-site-lang"] });
})();
