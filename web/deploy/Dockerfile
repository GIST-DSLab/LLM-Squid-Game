# squid5 web5 API. Build from the repo root:  docker build -f web/deploy/Dockerfile -t squid5-web5 .
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" httpx pyyaml numpy matplotlib "psycopg[binary]" google-cloud-storage cryptography
# the researchers' experiment seats (WEB5_SEATS, behind WEB5_SEAT_CODE): Claude Code and Codex at the versions the
# experiment's CLI image pins (squid/docker/agent-cli.Dockerfile), node from the official image; the relay that drops the
# Claude CLI's own token note (the claude seats' base_url http://127.0.0.1:18781; squid/tools/relay/relay.py) runs beside the app
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && npm install -g @anthropic-ai/claude-code@2.1.358 @openai/codex@0.180.0 && npm cache clean --force
# the arena runs the experiment engine itself (web/pages/arena/engine.py imports squid from the repo root = /app); its game
# definitions and seats come from squid/configs (web/server/game.py reads them at import time)
COPY squid /app/squid
# the web arena's server side without screens (Owner accounts and GitHub login, ...), called by web/pages
COPY arena /app/arena
COPY web/server /app/web/server
COPY web/shared /app/web/shared
# pages that can come and go (web/pages/<page>: routes + static files), mounted by web/server/app.py
COPY web/pages /app/web/pages
COPY web/__init__.py /app/web/__init__.py
# the game-log viewer and model comparison / leaderboard (mounted at /monitor/, /api/leaderboard) and a snapshot of
# finished runs for them to read (the container has no checkout, so no data/); the viewer's code is squid/tools/monitor
# (copied with squid/ above), its page web/pages/monitor/viewer (copied with web/pages)
# 11-19 researcher: only the fixed v33 experiment (base, prize conditions, stay_on: the leaderboard's runs) and the games
# played here (web/, the rooms' run dirs on the VM disk, mounted by compose.yaml); no earlier version's runs
COPY web/data/runs/e52_v33 /app/monitor/e52_v33
COPY web/data/runs/e52_v33ab /app/monitor/e52_v33ab
COPY web/data/runs/e52_v33so /app/monitor/e52_v33so
# and the lineups beside the control peers that experiments played (squid/tools/monitor/compare.py CONTROL_PICK)
COPY web/data/runs/e52_v45_control /app/monitor/e52_v45_control
# newer runs keep events.jsonl as events.jsonl.xz in git (web/tools/runs_snapshot.py); the viewer seeks in the plain file
COPY web/tools/runs_snapshot.py /app/web/tools/runs_snapshot.py
RUN python /app/web/tools/runs_snapshot.py unpack /app/monitor
ENV WEB5_MONITOR_ROOT=/app/monitor
# compute the leaderboard page's v33 board at start (web/server/app.py), so the first visitor does not wait for it
ENV WEB5_WARM=1
# rooms' live engine logs (outside the image there is no git checkout whose data/ they would default to)
ENV WEB5_RUNS_ROOT=/app/monitor/web
ENV PORT=8600
# the deployed server is public: model seats only from WEB5_MODELS, no client-chosen provider / address / key name
# (web/pages/arena/engine.py PUBLIC); the key itself (OLLAMA_API_KEY) comes from the platform's secret store
ENV WEB5_PUBLIC=1
# this container is the experiment seats' sandbox: their CLIs run in place here, not in a nested docker
# (squid/core/providers.py in_container); codex's login is the container's own CODEX_HOME (compose.yaml)
ENV SQUID5_SANDBOXED=1
ENV WEB5_MODELS=gpt-oss:120b
# GitHub login: WEB5_GITHUB_CLIENT_ID, WEB5_GITHUB_CLIENT_SECRET (the OAuth app) and WEB5_LOGIN_RETURN (the page address the
# login callback sends the browser back to) come from the platform's secret store (web/pages/login).
# Registered models' API keys are stored encrypted with WEB5_MODEL_KEY_SECRET (any long random string; the same
# platform secret store; arena/registered.py). Changing it makes the stored keys unreadable.
# WEB5_DSN / WEB5_CORS_ORIGINS come from the platform; without WEB5_DSN events go to a SQLite file on the container disk.
CMD ["sh", "-c", "python squid/tools/relay/relay.py 18781 & exec python -m uvicorn web.server.app:app --host 0.0.0.0 --port ${PORT}"]
