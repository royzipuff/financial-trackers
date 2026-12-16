---
name: scrape-xnes
description: Read the user's holdings, prices, weights and cash from the logged-in Xnes (Excellence Xtrade Pro) platform in Chrome and write a "DD.MM.YYYY - portfolio status.xlsx" into output/xnes/. Use when the user says "/scrape-xnes", "scrape Xnes", "scrape Excellence", "my portfolio from Xnes", or asks for their Xnes holdings.
---

# /scrape-xnes — Xnes holdings

**Where things are.** The plugin's code is in `${CLAUDE_PLUGIN_ROOT}` (if that shows up
unfilled, it is the folder two levels above this skill's base directory). Run every
command from the user's data folder, the one Claude was started in; never `cd`
into the plugin. Everything the user owns goes under `output/` there.
**Before anything else, read `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`**: logging in, and the rules
for every scrape.

Library: `${CLAUDE_PLUGIN_ROOT}/tools/xnes-scraper/` (site map and what to check when it breaks:
`extraction/SELECTORS.md`). Read-only: never click anything that trades or moves
money. Login rules: `${CLAUDE_PLUGIN_ROOT}/reference/rules.md` (the user logs in; Claude stays off the login page).

## Procedure

1. **Chrome tools**, in one `ToolSearch`:
   `select:mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__javascript_tool,mcp__claude-in-chrome__computer`.
2. **Open the platform.** `tabs_context_mcp` (createIfEmpty), then a **new** tab on
   `https://extradepro.xnes.co.il/`. Tell the user in one line that Xnes is waiting
   for their login.
3. **Wait for the login** by watching only the tab's URL (`tabs_context_mcp`, about
   every 10 s, up to 3 minutes; then ask). Logged in = the URL is under
   `extradepro.xnes.co.il/app`. Until then, do not read, click, type in or
   screenshot that tab.
4. **Downloads.** The extractor saves one file,
   `~/Downloads/excellence_snapshot_DDMMYYYY.json`, made in the tab from the user's
   own account. The first time, ask the user before running it (they may give
   standing approval for later runs; if so, don't ask again in this session).
5. **Extract.** Run `${CLAUDE_PLUGIN_ROOT}/tools/xnes-scraper/extraction/extract.js` as-is via
   `javascript_tool` (`action: "javascript_exec"`). It returns
   `{len, cksum, n, cash, saved}`. If it times out waiting for the `session`
   header, ask the user to click any security in the app, then run it again.
6. **Fetch the file:**
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/scraper_fetch.py" excellence_snapshot \
       -o output/.raw/xnes.json --expect-len <len> --expect-cksum <cksum>
   ```
   It waits up to 20 s for the download, checks it and deletes it from Downloads.
   If Chrome blocked the download, ask the user to allow downloads for
   `extradepro.xnes.co.il`, or pull `window.__EX_SNAPSHOT__` in 800-character
   slices and join them with `extraction/reassemble.py` (see the tool's README).
7. **Build:**
   ```
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/tools/xnes-scraper" \
     python3 -m excellence_scraper build output/.raw/xnes.json
   ```
   It writes `output/xnes/DD.MM.YYYY - portfolio status.xlsx`.
8. **Validate** (per `SELECTORS.md`): the holding count equals `n` and the number
   on screen; spot-check 2 rows (one US, one Tel Aviv-listed if any) against the
   screen; `value_ils / value` is the same for every USD row; Tel Aviv rows have
   `value_ils == value`. On a mismatch, say so and stop.
9. **Report** in a short table: date, number of holdings, total value (₪, the sum
   of `Current value ILS`, and $ at the implied rate of the USD rows), cash by
   currency. Then the file path. Don't print the account number.

## Don'ts

- Don't commit, upload or publish anything in `output/` (the `.xlsx` or the raw JSON).
- Don't print the `session` header, the account number or an API error body.
