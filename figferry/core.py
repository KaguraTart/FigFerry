"""Transactional exports. A file is published only after it can be read back."""

from __future__ import annotations

import hashlib
import math
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Literal, get_args

from . import FONT, crossovers, diagrams, equations, file_audit, slides, widescreen
from .model import Edit, Scene, endpoints
from .routing import route


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def backend(path):
    fmt = Path(path).suffix.lower()
    if fmt not in (".pptx", ".drawio"):
        raise ValueError("Expected a .pptx or .drawio path")
    return slides if fmt == ".pptx" else diagrams


def audit(data):
    issues = []

    def issue(level, code, key):
        issues.append({"severity": level, "code": code, "object": key})

    for key, count in Counter(p["id"] for p in data["pages"]).items():
        if not key or count > 1:
            issue("error", "ambiguous_page", key)
    for page in data["pages"]:
        width = page.get("width", data.get("width"))
        height = page.get("height", data.get("height"))
        index = Counter(i["id"] for i in page["items"])
        labels = []
        for cell in page["items"]:
            key = f"{page['id']}/{cell['id']}"
            if not cell["id"] or index[cell["id"]] > 1:
                issue("error", "ambiguous_id", key)
            if cell["kind"] == "edge":
                if not all(index[cell[k]] == 1 for k in ["source", "target"]):
                    issue("error", "unbound_edge", key)
                continue
            x, y, w, h = cell["bounds"]
            if (
                width
                and not cell.get("nested")
                and height
                and (min(x, y) < -0.01 or x + w > width + 0.01 or y + h > height + 0.01)
            ):
                issue("warning", "outside_page", key)
            if cell.get("text") or cell.get("cells"):
                fonts = set(cell.get("text_fonts", cell.get("fonts", [])))
                math_only = (
                    cell.get("equations")
                    and not equations.SPAN.sub("", cell.get("text", "")).strip()
                )
                if fonts != {FONT} and (fonts or not math_only):
                    issue("warning", "verify_font", key)
                if cell.get("text") and not cell.get("nested"):
                    labels.append((key, x, y, w, h))
            if cell["kind"] == "image":
                issue("warning", "review_bitmap", key)
        # Sweep only top-level label boxes. Groups have local coordinates.
        active = []
        for key, x, y, w, h in sorted(labels, key=lambda r: r[1]):
            active = [r for r in active if r[1] > x + 0.5]
            for other, _, top, bottom in active:
                if top < y + h - 0.5 and bottom > y + 0.5:
                    issue("warning", "label_boxes_intersect", f"{other}, {key}")
                    break
            active.append((key, x + w, y, y + h))
    return issues + file_audit.findings(data)


def inspect(path):
    path = Path(path)
    data = backend(path).inspect(path)
    return {
        **data,
        "issues": audit(data),
        "sha256": digest(path),
        "path": str(path.resolve()),
        "visual_review": "not performed",
    }


def publish(temp, target):
    if Path(target).exists():
        raise FileExistsError(f"Choose a new output path: {target}")
    if Path(target).suffix.lower() == ".pptx":
        widescreen.require_wide(slides.load(temp))
    # Atomic create-if-absent. Never overwrite an unrelated document or a symlink.
    try:
        os.link(temp, target)
    except FileExistsError:
        raise FileExistsError(f"Choose a new output path: {target}") from None


def summary(report):
    return {
        "sha256": report["sha256"],
        "pages": len(report["pages"]),
        "items": sum(len(p["items"]) for p in report["pages"]),
        "issues": report["issues"][:100],
        "issue_count": len(report["issues"]),
        "visual_review": report["visual_review"],
    }


