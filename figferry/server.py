"""Local MCP service. All clients share a local writer lease."""

import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP, Image
from mcp.types import CallToolResult, TextContent
from pydantic import Field

from . import __version__, core
from .lease import Control, home
from .model import Edit, Scene, flow
from .preview import find, font_status, preview


class SessionControls:
    """Bind one control to the lifetime of each MCP connection, including HTTP DELETE."""

    def __init__(self, client, powerpoint):
        self.client = client or os.getenv("FIGFERRY_CLIENT")
        self.powerpoint = powerpoint

    @asynccontextmanager
    async def lifespan(self, mcp):
        self.mcp = mcp
        state = {}
        try:
            yield state
        finally:
            if "control" in state:
                state["control"].close()

    def current(self):
        ctx = self.mcp.get_context().request_context
        state = ctx.lifespan_context
        if "control" not in state:
            params = ctx.session.client_params
            info = params.clientInfo if params else None
            name = self.client or (getattr(info, "title", None) or getattr(info, "name", "MCP"))
            state["control"] = Control(" ".join(name.split()), powerpoint=self.powerpoint)
        return state["control"]

    @property
    def label(self):
        return self.current().label

    def action(self, op="status"):
        return self.current().action(op)

    def writing(self):
        return self.current().writing()


class FigureServer(FastMCP):
    """Only advertise agents after a real request on an initialized MCP connection."""

    async def list_tools(self):
        if self.sessions:
            self.sessions.current()
        return await super().list_tools()

    async def call_tool(self, name, arguments):
        if self.sessions:
            self.sessions.current()
        return await super().call_tool(name, arguments)


def image_result(meta, png, include_image, saved):
    if not saved:
        meta.pop("path", None)
    meta["image_attached"] = bool(include_image and png.stat().st_size <= 3_000_000)
    content = [TextContent(type="text", text=json.dumps(meta, ensure_ascii=False))]
    if meta["image_attached"]:
        content.append(Image(path=png).to_image_content())
    return CallToolResult(content=content, structuredContent=meta)


def build(workspace, controller, pipe=None, document=None, powerpoint=False, default_format="pptx"):
    if default_format not in core.TARGETS:
        raise ValueError("Select a single default target")
    root = Path(workspace).resolve(strict=True)
    sessions = controller if isinstance(controller, SessionControls) else None
    mcp = FigureServer(
        "FigFerry",
        lifespan=sessions.lifespan if sessions else None,
        instructions=(
            f"Create one editable file per request. Configured default: {default_format}. "
            "Use PowerPoint PPTX unless configured or explicitly asked for draw.io or WPS (PPTX). "
            "Keep scenes, previews and working files out of the output folder. "
            "For live drawing send scene directly to powerpoint_insert and do not create a file. "
            "Inspect first. Use native editable figures. Validate every region and compare previews. "
            "Only take over when explicitly requested. Release control at the end. "
            "File output does not control an open window."
        ),
        log_level="WARNING",
    )

    mcp.sessions = sessions
    # FastMCP otherwise advertises its own distribution version to hosts.
    mcp._mcp_server.version = __version__

    def safe(name):
        p = (root / name).resolve()
        if p == root or not p.is_relative_to(root) or p.is_relative_to(home()):
            raise ValueError("Outside the configured FigFerry workspace")
        return p

    if powerpoint:
        from .office.client import register

        register(mcp, safe, controller, root)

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
            "default_format": default_format,
            "single_output": True,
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
        scene: dict[str, Any],
        output_stem: str,
        formats: Annotated[list[core.Target], Field(min_length=1, max_length=1)] | None = None,
        format: core.Target | None = None,
    ) -> dict[str, Any]:
        """Create ONE editable file. Omit format for the configured default (normally PPTX). Use drawio or wps only on request. Legacy formats accepts one item. Images are workspace-relative."""
        if formats is not None and format is not None:
            raise ValueError("Pass just one format")
        data = Scene.model_validate(scene)
        with controller.writing():
            return core.create(
                data,
                safe(output_stem),
                formats if formats is not None else format,
                root,
                default=default_format,
            )

    @mcp.tool()
    def create_flow(
        labels: list[str],
        output_stem: str,
        vertical: bool = False,
        format: core.Target | None = None,
    ) -> dict[str, Any]:
        """Write ONE editable diagram of one to seven labels. Omit format for the configured default (normally PPTX). Use drawio or wps only on request."""
        with controller.writing():
            return core.create(
                flow(labels, vertical), safe(output_stem), format, default=default_format
            )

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
        path: str | None = None,
        output: str | None = None,
        page: int = 1,
        include_image: bool = False,
        scene: dict[str, Any] | None = None,
        format: core.Target | None = None,
    ) -> CallToolResult:
        """Review a path OR draft scene without saving any files. Request include_image for inline review. Set output only for a separately requested PNG export."""
        if (path is None) == (scene is None) or (path is not None and format is not None):
            raise ValueError("Provide a path or a scene. Only a scene takes format.")
        with controller.writing(), tempfile.TemporaryDirectory() as tmp:
            if scene is not None:
                draft = core.create(
                    Scene.model_validate(scene),
                    Path(tmp) / "draft",
                    format,
                    root,
                    default=default_format,
                )["outputs"][0]
                src = Path(draft.pop("path"))
            else:
                src = safe(path)
            png = safe(output) if output is not None else Path(tmp) / "preview.png"
            meta = preview(src, png, page)
            if scene is not None:
                meta["draft"] = draft
            return image_result(meta, png, include_image, output is not None)

    return mcp


def serve(
    workspace, client=None, pipe=None, document=None, powerpoint=False, default_format="pptx"
):
    controls = SessionControls(client, powerpoint)
    build(workspace, controls, pipe, document, powerpoint, default_format).run(transport="stdio")
