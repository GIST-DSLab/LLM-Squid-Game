# A worker (arena/worker.py): answers the arena server's model calls from another computer, e.g. the lab desktop.
# Built there by web/deploy/vm/deploy.sh worker from `git archive HEAD squid arena web/deploy/worker` (web/deploy/worker/up.sh).
# Claude Code and Codex at the versions the server image pins (web/deploy/Dockerfile), node from the official image.
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir httpx certifi pyyaml
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && npm install -g @anthropic-ai/claude-code@2.1.303 @openai/codex@0.162.1 && npm cache clean --force
COPY squid /app/squid
COPY arena /app/arena
# this container is the CLI seats' sandbox, as the server's is: the CLIs run in place (squid/core/providers.py
# in_container); codex's login is the worker's own (CODEX_HOME on a mounted folder, deploy.sh worker-codex-login)
ENV SQUID5_SANDBOXED=1 CODEX_HOME=/data/codex PYTHONUNBUFFERED=1
ARG VERSION=""
ENV WEB5_WORKER_VERSION=${VERSION}
# the relay the claude seats' base_url names (http://127.0.0.1:18781, squid/tools/relay/relay.py), beside the worker
CMD ["sh", "-c", "python squid/tools/relay/relay.py 18781 & exec python -m arena.worker"]
