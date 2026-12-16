"""Monthly breakdown + insights. Produces the dict described in SCHEMA.md."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

from . import config
from .load import BANK_SNAPSHOTS, Txn

# Insight thresholds.
TOP_MERCHANTS = 15
WINDOW = 6                    # closed months analysed; older statements are lookback for refunds only
LARGE_ONE_OFF = 2000.0        # ₪ — a single charge worth calling out
MICRO_CHARGES = 6             # charges at one online merchant in one cycle
TREND_BAND = 0.20             # category: last month vs earlier average
HABIT_MIN_MONTHLY = 100.0     # ₪/mo for a habit to be listed
SPIKE = 1.3                   # a month this × the others' average is a spike
JUMP = 1.5                    # a recurring charge this × its previous max is a jump
JUMP_MIN = 100.0              # … and at least this many ₪ more
MICRO_CATEGORIES = {"Gaming", "Subscriptions & digital", "Online shopping", "Other"}

MONTHS_EN = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def r2(x: float) -> float:
    return round(x + 0.0, 2)


def spend_month(stmt: date) -> str:
    """A statement debited on the 2nd of month M covers purchases of M−1."""
    y, m = (stmt.year, stmt.month - 1) if stmt.month > 1 else (stmt.year - 1, 12)
    return f"{y:04d}-{m:02d}"


def month_label(key: str) -> str:
    y, m = key.split("-")
    return f"{MONTHS_EN[int(m) - 1]} {y}"


def ils(x: float) -> str:
    return f"₪{x:,.0f}"


# ── months ──────────────────────────────────────────────────────────────────
def build_months(snap: dict, txns: list[Txn]) -> list[dict]:
    groups: dict[str, list[Txn]] = defaultdict(list)
    for t in txns:
        groups[spend_month(t.statement)].append(t)
    months = []
    for key in sorted(groups):
        ts = groups[key]
        partial = any(t.cycle == "current" for t in ts)
        merch: dict[str, dict] = {}
        cats: dict[str, dict] = {}
        by_card: dict[str, float] = defaultdict(float)
        for t in ts:
            m = merch.setdefault(t.name, {"name": t.name, "category": t.category, "ils": 0.0, "n": 0,
                                          "by_card": defaultdict(float)})
            m["ils"] += t.ils
            m["n"] += 1
            m["by_card"][t.card] += t.ils
            c = cats.setdefault(t.category, {"name": t.category, "ils": 0.0, "n": 0})
            c["ils"] += t.ils
            c["n"] += 1
            by_card[t.card] += t.ils
        merchants = sorted(({**m, "ils": r2(m["ils"]), "by_card": {k: r2(v) for k, v in m["by_card"].items()}}
                            for m in merch.values()), key=lambda m: -m["ils"])
        categories = sorted(({**c, "ils": r2(c["ils"])} for c in cats.values()), key=lambda c: -c["ils"])
        stmt = max(t.statement for t in ts)
        recon = [{"card": s["card"], "bank_national_total": s["national_total"],
                  "national_sum": s["national_sum"], "diff": r2(s["national_sum"] - s["national_total"])}
                 for s in snap["statements"] if spend_month(date.fromisoformat(s["stmt"])) == key]
        months.append({
            "key": key, "label": month_label(key), "statement": stmt.isoformat(), "partial": partial,
            "total": r2(sum(m["ils"] for m in merchants)),
            "by_card": {k: r2(v) for k, v in sorted(by_card.items())},
            "n": len(ts), "merchants": merchants, "categories": categories, "reconciliation": recon,
        })
    return months


def load_upcoming(path: Path | None = None) -> dict[str, dict]:
    """Card suffix → {amount, date} the bank snapshot reports as the next debit
    (the newest snapshot, or `path`). Empty when there is none."""
    files = [path] if path else sorted(BANK_SNAPSHOTS.glob("bank_snapshot_*.json"))
    best, best_d = None, date.min
    for p in files:
        d = json.loads(p.read_text(encoding="utf-8"))
        dd, mm, yy = d["snapshot_date"].split("/")
        if date(int(yy), int(mm), int(dd)) >= best_d:
            best, best_d = d, date(int(yy), int(mm), int(dd))
    out = {}
    for c in (best or {}).get("cards", []):
        out[c["label"].rsplit("•", 1)[-1]] = {"amount": c["upcoming_charge"], "date": c["debit_date"]}
    return out


# ── insights ────────────────────────────────────────────────────────────────
def build_insights(months: list[dict], txns: list[Txn], upcoming: dict[str, dict]) -> dict:
    closed = [m for m in months if not m["partial"]]
    open_ = [m for m in months if m["partial"]]
    keys = [m["key"] for m in closed]
    n = len(closed) or 1
    in_window = [t for t in txns if spend_month(t.statement) in keys]
    window_total = sum(m["total"] for m in closed)
    avg = window_total / n

    def monthly_of(pred) -> list[float]:
        acc = {k: 0.0 for k in keys}
        for t in in_window:
            if pred(t):
                acc[spend_month(t.statement)] += t.ils
        return [r2(acc[k]) for k in keys]

    # top merchants
    by_m: dict[str, list[Txn]] = defaultdict(list)
    for t in in_window:
        by_m[t.name].append(t)
    top = sorted(by_m.items(), key=lambda kv: -sum(t.ils for t in kv[1]))[:TOP_MERCHANTS]
    top_merchants = []
    for name, ts in top:
        monthly = monthly_of(lambda t, nm=name: t.name == nm)
        tot = sum(t.ils for t in ts)
        top_merchants.append({"name": name, "category": ts[0].category, "ils": r2(tot),
                              "share": round(tot / window_total, 4) if window_total else 0,
                              "months_present": sum(1 for v in monthly if v), "monthly": monthly})

    # categories
    cat_rows = []
    for cat in sorted({t.category for t in in_window}):
        monthly = monthly_of(lambda t, c=cat: t.category == c)
        tot = sum(monthly)
        earlier = mean(monthly[:-1]) if len(monthly) > 1 else monthly[0]
        trend = "flat"
        if earlier and monthly[-1] > earlier * (1 + TREND_BAND):
            trend = "up"
        elif monthly[-1] < earlier * (1 - TREND_BAND):
            trend = "down"
        cat_rows.append({"name": cat, "ils": r2(tot), "share": round(tot / window_total, 4) if window_total else 0,
                         "monthly": monthly, "trend": trend})
    cat_rows.sort(key=lambda c: -c["ils"])

    recurring = _recurring(txns, in_window, keys, n)
    flags = _flags(months, closed, open_, txns, in_window, avg, upcoming, recurring)

    # KPIs
    fixed = sum(r["monthly_avg"] for r in recurring if r["kind"] != "habit")
    hi = max(closed, key=lambda m: m["total"]) if closed else None
    foreign = sum(t.ils for t in in_window if t.orig_currency != "ILS")
    n_cards = len({t.card for t in in_window})
    kpis = [{"label": "Avg monthly card spend", "value": r2(avg), "unit": "ILS",
             "detail": f"{len(closed)} closed statements, "
                       + ("both cards" if n_cards == 2 else "all cards" if n_cards > 2 else "one card")}]
    if hi:
        driver = hi["merchants"][0]
        kpis.append({"label": f"Highest month: {hi['label']}", "value": hi["total"], "unit": "ILS",
                     "detail": f"largest: {driver['name']} {ils(driver['ils'])}"})
    kpis.append({"label": "Card commitments", "value": r2(fixed), "unit": "ILS",
                 "detail": "standing orders + subscriptions + installments still running, per month"})
    if foreign:
        kpis.append({"label": "Foreign-currency spend", "value": r2(foreign), "unit": "ILS",
                     "detail": f"{len(closed)}-month total, EUR/USD/GBP purchases"})
    if open_:
        o = open_[-1]
        stmt = date.fromisoformat(o["statement"])
        cur = [t for t in txns if t.cycle == "current"]
        gone = sum(t.ils for t in cur if t.debit != stmt)
        kpis.append({"label": f"Current cycle so far ({o['label']})", "value": o["total"], "unit": "ILS",
                     "detail": f"{ils(o['total'] - gone)} due {stmt:%d/%m/%Y} + {ils(gone)} already debited one by one; "
                               f"{o['n']} charges, partial month"})

    window = f"{closed[0]['label'].split()[0]}–{closed[-1]['label']}" if closed else ""
    return {"window": window, "closed_months": len(closed), "kpis": kpis, "top_merchants": top_merchants,
            "categories": cat_rows, "recurring": recurring, "flags": flags}


def _cards(ts) -> str:
    return "/".join(sorted({t.card for t in ts}))


def _recurring(txns, in_window, keys, n) -> list[dict]:
    out: list[dict] = []
    taken: set[str] = set()
    by_name: dict[str, list[Txn]] = defaultdict(list)
    for t in txns:
        by_name[t.name].append(t)

    def months_present(ts):
        return len({spend_month(t.statement) for t in ts if spend_month(t.statement) in keys})

    def win_total(ts):
        return sum(t.ils for t in ts if spend_month(t.statement) in keys)

    # installments: one plan = (card, merchant, payment count, purchase date). The
    # amount is not in the key: payment 1 can differ from the rest by an agora. Only plans still running count as commitments:
    # payments left and a payment in the newest statement. Finished plans stay
    # in budget.lumpy_monthly.installments for the months they were paid.
    newest = max(t.statement for t in txns)
    newest_closed = max((t.statement for t in txns if t.cycle == "previous"), default=newest)
    inst: dict[tuple, list[Txn]] = defaultdict(list)
    for t in txns:
        if t.installment:
            inst[(t.card, t.name, t.payments, t.event)].append(t)
    for (card, name, pt, ev), ts in inst.items():
        last = max(ts, key=lambda t: (t.statement, t.payment_no))
        left = pt - last.payment_no
        taken.add(name)
        if left <= 0 or last.statement < newest_closed:
            continue
        out.append({"name": name, "category": last.category, "kind": "installment",
                    "monthly_avg": r2(last.ils), "months_present": months_present(ts), "last_amount": r2(last.ils),
                    "card": card, "note": f"payment {last.payment_no}/{pt}; {left} left ≈ {ils(left * last.ils)}"})

    sub_rx = re.compile(config.SUBSCRIPTION_MERCHANTS, re.I)
    for name, ts in by_name.items():
        if name in taken:
            continue
        amounts = sorted({round(t.ils, 2) for t in ts})
        if any(t.standing_order for t in ts):
            kind = "standing_order"
        elif sub_rx.search(name) and months_present(ts) >= 2:
            kind = "subscription"
        else:
            continue
        last = max(ts, key=lambda t: (t.statement, t.event))
        pos = [a for a in amounts if a > 0]
        mp = months_present(ts)
        if len(pos) <= 1 or pos[-1] - pos[0] <= 0.05 * pos[-1]:
            note = "same amount each time"
        else:
            note = f"amount varies {ils(pos[0])}–{ils(pos[-1])}"
        if mp < len(keys):
            note += f"; seen in {mp} of {len(keys)} closed months" + (" (bi-monthly?)" if kind == "standing_order" else "")
        if any(t.ils < 0 for t in ts):
            note += "; includes a refund"
        out.append({"name": name, "category": last.category, "kind": kind,
                    "monthly_avg": r2(win_total(ts) / n), "months_present": months_present(ts),
                    "last_amount": r2(last.ils), "card": _cards(ts), "note": note})
        taken.add(name)

    habits = []
    for name, ts in by_name.items():
        if name in taken:
            continue
        w = [t for t in ts if spend_month(t.statement) in keys]
        if months_present(w) == len(keys) and len(w) >= len(keys) and win_total(w) / n >= HABIT_MIN_MONTHLY:
            habits.append({"name": name, "category": w[0].category, "kind": "habit",
                           "monthly_avg": r2(win_total(w) / n), "months_present": months_present(w),
                           "last_amount": r2(max(w, key=lambda t: t.event).ils), "card": _cards(w),
                           "note": f"{len(w)} charges, avg {ils(win_total(w) / len(w))} each"})
    habits.sort(key=lambda h: -h["monthly_avg"])
    kind_order = {"standing_order": 0, "subscription": 1, "installment": 2}
    out.sort(key=lambda r: (kind_order[r["kind"]], -r["monthly_avg"]))
    return out + habits[:12]


def _flags(months, closed, open_, txns, in_window, avg, upcoming, recurring) -> list[dict]:
    # Every flag covers the closed window (the same base as the tables and budget),
    # except the two that are about the open cycle by design: the upcoming-debit
    # check and a recurring charge's latest amount, which says its date.
    flags: list[dict] = []
    keys = [m["key"] for m in closed]

    # 1b. a recurring charge that jumped
    by_name: dict[str, list[Txn]] = defaultdict(list)
    for t in txns:
        by_name[t.name].append(t)
    for r in recurring:
        if r["kind"] not in ("standing_order", "subscription"):
            continue
        ts = sorted(by_name[r["name"]], key=lambda t: (t.statement, t.event))
        if len(ts) < 2:
            continue
        last, prev = ts[-1], max(t.ils for t in ts[:-1])
        if last.ils >= JUMP * prev and last.ils - prev >= JUMP_MIN:
            where = " (current cycle)" if last.cycle == "current" else ""
            flags.append({"severity": "medium", "title": f"{r['name']} jumped to {ils(last.ils)}{where}",
                          "detail": f"Latest charge {ils(last.ils)} ({last.event:%d/%m}, {r['kind'].replace('_', ' ')}) vs at most "
                                    f"{ils(prev)} before. A catch-up bill, a tariff change, or a usage spike — worth a look.",
                          "ils": r2(last.ils - prev)})

    # 2. Bit transfers on the card
    bit = [t for t in in_window if t.category == "Bit transfers"]
    if bit:
        flags.append({"severity": "medium", "title": "Bit transfers charged to the credit card",
                      "detail": f"{ils(sum(t.ils for t in bit))} in {len(bit)} transfer(s) (" +
                                ", ".join(f"{ils(t.ils)} on {t.event:%d/%m}" for t in bit) +
                                "). Money sent to people, not purchases — worth knowing what they were for.",
                      "ils": r2(sum(t.ils for t in bit))})

    # 3. the upcoming debit vs what the bank snapshot reports
    for o in open_:
        stmt = date.fromisoformat(o["statement"])
        for card, up in upcoming.items():
            same_day = [t for t in txns if t.card == card and t.cycle == "current" and t.debit == stmt
                        and t.debit_currency == "ILS"]
            due = sum(t.ils for t in same_day)
            if same_day and abs(due - up["amount"]) > 1:
                extra = sum(t.ils for t in same_day if t.src == "I")
                flags.append({"severity": "medium", "title": f"•{card}'s {stmt:%d/%m} debit differs from the bank snapshot",
                              "detail": f"{ils(due)} is due on {stmt:%d/%m/%Y} by these transactions (of which {ils(extra)} online), "
                                        f"the bank snapshot says {ils(up['amount'])}. Charges added since the bank scrape, or "
                                        "the bank API changed — re-run /scrape-hapoalim and compare again.",
                              "ils": r2(due - up["amount"])})

    # 4. online charges debited one by one during the month
    # by debit date, not src: in the open cycle the bank files them as national rows.
    # A refund filed with its original charge (load.pair_refunds) has a debit date
    # in a later statement on purpose: not one of these.
    indiv = [t for t in in_window if t.debit != t.statement and t.debit_currency == "ILS"
             and "refund" not in t.flags]
    if indiv:
        on = ", ".join(f"•{c}" for c in sorted({t.card for t in indiv}))
        flags.append({"severity": "info", "title": "Online charges leave the account outside the monthly card debit",
                      "detail": f"{ils(sum(t.ils for t in indiv) / len(keys))}/mo of shekel online charges (subscriptions, "
                                f"apps, delivery…) on {on} are debited individually within days of purchase, not on the "
                                "statement date.",
                      "ils": r2(sum(t.ils for t in indiv) / len(keys))})

    # 5. frequent micro-charges at one online merchant
    per: dict[tuple, list[Txn]] = defaultdict(list)
    for t in in_window:
        if t.src == "I" and t.category in MICRO_CATEGORIES:
            per[(t.name, spend_month(t.statement))].append(t)
    hot: dict[str, list[Txn]] = defaultdict(list)
    for (name, _), ts in per.items():
        if len(ts) >= MICRO_CHARGES:
            hot[name].extend(ts)
    for name, _ in hot.items():
        all_ts = [t for t in in_window if t.name == name]
        flags.append({"severity": "medium", "title": f"Frequent small charges: {name}",
                      "detail": f"{len(all_ts)} charges totalling {ils(sum(t.ils for t in all_ts))} in {len(keys)} months "
                                f"(up to {max(len(v) for (nm, _), v in per.items() if nm == name)} in one month). "
                                "Typical of in-app / in-game purchases.",
                      "ils": r2(sum(t.ils for t in all_ts))})

    # 6. large one-offs
    rec_names = {r["name"] for r in recurring if r["kind"] != "habit"}
    big = sorted((t for t in in_window if t.ils >= LARGE_ONE_OFF and t.name not in rec_names
                  and t.category != "Bit transfers" and "refunded" not in t.flags), key=lambda t: -t.ils)
    if big:
        flags.append({"severity": "info", "title": f"Large single charges (≥ {ils(LARGE_ONE_OFF)}, incl. travel)",
                      "detail": "; ".join(f"{t.name} {ils(t.ils)} ({t.event:%d/%m})" for t in big[:8]) + ".",
                      "ils": r2(sum(t.ils for t in big))})

    # 7. month spike
    if len(closed) >= 2:
        for m in closed:
            others = mean(x["total"] for x in closed if x is not m)
            if m["total"] > SPIKE * others:
                drivers = ", ".join(f"{x['name']} {ils(x['ils'])}" for x in m["merchants"][:3])
                flags.append({"severity": "info", "title": f"{m['label']} was a heavy month",
                              "detail": f"{ils(m['total'])} vs {ils(others)} average for the other months. Biggest: {drivers}.",
                              "ils": r2(m["total"] - others)})

    # 8. same-day duplicates
    seen: dict[tuple, int] = defaultdict(int)
    for t in in_window:
        if t.ils >= 20 and not t.installment:
            seen[(t.card, t.name, t.event, round(t.ils, 2))] += 1
    dups = [(k, c) for k, c in seen.items() if c > 1]
    if dups:
        flags.append({"severity": "info", "title": "Same merchant, same amount, same day",
                      "detail": "; ".join(f"{k[1]} {ils(k[3])} ×{c} on {k[2]:%d/%m} (•{k[0]})" for k, c in dups) +
                                ". Usually separate purchases — check if any is a double charge.",
                      "ils": r2(sum(k[3] * (c - 1) for k, c in dups))})

    # 9. charges settled in foreign currency
    fx = [t for t in in_window if t.debit_currency != "ILS"]
    if fx:
        flags.append({"severity": "info", "title": "Charges settled in EUR/USD",
                      "detail": f"{len(fx)} charges ≈ {ils(sum(t.ils for t in fx))} settled in "
                                f"{'/'.join(sorted({t.debit_currency for t in fx}))}, not shekels — they draw on the FX "
                                "sub-accounts, not the ILS current account. Converted here at the bank's own rates.",
                      "ils": r2(sum(t.ils for t in fx))})

    # 10. large refunds with no original charge in the snapshot (kept where booked)
    lone = [t for t in in_window if t.ils <= -500 and "refund" not in t.flags]
    if lone:
        flags.append({"severity": "info", "title": "Refunds without a matching charge",
                      "detail": "; ".join(f"{t.name} {ils(t.ils)} ({t.event:%d/%m})" for t in lone) +
                                ". Kept in the month the bank booked them; the original is older than the "
                                "snapshot or was partly refunded. They lower that month's total.",
                      "ils": r2(sum(t.ils for t in lone))})

    order = {"high": 0, "medium": 1, "info": 2}
    flags.sort(key=lambda f: (order[f["severity"]], -abs(f["ils"])))
    return flags


def build_budget(months: list[dict], txns: list[Txn]) -> dict:
    """The monthly card-spend figure, all-in, with its routine / lumpy split:
    what a monthly budget should plan for the cards."""
    closed = [m for m in months if not m["partial"]]
    keys = [m["key"] for m in closed]
    n = len(keys) or 1
    card = [t for t in txns if spend_month(t.statement) in keys]
    rec_names = {t.name for t in card if t.standing_order}

    def bucket(t: Txn) -> str:
        if t.category == "Bit transfers":
            return "bit_transfers"
        if t.category == "Travel":
            return "travel"
        if t.installment:
            return "installments"
        if t.ils >= LARGE_ONE_OFF and t.name not in rec_names:
            return "one_offs"
        return "routine"

    parts = {k: 0.0 for k in ("routine", "travel", "one_offs", "installments", "bit_transfers")}
    for t in card:
        parts[bucket(t)] += t.ils
    total = sum(parts.values())
    return {
        "window": f"{closed[0]['label']} – {closed[-1]['label']}" if closed else "",
        "months": len(keys),
        "card_monthly": r2(total / n),
        "routine_monthly": r2(parts["routine"] / n),
        "lumpy_monthly": {k: r2(v / n) for k, v in parts.items() if k != "routine"},
        "fx_settled_monthly": r2(sum(t.ils for t in card if t.debit_currency != "ILS") / n),
        "by_month": [{"key": m["key"], "label": m["label"],
                      "card": r2(sum(t.ils for t in card if spend_month(t.statement) == m["key"]))} for m in closed],
    }


def analyze(snap: dict, txns: list[Txn], fx: dict, fx_source: str, usd_ils: float, cards: list[dict],
            snapshot_file: str, upcoming: dict | None = None, usd_source: str = "") -> dict:
    # Refunds were paired on the full snapshot (load.pair_refunds); analysis keeps
    # only the newest WINDOW closed months + the open cycle. Lookback statements
    # exist so a refund can find its original; they are not analysed.
    closed_keys = sorted({spend_month(t.statement) for t in txns if t.cycle == "previous"})[-WINDOW:]
    open_keys = {spend_month(t.statement) for t in txns if t.cycle == "current"}
    keep = set(closed_keys) | open_keys
    txns = [t for t in txns if spend_month(t.statement) in keep]
    snap = {**snap, "statements": [s for s in snap["statements"]
                                   if spend_month(date.fromisoformat(s["stmt"])) in keep]}
    months = build_months(snap, txns)
    return {
        "schema": 1, "generated": snap["snapshot_time"], "snapshot_file": snapshot_file,
        "fx": {**fx, "source": fx_source}, "usd_ils": usd_ils, "usd_source": usd_source, "cards": cards, "months": months,
        "budget": build_budget(months, txns),
        "insights": build_insights(months, txns, upcoming or {}),
    }


def verify(out: dict) -> list[str]:
    """SCHEMA.md invariants. Returns a list of failures (empty = OK)."""
    errs = []
    close = lambda a, b: abs(a - b) <= 0.05 + 1e-9 * max(abs(a), abs(b))
    for m in out["months"]:
        tm = sum(x["ils"] for x in m["merchants"])
        tc = sum(x["ils"] for x in m["categories"])
        tb = sum(m["by_card"].values())
        for nm, v in (("merchants", tm), ("categories", tc), ("by_card", tb)):
            if not close(v, m["total"]):
                errs.append(f"{m['key']}: Σ {nm} {v:.2f} != total {m['total']:.2f}")
        for x in m["merchants"]:
            if not close(sum(x["by_card"].values()), x["ils"]):
                errs.append(f"{m['key']}: {x['name']} Σ by_card != ils")
        for r in m["reconciliation"]:
            if abs(r["diff"]) > 50:
                errs.append(f"{m['key']} •{r['card']}: reconciliation diff {r['diff']}")
    b = out.get("budget")
    if b:
        parts = b["routine_monthly"] + sum(b["lumpy_monthly"].values())
        if not close(parts, b["card_monthly"]) and abs(parts - b["card_monthly"]) > 0.05 * len(b["lumpy_monthly"]):
            errs.append(f"budget: routine + lumpy {parts:.2f} != card_monthly {b['card_monthly']:.2f}")
        closed_total = sum(m["total"] for m in out["months"] if not m["partial"])
        if abs(b["card_monthly"] * b["months"] - closed_total) > 0.05 * (b["months"] + 6):
            errs.append("budget: card_monthly × months != closed-month totals")
    k = out["insights"]["closed_months"]
    for sect in ("top_merchants", "categories"):
        for x in out["insights"][sect]:
            if len(x["monthly"]) != k:
                errs.append(f"insights.{sect} {x['name']}: {len(x['monthly'])} months != {k}")
    return errs
