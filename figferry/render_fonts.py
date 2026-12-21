"""Process-local font choices. Never install or redistribute a font."""

import os
import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

from defusedxml.ElementTree import fromstring

from . import FONT, diagrams


def yahei():
    candidates = [
        Path("/Applications/Microsoft PowerPoint.app/Contents/Resources/DFonts"),
        Path.home() / "Library/Fonts",
    ]
    if os.getenv("FIGFERRY_FONT_DIR"):
        candidates.insert(0, Path(os.environ["FIGFERRY_FONT_DIR"]))
    if os.getenv("WINDIR"):
        candidates.append(Path(os.environ["WINDIR"]) / "Fonts")
    for path in candidates:
        files = [path / "msyh.ttc", path / "msyhbd.ttc"]
        if all(f.is_file() for f in files):
            return files
    return []


def office_env(tmp):
    fonts = yahei()
    if not fonts or os.getenv("FONTCONFIG_FILE"):
        return None
    doc = ET.Element("fontconfig")
    ET.SubElement(doc, "dir").text = str(fonts[0].parent)
    if Path("/System/Library/Fonts").is_dir():
        ET.SubElement(doc, "dir").text = "/System/Library/Fonts"
    elif Path("/etc/fonts/fonts.conf").is_file():
        ET.SubElement(doc, "include").text = "/etc/fonts/fonts.conf"
    ET.SubElement(doc, "cachedir").text = str(tmp / "cache")
    cfg = tmp / "fonts.conf"
    ET.ElementTree(doc).write(cfg, encoding="utf-8")
    return {**os.environ, "FONTCONFIG_FILE": str(cfg)}


def pdf_fonts(path):
    if not shutil.which("pdffonts"):
        return {}
    result = subprocess.run(
        ["pdffonts", str(path)],
        capture_output=True,
        check=False,
        text=True,
        errors="replace",
        timeout=15,
    )
    if result.returncode:
        return {}
    names = sorted(
        {line.split()[0].split("+")[-1] for line in result.stdout.splitlines()[2:] if line.strip()}
    )
    return {
        "pdf_fonts": names,
        "only_yahei": all("yahei" in n.lower() for n in names) if names else None,
    }


def svg_preview(source, page, folder, run, exe, png):
    files = yahei()
    if not files:
        return False
    try:
        import resvg_py
    except ImportError:
        return False
    doc = diagrams.load(source)
    if doc.get("host") != "FigFerry":
        return False
    target = doc.findall("diagram")[page - 1]
    model = target.find("mxGraphModel")
    width, height = (float(model.get(k, 0)) for k in ("pageWidth", "pageHeight"))
    if not (1 <= width <= 5400 and 1 <= height <= 5400):
        return False
    # A temporary background keeps the SVG viewport anchored even for sparse diagrams.
    root = model.find("root")
    marker = diagrams.vertex(
        root,
        "__canvas__",
        "1",
        "",
        diagrams.style(fillColor=model.get("background", "#FFFFFF"), strokeColor="none"),
        0,
        0,
        width / diagrams.SCALE,
        height / diagrams.SCALE,
    )
    root.remove(marker)
    root.insert(2, marker)
    work, svg = folder / "canvas.drawio", folder / "canvas.svg"
    ET.ElementTree(doc).write(work, encoding="utf-8", xml_declaration=True)
    run(exe, "-x", "-f", "svg", "--page-index", str(page), "-o", str(svg), str(work))
    tree = fromstring(svg.read_bytes())
    for elem in tree.iter():
        if elem.tag.endswith(("foreignObject", "script")):
            return False
        if elem.tag.endswith("image") and not elem.get(
            "{http://www.w3.org/1999/xlink}href", ""
        ).startswith("data:image/png"):
            return False
        # Keep explicit light-theme fill and stroke attributes. The SVG renderer
        # does not support the CSS light-dark() override emitted by draw.io.
        if "light-dark(" in elem.get("style", ""):
            del elem.attrib["style"]
    box = [float(n) for n in tree.get("viewBox", "").split()]
    if len(box) != 4 or box[:2] != [0, 0]:
        return False
    if abs(box[2] - width) > 2 or abs(box[3] - height) > 2:
        # Some exports round the page out to an eight-pixel boundary.
        marker = tree.find(".//*[@data-cell-id='__canvas__']")
        rect = marker.find(".//{*}rect") if marker is not None else None
        if rect is None or any(
            abs(float(rect.get(k, -1)) - expected) > 0.05
            for k, expected in (("x", 0), ("y", 0), ("width", width), ("height", height))
        ):
            return False
        if not (0 <= box[2] - width < 8 and 0 <= box[3] - height < 8):
            return False
    tree.set("viewBox", f"0 0 {width} {height}")
    tree.set("width", str(width))
    tree.set("height", str(height))
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    scale = 1920 / max(width, height)
    png.write_bytes(
        resvg_py.svg_to_bytes(
            svg_string=ET.tostring(tree, encoding="unicode"),
            font_files=[str(f) for f in files],
            font_family=FONT,
            skip_system_fonts=True,
            width=max(1, round(width * scale)),
            height=max(1, round(height * scale)),
        )
    )
    return True
