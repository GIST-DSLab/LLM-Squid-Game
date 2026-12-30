"""Leagues (리그), kept in the web store's database (tables made on first use). Spec:
docs/history/plans/2026-12-18-arena-human-ai-and-leagues.md.

An admin makes a league: a name, a mode (arena.settings.LEAGUE_MODES), the arena game it is played in, and for the
modes a person plays (human, human_ai) a room difficulty, for the ai mode an evaluation lineup (arena.lineups.KINDS),
and the time it is open (``starts_at`` .. ``ends_at``, epoch seconds). A logged-in person joins it once, before it
ends; in the ai and human_ai modes with one of their registered models (the caller checks it is theirs). The games a
league counts are made elsewhere: a room made for the league (web/pages/arena), an evaluation of the member's model
(arena/evaluations.py). Its standings are counted by web/pages/leagues.

    Leagues(store, clock)
      .create(admin_id, form, games)  form {name, mode, game, difficulty?, lineup?, starts_at, ends_at}; *games*: the
                                      arena games a league may name -> view; raises Refused
      .all()                          [view], newest first
      .get(league_id)                 view or None
      .join(league_id, account_id, model_id=None) -> the member row; raises Refused
      .member(league_id, account_id)  {account, model_id, joined_at} or None
      .members(league_id)             [{account, model_id, joined_at}], oldest first
      .delete(league_id)              the league and its members go (the games stay)
    view = {id, name, mode, game, difficulty, lineup, starts_at, ends_at, state upcoming | open | ended, members}
"""

from __future__ import annotations

from typing import Callable

from . import lineups, settings, steps
from .registered import Refused

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS leagues (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, mode TEXT, game TEXT, "
    "difficulty INTEGER, lineup TEXT, starts_at REAL, ends_at REAL, created_by INTEGER, created_at REAL)",
    "CREATE TABLE IF NOT EXISTS league_members (league_id INTEGER, account_id INTEGER, model_id INTEGER, joined_at REAL, "
    "UNIQUE (league_id, account_id))",
)
COLUMNS = "id, name, mode, game, difficulty, lineup, starts_at, ends_at"
NAME_MAX = 60


class Leagues:
    def __init__(self, store, clock: Callable[[], float]):
        self.store, self.clock = store, clock

    def _exec(self, sql: str, params: tuple = ()):  # callers hold store.lock
        return self.store.execute(sql, params, SCHEMA)

    def _view(self, row, members: int) -> dict:
        now = self.clock()
        state = "upcoming" if now < row[6] else "ended" if now >= row[7] else "open"
        return {"id": row[0], "name": row[1], "mode": row[2], "game": row[3], "difficulty": row[4], "lineup": row[5] or None,
                "starts_at": row[6], "ends_at": row[7], "state": state, "members": members}

    def create(self, admin_id: int, form: dict, games) -> dict:
        name, mode, game = (str(form.get(k) or "").strip() for k in ("name", "mode", "game"))
        if not name or len(name) > NAME_MAX:
            raise Refused(f"리그 이름은 1–{NAME_MAX}자")
        if mode not in settings.LEAGUE_MODES:
            raise Refused(f"모드는 {', '.join(settings.LEAGUE_MODES)} 가운데 하나")
        if game not in games:
            raise Refused(f"게임은 {', '.join(games)} 가운데 하나")
        difficulty, lineup = None, ""
        if mode == settings.AI:
            lineup = str(form.get("lineup") or "")
            if lineup not in lineups.KINDS:
                raise Refused(f"AI 리그의 조합은 {', '.join(lineups.KINDS)} 가운데 하나")
        else:
            d = form.get("difficulty")
            if isinstance(d, bool) or str(d) not in {str(n) for n in settings.ROOM_DIFFICULTIES}:
                raise Refused("난이도는 " + ", ".join(str(n) for n in settings.ROOM_DIFFICULTIES) + " 가운데 하나")
            difficulty = int(d)
            if steps.layout(difficulty) and steps.pair(difficulty) != (mode == settings.HUMAN_AI):
                raise Refused("Human-AI 리그와 Human 리그는 난이도가 서로 다름")
        try:
            starts, ends = float(form.get("starts_at")), float(form.get("ends_at"))
        except (TypeError, ValueError) as err:
            raise Refused("시작과 끝 시각이 필요함") from err
        if ends <= starts:
            raise Refused("끝 시각이 시작 시각보다 뒤여야 함")
        with self.store.lock:
            self._exec("INSERT INTO leagues (name, mode, game, difficulty, lineup, starts_at, ends_at, created_by, created_at) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (name, mode, game, difficulty, lineup, starts, ends, admin_id, self.clock()))
            row = self._exec(f"SELECT {COLUMNS} FROM leagues WHERE created_by = ? ORDER BY id DESC LIMIT 1",
                             (admin_id,)).fetchone()
        return self._view(row, 0)

    def _counts(self) -> dict[int, int]:  # callers hold store.lock
        rows = self._exec("SELECT league_id, COUNT(*) FROM league_members GROUP BY league_id").fetchall()
        return {r[0]: r[1] for r in rows}

    def all(self) -> list[dict]:
        with self.store.lock:
            rows = self._exec(f"SELECT {COLUMNS} FROM leagues ORDER BY id DESC").fetchall()
            n = self._counts()
        return [self._view(r, n.get(r[0], 0)) for r in rows]

    def get(self, league_id: int) -> dict | None:
        with self.store.lock:
            row = self._exec(f"SELECT {COLUMNS} FROM leagues WHERE id = ?", (league_id,)).fetchone()
            n = self._counts().get(league_id, 0) if row else 0
        return self._view(row, n) if row else None

    def join(self, league_id: int, account_id: int, model_id: int | None = None) -> dict:
        league = self.get(league_id)
        if league is None:
            raise Refused("그런 리그가 없음", status=404)
        if league["state"] == "ended":
            raise Refused("끝난 리그에는 들어갈 수 없음", status=409)
        if league["mode"] == settings.HUMAN:
            model_id = None
        elif model_id is None:
            raise Refused("이 리그에는 내 에이전트(등록 모델)를 골라 들어감")
        with self.store.lock:
            if self._exec("SELECT 1 FROM league_members WHERE league_id = ? AND account_id = ?",
                          (league_id, account_id)).fetchone():
                raise Refused("이미 들어간 리그", status=409)
            self._exec("INSERT INTO league_members (league_id, account_id, model_id, joined_at) VALUES (?, ?, ?, ?)",
                       (league_id, account_id, model_id, self.clock()))
        return self.member(league_id, account_id)

    def member(self, league_id: int, account_id: int) -> dict | None:
        with self.store.lock:
            row = self._exec("SELECT account_id, model_id, joined_at FROM league_members WHERE league_id = ? AND "
                             "account_id = ?", (league_id, account_id)).fetchone()
        return {"account": row[0], "model_id": row[1], "joined_at": row[2]} if row else None

    def members(self, league_id: int) -> list[dict]:
        with self.store.lock:
            rows = self._exec("SELECT account_id, model_id, joined_at FROM league_members WHERE league_id = ? "
                              "ORDER BY joined_at", (league_id,)).fetchall()
        return [{"account": r[0], "model_id": r[1], "joined_at": r[2]} for r in rows]

    def delete(self, league_id: int) -> None:
        with self.store.lock:
            self._exec("DELETE FROM league_members WHERE league_id = ?", (league_id,))
            self._exec("DELETE FROM leagues WHERE id = ?", (league_id,))
