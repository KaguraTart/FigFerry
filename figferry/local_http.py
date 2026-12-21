"""Optional, authenticated Streamable HTTP on the IPv4 loopback interface."""

import os
import secrets
import stat
import threading
import weakref

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse

from .lease import Control, home

PORT = 17647
HOST = "127.0.0.1"


def authorization():
    """Create the desktop host's header value once. Never include it in a URL or log."""
    directory = home()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "http.authorization"
    if not path.exists():
        with os.fdopen(
            os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w", encoding="ascii"
        ) as out:
            out.write("Bearer " + secrets.token_urlsafe(32))
    if (
        path.is_symlink()
        or not path.is_file()
        or (
            os.name == "posix"
            and (stat.S_IMODE(path.stat().st_mode) & 0o077 or path.stat().st_uid != os.getuid())
        )
    ):
        raise PermissionError("Use a private http.authorization file owned by the current user")
    value = path.read_bytes()
    if (
        not value.startswith(b"Bearer ")
        or len(value) != 50
        or any(c <= 32 or c > 126 for c in value[7:])
    ):
        raise ValueError("Invalid http.authorization file")
    return value


class LocalOnly:
    def __init__(self, app, header):
        self.app = app
        self.header = header

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            authority = f"{HOST}:{PORT}"
            if headers.getlist("host") != [authority] or headers.getlist("origin") not in (
                [],
                ["http://" + authority],
            ):
                return await PlainTextResponse("Local clients only", status_code=403)(
                    scope, receive, send
                )
            tokens = headers.getlist("authorization")
            if len(tokens) != 1 or not secrets.compare_digest(
                tokens[0].encode("latin-1"), self.header
            ):
                return await PlainTextResponse(
                    "Authorization required",
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                )(scope, receive, send)
            # No secrets in the downstream request context.
            scope = {
                **scope,
                "headers": [(k, v) for k, v in scope["headers"] if k.lower() != b"authorization"],
            }
        await self.app(scope, receive, send)


class SessionControls:
    """Distinct MCP sessions on one HTTP endpoint must not share the writer lease."""

    def __init__(self, client):
        self.client = client or "HTTP"
        self.controls = weakref.WeakKeyDictionary()
        self.lock = threading.Lock()

    def current(self):
        session = self.mcp.get_context().request_context.session
        with self.lock:
            if session not in self.controls:
                control = Control(self.client)
                self.controls[session] = control
                weakref.finalize(session, control.close)
            return self.controls[session]

    @property
    def label(self):
        return self.current().label

    def action(self, op="status"):
        return self.current().action(op)

    def writing(self):
        return self.current().writing()


def serve_http(workspace, client, pipe, document, powerpoint):
    import uvicorn

    from .server import build

    controls = SessionControls(client)
    controls.mcp = build(workspace, controls, pipe, document, powerpoint)
    app = LocalOnly(controls.mcp.streamable_http_app(), authorization())
    uvicorn.run(
        app,
        host=HOST,
        port=PORT,
        log_level="warning",
        access_log=False,
        proxy_headers=False,
        ws="none",
    )
