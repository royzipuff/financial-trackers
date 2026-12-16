# Xnes / Excellence Xtrade Pro — site map

How `extract.js` reads the platform. Read this when a scrape stops working: the
platform may have changed an endpoint, a field or its auth.

`STRATEGY = "network"`: the extractor calls the platform's own JSON API from the
logged-in tab, rather than reading the page.

## Login / navigation

- Landing URL once logged in: `https://extradepro.xnes.co.il/app`
- No click-through needed: the on-screen grid is **not** the data source.
- The UI language does not matter: the API returns both `EngName` and `HebName`.

## Why network, not DOM

- The portfolio grid is an Angular **CDK virtual-scroll** viewport
  (`cdk-virtual-scroll-viewport`) that keeps only ~14 rows in the DOM at a time.
- The `/app` dashboard widget is a **subset** view with no scrollable ancestor;
  scrolling does not page in the rest.
- A DOM scrape would therefore silently truncate a larger portfolio. The API
  returns every position in one call.

## Auth — the one fiddly part

The API authenticates on a **`session` request header**.

| Fact | Detail |
|---|---|
| Required header | `session`, **sufficient on its own** |
| Where it lives | **Angular memory only**: not a cookie, localStorage or sessionStorage |
| `csession` | In `sessionStorage`, also sent by the app, but **not sufficient** (500 with `ArgumentNullException`) |
| Cookies alone | Insufficient: `credentials: "include"` by itself returns 500 |

Because the token is memory-only, `extract.js` patches
`XMLHttpRequest.prototype.setRequestHeader` and `window.fetch`, then waits (≤ 25 s)
for the app's own polling traffic to reveal it. The app polls often, so this takes
a second or two. On timeout: click a security or switch tabs to make traffic, then
re-run.

> The value is never printed, stored or written to disk: it lives only inside the
> extractor's closure for the run.

## Endpoints

| Purpose | Endpoint |
|---|---|
| Account number | `GET /api/v2/json2/accounts` → `UserAccounts.UserAccount[0]["-key"]` |
| Holdings + cash | `GET /api/v2/json2/account/view/balances?account=<acct>&fields=<meta>&currency=ILS` |
| AI rating | `GET /dapi/v2/json2/market/analysts/score?provider=bridgewise&keys=<ONE key>` |

`fields` value used:
`EngName,EngSymbol,HebName,HebSymbol,Symbol,ExpirationDate,ItemType,StockType,IsEtf,IsForeign`

The API rejects two calls within ~1.2 s with `MinIntervalException`; the
extractor waits and retries.

With more than one account, the extractor reads the first one `/accounts` returns.

**Balances response**: two parallel arrays joined on the security key:

- `View.Account.AccountPosition.Balance[]`: the numbers, keyed by `EquityNumber`
- `View.Meta.Security[]`: names and symbols, keyed by `-Key`
- `View.Account.OnlineCashByCurrency[]`: `{Code, Value}` cash lines
- `View.Account.OnlineValue`: the account total, struck off the morning basis
  (`MorningValue + ProfitLoss`), so it drifts from a live sum of positions + cash
  during the day. Not a reconciliation check.

## AI rating — BridgeWise, one key per call

⚠️ **`keys=` accepts exactly one security per request.** Several comma-separated
keys return `{"StocksScore":{"-AsOfDate":…}}` with **no `Entry` array**: a silent
empty, not an error. The extractor loops single-key calls 120 ms apart.

- Score: `Entry[0].FinalScore` → rendered `"83/100"`.
- Label: `Entry[0].RecommendationValue` → `5=Strong Buy, 4=Buy, 3=Hold, 2=Sell, 1=Strong Sell`
  (matches the on-screen grid).
- Coverage is partial: ETFs and most thematic funds are not rated →
  `ai_recommendation = "-"`, `ai_rating = "-"`, as the platform's own export
  leaves them.
- `provider=TIPRANKS` exists but returns a different 1–10 `Score`, which is **not**
  what the UI column shows. Do not use it.

## Field mapping — `Balance[]` → canonical

| Canonical | API field |
|---|---|
| `security_name` | `Meta.Security.EngName` |
| `security_number` | `EquityNumber` (= `Meta.Security["-Key"]`) |
| `last_rate` | `LastRate` |
| `quantity` | `OnlineNV` |
| `value_ils` | `OnlineNisVL` |
| `value` | `OnlineVL` |
| `change_pct` | `BaseRateChangePercentage` |
| `daily_change` | `ProfitLoss` |
| `cost_price` | `AveragePrice` |
| `cost_change_pct` | `AveragePriceProfitLossPercentage` |
| `cost_change` | `AveragePriceProfitLoss` |
| `cost_change_ils` | `AveragePriceProfitLossNis` |
| `holding_ratio` | `OnlinePercentage` |
| `short` | `ShortNV` (absent → `0`) |
| `ai_recommendation` / `ai_rating` | BridgeWise (above) |
| `comment` | always `"-"` |

Money fields are rounded to 2 decimals, as the platform's export stores them.

**Row order:** the platform's export sorts **alphabetically by `security_name`**;
`extract.js` does the same.

**Meta:** `account_number` from `/accounts`; `generation_date` / `accuracy_date`
stamped from the local clock (`DD/MM/YYYY`, `DD/MM/YYYY, at HH:MM`). The on-page
`.security-trading-value` stamp is the quote time of the selected security, not a
portfolio date: do not use it.

## Retrieving the result

The extractor saves the snapshot as one browser download,
`~/Downloads/excellence_snapshot_DDMMYYYY.json`, and returns
`{len, cksum, n, cash, saved}`; `tools/scraper_fetch.py` moves it into the project
and checks it.

If Chrome blocks the download: `javascript_tool` truncates what it returns at about
1 KB, so pull `window.__EX_SNAPSHOT__` in 800-character slices (in parallel), save
each as returned, and join them with `extraction/reassemble.py --expect-len …
--expect-cksum …`. Both sides use the same checksum:

```js
let cs = 0; for (const ch of s) cs = (cs * 31 + ch.codePointAt(0)) % 4294967296;
```

## Not tried yet: the "Export to Excel" button

The platform has its own export control (`button.excel-icon-wrapper`, aria-label
*"Download table data in accessible excel file"*). If it downloads every row in
the "portfolio status" layout, it could replace the API path. Untested: check that
it exports all rows (not only the ~14 visible ones) and the same headers before
relying on it.

## Validation after each scrape

- Holding count matches the account on screen.
- Spot-check two rows (a US stock and a Tel Aviv one) against the screen.
- `value_ils / value` is the same for every USD row: a **single** implied USD/NIS
  rate. Any spread means the rows were priced on different bases.
- Tel Aviv rows: `value_ils == value`, price in agorot, no FX applied.
- Offline gate: `python3 -m pytest tests/ -q`.
