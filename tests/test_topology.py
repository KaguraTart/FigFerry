"""Synthetic traces use unrelated layouts, scales and signed projections."""

import asyncio
from zipfile import ZipFile

import pytest
from lxml import etree as ET
from PIL import Image, ImageDraw

from figferry import core, measure, pipeline, projection, review
from figferry.lease import Control
from figferry.model import Design, Edit, Page, Scene
from figferry.server import build


def traced(root, image, **kwargs):
    image.save(root / "source.png")
    return measure.measure(root, "source.png", trace=True, ocr="none", **kwargs)


@pytest.mark.parametrize(
    "mode,degree,count", [("tee", 3, 1), ("cross", 2, 0), ("dot", 4, 1), ("color", 2, 0)]
)
def test_junctions_are_not_crossings(tmp_path, mode, degree, count):
    im = Image.new("RGB", (360, 200), "white")
    d = ImageDraw.Draw(im)
    d.line((40, 100, 320, 100), fill="black", width=2)
    d.line(
        (180, 30, 180, 100 if mode == "tee" else 170),
        fill="red" if mode == "color" else "black",
        width=2,
    )
    if mode == "dot":
        d.ellipse((173, 93, 187, 107), fill="black")
    data = traced(tmp_path, im, width=180, crop=[16, 12, 328, 176])["topology"]
    assert len(data["junctions"]) == count
    assert len(data["paths"]) == degree
    if count:
        assert list(data["junctions"].values())[0] == pytest.approx([90, 50], abs=0.8)
    else:
        assert data["crossings"][0] == pytest.approx([90, 50], abs=0.8)


def test_parallel_dashed_strokes_do_not_create_false_links(tmp_path):
    im = Image.new("RGB", (360, 200), "white")
    d = ImageDraw.Draw(im)
    for y in (50, 55, 60):
        for x in range(40, 320, 8):
            d.line((x, y, x + 4, y), fill="red", width=2)
    data = traced(tmp_path, im)["topology"]
    assert not data["junctions"]
    assert len(data["paths"]) == 3 and all(p["dashed"] for p in data["paths"])


@pytest.mark.parametrize(
    "vertical,backward", [(False, False), (True, False), (False, True), (True, True)]
)
def test_arrow_tips(tmp_path, vertical, backward):
    im = Image.new("RGB", (360, 200), "white")
    d = ImageDraw.Draw(im)
    d.line((40, 100, 320, 100), fill="black", width=2)
    d.polygon([(320, 100), (310, 94), (310, 106)], fill="black")
    if backward:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if vertical:
        im = im.transpose(Image.Transpose.TRANSPOSE)
    p = traced(tmp_path, im)["topology"]["paths"][0]
    assert p["tips"] == ["start" if backward else "end"]


def shape(dx, dy, layers=0, k=1):
    im = Image.new("RGB", (330, 260), "white")
    d = ImageDraw.Draw(im)
    x, y, w, h = 88, 70, 80, 84
    if layers:
        for i in reversed(range(1, layers)):
            d.rectangle(
                (x + i * dx, y + i * dy, x + w + i * dx, y + h + i * dy),
                fill="#e0eff3",
                outline="black",
                width=k,
            )
    else:
        u, v = x + w if dx > 0 else x, y + h if dy > 0 else y
        d.polygon(
            [(x, v), (x + w, v), (x + w + dx, v + dy), (x + dx, v + dy)],
            fill="#e0eff3",
            outline="black",
            width=k,
        )
        d.polygon(
            [(u, y), (u + dx, y + dy), (u + dx, y + h + dy), (u, y + h)],
            fill="#98b8da",
            outline="black",
            width=k,
        )
    d.rectangle((x, y, x + w, y + h), fill="#badaff", outline="black", width=k)
    return im


