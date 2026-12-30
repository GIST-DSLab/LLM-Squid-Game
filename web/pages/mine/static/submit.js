// Submit a model (submit.html): GET /api/mine for the logged-in Owner's models, requests and request limits,
// POST /api/registered-models to register one, POST /api/crafted-agents to make one on the site from a base model and
// instructions (GET /api/crafted-agents/seats lists the base models), and POST /api/evaluations to ask for a lineup's games (a refusal says why and from when: next_at). The requests are
// followed on mine.html. ?model=<id> picks that model (my records' model table links here). The login token comes from
// web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const ko = () => document.documentElement.getAttribute("data-site-lang") !== "en";
  const when = (t) => new Date(t * 1000).toLocaleString(ko() ? "ko-KR" : "en-US");
  const word = (pair, key) => (pair ? pair[ko() ? 0 : 1] : key);
  const LINEUPS = {
    control: ["통제 에이전트 셋과 (내 모델 ×1)", "With three control agents (my model ×1)"],
    self: ["자기 복제본 (내 모델 ×4)", "Self-play (my model ×4)"], low: ["레벨 1", "Level 1"],
    medium: ["레벨 2", "Level 2"], high: ["레벨 3", "Level 3"],
  };  // a level's opponents are the server's pick and are not shown here
  const json = () => Object.assign({ "Content-Type": "application/json" }, window.web5Login.headers());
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
  }

  // the request limits now (GET /api/mine limits): uses left in the 12-hour window, and if a request of that kind would
  // be refused now, why and from when it can be asked for (next_at)
  function paintLimits(limits) {
    const box = $("sub-limits");
    box.innerHTML = "";
    [["self", ["자기 복제본", "Self-play"]], ["difficulty", ["통제 에이전트 · 레벨", "Control agents or level"]]].forEach(function (k) {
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
    sel.closest("label").style.display = data.models.length > 1 ? "" : "none";  // one model: nothing to pick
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

  function craft(ev) {
    ev.preventDefault();
    const el = ev.target.elements;
    const body = { name: el.name.value, seat: el.seat.value, instructions: el.instructions.value, consent: el.consent.checked };
    $("craft-submit").disabled = true;
    fetch(api("/api/crafted-agents"), { method: "POST", headers: json(), body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (!res.ok) {
          flash("craft-result", false, (ko() ? "만들지 못했습니다: " : "Not made: ") + (res.j.detail || "?"));
          return null;
        }
        flash("craft-result", true, ko() ? "만들었습니다. 아레나에서 Human-AI로 함께 플레이하거나, 아래에서 평가를 신청하세요." : "Made. Play Human-AI with it in the arena, or ask for an evaluation below.",
              ["arena.html", ko() ? "아레나로 →" : "To the arena →"]);
        ev.target.reset();
        $("craft-count").textContent = "0 / 2000";
        return load(res.j.id);
      })
      .catch(function () { flash("craft-result", false, ko() ? "서버에 닿지 못했습니다." : "Could not reach the server."); })
      .finally(function () { $("craft-submit").disabled = false; });
  }

  document.addEventListener("DOMContentLoaded", function () {
    const pick = new URLSearchParams(location.search).get("model");
    load(pick).catch(function () { $("sub-login").hidden = false; });
    $("sub-form").addEventListener("submit", register);
    $("craft-form").addEventListener("submit", craft);
    $("craft-form").elements.instructions.addEventListener("input", function (ev) { $("craft-count").textContent = ev.target.value.length + " / 2000"; });
    fetch(api("/api/crafted-agents/seats"), { headers: window.web5Login.headers() }).then(function (r) { return r.json(); }).then(function (d) {
      $("craft-seat").innerHTML = (d.seats || []).map(function (x) {  // a locked one shows the level it opens at
        return '<option value="' + x.seat + '"' + (x.locked ? " disabled" : "") + ">" + x.model +
          (x.locked ? (ko() ? " · 🔒 레벨 " + x.level + "부터" : " · 🔒 from level " + x.level) : "") + "</option>";
      }).join("");
      const open = (d.seats || []).find(function (x) { return !x.locked; });
      if (open) $("craft-seat").value = open.seat;
    }).catch(function () { /* the form says the seat is missing on submit */ });
    $("sub-model").addEventListener("change", paintLineups);
    $("sub-go").addEventListener("click", ask);
  });
})();
