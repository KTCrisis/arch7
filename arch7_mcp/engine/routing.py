"""Straight and right-angle arrow routing.

Works on positioned nodes, after the layout. Everything is computed in a
"horizontal" frame (layers follow each other along x); top-down diagrams are
transposed on the way in and back on the way out, so there is one algorithm.

Right-angle arrows first try a Z route (one vertical segment between the two
nodes). When a node is in the way, a shortest-path search over the free lanes
around the nodes finds a detour.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass

from arch7_mcp.core.models import (
    Direction,
    Edge,
    PositionedEdge,
    PositionedNode,
    RouteStyle,
    ShapeType,
)

STUB = 20.0  # straight run before the first bend
CLEARANCE = 10.0  # arrows keep this distance from nodes they do not touch
PORT_MARGIN = 14.0  # ports stay away from corners
LANE = 14.0  # distance between parallel arrows

_BEND_COST = 30.0
_CROSSING_COST = 40.0
_OVERLAP_COST = 400.0

Point = tuple[float, float]


@dataclass(frozen=True)
class _Box:
    x: float
    y: float
    r: float
    b: float
    centered: bool  # pointed or round shape: arrows only touch mid-face

    @property
    def cx(self) -> float:
        return (self.x + self.r) / 2

    @property
    def cy(self) -> float:
        return (self.y + self.b) / 2


# A face is an outward unit vector in the horizontal frame.
_Face = tuple[int, int]


def route(
    edges: list[Edge],
    nodes: list[PositionedNode],
    direction: Direction,
    default: RouteStyle,
) -> list[PositionedEdge]:
    """Route every edge as straight or elbow (edge.route wins over *default*)."""
    transpose = direction in (Direction.TOP_DOWN, Direction.BOTTOM_UP)
    sign = -1 if direction in (Direction.RIGHT_LEFT, Direction.BOTTOM_UP) else 1
    boxes = {pn.node.id: _box(pn, transpose) for pn in nodes}
    known = [e for e in edges if e.from_id in boxes and e.to_id in boxes]

    faces = [_faces(boxes[e.from_id], boxes[e.to_id], sign, e.from_id == e.to_id) for e in known]
    ports = _assign_ports(known, faces, boxes)

    results: dict[int, list[Point]] = {}
    drawn: list[tuple[Edge, list[Point]]] = []

    def span(i: int) -> float:
        (sx, sy), (tx, ty) = ports[i]
        return abs(sx - tx) + abs(sy - ty)

    # Short arrows first: they have the fewest alternatives.
    for i in sorted(range(len(known)), key=span):
        edge = known[i]
        start, end = ports[i]
        if (edge.route or default) == RouteStyle.STRAIGHT and edge.from_id != edge.to_id:
            pts = [start, end]
        else:
            pts = _elbow(edge, start, end, faces[i], boxes, drawn)
        results[i] = pts
        drawn.append((edge, pts))

    return [
        PositionedEdge(
            edge=edge,
            points=[(y, x) for x, y in results[i]] if transpose else results[i],
        )
        for i, edge in enumerate(known)
    ]


def _box(pn: PositionedNode, transpose: bool) -> _Box:
    centered = pn.node.shape in (ShapeType.DIAMOND, ShapeType.ELLIPSE, ShapeType.CIRCLE)
    if transpose:
        return _Box(pn.y, pn.x, pn.y + pn.height, pn.x + pn.width, centered)
    return _Box(pn.x, pn.y, pn.x + pn.width, pn.y + pn.height, centered)


def _faces(src: _Box, dst: _Box, sign: int, loop: bool) -> tuple[_Face, _Face]:
    """Pick the side the arrow leaves from and the side it enters."""
    if loop:
        return (1, 0), (0, 1)
    gap = dst.x - src.r if sign > 0 else src.x - dst.r
    if gap >= 2 * STUB:
        return (sign, 0), (-sign, 0)
    # Same layer: go through the facing sides.
    if dst.y - src.b >= STUB and dst.x < src.r and src.x < dst.r:
        return (0, 1), (0, -1)
    if src.y - dst.b >= STUB and dst.x < src.r and src.x < dst.r:
        return (0, -1), (0, 1)
    # Backward arrow: loop under both nodes.
    return (0, 1), (0, 1)


def _assign_ports(
    edges: list[Edge],
    faces: list[tuple[_Face, _Face]],
    boxes: dict[str, _Box],
) -> list[tuple[Point, Point]]:
    """Spread arrows along each side, ordered by where they go."""
    slots: dict[tuple[str, _Face], list[tuple[float, int, int]]] = {}
    for i, (edge, (f_out, f_in)) in enumerate(zip(edges, faces)):
        src, dst = boxes[edge.from_id], boxes[edge.to_id]
        slots.setdefault((edge.from_id, f_out), []).append((_along(dst, f_out), i, 0))
        slots.setdefault((edge.to_id, f_in), []).append((_along(src, f_in), i, 1))

    pos: dict[tuple[int, int], float] = {}
    count: dict[tuple[int, int], int] = {}
    for (nid, face), items in slots.items():
        lo, hi = _face_range(boxes[nid], face)
        for rank, (_, i, end) in enumerate(sorted(items), start=1):
            centered = boxes[nid].centered
            pos[(i, end)] = (lo + hi) / 2 if centered else lo + (hi - lo) * rank / (len(items) + 1)
            count[(i, end)] = len(items)

    # A lone arrow end moves in front of the other one, so the arrow is straight.
    for i, (edge, (f_out, f_in)) in enumerate(zip(edges, faces)):
        if f_out != (-f_in[0], -f_in[1]):
            continue
        for end, face, nid in ((1, f_in, edge.to_id), (0, f_out, edge.from_id)):
            box = boxes[nid]
            lo, hi = _face_range(box, face)
            other = pos[(i, 1 - end)]
            if count[(i, end)] == 1 and not box.centered and (
                lo + PORT_MARGIN <= other <= hi - PORT_MARGIN
            ):
                pos[(i, end)] = other
                break

    return [
        (
            _on_face(boxes[e.from_id], f_out, pos[(i, 0)]),
            _on_face(boxes[e.to_id], f_in, pos[(i, 1)]),
        )
        for i, (e, (f_out, f_in)) in enumerate(zip(edges, faces))
    ]


def _along(box: _Box, face: _Face) -> float:
    return box.cy if face[0] else box.cx


def _face_range(box: _Box, face: _Face) -> tuple[float, float]:
    return (box.y, box.b) if face[0] else (box.x, box.r)


def _on_face(box: _Box, face: _Face, pos: float) -> Point:
    if face[0]:
        return (box.r if face[0] > 0 else box.x, pos)
    return (pos, box.b if face[1] > 0 else box.y)


# ---------------------------------------------------------------------------
# Right-angle routes
# ---------------------------------------------------------------------------


def _elbow(
    edge: Edge,
    start: Point,
    end: Point,
    faces: tuple[_Face, _Face],
    boxes: dict[str, _Box],
    drawn: list[tuple[Edge, list[Point]]],
) -> list[Point]:
    f_out, f_in = faces
    a = (start[0] + f_out[0] * STUB, start[1] + f_out[1] * STUB)
    b = (end[0] + f_in[0] * STUB, end[1] + f_in[1] * STUB)

    best: tuple[float, list[Point]] | None = None
    if f_out[0] and f_in[0]:
        if abs(start[1] - end[1]) < 0.5:
            candidates = [[start, (end[0], start[1])]]
        else:
            lo, hi = sorted((a[0], b[0]))
            mid = (lo + hi) / 2
            lanes = [mid + k * LANE for k in (0, -1, 1, -2, 2, -3, 3, -4, 4)] + [lo, hi]
            candidates = [
                [start, (x, start[1]), (x, end[1]), end] for x in lanes if lo <= x <= hi
            ]
        for pts in candidates:
            if _blocked(pts, edge, boxes):
                continue
            off_center = abs(pts[1][0] - (a[0] + b[0]) / 2) * 0.2 if len(pts) > 2 else 0.0
            cost = _path_cost(pts, edge, drawn) + off_center
            if best is None or cost < best[0]:
                best = (cost, pts)
    if best:
        return best[1]
    return _search(edge, start, a, b, end, boxes, drawn)


def _segments(pts: list[Point]) -> list[tuple[Point, Point]]:
    return list(zip(pts, pts[1:]))


def _hits(p: Point, q: Point, box: _Box, pad: float) -> bool:
    x0, x1 = sorted((p[0], q[0]))
    y0, y1 = sorted((p[1], q[1]))
    return x0 < box.r + pad and x1 > box.x - pad and y0 < box.b + pad and y1 > box.y - pad


def _blocked(pts: list[Point], edge: Edge, boxes: dict[str, _Box]) -> bool:
    segs = _segments(pts)
    for nid, box in boxes.items():
        for k, (p, q) in enumerate(segs):
            # The first and last segments touch their own node by design.
            own = (nid == edge.from_id and k == 0) or (nid == edge.to_id and k == len(segs) - 1)
            if _hits(p, q, box, -0.5 if own else CLEARANCE):
                return True
    return False


def _path_cost(pts: list[Point], edge: Edge, drawn: list[tuple[Edge, list[Point]]]) -> float:
    cost = _BEND_COST * (len(pts) - 2)
    for p, q in _segments(pts):
        cost += abs(p[0] - q[0]) + abs(p[1] - q[1]) + _conflicts(p, q, edge, drawn)
    return cost


def _conflicts(p: Point, q: Point, edge: Edge, drawn: list[tuple[Edge, list[Point]]]) -> float:
    """Penalty for crossing arrows already drawn, or running on top of them."""
    cost = 0.0
    horizontal = abs(p[1] - q[1]) < 0.5
    x0, x1 = sorted((p[0], q[0]))
    y0, y1 = sorted((p[1], q[1]))
    for other, pts in drawn:
        # Arrows sharing an end may share a trunk.
        related = other.from_id == edge.from_id or other.to_id == edge.to_id
        for u, v in _segments(pts):
            ux0, ux1 = sorted((u[0], v[0]))
            uy0, uy1 = sorted((u[1], v[1]))
            if horizontal and uy1 - uy0 < 0.5:
                if not related and abs(uy0 - y0) < 6 and min(x1, ux1) - max(x0, ux0) > 1:
                    cost += _OVERLAP_COST
            elif not horizontal and ux1 - ux0 < 0.5:
                if not related and abs(ux0 - x0) < 6 and min(y1, uy1) - max(y0, uy0) > 1:
                    cost += _OVERLAP_COST
            elif x0 < ux1 and x1 > ux0 and y0 < uy1 and y1 > uy0:
                cost += _CROSSING_COST
    return cost


@dataclass(frozen=True)
class _Lane:
    """One line of the search grid, along x (axis 0) or y (axis 1)."""

    walls: list[tuple[float, float]]  # stretches blocked by a node
    busy: list[tuple[float, float]]  # stretches used by an unrelated arrow
    crossings: list[float]  # places where an arrow crosses


def _lane(
    axis: int,
    at: float,
    boxes: dict[str, _Box],
    segments: list[tuple[Point, Point, bool]],
    pad: float,
) -> _Lane:
    walls, busy, crossings = [], [], []
    for box in boxes.values():
        along = (box.x, box.r) if axis == 0 else (box.y, box.b)
        across = (box.y, box.b) if axis == 0 else (box.x, box.r)
        if across[0] - pad < at < across[1] + pad:
            walls.append((along[0] - pad, along[1] + pad))
    for u, v, related in segments:
        lo, hi = sorted((u[1 - axis], v[1 - axis]))
        if hi - lo < 0.5:
            if not related and abs(lo - at) < 6:
                a0, a1 = sorted((u[axis], v[axis]))
                busy.append((a0, a1))
        elif lo < at < hi:
            t = (at - u[1 - axis]) / (v[1 - axis] - u[1 - axis])
            crossings.append(u[axis] + t * (v[axis] - u[axis]))
    return _Lane(walls, busy, crossings)


def _search(
    edge: Edge,
    start: Point,
    a: Point,
    b: Point,
    end: Point,
    boxes: dict[str, _Box],
    drawn: list[tuple[Edge, list[Point]]],
) -> list[Point]:
    """Shortest right-angle path from *a* to *b* over the lanes around the nodes."""
    xs, ys = {a[0], b[0], (a[0] + b[0]) / 2}, {a[1], b[1]}
    for box in boxes.values():
        for pad in (STUB, STUB + LANE):
            xs |= {box.x - pad, box.r + pad}
            ys |= {box.y - pad, box.b + pad}
    gx, gy = sorted(xs), sorted(ys)
    source = (gx.index(a[0]), gy.index(a[1]))
    target = (gx.index(b[0]), gy.index(b[1]))
    first = 0 if abs(a[1] - start[1]) < 0.5 else 1  # 0 = horizontal, 1 = vertical
    last = 0 if abs(b[1] - end[1]) < 0.5 else 1

    # Both stubs are part of the path, so nodes are padded a little less.
    pad = CLEARANCE - 1
    segments = [
        (u, v, other.from_id == edge.from_id or other.to_id == edge.to_id)
        for other, pts in drawn
        for u, v in _segments(pts)
    ]
    # What matters along one lane is worked out once, not at every step.
    lanes: dict[tuple[int, float], _Lane] = {}

    def step_cost(p: Point, q: Point, axis: int) -> float | None:
        key = (axis, p[1 - axis])
        lane = lanes.get(key)
        if lane is None:
            lane = lanes[key] = _lane(axis, p[1 - axis], boxes, segments, pad)
        lo, hi = (p[axis], q[axis]) if p[axis] <= q[axis] else (q[axis], p[axis])
        if any(lo < b1 and hi > b0 for b0, b1 in lane.walls):
            return None
        return (
            hi - lo
            + _OVERLAP_COST * sum(min(hi, o1) - max(lo, o0) > 1 for o0, o1 in lane.busy)
            + _CROSSING_COST * sum(lo <= c < hi for c in lane.crossings)
        )

    State = tuple[int, int, int]
    origin: State = (*source, first)
    dist: dict[State, float] = {origin: 0.0}
    prev: dict[State, State] = {}
    queue: list[tuple[float, State]] = [(0.0, origin)]
    goal: State | None = None
    while queue:
        d, state = heapq.heappop(queue)
        if d > dist[state]:
            continue
        i, j, axis = state
        if (i, j) == target:
            if axis == last:
                goal = state
                break
            nxt = (i, j, last)
            if d + _BEND_COST < dist.get(nxt, float("inf")):
                dist[nxt] = d + _BEND_COST
                prev[nxt] = state
                heapq.heappush(queue, (dist[nxt], nxt))
            continue
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = i + di, j + dj
            if not (0 <= ni < len(gx) and 0 <= nj < len(gy)):
                continue
            naxis = 0 if di else 1
            cost = step_cost((gx[i], gy[j]), (gx[ni], gy[nj]), naxis)
            if cost is None:
                continue
            nd = d + cost + (_BEND_COST if naxis != axis else 0.0)
            nxt = (ni, nj, naxis)
            if nd < dist.get(nxt, float("inf")):
                dist[nxt] = nd
                prev[nxt] = state
                heapq.heappush(queue, (nd, nxt))

    if goal is None:  # walled in: a plain corner beats no arrow
        return _simplify([start, a, (a[0], b[1]), b, end])

    path: list[Point] = []
    cursor: State | None = goal
    while cursor is not None:
        path.append((gx[cursor[0]], gy[cursor[1]]))
        cursor = prev.get(cursor)
    return _simplify([start, *reversed(path), end])


def _simplify(pts: list[Point]) -> list[Point]:
    """Drop duplicate points and points in the middle of a straight run."""
    out: list[Point] = []
    for p in pts:
        if out and abs(out[-1][0] - p[0]) < 0.01 and abs(out[-1][1] - p[1]) < 0.01:
            continue
        if len(out) >= 2 and (
            (abs(out[-2][0] - p[0]) < 0.01 and abs(out[-1][0] - p[0]) < 0.01)
            or (abs(out[-2][1] - p[1]) < 0.01 and abs(out[-1][1] - p[1]) < 0.01)
        ):
            out[-1] = p
            continue
        out.append(p)
    return out
