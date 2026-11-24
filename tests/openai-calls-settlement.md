# Settling the S08, S09 and S10 answer keys

Sample data. Made up.

Two keys were written for each call: one by the AI that wrote the call (`tests/keys-openai-original/<id>.json`, "OpenAI" below) and one by an independent reader (`tests/keys-claude-label/<id>.json`, "Claude" below). A third, fresh reader compared them using only the call text and `tests/LABELING.md`. The settled keys are in `tests/keys/<id>.json`. `check_keys.py S08 S09 S10` prints `checked 3 calls: ok`.

How the counting works:
- An **agreed item** is a fact where both keys give the same value and the same `acceptable_lines`. Rules count as the same rule when they ban the same thing with the same lines, even if the sentence is worded differently.
- A **disagreement** is one of three things: an item that only one key has, a value that differs, or a single acceptable line that only one key lists. Each one was decided separately, so an item can come out with lines from both keys.
- Traps are logged on their own below. They are not counted as disagreements.

## S08 (Pernlume Systems, call date 2026-11-17)

| # | Item | OpenAI key | Claude key | Decision | Line quoted | LABELING.md rule that decided it |
|---|---|---|---|---|---|---|
| 1 | Rule about what to call customers | Two rules: "greenhouse operators, not growers" (never_say growers; L30, L31) and "do not call customers farmers" (never_say farmers; L31) | One rule: greenhouse operators, never growers (even in a quote) or farmers; never_say growers, farmers; L30, L31 | **Claude**: one rule, never_say `growers`, `farmers`, lines L30 and L31 | L31 "Actually, don't use “growers” even in a quote; don't call them “farmers,” either." | Brand rules: "A rule changed or narrowed later is keyed in its final form, at the later line", and "list in `never_say` any word the rule bans". L31 starts with "Actually" and adds "either", so it changes the L30 rule. It is not a new rule. |
| 2 | product_docs source, line L79 | not listed | listed | **Claude** (include) | L79 "I'll send the current manual and terminology sheet after this." | Lines: `acceptable_lines` is "every customer line that states it ... and a restatement". L79 names the manual and calls it current, the same as L89, which both keys list. |
| 3 | style_guide source, line L79 | not listed | listed | **Claude** (include) | L79 (same line). The "terminology sheet" is the Voice and Terms Sheet from L34-L35. | Lines: a restatement. The line names the sheet and calls it current. |
| 4 | approval risk, line L44 | not listed | listed | **Claude** (include) | L44 "Legal needs to clear that measured claim again before it appears on a public page." | Risks: `approval` is "an extra reviewer or a slow approval". Legal has to clear the claim before it is published, and L53 says the first page needs that sentence. |
| 5 | approval risk, line L81 | listed | not listed | **OpenAI** (include) | L81 "We need the legal request moving today to keep that six-day review inside the fourth." | Lines: every customer line that states it. L81 repeats the six-day legal review and says it puts pressure on the date. It also stays in the deadline risk. |
| 6 | deadline risk, line L65 | listed | not listed | **Claude** (exclude) | L65 "It needs to be live by December 4, before our distributor meeting on December 7." | Risks: "A customer line that says something could slow or block going live". L65 states the live-by date, which is keyed under `live_date`, and names nothing that could slow it. The deadline line is L81, which names a date the team has to meet ("today"). |
| 7 | deadline risk, line L68 | listed | not listed | **Claude** (exclude) | L68 "Yes, one comparison page has to be live by then for the distributor meeting." | Same as #6. The line confirms the live date. It does not name a risk to it. |

## S09 (Quenfara, call date 2026-11-18)

