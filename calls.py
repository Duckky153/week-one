"""Reads a sample kickoff call and finds the candidates the AI read may pick from: people, tools and date phrases.

Sample data. Code only; no model. The quote shown for any fact is always the whole line, copied from here by its id.
"""
import calendar
import datetime as dt
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
CALLS = HERE / "sample" / "calls"
LINE = re.compile(r"^(L\d{2,3})\| (.+?) \((.+?)\): (.+)$")
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})


def read(path_or_id):
    path = pathlib.Path(path_or_id)
    if not path.suffix:
        path = CALLS / f"{path_or_id}.txt"
    head, attendees, lines = {}, [], []
    in_att = False
    for raw in path.read_text().splitlines():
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
        if raw.strip():
            m = LINE.match(raw)
            if not m:
                raise ValueError(f"{path.name}: bad line {raw[:50]!r}")
            lid, speaker, who, words = m.groups()
            lines.append({"id": lid, "speaker": speaker, "who": who, "words": words, "customer": who != "Strategist"})
    company = head.get("company", "").split(" (")[0]
    return {"id": head.get("call", path.stem), "company": company, "date": head.get("date"), "attendees": attendees, "lines": lines}


def state_text(call):
    return "\n".join(f"{l['id']}| {l['speaker']} ({l['who']}): {l['words']}" for l in call["lines"])


def by_id(call):
    return {l["id"]: l for l in call["lines"]}


# ---------------------------------------------------------------- people

def people(call):
    """Customer attendees with their titles, plus capitalised names said in customer lines that are not attendees."""
    out = []
    for a in call["attendees"]:
        if a["title"] and a["company"] and a["title"] != "Strategist":
            out.append({"key": a["name"], "label": f"{a['name']} ({a['title']})", "first": a["name"].split()[0], "title": a["title"]})
    known = {p["first"].lower() for p in out} | {a["name"].split()[0].lower() for a in call["attendees"]}
    stop = set(WEEKDAYS) | set(MONTHS) | {"i", "we", "the", "and", "but", "so", "okay", "ok", "yeah", "yes", "no", "right", "um", "uh",
                                         "oh", "well", "also", "sorry", "thanks", "hi", "hey", "sure", "great", "cool", "honestly", "actually",
                                         "maybe", "just", "that", "this", "it", "they", "our", "my", "if", "when", "then", "anyway", "totally",
                                         "thanksgiving", "christmas", "doc", "docs", "legal", "sales", "marketing", "engineering", "product"}
    catalog = {w.lower() for t in tools_catalog() for w in t["name"].split()}
    seen = set()
    for l in call["lines"]:
        if not l["customer"]:
            continue
        for w in re.findall(r"(?<![.!?]\s)(?<!^)\b([A-Z][a-z]{2,})\b", l["words"]):
            lw = w.lower()
            if lw in known or lw in stop or lw in catalog or lw in seen or lw == call["company"].lower():
                continue
            seen.add(lw)
            out.append({"key": w, "label": f"{w} (named on the call)", "first": w, "title": ""})
    return out


# ---------------------------------------------------------------- tools

_CATALOG = None


def tools_catalog():
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = [t for t in json.loads((HERE / "tools.json").read_text())["tools"] if t["roles"]]
    return _CATALOG


def tool_pattern(name):
    base = name.split(" (")[0]
    return re.compile(r"(?<![A-Za-z])" + re.escape(base) + r"(?![A-Za-z])", re.I)


def family(name):
    """One name per product: "HubSpot CMS" and "HubSpot (MCP)" are HubSpot."""
    base = name.split(" (")[0]
    return base[:-4] if base.endswith(" CMS") else base


def tools_found(call):
    """Each catalog product named in the call, with the lines it appears in and every role its catalog entries give it.
    A longer name wins over a shorter one it contains (Google Search Console is not Google Meet)."""
    found = {}
    names = sorted({t["name"].split(" (")[0] for t in tools_catalog()}, key=len, reverse=True)
    for l in call["lines"]:
        text = l["words"]
        for n in names:
            if tool_pattern(n).search(text):
                if any(n != m and n.lower() in m.lower() and family(m) != family(n) and tool_pattern(m).search(text) for m in names if len(m) > len(n)):
                    continue
                lids = found.setdefault(family(n), [])
                if l["id"] not in lids:
                    lids.append(l["id"])
    out = []
    for fam, lids in found.items():
        roles = sorted({r for t in tools_catalog() if family(t["name"]) == fam for r in t["roles"]})
        out.append({"tool": fam, "roles": roles, "lines": lids})
    return out


# ---------------------------------------------------------------- dates

DATE_RX = re.compile(
    r"\b(?:(?:this|next|by|on|until|till|before)\s+)?(?:" + "|".join(WEEKDAYS) + r")\b"
    r"|\b(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+\d{1,2}(?:st|nd|rd|th)?\b"
    r"|\bthe\s+\d{1,2}(?:st|nd|rd|th)\b"
    r"|\bend of (?:next|this) week\b|\bend of the month\b|\bnext week\b",
    re.I)


def resolve(phrase, call_date):
    """A date phrase as a calendar date, from the call date. Returns None when it can't be pinned to one day."""
    base = dt.date.fromisoformat(call_date)
    p = phrase.lower().strip()
    for i, wd in enumerate(WEEKDAYS):
        if wd in p:
            ahead = (i - base.weekday()) % 7
            if "next" in p:
                ahead = ahead + 7 if ahead else 7
            elif ahead == 0 and "this" not in p:
                ahead = 7
            return base + dt.timedelta(days=ahead)
    m = re.search(r"(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+(\d{1,2})", p)
    if m:
        month, day = MONTHS[m.group(1)], int(m.group(2))
        year = base.year + (1 if month < base.month else 0)
        try:
            return dt.date(year, month, day)
        except ValueError:
            return None
    m = re.search(r"the\s+(\d{1,2})", p)
    if m:
        d = int(m.group(1))
        y, mo = base.year, base.month
        if d <= base.day:
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        try:
            return dt.date(y, mo, d)
        except ValueError:
            return None
    if "end of next week" in p:
        return base + dt.timedelta(days=(4 - base.weekday()) % 7 + 7)
    if "end of this week" in p:
        return base + dt.timedelta(days=(4 - base.weekday()) % 7)
    if "end of the month" in p:
        return dt.date(base.year, base.month, calendar.monthrange(base.year, base.month)[1])
    return None


def dates_found(call):
    out = []
    for l in call["lines"]:
        if not l["customer"]:
            continue
        for m in DATE_RX.finditer(l["words"]):
            d = resolve(m.group(0), call["date"])
            key = f"{l['id']}: {m.group(0)}"
            if d and key not in {o["key"] for o in out}:
                out.append({"phrase": m.group(0), "line": l["id"], "date": d.isoformat(), "key": key})
    return out
