"""Represent independent crossing wires with a small physical break on one shaft.

The two visible sections bind to opposite sides of an empty native rectangle.
The passing wire never binds to this rectangle. No filled patch hides any ink.
"""

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from math import dist
from types import SimpleNamespace

from . import routing
from .model import Node, endpoints, ports


@dataclass(frozen=True)
class Gap:
    leg: int
    before: tuple[float, float]
    after: tuple[float, float]
    other: str

    @property
    def center(self):
        return tuple((a + b) / 2 for a, b in zip(self.before, self.after))

    def anchor(self):
        x, y = self.before
        u, v = self.after
        if y == v:
            sites = ("left", "right") if u > x else ("right", "left")
            return (min(x, u), y - 0.01, abs(x - u), 0.02), *sites
        sites = ("top", "bottom") if v > y else ("bottom", "top")
        return (x - 0.01, min(y, v), 0.02, abs(y - v)), *sites


def _reserve(edge, index, last, *, start):
    tip = edge.arrow and (
        (edge.reverse and start and index == 0)
        or (not edge.reverse and not start and index == last)
    )
    return max(1.0, edge.width * ({"sm": 2, "med": 3, "lg": 4}[edge.head_size] if tip else 1))


def _gaps(edge, over, path, passing):
    """Reserve both ends of the stroke, every arrowhead, and the other line's width."""
    if edge.bend or over.bend or edge.turn or over.turn or edge.via or over.via:
        return
    for i, (a, b) in enumerate(pairwise(path)):
        axis = int(abs(a[1] - b[1]) > abs(a[0] - b[0]))
        across = 1 - axis
        for j, (c, d) in enumerate(pairwise(passing)):
            hit = routing.crossing(a, b, c, d)
            if hit is None:
                continue
            # Opposed rectangle sites are axis-aligned. Very slight raster skew
            # is harmless, but a diagonal or crowded tip needs a real detour.
            if abs(b[across] - a[across]) > 0.035 * abs(b[axis] - a[axis]) or abs(
                d[axis] - c[axis]
            ) > 0.35 * abs(d[across] - c[across]):
                continue
            radius = max(2.6, 1.1 + over.width * 0.6 + edge.width * 0.65)
            if (
                dist(a, hit) < radius + _reserve(edge, i, len(path) - 2, start=True)
                or dist(b, hit) < radius + _reserve(edge, i, len(path) - 2, start=False)
                or dist(c, hit) < edge.width / 2 + _reserve(over, j, len(passing) - 2, start=True)
                or dist(d, hit) < edge.width / 2 + _reserve(over, j, len(passing) - 2, start=False)
            ):
                continue
            sign = 1 if a[axis] < b[axis] else -1
            before = list(hit)
            after = list(hit)
            before[axis] -= sign * radius
            after[axis] += sign * radius
            yield Gap(i, tuple(before), tuple(after), over.id)


def _clear(gap, gaps, width):
    return all(
        gap.leg != old.leg
        or dist(gap.center, old.center)
        >= (dist(gap.before, gap.after) + dist(old.before, old.after)) / 2 + max(1, width)
        for old in gaps
    )


def _isolated(gap, edge, paths, edges):
    """Do not turn a crowded bundle into an apparent two-wire crossing."""
    (x, y, w, h), *_ = gap.anchor()
    opening = SimpleNamespace(x=x, y=y, w=w, h=h)
    return not any(
        routing.hits(path, opening, margin=(edge.width + edges[key].width) / 2)
        for key, path in paths.items()
        if key not in (edge.id, gap.other)
    )


def plan(page, paths):
    """Compute only feasible gaps. A stale request never removes a crossing finding."""
    edges = {e.id: e for e in page.edges}
    result = defaultdict(list)
    for edge in page.edges:
        for key in edge.gap_at:
            if key not in edges:
                continue
            for gap in _gaps(edge, edges[key], paths[edge.id], paths[key]):
                group = result[edge.id]
                if (
                    len(group) < 32
                    and _clear(gap, group, edge.width)
                    and _isolated(gap, edge, paths, edges)
                ):
                    group.append(gap)
    for key, group in result.items():
        group.sort(key=lambda g: (g.leg, dist(paths[key][g.leg], g.before)))
    return result


