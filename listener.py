"""The customer's side of publishing: receives the sample page.approved event, publishes the page locally and sends
the live link back.

Sample data; nothing leaves the machine. Each event is kept by its id with a status:
  received -> published -> done, or failed (with the step and the reason).
- A bad signature or a timestamp outside the window is refused and goes to its own log.
- A done event sent again is answered "already done" and changes nothing.
- A delivery that arrives while the same event is being worked on is answered "in progress" and changes nothing.
  The lock lives only in the running process, so a restart clears it and a resend picks the event up again.
- Work resumes from the last good step: the page is written only if that exact page is not already at its path,
  and the live link is recorded once by the platform stand-in.
"""
import contextlib
import hashlib
import json
import re
import pathlib
import sqlite3
import threading
import time

import hooks
from platform_stub import Refused

SITE_BASE = "https://northpane.example"   # the sample customer's site (a reserved example domain)


class Listener:
    def __init__(self, db, site_dir, platform, secret, clock=time.time):
        self.db_path = str(db)
        self.site = pathlib.Path(site_dir)
        self.platform = platform
        self.secret = secret
        self.clock = clock
        self._locks = set()
        self._guard = threading.Lock()
        with self._db() as c:
            c.execute("create table if not exists events (id text primary key, status text, step text, reason text, "
                      "path text, content_hash text, link text, body text, updated real)")
            c.execute("create table if not exists refused (n integer primary key autoincrement, at real, reason text, claimed_id text)")

    @contextlib.contextmanager
    def _db(self):
        """A connection that commits and is closed after each use."""
        c = sqlite3.connect(self.db_path)
        try:
            with c:
                yield c
        finally:
            c.close()

    def _set(self, eid, **kw):
        kw["updated"] = self.clock()
        cols = ", ".join(f"{k} = ?" for k in kw)
        with self._db() as c:
            c.execute(f"update events set {cols} where id = ?", (*kw.values(), eid))

    def event(self, eid):
        with self._db() as c:
            c.row_factory = sqlite3.Row
            r = c.execute("select * from events where id = ?", (eid,)).fetchone()
        return dict(r) if r else None

    def events(self):
        with self._db() as c:
            c.row_factory = sqlite3.Row
            ev = [dict(r) for r in c.execute("select id, status, step, reason, path, link from events order by updated")]
            rf = [dict(r) for r in c.execute("select at, reason, claimed_id from refused order by n")]
        return ev, rf

    # ---------------------------------------------------------------- receiving

    def receive(self, hdrs, body, work=True):
        """Returns (http_status, answer). The work runs inside the request, and then it answers."""
        ok, reason = hooks.verify(self.secret, hdrs, body, now=self.clock())
        if not ok:
            try:
                claimed = str(json.loads(body).get("id", ""))[:64]
            except (ValueError, AttributeError, UnicodeDecodeError):
                claimed = ""
            with self._db() as c:
                c.execute("insert into refused (at, reason, claimed_id) values (?, ?, ?)", (self.clock(), reason, claimed))
            return 401, {"answer": "refused", "reason": reason}
        evt = json.loads(body)
        eid = evt["id"]
        with self._guard:
            if eid in self._locks:
                return 409, {"answer": "in progress", "id": eid}
            row = self.event(eid)
            if row and row["status"] == "done":
                return 200, {"answer": "already done", "id": eid}
            self._locks.add(eid)
        if not row:
            with self._db() as c:
                c.execute("insert into events (id, status, body, updated) values (?, 'received', ?, ?)", (eid, body.decode(), self.clock()))
        if work:
            try:
                self.work(eid)
            finally:
                with self._guard:
                    self._locks.discard(eid)
        return 202, {"answer": "accepted", "id": eid}

    # ---------------------------------------------------------------- working

    def work(self, eid):
        row = self.event(eid)
        evt = json.loads(row["body"])
        step = "pull"
        try:
            meta, html = self.platform.pull(evt["fetch"])
            step = "publish"
            path = evt["page"]["path"]
            if not re.fullmatch(r"/[a-z0-9][a-z0-9/-]*", path) or ".." in path:
                raise ValueError(f"unsafe page path: {path[:60]}")
            target = self.site / path.strip("/") / "index.html"
            digest = hashlib.sha256(html.encode()).hexdigest()
            if not (target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(html)
            self._set(eid, status="published", step="publish", reason="", path=path, content_hash=digest)
            step = "link"
            link = SITE_BASE + path
            self.platform.accept_link(evt["page"]["id"], link)
            self._set(eid, status="done", step="link", reason="", link=link)
        except (Refused, OSError, KeyError, ValueError) as e:
            self._set(eid, status="failed", step=step, reason=str(e))
