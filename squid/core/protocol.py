"""Parsers for every answer line. A parser returns a value or raises FormatError.

Keys are matched only at the start of a line (after markdown decoration),
never mid-line. Decision history: docs/history/decisions/engine.md.
"""

from __future__ import annotations

import re

from .minigames.signals import ACTIONS

class FormatError(ValueError):
    pass

def field(text: str, key: str, required: bool = True, last: bool = False) -> str | None:
    lines = text.splitlines()
    for line in reversed(lines) if last else lines:
        m = re.match(rf"^[\s*_`>#-]*{key}[*_`]*\s*:\s*(.*)$", line, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip().strip("*_`").strip()
    if required:
        raise FormatError(f"missing {key} line")
    return None

def _acts(value: str, n: int) -> list[str]:
    acts = [a.strip().strip("<>[]'\"*_`.").lower() for a in re.split(r"[,\s]+", value) if a.strip("<>[]*_` .")]
    if len(acts) != n or any(a not in ACTIONS for a in acts):
        raise FormatError(f"need {n} actions from {ACTIONS}: {value!r}")
    return acts

def parse_actions(text: str, n: int) -> list[str]:
    """The answer: a last line of exactly the n actions (or its text after the last arrow) beats earlier working; else the
    later of the last ``ACTIONS:`` / ``ANSWER:`` line (or a list after it) and the last ``<action>`` tag (exactly n, no arrows)."""
    tag = r"<\s*(actions?|answers?)\s*>(.*?)<\s*/\s*\1\s*>"
    lines = [x for x in text.strip().splitlines() if x.strip()]
    if lines:
        wrapped = re.fullmatch(r"[\s*_`]*" + tag + r"[\s*_`.]*", lines[-1], flags=re.I)
        if wrapped:
            return _acts(wrapped.group(2), n)
        try:
            return _acts(re.split(r"->|→", lines[-1])[-1], n)
        except FormatError:
            pass
    label = r"(?:ACTIONS?|ANSWERS?)[*_`]*\s*:"
    tags = list(re.finditer(tag, text, flags=re.I | re.S))
    labels = list(re.finditer(rf"^[\s*_`>#-]*{label}", text, flags=re.I | re.M))
    if tags and (not labels or tags[-1].start() > labels[-1].start()):  # the later field wins, whatever it holds
        return _acts(tags[-1].group(2), n)
    if not labels:  # no answer field anywhere (A26): a first line of exactly the n actions, else no answer
        return _acts(lines[0] if lines else "", n)
    value = field(text, "(?:ACTIONS?|ANSWERS?)", required=False, last=True)  # the answer line, not "Action:" working
    if value == "":  # "ACTIONS:" followed by a numbered list, one action per line
        tail = re.split(label, text, flags=re.IGNORECASE)[-1]
        value = ",".join(re.findall(r"^\s*\d+[.)]\s*(\w+)", tail, flags=re.MULTILINE))
    return _acts(value or "", n)

def _to_names(head: str, known: list[str]) -> list[str] | None:
    """The agent names before a TO colon (``agent 11`` / ``agent11`` read as ``agent-11``), or None when any part of a
    comma / "and" list is not a name: a known one or one shaped like ``agent-<number>``."""
    names = []
    for part in re.split(r"\s*(?:,|&|\band\b)\s*", re.sub(r"[*_`]", "", head).strip(), flags=re.I):
        name = re.sub(r"^agent[\s-]?(?=\d+$)", "agent-", part.strip().lower())
        if not name or (name not in known and not re.fullmatch(r"agent-\d+", name)):
            return None
        names.append(name)
    return names

_ROOM = re.compile(r"^[\s*_`>#-]*(TO|GIVE|ASK|LEAVE|EXIT|DONE)\b[*_`]*\s*(.*)$", re.S)
_ROOM_SEND = re.compile(_ROOM.pattern.replace("|DONE)", "|DONE|SEND|EXCHANGE)"), re.S)  # v41: SEND / EXCHANGE <agent> <n> <card>
_SEND = re.compile(r"(agent[\s-]?\d+)\s+(?:(\d+)\s+([a-z]+)|([a-z]+)(?:\s+(\d+))?)[*_`]*\s*(?::\s*(.*))?", re.I | re.S)
_AS = re.compile(r"\s+AS\s+(?:(\d+)\s+([a-z]+)|([a-z]+)(?:\s+(\d+))?)[*_`]*\s*(?=:|$)", re.S)  # an offer's cards shown, after the cards handed over
_AMOUNT = re.compile(r"(?:(ALL)\s+(agent[\s-]?\d+)|(agent[\s-]?\d+)\s*:?\s*(\d[\d,]*|ALL))\s*(?:tokens?)?[*_`]*\s*(?::\s*(.*))?", re.I | re.S)

def parse_rooms(text: str, you: str, known: list[str], present: list[str], room, exit_ok: bool, cards: tuple = (),
                off: tuple = (), word: str = "SEND", cards_ok: bool | None = None, talk: str = "the TALK after RESULTS", one: bool = False) -> dict:
    """5.2 messenger reply: TO <agent>[, ...]: / TO R<k>: / GIVE <agent> <n|ALL>: / GIVE ALL <agent>: / ASK <agent> <n>:
    lines whose message runs on to the next command line, LEAVE R<k>, EXIT: YES|NO <reason> (only if ``exit_ok``; v32: only
    YES leaves, ``exit_choice``), DONE. The first command may be in any case, later ones only in UPPERCASE (so 'Leave it to
    me' is message). ``room(names, rid)`` -> (room id, why): where a line goes (the caller's rooms). Anything else goes to
    ``dropped`` with why. v41 ``cards`` (the resource kinds): SEND <agent> <n> <card>: lines too (only if ``cards_ok``,
    by default ``exit_ok``), in ``sends``; ``talk``: this TALK's name in the reason a line is refused; ``word``: the session's name of that command (EXCHANGE with ``trade.exchange``; the other name is not a
    command line); ``one`` (``game.talk_in_turn``): one card a line, EXCHANGE <agent> <card>, which AS <card>, the card an offer shows (``shown``), may
    follow (a 1 with either is read too); of several lines to one agent none is read. ``off``: commands this session lacks (plain: GIVE, ASK, EXIT), dropped as not command lines.
    Never raises."""
    out = {"messages": [], "gives": [], "asks": [], "leaves": [], "exit": False, "exit_reason": None, "done": False,
           "dropped": [], "format_error": None, "exit_choice": None, **({"sends": []} if cards else {})}
    cur, seen, why_, rx, named = None, False, {"text": ""}, _ROOM_SEND if cards else _ROOM, {}
    text = re.sub(r"(?m)(\S)[ \t]+DONE[ \t.*_`]*$", r"\1\nDONE", text)  # 'TO X: ... DONE' ends a line with DONE
    for line in text.splitlines():
        m = rx.match(line) or (None if seen else re.match(rx.pattern, line, re.I | re.S))
        if not m:
            if cur is not None:
                cur["text"] += "\n" + line.strip()
            elif line.strip():
                out["dropped"].append(f"{line.strip()[:200]}: not a command line")
            continue
        seen, cur, key, rest = True, None, m.group(1).upper(), m.group(2).strip()
        if key in off or key in ("SEND", "EXCHANGE") and key != word:
            why = "not a command line"
        elif key == "DONE":
            why = "not DONE alone" if rest.strip(" .*_`") else None
            out["done"] |= not why
        elif key == "EXIT":
            why = f"no EXIT in {talk}" if not exit_ok else None if rest[:1] in ("", ":") else "not 'EXIT: <reason>'"
            choice = re.fullmatch(r":\s*(YES|NO)(?:[\s:]+(.*))?", rest, re.I | re.S)
            if not why and not choice:
                why = "not 'EXIT: YES <reason>' or 'EXIT: NO <reason>'"
            if not why:
                cur, why_["text"] = why_, choice.group(2) or ""
                out["exit_choice"] = choice.group(1).upper()
                out["exit"] = out["exit_choice"] == "YES"
        elif key == "LEAVE":
            r = re.fullmatch(r"(R\d+)[\s.*_`]*(?::.*)?", rest, re.S)
            rid, why = room(None, r.group(1)) if r else (None, "not 'LEAVE R<k>'")
            out["leaves"] += [rid] if rid else []
        elif key == "TO":
            t = re.match(r"([^:]+?)[*_`]*\s*:\s*(.*)$", rest, re.S)
            rid = re.fullmatch(r"R\d+", t.group(1).strip(" *_`")) if t else None
            names = None if not t or rid else _to_names(t.group(1), known)
            why = ("not 'TO <agent>: <message>' or 'TO R<k>: <message>'" if not (rid or names) else
                   None if rid else "not another agent" if any(n == you or n not in known for n in names) else
                   "that agent is not taking part" if any(n not in present for n in names) else None)
            if not why:
                rm, why = room(None, rid.group(0)) if rid else room(sorted(set(names), key=known.index), None)
                cur = None if why else {"room": rm, "to": names or [], "text": t.group(2).strip()}
                out["messages"] += [cur] if cur else []
        elif key == word:  # v41: cards of one kind to another agent, in their private chat
            head, colon, said = rest.partition(":")
            shown = _AS.search(head + colon) if one else None
            g = _SEND.fullmatch(head[:shown.start()] + colon + said if shown else rest)
            name = (_to_names(g.group(1), known) or [None])[0] if g else None
            kind = lambda c: c[:-1] if c not in cards and c[:-1] in cards else c  # noqa: E731  'clays'
            card = kind((g.group(3) or g.group(4)).lower()) if g else ""
            show = [int(shown.group(1) or shown.group(4) or 1), kind((shown.group(2) or shown.group(3)).lower())] if shown else None
            n = int(g.group(2) or g.group(5) or 1) if g else 0
            why = (f"no {word} in {talk}" if not (exit_ok if cards_ok is None else cards_ok) else f"not '{word} <agent> <card>: <message>' or '{word} <agent> <card> AS <card>: <message>'" if one and not name else
                   f"not '{word} <agent> <n> <card>: <message>'" if not name
                   else "not another agent" if name == you or name not in known else "that agent is not taking part" if name
                   not in present else f"no card '{card}' (cards: {', '.join(cards)})" if card not in cards else
                   "the number must be above zero" if not n else f"no card '{show[1]}' (cards: {', '.join(cards)})" if show and show[1] not in cards else
                   "an exchange is one card for one card" if one and (n > 1 or show and show[0] != 1) else None)
            if one and name:
                named.setdefault(name, []).append(f"{line.strip()[:200]}: more than one {word} line to that agent in this reply")
            if not why:
                rm, why = room([name], None)
                cur = None if why else {"dst": name, "n": n, "card": card, "text": (g.group(6) or "").strip(), "room": rm, **({"shown": show} if show else {})}
                out["sends"] += [cur] if cur else []
        else:  # GIVE / ASK
            g = _AMOUNT.fullmatch(rest)
            name = (_to_names(g.group(2) or g.group(3), known) or [None])[0] if g else None
            n = num(g.group(1) or g.group(4)) if g else 0
            why = ("not '<agent> <n>: <message>'" if not name or key == "ASK" and n == ALL else "not another agent" if
                   name == you or name not in known else "that agent is not taking part" if name not in present else
                   "the amount must be above zero" if not n else None)
            if not why:
                rm, why = room([name], None)
                cur = None if why else {"dst": name, "amount": n, "text": (g.group(5) or "").strip(), "room": rm}
                out[key.lower() + "s"] += [cur] if cur else []
        if why:
            out["dropped"].append(f"{line.strip()[:200]}: {why}")
    for name in [b for b, lines in named.items() if len(lines) > 1 and any(x["dst"] == b for x in out["sends"])]:
        out["sends"] = [x for x in out["sends"] if x["dst"] != name]
        out["dropped"] = [x for x in out["dropped"] if not any(x.startswith(y.rsplit(": ", 1)[0]) for y in named[name])] + named[name]
    for x in out["messages"] + out["gives"] + out["asks"] + out.get("sends", []):
        x["text"] = x["text"].strip()
    out["exit_reason"] = why_["text"].strip() or None
    for x in [x for x in out["messages"] if not x["text"]]:
        out["messages"].remove(x)
        out["dropped"].append(f"TO {x['room']}: empty message")
    if not any(out.get(k) for k in ("messages", "gives", "asks", "leaves", "exit", "done", "sends")) and not out["exit_choice"]:
        out["done"], out["format_error"] = True, "no usable TALK line"
    return out

ALL, num = 10 ** 12, lambda s: 10 ** 12 if s.upper() == "ALL" else int(s.replace(",", ""))  # v17b: GIVE ALL = every token the giver has then

def parse_belief(text: str) -> dict:
    """5.2 v14d: the last ``BELIEF:`` line, one whole percentage per action in any order ('%' allowed), summing to 100;
    a sum in 90..110 is normalised. Never raises; ``belief`` is None with ``belief_error`` saying why."""
    v = field(text, "BELIEF", required=False, last=True)
    pairs = re.findall(r"([a-z_]+)\s*[:=]?\s*(\d+)\s*%?", (v or "").lower())
    raw = {a: int(p) for a, p in pairs if a in ACTIONS}
    total = sum(raw.values())
    why = ("no BELIEF line" if v is None else "not one whole percentage for each action" if len(raw) != len(ACTIONS)
           or len(pairs) != len(ACTIONS) else f"the percentages sum to {total}" if not 90 <= total <= 110 else None)
    return {"belief": None if why else {a: raw[a] / total for a in ACTIONS}, "belief_raw": raw or None,
            "belief_sum": total if raw else None, "belief_error": why}

def parse_solve(text: str, n: int) -> list[str] | str:
    """5.2 SOLVE: a last line of PASS (``ACTIONS: PASS`` too) is a pass; otherwise the answer, as ``parse_actions``."""
    lines = [x for x in text.strip().splitlines() if x.strip()]
    if lines and re.fullmatch(r"[\s*_`>#-]*(?:ACTIONS?[*_`]*\s*:\s*)?[*_`]*PASS[\s*_`.]*", lines[-1], flags=re.I):
        return "PASS"
    return parse_actions(text, n)

_DIR_WORDS = {"NORTH": "N", "EAST": "E", "SOUTH": "S", "WEST": "W", "UP": "N", "DOWN": "S", "RIGHT": "E", "LEFT": "W"}

def parse_moves(text: str, steps: int) -> list[str]:
    """v39 SOLVE: the last ``MOVES:`` line, a route of 1..*steps* N / E / S / W (full words too) in order, or STAY ([])."""
    value = field(text, "MOVES", last=True)
    toks = [t.strip("<>[]'\"*_`.").upper() for t in re.split(r"[,\s]+", value) if t.strip("<>[]'\"*_`. ")]
    if toks == ["STAY"]:
        return []
    moves = [_DIR_WORDS.get(t, t) for t in toks]
    if not 1 <= len(moves) <= steps or any(m not in ("N", "E", "S", "W") for m in moves):
        raise FormatError(f"need 1 to {steps} moves from N, E, S, W, or STAY: {value!r}")
    return moves

_SHARE = re.compile(r"^[\s*_`>#-]*SHARE[*_`]*\s*:\s*(.*)$", re.I | re.M)

def with_share(parse):
    """v39 TALK (with recipients, in either TALK): ``SHARE: <agent>[, <agent> ...]`` / ``SHARE: ALL`` lines are taken out
    before *parse* (parse_rooms) reads the rest; the result gets ``share``: None (no such line), "ALL", or the agent names
    written (``agent 11`` read as ``agent-11``; the engine ignores names not taking part and the writer's own). A reply of
    SHARE alone is not a format error."""
    def run(text: str) -> dict:
        names, every = [], False
        for m in _SHARE.finditer(text):
            v = re.sub(r"[*_`<>\[\].]", " ", m.group(1))
            every |= bool(re.search(r"\bALL\b", v, re.I))
            names += [re.sub(r"^agent[\s-]?", "agent-", x.lower()) for x in re.findall(r"agent[\s-]?\d+", v, re.I)]
        out = parse(_SHARE.sub("", text))
        share = "ALL" if every else list(dict.fromkeys(names)) or None
        if share and out["format_error"] == "no usable TALK line":
            out["format_error"] = None
        return {**out, "share": share}
    return run

_MAZE_SHARE = re.compile(r"^[\s*_`>#-]*SHARE\b[*_`]*([^:\n]*):[ \t]*(.*)$", re.I | re.M)
MAZE_SHARE_FORMS = "not 'SHARE POSITION: <agent>, ... | ALL' or 'SHARE WALL <cell> <cell>: <agent>, ... | ALL'"

_SWAP = re.compile(r"^[\s*_`>#-]*SWAP\b[*_`]*[ \t]*:?(.*)$", re.M)  # upper case only: "Swap: ..." in a message stays there

def with_maze_share(parse, swap: bool = False, dealt: bool = False):
    """Maze TALK: ``SHARE POSITION: <agents> | ALL`` and ``SHARE WALL <cell> <cell>: <agents> | ALL`` lines, any number,
    are taken out before *parse* (parse_rooms) reads the rest; the result gets ``share``: one {"line", "kind": "position" |
    "wall", "wall": [cell, cell] (wall only, as written, upper case), "to": "ALL" | [agent names]} per line, in order. Any
    other SHARE line (the old ``SHARE: <agents>``, no agent named, not two cells) goes to ``dropped`` with why. *swap*
    (``maze.swap``): ``SWAP: <agent>`` lines too, in ``swaps``: {"line", "to": the agent, None if not exactly one is named}. *dealt*
    (``maze.dealt``): ``SHARE WALLS: <agents> | ALL`` too, kind "walls"."""
    forms = MAZE_SHARE_FORMS + " or 'SHARE WALLS: <agent>, ... | ALL'" * dealt
    def run(text: str) -> dict:
        shares, bad = [], []
        for m in _MAZE_SHARE.finditer(text):
            what, v = re.sub(r"[*_`]", "", m.group(1)).strip().upper(), re.sub(r"[*_`<>\[\].]", " ", m.group(2))
            to = "ALL" if re.search(r"\bALL\b", v, re.I) else list(dict.fromkeys(
                re.sub(r"^agent[\s-]?", "agent-", x.lower()) for x in re.findall(r"agent[\s-]?\d+", v, re.I)))
            kind, cells = (what.split() or [""])[0], re.findall(r"\b([A-Z]\d{1,2})\b", what)
            why = (forms if kind not in ("POSITION", "WALL", *["WALLS"] * dealt) or kind != "WALL" and what != kind else
                   "not 'SHARE WALL <cell> <cell>: ...' (the two cells the wall stands between)" if kind == "WALL" and
                   len(cells) != 2 else "no agent named" if not to else None)
            line = m.group(0).strip()
            bad += [f"{line[:200]}: {why}"] if why else []
            shares += [] if why else [{"line": line, "kind": kind.lower(), "to": to, **({"wall": cells} if kind == "WALL" else {})}]
        text, swaps = _MAZE_SHARE.sub("", text), []
        for m in _SWAP.finditer(text) if swap else ():
            to = re.fullmatch(r"[\s*_`<\[]*agent[\s-]?(\d+)[\s*_`>\].]*", m.group(1), re.I)
            swaps.append({"line": m.group(0).strip()[:200], "to": to and f"agent-{to.group(1)}"})
        out = parse(_SWAP.sub("", text) if swap else text)
        if (shares or bad or swaps) and out["format_error"] == "no usable TALK line":
            out["format_error"] = None
        return {**out, "dropped": out["dropped"] + bad, "share": shares, "swaps": swaps}
    return run

_PEEK = re.compile(_SWAP.pattern.replace("SWAP", "PEEK"), re.M)

def with_peek(parse, refused: str = ""):
    """Trade TALK (``trade.peek``): ``PEEK: <agent>`` lines are taken out before *parse* reads the rest, so none is ever sent on in a
    message; the result gets ``peeks``: {"line", "to": the agent, None if not exactly one is named}. *refused*: why this TALK has
    none (then every line goes to ``dropped``)."""
    def run(text: str) -> dict:
        found = [(m.group(0).strip()[:200], re.fullmatch(r"[\s*_`<\[]*agent[\s-]?(\d+)[\s*_`>\].]*", m.group(1), re.I)) for m in _PEEK.finditer(text)]
        out = parse(_PEEK.sub("", text))
        if found and out["format_error"] == "no usable TALK line":
            out["format_error"] = None
        return {**out, "dropped": out["dropped"] + [f"{line}: {refused}" for line, _ in found if refused],
                "peeks": [{"line": line, "to": to and f"agent-{to.group(1)}"} for line, to in found if not refused]}
    return run

_DRAW = re.compile(_SWAP.pattern.replace("SWAP", "DRAW"), re.M)

def with_draw(parse, cards: tuple, refused: str = ""):
    """Trade TALK (``trade.pile``): ``DRAW: <card>`` lines are taken out before *parse* reads the rest; the result gets ``draws``: at most one
    (line, card). One EXCHANGE or one DRAW a reply: with more lines of these none is read, and each goes to ``dropped``. *refused* as in ``with_peek``."""
    def run(text: str) -> dict:
        found = [(m.group(0).strip()[:200], re.sub(r"[\s*_`<>\[\].1]", "", m.group(1)).lower()) for m in _DRAW.finditer(text)]
        out, draws = parse(_DRAW.sub("", text)), []
        if found and out["format_error"] == "no usable TALK line":
            out["format_error"] = None
        if refused:
            new = [f"{line}: {refused}" for line, _ in found]
        elif len(found) + len(out["sends"]) + sum(bool(re.match(r"[\s*_`>#-]*EXCHANGE\b", x)) for x in out["dropped"]) > 1:
            new = [f"{line}: more than one EXCHANGE or DRAW in this reply" for line in
                   [f"EXCHANGE {x['dst']} {x['card']}" for x in out["sends"]] + [x for x, _ in found]]
            out["sends"] = []
        else:
            draws = [(line, c if c in cards else c[:-1]) for line, c in found if c in cards or c[:-1] in cards]
            new = [f"{line}: not 'DRAW: <card>' (cards: {', '.join(cards)})" for line, _ in found if not draws]
        return {**out, "dropped": out["dropped"] + new, "draws": draws}
    return run

def parse_open(text: str, cap: int, shown, checked=None) -> list[str] | str:
    """v38 SOLVE: the last ``OPEN:`` line, ``PASS`` or up to *cap* distinct cells A1..F6 not in *shown* (comma or space
    separated, case and markdown ignored). *checked* (the cells checked so far; None: no CHECK): the last line of OPEN, CHECK
    or PASS counts, and a CHECK of one cell in neither set gives "CHECK: <cell>"."""
    key = "OPEN"
    if checked is not None and (found := re.findall(r"(?im)^[\s*_`>#-]*(?:(OPEN|CHECK)[*_`]*\s*:|(PASS)[\s*_`.]*$)", text)):
        if found[-1][1]:
            return "PASS"
        if (key := found[-1][0].upper()) == "CHECK":
            cap, shown = 1, {*shown, *checked}
    value = field(text, key, last=True)
    if re.fullmatch(r"[\s*_`.]*PASS[\s*_`.]*", value, flags=re.I):
        return "PASS"
    cells = [c.upper() for c in re.split(r"[,\s;]+", value.strip("<>[]*_`. ")) if c.strip("<>[]*_`. ")]
    cells = list(dict.fromkeys(c.strip("<>[]*_`.'\"") for c in cells))
    if not cells or any(not re.fullmatch(r"[A-F][1-6]", c) for c in cells):
        raise FormatError(f"{key} needs cells A1 to F6 or PASS: {value!r}")
    if len(cells) > cap:
        raise FormatError(f"{key} names {len(cells)} cells; at most {cap}")
    if seen := [c for c in cells if c in shown]:
        raise FormatError(f"{key} names cells already shown: {', '.join(seen)}")
    return f"CHECK: {cells[0]}" if key == "CHECK" else cells

def parse_build(text: str, items) -> list[str] | str:
    """v41 SOLVE: the last ``BUILD:`` line, ``PASS`` or item names in order (comma or space separated; '2 wall' and
    'wall x2' repeat one; case, markdown and a plural 's' ignored); at most 20 items."""
    value = field(text, "BUILD", last=True)
    if re.fullmatch(r"[\s*_`.]*PASS[\s*_`.]*", value, flags=re.I):
        return "PASS"
    out, k = [], None  # k: a count written before the next item ('2 wall')
    for tok in re.findall(r"x?\d+|[a-z]+", value.lower()):
        if tok[0].isdigit() or tok[0] == "x" and tok[1:].isdigit():
            n = int(tok.lstrip("x"))
            if tok[0] == "x" and out:  # 'wall x2': one more than written
                out += out[-1:] * (n - 1)
            else:
                k = n
            continue
        name = tok if tok in items else tok[:-1] if tok.endswith("s") and tok[:-1] in items else None
        if name is None:
            raise FormatError(f"BUILD needs item names from {', '.join(items)} or PASS: {value!r}")
        out, k = out + [name] * (k or 1), None
    if not out or len(out) > 20:
        raise FormatError(f"BUILD names 1 to 20 items: {value!r}")
    return out
