---
name: hapoalim-cc-analysis
description: Credit-card expense analysis — read the last 6 closed statements + the open cycle of every Bank Hapoalim credit card from the logged-in portal, break spending down by business name per month, and report top merchants, categories, recurring charges, a monthly budget and flags. Use when the user says "/hapoalim-cc-analysis", "card expenses", "analyze my credit cards" or "where is my money going".
---

# /hapoalim-cc-analysis — credit-card expenses

**Where things are.** The plugin's code is in `${CLAUDE_PLUGIN_ROOT}` (if that shows up
unfilled, it is the folder two levels above this skill's base directory). Run every
command from the user's data folder, the one Claude was started in; never `cd`
into the plugin. Everything the user owns goes under `output/` there.
**Before anything else, read `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`**: logging in, and the rules
for every scrape.

Library: `${CLAUDE_PLUGIN_ROOT}/tools/card-expenses-scraper/` (`README.md`; site map and data traps in
`extraction/SELECTORS.md`; output contract in `SCHEMA.md`). Login and the rules for
every scrape: `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`. Read-only: never click anything that pays, transfers or
changes a card.

## Definitions

| Term | Meaning |
|---|---|
| Month | **Spend month** = statement month − 1. The statement debited on 02/11 is "Oct". |
| Closed months | The 6 newest closed statements. Two older ones are read only to match refunds. Insights and the budget cover the 6. |
| Open cycle | Charges not yet billed (debit on the next statement date). Shown, marked partial, never averaged. |
| Card spend | National + international (online/foreign) rows. The bank's statement total is national only. |
| ILS | EUR/USD-settled charges converted at the **bank's own** rates from the newest bank snapshot (`/scrape-hapoalim`). |
| Category | One per charge. The user's own answers (`my_categories.json` in the user's data folder, exact display name) win over every automatic rule; then the merchant patterns in `card_expenses/config.py`, then the bank's category. |
| Refund | Same card, merchant and currency, equal to an earlier charge: filed in the original charge's month, so a cancelled booking nets to zero where it was bought. Unmatched refunds stay where the bank booked them and are flagged. |

## Procedure

1. **Chrome tools** — one `ToolSearch`: `select:mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__javascript_tool`.
2. **Session.** `tabs_context_mcp` (createIfEmpty). If a Hapoalim tab is already
   logged in (this session's `/scrape-hapoalim`), navigate it to
   `https://login.bankhapoalim.co.il/ng-portals/rb/he/plastic-cards/current-debit`.
   Otherwise open the Hapoalim login page in a new tab and **let the user log in**
   per `${CLAUDE_PLUGIN_ROOT}/reference/rules.md`: hands off the login page, watch only the tab's URL. Once the URL
   is under `/ng-portals/rb/`, navigate to the cards page above and confirm with
   `javascript_tool`: `!!(window.bnhpApp && window.bnhpApp.restContext)`.
3. **Bank rates.** Charges settled in EUR/USD are converted at the rates in the
   newest `output/bank/bank_snapshot_*.json`. If there is none, or it is not from
   today, suggest running `/scrape-hapoalim` first in the same tab (it also gives
   each card's upcoming debit to check against). If the user has no foreign-currency
   charges, it can be skipped.
4. **The download.** The extractor saves its snapshot as one browser download,
   `~/Downloads/card_snapshot_DDMMYYYY.json` (~50–150 KB, the user's own
   transactions, made in the logged-in tab). **Ask before the first one**; if the
   user gives standing approval, note it and don't ask again. `fetch` moves the file
   into the project and deletes it from Downloads. If Chrome blocks it ("multiple
   downloads"), ask the user to allow downloads for login.bankhapoalim.co.il in the
   address bar, then re-save `window.__CC_SNAPSHOT__` without re-extracting, or use
   the fallback in step 6.
5. **Extract.** Run `${CLAUDE_PLUGIN_ROOT}/tools/card-expenses-scraper/extraction/extract.js` via
   `javascript_tool`. The file is a `(async function(){…})();` IIFE: send its body
   prefixed with `await ` and without the trailing `;` so the tool awaits it. It
   returns `{len, cksum, n, chunks, parts, saved, statements}`. Check every
   `statements` line reads `nat X/Y` with X ≈ Y (≤ ₪50 apart); if not, stop and
   report.
6. **Fetch.**
   ```
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/tools/card-expenses-scraper" \
     python3 -m card_expenses fetch --expect-len <len> --expect-cksum <cksum>
   ```
   It takes the newest `~/Downloads/card_snapshot_*.json` (≤ 30 min old), waits up
   to 20 s for it, checks it against the page's figures, writes
   `output/.raw/cards.json` and deletes the download.
   **Fallback** (download declined, blocked, or saved elsewhere): for each part `i`
   pull `window.__CC_CHUNKS__.slice(10*i, 10*i+10)`, write each result's strings
   concatenated and JSON-unescaped to a temp file `p{i}.txt`, then
   `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/tools/card-expenses-scraper" python3 -m card_expenses join p0.txt … --parts "<parts>"`,
   which names any part to re-pull.
7. **Build.**
   ```
   PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/tools/card-expenses-scraper" \
     python3 -m card_expenses build output/.raw/cards.json --expect-len <len> --expect-cksum <cksum>
   ```
   USD columns use `--rate` if given, else today's Bank of Israel rate; say which.
   It refuses on a statement that doesn't reconcile, a currency with no rate (run
   `/scrape-hapoalim`, or `--fx CCY=rate` with a rate from the bank or a live quote,
   and say so), or a broken invariant. Fix the cause; don't bypass. On success it
   writes `output/cards/card_expenses_MMMYYYY.{json,md}`.
8. **Categories.** Skim the "Other" category (and anything obviously mis-filed) in
   the `.md`. Don't guess what an unknown business is: list the merchants worth
   asking about (≥ ₪200 in a month, or recurring) and ask the user which category
   each belongs to — one of the categories in the plugin's `card_expenses/config.py`,
   or a name of their own. Write the answers to **`my_categories.json` in the user's
   data folder** (`{"display name exactly as the report prints it": "Category"}`;
   create it if missing, keep existing entries), then re-run `build`. Never edit the
   plugin's files for this: a plugin update replaces them. A widely-known chain every
   user would want is worth suggesting to the plugin's maintainer instead.
9. **Report**, table-first: one table of the months (each card, total ₪ and $), the
   monthly budget split (routine vs travel / one-offs / installments / Bit), the top
   5 merchants, every 🔴/🟡 flag with its ₪ figure, and the current cycle so far.
   End with one concrete observation worth acting on.

## Don'ts

- Don't publish, upload or paste the report anywhere; `output/` stays on this
  computer.
- Don't print account numbers or the card identifiers the extractor uses in-page;
  a card's last 4 digits are fine.
- Don't commit or share `my_categories.json` or anything in `output/`.
