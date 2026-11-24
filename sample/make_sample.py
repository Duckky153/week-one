#!/usr/bin/env python3
"""Plans which case kinds go in which sample call (a fixed seed), and writes one slot sheet per call.

Sample data. The slot sheets tell the AI writers of the first-family calls what each call must contain; the
writers invent the words. The three calls written by a different AI family get no slot sheet (see the plan).

    python3 sample/make_sample.py            # writes sample/slots/*.json
"""
import json
import pathlib
import random

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "slots"
SEED = 20261124

KINDS = {
    1: "A tool in use, said plainly (name it and what it is used for).",
    2: "A tool they dropped (\"we moved off X last year\"). It must not be keyed as in use.",
    3: "A tool they are only looking at. It must not be keyed as in use.",
    4: "One tool doing two jobs (for example the blog and the CRM in the same product), each role said.",
    5: "A role the plan needs with no tool named (\"the thing the agency set up\"). Keyed as not in the call for that role.",
    6: "The approver said plainly.",
    7: "The approver changes during the call; the later person is the approver.",
    8: "The approver named by job title only (\"our CMO signs off\"), and that title is an attendee.",
    9: "No approver settled. Key it not in the call, with the evidence lines.",
    10: "An extra reviewer for some pages (legal, or a founder who checks some pages). A risk of kind approval, not the approver.",
    11: "A brand rule said plainly.",
    12: "A brand rule with no rule words (\"cheap makes us sound flimsy\").",
    13: "A wish with no rule in it (\"make it good\"). Not a rule.",
    14: "A remark about a document (\"the brand guide nobody reads\"). Not a rule.",
    15: "A rule changed or narrowed later in the call. Key the final form at the later line.",
    16: "A rule said twice. One rule; both lines acceptable.",
    17: "A claim not to make (\"don't say we're certified\"). A rule that keeps the don't.",
    18: "The first agent agreed plainly.",
    19: "A strategist suggestion for the first agent the customer turns down or puts off, before or after the real choice.",
    20: "The customer changes their mind about the first agent; the later goal counts.",
    21: "The first agent is not settled on the call. Key it not in the call.",
    22: "A live-by date said plainly.",
    23: "Other dates nearby (time off, an audit month, a launch last year) that are not the live date.",
    24: "A relative live date (\"the 4th\", \"next Thursday\"); key the real calendar date from the call date.",
    25: "No live date. Key it not in the call.",
    26: "Risks of several kinds (access, approval, person away, no owner, deadline).",
    27: "A problem already solved (\"that used to bite us, it's fixed now\"). Not a risk.",
    28: "A change planned much later (\"we're moving CRMs next year\"). Not a risk.",
    "S1": "The site named early as an old product, now a custom or in-house build (site_custom true). Decoy: a product they are only considering.",
    "S2": "The report asked as traffic or rankings (decoy option: traffic mentioned in passing while leads are what they ask to see).",
    "S3": "A context source said to be out of date (decoy elsewhere: one that \"could be better\", which is not out of date).",
    "S4": "Who signs off competitor claims (decoy: a general reviewer who reads every page).",
    "S5": "A claim about their own product that legal must clear (security, a certification, a measured result). Decoy: the same kind of claim about a competitor.",
}

GROUPS = {
    "approver": [6, 7, 8, 9],
    "first": [18, 20, 21, 19],
    "date": [22, 24, 25, 23],
    "tools_extra": [2, 3, 4, 5],
    "rules_extra": [12, 13, 14, 15, 16, 17],
    "risk_extra": [27, 28, 10],
    "new": ["S1", "S2", "S3", "S4", "S5"],
}

INDUSTRIES = [
    "scheduling software for veterinary clinics",
    "bid management software for commercial builders",
    "route planning software for school bus operators",
    "inventory software for craft breweries",
    "monitoring software for commercial laundries",
    "sensor software for farm irrigation",
    "ticketing software for small museums",
    "dispatch software for HVAC service companies",
    "ordering software for wholesale bakeries",
    "catalog software for public libraries",
]

DATES = ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-23", "2026-11-24", "2026-11-30"]

FEATURED = {
    "call": "S01",
    "company": "Northpane",
    "what_it_sells": "maintenance software for truck and delivery fleets",
    "date": "2026-11-16",
    "length": "about 100 to 110 lines",
    "attendees": [
        "a strategist (first name only)",
        "Maren (last name yours), CMO",
        "Renee (last name yours), Head of Content (she is NOT on the call; she is named only later in the week, so she never appears in this call)",
        "Wes (last name yours), Product Marketing Lead",
        "Lee (last name yours), Marketing Operations",
        "Tomas (last name yours), Web Engineer (joins late)",
    ],
    "must_contain": [
        "Around line 70: the strategist asks who signs off on web pages. Maren: Ellis did; he left in October. Two lines later Maren: she can't read every page; she'll find someone. Nobody else is named as approver. Key approver not_in_call with these lines as evidence_lines, and each as a risk (no_owner or approval).",
        "Early, Maren or Lee names an old site product (Webflow or WordPress) as where the blog is. Later Tomas, joining late, says the site is their own build now, engineering owns it; the old product was replaced. site_custom true at Tomas's line; the old product is a trap (not publish).",
        "HubSpot is their CRM (leads and deals) and also where they send marketing email; Gong records sales calls. One of these is named in two roles across the call; key each real role, and trap a wrong one.",
        "Wes: the competitor battlecard is about two years old. Wes also says anything about competitors goes through him. Key source competitor stale true; compare_signoff Wes.",
        "A brand rule with no rule words, and two plain brand rules; one of them is 'don't say we're SOC 2 certified' style (keep the don't). Exactly three brand rules in total.",
        "Separately, a customer line states as fact that the product is SOC 2 certified (Lee or Maren, saying they want it on every page). Key it as a legal_claim. Also a line about a competitor's security claim (not a legal_claim).",
        "The first agent: the strategist suggests new articles; Maren first leans to refreshing old posts, then settles on comparison pages ('buyers keep asking how we stack up against Roadwise'). Key first_agent comparison_answers at the settling line.",
        "Maren: about a third of our deals mention Roadwise (the main competitor). Roadwise is the competitor; never name a real company.",
        "The report: Maren asks to see traffic going up; then agrees leads and deals go in too. Key report traffic_or_rankings at her ask line.",
        "The live date: agreed as this Thursday (Nov 19) for the first page. Key live_date 2026-11-19. Also mention another date nearby (a trade show in March, or someone's time off in December) that is not the live date.",
        "Product docs: Lee mentions the help center docs are current. Key source product_docs, stale false. No style guide is named (not_in_call), or a remark about one that nobody reads (not a rule, not a source).",
        "Risks: the approver gap; a person away (someone out the week after); site access needs Tomas. Key each with its kind.",
    ],
}


