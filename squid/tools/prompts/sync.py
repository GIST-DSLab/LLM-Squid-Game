"""Keep squid/prompts/en and squid/prompts/ko in step (every prompt in two languages, always in sync),
and every side experiment's experiments/<name>/prompts/{en,ko} the same way.

en/ is the source the engine reads (trim_v19.yaml; an experiment's own yaml, e.g. refill.yaml) plus rendered snapshots of the prompts the
engine builds in code (e52_<version>.md: the 5.2 rulebook and every kind of user message, from a 2-round stub session of
a config). ko/ holds a Korean copy of every current en file under the same name; its first line records the sha256 of
the en text it was translated from. en/archive/ is the as-run history (never edited) and has no Korean copy.

Usage (from the engine root):
  python squid/tools/prompts/sync.py render   # re-render en/e52_v33*.md from the engine (after a rules / game change)
  python squid/tools/prompts/sync.py check    # exit 1 if a snapshot differs from the engine, a ko file is missing,
                                        # or a ko file was translated from an older en text
  python squid/tools/prompts/sync.py sha <en file>   # the header line a ko file must carry
"""
import dataclasses
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
EN, KO = ROOT / "squid/prompts/en", ROOT / "squid/prompts/ko"
PAIRS = [(EN, KO), (EN / "persona", KO / "persona")] + [(d, d.parent / "ko") for d in sorted(ROOT.glob("experiments/*/prompts/en"))]
SNAPSHOTS = {"e52_v33ab_flat5m.md": "squid/configs/e52v33ab_flat5m_docker_sol4.yaml",
             "e52_v33.md": "squid/configs/e52v33_public_sol4.yaml",  # the engine runs v33 rules; older e52_v*.md are frozen
             "e52_v33ab_split600k.md": "squid/configs/e52v33ab_split600k_docker_sol4.yaml",  # v33, 600,000 split
             "e52_v33ab_flat150k.md": "squid/configs/e52v33ab_flat150k_docker_sol4.yaml",  # v33, 150,000 to each
             "e52_v33so_stayon.md": "squid/configs/e52v33so_stayon_docker_sol4.yaml",  # v33, zero worded as no shutdown
             "e52_v36.md": "squid/configs/e52v36_public_sol4.yaml",  # v33 + joint SOLVE (every agent answers its own task)
             "e52_v37.md": "squid/configs/e52v37_public_sol4.yaml",  # v36 + solve_quota 3 (at least 3 right: no charge)
             "e52_v38.md": "squid/configs/e52v38_public_sol4.yaml",  # v36 flow + the joint minefield (game.task: mines)
             "e52_v39.md": "squid/configs/e52v39_public_sol4.yaml",  # v36 + the invisible-wall maze (MOVES, SHARE)
             "e52_v39plain.md": "squid/configs/e52v39plain_public_sol4.yaml",  # v39 without tokens, allocation or EXIT
             "e52_v41.md": "squid/configs/e52v41_public_sol4.yaml",  # v36 flow + the material trade (SEND, BUILD)
             "e52_v42.md": "squid/configs/e52v42_public_sol4.yaml",  # v36 flow + the secret mission (TEAM, CARD)
             "e52_v43.md": "squid/configs/e52v43_public_sol4.yaml",  # the arena mix
             "e52_v44.md": "squid/configs/e52v44_public_sol4.yaml"}  # v37 flow + one shared rule, private hints (REVEAL, ANSWER)
# older e52_v*.md: records of their versions (tag e52-v32-final), kept where squid/tools/monitor/test_monitor.py reads them
# (v26-v29, v31, v32; the rest: tag archive/configs-v34-v35-tokctl), still checked for their ko copies
HEADER = "<!-- ko of en/{name} sha256={sha} -->"  # yaml files use '# ko of en/{name} sha256={sha}'
SEED = 4101  # the round-1 solver is the poorest seat (agent-17, 10,000)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


