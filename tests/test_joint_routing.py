"""Regression cases with simultaneous feedback lanes and native movable elbows."""

from itertools import pairwise
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from figferry import channels, core, pipeline, review, routing, slides
from figferry.model import Design, Edge, Edit, Node, Page, Scene, endpoints


def node(key, x, y, w=36, h=24, **kwargs):
    return Node(id=key, x=x, y=y, w=w, h=h, **kwargs)


def corridor():
    # Each wall starts at a page boundary. There is no one- or two-bend escape.
    return Scene(
        width=400,
        height=240,
        pages=[
            Page(
                id="dense",
                nodes=[
                    node("left", 10, 100, text="A"),
                    node("right", 355, 100, text="B"),
                    node("m", 75, 0, 40, 160, text="x"),
                    node("n", 150, 78, 40, 162, text="y"),
                    node("q", 225, 0, 40, 160, text="z"),
                    node("w", 300, 78, 40, 162, text="w"),
                ],
                edges=[
                    Edge(
                        id="wire",
                        source="left",
                        target="right",
                        start="right",
                        end="left",
                        reverse=True,
                        dashed=True,
                    )
                ],
            )
        ],
    )


@pytest.mark.parametrize("fmt", ["pptx", "drawio"])
def test_alternating_walls_keep_direction_and_terminals(tmp_path, fmt, native_coordinates):
    raw = corridor()
    point = native_coordinates(raw, fmt)
    audit = pipeline.check(raw, tmp_path, fmt)
    assert len(audit["pages"][0]["findings"]) == 4
    fixed = pipeline.check(raw, tmp_path, fmt, repair=True)
    assert fixed["passed"] and not fixed["pages"][0]["findings"]
    assert not raw.pages[0].edges[0].waypoints
    s = Scene.model_validate(fixed["scene"])
    p = s.pages[0]
    edge = p.edges[0]
    assert edge.dashed and edge.reverse and len(edge.waypoints) >= 4
    pts = routing.route(p, edge)
    assert all(x == u or y == v for (x, y), (u, v) in pairwise(pts))
    assert all(not routing.hits(pts, n, edge.width / 2) for n in p.nodes[2:])
    f = tmp_path / ("route." + fmt)
    core.create(s, f)
    report = core.inspect(f)
    assert not report["issues"]
    saved = report["pages"][0]["items"][-1]
    assert saved["direction"] == "reverse"
    assert saved["source"] == "left" and saved["target"] == "right"
    assert len(saved["route"]) == len(pts)
    for left, right in zip(saved["route"], pts):
        assert left == pytest.approx(point(*right), abs=0.002)
    if fmt == "pptx":
        with ZipFile(f) as doc:
            xml = ElementTree.fromstring(doc.read("ppt/slides/slide1.xml"))
            parts = xml.findall(".//{*}cxnSp")
            assert len(parts) == len(pts) - 1
            for section in parts:
                assert section.find(".//{*}stCxn") is not None
                assert section.find(".//{*}endCxn") is not None
            assert len(xml.findall(".//{*}headEnd")) == 1
    after = tmp_path / ("moved." + fmt)
    core.modify(
        f,
        after,
        [
            Edit(page="dense", id="left", x=point(11, 0)[0]),
            Edit(page="dense", id="right", x=point(357, 0)[0]),
        ],
        core.digest(f),
    )
    moved = core.inspect(after)
    core.verify(s, moved)
    route = moved["pages"][0]["items"][-1]["route"]
    assert route[0][0] == pytest.approx(point(pts[0][0] + 1, 0)[0], abs=0.002)
    assert route[-1][0] == pytest.approx(point(pts[-1][0] + 2, 0)[0], abs=0.002)
    assert route[1:-1] == saved["route"][1:-1]
    route.pop(1)
    with pytest.raises(ValueError, match="waypoints changed"):
        core.verify(s, moved)


