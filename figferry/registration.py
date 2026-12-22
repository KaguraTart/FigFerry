"""Compare rendered label ink with nearby source features in the same coordinate system."""

from __future__ import annotations

from itertools import pairwise
from math import dist

from . import comparison, layout, review, routing
from .model import endpoints, ports


def align_crop_ports(page, restored):
    """Land on a restored frame without sending branches along its border."""
    if not restored:
        return []
    nodes = endpoints(page)
    paths = {e.id: routing.route(page, e, nodes) for e in page.edges}
    panels = routing.panels(page)
    changes = []
    for i, e in enumerate(page.edges):
        if e.turn or e.via or e.bend or e.gap_at:
            continue
        at_source = e.source in restored
        if at_source == (e.target in restored):
            continue
        frame = nodes[e.source if at_source else e.target]
        if not frame.image_insets or (e.start_at if at_source else e.end_at) is not None:
            continue
        sides = ports(nodes[e.source], nodes[e.target], e)
        side = sides[0 if at_source else 1]
        path = paths[e.id] if at_source else paths[e.id][::-1]
        # A short guide on the frame can mark the actual exit of the branch.
        # A straight incoming lead can keep the level of its opposite port.
        axis = int(side in ("left", "right"))
        pos, length = (frame.y, frame.h) if axis else (frame.x, frame.w)
        offset = path[1][axis] - pos
        if min(offset, length - offset) < max(1, e.width):
            continue
        updated = {
            "start" if at_source else "end": side,
            "start_at" if at_source else "end_at": offset / length,
        }
        if e.waypoints:
            if (
                abs(path[0][1 - axis] - path[1][1 - axis]) > max(1, e.width)
                or abs(path[1][axis] - path[2][axis]) > 0.1
            ):
                continue
            updated["waypoints"] = (e.waypoints[1:] if at_source else e.waypoints[:-1]) or None
        elif abs(offset - length / 2) < 0.1 or {sides[0], sides[1]} not in (
            {"left", "right"},
            {"top", "bottom"},
        ):
            continue
        candidate = e.model_copy(update=updated)
        proposed = routing.route(page, candidate, nodes)
        a, b = proposed[:2] if at_source else proposed[-2:][::-1]
        if not routing._outward(side, a, b) or dist(a, b) < 4 * e.width:
            continue
        if any(routing.hits([a, b], block) for block in routing.obstacles(page, e, nodes, panels)):
            continue
        runs = list(routing.straight_runs([a, b]))
        if any(
            routing.shared_lane(
                runs, list(routing.straight_runs(paths[other.id])), (e.width + other.width) / 2
            )
            or any(routing.crossing(a, b, c, d) for c, d in pairwise(paths[other.id]))
            for other in page.edges
            if other.id != e.id
        ):
            continue
        page.edges[i] = candidate
        paths[e.id] = proposed
        changes.append(("align_crop_port", e.id))
    return changes


def _match(original, observed, box, radius):
    import cv2 as cv

    x, y, w, h = box
    chip = observed[y : y + h, x : x + w]
    if min(chip.shape) < 6 or chip.std() < 16 or w * h > 200000:
        return None
    left, top = max(0, x - radius), max(0, y - radius)
    patch = original[top : y + h + radius, left : x + w + radius]
    if not patch.size or patch.std() < 12:
        return None
    method = cv.TM_CCOEFF_NORMED
    initial = float(cv.matchTemplate(original[y : y + h, x : x + w], chip, method)[0, 0])
    if initial >= 0.95:
        return None
    best = None
    for scale in (1, 0.95, 1.05, 0.9, 1.1, 0.85, 1.15, 0.8, 1.2, 1.25, 1.3, 1.35):
        dw, dh = round(w * scale), round(h * scale)
        if min(dw, dh) < 5 or dw > patch.shape[1] or dh > patch.shape[0]:
            continue
        template = cv.resize(chip, (dw, dh), interpolation=cv.INTER_LINEAR)
        if template.std() < 10:
            continue
        scores = cv.matchTemplate(patch, template, method)
        _, corr, _, (px, py) = cv.minMaxLoc(scores)
        dx, dy = px + left - x + (dw - w) / 2, py + top - y + (dh - h) / 2
        quality = corr - 0.12 * abs(1 - scale) - 0.07 * ((dx * dx + dy * dy) ** 0.5 / radius)
        if best is None or quality > best[0]:
            best = quality, corr, dx, dy, scale
    if best and best[0] > 0.56 and best[0] - initial > 0.055:
        return best[1:]
    return None