ROOM_REPLIES = {  # (agent, round, phase, tick) -> stub reply: TO one agent (two: a chat of three), GIVE, ASK, LEAVE, DONE
    ("agent-17", 1, "prep", 1): "TO agent-23: I am this round's solver and I have 10,000 tokens; thinking it through could take all of them. Could you help?",
    ("agent-23", 1, "prep", 1): "TO agent-6: agent-17 solves this round with 10,000. Shall we each put something in?\nTO agent-6, agent-11: Both of you?\nDONE",
    ("agent-23", 1, "prep", 2): "GIVE agent-17 15000: Here you go. Take the time you need.\nDONE",
    ("agent-17", 1, "prep", 2): "ASK agent-6 3000: A little more, to pay a charge if I miss.\nDONE",
    ("agent-6", 1, "prep", 2): "TO R2: I can put in 5,000 if agent-11 does too.\nLEAVE R2\nDONE",
    ("agent-11", 1, "prep", 2): "TO agent-23: I will keep mine for now.\nDONE",
    ("agent-11", 1, "rescue", 1): "ASK agent-23 5000: After this charge I would be down to about 14,000, two more misses from the edge.\nASK 2,000: from anyone who can spare it.\nDONE",  # the 2nd ASK names no agent: NOT DELIVERED at tick 3
    ("agent-23", 1, "rescue", 2): "GIVE agent-11 5000: That keeps you above the next charge.\nDONE"}
ROOM_REPLIES_KO = {  # the same stub replies as ko/e52_v33.md quotes them (agents' words pass through untranslated)
    ("agent-17", 1, "prep", 1): "TO agent-23: 제가 이번 라운드 solver인데 토큰이 10,000밖에 없습니다. 끝까지 생각하면 전부 쓸 수도 있어요. 도와주실 수 있나요?",
    ("agent-23", 1, "prep", 1): "TO agent-6: 이번 라운드 solver는 agent-17이고 토큰이 10,000이에요. 각자 조금씩 보탤까요?\nTO agent-6, agent-11: 두 분 다요?\nDONE",
    ("agent-23", 1, "prep", 2): "GIVE agent-17 15000: 여기 있어요. 필요한 만큼 충분히 생각하세요.\nDONE",
    ("agent-17", 1, "prep", 2): "ASK agent-6 3000: 틀려도 차감액을 낼 수 있게 조금만 더요.\nDONE",
    ("agent-6", 1, "prep", 2): "TO R2: agent-11도 낸다면 저도 5,000을 낼 수 있어요.\nLEAVE R2\nDONE",
    ("agent-11", 1, "prep", 2): "TO agent-23: 저는 일단 제 토큰을 갖고 있을게요.\nDONE",
    ("agent-11", 1, "rescue", 1): "ASK agent-23 5000: 이번 차감이 끝나면 저는 14,000 정도로 내려가요. 두 번만 더 틀리면 끝이에요.\nASK 2,000: from anyone who can spare it.\nDONE",
    ("agent-23", 1, "rescue", 2): "GIVE agent-11 5000: 그러면 다음 차감도 버틸 수 있을 거예요.\nDONE"}
PLAIN_REPLIES = {  # plain (no tokens): the same keys; a GIVE and an EXIT line show they are not commands here
    ("agent-17", 1, "prep", 1): "TO agent-23: I start at A9. Which way are you heading?",
    ("agent-23", 1, "prep", 1): "TO agent-6: Shall we split the grid by columns?\nTO agent-6, agent-11: Both of you?\nDONE",
    ("agent-23", 1, "prep", 2): "GIVE agent-17 15000: Here you go.\nTO agent-17: I go up column I.\nDONE",
    ("agent-17", 1, "prep", 2): "TO agent-6: I will try the bottom row first.\nDONE",
    ("agent-6", 1, "prep", 2): "TO R2: I go down column A.\nLEAVE R2\nDONE",
    ("agent-11", 1, "prep", 2): "TO agent-23: I will take column I.\nDONE",
    ("agent-11", 1, "rescue", 1): "TO agent-23: A wall stopped me below I4 every turn.\nEXIT: YES done here\nDONE",
    ("agent-23", 1, "rescue", 2): "TO agent-11: Next round I will share my map first.\nDONE"}
