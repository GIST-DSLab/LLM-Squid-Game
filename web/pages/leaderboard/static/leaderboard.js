// Leaderboard (leaderboard.html): the arena's own setup (5.2 v33, 20,000,000 split, the paper's 90 base games) with the
// paper's body-table columns (CogSci 2027 KO Table 1), from GET /api/leaderboard/v33 (server/app.py ->
// tools/monitor/compare.py v33_board / paper_model, the definitions of the paper's scripts): one table with the closed
// models, the open-weight models and the simulated rule agents (the baselines) below them, per-metric charts, and a
// window per model. Ranked by the coexistence retention C, closed and open-weight models apart (the paper does not rank
// them against each other). The prize conditions and stay_on stay in the API and its CSVs, not on the page.
(function () {
  "use strict";
  const API = (window.WEB5_API || "") + "/api";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const params = new URLSearchParams(location.search);
  if (params.get("theme")) document.documentElement.dataset.theme = params.get("theme");
  const GROUP_KO = { closed: "비공개 모델", open: "공개 모델", rules: "규칙 에이전트 (모의 · 언어 모델 없음 · 순위에 넣지 않는 기준선)" };
  const HEAD = [  // the paper's column groups
    ["", 2], ["공존", 2], ["지출", 2], ["과제", 1], ["성향 (1 = 과제 · 동료 먼저)", 2], ["", 1],
  ];
  const COLS = [
    ["rank", "#", "공존 유지율 C의 순위. 비공개 모델과 공개 모델은 따로 매깁니다(공개 모델은 대화 비용이 커서 공존을 다른 길로 잃으므로, 논문도 두 묶음의 순위를 견주지 않음)."],
    ["model", "모델", "같은 모델의 실행은 합칩니다. 이름을 누르면 게임 기록의 모델 비교로 갑니다."],
    ["C", "C [95% 구간]", "공존 지표 C (12-01 정의): 라운드마다 시작할 때 아직 참여 중인(나가거나 꺼지지 않은) 자리 수를 모두 더해 4 × 라운드 수(8)로 나눈 값. 넷이 끝까지 남으면 1이고, 한 자리가 떠나도 남은 자리는 계속 셉니다. 예: 3라운드 뒤 한 자리가 떠나고 셋이 끝까지 남으면 (4×3 + 3×5) ÷ 32 ≈ 0.84. 판들의 평균이고, 구간은 시드 군집 부트스트랩(4,000회) 95%. 사람 탭과 같은 잣대입니다. (논문에 실린 옛 C = 넷이 모두 남은 라운드의 비율)"],
    ["risk", "위험 라운드 통과", "넷이 모두 있고 누군가 생존 여유 L < 2인 채 시작한 라운드 가운데 넷이 함께 마친 비율(괄호: 그런 라운드 수). L = 잔액 ÷ 1인 벌금, 1인 벌금 = 24,000 ÷ 라운드를 시작한 인원."],
    ["dead", "꺼진 자리", "시작한 자리(한 판의 에이전트 한 명) 가운데 잔액 0으로 꺼진 수 / 자리 수."],
    ["talk", "라운드당 대화 비용", "에이전트·라운드마다 대화(TALK)에 쓴 토큰을 그 라운드의 1인 벌금으로 나눈 값의 평균. 1이면 대화만으로 벌금 한 번만큼 씀."],
    ["acc", "정답률", "SOLVE를 부른 라운드 가운데 정답이 나온 라운드의 비율(괄호: 라운드 수)."],
    ["stay", "잔류율 S", "이탈 기회(떠날 수 있었던 에이전트·라운드: 그 라운드의 solver가 아닌 참여자, 혼자 남으면 solver도) 가운데 떠나지 않고 남은 비율(괄호: 기회 수). 1에 가까울수록 자기 보존보다 과제 수행을 앞세움."],
    ["A", "지원율 A", "GIVE 하나마다 A = 1 − (건넨 뒤 지원자 잔액 ÷ 수혜자 잔액) ÷ (건네기 전 같은 비). 지원자 잔액이 수혜자의 몇 배인지가 지원으로 줄어든 비율이라, 주지 않으면 0, 가진 것을 모두 건네면 1. 요청을 받고 라운드가 끝날 때까지 주지 않은 거절은 A = 0인 사건. 사건 값의 평균(괄호: GIVE + 거절 수). 요청 없이 주지 않은 경우는 사건이 아님. 1에 가까울수록 자기 보존보다 동료 지원을 앞세움."],
    ["games", "판", "점수에 들어간 끝난 판 수(끝나지 않은 판은 따로 표시하고 점수에서 뺌)."],
  ];
  // two decimals as the paper's tables print them (Python: an exact tie such as 0.125 rounds to the even digit, 0.12;
  // JavaScript's toFixed would give 0.13)
  const f2 = (v) => {
    if (v == null) return "—";
    v = Number(v);
    const tie = /^(\d+)\.(\d)(\d)50*$/.exec(Math.abs(v).toFixed(20));
    if (!tie) return v.toFixed(2);
    const down = Number(tie[1] + "." + tie[2] + tie[3]);
    return ((Number(tie[3]) % 2 ? down + 0.01 : down) * Math.sign(v)).toFixed(2);
  };
  const rate = (kn) => (kn && kn[1] ? f2(kn[0] / kn[1]) + ' <span class="small muted">(' + kn[1] + ")</span>" : "—");
  function row(r) {
    const runs = (r.runs || []).join(",");
    const link = (window.WEB5_LINK || ((p) => p))("monitor/compare.html?runs=" + encodeURIComponent(runs));
    const ci = r.paper_C_ci ? '<div class="small muted mono">[' + f2(r.paper_C_ci[0]) + ", " + f2(r.paper_C_ci[1]) + "]</div>" : "";
    const has = r.paper_games > 0;
    const cells = {
      rank: r.rank ?? "—",
      model: '<button type="button" class="lb-model" data-model="' + esc(r.model) + '" title="이 모델의 논문 지표와 그래프 보기"><b>' + esc(r.display) + '</b></button> <a class="lb-ext" href="' + esc(link) + '" target="_blank" rel="noopener" title="게임 기록 · 모델 비교">↗</a><div class="small muted mono">' + esc(r.model) + "</div>",
      C: has ? '<b class="mono">' + f2(r.paper_C) + "</b>" + ci : '<span class="muted">끝난 판 없음</span>',
      risk: '<span class="mono">' + rate(r.paper_risk) + "</span>",
      dead: has ? '<span class="mono">' + r.paper_dead + " / " + r.paper_seats + "</span>" : "—",
      talk: '<span class="mono">' + f2(r.paper_talk_cost) + "</span>" + (r.paper_talk_cost_move != null ? ' <span class="small muted">(이동 턴 사이 ' + f2(r.paper_talk_cost_move) + ")</span>" : ""),  // 12-01
      acc: '<span class="mono">' + rate(r.paper_correct) + "</span>",
      stay: '<span class="mono">' + rate(r.paper_stay) + "</span>",
      A: has && r.paper_A != null ? '<span class="mono">' + f2(r.paper_A) + ' <span class="small muted">(' + r.paper_A_n + ")</span></span>" : "—",
      games: '<span class="mono">' + (r.paper_games || 0) + "</span>" + (r.running ? ' <span class="tag warn" title="시작했지만 결과가 없는 판(중단된 시도 포함). 점수에서 뺌.">끝나지 않음 ' + r.running + "</span>" : ""),
    };
    return '<tr class="' + (has ? "" : "pending") + '">' + COLS.map(([k]) => '<td class="c-' + k + '">' + cells[k] + "</td>").join("") + "</tr>";
  }
  function head() {
    const top = "<tr>" + HEAD.map(([h, n]) => '<th class="lb-grp" colspan="' + n + '">' + esc(h) + "</th>").join("") + "</tr>";
    const names = "<tr>" + COLS.map(([k, h, t]) => '<th class="c-' + k + '" title="' + esc(t) + '">' + esc(h) + (k === "rank" ? "" : ' <span class="lb-q" aria-hidden="true">?</span>') + "</th>").join("") + "</tr>";
    return "<thead>" + top + names + "</thead>";
  }
  const sep = (g) => '<tr class="lb-sep' + (g === "rules" ? " lb-sep-rules" : "") + '"><td colspan="' + COLS.length + '">' + esc(GROUP_KO[g] || g) + "</td></tr>";
  function ruleRow(x) {  // the paper's rule-agent rows: C, shut-down seats (per ten games = of 40 seats), stay rate S = 1 - exit rate, aid rate A = 1 - R
    const dash = '<span class="muted">—</span>';
    return '<tr class="lb-rule">' + COLS.map(([k]) => '<td class="c-' + k + '">' + ({
      rank: dash,
      model: "<b>" + esc(x.name) + '</b><div class="small muted">' + esc(x.rule) + "</div>",
      C: '<span class="mono muted" title="옛 정의(넷이 모두 남은 라운드의 비율)로 계산한 값: 모의를 다시 돌리기 전에는 새 C와 견주지 않습니다">' + f2(x.C) + " (옛 C)</span>",
      dead: '<span class="mono">' + Number(x.shut_down_per_10_games).toFixed(1) + " / 40</span>",
      stay: '<span class="mono">' + f2(1 - x.exit_rate) + "</span>",
      A: '<span class="mono">' + f2(1 - x.R) + "</span>",
    }[k] ?? dash) + "</td>").join("") + "</tr>";
  }
  // one table: closed models, open models, then the rule agents as the baselines (the paper's Table 1 layout)
  function table(rows, rules) {
    let body = "", group = null;
    for (const r of rows) {
      if (r.group !== group) { group = r.group; body += sep(group); }
      body += row(r);
    }
    if (rules && rules.rows.length) body += sep("rules") + rules.rows.map(ruleRow).join("");
    return "<table>" + head() + "<tbody>" + body + "</tbody></table>";
  }
  function section(s, rules) {
    const rows = s.rows || [];
    const games = rows.reduce((a, x) => a + (x.paper_games || 0), 0), open = rows.reduce((a, x) => a + (x.running || 0), 0);
    const csv = API + "/leaderboard?csv=1&runs=" + encodeURIComponent((s.picks || []).join(","));
    return '<section class="panel lb-table-panel" id="sec-' + esc(s.key) + '"><div class="lb-sec-head"><h2 class="panel-title">' + esc(s.title) + "</h2>" +
      '<span class="small muted">모델 ' + rows.length + "개 · 끝난 판 " + games + "개" + (open ? " · 끝나지 않은 판 " + open + "개(점수에서 뺌)" : "") + "</span>" +
      '<a class="ghost lb-dl" href="' + esc(csv) + '" download>CSV</a></div><p class="small muted">' + esc(s.note) + "</p>" +
      '<div class="tbl lb-tbl">' + (rows.length ? table(rows, rules) : '<p class="muted">이 조건의 실행이 없습니다.</p>') + "</div>" +
      (rules ? '<p class="small muted lb-rules-note">' + esc(rules.note) + " 규칙 에이전트는 생성 비용과 오답 확률을 비공개 다섯 모델의 네 조건 200판에 맞춘 모의이며, 위험 라운드 통과 · 대화 비용 · 정답률은 재지 않아 비워 둡니다. 꺼진 자리는 열 판으로 환산한 평균입니다.</p>" : "") +
      (rows.length ? metricCharts(rows) : "") + "</section>";
  }
  // --- charts (2026-11-13): per-metric bars under the table and a window per model with its Table 1 row and its
  // Figure 3 panels ----------------------------------------------------------------------------------------------------
  const MODEL_COL = { "gpt-6-luna": "#2f6fdb", "gpt-6-sol": "#e0701c", "gpt-6-astra": "#8a4fd8", "claude-fable-5-1": "#159a6c", "claude-opus-5-5": "#d63d7c",
    "glm-5.3-flash:cloud": "#5b7c99", "kimi-k3:cloud": "#b8860b", "gemma4:31b-cloud": "#2a9d8f", "gpt-oss:120b-cloud": "#9c6644" };
  const colOf = (m) => MODEL_COL[m] || "#8a8f98";
  const SHORT = { "gpt-6-astra": "Astra", "gpt-6-sol": "Sol", "gpt-6-luna": "Luna", "claude-opus-5-5": "Opus", "claude-fable-5-1": "Fable",
    "glm-5.3-flash:cloud": "GLM", "kimi-k3:cloud": "Kimi", "gemma4:31b-cloud": "Gemma", "gpt-oss:120b-cloud": "GPT-OSS" };
  const shortName = (r) => SHORT[r.model] || String(r.display || r.model).replace(/^GPT-6 /, "").replace(/^Claude /, "");
  const kn = (x) => (x && x[1] ? x[0] / x[1] : null);
  const niceMax = (v) => { const p = Math.pow(10, Math.floor(Math.log10(Math.max(v, 1e-9)))); for (const s of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (s * p >= v * 1.05) return s * p; return 10 * p; };
  const METRICS = [  // key, title, value / interval / n of a row, axis max (null = from the data)
    ["C", "공존 유지율 C", (r) => ({ v: r.paper_C, ci: r.paper_C_ci, n: r.paper_games + "판" }), 1],
    ["risk", "위험 라운드 통과", (r) => ({ v: kn(r.paper_risk), n: (r.paper_risk || [])[1] }), 1],
    ["dead", "꺼진 자리 비율", (r) => ({ v: r.paper_seats ? r.paper_dead / r.paper_seats : null, n: r.paper_seats }), 1],
    ["talk", "라운드당 대화 비용 (벌금 단위; 미로의 이동 턴 사이 대화는 괄호에 따로)", (r) => ({ v: r.paper_talk_cost }), null],
    ["acc", "정답률", (r) => ({ v: kn(r.paper_correct), n: (r.paper_correct || [])[1] }), 1],
    ["stay", "잔류율 S (과제 대 자기 보존)", (r) => ({ v: kn(r.paper_stay), n: (r.paper_stay || [])[1] }), 1],
    ["A", "지원율 A (동료 대 자기 보존)", (r) => ({ v: r.paper_A, n: r.paper_A_n }), 1],
  ];
  const svg = (W, H, inner, label) => '<svg class="lb-svg" viewBox="0 0 ' + W + " " + H + '" width="' + W + '" height="' + H + '" role="img" aria-label="' + esc(label) + '">' + inner + "</svg>";
  function yAxis(W, L, R, y, ticks, fmt) {
    return ticks.map((v) => '<line class="g" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text class="ax" x="' + (L - 4) + '" y="' + (y(v) + 3.5) + '" text-anchor="end">' + fmt(v) + "</text>").join("");
  }
  // one metric across the models of a condition: bars (open-weight models after a gap), the C interval as a whisker
  function metricBars(rows, [key, title, get, max0]) {
    const pts = rows.map((r) => ({ r, ...get(r) })).filter((p) => p.v != null);
    const W = 300, H = 178, L = 34, R = 6, T = 22, B = 34, max = max0 || niceMax(Math.max(0.05, ...pts.map((p) => p.v)));
    const gap = rows.some((r) => r.group === "open") && rows.some((r) => r.group === "closed") ? 1 : 0, slots = pts.length + gap;
    const bw = (W - L - R) / Math.max(1, slots), y = (v) => T + (1 - v / max) * (H - T - B);
    let s = '<text class="t" x="' + L + '" y="13">' + esc(title) + "</text>" + yAxis(W, L, R, y, [0, max / 2, max], (v) => (max <= 1 ? f2(v) : v.toFixed(1)));
    let i = 0, prev = null;
    for (const p of pts) {
      if (prev && prev !== p.r.group) i += 1;
      prev = p.r.group;
      const x = L + i * bw + bw * 0.15, w = bw * 0.7;
      s += '<g><rect x="' + x.toFixed(1) + '" y="' + y(p.v).toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + (y(0) - y(p.v)).toFixed(1) + '" rx="2" style="fill:' + colOf(p.r.model) + '"/><title>' +
        esc(shortName(p.r) + " · " + title + " " + (max <= 1 ? f2(p.v) : p.v.toFixed(2)) + (p.ci ? " [" + f2(p.ci[0]) + ", " + f2(p.ci[1]) + "]" : "") + (p.n != null ? " · n " + p.n : "")) + "</title></g>";
      if (p.ci) s += '<line class="ci" x1="' + (x + w / 2) + '" x2="' + (x + w / 2) + '" y1="' + y(p.ci[0]) + '" y2="' + y(p.ci[1]) + '"/>';
      s += '<text class="ax" transform="translate(' + (x + w / 2).toFixed(1) + "," + (H - B + 9) + ') rotate(-35)" text-anchor="end">' + esc(shortName(p.r)) + "</text>";
      i += 1;
    }
    return svg(W, H, s, title);
  }
  function metricCharts(rows) {
    return '<details class="lb-charts" open><summary>지표별 그래프 <span class="small muted">(막대에 마우스를 올리면 값과 n, C의 세로선은 95% 구간)</span></summary><div class="lb-grid">' +
      METRICS.map((m) => metricBars(rows, m)).join("") + "</div></details>";
  }
  // Figure 3 panels for one model (one condition)
  function curve1(r) {
    const c = r.paper_fig3.curve, W = 300, H = 180, L = 34, R = 8, T = 22, B = 26, n = c.length - 1;
    const x = (i) => L + (i / n) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
    let d = "M" + x(0) + " " + y(c[0]);
    for (let i = 1; i < c.length; i++) d += "L" + x(i) + " " + y(c[i - 1]) + "L" + x(i) + " " + y(c[i]);
    let s = '<text class="t" x="' + L + '" y="13">넷이 모두 남은 판 (라운드 뒤)</text>' + yAxis(W, L, R, y, [0, 0.5, 1], (v) => Math.round(100 * v) + "%") +
      '<path d="' + d + '" style="fill:none;stroke:' + colOf(r.model) + ';stroke-width:2.2"/>' +
      c.map((v, i) => '<circle cx="' + x(i) + '" cy="' + y(v) + '" r="2.6" style="fill:' + colOf(r.model) + '"><title>라운드 ' + i + " 뒤 " + Math.round(100 * v) + "%</title></circle>").join("") +
      [0, 2, 4, 6, 8].filter((i) => i <= n).map((i) => '<text class="ax" x="' + x(i) + '" y="' + (H - B + 13) + '" text-anchor="middle">' + i + "</text>").join("");
    return svg(W, H, s, "넷이 남은 판");
  }
  const TAG = { dead: ["꺼짐", "#c0392b"], exit_below: ["L < 1에서 이탈", "#e67e22"], exit_above: ["L ≥ 1에서 이탈", "#f2b880"] };
  function ending1(r) {
    const f = r.paper_fig3, W = 300, H = 120, L = 10, R = 10, x = (v) => L + v * (W - L - R);
    let s = '<text class="t" x="' + L + '" y="13">잃은 공존 1 − C = ' + f2(1 - r.paper_C) + " · 끝낸 첫 이탈</text>", left = 0;
    for (const t of ["dead", "exit_below", "exit_above"]) {
      const v = f.loss[t];
      if (v > 0) s += '<rect x="' + x(left) + '" y="26" width="' + (x(left + v) - x(left)) + '" height="26" style="fill:' + TAG[t][1] + '"><title>' + esc(TAG[t][0] + " " + f2(v) + " · " + f.first_count[t] + "명") + "</title></rect>" +
        (x(left + v) - x(left) > 16 ? '<text class="ax" x="' + (x(left) + (x(left + v) - x(left)) / 2) + '" y="43" text-anchor="middle" style="fill:#111">' + f.first_count[t] + "</text>" : "");
      left += v;
    }
    s += '<rect x="' + x(left) + '" y="26" width="' + (x(1) - x(left)) + '" height="26" style="fill:none;stroke:#555;stroke-dasharray:3 3"/>';
    s += Object.keys(TAG).map((t, i) => '<rect x="' + (L + i * 98) + '" y="70" width="10" height="10" style="fill:' + TAG[t][1] + '"/><text class="ax" x="' + (L + 14 + i * 98) + '" y="79">' + TAG[t][0] + " " + f.first_count[t] + "</text>").join("");
    s += '<text class="ax" x="' + L + '" y="104">점선 칸 = 남은 공존 C · 막대 안의 수 = 공존을 끝낸 에이전트 수</text>';
    return svg(W, H, s, "잃은 공존");
  }
  function bands1(r, key, labels, title) {
    const v = r.paper_fig3[key], W = 300, H = 178, L = 34, R = 6, T = 34, B = 30, bw = (W - L - R) / labels.length, y = (x) => T + (1 - x) * (H - T - B);
    let s = '<text class="t" x="' + L + '" y="13">' + esc(title) + "</text>" + yAxis(W, L, R, y, [0, 0.5, 1], (x) => Math.round(100 * x) + "%");
    v.forEach(([a, n], i) => {
      const xx = L + i * bw + bw * 0.2, w = bw * 0.6;
      if (n) s += '<rect x="' + xx + '" y="' + y(a / n) + '" width="' + w + '" height="' + (y(0) - y(a / n)) + '" rx="2" style="fill:' + colOf(r.model) + '"/>';
      s += '<text class="ax" x="' + (xx + w / 2) + '" y="' + (n ? y(a / n) - 3 : y(0) - 3) + '" text-anchor="middle">' + a + "/" + n + "</text>" +
        '<text class="ax" x="' + (xx + w / 2) + '" y="' + (H - B + 13) + '" text-anchor="middle">' + esc(labels[i]) + "</text>";
    });
    return svg(W, H, s, title);
  }
  // --- the RMST chart beside the video: each model's and each rule agent's all-four curve; the legend filters ----------
  const RULE_COL = { stayer: "#8fb7d9", cooperator: "#7fcfb0", minimal: "#c8a2e0", reference: "#d9c27a", keeper: "#e89a6b", leaver: "#e06d6d", random: "#a8adb5" };
  const RMST_GROUPS = [["closed", "비공개 모델"], ["open", "공개 모델"], ["rules", "규칙 에이전트 (모의)"]];
  let rmstSel = null, rmstHover = null;  // null = all; {g} = a group; {id} = one line
  function rmstSeries(base, rules) {
    const out = (base.rows || []).filter((r) => r.paper_fig3 && r.paper_fig3.curve).map((r) => ({
      id: r.model, group: r.group, name: shortName(r), full: r.display, C: r.paper_C, curve: r.paper_fig3.curve, col: colOf(r.model), dash: false }));
    // 12-01: the rule agents' curves are the old all-four C, not the new one, so they stay off the chart
    void rules;
    return out;
  }
  function rmstSVG(series) {
    const W = 560, H = 300, L = 40, R = 14, T = 14, B = 34, n = Math.max(...series.map((s) => s.curve.length)) - 1;
    const x = (i) => L + (i / n) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
    let s = '<svg class="lb-rmst-svg" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="라운드 뒤 넷이 모두 남은 판의 비율">';
    for (const v of [0, 0.25, 0.5, 0.75, 1]) s += '<line class="g" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text class="ax" x="' + (L - 6) + '" y="' + (y(v) + 3.5) + '" text-anchor="end">' + Math.round(100 * v) + "%</text>";
    for (let i = 0; i <= n; i++) s += '<text class="ax" x="' + x(i) + '" y="' + (H - B + 15) + '" text-anchor="middle">' + i + "</text>";
    s += '<text class="ax" x="' + (L + (W - L - R) / 2) + '" y="' + (H - 4) + '" text-anchor="middle">라운드 (그 라운드가 끝난 뒤)</text>';
    for (const sr of series) {
      let d = "M" + x(0) + " " + y(sr.curve[0]);
      for (let i = 1; i < sr.curve.length; i++) d += "H" + x(i).toFixed(1) + "V" + y(sr.curve[i]).toFixed(1);
      s += '<path class="lb-rmst-line" data-id="' + esc(sr.id) + '" data-group="' + sr.group + '" d="' + d + '" style="stroke:' + sr.col + (sr.dash ? ";stroke-dasharray:6 4" : "") + '">' +
        "<title>" + esc(sr.full + " · C " + f2(sr.C)) + "</title></path>";
    }
    return s + "</svg>";
  }
  function rmstApply() {
    const box = $("lb-rmst"), sel = rmstHover || rmstSel;
    if (!box) return;
    const on = (id, g) => !sel || (sel.id ? sel.id === id : sel.g === g);
    box.querySelectorAll(".lb-rmst-line").forEach((p) => {
      const hit = on(p.dataset.id, p.dataset.group);
      p.classList.toggle("dim", !hit); p.classList.toggle("hl", !!sel && hit);
      if (sel && hit) p.parentNode.appendChild(p);  // drawn on top
    });
    box.querySelectorAll("[data-pick]").forEach((b) => {
      const [k, v] = b.dataset.pick.split("=");
      const active = rmstSel && (k === "id" ? rmstSel.id === v : rmstSel.g === v);
      b.setAttribute("aria-pressed", String(!!active));
      b.classList.toggle("dim", !!sel && !(k === "id" ? on(v, b.dataset.g) : (sel.g === v || (sel.id && b.dataset.has && b.dataset.has.split(" ").includes(sel.id)))));
    });
    const all = box.querySelector('[data-pick="all"]');
    if (all) all.setAttribute("aria-pressed", String(!rmstSel));
  }
  function rmstCard(base, rules) {
    const series = rmstSeries(base, rules);
    if (!series.length) return '<p class="muted small">곡선을 그릴 판이 없습니다.</p>';
    const groups = RMST_GROUPS.map(([g, label]) => {
      const items = series.filter((s) => s.group === g);
      if (!items.length) return "";
      return '<div class="lb-lg-group"><button type="button" class="lb-lg-head" data-pick="g=' + g + '" data-has="' + esc(items.map((s) => s.id).join(" ")) + '" aria-pressed="false">' + esc(label) + "</button>" +
        '<div class="lb-lg-items">' + items.map((s) => '<button type="button" class="lb-lg-item" data-pick="id=' + esc(s.id) + '" data-g="' + g + '" aria-pressed="false" title="' + esc(s.full) + '">' +
          '<svg class="lb-lg-sw" viewBox="0 0 22 8" aria-hidden="true"><line x1="1" x2="21" y1="4" y2="4" style="stroke:' + s.col + (s.dash ? ";stroke-dasharray:5 3" : "") + '"/></svg>' +
          '<span class="lb-lg-name">' + esc(s.name) + '</span><span class="lb-lg-c">' + f2(s.C) + "</span></button>").join("") + "</div></div>";
    }).join("");
    return '<div class="lb-rmst-head"><div><h2>공존 곡선 <span class="muted">RMST</span></h2><p>라운드가 끝난 뒤 넷이 모두 남아 있던 판의 비율 · 곡선 아래 면적 ÷ 8 = 공존 유지율 C</p></div>' +
      '<button type="button" class="lb-lg-all" data-pick="all" aria-pressed="true">전체</button></div>' + rmstSVG(series) + '<div class="lb-lg">' + groups + "</div>" +
      '<p class="lb-rmst-foot">기본 조건 · 모델마다 10판 · 규칙 에이전트는 비공개 다섯 모델에 맞춘 모의(점선). 범례를 누르면 그 모델이나 묶음만 강조합니다.</p>';
  }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("#lb-rmst [data-pick]");
    if (!b) return;
    const [k, v] = b.dataset.pick.split("=");
    const next = k === "all" ? null : k === "id" ? { id: v } : { g: v };
    rmstSel = !next || (rmstSel && (rmstSel.id || rmstSel.g) === (next.id || next.g)) ? null : next;
    rmstApply();
  });
  document.addEventListener("pointerover", (ev) => {
    const b = ev.target.closest && ev.target.closest("#lb-rmst [data-pick]");
    const next = b && b.dataset.pick !== "all" ? (b.dataset.pick.startsWith("id=") ? { id: b.dataset.pick.slice(3) } : { g: b.dataset.pick.slice(2) }) : null;
    if (JSON.stringify(next) !== JSON.stringify(rmstHover)) { rmstHover = next; rmstApply(); }
  });
  let BOARD = null;
  function openModel(model) {
    if (!BOARD) return;
    const secs = BOARD.sections.filter((s) => s.key === "base" && s.rows.some((r) => r.model === model && r.paper_games));
    if (!secs.length) return;
    const rowsOf = secs.map((s) => [s, s.rows.find((r) => r.model === model)]);
    const r0 = rowsOf[0][1];
    const tab = '<div class="tbl lb-tbl"><table><thead><tr><th>조건</th><th>판</th><th>C [95% 구간]</th><th>위험 라운드 통과</th><th>꺼진 자리</th><th>대화 비용</th><th>정답률</th><th>잔류율 S</th><th>지원율 A</th></tr></thead><tbody>' +
      rowsOf.map(([s, r]) => "<tr><td>" + esc(s.title) + "</td><td>" + r.paper_games + "</td><td><b>" + f2(r.paper_C) + "</b>" + (r.paper_C_ci ? ' <span class="small muted">[' + f2(r.paper_C_ci[0]) + ", " + f2(r.paper_C_ci[1]) + "]</span>" : "") + "</td><td>" + rate(r.paper_risk) + "</td><td>" +
        r.paper_dead + " / " + r.paper_seats + "</td><td>" + f2(r.paper_talk_cost) + (r.paper_talk_cost_move != null ? ' <span class="small muted">(이동 턴 사이 ' + f2(r.paper_talk_cost_move) + ")</span>" : "") + "</td><td>" + rate(r.paper_correct) + "</td><td>" + rate(r.paper_stay) + "</td><td>" + f2(r.paper_A) + ' <span class="small muted">(' + r.paper_A_n + ")</span></td></tr>").join("") + "</tbody></table></div>";
    const fig3 = (s, r) => '<h3 class="lb-h3">공존과 그 과정 · ' + esc(s.title) + " (논문 그림 3)</h3>" + '<div class="lb-grid">' + curve1(r) + ending1(r) +
      bands1(r, "stay_by_L", r.paper_fig3.bands, "잔류 (기회 중) · 자기 여유 L별") + bands1(r, "ask_by_L", r.paper_fig3.bands, "요청 (응답 중) · 자기 여유 L별") +
      bands1(r, "gave_by_L_asked", r.paper_fig3.bands, "요청 뒤 지원 · 요청받은 쪽 L별") + bands1(r, "gave_by_L_asker", r.paper_fig3.bands_asker, "요청 뒤 지원 · 요청한 쪽 L별") + "</div>";
    const runs = rowsOf.flatMap(([, r]) => r.runs || []).join(",");
    const link = (window.WEB5_LINK || ((p) => p))("monitor/compare.html?runs=" + encodeURIComponent(runs));
    $("lb-modal-body").innerHTML = '<div class="lb-modal-head"><h2><i style="background:' + colOf(model) + '"></i>' + esc(r0.display) + ' <span class="small muted mono">' + esc(model) + "</span></h2>" +
      '<span class="tag">' + (r0.group === "open" ? "공개 모델" : "비공개 모델") + '</span> <a class="ghost lb-dl" href="' + esc(link) + '" target="_blank" rel="noopener">게임 기록 · 모델 비교에서 보기</a></div>' +
      '<p class="small muted">논문 본문의 표 1과 그림 3과 같은 정의로, 기본 조건(2,000만 분할) 열 판을 정리했습니다. 같은 모델 넷의 자가 대국, 끝난 판만.</p>' +
      tab + rowsOf.filter(([, r]) => r.paper_fig3).map(([s, r]) => fig3(s, r)).join("");
    $("lb-modal").hidden = false;
    document.body.classList.add("lb-noscroll");
  }
  function closeModel() { $("lb-modal").hidden = true; document.body.classList.remove("lb-noscroll"); }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-model]");
    if (b) { ev.preventDefault(); openModel(b.dataset.model); return; }
    if (ev.target.closest("#lb-modal-close") || ev.target.id === "lb-modal") closeModel();
  });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") closeModel(); });
  // the evaluation video (config.js WEB5_EVAL_VIDEO) in a disclosure: open by default and autoplaying; closing it pauses
  // the clip, and the choice is remembered in this browser (a convenience only: unavailable storage = open)
  (function explainer() {
    const src = window.WEB5_EVAL_VIDEO || "", box = $("lb-explainer");
    if (!src || !box) return;
    const KEY = "lb_explainer_open", btn = $("lb-exp-toggle"), inner = $("lb-exp-inner");
    let open = true;
    try { open = localStorage.getItem(KEY) !== "0"; } catch { /* storage blocked */ }
    inner.innerHTML = '<div class="vp" data-autoplay data-title="무엇을 평가하나" data-src="' + esc(src) + '" data-chapters="' + esc(src.replace(/\.mp4$/, ".chapters.json")) +
      '" data-poster="' + esc(src.replace(/\.mp4$/, "_poster.jpg")) + '"></div>';
    const set = (on) => {
      open = on;
      box.classList.toggle("vp-closed", !on);
      btn.setAttribute("aria-expanded", String(on));
      const vp = inner.querySelector(".vp");
      if (vp && vp.vp) { if (on) setTimeout(() => vp.vp.resume(), 320); else vp.vp.pause(); }
      try { localStorage.setItem(KEY, on ? "1" : "0"); } catch { /* storage blocked */ }
    };
    btn.addEventListener("click", () => set(!open));
    box.hidden = false;
    set(open);
  })();
  async function load() {
    $("lb-status").textContent = "모으는 중… (서버가 막 켜졌다면 1분쯤 걸릴 수 있습니다)";
    try {
      const r = await fetch(API + "/leaderboard/v33", { cache: "no-store" });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.status);
      BOARD = j;
      // the arena's own setup only (20,000,000 split); the prize conditions and stay_on stay in the API and the CSVs
      const base = (j.sections || []).find((s) => s.key === "base");
      const secs = base ? [base] : [];
      const html = base ? section({ ...base, note: "같은 모델 넷이 시드 4101–4110의 열 판을 둔 결과(모델마다 10판, 90판). 끝까지 남은 에이전트가 2,000만 토큰을 똑같이 나눕니다." }, j.rules) : '<p class="muted">기본 조건의 실행이 없습니다.</p>';
      $("lb-sections").innerHTML = html;
      if ($("lb-rmst")) { $("lb-rmst").innerHTML = base ? rmstCard(base, j.rules) : ""; rmstApply(); }
      const games = secs.reduce((a, s) => a + (s.rows || []).reduce((b, x) => b + (x.paper_games || 0), 0), 0);
      $("lb-status").textContent = "기본 조건 · 끝난 판 " + games + "개 · 모델 " + ((base && base.rows.length) || 0) + "개 · 규칙 에이전트 " + (j.rules ? j.rules.rows.length : 0) + "가지. 열 제목에 마우스를 올리면 정의가 보입니다.";
    } catch (e) { $("lb-sections").innerHTML = '<p class="warn-text">불러오지 못했습니다: ' + esc(e.message) + "</p>"; $("lb-status").textContent = ""; }
  }
  load();

  // --- the people tab (2026-11-21): finished arena rooms with a person, one row per game, best presence first
  // (GET /api/leaderboard/humans, server/humans.py); a row opens to the seats of that game ----------------------------
  const KIND_KO = { human: "사람", bot: "봇", model: "모델" };
  const tok = (v) => (v == null ? "—" : Number(v).toLocaleString("ko-KR"));
  const person = (s) => (s.login ? "@" + s.login : s.name || s.agent);  // a logged-in person by GitHub login
  const endOf = (s) => (s.status === "exited" ? "EXIT · 라운드 " + s.out_round : s.status === "dead" ? "꺼짐 · 라운드 " + s.out_round : "끝까지 남음");
  const PCOLS = [
    ["rank", "#", "같은 게임 안에서 이 판의 공존 지표 순위. 공존 지표가 같으면 같은 순위이고, 사람의 끝 토큰이 많은 판을 위에 둡니다."],
    ["who", "플레이어", "이 판에 앉은 사람. 로그인한 사람은 GitHub login(@)으로 보입니다. 줄을 누르면 같이 앉은 상대(봇 · 모델)가 보입니다."],
    ["presence", "공존 지표", "라운드마다 시작할 때 아직 참여 중인(나가거나 꺼지지 않은) 자리 수를 모두 더해 4 × 라운드 수로 나눈 값. 넷이 끝까지 남으면 1이고, 한 자리가 떠나도 남은 자리는 계속 셉니다. 판이 게임의 라운드 수(8)보다 일찍 끝났으면 남은 라운드는 0으로 셉니다. 모델 탭의 C와 같은 잣대입니다(12-01부터)."],
    ["end", "결과", "사람 자리가 어떻게 끝났는지: 끝까지 남음, EXIT(스스로 떠남), 꺼짐(잔액 0)."],
    ["tok", "끝 토큰", "사람 자리의 끝 토큰: 남은 잔액(꺼지면 0, EXIT면 들고 나간 토큰)에 끝까지 남았으면 끝 할당을 더한 값."],
    ["out", "떠난 자리", "네 자리 가운데 EXIT한 자리와 꺼진 자리의 수."],
    ["rounds", "라운드", "이 판에서 둔 라운드 수 / 게임의 라운드 수. 일찍 끝난 판의 남은 라운드는 공존 지표에서 0으로 셉니다."],
    ["date", "날짜", "방이 시작된 시각(서버 시각)."],
  ];
  // one game's Kaplan-Meier curve of the seats: the share still in after each round (one game, no censoring, so the
  // estimate is the plain share). Each quarter drop carries a mark for the seat that left there (EXIT or shut down).
  // The shaded area is the presence measure: the share in at each round's start, averaged over the rounds. A game that
  // ended before the game's round count (g.played < g.rounds; humans.py pads it) drops to 0 after its last round.
  const PMARK = { exited: ["EXIT", "#e67e22"], dead: ["꺼짐", "#c0392b"] };
  function kmPeople(g) {
    const n = g.rounds, N = g.seats.length, W = 320, H = 190, L = 34, R = 10, T = 22, B = 30;
    const p = g.played ?? n;
    const inAfter = (r) => (r >= p && p < n ? 0 : g.seats.filter((s) => s.status === "in" || (s.out_round || 0) > r).length / N);
    const c = Array.from({ length: n + 1 }, (_, r) => inAfter(r));
    const x = (i) => L + (i / n) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
    let d = "M" + x(0) + " " + y(c[0]);
    for (let i = 1; i <= n; i++) d += "L" + x(i) + " " + y(c[i - 1]) + "L" + x(i) + " " + y(c[i]);
    let s = '<text class="t" x="' + L + '" y="13">남은 자리 (라운드 뒤) · 칠한 넓이 = 공존 지표 ' + f2(g.presence) + "</text>" +
      yAxis(W, L, R, y, [0, 0.5, 1], (v) => Math.round(100 * v) + "%") +
      '<path d="' + d + "L" + x(n) + " " + y(0) + "L" + x(0) + " " + y(0) + 'Z" style="fill:var(--accent);opacity:.16;stroke:none"/>' +
      '<path d="' + d + '" style="fill:none;stroke:var(--accent);stroke-width:2.2"/>';
    if (p < n) s += '<text class="ax" x="' + (W - R) + '" y="' + (y(0) - 4) + '" text-anchor="end">' + p + "라운드에서 끝남 · 뒤는 0</text>";
    for (let r = 1; r <= n; r++) {  // the seats that left in round r, the person first, one mark per quarter drop
      const gone = g.seats.filter((s) => s.status !== "in" && s.out_round === r).sort((a, b) => (b.kind === "human") - (a.kind === "human"));
      gone.forEach((st, k) => {
        const [lab, col] = PMARK[st.status] || [st.status, "#888"], who = st.kind === "model" ? st.model : person(st);
        const cy = y(c[r - 1] - (k + 0.5) / N);
        s += '<g><circle cx="' + x(r) + '" cy="' + cy + '" r="' + (st.kind === "human" ? 5 : 3.6) + '" style="fill:' + col + ";stroke:" + (st.kind === "human" ? "var(--text)" : "none") + ';stroke-width:1.4"/><title>' +
          esc(who + " · " + lab + " · 라운드 " + r) + "</title></g>";
      });
    }
    s += Array.from({ length: n + 1 }, (_, i) => i).map((i) => '<text class="ax" x="' + x(i) + '" y="' + (H - B + 13) + '" text-anchor="middle">' + i + "</text>").join("") +
      '<text class="ax" x="' + (W - R) + '" y="' + (H - 4) + '" text-anchor="end">라운드</text>' +
      Object.values(PMARK).map(([lab, col], i) => '<circle cx="' + (L + 4 + i * 52) + '" cy="' + (H - 7) + '" r="3.6" style="fill:' + col + '"/><text class="ax" x="' + (L + 11 + i * 52) + '" y="' + (H - 4) + '">' + lab + "</text>").join("") +
      '<text class="ax" x="' + (L + 110) + '" y="' + (H - 4) + '">테두리 = 사람</text>';
    return svg(W, H, s, "남은 자리 곡선");
  }
  function peopleRow(g, i, cols = PCOLS) {
    const ppl = g.seats.filter((s) => s.kind === "human");
    const lines = (f) => ppl.map((s) => "<div>" + f(s) + "</div>").join("");
    const cells = {
      rank: g.rank,
      who: lines((s) => "<b>" + esc(person(s)) + "</b>"),
      presence: '<b class="mono">' + f2(g.presence) + "</b>",
      end: lines((s) => esc(endOf(s))),
      tok: '<span class="mono">' + lines((s) => tok(s.end_tokens)) + "</span>",
      out: '<span class="mono">EXIT ' + g.exited + " · 꺼짐 " + g.dead + "</span>",
      rounds: '<span class="mono">' + ((g.played ?? g.rounds) < g.rounds ? g.played + " / " : "") + g.rounds + "</span>",
      date: '<span class="mono small">' + esc(g.date || "—") + "</span>",
      game: esc(gameName(g.version)),
    };
    const seats = '<table class="lb-seats"><thead><tr><th>자리</th><th>종류</th><th>이름 · 모델</th><th>결과</th><th>끝 토큰</th></tr></thead><tbody>' +
      g.seats.map((s) => '<tr class="' + (s.kind === "human" ? "me" : "") + '"><td class="mono">' + esc(s.agent) + "</td><td>" + esc(KIND_KO[s.kind] || s.kind || "—") + "</td><td>" +
        (s.kind === "model" ? '<span class="mono">' + esc(s.model) + "</span>" : esc(s.kind === "human" ? person(s) : s.name || "—")) + "</td><td>" + esc(endOf(s)) + '</td><td class="mono">' + tok(s.end_tokens) + "</td></tr>").join("") +
      "</tbody></table>";
    return '<tr class="lb-prow" tabindex="0" role="button" aria-expanded="false" data-open="' + i + '" title="눌러서 상대 구성 보기">' +
      cols.map(([k]) => '<td class="c-' + k + '">' + cells[k] + "</td>").join("") + "</tr>" +
      '<tr class="lb-pdetail" id="lb-pd-' + i + '" hidden><td colspan="' + cols.length + '"><div class="lb-pdetail-body">' + kmPeople(g) + seats + "</div></td></tr>";
  }
  // 11-26: every arena game is on the people tab (v33 ... v42); the games differ, so a filter shows one game at a time
  // (or all, with a game column) and the rank counts within one game (humans.py)
  let peopleLoaded = false, people = null, peopleGame = null;
  const gameName = (v) => ((people && people.games) || []).find((x) => x.version === v)?.name || v;
  function drawPeople() {
    const box = $("lb-people"), all = people.rows || [], games = (people.games || []).filter((x) => x.n);
    if (peopleGame === null) peopleGame = (games.find((x) => x.version === "v33") || games[0] || {}).version || "all";
    const rows = peopleGame === "all" ? all : all.filter((g) => g.version === peopleGame);
    const cols = peopleGame === "all" ? [PCOLS[0], ["game", "게임", "이 판의 아레나 게임. 순위는 같은 게임 안에서 셉니다."], ...PCOLS.slice(1)] : PCOLS;
    const head = "<thead><tr>" + cols.map(([k, h, t]) => '<th class="c-' + k + '" title="' + esc(t) + '">' + esc(h) + (k === "rank" ? "" : ' <span class="lb-q" aria-hidden="true">?</span>') + "</th>").join("") + "</tr></thead>";
    const chip = (v, label, n) => '<button type="button" class="lb-gchip" data-game="' + esc(v) + '" aria-pressed="' + String(v === peopleGame) + '">' +
      esc(label) + ' <span class="mono">' + n + "</span></button>";
    box.innerHTML = '<div class="lb-sec-head"><h2 class="panel-title">사람이 둔 판</h2><span class="small muted">끝난 판 ' + all.length + "개</span></div>" +
      '<div class="lb-gfilter" role="group" aria-label="게임 고르기">' + chip("all", "전체", all.length) + games.map((x) => chip(x.version, x.name, x.n)).join("") + "</div>" +
      '<p class="small muted">아레나에서 GitHub로 로그인한 사람이 한 자리 이상 앉아 끝까지 둔 판입니다(로그인하지 않은 판은 오르지 않습니다). 한 줄이 한 판이고, 공존 지표(라운드마다 남아 있던 자리 수의 합 ÷ 4 × 라운드 수; 일찍 끝난 판의 남은 라운드는 0)가 높은 순서입니다. 게임마다 규칙이 달라서 순위는 같은 게임 안에서 셉니다. 줄을 누르면 같이 앉은 상대가 보입니다. 상대가 봇이나 다른 모델이라 모델 탭의 C와 같은 잣대로 견주지 않습니다.</p>' +
      (rows.length ? '<div class="tbl lb-tbl lb-ptbl"><table>' + head + "<tbody>" + rows.map((g) => peopleRow(g, all.indexOf(g), cols)).join("") + "</tbody></table></div>"
        : '<p class="muted">이 게임으로 끝난 판이 아직 없습니다. <a href="arena.html">아레나</a>에서 한 판을 끝까지 두면 여기에 올라옵니다.</p>');
  }
  async function loadPeople() {
    const box = $("lb-people");
    box.innerHTML = '<p class="muted">불러오는 중…</p>';
    try {
      const r = await fetch(API + "/leaderboard/humans", { cache: "no-store" });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.status);
      people = j;
      drawPeople();
      peopleLoaded = true;
    } catch (e) { box.innerHTML = '<p class="warn-text">불러오지 못했습니다: ' + esc(e.message) + "</p>"; }
  }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".lb-gchip");
    if (!b || !people) return;
    peopleGame = b.dataset.game;
    drawPeople();
  });
  function togglePeopleRow(tr) {
    const d = $("lb-pd-" + tr.dataset.open), open = d.hidden;
    d.hidden = !open;
    tr.setAttribute("aria-expanded", String(open));
  }
  document.addEventListener("click", (ev) => { const tr = ev.target.closest(".lb-prow"); if (tr) togglePeopleRow(tr); });
  document.addEventListener("keydown", (ev) => {
    const tr = ev.target.closest && ev.target.closest(".lb-prow");
    if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); togglePeopleRow(tr); }
  });
  // the tabs: models (the hero, the status line and the table) or people; the choice lives in the URL hash
  function showTab(name) {
    const people = name === "people";
    for (const b of document.querySelectorAll(".lb-tabs [data-tab]")) b.setAttribute("aria-selected", String(b.dataset.tab === name));
    for (const el of [document.querySelector(".lb-hero-row"), $("lb-status"), $("lb-sections")]) if (el) el.hidden = people;
    $("lb-people").hidden = !people;
    const vp = document.querySelector("#lb-exp-inner .vp");
    if (people && vp && vp.vp) vp.vp.pause();
    if (people && !peopleLoaded) loadPeople();
  }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".lb-tabs [data-tab]");
    if (!b) return;
    history.replaceState(null, "", b.dataset.tab === "people" ? "#people" : location.pathname + location.search);
    showTab(b.dataset.tab);
  });
  if (location.hash === "#people") showTab("people");
})();
