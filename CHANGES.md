# Changes after the lock

Nothing the score depends on changed after `lock.json` was written; `python3 weekone.py read --set scored --version v4` checks the fingerprints before it reads.

- `tools.json`: the header note lost the count of entries and a local path. No tool name or role changed, so every saved request is the same. `lock.json` records the old fingerprint next to the new one.
- `weekone.py`: the lock check also accepts `v4-repeat`, the repeat read of the same calls with the same files; a `repeat` command compares the two reads; the listener commands post over HTTP.
- The page: wording and layout changes after the design review and the final reviews. They change what the page shows, not what the read found.
