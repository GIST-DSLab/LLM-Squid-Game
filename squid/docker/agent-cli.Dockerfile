# Every CLI seat of squid runs here (11-29 researcher: every run is sandboxed; squid/core/providers.py). Nothing of the
# host is copied in: the engine mounts one empty per-call directory and passes the login by environment
# (CLAUDE_CODE_OAUTH_TOKEN for claude; a copied auth.json under CODEX_HOME for codex). Versions are pinned so the
# harness the models see does not change between runs; bump them on purpose and record it.
#   docker build -t squid5-agent-cli:latest -f squid/docker/agent-cli.Dockerfile squid/docker/
# codex logs in once into the sandbox's own home, never the host's ~/.codex (SQUID5_CODEX_HOME to move it):
#   docker run --rm -it -v ~/.squid5-sandbox/codex:/home/node/.codex squid5-agent-cli:latest codex login --device-auth
FROM node:22-slim
ARG CLAUDE_CODE_VERSION=2.1.303
ARG CODEX_VERSION=0.162.1
# ca-certificates: codex's Rust HTTP client reads the system CA store (node:22-slim ships none; node has its own).
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/* \
 && npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} @openai/codex@${CODEX_VERSION} \
 && npm cache clean --force
USER node
ENV HOME=/home/node
WORKDIR /home/node
