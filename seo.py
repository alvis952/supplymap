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
JUNK = re.compile(r"market cap|technical analysis|seasonal|total return futures|returns chart|stock price|how many shares", re.I)  # quote-page titles, not news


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


def _join(names, n=4):
    names = list(names)
    if len(names) > n:
        return ", ".join(names[:n]) + f" and {len(names) - n} more"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def _money(v, cur):
    a = abs(v)
    n, u = (a / 1e12, "T") if a >= 1e12 else (a / 1e9, "B") if a >= 1e9 else (a / 1e6, "M")
    return f"{'-' if v < 0 else ''}{'$' if cur == 'USD' else ''}{n:.3g}{u}{'' if cur == 'USD' else ' ' + cur}"


def _day(iso):
    d = date.fromisoformat(iso[:10])
    return f"{d:%b} {d.day}, {d.year}"


def _fit(options, width=60):
    """The first title that Google shows in full, with the brand added when there is room."""
    t = next((o for o in options if len(o) <= width), options[-1])
    return t + " | SupplyMap" if len(t) + 12 <= width else t


def company_title(name, tick, sup, cus, linked, industry):
    """Lead with the answer (real names), not with the topic: that is what earns the click."""
    more = lambda names, n: f" + {len(names) - n} more" if len(names) > n else ""
    if sup and cus:
        n = f" + {len(sup) + len(cus) - 2} more" if len(sup) + len(cus) > 2 else ""
        return _fit([f"{name} suppliers and customers: {sup[0]}, {cus[0]}{n}", f"{name} suppliers and customers{tick}", f"{name} suppliers and customers"])
    if sup:
        return _fit([f"{name} suppliers: {', '.join(sup[:k])}{more(sup, k)}" for k in (3, 2, 1)] + [f"{name} suppliers"])
    if cus:
        return _fit([f"{name} customers: {', '.join(cus[:k])}{more(cus, k)}" for k in (3, 2, 1)] + [f"{name} customers"])
    return _fit([f"{name}{tick} competitors and results" if linked else f"{name}{tick} in the {industry} supply chain", f"{name}{tick}"])


# the words people search for, and the same words in the page's heading
INDUSTRY_NAMES = {"ai-chips": "AI chip supply chain", "energy": "Energy supply chain", "medicines": "Pharmaceutical supply chain",
                  "ev-batteries": "EV battery supply chain", "oil-gas-shipping": "Oil and gas supply chain", "space": "Space industry supply chain"}


def summary(name, c, I, g):
    """Plain sentences about where a company sits in one industry, built only from the map's own data."""
    cols, i = I["columns"], c.get("col", 0)
    stage = (cols[i] if i < len(cols) else "") or I["title"]
    sup, cus, riv, own = [sorted({o for o, _ in x[1]}) for x in g]
    out = [f"{name} is one of {len(I['companies'])} companies on SupplyMap's {I['title']} map, in the \"{stage}\" stage"
           + (f", which sits between \"{cols[i - 1]}\" and \"{cols[i + 1]}\"." if 0 < i < len(cols) - 1 else ".")]
    if sup: out.append(f"It buys from {_join(sup)}.")
    if cus: out.append(f"It sells to {_join(cus)}.")
    if riv: out.append(f"It competes with {_join(riv)}.")
    if own: out.append(f"It has ownership ties with {_join(own)}.")
    if not (sup or cus or riv or own):
        out.append("No supplier or customer link has been confirmed in a public filing yet. Most companies only have to name a customer that passes 10% of revenue.")
    return " ".join(out)


def results(name, I):
    f = I.get("financials", {}).get(name) or {}
    q = [x for x in f.get("quarters", []) if x.get("revenue")][-4:]
    if not q:
        return ""
    cur, last = f.get("currency", "USD"), q[-1]
    t = f"In the quarter that ended {_day(last['end'])}, {name} reported revenue of {_money(last['revenue'], cur)}"
    if last.get("net_income") is not None:
        t += f" and a {'loss' if last['net_income'] < 0 else 'profit'} of {_money(abs(last['net_income']), cur)}"
    rows = "".join(f"<tr><td>{_day(x['end'])}</td><td>{_money(x['revenue'], cur)}</td><td>{_money(x['net_income'], cur) if x.get('net_income') is not None else '-'}</td></tr>" for x in reversed(q))
    src = E(f.get("source") or "company reports")
    if str(f.get("url", "")).startswith("http"):
        src = f'<a href="{E(f["url"])}" rel="noopener nofollow">{src}</a>'
    return (f"<h2>Revenue and profit</h2><p>{E(t)}.</p><table><thead><tr><th>Quarter ended</th><th>Revenue</th><th>Profit</th></tr></thead>"
            f"<tbody>{rows}</tbody></table><p class=\"muted\">Source: {src}</p>")


