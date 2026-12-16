# Poalim MyTrade — Securities-Snapshot Library

With you logged into Bank Hapoalim in Chrome, this library reads the **Poalim
MyTrade** securities site (`https://login.bankhapoalim.co.il/mytrade/app`) and
writes a Markdown **securities snapshot** (+ JSON sidecar) to `output/mytrade/`:
every position in the account, with totals per currency and in ₪ and $.

## Two halves

| Half | What it does | Where |
|---|---|---|
| **Chrome extractor** | Logged-in MyTrade tab → canonical JSON | `extraction/extract.js`, `extraction/SELECTORS.md` |
| **Python writer** | JSON → checked Markdown snapshot + sidecar | `poalim_trade_scraper/` |

It uses the same session as the Hapoalim portal, so there is no second login, and
nothing is stored. Claude runs it with **`/scrape-mytrade`**
(`.claude/skills/scrape-mytrade/SKILL.md`).

## Run

```
cd tools/poalim-trade-scraper
python3 -m poalim_trade_scraper build extraction/out.json [--rate <USD/NIS>] \
    --expect-len <len> --expect-cksum <cksum>
```

Without `--rate` it uses today's Bank of Israel representative rate
(`tools/fx.py`). The snapshot says which rate it used.

## What makes `build` refuse

No positions; a row whose units × price is not its value (the API changed); an
ILS row whose value differs from its ₪ value; a length or checksum that does not
match what the page printed. A security it has not seen before is simply listed.

## Test

```
python3 -m pytest tests/ -q
```

The fixture is made-up data in the API's shape; no network is used.
