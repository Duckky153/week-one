# Decisions

Each decision says what was chosen, why, and where it came from; "after review" marks the ones a fresh reviewer's finding changed.

## D1. A first week, not a content writer
What: the build plans one sample customer's first week on a platform like Maintouch, from the kickoff call to the first page live. It drafts no customer content beyond brand rule lines.
Why: writing content is the platform's work; getting a customer to their first page is the strategist's.
From: the plan.

## D2. The AI reads and points; it writes nothing
What: TypeSafe's Jev answers fixed questions about the call by picking lines and options and giving yes-or-no probabilities. Code settles each answer by fixed bars. A small open model on the laptop drafts one brand rule line at a time, and code and the AI read check every draft.
Why: a pick can only point at a line that exists, so a fact can't cite words nobody said. In planning tests the small model invented tool names and took remarks as rules when it read a whole call.
From: the planning tests.

## D3. The week is written first, and the read is shown against it
What: the sample week (who did what, when) is data written to the answer key. Each step highlights the call line it came from; where the AI read missed that item, the step says so.
Why: the week has to hold together as a story even if the read misses something, and a miss should show.
From: the plan, after review 1.

## D4. The lost day is computed
What: the week records the plan made on Monday (each step's due time, what it needs first, and how long review takes) and what happened. Code replays the plan with one actual time at a time; the step whose lateness alone moves live from Thursday to Friday is the cause.
Why: a deployment lead would ask "why Friday?". The answer comes from arithmetic anyone can rerun (`week.py`).
From: the plan, after review 1.

## D5. Published at approval
What: the sample `page.approved` event publishes the page at once and sends the live link back.
Why: the platform's own post says an approval can fire a webhook and auto-publish. A gap between approval and publishing would read as a bug.
From: the plan, after review 2.

## D6. The listener keeps a failed event
What: each event is kept by its id with a status. A failed one can be resent with a fresh signature and resumes where it stopped; the page is written once and the link is recorded once.
Why: a failed publish should never be lost.
From: the plan, after review 1.

## D7. Three of the ten scored calls are written by another AI family
What: seven scored calls were written by AI writers of one family from planned sheets; three were written by OpenAI's model from the style rules, the labeling rules and a short brief, with no slot plan. Their keys were checked by an independent AI reader, and a third settled every disagreement.
Why: calls written by the same side that wrote the questions can be easier than they look.
From: the plan, after review 1.

## D8. The look
What: Maintouch's measured colors (page #F6F6F6, orange #FF6600, orange text #B3430A), its band texture, numbered rows, corner squares and dashed connectors; Gloock for the headline, Switzer for the text, JetBrains Mono for labels. No logo.
Why: the page should look like it belongs to the platform. Gloock was picked side by side with Young Serif and Instrument Serif by a design reviewer: it keeps the sharp, high-contrast headline.
From: the plan; a fresh design reviewer picked the serif.

## D9. Practice tuning, then a lock
What: the questions changed twice on the four practice calls (logged in `prompts/CHANGELOG.md`). Then every file the score depends on was fingerprinted in `lock.json`, and the ten scored calls were read once for the score, then once more to test repeatability.
Why: bars were set on practice calls, not on the calls being scored.
From: the plan; the two changes came from the practice reads.

## D10. After the scored read, nothing was tuned
What: the scored read missed three of its bars (12 items made up against a bar of 0; 9 of 174 settled items differed on a repeat read against a bar of 1 in 20; 5 drafted rules flagged by a grader against a bar of 0), and the check on drafted rule lines blocked every draft. None of that was tuned away on the scored calls.
Why: a bar moved after seeing the scored result would only describe those ten calls. The README reports the misses as they landed.
From: the plan's rule for scored results.

## D11. The competitor check before the holiday
What: the first page compares Northpane with Roadwise, and Wes signs off anything about competitors and is away after Thursday. While the draft waited for an approver on Wednesday, it went to Wes, and publishing waits for his check.
Why: on the call he asked for the draft "the minute there is one", and anything about Roadwise after Thursday would wait until the 30th.
From: the plan, after the final review.
