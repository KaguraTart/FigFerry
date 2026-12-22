"""Read-only Reviewer. Port of Scientific Illustrator's regional and whole-figure checks."""

from itertools import pairwise
from math import dist

from . import comparison, crossovers, layout, routing
from .model import endpoints

LIMITS = {"geometry": 0.95, "connectors": 0.95, "reference": 0.90}


def finding(code, objects, evidence, correction, acceptance, severity="error"):
    return {
        "code": code,
        "severity": severity,
        "objects": objects,
        "evidence": evidence,
        "correction": correction,
        "acceptance": acceptance,
    }


def label(n):
    if n.cells:
        return "\n".join("\t".join(row) for row in n.cells)
    if n.values:
        return "\n".join(n.values)
    return n.text


def direction(e):
    if not e.arrow:
        return None
    return (e.target, e.source) if e.reverse else (e.source, e.target)


def tiled(nodes, canvas):
    """Measure the union of the crop frames. Do not double-count stacked images."""
    limit = canvas[0] * canvas[1] * 0.85
    if sum(n.w * n.h for n in nodes) < limit:
        return False
    ys = sorted((n.y, n.y + n.h, n.x, n.x + n.w) for n in nodes)
    xs = sorted({x for n in nodes for x in (n.x, n.x + n.w)})
    area = 0.0
    for left, right in pairwise(xs):
        bottom = 0.0
        for a, b, x1, x2 in ys:
            if x1 < right and x2 > left:
                area += (right - left) * max(0, b - max(bottom, a))
                bottom = max(bottom, b)
        if area >= limit:
            return True
    return False


def semantics(page):
    plan = page.review
    if not plan:
        return
    nodes = {n.id: n for n in page.nodes}
    edges = {e.id: e for e in page.edges}
    groups = {}
    for n in page.nodes:
        if n.group:
            groups.setdefault(n.group, []).append(n)
    for key in sorted(
        ((plan.texts.keys() | plan.bounds.keys()) - groups.keys() | plan.rasters.keys())
        - nodes.keys()
    ):
        yield finding(
            "missing_node",
            [key],
            "Required node missing",
            "Restore this editable node.",
            "The named node exists.",
        )
    # Group labels are transcribed in drawing order, including each non-empty child once.
    # Individual child requirements remain independent of the group check.
    for key, members in groups.items():
        if key not in plan.texts:
            continue
        actual = "\n".join(filter(None, map(label, members)))
        if actual != plan.texts[key]:
            yield finding(
                "wrong_text",
                [key, *(n.id for n in members if label(n))],
                f"Expected {plan.texts[key]!r}, found {actual!r}",
                "Correct the component labels in source order.",
                "Every line of group text matches the transcription.",
            )
    for key, n in nodes.items():
        actual = label(n)
        if key in plan.texts and actual != plan.texts[key]:
            yield finding(
                "wrong_text",
                [key],
                f"Expected {plan.texts[key]!r}, found {actual!r}",
                "Restore the exact source text.",
                "Text matches the design verbatim.",
            )
        elif plan.reference and actual and key not in plan.texts and n.group not in plan.texts:
            yield finding(
                "unchecked_text",
                [key],
                "No source transcription for this label",
                "Transcribe the label from the reference.",
                "Every label has a source.",
            )
        if plan.reference and n.image and not plan.rasters.get(key, "").strip():
            yield finding(
                "unchecked_raster",
                [key],
                "Missing decomposition note",
                "Separate editable elements and declare the remaining atomic crop.",
                "Only one irreducible field remains in the image.",
            )
    for key, expected in plan.links.items():
        e = edges.get(key)
        if not e or e.arrow or {e.source, e.target} != set(expected):
            yield finding(
                "wrong_branch_link",
                [key],
                f"Expected a plain link between {expected}",
                "Restore both terminals without an arrowhead.",
                "Shared trunk is connected.",
            )
    for key in plan.arrows:
        expected = plan.arrow_sites(key)
        if key in plan.via_links:
            wrong = [
                point
                for point in plan.branch_points(key)
                if point not in nodes or nodes[point].kind != "junction"
            ]
            if wrong:
                yield finding(
                    "invalid_branch_path",
                    [key, *wrong],
                    f"Arrow {key} leaves its trunk through a missing or non-junction object",
                    "Use a verified junction for every internal branch point.",
                    "The full source-to-arrow path is bound through junctions.",
                )
        e = edges.get(key)
        if e is None:
            yield finding(
                "missing_arrow",
                [key],
                f"Missing {expected}",
                "Restore the missing native connector.",
                "Both terminals are bound.",
            )
        elif direction(e) != expected:
            code = "wrong_direction" if {e.source, e.target} == set(expected) else "wrong_endpoints"
            yield finding(
                code,
                [key],
                f"Expected {expected}, found {direction(e)}",
                "Restore the intended arrow with bound endpoints.",
                "Source and target match the reference in order.",
            )
    for key, e in edges.items():
        if (
            plan.reference
            and not e.arrow
            and key not in plan.links
            and any(k in nodes and nodes[k].kind == "junction" for k in (e.source, e.target))
        ):
            yield finding(
                "unchecked_branch_link",
                [key],
                "Unverified junction segment",
                "Record the source segment in review.links.",
                "The branch trunk has two verified terminals.",
            )
        if plan.reference and e.arrow and key not in plan.arrows:
            yield finding(
                "unchecked_arrow",
                [key],
                "No source direction for this arrow",
                "Trace its arrowhead on the original.",
                "Every arrow has a source pair.",
            )


