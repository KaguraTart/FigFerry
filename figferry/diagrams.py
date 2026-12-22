"""Read, author and edit page-scoped mxGraph XML, including deflated pages."""

import base64
import zlib
from urllib.parse import quote, unquote
from xml.etree import ElementTree as ET

from defusedxml.ElementTree import fromstring

from . import FONT, crossovers, projection
from .assets import raster
from .file_audit import arrow_info, elbow, join_sections
from .model import endpoints, ports, site_ratio
from .routing import route

SCALE = 4 / 3
LIMIT = 48 * 1024 * 1024


def px(value):
    return f"{value * SCALE:.5f}".rstrip("0").rstrip(".")


def style(**keys):
    return "".join(f"{key}={value};" for key, value in keys.items())


def vertex(root, key, parent, text, attrs, x, y, w, h):
    cell = ET.SubElement(root, "mxCell", id=key, parent=parent, vertex="1", value=text, style=attrs)
    ET.SubElement(
        cell, "mxGeometry", x=px(x), y=px(y), width=px(w), height=px(h), **{"as": "geometry"}
    )
    return cell


def text_style(n):
    return style(
        html=0,
        whiteSpace="wrap" if "\n" in n.text else "nowrap",
        fontFamily=FONT,
        fontColor=n.color,
        fontSize=px(n.size),
        fontStyle=int(n.bold),
        align=n.align,
        verticalAlign="middle",
        spacing=0,
    )


def draw_data(root, n, parent, x, y):
    vertex(root, n.id, parent, "", "group;", x, y, n.w, n.h)
    if n.kind == "table":
        w = n.w / len(n.cells[0])
        h = n.h / len(n.cells)
        for row, items in enumerate(n.cells):
            for col, label in enumerate(items):
                fill = (n.stroke or "#11796D") if row == 0 else n.fill or "#E2F5EF"
                cell_style = (
                    n if row else n.model_copy(update={"color": n.header_color, "bold": True})
                )
                fmt = text_style(cell_style) + style(
                    fillColor=fill,
                    strokeColor=n.grid_color or "#FFFFFF",
                    strokeWidth=px(n.line_width) if n.grid_color else "1",
                )
                vertex(root, f"{n.id}:cell:{row}:{col}", n.id, label, fmt, col * w, row * h, w, h)
    else:
        w = n.w / len(n.values)
        for i, (label, v) in enumerate(n.values.items()):
            bar = (n.h - n.size * 3) * v / max(n.values.values())
            top = n.h - bar - n.size * 1.5
            if bar > 0:
                vertex(
                    root,
                    f"{n.id}:bar:{i}",
                    n.id,
                    "",
                    style(fillColor=n.fill or "#11796D", strokeColor="none"),
                    (i + 0.18) * w,
                    top,
                    0.64 * w,
                    bar,
                )
            for tag, val, offset in [
                ("label", label, n.h - n.size * 1.5),
                ("value", f"{v:g}", top - n.size * 1.5),
            ]:
                vertex(
                    root,
                    f"{n.id}:{tag}:{i}",
                    n.id,
                    val,
                    "text;" + text_style(n) + style(fillColor="none", strokeColor="none"),
                    i * w,
                    offset,
                    w,
                    n.size * 1.5,
                )


def stencil(n):
    """Store a custom path as an editable draw.io stencil in cell style."""
    root = ET.Element("shape", w="100", h="100", aspect="variable", strokewidth="inherit")
    foreground = ET.SubElement(root, "foreground")
    path = ET.SubElement(foreground, "path")
    for i, (x, y) in enumerate(n.points):
        ET.SubElement(path, "line" if i else "move", x=f"{x * 100:.5f}", y=f"{y * 100:.5f}")
    if n.fill:
        ET.SubElement(path, "close")
    ET.SubElement(foreground, ("fillstroke" if n.stroke else "fill") if n.fill else "stroke")
    xml = quote(ET.tostring(root, encoding="unicode"), safe="~()*!.'-_").encode()
    blob = zlib.compress(xml)[2:-4]
    return "shape=stencil(" + base64.b64encode(blob).decode() + ");"


