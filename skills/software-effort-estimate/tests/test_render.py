"""Regression cases use only the synthetic equipment ledger."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from render import render, total


class EstimateTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "examples/equipment.json").read_text(encoding="utf-8"))

    def test_initial_total_excludes_optional_delivery(self):
        self.assertEqual(total(self.data["work"], "貸出記録"), (17, 28, 44))

    def test_extension_total_includes_changed_shared_work_once(self):
        self.assertEqual(total(self.data["work"], "通知を追加"), (29, 47, 72))

    def test_dangling_flow_reference_rejected(self):
        self.data["flows"][0]["steps"][0]["work"] = ["T10"]
        with self.assertRaisesRegex(ValueError, "Unknown work"):
            render(self.data)

    def test_reversed_bounds_rejected(self):
        self.data["work"][0]["hours"]["貸出記録"] = [9, 8, 16]
        with self.assertRaises(ValueError):
            render(self.data)

    def test_source_text_is_escaped_in_output(self):
        self.data["features"][0]["source"] = "<fixture>"
        self.assertIn("&lt;fixture&gt;", render(self.data))
