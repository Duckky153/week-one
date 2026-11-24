#!/usr/bin/env python3
"""Scores a saved AI read against the answer keys (the only code that opens tests/keys/).

    python3 score.py <version> S01 S02 ...      # prints the counts and writes runs/<version>/scores.json

Found: the key has the fact and the read settled the same value. Made up: the read settled a fact the key does not
have, or the right slot with a wrong value. Missed: keyed and not settled (Confirm counts as missed, never as found).
Right line: a found fact whose line is one the key accepts. Right "not in the call": a slot the key marks not in the
call that the read left open.
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
KEYS = HERE / "tests" / "keys"
RUNS = HERE / "runs"
SINGLE = {"approver": "person", "compare_signoff": "person", "first_agent": "goal", "live_date": "date", "report": "kind", "site_custom": "value"}


def single_key(f):
    return f["slot"] if f["slot"] != "source" else f"source:{f['kind']}"


def value_of(f):
    if f["slot"] == "source":
        return f.get("stale")
    return f.get(SINGLE.get(f["slot"], ""))


def score_call(key, read):
    out = {"found": 0, "keyed": 0, "made_up": 0, "missed": 0, "right_line": 0, "nic_keyed": 0, "nic_right": 0, "confirms": 0,
           "items": [], "maybe_wrong": 0}
    facts = read.get("facts", [])

    def item(slot, verdict, **kw):
        out["items"].append({"slot": slot, "verdict": verdict, **kw})

    # one-per-call slots
    rk = {single_key(f): f for f in facts if f["slot"] in SINGLE or f["slot"] == "source"}
    for kf in key["facts"]:
        if kf["slot"] not in SINGLE and kf["slot"] != "source":
            continue
        sk = single_key(kf)
        rf = rk.get(sk, {"state": "not_in_call"})
        if kf.get("not_in_call"):
            out["nic_keyed"] += 1
            if rf["state"] == "settled":
                out["made_up"] += 1
                item(sk, "made up", read=value_of(rf), line=rf.get("line"), key_lines=kf.get("evidence_lines", []))
            elif rf["state"] == "not_in_call":
                out["nic_right"] += 1
                item(sk, "right not in the call", key_lines=kf.get("evidence_lines", []))
            else:
                out["confirms"] += 1
                item(sk, "confirm", maybe_line=rf.get("maybe_line"), key_lines=kf.get("evidence_lines", []))
            continue
        out["keyed"] += 1
        if rf["state"] == "settled":
            if value_of(rf) == value_of(kf):
                out["found"] += 1
                ok = rf.get("line") in kf.get("acceptable_lines", []) or (kf["slot"] == "site_custom" and kf.get("value") is False)
                out["right_line"] += ok
                item(sk, "found", value=value_of(kf), line=rf.get("line"), right_line=ok, key_lines=kf.get("acceptable_lines", []))
            else:
                out["made_up"] += 1
                item(sk, "wrong value", read=value_of(rf), value=value_of(kf), line=rf.get("line"), key_lines=kf.get("acceptable_lines", []))
        else:
            out["missed"] += 1
            if rf["state"] == "confirm":
                out["confirms"] += 1
                if rf.get("maybe_line") and rf["maybe_line"] not in kf.get("acceptable_lines", []):
                    out["maybe_wrong"] += 1
            item(sk, "missed", state=rf["state"], value=value_of(kf), maybe_line=rf.get("maybe_line"), key_lines=kf.get("acceptable_lines", []))

    # tools
    fam = lambda n: (n.split(" (")[0][:-4] if n.split(" (")[0].endswith(" CMS") else n.split(" (")[0])
    key_tools = {(fam(f["tool"]), f["role"]): f for f in key["facts"] if f["slot"] == "tool" and not f.get("not_in_call")}
    read_tools = [f for f in facts if f["slot"] == "tool" and f["state"] == "settled"]
    for f in read_tools:
        kf = key_tools.get((fam(f["tool"]), f["role"]))
        if kf:
            ok = f["line"] in kf["acceptable_lines"]
            out["found"] += 1
            out["right_line"] += ok
            item("tool", "found", value=f"{f['tool']} ({f['role']})", line=f["line"], right_line=ok, key_lines=kf["acceptable_lines"])
        else:
            out["made_up"] += 1
            item("tool", "made up", read=f"{f['tool']} ({f['role']})", line=f["line"])
    hit = {(fam(f["tool"]), f["role"]) for f in read_tools}
    for (t, r), kf in key_tools.items():
        out["keyed"] += 1
        if (t, r) not in hit:
            out["missed"] += 1
            item("tool", "missed", value=f"{t} ({r})", key_lines=kf["acceptable_lines"])
    for kf in key["facts"]:
        if kf["slot"] == "tool" and kf.get("not_in_call"):
            out["nic_keyed"] += 1
            if not any(f["role"] == kf["role"] for f in read_tools):
                out["nic_right"] += 1

    # lines: rules, risks, legal claims
    for slot in ("rule", "risk", "legal_claim"):
        keyed = [f for f in key["facts"] if f["slot"] == slot]
        got = [f for f in facts if f["slot"] == slot and f["state"] == "settled"]
        used = set()
        for f in got:
            lines = set(f.get("evidence") or [f["line"]])
            match = next((i for i, kf in enumerate(keyed) if lines & set(kf["acceptable_lines"])), None)
            if match is None:
                out["made_up"] += 1
                item(slot, "made up", line=f["line"])
            elif match in used:
                item(slot, "duplicate", line=f["line"])
            elif slot == "risk" and f.get("kind") != keyed[match].get("kind"):
                used.add(match)
                out["made_up"] += 1
                item(slot, "wrong value", read=f.get("kind"), value=keyed[match].get("kind"), line=f["line"], key_lines=keyed[match]["acceptable_lines"])
            else:
                used.add(match)
                out["found"] += 1
                ok = f["line"] in keyed[match]["acceptable_lines"]
                out["right_line"] += ok
                item(slot, "found", line=f["line"], right_line=ok, key_lines=keyed[match]["acceptable_lines"], value=keyed[match].get("kind") or keyed[match].get("rule"))
        for i, kf in enumerate(keyed):
            out["keyed"] += 1
            if i not in used:
                out["missed"] += 1
                item(slot, "missed", key_lines=kf["acceptable_lines"], value=kf.get("kind") or kf.get("rule"))
    return out


def key_as_read(key):
    """The answer key in the read's shape: the stand-in the page shows until the scored run exists (with a banner)."""
    facts = []
    for f in key["facts"]:
        g = {k: v for k, v in f.items() if k not in ("acceptable_lines", "evidence_lines", "not_in_call", "never_say")}
        if f.get("not_in_call"):
            if f["slot"] == "tool":
                continue
            g["state"] = "not_in_call"
        else:
            g["state"] = "settled"
            g["line"] = f["acceptable_lines"][0]
            if f["slot"] in ("rule", "risk", "legal_claim"):
                g["evidence"] = f["acceptable_lines"]
            if f["slot"] == "rule":
                g["draft"] = {"shown": f["rule"], "shown_source": "writer", "held": []}
        facts.append(g)
    return {"call": key["call"], "version": "stand-in", "state": "read", "facts": facts}


