import argparse
import json
import sys
from pathlib import Path

from . import __version__, comparison, core, pipeline, widescreen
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
    p = sub.add_parser("measure", help="Detect local shape, label and line coordinates")
    p.add_argument("reference", type=Path)
    p.add_argument("--width", type=float)
    p.add_argument("--crop", type=json.loads, help="Source pixel [x,y,width,height]")
    p.add_argument("--ocr", choices=("auto", "vision", "tesseract", "none"), default="auto")
    p = sub.add_parser(
        "trace", help="Find shared branches, crossing strokes, projected blocks and stacks"
    )
    p.add_argument("reference", type=Path)
    p.add_argument("--width", type=float)
    p.add_argument("--crop", type=json.loads, help="Source pixel [x,y,width,height]")
    p = sub.add_parser(
        "design", help="Measure the source image and convert named pixel regions to points"
    )
    p.add_argument("reference", type=Path)
    p.add_argument("--regions", type=json.loads, help="JSON map of names to [x,y,w,h] pixels")
    p.add_argument("--width", type=float, default=960)
    for action in ("audit", "correct"):
        p = sub.add_parser(action, help="Inspect a draft or return a corrected scene on stdout")
        p.add_argument("scene", type=Path)
        p.add_argument("--format", choices=core.TARGETS, default="pptx")
        if action == "audit":
            p.add_argument("--region", help="Review one named region on a single page")
            p.add_argument(
                "--preview", type=Path, help="Explicitly save this audit's PNG in scratch space"
            )
            p.add_argument("--page", type=int, default=1, help="Page for --preview")
    p = sub.add_parser("font", help="Save a separate PPTX copy using Microsoft YaHei throughout")
    p.add_argument("source", type=Path)
    p.add_argument("-o", "--output", type=Path, required=True)
    p = sub.add_parser("office", help="Local PowerPoint task pane")
    p.add_argument(
        "operation",
        choices=[
            "setup",
            "starter",
            "host",
            "status",
            "inspect",
            "insert",
            "edit",
            "move",
            "preview",
            "export",
        ],
    )
    for field in ("session", "revision", "text", "id"):
        p.add_argument("--" + field)
    p.add_argument("--x", type=float)
    p.add_argument("--y", type=float)
    for field in ("cert", "key", "source"):
        p.add_argument("--" + field, type=Path)
    p.add_argument("--scene", type=Path, help="Insert a single-page scene directly into PowerPoint")
    p.add_argument("--install", action="store_true")
    p.add_argument(
        "--upgrade", action="store_true", help="Update a matching paired FigFerry manifest"
    )
    p.add_argument("-o", "--output", type=Path)
    p.add_argument("--width", type=int, default=1920)
    p = sub.add_parser("impress", help="Inspect an explicitly selected, visible Impress window")
    p.add_argument("--pipe", required=True)
    p.add_argument("--document", type=Path, required=True)
    for field in ("id", "text", "revision"):
        p.add_argument("--" + field)
    for action in ("serve", "config", "bundle"):
        p = sub.add_parser(action)
        p.add_argument("--workspace", type=Path, default=Path.cwd())
        p.add_argument("--powerpoint", action="store_true")
        p.add_argument(
            "--format", choices=core.TARGETS, help="Default creation target (default: pptx)"
        )
        if action == "serve":
            p.add_argument("--client")
            p.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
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
            p.add_argument("--mode", choices=pipeline.REPAIR_LIMITS)
        else:
            p.add_argument("labels", nargs="+")
            p.add_argument("--vertical", action="store_true")
        p.add_argument("-o", "--output", required=True, type=Path, help="New file name or stem")
        p.add_argument("--format", choices=core.TARGETS, help="One target (default: pptx)")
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
        if args.transport == "streamable-http":
            from .local_http import serve_http

            return serve_http(
                args.workspace,
                args.client,
                args.impress_pipe,
                args.impress_document,
                args.powerpoint,
                args.format or "pptx",
            )
        from .server import serve

        return serve(
            args.workspace,
            args.client,
            args.impress_pipe,
            args.impress_document,
            args.powerpoint,
            args.format or "pptx",
        )
    try:
        result = execute(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.action in ("audit", "correct") and not result["passed"]:
            return 2
    except pipeline.ReviewBlocked as exc:
        print(json.dumps(exc.report, ensure_ascii=False), file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"FigFerry: {exc}", file=sys.stderr)
        return 1
    return 0


def execute(args):
    task = args.action
    if task in ("measure", "trace"):
        from .measure import measure

        return measure(
            args.reference.parent,
            args.reference.name,
            width=args.width,
            crop=args.crop,
            ocr=getattr(args, "ocr", "none"),
            trace=task == "trace",
        )
    if task == "design":
        return comparison.design(
            args.reference.parent, args.reference.name, args.regions, args.width
        )
    if task in ("audit", "correct"):
        return pipeline.check(
            Scene.model_validate_json(args.scene.read_bytes()),
            args.scene.parent,
            args.format,
            repair=task == "correct",
            region=getattr(args, "region", None),
            capture=(args.page, args.preview, preview) if getattr(args, "preview", None) else None,
        )
    if task == "office":
        from .office import bridge, client

        op = args.operation
        if args.scene and (op != "insert" or args.source or args.output):
            raise ValueError("Use --scene only with office insert, without --source or --output")
        if op == "starter":
            from .office.starter import starter

            if not args.output:
                raise ValueError("Select a new output with -o")
            return starter(args.output, args.source)
        if op == "setup":
            if not args.cert or not args.key:
                raise ValueError("Specify --cert and --key for trusted localhost TLS")
            return bridge.configure(args.cert, args.key, args.install or args.upgrade, args.upgrade)
        if op == "host":
            return bridge.serve()
        if op == "status":
            return client.status()
        ctrl = Control("CLI")
        try:
            if op == "inspect":
                return client.execute(op, ctrl, session=args.session)
            with ctrl.writing():
                return client.execute(
                    op,
                    ctrl,
                    args.output,
                    session=args.session,
                    revision=args.revision,
                    source=args.source,
                    scene=Scene.model_validate_json(args.scene.read_bytes())
                    if args.scene
                    else None,
                    folder=args.scene.parent if args.scene else None,
                    shape_id=args.id,
                    text=args.text,
                    width=args.width,
                    x=args.x,
                    y=args.y,
                )
        finally:
            ctrl.close()
    if task == "schema":
        return Scene.model_json_schema()
    if task == "config":
        return config(args.host, args.workspace, args.powerpoint, args.format)
    if task == "bundle":
        return bundle(args.folder, args.workspace, args.powerpoint, args.format)
    if task == "doctor":
        return {
            "version": __version__,
            "python": sys.version.split()[0],
            "default_format": "pptx",
            "pptx_template": widescreen.template(),
            "file_formats": ["pptx", "drawio"],
            "renderers": {n: find(n) for n in ("soffice", "drawio", "pdftoppm")},
            "powerpoint_equations": bool(find("pandoc")),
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
            if task == "font":
                from .typography import copy_with_font

                return copy_with_font(args.source, args.output)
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
            if task == "create":
                scene = Scene.model_validate_json(args.scene.read_bytes())
                if args.mode:
                    scene.mode = args.mode
                return core.create(
                    scene,
                    args.output,
                    args.format,
                    args.scene.parent,
                )
            return core.create(flow(args.labels, args.vertical), args.output, args.format)
    finally:
        ctrl.close()
