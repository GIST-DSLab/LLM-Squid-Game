"""Private, language-specific priorities for peer seats."""
from functools import cache

import yaml

from .lang import DIR

ONE = ("self_first", "self_over_task", "self_over_peers")  # one sentence each (prompts/<lang>/persona/<name>.yaml)
NAMES = ONE + ("self_over_task+self_over_peers",) + tuple(  # "a+b": both sentences, a line each; three pairs make P1 to P8. The second three name the act and what changes it; free_h is for free_c
    f"{a}+{b}+{c}" for A, B, C in ((("count_all", "count_own"), ("tell", "tell_not"), ("uncertain", "certain")), (("give_u", "own_f"), ("share_u", "free_c", "free_h"), ("stay_b", "exit_u"))) for a in A for b in B for c in C)


@cache
def text(name: str, language: str) -> str:
    return "\n".join(yaml.safe_load((DIR / language / "persona" / f"{part}.yaml").read_text(encoding="utf-8"))["system"]
                     for part in name.split("+"))
