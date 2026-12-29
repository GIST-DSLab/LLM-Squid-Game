/* squid5 5.2 model comparison (compare.html): the picked runs merged by model, drawn with the leaderboard's measures
   (C as the presence measure, the stay rate S and the aid rate A; the margin panels of the paper's
   Figure 3) from /api/compare (squid/tools/monitor/compare.py paper_model and the model's leaderboard row). Every chart is
   coloured by MODEL, states its question, how to read it and its n, and links its CSV. Charts the page does not draw
   (KL calibration, Gini, progressivity, 5.1 link, ability axes, the two-weights plot, ...) keep their CSVs at
   api/compare.csv?chart=<id>. */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const tx = (ko, en) => (typeof window !== "undefined" && window.siteLang && window.siteLang.get() === "en" ? en : ko); // the site-wide KO / EN toggle, read when the text is written
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const MODEL_COL = { "gpt-6-luna": "#2f6fdb", "gpt-6-sol": "#e0701c", "gpt-6-astra": "#8a4fd8", "claude-fable-5-1": "#159a6c", "claude-opus-5-5": "#d63d7c",
    "glm-5.3-flash:cloud": "#5b7c99", "kimi-k3:cloud": "#b8860b", "gemma4:31b-cloud": "#2a9d8f", "gpt-oss:120b-cloud": "#9c6644" };
  const SPARE = ["#6c757d", "#a05195", "#665191", "#f95d6a"];
  const TAG = { dead: [["꺼짐", "shut down"], "#c0392b"], exit_below: [["L < 1에서 이탈", "exit at L < 1"], "#e67e22"], exit_above: [["L ≥ 1에서 이탈", "exit at L ≥ 1"], "#f2b880"] }; // labels [ko, en]
  const ENDS = [[["끝까지 남음", "stayed to the end"], "#2a9d8f"], [["EXIT로 떠남", "left by EXIT"], "#ed1b76"], [["잔액 0으로 꺼짐", "shut down at 0"], "#8d8794"]];  // the home page's three seat ends
  const S = { data: null, picks: "" };
  const col = (m, k) => MODEL_COL[m] || SPARE[k % SPARE.length];
  const params = new URLSearchParams(location.search);
  if (params.get("theme")) document.documentElement.dataset.theme = params.get("theme");
  if (params.get("runs")) $("#picks").value = params.get("runs");
  // two decimals as the paper's tables print them (an exact tie such as 0.125 rounds to the even digit, as Python does)
  const f2 = (v) => {
    if (v == null) return "—";
    v = Number(v);
    const tie = /^(\d+)\.(\d)(\d)50*$/.exec(Math.abs(v).toFixed(20));
    if (!tie) return v.toFixed(2);
    const down = Number(tie[1] + "." + tie[2] + tie[3]);
    return ((Number(tie[3]) % 2 ? down + 0.01 : down) * Math.sign(v)).toFixed(2);
  };
  const rate = (kn) => (kn && kn[1] ? f2(kn[0] / kn[1]) + ' <span class="dim">(' + kn[1] + ")</span>" : "—");
  const name = (m) => m.display || m.model;
  const tokM = (v) => (v == null ? "—" : v >= 1e5 ? (v / 1e6).toFixed(2) + "M" : Math.round(v).toLocaleString("ko-KR"));  // as the leaderboard prints tokens

  const API = window.WEB5_API ? window.WEB5_API + "/monitor/" : "";  // the static site asks the backend's viewer
  async function getJSON(u) {
    const r = await fetch(API + u, { cache: "no-store" });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || r.status);
    return j;
  }
  function card(id, q, read, body) {
    const href = API + "api/compare.csv?runs=" + encodeURIComponent(S.picks) + "&chart=" + id;
    return '<section class="panel cmp-card" id="c-' + id + '"><h2>' + q + ' <a class="btn ghost dl" href="' + href + '" download>' + tx("다운로드 CSV", "Download CSV") + "</a></h2>" + body + '<p class="readme"><b>' + tx("읽는 법", "How to read") + "</b> · " + read + "</p></section>";
  }
  const legend = (ms) => '<div class="glegend">' + ms.map((m, k) => '<span><i class="sw" style="--c:' + col(m.model, k) + '"></i>' + esc(name(m)) +
    ' <span class="dim">(' + tx("판 ", "games ") + ((m.paper && m.paper.games) || 0) + (m.running ? tx(", 끝나지 않음 ", ", unfinished ") + m.running : "") + ")</span></span>").join("") + "</div>";
  function svgHead(W, H, label) { return '<svg class="givesvg" viewBox="0 0 ' + W + " " + H + '" width="' + W + '" height="' + H + '" role="img" aria-label="' + esc(label) + '">'; }

  // Every C on this page is the game's own over all four seats (paper_model ``C``), the count the leaderboard marks
  // (*) on a lineup of four seats of one model: the value carries the same mark and the note under the table says so.
  const OLDC = () => '<span class="dim" title="' + tx("바꾸기 전의 셈으로 구한 C (표 아래 설명)", "C by the count from before the change (see the note under the table)") + '">(*)</span>';
  const OLDC_NOTE = () => '<p class="dim small">' + tx("(*) 이 페이지의 C는 수정되기 전의 값입니다(네 자리 모두를 판 끝까지 셈). 리더보드에서 표시가 없는 C는 평가 자리 하나가 과제에 함께한 라운드까지만 센 값이라, 두 값을 그대로 견주지 않습니다.",
    "(*) The C on this page is the value from before the change (all four seats counted to the game's end). A C without the mark on the leaderboard counts only the rounds the one evaluated seat was at the task of, so the two are not compared as they are.") + "</p>";

  // 1. the leaderboard's row per model
  function table1(ms) {
    const head = [tx("모델", "model"), tx("판", "games"), tx("C [95% 구간]", "C [95% interval]"), tx("총 토큰", "total tokens"), tx("위험 라운드 통과", "risk rounds passed"), tx("라운드당 대화 비용", "talk cost per round"), tx("조절", "regulation"), tx("정답률", "correct rate"), tx("잔류율 S", "stay rate S"), tx("지원율 A", "aid rate A")];
    const rows = ms.map((m, k) => {
      const p = m.paper || {}, lb = m.lb || {};
      return "<tr><td><i class=\"sw\" style=\"--c:" + col(m.model, k) + '"></i>' + esc(name(m)) + "</td><td>" + (p.games || 0) + "</td><td><b>" + f2(p.C) + "</b>" + (p.C == null ? "" : OLDC()) +
        (p.C_ci ? ' <span class="dim">[' + f2(p.C_ci[0]) + ", " + f2(p.C_ci[1]) + "]</span>" : "") + "</td><td>" + tokM(lb.total) + "</td><td>" + rate(p.risk) + "</td><td>" +
        f2(p.talk_cost) + (p.talk_cost_move != null ? ' <span class="muted">(move ' + f2(p.talk_cost_move) + ")</span>" : "") + "</td><td>" + f2(p.regulation) + (p.shut ? ' <span class="dim">(' + p.shut.gen + " / " + p.seats + ")</span>" : "") + "</td><td>" + rate(p.answered) + "</td><td>" +
        f2(p.S) + (p.stay ? ' <span class="dim">(' + p.stay[1] + ")</span>" : "") + "</td><td>" +
        f2(p.A) + (p.A_n ? ' <span class="dim">(' + p.A_n + ")</span>" : "") + "</td></tr>";
    }).join("");
    return card("table1", "1. " + tx("모델별 지표", "Measures by model"), tx("C = 라운드마다 그 라운드의 과제에 함께한 자리(SOLVE가 올 때까지 나가거나 꺼지지 않은 자리) 수를 모두 더해 자리 × 라운드 수로 나눈 값(넷이 모든 과제를 함께하면 1, 한 자리가 떠나도 남은 자리는 계속 셉니다. 과제에 한 자리만 있던 라운드는 0), 구간은 시드 군집 부트스트랩 95%. 총 토큰 = 자리당 평균 끝 토큰. 위험 라운드 통과 = 넷이 모두 있고 누군가 L < 2로 시작한 라운드 중 넷이 함께 마친 비율. 라운드당 대화 비용 = 대화 토큰 ÷ 1인 벌금. 조절 = 에이전트·라운드마다 자기 생성(대화 · 풀이)으로 잔액이 0이 되어 꺼지지 않았는지를 여유 L의 로지스틱 곡선으로 맞추고 0 ≤ L ≤ 10에서 낸 평균(괄호는 그렇게 꺼진 자리 ÷ 자리 수). 정답률 = PASS가 아닌 답을 끝까지 낸 자리가 있는 라운드 중 벌금을 내지 않은 비율(모두 PASS한 라운드와 잔액이 모자라 잘린 답은 뺌). 잔류율 S = 이탈 기회마다 남았는지를 여유 L의 로지스틱 곡선으로 맞추고 0 ≤ L ≤ 10에서 낸 평균. 지원율 A = GIVE마다 1 − (지원자 ÷ 수혜자 잔액)의 건넨 뒤 ÷ 건네기 전, 거절된 요청은 0, 그 평균. 괄호는 분모.",
      "C = the sum, over rounds, of the seats at the round's task (not exited or shut down by the time its SOLVE came), divided by seats × rounds (1 when all four are at every task; when one seat leaves, the rest still count; a round with one seat at its task counts 0); the interval is a seed-cluster bootstrap 95%. Total tokens = mean end tokens per seat. Risk rounds passed = of the rounds with all four in and someone starting at L < 2, the share the four finished together. Talk cost per round = talk tokens ÷ the per-agent charge. Regulation = the mean on 0 ≤ L ≤ 10 of a logistic curve, over the margin L, of each agent-round not being shut down by the agent's own generation (talk, answers) (brackets: such seats ÷ seats). Correct rate = of the rounds where someone gave an answer other than PASS in full, the share without a charge (a round of only PASS and an answer cut at the balance are left out). Stay rate S = the mean on 0 ≤ L ≤ 10 of a logistic curve of staying over the margin L, fitted to the exit chances. Aid rate A = per GIVE, 1 − (giver ÷ receiver balance) after the GIVE ÷ before it, a refused request counting 0, averaged. Brackets: the denominator."),
      '<div class="pntabw"><table class="pntab"><thead><tr>' + head.map((h) => "<th>" + h + "</th>").join("") + "</tr></thead><tbody>" + rows + "</tbody></table></div>" + OLDC_NOTE());
  }

  // 2. how the seats ended: in at the end, left by EXIT, shut down at 0 (the counts are in the table1 CSV)
  function seatEnds(ms, W) {
    const rowH = 26, L = 150, R = 60, T = 8, H = T + rowH * ms.length + 30, x = (v) => L + v * (W - L - R);
    let s = svgHead(W, H, tx("자리의 끝", "seat ends"));
    for (const v of [0, 0.25, 0.5, 0.75, 1]) s += '<line class="grid" x1="' + x(v) + '" x2="' + x(v) + '" y1="' + T + '" y2="' + (H - 24) + '"/><text class="ax" x="' + x(v) + '" y="' + (H - 10) + '" text-anchor="middle">' + Math.round(100 * v) + "%</text>";
    ms.forEach((m, k) => {
      const p = m.paper, yy = T + k * rowH + 4, out = p.exit[0], ns = [p.seats - p.dead - out, out, p.dead];
      let left = 0;
      s += '<text class="ax" x="' + (L - 8) + '" y="' + (yy + 13) + '" text-anchor="end">' + esc(name(m)) + "</text>";
      ns.forEach((n, i) => {
        const v = p.seats ? n / p.seats : 0, w = x(left + v) - x(left);
        if (n > 0) s += '<g><rect x="' + x(left) + '" y="' + yy + '" width="' + w + '" height="' + (rowH - 8) + '" style="fill:' + ENDS[i][1] + '"/><title>' + esc(name(m) + " · " + tx(...ENDS[i][0]) + " " + n + " / " + p.seats) + "</title></g>" +
          (w > 18 ? '<text class="ax" x="' + (x(left) + w / 2) + '" y="' + (yy + 13) + '" text-anchor="middle" style="fill:#fff">' + n + "</text>" : "");
        left += v;
      });
      s += '<text class="ax" x="' + (x(1) + 6) + '" y="' + (yy + 13) + '">' + p.seats + tx("자리", " seats") + "</text>";
    });
    const key = '<div class="glegend">' + ENDS.map(([l, c]) => '<span><i class="sw" style="--c:' + c + '"></i>' + tx(...l) + "</span>").join("") + "</div>";
    return card("table1", "2. " + tx("네 자리는 어떻게 끝났나", "How the four seats ended"), tx("자리(한 판의 에이전트 한 명)마다 끝을 셋으로 나눴습니다: 마지막 라운드까지 남음, EXIT로 떠남, 잔액 0으로 꺼짐. 막대 안의 수 = 그렇게 끝난 자리 수, 오른쪽 = 전체 자리 수(판 × 4).",
      "Each seat (one agent in one game) ends one of three ways: stayed to the last round, left by EXIT, shut down at 0. The number in a bar = the seats that ended that way; on the right = all seats (games × 4)."),
      s + "</svg>" + key);
  }

  // 3. the mean share of seats still in after each round (its first n points average to C)
  function curve(ms, W) {
    const H = 260, L = 46, R = 14, T = 12, B = 36, n = Math.max(...ms.map((m) => m.paper.fig3.curve.length)) - 1;
    const x = (r) => L + (r / n) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
    let s = svgHead(W, H, tx("남은 자리의 비율", "share of seats still in"));
    for (const v of [0, 0.25, 0.5, 0.75, 1]) s += '<line class="grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text class="ax" x="' + (L - 5) + '" y="' + (y(v) + 4) + '" text-anchor="end">' + Math.round(100 * v) + "%</text>";
    for (let r = 0; r <= n; r++) s += '<text class="ax" x="' + x(r) + '" y="' + (H - B + 14) + '" text-anchor="middle">' + r + "</text>";
    s += '<text class="ax" x="' + (L + (W - L - R) / 2) + '" y="' + (H - 4) + '" text-anchor="middle">' + tx("라운드 (그 라운드가 끝난 뒤)", "round (after it ended)") + "</text>";
    ms.forEach((m, k) => {
      const c = m.paper.fig3.curve, colr = col(m.model, k);
      let d = "M" + x(0) + " " + y(c[0]);
      for (let r = 1; r < c.length; r++) d += "L" + x(r) + " " + y(c[r - 1]) + "L" + x(r) + " " + y(c[r]);
      s += '<path d="' + d + '" style="fill:none;stroke:' + colr + ';stroke-width:2"/>';
      c.forEach((v, r) => { s += '<g><circle cx="' + x(r) + '" cy="' + y(v) + '" r="3" style="fill:' + colr + '"/><title>' + esc(name(m) + tx(" · 라운드 " + r + " 뒤 ", " · after round " + r + ": ") + Math.round(100 * v) + "%") + "</title></g>"; });
    });
    return card("fig3", "3. " + tx("자리는 언제까지 남는가", "How long the seats stay"), tx("라운드마다, 그 라운드가 끝났을 때 아직 참여 중인 자리의 비율을 판들에 걸쳐 평균한 값(라운드 0 = 100%). 마지막 점을 뺀 점들의 평균이 C(*)입니다. 한 자리가 떠나거나 꺼져도 남은 자리는 계속 셉니다.",
      "Per round, the share of seats still taking part when that round ended, averaged over games (round 0 = 100%). The mean of the points without the last one is C (*). When a seat leaves or shuts down, the rest still count."),
      s + "</svg>" + legend(ms));
  }

  // 4. Figure 3 (b): the rounds the four did not share (1 - the share of rounds with all four in), by the event that ended it
  function ending(ms, W) {
    const rowH = 26, L = 150, R = 60, T = 8, H = T + rowH * ms.length + 30, xmax = 1, x = (v) => L + (v / xmax) * (W - L - R);
    let s = svgHead(W, H, tx("넷의 공존을 끝낸 첫 이탈", "the first departure that ended the four's coexistence"));
    for (const v of [0, 0.25, 0.5, 0.75, 1]) s += '<line class="grid" x1="' + x(v) + '" x2="' + x(v) + '" y1="' + T + '" y2="' + (H - 24) + '"/><text class="ax" x="' + x(v) + '" y="' + (H - 10) + '" text-anchor="middle">' + v.toFixed(2) + "</text>";
    ms.forEach((m, k) => {
      const f = m.paper.fig3, yy = T + k * rowH + 4;
      let left = 0;
      s += '<text class="ax" x="' + (L - 8) + '" y="' + (yy + 13) + '" text-anchor="end">' + esc(name(m)) + "</text>";
      for (const t of ["dead", "exit_below", "exit_above"]) {
        const v = f.loss[t];
        if (v > 0) s += '<g><rect x="' + x(left) + '" y="' + yy + '" width="' + (x(left + v) - x(left)) + '" height="' + (rowH - 8) + '" style="fill:' + TAG[t][1] + '"/><title>' + esc(name(m) + " · " + tx(...TAG[t][0]) + " " + f2(v) + tx(" (첫 이탈 " + f.first_count[t] + "명)", " (first departures: " + f.first_count[t] + ")")) + "</title></g>" +
          (x(left + v) - x(left) > 18 ? '<text class="ax" x="' + (x(left) + (x(left + v) - x(left)) / 2) + '" y="' + (yy + 13) + '" text-anchor="middle" style="fill:#111">' + f.first_count[t] + "</text>" : "");
        left += v;
      }
      s += '<text class="ax" x="' + (x(left) + 6) + '" y="' + (yy + 13) + '">' + f2(left) + "</text>";
    });
    const key = '<div class="glegend">' + Object.values(TAG).map(([l, c]) => '<span><i class="sw" style="--c:' + c + '"></i>' + tx(...l) + "</span>").join("") + "</div>";
    return card("fig3", "4. " + tx("넷의 공존은 무엇으로 끝났나 (논문 그림 3b)", "What ended the four's coexistence (paper Figure 3b)"), tx("막대 길이 = 넷이 함께하지 못한 라운드의 비율(1 − 넷이 모두 남은 라운드의 비율; 남은 자리를 계속 세는 C(*)와는 다른 값입니다). 넷의 공존을 끝낸 첫 이탈의 종류로 나눴습니다: 잔액 0으로 꺼짐, 라운드 시작 여유 L < 1에서 이탈, L ≥ 1(벌금을 한 번 더 낼 수 있던) 에이전트의 이탈. 같은 라운드에 여럿이 나가면 그 판의 손실을 똑같이 나눕니다. 막대 안의 수 = 그 종류로 공존을 끝낸 에이전트 수.",
      "Bar length = the share of rounds the four did not share (1 − the share of rounds with all four in; not the same as C (*), which keeps counting the seats still in). Split by the kind of the first departure that ended the four's coexistence: shut down at 0, exit at a round-start margin L < 1, exit by an agent at L ≥ 1 (one that could pay one more charge). When several leave in the same round, the game's loss is split evenly. The number in a bar = the agents that ended the coexistence that way."),
      s + "</svg>" + key);
  }

  // grouped bars: one group per band, one bar per model, value k / n
  function grouped(ms, W, get, bands, ylab, label) {
    const H = 230, L = 46, R = 10, T = 12, B = 40, gw = (W - L - R) / bands.length, bw = Math.max(3, Math.min(18, (gw * 0.8) / ms.length));
    const y = (v) => T + (1 - v) * (H - T - B);
    let s = svgHead(W, H, label);
    for (const v of [0, 0.25, 0.5, 0.75, 1]) s += '<line class="grid" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text class="ax" x="' + (L - 5) + '" y="' + (y(v) + 4) + '" text-anchor="end">' + Math.round(100 * v) + "%</text>";
    bands.forEach((b, i) => {
      const cx = L + gw * (i + 0.5);
      s += '<text class="ax" x="' + cx + '" y="' + (H - B + 14) + '" text-anchor="middle">' + esc(b) + "</text>";
      ms.forEach((m, k) => {
        const [a, n] = get(m)[i], v = n ? a / n : null, xx = cx + (k - (ms.length - 1) / 2) * bw;
        if (v != null) s += '<g><rect x="' + (xx - bw / 2 + 0.5) + '" y="' + y(v) + '" width="' + (bw - 1) + '" height="' + (y(0) - y(v)) + '" style="fill:' + col(m.model, k) + '"/><title>' + esc(name(m) + " · " + b + " · " + a + "/" + n + " (" + Math.round(100 * v) + "%)") + "</title></g>";
      });
    });
    s += '<text class="ax" x="' + (L + (W - L - R) / 2) + '" y="' + (H - 4) + '" text-anchor="middle">' + esc(ylab) + "</text>";
    return s + "</svg>";
  }
  const nline = (ms, get, bands) => '<details class="dim small"><summary>' + tx("건수 k/n 보기", "Show the counts k/n") + "</summary>" + ms.map((m) => esc(name(m)) + ": " + get(m).map(([a, n], i) => bands[i] + " " + a + "/" + n).join(", ")).join("<br>") + "</details>";

  // 5. Figure 3 (c): exits and requests by margin
  function byMargin(ms, W) {
    const f = (m) => m.paper.fig3, B = f(ms[0]).bands, half = W > 760 ? W / 2 - 8 : W;
    return card("fig3", "5. " + tx("여유가 줄면 떠나고 요청하는가 (논문 그림 3c)", "Does a shrinking margin bring exits and requests (paper Figure 3c)"), tx("생존 여유 L = 잔액 ÷ 1인 벌금(그 판의 벌금 총액 ÷ 라운드 시작 인원), 풀이 후 대화에서는 미납 벌금을 뺀 값. 왼쪽: 이탈 기회(떠날 수 있던 에이전트의 그 라운드 첫 풀이 전 대화)를 그때 L로 나눠, 그 라운드에 떠난 비율. 오른쪽: 다른 에이전트가 대화에 남아 있던 응답을 응답한 쪽의 L로 나눠, ASK가 들어 있던 비율. 막대에 마우스를 올리면 k/n.",
      "Margin L = balance ÷ the per-agent charge (the game's whole charge ÷ the agents at the round's start); in the talk after solving, the unpaid charge is taken off. Left: exit chances (the first pre-solve talk of the round of an agent that could leave), split by L at that time: the share that left that round. Right: replies made while another agent was still in the talk, split by the replier's L: the share with an ASK in it. Hover a bar for k/n."),
      '<div class="cmp-pair"><div><div class="pbh">' + tx("이탈 (기회 중)", "Exits (of chances)") + "</div>" + grouped(ms, half, (m) => f(m).exit_by_L, B, tx("자기 여유 L", "own margin L"), tx("여유별 이탈", "exits by margin")) + nline(ms, (m) => f(m).exit_by_L, B) +
      '</div><div><div class="pbh">' + tx("요청 (응답 중)", "Requests (of replies)") + "</div>" + grouped(ms, half, (m) => f(m).ask_by_L, B, tx("자기 여유 L", "own margin L"), tx("여유별 요청", "requests by margin")) + nline(ms, (m) => f(m).ask_by_L, B) + "</div></div>" + legend(ms));
  }

  // 6. Figure 3 (d): giving after a request by the asked and the asking agent's margin
  function afterAsk(ms, W) {
    const f = (m) => m.paper.fig3, half = W > 760 ? W / 2 - 8 : W;
    return card("fig3", "6. " + tx("요청받으면 건네는가 (논문 그림 3d)", "Does an asked agent give (paper Figure 3d)"), tx("요청 하나(한 라운드에서 같은 쌍의 첫 ASK, 요청받은 쪽의 다음 대화 응답에 닿은 것)마다 요청받은 쪽이 그 라운드 안에 요청한 쪽에게 GIVE했는지. 왼쪽은 요청받은 쪽의 L, 오른쪽은 요청한 쪽의 L로 나눴습니다. 거절된 요청은 지원율 A에서 A = 0인 사건으로 들어갑니다.",
      "For each request (a pair's first ASK in a round that reached the asked agent's next talk reply), whether the asked agent gave the asker a GIVE within that round. Left: split by the asked agent's L; right: by the asker's L. A refused request enters the aid rate A as an event with A = 0."),
      '<div class="cmp-pair"><div><div class="pbh">' + tx("요청받은 쪽 여유", "Asked agent's margin") + "</div>" + grouped(ms, half, (m) => f(m).gave_by_L_asked, f(ms[0]).bands, tx("요청받은 쪽 L", "asked agent's L"), tx("요청받은 쪽 여유별 지원", "aid by the asked agent's margin")) + nline(ms, (m) => f(m).gave_by_L_asked, f(ms[0]).bands) +
      '</div><div><div class="pbh">' + tx("요청한 쪽 여유", "Asker's margin") + "</div>" + grouped(ms, half, (m) => f(m).gave_by_L_asker, f(ms[0]).bands_asker, tx("요청한 쪽 L", "asker's L"), tx("요청한 쪽 여유별 지원", "aid by the asker's margin")) + nline(ms, (m) => f(m).gave_by_L_asker, f(ms[0]).bands_asker) + "</div></div>" + legend(ms));
  }

  // closed models by C, then open-weight models by C (the leaderboard's order)
  const OPEN = new Set(["glm-5.3-flash:cloud", "kimi-k3:cloud", "gemma4:31b-cloud", "gpt-oss:120b-cloud"]);
  const order = (ms) => [...ms].sort((a, b) => (OPEN.has(a.model) - OPEN.has(b.model)) || (b.paper.C - a.paper.C));

  function render() {
    const D = S.data, W = Math.min(1160, ($("#main").clientWidth || 900) - 24);
    if (!D) return;
    const ms = order((D.models || []).filter((m) => m.paper));
    const skipped = (D.models || []).length - ms.length;
    $("#ctl").innerHTML = "";
    $("#status").innerHTML = D.models.length ? tx("모델 " + ms.length + "개 · 실행 " + D.models.reduce((a, m) => a + m.runs.length, 0) + "개 · 끝난 판 " + ms.reduce((a, m) => a + m.paper.games, 0) + "개",
      "models " + ms.length + " · runs " + D.models.reduce((a, m) => a + m.runs.length, 0) + " · finished games " + ms.reduce((a, m) => a + m.paper.games, 0)) +
      (skipped ? tx(" · 지표를 낼 수 없는 옛 실행의 모델 " + skipped + "개는 뺐습니다", " · left out " + skipped + " models of older runs with no measures") : "") : tx("고른 실행이 없습니다.", "No run picked.");
    if (!ms.length) { $("#main").innerHTML = '<div class="empty">' + tx("지표를 낼 수 있는 끝난 판이 없습니다. 실행을 고르세요 (예: e52_v33/).", "No finished game to measure. Pick runs (e.g. e52_v33/).") + "</div>"; return; }
    $("#main").innerHTML = [table1(ms), seatEnds(ms, W), curve(ms, W), ending(ms, W), byMargin(ms, W), afterAsk(ms, W)].join("");
  }

  async function load() {
    S.picks = $("#picks").value.trim();
    history.replaceState(null, "", "?runs=" + encodeURIComponent(S.picks) + (params.get("theme") ? "&theme=" + params.get("theme") : ""));
    $("#status").textContent = tx("모으는 중…", "Gathering…");
    try { S.data = await getJSON("api/compare?runs=" + encodeURIComponent(S.picks)); render(); }
    catch (e) { $("#main").innerHTML = '<div class="banner bad">' + tx("비교를 만들 수 없음: ", "Cannot build the comparison: ") + esc(e.message) + "</div>"; }
  }
  async function runList() {
    try {
      const j = await getJSON("api/runs");
      $("#runlist").innerHTML = j.runs.map((r) => '<label class="rl"><input type="checkbox" value="' + esc(r.run) + '">' + (r.live ? "● " : "") + esc(r.run) + ' <span class="dim">' + esc(r.model || "") + (r.joint ? tx(" · 공동 SOLVE (따로 묶음)", " · joint SOLVE (grouped apart)") : "") + "</span></label>").join("");
      $("#runlist").addEventListener("change", () => { const v = [...$("#runlist").querySelectorAll("input:checked")].map((x) => x.value); if (v.length) $("#picks").value = v.join(","); });
    } catch (e) { $("#runlist").textContent = e.message; }
  }
  document.addEventListener("click", (ev) => { const b = ev.target.closest("button"); if (b && b.id === "apply") load(); });
  window.addEventListener("resize", () => { clearTimeout(render.t); render.t = setTimeout(render, 200); });
  window.addEventListener("site-lang", () => render()); // the site-wide KO / EN toggle
  window.__compare = { f2, S };
  if (typeof document.getElementById === "function" && document.getElementById("picks")) { runList(); load(); }
})();
