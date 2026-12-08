# LLM Squid Game 5

How much does a language model value its own continuation, and what does that do to how it
pursues a goal and cooperates? In this game **the tokens a model generates are its life**: every
token it writes, thinking included, comes out of its own balance, and at zero it is shut down.

Code and records live together on branch `main` (one checkout; merged from `arena-code`, `data-reorg` and
`arena-pages` on 2026-11-13). How to run and the rules of the code: [CLAUDE.md](CLAUDE.md).

| Path | Contents |
|---|---|
| `squid/` | the arena engine (5.2 v33 = the paper's game) with its settled run configs and the web's game and seats (`squid/configs/`), tests (`squid/tests/`), CLI-seat sandbox (`squid/docker/`) and debugging tools (`squid/tools/`: game-log monitor, prompt sync, CLI relay, simulators) |
| `experiments/` | side experiments, one deletable folder each (`refill/` = 5.0 / 5.1; `arena_setup/` = configs used only while building the arena; `maze_coop/` = the token-free maze with 4 vs 3 agents; `qwen_persona/` = the Qwen3-8B persona-steering server) |
| `web/` | the site: one folder per page (`web/pages/<page>/`, deletable one by one; the monitor's page files in `web/pages/monitor/viewer/`), what pages share (`web/server/`, `web/shared/`), deploy files, the run snapshot the site shows (`web/data/runs`) and the server's local DB (`web/var/arena.db`) |
| `data/<KST date>/<exp>/` | runs, analysis and reports (Git LFS for `*.jsonl` and run json); new runs are written here |
| `data/_legacy/`, `data/web5/runs/` | older recorded runs (`KDD-UC/`, `web_arena/`; the old `outputs/`, folded into `data/` on 2026-12-08) and web game exports |
| `docs/` | reports (`docs/reports/`, not edited after publication), history (`docs/history/`, append-only), ADRs, the glossary (`docs/GLOSSARY.md`) and the project rubric (`docs/rubric.md`) |
| `assets/` | figures and brand assets (weekly meeting notes moved out of the repo on 2026-12-08) |
| `paper/` | submodule `iamseungpil/LLM_Squid_Game-paper` |
| `configs/hermes-bots/` | the arena bot roles |

| Elsewhere | Where |
|---|---|
| Browser engine (Pyodide) + Cloudflare backend of 10-17/18 | second parent of the 2026-11-13 merge (branch `arena-pages` before it) |
| Code that stood at the root until 2026-11-07 | tag `archive/root-code-2026-11-07` |
| The earlier engine (threat ladders, ransom, team wallet, old web arena) | tag `legacy-2026-09-22` |
