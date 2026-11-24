"""Prints every number in the README's "How it was tested" from the saved files. Sample data; no model, no key.

    python3 tests/summaries.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import score  # noqa: E402

SCORED = [f"S{n:02d}" for n in range(1, 11)]
OTHER = ["S08", "S09", "S10"]
PRACTICE = ["P01", "P02", "P03", "P04"]


def totals(version, ids):
    t = {}
    for c in ids:
        s = score.score_call(json.loads((ROOT / "tests" / "keys" / f"{c}.json").read_text()), json.loads((ROOT / "runs" / version / f"{c}.json").read_text()))
        for k, v in s.items():
            if isinstance(v, int):
                t[k] = t.get(k, 0) + v
    return t


def line(name, t):
    print(f"{name}: found {t['found']} of {t['keyed']}, made up {t['made_up']}, right line {t['right_line']} of {t['found']}, "
          f"right not-in-the-call {t['nic_right']} of {t['nic_keyed']}, open {t['confirms']}, wrong maybe-here {t['maybe_wrong']}")


line("AI read, 10 scored calls", totals("v4", SCORED))
line("Yardstick, 10 scored calls", totals("baseline", SCORED))
line("AI read, the other family's 3 calls", totals("v4", OTHER))
line("Yardstick, the other family's 3 calls", totals("baseline", OTHER))
line("AI read, practice after round 2", totals("v3", PRACTICE))
tool_open = sum(1 for c in SCORED for f in json.loads((ROOT / "runs" / "v4" / f"{c}.json").read_text())["facts"] if f["slot"] == "tool" and f.get("state") == "confirm")
print(f"Open tool questions on the scored calls: {tool_open}")
rep = json.loads((ROOT / "runs" / "v4-repeat" / "repeat-comparison.json").read_text())
print(f"Repeat read: {rep['differ_between_reads']} of {rep['settled_in_either_read']} items settled in either read differ")
g = json.loads((ROOT / "tests" / "grading" / "summary-v4.json").read_text())["summary"]
print(f"Drafted rules: {g['entries']} passed code, {g['held_by_ai_read']} blocked by the read; flagged by a grader {g['held_and_a_grader_flags']}, fine to both {g['held_and_both_ok']}; graders agree on {g['graders_agree']}")
lab = json.loads((ROOT / "tests" / "label-check" / "agreement.json").read_text())["calls"]
print("Label check by the other family: " + ", ".join(f"{c} {v['keyed_items_both_have']} of {v['keyed_items']}, extra {v['labels_not_in_key']}" for c, v in lab.items()))
spend = [json.loads(x) for x in (ROOT / "cache" / "spend.jsonl").read_text().splitlines() if x.strip()] if (ROOT / "cache" / "spend.jsonl").exists() else []
if spend:
    tok = sum(x["input_tokens"] for x in spend)
    print(f"Cost: {len(spend)} requests, {tok} tokens, ${tok * 0.042 / 1e6:.4f}")
else:
    print("Cost: the spend log stays on the build machine")
