"""Private, language-specific priorities for peer seats."""

from functools import cache

import yaml

from .lang import DIR

NAMES = ("self_first",)


@cache
def text(name: str, language: str) -> str:
    path = DIR / language / "persona" / f"{name}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["system"]
