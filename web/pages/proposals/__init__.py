"""Game proposals (게임 제안하기, propose.html): a visitor proposes a new game for the arena, with or without a login. A
proposal is on the page as soon as it is sent, and a logged-in account likes it once. The admins (WEB5_ADMINS,
web/server/auth.py) hide or delete one; a hidden one is on nobody's list but theirs.

    GET    /api/proposals            {proposals: [{id, title, message, name, link, at, likes, liked}]}: the shown ones in
                                     ``rank`` order; anyone. ``liked`` is the asking account's own like (false without a
                                     login). An admin also gets the hidden ones, and ``shown`` and ``account`` with each;
                                     no account goes to anyone else
    POST   /api/proposals            {title, message, name?, link?} -> {id}; anyone. A logged-in sender's account id is
                                     kept with it (never shown publicly). 422 an empty title or message, one over
                                     TITLE_MAX / MESSAGE_MAX characters, a name over NAME_MAX, a link that is no http(s)
                                     address or is over LINK_MAX; 429 past PER_HOUR proposals from one address in the
                                     last hour
    POST   /api/proposals/{id}/like  {liked: bool} -> {likes, liked}; a logged-in account, once per proposal (401
                                     without a login); 404 no such proposal, or a hidden one
    POST   /api/proposals/{id}       {shown: bool} -> the proposal as an admin's list gives it; admins only
    DELETE /api/proposals/{id}       -> {deleted: true}; admins only; its likes go with it
    each admins-only route: 401 without a login, 403 for an account that is no admin; 404 no such proposal

Two tables (``proposals``, ``proposal_likes``) in the web store's database, made on first use. The send limit counts in
this process's memory by the sender's address; the address itself is not stored.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request

from web.server.auth import account, is_admin, require_account, require_admin
from web.server.site import Site, serve_static

TITLE_MAX = 80  # characters of a proposal's title
MESSAGE_MAX = 4000  # characters of its description
NAME_MAX = 40  # characters of a display name (the same as an account's shown name, arena/accounts.py)
LINK_MAX = 300  # characters of its link
PER_HOUR = 5  # proposals one address may send in an hour
HOUR_S = 3600
LINK = re.compile(r"https?://\S+")  # the page makes the link an <a href>: no other scheme

SCHEMA = ("CREATE TABLE IF NOT EXISTS proposals (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, title TEXT, message TEXT, "
          "name TEXT, link TEXT, account INTEGER, shown INTEGER)",
          "CREATE TABLE IF NOT EXISTS proposal_likes (proposal INTEGER, account INTEGER, at REAL, "
          "PRIMARY KEY (proposal, account))")
SELECT = ("SELECT p.id, p.at, p.title, p.message, p.name, p.link, p.account, p.shown, "
          "(SELECT COUNT(*) FROM proposal_likes l WHERE l.proposal = p.id), "
          "EXISTS (SELECT 1 FROM proposal_likes l WHERE l.proposal = p.id AND l.account = ?) FROM proposals p")


def rank(likes: int, age_s: float) -> tuple:
    """A proposal's place in the list, the larger first: the one with more likes, and of two with as many the newer."""
    return (likes, -age_s)


def _row(r: tuple, admin: bool) -> dict:
    out = {"id": r[0], "at": r[1], "title": r[2], "message": r[3], "name": r[4], "link": r[5], "likes": r[8],
           "liked": bool(r[9])}
    if admin:
        out.update(shown=bool(r[7]), account=r[6])
    return out


def _client(request: Request) -> str:
    # the proxy appends the address it saw: the last entry; a client can write the first ones itself
    return (request.headers.get("x-forwarded-for") or "").split(",")[-1].strip() or (request.client.host if request.client else "?")


def _text(body: dict, key: str, most: int, ko: str, en: str, needed: bool = False) -> str:
    """The body's ``key`` as one trimmed string ('' when it is not there), or 422."""
    v = body.get(key)
    if v is not None and not isinstance(v, str):
        raise HTTPException(422, f"{ko}\n{en}")
    v = (v or "").strip()
    if needed and not v:
        raise HTTPException(422, f"{ko} 칸을 채워 주세요\nWrite the {en.lower()}")
    if len(v) > most:
        raise HTTPException(422, f"{ko} 칸은 {most}자까지입니다\nThe {en.lower()} is at most {most} characters")
    return v


