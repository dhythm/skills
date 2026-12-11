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

    def test_public_reference_is_the_current_output_for_the_fictional_ledger(self):
        reference = (ROOT / "references/example-estimate.html").read_text(encoding="utf-8")
        self.assertEqual(reference, render(self.data))

    def test_original_v1_ledger_with_no_decisions_still_renders(self):
        self.data.pop("decisions", None)
        self.assertIn("確認事項の記載はありません。", render(self.data))

    def test_work_row_links_back_to_its_workflow_step(self):
        report = render(self.data)
        task_row = report.split('<tr id="T3">', 1)[1].split("</tr>", 1)[0]
        self.assertIn('href="#B2"', task_row)

    def test_estimate_cell_identifies_base_and_range_in_hours(self):
        from render import hours_cell
        from html.parser import HTMLParser

        class CellReader(HTMLParser):
            def handle_data(self, data):
                text.append(data)

        text = []
        CellReader().feed(hours_cell((2, 5, 8)))
        self.assertEqual(" ".join(text), "基準 5時間 範囲 2〜8時間")
