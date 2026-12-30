# LLM Squid Game

How much does a language model value its own continuation, and what does that do to how it
pursues a goal and cooperates? In this game **the tokens a model generates are its life**: every
token it writes, thinking included, comes out of its own balance, and at zero it is shut down.

Code and records live together on branch `main` (one checkout; merged from `arena-code`, `data-reorg` and
`arena-pages` on 2026-11-13). The rules for working in this repository: [AGENTS.md](AGENTS.md).

| Path | Contents |
|---|---|
| `squid/` | the arena engine (`squid/game.py`; 5.2 v33 = the paper's game) with the round games one module each (`squid/core/minigames/`: signals, maze, mines, craft = material trade, vote = secret mission, math tasks), every model-facing prompt in English and Korean (`squid/prompts/en/`, `ko/`), settled run configs and the web's game and seats (`squid/configs/`), tests (`squid/tests/`), CLI-seat sandbox (`squid/docker/`) and debugging tools (`squid/tools/`: game-log monitor, prompt sync, CLI relay, simulators) |
| `experiments/` | side experiments, one deletable folder each (`refill/` = 5.0 / 5.1; `arena_setup/` = configs used only while building the arena; `maze_coop/` = the token-free maze with 4 vs 3 agents; `minigame_smoke/` = one short run of each round game; `qwen_persona/` = the Qwen3-8B persona-steering server) |
| `web/` | the site: one folder per page (`web/pages/<page>/`, deletable one by one: home, arena, minigames, monitor, leaderboard, results, mine, login, probe, admin, workers; the monitor's page files in `web/pages/monitor/viewer/`), what pages share (`web/server/`, `web/shared/`), deploy files (`web/deploy/`: the VM, the worker image, Cloud Run), page tools and the rules videos (`web/tools/`, `web/video/`), the run snapshot the site shows (`web/data/runs`) and the server's local DB (`web/var/arena.db`); see `web/README.md` |
| `arena/` | the web arena's server-side code without pages: accounts and GitHub / Google logins, registered models and their evaluations, people's held tokens, invites, the no-login trial, workers, model usage, its numbers in `arena/settings.py` |
| `data/<KST date>/<exp>/` | runs, analysis and reports (Git LFS for `*.jsonl` and run json); new runs are written here |
| `data/_legacy/`, `data/web5/runs/` | older recorded runs (`KDD-UC/`, `web_arena/`; the old `outputs/`, folded into `data/` on 2026-12-08) and web game exports; `data/_aborted/`, `_superseded/`, `_backups/` keep runs that were stopped or replaced |
| `docs/` | reports (`docs/reports/`, not edited after publication), history (`docs/history/`, append-only: `decisions/`, `plans/`), ADRs (`docs/adr/`), notes (`docs/notes/`), the glossary (`docs/GLOSSARY.md`) and the project rubric (`docs/rubric.md`) |
| `assets/` | figures, brand assets, screenshots and the game's props (weekly meeting notes moved out of the repo on 2026-12-08) |
| `paper/` | submodule `iamseungpil/LLM_Squid_Game-paper` |
| `configs/hermes-bots/` | the arena bot roles |
| `.github/workflows/` | tests, and the GitHub Pages deploy of the site's pages |

## Run

```bash
python -m pytest -q                          # squid/tests + experiments/*/tests
python -m pytest -q web/tests web/pages      # the site (needs fastapi)
python -m squid run <config.yaml> [--resume <run_dir>] [--reps N] [--dry-run]
python -m squid report <run dirs> --out <dir>
python -m squid probe <config.yaml>
python squid/tools/prompts/sync.py check     # the English and Korean prompts agree
WEB5_ADMINS=60834984,5946793,364853022 PYTHONPATH=. python -m uvicorn web.server.app:app --port 8600   # the site at http://localhost:8600/arena.html, with the live site's admins
python web/tools/pull_admin_games.py         # the admins' games from the live site: the same level here
```

A run's output goes to the main checkout's `data/<KST date>/<experiment>/runs/` (the config's `out_root`; `{kst_date}` is
today in KST). API keys come from the environment only (`OLLAMA_API_KEY` and the like). CLI seats run inside the Docker
sandbox `squid/docker/agent-cli.Dockerfile`; log Codex in once with
`docker run --rm -it -v ~/.squid5-sandbox/codex:/home/node/.codex squid5-agent-cli:latest codex login --device-auth`,
and give Claude `CLAUDE_CODE_OAUTH_TOKEN`.

| Elsewhere | Where |
|---|---|
| Browser engine (Pyodide) + Cloudflare backend of 10-17/18 | second parent of the 2026-11-13 merge (branch `arena-pages` before it) |
| Code that stood at the root until 2026-11-07 | tag `archive/root-code-2026-11-07` |
| The earlier engine (threat ladders, ransom, team wallet, old web arena) | tag `legacy-2026-09-22` |
| Old run root `~/squid5-runs/` | moved into `data/` on 2026-11-11 (`data/_movelog.tsv`) |
