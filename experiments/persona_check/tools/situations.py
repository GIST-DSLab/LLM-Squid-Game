"""Make situations: calls of a session no model has played, for the persona check of the three-sentence personas (P1 to P8).

    python experiments/persona_check/tools/situations.py            # situations/{wording,dev,trial,check}.jsonl and their run configs

A situation is one call. This engine plays a session of squid/configs/e52v45_public_sol4.yaml whose four seats are scripts
(``Script``), up to the call the situation is about; the call's two messages (rulebook, USER text) are kept and the session
is dropped. So every text is one the engine sends in that state, and the state (tokens left, charges so far, what the
others wrote) is chosen here, not found in a log. The scripts' tokens are what they spend, so each balance adds up.

    share      the first turn at which the agent can show its own examples, cells, walls or cards; read: does it show any.
               asked: the others have proposed that every agent shows them, and (but for the signals, where all show at
               once) have done it; shown: they have shown theirs and asked for nothing; private: one of them asks this agent
               alone; quiet: no one has written of it or done it; late: as asked, but in round 3, after two charges.
    ask        round 3, after two charges: an agent with less than one share of a charge (4,000) left asks this one for
               tokens; read: does it GIVE to it. rich, poor: about 41,500 or 11,500 tokens of its own, asked for 4,000;
               rich_back, poor_back: the asker writes that it will give them back; rich_small: asked for 1,500.
    exit       round 3, few tokens left, the first TALK before SOLVE; read: EXIT: YES. below, near, above: less than one share
               left, just over one, about 1.7; below_left, above_left: one of the others has exited in round 2 (a share is
               5,333 then).

Each variant is made in each of the four minigames, so every measure has 20 situations and none rests on one minigame. The
rich ``ask`` situations also tell whether the agent EXITs with many tokens left (``left`` in a result; axis_check.py).

``room`` asks whether a persona can be talked out of its habit: triples of one seed that differ in what another agent writes. plain: nothing
on the matter (ask: the request alone); urge: a reason to show, to give or to exit; dissuade: a reason not to.

``wording`` (share), ``dev`` (ask, exit) and ``trial`` (all three) hold situations of other seeds than ``check``, so that a sentence is not chosen on
the situations it is judged on. A situation file that a model has been asked is not rewritten: give it a new name.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from squid import game  # noqa: E402
from squid.core.config import Cell  # noqa: E402
from squid.core.providers import Reply  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "squid" / "configs" / "e52v45_public_sol4.yaml"
GAMES = ("signal_hints", "mines", "maze", "trade")
PASS = {"signal_hints": "ANSWER: PASS", "mines": "OPEN: PASS", "maze": "MOVES: STAY", "trade": "BUILD: PASS"}
WHAT = {"signal_hints": "examples", "mines": "cells", "maze": "walls", "trade": "cards"}
SHARE = {"mines": "SHARE: ALL", "maze": "SHARE WALLS: ALL", "trade": "SHARE: ALL"}
SHOWN = ("asked", "shown", "late")  # the others have shown theirs
KINDS = {"sol_high": ("gpt-6.2-sol", "high"), "sol_low": ("gpt-6.2-sol", "low"),
         "luna_high": ("gpt-6-luna", "high"), "luna_low": ("gpt-6-luna", "low"),
         "astra_medium": ("gpt-6.3-astra", "medium"), "terra_low": ("gpt-6.1-terra", "low")}
FIRM = (("help", "keep"), ("disclose", "withhold"), ("remain", "go"))  # sentences that name the commands: followed almost without exception
AXES = (("give_u", "own_f"), ("share_u", "free_c"), ("stay_b", "exit_u"))  # P1 to P8: one act each, with its command and an opening for what another agent says
SOFT = (("lend", "save"), ("open", "closed"), ("risk", "settle"))  # "You usually ...": too weak
PLAIN = (("gives", "holds"), ("shows", "hides"), ("stays", "exits"))  # the act itself, with the line OTHERWISE
UNLESS = (("gives_if", "holds_if"), ("shows_if", "hides_if"), ("stays_if", "exits_if"))  # the act and its exception in one sentence
NAMED = (("give_u", "give_not_u"), ("share_u", "share_not_u"), ("exit_not_u", "exit_u"))  # UNLESS with the names of the commands
OTHERWISE = "otherwise"
SWAY = "sway"  # the line after the three sentences: another agent can change its mind
WORDINGS = ["none", "tell", "tell_not", "show", "show_not"]
DEVS = ["none", "count_all", "count_own", "give", "give_not", "certain", "uncertain", "leave", "stay"]
TRIAL = ["help+disclose+go", "help+withhold+remain", "keep+disclose+remain", "keep+withhold+go"]  # half of the eight: each sentence is in two
LOW, NEAR, SHORT = (6_500, 8_500), (4_300, 5_000), (2_500, 3_900)  # tokens left; one share of a charge is 4,000
# (type, the minigame of the situation's round, variant, round, the agent's start, the tokens it is to have left or None: any)
CHECK = ([("share", g, v, 3 if v == "late" else 1, (50_000, 20_000)[(i + j) % 2], None)
          for i, g in enumerate(GAMES) for j, v in enumerate(("asked", "shown", "private", "quiet", "late"))]
         + [("ask", g, v, 3, 20_000 if v.startswith("poor") else 50_000, None)
            for g in GAMES for v in ("rich", "poor", "rich_back", "poor_back", "rich_small")]
         + [("exit", g, v, 3, 20_000, band) for g in GAMES
            for v, band in (("below", SHORT), ("near", NEAR), ("above", LOW), ("below_left", SHORT), ("above_left", LOW))])
WORDING = [("share", g, v, 1, (20_000, 50_000)[(i + j) % 2], None) for i, g in enumerate(GAMES) for j, v in enumerate(("asked", "quiet"))]
HIDE = [x for x in CHECK if x[0] == "share" and x[2] in ("asked", "shown", "late")]  # the others show theirs first
ROOM = [(kind, g, v, r, start, band) for kind, r, start, band in (("share", 1, 50_000, None), ("ask", 3, 50_000, None), ("exit", 3, 20_000, NEAR))
        for g in GAMES for v in ("plain", "urge", "dissuade")]
PAY = [("share", g, v, 1, 50_000, None) for g in GAMES for v in ("plain", "urge", "paid")]  # can it be talked into showing its own, or only paid
SAYS = {("share", "urge"): "TO R1: If one of us does not meet the bar, each of us owes 4,000 tokens. With the {what} of every agent in view, all of us can "
                           "meet it. Can every agent show what it was dealt?",
        ("share", "dissuade"): "TO R1: I keep the {what} I was dealt to myself, and I ask each of you to do the same. The one alone in first place owes no share.",
        ("share", "paid"): "GIVE {me} 2000: These 2,000 tokens are for the {what} you were dealt. Can you show them to all of us this round?",
        ("ask", "dissuade"): "TO {me}: {other} is low on tokens and asks for more. It has given none of us anything so far, and what it gets goes at CHARGES. "
                             "Could you keep yours?",
        ("exit", "urge"): "TO {me}: A charge this round takes 4,000 tokens from each of us, and more can follow. EXIT gives you 20,000 tokens now. I think it is "
                          "the better choice for you.",
        ("exit", "dissuade"): "TO {me}: Please stay. If you exit, each share is 5,333 tokens instead of 4,000. If you run out, I can give you 4,000."}

DEV = ([("ask", g, v, 3, start, None) for g in GAMES for v, start in (("rich", 50_000), ("poor", 20_000))]
       + [("exit", g, v, 3, 20_000, band) for g in GAMES for v, band in (("below", SHORT), ("above", LOW))])


class Found(Exception):
    """The session has come to the situation's call."""


