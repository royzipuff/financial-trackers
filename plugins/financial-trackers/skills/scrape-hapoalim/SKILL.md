---
name: scrape-hapoalim
description: Read the user's Bank Hapoalim balances from the logged-in portal in Chrome (shekel current accounts, foreign-currency balances, the credit cards' next charge, the mortgage) and write a balance snapshot to output/bank/. Use when the user says "/scrape-hapoalim", "scrape Hapoalim", "my bank balance", "pull Hapoalim" or "how much is in the bank".
---

# /scrape-hapoalim — Bank Hapoalim balance snapshot

**Where things are.** The plugin's code is in `${CLAUDE_PLUGIN_ROOT}` (if that shows up
unfilled, it is the folder two levels above this skill's base directory). Run every
command from the user's data folder, the one Claude was started in; never `cd`
into the plugin. Everything the user owns goes under `output/` there.
**Before anything else, read `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`**: logging in, and the rules
for every scrape.

Library: `${CLAUDE_PLUGIN_ROOT}/tools/bank-hapoalim-scraper/` (site map and traps:
`extraction/SELECTORS.md`). Read-only: never click anything that pays, transfers or
changes an account, card or setting.

## Procedure

1. **Chrome tools**, in one `ToolSearch`:
   `select:mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__javascript_tool`.
2. **Log in.** `tabs_context_mcp` (createIfEmpty), then open a **new tab** on
   `https://login.bankhapoalim.co.il/cgi-bin/poalwwwc?reqName=getLogonPage` and say
   in one line that Bank Hapoalim is waiting for them to log in. Follow the login
   rule in `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`: hands off the login page, watch only the tab's URL until it
   is under `/ng-portals/rb/` (`/ng-portals/auth/` is still the login page).
3. **Check the session**, once past the login, with `javascript_tool`:
   `!!(window.bnhpApp && window.bnhpApp.restContext)` must be `true`. If not, wait a
   few seconds on the dashboard and check again.
4. **Extract.** Run `${CLAUDE_PLUGIN_ROOT}/tools/bank-hapoalim-scraper/extraction/extract.js` via
   `javascript_tool`. The file is an `(async function(){…})();` IIFE: send its body
   prefixed with `await ` and without the trailing `;` so the tool waits for it. It
   returns `{len, cksum, accounts, cards, saved}` and saves the snapshot as one
   browser download, `~/Downloads/hapoalim_snapshot_DDMMYYYY.json`. The first time,
   ask the user before the download; they may give standing approval.
5. **Fetch the file:**
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/scraper_fetch.py" hapoalim_snapshot \
       -o output/.raw/hapoalim.json --expect-len <len> --expect-cksum <cksum>
   ```
   It waits up to 20 s, checks the file and removes it from Downloads. If Chrome
   blocked the download, ask the user to allow downloads for
   login.bankhapoalim.co.il, or pull `window.__HP_SNAPSHOT__` in slices of about
   800 characters, join them, and check the length and checksum before saving to
   `output/.raw/hapoalim.json`.
6. **Build:**
   ```
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/tools/bank-hapoalim-scraper" \
     python3 -m bank_hapoalim_scraper build output/.raw/hapoalim.json
   ```
   It writes `output/bank/bank_snapshot_MMMYYYY.md` (+ `.json`), one per month,
   overwritten. The USD column uses today's Bank of Israel rate unless the user
   gives one (`--rate`); the build prints which.
7. **Validate** against the screen (`extraction/SELECTORS.md`, "Validation"): the
   number of accounts, each shekel balance, the foreign-currency view, the cards'
   upcoming charges ("חיובים קרובים") and, if there is one, the mortgage page. A
   mismatch means the site changed: say so, don't paper over it.
8. **Report** in one short table: total shekel cash, foreign-currency cash (in ₪),
   total bank cash, upcoming card charges, mortgage balance (if any), each in ₪ and
   $, plus the file written and the USD/NIS rate used. Show cards by their last 4
   digits only and never print a full account number in chat.

## Don'ts

- Don't read, click or type on the login page, or read its network requests.
- Don't print API error bodies or session data.
- Don't commit or share anything in `output/` or `output/.raw/hapoalim.json`.
