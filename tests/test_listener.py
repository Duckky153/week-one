"""Tests of the listener and the platform stand-in. Sample data; everything stays in a temporary folder."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import hooks  # noqa: E402
import listener  # noqa: E402
import platform_stub  # noqa: E402

BODY = (ROOT / "sample" / "release" / "event.json").read_bytes()
NOW = 1_800_000_000


class Clock:
    def __init__(self):
        self.t = NOW

    def __call__(self):
        return self.t


class ListenerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.secret = hooks.new_secret()
        self.clock = Clock()
        self.platform = platform_stub.Platform(self.tmp / "links.json")
        self.make()

    def make(self):
        self.l = listener.Listener(self.tmp / "weekone.db", self.tmp / "site", self.platform, self.secret, clock=self.clock)

    def send(self, body=BODY, ts=None):
        return self.l.receive(hooks.headers(self.secret, body, NOW if ts is None else ts), body)

    def page(self):
        return self.tmp / "site" / "compare" / "northpane-vs-roadwise" / "index.html"

    def test_publishes_and_links(self):
        status, ans = self.send()
        self.assertEqual((status, ans["answer"]), (202, "accepted"))
        row = self.l.event("evt_0001")
        self.assertEqual(row["status"], "done")
        self.assertTrue(self.page().exists())
        self.assertEqual(self.platform.links(), {"pg_0001": "https://northpane.example/compare/northpane-vs-roadwise"})

    def test_tampered_body_refused(self):
        hdrs = hooks.headers(self.secret, BODY, NOW)
        status, ans = self.l.receive(hdrs, BODY.replace(b"Renee", b"Mallory"))
        self.assertEqual((status, ans["answer"]), (401, "refused"))
        self.assertFalse(self.page().exists())
        ev, refused = self.l.events()
        self.assertEqual(ev, [])
        self.assertEqual(refused[0]["reason"], "signature does not match")

    def test_old_and_future_refused(self):
        for ts in (NOW - 301, NOW + 301):
            status, ans = self.send(ts=ts)
            self.assertEqual(ans["reason"], "timestamp outside the five-minute window")
        self.assertEqual(self.send(ts=NOW - 300)[1]["answer"], "accepted")

    def test_repeat_after_done_is_skipped(self):
        self.send()
        status, ans = self.send()
        self.assertEqual(ans["answer"], "already done")
        self.assertEqual(self.platform.link_calls, 1)

    def test_repeat_while_in_progress_changes_nothing(self):
        self.l._locks.add("evt_0001")
        status, ans = self.send()
        self.assertEqual((status, ans["answer"]), (409, "in progress"))
        self.assertIsNone(self.l.event("evt_0001"))

    def test_broken_link_then_resend(self):
        self.platform.breaks.add("link")
        self.send()
        row = self.l.event("evt_0001")
        self.assertEqual((row["status"], row["step"]), ("failed", "link"))
        self.assertIn("refused the live link", row["reason"])
        written = self.page().stat().st_mtime_ns
        self.clock.t += 600                                   # ten minutes later: a fresh signature, the same id
        status, ans = self.l.receive(hooks.headers(self.secret, BODY, self.clock.t), BODY)
        self.assertEqual(ans["answer"], "accepted")
        self.assertEqual(self.l.event("evt_0001")["status"], "done")
        self.assertEqual(self.page().stat().st_mtime_ns, written)   # the page was not written twice
        self.assertEqual(len(self.platform.links()), 1)

    def test_broken_pull_then_resend(self):
        self.platform.breaks.add("pull")
        self.send()
        self.assertEqual(self.l.event("evt_0001")["status"], "failed")
        self.assertFalse(self.page().exists())
        self.send()
        self.assertEqual(self.l.event("evt_0001")["status"], "done")

    def test_restart_after_the_write_then_resend(self):
        self.platform.breaks.add("link")
        self.send()
        written = self.page().stat().st_mtime_ns
        self.make()                                           # a new process: the lock is gone, the record stays
        self.send()
        self.assertEqual(self.l.event("evt_0001")["status"], "done")
        self.assertEqual(self.page().stat().st_mtime_ns, written)
        self.assertEqual(self.platform.links(), {"pg_0001": "https://northpane.example/compare/northpane-vs-roadwise"})

    def test_same_link_twice_changes_nothing(self):
        self.assertEqual(self.platform.accept_link("pg_0001", "https://northpane.example/x"), "recorded")
        self.assertEqual(self.platform.accept_link("pg_0001", "https://northpane.example/x"), "unchanged")

    def test_bad_input_is_refused_not_crashed(self):
        for hdrs, body in (({hooks.TS_HEADER: "\u0661\u0662", hooks.SIG_HEADER: "x"}, b"{}"),
                           ({hooks.TS_HEADER: "9" * 40, hooks.SIG_HEADER: "x"}, b"[]"),
                           ({}, b"\xff\xfe")):
            status, ans = self.l.receive(hdrs, body)
            self.assertEqual(status, 401)

    def test_unsafe_path_is_never_written(self):
        evt = json.loads(BODY)
        evt["page"]["path"] = "/../../outside"
        body = json.dumps(evt).encode()
        self.l.receive(hooks.headers(self.secret, body, NOW), body)
        row = self.l.event("evt_0001")
        self.assertEqual(row["status"], "failed")
        self.assertIn("unsafe page path", row["reason"])
        self.assertFalse((self.tmp / "outside").exists())

    def test_event_is_the_builds_own_sample(self):
        evt = json.loads(BODY)
        self.assertEqual(evt["type"], "page.approved")
        self.assertEqual(evt["page"]["approved_by"], "Renee")


if __name__ == "__main__":
    unittest.main()
