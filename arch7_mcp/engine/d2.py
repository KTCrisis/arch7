"""D2 as a second drawing engine.

Turns the same DiagramGraph into D2 source, and renders it with the `d2`
program when it is installed. The .d2 file is the source to keep; the image is
regenerated from it.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from arch7_mcp.core.components import detect_component, is_datastore
from arch7_mcp.core.icons import get_icon_data_url
from arch7_mcp.core.models import DiagramGraph, Direction, EdgeStyle, Node, ShapeType, Subgraph
from arch7_mcp.core.themes import darken_hex

RENDER_FORMATS = {".svg", ".png", ".pdf", ".pptx"}
D2_FORMATS = {".d2"} | RENDER_FORMATS
RENDER_TIMEOUT = 60

# With D2's default spacing (20), a labelled arrow can be drawn through a box
# that carries a logo. 60 leaves it a free lane.
_LAYOUT_ARGS = ["--layout", "elk", "--elk-nodeNode", "60", "--pad", "30"]

_DIRECTIONS = {
    Direction.LEFT_RIGHT: "right",
    Direction.RIGHT_LEFT: "left",
    Direction.TOP_DOWN: "down",
    Direction.BOTTOM_UP: "up",
}

_SHAPES = {
    ShapeType.DIAMOND: "diamond",
    ShapeType.ELLIPSE: "oval",
    ShapeType.CIRCLE: "circle",
    ShapeType.STADIUM: "rectangle",
    ShapeType.PARALLELOGRAM: "parallelogram",
    ShapeType.CYLINDER_V: "cylinder",
    ShapeType.CYLINDER_H: "queue",
}

_HEADER = """\
direction: {direction}

classes: {{
  node: {{
    style: {{ fill: "#ffffff"; stroke: "#334155"; stroke-width: 2; font-color: "#1e293b"; font-size: 18; bold: false }}
  }}
  box: {{ style.border-radius: 10 }}
  planned: {{ style: {{ stroke-dash: 4; opacity: 0.6 }} }}
  group: {{
    style: {{ fill: "#f8fafc"; stroke: "#94a3b8"; stroke-dash: 4; border-radius: 12; font-color: "#64748b"; font-size: 18 }}
  }}
  link: {{ style: {{ stroke: "#64748b"; stroke-width: 2; font-color: "#475569"; font-size: 15; italic: false }} }}
}}
"""


def _quote(text: str) -> str:
    """Quote any string for D2. `$` is escaped so it never starts a variable."""
    text = text.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")
    return '"' + text.replace("\r", "").replace("\n", "\\n") + '"'


def to_d2(graph: DiagramGraph) -> str:
    """Return D2 source for *graph*."""
    groups = {sg.id: sg for sg in graph.subgraphs}
    parent_group = {
        child: sg.id for sg in graph.subgraphs for child in sg.child_ids if child in groups
    }
    parent_node: dict[str, str] = {}
    for sg in graph.subgraphs:
        for nid in sg.node_ids:
            parent_node.setdefault(nid, sg.id)

    def path(node_id: str) -> str:
        parts = [f"n_{node_id}"]
        group = parent_node.get(node_id)
        seen: set[str] = set()
        while group is not None and group not in seen:
            seen.add(group)
            parts.append(f"g_{group}")
            group = parent_group.get(group)
        return ".".join(_quote(p) for p in reversed(parts))

    out = [_HEADER.format(direction=_DIRECTIONS[graph.direction])]

    def emit_group(sg: Subgraph, depth: int, seen: frozenset[str]) -> None:
        pad = "  " * depth
        out.append(f"{pad}{_quote('g_' + sg.id)}: {_quote(sg.label)} {{")
        out.append(f"{pad}  class: group")
        for nid in sg.node_ids:
            node = graph.node_by_id(nid)
            if node and parent_node.get(nid) == sg.id:
                out.extend(_node_lines(node, depth + 1))
        for child in sg.child_ids:
            if child in groups and child not in seen:
                emit_group(groups[child], depth + 1, seen | {child})
        out.append(f"{pad}}}")

    for sg in graph.subgraphs:
        if sg.id not in parent_group:
            emit_group(sg, 0, frozenset({sg.id}))
    for node in graph.nodes:
        if node.id not in parent_node:
            out.extend(_node_lines(node, 0))

    out.append("")
    for edge in graph.edges:
        label = f": {_quote(edge.label)}" if edge.label else ":"
        extra = {
            EdgeStyle.DASHED: "; style.stroke-dash: 5",
            EdgeStyle.DOTTED: "; style.stroke-dash: 2",
            EdgeStyle.THICK: "; style.stroke-width: 4",
        }.get(edge.style, "")
        out.append(f"{path(edge.from_id)} -> {path(edge.to_id)}{label} {{ class: link{extra} }}")
    return "\n".join(out) + "\n"


def _node_lines(node: Node, depth: int) -> list[str]:
    pad = "  " * depth
    style = detect_component(node.label, node.component_type)
    shape = _SHAPES.get(node.shape)
    if shape is None and is_datastore(style):
        shape = "cylinder"

    classes = ["node"]
    if shape in (None, "rectangle"):
        classes.append("box")
    if node.planned:
        classes.append("planned")
    lines = [
        f"{pad}{_quote('n_' + node.id)}: {_quote(node.label)} {{",
        f"{pad}  class: [{'; '.join(classes)}]",
    ]
    if shape:
        lines.append(f"{pad}  shape: {shape}")
    if node.color:
        lines.append(f"{pad}  style.fill: {_quote(node.color)}")
        lines.append(f"{pad}  style.stroke: {_quote(darken_hex(node.color, 0.55))}")
    icon = get_icon_data_url(node.label, node.component_type)
    if icon:
        lines.append(f"{pad}  icon: {_quote(icon)}")
        # Logo above, name below, in boxes of one size: left alone, D2 sizes each
        # box differently and lets the logo touch the name.
        rows = node.label.split("\n")
        width = max(150, max(len(row) for row in rows) * 11 + 40)
        height = (130 if shape == "cylinder" else 110) + (len(rows) - 1) * 23
        lines.append(f"{pad}  width: {width}")
        lines.append(f"{pad}  height: {height}")
        lines.append(f"{pad}  icon.near: top-center")
        lines.append(f"{pad}  label.near: bottom-center")
    lines.append(f"{pad}}}")
    return lines


def save_d2(graph: DiagramGraph, output_path: str | Path) -> tuple[Path, Path | None, str | None]:
    """Write the .d2 source, and an image next to it.

    `output_path` may be the .d2 source (an .svg is rendered beside it) or the
    image itself (the source goes beside it). Returns (source, image, problem);
    the source is always written, even when rendering is not possible.
    """
    target = Path(output_path)
    source = target.with_suffix(".d2")
    image = target if target.suffix.lower() in RENDER_FORMATS else target.with_suffix(".svg")
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(to_d2(graph), encoding="utf-8")

    binary = shutil.which("d2")
    if binary is None:
        return source, None, "the d2 program is not installed, only the source was written"
    try:
        done = subprocess.run(
            [binary, *_LAYOUT_ARGS, str(source), str(image)],
            capture_output=True,
            text=True,
            timeout=RENDER_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return source, None, f"d2 did not finish within {RENDER_TIMEOUT} s"
    if done.returncode != 0:
        return source, None, f"d2 failed: {done.stderr.strip()[-400:]}"
    return source, image, None
