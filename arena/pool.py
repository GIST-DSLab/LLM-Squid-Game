"""The peer pool (arena.settings.POOL): the peers of a game whose peers are drawn, not listed.

    pooled(difficulty)       whether a room difficulty draws its peers (``"pool": True``)
    seats(difficulty)        the experiment seats a room of that difficulty may call: its listed peers', or every seat
                             of the pool
    faces(difficulty)        its three peers as the create form lists them (arena.settings.peer_face)
    peers(difficulty, seed)  a room's three peers: the listed ones, or three drawn with the room's seed
    voices(seed)             a room's three peers' voices, drawn with the room's seed (arena.settings.ROOM_VOICES)
    table(key, games)        the peers of every game of an evaluation, the same for whoever is evaluated with *key*

A peer is {"seat", "think"?, "think_talk"?, "persona"?}, as arena.settings.ROOM_DIFFICULTIES writes one.

The model, the way that model is called and the persona are drawn apart, in that order. So a persona is as likely on
one model as on another, and a model listed with more ways of being called is not drawn more often.

A room draws each of its seats on its own (``peers``). A table deals from decks (``table``): over its drawn games every
model and every entry of the persona deck comes up the same number of times, give or take one, while which of them meet
in a game stays random. Its first ``anchor_games`` games seat the anchor alone, so two tables of different pool versions
still share games.
"""

from __future__ import annotations

import random

from . import settings

PEERS = 3  # the seats beside the one a person or an evaluated model takes


def pooled(difficulty: int) -> bool:
    return bool(settings.ROOM_DIFFICULTIES[difficulty].get("pool"))


def seats(difficulty: int) -> set[str]:
    if pooled(difficulty):
        return set(settings.POOL["models"]) | {settings.POOL["anchor"]}
    return {p["seat"] for p in settings.room_peers(difficulty)}


def faces(difficulty: int) -> list[dict]:
    return [{"pool": True}] * PEERS if pooled(difficulty) else settings.room_peers(difficulty)


def _peer(model: str, way: dict, persona: str | None) -> dict:
    return {"seat": model, **way, **({"persona": persona} if persona else {})}


def peers(difficulty: int, seed: int) -> list[dict]:
    """Drawn by ``seed // 4``: the room maker's seat start moves the seed inside that run of four
    (web/pages/arena RoomSettings.deal), and the peers must not change with it."""
    if not pooled(difficulty):
        return settings.room_peers(difficulty)
    pool, rng = settings.POOL, random.Random(f"pool:{settings.POOL['version']}:room:{seed // 4}")
    out = []
    for _ in range(PEERS):
        model = rng.choice(list(pool["models"]))
        out.append(_peer(model, rng.choice(pool["models"][model]), rng.choice(pool["personas"])))
    return out


def _deck(rng: random.Random, items, n: int) -> list:
    """*n* cards: every item the same number of times, the cards left over to items picked at random; shuffled."""
    items = list(items)
    cards = items * (n // len(items)) + rng.sample(items, n % len(items))
    rng.shuffle(cards)
    return cards


def voices(seed: int) -> list[str | None]:
    """Drawn by ``seed // 4``, as ``peers``, and apart from them: a voice is as likely on one model or persona as on
    another. No voice comes up twice in a room while the deck has three different ones."""
    deck = settings.ROOM_VOICES
    return _deck(random.Random(f"voice:{seed // 4}"), deck, PEERS) if deck else [None] * PEERS


def table(key: str, games: int) -> list[list[dict]]:
    pool = settings.POOL
    rng = random.Random(f"pool:{pool['version']}:table:{key}")
    anchored = min(games, pool["anchor_games"])
    n = PEERS * (games - anchored)
    models, personas = _deck(rng, pool["models"], n), _deck(rng, pool["personas"], n)
    ways = {m: iter(_deck(rng, pool["models"][m], models.count(m))) for m in pool["models"]}
    cards = [_peer(m, next(ways[m]), p) for m, p in zip(models, personas)]
    return ([[{"seat": pool["anchor"]} for _ in range(PEERS)] for _ in range(anchored)]
            + [cards[i:i + PEERS] for i in range(0, n, PEERS)])
