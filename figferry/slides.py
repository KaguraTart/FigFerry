"""PowerPoint native object backend. All input coordinates are points."""

import math
from io import BytesIO
from zipfile import ZipFile

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_TICK_MARK
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

from . import FONT, equations
from .assets import raster
from .file_audit import arrow_info, elbow
from .model import SITES, endpoints, ports
from .routing import route

KINDS = {
    "junction": MSO_SHAPE.RECTANGLE,
    "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
    "rect": MSO_SHAPE.RECTANGLE,
    "path": MSO_SHAPE.RECTANGLE,
    "round": MSO_SHAPE.ROUNDED_RECTANGLE,
    "ellipse": MSO_SHAPE.OVAL,
    "diamond": MSO_SHAPE.DIAMOND,
}


def rgb(hex_color):
    return RGBColor.from_string(hex_color[1:].upper())


def paint(fill, color):
    if color:
        fill.solid()
        fill.fore_color.rgb = rgb(color)
    else:
        fill.background()


def fontify(font, size, color, bold):
    font.name = FONT
    font.size = Pt(size)
    font.color.rgb = rgb(color)
    font.bold = bold
    pr = font._element
    for tag in ("a:ea", "a:cs"):
        item = pr.find(qn(tag))
        if item is None:
            item = OxmlElement(tag)
            pr.insert_element_before(
                item, "a:cs", "a:sym", "a:hlinkClick", "a:hlinkMouseOver", "a:rtl", "a:extLst"
            )
        item.set("typeface", FONT)


def label(frame, n, text, header=False, expressions=None):
    frame.clear()
    frame.auto_size = MSO_AUTO_SIZE.NONE
    # The scene fixes all line breaks. Never let a host split a formula or a variable.
    frame.word_wrap = False
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Pt(0)
    for i, line in enumerate(text.split("\n")):
        p = frame.add_paragraph() if i else frame.paragraphs[0]
        p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[
            n.align
        ]
        p.space_after = Pt(0)
        parts = equations.SPAN.split(line) if expressions else [line]
        for j, part in enumerate(parts):
            if not part and len(parts) > 1:
                continue
            run = p.add_run()
            fontify(run.font, n.size, n.header_color if header else n.color, n.bold or header)
            if j % 2:
                equations.insert(p._p, part, expressions[part], run.font._element)
                p._p.remove(run._r)
            else:
                run.text = part


def freeform(shape, node):
    """Editable DrawingML path, in the node's own coordinate system."""
    props = shape._element.spPr
    geom = OxmlElement("a:custGeom")
    props.replace(props.find(qn("a:prstGeom")), geom)
    for name in ("avLst", "gdLst", "ahLst", "cxnLst"):
        geom.append(OxmlElement(f"a:{name}"))
    box = OxmlElement("a:rect")
    box.attrib.update({"l": "l", "t": "t", "r": "r", "b": "b"})
    geom.append(box)
    paths = OxmlElement("a:pathLst")
    geom.append(paths)
    path = OxmlElement("a:path")
    paths.append(path)
    path.attrib.update(
        {
            "w": "100000",
            "h": "100000",
            "fill": "norm" if node.fill else "none",
            "stroke": "1" if node.stroke else "0",
        }
    )
    for i, (x, y) in enumerate(node.points):
        item = OxmlElement("a:lnTo" if i else "a:moveTo")
        point = OxmlElement("a:pt")
        point.attrib.update({"x": str(round(x * 100000)), "y": str(round(y * 100000))})
        item.append(point)
        path.append(item)
    if node.fill:
        path.append(OxmlElement("a:close"))


