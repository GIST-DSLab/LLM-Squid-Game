// Arena computers (computers.html, admins only): GET /api/workers every 5 s (web/pages/workers) - this server's load,
// memory, rooms and games in play, and each worker's connection, calls and last error. The login token comes from
// web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const ko = () => document.documentElement.getAttribute("data-site-lang") !== "en";
  const tx = (k, e) => (ko() ? k : e);

  function td(text, cls) {
    const c = document.createElement("td");
    c.textContent = text;
    if (cls) c.className = cls;
    return c;
  }

  function ago(s) {
    if (s == null) return "-";
    if (s < 60) return tx(Math.round(s) + "초 전", Math.round(s) + " s ago");
    if (s < 3600) return tx(Math.round(s / 60) + "분 전", Math.round(s / 60) + " min ago");
    return tx(Math.round(s / 3600) + "시간 전", Math.round(s / 3600) + " h ago");
  }

  function paintServer(s) {
    const rows = [
      [tx("컴퓨터", "Host"), s.host + (s.version ? " · " + s.version : "")],
      [tx("CPU · 부하 (1·5·15분)", "CPUs · load (1, 5, 15 min)"), s.cpus + " · " + (s.load || []).join(" / ")],
      [tx("메모리", "Memory"), s.total_mb ? tx("남음 ", "free ") + s.available_mb + " / " + s.total_mb + " MB" : "-"],
      [tx("열린 방 (모델 방)", "Rooms open (with models)"), s.rooms + " (" + s.model_rooms + ")"],
      [tx("진행 중인 평가 판 / 한도", "Evaluation games playing / limit"), s.evaluations + " / " + s.evaluation_limit],
    ];
    const body = $("pc-server").querySelector("tbody");
    body.textContent = "";
    rows.forEach(function (r) {
      const tr = document.createElement("tr");
      tr.appendChild(td(r[0], "muted"));
      tr.appendChild(td(r[1], "mono"));
      body.appendChild(tr);
    });
  }

  function paintWorkers(d) {
    $("pc-summary").textContent = d.enabled
      ? tx("대기 중인 호출 " + d.pending + " · 서버가 직접 한 호출 " + d.local_calls + " (워커가 끊겨 되가져온 것 " + d.fallbacks + ") · 워커가 더하는 판 " + d.extra_games,
        "calls waiting " + d.pending + " · made by the server " + d.local_calls + " (taken back from a dropped worker " + d.fallbacks + ") · games the workers add " + d.extra_games)
      : tx("이 서버에는 워커 토큰(WEB5_WORKER_TOKEN)이 없어 워커를 받지 않습니다.", "This server has no worker token (WEB5_WORKER_TOKEN): it takes no workers.");
    $("pc-none").hidden = d.workers.length > 0;
    $("pc-workers").hidden = d.workers.length === 0;
    const body = $("pc-workers").querySelector("tbody");
    body.textContent = "";
    d.workers.forEach(function (w) {
      const tr = document.createElement("tr");
      tr.appendChild(td(w.name, "mono"));
      const state = td("");
      const tag = document.createElement("span");
      tag.className = "tag " + (w.online ? "ok" : "warn");
      tag.textContent = w.online ? tx("연결됨", "connected") : tx("끊김", "gone");
      state.appendChild(tag);
      state.appendChild(document.createTextNode(" " + ago(w.seen_s)));
      tr.appendChild(state);
      tr.appendChild(td(w.busy + " / " + w.slots));
      tr.appendChild(td(String(w.games)));
      tr.appendChild(td(String(w.calls)));
      tr.appendChild(td(w.errors + " · " + w.lost));
      tr.appendChild(td((w.kinds || []).join(", "), "small"));
      tr.appendChild(td((w.version || "-") + " · " + (w.host || "-"), "mono small"));
      tr.appendChild(td(w.last_error ? w.last_error + " (" + ago(Date.now() / 1000 - w.last_error_at) + ")" : "-", "small"));
      body.appendChild(tr);
    });
  }

  function load() {
    return fetch(api("/api/workers"), { headers: window.web5Login.headers() }).then(function (r) {
      $("pc-denied").hidden = r.ok;
      $("pc-body").hidden = !r.ok;
      if (!r.ok) return;
      return r.json().then(function (d) {
        paintServer(d.server);
        paintWorkers(d);
      });
    }).catch(function () { /* the next round tries again */ });
  }

  load();
  setInterval(load, 5000);
})();
