"""Regression checks independent of any particular research diagram."""

import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from PIL import Image, ImageDraw

from figferry import comparison, measure, registration
from figferry.lease import Control
from figferry.model import Design, Edge, Node, Page
from figferry.server import build


@pytest.mark.parametrize("factor", [0.5, 1, 2])
def test_measure_roi_uses_original_origin(tmp_path, factor):
    image = Image.new("RGB", (440, 360), "white")
    ink = ImageDraw.Draw(image)
    ink.rectangle((110, 90, 270, 180), fill="#DDF3F2", outline="black", width=2)
    ink.ellipse((280, 128, 334, 182), outline="black", width=2)
    ink.line((158, 236, 320, 236), fill="#175034", width=2)
    image.save(tmp_path / "sample.png")
    d = measure.measure(
        tmp_path, "sample.png", width=440 * factor, crop=[76, 60, 295, 220], ocr="none"
    )
    assert d["height"] == 360 * factor
    assert d["labels"] == []
    assert any(
        f["kind"] == "rect"
        and f["fill"] == "#DDF3F2"
        and f["box"]
        == pytest.approx([110 * factor, 90 * factor, 160 * factor, 90 * factor], abs=2 * factor)
        for f in d["frames"]
    )
    assert any(
        f["kind"] == "ellipse" and abs(f["box"][0] - 280 * factor) < 2 * factor for f in d["frames"]
    )
    assert any(
        s["line"]
        == pytest.approx([158 * factor, 236 * factor, 320 * factor, 236 * factor], abs=2 * factor)
        for s in d["segments"]
    )
    for crop in ([-1, 0, 50, 50], [300, 300, 200, 100], [0, 0, 0, 0]):
        with pytest.raises(ValueError, match="crop"):
            measure.measure(tmp_path, "sample.png", crop=crop, ocr="none")


def test_candidate_only_uses_observed_glyphs(monkeypatch, tmp_path):
    image = Image.new("RGB", (240, 120), "white")
    image.save(tmp_path / "label.png")

    def recognize(*args):
        return [{"box": [14, 12, 94, 19], "confidence": 0.75, "text": "速度 v₂=x²"}], "test"

    monkeypatch.setattr(measure, "_ocr", recognize)
    d = measure.measure(tmp_path, "label.png", width=120, crop=[12, 4, 140, 80])
    item = d["labels"][0]
    assert item["box"] == [13, 8, 47, 9.5]
    assert item["math_spans"] == [{"ocr": "v₂=x²", "tex_hint": "v_{2}=x^{2}"}]
    assert item["text"] == "速度 v₂=x²"
    assert not measure._math_runs("Control panel")
    assert measure._type_size("图例", [50, 60, 32, 15], False) == pytest.approx(16, abs=0.4)
    assert measure._type_size("x3", [50, 60, 26, 15], True) is None
    assert not d["frames"]


def test_mcp_measurement_does_not_write_files(tmp_path, monkeypatch):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path / "state"))
    image = Image.new("RGB", (100, 80), "white")
    image.save(tmp_path / "label.png")
    ctrl = Control("measure")
    try:
        server = build(tmp_path, ctrl)
        result = asyncio.run(
            server.call_tool("measure_figure", {"reference": "label.png", "ocr": "none"})
        )
        assert result[1]["pixels"] == [100, 80]
        with pytest.raises(ToolError, match="Outside"):
            asyncio.run(server.call_tool("measure_figure", {"reference": "../other.png"}))
        assert not list(tmp_path.glob("*.pptx"))
    finally:
        ctrl.close()


def test_local_registration_respects_locks_and_improves_evidence():
    def page_image(px, py):
        image = Image.new("RGB", (240, 160), "white")
        d = ImageDraw.Draw(image)
        for i in range(6):
            x = px + i * 8
            d.rectangle((x, py + i % 3, x + 2, py + 10 - i % 3), fill="black")
        return image

    original, rendered = page_image(50, 62), page_image(56, 66)
    n = Node(id="a", kind="text", text="ABCDEF", size=14, x=40, y=60, w=74, h=22)
    b = Node(id="b", x=190, y=90, w=35, h=20)
    p = Page(
        id="p", nodes=[n, b], review=Design(regions=[{"id": "area", "bounds": [0, 0, 240, 160]}])
    )
    hints = registration.suggest(p, original.size, original, rendered)
    assert hints[0]["dx"] == -6 and hints[0]["dy"] == -4
    assert not registration.suggest(p, original.size, original, original)
    assert registration.align(p, original.size, hints)
    aligned = page_image(int(56 + n.x - 40), int(66 + n.y - 60))
    assert comparison.similarity(original, aligned, (0, 0, 240, 160), original.size) > 0.99
    n.x, n.y = 40, 60
    p.review.bounds["a"] = (40, 60, 74, 22)
    assert not registration.suggest(p, original.size, original, rendered)[0]["movable"]
    p.review.bounds.clear()
    p.edges = [Edge(id="link", source="a", target="b")]
    assert not registration.suggest(p, original.size, original, rendered)[0]["movable"]
    p.edges = []
    n.group = "block"
    assert not registration.suggest(p, original.size, original, rendered)
    p.review.bounds["block"] = (40, 60, 74, 22)
    p.edges = [Edge(id="outside", source="block", target="b")]
    (group_hint,) = registration.suggest(p, original.size, original, rendered)
    assert not group_hint["movable"]
    # Alignment may adjust the font inside a measured group, never a port or a child box.
    scaled = {**group_hint, "font_scale": 0.9, "correlation": 0.9, "dy": 0}
    assert registration.align(p, original.size, [scaled])
    assert n.size == pytest.approx(12.6)
    assert (n.x, n.y, n.w, n.h) == p.review.bounds["block"]
    assert n.align == "center"


