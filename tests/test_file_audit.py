from pathlib import Path

import pytest

from figferry import core, diagrams, file_audit, slides
from figferry.model import Edge, Edit, Node, Page, Scene


@pytest.fixture(params=[slides, diagrams])
def backend(request):
    return request.param


def _draw(tmp_path, backend, extra=(), **options):
    nodes = [
        Node(id="input", x=20, y=10, w=60, h=40, text="A"),
        Node(id="output", x=240, y=130, w=60, h=40, text="B"),
        *extra,
    ]
    edge = Edge(id="link", source="input", target="output", **options)
    page = Page(id="P", nodes=nodes, edges=[edge])
    path = tmp_path / "figure"
    backend.render(Scene(pages=[page]), path, tmp_path)
    return path


def _read(backend, path):
    data = backend.inspect(path)
    link = next(i for i in data["pages"][0]["items"] if i["id"] == "link")
    return link, file_audit.findings(data)


@pytest.mark.parametrize(
    ("options", "direction", "points"),
    [
        ({}, "forward", [[80, 30], [240, 150]]),
        ({"arrow": False}, "none", [[80, 30], [240, 150]]),
        ({"turn": True}, "forward", [[80, 30], [240, 30], [240, 150]]),
        (
            {"reverse": True, "via": (100, 190), "end": "bottom"},
            "reverse",
            [[80, 30], [100, 30], [100, 190], [270, 190], [270, 170]],
        ),
    ],
)
def test_arrow_and_route_readback(tmp_path, backend, options, direction, points):
    path = _draw(tmp_path, backend, **options)
    edge, issues = _read(backend, path)
    assert (edge["source"], edge["target"]) == ("input", "output")
    assert edge["direction"] == direction
    assert edge["arrow"] == (direction != "none")
    assert edge["reverse"] == (direction == "reverse")
    assert len(edge["route"]) == len(points)
    for actual, expected in zip(edge["route"], points):
        assert actual == pytest.approx(expected, abs=0.002)
    assert not issues


def test_vertical_elbow_and_moving_group(tmp_path, backend):
    label = Node(id="formula", kind="text", group="note", x=100, y=75, w=120, h=30, text="a + b")
    path = _draw(tmp_path, backend, [label], bend=True, start="bottom", end="top", under="note")
    edge, issues = _read(backend, path)
    assert edge["inferred_route"]
    assert edge["route"] == [[50, 50], [50, 90], [270, 90], [270, 130]]
    assert len(issues) == 1
    assert issues[0]["code"] == "connector_through_text"
    assert issues[0]["object"] == "P/link"
    assert issues[0]["objects"] == ["link", "formula"]
    new = tmp_path / "edited"
    backend.modify(path, new, [Edit(page="P", id="note", y=210)])
    assert not _read(backend, new)[1]


def test_elbow_not_a_diagonal_and_unused_text_margins(tmp_path, backend):
    label = Node(id="center", x=100, y=75, w=120, h=30, text="abc")
    margin = Node(id="wide", x=100, y=5, w=150, h=50, align="right", text="A")
    path = _draw(tmp_path, backend, [label, margin], via=(110, 190))
    assert not _read(backend, path)[1]
    path = _draw(tmp_path, backend, [label], reverse=True)
    assert _read(backend, path)[1][0]["objects"] == ["link", "center"]


def test_example_has_no_unrelated_text_hits(tmp_path, backend):
    scene = Scene.model_validate_json(Path("examples/uav.json").read_bytes())
    path = tmp_path / "example"
    backend.render(scene, path, tmp_path)
    assert not file_audit.findings(backend.inspect(path))


def test_implicit_mxgraph_ports_and_double_arrow(tmp_path):
    label = Node(id="caption", x=100, y=75, w=120, h=30, text="abc")
    path = _draw(tmp_path, diagrams, [label])
    doc = diagrams.load(path)
    edge = doc.find(".//mxCell[@id='link']")
    edge.set("style", "startArrow=block;endArrow=block;")
    diagrams.ET.ElementTree(doc).write(path)
    link, issues = _read(diagrams, path)
    assert link["inferred_route"] and link["direction"] == "both"
    assert issues[0]["objects"] == ["link", "caption"]
    # A curved spline cannot be reconstructed by joining start and end.
    edge.set("style", "curved=1;")
    diagrams.ET.ElementTree(doc).write(path)
    link, issues = _read(diagrams, path)
    assert not link["route"] and not issues


@pytest.mark.parametrize("suffix", ["pptx", "drawio"])
def test_new_crossing_blocks_file_edit(tmp_path, suffix):
    original = tmp_path / f"original.{suffix}"
    output = tmp_path / f"edited.{suffix}"
    nodes = [
        Node(id="a", x=30, y=30, w=60, h=30, text="A"),
        Node(id="b", x=240, y=30, w=60, h=30, text="B"),
        Node(id="formula", x=120, y=95, w=90, h=30, text="x + y"),
    ]
    page = Page(id="p", nodes=nodes, edges=[Edge(id="flow", source="a", target="b")])
    scene = Scene(pages=[page])
    core.create(scene, original)
    report = core.inspect(original)
    with pytest.raises(ValueError, match="through text"):
        core.modify(original, output, [Edit(page="p", id="formula", y=30)], report["sha256"])
    assert not output.exists()
    assert core.digest(original) == report["sha256"]
    page.edges[0].reverse = True
    with pytest.raises(ValueError, match="direction"):
        core.verify(scene, report)
