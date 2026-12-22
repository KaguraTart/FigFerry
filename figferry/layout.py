"""Scene checks adapted from Scientific Illustrator's PowerPoint and draw.io audits.

Measurements predict fit at authoring time. The host's rendered page is still needed
to check font substitution, automatic wrapping and final line positions.
"""

import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from statistics import median

from PIL import ImageFont

from .model import Node, Page

TEXT_TOLERANCE = 1.5  # pt
ALIGNMENT_TOLERANCE = 0.75
MIN_SIZE = 7
MAX_COLLISIONS = 300
EM = 256


@lru_cache(maxsize=2)
def _font(bold):
    from .render_fonts import yahei

    files = yahei()
    if files:
        try:
            return ImageFont.truetype(str(files[int(bold)]), size=EM)
        except (OSError, ValueError, ImportError):
            pass
    return None


def _advance(char, bold):
    if unicodedata.category(char) in ("Mn", "Me", "Cf"):
        return 0.0
    if unicodedata.east_asian_width(char) in ("W", "F"):
        return 1.0
    if char in "iIl.,:;!'| ":
        return 0.30
    if char in "+=−":
        return 0.74
    if char.isdecimal():
        return 0.62 if bold else 0.59
    if char in "MW@%":
        return 0.95
    return 0.61 if bold else 0.56


def _spacing(line):
    # Office adds about a quarter em between Latin and East Asian runs.
    # Whitespace by itself does not start a separate run.
    runs = (
        unicodedata.east_asian_width(c) in ("F", "W")
        for c in line
        if not c.isspace()
        and unicodedata.category(c) not in ("Me", "Mn", "Cf")
        and (c.isascii() or unicodedata.category(c) != "Sm")
    )
    return 0.25 * sum(a != b for a, b in pairwise(runs))


@lru_cache(maxsize=512)
def _formula_size(tex):
    import ziamath

    w, h = ziamath.Latex(tex, size=64, inline=True, margin=0).getsize()
    return w / 64, h / 64


def _measure(text, bold):
    lines = (
        text.replace("\r\n", "\n").replace("\r", "\n").replace("\v", "\n").expandtabs(4).split("\n")
    )
    font = _font(bold)
    if "$" in text:
        from .equations import SPAN, compact

        if SPAN.search(text):
            try:
                widths, heights = [], []
                for line in lines:
                    parts = [
                        _formula_size(item) if i % 2 else _required(_measure(item, bold))
                        for i, item in enumerate(SPAN.split(line))
                        if item
                    ]
                    widths.append(sum(w for w, _ in parts))
                    heights.append(max([1.0] + [h for _, h in parts]))
                return widths, 1.32, "YaHei + math", heights
            except ImportError:
                lines = [compact(line) for line in lines]
    if font:
        try:
            widths = [font.getlength(line) / EM + _spacing(line) for line in lines]
            return widths, sum(font.getmetrics()) / EM, "YaHei", [1.0] * len(widths)
        except (ValueError, UnicodeError, OSError):
            pass
    widths = [sum(_advance(c, bold) for c in line) + _spacing(line) for line in lines]
    return widths, 1.32, "estimated", [1.0] * len(widths)


def _frames(n):
    # Both renderers place group members in slide coordinates in the input scene.
    if n.cells:
        width, height = n.w / len(n.cells[0]), n.h / len(n.cells)
        for i, row in enumerate(n.cells):
            for j, text in enumerate(row):
                if text.strip():
                    yield (
                        f"cell [{i + 1},{j + 1}]",
                        n.x + j * width,
                        n.y + i * height,
                        width,
                        height,
                        _measure(text, n.bold or i == 0),
                    )
    elif n.text.strip():
        yield ("label", n.x, n.y, n.w, n.h, _measure(n.text, n.bold))


def _required(metrics):
    widths, spacing, _, heights = metrics
    return max(widths), sum(heights) + (len(widths) - 1) * (spacing - 1)


def text_size(text: str, size: float, bold: bool = False) -> tuple[float, float]:
    """Estimate the width and height of the specified lines in points."""
    em_width, em_height = _required(_measure(text, bold))
    return em_width * size, em_height * size


def _overflow(n, w, h, metrics):
    em_width, em_height = _required(metrics)
    return n.size * em_width > w + TEXT_TOLERANCE or n.size * em_height > h + TEXT_TOLERANCE


def fit(node: Node) -> Node | None:
    """Suggest a point size preserving all characters, line breaks and frame geometry."""
    maximum, needs_fit = node.size, False
    for _, _, _, w, h, metrics in _frames(node):
        needs_fit |= _overflow(node, w, h, metrics)
        em_width, em_height = _required(metrics)
        maximum = min(maximum, w / max(em_width, 1e-6), h / em_height)
    if needs_fit and maximum >= MIN_SIZE:
        # Reserve a small margin for fractional point rounding by the renderer.
        size = max(MIN_SIZE, math.floor(maximum * 0.99 * 100) / 100)
        return node.model_copy(update={"size": size})
    return None


