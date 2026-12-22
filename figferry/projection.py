"""Compile projected objects into native editable groups on either backend."""

from .model import Node, Solid


def _shade(fill, amount):
    levels = bytes.fromhex(fill[1:])
    target = 255 if amount > 0 else 0
    return "#" + bytes(round(c + abs(amount) * (target - c)) for c in levels).hex().upper()


def _face(solid, name, points, fill):
    xs, ys = zip(*points)
    x, y = min(xs), min(ys)
    w, h = max(xs) - x, max(ys) - y
    return Node(
        id=solid.id + "." + name,
        kind="path",
        x=x,
        y=y,
        w=w,
        h=h,
        group=solid.id,
        fill=fill,
        stroke=solid.stroke,
        line_width=solid.line_width,
        points=[((u - x) / w, (v - y) / h) for u, v in points],
    )


def project(solid):
    """Draw back to front, with shared projected vertices for either handedness."""
    x, y, w, h = solid.front
    dx, dy = solid.offset

    def rectangle(key, step):
        return Node(
            id=solid.id + "." + key,
            group=solid.id,
            kind="rect",
            x=x + dx * step,
            y=y + dy * step,
            w=w,
            h=h,
            fill=solid.layer_fills[step - 1] if step and solid.layer_fills else solid.fill,
            stroke=solid.stroke,
            line_width=solid.line_width,
            text=solid.text if not step else "",
            size=solid.size,
            color=solid.color,
            bold=solid.bold,
        )

    if solid.kind == "stack":
        for step in range(solid.layers - 1, 0, -1):
            yield rectangle("layer" + str(step), step)
    else:
        u = x + w if dx > 0 else x
        v = y if dy < 0 else y + h
        cap = [(x, v), (x + w, v), (x + w + dx, v + dy), (x + dx, v + dy)]
        side = [(u, y), (u, y + h), (u + dx, y + h + dy), (u + dx, y + dy)]
        yield _face(solid, "cap", cap, solid.cap_fill or _shade(solid.fill, 0.48))
        yield _face(solid, "side", side, solid.side_fill or _shade(solid.fill, -0.24))
    yield rectangle("front", 0)


def expand(page):
    """Retain the input order of existing nodes, such as backgrounds and headings."""
    total = (
        len(page.nodes)
        + len(page.junctions)
        + sum(p.layers if p.kind == "stack" else 3 for p in page.solids)
    )
    if total > 5000:
        raise ValueError("Too many expanded nodes on this page")
    nodes = list(page.nodes)
    groups = {n.group for n in nodes if n.group}
    for s in page.solids:
        if s.id in groups:
            raise ValueError("Give each projected object its own group ID")
        groups.add(s.id)
        nodes.extend(project(s))
    for key, (x, y) in page.junctions.items():
        nodes.append(Node(id=key, kind="junction", x=x - 0.01, y=y - 0.01, w=0.02, h=0.02))
    return nodes


def restore_bounds(page, node, box, canvas):
    """Keep depth and layer spacing when correcting the measured front rectangle."""
    if node.image and abs(box[2] * node.h - box[3] * node.w) > 0.01 * box[3] * node.w:
        # Revising the crop requires the original pixels. Stretching it to fit
        # the former envelope can also put a connector guide inside the image.
        return False
    group = node.group
    parts = {n.id: n for n in page.nodes if n.group == group} if group else {}
    replacement = None
    if group and node.id == group + ".front" and node.kind == "rect":
        side, cap = parts.get(group + ".side"), parts.get(group + ".cap")
        back = parts.get(group + ".layer1")
        if side and cap and side.kind == cap.kind == "path" and len(parts) == 3:
            dx = side.w if side.x >= node.x else -side.w
            dy = cap.h if cap.y >= node.y else -cap.h
            replacement = Solid(id=group, front=box, offset=(dx, dy))
        elif (
            back
            and 2 <= len(parts) <= 32
            and all(group + f".layer{i}" in parts for i in range(1, len(parts)))
        ):
            replacement = Solid(
                id=group,
                kind="stack",
                front=box,
                layers=len(parts),
                offset=(back.x - node.x, back.y - node.y),
            )
    if replacement is None:
        node.x, node.y, node.w, node.h = box
        return True
    rebuilt = list(project(replacement))
    if any(n.x < 0 or n.y < 0 or n.x + n.w > canvas[0] or n.y + n.h > canvas[1] for n in rebuilt):
        return False
    for n in rebuilt:
        part = parts[n.id]
        part.x, part.y, part.w, part.h, part.points = n.x, n.y, n.w, n.h, n.points
    return True