def verify(scene, data):
    fit = widescreen.Placement(1, 0, 0)
    if str(data.get("path", "")).lower().endswith(".pptx") or "width" in data:
        if (data.get("width"), data.get("height")) != (widescreen.WIDTH, widescreen.HEIGHT):
            raise ValueError("PowerPoint did not preserve the fixed 16:9 template")
        fit = widescreen.Placement.fit(scene.width, scene.height)
    if len(scene.pages) != len(data["pages"]):
        raise ValueError("Page count changed")
    # A route collision is repairable after successful native readback.
    if any(
        i["severity"] == "error" and i["code"] != "connector_through_text" for i in data["issues"]
    ):
        raise ValueError(str(data["issues"][:5]))
    for p, actual in zip(scene.pages, data["pages"]):
        if p.id != actual["id"]:
            raise ValueError("Page identity changed")
        items = {x["id"]: x for x in actual["items"]}
        for n in p.nodes:
            if n.id not in items or (n.text and items[n.id].get("text") != n.text):
                raise ValueError(f"Node failed readback: {n.id}")
            if n.image_insets:
                parent = items[n.id]
                child = items.get("crop:" + n.id, {})
                if (
                    parent["kind"] != "group"
                    or child.get("parent") != n.id
                    or child.get("kind") != "image"
                ):
                    raise ValueError(f"Missing framed crop: {n.id}")
                x, y, w, h = parent["bounds"]
                ox, oy, ow, oh = parent.get("child_space") or (0, 0, w, h)
                if min(ow, oh) <= 0:
                    raise ValueError(f"Invalid crop transform: {n.id}")
                cx, cy, cw, ch = child["bounds"]
                sx, sy = w / ow, h / oh
                actual_box = (
                    x,
                    y,
                    w,
                    h,
                    (cx - ox) * sx,
                    (cy - oy) * sy,
                    (ow + ox - cx - cw) * sx,
                    (oh + oy - cy - ch) * sy,
                )
                expected_box = (
                    *fit.point((n.x, n.y)),
                    *(v * fit.scale for v in (n.w, n.h, *n.image_insets)),
                )
                if math.dist(actual_box, expected_box) > 0.01:
                    raise ValueError(f"Framed crop shifted on readback: {n.id}")
            if str(data.get("path", "")).lower().endswith(".pptx") and equations.SPAN.findall(
                n.text
            ) != items[n.id].get("equations", []):
                raise ValueError(f"Equation failed readback: {n.id}")
        nodes = endpoints(p)
        paths = {e.id: route(p, e, nodes) for e in p.edges}
        gaps = crossovers.plan(p, paths)
        for e in p.edges:
            if e.id not in items or any(
                items[e.id].get(k) != getattr(e, k) for k in ("source", "target")
            ):
                raise ValueError(f"Invalid connection: {e.id}")
            actual_gaps = items[e.id].get("gaps", [])
            expected_gaps = gaps.get(e.id, ())
            if len(expected_gaps) != len(actual_gaps) or any(
                math.dist(fit.point(v.before), a) > 0.01 or math.dist(fit.point(v.after), b) > 0.01
                for v, (a, b) in zip(expected_gaps, actual_gaps)
            ):
                raise ValueError(f"Crossing clearance changed on readback: {e.id}")
            if e.start_at is not None or e.end_at is not None:
                path = items[e.id].get("route", [])
                expected = paths[e.id]
                if not path or any(
                    math.dist(path[i], fit.point(expected[i])) > 0.01 for i in (0, -1)
                ):
                    raise ValueError(f"Connector port changed on readback: {e.id}")
            if e.waypoints:
                saved = items[e.id].get("route", [])[1:-1]
                if len(saved) != len(e.waypoints) or any(
                    math.dist(a, fit.point(b)) > 0.01 for a, b in zip(saved, e.waypoints)
                ):
                    raise ValueError(f"Connector waypoints changed on readback: {e.id}")
            direction = "none" if not e.arrow else ("reverse" if e.reverse else "forward")
            if items[e.id].get("direction") != direction:
                raise ValueError(f"Arrow direction changed on readback: {e.id}")


Target = Literal["pptx", "drawio", "wps"]
TARGETS = get_args(Target)