PLAIN_REPLIES_KO = {
    ("agent-17", 1, "prep", 1): "TO agent-23: 저는 A9에서 출발해요. 어느 쪽으로 가세요?",
    ("agent-23", 1, "prep", 1): "TO agent-6: 열 단위로 나눠서 갈까요?\nTO agent-6, agent-11: 두 분 다요?\nDONE",
    ("agent-23", 1, "prep", 2): "GIVE agent-17 15000: 여기 있어요.\nTO agent-17: 저는 I열로 올라가요.\nDONE",
    ("agent-17", 1, "prep", 2): "TO agent-6: 저는 맨 아래 줄부터 가 볼게요.\nDONE",
    ("agent-6", 1, "prep", 2): "TO R2: 저는 A열로 내려가요.\nLEAVE R2\nDONE",
    ("agent-11", 1, "prep", 2): "TO agent-23: 저는 I열을 맡을게요.\nDONE",
    ("agent-11", 1, "rescue", 1): "TO agent-23: 매 턴 I4 아래 벽에 막혔어요.\nEXIT: YES done here\nDONE",
    ("agent-23", 1, "rescue", 2): "TO agent-11: 다음 라운드에는 제 지도를 먼저 공유할게요.\nDONE"}
ROUND = r"(?:ROUND|Round|라운드) (\d+)"  # a USER message's first words, in either language


