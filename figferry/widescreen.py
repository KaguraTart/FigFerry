"""Map logical drawing coordinates into the immutable PowerPoint template."""

from dataclasses import dataclass
from math import isclose

WIDTH = 960
HEIGHT = 540


def template():
    return {
        "width_pt": WIDTH,
        "height_pt": HEIGHT,
        "aspect": "16:9",
        "fit": "contain",
        "fixed": True,
    }


def require_wide(deck):
    """Existing presentations have one page size shared by every slide."""
    w, h = deck.slide_width, deck.slide_height
    if not w or not h or not isclose(w.pt, h.pt * 16 / 9, abs_tol=0.01):
        raise ValueError("FigFerry requires a 16:9 PowerPoint deck. The original is unchanged.")


@dataclass(frozen=True)
class Placement:
    scale: float
    left: float
    top: float

    @classmethod
    def fit(cls, width, height):
        scale = min(WIDTH / width, HEIGHT / height)
        return cls(
            scale, max(0, (WIDTH - width * scale) / 2), max(0, (HEIGHT - height * scale) / 2)
        )

    def point(self, xy):
        return (self.left + xy[0] * self.scale, self.top + xy[1] * self.scale)

    def page(self, page):
        """Place compiled objects once, preserving native anchors, units and normalized paths."""
        if self.scale == 1 and self.top == self.left == 0:
            return page
        nodes = []
        for n in page.nodes:
            x, y = self.point((n.x, n.y))
            nodes.append(
                n.model_copy(
                    update={
                        "x": x,
                        "y": y,
                        "w": n.w * self.scale,
                        "h": n.h * self.scale,
                        "line_width": n.line_width * self.scale,
                        "size": max(1, n.size * self.scale),
                    }
                )
            )
        edges = []
        for edge in page.edges:
            edges.append(
                edge.model_copy(
                    update={
                        "width": edge.width * self.scale,
                        "waypoints": [self.point(p) for p in edge.waypoints]
                        if edge.waypoints
                        else None,
                        "via": self.point(edge.via) if edge.via else None,
                    }
                )
            )
        return page.model_copy(update={"nodes": nodes, "edges": edges})

    def artwork(self, image):
        """Compare only the fitted canvas. Never include padding in the reference score."""
        if abs(image.width * 9 - image.height * 16) > 16:
            raise ValueError("Expected a full 16:9 slide preview")
        dx = round(self.left * image.width / WIDTH)
        dy = round(self.top * image.height / HEIGHT)
        if not dx and not dy:
            return image
        if 2 * dx >= image.width or 2 * dy >= image.height:
            raise ValueError("Fitted artwork is smaller than a preview pixel")
        return image.crop((dx, dy, image.width - dx, image.height - dy))
