"""The ladder's conditions as crafted agents of an account on the site, and a finished condition's 44 games as that agent's
evaluation: what a request there would have left (arena/evaluations.py), played here under the same rules and peers.

Usage: python experiments/crafted_ladder/tools/submit.py pack <run folder> <out folder>    # here
       python submit.py add <out folder> <GitHub login>                                    # in the site's app container

``pack`` writes agents.json (AGENTS with their instructions) and, for each condition with all its games, their records as a
request writes them: the instructions are taken out of the events, since the site shows a crafted agent's to its Owner only.
``add`` makes the agents the account does not have yet and, for one with games and no finished evaluation, the run dirs under
the runs root, one ``evaluations`` row (done) and its games. The times are the games' own. meta.json ``played_by`` says where
they were played. Nothing is called and nothing already there is changed, so it can be run again.
"""
import json
import os
import shutil
import sys
import time
from calendar import timegm
from pathlib import Path

import yaml

FROM = "experiments/crafted_ladder"
# the evaluated model, as the run folder's name has it (make_configs.base) -> its base seat (arena.settings.CRAFT_SEATS) and its agents
SEATS = {"luna": "public_luna", "astra": "astra_high"}
AGENTS = {"luna": {"to_action": "Luna 공존 1–6층 (전체)", "to_priority": "Luna 공존 1–4층 (우선순위까지)", "intent": "Luna 공존 1층 (의도만)", "action_only": "Luna 공존 5–6층 (행동만)"},
          "astra": {"intent": "Astra 공존 1층 (의도만)"}}


def pack(folder: Path, out: Path) -> None:
    from make_configs import CONDITIONS, ROOT
    from publish import finished, no_local_path

    sys.path.insert(0, str(ROOT))
    from arena import control, crafted
    from experiments import crafted_ladder

    agents, who = [], folder.name.split("_")[2]
    for cond, name in AGENTS[who].items():
        text, prefix = crafted_ladder.text(CONDITIONS[cond]), f"squid5_crafted_ladder_{cond}_"
        found = finished(folder / "runs", prefix) if list((folder / "runs").glob(prefix + "*")) else {}
        for n, g in enumerate(control.GAMES if found else ()):
            src, d = found[g["layout"]], out / cond / f"{n:02d}"
            shutil.copytree(src, d)
            ended = (src / "events.jsonl").stat().st_mtime
            events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
            start = events[0]
            if start["instructions"]["text"] != text or start["seats"][start["settings"]["evaluated_seat"]] != crafted.config(SEATS[who]).model:
                sys.exit(f"{src}: played with other instructions or by another model")
            (d / "events.jsonl").write_text("".join(json.dumps({k: v for k, v in e.items() if k not in ("instructions", "layers")}, ensure_ascii=False).replace(str(Path.home()), "~") + "\n" for e in events))  # a call that failed holds its command
            meta = json.loads((d / "meta.json").read_text())
            meta["settings"].pop("layers")
            began = timegm(time.strptime(src.name[:13], "%Y%m%d_%H%M"))  # a run dir's name is its start in UTC
            (d / "meta.json").write_text(json.dumps({"settings": meta["settings"], "began": began, "ended": ended}))
            c = yaml.safe_load((d / "config.yaml").read_text())
            (d / "config.yaml").write_text(yaml.safe_dump({"game": {k: v for k, v in c["instructed_game"].items() if k not in ("seats", "lang", "layers")}, "cells": c["cells"]}))
            if text in (d / "events.jsonl").read_text() or json.dumps(text)[1:-1] in (d / "events.jsonl").read_text():
                sys.exit(f"{d}: the instructions are still in the record")
            no_local_path(d)
        agents.append({"condition": cond, "name": name, "seat": SEATS[who], "instructions": text, "games": len(found)})
    (out / "agents.json").write_text(json.dumps(agents, ensure_ascii=False, indent=1))


