"""Compare matching page regions in memory. No reference pixels enter the output file."""

from itertools import pairwise
from math import dist
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

from . import DRAWING_DEFAULTS
from .model import Design


def read_image(path):
    with Image.open(path) as im:
        if im.format not in ("JPEG", "PNG") or im.width * im.height > 20_000_000:
            raise ValueError("Use a PNG or JPEG up to 20 megapixels")
        if "A" in im.getbands() or "transparency" in im.info:
            rgba = im.convert("RGBA")
            rgb = Image.new("RGB", im.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            return rgb
        return im.convert("RGB")


def reference(root, name):
    root = Path(root).resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > 24_000_000:
        raise ValueError("Use a local reference under the workspace, up to 24 MB")
    return read_image(path)


def design(root, name, regions=None, width=960):
    """Convert source pixel rectangles to the single coordinate space used by both backends."""
    image = reference(root, name)
    factor = width / image.width
    if not 0 < width <= 4032 or not 0 < image.height * factor <= 4032:
        raise ValueError("Choose a width that keeps both dimensions within 4032 points")
    boxes = []
    for key, rect in (regions or {"canvas": [0, 0, *image.size]}).items():
        x, y, w, h = rect
        if min(x, y) < 0 or min(w, h) < 1 or x + w > image.width or y + h > image.height:
            raise ValueError(f"Region {key} must be inside the original in pixels")
        boxes.append({"id": key, "bounds": [v * factor for v in rect]})
    plan = Design.model_validate({"reference": name, "regions": boxes})
    return {
        "intent": "recreate",
        "drawing_defaults": DRAWING_DEFAULTS,
        "pixels": list(image.size),
        "pixels_to_points": factor,
        "width": width,
        "height": image.height * factor,
        "review": plan.model_dump(mode="json"),
        "next": "Transcribe texts and arrow pairs from the original before drawing. Put review on the page. Use these logical dimensions unchanged. PPTX automatically fits them on a fixed 16:9 slide.",
    }


def _crop(image, box, canvas):
    x, y, w, h = box
    sx, sy = image.width / canvas[0], image.height / canvas[1]
    rect = round(x * sx), round(y * sy), round((x + w) * sx), round((y + h) * sy)
    if rect[0] >= rect[2] or rect[1] >= rect[3]:
        raise ValueError("Review region is smaller than one reference or preview pixel")
    return image.crop(rect)


def _contrast(image):
    # Local contrast gives small labels and strokes weight even on a sparse white page.
    gray = image.convert("L")
    return ImageChops.subtract(
        gray.filter(ImageFilter.MaxFilter(3)), gray.filter(ImageFilter.MinFilter(3))
    )


def same_aspect(image, canvas):
    delta = abs(image.width * canvas[1] - image.height * canvas[0])
    return delta <= max(max(canvas), 0.005 * image.height * canvas[0])


def missing_leg(image, points, edge, canvas):
    """Check long explicit guide runs for Office rerouting in the actual rendered image."""
    sx, sy = image.width / canvas[0], image.height / canvas[1]
    if not (edge.via or edge.waypoints) or edge.width * min(sx, sy) < 0.8:
        return None
    rgb = tuple(bytes.fromhex(edge.color[1:]))
    pixels = image.load()
    margin = min(6, max(2, round(max(sx, sy) * 1.5)))
    for a, b in pairwise(points):
        if dist(a, b) < max(18, edge.width * 8):
            continue
        votes = 0
        steep = abs(a[0] - b[0]) * sx < abs(a[1] - b[1]) * sy
        samples = min(120, max(30, round(dist(a, b) * min(sx, sy))))
        for i in range(samples):
            t = (i + 0.5) / samples
            x, y = round((a[0] + (b[0] - a[0]) * t) * sx), round((a[1] + (b[1] - a[1]) * t) * sy)
            for delta in range(-margin, margin + 1):
                px, py = (x + delta, y) if steep else (x, y + delta)
                if (
                    0 <= px < image.width
                    and 0 <= py < image.height
                    and all(abs(v - w) < 50 for v, w in zip(pixels[px, py], rgb))
                ):
                    votes += 1
                    break
        if votes / samples < (0.14 if edge.dashed else 0.35):
            return a, b
    return None


def similarity(original, rendered, box, canvas):
    if not same_aspect(original, canvas) or not same_aspect(rendered, canvas):
        return 0.0
    a, b = (_crop(image, box, canvas) for image in (original, rendered))
    longest = max(a.size)
    scores = []
    for scale in (128, 512):
        size = tuple(max(1, round(v * min(1, scale / longest))) for v in a.size)
        left, right = (im.resize(size, Image.Resampling.LANCZOS) for im in (a, b))
        delta = ImageStat.Stat(ImageChops.difference(left, right)).mean
        color = 1 - sum(delta) / (3 * 255)
        u, v = _contrast(left), _contrast(right)
        total = ImageStat.Stat(u).sum[0] + ImageStat.Stat(v).sum[0]
        # Contrast-weighted Dice, instead of rewarding an exact match of blank margins.
        structure = 2 * ImageStat.Stat(ImageChops.darker(u, v)).sum[0] / total if total else color
        scores.append(0.65 * structure + 0.35 * color)
    return sum(scores) / len(scores)
