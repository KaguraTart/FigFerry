"""Exercise a full, two-session file handoff with real local renderers."""

import argparse
import asyncio
import base64
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke(root, fmt):
    scene = json.loads(
        (Path(__file__).resolve().parents[1] / "examples/uav.json").read_text(encoding="utf-8")
    )

    def server(label):
        return StdioServerParameters(
            command=sys.executable,
            args=["-m", "figferry", "serve", "--workspace", str(root), "--client", label],
            cwd=str(root),
            env={**os.environ, "FIGFERRY_HOME": str(root / "state")},
        )

    async def call(session, name, **args):
        result = await session.call_tool(name, args)
        if result.isError:
            raise RuntimeError(f"{name} failed: {result.content[0].text}")
        if name == "render_preview":
            image = next(b for b in result.content if b.type == "image")
            assert base64.b64decode(image.data).startswith(b"\x89PNG")
            assert "path" not in result.structuredContent
        return result.structuredContent

    async with (
        stdio_client(server("author")) as (ra, wa),
        ClientSession(ra, wa) as author,
        stdio_client(server("editor")) as (rb, wb),
        ClientSession(rb, wb) as editor,
    ):
        info = await author.initialize()
        await editor.initialize()
        print(info.serverInfo.name, info.serverInfo.version)
        result = await call(
            author, "create_figure", scene=scene, output_stem="original", format=fmt
        )
        assert len(result["outputs"]) == 1 and result["outputs"][0]["items"] == 66
        assert list(root.glob("original.*")) == [root / ("original." + fmt)]
        assert (await editor.call_tool("control", {"action": "acquire"})).isError
        await call(editor, "control", action="takeover")
        assert (await author.call_tool("control", {"action": "acquire"})).isError
        doc, target = "original." + fmt, "edited." + fmt
        report = await call(editor, "inspect_figure", path=doc)
        change = {"page": "uav", "id": "assignment", "text": "任务匹配"}
        await call(
            editor,
            "edit_figure",
            path=doc,
            output=target,
            edits=[change],
            sha256=report["sha256"],
        )
        updated = await call(editor, "inspect_figure", path=target)
        assert not updated["issue_count"] and updated["items"] == 66
        assert [b["id"] for a, b in zip(report["objects"], updated["objects"]) if a != b] == [
            "assignment"
        ]
        preview = await call(editor, "render_preview", path=target, include_image=True)
        assert preview["image_attached"] and preview["size"] == [1920, 1080]
        print(fmt, preview["renderer"], preview["size"], preview["font"])
        await call(editor, "control", action="release")
        assert not list(root.glob("*.png"))
        return root / target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--format", choices=("pptx", "drawio"), default="pptx")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as folder:
        result = asyncio.run(smoke(Path(folder).resolve(), args.format))
        shutil.copyfile(result, args.directory / result.name)
