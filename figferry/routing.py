"""Geometry and obstacle-aware repairs for native, two-terminal connectors."""

from __future__ import annotations

from itertools import islice, pairwise
from math import cos, dist, hypot, radians, sin

from .model import SITES, Edge, Page, endpoints, ports, site_ratio

Point = tuple[float, float]


def _site(node, port, at=None):
    x, y = site_ratio(port, at)
    return node.x + node.w * x, node.y + node.h * y


def route(page: Page, edge: Edge, nodes=None) -> list[Point]:
    """Trace the nominal route, in points, from source to target regardless of arrow end."""
    if nodes is None:
        nodes = endpoints(page)
    source, target = nodes[edge.source], nodes[edge.target]
    start, end = ports(source, target, edge)
    a, b = _site(source, start, edge.start_at), _site(target, end, edge.end_at)
    if edge.waypoints:
        return [a, *edge.waypoints, b]
    if edge.via:
        return [a, (edge.via[0], a[1]), edge.via, (b[0], edge.via[1]), b]
    if edge.turn:
        return [a, (b[0], a[1]), b]
    if edge.bend:
        # Host-routed elbows can change after editing. Explicit waypoints are preferable.
        if start in ("top", "bottom"):
            y = (a[1] + b[1]) / 2
            return [a, (a[0], y), (b[0], y), b]
        x = (a[0] + b[0]) / 2
        return [a, (x, a[1]), (x, b[1]), b]
    return [a, b]


# Adapted from Scientific Illustrator's segmentIntersectsRect and strictSegmentCrossing.
# See THIRD_PARTY.md. Use open rectangles so grazing a border is not a penetration.
def hits(points, node, margin=0.0) -> bool:
    """Test a polyline against a rectangle. Positive margins expand, negative ones inset."""
    if min(node.w, node.h) <= -2 * margin:
        margin = 0
    left, right = node.x - margin, node.x + node.w + margin
    top, bottom = node.y - margin, node.y + node.h + margin
    if angle := getattr(node, "rotation", 0):
        cx, cy = node.x + node.w / 2, node.y + node.h / 2
        c, s = cos(radians(angle)), sin(radians(angle))
        points = [
            (cx + (x - cx) * c + (y - cy) * s, cy - (x - cx) * s + (y - cy) * c) for x, y in points
        ]
    for (x, y), (u, v) in pairwise(points):
        if (
            (x <= left and u <= left)
            or (x >= right and u >= right)
            or (y <= top and v <= top)
            or (y >= bottom and v >= bottom)
        ):
            continue
        if (left < x < right and top < y < bottom) or (left < u < right and top < v < bottom):
            return True
        # Clip the segment's parametric interval against the four sides.
        dx, dy = u - x, v - y
        lower, upper = 0.0, 1.0
        for p, q in ((-dx, x - left), (dx, right - x), (-dy, y - top), (dy, bottom - y)):
            if abs(p) < 1e-9:
                if q <= 0:
                    break
            elif p < 0:
                lower = max(lower, q / p)
            else:
                upper = min(upper, q / p)
            if lower >= upper:
                break
        else:
            if upper - lower > 1e-6:
                return True
    return False


def crossing(a: Point, b: Point, c: Point, d: Point, clearance=1.5) -> Point | None:
    """Return a proper crossing, excluding parallel segments and near-endpoint contacts."""
    ax, ay = b[0] - a[0], b[1] - a[1]
    bx, by = d[0] - c[0], d[1] - c[1]
    denom = ax * by - ay * bx
    if abs(denom) < 1e-9:
        return None
    cx, cy = c[0] - a[0], c[1] - a[1]
    t = (cx * by - cy * bx) / denom
    u = (cx * ay - cy * ax) / denom
    if not (1e-6 < t < 1 - 1e-6 and 1e-6 < u < 1 - 1e-6):
        return None
    if min(min(t, 1 - t) * hypot(ax, ay), min(u, 1 - u) * hypot(bx, by)) <= clearance:
        return None
    return a[0] + t * ax, a[1] + t * ay


def _contains(outer, inner):
    return (
        outer.x <= inner.x
        and outer.y <= inner.y
        and outer.x + outer.w >= inner.x + inner.w
        and outer.y + outer.h >= inner.y + inner.h
    )


def panels(page: Page) -> set[str]:
    """Find unlabeled backdrops enclosing multiple labels, once per reviewed page."""
    labels = [n for n in page.nodes if n.text]
    result = set()
    for n in page.nodes:
        if n.kind in ("rect", "round") and not n.text and not n.group:
            enclosed = (item for item in labels if _contains(n, item))
            if next(enclosed, None) and next(enclosed, None):
                result.add(n.id)
    return result


