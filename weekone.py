#!/usr/bin/env python3
"""Week One: one command for the whole build. Sample data; nothing leaves the machine except the paid AI read,
which runs only with --live.

    python3 weekone.py read --set practice --version v1 [--live]   # AI read, drafts, checks; saved under runs/
    python3 weekone.py score --set practice --version v1           # against the answer keys
    python3 weekone.py export                                      # builds site/data/run.json from saved runs
    python3 weekone.py send-event [--again | --tamper | --old | --future | --break pull|link]
    python3 weekone.py events                                      # each event's status, and refused events
    python3 weekone.py resend evt_0001                             # sign again with a fresh time; resumes
    python3 weekone.py reset                                       # clears the local sample site and event log
    python3 weekone.py serve                                       # the page on http://127.0.0.1:8765
    python3 weekone.py listen                                      # the listener on http://127.0.0.1:8766/hooks
    python3 weekone.py repeat                                      # how many settled items differ between the two scored reads
"""
import argparse
import json
import pathlib
import shutil
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

SETS = {"practice": ["P01", "P02", "P03", "P04"], "scored": [f"S{n:02d}" for n in range(1, 11)], "smoke": ["P01", "P02"]}
LOCAL = HERE / "local"
DB = HERE / "weekone.db"
SITE = HERE / "sample-site"
LINKS = LOCAL / "accepted-links.json"


def ids_for(arg):
    return SETS.get(arg) or arg.split(",")


# ---------------------------------------------------------------- the read

def read_calls(ids, version, live):
    import check
    import jev_check
    import read
    import write
    if live:
        room = jev_check.preflight(len(ids) * 6)
        print(f"cap check: up to {len(ids) * 6} paid requests; ${room:.3f} left under the cap")
    for cid in ids:
        r = read.run(cid, version, live=live)
        if r["state"] != "read":
            print(f"{cid}: {r['state']} (no saved answers for this version; run with --live)")
            continue
        rule_lines = [f["line"] for f in r["facts"] if f["slot"] == "rule"]
        drafts = write.draft_rules(cid, rule_lines, version)
        checked = check.run(cid, rule_lines, drafts, version, live=live)
        for f in r["facts"]:
            if f["slot"] == "rule":
                f["draft"] = checked.get(f["line"])
        path = HERE / "runs" / version / f"{cid}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(r, indent=1))
        settled = sum(1 for f in r["facts"] if f.get("state") == "settled")
        print(f"{cid}: {settled} settled, {sum(1 for f in r['facts'] if f.get('state') == 'confirm')} to confirm, {r['tokens']} tokens read")
    if live:
        print(f"build spend so far: ${jev_check.spent():.4f} of ${jev_check.CAP:.2f}")


# ---------------------------------------------------------------- the listener

def secret():
    LOCAL.mkdir(exist_ok=True)
    p = LOCAL / "webhook-secret"
    if not p.exists():
        import hooks
        p.write_text(hooks.new_secret())
    return p.read_text().strip()


def make_listener():
    import listener
    import platform_stub
    plat = platform_stub.Platform(LINKS)
    return listener.Listener(DB, SITE, plat, secret()), plat


LISTENER_URL = "http://127.0.0.1:8766/hooks"


