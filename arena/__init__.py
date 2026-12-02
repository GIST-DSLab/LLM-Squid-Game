"""The web arena's server side without screens (spec: .scratch/arena-registered-models): Owners (등록자) and their login,
and later registered models, evaluation requests and their queue, the worker that plays them, lineups and difficulties.

The pages of web/pages call into this package; nothing here imports ``web``. Outside the engine's line limit (CLAUDE.md).

    accounts.py   Owner accounts (GitHub numeric id + login) and login tokens (only their hash is kept, 30 days)
    github.py     the GitHub OAuth app: the authorize address, and code -> the GitHub user (public profile only)
"""
