"""The AI read of one kickoff call: builds the fixed requests (questions.json), sends them through jev_check (or
replays saved answers), and settles each slot by code's rules. Writes nothing a model typed: every quote is the whole
line, copied by id.

A slot ends in one of three states: settled (value and line), confirm (an open question, with the top line as "maybe
here"), or not in the call. This file never opens the answer keys.
"""
import itertools
import json
import pathlib
import re

import calls
import jev_check

HERE = pathlib.Path(__file__).resolve().parent
Q = json.loads((HERE / "questions.json").read_text())
R = Q["read"]


# ---------------------------------------------------------------- helpers

def noul(qtext):
    return {"type": "noul", "instructions": qtext}


def choice(qtext, options):
    crit = options if isinstance(options, dict) else {o: None for o in options}
    return {"type": "choice", "instructions": qtext, "criteria": crit}


def lo(a, b, qid):
    """The less favourable read when a yes is needed: the lower probability."""
    try:
        return min(a["answers"][qid]["noul"], b["answers"][qid]["noul"])
    except (KeyError, TypeError):
        return None


def hi(a, b, qid):
    try:
        return max(a["answers"][qid]["noul"], b["answers"][qid]["noul"])
    except (KeyError, TypeError):
        return None


def prob(ans):
    c = ans.get("choice")
    return (ans.get("probabilities") or {}).get(c, ans.get("confidence", 0)) or 0


def pick(a, b, qid, bar):
    """The option both reads chose at or above the bar, else None. Also returns read one's top option (for "maybe here")."""
    try:
        x, y = a["answers"][qid], b["answers"][qid]
    except (KeyError, TypeError):
        return None, None
    top = x.get("choice")
    if x.get("choice") == y.get("choice") and min(prob(x), prob(y)) >= bar:
        return x["choice"], top
    return None, top


def in_line(line, words):
    t = line["words"].lower()
    return any(w and w.lower() in t for w in words)


# ---------------------------------------------------------------- request 1: read

def candidates(call):
    ppl = calls.people(call)
    dts = calls.dates_found(call)
    tls = calls.tools_found(call)
    phrases = [p.lower() for p in Q["site_phrases"]]
    site = [l["id"] for l in call["lines"] if l["customer"] and any(p in l["words"].lower() for p in phrases)]
    site += [lid for t in tls if "publish" in t["roles"] for lid in t["lines"]]
    site = sorted(set(site), key=lambda x: int(x[1:]))
    return {"people": ppl, "dates": dts, "tools": tls, "site_lines": site}


def read_request(call, cand):
    lines = [l["id"] for l in call["lines"] if l["customer"]]   # since wk-q2.1: line picks offer customer lines only
    qs = {}
    ppl = [p["label"] for p in cand["people"]]
    for k in ("approver_said", "approver_in_list", "first_said", "date_said", "report_said", "compare_said", "site_custom"):
        qs[k] = noul(R[k]["q"])
    if len(ppl) >= 2:
        qs["approver_who"] = choice(R["approver_who"]["q"], ppl)
        qs["compare_who"] = choice(R["compare_who"]["q"], ppl)
    qs["approver_line"] = choice(R["approver_line"]["q"], lines)
    qs["first_goal"] = choice(R["first_goal"]["q"], Q["options"]["goals"])
    qs["first_line"] = choice(R["first_line"]["q"], lines)
    if cand["dates"]:
        qs["date_in_list"] = noul(R["date_in_list"]["q"])
        if len(cand["dates"]) >= 2:
            qs["date_which"] = choice(R["date_which"]["q"], [d["key"] for d in cand["dates"]])
    qs["report_kind"] = choice(R["report_kind"]["q"], Q["options"]["report_kinds"])
    qs["report_line"] = choice(R["report_line"]["q"], lines)
    qs["compare_line"] = choice(R["compare_line"]["q"], lines)
    if len(cand["site_lines"]) >= 2:
        qs["site_custom_line"] = choice(R["site_custom_line"]["q"], cand["site_lines"])
    for k, desc in R["src"]["kinds"].items():
        qs[f"src_{k}_said"] = noul(R["src"]["said"]["q"].format(kind=desc))
        qs[f"src_{k}_line"] = choice(R["src"]["line"]["q"].format(kind=desc), lines)
        qs[f"src_{k}_stale"] = noul(R["src"]["stale"]["q"].format(kind=desc))
    for t in cand["tools"]:
        for role in t["roles"]:
            qid = tool_id(t["tool"], role)
            qs[qid] = noul(R["tool"]["q"].format(role=R["tool"]["roles"][role], tool=t["tool"]))
            if len(t["lines"]) >= 2:
                qs[qid + "_line"] = choice(R["tool_line"]["q"].format(role=R["tool"]["roles"][role], tool=t["tool"]), t["lines"])
    for l in call["lines"]:
        if l["customer"]:
            for kind, spec in R["per_line"].items():
                qs[f"{l['id']}_{kind}"] = noul(spec["q"].format(L=l["id"]))
    state = {"call": calls.state_text(call), "people": "\n".join(ppl), "dates": "\n".join(d["key"] for d in cand["dates"])}
    return {"model": jev_check.MODEL, "state": state, "questions": qs}


