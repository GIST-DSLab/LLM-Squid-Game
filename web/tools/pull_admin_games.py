"""Copy the site admins' games from the live server to this computer, so their level and best scores read the same here.

    python web/tools/pull_admin_games.py

The admins are web/deploy/vm/compose.yaml's WEB5_ADMINS (GitHub ids). Reads the live server and changes nothing there.
Copies the run dirs with one of them in a seat that are not here yet (never one still in play) to the local runs root,
and adds their accounts, under the live ids, and what they were merged into, to the local database. Needs gcloud logged in
and the deploy's SSH key (web/deploy/vm/deploy.sh). Run it again after new games on the site.
"""

from __future__ import annotations

import io
import json
import re
import sqlite3
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from web.server.humans import LEGACY  # noqa: E402
from web.server.runs import default_runs_root  # noqa: E402
from web.server.store import Store  # noqa: E402

API = "https://34-22-73-222.sslip.io"
ADMINS = re.search(r'WEB5_ADMINS: "([\d,]+)"', (REPO / "web/deploy/vm/compose.yaml").read_text()).group(1)
OLD = {run: who for (run, _), who in LEGACY.items() if isinstance(who, int)}  # games whose record names no account
SSH = ["gcloud", "--account", "sundonglab@gmail.com", "--project", "llm-squid-arena", "compute", "ssh", "arena-vm",
       "--zone", "asia-northeast3-a", "--ssh-key-file", str(Path.home() / ".ssh/arena_gce"), "--command"]
LIST = f"""sudo python3 - <<'P'
import json, pathlib, sqlite3
c = sqlite3.connect('file:/opt/arena/data/arena.db?mode=ro', uri=True)
rows = c.execute("SELECT id, github_id, github_login, github_created_at, joined_at, deleted FROM accounts WHERE github_id IN ({ADMINS})").fetchall()
ids = {{r[0] for r in rows}}
merged = [m for m in c.execute("SELECT from_id, into_id FROM account_merged") if ids & set(m)]
ids |= {{x for m in merged for x in m}}
old, games = {OLD}, []
for f in sorted(pathlib.Path('/opt/arena/data/runs').glob('*/meta.json')):
    seats = (json.loads(f.read_text()).get('seats') or {{}}).values()
    if old.get(f.parent.name) in ids or any(s.get('kind') == 'human' and s.get('account') in ids for s in seats): games.append(f.parent.name)
print(json.dumps([rows, merged, games]))
P"""


def main() -> None:
    playing = {r["code"] for r in json.load(urllib.request.urlopen(f"{API}/api/rooms", timeout=20)) if r["status"] != "finished"}
    out = subprocess.run([*SSH, LIST], capture_output=True, text=True, check=True).stdout
    accounts, merged, games = json.loads(out.splitlines()[-1])
    root = default_runs_root()
    new = [g for g in games if not (root / g).exists() and g.rsplit("_", 1)[-1] not in playing]
    if new:
        tar = subprocess.run([*SSH, f"sudo tar -C /opt/arena/data/runs -cf - {' '.join(new)}"], capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(tar)) as t:
            t.extractall(root, filter="data")
    db = sqlite3.connect(Store().path)
    here = dict(db.execute("SELECT github_id, id FROM accounts"))
    for r in accounts:
        if here.get(r[1], r[0]) != r[0]:
            raise SystemExit(f"{r[2]} has another id here ({here[r[1]]}, live {r[0]}): its games would go to someone else")
    db.executemany("INSERT OR IGNORE INTO accounts (id, github_id, github_login, github_created_at, joined_at, deleted) VALUES (?, ?, ?, ?, ?, ?)", accounts)
    db.executemany("INSERT OR IGNORE INTO account_merged (from_id, into_id) VALUES (?, ?)", merged)
    db.commit()
    print(f"{len(new)} new games of {len(games)}; accounts {', '.join(r[2] for r in accounts)}")


if __name__ == "__main__":
    main()