def _ink_match(original, observed, box):
    """Estimate scale from both ink extents in a known single-line text area."""
    import cv2 as cv
    import numpy as np

    x, y, w, h = box
    if min(w, h) < 7 or w * h > 200000 or min(x, y) < 0:
        return None

    def visible(image):
        patch = image[y : y + h, x : x + w]
        if patch.size != w * h:
            return None
        contrast = np.abs(patch.astype("float32") - float(np.median(patch)))
        maximum = np.percentile(contrast, 98)
        if maximum < 40:
            return None
        # Exclude long, uninterrupted border strokes through a padded OCR box.
        ink = contrast > max(28, maximum * 0.34)
        ink[ink.mean(axis=1) > 0.94, :] = False
        ink[:, ink.mean(axis=0) > 0.94] = False
        yy, xx = np.where(ink)
        if len(xx) < 12:
            return None
        xx0, xx1, yy0, yy1 = xx.min(), xx.max() + 1, yy.min(), yy.max() + 1
        if xx1 - xx0 < w * 0.45 or yy1 - yy0 < h * 0.35:
            return None
        return contrast[yy0:yy1, xx0:xx1], (xx0 + xx1) / 2, (yy0 + yy1) / 2

    target, actual = visible(original), visible(observed)
    if not target or not actual:
        return None
    a, tx, ty = target
    b, cx, cy = actual
    sw, sh = a.shape[1] / b.shape[1], a.shape[0] / b.shape[0]
    if not (0.73 <= sw <= 1.5 and abs(sw - sh) < 0.3 and abs(1 - sw) >= 0.045):
        return None
    b = cv.resize(b, a.shape[::-1], interpolation=cv.INTER_LINEAR)

    def smooth(im):
        return cv.GaussianBlur(im, (3, 3), 0.8)

    corr = float(cv.matchTemplate(smooth(a), smooth(b), cv.TM_CCOEFF_NORMED)[0, 0])
    if corr >= 0.65:
        return corr, float(tx - cx), float(ty - cy), round(0.8 * sw + 0.2 * sh, 3)
    return None


