# Bank Hapoalim — Balance-Snapshot Library

With you logged into the Bank Hapoalim portal in Chrome, this library reads the
logged-in account dashboard's own JSON API and produces a Markdown **balance
snapshot** (+ a canonical JSON sidecar) in the project's `output/bank/`.

Scope is **balances/status only** — no transactions:
- ILS current-account balance (per account)
- foreign-currency (מט"ח) sub-balances
- credit-card upcoming-charge summary from the Hapoalim dashboard
- the mortgage balance, per track (when the account has one)

## Two halves

| Half | What it does | Where |
|---|---|---|
| **Chrome-MCP extractor** | Reads the logged-in dashboard → canonical JSON | `extraction/extract.js`, `extraction/SELECTORS.md` |
| **Python writer** | Canonical JSON → Markdown snapshot (+ JSON sidecar) | `bank_hapoalim_scraper/` |

Auth is **Claude in Chrome**: you log in (handling the SMS code), nothing is
stored. Claude runs the whole thing with **`/scrape-hapoalim`**
(`../../.claude/skills/scrape-hapoalim/SKILL.md`).

## Reference

Endpoint/auth model adapted from `eshaham/israeli-bank-scrapers`
(`src/scrapers/hapoalim.ts`), which covers the ILS current account only. The
foreign-currency, credit-card and mortgage endpoints were discovered on a live
session — see `extraction/SELECTORS.md` for the paths, field mappings and checks.

## Run (Python half, once you have a canonical JSON)

```
cd tools/bank-hapoalim-scraper
python3 -m bank_hapoalim_scraper build extraction/out.json
# → writes bank_snapshot_MMMYYYY.md (+ .json sidecar) into output/bank/
# other target:  --out-dir <dir>
# USD/NIS for the USD column:  --rate 3.5  (default: today's Bank of Israel rate)
```

The filename/date come from the snapshot's `snapshot_date` (one file per month,
overwritten). The snapshot header states the USD/NIS rate and where it came from.

## Test (offline)

```
python3 -m pytest tests/ -q
```

Round-trips a made-up fixture snapshot to a golden Markdown file (no live site,
no network). Regenerate the golden with the one-liner at the top of
`tests/test_md_writer.py` if the format changes on purpose.

## Canonical JSON shape

```json
{
  "bank_name": "Bank Hapoalim",
  "snapshot_date": "15/03/2026",
  "snapshot_time": "15/03/2026, at 09:30",
  "accounts": [
    { "account_id": "12-100-111111", "currency": "ILS",
      "current_balance": 25000.0, "withdrawal_balance": 30000.0, "credit_limit": 5000.0,
      "foreign_balances": [ { "currency": "USD", "balance": 1000.0, "balance_ils": 3500.0 } ] }
  ],
  "cards": [
    { "label": "Mastercard •1234", "upcoming_charge": 3000.0, "national_charge": 2500.0,
      "online_charge": 500.0, "debit_date": "02/04/2026", "currency": "ILS" }
  ],
  "mortgage": { "balance": 900000.0, "bank_total": 900000.0, "payoff_balance": 901000.0,
                "monthly_payment": 5000.0, "arrears": 0, "as_of": "15/03/2026",
                "loans": [ { "balance": 600000.0, "monthly_payment": 3200.0,
                             "interest_type": "פריים", "linkage": "לא צמוד",
                             "rate": 4.5, "end_date": "10/01/2050" } ] }
}
```

`mortgage` is present only when the account has one.

## Notes

- Read-only: it never pays, transfers or trades.
- The snapshot and its JSON hold your account numbers and balances. They live in
  `output/bank/`, which is in `.gitignore`: never commit them.
