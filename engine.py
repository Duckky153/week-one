"""Builds the page's data (site/data/run.json) from saved results: the featured call's AI read and how it compares
with the key (from score.py), the sample week (week.py), the CRM count, the listener's saved demo and the playbook.

Sample data. No model is called here. Every sentence comes from wording.json; read sentences are filled from the read
where it agrees with the key; where it does not, the key's sentence shows with a line saying what the read did.
"""
import csv
import re
import datetime as dt
import json
import pathlib
import sqlite3

import calls
import score
import week

HERE = pathlib.Path(__file__).resolve().parent
W = json.loads((HERE / "wording.json").read_text())
LESSONS = json.loads((HERE / "lessons.json").read_text())
FEATURED = "S01"
STEP_DONE = {"01": "kickoff_read", "02": "connections", "03": "approver", "04": "context", "05": "first_agent"}


def scored_version():
    lock = HERE / "lock.json"
    if lock.exists():
        return json.loads(lock.read_text()).get("scored_version")
    return None


def crm_count(competitor="Roadwise"):
    with open(HERE / "sample" / "crm" / "deals.csv") as f:
        rows = [r for r in csv.DictReader(l for l in f if not l.startswith("#"))]
    db = sqlite3.connect(":memory:")
    db.execute("create table deals (deal, stage, fleet, vehicles, competitor, source, created)")
    db.executemany("insert into deals values (:deal, :stage, :fleet, :vehicles, :competitor, :source, :created)", rows)
    sql = (HERE / "queries" / "pipeline.sql").read_text()
    open_deals, listing = db.execute(sql, {"competitor": competitor}).fetchone()
    db.close()
    return open_deals, listing


def week_text(step, date, table=None):
    t = W["week"][table or step]
    return t.get(date, t.get("*", ""))


def status_label(when, date):
    if when and when.date().isoformat() <= date:
        return "DONE " + when.strftime("%a").upper()
    return ""


def by_slot(items):
    out = {}
    for it in items:
        out.setdefault(it["slot"], []).append(it)
    return out


def answer_text(slot, ans):
    """The read's answer in plain words, for a state line."""
    if slot == "site_custom":
        return "it said the site is a named product" if ans is False else "it said the site is their own build"
    if slot.startswith("source"):
        return "it said the source is current" if ans is False else "it said the source is out of date"
    if slot == "live_date" and isinstance(ans, str):
        d = dt.date.fromisoformat(ans)
        return "it picked " + d.strftime("%a %b ") + str(d.day)
    if slot == "first_agent":
        return "it picked " + W["goals"].get(ans, str(ans))
    if slot == "report":
        return "it picked " + {"traffic_or_rankings": "traffic", "leads_or_pipeline": "leads and deals", "other": "something else"}.get(ans, str(ans))
    return "it named " + str(ans)


def read_state(item, call_lines):
    """The state line for a slot where the read and the key differ, or None."""
    v = item["verdict"]
    if v in ("missed", "confirm"):
        if item.get("state") == "confirm" or v == "confirm":
            return W["states"]["open_slot"].get(item.get("slot"), W["states"]["missed"])
        return W["states"]["missed_slot"].get(item.get("slot"), W["states"]["missed"])
    if v in ("wrong value", "made up"):
        line = item.get("line")
        text = W["states"]["wrong_plain"].format(answer=answer_text(item.get("slot", ""), item.get("read")))
        return text + (" (line " + line[1:] + ")." if line else ".")
    return None


