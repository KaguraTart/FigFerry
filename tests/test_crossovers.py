"""Geometric and file-level checks for crossing clearances and atomic crop frames."""

from itertools import pairwise
from zipfile import ZipFile

import pytest
from lxml import etree as ET
from PIL import Image
from pydantic import ValidationError

from figferry import core, crossovers, pipeline, projection, registration, review, routing
from figferry.model import Edit, Node, Scene, endpoints


def wires(*, reverse=False, stagger=False):
    return Scene.model_validate(
        {
            "width": 420,
            "height": 260,
            "pages": [
                {
                    "id": "routes",
                    "nodes": [
                        {
                            "id": k,
                            "kind": "rect",
                            "x": x,
                            "y": y,
                            "w": 30,
                            "h": 30,
                            "fill": "#7799CC",
                        }
                        for k, x, y in [
                            ("top", 165, 10),
                            ("bottom", 165, 220),
                            ("a", 10, 70),
                            ("b", 375, 70),
                            ("c", 10, 155),
                            ("d", 375, 155),
                        ]
                    ],
                    "edges": [
                        {
                            "id": "flow",
                            "source": "top",
                            "target": "bottom",
                            "dashed": True,
                            "start": "bottom",
                            "end": "top",
                            "reverse": reverse,
                            "width": 1.2,
                            "waypoints": [[180, 125], [220, 125], [220, 205], [180, 205]]
                            if stagger
                            else None,
                        },
                        {"id": "first", "source": "a", "target": "b"},
                        {"id": "second", "source": "c", "target": "d"},
                    ],
                    "review": {
                        "regions": [{"id": "whole", "bounds": [0, 0, 420, 260]}],
                        "arrows": {
                            "flow": ["bottom", "top"] if reverse else ["top", "bottom"],
                            "first": ["a", "b"],
                            "second": ["c", "d"],
                        },
                    },
                }
            ],
        }
    )


def conflicts(p):
    nodes = endpoints(p)
    paths = {e.id: routing.route(p, e, nodes) for e in p.edges}
    return list(review.connections(p, nodes, paths))


@pytest.mark.parametrize("fmt", ["pptx", "drawio"])
@pytest.mark.parametrize("reverse,stagger", [(False, False), (True, True)])
def test_two_native_gaps_preserve_terminals_and_direction(
    tmp_path, fmt, reverse, stagger, native_coordinates
):
    scene = wires(reverse=reverse, stagger=stagger)
    point = native_coordinates(scene, fmt)
    p = scene.pages[0]
    before = conflicts(p)
    assert [issue["code"] for issue in before] == ["connector_crossing"] * 2
    assert not crossovers.repair(p, before, endpoints(p))
    p.review.reference = "source.png"
    assert len(pipeline._fix_page(p, before, (420, 260), {})) == 2
    assert not conflicts(p)
    assert not list(review.semantics(p))
    assert set(p.edges[0].gap_at) == {"first", "second"}
    # Test serialization of an already verified plan without launching a GUI.
    path = tmp_path / ("routes." + fmt)
    core.backend(path).render(scene, path, tmp_path)
    raw = core.inspect(path)
    core.verify(scene, raw)
    items = {n["id"]: n for n in raw["pages"][0]["items"]}
    wire = items["flow"]
    assert wire["source"] == "top" and wire["target"] == "bottom"
    assert wire["direction"] == ("reverse" if reverse else "forward")
    assert len(wire["gaps"]) == 2
    assert wire["sections"] == (7 if stagger else 3)
    for key, (start, end) in zip(("first", "second"), wire["gaps"], strict=True):
        y = items[key]["route"][0][1]
        assert start[1] < y - 2 < y + 2 < end[1]
    if fmt == "pptx":
        with ZipFile(path) as z:
            x = ET.fromstring(z.read("ppt/slides/slide1.xml"))
        parts = x.findall(".//{*}cxnSp")
        assert len(parts) == wire["sections"] + 2
        for item in parts:
            assert all(item.find(".//{*}" + tag) is not None for tag in ("stCxn", "endCxn"))
        for key in x.findall(".//{*}sp"):
            if key.find(".//{*}cNvPr").get("name").startswith("jump:"):
                assert key.find("./{*}spPr/{*}noFill") is not None
                assert key.find("./{*}spPr/{*}ln/{*}noFill") is not None
    wire["gaps"][0][0][0] += 1
    with pytest.raises(ValueError, match="clearance"):
        core.verify(scene, raw)
    moved = tmp_path / ("moved." + fmt)
    core.modify(path, moved, [Edit(page="routes", id="top", y=point(0, 4)[1])], core.digest(path))
    cells = {n["id"]: n for n in core.inspect(moved)["pages"][0]["items"]}
    assert cells["flow"]["route"][0] == pytest.approx(point(180, 34), abs=0.002)
    assert cells["flow"]["route"][-1] == pytest.approx(point(180, 220), abs=0.002)
    assert len(cells["flow"]["gaps"]) == 2