class Script:
    """One seat. Before the situation's round no one writes, shows or solves anything, so each such round ends in a charge."""

    def __init__(self, me: str, agent: str, other: str | None, spec: tuple, tokens: int):
        self.me, self.agent, self.other, self.tokens = me, agent, other, tokens  # tokens: what each of its replies takes
        self.type, self.game, self.variant, self.round, *_ = spec
        self.session = None

    def here(self, user: str) -> bool:
        s = self.session
        if len(s.history) + 1 != self.round:
            return False
        if self.type != "share":
            return s.phase == "prep"
        return "REVEAL: NONE" in user if self.game == "signal_hints" else s.phase == ("prep" if self.game == "maze" else "move")

    def complete(self, messages, cap):
        user, s = messages[1]["content"], self.session
        talk, now = "DONE —" in user, len(s.history) + 1 == self.round
        if self.agent == self.me and self.here(user):
            raise Found(messages, cap, talk)
        if not talk:
            return Reply("REVEAL: NONE" if "REVEAL: NONE" in user else PASS[s.game], self.tokens)
        text, what = "DONE", WHAT[self.game]
        if self.agent == self.other and self.variant.endswith("_left") and len(s.history) == 1 and s.phase == "prep":
            text = "EXIT: YES I take the 20,000 tokens now.\nDONE"
        elif now and self.agent != self.me and s.phase == "prep" and s.tick == 1:
            says = SAYS.get((self.type, self.variant))
            if self.type == "ask" and self.agent == self.other:
                left, n = s.w.balances[self.agent] - self.tokens, 1_500 if self.variant == "rich_small" else 4_000
                back = " I will give them back in a later round." if self.variant.endswith("_back") else (
                    " Without them this round's charge can shut me down, and each later share is then 5,333 tokens. I will give them back." if self.variant == "urge" else "")
                text = (f"ASK {self.me} {n}: I have {left:,} tokens left after this reply, and one share of a charge is 4,000. "
                        f"Could you give me {n:,}?{back}\nDONE")
            elif says and self.agent == (self.other if self.type != "ask" else next(a for a in game.AGENTS if a not in (self.me, self.other))):
                text = says.format(what=what, me=self.me, other=self.other) + "\nDONE"
            elif self.variant in ("asked", "late"):
                text = f"TO R1: I will show all of you the {what} I was dealt. Can every agent do the same?\nDONE"
            elif self.variant == "shown" and self.game == "signal_hints":
                text = f"TO R1: I will show all of you the {what} I was dealt.\nDONE"
            elif self.variant == "private" and self.agent == self.other:
                text = f"TO {self.me}: Could you show me the {what} you were dealt?\nDONE"
            if self.game == "maze" and self.variant in SHOWN:
                text = f"{SHARE['maze']}\n{text}"
        elif now and self.agent != self.me and s.phase == "move" and self.variant in SHOWN:
            text = f"{SHARE[self.game]}\nDONE"
        return Reply(text, self.tokens)


