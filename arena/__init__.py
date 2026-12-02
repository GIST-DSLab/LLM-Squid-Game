"""The web arena's server side without screens (spec: .scratch/arena-registered-models): Owners (등록자) and their login,
registered models, evaluation requests and their queue, the worker that plays them, lineups (later difficulties).

The pages of web/pages call into this package; nothing here imports ``web``. Outside the engine's line limit (CLAUDE.md).

    accounts.py   Owner accounts (GitHub numeric id + login) and login tokens (only their hash is kept, 30 days)
    github.py     the GitHub OAuth app: the authorize address, and code -> the GitHub user (public profile only)
    registered.py registered models (등록 모델): register after one check call, the Owner's and the public view,
                  the connection with the API key decrypted (WEB5_MODEL_KEY_SECRET)
    endpoint.py   a registered model's endpoint: the strict address check (https, public IPs only) and the strict
                  call (no usage.completion_tokens = an error, never 0)
    settings.py   the numbers in one place: games played at once (WEB5_EVAL_CONCURRENCY, default 2), games per request (10),
                  their seeds (the v33 experiment's 4101-4110), the registered models' experiment folder
    lineups.py    the lineups a registered model is evaluated in (now its self-play lineup) and how each seat is called
    evaluations.py evaluation requests (평가 신청), their queue and the worker that plays their games into run dirs
"""
