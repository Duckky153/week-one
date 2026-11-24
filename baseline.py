#!/usr/bin/env python3
"""No-model yardstick for reading a kickoff call (the "baseline").

This is the plain keyword reader that the AI read is measured against. It
settles the same items as the AI read (tools, own site, approver, competitor
sign-off, brand rules, legal claims, context sources, first agent, live date,
report and risks) with fixed keyword and phrase rules only. It uses no model,
learns nothing and has no randomness, so the same transcript always gives the
same answer.

It was written from three files only: tests/LABELING.md (what each item
means), sample/WRITING-RULES.md (the transcript format) and tools.json (tool
names and roles). Whoever wrote it did not see any call transcript, any answer
key or any other code in this project.
It got two practice rounds informed only by per-item counts (found, made up, missed) on four practice calls.

Two rules hold everywhere:
  * Only customer lines count. A strategist line is used only as the question
    a customer is answering, or as the statement a customer confirms with a
    short "yes".
  * Where the call changes its mind, the last matching customer line wins.

Usage:
  python3 baseline.py <call id> [<call id> ...]
      reads sample/calls/<id>.txt and writes runs/baseline/<id>.json
  python3 baseline.py --file <path>
      reads one transcript file and prints the JSON to stdout
"""

from __future__ import annotations

import calendar
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
CALLS_DIR = HERE / "sample" / "calls"
OUT_DIR = HERE / "runs" / "baseline"
TOOLS_FILE = HERE / "tools.json"

ROLES = ["publish", "leads_and_deals", "sales_calls", "search_data"]
SOURCE_KINDS = ["product_docs", "competitor", "style_guide"]
SHORT_ANSWER = 12  # words; a customer reply this short is read as an answer to the strategist line before it


def rx(pattern: str) -> re.Pattern:
    """Every rule below is case-insensitive unless it is built with re.compile directly."""
    return re.compile(pattern, re.I)


# ===========================================================================
# 1. Reading the transcript
# ===========================================================================

@dataclass
class Person:
    name: str
    company: str
    title: str
    strategist: bool


@dataclass
class Line:
    id: str          # "L07"
    num: int         # 7
    speaker: str     # full name as written
    title: str       # job title, or "Strategist"
    text: str        # the spoken words
    customer: bool   # True for everyone except the strategist


@dataclass
class Turn:
    """A customer line, with the line before it for context."""
    line: Line
    own: str      # the customer's own words (the only place values come from, except a bare yes)
    prompt: str   # the strategist line just before it, or ""
    before: str   # the line just before it, whoever spoke
    yes: bool     # opens with a yes ("Yeah, exactly")
    no: bool      # opens with a no or a not-yet
    short: bool   # at most SHORT_ANSWER words


LINE_RE = re.compile(r"^(L(\d{2,3}))\|\s*([^()]+?)\s*\(([^()]*)\):\s*(.*)$")


def tidy(text: str) -> str:
    """Straight quotes and plain dashes, so every rule sees one spelling."""
    return (text.replace("\u2019", "'").replace("\u2018", "'")
                .replace("\u201c", '"').replace("\u201d", '"')
                .replace("\u2014", " - ").replace("\u2013", " - ")
                .replace("\u2026", "..."))


def read_call(text: str):
    """Return (header, people, lines) from a transcript file's text."""
    header, people, lines = {}, [], []
    in_attendees = False
    for raw in tidy(text).splitlines():
        row = raw.strip()
        if not row:
            continue
        if row.startswith("#"):
            body = row.lstrip("#").strip()
            key = re.match(r"(call|company|date|attendees)\s*:\s*(.*)$", body, re.I)
            if key:
                in_attendees = key.group(1).lower() == "attendees"
                if not in_attendees:
                    header[key.group(1).lower()] = key.group(2).strip()
            elif in_attendees and "|" in body:
                name, second, third = ([p.strip() for p in body.split("|")] + ["", ""])[:3]
                strategist = second.lower() == "strategist"
                people.append(Person(name, "" if strategist else second,
                                     "Strategist" if strategist else third, strategist))
            continue
        m = LINE_RE.match(row)
        if not m:
            continue
        line_id, num, speaker, label, words = m.groups()
        parts = [p.strip() for p in label.split(",")]
        title, company = parts[-1], ", ".join(parts[:-1])
        strategist = title.lower() == "strategist"
        speaker = speaker.strip()
        lines.append(Line(line_id, int(num), speaker, title, words.strip(), not strategist))
        if not any(p.name == speaker for p in people):  # a late joiner missing from the header
            people.append(Person(speaker, company, title, strategist))
    return header, people, lines


# ===========================================================================
# 2. Shared helpers
# ===========================================================================

CLAUSE_BREAK = re.compile(
    r"(?<=[.!?;])\s+"            # end of a sentence
    r"|\s+-+\s+"                 # a spoken dash
    r"|,?\s+(?=(?:but|though|although|however|except|whereas|so|because|since|actually|anyway)\b)",
    re.I)

LEAD_FILLER = rx(r"^(?:\s*(?:so|um+|uh+|er+|ah+|oh|well|hmm+|mm+|i mean|honestly|look|listen|like)\b[\s,.!]*)+")
TIDY_FILLER = rx(r"^(?:\s*(?:so|um+|uh+|er+|ah+|oh|well|hmm+|mm+|i mean|honestly|look|listen|like|okay|ok|"
                 r"yeah|yes|yep|right|and|but|also|plus|actually|basically|you know|anyway|though)\b[\s,.!]*)+")
INLINE_FILLER = rx(r"\b(?:um+|uh+|er+|you know|i mean)\b,?\s*")

YES_START = rx(r"^(?:yes|yeah|yep|yup|ya|correct|right|exactly|totally|definitely|sure|absolutely|agreed|"
               r"perfect|great|true|bingo|uh-huh|mm-hmm|for sure|of course|that's (?:right|correct|it|fine|"
               r"perfect|good|great)|sounds (?:good|right|great|fine|perfect)|let's do (?:it|that)|"
               r"works for (?:me|us)|that works|ok|okay|we do|it is)\b")
NO_START = rx(r"^(?:no|nope|nah|not (?:yet|really|now|quite|first)|hold off|let's not|i'd rather not|"
              r"actually,? no|we don't)\b")


def clauses(text: str) -> list[str]:
    """Split a line at sentence ends, dashes and words like 'but' or 'actually'."""
    return [c.strip(" ,") for c in CLAUSE_BREAK.split(text) if c.strip(" ,")]


def bits(clause: str) -> list[str]:
    """Split a clause further at commas (used where 'not X, Y' matters)."""
    return [b.strip() for b in clause.split(",") if b.strip()]


def strip_fillers(text: str, pattern: re.Pattern = LEAD_FILLER) -> str:
    return pattern.sub("", text, count=1).strip()


def as_sentence(text: str) -> str:
    """Turn a spoken clause into one short written sentence (keeps a 'don't' a 'don't')."""
    s = strip_fillers(text, TIDY_FILLER)
    s = INLINE_FILLER.sub("", s)
    s = re.sub(r"\s+", " ", s).strip(" ,;-")
    if not s:
        return ""
    s = s[0].upper() + s[1:]
    return s if s[-1] in ".!?" else s + "."


def make_turns(lines: list[Line]) -> list[Turn]:
    turns = []
    for i, ln in enumerate(lines):
        if not ln.customer:
            continue
        prev = lines[i - 1] if i > 0 else None
        core = strip_fillers(ln.text)
        yes = bool(YES_START.match(core))
        turns.append(Turn(
            line=ln,
            own=ln.text,
            prompt=prev.text if prev and not prev.customer else "",
            before=prev.text if prev else "",
            yes=yes,
            no=bool(NO_START.match(core)) and not yes,
            short=len(ln.text.split()) <= SHORT_ANSWER,
        ))
    return turns


def settled(slot: str, line: Line, **values) -> dict:
    return {"slot": slot, "state": "settled", "line": line.id, **values}


def not_in_call(slot: str, **values) -> dict:
    return {"slot": slot, "state": "not_in_call", **values}


# ===========================================================================
# 3. People: who a line points to
# ===========================================================================

FIRST_PERSON = re.compile(r"\b(?:I|I'm|I'll|I've|I'd|[Mm]e|[Mm]y|[Mm]ine|[Mm]yself)\b")
SECOND_PERSON = re.compile(r"\b[Yy]ou(?:r|'re|rs|rself)?\b")
TITLE_STOP = {"of", "the", "and", "&", "for"}
SENIORITY = {"senior", "sr", "junior", "jr", "principal", "associate"}
SOLO_TITLES = {"cmo", "ceo", "cto", "coo", "cro", "founder", "cofounder", "co-founder", "president", "vp"}


def title_phrases(title: str) -> set[str]:
    """Ways a job title is said aloud: 'VP of Marketing' -> 'vp of marketing', 'vp marketing', 'vp'."""
    t = title.lower().replace("&", "and").replace("vice president", "vp")
    words = re.findall(r"[a-z0-9-]+", t)
    core = [w for w in words if w not in TITLE_STOP]
    plain = [w for w in core if w not in SENIORITY]
    phrases = {t.strip(), " ".join(core), " ".join(plain)}
    if len(plain) >= 2:
        phrases.add(" ".join(plain[-2:]))                     # "content lead", "web engineer"
    acronym = "".join(w[0] for w in plain)
    if len(acronym) >= 3:
        phrases.add(acronym)                                  # "pmm", "cmo"
    phrases |= {w for w in plain if w in SOLO_TITLES}
    phrases |= {p.replace("operations", "ops") for p in list(phrases)}
    return {p for p in phrases if p}


class Roster:
    """The customer attendees, and every way a line can point to one of them."""

    def __init__(self, people: list[Person]):
        self.customers = [p for p in people if not p.strategist]
        self.refs: list[tuple[re.Pattern, str]] = []
        firsts = Counter(p.name.split()[0] for p in self.customers)
        lasts = Counter(p.name.split()[-1] for p in self.customers if len(p.name.split()) > 1)
        for p in self.customers:
            parts = p.name.split()
            self.refs.append((rx(r"\b" + re.escape(p.name) + r"\b"), p.name))
            if firsts[parts[0]] == 1:  # a first name two attendees share is not used
                self.refs.append((re.compile(r"\b" + re.escape(parts[0]) + r"\b"), p.name))
            if len(parts) > 1 and lasts[parts[-1]] == 1:
                self.refs.append((re.compile(r"\b" + re.escape(parts[-1]) + r"\b"), p.name))
        owners: dict[str, set[str]] = {}
        for p in self.customers:
            for phrase in title_phrases(p.title):
                owners.setdefault(phrase, set()).add(p.name)
        for phrase in sorted(owners):
            if len(owners[phrase]) == 1:  # "our CMO" counts only if one attendee fits
                self.refs.append((rx(r"\b" + re.escape(phrase) + r"\b"), next(iter(owners[phrase]))))

    def mentions(self, text: str, speaker: str | None = None, you: str | None = None):
        """Every attendee the text points to, as (position, full name, is_pronoun)."""
        found = set()
        for regex, name in self.refs:
            for m in regex.finditer(text):
                found.add((m.start(), name, False))
        if speaker:
            for m in FIRST_PERSON.finditer(text):
                found.add((m.start(), speaker, True))
        if you:
            for m in SECOND_PERSON.finditer(text):
                found.add((m.start(), you, True))
        return sorted(found)


def nearest(found, pos: int) -> str | None:
    """The attendee mentioned closest to a cue word."""
    if not found:
        return None
    return min(found, key=lambda f: (abs(f[0] - pos), f[0]))[1]


def named_first(found) -> str | None:
    """A named attendee if there is one, else a pronoun ('me')."""
    names = [f for f in found if not f[2]]
    return (names or found)[0][1] if found else None


# ===========================================================================
# 4. Tools (tool, site_custom)
# ===========================================================================