def post(body, hdrs):
    """POST the event to the local listener over HTTP. If none is running, one is started for this command."""
    import threading
    import urllib.error
    import urllib.request

    import server

    def once():
        req = urllib.request.Request(LISTENER_URL, data=body, method="POST", headers={**hdrs, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        return once()
    except urllib.error.URLError:
        httpd = server.listen(lambda: make_listener()[0])
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            return once()
        finally:
            httpd.shutdown()
            httpd.server_close()


def send(l, body, ts=None, hdrs=None):
    import hooks
    status, ans = post(body, hdrs or hooks.headers(secret(), body, ts))
    print(f"  -> POST /hooks {status} {ans['answer']}" + (f": {ans['reason']}" if ans.get("reason") else ""))
    return status, ans


def show_event(l, eid="evt_0001"):
    row = l.event(eid)
    if row:
        extra = f" ({row['step']}: {row['reason']})" if row["status"] == "failed" else (f" {row['link']}" if row["status"] == "done" else "")
        print(f"  {eid}: {row['status']}{extra}")


def send_event(args):
    l, plat = make_listener()
    body = (HERE / "sample" / "release" / "event.json").read_bytes()
    now = int(time.time())
    if args.brk:
        plat.set_break(args.brk)
    if args.tamper:
        import hooks
        print("sending a page.approved event whose body was changed after signing")
        send(l, body.replace(b'"Renee"', b'"Someone"'), hdrs=hooks.headers(secret(), body, now))
        return
    if args.old or args.future:
        ts = now - 600 if args.old else now + 600
        print(f"sending a page.approved event signed ten minutes {'ago' if args.old else 'ahead'}")
        send(l, body, ts)
        return
    print("sending the sample page.approved event")
    send(l, body, now)
    show_event(l)
    if args.again:
        print("sending it again")
        send(l, body, int(time.time()))
        show_event(l)


def events(_args):
    l, plat = make_listener()
    ev, refused = l.events()
    for e in ev:
        print(f"{e['id']}  {e['status']:<9} step={e['step'] or '-'}  {e['reason'] or e['link'] or ''}")
    for r in refused:
        print(f"refused  {time.strftime('%H:%M:%S', time.localtime(r['at']))}  {r['reason']}  (claimed id {r['claimed_id'] or '-'})")
    if not ev and not refused:
        print("no events yet")


def resend(args):
    l, plat = make_listener()
    row = l.event(args.id)
    if not row:
        print(f"{args.id}: no such event")
        return
    print(f"resending {args.id}, signed again with a fresh time")
    send(l, row["body"].encode(), int(time.time()))
    show_event(l, args.id)


def repeat(_args):
    """Compares the scored read (v4) with the repeat read (v4-repeat): items settled in either, and how many differ."""
    def settled(v, c):
        r = json.loads((HERE / "runs" / v / f"{c}.json").read_text())
        out = set()
        for f in r["facts"]:
            if f.get("state") == "settled":
                val = f.get("stale") if f["slot"] == "source" else (f.get("person") or f.get("goal") or f.get("date") or f.get("kind") or f.get("tool") or f.get("value"))
                out.add((f["slot"], f.get("kind", "") if f["slot"] == "source" else "", str(val), f.get("line"), f.get("role", "")))
        return out
    either = differ = 0
    for c in SETS["scored"]:
        a, b = settled("v4", c), settled("v4-repeat", c)
        either += len(a | b)
        differ += len(a ^ b)
    out = {"settled_in_either_read": either, "differ_between_reads": differ}
    (HERE / "runs" / "v4-repeat" / "repeat-comparison.json").write_text(json.dumps(out, indent=1))
    print(f"{differ} of the {either} items settled in either read differ between the two reads")


def reset(_args):
    for p in (DB, LINKS, LOCAL / "platform-breaks.json"):
        if p.exists():
            p.unlink()
    if SITE.exists():
        shutil.rmtree(SITE)
    print("cleared the local sample site, the event log and the accepted links")


# ---------------------------------------------------------------- the lock

LOCKED = ["questions.json", "read.py", "calls.py", "check.py", "checks.json", "write.py", "settings.json", "prompts/rule-v1.md",
          "jev_check.py", "score.py", "baseline.py", "tests/LABELING.md", "tests/GRADING.md", "tools.json"]


def fingerprints():
    import hashlib
    files = LOCKED + sorted(str(p.relative_to(HERE)) for p in (HERE / "tests" / "keys").glob("S*.json")) + \
        sorted(str(p.relative_to(HERE)) for p in (HERE / "sample" / "calls").glob("S*.txt"))
    return {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in files}


def lock(args):
    data = {"note": "Fixed before the scored read. The scored read refuses to start if any of these files changed.",
            "scored_version": args.version, "featured_call": "S01", "questions": json.loads((HERE / "questions.json").read_text())["version"],
            "locked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "files": fingerprints()}
    (HERE / "lock.json").write_text(json.dumps(data, indent=1))
    print(f"locked {len(data['files'])} files for {args.version}; featured call S01")


def check_lock(version):
    p = HERE / "lock.json"
    if not p.exists():
        raise SystemExit("no lock.json; run `weekone.py lock --version <v>` first")
    data = json.loads(p.read_text())
    if version not in (data["scored_version"], data["scored_version"] + "-repeat"):
        raise SystemExit(f"the lock is for {data['scored_version']}, not {version}")
    now = fingerprints()
    changed = [f for f, h in data["files"].items() if now.get(f) != h]
    if changed:
        raise SystemExit("changed since the lock: " + ", ".join(changed))


def main(argv):
    ap = argparse.ArgumentParser(prog="weekone")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read")
    r.add_argument("--set", required=True)
    r.add_argument("--version", required=True)
    r.add_argument("--live", action="store_true")
    s = sub.add_parser("score")
    s.add_argument("--set", required=True)
    s.add_argument("--version", required=True)
    sub.add_parser("export")
    e = sub.add_parser("send-event")
    g = e.add_mutually_exclusive_group()
    g.add_argument("--again", action="store_true")
    g.add_argument("--tamper", action="store_true")
    g.add_argument("--old", action="store_true")
    g.add_argument("--future", action="store_true")
    g.add_argument("--break", dest="brk", choices=["pull", "link"])
    sub.add_parser("events")
    rs = sub.add_parser("resend")
    rs.add_argument("id")
    sub.add_parser("reset")
    sub.add_parser("serve")
    sub.add_parser("listen")
    sub.add_parser("repeat")
    lk = sub.add_parser("lock")
    lk.add_argument("--version", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "read":
        if a.set == "scored" or any(i.startswith("S") for i in ids_for(a.set)):
            check_lock(a.version)
        read_calls(ids_for(a.set), a.version, a.live)
    elif a.cmd == "lock":
        lock(a)
    elif a.cmd == "score":
        import score
        return score.main([a.version] + ids_for(a.set))
    elif a.cmd == "export":
        import engine
        engine.export()
    elif a.cmd == "send-event":
        send_event(a)
    elif a.cmd == "events":
        events(a)
    elif a.cmd == "resend":
        resend(a)
    elif a.cmd == "reset":
        reset(a)
    elif a.cmd == "serve":
        import server
        server.main()
    elif a.cmd == "repeat":
        repeat(a)
    elif a.cmd == "listen":
        import server
        httpd = server.listen(lambda: make_listener()[0])
        print("listener on http://127.0.0.1:8766/hooks  (Ctrl+C to stop)")
        httpd.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
