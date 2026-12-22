"""Verify the physical PPTX contract independently of the scene-size implementation."""

import base64
import shutil
import subprocess
import time
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from lxml import etree as ET
from PIL import Image
from pptx.util import Pt

from figferry import core, pipeline, slides, widescreen
from figferry.model import Edit, Node, Page, Scene
from figferry.office import bridge, client
from figferry.office.starter import starter
from figferry.typography import copy_with_font


def sample(w, h):
    node = Node(
        id="box",
        kind="rect",
        x=0,
        y=0,
        w=w,
        h=h,
        fill="#348ABC",
        text="A",
        size=14,
        stroke="#123456",
        line_width=2,
    )
    return Scene(width=w, height=h, pages=[Page(id="sample", nodes=[node])])


def check_wide(path):
    with ZipFile(path) as z:
        xml = ET.fromstring(z.read("ppt/presentation.xml"))
        size = xml.find("{*}sldSz")
        assert (size.get("cx"), size.get("cy")) == ("12192000", "6858000")
        assert size.get("type") == "screen16x9"


@pytest.mark.parametrize("fmt", ["wps", "pptx"])
@pytest.mark.parametrize(
    "w,h,expected,scale",
    [
        (960, 540, [0, 0, 960, 540], 1),
        (1920, 1080, [0, 0, 960, 540], 0.5),
        (800, 600, [120, 0, 720, 540], 0.9),
        (360, 720, [345, 0, 270, 540], 0.75),
        (500, 500, [210, 0, 540, 540], 1.08),
        (1200, 300, [0, 150, 960, 240], 0.8),
    ],
)
def test_immutable_size_and_uniform_scale(tmp_path, fmt, w, h, expected, scale):
    s = sample(w, h)
    original = s.model_dump()
    file = tmp_path / "test.pptx"
    core.create(s, file, fmt)
    check_wide(file)
    data = core.inspect(file)
    assert (data["width"], data["height"]) == (960, 540)
    assert data["pages"][0]["items"][0]["bounds"] == pytest.approx(expected, abs=0.001)
    shape = slides.load(file).slides[0].shapes[0]
    assert shape.line.width.pt == pytest.approx(2 * scale, abs=0.001)
    assert shape.text_frame.paragraphs[0].runs[0].font.size.pt == pytest.approx(
        14 * scale, abs=0.011
    )
    assert s.model_dump() == original
    assert list(tmp_path.iterdir()) == [file]
    with pytest.raises(ValueError, match="16:9"):
        core.verify(s, {**data, "width": 800})


def test_drawio_keeps_logical_dimensions(tmp_path):
    scene = sample(280, 420)
    path = tmp_path / "tall.drawio"
    core.create(scene, path)
    p = core.inspect(path)["pages"][0]
    assert p["width"] == pytest.approx(280)
    assert p["height"] == pytest.approx(420)
    assert p["items"][0]["bounds"] == [0, 0, 280, 420]


def test_starter_and_live_scene_preserve_widescreen(tmp_path):
    starter(tmp_path / "starter.pptx")
    check_wide(tmp_path / "starter.pptx")
    payload = client.payload("insert", "pane", "rev", scene=sample(320, 480), folder=tmp_path)
    deck = BytesIO(base64.b64decode(payload["data"]))
    check_wide(deck)
    deck.seek(0)
    assert slides.inspect(deck)["pages"][0]["items"][0]["bounds"] == [300, 0, 360, 540]


def test_narrow_deck_is_readable_but_never_published_or_modified(tmp_path, monkeypatch):
    path = tmp_path / "old.pptx"
    core.create(sample(400, 300), path)
    deck = slides.load(path)
    deck.slide_width = Pt(720)
    deck.save(path)
    old = core.inspect(path)
    assert old["width"] == 720
    output = tmp_path / "wide.pptx"
    with pytest.raises(ValueError, match="16:9"):
        core.modify(path, output, [Edit(page="sample", id="box", text="B")], old["sha256"])
    with pytest.raises(ValueError, match="16:9"):
        client.payload("insert", "p", "r", source=path)
    with pytest.raises(ValueError, match="16:9"):
        starter(output, path)
    with pytest.raises(ValueError, match="16:9"):
        copy_with_font(path, output)
    monkeypatch.setattr(
        client, "send", lambda cmd: {"data": base64.b64encode(path.read_bytes()).decode()}
    )
    with pytest.raises(ValueError, match="16:9"):
        client.execute(
            "export", SimpleNamespace(label="test"), output=output, session="p", revision="r"
        )
    assert core.digest(path) == old["sha256"]
    assert list(tmp_path.iterdir()) == [path]


