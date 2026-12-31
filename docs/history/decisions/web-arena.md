# 웹 아레나 코드의 결정 기록 (2026-12-08 코드 주석에서 옮김)

이 문서는 `web/pages/arena/`의 코드 주석과 docstring에 있던 날짜 붙은 결정과 이력을 원문 그대로 옮긴 것이다. 코드에는 지금 하는 일만 남겼다. 줄 번호는 2026-12-08 옮기기 전 기준이다. 항목 하나는 바꾼 주석 하나이고(여러 줄 주석은 한 문단으로 이음), 긴 docstring은 바꾼 문장만 옮겼다(`…`).

## web/pages/arena/__init__.py

- `mount` (L34): 12-05: no room runs yet, so a held-token entry still open is a game the server went down in
- `mount` (L35): 12-08: a refusal a person reads is "Korean\nEnglish"; the arena page shows the half in the site's language (arena.js api)
- `held_ok` (L38): 12-05 (arena/held.py): a logged-in person sits down only holding the largest seat start; anonymous play as before.
- `models` (L72-75): What the lobby offers for model seats; ``available`` says whether the server holds the key (never its value). The deployed server lists its experiment seats only to a request with the seat code (header X-Seat-Code), except the open ones (WEB5_OPEN_SEATS), listed to everyone. 12-08 researcher: a site admin (WEB5_ADMINS) logged in gets every seat without the code (``seat_admin``).
- `trial_ok` (L101): 12-05 (arena/trial.py): on the deployed server, an address starts a few games a window without a login.
- `create_room` (L136): the code is never stored; 12-08: an admin needs none
- `create_room` (L145): logged in: the seat is the Owner's (anonymous otherwise, as before)
- `start` (L186): 12-05: each anonymous person's game counts against their address's trial games
- `force_stop` (L274): An admin (WEB5_ADMINS) ends a room in the lobby or in play, whoever still takes part (12-04 researcher).
- `live_games` (L287-289): The games in play on this server, for the lobby's list over its two cards (12-04 researcher): every arena room in play (``watch``: its run dir and session in the game-log viewer, which follows it live) and every registered model's evaluation game in play (``link``: the same viewer). ``admin``: the asker may force-stop a room.

## web/pages/arena/engine.py

