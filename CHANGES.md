# Changes after the lock

Nothing the score depends on changed after `lock.json` was written; `python3 weekone.py read --set scored --version v4` checks the fingerprints before it reads.

- `tools.json`: the header note lost the count of entries and a local path. No tool name or role changed, so every saved request is the same. `lock.json` records the old fingerprint next to the new one.
- `weekone.py`: the lock check also accepts `v4-repeat`, the repeat read of the same calls with the same files; a `repeat` command compares the two reads; the listener commands post over HTTP.
- The page: wording and layout changes after the design review and the final reviews. They change what the page shows, not what the read found.
- The page, after a fresh reader's readability review (2026-12-01):
  - A line in the orange band now says what the page is.
  - The headline says what goes live, and on Wednesday the news comes first.
  - The result sentence is plainer: "It invented 12" replaces "made up 12".
  - The day tabs are labelled "Pick a day".
  - Band text, tabs and badge numbers are dark on the orange, and the band's lighter glow is gone.
  - Grey labels are darker (#4F4F4F).
  - The orange row says "Needs attention".
  - The step and panel wording is plainer:
    - "Call notes", "AI notes", "site listener", "WordPress", "Fresh facts", "Approval received";
    - "No one named to approve pages";
    - "Said on the call" above each source line, and "AI left this open";
    - "Uses" in place of "On the platform";
    - "Raw data" at 14px.
  - The call opens on a whole line, on the phone too.
  - The links say they go to GitHub.
  - On the phone, the second "Show the call" bar is removed and the live address wraps.
  - The playbook's first note says who signed: the person who signed the contract.
  - No number changed.
