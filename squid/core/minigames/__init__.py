"""The mini-games a round can play, one module each (kept apart from the engine's ledger and parser).

``signals`` the signal task (v33, v36 · v37), ``maze`` the invisible maze (v39), ``mines`` the joint minefield (v38),
``craft`` the material trade (v41; config key ``game.trade``), ``vote`` the secret mission (v42; config key
``game.mission``), ``hints`` the signal task with one shared rule and private hints (v44; config key ``game.hints``),
``math_task`` math problems from the benchmark files in ``assets/`` (not wired into a game version yet).
File names say what the agents do; the config keys and logged fields keep their first names so recorded runs still load.
"""

# --- round variants: a game's settings block may carry ``variants``, a list played in order, one per
# round (round r plays variants[(r - 1) % len]); each is {"name": <id, logged>, "ko": <the web's label>, <keys it changes>}
# laid over the block. They change what the round looks like, never what is at stake (no charge or cost key).

def base(block: dict) -> dict:
    """The block without its variants."""
    return {k: v for k, v in block.items() if k != "variants"}

def round_block(block: dict, r: int) -> tuple[dict, dict]:
    """Round *r*'s settings and its variant ({} when the block has none)."""
    vs = block.get("variants") or []
    if not vs:
        return base(block), {}
    v = vs[(r - 1) % len(vs)]
    return base(block) | {k: x for k, x in v.items() if k not in ("name", "ko")}, v

def check_variants(block: dict, may: tuple, what: str) -> list[dict]:
    """Every variant's round settings; a variant must be a dict with a name and change only keys in *may*."""
    vs = block.get("variants", [])
    if not isinstance(vs, list) or not all(isinstance(v, dict) and v.get("name") and set(v) - {"name", "ko"} <= set(may)
                                           for v in vs):
        raise ValueError(f"{what}: variants is a list of {{name, ko, ...}} changing only {', '.join(may)}")
    return [round_block(block, i + 1)[0] for i in range(len(vs))]
