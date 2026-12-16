"""Writes the test fixtures: a MADE-UP card snapshot and bank snapshot.

    python3 tests/make_fixtures.py

Nothing here comes from a real account. Two invented cards (•1111 with the
bank's Hebrew categories, •2222 with MCC text), eight closed statements
(Feb–Sep 2025, i.e. spend months Jan–Aug: six analysed + two lookback) and the
open cycle due 02/10/2025. Built to exercise every rule: an installment still
running and one finished, a refund in two parts booked two statements after
its charge, a refund with no charge, EUR- and USD-settled charges (one bought
in GBP), Bit transfers, a large one-off, micro-charges at one online merchant,
a same-day duplicate, a zero-amount row, a standing order that jumps, online
charges debited one by one, and one statement with a small discount.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).parent / "fixtures"
COLS = ["s", "src", "ev", "dd", "m", "cat", "amt", "oamt", "ocur", "type", "pn", "pt", "ref", "note", "dcur"]
LABEL = {"1111": "מסטרקארד •1111", "2222": "ויזה •2222"}
CLOSED = [date(2025, m, 2) for m in range(9, 1, -1)]   # newest first, as the extractor reads them
OPEN = date(2025, 10, 2)
DISCOUNT = {("1111", date(2025, 6, 2)): 3.10}           # bank total lower than its rows

rows: list[dict] = []
_ref = [100000]


def ymd(d: date) -> str:
    return d.strftime("%Y%m%d")


def spend(stmt: date, day: int) -> date:
    """A purchase on `day` of the month the statement covers."""
    first = (stmt.replace(day=1) - timedelta(days=1)).replace(day=1)
    return first.replace(day=day)


def add(card, stmt, src, ev, m, cat, amt, *, dd=None, oamt=0, ocur="", type_="", pn=0, pt=0, dcur=0,
        cycle="previous"):
    _ref[0] += 7
    rows.append({"card": card, "stmt": stmt, "cycle": cycle, "src": src, "ev": ev, "dd": dd, "m": m, "cat": cat,
                 "amt": round(amt, 2), "oamt": oamt, "ocur": ocur, "type": type_, "pn": pn, "pt": pt,
                 "ref": str(_ref[0]), "dcur": dcur})


for k, st in enumerate(sorted(CLOSED)):            # k = 0 for the oldest
    # •1111 — Hebrew bank categories; its online charges debit one by one.
    for day, base in ((5, 281.0), (14, 311.6), (23, 295.9)):
        add("1111", st, "N", spend(st, day), 'שופרסל דיל רמת גן בע"מ', "מכולת/סופר", base + k * 3.5)
    add("1111", st, "N", spend(st, 9), 'ארומה תל אביב בע"מ', "מסעדות/קפה", 42.0)
    add("1111", st, "N", spend(st, 20), 'ארומה תל אביב בע"מ', "מסעדות/קפה", 38.5)
    add("1111", st, "N", spend(st, 16), "פז ירושלים", "דלק", 250.0)
    add("1111", st, "N", spend(st, 1), "בזק הוראת קבע", "תקשורת", 99.9, type_="הוראת קבע")
    ev = spend(st, 3)
    add("1111", st, "I", ev, "STOCKHOLM ~SPOTIFY P1A2B3C4D5", "", 21.9, dd=ev + timedelta(days=2))
    ev = spend(st, 12)
    add("1111", st, "I", ev, "NETFLIX.COM", "", 54.9, dd=ev + timedelta(days=1))
    # •2222 — MCC categories; its online charges debit on the statement date.
    add("2222", st, "N", spend(st, 7), "רמי לוי שיווק השקמה", "GROCERIES/SUPERMARKT", 410.3 + k)
    add("2222", st, "N", spend(st, 21), "רמי לוי שיווק השקמה", "GROCERIES/SUPERMARKT", 365.0)
    add("2222", st, "N", spend(st, 11), "WOLT", "FAST FOOD RESTAURANT", 89.0)
    add("2222", st, "N", spend(st, 25), "WOLT", "FAST FOOD RESTAURANT", 89.0)
    add("2222", st, "N", spend(st, 18), "סופר - פארם דיזנגוף", "DRUG STORES,PHARMACY", 120.0)
    if k % 2:
        add("2222", st, "I", spend(st, 15), "AMAZON MKTPLACE PMTS", "", 150.0, dd=st)

# A zero-amount row (a waived card fee) — dropped by the loader.
add("1111", date(2025, 3, 2), "N", spend(date(2025, 3, 2), 28), "דמי כרטיס", "", 0.0)

# Bit transfers (one in a lookback month, two in the window).
add("1111", date(2025, 2, 2), "N", date(2025, 1, 19), "העברה ב BIT", "", 250.0)
add("1111", date(2025, 5, 2), "N", date(2025, 4, 8), "העברה ב BIT", "", 500.0)
add("1111", date(2025, 8, 2), "N", date(2025, 7, 22), "העברה ב BIT", "", 300.0)

# IKEA: 12 payments of ₪300 bought 10/03/2025, still running (payment 7 in the open cycle).
for pn, st in enumerate([date(2025, m, 2) for m in range(4, 10)], start=1):
    add("1111", st, "N", date(2025, 3, 10), 'איקאה ראשון לציון בע"מ', "רהיטים", 300.0, type_="תשלומים", pn=pn, pt=12)
# KSP: 3 payments of ₪400 bought 05/01/2025, finished in April.
for pn, st in enumerate([date(2025, m, 2) for m in range(2, 5)], start=1):
    add("2222", st, "N", date(2025, 1, 5), "קיי.אס.פי מחשבים", "HOUSEHOLD APPL.STORE", 400.0, type_="תשלומים", pn=pn, pt=3)

# Airbnb ₪2,400 in April, refunded in June in two parts (₪2,000 + ₪400, one day).
add("2222", date(2025, 5, 2), "I", date(2025, 4, 18), "AIRBNB * HM4ABCDEF", "", 2400.0, dd=date(2025, 5, 2))
add("2222", date(2025, 7, 2), "I", date(2025, 6, 20), "AIRBNB * HM4ABCDEF", "", -2000.0, dd=date(2025, 7, 2))
add("2222", date(2025, 7, 2), "I", date(2025, 6, 20), "AIRBNB * HM4ABCDEF", "", -400.0, dd=date(2025, 7, 2))
# A refund with no charge in the snapshot.
add("1111", date(2025, 8, 2), "N", date(2025, 7, 14), "ZARA DIZENGOFF", "", -600.0)

# A June trip: EUR-settled charges and a GBP purchase settled in USD.
st = date(2025, 7, 2)
add("2222", st, "I", date(2025, 6, 11), "PARIS ~UNIQLO RIVOLI", "", 120.0, dd=st, oamt=120.0, ocur="EUR", dcur=100)
add("2222", st, "I", date(2025, 6, 12), "PARIS ~LE PETIT CAFE", "", 45.5, dd=st, oamt=45.5, ocur="EUR", dcur=100)
add("2222", st, "I", date(2025, 6, 13), "LONDON ~MUSEUM SHOP", "", 51.2, dd=st, oamt=40.0, ocur="GBP", dcur=19)
# A large one-off.
add("1111", st, "N", date(2025, 6, 7), 'מחסני חשמל בע"מ', "מוצרי חשמל", 3200.0)
# Seven small charges at one online game store in June.
for day in (2, 4, 9, 13, 17, 22, 27):
    ev = date(2025, 6, day)
    add("1111", st, "I", ev, "STEAMGAMES.COM 1234567890", "", 19.9, dd=ev + timedelta(days=1))
# Same merchant, same amount, same day.
add("1111", date(2025, 9, 2), "N", spend(date(2025, 9, 2), 20), 'ארומה תל אביב בע"מ', "מסעדות/קפה", 38.5)

# The open cycle (due 02/10/2025). •1111's open cycle carries no bank category.
o = dict(cycle="current")
add("1111", OPEN, "N", date(2025, 9, 4), 'שופרסל דיל רמת גן בע"מ', "", 301.2, **o)
add("1111", OPEN, "N", date(2025, 9, 11), 'שופרסל דיל רמת גן בע"מ', "", 288.4, **o)
add("1111", OPEN, "N", date(2025, 9, 9), 'ארומה תל אביב בע"מ', "", 42.0, **o)
add("1111", OPEN, "N", date(2025, 9, 1), "בזק הוראת קבע", "", 260.0, type_="הוראת קבע", **o)  # a catch-up bill
add("1111", OPEN, "N", date(2025, 3, 10), 'איקאה ראשון לציון בע"מ', "", 300.0, type_="תשלומים", pn=7, pt=12, **o)
add("1111", OPEN, "I", date(2025, 9, 3), "STOCKHOLM ~SPOTIFY P1A2B3C4D5", "", 21.9, dd=date(2025, 9, 5), **o)
add("2222", OPEN, "N", date(2025, 9, 7), "רמי לוי שיווק השקמה", "GROCERIES/SUPERMARKT", 380.0, **o)
add("2222", OPEN, "N", date(2025, 9, 11), "WOLT", "FAST FOOD RESTAURANT", 89.0, **o)
add("2222", OPEN, "I", date(2025, 9, 15), "AMAZON MKTPLACE PMTS", "", 150.0, dd=OPEN, **o)


def build():
    statements, index = [], {}
    for card in ("1111", "2222"):
        for st, cycle in [(s, "previous") for s in CLOSED] + [(OPEN, "current")]:
            rs = [r for r in rows if r["card"] == card and r["stmt"] == st]
            nat = round(sum(r["amt"] for r in rs if r["src"] == "N"), 2)
            index[(card, st)] = len(statements)
            statements.append({
                "card": card, "label": LABEL[card], "cycle": cycle, "stmt": st.isoformat(),
                "national_total": round(nat - DISCOUNT.get((card, st), 0), 2), "national_sum": nat,
                "international_sum": round(sum(r["amt"] for r in rs if r["src"] == "I"), 2), "n": len(rs),
            })
    out_rows = []
    for r in rows:
        dd = r["dd"] if r["src"] == "I" or (r["dd"] and r["dd"] != r["stmt"]) else None
        out_rows.append([index[(r["card"], r["stmt"])], r["src"], ymd(r["ev"]), ymd(dd) if dd else "", r["m"], r["cat"],
                         r["amt"], r["oamt"], r["ocur"], r["type"], r["pn"], r["pt"], r["ref"], "", r["dcur"]])
    cards = {
        "source": "Bank Hapoalim cards", "snapshot_date": "16/09/2025", "snapshot_time": "16/09/2025, at 10:30",
        "statements": statements, "currency_codes": {"0": 'ש"ח', "19": "דולר", "100": "אירו"},
        "cols": COLS, "rows": out_rows,
    }
    # What the bank snapshot reports as each card's next debit: the open cycle's
    # shekel charges due on the statement date (online ones already debited excluded).
    upcoming = {c: round(sum(r["amt"] for r in rows if r["card"] == c and r["cycle"] == "current"
                             and r["dcur"] == 0 and (r["dd"] in (None, OPEN))), 2) for c in LABEL}
    bank = {
        "source": "Bank Hapoalim", "snapshot_date": "16/09/2025",
        "accounts": [{"foreign_balances": [
            {"currency": "USD", "balance": 1000.0, "balance_ils": 3700.0},
            {"currency": "EUR", "balance": 500.0, "balance_ils": 2000.0},
        ]}],
        "cards": [{"label": LABEL[c], "upcoming_charge": upcoming[c], "debit_date": "02/10/2025"} for c in LABEL],
    }
    return cards, bank


if __name__ == "__main__":
    cards, bank = build()
    OUT.mkdir(exist_ok=True)
    (OUT / "card_snapshot_example.json").write_text(json.dumps(cards, ensure_ascii=False, separators=(",", ":")),
                                                    encoding="utf-8")
    (OUT / "bank_snapshot_example.json").write_text(json.dumps(bank, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {len(cards['rows'])} rows, {len(cards['statements'])} statements; upcoming "
          + ", ".join(f"•{c['label'][-4:]} {c['upcoming_charge']}" for c in bank["cards"]))
