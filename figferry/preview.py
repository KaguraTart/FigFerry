"""Local renderers. Never return a placeholder in place of a preview."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from . import FONT, diagrams
from .core import backend, publish
from .render_fonts import office_env, pdf_fonts, svg_preview, yahei


def find(name):
    override = os.getenv("FIGFERRY_" + name.upper())
    if override:
        return shutil.which(override)
    local = Path(sys.executable).parent / name
    if local.is_file() and local.is_symlink() and os.access(local, os.X_OK):
        return str(local.resolve())
    exe = shutil.which(name)
    if exe:
        return exe
    extras = {
        "soffice": [
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            "LibreOffice/program/soffice.exe",
        ],
        "drawio": ["/Applications/draw.io.app/Contents/MacOS/draw.io", "draw.io/draw.io.exe"],
    }
    for item in extras.get(name, []):
        path = Path(os.getenv("PROGRAMFILES", "/")) / item
        if path.is_file():
            return str(path)
    return None


def font_status():
    info = {"requested": FONT, "local_font_files": bool(yahei())}
    if shutil.which("fc-match"):
        name = subprocess.run(
            ["fc-match", "-f", "%{family}", FONT],
            check=False,
            text=True,
            capture_output=True,
            timeout=10,
        ).stdout
        return {**info, "fontconfig": name, "fontconfig_match": FONT in name.split(",")}
    return {**info, "fontconfig_match": None}


def run(*args, env=None):
    result = subprocess.run(
        args, env=env, check=False, timeout=90, capture_output=True, text=True, errors="replace"
    )
    if result.returncode:
        raise RuntimeError(
            (result.stderr or result.stdout)[-800:] or f"Renderer exit {result.returncode}"
        )


def convert(pdf, png, page, canvas=None):
    scale = ["-scale-to", "1920"]
    if canvas:
        width, height = canvas
        factor = 1920 / max(width, height)
        size = max(1, round(width * factor)), max(1, round(height * factor))
        scale = ["-scale-to-x", str(size[0]), "-scale-to-y", str(size[1])]
    if find("pdftoppm"):
        run(
            find("pdftoppm"),
            "-f",
            str(page),
            "-l",
            str(page),
            "-singlefile",
            *scale,
            "-png",
            str(pdf),
            str(png.with_suffix("")),
        )
    else:
        import pypdfium2 as pdfium

        with pdfium.PdfDocument(str(pdf)) as doc:
            p = doc[page - 1]
            image = p.render(scale=1920 / max(p.get_size())).to_pil()
            if canvas and image.size != size:
                image = image.resize(size, Image.Resampling.LANCZOS)
            image.save(png)


def preview(source, output, page=1):
    source = Path(source).resolve()
    output = Path(output).absolute()
    if page < 1 or output.suffix.lower() != ".png":
        raise ValueError("Use a positive page and PNG output")
    if output.exists():
        raise FileExistsError("Choose a new PNG path")
    backend(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        png = folder / "preview.png"
        fonts = font_status()
        if source.suffix.lower() == ".pptx":
            from .math_preview import compatible

            source, math_count = compatible(source, folder)
            renderer = "soffice"
            if not find(renderer):
                raise RuntimeError("Install LibreOffice or set FIGFERRY_SOFFICE")
            run(
                find(renderer),
                "-env:UserInstallation=" + (folder / "profile").as_uri(),
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(folder),
                str(source),
                env=office_env(folder),
            )
            pdf = folder / (source.stem + ".pdf")
            if not pdf.is_file():
                raise RuntimeError("LibreOffice did not create a PDF")
            convert(pdf, png, page)
            if math_count:
                renderer = "soffice+math-preview"
                fonts["equation_preview_count"] = math_count
            fonts.update(pdf_fonts(pdf))
        else:
            renderer = "drawio"
            if not find(renderer):
                raise RuntimeError("Set FIGFERRY_DRAWIO to the draw.io Desktop executable")
            # Direct PNG export crops margins. The PDF renderer retains the page.
            pages = diagrams.inspect(source)["pages"]
            if page > len(pages):
                raise ValueError("Page does not exist")
            meta = pages[page - 1]
            canvas = meta["width"], meta["height"]
            pdf = folder / "diagram.pdf"
            if svg_preview(source, page, folder, run, find(renderer), png):
                renderer = "drawio-svg+resvg"
                fonts.update({"font_files": ["msyh.ttc", "msyhbd.ttc"], "system_fonts": False})
            else:
                run(
                    find(renderer),
                    "-x",
                    "-f",
                    "pdf",
                    "--page-index",
                    str(page),
                    "-o",
                    str(pdf),
                    str(source),
                )
                convert(pdf, png, 1, canvas if min(canvas) > 0 else None)
                fonts.update(pdf_fonts(pdf))
        with Image.open(png) as im:
            size = im.size
            im.verify()
        publish(png, output)
    return {
        "path": str(output),
        "renderer": renderer,
        "size": size,
        "font": fonts,
        "visual_review": "pending",
    }