| # | Item | OpenAI key | Claude key | Decision | Line quoted | LABELING.md rule that decided it |
|---|---|---|---|---|---|---|
| 1 | Google Search Console (search_data), line L85 | not listed | listed | **Claude** (include) | L85 "Search Console is ours; the agency's Looker PDF is a file, not our working login." | Lines: a restatement that this is the tool they use today. |
| 2 | site_custom, line L09 | not listed | listed | **Claude** (include) | L09 "Wix is where we publish now." | Their own site: "`false` if a named product is where pages go today". L09 says exactly that. |
| 3 | site_custom, line L11 | not listed | listed | **Claude** (include) | L11 "We stopped publishing there in spring; it's a read-only archive. Wix is current." | Same as #2. |
| 4 | Franchise rule, `never_say` | `["franchise"]` | `[]` | **Claude**: `[]` | L42 (Tavren) "the word itself isn't forbidden across the site." L43 (Ressa) "Right, I said that too broadly. Don't call independently owned groups franchises." | Brand rules: a narrowed rule is keyed in its final form, and `never_say` lists "any word the rule bans". The final rule bans one use of the word. It does not ban the word, which L42 says is allowed. |
| 5 | access risk, line L69 | not listed | listed | **Claude** (include) | L69 "That's why the page will need manual checking until we get access." | Risks: `access` is "a login or access that is missing or slow". The line names the missing access and the slowdown it causes. |
| 6 | person_away risk, line L74 | not listed (keyed as a deadline risk instead) | listed | **Claude** (include) | L74 "If copy arrives after Ressa leaves on the 30th, she'll have one day to review before December 4." | Risks: `person_away` is "someone who will be away". What could slow the page is Ressa's absence. |
| 7 | deadline risk (whole item) | present, line L74 | absent | **Claude** (no deadline risk) | L74 (as above). L64 "Let's target Friday, December 4, for the first FAQ page to be live." | Risks: `deadline` is "a date to meet". The only date the team sets is the live target. The dates in L74 are Ressa's leave date and that live date. Nobody names another date to meet. |

## S10 (Ruvathic, call date 2026-11-19)

| # | Item | OpenAI key | Claude key | Decision | Line quoted | LABELING.md rule that decided it |
|---|---|---|---|---|---|---|
| 1 | HubSpot (leads_and_deals), line L69 | listed | not listed | **OpenAI** (include) | L69 "Weekly is fine; HubSpot stage data refreshes Mondays." | Lines: a restatement. It names HubSpot as the place that holds the lead and opportunity stage data from L18. |
| 2 | Fathom (sales_calls), line L73 | listed | not listed | **Claude** (exclude) | L73 "Yes, but only call notes where sales asks recurring buyer questions; not every conversation." | Lines: the line must state the fact. L73 answers L72 ("Is Fathom useful as context..."), so it confirms that Fathom is useful. It does not say Fathom records the calls, and it does not name Fathom. |
| 3 | compare_signoff, line L31 | not listed | listed | **Claude** (include) | L31 "I read homepage copy if asked, but comparisons are what I'm actually responsible for." | Who signs off competitor claims: Mirev says himself that he owns comparisons. |
| 4 | compare_signoff, line L33 | listed | not listed | **OpenAI** (include) | L33 "Yes, give me a few workdays for comparison pages; if I'm tied up, it can sit." | Lines: a customer's confirming line. L33 confirms L32 in the same way that L78, which both keys list, confirms L77. |
| 5 | Harbor spelling rule, `never_say` | `[]` | `["harbour"]` | **Claude**: `["harbour"]` | L40 "And spell harbor without a u; that's how our U.S. customers expect it." | Brand rules: "list in `never_say` any word the rule bans". The rule bans the spelling "harbour". |
| 6 | Rule "Do not publish the 98% ... result until legal clears it" (L51) | present | absent | **Claude** (not a rule) | L51 "They have not cleared that result, so keep the number out until they do." | `legal_claim` covers a claim about the customer's own product that "legal or compliance would need to clear before it is published". L51 is that hold, and both keys already list it under `legal_claim`. It lasts only "until they do", so it is not a lasting rule for how the content must be written. |
| 7 | competitor source, line L74 | listed | not listed | **OpenAI** (include) | L74 "Especially the questions about integrations, because the old comparison notes are off." | Lines: a restatement that the battlecard is out of date (`stale`). |
| 8 | live_date, line L62 | listed | not listed | **Claude** (exclude) | L62 "If the Webflow invite isn't here by Friday, connection setup could slip past the third." | Live date: "The date the customer wants the first page live by". L62 mentions the date only while describing an access delay. It does not set the date. |
| 9 | report, line L69 | listed | not listed | **Claude** (exclude) | L69 "Weekly is fine; HubSpot stage data refreshes Mondays." | Report: "What the customer asks the regular report to show". L69 settles how often the report comes, not what it shows. |
| 10 | access risk, line L71 | listed | not listed | **OpenAI** (include) | L71 "Yes, those are all active. The export can wait until the CMS invite is fixed." | Risks, `access`: the line says work is waiting on the missing invite. |
| 11 | access risk, line L81 | not listed | listed | **Claude** (include) | L81 "It sounds silly, but we lost a week to the former vendor last time." | Risks: a line that says something could slow going live. It comes right after L80, where the contractor has promised the transfer for Friday. It warns that the former vendor, who still holds the admin, could slow access again. |
| 12 | person_away risk, line L84 | not listed | listed | **Claude** (include) | L84 "And I can review async; except those days away, I don't need a meeting for every page." | Lines: a restatement of the days Ilyra is away (L26). |
| 13 | deadline risk (whole item) | present, line L62 | absent | **Claude** (no deadline risk; L62 stays in the access risk) | L62 (as above). L12 "They said by Friday, but we haven't got it; without access, setup waits." | Risks: `access` is "a login or access that is missing or slow". Friday is the date the contractor promised the invite (L12), not a date the team has to meet. What could slow going live is the missing invite. |