def test_review_excludes_added_margins_and_keeps_the_full_preview(tmp_path, monkeypatch):
    s = sample(180, 360)
    p = s.pages[0]
    src = Image.new("RGB", (180, 360), "#348ABC")
    src.save(tmp_path / "ref.png")
    from figferry.model import Design

    p.review = Design(
        reference="ref.png", texts={"box": "A"}, regions=[{"id": "art", "bounds": [0, 0, 180, 360]}]
    )

    def render(path, out, page):
        image = Image.new("RGB", (1920, 1080), "white")
        image.paste(src.resize((540, 1080)), (690, 0))
        image.save(out)
        return {"renderer": "fixture"}

    png = tmp_path / "full.png"
    report = pipeline.check(s, tmp_path, capture=(1, png, render))
    assert report["passed"] and report["pages"][0]["whole"]["scores"]["reference"] == pytest.approx(
        1
    )
    with Image.open(png) as image:
        assert image.size == (1920, 1080) and image.getpixel((0, 0)) == (255, 255, 255)
    monkeypatch.setattr(
        client,
        "send",
        lambda cmd: {
            "data": base64.b64encode(png.read_bytes()).decode(),
            "revision": "r",
            "page": "new",
        },
    )
    result = client._check_inserted(
        {"client": "local", "session": "pane"}, {"inserted": "new", "revision": "r"}, s, tmp_path
    )
    assert result["passed"]
    with pytest.raises(ValueError, match="16:9"):
        widescreen.Placement.fit(180, 360).artwork(src)


@pytest.mark.parametrize("action", ["insert", "move", "edit"])
def test_legacy_pane_cannot_skip_size_validation(action):
    broker = bridge.Broker()
    broker.panes["session"] = (time.monotonic(), {"page": "a", "capabilities": {action: True}})
    with pytest.raises(ValueError, match="16:9"):
        broker.submit({"action": action, "session": "session"}, timeout=0.01)
    assert not broker.jobs


@pytest.mark.skipif(not shutil.which("node"), reason="Requires Node for task pane checks")
def test_task_pane_rejects_non_wide_targets_before_writing():
    source = (bridge.STATIC / "pane.js").read_text(encoding="utf-8")
    check = source[source.index("async function requireWide(") : source.index("const textShape =")]
    body = source[source.index("async function execute(") : source.index('$("toggle").onclick')]
    probe = r"""
const assert = require("node:assert/strict");
const sid="pane",tr=x=>x;
let busy=false,writes=0;
const api=v=>busy;
let focus;
const brief={capabilities:{edit:true,move:true,insert:true}};
const ctx={sync:async()=>{},presentation:{insertSlidesFromBase64(){writes++}}};
const PowerPoint={run:fn=>fn(ctx)},current=async()=>focus,snapshot=async()=>({revision:"rev"});
(async()=>{
  focus={slide:{id:"a"},pageSize:[720,540]};
  for(const action of ["insert","move","edit"]){
    await assert.rejects(execute({session:sid,revision:"rev",action}),/16:9/);
  }
  assert.equal(writes,0);
  await requireWide(ctx,{pageSize:[960,540]});
  await assert.rejects(requireWide(ctx,{pageSize:null}));
  busy=true;
  function preview(width,height){
    const buf=Buffer.alloc(24);
    buf.writeUInt32BE(0x89504e47,0);
    buf.writeUInt32BE(0x49484452,12);
    buf.writeUInt32BE(width,16);
    buf.writeUInt32BE(height,20);
    return {slide:{getImageAsBase64:()=>({value:buf.toString("base64")})}};
  }
  await requireWide(ctx,preview(1600,900));
  await assert.rejects(requireWide(ctx,preview(1600,1200)),/16:9/);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(
        ["node", "-"], input=check + body + probe, text=True, encoding="utf-8", check=True
    )


@pytest.mark.skipif(not shutil.which("node"), reason="Requires Node for task pane checks")
def test_background_insert_reads_new_page_without_selecting_it():
    source = (bridge.STATIC / "pane.js").read_text(encoding="utf-8")
    body = source[source.index("async function execute(") : source.index('$("toggle").onclick')]
    probe = r"""
const assert=require("node:assert/strict"),sid="pane",tr=x=>x;
const brief={capabilities:{insert:true,preview:true}},requireWide=async()=>{};
const items=[{id:"old"}],ctx={sync:async()=>{},presentation:{slides:{items},
  insertSlidesFromBase64(){items.push({id:"new",getImageAsBase64:()=>({value:"verified"})})}}};
const PowerPoint={run:fn=>fn(ctx)},current=async()=>({slide:items[0],slides:items,ids:items.map(s=>s.id)});
const snapshot=async(ctx,f)=>({page:f.slide.id,revision:f.slide.id});
(async()=>{
  const r=await execute({action:"insert",session:sid,revision:"old"});
  assert.equal(r.selectedPage,"old");
  assert.equal(r.page,"new");
  const cmd={action:"preview",session:sid,revision:r.revision,inserted:r.inserted};
  assert.equal((await execute(cmd)).data,"verified");
  await assert.rejects(execute({...cmd,revision:"stale"}));
  await assert.rejects(execute({...cmd,action:"edit"}));
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(["node", "-"], input=body + probe, text=True, encoding="utf-8", check=True)