def test_gap_does_not_clear_other_intersections():
    p = wires().pages[0]
    p.edges[0].gap_at = ["first"]
    (issue,) = conflicts(p)
    assert set(issue["objects"]) == {"second", "flow"}
    nodes = endpoints(p)
    paths = {e.id: routing.route(p, e, nodes) for e in p.edges}
    exposed = list(crossovers.visible(paths["flow"], crossovers.plan(p, paths)["flow"]))
    for a, b in exposed:
        assert not any(routing.crossing(a, b, c, d) for c, d in pairwise(paths["first"]))
    p.nodes[2].y = p.nodes[3].y = 5
    assert "connector_gap_unavailable" in {v["code"] for v in conflicts(p)}


def test_short_leg_at_arrowhead_cannot_be_cut():
    p = wires().pages[0]
    p.nodes[4].y = p.nodes[5].y = 201
    p.edges[0].gap_at = ["second"]
    issues = conflicts(p)
    assert sum(i["code"] == "connector_crossing" for i in issues) == 2
    assert any(i["code"] == "connector_gap_unavailable" for i in issues)


def test_third_line_close_to_an_opening_is_not_a_two_wire_pass():
    p = wires().pages[0]
    p.nodes[4].y = p.nodes[5].y = 72
    p.edges[0].gap_at = ["first"]
    issues = conflicts(p)
    assert sum(i["code"] == "connector_crossing" for i in issues) == 2
    assert any(i["code"] == "connector_gap_unavailable" for i in issues)
    p.edges[0].gap_at = []
    p.review.reference = "source.png"
    assert not crossovers.repair(p, conflicts(p), endpoints(p))


def test_passing_arrowhead_needs_clearance_too():
    p = wires().pages[0]
    p.nodes[3].x = 184
    p.edges[1].width = 2
    p.edges[0].gap_at = ["first"]
    assert any(v["code"] == "connector_gap_unavailable" for v in conflicts(p))


@pytest.mark.parametrize(
    "fields",
    [
        {"image_insets": (-1, 0, 0, 0)},
        {"image_insets": (20, 0, 15, 0)},
        {"image_insets": (0, 15, 0, 15)},
        {"rotation": 90},
        {"group": "set"},
    ],
)
def test_invalid_inner_crop_rejected(fields):
    spec = {
        "id": "detail",
        "kind": "image",
        "x": 25,
        "y": 30,
        "w": 35,
        "h": 30,
        "reason": "Texture crop",
        "image": "tile.png",
        "image_insets": (1, 1, 0, 0),
    }
    with pytest.raises(ValidationError, match="Image insets"):
        Node.model_validate(spec | fields)


def test_crop_must_fit_and_cannot_cover_a_passing_connector():
    p = wires().pages[0]
    n = Node(
        id="detail", kind="image", x=100, y=50, w=45, h=30, image="tile.png", reason="Texture crop"
    )
    p.nodes.append(n)
    original = n.model_copy()
    for box in [(100, 50, 45, 40), (100, 50, 120, 30), (105, 50, 40, 30)]:
        assert not projection.restore_bounds(p, n, box, (420, 260))
        assert original == n
    assert projection.restore_bounds(p, n, (100, 50, 45, 32), (420, 260))


@pytest.mark.parametrize("fmt", ["pptx", "drawio"])
def test_native_crop_branches_keep_distinct_measured_sites(tmp_path, fmt, native_coordinates):
    Image.new("RGB", (90, 60), "#C4C0EF").save(tmp_path / "sample.png")
    s = Scene.model_validate(
        {
            "width": 400,
            "height": 300,
            "pages": [
                {
                    "id": "main",
                    "nodes": [
                        {
                            "id": "sample",
                            "kind": "image",
                            "x": 120,
                            "y": 40,
                            "w": 90,
                            "h": 60,
                            "reason": "Cell texture",
                            "image": "sample.png",
                        },
                        {"id": "left", "x": 15, "y": 65, "w": 40, "h": 30},
                        {"id": "branch", "x": 120, "y": 180, "w": 30, "h": 30},
                    ],
                    "edges": [
                        {
                            "id": "feed",
                            "source": "left",
                            "target": "sample",
                            "start": "right",
                            "end": "left",
                        },
                        {
                            "id": "arm",
                            "source": "sample",
                            "target": "branch",
                            "start": "bottom",
                            "end": "top",
                            "waypoints": [[135, 100.5], [135, 150]],
                        },
                    ],
                    "review": {
                        "bounds": {"sample": [110, 40, 100, 60]},
                        "regions": [{"id": "main", "bounds": [0, 0, 400, 300]}],
                    },
                }
            ],
        }
    )
    p = s.pages[0]
    findings = [{"code": "bounds_mismatch", "objects": ["sample"]}]
    fixes = pipeline._fix_page(p, findings, (400, 300), {})
    assert [c["operation"] for c in fixes].count("align_crop_port") == 2
    assert not conflicts(p)
    s = Scene.model_validate_json(s.model_dump_json(exclude_defaults=True))
    path = tmp_path / ("branch." + fmt)
    core.create(s, path, folder=tmp_path)
    raw = core.inspect(path)
    core.verify(s, raw)
    items = {n["id"]: n for n in raw["pages"][0]["items"]}
    point = native_coordinates(s, fmt)
    assert items["feed"]["route"][-1] == point(110, 80)
    assert items["arm"]["route"] == [point(135, y) for y in (100, 150, 180)]
    moved = tmp_path / ("shifted." + fmt)
    core.modify(
        path, moved, [Edit(page="main", id="sample", x=point(118, 0)[0])], core.digest(path)
    )
    items = {n["id"]: n for n in core.inspect(moved)["pages"][0]["items"]}
    assert items["feed"]["route"][-1] == pytest.approx(point(118, 80), abs=0.002)
    assert items["arm"]["route"][0] == pytest.approx(point(143, 100), abs=0.002)