def obstacles(page: Page, edge: Edge, nodes=None, panel_ids=None):
    """Yield unrelated objects, excluding endpoints, panel backdrops and decorative strokes."""
    if nodes is None:
        nodes = endpoints(page)
    if panel_ids is None:
        panel_ids = panels(page)
    terminals = {edge.source, edge.target}
    for n in page.nodes:
        if n.id in terminals or n.group in terminals or n.id in panel_ids:
            continue
        if n.kind == "path" and not n.fill:
            continue
        if (
            n.kind in ("rect", "round")
            and not n.text
            and not n.group
            and any(_contains(n, nodes[key]) for key in terminals)
        ):
            continue
        yield n


def _outward(port, at, toward):
    """Avoid glancing entry, backtracking through terminals and zero-length legs."""
    x, y = SITES[port]
    dx, dy = toward[0] - at[0], toward[1] - at[1]
    return dx * (2 * x - 1) + dy * (2 * y - 1) > 0.35 * hypot(dx, dy)


def _lanes(source, target, blockers, width, height, gap, via):
    # The four-segment native shape starts horizontally and ends vertically.
    # Generate lanes beside the terminals and each obstruction, not a pixel grid.
    x1, x2 = source.x - gap, source.x + source.w + gap
    y1, y2 = target.y - gap, target.y + target.h + gap
    xs = {x1, x2, (x1 + target.x) / 2, (x2 + target.x + target.w) / 2}
    ys = {y1, y2, (y1 + source.y) / 2, (y2 + source.y + source.h) / 2}
    if via:
        xs.add(via[0])
        ys.add(via[1])
    for n in blockers:
        xs.update((n.x - gap, n.x + n.w + gap))
        ys.update((n.y - gap, n.y + n.h + gap))
    # Bound the search even if many objects overlap a bad draft connector.
    xs = sorted(x for x in xs if gap <= x <= width - gap and (x <= x1 or x >= x2))
    ys = sorted(y for y in ys if gap <= y <= height - gap and (y <= y1 or y >= y2))
    xs.sort(key=lambda x: abs(x - via[0]) if via else min(abs(x - x1), abs(x - x2)))
    ys.sort(key=lambda y: abs(y - via[1]) if via else min(abs(y - y1), abs(y - y2)))
    for x in xs[:16]:
        for y in ys[:16]:
            yield "left" if x <= x1 else "right", "top" if y <= y1 else "bottom", (x, y)


def _simple():
    for start in SITES:
        for end in SITES:
            yield start, end, {}
            if start in ("left", "right") and end in ("top", "bottom"):
                yield start, end, {"turn": True}
            if start != end and (start in ("left", "right")) == (end in ("left", "right")):
                yield start, end, {"bend": True}


def _span(rectangles, at, position, limit):
    low, high = 0.0, limit
    for x1, x2, y1, y2 in rectangles:
        if not y1 < position < y2:
            continue
        if at <= x1:
            high = min(high, x1)
        elif at >= x2:
            low = max(low, x2)
        else:
            return 1, 0
    return low, high


