"""Regression coverage for the four-stage authoring workflow."""

import asyncio
import json
import sys

import pytest
from PIL import Image, ImageDraw

from figferry import cli, comparison, core, pipeline, preview, review
from figferry.lease import Control
from figferry.model import Design, Node, Scene, flow
from figferry.office import client
from figferry.server import build


def draft():
    scene = flow(["A", "B", "C"])
    page = scene.pages[0]
    page.review = Design(
        regions=[
            {"id": "left", "bounds": [0, 0, 340, 540]},
            {"id": "right", "bounds": [340, 0, 620, 540]},
        ],
        texts={"step1": "A", "step2": "B", "step3": "C"},
        arrows={"edge1": ["step1", "step2"], "edge2": ["step2", "step3"]},
        bounds={"step1": [page.nodes[0].x, page.nodes[0].y, page.nodes[0].w, page.nodes[0].h]},
    )
    return scene


def codes(report):
    return {i["code"] for p in report["pages"] for i in p["findings"]}


def paired(tmp_path, monkeypatch):
    image = Image.new("RGB", (960, 540), "white")
    ImageDraw.Draw(image).rectangle((50, 50, 200, 125), fill="#16583E")
    image.save(tmp_path / "source.png")
    scene = draft()
    scene.pages[0].review.reference = "source.png"
    calls = []

    def render(path, out, page):
        calls.append(core.digest(path))
        image.save(out)
        return {"renderer": "fixture"}

    monkeypatch.setattr(preview, "preview", render)
    monkeypatch.setattr(cli, "preview", render)
    return scene, calls


@pytest.mark.parametrize("fmt", ["pptx", "drawio", "wps"])
def test_bad_semantics_override_perfect_pixels(tmp_path, monkeypatch, fmt):
    s, calls = paired(tmp_path, monkeypatch)
    page = s.pages[0]
    page.nodes[0].text = "B"
    page.edges[1].reverse = True
    bad = pipeline.check(s, tmp_path, fmt)
    assert bad["status"] == "blocked"
    assert codes(bad) == {"wrong_text", "wrong_direction"}
    assert bad["pages"][0]["whole"] is None
    assert all(
        not r["passed"] and r["scores"]["reference"] == 1 for r in bad["pages"][0]["regions"]
    )
    r = core.create(s, tmp_path / "single" / "checked", fmt, tmp_path)["outputs"][0]
    assert len(calls) == 3 and calls[-2] != calls[-1] and calls[-1] == r["sha256"]
    assert r["review"]["pages"][0]["whole"]["passed"]
    assert r["review"]["status"] == "reference_checked"
    assert len(list((tmp_path / "single").iterdir())) == 1
    saved = {i["id"]: i for i in core.inspect(r["path"])["pages"][0]["items"]}
    assert saved["step1"]["text"] == "A" and saved["edge2"]["direction"] == "forward"
    assert page.nodes[0].text == "B" and page.edges[1].reverse


def test_reference_and_geometry_thresholds(tmp_path, monkeypatch):
    scene, _ = paired(tmp_path, monkeypatch)
    page = scene.pages[0]
    page.nodes[0].x += 25
    assert "bounds_mismatch" in codes(pipeline.check(scene, tmp_path))
    assert pipeline.check(scene, tmp_path, repair=True)["passed"]
    page.nodes[0].x -= 25
    monkeypatch.setattr(comparison, "similarity", lambda *a: 0.90)
    assert pipeline.check(scene, tmp_path)["passed"]
    monkeypatch.setattr(comparison, "similarity", lambda a, b, box, c: 0.89 if box[2] == 960 else 1)
    output = core.create(scene, tmp_path / "fail", folder=tmp_path)["outputs"][0]
    assert output["review"]["pages"][0]["whole"]["failed_thresholds"] == ["reference"]
    assert output["review"]["status"] == "needs_review"
    assert (tmp_path / "fail.pptx").exists()
    assert review.LIMITS == {"geometry": 0.95, "connectors": 0.95, "reference": 0.90}


