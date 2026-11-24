# Changes to the questions and prompts

Sample data throughout. Each change was made on practice calls only, before the lock.

## wk-q2 (first version)
Written before any call: `questions.json` as in the plan. Writer prompt `prompts/rule-v1.md` (the version tested in planning, sha256 starting 4c941412bcb5).

Planning tests, before any build code, found that the small model invents facts when it reads a whole call, so the AI read picks lines and the small model only drafts one rule line at a time.

## wk-q2.1 (practice round 1, after the smoke run on P01 and P02)
What the smoke run showed (`runs/v1/scores-P01-P02.json`): found 24 of 34, made up 13, every found item on the right line.
- The live-date gate "Is that date one of `dates`?" read 0.55 and 0.57 on P01 while both reads picked December 18th at 1.00. Reworded: "Is the date the customer wants the first page live by one of the phrases listed in `dates`?"
- On P01 the first-agent line pick split between the customer's line (L60, 0.69) and a later line (L90, 0.64) after the order was reversed. Line picks now offer customer lines only, since every fact must be said by the customer.
- 11 of the 13 made-up items were risks: the risk question said yes to lines next to a keyed risk that react to it ("That's a sore spot"). The question now counts only the line where a problem is first said, and two risk lines the read says describe the same delay merge whatever their kind.

## wk-q2.2 (practice round 2, the last allowed, after round 1 on P01 to P04)
What round 1 showed (`runs/v2/scores-4-calls.json`): found 57 of 65, made up 7, every found item on the right line, every "not in the call" right.
- Risks the keys accept read 0.76 to 0.96; four made-up risk lines read 0.70 to 0.73. The risk bar moves from 0.70 to 0.75, set from that gap.
- Three of the made-up risks were lines that only say the live date ("By December 18th."), while the keys put the deadline risk on the line that says what is at stake. The risk question now says a date counts only where the line says what is at stake or what depends on it.
- Claims for legal the keys accept read 0.89 to 0.97; the one made-up claim read 0.83 (it refers back to a number said earlier). The legal bar moves from 0.80 to 0.86.
After this round nothing changes before the scored read.
