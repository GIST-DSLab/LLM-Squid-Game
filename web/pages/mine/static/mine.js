// My records (mine.html): GET /api/mine for the logged-in Owner's models and evaluation requests, POST /api/registered-models
// to register one, POST /api/evaluations to ask for a lineup's ten games (a refusal says why and from when: next_at;
// the request limits now are /api/mine's limits), GET /api/difficulties for each difficulty's
// opponents, GET /api/mine/lineups for each lineup's results (C, Sen, games, its game logs) and DELETE /api/account to
// delete the account (web/pages/mine), GET /api/me/human-games for the games they sat in logged in (web/pages/leaderboard). The login token comes from web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const ko = () => document.documentElement.getAttribute("data-site-lang") !== "en";
  const when = (t) => new Date(t * 1000).toLocaleString(ko() ? "ko-KR" : "en-US");

  function cell(text, cls) {
    const td = document.createElement("td");
    td.textContent = text;
    if (cls) td.className = cls;
    return td;
  }

  const STATES = {
    queued: ["대기", "queued"], running: ["진행 중", "running"], done: ["끝남", "done"], failed: ["멈춤", "stopped"],
    cancelled: ["취소", "cancelled"],
  };
  const LINEUPS = {
    self: ["자기 복제본 (내 모델 ×4)", "Self-play (my model ×4)"], low: ["난이도 low", "Difficulty low"],
    medium: ["난이도 medium", "Difficulty medium"], high: ["난이도 high", "Difficulty high"],
  };
  const difficulty = () => $("mine-difficulty-pick").value;
  let opponents = {};
  const word = (pair, key) => (pair ? pair[ko() ? 0 : 1] : key);
  let polling = null;

  function lineupButton(m, evals, lineup, label) {
    const taken = evals.find(function (e) { return e.model_id === m.id && e.lineup === lineup && e.state !== "failed" && e.state !== "cancelled"; });
    const b = document.createElement("button");
    b.type = "button";
    b.className = "small";
    b.textContent = label;
    b.disabled = !!taken;
    b.title = taken ? (ko() ? "이미 신청한 조합입니다" : "already asked for") : "";
    b.addEventListener("click", function () { ask(m.id, lineup, b); });
    return b;
  }

  function evalButton(m, evals) {
    const td = document.createElement("td");
    const d = difficulty();
    td.append(lineupButton(m, evals, "self", ko() ? "자기 복제본 평가 신청" : "Ask for self-play"),
              lineupButton(m, evals, d, ko() ? "난이도 " + d + " 평가 신청" : "Ask for difficulty " + d));
    return td;
  }

  // a stopped request (state failed: e.reason says whose side and why) can be asked for again; the lineup's games
  // already done are kept and the new request plays the rest
  function againButton(e, evals) {
    const td = document.createElement("td");
    const later = evals.some(function (x) { return x.id > e.id && x.model_id === e.model_id && x.lineup === e.lineup; });
    if (e.state === "failed" && !later) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "small";
      b.textContent = ko() ? "다시 신청" : "Ask again";
      b.addEventListener("click", function () { ask(e.model_id, e.lineup, b); });
      td.appendChild(b);
    }
    return td;
  }

  // a request's games in the game-log viewer (e.runs: its games in play and finished, each with its link): the game in
  // play first ("지금 진행 중인 판 보기", followed live there), then each finished game by its number
  function gamesCell(e) {
    const td = document.createElement("td");
    const link = window.WEB5_LINK || ((p) => p);
    const runs = (e.runs || []).filter(function (g) { return g.link; });
    const playing = runs.filter(function (g) { return g.state === "running"; });
    playing.forEach(function (g) {
      const a = document.createElement("a");
      a.href = link(g.link);
      a.className = "mine-live";
      a.textContent = (ko() ? "지금 진행 중인 판 보기" : "Watch the game in play") + (playing.length > 1 ? " (" + g.game + ")" : "") + " ↗";
      td.appendChild(a);
    });
    runs.filter(function (g) { return g.state === "done"; }).forEach(function (g) {
      const a = document.createElement("a");
      a.href = link(g.link);
      a.className = "mine-game";
      a.title = ko() ? g.game + "번째 판" : "game " + g.game;
      a.textContent = g.game;
      td.appendChild(a);
    });
    return td;
  }

  // the picked difficulty's three opponents (GET /api/difficulties): each one's company logo and name
  function paintOpponents() {
    const box = $("mine-opponents");
    box.innerHTML = "";
    (opponents[difficulty()] || []).forEach(function (s) {
      const span = document.createElement("span");
      span.className = "mine-opponent";
      span.title = s.model;
      if (s.icon) {
        const img = document.createElement("img");
        img.src = "assets/logos/" + s.icon + ".svg";
        img.alt = "";
        span.appendChild(img);
      }
      span.appendChild(document.createTextNode(s.name));
      box.appendChild(span);
    });
  }

  function paintEvals(data) {
    const names = {};
    data.models.forEach(function (m) { names[m.id] = m.name; });
    const body = $("mine-evals").querySelector("tbody");
    body.innerHTML = "";
    data.evaluations.slice().reverse().forEach(function (e) {
      let state = word(STATES[e.state], e.state);
      if (e.state === "queued" && e.position) state += ko() ? " · " + e.position + "번째" : " · #" + e.position;
      if (e.reason) state += " · " + e.reason;
      const tr = document.createElement("tr");
      tr.append(cell(names[e.model_id] || "#" + e.model_id), cell(word(LINEUPS[e.lineup], e.lineup)), cell(state),
                cell(e.games_done + " / " + e.games, "mono"), cell(when(e.requested_at), "small"), gamesCell(e),
                againButton(e, data.evaluations));
      body.appendChild(tr);
    });
    $("mine-evals").hidden = !data.evaluations.length;
    $("mine-evals-none").hidden = !!data.evaluations.length;
    const open = data.evaluations.some(function (e) { return e.state === "queued" || e.state === "running"; });
    if (open && !polling) polling = setInterval(refresh, 5000);
    if (!open && polling) { clearInterval(polling); polling = null; lineups(data.models); }  // the last games are in
  }

  // the request limits now (GET /api/mine limits): uses left in the 12-hour window, and if a request of that kind would
  // be refused now, why and from when it can be asked for (next_at)
  function paintLimits(limits) {
    const box = $("mine-limits");
    box.innerHTML = "";
    [["self", ["자기 복제본", "Self-play"]], ["difficulty", ["난이도", "Difficulty"]]].forEach(function (k) {
      const l = limits[k[0]];
      if (!l) return;
      const li = document.createElement("li");
      li.textContent = word(k[1]) + (ko() ? " 신청: 남은 횟수 " : " requests: ") + l.left + " / " + l.limit + (ko() ? "" : " left");
      if (l.why) {
        const why = document.createElement("span");
        why.className = "why";
        why.textContent = " · " + l.why + (l.next_at ? (ko() ? " · 다음 신청 가능: " : " · next: ") + when(l.next_at) : "");
        li.appendChild(why);
      }
      box.appendChild(li);
    });
  }

  let last = null;

  function paint(data) {
    last = data;
    $("mine-who").textContent = "@" + data.account.login;
    const evals = data.evaluations || [];
    const body = $("mine-models").querySelector("tbody");
    body.innerHTML = "";
    data.models.forEach(function (m) {
      const tr = document.createElement("tr");
      tr.append(cell(m.name), cell(m.model, "mono"), cell(m.base_url, "mono small"), cell(m.reasoning_effort || "—"),
                cell(m.has_key ? (ko() ? "있음" : "set") : "—"), cell(when(m.registered_at)), evalButton(m, evals));
      body.appendChild(tr);
    });
    $("mine-models").hidden = !data.models.length;
    $("mine-none").hidden = !!data.models.length;
    paintEvals({ models: data.models, evaluations: evals });
    paintLimits(data.limits || {});
  }

  function refresh() {
    return fetch(api("/api/mine"), { headers: window.web5Login.headers() })
      .then(function (r) { return r.ok ? r.json().then(paint) : null; })
      .catch(function () { /* the next poll tries again */ });
  }

  function ask(modelId, lineup, button) {
    const box = $("mine-eval-result");
    button.disabled = true;
    fetch(api("/api/evaluations"), {
      method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, window.web5Login.headers()),
      body: JSON.stringify({ model_id: modelId, lineup: lineup }),
    })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        box.hidden = false;
        box.className = res.ok ? "flash info" : "flash";
        box.textContent = res.ok
          ? (ko() ? "신청했습니다. 대기 순번 " : "Asked. Place in the queue: ") + (res.j.position || "—")
          : (ko() ? "신청하지 못했습니다: " : "Not asked: ") + (res.j.detail || "?")
            + (res.j.next_at ? (ko() ? " · 다음 신청 가능: " : " · next: ") + when(res.j.next_at) : "");
        if (!res.ok) button.disabled = false;
        return refresh();
      })
      .catch(function () {
        box.hidden = false;
        box.className = "flash";
        box.textContent = ko() ? "서버에 닿지 못했습니다." : "Could not reach the server.";
        button.disabled = false;
      });
  }

  // each lineup of the Owner's models with a finished game (GET /api/mine/lineups): the leaderboard's numbers and the
  // link to its games in the game-log viewer
  function paintLineups(data, models) {
    const names = {};
    models.forEach(function (m) { names[m.id] = m.name; });
    const body = $("mine-lineups").querySelector("tbody");
    body.innerHTML = "";
    data.rows.forEach(function (r) {
      const a = document.createElement("a");
      a.href = (window.WEB5_LINK || ((p) => p))(r.link);
      a.textContent = ko() ? "보기 ↗" : "open ↗";
      const link = document.createElement("td");
      link.appendChild(a);
      const tr = document.createElement("tr");
      tr.append(cell(names[r.model_id] || "#" + r.model_id), cell(word(LINEUPS[r.lineup], r.lineup)),
                cell(r.games + " / 10", "mono"), cell(r.C == null ? "—" : r.C.toFixed(3), "mono"),
                cell(r.sen == null ? "—" : Math.round(r.sen).toLocaleString("ko-KR"), "mono"), link);
      body.appendChild(tr);
    });
    $("mine-lineups").hidden = !data.rows.length;
    $("mine-lineups-none").hidden = !!data.rows.length;
  }

  function lineups(models) {
    return fetch(api("/api/mine/lineups"), { headers: window.web5Login.headers() })
      .then(function (r) { return r.ok ? r.json().then(function (j) { paintLineups(j, models); }) : null; })
      .catch(function () { /* the table stays as it was */ });
  }

  function paintGames(data, login) {
    const names = {};
    data.games.forEach(function (g) { names[g.version] = g.name; });
    const body = $("mine-games").querySelector("tbody");
    body.innerHTML = "";
    data.rows.forEach(function (g) {
      const me = g.seats.find(function (s) { return s.kind === "human" && s.login === login; }) || {};
      const tr = document.createElement("tr");
      tr.append(cell(g.date || "—", "mono small"), cell(names[g.version] || g.version), cell(g.rank, "mono"),
                cell(g.C.toFixed(2), "mono"), cell(g.people.join(", ")),
                cell(me.end_tokens == null ? "—" : Math.round(me.end_tokens).toLocaleString("ko-KR"), "mono"));
      body.appendChild(tr);
    });
    $("mine-games").hidden = !data.rows.length;
    $("mine-games-none").hidden = !!data.rows.length;
  }

  function load() {
    return fetch(api("/api/mine"), { headers: window.web5Login.headers() }).then(function (r) {
      const out = r.status === 200;
      $("mine-login").hidden = out;
      $("mine-body").hidden = !out;
      if (!out) return null;
      return r.json().then(function (data) {
        paint(data);
        lineups(data.models);
        return fetch(api("/api/me/human-games"), { headers: window.web5Login.headers() })
          .then(function (g) { return g.ok ? g.json().then(function (j) { paintGames(j, data.account.login); }) : null; });
      });
    });
  }

  function say(ok, text) {
    const box = $("mine-result");
    box.hidden = false;
    box.className = ok ? "flash info" : "flash";
    box.textContent = text;
  }

  function deleteAccount() {
    const sure = ko()
      ? "계정을 삭제할까요? 로그인 · 저장된 API 키 · GitHub id와 login이 지워지고, 판 기록과 리더보드 행은 \"탈퇴한 등록자\"로 남습니다. 되돌릴 수 없습니다."
      : "Delete your account? Your logins, stored API keys and GitHub id and login go; your games and leaderboard rows stay, named \"탈퇴한 등록자\". This cannot be undone.";
    if (!window.confirm(sure)) return;
    const box = $("mine-delete-result");
    $("mine-delete").disabled = true;
    fetch(api("/api/account"), { method: "DELETE", headers: window.web5Login.headers() })
      .then(function (r) {
        box.hidden = false;
        if (!r.ok) throw new Error(String(r.status));
        try { localStorage.removeItem("web5-login"); } catch (_) { /* storage blocked */ }  // web/shared/login.js's key
        box.className = "flash info";
        box.textContent = ko() ? "계정을 삭제했습니다." : "Your account is deleted.";
        setTimeout(function () { location.reload(); }, 1500);
      })
      .catch(function () {
        box.hidden = false;
        box.className = "flash";
        box.textContent = ko() ? "삭제하지 못했습니다. 다시 시도해 주세요." : "Not deleted. Please try again.";
        $("mine-delete").disabled = false;
      });
  }

  document.addEventListener("DOMContentLoaded", function () {
    load().catch(function () { $("mine-login").hidden = false; });
    $("mine-delete").addEventListener("click", deleteAccount);
    fetch(api("/api/difficulties"))
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { opponents = j; paintOpponents(); })
      .catch(function () { /* the preview stays empty */ });
    $("mine-difficulty-pick").addEventListener("change", function () {
      paintOpponents();
      if (last) paint(last);
    });
    $("mine-form").addEventListener("submit", function (ev) {
      ev.preventDefault();
      const f = ev.target, el = f.elements;  // not f.name: a form's own name
      const body = {
        name: el.name.value, model: el.model.value, base_url: el.base_url.value, api_key: el.api_key.value,
        reasoning_effort: el.reasoning_effort.value, consent: el.consent.checked,
      };
      $("mine-submit").disabled = true;
      say(true, ko() ? "확인 호출을 보내는 중…" : "Sending the check call…");
      fetch(api("/api/registered-models"), {
        method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, window.web5Login.headers()),
        body: JSON.stringify(body),
      })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (res.ok) {
            say(true, (ko() ? "등록했습니다. 확인 호출의 completion_tokens = " : "Registered. The check call's completion_tokens = ")
              + res.j.check.completion_tokens);
            f.reset();
            return load();
          }
          say(false, (ko() ? "등록하지 못했습니다: " : "Not registered: ") + (res.j.detail || "?"));
        })
        .catch(function () { say(false, ko() ? "서버에 닿지 못했습니다." : "Could not reach the server."); })
        .finally(function () { $("mine-submit").disabled = false; });
    });
  });
})();
