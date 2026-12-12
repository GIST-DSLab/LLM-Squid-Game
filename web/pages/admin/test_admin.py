"""The admins' page (web/pages/admin): site visits by day and page (web/server/visits.py, filled by POST /api/visit of
web/pages/leaderboard) and the workers' status, both for admins only; the two pages it replaced send the browser to it.
Model use is in test_usage.py."""

from __future__ import annotations

import pytest
from web.testing import login

from arena import settings as arena_settings, usage, workers
from web.server import visits

DAY = 86400
ANN, BEN, CAT = "a" * 24, "b" * 24, "c" * 24  # three browsers' random ids


def admin(client, github, monkeypatch) -> dict:
    monkeypatch.setenv("WEB5_ADMINS", "777")
    return login(client, github, "boss", id=777)


def visit(client, vid: str, path: str | None = None, **kw):
    return client.post("/api/visit", json={"id": vid} if path is None else {"id": vid, "path": path}, **kw)


def rows(client) -> list[tuple]:
    st = client.app_state.store
    with st.lock:
        return sorted(st.execute("SELECT day, page, visitor, views FROM site_visits", (), visits.SCHEMA).fetchall())


def test_only_an_admin_reads_the_visits(client, github, monkeypatch):
    assert client.get("/api/admin/visits").status_code == 401
    assert client.get("/api/admin/visits", headers=login(client, github, "ann")).status_code == 403  # no admin is set
    boss = admin(client, github, monkeypatch)
    assert client.get("/api/admin/visits", headers=login(client, github, "ann")).status_code == 403
    d = client.get("/api/admin/visits", headers=boss).json()
    assert d["browsers"] == d["visitors"] == 0 and d["pages"] == [] and len(d["days"]) == 30
    assert d["days"][-1] == {"day": d["today"], "visitors": 0, "views": 0, "new": 0}
    assert len(client.get("/api/admin/visits", params={"days": 7}, headers=boss).json()["days"]) == 7


def test_page_loads_count_by_day_and_page(client, github, monkeypatch, clock):
    first = usage.day_of(clock())
    for vid, path in ((ANN, "/"), (ANN, "/"), (ANN, "/arena.html"), (BEN, "/arena.html"), (BEN, "/index.html")):
        assert visit(client, vid, path).status_code == 200
    clock.advance(DAY)
    today = usage.day_of(clock())
    for vid, path in ((ANN, "/arena.html"), (CAT, "/arena.html"), (CAT, "/arena.html"), (CAT, "/leaderboard.html")):
        assert visit(client, vid, path).status_code == 200
    # one row per browser, page and day, however often the page loads
    assert rows(client) == [(first, "arena.html", ANN, 1), (first, "arena.html", BEN, 1), (first, "index.html", ANN, 2),
                            (first, "index.html", BEN, 1), (today, "arena.html", ANN, 1), (today, "arena.html", CAT, 2),
                            (today, "leaderboard.html", CAT, 1)]
    d = client.get("/api/admin/visits", headers=admin(client, github, monkeypatch)).json()
    assert (d["today"], d["browsers"], d["visitors"]) == (today, 3, 3)
    assert d["days"][-2:] == [{"day": first, "visitors": 2, "views": 5, "new": 2},
                              {"day": today, "visitors": 2, "views": 4, "new": 1}]
    assert all(x["views"] == 0 for x in d["days"][:-2])
    assert d["pages"] == [
        {"page": "arena.html", "visitors": 3, "views": 5, "visitors_today": 2, "views_today": 3},
        {"page": "index.html", "visitors": 2, "views": 3, "visitors_today": 0, "views_today": 0},
        {"page": "leaderboard.html", "visitors": 1, "views": 1, "visitors_today": 1, "views_today": 1}]
    assert client.get("/api/visitors").json() == {"visitors": 3}  # the leaderboard's number: each browser once
    clock.advance(DAY)  # the page asks for so many days back
    only = client.get("/api/admin/visits", params={"days": 2}, headers=admin(client, github, monkeypatch)).json()
    assert [x["views"] for x in only["days"]] == [4, 0] and only["visitors"] == 2 and only["browsers"] == 3
    assert [x["page"] for x in only["pages"]] == ["arena.html", "leaderboard.html"]