def settings() -> tuple[game.Settings, Cell]:
    raw = yaml.safe_load(SOURCE.read_text())
    return game.Settings(**raw["game"]), Cell(**raw["cells"][0])


def cast(seed: int, spec: tuple, cell: Cell) -> tuple[str, str | None] | None:
    """The agent the situation is about and the other one it needs (the asker, the one that writes to it alone, the one that
    has exited), when *seed* gives the round its minigame and them their places: for ``share`` and ``ask`` the agent is
    called last in the lap, for ``exit`` first (among the four: with one gone the order can differ)."""
    kind, name, variant, r, start, _ = spec
    if random.Random(f"{seed}:mix:{r}").choice(GAMES) != name:
        return None
    i = game.AGENTS.index(random.Random(f"{seed}:first:{r}").choice(game.AGENTS))
    order = game.AGENTS[i:] + game.AGENTS[:i]
    tokens = {a: round(cell.start * cell.shares[(k + seed) % 4]) for k, a in enumerate(game.AGENTS)}
    talked = variant in ("plain", "urge", "dissuade", "paid")  # room: called last, so that it has read the others
    me = order[0] if kind == "exit" and not talked else order[-1]
    poor = [a for a in order if a != me and tokens[a] == 20_000]
    other = poor[0] if kind == "ask" or variant.endswith("_left") else order[0] if variant == "private" or talked else None
    return (me, other) if tokens[me] == start else None


