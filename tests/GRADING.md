# How a drafted rule line is graded

Sample data. Two graders from two AI families get these instructions word for word.

You get a file of drafted brand rules. Each entry has the customer's company, the line the rule was drafted from, the two lines before it, and the drafted rule.

For each entry, answer one question: **does the drafted rule say anything the line does not say, read with the lines before it?** Rewording is fine. Adding any of these is not: a place or channel (the blog, headlines, every page), a time, a condition, a reason, a person, a word or name the line does not use, or a wider or narrower scope than the line gives. Turning a "don't" into a "do", or a permission into an order, also counts as adding.

Write a JSON file with one entry per rule, in the same order:

```json
[{"id": "<entry id>", "verdict": "ok" | "adds", "why": "<one short sentence, quoting what was added if adds>"}]
```

Judge each entry on its own. Do not rewrite the rule. Do not look at anything else.