## Wording-only differences (not counted)

These rules were worded differently but ban the same thing with the same lines, so they count as agreed. The settled key uses one short sentence close to the call's words:
- S08 "hands-free planning"
- S09 "game-changing" and "guaranteed savings"
- S09 franchise: the settled key uses the call's own phrase, "independently owned groups", without adding "bakery"
- S10 "booking engine" and "guaranteed occupancy"

## Agreed items that were checked and kept

No agreed item was changed. Two were looked at closely:
- **S08 rule lines (L30 kept).** LABELING keys a changed rule "at the later line". L31 widens the L30 rule and does not reverse it, so "not growers" in L30 is still true in the final rule. Keeping L30 does not clearly break the guide. Compare S09 L41: that blanket ban was taken back, and both keys rightly leave it out.
- **Competitor sign-off as an approval risk.** The approver section calls a reviewer outside the content team "a risk, below". But a risk needs "a customer line that says something could slow or block going live". In S08 (Ovela) and S09 (Valea), nobody says the competitor sign-off could slow the page. So both keys' choice not to key it was kept. In S10, Mirev says "if I'm tied up, it can sit" (L33) and both keys key it as an approval risk.

## Traps

The settled keys keep every trap from both keys. The changes were:
- Where both keys trapped the same line for the same thing, the two traps were merged into one.
- Where they trapped the same line for different things, both traps were kept (for example S09 L23: the approver is neither Valea nor Tavren).
- Three of Claude's S09 traps used fields that are not in the guide's fact format, so they were rewritten in the standard fields with the same meaning:
  - L32 had `"document": "Comparison Grid"`. It was merged with OpenAI's L32 trap.
  - L41 was merged with OpenAI's L41 trap and keeps `never_say: ["franchise"]`.
  - L67 had `"tool": "Salesforce"` on a risk. That detail moved into the note.
- No trap was dropped as wrong.

## Counts

| Call | Agreed items | Disagreements | Settled for OpenAI | Settled for Claude | Third answer |
|---|---|---|---|---|---|
| S08 | 14 | 7 | 1 | 6 | 0 |
| S09 | 14 | 7 | 0 | 7 | 0 |
| S10 | 12 | 13 | 4 | 9 | 0 |
| **Total** | **40** | **27** | **5** | **22** | **0** |

Three items end up with the lines from both keys combined, because each key's extra line was upheld: the S08 approval risk (L44 and L81), the S10 competitor sign-off (L31 and L33), and the S10 access risk (L71 and L81).
