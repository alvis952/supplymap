#!/usr/bin/env python3
"""Builds the public website into _site/ from this repository's data.

  python build_site.py          then open _site/index.html through any web server,
                                e.g.  python -m http.server -d _site 8000

The page itself lives in site/ (index.html, app.js, style.css). This script copies it
and writes, for the page to read:
  _site/data/industries.json        the list of industries, in menu order
  _site/data/<industry>.json        every company (with its logo, if saved), every
                                    approved link and fact, news and quarterly results
  _site/data/ships.json             the latest Baltic tanker snapshot
  (each industry file also carries the latest prices from data/prices.json)
  _site/logos/<domain>.png          company logos
The pages workflow (.github/workflows/pages.yml) runs this and publishes _site/.
"""
import json
import re
from datetime import datetime, timedelta, timezone
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"
ORDER = ["ai-chips", "energy", "medicines", "ev-batteries", "oil-gas-shipping", "space"]  # menu order; others follow


def load(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


LOGO_EXT = "png"


def shrink_logos(src, dst):
    """Logos show at 40px at most, so ship 96px WebP copies (sharp on 2x screens, a tenth of the bytes).
    Without Pillow the original PNGs are copied as they are."""
    global LOGO_EXT
    dst.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
    except ImportError:
        for f in src.glob("*.png"):
            shutil.copy2(f, dst / f.name)
        LOGO_EXT = "png"
        return
    for f in src.glob("*.png"):
        im = Image.open(f)
        im = im.convert("RGBA") if im.mode not in ("RGBA", "RGB") else im
        im.thumbnail((96, 96), Image.LANCZOS)
        im.save(dst / (f.stem + ".webp"), "WEBP", quality=88, method=6)
    LOGO_EXT = "webp"


def industry(name, logos, prices=None, hist=None):
    prices, hist = prices or {}, hist or {}
    companies = load(ROOT / "industries" / name / "companies.json", [])
    meta = load(ROOT / "industries" / name / "industry.json", {})
    m = load(ROOT / "data" / name / "map_data.json", {})
    fin = load(ROOT / "data" / name / "financials.json", {})
    names = {c["name"] for c in companies}
    return {
        "id": name,
        "title": meta.get("title", name),
        "columns": meta.get("columns") or [""],
        "updated": m.get("updated", ""),
        "companies": [{
            "name": c["name"], "col": c.get("col", 0), "role": c.get("role", ""),
            "ticker": c.get("ticker") or "", "domain": c.get("domain", ""),
            "logo": f"logos/{c['domain']}.{LOGO_EXT}" if c.get("domain") in logos and c.get("logo", True) else "",
            "sec": bool(c.get("cik")), **({"agency": True} if c.get("agency") else {}),
        } for c in companies],
        # only links whose two ends are on this industry's list
        "edges": [e for e in m.get("edges", []) if e[0] in names and e[1] in names],
        "facts": [f for f in m.get("facts", []) if f[0] in names],
        "news": m.get("news", []),
        "financials": {k: v for k, v in fin.items() if k in names},
        # latest price and today's move per ticker, and US dollars per unit of each currency
        "quotes": {c["ticker"]: prices.get("quotes", {})[c["ticker"]] for c in companies
                   if c.get("ticker") and c["ticker"] in prices.get("quotes", {})},
        "fx": prices.get("fx", {"USD": 1.0}),
        "prices_updated": prices.get("updated", ""),
        "history": {c["ticker"]: hist[c["ticker"]] for c in companies if c.get("ticker") and c["ticker"] in hist},
    }


def add_analytics(out, token):
    """Cloudflare Web Analytics (free, no cookies). Off until site/config.json has "cf_analytics_token".
    The beacon loads after the page has finished, so it never slows the first paint."""
    if not re.fullmatch(r"[0-9a-f]{32}", token or ""):
        return 0
    tag = ("<script>addEventListener('load',function(){var s=document.createElement('script');"
           "s.src='https://static.cloudflareinsights.com/beacon.min.js';s.defer=1;"
           f"s.setAttribute('data-cf-beacon','{{\"token\":\"{token}\"}}');document.body.appendChild(s)}})</script>")
    n = 0
    for f in out.rglob("*.html"):
        t = f.read_text()
        if "</body>" in t and "cloudflareinsights" not in t:
            f.write_text(t.replace("</body>", tag + "\n</body>", 1)); n += 1
    print(f"analytics: {n} pages")
    return n


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "site", OUT)
    (OUT / "data").mkdir()
    logos = set()
    if (ROOT / "logos").is_dir():
        logos = {p.stem for p in (ROOT / "logos").glob("*.png")}
        shrink_logos(ROOT / "logos", OUT / "logos")
    found = [p.name for p in (ROOT / "industries").iterdir() if (p / "companies.json").exists()
             and not load(p / "industry.json", {}).get("draft")]   # drafts collect data but stay off the site
    names = [n for n in ORDER if n in found] + sorted(n for n in found if n not in ORDER)
    menu, all_data = [], []
    prices = load(ROOT / "data" / "prices.json", {})
    hist = load(ROOT / "data" / "price_history.json", {}).get("series", {})
    for n in names:
        data = industry(n, logos, prices, hist)
        # the month of headlines lives in its own file (loaded by News and company pages); the map gets the newest 60
        cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%MZ")
        month = [x for x in data["news"] if x[0] >= cutoff]
        (OUT / "data" / f"{n}.news.json").write_text(json.dumps(month, ensure_ascii=False, separators=(",", ":")))
        (OUT / "data" / f"{n}.json").write_text(json.dumps(dict(data, news=month[:60]), ensure_ascii=False, separators=(",", ":")))
        data["news"] = month
        all_data.append(data)
        menu.append({"id": n, "title": data["title"], "companies": len(data["companies"])})
    (OUT / "data" / "industries.json").write_text(json.dumps(menu, ensure_ascii=False))
    shutil.copy(ROOT / "ships" / "latest.json", OUT / "data" / "ships.json") if (ROOT / "ships" / "latest.json").exists() else None
    (OUT / ".nojekyll").write_text("")
    import seo
    base = load(ROOT / "site" / "config.json", {}).get("site_url") or "https://alvis952.github.io/supplymap/"
    print(f"search pages: {seo.write(OUT, base, all_data)}")
    add_analytics(OUT, load(ROOT / "site" / "config.json", {}).get("cf_analytics_token", ""))
    print(f"site: {len(menu)} industries, {sum(i['companies'] for i in menu)} companies, {len(logos)} logos -> {OUT}")


if __name__ == "__main__":
    main()
