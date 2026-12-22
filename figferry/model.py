"""Shared drawing contract. All geometry is in points, measured from the top left."""

from __future__ import annotations

from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Id = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,95}$")]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Length = Annotated[float, Field(gt=0, le=4032)]
Port = Literal["top", "left", "bottom", "right"]


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Node(Spec):
    id: Id
    kind: Literal[
        "rect",
        "round",
        "ellipse",
        "diamond",
        "text",
        "table",
        "bar",
        "image",
        "path",
        "triangle",
        "junction",
    ] = "round"
    x: float
    y: float
    w: Length
    h: Length
    text: str = ""
    fill: Color | None = None
    stroke: Color | None = None
    opacity: float = Field(1, ge=0, le=1)
    rotation: float = Field(0, ge=-360, le=360)
    header_color: Color = "#FFFFFF"
    grid_color: Color | None = None
    line_width: float = Field(1.3, gt=0, le=50)
    color: Color = "#102D42"
    size: float = Field(16, gt=0, le=400)
    bold: bool = False
    align: Literal["left", "center", "right"] = "center"
    group: Id | None = None
    cells: list[list[str]] | None = None
    values: dict[str, float] | None = None
    image: str | None = None
    image_insets: tuple[float, float, float, float] | None = None
    reason: str | None = None
    points: list[tuple[float, float]] | None = Field(None, min_length=2, max_length=4096)
    dashed: bool = False
    radius: float | None = Field(None, ge=0, le=0.5)

    @field_validator("rotation", mode="before")
    @classmethod
    def normalize_turns(cls, angle):
        if isinstance(angle, (int, float)) and abs(angle) > 360:
            return angle % 360
        return angle

    @model_validator(mode="after")
    def valid(self):
        if self.kind == "junction" and (
            self.text or self.group or self.rotation or self.w > 0.05 or self.h > 0.05
        ):
            raise ValueError("Use page.junctions for small standalone branch points")
        if self.radius is not None and self.kind != "round":
            raise ValueError("Radius is a fraction of the shorter rounded rectangle side")
        if self.kind == "path":
            if not self.points or not (self.stroke or self.fill) or self.text:
                raise ValueError("Paths need points and a stroke or fill. Use a separate label.")
            if self.fill and len(self.points) < 3:
                raise ValueError("Filled paths need at least three points")
            if any(not 0 <= v <= 1 for xy in self.points for v in xy):
                raise ValueError("Use normalized path coordinates in [0, 1]")
        if self.kind in ("table", "bar") and self.group:
            raise ValueError("Keep native tables and charts at the top level")
        if self.kind == "table" and (
            not self.cells or not self.cells[0] or len(set(map(len, self.cells))) != 1
        ):
            raise ValueError(f"{self.id} needs a nonempty rectangular table")
        if self.kind == "bar":
            if self.h <= self.size * 3:
                raise ValueError(f"{self.id} needs space for bar labels")
            if not self.values or min(self.values.values()) < 0 or max(self.values.values()) <= 0:
                raise ValueError(f"{self.id} needs nonnegative bar data and a positive maximum")
        if self.kind == "image" and (not self.image or len((self.reason or "").strip()) < 8):
            raise ValueError("Use an image only for one irreducible local crop. Explain why.")
        if self.image_insets is not None:
            lft, top, right, bottom = self.image_insets
            if (
                self.kind != "image"
                or self.group
                or self.rotation
                or min(self.image_insets) < 0
                or lft + right >= self.w
                or top + bottom >= self.h
            ):
                raise ValueError(
                    "Image insets require a visible crop in a top-level unrotated frame"
                )
        if self.kind in ("bar", "table", "image") and self.text:
            raise ValueError("Use separate editable labels for data and image nodes")
        for field, kind in [
            ("cells", "table"),
            ("values", "bar"),
            ("image", "image"),
            ("reason", "image"),
            ("points", "path"),
        ]:
            if getattr(self, field) is not None and self.kind != kind:
                raise ValueError(f"{field} belongs on a {kind} node")
        return self