def export(out_path=HERE / "site" / "data" / "run.json", quiet=False):
    call = calls.read(FEATURED)
    L = calls.by_id(call)
    version = scored_version()
    read, items, evidence, standin = score.page_items(version, FEATURED)
    S = by_slot(items)
    tl = week.load()
    act = week.actual(tl)
    plan = week.planned(tl)
    causes = week.causes(tl)
    open_deals, listing = crm_count()
    name_of = {a["name"]: a for a in call["attendees"]}

    def ref(line):
        if not line:
            return None
        l = L[line]
        a = name_of.get(l["speaker"], {})
        role = a.get("title", "")
        return f"Line {line[1:]} · {l['speaker'].split()[0]}, {role}" if role else f"Line {line[1:]}"

    def one(slot):
        return (S.get(slot) or [{}])[0]

    steps = []
    days = []
    causes_all = week.causes(tl)

    def band_line(b, date):
        # the headline for a day, worded without numbers; a lateness of more than one day keeps week.py's own line
        B = W["band"]
        if b.get("late", 0) > 1:
            return b["line"]
        if b["kind"] == "live":
            cause = next((W["band_cause"][c] for c in causes_all if c in W["band_cause"]), None)
            return B["live_late"].format(actual=b["actual"], cause=cause) if b["late"] == 1 and cause else B["live_on_plan"].format(actual=b["actual"])
        if b["kind"] == "moved":
            why = W["band_why"].get(tl["attention"].get(date) or "")
            return B["moved"].format(projected=b["projected"], why=why) if why else b["line"]
        return B["late" if b["kind"] == "late" else "on_plan"].format(projected=b["projected"])

    for date in tl["days"]:
        b = week.band(tl, date)
        days.append({"date": date, "label": dt.date.fromisoformat(date).strftime("%a").upper(), "band": band_line(b, date),
                     "attention": tl["attention"].get(date)})

    def done_at(n):
        if n == "06":
            return week.ts(tl["other"]["report"]["actual"])
        if n == "07":
            return act["live"]
        return act[STEP_DONE[n]]

    # what each step shows, per day
    for n, spec in W["steps"].items():
        by_day = {}
        for date in tl["days"]:
            v = {"status": status_label(done_at(n), date), "done": bool(status_label(done_at(n), date)), "lines": [], "proof": []}
            v["day_line"] = week_text(n, date)
            if n == "01":
                # counted from the scored items: a repeated line is not a second item, and a miss is said
                found = sum(1 for it in items if it["verdict"] == "found")
                open_slots = {f["slot"] for f in read["facts"] if f.get("state") == "confirm"}
                missed = [it for it in items if it["verdict"] == "missed"]
                left_open = [it for it in missed if it["slot"] in open_slots]
                missed_out = [it for it in missed if it["slot"] not in open_slots]
                key = "01_scored" if missed_out else ("01_scored_open" if left_open else "01_scored_all")
                v["problem"] = W["read"][key].format(found=found, open=len(left_open), missed=len(missed_out))

                def step_of(it):
                    if it["slot"] in W["slot_step"]:
                        return W["slot_step"][it["slot"]]
                    for other in items:   # a risk line belongs to the step whose answer holds that line
                        if other is not it and set(other.get("key_lines") or []) & set(it.get("key_lines") or []) and other["slot"] in W["slot_step"]:
                            return W["slot_step"][other["slot"]]
                    return None

                def item_name(it):
                    nm = W["slot_name"].get(it["slot"], it["slot"])
                    return nm + (", line " + it["key_lines"][0][1:] if it["slot"] == "risk" and it.get("key_lines") else "")
                for it in left_open + missed_out:
                    st = step_of(it)
                    tag = (W["open_tag"] if it in left_open else W["missed_tag"]).format(n=st) if st else ""
                    v["proof"].append({"text": item_name(it), "tag": tag, "miss": it in missed_out, "goto": st})
            elif n == "02":
                it = one("site_custom")
                v["problem"] = W["read"]["02_custom"]
                v["lines"] = [it.get("line")] if it.get("verdict") == "found" else it.get("key_lines", [])[:2]
                misses = [x for x in S.get("tool", []) + S.get("site_custom", []) if x["verdict"] in ("missed", "made up", "wrong value")]
                v["read_state"] = W["states"]["many"].format(n=len(misses)) if len(misses) > 1 else (read_state(misses[0], L) if misses else None)
            elif n == "03":
                it = one("approver")
                flagged = {f["line"] for f in read["facts"] if f["slot"] == "risk" and f.get("state") == "settled"}
                for f in read["facts"]:
                    if f["slot"] == "risk":
                        flagged.update(f.get("evidence", []))
                ev = evidence.get("approver", [])
                overlap = sorted(set(ev) & flagged, key=lambda x: int(x[1:]))
                after = date >= "2026-11-19"
                v["problem"] = W["read"]["03_none_after"] if after else W["read"]["03_none"] + " " + W["week"]["03_problem_extra"].get(date, "")
                v["problem"] = v["problem"].strip()
                if it.get("verdict") == "right not in the call" and overlap:
                    v["lines"] = overlap
                else:
                    v["lines"] = ev
                    if it.get("verdict") == "made up":
                        v["read_state"] = W["states"]["wrong"].format(answer=it.get("read"), n=(it.get("line") or "?")[1:])
                    elif it.get("verdict") == "confirm":
                        v["read_state"] = W["states"]["confirm"].format(question="who approves pages?")
                    else:
                        v["read_state"] = W["states"]["missed"]
            elif n == "04":
                src = next((x for x in S.get("source:competitor", [])), {})
                v["problem"] = W["read"]["04_stale"].format(kind=W["source_names"]["competitor"])
                v["lines"] = [src.get("line")] if src.get("verdict") == "found" else src.get("key_lines", [])[:1]
                rows = []
                cs = one("compare_signoff")
                who = (cs.get("value") or "").split()[0] if cs.get("value") else "Wes"
                cs_line = cs.get("line") if cs.get("verdict") == "found" else (cs.get("key_lines") or [None])[0]
                rows.append({"text": W["read"]["04_signoff"].format(name=who), "tag": (("AI LEFT THIS OPEN" if cs.get("state") == "confirm" else "MISSED") + (" · LINE " + cs_line[1:] if cs_line else "")) if cs.get("verdict") != "found" else "LINE " + cs_line[1:],
                             "miss": cs.get("verdict") != "found"})
                rule_facts = [f for f in read["facts"] if f["slot"] == "rule" and f.get("state") == "settled"]
                theirs = all((f.get("draft") or {}).get("shown_source", "their words") == "their words" for f in rule_facts)
                if rule_facts:
                    rows.append({"head": "Rules, in their words" if theirs else "Rules"})
                for f in rule_facts:
                    d = f.get("draft") or {}
                    own = d.get("shown_source", "their words") == "their words"
                    shown = L[f["line"]]["words"].replace('"', "\u2018", 1).replace('"', "\u2019", 1) if own else d.get("shown")
                    rows.append({"quote": f"\u201c{shown}\u201d" if own else shown, "n": f["line"][1:]})
                for x in S.get("rule", []):
                    if x["verdict"] == "missed":
                        rows.append({"quote": x.get("value") or "", "n": (x.get("key_lines") or ["L?"])[0][1:], "miss": True})
                for x in S.get("legal_claim", []):
                    if x["verdict"] == "found":
                        rows.append({"text": W["read"]["04_legal"].format(n=x["line"][1:]), "tag": ""})
                    elif x["verdict"] == "missed":
                        rows.append({"text": W["read"]["04_legal"].format(n=x["key_lines"][0][1:]), "tag": "MISSED", "miss": True})
                v["proof"] = rows
                # misses already marked in the proof block (sign-off, rules, legal) are not repeated in a state line
                misses = [x for x in S.get("source:competitor", []) if x["verdict"] in ("missed", "made up", "wrong value", "confirm")]
                v["read_state"] = W["states"]["many"].format(n=len(misses)) if len(misses) > 1 else (read_state(misses[0], L) if misses else None)
            elif n == "05":
                it = one("first_agent")
                goal = it.get("value") or "comparison_answers"
                v["problem"] = W["read"]["05"].format(goal=W["goals"][goal])
                v["lines"] = [it.get("line")] if it.get("verdict") == "found" else it.get("key_lines", [])[:1]
                v["read_state"] = read_state(it, L) if it.get("verdict") != "found" else None
                if week.ts(tl["inputs"]["crm_read"]["actual"]).date().isoformat() <= date:
                    v["proof"] = [{"text": f"{listing} of {open_deals} open deals list Roadwise.", "tag": "FROM CRM"}]
            elif n == "06":
                it = one("report")
                kind = it.get("value") or "traffic_or_rankings"
                v["problem"] = W["read"][f"06_{kind}"]
                v["lines"] = [it.get("line")] if it.get("verdict") == "found" else it.get("key_lines", [])[:1]
                v["read_state"] = read_state(it, L) if it.get("verdict") != "found" else None
            elif n == "07":
                it = one("live_date")
                when = dt.date.fromisoformat(it.get("value") or "2026-11-19")
                v["lines"] = [it.get("line")] if it.get("verdict") == "found" else it.get("key_lines", [])[:1]
                v["read_state"] = read_state(it, L) if it.get("verdict") != "found" else None
                v["problem"] = W["week"]["07_problem"].get(date) or W["read"]["07_planned"].format(weekday=when.strftime("%a"))
                if date == tl["days"][-1]:
                    v["problem"] = " ".join(W["cause_lines"][c] for c in causes) or W["week"]["07_problem"][date]
                    v["proof"] = listener_proof(act)
                    v["notes"] = [LESSONS["kinds"][k]["note"] for k in playbook(causes)[:4]]
            for k in ("problem", "day_line", "read_state"):
                if v.get(k):
                    v[k] = re.sub(r"(\d) (am|pm)\b", "\\1\u00a0\\2", v[k])
            v["maybe_lines"] = []
            slot_for = {"02": "site_custom", "03": "approver", "05": "first_agent", "06": "report", "07": "live_date"}.get(n)
            for x in (S.get(slot_for, []) if slot_for else []):
                if x["verdict"] in ("missed", "confirm") and x.get("maybe_line"):
                    v["maybe_lines"] = [x["maybe_line"]]
            v["ref_line"] = (v["lines"] or [None])[0]
            v["ref"] = ref(v["ref_line"]) if not (n == "07" and date == tl["days"][-1]) else None   # Friday's panel leads with the event
            by_day[date] = v
        steps.append({"n": n, "name": spec["name"], "platform": spec["platform"], "by_day": by_day})

    sc = scored_totals(version)
    data = {
        "note": "Sample data. Built by engine.py from saved runs; no model is called by the page.",
        "customer": W["customer"], "what": W["what"], "week_label": W["week_label"], "open_day": W["open_day"], "standin": standin,
        "call": {"head": W["call_head"], "lines": [{"id": l["id"], "speaker": "Strategist" if l["who"] == "Strategist" else l["speaker"].split()[0], "words": l["words"]} for l in call["lines"]]},
        "days": days, "steps": steps,
        "score": {"line": W["score"].format(**sc) if sc else "Scored after the lock.", "link": W["tested_link"]},
        "week": {"planned_live_day": plan["live_day"], "actual_live_day": act["live_day"], "causes": causes},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=1))
    write_playbook(causes, call)
    if not quiet:
        print(f"wrote {out_path.name}" + (" (the key stands in for the AI read)" if standin else f" from {version}"))
    return data