def test_new_frame_ports_do_not_move_an_obstructed_lead():
    p = wires().pages[0]
    n = p.nodes[3]
    n.kind, n.image, n.reason, n.image_insets = "image", "tile.png", "Cell texture", (2, 0, 0, 0)
    n.y += 10
    # Remove unrelated crossovers so the small label is the only obstacle.
    p.edges = p.edges[1:2]
    p.nodes.append(Node(id="label", x=235, y=82, w=10, h=5, text="1"))
    assert not registration.align_crop_ports(p, {"b"})
    p.nodes.pop()
    assert registration.align_crop_ports(p, {"b"})
    assert not registration.align_crop_ports(p, {"b"})


@pytest.mark.parametrize("other", ["missing", "flow", "second"])
def test_reject_ambiguous_gaps(other):
    data = wires().model_dump()
    edges = data["pages"][0]["edges"]
    edges[0]["gap_at"] = [other]
    if other == "second":
        edges[2]["gap_at"] = ["flow"]
    with pytest.raises(ValidationError):
        Scene.model_validate(data)


def test_unconfirmed_wires_are_not_automatic_candidates():
    p = wires().pages[0]
    p.review.reference = "source.png"
    p.review.arrows["flow"] = ("bottom", "top")
    assert not crossovers.repair(p, conflicts(p), endpoints(p))
    assert [i["code"] for i in review.semantics(p)] == ["wrong_direction"]


@pytest.mark.parametrize("fmt", ["drawio", "pptx"])
@pytest.mark.parametrize("insets", [(10, 0, 0, 0), (0, 7, 0, 0), (0, 0, 8, 3)])
def test_preserve_inner_crop_in_native_frame(tmp_path, fmt, insets, native_coordinates):
    x, y = 35, 40
    lft, top, right, bottom = insets
    w, h = 100 - lft - right, 55 - top - bottom
    Image.new("RGB", (w, h), "#C7F6ED").save(tmp_path / "crop.png")
    scene = Scene.model_validate(
        {
            "width": 350,
            "height": 230,
            "pages": [
                {
                    "id": "detail",
                    "nodes": [
                        {
                            "id": "sample",
                            "kind": "image",
                            "x": x + lft,
                            "y": y + top,
                            "w": w,
                            "h": h,
                            "image": "crop.png",
                            "reason": "Microscope detail",
                        },
                        {"id": "target", "x": 235, "y": 40, "w": 50, "h": 55},
                    ],
                    "edges": [{"id": "lead", "source": "sample", "target": "target"}],
                    "review": {
                        "bounds": {"sample": [x, y, 100, 55]},
                        "regions": [{"id": "area", "bounds": [0, 0, 350, 230]}],
                    },
                }
            ],
        }
    )
    p = scene.pages[0]
    assert projection.restore_bounds(p, p.nodes[0], p.review.bounds["sample"], (350, 230))
    assert p.nodes[0].image_insets == insets
    restored = Scene.model_validate_json(scene.model_dump_json(exclude_defaults=True))
    path = tmp_path / ("frame." + fmt)
    core.create(restored, path, folder=tmp_path)
    raw = core.inspect(path)
    core.verify(restored, raw)
    items = {n["id"]: n for n in raw["pages"][0]["items"]}
    point = native_coordinates(scene, fmt)
    assert items["sample"]["bounds"] == pytest.approx(point(x, y, 100, 55), abs=0.002)
    assert items["crop:sample"]["bounds"][2:] == pytest.approx(point(0, 0, w, h)[2:], abs=0.002)
    assert items["lead"]["route"][0] == pytest.approx(point(135, 67.5), abs=0.002)
    items["crop:sample"]["bounds"][0] += 2
    with pytest.raises(ValueError, match="crop shifted"):
        core.verify(restored, raw)