def tool_id(tool, role):
    return "tool_" + re.sub(r"[^a-z0-9]+", "_", tool.lower()).strip("_") + "_" + role


def settle_read(call, cand, a, b):
    L = calls.by_id(call)
    ppl = {p["label"]: p for p in cand["people"]}
    out = {"facts": [], "open": [], "lines": {}}

    def fact(**kw):
        out["facts"].append(kw)

    def person_slot(slot, said, who_q, line_q, need_in_list):
        s = lo(a, b, said)
        if s is None or s < R[said]["yes"]:
            fact(slot=slot, state="not_in_call", p=s)
            return
        if need_in_list and (lo(a, b, "approver_in_list") or 0) < R["approver_in_list"]["yes"]:
            fact(slot=slot, state="confirm", reason="someone not on the list", p=s)
            return
        who, _ = pick(a, b, who_q, R[who_q]["pick"]) if who_q in a["answers"] else (list(ppl)[0] if len(ppl) == 1 else None, None)
        line, top = pick(a, b, line_q, R[line_q]["pick"])
        p = ppl.get(who)
        if p and line and (in_line(L[line], [p["first"], p["title"]]) or L[line]["speaker"] == p["first"] or L[line]["speaker"] == p["key"]):
            fact(slot=slot, state="settled", person=p["key"], line=line)
        else:
            fact(slot=slot, state="confirm", maybe_line=line or top, p=s)

    person_slot("approver", "approver_said", "approver_who", "approver_line", True)
    person_slot("compare_signoff", "compare_said", "compare_who", "compare_line", False)

    s = lo(a, b, "first_said")
    if s is None or s < R["first_said"]["yes"]:
        fact(slot="first_agent", state="not_in_call", p=s)
    else:
        goal, _ = pick(a, b, "first_goal", R["first_goal"]["pick"])
        line, top = pick(a, b, "first_line", R["first_line"]["pick"])
        fact(**({"slot": "first_agent", "state": "settled", "goal": goal, "line": line} if goal and line else
                {"slot": "first_agent", "state": "confirm", "maybe_line": line or top}))

    s = lo(a, b, "date_said")
    if s is None or s < R["date_said"]["yes"] or not cand["dates"]:
        fact(slot="live_date", state="not_in_call", p=s)
    elif (lo(a, b, "date_in_list") or 0) < R["date_in_list"]["yes"]:
        fact(slot="live_date", state="confirm")
    else:
        if len(cand["dates"]) == 1:
            key = cand["dates"][0]["key"]
        else:
            key, _ = pick(a, b, "date_which", R["date_which"]["pick"])
        d = next((x for x in cand["dates"] if x["key"] == key), None)
        fact(**({"slot": "live_date", "state": "settled", "date": d["date"], "line": d["line"]} if d else {"slot": "live_date", "state": "confirm"}))

    s = lo(a, b, "report_said")
    if s is None or s < R["report_said"]["yes"]:
        fact(slot="report", state="not_in_call", p=s)
    else:
        kind, _ = pick(a, b, "report_kind", R["report_kind"]["pick"])
        line, top = pick(a, b, "report_line", R["report_line"]["pick"])
        fact(**({"slot": "report", "state": "settled", "kind": kind, "line": line} if kind and line else
                {"slot": "report", "state": "confirm", "maybe_line": line or top}))

    yes, no = R["site_custom"]["yes"], R["site_custom"]["no"]
    s_lo, s_hi = lo(a, b, "site_custom"), hi(a, b, "site_custom")
    if s_lo is not None and s_lo >= yes:
        if len(cand["site_lines"]) == 1:
            line = cand["site_lines"][0]
        else:
            line, top = pick(a, b, "site_custom_line", R["site_custom_line"]["pick"]) if "site_custom_line" in a["answers"] else (None, None)
        fact(**({"slot": "site_custom", "state": "settled", "value": True, "line": line} if line else {"slot": "site_custom", "state": "confirm"}))
    elif s_hi is not None and s_hi <= no:
        fact(slot="site_custom", state="settled", value=False, line=None)
    else:
        fact(slot="site_custom", state="confirm")

    for k in R["src"]["kinds"]:
        s = lo(a, b, f"src_{k}_said")
        if s is None or s < R["src"]["said"]["yes"]:
            fact(slot="source", kind=k, state="not_in_call", p=s)
            continue
        line, top = pick(a, b, f"src_{k}_line", R["src"]["line"]["pick"])
        st_lo, st_hi = lo(a, b, f"src_{k}_stale"), hi(a, b, f"src_{k}_stale")
        stale = True if st_lo is not None and st_lo >= R["src"]["stale"]["yes"] else False if st_hi is not None and st_hi <= R["src"]["stale"]["no"] else None
        if line and stale is not None:
            fact(slot="source", kind=k, state="settled", stale=stale, line=line)
        else:
            fact(slot="source", kind=k, state="confirm", maybe_line=line or top)

    listed_roles = set()
    for t in cand["tools"]:
        for role in t["roles"]:
            qid = tool_id(t["tool"], role)
            p_lo, p_hi = lo(a, b, qid), hi(a, b, qid)
            if p_lo is not None and p_lo >= R["tool"]["yes"]:
                line = t["lines"][0] if len(t["lines"]) == 1 else pick(a, b, qid + "_line", R["tool_line"]["pick"])[0]
                if line:
                    fact(slot="tool", tool=t["tool"], role=role, state="settled", line=line)
                    listed_roles.add(role)
                else:
                    fact(slot="tool", tool=t["tool"], role=role, state="confirm", maybe_line=t["lines"][0])
            elif p_hi is not None and p_hi <= R["tool"]["no"]:
                continue
            else:
                fact(slot="tool", tool=t["tool"], role=role, state="confirm", maybe_line=t["lines"][0])
    for role in ("publish", "leads_and_deals", "sales_calls"):
        if role not in listed_roles:
            out["open"].append({"slot": "tool", "role": role, "state": "not_in_call"})
    if any(f["slot"] == "site_custom" and f.get("value") is True for f in out["facts"]):
        out["open"] = [o for o in out["open"] if o["role"] != "publish"]

    for l in call["lines"]:
        if not l["customer"]:
            continue
        row = {}
        for kind in R["per_line"]:
            row[kind] = lo(a, b, f"{l['id']}_{kind}")
        out["lines"][l["id"]] = row
    return out


