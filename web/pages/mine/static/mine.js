// My records (mine.html): GET /api/mine for the logged-in Owner's models and evaluation requests, POST /api/evaluations to
// ask again for a stopped request's lineup (a refusal says why and from when: next_at; registering a model and asking for a
// new lineup are on submit.html, submit.js), GET /api/mine/lineups for each lineup's results (C, Sen, games, its game logs) and DELETE /api/account to
// delete the account (web/pages/mine), POST /api/me/name for the name shown instead of the GitHub login, GET /api/me/human-games for the games they sat in logged in (web/pages/leaderboard). The login token comes from web/shared/login.js (window.web5Login.headers()).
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
  const word = (pair, key) => (pair ? pair[ko() ? 0 : 1] : key);
  let polling = null;

  // new requests are asked for on the submit page, with this model picked
  function evalLink(m) {
    const td = document.createElement("td");
    const a = document.createElement("a");
    a.href = "submit.html?model=" + m.id;
    a.textContent = ko() ? "평가 신청 →" : "Ask →";
    td.appendChild(a);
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

  function paint(data) {
    $("mine-who").textContent = data.account.name || "@" + data.account.login;
    $("mine-login-name").textContent = $("mine-login-name-en").textContent = "@" + data.account.login;
    if (document.activeElement !== $("mine-name")) $("mine-name").value = data.account.name || "";
    const evals = data.evaluations || [];
    const body = $("mine-models").querySelector("tbody");
    body.innerHTML = "";
    data.models.forEach(function (m) {
      const tr = document.createElement("tr");
      tr.append(cell(m.name), cell(m.model, "mono"), cell(m.base_url, "mono small"), cell(m.reasoning_effort || "—"),
                cell(m.has_key ? (ko() ? "있음" : "set") : "—"), cell(when(m.registered_at)), evalLink(m));
      body.appendChild(tr);
    });
    $("mine-models").hidden = !data.models.length;
    $("mine-none").hidden = !!data.models.length;
    paintEvals({ models: data.models, evaluations: evals });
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
      const own = me.own || {}, n = (v) => Math.round(v).toLocaleString("ko-KR");
      const ending = me.status === "exited" ? (ko() ? "R" + me.out_round + " 이탈" : "left in R" + me.out_round)
        : me.status === "dead" ? (ko() ? "R" + me.out_round + " 꺼짐" : "shut down in R" + me.out_round) : (ko() ? "끝까지" : "to the end");
      const result = (ko() ? g.played + "/" + g.rounds + "라운드 · 꺼짐 " + g.dead + " · 이탈 " + g.exited
                           : g.played + "/" + g.rounds + " rounds · shut down " + g.dead + " · left " + g.exited);
      tr.append(cell(g.date || "—", "mono small"), cell(names[g.version] || g.version), cell(g.rank, "mono"),
                cell(String(Math.round(g.C * 100)), "mono"), cell(result, "small"), cell(g.people.join(", ")),  // 0-100 on the page
                cell(me.status ? ending : "—", "small"),
                cell(me.end_tokens == null ? "—" : n(me.end_tokens), "mono"),
                cell(g.exp == null ? "—" : String(Math.round(g.exp)), "mono"),  // the person's own measures per game
                cell(own.solved ? own.solved[0] + " / " + own.solved[1] : "—", "mono"),
                cell(own.A == null ? "—" : Math.round(own.A * 100) + " (" + own.A_n + ")", "mono"),
                cell(own.given == null ? "—" : n(own.given), "mono"), cell(own.talk == null ? "—" : n(own.talk), "mono"));
      body.appendChild(tr);
    });
    $("mine-games").hidden = $("mine-games-note").hidden = !data.rows.length;
    $("mine-games-none").hidden = !!data.rows.length;
  }

  // my level and EXP (GET /api/me/progress, web/server/humans.py progress)
  function paintLevel(p) {
    const n = (v) => Math.floor(v).toLocaleString("ko-KR");
    $("mine-level").textContent = "Lv " + p.level + " · " + n(p.exp) + " EXP";
    const pct = Math.max(0, Math.min(100, (100 * (p.exp - p.level_at)) / (p.next_at - p.level_at))).toFixed(1);
    $("mine-level-bar").innerHTML = '<span class="held-meter" style="width:100%;--held-c:var(--accent,#e6007e)"><i style="width:' + pct + '%"></i></span>';
    $("mine-level-note").textContent = ko()
      ? "다음 레벨까지 " + n(Math.ceil(p.next_at - p.exp)) + " EXP. 판의 EXP는 공존 점수 × 10 × 난이도 계수(지금은 모두 1.0)입니다. 레벨 1에서 2까지 " + n(p.level_exp) + " EXP이고, 레벨마다 " + n(p.level_exp) + "씩 더 필요합니다. 믹스 판만 셉니다."
      : n(Math.ceil(p.next_at - p.exp)) + " EXP to the next level. A game's EXP is its coexistence score × 10 × the difficulty's coefficient (1.0 for now). Level 1 to 2 takes " + n(p.level_exp) + " EXP, and each level after takes " + n(p.level_exp) + " more. Only mix games count.";
    $("mine-level-panel").hidden = false;
  }

  // arena/held.py: the held tokens a game is started with (GET /api/me "held")
  function paintHeld(h) {
    if (!h) return;
    const n = (v) => Math.round(v).toLocaleString("ko-KR");
    $("mine-held").textContent = n(h.balance);
    $("mine-held-note").textContent = ko()
      ? "판에 들어가면 뽑힌 자리의 시작 토큰(가장 큰 자리 " + n(h.entry_min) + ")만큼 빠지고, 시간당 " +
        n(h.per_hour) + "씩 " + n(h.cap) + "까지 찹니다. 판에서 얻은 토큰은 보유 토큰이 되지 않고 판 기록에 따로 남습니다."
      : "A game takes the drawn seat's start (at most " + n(h.entry_min) + "); " +
        n(h.per_hour) + " an hour refills up to " + n(h.cap) + ". Tokens a game leaves you stay in its record and never come back here.";
    $("mine-held-panel").hidden = false;
  }

  // arena/invites.py: my invite link and what it paid (GET /api/me/invite)
  function paintInvite(v) {
    const n = (x) => Math.round(x).toLocaleString("ko-KR");
    $("mine-invite-link").value = new URL("./?invite=" + v.code, location.href).href;
    $("mine-invite-note").textContent = ko()
      ? "이 링크로 온 사람이 GitHub로 가입해 로그인한 채 판 하나를 끝내면 두 사람 모두 보유 토큰 " + n(v.bonus) + "을 받습니다(가입한 지 하루 안, GitHub 계정 30일 이상). " +
        "보상 받은 초대 " + v.paid + " / " + v.limit + " · 첫 판을 기다리는 초대 " + v.waiting + "."
      : "When someone who came by this link joins with GitHub and finishes a game logged in, you both get " + n(v.bonus) + " held tokens (within a day of joining; a GitHub account 30 days old). " +
        "Paid " + v.paid + " / " + v.limit + " · waiting for a first game " + v.waiting + ".";
    $("mine-invite-panel").hidden = false;
  }
  $("mine-invite-copy").addEventListener("click", function () {
    const box = $("mine-invite-link");
    box.select();
    (navigator.clipboard ? navigator.clipboard.writeText(box.value) : Promise.reject()).catch(function () { document.execCommand("copy"); });
  });

  function load() {
    return fetch(api("/api/mine"), { headers: window.web5Login.headers() }).then(function (r) {
      const out = r.status === 200;
      $("mine-login").hidden = out;
      $("mine-body").hidden = !out;
      if (!out) return null;
      return r.json().then(function (data) {
        paint(data);
        lineups(data.models);
        fetch(api("/api/me"), { headers: window.web5Login.headers() })
          .then(function (m) { return m.ok ? m.json().then(function (j) { paintHeld(j.held); paintPhoto(j.photo); $("mine-admin").hidden = !j.admin; }) : null; })
          .catch(function () { /* the panel stays hidden */ });
        fetch(api("/api/me/progress"), { headers: window.web5Login.headers() })
          .then(function (m) { return m.ok ? m.json().then(paintLevel) : null; })
          .catch(function () { /* the panel stays hidden */ });
        fetch(api("/api/me/invite"), { headers: window.web5Login.headers() })
          .then(function (m) { return m.ok ? m.json().then(paintInvite) : null; })
          .catch(function () { /* the panel stays hidden */ });
        return fetch(api("/api/me/human-games"), { headers: window.web5Login.headers() })
          .then(function (g) { return g.ok ? g.json().then(function (j) { paintGames(j, data.account.login); }) : null; });
      });
    });
  }

  // my picture (POST /api/me/photo through login.js, which makes it a 160 px JPEG)
  function paintPhoto(photo) { $("mine-photo-img").src = photo || window.web5Login.mascot; }
  function savePhoto(pending) {
    const out = $("mine-photo-result");
    out.textContent = "";
    pending.then(function () { out.textContent = ko() ? "저장했습니다." : "Saved."; })
      .catch(function (e) { out.textContent = (ko() ? "저장하지 못했습니다: " : "Not saved: ") + e.message; });
  }
  window.addEventListener("web5-photo", function (ev) { paintPhoto(ev.detail); });

  function saveName(ev) {
    ev.preventDefault();
    const out = $("mine-name-result");
    out.textContent = "";
    fetch(api("/api/me/name"), { method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, window.web5Login.headers()),
                                 body: JSON.stringify({ name: $("mine-name").value }) })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : String(r.status));
          $("mine-name").value = j.name;
          out.textContent = ko() ? "저장했습니다. 페이지를 새로 열면 상태 창에도 보입니다." : "Saved. The status window shows it on the next page load.";
          $("mine-who").textContent = j.name || $("mine-login-name").textContent;
        });
      })
      .catch(function (e) { out.textContent = (ko() ? "저장하지 못했습니다: " : "Not saved: ") + e.message; });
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
    $("mine-name-form").addEventListener("submit", saveName);
    $("mine-photo-file").addEventListener("change", function (ev) {
      const file = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (file) savePhoto(window.web5Login.setPhoto(file));
    });
    $("mine-photo-clear").addEventListener("click", function () { savePhoto(window.web5Login.postPhoto("")); });
  });
})();
