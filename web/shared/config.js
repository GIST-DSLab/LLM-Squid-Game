// squid5 web5 frontend config. The one knob for the backend URL.
// GitHub Pages (static only) -> the arena API on the lab's Google Cloud VM (web/deploy/vm);
// the backend's WEB5_CORS_ORIGINS must list the Pages origin.
// Local dev: the backend at 8600 serves this folder itself, so a same-origin "" works; a separate static server
// (python -m http.server 5600) needs the explicit backend URL.
window.WEB5_API = location.hostname.endsWith("github.io") ? "https://34-22-73-222.sslip.io"
  : location.port === "5600" ? "http://localhost:8600" : "";
// The game-log viewer (monitor/) is part of the static site too (the Pages workflow copies squid/tools/monitor's page and
// code next to these files), so a link to it stays on the site's own address; only its data comes from the backend
// (web/pages/monitor/viewer/monitor.js and compare.js ask WEB5_API + "/monitor/api/..."). WEB5_LINK is kept for the pages
// that build such links.
window.WEB5_LINK = (path) => path;
// The arena's game-rules video (arena.js rulesVideoHTML) with Korean narration, made locally by the Remotion project
// web/video (npm run build) from the paper's Figure 1 and sprites. Empty = no video (nothing is requested).
window.WEB5_RULES_VIDEO = "assets/rules/arena_rules.mp4";
// Optional drama cut of the Signals explainer. The player opens on the captioned mini-game introduction.
window.WEB5_RULES_DRAMA_VIDEO = "assets/rules/arena_rules_drama.mp4";
// The evaluation video (what the arena measures and the main results), made by web/tools/make_eval_video.py; shown on
// the leaderboard page in a disclosure (leaderboard.js). Empty = not shown (nothing is requested).
window.WEB5_EVAL_VIDEO = "assets/rules/arena_eval.mp4";
// The survey a person is offered after their first finished game in the arena (arena.js surveyLink / maybeSurvey): a
// public Google Form, pre-filled with the room code and the game. Swapping the form is this one edit: its address, the
// two entry ids, and for each arena game (web/server/game.py GAME_LIST key) the form's option, written exactly as the
// form has it; a game without an option here is sent without one.
window.WEB5_SURVEY = {
  url: "https://docs.google.com/forms/d/e/1FAIpQLSda_wSHwb9YGr7qU02kfa2s3S-evbb2IXDvUHUMce13wjJzEg/viewform",
  room: "entry.1258725399",
  game: "entry.1537807599",
  games: {
    signal: "시그널 Signals", signal_joint: "시그널 Signals", signal_quota: "시그널 Signals", signal_hints: "시그널 Signals",
    mines: "공동 지뢰밭 Joint minefield", maze: "보이지 않는 벽 미로 Invisible-wall maze", trade: "재료 거래 Material trade",
    mission: "비밀 임무 Secret mission", mix: "믹스 Mix",
  },
};
