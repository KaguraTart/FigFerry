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

from . import DRAWING_DEFAULTS, __version__, comparison, core, pipeline, review, widescreen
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
            f"{DRAWING_DEFAULTS} Create one editable file per request. Configured default: {default_format}. "
            "Use PowerPoint PPTX unless configured or explicitly asked for draw.io or WPS (PPTX). "
            "All PPTX slides are fixed at 960 by 540 pt (16:9). Design new figures on that canvas. "
            "Keep source coordinates for reconstructions. The artwork is fitted and centered automatically. "
            "Keep scenes, previews and working files out of the output folder. "
            "For live drawing send scene directly to powerpoint_insert and do not create a file. "
            "Use measure_figure for coordinates and trace_figure for shared branches and projected solids. "
            "For PPTX, place verified formulas "
            "as inline $LaTeX$ in shape text for native Office Math. Keep prose outside the delimiters. "
            "For reconstruction, call design_figure, set scene.intent=recreate and transcribe "
            "each page.review (reference, regions, texts, arrows, "
            "bounds) from the original before drawing. Submit one complete scene directly to create_figure "
            "or powerpoint_insert. They batch all regions and stop automatically. Do not loop on audits. "
            "scene.mode defaults to standard (2 rounds), fast allows 1 and precision allows 5. "
            "Report needs_review findings without resubmission. A structure-only check "
            "does not establish fidelity. Never remove the plan to bypass a failed check. "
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
            "drawing_defaults": DRAWING_DEFAULTS,
            "pptx_template": widescreen.template(),
            "single_output": True,
            "review": {
                "limits": review.LIMITS,
                "max_repairs": pipeline.MAX_REPAIRS,
                "modes": pipeline.REPAIR_LIMITS,
                "default_mode": "standard",
            },
            "file_formats": ["pptx", "drawio"],
            "impress_configured": bool(pipe),
            "powerpoint_enabled": powerpoint,
            "powerpoint_equations": bool(find("pandoc")),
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
    def measure_figure(
        reference: str,
        width: float | None = None,
        crop: list[int] | None = None,
        ocr: Literal["auto", "vision", "tesseract", "none"] = "auto",
    ) -> dict[str, Any]:
        """Measure the original locally. Get shape boxes, colors, OCR text and math candidates and line segments in global points. Supply a source pixel crop [x,y,w,h] to inspect one area. Verify candidates before design."""
        from .measure import measure

        safe(reference)
        return measure(root, reference, width=width, crop=crop, ocr=ocr)

    @mcp.tool()
    def trace_figure(
        reference: str, width: float | None = None, crop: list[int] | None = None
    ) -> dict[str, Any]:
        """Trace candidate junctions, nonconnecting crossings, arrow tips, stacked layers and projected solids. Crops use original pixels. Positions are global drawing points. Check before binding."""
        from .measure import measure

        safe(reference)
        return measure(root, reference, width=width, crop=crop, ocr="none", trace=True)

    @mcp.tool()
    def design_figure(
        reference: str, regions: dict[str, list[float]] | None = None, width: float = 960
    ) -> dict[str, Any]:
        """Start replication. Supply a workspace PNG/JPEG and named [x,y,w,h] regions in source pixels. Returns canvas dimensions and a page.review template in points. Transcribe labels and arrow endpoints from the source before drawing."""
        safe(reference)
        return comparison.design(root, reference, regions, width)

    @mcp.tool()
    def audit_figure(
        scene: dict[str, Any], region: str | None = None, format: core.Target | None = None
    ) -> dict[str, Any]:
        """Review native draft without delivery. Use page.review from the original. Optional diagnostics only. Omit region to batch all regions. Reports IDs, evidence, fixes and scores."""
        return pipeline.check(
            Scene.model_validate(scene), root, format or default_format, region=region
        )

    @mcp.tool()
    def correct_figure(scene: dict[str, Any], format: core.Target | None = None) -> dict[str, Any]:
        """Apply targeted fixes, rerender and reaudit. Reuse the complete returned scene including its original review baseline. Returns unresolved findings without saving a file."""
        return pipeline.check(
            Scene.model_validate(scene), root, format or default_format, repair=True
        )

    @mcp.tool()
    def create_figure(
        scene: dict[str, Any],
        output_stem: str,
        formats: Annotated[list[core.Target], Field(min_length=1, max_length=1)] | None = None,
        format: core.Target | None = None,
    ) -> dict[str, Any]:
        """Create one editable file after review. For replication include page.review with source image, regions, exact texts and arrow pairs. Set scene.mode to fast, standard (default) or precision. Delivery is terminal even with needs_review. Omit format for PowerPoint by default."""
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
            png = safe(output) if output is not None else Path(tmp) / "preview.png"
            if scene is not None:
                src = core.output_path(Path(tmp) / "draft", format, default=default_format)
                _, data, report = pipeline.evaluate(
                    Scene.model_validate(scene), src, root, capture=(page, png, preview)
                )
                meta = report["pages"][page - 1].pop("preview")
                draft = {**core.summary(data), "review": report}
                meta["draft"] = draft
            else:
                src = safe(path)
                meta = preview(src, png, page)
            return image_result(meta, png, include_image, output is not None)

    return mcp


def serve(
    workspace, client=None, pipe=None, document=None, powerpoint=False, default_format="pptx"
):
    controls = SessionControls(client, powerpoint)
    build(workspace, controls, pipe, document, powerpoint, default_format).run(transport="stdio")