def test_line_evidence_identifies_displaced_connector_without_changing_design():
    source = Image.new("RGB", (360, 200), "white")
    rendered = source.copy()
    for image, y in ((source, 60), (rendered, 140)):
        ImageDraw.Draw(image).line((40, y, 320, y), fill="black", width=2)
    page = Page(
        id="p",
        nodes=[Node(id="left", x=5, y=60, w=15, h=20), Node(id="right", x=160, y=60, w=15, h=20)],
        edges=[Edge(id="route", source="left", target="right")],
        review=Design(regions=[{"id": "top", "bounds": [0, 0, 180, 50]}]),
    )
    before = page.model_dump()
    evidence = registration.line_evidence(page, (180, 100), source, rendered)
    assert evidence["source_gaps"][0]["line"] == pytest.approx([20, 30, 160, 30], abs=1)
    assert evidence["unsupported_legs"] == [{"id": "route", "leg": 0, "line": [20, 70, 160, 70]}]
    assert not registration.line_evidence(page, (180, 100), source, rendered, "top")[
        "unsupported_legs"
    ]
    assert not any(registration.line_evidence(page, (180, 100), source, source).values())
    assert before == page.model_dump()


def test_parallel_leg_alignment_preserves_ports_and_rejects_a_text_collision():
    edge = Edge(
        id="u",
        source="left",
        target="right",
        start="top",
        end="top",
        reverse=True,
        dashed=True,
        color="#BC3434",
        waypoints=[(20, 26), (180, 26)],
    )
    page = Page(
        id="p",
        nodes=[Node(id="left", x=10, y=60, w=20, h=20), Node(id="right", x=170, y=60, w=20, h=20)],
        edges=[edge],
    )
    evidence = {
        "unsupported_legs": [{"id": "u", "leg": 1}],
        "source_gaps": [{"line": [20, 20, 180, 20], "dashed": True, "color": "#D58080"}],
    }
    original = edge.model_dump(exclude={"waypoints"})
    assert registration.align_routes(page, (200, 160), evidence)
    assert edge.waypoints == [(20, 20), (180, 20)]
    assert edge.model_dump(exclude={"waypoints"}) == original
    edge.waypoints = [(20, 26), (180, 26)]
    page.nodes.append(Node(id="obstacle", kind="text", text="Title", x=70, y=4, w=45, h=18))
    assert not registration.align_routes(page, (200, 160), evidence)
    assert edge.waypoints == [(20, 26), (180, 26)]


def test_crossed_panel_preserves_region_and_locked_endpoints(tmp_path):
    image = Image.new("RGB", (480, 320), "white")
    ink = ImageDraw.Draw(image)
    ink.rounded_rectangle((64, 50, 408, 262), radius=12, fill="#F9F1EF", outline="black", width=2)
    ink.line((224, 10, 224, 302), fill="black", width=2)
    image.save(tmp_path / "cross.png")
    d = measure.measure(tmp_path, "cross.png", ocr="none", width=240, crop=[40, 30, 412, 272])
    panel = Node(id="panel", kind="round", stroke="#202020", x=28, y=23, w=180, h=112)
    a = Node(id="a", kind="text", text="First", x=54, y=49, w=46, h=22)
    b = Node(id="b", kind="text", text="Second", x=116, y=70, w=66, h=22)
    page = Page(
        id="p",
        nodes=[panel, a, b],
        review=Design(regions=[{"id": "main", "bounds": [0, 0, 240, 160]}]),
    )
    targets = registration.panel_targets(page, d["panels"])
    assert len(targets) == 1
    assert targets[0]["box"] == pytest.approx([32, 25, 172, 106], abs=1.1)
    assert 0.02 < targets[0]["radius"] < 0.1
    page.review.bounds["panel"] = (28, 23, 180, 112)
    assert not registration.panel_targets(page, d["panels"])
    page.review.bounds.clear()
    page.edges = [Edge(id="link", source="panel", target="a")]
    assert not registration.panel_targets(page, d["panels"])
    page.edges.clear()
    assert registration.align_panels(page, targets)
    assert panel.x == targets[0]["box"][0]
    assert (a.x, b.x) == (54, 116)


def test_ink_envelope_and_alignment_inside_a_fixed_box():
    import numpy as np

    def bars(step, height, start):
        mask = np.full((32, 116), 255, dtype=np.uint8)
        for x in range(start, start + step * 7, step):
            mask[16 - height // 2 : 16 + height // 2, x : x + step // 2] = 0
        return mask

    result = registration._ink_match(bars(14, 20, 12), bars(12, 16, 0), (0, 0, 116, 32))
    assert result
    corr, dx, dy, scale = result
    assert 1.1 < scale < 1.3 and corr > 0.8
    label = Node(
        id="test", kind="text", x=4, y=0, w=116, h=32, size=16, text="文字排版", align="left"
    )
    page = Page(
        id="page",
        nodes=[label],
        review=Design(
            regions=[{"id": "area", "bounds": [0, 0, 128, 32]}], bounds={"test": (4, 0, 116, 32)}
        ),
    )
    hint = {
        "id": "test",
        "dx": dx,
        "dy": dy,
        "font_scale": scale,
        "correlation": corr,
        "movable": False,
    }
    assert registration.align(page, (128, 32), [hint])
    assert (label.x, label.y, label.w, label.h) == (4, 0, 116, 32)
    assert label.size > 16 and label.align == "center"