# Extra ways people say a tool (tools.json holds the official name only).
SPOKEN_NAMES = {
    "Google Search Console": ["search console", "gsc"],
    "Google Analytics": ["google analytics", "ga4"],
    "Bing Webmaster Tools": ["bing webmaster"],
    "Semrush": ["sem rush"],
    "Similarweb": ["similar web"],
    "SE Ranking": ["seranking"],
    "Adobe Experience Manager": ["aem"],
    "Optimizely CMS": ["optimizely"],
    "HubSpot CMS": ["hubspot's cms", "cms hub", "content hub"],
    "Read AI": ["read.ai", "readai"],
    "tl;dv": ["tldv"],
    "Salesforce": ["sfdc"],
}
# Names that are also ordinary words: matched only when capitalised, and at the
# start of a sentence only when that sentence also names the tool's job.
CAPITAL_ONLY = {
    "Ghost": ["Ghost"], "Sanity": ["Sanity"], "Close": ["Close"], "Attention": ["Attention"],
    "Grain": ["Grain"], "Fathom": ["Fathom"], "Framer": ["Framer"],
    "Payload CMS": ["Payload"], "Google Analytics": ["GA"], "WordPress": ["WP"],
}
# tools.json gives Attio's CRM entry no role, but a CRM is where leads and deals live.
ROLE_ADDITIONS = {"Attio (Lead Tracking)": ["leads_and_deals"]}
# HubSpot is both a CRM and a site builder; the sentence decides which.
FAMILY_EXTRAS = {"hubspot": [("HubSpot CMS", "publish")]}
DEFAULT_ROLE = {"hubspot": "leads_and_deals"}
NEEDS_JOB_WORDS = {"google meet"}  # a meeting tool counts as a call recorder only when recording is said
SKIP_NAMES = {"Self publishing"}   # not something people name aloud

# Words that say which job a tool does in this sentence (strict, for telling roles apart).
JOB_WORDS = {
    "publish": rx(r"\b(?:cms|blog|publish\w*|site builder|built (?:on|in)|hosted (?:on|in)|"
                  r"(?:site|website|pages?|blog)(?:'s)?\s+(?:is |are )?(?:on|in|lives? (?:on|in)|runs? on|sits? (?:on|in)))\b"),
    "leads_and_deals": rx(r"\b(?:crm|leads?|deals?|pipeline|contacts|opportunit(?:y|ies)|attribution)\b"),
    "sales_calls": rx(r"\b(?:record\w*|transcri\w*|sales calls?|call notes)\b"),
    "search_data": rx(r"\b(?:search|seo|traffic|rankings?|keywords?|analytics|impressions|clicks)\b"),
}

# Whether a named tool is used today, judged from the words around the name.
NEGATED_BEFORE = rx(r"\b(?:not|never|don't|do not|doesn't|does not|isn't|aren't|no longer|stopped using|"
                    r"nobody uses|no one uses)\b(?:\s+\S+){0,2}\s*$")
PAST_BEFORE = rx(r"\b(?:used to|we used|moved off|(?:moved|switched|migrated|transitioned|came over|converted)\s+"
                 r"(?:away\s+)?(?:from|off)(?:\s+of)?|got rid of|ditched|dropped|retired|sunsetted|killed|"
                 r"cancel+ed|ripped out|replaced|left|were on|was on|we had|back when|back in the|previously|"
                 r"formerly|tried|trialed)\b")
OLD_RIGHT_BEFORE = rx(r"\b(?:old|former|previous|legacy)\s+(?:\S+\s+)?$")
PAST_AFTER = rx(r"^\W*(?:\S+\s+){0,4}?(?:anymore|any more|no longer|is gone|was gone|went away|"
                r"got (?:replaced|dropped|killed|cut)|(?:was|were) replaced|lived|used to|back then|ago)\b"
                r"|^\W*(?:is|was)?\s*(?:our|the)\s+(?:old|legacy|former|previous)\b")
PLANNED_BEFORE = rx(r"\b(?:looking at|evaluating|considering|thinking (?:about|of)|might|plan(?:ning)? to|"
                    r"going to|gonna|want(?:ing)? to (?:get|buy|try|move to|switch to|add|start)|wanna|"
                    r"hoping to|hope to|eventually|someday|trial(?:ing)?|pilot(?:ing)?|demo(?:ing|ed)?|"
                    r"testing out|talking to|talked to|(?:moving|migrating|switching|transitioning|going)\s+"
                    r"(?:over\s+)?to|move to|switch to|migrate to|buying|sign(?:ing)? up for|next year|"
                    r"next quarter|instead of|about to|meaning to|would like to|we'd like|pitched|on the list|"
                    r"shortlist\w*|(?:getting|got|had) a demo|free trial|trial of|signing with|sign with|"
                    r"kicking the tires)\b")
PLANNED_AFTER = rx(r"^\W*(?:\S+\s+){0,5}?(?:next (?:year|quarter)|eventually|someday|at some point|"
                   r"down the road|in (?:q[1-4]|20\d\d)|later this year|on (?:the|our) roadmap|trial|demo|pilot)\b")
OTHER_COMPANY_BEFORE = rx(r"\btheir\s+(?:\S+\s+)?$|\bcompetitors?\b|\bagency(?:'s)?\s+(?:uses?|is on|runs?|has)\b|"
                          r"\bthey(?:'re| are)? (?:use|using|on|run)\b|\bmy (?:last|old|previous) "
                          r"(?:company|job|team|place)\b|\bat my (?:last|old|previous)\b")
OTHER_COMPANY_AFTER = rx(r"^\W*(?:\S+\s+){0,3}?(?:the|our|an?|their) (?:agency|competitors?|partner|vendor)(?:'s)?\s+"
                         r"(?:uses?|has|runs?|is on|set)\b|^\W*(?:is|are) (?:theirs|the agency's)\b")
INTEGRATION_QUESTION = rx(r"\b(?:do you|can you|does it|does that|will it|would it|integrate|integration|"
                          r"support|work with|connect (?:to|with)|plug into)\b")
# "We moved off that" / "it's gone": the tool named just before is not used today.
PAST_PRONOUN = rx(r"\b(?:moved off|moved away from|got rid of|ditched|dropped|killed|left|replaced|switched off|"
                  r"migrated off|stopped using|don't use|do not use|not using|no longer use|aren't on|"
                  r"are not on)\s+(?:of\s+)?(?:it|that|them|those|that one)\b"
                  r"|\b(?:that's|it's|that was|it was|that is)\s+(?:gone|dead|history|the old one)\b")
# A role the call needs but names no tool for ("the thing the agency set up").
VAGUE_TOOL = rx(r"\b(?:the thing|that thing|some (?:thing|tool|plugin|app|system|platform)|whatever (?:it's|it is|"
                r"they|the agency|that)|not sure what (?:it's|it is|we use|they use)|don't know what (?:it's|it is|"
                r"we use)|forget (?:what|the name)|can't remember (?:what|the name)|what's it called|"
                r"whatever it's called|agency set (?:it |that )?up|the one the agency|something the agency|"
                r"no idea what)\b")
ROLE_TOPIC = {
    "publish": rx(r"\b(?:cms|site builder|website|blog|where (?:the |our |new )?pages)\b"),
    "leads_and_deals": rx(r"\b(?:crm|leads|deals|pipeline)\b"),
    "sales_calls": rx(r"\b(?:call record\w*|record(?:s|ed|ing)? (?:the |our |all )?(?:sales )?calls|sales calls|"
                      r"calls (?:get |are |were )?record\w*|call recordings?|recordings?|transcripts?)\b"),
    "search_data": rx(r"\b(?:search console|analytics|search data|seo (?:tool|data)|rank tracker|"
                      r"keyword (?:tool|data)|traffic data)\b"),
}


