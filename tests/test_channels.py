import asyncio
import time
from pathlib import Path
from xml.etree import ElementTree

import httpx
import pytest
from pptx.oxml.ns import qn
from starlette.responses import PlainTextResponse

from figferry import core, slides
from figferry.local_http import LocalOnly, authorization
from figferry.model import Edge, Edit, Node, Page, Scene
from figferry.office import bridge, client


def test_exclusive_delivery_and_stale_pages(monkeypatch):
    monkeypatch.setattr(bridge, "pane_clients", lambda: ({"one", "other"}, None))
    broker = bridge.Broker()
    sid = "demo-session-01"
    brief = {"document": "A.pptx", "page": "42"}
    broker.panes[sid] = (time.monotonic(), brief)

    def receive(who):
        return broker.submit({"action": "receive", "client": who, "wait": 0})["request"]

    assert receive("one") is None
    data = {**brief, "session": sid, "text": "Title", "agent": "one"}
    with pytest.raises(ValueError, match="changed"):
        broker.message({**data, "page": "43"})
    msg = broker.message(data)["request"]
    assert msg["state"] == "queued"
    assert receive("other") is None
    assert not broker.inbox.view("other-session")["request"]
    with pytest.raises(ValueError, match="current request"):
        broker.message(data)
    assert receive("one")["id"] == msg["id"]
    assert receive("one") is None
    with pytest.raises(ValueError, match="collected"):
        broker.message({**data, "cancel": msg["id"]})
    answer = {"action": "reply", "id": msg["id"], "text": "Checked"}
    with pytest.raises(ValueError, match="Unknown"):
        broker.submit({**answer, "client": "other"})
    assert broker.submit({**answer, "client": "one"})["delivered"]
    assert broker.inbox.view(sid)["request"]["answer"] == "Checked"
    task = broker.message(data)["request"]
    assert not broker.message({**data, "cancel": task["id"]})["request"]
    broker.message(data)
    broker.inbox.pending[sid]["until"] = 0
    assert receive("one") is None


def test_local_only_http(tmp_path, monkeypatch):
    monkeypatch.setenv("FIGFERRY_HOME", str(tmp_path))
    key = authorization()
    assert key == authorization()
    app = LocalOnly(PlainTextResponse("ok"), key)

    async def gates():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:17647"
        ) as cli:
            assert (await cli.get("/mcp")).status_code == 401
            cli.headers["Authorization"] = key.decode()
            assert (await cli.get("/mcp")).status_code == 200
            for h in ({"Origin": "https://example.org"}, {"Host": "example.org"}):
                assert (await cli.get("/mcp", headers=h)).status_code == 403
            assert (await cli.get("/mcp", headers={"Authorization": "wrong"})).status_code == 401

    asyncio.run(gates())


def test_native_group_anchors(tmp_path):
    scene = Scene(
        pages=[
            Page(
                id="P",
                nodes=[
                    Node(
                        id="body",
                        kind="rect",
                        group="card",
                        x=80,
                        y=70,
                        w=110,
                        h=50,
                        fill="#FCFCFC",
                        opacity=0.6,
                    ),
                    Node(id="label", kind="text", group="card", x=85, y=75, w=100, h=40, text="A"),
                    Node(id="target", kind="rect", x=300, y=200, w=120, h=40, text="B"),
                    Node(id="tip", kind="text", x=130, y=320, w=100, h=30, text="Review"),
                ],
                edges=[
                    Edge(
                        id="feedback",
                        source="card",
                        target="target",
                        start="left",
                        end="bottom",
                        reverse=True,
                        via=(40, 340),
                        under="tip",
                    ),
                    Edge(id="direct", source="card", target="target", turn=True),
                ],
            )
        ]
    )
    for suffix in ("pptx", "drawio"):
        core.create(scene, tmp_path / "initial", suffix)
        before = tmp_path / f"initial.{suffix}"
        after = tmp_path / f"edited.{suffix}"
        core.modify(before, after, [Edit(page="P", id="card", x=95, y=73)], core.digest(before))
        core.verify(scene, core.inspect(after))
        if suffix == "pptx":
            slide = slides.load(after).slides[0]
            by_name = {s.name: s for s in slides.walk(slide.shapes)}
            line = by_name["feedback"]
            link = line._element.find(".//" + qn("a:stCxn"))
            assert int(link.get("id")) == by_name["anchor:card"].shape_id
            assert line.begin_x.pt == 95 and line.begin_y.pt == 98
            assert line.end_x.pt == 360 and line.end_y.pt == 240
            assert line._element.find(".//" + qn("a:headEnd")) is not None
        else:
            edge = ElementTree.parse(after).find(".//mxCell[@id='feedback']")
            assert edge.get("source") == "card"
            assert len(edge.findall(".//mxPoint")) == 3


def test_move_and_manifest():
    assert client.payload("move", "s", "r", shape_id="a", x=3, y=5)["y"] == 5
    for x in (None, float("nan"), -3):
        with pytest.raises(ValueError):
            client.payload("move", "s", "r", shape_id="a", x=x, y=0)
    assets = Path(bridge.STATIC)
    assert ElementTree.parse(assets / "manifest.xml").findtext("{*}ProviderName") == "KaguraTart"
    source = (assets / "pane.html").read_text(encoding="utf-8")
    assert 'id="agent"' not in source and "agent-select" not in source
    assert 'id="language"' in source and 'id="prompt"' in source and "作者：KaguraTart" in source
