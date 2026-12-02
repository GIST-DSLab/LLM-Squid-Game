// My records (mine.html): GET /api/mine for the logged-in Owner's models, POST /api/registered-models to register one
// (web/pages/mine). The login token comes from web/shared/login.js (window.web5Login.headers()).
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

  function paint(data) {
    $("mine-who").textContent = "@" + data.account.login;
    const body = $("mine-models").querySelector("tbody");
    body.innerHTML = "";
    data.models.forEach(function (m) {
      const tr = document.createElement("tr");
      tr.append(cell(m.name), cell(m.model, "mono"), cell(m.base_url, "mono small"), cell(m.reasoning_effort || "—"),
                cell(m.has_key ? (ko() ? "있음" : "set") : "—"), cell(when(m.registered_at)));
      body.appendChild(tr);
    });
    $("mine-models").hidden = !data.models.length;
    $("mine-none").hidden = !!data.models.length;
  }

  function load() {
    return fetch(api("/api/mine"), { headers: window.web5Login.headers() }).then(function (r) {
      const out = r.status === 200;
      $("mine-login").hidden = out;
      $("mine-body").hidden = !out;
      return out ? r.json().then(paint) : null;
    });
  }

  function say(ok, text) {
    const box = $("mine-result");
    box.hidden = false;
    box.className = ok ? "flash info" : "flash";
    box.textContent = text;
  }

  document.addEventListener("DOMContentLoaded", function () {
    load().catch(function () { $("mine-login").hidden = false; });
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
