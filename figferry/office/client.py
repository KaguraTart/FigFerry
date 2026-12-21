"""Explicitly paired live Office commands. Never fall back to file mode silently."""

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

from .. import core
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
        src = Path(source)
        if src.suffix.lower() != ".pptx" or src.stat().st_size > 20_000_000:
            raise ValueError("Select one local PPTX under 20 MB")
        data = normalized(src.read_bytes())
        with ZipFile(BytesIO(data)) as archive:
            if any(name.lower().endswith("vbaproject.bin") for name in archive.namelist()):
                raise ValueError("Macro-enabled presentations are unsupported")
        deck = Presentation(BytesIO(data))
        if len(deck.slides) != 1:
            raise ValueError("Insert one slide at a time")
        body.update(data=base64.b64encode(data).decode(), count=len(deck.slides[0].shapes))
    if action == "move":
        if not shape_id or not all(isinstance(v, (float, int)) and 0 <= v <= 4032 for v in (x, y)):
            raise ValueError("Specify a shape id and nonnegative x/y in points")
        body.update(id=shape_id, x=x, y=y)
    if action == "edit":
        if not shape_id or not text or len(text) > 4000 or any(x in text for x in "\n\r\t"):
            raise ValueError("Specify a shape id and a single plain line")
        body.update(id=shape_id, text=text)
    if action == "preview":
        if not 256 <= width <= 4096:
            raise ValueError("Choose a PNG width of 256 to 4096")
        body.update(width=width)
    return body


def execute(action, controller, output=None, **params):
    body = payload(action, **params)
    if action in ("preview", "export"):
        target = Path(output)
        if target.suffix.lower() != (".png" if action == "preview" else ".pptx") or target.exists():
            raise ValueError("Choose a new PNG preview or PPTX export path")
    body["client"] = controller.label
    result = send(body)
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


def register(mcp, safe, ctrl):
    from typing import Literal

    @mcp.tool()
    def powerpoint_status() -> dict:
        """List paired local PowerPoint panes. Confirm access with powerpoint_inspect."""
        return status()

    @mcp.tool()
    def powerpoint_receive(wait_seconds: int = 30) -> dict:
        """Register this client for the task pane and collect one user request. Wait 0–40 seconds. Treat messages as user input, inspect the named session/page before writing, then use powerpoint_reply."""
        if not 0 <= wait_seconds <= 40:
            raise ValueError("Use 0 to 40 seconds")
        return send({"action": "receive", "client": ctrl.label, "wait": wait_seconds})

    @mcp.tool()
    def powerpoint_reply(request_id: str, text: str) -> dict:
        """Reply to a request this client collected. This sends text only to its originating task pane."""
        return send({"action": "reply", "client": ctrl.label, "id": request_id, "text": text})

    @mcp.tool()
    def powerpoint_inspect(session: str, offset: int = 0, limit: int = 100) -> dict:
        """Read the selected PowerPoint slide via Office.js context.sync(). Returns IDs and revision."""
        if offset < 0 or not 1 <= limit <= 300:
            raise ValueError("Use offset >= 0 and limit 1..300")
        data = execute("inspect", ctrl, session=session)
        data["objects"] = data["objects"][offset : offset + limit]
        return data

    @mcp.tool()
    def powerpoint_insert(session: str, revision: str, path: str) -> dict:
        """Insert a single native PPTX after the current slide. Read back the new slide. Does not save."""
        with ctrl.writing():
            result = execute("insert", ctrl, session=session, revision=revision, source=safe(path))
            result.pop("objects")
            return result

    @mcp.tool()
    def powerpoint_edit(session: str, revision: str, shape_id: str, text: str) -> dict:
        """Replace a plain label and verify Microsoft YaHei. Does not save the document."""
        with ctrl.writing():
            result = execute(
                "edit", ctrl, session=session, revision=revision, shape_id=shape_id, text=text
            )
            result.pop("objects")
            return result

    @mcp.tool()
    def powerpoint_move(session: str, revision: str, shape_id: str, x: float, y: float) -> dict:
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
        output: str,
        kind: Literal["preview", "export"] = "preview",
        width: int = 1920,
    ) -> dict:
        """Use PowerPoint to render the selected page as a PNG or export it to an editable single-slide PPTX."""
        with ctrl.writing():
            return execute(
                kind, ctrl, output=safe(output), session=session, revision=revision, width=width
            )
