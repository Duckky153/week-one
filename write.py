"""The small local model drafts one brand rule line from one call line. Runs only on this Mac (Ollama on 127.0.0.1).

It sees the customer's name, the two lines before (speaker first name only) and the one line without its speaker
label; nothing else. Every draft is checked by code (check.py) and then by the AI read, which can only hold it.
"""
import json
import pathlib
import urllib.request

import calls

HERE = pathlib.Path(__file__).resolve().parent
SETTINGS = json.loads((HERE / "settings.json").read_text())["writer"]
DRAFTS = HERE / "drafts"


def view(call, line_id):
    L = call["lines"]
    i = next(k for k, l in enumerate(L) if l["id"] == line_id)
    ctx = [f"{l['speaker'].split()[0]}: {l['words']}" for l in L[max(0, i - 2):i]]
    return f"BRAND: {call['company']}\nCONTEXT:\n" + "\n".join(ctx) + f"\nRULE LINE:\n{L[i]['words']}"


def generate(prompt_text, user):
    body = {"model": SETTINGS["model"], "system": prompt_text, "prompt": user, "stream": False, "think": False,
            "options": {"temperature": SETTINGS["temperature"], "seed": SETTINGS["seed"], "num_predict": SETTINGS["num_predict"], "num_ctx": SETTINGS["num_ctx"]}}
    req = urllib.request.Request(SETTINGS["host"] + "/api/generate", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read())
    return out["response"].strip(), out.get("done_reason")


def model_digest():
    with urllib.request.urlopen(SETTINGS["host"] + "/api/tags", timeout=30) as r:
        for m in json.loads(r.read())["models"]:
            if m["name"] == SETTINGS["model"]:
                return m["digest"]
    return None


def draft_rules(call_id, rule_lines, version):
    """Drafts for the given rule lines, saved by version; reused when the same line and prompt were drafted before."""
    path = DRAFTS / version / f"{call_id}.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    call = calls.read(call_id)
    prompt_text = (HERE / SETTINGS["prompt"]).read_text()
    changed = False
    for lid in rule_lines:
        user = view(call, lid)
        if lid in saved and saved[lid]["view"] == user:
            continue
        digest = model_digest()
        if digest != SETTINGS["digest"]:
            raise RuntimeError(f"the writer model's digest is {digest}, not the locked one; no draft made")
        text, reason = generate(prompt_text, user)
        saved[lid] = {"view": user, "text": text, "cut_off": reason == "length", "model": SETTINGS["model"], "digest": digest}
        changed = True
    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved, indent=1))
    return {lid: saved[lid] for lid in rule_lines if lid in saved}
