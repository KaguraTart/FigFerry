"""Measure a local diagram. Evidence is kept separate from the author's design."""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from statistics import median

from .comparison import reference


def _ocr(image, engine):
    if engine == "none":
        return [], "none"
    with tempfile.TemporaryDirectory() as folder:
        image_path = Path(folder) / "page.png"
        image.save(image_path)
        if engine in ("auto", "vision") and sys.platform == "darwin" and shutil.which("swift"):
            swift = Path(__file__).with_name("recognize.swift")
            try:
                result = subprocess.run(
                    ["swift", str(swift), str(image_path), "zh-Hans", "en-US"],
                    capture_output=True,
                    timeout=75,
                    check=True,
                )
                rows = json.loads(result.stdout)
                for row in rows:
                    row["box"] = [v * s for v, s in zip(row["box"], image.size * 2)]
                return rows, "vision"
            except (OSError, subprocess.SubprocessError, ValueError):
                if engine == "vision":
                    raise ValueError("Local Vision recognition failed") from None
        if engine in ("auto", "tesseract") and shutil.which("tesseract"):
            try:
                langs = subprocess.run(
                    ["tesseract", "--list-langs"],
                    capture_output=True,
                    check=True,
                    text=True,
                    timeout=10,
                ).stdout.splitlines()[1:]
                available = "+".join(x for x in ("chi_sim", "eng") if x in langs)
                result = subprocess.run(
                    [
                        "tesseract",
                        str(image_path),
                        "stdout",
                        "-l",
                        available or "eng",
                        "--psm",
                        "11",
                        "tsv",
                    ],
                    capture_output=True,
                    check=True,
                    timeout=45,
                )
                data = csv.DictReader(
                    io.StringIO(result.stdout.decode("utf8")),
                    delimiter="\t",
                    quoting=csv.QUOTE_NONE,
                )
                return [
                    {
                        "box": [int(row[k]) for k in ("left", "top", "width", "height")],
                        "confidence": float(row["conf"]) / 100,
                        "text": row["text"],
                    }
                    for row in data
                    if row.get("text", "").strip() and float(row["conf"]) >= 0
                ], "tesseract"
            except (OSError, subprocess.SubprocessError, ValueError):
                if engine == "tesseract":
                    raise ValueError("Local Tesseract recognition failed") from None
    if engine != "auto":
        raise ValueError(f"Unavailable OCR engine: {engine}")
    return [], "unavailable"


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(int(v) for v in rgb)


