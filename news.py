#!/usr/bin/env python3
"""Fresh news for every company in every industry, from free sources.

  python news.py            one pass over all industries
  python news.py --loop     repeat every 10 minutes (--every 5 to change)

Sources, per company:
  - Google News headline feed for the company (its `news_query` in companies.json,
    else its first alias in quotes). Only stories whose headline names the company are kept.
  - The company's own press-release feed, if companies.json gives a `press_feed` URL.
  - New SEC filings caught by `pipeline.py watch` (data/<industry>/new_filings.json).

Filters: news_filters.json drops low-value stock chatter by source or headline pattern.
A company with a common-word name can list `news_context` words in companies.json; its
headlines then need one of them (or its ticker) to count.

Output: data/<industry>/news.json, newest first, last 30 days, each story tagged with
every tracked company its headline names. We keep the headline, source, time and link,
never article text. With ANTHROPIC_API_KEY set, Claude adds a one-line plain summary and
suggests supplier, customer or stake links for review (pipeline.py review).
New companies get news automatically once they're in an industry's companies.json.
"""
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INDUSTRIES = ROOT / "industries"
UA = "SupplyMap news reader"   # never the SEC contact line: news sites don't need your email
KEEP_DAYS, PER_COMPANY, PAUSE = 30, 40, 1.5
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")


def load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def google_news_url(query, days=3):
    q = urllib.parse.quote(f"{query} when:{days}d")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def parse_feed(xml):
    """Items from an RSS or Atom feed: title, link, source, ISO time."""
    out = []
    for block in re.findall(r"<item>(.*?)</item>|<entry>(.*?)</entry>", xml, re.S):
        b = block[0] or block[1]
        tag = lambda t: (re.search(rf"<{t}[^>]*>(.*?)</{t}>", b, re.S) or [None, ""])[1]
        title = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", tag("title"))).strip()
        link = tag("link").strip() or (re.search(r'<link[^>]*href="([^"]+)"', b) or [None, ""])[1]
        src = html.unescape(tag("source")).strip()
        when = tag("pubDate") or tag("updated") or tag("published")
        try:
            dt = email.utils.parsedate_to_datetime(when) if "," in when else datetime.fromisoformat(when.strip().replace("Z", "+00:00"))
            iso = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        except Exception:
            iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        if src and title.endswith(" - " + src):          # Google appends " - Source" to titles
            title = title[: -len(src) - 3].strip()
        if title:
            out.append({"title": title, "url": html.unescape(link), "source": src, "time": iso})
    return out


def load_filters():
    f = load(ROOT / "news_filters.json", {})
    return ({x.lower() for x in f.get("skip_sources", [])},
            [re.compile(p, re.I) for p in f.get("skip_title_patterns", [])])


def is_noise(item, filters):
    sources, patterns = filters
    return item.get("source", "").lower() in sources or any(p.search(item["title"]) for p in patterns)


def matchers(companies):
    pats = []
    for c in companies:
        for a in c.get("aliases", [c["name"]]):
            rx = re.compile(r"(?<![\w-])" + re.escape(a) + r"(?![\w-])")   # case matters: "Frontline", not "frontline"
            ctx = None
            if c.get("news_context"):
                alts = [re.escape(w) for w in c["news_context"]]                 # word starts: "refin" fits "refinery"
                if c.get("ticker"):
                    alts.append(re.escape(c["ticker"]) + r"(?![\w-])")              # the ticker as a whole word
                ctx = re.compile(r"(?<![\w-])(" + "|".join(alts) + r")", re.I)
            pats.append((c["name"], rx, ctx))
    return pats


def named_in(title, pats):
    seen = []
    for name, rx, ctx in pats:
        if name not in seen and rx.search(title) and (ctx is None or ctx.search(title)):
            seen.append(name)
    return seen


STOP = set("a an and the of to in on for with as at by from its it is are was be after amid over says say new".split())


def story_id(title):
    """Same id for the same story worded slightly differently by different outlets."""
    words = {w for w in re.sub(r"[^a-z0-9 ]", " ", title.lower()).split() if w not in STOP}
    return hashlib.sha1(" ".join(sorted(words)).encode()).hexdigest()[:12]


