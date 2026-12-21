import base64
import zlib
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from PIL import Image

from figferry import FONT, core
from figferry.model import Edit, Node, Page, Scene, flow

FORMATS = ["pptx", "drawio"]


@pytest.mark.parametrize("fmt", FORMATS)
def test_bound_flow(tmp_path, fmt):
    data = flow(["任务输入", "任务分配", "航迹规划"])
    data.pages.append(data.pages[0].model_copy(update={"id": "second"}, deep=True))
    core.create(data, tmp_path / "a", fmt)
    src = tmp_path / f"a.{fmt}"
    page = core.inspect(src)
    items = page["pages"][0]["items"]
    assert len(items) == 5
    assert all(x["fonts"] == [FONT] for x in items[:3])
    assert [(x["source"], x["target"]) for x in items[3:]] == [
        ("step1", "step2"),
        ("step2", "step3"),
    ]
    out = tmp_path / f"b.{fmt}"
    core.modify(src, out, [Edit(page="second", id="step2", text="联合分配")], page["sha256"])
    read = core.inspect(out)
    assert read["pages"][0] == page["pages"][0]
    assert read["pages"][1]["items"][1]["text"] == "联合分配"
    assert read["issues"] == []
    assert core.digest(src) == page["sha256"]
    with pytest.raises(ValueError, match="changed"):
        core.modify(
            out,
            tmp_path / f"old.{fmt}",
            [Edit(page="second", id="step2", text="bad")],
            page["sha256"],
        )


def test_invalid(tmp_path):
    data = flow(["x", "y"]).model_dump()
    data["pages"][0]["edges"][0]["source"] = "missing"
    with pytest.raises(ValueError, match="endpoint"):
        Scene.model_validate(data)
    with pytest.raises(ValueError, match="Outside"):
        Scene(pages=[Page(id="a", nodes=[Node(id="a", x=-1, y=0, w=10, h=20)])])
    (tmp_path / "a.drawio").write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        core.create(flow(["x"]), tmp_path / "a.drawio")
    assert not (tmp_path / "a.pptx").exists()
    assert (tmp_path / "a.drawio").read_bytes() == b"keep"


def test_compressed(tmp_path):
    core.create(flow(["x", "y"]), tmp_path / "a", ["drawio"])
    src = tmp_path / "a.drawio"
    tree = ET.parse(src)
    p = tree.find("diagram")
    doc = p.find("mxGraphModel")
    p.remove(doc)
    encoder = zlib.compressobj(wbits=-15)
    raw = quote(ET.tostring(doc, encoding="unicode"), safe="").encode()
    p.text = base64.b64encode(encoder.compress(raw) + encoder.flush()).decode()
    tree.write(src)
    assert core.inspect(src)["pages"][0]["items"][0]["text"] == "x"
    core.modify(
        src, tmp_path / "b.drawio", [Edit(id="step1", page="flow", text="A & B")], core.digest(src)
    )
    assert core.inspect(tmp_path / "b.drawio")["pages"][0]["items"][0]["text"] == "A & B"


def test_table_chart_group_crop(tmp_path):
    Image.new("RGB", (12, 12), "green").save(tmp_path / "crop.png")
    common = {"y": 10, "w": 130, "h": 120, "size": 10}
    nodes = [
        Node(id="table", kind="table", x=0, cells=[["A", "B"], ["1", "2"]], **common),
        Node(id="chart", kind="bar", x=145, values={"A": 2, "B": 4}, **common),
        Node(
            id="photo",
            kind="image",
            x=300,
            image="crop.png",
            reason="isolated texture sample",
            **common,
        ),
        Node(id="aa", group="legend", x=440, text="A", **common),
        Node(id="bb", group="legend", x=580, text="B", **common),
    ]
    scene = Scene(pages=[Page(id="data", nodes=nodes)])
    for fmt in FORMATS:
        core.create(scene, tmp_path / "s", fmt, folder=tmp_path)
    with ZipFile(tmp_path / "s.pptx") as z:
        assert b"<a:tbl>" in z.read("ppt/slides/slide1.xml")
        assert b"Microsoft YaHei" in z.read("ppt/charts/chart1.xml")
    for fmt in FORMATS:
        items = core.inspect(tmp_path / f"s.{fmt}")["pages"][0]["items"]
        assert sum(x["kind"] == "image" for x in items) == 1
        assert any(x["kind"] == "group" for x in items)
    nodes[2].image = "../crop.png"
    with pytest.raises(ValueError):
        core.create(scene, tmp_path / "bad", folder=tmp_path)
    assert not (tmp_path / "bad.pptx").exists()


@pytest.mark.parametrize("fmt", FORMATS)
def test_uav(tmp_path, fmt):
    scene = Scene.model_validate_json(Path("examples/uav.json").read_bytes())
    results = core.create(scene, tmp_path / "uav", fmt)["outputs"]
    assert all(r["items"] == 66 and not r["issues"] for r in results)


@pytest.mark.parametrize("fmt", FORMATS)
def test_move_and_recolor(tmp_path, fmt):
    scene = flow(["输入", "分析", "结论"])
    core.create(scene, tmp_path / "src", [fmt])
    src = tmp_path / f"src.{fmt}"
    dst = tmp_path / f"dst.{fmt}"
    old = core.inspect(src)["pages"][0]["items"]
    patch = Edit(page="flow", id="step2", y=116, fill="#aabb11", color="#104455")
    core.modify(src, dst, [patch], core.digest(src))
    edited = core.inspect(dst)["pages"][0]["items"]
    assert edited[0] == old[0] and edited[2] == old[2]
    assert edited[1]["bounds"][1] == 116 and edited[1]["fill"].upper() == "#AABB11"
    assert edited[1]["text"] == "分析" and edited[1]["color"] == "#104455"
    assert [(i["source"], i["target"]) for i in edited[3:]] == [
        ("step1", "step2"),
        ("step2", "step3"),
    ]
    if fmt == "pptx":
        assert all(abs(i["bounds"][3] - 104) < 0.01 for i in edited[3:])
    with pytest.raises(ValueError, match="Outside"):
        core.modify(
            dst, tmp_path / f"bad.{fmt}", [Edit(page="flow", id="step2", x=930)], core.digest(dst)
        )