def draw_node(shapes, n, folder, expressions=None):
    pos = tuple(Pt(i) for i in [n.x, n.y, n.w, n.h])
    if n.kind == "table":
        shape = shapes.add_table(len(n.cells), len(n.cells[0]), *pos)
        for r, row in enumerate(n.cells):
            for c, text in enumerate(row):
                cell = shape.table.cell(r, c)
                cell.margin_left = cell.margin_right = cell.margin_top = cell.margin_bottom = Pt(0)
                paint(cell.fill, (n.stroke or "#11796D") if not r else (n.fill or "#E2F5EF"))
                if n.grid_color:
                    props = cell._tc.get_or_add_tcPr()
                    for side in reversed("LRTB"):
                        ln = OxmlElement("a:ln" + side)
                        ln.set("w", str(Pt(n.line_width)))
                        fill = OxmlElement("a:solidFill")
                        clr = OxmlElement("a:srgbClr")
                        clr.set("val", n.grid_color[1:])
                        fill.append(clr)
                        ln.append(fill)
                        props.insert(0, ln)
                label(cell.text_frame, n, text, r == 0)
    elif n.kind == "bar":
        data = CategoryChartData()
        data.categories = list(n.values)
        data.add_series(n.id, list(n.values.values()))
        shape = shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, *pos, data)
        chart = shape.chart
        chart.has_legend = False
        chart.has_title = False
        chart.value_axis.minimum_scale = 0
        chart.value_axis.has_major_gridlines = False
        fontify(chart.font, n.size, n.color, n.bold)
        for axis in (chart.category_axis, chart.value_axis):
            axis.major_tick_mark = XL_TICK_MARK.NONE
            fontify(axis.tick_labels.font, n.size, n.color, n.bold)
        paint(chart.series[0].format.fill, n.fill or "#11796D")
    elif n.kind == "image":
        shape = shapes.add_picture(BytesIO(raster(folder, n)), *pos)
        shape._element.nvPicPr.cNvPr.set("descr", n.reason)
    else:
        shape = (
            shapes.add_textbox(*pos) if n.kind == "text" else shapes.add_shape(KINDS[n.kind], *pos)
        )
        paint(shape.fill, n.fill)
        if n.fill and n.opacity < 1:
            alpha = OxmlElement("a:alpha")
            alpha.set("val", str(round(n.opacity * 100000)))
            shape._element.spPr.find(qn("a:solidFill") + "/" + qn("a:srgbClr")).append(alpha)
        paint(shape.line.fill, n.stroke)
        if n.stroke:
            shape.line.width = Pt(n.line_width)
        if n.kind == "round":
            shape.adjustments[0] = 0.12 if n.radius is None else n.radius
        if n.kind == "path":
            freeform(shape, n)
        if n.dashed and n.stroke:
            shape.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        style = shape._element.find(qn("p:style"))
        if style is not None:
            shape._element.remove(style)
        if n.text:
            label(shape.text_frame, n, n.text, expressions=expressions)
    if n.rotation:
        shape.rotation = n.rotation
    shape.name = n.id
    return shape


def group_anchor(group, side=None, at=None):
    """PowerPoint tracks a member connection site when its group is dragged."""
    x, y, w, h = group.left, group.top, group.width, group.height
    name = "anchor:" + group.name
    if at is not None:
        # Keep the invisible member inside the group. Its edge midpoint is
        # the requested connection site, including after the group is resized.
        def interval(pos, length):
            center = round(at * length)
            radius = min(center, length - center)
            if radius == 0:
                return pos + min(center, length - 1), 1
            return pos + center - radius, 2 * radius

        if side in ("top", "bottom"):
            x, w = interval(x, w)
        else:
            y, h = interval(y, h)
        name += f":{side}:{at}"
    anchor = group.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    anchor.name = name
    anchor.fill.background()
    anchor.line.fill.background()
    style = anchor._element.find(qn("p:style"))
    if style is not None:
        anchor._element.remove(style)
    # Keep all user-facing labels and artwork in front.
    group._element.insert(2, anchor._element)
    return anchor


def render(scene, path, folder):
    path.write_bytes(serialize(scene, folder))


def _sections(page, slide, terminals, nodes):
    """Use bound, straight sections where the host would recompute a complex elbow."""
    for edge in page.edges:
        if edge.via:
            path = route(page, edge, nodes)
            if any(abs(path[0][axis] - path[-1][axis]) < 0.001 for axis in (0, 1)):
                from .channels import stabilize

                edge = stabilize(page, edge, nodes)
        if not edge.waypoints:
            yield edge
            continue
        source = edge.source
        # A single tiny transparent port at each specified bend. Both neighbours
        # use the same connection site, so dragging a bend keeps the path closed.
        for index, (x, y) in enumerate(edge.waypoints):
            key = f"joint:{index}:{edge.id}"
            anchor = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x) - 1, Pt(y), 2, 2)
            anchor.name = key
            anchor.fill.background()
            anchor.line.fill.background()
            style = anchor._element.find(qn("p:style"))
            if style is not None:
                anchor._element.remove(style)
            terminals[key] = anchor
            yield edge.model_copy(
                update={
                    "id": f"leg:{index}:{edge.id}",
                    "waypoints": None,
                    "source": source,
                    "target": key,
                    "end": "top",
                    "arrow": index == 0 and edge.arrow and edge.reverse,
                }
            )
            source = key
        yield edge.model_copy(
            update={
                "source": source,
                "waypoints": None,
                "arrow": edge.arrow and not edge.reverse,
            }
        )