def test_region_independence_and_uncovered(tmp_path):
    s = draft()
    s.pages[0].nodes[2].text = "X"
    left = pipeline.check(s, tmp_path, region="left")
    assert left["passed"] and left["scope"] == "region" and left["pages"][0]["whole"] is None
    assert not pipeline.check(s, tmp_path, region="right")["passed"]
    s.pages[0].review.regions.pop()
    report = pipeline.check(s, tmp_path, repair=True)
    assert not report["passed"] and "outside_regions" in codes(report)
    with pytest.raises(ValueError, match="existing review region"):
        pipeline.check(s, tmp_path, region="missing")


def test_missing_or_untrusted_sources(tmp_path, monkeypatch):
    scene, _ = paired(tmp_path, monkeypatch)
    plan = scene.pages[0].review
    del plan.texts["step1"]
    del plan.arrows["edge2"]
    plan.texts["gone"] = "missing"
    assert codes(pipeline.check(scene, tmp_path)) == {
        "unchecked_text",
        "unchecked_arrow",
        "missing_node",
    }
    for name in ("../source.png", "not-found.png"):
        plan.reference = name
        with pytest.raises(ValueError, match="local reference"):
            core.create(scene, tmp_path / "bad", folder=tmp_path)
    assert not (tmp_path / "bad.pptx").exists()


def test_blank_page_and_regional_similarity(tmp_path):
    blank = Image.new("RGB", (800, 400), "white")
    real = blank.copy()
    ImageDraw.Draw(real).line([(65, 120), (220, 150)], fill="red", width=5)
    area = (0, 0, *blank.size)
    assert comparison.similarity(real, real, area, blank.size) == 1
    assert comparison.similarity(real, blank, area, blank.size) < 0.90
    assert comparison.similarity(real, blank, (400, 0, 400, 400), blank.size) == 1
    real.save(tmp_path / "source.png")
    plan = comparison.design(tmp_path, "source.png", {"a": [20, 30, 100, 120]}, 400)
    assert plan["review"]["regions"] == [{"id": "a", "bounds": [10, 15, 50, 60]}]
    with pytest.raises(ValueError):
        comparison.design(tmp_path, "source.png", {"bad": [-3, 0, 400, 400]})


def test_no_preview_never_certifies_source(tmp_path, monkeypatch):
    scene, calls = paired(tmp_path, monkeypatch)

    def unavailable(*args):
        raise RuntimeError("Renderer unavailable")

    monkeypatch.setattr(preview, "preview", unavailable)
    result = core.create(scene, tmp_path / "bad", folder=tmp_path)["outputs"][0]["review"]
    assert not result["passed"] and result["stop_reason"] == "preview_unavailable"
    assert (tmp_path / "bad.pptx").exists()
    scene.pages[0].review.reference = None
    report = pipeline.check(scene, tmp_path)
    assert not calls and report["status"] == "structure_only"
    assert report["pages"][0]["whole"]["scores"]["reference"] is None


def test_deliver_with_findings_for_unresolved_draft(tmp_path):
    s = draft()
    s.pages[0].review.arrows["edge1"] = ("step3", "step2")
    result = core.create(s, tmp_path / "bad")["outputs"][0]["review"]
    assert "wrong_endpoints" in codes(result)
    proof = {}
    client.payload("insert", "selected", "rev", scene=s, folder=tmp_path, review_result=proof)
    assert proof["complete"] and proof["status"] == "needs_review" and not proof["retry"]
    assert list(tmp_path.iterdir()) == [tmp_path / "bad.pptx"]


def test_auto_detour_preserves_native_arrow(tmp_path):
    s = flow(["source", "target"])
    p = s.pages[0]
    p.nodes.append(Node(id="formula", x=435, y=235, w=90, h=60, text="a+b", kind="text"))
    initial = pipeline.check(s, tmp_path)
    assert not initial["passed"] and "connector_through_text" in codes(initial)
    result = pipeline.check(s, tmp_path, repair=True)
    assert result["passed"] and result["repairs"][0]["changes"][0]["operation"] == "reroute"
    clean = Scene.model_validate(result["scene"])
    assert clean.pages[0].nodes == p.nodes
    for fmt in ("pptx", "drawio"):
        path = core.create(s, tmp_path / "out", fmt)["outputs"][0]["path"]
        data = core.inspect(path)
        assert not data["issues"]
        edge = data["pages"][0]["items"][-1]
        assert (edge["source"], edge["target"], edge["direction"]) == ("step1", "step2", "forward")