class ToolBook:
    """tools.json turned into name patterns, grouped by 'family' (the name without its bracket)."""

    def __init__(self, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.family_pairs: dict[str, list[tuple[str, str]]] = {}
        names_by_family: dict[str, list[str]] = {}
        role_less: list[str] = []
        for tool in data["tools"]:
            name = tool["name"]
            if tool.get("never_in_sample") or name in SKIP_NAMES:
                continue
            roles = list(tool.get("roles") or []) + ROLE_ADDITIONS.get(name, [])
            family = re.sub(r"\s*\(.*\)\s*$", "", name).lower()
            if not roles:
                role_less.append(name)
                continue
            pairs = self.family_pairs.setdefault(family, [])
            for role in roles:
                if role not in [r for _, r in pairs]:  # "HubSpot (MCP)" adds nothing to "HubSpot"
                    pairs.append((name, role))
            names_by_family.setdefault(family, []).append(name)
        for family, extra in FAMILY_EXTRAS.items():
            self.family_pairs.setdefault(family, []).extend(extra)

        # (pattern, family or None, capital_only); family None = a role-less name that only blocks,
        # e.g. "Zoho Desk" must not be read as the Zoho CRM.
        table: list[tuple[str, re.Pattern, str | None, bool]] = []
        for family, names in names_by_family.items():
            spoken = {family}
            for name in names:
                spoken |= {s.lower() for s in SPOKEN_NAMES.get(name, [])}
                for word in CAPITAL_ONLY.get(name, []):
                    table.append((word, self._pattern(word, False), family, True))
            if any(n in CAPITAL_ONLY and family == n.lower() for n in names):
                spoken.discard(family)
            for s in spoken:
                table.append((s, self._pattern(s, True), family, False))
        for name in role_less:
            if any(name.lower().startswith(f + " ") for f in names_by_family):
                table.append((name.lower(), self._pattern(name, True), None, False))
        table.sort(key=lambda row: (-len(row[0]), row[0]))  # longest name wins an overlap
        self.table = [(pattern, family, capital) for _, pattern, family, capital in table]

    @staticmethod
    def _pattern(name: str, ignore_case: bool) -> re.Pattern:
        body = r"\s+".join(re.escape(w) for w in name.split())
        return re.compile(r"(?<!\w)" + body + r"(?!\w)", re.I if ignore_case else 0)

    def mentions(self, clause: str):
        """(start, end, family) for each tool named in the clause."""
        taken = []
        for pattern, family, capital in self.table:
            for m in pattern.finditer(clause):
                if any(m.start() < e and s < m.end() for s, e, _ in taken):
                    continue
                if capital and not re.search(r"\w", clause[:m.start()]):
                    roles = {r for _, r in self.family_pairs.get(family, [])}
                    if not any(JOB_WORDS[r].search(clause) for r in roles):
                        continue  # "Close enough." is not the Close CRM
                taken.append((m.start(), m.end(), family))
        return sorted(t for t in taken if t[2] is not None)

    def roles_for(self, family: str, clause: str) -> list[tuple[str, str]]:
        """Which (tool, role) items a current mention of this family settles, given its sentence."""
        pairs = self.family_pairs[family]
        roles = {r for _, r in pairs}
        if len(roles) == 1:
            role = next(iter(roles))
            if family in NEEDS_JOB_WORDS and not JOB_WORDS[role].search(clause):
                return []
            return pairs
        if family == "hubspot":  # CRM unless the sentence is about the site; both if it says both
            crm = JOB_WORDS["leads_and_deals"].search(clause)
            site = JOB_WORDS["publish"].search(clause)
            out = []
            if crm or not site:
                out.append(next(p for p in pairs if p[1] == "leads_and_deals"))
            if site:
                out.append(next(p for p in pairs if p[1] == "publish"))
            return out
        hinted = [p for p in pairs if JOB_WORDS[p[1]].search(clause)]
        if hinted:
            return hinted
        return [p for p in pairs if p[1] == DEFAULT_ROLE.get(family)]


def after_name(clause: str, end: int, next_start: int) -> str:
    """The words right after a tool name, up to a comma, an 'and' or the next tool."""
    return re.split(r",|\band\b", clause[end:next_start], maxsplit=1)[0]


def mention_status(clause: str, start: int, end: int, prev_end: int, next_start: int) -> str:
    """'current', 'not_current' (dropped or denied) or 'unknown' (planned, someone else's, a question)."""
    before = " ".join(clause[prev_end:start].split()[-5:]) + " "
    after = after_name(clause, end, next_start)
    if clause.rstrip().endswith("?") and (INTEGRATION_QUESTION.search(clause) or len(clause.split()) <= 3):
        return "unknown"
    if NEGATED_BEFORE.search(before):
        return "not_current"
    if OTHER_COMPANY_BEFORE.search(before) or OTHER_COMPANY_AFTER.search(after):
        return "unknown"
    if PAST_BEFORE.search(before) or OLD_RIGHT_BEFORE.search(before) or PAST_AFTER.search(after):
        return "not_current"
    if PLANNED_BEFORE.search(before) or PLANNED_AFTER.search(after):
        return "unknown"
    return "current"


def scan_tools(book: ToolBook, text: str):
    """Every tool named in a text: (order, local words, family, status).

    'Local words' run from the previous tool name to just after this one, so in
    "the blog is on HubSpot, with deals in Pipedrive" the word 'deals' belongs to Pipedrive.
    """
    out = []
    for c_index, clause in enumerate(clauses(text)):
        found = book.mentions(clause)
        for i, (start, end, family) in enumerate(found):
            prev_end = found[i - 1][1] if i else 0
            next_start = found[i + 1][0] if i + 1 < len(found) else len(clause)
            local = clause[prev_end:end] + after_name(clause, end, next_start)
            out.append(((c_index, start), local, family, mention_status(clause, start, end, prev_end, next_start)))
    return out


def tool_facts(turns: list[Turn], book: ToolBook):
    """Return (tool facts, settled publish items as (line, tool)) for site_custom."""
    events = []        # (line num, order, (tool, role), is_current, Line)
    vague_roles = {}   # role -> Line
    for t in turns:
        ln = t.line
        named = scan_tools(book, t.own)
        if t.yes and t.short:  # "Webflow for pages, Gong for calls?" "Right, and Search Console too."
            own_families = {n[2] for n in named}
            borrowed = [((-1,) + n[0],) + n[1:] for n in scan_tools(book, t.prompt) if n[2] not in own_families]
            named = borrowed + named
        for order, clause, family, status in named:
            if status == "current":
                for pair in book.roles_for(family, clause):
                    events.append((ln.num, order, pair, True, ln))
            elif status == "not_current":
                for pair in book.family_pairs[family]:
                    events.append((ln.num, order, pair, False, ln))

        # "No, we moved off that": the last tool named before it is dropped.
        for c_index, clause in enumerate(clauses(t.own)):
            if not PAST_PRONOUN.search(clause):
                continue
            earlier = [n for n in named if n[0][0] < c_index] if named else []
            target = None
            if earlier:
                target = earlier[-1][2]
            else:
                for text in (t.prompt, t.before):
                    found = scan_tools(book, text)
                    if found:
                        target = found[-1][2]
                        break
            if target:
                for pair in book.family_pairs[target]:
                    events.append((ln.num, (c_index, 10**6), pair, False, ln))

        # "Still on WordPress?" "No, Webflow now." -> WordPress is not used today.
        if t.no and t.short:
            asked = {n[2] for n in scan_tools(book, t.prompt)}
            said = {n[2] for n in scan_tools(book, t.own)}
            if len(asked) == 1 and not asked & said:
                for pair in book.family_pairs[next(iter(asked))]:
                    events.append((ln.num, (-1, 0), pair, False, ln))

        for clause in clauses(t.own):
            if VAGUE_TOOL.search(clause) and not book.mentions(clause):
                for role in ROLES:
                    if ROLE_TOPIC[role].search(clause):
                        vague_roles[role] = ln

    events.sort(key=lambda e: (e[0], e[1]))
    facts, publish = [], []
    seen_order = []
    for e in events:
        if e[2] not in seen_order:
            seen_order.append(e[2])
    settled_roles = set()
    for pair in seen_order:
        seq = [e for e in events if e[2] == pair]
        if not seq[-1][3]:
            continue  # last word on this tool: dropped, denied
        last_off = max((i for i, e in enumerate(seq) if not e[3]), default=-1)
        ln = seq[last_off + 1][4]  # the line that settled it after any change of mind
        facts.append((ln.num, settled("tool", ln, tool=pair[0], role=pair[1])))
        settled_roles.add(pair[1])
        if pair[1] == "publish":
            publish.append((ln, pair[0], seq[-1][0]))  # (settling line, tool, line of its last mention)
    facts.sort(key=lambda f: (f[0], f[1]["role"], f[1]["tool"]))
    out = [f for _, f in facts]
    for role in ROLES:
        if role in vague_roles and role not in settled_roles:
            out.append(not_in_call("tool", role=role))
    return out, publish


SITE_WORDS = rx(r"\b(?:site|website|blog|cms|pages|marketing site|front ?end)\b")
# Words that call a website a custom or in-house build ("custom fields" and the like are not a site).
CUSTOM_WORD = rx(r"\b(?:custom(?![- ](?:fields?|propert(?:y|ies)|reports?|objects?|integrations?|domains?|"
                 r"dashboards?|events?|audiences?|fonts?|snippets?|forms?|modules?|reporting))(?:[- ](?:built|build|"
                 r"coded|made))?|in-house|in house|home-?grown|hand-?coded|hand-?rolled|bespoke|from scratch|"
                 r"built (?:it |the (?:site|website|blog) )?(?:ourselves|in-house|in house)|our own (?:build|thing|"
                 r"cms|code|stack|framework|site|website|platform|system)|roll(?:ed)? our own|proprietary|"
                 r"next\.?js|gatsby|hugo|jekyll|eleventy|astro|nuxt)\b")
CUSTOM_PHRASES = [
    rx(r"\b(?:our|the) (?:engineers|devs|developers|dev team|engineering(?: team)?|web team)\b[^.?!]{0,30}\b"
       r"(?:built|build|rebuilt|maintain|own|code|hand-code|push|deploy)\b"),
    rx(r"\b(?:no|don't have a|there's no|without a)\s+cms\b"),
]
DEV_WORDS = rx(r"\b(?:engineers?|engineering|devs?|developers?|dev team|web team|code|coded|repo|github|git|"
               r"deploy\w*|pull requests?|front ?end)\b")
# A custom build that is gone ("our old custom site", "used to be custom").
CUSTOM_PAST_BEFORE = rx(r"\b(?:used to|previously|formerly|back when|we had a|old|moved off|moved away from|"
                        r"migrated off|got rid of|ditched|replaced|left)\b")
CUSTOM_PAST_AFTER = rx(r"^\W*(?:\S+\s+){0,4}?(?:until|anymore|before we (?:moved|switched)|(?:was|got) replaced)\b")
# Content systems that sit behind a custom front end; a custom build does not replace them.
HEADLESS = {"Contentful", "Sanity", "Strapi", "Storyblok", "Payload CMS", "Contentstack", "Prismic"}


def custom_site_line(t: Turn, book: ToolBook) -> bool:
    """Does this customer line call the website a custom or in-house build (still in use)?"""
    site_context = SITE_WORDS.search(t.own) or (SITE_WORDS.search(t.prompt) and len(t.own.split()) <= 25)
    for clause in clauses(t.own):
        if any(p.search(clause) for p in CUSTOM_PHRASES) and SITE_WORDS.search(clause):
            return True
        m = CUSTOM_WORD.search(clause)
        if not m or not (site_context or DEV_WORDS.search(clause)):
            continue
        tools_before = [e for s, e, _ in book.mentions(clause) if e <= m.start()]
        before = " ".join(clause[max(tools_before, default=0):m.start()].split()[-6:])
        cues = list(CUSTOM_PAST_BEFORE.finditer(before))
        # "moved off it to our own build": the past word belongs to what came before, not the custom build
        past = cues and not re.search(r"\b(?:to|onto|into|with|for)\b", before[cues[-1].end():], re.I)
        if past or CUSTOM_PAST_AFTER.search(clause[m.end():]):
            continue
        return True
    return False


def site_custom_fact(turns: list[Turn], publish_items, book: ToolBook):
    """True for a custom/in-house site, false for a named site product in use; the last statement wins.

    Returns (fact, replaced): a site product named before a later "we built our own" is treated as
    replaced, so it is not kept as a tool used today.
    """
    custom_lines = [t.line for t in turns if custom_site_line(t, book)]
    last_custom = custom_lines[-1].num if custom_lines else -1
    replaced = {tool for _, tool, last_mention in publish_items
                if last_mention < last_custom and tool not in HEADLESS}
    events = [(ln.num, False, ln) for ln, tool, _ in publish_items if tool not in replaced]
    events += [(ln.num, True, ln) for ln in custom_lines]
    if not events:
        return not_in_call("site_custom"), replaced
    _, value, ln = max(events, key=lambda e: (e[0], e[1]))
    return settled("site_custom", ln, value=value), replaced


# ===========================================================================
# 5. People who approve (approver, compare_signoff)
# ===========================================================================

APPROVE_CUE = rx(r"\b(?:sign(?:s|ed|ing)?[- ]?off|sign-?offs?|final (?:say|yes|call|approval|word|okay|ok|look|"
                 r"decision|sign-?off)|approv(?:e|es|ed|al|er|ing)|green ?light(?:s|ed)?|signs? (?:it|them|"
                 r"everything)|gatekeep\w*|(?:goes|go|has to go|have to go|needs? to go) through (?:me|him|her)|"
                 r"hits? publish|publish button|the decider|last word|rubber[- ]stamp\w*|says? (?:the final )?yes|"
                 r"gives? the yes|final review|last call)\b")
REVIEW_CUE = rx(r"\b(?:review\w*|looks? at|look over|looks over|check(?:s|ed)?|vet(?:s|ted)?|run (?:it|them|that|"
                r"those) (?:by|past)|(?:has|have|needs?|wants?|likes?) to see|eyes on|goes through|go through|"
                r"weighs? in|reads? (?:every|each|all))\b")
# Sign-off on competitor claims needs a must-approve word; owning the battlecard is not signing off.
COMPARE_SIGN_CUE = rx(r"\b(?:review\w*|check(?:s|ed)?|vet(?:s|ted)?|run (?:it|them|that|those) (?:by|past)|"
                      r"(?:has|have|needs?|wants?) to (?:see|check|review|approve|okay|ok|look at)|eyes on|"
                      r"goes through|go through|weighs? in on)\b")
# Hedged or split answers do not settle an approver ("I guess I could", "depends who's around").
TENTATIVE = rx(r"\b(?:i guess|i suppose|probably|maybe|technically|depends|whoever|either (?:\S+ ){0,3}or|"
               r"in the meantime|temporarily|until we (?:hire|find|replace)|could|would have to|not sure)\b")
# A person named for another job in an answer is not the approver ("Dana writes most of it").
OTHER_JOB = rx(r"\b(?:writes?|drafts?|edits?|sends?|builds?|codes?|designs?|set up|sets up|maintains?|"
               r"manages? the|runs? the|handles? the|owns? the (?:battle ?cards?|deck|docs?|site|logins?))\b")
COMPARE_CUE = rx(r"\b(?:competitor\w*|competitive|comparison\w*|compar(?:e|es|ing)|versus|vs\.?|battle ?cards?|"
                 r"alternatives? pages?|head-to-head)\b")
PARTIAL_CUE = rx(r"\b(?:some|certain|only|occasionally|sometimes|anything (?:that|with|about|mentioning|touching)|"
                 r"any (?:page|post|claim|piece)s? (?:that|with|about)|if (?:it|there|we)|when(?:ever)? (?:it|there|we)|"
                 r"for (?:the )?(?:security|legal|compliance|pricing)|the (?:big|important|major) ones|"
                 r"big (?:launch(?:es)?|pages|ones|stuff)|anything big|major (?:pages|launch(?:es)?)|homepage|"
                 r"high-profile|a few|now and then|from time to time|spot-?checks?|likes? to (?:see|look|weigh)|"
                 r"wants? to (?:see|look|weigh)|weighs? in)\b")
OUTSIDE_REVIEWER = rx(r"\b(?:legal|lawyers?|counsel|compliance|infosec|security team|board)\b")
ABSENT_CUE = rx(r"\b(?:left|quit|departed|is gone|was let go|no longer (?:here|with us)|nobody|no one|no-one|"
                r"not sure who|don't know who|unclear who|tbd|to be decided|figure out who|used to|vacant|"
                r"hiring for)\b")
EVERY_PAGE = rx(r"\b(?:every|everything|all (?:the )?(?:pages|posts|content)|each (?:page|post))\b")
NEGATION = rx(r"\b(?:not|never|doesn't|don't|isn't|won't|no longer)\b")


def approver_fact(turns: list[Turn], roster: Roster) -> dict:
    """The attendee who gives the final yes; not_in_call (with evidence) when the call shows nobody does."""
    events = []  # (Line, name or None for 'nobody')
    for t in turns:
        speaker = t.line.speaker
        own_cue = APPROVE_CUE.search(t.own)
        asked = bool(APPROVE_CUE.search(t.prompt)) and len(t.own.split()) <= LIVE_ANSWER_WORDS \
            and not COMPARE_CUE.search(t.prompt)
        if not own_cue and not asked:
            continue
        with_cue, without_cue, absent = [], [], False
        for clause in clauses(t.own):
            cue = APPROVE_CUE.search(clause)
            if COMPARE_CUE.search(clause) or OUTSIDE_REVIEWER.search(clause) or PARTIAL_CUE.search(clause):
                continue  # a reviewer for some pages is a risk, not the approver
            if ABSENT_CUE.search(clause) or ((cue or asked) and TENTATIVE.search(clause)):
                if cue or asked:
                    absent = True
                continue
            if cue and NEGATION.search(clause):
                continue  # "Dana doesn't sign off anymore"
            found = roster.mentions(clause, speaker=speaker)
            if cue and found:
                with_cue.append(nearest(found, cue.start()))
            elif found and t.short and not OTHER_JOB.search(clause):
                without_cue.append(named_first(found))
        person = with_cue[-1] if with_cue else (without_cue[-1] if without_cue else None)
        if person is None and t.yes and t.short and APPROVE_CUE.search(t.prompt) \
                and not COMPARE_CUE.search(t.prompt) and not PARTIAL_CUE.search(t.prompt):
            cue = APPROVE_CUE.search(t.prompt)  # "So Dana's the final yes?" "Yep."
            person = nearest(roster.mentions(t.prompt, you=speaker), cue.start())
        if person:
            events.append((t.line, person))
        elif absent:
            events.append((t.line, None))
    if not events:
        return not_in_call("approver")
    ln, person = events[-1]
    if person:
        return settled("approver", ln, person=person)
    last_person = max((i for i, e in enumerate(events) if e[1]), default=-1)
    evidence = [e[0].id for e in events[last_person + 1:]]
    return not_in_call("approver", evidence=evidence)


def compare_signoff_fact(turns: list[Turn], roster: Roster) -> dict:
    """The attendee who must sign off what content says about a competitor (not an every-page reviewer)."""
    events = []
    for t in turns:
        speaker = t.line.speaker
        asked = bool(COMPARE_CUE.search(t.prompt)) and t.short \
            and bool(APPROVE_CUE.search(t.prompt) or COMPARE_SIGN_CUE.search(t.prompt))
        person = None
        for clause in clauses(t.own):
            cue = APPROVE_CUE.search(clause) or COMPARE_SIGN_CUE.search(clause)
            topical = COMPARE_CUE.search(clause) or asked
            if not topical or EVERY_PAGE.search(clause) or (cue and NEGATION.search(clause)) \
                    or TENTATIVE.search(clause):
                continue
            found = roster.mentions(clause, speaker=speaker)
            if cue and found:
                person = nearest(found, cue.start())
            elif asked and found and not OTHER_JOB.search(clause):
                person = named_first(found)
        if person is None and t.yes and t.short and asked:
            cue = APPROVE_CUE.search(t.prompt) or COMPARE_SIGN_CUE.search(t.prompt)
            person = nearest(roster.mentions(t.prompt, you=speaker), cue.start())
        if person:
            events.append((t.line, person))
    if not events:
        return not_in_call("compare_signoff")
    ln, person = events[-1]
    return settled("compare_signoff", ln, person=person)


# ===========================================================================
# 6. Brand rules (rule)
# ===========================================================================

RULE_PATTERNS = [
    # a word, name or claim not to use
    rx(r"\b(?:never|don't|do not|dont|please don't|shouldn't|should not|can't|cannot|must not|mustn't|"
       r"no one should|we don't|we never|stop)\s+(?:ever\s+)?(?:say|says|saying|use|using|write|writing|call|"
       r"calling|mention|mentioning|name|naming|claim|claiming|promise|promising|refer to|describe|imply|"
       r"guarantee|compare|abbreviate|shorten|capitali[sz]e|hyphenate|spell|talk(?:ing)? about|discuss|"
       r"bring up|reference|cite|quote)\b"),
    # a quoted word with a ban or a writing verb ("we're not a 'platform'", "the word 'cheap' is out")
    rx(r"(?=.*\"[^\"]+\")(?=.*\b(?:not|never|no|don't|avoid|ban\w*|out|say|says|call|calls|word|term|phrase|"
       r"write|use|spell\w*)\b)"),
    # a place something must stay out of
    rx(r"\bkeep\b[^.?!]{0,40}\bout of\b"),
    # spelling and house-style conventions
    rx(r"\b(?:american english|us english|british (?:english|spelling)|us spelling|oxford comma|sentence case|"
       r"title case)\b"),
    # a word or name to use
    rx(r"\b(?:always|please|make sure (?:to|you|we))\s+(?:say|use|write|call|spell|refer to|capitali[sz]e|"
       r"lowercase|include|mention)\b"),
    rx(r"\bwe (?:call|say|write) (?:it|them|us|our|the)\b|\b(?:refer to|call) (?:it|us|them|the product|"
       r"our product) as\b"),
    # how to spell a name
    rx(r"\b(?:spell(?:s|ed|ing)?|capital [a-z]\b|capitali[sz](?:e|ed|ation)|lower ?case|upper ?case|all caps|"
       r"one word|two words|no space|hyphen(?:ated)?|camel ?case)\b"),
    rx(r"\b(?:banned|off-limits|off limits|forbidden|not allowed|blacklist\w*)\b"),
    rx(r"\b(?:hate|hates|can't stand|cringe|allergic to)\b[^.?!]*\b(?:word|term|phrase|when (?:people|we|you) "
       r"(?:say|call|write))\b"),
    rx(r"\b(?:instead of|rather than|not)\s+\"|\"[^\"]+\"\s*,?\s*not\s+\""),
    # the tone
    rx(r"\b(?:tone|voice)\b[^.?!]*\b(?:should|needs?|has to|must|keep|sound|be|more|less|too|not|never|always|"
       r"like|stay)\b|\b(?:should|needs? to|has to|must|keep it|always|never)\b[^.?!]*\b(?:tone|voice)\b"),
    rx(r"\b(?:tone|voice)\b[^.?!]{0,30}\b(?:friendly|warm|expert|confident|plain|direct|casual|formal|playful|"
       r"serious|calm|human|conversational|authoritative|technical|simple|clear|punchy|dry|witty|no-nonsense|"
       r"approachable|professional|upbeat|understated)\b"),
    rx(r"\b(?:no|not|never|don't|avoid|without|less|cut|zero|keep out|stay away from)\b[^.?!]{0,30}\b"
       r"(?:jargon|buzzwords?|hype|fluff|salesy|exclamation (?:points?|marks?)|emojis?|em ?dashes|"
       r"superlatives|cliches?|acronyms|corporate-?speak|marketing-?speak|robotic)\b"),
    rx(r"\b(?:keep it|should be|should sound|has to be|needs to be|write (?:it )?in|always|sound)\b[^.?!]{0,30}\b"
       r"(?:plain english|plain language|casual|conversational|friendly|direct|formal|technical|practical|"
       r"human|simple|short sentences|second person|first person|active voice)\b"),
    # a claim not to make
    rx(r"\b(?:never|don't|do not|can't|cannot|not allowed to|shouldn't)\s+(?:\S+\s+){0,2}(?:claim|claims|promise|"
       r"promises|guarantee|guarantees|superlatives|say we're|call (?:us|ourselves|it) the)\b"),
    rx(r"\b(?:never|don't|do not|no|not)\b[^.?!]*\b(?:number one|#1|best-in-class|world-class|"
       r"industry-leading|the best|the leader|market leader)\b"),
    # a place where something must not appear
    rx(r"\b(?:never|don't|do not|not|no)\b[^.?!]{0,40}\b(?:names?|prices?|pricing|competitors?|logos?|numbers|"
       r"claims?|words?|mentions?|quotes)\b[^.?!]{0,30}\b(?:on|in) (?:the |our |any )?(?:homepage|home page|"
       r"pricing page|titles?|headlines?|urls?|meta|blog|footer|nav|ads?|social)\b"),
    rx(r"\b(?:avoid|steer clear of|stay away from|keep away from)\s+(?:\S+\s+){0,3}?(?:\"|the word|the term|"
       r"words like|terms like|saying|calling|using|mentioning|naming|jargon|buzzwords?|claims?|comparisons?|"
       r"language|phrasing|wording|promises?|guarantees?|anything that sounds|sounding|references?|mentions?)"),
    rx(r"\b(?:say|use|write|call it)\s+\"?[\w-]+\"?\s*,?\s+(?:not|never|instead of|rather than)\s+\"?[\w-]+"),
    # a rule narrowed later ("startup is fine on the careers page, just not on product pages")
    rx(r"\b(?:is|are|'s)\s+(?:fine|ok|okay|allowed)\b[^.?!]*\b(?:just|only|but)\s+not\b"),
]
# A ban verb aimed at a tool or a document is about work, not about wording.
RULE_NOT_ABOUT_WORDING = rx(r"\b(?:don't|never|not) use (?:the |that |our )?(?:old )?(?:battle ?card|deck|doc|"
                            r"guide|template|tool|login|account|spreadsheet)\b")
QUOTED = re.compile(r"\"([^\"]{1,40})\"|(?<!\w)'([^']{1,40})'(?!\w)")
BAN_WORDS = {"never", "don't", "dont", "not", "no", "avoid", "ban", "banned", "hate", "stop", "kill", "drop",
             "lose", "without", "instead", "rather", "off-limits", "nix", "cut"}
POSITIVE_VERBS = {"say", "use", "call", "write", "spell", "spelled", "it's", "is", "prefer", "means", "always"}
SKIP_WORDS = {"or", "and", "nor", "the", "word", "words", "term", "terms", "phrase", "like", "of", "than", "a", "an"}
UNQUOTED_BAN = rx(r"\b(?:never|don't|do not|dont|please don't|stop|we don't|avoid|ban)\s+(?:ever\s+)?"
                  r"(?:say(?:ing)?|us(?:e|ing)|writ(?:e|ing)|call(?:ing)? (?:it|us|them|ourselves|the product)|"
                  r"the word|the term|the phrase)\s+(?:the (?:word|term|phrase)\s+)?((?:[A-Za-z][\w-]*\s*){1,4})")
UNQUOTED_INSTEAD = rx(r"\b(?:instead of|rather than)\s+([A-Za-z][\w-]*)")
NOT_A_TERM = {"the", "a", "an", "that", "this", "it", "anything", "any", "stuff", "things", "our", "we", "them",
              "us", "about", "like", "words", "word", "term", "phrase", "something", "those", "these", "their",
              "your", "you", "to", "in", "on", "for", "with", "when", "if", "or", "and", "is", "be"}
# Style bans ("never use exclamation points") ban a mark or a habit, not a word.
STYLE_NOUNS = {"exclamation", "emoji", "emojis", "jargon", "buzzwords", "buzzword", "em", "dashes", "acronyms",
               "superlatives", "caps", "hype", "fluff", "cliches", "passive"}


def banned_terms(clause: str) -> list[str]:
    """Words a rule bans: quoted words after a ban word, else the word right after 'never say' etc."""
    terms = []
    for m in QUOTED.finditer(clause):
        term = (m.group(1) or m.group(2)).strip()
        words = re.findall(r"\"[^\"]*\"|'[^']*'|[\w'-]+", clause[:m.start()])
        banned = False
        for i in range(len(words) - 1, max(-1, len(words) - 8), -1):
            w = words[i].lower()
            if w.startswith(("\"", "'")) or w in SKIP_WORDS:
                continue
            if w in BAN_WORDS:
                banned = True
                break
            if w in POSITIVE_VERBS:
                banned = i > 0 and words[i - 1].lower() in {"don't", "dont", "never", "not", "stop"}
                break
        if banned and term not in terms:
            terms.append(term)
    if terms or QUOTED.search(clause):
        return terms
    for m in list(UNQUOTED_BAN.finditer(clause)) + list(UNQUOTED_INSTEAD.finditer(clause)):
        words = m.group(1).split()
        picked = []
        for i, w in enumerate(words):
            w = w.strip(".,!?;:")
            if w.lower() in NOT_A_TERM:
                if w.lower() == "or" and picked:
                    continue
                if picked:
                    break
                continue
            if w.lower() in STYLE_NOUNS:
                break
            picked.append(w)
            if i + 1 >= len(words) or words[i + 1].lower() != "or":
                break
        for w in picked:
            if w not in terms:
                terms.append(w)
    return terms


def content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z'-]+", text.lower()) if len(w) > 3}


def is_rule(clause: str, book: ToolBook) -> bool:
    if not any(p.search(clause) for p in RULE_PATTERNS):
        return False
    if RULE_NOT_ABOUT_WORDING.search(clause):
        return False
    # "we don't use Gong" is about tools, not wording
    return not (re.search(r"\buse\b", clause, re.I) and book.mentions(clause) and not QUOTED.search(clause))


RULE_FRAME_WORDS = {"never", "always", "don't", "dont", "should", "shouldn't", "please", "keep", "make", "sure",
                    "with", "that", "this", "they", "them", "just", "like", "really", "actually", "also", "again",
                    "remember", "anything", "word", "words", "term", "phrase", "call", "calls", "says", "write",
                    "using", "about", "it's", "we're", "there"}


def same_rule(old: dict, new: dict) -> bool:
    """A rule said twice, or narrowed later: shares a banned word, names the old banned word, or shares most words."""
    old_banned = {w.lower() for w in old["never_say"]}
    if old_banned & {w.lower() for w in new["never_say"]}:
        return True
    if old_banned & set(re.findall(r"[\w-]+", new["rule"].lower())):
        return True
    a = content_words(old["rule"]) - RULE_FRAME_WORDS
    b = content_words(new["rule"]) - RULE_FRAME_WORDS
    shared = a & b
    return len(shared) >= 2 and len(shared) / max(1, min(len(a), len(b))) >= 0.6


def rule_facts(turns: list[Turn], book: ToolBook) -> list[dict]:
    """One fact per rule; a rule said again or narrowed later is kept once, in its last form, at the later line."""
    found = []  # dicts: line, rule, never_say, evidence
    for t in turns:
        hits = [c for c in clauses(t.own) if not c.rstrip().endswith("?") and is_rule(c, book)]
        if not hits and t.yes and t.short:
            hits = [c for c in clauses(t.prompt) if is_rule(c, book)]  # "So never 'cheap'?" "Right."
        for clause in hits:
            rule = {"line": t.line, "rule": as_sentence(clause), "never_say": banned_terms(clause),
                    "evidence": [t.line]}
            prev = found[-1] if found else None
            # "Never say 'users'. It's always 'members'." is one rule said in two halves
            if prev and prev["line"] is t.line and prev["never_say"] and not rule["never_say"] \
                    and (QUOTED.search(clause) or re.match(r"\W*(?:it's|we say|say|use|call|instead|always)\b",
                                                           clause, re.I)):
                prev["rule"] += " " + rule["rule"]
                continue
            found.append(rule)
    merged: list[dict] = []
    for rule in found:
        twin = next((old for old in merged if same_rule(old, rule)), None)
        if twin:
            twin["evidence"].append(rule["line"])
            twin.update(line=rule["line"], rule=rule["rule"], never_say=rule["never_say"] or twin["never_say"])
        else:
            merged.append(rule)
    merged.sort(key=lambda r: r["line"].num)
    return [settled("rule", r["line"], rule=r["rule"], never_say=r["never_say"],
                    evidence=sorted({ln.id for ln in r["evidence"]}, key=lambda s: int(s[1:])))
            for r in merged]


# ===========================================================================
# 7. Claims legal must clear (legal_claim)
# ===========================================================================

CLAIM_CERT = rx(r"\b(?:soc ?(?:2|ii|1)|soc-2|iso ?\d{4,5}|iso[- ]certified|hipaa|gdpr|ccpa|pci(?:[- ]dss)?|fedramp|"
                r"hitrust|certified|certification|compliant|audited|pen(?:etration)? ?test(?:ed|s|ing)?|"
                r"third[- ]party (?:audit|assessment)|(?:passed|completed|finished|clean|independent|annual)\b"
                r"[^.?!]{0,25}\baudit\w*|audit reports?)\b")
CLAIM_SECURITY = rx(r"\b(?:encrypt\w*|end[- ]to[- ]end|zero[- ](?:trust|knowledge|retention)|never (?:store|stores|"
                    r"see|sees|sell|sells|share|shares|train|trains|touch|touches|keep|keeps)|(?:don't|doesn't|"
                    r"do not|does not) (?:store|sell|share|see|train on|retain|keep)|data (?:never|stays|is never|"
                    r"doesn't leave)|private by default|single[- ]tenant|uptime|99\.\d+|(?:bank|military|"
                    r"enterprise)[- ](?:grade|level) (?:security|encryption)|data residency|on[- ]prem\w*|"
                    r"privacy[- ]first|anonymi[sz]ed|data never leaves|stored (?:only )?in the (?:eu|us)|"
                    r"(?:hosted|stays) in the (?:eu|us))\b")
NUMBER = r"(?:\d+(?:\.\d+)?|a|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty|forty|" \
         r"fifty|sixty|seventy|eighty|ninety|a hundred)"
CLAIM_RESULT = rx(r"\b" + NUMBER + r"\s?(?:%|percent\b|x\b|times\b)|\b(?:doubl|tripl|halv)(?:e|es|ed|ing)\b|"
                  r"\bcut (?:\S+\s+){0,3}in half\b|\bhalf the time\b|"
                  r"\b(?:saves?|saved|saving|cuts?|reduc\w+|lower\w*|shrinks?|boost\w*|increas\w+|improv\w+|lifts?|"
                  r"grows?|grew)\b[^.?!]{0,40}?\b" + NUMBER + r"\s+(?:%|percent|hours?|minutes?|days?|weeks?|times)\b|"
                  r"\bfrom " + NUMBER + r" (?:hours?|days?|weeks?|minutes?|months?) (?:down )?to " + NUMBER + r"\b")
CLAIM_SUBJECT = rx(r"\b(?:we|we're|we've|us|our|customers?|clients?|users?|teams? (?:using|on)|it|it's|"
                   r"everything|all (?:customer )?data|the (?:product|platform|app))\b")
# Their own marketing numbers ("our traffic is down 20 percent") are not product claims.
OWN_MARKETING = rx(r"\bour (?:\w+ )?(?:traffic|rankings?|sessions|visits|visitors|leads|pipeline|blog|posts?|pages?|"
                   r"sign-?ups|demos?|demo requests|mqls?|sqls?|conversion rates?|open rates?|followers|impressions)\b|"
                   r"\bwe (?:got|get|had|have|saw|see|generated|generate|lost) (?:\S+ ){0,3}?(?:traffic|leads|demos|"
                   r"sign-?ups|visits|visitors|impressions)\b|\b(?:traffic|rankings?|leads|pipeline|sign-?ups|"
                   r"impressions) (?:is|are|was|were|went|dropped|fell|grew|jumped|doubled)\b")
# "It would save us a week" is a hope, not a measured result.
CLAIM_HEDGE = rx(r"\b(?:would|could|might|if)\b")
CLAIM_ASSERT = rx(r"\b(?:we're|we are|we've|we have|we hold|we encrypt|we never|we don't|"
                  r"we (?:just )?(?:got|finished|completed|passed|achieved|earned|renewed)|our (?:product|platform|"
                  r"app|data|infrastructure|uptime|encryption) (?:is|are|has)|it's|it is|everything(?:'s| is)|"
                  r"all (?:customer )?data is|data is|is (?:fully )?(?:soc|iso|hipaa|gdpr|certified|compliant|"
                  r"encrypted)|are (?:fully )?(?:certified|compliant))\b")
CLAIM_NOT = rx(r"\b(?:want(?:s)? to (?:say|claim|be)|would love|hope|hoping|wish|if we could|someday|eventually|"
               r"working (?:on|toward)|in progress|pending|next (?:year|quarter|month)|not yet|aren't yet|"
               r"by (?:q[1-4]|next)|never say|don't say|don't claim|do not claim|can't (?:claim|say)|"
               r"cannot (?:claim|say)|not allowed|never claim|shouldn't (?:say|claim)|we're not|we are not|"
               r"we aren't|competitors?(?:'s?)? (?:claims?|says?|are|is|have|has)|they (?:claim|say)s?|"
               r"their (?:product|tool|claim|site)|in the middle of|underway|going through|scheduled|coming up|"
               r"kicked off|pursuing|going for|getting (?:our |the )?(?:soc|iso|hipaa|certif\w*|audit\w*))\b")


def legal_claim_facts(turns: list[Turn]) -> list[dict]:
    """A customer line stating a security, privacy, certification or measured-result claim about their product."""
    facts = []
    for t in turns:
        for clause in clauses(t.own):
            if clause.rstrip().endswith("?") or CLAIM_NOT.search(clause):
                continue
            cert_or_security = (CLAIM_CERT.search(clause) or CLAIM_SECURITY.search(clause)) \
                and CLAIM_ASSERT.search(clause)
            result = CLAIM_RESULT.search(clause) and CLAIM_SUBJECT.search(clause) \
                and not OWN_MARKETING.search(clause) and not CLAIM_HEDGE.search(clause)
            if cert_or_security or result:
                facts.append(settled("legal_claim", t.line, evidence=[t.line.id]))
                break
    return facts


# ===========================================================================
# 8. Context sources (source)
# ===========================================================================

SOURCE_RE = {
    "product_docs": rx(r"\b(?:product docs?|documentation|docs site|help (?:center|centre|docs|articles|site)|"
                       r"knowledge ?base|release notes|changelog|product (?:specs?|sheets?|one-?pagers?|wiki|guide|"
                       r"overview|brief|deck|marketing deck)|spec sheets?|api (?:docs|reference)|developer docs|"
                       r"dev docs|technical docs|support docs|user guides?|feature (?:docs|list|sheet|matrix|guide)|"
                       r"(?:our|the) docs)\b"),
    "competitor": rx(r"\b(?:battle ?cards?|competitive (?:deck|doc|analysis|intel|matrix|sheet|one-?pager|brief|"
                     r"landscape|research|notes|tracker|grid|positioning)s?|competitor (?:deck|doc|docs|sheet|matrix|"
                     r"analysis|brief|one-?pager|research|notes|tracker|grid|list|comparison|spreadsheet|intel)s?|"
                     r"comp(?:arison)? (?:sheet|matrix|doc|grid|spreadsheet|chart)s?|kill ?sheets?|win[- ]?loss)\b"),
    "style_guide": rx(r"\b(?:style ?guides?|style doc|brand (?:guide|guidelines|book|bible|doc|standards|playbook|"
                      r"kit|deck)s?|brand (?:voice|tone)(?: (?:and|&) tone)? (?:doc|guide|guidelines)|"
                      r"tone of voice (?:doc|guide)|voice (?:and|&) tone (?:guide|doc)|tone (?:guide|doc)|"
                      r"voice (?:guide|doc)|editorial (?:guide|guidelines|standards|style)|writing (?:guide(?:lines)?|"
                      r"style doc|rules doc)|messaging guide)\b"),
}
SOURCE_MISSING = rx(r"\b(?:don't have|do not have|doesn't have|never (?:made|wrote|had|did)|there's no|there is no|"
                    r"there isn't|no (?:real |actual |formal |official )?(?:style ?guide|brand (?:guide|book)|"
                    r"battle ?cards?|docs|documentation)|doesn't exist|don't exist|haven't (?:got|made|written|built)|"
                    r"need to (?:make|write|create|build)|going to (?:make|write|create|build)|gonna (?:make|write|"
                    r"create|build)|plan(?:ning)? to|will (?:make|write|create|build)|someday|eventually|"
                    r"working on (?:one|it|a|the)|in progress|wish we had|would (?:love|like) (?:a|to have))\b")
SOURCE_STALE = rx(r"\b(?:out of date|out-of-date|outdated|stale|obsolete|ancient|dusty|years old|a year old|ages old|"
                  r"(?:it's|is|pretty|really|super|kind of|so|very) (?:old|dated)|"
                  r"(?:hasn't|haven't|has not|have not) been (?:updated|touched)|nobody(?:'s| has)? (?:updated|touched)|"
                  r"no one(?:'s| has)? (?:updated|touched)|not (?:been )?updated|never updated|pre-?rebrand|"
                  r"before (?:the|our) rebrand|needs? (?:an? )?(?:update|updating|rewrite)|"
                  r"doesn't (?:reflect|have|include|cover|mention) (?:the |our )?(?:new|latest|current)|"
                  r"missing (?:the |our )?(?:new|latest)|last (?:updated|touched) in|(?:is|are) wrong|wrong now|"
                  r"inaccurate|no longer accurate|still (?:says|lists|has (?:the )?old))\b")
SOURCE_YEAR = rx(r"\b(?:from|back in|last updated(?: in)?|written in|made in|since)\s+((?:19|20)\d\d)\b")
SOURCE_FRESH = rx(r"\b(?:up to date|up-to-date|is current|it's current|just (?:updated|refreshed|redid|rewrote|"
                  r"finished)|recently (?:updated|refreshed)|brand new|new (?:one|version)|(?:updated|refreshed|"
                  r"redone|rewritten) (?:last|this) (?:week|month))\b")
SOURCE_PRONOUN = rx(r"\b(?:it|it's|that|that's|that one|those|they|they're|the thing)\b")


def other_owner(clause: str, start: int, company: str, roster: Roster) -> bool:
    """True when the document belongs to someone else ('the agency's style guide', 'Vexo's battlecard')."""
    before = clause[:start]
    if re.search(r"\b(?:their|agency's|the agency|competitor's|vendor's|partner's)\b[^.?!]{0,20}$", before, re.I):
        return True
    m = re.search(r"\b([A-Z][\w]+)'s\s+(?:\S+\s+)?$", before)
    if m and m.group(1).lower() not in {"there", "it", "that", "here", "what", "who", "let", "he", "she", "where"}:
        owner = m.group(1)
        own_names = {w for p in roster.customers for w in p.name.split()} | set(company.split())
        return owner not in own_names
    return False


def is_stale(text: str, call_date: date | None) -> bool:
    if SOURCE_STALE.search(text):
        return True
    year = SOURCE_YEAR.search(text)
    return bool(year and call_date and int(year.group(1)) < call_date.year)


def source_facts(turns: list[Turn], header: dict, roster: Roster, call_date: date | None) -> list[dict]:
    """For each kind: does the call name the customer's own document, and is it out of date?"""
    company = header.get("company", "").split("(")[0].strip()
    events = {k: [] for k in SOURCE_KINDS}  # kind -> [(Line, what)], what in exists/missing/stale/fresh
    last_kind, last_kind_line = None, -99
    for t in turns:
        ln = t.line
        kinds_here = []
        for clause in clauses(t.own):
            starts = sorted((r.search(clause).start(), k) for k, r in SOURCE_RE.items() if r.search(clause))
            for i, (start, kind) in enumerate(starts):
                if other_owner(clause, start, company, roster):
                    continue
                # the words that belong to this document: a few before it, up to the next document named
                lead_in = " ".join(clause[:start].split()[-3:])
                near = lead_in + " " + clause[start:starts[i + 1][0] if i + 1 < len(starts) else len(clause)]
                kinds_here.append(kind)
                if SOURCE_MISSING.search(near):
                    events[kind].append((ln, "missing"))
                    continue
                events[kind].append((ln, "exists"))
                if is_stale(near, call_date):
                    events[kind].append((ln, "stale"))
                elif SOURCE_FRESH.search(near):
                    events[kind].append((ln, "fresh"))
        if kinds_here:
            if len(set(kinds_here)) == 1:  # "We have a battlecard. It's from 2023." on one line
                kind = kinds_here[0]
                for clause in clauses(t.own):
                    if not SOURCE_RE[kind].search(clause) and SOURCE_PRONOUN.search(clause) \
                            and is_stale(clause, call_date) and (ln, "stale") not in events[kind]:
                        events[kind].append((ln, "stale"))
            last_kind, last_kind_line = kinds_here[-1], ln.num
            continue
        # "Do you have a battlecard?" "Yeah, from 2023." / "No, we don't."
        asked = [k for k, r in SOURCE_RE.items() if r.search(t.prompt)]
        if len(asked) == 1 and t.short:
            kind = asked[0]
            if t.no or SOURCE_MISSING.search(t.own):
                events[kind].append((ln, "missing"))
            elif t.yes or is_stale(t.own, call_date):
                events[kind].append((ln, "exists"))
                if is_stale(t.own, call_date):
                    events[kind].append((ln, "stale"))
            last_kind, last_kind_line = kind, ln.num
            continue
        # "...it's from like 2023 though." right after a mention
        if last_kind and ln.num - last_kind_line <= 2 and SOURCE_PRONOUN.search(t.own):
            if is_stale(t.own, call_date):
                events[last_kind].append((ln, "stale"))
            elif SOURCE_FRESH.search(t.own):
                events[last_kind].append((ln, "fresh"))

    facts = []
    for kind in SOURCE_KINDS:
        present, stale, line = False, False, None
        for ln, what in events[kind]:
            if what == "missing":
                present, stale, line = False, False, None
            elif what == "exists":
                if not present:
                    present, line = True, ln
            elif what == "stale":
                present, stale, line = True, True, ln
            elif what == "fresh" and present:
                stale, line = False, ln
        if present:
            facts.append(settled("source", line, kind=kind, stale=stale))
        else:
            facts.append(not_in_call("source", kind=kind))
    return facts


# ===========================================================================
# 9. The first agent (first_agent)
# ===========================================================================

GOALS = {
    "comparison_answers": rx(r"\b(?:comparisons?|comparison pages?|compar\w+ (?:us|pages?)|vs\.? pages?|versus|"
                             r"alternatives? pages?|faqs?|questions (?:buyers|prospects|customers|people) ask|"
                             r"buyer questions|objections|sales questions|what (?:buyers|prospects) ask|"
                             r"answer (?:the |those )?questions|questions (?:from|on|that come up on) (?:sales )?calls|"
                             r"head-to-head|competitor pages?)\b"),
    "refresh_old_posts": rx(r"\b(?:refresh\w*|updat\w+ (?:the |our |all )?(?:old|existing|outdated|stale|older)|"
                            r"(?:old|older|outdated|stale|existing|out-of-date|out of date) (?:posts?|pages?|content|"
                            r"articles?|blogs?)|content decay|decay\w*|rewrit\w+ (?:old|existing)|back ?catalog)\b"),
    "industry_trends": rx(r"\b(?:trends?|trending|industry news|news (?:in|about) (?:our|the) (?:space|industry|market)|"
                          r"newsjack\w*|timely|what's happening in|current events|regulatory (?:changes|updates)|"
                          r"rapid response)\b"),
    "earn_mentions": rx(r"\b(?:backlinks?|link[- ]?building|get (?:us )?(?:mentioned|linked|cited|featured|quoted)|"
                        r"earn\w* (?:mentions|links|media|coverage)|mentions on (?:other|third-party)|guest posts?|"
                        r"listicles?|roundups?|digital pr|press (?:coverage|mentions)|other sites (?:mention|link|cite))\b"),
    "new_articles": rx(r"\b(?:new (?:articles?|posts?|content|blog posts?|pages on)|net[- ]new|(?:topics|keywords) we "
                       r"(?:don't|do not|haven't) (?:cover|write about|rank for)|content gaps?|topic gaps?|"
                       r"uncovered topics|write (?:about|new)|fresh (?:articles|content)|more (?:articles|posts))\b"),
    "fix_site_errors": rx(r"\b(?:technical seo|tech seo|site errors?|broken links?|crawl\w*|index\w*|404s?|redirects?|"
                          r"site speed|page speed|core web vitals|schema|sitemaps?|canonical\w*|not (?:being|getting) "
                          r"found|can't be found|errors on the site)\b"),
}
CHOICE = rx(r"\b(?:start(?:ing)? with|first|begin with|kick (?:it )?off with|lead with|go with|let's do|let's go with|"
            r"priority|prioriti[sz]e|most important|more important|number one|top (?:of the list|priority)|"
            r"biggest (?:need|win|thing|pain)|urgent|focus (?:on|first)|out of the gate|i'd pick|i'd choose|"
            r"i'd want|we want|we need|what we need|that's the one|day one|matters (?:most|more))\b")
PUT_OFF = rx(r"\b(?:not (?:yet|now|first|right now|a priority|the priority)|later|hold off|park (?:it|that)|parking|"
             r"down the road|phase (?:two|2)|next (?:quarter|year)|eventually|can wait|after (?:that|this)|someday|"
             r"let's not|rather not|not interested|skip)\b")
AGENT_QUESTION = rx(r"\b(?:first agent|start with|first thing|focus|priority|kick off|begin|first)\b")
SUGGESTION = rx(r"\b(?:suggest|recommend|how about|what about|start with|first|i'd|we could|should we|let's|"
                r"propose|thinking)\b")


def goals_in(text: str) -> list[tuple[int, str]]:
    return sorted((m.start(), goal) for goal, regex in GOALS.items() for m in regex.finditer(text))


def first_agent_fact(turns: list[Turn]) -> dict:
    """What the customer agrees the first agent does, as the call last settles it."""
    events = []  # (Line, 'on'/'off', goal)
    for t in turns:
        asked = bool(AGENT_QUESTION.search(t.prompt)) and t.short
        suggested = {g for _, g in goals_in(t.prompt)} if SUGGESTION.search(t.prompt) else set()
        named_any = False
        for clause in clauses(t.own):
            parts = bits(clause)  # "comparison pages first, the refresh can wait": judged part by part
            clause_choice = any(CHOICE.search(b) and not PUT_OFF.search(b) for b in parts)
            if not goals_in(clause):
                if PUT_OFF.search(clause) and len(suggested) == 1:
                    events.append((t.line, "off", next(iter(suggested))))  # "Hmm, maybe later."
                continue
            named_any = True
            for part in parts:
                goals = goals_in(part)
                if not goals:
                    continue
                if PUT_OFF.search(part):
                    events += [(t.line, "off", g) for _, g in goals]
                    continue
                cue = CHOICE.search(part)
                if cue:
                    after = [g for p, g in goals if p >= cue.start()]
                    events.append((t.line, "on", after[0] if after else goals[-1][1]))
                elif clause_choice or asked:
                    events.append((t.line, "on", goals[0][1]))
        if named_any:
            continue
        if len(suggested) == 1 and t.short:
            goal = next(iter(suggested))
            if t.no or PUT_OFF.search(t.own):
                events.append((t.line, "off", goal))
            elif t.yes:
                events.append((t.line, "on", goal))
    current = None
    for ln, what, goal in events:
        if what == "on":
            current = (ln, goal)
        elif current and current[1] == goal:
            current = None  # turned down or put off later in the call
    if not current:
        return not_in_call("first_agent")
    return settled("first_agent", current[0], goal=current[1])


# ===========================================================================
# 10. The live date (live_date)
# ===========================================================================

WEEKDAY_NAMES = {"monday": 0, "tuesday": 1, "tues": 1, "wednesday": 2, "weds": 2, "thursday": 3, "thurs": 3,
                 "friday": 4, "saturday": 5, "sunday": 6}
MONTH_NAMES = {"january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
               "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9,
               "sep": 9, "sept": 9, "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12}
ORDINAL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
                 "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13,
                 "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18,
                 "nineteenth": 19, "twentieth": 20, "twenty-first": 21, "twenty-second": 22, "twenty-third": 23,
                 "twenty-fourth": 24, "twenty-fifth": 25, "twenty-sixth": 26, "twenty-seventh": 27,
                 "twenty-eighth": 28, "twenty-ninth": 29, "thirtieth": 30, "thirty-first": 31}
COUNT_WORDS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4}
WD = r"(monday|tuesday|tues|wednesday|weds|thursday|thurs|friday|saturday|sunday)"
MON = r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|" \
      r"jun|jul|aug|sept|sep|oct|nov|dec)"

