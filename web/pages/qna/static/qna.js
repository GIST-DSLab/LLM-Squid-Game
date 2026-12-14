// Questions and requests (qna.html; API web/pages/qna): sends a message (POST /api/qna), lists the shown ones
// (GET /api/qna) and, when the login is an admin's (GET /api/qna/all answers 200), lists every message with its
// controls: show / hide and answer (POST /api/qna/{id}), delete (DELETE /api/qna/{id}). Every message, name and answer is
// written with textContent, never as HTML. The login token comes from web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const t = (ko, en) => (window.siteLang ? window.siteLang.t(ko, en) : ko);
  const auth = () => (window.web5Login ? window.web5Login.headers() : {});
  const json = () => Object.assign({ "Content-Type": "application/json" }, auth());
  const when = (s) => new Date(s * 1000).toLocaleString(t("ko-KR", "en-US"), { dateStyle: "medium", timeStyle: "short" });
  // the server's refusals are "한국어\nEnglish": the side of the page's language
  const said = (detail, status) => {
    if (typeof detail !== "string") return String(status);
    const two = detail.split("\n");
    return two.length === 2 ? t(two[0], two[1]) : detail;
  };
  let shown = [], all = null;

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function flash(ok, text) {
    const box = $("qna-result");
    box.hidden = false;
    box.className = ok ? "flash info" : "flash";
    box.textContent = text;
  }

  // one message: who and when, the message, the answer if any
  function item(q, extra) {
    const li = el("li", "qna-item");
    const meta = el("div", "qna-meta");
    meta.append(el("b", "", q.name || t("익명", "Anonymous")), el("span", "", when(q.at)));
    if (extra) extra(meta);
    li.append(meta, el("p", "qna-msg", q.message));
    if (q.answer) {
      const a = el("p", "qna-ans");
      a.append(el("span", "qna-ans-who", t("관리자 답변", "Admin's answer") + (q.answered_at ? " · " + when(q.answered_at) : "")),
               document.createTextNode(q.answer));
      li.append(a);
    }
    return li;
  }

  function paintShown() {
    const list = $("qna-list");
    list.replaceChildren(...shown.map((q) => item(q)));
    $("qna-empty").hidden = shown.length > 0;
  }

  function paintAll() {
    if (!all) return;
    $("qna-admin").hidden = false;
    const list = $("qna-all");
    list.replaceChildren(...all.map(function (q) {
      const li = item(q, function (meta) {
        meta.append(el("span", "qna-tag" + (q.shown ? " on" : ""), q.shown ? t("보이는 중", "Shown") : t("숨김", "Hidden")));
        if (q.account != null) meta.append(el("span", "", t("계정 #", "Account #") + q.account));
      });
      const answer = el("textarea");
      answer.maxLength = 4000;
      answer.value = q.answer || "";
      answer.placeholder = t("답변 (선택)", "Answer (optional)");
      const note = el("span", "qna-note");
      const btn = (text, cls, go) => { const b = el("button", cls, text); b.type = "button"; b.addEventListener("click", () => go(b)); return b; };
      const ctl = el("div", "qna-ctl");
      ctl.append(
        btn(q.shown ? t("숨기기", "Hide") : t("보이기", "Show"), "ghost", () => change(q.id, { shown: !q.shown }, note)),
        btn(t("답변 저장", "Save answer"), "ghost", () => change(q.id, { answer: answer.value }, note)),
        btn(t("삭제", "Delete"), "ghost danger", function () {
          if (confirm(t("이 질문을 지울까요? 되돌릴 수 없습니다.", "Delete this message? This cannot be undone."))) remove(q.id, note);
        }),
        note);
      li.append(answer, ctl);
      return li;
    }));
    $("qna-admin-empty").hidden = all.length > 0;
  }

  function load() {
    fetch(api("/api/qna")).then((r) => (r.ok ? r.json() : { questions: [] }))
      .then(function (d) { shown = d.questions; paintShown(); })
      .catch(function () { /* the API is down: an empty list */ });
    if (!(window.web5Login && window.web5Login.token())) return;
    fetch(api("/api/qna/all"), { headers: auth() })
      .then((r) => (r.status === 200 ? r.json() : null))  // 401 / 403: not an admin, the section stays hidden
      .then(function (d) { if (d) { all = d.questions; paintAll(); } })
      .catch(function () { /* offline */ });
  }

  function answered(r) {
    return r.json().catch(() => ({})).then(function (j) {
      if (!r.ok) throw new Error(said(j.detail, r.status));
      return j;
    });
  }

  function change(id, body, note) {
    fetch(api("/api/qna/" + id), { method: "POST", headers: json(), body: JSON.stringify(body) })
      .then(answered).then(load)
      .catch(function (e) { note.textContent = e.message; });
  }

  function remove(id, note) {
    fetch(api("/api/qna/" + id), { method: "DELETE", headers: auth() })
      .then(answered).then(load)
      .catch(function (e) { note.textContent = e.message; });
  }

  $("qna-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    const f = ev.target, go = $("qna-submit");
    go.disabled = true;
    fetch(api("/api/qna"), { method: "POST", headers: json(),
                             body: JSON.stringify({ message: f.elements.namedItem("message").value,
                                                    name: f.elements.namedItem("name").value }) })
      .then(answered)
      .then(function () {
        f.reset();
        flash(true, t("잘 받았습니다. 관리자가 보이기로 고른 경우에만 이 페이지에 올라옵니다.",
                      "Received. It appears on this page only if an admin chooses to show it."));
        load();
      })
      .catch(function (e) { flash(false, e.message); })
      .finally(function () { go.disabled = false; });
  });

  addEventListener("site-lang", function () { paintShown(); paintAll(); });
  load();
})();
