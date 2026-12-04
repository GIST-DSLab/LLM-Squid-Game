// Submit a model (submit.html): GET /api/mine for the logged-in Owner's models, requests and request limits,
// POST /api/registered-models to register one, GET /api/difficulties for each difficulty's opponents and POST
// /api/evaluations to ask for a lineup's ten games (a refusal says why and from when: next_at). The requests are
// followed on mine.html. ?model=<id> picks that model (my records' model table links here). The login token comes from
// web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const ko = () => document.documentElement.getAttribute("data-site-lang") !== "en";
  const when = (t) => new Date(t * 1000).toLocaleString(ko() ? "ko-KR" : "en-US");
  const word = (pair, key) => (pair ? pair[ko() ? 0 : 1] : key);
  const LINEUPS = {
    self: ["자기 복제본 (내 모델 ×4)", "Self-play (my model ×4)"], low: ["난이도 low", "Difficulty low"],
    medium: ["난이도 medium", "Difficulty medium"], high: ["난이도 high", "Difficulty high"],
  };
  const json = () => Object.assign({ "Content-Type": "application/json" }, window.web5Login.headers());
  let opponents = {};
  let last = null;

  function flash(id, ok, text, link) {
    const box = $(id);
    box.hidden = false;
    box.className = ok ? "flash info" : "flash";
    box.textContent = text;
    if (link) {
      const a = document.createElement("a");
      a.href = link[0];
      a.textContent = link[1];
      box.append(" ", a);
    }
  }

  // a lineup already asked for (queued, running or done) cannot be asked for again; a stopped one can
  function taken(modelId, lineup) {
    return (last ? last.evaluations : []).some(function (e) {
      return e.model_id === modelId && e.lineup === lineup && e.state !== "failed" && e.state !== "cancelled";
    });
  }

  function paintLineups() {
    const id = Number($("sub-model").value);
    Array.from($("sub-lineup").options).forEach(function (o) {
      o.textContent = word(LINEUPS[o.value], o.value) + (taken(id, o.value) ? (ko() ? " · 신청함" : " · asked") : "");
      o.disabled = taken(id, o.value);
    });
    const free = Array.from($("sub-lineup").options).find(function (o) { return !o.disabled; });
    if ($("sub-lineup").selectedOptions[0].disabled && free) $("sub-lineup").value = free.value;
    $("sub-go").disabled = !free;
    paintOpponents();
  }

  // the picked difficulty's three opponents (GET /api/difficulties): each one's company logo and name
  function paintOpponents() {
    const box = $("sub-opponents");
    box.innerHTML = "";
    const list = opponents[$("sub-lineup").value];
    if (!list) return;
    box.appendChild(document.createTextNode(ko() ? "상대: " : "Opponents: "));
    list.forEach(function (s) {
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

  // the request limits now (GET /api/mine limits): uses left in the 12-hour window, and if a request of that kind would
  // be refused now, why and from when it can be asked for (next_at)
  function paintLimits(limits) {
    const box = $("sub-limits");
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

  function paint(data, pick) {
    last = data;
    $("sub-who").textContent = data.account.name || "@" + data.account.login;
    const sel = $("sub-model");
    const keep = pick || sel.value;
    sel.innerHTML = "";
    data.models.slice().reverse().forEach(function (m) {
      const o = document.createElement("option");
      o.value = m.id;
      o.textContent = m.name + " · " + m.model;
      sel.appendChild(o);
    });
    if (keep && data.models.some(function (m) { return String(m.id) === String(keep); })) sel.value = String(keep);
    $("sub-pick").hidden = !data.models.length;
    $("sub-nomodel").hidden = !!data.models.length;
    paintLimits(data.limits || {});
    if (data.models.length) paintLineups();
  }

  function load(pick) {
    return fetch(api("/api/mine"), { headers: window.web5Login.headers() }).then(function (r) {
      const ok = r.status === 200;
      $("sub-login").hidden = ok;
      $("sub-body").hidden = !ok;
      return ok ? r.json().then(function (data) { paint(data, pick); }) : null;
    });
  }

  function register(ev) {
    ev.preventDefault();
    const f = ev.target, el = f.elements;  // not f.name: a form's own name
    const body = {
      name: el.name.value, model: el.model.value, base_url: el.base_url.value, api_key: el.api_key.value,
      reasoning_effort: el.reasoning_effort.value, consent: el.consent.checked,
    };
    $("sub-submit").disabled = true;
    flash("sub-result", true, ko() ? "확인 호출을 보내는 중…" : "Sending the check call…");
    fetch(api("/api/registered-models"), { method: "POST", headers: json(), body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (!res.ok) {
          flash("sub-result", false, (ko() ? "등록하지 못했습니다: " : "Not registered: ") + (res.j.detail || "?"));
          return null;
        }
        flash("sub-result", true, (ko() ? "등록했습니다. 확인 호출의 completion_tokens = " : "Registered. The check call's completion_tokens = ")
          + res.j.check.completion_tokens + (ko() ? ". 이제 아래에서 평가를 신청하세요." : ". Now ask for an evaluation below."));
        f.reset();
        return load(res.j.id).then(function () { $("sub-ask").scrollIntoView({ behavior: "smooth", block: "start" }); });
      })
      .catch(function () { flash("sub-result", false, ko() ? "서버에 닿지 못했습니다." : "Could not reach the server."); })
      .finally(function () { $("sub-submit").disabled = false; });
  }

  function ask() {
    const modelId = Number($("sub-model").value), lineup = $("sub-lineup").value;
    $("sub-go").disabled = true;
    fetch(api("/api/evaluations"), { method: "POST", headers: json(), body: JSON.stringify({ model_id: modelId, lineup: lineup }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (res.ok) {
          flash("sub-ask-result", true, (ko() ? "신청했습니다. 대기 순번 " : "Asked. Place in the queue: ") + (res.j.position || "—") + ".",
                ["mine.html", ko() ? "내 기록에서 진행 보기 →" : "Follow it in my records →"]);
        } else {
          flash("sub-ask-result", false, (ko() ? "신청하지 못했습니다: " : "Not asked: ") + (res.j.detail || "?")
            + (res.j.next_at ? (ko() ? " · 다음 신청 가능: " : " · next: ") + when(res.j.next_at) : ""));
        }
        return load();
      })
      .catch(function () { flash("sub-ask-result", false, ko() ? "서버에 닿지 못했습니다." : "Could not reach the server."); })
      .finally(function () { if (last && last.models.length) paintLineups(); });
  }

  document.addEventListener("DOMContentLoaded", function () {
    const pick = new URLSearchParams(location.search).get("model");
    load(pick).catch(function () { $("sub-login").hidden = false; });
    fetch(api("/api/difficulties"))
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { opponents = j; paintOpponents(); })
      .catch(function () { /* the preview stays empty */ });
    $("sub-form").addEventListener("submit", register);
    $("sub-model").addEventListener("change", paintLineups);
    $("sub-lineup").addEventListener("change", paintOpponents);
    $("sub-go").addEventListener("click", ask);
  });
})();
