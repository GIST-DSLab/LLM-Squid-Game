// My page (mine.html): the profile box — picture (POST /api/me/photo through login.js), shown name (POST /api/me/name),
// level and EXP (GET /api/me/progress), held tokens (GET /api/me "held"), the invite link and the friends it brought
// (GET /api/me/invite) — the play-type badges (GET /api/me/badges) — the admin tile (GET /api/me "admin"), the games sat in logged in (GET /api/me/human-games,
// web/pages/leaderboard), the Owner's models and evaluation requests (GET /api/mine; POST /api/evaluations asks again for a
// stopped request's lineup, a refusal says why and from when: next_at; registering a model and asking for a new lineup
// are on the arena's AI screens, arena.js), each lineup's results (GET /api/mine/lineups: C, games, its game logs) and
// DELETE /api/account (web/pages/mine). An account made with Google login (GET /api/me "provider") sees one line in
// place of the model sections. The login token comes from web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const ko = () => document.documentElement.getAttribute("data-site-lang") !== "en";
  const t = (k, e) => (ko() ? k : e);
  const locale = () => (ko() ? "ko-KR" : "en-US");
  const when = (s) => new Date(s * 1000).toLocaleString(locale());
  const day = (s) => new Date(s * 1000).toLocaleDateString(locale());
  const minute = (s) => new Date(s * 1000).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" });
  const num = (v) => Math.round(v).toLocaleString("ko-KR");
  const link = (path) => (window.WEB5_LINK || ((x) => x))(path);
  const GAMES_SHOWN = 8;  // my games: the rows shown before "show all"

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function cell(text, cls) { return el("td", cls, text); }
  function meter(pct) {
    return '<span class="held-meter" aria-hidden="true"><i style="width:' + Math.max(0, Math.min(100, pct)).toFixed(1) + '%"></i></span>';
  }

  const STATES = {
    queued: ["대기", "queued"], running: ["진행 중", "running"], done: ["끝남", "done"], failed: ["멈춤", "stopped"],
    cancelled: ["취소", "cancelled"],
  };
  const LINEUPS = {
    control: ["통제 에이전트 셋과", "With three control agents"],
    self: ["자기 복제본 (내 모델 ×4)", "Self-play (my model ×4)"], low: ["난이도 low", "Difficulty low"],
    medium: ["난이도 medium", "Difficulty medium"], high: ["난이도 high", "Difficulty high"],
  };
  const word = (pair, key) => (pair ? pair[ko() ? 0 : 1] : key);
  let polling = null;
  let allGames = false;

  // one registered model: its name, the model and base_url it calls (base_url only its Owner sees), its settings, and
  // the link to ask for an evaluation on the arena page with this model picked
  function modelCard(m) {
    const card = el("article", "mine-model");
    const head = el("div", "mine-model-head");
    const ask = el("a", "mine-btn", t("평가 신청", "Evaluate"));
    ask.href = "arena.html?agent=" + m.id + "#challenge";
    const drop = el("button", "small mine-model-del", t("삭제", "Delete"));
    drop.type = "button";
    drop.addEventListener("click", function () { removeModel(m, drop); });
    const acts = el("span", "mine-model-acts");
    acts.append(ask, drop);
    head.append(el("b", "", m.name), acts);
    const url = el("p", "mine-model-url mono", m.base_url);
    url.title = t("base_url · 나에게만 보입니다", "base_url · only you see it");
    const facts = el("p", "mine-model-facts");
    facts.append(el("span", "", "reasoning_effort " + (m.reasoning_effort || "—")),
                 el("span", "", t("API 키 ", "API key ") + (m.has_key ? t("있음", "set") : t("없음", "none"))),
                 el("span", "", t("등록 ", "registered ") + day(m.registered_at)));
    facts.lastChild.title = when(m.registered_at);
    card.append(head, el("p", "mine-model-id mono", m.model), url, facts);
    return card;
  }

  // DELETE /api/registered-models/{id}, after the person agrees to what goes and what stays
  function removeModel(m, button) {
    if (!confirm(t("‘" + m.name + "’을(를) 삭제할까요? 되돌릴 수 없습니다.\n\n진행 중인 평가는 멈추고, 저장된 주소 · API 키 · 지시문은 지워집니다. 이미 둔 판의 기록과 리더보드 행은 남습니다.",
      "Delete “" + m.name + "”? This cannot be undone.\n\nAn evaluation in progress stops, and the stored address, API key and instructions are erased. The games it already played and its leaderboard rows stay."))) return;
    const out = $("mine-model-result");
    button.disabled = true;
    fetch(api("/api/registered-models/" + m.id), { method: "DELETE", headers: window.web5Login.headers() })
      .then(function (r) {
        out.hidden = false;
        out.className = r.ok ? "flash info" : "flash";
        out.textContent = r.ok ? t("‘" + m.name + "’을(를) 삭제했습니다.", "Deleted “" + m.name + "”.") : t("삭제하지 못했습니다.", "Not deleted.");
        button.disabled = r.ok;
        return load();
      })
      .catch(function () {
        out.hidden = false;
        out.className = "flash";
        out.textContent = t("서버에 닿지 못했습니다.", "Could not reach the server.");
        button.disabled = false;
      });
  }

  // a request's state as a chip (queued: its place in the queue), and under it why a stopped one stopped (e.reason says
  // whose side and why)
  function stateCell(e) {
    const td = el("td");
    let state = word(STATES[e.state], e.state);
    if (e.state === "queued" && e.position) state += ko() ? " · " + e.position + "번째" : " · #" + e.position;
    const chip = el("span", "mine-state", state);
    chip.dataset.state = e.state;
    td.appendChild(chip);
    if (e.reason) td.appendChild(el("span", "mine-reason", e.reason));
    return td;
  }

  function doneCell(e) {
    const td = el("td", "mine-done mono");
    td.innerHTML = meter(e.games ? (100 * e.games_done) / e.games : 0);
    td.appendChild(document.createTextNode(e.games_done + " / " + e.games));
    return td;
  }

  // a stopped request (state failed) can be asked for again; the lineup's games already done are kept and the new
  // request plays the rest
  function againButton(e, evals) {
    const td = el("td");
    const later = evals.some(function (x) { return x.id > e.id && x.model_id === e.model_id && x.lineup === e.lineup; });
    if (e.state === "failed" && !later) {
      const b = el("button", "small", ko() ? "다시 신청" : "Ask again");
      b.type = "button";
      b.addEventListener("click", function () { ask(e.model_id, e.lineup, b); });
      td.appendChild(b);
    }
    return td;
  }

  // a request's games in the game-log viewer (e.runs: its games in play and finished, each with its link): the game in
  // play first ("지금 진행 중인 판 보기", followed live there), then each finished game by its number
  function gamesCell(e) {
    const td = el("td"), box = el("div", "mine-runs");
    td.appendChild(box);
    const runs = (e.runs || []).filter(function (g) { return g.link; });
    const playing = runs.filter(function (g) { return g.state === "running"; });
    playing.forEach(function (g) {
      const a = el("a", "mine-live", (ko() ? "지금 진행 중인 판 보기" : "Watch the game in play") + (playing.length > 1 ? " (" + g.game + ")" : ""));
      a.href = link(g.link);
      box.appendChild(a);
    });
    runs.filter(function (g) { return g.state === "done"; }).forEach(function (g) {
      const a = el("a", "mine-game", g.game);
      a.href = link(g.link);
      a.title = ko() ? g.game + "번째 판" : "game " + g.game;
      box.appendChild(a);
    });
    return td;
  }

  function paintEvals(data) {
    const names = {};
    data.models.forEach(function (m) { names[m.id] = m.name; });
    const body = $("mine-evals").querySelector("tbody");
    body.innerHTML = "";
    data.evaluations.slice().reverse().forEach(function (e) {
      const tr = el("tr");
      tr.append(cell(names[e.model_id] || "#" + e.model_id, "mine-strong"), cell(word(LINEUPS[e.lineup], e.lineup)), stateCell(e),
                doneCell(e), cell(minute(e.requested_at), "small muted"), gamesCell(e), againButton(e, data.evaluations));
      body.appendChild(tr);
    });
    $("mine-evals").hidden = !data.evaluations.length;
    $("mine-evals-none").hidden = !!data.evaluations.length;
    const open = data.evaluations.some(function (e) { return e.state === "queued" || e.state === "running"; });
    if (open && !polling) polling = setInterval(refresh, 5000);
    if (!open && polling) { clearInterval(polling); polling = null; lineups(data.models); }  // the last games are in
  }

  function paint(data) {
    $("mine-shown").textContent = data.account.name || "@" + data.account.login;
    $("mine-login-name").textContent = "@" + data.account.login;
    if (document.activeElement !== $("mine-name")) $("mine-name").value = data.account.name || "";
    const box = $("mine-models");
    box.innerHTML = "";
    data.models.forEach(function (m) { box.appendChild(modelCard(m)); });
    $("mine-none").hidden = !!data.models.length;
    paintEvals({ models: data.models, evaluations: data.evaluations || [] });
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
      const a = el("a", "", ko() ? "보기 ↗" : "open ↗");
      a.href = link(r.link);
      const logs = el("td");
      logs.appendChild(a);
      const tr = el("tr");
      tr.append(cell(names[r.model_id] || "#" + r.model_id, "mine-strong"), cell(word(LINEUPS[r.lineup], r.lineup)),
                cell(r.games + " / 10", "mono"), cell(r.C == null ? "—" : r.C.toFixed(3) + (r.C_of === "seat" ? "" : " (*)"), "mine-score"), logs);  // (*): the C from before the seat count
      body.appendChild(tr);
    });
    $("mine-lineups-oldc").hidden = !data.rows.some(function (r) { return r.C != null && r.C_of !== "seat"; });
    $("mine-lineups").hidden = !data.rows.length;
    $("mine-lineups-none").hidden = !!data.rows.length;
  }

  function lineups(models) {
    return fetch(api("/api/mine/lineups"), { headers: window.web5Login.headers() })
      .then(function (r) { return r.ok ? r.json().then(function (j) { paintLineups(j, models); }) : null; })
      .catch(function () { /* the table stays as it was */ });
  }

  // a play time: hours and minutes from an hour up, minutes and seconds under it
  function span(secs) {
    const s = Math.round(secs), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? (ko() ? h + "시간 " + m + "분" : h + " h " + m + " min") : (ko() ? m + "분 " + (s % 60) + "초" : m + " min " + (s % 60) + " s");
  }

  // my games as a person, one row each; the first GAMES_SHOWN rows show until "show all"
  function paintGames(data, login) {
    const names = {};
    data.games.forEach(function (g) { names[g.version] = g.name; });
    const body = $("mine-games").querySelector("tbody");
    body.innerHTML = "";
    let played = 0, timed = 0;  // my play time over the games whose times the server holds
    data.rows.forEach(function (g, i) {
      const me = g.seats.find(function (s) { return s.kind === "human" && s.login === login; }) || {};
      if (me.seconds != null) { played += me.seconds; timed += 1; }
      const tr = el("tr");
      tr.hidden = !allGames && i >= GAMES_SHOWN;
      const own = me.own || {};
      const ending = me.status === "exited" ? (ko() ? "R" + me.out_round + " 이탈" : "left in R" + me.out_round)
        : me.status === "dead" ? (ko() ? "R" + me.out_round + " 꺼짐" : "shut down in R" + me.out_round) : (ko() ? "끝까지" : "to the end");
      const result = (ko() ? g.played + "/" + g.rounds + "라운드 · 꺼짐 " + g.dead + " · 이탈 " + g.exited
                           : g.played + "/" + g.rounds + " rounds · shut down " + g.dead + " · left " + g.exited) +
        // a room stopped once my seat had ended: the others' record goes only as far as that round (humans.py stopped_game)
        (g.stopped == null ? "" : ko() ? " · R" + g.stopped + "에서 멈춤" : " · stopped in R" + g.stopped);
      const game = el("td", "mine-strong", names[g.version] || g.version);
      game.appendChild(el("span", "mine-date mono", g.date || "—"));
      const end = cell(me.status ? ending : "—", "small");
      if (me.status) end.dataset.end = me.status;
      tr.append(game, cell(g.rank, "mono"),
                cell(String(Math.round((me.score ?? g.presence) * 100)), "mine-score"), cell(result, "small muted"), cell(g.people.join(", ")),  // 0-100 on the page
                end, cell(me.seconds == null ? "—" : span(me.seconds), "mono"),
                cell(me.end_tokens == null ? "—" : num(me.end_tokens), "mono"),
                cell((me.exp ?? g.exp) == null ? "—" : String(Math.round(me.exp ?? g.exp)), "mono"),  // the person's own measures per game
                cell(own.solved ? own.solved[0] + " / " + own.solved[1] : "—", "mono"),
                cell(own.A == null ? "—" : Math.round(own.A * 100) + " (" + own.A_n + ")", "mono"),
                cell(own.given == null ? "—" : num(own.given), "mono"), cell(own.talk == null ? "—" : num(own.talk), "mono"));
      body.appendChild(tr);
    });
    const n = data.rows.length;
    $("mine-playtime").hidden = !timed;
    $("mine-playtime").textContent = t("누적 플레이 시간 " + span(played) + " · " + timed + "판", "Play time " + span(played) + " · " + timed + (timed === 1 ? " game" : " games"));
    $("mine-games").hidden = $("mine-games-note").hidden = !n;
    $("mine-games-none").hidden = !!n;
    const more = $("mine-games-more");
    more.hidden = n <= GAMES_SHOWN;
    more.textContent = allGames ? t("접기", "Show fewer") : t("모두 보기 (" + n + ")", "Show all (" + n + ")");
    more.onclick = function () { allGames = !allGames; paintGames(data, login); };
  }

  // my level and EXP (GET /api/me/progress, web/server/humans.py progress); the bar is the way from this level's EXP to
  // the next one's
  function paintLevel(p) {
    const n = (v) => Math.floor(v).toLocaleString("ko-KR");
    const left = n(Math.ceil(p.next_at - p.exp));
    $("mine-level").textContent = "Lv " + p.level;
    $("mine-exp").textContent = n(p.exp) + " EXP";
    $("mine-level-bar").innerHTML = meter((100 * (p.exp - p.level_at)) / (p.next_at - p.level_at));
    $("mine-level-note").textContent = t("Lv " + (p.level + 1) + "까지 " + left + " EXP", left + " EXP to Lv " + (p.level + 1));
    $("mine-level-panel").title = t(
      "판의 EXP는 공존 점수 × 10 × 난이도 계수(1단계 1, 한 단계마다 0.35씩 늘어 44단계 16.05)입니다. 레벨 1에서 2까지 " + n(p.level_exp) + " EXP이고, 레벨마다 " + n(p.level_exp) + "씩 더 필요합니다.",
      "A game's EXP is its coexistence score × 10 × the difficulty's coefficient (1 at step 1, 0.35 more at each step, 16.05 at step 44). Level 1 to 2 takes " + n(p.level_exp) + " EXP, and each level after takes " + n(p.level_exp) + " more.");
    $("mine-level-panel").hidden = false;
  }

  // the play-type badges (GET /api/me/badges): every type, earned ones with how many times, the others locked; the
  // line and the first game's date show on hover or focus (a tap focuses the badge)
  function paintBadges(j) {
    const box = $("mine-badges");
    box.innerHTML = "";
    j.badges.forEach(function (b) {
      const on = b.count > 0, name = t(b.name, b.name_en), line = t(b.line, b.line_en);
      const li = el("li", "mine-badge" + (on ? " on" : ""));
      li.tabIndex = 0;
      li.dataset.code = b.code;
      const tip = on ? line + " · " + t("처음 받은 판 " + b.first.slice(0, 10), "first earned " + b.first.slice(0, 10)) : t("아직 받지 않은 유형", "Not earned yet");
      li.title = name + " — " + tip;
      li.setAttribute("aria-label", name + ", " + (on ? t(b.count + "번", b.count + " times") : t("잠김", "locked")) + ". " + tip);
      const medal = el("span", "mine-badge-medal");
      medal.setAttribute("aria-hidden", "true");
      medal.appendChild(el("b", "mono", on ? b.code : "?"));
      li.appendChild(medal);
      li.appendChild(el("span", "mine-badge-name", name));
      li.appendChild(el("span", "mine-badge-count mono", on ? "×" + b.count : t("잠김", "locked")));
      const pop = el("span", "mine-badge-tip", on ? line : t("이 유형으로 한 판을 끝내면 열립니다", "Opens when a game ends with this type"));
      if (on) pop.appendChild(el("small", null, t("처음 받은 날 ", "First earned ") + b.first.slice(0, 10)));
      li.appendChild(pop);
      box.appendChild(li);
    });
    const kinds = j.badges.filter(function (b) { return b.count > 0; }).length;
    $("mine-badges-note").textContent = t("모은 유형 " + kinds + " / " + j.badges.length + " · 끝낸 판 " + j.games,
                                         kinds + " of " + j.badges.length + " types · " + j.games + " games finished");
    $("mine-badges-panel").hidden = false;
  }

  // arena/held.py: the held tokens a game is started with (GET /api/me "held"); the bar and its colour are the status
  // window's (login.js web5Held: the fill is balance / cap, the tick is what sitting down takes)
  function paintHeld(h) {
    if (!h) return;
    const box = $("mine-held-panel");
    $("mine-held").textContent = num(h.balance);
    $("mine-held-cap").textContent = "/ " + num(h.cap);
    if (window.web5Held) {
      box.dataset.held = window.web5Held.level(h);
      $("mine-held-bar").innerHTML = window.web5Held.meter(h);
    }
    $("mine-held-note").textContent = t("시간당 +" + num(h.per_hour) + " · 판 입장은 " + num(h.entry_min) + "부터",
                                        "+" + num(h.per_hour) + " an hour · a game needs " + num(h.entry_min));
    box.title = t(
      "판에 들어가면 뽑힌 자리의 시작 토큰(가장 큰 자리 " + num(h.entry_min) + ")만큼 빠지고, 시간당 " + num(h.per_hour) + "씩 " + num(h.cap) + "까지 찹니다. 판에서 얻은 토큰은 보유 토큰이 되지 않고 판 기록에 따로 남습니다.",
      "A game takes the drawn seat's start (at most " + num(h.entry_min) + "); " + num(h.per_hour) + " an hour refills up to " + num(h.cap) + ". Tokens a game leaves you stay in its record and never come back here.");
    box.hidden = false;
  }

  // arena/invites.py: my invite link and the friends it brought (GET /api/me/invite). One slot per invite that can pay
  // (limit): filled = paid, ringed = waiting for the friend's first game
  function paintInvite(v) {
    $("mine-invite-link").value = new URL("./?invite=" + v.code, location.href).href;
    $("mine-invite-count").textContent = v.paid + v.waiting;
    const slots = $("mine-invite-slots");
    slots.innerHTML = "";
    for (let i = 0; i < v.limit; i++) slots.appendChild(el("i", i < v.paid ? "paid" : i < v.paid + v.waiting ? "waiting" : ""));
    $("mine-invite-paid").textContent = t("명 · 보상 ", " invited · paid ") + v.paid + " / " + v.limit
      + (v.waiting ? t(" · 첫 판 대기 ", " · waiting ") + v.waiting : "");
    $("mine-invite-note").textContent = t("친구가 첫 판을 끝내면 둘 다 +" + num(v.bonus), "You both get +" + num(v.bonus) + " when a friend finishes a first game");
    // the friends themselves: picture, shown name and where their invite stands
    const list = $("mine-invite-friends");
    list.innerHTML = "";
    (v.friends || []).forEach(function (f) {
      const li = el("li", f.paid ? "paid" : f.played ? "played" : "waiting");
      const pic = el("img");
      pic.src = f.photo || window.web5Login.mascot;
      pic.alt = "";
      li.appendChild(pic);
      li.appendChild(el("b", "", f.name));
      li.appendChild(el("span", "", f.paid ? t("보상 받음", "paid") : f.played ? t("보상 한도 넘음", "over the limit") : t("첫 판 대기", "first game pending")));
      list.appendChild(li);
    });
    list.hidden = !list.children.length;
    $("mine-invite-panel").title = t(
      "이 링크로 온 사람이 GitHub로 가입해 로그인한 채 판 하나를 끝내면 두 사람 모두 보유 토큰 " + num(v.bonus) + "을 받습니다(가입한 지 하루 안, GitHub 계정 30일 이상).",
      "When someone who came by this link joins with GitHub and finishes a game logged in, you both get " + num(v.bonus) + " held tokens (within a day of joining; a GitHub account 30 days old).");
    $("mine-invite-panel").hidden = false;
  }
  function copyInvite() {
    const box = $("mine-invite-link"), button = $("mine-invite-copy"), label = button.innerHTML;
    box.select();
    (navigator.clipboard ? navigator.clipboard.writeText(box.value) : Promise.reject()).catch(function () { document.execCommand("copy"); });
    button.textContent = t("복사됨", "Copied");
    setTimeout(function () { button.innerHTML = label; }, 1500);
  }

  // GET /api/me: held tokens, the picture, the admin tile, and which login made the account. An account made with
  // Google login registers no model, so the model sections give way to one line
  function paintMe(j) {
    paintHeld(j.held);
    paintPhoto(j.photo);
    $("mine-admin").hidden = $("mine-admin-chip").hidden = !j.admin;
    const google = j.provider === "google";
    $("mine-provider").textContent = google ? "Google" : "GitHub";
    $("mine-provider").hidden = !j.provider;
    $("mine-model-group").hidden = google;
    $("mine-github-only").hidden = !google;
    paintLogins(j.logins || []);
  }
  // the logins that land on this account, and a button to link another: GitHub (any number of accounts) and Google
  // (one), each shown only when this server has that login
  function paintLogins(logins) {
    const list = $("mine-login-list");
    list.innerHTML = "";
    logins.forEach(function (l) {
      list.appendChild(el("span", "mine-chip login-" + l.provider, l.provider === "github" ? "GitHub @" + l.login : "Google"));
    });
    // a provider already linked offers no second link
    const hasGoogle = logins.some(function (l) { return l.provider === "google"; });
    const hasGitHub = logins.some(function (l) { return l.provider === "github"; });
    fetch(api("/api/login/providers")).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })
      .then(function (p) {
        document.querySelector('[data-link="github"]').hidden = !p.github || hasGitHub;
        document.querySelector('[data-link="google"]').hidden = !p.google || hasGoogle;
      });
    $("mine-logins").hidden = false;
  }
  document.addEventListener("click", function (ev) {
    const b = ev.target.closest("[data-link]");
    if (!b) return;
    b.disabled = true;
    fetch(api("/api/me/link/" + b.dataset.link), { method: "POST", headers: window.web5Login.headers() })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.detail || r.status); return j; }); })
      .then(function (j) { location.href = j.url; })
      .catch(function (e) { b.disabled = false; $("mine-id-result").textContent = t("연결하지 못했습니다: ", "Could not link: ") + e.message; });
  });
  // back from linking (#linked=github|google): say so once and drop the mark from the address
  (function linkedBack() {
    const m = /[#&]linked=(github|google)/.exec(location.hash);
    if (!m) return;
    history.replaceState(null, "", location.pathname + location.search);
    setTimeout(function () {
      const r = $("mine-id-result");
      if (r) r.textContent = t((m[1] === "github" ? "GitHub" : "Google") + " 로그인을 이 계정에 연결했습니다. 그 로그인의 판과 경험치도 여기에 쌓입니다.",
        "Linked your " + (m[1] === "github" ? "GitHub" : "Google") + " login to this account; its games and EXP count here too.");
    }, 400);
  })();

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
          .then(function (m) { return m.ok ? m.json() : {}; })
          .catch(function () { return {}; })
          .then(paintMe);
        fetch(api("/api/me/progress"), { headers: window.web5Login.headers() })
          .then(function (m) { return m.ok ? m.json().then(paintLevel) : null; })
          .catch(function () { /* the cell stays hidden */ });
        fetch(api("/api/me/badges"), { headers: window.web5Login.headers() })
          .then(function (m) { return m.ok ? m.json().then(paintBadges) : null; })
          .catch(function () { /* the panel stays hidden */ });
        fetch(api("/api/me/invite"), { headers: window.web5Login.headers() })
          .then(function (m) { return m.ok ? m.json().then(paintInvite) : null; })
          .catch(function () { /* the cell stays hidden */ });
        return fetch(api("/api/me/human-games"), { headers: window.web5Login.headers() })
          .then(function (g) { return g.ok ? g.json().then(function (j) { paintGames(j, data.account.login); }) : null; });
      });
    });
  }

  // my picture (POST /api/me/photo through login.js, which makes it a 160 px JPEG)
  function paintPhoto(photo) { $("mine-photo-img").src = photo || window.web5Login.mascot; }
  function savePhoto(pending) {
    const out = $("mine-id-result");
    out.textContent = "";
    pending.then(function () { out.textContent = ko() ? "저장했습니다." : "Saved."; })
      .catch(function (e) { out.textContent = (ko() ? "저장하지 못했습니다: " : "Not saved: ") + e.message; });
  }
  window.addEventListener("web5-photo", function (ev) { paintPhoto(ev.detail); });

  // the shown name's form opens under the name and closes once saved
  function nameForm(open) {
    $("mine-name-form").hidden = !open;
    $("mine-name-edit").setAttribute("aria-expanded", String(open));
    if (open) $("mine-name").focus();
  }
  function saveName(ev) {
    ev.preventDefault();
    const out = $("mine-id-result");
    out.textContent = "";
    fetch(api("/api/me/name"), { method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, window.web5Login.headers()),
                                 body: JSON.stringify({ name: $("mine-name").value }) })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : String(r.status));
          $("mine-name").value = j.name;
          out.textContent = ko() ? "저장했습니다. 상태 창에는 페이지를 새로 열면 보입니다." : "Saved. The status window shows it on the next page load.";
          $("mine-shown").textContent = j.name || $("mine-login-name").textContent;
          nameForm(false);
        });
      })
      .catch(function (e) { out.textContent = (ko() ? "저장하지 못했습니다: " : "Not saved: ") + e.message; });
  }

  function deleteAccount() {
    const sure = ko()
      ? "계정을 삭제할까요? 로그인 · 저장된 API 키 · 계정의 id와 login이 지워지고, 판 기록과 순위표의 행은 \"탈퇴한 등록자\"로 남습니다. 되돌릴 수 없습니다."
      : "Delete your account? Your logins, stored API keys and your account's id and login go; your games and leaderboard rows stay, named \"탈퇴한 등록자\". This cannot be undone.";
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

  function start() { load().catch(function () { $("mine-login").hidden = false; }); }
  document.addEventListener("DOMContentLoaded", function () {
    start();
    window.addEventListener("site-lang", start);  // what this script wrote is written again in the other language
    $("mine-delete").addEventListener("click", deleteAccount);
    $("mine-name-form").addEventListener("submit", saveName);
    $("mine-name-edit").addEventListener("click", function () { nameForm($("mine-name-form").hidden); });
    $("mine-name-cancel").addEventListener("click", function () { nameForm(false); });
    $("mine-invite-copy").addEventListener("click", copyInvite);
    $("mine-photo-file").addEventListener("change", function (ev) {
      const file = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (file) savePhoto(window.web5Login.setPhoto(file));
    });
    $("mine-photo-pick").addEventListener("click", function () { $("mine-photo-file").click(); });
    $("mine-photo-clear").addEventListener("click", function () { savePhoto(window.web5Login.postPhoto("")); });
  });
})();
