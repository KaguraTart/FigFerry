"""A temporary, offline compatibility view for renderers which skip DrawingML equations."""

from __future__ import annotations

from io import BytesIO
from zipfile import ZipFile

from pptx.util import Pt

from . import equations as eq
from . import layout, slides
from .model import Node


def _formula(text, size, color):
    import ziamath

    return ziamath.Latex(text, size=size, color=color, inline=True, margin=0)


def _parts(line, size, color, bold):
    for i, part in enumerate(eq.SPAN.split(line)):
        if part:
            if i % 2:
                formula = _formula(part, size, color)
                w, h = formula.getsize()
                yield w, h, None, formula
            else:
                w, h = layout.text_size(part, size, bold)
                yield w, h, part, None


def compatible(source, folder):
    """Only the temporary LibreOffice input is adapted. Never save over a user's source."""
    with ZipFile(source) as z:
        if not any(
            b"urn:figferry:equation-source:1" in z.read(n)
            for n in z.namelist()
            if n.startswith("ppt/slides/slide")
            and n.endswith(".xml")
            and z.getinfo(n).file_size <= 32_000_000
        ):
            return source, 0
    import resvg_py

    ppt = slides.load(source)
    count = 0
    for slide in ppt.slides:
        # Shapes saved by PowerPoint already have a host-generated fallback.
        shapes = list(slides.walk(slide.shapes))
        for shape in shapes:
            el = shape._element
            if not shape.has_text_frame or el.find(".//" + eq.META) is None:
                continue
            text, forms = eq.read(el)
            if not forms:
                raise ValueError("Equation missing from native shape")
            style = slides._text_style(shape)
            if not style or shape.rotation:
                raise ValueError("Use a native Office preview for rotated or mixed-size equations.")
            size = style["font_size"]
            bold = style["bold"]
            color = slides.solid_color(el.find(".//" + eq.A + "rPr")) or "#000000"
            lines = [list(_parts(line, size, color, bold)) for line in text.split("\n")]
            heights = [max(size, *(item[1] for item in line)) if line else size for line in lines]
            top = (
                shape.top.pt + (shape.height.pt - sum(heights) - 0.32 * size * (len(lines) - 1)) / 2
            )
            shape.text_frame.clear()
            # The text API removes ordinary runs only. An equation-only paragraph
            # left in place is stretched by some renderers to the entire text box.
            for math in list(el.iter(eq.A14 + "m")):
                math.getparent().remove(math)
            for row, height in zip(lines, heights):
                dx = shape.width.pt - sum(item[0] for item in row)
                x = shape.left.pt + dx * {"left": 0, "right": 1, "center": 0.5}[style["align"]]
                for w, h, word, formula in row:
                    if min(w, h) <= 0 or max(w, h) > 4032:
                        raise ValueError("Invalid equation extent")
                    y = top + (height - h) / 2
                    if formula is not None:
                        scale = min(4, 4096 / max(w, h))
                        png = resvg_py.svg_to_bytes(
                            svg_string=formula.svg(),
                            width=max(1, round(w * scale)),
                            height=max(1, round(h * scale)),
                            skip_system_fonts=True,
                        )
                        part = slide.shapes.add_picture(BytesIO(png), Pt(x), Pt(y), Pt(w), Pt(h))
                        count += 1
                    else:
                        n = Node(
                            id="part",
                            kind="text",
                            text=word,
                            x=x,
                            y=y,
                            w=w,
                            h=h,
                            size=size,
                            color=color,
                            bold=bold,
                        )
                        part = slides.draw_node(slide.shapes, n, folder)
                    # Keep group-space coordinates and the original stacking order.
                    el.addnext(part._element)
                    x += w
                top += height + 0.32 * size
    if count:
        dest = folder / "math-preview.pptx"
        ppt.save(dest)
        return dest, count
    return source, 0
