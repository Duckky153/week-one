# Week One

Week One is a sample customer's first week on an AI marketing platform like Maintouch, from a messy kickoff call to the first page live. Northpane, a made-up company that sells maintenance software to truck and delivery fleets, has just signed. Its kickoff call becomes seven setup steps, each tied to the line it came from. The week slips a day, and code works out why.

Maintouch's Deployment Strategist posting describes the job as getting customers "live in days: connectors, context, content published". This is that first week, on one sample customer.

**The page:** https://duckky153.github.io/week-one/

![Week One](screenshots/page.png)

## Try it

```
python3 weekone.py export                 # build site/data/run.json from the saved runs
./run.sh                                  # the page at http://127.0.0.1:8765/
python3 weekone.py reset                  # start the listener demo clean
python3 weekone.py send-event --break link    # the platform refuses the live link once: the event fails
python3 weekone.py resend evt_0001        # signed again; it picks up where it stopped and finishes
python3 weekone.py send-event --again     # a repeat: "already done", nothing written twice
python3 weekone.py send-event --tamper    # a body changed after signing: refused
python3 weekone.py events                 # each event's status, and the refused ones
python3 weekone.py score --set scored --version v4
python3 weekone.py repeat                 # compare the scored read with the repeat read
./test.sh                                 # every test
```

Python 3.9 or later, standard library only. No key and no model needed: every AI answer is saved in `answers/`. The listener (`python3 weekone.py listen`) takes POST requests on 127.0.0.1:8766; the commands above start it for themselves if it isn't running.

## What it does

| Step | What it shows | The platform's piece |
|---|---|---|
| 01 Kickoff read | how many setup items the call settled | |
| 02 Connections | where pages get published, and the tools that hold leads, calls and search data | Self publishing, HubSpot, Gong, Google Search Console |
| 03 Approver | who gives the final yes before a page goes live | Slack (each approver needs a platform account for the Slack buttons) |
| 04 Context | which of the customer's sources are out of date, who signs off competitor claims, the brand rules, and claims for legal | Context Hub, Recipes, Reviewer role |
| 05 First agent | what the customer settled on, and how many open deals already list the competitor | Sales-Call FAQ Agent |
| 06 Report | what the customer asked to see | Custom Reports |
| 07 Live | the first page published, and the day count | Self publishing |

The setup plans the platform's own pieces by name; it does not rebuild or run them.

**The week.** Day 0 is the signed contract, a Friday. Live means the first approved page is published and its live link accepted. Northpane planned to go live on day 6, Thursday, and went live on day 7. `week.py` takes Monday's plan and swaps in the real times one at a time, to see which one moves the live day. Only the approver does: named Thursday 9:40 am instead of by Wednesday noon. The review also ran 1 hour 20 minutes over and went out 20 minutes late, but neither alone moves live off Thursday (`tests/test_week.py`). The first page compares Northpane with its competitor, so it also waits for Wes, who signs off competitor claims and is away after Thursday; he checked the draft on Wednesday while it waited for an approver.

**The listener** (`listener.py`, `server.py`). The sample `page.approved` event is posted to the listener with an HMAC-SHA256 signature over its timestamp and body. A bad signature, or a timestamp more than five minutes off either way, is refused. Each event is kept by its id: received, published, then done once the live link is accepted, or failed with the step and the reason. A failed event can be resent with a fresh signature and picks up where it stopped, so the page is written once and the link recorded once. Nothing leaves the machine: it publishes to a local sample folder and returns the link to a local stand-in for the platform. The event and its fields are this build's own sample, not the platform's.

## What's AI here, and what isn't

Two steps use AI.

- **The read.** TypeSafe's Jev reads the kickoff call and answers fixed questions (`questions.json`) by picking lines and options and giving yes-or-no probabilities. It writes nothing. Every request is sent twice, the second time with the options reversed; a pick counts only when both reads agree above its bar. When they don't, the item is marked "not in the call" or left as an open question. Every quote is the whole line, copied by its id.
- **The drafts.** A small open model on the laptop (Qwen3-VL 4B Instruct, through Ollama, at temperature 0 with a fixed seed) drafts one brand rule from one line and the two before it. Code checks every draft for names, numbers, scope words and banned claims, and the read can then block it. A blocked rule shows in the customer's own words.

Everything else is code: the steps, the cause of the slip, the open-deal count (`queries/pipeline.sql`), the listener and the choice of playbook notes (`lessons.json`). The page's sentences are fixed text in `wording.json`; code fills in the names and numbers.

