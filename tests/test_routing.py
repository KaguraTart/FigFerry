from itertools import pairwise
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from figferry import diagrams, slides
from figferry.model import Edge, Node, Page, Scene, endpoints
from figferry.routing import crossing, detour, hits, obstacles, panels, route


def box(name, x, y, w=40, h=30, **attrs):
    return Node(id=name, x=x, y=y, w=w, h=h, **attrs)


def test_clip_open_rectangle():
    n = box("label", 10, 10, 20, 4)
    assert hits([(15, 0), (15, 25)], n)
    assert hits([(0, 5), (10, 5), (25, 13)], n)
    assert not hits([(0, 10), (50, 10)], n)  # along the edge
    assert not hits([(0, 20), (20, 0)], n)  # touches one corner
    assert not hits([(0, 12), (10, 12)], n)
    assert hits([(0, 9), (50, 9)], n, margin=1.5)
    assert not hits([(0, 11), (50, 11)], n, margin=-1.5)
    assert hits([(0, 12), (50, 12)], n, margin=-10)  # keep very thin labels visible
    n.rotation = 90
    assert hits([(0, 5), (50, 5)], n)
    assert not hits([(12, 0), (12, 25)], n)


def test_strict_crossing():
    a, b = (0, 10), (20, 10)
    assert crossing(a, b, (4, 0), (16, 20)) == (10, 10)
    assert crossing(a, b, (20, 10), (30, 0)) is None
    assert crossing(a, b, (10, 10), (30, 10)) is None
    assert crossing(a, b, (1, 0), (1, 20)) is None
    assert crossing(b, a, (1, 0), (1, 20), clearance=0) == (1, 10)


def test_backdrop_exemption_does_not_exempt_its_content():
    e = Edge(id="line", source="a", target="b")
    p = Page(
        id="p",
        nodes=[
            box("a", 20, 80),
            box("b", 280, 80),
            box("panel", 100, 20, 100, 160, fill="#EEEEFF"),
            box("title", 110, 20, text="Title"),
            box("child", 110, 100, text="Check"),
        ],
        edges=[e],
    )
    panel_ids = panels(p)
    assert panel_ids == {"panel"}
    assert [n.id for n in obstacles(p, e, endpoints(p), panel_ids)] == ["title", "child"]


@pytest.mark.parametrize(
    "option, intermediate",
    [
        ({}, []),
        ({"turn": True}, [(220, 35)]),
        ({"via": (80, 70)}, [(80, 35), (80, 70), (220, 70)]),
    ],
)
def test_native_routes(option, intermediate):
    p = Page(id="p", nodes=[box("a", 20, 20), box("b", 200, 120)])
    e = Edge(id="ab", source="a", target="b", start="right", end="top", **option)
    assert route(p, e, endpoints(p)) == [(60, 35), *intermediate, (220, 120)]
    elbow = Edge(id="bend", source="a", target="b", bend=True)
    assert route(p, elbow) == [(60, 35), (130, 35), (130, 135), (200, 135)]
    elbow.start, elbow.end = "top", "bottom"
    assert route(p, elbow) == [(40, 20), (40, 85), (220, 85), (220, 150)]


@pytest.mark.parametrize("fmt", ["pptx", "drawio"])
def test_avoid_unrelated_group_label_keep_bound_reversed_arrow(tmp_path, fmt):
    group = "first"
    blocker = box("label", 120, 92, 60, 48, kind="text", text="Check", group="second")
    e = Edge(id="line", source=group, target="b", reverse=True, dashed=True, under="b")
    p = Page(
        id="p",
        nodes=[
            box("bg", 0, 0, 380, 270, kind="rect", fill="#FFFFFF"),
            box("card", 20, 100, group=group),
            box("name", 20, 100, group=group, text="A"),
            box("b", 280, 100, text="B"),
            blocker,
        ],
        edges=[e],
    )
    assert list(obstacles(p, e)) == [blocker]
    assert hits(route(p, e), blocker)
    fixed = detour(p, e, 380, 270)
    assert fixed and fixed.via and fixed.reverse and fixed.dashed and fixed.under == "b"
    assert e.via is None  # no mutation during review
    assert not hits(route(p, fixed), blocker, margin=2)
    p.edges[0] = fixed
    scene = Scene(pages=[p], width=380, height=270)
    path = tmp_path / f"fix.{fmt}"
    if fmt == "pptx":
        slides.render(scene, path, tmp_path)
        with ZipFile(path) as doc:
            line = ElementTree.fromstring(doc.read("ppt/slides/slide1.xml")).find(".//{*}cxnSp")
            assert line.find(".//{*}prstGeom").get("prst") == "bentConnector4"
            for tag in ("headEnd", "stCxn", "endCxn"):
                assert line.find(f".//{{*}}{tag}") is not None
    else:
        diagrams.render(scene, path, tmp_path)
        line = ElementTree.parse(path).find(".//mxCell[@id='line']")
        assert line.get("source") == group and line.get("target") == "b"
        assert "startArrow=block" in line.get("style")
        assert len(line.findall(".//mxPoint")) == 3