def render(scene, path, folder):
    doc = ET.Element("mxfile", host="FigFerry")
    for original in scene.pages:
        p = crossovers.expand(projection.image_frames(original))
        diagram = ET.SubElement(doc, "diagram", id=p.id, name=p.id)
        model = ET.SubElement(
            diagram,
            "mxGraphModel",
            grid="0",
            page="1",
            pageScale="1",
            pageWidth=px(scene.width),
            pageHeight=px(scene.height),
            background=scene.background,
        )
        root = ET.SubElement(model, "root")
        ET.SubElement(root, "mxCell", id="0")
        ET.SubElement(root, "mxCell", id="1", parent="0")
        origins = {}
        for n in p.nodes:
            if n.group and n.group not in origins:
                members = [s for s in p.nodes if s.group == n.group]
                gx = min(m.x for m in members)
                gy = min(m.y for m in members)
                origins[n.group] = (gx, gy)
                vertex(
                    root,
                    n.group,
                    "1",
                    "",
                    "group;",
                    gx,
                    gy,
                    max(m.x + m.w for m in members) - gx,
                    max(m.y + m.h for m in members) - gy,
                )
            ox, oy = origins.get(n.group, (0, 0))
            x, y = n.x - ox, n.y - oy
            parent = n.group or "1"
            if n.kind in ("table", "bar"):
                draw_data(root, n, parent, x, y)
                continue
            if n.kind == "image":
                data = base64.b64encode(raster(folder, n)).decode()
                attrs = "shape=image;imageAspect=0;image=data:image/png," + data + ";"
            else:
                prefix = {
                    "triangle": "triangle;direction=north;",
                    "diamond": "rhombus;",
                    "ellipse": "ellipse;",
                    "text": "text;",
                }.get(n.kind, "")
                if n.kind == "path":
                    prefix = stencil(n)
                attrs = (
                    prefix
                    + text_style(n)
                    + style(
                        fillOpacity=round(n.opacity * 100),
                        rounded=int(n.kind == "round"),
                        arcSize=12 if n.radius is None else n.radius * 100,
                        dashed=int(n.dashed),
                        strokeColor=n.stroke or "none",
                        strokeWidth=px(n.line_width),
                        fillColor=n.fill or "none",
                    )
                )
            if n.rotation:
                attrs += style(rotation=n.rotation)
            cell = vertex(root, n.id, parent, n.text, attrs, x, y, n.w, n.h)
            if n.reason:
                cell.set("rasterReason", n.reason)
        nodes = endpoints(p)
        layers = {c.get("id"): c for c in root}
        for e in p.edges:
            a, b = ports(nodes[e.source], nodes[e.target], e)
            sx, sy = site_ratio(a, e.start_at)
            tx, ty = site_ratio(b, e.end_at)
            st = style(
                edgeStyle="orthogonalEdgeStyle" if e.bend else "none",
                rounded=0,
                html=0,
                dashed=int(e.dashed),
                strokeColor=e.color,
                strokeWidth=px(e.width),
                startArrow="block" if e.arrow and e.reverse else "none",
                endArrow="block" if e.arrow and not e.reverse else "none",
                startFill=1,
                exitPerimeter=0,
                entryPerimeter=0,
                endFill=1,
                exitX=sx,
                exitY=sy,
                entryX=tx,
                entryY=ty,
                fontFamily=FONT,
            )
            edge = ET.SubElement(
                root,
                "mxCell",
                id=e.id,
                parent="1",
                edge="1",
                source=e.source,
                target=e.target,
                style=st,
            )
            geo = ET.SubElement(edge, "mxGeometry", relative="1", **{"as": "geometry"})
            if e.via or e.turn or e.waypoints:
                waypoints = route(p, e, nodes)[1:-1]
                points = ET.SubElement(geo, "Array", **{"as": "points"})
                for x, y in waypoints:
                    ET.SubElement(points, "mxPoint", x=px(x), y=px(y))
            if e.under:
                root.remove(edge)
                root.insert(list(root).index(layers[e.under]), edge)
    ET.ElementTree(doc).write(path, encoding="utf-8", xml_declaration=True)