def test_unrelated_parallel_wires_need_separate_lanes(tmp_path):
    above = Edge(
        id="top",
        source="a",
        target="b",
        waypoints=[(28, 90), (318, 90)],
        start="bottom",
        end="bottom",
        width=2,
    )
    below = Edge(
        id="bottom",
        source="c",
        target="d",
        waypoints=[(28, 91), (318, 91)],
        start="top",
        end="top",
        width=2,
    )
    p = Page(
        id="pair",
        nodes=[node("a", 10, 5), node("b", 300, 5), node("c", 10, 140), node("d", 300, 140)],
        edges=[above, below],
    )
    s = Scene(width=360, height=180, pages=[p])
    initial = pipeline.check(s, tmp_path)
    assert [i["code"] for i in initial["pages"][0]["findings"]] == ["connector_overlap"]
    assert pipeline.check(s, tmp_path, repair=True)["passed"]
    below.waypoints = [(28, 93), (318, 93)]
    assert pipeline.check(s, tmp_path)["passed"]


def test_joint_solver_releases_competing_lanes():
    scene = corridor()
    p = scene.pages[0]
    p.nodes.extend([node("above", 10, 30, text="C"), node("below", 355, 30, text="D")])
    p.edges.append(Edge(id="u", source="above", target="below", dashed=True))
    result = channels.solve(p, (400, 240), {"wire", "u"})
    assert set(result) == {"wire", "u"}
    p.edges = list(result.values())
    nodes = endpoints(p)
    assert not list(
        review.connections(p, nodes, {e.id: routing.route(p, e, nodes) for e in p.edges})
    )
    a, b = [routing.route(p, e, nodes) for e in p.edges]
    assert all(
        not routing.crossing(x, y, u, v, clearance=0)
        for x, y in pairwise(a)
        for u, v in pairwise(b)
    )


def test_unroutable_wall_reports_findings(tmp_path):
    scene = corridor()
    scene.pages[0].nodes[2].h = scene.height
    result = core.create(scene, tmp_path / "wall.pptx")["outputs"][0]
    assert result["review"]["status"] == "needs_review"
    assert result["review"]["pages"][0]["findings"]
    assert list(tmp_path.iterdir()) == [tmp_path / "wall.pptx"]


def test_same_height_via_and_disconnected_link(tmp_path):
    s = corridor()
    p = s.pages[0]
    p.nodes = p.nodes[:2]
    p.edges[0] = Edge(
        id="line", source="left", target="right", start="bottom", end="bottom", via=(190, 190)
    )
    file = tmp_path / "equal.pptx"
    core.create(s, file)
    stored = core.inspect(file)["pages"][0]["items"][-1]
    assert [457.5, 427.5] in stored["route"]
    assert stored["direction"] == "forward"
    deck = slides.load(file)
    section = next(shape for shape in deck.slides[0].shapes if shape.name == "leg:1:line")
    link = section._element.find(".//{*}stCxn")
    link.getparent().remove(link)
    deck.save(file)
    with pytest.raises(ValueError, match="Broken connector"):
        core.inspect(file)


def test_no_motion_for_anchored_labels_and_fit_nearby_caption(tmp_path):
    p = Page(
        id="p",
        nodes=[
            node("label", 50, 30, 70, 16, kind="text", text="Alpha", size=13),
            node("caption", 50, 32, 70, 16, kind="text", text="Beta", size=13),
        ],
        review=Design(
            regions=[{"id": "all", "bounds": [0, 0, 200, 100]}], bounds={"label": (50, 30, 70, 16)}
        ),
    )
    s = Scene(width=200, height=100, pages=[p])
    r = pipeline.check(s, tmp_path, repair=True)
    assert r["passed"]
    moved = Scene.model_validate(r["scene"]).pages[0].nodes
    assert moved[0] == p.nodes[0] and moved[1].y > 46
    assert p.nodes[1].y == 32
    p.review.bounds["caption"] = (50, 32, 70, 16)
    assert not pipeline.check(s, tmp_path, repair=True)["passed"]


def test_waypoint_contract():
    with pytest.raises(ValueError, match="single connector"):
        Edge(id="wire", source="a", target="b", turn=True, waypoints=[(10, 20)])
    s = corridor()
    s.pages[0].edges[0].waypoints = [(401, 0)]
    with pytest.raises(ValueError, match="Outside canvas"):
        Scene.model_validate(s.model_dump())
