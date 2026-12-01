"""Tests of the page data: each read state renders, the words pass the checks, and no deciding file opens the keys.
Sample data."""
import json
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check  # noqa: E402
import engine  # noqa: E402
import score  # noqa: E402


def build(patch=None):
    real = score.page_items
    def fake(version, call="S01"):
        read, items, evidence, standin = real(None, call)
        if patch:
            items = patch(read, items)
        return read, items, evidence, standin
    score.page_items = fake
    try:
        out = pathlib.Path(tempfile.mkdtemp()) / "run.json"
        return engine.export(out, quiet=True)
    finally:
        score.page_items = real


def step(data, n, date="2026-11-18"):
    return next(s for s in data["steps"] if s["n"] == n)["by_day"][date]


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build()

    def test_shape(self):
        self.assertEqual([s["n"] for s in self.data["steps"]], ["01", "02", "03", "04", "05", "06", "07"])
        self.assertEqual([d["label"] for d in self.data["days"]], ["MON", "TUE", "WED", "THU", "FRI"])
        self.assertEqual(self.data["days"][2]["band"], "Moved to Friday. Page live in 2 days.")

    def test_opening_frame(self):
        v = step(self.data, "03")
        self.assertEqual(v["problem"], "No one named to approve pages. The last approver left in October.")
        self.assertEqual(v["lines"], ["L71", "L72", "L73"])
        self.assertIsNone(v.get("read_state"))
        self.assertEqual(self.data["days"][2]["attention"], "03")

    def test_friday(self):
        v = step(self.data, "07", "2026-11-20")
        self.assertEqual(v["problem"], "One day lost, waiting for an approver.")
        self.assertEqual(len(v["notes"]), 4)
        self.assertEqual(step(self.data, "03", "2026-11-20")["problem"], "No one named on the call to approve pages.")

    def test_friday_follows_the_computed_cause(self):
        import week
        real = week.causes
        week.causes = lambda tl: ["context"]
        try:
            v = step(build(), "07", "2026-11-20")
        finally:
            week.causes = real
        self.assertEqual(v["problem"], "One day lost, waiting on the rules.")

    def test_state_wrong(self):
        def patch(read, items):
            for it in items:
                if it["slot"] == "approver":
                    it.update(verdict="made up", read="Maren Kessling", line="L73")
            return items
        v = step(build(patch), "03")
        self.assertEqual(v["read_state"], "The AI's notes got this wrong: Maren Kessling, line 73.")
        self.assertEqual(v["lines"], ["L71", "L72", "L73"])

    def test_state_confirm(self):
        def patch(read, items):
            for it in items:
                if it["slot"] == "approver":
                    it.update(verdict="confirm")
            return items
        self.assertEqual(step(build(patch), "03")["read_state"], "Open question: who approves pages?")

    def test_state_missed_flags(self):
        def patch(read, items):
            read["facts"] = [f for f in read["facts"] if f["slot"] != "risk"]
            return items
        self.assertEqual(step(build(patch), "03")["read_state"], "The AI's notes missed this.")

    def test_state_missed_live_date(self):
        def patch(read, items):
            for it in items:
                if it["slot"] == "live_date":
                    it.update(verdict="missed")
            return items
        self.assertIn(step(build(patch), "07")["read_state"], ("The AI's notes missed the live date.", "The AI's notes left the live date open."))

    def test_many_misses(self):
        def patch(read, items):
            for it in items:
                if it["slot"] in ("rule", "legal_claim"):
                    it["verdict"] = "missed"
            return items
        v = step(build(patch), "04")
        self.assertTrue(any(p.get("miss") for p in v["proof"]))      # each miss is marked in the proof block
        self.assertIsNone(v.get("read_state"))                       # and not repeated in a state line

    def test_words(self):
        visible = []
        for s in self.data["steps"]:
            for v in s["by_day"].values():
                visible += [v.get("problem", ""), v.get("day_line", ""), v.get("read_state") or ""] + list(v.get("notes", []))
                visible += [p.get("text", "") for p in v.get("proof", [])]
        visible += [d["band"] for d in self.data["days"]]
        for t in visible:
            self.assertNotRegex(t, r"[–—]")
            for bad in ("built with", "powered by", "made by", "unofficial", "not affiliated", "in production", "deployed"):
                self.assertNotIn(bad, t.lower())
        code_lines = [t for t in visible if t and not t.startswith("Approval received") and "approved" not in t]
        for t in code_lines:
            hits = [h for h in check.public_hits(t, check.never_say_part(t)) if h[0] != "status words"]
            self.assertEqual(hits, [], t)

    def test_quotes_are_the_lines(self):
        import calls
        L = calls.by_id(calls.read("S01"))
        for l in self.data["call"]["lines"]:
            self.assertEqual(l["words"], L[l["id"]]["words"])


class ShippedPage(unittest.TestCase):
    """The page data that ships (site/data/run.json), not the stand-in."""

    def setUp(self):
        self.d = json.loads((ROOT / "site" / "data" / "run.json").read_text())

    def test_from_the_scored_read(self):
        self.assertFalse(self.d["standin"])
        lock = json.loads((ROOT / "lock.json").read_text())
        t = json.loads((ROOT / "runs" / lock["scored_version"] / "scores-10-calls.json").read_text())["total"]
        self.assertIn(f"{t['found']} of {t['keyed']}", self.d["score"]["line"])
        self.assertIn(f"It invented {t['made_up']}", self.d["score"]["line"])

    def test_no_raw_values_in_state_lines(self):
        for s in self.d["steps"]:
            for v in s["by_day"].values():
                txt = " ".join(filter(None, [v.get("problem"), v.get("day_line"), v.get("read_state")]))
                self.assertNotIn("2026-", txt)
                for bad in ("False", "True", "None", "line ."):
                    self.assertNotIn(bad, v.get("read_state") or "", v.get("read_state"))

    def test_friday_cause_is_the_computed_one(self):
        fri = next(s for s in self.d["steps"] if s["n"] == "07")["by_day"]["2026-11-20"]
        self.assertEqual(self.d["week"]["causes"], ["approver"])
        self.assertEqual(fri["problem"], "One day lost, waiting for an approver.")

    def test_strategist_is_labelled(self):
        self.assertTrue(any(l["speaker"] == "Strategist" for l in self.d["call"]["lines"]))


class KeysStayApart(unittest.TestCase):
    def test_deciding_files_never_open_the_keys(self):
        for f in ("read.py", "jev_check.py", "write.py", "check.py", "calls.py", "week.py", "listener.py", "engine.py"):
            text = (ROOT / f).read_text()
            self.assertNotRegex(text, r"tests/keys|\"keys\"|'keys'", f)


if __name__ == "__main__":
    unittest.main()
