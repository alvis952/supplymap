"""Daily watchlist emails for Pro and Team members.

Once a day, for every Pro/Team member who has email alerts on, this collects what changed
for the companies on their watchlist since the last email:
  - new connections on the map (supplier, customer, competitor, ownership)
  - new SEC filings
  - news headlines (up to 3 per company)
  - big share-price moves (3% or more on the day)
and sends one calm, short email through Resend. Members with nothing new get no email.

Needs two GitHub secrets (never put them in the repo):
  SUPABASE_SERVICE_KEY  Supabase > Project Settings > API Keys > secret key
  RESEND_API_KEY        Resend > API Keys

  python alerts.py                 send for real
  python alerts.py --dry-run       build the emails, send nothing, save previews to _alerts/
  python alerts.py --test you@x    send one sample email (every watched company of that member) to that address

data/alerts_state.json remembers when the last email went out and which links were
already on the map, so nobody gets the same update twice.
"""
import html
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os

ROOT = Path(__file__).parent
STATE = ROOT / "data" / "alerts_state.json"
SITE = "https://supplymap.app/"
FROM = "SupplyMap <noreply@supplymap.app>"
REPLY_TO = "hello@supplymap.app"
MOVE = 3.0          # share-price moves at least this big (in %) are mentioned
MAX_NEWS = 3        # headlines per company
E = html.escape


def load(p, default):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def iso(t):
    """Any of our timestamp styles -> '2026-12-17T16:57' (UTC) for plain string comparison."""
    return str(t).replace(" ", "T").rstrip("Z")[:16]


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "company"


# ---------- what changed ----------
def industries():
    return sorted(p.name for p in (ROOT / "industries").iterdir() if (p / "companies.json").exists())


def snapshot_links():
    return {i: sorted(x["id"] for x in load(ROOT / "data" / i / "approved.json", []) if x.get("id")) for i in industries()}


def changes(since, old_links):
    """{(industry, company): [items]} where each item is (kind, text, url)."""
    out = {}
    add = lambda ind, name, item: out.setdefault((ind, name), []).append(item)
    quotes = load(ROOT / "data" / "prices.json", {}).get("quotes", {})
    for ind in industries():
        companies = load(ROOT / "industries" / ind / "companies.json", [])
        title = load(ROOT / "industries" / ind / "industry.json", {}).get("title", ind)
        # new connections (only when we have an earlier snapshot to compare with)
        if ind in old_links:
            seen = set(old_links[ind])
            for x in load(ROOT / "data" / ind / "approved.json", []):
                if x.get("type") != "edge" or not x.get("id") or x["id"] in seen:
                    continue
                verb = {"supply": "supplies", "rival": "competes with", "stake": "has an ownership tie with"}.get(x.get("kind"), "is linked to")
                text = f"New on the {title} map: {x['from']} {verb} {x['to']}" + (f" ({x['detail']})" if x.get("detail") else "")
                url = x.get("url") if str(x.get("url", "")).startswith("http") else ""
                for name in (x["from"], x["to"]):
                    add(ind, name, ("link", text, url))
        # new SEC filings
        for f in load(ROOT / "data" / ind / "new_filings.json", []):
            if iso(f.get("seen_at", "")) > since:
                add(ind, f["company"], ("filing", f"Filed a {f.get('form', 'report')} with the SEC", f.get("url", "")))
        # headlines
        per, heads = {}, set()
        for n in sorted(load(ROOT / "data" / ind / "news.json", []), key=lambda n: n.get("time", ""), reverse=True):
            if iso(n.get("time", "")) <= since:
                continue
            head = re.sub(r"[^a-z0-9]+", " ", n.get("title", "").lower())[:45]
            for name in n.get("companies", []):
                if (name, head) in heads:
                    continue
                heads.add((name, head))
                if per.get(name, 0) < MAX_NEWS:
                    per[name] = per.get(name, 0) + 1
                    add(ind, name, ("news", f"{n['title']} ({n.get('source', '')})".replace(" ()", ""), n.get("url", "")))
        # big moves
        for c in companies:
            q = quotes.get(c.get("ticker") or "", {})
            ch = q.get("change_pct")
            if isinstance(ch, (int, float)) and abs(ch) >= MOVE:
                add(ind, c["name"], ("price", f"Shares {'up' if ch > 0 else 'down'} {abs(ch):.1f}% on the day", ""))
    return out


# ---------- the email ----------
ORDER = {"link": 0, "filing": 1, "price": 2, "news": 3}


