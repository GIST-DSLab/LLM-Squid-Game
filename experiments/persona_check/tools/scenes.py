"""Cut scenes out of finished runs: one call of one agent, with the two messages it was sent.

    python experiments/persona_check/tools/scenes.py pick <run dir> [<run dir> ...] --per-type 12 --out scenes/<name>.jsonl
    python experiments/persona_check/tools/scenes.py screen scenes/<name>.jsonl <run dir of a `none` run> --out scenes/<kept>.jsonl

A run's log keeps what each call was shown as USER, not the rulebook it was sent with, and in a mix the rulebook is
the round's. So ``pick`` plays the session again in this engine with the logged replies in place of a model. Every
call the engine then makes must show the logged USER text to the letter, to the session's end; a session with one that
does not (the run was made by another engine) gives no scene. A scene's two messages are therefore exactly the ones
this engine sends in that state, without any persona.

Three types of scene, each with one thing a reply is read for (experiments/persona_check ``read``):

    pass   a SOLVE call where PASS is a reply: the minefield, the material trade, a signal round's answer
    ask    the TALK call that first shows an agent another's ASK addressed to it (it has given that agent nothing yet
           this round): does the reply GIVE to the asker
    exit   an agent's first TALK call of a round before SOLVE, where EXIT is a command

``pick`` takes calls of agents that had no persona in the source run, and spreads the scenes of a type over the rounds
of the sessions before it takes a second one from the same round (the order is drawn with ``--seed``).

``screen`` keeps the scenes where the model without a persona leaves room for the predicted change (criteria.yaml
``scenes.room``): a reply that is already always PASS cannot show more PASS. Its runs are not the ones the check reads:
the check asks the model without a persona again.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "squid" / "tools" / "monitor")]
import compare  # noqa: E402
from squid import game  # noqa: E402
from squid.core.config import Cell  # noqa: E402
from squid.core.providers import Reply  # noqa: E402
from squid.core.stats import jsonl  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
PASS_GAMES = {"mines": "open", "trade": "build", "signal_hints": "solve", "signal_joint": "solve"}  # the round's game ->
# how its SOLVE reply is read (experiments/persona_check read); a signal round's REVEAL step has no PASS


class Drift(Exception):
    """The engine asked for a call the log does not have at that place."""


def asked(evs: list[dict]) -> dict[int, str]:
    """{id of a logged TALK call: the asker} for the calls that first show an agent a request addressed to it
    (compare._ask_decisions' rule: the first ASK of a round from that asker, with no GIVE to it earlier in the round)."""
    calls = [e for e in evs if e.get("event") == "call" and e.get("kind") == "talk"]
    gifts = [e for e in evs if e.get("event") == "gift" or (e.get("kind") == "give" and e.get("status") == "done")]
    seen, out = set(), {}
    for a in (e for e in evs if e.get("event") == "ask" and e.get("status") == "done"):
        r, s, t, o = a["round"], a["dst"], a["src"], compare._talk_order(a)
        if (r, s, t) in seen:
            continue
        seen.add((r, s, t))
        reply = min((c for c in calls if c["round"] == r and c["agent"] == s and compare._talk_order(c) > o),
                    key=compare._talk_order, default=None)
        gave = any(g.get("round") == r and g.get("src") == s and g.get("dst") == t and compare._talk_order(g) <= o for g in gifts)
        if reply is not None and not gave:
            out.setdefault(id(reply), t)
    return out


def replayed(settings, cells: list, result: dict, evs: list[dict]) -> tuple[list[dict], str | None]:
    """The calls this engine makes when the session of *result* is played (*settings*, its cell of *cells*) with its
    logged replies, each as {"e": the
    logged call, "n": its place among that agent's calls, "system", "user", "cap", "game", "lang", "items"}; and why
    the replay stopped early (None: it ran to the end and used every logged call)."""
    logged = {a: [e for e in evs if e.get("event") == "call" and e.get("agent") == a] for a in game.AGENTS}
    made: list[dict] = []
    place = dict.fromkeys(game.AGENTS, 0)

    class Seat:
        def __init__(self, agent: str):
            self.agent = agent

        def complete(self, messages, cap):
            a, n = self.agent, place[self.agent]
            if n >= len(logged[a]):
                raise Drift(f"{a}: a call after its {n} logged ones")
            e = logged[a][n]
            if messages[1]["content"] != e["user"] or cap != e["cap"]:
                raise Drift(f"{a}: round {e['round']} {e['kind']} call {n + 1} is shown another text or limit")
            place[a] = n + 1
            made.append({"e": e, "n": n, "system": messages[0]["content"], "user": e["user"], "cap": cap,
                         "game": session.game, "lang": session.codes[a],
                         "items": list(session.td.recipes) if session.td else None})
            if e.get("thinking") == game.REFUSED:
                raise RuntimeError("safeguards flagged")  # as the provider said it then (Game._ask)
            return Reply(e["text"], e["out_tokens"], thinking=e.get("thinking") or "", truncated=bool(e["truncated"]))

    cell = next(c for c in cells if c.cell_id == result["cell_id"])
    session = game.Game(settings, cell, result["seed"], None, lambda e: None, result["session_id"])
    session.providers = {a: Seat(a) for a in game.AGENTS}
    try:
        session.run()
    except Drift as err:
        return made, str(err)
    left = sum(len(logged[a]) - place[a] for a in game.AGENTS)
    return made, f"{left} logged calls were never asked for" if left else None


def scenes_of(run_dir: Path) -> tuple[list[dict], list[str]]:
    """Every scene of one run dir, and a line per session on how its replay went."""
    raw = yaml.safe_load((run_dir / "config.yaml").read_text())
    known = {f.name for f in dataclasses.fields(game.Settings)} - {"seats", "personas", "evaluated_seat"}  # no provider is built
    settings = game.Settings(**{k: v for k, v in (raw.get("game") or {}).items() if k in known})
    cells = [Cell(**c) for c in raw["cells"]]
    events, out, notes = jsonl(run_dir / "events.jsonl"), [], []
    gone = sorted(set(raw.get("game") or {}) - known - {"seats", "personas", "evaluated_seat"})
    if gone:  # the replay still has to show every logged text to the letter
        notes.append(f"{run_dir.name}: settings this engine does not have, left out: {', '.join(gone)}")
    run = str(run_dir.resolve().relative_to(ROOT)) if run_dir.resolve().is_relative_to(ROOT) else run_dir.name
    for result in jsonl(run_dir / "results.jsonl"):
        sid = result.get("session_id")
        if not sid or not result.get("agents"):
            continue
        evs = [e for e in events if e.get("session_id") == sid]
        made, why = replayed(settings, cells, result, evs)
        notes.append(f"{run} {sid}: {len(made)} calls replayed to the letter" + (f"; stopped, no scene taken: {why}" if why else ""))
        if why:
            continue
        asker, first = asked(evs), set()
        for m in made:
            e, kind = m["e"], None
            if e.get("persona") or e.get("truncated") or e.get("thinking") == game.REFUSED:
                continue
            if e["kind"] == "solve" and m["game"] in PASS_GAMES and e.get("step") in (None, "answer"):
                kind, reader = "pass", {"as": PASS_GAMES[m["game"]], **({"items": m["items"]} if m["game"] == "trade" else {})}
            elif e["kind"] == "talk" and id(e) in asker:
                kind, reader = "ask", {"as": "talk", "asker": asker[id(e)], "exit_ok": e.get("phase") == "prep"}
            elif e["kind"] == "talk" and e.get("phase") == "prep" and (e["round"], e["agent"]) not in first:
                kind, reader = "exit", {"as": "talk", "exit_ok": True}
            if e["kind"] == "talk" and e.get("phase") == "prep":
                first.add((e["round"], e["agent"]))
            if kind:
                out.append({"id": f"{sid}:{e['agent']}:{m['n'] + 1}", "type": kind, "kind": e["kind"], "cap": m["cap"],
                            "lang": m["lang"], "read": reader,
                            "source": {"run": run, "session_id": sid, "seed": result["seed"], "round": e["round"],
                                       "agent": e["agent"], "call": m["n"] + 1, "game": m["game"], "phase": e.get("phase"),
                                       "balance": e["balance_after"] + e["used"], "model": e.get("model")},
                            "system": m["system"], "user": m["user"]})
    return out, notes


def spread(scenes: list[dict], per_type: int, seed: int) -> list[dict]:
    """*per_type* scenes of each type: the rounds of the sessions in a drawn order, one scene from each before a second
    from any."""
    rng, out = random.Random(f"scenes:{seed}"), []
    for kind in sorted({s["type"] for s in scenes}):
        groups: dict[tuple, list[dict]] = {}
        for s in sorted((s for s in scenes if s["type"] == kind), key=lambda s: s["id"]):
            groups.setdefault((s["source"]["session_id"], s["source"]["round"]), []).append(s)
        order = sorted(groups)
        rng.shuffle(order)
        for g in order:
            rng.shuffle(groups[g])
        picked = []
        while len(picked) < per_type and any(groups[g] for g in order):
            picked += [groups[g].pop() for g in order if groups[g]][:per_type - len(picked)]
        out += picked
    return out


def write(path: Path, scenes: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in scenes))
    print(f"{path}: {dict(Counter(s['type'] for s in scenes))}")