LIVE_CUE = rx(r"\b(?:live|go-?live|launch(?:es|ing)?|publish(?:es|ing)?|ship(?:s|ping)?|out the door|"
              r"up on the site|first (?:page|post|piece|article|one)|goes up|go up|be up|ready|up by|out by|"
              r"done by|(?:get|have|put) (?:it|one|something|that|the page|a page) (?:up|out|live|ready|done))\b")
LIVE_QUESTION = rx(r"\b(?:live|launch|publish|first page|go-?live|timeline|by when|target date|"
                   r"when (?:do|would|should) you want)\b")
DATE_EXCLUDE = rx(r"\b(?:vacation|pto|out of (?:the )?office|ooo|on leave|leave|away|off (?:on|from|until|for|next|"
                  r"this|the)|on holiday|audit|board meeting|conference|trade ?show|webinar|offsite|renewal|"
                  r"went live|launched|published|ago|last (?:week|month|year)|birthday|wedding|every|usually|"
                  r"each week)\b")
LIVE_ANSWER_WORDS = 25  # an answer to "when do you want it live?" may run this long
DATE_NEGATED = rx(r"\b(?:not|instead of|rather than)\s+(?:[^\s,]+\s+)?$")


def thanksgiving(year: int) -> date:
    first = date(year, 11, 1)
    return first + timedelta(days=(3 - first.weekday()) % 7 + 21)  # fourth Thursday


