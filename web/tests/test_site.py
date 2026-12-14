"""The site as a whole, over whichever page folders exist (web/pages/*): the app boots, every page loads, and every
page's top bar links the game log and the leaderboard (a link whose page is gone hides itself: web/shared/site-lang.js)."""

from __future__ import annotations

from web.server.app import PAGES


def test_every_page_loads_and_links_the_others(client):
    assert client.get("/api/health").status_code == 200
    pages = [h for h in sorted(PAGES.glob("*/static/*.html")) if 'http-equiv="refresh"' not in h.read_text()]  # not redirects
    for page in (h.name for h in pages):
        r = client.get(f"/{page}")
        assert r.status_code == 200 and client.head(f"/{page}").status_code == 200, page
        assert 'href="monitor/"' in r.text and "data-api-href" not in r.text and 'href="leaderboard.html"' in r.text, page  # the game log stays on the site
    assert client.head("/no-such-page.html").status_code == 404  # what makes a link to a deleted page hide


def test_every_top_bar_links_the_qna_page():
    """Every page with the site's page links has the Q&A link last, as the home page has it (monitor's pages one level up)."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    pages = [p for p in root.glob("pages/*/**/*.html") if '<nav class="tabs"' in p.read_text(encoding="utf-8")]
    assert len(pages) >= 12
    for p in pages:
        nav = re.search(r'<nav class="tabs"[^>]*>(.*?)</nav>', p.read_text(encoding="utf-8"), re.S).group(1)
        up = "../" if p.parent.name == "viewer" else ""
        links = re.findall(r'<a href="([^"]+)"', nav)
        assert links[-1] == f"{up}qna.html" and f'Q&amp;A <span class="nav-ko">질문 · 요청</span></a>' in nav, p.name
