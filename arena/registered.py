"""Registered models (등록 모델), kept in the web store's database (table made on first use). Spec: 등록 모델.

A registered model is an Owner's OpenAI-compatible endpoint with its settings: display name, ``base_url``, model name,
an optional API key, an optional ``reasoning_effort``, and when the Owner agreed that its games are published. It is
registered only after one check call answers with ``usage.completion_tokens`` (arena.endpoint), and never changes
afterwards (other settings = a new registered model).

The API key is stored encrypted (Fernet) with a key made from ``WEB5_MODEL_KEY_SECRET``; no view below carries it, and
``base_url`` is only in the Owner's own view.

    RegisteredModels(store, clock)
      .register(owner_id, form)   -> the Owner's view + {"check": {text, completion_tokens}}; raises Refused / EndpointError
      .craft(owner_id, form)      a crafted agent (arena/crafted.py): {name, seat, instructions, consent: true} -> the
                                  Owner's view; raises Refused. No check call: its base model is the server's
      .owned(owner_id)            -> [Owner's view]          {id, name, model, base_url, reasoning_effort, has_key,
                                                              consented_at, registered_at; a crafted agent also
                                                              crafted: {seat, instructions}}
      .public(model_id)           -> public view or None     {id, name, model, reasoning_effort, owner, registered_at,
                                                              crafted (bool); never the instructions}
                                                             (owner: the current GitHub login, or accounts.DELETED)
      .owner_of(model_id)         -> the Owner's account id or None
      .connection(model_id)       -> {base_url, model, api_key, reasoning_effort} for arena.endpoint.complete (key
                                     decrypted); a crafted agent's: {seat, instructions} (arena.crafted.CraftedSeat)
      .delete(owner_id, model_id) -> False if it is not the Owner's. It leaves the Owner's list for good: no view of
                                  theirs, no seat and no evaluation takes it, and its address, key and instructions go.
                                  Its name stays for the games it played (public, owners)
      .forget_keys(owner_id)      the Owner's stored API keys go (the account is deleted); the models stay
"""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Callable

from cryptography.fernet import Fernet

from . import accounts, crafted, endpoint, settings

SECRET_ENV = "WEB5_MODEL_KEY_SECRET"
CHECK = [{"role": "user", "content": "Reply with the word OK."}]
CHECK_CAP, CHECK_TIMEOUT = 64, 60.0  # one try: the Owner is waiting on the page
LIMITS = {"name": 40, "base_url": 500, "model": 200, "api_key": 500, "reasoning_effort": 20}

SCHEMA = ("CREATE TABLE IF NOT EXISTS registered_models (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, "
          "name TEXT, base_url TEXT, model TEXT, api_key_enc TEXT, reasoning_effort TEXT, consented_at REAL, "
          "registered_at REAL)")
DELETED = "CREATE TABLE IF NOT EXISTS deleted_models (model_id INTEGER PRIMARY KEY, deleted_at REAL)"
KEPT = "id NOT IN (SELECT model_id FROM deleted_models)"
COLUMNS = "id, owner_id, name, base_url, model, api_key_enc, reasoning_effort, consented_at, registered_at"


class Refused(Exception):
    """The form cannot be registered (``status``: the HTTP status the page gets; ``next_at``: when a refused evaluation
    request can be asked for, if known)."""

    def __init__(self, why: str, status: int = 422, next_at: float | None = None):
        super().__init__(why)
        self.status, self.next_at = status, next_at


def _fernet() -> Fernet | None:
    secret = os.environ.get(SECRET_ENV, "")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())) if secret else None


def _owner_view(row) -> dict:
    return {"id": row[0], "name": row[2], "base_url": row[3], "model": row[4], "has_key": bool(row[5]),
            "reasoning_effort": row[6], "consented_at": row[7], "registered_at": row[8]}


