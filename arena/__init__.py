"""The web arena's server side without screens (spec: docs/history/plans/2026-12-02-arena-registered-models.md):
Owners (등록자) and their GitHub login, registered models, evaluation requests and their queue, the worker that plays
their games, lineups and difficulties, request limits.

The pages of web/pages call into this package; nothing here imports ``web``. Outside the engine's line limit
(CLAUDE.md).
Its tables live in the web store's database, made on first use (web.server.store.Store.execute).

    accounts.py    Owner accounts (GitHub numeric id + login) and login tokens (only their hash is kept, 30 days);
                   deleting one keeps the row as "탈퇴한 등록자" (``shown``: how both leaderboard tabs name an Owner)
    github.py      the GitHub OAuth app: the authorize address, and code -> the GitHub user (public profile only)
    registered.py  registered models (등록 모델): register after one check call, never changed; the Owner's and the
                   public view, the connection with the API key decrypted (WEB5_MODEL_KEY_SECRET)
    endpoint.py    a registered model's endpoint: the strict address check (https, public IPs only), the call pinned to
                   the checked address (no DNS rebinding), and no usage.completion_tokens = an error, never 0
    settings.py    the numbers and lineup kinds in one place: games played at once (WEB5_EVAL_CONCURRENCY, default 2),
                   games per request (10) and their seeds (the v33 experiment's 4101-4110), the registered models'
                   experiment folder, the difficulties' opponents, the request limits
    lineups.py     the lineups a registered model is evaluated in (self-play, control, difficulty low / medium / high) and how
                   each seat is called
    control.py     the control lineup: the main v45 experiment's 44 layouts, their peers, seats and seeds
    steps.py       those layouts as the 44 difficulties of a person's room, easiest first
    pairs.py       a Human-AI room's own 44: two control agents beside the person and their agent
    limits.py      the request limits: may an Owner ask for a self-play or a difficulty request now, and if not why and
                   from when
    evaluations.py evaluation requests (평가 신청), their queue and the worker that plays their games into run dirs
                   (each seed once per lineup; a stop's reason is fixed Korean text, never the endpoint's host)
    workers.py     model calls handed to other computers (워커): a seat's call goes to a connected worker with a
                   free slot, else runs here; a worker's games raise the evaluation and model-room limits
    worker.py      the worker itself (python -m arena.worker; image web/deploy/worker): asks the server for calls
"""
