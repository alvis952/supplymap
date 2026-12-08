#!/usr/bin/env python3
"""Quarterly revenue and profit for every company, from free sources.

  python financials.py              every industry
  python financials.py medicines    one industry

Sources, in order:
  1. SEC XBRL "company facts" (data.sec.gov), for every company with an SEC number.
     These are the numbers from the company's own 10-Q, 10-K and 20-F filings.
     Needs SEC_USER_AGENT, like pipeline.py.
  2. Yahoo Finance's public fundamentals feed, for companies the SEC doesn't cover
     (Samsung, Roche, Siemens Energy...) or when no SEC contact is set.

Output: data/<industry>/financials.json, one entry per company:
  {"currency": "USD", "source": "...", "url": "...",
   "quarters": [{"end": "2026-09-27", "revenue": 1.2e10, "net_income": 3.1e9}, ...]}
oldest quarter first, at most 8, each named by the day it ended (fiscal years differ). A missing number is null. Fourth quarters, which
companies only report inside their full-year 10-K, are worked out as the year minus
the first three quarters.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEEP = 8
REVENUE = [("us-gaap", "Revenues"), ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
           ("us-gaap", "SalesRevenueNet"), ("us-gaap", "RevenuesNetOfInterestExpense"),
           ("ifrs-full", "Revenue"), ("ifrs-full", "RevenueFromContractsWithCustomers")]
PROFIT = [("us-gaap", "NetIncomeLoss"), ("us-gaap", "ProfitLoss"),
          ("ifrs-full", "ProfitLossAttributableToOwnersOfParent"), ("ifrs-full", "ProfitLoss")]


def days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def periods(facts):
    """Quarters and years from one XBRL concept: {(start, end): fact}, latest filing wins."""
    q, y = {}, {}
    for f in facts:
        if "start" not in f or "end" not in f:
            continue
        n = days(f["start"], f["end"])
        box = q if 80 <= n <= 100 else y if 350 <= n <= 380 else None
        if box is None:
            continue
        k = (f["start"], f["end"])
        if k not in box or f.get("filed", "") > box[k].get("filed", ""):
            box[k] = f
    return q, y


def quarters_of(facts):
    """{end: value} for every quarter, with fourth quarters derived from the year."""
    q, y = periods(facts)
    out = {k[1]: f["val"] for k, f in q.items()}
    for (ys, ye), yf in y.items():
        inside = sorted((k for k in q if k[0] >= ys and k[1] <= ye), key=lambda k: k[1])
        if len(inside) == 3 and ye not in out and days(inside[-1][1], ye) > 60:
            out[ye] = yf["val"] - sum(q[k]["val"] for k in inside)
    return out


def pick(doc, concepts):
    """The concept and currency with the newest quarter; returns ({end: value}, currency)."""
    best, best_end, cur = {}, "", None
    for ns, name in concepts:
        units = doc.get("facts", {}).get(ns, {}).get(name, {}).get("units", {})
        for unit, facts in units.items():
            if len(unit) != 3:  # money only (USD, EUR, DKK...), not shares
                continue
            qs = quarters_of(facts)
            newest = max(qs, default="")
            if newest > best_end:
                best, best_end, cur = qs, newest, unit
    return best, cur


def from_sec(doc, cik):
    rev, cur = pick(doc, REVENUE)
    if not rev:
        return None
    inc, _ = pick(doc, PROFIT)
    ends = sorted(rev)[-KEEP:]
    return {"currency": cur, "source": "SEC filings",
            "url": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-",
            "quarters": [{"end": e, "revenue": rev[e], "net_income": inc.get(e)} for e in ends]}


def from_yahoo(doc, ticker):
    series = {}
    for r in (doc.get("timeseries") or {}).get("result") or []:
        kind = (r.get("meta", {}).get("type") or [""])[0]
        for p in r.get(kind) or []:
            if p and p.get("reportedValue"):
                series.setdefault(p["asOfDate"], {"currency": p.get("currencyCode")})[kind] = p["reportedValue"]["raw"]
    for v in series.values():
        if "quarterlyTotalRevenue" not in v and "quarterlyOperatingRevenue" in v:
            v["quarterlyTotalRevenue"] = v["quarterlyOperatingRevenue"]
    ends = sorted(e for e, v in series.items() if "quarterlyTotalRevenue" in v)[-KEEP:]
    if not ends:
        return None
    return {"currency": series[ends[-1]]["currency"], "source": "Yahoo Finance",
            "url": f"https://finance.yahoo.com/quote/{ticker}/financials",
            "quarters": [{"end": e, "revenue": series[e]["quarterlyTotalRevenue"],
                          "net_income": series[e].get("quarterlyNetIncome")} for e in ends]}


def get_json(url, ua):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def yahoo_url(ticker):
    now = int(time.time())
    return ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
            f"{ticker}?type=quarterlyTotalRevenue,quarterlyOperatingRevenue,quarterlyNetIncome&period1={now - 3 * 366 * 86400}&period2={now}")


def run(industry, get=get_json, log=print):
    companies = json.loads((ROOT / "industries" / industry / "companies.json").read_text())
    sec_ua = os.environ.get("SEC_USER_AGENT")
    out = {}
    for c in companies:
        got = None
        if c.get("cik") and sec_ua:
            try:
                got = from_sec(get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(c['cik']):010d}.json", sec_ua), c["cik"])
            except Exception as e:
                log(f"  {c['name']}: SEC {e}")
            time.sleep(0.15)
        if not got and c.get("ticker"):
            try:
                got = from_yahoo(get(yahoo_url(c["ticker"]), "Mozilla/5.0 (SupplyMap)"), c["ticker"])
            except Exception as e:
                log(f"  {c['name']}: Yahoo {e}")
            time.sleep(0.3)
        if got:
            out[c["name"]] = got
    path = ROOT / "data" / industry / "financials.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + "\n")
    log(f"{industry}: numbers for {len(out)} of {len(companies)} companies")
    return out


def main(argv):
    names = argv[1:] or sorted(p.name for p in (ROOT / "industries").iterdir() if p.is_dir())
    for n in names:
        run(n)


if __name__ == "__main__":
    main(sys.argv)