# ---------------------------------------------------------------- request 2: settle

def flagged(read, kind):
    spec = R["per_line"][kind]
    return [lid for lid, row in read["lines"].items() if row.get(kind) is not None and row[kind] >= spec["maybe"]]


def settle_request(call, read):
    rules, risks = flagged(read, "rule"), flagged(read, "risk")
    S = Q["settle"]
    qs = {}
    for lid in rules:
        qs[f"{lid}_changed"] = noul(S["changed"]["q"].format(L=lid))
    for x, y in itertools.combinations(rules, 2):
        qs[f"merge_rule_{x}_{y}"] = noul(S["merge_rules"]["q"].format(A=x, B=y))
    for lid in risks:
        qs[f"{lid}_kind"] = choice(S["kind"]["q"].format(L=lid), Q["options"]["risk_kinds"])
    for x, y in itertools.combinations(risks, 2):
        qs[f"merge_risk_{x}_{y}"] = noul(S["merge_risks"]["q"].format(A=x, B=y))
    if not qs:
        return None
    return {"model": jev_check.MODEL, "state": {"call": calls.state_text(call)}, "questions": qs}


def settle_lines(call, read, a, b):
    S, P = Q["settle"], R["per_line"]
    num = lambda lid: int(lid[1:])
    rules = [lid for lid, row in read["lines"].items() if (row.get("rule") or 0) >= P["rule"]["yes"]]
    maybe_rules = [lid for lid, row in read["lines"].items() if P["rule"]["maybe"] <= (row.get("rule") or 0) < P["rule"]["yes"]]
    if a is not None:
        rules = [lid for lid in rules if (hi(a, b, f"{lid}_changed") or 0) < S["changed"]["drop"]]
        groups = []
        for lid in sorted(rules, key=num):
            for g in groups:
                if any((lo(a, b, f"merge_rule_{min(x, lid, key=num)}_{max(x, lid, key=num)}") or 0) >= S["merge_rules"]["yes"] for x in g):
                    g.append(lid)
                    break
            else:
                groups.append([lid])
    else:
        groups = [[lid] for lid in rules]
    rule_facts = [{"slot": "rule", "state": "settled", "line": max(g, key=num), "evidence": sorted(g, key=num)} for g in groups]
    risks = [lid for lid, row in read["lines"].items() if (row.get("risk") or 0) >= P["risk"]["yes"]]
    risk_facts = []
    for lid in sorted(risks, key=num):
        kind = pick(a, b, f"{lid}_kind", S["kind"]["pick"])[0] if a is not None else None
        kind = kind or "other"
        dup = None
        for f in risk_facts:
            x, y = sorted([f["line"], lid], key=num)
            if a is not None and (lo(a, b, f"merge_risk_{x}_{y}") or 0) >= S["merge_risks"]["yes"]:   # since wk-q2.1: whatever the kind
                dup = f
        if dup:
            dup["evidence"].append(lid)
        else:
            risk_facts.append({"slot": "risk", "state": "settled", "kind": kind, "line": lid, "evidence": [lid]})
    legal = [{"slot": "legal_claim", "state": "settled", "line": lid} for lid, row in read["lines"].items() if (row.get("legal") or 0) >= P["legal"]["yes"]]
    legal_confirm = [lid for lid, row in read["lines"].items() if P["legal"]["maybe"] <= (row.get("legal") or 0) < P["legal"]["yes"]]
    return rule_facts, risk_facts, legal, {"maybe_rules": maybe_rules, "maybe_legal": legal_confirm}