class Edge(Spec):
    id: Id
    source: Id
    target: Id
    start: Port | None = None
    end: Port | None = None
    start_at: float | None = Field(None, gt=0, lt=1)
    end_at: float | None = Field(None, gt=0, lt=1)
    color: Color = "#11796D"
    width: float = Field(2, gt=0, le=50)
    arrow: bool = True
    dashed: bool = False
    bend: bool = False
    turn: bool = False
    via: tuple[float, float] | None = None
    waypoints: list[tuple[float, float]] | None = Field(None, min_length=1, max_length=32)
    gap_at: list[Id] = Field(default_factory=list, max_length=32)
    reverse: bool = False
    head_size: Literal["sm", "med", "lg"] = "med"
    under: Id | None = None

    @model_validator(mode="after")
    def routing(self):
        if len(set(self.gap_at)) != len(self.gap_at) or self.id in self.gap_at:
            raise ValueError("Each gap must identify a distinct other connector")
        if sum([self.bend, self.turn, self.via is not None, self.waypoints is not None]) > 1:
            raise ValueError("Choose a single connector route")
        if (self.start_at is not None and not self.start) or (
            self.end_at is not None and not self.end
        ):
            raise ValueError("Specify the attachment side for each fractional port")
        return self


def endpoints(page):
    """Add bounding rectangles for native, top-level drawing groups."""
    items = {n.id: n for n in page.nodes}
    groups = {}
    for n in page.nodes:
        if n.group:
            groups.setdefault(n.group, []).append(n)
    for key, parts in groups.items():
        x = min(n.x for n in parts)
        y = min(n.y for n in parts)
        items[key] = Node(
            id=key,
            kind="rect",
            x=x,
            y=y,
            w=max(n.x + n.w for n in parts) - x,
            h=max(n.y + n.h for n in parts) - y,
        )
    return items


Box = tuple[float, float, Length, Length]


class Solid(Spec):
    """Projection of a front rectangle with a signed offset in slide points."""

    id: Id
    kind: Literal["prism", "stack"] = "prism"
    front: Box
    offset: tuple[float, float]
    layers: int = Field(3, ge=2, le=32)
    layer_fills: list[Color] | None = Field(None, min_length=1, max_length=31)
    fill: Color = "#DAE8F7"
    cap_fill: Color | None = None
    side_fill: Color | None = None
    stroke: Color | None = "#334155"
    line_width: float = Field(1, gt=0, le=50)
    text: str = ""
    size: float = Field(16, gt=0, le=400)
    color: Color = "#102D42"
    bold: bool = False

    @model_validator(mode="after")
    def check(self):
        if len(self.id) > 84 or max(map(abs, self.offset)) < 0.01:
            raise ValueError("Use a group ID of at most 84 characters and a nonzero offset")
        if self.kind == "prism" and min(map(abs, self.offset)) < 0.01:
            raise ValueError("A prism needs two visible projected sides")
        if self.layer_fills is not None and (
            self.kind != "stack" or len(self.layer_fills) != self.layers - 1
        ):
            raise ValueError("Specify one fill per rear sheet, nearest to farthest")
        return self


class Region(Spec):
    id: Id
    bounds: Box