def page_items(version, call="S01"):
    """For the page: the saved read of one call, and how each slot compares with the key. Stand-in when there is no read."""
    key = json.loads((KEYS / f"{call}.json").read_text())
    rp = RUNS / version / f"{call}.json" if version else None
    if rp and rp.exists():
        read = json.loads(rp.read_text())
        standin = False
    else:
        read = key_as_read(key)
        standin = True
    s = score_call(key, read)
    evidence = {single_key(f): f.get("evidence_lines", []) for f in key["facts"] if f.get("not_in_call")}
    return read, s["items"], evidence, standin


def main(argv):
    if len(argv) < 2:
        print("usage: python3 score.py <version> <call id> [<call id> ...]")
        return 2
    version, ids = argv[0], argv[1:]
    per, total = {}, {}
    for cid in ids:
        rp = RUNS / version / f"{cid}.json"
        if not rp.exists():
            print(f"{cid}: no saved read for {version}; not scored")
            return 1
        s = score_call(json.loads((KEYS / f"{cid}.json").read_text()), json.loads(rp.read_text()))
        per[cid] = s
        for k, v in s.items():
            if isinstance(v, int):
                total[k] = total.get(k, 0) + v
    out = {"version": version, "calls": ids, "total": total, "per_call": per}
    (RUNS / version).mkdir(parents=True, exist_ok=True)
    name = "scores-" + "-".join(ids) + ".json" if len(ids) < 3 else f"scores-{len(ids)}-calls.json"
    (RUNS / version / name).write_text(json.dumps(out, indent=1))
    t = total
    print(f"{version}: found {t['found']} of {t['keyed']} setup items; made up {t['made_up']}; missed {t['missed']}; "
          f"right line {t['right_line']} of {t['found']}; right 'not in the call' {t['nic_right']} of {t['nic_keyed']}; "
          f"confirms {t['confirms']}; wrong 'maybe here' {t['maybe_wrong']}")
    for cid, s in per.items():
        print(f"  {cid}: found {s['found']}/{s['keyed']}, made up {s['made_up']}, right line {s['right_line']}/{s['found']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