def plan():
    rng = random.Random(SEED)
    calls = []
    scored = [f"S{n:02d}" for n in range(2, 8)]
    practice = [f"P{n:02d}" for n in range(1, 5)]
    inds = INDUSTRIES[:]
    rng.shuffle(inds)
    for idx, cid in enumerate(scored + practice):
        k = idx if cid.startswith("S") else idx + 1
        sheet = [1, 11, 26,
                 GROUPS["approver"][k % 4],
                 GROUPS["first"][k % 4],
                 GROUPS["date"][k % 4],
                 GROUPS["tools_extra"][k % 4],
                 GROUPS["tools_extra"][(k + 2) % 4],
                 GROUPS["rules_extra"][k % 6],
                 GROUPS["rules_extra"][(k + 3) % 6],
                 GROUPS["risk_extra"][k % 3],
                 GROUPS["new"][k % 5],
                 GROUPS["new"][(k + 2) % 5]]
        if GROUPS["first"][k % 4] == 19:
            sheet.append(18)
        if GROUPS["date"][k % 4] == 23:
            sheet.append(22)
        calls.append({
            "call": cid,
            "set": "scored" if cid.startswith("S") else "practice",
            "what_it_sells": inds[idx % len(inds)],
            "date": DATES[idx % len(DATES)],
            "length": "80 to 110 lines",
            "kinds": [{"kind": str(x), "what": KINDS[x]} for x in sheet],
            "also": "About 12 keyed facts and about 6 misleading lines in all. Every one-per-call slot in tests/LABELING.md is keyed, as a fact or not_in_call.",
        })
    return calls


def main():
    OUT.mkdir(exist_ok=True)
    calls = plan()
    covered = {k["kind"] for c in calls if c["set"] == "scored" for k in c["kinds"]}
    featured_kinds = {"1", "4", "9", "10", "11", "12", "17", "19", "20", "22", "23", "26", "S1", "S2", "S3", "S4", "S5"}
    missing = [str(k) for k in KINDS if str(k) not in covered | featured_kinds]
    assert not missing, f"kinds not covered in the scored set: {missing}"
    (OUT / "S01.json").write_text(json.dumps({**FEATURED, "set": "scored", "note": "Sample data. The page's call, written by design."}, indent=1))
    for c in calls:
        (OUT / f"{c['call']}.json").write_text(json.dumps({**c, "note": "Sample data."}, indent=1))
    print(f"wrote {len(calls) + 1} slot sheets; every kind is in the scored set")


def crm():
    """Northpane's CRM export: 40 sample deals, 19 open, 6 of the open ones listing Roadwise. No company names."""
    import csv
    rng = random.Random(SEED + 1)
    stages_open = ["Discovery"] * 6 + ["Demo"] * 6 + ["Proposal"] * 4 + ["Negotiation"] * 3
    stages_closed = ["Closed won"] * 11 + ["Closed lost"] * 10
    stages = stages_open + stages_closed
    rng.shuffle(stages)
    open_idx = [i for i, s in enumerate(stages) if s in set(stages_open)]
    roadwise_open = set(rng.sample(open_idx, 6))
    closed_idx = [i for i, s in enumerate(stages) if s not in set(stages_open)]
    roadwise_closed = set(rng.sample(closed_idx, 7))
    fleets = ["last-mile delivery", "regional trucking", "utility fleet", "municipal fleet", "rental fleet"]
    sources = ["blog", "referral", "outbound", "event", "paid search", "direct"]
    rows = []
    for i, stage in enumerate(stages):
        comp = "Roadwise" if (i in roadwise_open or i in roadwise_closed) else rng.choice(["none", "none", "unknown", "other"])
        created = f"2026-{rng.randint(6, 10):02d}-{rng.randint(1, 28):02d}"
        rows.append({"deal": f"Deal {1001 + i}", "stage": stage, "fleet": rng.choice(fleets),
                     "vehicles": rng.choice([40, 75, 120, 180, 260, 400, 650]), "competitor": comp,
                     "source": rng.choice(sources), "created": created})
    out = HERE / "crm"
    out.mkdir(exist_ok=True)
    with open(out / "deals.csv", "w", newline="") as f:
        f.write("# Sample data. Made up. Northpane's CRM export, 2026-11-17.\n")
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote sample/crm/deals.csv: {len(rows)} deals, {len(open_idx)} open, {len(roadwise_open)} open listing Roadwise")


if __name__ == "__main__":
    main()
    crm()
