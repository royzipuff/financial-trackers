# Xnes / Excellence Xtrade Pro — portfolio scraper

With you logged into the Xnes (Excellence Xtrade Pro) platform in Chrome, Claude
reads your holdings and cash from the logged-in page and writes an `.xlsx` in the
layout of the platform's own "portfolio status" export, into `output/xnes/`.

Run it with **`/scrape-xnes`** (or "scrape Xnes"); the steps are in
`.claude/skills/scrape-xnes/SKILL.md`.

## Two halves

| Half | What it does | Where |
|---|---|---|
| **In-page extractor** | Reads the logged-in platform's own API → canonical JSON | `extraction/extract.js`, `extraction/SELECTORS.md` |
| **Python writer** | Canonical JSON → `.xlsx` | `excellence_scraper/` |

You log in yourself (with any SMS code); nothing is stored. Read-only: it never
trades or moves money.

## Install

```
cd tools/xnes-scraper
python3 -m pip install -r requirements.txt   # openpyxl, pytest
```

## Run (Python half, once you have a canonical JSON)

```
python3 -m excellence_scraper build extraction/out.json
# → writes "DD.MM.YYYY - portfolio status.xlsx" into output/xnes/
# override the target with:  --out-dir <dir>
```

The date and file name come from the snapshot's `accuracy_date`.

If Chrome blocks the extractor's download, pull `window.__EX_SNAPSHOT__` in
800-character slices and join them with `extraction/reassemble.py` (it checks the
length and checksum the extractor printed).

## Test (offline, on made-up data)

```
python3 -m pytest tests/ -q
```

## Canonical JSON shape

(Made-up values.)

```json
{
  "account_number": "000-000000",
  "generation_date": "01/03/2026",
  "accuracy_date": "01/03/2026, at 10:30",
  "holdings": [ { "security_name": "APPLE INC", "security_number": "100001",
    "last_rate": 200.0, "quantity": 10, "value_ils": 7400.0, "value": 2000.0,
    "change_pct": 0.5, "daily_change": 10.0, "cost_price": 150.0, "cost_change_pct": 33.33,
    "cost_change": 500.0, "cost_change_ils": 1850.0, "holding_ratio": 25.0,
    "short": 0, "ai_recommendation": "Buy", "ai_rating": "80/100", "comment": "-" } ],
  "cash": [ { "currency": "ILS", "balance": 1000.0, "label": "Online cash" } ]
}
```

`holdings` map 1:1 to the export's A–Q columns. `cash` has no native home in the
format, so it goes on a separate `Cash` sheet; the `Portfolio` sheet keeps the
export's layout.

## Layout notes

- Sheet `Portfolio`, English headers.
- Rows: `4` = `Portfolio` title · `5` account · `6` generation date · `7` accuracy
  date · `10` headers · `11+` holdings, sorted by security name. No totals row, no
  cash row, no sector column.
- Structural fidelity, not byte-identity: the decorative broker logo is omitted.
- Tel Aviv-listed securities: prices in agorot, `value_ils == value`, no FX
  applied, as in the platform's own export.
- The file's row 5 holds your account number: it stays on your computer
  (`output/` is not committed).