def test_cli_and_mcp_cannot_skip_review(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path / "home"))
    s = draft()
    s.pages[0].edges[0].reverse = True
    path = tmp_path / "input.json"
    path.write_text(s.model_dump_json(), encoding="utf-8")
    for cmd, code in (("audit", 2), ("correct", 0)):
        monkeypatch.setattr(sys, "argv", ["figferry", cmd, str(path)])
        assert cli.main() == code
        assert json.loads(capsys.readouterr().out)["passed"] == (code == 0)
    assert not list(tmp_path.glob("*.pptx"))
    ctrl = Control("test")
    try:
        server = build(tmp_path, ctrl)
        for tool, ok in (("audit_figure", False), ("correct_figure", True)):
            result = asyncio.run(server.call_tool(tool, {"scene": s.model_dump(mode="json")}))[1]
            assert result["passed"] == ok
            if ok:
                assert not Scene.model_validate(result["scene"]).pages[0].edges[0].reverse
    finally:
        ctrl.close()


def test_strict_intent_requires_independent_plan():
    from pydantic import ValidationError

    raw = draft().model_dump()
    with pytest.raises(ValidationError, match="review.reference"):
        Scene.model_validate({**raw, "intent": "recreate"})


def test_existing_draft_is_reviewable_even_on_failure(tmp_path, monkeypatch, capsys):
    scene, calls = paired(tmp_path, monkeypatch)
    scene.pages[0].nodes[0].text = "wrong"
    file = tmp_path / "draft.json"
    file.write_text(scene.model_dump_json(), encoding="utf-8")
    out = tmp_path / "audit.png"
    monkeypatch.setattr(sys, "argv", ["figferry", "audit", str(file), "--preview", str(out)])
    assert cli.main() == 2
    result = json.loads(capsys.readouterr().out)
    assert core.digest(out) == result["pages"][0]["preview_sha256"]
    assert len(calls) == 1 and not list(tmp_path.glob("*.pptx"))


@pytest.mark.parametrize("good", [True, False])
def test_live_verifies_new_slide_and_never_reinserts(tmp_path, monkeypatch, good):
    import base64
    from types import SimpleNamespace

    scene, _ = paired(tmp_path, monkeypatch)
    requests = []

    def office(body):
        requests.append(body["action"])
        if body["action"] == "insert":
            return {"objects": [{}] * body["count"], "inserted": "new", "revision": "after"}
        assert body["action"] == "preview" and body["revision"] == "after"
        return {
            "page": "new" if good else "different",
            "revision": "after",
            "data": base64.b64encode((tmp_path / "source.png").read_bytes()).decode(),
        }

    monkeypatch.setattr(client, "send", office)
    r = client.execute(
        "insert",
        SimpleNamespace(label="trial"),
        session="test",
        revision="before",
        scene=scene,
        folder=tmp_path,
    )
    assert r["draft_review"]["passed"]
    assert requests == ["insert", "preview"]
    assert r["live_review"]["passed"] == good
    assert not list(tmp_path.glob("*.pptx"))


def test_failed_correction_rolls_back_previously_accepted_region(tmp_path, monkeypatch):
    scene, _ = paired(tmp_path, monkeypatch)
    scene.pages[0].nodes[2].text = "wrong"

    def damaging_fix(page, *args):
        page.nodes[0].text = "damaged"
        page.nodes[2].text = "C"
        return [{"operation": "bad_edit"}]

    monkeypatch.setattr(pipeline, "_fix_page", damaging_fix)
    r = pipeline.check(scene, tmp_path, repair=True)
    assert r["repairs"][-1]["rolled_back"] and not r["passed"]
    assert Scene.model_validate(r["scene"]) == scene.model_copy(update={"repair_rounds": 1})


