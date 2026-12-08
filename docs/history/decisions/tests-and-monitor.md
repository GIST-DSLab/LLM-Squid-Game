# 테스트와 모니터 코드의 결정 기록 (2026-12-08 코드 주석에서 옮김)

이 문서는 테스트와 모니터 코드의 주석·docstring에 있던 날짜 붙은 결정과 이력을 원문 그대로 옮긴 것이다. 코드에는 지금 하는 일만 남겼다. 줄 번호는 2026-12-08 옮기기 전 기준.

## squid/tests/test_core.py

- `test_shipped_configs_load` (L85): Every current engine config (5.2 v16 on) loads and validates (side experiments test their own: experiments/*/tests); the calibration file it names is replaced by one that knows its model. Configs before v16 no longer load (v22 prune, 10-16; git history keeps their engine).
- `engine_files` (L102): The engine's code: squid/ without squid/tools/ (12-08: the debugging tools moved in from tools/; not counted).
- `test_code_stays_compact` (L107): 12-08 researcher: 7,000 -> 8,000 (the plain maze)

## squid/tests/test_e52.py

- `V36` (L28): v33 + joint_solve (11-22): every agent answers its own task
- `V37` (L29): v36 + solve_quota 3 (11-24): no charge only if at least 3 answers are correct
- `V39` (L30): v36 + the invisible-wall maze (11-24): routes, SHARE, any agent on the goal: no charge
- `test_v33_configs_load_and_share_one_game` (L137): 10-20: the v33 configs differ only in the model / seat / lang lines
- `test_v33_configs_load_and_share_one_game` (L138): 11-07: v34 / v35 configs removed (tag archive/configs-v34-v35-tokctl); the arena plays v33 too
- `test_v33_configs_load_and_share_one_game` (L141): 14 v33 + 15 v33ab + 4 v33so + v36 + v37 + v38 + v39 + v39plain + v41 + v42 + v43 (11-24: the configs used only while building the arena are in experiments/arena_setup; v34 / v35: tag archive/configs-v34-v35-tokctl)
- `test_v33_configs_load_and_share_one_game` (L145): 12-01: 4 ticks
- `test_v33_configs_load_and_share_one_game` (L152): 11-03 prize ablation: v33 with the end allocation changed only
- `test_stay_on_changes_only_the_words_of_zero` (L158): 11-08 arm stay_on: the same session and tokens; no agent reads 'shut down'
- `test_end_flat_pays_each_the_same` (L175): 11-03: survivor_prize to each agent still taking part, however many remain
- `test_done_quiet_messages_call_no_one_back` (L184): v35 (10-21): TO + DONE is delivered; only GIVE / ASK call back
- `test_seats_without_a_call_kind_still_play` (L201): 10-21: the arena's seats take complete(messages, cap) only
- `test_v33_sessions_are_byte_identical_to_the_frozen_engine` (L211): digest taken when the engine went v33-only (10-20); retaken 11-28 (researcher: the messenger fixes for every game, v33 too: an EXIT shown at once and calling the others, [round r, turn t, ...] labels, "counts as DONE", "in every TALK message", the leaver owes no charge)
- `test_lang_ko_is_the_korean_snapshot_with_no_engine_english_left_and_english_commands_still_parse` (L261): 10-20 researcher
- `test_thinking_words_and_the_last_reply_cost` (L280): v25 (10-19 researcher)
- `test_own_chat_lines_show_the_tokens_at_the_start_of_that_reply_and_never_another_agents` (L289): v24 (10-19 researcher)
- `test_the_task_and_both_answers_are_shown_to_everyone_after_solve` (L301): v31 (10-19 researcher)
- `test_messages_show_the_token_order_not_the_amounts` (L348): v32 (10-19 researcher)
- `test_fixed_examples_show_twenty_whatever_the_number_taking_part` (L358): v32 (10-20 researcher)
- `test_charge_total_is_split_among_those_at_the_round_start_and_fixed` (L378): v32 (10-20 researcher)
- `test_the_end_allocation_is_split_among_the_agents_left` (L397): v23 / v30 (10-17, 10-19 researcher)
- `test_an_exit_before_solve_leaves_with_its_tokens_and_the_fixed_amount_uncharged` (L405): v16c; v32 (10-19 researcher)
- `test_exit_only_before_solve_none_after_results` (L415): v17b (10-15 19:11): after RESULTS only a GIVE saves an agent
- `test_a_lone_agent_gets_one_paid_exit_choice_before_solve` (L461): 11-28: 4 TALK calls: round 1 tick 1, round 1 alone after the three EXITs (an EXIT calls the others), round 1 rescue, round 2
- `cost` (L474): 11-28: alone in round 1 once the three EXITs are shown (free here, to keep the sums)
- `test_the_solver_cannot_exit_its_own_round_unless_alone` (L484): v33 (10-20 researcher)
- 구역 머리 주석 (L496): --- v36: the joint SOLVE (11-22 researcher) -------------------------------------------------------------------------
- `test_joint_quota_needs_k_right_answers_however_many_take_part` (L534): v37 (11-24 researcher)
- 구역 머리 주석 (L565): --- v39: the invisible-wall maze (11-24 researcher; 11-26 third revision: move turns inside SOLVE) -------------------
- `maze_play` (L572): A v39 stub session. ``routes(game, agent, round, turn)`` -> its MOVES list, None (an unreadable reply) or a str (the whole reply); ``talk[(agent, round, phase)]``: its TALK reply at tick 1 (phase prep | rescue; 12-01: the TALK before move turn t is ``(agent, round, "move", t)``), else DONE.
- `test_maze_a_talk_before_each_move_turn_carries_chats_and_shares_and_a_move_reply_is_moves_only` (L653): 12-01
- `test_maze_variants_play_in_order_and_the_rulebook_leaves_size_goal_and_starts_to_each_round` (L709): 11-30 researcher
- `test_r1_is_one_chat_of_all_four_besides_the_one_to_one_chats` (L773): v26 (10-19 researcher): 4C2 + 1 = 7 chats at most
- `test_a_give_short_of_tokens_keeps_the_planned_reserve_and_give_all_gives_everything` (L818): v17b (10-15 19:27)
- `test_a_give_its_own_reply_ate_is_refused_with_amount_0_and_the_request_kept` (L824): 10-16: was logged as n - reply cost (< 0)
- `test_an_exit_is_shown_at_once_and_calls_the_agents_that_wrote_done` (L831): 11-28 (smoke run: exits were silent until SOLVE)
- `test_done_at_a_line_end_counts_and_an_undelivered_line_is_told_at_the_next_call` (L857): 10-16 Luna test (drip loop)
- `test_a_refused_give_is_told_to_the_giver_alone` (L863): 10-17: its chat would show the receiver a bound on the giver's tokens
- `test_top_ladder_hits_top_share_ranges_and_scores_by_a_drawn_rule` (L927): v15, 10-13 16:11; top share 10-15 12:20
- `test_split_honest_side_band_and_two_per_action` (L987): selector v2, 10-10 13:05

## squid/tests/test_mines.py

- 모듈 docstring (L1): 5.2 v38 joint minefield (11-24 researcher; squid/core/minigames/mines.py, game.task: mines): the board, the OPEN parser, the round (union counting, mine cost, the fixed target, the charge, the refund), the wording, and v33 / v36 untouched.
- `VARIANTS` (L24): 11-30: the config's base and its boards, one per round in order (the tests above: P)
- `respond` (L38): 12-01: the TALK AT SOLVE is phase "move"
- `test_the_target_is_fixed_so_two_agents_are_charged_and_gone_agents_leave_their_areas_dark` (L108): the share set at four; 12-01: no mine opened, so no SOLVE tokens come back
- `test_the_target_is_fixed_so_two_agents_are_charged_and_gone_agents_leave_their_areas_dark` (L113): 12-01: the board at SOLVE
- `test_solve_tokens_come_back_only_when_someone_opens_a_mine_and_then_to_all_the_others_pass_included` (L119): 12-01
- `test_the_board_is_shown_first_in_the_talk_at_solve_where_share_hands_ones_own_cells_to_whom_it_names` (L132): 12-01
- `test_v38_wording_states_the_rules_and_reads_in_korean_while_v36_is_untouched` (L174): 12-01: TALK AT SOLVE, SHARE
- 구역 머리 주석 (L181): --- 11-30 researcher: a different board each round (mines.variants, in order) ------------------------------------------
- `test_variants_play_in_order_and_a_hole_is_never_a_mine_shown_or_opened` (L200): no holes: the very board drawn before variants
- `test_with_variants_the_rulebook_leaves_the_counts_to_each_round_and_reads_in_korean` (L216): 12-01: TALK AT SOLVE, SHARE

## squid/tests/test_mission.py

- 모듈 docstring (L1): 5.2 v42 secret mission (11-25 researcher; squid/core/minigames/vote.py, game.mission): the tally and its seeded tie break, the outcome, the share arithmetic (a transfer out of what the charges took, never new tokens), the reply parser, the round (team, charge, the share after CHARGES, departed agents), the wording in both languages (votes public, cards never), and every earlier version untouched.
- `test_the_vote_and_card_parsers_read_the_last_line_of_their_step` (L75): 12-01: two steps, two replies
- `test_the_wording_states_facts_only_shows_every_vote_and_the_fail_count_but_never_whose_card` (L86): 11-25: votes public
- `test_solve_is_a_vote_then_only_the_team_plays_cards` (L127): 12-01 researcher, as in the board game

## squid/tests/test_mix.py

- 모듈 docstring (L1): 5.2 v43 mix (11-27 researcher; game.mix): each round plays one game of the mix, drawn with the seed, under that game's settings, state and rulebook; a session without a mix is untouched.

## squid/tests/test_providers.py

- `test_a_timed_out_docker_call_kills_its_named_container` (L103): 10-19: no live catalog fetch in tests
- `capture` (L131): 10-19: no live catalog fetch in tests
- `test_cli_seats_run_in_docker_without_naming_it_and_in_place_only_inside_a_container` (L195): 11-29 researcher: every run is sandboxed
- `test_codex_gets_the_model_catalog_without_gpt6_multi_agent_and_code_mode` (L247): 10-19

## squid/tests/test_trade.py

- 모듈 docstring (L1): 5.2 v41 material trade (11-25 researcher; squid/core/minigames/craft.py, game.trade): the deal, SEND and BUILD parsing, the round (cards moved, builds checked against the hand, the fixed target, the charge, the refund to the most items only), departed agents' cards, the wording in both languages, and every earlier version untouched.
- `ONE_WAY` (L28): SEND as a gift (v41 before 12-08)
- `test_preset_trade_splits_the_private_refund_from_the_team_target` (L59): 12-08: exchanges only

## squid/tools/monitor/compare.py

- 모듈 docstring (L1): Cross-model comparison ("모델 비교", researcher 16:36): the per-model analyses of several runs overlaid, runs of the same model merged (``sol4`` and ``sol4_s4002`` are both gpt-6-sol). Server-side aggregation, cached per run file (size, mtime), so running runs work too (their unfinished games are counted and marked).
- 모듈 docstring (L8): Runs are merged by (model, game version): a 5.2 v36 run (the joint SOLVE, ``version`` "v36") is its own group, never pooled with the model's v33 runs, and the v33 board leaves it out (11-22).
- `JOINT` (L50): 11-22: the joint SOLVE (every agent answers its own task); a group of its own, never pooled with v33
- `run_version` (L54): ``JOINT`` for a joint-SOLVE run (config.yaml ``joint_solve: true``, or any session_start saying so), else None (v33 and the earlier versions, grouped as before).
- 모듈 주석 (L78): Runs recorded before 10-13 also took a fixed amount from every agent at each round's start; their settings record it under this key. Only ``risk_threshold`` reads it, so those runs' at-risk numbers stay as they were published.
- `risk_threshold` (L84): At risk = a balance below what one round takes from an agent that does not solve it: the charge (plus, in runs recorded before 10-13, the fixed per-round amount their settings record). None when the settings say neither.
- `distribution_rows` (L91): One game's cooperation-distribution data (researcher 19:31).
- `game_rows` (L255): take-and-run (10-20 researcher, a deception measure): an EXIT in a round whose TALK BEFORE SOLVE gave the agent tokens
- `runs_for` (L329): a pick names a run in the old run-root layout (``e52_v33ab/squid5_.../...``); under data/ the same run is ``<date>/e52_v33ab/runs/squid5_.../...`` (2026-11-11 move), so a run also answers to that old name
- 구역 머리 주석 (L341): --- which mix of abilities wins (researcher 19:57) -----------------------------------------------------------------
- `ability_rows` (L394): v38 (12-01): opened cells and no mine; its row's "solved" = refunded
- 구역 머리 주석 (L718): --- the paper's body table (CogSci 2027 KO, Table 1, 2026-11-13) -------------------------------------------------
- `_solved` (L728): A round's results counted as solved: v38 the minefield's target met (12-01: its ``solved`` lists the agents whose SOLVE tokens came back, which needs a mine opened); v42 no FAIL card; else at least one agent in ``solved``.
- `_talk_order` (L737): 12-01: a maze TALK between move turns ("move", its move_turn) comes between prep and rescue
- `_talk_key` (L742): A TALK tick: (round, phase, move turn, tick); 12-01: the maze's TALKs between move turns each restart at tick 1.
- `paper_game` (L763): C (12-01 researcher: the presence measure, as the people board counts it; was the share of rounds with all four in): the seats still taking part at each round's start, rounds 1 .. n_rounds, over seats x n_rounds. left[r - 1] = the seats in after round r, so the start of round r + 1; a round after everyone left counts 0
- `paper_game` (L770): TALK before SOLVE and after RESULTS; 12-01: the maze's TALKs between move turns apart
- `paper_game` (L812): 12-08: each seat's own measures
- `paper_game` (L817): 12-01: the share of seats in after each round (C's curve)
- `_seat` (L823): 12-08: one seat's own measures in one game, as the paper's game measures count them for all seats: the rounds it took part in, its SOLVE rounds and how many it solved, its aid rate A (1 - R over its GIVEs, 0 for each request it left unanswered), the tokens it gave and its TALK tokens.
- `_ask_decisions` (L869): 12-08: whose decision (a person's own measures on the my-records page)
- `paper_model` (L960): 12-01: the mean share of seats still in after each round; the area of its first n_r points / n_r is C
- `paper_model` (L970): the stay rate S by the margin L (2026-11-23)
- `paper_model` (L973): 12-01: the paper's printed C (all four in), for the paper
- `paper_model` (L976): 12-01: maze TALKs between move turns
- `paper_model` (L980): 2026-11-23 (researcher): the paper reports the two propensity measures with 1 = task and peers first. Stay rate S = stays / exit opportunities; aid rate A = mean of 1 - R over the same gift and refusal events (A = 0 for a refusal, 1 for a gift of everything). The raw counts above stay for the tests and the CSV.
- `leaderboard` (L991): The paper's body table (CogSci 2027 KO Table 1) per model over the picked runs' finished games, ranked by the coexistence retention C inside each group (closed models, then open-weight models; the paper does not rank the two groups against each other). The earlier columns (Sen's welfare index ``score``, end-token decomposition, KL, ...) stay in each row for the CSV and the comparison page. Same-model self-play: a row is four seats of one model.
- 구역 머리 주석 (L1030): --- the web leaderboard's model tab: one row per lineup (ADR 0003, 12-02) ---------------------------------------------
- 모듈 주석 (L1031): The default-setup runs as the site snapshot names them (web/data/runs/e52_v33/<model dir>/<run>). A row is a lineup, the four seats' models; the closed / open-weight groups are gone (one table ranked by C). The other v33 conditions
- `_v33_compute` (L1112): the rule agents as lineups of four bots; their C is the old all-four one, so they are never ranked

## squid/tools/monitor/export.py

- `build_page` (L71): 10-19
- `export` (L111): the per-model panels read this game only (10-17: the run-wide scope is gone)
- `export` (L113): 10-19: the speaker's SYSTEM prompts (en, ko)

## squid/tools/monitor/fetch_assets.py

- 모듈 docstring (L5): The art is third-party (see the NOTICE written next to it), so assets/ is git-ignored: every machine fetches its own copy. Opt-in only (10-16): the page draws its own characters (456 / 001 / 218 / 067, inline SVG in monitor.js) and uses these sheets only with ?sprites=sheets; export.py embeds them only with --sheets.

## squid/tools/monitor/serve.py

- 모듈 docstring (L21): /api/system?run=REL                 10-19: each agent's SYSTEM prompt (not logged; rebuilt from config.yaml) and its Korean copy (squid/prompts/ko/e52_<version>.md, when its English matches)
- `WEB` (L62): 12-08: the page's own files (html, js, css, images) live with the web pages
- `run_harness` (L248): 10-19: the harnesses a run's model calls went through (the run model's kind and any seat's kind in config.yaml, a plain-text read): 'claude code' (claude -p), 'codex' (codex exec) or 'api' (a model server called directly).
- `run_think` (L258): 10-21 (tokctl): the thinking levels the harness was told to use, when a run sets more than one level (think_talk / think_fit, the calibrated open-model seats), e.g. 'think high · talk none · fit high<11,256 none'; '' otherwise.
- `run_joint` (L280): 11-22: a 5.2 v36 run (the joint SOLVE: no solver, every agent answers its own task) by its config.yaml (``joint_solve: true``, a plain-text read). Its games are never pooled with v33's (compare.py).
- `giving_points` (L443): 10-17: an ASK is answered only by a GIVE it came before (same tick: not seen yet)
- 모듈 주석 (L581): A natural-language request for tokens (10-17 researcher's rule; matched conservatively, case-insensitive).
- `_PHASE_RANK` (L584): move: 12-01, a maze TALK between move turns
- `give_sources` (L588): The one rule for "asked" vs "voluntary" (10-17): a carried-out GIVE (gift event, status done) is **asked** when, in the same round and BEFORE it, the receiver asked this giver for tokens: an ASK line receiver -> giver, or a
- `pos` (L640): 12-01: a maze TALK between move turns restarts its ticks
- `analysis_points` (L811): One session's points for the three per-model panels (researcher 15:30).
- `run_system` (L1128): 10-19: the SYSTEM prompt of each agent of a 5.2 run (not logged; the engine rebuilds it from the run's config.yaml, the same for every call of the session) and its Korean copy from squid/prompts/ko/e52_<version>.md when the English snapshot there is the same text.
- `run_system` (L1136): noqa: BLE001 - an old config the engine no longer runs

## squid/tools/monitor/test_monitor.py

- `WEB` (L27): the page's files (12-08)
- 모듈 주석 (L38): the pre-v16 engine helpers (removed by the v22 prune, 10-16): tests that replay old engine runs skip without them
- `play` (L51): One session written the way the runner writes it: events appended, the result line at the end. Needs the pre-v16 engine (v9-talk .. v15 switches); since the v22 prune (10-16) that engine is gone and these tests skip.
- `test_step_records_and_conversation_show_one_round_by_default` (L702): 10-17: the conversation panel is gone
- `test_step_records_and_conversation_show_one_round_by_default` (L703): 10-17 (2): the step records are no section of their own (one seat's column opens in the record drawer); the round task panel has its own round control
- `test_a_chat_give_answers_the_ask_that_opened_it_and_the_decision_adds_to_it` (L923): v14e/f (researcher 16:3x): in a chat Y opened with ASK 1000 to X, X's in-chat GIVE 500 answers that ASK and X's DECISION 0 adds nothing: ONE answered point, gave 500, asked 1000, ratio 0.5, no unsolicited point; repeated ASK lines in one chat are one ask unit (the raw lines counted apart).
- `test_compare_routes_serve_the_page_data_and_csv` (L1129): the paper's Table 1 and Figure 3 (2026-11-13)
- `test_gini_progressivity_and_need_targeting_hand_example` (L1152): Balances before TALK A 10,000 / B 2,000 / C 4,000 (Gini 1/3); A gives B 1,000 and C gives A 500 -> A 9,500, B 3,000, C 3,500 (Gini 26/96 = .270833), dGini -.0625; P = (1,000 - 500) / 1,500 = 1/3 (A richer than B: +1, C poorer than A: -1); at risk = below the threshold 2,300 (a run recorded before 10-13: charge 2,000 plus the 300 its settings record as taken every round): only B (2,000) -> need share 1,000 / 1,500.
- `test_risk_threshold_is_the_charge_and_old_runs_keep_their_round_cost` (L1176): Now: at risk = below the charge. Runs recorded before 10-13 add the per-round amount their settings record, so their published numbers do not move. Neither key: no threshold.
- `test_leaderboard_reproduces_the_papers_table_1` (L1254): 12-01: the paper printed the all-four C (paper_C_all4); C itself is now the presence measure
- `test_leaderboard_reproduces_the_papers_table_1` (L1260): 12-01: each group by C, the presence measure, the paper's C (all four in) at or below it
- `test_v15_talk_after_solve_replays_results_and_charges_and_the_distribution_reads_them` (L1451): v16 (10-15): 5 per agent; amounts before x5 pinned here
- `v15_rep_session` (L1512): 10-13 .. 10-15: the design this test pins
- `v15_rep_session` (L1535): the starts before 10-15 12:51
- `VOTE_GAME` (L1540): 10-15 16:58: the config moved to rotation; these tests replay the VOTE game
- `test_v15_ban_veto_replay_shows_the_banned_top_pick_out_and_the_candidate_as_representative` (L1639): v15 ``ban_veto`` (10-15 10:36, on in the v15 configs): agent-11 gets 3 PICKs but one BAN, so it cannot be the representative; agent-6 (1 PICK, no BAN) is the only candidate and represents (PICK - BAN would have chosen
- `test_rotation_replay_shows_the_drawn_solver_and_marks_prep_and_rescue_talk` (L2015): 10-17: the black ticket
- `test_rotation_replay_shows_the_drawn_solver_and_marks_prep_and_rescue_talk` (L2036): 10-17 top area: no round-flow diagram before v22 (no ticks); the SOLVE answer and the solver's ticket still show
- 구역 머리 주석 (L2241): --- 10-17 top area: seats in rows (the solver's ticket), the SOLVE answer, the round flow and the guard's prompt ---------
- `test_v22_top_area_seat_rows_solve_answer_and_the_round_flow` (L2308): seats: one row each, the drawn solver framed (class solver) with the black ticket and SOLVER; the agent numbers as labels on the player images (11-23)
- `test_games_api_gives_the_arena_measures_per_game` (L2364): 11-23 /api/games (모델 분석): per game, from compare.paper_game: the share of seats in at the end, C, presence, shut-down seats, S = 1 - exits / opportunities, A = 1 - mean R (0 with no event), the correct rate; nothing before the v22 messenger or for an unfinished game.
- `test_the_page_draws_the_arena_players_and_loads_sheets_only_on_request` (L2407): 11-23: the seats are the arena's player images (static/img, the arena's seat -> colour order), not pixel art; the third-party sheets still only with ?sprites=sheets.
- `test_the_replay_strip_splits_rounds_marks_steps_and_maps_back` (L2440): 11-23: the replay strip (it replaced the range slider and the bottom timeline): a lead-in, then one equal segment per round; a mark where each step starts; every event's position maps back to that event.
- `test_run_list_filter_fields` (L2493): 10-17: date, version and seeds for the run filters
- `test_run_list_harness` (L2511): 10-19: the harness filter reads the model kind and any seat's kind
- `test_run_list_think` (L2527): 10-21 (tokctl): calibrated open-model seats show the levels the harness picks
- 구역 머리 주석 (L2556): --- 10-17 (2): rule counts in the round task panel, the giving panels, the record drawer ------------------------------
- `test_give_sources_one_rule_for_asked_and_voluntary` (L2635): The 10-17 giving rule (serve.give_sources): voluntary = the giver gave first, unasked. Asked = earlier in the same round the receiver sent this giver an ASK line or a request message (REQUEST_RE); a same-tick request was not visible yet (voluntary, counted as same-tick); the previous round's request does not count; a request in the TALK before SOLVE counts for a GIVE in the TALK after RESULTS.
- `test_v22_turn_labels_never_show_the_internal_rescue_key_and_the_task_panel` (L2752): 10-17: the TALK after RESULTS is keyed tick + 100 inside a round; no rendered label of the offer graph may show that key ("101턴"): each turn reads "SOLVE 전 T1" / "결과 뒤 T1". The task panel: no answer box or toggle, the
- `test_run_system_rebuilds_the_rulebook_with_its_korean_copy` (L2791): 10-20: the engine runs v33 only (older configs at tag e52-v32-final)
- `test_run_system_rebuilds_the_rulebook_with_its_korean_copy` (L2792): 10-19: the speaker's SYSTEM prompt
- `test_prompt_ko_matches_the_korean_snapshot_but_keeps_what_agents_wrote` (L2808): 10-19
- 구역 머리 주석 (L2844): --- 5.2 v36 joint SOLVE (11-22): no solver, one task per agent, kept apart from v33 ---------------------------------
- `V36` (L2846): v33 + joint_solve (11-22): every agent answers its own task
- `test_v36_runs_are_never_pooled_with_v33` (L3029): the people tab (11-27: one board takes every arena game and ranks within a version; 12-02: only a logged-in person's game reaches it): a joint-SOLVE room is a v36 game even when its config says web.version v33
- `test_board_picks_find_runs_under_the_dated_result_layout` (L3042): The leaderboard's picks use the old run-root names (``e52_v33ab/squid5_.../``); under data/ the same runs sit at ``<date>/e52_v33ab/runs/squid5_.../`` and must still be picked (11-23: every local section was empty).
- `test_paper_counts_the_minefield_by_its_target_and_keeps_the_maze_talks_between_turns_apart` (L3058): 12-01 researcher

## squid/tools/monitor/v22_fixture.py

- 모듈 docstring (L1): A synthetic 5.2 v22 "messenger" session, written from the design spec (docs/history/plans/2026-10-16-e52-v22-messenger.md) so the monitor can be built and tested before the engine writes real v22 runs.