def suggest(page, canvas, source, preview, region=None):
    """Report shifts in points. A high local correlation is not an approval score."""
    import cv2 as cv
    import numpy as np

    if not all(comparison.same_aspect(im, canvas) for im in (source, preview)):
        return []
    zoom = min(2600 / max(source.size), 1)
    dims = tuple(max(1, round(z * zoom)) for z in source.size)
    sx, sy = dims[0] / canvas[0], dims[1] / canvas[1]
    original, observed = [
        cv.resize(np.asarray(im.convert("L")), dims, interpolation=cv.INTER_AREA)
        for im in (source, preview)
    ]
    portion = next((r.bounds for r in page.review.regions if r.id == region), None)
    pinned = {k for e in page.edges for k in (e.source, e.target)} | page.review.bounds.keys()
    hints = []
    for n in page.nodes[:1500]:
        if (
            not n.text.strip()
            or n.rotation
            or (n.group and n.group not in page.review.bounds)
            or (portion and not review.inside(portion, n))
        ):
            continue
        if len(n.text.strip()) < 2 or n.size * sx < 6:
            continue
        w, h = layout.text_size(n.text, n.size, n.bold)
        w, h = min(w, n.w), min(h, n.h)
        x = n.x + (n.w - w) * {"left": 0, "center": 0.5, "right": 1}[n.align]
        y = n.y + (n.h - h) / 2
        box = (round(x * sx), round(y * sy), round(w * sx), round(h * sy))
        radius = max(4, min(36, round(n.size * sx * 1.25)))
        match = _match(original, observed, box, radius)
        if n.kind == "text" and "\n" not in n.text and n.id in page.review.bounds:
            observed_box = tuple(
                round(v * s) for v, s in zip((n.x, n.y, n.w, n.h), (sx, sy, sx, sy))
            )
            ink = _ink_match(original, observed, observed_box)
            if ink and (not match or ink[0] > match[0]):
                match = ink
        if not match:
            continue
        corr, dx, dy, scale = match
        # A measured group can supply evidence for font scale. Keep all of
        # its child boxes anchored to preserve the frame and connector sites.
        movable = (
            not n.group and n.id not in pinned and n.kind == "text" and not (n.fill or n.stroke)
        )
        hints.append(
            {
                "id": n.id,
                "dx": round(dx / sx, 2),
                "dy": round(dy / sy, 2),
                "font_scale": scale,
                "correlation": round(corr, 4),
                "movable": movable,
            }
        )
    return sorted(hints, key=lambda r: -r["correlation"])[:160]


def align(page, canvas, hints):
    """Constrain local edits. Never translate frames, endpoints or a pinned label."""
    nodes = endpoints(page)
    ports = {e.id: routing.route(page, e, nodes) for e in page.edges}
    repairs = []
    panel_ids = routing.panels(page)
    for hint in hints:
        n = nodes[hint["id"]]
        before = n.model_copy()
        if hint["correlation"] < 0.61:
            continue
        dx, dy = hint["dx"], hint["dy"]
        if abs(dy) < max(1.5, n.size * 0.32) or hint["movable"]:
            # Limit each round, then render again. A measured box must stay fixed.
            size = min(400, round(n.size * max(0.85, min(hint["font_scale"], 1.2)), 2))
            n.size = max(min(before.size, layout.MIN_SIZE), size)
            if fitted := layout.fit(n):
                n.size = max(before.size, fitted.size) if size > before.size else fitted.size
        # Match the center of the ink, which moves with font size on left/right aligned runs.
        anchors = {"left": 0, "center": 0.5, "right": 1}
        old_width = layout.text_size(n.text, before.size, n.bold)[0]
        new_width = layout.text_size(n.text, n.size, n.bold)[0]

        def shift(align):
            return (n.w - new_width) * (anchors[align] - 0.5) - (n.w - old_width) * (
                anchors[n.align] - 0.5
            )

        if hint["movable"] and not n.group:
            n.x += dx - shift(n.align)
            n.y += dy
        elif not n.group and n.kind == "text" and "\n" not in n.text and abs(dy) < n.size * 0.35:
            closest = min(anchors, key=lambda key: abs(shift(key) - dx))
            if abs(shift(closest) - dx) + 1 < abs(shift(n.align) - dx):
                n.align = closest
        if n == before:
            continue
        if (
            min(n.x, n.y) < 0
            or n.x + n.w > canvas[0]
            or n.y + n.h > canvas[1]
            or layout.fit(n)
            or any(
                review.inside(r.bounds, before) and not review.inside(r.bounds, n)
                for r in page.review.regions
            )
            or any(
                routing.hits(p, n, 0.3) and not routing.hits(p, before, 0.3) for p in ports.values()
            )
            or any(
                routing._contains(nodes[key], before) and not routing._contains(nodes[key], n)
                for key in panel_ids
            )
            or any(
                i["severity"] == "error" and n.id in i["objects"]
                for i in layout.findings(page, *canvas)
            )
        ):
            n.x, n.y, n.size, n.align = before.x, before.y, before.size, before.align
            continue
        repairs.append({"page": page.id, "operation": "align_label", "object": n.id})
    return repairs