def output_path(base, formats=None, *, default="pptx"):
    """Resolve the one destination before creating any files or directories."""
    base = Path(base)
    if not base.name or base.name in ("..", "."):
        raise ValueError("Choose a file name")
    # Older callers can still supply a one-element list.
    if formats is not None and not isinstance(formats, str):
        if not isinstance(formats, (tuple, list)) or len(formats) != 1:
            raise ValueError("Choose exactly one target: pptx, drawio or wps")
        formats = formats[0]
    suffix = base.suffix.lower()
    explicit = suffix in (".pptx", ".drawio")
    target = formats if formats is not None else (suffix[1:] if explicit else default)
    if target not in TARGETS:
        raise ValueError("Choose exactly one target: pptx, drawio or wps")
    extension = ".drawio" if target == "drawio" else ".pptx"
    if explicit:
        if suffix != extension:
            raise ValueError("File extension conflicts with the selected target")
        return base
    return base.with_name(base.name + extension)


def create(scene: Scene, base, formats=None, folder=".", *, default="pptx"):
    from .pipeline import approved

    path = output_path(base, formats, default=default)
    if path.exists():
        raise FileExistsError("Choose a new output file")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        file = Path(tmp) / path.name
        report = approved(scene, file, folder)
        publish(file, path)
    return {"mode": "file", "outputs": [{"path": str(path.resolve()), **report}]}


def modify(source, output, edits: list[Edit], expected: str):
    source, output = Path(source), Path(output)
    if not edits or backend(source) != backend(output):
        raise ValueError("Specify edits in the original format")
    if output.exists():
        raise FileExistsError("Use a fresh output file")
    if len({(e.page, e.id) for e in edits}) != len(edits):
        raise ValueError("Combine updates for each object")
    if digest(source) != expected:
        raise ValueError("Source changed. Inspect it again.")
    before = inspect(source)
    if any(i["code"] in {"ambiguous_page", "ambiguous_id"} for i in before["issues"]):
        raise ValueError("Ambiguous page or shape identities. Rename duplicate objects first.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        file = Path(tmp) / output.name
        backend(source).modify(source, file, edits)
        after = inspect(file)
        if digest(source) != expected:
            raise ValueError("Concurrent edit. Inspect again.")

        def index(d):
            return {(p["id"], item["id"]): item for p in d["pages"] for item in p["items"]}

        a, b = index(before), index(after)
        if a.keys() != b.keys():
            raise ValueError("Object set changed")
        changes = {(e.page, e.id): e for e in edits}
        moved = {key for key, e in changes.items() if e.x is not None or e.y is not None}
        for key, old in a.items():
            new = b[key]
            if key not in changes:
                if new.get("fonts") == [FONT] and "fonts" in old:
                    old = {**old, "fonts": [FONT]}
                if old["kind"] == "edge" and any(
                    (key[0], old[k]) in moved for k in ("source", "target")
                ):
                    old = {**old, **{k: new[k] for k in ("route", "bounds") if k in new}}
                if old != new:
                    raise ValueError(f"Unrelated change: {key}")
                continue
            e = changes[key]
            if e.text is not None and new.get("text") != e.text:
                raise ValueError("Text readback failed")
            for field in ("fill", "color"):
                requested = getattr(e, field)
                if requested and (new.get(field) or "").lower() != requested.lower():
                    raise ValueError(f"{field} readback failed")
            for i, pos in enumerate((e.x, e.y)):
                if pos is not None and abs(new["bounds"][i] - pos) > 0.01:
                    raise ValueError("Position readback failed")
            if key in moved and any(
                i["code"] == "outside_page" and i["object"] == "/".join(key)
                for i in after["issues"]
            ):
                raise ValueError("Outside page")

        def crossings(report):
            return {
                (i["object"], tuple(i["objects"]))
                for i in report["issues"]
                if i["code"] == "connector_through_text"
            }

        if crossings(after) - crossings(before):
            raise ValueError("Edit would route a connector through text. Revise the layout.")
        publish(file, output)
    return {"mode": "file", "path": str(output.resolve()), "edited": len(edits), **summary(after)}