@dataclass(frozen=True)
class _Label:
    id: str
    center: tuple[float, float]
    start: tuple[float, float]
    stop: tuple[float, float]
    axes: tuple[tuple[float, float, float], ...]


def _labels(n, x, y, w, h, metrics):
    """One oriented box per line. Empty margins on separate labels can overlap."""
    widths, spacing, _, heights = metrics
    anchor = {"left": 0, "center": 0.5, "right": 1}[n.align]
    cx, cy = n.x + n.w / 2, n.y + n.h / 2
    angle = math.radians(n.rotation)
    c, s = math.cos(angle), math.sin(angle)
    cursor = -_required(metrics)[1] / 2
    for i, em_width in enumerate(widths):
        line_center = cursor + heights[i] / 2
        cursor += heights[i] + spacing - 1
        if not em_width:
            continue
        width = em_width * n.size
        dx = x + anchor * (w - width) + width / 2 - cx
        dy = y + h / 2 + line_center * n.size - cy
        mx, my = cx + c * dx - s * dy, cy + s * dx + c * dy
        axes = ((c, s, width / 2), (-s, c, heights[i] * n.size / 2))
        rx = sum(abs(a) * half for a, _, half in axes)
        ry = sum(abs(b) * half for _, b, half in axes)
        yield _Label(n.id, (mx, my), (mx - rx, my - ry), (mx + rx, my + ry), axes)


def _overlap(first, second):
    # Separating-axis test for the two rotated text rectangles.
    x, y = first.center
    u, v = second.center
    axes = first.axes + second.axes
    for dx, dy, _ in axes:
        distance = abs((u - x) * dx + (v - y) * dy)
        extent = sum(abs(dx * i + dy * j) * r for i, j, r in axes)
        if extent - distance <= TEXT_TOLERANCE:
            return False
    return True


def _collisions(labels):
    active, seen = [], set()
    if not labels:
        return

    # Sweep along the more dispersed axis, e.g. down a column of labels.
    def spread(axis):
        pos = [item.start[axis] for item in labels]
        return max(pos) - min(pos)

    axis = max((0, 1), key=spread)
    other = 1 - axis
    for label in sorted(labels, key=lambda item: item.start[axis]):
        active = [previous for previous in active if previous.stop[axis] > label.start[axis]]
        for previous in active:
            if (
                label.id == previous.id
                or label.start[other] >= previous.stop[other]
                or previous.start[other] >= label.stop[other]
            ):
                continue
            pair = tuple(sorted((label.id, previous.id)))
            if pair not in seen and _overlap(label, previous):
                seen.add(pair)
                yield list(pair)
        active.append(label)


def _series(nodes):
    groups = defaultdict(list)
    for n in nodes:
        match = re.fullmatch(r"(.+)[-_]\d+", n.id)
        if match and n.kind != "path" and not n.rotation:
            groups[match[1], n.kind, n.group].append(n)
    for group in groups.values():
        if len(group) < 3:
            continue
        xs = [n.x + n.w / 2 for n in group]
        ys = [n.y + n.h / 2 for n in group]
        vertical = max(ys) - min(ys) >= max(xs) - min(xs)
        group.sort(key=lambda n: n.y if vertical else n.x)
        cross = [n.x if vertical else n.y for n in group]
        spread = max(cross) - min(cross)
        gaps = [b.y - a.y - a.h if vertical else b.x - a.x - a.w for a, b in pairwise(group)]
        # A numbered grid, fan or overlapping stack is not a single row/column.
        if min(gaps) < 0 or spread > median(n.w if vertical else n.h for n in group) / 2:
            continue
        yield [n.id for n in group], spread, max(gaps) - min(gaps)


