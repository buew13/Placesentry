"""The source tree and wheel must bundle the same executable resources."""
import unittest
from importlib.resources import files
from placesentry_convert import _CONVERT
from placesentry_html import _CSS, _JS


class ResourceTests(unittest.TestCase):
    def test_runtime_resources_are_loaded_from_package(self):
        root = files("placesentry_assets")
        cases = (("convert.luau", _CONVERT, "roblox.deserializePlace"),
                 ("report.js", _JS, "addEventListener"),
                 ("report.css", _CSS, "@media"))
        for name, loaded, marker in cases:
            with self.subTest(name=name):
                self.assertEqual(root.joinpath(name).read_text(encoding="utf-8"), loaded)
                self.assertIn(marker, loaded)
