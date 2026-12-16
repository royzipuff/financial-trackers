"""Render a `SecuritiesSnapshot` to Markdown (+ JSON sidecar).

Output: `output/mytrade/securities_snapshot_MMMYYYY.md`, one per month
(overwritten), with the canonical JSON beside it as
`securities_snapshot_MMMYYYY.json` so the exact scrape is preserved.

Every figure is shown in USD and NIS at **one** rate (`--rate`, else the Bank of
Israel rate; see `tools/fx.py`). The bank's own ₪ revaluation rate is printed in
the header for context only — it is never mixed into a figure.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .schema import SecuritiesSnapshot
from .totals import label_of, totals, usd_nis

_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
           "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
_MONTHS_TITLE = [m.title() for m in _MONTHS]


def _dmy(s: str) -> tuple[int, int, int]:
    m = re.search(r"(\d{2})[/.](\d{2})[/.](\d{4})", s or "")
    if not m:
        raise ValueError(f"snapshot date {s!r} is not DD/MM/YYYY")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def output_stem(snap: SecuritiesSnapshot) -> str:
    _, month, year = _dmy(snap.snapshot_date)
    return f"securities_snapshot_{_MONTHS[month - 1]}{year}"


def masked_account(account_id: str) -> str:
    """Only the last 3 digits of the account number ever appear in a report."""
    digits = re.sub(r"\D", "", account_id or "")
    return f"••{digits[-3:]}" if digits else "—"


def _usd(x: float) -> str:
    return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def _units(x: float) -> str:
    s = f"{x:,.4f}".rstrip("0").rstrip(".")
    return s or "0"


def _nis(x: float) -> str:
    return f"-₪{-x:,.2f}" if x < 0 else f"₪{x:,.2f}"


def _native(x: float, currency: str) -> str:
    if currency == "ILS":
        return _nis(x)
    if currency == "USD":
        return _usd(x)
    return f"{x:,.2f} {currency}"


def render_markdown(snap: SecuritiesSnapshot, rate: float, rate_source: str = "--rate") -> str:
    day, month, year = _dmy(snap.snapshot_date)
    t = totals(snap, rate)

    out: list[str] = [
        f"# Poalim MyTrade — Securities Snapshot ({_MONTHS_TITLE[month - 1]} {day}, {year})",
        "",
        f"> Live scrape of the logged-in Poalim MyTrade site (Bank Hapoalim securities account "
        f"{masked_account(snap.account_id)}). Every figure in USD and NIS at USD/NIS {rate:g} "
        f"(source: {rate_source}).",
        ">",
        f"> Data accuracy: {snap.snapshot_time}."
        + (f" The bank's own ₪ revaluation on USD rows is {t.bank_rate:.4f} — context only, not used below."
           if t.bank_rate else ""),
        "",
        "## Holdings",
        "",
        "| Symbol | Security | Security no. | Currency | Units | Price | Value USD | Value NIS | Unrealized |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for h in sorted(snap.holdings, key=lambda h: -abs(usd_nis(h, rate)[1])):
        vu, vn = usd_nis(h, rate)
        price = f"{h.last_rate:,.2f} ag." if h.currency == "ILS" else _native(h.last_rate, h.currency)
        out.append(
            f"| {label_of(h)} | {h.name or h.name_he} | {h.security_number} | {h.currency} | "
            f"{_units(h.quantity)} | {price} | {_usd(vu)} | {_nis(vn)} | "
            f"{_native(h.unrealized, h.currency)} ({h.unrealized_pct:+.2f}%) |"
        )

    out += [
        "",
        "## Totals",
        "",
        "| Currency | Native value |",
        "|---|---:|",
    ]
    for currency, value in t.by_currency.items():
        out.append(f"| {currency} | {_native(value, currency)} |")
    out += [
        "",
        f"**All positions: {_usd(t.usd)} · {_nis(t.nis)}** (at USD/NIS {rate:g}).",
        "",
        "> ILS securities are priced in agorot (1/100 ₪): the Price column shows agorot, "
        "the values are in shekels.",
        "",
        "## Cash shown in this view (cross-check only)",
        "",
        "| Currency | Balance |",
        "|---|---:|",
    ]
    for c in snap.cash:
        out.append(f"| {c.currency} | {_native(c.balance, c.currency)} |")
    out += [
        "",
        "> This is the **same** current account `/scrape-hapoalim` reads. It is not part of "
        "the totals above; use it only to confirm the bank snapshot from the same session.",
        "",
    ]
    return "\n".join(out)


def write_snapshot(snap: SecuritiesSnapshot, raw: dict, out_dir: Path, rate: float,
                   rate_source: str = "--rate") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = output_stem(snap)
    md = out_dir / f"{stem}.md"
    md.write_text(render_markdown(snap, rate, rate_source), encoding="utf-8")
    sidecar = dict(raw)
    t = totals(snap, rate)
    sidecar["totals"] = {
        "rate": rate,
        "rate_source": rate_source,
        "by_currency": t.by_currency,
        "usd": t.usd,
        "nis": t.nis,
        "bank_rate": round(t.bank_rate, 4) if t.bank_rate else None,
    }
    (out_dir / f"{stem}.json").write_text(
        json.dumps(sidecar, ensure_ascii=False, indent=2), encoding="utf-8")
    return md
