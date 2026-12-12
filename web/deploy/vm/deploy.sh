#!/usr/bin/env bash
# The web5 arena API on one always-on Compute Engine VM (no cold start): Docker Compose with the app image and Caddy
# (HTTPS), data on the VM's persistent disk (daily snapshots) and finished run dirs copied to a Cloud Storage bucket.
# See README.md here.
#
#   PROJECT=<id> bash web/deploy/vm/deploy.sh setup    # once: APIs, image repo, bucket, key secret, account, IP, VM
#   PROJECT=<id> bash web/deploy/vm/deploy.sh deploy   # build the image, copy the compose files, (re)start on the VM
#   PROJECT=<id> bash web/deploy/vm/deploy.sh url      # the API address for web/shared/config.js
#   PROJECT=<id> bash web/deploy/vm/deploy.sh ssh      # a shell on the VM
#   CLAUDE_SETUP_TOKEN=... PROJECT=<id> bash web/deploy/vm/deploy.sh seats   # the researchers' Claude/GPT seats
#   PROJECT=<id> bash web/deploy/vm/deploy.sh codex-login                    # codex's own login on the VM (once)
#   pbpaste | PROJECT=<id> bash web/deploy/vm/deploy.sh secret <name>        # a secret from stdin (GitHub login, model keys)
#   PROJECT=<id> bash web/deploy/vm/deploy.sh resize                         # the VM to MACHINE (stops it for a minute)
#   PROJECT=<id> bash web/deploy/vm/deploy.sh worker              # a worker on the lab desktop (LAB), answering model calls
#   PROJECT=<id> bash web/deploy/vm/deploy.sh worker-codex-login  # codex's own login in that worker (once)
#   PROJECT=<id> bash web/deploy/vm/deploy.sh worker-logs         # its container and last log lines
#   PROJECT=<id> bash web/deploy/vm/deploy.sh worker-remove       # delete the worker's container, images and folder
#
# Run from the repo root. Uses ACCOUNT (default sundonglab@gmail.com) without changing gcloud's active account.
# The first setup reads OLLAMA_API_KEY from the environment (a key made for this site); nothing is read from .env.
set -euo pipefail
: "${PROJECT:?set PROJECT to the Google Cloud project id}"
ACCOUNT="${ACCOUNT:-sundonglab@gmail.com}"
REGION="${REGION:-asia-northeast3}"; ZONE="${ZONE:-asia-northeast3-a}"   # Seoul
VM="${VM:-arena-vm}"; MACHINE="${MACHINE:-e2-medium}"                    # 2 shared vCPU, 4 GB
REPO="${REPO:-web5}"; BUCKET="${BUCKET:-${PROJECT}-arena-runs}"
SA="arena-vm-sa@${PROJECT}.iam.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/arena:$(git rev-parse --short HEAD)"
CORS="${CORS:-https://gist-dslab.github.io}"
# GitHub login (web/pages/login): the OAuth app's client id (public; its secret is Secret Manager arena-github-client-secret)
# and the Pages screen the callback sends the browser back to with #login=<token> (any page keeps it: web/shared/login.js)
GITHUB_CLIENT_ID="${GITHUB_CLIENT_ID:-Ov23liK4vJMJ23Hoc0o7}"
LOGIN_RETURN="${LOGIN_RETURN:-https://gist-dslab.github.io/LLM-Squid-Game/mine.html}"
EVAL_CONCURRENCY="${EVAL_CONCURRENCY:-2}"   # registered models' games played at once (arena/settings.py CONCURRENT_GAMES); set it from the VM's memory
HERE="$(cd "$(dirname "$0")" && pwd)"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/arena_gce}"   # a passphrase-less key for this deploy only (ssh-keygen -t ed25519 -N "" -f ~/.ssh/arena_gce)
g() { gcloud --account "$ACCOUNT" --project "$PROJECT" "$@"; }
ip() { g compute addresses describe arena-ip --region "$REGION" --format 'value(address)'; }
host() { echo "$(ip | tr . -).sslip.io"; }

