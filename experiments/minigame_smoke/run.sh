#!/usr/bin/env bash
# Play the five mini games once each (Luna seats, one round), all five at once; one log per game under result/<KST date>/minigame_smoke/logs.
set -u
cd "$(git rev-parse --show-toplevel)"
PY="${PY:-$HOME/.venvs/squid-game/bin/python}"
LOGS="result/$(TZ=Asia/Seoul date +%F)/minigame_smoke/logs"
mkdir -p "$LOGS"
for cfg in experiments/minigame_smoke/configs/*.yaml; do
  name="$(basename "$cfg" .yaml)"
  "$PY" -m squid run "$cfg" > "$LOGS/$name.log" 2>&1 &
done
wait
for f in "$LOGS"/*.log; do echo "== $(basename "$f")"; tail -3 "$f"; done