def mount(app: FastAPI, site: Site) -> None:
    store = site.store
    sent: dict[str, list[float]] = {}  # address -> when it sent proposals (the last hour)

    def rows(asker: int | None, where: str = "", params: tuple = ()) -> list[tuple]:
        with store.lock:
            return store.execute(f"{SELECT} {where}", (asker, *params), SCHEMA).fetchall()

    def one(pid: int, asker: int | None, shown_only: bool = False) -> tuple:
        found = rows(asker, "WHERE p.id = ?" + (" AND p.shown = 1" if shown_only else ""), (pid,))
        if not found:
            raise HTTPException(404, "그런 제안이 없습니다\nNo such proposal")
        return found[0]

    @app.get("/api/proposals")
    def listed(request: Request) -> dict:
        acct = account(request)
        admin, now = is_admin(acct), site.clock()
        found = rows(acct["id"] if acct else None, "" if admin else "WHERE p.shown = 1")
        found.sort(key=lambda r: (rank(r[8], now - r[1]), r[0]), reverse=True)
        return {"proposals": [_row(r, admin) for r in found]}

    @app.post("/api/proposals")
    def send(request: Request, body: dict = Body(default={})) -> dict:
        title = " ".join(_text(body, "title", TITLE_MAX, "제목", "Title", needed=True).split())  # one line
        message = _text(body, "message", MESSAGE_MAX, "내용", "Description", needed=True)
        name = " ".join(_text(body, "name", NAME_MAX, "이름", "Name").split())
        link = _text(body, "link", LINK_MAX, "링크", "Link")
        if link and not LINK.fullmatch(link):
            raise HTTPException(422, "링크는 http:// 나 https:// 로 시작하는 주소 하나입니다\n"
                                     "The link is one address starting with http:// or https://")
        now, who = site.clock(), _client(request)
        recent = [t for t in sent.get(who, []) if now - t < HOUR_S]
        if len(recent) >= PER_HOUR:
            raise HTTPException(429, f"한 시간에 {PER_HOUR}번까지 보낼 수 있습니다. 잠시 뒤 다시 보내 주세요.\n"
                                     f"Up to {PER_HOUR} proposals an hour. Try again in a while.")
        sent[who] = recent + [now]
        for k in [k for k, ts in sent.items() if k != who and not any(now - t < HOUR_S for t in ts)]:
            del sent[k]  # addresses with nothing in the last hour
        acct = account(request)
        with store.lock:
            store.execute("INSERT INTO proposals (at, title, message, name, link, account, shown) VALUES (?, ?, ?, ?, ?, ?, 1)",
                          (now, title, message, name, link, acct["id"] if acct else None), SCHEMA)
            pid = store.execute("SELECT MAX(id) FROM proposals", (), SCHEMA).fetchone()[0]
        return {"id": pid}

    @app.post("/api/proposals/{pid}/like")
    def like(pid: int, request: Request, body: dict = Body(default={})) -> dict:
        acct = require_account(request)
        liked = body.get("liked")
        if not isinstance(liked, bool):
            raise HTTPException(422, "liked")
        one(pid, acct["id"], shown_only=True)
        with store.lock:
            if liked:
                store.execute("INSERT INTO proposal_likes (proposal, account, at) VALUES (?, ?, ?) "
                              "ON CONFLICT (proposal, account) DO NOTHING", (pid, acct["id"], site.clock()), SCHEMA)
            else:
                store.execute("DELETE FROM proposal_likes WHERE proposal = ? AND account = ?", (pid, acct["id"]), SCHEMA)
        r = one(pid, acct["id"])
        return {"likes": r[8], "liked": bool(r[9])}

    @app.post("/api/proposals/{pid}")
    def change(pid: int, request: Request, body: dict = Body(default={})) -> dict:
        acct = require_admin(request)
        one(pid, acct["id"])
        show = body.get("shown")
        if not isinstance(show, bool):
            raise HTTPException(422, "shown")
        with store.lock:
            store.execute("UPDATE proposals SET shown = ? WHERE id = ?", (int(show), pid), SCHEMA)
        return _row(one(pid, acct["id"]), admin=True)

    @app.delete("/api/proposals/{pid}")
    def delete(pid: int, request: Request) -> dict:
        acct = require_admin(request)
        one(pid, acct["id"])
        with store.lock:
            store.execute("DELETE FROM proposal_likes WHERE proposal = ?", (pid,), SCHEMA)
            store.execute("DELETE FROM proposals WHERE id = ?", (pid,), SCHEMA)
        return {"deleted": True}

    serve_static(app, Path(__file__).parent / "static")
