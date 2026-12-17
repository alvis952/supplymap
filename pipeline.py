#!/usr/bin/env python3
"""Supply-chain link finder for SEC filings.

Reads each company's latest 10-K / 10-Q / 20-F from SEC EDGAR, finds sentences
that name another company on the map, classifies each mention, and queues it
for human review. Approved links are exported for the map page.

Commands:
  python pipeline.py fetch      download the latest filings (cached in data/filings)
  python pipeline.py extract    find candidate links -> data/suggestions.json
  python pipeline.py run        fetch + extract (use this nightly)
  python pipeline.py review     approve or reject pending suggestions in the terminal
  python pipeline.py export     write approved links to data/<industry>/map_data.json
  python pipeline.py watch      check the SEC live feed every 5 min, all industries (--once: one check)

Add an industry name to any command, e.g. `python pipeline.py run oil-gas-shipping`.
Without one, ai-chips is used. Each industry lives in industries/<name>/companies.json.

Only the Python standard library is needed. Set SEC_USER_AGENT to
"Your Name your@email.com" (the SEC requires it). Set ANTHROPIC_API_KEY to have
Claude classify each mention; without it, keyword rules are used.
"""
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INDUSTRIES = ROOT / "industries"
INDUSTRY = "ai-chips"
DATA = ROOT / "data" / INDUSTRY
FILINGS = DATA / "filings"
SUGGESTIONS = DATA / "suggestions.json"
APPROVED = DATA / "approved.json"


def set_industry(name):
    """Point every path at one industry: industries/<name>/ for its lists, data/<name>/ for its results."""
    global INDUSTRY, DATA, FILINGS, SUGGESTIONS, APPROVED
    if not (INDUSTRIES / name / "companies.json").exists():
        known = sorted(p.name for p in INDUSTRIES.iterdir() if p.is_dir())
        sys.exit(f"Unknown industry '{name}'. Known: {', '.join(known)}")
    INDUSTRY, DATA = name, ROOT / "data" / name
    FILINGS, SUGGESTIONS, APPROVED = DATA / "filings", DATA / "suggestions.json", DATA / "approved.json"
FORMS = ("10-K", "10-Q", "20-F", "8-K", "6-K")
FEED = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=&company=&dateb="
        "&owner=exclude&start=0&count=100&output=atom")
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")


# ---------- storage ----------

def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_companies(path=None):
    return load_json(path or INDUSTRIES / INDUSTRY / "companies.json", [])


# ---------- SEC EDGAR ----------

