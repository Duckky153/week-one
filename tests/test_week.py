"""Tests of the sample week's arithmetic (sample/timeline.json). Sample data."""
import datetime as dt
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import week  # noqa: E402


class Week(unittest.TestCase):
    def setUp(self):
        self.tl = week.load()

    def test_calendar(self):
        self.assertEqual(dt.date(2026, 11, 13).weekday(), 4)       # contract on a Friday
        self.assertEqual([dt.date.fromisoformat(d).weekday() for d in self.tl["days"]], [0, 1, 2, 3, 4])

    def test_planned_and_actual(self):
        p, a = week.planned(self.tl), week.actual(self.tl)
        self.assertEqual(p["live_day"], 6)
        self.assertEqual(a["live_day"], 7)
        self.assertEqual(a["approved"], dt.datetime(2026, 11, 20, 11, 20))
        self.assertEqual(a["sent"], dt.datetime(2026, 11, 19, 10, 0))

    def test_the_cause_is_the_approver_alone(self):
        self.assertEqual(week.causes(self.tl), ["approver"])

    def test_approver_on_time_gives_day_6(self):
        v = week.values(self.tl, "actual")
        v["approver"] = week.ts(self.tl["inputs"]["approver"]["planned"])
        self.assertEqual(week.replay(self.tl, v)["live_day"], 6)

    def test_anything_else_on_time_leaves_day_7(self):
        for k in self.tl["inputs"]:
            if k == "approver":
                continue
            v = week.values(self.tl, "actual")
            raw = self.tl["inputs"][k]["planned"]
            v[k] = week.ts(raw) if isinstance(raw, str) else raw
            self.assertEqual(week.replay(self.tl, v)["live_day"], 7, k)

    def test_actual_review_length_alone_gives_day_6(self):
        v = week.values(self.tl, {"review_hours": "actual"})
        r = week.replay(self.tl, v)
        self.assertEqual(r["approved"], dt.datetime(2026, 11, 19, 16, 20))
        self.assertEqual(r["live_day"], 6)

    def test_bands(self):
        lines = [week.band(self.tl, d)["line"] for d in self.tl["days"]]
        self.assertEqual(lines, ["Page live in 3 days.", "Page live in 2 days.", "Moved to Friday. Page live in 2 days.",
                                 "Page live in 1 day.", "Live Friday. Planned for Thursday."])

    def test_wednesday_band_follows_marens_promise(self):
        proj = week.projection(self.tl, "2026-11-18")
        self.assertEqual(proj["approver"], dt.datetime(2026, 11, 19, 10, 0))
        self.assertEqual(proj["approved"], dt.datetime(2026, 11, 20, 10, 0))
        self.assertEqual(proj["live_day"], 7)

    def test_edge_rule(self):
        self.assertEqual(week.add_working(dt.datetime(2026, 11, 19, 9, 0), 8), dt.datetime(2026, 11, 19, 17, 0))
        self.assertEqual(week.add_working(dt.datetime(2026, 11, 19, 9, 0), 8.0167), dt.datetime(2026, 11, 20, 9, 1))
        self.assertEqual(week.add_working(dt.datetime(2026, 11, 20, 16, 0), 2), dt.datetime(2026, 11, 23, 10, 0))

    def test_every_state_could_exist_on_its_date(self):
        tl, a = self.tl, week.actual(self.tl)
        for k in week.WHEN_INPUTS:
            for pre in tl["inputs"][k].get("after", []):
                self.assertGreaterEqual(week.ts(tl["inputs"][k]["actual"]), week.ts(tl["inputs"][pre]["actual"]), f"{k} before {pre}")
        self.assertGreater(week.ts(tl["inputs"]["crm_read"]["actual"]), week.ts(tl["inputs"]["hubspot"]["actual"]))
        self.assertGreater(a["sent"], week.ts(tl["inputs"]["approver"]["actual"]))
        self.assertEqual(a["published"], a["approved"])
        self.assertGreater(a["live"], a["published"])
        self.assertLessEqual(a["live"].date().isoformat(), tl["days"][-1])
        self.assertGreaterEqual(week.ts(tl["inputs"]["kickoff_read"]["actual"]).date(), dt.date.fromisoformat(tl["contract"]))
        for m in tl["messages"]:
            self.assertTrue(tl["days"][0] <= m["at"][:10] <= tl["days"][-1])

    def test_wes_checks_before_his_time_off(self):
        a = week.actual(self.tl)
        self.assertLess(a["wes_check"], week.ts("2026-11-19T17:00"))   # L87: after Thursday it waits till the 30th
        self.assertLess(a["wes_check"], a["published"])

    def test_attention_steps(self):
        self.assertEqual(self.tl["attention"], {"2026-11-16": "02", "2026-11-17": "03", "2026-11-18": "03", "2026-11-19": "07", "2026-11-20": None})


if __name__ == "__main__":
    unittest.main()