@pytest.mark.parametrize(
    "dx,dy,layers", [(15, 11, 0), (15, -11, 0), (-15, 11, 0), (-15, -11, 0), (7, -5, 3), (-7, 5, 3)]
)
@pytest.mark.parametrize("weight", [1, 2])
def test_signed_faces_and_layers(tmp_path, dx, dy, layers, weight):
    result = traced(tmp_path, shape(dx, dy, layers, weight), width=165, crop=[20, 20, 240, 180])
    (projected,) = result["solids"]
    block = projected["solid"]
    assert block["front"] == pytest.approx([44, 35, 40, 42], abs=1)
    assert block["offset"] == pytest.approx([dx / 2, dy / 2], abs=0.5)
    assert block["kind"] == ("stack" if layers else "prism")
    assert block.get("layers", 0) == layers
    if layers == 0:
        assert block["cap_fill"] == "#E0EFF3" and block["side_fill"] == "#98B8DA"
    assert not result["topology"]["paths"]
    page = Page(id="p", solids=[block])
    assert len(page.nodes) == 3
    assert page.nodes[-1].id == block["id"] + ".front"
    assert all(n.group == block["id"] for n in page.nodes)


def test_thick_border_has_no_depth(tmp_path):
    im = Image.new("RGB", (340, 200), "white")
    ImageDraw.Draw(im).rectangle((35, 20, 290, 164), fill="lightblue", outline="black", width=4)
    assert not traced(tmp_path, im)["solids"]


def test_stroke_centres_and_distinct_paper_colours(tmp_path):
    data = traced(tmp_path, shape(-15, 11, k=2))
    block = data["solids"][0]["solid"]
    assert block["line_width"] == 2
    assert block["front"] == [89, 71, 79, 83]
    image = Image.new("RGB", (330, 260), "white")
    draw = ImageDraw.Draw(image)
    fills = ["#BADAFF", "#DAF8C9", "#FFF4DD"]
    for i in (2, 1, 0):
        x, y = 80 + i * 7, 90 - i * 5
        draw.rectangle((x, y, x + 80, y + 84), fill=fills[i], outline="black")
    sheets = traced(tmp_path, image)["solids"][0]["solid"]
    assert sheets["layer_fills"] == fills[1:]
    page = Page(id="p", solids=[sheets])
    assert [n.fill for n in page.nodes] == fills[::-1]
    with pytest.raises(ValueError, match="rear sheet"):
        Page(id="p", solids=[{**sheets, "layer_fills": fills}])


def assembly():
    return Scene.model_validate(
        {
            "width": 480,
            "height": 280,
            "pages": [
                {
                    "id": "sample",
                    "nodes": [
                        {"id": "endA", "kind": "rect", "x": 340, "y": 30, "w": 80, "h": 40},
                        {"id": "endB", "kind": "rect", "x": 340, "y": 210, "w": 80, "h": 40},
                    ],
                    "solids": [
                        {"id": "S", "front": [30, 111, 80, 66], "offset": [10, -8], "text": "A"}
                    ],
                    "junctions": {"fork": [215, 140]},
                    "edges": [
                        {
                            "id": "trunk",
                            "source": "S",
                            "target": "fork",
                            "arrow": False,
                            "start": "right",
                            "end": "left",
                        },
                        {
                            "id": "a",
                            "source": "fork",
                            "target": "endA",
                            "start": "top",
                            "end": "left",
                            "waypoints": [[215, 50]],
                        },
                        {
                            "id": "b",
                            "source": "fork",
                            "target": "endB",
                            "start": "bottom",
                            "end": "left",
                            "waypoints": [[215, 230]],
                        },
                    ],
                    "review": {
                        "regions": [{"id": "all", "bounds": [0, 0, 480, 280]}],
                        "texts": {"S.front": "A"},
                        "arrows": {"a": ["fork", "endA"], "b": ["fork", "endB"]},
                        "links": {"trunk": ["S", "fork"]},
                    },
                }
            ],
        }
    )


def test_both_formats_retain_native_bindings_and_group(tmp_path, native_coordinates):
    scene = assembly()
    assert scene == Scene.model_validate_json(scene.model_dump_json(exclude_defaults=True))
    for name in ("native.pptx", "native.drawio"):
        path = tmp_path / name
        point = native_coordinates(scene, path.suffix[1:])
        core.create(scene, path)
        core.verify(scene, core.inspect(path))
        moved = tmp_path / ("moved" + path.suffix)
        core.modify(
            path,
            moved,
            [
                Edit(page="sample", id="S", x=point(45, 0)[0]),
                Edit(page="sample", id="fork", x=point(250, 0)[0]),
            ],
            core.digest(path),
        )
        items = core.inspect(moved)["pages"][0]["items"]
        routes = {v["id"]: v["route"] for v in items if v.get("route")}
        for actual, x in zip(routes["trunk"], (135, 250), strict=True):
            assert actual == pytest.approx(point(x, 140), abs=0.002)
        for key in ("a", "b"):
            assert routes[key][0][0] == pytest.approx(point(250.01, 0)[0], abs=0.001)
    with ZipFile(tmp_path / "native.pptx") as archive:
        root = ET.fromstring(archive.read("ppt/slides/slide1.xml"))
    assert len(root.findall(".//{*}grpSp")) == 1
    assert not root.findall(".//{*}pic")
    lines = root.findall(".//{*}cxnSp")
    # One trunk and two elbows, each with two natively attached legs.
    assert len(lines) == 5
    fork = root.find(".//{*}cNvPr[@name='fork']").get("id")
    incident = 0
    for line in lines:
        for end in ("stCxn", "endCxn"):
            endpoint = line.find(".//{*}" + end)
            assert endpoint is not None
            incident += endpoint.get("id") == fork
    assert incident == 3