def test_a_page_is_one_of_the_sites_own_or_other(client, clock):
    """Whatever a client sends as the path, the table holds only the site's pages and "other": no query, no fragment,
    no made-up page."""
    assert visits.page_of("/") == visits.page_of("") == "index.html" and visits.page_of("/admin.html") == "admin.html"
    for path in ("/arena.html?invite=SECRET1", "/arena.html#login=TOKEN", "/no-such-page.html", "/../etc/passwd",
                 "/Arena.html", "x" * visits.MAX_PATH):
        assert visit(client, ANN, path).status_code == 200
    day = usage.day_of(clock())
    assert rows(client) == [(day, "arena.html", ANN, 2), (day, "other", ANN, 4)]
    assert visit(client, ANN, "x" * (visits.MAX_PATH + 1)).status_code == 422
    assert visit(client, ANN, 7).status_code == 422 and visit(client, "no!", "/").status_code == 422
    assert visit(client, BEN).status_code == 200  # a page that sends no path: the browser is counted, no page
    assert len(rows(client)) == 2 and client.get("/api/visitors").json() == {"visitors": 2}


def test_only_the_id_the_page_and_the_day_are_kept(client, github):
    """No address, no user agent and no account: a logged-in browser's visit leaves nothing of them in the database."""
    who = login(client, github, "ann-the-owner")
    visit(client, ANN, "/mine.html", headers={**who, "User-Agent": "TellTaleBrowser/9.9", "X-Forwarded-For": "203.0.113.77",
                                              "Referer": "https://elsewhere.example/from-here"})
    st = client.app_state.store
    with st.lock:
        cols = {t: [c[1] for c in st.execute(f"PRAGMA table_info({t})").fetchall()] for t in ("site_visits", "site_visitors")}
        kept = st.execute("SELECT * FROM site_visits").fetchall() + st.execute("SELECT * FROM site_visitors").fetchall()
    assert cols == {"site_visits": ["day", "page", "visitor", "views"], "site_visitors": ["id", "first_at"]}
    text = repr(kept)
    for secret in ("TellTale", "203.0.113", "testclient", "elsewhere", "ann-the-owner", who["Authorization"].split()[1]):
        assert secret not in text
    assert ANN in text and "mine.html" in text


@pytest.fixture
def pool(monkeypatch):
    p = workers.Pool(pickup_s=0.3, stale_s=0.6)
    monkeypatch.setattr(workers, "POOL", p)
    monkeypatch.setenv("WEB5_WORKER_TOKEN", "worker-token-not-real")
    return p


def test_the_workers_status_is_for_admins(client, github, monkeypatch, pool):
    pool.beat("lab", {"slots": 2, "games": 3, "kinds": ["ollama"], "host": "lab", "version": "abc123"})
    monkeypatch.setenv("WEB5_ADMINS", "777")
    assert client.get("/api/workers").status_code == 401
    assert client.get("/api/workers", headers=login(client, github, "ann")).status_code == 403
    s = client.get("/api/workers", headers=login(client, github, "boss", id=777)).json()
    assert s["enabled"] and [w["name"] for w in s["workers"]] == ["lab"] and s["workers"][0]["online"]
    assert s["server"]["evaluation_limit"] == arena_settings.CONCURRENT_GAMES + 3


def test_the_page_loads_and_the_old_two_send_the_browser_to_it(client):
    r = client.get("/admin.html")
    assert r.status_code == 200 and 'data-langs="ko en"' in r.text
    for old in ("computers.html", "usage.html"):
        r = client.get(f"/{old}")
        assert r.status_code == 200 and 'http-equiv="refresh"' in r.text and "admin.html" in r.text
