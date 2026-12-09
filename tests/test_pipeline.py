"""Offline tests: real filing excerpts plus mocked SEC and Claude responses.

Run: python -m unittest discover tests
"""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pipeline as P  # noqa: E402

COMPANIES = P.load_companies()

# Excerpt from Lam Research's FY2025 10-K (Item 1, Customers).
LAM_2025 = """<html><body><h2>Customers</h2><p>Our customers include many of the world&#8217;s leading
semiconductor manufacturers. Customers continue to establish joint ventures, alliances, and licensing
arrangements which have the potential to positively or negatively impact our competitive position and
market opportunities. Our most significant customers during the fiscal years ending June&#160;29, 2025,
June&#160;30, 2024, and June&#160;25, 2023 included Samsung Electronics Company, Ltd. and Taiwan
Semiconductor Manufacturing Company.</p><script>var x = "Intel supplier";</script></body></html>"""

# Excerpt from Lam Research's FY2016 10-K.
LAM_2016 = ("Customers accounting for greater than 10% of total revenues in fiscal year 2016 included "
            "Micron Technology, Inc.; Samsung Electronics Company, Ltd.; SK Hynix Inc.; and Taiwan "
            "Semiconductor Manufacturing Company, Ltd.")

# Written in the style of NVIDIA's FY2026 10-K disclosure; figures as reported by Daloopa from that filing.
NVDA = ("Direct Customers - For fiscal year 2026, sales to one direct customer, Customer A, represented 22% "
        "of total revenue. We depend on Taiwan Semiconductor Manufacturing Company Limited to produce our GPUs. "
        "We compete with Advanced Micro Devices and with custom chips designed by our customers.")


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_sec(req, timeout=30):
    url = req.full_url
    assert "User-Agent" in req.headers or "User-agent" in req.headers
    if "submissions" in url:
        return FakeResp(json.dumps({"name": "LAM RESEARCH CORP", "filings": {"recent": {
            "form": ["8-K", "10-Q", "10-K", "10-K"],
            "filingDate": ["2026-10-20", "2026-10-22", "2026-08-15", "2025-08-15"],
            "accessionNumber": ["0000707549-26-000090", "0000707549-26-000091",
                                "0000707549-26-000075", "0000707549-25-000075"],
            "primaryDocument": ["a.htm", "lrcx-q1.htm", "lrcx-20260628.htm", "old.htm"]}}}).encode())
    return FakeResp(LAM_2025.encode())


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        P.set_industry("ai-chips")
        P.DATA, P.FILINGS = d, d / "filings"
        P.SUGGESTIONS, P.APPROVED = d / "suggestions.json", d / "approved.json"

    def tearDown(self):
        self.tmp.cleanup()

    def edges(self, items):
        return {(i["from"], i["to"], i["kind"]) for i in items if i["type"] == "edge"}

    def test_html_to_text_drops_scripts_and_entities(self):
        t = P.html_to_text(LAM_2025)
        self.assertIn("June 29, 2025", t)
        self.assertNotIn("var x", t)

    def test_sentences_keep_company_suffixes_together(self):
        s = P.sentences(P.html_to_text(LAM_2025))
        self.assertTrue(any("Samsung Electronics Company, Ltd. and Taiwan" in x for x in s))

    def test_lam_customers_become_supply_links(self):
        got = self.edges(P.extract_from_text("Lam Research", P.html_to_text(LAM_2025), {}, COMPANIES))
        self.assertEqual(got, {("Lam Research", "Samsung", "supply"), ("Lam Research", "TSMC", "supply")})

    def test_lam_2016_list_finds_four_customers(self):
        got = self.edges(P.extract_from_text("Lam Research", LAM_2016, {}, COMPANIES))
        self.assertEqual({b for _, b, _ in got}, {"Micron", "Samsung", "SK hynix", "TSMC"})

    def test_nvidia_supplier_rival_and_anonymous_customer(self):
        items = P.extract_from_text("NVIDIA", NVDA, {"form": "10-K", "date": "2026-02-25"}, COMPANIES)
        self.assertIn(("TSMC", "NVIDIA", "supply"), self.edges(items))
        self.assertIn(("AMD", "NVIDIA", "rival"), self.edges(items))
        facts = [i["detail"] for i in items if i["type"] == "fact"]
        self.assertIn("Customer A: 22% of revenue", facts)
        self.assertTrue(all(i["source"] == "NVIDIA 10-K filed 2026-02-25" for i in items))

    def test_fetch_picks_latest_10k_and_10q_and_checks_name(self):
        idx = P.fetch(COMPANIES[1:2], P.Edgar("Test test@example.com", opener=fake_sec, pause=0))
        forms = sorted(v["form"] for v in idx.values())
        self.assertEqual(forms, ["10-K", "10-Q", "8-K"])
        self.assertTrue(any("000070754926000075/lrcx-20260628.htm" in v["url"] for v in idx.values()))
        wrong = [dict(COMPANIES[1], check="NVIDIA")]
        self.assertEqual(P.fetch(wrong, P.Edgar("T t@e.com", opener=fake_sec, pause=0)), idx)

    def test_extract_dedupes_across_runs(self):
        idx = P.fetch(COMPANIES[1:2], P.Edgar("T t@e.com", opener=fake_sec, pause=0))
        first = len(P.extract(COMPANIES, idx))
        self.assertEqual(len(P.extract(COMPANIES, idx)), first)

    def test_claude_classifier_parses_reply(self):
        def fake_api(req, timeout=60):
            self.assertEqual(req.headers["X-api-key"], "k")
            return FakeResp(json.dumps({"content": [{"type": "text", "text":
                '{"relation": "buys_from", "detail": "Makes NVIDIA GPUs"}'}]}).encode())
        kind, detail = P.classify_claude("NVIDIA", "TSMC", "x", "k", opener=fake_api)
        self.assertEqual((kind, detail), ("buys_from", "Makes NVIDIA GPUs"))
        self.assertEqual(P.to_edge("NVIDIA", "TSMC", kind), ("TSMC", "NVIDIA", "supply"))

    def test_review_and_export(self):
        P.save_json(P.SUGGESTIONS, P.extract_from_text("Lam Research", P.html_to_text(LAM_2025), {"form": "10-K", "date": "2025-08-15", "url": "https://www.sec.gov/x.htm"}, COMPANIES))
        answers = iter(["y", "n"])
        P.review(read=lambda _: next(answers))
        P.export(P.DATA / "map_data.json", COMPANIES)
        out = json.loads((P.DATA / "map_data.json").read_text())
        seed = json.loads((P.INDUSTRIES / "ai-chips" / "seed_approved.json").read_text())
        seed_edges = [s for s in seed if s["type"] == "edge"]
        self.assertEqual(len(out["edges"]), len(seed_edges) + 1)  # seed set plus the one approved
        self.assertEqual(len(out["facts"]), len(seed) - len(seed_edges))
        names = {n[0] for n in out["nodes"]}
        self.assertIn("NVIDIA", names)
        self.assertNotIn("Applied Materials", names)  # no links yet, so not drawn
        self.assertTrue(all(len(e) == 7 and e[5].startswith("http") for e in out["edges"]))
        statuses = sorted(q["status"] for q in json.loads(P.SUGGESTIONS.read_text()))
        self.assertEqual(statuses, ["approved", "rejected"])

    def test_known_link_is_flagged_as_extra_source(self):
        idx = P.fetch(COMPANIES[1:2], P.Edgar("T t@e.com", opener=fake_sec, pause=0))
        queue = P.extract(COMPANIES, idx)
        self.assertTrue(queue and all(q.get("already_on_map") for q in queue if q["type"] == "edge"))