# ---------------------------------------------------------------- one call

def run(call_id, version, live=False, tag="read"):
    call = calls.read(call_id)
    cand = candidates(call)
    req1 = read_request(call, cand)
    a, b, meta1 = jev_check.two_reads(req1, version, f"{call_id}-read", tag, live)
    if a is None:
        return {"call": call_id, "version": version, "state": "not read", "missing": [meta1["fingerprint"]]}
    read = settle_read(call, cand, a, b)
    req2 = settle_request(call, read)
    a2 = b2 = None
    meta2 = None
    if req2:
        a2, b2, meta2 = jev_check.two_reads(req2, version, f"{call_id}-settle", tag, live)
        if a2 is None:
            return {"call": call_id, "version": version, "state": "not settled", "missing": [meta2["fingerprint"]]}
    rules, risks, legal, maybes = settle_lines(call, read, a2, b2)
    facts = read["facts"] + rules + risks + legal
    return {"call": call_id, "version": version, "state": "read", "facts": facts, "open": read["open"], "maybes": maybes,
            "per_line": read["lines"], "fingerprints": [meta1["fingerprint"]] + ([meta2["fingerprint"]] if meta2 else []),
            "tokens": sum(x["input_tokens"] for x in (a, b, a2, b2) if x)}


def request_count(call_id):
    call = calls.read(call_id)
    return 4  # read and settle, two reads each


if __name__ == "__main__":
    import sys
    cid = sys.argv[1] if len(sys.argv) > 1 else "S01"
    call = calls.read(cid)
    body = read_request(call, candidates(call))
    chars = len(json.dumps(body))
    print(f"{cid}: {len(body['questions'])} questions, {chars} characters, about {int(281 + chars / 2.99)} tokens per read")
