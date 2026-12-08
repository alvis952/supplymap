import unittest

import logos as L

PNG = L.PNG + b"\x00\x00\x00\rIHDR" + (64).to_bytes(4, "big") + (64).to_bytes(4, "big") + b"\x00" * 500


class LogoTests(unittest.TestCase):
    def test_png_size_reads_width_and_rejects_junk(self):
        self.assertEqual(L.png_size(PNG), 64)
        self.assertEqual(L.png_size(b"<html>blocked</html>"), 0)
        self.assertEqual(L.png_size(PNG[:300]), 0)  # tiny placeholder globe

    def test_fetch_keeps_the_biggest_icon(self):
        big = L.PNG + b"\x00\x00\x00\rIHDR" + (128).to_bytes(4, "big") + (128).to_bytes(4, "big") + b"\x00" * 900
        answers = iter([PNG, big])
        self.assertEqual(L.fetch("example.com", get=lambda url: next(answers)), big)

    def test_fetch_survives_errors_and_returns_none(self):
        def boom(url):
            raise OSError("blocked")
        self.assertIsNone(L.fetch("example.com", get=boom))

    def test_every_company_has_a_domain(self):
        self.assertGreater(len(L.domains()), 100)


if __name__ == "__main__":
    unittest.main()
