"""Office Math should survive a real slide round trip independently of its rendering."""

from zipfile import ZipFile

import pytest
from lxml import etree as ET

from figferry import FONT, core, equations, math_preview, preview, slides
from figferry.model import Edit, Node, Page, Scene
from figferry.office import client


def sample(text=r"状态 $x_t$ 和 $x_t$"):
    node = Node(id="label", kind="text", text=text, x=20, y=15, w=400, h=98, size=17)
    return Scene(width=440, height=140, pages=[Page(id="flow", nodes=[node])])


def builtin_subscript(sources):
    assert sources == ["x_t"]
    expr = ET.fromstring(f"""<m:oMath xmlns:m="{equations.M[1:-1]}"><m:sSub>
        <m:e><m:r><m:t>x</m:t></m:r></m:e>
        <m:sub><m:r><m:t>t</m:t></m:r></m:sub>
    </m:sSub></m:oMath>""")
    return {"x_t": expr}


def test_equation_roundtrip_and_guard(monkeypatch, tmp_path):
    monkeypatch.setattr(equations, "_convert", builtin_subscript)
    scene = sample()
    f = tmp_path / "native.pptx"
    slides.render(scene, f, tmp_path)
    with ZipFile(f) as deck:
        xml = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
        assert not any(n.startswith("ppt/media/") for n in deck.namelist())
    assert len(list(xml.iter(equations.A14 + "m"))) == 2
    data = core.inspect(f)
    core.verify(scene, data)
    item = data["pages"][0]["items"][0]
    assert item["equations"] == ["x_t", "x_t"]
    assert set(item["fonts"]) == {FONT}
    assert not data["issues"]
    with pytest.raises(ValueError, match="equation editor"):
        slides.modify(f, tmp_path / "change.pptx", [Edit(page="flow", id="label", text="plain")])
    del item["equations"]
    with pytest.raises(ValueError, match="Equation failed readback"):
        core.verify(scene, data)
    # An edit in the Office equation editor must take priority over cached source text.
    xml.find(".//" + equations.M + "sub//" + equations.M + "t").text = "k"
    assert equations.read(xml.find(".//" + equations.P + "sp"))[1] == ["x_{k}", "x_t"]


def test_missing_compiler_fails_before_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "find", lambda name: None)
    with pytest.raises(ValueError, match="Pandoc"):
        slides.render(sample(), tmp_path / "out.pptx", tmp_path)
    assert not list(tmp_path.iterdir())
    plain = sample("Budget $10 and $20")
    slides.render(plain, tmp_path / "plain.pptx", tmp_path)
    core.verify(plain, core.inspect(tmp_path / "plain.pptx"))


@pytest.mark.skipif(not preview.find("pandoc"), reason="Requires local Pandoc")
def test_omml_real_conversion_and_readback(tmp_path):
    scene = sample(
        r"权重 $\hat{q}_i=\frac{x_t^2+\Delta y}{N}$ 更新"
        + "\n"
        + r"$\sum_{i=1}^{N} w_i \sqrt{x_i}$"
    )
    f = tmp_path / "math.pptx"
    slides.render(scene, f, tmp_path)
    core.verify(scene, core.inspect(f))
    with ZipFile(f) as deck:
        xml = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
    for tag in ["f", "sSub", "nary", "rad", "acc"]:
        assert xml.find(".//" + equations.M + tag) is not None
    assert len(list(xml.iter(equations.M + "oMath"))) == 2
    assert not xml.findall(".//" + equations.P + "pic")


def test_compatibility_preview_uses_disposable_copy(tmp_path, monkeypatch):
    pytest.importorskip("ziamath")
    pytest.importorskip("resvg_py")
    monkeypatch.setattr(equations, "_convert", builtin_subscript)
    f = tmp_path / "native.pptx"
    slides.render(sample(), f, tmp_path)
    original = core.digest(f)
    dst, count = math_preview.compatible(f, tmp_path)
    assert dst != f and count == 2
    assert core.digest(f) == original
    with ZipFile(dst) as z:
        xml = ET.fromstring(z.read("ppt/slides/slide1.xml"))
        assert not list(xml.iter(equations.A14 + "m"))
        assert len(list(xml.iter(equations.P + "pic"))) == 2
    core.verify(sample(), core.inspect(f))


def test_live_insert_uses_native_math_and_rejects_plain_text_replacement(monkeypatch, tmp_path):
    import base64

    monkeypatch.setattr(equations, "_convert", builtin_subscript)
    data = client.payload(
        "insert", session="example", revision="rev", scene=sample(), folder=tmp_path
    )
    f = tmp_path / "live.pptx"
    f.write_bytes(base64.b64decode(data["data"]))
    core.verify(sample(), core.inspect(f))
    with pytest.raises(ValueError, match="equation editor"):
        client.payload("edit", session="example", revision="rev", shape_id="label", text="$x_t$")
    with pytest.raises(ValueError, match="separate editable equation"):
        table = Node(id="a", kind="table", x=10, y=10, w=100, h=80, cells=[["A"], ["$x_t$"]])
        slides.render(
            Scene(pages=[Page(id="test", nodes=[table])]), tmp_path / "table.pptx", tmp_path
        )