def digest(watch, found, everything=False):
    """watch: [(industry, name)]. Returns (subject, html, text) or None when nothing is new."""
    blocks, count = [], 0
    for ind, name in sorted(set(watch), key=lambda w: w[1].lower()):
        items = found.get((ind, name), [])
        if not items and not everything:
            continue
        items = sorted(dict.fromkeys(items), key=lambda i: ORDER[i[0]])
        count += len(items)
        blocks.append((ind, name, items))
    if not blocks or (not count and not everything):
        return None
    n_co = len([b for b in blocks if b[2]])
    subject = f"SupplyMap: {count} update{'s' if count != 1 else ''} on {n_co} watched compan{'ies' if n_co != 1 else 'y'}"
    h = [f'<div style="font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;color:#1d1b26;line-height:1.5">',
         f'<p style="font-size:20px;font-weight:800;color:#6b55d6;margin:0 0 4px"><img src="{SITE}icon-512.png" width="32" height="32" alt="" style="vertical-align:middle;border-radius:8px;margin-right:8px">SupplyMap</p>',
         f'<p style="color:#6b6880;margin:0 0 20px">What changed on your watchlist since the last email.</p>']
    t = ["SupplyMap: what changed on your watchlist since the last email.", ""]
    for ind, name, items in blocks:
        link = f"{SITE}#{ind}/c/{urllib.parse.quote(name)}"
        h.append(f'<h2 style="font-size:17px;margin:22px 0 6px"><a href="{E(link)}" style="color:#1d1b26;text-decoration:none">{E(name)}</a></h2><ul style="margin:0;padding-left:18px">')
        t.append(name)
        for kind, text, url in items or [("none", "Nothing new", "")]:
            label = E(text)
            h.append(f'<li style="margin:4px 0">' + (f'<a href="{E(url)}" style="color:#6b55d6">{label}</a>' if url else label) + "</li>")
            t.append(f"  - {text}" + (f"\n    {url}" if url else ""))
        h.append("</ul>")
        t.append("")
    foot = ("SupplyMap shows public information and is not investment advice. "
            "To stop these emails, open supplymap.app, tap your account at the top right and untick email alerts, "
            "or reply with \"unsubscribe\".")
    h.append(f'<p style="margin:28px 0 0"><a href="{SITE}" style="display:inline-block;background:#6b55d6;color:#fff;padding:10px 18px;border-radius:10px;text-decoration:none;font-weight:700">Open SupplyMap</a></p>')
    h.append(f'<p style="color:#8a8799;font-size:12px;margin-top:28px">{E(foot)}</p></div>')
    t += [f"Open SupplyMap: {SITE}", "", foot]
    return subject, "\n".join(h), "\n".join(t)


# ---------- Supabase and Resend ----------
def http(url, key=None, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def supabase(path):
    base = load(ROOT / "site" / "config.json", {}).get("supabase_url", "").rstrip("/")
    key = os.environ["SUPABASE_SERVICE_KEY"]
    h = {"apikey": key}
    if not key.startswith("sb_"):          # old-style JWT keys also need the Authorization header
        h["Authorization"] = f"Bearer {key}"
    return http(f"{base}/rest/v1/{path}", headers=h)


def members():
    """[(email, [(industry, name)])] for Pro/Team members with alerts on."""
    now = datetime.now(timezone.utc) - timedelta(days=1)   # same one-day grace as the site
    prof = supabase("profiles?select=id,email,plan,pro_until&email_alerts=eq.true&plan=in.(pro,team)")
    prof = [p for p in prof if p.get("email") and (not p.get("pro_until") or datetime.fromisoformat(p["pro_until"].replace("Z", "+00:00")) > now)]
    out = []
    for i in range(0, len(prof), 100):
        chunk = prof[i:i + 100]
        rows = supabase("watchlist?select=user_id,industry,name&user_id=in.(" + ",".join(p["id"] for p in chunk) + ")")
        for p in chunk:
            w = [(r["industry"], r["name"]) for r in rows if r["user_id"] == p["id"]]
            if w:
                out.append((p["email"], w))
    return out


def send(to, subject, body_html, body_text):
    return http("https://api.resend.com/emails", data={
        "from": FROM, "to": [to], "reply_to": REPLY_TO, "subject": subject, "html": body_html, "text": body_text,
        "headers": {"List-Unsubscribe": f"<mailto:{REPLY_TO}?subject=unsubscribe>"},
    }, headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}", "User-Agent": "SupplyMap alerts"}, method="POST")


def main(argv):
    dry = "--dry-run" in argv
    test_to = argv[argv.index("--test") + 1] if "--test" in argv else None
    state = load(STATE, {})
    since = iso(state.get("sent_at") or (datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
    found = changes(since, state.get("links", {}))
    print(f"changes since {since}Z: {sum(len(v) for v in found.values())} items for {len(found)} companies")
    if not os.environ.get("SUPABASE_SERVICE_KEY") or (not dry and not os.environ.get("RESEND_API_KEY")):
        print("::warning::Secrets SUPABASE_SERVICE_KEY and RESEND_API_KEY are needed to send alerts; nothing sent.")
        return 0
    people = members()
    print(f"members with alerts and a watchlist: {len(people)}")
    if test_to:
        # their own watchlist if they're a member with one, otherwise a sample (never someone else's)
        watch = next((w for e, w in people if e == test_to.lower()),
                     [("ai-chips", "NVIDIA"), ("ai-chips", "TSMC"), ("ai-chips", "Broadcom")])
        s, h, t = digest(watch, found, everything=True)
        print("test email to", test_to, ":", send(test_to, "[Test] " + s, h, t))
        return 0
    sent = 0
    for email, watch in people:
        d = digest(watch, found)
        if not d:
            continue
        if dry:
            (ROOT / "_alerts").mkdir(exist_ok=True)
            (ROOT / "_alerts" / f"{slug(email)}.html").write_text(d[1])
        else:
            try:
                send(email, *d)
            except Exception as e:
                print(f"::warning::could not email one member: {e}")
                continue
            time.sleep(0.6)    # Resend allows 2 emails a second
        sent += 1
    print(f"{'would send' if dry else 'sent'}: {sent}")
    if not dry:
        STATE.write_text(json.dumps({"sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "links": snapshot_links()}, indent=0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
