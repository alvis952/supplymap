import json
import tempfile
import unittest
from pathlib import Path

import prices as P


def spark(symbol, price, chg, cur):
    return {"symbol": symbol, "response": [{"meta": {"symbol": symbol, "regularMarketPrice": price,
                                                     "regularMarketChangePercent": chg, "currency": cur,
                                                     "regularMarketTime": 1}}]}


class PricesTests(unittest.TestCase):
    def test_parse_spark_reads_price_move_and_currency(self):
        out = P.parse_spark({"spark": {"result": [spark("ASML.AS", 1200.5, -1.734, "EUR"),
                                                  {"symbol": "X", "response": [{"meta": {}}]}]}})
        self.assertEqual(out, {"ASML.AS": {"price": 1200.5, "change_pct": -1.73, "currency": "EUR", "time": 1}})

    def test_move_falls_back_to_previous_close(self):
        doc = {"spark": {"result": [{"symbol": "A", "response": [{"meta": {
            "regularMarketPrice": 110, "chartPreviousClose": 100, "currency": "USD"}}]}]}}
        self.assertEqual(P.parse_spark(doc)["A"]["change_pct"], 10.0)

    def test_fx_is_dollars_per_unit_and_pence_are_hundredths(self):
        fx = P.fx_rates({"USD", "EUR", "GBp"}, lambda syms: {"USDEUR=X": {"price": 0.5}, "USDGBP=X": {"price": 0.8}})
        self.assertEqual(fx["EUR"], 2.0)
        self.assertAlmostEqual(fx["GBp"], 0.0125)
        self.assertEqual(fx["USD"], 1.0)

    def test_run_writes_quotes_and_skips_when_fresh(self):
        with tempfile.TemporaryDirectory() as d:
            P.OUT = Path(d) / "prices.json"
            calls = []

            def fake(url):
                calls.append(url)
                syms = url.split("symbols=")[1].split(",")
                return {"spark": {"result": [spark(s, 2.0, 1.0, "USD") for s in syms]}}
            out = P.run(get=fake, force=True, log=lambda *_: None)
            self.assertIn("NVDA", out["quotes"])
            n = len(calls)
            P.run(get=fake, log=lambda *_: None)          # fresh: no new calls
            self.assertEqual(len(calls), n)
            self.assertEqual(json.loads(P.OUT.read_text())["quotes"]["NVDA"]["price"], 2.0)


    def test_parse_history_skips_gaps(self):
        doc = {"chart": {"result": [{"timestamp": [1, 2, 3, 4, 5], "meta": {"currency": "KRW"},
                                     "indicators": {"quote": [{"close": [10.123456, None, 11, 12, 13]}]}}]}}
        h = P.parse_history(doc)
        self.assertEqual(h["c"], [10.123, 11.0, 12.0, 13.0])
        self.assertEqual((h["t0"], h["t1"], h["currency"]), (1, 5, "KRW"))


if __name__ == "__main__":
    unittest.main()
