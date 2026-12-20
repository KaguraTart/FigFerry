"""One stdio service per host. All clients share a local writer lease."""

import json
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from . import __version__, core
from .lease import Control
from .model import Edit, Scene, flow
from .preview import find, font_status, preview


def build(workspace, controller):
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
        if p == root or not p.is_relative_to(root):
            raise ValueError("Outside the configured FigFerry workspace")
        return p

    @mcp.tool()
    def status() -> dict[str, Any]:
        """Show the workspace, file/preview capabilities, font evidence and clients."""
        return {
            "version": __version__,
            "workspace": str(root),
            "file_formats": ["pptx", "drawio"],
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
    def render_preview(path: str, output: str, page: int = 1) -> dict[str, Any]:
        """Render a saved document locally to a new PNG. Page numbers start at one. Review the PNG separately."""
        with controller.writing():
            return preview(safe(path), safe(output), page)

    return mcp


def serve(workspace, client=None):
    ctrl = Control(client)
    try:
        build(workspace, ctrl).run(transport="stdio")
    finally:
        ctrl.close()
