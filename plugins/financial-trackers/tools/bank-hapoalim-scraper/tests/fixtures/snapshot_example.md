# Bank Hapoalim — Balance Snapshot (Mar 15, 2026)

> Live scrape of the logged-in Bank Hapoalim portal. Native currencies shown; USD column at USD/NIS 3.5 (test rate).
>
> Data accuracy: 15/03/2026, at 09:30.

## Accounts (ILS)

| Account | Current Balance | Withdrawable | Credit Limit |
|---|---:|---:|---:|
| 12-100-111111 | ₪25,000.00 / $7,142.86 | ₪30,000.00 | ₪5,000.00 |
| 12-100-222222 | ₪4,000.00 / $1,142.86 | ₪4,000.00 | ₪0.00 |

## Foreign Currency

| Account | Currency | Balance | ≈ ILS |
|---|---|---:|---:|
| 12-100-111111 | USD | 1,000.00 | ₪3,500.00 |
| 12-100-111111 | EUR | 500.00 | ₪2,000.00 |

> FX balances are revalued to ILS at the bank's own scrape-time cross-rate (from the FX response), not the header USD/NIS rate.

## Cards (upcoming charges)

| Card | Upcoming Charge | of which national | of which online | Debit Date |
|---|---:|---:|---:|---|
| Mastercard •1234 | ₪3,000.00 | ₪2,500.00 | ₪500.00 | 02/04/2026 |
| Visa •5678 | ₪1,500.00 | — | — | 10/04/2026 |

> Upcoming = national + online charges billed in shekels and not yet debited. Online charges on some cards settle on the statement date on top of the national total; foreign-currency charges settle from the FX sub-accounts and are excluded.

## Bottom Line

| Metric | Value |
|---|---:|
| Total ILS cash (current accounts) | ₪29,000.00 / $8,285.71 |
| Total FX cash (ILS-equiv) | ₪5,500.00 / $1,571.43 |
| **Total bank cash (ILS + FX)** | **₪34,500.00 / $9,857.14** |
| Total upcoming card charges | ₪4,500.00 / $1,285.71 |

> **Total bank cash** = ILS current accounts + FX balances at the bank's own revaluation.
