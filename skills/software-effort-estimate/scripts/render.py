"""Validate a v1 effort ledger and render an offline HTML report (Python 3.9+)."""
import argparse
from html import escape
import json
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strings(values, field, allow_empty=False):
    require(isinstance(values, list) and (allow_empty or values), field)
    require(all(isinstance(v, str) and v.strip() for v in values), field)


def validate(data):
    require(data["version"] == 1, "Unsupported ledger version")
    require(isinstance(data["title"], str) and data["title"].strip(), "title")
    names = data["scenarios"]
    strings(names, "scenarios")
    strings(data["assumptions"], "assumptions")
    require(len(names) == len(set(names)), "Duplicate scenario")
    used = {"totals", "features", "work", "cross", "flows", "quality"}

    def index(records, fields):
        result = set()
        for item in records:
            key = item["id"]
            require(isinstance(key, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", key),
                    f"Invalid ID {key}")
            require(key not in used, f"Duplicate ID {key}")
            used.add(key)
            result.add(key)
            strings([item[f] for f in fields], key)
        return result

    features = index(data["features"], ["name", "priority", "source"])
    work = index(data["work"], ["name", "actor", "trigger", "scope", "done", "basis"])
    require(features and work, "Missing features or work")
    for row in data["work"]:
        require(row["feature"] is None or row["feature"] in features, row["id"])
        require(isinstance(row["hours"], dict) and row["hours"], row["id"] + " hours")
        for scenario, hours in row["hours"].items():
            require(scenario in names, "Unknown scenario " + scenario)
            require(isinstance(hours, list) and len(hours) == 3 and
                    all(type(n) is int and n >= 0 for n in hours) and hours == sorted(hours),
                    row["id"] + " expected low <= base <= high")
    require(features <= {row["feature"] for row in data["work"]}, "Feature has no work")

    def links(row):
        strings(row["work"], "work references")
        require(set(row["work"]) <= work, "Unknown work reference")

    for flow in data["flows"]:
        strings([flow["name"]], "flow name")
        ids = index(flow["steps"], ["actor", "action"])
        require(ids, "Empty flow")
        for step in flow["steps"]:
            links(step)
            for edge in step["next"]:
                require(edge["to"] in ids, "Unknown destination " + edge["to"])
                strings([edge["when"]], "transition condition")
    for item in data["quality"]:
        strings([item[k] for k in ["name", "target", "test"]], "quality")
        links(item)


def total(rows, scenario):
    return tuple(sum(row["hours"].get(scenario, (0, 0, 0))[i] for row in rows)
                 for i in range(3))


def hours_cell(hours):
    if hours is None:
        return "対象外"
    low, base, high = hours
    return f"<strong>{base:,}</strong><small>{low:,}〜{high:,}</small>"


def link(key, label=None):
    return f'<a href="#{key}">{escape(label or key)}</a>'


def table(caption, headings, rows):
    headers = "".join(f'<th scope="col">{escape(k)}</th>' for k in headings)
    lines = []
    for key, cells in rows:
        ident = f' id="{key}"' if key else ""
        rest = "".join("<td>" + cell + "</td>" for cell in cells[1:])
        lines.append(f'<tr{ident}><th scope="row">{cells[0]}</th>{rest}</tr>')
    return (f'<div class="scroll" tabindex="0"><table><caption>{escape(caption)}</caption>'
            f'<thead><tr>{headers}</tr></thead><tbody>{"".join(lines)}</tbody></table></div>')


STYLE = """
*{box-sizing:border-box}body{color:#1a1a1a;background:#fff;font:1rem/1.65 "Noto Sans JP",sans-serif;margin:0}
main{max-width:86rem;margin:auto;padding:clamp(1rem,4vw,3rem)}h1,h2{line-height:1.4}
h2{border-left:.4rem solid #0017c1;padding-left:.8rem;margin-top:2.5rem}
a{color:#00118f;text-underline-offset:.2em}a:focus-visible,summary:focus-visible,.scroll:focus-visible{outline:3px solid #111;background:#ffd43d}
nav{display:flex;flex-wrap:wrap;gap:1rem}caption{text-align:left;font-weight:bold;padding:.5rem 0}
.scroll{overflow-x:auto;margin:1rem 0}table{width:100%;border-collapse:collapse}
th,td{padding:.65rem;text-align:left;vertical-align:top;border:1px solid #c6ced9;min-width:6.5rem}
thead th{background:#e8f1fe}tbody th{background:#f5f7fa}small{display:block;color:#414b58}
:target{outline:2px solid #3460fb}pre{overflow:auto;background:#f5f7fa;padding:1rem}
@media print{@page{size:A4 landscape;margin:12mm}body{font-size:9pt}main{max-width:none;padding:0}
nav,details{display:none}.scroll{overflow:visible}thead{display:table-header-group}tr{break-inside:avoid}
td,th{min-width:0;padding:.3rem}h2,h3,caption{break-after:avoid}}
"""


def render(data):
    validate(data)
    names = data["scenarios"]
    work = data["work"]
    features = [row for row in work if row["feature"] is not None]
    cross = [row for row in work if row["feature"] is None]
    sections = [("totals", "概算作業時間"), ("features", "機能一覧"), ("flows", "業務フロー"),
                ("work", "機能別作業"), ("cross", "全体横断タスク"), ("quality", "非機能要件")]
    title = escape(data["title"])
    out = [f'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" '
           f'content="width=device-width, initial-scale=1"><title>{title}</title><style>{STYLE}</style>'
           f'<main><h1>{title}</h1><nav aria-label="目次">',
           " ".join(link(key, label) for key, label in sections), "</nav>"]

    def heading(key):
        out.append(f'<h2 id="{key}">{dict(sections)[key]}</h2>')

    heading("totals")
    out.append("<p>単位は担当者の合計作業時間。太字は基準、下段は下限〜上限。</p><ul>" +
               "".join(f"<li>{escape(x)}</li>" for x in data["assumptions"]) + "</ul>")
    rows = []
    for scenario in names:
        diff = total(work, scenario)[1] - total(work, names[0])[1]
        rows.append((None, [escape(scenario)] + [hours_cell(total(group, scenario))
                     for group in [features, cross, work]] + [f"{diff:+,}"]))
    out.append(table("構成別の総時間", ["構成", "個別機能", "横断作業", "合計", "先頭案との差（基準）"], rows))
    heading("features")
    rows = []
    for feature in data["features"]:
        key = feature["id"]
        group = [row for row in features if row["feature"] == key]
        task_links = "、".join(link(row["id"]) for row in group)
        cells = [escape(key + " " + feature["name"]), escape(feature["priority"]),
                 escape(feature["source"]), task_links]
        for scenario in names:
            cells.append(hours_cell(total(group, scenario))
                         if any(scenario in row["hours"] for row in group) else "対象外")
        rows.append((key, cells))
    out.append(table("機能別小計", ["機能", "優先度", "根拠", "作業"] + names, rows))
    heading("flows")
    for flow in data["flows"]:
        lanes = list(dict.fromkeys(step["actor"] for step in flow["steps"]))
        rows = []
        diagram = ["flowchart TD"]

        def mermaid_label(text):
            # Numeric entities keep user text inside a quoted Mermaid label.
            return "".join(ch if ch.isalnum() or ch == " " else f"#{ord(ch)};" for ch in text)

        for number, lane in enumerate(lanes):
            diagram.append(f'  subgraph lane_{number}["{mermaid_label(lane)}"]')
            for step in flow["steps"]:
                if lane == step["actor"]:
                    diagram.append(f'    node_{step["id"]}["{mermaid_label(step["action"])}"]')
            diagram.append("  end")
        for step in flow["steps"]:
            cells = [escape(step["id"])] + [escape(step["action"]) if lane == step["actor"]
                                          else "—" for lane in lanes]
            edges = []
            for edge in step["next"]:
                edges.append(escape(edge["when"]) + " → " + link(edge["to"]))
                diagram.append(f'  node_{step["id"]} -->|"{mermaid_label(edge["when"])}"| node_{edge["to"]}')
            rows.append((step["id"], cells + ["<br>".join(edges) or "完了",
                                              "、".join(link(x) for x in step["work"])]))
        out.append(table(flow["name"], ["工程"] + lanes + ["次の工程", "作業"], rows))
        out.append("<details><summary>Mermaid原稿</summary><pre>" +
                   escape("\n".join(diagram)) + "</pre></details>")
    for key, group in [("work", features), ("cross", cross)]:
        heading(key)
        rows = []
        for row in group:
            cells = [escape(row["id"] + " " + row["name"]),
                     escape(row["actor"]) + "<br>" + escape(row["trigger"]),
                     escape(row["scope"]), escape(row["done"]), escape(row["basis"])]
            cells.extend(hours_cell(row["hours"].get(n)) for n in names)
            rows.append((row["id"], cells))
        out.append(table(dict(sections)[key], ["作業", "担当・契機", "範囲", "完了条件", "時間の根拠"] + names, rows))
    heading("quality")
    rows = [(None, [escape(row["name"]), escape(row["target"]), escape(row["test"]),
                    "、".join(link(x) for x in row["work"])]) for row in data["quality"]]
    out.append(table("品質目標と時間の計上先", ["項目", "目標・前提", "確認方法", "計上先"], rows))
    return "\n".join(out) + "</main></html>\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        require(args.output.resolve() != args.ledger.resolve(), "Choose a separate output file")
        report = render(json.loads(args.ledger.read_text(encoding="utf-8")))
        args.output.write_text(report, encoding="utf-8")
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Ledger error: {error}\n")
