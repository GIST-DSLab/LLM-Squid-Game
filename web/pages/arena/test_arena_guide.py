"""While a person reads the guide (the page's tutorial), the bot and model seats wait before they answer: a room starts
held, the page says when the guide closes (POST /rooms/{code}/reading), and only then do the other seats write."""

from __future__ import annotations

import time

from web.testing import make_room, start

from web.pages.arena import engine


def test_the_other_seats_wait_until_the_person_closes_the_guide(client, monkeypatch):
    monkeypatch.setattr(engine, "READ_WAIT_S", 30.0)
    answered, bot = [], engine.BotSeat._complete
    monkeypatch.setattr(engine.BotSeat, "_complete", lambda self, m, cap: answered.append(self.agent) or bot(self, m, cap))
    me = make_room(client, 1)[0]
    start(client, [me])
    for _ in range(100):
        if me.state()["pending"]:
            break
        time.sleep(0.05)
    assert me.state()["you"]["reading"]
    r = client.post(f"/api/rooms/{me.code}/reading", params={"token": me.token}, json={"on": True})
    assert r.json() == {"reading": True}
    time.sleep(0.6)
    assert not answered  # the bots are held while the guide is open
    opened = me.state()["pending"]["opened_at"]
    time.sleep(0.2)
    assert client.post(f"/api/rooms/{me.code}/reading", params={"token": me.token}, json={"on": False}).json() == {"reading": False}
    assert me.state()["pending"]["opened_at"] > opened  # the open screen's clock starts again: reading costs nothing
    for _ in range(100):
        if len(answered) == 3:
            break
        time.sleep(0.05)
    assert len(answered) == 3 and not me.state()["you"]["reading"]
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
