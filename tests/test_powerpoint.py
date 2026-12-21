import asyncio
import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

import pytest
from lxml import etree as ET
from pptx.oxml.ns import qn

from figferry import FONT, core
from figferry.hosts import config
from figferry.model import Edit, Node, Page, Scene, flow
from figferry.office import bridge, client
from figferry.office.starter import starter
from figferry.server import build
from figferry.typography import copy_with_font, normalized


def test_starter_is_opt_in_and_has_no_secrets(tmp_path):
    target = tmp_path / "sample.pptx"
    core.create(flow(["输入", "输出"]), tmp_path / "sample", ["pptx"])
    before = core.digest(target)
    out = tmp_path / "live.pptx"
    starter(out, target)
    assert core.digest(target) == before
    assert core.inspect(target)["pages"] == core.inspect(out)["pages"]
    with ZipFile(out) as z:
        data = z.read("ppt/webextensions/webextension1.xml")
        assert ET.parse(str(bridge.STATIC / "manifest.xml")).findtext("{*}Id").encode() in data
        assert b"pair=" not in data and b"AutoShowTaskpaneWithDocument" in data
        assert z.testzip() is None
    with pytest.raises(ValueError, match="task panes"):
        starter(tmp_path / "duplicate.pptx", out)
    with pytest.raises(ValueError):
        starter(out)


def test_pane_dispatch_matching_and_expiry():
    broker = bridge.Broker()
    sid = "1234567890abcd"
    body = {"session": sid, "document": "Test.pptx"}
    cmd = {"action": "inspect", "session": sid}
    with pytest.raises(ValueError, match="offline"):
        broker.submit(cmd, timeout=0.1)
    broker.panes[sid] = (time.monotonic(), {"page": "A"})
    with ThreadPoolExecutor() as executor:
        future = executor.submit(broker.submit, cmd, 3)
        packet = broker.poll(body)
        assert packet["command"] == cmd
        with pytest.raises(ValueError, match="busy"):
            broker.submit(cmd, 0.1)
        reply = {"session": sid, "id": packet["id"], "result": {"ok": True}}
        with pytest.raises(ValueError, match="Expired"):
            broker.finish({**reply, "id": "stale"})
        broker.finish(reply)
        assert future.result(timeout=2) == {"ok": True}
        with pytest.raises(ValueError, match="Expired"):
            broker.finish(reply)
    with pytest.raises(ValueError, match="did not collect"):
        broker.submit(cmd, timeout=0.01)
    broker.panes[sid] = (time.monotonic() - 20, {})
    assert not broker.active()


def test_pane_input_guards(tmp_path, monkeypatch):
    monkeypatch.setattr(client, "status", lambda: {"panes": [{"session": "a"}, {"session": "b"}]})
    with pytest.raises(ValueError, match="one session"):
        client.payload("inspect")
    with pytest.raises(ValueError, match="revision"):
        client.payload("edit", "a", text="hi")
    with pytest.raises(ValueError, match="plain line"):
        client.payload("edit", "a", "rev", text="hi\nthere", shape_id="2")
    with pytest.raises(ValueError, match="256"):
        client.payload("preview", "a", "rev", width=9000)
    scene = flow(["input", "output"])
    core.create(scene, tmp_path / "source", ["pptx"])
    p = client.payload("insert", "pane", "rev", source=tmp_path / "source.pptx")
    assert p["count"] == 3 and base64.b64decode(p["data"]).startswith(b"PK")
    scene.pages.append(scene.pages[0].model_copy(update={"id": "second"}))
    core.create(scene, tmp_path / "deck", ["pptx"])
    with pytest.raises(ValueError, match="one slide"):
        client.payload("insert", "pane", "rev", source=tmp_path / "deck.pptx")


def test_office_tools_opt_in(tmp_path):
    async def names(enabled):
        mcp = build(tmp_path, None, powerpoint=enabled)
        return {tool.name for tool in await mcp.list_tools()}

    default = asyncio.run(names(False))
    expanded = asyncio.run(names(True))
    assert not any(k.startswith("powerpoint_") for k in default)
    assert expanded - default == {
        "powerpoint_" + k
        for k in ("inspect", "status", "edit", "insert", "snapshot", "move", "receive", "reply")
    }
    for host in ["opencode", "claude", "dsh", "dsh-headless", "workbuddy"]:
        assert "--powerpoint" not in json.dumps(config(host, tmp_path))
        assert "--powerpoint" in json.dumps(config(host, tmp_path, True))
    assert config("dsh-headless", tmp_path)[0]["insert"][0]["config"]["serverName"] == "figferry"


def test_font_roundtrip_and_mixed_deck(tmp_path):
    core.create(flow(["标签", "ABC"]), tmp_path / "in")
    src = tmp_path / "in.pptx"
    # Simulate a legacy presentation with non-default Latin and East Asian fonts.
    with ZipFile(src) as archive, ZipFile(tmp_path / "legacy.pptx", "w") as out:
        for name in archive.namelist():
            data = archive.read(name)
            if name.endswith(".xml"):
                data = data.replace(FONT.encode(), b"SimSun")
            out.writestr(name, data)
    legacy = tmp_path / "legacy.pptx"
    dst = tmp_path / "font.pptx"
    copy_with_font(legacy, dst)
    with pytest.raises(FileExistsError):
        copy_with_font(src, dst)
    edit = Edit(page="flow", id="step2", text="更新")
    changed = tmp_path / "changed.pptx"
    core.modify(legacy, changed, [edit], core.digest(legacy))
    for file in (dst, changed):
        with ZipFile(file) as z:
            root = ET.fromstring(z.read("ppt/slides/slide1.xml"))
            for run in root.iter(qn("a:r")):
                for tag in ("a:latin", "a:ea", "a:cs"):
                    assert run.find(qn("a:rPr")).find(qn(tag)).get("typeface") == FONT
    assert normalized(dst.read_bytes()) == dst.read_bytes()


def test_path_is_native_and_bounded(tmp_path):
    with pytest.raises(ValueError, match="normalized"):
        Node(id="bad", kind="path", x=0, y=0, w=10, h=12, stroke="#157866", points=[(0, 0), (3, 1)])
    n = Node(
        id="arrow",
        kind="path",
        x=0,
        y=0,
        w=32,
        h=16,
        fill="#117B56",
        points=[(0, 0), (1, 0.5), (0, 1)],
    )
    for fmt in ("pptx", "drawio"):
        core.create(Scene(pages=[Page(id="main", nodes=[n])]), tmp_path / "vector", fmt)
    with ZipFile(tmp_path / "vector.pptx") as z:
        assert b"custGeom" in z.read("ppt/slides/slide1.xml")
        assert not any(n.startswith("ppt/media") for n in z.namelist())
    assert "stencil(" in (tmp_path / "vector.drawio").read_text()
