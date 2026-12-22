"""Check routes read back from native files in page coordinates."""

from math import dist
from types import SimpleNamespace

from .routing import hits


def arrow_info(start, end):
    direction = {
        (True, True): "both",
        (True, False): "reverse",
        (False, True): "forward",
        (False, False): "none",
    }[start, end]
    return {"direction": direction, "arrow": start or end, "reverse": start and not end}


def _gap_matches(anchor, a, b):
    x, y, w, h = anchor["bounds"]
    if anchor.get("nested") or anchor.get("rotation") or min(w, h) <= 0:
        return False
    sites = ((x, y + h / 2), (x + w, y + h / 2)) if w > h else ((x + w / 2, y), (x + w / 2, y + h))
    return any(dist(a, u) < 0.01 and dist(b, v) < 0.01 for u, v in (sites, sites[::-1]))


def join_sections(cells):
    """Recover endpoints, bends, and open intervals from the actual native sections."""
    index = {item["id"]: item for item in cells}
    hidden = set()
    for edge in cells:
        if edge["kind"] != "edge" or ":" in edge["id"]:
            continue
        key = edge["id"]
        if f"leg:0:{key}" not in index:
            continue
        sections = []
        while (leg := index.get(f"leg:{len(sections)}:{key}")) is not None:
            sections.append(leg)
        sections.append(edge)
        route = []
        gaps = []
        for i, (leg, nxt) in enumerate(zip(sections, sections[1:])):
            tag = leg.get("target")
            jump = tag == f"jump:{i}:{key}"
            if (
                (not jump and tag != f"joint:{i}:{key}")
                or tag not in index
                or index[tag]["kind"] != "node"
                or nxt.get("source") != tag
                or not leg.get("source")
                or leg.get("direction") not in (("none", "reverse") if i == 0 else ("none",))
                or len(leg.get("route", [])) != 2
                or len(nxt.get("route", [])) != 2
            ):
                raise ValueError(f"Broken connector section: {key}/{i}")
            if i == 0:
                route.append(leg["route"][0])
            before, after = leg["route"][-1], nxt["route"][0]
            if jump:
                if not _gap_matches(index[tag], before, after):
                    raise ValueError(f"Unbound crossing clearance: {key}/{i}")
                gaps.append([before, after])
            elif dist(before, after) > 0.01:
                raise ValueError(f"Disconnected connector section: {key}/{i}")
            else:
                route.append(before)
            hidden.update((tag, leg["id"]))
        first = sections[0]
        if edge.get("reverse"):
            raise ValueError(f"Unexpected arrow at internal joint: {key}")
        edge.update(arrow_info(first["reverse"], edge["arrow"]))
        edge.update(
            source=first["source"], route=[*route, edge["route"][-1]], sections=len(sections)
        )
        if gaps:
            edge["gaps"] = gaps
    return [item for item in cells if item["id"] not in hidden]


def elbow(a, b, vertical):
    """Estimate the two turns of an automatic elbow between connection sites."""
    if vertical:
        y = (a[1] + b[1]) / 2
        return [[a[0], y], [b[0], y]]
    x = (a[0] + b[0]) / 2
    return [[x, a[1]], [x, b[1]]]


def _label(item, index):
    from .layout import text_size

    x, y, w, h = item["bounds"]
    rotation = item.get("rotation", 0)
    # Restrict the check to the ink area of aligned, fixed-size labels.
    if not rotation and item.get("align") and 0 < item.get("font_size", 0) <= 400:
        tw, th = text_size(item["text"], item["font_size"], item.get("bold", False))
        if tw <= w:
            x += (w - tw) * {"left": 0, "center": 0.5, "right": 1}[item["align"]]
            y += max(0, (h - th) / 2)
            w, h = tw, min(h, th)

    # PowerPoint groups have a child origin and extent. mxGraph groups
    # translate children from a local (0, 0) origin without scaling.
    lineage = {item["id"]}
    while item.get("nested"):
        item = index.get(item.get("parent"))
        if not item or item["kind"] != "group" or item["id"] in lineage or item.get("rotation"):
            return None
        lineage.add(item["id"])
        gx, gy, gw, gh = item["bounds"]
        space = item.get("child_space", (0, 0, gw, gh))
        if not space or not space[2] or not space[3]:
            return None
        sx, sy = gw / space[2], gh / space[3]
        x, y = gx + (x - space[0]) * sx, gy + (y - space[1]) * sy
        w, h = w * sx, h * sy
    return SimpleNamespace(x=x, y=y, w=w, h=h, rotation=rotation, lineage=lineage)


def findings(data):
    """Port the unrelated-object test in Invoke-AuditFigure to bound polylines."""
    issues = []
    for page in data["pages"]:
        items = page["items"]
        edges = [e for e in items if e.get("route") and not e.get("nested")]
        if not edges:
            continue
        index = {item["id"]: item for item in items}
        labels = {}
        for item in items:
            if (item.get("text") or "").strip() and item.get("bounds"):
                label = _label(item, index)
                if label:
                    labels[item["id"]] = label
        for edge in edges:
            endpoints = {edge.get("source"), edge.get("target")}
            route = edge["route"]
            x, y = zip(*route)
            left, right, top, bottom = min(x), max(x), min(y), max(y)
            for name, label in labels.items():
                if not endpoints.isdisjoint(label.lineage):
                    continue
                if not label.rotation and (
                    right <= label.x
                    or bottom <= label.y
                    or left >= label.x + label.w
                    or top >= label.y + label.h
                ):
                    continue
                if not hits(route, label, margin=-min(1.5, label.w / 8, label.h / 8)):
                    continue
                kind = "Estimated" if edge.get("inferred_route") else "Stored"
                issues.append(
                    {
                        "severity": "error",
                        "code": "connector_through_text",
                        "object": f"{page['id']}/{edge['id']}",
                        "objects": [edge["id"], name],
                        "evidence": f"{kind} route of {edge['id']} enters the text area of {name}.",
                        "correction": "Change the connector ports or assign an elbow lane around the label.",
                        "acceptance": "Confirm that every segment clears the text in the new preview.",
                    }
                )
                if len(issues) >= 300:
                    return issues
    return issues
