"""Checks on every drafted rule line: code first, then the AI read's grounding question, which can only hold a line.

A held rule is shown in the customer's own words. The public word list skips words inside a rule's "never say" part
(a rule may name a word it bans: "Don't say we're certified" passes).
"""
import json
import pathlib
import re

import calls
import jev_check

HERE = pathlib.Path(__file__).resolve().parent
C = json.loads((HERE / "checks.json").read_text())
Q = json.loads((HERE / "questions.json").read_text())


def toks(s):
    return re.findall(r"[A-Za-z0-9#$]+(?:'[A-Za-z]+)?", s.replace("’", "'"))


def never_say_part(draft):
    """The part of a rule after a ban word (don't, never, avoid...), where banned words are allowed to appear."""
    low = draft.lower()
    starts = [low.find(m) for m in C["never_say_markers"] if low.find(m) >= 0]
    return draft[min(starts):] if starts else ""


def public_hits(text, exempt=""):
    low, ex = text.lower(), exempt.lower()
    hits = []
    for group, words in C["public_words"].items():
        for w in words:
            pat = r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])" if w[0].isalnum() else re.escape(w)
            for m in re.finditer(pat, low):
                if ex and low.find(ex) >= 0 and low.find(ex) <= m.start() < low.find(ex) + len(ex):
                    continue
                hits.append((group, w))
    return hits


def code_check(draft, source_words, context, customer, cut_off=False):
    d = draft.strip().strip('"').replace("’", "'")
    src = (source_words + " " + context).replace("’", "'")
    st = toks(src)
    stl = {t.lower() for t in st}
    dt = toks(d)
    fails = []
    instr = set(C["instruction_words"])
    cust = set(toks(customer))
    dates = set(C["date_words"])
    caps = [t for i, t in enumerate(dt) if i > 0 and (t[0].isupper() or t.isupper()) and t not in instr and t not in cust and t.lower() not in dates]
    bad = [t for t in caps if t not in st and t.split("'")[0] not in st]
    if bad:
        fails.append(f"a name not in the line as written: {', '.join(bad)}")
    nums = [t for t in dt if t.isdigit() or t.lower() in C["number_words"] or t.lower() in dates]
    bad = [t for t in nums if t not in toks(source_words)]
    if bad:
        fails.append(f"a number or date not in the line as written: {', '.join(bad)}")
    for label, words in (("a scope or reason word", C["scope_words"]), ("a result word", C["result_words"])):
        bad = [t for t in dt if t.lower() in words and t.lower() not in stl]
        if bad:
            fails.append(f"{label} the line doesn't use: {', '.join(bad)}")
    bad = [t for t in dt if t.lower() in C["style_words"]]
    if bad:
        fails.append(f"a style word: {', '.join(bad)}")
    if len(re.findall(r"[.!?](\s|$)", d)) > 1:
        fails.append("more than one sentence")
    if re.search(r"[–—]|\s-\s", d):
        fails.append("a dash")
    if "!" in d:
        fails.append("an exclamation mark")
    if len(d.split()) > C["max_words"]:
        fails.append(f"{len(d.split())} words, over {C['max_words']}")
    if cut_off:
        fails.append("cut off at the length limit")
    hits = public_hits(d, never_say_part(d))
    if hits:
        fails.append("public word list: " + ", ".join(f"{w} ({g})" for g, w in hits))
    return fails


def check_request(call, drafts):
    """Request 3: does each passed draft say only what its line says? State: each line and the two before it."""
    L = call["lines"]
    idx = {l["id"]: i for i, l in enumerate(L)}
    lines_text, rules = [], {}
    qs = {}
    for k, (lid, text) in enumerate(drafts.items(), start=1):
        i = idx[lid]
        for l in L[max(0, i - 2):i + 1]:
            row = f"{l['id']}| {l['speaker'].split()[0]}: {l['words']}"
            if row not in lines_text:
                lines_text.append(row)
        rules[f"R{k}"] = text
        qs[f"R{k}_grounded"] = {"type": "noul", "instructions": Q["check"]["grounded"]["q"].format(R=f"R{k}", L=lid)}
    if not qs:
        return None, {}
    state = {"lines": "\n".join(lines_text), "rules": "\n".join(f"R{k}: {v}" for k, v in rules.items())}
    return {"model": jev_check.MODEL, "state": state, "questions": qs}, {f"R{k}": lid for k, lid in enumerate(drafts, start=1)}


def run(call_id, rule_lines, drafts, version, live=False, tag="check"):
    """Returns {line: {"text", "source": "writer"|"their words", "held": [reasons], "grounded": p}}."""
    call = calls.read(call_id)
    L = calls.by_id(call)
    out = {}
    passed = {}
    for lid in rule_lines:
        d = drafts.get(lid)
        i = [l["id"] for l in call["lines"]].index(lid)
        ctx = " ".join(l["words"] for l in call["lines"][max(0, i - 2):i])
        if not d:
            out[lid] = {"text": L[lid]["words"], "source": "their words", "held": ["no draft"]}
            continue
        fails = code_check(d["text"], L[lid]["words"], ctx, call["company"], d.get("cut_off"))
        out[lid] = {"text": d["text"], "source": "writer", "held": fails, "code_held": bool(fails)}
        if not fails:
            passed[lid] = d["text"]
    body, ids = check_request(call, passed)
    if body:
        a, b, meta = jev_check.two_reads(body, version, f"{call_id}-check", tag, live)
        if a is None:
            for lid in passed:
                out[lid]["held"] = ["not checked yet"]
        else:
            bar = Q["check"]["grounded"]["yes"]
            for rid, lid in ids.items():
                p = min(a["answers"][f"{rid}_grounded"]["noul"], b["answers"][f"{rid}_grounded"]["noul"])
                out[lid]["grounded"] = p
                if p < bar:
                    out[lid]["held"] = [f"the AI read held it ({p:.2f}, needs {bar:.2f})"]
    for lid, v in out.items():
        if v["held"]:
            v["shown"] = L[lid]["words"]
            v["shown_source"] = "their words"
        else:
            v["shown"] = v["text"]
            v["shown_source"] = "writer"
    return out