def visible(points, gaps):
    """Yield the continuous strokes a renderer actually draws."""
    start = points[0]
    i = 0
    for leg, b in enumerate(points[1:]):
        while i < len(gaps) and gaps[i].leg == leg:
            yield start, gaps[i].before
            start = gaps[i].after
            i += 1
        yield start, b
        start = b


def repair(page, findings, nodes):
    """Preserve measured corridors where a source inventory identifies distinct routes."""
    if not page.review or not page.review.reference:
        return []
    edges = {e.id: e for e in page.edges}
    paths = {k: routing.route(page, e, nodes) for k, e in edges.items()}
    expected = page.review

    def checked(e):
        if e.arrow:
            actual = (e.target, e.source) if e.reverse else (e.source, e.target)
            return e.id in expected.arrows and expected.arrow_sites(e.id) == actual
        return set(expected.links.get(e.id, ())) == {e.source, e.target}

    assigned = plan(page, paths)
    changes = []
    for item in findings:
        if item["code"] != "connector_crossing":
            continue
        a, b = (edges[k] for k in item["objects"])
        if not checked(a) or not checked(b):
            continue
        if not (a.dashed or b.dashed or a.waypoints or b.waypoints):
            continue
        if b.id in a.gap_at or a.id in b.gap_at:
            continue
        # Keep the solid path continuous. Prefer the less crowded segment if tied.
        options = []
        for e, over in ((a, b), (b, a)):
            slots = list(_gaps(e, over, paths[e.id], paths[over.id]))
            if not slots or len(assigned[e.id]) + len(slots) > 32 or len(e.gap_at) >= 32:
                continue
            if not all(
                _clear(g, assigned[e.id] + slots[:i], e.width) and _isolated(g, e, paths, edges)
                for i, g in enumerate(slots)
            ):
                continue
            space = min(
                min(dist(paths[e.id][g.leg], g.before), dist(g.after, paths[e.id][g.leg + 1]))
                for g in slots
            )
            options.append((not e.dashed, -space, e.id, over.id, slots))
        if options:
            _, _, key, other, slots = min(options)
            edges[key].gap_at.append(other)
            assigned[key].extend(slots)
            changes.append(("separate_crossing", key))
    return changes


def expand(page):
    """Share the same native breakdown for both document backends."""
    if not any(e.gap_at for e in page.edges):
        return page
    nodes = endpoints(page)
    paths = {e.id: routing.route(page, e, nodes) for e in page.edges}
    gaps = plan(page, paths)
    out = list(page.nodes)
    wires = []
    for e in page.edges:
        if not gaps.get(e.id):
            wires.append(e)
            continue
        path = paths[e.id]
        start, end = ports(nodes[e.source], nodes[e.target], e)
        stops = []
        for i, point in enumerate(path[1:]):
            for gap in gaps[e.id]:
                if gap.leg == i:
                    stops.append(("jump", *gap.anchor()))
            if i < len(path) - 2:
                stops.append(("joint", (point[0] - 0.01, point[1], 0.02, 0.02), "top", "top"))
        previous = e.source
        for j, (kind, (x, y, w, h), arrive, depart) in enumerate(stops):
            key = f"{kind}:{j}:{e.id}"
            # Colon-delimited internal IDs cannot collide with user IDs.
            anchor = Node(id=e.id, kind="rect", x=x, y=y, w=w, h=h)
            out.append(anchor.model_copy(update={"id": key}))
            wires.append(
                e.model_copy(
                    update={
                        "id": f"leg:{j}:{e.id}",
                        "waypoints": None,
                        "source": previous,
                        "target": key,
                        "start": start,
                        "end": arrive,
                        "start_at": e.start_at if j == 0 else None,
                        "end_at": None,
                        "gap_at": [],
                        "arrow": j == 0 and e.arrow and e.reverse,
                    }
                )
            )
            previous, start = key, depart
        wires.append(
            e.model_copy(
                update={
                    "source": previous,
                    "start": start,
                    "end": end,
                    "start_at": None,
                    "waypoints": None,
                    "arrow": e.arrow and not e.reverse,
                    "gap_at": [],
                }
            )
        )
    if len(out) > 10000 or len(wires) > 20000:
        raise ValueError("Too many connector sections. Split the page into smaller diagrams.")
    return page.model_copy(update={"nodes": out, "edges": wires})
