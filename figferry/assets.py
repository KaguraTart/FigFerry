"""Local artwork only. Do not turn arbitrary paths into image attachments."""

from io import BytesIO
from pathlib import Path

from PIL import Image


def raster(folder, n):
    root = Path(folder).resolve()
    path = (root / n.image).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > 12_000_000:
        raise ValueError("Use a local PNG or JPEG crop under the scene directory (max 12 MB)")
    with Image.open(path) as image:
        if image.format not in ("PNG", "JPEG") or image.width * image.height > 20_000_000:
            raise ValueError("Unsupported raster size or format")
        buf = BytesIO()
        image.convert("RGBA").save(buf, format="PNG")
        return buf.getvalue()
