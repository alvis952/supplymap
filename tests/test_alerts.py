import unittest
import alerts


class AlertsTest(unittest.TestCase):
    def test_nothing_new_sends_nothing(self):
        self.assertIsNone(alerts.digest([("ai-chips", "NVIDIA")], {}))

    def test_digest_lists_only_watched_companies(self):
        found = {("ai-chips", "NVIDIA"): [("news", "NVIDIA headline (Reuters)", "https://example.com/a")],
                 ("ai-chips", "AMD"): [("filing", "Filed a 10-Q with the SEC", "https://www.sec.gov/x")]}
        subject, body, text = alerts.digest([("ai-chips", "NVIDIA")], found)
        self.assertIn("1 update on 1 watched company", subject)
        self.assertIn("NVIDIA headline", text)
        self.assertNotIn("AMD", text)
        self.assertIn("not investment advice", text)

    def test_timestamps_compare(self):
        self.assertGreater(alerts.iso("2026-12-17 13:33"), alerts.iso("2026-12-17T12:00Z"))


if __name__ == "__main__":
    unittest.main()
