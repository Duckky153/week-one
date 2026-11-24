# How a sample kickoff call is written

Sample data. Every person, company, deal and date in these calls is made up.

These rules cover style only: who speaks, how a kickoff sounds, the format and the length. What each item in a call means is in `tests/LABELING.md`.

## The setting

A B2B software company has just signed with a marketing platform that runs AI agents for content, search and AI answers. This is the first call between the customer's team and the platform's deployment strategist. They are getting the customer live: which tools to connect, who approves pages, the brand rules, what the first agent should do, what the regular report should show, and when the first page goes live.

The platform is never named. The strategist calls it "the platform" or "we".

## Who speaks

- **The strategist,** labelled `(Strategist)` with a first name and no company. Asks questions, sums up, suggests. Never states a customer fact for them: every fact is said by someone on the customer's side, or confirmed by them in their own words on the next line.
- **Three to five people from the customer,** each with a full made-up name, the company name and a job title, for example a CMO or VP of Marketing, a content lead, a marketing operations person, a product marketer, a web engineer, a founder. A late joiner is fine.
- Every company, person and agency name is invented and then searched on the web for a real or famous match (a real company, a well-known person, a known brand in that field). If one turns up, change the name. Never use a real company as the customer, a competitor or a prospect.

## Tools

Name tools only from the platform's integrations list (`tools.json`, from its public integrations page). Never use a tool marked `never_in_sample` there. Tools are named the way people say them ("our HubSpot", "it's on Webflow").

## Format

```
L01| <First name> (Strategist): <words>
L02| <First name> <Last name> (<Company>, <Job title>): <words>
```

- One line per speaker turn, numbered `L01` upward with two digits (three after `L99`).
- Each line is at most about 25 words, so it reads on a video screen. A longer turn is split into consecutive lines by the same speaker, the way call recorders split at pauses.
- 80 to 110 lines a call. It is a condensed 30-minute call: small talk is short, and the call stays on the work.
- Plain text only. No stage directions, no timestamps, no headings inside the call.

## How it should sound

Like a real first call, not a script:
- fillers and half-sentences ("so, um", "I mean", "right, right");
- people talking past each other, and one person correcting another;
- topic jumps and coming back to something later;
- a person changing their mind, or narrowing what they said;
- vague answers ("the thing the agency set up", "someone on Sam's team");
- dates said loosely ("the 4th", "end of next week", "before Thanksgiving").

Never: marketing slogans, a perfectly tidy summary from the customer, jokes that land too well, or the strategist reading out a checklist.

## What never goes in a call

The platform's name or any of its product names; any real company as customer, competitor or prospect; real people; prices; any line that reads as an advertisement.

## Files

Each call is saved as `sample/calls/<id>.txt` with a header block:

```
# Sample data. Made up.
# call: <id>
# company: <Company> (<what it sells, to whom>)
# date: <YYYY-MM-DD>
# attendees:
#   <First name> | Strategist |
#   <First name> <Last name> | <Company> | <Job title>
#   (one line per attendee)
```

then a blank line and the numbered lines.
