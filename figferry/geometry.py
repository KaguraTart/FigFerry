"""Recover orthographic extrusions and stacks from strokes, independently of text."""

from __future__ import annotations

from .measure import _hex


def _fronts(mask, unit):
    import cv2 as cv

    contours, _ = cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
    boxes = []
    for c in contours:
        x, y, w, h = cv.boundingRect(c)
        if min(w, h) < max(8, unit * 0.55) or cv.contourArea(c) < 0.82 * (w - 1) * (h - 1):
            continue
        if (
            max(w, h) > min(mask.shape) * 3
            or len(cv.approxPolyDP(c, max(1.25, unit * 0.1), True)) > 8
        ):
            continue
        # A rectangle has four supported sides even when a line touches it.
        a = mask[y : y + h, x : x + w]
        if (
            min(
                (a[:2].max(0) > 0).mean(),
                (a[-2:].max(0) > 0).mean(),
                (a[:, :2].max(1) > 0).mean(),
                (a[:, -2:].max(1) > 0).mean(),
            )
            < 0.67
        ):
            continue
        boxes.append((x, y, w - 1, h - 1))
    keep = []
    for box in sorted(boxes, key=lambda b: -b[2] * b[3]):
        if any(max(abs(u - v) for u, v in zip(box, old)) <= 2 for old in keep):
            continue
        yield box
        keep.append(box)
        if len(keep) >= 400:
            break


def _parallel(mask, origin, lo, length, limit):
    """Offsets of thin parallel outlines on both sides of an interval."""
    import numpy as np

    def side(at, sign):
        ix = np.arange(1, limit + 1) * sign + at
        ix = ix[(ix >= 0) & (ix < mask.shape[1])]
        if not len(ix):
            return
        profile = (mask[lo : lo + length + 1, ix] > 0).mean(0)
        # Require an exposed face between two outlines. Ink touching the
        # front continuously is often just a thick border around a flat box.
        clear = np.flatnonzero(profile <= 0.44)
        if not len(clear):
            return
        votes = np.flatnonzero((profile > 0.44) & (np.arange(len(ix)) > clear[0]))
        for group in np.split(votes, np.flatnonzero(np.diff(votes) > 1) + 1):
            if not len(group) or len(group) > max(6, limit / 3):
                continue
            # A shaded side can connect its silhouette to the front stroke.
            if len(group) >= 3:
                # A front contour may follow the inner edge of a thick line.
                # Test that same edge on the back planes before the silhouette.
                yield int(ix[group[0]]) - at
                yield int(ix[group[1]]) - at
                yield int(ix[group[-1]]) - at
                if len(group) > 3:
                    yield int(ix[group[-2]]) - at
            else:
                i = group[profile[group].argmax()]
                yield int(ix[i]) - at

    return list(side(origin[0], -1))[:9] + list(side(origin[1], 1))[:9]


def _side_score(mask, x, y, w, h, dx, dy):
    """Check the back edges and distinguish diagonal seams from exposed card corners."""
    import numpy as np

    right = x + w if dx > 0 else x
    far = x if dx > 0 else x + w
    top = y if dy < 0 else y + h
    bottom = y + h if dy < 0 else y
    rx, ty = right + dx, top + dy
    a = mask[ty, min(x + dx, x + w + dx) : max(x + dx, x + w + dx) + 1]
    b = mask[min(y + dy, y + h + dy) : max(y + dy, y + h + dy) + 1, rx]
    rear = min((a > 0).mean(), (b > 0).mean())
    if rear < 0.66:
        return None
    t = np.linspace(0.22, 0.78, 9)

    def stroke(px, py, vx, vy):
        ix = np.rint(px + vx * t).astype(int)
        iy = np.rint(py + vy * t).astype(int)
        return float(np.mean(mask[iy, ix] > 0))

    shared = stroke(right, top, dx, dy)
    ends = [stroke(far, top, dx, dy), stroke(right, bottom, dx, dy)]
    # A stack has short perpendicular strokes returning to the plane, not diagonal seams.
    steps = [
        max(
            stroke(far + dx + k, top, 0, dy)
            for k in (-1, 0, 1)
            if 0 <= far + dx + k < mask.shape[1]
        ),
        max(
            stroke(right, bottom + dy + k, dx, 0)
            for k in (-1, 0, 1)
            if 0 <= bottom + dy + k < mask.shape[0]
        ),
    ]
    prism = (shared + sum(ends)) / 3
    stack = sum(steps) / 2
    if prism >= 0.54 and max(ends) > 0.5 and (prism > stack - 0.1 or shared > 0.65):
        return "prism", float((rear + prism) / 2)
    if stack >= 0.65 and shared < 0.55 and prism < 0.56:
        return "stack", float((rear + stack) / 2)
    return None