def load(path):
    if path.stat().st_size > LIMIT:
        raise ValueError("Large diagram")
    doc = fromstring(path.read_bytes(), forbid_dtd=True)
    if doc.tag != "mxfile" or not doc.findall("diagram"):
        raise ValueError("Expected mxfile with at least one page")
    remaining = LIMIT
    for p in doc.findall("diagram"):
        if p.find("mxGraphModel") is None:
            raw = base64.b64decode("".join((p.text or "").split()), validate=True)
            decoder = zlib.decompressobj(-15)
            chunk = decoder.decompress(raw, remaining + 1)
            if len(chunk) > remaining or not decoder.eof or decoder.unused_data:
                raise ValueError("Invalid or oversized compressed page")
            remaining -= len(chunk)
            model = fromstring(unquote(chunk.decode("ascii"), errors="strict"), forbid_dtd=True)
            p.text = None
            p.append(model)
        if p.find("mxGraphModel/root") is None:
            raise ValueError("Unrecognized diagram layout")
    return doc


def page_key(page):
    return page.get("id") or page.get("name")


def children(page):
    for wrapper in page.find("mxGraphModel/root"):
        cell = wrapper if wrapper.tag == "mxCell" else wrapper.find("mxCell")
        if cell is None:
            continue
        yield wrapper.get("id") or cell.get("id"), cell, wrapper


def _terminal(cell, opts, items, ref, side):
    endpoint = items.get(cell.get(ref))
    if endpoint is None:
        point = cell.find(f"mxGeometry/mxPoint[@as='{ref}Point']")
        if point is None:
            return None, False
        return [float(point.get(axis, "0")) / SCALE for axis in "xy"], False
    if endpoint.get("nested") or endpoint.get("rotation"):
        return None, False
    x, y, w, h = endpoint["bounds"]
    # A free perimeter attachment defaults to a ray from the terminal center.
    # Its exact clipping against the terminal depends on the host shape.
    inferred = opts.get(side + "Perimeter") != "0" or not all(side + axis in opts for axis in "XY")
    return [
        x + w * float(opts.get(side + "X", "0.5")),
        y + h * float(opts.get(side + "Y", "0.5")),
    ], inferred


def _connector_path(cell, opts, items):
    """Use explicit points and port constraints, never the bounding-box diagonal."""
    style = opts.get("edgeStyle", "none")
    if style not in ("none", "orthogonalEdgeStyle") or opts.get("curved") == "1":
        return [], False
    start, infer_start = _terminal(cell, opts, items, "source", "exit")
    end, infer_end = _terminal(cell, opts, items, "target", "entry")
    if not start or not end:
        return [], False
    points = [
        [float(p.get(axis, "0")) / SCALE for axis in "xy"]
        for p in cell.findall("mxGeometry/Array[@as='points']/mxPoint")
    ]
    automatic = style == "orthogonalEdgeStyle"
    if automatic:
        if points:
            return [], False
        # mxGraph may recompute these elbows on opening the document.
        vertical = (
            float(opts["exitY"]) in (0, 1)
            if "exitY" in opts
            else abs(end[1] - start[1]) > abs(end[0] - start[0])
        )
        points = elbow(start, end, vertical)
    path = [start, *points, end]
    return [[round(x, 3), round(y, 3)] for x, y in path], automatic or infer_start or infer_end