class FeedTests(unittest.TestCase):
    def test_feed_entries_reads_form_and_cik(self):
        xml = ('<entry><title>8-K - NVIDIA CORP (0001045810) (Filer)</title></entry>'
               '<entry><title>4 - Smith John (0009999999) (Reporting)</title></entry>'
               '<entry><title>10-Q - CHEVRON CORP (0000093410) (Filer)</title></entry>')
        self.assertEqual(P.feed_entries(xml), [("8-K", "0001045810"), ("10-Q", "0000093410")])

    def test_tracked_ciks_cover_every_industry(self):
        t = P.tracked_ciks()
        self.assertEqual(t["0001045810"], [("ai-chips", "NVIDIA")])
        self.assertEqual(t["0000093410"], [("oil-gas-shipping", "Chevron")])
        self.assertIn(("ai-power", "GE Vernova"), t["0001996810"])

    def test_company_in_two_industries_is_tracked_in_both(self):
        self.assertEqual(sorted(i for i, _ in P.tracked_ciks()["0000789019"]), ["ai-chips", "ai-power"])

    def test_every_industry_list_is_well_formed(self):
        for d in sorted(p for p in P.INDUSTRIES.iterdir() if p.is_dir()):
            companies = P.load_json(d / "companies.json", [])
            names = [c["name"] for c in companies]
            self.assertEqual(len(names), len(set(names)), d.name)
            meta = P.load_json(d / "industry.json", {})
            n = len(meta.get("columns", []))
            self.assertIn(n, range(3, 8), d.name + ": an industry has 3 to 7 stages")
            for c in companies:
                self.assertIn(c["col"], range(n), c["name"])
                self.assertTrue(c.get("role") and c.get("aliases") and c.get("domain"), c["name"])
                self.assertNotIn("/", c["domain"], c["name"])
            for a in P.load_json(d / "seed_approved.json", []):
                for end in ([a["from"], a["to"]] if a["type"] == "edge" else [a["company"]]):
                    self.assertIn(end, names, f"{d.name}: {end}")


if __name__ == "__main__":
    unittest.main()
