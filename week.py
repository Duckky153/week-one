#!/usr/bin/env python3
"""The sample week: replays the plan made on Monday against what happened, and finds what cost the lost day.

Sample data (sample/timeline.json). No model is involved: this is date arithmetic.

- The first draft is sent for review when it is ready and an approver is named (plus any lag).
- Review takes a number of working hours (9 am to 5 pm, weekdays). A review that ends exactly at 5 pm counts on that day.
- The page is published at approval (and not before the competitor check); the live link comes back a minute later. Live day = days since the contract.
- The cause of a slip: replay the plan with one actual input at a time; an input whose actual value alone moves live
  from the planned day to the actual day is a cause.
"""
import datetime as dt
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
TIMELINE = HERE / "sample" / "timeline.json"
WHEN_INPUTS = ["kickoff_read", "hubspot", "crm_read", "connections", "first_agent", "context", "switched_on", "draft", "wes_check", "approver"]


def load(path=TIMELINE):
    return json.loads(pathlib.Path(path).read_text())


def ts(s):
    return dt.datetime.fromisoformat(s)


def add_working(start, hours, day=(9, 17)):
    """Add working hours to a time. Ending exactly at closing time stays on that day."""
    t = start
    left = round(hours * 60)
    open_h, close_h = day
    while True:
        if t.weekday() >= 5:
            t = (t + dt.timedelta(days=7 - t.weekday())).replace(hour=open_h, minute=0)
            continue
        if t.hour < open_h:
            t = t.replace(hour=open_h, minute=0)
        close = t.replace(hour=close_h, minute=0, second=0)
        if t >= close:
            t = (t + dt.timedelta(days=1)).replace(hour=open_h, minute=0)
            continue
        room = int((close - t).total_seconds() // 60)
        if left <= room:
            return t + dt.timedelta(minutes=left)
        left -= room
        t = (t + dt.timedelta(days=1)).replace(hour=open_h, minute=0)


def values(tl, which):
    """which: 'planned', 'actual', or a dict {input: 'planned'|'actual'|value}."""
    out = {}
    for k, v in tl["inputs"].items():
        pick = which if isinstance(which, str) else which.get(k, "planned")
        raw = v[pick] if pick in ("planned", "actual") else pick
        out[k] = ts(raw) if k in WHEN_INPUTS and isinstance(raw, str) else raw
    return out


def replay(tl, v):
    """Times of every node, given input values v. Each input finishes no earlier than its prerequisites."""
    done = {}
    for k in WHEN_INPUTS:
        after = tl["inputs"][k].get("after", [])
        done[k] = max([v[k]] + [done[a] for a in after])
    sent = max(done["draft"], done["approver"]) + dt.timedelta(minutes=v["send_lag_minutes"])
    approved = add_working(sent, v["review_hours"], tuple(tl["working_hours"]))
    published = max(approved, done["wes_check"])      # a comparison page also waits for the competitor check
    live = published + dt.timedelta(minutes=tl.get("live_link_lag_minutes", 1))
    contract = dt.date.fromisoformat(tl["contract"])
    return {**done, "sent": sent, "approved": approved, "published": published, "live": live,
            "live_day": (live.date() - contract).days}


def planned(tl):
    return replay(tl, values(tl, "planned"))


def actual(tl):
    return replay(tl, values(tl, "actual"))


def causes(tl):
    """Inputs whose actual value alone moves live from the planned day to the actual day."""
    p, a = planned(tl)["live_day"], actual(tl)["live_day"]
    if a <= p:
        return []
    out = []
    for k in tl["inputs"]:
        if replay(tl, values(tl, {k: "actual"}))["live_day"] >= a:
            out.append(k)
    return out


def projection(tl, day):
    """What the plan projects at the end of a day: actual values known by then, promised ones, else planned."""
    end = ts(day + "T23:59")
    v = values(tl, "planned")
    for k, spec in tl["inputs"].items():
        if k in WHEN_INPUTS:
            if ts(spec["actual"]) <= end:
                v[k] = ts(spec["actual"])
            elif v[k] < end:          # planned time has passed and it has not happened
                v[k] = None
    for m in tl.get("messages", []):
        if ts(m["at"]) <= end:
            for k, when in m.get("promises", {}).items():
                if v.get(k) is None or ts(tl["inputs"][k]["actual"]) > end:
                    v[k] = ts(when)
    for k in WHEN_INPUTS:
        if v[k] is None:              # overdue with no promise: assume it happens now
            v[k] = end
    a = actual(tl)
    if a["sent"] <= end:
        v["send_lag_minutes"] = tl["inputs"]["send_lag_minutes"]["actual"]
    if a["live"] <= end:
        v["review_hours"] = tl["inputs"]["review_hours"]["actual"]
    return replay(tl, v)


def band(tl, day):
    """The band's line for a day, and the day number."""
    contract = dt.date.fromisoformat(tl["contract"])
    n = (dt.date.fromisoformat(day) - contract).days
    p = planned(tl)
    a = actual(tl)
    if a["live"].date().isoformat() <= day:
        return {"day": n, "line": f"Live {a['live'].strftime('%A')}. Planned for {p['live'].strftime('%A')}.",
                "kind": "live", "actual": a['live'].strftime('%A'), "planned": p['live'].strftime('%A'),
                "late": a["live_day"] - p["live_day"]}
    proj = projection(tl, day)
    left = proj["live_day"] - n
    line = f"Page live in {left} day{'s' if left != 1 else ''}."
    kind = "on_plan"
    if proj["live_day"] > p["live_day"]:
        kind = "late"
        moved_on = None
        for d in tl["days"]:
            if d > day:
                break
            if projection(tl, d)["live_day"] > p["live_day"]:
                moved_on = d
                break
        if moved_on == day:
            line = f"Moved to {proj['live'].strftime('%A')}. " + line
            kind = "moved"
    return {"day": n, "line": line, "projected_live_day": proj["live_day"], "kind": kind,
            "projected": proj['live'].strftime('%A'), "planned": p['live'].strftime('%A'), "late": proj["live_day"] - p["live_day"]}


def summary(tl=None):
    tl = tl or load()
    p, a = planned(tl), actual(tl)
    return {
        "planned_live_day": p["live_day"],
        "actual_live_day": a["live_day"],
        "planned_live": p["live"].isoformat(timespec="minutes"),
        "actual_live": a["live"].isoformat(timespec="minutes"),
        "approved": a["approved"].isoformat(timespec="minutes"),
        "sent": a["sent"].isoformat(timespec="minutes"),
        "causes": causes(tl),
        "bands": {d: band(tl, d) for d in tl["days"]},
    }


if __name__ == "__main__":
    print(json.dumps(summary(), indent=1))
