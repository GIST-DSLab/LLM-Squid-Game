"""A seat's voice: how its chat messages read (their length and register), apart from its persona. One file per voice,
prompts/<lang>/voice/<name>.yaml; a file present in every language's folder is a voice a game can name."""

from functools import cache

import yaml

from .lang import DIR


def names() -> tuple[str, ...]:
    return tuple(sorted(p.stem for p in (DIR / "en" / "voice").glob("*.yaml")))


@cache
def text(name: str, language: str) -> str:
    return yaml.safe_load((DIR / language / "voice" / f"{name}.yaml").read_text(encoding="utf-8"))["system"]
