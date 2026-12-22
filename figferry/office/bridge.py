"""Loopback-only PowerPoint transport. Pairings and command credentials are separate."""

import json
import secrets
import shutil
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..lease import home, pane_clients
from .inbox import Inbox

STATIC = Path(__file__).parent
PORT = 17646
ORIGIN = f"https://localhost:{PORT}"
LIMIT = 48 * 1024 * 1024
ASSETS = {
    "pane.html": "text/html; charset=utf-8",
    "pane.js": "text/javascript; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
    "icon-32.png": "image/png",
    "icon-64.png": "image/png",
}


def directory():
    return home() / "office"


def configure(cert, key, install=False, upgrade=False):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    base = directory()
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    base.chmod(0o700)
    for filename in ("pair", "control"):
        file = base / filename
        if not file.exists():
            with file.open("x") as handle:
                file.chmod(0o600)
                handle.write(secrets.token_hex(32))
    for source, name in ((cert, "localhost.crt"), (key, "localhost.key")):
        dest = base / name
        path = Path(source).expanduser().resolve(strict=True)
        if dest.exists() and dest.resolve() == path:
            continue
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"Already configured: {dest}. Check your local certificate paths.")
        dest.symlink_to(path)
    manifest = base / "FigFerry.xml"
    previous = manifest.read_bytes() if manifest.is_file() else None
    manifest.write_text(
        (STATIC / "manifest.xml")
        .read_text(encoding="utf-8")
        .replace("PAIRING_CODE", (base / "pair").read_text().strip()),
        encoding="utf-8",
    )
    manifest.chmod(0o600)
    target = None
    if install:
        target = (
            Path.home()
            / "Library/Containers/com.microsoft.Powerpoint/Data/Documents/wef/FigFerry.xml"
        )
        target.parent.mkdir(exist_ok=True, parents=True)
        if target.is_file():
            if target.read_bytes() != manifest.read_bytes():
                from defusedxml.ElementTree import fromstring

                old = target.read_bytes()
                new = manifest.read_bytes()
                if (
                    not upgrade
                    or fromstring(old).findtext("{*}Id") != fromstring(new).findtext("{*}Id")
                    or (base / "pair").read_bytes().strip() not in old
                ):
                    raise FileExistsError(
                        "Check the installed manifest. Use --upgrade for this paired FigFerry installation."
                    )
                if old != previous and fromstring(old).findtext("{*}Version") == fromstring(
                    new
                ).findtext("{*}Version"):
                    raise FileExistsError("An edited manifest of the same version exists")
                import os
                import tempfile

                with tempfile.TemporaryDirectory(dir=target.parent) as td:
                    temp = Path(td) / target.name
                    temp.write_bytes(new)
                    temp.chmod(0o600)
                    if target.read_bytes() != old:
                        raise FileExistsError("Manifest changed during update")
                    os.replace(temp, target)
        else:
            with manifest.open("rb") as src, target.open("xb") as dst:
                target.chmod(0o600)
                shutil.copyfileobj(src, dst)
    return {
        "manifest": str(manifest),
        "installed": str(target) if target else None,
        "origin": ORIGIN,
    }


