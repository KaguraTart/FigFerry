"""Verify independent inventories for projected groups and their editable parts."""

from figferry import pipeline, review
from figferry.model import Page


def specimen():
    return Page(
        id="shape",
        solids=[{"id": "sample", "front": [90, 60, 80, 60], "offset": [-12, 9], "text": "A"}],
        review={
            "regions": [{"id": "diagram", "bounds": [0, 0, 300, 200]}],
            "texts": {"sample": "A"},
            "bounds": {"sample": [78, 60, 92, 69], "sample.front": [90, 60, 80, 60]},
        },
    )


def test_measured_group_is_not_an_extra_shape():
    result = review.review_page(specimen(), (300, 200))
    assert result["passed"]
    for row in [*result["regions"], result["whole"]]:
        assert row["measured"] == {"nodes": 3, "bounds": 2, "connectors": 0}
        assert row["scores"]["geometry"] == 1


def test_wrong_group_frame_and_label_do_not_rewrite_members():
    p = specimen()
    p.review.bounds["sample"] = (35, 35, 40, 30)
    p.review.texts["sample"] = "B"
    before = p.model_dump()
    result = review.review_page(p, (300, 200))
    assert not result["passed"]
    assert result["whole"] is None
    assert {f["code"] for f in result["findings"]} == {"wrong_text", "bounds_mismatch"}
    assert result["regions"][0]["scores"]["geometry"] == 0.5
    assert not pipeline._fix_page(p, result["findings"], (300, 200), {})
    assert p.model_dump() == before


def test_repeated_front_box_explains_the_depth_error_without_approving_it():
    p = specimen()
    p.review.bounds["sample"] = p.review.bounds["sample.front"]
    before = p.model_dump()
    report = review.review_page(p, (300, 200))
    (problem,) = report["findings"]
    assert not report["passed"]
    assert problem["code"] == "bounds_mismatch"
    assert "sample.front" in problem["evidence"]
    assert "including depth" in problem["correction"]
    assert not pipeline._fix_page(p, report["findings"], (300, 200), {})
    assert p.model_dump() == before
    p.review.bounds["sample"] = (1, 1, 20, 40)
    other = review.review_page(p, (300, 200))["findings"][0]
    assert "sample.front" not in other["evidence"]


def test_group_transcription_checks_every_nonempty_label_in_order():
    p = Page(
        id="row",
        nodes=[
            {
                "id": "part" + str(i),
                "group": "assembly",
                "kind": "rect",
                "x": i * 50 + 5,
                "y": 10,
                "w": 40,
                "h": 50,
                "text": s,
            }
            for i, s in enumerate(("B", "", "A"))
        ],
        review={
            "reference": "diagram.png",
            "regions": [{"id": "all", "bounds": [0, 0, 200, 100]}],
            "texts": {"assembly": "B\nA"},
        },
    )
    assert not list(review.semantics(p))
    p.review.texts["part2"] = "C"
    assert [f["objects"] for f in review.semantics(p)] == [["part2"]]
    del p.review.texts["part2"]
    for typo in ("A\nB", "B", "B\nA\nC"):
        p.review.texts["assembly"] = typo
        (finding,) = review.semantics(p)
        assert finding["code"] == "wrong_text" and finding["objects"][0] == "assembly"
    p.review.texts.clear()
    assert [f["code"] for f in review.semantics(p)] == ["unchecked_text"] * 2


def test_group_cannot_fulfil_a_required_raster():
    p = specimen()
    p.review.rasters = {"sample": "Photomicrograph"}
    (issue,) = review.semantics(p)
    assert issue["code"] == "missing_node" and issue["objects"] == ["sample"]


def test_missing_group_does_not_disappear_from_regional_review():
    p = specimen()
    p.review.texts["absent"] = "D"
    result = review.review_page(p, (300, 200), region="diagram")
    assert not result["passed"]
    assert result["findings"][0]["code"] == "missing_node"
