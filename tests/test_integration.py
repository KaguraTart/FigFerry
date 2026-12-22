import asyncio
import json
from types import SimpleNamespace

import pytest

from figferry import core, impress, render_fonts
from figferry.lease import Control
from figferry.model import flow
from figferry.server import build


def test_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path / "state"))
    ctrl = Control("test")
    try:
        basic = build(tmp_path, ctrl)
        live = build(tmp_path, ctrl, "example", "demo.pptx")
        assert {t.name for t in asyncio.run(basic.list_tools())} == {
            "status",
            "control",
            "diagram_schema",
            "measure_figure",
            "trace_figure",
            "design_figure",
            "audit_figure",
            "correct_figure",
            "create_figure",
            "create_flow",
            "inspect_figure",
            "edit_figure",
            "render_preview",
        }
        assert {t.name for t in asyncio.run(live.list_tools())} - {
            t.name for t in asyncio.run(basic.list_tools())
        } == {"inspect_impress", "edit_impress"}
        with pytest.raises(ValueError, match="Outside"):
            build(tmp_path, ctrl, "example", "../another.pptx")
        with pytest.raises(ValueError, match="Supply both"):
            build(tmp_path, ctrl, "example")
    finally:
        ctrl.close()


def test_pipe_validation(tmp_path):
    with pytest.raises(ValueError, match="pipe"):
        impress.request("strange;name", tmp_path / "test.pptx")
    source = tmp_path / "test.pptx"
    source.touch()
    with pytest.raises(ValueError, match="revision"):
        impress.request("local", source, {"id": "a", "text": "new"})


def test_font_evidence(monkeypatch):
    monkeypatch.setattr(render_fonts.shutil, "which", lambda k: "pdffonts")

    def report(*args, **kwargs):
        return SimpleNamespace(
            returncode=0, stdout="name\n----\nABCD+MicrosoftYaHei\nXYZA+PingFangSC\n"
        )

    monkeypatch.setattr(render_fonts.subprocess, "run", report)
    assert render_fonts.pdf_fonts("example.pdf") == {
        "pdf_fonts": ["MicrosoftYaHei", "PingFangSC"],
        "only_yahei": False,
    }


def test_documented_sample(tmp_path):
    import re
    from pathlib import Path

    from figferry.model import Scene

    ref = Path("figferry/skills/figferry/references/scene.md").read_text(encoding="utf-8")
    scene = Scene.model_validate(json.loads(re.findall(r"```json\s+(.*?)```", ref, re.S)[0]))
    result = core.create(scene, tmp_path / "scene")
    assert len(result["outputs"]) == 1
    assert [x.name for x in tmp_path.iterdir()] == ["scene.pptx"]
    for item in result["outputs"]:
        assert item["items"] == 3 and not item["issues"]


def test_overwriting_existing_file(tmp_path):
    core.create(flow(["a", "b"]), tmp_path / "a")
    core.create(flow(["a", "b"]), tmp_path / "a.drawio")
    src = tmp_path / "a.pptx"
    digest = core.digest(src)
    with pytest.raises(FileExistsError):
        core.publish(tmp_path / "a.drawio", src)
    assert core.digest(src) == digest
