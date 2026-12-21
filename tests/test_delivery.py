"""The directory contents, not just the tool response, define a delivery."""

import asyncio
import base64
import os
import sys
from io import BytesIO

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import Implementation
from PIL import Image

from figferry import cli, core, server, slides
from figferry.hosts import config
from figferry.lease import Control, pane_clients
from figferry.model import flow
from figferry.office import client
from figferry.office.inbox import Inbox


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path / "state"))
    folder = tmp_path / "output"
    folder.mkdir()
    return folder


@pytest.mark.parametrize(
    "suffix,args,filename",
    [
        ("", [], "a.pptx"),
        (".pptx", [], "a.pptx"),
        (".drawio", [], "a.drawio"),
        ("", ["--format", "drawio"], "a.drawio"),
        ("", ["--format", "wps"], "a.pptx"),
    ],
)
@pytest.mark.parametrize("command", [["flow", "A", "B"], ["create", "examples/uav.json"]])
def test_cli_delivery(workspace, monkeypatch, suffix, args, filename, command):
    monkeypatch.setattr(
        sys, "argv", ["figferry", *command, "-o", str(workspace / ("a" + suffix)), *args]
    )
    assert cli.main() == 0
    assert list(workspace.iterdir()) == [workspace / filename]


def test_conflicts_publish_nothing(workspace, monkeypatch):
    for fmt in ([], ["pptx", "drawio"], ["pptx", "wps"], "both", "pptx"):
        with pytest.raises(ValueError):
            core.create(flow(["A"]), workspace / "a.drawio", fmt)

    def fail(*args):
        raise ValueError("bad scene")

    monkeypatch.setattr(core, "verify", fail)
    with pytest.raises(ValueError, match="bad scene"):
        core.create(flow(["A"]), workspace / "a")
    assert not list(workspace.iterdir())


def test_initialized_target_and_override(workspace):
    args = config("workbuddy", workspace, True, "drawio")["mcpServers"]["figferry"]["args"]
    assert args[-2:] == ["--format", "drawio"]
    ctrl = Control("demo")
    try:
        mcp = server.build(workspace, ctrl, default_format="drawio")

        def invoke(name, **params):
            return asyncio.run(mcp.call_tool(name, params))[1]

        scene = flow(["Input", "Output"]).model_dump(mode="json")
        assert invoke("status")["default_format"] == "drawio"
        for i, (tool, params, suffix) in enumerate(
            [
                ("create_flow", {"labels": ["A"]}, ".drawio"),
                ("create_figure", {"scene": scene}, ".drawio"),
                ("create_flow", {"labels": ["B"], "format": "pptx"}, ".pptx"),
                ("create_figure", {"scene": scene, "format": "wps"}, ".pptx"),
                ("create_figure", {"scene": scene, "formats": ["pptx"]}, ".pptx"),
            ]
        ):
            result = invoke(tool, output_stem=f"{i}/diagram", **params)
            assert len(result["outputs"]) == 1
            target = workspace / str(i) / ("diagram" + suffix)
            assert list(target.parent.iterdir()) == [target]
    finally:
        ctrl.close()


def test_live_scene_and_preview_leave_no_files(workspace, monkeypatch):
    ctrl = Control("live", powerpoint=True)
    mcp = server.build(workspace, ctrl, powerpoint=True)
    scene = flow(["Input", "Output"]).model_dump(mode="json")
    png = BytesIO()
    Image.new("RGB", (260, 120)).save(png, format="PNG")

    def office(body):
        if body["action"] == "insert":
            data = slides.inspect(BytesIO(base64.b64decode(body["data"])))
            items = data["pages"][0]["items"]
            assert len(items) == body["count"] == 3 and items[-1]["source"] == "step1"
            return {"objects": items, "saved": False}
        assert body["action"] == "preview"
        return {"data": base64.b64encode(png.getvalue()).decode()}

    scratch = []

    def renderer(src, out, page):
        assert src.exists() and page == 1
        scratch.extend([src, out])
        out.write_bytes(png.getvalue())
        return {"path": str(out)}

    monkeypatch.setattr(client, "send", office)
    monkeypatch.setattr(server, "preview", renderer)
    ids = {"session": "S", "revision": "R"}

    async def run():
        _, data = await mcp.call_tool("powerpoint_insert", {**ids, "scene": scene})
        assert data["object_count"] == 3 and not data["saved"] and "path" not in data
        for name, args in [("powerpoint_snapshot", ids), ("render_preview", {"scene": scene})]:
            result = await mcp.call_tool(name, {**args, "include_image": True})
            assert result.structuredContent["image_attached"]
            assert "path" not in result.structuredContent
            assert base64.b64decode(result.content[1].data) == png.getvalue()
        assert all(not path.exists() for path in scratch)
        assert not list(workspace.iterdir())

    try:
        asyncio.run(run())
    finally:
        ctrl.close()


def test_recipient_bound_per_pane_and_session(workspace):
    inbox = Inbox(pane_clients)
    a = Control("workbuddy", powerpoint=True)
    b = Control("dsh", powerpoint=True)
    idle = Control("file-only")
    page = {"document": "Test.pptx", "page": "A"}
    try:
        assert inbox.view("one")["connected"] == sorted([a.label, b.label])
        assert not inbox.view("one")["recipient"]
        for ctrl in (a, b):
            inbox.agent({"action": "receive", "client": ctrl.label, "wait": 0})
        assert not inbox.view("one")["recipient"]
        inbox.contact("one", a.label)
        inbox.contact("two", b.label)
        assert inbox.view("one")["recipient"] == a.label
        assert inbox.view("two")["recipient"] == b.label
        a.action("acquire")
        inbox.contact("one", b.label)
        with a.writing():
            assert inbox.view("one")["recipient"] == a.label
        a.action("release")
        assert inbox.view("one")["recipient"] == b.label
        with pytest.raises(ValueError, match="changed"):
            inbox.submit("one", page, {**page, "agent": a.label, "text": "stale"})
        inbox.listeners[b.label]["until"] = 0
        assert not inbox.view("one")["recipient"]
        b.close()
        assert inbox.view("one")["connected"] == [a.label]
    finally:
        a.close()
        b.close()
        idle.close()
    assert not inbox.view("one")["connected"]


def test_stdio_identity_and_shutdown(workspace, monkeypatch):
    monkeypatch.delenv("FIGFERRY_CLIENT", raising=False)

    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "figferry",
                "serve",
                "--workspace",
                str(workspace),
                "--powerpoint",
                "--format",
                "drawio",
            ],
            env=dict(os.environ),
        )
        async with (
            stdio_client(params) as (r, w),
            ClientSession(r, w, client_info=Implementation(name="DemoAgent", version="1")) as conn,
        ):
            await conn.initialize()
            await conn.list_tools()
            clients, active = pane_clients()
            assert len(clients) == 1 and next(iter(clients)).startswith("DemoAgent-") and not active
            result = await conn.call_tool(
                "create_flow", {"labels": ["A", "B"], "output_stem": "result"}
            )
            assert not result.isError and list(workspace.iterdir()) == [workspace / "result.drawio"]
            scene = flow(["X"]).model_dump(mode="json")
            denied = await conn.call_tool(
                "create_figure",
                {"scene": scene, "output_stem": "extra", "formats": ["pptx", "drawio"]},
            )
            assert denied.isError and list(workspace.iterdir()) == [workspace / "result.drawio"]

    asyncio.run(run())
    assert not pane_clients()[0]
