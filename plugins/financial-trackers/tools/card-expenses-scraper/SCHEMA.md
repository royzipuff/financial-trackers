# Card-expenses analysis — output contract

`python3 -m card_expenses build` writes two files into `output/cards/`:

| File | Purpose |
|---|---|
| `card_expenses_MMMYYYY.json` | **The contract below**, for anything you build on top of it |
| `card_expenses_MMMYYYY.md` | Human-readable report of the same figures |

`MMMYYYY` is the snapshot month (e.g. `SEP2025`); one file per month, overwritten.

Window: the newest **6 closed months** + the open cycle. The extractor reads 2 older
statements as lookback for refund matching only; they never appear here. A refund is
filed in its original charge's month (`card_expenses.load.pair_refunds`).

All money is **ILS**, rounded to 2dp. Foreign-currency charges are already converted
(rates in `fx`). Refunds are negative and netted into their merchant.

```jsonc
{
  "schema": 1,
  "generated": "16/09/2025, at 10:30",          // snapshot time (bank clock, local)
  "snapshot_file": "tools/card-expenses-scraper/extraction/out.json",
  "fx": {                                        // ILS per 1 unit; used for non-ILS debits
    "USD": 3.7000, "EUR": 4.0000,
    "source": "output/bank/bank_snapshot_SEP2025.json (bank revaluation, 16/09/2025)"
  },
  "usd_ils": 3.65,                               // rate for any USD column
  "usd_source": "Bank of Israel representative rate (2025-09-16)",   // or "--rate"
  "cards": [ {"suffix": "1111", "label": "Mastercard •1111"},
             {"suffix": "2222", "label": "Visa •2222"} ],

  // Chronological, oldest first. The last entry may be the open (partial) cycle.
  "months": [
    {
      "key": "2025-04",                          // spend month = statement month − 1
      "label": "Apr 2025",
      "statement": "2025-05-02",                 // debit date of that statement
      "partial": false,                          // true only for the open cycle
      "total": 6123.45,                          // Σ merchants[].ils
      "by_card": {"1111": 3682.65, "2222": 2440.80},
      "n": 41,                                   // transaction count
      "merchants": [                             // ALL merchants, sorted by ils desc
        {"name": "Airbnb", "category": "Travel", "ils": 2400.0, "n": 1,
         "by_card": {"2222": 2400.0}}
      ],
      "categories": [                            // sorted by ils desc; Σ = total
        {"name": "Travel", "ils": 2400.0, "n": 1}
      ],
      "reconciliation": [                        // per card: bank's own national total vs ours
        {"card": "1111", "bank_national_total": 3001.20, "national_sum": 3004.30, "diff": 3.10}
      ]
    }
  ],

  // What a monthly budget should plan for the cards (closed months only).
  "budget": {
    "window": "Mar 2025 – Aug 2025", "months": 6,
    "card_monthly": 5400.12,                     // all-in average
    "routine_monthly": 4100.40,
    "lumpy_monthly": {"travel": 600.0, "one_offs": 533.33, "installments": 66.29, "bit_transfers": 100.0},
    "fx_settled_monthly": 180.40,                // part of card_monthly settled in EUR/USD
    "by_month": [{"key": "2025-03", "label": "Mar 2025", "card": 5012.92}]
  },

  "insights": {
    "window": "Mar–Aug 2025",                    // the closed months the insights cover
    "closed_months": 6,
    "kpis": [                                    // 4–6 headline tiles, in order
      {"label": "Avg monthly card spend", "value": 5400.12, "unit": "ILS",
       "detail": "6 closed statements, both cards"}
    ],
    "top_merchants": [                           // top 15 over the closed months
      {"name": "שופרסל", "category": "Groceries", "ils": 5504.46, "share": 0.17,
       "months_present": 6, "monthly": [900.0, 910.0, 905.0, 930.0, 925.0, 934.46]}   // aligned to closed months
    ],
    "categories": [                              // all categories over the closed months
      {"name": "Groceries", "ils": 9000.0, "share": 0.28, "monthly": [1500.0, 1490.0, 1510.0, 1500.0, 1495.0, 1505.0],
       "trend": "flat"}                          // "up" | "down" | "flat"
    ],
    "recurring": [
      {"name": "Netflix", "category": "Subscriptions & digital", "kind": "subscription",
       // kind: "standing_order" | "subscription" | "installment" | "habit"
       "monthly_avg": 54.9, "months_present": 6, "last_amount": 54.9,
       "card": "1111", "note": "same amount each time"}   // card: one suffix, or "1111/2222" when both cards carry it
    ],
    "flags": [
      {"severity": "medium", "title": "Bit transfers charged to the credit card",
       // severity: "high" | "medium" | "info"
       "detail": "₪800 in 2 transfer(s) …", "ils": 800.0}
    ]
  }
}
```

## Invariants (the builder enforces them)

1. `months[i].total == Σ months[i].merchants[].ils == Σ months[i].categories[].ils == Σ months[i].by_card` (±0.05).
2. Every merchant's `Σ by_card == ils`.
3. `insights.top_merchants[].monthly` and `insights.categories[].monthly` have exactly `closed_months` entries, aligned to the non-partial `months`, oldest first.
4. `|reconciliation[].diff|` ≤ ₪50 (the bank's national total vs the sum of its own rows; small gaps are statement-level discounts).
5. `budget.card_monthly` = `routine_monthly` + Σ `lumpy_monthly`, and × `months` = Σ closed-month totals.
