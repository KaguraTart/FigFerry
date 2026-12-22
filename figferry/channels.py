"""Joint routing for congested directed diagrams. Coordinates are slide points."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from heapq import heappop, heappush
from itertools import pairwise
from math import ceil, cos, dist, radians, sin

from . import routing
from .model import SITES, endpoints, ports


def _box(n, gap):
    x, y = n.x + n.w / 2, n.y + n.h / 2
    c, s = abs(cos(radians(n.rotation))), abs(sin(radians(n.rotation)))
    dx, dy = (c * n.w + s * n.h) / 2 + gap, (s * n.w + c * n.h) / 2 + gap
    return x - dx, y - dy, x + dx, y + dy


def _walls(path, margin):
    for (x, y), (u, v) in pairwise(path):
        # Cover sloped lines with short rectangles, not a wall over the entire diagonal.
        pieces = min(128, max(1, ceil(min(abs(x - u), abs(y - v)) / 2)))
        dx, dy = (u - x) / pieces, (v - y) / pieces
        for _ in range(pieces):
            yield (
                min(x, x + dx) - margin,
                min(y, y + dy) - margin,
                max(x, x + dx) + margin,
                max(y, y + dy) + margin,
            )
            x, y = x + dx, y + dy


def _pads(node, tip, boxes, width, height, side=None, at=None):
    for port, (u, v) in SITES.items():
        if at is not None and port != side:
            continue
        x, y = routing._site(node, port, at)
        pad = (x + (2 * u - 1) * tip, y + (2 * v - 1) * tip)
        if not (0 < pad[0] < width and 0 < pad[1] < height):
            continue
        left, right = sorted((x, pad[0]))
        top, bottom = sorted((y, pad[1]))
        if any(left < x2 and right > x1 and top < y2 and bottom > y1 for x1, y1, x2, y2 in boxes):
            continue
        yield pad, (port, int(u == 0.5))


def _axis(length, step, required, limits, gap):
    # Include both sides of a narrow passage, even if the regular grid misses it.
    values = set(required)
    values.update(i * step for i in range(1, ceil(length / step)))
    for a, b in limits:
        if gap < a < length - gap:
            values.add(a - 0.01)
        if gap < b < length - gap:
            values.add(b + 0.01)
    kept = []
    for c in sorted(values):
        if c in required or not kept or c - kept[-1] >= max(1, step / 3):
            kept.append(c)
    return kept


def _mesh(xs, ys, walls):
    # Odd indices represent vertices, even ones the spans between them.
    # Marking both prevents any jump over thin obstacles or diagonal edges.
    stride = 2 * len(xs) + 1
    data = bytearray(stride * (2 * len(ys) + 1))
    data[:stride] = data[-stride:] = b"\1" * stride
    for i in range(stride, len(data), stride):
        data[i - 1] = data[i] = 1
    for x, y, u, v in walls:
        i, j = 2 * bisect_right(xs, x), 2 * bisect_left(xs, u) + 1
        block = b"\1" * (j - i)
        for offset in range(
            2 * bisect_right(ys, y) * stride, (2 * bisect_left(ys, v) + 1) * stride, stride
        ):
            data[offset + i : offset + j] = block
    return data, stride


def _compact(points):
    route = []
    for point in points:
        if route and point == route[-1]:
            continue
        if len(route) >= 2 and any(route[-2][i] == route[-1][i] == point[i] for i in (0, 1)):
            route.pop()
        route.append(point)
    return route


def _search(xs, ys, walls, starts, ends, preferred, bend):
    """A* with separate costs for arriving horizontally and vertically."""
    grid, stride = _mesh(xs, ys, walls)

    def vertex(p):
        return (2 * bisect_left(ys, p[1]) + 1) * stride + 2 * bisect_left(xs, p[0]) + 1

    def point(k):
        y, x = divmod(k, stride)
        return xs[x // 2], ys[y // 2]

    targets = {vertex(p): data for p, data in ends.items()}
    lx, rx = min(x for x, y in ends), max(x for x, y in ends)
    ty, by = min(y for x, y in ends), max(y for x, y in ends)
    best = float("inf")
    final = None
    queue, cost, parent = [], {}, {}
    for p, (port, axis) in starts.items():
        k = vertex(p)
        if grid[k]:
            continue
        c = bend * (port != preferred[0])
        cost[k, axis] = c
        parent[k, axis] = None
        heappush(queue, (c, c, k, axis))
    while queue:
        priority, g, k, orientation = heappop(queue)
        if priority >= best:
            break
        if g > cost[k, orientation]:
            continue
        if k in targets:
            port, axis = targets[k]
            score = g + bend * ((axis != orientation) + (port != preferred[1]))
            if score < best:
                final = (k, orientation)
                best = score
        x, y = point(k)
        for step, axis in ((1, 0), (-1, 0), (stride, 1), (-stride, 1)):
            j = k + 2 * step
            if grid[k + step] or grid[j]:
                continue
            u, v = point(j)
            c = g + abs(u - x) + abs(v - y) + bend * (orientation != axis)
            if c >= cost.get((j, axis), best):
                continue
            cost[j, axis] = c
            parent[j, axis] = (k, orientation)
            h = max(lx - u, 0, u - rx) + max(ty - v, 0, v - by)
            heappush(queue, (c + h, c, j, axis))
    if not final:
        return None
    path = []
    while final:
        path.append(point(final[0]))
        final = parent[final]
    return path[::-1]


def _path(page, edge, nodes, panels, fixed, canvas, gap, divisions, *, separate=False):
    source, target = nodes[edge.source], nodes[edge.target]
    width, height = canvas
    gap += edge.width / 2
    objects = list(routing.obstacles(page, edge, nodes, panels))
    boxes = [_box(n, gap) for n in objects]
    walls = []
    for other, points in fixed:
        if (edge.arrow or other.arrow) and (
            separate or {edge.source, edge.target}.isdisjoint((other.source, other.target))
        ):
            walls.extend(_walls(points, gap + other.width / 2))
    tip = edge.width * {"sm": 2, "med": 3, "lg": 4}[edge.head_size] if edge.arrow else 0
    barriers = boxes + walls
    starts = dict(
        _pads(
            source,
            max(gap + 0.2, tip if edge.reverse else 0),
            barriers,
            width,
            height,
            edge.start,
            edge.start_at,
        )
    )
    ends = dict(
        _pads(
            target,
            max(gap + 0.2, 0 if edge.reverse else tip),
            barriers,
            width,
            height,
            edge.end,
            edge.end_at,
        )
    )
    if not starts or not ends:
        return None
    terminals = [_box(n, gap) for n in (source, target)]
    boxes += terminals
    required = list(starts) + list(ends)
    step = max(2, width / divisions, height / divisions)
    # Sample constant pitch plus the exact boundaries of obstacles near the endpoints.
    bounds = [
        r
        for r in boxes + walls
        if any(r[0] - 25 < x < r[2] + 25 and r[1] - 25 < y < r[3] + 25 for x, y in required)
    ]
    axes = [
        _axis(side, step, [p[i] for p in required], [(r[i], r[i + 2]) for r in bounds], gap)
        for i, side in enumerate(canvas)
    ]
    if len(axes[0]) * len(axes[1]) > 200000:
        return None
    preferred = ports(source, target, edge)
    path = _search(*axes, boxes + walls, starts, ends, preferred, max(8, edge.width * 6))
    if not path:
        return None
    start, end = starts[path[0]][0], ends[path[-1]][0]
    points = _compact(
        [
            routing._site(source, start, edge.start_at),
            *path,
            routing._site(target, end, edge.end_at),
        ]
    )
    if len(points) > 34 or any(routing.hits(points, n) for n in (source, target, *objects)):
        return None
    return edge.model_copy(
        update={
            "start": start,
            "end": end,
            "turn": False,
            "bend": False,
            "via": None,
            "waypoints": points[1:-1] or None,
        }
    )


def _priority(e, nodes, paths, selected, canvas):
    """Reserve short feedback lanes before buses and long perimeter returns."""
    a, b = paths[e.id][0], paths[e.id][-1]
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    if e.dashed and dx < canvas[0] / 5:
        return (0, e.id in selected, nodes[e.source].x)
    if not e.dashed and max(dx, dy) > max(canvas) / 8:
        return (1, False, a[1])
    if e.dashed:
        return (2, False, dx + dy)
    return (3, False, 0)


def _cost(edges, nodes, page):
    points = [routing.route(page, e, nodes) for e in edges]
    return sum(sum(dist(a, b) for a, b in pairwise(path)) + 10 * (len(path) - 2) for path in points)


def _polish(page, canvas, nodes, panels, result):
    """Shorten detours once all routes are known. Prefer a free port over stacked arrows."""
    current = {e.id: result.get(e.id, e) for e in page.edges}
    routes = {k: routing.route(page, e, nodes) for k, e in current.items()}
    for key in sorted(result, key=lambda k: -_cost([current[k]], nodes, page)):
        edge = current[key]
        path = routes[key]
        ends = {path[0], path[-1]}
        shared = any(ends.intersection((p[0], p[-1])) for k, p in routes.items() if k != key)
        before = _cost([edge], nodes, page)
        if not shared and before < 1.5 * dist(path[0], path[-1]) + 35:
            continue
        fixed = [(e, routes[k]) for k, e in current.items() if k != key]
        choice = _path(page, edge, nodes, panels, fixed, canvas, 0.2, 320, separate=True)
        # Preserve the white space around a clear route for marginal length savings.
        if choice and not shared and _cost([choice], nodes, page) > 0.94 * before:
            continue
        if choice and _cost([choice], nodes, page) < before + (50 if shared else 0):
            result[key] = current[key] = choice
            routes[key] = routing.route(page, choice, nodes)


def solve(page, canvas, selected):
    """Release contested tracks, negotiate their order, and keep only checked improvements."""
    from .review import connections

    nodes = endpoints(page)
    panels = routing.panels(page)
    if not selected or len(selected) > 60 or len(page.nodes) > 800 or len(page.edges) > 300:
        return {}
    paths = {e.id: routing.route(page, e, nodes) for e in page.edges}
    terminals = {n for e in page.edges if e.id in selected for n in (e.source, e.target)}
    feedback = any(e.dashed and e.id in selected for e in page.edges)
    # Unrelated previous detours can enclose a needed site. Include their wires
    # if the original chord cuts a terminal, or they share the feedback band.
    active = []
    frozen = []
    for e in page.edges:
        path = paths[e.id]
        if (
            e.id in selected
            or (feedback and e.dashed)
            or (
                len(path) > 2
                and any(
                    routing.hits((path[0], path[-1]), nodes[key])
                    for key in sorted(terminals - {e.source, e.target})
                )
            )
        ):
            active.append(e)
        else:
            frozen.append((e, path))
    if len(active) > 60:
        return {}

    def rank(candidate):
        view = page.model_copy(update={"edges": [candidate.get(e.id, e) for e in page.edges]})
        routes = {e.id: routing.route(view, e, nodes) for e in view.edges}
        problems = list(connections(view, nodes, routes))
        return (
            sum(i["code"] == "connector_through_text" for i in problems),
            len(problems),
            _cost(view.edges, nodes, view),
        )

    best = {}
    score = rank(best)
    active.sort(key=lambda e: _priority(e, nodes, paths, selected, canvas))
    primary = active.copy()
    for attempt, divisions in enumerate((256, 320, 192, 256)):
        if attempt == 2:
            active = primary
        failed = []
        fixed = frozen.copy()
        result = {}
        for i, e in enumerate(active):
            # Following the nearest wall can seal an otherwise usable parallel
            # lane. On retries leave room for a neighbour along each corner.
            reserve = len(active) == 1 or (attempt in (1, 3) and i + 1 < len(active))
            choice = None
            if reserve:
                choice = _path(
                    page, e, nodes, panels, fixed, canvas, max(4, 3 * e.width), divisions
                )
            if choice is None:
                choice = _path(page, e, nodes, panels, fixed, canvas, 0.85, divisions)
            if choice is None:
                choice = _path(page, e, nodes, panels, fixed, canvas, 0.12, divisions)
            if choice is None:
                failed.append(e)
            else:
                result[e.id] = choice
                fixed.append((choice, routing.route(page, choice, nodes)))
        candidate = rank(result)
        if candidate[:2] < score[:2] or (best and candidate < score):
            best, score = result, candidate
        if score[1] == 0:
            break
        active = failed + [e for e in active if e.id in result]
    if best:
        polished = best.copy()
        _polish(page, canvas, nodes, panels, polished)
        if rank(polished)[:2] <= score[:2]:
            return polished
    return best


def stabilize(page, edge, nodes):
    """Keep automatic repairs on their measured path after opening in an editor."""
    if edge.waypoints or not (edge.via or edge.bend or edge.turn):
        return edge
    points = _compact(routing.route(page, edge, nodes))
    return edge.model_copy(
        update={"bend": False, "turn": False, "via": None, "waypoints": points[1:-1] or None}
    )