def _channels(source, target, objects, blocked, occupied, width, height, margin):
    """Search for narrow native detours by intersecting free horizontal and vertical lanes."""
    sx, sy = _site(source, "right")
    tx, ty = _site(target, "bottom")
    fixed = [
        (n.x - margin, n.x + n.w + margin, n.y - margin, n.y + n.h + margin)
        for n in objects
        if n.id not in blocked and not n.rotation
    ]
    previous = [n for n in objects if n.id in blocked]
    turned = [(y1, y2, x1, x2) for x1, x2, y1, y2 in fixed]
    xmin, xmax = _span(fixed, source.x + source.w / 2, sy, width)
    ymin, ymax = _span(turned, target.y + target.h / 2, tx, height)
    if xmin >= xmax or ymin >= ymax:
        return
    cuts = {xmin, xmax}
    for axis, pos, _, _, delta in occupied:
        if axis == 0:
            cuts.update(v for v in (pos - delta, pos + delta) if xmin < v < xmax)
    for n in (source, *objects):
        for value in (n.x - margin, n.x + n.w + margin):
            if xmin < value < xmax:
                cuts.add(value)
    xs = [
        (a + b) / 2
        for a, b in pairwise(sorted(cuts))
        if b - a > 0.01 and (b <= source.x - margin or a >= sx + margin)
    ]
    xs.sort(key=lambda x: min(abs(x - source.x), abs(x - sx)))
    # Bound work in dense drawings. Rotated obstacles are tested in local coordinates later.
    for x in xs[:24]:
        if abs(x - tx) < margin:
            continue
        low, high = _span(turned, sy, x, height)
        low, high = max(low, ymin), min(high, ymax)
        if high <= low:
            continue
        # Each interval between successive obstruction bands can fit one horizontal run.
        spans = [(y1, y2) for x1, x2, y1, y2 in fixed if x1 < max(x, tx) and x2 > min(x, tx)]
        # Split at old collisions rather than excluding them. The remaining
        # clearances may permit bypassing some but not all of these objects.
        for n in previous:
            if n.x - margin < max(x, tx) and n.x + n.w + margin > min(x, tx):
                spans.extend((y, y) for y in (n.y - margin, n.y + n.h + margin))
        spans.extend(
            (pos - delta, pos + delta)
            for axis, pos, start, end, delta in occupied
            if axis == 1 and start < max(x, tx) and end > min(x, tx)
        )
        spans.append((target.y - margin, ty + margin))
        for y1, y2 in sorted(spans) + [(high, high)]:
            if y1 > low:
                y = (low + min(high, y1)) / 2
                if (
                    abs(sy - y) >= margin
                    and margin <= y <= height - margin
                    and margin <= x <= width - margin
                ):
                    yield (
                        "left" if x < source.x else "right",
                        "top" if y < target.y else "bottom",
                        (x, y),
                    )
            low = max(low, y2)
            if low >= high:
                break


def _choices(source, target, lanes, minimum):
    yield from _simple()
    for start, end, point in lanes:
        a, b = _site(source, start), _site(target, end)
        if min(abs(a[0] - b[0]), abs(a[1] - b[1])) < 0.01:
            continue  # DrawingML guide calculations divide by both spans.
        if abs(point[0] - b[0]) >= minimum and abs(point[1] - a[1]) >= minimum:
            yield start, end, {"via": point}


def straight_runs(points):
    """Represent horizontal and vertical runs by their axis, offset and extent."""
    for a, b in pairwise(points):
        for axis in (0, 1):
            if a[axis] == b[axis]:
                start, end = sorted((a[1 - axis], b[1 - axis]))
                if start != end:
                    yield axis, a[axis], start, end


def shared_lane(first, second, separation):
    """Find an interior run where parallel strokes obscure each other."""
    for axis, offset, start, end in first:
        for other, pos, lo, hi in second:
            if axis != other or abs(offset - pos) >= separation:
                continue
            low, high = max(start, lo), min(end, hi)
            if high - low > separation:
                center = ((offset + pos) / 2, (low + high) / 2)
                return center if axis == 0 else center[::-1]
    return None


def around_label(points, label, gap, canvas):
    """Bypass a label on a single near-axis leg without replacing the rest of a bus."""
    if len(points) > 30 or label.rotation:
        return
    for i, (a, b) in enumerate(pairwise(points)):
        axis = int(abs(b[1] - a[1]) > abs(b[0] - a[0]))
        cross = 1 - axis
        if abs(b[cross] - a[cross]) > gap or not hits([a, b], label):
            continue
        lo = (label.x - gap, label.y - gap)
        hi = (label.x + label.w + gap, label.y + label.h + gap)
        start, end = sorted((a[axis], b[axis]))
        if not start + gap < lo[axis] < hi[axis] < end - gap:
            continue
        entry, exit_ = (lo[axis], hi[axis]) if a[axis] < b[axis] else (hi[axis], lo[axis])
        for lane in sorted((lo[cross], hi[cross]), key=lambda v: abs(a[cross] - v)):
            if not 0 < lane < canvas[cross]:
                continue
            bypass = [(entry, a[cross]), (entry, lane), (exit_, lane), (exit_, b[cross])]
            if axis:
                bypass = [(y, x) for x, y in bypass]
            yield [*points[: i + 1], *bypass, *points[i + 1 :]]