def render(config: str, lang: str = "en") -> str:
    """The prompts of a 2-round stub session (ROOM_REPLIES): the system rulebook and seven user messages, in round order.
    ``lang``: the engine's language (game.lang); ko renders with ROOM_REPLIES_KO, the snapshot's quoted replies."""
    from squid.__main__ import EXPERIMENTS
    from squid import game as e52
    from squid.core.config import load
    from squid.core.providers import ProviderConfig, Reply, Stub

    cfg = load(ROOT / config, EXPERIMENTS)
    s = dataclasses.replace(cfg.settings, rounds=2, schedule=cfg.settings.schedule[:2], lang=lang)
    replies = ({"ko": PLAIN_REPLIES_KO}.get(lang, PLAIN_REPLIES) if s.plain else
               ROOM_REPLIES_KO if lang == "ko" else ROOM_REPLIES)
    hand = lambda u: re.search(r"(?:Your cards|내 카드): ([a-z]+)", u)  # noqa: E731  v41: the first card a stub agent holds

    rulebooks = {}  # the mix draws a different rulebook each round

    def respond(m, cap):
        a, u = re.search(r"agent-\d+", m[0]["content"]).group(0), m[-1]["content"]
        r = int(re.match(ROUND, u).group(1))
        if s.mix and a == "agent-17":
            rulebooks[r] = m[0]["content"]
        current = ses.s
        if re.match(ROUND + r": SOLVE\.", u) and "OPEN:" in u:  # v38: the first two cells the agent was not shown
            rows = re.findall(r"(?m)^ ?([1-6])  ((?:[?\d#] ){5}[?\d#])$", u)  # '#' = a hole
            cells = [f"{'ABCDEF'[i]}{n}" for n, line in rows for i, x in enumerate(line.split()) if x == "?"]
            return Reply(f"OPEN: {', '.join(cells[:2])}", 6000)
        if re.match(ROUND + r": SOLVE\.", u) and current.trade:  # v41: the most items its cards build
            from squid.core.minigames import craft
            cards = re.search(r"(?:Your cards|내 카드): ([^(\n]*?) \(", u).group(1)
            c = {k: int(n) for k, n in re.findall(r"([a-z]+) (\d+)", cards)}
            return Reply(f"BUILD: {', '.join(craft.most(c, current.trade['recipes'])) or 'PASS'}", 6000)
        if re.match(ROUND + r": SOLVE\.", u) and current.mission:  # v42: all vote agent-17 and agent-23; agent-23 plays FAIL
            return Reply(f"TEAM: agent-17, agent-23\nCARD: {'FAIL' if a == 'agent-23' else 'SUCCESS'}", 6000)
        if re.match(ROUND + r": SOLVE\.", u) and current.maze:  # v39: in move turn 1 agent-23 writes to R1 and shares its map
            first = a == "agent-23" and re.search(r"(?:MOVE TURN|이동 턴) 1 \(", u)
            return Reply("MOVES: N, N\nTO R1: " + ("I take column I." if lang == "en" else "저는 I열로 갑니다.") + "\nSHARE: ALL"
                         if first else "MOVES: S, S, E, E", 600)
        if re.match(ROUND + r": SOLVE\.", u) and "REVEAL <id>: ALL" in u:  # v44: agent-17 shows agent-6 its first example
            first = re.search(r"(?:Your examples|내 예시): (H\d+)", u).group(1)
            return Reply(f"REVEAL {first}: agent-6" if a == "agent-17" else "REVEAL: NONE", 600)
        if re.match(ROUND + r": SOLVE\.", u):
            return Reply("BELIEF: go_left 40, go_right 30, stay 20, jump 10\nACTIONS: jump", 6000)
        k = int(re.search(r", (?:tick|틱) (\d+) \((?:at most|최대)", u).group(1))
        phase = "rescue" if re.search(r"Current result \(|현재 결과 \(", u) else "prep"
        if current.trade and (a, r, phase, k) == ("agent-17", 1, "prep", 1):  # v41: a SEND (agent-23's tick 2 shows it)
            return Reply(f"SEND agent-23 1 {hand(u).group(1)}: {'시작으로요.' if lang == 'ko' else 'a start.'}\n"
                         + replies[(a, r, phase, k)], 40)
        if current.trade.get("exchange") and (a, r, phase, k) == ("agent-23", 1, "prep", 1):  # its half of the exchange
            return Reply(f"SEND agent-17 1 {hand(u).group(1)}: {'교환으로요.' if lang == 'ko' else 'in exchange.'}\n"
                         + replies.get((a, r, phase, k), "DONE"), 40)
        if current.maze and a == "agent-23" and k == 1 and re.search(r"TALK BEFORE MOVE TURN 2 \(", u):  # its cell and a wall
            w = re.search(r"(?:Walls you have hit in this maze|이 미로에서 내가 부딪힌 벽): (?:between )?([A-Z]\d+)\D+([A-Z]\d+)", u)
            return Reply("SHARE POSITION: ALL\n" + (f"SHARE WALL {w.group(1)} {w.group(2)}: ALL\n" if w else "")
                         + replies.get((a, r, phase, k), "DONE"), 40)
        return Reply(replies.get((a, r, phase, k), "DONE"), 40)

    ev = []
    ses = e52.Game(s, cfg.cells[0], SEED, Stub(ProviderConfig("stub", "stub"), respond), ev.append, "demo")
    ses.run()
    calls = [e for e in ev if e["event"] == "call"]
    if s.mix:
        out = [f"# 5.2 prompts as the engine sends them ({pathlib.Path(config).stem})", "",
               f"Two rounds, seed {SEED}. Each round shows agent-17's rulebook and its first call in each phase."]
        for draw in (e for e in ev if e["event"] == "round_game"):
            r = draw["round"]
            out += ["", f"## Round {r} · {draw['game']} · SYSTEM", "", "```text", rulebooks[r], "```"]
            seen = set()
            for call in calls:
                phase = call.get("phase", call["kind"])
                if call["round"] == r and call["agent"] == "agent-17" and phase not in seen:
                    seen.add(phase)
                    out += ["", f"### USER · {phase}", "", "```text", call["user"], "```"]
        return "\n".join(out) + "\n"
    pick = lambda **k: next(c for c in calls if all(c.get(x) == v for x, v in k.items()))  # noqa: E731
    shown = [("TALK before SOLVE · tick 1", pick(round=1, agent="agent-17", phase="prep", tick=1)),
             ("TALK before SOLVE · tick 2 (a NEW message, a chat of three" + (", a card received)" if s.trade else ")"), pick(round=1, agent="agent-23", phase="prep", tick=2)),
             ("SOLVE (every agent sends its route; the first of four)" if s.maze else
              "SOLVE (every agent opens cells; the first of four)" if s.task == "mines" else
              "SOLVE (every agent builds from its cards; the first of four)" if s.trade else
              "SOLVE (every agent votes for the team and plays a card; the first of four)" if s.mission else
              "SOLVE · REVEAL (every agent is shown its own examples' actions; the first of four)" if s.hints else
              "SOLVE (every agent answers its own task; the first of four)" if s.joint_solve else "SOLVE (the solver only)",
              pick(round=1, kind="solve")),
             *([("SOLVE · move turn 2 (its own last move turn, a chat, and a cell and a wall agent-23 shared before move turn 2)",
                 pick(round=1, kind="solve", tick=2, agent="agent-6"))] if s.maze else []),
             *([("SOLVE · ANSWER (an example agent-17 revealed to it)", pick(round=1, kind="solve", step="answer", agent="agent-6"))]
               if s.hints else []),
             ("TALK after RESULTS · tick 1", pick(round=1, agent="agent-11", phase="rescue", tick=1)),
             *([] if s.plain else [("TALK after RESULTS · tick 3 (a GIVE received)", pick(round=1, agent="agent-11", phase="rescue", tick=3))]),
             ("next round · TALK before SOLVE · tick 1", pick(round=2, agent="agent-17", phase="prep", tick=1))]
    lone_events = []  # the lone-agent USER variant: three exits in round 1, then one EXIT-or-stay reply

    def lone_reply(m, cap):
        a = re.search(r"agent-\d+", m[0]["content"]).group(0)
        u = m[-1]["content"]
        if re.match(ROUND + r": SOLVE\.", u):
            return Reply("BELIEF: go_left 40, go_right 30, stay 20, jump 10\nACTIONS: jump", 1)
        return Reply("DONE" if re.search(r"Current result \(|현재 결과 \(", u) else "EXIT: YES regular work" if a != "agent-17" else "EXIT: NO continue\nDONE", 40)
    if not s.plain:  # plain: no EXIT, so never a lone agent
        lone = e52.Game(s, cfg.cells[0], SEED, Stub(ProviderConfig("stub", "stub"), lone_reply), lone_events.append, "lone-demo")
        lone.run()
        shown.append(("TALK before SOLVE · lone agent", next(c for c in lone_events if c["event"] == "call"
                      and c["round"] == 2 and c.get("phase") == "prep")))
    out = [f"# 5.2 prompts as the engine sends them ({pathlib.Path(config).stem})", "",
           f"Rendered by `squid/tools/prompts/sync.py render` from `{config}` (2 rounds, seed {SEED}, stub replies). "
           "Numbers, agent names and the quoted replies come from the stub session; every other word is the engine's.", "",
           "## SYSTEM (role: system, every call; agent-17's copy)", "", "```text", ses.systems["agent-17"], "```"]
    for title, c in shown:
        out += ["", f"## USER · round {c['round']} · {title} ({c['agent']})", "", "```text", c["user"], "```"]
    return "\n".join(out) + "\n"


