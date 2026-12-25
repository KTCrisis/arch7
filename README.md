# arch7

Describe an architecture, get a clean diagram. arch7 is an MCP server: your AI agent lists the components and the links, and arch7 does the placement, the arrows and the logos.

It draws with two engines. **Excalidraw** gives a file you can rearrange with the mouse:

![The example architecture drawn for Excalidraw](docs/images/excalidraw.png)

**D2** gives a finished picture, and a text source that is easy to review in git:

![The same architecture drawn by D2](docs/images/d2.png)

Both come from the same description: [`examples/architecture.py`](examples/architecture.py).

## Install

Python 3.11 or later.

```bash
git clone https://github.com/KTCrisis/arch7
cd arch7
python -m venv .venv
.venv/bin/pip install -e .
```

For the D2 engine, also install the [`d2`](https://d2lang.com/tour/install) program. It must be on the `PATH` of the process that starts arch7. Without it, arch7 writes the `.d2` source and says that no picture was made.

Add it to Claude Code:

```bash
claude mcp add arch7 -- "$PWD/.venv/bin/python" -m arch7_mcp
```

Any other MCP client works the same way: the command is `python -m arch7_mcp`, over stdio.

## Choose the engine

The end of `output_path` decides:

| `output_path` ends with | You get |
|---|---|
| `.excalidraw` | an Excalidraw file, for [excalidraw.com](https://excalidraw.com) or the VS Code extension |
| `.svg`, `.png`, `.pdf`, `.pptx` | that file drawn by D2, and its `.d2` source beside it |
| `.d2` | the D2 source, and an `.svg` beside it |

The PowerPoint file contains a picture, not editable shapes.

## Tools

| Tool | What it does |
|---|---|
| `create_diagram` | Draws nodes and connections, with either engine |
| `mermaid_to_excalidraw` | Draws a Mermaid flowchart, with either engine |
| `modify_diagram` | Adds, removes or changes elements of an `.excalidraw` file made by arch7 |
| `get_diagram_info` | Lists what such a file contains |

`modify_diagram` keeps groups, arrow styles and the theme. It places everything again, so changes made with the mouse are lost.

## Options

| Option | Values |
|---|---|
| `arrows` | `elbow` (default): right angles, around the boxes. `straight`: one direct line, which may cross a box. `curved`: the arrows of earlier versions |
| `theme` | `clean` (default): one box style, logo above the name, cylinders only for data stores. `default`, `dark`, `colorful`, `professional`: the looks of earlier versions |
| `direction` | `LR` (default), `TD`, `RL`, `BT` |
| `subgraphs` | Named groups drawn around nodes. They can be nested |

`arrows` and `theme` apply to Excalidraw. D2 always uses right angles and its own clean style.

Each connection can also have:

- a `label`
- a `style`: `solid`, `dashed`, `dotted` or `thick`
- a `route`: `elbow` or `straight`, for that arrow only

Each node can have:

- a `component_type`, such as `kafka` or `postgresql`, to choose the logo and the shape. Without it, arch7 looks for a known name in the label
- a `shape`, such as `diamond`, to replace the automatic one
- a `color`, as a hex value
- `planned: true`, for something that does not exist yet

## Use from Python

[`examples/architecture.py`](examples/architecture.py) draws both pictures above:

```bash
.venv/bin/python examples/architecture.py
```

## Known limits

- With D2, a label may sit on the corner of its arrow.
- In a vertical Excalidraw diagram, an arrow may run over the title of a group.
- Very large diagrams are slow and hard to read. Past 30 nodes, split them.

## Tests

```bash
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest
```

## Credits

arch7 is a fork of [excalidraw-architect-mcp](https://github.com/BV-Venky/excalidraw-architect-mcp) by Bhukya Venkatesh.

Product logos come from [simple-icons](https://simpleicons.org) (CC0). They are trademarks of their owners and only name the product. Generic icons come from [lucide](https://lucide.dev) (ISC License, Copyright (c) Lucide Contributors).

## License

MIT, see [LICENSE](LICENSE).