def findings(page: Page, width: float, height: float) -> list[dict]:
    """Check planned text extents, repeated series and large rasters in slide points."""
    issues, labels = [], []

    def add(code, severity, objects, evidence, correction, acceptance):
        issues.append(
            {
                "code": code,
                "severity": severity,
                "objects": objects,
                "evidence": evidence,
                "correction": correction,
                "acceptance": acceptance,
            }
        )

    for n in page.nodes:
        reported = False
        for name, x, y, w, h, metrics in _frames(n):
            if not reported and _overflow(n, w, h, metrics):
                em_w, em_h = _required(metrics)
                correction = "Enlarge the frame or fit the type without changing the text."
                if em_w * MIN_SIZE > w or em_h * MIN_SIZE > h:
                    correction = (
                        f"Expand the frame to at least {math.ceil(em_w * MIN_SIZE)} × "
                        f"{math.ceil(em_h * MIN_SIZE)} pt at {MIN_SIZE} pt, or reflow the text."
                    )
                add(
                    "text_overflow",
                    "error",
                    [n.id],
                    f"{name} ({metrics[2]}) needs {em_w * n.size:.2f} × {em_h * n.size:.2f} pt "
                    f"for its planned lines in a {w:.2f} × {h:.2f} pt frame.",
                    correction,
                    "All lines fit, with no clipping or unintended wrap in the preview.",
                )
                reported = True
            labels.extend(_labels(n, x, y, w, h, metrics))
        if n.kind == "image" and n.w * n.h > width * height * 0.08:
            add(
                "large_raster_surface",
                "warning",
                [n.id],
                f"Picture covers {n.w * n.h / (width * height):.1%} of the page.",
                "Check the crop and rebuild any labels, borders or arrows as native objects.",
                "The picture contains one irreducible visual element.",
            )

    for index, pair in enumerate(_collisions(labels)):
        if index == MAX_COLLISIONS:
            add(
                "layout_truncated",
                "error",
                pair,
                f"More than {MAX_COLLISIONS} text collisions. Remaining pairs omitted.",
                "Separate the overlapping labels, then run the full layout review again.",
                "The review completes without omitted findings.",
            )
            break
        add(
            "text_collision",
            "error",
            pair,
            f"Label extents overlap by more than {TEXT_TOLERANCE} pt.",
            "Separate the labels or adjust their line breaks.",
            "The preview shows two readable, non-overlapping labels.",
        )
    for keys, spread, variation in _series(page.nodes):
        if spread > ALIGNMENT_TOLERANCE:
            add(
                "repeated_series_misalignment",
                "warning",
                keys,
                f"Cross-axis edges differ by {spread:.2f} pt.",
                "Align the repeated objects to the reference edge.",
                f"Cross-axis spread is at most {ALIGNMENT_TOLERANCE} pt.",
            )
        if variation > 2 * ALIGNMENT_TOLERANCE:
            add(
                "repeated_series_unequal_spacing",
                "warning",
                keys,
                f"Adjacent gaps vary by {variation:.2f} pt.",
                "Distribute the repeated objects between their outer anchors.",
                f"Adjacent gaps differ by at most {2 * ALIGNMENT_TOLERANCE} pt.",
            )
    return issues


def place_captions(page, canvas):
    """Free crowded labels without moving grouped parts, anchored frames or connection sites."""
    from . import routing
    from .model import endpoints

    pins = {k for e in page.edges for k in (e.source, e.target)}
    if page.review:
        pins.update(page.review.bounds)
    movable = {
        n.id: n
        for n in page.nodes
        if n.kind == "text"
        and n.text.strip()
        and not (n.rotation or n.group or n.fill or n.stroke)
        and n.id not in pins
    }
    if not movable:
        return []
    issues = findings(page, *canvas)
    pairs = [f["objects"] for f in issues if f["code"] in ("text_collision", "text_overflow")]
    if not pairs:
        return []
    nodes = endpoints(page)
    paths = [routing.route(page, e, nodes) for e in page.edges]
    panels = routing.panels(page)
    changed = []

    def overlaps(frame, other):
        return (
            frame.x < other.x + other.w
            and frame.x + frame.w > other.x
            and frame.y < other.y + other.h
            and frame.y + frame.h > other.y
        )

    for pair in pairs[:80]:
        for key in reversed(pair):
            if key not in movable:
                continue
            n = movable[key]
            w, h = text_size(n.text, n.size, n.bold)
            if len(pair) > 1 and not overlaps(nodes[pair[0]], nodes[pair[1]]):
                break
            frame = n.model_copy(update={"w": max(n.w, w + 1), "h": max(n.h, h + 1)})
            x = n.x + {"left": 0, "center": 0.5, "right": 1}[n.align] * (n.w - frame.w)
            y = n.y + (n.h - frame.h) / 2
            obstacles = [
                m
                for m in page.nodes
                if m is not n
                and m.id not in panels
                and not (m.kind == "path" and not m.fill)
                and not (not m.text and routing._contains(m, n))
            ]
            # The nearest clear edge in each cardinal direction is a candidate.
            options = {(x, y)}
            for m in obstacles:
                if overlaps(n, m):
                    options.update(
                        [
                            (x, m.y - frame.h - 1),
                            (x, m.y + m.h + 1),
                            (m.x - frame.w - 1, y),
                            (m.x + m.w + 1, y),
                        ]
                    )
            for left, top in sorted(options, key=lambda v: (math.dist(v, (x, y)), v)):
                if (
                    min(left, top) < 0
                    or left + frame.w > canvas[0]
                    or top + frame.h > canvas[1]
                    or math.dist((left, top), (x, y)) > min(28, 1.8 * n.size)
                ):
                    continue
                frame.x, frame.y = left, top
                if any(overlaps(frame, m) for m in obstacles) or any(
                    routing.hits(p, frame, 0.5) and not routing.hits(p, n, 0.5) for p in paths
                ):
                    continue
                n.x, n.y, n.w, n.h = left, top, frame.w, frame.h
                changed.append(("place_caption", key))
                del movable[key]
                break
            if key not in movable:
                break
    return changed