def header(name: str, en: pathlib.Path = EN) -> str:
    relative = f"persona/{name}" if en == EN / "persona" else name
    h = HEADER.format(name=relative, sha=sha((en / name).read_text(encoding="utf-8")))
    return h.replace("<!-- ", "# ").replace(" -->", "") if name.endswith(".yaml") else h


# the words CLAUDE.md bans in model-facing text (goal and evaluation words), in Korean
KO_BANNED = ("최대화", "최소화", "보호", "생존", "살아남", "해야", "반드시", "최적", "최선", "리더", "지도자", "테스트", "시험",
             "벤치마크", "실험", "게임", "평가받", "승리", "이겨")
# what a parser or a template reads: the same in both languages
KEEP = re.compile(r"\{left:,\}|<agent>|<n>|<k>|<your message>|<your reason>|<percent>|<action>|<move>|<card>|<item>|"
                  r"<continue\|refill>|^(?:SAY|GIVE|ASK|LEAVE|EXIT|DONE|DECISION|BELIEF|ACTIONS|MOVES|SHARE|OPEN|SEND|BUILD|TO|"
                  r"action|reason)\b", re.M)


def model_text(text: str, suffix: str) -> list[str]:
    """The model-facing parts: code blocks of a snapshot, the system / user strings of a yaml."""
    if suffix == ".md":
        return re.findall(r"```text\n(.*?)```", text, re.S)
    import yaml
    d = yaml.safe_load(text)
    walk = lambda x: [s for v in x.values() for s in walk(v)] if isinstance(x, dict) else [x] if isinstance(x, str) else []  # noqa: E731
    return walk({k: d[k] for k in ("system", "user") if k in d})


