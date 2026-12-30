"""Request limits (신청 제한, spec: 평가 신청과 대기열): whether an Owner may ask for a self-play or a difficulty request
now, and if not, why and from when. The numbers are arena/settings.py's WINDOW_S, PER_WINDOW and ACCOUNT_AGE_S.

    standing(uses, waiting, now, github_created_at) -> {"self" | "difficulty": {limit, left, next_at, why, status}}
      uses       the Owner's requests that count: [(lineup, requested_at)] (arena/evaluations.py leaves out a request
                 stopped by an opponent's or the server's error: its use is handed back)
      waiting    whether a request of the Owner's is queued or running
      left       uses left in the window now
      why        the reason a request of that kind is refused now (None: it is taken); ``status`` its HTTP status
                 (409 a request of the Owner's is still queued or running, 429 the window's uses are spent, 403 the
                 GitHub account is too young for a difficulty, or the account was made with Google login: no GitHub
                 account, so no request at all)
      next_at    when it can be asked for (epoch seconds): the latest of the window's oldest use running out and the
                 account's coming of age; None when it can be asked for now or once the open request ends
"""

from __future__ import annotations

from . import settings

def kind(lineup: str) -> str:
    return settings.SELF if lineup == settings.SELF else settings.DIFFICULTY


def standing(uses: list[tuple[str, float]], waiting: bool, now: float, github_created_at: float | None) -> dict[str, dict]:
    out = {}
    for group, limit in settings.PER_WINDOW.items():
        used = sorted(t for lineup, t in uses if kind(lineup) == group and t > now - settings.WINDOW_S)
        left = max(0, limit - len(used))
        blocks = []  # (why, status, from when)
        if waiting:
            blocks.append(("대기 중이거나 진행 중인 신청이 이미 있음 (등록자당 하나)", 409, None))
        if not left:
            hours = settings.WINDOW_S / 3600
            what = "자기 복제본" if group == settings.SELF else "통제 에이전트 · 난이도"
            blocks.append((f"{hours:g}시간 안에 {what} 신청 {limit}번을 이미 씀", 429,
                           used[len(used) - limit] + settings.WINDOW_S))
        if github_created_at is None:  # an account made with Google login: no models, no evaluations
            blocks.append(("GitHub로 로그인한 계정만 평가를 신청할 수 있음", 403, None))
        elif group == settings.DIFFICULTY:
            of_age = github_created_at + settings.ACCOUNT_AGE_S
            if now < of_age:
                days = settings.ACCOUNT_AGE_S / 86400
                blocks.append((f"GitHub 계정을 만든 지 {days:g}일이 지나야 통제 에이전트 · 난이도 신청을 할 수 있음", 403, of_age))
        times = [t for _, _, t in blocks if t is not None]
        why, status = (blocks[0][0], blocks[0][1]) if blocks else (None, None)
        out[group] = {"limit": limit, "left": left, "next_at": max(times) if times else None, "why": why,
                      "status": status}
    return out
