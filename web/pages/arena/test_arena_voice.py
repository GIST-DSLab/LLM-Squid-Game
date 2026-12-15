"""A person's room draws its peers' voices for each game (arena/settings.py ROOM_VOICES, arena/pool.py ``voices``,
squid/core/voice.py); a peer listed with a voice keeps that one. A peer's TALK calls read the voice's lines at the end
of their SYSTEM prompt, its SOLVE calls do not, and who plays in the room is not told which voice a peer was given. An
evaluation's peers and a room made without a difficulty have none."""

from __future__ import annotations

import json
from pathlib import Path

from web.pages.arena.test_arena_difficulty import peers, room  # noqa: F401 (fixture)
from web.pages.arena.test_arena_v40 import answer
from web.pages.arena.test_model_seats import FakeCli, fake  # noqa: F401 (fixture)
from web.testing import play, start

from arena import pool, settings
from squid.core import voice
from web.pages.arena import engine


def test_a_rooms_voices_are_drawn_for_each_game_from_the_deck(monkeypatch):
    assert settings.ROOM_VOICES and set(settings.ROOM_VOICES) <= set(voice.names())
    draws = [pool.voices(seed) for seed in range(4, 804, 4)]
    assert all(len(d) == len(set(d)) == pool.PEERS for d in draws) and len(set(map(tuple, draws))) > 50
    assert {v for d in draws for v in d} == set(settings.ROOM_VOICES)
    assert pool.voices(8) == pool.voices(11)  # the seed moves inside its run of four when the seats are dealt
    room = engine.RoomSettings(difficulty=91, seed=8)
    assert room.peer_voices(list(engine.AGENTS[:2])) == dict(zip(engine.AGENTS, pool.voices(8)[:2]))
    assert not any("voice" in p for games in pool.table("k", 12) for p in games)  # an evaluation's peers
    monkeypatch.setattr(settings, "ROOM_VOICES", ())
    assert pool.voices(8) == [None] * pool.PEERS and room.peer_voices(list(engine.AGENTS[:3])) == {}


def test_a_peers_voice_reaches_its_talk_calls_alone(client, peers, monkeypatch):  # noqa: F811
    systems = []

    class Heard(FakeCli):
        def _call(self, messages, cap):
            systems.append((messages[0]["content"], messages[-1]["content"]))
            return super()._call(messages, cap)

    monkeypatch.setattr(engine, "make_provider", lambda cfg: Heard(cfg))
    monkeypatch.setitem(engine.arena_settings.ROOM_DIFFICULTIES, 1, {
        "peers": ({"seat": "public_sol", "voice": "terse"}, {"seat": "public_sol", "voice": "casual"}, "public_sol"),
        "coef": 1.0, "level": 1})
    me = room(client)
    start(client, [me])
    seen = []

    def policy(p, pend):  # what the person's page reads while the game runs
        seen.append(json.dumps(p.state()) + client.get(f"/api/rooms/{p.code}/events").text)
        return answer(p, pend)

    s = play([me], policy, max_s=120)
    assert s["status"] == "finished", s["error"]
    events = [json.loads(x) for x in (Path(s["run_dir"]) / "events.jsonl").read_text().splitlines()]
    others = [a for a in engine.AGENTS if a != me.agent]
    given = {others[0]: "terse", others[1]: "casual", others[2]: pool.voices(me_seed := events[0]["seed"])[2]}
    first = next(e for e in events if e["event"] == "session_start")["settings"]
    assert first["voices"] == given and "personas" not in first
    calls = [e for e in events if e["event"] == "call"]
    assert {(e["agent"], e["voice"]) for e in calls if e.get("voice")} == set(given.items())
    assert {e["kind"] for e in calls if e.get("voice")} == {"talk"}
    assert {e["kind"] for e in calls if e["agent"] in given and "voice" not in e} == {"solve"}
    ends = {name: voice.text(name, "en") for name in given.values()}
    with_voice = [(system, user) for system, user in systems if any(system.endswith(v) for v in ends.values())]
    assert with_voice and not any(": SOLVE." in user.split("\n")[0] for _, user in with_voice)
    assert not any(word in "".join(seen) for word in ("voices", "terse", "casual", "Voice:"))
    assert engine.RoomSettings(seed=me_seed).peer_voices(others) == {}  # a room made without a difficulty