- `module` docstring (L14-15, v39 sentence): … ``version: "v39"`` is the invisible-wall maze on the v36 round (``game.maze``; 11-26 third revision: SOLVE is up to ``max_turns`` move turns) …
- `module` docstring (L41-47): A person does not generate tokens, so stand-ins are charged: on a SOLVE screen the seconds it is open x ``rate``; on a TALK screen the characters typed into its message boxes x ``char_rate`` (every character typed, deleted ones too; the page counts them and sends the count with the reply, 11-20 researcher: a TALK screen no longer drains with time; 12-01 researcher: a TALK inside SOLVE, phase "move" (the maze's TALK before a move turn, the minefield's TALK AT SOLVE, where the board is in view), is charged like SOLVE, its seconds x ``rate``, and never its characters).
- `SEAT_CODE` (L187-190): The deployed server offers only the experiment seats named in WEB5_SEATS (CLIs logged in on that VM: Claude Code with its setup token, Codex with its own device login), and only to a room maker who gives WEB5_SEAT_CODE (the researchers); without the code it offers none, as before. The seats named in WEB5_OPEN_SEATS (12-04 researcher: public_luna) are offered to everyone, code or not, within the same model-room limits (LIMITS).
- `HUMAN_RATE` (L267): a person's tokens per second on an open SOLVE screen (11-20 researcher: a quarter of 40; 11-19: was balance_pct / 1200 = 83.3)
- `HUMAN_CHAR_RATE` (L268): a person's tokens per character typed on a TALK screen (11-20 researcher: TALK by typing, not time; a fifth of 10)
- `talk_timeout_s` (L292): one TALK screen (11-20 researcher: an hour)
- `rooms_of` (L498): 12-01: "move" = a maze
- `results_of` (L522): v39 (11-26 third): how SOLVE ended, each agent's cells, wall hits (where: *me*'s own only),
- `board_result` (L564): 11-30: a variant round's holes
- `maze_result` (L568-571): v39 (11-26 third): a results event's ``maze`` as everyone is told it: how SOLVE ended (``end``: goal | stay | cap | gone, after move turn ``last``), who is on the goal, each agent's cells and wall-hit count, whose SOLVE tokens came back, and per move turn each agent's cell, whether a wall stopped it and whether it is on the goal (never where the wall is). ``met`` = no charge (an agent on the goal).
- `trade_of` (L627): 12-08
- `mines_of` (L633-635): v38: *me*'s board this round as its prompts show it: the public cells, its own area's cells (numbers), its area, the dark areas (agents gone at the round's start), and the round's numbers. 12-01: *hidden* (the TALK before SOLVE) shows no cell; ``got`` = the cells shared with *me* by each sharer (and when), ``shared_to`` = whom *me* shared with.
- `mines_of` (L636): 11-30: the round's settings (a variant)
- `terms_of` (L651-653): 12-01 researcher: the round's conditions, one short line each, for the strip over every game screen: the end allocation, when the charge falls, whose SOLVE tokens come back, the game's own cost, EXIT, and zero (in that order; ``k`` picks the page's icon). Each line also in English (12-08: ``t_en``, ``d_en``; the page shows the site's language).
- `variant_label` (L702): 11-30: the round's variant as the page names it (its ``ko`` label, else its name); None without variants.
- `tick_key` (L708): A TALK tick as a key: (move turn, tick) in a maze TALK between move turns (12-01: each restarts at tick 1).
- `outcome_of` (L716): v38 (12-01): opened cells and no mine, in a round with no mine opened: no refund, not wrong
- `talk_view` (L767-768): 11-26: SHARE before SOLVE; 12-01: and before each move turn; v38: in the TALK AT SOLVE
- `talk_view` (L770): 12-01: the move turn this TALK comes before
- `solve_view` (L782): v39 (11-26 third): one move turn (tick = the turn); the reply is MOVES (+ SHARE, TO)
- `solve_view` (L788): 12-01: MOVES only; SHARE and chats are in the TALK before the turn
- `solve_view` (L797): v42 (12-01): tick 1 = the team vote (TEAM), tick 2 = the team's cards (CARD; the team only)
- `cost` (L890-892): (tokens, seconds open): a SOLVE screen costs its seconds x ``rate``, a TALK screen its typed characters x ``char_rate`` (``p.typed``: 0 until the reply brings the count, so an open TALK screen never drains); 12-01: a TALK inside SOLVE (phase "move") costs its seconds x ``rate``, like SOLVE (``timed``).
- `complete` (L906): 12-01: the conditions strip over the game screen
- `timed` (L982-983): 12-01 researcher: a person's screen charged by its open seconds: SOLVE, and a TALK inside SOLVE (phase "move": the maze's TALK before a move turn, the minefield's TALK AT SOLVE), where the board is in view; other TALKs by characters.
- `BotSeat` docstring (L1051-1052): With ``trade.exchange`` (12-08) it also SENDs a spare card back to each bot whose plan hands it cards, and repeats its half for a person each later tick until that exchange runs (the person SENDs it a card at the same tick).
- `__init__` (L1063): 12-08 exchange: (round, person) -> the card it offers that person
- `_moves` (L1111-1113): v39, one move turn (12-01: MOVES only): STAY one time in five (another agent may reach the goal: free-riding); else the shortest route to the goal over the walls it hit and those of maps shared with it (an unknown wall counts as open), at most ``max_route``.
- `_share` (L1121-1122): v39, the TALK before a move turn (12-01: SHARE moved there from the move reply): half the time, SHARE its map with a random non-empty set of the others taking part.
- `_cards` (L1144): 12-08: a card back to each bot whose plan hands it cards (an exchange needs two SENDs)
- `_cards` (L1151): 12-08: a card a person asked for, offered again each tick until an exchange with it runs
- `_open` (L1178): 12-01: shared cells too
- `_open` (L1180): 11-30: a hole is never opened
- `_talk` (L1199): v38 (12-01): in the TALK AT SOLVE, SHARE
- `_talk` (L1211): 12-01: maze
- `run_config` (L1378): a v36 room's run names its version (v33 rooms: as before)
- `seats_info` (L1560-1563): Who sits where; a person who joined logged in also carries ``account`` (the Owner's account id), which the run dir and the room's record keep (the leaderboard's people tab counts only those seats), and from the start ``progression`` (12-05 researcher: the EXP, level and difficulty the game began with, and the EXP a level took, so that the games played for EXP can be told apart later).
- `_enter` (L1570-1571): 12-05 (arena/held.py): take each logged-in person's seat start (the seats as the preview draws them) from their held tokens, all or none; their balances before. Nothing is taken when anyone holds too little (ValueError).
- `warn` (L1720): A toast on every seat's page; ``text_en`` its English (12-08: the page shows the site's language).
- `_run` (L1808): 12-05: the server's end gives the seat starts back; an end by play keeps them
- `force_stop` (L1845-1846): An admin ends the room whoever still takes part (12-04 researcher): like ``stop`` without its checks. Every seat's next call (a person's open screen too) raises ``RoomStopped``; the status becomes "stopped".
- `_last` (L1907): 12-01: the maze's TALKs between move turns repeat their ticks
- `round_rows` (L1955-1957): v39 (11-26): solved = no charge (an agent on the goal) v38: solved = the safe cells reached the target (the board, public after RESULTS); v41: solved = the items built reached the target (the hands, public after RESULTS)
- `state` (L2032): out: it watches every chat (11-19 researcher)
- `state` (L2046): 12-01: this screen drains with time (SOLVE, or a TALK inside it)
- `state` (L2054): 12-01: the end screen's play report (after the game)
- `PLAY_TYPES` (L2059-2062): 12-01 researcher: the end screen's play report. A seat's type is read from the game's own record only, by three letters (and a fourth, talk, kept in the code only): G gave at least as many tokens as it received, else K; S still in when the last round started, else L; up (▲) its end tokens at least the table's mean, else down (▼); T at least one message per round it took part in, else Q. Names and one-liners are fixed text, never written by a model.
- `PLAY_TYPES_EN` (L2069): 12-08: the same, in English
- `play_report` (L2171-2172): 12-05 researcher: the EXP window (web/server/humans.py exp_view), the game padded to its arena game's round count as the leaderboard counts it
- `play_report` (L2178): 12-05: the held tokens this game took (its seat start)

## web/pages/arena/static/arena.html

- `unfinished` (L42): a room this browser left while it still runs (12-03): back into it or end it; no other room until then
- `lobby-video` (L84): the rules: hidden in the lobby (11-30 researcher), the rules window opens when the room is made
- `live-games` (L97-98): 12-04: the games in play on this server (GET /api/live), over the two cards: watch any of them live in the game-log viewer; an admin (WEB5_ADMINS) may force-stop an arena room (arena.js loadLive)
- `phase-bar` (L191-192): 12-06: the play screen as a messenger. One status line on top (where the game is now + my tokens), the people as the list of chats on the left, the chat itself taking the height that is left; the game log is a drawer
- `log-rail` (L292): the game log: a drawer from the right, opened by the room bar's 게임 기록 button (12-06; it stood beside the play)
- `end-sub` (L305): 12-06: one result screen (my type beside how the four seats ended), then the rest behind tabs
- `exp-modal` (L380): 12-05: the EXP window after a game (st.report.exp: engine.play_report, web/server/humans.py exp_view)

## web/pages/arena/static/arena.js

- 파일 머리 주석 (L10): … v39 = the invisible-wall maze on the v36 round (st.game.maze; 11-26 third revision): a new maze every round; …
- 파일 머리 주석 (L19-20): v40 (the arena): the lobby picks a GAME from /api/models games (cards, ?game=<key> preselects); a room names its game (st.game.name) where it used to show a version; each game still plays its own config (st.game.version).
- `tx` (L28): 12-08: text this script writes, in the site's language (site-lang.js) at the moment it is written
- `PHASE_KO` (L55): move: 12-01, a maze TALK before a move turn or the minefield's TALK AT SOLVE
- `loginHeaders` (L142-143): logged in (login.js): making or joining a room ties the seat to the Owner's account, and only those games reach the leaderboard's people tab; anonymous play is as before
- `paintHeld` (L145-146): 12-05 (arena/held.py): a logged-in person's held tokens under the lobby cards (GET /api/me "held"); a game takes the drawn seat's start from them, and the tokens a game leaves never come back
- `heldGate` (L153-154): 12-08 researcher: the held tokens as the top bar's meter (login.js window.web5Held), larger, coloured by what is left; below entry_min the two room cards are shut, so no game is started (the API refuses it too: 409)
- `PLAYER_IMG` (L194-198): the four seats, character-select style: one row per seat (AGENTS order) with its tracksuit player; the row's pick goes to the server as settings.plan[i] (engine.RoomSettings.plan): me | human | model. A model seat is picked as provider (Claude Code / Codex: an experiment seat, its run config as is; Ollama API), model and think level. (11-30 researcher: no bot or empty choice in the lobby; a human seat nobody took still gets a bot at the start. The maker's own seat is not picked: it is drawn at random each time the lobby opens, shown with the maker's name.)
- `createHint` (L298): 11-30 researcher: no rules text here (the rules window has it); only what blocks the room
- `NAME_KEY` (L304-307): the lobby's steps (11-30 researcher): the invitation (invite.js) every time a person comes to the arena page (a load, a reload, or back/forward from another page; not when leaving a room within the page), then a choice between making a room (left) and joining one by code (right); a pick opens that form, "처음으로" comes back. The name given on the invitation fills both forms and is kept for the next visit.
- `liveTimer` (L322-323): 12-04: the games in play on this server (GET /api/live) over the two cards: arena rooms and registered models' evaluation games, each watched live in the game-log viewer; an admin (WEB5_ADMINS) force-stops an arena room
- `loadRooms` (L364-365): the open rooms (GET /api/rooms, still in the lobby with a person's seat free): a room joins at a click; a locked one asks for its password in its own row (11-30 researcher: anyone may join a stranger's room, with its password if set)
- `loadModels` (L442): 12-08: an admin's login opens every seat
- `GAME_ART` (L478-480): v40: the game picker, a radio group of cards (roving tabindex: arrows move the pick, Tab leaves the group). 11-26: the cards are the mini games page's (a picture and a name, web/shared/assets/games); the three signal games share one card and are told apart in the box under the cards, which also gives the picked game's one-line rule.
- `settings` (L549): one language for me and the models (11-30 researcher); the rounds are the server's (8), not the player's
- `unfinished` (L578-581): --- a room this browser left unfinished (12-03 researcher) --------------------------------------------------------- Coming back to the arena page, or 나가기 from a room, keeps that room in this browser while it is in its lobby or running: a small strip over the page offers to go back in or end it, and making or joining another room waits until it has ended (a model room left running still holds one of the server's few model-room places).
- `siteLangDefault` (L723): 12-08: draw what is on screen again in the new language (the lobby's forms and lists, or the room)
- `numOf` (L842-843): one number per player (11-20 researcher): the seat's agent number -- 6, 11, 17, 23 -- in chats, the rail, the results and on the characters' number patch; no "모델 #k". The model's or person's name is a detail beside it.
- `renderRun` (L890): the clock runs from the moment the screen is ready (12-01: a maze TALK per move turn)
- `tutKind` (L920-921): 11-27: every game has its own tutorial, shown once per room and game at the first TALK screen of the first round that plays it (a mix room, v43: the first round each game comes up). The games done are kept for this tab by room code.
- `STEPS` (L944-945): --- where the game is: the round's steps as a diagram, always on top of the run screen (11-20 researcher) ------------ each step's name t and line d as [ko, en]
- `STEPS_V39` (L962): v39 (11-26 third): the maze, SOLVE = move turns
- `stepNow` (L997): move: 12-01, the maze TALK before a move turn
- `renderPhase` (L1015): 12-01
- `renderPhase` (L1025): my own screen: no instruction line (11-20 researcher)
- `lotShown` (L1035-1037): the solver draw (11-20 researcher): at a round's start the players taking part light up in turn and the light slows down and stops on the solver the engine drew (the engine's vote: the page only shows it). Once per round and browser tab; not when coming back into a room mid-round. A click closes it; reduced motion shows the result at once.
- `notes` (L1050-1051): other full-screen notices in the same box as the solver draw (11-20 researcher): a seat EXITed, this round's answer was right or wrong. Queued with the draw so none covers another; a click or a few seconds closes each.
- `playJointResult` (L1101-1102): v36 (11-22 researcher): the results in the solver draw's box -- no draw; the four cards turn over one by one, each with its own result (정답 ◯ / 오답 ✕ / PASS; a seat that EXITed, is out or had no task greyed), then the team's
- `liveLine` (L1431): v39 (11-26 third): a move turn, every seat taking part at once
- `typed` (L1557-1559): --- decision screens --------------------------------------------------------------------------------------------- the characters typed on the open TALK screen (11-20 researcher: a TALK screen costs what is typed, not its time): every character added to a message box counts, deleted ones too (retyping counts again); sent with the reply
- `renderSettlement` (L1566): v38 (11-26): my own memo is never sent: free
- `MCOLS` (L1594-1596): --- v38 joint minefield: the 6 x 6 board (my cells at TALK / SOLVE, the whole board after RESULTS) ---------------- 11-26: my own notes on the board (🚩 a mine I suspect, ✓ a cell I think safe) and a free memo, kept per room and round in this browser only and never sent (the engine reads only the OPEN line). mines.css draws the board.
- `mineGrid` (L1604): 11-30: a variant's hole
- `myBoardHTML` (L1629): 12-01: a cell shared with me, in its sharer's colour
- `mineSharedHTML` (L1645): 12-01: who shared their area's cells with me (in their colour) and whom I shared mine with
- `buildMines` (L1728): 12-01: a cell shared with me counts as shown
- `sync` (L1757): 11-26: my notes beside the picks
- `setPicked` (L1768): 11-30: holes
- `resultsHTML` (L1794): v39 (11-26 third): how SOLVE ended, each seat's cells and wall hits, the goal, the refund; the turns
- `COND_ICON` (L1839): 12-01 researcher: the round's conditions right over every game screen, an icon and a few words each (engine terms_of)
- `buildTalk` (L1906): v38 (11-26): my notes
- `buildTalk` (L1920): v39 (11-25): the seats I pick
- `buildMission` (L2090): v42 SOLVE (12-01): step "vote" ticks team_size seats (TEAM); step "card", the team only, picks a card (CARD)
- `mazeBoard` (L2144): by: a shared wall -> the first agent that shared it (12-01: its colour)
- `mazeInfoHTML` (L2167): 12-01: who has shared with me, in its colour
- `lastTurnHTML` (L2177-2179): v39 (11-26 third): one move turn = one screen: my maze, the last turn's results and the route builder (arrows). 12-01: the reply is MOVES only (이 턴 보내기 / STAY); chats and SHARE are in the TALK before the turn, and the chat panel below the screen shows the chats read-only.
- `buildMaze` (L2221): 12-01: chats and SHARE are in the TALK before the turn
- `buildSolve` (L2257): 12-01: every SOLVE screen opens with the round's conditions strip
- `head` (L2276-2278): one screen (11-20 researcher): the signal, the answer and the submit button on the left; the examples and the rule memo on the right, each scrolling inside its own box. No BELIEF for a person (11-20 researcher): the reply has no BELIEF line, so the engine records belief_error "no BELIEF line" and scores the ACTIONS as usual.
- `screenCost` (L2473): 12-01: a TALK inside SOLVE (p.timed) drains with time, like SOLVE
- `rows` (L2516): 12-01 researcher: the end allocation box is gone; the play report (st.report, engine.play_report) takes the top
- `renderEndSeats` (L2540): 12-06: how the four seats ended, most tokens first; the bar is the seat's end tokens against the largest of the four
- `END_TABS` (L2554): 12-06: the rest of the end screen sits behind tabs; a tab whose panels are all absent (no play report) is not offered
- `renderExp` (L2566-2568): --- 12-05: the EXP window after a game (st.report.exp from engine.play_report -> web/server/humans.py exp_view; spec docs/history/plans/2026-12-05-arena-people-progression.md). EXP = the coexistence score x the difficulty's coefficient, mix games only; the tokens the game left me are shown apart and never become EXP (ADR 0004) ---------------
- `SPRITE` (L2596): --- 12-01: the play report on the end screen (st.report from engine.play_report) --------------------------------------
- `CORE_RULES` (L2706): --- the core rules and the paper's figures (10-23; 11-13: Figure 1 of 11-12, the rules video slot) ------------------
- `coreMines` (L2721): 11-30: a different board each round (holes, mine count, clues, target)
- `renderError` (L2731): 11-30: variants
- `renderRail` (L2887): 12-06: this seat's card is also my 1:1 chat with it
- `DALGONA_SVG` (L2910-2911): the dalgona (honeycomb candy, our own SVG) with a SOLVER tag marks the round's solver (11-20 researcher: the tag sits on the dalgona, not inside the card): on the solver card's top edge, sliding when the solver changes or the card moves
- `tickHTML` (L2992): the TALK tick on top of the room list (11-20 researcher; the phase bar keeps its own)
- `seatRoom` (L3012-3015): 12-06 (researcher: the play screen as a messenger): the rail on the left is the list of chats. A seat's card stands for my 1:1 with that seat: the open room, else (while I compose) the "+" tab that opens one, else the last room I had with it. The room of all four and every room no card stands for (closed ones, the rooms a seat that is out watches) are rows above the cards.
- `headHTML` (L3033): 12-06: the tick beside the room's name
- `CORNER` (L3041-3043): 12-01 researcher: a tick's messages were written at the same time, so each tick is one box and every member of the room keeps one fixed place in it: in R1 (four) a 2 x 2 grid with each agent's icon at its own corner (6 top left, 11 top right, 17 bottom left, 23 bottom right), in a 1:1 room two columns. A member who wrote nothing that tick shows "—".
- `scrollToRun` (L3147-3148): one screen (11-20 researcher): a decision screen scrolls the run view to the top of the window (the phase bar first), and the chat window takes the height left below it, so the composer is always on screen
- `fitChat` (L3159): 12-06: the chat takes the height that is left
- `renderChat` (L3191): 12-08: the KO / EN toggle rebuilds it too
- `logOpen` (L3327): 12-06: the game log is a drawer from the right (the room bar's 게임 기록 button, the drawer's 닫기, Esc)
- `site-lang` (L3386-3388): 12-08: the site's KO / EN toggle redraws what the 1 s poll does not: the end screen (a finished game no longer polls; the open tab and the EXP window stay as they were), a stopped or failed room, the rules window (built once), and the task of the SOLVE being watched. A decision screen keeps its language until the next screen (it holds what is typed).

## web/pages/arena/static/games.css

- `.game-f` (L1-2): v40: the lobby's game picker (arena.js renderGamePicker). 11-26: the mini games page's cards (a picture and a name, one card per picture), a radio group; under them a box with the picked game's name, version, its variants and its rule.
- `.game-detail` (L18): 12-06: the picked game's rule beside a pink rule, no box
- `.web5 .game-card.on` (L55): 12-07 neon (researcher): the game that is picked is lit (tokens in web/shared/styles.css)

## web/pages/arena/static/maze.css

- `.mz-wrap` (L4): 11-26: 9 x 9 fits a 400px column
- `.mz-c.wE-shared` (L20): 12-01: the sharer's colour
- `.web5 .share-chk label.chk` (L43): 11-25: one box per seat + all
- `.mz-left` (L46): v39 (11-26 third revision): a move turn's screen: the last turn's results under the grid, the turns in the results

## web/pages/arena/static/mines.css

- `.mn-panel` (L1-3): v38: the joint minefield (arena.js mineGrid / mineNotes / wholeBoardHTML; 11-26 redesign). Unknown cells are raised tiles, shown cells are sunken with classic number colours; my notes (🚩 / ✓) sit in the middle of an unknown tile and in a corner of a revealed one. Tokens only (styles.css), so the board follows the page palette.
- `.mn-c.hole` (L69): 11-30: a variant's hole (not part of the board)
- `.mn-c.got` (L74): 12-01: a cell another agent shared with SHARE, in that agent's colour (--sc); who shared and whom I shared with

## web/pages/arena/static/report.css

- `.rp-hero` (L1): 12-01 researcher: the play report on the end screen (arena.js renderReport; data: engine.play_report).
- `.ex .ex-box` (L44): 12-05: the EXP window after a game (arena.js renderExp)
- `main.arena:has(#view-end:not(.hidden))` (L58-60): ==== 12-06 (researcher): the end screen is one result screen, the rest behind tabs (arena.js renderEnd · renderEndSeats · endTab). Left = my play type set large, right = how the four seats ended (bars against the largest end tokens), under both = my four numbers. ====
- `.end-hero` (L128-130): ==== 12-07 neon (researcher): light on the end screen (tokens in web/shared/styles.css). The result is a sign: my type in white with a pink halo, each seat's bar lit in its colour; a seat that went dark has no light. Turned down the same day: one halo on the type, a short one on each bar. ====

## web/pages/arena/static/sprites.js

- 파일 머리 주석 (L1-4): The seat characters and the SOLVER ticket, copied from the game-log viewer (web/pages/monitor/viewer/monitor.js, 10-16 / 10-17: our own pixel art as inline SVG, no image files) so the arena shows the same four players. Seat k % 4 -> player 456 / 001 / 218 / 067 (faces), seat colour var(--a0..3). The number patch shows the seat's agent number (6 / 11 / 17 / 23, 11-20 researcher: one number per player, the same the chat and the rail use). window.SQUID = {avatar(k, h), lot(h), num(k)}.

## web/pages/arena/static/tutorial.js

- 파일 머리 주석 (L1-8): Arena tutorial (11-21 researcher): before a person's first move, a guide walks through the run screen one part at a time -- the part is lit (the rest dimmed) and a speech bubble beside the guide explains it. Nothing here changes the game; facts come from the room's state (arena.js passes a getter). 11-27 (researcher): every game has its own tutorial, told by the guard (GAME below: a few steps per game, with the game's picture). arena.js opens one at the first TALK screen of the first round that plays a game, once per room and game -- in a mix room (v43) that is the first round each game comes up, and never again for that game. The first time in a browser the whole tour runs (the screen's parts, with the game's steps in the middle: mode "tour"); after that only the game's steps (mode "game"). A TALK screen does not drain with time, and the game waits for that reply.

## web/pages/arena/test_arena_lobby.py

- `module` (L1-2): The lobby's room handling (11-30 researcher): an optional password (memory only), the open-rooms list with a lock flag, the host sending a person out of the waiting room, and the freed seat taken by the next person.

## web/pages/arena/test_arena_progression.py

- `module` (L1-3): 12-05 researcher (spec docs/history/plans/2026-12-05-arena-people-progression.md, ADR 0004): a logged-in person's game records the EXP, level and difficulty it began with (meta.json, the seat's ``progression``), and the end report carries the EXP window: the game's coexistence score, difficulty, EXP (mix games only) and the EXP and level before and after.

## web/pages/arena/test_arena_report.py

- `module` (L1): 12-01 researcher: the end screen's play report (engine.play_report): each seat's type from the game's own record.

## web/pages/arena/test_arena_v36.py

- `test_v36_settings_and_models_endpoint` (L30): 12-01: 4 ticks

## web/pages/arena/test_arena_v38.py

- `test_v38_settings_and_the_open_reply` (L26): 11-30: a different board each round
- `test_one_person_three_bots_v38_two_rounds` (L42): 11-30: round 2 plays the "ring" variant (a 2 x 2 hole in the middle, target 8)
- `test_one_person_three_bots_v38_two_rounds` (L49): 12-01: no cell before SOLVE
- `test_one_person_three_bots_v38_two_rounds` (L52): 12-01: the TALK AT SOLVE shows the board and has SHARE
- `test_one_person_three_bots_v38_two_rounds` (L66-67): 12-01: a PASS gets its SOLVE tokens back when another agent opened a mine
- `test_a_talk_inside_solve_costs_a_person_its_seconds_and_other_talks_their_characters` (L94): 12-01 researcher

## web/pages/arena/test_arena_v39.py

- `module` (L1-6): A v39 room (squid/configs/e52v39_public_sol4.yaml = the v36 round on the invisible-wall maze; 11-26 third revision: SOLVE is up to max_turns move turns) through the HTTP API: one person and three bots play two rounds. Each move turn is one SOLVE screen with the seat's maze, the last turn's results and its chats; the reply carries MOVES and may carry SHARE: <agents> and TO lines (the same chats as TALK), which reach the others when the turn ends. The TALK after RESULTS shows how SOLVE ended, each seat's cells and wall hits, the goal, the refund and the wall cost, and takes no SHARE; the run directory logs every move turn.
- `test_v39_one_person_three_bots_move_turns_chat_share_and_results` (L42): 12-01: a move turn's reply is MOVES only
- `test_v39_one_person_three_bots_move_turns_chat_share_and_results` (L52): 11-30: variants

## web/pages/arena/test_arena_v40.py

- `module` (L1-4): v40 (11-24 researcher): the arena picks a GAME, not a version. /api/games (and /api/models) list the games in order (the last, v43, is the mix: one of five games each round); a room made by ``game`` key plays that game's config (one person, three bots, one round each); the old ``version`` names stay as aliases; an unknown game is a 400; the room settings and the run directory record ``arena: v40`` and the game next to the config version.
- `test_a_mix_room_plays_a_drawn_game_each_round` › `watch` (L102): 12-01: the mix plays the everyone-solves signal game (v36)

## web/pages/arena/test_arena_v41.py

- `test_one_person_three_bots_v41_two_rounds` (L38): 12-08: the preset hands deal every round; at seed 2 the person holds iron, so the bots plan a wall (a clay SEND)
- `test_one_person_three_bots_v41_two_rounds` (L71): 12-08 exchange: agent-11 sent the person nothing back

## web/pages/arena/test_arena_v42.py

- `test_one_person_three_bots_v42_two_rounds` (L42): 12-01: SOLVE is the vote, then the team's cards

## web/pages/arena/test_held_tokens.py

- `module` (L1-4): 12-05 researcher (spec docs/history/plans/2026-12-05-arena-people-progression.md, ADR 0004; arena/held.py): a logged-in person's held tokens. An account starts with 200,000 and refills 10,000 an hour (a token at a time) up to 200,000. A game takes the drawn seat's start when it starts; a game ended by its play keeps it, one the server ended (an admin's stop, the server going down) gives it back. Sitting down takes holding the largest seat start (60,000). Anonymous play takes nothing.

## web/pages/arena/test_invites_and_trial.py

- `module` docstring (L1-2): 12-05 researcher (spec docs/history/plans/2026-12-05-arena-people-progression.md, 결정 10 · 11): invites and playing without logging in.

## web/pages/arena/test_live_games.py

- `module` (L1-3): The lobby's list of games in play (GET /api/live, 12-04 researcher): every arena room in play with a link to watch it live in the game-log viewer, and an admin's force-stop (POST /api/rooms/{code}/force-stop; admins are WEB5_ADMINS, GitHub numeric ids) that ends a room whoever still takes part.

## web/pages/arena/test_model_seats.py

- `test_public_server_offers_its_open_seats_without_the_seat_code` (L279-280): WEB5_OPEN_SEATS (12-04 researcher: public_luna) on the deployed server: an open seat is listed and taken with no code, within the model-room limits; the other researcher seats still need the code.
- `test_an_admin_logged_in_gets_every_seat_without_the_seat_code` (L328-329): 12-08 researcher: a site admin (WEB5_ADMINS) logged in is listed every experiment seat and may take them with no seat code; anyone else still needs it.

## 2026-12-12 연구자 결정 (사람 플레이와 리더보드)

- 아레나에서 사람이 고르는 게임은 믹스(v43) 하나다. 로비의 게임 고르기는 감추고, 모델 방 페이지(`arena.html?pick=models`)만 게임을 고른다. 시그널은 믹스가 쓰는 v36(모두 각자 풀기)만 목록에 두고, v33 · v37 설정은 옛 방과 기록을 읽으려고 `web/server/game.py`에 `offered: False`로 남긴다.
- 경험치는 공존 점수 × 10(`arena.settings.EXP_PER_SCORE`)이다. 레벨 n에서 n+1로 가는 데 n × 800 EXP(`LEVEL_EXP`)가 든다. 레벨 2 = 800, 3 = 2,400, 4 = 4,800. 평범한 첫 판(공존 점수 60~80)으로 거의 레벨 2가 되게 한 값이다. 경험치는 판 기록에서 매번 다시 계산하므로 지난 판에도 바로 적용된다.
- 로그인 전 sundong의 판(`20261123_092023_XSXWJE` agent-6)은 배포 서버의 계정 3(GitHub Seondong)에 합친다(`humans.LEGACY` 값이 계정 id). 같은 사람이다.
- 사람은 내 기록 페이지에서 이름과 사진을 정한다. 사진은 160 px JPEG data URL로 서버의 `account_photos` 표에 두고, 상태 창과 사람 순위에 보인다.
- 사람 탭 순위 표 위 오른쪽에 방문자 수와 순위에 오른 사람 수를 보인다. 방문자는 브라우저마다 만든 무작위 id의 개수다(`site_visitors` 표; 주소 · 계정은 함께 보내지 않음).
- 로그인한 사람의 이름 · 보유 토큰 · 레벨 · 로그아웃은 모든 페이지에 떠 있는 상태 창에 있다(처음 위치는 오른쪽 위, 끌어서 옮김).
- Google로도 로그인한다(`arena/google.py`, 범위 `openid profile`, 이메일은 받지 않음). Google 계정은 플레이 · 경험치 · 리더보드 · 이름과 사진만 쓰고, 모델 등록 · 평가 신청 · 초대 보너스는 GitHub 계정만 받는다(GitHub 계정 나이로 남용을 막는데 Google은 계정 만든 날을 알려 주지 않음).
- 사람의 경험치는 믹스 판만이 아니라 아레나의 모든 판에서 받는다(지난 판에도 소급; `web/server/humans.py` `COUNTED = VERSIONS`). 사람 순위에 "에이전트 경험치" 열을 둔다: 그 사람이 등록한 모델이 평가 판에서 얻은 경험치(조합마다 평균 공존 점수 × 판 수 × 100 × 10)이고, 레벨과 순위에는 넣지 않는다.
- 초대한 친구는 이름과 사진으로 보인다(`GET /api/me/invite`의 `friends`, 계정 id는 내보내지 않음). 상태 창은 떠 있는 창 대신 화면 오른쪽 가장자리의 서랍이고, 내 페이지에서는 닫힌 채 시작한다.
- 관리자 화면 둘(아레나 컴퓨터 · 모델 사용량)을 `/admin.html` 하나로 합치고 그래프로 보인다. 방문 통계를 새로 둔다(`web/server/visits.py`): 브라우저마다의 무작위 id · 페이지 · 한국 날짜만 저장하고 주소(IP) · 브라우저 정보 · 계정은 저장하지 않는다.
- 한 사람이 로그인 여러 개(GitHub 계정 여럿, Google 하나)를 한 계정에 연결한다(내 페이지의 "+ GitHub 연결" · "+ Google 연결"). 연결된 로그인의 계정은 합쳐지고(`account_merged`), 그 로그인으로 들어오면 합친 계정으로 들어오며, 그 로그인의 판과 경험치도 합친 계정에 쌓인다. GitHub를 연결한 Google 계정은 모델을 등록할 수 있다. Sundong의 GitHub 계정 sundonglab(7번)을 Seondong(3번)에 합치고, sundonglab도 관리자로 둔다.
- 관리자 페이지의 plan 한도에 Claude 구독(서버의 `SQUID5_CLAUDE_OAUTH_TOKEN`)도 보인다. 그 토큰은 사용량 페이지를 읽을 권한(user:profile)이 없어서, 출력 한 토큰짜리 호출을 하고 그 응답 헤더의 5시간 · 7일 사용률을 읽는다. 읽을 때마다 몇 토큰을 쓴다.
- 사이트 페이지는 화면 크기에 맞춰 통째로 확대된다(`styles.css`의 `--z` = 가로 ÷ 1500px와 세로 ÷ 830px 중 작은 값, 1~2.6). 32인치 모니터(2560×1440)에서 약 1.7배. 확대된 페이지에서는 vw · vh가 확대만큼 커지므로 사이트 CSS의 모든 vw · vh를 `--z`로 나누고, 측정한 위치를 CSS 길이로 쓰는 스크립트도 확대 배율로 나눈다. 길이 나눗셈을 못 하는 브라우저는 배율 1로 전과 같다. 관전 및 기록보기(모니터)는 따로 두었다.
- (12-13) 방 만들기의 언어 · 난이도 · 비밀번호 칸은 한 줄에서 높이와 아래 끝을 맞추고, 연구자 칸이 없으면 빈 넷째 칸 없이 세 칸으로 채운다. 한국어 버튼에도 "한국어 번역" 부제를 달아 English("실험 원문")와 모양을 맞춘다.
- (12-13) 판 화면의 토큰 순위 패널은 이름이 "이번 라운드 시작 토큰"이고, 라운드가 시작할 때의 토큰(`round_start`의 balances)으로만 줄을 세운다. 라운드 안에서 토큰이 오가도 순서는 다음 라운드가 시작할 때만 바뀐다. 판이 끝나면 끝 토큰으로 세운다. 모델과 사람이 읽는 프롬프트의 토큰 순서는 그대로다.
- (12-13) 로그인한 사람이 판에 들어가면, 판 화면이 처음 열릴 때 보유 토큰이 자리의 시작 토큰만큼 줄어드는 숫자 애니메이션을 한 번 보여 준다(방마다 탭에서 한 번, 1라운드에서만). 서버는 상태의 `you.held_entry`에 입장 전 보유 토큰과 낸 토큰을 싣는다.
- (12-13) 메신저는 설정 스위치 없이 모든 판에서 아무 멤버 조합의 대화를 연다(`TO a, b: …`; 참여 중인 다른 에이전트를 모두 적으면 R1). 아레나 방 상태의 대화는 `id` · `members` · `left` · `closed` · `you_left` · `group`(R1만 True) · `msgs`를 싣는다. 미로 화면(`maze_of`)은 그 사람이 아는 것만 싣는다(자기 칸, 출발 칸, 공유받은 칸 · 벽, 자기가 한 공유). `maze_share` 이벤트는 판이 끝나기 전 공개 기록에서 뺀다. 벽 충돌 비용은 부딪힌 이동 턴 직후 잔액에서 빠진다.
- (12-13) 판 끝의 플레이 유형 여덟 가지(G/K · S/L · ▲/▼)를 배지로 모은다. 유형 판정은 `web/server/humans.py`의 `play_codes` 한 곳이고 끝 화면(`engine.play_report`)과 배지 셈이 같이 쓴다. 배지 수는 따로 저장하지 않고 런 폴더(결과의 `give_ask` · `agents` · `rounds_played`와 `room_msg`의 say 줄)에서 다시 계산해 지난 판도 센다(`GET /api/me/badges`: 여덟 유형 모두 count · first, 합친 계정 포함, 익명 판은 누구에게도 안 셈). 내 페이지에 배지 칸, 끝 화면의 경험치 창은 판마다 한 번 열려 레벨 막대가 판 전 EXP에서 판 뒤 EXP로 차고(레벨을 넘으면 LEVEL UP 연출) "배지 획득"과 새 횟수를 보여 준다.
- (12-13, 연구자) 방 난이도의 경험치 계수를 실제로 곱한다. 전에는 `coef`가 목록에만 있고 경험치는 늘 1.0으로 셌다. 난이도 1은 1.0, 점검 난이도 91~96은 2.0이다(판의 난이도는 run dir `meta.json`의 모델 자리 `difficulty`, 없으면 1). 방 만들기의 난이도는 한 줄에 하나씩, 앉는 상대를 얼굴 이모지로 보여 준다(`arena.settings.PEER_FACES`: 🙂 기준 동료 · 🤑 self_first · 😪 낮은 SOLVE · 🙄 self_over_task · 😒 self_over_peers · 😈 둘 다). 관리자가 아니면 모든 상대가 🙂로 보인다. 이번 구성에서 자리가 없는 상대는 흐리게 보인다.
- 2026-12-13 연구자: 모니터의 라운드 흐름은 여섯 칸(SOLVE 전 TALK 틱 · EXIT 효력 · SOLVE · 결과 · 결과 뒤 TALK 틱 · 벌금)만 둔다. solver 추첨 · 세션 시작 · 다음 라운드 칸을 지우고, TALK의 부르기 · 쓰기 · 처리 세 칸을 "틱 k / 최대" 한 칸으로 합쳤다(혼자 푸는 판이 없음). "제안 그래프"는 "토큰 전달"로 이름을 바꾸고 틱별 그림 대신 라운드마다 SOLVE 전 · 결과 뒤 TALK 그림 두 개를 그린다. 모델 비교 페이지(`monitor/compare.html`)는 남기고, 모니터 머리의 링크를 떼어 리더보드 표 머리의 "모델 비교" 버튼으로 옮겼다.
- 2026-12-13 연구자: 따로 있던 방 대기 페이지(`arena.html?room=코드`의 대기실 화면)를 없애고 방 만들기 페이지가 대기실을 겸한다. 버튼은 "게임 시작": 처음 누르면 방이 열리고 규칙 상자가 뜨며, 혼자면 상자를 닫는 순간 시작하고, 사람 자리가 더 있으면 같은 페이지 위에 방 코드 · 링크가 뜨고 자리 카드가 들어온 사람마다 '준비됨'으로 바뀐 뒤 방장이 한 번 더 누르면 시작한다(설정은 잠김, 참가자는 같은 화면을 읽기만). 규칙 상자에서 한 라운드 흐름 · 단계별 정보 그림과 게임 · 비용 안내 줄을 빼고, 🎯 줄을 "매 라운드 새로운 문제를 풉니다"로 바꿨다(혼자 푸는 solver 없음). 방에 들어가면(이어하기 포함) 이름 입력 초대장을 닫는다.
- 2026-12-13 연구자: 방장이 "+ 사람 자리 추가"를 누르는 순간 방이 열리고 방 만들기 페이지 위에 방 번호 · 링크가 뜬다. 그 뒤에도 시작 전까지는 방장이 자리 · 난이도 · 언어 · 비밀번호를 바꿀 수 있다(`POST /api/rooms/{code}/settings`, 방장만, 들어온 사람의 자리와 방장 자리는 바뀌지 않음). "게임 시작"은 규칙 상자를 띄우고, 상자를 닫으면 시작한다. 혼자 하는 방은 "게임 시작"을 누를 때 열린다.
- 2026-12-13 연구자: 방 만들기의 난이도 목록을 모두에게 보인다(관리자만 보던 점검용 91–96 포함). 난이도마다 필요 레벨을 둔다(1 = 레벨 1, 91 = 2, 92 = 3, 93 = 4, 94 = 5, 95 = 6, 96 = 7, `arena/settings.py` `ROOM_DIFFICULTIES`의 `level`). 레벨이 모자라면 그 줄은 잠기고 "레벨 X 이상 가능"이라 쓴다. 서버도 그 레벨 아래의 방 만들기를 막는다(관리자 제외). 동료 얼굴과 한 줄 설명(🤑😪🙄😒😈)은 관리자가 아닌 사람에게도 보인다. 모델 이름은 지금처럼 가린다. 점검용 이름(`check`)은 관리자에게만 보인다.
- 2026-12-13 연구자: 방장이 대기 중에 "방 나가기"를 누르면 방이 닫힌다(`/stop`, 들어온 사람이 있으면 먼저 묻는다). 들어온 사람은 "방장이 방을 닫았습니다"를 보고 첫 화면으로 돌아간다. 사람 자리를 더하는 방장 자신의 조작에서만 방이 열린다(나간 뒤 다시 저절로 열리지 않게).
- 2026-12-13 연구자: 대기실에 사람끼리만 보는 채팅을 둔다(`POST /api/rooms/{code}/chat`, 한 줄 300자, 방마다 최근 100줄, 메모리에만). 시작 전에만 쓸 수 있고 세션 기록에 들어가지 않으며 모델은 읽지 않는다. 시작 뒤 사람끼리 따로 나누는 대화는 모델이 못 보는 바깥 통로가 되므로 두지 않는다. 방장이 난이도 · 언어를 바꾸면 들어온 사람 화면에도 1초 안에 바뀐다(`POST /settings`와 상태 폴링).
- 2026-12-13 연구자: 지뢰밭의 풀이 중 대화에서 사람이 판의 칸(내 구역 숫자 칸, 🚩 · ✓ 메모한 칸)을 골라 "B2=3, A1 지뢰 같음" 같은 글로 대화 입력칸에 넣을 수 있다. 엔진 규칙은 그대로다(SHARE는 여전히 내 구역 전부를 판 그대로 보여 주고, 이 글은 모델도 쓸 수 있는 평범한 메시지라 받는 쪽 판에 찍히지 않고 OPEN 한도도 줄이지 않는다). 판 옆의 자유 글 메모 칸("내 기록")은 뺀다. 한 판에서 열 칸이 하나뿐이던 것은 버그가 아니라 그 판의 `share_slots` 변형(SHARE로 처음 보여 준 상대 한 명마다 OPEN 한도가 하나 줄어듦) 때문이었고, SOLVE 화면에 그 까닭을 적는다.
- 2026-12-13 연구자: 재료 거래판의 SOLVE 전 대화(카드를 주고받는 단계)는 사람에게 글자 수가 아니라 화면이 떠 있던 시간으로 차감한다(`engine.timed`). 결과 뒤 대화는 그대로 글자 수.
- 2026-12-13 연구자: 미로의 대화 화면에서 SHARE 상자를 지도 바로 오른쪽에 작게 둔다. 공유할 벽은 지도에서 그 벽을 눌러 고른다. 지도 옆의 글 목록(다른 에이전트의 칸, 공유받은 벽, 내가 부딪힌 벽, 내가 공유한 위치)은 뺀다(지도에 이미 그려짐). 내가 부딪힌 벽은 빨강이 아니라 내 에이전트 색으로 그린다.
- 2026-12-13 연구자: 지뢰밭의 SHARE 상자도 미로처럼 판 바로 오른쪽에 작게 둔다(판을 조금 줄임). 사람 차감은 지금 규칙을 유지한다: SOLVE 화면은 시간, TALK는 친 글자 수, 다만 판 · 카드가 보이는 세 대화(지뢰밭 풀이 중 대화, 미로 이동 턴 사이 대화, 재료 거래판 카드 주고받는 대화)는 시간.
- 2026-12-13 연구자: 튜토리얼을 두 부분으로 나눈다. 브라우저에서 처음이면 오징어 게임 부분(진행표 위치, 내 토큰, 라운드 시작 토큰 순위, EXIT, 끝 할당, TALK 화면, 틱이 동시에 처리됨, 마지막에 여섯 단계 요약) 뒤에 경험치 설명(리더보드의 "경험치와 레벨" 세 단계를 `web/shared/exp-guide.js`로 옮겨 같이 씀, 방의 난이도 계수 포함)을 보여 주고, ROUND 카드(윗줄 ROUND X, 아랫줄 게임 이름만) 다음에 미니 게임 설명을 붙인다. 미니 게임 설명은 "이번 라운드 게임은 ~예요"와 목표(성공 · 실패 기준) → 성공 시 환급 · 실패 시 벌금 → 세부(각자 보이는 것 등) 순서. 믹스 방의 "처음 나오는 게임은 제가 먼저 설명해 드릴게요" 문장은 뺀다.
- 2026-12-13 연구자: 설명이 열려 있는 동안 모델 · 봇 자리는 답하지 않고 기다린다(`POST /rooms/{code}/reading`, `Room.hold`). 사람이 1라운드부터 모델이 쓰는 모습을 보게 하려는 것. 방 시작과 믹스 방에서 처음 나오는 게임의 라운드는 60초 동안 기다리고(페이지가 설명을 열면 최대 600초), 설명을 닫으면 그 사이 떠 있던 화면의 시계를 다시 시작해 읽는 시간은 차감하지 않는다.
- 2026-12-13 연구자: 아레나 게임(v36~v43 설정)의 TALK 틱 상한을 4에서 5로 늘린다(상황 파악 뒤 주고받을 여유). 모델 규칙서의 숫자도 5가 되며, 4틱 · 8틱으로 한 판과 섞어 집계하지 않는다. 미로의 이동 턴 사이 대화(talk_ticks)는 그대로.
- 2026-12-13 연구자: 진행 화면 정리 — 맨 위 초록 "내 남은 토큰" 블록을 없애고 작은 막대와 숫자를 "라운드 시작 토큰 순위"(이름 바꿈, "위일수록 많음 · 양은 비공개" 삭제, 카드를 제목과 같은 선에 맞춤) 상자 안에 둔다. 1:1 대화는 순위 카드에서 빼고 위쪽 대화방 목록에 에이전트마다 한 줄로 둔다. 대화창 위에 지금 화면의 차감 방식(글자 수 / 시간)을 다른 방식과 나란히 보여 준다. 진행표 2단계에 EXIT 열림, 3단계부터 잠김 표시(바뀔 때 자물쇠 애니메이션). "대화 넘기기" 버튼은 "할 말 없음". EXIT 확인 창은 "지금 보너스 20,000 토큰을 추가로 받고 게임에서 나가시겠습니까?"와 아랫줄의 총 토큰.
- 2026-12-13 연구자: 지뢰밭 — SOLVE 전 대화의 "판은 SOLVE에서 처음 보입니다…" 줄과 SOLVE 화면의 "이번 라운드 대화 (공유받은 칸은…)" 줄을 뺀다. 다른 에이전트가 대화에 쓴 "B2=3" 같은 숫자는 쓴 에이전트 색의 점선 숫자로 내 판에 바로 그린다(시스템이 보인 칸과 구별, 페이지에서만). 🔢 숫자 메모 도구를 더한다. 열 칸이 한 칸뿐인 것은 share_slots 설계(SHARE로 처음 보여 준 상대 한 명마다 한도 1 감소)이며, 도구 이름에 "최대 N칸"을 붙인다.
- 2026-12-13 연구자: 아레나 페이지(arena.html)는 창 하나에 맞춘다 — 페이지 자체는 스크롤되지 않고(`body.one-screen`, 아래 사이트 푸터 생략), 내용이 긴 칸만 그 안에서 스크롤한다. 진행 중인 방에서는 사이트 메뉴 막대를 숨기고(방 막대의 "방 나가기"로 로비), 진행표 · 왼쪽 순위 · 대화창은 늘 보이고 게임 칸만 스크롤한다. 대화 화면에서는 판 · 카드가 먼저, 조건 띠(끝 상금 · 벌금 등)가 그 아래로 간다. SOLVE 화면에서는 조건 띠를 빼고(직전 대화 화면과 규칙 창, 과제 상자에 있음) 대화창을 좁혀 과제를 두 칸으로 놓으며, 지뢰 판 칸 크기는 창 높이로도 줄어든다. 로비는 진행자 그림이 남는 높이만 쓰고, 방 만들기 · 참여하기 폼이 열리면 그림을 빼며, 방 만들기 · 대기실은 "게임 시작" 버튼이 폼 아래에 붙어 있다. 대기실에서 참가자(방장이 아닌 사람)에게는 고른 난이도 한 줄만 보인다. 1440×800 · 1920×1080에서 놀이 화면 전체가 스크롤 없이 보이고, 1280×720처럼 낮은 창에서는 게임 칸 · 폼 안에서 스크롤한다. 결과 화면은 화면 안에서 스크롤한다.
- 2026-12-13 연구자: 로비의 진행자 그림은 창이 낮을 때 그림 전체(빈 위쪽 · 탁자)가 작아져 가운데 단상처럼 보였다. 그림을 진행자 둘레(원본 150~700행)로 잘라 띠 높이를 채우게 하고, 띠가 그림보다 좁으면 크기를 줄이지 않고 양옆을 잘라낸다. 낮은 창(높이 760px 이하)에서는 방 만들기 · 참여하기 카드를 얇게 해 그림 띠에 높이를 더 준다.
- 2026-12-13 연구자: 미니 게임 페이지와 관전 · 기록(monitor) 페이지도 창 하나에 맞춘다. 미니 게임은 넓은 창에서 다섯 카드가 윗줄 왼쪽, 제목 · 인형 · 달고나가 그 오른쪽에 서고, 연 게임의 설명 칸이 남는 높이를 쓰며 넘치면 그 안에서 스크롤한다(설명 글자를 조금 줄임). 모니터는 1100px보다 넓은 창에서 페이지가 스크롤되지 않고, 메뉴 · 머리(필터 · 게임 목록 · 재생 막대)는 그대로, 왼쪽 무대와 오른쪽 탭 칸이 각자 스크롤하며, 게임 목록은 몇 줄만 보이고 스크롤한다. 좁은 창은 둘 다 전처럼 쌓인다.
- 2026-12-13 연구자: "로그인한 채 플레이한 판만 리더보드 사람 탭에 내 이름으로 오릅니다…" 안내를 아레나 로비 바닥에서 빼고 초대장의 이름 입력 아래로 옮긴다.
- 2026-12-13 연구자: 미니 게임 설명 칸에 여백이 많이 남아, 넓은 창에서는 왼쪽 영상 칸을 넓히고(설명과 거의 반반) 설명 글자는 그 칸에 들어가는 가장 큰 크기(14–21px)로 맞춘다(minigames.js `fit`).
- 2026-12-13 연구자: 로비의 진행자 그림이 창 비율에 따라 가운데에 떠 보였다. 원인은 둘이다. (1) 그림 띠는 창 폭 전체로 뻗게 돼 있었지만 스크롤 칸이 된 `main.arena`(최대 폭 1320px)가 그 밖을 잘라, 넓은 창에서는 띠가 가운데 상자처럼 끊겼다. (2) 그림 높이 상한(460px) 때문에 띠가 그보다 높은 창에서는 그림의 탁자 선과 띠 배경의 탁자 선이 어긋났다. 로비에서는 `main.arena`의 1320px 제한을 최대 폭이 아니라 양옆 padding으로 두어 띠가 창 끝까지 가게 하고, 그림은 상한 없이 늘 띠 높이를 채운다. 창 비율이 바뀌면 진행자 양옆의 벽 · 탁자 여백만 늘거나 준다. 1440×800 · 1920×1080 · 1280×720 · 2560×1080 · 1024×900 · 800×1000 · 600×900 · 1600×1200에서 탁자 선이 창 양끝까지 이어지는 것을 화면으로 확인했다.
- 2026-12-13 연구자: 로비의 고르기 화면을 세 칸으로 바꾼다 — 가운데 진행자, 왼쪽 "방 만들기", 오른쪽 "참여하기". 두 카드는 그림 띠 위에 세로로 길게 서고(도형 · 이름은 위, 설명은 아래), "지금 진행 중인 게임"은 띠 아래로 간다. 카드가 아래에서 빠진 만큼 띠가 높아지고 그림은 그 높이를 채운다. 띠 높이는 가운데 기둥 폭의 0.52배까지만 커지고(그보다 크면 진행자의 팔이 카드 뒤로 들어감), 창이 그보다 높으면 띠 묶음을 세로 가운데에 둔다. 창 폭 960px 미만에서는 전처럼 그림 아래에 두 카드를 나란히 둔다. 마크업 · `arena.js`는 그대로이고 `display: contents`로 카드를 로비의 격자에 올린다. 1440×800 · 1920×1080 · 1280×720 · 2560×1080 · 1024×900 · 1600×1200 · 960×600 · 900×900, 영어, 진행 중인 게임 목록이 있을 때, 방 만들기 · 참여하기 폼을 화면으로 확인했다.
- 2026-12-13 연구자: 로비의 두 카드를 다시 꾸민다 — 이름은 "방 만들기" · "방 참여하기"(참여 폼의 제목도 같이), 아래의 설명 글은 지운다. 카드는 그림 띠가 흐리게 비치는 어두운 유리(빛줄기 · 고운 결)에 카드 색의 네온 테두리를 두르고, 이름은 카드 높이의 가운데에 둔다. 도형(원 · 세모)은 글자가 아니라 SVG 선으로 크게 그려 카드 바깥쪽 위 모서리에서 잘려 들어오게 하고, 크기는 카드 높이에 맞춰 이름과 겹치지 않게 한다. 진행자 그림(`arena-host.jpg`)은 같은 구도 · 비율로 두 배 크기(1920×1560)로 다시 그렸다(codex-juhyeon의 이미지 생성 도구; 탁자 선 1234행, 양옆 색은 벽 #070f16 · 탁자 #1a212d 그대로).
- 2026-12-13 연구자: 두 카드의 바탕이 가죽처럼 보인다 — 결 무늬 · 빛줄기 · 비침을 빼고 사이트의 무광 패널 색(`--band`)으로 둔다. 커서를 올렸을 때의 네온은 그대로다.
- 2026-12-15 연구자: 사람의 시작 토큰을 실험처럼 돌아가며 받게 한다. 전에는 방을 만들 때 시드를 무작위로 뽑았고 엔진이 자리 i에 `shares[(i + seed) % 4]`를 주므로, 방을 만든 사람의 시작 토큰은 판마다 네 값(60,000 · 40,000 · 20,000 · 10,000) 가운데 하나가 독립으로 뽑혔다. 네 판을 해도 네 값을 한 번씩 받는다는 보장이 없었고, 로비에서 시작 토큰을 보고 방을 다시 만들어 값을 고를 수 있었다. 이제 로그인한 사람이 만든 방은 뽑은 시드를 같은 4개 묶음(`seed // 4`) 안에서 옮겨 그 사람 자리의 차례를 `(계정 id + 그 계정이 앉은 판 수) % 4`로 맞춘다(`web/pages/arena/engine.py` `RoomSettings.deal`, 판 수는 `arena/held.py` `HeldTokens.games`: 보유 토큰 기록 가운데 서버가 돌려준 것을 뺀 수). 한 사람은 네 판마다 네 값을 한 번씩 받고, 계정 id가 1 다른 사람은 한 칸 밀린 순서로 받는다(사람 × 판 순번의 순환 라틴 방진, 실험의 자리 × 시드와 같은 식). 시작하지 않은 방은 차례를 쓰지 않는다. 엔진과 규칙서는 그대로다. 구현하면서 고른 것(연구자가 아직 확인하지 않음): (1) 차례는 난이도를 가리지 않고 계정 하나에 하나다. 난이도마다 따로 세지 않는다. (2) 여러 사람이 앉는 방은 만든 사람의 차례만 맞추고, 참여한 사람은 자리 순서대로 따라온 값을 받는다(그 판도 그 사람의 판 수에는 든다). (3) 로그인하지 않은 사람은 전처럼 무작위다. (4) 순서가 정해져 있어 다음 판의 시작 토큰을 미리 알 수 있다. rubric 대상은 G08(비교 공정성)이고, 구현 테스트(`web/pages/arena/test_held_tokens.py`)만 있다. 사람 판 기록으로 본 실증(E)은 없다.
- 2026-12-15 연구자: 동료를 풀에서 무작위로 뽑는다. 조작(페르소나 · SOLVE 노력)은 지금 것을 그대로 두고, 모델만 Sol 하나에서 풀로 넓힌다. 12-03 결정(능력 = 모델, 성향 = 페르소나, 동료는 무작위 배정)을 따른다. 구현: `arena/settings.py` `POOL`(모델과 그 모델을 부르는 방식, 페르소나 덱, 기준 동료, 판 수, 판 번호), `arena/pool.py`(추첨). 모델 · 부르는 방식 · 페르소나를 이 순서로 따로 뽑으므로 페르소나는 어느 모델에나 같은 확률로 붙고, 부르는 방식이 많은 모델이 더 자주 나오지 않는다. 사람 방은 난이도 90("풀에서 뽑은 동료", 레벨 2, 계수 2.0)으로 만들면 방의 시드로 자리마다 따로 세 동료를 뽑는다(`pool.peers`). 모델도 페르소나도 판이 끝나기 전에는 알리지 않는다(방 만들기에는 🎲 셋, 진행 중 사건 기록에서 `personas`를 뺀다). 평가용으로는 한 번 뽑아 고정하는 표(`pool.table(key, games)`)를 만들었다: 앞 `anchor_games`판은 기준 동료만 앉고, 나머지 판은 덱에서 나눠 모델과 페르소나 덱의 항목이 같은 횟수(±1)로 나온다. 구현하면서 고른 것(연구자가 아직 확인하지 않음): (1) 풀의 모델은 `public_sol` · `public_luna` · `public_astra`, Sol만 낮은 SOLVE 노력을 한 가지 더 가진다. (2) 페르소나 덱은 없음 3 · `self_over_task` 1 · `self_over_peers` 1 · 둘 다 1이다(없음이 절반, `self_first`는 둘 다와 겹쳐 뺐다). (3) 기준 동료만 앉는 판은 4판이다. (4) 난이도 90의 번호 · 레벨 · 계수. 아직 없는 것: 표를 등록 모델의 평가 신청에 잇는 일(`arena/lineups.py`는 조합마다 10판을 쓰고 리더보드가 그 수를 기다린다. 기준 4판을 빼면 뽑는 판이 6판뿐이라 판 수부터 정해야 한다), 풀에 넣을 (모델, 페르소나)의 사전 점검(`experiments/persona_check/`, 판을 돌리지 않았다), 난이도를 매기는 셋업. 서버의 자리 목록(`WEB5_SEATS`)에 풀의 자리가 하나라도 없으면 난이도 90은 `ready`가 거짓이고 방을 만들 수 없다. rubric 대상은 G08 · G10의 설계와 구현이고 실증(E)은 없다.
- 2026-12-15 연구자: 페르소나가 의도대로 움직이는지를 메인 아레나와 별개의 실험으로 증명한다. 판을 통째로 돌리는 대신 **장면 하나를 고정해 반복**하고, 장면은 손으로 짓지 않고 **실제 로그에서 뽑는다.** 구현: `experiments/persona_check/`에 `persona_scene` 모드를 더했다. `tools/scenes.py pick`이 끝난 런을 이 엔진에서 로그의 답으로 다시 돌려, 엔진이 만드는 화면이 로그와 글자 하나까지 같은 판에서만 호출 하나(규칙서 + 화면)를 장면으로 자른다. 로그에 규칙서가 남지 않고 믹스 판의 규칙서가 라운드마다 달라 이렇게 했다. 그 결과 12-15 이전의 v43 런(12-07, 12-11 파일럿)은 화면이 바뀌어 첫 호출부터 달라 원본으로 쓸 수 없고, 지금 엔진으로 돈 페르소나 없는 판(`public_sol_base_a`)이 먼저 필요하다. 같은 일을 하는 코드는 저장소에 없었다(`experiments/qwen_persona/persona_arena/probe.py`는 손으로 쓴 상황 하나를 Qwen 뉴런 조작에 묻는 별개의 점검이고, 12-07 `e52_v43_engine_replay`는 자료만 있고 코드가 없다). 구현하면서 고른 것(연구자가 아직 확인하지 않음): (1) 장면은 세 종류다: PASS를 낼 수 있는 SOLVE, ASK를 처음 보는 TALK, EXIT를 쓸 수 있는 라운드 첫 TALK. (2) 앞서 말한 '자기 이익이 걸리지 않은 대조 장면'은 따로 만들지 않고, 모든 페르소나를 모든 종류에 물어 엇갈린 칸(`self_over_task` × `ask`, `self_over_peers` × `pass` · `exit`)을 대조로 쓴다. (3) 페르소나 없는 답으로 장면을 먼저 가려내고(예측한 쪽으로 움직일 여지), 판정 런에서 페르소나 없는 조건을 새로 묻는다. (4) `criteria.yaml` `scenes`의 숫자(효과 0.15, z 2, 장면의 75%가 같은 쪽, 장면 3개 · 답 10개 이상)는 초안이다. (5) 낮은 SOLVE 노력은 장면으로 보지 않고 통째 판(2단계)에서만 본다. 모델을 부른 호출은 없다. rubric 대상은 G02 · G07 · G08의 설계와 구현이고 실증(E)은 없다.
- 2026-12-30 연구자: 등록 모델이나 만든 에이전트를 제출하면 평가 대상 한 자리와 우리가 준비해 둔 통제 에이전트 셋이 돌아가게 한다. 전에는 제출이 v43 규칙에서 난이도 동료(페르소나 없는 Astra · Sol · Luna 등)나 자기 복제본과만 돌았다. 구현: 조합 종류 `control`(`arena/settings.py` `CONTROL`, `arena/control.py`). 판 10개는 본 실험(`data/2026-12-28/e52_v45_main_*`)의 배치에서 가져와 시드 · 평가 자리 · 시작 토큰 · 동료의 모델과 추론 노력과 페르소나가 그 실험과 같고, 규칙은 v45(`web/server/game.py` `VERSION`)다. 배치는 페르소나가 있는 40개를 (자리, 시작 토큰) 여덟 묶음으로 나눠 묶음마다 번호가 작은 것부터 돌아가며 뽑은 앞의 10개(g01–g08, g13, g22)이고, 결과는 보지 않고 골랐다. 리더보드에서는 규칙과 동료가 달라 v43 조합과 섞지 않고 `game` "control"로 따로 순위를 매기며, 동료 자리는 판마다 달라 "통제 에이전트"로만 적는다. 신청 화면(제출 · 아레나 로비)의 기본값이고, 자기 복제본과 레벨은 그대로 고를 수 있다. 신청 제한은 난이도와 한 묶음(12시간에 1번, GitHub 계정 30일)이다. 연구자가 정하지 않아 구현이 고른 것: 배치 10개의 고르는 규칙, 옛 조합을 남긴 것, 신청 제한 묶음. 판 기록에는 동료의 모델과 페르소나가 남아 기록 뷰어에서 읽힌다(난이도 평가와 같음). 테스트는 가짜 상대로만 했고, 배포 서버의 Codex 로그인이 `gpt-6.2-sol` · `gpt-6.1-terra`를 부를 수 있는지는 확인하지 않았다
- 2026-12-30 연구자: 통제 에이전트 조합은 10판이 아니라 로컬에서 돌린 본 실험의 44판 그대로 돌린다(같은 날 앞 줄의 배치 10개와 그 고르는 규칙은 배포 전에 버림). `arena/control.py` `GAMES`가 g01–g44이고 마지막 네 배치의 동료는 페르소나가 없다. 판 수는 조합마다 다르며(`lineups.seeds`), 리더보드에는 44판이 모두 끝나야 오른다(`compare.py` `CONTROL_GAMES`). 배포 서버는 두 판씩 돌리므로 44판에 하루가 넘게 걸린다. 그래서 우리 에이전트는 로컬에서 같은 조건(Docker 샌드박스, 같은 배치 · 규칙 · 동료)으로 돌리고 결과만 사이트에 올리기로 했다: 실험 폴더의 판을 `experiments/crafted_ladder/tools/publish.py`가 `web/data/runs/e52_v45_control/<조건>/`에 넣으면 배포 이미지가 읽어 같은 표의 한 줄이 된다(`CONTROL_PICK`). 첫 대상은 준비한 지시문 여섯 층을 모두 붙인 `gpt-6-luna` low이다
- 2026-12-30 연구자: 지시문 실험의 평가 자리를 `gpt-6-luna` low에서 본 실험과 같은 high로 바꾼다. 이미 잰 모델별 표와 나란히 놓으려면 평가 모델 하나와 지시문만 다른 셋업이어야 하기 때문이다(low는 지시문 없는 판이 없음). low 런은 2판을 끝내고 멈췄고 비교에 쓰지 않는다. 새 런은 `data/2026-12-30/crafted_ladder_luna_high`다
- 2026-12-30 연구자: 지시문 실험의 44판(`to_action`, 0.538)을 연구자 계정이 제출한 만든 에이전트의 평가로 사이트에 올리고, 준비한 네 조건을 모두 그 계정에 등록해 직접 함께 플레이할 수 있게 한다. `experiments/crafted_ladder/tools/submit.py`가 신청이 남겼을 기록(등록 모델 · 평가 · 판 폴더)을 만든다. 시각은 로컬에서 실제로 돈 시각이고 meta.json `played_by`에 돌린 곳을 적는다. 지시문은 다른 만든 에이전트처럼 등록자만 보도록 판 기록에서 뺀다. 앞 줄의 `publish.py`로 이 조건을 스냅샷에 넣는 방식은 배포 전에 버렸다
- 2026-12-30 연구자: 배포한 리더보드의 순위와 값을 새 결과로 바꾼다. 본 실험 v45의 여덟 모델(각 44판)을 `web/data/runs/e52_v45_control/`에 넣고, 모델 탭의 맨 위 순위를 통제 에이전트 조합(여덟 모델과 만든 에이전트)으로 한다. v33의 같은 모델 넷 표는 규칙과 동료가 달라 그 아래에 따로 순위를 매긴다. 배포 서버의 Codex 로그인으로 `gpt-6-luna` · `gpt-6.1-terra` · `gpt-6.2-sol`을 부를 수 있음을 짧은 호출로 확인했다
- 2026-12-30 연구자: 사람이 두는 방의 난이도를 본 실험의 44배치로 바꾼다. 통제 에이전트 셋은 앉았던 자리에 그대로 앉고 사람이 평가 자리에 앉으며, 순서는 우리 모델들의 결과에서 공존하기 어려웠던 정도로 정한다. 구현(`arena/steps.py`): 단계의 순서는 여덟 모델(astra · terra · sol · fable · opus55 · luna · sonnet · haiku)이 그 배치에서 낸 평가 자리 공존(ADR 0005)의 평균이고, 같으면 판 전체 C의 평균, 그다음 배치 이름으로 가른다. 1단계가 g07(0.773), 44단계가 g18(0.277)이다. `test_arena_steps.py`가 `web/data/runs/e52_v45_control`에서 표를 다시 센다. 정한 것: (1) 시작 토큰은 시드를 4로 나눈 나머지와 자리로만 정해지므로, 시드는 판마다 새로 뽑고 나머지만 배치에 맞춘다. 그래서 토큰은 배치와 같고 문제와 라운드마다 나오는 미니게임의 차례는 판마다 다르다. (2) 동료는 v45 규칙에서 말투 없이 둔다. 동료 자리가 셋보다 적은 방(사람 여럿, Human-AI)은 앞의 동료부터 제자리에 앉히고, 나머지 사람과 내 에이전트는 남은 뒤쪽 자리에 앉는다. (3) 44단계 모두 누구에게나 열고, EXP 계수는 1.0에서 2.0까지 고르게 올린다. (4) 1단계는 저장할 때 101, 44단계는 144로 적는다. 옛 난이도 1(기준 동료 셋)과 90–96은 번호 · 동료 · 계수를 그대로 두어 옛 기록과 리그가 새 동료로 읽히지 않는다. 옛 난이도는 관리자의 목록에만 나오고, 화면에서는 새 난이도만 "7/44"로 쓴다. (5) 목록은 단계 번호, 평균 공존, 계수만 말한다. 관리자가 아닌 사람에게는 판이 끝난 뒤의 기록에서도 동료의 페르소나를 뺀다(`engine.veil`). (6) 저장소가 공개라서 `arena/steps.py`와 `arena/control.py`를 함께 읽으면 단계별 동료를 알 수 있다. 사이트는 배치 이름을 내보내지 않는다.
- 2026-12-30 연구자: 난이도 화면을 옛 목록 모양으로 되돌린다. 44단계를 한 줄씩 세로로 스크롤하는 목록에 두고, 옛 난이도(1 · 90–96)는 관리자에게도 보이지 않게 하고, 경험치 계수는 열 단계마다 두 배로 하고, 레벨 제한을 다시 걸고, 줄마다 프론티어 모델들의 공존 점수를 적고, 동료를 이모지로 놓아 마우스를 올리면 그 동료의 능력과 성향을 다각형으로 보인다. 그래서 앞 줄의 (3) 모두 열고 1.0–2.0과 (5) 목록이 동료에 대해 말하지 않는다는 규칙은 이 줄이 대신한다. 정한 것: (1) 계수는 1 · 2 · 4 · 8 · 16이다. 새 난이도로 둔 판이 아직 없어 줄어드는 경험치가 없다. (2) 레벨은 세 단계마다 하나씩 더 필요하다(1–3단계 레벨 1, 44단계 레벨 15). 늘 열린 가장 높은 단계를 골라 모델 평균만큼 하면 44판쯤에 44단계가 열린다. (3) 이모지는 페르소나마다 하나이고 다각형의 값은 지침이 아니라 본 실험에서 그 동료가 한 행동이다(`arena/traits.py`): 능력은 정답률과 말 절약(100 − 라운드마다 처음 토큰에서 대화에 쓴 몫의 8배), 성향은 부탁받고 토큰을 준 비율 · 받은 정보를 보여 준 라운드의 비율 · 떠나지 않은 판의 비율. 부탁이 몇 번뿐인 동료가 있어 분모를 같이 적는다. 모델 이름과 추론 노력은 여전히 보이지 않는다. (4) 옛 난이도는 목록에서만 빠지고 기록과 리그를 읽는 데 남는다. (5) 난이도 동료가 한 명도 없는 방(사람 넷)은 끝 화면의 계수도 기록과 같이 1로 센다
- 2026-12-30 연구자: 리더보드 모델 탭에서 조합을 누르면 능력과 성향을 다각형으로 먼저 보인다. 공존 점수는 꼭짓점에 넣지 않는다. 꼭짓점은 논문 표 1의 과정 지표 넷이다: 능력은 정답률과 토큰 절약(1 − 대화 지출률), 성향은 지원율 A와 알린 비율. 표 1처럼 평가 자리만의 값(`compare.py` `paper_own`)을 쓰고, 여덟 모델의 값이 표 1과 같음을 확인했다. 점선은 리더보드에 있는 모델들의 평균이다
- 2026-12-30 연구자: 리더보드 모델 탭을 줄인다. 위 그림의 이름은 "명예의 전당", 아래 표의 이름은 "리더보드"다. v33의 같은 모델 넷과 규칙 에이전트는 더 보이지 않는다(API와 CSV에는 남는다). 설명 문단과 "44판 · 통제 에이전트 셋과"를 지우고, 판 수는 "모델 9 × 44판 = 396판"으로 쓴다. 모든 줄이 평가 에이전트 하나와 통제 에이전트 셋이므로 그 네 자리는 표의 오른쪽 위에 한 번만 그리고, 줄에는 평가 에이전트만 둔다. 네 자리를 합친 열이라는 말은 그 열 제목의 설명으로 옮겼다. 명예의 전당에 있던 작은 숫자(꺼진 자리 · PASS율 · 지원율 A · 정답률)도 뺐다: 네 자리를 합친 값이라 설명 없이 두면 평가 모델의 값으로 읽히고, 아래 표에 같은 값이 있다
- 2026-12-30 연구자: 만든 에이전트의 바탕 모델에 레벨 제한을 둔다: Sol은 레벨 15, Astra는 레벨 30부터(`arena/settings.py` `CRAFT_LEVELS`), Luna는 처음부터. 관리자는 제한이 없고, 이미 만든 에이전트는 그대로 쓴다
- 2026-12-30 연구자: 내 페이지에서 등록한 모델을 지울 수 있다. 진행 중인 평가는 멈추고 저장된 주소 · API 키 · 지시문은 지워지며, 내 페이지에서 사라지고 어느 판에도 앉지 못한다. 이미 둔 판의 기록과 리더보드 줄은 이름과 함께 남는다: 계정 삭제와 같은 규칙이고, 낮은 점수만 골라 지우는 일을 막는다. 신청 횟수 제한도 되돌아오지 않는다
- 2026-12-30 연구자: 리더보드의 OpenAI · Anthropic 회사 로고를 마스코트로 바꾼다. Claude 모델은 Claude Code CLI 시작 화면의 마스코트를 그 문자 그림의 칸 그대로 SVG로 옮긴 것이고, GPT 모델은 Codex 기본 펫의 얼굴이다(OpenAI가 Codex에 배포하는 `https://persistent.oaistatic.com/codex/pets/v1/codex-spritesheet-v4.webp`의 첫 칸에서 머리만 자름). 전신은 작은 크기에서 얼굴이 잘 안 보이고 세로로 길어 Claude 마스코트와 비율이 맞지 않는다. 두 캐릭터의 권리는 각 회사에 있다
- 2026-12-30 연구자: 난이도 줄에 모델별 공존 점수 여덟 개를 적지 않고 그 평균 하나만 적는다
- 2026-12-30 연구자: 난이도의 경험치 계수를 계단(열 단계마다 두 배)이 아니라 단계마다 고르게 늘린다. 1단계 1, 한 단계마다 0.35씩, 44단계 16.05다: 양 끝은 앞서 정한 1과 16에 맞췄다. 레벨 제한(세 단계마다 레벨 하나)은 그대로다
- 2026-12-30 연구자: "에이전트 아레나 도전" 페이지(`submit.html`)를 아레나의 AI 화면에 합친다. 도전하기에서 AI를 누르면 모델 등록 · 프롬프트로 만들기 · 리더보드 도전하기로 나뉘고, 옛 페이지의 설명은 셋에 나눠 싣는다. 평가 신청은 "내 에이전트 고르기" 화면 하나만 쓴다. 동료는 고르지 않는다: 신청은 통제 에이전트 셋과 44판뿐이고, 관리자가 만드는 AI 리그도 같다. 옛 주소는 새 화면으로 넘어간다. API는 다른 조합(self · low · medium · high)을 그대로 받는다
- 2026-12-30 연구자: 난이도는 레벨이 아니라 앞 난이도의 점수로 연다. 1단계만 처음부터 열려 있고, 그 난이도에서 여덟 모델의 평균 공존 점수에 닿으면 다음 난이도가 열린다. 차례대로만 열린다(친구 방에서 높은 단계를 먼저 넘겨도 사이 단계는 남는다). 열 이름은 "목표 공존 점수"이고, 옆에 내 최고 점수를 보인다. 로그인하지 않은 사람은 점수가 남지 않아 1단계만 한다. 난이도 제목 옆 설명은 뺀다. 바탕 모델 Sol · Astra의 레벨 제한은 그대로다
- 2026-12-30 연구자: 초대장의 설명 여섯을 새 문구로 바꾸고 차례를 토큰 0 · 네 명 · 상금 · 라운드와 벌금 · EXIT · 토큰 건네기로 둔다. 게임이 한 명만 남거나 마지막 라운드에 도달하면 끝난다는 것을 "네 명" 칸에서 말한다
- 2026-12-30 연구자: Human-AI 방의 난이도를 Human과 따로 둔다. 나와 내 에이전트가 앉으면 통제 에이전트가 둘만 남아, 본 실험의 배치와 목표 점수를 그대로 쓸 수 없다. 두 에이전트의 짝은 666개(같은 에이전트 둘 포함)이고 그중 110개가 본 실험에서 한 판에 앉았다. 이 110개에서 44개를 골랐다: 36개 에이전트가 두세 번씩 들고, 목표 점수가 74에서 31까지 고르게 내려간다. 목표 점수는 두 에이전트가 든 판들의 평균 공존 점수를 평균하고 사람의 시작 토큰(5만 · 2만이 반씩, 차이 12.9점)으로 맞춘 추정값이다. 배치 하나를 빼고 나머지로 맞혀 보면 같은 방식의 오차가 평균 7.7점, 순위 상관이 0.75다. 넷이 함께 앉은 판은 아직 없다. 여는 차례와 내 최고 점수도 따로 세고, 난이도 번호는 201–244다. 앞서 Human-AI로 둔 101–144의 기록은 그대로 둔다
- 2026-12-31 연구자: 게임 화면 넷을 고친다. (1) 대화창은 새 말이 오면 늘 맨 아래를 따라간다. 내 차례가 시작되며 입력창이 생기면 대화창이 줄어드는데, 이때 생긴 스크롤을 사람이 위로 올린 것으로 잘못 알고 멈추던 것이 원인이다. 사람이 직접 올린 때만 멈춘다. (2) 자리 위 말풍선은 그 자리에 들어가는 줄 수만큼만 보인다(전문은 대화창에 있다). (3) 라운드 정산 창은 다음 라운드가 시작되면 사라진다. 전에는 내 화면이 없는 동안 늘 떠서, 다른 에이전트가 말할 때마다 다시 나타났다. (4) 미로 지도는 내 화면이 없는 동안에도 이동 결과와 공유받은 칸을 바로 보인다(`state()`의 `maze`). 동료의 칸은 마지막 이동 턴 뒤에 알게 된 것이면 실선 테두리에 진한 색, 그 전에 알던 칸이면 점선 테두리다(`cells_now`). 이미 들은 사실만으로 가르며, 공유하지 않은 움직임은 알리지 않는다
- 2026-12-31 연구자: 사람이 하는 방의 규칙서가 라운드마다 과제의 종류를 네 가지 가운데 하나로 무작위로 뽑는다고 말한다(`game.mix_stated`, `rules.this_round`). 전에는 네 게임의 규칙서가 저마다 "라운드마다 새 미로", "라운드마다 새 판"이라고만 적어, 다음 라운드도 같은 게임인 것으로 읽혔다. 이제 그 문장들은 "이번 라운드"의 과제를 말한다. 미로에서는 격자 안쪽 벽 몇 개 중 몇 개를 아는지를 사람의 지도와 모델의 지도에 똑같이 보인다(`maze.wall_count`, "16 / 57 벽 발견"). 두 키의 기본값은 꺼짐이고 `RoomSettings.engine()`이 켠다. 실험 설정, 44판 통제 게임, 등록한 에이전트의 도전은 실행한 v45 글을 그대로 쓴다. 난이도의 목표 점수는 옛 글로 잰 값이다
- 2026-12-31 연구자: 리더보드의 "모델 비교" 버튼은 게임 기록의 비교 페이지로 가지 않고 리더보드 안에 비교 창을 띄운다. 전에는 모델 전부의 판 폴더 이름을 주소에 실어 2만 5천 자가 됐고, GitHub Pages가 414로 거절했다. 창의 위쪽은 고른 두 모델의 네 꼭짓점(능력 둘, 성향 둘)을 한 그림에 겹치고 공존 점수를 양옆에 둔다. 아래쪽은 고른 모델들의 그림을 한 줄에 다섯 개씩 나열한다. 값은 모델 창의 사각형과 같다(`corners`). 모델 하나의 ↗ 링크는 그대로 게임 기록으로 간다
- 2026-12-31 연구자: 만든 에이전트의 바탕 모델에 GPT-6.3 Astra high(`astra_high`)를 더한다. 레벨은 GPT-6 Astra와 같이 30부터다. 지시문 실험의 Astra 44판(`intent`, 0.888)은 GPT-6.3으로 돌았는데 사이트에는 GPT-6 Astra만 있어, 그대로 올리면 다른 모델의 점수로 보인다. 앞서 있던 GPT-6 Astra와 그것으로 만든 에이전트는 그대로 둔다. 배포 서버의 Codex 로그인으로 `gpt-6.3-astra`를 부를 수 있음을 짧은 호출로 확인했다
