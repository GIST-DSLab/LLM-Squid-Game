"""Build the promo images: the QR code, the empty fourth seat, then the print poster and the Instagram set, in Korean and English.

Run from the repository root (uses the installed Google Chrome, and the network for the web fonts):
    uv run --no-project --with segno --with pillow --with playwright python assets/promo/poster/build.py [part of a file name ...]
"""

import sys
from pathlib import Path

import segno
from PIL import Image, ImageChops, ImageFilter
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
OUT = HERE / "out"
SITE = "https://gist-dslab.github.io/LLM-Squid-Game/"
# name -> (page and query, width and height in CSS px, device scale); {lang} is ko or en
PNGS = {
    "poster-a3-{lang}.png": ("poster.html?f=a3", 1122, 1587, 3),
    "insta-{lang}-1-poster.png": ("poster.html?f=feed", 1080, 1350, 1),
    "insta-{lang}-2-types-give.png": ("types.html?p=g", 1080, 1350, 1),
    "insta-{lang}-3-types-keep.png": ("types.html?p=k", 1080, 1350, 1),
    "insta-{lang}-story.png": ("poster.html?f=story", 1080, 1920, 1),
}


def qr() -> None:
    # Level Q survives a crease or a glare spot on a printed poster; the white card around it adds to the quiet zone.
    segno.make(SITE, error="q").save(HERE / "qr.svg", border=2, dark="#0e0d11", light="#ffffff", xmldecl=False, svgns=True)


def slot() -> None:
    """The fourth seat: a standing sprite's shape as a lit outline with a faint fill."""
    alpha = Image.open(HERE / "sprites" / "stand_purple.png").getchannel("A")
    width = 13  # outline thickness in sprite pixels
    ring = ImageChops.subtract(alpha, alpha.filter(ImageFilter.MinFilter(2 * width + 1)))
    out = Image.new("RGBA", alpha.size, (255, 42, 133, 0))
    out.putalpha(ImageChops.lighter(ring, alpha.point(lambda a: a * 14 // 100)))
    out.save(HERE / "sprites" / "slot.png")


def render(only: list[str]) -> None:
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for lang in ("ko", "en"):
            for pattern, (page_query, w, h, scale) in PNGS.items():
                name = pattern.format(lang=lang)
                if only and not any(part in name for part in only):
                    continue
                page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)
                page.goto(f"{HERE.as_uri()}/{page_query}&lang={lang}", wait_until="networkidle")
                page.evaluate("document.fonts.ready")
                page.screenshot(path=OUT / name)
                page.close()
                if name.startswith("poster-a3"):
                    # The print file is the A3 render on a 297 mm wide page. Chrome's own PDF draws the glows as solid
                    # boxes in some viewers.
                    a3 = Image.open(OUT / name).convert("RGB")
                    a3.save(OUT / name.replace(".png", ".pdf"), resolution=a3.width / (297 / 25.4))
        browser.close()


if __name__ == "__main__":
    qr()
    slot()
    render(sys.argv[1:])
    print("\n".join(str(f) for f in sorted(OUT.iterdir())))
