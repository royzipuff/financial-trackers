# Bank Hapoalim cards — transaction site map

> Status: **MAPPED November 2026** against a live account with two cards (which
> report categories differently).
> Same logged-in session as `/scrape-hapoalim`; auth, `restContext` and account
> discovery are identical to `tools/bank-hapoalim-scraper/extraction/SELECTORS.md`.
> If a scrape stops working, the bank has probably changed its API: re-map from
> the SPA route below with the browser's network requests.

## Endpoints

| Purpose | Endpoint |
|---|---|
| Card list + newest closed statement | `GET {api}/cards/transactions-totals?accountId={id}&transactionsType=previous&lang=he` |
| Card list + open cycle debit date | `GET {api}/cards/transactions-totals?accountId={id}&transactionsType=current&lang=he` |
| Transactions of one statement | `GET {api}/cards/transactions?…&transactionsType=previous&statementDate=YYYYMMDD…` |
| Transactions of the open cycle | `GET {api}/cards/transactions?…&transactionsType=current&debitDate=YYYYMMDD…` |

`cards/transactions` params, all from the totals response's `cardIdentification`
and `nationalTransactionsTotal[0]`: `accountId, cardSuffix, cardIssuingSPCode,
cardIdServiceProvider, transactionsType, totalInd=1, statementDate|debitDate,
eventCurrencyDescription` (passed verbatim, including the literal string `null`
that some cards' closed statements carry), `debitEventOrigin=1, offset=0, limit=500,
cardIdHapoalim` (only when non-null), `lang=he`. SPA route that fires them:
`/ng-portals/rb/he/plastic-cards/previous-debit` ("חיובים קודמים").

- **Older statements:** the totals endpoint lists only the newest one, but
  `statementDate` accepts any earlier statement — step back a month at a time
  (debits fall on the 2nd).
- **Open cycle:** keyed by `debitDate`. An empty `statementDate` there makes the
  request fail at the network level ("Failed to fetch").
- `limit` appears to be ignored (over 100 rows came back with `limit=50`); the
  builder's reconciliation check catches paging if that ever changes.

## Response

`card.nationalTransactions[]` (one group per debit date) and
`card.internationalTransactions[]` (online / foreign charges, often one group
per charge), each `{transactionsTotal, transactionsDetails[]}`.

| Canonical (`cols`) | API field |
|---|---|
| `ev` | `eventDate` (purchase date) |
| `dd` | `debitDate` (kept for international rows) |
| `m` | `merchantDetails.merchantName` |
| `cat` | `merchantDetails.merchantCategoryDescription` — Hebrew on some cards, MCC text on others, **blank** on some cards' international rows and open cycle |
| `amt` | `currencyAmount.amount` — **in the debit currency** |
| `dcur` | `currencyAmount.currencyCode` (0 ILS, 19 USD, 100 EUR) |
| `oamt`, `ocur` | `originalAmount`, `eventCurrencyDescription` (purchase currency) |
| `type` | `creditTransactionType` (`הוראת קבע` standing order, `תשלומים…` installments) |
| `pn`, `pt` | `paymentNumber`, `paymentsNumber` |

## Traps (each one would have produced a wrong figure)

1. **International charges are not in the statement total.** The national
   `transactionsTotal.previousAmount` covers national rows only. On some cards
   the online charges (streaming, apps, delivery…) are debited **individually**
   within days of purchase; on others they debit on the statement date **on top
   of** the national total. `/scrape-hapoalim` counts both in a card's upcoming
   charge (`national_charge` + `online_charge`).
2. **`amt` is not always shekels.** EUR purchases settle in EUR (`dcur` 100), USD in
   USD; a GBP purchase may settle in **USD**. No ILS figure is
   provided (`debitExchangeRate` = 0). The builder converts with the bank's own
   revaluation rates from the newest bank snapshot (`/scrape-hapoalim`).
3. **Merchant names vary** by card and channel: `בע”מ` / `בע"מ` / `בע?מ` /
   truncated `בע`; foreign descriptors carry a city prefix and a reference suffix
   (`STOCKHOLM ~SPOTIFY P1A2B3C4D5`). `card_expenses/normalize.py` cleans them;
   chain branches merge only through `config.ALIASES`.
4. Installment rows carry the **original** purchase date (a 36-payment plan shows
   the same `eventDate` every month) — group by statement, never by event date.

## Moving the data out of the page

**Default: a browser download.** With `SAVE_FILE = true` the
extractor saves the snapshot as `~/Downloads/card_snapshot_DDMMYYYY.json` (Blob +
`<a download>`; Chrome allowed it from script with no gesture) and
`python3 -m card_expenses fetch --expect-len --expect-cksum` moves it into
`extraction/out.json` and deletes the download. One step instead of ~6 copy rounds.
Ask the user before the first download (see the skill).

**Fallback: slices.** The snapshot is tens of KB; `javascript_tool` truncates a returned *string* at ~1KB
but returns an *array* of strings whole. The extractor parks
`window.__CC_CHUNKS__` (900-char strings) and returns `parts` — one
`len:cksum` per 10 chunks. Pull `window.__CC_CHUNKS__.slice(10*i, 10*i+10)` per
part, save each pull's strings concatenated (JSON-unescaped) as `p{i}.txt`, then
`python3 -m card_expenses join p0.txt … --parts "<parts>"`, which names any part
that needs re-pulling. Avoid filler like long runs of one character in test
returns — the tool blocks them as base64.

Ruled out: POSTing from the bank tab to `127.0.0.1` ("Failed to
fetch" — CSP / private-network block) and a `window.open` relay (popup blocked
without a user gesture).

## Validation (each run)

- Every closed statement's national rows sum to the bank's national total
  (`build` refuses a gap over ₪50; a few shekels is a statement-level discount).
- The open cycle due on the next statement date matches the bank snapshot's
  upcoming charge per card (`build` flags a gap).
- Offline gate: `python3 -m pytest tests/ -q` (made-up data).
