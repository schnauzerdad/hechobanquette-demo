#!/usr/bin/env python3
"""Builds the GitHub Pages demo into docs/.  python3 build_demo.py
Uses the real booking form, dashboard and restaurant settings, with demo/backend.js in place of the server."""
import json
import shutil

from banquette import config

ROOT, OUT = config.ROOT, config.ROOT / "docs"
BANNER = """<div class="demo-banner"><p><strong>Demo only.</strong> No table is reserved and no email is sent. What you type stays in this browser.%s</p>
<a href="./">Sample website</a><a href="staff.html">Staff dashboard</a><button type="button" id="demo-reset">Reset demo</button></div>"""
HEAD = '<meta name="robots" content="noindex,nofollow"><link rel="stylesheet" href="banner.css">'
SCRIPTS = '<script src="config.js" defer></script><script src="backend.js" defer></script>'


def page(source, target, note=""):
    html = source.read_text(encoding="utf-8")
    for a, b in (('src="http://localhost:4310/', 'src="'), ('src="/', 'src="'), ('href="/', 'href="')):
        html = html.replace(a, b)
    html = html.replace("<title>", HEAD + "<title>Demo: ", 1)
    html = html.replace("<script", SCRIPTS + "<script", 1)
    start = html.index(">", html.index("<body")) + 1
    (OUT / target).write_text(html[:start] + BANNER % note + html[start:], encoding="utf-8")


def main():
    cfg = config.load()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    keep = ("id name description address phone color policy timezone slot_minutes booking_window_days min_notice_minutes "
            "max_party_online max_covers_per_slot turns services tables combinations seatings").split()
    data = {"group": {"name": cfg["group"]["name"]},
            "restaurants": [{k: r[k] for k in keep if k in r} for r in cfg["restaurants"]]}
    (OUT / "config.js").write_text("window.DEMO_CONFIG = %s;\n" % json.dumps(data, ensure_ascii=False), encoding="utf-8")
    for f in ("widget.js", "book.js", "manage.js", "staff.js", "app.css"):
        shutil.copy(ROOT / "public" / f, OUT / f)
    for f in ("backend.js", "banner.css"):
        shutil.copy(ROOT / "demo" / f, OUT / f)
    shutil.copy(ROOT / "examples" / "mural.svg", OUT / "mural.svg")
    page(ROOT / "examples" / "index.html", "index.html")
    page(ROOT / "public" / "book.html", "book.html")
    page(ROOT / "public" / "manage.html", "manage.html")
    page(ROOT / "public" / "staff.html", "staff.html", " If asked to sign in, any password works.")
    (OUT / ".nojekyll").touch()
    print("Built docs/")


if __name__ == "__main__":
    main()
