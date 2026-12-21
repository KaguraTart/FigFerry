"""One local writer across local clients. The SQLite transaction covers a whole operation."""

from __future__ import annotations

import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


def home():
    return Path(os.getenv("FIGFERRY_HOME") or Path.home() / ".figferry").expanduser().resolve()


class Control:
    def __init__(self, label=None):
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
            db.execute("INSERT INTO clients VALUES(?,?,?)", (self.key, self.label, self.pid))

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
            if os.name == "posix":
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    if op != "status":
                        db.execute("DELETE FROM clients WHERE sid=?", (key,))
                    continue
                except PermissionError:
                    pass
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
            db.execute("DELETE FROM clients WHERE sid=?", (self.key,))
