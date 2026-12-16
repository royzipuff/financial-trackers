# Bank Hapoalim — Site Map (Phase 0 discovery)

> Status: **MAPPED.** `STRATEGY = "network"`. ILS current-account, foreign-currency
> (מט"ח), credit-card upcoming charges and the mortgage are discovered, implemented
> in `extract.js`, and were validated end-to-end against a live account.

## Login / navigation
- Login URL: `https://login.bankhapoalim.co.il/cgi-bin/poalwwwc?reqName=getLogonPage`
- Fields (manual — the user logs in, incl. OTP/2FA): `#userCode`, `#password`, submit `.login-btn`.
- Success redirects to one of: `/portalserver/HomePage`, `/ng-portals-bt/rb/he/homepage`,
  `/ng-portals/rb/he/homepage`. Invalid login → an `/AUTHENTICATE/LOGON?...errorcode=1.6...` URL.
- Land on the account dashboard before running `extract.js`.

## Strategy decision — NETWORK
The dashboard is a single-page app; balances come from JSON endpoints under a
runtime-discovered `restContext` base. The API is exact and locale-independent;
scraping the formatted DOM would be brittle.

## Auth
| Fact | Detail |
|---|---|
| Mechanism | **Cookie session.** The app is already logged in → `fetch(url, {credentials:"include"})` rides the session cookies. |
| GET endpoints | Cookies alone are sufficient (accounts, balance). |
| POST endpoints | Need the XSRF double-submit token: read `XSRF-TOKEN` from `document.cookie`, echo as `X-XSRF-TOKEN`, plus `pageUuid` (the endpoint path) and a random `uuid`. |
| Nothing stored | No token is read into the snapshot, printed, or written to disk. |

## API base — `restContext`
```js
// window.bnhpApp.restContext carries a leading char (slash); drop it.
const api = "https://login.bankhapoalim.co.il/" + window.bnhpApp.restContext.slice(1);
```
Wait for `window.bnhpApp.restContext` to exist (≤25s) before building URLs.

## Endpoints

| Purpose | Endpoint | Status |
|---|---|---|
| Accounts | `GET https://login.bankhapoalim.co.il/ServerServices/general/accounts` | **Known** |
| ILS balance | `GET {api}/current-account/composite/balanceAndCreditLimit?accountId={id}&view=details&lang=he` | **Known** |
| FX balances (מט"ח) | `GET {api}/foreign-currency/transactions?accountId={id}&type=business&lang=he` | **Mapped** |
| Card summary | `GET {api}/cards/transactions-totals?accountId={id}&transactionsType=current&lang=he` | **Mapped** |
| Mortgage | `GET {api}/credit-and-mortgage/mortgages?accountId={id}&lang=he` | **Mapped** |
| Mortgage payoff | `GET {api}/credit-and-mortgage/mortgages/totals?accountId={id}&lang=he` | **Mapped** |

With `restContext = /ServerServices`, `{api}` = `https://login.bankhapoalim.co.il/ServerServices`.
SPA routes that fire these: `/ng-portals/rb/he/foreign-currency` (→ `/transactions`)
and `/ng-portals/rb/he/plastic-cards` (→ `/current-debit`).

**Account discovery:** `/ServerServices/general/accounts` → array of
`{bankNumber, branchNumber, accountNumber, accountClosingReasonCode}`. Keep only
`accountClosingReasonCode === 0` (open); build `accountId = bankNumber-branchNumber-accountNumber`.

**Balance response** (`balanceAndCreditLimit`): `currentBalance` (ILS balance you
want), `withdrawalBalance` (available), `creditLimitAmount`, plus credit-limit
utilization fields.

**FX response** (`foreign-currency/transactions`): `balancesAndLimitsDataList[]` —
one entry per currency sub-account with a numeric `currencyCode` + `currentBalance`.
Resolve the SWIFT code from the entry's own `revaluatedCurrentBalance[]` cross-rate
table (the element whose `revaluationCurrencyCode === currencyCode` carries
`currencySwiftDescription`, e.g. `USD`, `EUR`). Skip zero-balance entries.
⚠️ `type=business` is the value the app sent when this was mapped — some FX
accounts may use a different `type`. If FX balances come back empty while the
מט"ח view shows money, open that view and check the `type` the app sends.

**Card response** (`cards/transactions-totals`, `transactionsType=current`):
`cards[]`, each with `cardIdentification` (`cardSuffix`, `cardVendorProductName`)
and `cardBookedBalances.nationalTransactionsTotal[]` — one row per debit date.
The **upcoming** NIS charge is the row(s) with `debitedInd === false`; sum them,
take the nearest `debitDate`. **Plus** the not-yet-debited shekel rows of
`internationalTransactionsTotal[]` (`debitedInd === false`, `currentAmount > 0`,
`currencyCode === 0`): on some cards online charges settle on the statement date
on top of the national total, and reading national only understates that debit.
Foreign-currency international rows
(`currencyCode` ≠ 0) settle from the FX sub-account and are excluded.
⚠️ Read the NIS charge from `nationalTransactionsTotal` (shekel by definition) —
do **not** filter on the per-row `eventCurrencyDescription`, which is inconsistent
across cards (`"NIS"` on one, `"ILS"` on another; filtering on it silently
dropped a card). `internationalTransactionsTotal[]` holds foreign card
charges (out of scope for the NIS summary).

**Mortgage response** (`credit-and-mortgage/mortgages`): top-level
`revaluedBalance` (the balance the page shows), `validityDate` (YYYYMMDD),
`paymentAmount` (monthly), `arrearsAmount`, and `data[]`, one entry per track:
`revaluedBalance`, `paymentAmount`, `interestTypeDescription`,
`linkageTypeDescription`, `calculatedEndDate`, and `subLoanData[0].validityInterestRate`.
`mortgages/totals` gives `removalBalanceTotalAmt` (full repayment); its other
fields read 0 when mapped. SPA route that fires both:
`/ng-portals/rb/he/credit-and-mortgage/transactions` ("למשכנתאות שלי"). Mortgage
*actions* live on a separate host (`mortgage.bankhapoalim.co.il`), not used.
`mortgage.balance` = Σ track `revaluedBalance`; `bank_total` keeps the top-level
figure for the check (the two should be equal).

## Field mapping — API → canonical

| Canonical | API field |
|---|---|
| `account_id` | `bankNumber-branchNumber-accountNumber` |
| `current_balance` | `balanceAndCreditLimit.currentBalance` |
| `withdrawal_balance` | `balanceAndCreditLimit.withdrawalBalance` |
| `credit_limit` | `balanceAndCreditLimit.creditLimitAmount` |
| `foreign_balances[].currency` | FX `balancesAndLimitsDataList[].revaluatedCurrentBalance` self-match → `currencySwiftDescription` |
| `foreign_balances[].balance` | FX `balancesAndLimitsDataList[].currentBalance` |
| `cards[].label` | `cardIdentification.cardVendorProductName + " •" + cardSuffix` |
| `cards[].upcoming_charge` | `national_charge` + `online_charge` |
| `cards[].national_charge` | Σ `nationalTransactionsTotal[].currentAmount` where `debitedInd === false` |
| `cards[].online_charge` | Σ `internationalTransactionsTotal[].currentAmount` where `debitedInd === false` and `currencyCode === 0` |
| `cards[].debit_date` | nearest `nationalTransactionsTotal[].debitDate` (YYYYMMDD → DD/MM/YYYY) |

Money fields rounded to 2dp. Meta: `snapshot_date` / `snapshot_time` stamped from
the local clock (`DD/MM/YYYY`, `DD/MM/YYYY, at HH:MM`).

## Re-discovery notes (if the API changes)
1. On the logged-in dashboard, open the מט"ח / foreign-currency view and the card
   summary. Because `read_network_requests` proved flaky across SPA navigations,
   the reliable capture is to patch `window.fetch` / `XMLHttpRequest.prototype.open`
   to record `/ServerServices/` URLs into a `window` array, then click through the
   SPA (client-side nav keeps the recorder alive) and read the array back.
2. `javascript_tool` blocks output containing query strings — inspect recorded
   URLs by splitting off `?` and returning paths only; read individual param
   values via `URLSearchParams`.
3. An `async` IIFE returned to the REPL serializes as `{}` (pending promise) — run
   the extractor by parking the result on `window.__HP_SNAPSHOT__` and reading the
   global in a follow-up call, or `await` the IIFE explicitly.

## Retrieving the result
`javascript_tool` truncates returned strings at ~1KB. This snapshot is small
(a handful of accounts + cards) so it usually returns whole; if it ever exceeds
the cap, it is parked on `window.__HP_SNAPSHOT__` — pull it in slices (the
checksummed-slice technique in `tools/xnes-scraper/extraction/SELECTORS.md`).
The extractor also saves it as one browser download,
`~/Downloads/hapoalim_snapshot_DDMMYYYY.json`, and returns `{len, cksum, accounts,
cards, saved}`; `python3 tools/scraper_fetch.py hapoalim_snapshot -o
tools/bank-hapoalim-scraper/extraction/out.json --expect-len <len> --expect-cksum <cksum>`
moves it into place.

## Validation after each scrape
- Account count matches the dashboard.
- Each ILS `current_balance` matches the on-screen balance.
- FX balances match the מט"ח view.
- Card upcoming-charge totals match the "חיובים קרובים" widget.
- The mortgage `balance` equals `bank_total` and the "ההלוואות והמשכנתא שלי" page.
- Offline gate: `python3 -m pytest tests/ -q`.