def write(out: Path, base: str, industries: list):
    """industries: the dicts build_site.industry() returns."""
    base = base.rstrip("/") + "/"
    urls = [(base, date.today().isoformat())]
    # merge each company across industries
    comp = {}
    for I in industries:
        for c in I["companies"]:
            d = comp.setdefault(c["name"], {"c": c, "inds": []})
            d["inds"].append(I)

    deg = {}
    for I in industries:
        for e in I["edges"]:
            for o in e[:2]:
                deg[o] = deg.get(o, 0) + 1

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
        # best-connected names first: they are the ones people recognise
        rank = lambda o: (-deg.get(o, 0), o)
        sup = sorted({o for _, g in groups for o, _ in g[0][1]}, key=rank)
        cus = sorted({o for _, g in groups for o, _ in g[1][1]}, key=rank)
        tick = f" ({c['ticker']})" if c.get("ticker") else ""
        linked = any(items for _, g in groups for _, items in g)
        title = company_title(name, tick, sup, cus, linked, d["inds"][0]["title"])
        bits = []
        if sup: bits.append("buys from " + _join(sup, 3))
        if cus: bits.append("sells to " + _join(cus, 3))
        desc = (f"{name} " + " and ".join(bits) if bits else f"{name}: {c.get('role', '').rstrip('.')}") + ". " + (
            "See the source for each link, plus share price, results and news." if linked else "See its share price, results and latest news.")
        heading = f"{name}{tick}" + (" suppliers and customers" if sup and cus else " suppliers" if sup else " customers" if cus else "")
        body = [f"<h1>{E(heading)}</h1>", f"<p class=\"muted\">{E(c.get('role', ''))}</p>"]
        for I, g in groups:
            me = next(x for x in I["companies"] if x["name"] == name)
            body.append(f'<p>{E(summary(name, me, I, g))} <a href="../../industry/{E(I["id"])}/">See the whole {E(I["title"])} supply chain</a>.</p>')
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
        res = next((r for r in (results(name, I) for I in d["inds"]) if r), "")
        if res:
            body.append(res)
        for I in d["inds"]:
            col = next(x for x in I["companies"] if x["name"] == name).get("col", 0)
            peers = [x for x in I["companies"] if x.get("col", 0) == col and x["name"] != name]
            if peers:
                body.append(f'<h2>Others in {E(I["columns"][col] if col < len(I["columns"]) else I["title"])}</h2><ul>' + "".join(
                    f'<li><a href="../{slug(x["name"])}/">{E(x["name"])}</a>: {E(x.get("role", ""))}</li>' for x in peers[:8]) + "</ul>")
        seen, heads = set(), []
        for n in sorted((n for I in d["inds"] for n in I.get("news", []) if name in n[2]), key=lambda n: n[0], reverse=True):
            if n[1] not in seen and not JUNK.search(n[1]) and str(n[4]).startswith("http"):
                seen.add(n[1])
                heads.append(n)
        heads = heads[:5]
        if heads:
            body.append(f"<h2>Recent {E(name)} headlines</h2><ul>" + "".join(
                f'<li><a href="{E(n[4])}" rel="noopener nofollow">{E(n[1])}</a> <span class="muted">{E(n[3])}, {_day(n[0])}</span></li>' for n in heads) + "</ul>")
        # when the page last really changed: its newest headline (no date at all is better than a made-up one)
        changed = heads[0][0][:10] if heads else ""
        url = f"{base}company/{s}/"
        p = out / "company" / s
        p.mkdir(parents=True, exist_ok=True)
        (p / "index.html").write_text(page(title, desc[:300], url, "\n".join(body)))
        urls.append((url, changed))

    for I in industries:
        body = [f"<h1>{E(INDUSTRY_NAMES.get(I['id'], I['title'] + ' supply chain'))}</h1>",
                f'<p><a class="btn" href="../../#{E(I["id"])}">Open the interactive {E(I["title"])} map</a></p>']
        cols = I["columns"]
        for i, col in enumerate(cols):
            cs = [c for c in I["companies"] if c.get("col", 0) == i]
            if not cs:
                continue
            body.append(f"<h2>{E(col or I['title'])}</h2><ul>" + "".join(
                f'<li><a href="../../company/{slug(c["name"])}/">{E(c["name"])}</a>{" (" + E(c["ticker"]) + ")" if c.get("ticker") else ""}: {E(c.get("role", ""))}</li>' for c in cs) + "</ul>")
        url = f"{base}industry/{I['id']}/"
        title = _fit([f"{INDUSTRY_NAMES.get(I['id'], I['title'] + ' supply chain')}: {len(I['companies'])} companies, stage by stage"])
        desc = f"The companies behind each stage: {', '.join(x if x[:2].isupper() else x[:1].lower() + x[1:] for x in cols)}. {len(I['edges'])} links between them, each with its source."
        p = out / "industry" / I["id"]
        p.mkdir(parents=True, exist_ok=True)
        (p / "index.html").write_text(page(title, desc, url, "\n".join(body)))
        urls.append((url, str(I.get("updated", ""))[:10]))

    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{E(u)}</loc>" + (f"<lastmod>{t}</lastmod>" if re.fullmatch(r"\d{4}-\d\d-\d\d", t) else "") + "</url>\n" for u, t in urls) + "</urlset>\n")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n")
    return len(urls)