def _join_sections(cells):
    """Recover each logical edge solely from the stored connections and their paths."""
    index = {item["id"]: item for item in cells}
    hidden = set()
    for edge in cells:
        if edge["kind"] != "edge" or ":" in edge["id"]:
            continue
        key = edge["id"]
        if f"leg:0:{key}" not in index:
            continue
        route = []
        source = None
        first = index[f"leg:0:{key}"]
        count = 0
        while (leg := index.get(f"leg:{count}:{key}")) is not None:
            tag = f"joint:{count}:{key}"
            if (
                tag not in index
                or index[tag]["kind"] != "node"
                or leg.get("target") != tag
                or not leg.get("source")
                or (source and leg["source"] != source)
                or leg.get("direction") not in (("none", "reverse") if count == 0 else ("none",))
                or len(leg.get("route", [])) != 2
                or (route and math.dist(route[-1], leg["route"][0]) > 0.01)
            ):
                raise ValueError(f"Broken connector section: {key}/{count}")
            route.extend(leg["route"][1:] if route else leg["route"])
            hidden.update((tag, leg["id"]))
            source = tag
            count += 1
        if (
            edge["source"] != source
            or len(edge["route"]) != 2
            or math.dist(route[-1], edge["route"][0]) > 0.01
        ):
            raise ValueError(f"Disconnected final section: {key}")
        edge.update(arrow_info(first["reverse"], edge["arrow"]))
        edge.update(source=first["source"], route=[*route, edge["route"][-1]], sections=count + 1)
    return [item for item in cells if item["id"] not in hidden]


def serialize(scene, folder):
    expressions = equations.compile_scene(scene)
    prs = Presentation()
    prs.slide_width = Pt(scene.width)
    prs.slide_height = Pt(scene.height)
    # The default template carries a 4:3 type even after changing the dimensions.
    prs._element.sldSz.set("type", "custom")
    prs.core_properties.author = ""
    prs.core_properties.last_modified_by = ""
    prs.core_properties.comments = ""
    for page in scene.pages:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.name = page.id
        paint(slide.background.fill, scene.background)
        nodes = endpoints(page)
        shapes = {}
        groups = {}
        for n in page.nodes:
            if n.group and n.group not in groups:
                groups[n.group] = slide.shapes.add_group_shape()
                groups[n.group].name = n.group
            tree = groups[n.group].shapes if n.group else slide.shapes
            shapes[n.id] = draw_node(tree, n, folder, expressions)
        shapes.update(groups)
        terminals = shapes.copy()
        anchors = {}

        def terminal(key, side, at):
            if key not in groups:
                return terminals[key]
            tag = (key, side if at is not None else None, at)
            if tag not in anchors:
                anchors[tag] = group_anchor(groups[key], side, at)
            return anchors[tag]

        sites = {e.id: ports(nodes[e.source], nodes[e.target], e) for e in page.edges}
        for e in _sections(page, slide, terminals, nodes):
            first, last = sites[e.id.split(":")[-1]]
            a = first if e.source in nodes else "top"
            b = last if e.target in nodes else "top"
            line = slide.shapes.add_connector(
                MSO_CONNECTOR.ELBOW if e.bend or e.turn or e.via else MSO_CONNECTOR.STRAIGHT,
                0,
                0,
                0,
                0,
            )
            line.name = e.id
            line.begin_connect(terminal(e.source, a, e.start_at), list(SITES).index(a))
            line.end_connect(terminal(e.target, b, e.end_at), list(SITES).index(b))
            # Ellipses have intermediate diagonal connection sites as well.
            for key, port, tag in ((e.source, a, "a:stCxn"), (e.target, b, "a:endCxn")):
                if key in nodes and nodes[key].kind == "ellipse":
                    line._element.find(".//" + qn(tag)).set("idx", str(2 * list(SITES).index(port)))
            style = line._element.find(qn("p:style"))
            if style is not None:
                line._element.remove(style)
            line.line.width = Pt(e.width)
            line.line.color.rgb = rgb(e.color)
            if e.dashed:
                line.line.dash_style = MSO_LINE_DASH_STYLE.DASH
            if e.under:
                shapes[e.under]._element.addprevious(line._element)
            if e.turn or e.via:
                geom = line._element.spPr.find(qn("a:prstGeom"))
                geom.set("prst", "bentConnector4" if e.via else "bentConnector2")
                if e.via:
                    guides = geom.find(qn("a:avLst"))
                    guides.clear()
                    for axis, coord in zip("xy", e.via):
                        start = getattr(line, "begin_" + axis)
                        span = getattr(line, "end_" + axis) - start
                        if not span:
                            raise ValueError(
                                "Four-segment routes require distinct x and y coordinates"
                            )
                        guide = OxmlElement("a:gd")
                        guide.set("name", "adj1" if axis == "x" else "adj2")
                        guide.set("fmla", f"val {round((Pt(coord) - start) * 100000 / span)}")
                        guides.append(guide)
            if e.arrow:
                end = OxmlElement("a:headEnd" if e.reverse else "a:tailEnd")
                for k in ("w", "len"):
                    end.set(k, e.head_size)
                end.set("type", "triangle")
                line._element.spPr.get_or_add_ln().append(end)
    from .typography import normalized

    stream = BytesIO()
    prs.save(stream)
    return normalized(stream.getvalue())