def this_weekday(call: date, wd: int) -> date:
    """'Thursday' / 'this Thursday': that week's Thursday, or the coming one if it has passed."""
    d = call - timedelta(days=call.weekday()) + timedelta(days=wd)
    return d if d > call else d + timedelta(days=7)


def next_weekday(call: date, wd: int) -> date:
    """'next Thursday': the Thursday of the following week (weeks start on Monday)."""
    return call - timedelta(days=call.weekday()) + timedelta(days=7 + wd)


def next_day_of_month(call: date, day: int) -> date | None:
    """'the 4th': the next 4th after the call date."""
    y, m = call.year, call.month
    for _ in range(14):
        if day <= calendar.monthrange(y, m)[1] and date(y, m, day) > call:
            return date(y, m, day)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return None


def month_day(call: date, month: int, day: int) -> date | None:
    try:
        d = date(call.year, month, day)
        return d if d >= call else date(call.year + 1, month, day)
    except ValueError:
        return None


def end_of_month(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def holiday(call: date, name: str, before: bool) -> date | None:
    name = name.lower()
    if name == "thanksgiving":
        day = thanksgiving(call.year)
        day = day if day > call else thanksgiving(call.year + 1)
    elif name == "christmas":
        day = month_day(call, 12, 25)
    elif re.match(r"year[- ]end|end of (?:the )?year", name):
        return month_day(call, 12, 31)
    else:
        return None
    return day - timedelta(days=1) if before else day


DATE_RULES = [
    # (pattern, how to turn the match into a date); earlier rules win an overlap
    (rx(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b"),
     lambda m, c: date(int(m[1]), int(m[2]), int(m[3]))),
    (rx(r"\b" + WD + r"\s+after\s+thanksgiving\b"),
     lambda m, c: holiday(c, "thanksgiving", False) + timedelta(days=(WEEKDAY_NAMES[m[1].lower()] - 3) % 7 or 7)),
    (rx(r"\b" + MON + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b"),
     lambda m, c: month_day(c, MONTH_NAMES[m[1].lower()], int(m[2]))),
    (rx(r"\b(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + MON + r"\b"),
     lambda m, c: month_day(c, MONTH_NAMES[m[2].lower()], int(m[1]))),
    (rx(r"\b(\d{1,2})/(\d{1,2})\b"),
     lambda m, c: month_day(c, int(m[1]), int(m[2]))),
    (rx(r"\b" + WD + r"\s+the\s+(\d{1,2})(?:st|nd|rd|th)\b"),
     lambda m, c: next_day_of_month(c, int(m[2]))),
    (rx(r"\bthe\s+(\d{1,2})(?:st|nd|rd|th)\b"),
     lambda m, c: next_day_of_month(c, int(m[1]))),
    (rx(r"\b(?:by|on|before|until|for)\s+the\s+(" + "|".join(sorted(ORDINAL_WORDS, key=len, reverse=True)) +
        r")\b(?!\s+(?:page|agent|one|thing|post|article|draft|week|call|step|time|batch|piece|round|version))"),
     lambda m, c: next_day_of_month(c, ORDINAL_WORDS[m[1].lower()])),
    (rx(r"\bend of next week\b"),
     lambda m, c: next_weekday(c, 4)),
    (rx(r"\bend of (?:this|the) week\b"),
     lambda m, c: this_weekday(c, 4)),
    (rx(r"\bend of next month\b"),
     lambda m, c: end_of_month(end_of_month(c) + timedelta(days=1))),
    (rx(r"\bend of (?:this|the) month\b"),
     lambda m, c: end_of_month(c) if end_of_month(c) > c else end_of_month(c + timedelta(days=1))),
    (rx(r"\b" + WD + r"\s+(?:of\s+)?next week\b"),
     lambda m, c: next_weekday(c, WEEKDAY_NAMES[m[1].lower()])),
    (rx(r"\bnext week(?:'s)?\s+" + WD + r"\b"),
     lambda m, c: next_weekday(c, WEEKDAY_NAMES[m[1].lower()])),
    (rx(r"\bnext\s+" + WD + r"\b"),
     lambda m, c: next_weekday(c, WEEKDAY_NAMES[m[1].lower()])),
    (rx(r"\ba week from\s+" + WD + r"\b"),
     lambda m, c: this_weekday(c, WEEKDAY_NAMES[m[1].lower()]) + timedelta(days=7)),
    (rx(r"\b(?:this\s+(?:coming\s+)?)?" + WD + r"\b"),
     lambda m, c: this_weekday(c, WEEKDAY_NAMES[m[1].lower()])),
    (rx(r"\btomorrow\b"),
     lambda m, c: c + timedelta(days=1)),
    (rx(r"\b(?:in|within)\s+(a|one|two|three|four|\d)\s+weeks?\b"),
     lambda m, c: c + timedelta(weeks=COUNT_WORDS.get(m[1].lower()) or int(m[1]))),
    (rx(r"\b(a|one|two|three|four|\d)\s+weeks?\s+from\s+(?:now|today)\b"),
     lambda m, c: c + timedelta(weeks=COUNT_WORDS.get(m[1].lower()) or int(m[1]))),
    (rx(r"\b(before|by|ahead of)\s+(thanksgiving|christmas|year[- ]end|the end of (?:the )?year|end of (?:the )?year)\b"),
     lambda m, c: holiday(c, re.sub(r"^the ", "", m[2]), m[1].lower() != "by")),
]


def find_dates(text: str, call: date) -> list[tuple[int, date]]:
    """Calendar dates said in a text, worked out from the call date; 'not Thursday' is skipped."""
    taken, found = [], []
    for pattern, resolve in DATE_RULES:
        for m in pattern.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            try:
                d = resolve(m, call)
            except (ValueError, TypeError):
                d = None
            if d and not DATE_NEGATED.search(text[:m.start()]):
                found.append((m.start(), d))
    return sorted(found)


def live_date_fact(turns: list[Turn], call: date | None) -> dict:
    """The date the customer wants the first page live by; last statement wins."""
    if not call:
        return not_in_call("live_date")
    events = []  # (Line, date)
    for t in turns:
        own_live = bool(LIVE_CUE.search(t.own))
        asked = bool(LIVE_QUESTION.search(t.prompt)) and len(t.own.split()) <= LIVE_ANSWER_WORDS \
            and not DATE_EXCLUDE.search(t.prompt)
        picked = None
        for clause in clauses(t.own):
            if DATE_EXCLUDE.search(clause):
                continue  # time off, audits, past events, a regular schedule
            dates = find_dates(clause, call)
            if dates and (LIVE_CUE.search(clause) or own_live or asked):
                picked = dates[-1][1]
        if picked is None and t.yes and t.short and LIVE_CUE.search(t.prompt):
            for clause in clauses(t.prompt):  # "So live by Thursday the 4th?" "Yes."
                if not DATE_EXCLUDE.search(clause):
                    dates = find_dates(clause, call)
                    if dates:
                        picked = dates[-1][1]
        if picked:
            events.append((t.line, picked))
    if not events:
        return not_in_call("live_date")
    ln, d = events[-1]
    return settled("live_date", ln, date=d.isoformat())


# ===========================================================================
# 11. The report (report)
# ===========================================================================

REPORT_ASK = rx(r"\b(?:want(?:s)? to see|need(?:s)? to see|like to see|love to see|show(?:s|ing)? (?:me|us|the|what|"
                r"how|whether)|care(?:s)? (?:about|most)|report(?:s|ing)? (?:on|back)|(?:in|on) the (?:report|"
                r"dashboard)|the (?:weekly |monthly )?(?:report|dashboard|readout|update)|reporting|what matters|"
                r"matters (?:to|most)|measured? (?:on|by)|judged? (?:on|by)|prove|the (?:number|metric)s? (?:i|we|"
                r"my|our|that)|kpis?|success (?:looks like|is|means)|bottom line|what i(?:'m| am) (?:looking|"
                r"watching) for)\b")
REPORT_QUESTION = rx(r"\b(?:report\w*|dashboard|readout|measure|metrics?|kpis?|success|show you|see each week|"
                     r"see every)\b")
REPORT_KINDS = [
    ("other", rx(r"\b(?:ai (?:answers|citations|mentions|visibility|search|overviews)|answer engines?|llms?|"
                 r"cited|citations|chatgpt|perplexity|gemini|copilot|"
                 r"share of voice|brand mentions|mentions|backlinks|engagement|time on page|output|pages (?:published|"
                 r"shipped)|how many (?:pages|posts|articles)|content velocity|velocity|subscribers)\b")),
    ("traffic_or_rankings", rx(r"\b(?:traffic|rankings?|rank(?:s|ing)?|positions?|impressions|clicks|sessions|"
                               r"visits|visitors|organic|keywords?|seo|page ?views|search (?:performance|visibility))\b")),
    ("leads_or_pipeline", rx(r"\b(?:leads?|pipeline|demos?|demo requests|sign-?ups|trials?|mqls?|sqls?|"
                             r"opportunit(?:y|ies)|opps|deals|revenue|bookings|conversions?|arr|influenced|sourced|"
                             r"form fills|inbound)\b")),
]
METRIC_NOT_BEFORE = rx(r"\b(?:not|no|don't care about|do not care about|less|forget|instead of|rather than|over|"
                       r"beyond|other than|without|ignore)\s+(?:\S+\s+){0,2}$")
METRIC_NOT_AFTER = rx(r"^\W*(?:\S+\s+){0,3}?(?:is (?:a )?vanity|are vanity|doesn't matter|don't matter|is nice|"
                      r"are nice|is fine|is whatever|is secondary|is less important|matters less)\b")


METRIC_LATER = rx(r"\b(?:later|eventually|down the road|next (?:quarter|year)|phase (?:two|2)|someday|nice to have|"
                  r"bonus)\b")
METRIC_STRESS = rx(r"\b(?:mostly|mainly|primarily|really|most|above all|first and foremost|only|just|"
                   r"what (?:i|we) (?:really )?care about|the (?:main|big|real) (?:thing|one))\b")


def report_fact(turns: list[Turn]) -> dict:
    """What the customer asks the regular report to show, as the call last settles it.

    Within a line, a stressed metric ("mostly pipeline") wins; within one phrase, leads beat
    traffic ("demo requests from organic" asks for demo requests). Across lines, the last line wins.
    """
    current = None  # (Line, kind)
    for t in turns:
        asked = bool(REPORT_QUESTION.search(t.prompt)) and t.short
        if not REPORT_ASK.search(t.own) and not asked:
            continue  # a number said in passing is not a request
        line_pick, stressed_pick, unwanted = None, None, set()
        for clause in clauses(t.own):
            for bit in bits(clause):
                hits, taken = [], []
                for kind, regex in REPORT_KINDS:
                    for m in regex.finditer(bit):
                        if any(m.start() < e and s < m.end() for s, e in taken):
                            continue
                        taken.append((m.start(), m.end()))
                        wanted = not (METRIC_NOT_BEFORE.search(bit[:m.start()])
                                      or METRIC_NOT_AFTER.search(bit[m.end():]) or METRIC_LATER.search(bit))
                        hits.append((m.start(), kind, wanted))
                wanted_kinds = [k for _, k, w in sorted(hits) if w]
                unwanted |= {k for _, k, w in hits if not w}
                if not wanted_kinds:
                    continue
                pick = "leads_or_pipeline" if "leads_or_pipeline" in wanted_kinds else wanted_kinds[-1]
                line_pick = pick
                if METRIC_STRESS.search(bit):
                    stressed_pick = pick
        pick = stressed_pick or line_pick
        if pick:
            current = (t.line, pick)
        elif current and current[1] in unwanted:
            current = None  # "actually, forget traffic"
    if not current:
        return not_in_call("report")
    return settled("report", current[0], kind=current[1])


# ===========================================================================
# 12. Risks (risk)
# ===========================================================================

NOT_AWAY_PHRASES = rx(r"\b(?:kick(?:s|ed|ing)?|sign(?:s|ed|ing)?|log(?:ged)?|turn(?:ed)?|hand(?:ed|ing)?|back|"
                      r"cut|pay|paid|pull(?:ed)?|show|start(?:ed|ing)?|tip(?:ped)?|fall(?:s)?|fell|drop(?:s|ped)?|"
                      r"rip(?:ped)?|time)[- ]off\b")
# access: a login or access that is missing or slow
RISK_ACCESS = rx(r"\b(?:access|log-?ins?|credentials|permissions?|admin(?: rights| access| seat)?|sso|okta|passwords?|"
                 r"api keys?|seats?|licen[cs]es?|provision\w*|locked out|get you (?:into|in|on)|add you to|invite you)\b")
RISK_ACCESS_GAP = rx(r"\b(?:don't have|do not have|doesn't have|haven't|hasn't|no one has|nobody has|only (?:one|person)|"
                     r"only \w+ (?:has|have)|who has|not sure who|need(?:s|ed)? to (?:get|request|set up|provision|grant|"
                     r"approve|find|dig up)|waiting (?:on|for)|slow|takes? (?:a |two |three |\d+ )?(?:days?|weeks?|"
                     r"forever|a while)|took (?:a |two |\d+ )?(?:days?|weeks?|forever)|ticket|not yet|missing|lost|"
                     r"expired|has to (?:grant|give|approve|add)|have to ask|security review|tricky|pain|nightmare|"
                     r"stuck|blocked|hard to get|forever|(?:with|through) the agency|agency (?:has|owns|controls|holds|"
                     r"manages))\b|(?-i:\bIT\b)")
RISK_AGENCY_HOLDS = rx(r"\b(?:the |our )?agency (?:has|owns|controls|holds|manages|runs) (?:the |our |all (?:the )?)?"
                       r"(?:site|website|logins?|admin|accounts?|keys|cms|webflow|wordpress|access)\b")
# letting the platform in at all (IT, security or procurement review) is an access risk, not a page approval
RISK_VENDOR_REVIEW = rx(r"(?-i:\bIT\b)|\b(?:security (?:review|team|questionnaire)|infosec|procurement|vendor (?:review|"
                        r"approval|onboarding)|it (?:team|department))\b")
# approval: an extra reviewer or a slow approval
RISK_REVIEWER = rx(r"\b(?:legal|lawyers?|counsel|compliance|founder|co-?founder|ceo|product marketing|pmm)\b")
RISK_SLOW = rx(r"\b(?:slow|takes? (?:a |two |three |\d+ )?(?:days?|weeks?|forever|a while)|backlog|bottleneck|delay\w*|"
               r"forever|queue|turnaround|slammed|swamped|underwater|stretched|busy)\b")
RISK_APPROVAL_WORD = rx(r"\b(?:approv\w+|sign-?off|signs? off|review\w*)\b")
RISK_SOME_PAGES = rx(r"\b(?:looks? at|reviews?|checks?|wants? to see|likes? to see|signs? off|approves?)\b")
# person_away: someone who will be away
RISK_AWAY = rx(r"\b(?:out of (?:the )?office|ooo|vacation|pto|on leave|(?:parental|maternity|paternity|medical) leave|"
               r"going on leave|leave (?:starting|from|next|in|for)|(?:be|is|i'm|i am|she's|he's|they're|we're|"
               r"i'll be|she'll be|he'll be) (?:out|away|off)\b|out (?:next|from|starting|until|for|all|the week|"
               r"that week|over)|away (?:next|from|for|until|that)|off (?:next|from|for|until|that|the week)|"
               r"traveling|travelling|offsite|sabbatical|honeymoon|won't be (?:around|here|available|reachable)|"
               r"unavailable|taking (?:time|a week|two weeks|the week) off|time off|(?:be|am|i'm|she's|he's|we're|"
               r"they're|i'll be|she'll be|he'll be) (?:at|in) (?:a |the )?(?:conference|offsite|summit|trade ?show))\b")
RISK_AWAY_NOT = rx(r"\b(?:nobody|no one|no-one)(?:'s| is| will be)? (?:out|away|off)\b|\beveryone(?:'s| is) "
                   r"(?:around|here)\b|\b(?:was|were) (?:out|away|off)\b|\b(?:got|just|came) back\b")
# no_owner: nobody owns something
RISK_NO_OWNER = rx(r"\b(?:nobody|no one|no-one)(?:'s| is)? (?:really )?(?:owns?|owned|responsible|in charge|manages|"
                   r"maintains|looks after|handles|runs|assigned)\b|\bno (?:clear |real )?owner\b|"
                   r"\bnot sure who (?:owns|handles|manages|runs|is responsible)\b|\b(?:owner|ownership) is "
                   r"(?:unclear|tbd)\b|\bfell through the cracks\b|\borphan\w*|\bunowned\b|\b(?:nobody's|no one's) "
                   r"(?:job|responsibility)\b|\b(?:since|after|when) \w+ (?:left|quit)\b|\bhaven't (?:replaced|"
                   r"backfilled)\b|\bno (?:replacement|backfill)\b|\bwe don't have (?:anyone|anybody|a person|someone) "
                   r"(?:on|for|doing|owning|running)\b|\bfalls on whoever\b|\bwhoever has time\b")
# deadline: a date to meet
RISK_DEADLINE = rx(r"\b(?:deadline|hard (?:date|stop|deadline)|can't slip|no later than|(?:must|has to|have to|needs? to) "
                   r"be (?:live|up|out|done) (?:by|before)|in time for|ahead of (?:the|our)|before (?:the|our) "
                   r"(?:launch|event|conference|board|webinar|release|announcement|campaign)|(?:launch|release|"
                   r"announcement|webinar|event|conference|trade ?show|board meeting|campaign)\b[^.?!]{0,40}\b(?:on|by) "
                   r"(?:the )?(?:\d|monday|tuesday|wednesday|thursday|friday|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|"
                   r"nov|dec))")
# other: a freeze, migration or rebrand counts on its own; capacity words need a blocking word
RISK_OTHER_STRONG = rx(r"\b(?:code freeze|content freeze|change freeze|migration|migrating|redesign|rebrand(?:ing)?|"
                       r"re-?platform\w*)\b")
RISK_OTHER_DONE = rx(r"\b(?:was|were|finished|done|completed|last year|ago|wrapped)\b")
RISK_OTHER = rx(r"\b(?:freeze|budget|headcount|bandwidth|capacity|slammed|swamped|stretched|short-?staffed|"
                r"dev (?:time|resources|capacity)|engineering (?:time|resources|capacity|backlog)|sprint|holidays?)\b")
RISK_BLOCKING = rx(r"\b(?:slow|block\w*|delay\w*|hold (?:us|things|it) up|risk|worr\w+|concern\w*|problem|issue|tight|"
                   r"crunch|busy|slammed|swamped|stretched|can't|won't|until|freeze|no (?:time|bandwidth|capacity)|"
                   r"limited)\b")
RISK_SOLVED = rx(r"\b(?:already (?:have|has|got|gave|given|set|sent|granted|added|done|sorted|fixed|handled|in place|"
                 r"taken care of)|(?:is|are|'s|been|got) (?:sorted|fixed|resolved|handled|taken care of)|"
                 r"not (?:an issue|a problem|a blocker|a concern)|won't be (?:an issue|a problem)|"
                 r"shouldn't be (?:an issue|a problem)|we're (?:fine|good|covered|all set)|all set)\b")
RISK_LATER = rx(r"\b(?:next year|next quarter|in (?:q[1-4]|20\d\d|the spring|the summer|the fall|the new year|"
                r"a few months)|down the road|eventually|someday|months from now|later (?:this|next) year|"
                r"long[- ]term|after the new year)\b")
# One kind per line; when a line fits several, the most specific wins.
RISK_PRIORITY = ["person_away", "access", "no_owner", "approval", "deadline", "other"]


def risk_kind(text: str) -> str | None:
    """The kind of go-live risk one customer line raises (None if solved, far off or not a risk)."""
    if RISK_SOLVED.search(text) or RISK_LATER.search(text):
        return None
    kinds = set()
    away_text = NOT_AWAY_PHRASES.sub(" ", text)
    if RISK_AWAY.search(away_text) and not RISK_AWAY_NOT.search(away_text):
        kinds.add("person_away")
    if (RISK_ACCESS.search(text) and RISK_ACCESS_GAP.search(text)) or RISK_AGENCY_HOLDS.search(text) \
            or (RISK_VENDOR_REVIEW.search(text) and (RISK_APPROVAL_WORD.search(text) or RISK_SLOW.search(text))):
        kinds.add("access")
    if RISK_NO_OWNER.search(text):
        kinds.add("no_owner")
    if any((RISK_REVIEWER.search(c) and (REVIEW_CUE.search(c) or APPROVE_CUE.search(c)))   # "legal checks it"
           or (RISK_APPROVAL_WORD.search(c) and RISK_SLOW.search(c))                       # "approvals are slow"
           or (RISK_SOME_PAGES.search(c) and PARTIAL_CUE.search(c))                        # "Sana looks at some pages"
           or (COMPARE_CUE.search(c) and (APPROVE_CUE.search(c) or COMPARE_SIGN_CUE.search(c))
               and not EVERY_PAGE.search(c) and not re.search(r"\b(?:nobody|no one|not)\b", c, re.I))
           # ^ "competitor claims go through Omar"
           for c in clauses(text)):
        kinds.add("approval")
    if RISK_DEADLINE.search(text):
        kinds.add("deadline")
    if any((RISK_OTHER_STRONG.search(c) and not RISK_OTHER_DONE.search(c))
           or (RISK_OTHER.search(c) and RISK_BLOCKING.search(c)) for c in clauses(text)):
        kinds.add("other")
    return next((k for k in RISK_PRIORITY if k in kinds), None)


def risk_facts(turns: list[Turn]) -> list[dict]:
    """One fact per line; a turn split over two lines by the same speaker, same kind, is kept once."""
    facts = []
    last: tuple[Line, dict] | None = None
    for t in turns:
        kind = risk_kind(t.own)
        if not kind:
            continue
        if last and last[0].num == t.line.num - 1 and last[0].speaker == t.line.speaker \
                and last[1]["kind"] == kind:
            last[1]["evidence"].append(t.line.id)  # same thought, continued on the next line
            last = (t.line, last[1])
            continue
        fact = settled("risk", t.line, kind=kind, evidence=[t.line.id])
        facts.append(fact)
        last = (t.line, fact)
    return facts


# ===========================================================================
# 13. Putting it together
# ===========================================================================

_BOOK: ToolBook | None = None


def tool_book() -> ToolBook:
    global _BOOK
    if _BOOK is None:
        _BOOK = ToolBook(TOOLS_FILE)
    return _BOOK


def read_transcript(text: str, call_id: str | None = None) -> dict:
    header, people, lines = read_call(text)
    call_id = call_id or header.get("call", "unknown")
    try:
        call_date = date.fromisoformat(header.get("date", ""))
    except ValueError:
        call_date = None
    roster = Roster(people)
    turns = make_turns(lines)
    book = tool_book()

    tools, publish_items = tool_facts(turns, book)
    site_fact, replaced = site_custom_fact(turns, publish_items, book)
    facts = [f for f in tools if not (f.get("role") == "publish" and f.get("tool") in replaced)]
    facts.append(site_fact)
    facts.append(approver_fact(turns, roster))
    facts.append(compare_signoff_fact(turns, roster))
    facts += rule_facts(turns, book)
    facts += legal_claim_facts(turns)
    facts += source_facts(turns, header, roster, call_date)
    facts.append(first_agent_fact(turns))
    facts.append(live_date_fact(turns, call_date))
    facts.append(report_fact(turns))
    facts += risk_facts(turns)
    return {"call": call_id, "version": "baseline", "state": "read", "facts": facts}


USAGE = "usage: python3 baseline.py <call id> [<call id> ...]\n       python3 baseline.py --file <path>"


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help"}:
        print(USAGE, file=sys.stderr)
        return 2
    if argv[0] == "--file":
        if len(argv) != 2:
            print(USAGE, file=sys.stderr)
            return 2
        path = Path(argv[1])
        text = path.read_text(encoding="utf-8")
        header_id = read_call(text)[0].get("call")
        result = read_transcript(text, header_id or path.stem)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    status = 0
    for call_id in argv:
        source = CALLS_DIR / f"{call_id}.txt"
        if not source.exists():
            print(f"no transcript at {source}", file=sys.stderr)
            status = 1
            continue
        result = read_transcript(source.read_text(encoding="utf-8"), call_id)
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        target = OUT_DIR / f"{call_id}.json"
        target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {target}")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