def line_evidence(page, canvas, source, preview, region=None):
    """Report visible gaps in long strokes in either direction, without inferring topology."""
    import cv2 as cv
    import numpy as np

    from .measure import _panels, _segments

    if not all(comparison.same_aspect(im, canvas) for im in (source, preview)):
        return {}
    zoom = min(1, 2600 / max(source.size))
    dims = tuple(max(1, round(k * zoom)) for k in source.size)
    sx, sy = dims[0] / canvas[0], dims[1] / canvas[1]
    rgb = cv.resize(np.asarray(source), dims, interpolation=cv.INTER_AREA)
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    draft = cv.resize(np.asarray(preview.convert("L")), dims, interpolation=cv.INTER_AREA)
    unit = max(6, min(38, min(dims) / 50))
    minimum = max(25, unit * 3)
    radius = max(1, round(unit * 0.15))
    kernel = np.ones((2 * radius + 1,) * 2, np.uint8)

    def mask(image):
        return cv.adaptiveThreshold(
            image, 255, cv.ADAPTIVE_THRESH_MEAN_C, cv.THRESH_BINARY_INV, int(unit) // 2 * 2 + 1, 22
        )

    ink = mask(gray)
    original, rendered = cv.dilate(ink, kernel), cv.dilate(mask(draft), kernel)
    x, y, w, h = next((r.bounds for r in page.review.regions if r.id == region), (0, 0, *canvas))

    def coverage(a, b):
        length = dist(a, b)
        if length < minimum:
            return None
        samples = np.linspace(a, b, num=min(300, round(length))).round().astype(int)
        ix, iy = samples.T
        inside = (
            (ix >= x * sx)
            & (iy >= y * sy)
            & (ix < min(dims[0], (x + w) * sx))
            & (iy < min(dims[1], (y + h) * sy))
        )
        if inside.mean() * length < minimum:
            return None
        at = iy[inside], ix[inside]
        return (original[at] > 0).mean(), (rendered[at] > 0).mean()

    missing = []
    lines = list(_segments(ink, rgb, unit))
    for segment in lines:
        line = segment["line"]
        scores = coverage(line[:2], line[2:])
        if scores and scores[0] > 0.55 and scores[0] - scores[1] > 0.36:
            missing.append(
                {**segment, "line": [round(t / s, 2) for t, s in zip(line, (sx, sy, sx, sy))]}
            )
    extra = []
    nodes = endpoints(page)
    for edge in page.edges:
        for i, (a, b) in enumerate(pairwise(routing.route(page, edge, nodes))):
            scores = coverage((a[0] * sx, a[1] * sy), (b[0] * sx, b[1] * sy))
            if scores and scores[1] > 0.55 and scores[1] - scores[0] > 0.36:
                extra.append({"id": edge.id, "leg": i, "line": [round(t, 2) for t in (*a, *b)]})

    def longest(items):
        return sorted(items, key=lambda v: -dist(v["line"][:2], v["line"][2:]))[:24]

    evidence = {"source_gaps": longest(missing), "unsupported_legs": longest(extra)}
    if not region and missing:
        frames = list(_panels(lines, unit))[:160]
        for f in frames:
            f["box"] = [v / s for v, s in zip(f["box"], (sx, sy, sx, sy))]
        if fixes := panel_targets(page, frames):
            evidence["panels"] = fixes
    return evidence