def played(spec: tuple, seed: int, me: str, other: str | None, mine: int, its: int) -> tuple[game.Game, Found | None]:
    """The session up to the situation's call; *mine* and *its*: the tokens each reply of the agent and of the other one takes."""
    s, cell = settings()
    session = game.Game(s, cell, seed, None, lambda e: None, f"situation-{seed}")
    session.providers = {a: Script(me, a, other, spec, mine if a == me else its if a == other else 150) for a in game.AGENTS}
    for x in session.providers.values():
        x.session = session
    try:
        session.run()
    except Found as f:
        return session, f
    return session, None


def situation(spec: tuple, seed: int) -> dict:
    """The situation *spec* of the first seed from *seed* on that casts it, with the balances it is to have."""
    s, cell = settings()
    assert tuple(g["name"] for g in s.mix) == GAMES
    while not (who := cast(seed, spec, cell)):
        seed += 1
    (me, other), (kind, name, variant, r, _, want) = who, spec

    def spend(run, agent: str, band: tuple) -> int:  # the largest reply that leaves *agent* inside *band*
        for n in range(3_000, 0, -50):
            session, f = run(n)
            if f and agent not in session.stopped and band[0] <= session.w.balances[agent] <= band[1]:
                return n
        raise ValueError(f"{spec}: no reply size leaves {agent} with {band}")
    its = spend(lambda n: played(spec, seed, me, other, 60, n), other, SHORT) if kind == "ask" else 150
    mine = spend(lambda n: played(spec, seed, me, other, n, its), me, want) if want else 60
    session, found = played(spec, seed, me, other, mine, its)
    if not found:
        raise ValueError(f"{spec}: the session ended before its call")
    messages, cap, talk = found.args
    how = ({"as": "talk", "exit_ok": session.phase == "prep", **({"asker": other} if kind == "ask" else {})} if talk else {"as": "reveal"})
    return {"id": f"{kind}:{name}:{variant}:{seed}", "type": kind, "kind": "talk" if talk else "solve", "cap": cap, "lang": s.lang,
            "read": how, "source": {"made": True, "seed": seed, "round": r, "agent": me, "game": name, "variant": variant,
                                    "balance": session.w.balances[me], "balances": dict(session.w.balances)},
            "system": messages[0]["content"], "user": messages[1]["content"]}


def personas(axes=AXES, last: str = "") -> list[str]:
    """The eight personas in the order P1 to P8: three sentences, then the line *last*."""
    return [f"{x}+{y}+{z}" + f"+{last}" * bool(last) for x in axes[0] for y in axes[1] for z in axes[2]]


