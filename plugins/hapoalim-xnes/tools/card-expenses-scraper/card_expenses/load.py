"""Read the extractor's compact snapshot into transactions with an ILS amount."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from fx import output_dir, project_root

from . import config
from .normalize import categorize, display_name

BANK_SNAPSHOTS = output_dir("bank")   # written by /scrape-hapoalim

RECONCILE_TOL = 50.0  # ₪ — the bank's statement total vs the sum of its own rows


class SnapshotError(RuntimeError):
    pass


def checksum(s: str) -> int:
    """Same 31-polynomial checksum the extractor prints; guards the slice join."""
    cs = 0
    for ch in s:
        cs = (cs * 31 + ord(ch)) % 4294967296
    return cs


@dataclass
class Txn:
    card: str
    cycle: str            # "previous" (closed statement) | "current" (open cycle)
    statement: date
    src: str              # "N" national | "I" international/online
    event: date
    debit: date           # when it leaves the account (statement date for national rows)
    raw_name: str
    bank_category: str
    amount: float         # in the debit currency
    debit_currency: str   # ILS | USD | EUR
    orig_amount: float
    orig_currency: str    # purchase currency ("ILS" when blank)
    kind: str             # "" regular | "הוראת קבע" | "תשלומים…"
    payment_no: int
    payments: int
    ils: float = 0.0
    name: str = ""
    category: str = ""
    flags: set = field(default_factory=set)

    @property
    def standing_order(self) -> bool:
        return self.kind == "הוראת קבע"

    @property
    def installment(self) -> bool:
        return self.payments > 0


def _d(s: str) -> date:
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def bank_fx_rates(path: Path | None = None) -> tuple[dict[str, float], str]:
    """ILS per unit for each FX currency, from the newest bank snapshot's own
    revaluation (balance_ils / balance). Same day, same bank, as the cards.

    No bank snapshot, or one with no foreign-currency account, gives no rates:
    fine when every charge settled in shekels; a charge settled in EUR/USD then
    stops the build and asks for /scrape-hapoalim or `--fx CCY=rate`."""
    if path is None:
        files = sorted(BANK_SNAPSHOTS.glob("bank_snapshot_*.json"),
                       key=lambda p: _snap_date(json.loads(p.read_text(encoding="utf-8"))))
        if not files:
            return {}, f"no bank snapshot in {_rel(BANK_SNAPSHOTS)}"
        path = files[-1]
    d = json.loads(path.read_text(encoding="utf-8"))
    rates = {}
    for acct in d.get("accounts", []):
        for fb in acct.get("foreign_balances", []):
            if fb.get("balance"):
                rates[fb["currency"]] = round(fb["balance_ils"] / fb["balance"], 4)
    return rates, f"{_rel(path)} (bank revaluation, {d.get('snapshot_date', '?')})"


def _rel(path: Path) -> str:
    root = project_root()
    path = path.resolve()
    return str(path.relative_to(root)) if path.is_relative_to(root) else str(path)


def _snap_date(d: dict) -> date:
    dd, mm, yy = d["snapshot_date"].split("/")
    return date(int(yy), int(mm), int(dd))


def load_snapshot(path: Path, fx: dict[str, float], expect_len: int | None = None,
                  expect_cksum: int | None = None) -> tuple[dict, list[Txn]]:
    text = path.read_text(encoding="utf-8")
    if text.endswith("\n"):
        text = text[:-1]
    if expect_len is not None and len(text) != expect_len:
        raise SnapshotError(f"length {len(text)} != expected {expect_len} — a slice is missing or doubled")
    if expect_cksum is not None and checksum(text) != expect_cksum:
        raise SnapshotError(f"checksum {checksum(text)} != expected {expect_cksum} — a slice was mangled")
    snap = json.loads(text)
    cols = snap["cols"]
    need = {"s", "src", "ev", "dd", "m", "cat", "amt", "oamt", "ocur", "type", "pn", "pt", "dcur"}
    if missing := need - set(cols):
        raise SnapshotError(f"snapshot is missing columns {sorted(missing)} — re-run the current extract.js")
    ix = {c: i for i, c in enumerate(cols)}
    stmts = snap["statements"]

    txns: list[Txn] = []
    unknown_ccy: set = set()
    for r in snap["rows"]:
        st = stmts[r[ix["s"]]]
        code = int(r[ix["dcur"]])
        dcur = config.CURRENCY_CODES.get(code)
        if dcur is None:
            unknown_ccy.add(f"code {code} ({snap.get('currency_codes', {}).get(str(code), '?')})")
            continue
        if dcur != "ILS" and dcur not in fx:
            unknown_ccy.add(dcur)
            continue
        amt = float(r[ix["amt"]])
        if amt == 0:
            continue  # zero-amount rows (a waived card fee) carry no spend
        t = Txn(
            card=st["card"], cycle=st["cycle"], statement=date.fromisoformat(st["stmt"]),
            src=r[ix["src"]], event=_d(r[ix["ev"]]),
            debit=_d(r[ix["dd"]]) if r[ix["dd"]] else date.fromisoformat(st["stmt"]),
            raw_name=r[ix["m"]], bank_category=r[ix["cat"]],
            amount=amt, debit_currency=dcur, orig_amount=float(r[ix["oamt"]] or amt),
            orig_currency=r[ix["ocur"]] or "ILS", kind=r[ix["type"]],
            payment_no=int(r[ix["pn"]] or 0), payments=int(r[ix["pt"]] or 0),
        )
        t.ils = round(amt if dcur == "ILS" else amt * fx[dcur], 2)
        t.name = display_name(t.raw_name)
        txns.append(t)
    if unknown_ccy:
        raise SnapshotError(f"no ILS rate for debit currency {sorted(unknown_ccy)} — run /scrape-hapoalim "
                            f"(its snapshot carries the bank's own rates), or pass --fx CCY=rate "
                            f"(or add the code to config.CURRENCY_CODES)")

    categorize(txns)
    _reconcile(snap, txns)
    pair_refunds(txns)
    return snap, txns


def pair_refunds(txns: list[Txn]) -> None:
    """File each refund in the month of the charge it reverses.

    A refund booked in a later statement (a cancelled booking, refunded two
    months on) would otherwise lower the later month and leave the original
    month inflated; once the window rolls past the original, the refund alone
    would understate spend. The extractor reads lookback statements so the
    original is usually present.

    Match: same card, same merchant, same debit currency, the refund's amount
    (or the sum of refunds booked on one day) equals one earlier charge to the
    agora. Matched refunds take the original's statement (`flags` gets
    "refund"); the original gets "refunded" when fully reversed. Unmatched
    refunds stay where the bank booked them.
    """
    from collections import defaultdict
    pos: dict[tuple, list[Txn]] = defaultdict(list)
    neg: dict[tuple, list[Txn]] = defaultdict(list)
    for t in txns:
        k = (t.card, t.name, t.debit_currency)
        (pos if t.amount > 0 else neg)[k].append(t)
    for k, refunds in neg.items():
        charges = sorted(pos.get(k, []), key=lambda t: t.event)
        by_day: dict = defaultdict(list)
        for r in refunds:
            by_day[r.event].append(r)
        for day, group in sorted(by_day.items()):
            # whole day's refunds first, then each refund on its own
            for subset in [group] + [[r] for r in group]:
                if any("refund" in r.flags for r in subset):
                    continue
                total = round(-sum(r.amount for r in subset), 2)
                orig = next((c for c in charges if "refunded" not in c.flags and c.event <= day
                             and abs(c.amount - total) < 0.005), None)
                if orig:
                    orig.flags.add("refunded")
                    for r in subset:
                        r.flags.add("refund")
                        r.statement = orig.statement
                        r.cycle = orig.cycle
                    break


def _reconcile(snap: dict, txns: list[Txn]) -> None:
    """Each statement's national rows must sum to the bank's own national total."""
    bad = [f"•{s['card']} {s['stmt']}: bank {s['national_total']:,.2f} vs rows {s['national_sum']:,.2f}"
           for s in snap["statements"] if abs(s["national_total"] - s["national_sum"]) > RECONCILE_TOL]
    if bad:
        raise SnapshotError("statement does not reconcile (missing rows / paging?): " + "; ".join(bad))


def card_labels(snap: dict) -> list[dict]:
    seen, out = set(), []
    for s in snap["statements"]:
        if s["card"] in seen:
            continue
        seen.add(s["card"])
        product = s["label"].rsplit(" •", 1)[0]
        out.append({"suffix": s["card"], "label": f"{config.CARD_LABELS.get(product, product)} •{s['card']}"})
    return out
