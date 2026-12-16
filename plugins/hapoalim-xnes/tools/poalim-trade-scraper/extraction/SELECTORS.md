# Poalim MyTrade — Site Map

> Status: **MAPPED** (Nov 2026). `STRATEGY = "network"`. `extract.js` reads the
> platform's own JSON API; the DOM is not needed. Re-read this file when a scrape
> stops working: the site may have changed.

## Login / navigation
- URL: `https://login.bankhapoalim.co.il/mytrade/app` ("פועלים MyTrade").
- **No separate login.** The site rides the Bank Hapoalim portal session. After
  `/scrape-hapoalim` (or any Hapoalim login), navigate the same tab here and run the
  extractor.
- The landing view ("מבט כללי") already polls the account endpoint. No click-through
  is needed; if auth times out, click **התיק שלי** to generate traffic.

## Strategy — NETWORK
Same trading-platform API family as Xnes / Excellence (`/api/v2/json2/...`, same
field names), mounted under `/ServerServices/mytrade/`.

## Auth — differs from Xnes

| Header | Where it lives | Needed |
|---|---|---|
| `session` | Angular memory only. Sniffed from the app's own XHR (`account/view` polls every ~10s) | **Yes** |
| `csession` | `sessionStorage.csession` | **Yes.** `session` alone → 401 `InvalidSessionException`. This is the opposite of Xnes, where `session` alone suffices |
| `X-XSRF-TOKEN` | Cookie `XSRF-TOKEN` | Only for the app's POSTs; the GET path below does not need it |

⚠️ **Error bodies echo the session id** (`"Message":"Invalid Session <uuid>"`).
Never return a raw error response from `javascript_tool`; the extractor throws
only the exception type.

## Endpoints

| Purpose | Endpoint |
|---|---|
| Account | `GET /ServerServices/mytrade/api/v2/json2/accounts` → `UserAccounts.UserAccount[0]["-key"]` (the securities account number) |
| Positions + cash | `GET /ServerServices/mytrade/api/v2/json2/account/view/balances?account=<acct>&fields=<meta>&currency=ILS` |
| (app's own) | `POST …/account/view?account=<acct>&fields=…` (same payload, needs XSRF; not used) |

`fields` used: `EngName,EngSymbol,HebName,HebSymbol,Symbol,ItemType,IsEtf,IsForeign,CurrencyCode`.

The extractor handles one securities account; with more than one it stops and says so.

**Response** (identical shape to Xnes):
- `View.Account.AccountPosition.Balance[]` holds the positions, keyed by `EquityNumber`.
- `View.Meta.Security[]` holds names and symbols, keyed by `-Key`.
- `View.Account.OnlineCash` is the ILS current account (the same figure `/scrape-hapoalim` reads).
- `View.Account.OnlineCashByCurrency[]` holds the foreign-currency lines (USD, EUR, …).

## Field mapping — `Balance[]` → canonical

| Canonical | API field | Note |
|---|---|---|
| `security_number` | `EquityNumber` | The bank's security number (stable) |
| `symbol` | `Meta.EngSymbol` | Some funds have none (e.g. Israeli money-market funds); some carry a suffix such as ` MV` |
| `currency` | `CurrencyCode` | Position currency: `ILS`, `USD`, … |
| `quantity` | `OnlineNV` | |
| `last_rate` | `LastRate` | **ILS securities in agorot** (250.00 = ₪2.50 per unit) |
| `value` | `OnlineVL` | Native currency |
| `value_ils` | `OnlineNisVL` | The bank's own ₪ revaluation. Context only |
| `cost_price` | `AveragePrice` | |
| `unrealized` / `_pct` | `AveragePriceProfitLoss` / `…Percentage` | Native currency |
| `lien` / `loan` | `LienNv` / `LoanNv` | Usually 0; the writer warns if not |

## Retrieving the result
The extractor saves the JSON as one browser download
(`~/Downloads/mytrade_snapshot_DDMMYYYY.json`) and returns `{len, cksum, n, saved}`;
`tools/scraper_fetch.py` moves it into the project and checks it. It also parks the
JSON on `window.__PT_SNAPSHOT__`: if Chrome blocks the download, pull it in 800-char
slices (in parallel) and pass `--expect-len` / `--expect-cksum` to `build`. Run the
file **as-is**: it starts with `await`, because a bare IIFE returns `{}` (the
unresolved Promise).

## Validation (built into `build`)
- At least one position, or the build refuses.
- `units × price` = value within 0.5%, with ILS rows ÷100 for agorot.
- ILS rows: `value == value_ils`.
- A single bank revaluation rate across USD rows (a warning if not).
- Manual check: the cash section matches the `/scrape-hapoalim` snapshot from the same session.
