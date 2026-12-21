"""In-memory pane requests. No prompt is written to disk or broadcast to other clients."""

import secrets
import threading
import time


def message(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 3000:
        raise ValueError("Use 1 to 3000 characters")
    return value.strip()


class Inbox:
    def __init__(self, registry):
        self.registry = registry
        self.contacts = {}
        self.cond = threading.Condition()
        self.listeners = {}
        self.pending = {}

    def expire(self):
        now = time.monotonic()
        self.listeners = {k: v for k, v in self.listeners.items() if v["until"] > now}
        self.pending = {k: v for k, v in self.pending.items() if v["until"] > now}

    def contact(self, sid, label):
        """Keep the order of verified operations separate for each pane."""
        if label:
            with self.cond:
                previous = self.contacts.get(sid, [])
                self.contacts[sid] = [label, *(x for x in previous if x != label)][:64]

    def forget(self, sid):
        with self.cond:
            self.contacts.pop(sid, None)

    def view(self, sid):
        with self.cond:
            self.expire()
            online, writer = self.registry()
            ready = online.intersection(self.listeners)
            recent = [x for x in self.contacts.get(sid, []) if x in online]
            # A second reader cannot redirect a message from this pane's writer.
            current = writer if writer in recent else next(iter(recent), None)
            if not current and len(ready) == 1:
                current = next(iter(ready))
            if not current and len(online) == 1:
                current = next(iter(online))
            task = self.pending.get(sid)
            return {
                "connected": sorted(online),
                "current": current,
                "recipient": current if current in ready else None,
                "agents": [{"id": i, "label": i} for i in sorted(ready)],
                "request": {k: task[k] for k in ("id", "agent", "state", "answer", "page", "text")}
                if task
                else None,
            }

    def submit(self, sid, brief, data):
        with self.cond:
            self.expire()
            item = self.pending.get(sid)
            if data.get("cancel"):
                if not item or item["id"] != data["cancel"] or item["state"] != "queued":
                    raise ValueError("Cannot cancel a collected request")
                del self.pending[sid]
            else:
                if (
                    not brief.get("page")
                    or brief.get("page") != data.get("page")
                    or brief.get("document") != data.get("document")
                ):
                    raise ValueError("Slide changed")
                agent = data.get("agent")
                if item and item["state"] != "answered":
                    raise ValueError("Wait for the current request or cancel it first")
                if not agent or agent != self.view(sid)["recipient"]:
                    raise ValueError("Agent offline or changed. Verify the recipient first.")
                self.pending[sid] = {
                    "id": secrets.token_hex(16),
                    "session": sid,
                    "page": brief["page"],
                    "document": brief["document"],
                    "agent": agent,
                    "state": "queued",
                    "answer": "",
                    "text": message(data.get("text")),
                    "until": time.monotonic() + 300,
                }
            self.cond.notify_all()
            return self.view(sid)

    def agent(self, msg):
        label = msg.get("client")
        if not isinstance(label, str) or not 1 <= len(label) <= 60:
            raise ValueError("Invalid client")
        with self.cond:
            self.expire()
            if msg["action"] == "reply":
                task = next(
                    (
                        r
                        for r in self.pending.values()
                        if r["agent"] == label and r["id"] == msg["id"]
                    ),
                    None,
                )
                if not task or task["state"] != "received":
                    raise ValueError("Unknown, expired or unclaimed request")
                task.update(
                    answer=message(msg.get("text")), state="answered", until=time.monotonic() + 600
                )
                return {"delivered": True}
            wait = msg.get("wait", 0)
            if not isinstance(wait, int) or not 0 <= wait <= 40:
                raise ValueError("Use 0 to 40 seconds")
            self.listeners[label] = {"until": time.monotonic() + wait + 120}

            def next_request():
                self.expire()
                return next(
                    (
                        r
                        for r in self.pending.values()
                        if r["agent"] == label and r["state"] == "queued"
                    ),
                    None,
                )

            task = self.cond.wait_for(next_request, timeout=wait)
            if task:
                task.update(state="received", until=time.monotonic() + 600)
                self.contact(task["session"], label)
            return {
                "client": label,
                "request": {k: task[k] for k in ("id", "session", "document", "page", "text")}
                if task
                else None,
            }
