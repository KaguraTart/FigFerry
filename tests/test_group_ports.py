"""Independent side attachments on editable groups."""

import pytest
from pydantic import ValidationError

from figferry import core, routing, topology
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
def test_native_group_side_ports_survive_move(tmp_path, fmt):
    scene = chart()
    p = scene.pages[0]
    original = tmp_path / ("original." + fmt)
    core.create(scene, original)
    raw = core.inspect(original)
    core.verify(scene, raw)
    items = {i["id"]: i for i in raw["pages"][0]["items"]}
    for edge in p.edges:
        for point, expected in zip(items[edge.id]["route"], routing.route(p, edge), strict=True):
            assert point == pytest.approx(expected, abs=0.002)
    items["upper"]["route"][0][1] += 1
    with pytest.raises(ValueError, match="port"):
        core.verify(scene, raw)

    moved = tmp_path / ("moved." + fmt)
    core.modify(
        original, moved, [Edit(page="chart", id="right", x=320, y=90)], core.digest(original)
    )
    items = {i["id"]: i for i in core.inspect(moved)["pages"][0]["items"]}
    assert items["upper"]["route"] == [[130, 98], [320, 118]]
    assert items["lower"]["route"] == [[130, 182], [320, 202]]
    assert items["top"]["route"] == [[332, 90], [302, 25], [110, 25], [110, 70]]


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
