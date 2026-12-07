"""Offline tests for news.py."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import news as N  # noqa: E402

RSS = """<rss><channel>
<item><title>Nvidia and TSMC expand chip deal - Reuters</title><link>https://news.google.com/a</link>
<pubDate>Sun, 06 Dec 2026 14:00:00 GMT</pubDate><source url="https://reuters.com">Reuters</source></item>
<item><title>Nvidia, TSMC expand chip deal - Yahoo Finance</title><link>https://news.google.com/b</link>
<pubDate>Sun, 06 Dec 2026 15:00:00 GMT</pubDate><source url="https://yahoo.com">Yahoo Finance</source></item>
<item><title>Ten stocks to watch this week - Motley Fool</title><link>https://news.google.com/c</link>
<pubDate>Sun, 06 Dec 2026 16:00:00 GMT</pubDate><source url="https://fool.com">Motley Fool</source></item>
<item><title>Arm wrestling champion wins again - Local News</title><link>https://news.google.com/d</link>
<pubDate>Sun, 06 Dec 2026 16:00:00 GMT</pubDate><source url="https://x.com">Local News</source></item>
</channel></rss>"""
COS = [{"name": "NVIDIA", "aliases": ["NVIDIA", "Nvidia"]}, {"name": "TSMC", "aliases": ["TSMC"]},
       {"name": "Arm", "aliases": ["ARM"]}]


class Tests(unittest.TestCase):
    def test_parse_strips_source_and_reads_time(self):
        items = N.parse_feed(RSS)
        self.assertEqual(items[0]["title"], "Nvidia and TSMC expand chip deal")
        self.assertEqual(items[0]["source"], "Reuters")
        self.assertEqual(items[0]["time"], "2026-12-06T14:00Z")

    def test_merge_tags_filters_and_drops_old(self):
        now = datetime(2026, 12, 7, tzinfo=timezone.utc)
        old = [{"id": "x", "title": "old", "url": "", "source": "", "time": "2026-10-01T00:00Z", "companies": ["NVIDIA"]}]
        stories, added = N.merge(old, N.parse_feed(RSS), N.matchers(COS), now=now)
        titles = [s["title"] for s in stories]
        self.assertEqual(added, 1)                                  # two outlets, one story; others dropped
        self.assertNotIn("Ten stocks to watch this week", titles)   # names no tracked company
        self.assertNotIn("Arm wrestling champion wins again", titles)  # "Arm" is not "ARM"
        self.assertNotIn("old", titles)                             # older than 30 days
        self.assertEqual(stories[0]["companies"], ["NVIDIA", "TSMC"])

    def test_noise_and_context_words(self):
        filters = ({"kalkine.com"}, [__import__("re").compile(r"\bP/E\b", 2)])
        items = [{"title": "Frontline books record VLCC rates", "source": "TradeWinds", "url": "", "time": "2026-12-06T10:00Z"},
                 {"title": "Air force frontline units train", "source": "News", "url": "", "time": "2026-12-06T10:00Z"},
                 {"title": "Frontline at a 6 P/E: still cheap?", "source": "Blog", "url": "", "time": "2026-12-06T10:00Z"},
                 {"title": "Frontline tanker stock slides", "source": "kalkine.com", "url": "", "time": "2026-12-06T10:00Z"}]
        cos = [{"name": "Frontline", "aliases": ["Frontline"], "ticker": "FRO", "news_context": ["tanker", "VLCC"]}]
        stories, added = N.merge([], items, N.matchers(cos), now=datetime(2026, 12, 7, tzinfo=timezone.utc), filters=filters)
        self.assertEqual([s["title"] for s in stories], ["Frontline books record VLCC rates"])

    def test_google_url_has_query_and_window(self):
        self.assertIn("%22Shell%22%20oil%20when%3A3d", N.google_news_url('"Shell" oil'))


if __name__ == "__main__":
    unittest.main()
