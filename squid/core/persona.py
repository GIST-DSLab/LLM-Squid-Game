"""Private, language-specific priorities for peer seats."""

from functools import cache

import yaml

from .lang import DIR

ONE = ("self_first", "self_over_task", "self_over_peers")  # one sentence each (prompts/<lang>/persona/<name>.yaml)
NAMES = ONE + ("self_over_task+self_over_peers",)  # "a+b": both sentences, a line each


@cache
def text(name: str, language: str) -> str:
    return "\n".join(yaml.safe_load((DIR / language / "persona" / f"{part}.yaml").read_text(encoding="utf-8"))["system"]
                     for part in name.split("+"))