def connections(page, nodes, routes):
    neighbours = {}
    for e in page.edges:
        for key, other in ((e.source, e.target), (e.target, e.source)):
            if nodes[key].kind == "junction":
                neighbours.setdefault(key, set()).add(other)
    for n in page.nodes:
        if n.kind == "junction" and len(neighbours.get(n.id, ())) < 3:
            yield finding(
                "incomplete_branch",
                [n.id],
                "Fewer than three distinct neighbours",
                "Restore missing branches or use a waypoint for a bend.",
                "Each junction has at least three neighbours.",
            )
    # Limit pair work on very dense diagrams. A partial audit can never authorize publication.
    work = 0
    seen = []
    runs = {}
    intervals = crossovers.plan(page, routes)
    strokes = {}
    panel_ids = routing.panels(page)
    for e in page.edges:
        path = routes[e.id]
        gaps = intervals.get(e.id, ())
        for other_id in sorted(set(e.gap_at) - {gap.other for gap in gaps}):
            yield finding(
                "connector_gap_unavailable",
                [e.id, other_id],
                "The intersection is missing, crowded, diagonal or too close to a tip.",
                "Recheck the two paths and remove stale gap requests before rerouting.",
                "Both native segments have space to land outside the crossing.",
            )
        strokes[e.id] = list(crossovers.visible(path, gaps))
        runs[e.id] = list(routing.straight_runs(path))
        work += len(page.nodes) + len(seen)
        if work > 4_000_000:
            yield finding(
                "review_incomplete",
                [e.id],
                "Too many connector pairs",
                "Split this page into smaller diagrams.",
                "Review all pairs.",
            )
            return
        if sum(dist(a, b) for a, b in pairwise(path)) < 1.5 and e.arrow:
            yield finding(
                "connector_too_short",
                [e.id],
                "Less than 1.5 pt for the arrow",
                "Separate endpoints.",
                "The arrowhead fits between objects.",
            )
        # A moved terminal can overtake its last guide. The IDs still match but
        # the arrow then points back out of the object it should enter.
        if e.waypoints or e.via:
            for key, leg in ((e.source, path[:2]), (e.target, path[-2:])):
                n = nodes[key]
                if n.kind == "junction" or key in panel_ids:
                    continue
                if routing.hits(leg, n, margin=-min(0.75, n.w / 4, n.h / 4)):
                    yield finding(
                        "connector_inside_terminal",
                        [e.id, key],
                        f"Terminal segment {leg} crosses inside {key}",
                        "Move the adjacent guide outside the attachment face.",
                        "The connector approaches its site from outside the object.",
                    )
        for n in routing.obstacles(page, e, nodes, panel_ids):
            if not routing.hits(path, n, margin=-min(0.75, n.w / 4, n.h / 4)):
                continue
            text = bool(n.text or n.cells)
            yield finding(
                "connector_through_text" if text else "connector_through_object",
                [e.id, n.id],
                f"Route {path} enters {n.id}",
                "Change connection sites or use a clear return lane.",
                "Route clears the unrelated object and keeps its terminals.",
            )
        for other in seen:
            # Undirected graph links can intentionally cross (e.g. a bipartite matching).
            if not (e.arrow or other.arrow) or {e.source, e.target} & {other.source, other.target}:
                continue
            hit = next(
                (
                    p
                    for a, b in strokes[e.id]
                    for c, d in strokes[other.id]
                    if (p := routing.crossing(a, b, c, d))
                ),
                None,
            )
            if hit is not None:
                yield finding(
                    "connector_crossing",
                    [e.id, other.id],
                    f"Unrelated paths cross at {hit[0]:.2f}, {hit[1]:.2f}",
                    "Route one connector in a separate lane.",
                    "No interior crossing remains.",
                )
            elif shared := routing.shared_lane(
                runs[e.id], runs[other.id], (e.width + other.width) / 2
            ):
                yield finding(
                    "connector_overlap",
                    [e.id, other.id],
                    f"Unrelated strokes overlap near {shared[0]:.2f}, {shared[1]:.2f}",
                    "Separate parallel routes by at least half their combined stroke widths.",
                    "Each unrelated arrow is independently visible.",
                )
        seen.append(e)