class Edgar:
    """Polite EDGAR client: identifies itself and stays under 10 requests a second."""

    def __init__(self, user_agent=None, opener=None, pause=0.15):
        self.ua = user_agent or os.environ.get("SEC_USER_AGENT")
        if not self.ua:
            sys.exit('Set SEC_USER_AGENT, e.g. export SEC_USER_AGENT="Jane Doe jane@example.com"')
        self.opener = opener or urllib.request.urlopen
        self.pause = pause
        self._last = 0.0

    def get(self, url):
        wait = self.pause - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "identity"})
        for attempt in range(3):
            try:
                with self.opener(req, timeout=30) as r:
                    self._last = time.time()
                    return r.read().decode("utf-8", "replace")
            except Exception as e:  # network blips and 429s: back off and retry
                if attempt == 2:
                    raise
                print(f"  retry {url}: {e}")
                time.sleep(2 * (attempt + 1))

    def latest_filings(self, cik, forms=FORMS, per_form=1):
        sub = json.loads(self.get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"))
        recent = sub["filings"]["recent"]
        out, seen = [], {}
        for i, form in enumerate(recent["form"]):
            if form not in forms or seen.get(form, 0) >= per_form:
                continue
            seen[form] = seen.get(form, 0) + 1
            acc = recent["accessionNumber"][i]
            doc = recent["primaryDocument"][i]
            out.append({
                "form": form,
                "date": recent["filingDate"][i],
                "accession": acc,
                "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}",
            })
        return sub.get("name", ""), out


def fetch(companies, edgar):
    FILINGS.mkdir(parents=True, exist_ok=True)
    index = load_json(DATA / "filings.json", {})
    for c in companies:
        if not c.get("cik"):
            continue
        try:
            sec_name, filings = edgar.latest_filings(c["cik"])
        except Exception as e:
            print(f"! {c['name']}: could not list filings ({e})")
            continue
        if c.get("check") and c["check"].upper() not in sec_name.upper():
            print(f"! {c['name']}: CIK {c['cik']} belongs to '{sec_name}', skipping. Fix companies.json.")
            continue
        for f in filings:
            dest = FILINGS / f"{c['name'].replace(' ', '_')}_{f['accession']}.txt"
            if not dest.exists():
                print(f"  {c['name']} {f['form']} {f['date']}")
                dest.write_text(html_to_text(edgar.get(f["url"])), encoding="utf-8")
            index[str(dest.name)] = {**f, "company": c["name"]}
    save_json(DATA / "filings.json", index)
    return index


# ---------- text ----------

class _Text(HTMLParser):
    SKIP = {"script", "style", "head", "ix:header"}
    BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "td"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(raw):
    p = _Text()
    p.feed(raw)
    text = html.unescape("".join(p.parts)).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def sentences(text):
    text = re.sub(r"\s+", " ", text)
    # split on sentence ends, but not on "Inc." / "Ltd." / "Co." / "No."
    parts = re.split(r"(?<!\bInc\.)(?<!\bLtd\.)(?<!\bCo\.)(?<!\bNo\.)(?<=[.])\s+(?=[A-Z(])", text)
    return [s.strip() for s in parts if 40 <= len(s.strip()) <= 1200]


# ---------- extraction ----------

PCT = re.compile(r"(\d{1,2}(?:\.\d+)?)\s?%")
ANON = re.compile(r"\b(?:direct\s+)?(Customer [A-H])\b[^.;]{0,120}?(\d{1,2}(?:\.\d+)?)\s?%", re.I)

RULES = [  # checked in order; first match wins
    ("rival", r"\bcompet(?:e|es|ed|ing|itor|itors|ition)\b"),
    ("stake", r"\b(?:warrant|equity investment|investment in|invested|stake|ownership interest)\b"),
    ("buys_from", r"\b(?:supplier|suppliers|foundr(?:y|ies)|manufactured by|we rely on|we depend on|sole source|purchase[sd]? (?:from|wafers|memory)|subcontract)\w*"),
    ("sells_to", r"\b(?:customer|customers|sales to|revenue from|revenues from|accounted for|ships? to)\b"),
]


def alias_patterns(companies):
    pats = []
    for c in companies:
        for a in sorted(c["aliases"], key=len, reverse=True):
            pats.append((c["name"], re.compile(r"(?<![\w-])" + re.escape(a) + r"(?![\w-])")))
    return pats


def mentions(sentence, pats, exclude):
    found = []
    for name, rx in pats:
        if name != exclude and name not in found and rx.search(sentence):
            found.append(name)
    return found


def classify_rules(sentence):
    low = sentence.lower()
    for kind, rx in RULES:
        if re.search(rx, low):
            return kind
    return None


def classify_claude(filer, other, sentence, api_key, opener=urllib.request.urlopen):
    prompt = (
        f"From an SEC filing by {filer}:\n\n\"{sentence}\"\n\n"
        f"What does this sentence say about the relationship between {filer} and {other}? "
        "Reply with JSON only: {\"relation\": one of \"sells_to\" (filer sells to other), "
        "\"buys_from\" (filer buys from other), \"rival\", \"stake\" (filer holds a stake in other), "
        "\"stake_held_by\" (other holds a stake in filer), \"none\"; "
        "\"detail\": under 15 words in plain English, or \"\"}. "
        "Answer \"none\" if the sentence only lists names without stating a relationship."
    )
    body = json.dumps({"model": MODEL, "max_tokens": 150,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with opener(req, timeout=60) as r:
        reply = json.loads(r.read())
    text = "".join(b.get("text", "") for b in reply.get("content", []))
    m = re.search(r"\{.*\}", text, re.S)
    out = json.loads(m.group(0)) if m else {}
    rel = out.get("relation")
    return (rel if rel in ("sells_to", "buys_from", "rival", "stake", "stake_held_by") else None,
            (out.get("detail") or "")[:120])


def to_edge(filer, other, kind):
    """Turn a relation seen from the filer's side into a map edge [from, to, kind]."""
    return {"sells_to": (filer, other, "supply"),
            "buys_from": (other, filer, "supply"),
            "rival": tuple(sorted((filer, other))) + ("rival",),
            "stake": (filer, other, "stake"),
            "stake_held_by": (other, filer, "stake")}[kind]


def extract_from_text(filer, text, meta, companies, classifier=None):
    pats = alias_patterns(companies)
    found = []
    for s in sentences(text):
        for m in ANON.finditer(s):  # e.g. NVIDIA's anonymised "Customer A ... 22%"
            found.append({"type": "fact", "company": filer,
                          "detail": f"{m.group(1)}: {m.group(2)}% of revenue", "evidence": s})
        for other in mentions(s, pats, filer):
            detail = ""
            kind = classifier(filer, other, s) if classifier else None
            if isinstance(kind, tuple):
                kind, detail = kind
            if classifier is None:
                kind = classify_rules(s)
            if not kind:
                continue
            a, b, k = to_edge(filer, other, kind)
            pct = PCT.findall(s)
            found.append({"type": "edge", "from": a, "to": b, "kind": k,
                          "detail": detail or (f"{pct[0]}% mentioned" if pct else ""),
                          "evidence": s})
    for f in found:
        src = f"{filer} {meta['form']} filed {meta['date']}" if meta.get("form") else filer
        f.update({"source": src,
                  "url": meta.get("url", ""), "status": "pending",
                  "confidence": "classified by Claude" if classifier else "keyword rule"})
        key = f"{f.get('from', f.get('company'))}|{f.get('to', '')}|{f.get('kind', 'fact')}|{f['evidence'][:200]}"
        f["id"] = hashlib.sha1(key.encode()).hexdigest()[:12]
    return found


def extract(companies, index):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    classifier = (lambda f, o, s: classify_claude(f, o, s, api_key)) if api_key else None
    queue = load_json(SUGGESTIONS, [])
    approved = load_approved()
    known = {q["id"] for q in queue} | {a["id"] for a in approved}
    known_links = {link_key(a) for a in approved if a["type"] == "edge"}
    added = 0
    for fname, meta in index.items():
        path = FILINGS / fname
        if not path.exists():
            continue
        for item in extract_from_text(meta["company"], path.read_text(encoding="utf-8"), meta, companies, classifier):
            if item["id"] not in known:
                if item["type"] == "edge" and link_key(item) in known_links:
                    item["already_on_map"] = True  # a second source for a link we already show
                queue.append(item)
                known.add(item["id"])
                added += 1
    save_json(SUGGESTIONS, queue)
    print(f"{added} new suggestions, {sum(q['status'] == 'pending' for q in queue)} waiting for review")
    return queue


# ---------- review and export ----------

def review(read=input):
    queue = load_json(SUGGESTIONS, [])
    approved = load_approved()
    pending = [q for q in queue if q["status"] == "pending"]
    print(f"{len(pending)} to review. y = approve, n = reject, e = approve with new detail, s = skip, q = quit\n")
    for q in pending:
        head = (f"{q['from']} -> {q['to']} [{q['kind']}]" if q["type"] == "edge" else f"{q['company']} fact")
        if q.get("already_on_map"):
            head += "  (already on the map: this would add another source)"
        print(f"{head}  {q['detail']}\n  \"{q['evidence'][:400]}\"\n  {q['source']}  {q['url']}")
        a = read("  ? ").strip().lower()
        if a == "q":
            break
        if a == "e":
            q["detail"] = read("  detail: ").strip() or q["detail"]
            a = "y"
        if a in ("y", "n"):
            q["status"] = "approved" if a == "y" else "rejected"
            if a == "y":
                approved.append(q)
        print()
    save_json(SUGGESTIONS, queue)
    save_json(APPROVED, approved)


def link_key(a):
    """Same link whichever way round it was written: competitors have no direction."""
    ends = tuple(sorted((a["from"], a["to"]))) if a["kind"] == "rival" else (a["from"], a["to"])
    return ends + (a["kind"],)


def load_approved():
    """Approved links. The first time, start from the hand-researched seed set."""
    approved = load_json(APPROVED, None)
    if approved is None:
        approved = load_json(INDUSTRIES / INDUSTRY / "seed_approved.json", [])
        save_json(APPROVED, approved)
    return approved


def export(out=None, companies=None):
    """Write everything the map page needs: companies, links and facts, each with its source."""
    out = out or DATA / "map_data.json"
    companies = companies if companies is not None else load_companies()
    approved = load_approved()
    edges, seen = [], set()
    for a in approved:
        if a["type"] != "edge":
            continue
        ends = link_key(a)[:2]
        key = ends + (a["kind"], a["detail"])
        if key not in seen:
            seen.add(key)
            edges.append([ends[0], ends[1], a["kind"], a["detail"], a["source"], a["url"],
                          1 if a.get("estimate") else 0])
    linked = {n for e in edges for n in e[:2]}
    nodes = [[c["name"], c.get("col", 0), c.get("role", ""), c.get("domain", "")]
             for c in companies if c["name"] in linked]
    facts = [[a["company"], a["detail"], a["source"], a["url"]] for a in approved if a["type"] == "fact"]
    news = [[n["time"], n["title"], n["companies"], n["source"], n["url"], n.get("summary", "")]
            for n in load_json(DATA / "news.json", [])]  # news.py keeps the last 30 days
    fin = load_json(DATA / "financials.json", {})
    financials = {n[0]: fin[n[0]] for n in nodes if n[0] in fin}
    meta = load_json(INDUSTRIES / INDUSTRY / "industry.json", {})
    save_json(out, {"updated": time.strftime("%Y-%m-%d"), "industry": INDUSTRY,
                    "title": meta.get("title", INDUSTRY), "columns": meta.get("columns", []), "nodes": nodes, "edges": edges, "facts": facts, "news": news,
                    "financials": financials})
    print(f"wrote {len(nodes)} companies, {len(edges)} links, {len(facts)} facts and {len(news)} news stories to {out}")


# ---------- watch: new filings within minutes ----------

def feed_entries(xml):
    """(form, cik) pairs from the SEC's latest-filings Atom feed."""
    return [(f.strip(), c) for f, c in re.findall(r"<title>([^<]+?) - [^<]*?\((\d{10})\) \((?:Filer|Subject)", xml)]


def tracked_ciks():
    """Every company with an SEC number, across all industries: cik -> [(industry, name), ...].
    One company can sit in several industries (Microsoft is in ai-chips and energy)."""
    out = {}
    for d in sorted(p for p in INDUSTRIES.iterdir() if p.is_dir()):
        for c in load_json(d / "companies.json", []):
            if c.get("cik"):
                out.setdefault(str(int(c["cik"])).zfill(10), []).append((d.name, c["name"]))
    return out


def watch(edgar, interval=300, once=False, log=print):
    """Check the SEC's live feed; when a tracked company files, fetch it and find links at once."""
    tracked = tracked_ciks()
    log(f"Watching {len(tracked)} companies; checking every {interval // 60} min")
    while True:
        try:
            hits = {c for f, c in feed_entries(edgar.get(FEED)) if f in FORMS and c in tracked}
        except Exception as e:
            log(f"! feed check failed: {e}")
            hits = set()
        for industry, name in sorted(e for cik in hits for e in tracked[cik]):
            set_industry(industry)
            companies = load_companies()
            before = set(load_json(DATA / "filings.json", {}))
            index = fetch([c for c in companies if c["name"] == name], edgar)
            new = [k for k in index if k not in before]
            if not new:
                continue
            full = {**load_json(DATA / "filings.json", {}), **index}
            queue = extract(companies, full)
            fresh = load_json(DATA / "new_filings.json", [])
            for k in new:
                m = index[k]
                found = [q for q in queue if q["url"] == m["url"]]
                fresh.insert(0, {"company": name, "form": m["form"], "date": m["date"], "url": m["url"],
                                 "suggestions": len(found), "seen_at": time.strftime("%Y-%m-%d %H:%M")})
                log(f"NEW {industry}: {name} {m['form']} {m['date']} -> {len(found)} suggestions")
            save_json(DATA / "new_filings.json", fresh[:200])
        if once:
            return
        time.sleep(interval)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "help"
    set_industry(argv[2] if len(argv) > 2 and not argv[2].startswith("--") else "ai-chips")
    companies = load_companies()
    if cmd in ("fetch", "run"):
        index = fetch(companies, Edgar())
        if cmd == "run":
            extract(companies, index)
    elif cmd == "extract":
        extract(companies, load_json(DATA / "filings.json", {}))
    elif cmd == "review":
        review()
    elif cmd == "export":
        export()
    elif cmd == "watch":
        watch(Edgar(), once="--once" in argv)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
