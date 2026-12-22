"""Infer candidate junctions and stroke chains without inventing semantic connections."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from math import dist

from .measure import _hex, _panels, _segments


@dataclass(frozen=True)
class Run:
    vertical: bool
    axis: float
    lo: float
    hi: float
    weight: float
    color: str
    dashed: bool
    family: int

    def point(self, v):
        return (self.axis, v) if self.vertical else (v, self.axis)


def _runs(ink, rgb, unit, family, rectangles):
    import cv2 as cv
    import numpy as np

    length = max(16, round(unit * (0.9 if family else 1.22))) | 1
    gap = max(5, min(13, round(unit * (0.48 if family else 0.38)))) | 1
    # The last branch from a bus to its arrowhead can be very short.
    short = min(length, max(11, round(unit * 0.7)) | 1)
    for vertical in (False, True):
        a = ink.T.copy() if vertical else ink
        joined = cv.morphologyEx(a, cv.MORPH_CLOSE, np.ones((1, gap), np.uint8))
        candidates = []
        for size in dict.fromkeys((length, short)):
            opened = cv.morphologyEx(joined, cv.MORPH_OPEN, np.ones((1, size), np.uint8))
            _, _, stats, _ = cv.connectedComponentsWithStats(opened, 8)
            rows = stats[1:] if size == length else stats[1:][stats[1:, 2] < length]
            order = np.argsort(-rows[:, 2], kind="stable")[: (1400 if size == length else 400)]
            for x, y, w, h, _ in rows[order].tolist():
                if h > max(6, unit * 2.5):
                    continue
                # At high resolution the opening keeps part of the arrowhead or
                # the junction dot. Estimate width from rows spanning the shaft.
                if h > 3 and w > 2 * size:
                    cover = (opened[y : y + h, x : x + w] > 0).sum(1)
                    core = np.flatnonzero(cover >= w * 0.7)
                    if len(core) and core[-1] - core[0] + 1 == len(core):
                        y += int(core[0])
                        h = len(core)
                candidates.append((x, y, w, h))
        for x, y, w, h in candidates:
            if h > max(4, unit * 0.5) or w < short:
                continue
            middle = y + (h - 1) / 2
            if any(
                abs(middle - t) < max(1.7, h)
                and x >= start - max(3, h)
                and x + w - 1 <= end + max(3, h)
                and w >= 0.5 * (end - start)
                for t, start, end in rectangles[vertical]
            ):
                continue
            band = a[y : y + h, x : x + w]
            profile = band.max(0) > 0
            if profile.mean() < 0.36:
                continue
            # Adjacent dashed rails can look like hundreds of perpendicular
            # links after closing gaps. Require longitudinal ink in the raw run.
            if profile.mean() < 0.75:
                steps = np.diff(np.r_[0, profile, 0])
                spans = np.where(steps == -1)[0] - np.where(steps == 1)[0]
                if max(spans) < 3 or (w < 1.6 * unit and profile.mean() < 0.59):
                    continue
            # Avoid confusing short, busy rows of glyphs with dotted wires.
            pad = max(2, round(unit * 0.24))
            above = a[max(0, y - pad) : y, x : x + w]
            below = a[y + h : y + h + pad, x : x + w]
            trim = min(round(unit * 0.4), w // 4)
            density = [(s[:, trim : w - trim] > 0).mean() if s.size else 0 for s in (above, below)]
            if (w < 3 * unit and max(density) > 0.4) or (
                not family
                and w < 8 * unit
                and (
                    (min(density) > 0.13 and sum(density) > 0.4) or (h >= 3 and max(density) > 0.32)
                )
            ):
                continue
            pixels = (
                rgb[x : x + w, y : y + h][band.T > 0]
                if vertical
                else rgb[y : y + h, x : x + w][band > 0]
            )
            color = _hex(np.median(pixels, axis=0))
            run = Run(vertical, middle, x, x + w - 1, h, color, bool(profile.mean() < 0.86), family)
            if w >= length or any(_arrow(ink, run, start, unit) for start in (False, True)):
                yield run


def _solid_dot(mask, x, y, weight):
    """A plus-shaped crossing has clear diagonal quadrants. A filled dot does not."""
    import numpy as np

    x, y = round(x), round(y)
    d = max(2, round(weight / 2 + 1.1))
    if min(x, y) < d or x + d >= mask.shape[1] or y + d >= mask.shape[0]:
        return False
    return all(mask[y + j, x + i] > 0 for i in (-d, d) for j in (-d, d)) and bool(
        np.mean(mask[y - d : y + d + 1, x - d : x + d + 1] > 0) > 0.85
    )


def _arrow(mask, run, start, unit):
    """Look for a symmetric taper near the tip, beyond the shaft width."""
    import numpy as np

    x = round(run.lo if start else run.hi)
    step = 1 if start else -1
    y = round(run.axis)
    a = mask.T if run.vertical else mask
    n = min(max(16, round(unit * 1.3), round(run.weight * 8)), round((run.hi - run.lo) * 0.65), 96)
    r = min(max(4, round(n * 0.55)), y, a.shape[0] - y - 1)
    if n < 5 or r < 3:
        return False
    xs = x + step * np.arange(n)
    columns = a[y - r : y + r + 1, xs] > 0
    upper = np.cumprod(columns[r - 1 :: -1], axis=0).sum(axis=0)
    lower = np.cumprod(columns[r + 1 :], axis=0).sum(axis=0)
    profile = np.minimum(upper, lower)
    limit = max(2, run.weight * 0.68)
    for k in range(2, n - 1):
        if (
            profile[k] < limit
            or profile[k] >= r
            or abs(int(upper[k]) - int(lower[k])) > max(2, run.weight)
        ):
            continue
        if profile[k] - min(profile[:k]) < 1 or max(profile[k - 1], profile[k + 1]) < limit - 1:
            continue
        if min(profile[k + 1 :]) < profile[k] - 0.6 and profile[: k + 1].mean() >= 0.65:
            return True
    return False


def network(runs, mask, unit, transform):
    """Join endpoint contacts. Split interior crossings only when a dot supports it."""
    tolerance = min(8, max(1.6, unit * 0.26))
    points = defaultdict(set)
    crossings = []
    contacts = []
    truncated = False
    splits = 0
    vertical = [(i, r) for i, r in enumerate(runs) if r.vertical]
    for i, h in enumerate(runs):
        if h.vertical:
            continue
        for j, v in vertical:
            x, y = v.axis, h.axis
            if not (
                h.lo - tolerance <= x <= h.hi + tolerance
                and v.lo - tolerance <= y <= v.hi + tolerance
            ):
                continue
            near_x = min(abs(x - h.lo), abs(x - h.hi)) <= tolerance
            near_y = min(abs(y - v.lo), abs(y - v.hi)) <= tolerance
            if h.family != v.family or (
                not near_x and not near_y and not _solid_dot(mask, x, y, max(h.weight, v.weight))
            ):
                if not near_x and not near_y:
                    if len(crossings) < 200:
                        crossings.append(transform((x, y)))
                    else:
                        truncated = True
                continue
            if splits >= 2500:
                truncated = True
                break
            splits += 1
            # One tip cannot snap to two nearby, parallel rails. Consider
            # competing contacts in distance order before splitting any run.
            ends = []
            if near_x:
                ends.append((i, min((h.lo, h.hi), key=lambda t: abs(t - x)), x))
            if near_y:
                ends.append((j, min((v.lo, v.hi), key=lambda t: abs(t - y)), y))
            if not ends:
                points[i].add(x)
                points[j].add(y)
                continue
            contacts.append((sum(abs(t - pos) for _, t, pos in ends), i, j, ends))
    snapped = set()
    for _, i, j, ends in sorted(contacts):
        if any((k, t) in snapped for k, t, _ in ends):
            continue
        points[i].add(runs[j].axis)
        points[j].add(runs[i].axis)
        snapped.update((k, t) for k, t, _ in ends)
    adjacency = defaultdict(set)
    pieces = {}
    arrows = set()
    for i, r in enumerate(runs):
        marks = points[i]
        for start, t in ((True, r.lo), (False, r.hi)):
            if not marks or min(abs(t - m) for m in marks) > tolerance:
                marks.add(t)
                if _arrow(mask, r, start, unit):
                    arrows.add((r.family, *r.point(t)))
        for u, v in pairwise(sorted(marks)):
            if v - u < 0.5:
                continue
            a, b = (r.family, *r.point(u)), (r.family, *r.point(v))
            adjacency[a].add(b)
            adjacency[b].add(a)
            pieces[frozenset((a, b))] = r

    def xy(p):
        return transform(p[1:])

    branches = {
        p: f"j{i + 1}" for i, p in enumerate(sorted(k for k, v in adjacency.items() if len(v) >= 3))
    }
    visited = set()
    paths = []
    # Degree-two points are bends. A trunk is walked once, even with many leaves.
    for a in sorted(adjacency):
        if len(adjacency[a]) == 2:
            continue
        for b in sorted(adjacency[a]):
            if frozenset((a, b)) in visited:
                continue
            chain = [a, b]
            section = []
            while True:
                key = frozenset(chain[-2:])
                if key in visited:
                    break
                visited.add(key)
                section.append(pieces[key])
                node = chain[-1]
                if len(adjacency[node]) != 2:
                    break
                chain.append(next(k for k in adjacency[node] if k != chain[-2]))
            end = chain[-1]
            if not section or a == end:
                continue
            main = max(section, key=lambda s: s.hi - s.lo)
            tips = [side for side, p in (("start", a), ("end", end)) if p in arrows]
            if not tips and not (a in branches or end in branches) and main.hi - main.lo < unit * 2:
                continue
            path = {
                "points": [xy(p) for p in chain],
                "tips": tips,
                "color": main.color,
                "width_pixels": main.weight,
                "dashed": main.dashed,
            }
            for label, p in (("start", a), ("end", end)):
                if p in branches:
                    path[label + "_junction"] = branches[p]
            paths.append(path)
    paths.sort(key=lambda p: -sum(dist(a, b) for a, b in pairwise(p["points"])))
    return {
        "junctions": {key: xy(p) for p, key in branches.items()},
        "paths": paths[:1500],
        "crossings": crossings,
        "truncated": truncated or len(paths) > 1500,
    }


def _envelope(item):
    x, y, w, h = item["front"]
    dx, dy = (d * (item.get("layers", 2) - 1) for d in item["offset"])
    return x + min(dx, 0), y + min(dy, 0), w + abs(dx), h + abs(dy)


def _between_solids(frame, envelopes, tolerance):
    """Two parallel links can close a contour with the sides of two other objects."""
    if len(envelopes) < 2 or frame.get("kind") == "ellipse":
        return False
    box = frame["box"]
    for axis in (0, 1):
        cross = 1 - axis
        near, far = box[axis], box[axis] + box[axis + 2]
        begin, end = box[cross], box[cross] + box[cross + 2]
        before = after = False
        for solid in envelopes:
            # Both links terminate strictly within the face. Preserve external
            # borders that surround the solids or align with their corners.
            if (
                begin <= solid[cross] + tolerance
                or end >= solid[cross] + solid[cross + 2] - tolerance
            ):
                continue
            before |= abs(solid[axis] + solid[axis + 2] - near) <= tolerance
            after |= abs(solid[axis] - far) <= tolerance
            if before and after:
                return True
    return False


def _bindings(graph, frames, solids, scale, step, unit, outline_mask):
    """Suggest a native edge only for two unambiguous, spatially supported sites."""
    from .geometry import outline
    from .model import SITES

    boxes = {item["solid"]["id"]: _envelope(item["solid"]) for item in solids}
    groups = list(boxes.values())
    nodes = {}
    outlines = set()
    for i, frame in enumerate(frames, 1):
        box, stroke = (
            outline(outline_mask, frame["box"], unit)
            if frame["kind"] == "rect"
            else (frame["box"], None)
        )
        x, y, w, h = scale(box)
        signature = (x, y, w, h, frame["kind"])
        if signature in outlines:
            continue
        outlines.add(signature)
        if any(
            a - step <= x and b - step <= y and x + w <= a + u + step and y + h <= b + v + step
            for a, b, u, v in groups
        ):
            continue
        key = f"frame{i}"
        boxes[key] = x, y, w, h
        nodes[key] = {
            "id": key,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            **{k: frame[k] for k in ("fill", "stroke", "kind")},
        }

        if stroke:
            nodes[key]["line_width"] = min(50, stroke * step)
    sites = {name: [] for name in SITES}
    for key, (x, y, w, h) in boxes.items():
        for name, (u, v) in SITES.items():
            sites[name].append((key, x + w * u, y + h * v, h if u != 0.5 else w))
    limit = step * max(4, unit * 0.53)

    def terminal(p, q, junction):
        x, y = p
        side = ("right" if q[0] > x else "left") if q[0] != x else ("bottom" if q[1] > y else "top")
        if junction:
            return junction, side, None
        matches = []
        for key, u, v, length in sites[side]:
            gap = abs(x - u) if q[0] != x else abs(y - v)
            off = abs(x - u) if q[0] == x else abs(y - v)
            if gap > limit:
                continue
            # A projected group can host independent ports along the same side.
            # Avoid guessing where the contour turns around a corner.
            if key not in nodes and off <= length * 0.45:
                delta = x - u if q[0] == x else y - v
                at = round(0.5 + delta / length, 6) if off > step else None
                matches.append((gap + min(off, step), key, at))
            elif off <= min(limit, length * 0.22):
                matches.append((gap + off, key, None))
        matches.sort()
        if not matches or (len(matches) > 1 and matches[1][0] < matches[0][0] + step):
            return None
        return matches[0][1], side, matches[0][2]

    bound = set()
    for i, path in enumerate(graph["paths"], 1):
        points = path["points"]
        if len(points) > 34 or len(path["tips"]) > 1:
            continue
        a = terminal(points[0], points[1], path.get("start_junction"))
        b = terminal(points[-1], points[-2], path.get("end_junction"))
        if not a or not b or a[0] == b[0]:
            continue
        edge = {
            "id": f"edge{i}",
            "source": a[0],
            "start": a[1],
            "target": b[0],
            "end": b[1],
            "arrow": bool(path["tips"]),
            "reverse": path["tips"] == ["start"],
            "color": path["color"],
            "dashed": path["dashed"],
            "width": path["width"],
        }
        if a[2] is not None:
            edge["start_at"] = a[2]
        if b[2] is not None:
            edge["end_at"] = b[2]
        if len(points) > 2:
            edge["waypoints"] = points[1:-1]
        path["edge"] = edge
        bound.update([a[0], b[0]])
    graph["nodes"] = [n for key, n in nodes.items() if key in bound]


def trace(rgb, mask, frames, unit, scale, factor):
    import cv2 as cv
    import numpy as np

    from .geometry import layer_colors, outline, projected

    solids = list(projected(rgb, mask, unit))
    outline_mask = mask
    panels = list(_panels(list(_segments(mask, rgb, unit)), unit))[:160]
    envelopes = [_envelope(solid) for solid, _ in solids]
    margin = max(2, min(6, unit * 0.25))
    frames = [f for f in frames if not _between_solids(f, envelopes, margin)]
    panels = [f for f in panels if not _between_solids(f, envelopes, margin)]
    boundaries = {False: [], True: []}
    # Use a larger neighbourhood for solid dots and filled arrowheads.
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    wide = cv.adaptiveThreshold(
        gray, 255, cv.ADAPTIVE_THRESH_MEAN_C, cv.THRESH_BINARY_INV, max(31, int(unit * 2) | 1), 45
    )
    mask = cv.bitwise_or(wide, mask)
    for f in [*frames, *panels]:
        x, y, w, h = f["box"]
        if f.get("kind") == "ellipse":
            cv.ellipse(
                mask,
                (round(x + w / 2), round(y + h / 2)),
                (round(w / 2), round(h / 2)),
                0,
                0,
                360,
                0,
                2,
            )
            continue
        boundaries[False].extend([(y, x, x + w), (y + h, x, x + w)])
        boundaries[True].extend([(x, y, y + h), (x + w, y, y + h)])
    # A stack has many apparent Ts on its outlines. They are not connector branches.
    for x, y, w, h in envelopes:
        cv.rectangle(
            mask,
            (x - 1, y - 1),
            (x + w + 1, y + h + 1),
            0,
            -1,
        )
    # Isolate saturated strokes from nearby neutral lines before bridging dash gaps.
    spread = np.ptp(rgb, axis=2)
    tinted = (spread >= 33) & (mask > 0)
    neutral = np.where(tinted, 0, mask).astype("uint8")
    runs = list(_runs(neutral, rgb, unit, 0, boundaries))
    if tinted.any():
        hsv = cv.cvtColor(rgb, cv.COLOR_RGB2HSV)
        band = ((hsv[:, :, 0].astype(int) + 15) % 180) // 30
        for hue in np.unique(band[tinted]):
            plane = ((band == hue) & tinted).astype("uint8") * 255
            runs.extend(_runs(plane, rgb, unit, int(hue) + 1, boundaries))
    runs.sort(key=lambda r: -(r.hi - r.lo))
    graph = network(runs[:850], mask, unit, lambda point: scale([v + 0.5 for v in point]))
    for path in graph["paths"]:
        path["width"] = min(50, path.pop("width_pixels") * factor)
    graph["truncated"] |= len(runs) > 850
    candidates = []
    for item, confidence in solids:
        box, stroke = outline(outline_mask, item["front"], unit)
        if stroke:
            item["line_width"] = min(50, stroke * factor)
        if item["kind"] == "stack":
            colors = list(layer_colors(rgb, item, stroke or 1))
            if colors:
                item["layer_fills"] = colors
        item["front"] = scale(box)
        item["offset"] = [round(v * factor, 3) for v in item["offset"]]
        item["id"] = "solid" + str(len(candidates) + 1)
        candidates.append({"solid": item, "support": confidence})
    _bindings(graph, frames, candidates, scale, factor, unit, outline_mask)
    return {
        "solids": candidates,
        "topology": graph,
        "next": "Check candidates visually. A path may suggest an edge bound to topology.nodes, solids or junctions. Verify sites and arrowheads. For unresolved paths, bind to real objects and copy only interior points as waypoints. Crossings without dots remain separate.",
    }