def bounds_score(n, target):
    # Intersection over union, evaluated at the original point scale.
    x, y, w, h = target
    overlap = max(0, min(x + w, n.x + n.w) - max(x, n.x)) * max(
        0, min(y + h, n.y + n.h) - max(y, n.y)
    )
    return overlap / (w * h + n.w * n.h - overlap)


def inside(box, n):
    x, y, w, h = box
    return x <= n.x + n.w / 2 <= x + w and y <= n.y + n.h / 2 <= y + h


def score(ids, issues, shapes, lines, expected, match, frames=None):
    relevant = [i for i in issues if not i["objects"] or ids.intersection(i["objects"])]
    bad_shapes, bad_edges = set(), set()
    for item in relevant:
        code = item["code"]
        if code.startswith("connector_") or code in (
            "wrong_direction",
            "wrong_endpoints",
            "wrong_branch_link",
            "invalid_branch_path",
            "unchecked_branch_link",
        ):
            bad_edges.update(item["objects"])
        elif code.startswith("repeated_series_") or code in (
            "text_collision",
            "text_overflow",
            "outside_regions",
        ):
            bad_shapes.update(item["objects"])
    measured = ids & shapes.keys()
    frames = shapes if frames is None else frames
    points = [
        bounds_score(frames[key], expected[key])
        for key in sorted(ids & frames.keys() & expected.keys())
    ]
    layout_score = 1 - len(bad_shapes & measured) / len(measured) if measured else 1.0
    edges = ids & lines.keys()
    metrics = {
        "geometry": min(layout_score, sum(points) / len(points)) if points else layout_score,
        "connectors": 1 - len(bad_edges & edges) / len(edges) if edges else 1.0,
        "reference": match,
    }
    below = [k for k, v in metrics.items() if v is not None and v < LIMITS[k]]
    errors = [i["id"] for i in relevant if i["severity"] == "error"]
    return {
        "passed": not errors and not below,
        "scores": metrics,
        "measured": {"nodes": len(measured), "bounds": len(points), "connectors": len(edges)},
        "failed_thresholds": below,
        "errors": errors,
        "objects": len(ids),
    }


