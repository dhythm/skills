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
        self.assertEqual(total(self.data["work"], "フェーズ1"), (17, 28, 44))

    def test_second_phase_only_includes_added_work(self):
        self.assertEqual(total(self.data["work"], "フェーズ2"), (12, 19, 28))

    def test_dangling_flow_reference_rejected(self):
        self.data["flows"][0]["steps"][0]["work"] = ["T10"]
        with self.assertRaisesRegex(ValueError, "Unknown work"):
            render(self.data)

    def test_reversed_bounds_rejected(self):
        self.data["work"][0]["hours"]["フェーズ1"] = [9, 8, 16]
        with self.assertRaises(ValueError):
            render(self.data)

    def test_sources_stay_in_ledger_only(self):
        self.data["features"][0]["source"] = "<fixture>"
        self.assertNotIn("fixture", render(self.data))

    def test_visible_feature_name_is_escaped(self):
        self.data["features"][0]["name"] = "<fixture>"
        self.assertIn("&lt;fixture&gt;", render(self.data))

    def test_public_reference_is_the_current_output_for_the_fictional_ledger(self):
        reference = (ROOT / "references/example-estimate.html").read_text(encoding="utf-8")
        self.assertEqual(reference, render(self.data))

    def test_original_v1_ledger_with_no_decisions_still_renders(self):
        self.data["version"] = 1
        self.data.pop("architecture")
        self.data.pop("decisions", None)
        self.assertIn("確認事項の記載はありません。", render(self.data))

    def test_work_row_links_back_to_its_workflow_step(self):
        report = render(self.data)
        task_row = report.split('<tr id="T3">', 1)[1].split("</tr>", 1)[0]
        self.assertIn('href="#B2"', task_row)

    def test_estimate_cell_shows_numbers_with_hour_unit(self):
        from render import hours_cell
        from html.parser import HTMLParser

        class CellReader(HTMLParser):
            def handle_data(self, data):
                text.append(data)

        text = []
        CellReader().feed(hours_cell((2, 5, 8)))
        self.assertEqual(" ".join(text), "5 h 2〜8 h")

    def test_overview_chapters_precede_detail_in_body_and_contents(self):
        import re
        report = render(self.data)
        order = ["totals", "features", "cross", "architecture", "quality", "flows", "work", "review:decisions"]
        self.assertEqual(re.findall(r'<h2 id="([^"]+)">', report), order)
        nav = report.split("<nav", 1)[1].split("</nav>", 1)[0]
        self.assertEqual(re.findall(r'href="#([^"]+)"', nav), order)

    def test_feature_overview_links_to_its_flow_and_work(self):
        report = render(self.data)
        feature_row = report.split('<tr id="F1">', 1)[1].split("</tr>", 1)[0]
        for fragment in ["flow:B1", "T1", "T3"]:
            self.assertIn(f'href="#{fragment}"', feature_row)

    def test_phase_summary_reports_added_and_cumulative_hours(self):
        report = render(self.data)
        summary = report.split("</table>", 1)[0]
        self.assertIn(">19 h</strong>", summary)
        self.assertIn(">47 h</strong>", summary)
        self.assertIn(">累計</th>", summary)

    def test_legacy_alternative_scenarios_are_not_summed(self):
        self.data["scenarios"] = self.data.pop("phases")
        report = render(self.data)
        self.assertIn("先頭案との差", report)
        self.assertNotIn(">累計</th>", report)

    def test_phase_task_must_charge_one_scope(self):
        self.data["work"][0]["hours"]["フェーズ2"] = [1, 2, 3]
        with self.assertRaisesRegex(ValueError, "one phase"):
            render(self.data)

    def test_later_extension_of_the_same_feature_is_a_separate_increment(self):
        import re
        self.data["work"].append(dict(self.data["work"][0], id="T4", name="入力候補を追加",
                                      hours={"フェーズ2": [1, 3, 4]}))
        report = render(self.data)
        inventory = report.split("<caption>機能別小計</caption>", 1)[1].split("</table>", 1)[0]
        feature_rows = [r for r in re.findall(r'<tr\b.*?</tr>', inventory) if "F1 備品を貸し出す" in r]
        self.assertEqual(len(feature_rows), 2)
        self.assertIn("フェーズ1", feature_rows[0])
        self.assertIn(">11 h</strong>", feature_rows[0])
        self.assertIn("フェーズ2", feature_rows[1])
        self.assertIn(">3 h</strong>", feature_rows[1])

    def test_legacy_diagram_does_not_invent_servers(self):
        self.data["version"] = 1
        self.data.pop("architecture")
        report = render(self.data)
        self.assertIn("担当（暫定）", report)
        self.assertIn("通信経路は未確認", report)
        self.assertNotIn('id="arch-network"', report)

    def test_architecture_requires_system_and_network_or_reason(self):
        spec = self.data["architecture"]
        for field in ["architecture", "system", "networkNote"]:
            obj = self.data if field == "architecture" else spec
            old = obj.pop(field)
            with self.subTest(missing=field), self.assertRaisesRegex(ValueError, "architecture"):
                render(self.data)
            obj[field] = old
        spec["network"] = spec["system"]
        with self.assertRaisesRegex(ValueError, "networkNote"):
            render(self.data)

    def test_diagram_connections_and_work_references(self):
        spec = self.data["architecture"]
        spec["work"] = ["T404"]
        with self.assertRaisesRegex(ValueError, "Unknown work"):
            render(self.data)
        spec["work"] = ["T1"]
        edge = spec["system"]["edges"][0]
        edge[2][0] = [0, 0]
        with self.assertRaisesRegex(ValueError, "Endpoint"):
            render(self.data)
        edge[0] = "missing"
        with self.assertRaisesRegex(ValueError, "Invalid connection"):
            render(self.data)

    def test_inline_svg_preserves_labels_and_connections(self):
        import re
        from xml.etree import ElementTree as ET

        spec = self.data["architecture"]
        spec.pop("networkNote")
        spec["network"] = {
            "scope": "試験", "height": 380, "summary": "試験環境のみ",
            "nodes": {"pc": [[20, 40, 200, 100], "plain", "端末"],
                      "api": [[600, 200, 240, 110], "app", "API & <試験>"]},
            "edges": [["pc", "api", [[220, 90], [400, 90], [400, 250], [600, 250]],
                       "HTTPS", [310, 70], "alt"]]}
        self.data["features"][0]["source"] = "private-input"
        report = render(self.data)
        self.assertIn('href="#architecture"', report)
        self.assertIn('API &amp; &lt;試験&gt;', report)
        self.assertIn('points="220,90 400,90 400,250 600,250"', report)
        self.assertNotIn("private-input", report)
        self.assertNotIn("download=", report)
        figures = re.findall(r'<figure class="arch" id="arch-(\w+)">.*?(<svg .*?</svg>)', report, re.S)
        self.assertEqual([key for key, _ in figures], ["system", "network"])
        for key, svg in figures:
            doc = ET.fromstring(svg)
            texts = [node.text for node in doc.findall("{*}text")]
            boxes = {**spec[key].get("zones", {}), **spec[key]["nodes"]}
            expected = [line for box in boxes.values() for line in box[2:]]
            self.assertEqual(texts, expected + [e[3] for e in spec[key]["edges"]])
            lines = doc.findall("{*}polyline")
            self.assertEqual(len(lines), len(spec[key]["edges"]))
            for line, edge in zip(lines, spec[key]["edges"]):
                self.assertEqual(line.get("points"), " ".join(f"{x},{y}" for x, y in edge[2]))
                mode = "alt" if edge[-1] == "alt" else "main"
                self.assertEqual(line.get("marker-end"), f"url(#arrow-{key}-{mode})")

    def test_nodes_must_be_distinct_and_connected(self):
        nodes = self.data["architecture"]["system"]["nodes"]
        nodes["extra"] = [[20, 300, 100, 100], "plain", "追加"]
        with self.assertRaisesRegex(ValueError, "Unconnected nodes"):
            render(self.data)
        nodes["extra"] = nodes["api"]
        with self.assertRaisesRegex(ValueError, "Overlapping nodes"):
            render(self.data)