On the page, the week is sample data written first. Each step highlights the call line it came from; where the AI read missed that item, the step says so.

## How it was tested

- **Sample calls.** Fourteen made-up kickoff calls with answer keys written before any read: 4 for practice, 10 scored. Seven scored calls were written one at a time by AI (the Claude family) from planned sheets covering 33 kinds of messy moments; three were written by a different AI family (OpenAI's model) from the style and labeling rules and a short brief, without the planned sheets. The page's call was written to hold the week's planted cases and is one of the ten.
- **Keys.** Every key was checked by `check_keys.py`. A second AI reader checked three scored keys before the lock (`tests/key-changes-before-lock.md`). For the other family's three calls, a fresh AI reader labeled each call without seeing its key, and a third settled the 27 places they differed (`tests/openai-calls-settlement.md`). The other AI family also labeled two of the seven before the read, without seeing any key or result; it gave the same answer as the keys on all 36 items; on 12 it listed more or different lines.
- **Practice, then one locked read.** The questions changed twice on the practice calls (`prompts/CHANGELOG.md`). Then every file the score depends on was fingerprinted in `lock.json`, and the ten scored calls were read once for the score, then once more to test repeatability.

| On the 10 scored calls | AI read | Keyword yardstick, no AI |
|---|---|---|
| Setup items found | 147 of 177 | 120 of 177 |
| Made up | 12 | 74 |
| Right line, among found | 146 of 147 | 110 of 120 |
| Right "not in the call" | 24 of 24 | 15 of 24 |
| The 3 calls by the other AI family: found, made up | 53 of 59, 7 | 42 of 59, 29 |

- **Three bars missed.** The bar for made-up items was 0; the read made up 12. Six were risk lines the keys don't list (a line saying the last approver left, a deadline line), two were real risks given the wrong kind, two were "keep the number out until legal clears it" read as a brand rule, and two called a product guide out of date where the call says it is current. On the repeat read, 9 of the 174 items settled in either read differed between the two, against a bar of 1 in 20. And the bar for drafted rules a grader flags was 0; graders flagged 5 (below). Nothing was tuned after the scored read.
- **The yardstick** (`baseline.py`) settles the same items with keyword rules, written by a fresh AI from the labeling rules and the tool list without seeing any call, and given the same two practice rounds from counts alone.
- **The drafted rules.** Thirteen drafts passed code's checks, and the read blocked all thirteen. Two graders from two AI families, with the same instructions (`tests/GRADING.md`), flagged 5 between them as adding something (both flagged 2), and both found 8 fine. So the read blocked 8 good drafts along with the 5 flagged ones, and on the page every rule shows in the customer's own words.
- **Open questions.** The read left 14 items as open questions: 11 of the one-per-call items and 3 tools. For each of the 11 it can point at a line where the answer might be; none of those pointed at a wrong line. On the page's call, all three misses are the same thing: the read was sure of the answer, but split its line pick between two lines that both say it, so code left the item open.
- **Lines.** Six of the found items are "not their own site" answers, which carry no line; where a line is given, it was right on 140 of 141.
- **Not counted.** Ten settled items repeat an item already found from another line; they count as neither found nor made up. Three legal-claim lines read between the bars and were set aside, not shown.
- **Where the numbers come from.** `python3 tests/summaries.py` prints the scores, the yardstick, the other family's calls, practice, the repeat read, the graders and the label check from the saved files.
- **Cost.** The read cost $0.09 for the whole build (164 requests), under a $0.50 cap checked before every request. The drafts are free.

## How it was made

`DECISIONS.md` has each decision and why. `HOW-IT-WAS-BUILT.md` says what AI did at each step: planning, writing the code, writing and grading the sample, reviewing.

## What I'd change next

- Settle an item when the read is sure of the answer and every line it leans to says it. That alone would have settled all three misses on the page's call.
- Set the drafted-rule check's bar from practice. At 0.85 it blocked every draft, good ones included.
- Read risk lines in context. Three made-up risks sat next to a real risk, and three were lines the keys hold as a live date or a claim for legal.
- Ask every tool about every role. The read asks only the roles the platform's integrations list gives a tool, so a CRM that also records calls is missed.

## Limits

- Sample data only. It has never run on a real customer.
- The page's week is written as sample data; only the read of the call, the counts and the arithmetic are computed.
