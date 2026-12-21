"""Normalize font references in a new PowerPoint copy, including grouped shapes and notes."""

from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from lxml import etree as ET
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement

from . import FONT

PROPERTIES = {qn("a:rPr"), qn("a:defRPr"), qn("a:endParaRPr")}
FONT_TAGS = {qn("a:latin"), qn("a:ea"), qn("a:cs"), qn("a:sym"), qn("a:font")}


def apply_fonts(xml):
    tree = ET.fromstring(xml, ET.XMLParser(resolve_entities=False, no_network=True))
    for el in tree.iter():
        if el.tag in FONT_TAGS and el.get("typeface") is not None:
            el.set("typeface", FONT)
            for attr in ("panose", "pitchFamily", "charset"):
                el.attrib.pop(attr, None)
        if el.tag in (qn("a:r"), qn("a:fld")) and el.find(qn("a:rPr")) is None:
            el.insert(0, OxmlElement("a:rPr"))
    for pr in list(tree.iter()):
        if pr.tag not in PROPERTIES:
            continue
        for tag in ("a:latin", "a:ea", "a:cs"):
            old = pr.find(qn(tag))
            if old is not None:
                pr.remove(old)
        before = {qn(t) for t in ("a:sym", "a:hlinkClick", "a:hlinkMouseOver", "a:rtl", "a:extLst")}
        idx = next((i for i, child in enumerate(pr) if child.tag in before), len(pr))
        for name in ("a:latin", "a:ea", "a:cs"):
            node = OxmlElement(name)
            node.set("typeface", FONT)
            pr.insert(idx, node)
            idx += 1
    return ET.tostring(tree, encoding="UTF-8", xml_declaration=True, standalone=True)


def normalized(data: bytes):
    result = BytesIO()
    with ZipFile(BytesIO(data)) as src, ZipFile(result, "w") as out:
        if sum(i.file_size for i in src.infolist()) > 256_000_000:
            raise ValueError("Presentation too large")
        if len(src.namelist()) != len(set(src.namelist())):
            raise ValueError("Duplicate presentation members")
        for entry in src.infolist():
            part = entry.filename
            body = src.read(entry)
            if part.startswith("ppt/") and part.endswith(".xml"):
                body = apply_fonts(body)
            out.writestr(entry, body)
    return result.getvalue()


def copy_with_font(source, output):
    import tempfile

    from .core import digest, publish
    from .slides import load

    src, dst = Path(source), Path(output)
    if src.suffix.lower() != ".pptx" or dst.suffix.lower() != ".pptx":
        raise ValueError("Use .pptx files")
    if dst.exists():
        raise FileExistsError("Choose a fresh output path")
    before = load(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as d:
        file = Path(d) / "normalized.pptx"
        file.write_bytes(normalized(src.read_bytes()))
        after = load(file)
        if [len(s.shapes) for s in before.slides] != [len(s.shapes) for s in after.slides]:
            raise ValueError("Slide structure changed")
        publish(file, dst)
    return {"path": str(dst.resolve()), "font": FONT, "sha256": digest(dst), "mode": "file"}
