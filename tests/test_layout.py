import json
from pathlib import Path

import pytest

from figferry import layout
from figferry.model import Node, Page, Scene


def label(key, x=10, y=10, **kwargs):
    values = {"kind": "text", "w": 60, "h": 24, "text": "图示", "size": 12}
    return Node(id=key, x=x, y=y, **{**values, **kwargs})


def check(*nodes):
    page = Page(id="test", nodes=list(nodes))
    result = layout.findings(page, 500, 300)
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    return result


@pytest.mark.parametrize("no_fonts", [False, True])
def test_explicit_breaks_and_font_fallback(monkeypatch, no_fonts):
    if no_fonts:
        monkeypatch.setattr(layout, "_font", lambda _: None)
    item = label("sample", w=48, h=40, size=14, text="任务分配\n复核", bold=True)
    [issue] = check(item)
    assert (issue["objects"], issue["code"], issue["severity"]) == (
        ["sample"],
        "text_overflow",
        "error",
    )
    if no_fonts:
        assert "estimated" in issue["evidence"]
    fitted = layout.fit(item)
    assert 7 <= fitted.size < item.size
    assert fitted.model_dump(exclude={"size"}) == item.model_dump(exclude={"size"})
    assert not check(fitted)
    assert layout.fit(fitted) is None
    assert not check(label("wrap", w=27, h=32, text="任务\n分配"))
    assert check(label("short", w=100, h=15, text="任务\n分配"))


def test_tiny_and_nontext_are_never_shrunk():
    assert layout.fit(label("tiny", w=6, h=6)) is None
    assert layout.fit(label("line", w=6, h=6, text="")) is None


def test_table_uses_cell_bounds_and_preserves_all_text():
    item = Node(
        id="tab",
        kind="table",
        x=0,
        y=0,
        w=96,
        h=48,
        size=14,
        cells=[["任务列表", "日期"], ["一", "周一"]],
    )
    [issue] = check(item)
    assert issue["code"] == "text_overflow"
    assert "cell [1,1]" in issue["evidence"]
    fitted = layout.fit(item)
    assert fitted.cells == item.cells
    assert not check(fitted)


def test_label_overlap_in_groups_and_rotated_lines():
    left = label("a", group="pair", align="left")
    right = label("b", group="pair", align="right")
    assert not check(left, right)  # Frames coincide but glyphs do not.
    [issue] = check(left, label("b", group="pair", align="left"))
    assert (issue["objects"], issue["code"]) == (["a", "b"], "text_collision")
    horizontal = label("c", text="旋转标签")
    below = label("d", y=33)
    assert not check(horizontal, below)
    [issue] = check(horizontal.model_copy(update={"rotation": 90}), below)
    assert issue["code"] == "text_collision"


def test_repeated_layout_and_raster_warnings():
    nodes = [label("card_1"), label("card_2", x=80, y=12), label("card_3", x=155)]
    issues = check(*nodes)
    assert {i["code"] for i in issues} == {
        "repeated_series_misalignment",
        "repeated_series_unequal_spacing",
    }
    assert all(i["severity"] == "warning" for i in issues)
    assert not check(label("v-1"), label("v-2", y=50), label("v-3", y=90))
    image = Node(
        id="photo",
        kind="image",
        image="texture.png",
        reason="Microscope sample",
        x=20,
        y=20,
        w=120,
        h=120,
    )
    [review] = check(image)
    assert review["code"] == "large_raster_surface" and review["severity"] == "warning"


def test_bundled_example_layout():
    scene = Scene.model_validate_json(Path("examples/uav.json").read_bytes())
    assert layout.findings(scene.pages[0], scene.width, scene.height) == []


def test_truncation_is_a_hard_failure(monkeypatch):
    monkeypatch.setattr(layout, "MAX_COLLISIONS", 1)
    first, last = check(label("x"), label("y"), label("z"))
    assert first["code"] == "text_collision"
    assert last["code"] == "layout_truncated" and last["severity"] == "error"


def test_text_size_reports_points():
    width, height = layout.text_size("图示\n图", 10, bold=True)
    assert width == pytest.approx(20, abs=0.5)
    assert 22 < height < 25


def test_mixed_run_spacing_and_minimum_repair():
    east = layout.text_size("图示", 12)[0]
    middle = layout.text_size(" A ", 12)[0]
    assert layout.text_size("图 A 示", 12)[0] == pytest.approx(east + middle + 6, abs=0.3)
    assert layout.text_size("图 示", 12)[0] == pytest.approx(
        east + layout.text_size(" ", 12)[0], abs=0.3
    )
    tiny = label("narrow", w=28, text="图示 A 标签")
    [issue] = check(tiny)
    assert "Expand the frame" in issue["correction"]
    assert layout.fit(tiny) is None
