#!/usr/bin/env python3
"""Latest share price and today's move for every listed company, plus exchange rates to US dollars.

  python prices.py            refresh data/prices.json if it is more than 20 minutes old
  python prices.py --force    refresh now

Free source: Yahoo Finance's public chart data, asked for 20 symbols at a time. Output:
  {"updated": "...", "fx": {"EUR": 1.09, ...},          # US dollars for one unit of each currency
   "quotes": {"ASML": {"price": 1200.5, "change_pct": -1.7, "currency": "EUR", "time": 1796...}}}
London prices come in pence (GBp); fx has GBp as one hundredth of GBP.
It also keeps data/price_history.json, a year of weekly closes per ticker refreshed once a day, so the
site can draw its own chart for exchanges that TradingView's free widget does not show (Korea, Taiwan...).
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "prices.json"
HIST = ROOT / "data" / "price_history.json"   # a year of weekly closes, refreshed once a day
UA = "Mozilla/5.0 (SupplyMap; public price snapshot)"
BATCH = 20
MAX_AGE = 20 * 60


def tickers():
    seen = []
    for f in sorted((ROOT / "industries").glob("*/companies.json")):
        for c in json.loads(f.read_text()):
            t = c.get("ticker")
            if t and t not in seen:
                seen.append(t)
    return seen


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def spark_url(symbols):
    return ("https://query1.finance.yahoo.com/v7/finance/spark?range=1d&interval=1d&symbols="
            + urllib.parse.quote(",".join(symbols), safe=",=^"))


def parse_spark(doc):
    """Symbol -> {price, change_pct, currency, time} from one spark answer."""
    out = {}
    for r in (doc.get("spark") or {}).get("result") or []:
        for resp in r.get("response") or []:
            m = resp.get("meta") or {}
            price = m.get("regularMarketPrice")
            if price is None:
                continue
            chg = m.get("regularMarketChangePercent")
            if chg is None and m.get("chartPreviousClose"):
                chg = (price / m["chartPreviousClose"] - 1) * 100
            out[r.get("symbol") or m.get("symbol")] = {
                "price": round(price, 4), "change_pct": round(chg, 2) if chg is not None else None,
                "currency": m.get("currency") or "USD", "time": m.get("regularMarketTime")}
    return out


def fx_rates(currencies, quotes_of):
    """US dollars per unit, from Yahoo's USD<cur>=X pairs (more precise than <cur>USD=X)."""
    fx = {"USD": 1.0}
    base = sorted({"GBP" if c == "GBp" else c for c in currencies} - {"USD"})
    pairs = quotes_of([f"USD{c}=X" for c in base])
    for c in base:
        q = pairs.get(f"USD{c}=X")
        if q and q["price"]:
            fx[c] = round(1 / q["price"], 8)
    if "GBP" in fx:
        fx["GBp"] = fx["GBP"] / 100
    return fx


def parse_history(doc):
    r = ((doc.get("chart") or {}).get("result") or [None])[0]
    if not r or not r.get("timestamp"):
        return None
    closes = (r.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
    pts = [(t, c) for t, c in zip(r["timestamp"], closes) if c is not None]
    if len(pts) < 4:
        return None
    return {"t0": pts[0][0], "t1": pts[-1][0], "currency": (r.get("meta") or {}).get("currency", "USD"),
            "c": [float(f"{c:.5g}") for _, c in pts]}


def history(get=get_json, force=False, log=print):
    old = json.loads(HIST.read_text()) if HIST.exists() else {}
    if not force and old.get("checked", 0) > time.time() - 20 * 3600:
        return old
    out = {"checked": int(time.time()), "series": dict(old.get("series", {}))}
    got = 0
    for t in tickers():
        try:
            h = parse_history(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(t)}?range=1y&interval=1wk"))
        except Exception as e:
            log(f"  history {t}: {e}")
            h = None
        if h:
            out["series"][t] = h
            got += 1
        time.sleep(0.25)
    if got:
        HIST.write_text(json.dumps(out, separators=(",", ":"), sort_keys=True))
    log(f"price history: {got} tickers")
    return out


def run(get=get_json, force=False, log=print):
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if not force and old.get("checked", 0) > time.time() - MAX_AGE:
        log("prices are fresh, skipping")
        return old

    def quotes_of(symbols):
        got = {}
        for i in range(0, len(symbols), BATCH):
            try:
                got.update(parse_spark(get(spark_url(symbols[i:i + BATCH]))))
            except Exception as e:  # one bad batch should not lose the rest
                log(f"  batch {i // BATCH + 1}: {e}")
            time.sleep(0.4)
        return got

    quotes = quotes_of(tickers())
    if not quotes:
        log("no prices came back; keeping the old file")
        return old
    out = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "checked": int(time.time()),
           "fx": fx_rates({q["currency"] for q in quotes.values()}, quotes_of),
           "quotes": {**old.get("quotes", {}), **quotes}}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, indent=0, sort_keys=True))
    log(f"prices: {len(quotes)} quotes, {len(out['fx'])} currencies")
    return out


if __name__ == "__main__":
    run(force="--force" in sys.argv)
    history(force="--force" in sys.argv)
