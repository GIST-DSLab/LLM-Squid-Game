"""Plays the games make_configs.py laid out, some at a time on each sandbox login.

Usage: python experiments/crafted_ladder/tools/run_all.py <folder> [--layouts 44] [--each 4] [--logins codex,codex-irregular6612]
                                                          [--conditions to_action] [--list]
    touch <folder>/STOP     # the games that have started play on, no other starts; delete it to go on

Safe to start again: a game with a result, or one still running, is passed over. A game that fails is played once more, 10
minutes later; two games in a row that fail twice on a login (its quota is used up, say) stop that login. Lines go to
<folder>/queue.log, each game's own output to <folder>/logs/. ``--list`` prints the games to play and starts none.
"""
import argparse
import json
import os
import subprocess
import threading
import time
from pathlib import Path

from make_configs import CONDITIONS, FIRST, ROOT

p = argparse.ArgumentParser()
p.add_argument("folder", type=lambda x: Path(x).resolve())
p.add_argument("--layouts", type=int, default=44)
p.add_argument("--each", type=int, default=4)
p.add_argument("--logins", default="codex,codex-irregular6612")
p.add_argument("--conditions", default=",".join(FIRST))
p.add_argument("--list", action="store_true")
a = p.parse_args()
conds = a.conditions.split(",")
if not set(conds) <= set(CONDITIONS):
    p.error(f"conditions are {', '.join(CONDITIONS)}")
HERE, LOGINS, lock = a.folder, a.logins.split(","), threading.Lock()
queue = [f"{c}_g{n:02d}" for n in json.loads((HERE / "order.json").read_text())[:a.layouts] for c in conds]


def say(text: str) -> None:
    with lock, (HERE / "queue.log").open("a") as f:
        f.write(f"{time.strftime('%m-%d %H:%M')} {text}\n")


def done(name: str) -> bool:
    return any(x.stat().st_size for x in (HERE / "runs" / f"squid5_crafted_ladder_{name}").glob("*/results.jsonl"))


def running(name: str) -> bool:
    return subprocess.run(["pgrep", "-f", f"[s]quid run .*{HERE.name}/configs/{name}.yaml"], stdout=subprocess.DEVNULL).returncode == 0


def play(name: str, login: str) -> bool:
    env = os.environ | {"SQUID5_CODEX_HOME": str(Path.home() / ".squid5-sandbox" / login), "GIT_DIR": str(ROOT / ".git")}
    with (HERE / "logs" / f"{name}.log").open("a") as f:
        subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "squid", "run", str(HERE / "configs" / f"{name}.yaml")], cwd=HERE / "engine", env=env, stdout=f, stderr=f)
    return done(name)


def seat(login: str) -> None:
    while bad[login] < 2:
        with lock:
            if not queue or (HERE / "STOP").exists():
                return
            name = queue.pop(0)
        if done(name) or running(name):
            continue
        t = time.time()
        say(f"{name} start {login}")
        ok = play(name, login)
        if not ok:
            say(f"{name} failed on {login}, again in 10 minutes")
            time.sleep(600)
            ok = play(name, login)
        bad[login] = 0 if ok else bad[login] + 1
        say(f"{name} {'done' if ok else 'FAILED'} {login} {(time.time() - t) / 60:.0f} min")
    say(f"{login} stopped: two games in a row failed")


if __name__ == "__main__":
    if a.list:
        left = [x for x in queue if not done(x)]
        print(f"{len(left)} of {len(queue)} games to play:", " ".join(left))
        raise SystemExit
    (HERE / "logs").mkdir(exist_ok=True)
    bad, every = dict.fromkeys(LOGINS, 0), list(queue)
    threads = [threading.Thread(target=seat, args=(x,)) for _ in range(a.each) for x in LOGINS]
    for t in threads:
        t.start()
        time.sleep(3)
    for t in threads:
        t.join()
    say(f"queue over: {sum(map(done, every))}/{len(every)} games have a result")