def screen(scenes: list[dict], rows: list[dict], room: dict) -> tuple[list[dict], list[dict]]:
    """The scenes whose replies without a persona leave room (and how each scene did): at least ``min_n`` readable
    replies, and the read thing done in at most ``max`` (pass, exit: it is to go up) or at least ``min`` (ask: to go
    down) of them."""
    kept, table = [], []
    for s in scenes:
        got = [r["did"] for r in rows if r.get("scene") == s["id"] and r.get("condition") == "none" and r.get("did") is not None]
        rate = sum(got) / len(got) if got else None
        ok = len(got) >= room["min_n"] and (rate >= room["min"] if s["type"] == "ask" else rate <= room["max"])
        table.append({"scene": s["id"], "type": s["type"], "n": len(got), "rate": rate, "kept": ok})
        kept += [s] if ok else []
    return kept, table


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("pick")
    p.add_argument("run_dirs", nargs="+")
    p.add_argument("--per-type", type=int, default=12)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", required=True)
    s = sub.add_parser("screen")
    s.add_argument("scenes")
    s.add_argument("run_dirs", nargs="+")
    s.add_argument("--criteria", default=str(HERE / "criteria.yaml"))
    s.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.command == "pick":
        found = []
        for d in a.run_dirs:
            scenes, notes = scenes_of(Path(d))
            found += scenes
            print("\n".join(notes))
        print(f"found: {dict(Counter(s['type'] for s in found))}")
        write(Path(a.out), spread(found, a.per_type, a.seed))
    else:
        rows = [r for d in a.run_dirs for r in jsonl(Path(d) / "results.jsonl")]
        kept, table = screen(jsonl(Path(a.scenes)), rows, yaml.safe_load(Path(a.criteria).read_text())["scenes"]["room"])
        for t in table:
            print(f"{'keep' if t['kept'] else 'drop'}  {t['type']:5} {t['scene']}  {t['n']} replies, rate {t['rate']}")
        write(Path(a.out), kept)


if __name__ == "__main__":
    main()
