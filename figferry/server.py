"""Local MCP service. All clients share a local writer lease."""

import json
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP, Image
from mcp.types import CallToolResult, TextContent

from . import __version__, core
from .lease import Control, home
from .model import Edit, Scene, flow
from .preview import find, font_status, preview


def build(workspace, controller, pipe=None, document=None, powerpoint=False):
    root = Path(workspace).resolve(strict=True)
    mcp = FastMCP(
        "FigFerry",
        instructions=(
            "Inspect first. Use native editable figures. Validate every region and compare previews. "
            "Only take over when explicitly requested. Release control at the end. "
            "File output does not control an open window."
        ),
        log_level="WARNING",
    )

    # FastMCP otherwise advertises its own distribution version to hosts.
    mcp._mcp_server.version = __version__

    def safe(name):
        p = (root / name).resolve()
        if p == root or not p.is_relative_to(root) or p.is_relative_to(home()):
            raise ValueError("Outside the configured FigFerry workspace")
        return p

    if powerpoint:
        from .office.client import register

        register(mcp, safe, controller)

    if bool(pipe) != bool(document):
        raise ValueError("Supply both --impress-pipe and --impress-document")
    if pipe:
        from .impress import request

        current = safe(document)

        @mcp.tool()
        def inspect_impress() -> dict[str, Any]:
            """Verify the configured visible Impress window and inspect its current page."""
            return request(pipe, current)

        @mcp.tool()
        def edit_impress(id: str, text: str, revision: str) -> dict[str, Any]:
            """Change a single plain label in the configured visible Impress window. Does not save."""
            with controller.writing():
                return request(pipe, current, {"id": id, "text": text, "revision": revision})

    @mcp.tool()
    def status() -> dict[str, Any]:
        """Show the workspace, file/preview capabilities, font evidence and clients."""
        return {
            "version": __version__,
            "workspace": str(root),
            "file_formats": ["pptx", "drawio"],
            "impress_configured": bool(pipe),
            "powerpoint_enabled": powerpoint,
            "font": font_status(),
            "renderers": {k: find(k) for k in ("drawio", "soffice", "pdftoppm")},
            "control": controller.action(),
        }

    @mcp.tool()
    def control(
        action: Literal["status", "acquire", "takeover", "release"] = "status",
    ) -> dict[str, Any]:
        """Inspect or transfer the write lease. Only take over on explicit request."""
        return controller.action(action)

    @mcp.tool()
    def diagram_schema() -> dict[str, Any]:
        """Return the scene schema. Geometry in points. Stable IDs are unique within each page."""
        return Scene.model_json_schema()

    @mcp.tool()
    def create_figure(
        scene: dict[str, Any], output_stem: str, formats: list[str] | None = None
    ) -> dict[str, Any]:
        """Create editable files from a validated scene, e.g. formats ["pptx","drawio"]. Images are workspace-relative."""
        data = Scene.model_validate(scene)
        with controller.writing():
            return core.create(
                data,
                safe(output_stem),
                formats if formats is not None else ["pptx", "drawio"],
                root,
            )

    @mcp.tool()
    def create_flow(labels: list[str], output_stem: str, vertical: bool = False) -> dict[str, Any]:
        """Lay out a simple path of one to seven labels and write both formats."""
        with controller.writing():
            return core.create(flow(labels, vertical), safe(output_stem))

    @mcp.tool()
    def inspect_figure(path: str, offset: int = 0, limit: int = 150) -> dict[str, Any]:
        """Read page and object IDs, connector targets, findings and a revision for safe edits."""
        if offset < 0 or not 1 <= limit <= 300:
            raise ValueError("Use offset >= 0 and limit 1..300")
        data = core.inspect(safe(path))
        rows = [dict(page=p["id"], **item) for p in data["pages"] for item in p["items"]]
        visible = rows[offset : offset + limit]
        if len(json.dumps(visible)) > 1_000_000:
            raise ValueError("Large result. Reduce limit.")
        return {**core.summary(data), "objects": visible, "more": offset + limit < len(rows)}

    @mcp.tool()
    def edit_figure(path: str, output: str, edits: list[Edit], sha256: str) -> dict[str, Any]:
        """Apply page-scoped text, position and color edits to a new file with the inspected source revision."""
        with controller.writing():
            return core.modify(safe(path), safe(output), edits, sha256)

    @mcp.tool()
    def render_preview(
        path: str, output: str, page: int = 1, include_image: bool = False
    ) -> CallToolResult:
        """Render a new PNG. Set include_image to send it to the host for visual review. Pages start at one."""
        with controller.writing():
            png = safe(output)
            meta = preview(safe(path), png, page)
            attach = include_image and png.stat().st_size <= 3_000_000
            meta["image_attached"] = attach
            content = [TextContent(type="text", text=json.dumps(meta, ensure_ascii=False))]
            if attach:
                content.append(Image(path=png).to_image_content())
            return CallToolResult(content=content, structuredContent=meta)

    return mcp


def serve(workspace, client=None, pipe=None, document=None, powerpoint=False):
    ctrl = Control(client)
    try:
        build(workspace, ctrl, pipe, document, powerpoint).run(transport="stdio")
    finally:
        ctrl.close()
