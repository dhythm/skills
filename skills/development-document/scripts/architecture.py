"""Generate offline SVG and editable draw.io from one architecture description."""
import argparse
from base64 import b64encode
from html import escape
import json
from math import dist
from pathlib import Path
import re
from xml.etree import ElementTree as ET


# Standalone skills ship identical copies. Coordinates are in a 1200-unit viewBox.
PALETTE = {
    # background, border, title, detail
    "app": ("#163e69", "#163e69", "#ffffff", "#eef6ff"),
    "blue": ("#edf4ff", "#638bc4", "#163e69", "#243f61"),
    "green": ("#e8f6f2", "#419888", "#075d55", "#174c47"),
    "plain": ("#ffffff", "#839bb6", "#173351", "#304860"),
    "gray": ("#f4f6fa", "#8798ad", "#263c56", "#374e67"),
    "zone": ("#f4f8ff", "#8caad0", "#204a7b", "#304860"),
    "external": ("#f0f9f6", "#6db6a5", "#08665a", "#174c47"),
}
STYLE = """<style>
figure.arch {margin:1.25rem 0 2rem;padding:0;background:white;border:1px solid #bacbe0;border-radius:6px;break-inside:avoid;overflow-wrap:anywhere}
.arch figcaption {padding:.65rem 1rem;background:#eaf2fc;color:#122f51;font-weight:700}
.arch .canvas {overflow:auto}
.arch .canvas svg {display:block;margin:auto;width:100%;min-width:940px;max-width:1200px;height:auto;font-family:"Noto Sans JP","Yu Gothic",sans-serif}
.arch .canvas:focus-visible {outline:3px solid #112f46;outline-offset:-3px}
.arch .notes {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:1rem;padding:.85rem 1rem;border-top:1px solid #bacbe0;font-size:.94em}
.arch .notes b {display:block;color:#123e70;margin-bottom:.25rem}
.arch p {margin:.5rem 1rem}
.arch a[download] {display:inline-block;margin:0 1rem .85rem}
@media screen and (max-width:960px) {
  .arch .canvas::before {content:"図は左右にスクロールできます";display:block;padding:.3rem 1rem;color:#425b77;font-size:.85em}
}
@media print {
  figure.arch {margin:.45rem 0}
  .arch .canvas {overflow:visible}
  .arch .canvas svg {min-width:0;max-width:100%;max-height:118mm}
  .arch .notes {padding:.4rem .65rem;gap:.65rem;font-size:9pt;grid-template-columns:repeat(3,1fr)}
  .arch figcaption,.arch p {margin:0;padding:.3rem .65rem}
  .arch a[download] {display:none}
}
</style>"""


def label(value):
    if not isinstance(value, str) or not value.strip() or re.search(r'[\x00-\x1f]', value):
        raise ValueError("Expected non-empty, single-line diagram text")
    return value


def coordinates(values, size):
    if len(values) != size or not all(type(v) is int and v >= 0 for v in values):
        raise ValueError(f"Invalid coordinates: {values}")
    return values


def anchor(box, point):
    """Relative attachment point on the perimeter of a draw.io vertex."""
    x, y, w, h = box
    u, v = point
    a, b = (u - x) / w, (v - y) / h
    if not (0 <= a <= 1 and 0 <= b <= 1 and (a in (0, 1) or b in (0, 1))):
        raise ValueError(f"Endpoint {point} must touch box {box}")
    return a, b


def midpoint(points):
    segments = list(zip(points, points[1:]))
    remaining = sum(dist(a, b) for a, b in segments) / 2
    for a, b in segments:
        length = dist(a, b)
        if length and remaining <= length:
            return tuple(u + (v - u) * remaining / length for u, v in zip(a, b))
        remaining -= length
    raise ValueError("Empty connector")