class RegisteredModels:
    def __init__(self, store, clock: Callable[[], float]):
        """``store``: web.server.store.Store; ``clock``: now, in epoch seconds."""
        self.store, self.clock = store, clock

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, (*accounts.SCHEMA, SCHEMA, crafted.SCHEMA, DELETED))  # the public view joins the Owner's login

    def _crafted(self, ids: list[int]) -> dict[int, dict]:  # callers hold store.lock
        if not ids:
            return {}
        rows = self._exec(f"SELECT model_id, seat, instructions FROM crafted_agents WHERE model_id IN "
                          f"({', '.join('?' * len(ids))})", tuple(ids)).fetchall()
        return {r[0]: {"seat": r[1], "instructions": r[2]} for r in rows}

    def craft(self, owner_id: int, form: dict) -> dict:
        if form.get("consent") is not True:
            raise Refused("이 에이전트가 둔 판의 기록(대화와 답)이 모두 공개된다는 데 먼저 동의해야 함")
        name, seat = str(form.get("name") or "").strip(), str(form.get("seat") or "")
        text = str(form.get("instructions") or "").strip()
        if not name:
            raise Refused("name이(가) 비어 있음")
        if len(name) > LIMITS["name"]:
            raise Refused(f"name이(가) {LIMITS['name']}자보다 김")
        if seat not in settings.CRAFT_SEATS:
            raise Refused(f"바탕 모델은 {', '.join(settings.CRAFT_SEATS)} 가운데 하나여야 함")
        if not text:
            raise Refused("지시문이 비어 있음")
        if len(text) > crafted.INSTRUCTIONS_MAX:
            raise Refused(f"지시문이 {crafted.INSTRUCTIONS_MAX}자보다 김")
        now = self.clock()
        with self.store.lock:
            self._exec("INSERT INTO registered_models (owner_id, name, base_url, model, api_key_enc, reasoning_effort, "
                       "consented_at, registered_at) VALUES (?, ?, '', ?, '', '', ?, ?)",
                       (owner_id, name, crafted.config(seat).model, now, now))
            row = self._exec(f"SELECT {COLUMNS} FROM registered_models WHERE owner_id = ? ORDER BY id DESC LIMIT 1",
                             (owner_id,)).fetchone()
            self._exec("INSERT INTO crafted_agents (model_id, seat, instructions) VALUES (?, ?, ?)", (row[0], seat, text))
        return _owner_view(row) | {"crafted": {"seat": seat, "instructions": text}}

    def register(self, owner_id: int, form: dict) -> dict:
        if form.get("consent") is not True:
            raise Refused("이 모델이 둔 판의 기록(대화와 답)이 모두 공개된다는 데 먼저 동의해야 함")
        f = {k: str(form.get(k) or "").strip() for k in LIMITS}
        for k in ("name", "base_url", "model"):
            if not f[k]:
                raise Refused(f"{k}이(가) 비어 있음")
        for k, n in LIMITS.items():
            if len(f[k]) > n:
                raise Refused(f"{k}이(가) {n}자보다 김")
        f["base_url"] = f["base_url"].rstrip("/")
        fernet = _fernet()
        if f["api_key"] and fernet is None:
            raise Refused("이 서버는 API 키를 저장할 수 없음 (키 암호화 비밀값이 없음)", status=503)
        conn = {k: f[k] for k in ("base_url", "model", "api_key", "reasoning_effort")}
        reply = endpoint.complete(conn, CHECK, CHECK_CAP, timeout=CHECK_TIMEOUT, retries=0)  # raises EndpointError
        now = self.clock()
        enc = fernet.encrypt(f["api_key"].encode()).decode() if f["api_key"] else ""
        with self.store.lock:
            self._exec("INSERT INTO registered_models (owner_id, name, base_url, model, api_key_enc, reasoning_effort, "
                       "consented_at, registered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (owner_id, f["name"], f["base_url"], f["model"], enc, f["reasoning_effort"], now, now))
            row = self._exec(f"SELECT {COLUMNS} FROM registered_models WHERE owner_id = ? ORDER BY id DESC LIMIT 1",
                             (owner_id,)).fetchone()
        return _owner_view(row) | {"check": {"text": reply.text, "completion_tokens": reply.out_tokens}}

    def owned(self, owner_id: int) -> list[dict]:
        with self.store.lock:
            rows = self._exec(f"SELECT {COLUMNS} FROM registered_models WHERE owner_id = ? AND {KEPT} ORDER BY id",
                              (owner_id,)).fetchall()
            made = self._crafted([r[0] for r in rows])
        return [_owner_view(r) | ({"crafted": made[r[0]]} if r[0] in made else {}) for r in rows]

    def owner_of(self, model_id: int) -> int | None:
        with self.store.lock:
            row = self._exec(f"SELECT owner_id FROM registered_models WHERE id = ? AND {KEPT}", (model_id,)).fetchone()
        return row[0] if row else None

    def owners(self) -> dict[int, int]:
        """Every registered model's owner, the deleted ones' too: {model id: owner account id}."""
        with self.store.lock:
            rows = self._exec("SELECT id, owner_id FROM registered_models").fetchall()
        return {r[0]: r[1] for r in rows}

    def public(self, model_id: int) -> dict | None:
        with self.store.lock:
            row = self._exec(f"SELECT m.id, m.name, m.model, m.reasoning_effort, {accounts.SHOWN}, m.registered_at "
                             f"FROM registered_models m LEFT JOIN accounts a ON a.id = m.owner_id {accounts.NAMED} "
                             "WHERE m.id = ?",
                             (model_id,)).fetchone()
            made = bool(row) and model_id in self._crafted([model_id])
        if not row:
            return None
        return {"id": row[0], "name": row[1], "model": row[2], "reasoning_effort": row[3],
                "owner": accounts.shown(row[4]), "registered_at": row[5], "crafted": made}

    def delete(self, owner_id: int, model_id: int) -> bool:
        with self.store.lock:
            if not self._exec(f"SELECT 1 FROM registered_models WHERE id = ? AND owner_id = ? AND {KEPT}",
                              (model_id, owner_id)).fetchone():
                return False
            self._exec("INSERT INTO deleted_models (model_id, deleted_at) VALUES (?, ?)", (model_id, self.clock()))
            self._exec("UPDATE registered_models SET base_url = '', api_key_enc = '' WHERE id = ?", (model_id,))
            self._exec("UPDATE crafted_agents SET instructions = '' WHERE model_id = ?", (model_id,))
        return True

    def forget_keys(self, owner_id: int) -> None:
        with self.store.lock:
            self._exec("UPDATE registered_models SET api_key_enc = '' WHERE owner_id = ?", (owner_id,))

    def connection(self, model_id: int) -> dict | None:
        with self.store.lock:
            row = self._exec(f"SELECT {COLUMNS} FROM registered_models WHERE id = ? AND {KEPT}", (model_id,)).fetchone()
            made = self._crafted([model_id]).get(model_id) if row else None
        if not row:
            return None
        if made:
            return dict(made)
        key = _fernet().decrypt(row[5].encode()).decode() if row[5] else ""
        return {"base_url": row[3], "model": row[4], "api_key": key, "reasoning_effort": row[6]}
