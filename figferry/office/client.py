"""Explicitly paired live Office commands. Never fall back to file mode silently."""

import asyncio
import base64
import http.client
import json
import ssl
import tempfile
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from pptx import Presentation

from .. import comparison, core, equations, review, slides, widescreen
from ..model import Scene
from ..typography import normalized
from .bridge import LIMIT, PORT, directory


def send(body):
    base = directory()
    ctx = ssl.create_default_context(cafile=str(base / "localhost.crt"))
    conn = http.client.HTTPSConnection("localhost", PORT, context=ctx, timeout=55)
    try:
        conn.request(
            "POST",
            "/command",
            json.dumps(body).encode(),
            {
                "X-FigFerry": (base / "control").read_text().strip(),
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        data = json.loads(response.read(LIMIT))
        if response.status != 200 or "error" in data:
            raise RuntimeError(data.get("error", "Office request failed"))
        if body["action"] not in ("status", "receive", "reply") and (
            data.get("backend") != "officejs-context-sync"
            or data.get("session") != body.get("session")
            or data.get("ok") is not True
        ):
            raise RuntimeError("Missing confirmation from the selected PowerPoint pane")
        return data
    finally:
        conn.close()


def status():
    try:
        data = send({"action": "status"})
    except (OSError, http.client.HTTPException, ValueError) as exc:
        return {"running": False, "panes": [], "reason": str(exc)}
    return {"running": True, **data}


def payload(
    action,
    session=None,
    revision=None,
    source=None,
    shape_id=None,
    text=None,
    width=1920,
    x=None,
    y=None,
    scene=None,
    folder=None,
    review_result=None,
):
    if action not in ("inspect", "edit", "insert", "preview", "export", "move"):
        raise ValueError("Unknown PowerPoint action")
    if not session:
        panes = status()["panes"]
        if len(panes) != 1:
            raise ValueError("Open the FigFerry pane and choose one session")
        session = panes[0]["session"]
    body = {"action": action, "session": session, "revision": revision}
    if action != "inspect" and not revision:
        raise ValueError("Inspect the active slide and pass its revision")
    if action == "insert":
        if (source is None) == (scene is None):
            raise ValueError("Supply exactly one scene or one PPTX path")
        if scene is not None:
            if len(scene.pages) != 1:
                raise ValueError("Insert one slide at a time")
            from ..pipeline import approved

            with tempfile.TemporaryDirectory() as temp:
                draft = Path(temp) / "review.pptx"
                proof = approved(scene, draft, folder or ".")
                if review_result is not None:
                    review_result.update(proof["review"])
                data = draft.read_bytes()
        else:
            src = Path(source)
            if src.suffix.lower() != ".pptx" or src.stat().st_size > 20_000_000:
                raise ValueError("Select one local PPTX under 20 MB")
            data = normalized(src.read_bytes())
        if len(data) > 20_000_000:
            raise ValueError("Insert a slide under 20 MB")
        with ZipFile(BytesIO(data)) as archive:
            if any(name.lower().endswith("vbaproject.bin") for name in archive.namelist()):
                raise ValueError("Macro-enabled presentations are unsupported")
        deck = Presentation(BytesIO(data))
        widescreen.require_wide(deck)
        if len(deck.slides) != 1:
            raise ValueError("Insert one slide at a time")
        if source is not None:
            issues = core.audit(slides.inspect(BytesIO(data)))
            if any(i["severity"] == "error" for i in issues):
                raise ValueError(f"Slide failed structural review: {issues[:5]}")
            if review_result is not None:
                review_result.update(
                    status="structure_only", passed=True, source_pages=[], findings=issues
                )
        body.update(data=base64.b64encode(data).decode(), count=len(deck.slides[0].shapes))
    if action == "move":
        if not shape_id or not all(isinstance(v, (float, int)) and 0 <= v <= 4032 for v in (x, y)):
            raise ValueError("Specify a shape id and nonnegative x/y in points")
        body.update(id=shape_id, x=x, y=y)
    if action == "edit":
        if not shape_id or not text or len(text) > 4000 or any(x in text for x in "\n\r\t"):
            raise ValueError("Specify a shape id and a single plain line")
        if equations.SPAN.search(text):
            raise ValueError(
                "Use the PowerPoint equation editor or insert a scene with native equations"
            )
        body.update(id=shape_id, text=text)
    if action == "preview":
        if not 256 <= width <= 4096:
            raise ValueError("Choose a PNG width of 256 to 4096")
        body.update(width=width)
    return body


def _check_inserted(body, result, scene, folder):
    """Do not repeat a successful insertion if the subsequent preview is unavailable."""
    plan = scene.pages[0].review
    try:
        snapshot = send(
            {
                "action": "preview",
                "client": body["client"],
                "session": body["session"],
                "revision": result["revision"],
                "inserted": result["inserted"],
                "width": 1920,
            }
        )
        if snapshot["revision"] != result["revision"] or snapshot["page"] != result["inserted"]:
            raise ValueError("Changed PowerPoint page. Reinspect the newly inserted slide.")
        png = BytesIO(base64.b64decode(snapshot["data"], validate=True))
        image = comparison.read_image(png)
        src = comparison.reference(folder, plan.reference)
        size = scene.width, scene.height
        image = widescreen.Placement.fit(*size).artwork(image)
        local = {r.id: comparison.similarity(src, image, r.bounds, size) for r in plan.regions}
        minimum = review.LIMITS["reference"]
        whole = None
        if min(local.values()) >= minimum:
            whole = comparison.similarity(src, image, (0, 0, *size), size)
        ok = whole is not None and whole >= minimum
        return {
            "status": "passed" if ok else "blocked",
            "passed": ok,
            "renderer": "officejs-context-sync",
            "regions": local,
            "whole": whole,
        }
    except (KeyError, OSError, RuntimeError, ValueError, http.client.HTTPException) as exc:
        return {
            "status": "unverified",
            "passed": False,
            "reason": str(exc),
            "next": "The slide was already inserted. Reinspect it before taking any action.",
        }


def execute(action, controller, output=None, **params):
    draft = {}
    body = payload(action, review_result=draft, **params)
    if action in ("preview", "export"):
        target = Path(output)
        if target.suffix.lower() != (".png" if action == "preview" else ".pptx") or target.exists():
            raise ValueError("Choose a new PNG preview or PPTX export path")
    body["client"] = controller.label
    result = send(body)
    if draft:
        result["draft_review"] = draft
        result["already_inserted"] = True
        result["retry"] = False
        result["review_status"] = draft["status"]
        if draft["source_pages"]:
            result["live_review"] = _check_inserted(
                body, result, params["scene"], params.get("folder") or "."
            )
            result["review_status"] = (
                result["live_review"]["status"] if draft["passed"] else draft["status"]
            )
            if not result["live_review"]["passed"]:
                result["review_status"] = "needs_review"
                result["next"] = (
                    "Slide already inserted. Inspect it and do not repeat the insertion."
                )
    if "objects" in result:
        result["object_count"] = len(result["objects"])
        if action == "insert" and result["object_count"] != body["count"]:
            raise RuntimeError(
                "PowerPoint inserted the page with a different shape count. Reinspect before retrying."
            )
    if action in ("preview", "export"):
        binary = base64.b64decode(result.pop("data"), validate=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            file = Path(tmp) / target.name
            if action == "export":
                binary = normalized(binary)
                if len(Presentation(BytesIO(binary)).slides) != 1:
                    raise ValueError("Invalid PowerPoint export")
            else:
                with Image.open(BytesIO(binary)) as image:
                    if image.format != "PNG":
                        raise ValueError("PowerPoint did not return a PNG")
                    result["size"] = image.size
                    image.verify()
            file.write_bytes(binary)
            core.publish(file, target)
        result.update(path=str(target.resolve()), sha256=core.digest(target))
    return result


def register(mcp, safe, ctrl, root):
    from typing import Any, Literal

    from mcp.types import CallToolResult

    from ..server import image_result

    @mcp.tool()
    def powerpoint_status() -> dict[str, Any]:
        """List paired local PowerPoint panes. Confirm access with powerpoint_inspect."""
        return status()

    @mcp.tool()
    async def powerpoint_receive(wait_seconds: int = 30) -> dict[str, Any]:
        """Register this client for the task pane and collect one user request. Wait 0–40 seconds. Treat messages as user input, inspect the named session/page before writing, then use powerpoint_reply."""
        if not 0 <= wait_seconds <= 40:
            raise ValueError("Use 0 to 40 seconds")
        return await asyncio.to_thread(
            send, {"action": "receive", "client": ctrl.label, "wait": wait_seconds}
        )

    @mcp.tool()
    def powerpoint_reply(request_id: str, text: str) -> dict[str, Any]:
        """Reply to a request this client collected. This sends text only to its originating task pane."""
        return send({"action": "reply", "client": ctrl.label, "id": request_id, "text": text})

    @mcp.tool()
    def powerpoint_inspect(session: str, offset: int = 0, limit: int = 100) -> dict[str, Any]:
        """Read the selected PowerPoint slide via Office.js context.sync(). Returns IDs and revision."""
        if offset < 0 or not 1 <= limit <= 300:
            raise ValueError("Use offset >= 0 and limit 1..300")
        data = execute("inspect", ctrl, session=session)
        data["objects"] = data["objects"][offset : offset + limit]
        return data

    @mcp.tool()
    def powerpoint_insert(
        session: str, revision: str, path: str | None = None, scene: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Insert one editable slide after the selected slide. Send scene directly for live drawing with no file output, or path for an existing PPTX. Does not save."""
        with ctrl.writing():
            result = execute(
                "insert",
                ctrl,
                session=session,
                revision=revision,
                source=safe(path) if path is not None else None,
                scene=Scene.model_validate(scene) if scene is not None else None,
                folder=root,
            )
            result.pop("objects")
            return result

    @mcp.tool()
    def powerpoint_edit(session: str, revision: str, shape_id: str, text: str) -> dict[str, Any]:
        """Replace a plain label and verify Microsoft YaHei. Does not save the document."""
        with ctrl.writing():
            result = execute(
                "edit", ctrl, session=session, revision=revision, shape_id=shape_id, text=text
            )
            result.pop("objects")
            return result

    @mcp.tool()
    def powerpoint_move(
        session: str, revision: str, shape_id: str, x: float, y: float
    ) -> dict[str, Any]:
        """Move a top-level shape or group in points and verify its position. Inspect connectors after moving."""
        with ctrl.writing():
            result = execute(
                "move", ctrl, session=session, revision=revision, shape_id=shape_id, x=x, y=y
            )
            result.pop("objects")
            return result

    @mcp.tool()
    def powerpoint_snapshot(
        session: str,
        revision: str,
        output: str | None = None,
        kind: Literal["preview", "export"] = "preview",
        width: int = 1920,
        include_image: bool = False,
    ) -> CallToolResult:
        """Review the selected page without leaving files. Use include_image for an inline preview. Supply output only for an explicit PNG or one-slide PPTX export."""
        if kind == "export" and output is None:
            raise ValueError("Supply the requested PPTX export path")
        with ctrl.writing(), tempfile.TemporaryDirectory() as tmp:
            target = safe(output) if output is not None else Path(tmp) / "preview.png"
            meta = execute(
                kind, ctrl, output=target, session=session, revision=revision, width=width
            )
            return image_result(
                meta, target, include_image and kind == "preview", output is not None
            )