def load(path):
    with ZipFile(path) as z:
        if sum(x.file_size for x in z.infolist()) > 256_000_000:
            raise ValueError("Uncompressed presentation exceeds 256 MB")
    return Presentation(path if isinstance(path, BytesIO) else str(path))


def walk(shapes):
    for s in shapes:
        yield s
        if s.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(s.shapes)


def page_key(s):
    return s.name or f"slide-{s.slide_id}"


def solid_color(elem):
    color = elem.find(qn("a:solidFill") + "/" + qn("a:srgbClr"))
    return "#" + color.get("val") if color is not None else None


def _connector_path(shape):
    """Decode the editable DrawingML path, including flips and elbow guides."""
    geom = shape._element.spPr.find(qn("a:prstGeom"))
    if geom is None:
        return []
    kind = geom.get("prst")
    x, y = shape.begin_x.pt, shape.begin_y.pt
    u, v = shape.end_x.pt, shape.end_y.pt
    path = [(x, y)]
    if kind in ("bentConnector2", "bentConnector3", "bentConnector4", "bentConnector5"):
        guides = {}
        for gd in geom.iter(qn("a:gd")):
            key, _, value = gd.get("fmla", "").partition(" ")
            if key != "val" or not value.lstrip("-").isdigit():
                return []
            guides[gd.get("name")] = int(value) / 100000
        turns = int(kind[-1]) - 1
        a = x + (u - x) * guides.get("adj1", 0.5) if turns >= 2 else u
        b = y + (v - y) * guides.get("adj2", 0.5) if turns >= 3 else v
        c = x + (u - x) * guides.get("adj3", 0.5) if turns >= 4 else u
        path.extend([(a, y), (a, b), (c, b), (c, v)][:turns])
    elif kind not in ("line", "straightConnector1"):
        # Curves and arbitrary custom paths must not be audited as straight lines.
        return []
    path.append((u, v))
    if shape.rotation:
        angle = math.radians(shape.rotation)
        cos, sin = math.cos(angle), math.sin(angle)
        cx, cy = (x + u) / 2, (y + v) / 2
        path = [
            (cx + (i - cx) * cos - (j - cy) * sin, cy + (j - cy) * cos + (i - cx) * sin)
            for i, j in path
        ]
    return [[round(i, 3), round(j, 3)] for i, j in path]


def _group_space(group):
    """PowerPoint keeps child coordinates in a separate space after a group move."""
    transform = group._element.find(qn("p:grpSpPr") + "/" + qn("a:xfrm"))
    if transform is None or group.rotation:
        return None
    if any(transform.get(key) in ("1", "true") for key in ("flipH", "flipV")):
        return None
    offset, extent = transform.find(qn("a:chOff")), transform.find(qn("a:chExt"))
    if offset is None or extent is None:
        return None
    return [
        round(int(elem.get(key, "0")) / Pt(1), 3)
        for elem, key in ((offset, "x"), (offset, "y"), (extent, "cx"), (extent, "cy"))
    ]