def detour(
    page: Page, edge: Edge, width: float, height: float, *, rejected=(), local_only=False
) -> Edge | None:
    """Improve a native route without changing logical terminals, arrow end or styling."""
    nodes = endpoints(page)
    source, target = nodes[edge.source], nodes[edge.target]
    original = route(page, edge, nodes)
    others = [
        (e, route(page, e, nodes))
        for e in page.edges
        if (edge.arrow or e.arrow) and {e.source, e.target}.isdisjoint((edge.source, edge.target))
    ]

    runs = {e.id: list(straight_runs(path)) for e, path in others}

    def crosses(points):
        legs = list(straight_runs(points))
        for e, other in others:
            if any(
                crossing(a, b, c, d) is not None
                for a, b in pairwise(points)
                for c, d in pairwise(other)
            ) or shared_lane(legs, runs[e.id], (edge.width + e.width) / 2):
                yield e

    objects = list(obstacles(page, edge, nodes))
    blocked = [n for n in objects if hits(original, n)]
    crossed = list(crosses(original))
    if (
        not rejected
        and not blocked
        and not crossed
        and not any(hits(original, n) for n in (source, target))
    ):
        return None

    occupied = [(*run, (e.width + edge.width) / 2) for e, _ in others for run in runs[e.id]]

    gap = max(5.0, 2 * edge.width + 1.5)
    old_start, old_end = ports(source, target, edge)
    base = edge.model_dump(exclude={"bend", "turn", "via", "waypoints", "start", "end"})
    guides = [*blocked, *(nodes[key] for e in crossed for key in (e.source, e.target))]
    old_hits = {n.id for n in blocked if hits(original, n, -min(0.75, n.w / 4, n.h / 4))}
    old_crossings = {e.id for e in crossed}
    old_count = len(old_hits) + len(old_crossings)
    tip_length = edge.width * {"sm": 2, "med": 3, "lg": 4}[edge.head_size]
    if local_only:
        for n in blocked:
            if not (n.text or n.cells):
                continue
            for points in around_label(original, n, 1.5 + edge.width, (width, height)):
                if (
                    points in rejected
                    or hits(points, n)
                    or any(hits(points, item) for item in (source, target))
                ):
                    continue
                if edge.arrow and dist(*(points[:2] if edge.reverse else points[-2:])) < tip_length:
                    continue
                if any(hits(points, item) for item in objects if item.id not in old_hits):
                    continue
                if any(e.id not in old_crossings for e in crosses(points)):
                    continue
                return Edge(**base, start=old_start, end=old_end, waypoints=points[1:-1])
        return None
    for fallback in (False, True):
        if fallback:
            if not old_count:
                break
            # A narrow channel can remove a text collision even if a different
            # defect remains. Do not authorize publication here: review again.
            clearance = edge.width / 2 + 0.25
            lanes = islice(
                _channels(source, target, objects, old_hits, occupied, width, height, clearance),
                128,
            )
        else:
            clearance = edge.width / 2 + 1.5
            lanes = _lanes(source, target, guides, width, height, gap, edge.via)
        best, score = None, (float("inf"),)
        minimum = clearance if fallback else gap
        for start, end, shape in _choices(source, target, lanes, minimum):
            if (edge.start_at is not None and start != old_start) or (
                edge.end_at is not None and end != old_end
            ):
                continue
            candidate = Edge(**base, start=start, end=end, **shape)
            points = route(page, candidate, nodes)
            if points in rejected:
                continue
            if not _outward(start, points[0], points[1]) or not _outward(
                end, points[-1], points[-2]
            ):
                continue
            if hits(points, source) or hits(points, target):
                continue
            tip = points[:2] if edge.reverse else points[-2:]
            if edge.arrow and dist(*tip) < tip_length:
                continue
            # Keep explicit attachment sites and return lanes before optimizing length.
            changed = int(edge.start is not None and start != edge.start)
            changed += int(edge.end is not None and end != edge.end)
            displacement = 0
            if edge.via:
                displacement = dist(edge.via, candidate.via) if candidate.via else float("inf")
            length = sum(dist(a, b) for a, b in pairwise(points))
            length += gap * ((start != old_start) + (end != old_end) + len(points) - 2)
            cost = (changed, displacement, length)
            if not fallback:
                if (
                    cost >= score
                    or any(hits(points, n, clearance) for n in objects)
                    or any(crosses(points))
                ):
                    continue
            else:
                if any(n.id not in old_hits and hits(points, n, clearance) for n in objects):
                    continue
                remaining = [n for n in blocked if hits(points, n, clearance)]
                crossings = {e.id for e in crosses(points)}
                if len(remaining) + len(crossings) >= old_count:
                    continue
                labels = sum(bool(n.text or n.cells) for n in remaining)
                cost = (
                    labels,
                    len(remaining),
                    len(crossings - old_crossings),
                    len(crossings),
                    *cost,
                )
            if cost < score:
                best, score = candidate, cost
        if best:
            return best
    return None
