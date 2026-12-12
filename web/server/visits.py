"""Site visits: how many browsers open the site's pages, by day (KST) and page. Every page's login.js posts a random id
kept in that browser with the page's path (POST /api/visit, web/pages/leaderboard); the leaderboard shows the total
(GET /api/visitors) and the admin page the rest (GET /api/admin/visits, web/pages/admin). What is kept is that id, the
page and the day: no address, no user agent, no account. Tables made on first use in the web store's database.

    record(store, now, vid, path)  one page load: the browser is counted once ever (site_visitors) and, when the page
                                   says which page it is, once per day and page (site_visits; ``views`` counts that
                                   browser's loads of the page that day)
    total(store)                   how many browsers have ever opened the site
    view(store, now, days)         the last ``days`` days: per day the browsers, page loads and new browsers; per page
                                   the same over those days and today; the browsers over those days and ever
"""

from __future__ import annotations

import functools
from pathlib import Path

from arena.usage import day_of

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS site_visitors (id TEXT PRIMARY KEY, first_at REAL)",
    "CREATE TABLE IF NOT EXISTS site_visits (day TEXT, page TEXT, visitor TEXT, views INTEGER, "
    "PRIMARY KEY (day, page, visitor))",
)
PAGES = Path(__file__).resolve().parents[1] / "pages"
MAX_PATH = 80
OTHER = "other"
DAY_S = 86400


@functools.lru_cache(maxsize=1)
def known() -> frozenset[str]:
    """The pages the site serves, as paths under the site root (web/pages/*/static/**/*.html)."""
    return frozenset(p.relative_to(static).as_posix() for static in PAGES.glob("*/static") for p in static.rglob("*.html"))


def page_of(path: str) -> str:
    """The page a browser's path names: one of the site's own files, or OTHER. Anything a client sends lands on this
    short fixed list, so the table cannot be filled with made-up pages."""
    page = path[:MAX_PATH].split("?")[0].split("#")[0].lstrip("/") or "index.html"
    return page if page in known() else OTHER


def record(store, now: float, vid: str, path: str | None = None) -> None:
    with store.lock:
        store.execute("INSERT INTO site_visitors (id, first_at) VALUES (?, ?) ON CONFLICT (id) DO NOTHING", (vid, now), SCHEMA)
        if path is not None:
            store.execute("INSERT INTO site_visits (day, page, visitor, views) VALUES (?, ?, ?, 1) "
                          "ON CONFLICT (day, page, visitor) DO UPDATE SET views = site_visits.views + 1",
                          (day_of(now), page_of(path), vid), SCHEMA)


def total(store) -> int:
    with store.lock:
        return int(store.execute("SELECT COUNT(*) FROM site_visitors", (), SCHEMA).fetchone()[0])


def view(store, now: float, days: int = 30) -> dict:
    span = [day_of(now - i * DAY_S) for i in range(days - 1, -1, -1)]  # oldest first, today last
    first, today = span[0], span[-1]
    first_at = now - (now + 9 * 3600) % DAY_S - (days - 1) * DAY_S  # midnight in Korea, ``days`` days back
    with store.lock:
        def rows(sql: str, params: tuple) -> list:
            return store.execute(sql, params, SCHEMA).fetchall()

        by_day = rows("SELECT day, COUNT(DISTINCT visitor), SUM(views) FROM site_visits WHERE day >= ? GROUP BY day", (first,))
        by_page = rows("SELECT page, COUNT(DISTINCT visitor), SUM(views) FROM site_visits WHERE day >= ? GROUP BY page", (first,))
        page_today = rows("SELECT page, COUNT(*), SUM(views) FROM site_visits WHERE day = ? GROUP BY page", (today,))
        visitors = rows("SELECT COUNT(DISTINCT visitor) FROM site_visits WHERE day >= ?", (first,))[0][0]
        firsts = rows("SELECT first_at FROM site_visitors WHERE first_at >= ?", (first_at,))
        browsers = rows("SELECT COUNT(*) FROM site_visitors", ())[0][0]
    out = {d: {"day": d, "visitors": 0, "views": 0, "new": 0} for d in span}
    for d, n, views in by_day:
        if d in out:
            out[d].update(visitors=int(n), views=int(views))
    for (t,) in firsts:
        if day_of(t) in out:
            out[day_of(t)]["new"] += 1
    now_by_page = {p: (int(n), int(views)) for p, n, views in page_today}
    pages = [{"page": p, "visitors": int(n), "views": int(views), "visitors_today": now_by_page.get(p, (0, 0))[0],
              "views_today": now_by_page.get(p, (0, 0))[1]} for p, n, views in by_page]
    pages.sort(key=lambda x: (-x["views"], x["page"]))
    return {"today": today, "browsers": int(browsers), "visitors": int(visitors), "days": [out[d] for d in span],
            "pages": pages}