def write_playbook(causes, call):
    L = calls.by_id(call)
    order = playbook(causes)
    lines = ["# Playbook for the next customer", "", "Sample data. Picked by code from a fixed list (`lessons.json`), by what happened in Northpane's sample week.",
             "Each note says the step it came from and the customer's own line.", ""]
    for i, k in enumerate(order, start=1):
        spec = LESSONS["kinds"][k]
        lines.append(f"{i}. **{spec['note']}** (step {spec['step']})")
        for lid in LESSONS["week"]["lines"][k]:
            l = L[lid]
            lines.append(f"   - {lid[1:]}, {l['speaker']}: \"{l['words']}\"")
        lines.append("")
    (HERE / "PLAYBOOK.md").write_text("\n".join(lines))


def playbook(causes):
    """The week's notes in order: the kind on the critical path first, then by step number."""
    happened = LESSONS["week"]["happened"]
    gates = sorted([k for k in happened if LESSONS["kinds"][k].get("gate")], key=lambda k: (0 if k == "no_approver" and "approver" in causes else 1, LESSONS["kinds"][k]["step"]))
    rest = sorted([k for k in happened if k not in gates], key=lambda k: LESSONS["kinds"][k]["step"])
    return gates + rest


def listener_proof(act):
    payload = (HERE / "sample" / "release" / "event.json").read_text()
    hm = lambda x: f"{x.hour % 12 or 12}:{x.minute:02d}"
    rows = [{"text": "Approval received. Signature and time checked.", "tag": hm(act["approved"])},
            {"text": "/compare/northpane-vs-roadwise", "tag": "LIVE", "code": True},
            {"payload": payload}]
    return rows


def scored_totals(version):
    if not version:
        return None
    files = sorted((HERE / "runs" / version).glob("scores-10-calls.json"))
    if not files:
        return None
    t = json.loads(files[0].read_text())["total"]
    return {"found": t["found"], "keyed": t["keyed"], "made_up": t["made_up"], "calls": 10}


if __name__ == "__main__":
    export()