def diagram(kind, title, spec):
    caption = title + "　" + label(spec["scope"])
    summary = escape(label(spec["summary"]))
    height, = coordinates([spec["height"]], 1)
    nodes, edges = spec["nodes"], spec["edges"]
    if not isinstance(nodes, dict) or not nodes or not isinstance(edges, list):
        raise ValueError(f"Invalid {kind} nodes or edges")
    if not edges and (kind == "network" or len(nodes) > 1):
        raise ValueError(f"Missing {kind} connections")

    file = ET.Element("mxfile", host="app.diagrams.net")
    page = ET.SubElement(file, "diagram", name=caption, id=kind)
    model = ET.SubElement(page, "mxGraphModel", pageWidth="1200", pageHeight=str(height))
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")
    boxes, lines, labels = [], [], []
    bounds = {}
    for zone, items in [(True, spec.get("zones", {})), (False, nodes)]:
        if not isinstance(items, dict):
            raise ValueError("Expected a mapping of diagram IDs")
        for key, item in items.items():
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", key) or key in bounds:
                raise ValueError(f"Invalid or duplicate diagram ID: {key}")
            rect, tone, name, *details = item
            x, y, w, h = coordinates(rect, 4)
            if not w or not h or x+w > 1200 or y+h > height:
                raise ValueError(f"Box outside diagram: {key}")
            if not zone:
                for other in bounds.keys() & nodes.keys():
                    u, v, width, other_height = bounds[other]
                    if x < u+width and u < x+w and y < v+other_height and v < y+h:
                        raise ValueError(f"Overlapping nodes: {key} and {other}")
            bounds[key] = rect
            bg, border, ink, sub = PALETTE[tone]
            style = f"rounded=1;arcSize=8;html=0;fillColor={bg};strokeColor={border};fontColor={ink};fontSize=17;"
            if zone:
                style += "dashed=1;verticalAlign=top;align=left;spacing=10;fontStyle=1;"
            value = "\n".join(label(t) for t in [name] + details)
            cell = ET.SubElement(root, "mxCell", id=key, vertex="1", parent="1", value=value, style=style)
            ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(w),
                          height=str(h), attrib={"as": "geometry"})
            dash = ' stroke-dasharray="7 5"' if zone else ""
            boxes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" '
                         f'fill="{bg}" stroke="{border}" stroke-width="1.5"{dash}/>')
            cx = x + w/2
            top = y + h/2 + 7 - 13*len(details)
            if zone:
                boxes.append(f'<text x="{x+18}" y="{y+29}" text-anchor="start" font-size="18" '
                             f'font-weight="bold" fill="{ink}">{escape(name)}</text>')
            else:
                boxes.append(f'<text x="{cx}" y="{top}" font-size="22" font-weight="bold" fill="{ink}">{escape(name)}</text>')
                for i, text in enumerate(details):
                    boxes.append(f'<text x="{cx}" y="{top+28+i*25}" font-size="17" fill="{sub}">{escape(text)}</text>')

    markers = []
    for mode, color in [("main", "#315578"), ("alt", "#087567")]:
        markers.append(f'<marker id="arrow-{kind}-{mode}" viewBox="0 0 10 10" refX="10" refY="5" '
                       f'markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10Z" fill="{color}"/></marker>')
    connected = set()
    for i, edge in enumerate(edges):
        source, target, points, text, pos, *options = edge
        if source not in nodes or target not in nodes or source == target or len(points) < 2:
            raise ValueError(f"Invalid connection: {source} → {target}")
        connected.update((source, target))
        if options not in ([], ["alt"]):
            raise ValueError(f"Invalid line style: {options}")
        for point in [*points, pos]:
            u, v = coordinates(point, 2)
            if u > 1200 or v > height:
                raise ValueError(f"Point outside diagram: {point}")
        a, b = anchor(bounds[source], points[0])
        c, d = anchor(bounds[target], points[-1])
        mode, color = ("alt", "#087567") if options else ("main", "#315578")
        style = (f"html=0;endArrow=block;strokeColor={color};fontColor={color};fontSize=16;"
                 f"strokeWidth=2;labelBackgroundColor=#ffffff;dashed={int(bool(options))};"
                 f"exitX={a};exitY={b};exitPerimeter=0;entryX={c};entryY={d};entryPerimeter=0;")
        cell = ET.SubElement(root, "mxCell", id=f"edge_{i}", edge="1", parent="1",
                             source=source, target=target, value=label(text), style=style)
        geo = ET.SubElement(cell, "mxGeometry", relative="1", attrib={"as": "geometry"})
        if len(points) > 2:
            bends = ET.SubElement(geo, "Array", {"as": "points"})
            for x, y in points[1:-1]:
                ET.SubElement(bends, "mxPoint", x=str(x), y=str(y))
        mx, my = midpoint(points)
        x, y = pos
        ET.SubElement(geo, "mxPoint", x=str(x-mx), y=str(y-my), attrib={"as": "offset"})
        path = " ".join(f"{u},{v}" for u, v in points)
        dash = ' stroke-dasharray="8 5"' if options else ""
        lines.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="2.2"{dash} '
                     f'marker-end="url(#arrow-{kind}-{mode})"/>')
        labels.append(f'<text x="{x}" y="{y+6}" font-size="17" fill="{color}" '
                      f'paint-order="stroke" stroke="white" stroke-width="5">{escape(text)}</text>')

    if edges and connected != nodes.keys():
        raise ValueError(f"Unconnected nodes: {sorted(nodes.keys() - connected)}")
    notes = "".join(f"<div><b>{escape(label(k))}</b>{escape(label(v))}</div>" for k, v in spec.get("notes", []))
    xml = b64encode(ET.tostring(file, encoding="utf-8")).decode("ascii")
    return f"""<figure class="arch" id="arch-{kind}">
<figcaption>{escape(caption)}</figcaption>
<p>{summary}</p>
<div class="canvas" role="region" tabindex="0" aria-label="{title}">
<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{escape(caption)}" viewBox="0 0 1200 {height}" width="1200" height="{height}" text-anchor="middle">
<defs>{''.join(markers)}</defs>
{''.join(boxes)}
{''.join(lines)}
{''.join(labels)}
</svg></div>
{'<div class="notes">' + notes + '</div>' if notes else ''}
<a download="{kind}.drawio" href="data:application/xml;base64,{xml}">{title}を保存（Draw.ioで編集）</a>
</figure>"""


def architecture(data):
    if not isinstance(data, dict) or "system" not in data:
        raise ValueError("architecture.system is required")
    if ("network" in data) == ("networkNote" in data):
        raise ValueError("Provide either architecture.network or architecture.networkNote")
    parts = [STYLE, diagram("system", "システム構成図", data["system"])]
    if "network" in data:
        parts.append(diagram("network", "ネットワーク構成図", data["network"]))
    else:
        parts.append("<p><strong>ネットワーク構成</strong>　" + escape(label(data["networkNote"])) + "</p>")
    return "\n".join(parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        print(architecture(json.loads(args.input.read_text(encoding="utf-8"))))
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Architecture error: {error}\n")
