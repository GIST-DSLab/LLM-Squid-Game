// Game proposals (propose.html; API web/pages/proposals): sends a proposal (POST /api/proposals), lists the shown ones
// with their like counts (GET /api/proposals) and likes or unlikes one for a logged-in account
// (POST /api/proposals/{id}/like). When the login is an admin's the list also holds the hidden ones (each row then
// carries ``shown``), with hide / show (POST /api/proposals/{id}) and delete (DELETE /api/proposals/{id}). Every title,
// description and name is written with textContent, never as HTML; a link becomes an <a> only when it is an http(s)
// address. The login token comes from web/shared/login.js (window.web5Login.headers()).
(function () {
  const api = (path) => (window.WEB5_API || "") + path;
  const $ = (id) => document.getElementById(id);
  const t = (ko, en) => (window.siteLang ? window.siteLang.t(ko, en) : ko);
  const auth = () => (window.web5Login ? window.web5Login.headers() : {});
  const json = () => Object.assign({ "Content-Type": "application/json" }, auth());
  const loggedIn = () => !!(window.web5Login && window.web5Login.token());
  const when = (s) => new Date(s * 1000).toLocaleString(t("ko-KR", "en-US"), { dateStyle: "medium", timeStyle: "short" });
  // the server's refusals are "한국어\nEnglish": the side of the page's language
  const said = (detail, status) => {
    if (typeof detail !== "string") return String(status);
    const two = detail.split("\n");
    return two.length === 2 ? t(two[0], two[1]) : detail;
  };
  let proposals = [];

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function flash(ok, text) {
    const box = $("pp-result");
    box.hidden = false;
    box.className = ok ? "flash info" : "flash";
    box.textContent = text;
  }

  function answered(r) {
    return r.json().catch(() => ({})).then(function (j) {
      if (!r.ok) throw new Error(said(j.detail, r.status));
      return j;
    });
  }

  // one proposal: the like button with its count, then the title, who and when, the description and the link
  function item(p) {
    const li = el("li", "pp-item" + (p.shown === false ? " pp-hidden" : ""));
    const note = el("span", "pp-note");
    const like = el("button", "pp-like");
    like.type = "button";
    like.setAttribute("aria-pressed", String(p.liked));
    like.setAttribute("aria-label", t("좋아요", "Like") + " " + p.likes);
    like.append(el("span", "pp-heart", p.liked ? "♥" : "♡"), el("span", "pp-count", String(p.likes)));
    like.addEventListener("click", function () {
      if (!loggedIn()) { note.textContent = t("좋아요는 로그인한 뒤 누를 수 있습니다.", "Log in to like a proposal."); return; }
      like.disabled = true;
      fetch(api("/api/proposals/" + p.id + "/like"), { method: "POST", headers: json(), body: JSON.stringify({ liked: !p.liked }) })
        .then(answered).then(load)
        .catch(function (e) { note.textContent = e.message; like.disabled = false; });
    });

    const body = el("div", "pp-body");
    const meta = el("div", "pp-meta");
    meta.append(el("b", "", p.name || t("익명", "Anonymous")), el("span", "", when(p.at)));
    if (p.shown === false) meta.append(el("span", "pp-tag", t("숨김", "Hidden")));
    if (p.account != null) meta.append(el("span", "", t("계정 #", "Account #") + p.account));
    body.append(el("h3", "pp-title", p.title), meta, el("p", "pp-msg", p.message));
    if (/^https?:\/\/\S+$/.test(p.link || "")) {
      const a = el("a", "pp-link", p.link);
      a.href = p.link;
      a.target = "_blank";
      a.rel = "noopener nofollow ugc";
      body.append(a);
    }
    if (p.shown != null) {  // an admin's row
      const btn = (text, cls, go) => { const b = el("button", cls, text); b.type = "button"; b.addEventListener("click", go); return b; };
      const ctl = el("div", "pp-ctl");
      ctl.append(
        btn(p.shown ? t("숨기기", "Hide") : t("보이기", "Show"), "ghost", function () {
          fetch(api("/api/proposals/" + p.id), { method: "POST", headers: json(), body: JSON.stringify({ shown: !p.shown }) })
            .then(answered).then(load)
            .catch(function (e) { note.textContent = e.message; });
        }),
        btn(t("삭제", "Delete"), "ghost danger", function () {
          if (!confirm(t("이 제안을 지울까요? 좋아요도 함께 지워지고 되돌릴 수 없습니다.",
                         "Delete this proposal? Its likes go with it and this cannot be undone."))) return;
          fetch(api("/api/proposals/" + p.id), { method: "DELETE", headers: auth() })
            .then(answered).then(load)
            .catch(function (e) { note.textContent = e.message; });
        }));
      body.append(ctl);
    }
    body.append(note);
    li.append(like, body);
    return li;
  }

  function paint() {
    $("pp-list").replaceChildren(...proposals.map(item));
    $("pp-empty").hidden = proposals.length > 0;
  }

  function load() {
    return fetch(api("/api/proposals"), { headers: auth() }).then((r) => (r.ok ? r.json() : { proposals: [] }))
      .then(function (d) { proposals = d.proposals; paint(); })
      .catch(function () { /* the API is down: the list stays as it is */ });
  }

  $("pp-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    const f = ev.target, go = $("pp-submit"), of = (n) => f.elements.namedItem(n).value;
    go.disabled = true;
    fetch(api("/api/proposals"), { method: "POST", headers: json(),
                                   body: JSON.stringify({ title: of("title"), message: of("message"), link: of("link"), name: of("name") }) })
      .then(answered)
      .then(function () {
        f.reset();
        flash(true, t("올렸습니다. 아래 목록에서 볼 수 있습니다.", "Posted. It is in the list below."));
        return load();
      })
      .catch(function (e) { flash(false, e.message); })
      .finally(function () { go.disabled = false; });
  });

  addEventListener("site-lang", paint);
  load();
})();
