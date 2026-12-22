"""Editable Office Math in PowerPoint shapes. The input is TeX math, never a TeX document."""

from __future__ import annotations

import json
import re
import subprocess
from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

from lxml import etree as ET

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
A14 = "{http://schemas.microsoft.com/office/drawing/2010/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
META = "{urn:figferry:equation-source:1}tex"
SPAN = re.compile(r"(?<!\\)\$([^\s$\n](?:[^$\n]*[^\s$\n])?)\$(?!\d)")


def _plain_run(text):
    return {"t": "Math", "c": [{"t": "InlineMath"}, text]}


def _convert(tex):
    from .preview import find

    exe = find("pandoc")
    if not exe:
        raise ValueError(
            "Editable PowerPoint equations need local Pandoc. Install it or set FIGFERRY_PANDOC."
        )
    if len(tex) > 1000 or sum(map(len, tex)) > 200000 or any(len(t) > 4096 for t in tex):
        raise ValueError("Split very long formula collections into smaller scenes")
    # Use literal Math nodes instead of parsing Markdown or running a TeX engine.
    base = subprocess.run(
        [exe, "-f", "markdown", "-t", "json"],
        input=b"",
        capture_output=True,
        timeout=10,
        check=True,
    )
    doc = json.loads(base.stdout)
    doc["blocks"] = [{"t": "Para", "c": [_plain_run(t)]} for t in tex]
    proc = subprocess.run(
        [exe, "-f", "json", "-t", "pptx"],
        input=json.dumps(doc).encode(),
        capture_output=True,
        timeout=35,
        check=True,
    )
    with ZipFile(BytesIO(proc.stdout)) as deck:
        files = [k for k in deck.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", k)]
        maths = []
        for k in sorted(files, key=lambda v: int(re.search(r"\d+", v).group())):
            xml = ET.fromstring(deck.read(k), ET.XMLParser(resolve_entities=False, no_network=True))
            maths.extend(xml.iter(M + "oMath"))
    if len(maths) != len(tex) or any(e.find(".//" + M + "t") is None for e in maths):
        raise ValueError(
            "Cannot convert a formula to editable Office Math. Check TeX syntax. "
            + proc.stderr.decode("utf8", errors="replace")[:350]
        )
    return dict(zip(tex, maths))


def compile_scene(scene):
    for page in scene.pages:
        for n in page.nodes:
            if any(SPAN.search(v) for row in n.cells or () for v in row) or any(
                SPAN.search(v) for v in n.values or ()
            ):
                raise ValueError(f"Use a separate editable equation shape for math in {n.id}")
    labels = [n.text for page in scene.pages for n in page.nodes if "$" in n.text]
    sources = list(dict.fromkeys(t for text in labels for t in SPAN.findall(text)))
    return _convert(sources) if sources else {}


def compact(text):
    """Estimate ink width using glyphs rather than measuring TeX commands and braces."""

    def replace(match):
        v = match[1]
        v = re.sub(
            r"\\(?:math(?:rm|it|bf|cal|bb|sf)|text|operatorname|hat|widehat|dot|bar|overline|left|right)\b",
            "",
            v,
        )
        v = re.sub(
            r"\\(?:frac|dfrac)\{([^{}]+)\}\{([^{}]+)\}", lambda m: max(m[1], m[2], key=len), v
        )
        v = re.sub(r"\\(sin|cos|log|exp|max|min|arg|lim|tan|tanh)\b", r"\1", v)
        v = re.sub(r"\\[a-zA-Z]+", "α", v)
        return re.sub(r"[{}_^]|\\[,;!]", "", v)

    return SPAN.sub(replace, text)


def insert(paragraph, source, tree, style):
    wrapper = ET.SubElement(paragraph, A14 + "m", nsmap={"a14": A14[1:-1], "m": M[1:-1]})
    math = deepcopy(tree)
    for run in math.iter(M + "r"):
        old = run.find(A + "rPr")
        if old is not None:
            run.remove(old)
        run.insert(len(run) - 1, deepcopy(style))
    wrapper.append(math)
    # Store a source string for lossless round trips alongside (never in place of) the math.
    nv = paragraph.getparent().getparent().find(P + "nvSpPr/" + P + "cNvPr")
    ext = nv.find(A + "extLst")
    if ext is None:
        ext = ET.SubElement(nv, A + "extLst")
    uri = "{87D28FAF-2316-49C6-BA5B-507840564A35}"
    group = ext.find(A + "ext[@uri='" + uri + "']")
    if group is None:
        group = ET.SubElement(ext, A + "ext", uri=uri)
    record = ET.SubElement(group, META, nsmap={"ff": ET.QName(META).namespace})
    record.text = source
    record.set("check", _signature(math))


def _signature(math):
    import hashlib

    # Compare math content and structure independently of font, prefix and run styles.
    fields = []
    for e in math.iter():
        if not e.tag.startswith(M):
            continue
        kind = e.tag[len(M) :]
        if kind.endswith("Pr") or kind == "r":
            continue
        fields.append((kind, e.get(M + "val"), e.text if kind == "t" else None))
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def read(shape):
    """Read actual Office Math, including equations edited or re-saved in PowerPoint."""
    records = iter(shape.iter(META))
    equations = []
    lines = []
    for p in shape.findall(P + "txBody/" + A + "p"):
        parts = []
        for child in p:
            if child.tag in (A + "r", A + "fld"):
                parts.append(child.findtext(A + "t", ""))
            elif child.tag == A + "br":
                parts.append("\v")
            elif child.tag == A14 + "m":
                for math in child.iter(M + "oMath"):
                    record = next(records, None)
                    if record is not None and record.get("check") == _signature(math):
                        text = record.text
                    else:
                        text = _linear(math)
                    equations.append(text)
                    parts.append("$" + text + "$")
        lines.append("".join(parts))
    return "\n".join(lines), equations


def _linear(el):
    tag = ET.QName(el).localname
    if tag == "t":
        return el.text or ""
    if tag.endswith("Pr") or not el.tag.startswith(M):
        return ""

    def arg(name):
        child = el.find(M + name)
        return _linear(child) if child is not None else ""

    if tag in {"sSub", "sSup", "sSubSup"}:
        return arg("e") + "".join(
            op + "{" + arg(k) + "}" for k, op in (("sub", "_"), ("sup", "^")) if arg(k)
        )
    if tag == "f":
        return r"\frac{" + arg("num") + "}{" + arg("den") + "}"
    if tag == "rad":
        return r"\sqrt" + ("[" + arg("deg") + "]" if arg("deg") else "") + "{" + arg("e") + "}"
    if tag == "nary":
        op = el.find(M + "naryPr/" + M + "chr")
        value = op.get(M + "val", "∫") if op is not None else "∫"
        limits = "".join(
            sym + "{" + arg(k) + "}" for k, sym in (("sub", "_"), ("sup", "^")) if arg(k)
        )
        return value + limits + "{" + arg("e") + "}"
    if tag == "d":
        start = el.find(M + "dPr/" + M + "begChr")
        end = el.find(M + "dPr/" + M + "endChr")
        return (
            (start.get(M + "val", "(") if start is not None else "(")
            + arg("e")
            + (end.get(M + "val", ")") if end is not None else ")")
        )
    if tag == "acc":
        char = el.find(M + "accPr/" + M + "chr")
        return arg("e") + (char.get(M + "val", "") if char is not None else "")
    return "".join(_linear(c) for c in el)


def expose_math(slide):
    """PowerPoint wraps edited equation shapes with a legacy picture fallback."""
    for el in list(slide.iter(MC + "AlternateContent")):
        choice = el.find(MC + "Choice")
        if choice is None or choice.find(".//" + M + "oMath") is None:
            continue
        if len(choice) == 1 and choice[0].tag in (P + "sp", P + "grpSp"):
            el.getparent().replace(el, choice[0])