def test_review_shared_trunk():
    page = assembly().pages[0]
    page.review.reference = "ref.png"
    saved = page.review.model_copy(deep=True)
    page.review.links.clear()
    with pytest.raises(ValueError, match="links"):
        page.review.check_against(saved, page.id)
    assert [i["code"] for i in review.semantics(page)] == ["unchecked_branch_link"]
    page.review = saved
    page.edges.pop(0)
    image = Image.new("RGB", (480, 280), "white")
    report = review.review_page(page, (480, 280), original=image, rendered=image)
    assert {"incomplete_branch", "wrong_branch_link"} <= {f["code"] for f in report["findings"]}
    assert not report["regions"][0]["passed"] and report["whole"] is None
    assert report["diagnostic_reference"] == 1
    assert not report["passed"]


@pytest.mark.parametrize(
    "kind,offset", [("prism", (-9, 8)), ("prism", (16, -7)), ("stack", (-7, -5))]
)
def test_correcting_front_preserves_depth(kind, offset):
    solid = {"id": "block", "kind": kind, "front": [100, 90, 74, 36], "offset": offset, "text": "Y"}
    page = Page(id="check", solids=[solid])
    box = (120, 80, 90, 40)
    assert projection.restore_bounds(page, page.nodes[-1], box, (480, 270))
    assert page == Page(id="check", solids=[{**solid, "front": box}])
    assert not projection.restore_bounds(page, page.nodes[-1], (0, 0, 480, 270), (480, 270))
    assert page == Page(id="check", solids=[{**solid, "front": box}])


def test_trace_mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path / "state"))
    shape(-15, 11).save(tmp_path / "fixture.png")
    control = Control("test")
    try:
        server = build(tmp_path, control)
        result = asyncio.run(
            server.call_tool("trace_figure", {"reference": "fixture.png", "width": 165})
        )[1]
        assert result["solids"][0]["solid"]["offset"] == [-7.5, 5.5]
    finally:
        control.close()


def tree_image():
    im = Image.new("RGB", (500, 270), "white")
    d = ImageDraw.Draw(im)
    for box in [(30, 110, 110, 160), (340, 30, 440, 80), (340, 190, 440, 240)]:
        d.rectangle(box, fill="#DCE9FB", outline="black", width=2)
    d.line((110, 135, 203, 135), fill="black", width=2)
    d.line((203, 55, 203, 215), fill="black", width=2)
    for y in (55, 215):
        d.line((203, y, 338, y), fill="black", width=2)
        d.polygon([(338, y), (328, y - 5), (328, y + 5)], fill="black")
    return im


@pytest.mark.parametrize("scale", [1, 2, 4])
def test_image_to_native_fork(tmp_path, scale):
    im = tree_image().resize((500 * scale, 270 * scale), Image.Resampling.LANCZOS)
    data = traced(tmp_path, im, width=500)["topology"]
    assert len(data["junctions"]) == 1
    page = Page(
        id="branch",
        nodes=data["nodes"],
        junctions=data["junctions"],
        edges=[p["edge"] for p in data["paths"]],
    )
    assert len(page.edges) == 3
    assert [e.start for e in page.edges if e.arrow] == ["top", "bottom"]
    assert len({e.target for e in page.edges if e.arrow}) == 2
    (trunk,) = (e for e in page.edges if not e.arrow)
    assert all(e.source == trunk.target for e in page.edges if e.arrow)
    scene = Scene(width=500, height=270, pages=[page])
    path = tmp_path / "fork.pptx"
    core.create(scene, path)
    core.verify(scene, core.inspect(path))