setup() {
  g services enable compute.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
    storage.googleapis.com secretmanager.googleapis.com
  g artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1 ||
    g artifacts repositories create "$REPO" --repository-format docker --location "$REGION"
  g storage buckets describe "gs://$BUCKET" >/dev/null 2>&1 ||
    g storage buckets create "gs://$BUCKET" --location "$REGION" --uniform-bucket-level-access --public-access-prevention
  g storage buckets update "gs://$BUCKET" --versioning
  if ! g secrets describe ollama-api-key >/dev/null 2>&1; then
    : "${OLLAMA_API_KEY:?export OLLAMA_API_KEY (a key made for this site) for the first setup}"
    printf '%s' "$OLLAMA_API_KEY" | g secrets create ollama-api-key --replication-policy automatic --data-file=-
  fi
  # the VM's own account: pull the image, write run dirs to the bucket, read the key, write logs
  g iam service-accounts describe "$SA" >/dev/null 2>&1 ||
    g iam service-accounts create arena-vm-sa --display-name "web5 arena VM"
  for role in roles/artifactregistry.reader roles/logging.logWriter; do
    g projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$SA" --role "$role" --condition None >/dev/null
  done
  g storage buckets add-iam-policy-binding "gs://$BUCKET" --member "serviceAccount:$SA" --role roles/storage.objectCreator >/dev/null
  g secrets add-iam-policy-binding ollama-api-key --member "serviceAccount:$SA" --role roles/secretmanager.secretAccessor >/dev/null
  # a fixed address (the HTTPS name is made from it) and HTTP/HTTPS in
  g compute addresses describe arena-ip --region "$REGION" >/dev/null 2>&1 || g compute addresses create arena-ip --region "$REGION"
  g compute firewall-rules describe arena-web >/dev/null 2>&1 ||
    g compute firewall-rules create arena-web --allow tcp:80,tcp:443 --target-tags arena-web
  # daily disk snapshots kept 14 days
  g compute resource-policies describe arena-daily --region "$REGION" >/dev/null 2>&1 ||
    g compute resource-policies create snapshot-schedule arena-daily --region "$REGION" --daily-schedule \
      --start-time 18:00 --max-retention-days 14 --on-source-disk-delete keep-auto-snapshots
  if ! g compute instances describe "$VM" --zone "$ZONE" >/dev/null 2>&1; then
    g compute instances create "$VM" --zone "$ZONE" --machine-type "$MACHINE" --image-family debian-12 \
      --image-project debian-cloud --boot-disk-size 30GB --boot-disk-type pd-balanced --address "$(ip)" \
      --tags arena-web --service-account "$SA" --scopes cloud-platform \
      --metadata-from-file startup-script="$HERE/startup.sh"
    g compute disks add-resource-policies "$VM" --zone "$ZONE" --resource-policies arena-daily
  fi
  echo "setup done: VM $VM ($(ip)), bucket gs://$BUCKET, https://$(host)"
}

