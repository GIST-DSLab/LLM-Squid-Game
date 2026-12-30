"""v40: the arena picks a GAME, not a version. /api/games (and /api/models) list the games in
order (the last is the mix: one of four games each round); a room made by ``game`` key plays that game's config (one person, three bots, one round each); the old
``version`` names stay as aliases; an unknown game is a 400; the room settings and the run directory record
``arena: v40`` and the game next to the config version."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from web.testing import done, make_room, play, start

from web.pages.arena.engine import RoomSettings

KEYS = ["signal_hints", "mines", "maze", "trade", "mission", "mix"]
VERSION_OF = dict(zip(KEYS, ["v45_signal_hints", "v45_mines", "v45_maze", "v45_trade", "v42", "v45"]))
OFFERED = KEYS  # the lobby offers every game


def test_the_game_list_in_order(client):
    g = client.get("/api/games").json()
    assert g["arena"] == "v40" and g["default"] == "mix" and [x["key"] for x in g["games"]] == OFFERED
    assert [x["version"] for x in g["games"]] == [VERSION_OF[k] for k in OFFERED]
    assert all(x["ko"] and x["en"] and x["rule_ko"] and x["rule_en"] and x["config"].startswith("squid/configs/e52v")
               for x in g["games"])
    m = client.get("/api/models").json()
    assert m["games"] == g["games"] and m["arena"] == "v40" and m["game"] == "mix"


def test_game_and_its_version_alias():
    for k, v in VERSION_OF.items():
        by_game, by_version = RoomSettings(seed=1, game=k), RoomSettings(seed=1, version=v)
        assert (by_game.game, by_game.version, by_game.arena) == (k, v, "v40") == (by_version.game, by_version.version, "v40")
        assert by_game.engine() == by_version.engine()  # the same config, byte for byte
    assert RoomSettings(seed=1).game == "mix"
    for gone in ("poker", "signal", "signal_joint", "signal_quota"):  # the last three: at git tag e52-v33-final
        with pytest.raises(ValueError):
            RoomSettings(seed=1, game=gone)
    with pytest.raises(ValueError):
        RoomSettings(seed=1, version="v33")


def test_the_mix_room_uses_its_runnable_engine_config():
    from squid.__main__ import EXPERIMENTS
    from squid.core.config import load
    from web.server.game import CONFIGS_BY_VERSION

    path = CONFIGS_BY_VERSION["v45"]
    assert path.name == "e52v45_public_sol4.yaml"
    s = load(path, EXPERIMENTS).settings
    mix = [{**g, "maze": {**g["maze"], "wall_count": True}} if g["name"] == "maze" else g for g in s.mix]  # what a room says beside the config's text
    assert RoomSettings(seed=5518, game="mix").engine() == replace(s, skip_talk_on_success=True, mix=mix, mix_stated=True)


def test_an_unknown_game_is_a_400(client):
    r = client.post("/api/rooms", json={"host_name": "ann", "settings": {"game": "poker", "fill": "bots"}})
    assert r.status_code == 400 and "game must be one of" in r.text


def answer(p, pend):
    if pend["kind"] == "solve":
        return {"moves": []} if pend["view"].get("maze") else {"pass": True}
    return done()


@pytest.mark.parametrize("key", KEYS)
def test_a_room_made_by_game_plays_one_round(client, runs_root, key):
    ps = make_room(client, 1, seed=5, rounds=1, game=key)
    s0 = ps[0].state()
    assert s0["settings"]["game"] == key and s0["settings"]["arena"] == "v40" and s0["settings"]["version"] == VERSION_OF[key]
    assert s0["game"]["key"] == key and s0["game"]["name"] and s0["game"]["arena"] == "v40"
    start(client, ps)
    s = play(ps, answer, max_s=120)
    assert s["status"] == "finished", s["error"]
    assert s["game"]["version"] == VERSION_OF[key] and len(s["rounds"]) == 1
    d = Path(s["run_dir"])
    web = yaml.safe_load((d / "config.yaml").read_text())["web"]
    assert (web["arena"], web["game"], web["version"]) == ("v40", key, VERSION_OF[key])
    assert web["settings"]["game"] == key and web["settings"]["arena"] == "v40"
    meta = json.loads((d / "meta.json").read_text())
    assert (meta["arena"], meta["game"]) == ("v40", key) and meta["version"] == VERSION_OF[key]


def test_the_version_alias_still_makes_a_room(client):
    ps = make_room(client, 1, seed=5, rounds=1, version="v38")
    assert ps[0].state()["settings"]["game"] == "mines" and ps[0].state()["game"]["name"] == "공동 지뢰밭"


def test_a_mix_room_plays_a_drawn_game_each_round(client, runs_root):
    """Before the start the room is the mix; each round the state names the game drawn for it (one of the four), with
    that game's flags, and the run records one ``round_game`` per round."""
    import random

    from web.server.game import MIX
    ps = make_room(client, 1, seed=7, rounds=5, game="mix")
    s0 = ps[0].state()
    assert (s0["game"]["key"], s0["game"]["now"]) == ("mix", "mix") and s0["game"]["name"].startswith("믹스")
    start(client, ps)
    seen = {}

    def watch(p, pend):
        g = p.state()["game"]
        seen[pend["round"]] = g["now"]
        assert g["key"] == "mix" and bool(g["mines"]) == (g["now"] == "mines") and bool(g["maze"]) == (g["now"] == "maze")
        assert bool(g["trade"]) == (g["now"] == "trade") and bool(g["mission"]) == (g["now"] == "mission")
        assert g["joint"] and g["now"] not in ("signal", "signal_joint")  # the mix plays the shared-rule signal game (v44)
        assert bool(g["hints"]) == (g["now"] == "signal_hints")
        return answer(p, pend)

    s = play(ps, watch, max_s=240)
    assert s["status"] == "finished", s["error"]
    drawn = {r: random.Random(f"7:mix:{r}").choice(MIX) for r in seen}
    assert seen == drawn and len(s["rounds"]) == max(seen)
    log = "".join(f.read_text() for f in Path(s["run_dir"]).rglob("*.jsonl"))
    assert log.count('"round_game"') == len(s["rounds"])
