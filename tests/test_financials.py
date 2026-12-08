import unittest

import financials as F


def fact(start, end, val, filed="2026-01-01"):
    return {"start": start, "end": end, "val": val, "filed": filed}


class FinancialsTests(unittest.TestCase):
    def test_fourth_quarter_is_year_minus_three_quarters(self):
        facts = [fact("2025-01-01", "2025-03-31", 10), fact("2025-04-01", "2025-06-30", 20),
                 fact("2025-07-01", "2025-09-30", 30), fact("2025-01-01", "2025-12-31", 100),
                 fact("2025-01-01", "2025-06-30", 30)]  # half-year totals are ignored
        q = F.quarters_of(facts)
        self.assertEqual(q["2025-12-31"], 40)
        self.assertEqual(len(q), 4)

    def test_latest_filing_wins_for_restated_quarters(self):
        q = F.quarters_of([fact("2025-01-01", "2025-03-31", 10, "2025-05-01"),
                           fact("2025-01-01", "2025-03-31", 12, "2026-05-01")])
        self.assertEqual(q["2025-03-31"], 12)

    def test_from_sec_picks_newest_revenue_concept_and_matches_profit(self):
        doc = {"facts": {"us-gaap": {
            "SalesRevenueNet": {"units": {"USD": [fact("2019-01-01", "2019-03-31", 5)]}},
            "Revenues": {"units": {"USD": [fact("2026-04-01", "2026-06-30", 50)]}},
            "NetIncomeLoss": {"units": {"USD": [fact("2026-04-01", "2026-06-30", -7)]},
                              "USD/shares": [fact("2026-04-01", "2026-06-30", 1)]}}}}
        out = F.from_sec(doc, 1)
        self.assertEqual(out["currency"], "USD")
        self.assertEqual(out["quarters"], [{"end": "2026-06-30", "revenue": 50, "net_income": -7}])

    def test_from_yahoo_reads_revenue_and_net_income(self):
        doc = {"timeseries": {"result": [
            {"meta": {"type": ["quarterlyTotalRevenue"]}, "quarterlyTotalRevenue": [
                {"asOfDate": "2026-06-30", "currencyCode": "EUR", "reportedValue": {"raw": 9.0}}]},
            {"meta": {"type": ["quarterlyNetIncome"]}, "quarterlyNetIncome": [
                None, {"asOfDate": "2026-06-30", "currencyCode": "EUR", "reportedValue": {"raw": 1.5}}]}]}}
        out = F.from_yahoo(doc, "SU.PA")
        self.assertEqual(out["currency"], "EUR")
        self.assertEqual(out["quarters"][0]["net_income"], 1.5)


if __name__ == "__main__":
    unittest.main()
