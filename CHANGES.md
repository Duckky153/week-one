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
- The page, less crowded, after a fresh AI reader's density review (2026-12-02):
  - It opens on Friday with one headline, one sentence (the AI's score) and one main view: the seven setup steps.
  - The day headlines carry no numbers and say why the date moved ("Moved to Friday: no approver yet", "Live Friday, a day late, held up by a missing approver"). `week.py` returns what each line is built from, and `engine.py` words them from `wording.json`.
  - A step opens in place to show what was said on the call. The whole call is one click away below.
  - The three side-by-side columns and the dashed connector are gone.
  - There is 96 px under the orange band and 96 px band padding, as on the platform's own pages.
  - No number changed.
- The page, after the film remake's page review (2026-12-02):
  - Step 01 counts the scored items: "14 setup items found. 3 left open, 1 missed." It used to count the read's raw notes, which hold a repeated line. Each open or missed item names the step that shows it, and opens it.
  - The score line says what its 12 are: "added 12 that the answer key does not have".
  - Once a step is done, the line on what the AI's notes left open is a plain note, not orange.
  - The phone's top bar and band are shorter.
  - The link preview and the README picture show the current page, and the README's step table uses the page's words.
  - No number changed.