def test_recreation_keeps_independent_inventory_between_turns(tmp_path, monkeypatch):
    scene, _ = paired(tmp_path, monkeypatch)
    scene.intent = "recreate"
    result = pipeline.check(scene, tmp_path, repair=True)
    assert scene.baseline is None
    corrected = Scene.model_validate(result["scene"])
    page = corrected.pages[0]
    assert corrected.baseline[page.id] == scene.pages[0].review
    page.review.bounds["step2"] = (360, 200, 160, 100)
    Scene.model_validate(corrected.model_dump())
    # A revision can lose both an edge and the corresponding expected arrow.
    page.edges.pop()
    del page.review.arrows["edge2"]
    page.review.texts["step1"] = "changed"
    with pytest.raises(ValueError, match=r"original review.*texts.*step1.*arrows.*edge2"):
        Scene.model_validate_json(corrected.model_dump_json())
    with pytest.raises(ValueError, match="edge2"):
        pipeline.check(corrected, tmp_path, repair=True)
    assert not list(tmp_path.glob("*.pptx"))
    assert "edge2" in scene.pages[0].review.arrows


def test_distorted_render_or_unlocated_semantics_never_pass(tmp_path, monkeypatch):
    scene, _ = paired(tmp_path, monkeypatch)
    plan = scene.pages[0].review
    plan.texts["gone"] = "missing"
    plan.arrows["lost"] = ("unknown", "alsoUnknown")
    r = pipeline.check(scene, tmp_path, region="left")
    assert not r["passed"] and {"missing_node", "missing_arrow"} <= codes(r)
    assert (
        comparison.similarity(
            Image.new("RGB", (400, 200)), Image.new("RGB", (200, 400)), (0, 0, 400, 200), (400, 200)
        )
        == 0
    )


def test_tiled_source_blocked_even_with_exact_pixels(tmp_path, monkeypatch):
    scene, _ = paired(tmp_path, monkeypatch)
    page = scene.pages[0]
    page.review.texts = {}
    page.review.arrows = {}
    page.review.bounds = {}
    page.nodes = []
    page.edges = []
    for j in range(2):
        key = f"crop{j}"
        page.nodes.append(
            Node(
                id=key,
                kind="image",
                x=j * 480,
                y=0,
                w=480,
                h=540,
                image="source.png",
                reason="Individual sample",
            )
        )
        page.review.rasters[key] = "Claimed individual sample"
    assert "raster_page" in codes(pipeline.check(scene, tmp_path))
    with pytest.raises(pipeline.ReviewBlocked):
        core.create(scene, tmp_path / "forbidden", folder=tmp_path)
    assert not (tmp_path / "forbidden.pptx").exists()
    assert review.tiled(page.nodes, (960, 540))
    page.nodes[0].x = 480
    assert not review.tiled(page.nodes, (960, 540))


def test_existing_pptx_preflight(tmp_path):
    from figferry import slides

    s = flow(["source", "target"])
    s.pages[0].nodes.append(Node(id="formula", x=435, y=235, w=90, h=60, text="a+b", kind="text"))
    slides.render(s, tmp_path / "bad.pptx", tmp_path)
    with pytest.raises(ValueError, match="connector_through_text"):
        client.payload("insert", "selected", "revision", source=tmp_path / "bad.pptx")


def test_explicit_waypoints_missing_from_preview():
    page = draft().pages[0]
    edge = page.edges[0]
    edge.via = (170.0, 160.0)
    points = [(20, 40), (170, 40), (170, 160), (200, 160)]
    image = Image.new("RGB", (210, 200), "white")
    assert comparison.missing_leg(image, points, edge, image.size)
    ImageDraw.Draw(image).line(points, fill=edge.color, width=2)
    assert not comparison.missing_leg(image, points, edge, image.size)


