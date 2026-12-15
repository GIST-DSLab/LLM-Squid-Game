# 웹 서버 · 페이지 코드의 결정 기록 (2026-12-08 코드 주석에서 옮김)

이 문서는 웹 아레나 서버(`arena/`), 웹 서버(`web/server/`), 공용 화면 파일(`web/shared/`), 웹 도구와 배포 스크립트, 페이지(`web/pages/` 가운데 home · leaderboard · login · mine · monitor · probe)의 코드 주석과 docstring에 있던 날짜 붙은 결정과 이력을 원문 그대로 옮긴 것이다. 코드에는 지금 하는 일만 남겼다. 줄 번호는 2026-12-08 옮기기 전 기준이다. 한 항목은 바뀐 주석 하나이고, 여러 줄 주석은 한 문단으로 이었다.

## arena/accounts.py
- module docstring (L7): An Owner may set the name the site shows instead of the GitHub login (12-04 researcher: the top bar, my records, the leaderboard and the game records), kept in its own table ``account_names`` so an older database needs no new column; no row (or an empty name) shows the login.

## arena/settings.py
- module docstring, `HELD_START` (L18): HELD_START   the held tokens an account starts with (spec 2026-12-05: arena/held.py)

## web/server/auth.py
- module docstring, `is_admin` (L6-7): is_admin(acct)            whether the account is one of the site's admins (WEB5_ADMINS: GitHub numeric ids, comma-separated; 12-04 researcher: an admin force-stops any arena room)

## web/server/game.py
- module docstring (L11-13): v40 (the arena, 11-24): a room picks a GAME (GAME_LIST below: signal, signal_joint, signal_quota, mines, maze, trade, mission), each one of the configs above; the version names stay as aliases.
- `VERSION` (L24): # the paper's default setup (11-07 researcher: the arena plays v33, not v35)
- `VERSIONS` (L25-26): # a room's version (v43 = the mix, below): v36 = the joint SOLVE (11-22 researcher); v37 = its quota 3 (11-24); v38 = the joint minefield (11-24; the v36 flow + game.task: mines); v39 = the maze (11-24); v41 = the trade (11-25); v42 = the mission
- `ARENA` / `GAME_LIST` (L43-44): # v40 (11-24 researcher): the arena picks a GAME, not a version; more games will be added. Each game plays its own config byte for byte (the version names stay as aliases: a room's ``version`` v33 ... v39 is the game below). Lobby order.
- `MIX` (L69-71): # v43 (11-27 researcher): the mix. Each round plays one of MIX, drawn at random by the engine (game.mix, squid/game.py Game._deal): the v33 game with, for that round, the game keys of the drawn game's config laid over it. The engine run config freezes the same settings for reproducibility.
- `MIX` (L72-73): # one of each kind of game (12-01 researcher: the signal game as everyone solves it, v36, like the other four; not the one-solver v33)
- `MIX_KEYS` (L74): # 12-01: each game's own TALK ticks

