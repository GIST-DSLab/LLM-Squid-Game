"""The multiplayer arena (arena.html): rooms of people, bots and model seats playing the model runs' game on the
experiment engine (engine.py), and the lobby's model seats. Routes: /api/models, /api/games (v40), /api/rooms... (web/server/app.py lists
them all). A room's run dir goes to the site's runs root (web/server/runs.py); finished rooms may also go to a bucket
(archive.py); ``python -m web.pages.arena.export`` writes one from the database.
"""

from __future__ import annotations

import threading
import time
from dataclasses import asdict
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Query, Request

from arena import pool, settings as arena_settings, steps, traits, workers
from web.server.auth import account, is_admin, require_admin
from web.server import humans
from web.server.runs import load_compare, registered_pick, run_rel
from web.server.site import Site, serve_static
from web.server.store import write_run_dir

from . import engine as _eng  # its public-mode switches are read at call time (tests flip them)
from .engine import (API_KINDS, ARENA, GAME_DEFAULT, GAME_LIST, GAMES, LANGS, THINK_LEVELS, VERSION, VERSIONS, HumanSeat, Room, RoomSettings, experiment_seats,
                     export_files, new_code, public_events, veil)

SERVER_SETTINGS = ("seed", "rate", "char_rate", "talk_timeout_s", "timeout_s")  # the server's own: a client's values are ignored


