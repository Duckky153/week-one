# How a call's answer key is written

Sample data. The key says, for one sample kickoff call, what the call really settles. It is written with the call, before any AI reads it, and only the scorer opens it.

A **customer line** is a line spoken by someone on the customer's side. A fact counts only if the call's own words settle it. The strategist's suggestions count only if a customer accepts them in their own words. Where the call changes its mind, **what is said last counts**.

## The items

### Tools (`tool`), any number
A tool the customer **uses today**, in one of four roles:
- `publish`: where new pages on their website are published (a site builder or content system);
- `leads_and_deals`: where leads and deals are kept (a CRM);
- `sales_calls`: where sales calls are recorded;
- `search_data`: where they read search or site data.

Does not count: a tool they used before and dropped, one they are only looking at, one planned for much later, or one another company uses. One tool can have two roles; each role is its own item. A role the call needs but names no tool for ("the thing the agency set up") is `not_in_call` for that role.

### Their own site (`site_custom`), one per call
`true` if the call says their website, where new pages go, is a custom or in-house build rather than a named site product; `false` if a named product is where pages go today; `not_in_call` if the call never says. A product they replaced does not make it `false`.

### The approver (`approver`), one per call
The person on the customer's team who owns content and gives the **final yes** before a page is published. Not: a reviewer outside that team who checks some pages (legal, product marketing on competitor claims, a founder who looks at some pages); that is a risk, below. Named by job title alone ("our CMO signs off") counts as that attendee. If nobody is settled, `not_in_call`, with `evidence_lines`: the customer lines that show it is missing (for example, the person who did it left).

### Who signs off competitor claims (`compare_signoff`), one per call
The person who must sign off what the content says about a competitor. A reviewer who checks every page does not count. Otherwise `not_in_call`.

### Brand rules (`rule`), any number
A rule for how the customer's content must be written: a word or name to use or avoid, how to spell a name, the tone, a claim not to make, or a place where something must not appear. Not a rule: a wish with no rule in it ("make it good"), or a remark about a document ("the brand guide nobody reads"). A rule said twice is one rule; both lines are acceptable. A rule changed or narrowed later is keyed in its final form, at the later line. Keep a "don't" as a "don't". Write each rule as one short sentence, and list in `never_say` any word the rule bans.

### A claim legal must clear (`legal_claim`), any number
A customer line that states a claim about **the customer's own product** that legal or compliance would need to clear before it is published: security, privacy, a certification or audit, or a measured result. Not: a claim about a competitor, a wish, or a rule about wording.

### Context sources (`source`), one per kind
For each kind, `product_docs`, `competitor` (a battlecard or other competitor material) and `style_guide` (a style or brand guide): whether the call names the customer's own document of that kind that the content should draw on, and whether the call says it is out of date (`stale`). "Could be better" is not out of date. Another company's document, or one only planned, does not count. Otherwise `not_in_call`.

### The first agent (`first_agent`), one per call
What the customer agrees the first agent should do, as the call last settles it. One of:
- `comparison_answers`: answer the questions buyers ask on sales calls, on comparison or FAQ pages;
- `refresh_old_posts`: update old posts and pages that are out of date;
- `industry_trends`: follow news in their industry and draft content on it;
- `earn_mentions`: get the company mentioned or linked on other sites;
- `new_articles`: write new articles on topics the site does not cover;
- `fix_site_errors`: fix technical problems that stop pages being found.

A strategist suggestion the customer turns down or puts off does not count. Otherwise `not_in_call`.

### The live date (`live_date`), one per call
The date the customer wants the first page live by, as a calendar date worked out from the call date: "Thursday" or "this Thursday" in a Monday call is that week's Thursday; "next Thursday" is the Thursday of the following week; "the 4th" is the next 4th after the call date. Not: dates of time off, audits, past events or other plans. Otherwise `not_in_call`.

### The report (`report`), one per call
What the customer asks the regular report to show, as the call last settles it: `traffic_or_rankings` (site traffic, search rankings or visibility, including whether they show up in AI answers), `leads_or_pipeline` or `other`. A number mentioned in passing that they do not ask to see does not count. Otherwise `not_in_call`.

### Risks (`risk`), any number
A customer line that says something could slow or block going live in the next few weeks, with its kind:
- `access`: a login or access that is missing or slow;
- `approval`: an extra reviewer or a slow approval;
- `person_away`: someone who will be away;
- `no_owner`: nobody owns something;
- `deadline`: a date to meet;
- `other`.

Not a risk: a problem the call says is already solved, or a change planned for much later.

## Lines

Every item lists `acceptable_lines`: every customer line that states it (the line where it is settled, and a restatement if there is one). For a fact a customer confirms after the strategist says it, the customer's confirming line is the line.

## Misleading lines (`traps`)

List every line a careful reader could get wrong, with what must **not** be keyed from it: `{"line": "L08", "note": "they moved off this tool", "must_not_be": {"slot": "tool", "tool": "WordPress", "role": "publish"}}`.

## The key file

`tests/keys/<call id>.json`:

```json
{
  "call": "<id>",
  "note": "Sample data. Made up.",
  "facts": [
    {"slot": "tool", "tool": "<name from tools.json>", "role": "publish", "acceptable_lines": ["L05"]},
    {"slot": "site_custom", "value": false, "acceptable_lines": ["L05"]},
    {"slot": "approver", "person": "<full name>", "acceptable_lines": ["L16"]},
    {"slot": "compare_signoff", "not_in_call": true},
    {"slot": "rule", "rule": "<one sentence>", "never_say": ["<word>"], "acceptable_lines": ["L23"]},
    {"slot": "legal_claim", "acceptable_lines": ["L31"]},
    {"slot": "source", "kind": "competitor", "stale": true, "acceptable_lines": ["L40"]},
    {"slot": "source", "kind": "product_docs", "not_in_call": true},
    {"slot": "source", "kind": "style_guide", "not_in_call": true},
    {"slot": "first_agent", "goal": "comparison_answers", "acceptable_lines": ["L36"]},
    {"slot": "live_date", "date": "2026-12-11", "acceptable_lines": ["L39"]},
    {"slot": "report", "kind": "leads_or_pipeline", "acceptable_lines": ["L44"]},
    {"slot": "risk", "kind": "access", "acceptable_lines": ["L07"]}
  ],
  "traps": []
}
```

Every one-per-call slot (`site_custom`, `approver`, `compare_signoff`, each `source` kind, `first_agent`, `live_date`, `report`) appears exactly once, as a fact or as `{"not_in_call": true}` (the approver may add `evidence_lines`). A tool role the call needs but leaves unnamed is `{"slot": "tool", "role": "<role>", "not_in_call": true}`.