def merge(existing, fresh, pats, now=None, filters=(set(), [])):
    """Add fresh items to the store: tag companies, merge duplicates, drop old and low-value stories."""
    now = now or datetime.now(timezone.utc)
    by_id = {s["id"]: s for s in existing if not is_noise(s, filters)}
    added = 0
    for it in fresh:
        if is_noise(it, filters):
            continue
        tags = named_in(it["title"], pats)
        if not tags:
            continue
        sid = story_id(it["title"])
        if sid in by_id:
            s = by_id[sid]
            s["companies"] = sorted(set(s["companies"]) | set(tags))
            continue
        by_id[sid] = {"id": sid, **it, "companies": tags}
        added += 1
    cutoff = (now - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%dT%H:%MZ")
    stories = sorted((s for s in by_id.values() if s["time"] >= cutoff), key=lambda s: s["time"], reverse=True)
    count, kept = {}, []
    for s in stories:                                   # at most PER_COMPANY stories per company
        if any(count.get(c, 0) < PER_COMPANY for c in s["companies"]):
            kept.append(s)
            for c in s["companies"]:
                count[c] = count.get(c, 0) + 1
    return kept, added


def filings_as_news(industry):
    out = []
    for f in load(ROOT / "data" / industry / "new_filings.json", []):
        out.append({"title": f"{f['company']} filed a {f['form']} with the SEC", "url": f["url"], "source": "SEC EDGAR",
                    "time": f["seen_at"].replace(" ", "T") + "Z"})
    return out


def summarize(stories, api_key, opener=urllib.request.urlopen):
    """One plain line per new story, plus link suggestions. Only for stories without one yet."""
    todo = [s for s in stories if "summary" not in s][:40]
    if not todo:
        return []
    lines = "\n".join(f"{i}. {s['title']} (companies: {', '.join(s['companies'])})" for i, s in enumerate(todo))
    prompt = ("For each headline, write one plain-English sentence under 18 words saying what happened, "
              "and if it states that one listed company supplies, buys from, competes with or holds a stake "
              "in another, give it. Reply with JSON only: a list of {\"i\": n, \"summary\": \"...\", "
              "\"link\": null or {\"from\": \"A\", \"to\": \"B\", \"kind\": \"supply|rival|stake\"}}.\n\n" + lines)
    body = json.dumps({"model": MODEL, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with opener(req, timeout=120) as r:
        text = "".join(b.get("text", "") for b in json.loads(r.read()).get("content", []))
    m = re.search(r"\[.*\]", text, re.S)
    links = []
    for row in json.loads(m.group(0)) if m else []:
        if not isinstance(row, dict) or not (0 <= row.get("i", -1) < len(todo)):
            continue
        s = todo[row["i"]]
        s["summary"] = (row.get("summary") or "")[:200]
        l = row.get("link")
        if l and l.get("from") in s["companies"] and l.get("to") in s["companies"] and l.get("kind") in ("supply", "rival", "stake"):
            links.append((s, l))
    return links


def queue_links(industry, links):
    """News-based link suggestions go to the same review queue as filing-based ones."""
    if not links:
        return
    p = ROOT / "data" / industry / "suggestions.json"
    q = load(p, [])
    have = {x["id"] for x in q}
    for s, l in links:
        sid = "news-" + s["id"]
        if sid not in have:
            q.append({"id": sid, "type": "edge", "from": l["from"], "to": l["to"], "kind": l["kind"],
                      "detail": s.get("summary", ""), "evidence": s["title"], "source": f"{s['source']}, {s['time'][:10]}",
                      "url": s["url"], "status": "pending", "confidence": "from a news headline, classified by Claude"})
    save(p, q)


def run_once(log=print):
    key = os.environ.get("ANTHROPIC_API_KEY")
    for d in sorted(p for p in INDUSTRIES.iterdir() if p.is_dir()):
        companies = load(d / "companies.json", [])
        pats, fresh, failed = matchers(companies), [], 0
        for c in companies:
            urls = [google_news_url(c.get("news_query") or f'"{c.get("aliases", [c["name"]])[0]}"')]
            if c.get("press_feed"):
                urls.append(c["press_feed"])
            for u in urls:
                try:
                    fresh += parse_feed(get(u))
                except Exception:
                    failed += 1
                time.sleep(PAUSE)
        fresh += filings_as_news(d.name)
        store = ROOT / "data" / d.name / "news.json"
        stories, added = merge(load(store, []), fresh, pats, filters=load_filters())
        if key:
            try:
                queue_links(d.name, summarize(stories, key))
            except Exception as e:
                log(f"  summaries skipped: {e}")
        save(store, stories)
        log(f"{d.name}: {added} new stories, {len(stories)} kept, {failed} feeds failed")


def main(argv):
    every = int(argv[argv.index("--every") + 1]) if "--every" in argv else 10
    while True:
        run_once()
        if "--loop" not in argv:
            return
        time.sleep(every * 60)


if __name__ == "__main__":
    main(sys.argv)