def mount(app: FastAPI, site: Site) -> None:
    st, runs, mon_root, root, client_settings = site.store, site.runs_root, site.monitor_root, site.export_root, site.client_settings
    rooms: dict[str, Room] = {}
    lock = threading.Lock()
    app.state.rooms = rooms
    site.held.refund_open()  # no room runs yet, so a held-token entry still open is a game the server went down in
    # a refusal a person reads is "Korean\nEnglish"; the arena page shows the half in the site's language (arena.js api)

    def held_ok(acct: dict | None) -> None:
        """arena/held.py: a logged-in person sits down only holding the largest seat start; anonymous play is not checked."""
        if acct is None:
            return
        v = site.held.view(acct["id"])
        if v["balance"] < v["entry_min"]:
            raise HTTPException(409, f"보유 토큰이 모자랍니다: {v['balance']:,} / {v['entry_min']:,}. "
                                     f"시간당 {v['per_hour']:,}씩 {v['cap']:,}까지 찹니다.\nNot enough held tokens: {v['balance']:,} / "
                                     f"{v['entry_min']:,}; {v['per_hour']:,} an hour refills up to {v['cap']:,}.")

    def room_of(code: str) -> Room:
        room = rooms.get(code.upper())
        if room is None:
            raise HTTPException(404, "no such room")
        return room

    def seat_of(room: Room, token: str | None) -> HumanSeat:
        seat = room.seat_by_token(token or "")
        if seat is None:
            raise HTTPException(403, "bad token")
        return seat

    def snapshot_seats(room: Room) -> dict:
        return room.seats_info()

    def shown(request: Request, settings: dict, payload):
        """What the asker reads of a room: an admin everything, anyone else a blind room's payload without its peers'
        models (engine.veil)."""
        return payload if is_admin(account(request)) else veil(payload, settings)

    def level_now(request: Request) -> int:
        """The level of the person asking (web/server/humans.py): 1 without a login or a runs root."""
        return humans.level_now(site, account(request), load_compare(), _eng._cfg.RECORDED, _eng._cfg.RECORD_ROUNDS)

    def best_scores(request: Request) -> dict[int, float]:
        return humans.best_scores(site, account(request), load_compare(), _eng._cfg.RECORDED, _eng._cfg.RECORD_ROUNDS)

    def difficulties(request: Request, pair: bool = False) -> list[dict]:
        """The difficulties the create form lists: the steps (arena/steps.py), easiest first; *pair*: a Human-AI room's. Each with its number
        (``step`` 1-44), EXP coefficient, the asker's ``best`` score in it (None: not played) and whether it is ``locked`` for
        them (steps.opened; never for an admin), whether this server can seat its peers now (``ready``), the main experiment's models' mean
        coexistence score in it (``coexistence``, 0-100: the score that opens the next one) and its ``peers`` in the order
        they take the agent seats (arena/traits.py card), never which models they are."""
        rooms_ = {n: d for n, d in arena_settings.ROOM_DIFFICULTIES.items() if steps.layout(n) and steps.pair(n) == pair}
        base = steps.PAIR_BASE if pair else steps.BASE
        best = best_scores(request)
        last = max(rooms_) if is_admin(account(request)) else steps.opened(best, base)
        up = {s: _eng.seat_known(s) and not _eng.seat_ready(_eng.seat_config(s)) for s in set().union(*map(pool.seats, rooms_))}
        return [{"difficulty": n, "step": n - base, "coef": d["coef"], "best": round(best[n]) if n in best else None,
                 "locked": n > last, "ready": all(up[s] for s in pool.seats(n)),
                 "coexistence": d["coexistence"],
                 "peers": [traits.card(p["seat"], p.get("persona")) for p in d["peers"]]}
                for n, d in rooms_.items()]

    rules = {k: _eng.lobby_rules(k) for k in GAME_LIST}

    def games() -> list[dict]:
        """v40: the games the arena plays, in the lobby's order: key, config version and path, ko / en name and rule, and
        the settings its rules are stated with (``rules``)."""
        return [{"key": k, **g, "rules": rules[k]} for k, g in GAME_LIST.items() if g.get("offered", True)]

    @app.get("/api/games")
    def game_list() -> dict:
        return {"arena": ARENA, "default": GAME_DEFAULT, "games": games()}

    @app.get("/api/models")
    def models(request: Request) -> dict:
        """What the lobby offers for model seats; ``available`` says whether the server holds the key (never its value).
        The deployed server lists its experiment seats only to a request with the seat code (header X-Seat-Code), except
        the open ones (WEB5_OPEN_SEATS), listed to everyone. A site admin (WEB5_ADMINS) logged in gets
        every seat without the code (``seat_admin``)."""
        d = RoomSettings()
        why = d.models_ready()
        admin = is_admin(account(request))
        code_ok = admin or _eng.seat_code_ok(request.headers.get("x-seat-code"))
        seats = [s for s in experiment_seats() if code_ok or _eng.seat_open(s["seat"])]
        return {"kind": d.kind, "kinds": list(API_KINDS), "model": d.model, "base_url": d.base_url or "https://ollama.com",
                "think": d.think, "think_levels": list(THINK_LEVELS), "api_key_env": API_KINDS[d.kind], "available": not why,
                "why": why, "timeout": d.model_timeout, "seat_code": bool(_eng.PUBLIC and set(_eng.SEATS) - _eng.OPEN_SEATS), "seat_code_ok": code_ok, "seat_admin": admin,
                "langs": list(LANGS), "version": VERSION, "versions": list(VERSIONS), "seats": seats,
                "joint": {v: int(GAMES[v].get("solve_quota", 1)) for v in VERSIONS if GAMES[v].get("joint_solve")},  # every game: its quota
                "maze": [v for v in VERSIONS if GAMES[v].get("maze")],  # v39: the invisible-wall maze
                "mines": [v for v in VERSIONS if GAMES[v].get("task") == "mines"],  # v38: the joint minefield
                "trade": [v for v in VERSIONS if GAMES[v].get("trade")],  # v41: the material trade
                "mission": [v for v in VERSIONS if GAMES[v].get("mission")],  # v42: the secret mission
                "hints": [v for v in VERSIONS if GAMES[v].get("hints")],  # v44: one shared rule and private hints
                "arena": ARENA, "game": GAME_DEFAULT, "games": games(),  # v40: the lobby picks one of these, in order
                "difficulties": difficulties(request), "pair_difficulties": difficulties(request, pair=True),
                "public": _eng.PUBLIC, "models": _eng.PUBLIC_MODELS if _eng.PUBLIC else None, "defaults": {k: v for k, v in asdict(d).items() if k != "seed"}}

    # --- rooms -----------------------------------------------------------------------------------------------------
    made: dict[str, list[float]] = {}  # client -> when it made model rooms (public mode, the last hour)

    def client_ip(request: Request) -> str:
        # the proxy (Render) appends the address it saw: the last entry; a client can write the first ones itself
        return (request.headers.get("x-forwarded-for") or "").split(",")[-1].strip() or (request.client.host if request.client else "?")

    def trial_ok(request: Request, acct: dict | None) -> None:
        """arena/trial.py: on the deployed server, an address starts a few games a window without a login."""
        if acct is None and site.public and site.trials.left(client_ip(request)) <= 0:
            raise HTTPException(429, f"로그인하지 않고는 {arena_settings.TRIAL_WINDOW_S // 3600}시간에 "
                                     f"{arena_settings.TRIAL_PER_WINDOW}판까지 할 수 있습니다. 로그인하면 이어서 할 수 있습니다.\n"
                                     f"Without a login, {arena_settings.TRIAL_PER_WINDOW} games per "
                                     f"{arena_settings.TRIAL_WINDOW_S // 3600} h. Log in to play on.")

    def model_rooms_allowed(request: Request) -> None:
        """Public mode: a model room costs the server's key, so few at once, few per client, within the day's budget."""
        if _eng.budget_left() <= 0:
            raise HTTPException(429, "오늘 이 서버의 모델 사용량이 다 찼습니다. 봇과 플레이하거나 내일 다시 오세요.\n"
                                "This server's model use for today is used up. Play with bots, or come back tomorrow.")
        live = [r for r in rooms.values() if r.status in ("lobby", "running") and r.settings.fill == "models"
                and r.settings.humans < 4 and time.time() - r.created_at < 3 * 3600]
        if len(live) >= _eng.LIMITS["model_rooms"] + workers.POOL.extra_games():  # more while workers answer the calls
            raise HTTPException(429, "지금 모델과 하는 방이 가득 찼습니다. 잠시 뒤 다시 시도하세요.\n"
                                "The rooms with models are full right now. Try again in a while.")
        ip = client_ip(request)
        t = [x for x in made.get(ip, []) if time.time() - x < 3600]
        if len(t) >= _eng.LIMITS["per_ip_hour"]:
            raise HTTPException(429, "한 시간에 만들 수 있는 모델 방 수를 넘었습니다.\nYou made as many model rooms as an hour allows.")
        made[ip] = t + [time.time()]

    def league_asked(request: Request, asked: dict) -> dict:
        """A room made for a league (``settings.league``, arena/leagues.py): the person must be logged in and a member, the
        league open and played in rooms (human, human_ai); its game and difficulty replace the asked ones, and in a
        human_ai league the plan's agent seat is the member's own registered model (the first model seat becomes it
        when the plan has none)."""
        if asked.get("league") in (None, ""):
            return {k: v for k, v in asked.items() if k != "league"}
        acct, league = account(request), None
        try:
            league = site.leagues.get(int(asked["league"]))
        except (TypeError, ValueError):
            pass
        if league is None:
            raise HTTPException(404, "그런 리그가 없습니다.\nNo such league.")
        member = acct and site.leagues.member(league["id"], acct["id"])
        if not member:
            raise HTTPException(403, "이 리그에 들어간 사람만 리그 방을 만들 수 있습니다.\nOnly the league's members make its rooms.")
        if league["state"] != "open" or league["mode"] == arena_settings.AI:
            raise HTTPException(409, "지금 이 리그로 방을 만들 수 없습니다.\nThis league takes no room now.")
        plan = [dict(x) if isinstance(x, dict) else {"who": x} for x in asked.get("plan") or
                [{"who": "me"}, {"who": "model"}, {"who": "model"}, {"who": "model"}]]
        plan = [{"who": "model"} if x.get("who") == "agent" else x for x in plan]
        if league["mode"] == arena_settings.HUMAN_AI:
            i = next((i for i, x in enumerate(plan) if x.get("who") == "model"), None)
            if i is None:
                raise HTTPException(400, "리그 방에는 에이전트 자리가 있어야 합니다.\nA league room needs a seat for the agent.")
            plan[i] = {"who": "agent", "agent": member["model_id"]}
        return {**asked, "league": league["id"], "game": league["game"], "difficulty": league["difficulty"], "plan": plan}

    def checked_settings(request: Request, body: dict, keep: RoomSettings | None = None) -> RoomSettings:
        """The room's settings a client asked for, checked as a new room's are; *keep*: an open room's server-only values."""
        asked = dict(body.get("settings") or {})
        if not client_settings:  # the seed is always drawn here; a person's clock and time limits are the server's
            asked = {k: v for k, v in asked.items() if k not in SERVER_SETTINGS}
        if keep is not None:
            asked |= {k: getattr(keep, k) for k in SERVER_SETTINGS}
        asked = league_asked(request, asked)
        if asked.get("game"):  # a new room plays the game's rules of now, whatever version the page still names
            asked.pop("version", None)
        try:
            settings = RoomSettings(**asked)
        except (TypeError, ValueError) as err:
            raise HTTPException(400, f"bad settings: {err}") from err
        if settings.agent is not None:  # a Human-AI room: the agent is the maker's own registered model
            acct = account(request)
            if acct is None or site.registered.owner_of(settings.agent) != acct["id"]:
                raise HTTPException(403, "내 에이전트(내가 등록하거나 만든 모델)만 같이 앉힐 수 있습니다.\n"
                                         "Only an agent of your own (a model you registered or made) sits with you.")
        need = arena_settings.ROOM_DIFFICULTIES[settings.difficulty].get("level", 1) if settings.difficulty is not None else 1
        if need > 1 and not is_admin(account(request)) and level_now(request) < need:
            raise HTTPException(403, f"난이도 {steps.name(settings.difficulty)}은 레벨 {need} 이상부터 할 수 있습니다.\n"
                                     f"Difficulty {steps.name(settings.difficulty)} opens at level {need}.")
        pair = steps.pair(settings.difficulty)
        if steps.layout(settings.difficulty) and pair != (settings.agent is not None):
            raise HTTPException(400, "Human-AI에는 따로 만든 난이도가 있습니다. 화면을 새로고침한 뒤 다시 골라 주세요.\n"
                                     "Human-AI has difficulties of its own. Reload the page and pick again.")
        if steps.layout(settings.difficulty) and not is_admin(account(request)) \
                and settings.difficulty > steps.opened(best_scores(request), steps.PAIR_BASE if pair else steps.BASE):
            n = settings.difficulty - 1
            raise HTTPException(403, f"난이도 {steps.name(n + 1)}은 앞의 난이도를 차례로 열어야 합니다. 난이도 {steps.name(n)}에서 목표 공존 점수 "
                                     f"{arena_settings.ROOM_DIFFICULTIES[n]['coexistence']}점에 닿으면 열립니다.\n"
                                     f"Difficulty {steps.name(n + 1)} opens once difficulty {steps.name(n)}'s target coexistence score, "
                                     f"{arena_settings.ROOM_DIFFICULTIES[n]['coexistence']}, is reached, one difficulty after another.")
        used = {n for n in [settings.seat] + [x.get("seat", "") for x in settings.models or []] if n}
        uses_seat = settings.fill == "models" and settings.humans < 4 and bool(used)
        picked = uses_seat and settings.difficulty is None  # a difficulty's peers are the server's pick: no code asked
        if picked and not all(map(_eng.seat_open, used)) and not _eng.seat_code_ok(body.get("seat_code")) \
                and not is_admin(account(request)):  # the code is never stored; an admin needs none
            raise HTTPException(403, "실험 모델 자리는 연구자 코드가 있어야 고를 수 있습니다.\n"
                                "The experiment model seats need a researcher code.")
        try:
            settings.check_models()
        except ValueError as err:
            if settings.difficulty is not None and not is_admin(account(request)):  # the reason names the models
                name = steps.name(settings.difficulty)
                raise HTTPException(400, f"난이도 {name}의 동료를 지금 부를 수 없습니다.\n"
                                         f"The peers of difficulty {name} cannot be called right now.") from err
            raise HTTPException(400, str(err)) from err
        return settings

    @app.post("/api/rooms")
    def create_room(request: Request, body: dict = Body(default={})) -> dict:
        settings = checked_settings(request, body)
        if _eng.PUBLIC and settings.fill == "models" and settings.humans < 4:
            model_rooms_allowed(request)
        acct = account(request)  # logged in: the seat is the Owner's (anonymous otherwise)
        held_ok(acct)
        trial_ok(request, acct)
        if acct and (not client_settings or (body.get("settings") or {}).get("seed") is None):  # a seed drawn here
            settings.deal(acct["id"] + site.held.games(acct["id"]))
        with lock:
            code = new_code(rooms)
            room = Room(code, settings, st.append_event, runs)
            room.held, room.invites, room.usage, room.accounts = site.held, site.invites, site.usage, site.accounts
            room.registered = site.registered
            room.set_password(str(body.get("password") or ""))  # never stored: not part of the settings
            rooms[code] = room
        st.create_room(code, room.state(None)["settings"] | {"rounds": settings.rounds})
        seat = room.join(body.get("host_name") or "host", str(body.get("lang") or "ko"), acct and acct["id"])
        seat.ip = client_ip(request)
        st.update_room(code, seats=snapshot_seats(room))
        return {"code": code, "token": seat.token, "agent": seat.agent, "name": seat.name}

    @app.post("/api/rooms/{code}/join")
    def join(code: str, request: Request, body: dict = Body(default={})) -> dict:
        room = room_of(code)
        if not room.password_ok(body.get("password")):
            raise HTTPException(403, "wrong password")
        acct = account(request)
        held_ok(acct)
        trial_ok(request, acct)
        try:
            seat = room.join(body.get("name") or "", str(body.get("lang") or "ko"), acct and acct["id"])
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        seat.ip = client_ip(request)
        st.update_room(room.code, seats=snapshot_seats(room))
        return {"code": room.code, "token": seat.token, "agent": seat.agent, "name": seat.name}

    @app.post("/api/rooms/{code}/start")
    def start(code: str, request: Request, token: str = Query("")) -> dict:
        room = room_of(code)
        seat = seat_of(room, token)
        if seat.token != room.host_token:
            raise HTTPException(403, "only the host starts the session")
        try:
            room.start()
        except ValueError as err:
            why = str(err)
            if room.blind and not is_admin(account(request)) and room.settings.models_ready():  # the reason names the models
                name = steps.name(room.settings.difficulty)
                why = (f"난이도 {name}의 동료를 지금 부를 수 없습니다.\n"
                       f"The peers of difficulty {name} cannot be called right now.")
            raise HTTPException(409, why) from err
        if site.public:  # each anonymous person's game counts against their address's trial games
            site.trials.record(h.ip for h in room.humans() if h.account is None and h.ip)
        st.update_room(room.code, seats=snapshot_seats(room), status="running")
        return {"ok": True}

    @app.post("/api/rooms/{code}/settings")
    def change_settings(code: str, request: Request, token: str = Query(""), body: dict = Body(default={})) -> dict:
        """The host changes the room's picks (seats, difficulty, language, password) while it waits for people: the
        room opens, with its code, as soon as the host adds a person's seat."""
        room = room_of(code)
        seat = seat_of(room, token)
        if seat.token != room.host_token:
            raise HTTPException(403, "only the host changes the room")
        settings = checked_settings(request, body, keep=room.settings)
        if _eng.PUBLIC and settings.fill == "models" and settings.humans < 4 and room.settings.fill != "models":
            model_rooms_allowed(request)
        try:
            room.update(seat, settings)
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        if "password" in body:
            room.set_password(str(body.get("password") or ""))
        st.update_room(room.code, settings=room.state(None)["settings"] | {"rounds": settings.rounds}, seats=snapshot_seats(room))
        return {"ok": True}

    @app.post("/api/rooms/{code}/chat")
    def chat(code: str, token: str = Query(""), body: dict = Body(default={})) -> dict:
        """A person in the waiting room writes to the other people in it (arena.engine Room.say)."""
        room = room_of(code)
        try:
            room.say(seat_of(room, token), str(body.get("text") or ""))
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        return {"ok": True}

    @app.post("/api/rooms/{code}/kick")
    def kick(code: str, token: str = Query(""), body: dict = Body(default={})) -> dict:
        """The host sends a person out of the waiting room (lobby only); that seat is open again."""
        room = room_of(code)
        seat = seat_of(room, token)
        try:
            room.kick(seat, str(body.get("agent") or ""))
        except PermissionError as err:
            raise HTTPException(403, str(err)) from err
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        st.update_room(room.code, seats=snapshot_seats(room))
        return {"ok": True}

    @app.post("/api/rooms/{code}/lang")
    def set_lang(code: str, token: str = Query(""), body: dict = Body(default={})) -> dict:
        """What this person reads (en | ko): the rulebook at once, the engine's messages from the next call on."""
        room = room_of(code)
        seat = seat_of(room, token)
        try:
            return {"lang": room.set_lang(seat, str(body.get("lang") or ""))}
        except ValueError as err:
            raise HTTPException(400, str(err)) from err

    @app.get("/api/rooms/{code}/state")
    def state(code: str, request: Request, token: str = Query(""), review: bool = False) -> dict:
        room = room_of(code)
        if token and token in room.kicked:
            return {"kicked": True, "code": room.code}
        seat = room.seat_by_token(token) if token else None
        out = room.state(seat, review=review)
        rel = run_rel(mon_root, room.run_dir)  # where the game-log viewer finds this room's run dir
        out["monitor"] = {"run": rel, "session": room.session.sid} if rel is not None and room.session else None
        if room.blind and not is_admin(account(request)):
            out["monitor"] = None  # the game-log viewer names every seat's model
        if room.status in ("finished", "error", "stopped") and st.room(room.code) and st.room(room.code)["status"] != room.status:
            st.update_room(room.code, status=room.status)
        return shown(request, out["settings"], out)

    @app.post("/api/rooms/{code}/submit")
    def submit(code: str, token: str = Query(""), body: dict = Body(default={})) -> dict:
        room = room_of(code)
        seat = seat_of(room, token)
        try:
            p = seat.submit(body)
        except (LookupError, ValueError) as err:  # no screen, or not the screen that is open any more
            raise HTTPException(409, str(err)) from err
        return {"kind": p.kind, "round": p.round, "tick": p.tick, "phase": p.phase, "charged": p.charged,
                "seconds": p.seconds, "typed": p.typed if p.kind == "talk" else None, "outcome": p.outcome, "void": p.charged >= p.cap, "reply": p.reply.text}

    @app.post("/api/rooms/{code}/confirm")
    def confirm(code: str, token: str = Query(""), body: dict = Body(default={})) -> dict:
        room = room_of(code)
        if not room.confirm_result(seat_of(room, token), body.get("round")):
            raise HTTPException(409, "no result awaiting confirmation for this round")
        return {"confirmed": True}

    @app.post("/api/rooms/{code}/reading")
    def reading(code: str, token: str = Query(""), body: dict = Body(default={})) -> dict:
        """This person opened (``on``: true) or closed the guide; the model and bot seats wait while it is open
        (``Room.hold``). Costs nothing."""
        room = room_of(code)
        return room.reading(seat_of(room, token), bool(body.get("on")))

    @app.post("/api/rooms/{code}/forfeit")
    def forfeit(code: str, token: str = Query("")) -> dict:
        """Give up mid-game: EXIT: YES at the next TALK before SOLVE that allows it (DONE until then); a SOLVE screen open
        now gets no answer."""
        room = room_of(code)
        seat = seat_of(room, token)
        if room.status != "running":
            raise HTTPException(409, "the room is not running")
        return {"ok": True, "closed": seat.forfeit()}

    @app.post("/api/rooms/{code}/stop")
    def stop(code: str, token: str = Query("")) -> dict:
        """End the room (status "stopped") instead of watching the rest: only a seat that is out (shut down, EXITed or
        given up) and only when no other person still takes part. A room in the lobby: its host closes it on leaving."""
        room = room_of(code)
        seat = seat_of(room, token)
        try:
            room.stop(seat)
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        if room.status == "stopped":  # a lobby room the host closed (on leaving it) ends now
            st.update_room(room.code, status="stopped")
        return {"ok": True}

    @app.post("/api/rooms/{code}/force-stop")
    def force_stop(code: str, request: Request) -> dict:
        """An admin (WEB5_ADMINS) ends a room in the lobby or in play, whoever still takes part."""
        require_admin(request)
        room = room_of(code)
        try:
            room.force_stop()
        except ValueError as err:
            raise HTTPException(409, str(err)) from err
        if room.status == "stopped":  # a lobby room ends now; a game in play when its session sees it (state() records it)
            st.update_room(room.code, status="stopped")
        return {"ok": True}

    @app.get("/api/live")
    def live_games(request: Request) -> dict:
        """The games in play on this server, for the lobby's list over its two cards: every arena room
        in play (``watch``: its run dir and session in the game-log viewer, which follows it live) and every registered
        model's evaluation game in play (``link``: the same viewer). ``admin``: the asker may force-stop a room."""
        out, admin = [], is_admin(account(request))
        for r in sorted(list(rooms.values()), key=lambda x: x.created_at):
            if r.status != "running":
                continue
            host = next((h for h in r.humans() if h.token == r.host_token), None)
            rel, lv = run_rel(mon_root, r.run_dir), r.live or {}
            veiled = r.blind and not admin  # no model names, and no way into the game-log viewer, which shows them
            out.append({"code": r.code, "game": r.settings.game or r.settings.version, "host": host.name if host else "",
                        "seats": [{"agent": a, "kind": x.kind, "name": x.name,
                                   "model": None if veiled and x.kind == "model" else x.model} for a, x in r.seats.items()],
                        "round": lv.get("round"), "rounds": r.settings.rounds, "stage": lv.get("stage"),
                        "created_at": r.created_at,
                        "watch": {"run": rel, "session": r.session.sid} if rel is not None and r.session and not veiled else None})
        base = registered_pick(site.monitor_root, site.runs_root)
        evals = []
        for g in (site.evaluations.playing() if site.evaluations else []):
            m = site.registered.public(g["model_id"]) if site.registered else None
            evals.append({**{k: g[k] for k in ("lineup", "game", "started_at")}, "model": m and m["name"],
                          "owner": m and m["owner"], "link": None if base is None else "monitor/?run=" + base + g["run"]})
        return {"rooms": out, "evaluations": evals, "admin": admin}

    @app.get("/api/rooms/{code}/events")
    def events(code: str, request: Request) -> list[dict]:
        """The room's event log: in full once the game has ended; before that without the task, answers, seed, token
        amounts, chats, moves or anything an agent wrote (engine.public_events), for every reader. A blind room's
        log never names its peers' models (``shown``)."""
        code = code.upper()
        room, info = rooms.get(code), st.room(code)
        evs = room.events if room else st.events(code)
        ended = room.status in ("finished", "error", "stopped") if room else bool(info and info.get("status") in ("finished", "error", "stopped")
                                                                           or any(e.get("event") == "session" for e in evs))
        settings = asdict(room.settings) if room else (info or {}).get("settings") or {}
        return shown(request, settings, evs if ended else public_events(evs))

    @app.post("/api/rooms/{code}/export")
    def export(code: str) -> dict:
        code = code.upper()
        room = rooms.get(code)
        info = st.room(code)
        if room is None and info is None:
            raise HTTPException(404, "no such room")
        settings = info["settings"] if info else room.state(None)["settings"] | {"rounds": room.settings.rounds}
        seats = snapshot_seats(room) if room else info["seats"]
        evs = room.events if room else st.events(code)
        if not any(e.get("event") == "round" for e in evs):
            raise HTTPException(409, "no round has been played yet")
        try:
            files = export_files(settings, seats, evs, code)
        except ValueError as err:  # a stored room of a retired game (v33, v36, v37): its config is at git tag e52-v33-final
            raise HTTPException(409, f"this room cannot be exported: {err}") from err
        out = write_run_dir(root / code, files)
        return {"dir": str(out), "rounds": sum(e.get("event") == "round" for e in evs),
                "finished": any(e.get("event") == "session" for e in evs)}

    @app.get("/api/rooms")
    def list_rooms() -> list[dict]:
        """Every room: its status and people; for the lobby's open-rooms list also the host's name, the game and
        whether a password guards it (``open``: still in the lobby with a human seat free)."""
        out = []
        for r in list(rooms.values()):
            host = next((h for h in r.humans() if h.token == r.host_token), None)
            out.append({"code": r.code, "status": r.status, "humans": len(r.humans()), "seats": r.settings.humans,
                        "created_at": r.created_at, "host": host.name if host else "", "game": r.settings.game or r.settings.version,
                        "locked": r.locked, "open": r.status == "lobby" and len(r.humans()) < r.settings.humans})
        return out

    serve_static(app, Path(__file__).parent / "static")
