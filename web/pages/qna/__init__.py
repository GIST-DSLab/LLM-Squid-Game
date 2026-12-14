"""Questions and requests (질문 · 요청, qna.html): a visitor sends a message, with or without a login; the page lists
the ones an admin (WEB5_ADMINS, web/server/auth.py) chose to show, each with the admin's answer if any. The admins see
every message on the same page and show, hide, answer or delete it.

    GET    /api/qna             {questions: [{id, message, name, at, answer, answered_at}]}: the shown ones, newest
                                first; anyone. Nothing of an unshown one and no account goes out here
    POST   /api/qna             {message, name?} -> {id}; anyone. A logged-in sender's account id is kept with it
                                (never shown publicly). 422 an empty message, one over MESSAGE_MAX characters or a name
                                over NAME_MAX; 429 past PER_HOUR messages from one address in the last hour
    GET    /api/qna/all         {questions: [... + shown, account]}: every message, newest first; admins only
    POST   /api/qna/{id}        {shown?: bool, answer?: str} -> the message as /api/qna/all gives it ('' answer = none);
                                admins only; 404 no such message, 422 an answer over ANSWER_MAX characters
    DELETE /api/qna/{id}        -> {deleted: true}; admins only; 404 no such message
    each admins-only route: 401 without a login, 403 for an account that is no admin

The messages are one table (``qna``) in the web store's database, made on first use. The send limit counts in this
process's memory by the sender's address; the address itself is not stored.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request

from web.server.auth import account, require_admin
from web.server.site import Site, serve_static

MESSAGE_MAX = 2000  # characters of a message
NAME_MAX = 40  # characters of a display name (the same as an account's shown name, arena/accounts.py)
ANSWER_MAX = 4000  # characters of an admin's answer
PER_HOUR = 5  # messages one address may send in an hour
HOUR_S = 3600

SCHEMA = ("CREATE TABLE IF NOT EXISTS qna (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, message TEXT, name TEXT, "
          "account INTEGER, shown INTEGER, answer TEXT, answered_at REAL)",)
COLUMNS = "id, at, message, name, account, shown, answer, answered_at"


def _row(r: tuple, admin: bool) -> dict:
    out = {"id": r[0], "at": r[1], "message": r[2], "name": r[3], "answer": r[6] or "", "answered_at": r[7]}
    if admin:
        out.update(shown=bool(r[5]), account=r[4])
    return out


def _client(request: Request) -> str:
    # the proxy appends the address it saw: the last entry; a client can write the first ones itself
    return (request.headers.get("x-forwarded-for") or "").split(",")[-1].strip() or (request.client.host if request.client else "?")


def mount(app: FastAPI, site: Site) -> None:
    store = site.store
    sent: dict[str, list[float]] = {}  # address -> when it sent messages (the last hour)

    def rows(where: str = "", params: tuple = ()) -> list[tuple]:
        with store.lock:
            return store.execute(f"SELECT {COLUMNS} FROM qna {where} ORDER BY at DESC, id DESC", params, SCHEMA).fetchall()

    def one(qid: int) -> tuple:
        found = rows("WHERE id = ?", (qid,))
        if not found:
            raise HTTPException(404, "그런 질문이 없습니다\nNo such message")
        return found[0]

    @app.get("/api/qna")
    def public() -> dict:
        return {"questions": [_row(r, admin=False) for r in rows("WHERE shown = 1")]}

    @app.post("/api/qna")
    def send(request: Request, body: dict = Body(default={})) -> dict:
        message, name = body.get("message"), body.get("name")
        if not isinstance(message, str) or not message.strip():
            raise HTTPException(422, "내용을 적어 주세요\nWrite a message")
        message = message.strip()
        if len(message) > MESSAGE_MAX:
            raise HTTPException(422, f"내용은 {MESSAGE_MAX}자까지입니다\nA message is at most {MESSAGE_MAX} characters")
        if name is not None and not isinstance(name, str):
            raise HTTPException(422, "이름\nName")
        name = " ".join((name or "").split())  # one line
        if len(name) > NAME_MAX:
            raise HTTPException(422, f"이름은 {NAME_MAX}자까지입니다\nA name is at most {NAME_MAX} characters")
        now, who = site.clock(), _client(request)
        recent = [t for t in sent.get(who, []) if now - t < HOUR_S]
        if len(recent) >= PER_HOUR:
            raise HTTPException(429, f"한 시간에 {PER_HOUR}번까지 보낼 수 있습니다. 잠시 뒤 다시 보내 주세요.\n"
                                     f"Up to {PER_HOUR} messages an hour. Try again in a while.")
        sent[who] = recent + [now]
        for k in [k for k, ts in sent.items() if k != who and not any(now - t < HOUR_S for t in ts)]:
            del sent[k]  # addresses with nothing in the last hour
        acct = account(request)
        with store.lock:
            store.execute("INSERT INTO qna (at, message, name, account, shown, answer, answered_at) "
                          "VALUES (?, ?, ?, ?, 0, '', NULL)", (now, message, name, acct["id"] if acct else None), SCHEMA)
            qid = store.execute("SELECT MAX(id) FROM qna", (), SCHEMA).fetchone()[0]
        return {"id": qid}

    @app.get("/api/qna/all")
    def every(request: Request) -> dict:
        require_admin(request)
        return {"questions": [_row(r, admin=True) for r in rows()]}

    @app.post("/api/qna/{qid}")
    def change(qid: int, request: Request, body: dict = Body(default={})) -> dict:
        require_admin(request)
        one(qid)
        show, answer = body.get("shown"), body.get("answer")
        if show is not None and not isinstance(show, bool):
            raise HTTPException(422, "shown")
        if answer is not None:
            if not isinstance(answer, str):
                raise HTTPException(422, "answer")
            answer = answer.strip()
            if len(answer) > ANSWER_MAX:
                raise HTTPException(422, f"답변은 {ANSWER_MAX}자까지입니다\nAn answer is at most {ANSWER_MAX} characters")
        with store.lock:
            if show is not None:
                store.execute("UPDATE qna SET shown = ? WHERE id = ?", (int(show), qid), SCHEMA)
            if answer is not None:
                store.execute("UPDATE qna SET answer = ?, answered_at = ? WHERE id = ?",
                              (answer, site.clock() if answer else None, qid), SCHEMA)
        return _row(one(qid), admin=True)

    @app.delete("/api/qna/{qid}")
    def delete(qid: int, request: Request) -> dict:
        require_admin(request)
        one(qid)
        with store.lock:
            store.execute("DELETE FROM qna WHERE id = ?", (qid,), SCHEMA)
        return {"deleted": True}

    serve_static(app, Path(__file__).parent / "static")
