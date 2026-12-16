---
name: scrape-mytrade
description: Read every position in the user's Poalim MyTrade securities account (Bank Hapoalim's trading site) from the logged-in browser and write a securities snapshot to output/mytrade/. Use when the user says "/scrape-mytrade", "scrape MyTrade", "scrape Poalim trade", "my securities at the bank", or asks what they hold in their Hapoalim securities account.
---

# /scrape-mytrade — Poalim MyTrade securities snapshot

**Where things are.** The plugin's code is in `${CLAUDE_PLUGIN_ROOT}` (if that shows up
unfilled, it is the folder two levels above this skill's base directory). Run every
command from the user's data folder, the one Claude was started in; never `cd`
into the plugin. Everything the user owns goes under `output/` there.
**Before anything else, read `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`**: logging in, and the rules
for every scrape.

Library: `${CLAUDE_PLUGIN_ROOT}/tools/poalim-trade-scraper/` (site map, auth and API traps:
`extraction/SELECTORS.md`). Login rules: `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`. Read-only: never click
anything that buys, sells or transfers.

## Procedure

1. **Chrome tools**, one `ToolSearch`:
   `select:mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__javascript_tool,mcp__claude-in-chrome__computer`.
2. **Session.** `tabs_context_mcp` (createIfEmpty). MyTrade rides the Bank Hapoalim
   session: if a Hapoalim tab is already logged in (e.g. right after
   `/scrape-hapoalim`), navigate it to `https://login.bankhapoalim.co.il/mytrade/app`.
   Otherwise open the Hapoalim login page in a new tab and let the user log in,
   **hands off the login page** as `${CLAUDE_PLUGIN_ROOT}/reference/rules.md` says (watch the tab's URL only), then
   navigate to `https://login.bankhapoalim.co.il/mytrade/app`.
3. **Extract.** Run `${CLAUDE_PLUGIN_ROOT}/tools/poalim-trade-scraper/extraction/extract.js` **as-is** via
   `javascript_tool` (it starts with `await`, so the tool waits for it). It saves the
   JSON as one browser download, `~/Downloads/mytrade_snapshot_DDMMYYYY.json`, and
   returns `{len, cksum, n, saved}`.
   - If it reports no `session` header seen, click **התיק שלי** on the page to make
     the app poll, then run it again.
   - ⚠️ Never return or print a raw API error body: it echoes the session id. The
     extractor throws only the error type; keep it that way.
   - The first time, ask the user before the download; they may give standing
     approval for this file.
4. **Fetch the file:**
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/scraper_fetch.py" mytrade_snapshot \
       -o output/.raw/mytrade.json --expect-len <len> --expect-cksum <cksum>
   ```
   It waits up to 20 s, checks the file and deletes it from Downloads. Only if Chrome
   blocked the download (ask the user to allow downloads for
   `login.bankhapoalim.co.il` first): pull `window.__PT_SNAPSHOT__` in 800-char slices,
   join them into `output/.raw/mytrade.json`, and rely on `--expect-len/--expect-cksum` below.
5. **Build:**
   ```
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/tools/poalim-trade-scraper" \
     python3 -m poalim_trade_scraper build output/.raw/mytrade.json \
       --expect-len <len> --expect-cksum <cksum> [--rate <USD/NIS>]
   ```
   Without `--rate` it uses today's Bank of Israel rate. It writes
   `output/mytrade/securities_snapshot_MMMYYYY.{md,json}`. It refuses on no positions,
   a units × price mismatch, an ILS row whose value differs from its ₪ value, or a bad
   length/checksum: find the cause (usually the API changed — see `SELECTORS.md`),
   don't bypass it.
6. **Cross-check (optional).** If `output/bank/` has a snapshot from today, the
   snapshot's "Cash shown in this view" should match its ILS current account and
   foreign-currency cash. A mismatch means the two reads are on different data: say so.
7. **Report**: a short table of the positions (symbol, name, value in ₪ and $), the
   totals per currency and overall, the rate used and its source, and any warning
   `build` printed. Don't print the account number.
