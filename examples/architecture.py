"""Draws the two pictures of the README. Run: python examples/architecture.py"""

from pathlib import Path

from arch7_mcp.core.models import DiagramGraph, Edge, EdgeStyle, Node, RouteStyle, Subgraph
from arch7_mcp.engine.d2 import save_d2
from arch7_mcp.engine.layout import compute_layout
from arch7_mcp.engine.renderer import build_excalidraw_file, save_excalidraw

graph = DiagramGraph(
    nodes=[
        Node(id="agent", label="Order agent", component_type="agent"),
        Node(id="gateway", label="Kong Gateway", component_type="kong"),
        Node(id="llm", label="Ollama", component_type="ollama"),
        Node(id="kafka", label="Kafka", component_type="kafka"),
        Node(id="cache", label="Redis", component_type="redis"),
        Node(id="gke", label="GKE", component_type="gke"),
        Node(id="bq", label="BigQuery", component_type="bigquery"),
    ],
    edges=[
        Edge(from_id="agent", to_id="gateway", label="request"),
        Edge(from_id="agent", to_id="llm"),
        Edge(from_id="gateway", to_id="kafka", label="events"),
        Edge(from_id="gateway", to_id="cache", style=EdgeStyle.DASHED),
        Edge(from_id="kafka", to_id="gke"),
        Edge(from_id="gke", to_id="bq"),
    ],
    subgraphs=[Subgraph(id="gcp", label="Google Cloud", node_ids=["gke", "bq"])],
)

out = Path(__file__).parent
layout = compute_layout(graph, theme_name="clean", arrows=RouteStyle.ELBOW)
save_excalidraw(
    build_excalidraw_file(layout, theme_name="clean", arrows=RouteStyle.ELBOW),
    out / "architecture.excalidraw",
)
save_d2(graph, out / "architecture.png")