def _sample(rgb, x, y):
    import numpy as np

    h, w = rgb.shape[:2]
    i, j = round(x), round(y)
    return _hex(
        np.median(
            rgb[max(j - 1, 0) : min(j + 2, h), max(0, i - 1) : min(w, i + 2)].reshape(-1, 3), axis=0
        )
    )


def outline(mask, box, unit):
    """Express detected ink bands as pixel-centred outlines with a physical stroke."""

    x, y, w, h = box
    radius = max(3, round(unit * 0.55))

    def side(a, pos, start, span):
        pad = max(1, span // 5)
        lo, hi = max(0, pos - radius), min(a.shape[0], pos + radius + 1)
        patch = a[lo:hi, start + pad : start + span - pad + 1]
        profile = (patch > 0).mean(axis=1) > 0.52
        i = pos - lo
        if not profile[i]:
            return None
        first = last = i
        while first and profile[first - 1]:
            first -= 1
        while last + 1 < len(profile) and profile[last + 1]:
            last += 1
        if last - first + 1 > radius + 1:
            return None
        return lo + first, lo + last + 1

    bands = [
        side(mask.T, x, y, h),
        side(mask, y, x, w),
        side(mask.T, x + w, y, h),
        side(mask, y + h, x, w),
    ]
    widths = sorted(band[1] - band[0] for band in bands if band)
    if len(widths) < 3:
        return box, None
    # An adjoining cap or side can contribute an extra strip of ink.
    stroke = widths[1]
    positions = []
    for index, (band, v) in enumerate(zip(bands, (x, y, x + w, y + h))):
        if band is None:
            positions.append(v + 0.5)
            continue
        a, b = band
        if b - a > stroke and index < 2:
            positions.append(b - stroke / 2)
        elif b - a > stroke:
            positions.append(a + stroke / 2)
        else:
            positions.append((a + b) / 2)
    u, v, r, b = positions
    if min(r - u, b - v) <= 0:
        return box, None
    return [u, v, r - u, b - v], stroke


def layer_colors(rgb, item, stroke):
    """Sample the visible strip of each sheet along its wider exposed edge."""
    import numpy as np

    x, y, w, h = item["front"]
    dx, dy = item["offset"]
    if max(abs(dx), abs(dy)) <= stroke + 1:
        return
    for i in range(1, item["layers"]):
        if abs(dx) >= abs(dy):
            u = round(x + (w if dx > 0 else 0) + dx * (i - 0.5))
            lo = y + dy * i + h // 4
            samples = rgb[lo : lo + h // 2, u]
        else:
            v = round(y + (h if dy > 0 else 0) + dy * (i - 0.5))
            lo = x + dx * i + w // 4
            samples = rgb[v, lo : lo + w // 2]
        yield _hex(np.median(samples, axis=0))


def projected(rgb, mask, unit):
    """All geometric measurements here use crop-local pixels."""
    import numpy as np

    for x, y, w, h in _fronts(mask, unit):
        limit = round(max(6, min(5 * unit, 0.92 * min(w, h))))
        xs = _parallel(mask, (x, x + w), y, h, limit)
        ys = _parallel(mask.T, (y, y + h), x, w, limit)
        choices = []
        for dx in xs:
            for dy in ys:
                if min(abs(dx), abs(dy)) < 2 or max(abs(dx / dy), abs(dy / dx)) > 5:
                    continue
                match = _side_score(mask, x, y, w, h, dx, dy)
                if match:
                    kind, score = match
                    choices.append((kind, score, dx, dy))
        if not choices:
            continue
        # Prefer the nearest repeated translation if several nested outlines are present.
        kind, score, dx, dy = max(choices, key=lambda a: a[1] - 0.014 * (abs(a[2]) + abs(a[3])))
        face = rgb[y + 2 : y + h - 1, x + 2 : x + w - 1].reshape(-1, 3)
        stroke = np.concatenate(
            (rgb[y, x : x + w], rgb[y + h, x : x + w], rgb[y : y + h, x], rgb[y : y + h, x + w])
        )
        item = {
            "front": [x, y, w, h],
            "kind": kind,
            "offset": [dx, dy],
            "fill": _hex(np.median(face, axis=0)),
            "stroke": _hex(np.percentile(stroke, 18, axis=0)),
        }
        if kind == "stack":
            layers = 2
            for i in range(2, 32):
                if min(abs(v - i * dx) for v in xs) > 1 or min(abs(v - i * dy) for v in ys) > 1:
                    break
                u, v = x + dx * i, y + dy * i
                if min(u, v) < 0 or u + w >= mask.shape[1] or v + h >= mask.shape[0]:
                    break
                layers += 1
            item["layers"] = layers
        else:
            item["cap_fill"] = _sample(rgb, x + (w + dx) / 2, (y if dy < 0 else y + h) + dy / 2)
            item["side_fill"] = _sample(rgb, (x + w if dx > 0 else x) + dx / 2, y + (h + dy) / 2)
        yield item, round(score, 3)
