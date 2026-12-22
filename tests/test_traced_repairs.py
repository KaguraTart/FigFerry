"""Reference-aware repairs keep measured sections when bypassing a label."""

import pytest

from figferry import pipeline, projection, review, routing
from figferry.model import Page


@pytest.mark.parametrize("vertical", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
def test_interrupted_bus_retains_its_other_legs(vertical, reverse):
    def box(k, x, y, w, h, **extras):
        if vertical:
            x, y, w, h = y, x, h, w
        return {"id": k, "x": x, "y": y, "w": w, "h": h, **extras}

    page = Page(
        id="flow",
        nodes=[
            box("source", 10, 10, 40, 40),
            box("label", 110, 110, 60, 40, text="k"),
            box("target", 250, 110, 40, 40),
        ],
        edges=[
            {
                "id": "link",
                "source": "source",
                "target": "target",
                "reverse": reverse,
                "start": "bottom" if vertical else "right",
                "end": "top" if vertical else "left",
                "waypoints": [[30, 80], [130, 80]] if vertical else [[80, 30], [80, 130]],
            }
        ],
        review={
            "reference": "image.png",
            "texts": {"label": "k"},
            "arrows": {"link": ("target", "source") if reverse else ("source", "target")},
            "regions": [{"id": "all", "bounds": [0, 0, 300, 300]}],
        },
    )
    before = routing.route(page, page.edges[0])
    issues = [{"code": "connector_through_text", "objects": ["link", "label"]}]
    assert pipeline._fix_page(page, issues, (300, 300), {})
    edge = page.edges[0]
    points = routing.route(page, edge)
    assert points[:3] == before[:3] and points[-1] == before[-1]
    assert edge.reverse == reverse
    assert not routing.hits(points, page.nodes[1])
    assert not list(review.semantics(page))


def test_reject_large_visual_drop_when_rerouting_a_failed_draft():
    initial = {"page": "a", "passed": False, "diagnostic_reference": 0.92, "regions": []}
    after = {**initial, "diagnostic_reference": 0.84}
    reroute = [{"page": "a", "operation": "reroute"}]
    assert pipeline._regression([initial], [after], reroute)
    assert not pipeline._regression([initial], [{**after, "passed": True}], reroute)
    assert not pipeline._regression([initial], [{**after, "diagnostic_reference": 0.93}], reroute)
    assert not pipeline._regression([initial], [after], [{"page": "b", "operation": "reroute"}])


def test_recropped_image_is_not_stretched_across_its_guide():
    page = Page(
        id="one",
        nodes=[
            {"id": "a", "x": 10, "y": 60, "w": 40, "h": 50},
            {
                "id": "b",
                "x": 200,
                "y": 50,
                "w": 90,
                "h": 70,
                "kind": "image",
                "image": "crop.png",
                "reason": "Irreducible texture",
            },
        ],
        edges=[
            {
                "id": "wire",
                "source": "a",
                "start": "right",
                "target": "b",
                "end": "left",
                "waypoints": [[194, 85]],
            }
        ],
    )
    box = page.nodes[1]
    assert not projection.restore_bounds(page, box, (180, 50, 110, 70), (300, 200))
    assert box.x == 200
    assert review.review_page(page, (300, 200))["passed"]
    box.x = 180
    result = review.review_page(page, (300, 200))
    assert not result["passed"]
    assert "connector_inside_terminal" in {item["code"] for item in result["findings"]}