def add(packed: Path, login: str, store, runs_root: Path, clock=time.time) -> list[dict]:
    from arena import accounts, control, evaluations, lineups, settings
    from arena.registered import RegisteredModels
    from web.server.runs import load_compare

    describe, registered, kind = load_compare().seat, RegisteredModels(store, clock), settings.CONTROL
    with store.lock:
        row = store.execute("SELECT id FROM accounts WHERE github_login = ? AND deleted = 0", (login,), accounts.SCHEMA).fetchone()
    if not row:
        sys.exit(f"no account {login}")
    owner, out = row[0], []
    for a in json.loads((packed / "agents.json").read_text()):
        crafted = {"seat": a["seat"], "instructions": a["instructions"]}
        have = next((m for m in registered.owned(owner) if m["name"] == a["name"] and m.get("crafted") == crafted), None)
        mid = (have or registered.craft(owner, {**crafted, "name": a["name"], "consent": True}))["id"]
        done = {"agent": mid, "name": a["name"], "made": not have, "games": 0}
        out.append(done)

        def ask(sql: str, params: tuple):
            with store.lock:
                return store.execute(sql, params, evaluations.SCHEMA).fetchone() if sql.startswith("SELECT") else store.execute(sql, params, evaluations.SCHEMA)

        if not a["games"] or ask("SELECT id FROM evaluations WHERE model_id = ? AND lineup = ?", (mid, kind)):
            continue
        dirs = [packed / a["condition"] / f"{n:02d}" for n in range(len(control.GAMES))]
        times = [json.loads((d / "meta.json").read_text()) for d in dirs]
        first, last = min(t["began"] for t in times), max(t["ended"] for t in times)
        ask("INSERT INTO evaluations (owner_id, model_id, lineup, state, reason, settings, requested_at, started_at, finished_at) "
            "VALUES (?, ?, ?, 'done', '', '', ?, ?, ?)", (owner, mid, kind, first, first, last))
        rid = ask("SELECT MAX(id) FROM evaluations WHERE model_id = ?", (mid,))[0]
        model, key, folder = registered.public(mid), lineups.key(kind, mid), lineups.folder(kind, mid)
        for n, (g, d, t) in enumerate(zip(control.GAMES, dirs, times)):
            to = runs_root / settings.EXPERIMENT / folder / (time.strftime("%Y%m%d_%H%M%S", time.gmtime(t["began"])) + f"_s{g['seed']}")
            shutil.copytree(d, to)
            views = lineups.lineup(kind, model, describe)
            start = json.loads((to / "events.jsonl").open().readline())
            (to / "meta.json").write_text(json.dumps(
                {"model": key, "mode": "game", "settings": t["settings"], "lineup": views,
                 "seats": {x: views[0] if x == g["seat"] else describe(m) for x, m in start["seats"].items()}, "lineup_kind": kind,
                 "registered_model": mid, "request": rid, "game": n + 1, "seed": g["seed"], "played_by": FROM}, ensure_ascii=False))
            c = yaml.safe_load((to / "config.yaml").read_text())
            (to / "config.yaml").write_text(yaml.safe_dump(
                {"name": f"squid5_{settings.EXPERIMENT}_{folder}", "mode": "game", "model": {"kind": "registered", "model": key}, "reps": 1,
                 "seed0": g["seed"], "workers": 1, "game": c["game"], "cells": c["cells"]}, sort_keys=False, allow_unicode=True))
            for f in to.iterdir():  # a fresh time would show the game as in play
                os.utime(f, (t["ended"], t["ended"]))
            ask("INSERT INTO evaluation_games (request_id, game, seed, state, run_dir, started_at, finished_at) VALUES (?, ?, ?, 'done', ?, ?, ?)",
                (rid, n, g["seed"], str(to), t["began"], t["ended"]))
            done["games"] += 1
    return out


if __name__ == "__main__":
    if sys.argv[1] == "pack":
        pack(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    else:
        sys.path.insert(0, os.getcwd())
        from web.server.store import Store
        for line in add(Path(sys.argv[2]), sys.argv[3], Store(), Path(os.environ["WEB5_RUNS_ROOT"])):
            print(line)
