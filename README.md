# arch7

Architecture diagram generator for Excalidraw, exposed as an MCP server.

Fork of [excalidraw-architect-mcp](https://github.com/BV-Venky/excalidraw-architect-mcp) by Bhukya Venkatesh (MIT License).

## What's different

- **Clean look by default**: one box style, the product logo above the name, cylinders only for data stores
- **Right-angle or straight arrows** (`arrows="elbow"` or `"straight"`, or `route` on one connection). Elbow arrows go around the boxes
- **Two drawing engines**: Excalidraw to edit by hand, [D2](https://d2lang.com) for finished documents. The extension of `output_path` decides
- **60+ components** recognised by name, with logos: GCP, Kong, Confluent, Dynatrace, OpenTelemetry, AI (agents, LLM, MCP, vector stores)
- **Edits keep everything**: groups, arrow styles and theme survive `modify_diagram`
- The previous looks are still there: `theme="default"`, `"dark"`, `"colorful"`, `"professional"`
- Repackaged as `arch7_mcp`

## Install

```bash
pip install -e .
```

## MCP server (Claude Code)

Add to `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "arch7": {
      "command": "python",
      "args": ["-m", "arch7_mcp"]
    }
  }
}
```

## Tools

| Tool | Description |
|------|-------------|
| `create_diagram` | Structured nodes/connections → .excalidraw, or .d2/.svg/.png/.pdf/.pptx |
| `mermaid_to_excalidraw` | Mermaid syntax → same outputs |
| `modify_diagram` | Add/remove/update nodes on existing file |
| `get_diagram_info` | Read diagram state for iteration |

## Usage (Python)

```python
from arch7_mcp.core.models import Node, Edge, DiagramGraph, Direction, RouteStyle
from arch7_mcp.engine.layout import compute_layout
from arch7_mcp.engine.renderer import build_excalidraw_file, save_excalidraw

nodes = [
    Node(id="gke", label="GKE Cluster", component_type="gke"),
    Node(id="kafka", label="Kafka Topics", component_type="kafka"),
    Node(id="pg", label="PostgreSQL", component_type="postgresql"),
]
edges = [
    Edge(from_id="gke", to_id="kafka"),
    Edge(from_id="kafka", to_id="pg"),
]

graph = DiagramGraph(nodes=nodes, edges=edges, direction=Direction.LEFT_RIGHT)
layout = compute_layout(graph, theme_name="clean", arrows=RouteStyle.ELBOW)
doc = build_excalidraw_file(layout, theme_name="clean", arrows=RouteStyle.ELBOW)
save_excalidraw(doc, "arch.excalidraw")
```

D2 output needs the `d2` program. Without it, only the `.d2` source is written.

## Logos

Product logos come from [simple-icons](https://simpleicons.org) (CC0); they are trademarks of their owners and only name the product. Generic glyphs come from [lucide](https://lucide.dev) (ISC License, Copyright (c) Lucide Contributors).

## License

MIT — see [LICENSE](LICENSE). Original copyright Bhukya Venkatesh.