def test_background_defaults_and_disguised_reference(tmp_path):
    from figferry import DRAWING_DEFAULTS

    ctrl = Control("test")
    try:
        server = build(tmp_path, ctrl)
        assert DRAWING_DEFAULTS in server.instructions
        assert (
            asyncio.run(server.call_tool("status", {}))[1]["drawing_defaults"] == DRAWING_DEFAULTS
        )
    finally:
        ctrl.close()
    source = Image.new("RGB", (960, 540), "white")
    ImageDraw.Draw(source).rectangle((0, 0, 50, 50), fill="blue")
    source.save(tmp_path / "ref.png")
    source.save(tmp_path / "copy.png")
    assert comparison.design(tmp_path, "ref.png")["drawing_defaults"] == DRAWING_DEFAULTS
    page = draft().pages[0]
    page.review.reference = "ref.png"
    page.review.rasters["photo"] = "Microscopy texture"
    page.nodes.append(
        Node(
            id="photo",
            kind="image",
            image="copy.png",
            x=10,
            y=10,
            w=60,
            h=60,
            reason="Microscopy texture",
        )
    )

    def blocked():
        result = review.review_page(
            page, source.size, original=source, rendered=source, folder=tmp_path
        )
        return any(i["code"] == "whole_reference" for i in result["findings"])

    assert blocked()
    source.crop((0, 0, 60, 60)).save(tmp_path / "copy.png")
    assert not blocked()


@pytest.mark.parametrize("mode, rounds", [("fast", 1), ("standard", 2), ("precision", 5)])
def test_budget_shared_by_correction_and_delivery(tmp_path, monkeypatch, mode, rounds):
    scene = flow(list("ABCDEF"))
    if mode != "standard":
        scene.mode = mode
    page = scene.pages[0]
    page.review = Design(
        regions=[{"id": "all", "bounds": [0, 0, 960, 540]}], texts={n.id: "x" for n in page.nodes}
    )

    def fix(page, *args):
        node = next(n for n in page.nodes if n.text != "x")
        node.text = "x"
        return [{"operation": "wrong_text", "object": node.id}]

    monkeypatch.setattr(pipeline, "_fix_page", fix)
    result = pipeline.check(scene, tmp_path, repair=True)
    assert result["rounds_used"] == rounds and result["stop_reason"] == "budget_exhausted"
    output = core.create(Scene.model_validate(result["scene"]), tmp_path / "result")["outputs"][0]
    assert not output["review"]["repairs"]
    assert output["review"]["rounds_used"] == rounds
    assert core.digest(output["path"]) == output["sha256"]


@pytest.mark.parametrize("broken", [False, True])
def test_keep_initial_file_on_stall_or_error(tmp_path, monkeypatch, broken):
    scene = draft()
    scene.pages[0].nodes[0].text = "X"

    def fix(page, *args):
        if broken:
            page.nodes[0].x = -100
        return [{"operation": "noop"}]

    monkeypatch.setattr(pipeline, "_fix_page", fix)
    output = core.create(scene, tmp_path / "kept")["outputs"][0]
    r = output["review"]
    assert r["stop_reason"] == ("invalid_candidate" if broken else "no_improvement")
    assert r["rounds_used"] == 1 and not r["retry"]
    assert core.inspect(output["path"])["pages"][0]["items"][0]["text"] == "X"


def test_normalize_only_unambiguous_geometry():
    data = flow(["A"]).model_dump()
    n = data["pages"][0]["nodes"][0]
    n.update(rotation=450, x=-0.2)
    node = Scene.model_validate(data).pages[0].nodes[0]
    assert node.rotation == 90 and node.x == 0
    n["x"] = -12
    with pytest.raises(ValueError, match="Outside canvas"):
        Scene.model_validate(data)


def test_cli_and_mcp_delivery_modes(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path / "state"))
    scene = draft()
    scene.pages[0].review.arrows["edge1"] = ("step3", "step2")
    path = tmp_path / "draft.json"
    path.write_text(scene.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        ["figferry", "create", str(path), "--mode", "fast", "-o", str(tmp_path / "cli")],
    )
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["outputs"][0]["review"]["max_repairs"] == 1
    ctrl = Control("test")
    try:
        server = build(tmp_path, ctrl)
        scene.mode = "precision"
        response = asyncio.run(
            server.call_tool(
                "create_figure", {"scene": scene.model_dump(mode="json"), "output_stem": "mcp"}
            )
        )[1]
        result = response["outputs"][0]["review"]
        assert result["max_repairs"] == 5
        assert result["status"] == "needs_review" and result["complete"] and not result["retry"]
    finally:
        ctrl.close()
