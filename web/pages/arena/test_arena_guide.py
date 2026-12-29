"""While a person reads the guide (the page's tutorial), the bot and model seats wait before they answer: a room starts
held, the page says when the guide closes (POST /rooms/{code}/reading), and only then do the other seats write."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from web.testing import make_room, start

from web.pages.arena import engine


@pytest.mark.parametrize("seed, first", [(1, True), (2, False)])  # the person speaks first in the round, or later
def test_the_other_seats_wait_until_the_person_closes_the_guide(client, monkeypatch, seed, first):
    monkeypatch.setattr(engine, "READ_WAIT_S", 30.0)
    answered, bot = [], engine.BotSeat._complete
    monkeypatch.setattr(engine.BotSeat, "_complete", lambda self, m, cap: answered.append(self.agent) or bot(self, m, cap))
    me = make_room(client, 1, seed=seed)[0]
    start(client, [me])
    for _ in range(100):
        if (me.state()["live"] or {}).get("agents") and (me.state()["pending"] or not first):
            break
        time.sleep(0.05)
    assert me.state()["you"]["reading"]
    r = client.post(f"/api/rooms/{me.code}/reading", params={"token": me.token}, json={"on": True})
    assert r.json() == {"reading": True}
    time.sleep(0.6)
    assert not answered  # the bots are held while the guide is open
    pend = me.state()["pending"]
    assert bool(pend) == first
    time.sleep(0.2)
    assert client.post(f"/api/rooms/{me.code}/reading", params={"token": me.token}, json={"on": False}).json() == {"reading": False}
    if first:
        assert me.state()["pending"]["opened_at"] > pend["opened_at"]  # the open screen's clock starts again: reading costs nothing
        me.submit({"kind": "talk", "round": 1, "tick": 1, "phase": "prep", "text": "DONE"})
    n = 3 if first else 2  # the agents before the person's turn
    for _ in range(100):
        if len(answered) >= n:
            break
        time.sleep(0.05)
    assert len(answered) >= n and not me.state()["you"]["reading"]
    client.app_state.rooms[me.code].force_stop()


def test_disconnected_result_reader_does_not_block_the_room(client, monkeypatch):
    from web.testing import basic, play

    monkeypatch.setattr(engine, "REVIEW_WAIT_S", 0.5)
    ps = make_room(client, 1, game="mission", rounds=1)
    p = ps[0]
    client.get(f"/api/rooms/{p.code}/state", params={"token": p.token, "review": True})
    start(client, ps)
    result = play(ps, basic, until=lambda s: s.get("review"))
    assert result["review"]["waiting"] and result["pending"] is None
    assert play(ps, basic, max_s=5)["status"] == "finished"


CARDS = """
globalThis.window = globalThis; let lang = "ko"; window.siteLang = { get: () => lang };
window.SQUID = { avatar: (seat) => `<svg data-seat="${seat}"></svg>` };
require(process.argv[1] + "/shared/signal_ui.js"); require(process.argv[1] + "/shared/exp-guide.js"); require(process.argv[1] + "/pages/arena/static/tutorial-cards.js");
const { game: g, start } = JSON.parse(process.argv[2]), out = [];
for (lang of ["ko", "en"]) for (const live of [[0, 1, 2, 3], [0, 2, 3], [1, 2]]) {
  const f = { live, seat: live[1], start, starts: g.starts, charge: g.charge_total, charRate: 2, rate: 2.5, exitBonus: g.exit_bonus, allocation: g.allocation, laps: 5, talkMin: 5,
    maze: g.maze && { ...g.maze, ...g.maze_round }, trade: g.trade, hints: g.hints, mines: g.mines && { ...g.mines, now_bar: 0 }, exp: { ...g.exp, coef: 1 }, login: "", stagesSay: "",
    craft: { img: () => "", name: (k) => k, tint: new Proxy({}, { get: () => "#fff" }) }, mine: () => "" };
  const text = (cs) => cs.map((c) => c.title(f) + c.body(f));
  out.push({ lang, n: live.length, session: text(TutorialCards.session(f)), game: text(TutorialCards.game(f)), exp: JSON.stringify(ExpGuide.steps(800, 10)) });
}
process.stdout.write(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node draws the page's cards")
@pytest.mark.parametrize("game, cards", [("signal_hints", 4), ("mines", 4), ("maze", 5), ("trade", 5)])
def test_the_picture_cards_take_every_number_from_the_room(client, game, cards):
    me = make_room(client, 1, game=game)[0]
    start(client, [me])
    s = me.state()
    assert s["game"]["in_turn"] and s["game"]["all_pass"]  # the rooms the cards are for
    script = json.dumps({"game": s["game"], "start": s["you"]["start"]})
    web = str(Path(__file__).parents[2])
    shown = json.loads(subprocess.run(["node", "-e", CARDS, web, script], capture_output=True, text=True, check=True).stdout)
    client.app_state.rooms[me.code].force_stop()
    for x in shown:
        assert len(x["session"]) == 8 and len(x["game"]) == cards
        assert f"{s['game']['charge_total'] // x['n']:,}" in x["game"][-1]  # the share for the agents in now
        words = " ".join(x["session"] + x["game"] + [x["exp"]])
        assert not re.search(r"undefined|NaN|\[object", words)
        assert x["lang"] == "ko" or not re.search("[가-힣]", words)  # drawn after a switch from Korean
        assert not re.search(r"R[678]\b|8라운드|8 rounds|32칸|32 cells", words)  # how many rounds there are is not told
