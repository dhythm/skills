"""Validate an effort ledger and render an offline HTML report (Python 3.9+)."""
import argparse
from html import escape
import json
from pathlib import Path
import re

from architecture import architecture


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strings(values, field, allow_empty=False):
    require(isinstance(values, list) and (allow_empty or values), field)
    require(all(isinstance(v, str) and v.strip() for v in values), field)


def validate(data):
    require(data["version"] in (1, 2), "Unsupported ledger version")
    require(isinstance(data["title"], str) and data["title"].strip(), "title")
    phased = "phases" in data
    require(phased != ("scenarios" in data), "Choose phases or scenarios")
    names = data["phases"] if phased else data["scenarios"]
    strings(names, "phases" if phased else "scenarios")
    strings(data["assumptions"], "assumptions")
    require(len(names) == len(set(names)), "Duplicate scenario")
    used = {"totals", "features", "work", "cross", "flows", "quality", "architecture", "arch-system", "arch-network",
            "arrow-system-main", "arrow-network-main", "arrow-system-alt", "arrow-network-alt"}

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
        if phased:
            require(len(row["hours"]) == 1, row["id"] + " must charge one phase")
        for scenario, hours in row["hours"].items():
            require(scenario in names, "Unknown scenario " + scenario)
            require(isinstance(hours, list) and len(hours) == 3 and
                    all(type(n) is int and n >= 0 for n in hours) and hours == sorted(hours),
                    row["id"] + " expected low <= base <= high")
    require(features <= {row["feature"] for row in data["work"]}, "Feature has no work")

    def links(row):
        strings(row["work"], "work references")
        require(set(row["work"]) <= work, "Unknown work reference")

    if data["version"] == 2 or "architecture" in data:
        require(isinstance(data.get("architecture"), dict), "Missing architecture")
        links(data["architecture"])

    for flow in data["flows"]:
        strings([flow["name"]], "flow name")
        ids = index(flow["steps"], ["actor", "action"])
        require(ids, "Empty flow")
        for step in flow["steps"]:
            links(step)
            for edge in step["next"]:
                require(edge["to"] in ids, "Unknown destination " + edge["to"])
                strings([edge["when"]], "transition condition")
    for item in data.get("decisions", []):
        strings([item[k] for k in ["question", "assumption", "impact"]], "decision")
        links(item)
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
    return f'<strong class="hours">{base:,} h</strong><small class="hours">{low:,}〜{high:,} h</small>'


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
main{max-width:86rem;margin:auto;padding:clamp(1rem,4vw,3rem)}h1,h2{line-height:1.4}body{border-top:5px solid #0017c1}
h1{margin:.25rem 0 1rem;font-size:clamp(1.6rem,3vw,2.4rem)}
nav{border-block:1px solid #becbdc;padding:.75rem 0}figure{background:#f8fbff;padding:1rem;border:1px solid #bccde4}
th strong,td strong{font-variant-numeric:tabular-nums;color:#142e50;font-size:1.15em}
tbody tr:nth-child(even) td{background:#f7f9fc}
h2{border-left:.4rem solid #0017c1;padding-left:.8rem;margin-top:2.5rem}
a{color:#00118f;text-underline-offset:.2em}a:focus-visible,summary:focus-visible,.scroll:focus-visible{outline:3px solid #111;background:#ffd43d}
nav{display:flex;flex-wrap:wrap;gap:1rem}caption{text-align:left;font-weight:bold;padding:.5rem 0}
.scroll{overflow-x:auto;margin:1rem 0}table{width:100%;border-collapse:collapse}
th,td{padding:.65rem;text-align:left;vertical-align:top;border:1px solid #c6ced9;min-width:6.5rem}
thead th{background:#e8f1fe}tbody th{background:#f5f7fa}small{display:block;color:#414b58}
.hours{white-space:nowrap}
:target{outline:2px solid #3460fb}pre{overflow:auto;background:#f5f7fa;padding:1rem}
figure{margin:1rem 0}figcaption{font-weight:bold}figure svg{display:block}figure .scroll{border:1px solid #c6ced9;width:fit-content;max-width:100%}
@media print{figure svg{max-width:100%;height:auto;max-height:160mm}figure{break-inside:avoid}@page{size:A4 landscape;margin:12mm}body{font-size:9pt}main{max-width:none;padding:0}
nav,details{display:none}.scroll{overflow:visible}thead{display:table-header-group}tr{break-inside:avoid}
td,th{min-width:0;padding:.3rem}h2,h3,caption{break-after:avoid}}
"""


def swimlane(flow, lanes):
    """Draw the same steps and edges as the accessible table, without a CDN."""
    import textwrap

    cell_width = 196
    width = cell_width * len(lanes)
    nodes = {}
    y = 48
    for step in flow["steps"]:
        lines = textwrap.wrap(step["action"], width=11) or [""]
        height = 32 + 20 * len(lines)
        x = lanes.index(step["actor"]) * cell_width + 14
        nodes[step["id"]] = (x, y, height, lines)
        y += height + 48
    height = y - 20
    marker = "arrow_" + flow["steps"][0]["id"]
    svg = [f'<svg role="img" aria-label="{escape(flow["name"])}の担当別工程図" '
           f'viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
           f'<defs><marker id="{marker}" viewBox="0 0 10 10" refX="9" refY="5" '
           'markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10Z" fill="#46596e"/></marker></defs>']
    for n, lane in enumerate(lanes):
        x = n * cell_width
        svg.append(f'<rect x="{x}" y="0" width="{cell_width}" height="{height}" fill="{["#f4f7fb","#fff"][n % 2]}" stroke="#c6ced9"/>'
                   f'<text x="{x + cell_width/2}" y="25" text-anchor="middle" font-size="15"><title>{escape(lane)}</title>{escape(lane[:10])}{"…" if len(lane)>10 else ""}</text>')
    for step in flow["steps"]:
        x, top, h, _ = nodes[step["id"]]
        middle = x + (cell_width - 28)/2
        start = top + h
        for edge in step["next"]:
            ex, ey, _, _ = nodes[edge["to"]]
            end = ex + (cell_width - 28)/2
            if ey > top and ey <= start + 48:
                path = f"M{middle} {start}v20H{end}V{ey}"
            else:
                # Route returns and jumps along a lane boundary, outside the task cards.
                side = x - 7
                path = f"M{middle} {start}v13H{side}V{ey-10}H{end}V{ey}"
            svg.append(f'<path d="{path}" stroke="#46596e" stroke-width="1.6" fill="none" marker-end="url(#{marker})"><title>{escape(edge["when"])}</title></path>')
    for key, (x, y, h, lines) in nodes.items():
        svg.append(f'<a href="#{key}"><rect x="{x}" y="{y}" width="{cell_width-28}" height="{h}" rx="4" fill="#fff" stroke="#657a98"/>'
                   f'<text x="{x+8}" y="{y+17}" fill="#00118f" font-size="12">{escape(key)}</text>')
        for i, line in enumerate(lines):
            svg.append(f'<text x="{x+8}" y="{y+38+i*20}" font-size="14">{escape(line)}</text>')
        svg.append("</a>")
    return f'<figure id="flow:{flow["steps"][0]["id"]}"><figcaption>' + escape(flow["name"]) + '</figcaption><div class="scroll" tabindex="0">' + "".join(svg) + '</svg></div></figure>'


def legacy_architecture(data):
    """Show only the roles and functions known to pre-diagram ledgers."""
    features = {item["id"]: item["name"] for item in data["features"]}
    pairs = dict.fromkeys((r["actor"], r["feature"]) for r in data["work"] if r["feature"])
    nodes, edges = {}, []

    def short(text):
        text = " ".join(text.split())
        return text if len(text) <= 18 else text[:17] + "…"

    for i, (actor, feature) in enumerate(pairs):
        y = 20 + 104 * i
        nodes[f"a{i}"] = [[40, y, 460, 84], "gray", short(actor), "作業の主体"]
        nodes[f"f{i}"] = [[700, y, 460, 84], "blue", short(features[feature]), short(feature)]
        edges.append([f"a{i}", f"f{i}", [[500, y + 42], [700, y + 42]], "担当", [600, y + 20]])
    return {
        "system": {"scope": "旧台帳の機能と担当（暫定）", "height": 20 + 104 * len(pairs),
                   "nodes": nodes, "edges": edges,
                   "summary": "作業の担当と機能の対応を示す。処理の分担や保存先は未確認。"},
        "networkNote": "旧台帳に接続情報がないため、通信経路は未確認。",
    }


def render(data):
    validate(data)
    phased = "phases" in data
    names = data["phases"] if phased else data["scenarios"]
    layout = data["architecture"] if "architecture" in data else legacy_architecture(data)
    work = data["work"]
    features = [row for row in work if row["feature"] is not None]
    cross = [row for row in work if row["feature"] is None]
    sections = [("totals", "概算作業時間"), ("features", "機能一覧"), ("cross", "全体横断タスク"),
                ("architecture", "システム・ネットワーク構成図" if "network" in layout else "システム構成図"),
                ("quality", "非機能要件"), ("flows", "想定業務フロー"), ("work", "機能別の作業内訳"),
                ("review:decisions", "合意したい論点")]
    steps_by_work = {row["id"]: [] for row in work}
    for flow in data["flows"]:
        for step in flow["steps"]:
            for task_id in step["work"]:
                steps_by_work[task_id].append(step["id"])
    title = escape(data["title"])
    out = [f'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" '
           f'content="width=device-width, initial-scale=1"><title>{title}</title><style>{STYLE}</style>'
           f'<main><h1>{title}</h1><nav aria-label="目次">',
           " ".join(link(key, label) for key, label in sections), "</nav>"]

    def heading(key):
        out.append(f'<h2 id="{key}">{dict(sections)[key]}</h2>')

    heading("totals")
    out.append("<p>h＝時間（hour）。工数は担当者の合計作業時間。太字は基準、下段は下限〜上限。</p><ul>" +
               "".join(f"<li>{escape(x)}</li>" for x in data["assumptions"]) + "</ul>")
    rows = []
    cumulative = (0, 0, 0)
    for scenario in names:
        subtotal = total(work, scenario)
        if phased:
            cumulative = tuple(a + b for a, b in zip(cumulative, subtotal))
            last_cell = hours_cell(cumulative)
        else:
            last_cell = f"{subtotal[1] - total(work, names[0])[1]:+,} h"
        rows.append((None, [escape(scenario), hours_cell(total(features, scenario)),
                            hours_cell(total(cross, scenario)), hours_cell(subtotal), last_cell]))
    summary_headers = (["スコープ", "個別機能", "横断作業", "当フェーズの工数", "累計"] if phased
                       else ["構成", "個別機能", "横断作業", "合計", "先頭案との差（基準）"])
    out.append(table("フェーズ別工数と累計" if phased else "構成別の総時間", summary_headers, rows))
    heading("features")
    rows = []

    def feature_cells(group):
        task_links = "<br>".join(link(row["id"], row["id"] + " " + row["name"]) for row in group)
        steps = {step for row in group for step in steps_by_work[row["id"]]}
        flow_links = "<br>".join(link("flow:" + flow["steps"][0]["id"], flow["name"])
                                 for flow in data["flows"] if any(s["id"] in steps for s in flow["steps"]))
        return [flow_links or "—", task_links]

    seen = set()
    for phase in (names if phased else [None]):
        for feature in data["features"]:
            key = feature["id"]
            group = [r for r in features if r["feature"] == key and (phase is None or phase in r["hours"])]
            if not group:
                continue
            cells = [escape(key + " " + feature["name"]), escape(feature["priority"])]
            if phased:
                cells = [escape(phase)] + cells + [hours_cell(total(group, phase))]
            else:
                cells.extend(hours_cell(total(group, n)) if any(n in r["hours"] for r in group)
                             else "対象外" for n in names)
            rows.append((key if key not in seen else None, cells + feature_cells(group)))
            seen.add(key)
    columns = ["スコープ", "機能", "優先度", "作業時間"] if phased else ["機能", "優先度"] + names
    out.append(table("機能別小計", columns + ["業務フロー", "作業内訳"], rows))

    def work_table(caption, group):
        rows = []
        if phased:
            group = sorted(group, key=lambda row: names.index(next(iter(row["hours"]))))
        for row in group:
            step_links = "、".join(link(key) for key in steps_by_work[row["id"]])
            cells = [escape(row["id"] + " " + row["name"]) + (f"<small>{step_links}</small>" if step_links else ""),
                     escape(row["actor"]) + "<br>" + escape(row["trigger"]),
                     escape(row["scope"]), escape(row["done"]), escape(row["basis"])]
            if phased:
                phase, hours = next(iter(row["hours"].items()))
                cells.insert(0, escape(phase))
                cells.append(hours_cell(hours))
            else:
                cells.extend(hours_cell(row["hours"].get(n)) for n in names)
            rows.append((row["id"], cells))
        columns = ["作業", "担当・契機", "範囲", "完了条件", "時間の根拠"]
        columns = ["スコープ"] + columns + ["作業時間"] if phased else columns + names
        return table(caption, columns, rows)

    heading("cross")
    out.append(work_table("全体横断タスク", cross))
    heading("architecture")
    out.append(architecture(layout))
    if "work" in layout:
        out.append("<p>関連する作業　" + "、".join(link(k) for k in layout["work"]) + "</p>")
    heading("quality")
    rows = [(None, [escape(row["name"]), escape(row["target"]), escape(row["test"]),
                    "、".join(link(x) for x in row["work"])]) for row in data["quality"]]
    out.append(table("品質目標と時間の計上先", ["項目", "目標・前提", "確認方法", "計上先"], rows))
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
        out.append(swimlane(flow, lanes))
        out.append(table(flow["name"] + "の分岐と作業", ["工程"] + lanes + ["次の工程", "作業"], rows))
        out.append("<details><summary>Mermaid原稿</summary><pre>" +
                   escape("\n".join(diagram)) + "</pre></details>")

    heading("work")
    for feature in data["features"]:
        out.append(work_table(feature["id"] + "　" + feature["name"],
                              [row for row in features if row["feature"] == feature["id"]]))
    heading("review:decisions")
    questions = [(None, [escape(d["question"]), escape(d["assumption"]), escape(d["impact"]),
                         "、".join(link(k) for k in d["work"])]) for d in data.get("decisions", [])]
    out.append(table("判断により変わる範囲", ["確認事項", "現時点の仮説", "変更時の影響", "該当作業"], questions)
               if questions else "<p>確認事項の記載はありません。</p>")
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
