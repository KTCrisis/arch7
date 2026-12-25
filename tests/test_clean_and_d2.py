"""Uniform theme, straight/elbow arrows, D2 engine, and lossless edits."""

from __future__ import annotations

import json
import shutil
import time

import pytest

from arch7_mcp.core.models import (
    AddNodeOp,
    DiagramGraph,
    Direction,
    Edge,
    EdgeStyle,
    Node,
    RouteStyle,
    ShapeType,
    Subgraph,
)
from arch7_mcp.engine.d2 import save_d2, to_d2
from arch7_mcp.engine.layout import compute_layout
from arch7_mcp.engine.renderer import build_excalidraw_file, save_excalidraw
from arch7_mcp.parsers.state import apply_modifications, read_diagram_metadata


def _graph(direction=Direction.LEFT_RIGHT, **kw) -> DiagramGraph:
    names = {
        "agent": "agent", "kong": "kong", "kafka": "kafka", "pg": "postgresql",
        "gke": "gke", "bq": "bigquery", "redis": "redis", "llm": "llm",
    }
    pairs = [
        ("agent", "kong"), ("kong", "kafka"), ("kong", "pg"), ("kafka", "gke"),
        ("gke", "bq"), ("kong", "redis"), ("agent", "llm"), ("bq", "kong"), ("agent", "bq"),
    ]
    return DiagramGraph(
        nodes=[Node(id=k, label=k, component_type=v) for k, v in names.items()],
        edges=[Edge(from_id=a, to_id=b) for a, b in pairs],
        direction=direction,
        **kw,
    )


def _doc(graph, arrows=RouteStyle.ELBOW):
    layout = compute_layout(graph, theme_name="clean", arrows=arrows)
    return layout, build_excalidraw_file(
        layout, theme_name="clean", direction=graph.direction, arrows=arrows
    )


def _on_border(pt, pn) -> bool:
    x, y = pt
    inside = pn.x - 0.1 <= x <= pn.x + pn.width + 0.1 and pn.y - 0.1 <= y <= pn.y + pn.height + 0.1
    edge = min(abs(x - pn.x), abs(x - pn.x - pn.width), abs(y - pn.y), abs(y - pn.y - pn.height))
    return inside and edge < 0.1


@pytest.mark.parametrize("direction", list(Direction))
class TestRoutes:
    def test_elbow_has_only_right_angles_and_avoids_boxes(self, direction):
        layout, _ = _doc(_graph(direction))
        rects = {pn.node.id: pn for pn in layout.nodes}
        assert len(layout.edges) == 9
        for pe in layout.edges:
            for (x0, y0), (x1, y1) in zip(pe.points, pe.points[1:]):
                assert abs(x0 - x1) < 0.01 or abs(y0 - y1) < 0.01
                for nid, pn in rects.items():
                    if nid in (pe.edge.from_id, pe.edge.to_id):
                        continue
                    crosses = (
                        min(x0, x1) < pn.x + pn.width and max(x0, x1) > pn.x
                        and min(y0, y1) < pn.y + pn.height and max(y0, y1) > pn.y
                    )
                    assert not crosses, f"{pe.edge.from_id}->{pe.edge.to_id} crosses {nid}"

    @pytest.mark.parametrize("arrows", [RouteStyle.ELBOW, RouteStyle.STRAIGHT])
    def test_arrows_touch_both_boxes(self, direction, arrows):
        layout, doc = _doc(_graph(direction), arrows)
        rects = {pn.node.id: pn for pn in layout.nodes}
        for pe in layout.edges:
            assert _on_border(pe.points[0], rects[pe.edge.from_id])
            assert _on_border(pe.points[-1], rects[pe.edge.to_id])
            if arrows == RouteStyle.STRAIGHT:
                assert len(pe.points) == 2
        for el in doc["elements"]:
            if el["type"] == "arrow":
                assert el["roundness"] is None
                assert el.get("elbowed", False) == (arrows == RouteStyle.ELBOW)


def test_one_arrow_can_differ_from_the_rest():
    graph = _graph()
    graph.edges[0].route = RouteStyle.STRAIGHT
    _, doc = _doc(graph)
    arrows = [el for el in doc["elements"] if el["type"] == "arrow"]
    assert [a.get("elbowed", False) for a in arrows] == [False] + [True] * 8


