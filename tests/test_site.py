import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build_site as B


class SiteTests(unittest.TestCase):
    def test_build_writes_every_industry_with_companies_and_logos(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(B, "OUT", Path(tmp) / "_site"):
                B.main()
                out = Path(tmp) / "_site"
                menu = json.loads((out / "data" / "industries.json").read_text())
                self.assertEqual([m["id"] for m in menu][:5], ["ai-chips", "energy", "medicines", "ev-batteries", "oil-gas-shipping"])
                for m in menu:
                    d = json.loads((out / "data" / f"{m['id']}.json").read_text())
                    names = {c["name"] for c in d["companies"]}
                    self.assertIn(len(d["columns"]), range(3, 8))
                    self.assertTrue(all(c["col"] < len(d["columns"]) for c in d["companies"]))
                    for e in d["edges"]:  # every link points at companies on the page
                        self.assertIn(e[0], names)
                        self.assertIn(e[1], names)
                    for c in d["companies"]:
                        if c["logo"]:
                            self.assertTrue((out / c["logo"]).exists(), c["logo"])
                self.assertTrue((out / "index.html").exists())
                self.assertTrue((out / "app.js").exists())

    def test_search_pages_are_not_thin(self):
        import re
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(B, "OUT", Path(tmp) / "_site"):
                B.main()
                for f in (Path(tmp) / "_site" / "company").glob("*/index.html"):
                    main = re.search(r"<main.*?</main>", f.read_text(), re.S)[0]
                    self.assertGreaterEqual(len(re.sub("<[^>]+>", " ", main).split()), 60, f.parent.name)


if __name__ == "__main__":
    unittest.main()
