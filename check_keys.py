#!/usr/bin/env python3
"""Checks every sample call and its answer key against the labeling rules (tests/LABELING.md).

    python3 check_keys.py            # every call in sample/calls/ that has a key
    python3 check_keys.py S01 P02    # just these

Sample data. Exits 1 on any failure and prints each one.
"""
import datetime
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
CALLS = HERE / "sample" / "calls"
KEYS = HERE / "tests" / "keys"
LINE = re.compile(r"^(L\d{2,3})\| (.+?) \((.+?)\): (.+)$")

ONE_PER_CALL = ["site_custom", "approver", "compare_signoff", "first_agent", "live_date", "report"]
SOURCE_KINDS = ["product_docs", "competitor", "style_guide"]
ROLES = {"publish", "leads_and_deals", "sales_calls", "search_data"}
GOALS = {"comparison_answers", "refresh_old_posts", "industry_trends", "earn_mentions", "new_articles", "fix_site_errors"}
REPORT_KINDS = {"traffic_or_rankings", "leads_or_pipeline", "other"}
RISK_KINDS = {"access", "approval", "person_away", "no_owner", "deadline", "other"}


def read_call(path):
    text = path.read_text()
    head, lines = {}, {}
    attendees = []
    in_att = False
    for raw in text.splitlines():
        if raw.startswith("#"):
            body = raw[1:].strip()
            if body.startswith("attendees:"):
                in_att = True
                continue
            if in_att and "|" in body:
                parts = [p.strip() for p in body.split("|")]
                attendees.append({"name": parts[0], "company": parts[1], "title": parts[2] if len(parts) > 2 else ""})
                continue
            in_att = False
            if ":" in body:
                k, v = body.split(":", 1)
                head[k.strip()] = v.strip()
            continue
        if not raw.strip():
            continue
        m = LINE.match(raw)
        if not m:
            raise ValueError(f"bad line: {raw[:60]}")
        lid, name, who, words = m.groups()
        lines[lid] = {"speaker": name, "who": who, "words": words}
    return head, attendees, lines


def check(cid):
    errs = []
    call_path, key_path = CALLS / f"{cid}.txt", KEYS / f"{cid}.json"
    if not call_path.exists() or not key_path.exists():
        return [f"{cid}: call or key missing"]
    try:
        head, attendees, lines = read_call(call_path)
    except ValueError as e:
        return [f"{cid}: {e}"]
    key = json.loads(key_path.read_text())
    tools = {t["name"]: t for t in json.loads((HERE / "tools.json").read_text())["tools"]}
    ids = list(lines)
    want = [f"L{n:02d}" if n < 100 else f"L{n}" for n in range(1, len(ids) + 1)]
    if ids != want:
        errs.append("line ids are not L01 upward without gaps")
    n = len(ids)
    lo, hi = (100, 110) if cid == "S01" else (80, 110)
    if not lo <= n <= hi:
        errs.append(f"{n} lines, want {lo} to {hi}")
    for lid, ln in lines.items():
        w = len(ln["words"].split())
        if w > 32:
            errs.append(f"{lid} has {w} words (about 25 is the limit)")
    names = {a["name"] for a in attendees}
    for ln in lines.values():
        if ln["speaker"] not in {a["name"].split()[0] for a in attendees} | names:
            errs.append(f"speaker {ln['speaker']} is not an attendee")
            break
    if not head.get("date"):
        errs.append("no call date in the header")
    customer = {lid for lid, ln in lines.items() if ln["who"] != "Strategist"}
    blob = " ".join(ln["words"] for ln in lines.values()).lower()
    for bad in ["maintouch", "posthog", "mixpanel", "amplitude"]:
        if bad in blob:
            errs.append(f"the call says {bad}")

    def line_ok(item, field="acceptable_lines", need=True):
        ls = item.get(field, [])
        if need and not ls:
            errs.append(f"{item.get('slot')}: no {field}")
        for l in ls:
            if l not in lines:
                errs.append(f"{item.get('slot')}: {l} does not exist")
            elif l not in customer:
                errs.append(f"{item.get('slot')}: {l} is a strategist line")
        return ls

    facts = key.get("facts", [])
    for slot in ONE_PER_CALL:
        c = sum(1 for f in facts if f.get("slot") == slot)
        if c != 1:
            errs.append(f"{slot} appears {c} times, want once")
    for kind in SOURCE_KINDS:
        c = sum(1 for f in facts if f.get("slot") == "source" and f.get("kind") == kind)
        if c != 1:
            errs.append(f"source {kind} appears {c} times, want once")
    for f in facts:
        s = f.get("slot")
        if f.get("not_in_call"):
            line_ok(f, "evidence_lines", need=False)
            continue
        ls = line_ok(f)
        text = " ".join(lines[l]["words"] for l in ls if l in lines).lower()
        speakers = {lines[l]["speaker"] for l in ls if l in lines}
        if s == "tool":
            t = tools.get(f.get("tool"))
            if not t:
                errs.append(f"tool {f.get('tool')} is not in tools.json")
            elif t.get("never_in_sample"):
                errs.append(f"tool {f.get('tool')} is never used in the sample")
            if f.get("role") not in ROLES:
                errs.append(f"tool role {f.get('role')}")
            if t and f["tool"].split(" (")[0].split()[0].lower() not in text:
                errs.append(f"tool {f['tool']} is not named in its lines")
        elif s in ("approver", "compare_signoff"):
            p = f.get("person", "")
            first = p.split()[0].lower() if p else "?"
            titles = {a["title"].lower() for a in attendees if a["name"] == p}
            spoke = any(s == p or s.split()[0] == (p.split()[0] if p else "") for s in speakers)
            if first not in text and not spoke and not any(t and t in text for t in titles):
                errs.append(f"{s} {p} is not in its lines")
        elif s == "first_agent" and f.get("goal") not in GOALS:
            errs.append(f"goal {f.get('goal')}")
        elif s == "report" and f.get("kind") not in REPORT_KINDS:
            errs.append(f"report kind {f.get('kind')}")
        elif s == "risk" and f.get("kind") not in RISK_KINDS:
            errs.append(f"risk kind {f.get('kind')}")
        elif s == "source" and not isinstance(f.get("stale"), bool):
            errs.append("source without stale true or false")
        elif s == "live_date":
            try:
                datetime.date.fromisoformat(f.get("date", ""))
            except ValueError:
                errs.append(f"live date {f.get('date')}")
        elif s == "rule" and not f.get("rule"):
            errs.append("rule without its sentence")
        elif s == "site_custom" and not isinstance(f.get("value"), bool):
            errs.append("site_custom without true or false")
    for t in key.get("traps", []):
        if t.get("line") not in lines:
            errs.append(f"trap line {t.get('line')} does not exist")
    return [f"{cid}: {e}" for e in errs]


def main(argv):
    ids = argv or sorted(p.stem for p in KEYS.glob("*.json"))
    errs = []
    for cid in ids:
        errs += check(cid)
    for e in errs:
        print(e)
    print(f"checked {len(ids)} calls: {'ok' if not errs else str(len(errs)) + ' problems'}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