def test_crossing_detour_clears_the_other_line_and_its_terminals():
    e = Edge(id="line", source="a", target="b")
    other = Edge(id="cross", source="x", target="y")
    p = Page(
        id="p",
        nodes=[
            box("a", 20, 100),
            box("b", 280, 100),
            box("x", 120, 20, 60, 48),
            box("y", 120, 160, 60, 48),
        ],
        edges=[e, other],
    )
    assert crossing(*route(p, e), *route(p, other))
    fixed = detour(p, e, 380, 270)
    assert fixed is not None
    points = route(p, fixed)
    assert all(not hits(points, n) for n in p.nodes)
    assert all(crossing(a, b, *route(p, other)) is None for a, b in pairwise(points))
    assert detour(p, fixed, 380, 270) is None


def test_explicit_feedback_lane_shifts_one_guide_before_changing_ports():
    e = Edge(id="back", source="a", target="b", start="left", end="bottom", via=(30, 190))
    p = Page(
        id="p",
        nodes=[box("a", 80, 20), box("b", 220, 110), box("tip", 120, 180, text="Tip")],
        edges=[e],
    )
    fixed = detour(p, e, 380, 270)
    assert fixed and fixed.via and (fixed.start, fixed.end) == ("left", "bottom")
    assert fixed.via[0] == 30 and not hits(route(p, fixed), p.nodes[-1])


def test_leave_clear_and_impossible_routes_alone():
    e = Edge(id="line", source="a", target="b")
    p = Page(id="p", nodes=[box("a", 20, 100), box("b", 280, 100)], edges=[e])
    assert detour(p, e, 380, 270) is None
    p.nodes.append(box("wall", 120, 0, 60, 270, text="Blocked"))
    assert detour(p, e, 380, 270) is None


def test_recover_text_even_if_another_obstacle_is_unavoidable():
    e = Edge(id="line", source="a", target="b", dashed=True, reverse=True)
    p = Page(
        id="p",
        nodes=[
            box("a", 20, 100),
            box("b", 280, 100),
            box("label", 120, 90, 60, 50, text="Formula"),
            box("wall", 210, 0, 20, 270, text="Fixed"),
        ],
        edges=[e],
    )
    fixed = detour(p, e, 380, 270)
    assert fixed and fixed.reverse and fixed.dashed
    assert (fixed.source, fixed.target) == ("a", "b")
    assert [n.id for n in p.nodes if hits(route(p, fixed), n)] == ["wall"]
    assert detour(p, fixed, 380, 270) is None


def test_find_narrow_channel_without_trading_one_text_hit_for_another():
    e = Edge(id="line", source="a", target="b")
    p = Page(
        id="p",
        nodes=[
            box("a", 20, 100),
            box("b", 280, 100),
            box("label", 120, 90, 60, 50, text="Formula"),
            box("above", 120, 0, 60, 86, text="Above"),
            box("below", 120, 140, 60, 130, text="Below"),
        ],
        edges=[e],
    )
    fixed = detour(p, e, 380, 270)
    assert fixed and fixed.via and 87 < fixed.via[1] < 89
    assert all(not hits(route(p, fixed), n, 1) for n in p.nodes[2:])
    p.nodes[3].h = 90
    assert detour(p, e, 380, 270) is None


def test_reduce_conflicts_with_an_unavoidable_crossing():
    e = Edge(id="line", source="a", target="b")
    other = Edge(id="cross", source="x", target="y")
    p = Page(
        id="p",
        nodes=[
            box("a", 20, 100),
            box("b", 280, 100),
            box("label", 120, 90, 60, 50, text="Formula"),
            box("x", 200, 0, 20, 20),
            box("y", 200, 250, 20, 20),
        ],
        edges=[e, other],
    )
    fixed = detour(p, e, 380, 270)
    assert fixed
    points = route(p, fixed)
    assert not any(hits(points, n) for n in p.nodes)
    assert any(crossing(a, b, *route(p, other)) for a, b in pairwise(points))
