import argparse
import json
import sys
from pathlib import Path

from . import __version__, core
from .hosts import HOSTS, bundle, config
from .lease import Control
from .model import Edit, Scene, flow
from .preview import find, font_status, preview


def main():
    parser = argparse.ArgumentParser(
        prog="figferry", description="Editable PowerPoint and draw.io figures"
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("doctor")
    sub.add_parser("schema")
    p = sub.add_parser("impress", help="Inspect an explicitly selected, visible Impress window")
    p.add_argument("--pipe", required=True)
    p.add_argument("--document", type=Path, required=True)
    for field in ("id", "text", "revision"):
        p.add_argument("--" + field)
    for action in ("serve", "config", "bundle"):
        p = sub.add_parser(action)
        p.add_argument("--workspace", type=Path, default=Path.cwd())
        if action == "serve":
            p.add_argument("--client")
            p.add_argument("--impress-pipe")
            p.add_argument("--impress-document")
        if action == "config":
            p.add_argument("host", choices=HOSTS)
        if action == "bundle":
            p.add_argument("folder", type=Path)
    for action in ("create", "flow"):
        p = sub.add_parser(action)
        if action == "create":
            p.add_argument("scene", type=Path)
        else:
            p.add_argument("labels", nargs="+")
            p.add_argument("--vertical", action="store_true")
        p.add_argument(
            "-o", "--output", required=True, type=Path, help="New file stem without extension"
        )
        p.add_argument("--format", choices=["pptx", "drawio", "both"], default="both")
    for action in ("inspect", "edit", "preview"):
        p = sub.add_parser(action)
        p.add_argument("source", type=Path)
        if action != "inspect":
            p.add_argument("-o", "--output", required=True, type=Path)
        if action == "preview":
            p.add_argument("--page", type=int, default=1)
        if action == "edit":
            p.add_argument("--page", required=True)
            p.add_argument("--id", required=True)
            for key in ["fill", "color", "text", "sha256"]:
                p.add_argument("--" + key)
            p.add_argument("--x", type=float)
            p.add_argument("--y", type=float)
    args = parser.parse_args()
    if args.action == "serve":
        from .server import serve

        return serve(args.workspace, args.client, args.impress_pipe, args.impress_document)
    try:
        result = execute(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(f"FigFerry: {exc}", file=sys.stderr)
        return 1
    return 0


def execute(args):
    task = args.action
    if task == "schema":
        return Scene.model_json_schema()
    if task == "config":
        return config(args.host, args.workspace)
    if task == "bundle":
        return bundle(args.folder, args.workspace)
    if task == "doctor":
        return {
            "version": __version__,
            "python": sys.version.split()[0],
            "file_formats": ["pptx", "drawio"],
            "renderers": {n: find(n) for n in ("soffice", "drawio", "pdftoppm")},
            "font": font_status(),
        }
    if task == "inspect":
        return core.inspect(args.source)
    if task == "impress":
        from .impress import request

        change = {"id": args.id, "text": args.text, "revision": args.revision}
        if all(v is None for v in change.values()):
            return request(args.pipe, args.document)
    ctrl = Control("CLI")
    try:
        with ctrl.writing():
            if task == "impress":
                return request(args.pipe, args.document, change)
            if task == "preview":
                return preview(args.source, args.output, args.page)
            if task == "edit":
                item = Edit(
                    page=args.page,
                    id=args.id,
                    text=args.text,
                    fill=args.fill,
                    color=args.color,
                    x=args.x,
                    y=args.y,
                )
                return core.modify(
                    args.source, args.output, [item], args.sha256 or core.digest(args.source)
                )
            formats = ("pptx", "drawio") if args.format == "both" else (args.format,)
            if task == "create":
                return core.create(
                    Scene.model_validate_json(args.scene.read_bytes()),
                    args.output,
                    formats,
                    args.scene.parent,
                )
            return core.create(flow(args.labels, args.vertical), args.output, formats)
    finally:
        ctrl.close()
