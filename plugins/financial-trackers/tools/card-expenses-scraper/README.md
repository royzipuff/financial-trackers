# Card Expenses Scraper

Reads the last six closed statements plus the open cycle of every Bank Hapoalim
credit card (logged-in portal, Claude in Chrome), and writes a monthly breakdown
by business name with insights: where the money goes, what recurs, and what is
worth a flag. Run it with **`/hapoalim-cc-analysis`** (`skills/hapoalim-cc-analysis/SKILL.md` in the plugin).

```
extraction/extract.js      in-page extractor (Claude in Chrome javascript_tool)
extraction/SELECTORS.md    endpoint map, data traps, transfer recipe
card_expenses/             snapshot → analysis
  load.py                  parse + checksum + FX conversion + reconciliation
  normalize.py             merchant display names, categories
  config.py                aliases, category maps (classification only, no figures)
  analyze.py               months, budget, insights, SCHEMA.md invariants
  report.py                Markdown report
SCHEMA.md                  the JSON contract of the output
tests/                     offline gate on made-up data (tests/make_fixtures.py)
```

```bash
python3 -m card_expenses fetch --expect-len N --expect-cksum C   # ~/Downloads → extraction/out.json
python3 -m card_expenses join p0.txt p1.txt … --parts "<parts>"  # fallback: hand-pulled slices
python3 -m card_expenses build extraction/out.json --expect-len N --expect-cksum C [--rate 3.65]
python3 -m card_expenses build extraction/out.json --check     # verify only
python3 -m pytest tests/ -q
```

Output: `output/cards/card_expenses_MMMYYYY.{json,md}` (one per month, overwritten).
`output/` is not committed.

## Where each number comes from

| Figure | Source |
|---|---|
| Transactions, amounts, merchant names, bank categories | The portal, via `extract.js` |
| FX for EUR/USD-settled charges | Newest `output/bank/*.json` (from `/scrape-hapoalim`) — the bank's own revaluation rates (`--fx CCY=rate` to add one) |
| USD column | `--rate`, else today's Bank of Israel representative rate (`tools/fx.py`) |
| Next debit per card (checked against the open cycle) | Newest bank snapshot JSON |
| Your own merchant categories | `my_categories.json` at the project root (not committed) |

## Your categories

A merchant the rules file wrongly, or leave in "Other", is fixed in
`my_categories.json` at the project root — its display name exactly as the report
prints it, and a category (one of `config.CATEGORIES`, or a name of your own):

```json
{"קפה השכונה": "Restaurants & cafés", "PET SHOP": "Pets"}
```

It is checked before every other rule, and stays on your computer.

## Refuses to write when

- the joined snapshot fails its length / checksum;
- a statement's national rows miss the bank's own total by more than ₪50 (paging or a dropped row);
- a charge settled in a currency with no rate;
- any SCHEMA.md invariant fails (month total = Σ merchants = Σ categories = Σ cards; per-merchant card split; insight arrays aligned to the closed months).

Read-only: no payments, no transfers, no card actions. The snapshot carries only each card's last four digits — no account or card identifiers.
