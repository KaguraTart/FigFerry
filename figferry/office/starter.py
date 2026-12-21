"""Create an explicitly requested starter deck for a sideloaded FigFerry pane."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree as ET

from .. import core, slides
from ..model import flow
from ..typography import normalized
from .bridge import STATIC


def starter(output, source=None):
    out = Path(output)
    if out.suffix.lower() != ".pptx" or out.exists():
        raise ValueError("Choose an unused PPTX path")
    manifest = ET.parse(str(STATIC / "manifest.xml"))
    office = manifest.findtext("{*}Id")
    version = manifest.findtext("{*}Version")
    office_rel = "http://schemas.microsoft.com/office/2011/relationships/webextension"
    part = "ppt/webextensions/"
    rel = "http://schemas.openxmlformats.org/package/2006/relationships"
    types = "http://schemas.openxmlformats.org/package/2006/content-types"
    extra = {
        part + "webextension1.xml": f"""
<we:webextension xmlns:we="http://schemas.microsoft.com/office/webextensions/webextension/2010/11"
 id="{{{str(uuid4()).upper()}}}">
 <we:reference id="{office}" version="{version}" store="developer" storeType="Registry"/>
 <we:alternateReferences/>
 <we:properties><we:property name="Office.AutoShowTaskpaneWithDocument" value="true"/></we:properties>
 <we:bindings/><we:snapshot/>
</we:webextension>""",
        part + "taskpanes.xml": """
<wetp:taskpanes xmlns:wetp="http://schemas.microsoft.com/office/webextensions/taskpanes/2010/11">
 <wetp:taskpane dockstate="right" visibility="1" width="350" row="0">
  <wetp:webextensionref xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rId1"/>
 </wetp:taskpane>
</wetp:taskpanes>""",
        part + "_rels/taskpanes.xml.rels": f"""
<Relationships xmlns="{rel}">
 <Relationship Id="rId1" Type="{office_rel}" Target="webextension1.xml"/>
</Relationships>""",
    }
    out.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        deck = Path(tmp) / "base.pptx"
        if source is None:
            slides.render(flow(["任务输入", "任务分配", "航迹规划"]), deck, Path(tmp))
        else:
            src = Path(source)
            if src.suffix.lower() != ".pptx" or src.stat().st_size > 20_000_000:
                raise ValueError("Select a PPTX under 20 MB")
            deck.write_bytes(normalized(src.read_bytes()))
        result = Path(tmp) / "starter.pptx"
        with (
            ZipFile(BytesIO(deck.read_bytes())) as src,
            ZipFile(result, "w", compression=ZIP_DEFLATED) as dst,
        ):
            if any(
                name.lower().startswith("ppt/webextensions/")
                or name.lower().endswith("vbaproject.bin")
                for name in src.namelist()
            ):
                raise ValueError("Use a presentation without existing task panes or macros")
            for name in src.namelist():
                data = src.read(name)
                if name == "_rels/.rels":
                    tree = ET.fromstring(data)
                    if any(
                        n.get("Id") == "rIdFigFerry"
                        or n.get("Type", "").endswith("webextensiontaskpanes")
                        for n in tree
                    ):
                        raise ValueError("This document already contains a task pane reference")
                    ET.SubElement(
                        tree,
                        f"{{{rel}}}Relationship",
                        Id="rIdFigFerry",
                        Type=office_rel + "taskpanes",
                        Target=part + "taskpanes.xml",
                    )
                    data = ET.tostring(tree)
                if name == "[Content_Types].xml":
                    tree = ET.fromstring(data)
                    for file, kind in [
                        ("webextension1", "webextension"),
                        ("taskpanes", "webextensiontaskpanes"),
                    ]:
                        ET.SubElement(
                            tree,
                            f"{{{types}}}Override",
                            PartName="/" + part + file + ".xml",
                            ContentType="application/vnd.ms-office." + kind + "+xml",
                        )
                    data = ET.tostring(tree)
                dst.writestr(name, data)
            for key, data in extra.items():
                dst.writestr(key, data.strip().encode())
        if core.inspect(result)["pages"] != core.inspect(deck)["pages"]:
            raise ValueError("Starter changed the slides")
        core.publish(result, out)
    return {"mode": "file", "path": str(out.resolve()), "requests_taskpane": True}