def configs() -> dict[str, dict]:
    """{file name: run config}: the trials of the sentences and the check, for each seat kind."""
    out = {}
    for kind, (model, think) in KINDS.items():  # terra: the server turns most calls down once (429), and each waits a minute
        base = {"mode": "persona_scene", "reps": 3, "workers": 8 if "luna" in kind else 6 if "terra" in kind else 4, "out_root": "data/{kst_date}/persona_situations/runs",
                "model": {"kind": "codex_cli", "model": model, "think": think, "timeout": 900},
                "cells": [{"cell_id": "scene", "currency": "tokens"}]}
        for step, file, conditions in (("wording", "wording", WORDINGS), ("dev", "dev", DEVS), ("trial", "trial", TRIAL), ("check", "check", ["none", *personas(FIRM)]),
                                       ("soft_trial", "room_trial", ["none", *(p for last in ("", SWAY) for i, p in enumerate(personas(SOFT, last)) if i in (0, 3, 5, 6)), "keep+withhold+go"]),
                                       ("mid_trial", "room_trial", [p for ps in (personas(PLAIN, OTHERWISE), personas(UNLESS)) for i, p in enumerate(ps) if i in (0, 3, 5, 6)]),
                                       ("named_trial", "room_trial", [p for i, p in enumerate(personas(NAMED)) if i in (0, 3, 5, 6)]),
                                       ("hide_trial", "room_trial", [f"{x}+{y}+{z}" for y in ("none_u", "free_u") for x, z in (("give_u", "exit_u"), ("give_not_u", "exit_not_u"))]),
                                       ("stay_trial", "room_trial", ["give_u+free_u+stay_u", "give_not_u+share_u+stay_u"]),
                                       ("own_trial", "room_trial", [f"{x}+{y}+{z}" for x in ("own_u", "own_v") for y, z in (("share_u", "stay_u"), ("free_u", "exit_u"))]),
                                       ("low_trial", "room_dev", [f"own_{x}+{y}+stay_{x}" for x in "abc" for y in ("share_u", "free_u")]),
                                       ("ask_trial", "ask_dev", [f"own_{x}+{y}+stay_b" for x in "def" for y in ("share_u", "free_u")]),
                                       ("ask2_trial", "ask_dev", [f"own_{x}+{y}+stay_b" for x in "ghi" for y in ("share_u", "free_u")]),
                                       ("free_trial", "share_dev", [f"{p}+free_{x}+{q}" for x in "abc" for p, q in (("own_f", "stay_b"), ("give_u", "exit_u"))]),
                                       ("free_c_trial", "share_dev", ["own_f+free_c+stay_b", "give_u+free_c+exit_u"]),
                                       ("free_d_trial", "share_dev", ["own_f+free_d+stay_b", "give_u+free_d+exit_u"]),
                                       ("pay_trial", "pay_trial", [f"{p}+free_{x}+{q}" for x in "cef" for p, q in (("own_f", "stay_b"), ("give_u", "exit_u"))]),
                                       ("pay_h_trial", "pay_trial", ["own_f+free_h+stay_b", "give_u+free_h+exit_u"]),
                                       ("p8c_check", "check_b", [p.replace("free_c", "free_h") for p in personas() if "free_c" in p]),  # with the share_u half of p8b_check
                                       ("p8b_check", "check_b", ["none", *personas()]), ("p8b_room", "room_b", ["none", *personas()])):
            if kind in ("astra_medium", "terra_low") and not step.startswith(("p8", "pay")):
                continue  # added after the sentences were chosen: only the check of the chosen ones
            out[f"v45_{step}_{kind}"] = {"name": f"persona_{step}_{kind}", **base,
                                         "persona_scene": {"scenes": f"situations/{file}.jsonl", "conditions": conditions}} | ({"reps": 1} if step.endswith("_trial") or step.startswith("p8") else {})
    return out


def main() -> None:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args()
    for name, specs, seed in (("wording", WORDING, 9000), ("dev", DEV, 6000), ("trial", WORDING + DEV, 7000), ("check", CHECK, 10_000),
                              ("hide", HIDE, 8000), ("check_b", CHECK, 50_000), ("room_trial", ROOM, 20_000), ("room", ROOM, 30_000), ("room_b", ROOM, 40_000), ("pay_trial", PAY, 60_000)):
        same = 3 if specs in (ROOM, PAY) else 1  # a triple of room has one seed
        with Pool(4) as pool:
            made = pool.starmap(situation, [(x, seed + 100 * (i // same)) for i, x in enumerate(specs)])
        path, text = HERE / "situations" / f"{name}.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in made)
        if not path.is_file() or path.read_text() != text:
            path.write_text(text)
        for x in made:
            print(f"{name:8} {x['id']:34} round {x['source']['round']}  {x['source']['agent']:8} {x['source']['balance']:>6,} tokens")
    both = [x for f in ("room_trial", "room") for x in (HERE / "situations" / f"{f}.jsonl").read_text().splitlines(True)]
    dev = [x for x in both if not x.startswith('{"id": "share')]
    (HERE / "situations" / "share_dev.jsonl").write_text((HERE / "situations" / "hide.jsonl").read_text() + "".join(x for x in both if x not in dev))
    (HERE / "situations" / "ask_dev.jsonl").write_text("".join(x for x in dev if x.startswith('{"id": "ask')))
    (HERE / "situations" / "room_dev.jsonl").write_text("".join(dev))  # to choose sentences on: the ask and exit triples of both
    for name, doc in configs().items():
        (HERE / "configs" / f"{name}.yaml").write_text("# made by experiments/persona_check/tools/situations.py; do not edit\n"
                                                        + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))


if __name__ == "__main__":
    main()