class Design(Spec):
    """Independent inventory transcribed from the source before drawing."""

    reference: str | None = Field(default=None, min_length=1)
    regions: list[Region] = Field(min_length=1, max_length=100)
    texts: dict[Id, str] = Field(default_factory=dict)
    arrows: dict[Id, tuple[Id, Id]] = Field(default_factory=dict)
    links: dict[Id, tuple[Id, Id]] = Field(default_factory=dict)
    via_links: dict[Id, Annotated[list[Id], Field(min_length=1, max_length=128)]] = Field(
        default_factory=dict, max_length=10000
    )
    bounds: dict[Id, Box] = Field(default_factory=dict)
    rasters: dict[Id, Annotated[str, Field(min_length=8)]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def unique_regions(self):
        if len({r.id for r in self.regions}) != len(self.regions):
            raise ValueError("Use distinct region names")
        if any(a == b for a, b in self.arrows.values()):
            raise ValueError("Expected arrows require different endpoints")
        if self.links.keys() & self.arrows.keys() or any(a == b for a, b in self.links.values()):
            raise ValueError("Keep undirected links distinct from arrows and bind both ends")
        for key in self.via_links:
            self.branch_points(key)
        return self

    def branch_points(self, key: str):
        """Walk the specific source path. Connectivity alone cannot identify the input at a merge."""
        if key not in self.arrows:
            raise ValueError(f"Unknown arrow in via_links: {key}")
        current, target = self.arrows[key]
        seen = {current, target}
        points = []
        for name in self.via_links.get(key, ()):
            link = self.links.get(name)
            if not link or current not in link:
                raise ValueError(f"Disconnected branch {key} at link {name}")
            current = link[1] if current == link[0] else link[0]
            if current in seen:
                raise ValueError(f"Branch {key} revisits {current} at link {name}")
            points.append(current)
            seen.add(current)
        return points

    def arrow_sites(self, key: str):
        source, target = self.arrows[key]
        points = self.branch_points(key)
        return (points[-1] if points else source), target

    def check_against(self, original: Design, page_id: str):
        """Allow additional observations but never drop or rewrite existing evidence."""
        changes = []
        if self.reference != original.reference:
            changes.append("reference")
        for field in ("regions", "texts", "arrows", "links", "via_links", "rasters", "bounds"):
            before, after = getattr(original, field), getattr(self, field)
            if field == "regions":
                before = {r.id: r.bounds for r in before}
                after = {r.id: r.bounds for r in after}
            changed = [key for key, value in before.items() if after.get(key) != value]
            if changed:
                changes.append(f"{field} [{', '.join(changed[:12])}]")
        if changes:
            raise ValueError(
                f"Restore original review on {page_id}: {', '.join(changes)}. "
                "For a new transcription, start a fresh draft from the source."
            )


class Page(Spec):
    id: Id
    nodes: list[Node] = Field(default_factory=list, max_length=5000)
    solids: list[Solid] = Field(default_factory=list, max_length=1600)
    junctions: dict[Id, tuple[float, float]] = Field(default_factory=dict, max_length=3000)
    edges: list[Edge] = Field(default_factory=list, max_length=10000)
    review: Design | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.solids or self.junctions:
            from .projection import expand

            self.nodes = expand(self)
            # A serialised correction must not expand the same parts a second time.
            self.solids = []
            self.junctions = {}
        if not 1 <= len(self.nodes) <= 5000:
            raise ValueError("A page needs from 1 to 5000 expanded nodes")
        names = Counter(s.id for s in self.nodes + self.edges)
        groups = {n.group for n in self.nodes if n.group}
        if max(names.values()) > 1 or groups.intersection(names):
            duplicates = {k for k, v in names.items() if v > 1} | groups.intersection(names)
            raise ValueError(f"Repeated object ID on {self.id}: {sorted(duplicates)[:10]}")
        nodes = endpoints(self)
        wires = {edge.id: edge for edge in self.edges}
        for edge in self.edges:
            for other in edge.gap_at:
                if other not in wires or edge.id in wires[other].gap_at:
                    raise ValueError(
                        "A crossing must have one continuous connector and one interrupted connector"
                    )
                if {edge.source, edge.target} & {wires[other].source, wires[other].target}:
                    raise ValueError("Use a junction for connected branches")
            if edge.source not in nodes or edge.target not in nodes or edge.source == edge.target:
                raise ValueError(f"Invalid endpoint on {self.id}/{edge.id}")
            for key, at in ((edge.source, edge.start_at), (edge.target, edge.end_at)):
                if at is not None and key not in groups and not nodes[key].image_insets:
                    raise ValueError(f"Fractional ports require a native group: {key}")
            if edge.under and (edge.under not in nodes or nodes[edge.under].group):
                raise ValueError("Layer target must be a top-level node or group")
            for key in [edge.source, edge.target]:
                if (
                    nodes[key].kind in ("bar", "path", "triangle")
                    or nodes[key].group
                    or nodes[key].rotation
                ):
                    raise ValueError(f"Bind {edge.id} to an ungrouped shape instead of {key}")
        return self


class Scene(Spec):
    """Logical drawing coordinates. PPTX always fits this canvas on a fixed 16:9 slide."""

    mode: Literal["fast", "standard", "precision"] = "standard"
    repair_rounds: int = Field(0, ge=0, le=5)
    intent: Literal["create", "recreate"] = "create"
    width: Length = Field(
        960, description="Logical drawing width, independent of the 960 pt PPTX slide width."
    )
    height: Length = Field(
        540, description="Logical drawing height, independent of the 540 pt PPTX slide height."
    )
    background: Color = "#FFFFFF"
    pages: list[Page] = Field(min_length=1, max_length=100)
    baseline: dict[Id, Design] | None = Field(None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def valid(self):
        if len({p.id for p in self.pages}) != len(self.pages):
            raise ValueError("Duplicate page IDs")
        if self.baseline:
            missing = self.baseline.keys() - {p.id for p in self.pages}
            if missing:
                raise ValueError(f"Missing reviewed pages: {sorted(missing)}")
        for page in self.pages:
            if self.baseline and page.id in self.baseline:
                if page.review is None:
                    raise ValueError(f"Restore original review on {page.id}")
                page.review.check_against(self.baseline[page.id], page.id)
            if self.intent == "recreate" and not (page.review and page.review.reference):
                raise ValueError(f"Recreation requires page.review.reference on {page.id}")
            if page.review:
                boxes = [r.bounds for r in page.review.regions] + list(page.review.bounds.values())
                for x, y, w, h in boxes:
                    if min(x, y) < 0 or x + w > self.width + 0.001 or y + h > self.height + 0.001:
                        raise ValueError(f"Review bounds outside canvas on {page.id}")
            for e in page.edges:
                guides = [e.via] if e.via else (e.waypoints or [])
                if any(not (0 <= x <= self.width and 0 <= y <= self.height) for x, y in guides):
                    raise ValueError(f"Outside canvas: {page.id}/{e.id}")
            for n in page.nodes:
                # Correct rounding spill only. Never shrink or clip source shapes.
                for axis, extent, limit in (("x", n.w, self.width), ("y", n.h, self.height)):
                    value = getattr(n, axis)
                    if extent <= limit and -0.5 <= value <= limit - extent + 0.5:
                        setattr(n, axis, min(max(value, 0), limit - extent))
                if (
                    n.x < 0
                    or n.y < 0
                    or n.x + n.w > self.width + 0.001
                    or n.y + n.h > self.height + 0.001
                ):
                    raise ValueError(f"Outside canvas: {page.id}/{n.id}")
                if n.kind == "image" and n.w * n.h >= 0.85 * self.width * self.height:
                    raise ValueError("Full-page raster overlays are not allowed")
        return self


class Edit(Spec):
    page: str = Field(min_length=1)
    id: str = Field(min_length=1)
    text: str | None = None
    fill: Color | None = None
    color: Color | None = None

    x: float | None = Field(None, ge=0)
    y: float | None = Field(None, ge=0)

    @model_validator(mode="after")
    def check(self):
        if all(v is None for v in (self.text, self.fill, self.color, self.x, self.y)):
            raise ValueError("Specify text, fill, color or position")
        return self


# Site numbering for rectangular DrawingML shapes.
SITES = {"top": (0.5, 0), "left": (0, 0.5), "bottom": (0.5, 1), "right": (1, 0.5)}


def site_ratio(side, at=None):
    """Distance along a side, measured from the left or top of the frame."""
    x, y = SITES[side]
    if at is None:
        return x, y
    return (at, y) if x == 0.5 else (x, at)


def ports(a, b, edge):
    dx = b.x + b.w / 2 - a.x - a.w / 2
    dy = b.y + b.h / 2 - a.y - a.h / 2
    if abs(dx) >= abs(dy):
        u, v = ("right", "left") if dx >= 0 else ("left", "right")
    else:
        u, v = ("bottom", "top") if dy >= 0 else ("top", "bottom")
    return edge.start or u, edge.end or v


def flow(labels: list[str], vertical: bool = False) -> Scene:
    """Lay out a short path. Longer or branched diagrams use an explicit scene."""
    if not 1 <= len(labels) <= 7 or not all(s.strip() for s in labels):
        raise ValueError("Use one to seven nonempty steps, or supply a scene")
    count = len(labels)
    nodes = []
    edges = []
    for i, text in enumerate(labels):
        span = (480 if vertical else 896) / count
        w, h = (530, span * 0.69) if vertical else (span * 0.8, 100)
        x, y = (215, 30 + span * (i + 0.155)) if vertical else (32 + span * (i + 0.1), 220)
        nodes.append(
            Node(
                id=f"step{i + 1}",
                x=x,
                y=y,
                w=w,
                h=h,
                text=text,
                fill="#E2F5EF",
                stroke="#118573",
                size=min(20, h * 0.38, w * 0.85 / max(len(text), 1)),
                bold=True,
            )
        )
        if i:
            edges.append(Edge(id=f"edge{i}", source=f"step{i}", target=f"step{i + 1}"))
    return Scene(pages=[Page(id="flow", nodes=nodes, edges=edges)])