@pytest.mark.parametrize("dx,dy,layers", [(7, -5, 3), (15, -11, 0)])
def test_projected_objects_in_large_jpeg(tmp_path, dx, dy, layers):
    image = shape(dx, dy, layers, 1 if layers else 2)
    image.resize((1320, 1040), Image.Resampling.LANCZOS).save(tmp_path / "scale.jpg", quality=82)
    data = measure.measure(tmp_path, "scale.jpg", width=330, trace=True, ocr="none")
    (candidate,) = data["solids"]
    solid = candidate["solid"]
    assert solid.get("layers", 0) == layers
    assert solid["offset"] == pytest.approx((dx, dy), abs=0.6)


def test_dashed_elbow_and_short_fork(tmp_path):
    im = Image.new("RGB", (560, 360), "white")
    d = ImageDraw.Draw(im)
    for x in range(61, 470, 8):
        d.line((x, 90, x + 4, 90), fill="red")
    for y in range(92, 235, 8):
        d.line((61, y, 61, y + 4), fill="red")
    d.line((270, 90, 270, 104), fill="red")
    d.polygon([(270, 104), (267, 98), (273, 98)], fill="red")
    data = traced(tmp_path, im)["topology"]
    assert len(data["junctions"]) == 1
    assert len(data["paths"]) == 3
    assert sum(bool(p["tips"]) for p in data["paths"]) == 1
    assert any(len(p["points"]) == 3 and p["dashed"] for p in data["paths"])


def test_single_tip_snaps_to_nearest_rail(tmp_path):
    im = Image.new("RGB", (850, 700), "white")
    d = ImageDraw.Draw(im)
    for y in [140, 146]:
        d.line((168, y, 692, y), fill="black")
    d.line((405, 30, 405, 143), fill="black")
    data = traced(tmp_path, im)["topology"]
    assert len(data["junctions"]) == 1
    assert len(data["paths"]) == 4
    assert sum("junction" in k for p in data["paths"] for k in p) == 3


def test_logical_endpoint_through_a_real_fork():
    scene = assembly()
    page = scene.pages[0]
    page.review = Design(
        regions=[
            {"id": "source", "bounds": [0, 0, 280, 280]},
            {"id": "east", "bounds": [280, 0, 200, 280]},
        ],
        arrows={"a": ("S", "endA"), "b": ("S", "endB")},
        links={"trunk": ("S", "fork")},
        via_links={"a": ["trunk"], "b": ["trunk"]},
    )
    assert not list(review.semantics(page))
    original = page.review.model_copy(deep=True)
    page.edges[1].reverse = True
    assert [i["code"] for i in review.semantics(page)] == ["wrong_direction"]
    pipeline._fix_page(page, list(review.semantics(page)), (480, 280), {})
    assert not page.edges[1].reverse
    page.edges[0].source = "endB"
    report = review.review_page(page, (480, 280), region="east")
    assert not report["passed"]
    assert "wrong_branch_link" in {f["code"] for f in report["findings"]}
    page.edges[0].source = "S"
    next(n for n in page.nodes if n.id == "fork").kind = "rect"
    assert {i["code"] for i in review.semantics(page)} == {"invalid_branch_path"}
    page.review.via_links.clear()
    with pytest.raises(ValueError, match="via_links"):
        page.review.check_against(original, "example")


def test_multiple_shared_hops_are_ordered_and_acyclic():
    data = {
        "regions": [{"id": "r", "bounds": [0, 0, 100, 80]}],
        "arrows": {"exit": ("start", "last")},
        "links": {"p": ("start", "a"), "q": ("b", "a"), "r": ("b", "c")},
        "via_links": {"exit": ["p", "q", "r"]},
    }
    plan = Design(**data)
    assert plan.branch_points("exit") == ["a", "b", "c"]
    assert plan.arrow_sites("exit") == ("c", "last")
    for invalid in (["p", "r"], ["p", "p"], ["unknown"]):
        with pytest.raises(ValueError, match="branch|revisits"):
            Design(**{**data, "via_links": {"exit": invalid}})
    with pytest.raises(ValueError, match="Unknown arrow"):
        Design(**{**data, "via_links": {"unseen": ["p"]}})
