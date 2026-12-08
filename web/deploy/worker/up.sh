#!/usr/bin/env bash
# On the worker computer (in ~/arena-worker, written by web/deploy/vm/deploy.sh worker): build the image from src.tar,
# (re)start the one container. `env` (mode 600) holds the server address, the worker token and the CLI/model logins.
#   bash up.sh <commit>     build arena-worker:<commit> and run it as the container arena-worker
# (deploy.sh worker-remove deletes the container, its images and this folder)
set -euo pipefail
cd "$HOME/arena-worker"
: "${1:?the commit to build}"
mkdir -p codex && chmod 700 codex
rm -rf src && mkdir src && tar -xf src.tar -C src
docker build -q -t "arena-worker:$1" --build-arg "VERSION=$1" -f src/web/deploy/worker/Dockerfile src
docker rm -f arena-worker >/dev/null 2>&1 || true
docker run -d --name arena-worker --restart unless-stopped --env-file env -v "$HOME/arena-worker/codex:/data/codex" \
  --memory 12g "arena-worker:$1" >/dev/null
docker images --format '{{.Repository}}:{{.Tag}}' | grep '^arena-worker:' | grep -v ":$1\$" | xargs -r docker rmi -f >/dev/null || true
rm -rf src src.tar
sleep 3 && docker logs --tail 5 arena-worker
