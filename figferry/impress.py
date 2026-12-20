"""Opt-in Impress adapter. Run this file with a Python that provides PyUNO."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def connect(pipe):
    import uno

    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local
    )
    ctx = resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
    return ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)


def inspect_current(desktop, path):
    import uno

    doc = desktop.getCurrentComponent()
    if not doc or not doc.supportsService("com.sun.star.presentation.PresentationDocument"):
        raise ValueError("No active Impress presentation")
    if not doc.URL.startswith("file:") or not Path(uno.fileUrlToSystemPath(doc.URL)).samefile(path):
        raise ValueError("Wrong active presentation. Check the configured file.")
    controller = doc.getCurrentController()
    if not controller.getFrame().getContainerWindow().isVisible():
        raise ValueError("Impress window is hidden")
    page = controller.getCurrentPage()
    objects = []
    refs = []
    for i in range(page.getCount()):
        s = page.getByIndex(i)
        refs.append(s)
        pos, size = s.getPosition(), s.getSize()
        objects.append(
            {
                "id": s.getName(),
                "type": s.getShapeType(),
                "text": s.getString() if hasattr(s, "getString") else None,
                "bounds_mm": [v / 100 for v in (pos.X, pos.Y, size.Width, size.Height)],
            }
        )
    info = {
        "backend": "impress-uno",
        "visible": True,
        "document": str(path),
        "instance": doc.RuntimeUID,
        "page": page.getName(),
        "number": page.Number,
        "objects": objects,
        "read_only": doc.isReadonly(),
    }
    info["revision"] = hashlib.sha256(json.dumps(info, sort_keys=True).encode()).hexdigest()
    return doc, refs, info


def single(e):
    if not e.hasMoreElements():
        raise ValueError("Select a shape containing simple text")
    item = e.nextElement()
    if e.hasMoreElements():
        raise ValueError("Complex text requires manual review")
    return item


def dispatch(request):
    desktop = connect(request["pipe"])
    doc, refs, state = inspect_current(desktop, request["document"])
    change = request.get("change")
    if change is None:
        return state
    if state["read_only"] or change["revision"] != state["revision"]:
        raise ValueError("Read-only or changed presentation. Inspect again.")
    hits = [k for k, obj in enumerate(state["objects"]) if obj["id"] == change["id"]]
    if len(hits) != 1:
        raise ValueError("Select one uniquely named top-level shape")
    index = hits[0]
    shape = refs[index]
    if not hasattr(shape, "createEnumeration"):
        raise ValueError("Select a text shape")
    paragraph = single(shape.createEnumeration())
    portion = single(paragraph.createEnumeration())
    if portion.TextPortionType != "Text" or not portion.getString():
        raise ValueError("Only plain text can be replaced")
    if inspect_current(desktop, request["document"])[2]["revision"] != state["revision"]:
        raise ValueError("The current slide changed during inspection")
    undo = doc.getUndoManager()
    undo.enterUndoContext("FigFerry")
    try:
        portion.setString(change["text"])
        cursor = shape.createTextCursor()
        cursor.gotoStart(False)
        cursor.gotoEnd(True)
        for attr in ("CharFontName", "CharFontNameAsian", "CharFontNameComplex"):
            cursor.setPropertyValue(attr, "Microsoft YaHei")
    finally:
        undo.leaveUndoContext()
    new = inspect_current(desktop, request["document"])[2]
    item = new["objects"][index]
    if (
        new["instance"] != state["instance"]
        or new["number"] != state["number"]
        or item["id"] != change["id"]
        or item["text"] != change["text"]
        or any(
            cursor.getPropertyValue(a) != "Microsoft YaHei"
            for a in ("CharFontName", "CharFontNameAsian", "CharFontNameComplex")
        )
    ):
        raise RuntimeError("Unconfirmed edit. Check Impress and use Undo before retrying.")
    if len(new["objects"]) != len(state["objects"]) or any(
        new["objects"][i] != obj for i, obj in enumerate(state["objects"]) if i != index
    ):
        raise RuntimeError("Other objects changed. Review the current slide.")
    return {
        "backend": "impress-uno",
        "page": new["page"],
        "revision": new["revision"],
        "before": state["objects"][index],
        "after": item,
        "saved": False,
    }


def request(pipe, document, change=None):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", pipe):
        raise ValueError("Use a simple local UNO pipe name")
    path = Path(document).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in (".pptx", ".odp"):
        raise ValueError("Configure an existing .pptx or .odp document")
    if change is not None and (
        not change.get("id")
        or not change.get("revision")
        or not change.get("text")
        or any(c in change["text"] for c in "\r\n\t")
    ):
        raise ValueError("Provide a revision, shape ID and one line of plain text")
    payload = {"pipe": pipe, "document": str(path), "change": change}
    try:
        proc = subprocess.run(
            [
                os.getenv("FIGFERRY_UNO_PYTHON", "/usr/bin/python3"),
                "-I",
                str(Path(__file__).resolve()),
            ],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=False,
            timeout=15,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Impress timed out. Inspect the current slide before retrying.") from exc
    if proc.returncode:
        raise RuntimeError(
            proc.stderr.strip()[-600:] + " Review the current window before retrying."
        )
    return json.loads(proc.stdout)


if __name__ == "__main__":
    try:
        print(json.dumps(dispatch(json.load(sys.stdin))))
    except Exception as exc:
        print(f"UNO: {exc}", file=sys.stderr)
        sys.exit(1)