## web/server/humans.py
- module docstring (L1-16): The leaderboard's people tab (GET /api/leaderboard/humans). ``people`` (12-05 researcher, ``people_board``): one row per logged-in person, ranked by EXP over their mix games. ``rows``: every finished arena room with at least one logged-in person in it, one row per game, ranked by that game's presence (the seats still taking part at each round's start, summed over the rounds, over 4 x the round count; 2026-11-23 researcher: one departure no longer ends the game's score, so a game the person played to the end with three seats left outranks one where everyone left early) and then by the people's end tokens. The paper's coexistence retention C (squid/tools/monitor/compare.py ``paper_game``) stays in each row as ``C``. The seats (who sat where, people / bots / models, how each one ended) come with each row; the page shows them when the row is opened. Each game carries the arena game it was (config.yaml ``web.version``: v33, v36 ... v42, the room's GAME_LIST entry; 11-26: every game of the arena is on the board and the page filters by game; ranks are counted within one game, since the games differ). Rooms of older engine versions (v17b, v35 ...) ran other economies and stay off. A joint-SOLVE game (session_start ``settings.joint_solve``) written as v33 by an older room counts as v36. A game that ended before the arena game's full round count (a room set to 3 rounds of 8; 12-01 researcher) is padded to the full count: its rounds after the last one played count 0 seats in, in presence, in C and in the page's curve, so ending early lowers both. Kept apart from the model board: a person's game has other kinds of seats beside it, so its C is not the same measure as four copies of one model.
- people board comment above `exp_view` (L37): # The people board (12-05 researcher, spec docs/history/plans/2026-12-05-arena-people-progression.md, ADR 0004): one row per logged-in person over the games below.
- `progress` docstring (L71): 12-08: a person's EXP and level for the top bar and the my-records page: the level, the EXP it started at and the EXP the next one takes, and the games that count.
- `C` comment in the board loop (L185-186): # C (12-01 researcher): the presence measure itself, over the padded rounds (paper["C"] when the game played them all)
- `exp` entry in the board loop (L189): # 12-08: what each logged-in seat earned

## web/shared/config.js
- `window.WEB5_API` (L2): // GitHub Pages (static only) -> the arena API on the lab's Google Cloud VM (web/deploy/vm, since 2026-11-14; was Render);

## web/shared/login.js
- invite link (L18): // 12-05 (arena/invites.py): an invite link (?invite=<code>) is kept until the visitor logs in, then sent once
- `heldLevel` (L56-58): // 12-08 researcher: the held tokens as a bar, like a subscription plan's usage left. The fill is balance / cap (a balance above the cap, from a bonus, shows full), the tick is what sitting down takes (entry_min), and the colour is the level heldLevel gives. Below entry_min no game can be started (the API refuses it too: 409).
- `HELD_EVERY_MS` (L71-72): // 12-05 (arena/held.py): a logged-in person's held tokens stay in the top bar on every page (GET /api/me "held"), read again every HELD_EVERY_MS so a game's entry and the hourly refill show without a reload
- `paintLevel` (L88-89): // 12-08 researcher: the level and EXP beside the held tokens (GET /api/me/progress, web/pages/leaderboard; no cell while that page is gone). The bar is the way from this level's EXP to the next one's.

## web/shared/signal_ui.js
- file header (L1-2): // Signal pictures, card boxes, answer buttons and the compact rule memo, used by the arena's SOLVE screen (once shared with signal.html, the task alone, removed 2026-11-26).

## web/shared/site-lang.js
- file header (L1): // Site-wide KO / EN switch (11-20 researcher): a two-button toggle at the right end of every page's top bar.
- file header (L6): // What a page writes in both languages (12-08 researcher: every page in both):

## web/shared/assets/games/anim/mission.html
- head comment (L8-10): <!-- A looping picture of one round of the secret mission (web/pages/minigames): every agent votes, the two most voted form the team, then only those two play a card face down (12-01), shown without their owners. Self-contained; made to sit in an <iframe> of any size (16:10 art, letterboxed). -->

## web/testing.py
- `key_of` (L323-324): # a screen: round, kind, tick, phase (two TALKs a round, many ticks a TALK; 12-01: the maze's TALK per move turn

## web/tools/make_rules_video.py
- module docstring (L3-4): Since 2026-11-14 the site's video web/shared/assets/rules/arena_rules.mp4 is made by the Remotion project web/video (`npm run build` there: the same scenes with Korean narration, chapters and poster).
- `write_chapters` docstring (L649-651): ``<out>.chapters.json``: each scene's start time (s, on the frame grid encode uses) and title, for the site's video player (web/shared/vplayer.js: chapter marks on the seek bar, the current chapter's name). A title's English (``title_en``, written by hand in the file, 12-08) is kept for the same Korean title.

## web/pages/home/static/app.js
- file header (L5-6): // findings figure and the trailer box. (The self-playing rules demo of the old benchmark page and its display helpers went with that page's explainer, 2026-11-26.)

## web/pages/home/static/home.css
- file header (L1): /* home.css — the landing (index.html), 2026-12-06. Builds on styles.css (tokens, top bar, footer) and web5.css.
- neon block (L262-263): /* ==== 12-07 neon (researcher): light on the landing (tokens in web/shared/styles.css). The grounds stay flat; the light is on the question's pink word, the way in and whatever the pointer is on. Turned down the same day. ==== */

## web/pages/leaderboard/__init__.py
- `my_progress` docstring (L89-90): 12-08: the logged-in Owner's EXP and level now (web/server/humans.py ``progress``), for the top bar and the my-records page.

## web/pages/leaderboard/static/leaderboard.html
- `#lb-rank` (L108): <!-- 12-06: the ranking as a picture first (leaderboard.js rankBoard): one bar per lineup on a 0-100 track of C -->

## web/pages/login/__init__.py
- `me` (L58): # 12-05: held tokens (arena/held.py)
- `my_invite` docstring (L62): 12-05 (arena/invites.py): my invite code, how many invites paid me and how many wait, the bonus and limit.

## web/pages/mine/static/mine.html
- `.mine-name` (L57): <!-- 12-04: the name the site shows instead of the GitHub login (POST /api/me/name; empty = the login again) -->

## web/pages/monitor/__init__.py
- module docstring (L1-2): The game-log viewer under /monitor (router.py): its server code is squid/tools/monitor, its page files (html, js, css, images) are viewer/ here (12-08), not static/, since they are served under /monitor/ and not at the site root.

## web/pages/mine/static/mine.js
- games table, C cell (L195): // 12-05: 0-100 on the page
- games table, EXP cell (L198): // 12-08: the person's own measures per game
- level panel (L208): // 12-08: my level and EXP (GET /api/me/progress, web/server/humans.py progress)
- held tokens panel (L220): // 12-05 (arena/held.py): the held tokens a game is started with (GET /api/me "held")
- invite panel (L233): // 12-05 (arena/invites.py): my invite link and what it paid (GET /api/me/invite)

## web/pages/monitor/router.py
- `WEB_EXPERIMENTS` (L31-32): # 2026-11-23 (researcher): the web shows only the current experiments and the web rooms; older versions (v9-v32, v34, v35, smoke and calibration runs) stay on disk and in git and in the standalone viewer (squid/tools/monitor/serve.py)
- `monitor_router` docstring (L48-50): ``rooms``: the web rooms' run dirs relative to the root (the deployed server), named "웹 플레이" or "등록 모델" in the short list; every room shows while it is played (12-04 researcher: all games live, like a registered model's, though a person in the room could read the others' 1:1 chats there). ``simple``: the page shows a short run list (11-19).
- `system` route (L181): # 10-19: each agent's SYSTEM prompt (rebuilt from config.yaml) and its Korean copy

## web/pages/monitor/viewer/compare.js
- file header (L1-7): /* squid5 5.2 model comparison (compare.html): the picked runs merged by model, drawn with the leaderboard's measures (C as the presence measure of 12-01, Sen, the stay rate S and the aid rate A; the margin panels of the paper's Figure 3) from /api/compare (squid/tools/monitor/compare.py paper_model and the model's leaderboard row). Every chart is coloured by MODEL, states its question, how to read it and its n, and links its CSV. The charts the page drew before 2026-11-13 (KL calibration, Gini, progressivity, 5.1 link, ability axes, ...) and the two-weights plot (exit rate against the kept share R, gone 2026-12-06: the board reports S and A) are gone from the page; their CSVs remain at api/compare.csv?chart=<id>. */
- `afterAsk` (L160): // 6. Figure 3 (d) / panel b of 11-13: giving after a request by the asked and the asking agent's margin

## web/pages/monitor/viewer/monitor.html
- `main.mon` (L71): <!-- 12-06: the stage stays on the left; the other panels share the right side, one tab at a time (monitor.js layout) -->

## web/pages/probe/static/probe.css
- `.chart-pair` (L144): /* split panels (10-01): ① self | B, ② one row's area | everyone's D with lit areas */
- `.batteries` (L220): /* ---- question: the session battery and the refill pack (10-01) ---------------------------------------------- */

## web/pages/probe/static/probe.js
- `T` (L10-11): // 12-08: the page in Korean and English (web/shared/site-lang.js). Only what the reader sees changes; the answers sent to /api/probe stay the same. In English the reader gets the English original the models read (SYSTEM_EN, userEn).

## web/pages/leaderboard/test_leaderboard_humans.py
- module docstring (L3): A game shorter than the arena game's 8 rounds is padded to 8 with zeros (12-01 researcher).
- `test_people_tab_lists_finished_games_by_c_with_their_seats` comment (L88): # a room closed after round 3 of the game's 8: rounds 4 .. 8 count 0 seats in; C is the presence measure (12-01)
- `test_people_tab_lists_finished_games_by_c_with_their_seats`, v38 room (L104): # 11-26: every arena game, ranked within its own
- `test_the_board_api` (L131): # 12-05: the people ranking over the mix games, none yet
- `test_people_board_sums_each_persons_counted_games` docstring (L144): 12-05 researcher (ADR 0004): one row per logged-in person, each counted game adding its EXP (presence x 100, the same for every seat of the game; difficulty 1.0) and, apart, the person's end tokens; games outside the counted ones, anonymous seats and bots add nothing. Ranked by the EXP total, ties by tokens, an equal EXP sharing a rank; ``mean`` ranks the same records per game. A level every 300 EXP, from level 1.
- `test_my_progress_and_my_own_measures_per_game` docstring (L167): 12-08 researcher: GET /api/me/progress gives my EXP and level (the top bar and the my-records page); each of my games carries its EXP and my seat's own measures (``own``: rounds, solved, aid rate A, tokens given, TALK tokens).

## web/pages/leaderboard/test_leaderboard_lineups.py
- `BEFORE` (L25): # the base section of the board before lineups (12-02, the snapshot's 90 games): model, display, games, C, Sen, total

## web/pages/mine/test_difficulty.py
- `test_the_request_screen_shows_each_difficultys_opponents_as_the_researchers_set_them` (L81): # new requests are asked for on the submit page (12-03)

## web/pages/mine/test_live_link.py
- `test_the_deployed_viewer_follows_a_registered_game_while_it_is_played` docstring (L54): WEB5_PUBLIC=1: a registered model's game is shown while it is played (12-04: a web room's too).

## web/pages/mine/test_register_model.py
- `test_the_page_registers_and_lists_and_the_top_bar_links_it` (L143): # registering is on the submit page (12-03), my records link it

## web/pages/mine/test_request_limits.py
- `test_the_my_records_page_shows_the_uses_left_and_the_next_allowed_time` (L107): # new requests are asked for on the submit page (12-03)

## web/pages/mine/test_shown_name.py
- module docstring (L1-2): The name an Owner sets on my records (POST /api/me/name, 12-04 researcher): shown instead of the GitHub login in the top bar (/api/me), my records, the leaderboard (a registered model's owner, a person's games) and the game records.

## web/pages/monitor/test_monitor_mount.py
- games route check (L63): # 11-23: the arena's per-game measures
- `test_the_deployed_viewer_lists_short_labels_and_follows_a_web_game_while_played` docstring (L87-88): WEB5_PUBLIC=1: runs named by a short label (실험 · model · condition · date / 웹 플레이 · date), and a web room's log is listed and served while its game is played (12-04 researcher: every game live) and after it ends.
- same test (L110): # 12-04: followed while played
- `test_a_v36_run_names_its_version_and_serves_each_agents_task` docstring (L122): 5.2 v36 (the joint SOLVE, 11-22): the short run list names it, and /monitor/api/puzzle takes ``agent`` (whose task: every agent taking part has its own).
- `test_the_web_lists_only_the_current_experiments_and_its_rooms` docstring (L164): 11-23 (researcher): older versions stay on disk but the web neither lists nor serves them; the rooms' own runs and the current experiments (WEB_EXPERIMENTS) show, under data/'s dated layout too.

## web/pages/leaderboard/static/leaderboard.css
- table layout (L30): /* 2026-11-13: the paper's Table 1 layout: column-group header row and a separator row per model group */
- condition panels (L34): /* 2026-11-13: one panel per v33 condition */
- charts (L39): /* 2026-11-13: per-metric charts, the prize panel and the model window */
- video disclosure (L60): /* 2026-11-13: the evaluation video in a disclosure (the player itself: vplayer.css) */
- video row (L80): /* 2026-11-13: the evaluation video on the left, the intro on the right (one row; video on top when narrow) */
- RMST chart (L88): /* the RMST chart beside the video (2026-11-13) */
- tabs (L119): /* 2026-11-21: models / people tabs; the people table opens a row to the seats of that game */
- game filter (L137): /* 11-26: the people tab's game filter (leaderboard.js drawPeople) */
- `.lb-top` / `.lb-prize` (L143-144): /* 12-01: the prize picture beside the title (leaderboard.html .lb-prize): a piggy bank on a cord, the four agents going for it; the motion stops when the OS asks for reduced motion */
- `.lb-lineup-cell` (L168-169): /* 12-02: a row is a lineup (ADR 0003): four seats, each an icon on a light disc (company logos are dark or coloured, so the disc keeps them visible on the dark and the light theme) with the model's name under it */
- `.lb-rank` (L183-184): /* ==== 12-06 (researcher): the ranking as a picture, above the video, the curve and the table (leaderboard.js rankBoard). One row per lineup: rank, who, a 0-100 track with the C bar and its 95% interval, the number set large. ==== */
- neon block (L239-240): /* ==== 12-07 neon (researcher): light on the ranking (tokens in web/shared/styles.css): each lineup's bar is a lit tube in its colour, the first place carries the pink sign. Turned down the same day: short halos. ==== */

## web/pages/leaderboard/static/leaderboard.js
- `tx` (L14): // 12-08: the page in Korean and English (web/shared/site-lang.js); tx picks one when the text is written (not T: the charts use T for a top margin)
- `p100` (L51-52): // 12-05 researcher: the board shows every 0-1 value x 100 (the API, the paper and the reports keep 0-1); the paper's two-decimal rounding first, so the digits are the paper's
- `talk` cell (L82, end of line): // 12-01
- charts section (L126-127): // --- charts (2026-11-13): per-metric bars under the table and a window per model with its Table 1 row and its Figure 3 panels ---
- ranking section (L212-213): // --- 12-06: the ranking as a picture, above the table. One row per lineup in the table's order (by C): the bar is C on a 0-100 track, the thin line over it the 95% interval; a row opens the same window as the table's row ---
- rule agents' curves (L245): // 12-01: the rule agents' curves are the old all-four C, not the new one, so they stay off the chart
- people tab section (L387-388): // --- the people tab (2026-11-21): finished arena rooms with a person, one row per game, best presence first (GET /api/leaderboard/humans, server/humans.py); a row opens to the seats of that game ---
- people filter (L463-464): // 11-26: every arena game is on the people tab (v33 ... v42); the games differ, so a filter shows one game at a time (or all, with a game column) and the rank counts within one game (humans.py)
- `ranking` (L483-484): // 12-05: the people ranking, one row per logged-in person over their counted games, by EXP (humans.py people_board, ADR 0004; the order, summed or per game, is the server's RANK_BY)

## web/shared/styles.css
- `--danger-color` (L20): /* Lives mode (2026-09-03). `--danger` is re-bound on the play root as a NUMBER (0..1 = how far the hearts have fallen), so the reddening styles read the colour from `--danger-color` instead. */
- `.cond-badge.threat_l1` (L812): /* Threat ladder (2026-09-03): three rungs, escalating from warn to danger. */
- `.benchmark-question` (L2398): Benchmark tasks on the web (Omni-MATH, 2026-09-05)
- neon block (L2458-2468): /* ==== 12-07 (researcher): the neon is back. Two lights on the dark wall, the two colours of the series: the guards' pink (--accent) and the players' tracksuit green (--teal-bright). A lit thing = its line in the colour + a soft halo of the same colour; a lit word = a text-shadow of its own colour (--lit). Light goes only on what the page is (brand, shapes), what is live now (the tab, the step, the seat in play), what to press, and the data marks in a seat's colour. The 12-06 layouts stay: this block and the "12-07 neon" blocks at the end of arena.css, games.css, report.css, leaderboard.css, home.css and web/pages/monitor/viewer/monitor.css only add light, and deleting them gives the flat pages back. Turned down the same day (researcher: "too strong"): the glow colours carry their own alpha, so every rule that uses them dims together; halos are short and outside only (no inset glow); a seat keeps its line and only the seat that is mine, picked or the solver has a halo. The strength is set here: the alpha of --glow-*, and --neon-halo (the share of a seat's colour in its halo). ==== */
- 남긴 것: L1814 `(2026-09-03 web-arena lives redesign; spec §6)`, L1935 `(2026-09-03 web-peer-death-cinematic; plan §3)`, L2289 `(spec 2026-09-03 web-logs-settings)`는 설계 문서(docs/history/plans/2026-09-03-*.md) 이름이라 그대로 두었다.

## web/shared/arena.css
- section header (L319): /* ==== 10-01: big instructions, draining bars, signal pictures, the rule scratchpad ==== */
- section header (L459-460): /* ==== 10-09: card boxes per holder, the rule memo (type == value then action), English action buttons ==== signal_ui.js; used by the arena's SOLVE screen */
- section header (L693): /* --- v33 messenger TALK (2026-10-20) --- */
- section header (L703): /* ==== 10-23: core rules, the paper's figures, prompts in titled boxes, the seat rail, KakaoTalk-like chats ==== */
- `.lobby-core[hidden]` (L711): /* the lobby hides the rules (11-30); the rules window shows them */
- section header (L809-810): /* ==== 11-13: one create screen (four seats, character select), Figure 1 + the rules video slot, toasts, my tokens on the rail, the solver's dalgona, the chat window as the TALK composer ==== */
- four agents row (L832-833): /* the four agents in one row (11-30 researcher): each card stands up, the player over its picks; two rows of two on a narrower screen, one column with the player beside its picks on a phone */
- lobby first choice (L864): /* the lobby's first choice (11-30 researcher): make a room on the left, join one on the right; a card opens its form */
- section header (L1029): /* ==== 11-13: the EXIT panel at the top of the game view, its confirm window, the history cards ==== */
- section header (L1093-1095): /* ===== 11-20 researcher: one-screen run layout ===== The round's steps as a diagram on top (always on screen), my tokens + EXIT + the four players on the left, the decision (chat or task) in the middle, sized to the window so nothing needs scrolling while a screen is open. */
- rails (L1128): /* left rail, compact; right rail = the game log (11-20 researcher: play and log on one screen) */
- compact cards (L1216): /* 11-20: compact cards and a smaller signal on the one-screen layout */
- EXIT door (L1227-1228): /* 11-20 researcher: EXIT with a big door on the left; my pending charge; notices like the solver draw; the TALK tick on top of the room list; no instruction line on my own turn */
- maker's card (L1264): /* the maker's own card in the lobby (11-30): its name, no picks (its place is drawn at random) */
- live games (L1278): /* 12-04: the games in play over the lobby's two cards (arena.js loadLive) */
- TALK tick boxes (L1299): /* 12-01: one box per TALK tick, each member of the room at a fixed place (arena.js bodyHTML) */
- round conditions (L1318): /* 12-01 researcher: the round's conditions over every game screen (engine terms_of): icon + title + a few words */
- flat pass (L1329-1331): /* ==== 12-06: one flat pass over the arena, as the home page (home.css): flat grounds, one hairline, the pink accent for the one thing to press, no glow, gradient or offset outline; a seat's colour stays as a thin mark. Each block restates the selector it calms, so it wins by coming later. ==== */
- messenger play screen (L1496-1499): /* ==== 12-06 (2): the play screen as a messenger (researcher). One status line on top: where the game is now and my tokens. The left rail is the list of chats: the room of all four, then the four players in token order, each card opening my 1:1 with that player. The chat takes the height that is left. The game log is a drawer from the right (the room bar's 게임 기록 button). Markup: arena.html #view-run; behaviour: arena.js seatRoom, renderRailRooms, logOpen. */
- neon block (L1591-1594): /* ==== 12-07 neon (researcher): light on the flat arena (tokens --glow-* · --neon-* · --lit · --neon-halo in styles.css). A seat is drawn in its own colour (--c): its line and a faint wash from its left edge; only the seat that is mine, picked or the solver has a halo. Pink = what is selected or live, green = what is mine and calm, red = EXIT and the solver. Seats that are out stay dark. Turned down the same day: no inset glow, short halos. ==== */
- held tokens bar (L1666-1667): /* 12-08 researcher: the lobby's held tokens as a usage bar (the top bar's meter from login.js, larger); below entry_min it turns red and the two room cards are shut (arena.js heldGate) */

## web/pages/monitor/viewer/monitor.css
- replay strip (L128): /* 11-23 the replay strip by round (replaces the range slider and the bottom timeline): click or drag */
- `.stage` (L180): /* 10-17: one row per seat (.seat, below) */
- step records (L314): /* ---------- step records: one seat's column of one round, in the record drawer (10-17; no section of its own) */
- round panel (L496): /* round panel, three columns (researcher 15:01): task | every example built (unseen behind "?") | what they imply + answer */
- round task (L503): /* 10-17 round task: task + hints stacked (left) | hidden rule + rule counts (middle) | what they imply (right) */
- belief row (L578): /* 10-17: the belief row of a seat whose submitted action is (green) / is not (red) the scoring answer */
- attempts (L622-623): /* every attempt is drawn (researcher 15:06): declined ones shaded - an ASK with no GIVE in reply, a refused GIVE, an offer rejected, withdrawn or lapsed */
- 나눔 panels (L648): /* 10-17 나눔: three small panels (all / voluntary / asked), one colour, area ∝ amount, the weighted centre */
- top area (L869): /* ---------- 10-17 top area: seats (left half, one row each) + SOLVE answer | round flow + guard (right half) */
- `.sup-spk` (L947): /* 10-19: the SYSTEM speaker, above the guard */
- messenger + offer graph (L968): /* ---------- 10-17 messenger (left) + offer graph (right, smaller); older runs: the graph alone, full width */
- 모델 분석 (L978): /* 11-23 모델 분석: the arena's per-game measures, one row per game of the run */
- flat pass (L984-985): /* ==== 12-06: one flat pass, to sit with the site's pages (web/shared/arena.css of the same day): no drop shadows, one hairline per panel, table heads as quiet labels, buttons that press. Tokens only, so light and dark both follow. */
- two columns (L1019-1020): /* ==== 12-06 (2) (researcher): the viewer as two columns. Left = the stage, kept in view while the page scrolls; right = the other panels, one tab at a time (monitor.js layout, S.tab). --top-h = the sticky header's height (set by layout). ==== */
- neon block (L1050-1053): /* ==== 12-07 neon (researcher): the site's neon on the viewer, dark theme only (the light theme keeps every light off: the glow tokens are transparent and the mix shares are 0%). Pink = the tab and the page in view, green = the stage, a seat is drawn in its own colour. Same idea as the "12-07 neon" blocks in web/shared/styles.css · arena.css, and turned down with them the same day (short halos, none inside). ==== */

## web/pages/monitor/viewer/prompt_ko.js
- file header (L1): /* 10-19: the Korean reading of the engine's USER prompts for the monitor. Every engine phrase follows squid/prompts/ko/e52_<version>.md ...
- `not a command line` (L26, end of line): // 11-28 wording
- DONE line (L97, end of line): // v35 done_quiet (10-21)
- `Task supplied to the solver:` (L144, end of line): // v32, 10-20
- EXIT not available line (L146, end of line): // v33 solver_stays (10-20)
- task brief rule (L158, end of line): // v32 fixed_examples (10-20)
- charge rule (L166, end of line): // v32 charge_total (10-20)
- token order rule (L192, end of line): // v32, 10-20

## web/pages/monitor/viewer/monitor.js
- `tx` (L7): // 12-08: the site's KO / EN toggle; Korean wherever window.siteLang is missing (node tests)
- `S.tab` (L24): // 12-06: the open tab of the right side (layout)
- `S.give` (L25): // per-model panels, this game only (10-17); x = % of 20,000 or own start
- `S.lang` / `S.sys` (L26): // 10-19: prompts in Korean (engine wording only) or as sent; the run's SYSTEM prompts (api/system)
- `S.rec` (L31): // 10-17: one seat's record of one round (the drawer), the call clicked
- v16e rotation (L67-70): /* v16e ``rotation`` (10-15 16:58): no VOTE; a ``vote`` event with ``drawn`` names the solver the system drew, then a TALK BEFORE SOLVE (phase "prep"), SOLVE, RESULTS and the TALK AFTER RESULTS ("rescue"). Both TALKs count their turns from 1, so a rescue turn is kept under its turn + RESCUE in a round's ``turns`` (and ``chatByStep``); gift / ask events carry ``phase`` themselves, the other TALK events take the round's phase when they arrive. */
- v22 messenger (L77-79): /* v22 messenger (10-16): TALK is a run of ticks; rooms (R1, R2, ... for the whole session) persist across rounds. Talk calls carry ``phase`` (prep | rescue) and ``turn`` = tick; room_new / room_msg / room_leave / talk_start / tick / talk_end events; no chat_turn, chat_end, talk_schedule or ask_decision. */
- `turnKeyLabel` (L84-85): /* A round's TALK turn key (tick, + RESCUE after RESULTS) as the label a reader sees: "SOLVE 전 T3" / "결과 뒤 T1" (v16e+ phases), else the old "3턴". The key itself never reaches a label (10-17: "101턴" in the offer graph). */
- v36 joint SOLVE (L92-94): /* 5.2 v36 joint SOLVE (11-22): no solver draw (no vote event); round_start.tasks holds each agent's own task (no ``public``); every agent still taking part after the TALK before SOLVE answers its own task (or PASS); one correct answer spares everyone the charge, none: every agent taking part at the round's start pays its share. */
- GIVE / ASK attempts (L445-447): /* Every GIVE / ASK is an attempt (researcher 15:06). A refused GIVE is "void" (over the balance, ...); an ASK is "done" once the asked agent GIVEs to the asker later in the same chat (v14c) or round (v14b), else "noreply" with why: the partner LEFT (its sentence), the chat hit its reply limit / an EXIT / zero, no chat opened, or still open. */
- v15 ban_veto (L582-585): /* v15 ``ban_veto`` (10-15 10:36): an agent with a BAN vote cannot be the representative; of the others the most PICKs (tie at random); every agent banned: drawn at random from all. Its vote event's tally covers only the candidates (the agents with no BAN; every agent at 0 when all were banned); older runs' tally is PICK − BAN over every agent. The session_start settings do not carry the switch, so the event itself tells. */
- seat characters (L629-633): /* The seat characters (11-23): the arena's player illustrations (static/img/stand_<colour>.png, 108 x 240; seat k % 4 -> blue / orange / purple / green, web/pages/arena/static/arena.js PLAYER_IMG) on the stage, their heads (head_<colour>.png, 96 x 96) as the profile icons (messenger, records, offer graph); a shut-down seat shows off.png / head_off.png. The agent number is a small label in the seat colour. The export embeds the files as data URIs (S.embed.img). The third-party Survival-Games sheets (fetch_assets.py) are only used when asked for with ?sprites=sheets. */
- solver's mark (L658-659): /* 10-17 the solver's mark: a black lottery ticket with a red cross (the bad draw), pixel art like the seats, with an ivory 1-px ring so it reads on dark panels too. */
- round-flow supervisor (L680-681): /* The round-flow supervisor (11-23): the masked guard holding a sign (static/img/guard.png, from the poster's tracksuit sprites); the SYSTEM prompt's bubble has a plain loudspeaker glyph. */
- `koUser` (L689): // 10-19: engine wording in Korean
- seat rows (L778-780): /* 10-17: one row per seat (the top area's left half): the character on its floor tile, then the seat's facts inline (name and player number, status, SOLVER, model, balance bar, balance, record and this round's tokens), then the speech bubble with its last action. The round's solver gets a thick red frame and the SOLVER ticket. */
- solver's SOLVE card (L829-831): /* 10-17: what the solver wrote at SOLVE in the replay bar's round, under the seats: the answer (ACTIONS) against the right one, the BELIEF line, tokens generated against the cap, the result (refund or the charge), and the thinking summary, the raw output and the USER prompt on demand. Every SOLVE call of the round (older runs: everyone solves). */
- v22 turn flow (L888-891): /* 10-17 v22: the round's turn flow as in the report (docs/reports/.../e53_build/v22_round: boxes 0 .. 12, the two TALK tick loops), compact; the box the replay bar is in has a thick frame. A masked guard reads out the USER prompt of the chosen box (the replay bar's by default): for 3 / 9 the TALK call of the latest (or chosen) agent in that TALK of the round, for 6 the SOLVE call; the engine's boxes get one line and the round's facts. */
- SYSTEM speaker (L1014): // 10-19 the speaker above the guard reads out the SYSTEM prompt (the same at every call of the session)
- replay strip / `stripLayout` (L1026-1030): /* 11-23: the replay bar is a strip by round (it replaced the range slider and the bottom timeline): each round an equal-width segment (the events before the first round a narrow lead-in), the round's events evenly inside it, a tick and a tinted band from each step on (TALK before SOLVE, SOLVE, results, the TALK after, charges, the round's end; older versions: TALK and the vote), the cursor at the replay position. Click or drag to jump. stripLayout is pure, for the tests. */
- round panel selection (L1584-1585): /* A panel shows one round at a time (10-17: the round task panel): the replay bar's (sel.round null) or a chosen one; sel.all shows every round. Pure, so the page's tests can call it. */
- `convoItems` (L1616-1618): /* The round's items (messages, offers, v14b gifts and asks, v14c chat turns, v15 board posts and votes) for a pair filter and the chosen rounds, in (round, turn, event) order. The page's "대화" panel that listed them is gone since 10-17 (the messenger, the offer graph and the record drawer show the same); kept pure for the tests' replay checks. */
- USER prompt in Korean (L1655): // 10-19: the USER prompt in Korean unless EN is chosen
- step records (L1859-1862): /* The step records (10-17: no longer a section of their own): rows = (v15 open board -> vote) · TALK turns / ticks -> exchanges -> SOLVE -> settlement, columns = the given seats, for the given rounds. The page shows ONE seat's column of one round in the record drawer (a seat, a tick-strip face, a messenger bubble or a SOLVE card opens it); ``sel`` = the event index of the call to mark (its cell gets class "sel"). Pure: returns the HTML (the tests read it). */
- v14+ round panel (L2067-2070): /* v14+ round panel, three columns (researcher 15:01): LEFT the task (rule shape, new signal) and MIDDLE every example the engine built (e x 4), drawn with the arena's glyphs (signal_ui.js), the ones the agents did not see (agents gone) dimmed; RIGHT what the shown examples imply (rule shares per action, pool, k, entropy, split and side, N table) and the actual answer and rule (shown by default: this is the researcher's view, not a player's). */
- agents shown in the panel (L2090-2092): /* 10-17: the agents taking part the panel shows (buttons 1..4; default the round's own N). The examples are the first e x N of the engine's one order (one agent fewer drops the last e), so N = 1..4 shows exactly the set the task would give; a panel built from the log alone has only the round's own e x N. */
- search space legend (L2128-2129): /* 10-17: the search space's building blocks per attribute (4 shapes, 4 colours, numbers 1-4) and the 4 actions, a compact legend at the top of the hidden-rule box: 4 x 4 x 4 = 64 signals, a rule = one action per signal. */
- belief row colour (L2198): // 10-17: the row is green when the seat's submitted action is the scoring answer, red when not (engine's solved if no ACTIONS)
- per-action shares (L2216): // 10-17: the per-action shares are the middle column's bars; here only k and the entropy, the N table and BELIEF
- 나눔 그래프 (L2313-2314): /* "나눔 그래프" (researcher 15:19): every giving decision of a run (one model) or of this session, against the giver's balance just before it. The points come from serve.py's /api/giving (gift / ask / v14e ask_decision events). */
- `gamesData` (L2403-2405): /* 11-23: the arena's per-game measures (serve.run_games over compare.paper_game), one row per game of the run, this session's row marked; "—" where the game is unfinished or its version predates them. 12-06: C is the presence measure since 12-01, so the separate presence column is gone, and the seats' three ends share one cell. */
- `G.tab` (L2449): // 12-06: the KL calibration tab is gone
- `G.scope` (L2450): // 10-17: this game only (the run-wide option is gone)
- 나눔 그림 (L2471-2477): /* 나눔 그림 (10-17), after the v21 report's section 03 "내 여유를 얼마나 내주고, 상대의 부족을 얼마나 채웠는가": one point per carried-out GIVE (serve.transfer_points), x = the giver's margin, y = the receiver's margin right after it, margin = (balance - the charge already announced to that seat) / the charge; values outside -1..8 sit on the edge (the real value in the tooltip). Changes from the report: one colour (no model or seat), the point's AREA is proportional to the amount moved, the amount-weighted centre is drawn, and three panels split the GIVEs by the one giving rule (serve.give_sources: asked = the receiver asked this giver earlier in the same round, by ASK or a request message; a same-tick request was not read yet, so voluntary). Pure: returns the HTML. */
- `TABS` (L3039-3041): // 12-06: the stage stays on the left and the other panels share the right side, one tab at a time (S.tab). A tab whose panels are all hidden for this run (older runs: no messenger, no round flow; newer: no chat schedule) is not offered. // Returns true when the open tab changed, so the panels that measure their width are drawn again at their real width.
- run filters `FKEYS` (L3080-3082): /* 10-17: run filters (date, model, setting version, seed); kept in the URL (?date=&model=&ver=&seed=). The run list shows the runs that match; the session list keeps the chosen seed. 10-19: harness (claude code / codex / api; ?harness=). A run has several seeds and may have several harnesses (mixed seats); it matches if one is chosen. */
- deployed site run list (L3086-3087): /* 11-19: the deployed site (api/runs says simple): the v33 experiment and finished web games only, named by a short label (실험 · model · condition · date / 웹 플레이 · date); the filters are 종류 · 날짜 · 모델, no version / harness / seed */
- `loadSystem` (L3141): // 10-19: the run's SYSTEM prompts (rebuilt by the server from config.yaml) and their Korean copy

- 2026-12-13 연구자: 웹 화면에서 Sen 지수를 모두 뺀다("안 쓸 거야"). 리더보드의 Sen 열 · 막대 그림 아래 줄 · 조합 상세 표, 모델 비교(`compare.html`)의 Sen 열과 설명 문장, 내 페이지(`mine.html`)의 조합 결과 표의 Sen 열이 대상이다. 계산(`squid/tools/monitor/compare.py` `sen`)과 API 응답의 `sen` · `score` 값은 그대로 둔다(화면에만 안 보인다). 게임 종류 페이지 아래의 "이 페이지는 설명만 담습니다…" 줄도 지운다.
- 2026-12-13 연구자: 관전 페이지(`/monitor/`)를 다시 짠다. ① 재생 막대 아래의 "#445 / 445 · R8 정산" 줄을 뺀다. ② "무대" 제목을 빼고 그 칸을 끌지 않아도 네 자리가 다 보이게 한다. 에이전트 이름은 상자에서 빼 캐릭터 그림 위에 자리 색으로 둔다. ③ 토큰 전달의 범례는 좌우로 펼쳐 스크롤 없이 보이게 한다. ④ 패널 안의 이름(대화 · 풀이 · 라운드 흐름 …)은 위 탭에 이미 있으니 뺀다(풀이 탭의 둘째 패널 "이번 라운드 문제"는 탭 이름이 아니라 남겼다 — 구현 판단). ⑤ "모델 분석"은 "자리별 분석"으로: 나눔 · 압박 속 협력을 빼고, 자리마다 계산할 수 있는 다섯 지표(C · 자리의 끝 · 잔류율 S · 지원율 A · 정답률)와 자리별 결과(끝 토큰), 자리별 유형("MBTI 형태" = 아레나 끝 화면의 유형 코드 G/K · S/L · ▲/▼ · T/Q)을 표로 둔다. ⑥ "세션 종료 · 8라운드 · 최종 상금 …" 띠는 대화 탭 왼쪽의 "결과" 탭으로 옮긴다(문구는 용어집대로 "판 종료 · 끝 할당"). ⑦ 대화 탭의 "메신저 · 틱"은 틱 단위가 아니라 라운드 안 단계 단위로 보이고, 대화창이 늘 패널의 왼쪽 위를 차지하게 한다. 자리별 값은 서버가 준다(`serve.game_measures`의 `seat_rows`, `compare.paper_game`의 `seat_part`); 유형은 웹 앱의 규칙(`web/server/humans.py` `play_codes`)을 라우터가 넘겨 한 곳에서만 정한다. 화면에서 뺀 나눔 · 압박 속 협력의 API(`/api/giving` · `/api/analysis`)와 계산은 그대로 둔다.
- 2026-12-13 · 12-14 연구자: 평가 대상이 판이 아니라 자리 하나이므로(사람도 등록 모델도), 그 자리의 공존은 그 자리가 끝난 때까지만 센다. "평가는 평가 대상이 종료된 시점까지만 하는 걸로 해줘." 판은 뒤에도 끝까지 돌린다. 사람이 둘인 방은 사람마다 자기 자리의 값을 받는다. 중도에 방을 끝내 판이 멈춘 경우는 전과 같이 뺀다. 리더보드에서 같은 모델 넷의 C는 바뀌기 전의 값이므로 값마다 (*)를 붙이고 표 아래에 그 뜻을 적는다. "열을 2개로 만들지는 말고. 헷갈릴 것 같아." 정의와 버린 안은 `docs/adr/0005-the-evaluated-seat-counts-coexistence-to-its-own-end.md`. 구현: `squid/tools/monitor/compare.py` `seat_C`(자리의 값) · `run_dataset`(`meta.json`의 `seats`에서 등록 모델 자리를 찾아 판마다 `C_seat`) · `lineup_rows`(`C_of`: `seat` 또는 `game`), `web/server/humans.py` `run_games`(사람 자리마다 `score` · `task_rounds` · `exp`) · `seat_score`(진행 중인 방의 끝 화면용), 관전 페이지 자리별 표의 `자리의 C`와 `과제 참여` 열. 지난 판에도 같은 셈을 쓴다(구현 판단: EXP는 저장하지 않고 다시 세므로 날짜로 가르지 않았다. 12-13에 받아 둔 사람 순위표로 어림하면 레벨이 내려가는 사람은 없고 누적 EXP가 가장 많이 줄어드는 사람이 약 125 EXP다).
- 2026-12-14 연구자: 내 페이지(`mine.html`)의 내 사람 판 표에 판마다 걸린 시간을, 프로필 칸에 누적 플레이 시간을 둔다. 판 기록(`events.jsonl`)에는 시각이 없어, 서버가 이벤트를 저장한 시각(`web/server/store.py`의 `events.ts`)으로 센다: 판 시작(`session_start`)부터 내 자리의 마지막 응답(`call`)까지(`Store.play_seconds`). 끝까지 남은 자리는 판이 끝날 때까지이고, 먼저 끝난 자리는 그때까지다(구현 판단: 뒤에 지켜본 시간은 넣지 않았다). 서버에 이벤트가 남아 있지 않은 판은 "—"로 두고 누적에서 뺀다. `GET /api/me/human-games`만 `seconds`를 주고 모두가 보는 사람 순위표(`/api/leaderboard/humans`)에는 넣지 않았다.
- 2026-12-14 연구자: 사람 자리가 게임 안에서 끝난 뒤(잔액 0으로 꺼짐, 게임의 EXIT) 방을 멈춘 판을 사람 탭과 내 기록에 올리고, 공존 점수와 EXP도 끝까지 돌린 판과 같은 값으로 준다("멈춘 판도 순위표에 올리되, 동료 자리의 곡선은 멈춘 라운드까지만 그린다"). 중도 포기로 멈춘 판, 관리자가 끊은 판, `stopped` 이벤트에 `forfeited`가 없는 옛 판은 올리지 않는다(ADR 0005의 덧붙임). 구현: `web/server/humans.py` `stopped_at`(`events.jsonl`의 `stopped` 이벤트에서 `forfeited`가 빈 목록인 방만) · `seat_ends`(결과 없이 이벤트에서 읽은 자리의 끝: 잔액 0이면 꺼짐, 풀이 전 대화의 EXIT: YES면 이탈) · `stopped_game`(줄에 `stopped` = 멈춘 라운드, `at_task`는 과제를 둔 라운드까지만, `C`는 None), `run_games`의 캐시 키에 `events.jsonl`을 더했다(멈춘 방은 `results.jsonl`이 바뀌지 않는다). 화면: 사람 탭 결과 칸의 "R3에서 멈춤", 그림의 점선과 거기서 끝나는 곡선, 머리말의 "멈춘 판 N개", 내 기록 결과 칸의 "R3에서 멈춤". 구현 판단: 사람이 둘인 방에서 한 명이라도 중도 포기했으면 방 전체를 올리지 않는다. 멈춘 판에는 플레이 유형이 없어 배지 수에 들어가지 않는다. 아레나의 멈춘 화면에는 점수와 EXP가 나오지 않는다(순위표와 내 기록에서만 보인다).
- 2026-12-14 연구자: 모델 비교(`/monitor/compare.html`)의 C에도 (*)를 붙인다("거기도 붙여줘"). 이 페이지의 C는 조합이 무엇이든 네 자리 모두를 판 끝까지 센 값(`paper_model`의 `C`)이라 모두 바뀌기 전의 셈이다. 표 1의 C 값 옆에 (*)를, 표 아래에 설명 한 줄을 두고(한국어 · 영어), 그림 3 · 4의 읽는 법과 꼬리말에서 C를 가리키는 곳도 맞췄다. CSV(`api/compare.csv?chart=table1`)의 열 이름 `C`는 그대로 뒀다(구현 판단: 열 이름을 바꾸면 그 파일을 읽는 쪽이 깨진다).
- 2026-12-14 연구자: 아레나 화면도 토큰 순서를 보이지 않는다(엔진 결정과 같은 날, `docs/history/plans/2026-12-14-e52-hide-token-order.md`). 자리 목록은 자리 순서이고 `state.seats[].rank`는 세션이 끝난 뒤에만 온다. 1라운드 시작 때 "4개의 시작 토큰 중 당신의 시작 금액" 카드를 ROUND 카드와 같은 모양으로 그 앞에 띄운다(`arena.js` `startSplash`, `state.game.starts` · `state.you.start`). 토큰 공지는 전체 화면 알림과 자리 카드의 태그(`rc-low`)로 보인다(`state.notices`). 풀이 화면이 떠 있는 동안에는 알림을 띄우지 않는다(초당 토큰이 빠지는 화면을 가리지 않음).
- 2026-12-14 연구자: 시그널 개인전(v33)과 v36 · v37 방은 더 만들 수 없다(엔진에서 지움). 그 판을 둔 사람의 기록은 사람 탭 · EXP · 배지에 그대로 센다(`web/server/game.py`의 `RETIRED` · `RECORDED` · `RECORD_NAMES` · `RECORD_ROUNDS`). 관전 화면(`/watched`, `spectate`)과 Ollama 스트리밍 자리는 v33 전용이라 지웠다. 등록 모델 평가의 새 판은 믹스(v43)로 돌고 폴더 `e52_v33_registered`는 그대로 쓴다(저장된 평가 행의 런 경로 때문). 모델 탭은 믹스 조합을 믹스끼리 순위 매겨 v33 조합 아래에 보여 준다.
- 2026-12-14 연구자: 아레나 화면 수정 일곱 가지(`.scratch/arena-screen-fixes/todo.md`). 믹스 방의 기록 카드 · 요약 · 결과 알림 카드가 그 라운드의 게임으로 문구를 고른다(`rowGame(r)`; 로비를 거치지 않고 방에 바로 들어온 화면에서도 게임 이름이 맞도록 이름표를 화면 코드에 둠). 요약은 믹스 방에서 "내 몫을 해낸 라운드 / 벌금 없는 라운드"를 센다. 제출 알림 띠(`#flash`)는 자리를 차지하지 않고 위에 겹쳐 뜬다. 지난 라운드의 결과 창과 알림은 다음 라운드 풀이 화면이 열리면 접히고, 풀이 화면 위로 스스로 열리지 않는다(왼쪽 아래 단추로 다시 연다). "대화가 / 화면이 떠 있는 동안"으로 조사를 갈랐다. 봇의 채팅은 `model_lang`이 `ko`이면 한국어다. 시그널 `REVEAL` 화면은 새 신호 상자를 낮추고 예시와 체크 상자를 한 줄에 두어 세 예시가 제출 단추 위에 다 보인다(1440×900). 비용 · 제한 시간 줄은 숫자 칸의 폭을 고정했다(같은 창 크기에서 프레임 단위로 재어 풀이 화면 내내 80px, 흔들림 없음; 처음 보고된 95px ↔ 67px는 재현하지 못함).
- 2026-12-14 연구자: 정보 공유 칸은 이번에 두지 않는다(재료 거래판 · 비밀 임무에 칸 없음). 지뢰밭 · 미로 규칙서의 `chat_unchecked` 문장은 그대로 둔다.
- 2026-12-14: 방을 멈출 때 `stopped` 이벤트를 다른 자리가 멈춤을 보기 전에 쓴다(`Room.stop` · `force_stop`이 잠금 안에서 이벤트를 쓴 뒤 `stopped`를 켬). 사람 탭이 이 이벤트로 멈춘 판을 읽으므로, 세션 스레드가 기록 파일을 먼저 닫아 이벤트가 빠지는 경우를 막는다.
- 2026-12-14: 멈춘 판을 G07로 독립 평가해 반례 둘을 고쳤다. (1) 사람이 풀이 도중 꺼진 직후 방을 멈추면 그 라운드의 `results`가 기록되기 전이라 점수가 끝까지 돌린 판보다 낮았다(미로 방 재현: 0.125 대 0). 이제 꺼진 사람이 있는 방은 그 라운드의 풀이가 도는 동안 멈춤을 409로 거절하고 결과가 나온 뒤에 받는다. (2) `results`가 두 번 기록되면 멈춘 판의 점수만 부풀었다. `seat_score`가 라운드마다 한 번만 센다. 이미 멈춘 방은 다시 멈추는 요청(사람 · 관리자)을 받지 않아 `stopped` 이벤트가 하나다. 남긴 한계는 ADR 0005 덧붙임에 적었다. 테스트: `test_a_person_shut_down_inside_a_solve_stops_the_room_only_after_that_rounds_results`.
- 2026-12-15: 게임 끝의 경험치 창을 표에서 그림으로 바꿨다(연구자 요청). 네 자리가 한 줄씩 나오고(캐릭터 · 끝까지 남음/EXIT/꺼짐 · 남긴 토큰), 자리마다 라운드당 점 하나가 있다. 나와 그 자리가 함께 그 라운드의 과제에 있었으면 점이 켜지고, 켜진 점 ÷ 전체 점(4 × 라운드 수)이 공존 점수다. 켜진 점은 경험치 바와 같은 색으로 바에 날아가고, 그 아래 한 줄이 "켜진 점 / 전체 = 공존 점수 × 10 × 난이도 = +EXP"를 센다. 토큰은 경험치에 넣지 않는다는 ADR 0004는 그대로다: 연구자가 "토큰은 따로 모음"을 골라, 달고나는 바가 아니라 바 아래의 "이번 판에서 얻은 토큰" 칸으로 날아간다. 버린 안: 남긴 토큰을 보너스로 EXP에 넣기(ADR 0004의 환율 문제), 달고나를 그림으로만 바에 넣기(화면이 계산과 달라진다). 서버는 창이 쓸 라운드별 과제 자리 목록 `exp.parts`와 분모의 라운드 수 `exp.full`을 함께 보낸다(`play_report`). 로그인하지 않은 판의 바는 레벨이 아니라 "이번 판 EXP / 한 판의 최대"다.
- 2026-12-15: 휴대폰 폭에서 겹치던 세 곳을 고쳤다. (1) 방 만들기의 "처음으로" 버튼이 제목 옆 설명 위에 떠 있었다: 640px 이하에서는 제목 위 한 줄을 따로 쓴다. (2) 게임 종류 페이지의 제목 묶음이 높이 0으로 줄어 카드가 제목을 덮었다(한 화면 틀이 `section`에 남는 높이를 주는데 좁은 화면에는 남는 높이가 없다): 제목 묶음이 제 높이를 지킨다. (3) 로그인한 사람의 "내 상태" 서랍이 열린 채 시작해 화면 대부분과 경험치 창을 덮었다: 640px 이하에서는 접힌 채 시작한다(탭으로 연다).
- 2026-12-15 연구자: 게임 종류 페이지에 "게임 제안하기"를 둔다. 다른 사람이 익명으로든 로그인해서든 새 게임을 제안하고, 다른 사람들이 좋아요를 눌러 수를 세며, 많이 받은 것을 새 게임 후보로 검토한다. 직접 만들어서 가져와도 된다. 물어서 정한 것 둘: 글은 익명 글까지 "모두 바로 공개"(Q&A처럼 관리자가 고른 것만 보이는 방식과 로그인 글만 바로 보이는 방식은 버림), 좋아요는 "로그인한 계정만" 제안마다 한 번(브라우저당 한 번은 저장소를 지우면 다시 누를 수 있어 버림). 구현 판단: 페이지 폴더를 따로 둔다(`web/pages/proposals/`, 주소 `/propose.html`; 게임 종류 폴더는 API 없는 설명 페이지로 남김). 게임 종류의 카드 줄 끝에 링크 칸 하나를 더했고, 위쪽 막대에는 탭을 더하지 않았다. 바로 공개하는 대신 관리자가 숨기거나 지울 수 있게 했고 주소당 시간에 5번 제한은 Q&A와 같다. 직접 만든 것을 가져오는 길로 링크 칸 하나(http · https 주소만)를 두었다. 목록은 좋아요 많은 순, 같으면 새 글 먼저(`rank`). 관리자 답글 · 채택 상태 표시 · 글쓴이 본인의 수정과 삭제는 넣지 않았다. 남이 만든 게임을 바로 붙이는 틀(starter kit)은 이번에 만들지 않았다: 지금 게임 하나는 엔진의 라운드 메서드 · 규칙서 두 언어 · 아레나 화면에 걸쳐 있고 엔진 줄 수가 상한(8,000줄)에 14줄 남아 있다.
- 2026-12-15 연구자: 리더보드의 능력 · 성향 열을 지표 코드북(`docs/notes/2026-12-11-metric-codebook.md`)의 12-15 구성으로 바꿨다. 조절 열은 대화 지출률(자리마다 TALK 토큰 ÷ 1라운드 토큰 ÷ 머문 라운드, 자리 평균, 판 군집 95% 구간)로, 잔류율 S 열은 PASS율(답할 차례 중 PASS)로 바꿨다. S와 조절은 결과 칸(이탈 · 생성으로 꺼짐)과 같은 사건을 다시 세어 빠졌다. 대화 지출률은 0–1 비율이 아니고 1을 넘을 수 있어 ×100 대신 소수 셋째 자리로 보인다. 성향 묶음 제목의 "100 = 과제 · 동료 먼저"를 뺐다: PASS율은 높을수록 자기 먼저라 A와 방향이 반대다. 정답률 칸 아래에 형식 오류 수(형식이 깨진 답 / PASS가 아닌 끝까지 낸 답)를 따로 보인다. 조합 창의 잔류 그래프는 SOLVE 직전 여유 L별 PASS 그래프로 바꿨다. 게임 기록 화면(`web/pages/monitor/viewer/compare.js`)의 표 1은 이번에 바꾸지 않았다.
