"""Independent side attachments on editable groups."""

import pytest
from PIL import Image, ImageDraw
from pydantic import ValidationError

from figferry import core, measure, routing, topology
from figferry.model import Edit, Scene


def chart():
    return Scene.model_validate(
        {
            "width": 500,
            "height": 350,
            "pages": [
                {
                    "id": "chart",
                    "nodes": [
                        {
                            "id": key + "Part",
                            "group": key,
                            "kind": "rect",
                            "x": x,
                            "y": 70,
                            "w": 80,
                            "h": 140,
                            "fill": "#A9B8CA",
                        }
                        for key, x in (("left", 50), ("right", 290))
                    ],
                    "edges": [
                        {
                            "id": key,
                            "source": "left",
                            "target": "right",
                            "start": "right",
                            "end": "left",
                            "start_at": pos,
                            "end_at": pos,
                        }
                        for key, pos in (("upper", 0.2), ("lower", 0.8))
                    ]
                    + [
                        {
                            "id": "top",
                            "source": "right",
                            "start": "top",
                            "start_at": 0.15,
                            "target": "left",
                            "end": "top",
                            "end_at": 0.75,
                            "waypoints": [[302, 25], [110, 25]],
                            "reverse": True,
                        }
                    ],
                }
            ],
        }
    )


@pytest.mark.parametrize("fmt", ["pptx", "drawio"])
def test_native_group_side_ports_survive_move(tmp_path, fmt, native_coordinates):
    scene = chart()
    place = native_coordinates(scene, fmt)
    p = scene.pages[0]
    original = tmp_path / ("original." + fmt)
    core.create(scene, original)
    raw = core.inspect(original)
    core.verify(scene, raw)
    items = {i["id"]: i for i in raw["pages"][0]["items"]}
    for edge in p.edges:
        for point, expected in zip(items[edge.id]["route"], routing.route(p, edge), strict=True):
            assert point == pytest.approx(place(*expected), abs=0.002)
    items["upper"]["route"][0][1] += 1
    with pytest.raises(ValueError, match="port"):
        core.verify(scene, raw)

    moved = tmp_path / ("moved." + fmt)
    core.modify(
        original,
        moved,
        [Edit(page="chart", id="right", x=place(320, 90)[0], y=place(320, 90)[1])],
        core.digest(original),
    )
    items = {i["id"]: i for i in core.inspect(moved)["pages"][0]["items"]}
    for key, path in {
        "upper": [(130, 98), (320, 118)],
        "lower": [(130, 182), (320, 202)],
        "top": [(332, 90), (302, 25), (110, 25), (110, 70)],
    }.items():
        for actual, xy in zip(items[key]["route"], path, strict=True):
            assert actual == pytest.approx(place(*xy), abs=0.002)


def test_site_constraints():
    for field, bad in (("start_at", 0), ("end_at", 1.3), ("end", None)):
        data = chart().model_dump()
        data["pages"][0]["edges"][0][field] = bad
        with pytest.raises(ValidationError):
            Scene.model_validate(data)
    data = chart().model_dump()
    n = data["pages"][0]["nodes"][0]
    n.update(id=n["group"], group=None)
    with pytest.raises(ValidationError, match="native group"):
        Scene.model_validate(data)


def test_bind_off_centre_arrows_to_distinct_sites():
    solids = [
        {"solid": {"id": k, "front": [x, 40, 60, 90], "offset": [10, -10]}}
        for k, x in (("inlet", 30), ("outlet", 240))
    ]
    graph = {
        "paths": [
            {
                "points": [(100, y), (240, y)],
                "tips": ["end"],
                "color": "#111111",
                "dashed": False,
                "width": 2,
            }
            for y in (50, 110)
        ]
    }
    topology._bindings(graph, [], solids, None, 1, 5, None)
    for path, at in zip(graph["paths"], (0.2, 0.8), strict=True):
        edge = path["edge"]
        assert (edge["source"], edge["target"]) == ("inlet", "outlet")
        assert edge["start_at"] == edge["end_at"] == at


@pytest.mark.parametrize("scale", [1, 2])
@pytest.mark.parametrize("vertical", [False, True])
def test_trace_parallel_arrows_between_solids(tmp_path, scale, vertical):
    im = Image.new("RGB", (600 * scale, 320 * scale), "white")
    draw = ImageDraw.Draw(im)

    def pts(*pairs):
        return [(x * scale, y * scale) for x, y in pairs]

    for x in (40, 410):
        draw.polygon(
            pts((x, 90), (x + 20, 70), (x + 120, 70), (x + 100, 90)),
            fill="#CDEADD",
            outline="black",
            width=scale,
        )
        draw.polygon(
            pts((x + 100, 90), (x + 120, 70), (x + 120, 230), (x + 100, 250)),
            fill="#81928D",
            outline="black",
            width=scale,
        )
        draw.rectangle(pts((x, 90), (x + 100, 250)), fill="#ACE0C9", outline="black", width=scale)
    for y in (115, 205):
        draw.line(pts((160, y), (410, y)), fill="#124583", width=2 * scale)
        draw.polygon(pts((410, y), (401, y + 5), (401, y - 5)), fill="#124583")
    if vertical:
        im = im.transpose(Image.Transpose.TRANSPOSE)
    im.save(tmp_path / "input.png")
    data = measure.measure(tmp_path, "input.png", width=im.width / scale, trace=True, ocr="none")
    solids = [s["solid"] for s in data["solids"]]
    edges = [p["edge"] for p in data["topology"]["paths"]]
    assert len(solids) == len(edges) == 2
    for edge, at in zip(sorted(edges, key=lambda e: e["start_at"]), (0.25, 0.75), strict=True):
        assert edge["arrow"] and not edge["reverse"]
        assert edge["start"] == ("bottom" if vertical else "right")
        assert edge["end"] == ("top" if vertical else "left")
        for field in ("start_at", "end_at"):
            assert edge[field] == pytest.approx(at, abs=0.01)
    scene = Scene.model_validate(
        {
            "width": im.width / scale,
            "height": im.height / scale,
            "pages": [{"id": "test", "solids": solids, "edges": edges}],
        }
    )
    path = tmp_path / "pair.pptx"
    core.create(scene, path)
    core.verify(scene, core.inspect(path))


def test_outer_contour_remains_a_frame():
    solids = [(5, 20, 60, 90), (100, 20, 60, 90)]
    for box in ((5, 20, 155, 90), (65, 20, 35, 90), (65, 40, 55, 30)):
        assert not topology._between_solids({"box": box}, solids, 2)
