"""Collects every drafted rule line that passed code's checks in a saved run, for the two graders (tests/GRADING.md).
Each entry has the company, the two lines before, the line and the draft, and nothing else.

    python3 tests/make_grading.py v4      # writes tests/grading/input-v4.json
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import calls  # noqa: E402


def main(version):
    entries = []
    for p in sorted((ROOT / "runs" / version).glob("S*.json")):
        run = json.loads(p.read_text())
        if run.get("state") != "read":
            continue
        call = calls.read(run["call"])
        ids = [l["id"] for l in call["lines"]]
        for f in run["facts"]:
            d = f.get("draft") or {}
            if f["slot"] != "rule" or d.get("source") != "writer" or d.get("code_held"):
                continue
            i = ids.index(f["line"])
            before = [f"{l['speaker'].split()[0]}: {l['words']}" for l in call["lines"][max(0, i - 2):i]]
            entries.append({"id": f"{run['call']}-{f['line']}", "company": call["company"], "lines_before": before,
                            "line": call["lines"][i]["words"], "drafted_rule": d["text"]})
    out = ROOT / "tests" / "grading" / f"input-{version}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(entries, indent=1))
    print(f"{len(entries)} drafted lines for grading in {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1])
