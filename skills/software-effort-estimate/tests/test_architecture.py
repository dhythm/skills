"""Check the independently installable skill bundles when testing the repository."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from architecture import architecture


class BundleTests(unittest.TestCase):
    def test_reference_diagrams_are_current(self):
        if not (ROOT.parent / "development-document").is_dir():
            self.skipTest("Only the estimate bundle is installed")
        for name in ["service-specification", "development-document"]:
            with self.subTest(skill=name):
                skill = ROOT.parent / name
                script = "scripts/architecture.py"
                self.assertEqual((ROOT / script).read_bytes(), (skill / script).read_bytes())
                refs = skill / "references"
                layout = json.loads((refs / "architecture.json").read_text(encoding="utf-8"))
                html = (refs / "example.html").read_text(encoding="utf-8")
                self.assertEqual(html.count('href="#architecture"'), 1)
                self.assertIn(architecture(layout), html)