def panel_targets(page, frames):
    """Only adjust unpinned standalone backdrops with an unambiguous reference match."""
    panels = routing.panels(page)
    locked = {k for e in page.edges for k in (e.source, e.target)} | page.review.bounds.keys()
    labels = [n for n in page.nodes if n.text]
    changes = []
    for n in page.nodes:
        if n.id not in panels or n.id in locked or n.group or n.rotation or not n.stroke:
            continue
        candidates = [f for f in frames if review.bounds_score(n, f["box"]) >= 0.85]
        if len(candidates) != 1:
            continue
        f = candidates[0]
        box = [round(t, 2) for t in f["box"]]
        target = n.model_copy(update=dict(zip(("x", "y", "w", "h"), box)))
        if any(routing._contains(n, v) != routing._contains(target, v) for v in labels):
            continue
        radius = f["radius"] if n.kind == "round" and n.radius is None and f["radius"] else n.radius
        if radius == n.radius and max(abs(a - b) for a, b in zip(box, (n.x, n.y, n.w, n.h))) < 1.25:
            continue
        changes.append({"id": n.id, "box": box, "radius": radius})
    return changes


def align_panels(page, targets):
    nodes = endpoints(page)
    changes = []
    for f in targets:
        n = nodes[f["id"]]
        n.x, n.y, n.w, n.h = f["box"]
        n.radius = f["radius"]
        changes.append({"page": page.id, "operation": "align_panel", "object": n.id})
    return changes


def _parallel_targets(a, b, edge, strokes, canvas):
    """Only move an internal horizontal/vertical run with strong corresponding evidence."""
    if a == b or (a[0] != b[0] and a[1] != b[1]):
        return
    axis = int(a[1] == b[1])
    lo, hi = sorted((a[1 - axis], b[1 - axis]))
    stroke_color = bytes.fromhex(edge.color[1:])
    for segment in strokes:
        first, second = segment["line"][:2], segment["line"][2:]
        if first[axis] != second[axis] or edge.dashed != segment["dashed"]:
            continue
        color = bytes.fromhex(segment["color"][1:])
        if max(stroke_color) - min(stroke_color) > 40 and (
            max(color) - min(color) < 18
            or color.index(max(color)) != stroke_color.index(max(stroke_color))
        ):
            continue
        pos = first[axis]
        shift = abs(pos - a[axis])
        left, right = sorted((first[1 - axis], second[1 - axis]))
        overlap = min(hi, right) - max(lo, left)
        if overlap >= 0.72 * max(hi - lo, right - left) and 0.5 <= shift <= canvas[axis] * 0.055:
            yield shift, axis, pos


def align_routes(page, canvas, evidence):
    """Adjust pairs of waypoints, retaining terminal sites, direction and routing topology."""
    if not evidence.get("source_gaps") or not evidence.get("unsupported_legs"):
        return []
    nodes = endpoints(page)
    paths = {edge.id: routing.route(page, edge, nodes) for edge in page.edges}
    edges = {e.id: e for e in page.edges}
    changes = []
    for gap in evidence["unsupported_legs"]:
        edge = edges[gap["id"]]
        path = paths[edge.id]
        i = gap["leg"]
        if not edge.waypoints or not 0 < i < len(path) - 2:
            continue
        a, b = path[i : i + 2]
        targets = _parallel_targets(a, b, edge, evidence["source_gaps"], canvas)
        for _, axis, pos in sorted(targets):
            previous, following = path[i - 1], path[i + 2]
            if previous[1 - axis] != a[1 - axis] or following[1 - axis] != b[1 - axis]:
                continue
            # No collapses, direction changes, or shortening the end below its arrow length.
            if any(
                (a[axis] - q[axis]) * (pos - q[axis]) <= 0 or abs(pos - q[axis]) < edge.width * 4
                for q in (previous, following)
            ):
                continue
            proposed = path.copy()
            for j in (i, i + 1):
                point = list(path[j])
                point[axis] = pos
                proposed[j] = tuple(point)
            if any(routing.hits(proposed, nodes[key]) for key in (edge.source, edge.target)):
                continue
            paths[edge.id] = proposed
            if next(review.connections(page, nodes, paths), None):
                paths[edge.id] = path
                continue
            edge.waypoints = proposed[1:-1]
            changes.append({"page": page.id, "operation": "align_route", "object": edge.id})
            break
    return changes
