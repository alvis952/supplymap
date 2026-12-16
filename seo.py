"""Plain, search-friendly pages so Google can find SupplyMap.

The map itself is drawn by JavaScript, which search engines read poorly. This writes,
next to it, one simple HTML page per company and per industry (who supplies whom,
with sources), plus sitemap.xml and robots.txt. Each page links into the live map.

  _site/company/<slug>/index.html
  _site/industry/<id>/index.html
  _site/sitemap.xml, _site/robots.txt

The site's public address comes from site/config.json ("site_url").
"""
import html
import re
import unicodedata
from datetime import date
from pathlib import Path

E = html.escape


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "company"


def page(title, desc, canonical, body, depth=2):
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{E(canonical)}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{E(canonical)}">
<meta property="og:type" content="website">
<meta property="og:image" content="https://supplymap.app/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@SupplyMap">
<meta name="theme-color" content="#6b55d6">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<nav class="top"><a class="brand" href="{up}">SupplyMap</a></nav>
<main class="seo">
{body}
</main>
<footer><p>SupplyMap shows public information and is not investment advice. Every connection comes from company filings or public reporting, with its source.</p>
<p class="links"><a href="{up}">Open the map</a><a href="{up}#pricing">Plans</a></p>
<p class="copy">© 2026 SupplyMap. All rights reserved. Company data comes from public filings and reports, each linked to its source.</p></footer>
</body>
</html>
"""


def _src(e):
    return f'{E(e[3])}{" (estimate)" if len(e) > 6 and e[6] else ""} · <a href="{E(e[5])}" rel="noopener nofollow">{E(e[4])}</a>' if str(e[5]).startswith("http") else E(e[3])


def write(out: Path, base: str, industries: list):
    """industries: the dicts build_site.industry() returns."""
    base = base.rstrip("/") + "/"
    urls = [base]
    # merge each company across industries
    comp = {}
    for I in industries:
        for c in I["companies"]:
            d = comp.setdefault(c["name"], {"c": c, "inds": []})
            d["inds"].append(I)

    for name, d in comp.items():
        c, s = d["c"], slug(name)
        groups = []
        for I in d["inds"]:
            E_ = I["edges"]
            g = [
                ("Suppliers", [(e[0], e) for e in E_ if e[2] == "supply" and e[1] == name]),
                ("Customers", [(e[1], e) for e in E_ if e[2] == "supply" and e[0] == name]),
                ("Competitors", [(e[1] if e[0] == name else e[0], e) for e in E_ if e[2] == "rival" and name in e[:2]]),
                ("Ownership ties", [(e[1] if e[0] == name else e[0], e) for e in E_ if e[2] == "stake" and name in e[:2]]),
            ]
            groups.append((I, g))
        sup = sorted({o for _, g in groups for o, _ in g[0][1]})
        cus = sorted({o for _, g in groups for o, _ in g[1][1]})
        tick = f" ({c['ticker']})" if c.get("ticker") else ""
        title = f"{name}{tick} suppliers, customers and competitors | SupplyMap"
        bits = []
        if sup: bits.append("suppliers include " + ", ".join(sup[:4]))
        if cus: bits.append("customers include " + ", ".join(cus[:4]))
        desc = f"Who supplies {name} and who buys from it: " + ("; ".join(bits) if bits else c.get("role", "")) + ". Every link sourced from filings. Free."
        body = [f"<h1>{E(name)}{E(tick)}</h1>", f"<p class=\"muted\">{E(c.get('role', ''))}</p>"]
        for I, g in groups:
            body.append(f'<p><a class="btn" href="../../#{E(I["id"])}/c/{E(name)}">See {E(name)} on the {E(I["title"])} map</a></p>')
            for label, items in g:
                if not items:
                    continue
                body.append(f"<h2>{label} <small class=\"muted\">({E(I['title'])})</small></h2><ul>")
                for o, e in items:
                    body.append(f'<li><a href="../{slug(o)}/">{E(o)}</a>: {_src(e)}</li>')
                body.append("</ul>")
        facts = [f for I in d["inds"] for f in I["facts"] if f[0] == name]
        if facts:
            body.append("<h2>Key facts</h2><ul>" + "".join(
                f'<li>{E(f[1])}' + (f' · <a href="{E(f[3])}" rel="noopener nofollow">{E(f[2])}</a>' if len(f) > 3 and str(f[3]).startswith("http") else "") + "</li>" for f in facts) + "</ul>")
        url = f"{base}company/{s}/"
        p = out / "company" / s
        p.mkdir(parents=True, exist_ok=True)
        (p / "index.html").write_text(page(title, desc[:300], url, "\n".join(body)))
        urls.append(url)

    for I in industries:
        body = [f"<h1>{E(I['title'])} supply chain</h1>",
                f'<p><a class="btn" href="../../#{E(I["id"])}">Open the interactive {E(I["title"])} map</a></p>']
        cols = I["columns"]
        for i, col in enumerate(cols):
            cs = [c for c in I["companies"] if c.get("col", 0) == i]
            if not cs:
                continue
            body.append(f"<h2>{E(col or I['title'])}</h2><ul>" + "".join(
                f'<li><a href="../../company/{slug(c["name"])}/">{E(c["name"])}</a>{" (" + E(c["ticker"]) + ")" if c.get("ticker") else ""}: {E(c.get("role", ""))}</li>' for c in cs) + "</ul>")
        url = f"{base}industry/{I['id']}/"
        title = f"{I['title']} supply chain: who supplies whom | SupplyMap"
        desc = f"Free map of the {I['title'].lower()} supply chain: {len(I['companies'])} companies across {len(cols)} stages, {len(I['edges'])} sourced links between suppliers, customers and competitors."
        p = out / "industry" / I["id"]
        p.mkdir(parents=True, exist_ok=True)
        (p / "index.html").write_text(page(title, desc, url, "\n".join(body)))
        urls.append(url)

    today = date.today().isoformat()
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{E(u)}</loc><lastmod>{today}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n")
    return len(urls)