def _text_style(shape):
    """Measure only unambiguous fixed-size, vertically centered text frames."""
    body = shape._element.find(qn("p:txBody") + "/" + qn("a:bodyPr"))
    if body is None or body.get("anchor") != "ctr":
        return {}
    styles = {(p.get("sz"), p.get("b")) for p in shape._element.iter(qn("a:rPr"))}
    alignments = {p.get("algn") for p in shape._element.iter(qn("a:pPr"))}
    if len(styles) != 1 or len(alignments) != 1:
        return {}
    size, bold = styles.pop()
    align = {"l": "left", "ctr": "center", "r": "right"}.get(alignments.pop())
    if not align or not size:
        return {}
    return {"font_size": int(size) / 100, "bold": bold in ("1", "true"), "align": align}


def inspect(path):
    prs = load(path)
    pages = []
    for slide in prs.slides:
        equations.expose_math(slide._element)
        shapes = list(walk(slide.shapes))
        ids = {str(s.shape_id): s.name for s in shapes}
        vertical_sites = {}
        for shape in shapes:
            geom = shape._element.find(qn("p:spPr") + "/" + qn("a:prstGeom"))
            if geom is not None:
                vertical_sites[str(shape.shape_id)] = (
                    "0",
                    "4" if geom.get("prst") == "ellipse" else "2",
                )
        for group in slide.shapes:
            if group.shape_type == MSO_SHAPE_TYPE.GROUP:
                for member in group.shapes:
                    tag = "anchor:" + group.name
                    if member.name == tag or member.name.startswith(tag + ":"):
                        ids[str(member.shape_id)] = group.name
        cells = []
        for s in shapes:
            kind = "node"
            obj = {
                "id": s.name,
                "native": s.shape_id,
                "nested": s._element.getparent().tag == qn("p:grpSp"),
                "bounds": [round(v.pt, 3) for v in (s.left, s.top, s.width, s.height)],
            }
            if obj["nested"]:
                group = s._element.getparent()
                parent = group.find(qn("p:nvGrpSpPr") + "/" + qn("p:cNvPr"))
                obj["parent"] = parent.get("name") if parent is not None else None
            if s._element.tag == qn("p:cxnSp"):
                kind = "edge"
                for key, tag in [("source", "a:stCxn"), ("target", "a:endCxn")]:
                    link = s._element.find(".//" + qn(tag))
                    obj[key] = ids.get(link.get("id")) if link is not None else None
                ends = [
                    s._element.spPr.find(qn("a:ln") + "/" + qn(t))
                    for t in ("a:headEnd", "a:tailEnd")
                ]
                obj.update(
                    arrow_info(*(e is not None and e.get("type", "none") != "none" for e in ends))
                )
                obj["route"] = _connector_path(s)
                # Automatic elbows are routed by the host from the bound sites.
                # Never use a diagonal approximation for their visible path.
                geom = s._element.spPr.find(qn("a:prstGeom"))
                start = s._element.find(".//" + qn("a:stCxn"))
                if (
                    len(obj["route"]) == 4
                    and start is not None
                    and not s.rotation
                    and geom.find(".//" + qn("a:gd")) is None
                ):
                    if start.get("idx") in vertical_sites.get(start.get("id"), ()):
                        first, last = obj["route"][0], obj["route"][-1]
                        obj["route"] = [first, *elbow(first, last, True), last]
                    obj["inferred_route"] = True
            elif s.has_table:
                kind = "table"
                obj["cells"] = [[c.text for c in row.cells] for row in s.table.rows]
            elif s.has_chart:
                kind = "chart"
            elif s.shape_type == MSO_SHAPE_TYPE.GROUP:
                kind = "group"
                obj["child_space"] = _group_space(s)
            elif s.shape_type == MSO_SHAPE_TYPE.PICTURE:
                kind = "image"
            elif s.has_text_frame:
                obj["text"] = s.text
                if s._element.find(".//" + equations.A14 + "m") is not None:
                    obj["text"], obj["equations"] = equations.read(s._element)
                    # PowerPoint chooses its own math typeface when saving an equation.
                    # Report both sets and keep the ordinary text audit independent.
                    for category, tag in (
                        ("equation_fonts", equations.M + "r"),
                        ("text_fonts", qn("a:r")),
                    ):
                        obj[category] = sorted(
                            {
                                font.get("typeface", "")
                                for run in s._element.iter(tag)
                                for face in ("a:latin", "a:ea", "a:cs")
                                for font in run.iter(qn(face))
                            }
                        )
                if obj["text"]:
                    obj.update(_text_style(s))
                if obj["text"] and s.rotation:
                    obj["rotation"] = s.rotation
                obj["fill"] = solid_color(s._element.spPr)
                colors = {solid_color(r) for r in s._element.iter(qn("a:rPr"))}
                obj["color"] = next(iter(colors)) if len(colors) == 1 else None
            if kind != "group":
                obj["fonts"] = sorted(
                    {
                        x.get("typeface", "")
                        for tag in ("a:latin", "a:ea", "a:cs")
                        for x in s._element.iter(qn(tag))
                    }
                )
                if s.has_chart:
                    obj["fonts"] = sorted(
                        {x.get("typeface", "") for x in s.chart._chartSpace.iter(qn("a:latin"))}
                    )
            obj["kind"] = kind
            cells.append(obj)
        pages.append({"id": page_key(slide), "items": _join_sections(cells)})
    return {"width": prs.slide_width.pt, "height": prs.slide_height.pt, "pages": pages}