def _frames(rgb, gray, mask, unit):
    import cv2 as cv
    import numpy as np

    height, width = mask.shape
    threshold = max(10, round(unit * 1.12))
    hits = []
    for plane in (mask, cv.threshold(gray, 0, 255, cv.THRESH_BINARY_INV + cv.THRESH_OTSU)[1]):
        contours, _ = cv.findContours(plane, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, w, h = cv.boundingRect(contour)
            if min(w, h) < threshold or (w > width * 0.98 and h > height * 0.98):
                continue
            ratio = cv.contourArea(contour) / ((w - 1) * (h - 1))
            if ratio < 0.69:
                continue
            rectangular = ratio > 0.92
            # A closed line can include a branch or two adjacent panels. Require
            # independent support along all four sides of each rectangle.
            box = plane[y : y + h, x : x + w]
            n = max(2, round(unit * 0.19))
            side = min(
                (box[:n].max(0) > 0).mean(),
                (box[-n:].max(0) > 0).mean(),
                (box[:, :n].max(1) > 0).mean(),
                (box[:, -n:].max(1) > 0).mean(),
            )
            if not rectangular and side > 0.62:
                rectangular = True
            if rectangular and side < 0.53:
                continue
            if not rectangular and (
                not 0.71 < ratio < 0.86
                or side > 0.78
                or cv.contourArea(cv.convexHull(contour)) > cv.contourArea(contour) * 1.09
            ):
                continue
            if len(hits) >= 3000:
                break
            hits.append(
                (float(side if rectangular else 1 - abs(ratio - 0.785)), x, y, w, h, rectangular)
            )
    keep = []
    for score, x, y, w, h, rect in sorted(hits, reverse=True):
        tol = max(2, unit * 0.16)
        if any(
            max(abs(x - u), abs(y - v), abs((x + w) - (u + a)), abs((y + h) - (v + b))) <= tol
            for u, v, a, b, _ in keep
        ):
            continue
        keep.append((x, y, w, h, rect))
        if len(keep) >= 800:
            break
    for x, y, w, h, rect in sorted(keep, key=lambda k: (-k[2] * k[3], k[1], k[0])):
        # Stride bounds work even for large nested panels.
        step = max(1, int((w * h / 5000) ** 0.5))
        sample = rgb[y + 2 : y + h - 2 : step, x + 2 : x + w - 2 : step].reshape(-1, 3)
        fill = np.median(sample, axis=0)
        outer = np.concatenate(
            [
                rgb[y : y + 2, x : x + w].reshape(-1, 3),
                rgb[y + h - 2 : y + h, x : x + w].reshape(-1, 3),
                rgb[y : y + h, x : x + 2].reshape(-1, 3),
                rgb[y : y + h, x + w - 2 : x + w].reshape(-1, 3),
            ]
        )
        ink = outer[np.argmax(np.abs(outer.astype(float) - fill).sum(1))]
        yield {
            "box": [x, y, w - 1, h - 1],
            "fill": _hex(fill),
            "stroke": _hex(ink),
            "kind": "rect" if rect else "ellipse",
        }


def _segments(mask, rgb, unit):
    import cv2 as cv
    import numpy as np

    length = max(10, round(unit * 1.4))
    for vertical in (False, True):

        def dims(k):
            # Even kernel lengths translate line coordinates after morphology.
            k |= 1
            return (1, k) if vertical else (k, 1)

        joined = cv.morphologyEx(
            mask, cv.MORPH_CLOSE, cv.getStructuringElement(cv.MORPH_RECT, dims(max(3, length // 4)))
        )
        straight = cv.morphologyEx(
            joined, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_RECT, dims(length))
        )
        count, _, stats, _ = cv.connectedComponentsWithStats(straight, 8)
        for x, y, w, h, _ in sorted(stats[1:count].tolist(), key=lambda r: -max(r[2:4]))[:1500]:
            if min(w, h) > max(3, unit * 0.36):
                continue
            patch = mask[y : y + h, x : x + w]
            density = (patch.max(axis=int(vertical)) > 0).mean()
            if (patch > 0).sum() / max(w, h) < 0.58 and max(w, h) < 3 * unit:
                continue
            if density < 0.42:
                continue
            ink = rgb[y : y + h, x : x + w][patch > 0]
            if len(ink) == 0:
                continue
            center = (w - 1) / 2 if vertical else (h - 1) / 2
            line = (
                [x + center, y, x + center, y + h - 1]
                if vertical
                else [x, y + center, x + w - 1, y + center]
            )
            yield {
                "line": line,
                "color": _hex(np.median(ink, axis=0)),
                "dashed": bool(density < 0.84),
            }


def _panels(lines, unit):
    """Find four independently supported sides even if a crossing breaks a contour."""
    from itertools import combinations

    horizontal, vertical = [], []
    for item in lines:
        x, y, u, v = item["line"]
        if not item["dashed"] and max(u - x, v - y) >= 3 * unit:
            if x == u:
                vertical.append((x, y, v))
            else:
                horizontal.append((y, x, u))
    # Bound the pairing work for large tables.
    for top, bottom in combinations(sorted(horizontal[:180]), 2):
        y, x1, x2 = top
        b, u1, u2 = bottom
        tol = min(unit * 1.6, (b - y) * 0.2, (x2 - x1) * 0.2)
        if b - y < unit * 3 or max(abs(x1 - u1), abs(x2 - u2)) > max(3, tol / 2):
            continue

        def side(left):
            start, end = (x1, u1) if left else (x2, u2)
            candidates = []
            for x, t, z in vertical[:180]:
                a, c = (start - x, end - x) if left else (x - start, x - end)
                gaps = (a, c, t - y, b - z)
                if min(gaps) >= -2 and max(gaps) <= tol:
                    candidates.append((max(gaps) - min(gaps), x, gaps))
            return min(candidates, default=None)

        left, right = side(True), side(False)
        if not left or not right:
            continue
        w, h = right[1] - left[1], b - y
        inset = median(left[2] + right[2])
        # Tangent stroke samples begin a few pixels inside the theoretical corner.
        radius = inset + (2 * inset + 1) ** 0.5 + 1 if inset >= 2 else 0
        yield {"box": [left[1], y, w, h], "radius": round(min(0.5, radius / min(w, h)), 4)}


def _ink_box(image, rect):
    import numpy as np

    h, w = image.shape
    x, y, a, b = rect
    left, t = max(0, round(x)), max(0, round(y))
    patch = image[t : min(h, round(y + b)), left : min(w, round(x + a))]
    if not patch.size:
        return rect
    # Measure actual text ink inside an OCR rectangle, without expanding into its border.
    iy, ix = np.where(
        np.abs(patch.astype(float) - np.median(patch)) > max(25, np.ptp(patch) * 0.30)
    )
    if len(ix) < 3:
        return rect
    return [int(left + ix.min()), int(t + iy.min()), int(np.ptp(ix) + 1), int(np.ptp(iy) + 1)]


def _math_runs(text):
    """Mark candidate spans. Do not infer missing subscripts from Latin letters."""
    runs = []
    for match in re.finditer(r"[^\u3400-\u9fff\u3000-\u303f]+", text):
        token = match[0].strip()
        if not token or not re.search(
            r"[=^_²³¹√±×∑∫→α-ωΑ-Ω₀-₉ᵢⱼₐ-ₜ⁰-⁹]|\b[A-Za-z]\d|"
            r"\b[A-Za-z]{1,2}\b|\b[A-Z][a-z]+\d+\b|\b(?:sin|cos|log|exp|tanh|sigmoid)\b",
            token,
        ):
            continue
        # The OCR reading is evidence. Only normalize explicit script glyphs in the hint.
        formula = re.sub(
            r"[₀-₉₊₋₌₍₎ᵢⱼₐ-ₜ]+", lambda m: "_{" + unicodedata.normalize("NFKC", m[0]) + "}", token
        )
        formula = re.sub(
            r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾]+",
            lambda m: "^{" + unicodedata.normalize("NFKC", m[0]) + "}",
            formula,
        )
        runs.append({"ocr": token, "tex_hint": formula.replace("−", "-")})
    return runs


def _type_size(text, ink, is_formula):
    """Use visible ink, not OCR padding, to suggest an initial point size."""
    from .layout import text_size

    width, height = ink[2:]
    if min(width, height) <= 0:
        return None
    # OCR often flattens subscripts. Do not assume baseline letters for missing glyphs.
    han = len(re.findall(r"[\u3400-\u9fff]", text))
    if is_formula and not han:
        return None
    em = text_size(text.replace("$", "").strip(), 1)[0]
    from_height = height / (0.96 if han else 0.78)
    from_width = width / max(em, 0.1)
    if not 0.7 <= from_width / from_height <= 1.42:
        return round(from_height, 2)
    return round(0.7 * from_width + 0.3 * from_height, 2)


def measure(root, name, *, width=None, crop=None, ocr="auto", trace=False):
    """Crop in source pixels. Return every position in global slide coordinates."""
    import cv2 as cv
    import numpy as np

    image = reference(root, name)
    factor = (
        width if width is not None else min(image.width, 4032, 4032 * image.width / image.height)
    ) / image.width
    if not 0 < max(image.size) * factor <= 4032:
        raise ValueError("Use positive slide dimensions up to 4032 points")
    x, y, w, h = crop if crop is not None else [0, 0, *image.size]
    if (
        any(type(v) is not int for v in (x, y, w, h))
        or min(x, y) < 0
        or min(w, h) < 3
        or x + w > image.width
        or y + h > image.height
    ):
        raise ValueError("Use a crop [x,y,width,height] in source pixels inside the image")
    local = image.crop((x, y, x + w, y + h))
    rows, engine = _ocr(local, ocr)
    rgb = np.asarray(local)
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    unit = float(
        np.clip(np.median([r["box"][3] for r in rows]) if rows else min(image.size) / 50, 6, 52)
    )
    mask = cv.adaptiveThreshold(
        gray, 255, cv.ADAPTIVE_THRESH_MEAN_C, cv.THRESH_BINARY_INV, int(unit) // 2 * 2 + 1, 25
    )

    def scale(coords, is_line=False):
        offset = [x, y, x if is_line else 0, y if is_line else 0]
        return [round((v + d) * factor, 3) for v, d in zip(coords, offset)]

    frames = list(_frames(rgb, gray, mask, unit))
    if trace:
        from .topology import trace as trace_image

        return {
            "pixels": list(image.size),
            "width": image.width * factor,
            "height": image.height * factor,
            "pixels_to_points": factor,
            "crop_pixels": [x, y, w, h],
            **trace_image(rgb, mask, frames, unit, scale, factor),
        }
    for f in frames:
        f["box"] = scale(f["box"])
    lines = list(_segments(mask, rgb, unit))
    panels = list(_panels(lines, unit))[:160]
    for item in panels:
        item["box"] = scale(item["box"])
    for line in lines:
        line["line"] = scale(line["line"], True)
    labels = []
    for r in rows[:1500]:
        v = r["text"]
        box = scale(_ink_box(gray, r["box"]))
        math = _math_runs(v)
        labels.append(
            {
                "text": v,
                "box": scale(r["box"]),
                "ink": box,
                "font_size_hint": _type_size(v, box, bool(math)),
                "confidence": round(r["confidence"], 3),
                "formula_candidate": bool(math),
                "math_spans": math,
            }
        )
    return {
        "pixels": list(image.size),
        "width": image.width * factor,
        "height": image.height * factor,
        "pixels_to_points": factor,
        "crop_pixels": [x, y, w, h],
        "ocr": engine,
        "frames": frames,
        "panels": panels,
        "labels": labels,
        "segments": lines,
        "next": "Use global points. Check ink and font sizes against the source. Transcribe math as $LaTeX$ in text and review.texts. Confirm arrow tips and trace long dashed segments.",
    }
