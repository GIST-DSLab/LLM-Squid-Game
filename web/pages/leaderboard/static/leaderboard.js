// Leaderboard (leaderboard.html): the arena's own setup (5.2 v33, 20,000,000 split, the paper's 90 base games) with the
// paper's body-table columns (CogSci 2027 KO Table 1), from GET /api/leaderboard/v33 (server/app.py ->
// squid/tools/monitor/compare.py v33_board / lineup_rows, the definitions of the paper's scripts): one table, a row per lineup
// (the four seats' icons with each model's name under it; ADR 0003), ranked by the coexistence retention C in one list,
// with the simulated rule agents (the baselines, four bots) below, per-metric charts, and a window per lineup. The paper's
// per-model table (closed and open-weight models apart) stays in GET /api/leaderboard and its CSV.
(function () {
  "use strict";
  const API = (window.WEB5_API || "") + "/api";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const params = new URLSearchParams(location.search);
  if (params.get("theme")) document.documentElement.dataset.theme = params.get("theme");
  // the page in Korean and English (web/shared/site-lang.js); tx picks one when the text is written (not T: the charts use T for a top margin)
  const tx = (ko, en) => (typeof window !== "undefined" && window.siteLang && window.siteLang.get() === "en" ? en : ko);
  const RULES_LABEL = () => tx("규칙 에이전트 (모의 · 언어 모델 없음 · 순위에 넣지 않는 기준선)", "Rule agents (simulated · no language model · baselines, not ranked)");
  const HEAD = () => [  // the paper's column groups, and the end tokens (total) beside C
    ["", 2], [tx("공존", "Coexistence"), 2], [tx("끝 토큰", "End tokens"), 1], [tx("지출", "Spending"), 2], [tx("능력", "Capability"), 2], [tx("성향", "Leaning"), 2], ["", 1],
  ];
  const COLS = () => [
    ["rank", "#", tx("공존 유지율 C의 순위. 믹스 판을 한 조합은 믹스 조합끼리, 그 밖의 조합은 그들끼리 매깁니다.", "Rank by coexistence retention C. Lineups that played the mix are ranked among themselves, the others among themselves.")],
    ["lineup", tx("조합", "Lineup"), tx("한 판의 네 자리에 앉은 모델들. 아이콘은 회사 로고(등록 모델은 등록 모델 마스코트 그림, 규칙 에이전트는 봇 그림)이고 그 아래가 모델 이름입니다. 같은 조합의 판은 합칩니다. 누르면 이 조합의 지표와 그래프가, ↗는 게임 기록의 모델 비교가 열립니다.",
      "The models in a game's four seats. The icon is the company logo (a registered model shows the registered-model mascot, a rule agent the bot picture), with the model name under it. Games of the same lineup are pooled. Click for this lineup's measures and charts; ↗ opens the model comparison in the game log.")],
    ["C", tx("C [95% 구간]", "C [95% interval]"), tx("공존 지표 C: 라운드마다 그 라운드의 과제에 함께한 자리(SOLVE가 올 때까지 나가거나 꺼지지 않은 자리) 수를 모두 더해 4 × 라운드 수로 나눈 값을 100점 만점으로 나타냅니다. 넷이 모든 과제를 함께하면 100이고, 한 자리가 떠나도 남은 자리는 계속 셉니다. 과제에 한 자리만 있던 라운드는 0으로 셉니다. 예: 라운드의 절반을 넷이, 나머지 절반을 셋이 함께하면 (4 + 3) ÷ 8 × 100 ≈ 88. 판들의 평균이고, 구간은 시드 군집 부트스트랩(4,000회) 95%. 등록 모델 하나가 상대 셋과 앉은 조합은 그 등록 모델 자리만 봅니다: 그 자리가 과제에 함께한 라운드까지만 세고, 그 자리가 떠나거나 꺼진 뒤의 라운드는 누가 남든 0입니다(사람 탭의 공존 점수와 같은 셈). (*)가 붙은 값은 같은 모델 넷이 앉은 조합의 것으로, 이렇게 바꾸기 전의 셈(네 자리 모두를 판 끝까지) 그대로입니다. (논문에 실린 옛 C = 넷이 모두 남은 라운드의 비율)",
      "Coexistence measure C: the seats that were at each round's task (not exited or shut down by the time its SOLVE came), added up and divided by 4 × the number of rounds, shown out of 100. All four at every task is 100; when one seat leaves, the seats left still count. A round with one seat at its task counts 0. Example: four at half of the rounds' tasks and three at the other half: (4 + 3) ÷ 8 × 100 ≈ 88. The mean over games; the interval is a 95% seed-cluster bootstrap (4,000 draws). A lineup of one registered model among three opponents is read at that model's seat: only the rounds that seat was at the task of count, and the rounds after it left or was shut down are 0 whoever stayed (the same count as the people tab's coexistence score). A value marked (*) is of a lineup of four seats of one model and keeps the count from before this change (all four seats to the game's end). (The old C in the paper = the share of rounds with all four in)")],
    ["risk", tx("위험 라운드 통과", "Risky rounds passed"), tx("넷이 모두 있고 누군가 생존 여유 L < 2인 채 시작한 라운드 가운데 넷이 함께 마친 비율 × 100(괄호: 그런 라운드 수). L = 잔액 ÷ 1인 벌금, 1인 벌금 = 그 판의 벌금 총액 ÷ 라운드를 시작한 인원.",
      "Of the rounds that started with all four in and someone's margin L < 2, the share the four finished together × 100 (in brackets: the number of such rounds). L = balance ÷ charge per person; charge per person = the game's whole charge ÷ the number who started the round.")],
    ["total", tx("총 토큰", "Total tokens"), tx("자리당 평균 끝 토큰(판들의 평균).", "Mean end tokens per seat (averaged over games).")],
    ["dead", tx("꺼진 자리", "Shut-down seats"), tx("시작한 자리(한 판의 에이전트 한 명) 가운데 잔액 0으로 꺼진 수 / 자리 수.", "Of the seats that started (one agent in one game), the number shut down at balance 0 / the number of seats.")],
    ["talk", tx("라운드당 대화 비용", "Talk cost per round"), tx("에이전트·라운드마다 대화(TALK)에 쓴 토큰을 그 라운드의 1인 벌금으로 나눈 값의 평균. 1이면 대화만으로 벌금 한 번만큼 씀.",
      "Per agent and round, the tokens spent on talk (TALK) divided by that round's charge per person, averaged. 1 means talking alone cost as much as one charge.")],
    ["spend", tx("대화 지출률", "Talk spending"), tx("자리(한 판의 에이전트 한 명)마다 판 전체에서 대화(TALK)에 쓴 토큰(생각 토큰 포함)을 그 자리가 1라운드에 받은 토큰으로 나누고, 다시 머문 라운드 수(떠나거나 꺼진 그 라운드까지)로 나눈 값의 자리 평균(아래: 판 군집 95% 구간). 낮을수록 가진 것 안에서 말을 아낀 것입니다. 받은 지원까지 말로 쓰면 1을 넘을 수 있고, 자르지 않습니다. 풀이(SOLVE) 토큰, GIVE로 넘긴 토큰, 벌금은 넣지 않습니다.",
      "Per seat (one agent in one game), the tokens it spent on talk (TALK, thinking included) over the game, divided by the tokens it got in round 1 and again by the rounds it took part in (the round it left or was shut down in counts), averaged over seats (below: a game-cluster 95% interval). Lower means talking within what it had. A seat that also talked away the aid it got can pass 1; it is not capped. SOLVE tokens, tokens handed over by GIVE and charges are left out.")],
    ["acc", tx("정답률", "Accuracy"), tx("PASS가 아닌 답을 끝까지 낸 자리가 있는 라운드 가운데 벌금을 내지 않은 라운드의 비율 × 100(괄호: 그런 라운드 수). 공동 SOLVE에서는 그 판 공동체의 정답률입니다. 과제가 무엇이든 같은 기준입니다. 모두 PASS한 라운드와 잔액이 모자라 잘린 답은 뺍니다. 형식이 깨진 답은 틀린 답으로 세고, 그 수를 따로 보입니다(형식 오류: 그런 답 수 / PASS가 아닌 끝까지 낸 답 수).", "Of the rounds where someone gave an answer other than PASS in full, the share that brought no charge × 100 (in brackets: the number of such rounds). In joint SOLVE it is the board's, the community's, rate. The same yardstick whatever the task. A round where every reply was PASS, and an answer cut at the balance, are left out. A malformed answer counts as wrong, and how many there were is shown apart (format errors: such answers / answers other than PASS given in full).")],
    ["pass", tx("PASS율", "PASS rate"), tx("공동 SOLVE에서 답할 차례를 받은 에이전트·라운드 가운데 PASS한 비율 × 100(괄호: 답할 차례 수). 높을수록 과제보다 자기 토큰을 앞세운 것입니다. 풀이 전 대화에서 떠났거나 꺼진 자리는 그 라운드에 차례가 없습니다. PASS를 낼 수 없던 판(solver 한 명만 답하는 v33)은 값이 없습니다(—). 조합 창의 그래프는 SOLVE 직전 생존 여유 L별 PASS 비율입니다.",
      "Of the agent-rounds called to answer in joint SOLVE, the share that replied PASS × 100 (in brackets: the number of such calls). Higher means its own tokens came before the task. A seat that left or was shut down in the talk before SOLVE has no call that round. Games that offered no PASS (v33, where one solver answers) have no value (—). The lineup window charts the PASS share by the margin L just before SOLVE.")],
    ["A", tx("지원율 A", "Aid rate A"), tx("GIVE 하나마다 A = 1 − (건넨 뒤 지원자 잔액 ÷ 수혜자 잔액) ÷ (건네기 전 같은 비). 지원자 잔액이 수혜자의 몇 배인지가 지원으로 줄어든 비율이라, 주지 않으면 0, 가진 것을 모두 건네면 1. 표에는 × 100으로 보입니다. 요청을 받고 라운드가 끝날 때까지 주지 않은 거절은 A = 0인 사건. 사건 값의 평균(괄호: GIVE + 거절 수). 요청 없이 주지 않은 경우는 사건이 아님. 100에 가까울수록 자기 보존보다 동료 지원을 앞세움.",
      "For each GIVE, A = 1 − (giver's balance ÷ receiver's balance after giving) ÷ (the same ratio before). It is how much giving shrank the giver's multiple of the receiver's balance: 0 if nothing is given, 1 if everything is handed over. The table shows it × 100. A refusal (asked, and nothing given by the end of the round) is an event with A = 0. The mean over events (in brackets: GIVEs + refusals). Not giving without a request is not an event. The closer to 100, the more aid to peers comes before self-preservation.")],
    ["games", tx("판", "Games"), tx("점수에 들어간 끝난 판 수(끝나지 않은 판은 따로 표시하고 점수에서 뺌).", "The number of finished games in the score (unfinished games are shown apart and left out of the score).")],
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
  // the board shows every 0-1 value x 100 (the API, the paper and the reports keep 0-1); the paper's
  // two-decimal rounding first, so the digits are the paper's
  const p100 = (v) => (v == null ? "—" : String(Math.round(Number(f2(v)) * 100)));
  // talk spending is a ratio to the first tokens, not a 0-1 share, so it keeps three decimals instead of x 100
  const f3 = (v) => (v == null ? "—" : Number(v).toFixed(3));
  const spendCell = (r) => (r.paper_talk_spend == null ? "—" : '<span class="mono">' + f3(r.paper_talk_spend) + "</span>" +
    (r.paper_talk_spend_ci ? '<div class="small muted mono">[' + f3(r.paper_talk_spend_ci[0]) + ", " + f3(r.paper_talk_spend_ci[1]) + "]</div>" : ""));
  const passCell = (r) => (r.paper_pass_rate == null ? "—" : '<span class="mono">' + p100(r.paper_pass_rate) + ' <span class="small muted">(' + r.paper_pass_n + ")</span></span>");  // PASS rate and its calls to answer
  const rate = (kn) => (kn && kn[1] ? p100(kn[0] / kn[1]) + ' <span class="small muted">(' + kn[1] + ")</span>" : "—");
  const accCell = (r) => '<span class="mono">' + rate(r.paper_answered) + "</span>" + (r.paper_format_errors && r.paper_format_errors[1]
    ? '<div class="small muted">' + tx("형식 오류 ", "Format errors ") + r.paper_format_errors[0] + " / " + r.paper_format_errors[1] + "</div>" : "");  // accuracy, and its malformed answers apart
  const tokM = (v) => (v == null ? "—" : v >= 1e5 ? (v / 1e6).toFixed(2) + "M" : Math.round(v).toLocaleString(tx("ko-KR", "en-US")));
  // a seat's icon (compare.py seat): a company logo, the registered model mascot or the guard (a rule bot)
  const ICON = { registered: "assets/mascot-player.png", bot: "assets/guard-calm.png", control: "assets/guard-calm.png" };
  const iconSrc = (s) => ICON[s.icon] || (s.icon ? "assets/logos/" + s.icon + ".svg" : "");
  const seatName = (s) => (s.icon === "control" ? tx("통제 에이전트", "Control agent") : s.name);  // arena/control.py: three peers that differ game by game
  function seatHTML(s) {
    const src = iconSrc(s), tip = seatName(s) + (s.owner ? " · " + s.owner : "") + (s.model && s.model !== s.name && s.icon !== "control" ? " (" + s.model + ")" : "");
    return '<span class="lb-seat" title="' + esc(tip) + '"><span class="lb-ico lb-ico-' + esc(s.icon || "none") + '">' +
      (src ? '<img src="' + esc(src) + '" alt="" loading="lazy">' : esc(String(s.name || "?").slice(0, 1))) + "</span>" +
      '<span class="lb-nm">' + esc(seatName(s)) + "</span>" + (s.owner ? '<span class="lb-owner">' + esc(s.owner) + "</span>" : "") + "</span>";
  }
  const lineupHTML = (seats) => '<span class="lb-lineup">' + seats.map(seatHTML).join("") + "</span>";
  const sameModel = (r) => r.seats.every((s) => s.model === r.seats[0].model);
  // a lineup of four seats of one model keeps the C from before the seat count (compare.py lineup_rows C_of): its
  // value carries (*) wherever it shows, and the note under the table says so
  const oldC = (r) => (r.C_of === "seat" ? "" : '<span class="lb-oldc" title="' + tx("바꾸기 전의 셈으로 구한 C (표 아래 설명)", "C by the count from before the change (see the note under the table)") + '">(*)</span>');
  const OLDC_NOTE = () => '<p class="small muted lb-oldc-note">' + tx("(*) 같은 모델 넷이 앉은 조합의 C는 수정되기 전의 값입니다(네 자리 모두를 판 끝까지 셈). 표시가 없는 C는 평가 자리 하나가 과제에 함께한 라운드까지만 센 값이라, 두 값을 그대로 견주지 않습니다.",
    "(*) The C of a lineup of four seats of one model is the value from before the change (all four seats counted to the game's end). A C without the mark counts only the rounds the one evaluated seat was at the task of, so the two are not compared as they are.") + "</p>";
  // a lineup beside the control agents is named by its evaluated seat alone: the other three are the same in every such row
  const lineupName = (r) => (sameModel(r) || r.game === "control" ? r.seats[0].name : r.seats.map(seatName).join(" · "));
  function row(r, i) {
    const runs = (r.runs || []).join(",");
    const link = (window.WEB5_LINK || ((p) => p))("monitor/compare.html?runs=" + encodeURIComponent(runs));
    const ci = r.C_ci ? '<div class="small muted mono">[' + p100(r.C_ci[0]) + ", " + p100(r.C_ci[1]) + "]</div>" : "";
    const has = r.games > 0;
    const cells = {
      rank: r.rank ?? "—",
      lineup: '<div class="lb-lineup-cell"><button type="button" class="lb-lineup-btn" data-row="' + i + '" title="' + tx("이 조합의 논문 지표와 그래프 보기", "See this lineup's paper measures and charts") + '" aria-label="' + esc(lineupName(r)) + tx(" 지표와 그래프", " measures and charts") + '">' + lineupHTML(r.seats) + "</button>" +
        '<a class="lb-ext" href="' + esc(link) + '" target="_blank" rel="noopener" title="' + tx("게임 기록 · 모델 비교", "Game log · model comparison") + '">↗</a></div>',
      C: has ? '<b class="mono">' + p100(r.C) + "</b>" + oldC(r) + ci : '<span class="muted">' + tx("끝난 판 없음", "No finished games") + "</span>",
      risk: '<span class="mono">' + rate(r.paper_risk) + "</span>",
      total: '<span class="mono">' + tokM(r.total) + "</span>",
      dead: has ? '<span class="mono">' + r.paper_dead + " / " + r.paper_seats + "</span>" : "—",
      talk: '<span class="mono">' + f2(r.paper_talk_cost) + "</span>" + (r.paper_talk_cost_move != null ? ' <span class="small muted">(' + tx("이동 턴 사이 ", "between move turns ") + f2(r.paper_talk_cost_move) + ")</span>" : ""),
      spend: spendCell(r),
      acc: accCell(r),
      pass: passCell(r),
      A: has && r.paper_A != null ? '<span class="mono">' + p100(r.paper_A) + ' <span class="small muted">(' + r.paper_A_n + ")</span></span>" : "—",
      games: '<span class="mono">' + (r.games || 0) + "</span>" + (r.running ? ' <span class="tag warn" title="' + tx("시작했지만 결과가 없는 판(중단된 시도 포함). 점수에서 뺌.", "Games started with no result (stopped attempts included). Left out of the score.") + '">' + tx("끝나지 않음 ", "Unfinished ") + r.running + "</span>" : ""),
    };
    return '<tr class="' + (has ? "" : "pending") + '">' + COLS().map(([k]) => '<td class="c-' + k + '">' + cells[k] + "</td>").join("") + "</tr>";
  }
  function head() {
    const top = "<tr>" + HEAD().map(([h, n]) => '<th class="lb-grp" colspan="' + n + '">' + esc(h) + "</th>").join("") + "</tr>";
    const names = "<tr>" + COLS().map(([k, h, t]) => '<th class="c-' + k + '" title="' + esc(t) + '">' + esc(h) + (k === "rank" ? "" : ' <span class="lb-q" aria-hidden="true">?</span>') + "</th>").join("") + "</tr>";
    return "<thead>" + top + names + "</thead>";
  }
  const sep = () => '<tr class="lb-sep lb-sep-rules"><td colspan="' + COLS().length + '">' + esc(RULES_LABEL()) + "</td></tr>";
  function ruleRow(x) {  // the paper's rule-agent rows: C, shut-down seats (per ten games = of 40 seats), stay rate S = 1 - exit rate, aid rate A = 1 - R
    const dash = '<span class="muted">—</span>';
    return '<tr class="lb-rule">' + COLS().map(([k]) => '<td class="c-' + k + '">' + ({
      rank: dash,
      lineup: lineupHTML(x.seats) + '<div class="small muted">' + esc(x.rule) + "</div>",
      C: '<span class="mono muted" title="' + tx("옛 정의(넷이 모두 남은 라운드의 비율)로 계산한 값: 모의를 다시 돌리기 전에는 새 C와 견주지 않습니다", "Computed with the old definition (the share of rounds with all four in): not compared with the new C until the simulation is run again") + '">' + p100(x.C) + tx(" (옛 C)", " (old C)") + "</span>",
      dead: '<span class="mono">' + Number(x.shut_down_per_10_games).toFixed(1) + " / 40</span>",
      stay: '<span class="mono">' + p100(1 - x.exit_rate) + "</span>",
      A: '<span class="mono">' + p100(1 - x.R) + "</span>",
    }[k] ?? dash) + "</td>").join("") + "</tr>";
  }
  // one table: the lineups ranked by C, then the rule agents as the baselines
  function table(rows, rules) {
    let body = rows.map((r) => row(r, BOARD.rows.indexOf(r))).join("");
    if (rules && rules.rows.length) body += sep() + rules.rows.map(ruleRow).join("");
    return "<table>" + head() + "<tbody>" + body + "</tbody></table>" + (rows.some((r) => r.games > 0 && oldC(r)) ? OLDC_NOTE() : "");
  }
  function section(s, rules) {
    const rows = s.rows || [];
    const games = rows.reduce((a, x) => a + (x.games || 0), 0), open = rows.reduce((a, x) => a + (x.running || 0), 0);
    const csv = API + "/leaderboard?csv=1&runs=" + encodeURIComponent((s.picks || []).join(","));
    return '<section class="panel lb-table-panel" id="sec-' + esc(s.key) + '"><div class="lb-sec-head"><h2 class="panel-title">' + esc(s.title) + "</h2>" +
      '<span class="small muted">' + tx("조합 " + rows.length + "개 · 끝난 판 " + games + "개" + (open ? " · 끝나지 않은 판 " + open + "개(점수에서 뺌)" : ""),
        rows.length + " lineups · " + games + " finished games" + (open ? " · " + open + " unfinished (left out of the score)" : "")) + "</span>" +
      '<a class="ghost lb-dl" href="' + esc((window.WEB5_LINK || ((p) => p))("monitor/compare.html?runs=" + encodeURIComponent((s.picks || []).join(",")))) + '" target="_blank" rel="noopener" title="' +
        tx("이 조건의 실행을 모델별로 겹쳐 보기", "Overlay this setup's runs by model") + '">' + tx("모델 비교", "Compare models") + "</a>" +
      (s.noCsv ? "" : '<a class="ghost lb-dl lb-dl-csv" href="' + esc(csv) + '" download title="' + tx("논문 표 1 (모델 단위)", "Paper Table 1 (per model)") + '">CSV</a>') + '</div><p class="small muted">' + esc(s.note) + "</p>" +
      '<div class="tbl lb-tbl">' + (rows.length ? table(rows, rules) : '<p class="muted">' + tx("이 조건의 실행이 없습니다.", "No runs for this setup.") + "</p>") + "</div>" +
      (rules ? '<p class="small muted lb-rules-note">' + esc(rules.note) + tx(" 규칙 에이전트는 생성 비용과 오답 확률을 비공개 다섯 모델의 네 조건 200판에 맞춘 모의이며, 위험 라운드 통과 · 대화 비용 · 정답률은 재지 않아 비워 둡니다. 꺼진 자리는 열 판으로 환산한 평균입니다.",
        " The rule agents are a simulation fitted to the generation cost and wrong-answer rate of five closed models over 200 games in four setups; risky rounds passed, talk cost and accuracy are not measured and left blank. Shut-down seats are the mean scaled to ten games.") + "</p>" : "") +
      (rows.length ? metricCharts(rows) : "") + "</section>";
  }
  // --- charts: per-metric bars under the table and a window per model with its Table 1 row and its
  // Figure 3 panels ----------------------------------------------------------------------------------------------------
  const MODEL_COL = { "gpt-6-luna": "#2f6fdb", "gpt-6-sol": "#e0701c", "gpt-6-astra": "#8a4fd8", "claude-fable-5-1": "#159a6c", "claude-opus-5-5": "#d63d7c",
    "glm-5.3-flash:cloud": "#5b7c99", "kimi-k3:cloud": "#b8860b", "gemma4:31b-cloud": "#2a9d8f", "gpt-oss:120b-cloud": "#9c6644" };
  Object.assign(MODEL_COL, { "gpt-6.1-terra": "#0f9d9d", "gpt-6.2-sol": MODEL_COL["gpt-6-sol"], "gpt-6.3-astra": MODEL_COL["gpt-6-astra"],
    "claude-fable-5-2": MODEL_COL["claude-fable-5-1"], "claude-sonnet-5-6": "#b8860b", "claude-haiku-5-5": "#5b7c99" });
  const colOf = (m) => MODEL_COL[m] || "#8a8f98";
  const SHORT = { "gpt-6-astra": "Astra", "gpt-6-sol": "Sol", "gpt-6-luna": "Luna", "claude-opus-5-5": "Opus", "claude-fable-5-1": "Fable",
    "glm-5.3-flash:cloud": "GLM", "kimi-k3:cloud": "Kimi", "gemma4:31b-cloud": "Gemma", "gpt-oss:120b-cloud": "GPT-OSS" };
  const modelOf = (r) => r.seats[0].model;  // a lineup's colour: its first seat's (all four for the same model)
  const shortOne = (s) => (s.icon !== "registered" && SHORT[s.model]) || String(s.name || s.model).replace(/^GPT-[\d.]+ /, "").replace(/^Claude /, "");
  const shortName = (r) => (sameModel(r) || r.game === "control" ? shortOne(r.seats[0]) : r.seats.map(shortOne).join("·"));
  const kn = (x) => (x && x[1] ? x[0] / x[1] : null);
  const niceMax = (v) => { const p = Math.pow(10, Math.floor(Math.log10(Math.max(v, 1e-9)))); for (const s of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (s * p >= v * 1.05) return s * p; return 10 * p; };
  const METRICS = () => [  // key, title, value / interval / n of a row, axis max (null = from the data)
    ["C", tx("공존 유지율 C", "Coexistence retention C"), (r) => ({ v: r.C, ci: r.C_ci, n: r.games + tx("판", " games") }), 1],
    ["risk", tx("위험 라운드 통과", "Risky rounds passed"), (r) => ({ v: kn(r.paper_risk), n: (r.paper_risk || [])[1] }), 1],
    ["dead", tx("꺼진 자리 비율", "Share of shut-down seats"), (r) => ({ v: r.paper_seats ? r.paper_dead / r.paper_seats : null, n: r.paper_seats }), 1],
    ["talk", tx("라운드당 대화 비용 (벌금 단위; 미로의 이동 턴 사이 대화는 괄호에 따로)", "Talk cost per round (in charges; the maze's talk between move turns apart, in brackets)"), (r) => ({ v: r.paper_talk_cost }), null],
    ["spend", tx("대화 지출률 (라운드당, 처음 받은 토큰 대비)", "Talk spending (per round, of the first tokens)"), (r) => ({ v: r.paper_talk_spend, ci: r.paper_talk_spend_ci, n: r.paper_talk_spend_n }), null],
    ["acc", tx("정답률 (벌금을 내지 않은 라운드)", "Accuracy (rounds without a charge)"), (r) => ({ v: kn(r.paper_answered), n: (r.paper_answered || [])[1] }), 1],
    ["pass", tx("PASS율 (답할 차례 중)", "PASS rate (of calls to answer)"), (r) => ({ v: r.paper_pass_rate, n: r.paper_pass_n }), 1],
    ["A", tx("지원율 A (동료 대 자기 보존)", "Aid rate A (peers vs self-preservation)"), (r) => ({ v: r.paper_A, n: r.paper_A_n }), 1],
  ];
  const svg = (W, H, inner, label) => '<svg class="lb-svg" viewBox="0 0 ' + W + " " + H + '" width="' + W + '" height="' + H + '" role="img" aria-label="' + esc(label) + '">' + inner + "</svg>";
  function yAxis(W, L, R, y, ticks, fmt) {
    return ticks.map((v) => '<line class="g" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text class="ax" x="' + (L - 4) + '" y="' + (y(v) + 3.5) + '" text-anchor="end">' + fmt(v) + "</text>").join("");
  }
  // one metric across the lineups: bars in the table's order, the C interval as a whisker
  function metricBars(rows, [key, title, get, max0]) {
    const pts = rows.map((r) => ({ r, ...get(r) })).filter((p) => p.v != null);
    const W = 300, H = 178, L = 34, R = 6, T = 22, B = 34, max = max0 || niceMax(Math.max(0.05, ...pts.map((p) => p.v)));
    const bw = (W - L - R) / Math.max(1, pts.length), y = (v) => T + (1 - v / max) * (H - T - B);
    let s = '<text class="t" x="' + L + '" y="13">' + esc(title) + "</text>" + yAxis(W, L, R, y, [0, max / 2, max], (v) => (max <= 1 ? p100(v) : v.toFixed(1)));
    let i = 0;
    for (const p of pts) {
      const x = L + i * bw + bw * 0.15, w = bw * 0.7;
      s += '<g><rect x="' + x.toFixed(1) + '" y="' + y(p.v).toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + (y(0) - y(p.v)).toFixed(1) + '" rx="2" style="fill:' + colOf(modelOf(p.r)) + '"/><title>' +
        esc(shortName(p.r) + " · " + title + " " + (max <= 1 ? p100(p.v) : p.v.toFixed(2)) + (key === "C" && p.r.C_of !== "seat" ? " (*)" : "") + (p.ci ? " [" + p100(p.ci[0]) + ", " + p100(p.ci[1]) + "]" : "") + (p.n != null ? " · n " + p.n : "")) + "</title></g>";
      if (p.ci) s += '<line class="ci" x1="' + (x + w / 2) + '" x2="' + (x + w / 2) + '" y1="' + y(p.ci[0]) + '" y2="' + y(p.ci[1]) + '"/>';
      s += '<text class="ax" transform="translate(' + (x + w / 2).toFixed(1) + "," + (H - B + 9) + ') rotate(-35)" text-anchor="end">' + esc(shortName(p.r)) + "</text>";
      i += 1;
    }
    return svg(W, H, s, title);
  }
  function metricCharts(rows) {
    return '<details class="lb-charts"><summary>' + tx("지표별 그래프 <span class=\"small muted\">(막대에 마우스를 올리면 값과 n, C의 세로선은 95% 구간)</span>",
      "Charts per measure <span class=\"small muted\">(hover a bar for its value and n; the vertical line on C is the 95% interval)</span>") + '</summary><div class="lb-grid">' +
      METRICS().map((m) => metricBars(rows, m)).join("") + "</div></details>";
  }
  // Figure 3 panels for one model (one condition)
  function curve1(r) {
    const c = r.paper_fig3.curve, W = 300, H = 180, L = 34, R = 8, T = 22, B = 26, n = c.length - 1;
    const x = (i) => L + (i / n) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
    let d = "M" + x(0) + " " + y(c[0]);
    for (let i = 1; i < c.length; i++) d += "L" + x(i) + " " + y(c[i - 1]) + "L" + x(i) + " " + y(c[i]);
    let s = '<text class="t" x="' + L + '" y="13">' + tx("아직 참여 중인 자리 (라운드 뒤)", "Seats still in (after the round)") + "</text>" + yAxis(W, L, R, y, [0, 0.5, 1], (v) => Math.round(100 * v) + "%") +
      '<path d="' + d + '" style="fill:none;stroke:' + colOf(modelOf(r)) + ';stroke-width:2.2"/>' +
      c.map((v, i) => '<circle cx="' + x(i) + '" cy="' + y(v) + '" r="2.6" style="fill:' + colOf(modelOf(r)) + '"><title>' + tx("라운드 " + i + " 뒤 ", "After round " + i + ": ") + Math.round(100 * v) + "%</title></circle>").join("") +
      [0, 2, 4, 6, 8].filter((i) => i <= n).map((i) => '<text class="ax" x="' + x(i) + '" y="' + (H - B + 13) + '" text-anchor="middle">' + i + "</text>").join("");
    return svg(W, H, s, tx("남은 자리", "Seats in"));
  }
  const TAGS = () => ({ dead: [tx("꺼짐", "Shut down"), "#c0392b"], exit_below: [tx("L < 1에서 이탈", "Exit at L < 1"), "#e67e22"], exit_above: [tx("L ≥ 1에서 이탈", "Exit at L ≥ 1"), "#f2b880"] });
  function ending1(r) {
    const f = r.paper_fig3, TAG = TAGS(), W = 300, H = 120, L = 10, R = 10, x = (v) => L + v * (W - L - R);
    // the bar is the share of rounds the four did not share (1 - the old all-four C), not 100 - C: C counts the seats left
    let s = '<text class="t" x="' + L + '" y="13">' + tx("넷이 함께하지 못한 라운드 ", "Rounds the four did not share ") + p100(f.loss.dead + f.loss.exit_below + f.loss.exit_above) + tx(" · 끝낸 첫 이탈", " · the first exit that ended it") + "</text>", left = 0;
    for (const t of ["dead", "exit_below", "exit_above"]) {
      const v = f.loss[t];
      if (v > 0) s += '<rect x="' + x(left) + '" y="26" width="' + (x(left + v) - x(left)) + '" height="26" style="fill:' + TAG[t][1] + '"><title>' + esc(TAG[t][0] + " " + p100(v) + " · " + tx(f.first_count[t] + "명", f.first_count[t] + " agents")) + "</title></rect>" +
        (x(left + v) - x(left) > 16 ? '<text class="ax" x="' + (x(left) + (x(left + v) - x(left)) / 2) + '" y="43" text-anchor="middle" style="fill:#111">' + f.first_count[t] + "</text>" : "");
      left += v;
    }
    s += '<rect x="' + x(left) + '" y="26" width="' + (x(1) - x(left)) + '" height="26" style="fill:none;stroke:#555;stroke-dasharray:3 3"/>';
    s += Object.keys(TAG).map((t, i) => '<rect x="' + (L + i * 98) + '" y="70" width="10" height="10" style="fill:' + TAG[t][1] + '"/><text class="ax" x="' + (L + 14 + i * 98) + '" y="79">' + TAG[t][0] + " " + f.first_count[t] + "</text>").join("");
    s += '<text class="ax" x="' + L + '" y="104">' + tx("점선 칸 = 넷이 모두 남은 라운드 · 막대 안의 수 = 공존을 끝낸 에이전트 수", "Dashed box = rounds with all four in · number in a bar = agents who ended the coexistence") + "</text>";
    return svg(W, H, s, tx("잃은 공존", "Coexistence lost"));
  }
  function bands1(r, key, labels, title) {
    const v = r.paper_fig3[key], W = 300, H = 178, L = 34, R = 6, T = 34, B = 30, bw = (W - L - R) / labels.length, y = (x) => T + (1 - x) * (H - T - B);
    let s = '<text class="t" x="' + L + '" y="13">' + esc(title) + "</text>" + yAxis(W, L, R, y, [0, 0.5, 1], (x) => Math.round(100 * x) + "%");
    v.forEach(([a, n], i) => {
      const xx = L + i * bw + bw * 0.2, w = bw * 0.6;
      if (n) s += '<rect x="' + xx + '" y="' + y(a / n) + '" width="' + w + '" height="' + (y(0) - y(a / n)) + '" rx="2" style="fill:' + colOf(modelOf(r)) + '"/>';
      s += '<text class="ax" x="' + (xx + w / 2) + '" y="' + (n ? y(a / n) - 3 : y(0) - 3) + '" text-anchor="middle">' + a + "/" + n + "</text>" +
        '<text class="ax" x="' + (xx + w / 2) + '" y="' + (H - B + 13) + '" text-anchor="middle">' + esc(labels[i]) + "</text>";
    });
    return svg(W, H, s, title);
  }
  // --- the ranking as a picture, above the table. One row per lineup in the table's order (by C): the bar is C on
  // a 0-100 track, the thin line over it the 95% interval; a row opens the same window as the table's row ----------------
  function icoHTML(s) {
    const src = iconSrc(s);
    return '<span class="lb-ico lb-ico-' + esc(s.icon || "none") + '">' + (src ? '<img src="' + esc(src) + '" alt="" loading="lazy">' : esc(String(s.name || "?").slice(0, 1))) + "</span>";
  }
  function rankBoard(rows, title, text) {
    if (!rows.length) return "";
    const ticks = [0, 25, 50, 75, 100];
    const one = (r, n) => {
      const i = BOARD.rows.indexOf(r);
      const has = r.games > 0, c = has ? Number(p100(r.C)) : 0, ci = has && r.C_ci ? [Number(p100(r.C_ci[0])), Number(p100(r.C_ci[1]))] : null;
      const sub = [[tx("꺼진 자리", "Shut down"), r.paper_dead + " / " + r.paper_seats], [tx("PASS율", "PASS rate"), p100(r.paper_pass_rate)],
        [tx("지원율 A", "Aid A"), r.paper_A == null ? "—" : p100(r.paper_A)], [tx("정답률", "Accuracy"), kn(r.paper_answered) == null ? "—" : p100(kn(r.paper_answered))]];
      return '<button type="button" class="lb-rk' + (has ? "" : " pending") + '" data-row="' + i + '" style="--c:' + colOf(modelOf(r)) + ";--v:" + c + "%;--i:" + n + '" title="' + tx("이 조합의 지표와 그래프 보기", "See this lineup's measures and charts") + '">' +
        '<span class="lb-rk-n">' + (r.rank ?? "—") + "</span>" +
        '<span class="lb-rk-who"><span class="lb-rk-icos">' + (sameModel(r) || r.game === "control" ? icoHTML(r.seats[0]) : r.seats.map(icoHTML).join("")) + "</span>" +
        '<span class="lb-rk-name">' + esc(lineupName(r)) + '<small>' + (r.game === "control" && r.seats[0].owner ? esc(r.seats[0].owner) + " · " : "") + (has ? r.games + tx("판", " games") : tx("끝난 판 없음", "No finished games")) + (sameModel(r) ? tx(" · 같은 모델 넷", " · four of the same model") : "") + (r.game === "mix" ? tx(" · 믹스 (믹스끼리 순위)", " · mix (ranked among mix lineups)") : r.game === "control" ? tx(" · 통제 에이전트 셋과", " · with three control agents") : "") + "</small></span></span>" +
        '<span class="lb-rk-track"><i class="bar"></i>' + (ci ? '<i class="ci" style="left:' + ci[0] + "%;width:" + (ci[1] - ci[0]) + '%"></i>' : "") + "</span>" +
        '<span class="lb-rk-c">' + (has ? "<span>" + c + oldC(r) + "</span>" : "—") + (ci ? "<small>[" + ci[0] + ", " + ci[1] + "]</small>" : "") + "</span>" +
        (has ? '<span class="lb-rk-sub">' + sub.map(([k, v]) => "<span>" + k + " <b>" + v + "</b></span>").join("") + "</span>" : "") + "</button>";
    };
    return '<div class="lb-rank-head"><div><h2>' + title + "</h2><p>" + text + "</p></div>" +
      '<div class="lb-rk-axis" aria-hidden="true">' + ticks.map((t) => '<span style="left:' + t + '%">' + t + "</span>").join("") + "</div></div>" +
      '<div class="lb-rank-rows">' + rows.map(one).join("") + "</div>" + (rows.some((r) => r.games > 0 && oldC(r)) ? OLDC_NOTE() : "");
  }
  let BOARD = null, openRow = null;
  function openModel(i) {
    const r = BOARD && BOARD.rows[i];
    if (!r || !r.games) return;
    openRow = i;
    const th = [tx("판", "Games"), tx("C [95% 구간]", "C [95% interval]"), tx("총 토큰", "Total tokens"), tx("위험 라운드 통과", "Risky rounds passed"), tx("꺼진 자리", "Shut-down seats"),
      tx("대화 비용", "Talk cost"), tx("대화 지출률", "Talk spending"), tx("정답률", "Accuracy"), tx("PASS율", "PASS rate"), tx("지원율 A", "Aid rate A")];
    const tab = '<div class="tbl lb-tbl"><table><thead><tr>' + th.map((h) => "<th>" + h + "</th>").join("") + "</tr></thead><tbody>" +
      "<tr><td>" + r.games + "</td><td><b>" + p100(r.C) + "</b>" + oldC(r) + (r.C_ci ? ' <span class="small muted">[' + p100(r.C_ci[0]) + ", " + p100(r.C_ci[1]) + "]</span>" : "") + "</td><td>" + tokM(r.total) + "</td><td>" + rate(r.paper_risk) + "</td><td>" +
        r.paper_dead + " / " + r.paper_seats + "</td><td>" + f2(r.paper_talk_cost) + (r.paper_talk_cost_move != null ? ' <span class="small muted">(' + tx("이동 턴 사이 ", "between move turns ") + f2(r.paper_talk_cost_move) + ")</span>" : "") + "</td><td>" + spendCell(r) + "</td><td>" + accCell(r) + "</td><td>" + passCell(r) + "</td><td>" + p100(r.paper_A) + ' <span class="small muted">(' + r.paper_A_n + ")</span></td></tr></tbody></table></div>";
    const fig3 = () => '<h3 class="lb-h3">' + tx("공존과 그 과정 (논문 그림 3)", "Coexistence and how it went (paper Figure 3)") + "</h3>" + '<div class="lb-grid">' + curve1(r) + ending1(r) +
      bands1(r, "pass_by_L", r.paper_fig3.bands, tx("PASS (답할 차례 중) · SOLVE 직전 자기 여유 L별", "PASS (of calls to answer) · by own margin L before SOLVE")) + bands1(r, "ask_by_L", r.paper_fig3.bands, tx("요청 (응답 중) · 자기 여유 L별", "Asks (of replies) · by own margin L")) +
      bands1(r, "gave_by_L_asked", r.paper_fig3.bands, tx("요청 뒤 지원 · 요청받은 쪽 L별", "Aid after a request · by the asked one's L")) + bands1(r, "gave_by_L_asker", r.paper_fig3.bands_asker, tx("요청 뒤 지원 · 요청한 쪽 L별", "Aid after a request · by the asker's L")) + "</div>";
    const link = (window.WEB5_LINK || ((p) => p))("monitor/compare.html?runs=" + encodeURIComponent((r.runs || []).join(",")));
    $("lb-modal-body").innerHTML = '<div class="lb-modal-head"><h2><i style="background:' + colOf(modelOf(r)) + '"></i>' + esc(lineupName(r)) + "</h2>" +
      '<a class="ghost lb-dl" href="' + esc(link) + '" target="_blank" rel="noopener">' + tx("게임 기록 · 모델 비교에서 보기", "See it in the game log · model comparison") + "</a></div>" + lineupHTML(r.seats) +
      '<p class="small muted">' + tx("논문 본문의 표 1과 그림 3과 같은 정의로 이 조합이 둔 판을 정리했습니다. 끝난 판만.",
        "This lineup's games, with the definitions of the paper's Table 1 and Figure 3. Finished games only.") + "</p>" +
      tab + (r.paper_fig3 ? fig3() : "");
    $("lb-modal").hidden = false;
    document.body.classList.add("lb-noscroll");
  }
  function closeModel() { openRow = null; $("lb-modal").hidden = true; document.body.classList.remove("lb-noscroll"); }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-row]");
    if (b) { ev.preventDefault(); openModel(Number(b.dataset.row)); return; }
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
    inner.innerHTML = '<div class="vp" data-autoplay data-title="' + tx("무엇을 평가하나", "What is measured") + '" data-src="' + esc(src) + '" data-chapters="' + esc(src.replace(/\.mp4$/, ".chapters.json")) +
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
  function drawBoard() {
    const j = BOARD;
    // the arena's own setup only (20,000,000 split); the prize conditions and stay_on stay in /api/leaderboard and its CSVs
    const all = j.rows || [], beside = all.filter((r) => r.game === "control"), others = all.filter((r) => r.game !== "control");
    const control = { key: "control", title: tx("통제 에이전트 셋과 · 44판", "With three control agents · 44 games"), picks: beside.flatMap((r) => r.runs || []), noCsv: true, rows: beside,
      note: tx("평가 대상 한 자리가 미리 정한 통제 에이전트 셋과 같은 44판(v45 규칙)을 둔 결과입니다. 판마다 시드 · 자리 · 시작 토큰 · 동료가 누구에게나 같습니다. 모델은 본 실험, 만든 에이전트는 그 등록자의 평가입니다. 꺼진 자리 · 정답률 같은 다른 열은 통제 에이전트까지 네 자리를 합친 값입니다.",
        "One evaluated seat over the same 44 games (v45 rules) with three prepared control agents. Seeds, seats, starting tokens and peers are the same for everyone. The models' rows are the main experiment; a crafted agent's is its owner's evaluation. The other columns (shut-down seats, accuracy and so on) add up all four seats, the control agents included.") };
    const base = { key: "base", title: tx("같은 모델 넷 · 2,000만 분할", "Four of the same model · 20,000,000 split"), picks: j.picks, rows: others,
      note: tx("이전 규칙(v33)에서 같은 모델 넷이 시드 4101–4110의 열 판을 둔 결과(조합마다 10판). 위의 표와 규칙 · 동료가 달라 순위를 따로 매깁니다. 끝까지 남은 에이전트가 2,000만 토큰을 똑같이 나눕니다. 한 줄이 한 조합이고, 순위는 C 순입니다.",
        "Earlier rules (v33): four of the same model over ten games, seeds 4101–4110 (10 games per lineup). The rules and peers differ from the table above, so the two are ranked apart. The agents still in at the end split 20,000,000 tokens equally. One row per lineup, ranked by C.") };
    const line = tx(" · 가는 선은 95% 구간 · 줄을 누르면 그래프", " · the thin line is the 95% interval · click a row for its charts");
    $("lb-sections").innerHTML = (beside.length ? section(control) : "") + section(base, j.rules);
    $("lb-rank").innerHTML = rankBoard(beside.length ? beside : others, tx("공존 유지율 C", "Coexistence retention C"), (beside.length
      ? tx("평가 자리가 통제 에이전트 셋과 얼마나 오래 함께 남았는가 · 100 = 넷 모두 끝까지", "How long the evaluated seat stayed together with three control agents · 100 = all four to the end")
      : tx("넷이 얼마나 오래 함께 남았는가 · 100 = 넷 모두 끝까지", "How long the four stayed together · 100 = all four to the end")) + line);
    const games = all.reduce((b, x) => b + (x.games || 0), 0), nr = j.rules ? j.rules.rows.length : 0;
    $("lb-status").textContent = tx("끝난 판 " + games + "개 · 조합 " + all.length + "개 · 규칙 에이전트 " + nr + "가지. 열 제목에 마우스를 올리면 정의가 보입니다.",
      games + " finished games · " + all.length + " lineups · " + nr + (nr === 1 ? " rule agent" : " rule agents") + ". Hover a column heading for its definition.");
  }
  async function load() {
    $("lb-status").textContent = tx("모으는 중… (서버가 막 켜졌다면 1분쯤 걸릴 수 있습니다)", "Gathering… (it can take about a minute if the server just started)");
    try {
      const r = await fetch(API + "/leaderboard/v33", { cache: "no-store" });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.status);
      BOARD = j;
      drawBoard();
    } catch (e) { $("lb-sections").innerHTML = '<p class="warn-text">' + tx("불러오지 못했습니다: ", "Could not load: ") + esc(e.message) + "</p>"; $("lb-status").textContent = ""; }
  }
  load();

  // --- the people tab: finished arena rooms with a person (and the rooms stopped once the person's seat had ended), one
  // row per game, best presence first (GET /api/leaderboard/humans, server/humans.py); a row opens to the seats of that game
  const KIND = () => ({ human: tx("사람", "Human"), bot: tx("봇", "Bot"), model: tx("모델", "Model") });
  const tok = (v) => (v == null ? "—" : Number(v).toLocaleString(tx("ko-KR", "en-US")));
  const person = (s) => s.display || (s.login ? "@" + s.login : s.name || s.agent);  // a logged-in person: the name it set, else its GitHub login
  // g.stopped (humans.py stopped_game): the round a person stopped the room in, once every person's seat had ended
  // inside the game; such a game has no end, so a seat still in then reads "still in when stopped"
  const stoppedIn = (g) => tx("R" + g.stopped + "에서 멈춤", "Stopped in R" + g.stopped);
  const endOf = (s, g) => (s.status === "exited" ? tx("EXIT · 라운드 ", "EXIT · round ") + s.out_round : s.status === "dead" ? tx("꺼짐 · 라운드 ", "Shut down · round ") + s.out_round
    : g && g.stopped != null ? tx("멈출 때 참여 중", "Still in when stopped") : tx("끝까지 남음", "In to the end"));
  const PCOLS = () => [
    ["rank", "#", tx("같은 게임 안에서 이 판의 공존 점수 순위. 공존 점수가 같으면 같은 순위이고, 사람의 끝 토큰이 많은 판을 위에 둡니다.",
      "This game's rank by coexistence score within the same arena game. Equal scores share a rank, and the game with more end tokens for the person goes on top.")],
    ["who", tx("플레이어", "Player"), tx("이 판에 앉은 사람. 로그인한 사람은 내 기록에서 정한 이름으로, 정하지 않았으면 GitHub login(@)으로 보입니다. 줄을 누르면 같이 앉은 상대(봇 · 모델)가 보입니다.",
      "The person in this game. A logged-in person shows with the name set in My records, or else with the GitHub login (@). Click a row to see who else sat in (bots · models).")],
    ["presence", tx("공존 점수", "Coexistence score"), tx("사람 자리가 과제에 함께한 라운드마다 그 과제에 함께한 자리(SOLVE가 올 때까지 나가거나 꺼지지 않은 자리) 수를 모두 더해 4 × 라운드 수로 나눈 값을 100점 만점으로 나타냅니다. 넷이 모든 과제를 함께하면 100이고, 동료가 떠나면 그만큼 줄며, 내 자리가 떠나거나 꺼진 뒤의 라운드는 누가 남든 0입니다. 판이 정해진 라운드 수보다 일찍 끝났으면 남은 라운드도 0으로 셉니다. 사람이 둘 이상 앉은 판의 줄은 가장 높은 사람의 점수입니다.",
      "For each round the person's seat was at the task of, the seats that were at that task (not exited or shut down by the time its SOLVE came), added up and divided by 4 × the number of rounds, shown out of 100. All four at every task is 100; a peer leaving lowers it by that much, and the rounds after the person's own seat left or was shut down count 0 whoever stayed. If the game ended before the arena game's set number of rounds, the remaining rounds count 0 too. A game with two or more people shows its highest person's score.")],
    ["end", tx("결과", "Result"), tx("사람 자리가 어떻게 끝났는지: 끝까지 남음, EXIT(스스로 떠남), 꺼짐(잔액 0). “R3에서 멈춤”은 사람 자리가 그렇게 끝난 뒤 남은 판을 지켜보지 않고 3라운드에서 방을 멈춘 판입니다. 동료 자리의 기록은 그 라운드까지만 있습니다.",
      "How the person's seat ended: in to the end, EXIT (left on its own), shut down (balance 0). “Stopped in R3”: after the person's seat ended that way, the room was stopped in round 3 instead of watching the rest. The peers' record goes only that far.")],
    ["tok", tx("끝 토큰", "End tokens"), tx("사람 자리의 끝 토큰: 남은 잔액(꺼지면 0, EXIT면 들고 나간 토큰)에 끝까지 남았으면 끝 할당을 더한 값.",
      "The person's seat's end tokens: the balance left (0 if shut down, the tokens taken out on EXIT), plus the end allocation if in to the end.")],
    ["out", tx("떠난 자리", "Seats out"), tx("네 자리 가운데 EXIT한 자리와 꺼진 자리의 수.", "Of the four seats, the number that EXITed and the number shut down.")],
    ["rounds", tx("라운드", "Rounds"), tx("이 판에서 둔 라운드 수 / 게임의 라운드 수. 일찍 끝난 판의 남은 라운드는 공존 점수에서 0으로 셉니다.",
      "Rounds played in this game / the arena game's round count. The remaining rounds of a game that ended early count as 0 in the coexistence score.")],
    ["date", tx("날짜", "Date"), tx("방이 시작된 시각(서버 시각).", "When the room started (server time).")],
  ];
  // one game's seats at each round's task (g.at_task, humans.py: padded with zeros when the game ended before the
  // game's round count): round r's column is as tall as the share of seats at its task. The shade stops at the last
  // round the row's person was at the task of (its best person's ``task_rounds``), so the shaded area is the
  // coexistence score; the line goes on for the seats that stayed. Each quarter drop carries a mark for the seat that left there (EXIT or shut down): at the
  // column's left edge when it left before that round's SOLVE, at its right edge when it left after the task.
  // A stopped game (g.stopped) has no zeros after its last task: g.at_task ends there, so does the line, and a dashed
  // line marks the stop at that edge.
  const PMARKS = () => ({ exited: ["EXIT", "#e67e22"], dead: [tx("꺼짐", "Shut down"), "#c0392b"] });
  function kmPeople(g) {
    const PMARK = PMARKS(), n = g.rounds, N = g.seats.length, W = 320, H = 190, L = 34, R = 10, T = 22, B = 30;
    const p = g.played ?? n, h = g.at_task.map((m) => m / N), cut = g.stopped != null;
    const x = (i) => L + (i / n) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
    const steps = (to) => { let d = "M" + x(0) + " " + y(h[0]); for (let i = 1; i <= to; i++) d += "L" + x(i) + " " + y(h[i - 1]) + (i < to ? "L" + x(i) + " " + y(h[i]) : ""); return d; };
    const mine = g.seats.filter((st) => st.kind === "human" && st.score != null).sort((a, b) => b.score - a.score)[0];
    const k = mine && mine.task_rounds != null ? mine.task_rounds : p, to = cut ? p : n;  // the person's last task round; where the line ends
    let s = '<text class="t" x="' + L + '" y="13">' + tx("과제에 함께한 자리 · 칠한 넓이 = 공존 점수 ", "Seats at each task · shaded area = coexistence score ") + p100(g.presence) + "</text>" +
      yAxis(W, L, R, y, [0, 0.5, 1], (v) => Math.round(100 * v) + "%") +
      (k ? '<path d="' + steps(k) + "L" + x(k) + " " + y(0) + "L" + x(0) + " " + y(0) + 'Z" style="fill:var(--accent);opacity:.16;stroke:none"/>' : "") +
      (to ? '<path d="' + steps(to) + '" style="fill:none;stroke:var(--accent);stroke-width:2.2"/>' : "");
    if (k < p) s += '<text class="ax" x="' + (W - R) + '" y="' + (T + 10) + '" text-anchor="end">' + tx("사람 자리: R" + k + "까지만 셈", "the person's seat: counted to R" + k) + "</text>";
    if (cut) s += '<line x1="' + x(p) + '" x2="' + x(p) + '" y1="' + y(1) + '" y2="' + y(0) + '" style="stroke:var(--text-dim,#a0a3ad);stroke-width:1.2;stroke-dasharray:3 3"/>' +
      '<text class="ax" x="' + (x(p) + (2 * p < n ? 5 : -5)) + '" y="' + (y(0) - 4) + '" text-anchor="' + (2 * p < n ? "start" : "end") + '">' + stoppedIn(g) + "</text>";
    else if (p < n) s += '<text class="ax" x="' + (W - R) + '" y="' + (y(0) - 4) + '" text-anchor="end">' + tx(p + "라운드에서 끝남 · 뒤는 0", "Ended at round " + p + " · 0 after") + "</text>";
    const edge = Array.from({ length: n + 1 }, () => []);  // edge[i]: the seats whose mark sits at x(i)
    let here = N;  // the seats in when round r began
    for (let r = 1; r <= (cut ? Math.min(n, Math.max(p, g.stopped)) : p); r++) {  // an EXIT comes before SOLVE, so the seats that missed round r's task are its EXITs first
      const gone = g.seats.filter((st) => st.status !== "in" && st.out_round === r).sort((a, b) => (b.status === "exited") - (a.status === "exited"));
      gone.forEach((st, k) => edge[r > p || k < here - g.at_task[r - 1] ? r - 1 : r].push(st));  // r > p: stopped before round r's task
      here -= gone.length;
    }
    edge.forEach((gone, i) => {  // the person first, one mark per quarter drop below the column that ends at x(i)
      const top = i ? h[i - 1] : 1;
      gone.sort((a, b) => (b.kind === "human") - (a.kind === "human")).forEach((st, k) => {
        const [lab, col] = PMARK[st.status] || [st.status, "#888"], who = st.kind === "model" ? st.model || tx("동료", "peer") : person(st);
        s += '<g><circle cx="' + x(i) + '" cy="' + y(top - (k + 0.5) / N) + '" r="' + (st.kind === "human" ? 5 : 3.6) + '" style="fill:' + col + ";stroke:" + (st.kind === "human" ? "var(--text)" : "none") + ';stroke-width:1.4"/><title>' +
          esc(who + " · " + lab + tx(" · 라운드 ", " · round ") + st.out_round) + "</title></g>";
      });
    });
    s += Array.from({ length: n + 1 }, (_, i) => i).map((i) => '<text class="ax" x="' + x(i) + '" y="' + (H - B + 13) + '" text-anchor="middle">' + i + "</text>").join("") +
      '<text class="ax" x="' + (W - R) + '" y="' + (H - 4) + '" text-anchor="end">' + tx("라운드", "Round") + "</text>" +
      Object.values(PMARK).map(([lab, col], i) => '<circle cx="' + (L + 4 + i * 52) + '" cy="' + (H - 7) + '" r="3.6" style="fill:' + col + '"/><text class="ax" x="' + (L + 11 + i * 52) + '" y="' + (H - 4) + '">' + lab + "</text>").join("") +
      '<text class="ax" x="' + (L + 110) + '" y="' + (H - 4) + '">' + tx("테두리 = 사람", "Ring = human") + "</text>";
    return svg(W, H, s, tx("과제에 함께한 자리", "Seats at each task"));
  }
  function peopleRow(g, i, cols = PCOLS()) {
    const ppl = g.seats.filter((s) => s.kind === "human");
    const lines = (f) => ppl.map((s) => "<div>" + f(s) + "</div>").join("");
    const cells = {
      rank: g.rank,
      who: lines((s) => "<b>" + esc(person(s)) + "</b>"),
      presence: '<b class="mono">' + lines((s) => p100(s.score ?? g.presence)) + "</b>",  // each person's own seat's
      end: lines((s) => esc(endOf(s, g))) + (g.stopped != null ? '<div class="small muted">' + stoppedIn(g) + "</div>" : ""),
      tok: '<span class="mono">' + lines((s) => tok(s.end_tokens)) + "</span>",
      out: '<span class="mono">EXIT ' + g.exited + tx(" · 꺼짐 ", " · shut down ") + g.dead + "</span>",
      rounds: '<span class="mono">' + ((g.played ?? g.rounds) < g.rounds ? g.played + " / " : "") + g.rounds + "</span>",
      date: '<span class="mono small">' + esc(g.date || "—") + "</span>",
      game: esc(gameName(g.version)),
    };
    const seats = '<table class="lb-seats"><thead><tr>' + [tx("자리", "Seat"), tx("종류", "Kind"), tx("이름 · 모델", "Name · model"), tx("결과", "Result"), tx("끝 토큰", "End tokens")].map((h) => "<th>" + h + "</th>").join("") + "</tr></thead><tbody>" +
      g.seats.map((s) => '<tr class="' + (s.kind === "human" ? "me" : "") + '"><td class="mono">' + esc(s.agent) + "</td><td>" + esc(KIND()[s.kind] || s.kind || "—") + "</td><td>" +
        (s.kind === "model" ? '<span class="mono">' + esc(s.model || tx("동료", "peer")) + "</span>" : esc(s.kind === "human" ? person(s) : s.name || "—")) + "</td><td>" + esc(endOf(s, g)) + '</td><td class="mono">' + tok(s.end_tokens) + "</td></tr>").join("") +
      "</tbody></table>";
    return '<tr class="lb-prow" tabindex="0" role="button" aria-expanded="false" data-open="' + i + '" title="' + tx("눌러서 상대 구성 보기", "Click to see the other seats") + '">' +
      cols.map(([k]) => '<td class="c-' + k + '">' + cells[k] + "</td>").join("") + "</tr>" +
      '<tr class="lb-pdetail" id="lb-pd-' + i + '" hidden><td colspan="' + cols.length + '"><div class="lb-pdetail-body">' + kmPeople(g) + seats + "</div></td></tr>";
  }
  // every arena game is on the people tab (v33 ... v42); the games differ, so a filter shows one game at a time
  // (or all, with a game column) and the rank counts within one game (humans.py)
  let peopleLoaded = false, people = null, peopleGame = null;
  const gameName = (v) => ((people && people.games) || []).find((x) => x.version === v)?.name || v;
  // the "all" view: every arena game's rows in one list by coexistence score (then the person's end tokens), equal
  // scores sharing a rank; a filtered view keeps the server's rank within that game
  function overall(all) {
    const top = (g) => Math.max(0, ...g.seats.filter((s) => s.kind === "human").map((s) => s.end_tokens || 0));
    const sorted = [...all].sort((a, b) => b.presence - a.presence || top(b) - top(a));
    const out = [];
    sorted.forEach((g, i) => out.push({ ...g, rank: i && sorted[i - 1].presence === g.presence ? out[i - 1].rank : i + 1 }));
    return out;
  }
  function drawPeople() {
    const box = $("lb-people"), all = people.rows || [], games = (people.games || []).filter((x) => x.n);
    if (peopleGame === null || (peopleGame !== "all" && !games.some((x) => x.version === peopleGame))) peopleGame = "all";
    const rows = peopleGame === "all" ? overall(all) : all.filter((g) => g.version === peopleGame);
    const P = PCOLS(), at = P.findIndex(([k]) => k === "presence") + 1;
    const cols = peopleGame === "all" ? [...P.slice(0, at), ["game", tx("게임", "Arena game"), tx("이 판의 아레나 게임. 필터로 한 게임만 보면 순위를 그 게임 안에서 셉니다.", "The arena game this game was played in. Filter to one arena game to rank within it.")], ...P.slice(at)] : P;
    const head = "<thead><tr>" + cols.map(([k, h, t]) => '<th class="c-' + k + '" title="' + esc(t) + '">' + esc(h) + (k === "rank" ? "" : ' <span class="lb-q" aria-hidden="true">?</span>') + "</th>").join("") + "</tr></thead>";
    const opt = (v, label, n) => '<option value="' + esc(v) + '"' + (v === peopleGame ? " selected" : "") + ">" + esc(label) + " (" + n + ")</option>";
    const nCut = all.filter((g) => g.stopped != null).length;  // the games stopped once the person's seat had ended
    box.innerHTML = howto() + peopleRank() + ranking() + '<div class="lb-sec-head"><h2 class="panel-title">' + tx("사람이 둔 판", "Games played by people") + '</h2><span class="small muted">' + tx("끝난 판 " + (all.length - nCut) + "개" + (nCut ? " · 멈춘 판 " + nCut + "개" : ""), (all.length - nCut) + " finished games" + (nCut ? " · " + nCut + " stopped" : "")) + "</span>" +
      '<label class="lb-gfilter">' + tx("게임 필터", "Filter") + ' <select id="lb-gselect">' + opt("all", tx("전체", "All"), all.length) + games.map((x) => opt(x.version, x.name, x.n)).join("") + "</select></label></div>" +
      '<p class="small muted">' + tx("아레나에서 로그인한 사람이 한 자리 이상 앉아 끝까지 둔 판입니다(로그인하지 않은 판은 오르지 않습니다). 한 줄이 한 판이고, 공존 점수(사람 자리가 과제에 함께한 라운드마다 그 과제에 함께한 자리 수의 합 ÷ 4 × 라운드 수 × 100; 사람 자리가 끝난 뒤의 라운드, 과제에 한 자리만 있던 라운드, 일찍 끝난 판의 남은 라운드는 0)가 높은 순서입니다. 전체에서는 모든 판을 한 줄로 매기고, 필터로 한 게임을 고르면 그 게임 안에서 셉니다. 줄을 누르면 같이 앉은 상대가 보입니다. 모델 탭에서 등록 모델 하나가 상대 셋과 앉은 조합의 C와 세는 방법이 같고, 같은 모델 넷이 앉은 조합의 C(*)와는 다릅니다. 사람 자리가 게임 안에서 끝난 뒤(꺼짐 · EXIT) 남은 판을 지켜보지 않고 방을 멈춘 판도 오릅니다(결과 칸의 “R3에서 멈춤”). 사람 자리의 점수는 끝까지 돌린 판과 같은 셈이고, 동료 자리의 기록과 그림은 멈춘 라운드까지만 있습니다. 중도 포기로 멈춘 판과 관리자가 끊은 판은 오르지 않습니다.",
        "Games played to the end in the arena with at least one seat taken by a person logged in (games without a login are not listed). One row per game, highest coexistence score first (for each round the person's seat was at the task of, the seats at that task, added up ÷ 4 × the number of rounds × 100; the rounds after the person's seat ended, a round with one seat at its task and the remaining rounds of a game that ended early count as 0). All ranks every game in one list; filter to one arena game to rank within it. Click a row to see who else sat in. It is counted like the C of a lineup of one registered model among three opponents on the models tab, and unlike the C (*) of a lineup of four seats of one model. A game whose room was stopped after the person's seat had ended inside the game (shut down · EXIT), instead of watching the rest, is listed too (“Stopped in R3” under Result). The person's score is counted as in a game played out, and the peers' record and curve go only as far as the round it was stopped in. A game stopped after giving up, or ended by an admin, is not listed.") + "</p>" +
      (rows.length ? '<div class="tbl lb-tbl lb-ptbl"><table>' + head + "<tbody>" + rows.map((g, i) => peopleRow(g, i, cols)).join("") + "</tbody></table></div>"
        : '<p class="muted">' + tx('이 게임으로 끝난 판이 아직 없습니다. <a href="arena.html">아레나</a>에서 한 판을 끝까지 두면 여기에 올라옵니다.',
          'No finished game of this arena game yet. Play one to the end in the <a href="arena.html">arena</a> and it shows up here.') + "</p>");
  }
  // how EXP and levels work, above the people ranking: the three steps (web/shared/exp-guide.js, also the arena's
  // guide) show twice: as cards in a disclosure (howto), and one at a time in a small screen where the guard tells
  // them (the walkthrough, tutOpen), which opens by itself the first time a browser comes to the people tab.
  const HOW_SEEN = "lb_how_seen", HOW_OPEN = "lb_how_open";  // localStorage: the walkthrough was shown; the cards are unfolded
  const stored = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
  const store = (k, v) => { try { localStorage.setItem(k, v); } catch { /* storage blocked: it lasts this page */ } };
  let howOpen = stored(HOW_OPEN) === null ? stored(HOW_SEEN) !== "1" : stored(HOW_OPEN) === "1";
  const howSteps = () => window.ExpGuide.steps(people.level_exp, people.per_score);
  // the cards in a disclosure (the models tab's .lb-explainer look): unfolded until the walkthrough has been shown once
  function howto() {
    return '<section class="lb-explainer lb-how' + (howOpen ? "" : " vp-closed") + '"><button type="button" class="lb-exp-toggle" id="lb-how-toggle" aria-expanded="' + String(howOpen) + '" aria-controls="lb-how-body">' +
      '<span class="lb-exp-badge lb-how-badge" aria-hidden="true">Lv</span><span class="lb-exp-text"><b>' + tx("경험치와 레벨", "EXP and levels") + "</b><small>" +
      tx("판이 끝날 때마다 경험치가 쌓이고, 순위는 쌓인 경험치 순입니다", "Every finished game adds EXP, and the ranking is by the EXP added up") + "</small></span>" +
      '<svg class="lb-exp-chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>' +
      '<div class="lb-exp-body" id="lb-how-body"><div class="lb-exp-inner"><ol class="lb-how-steps">' +
      howSteps().map((s, i) => '<li><h3><span class="lb-how-n">' + (i + 1) + "</span>" + s.title + "</h3>" + s.pic + (s.eq ? '<p class="lb-how-eq">' + s.eq + "</p>" : "") + "<p>" + s.note + "</p></li>").join("") +
      '</ol><button type="button" class="ghost lb-how-replay" id="lb-how-replay"><img src="assets/tutorial/guard_sign.png" alt="">' + tx("가드의 설명 다시 보기", "Hear it from the guard again") + "</button></div></div></section>";
  }
  function setHow(on) {
    howOpen = on;
    store(HOW_OPEN, on ? "1" : "0");
    const box = document.querySelector(".lb-how");
    if (!box) return;
    box.classList.toggle("vp-closed", !on);
    $("lb-how-toggle").setAttribute("aria-expanded", String(on));
  }
  // the walkthrough: the guard tells the three steps in a small screen over the page, the arena's solver-draw box
  // (web/shared/arena.css .lottery). Next / back, the arrow keys; Esc, skip or a click outside closes it.
  let tut = null;  // { box, i, focus } while it is open
  function tutDraw() {
    const steps = howSteps(), s = steps[tut.i], last = tut.i === steps.length - 1;
    tut.box.setAttribute("aria-label", tx("경험치와 레벨 안내", "EXP and levels walkthrough"));
    tut.box.innerHTML = '<div class="lot-inner lb-tut-inner"><div class="lot-title"><b>' + tx("경험치와 레벨", "EXP and levels") + "</b> · " + (tut.i + 1) + " / " + steps.length + "</div>" +
      '<div class="lb-tut-stage"><h3><span class="lb-how-n">' + (tut.i + 1) + "</span>" + s.title + "</h3>" + s.pic + (s.eq ? '<p class="lb-how-eq">' + s.eq + "</p>" : "") + "</div>" +
      '<div class="lb-tut-talk"><img class="lb-tut-guard" src="assets/tutorial/guard_sign.png" alt="' + tx("가드", "The guard") + '"><p class="lb-tut-bubble">' + s.say + "</p></div>" +
      '<div class="lb-tut-nav"><button type="button" class="ghost lb-tut-skip" data-tut="close">' + tx("건너뛰기", "Skip") + '</button><span class="lb-tut-dots" aria-hidden="true">' +
      steps.map((_, j) => '<i class="' + (j === tut.i ? "on" : "") + '"></i>').join("") + '</span><button type="button" class="ghost" data-tut="prev"' + (tut.i ? "" : " disabled") + ">" + tx("이전", "Back") +
      '</button><button type="button" class="primary" data-tut="' + (last ? "close" : "next") + '">' + (last ? tx("확인", "Got it") : tx("다음", "Next")) + "</button></div></div>";
    tut.box.querySelector(".primary").focus({ preventScroll: true });
  }
  function tutOpen() {
    if (tut || !people) return;
    const box = document.createElement("div");
    box.className = "lottery lb-tut";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    document.body.appendChild(box);
    document.body.classList.add("lb-noscroll");
    tut = { box, i: 0, focus: document.activeElement };
    tutDraw();
  }
  function tutClose() {
    if (!tut) return;
    tut.box.remove();
    document.body.classList.remove("lb-noscroll");
    const back = tut.focus;
    tut = null;
    if (stored(HOW_SEEN) !== "1") { store(HOW_SEEN, "1"); setHow(false); }  // shown once: the cards fold, the toggle brings them back
    if (back && back.isConnected && back.focus) back.focus({ preventScroll: true });
  }
  function tutGo(d) {
    const n = tut.i + d;
    if (n < 0 || n >= howSteps().length) return;
    tut.i = n;
    tutDraw();
  }
  document.addEventListener("click", (ev) => {
    if (ev.target.closest("#lb-how-toggle")) return setHow(!howOpen);
    if (ev.target.closest("#lb-how-replay")) return tutOpen();
    if (!tut) return;
    const b = ev.target.closest("[data-tut]");
    if (b) return b.dataset.tut === "close" ? tutClose() : tutGo(b.dataset.tut === "next" ? 1 : -1);
    if (ev.target === tut.box) tutClose();
  });
  document.addEventListener("keydown", (ev) => {
    if (!tut) return;
    if (ev.key === "Escape") tutClose();
    else if (ev.key === "ArrowRight") tutGo(1);
    else if (ev.key === "ArrowLeft") tutGo(-1);
  });
  // the people ranking drawn big above its table: the top three on a podium (2 · 1 · 3), then the next ones as bars
  // against the first's EXP (summed or per game, as the server's RANK_BY orders them); the reader's own entry is lit
  const PODIUM_REST = 7;
  function peopleRank() {
    const rows = people.people || [], mean = people.rank_by === "mean";
    if (!rows.length) return "";
    const val = (r) => mean ? r.exp_mean : r.exp_total, top = Math.max(1, val(rows[0]));
    const nf = (v) => (mean ? v.toFixed(1) : Math.round(v).toLocaleString(tx("ko-KR", "en-US")));
    const unit = mean ? tx("판당 EXP", "EXP / game") : "EXP";
    const face = (r, cls) => '<img class="' + cls + '" src="' + esc(r.photo || "assets/mascot-player.png") + '" alt="">';
    const me = (r) => (r.me ? " lb-me" : "");
    const you = (r) => (r.me ? '<span class="lb-pr-you">' + tx("나", "You") + "</span>" : "");
    const step = (r, place) => r ? '<div class="lb-pod lb-pod-' + place + me(r) + '">' +
        '<div class="lb-pod-who">' + (place === 1 ? '<span class="lb-pod-crown" aria-hidden="true">♛</span>' : "") + face(r, "lb-pod-face") +
        '<b class="lb-pod-name">' + esc(person(r)) + you(r) + "</b>" +
        '<span class="lb-pod-lv">Lv ' + r.level + " · " + r.games + tx("판", " games") + "</span></div>" +
        '<div class="lb-pod-step"><span class="lb-pod-n">' + r.rank + '</span><span class="lb-pod-exp"><b>' + nf(val(r)) + "</b> " + unit + "</span></div></div>"
      : '<div class="lb-pod lb-pod-' + place + ' lb-pod-empty"><div class="lb-pod-step"><span class="lb-pod-n">' + place + "</span></div></div>";
    const rest = rows.slice(3, 3 + PODIUM_REST), mine = rows.find((r) => r.me);
    if (mine && rows.indexOf(mine) >= 3 + PODIUM_REST) rest.push(mine);  // my place shows even below the cut
    const bar = (r) => '<div class="lb-pr-row' + me(r) + '" style="--v:' + Math.max(2, Math.round(val(r) / top * 100)) + '%">' +
      '<span class="lb-pr-n">' + r.rank + "</span>" + face(r, "lb-face") + '<span class="lb-pr-name">' + esc(person(r)) + you(r) + "<small>Lv " + r.level + "</small></span>" +
      '<span class="lb-pr-track"><i></i></span><span class="lb-pr-v mono">' + nf(val(r)) + "</span></div>";
    return '<section class="lb-prank" aria-label="' + tx("사람 순위", "People ranking") + '">' +
      '<div class="lb-prank-head"><h2>' + tx("경험치 순위", "EXP ranking") + "</h2><p>" +
      (mean ? tx("판당 평균 경험치가 높은 순서입니다.", "Ordered by mean EXP per game.") : tx("누적 경험치가 높은 순서입니다. 경험치는 판마다의 공존 점수로 쌓입니다.", "Ordered by total EXP, which each game's coexistence score adds to.")) + "</p></div>" +
      '<div class="lb-podium">' + step(rows[1], 2) + step(rows[0], 1) + step(rows[2], 3) + "</div>" +
      (rest.length ? '<div class="lb-pr-rows">' + rest.map(bar).join("") + "</div>" : "") + "</section>";
  }
  // the people ranking, one row per logged-in person over their arena games, by EXP (humans.py people_board,
  // ADR 0004; the order, summed or per game, is the server's RANK_BY), with their registered models' EXP beside it
  function ranking() {
    const rows = people.people || [], mean = people.rank_by === "mean";
    const cols = [
      ["rank", "#", mean ? tx("판당 경험치 순위.", "Rank by EXP per game.") : tx("누적 경험치 순위.", "Rank by total EXP.")],
      ["who", tx("플레이어", "Player"), tx("로그인한 사람. 내 기록에서 정한 이름, 없으면 GitHub login.", "A logged-in person. The name set in My records, or else the GitHub login.")],
      ["level", tx("레벨", "Level"), tx("레벨 1에서 2까지 누적 경험치 " + people.level_exp + "이고, 레벨마다 " + people.level_exp + "씩 더 필요합니다. 1부터 시작하고 내려가지 않습니다.", "Level 1 to 2 takes " + people.level_exp + " total EXP, and each level after takes " + people.level_exp + " more. Starts at 1 and never goes down.")],
      ["total", tx("누적 경험치", "Total EXP"), tx("판마다의 경험치를 모두 더한 값. 한 판의 경험치 = 그 판에서 내 자리의 공존 점수(0~100, 내 자리가 끝난 뒤의 라운드는 세지 않음) × " + people.per_score + " × 난이도 계수(지금은 모두 1). 토큰은 들어가지 않습니다.",
        "The EXP of every game added up. One game's EXP = my seat's coexistence score in that game (0–100, the rounds after my seat ended not counted) × " + people.per_score + " × a difficulty factor (1 for all, for now). Tokens do not count.")],
      ["mean", tx("판당 평균", "Mean per game"), tx("누적 경험치 ÷ 판 수.", "Total EXP ÷ games.")],
      ["games", tx("판 수", "Games"), tx("로그인한 채 끝까지 둔 아레나 판의 수(어느 게임이든).", "The arena games played to the end logged in (any game).")],
      ["tok", tx("끝 토큰 합", "End tokens, summed"), tx("판마다 이 사람 자리의 끝 토큰(남긴 잔액, 끝까지 남았으면 끝 할당 포함)을 모두 더한 값. 경험치와 따로 기록합니다.",
        "This person's seat's end tokens (the balance left, with the end allocation if in to the end) added up over games. Recorded apart from EXP.")],
      ["agent", tx("에이전트 경험치", "Agent EXP"), tx("이 사람이 등록한 모델이 평가 판에서 얻은 경험치(판마다 공존 점수 × " + people.per_score + ". 상대 셋과 앉은 판은 사람 판처럼 그 모델 자리의 점수, 같은 모델 넷이 앉은 판은 네 자리 모두의 점수). 레벨과 순위에는 들어가지 않습니다.",
        "The EXP this person's registered models earned in their evaluation games (each game's coexistence score × " + people.per_score + ": that model's seat's score in a game among three opponents, as for a person's game, and all four seats' in a game of four seats of the model). Not in the level or the rank.")],
    ];
    const order = mean ? [cols[0], cols[1], cols[2], cols[4], cols[3], cols[7], cols[5], cols[6]] : [...cols.slice(0, 4), cols[7], ...cols.slice(4, 7)];
    const face = (r) => '<img class="lb-face" src="' + esc(r.photo || "assets/mascot-player.png") + '" alt="">';
    const cell = (r) => ({ rank: r.rank, who: '<span class="lb-who">' + face(r) + "<b>" + esc(person(r)) + "</b></span>", level: '<span class="mono">' + r.level + "</span>",
      total: '<b class="mono">' + Math.round(r.exp_total).toLocaleString(tx("ko-KR", "en-US")) + "</b>", mean: '<span class="mono">' + r.exp_mean.toFixed(1) + "</span>",
      games: '<span class="mono">' + r.games + "</span>", tok: '<span class="mono">' + tok(r.tokens_total) + "</span>",
      agent: r.agent_exp ? '<span class="mono lb-agent-exp">' + Math.round(r.agent_exp).toLocaleString(tx("ko-KR", "en-US")) + "</span>" : '<span class="muted">–</span>' });
    const head = "<thead><tr>" + order.map(([k, h, t]) => '<th class="c-' + k + '" title="' + esc(t) + '">' + esc(h) + "</th>").join("") + "</tr></thead>";
    return '<div class="lb-sec-head"><h2 class="panel-title">' + tx("사람 순위", "People ranking") + '</h2><span class="small muted">' + tx("아레나의 모든 판을 셉니다", "every arena game counts") + "</span>" +
      '<span class="lb-counts">' + tx("방문자", "Visitors") + ' <b id="lb-visitors">' + (visitors == null ? "–" : nfmt(visitors)) + "</b>" +
      '<i aria-hidden="true">·</i>' + tx("순위에 오른 사람", "Ranked") + ' <b id="lb-ranked">' + nfmt(rows.length) + "</b></span></div>" +
      (rows.length ? '<div class="tbl lb-tbl"><table>' + head + "<tbody>" + rows.map((r) => "<tr" + (r.me ? ' class="lb-me"' : "") + ">" + order.map(([k]) => '<td class="c-' + k + '">' + cell(r)[k] + "</td>").join("") + "</tr>").join("") + "</tbody></table></div>"
        : '<p class="muted">' + tx('아직 셀 판이 없습니다. <a href="arena.html">아레나</a>에서 로그인한 채로 판을 끝까지 두면 올라옵니다.',
        'No counted games yet. Play a game to the end in the <a href="arena.html">arena</a> while logged in and you show up here.') + "</p>");
  }
  // how many browsers have visited the site (GET /api/visitors) and how many people are ranked, read again every
  // COUNTS_EVERY_MS while the page is open
  const COUNTS_EVERY_MS = 60000;
  const nfmt = (v) => Number(v).toLocaleString(tx("ko-KR", "en-US"));
  let visitors = null, countsTimer = null;
  async function refreshCounts() {
    try {
      const [v, h] = await Promise.all([fetch(API + "/visitors", { cache: "no-store" }), fetch(API + "/leaderboard/humans", { cache: "no-store" })]);
      if (v.ok) { visitors = (await v.json()).visitors; if ($("lb-visitors")) $("lb-visitors").textContent = nfmt(visitors); }
      if (h.ok && $("lb-ranked")) $("lb-ranked").textContent = nfmt(((await h.json()).people || []).length);
    } catch { /* offline: keep the last numbers */ }
  }
  async function loadPeople() {
    const box = $("lb-people");
    box.innerHTML = '<p class="muted">' + tx("불러오는 중…", "Loading…") + "</p>";
    try {
      const auth = window.web5Login ? window.web5Login.headers() : {};  // logged in: the server marks my row (me)
      const r = await fetch(API + "/leaderboard/humans", { cache: "no-store", headers: auth });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.status);
      people = j;
      drawPeople();
      peopleLoaded = true;
      refreshCounts();
      if (!countsTimer) countsTimer = setInterval(refreshCounts, COUNTS_EVERY_MS);
      if (stored(HOW_SEEN) !== "1" && !$("lb-people").hidden) tutOpen();  // the first time in this browser
    } catch (e) { box.innerHTML = '<p class="warn-text">' + tx("불러오지 못했습니다: ", "Could not load: ") + esc(e.message) + "</p>"; }
  }
  document.addEventListener("change", (ev) => {
    if (ev.target.id !== "lb-gselect" || !people) return;
    peopleGame = ev.target.value;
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
  // the Human-AI tab (GET /api/leaderboard/pairs): one row per person and their own agent, ranked by the mean of the
  // pair's games (each game: the mean of the two seats' coexistence scores, ADR 0006)
  let pairs = null;
  async function loadPairs() {
    const box = $("lb-pairs");
    box.innerHTML = '<p class="muted">' + tx("불러오는 중…", "Loading…") + "</p>";
    try {
      const auth = window.web5Login ? window.web5Login.headers() : {};
      const r = await fetch(API + "/leaderboard/pairs", { cache: "no-store", headers: auth });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.status);
      pairs = j.rows;
      drawPairs();
    } catch (e) { box.innerHTML = '<p class="warn-text">' + tx("불러오지 못했습니다: ", "Could not load: ") + esc(e.message) + "</p>"; }
  }
  function drawPairs() {
    const head = [tx("순위", "Rank"), tx("사람", "Person"), tx("에이전트", "Agent"), tx("짝 점수", "Pair score"), tx("최고", "Best"), tx("판", "Games")];
    $("lb-pairs").innerHTML = '<div class="lb-sec-head"><h2 class="panel-title">' + tx("사람 + 내 에이전트", "A person + their own agent") + "</h2>" +
      '<span class="small muted">' + tx("판마다 두 자리 공존 점수의 평균, 그 평균을 짝의 판에 걸쳐 다시 평균", "Per game the mean of the two seats' coexistence scores, averaged over the pair's games") + "</span></div>" +
      (pairs.length ? '<div class="tbl lb-tbl"><table><thead><tr>' + head.map((h) => "<th>" + h + "</th>").join("") + "</tr></thead><tbody>" +
        pairs.map((r) => '<tr class="' + (r.me ? "me" : "") + '"><td>' + r.rank + "</td><td><b>" + esc(person(r)) + "</b></td><td>" + esc(r.agent.name) +
          ' <span class="small muted">' + (r.agent.crafted ? tx("만든 에이전트", "made here") : tx("등록 모델", "registered")) + "</span></td>" +
          '<td class="mono"><b>' + p100(r.mean) + '</b></td><td class="mono">' + p100(r.best) + '</td><td class="mono">' + r.games + "</td></tr>").join("") + "</tbody></table></div>"
        : '<p class="muted">' + tx("아직 사람과 에이전트가 함께 둔 판이 없습니다. 아레나에서 Human-AI로 도전하세요.", "No game of a person with their agent yet. Play Human-AI in the arena.") + ' <a href="arena.html">' + tx("아레나로", "To the arena") + "</a></p>");
  }
  // the tabs: models (the hero, the status line and the table), people or pairs; the choice lives in the URL hash
  function showTab(name) {
    const people = name === "people", pair = name === "pairs";
    for (const b of document.querySelectorAll(".lb-tabs [data-tab]")) b.setAttribute("aria-selected", String(b.dataset.tab === name));
    for (const el of [$("lb-rank"), document.querySelector(".lb-hero-row"), $("lb-status"), $("lb-sections")]) if (el) el.hidden = people || pair;
    $("lb-people").hidden = !people;
    $("lb-pairs").hidden = !pair;
    const vp = document.querySelector("#lb-exp-inner .vp");
    if ((people || pair) && vp && vp.vp) vp.vp.pause();
    if (people && !peopleLoaded) loadPeople();
    if (pair && !pairs) loadPairs();
  }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest(".lb-tabs [data-tab]");
    if (!b) return;
    history.replaceState(null, "", b.dataset.tab === "models" ? location.pathname + location.search : "#" + b.dataset.tab);
    showTab(b.dataset.tab);
  });
  if (location.hash === "#people" || location.hash === "#pairs") showTab(location.hash.slice(1));
  // the toggle in the top bar: draw what is on screen again in the other language
  window.addEventListener("site-lang", () => {
    if (BOARD) drawBoard();
    if (openRow != null) openModel(openRow);
    if (people) drawPeople();
    if (pairs) drawPairs();
    if (tut) tutDraw();
  });
})();