def move(slide, shape, edit):
    if shape._element.getparent().tag == qn("p:grpSp") or shape.rotation:
        raise ValueError("Move unrotated top-level shapes only")
    old_x, old_y = shape.left, shape.top
    if edit.x is not None:
        shape.left = Pt(edit.x)
    if edit.y is not None:
        shape.top = Pt(edit.y)
    dx, dy = shape.left - old_x, shape.top - old_y
    attached = {str(shape.shape_id)}
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        attached.update(str(child.shape_id) for child in walk(shape.shapes))
    for line in slide.shapes:
        if line._element.tag != qn("p:cxnSp"):
            continue
        for side, tag in (("begin", "a:stCxn"), ("end", "a:endCxn")):
            connection = line._element.find(".//" + qn(tag))
            if connection is None or connection.get("id") not in attached:
                continue
            if line.rotation:
                raise ValueError("Cannot move a rotated connector safely")
            for axis, delta in (("x", dx), ("y", dy)):
                attr = side + "_" + axis
                setattr(line, attr, getattr(line, attr) + delta)


def modify(source, output, edits):
    prs = load(source)
    for edit in edits:
        if edit.text and equations.SPAN.search(edit.text):
            raise ValueError(
                "Use the PowerPoint equation editor or the source scene to insert math"
            )
        pages = [s for s in prs.slides if page_key(s) == edit.page]
        if len(pages) != 1:
            raise ValueError("Missing or ambiguous page")
        matches = [s for s in walk(pages[0].shapes) if s.name == edit.id]
        if len(matches) != 1:
            raise ValueError(f"Missing or ambiguous object: {edit.id}")
        shape = matches[0]
        if (
            shape.shape_type in (MSO_SHAPE_TYPE.GROUP, MSO_SHAPE_TYPE.PICTURE) or shape.has_table
        ) and all(v is None for v in (edit.text, edit.color, edit.fill)):
            move(pages[0], shape, edit)
            continue
        if not shape.has_text_frame:
            raise ValueError("Choose a text shape")
        if (edit.text is not None or edit.color) and shape._element.find(
            ".//" + equations.A14 + "m"
        ) is not None:
            raise ValueError(
                "Edit this formula in the PowerPoint equation editor or the source scene"
            )
        if edit.x is not None or edit.y is not None:
            move(pages[0], shape, edit)
        if edit.fill:
            paint(shape.fill, edit.fill)
        ps = shape.text_frame.paragraphs
        runs = [r for p in ps for r in p.runs]
        if edit.text is not None:
            if len(ps) != 1 or len(runs) > 1 or "\n" in edit.text:
                raise ValueError("Cannot safely replace rich or multiline text in place")
            r = runs[0] if runs else ps[0].add_run()
            r.text = edit.text
            r.font.name = FONT
            for tag in ("a:ea", "a:cs"):
                item = r.font._element.find(qn(tag))
                if item is None:
                    item = OxmlElement(tag)
                    r.font._element.insert_element_before(
                        item, "a:cs", "a:sym", "a:hlinkClick", "a:extLst"
                    )
                item.set("typeface", FONT)
            runs = [r]
        if edit.color:
            if not runs:
                raise ValueError("No text to recolor")
            for r in runs:
                r.font.color.rgb = rgb(edit.color)
    from .typography import normalized

    buffer = BytesIO()
    prs.save(buffer)
    output.write_bytes(normalized(buffer.getvalue()))
