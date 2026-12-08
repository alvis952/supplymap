#!/usr/bin/env python3
"""Company logos for the map, saved once and served from this repo.

  python logos.py            fetch the logo of every company that has none yet
  python logos.py --refresh  fetch them all again

Each company in industries/<name>/companies.json has a `domain` (its website, like
"nvidia.com"). This saves that site's own icon as logos/<domain>.png, using Google's
public favicon service, icon.horse and DuckDuckGo (the biggest image wins), so the
website never has to load images from other sites.
A company that is in two industries shares one file. logos/index.json lists every
saved logo with its width in pixels, so a page can fall back to initials for tiny ones.
Some sites block these services (AMD, TSMC); those companies keep their initials.
When a service answers with a stand-in letter instead of the real logo, set
`"logo": false` on that company in companies.json and delete its file. Nothing about you is sent:
the request carries only the company's domain.
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "logos"
SERVICES = ("https://www.google.com/s2/favicons?sz=128&domain={}",
            "https://icon.horse/icon/{}",
            "https://icons.duckduckgo.com/ip3/{}.ico")
PNG = b"\x89PNG\r\n\x1a\n"


def domains():
    """Every company domain across all industries, sorted, without repeats."""
    found = set()
    for f in sorted((ROOT / "industries").glob("*/companies.json")):
        found.update(c["domain"] for c in json.loads(f.read_text()) if c.get("domain") and c.get("logo", True))
    return sorted(found)


def png_size(data):
    """Width of a PNG, or 0 when the bytes are not a usable PNG."""
    if not data or not data.startswith(PNG) or len(data) < 400:
        return 0  # not a PNG, or a placeholder (Google answers unknown sites with a tiny globe)
    return int.from_bytes(data[16:20], "big")


def fetch(domain, get=None):
    """PNG bytes of one site's icon from whichever service has the biggest, or None."""
    get = get or (lambda url: urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": "SupplyMap logos"}), timeout=20).read())
    best, best_w = None, 0
    for service in SERVICES:
        try:
            data = get(service.format(urllib.parse.quote(domain)))
        except Exception:
            continue
        w = png_size(data)
        if w > best_w:
            best, best_w = data, w
        if best_w >= 128:
            break
    return best


def main(argv):
    OUT.mkdir(exist_ok=True)
    refresh = "--refresh" in argv
    saved = missing = 0
    for d in domains():
        path = OUT / f"{d}.png"
        if path.exists() and not refresh:
            continue
        data = fetch(d)
        if data:
            path.write_bytes(data)
            saved += 1
        else:
            missing += 1
        time.sleep(0.2)
    sizes = {f.stem: png_size(f.read_bytes()) for f in sorted(OUT.glob("*.png"))}
    (OUT / "index.json").write_text(json.dumps(sizes, indent=1) + "\n")
    print(f"logos: {saved} saved, {missing} not found, {len(list(OUT.glob('*.png')))} on disk")


if __name__ == "__main__":
    main(sys.argv)