class Broker:
    def __init__(self):
        self.cond = threading.Condition()
        self.panes = {}
        self.jobs = {}
        self.inbox = Inbox(pane_clients)

    def active(self):
        now = time.monotonic()
        with self.cond:
            for key, (seen, _) in list(self.panes.items()):
                if now - seen >= 16 and key not in self.jobs:
                    del self.panes[key]
                    self.inbox.forget(key)
            return [
                {"session": s, **data} for s, (seen, data) in self.panes.items() if now - seen < 16
            ]

    def submit(self, msg, timeout=45):
        if msg.get("action") == "status":
            return {"panes": self.active()}
        if msg.get("action") in ("receive", "reply"):
            return self.inbox.agent(msg)
        session = msg.get("session")
        with self.cond:
            if session not in [p["session"] for p in self.active()]:
                raise ValueError(
                    "The selected PowerPoint pane is offline. Open FigFerry and inspect again."
                )
            if session in self.jobs:
                raise ValueError("PowerPoint is busy. Wait for the pending operation.")
            if msg.get("action") in ("insert", "edit", "move"):
                caps = self.panes[session][1].get("capabilities") or {}
                if not caps.get("wideGuard"):
                    raise ValueError("Reopen the FigFerry pane to enable 16:9 slide checks.")
            job = {"id": secrets.token_hex(16), "payload": msg, "sent": False}
            self.jobs[session] = job
            self.cond.notify_all()
            try:
                if not self.cond.wait_for(lambda: "result" in job, timeout):
                    if job["sent"]:
                        self.panes.pop(session, None)
                        raise ValueError(
                            "Unconfirmed PowerPoint operation. Inspect before retrying."
                        )
                    raise ValueError("PowerPoint did not collect the command")
                return job["result"]
            finally:
                del self.jobs[session]

    def message(self, body):
        sid = body["session"]
        with self.cond:
            if sid not in [pane["session"] for pane in self.active()]:
                raise ValueError("Open the PowerPoint pane first")
            return self.inbox.submit(sid, self.panes[sid][1], body)

    def poll(self, body):
        sid = body["session"]
        if not isinstance(sid, str) or not 12 <= len(sid) <= 80:
            raise ValueError("Invalid session")
        with self.cond:
            brief = {
                k: body.get(k) for k in ("document", "page", "count", "capabilities", "pageSize")
            }
            self.panes[sid] = (time.monotonic(), brief)
            self.cond.wait_for(lambda: not self.jobs.get(sid, {"sent": True})["sent"], timeout=4)
            job = self.jobs.get(sid)
            if job and not job["sent"]:
                job["sent"] = True
                return {"id": job["id"], "command": job["payload"], **self.inbox.view(sid)}
            return self.inbox.view(sid)

    def finish(self, body):
        with self.cond:
            job = self.jobs.get(body["session"])
            if not job or not job["sent"] or job["id"] != body["id"] or "result" in job:
                raise ValueError("Expired operation")
            result = body["result"]
            if (
                isinstance(result, dict)
                and result.get("ok") is True
                and result.get("session") == body["session"]
                and result.get("backend") == "officejs-context-sync"
            ):
                self.inbox.contact(body["session"], job["payload"].get("client"))
            job["result"] = result
            self.cond.notify_all()
            return {"ok": True, **self.inbox.view(body["session"])}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never record manifest query strings, document data or credentials.

    def answer(self, code, body, kind="application/json"):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        name = self.path.split("?", 1)[0][1:]
        if self.headers.get("Host") != f"localhost:{PORT}" or name not in ASSETS:
            return self.answer(404, {})
        self.answer(200, (STATIC / name).read_bytes(), ASSETS[name])

    def do_POST(self):
        routes = {
            "/poll": self.server.broker.poll,
            "/message": self.server.broker.message,
            "/finish": self.server.broker.finish,
            "/command": self.server.broker.submit,
        }
        origin = self.headers.get("Origin")
        local = self.path == "/command"
        auth = self.server.control if local else self.server.pair
        if (
            self.path not in routes
            or self.headers.get("Host") != f"localhost:{PORT}"
            or (origin is not None if local else origin != ORIGIN)
            or not secrets.compare_digest(self.headers.get("X-FigFerry", ""), auth)
        ):
            return self.answer(
                403, {"error": "Pair this pane with the installed FigFerry manifest."}
            )
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0 or size > LIMIT:
                return self.answer(413, {})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            result = routes[self.path](data)
        except (ValueError, KeyError, TypeError) as exc:
            return self.answer(400, {"error": str(exc)})
        self.answer(200, result)


def serve():
    base = directory()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(base / "localhost.crt", base / "localhost.key")
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as http:
        http.pair = (base / "pair").read_text().strip()
        http.control = (base / "control").read_text().strip()
        http.broker = Broker()
        http.socket = context.wrap_socket(http.socket, server_side=True)
        http.serve_forever()