def test_self_loop_and_large_graph_stay_fast():
    nodes = [Node(id=f"n{i}", label=f"Service {i}") for i in range(60)]
    edges = [Edge(from_id=f"n{i}", to_id=f"n{(i * 7 + 3) % 60}") for i in range(60)]
    edges += [Edge(from_id=f"n{i}", to_id=f"n{i + 1}") for i in range(0, 40)]
    edges.append(Edge(from_id="n0", to_id="n0"))
    begin = time.monotonic()
    layout, _ = _doc(DiagramGraph(nodes=nodes, edges=edges))
    assert len(layout.edges) == len(edges)
    assert time.monotonic() - begin < 20


def test_clean_theme_draws_one_box_style():
    _, doc = _doc(_graph())
    texts = [el["text"] for el in doc["elements"] if el["type"] == "text"]
    assert sorted(texts) == sorted(["agent", "kong", "kafka", "pg", "gke", "bq", "redis", "llm"])
    assert not any(el["type"] == "diamond" for el in doc["elements"])
    lids = [el for el in doc["elements"] if el["type"] == "ellipse"]
    assert len(lids) == 3  # postgresql, bigquery, redis
    assert len(doc["files"]) == 8  # every component has a logo
    assert len({f["dataURL"] for f in doc["files"].values()}) == 8  # and none is shared


def test_cylinder_is_drawn_below_its_name():
    """Excalidraw stacks bound text right above its container."""
    _, doc = _doc(DiagramGraph(nodes=[Node(id="pg", label="pg", component_type="postgresql")]))
    kinds = [el["type"] for el in doc["elements"]]
    assert kinds.index("rectangle") > max(kinds.index("line"), kinds.index("ellipse"))


def test_requested_shape_wins():
    graph = DiagramGraph(nodes=[Node(id="ok", label="Valid?", shape=ShapeType.DIAMOND)])
    _, doc = _doc(graph)
    assert any(el["type"] == "diamond" for el in doc["elements"])


def test_modify_keeps_groups_styles_theme_and_arrows(tmp_path):
    graph = _graph(subgraphs=[Subgraph(id="g", label="GCP", node_ids=["gke", "bq"])])
    graph.edges[1].style = EdgeStyle.DASHED
    graph.edges[2].route = RouteStyle.STRAIGHT
    path = tmp_path / "a.excalidraw"
    save_excalidraw(_doc(graph)[1], path)
    apply_modifications(path, [AddNodeOp(id="new", label="New", shape=ShapeType.DIAMOND)])
    meta = read_diagram_metadata(path)
    assert [sg.node_ids for sg in meta.subgraphs] == [["gke", "bq"]]
    assert meta.connections[1].style == EdgeStyle.DASHED
    assert meta.connections[2].route == RouteStyle.STRAIGHT
    assert (meta.theme, meta.arrows) == ("clean", "elbow")
    assert meta.nodes["new"].shape == ShapeType.DIAMOND
    assert "GCP" in [e.get("text") for e in json.loads(path.read_text())["elements"]]


class TestD2:
    def test_source_has_groups_and_escapes_text(self):
        graph = _graph(subgraphs=[Subgraph(id="g", label="GCP", node_ids=["gke", "bq"])])
        graph.nodes[0].label = 'He said "hi" ${x}; } \\'
        source = to_d2(graph)
        assert '"g_g"."n_gke" -> "g_g"."n_bq"' in source
        assert 'He said \\"hi\\" \\${x}; } \\\\' in source

    def test_missing_program_still_writes_source(self, tmp_path, monkeypatch):
        monkeypatch.setattr(shutil, "which", lambda _: None)
        source, image, problem = save_d2(_graph(), tmp_path / "a.svg")
        assert source.exists() and image is None and "not installed" in problem

    @pytest.mark.skipif(shutil.which("d2") is None, reason="d2 not installed")
    def test_renders_hostile_labels(self, tmp_path):
        graph = _graph(subgraphs=[Subgraph(id="g", label="G|{}", node_ids=["gke", "bq"])])
        graph.nodes[0].label = 'He said "hi" ${x}; } \\\nline 2'
        graph.edges[0].label = "a: b -> c # d"
        source, image, problem = save_d2(graph, tmp_path / "a.d2")
        assert problem is None
        assert "line 2" in image.read_text()
