import unittest

from scripts.build_preview import ROOT, render_examples


class PreviewTests(unittest.TestCase):
    def test_published_examples_match_the_offline_simulator(self):
        published = (ROOT / "docs" / "examples.js").read_text(encoding="utf-8")
        self.assertEqual(
            published,
            render_examples(ROOT / "config.yaml"),
            "Regenerate the preview with python scripts/build_preview.py",
        )
