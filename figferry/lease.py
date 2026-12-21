"""One local writer across local clients. The SQLite transaction covers a whole operation."""

from __future__ import annotations

import os
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from pathlib import Path


def home():
    return Path(os.getenv("FIGFERRY_HOME") or Path.home() / ".figferry").expanduser().resolve()


def running(pid):
    if os.name == "posix":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
    return True


def pane_clients():
    """Read live MCP sessions without taking the writer lock held by Office commands."""
    path = home() / "control.sqlite3"
    clients, writer = set(), None
    if path.is_file():
        try:
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
                rows = db.execute(
                    "SELECT label,pid,owner.until FROM clients JOIN pane_clients USING(sid) "
                    "LEFT JOIN owner USING(sid)"
                )
                for label, pid, until in rows:
                    if running(pid):
                        clients.add(label)
                        if until and until > time.time():
                            writer = label
        except sqlite3.OperationalError:
            # An older installation may not have the registry yet. Fail closed.
            return set(), None
    return clients, writer


class Control:
    def __init__(self, label=None, *, powerpoint=False):
        self.key = uuid.uuid4().hex
        self.label = (label or os.getenv("FIGFERRY_CLIENT", "MCP"))[:40] + "-" + self.key[:6]
        self.pid = os.getpid()
        self.dir = home()
        self.dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = self.dir / "control.sqlite3"
        with self.transaction(True) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS clients (sid TEXT PRIMARY KEY, label TEXT, pid INTEGER)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS owner (sid TEXT PRIMARY KEY, until REAL)")
            db.execute("CREATE TABLE IF NOT EXISTS pane_clients (sid TEXT PRIMARY KEY)")
            db.execute("INSERT INTO clients VALUES(?,?,?)", (self.key, self.label, self.pid))
            if powerpoint:
                db.execute("INSERT INTO pane_clients VALUES(?)", (self.key,))

    @contextmanager
    def transaction(self, write):
        db = sqlite3.connect(self.db, timeout=2 if write else 1)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        except sqlite3.OperationalError as e:
            if "locked" in str(e):
                raise RuntimeError("BUSY: wait for the current operation") from e
            raise
        finally:
            db.close()

    def _state(self, db, op):
        clients = {}
        for key, label, pid in db.execute("SELECT * FROM clients"):
            if not running(pid):
                if op != "status":
                    db.execute("DELETE FROM clients WHERE sid=?", (key,))
                    db.execute("DELETE FROM pane_clients WHERE sid=?", (key,))
                continue
            clients[key] = label
        row = db.execute("SELECT sid,until FROM owner").fetchone()
        owner = row[0] if row and row[1] > time.time() and row[0] in clients else None
        if op != "status":
            if op not in {"release", "takeover", "acquire"}:
                raise ValueError("Unknown action")
            if owner and owner != self.key and op != "takeover":
                raise RuntimeError(f"LOCKED by {clients[owner]}")
            db.execute("DELETE FROM owner")
            owner = None if op == "release" else self.key
            if owner:
                db.execute("INSERT INTO owner VALUES(?,?)", (owner, time.time() + 120))
        return {
            "clients": list(clients.values()),
            "owner": clients.get(owner),
            "self": self.label,
            "has_control": owner == self.key,
            "idle_seconds": 120,
        }

    def action(self, op="status"):
        with self.transaction(op != "status") as db:
            return self._state(db, op)

    @contextmanager
    def writing(self):
        with self.transaction(True) as db:
            self._state(db, "acquire")
            yield
            db.execute("UPDATE owner SET until=? WHERE sid=?", (time.time() + 120, self.key))

    def close(self):
        with self.transaction(True) as db:
            db.execute("DELETE FROM owner WHERE sid=?", (self.key,))
            db.execute("DELETE FROM pane_clients WHERE sid=?", (self.key,))
            db.execute("DELETE FROM clients WHERE sid=?", (self.key,))