def inspect(path):
    doc = load(path)
    pages = []
    for p in doc.findall("diagram"):
        items = []
        edges = []
        model = p.find("mxGraphModel")
        for uid, c, owner in children(p):
            st = c.get("style", "")
            opts = dict(s.split("=", 1) for s in st.split(";") if "=" in s)
            if c.get("edge") == "1":
                item = {"kind": "edge", "source": c.get("source"), "target": c.get("target")}
                item.update(
                    arrow_info(
                        opts.get("startArrow", "none") != "none",
                        opts.get("endArrow", "classic") != "none",
                    )
                )
                edges.append((item, c, opts))
            elif c.get("vertex") == "1":
                kind = (
                    "group" if st.startswith("group;") else ("image" if "image" in opts else "node")
                )
                geo = c.find("mxGeometry")
                if geo is None:
                    raise ValueError(f"Missing geometry for {uid}")
                item = {
                    "kind": kind,
                    "text": owner.get("label", c.get("value", "")),
                    "nested": c.get("parent") != "1",
                    "fill": opts.get("fillColor"),
                    "color": opts.get("fontColor"),
                    "fonts": [opts["fontFamily"]] if "fontFamily" in opts else [],
                    "bounds": [
                        round(float(geo.get(k, "0")) / SCALE, 3)
                        for k in ("x", "y", "width", "height")
                    ],
                }
                if item["nested"]:
                    item["parent"] = c.get("parent")
                if opts.get("rotation"):
                    item["rotation"] = float(opts["rotation"])
                if (
                    item["text"]
                    and opts.get("fontSize")
                    and opts.get("verticalAlign") == "middle"
                    and opts.get("align") in ("left", "center", "right")
                    and opts.get("html") == "0"
                ):
                    item.update(
                        font_size=float(opts["fontSize"]) / SCALE,
                        align=opts["align"],
                        bold=bool(int(opts.get("fontStyle", "0")) & 1),
                    )
            else:
                continue
            item["id"] = uid
            items.append(item)
        # An edge behind another item can occur first in the XML.
        nodes = {item["id"]: item for item in items if item["kind"] != "edge"}
        for edge, cell, opts in edges:
            edge["route"], inferred = _connector_path(cell, opts, nodes)
            if inferred:
                edge["inferred_route"] = True
        pages.append(
            {
                "id": page_key(p),
                "width": float(model.get("pageWidth", "0")) / SCALE,
                "height": float(model.get("pageHeight", "0")) / SCALE,
                "items": join_sections(items)
                if any(i["id"].startswith("jump:") for i in items)
                else items,
            }
        )
    return {"pages": pages}


def modify(source, output, edits):
    doc = load(source)
    for e in edits:
        pages = [p for p in doc.findall("diagram") if page_key(p) == e.page]
        if len(pages) != 1:
            raise ValueError("Missing or ambiguous page")
        matches = [(cell, owner) for uid, cell, owner in children(pages[0]) if uid == e.id]
        if len(matches) != 1:
            raise ValueError(f"Missing or ambiguous object: {e.id}")
        c, owner = matches[0]
        st = c.get("style", "")
        move_group = st.startswith("group;") and all(v is None for v in (e.text, e.color, e.fill))
        if c.get("vertex") != "1" or (st.startswith("group;") and not move_group) or "image=" in st:
            raise ValueError("Choose a text or shape cell")
        changes = {}
        if e.x is not None or e.y is not None:
            geo = c.find("mxGeometry")
            if c.get("parent") != "1" or geo is None or geo.get("relative") == "1":
                raise ValueError("Move absolute, top-level shapes only")
            for key in ("x", "y"):
                if getattr(e, key) is not None:
                    geo.set(key, px(getattr(e, key)))
        if e.text is not None:
            if "html=1" in st:
                raise ValueError("Cannot safely replace HTML labels")
            owner.set("value" if owner is c else "label", e.text)
            changes["fontFamily"] = FONT
        if e.fill:
            changes["fillColor"] = e.fill
        if e.color:
            changes["fontColor"] = e.color
        parts = [s for s in st.split(";") if s and s.partition("=")[0] not in changes]
        c.set("style", "".join(s + ";" for s in parts) + style(**changes))
    for page in doc.findall("diagram"):
        for _, cell, owner in children(page):
            if not owner.get("label", cell.get("value", "")):
                continue
            st = cell.get("style", "")
            attrs = [s for s in st.split(";") if s and s.partition("=")[0] != "fontFamily"]
            cell.set("style", "".join(s + ";" for s in attrs) + style(fontFamily=FONT))
    ET.ElementTree(doc).write(output, encoding="utf-8", xml_declaration=True)