def review_page(
    page,
    canvas,
    readback=(),
    original=None,
    rendered=None,
    region=None,
    *,
    folder=None,
    preview_error=None,
):
    plan = page.review
    boxes = plan.bounds if plan else {}
    nodes = endpoints(page)
    shapes = {n.id: n for n in page.nodes}
    routes = {e.id: routing.route(page, e, nodes) for e in page.edges}
    issues = [*semantics(page), *layout.findings(page, *canvas)]
    images = [n for n in page.nodes if n.image]
    if folder is not None and original is not None:
        for n in images:
            # Check decoded pixels, including renamed copies placed in tiny frames.
            if comparison.reference(folder, n.image) == original:
                issues.append(
                    finding(
                        "whole_reference",
                        [n.id],
                        "The embedded image contains the entire reference.",
                        "Rebuild labels, shapes, tables, charts and connectors as native objects.",
                        "Crop only an irreducible photo or texture from the original.",
                    )
                )
    if images and (
        tiled(images, canvas) or (plan and plan.reference and len(images) == len(shapes))
    ):
        issues.append(
            finding(
                "raster_page",
                [n.id for n in images],
                "The page is entirely images or crops cover at least 85% of it.",
                "Separate editable elements from irreducible crops.",
                "Native objects carry the diagram structure.",
            )
        )
    for i, issue in enumerate(connections(page, nodes, routes)):
        if i >= 300:
            issues.append(
                finding(
                    "review_incomplete",
                    [],
                    "More than 300 routing conflicts",
                    "Repair conflicts and rerun.",
                    "All conflicts checked.",
                )
            )
            break
        issues.append(issue)
    known = {(i["code"], tuple(i["objects"])) for i in issues}
    for item in readback:
        if (
            item["code"] == "connector_through_text"
            and (item["code"], tuple(item["objects"])) not in known
        ):
            issues.append({**item, "severity": "error"})
        elif item["code"] == "verify_font":
            issues.append(
                finding(
                    "wrong_font",
                    [item["object"].split("/", 1)[1]],
                    "Font readback differs",
                    "Set Microsoft YaHei.",
                    "Font matches.",
                )
            )
    for key, box in boxes.items():
        if key in nodes and bounds_score(nodes[key], box) < LIMITS["geometry"]:
            actual = nodes[key]
            evidence = f"Expected frame {box}, measured {(actual.x, actual.y, actual.w, actual.h)}"
            action = "Restore the reference frame."
            face = shapes.get(key + ".front")
            if (
                key not in shapes
                and face is not None
                and face.group == key
                and bounds_score(face, box) >= LIMITS["geometry"]
            ):
                evidence += f". The expected box matches {face.id} alone."
                action = (
                    f"Remeasure the source. Use {face.id} for the front face and {key} for "
                    "the union including depth or layers. Keep the original inventory for "
                    "comparison and confirm any new measurements independently."
                )
            issues.append(
                finding(
                    "bounds_mismatch",
                    [key],
                    evidence,
                    action,
                    "Frame IoU reaches 0.95.",
                    "warning",
                )
            )
    if preview_error is not None:
        issues.append(
            finding(
                "preview_unavailable",
                [],
                preview_error,
                "Check the renderer before the next task.",
                "Visual comparison available.",
            )
        )
        original = None
    if original is not None:
        if rendered is None:
            raise ValueError("Source comparison requires a fresh render")
        if not all(comparison.same_aspect(im, canvas) for im in (original, rendered)):
            issues.append(
                finding(
                    "wrong_aspect",
                    [],
                    "Reference, preview and canvas do not have the same aspect ratio",
                    "Scale the canvas proportionally.",
                    "Aspect ratios agree.",
                )
            )
        else:
            for edge in page.edges:
                missing = comparison.missing_leg(rendered, routes[edge.id], edge, canvas)
                if missing:
                    issues.append(
                        finding(
                            "connector_render_mismatch",
                            [edge.id],
                            f"Expected connector stroke absent on {missing} in the render.",
                            "Inspect the rendered path and choose different ports or guides.",
                            "The rendered line follows the planned lane.",
                        )
                    )
    elif plan and plan.reference and preview_error is None:
        raise ValueError("Missing reference image")
    if plan and not region:
        uncovered = [
            key for key, n in shapes.items() if not any(inside(r.bounds, n) for r in plan.regions)
        ]
        if uncovered:
            issues.append(
                finding(
                    "outside_regions",
                    uncovered,
                    "Unreviewed object centers",
                    "Add or enlarge a region.",
                    "Regions cover all objects.",
                )
            )
    for index, issue in enumerate(issues):
        issue["id"] = f"{page.id}.{index + 1}"

    def assess(ids, box):
        match = (
            comparison.similarity(original, rendered, box, canvas) if original is not None else None
        )
        # A group has a measurable outer frame but is not an extra drawn shape.
        result = score(ids, issues, shapes, routes, boxes, match, nodes)
        if "reference" in result["failed_thresholds"]:
            result["correction"] = (
                "Compare the source and preview at the same scale. "
                "Check labels, palette, positions, silhouettes and connector lanes."
            )
        return result

    regions = []
    if plan:
        # Without a source position a missing object could belong to any region.
        unlocated = (
            (plan.texts.keys() - nodes.keys()) | (plan.rasters.keys() - shapes.keys())
        ) - boxes.keys()
        expected_edges = {**plan.arrows, **plan.links}
        unlocated.update(
            key
            for key, (a, b) in expected_edges.items()
            if key not in routes and a not in nodes and b not in nodes
        )
        for r in plan.regions:
            if region and r.id != region:
                continue
            keys = {key for key, n in nodes.items() if inside(r.bounds, n)}
            keys.update(n.group for n in page.nodes if n.group in plan.texts and n.id in keys)
            keys.update(unlocated)
            keys.update(e.id for e in page.edges if e.source in keys or e.target in keys)
            keys.update(k for k, (a, b) in expected_edges.items() if a in keys or b in keys)
            # A failed or missing trunk must also block the destination region.
            before_paths = keys.copy()
            for key, links in plan.via_links.items():
                if key in before_paths or not before_paths.isdisjoint(links):
                    keys.add(key)
                    keys.update(links)
            for key, (x, y, w, h) in boxes.items():
                a, b, c, d = r.bounds
                if a <= x + w / 2 <= a + c and b <= y + h / 2 <= b + d:
                    keys.add(key)
            regions.append({"id": r.id, **assess(keys, r.bounds)})
    if region and not regions:
        raise ValueError("Select an existing review region")
    whole = None
    diagnostic_reference = None
    if not region and all(r["passed"] for r in regions):
        whole = assess(
            set(nodes) | set(routes) | {k for i in issues for k in i["objects"]}, (0, 0, *canvas)
        )
    elif (
        not region
        and original is not None
        and all(comparison.same_aspect(im, canvas) for im in (original, rendered))
    ):
        # A visual comparison can help localize a failure, but cannot approve a draft.
        diagnostic_reference = comparison.similarity(original, rendered, (0, 0, *canvas), canvas)
    return {
        "page": page.id,
        "regions": regions,
        "whole": whole,
        "diagnostic_reference": diagnostic_reference,
        "findings": issues,
        "passed": regions[0]["passed"] if region else bool(whole and whole["passed"]),
    }
