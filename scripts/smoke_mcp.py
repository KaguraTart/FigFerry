"""Exercise a full, two-session file handoff with real local renderers."""

import argparse
import asyncio
import base64
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke(root, formats):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=False)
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
            assert base64.b64decode(image.data) == (root / args["output"]).read_bytes()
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
            author, "create_figure", scene=scene, output_stem="original", formats=formats
        )
        assert all(item["items"] == 66 for item in result["outputs"])
        assert (await editor.call_tool("control", {"action": "acquire"})).isError
        await call(editor, "control", action="takeover")
        assert (await author.call_tool("control", {"action": "acquire"})).isError
        for fmt in formats:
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
            preview = await call(
                editor, "render_preview", path=target, output=fmt + ".png", include_image=True
            )
            assert preview["image_attached"] and preview["size"] == [1920, 1080]
            print(fmt, preview["renderer"], preview["size"], preview["font"])
        await call(editor, "control", action="release")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--format", choices=("pptx", "drawio", "both"), default="both")
    args = parser.parse_args()
    asyncio.run(
        smoke(args.directory, ["pptx", "drawio"] if args.format == "both" else [args.format])
    )
