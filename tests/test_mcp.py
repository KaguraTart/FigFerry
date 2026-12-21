import asyncio
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from figferry import __version__
from figferry.hosts import HOSTS, bundle
from figferry.lease import Control


def test_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path))
    a, b = Control("A"), Control("B")
    with a.writing(), pytest.raises(RuntimeError, match="BUSY"):
        b.action("takeover")
    with pytest.raises(RuntimeError, match="LOCKED"):
        b.action("acquire")
    assert b.action("takeover")["has_control"]
    with pytest.raises(RuntimeError, match="LOCKED"):
        a.action("release")
    b.close()
    assert a.action("acquire")["has_control"]
    a.close()


def test_configs(tmp_path):
    assert len(bundle(tmp_path / "build", tmp_path)["templates"]) == len(HOSTS)
    assert len(list((tmp_path / "build").glob("*/skills/figferry/SKILL.md"))) == len(HOSTS)


def test_stdio(tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "figferry", "serve", "--workspace", str(tmp_path)],
            env={**os.environ, "FIGFERRY_HOME": str(tmp_path / "state")},
        )
        async with (
            stdio_client(params) as (r, w),
            ClientSession(r, w) as a,
            stdio_client(params) as (r2, w2),
            ClientSession(r2, w2) as b,
        ):
            assert (await a.initialize()).serverInfo.version == __version__
            await b.initialize()
            assert (
                await a.call_tool("create_flow", {"labels": ["Escape"], "output_stem": "."})
            ).isError
            assert "create_figure" in [t.name for t in (await a.list_tools()).tools]
            result = await a.call_tool("create_flow", {"labels": ["A", "B"], "output_stem": "test"})
            assert not result.isError and len(result.structuredContent["outputs"]) == 1
            assert (tmp_path / "test.pptx").is_file() and not (tmp_path / "test.drawio").exists()
            assert (
                await b.call_tool("create_flow", {"labels": ["A"], "output_stem": "blocked"})
            ).isError
            assert not (await b.call_tool("control", {"action": "takeover"})).isError
            info = await b.call_tool("inspect_figure", {"path": "test.pptx"})
            edited = await b.call_tool(
                "edit_figure",
                {
                    "path": "test.pptx",
                    "output": "copy.pptx",
                    "sha256": info.structuredContent["sha256"],
                    "edits": [{"page": "flow", "id": "step2", "text": "B2"}],
                },
            )
            assert not edited.isError and (tmp_path / "copy.pptx").exists()
            assert (await b.call_tool("inspect_figure", {"path": "../outside.pptx"})).isError

    asyncio.run(run())