deploy() {
  # build once per commit: an image already in the registry for this commit is reused
  g artifacts docker images describe "$IMAGE" >/dev/null 2>&1 ||
    g builds submit --config web/deploy/cloudrun/cloudbuild.yaml --substitutions "_IMAGE=$IMAGE" .
  local tmp; tmp="$(mktemp -d)"
  printf 'IMAGE=%s\nBUCKET=%s\nCORS=%s\nSITE_HOST=%s\nREGION=%s\nGITHUB_CLIENT_ID=%s\nLOGIN_RETURN=%s\nEVAL_CONCURRENCY=%s\n' \
    "$IMAGE" "$BUCKET" "$CORS" "$(host)" "$REGION" "$GITHUB_CLIENT_ID" "$LOGIN_RETURN" "$EVAL_CONCURRENCY" > "$tmp/deploy.env"
  cp "$HERE/compose.yaml" "$HERE/Caddyfile" "$HERE/up.sh" "$tmp/"
  g compute scp --ssh-key-file "$SSH_KEY" --zone "$ZONE" "$tmp"/* "$VM:/tmp/"
  g compute ssh "$VM" --ssh-key-file "$SSH_KEY" --zone "$ZONE" --command \
    "sudo mkdir -p /opt/arena && sudo mv /tmp/compose.yaml /tmp/Caddyfile /tmp/up.sh /tmp/deploy.env /opt/arena/ && sudo bash /opt/arena/up.sh"
  rm -rf "$tmp"
  url
}

# The researchers' experiment seats (compose.yaml WEB5_SEATS): a Claude setup token and the researcher code go to Secret
# Manager (up.sh writes them into the VM's .env at the next deploy); codex logs in on the VM itself, so its refresh
# token is never shared with a laptop's ~/.codex.
put_secret() {  # name value: a new version (the secret is made on first use), readable by the VM's account
  g secrets describe "$1" >/dev/null 2>&1 || g secrets create "$1" --replication-policy automatic
  printf '%s' "$2" | g secrets versions add "$1" --data-file=- >/dev/null
  g secrets add-iam-policy-binding "$1" --member "serviceAccount:$SA" --role roles/secretmanager.secretAccessor >/dev/null
}
seats() {
  : "${CLAUDE_SETUP_TOKEN:?export CLAUDE_SETUP_TOKEN (the output of claude setup-token, on the account the seats use)}"
  local code="${WEB5_SEAT_CODE:-$(openssl rand -base64 18 | tr -d '/+=')}"
  put_secret claude-oauth-token "$CLAUDE_SETUP_TOKEN"
  put_secret arena-seat-code "$code"
  [ -n "${WEB5_SEAT_CODE:-}" ] || echo "researcher code (Secret Manager arena-seat-code): $code"
  echo "next: deploy, then codex-login"
}
# GitHub login's OAuth app secret (arena-github-client-secret), Google login's client (arena-google-client-id,
# arena-google-client-secret) and the registered models' key-encryption secret
# (arena-model-key-secret): the value from stdin, so it is never on a command line or in the shell history; up.sh puts
# them in the VM's .env at the next deploy. The key-encryption secret is made once: a new value makes every stored
# API key unreadable (arena/registered.py), so it is refused while one exists.
secret() {
  : "${1:?name the secret: arena-github-client-secret, arena-google-client-id, arena-google-client-secret or arena-model-key-secret}"
  if [ "$1" = arena-model-key-secret ] && g secrets versions access latest --secret "$1" >/dev/null 2>&1; then
    echo "arena-model-key-secret already has a value; a new one would make the stored API keys unreadable" >&2; exit 1
  fi
  local v; v="$(cat)"
  [ -n "$v" ] || { echo "nothing on stdin" >&2; exit 1; }
  put_secret "$1" "$v"
  echo "stored $1 (next: deploy)"
}
# The VM to MACHINE (default e2-medium): stop, change, start. Games in play are cut (queued evaluation requests resume
# when the app starts again); the containers come back on their own.
resize() {
  g compute instances stop "$VM" --zone "$ZONE"
  g compute instances set-machine-type "$VM" --zone "$ZONE" --machine-type "$MACHINE"
  g compute instances start "$VM" --zone "$ZONE"
  g compute instances describe "$VM" --zone "$ZONE" --format 'value(machineType.basename(),status)'
}
codex_login() {
  g compute ssh "$VM" --ssh-key-file "$SSH_KEY" --zone "$ZONE" --command \
    "cd /opt/arena && sudo docker compose exec app codex login --device-auth" -- -t
}
# A worker (arena/worker.py, image web/deploy/worker): another computer that answers this server's model calls; the
# server keeps every game and falls back to its own calls when the worker is gone. By default the lab desktop's WSL over
# ssh (LAB): the code goes as `git archive HEAD` (no checkout there), the secrets on stdin into ~/arena-worker/env
# (mode 600): the worker token (Secret Manager arena-worker-token, made here once; up.sh gives it to the server at the
# next deploy), the Ollama key and the Claude setup token the server uses. Codex logs in on its own (worker-codex-login).
LAB="${LAB:-DSlab-desktop}"; WORKER_NAME="${WORKER_NAME:-dslab-desktop}"
WORKER_SLOTS="${WORKER_SLOTS:-12}"; WORKER_GAMES="${WORKER_GAMES:-3}"   # calls at once; games it adds to the server's limits
lab() { command ssh "$LAB" "wsl -e bash -lc \"$1\""; }
worker() {
  g secrets describe arena-worker-token >/dev/null 2>&1 || put_secret arena-worker-token "$(openssl rand -hex 24)"
  git archive --format=tar HEAD squid arena web/deploy/worker | lab "mkdir -p ~/arena-worker && cat > ~/arena-worker/src.tar"
  {
    printf 'WEB5_SERVER=https://%s\nWEB5_WORKER_NAME=%s\nWEB5_WORKER_SLOTS=%s\nWEB5_WORKER_GAMES=%s\n' \
      "$(host)" "$WORKER_NAME" "$WORKER_SLOTS" "$WORKER_GAMES"
    for pair in "WEB5_WORKER_TOKEN arena-worker-token" "OLLAMA_API_KEY ollama-api-key" "SQUID5_CLAUDE_OAUTH_TOKEN claude-oauth-token"; do
      set -- $pair
      printf '%s=%s\n' "$1" "$(g secrets versions access latest --secret "$2")"
    done
  } | lab "umask 077 && cat > ~/arena-worker/env"
  lab "cd ~/arena-worker && tar -xf src.tar web/deploy/worker/up.sh && bash web/deploy/worker/up.sh $(git rev-parse --short HEAD)"
}
worker_codex_login() {  # prints a device code to open in a browser on the account the server's codex uses
  lab "docker exec arena-worker codex login --device-auth && docker restart arena-worker"
}
worker_logs() { lab "docker ps -a --filter name=arena-worker --format '{{.Status}}'; docker logs --tail 30 arena-worker"; }
worker_remove() {  # nothing of the worker is left there; the server runs every call itself again
  lab "docker rm -f arena-worker; docker images -q arena-worker | sort -u | xargs -r docker rmi -f; rm -rf ~/arena-worker"
}
url() { echo "https://$(host)"; }
ssh() { g compute ssh "$VM" --ssh-key-file "$SSH_KEY" --zone "$ZONE"; }

cmd="${1:-deploy}"; "${cmd//-/_}" "${@:2}"