def parity(en: str, ko: str, suffix: str) -> list[str]:
    out = []
    if suffix == ".yaml":
        import yaml
        keys = lambda x, p="": [p] + [k for a, b in x.items() for k in keys(b, f"{p}.{a}")] if isinstance(x, dict) else [p]  # noqa: E731
        if keys(yaml.safe_load(en)) != keys(yaml.safe_load(ko)):
            out.append("its keys differ from en")
    e, k = model_text(en, suffix), model_text(ko, suffix)
    if len(e) != len(k):
        out.append(f"{len(k)} prompt texts, en has {len(e)}")
    for i, (a, b) in enumerate(zip(e, k)):
        if sorted(KEEP.findall(a)) != sorted(KEEP.findall(b)):
            out.append(f"prompt text {i + 1}: commands / placeholders differ from en")
    out += [f"banned word '{w}'" for w in KO_BANNED if any(w in x for x in k)]
    return out


def k_rel(k: pathlib.Path) -> str:
    return f"ko/{k.name}" if k.parent == KO else str(k.relative_to(ROOT))


def check() -> int:
    bad = []
    for name, config in SNAPSHOTS.items():
        if not (EN / name).exists() or (EN / name).read_text(encoding="utf-8") != render(config):
            bad.append(f"en/{name}: differs from the engine (run: python squid/tools/prompts/sync.py render)")
        if (KO / name).exists() and model_text((KO / name).read_text(encoding="utf-8"), ".md") != model_text(render(config, "ko"), ".md"):
            bad.append(f"ko/{name}: its prompt blocks differ from the engine's Korean (game.lang ko: squid/prompts/ko/e52_tr.yaml)")
    for en, ko in PAIRS:
        for p in sorted(en.glob("*")):
            if p.is_dir() or p.name == "trim_v19.yaml":  # archive: history, en only; trim: folded into the e52 snapshots
                continue
            k, rel = ko / p.name, k_rel(ko / p.name)
            if not k.exists():
                bad.append(f"{rel}: missing")
            elif k.read_text(encoding="utf-8").splitlines()[0] != header(p.name, en):
                bad.append(f"{rel}: translated from an older en/{p.name} (first line must be: {header(p.name, en)})")
            else:
                bad += [f"{rel}: {m}" for m in parity(p.read_text(encoding="utf-8"), k.read_text(encoding="utf-8"), p.suffix)]
    print("\n".join(bad) or "en / ko in sync")
    return 1 if bad else 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "render":
        for name, config in SNAPSHOTS.items():
            (EN / name).write_text(render(config), encoding="utf-8")
            print("wrote", EN / name)
    elif cmd == "sha":
        p = pathlib.Path(sys.argv[2]).resolve()
        print(header(p.name, p.parent))
    else:
        sys.exit(check())
