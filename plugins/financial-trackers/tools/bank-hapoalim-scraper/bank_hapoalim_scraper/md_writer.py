"""Render a canonical `BankSnapshot` to a human-readable Markdown snapshot.

Output lands in `output/bank/` as `bank_snapshot_MMMYYYY.md` (one per
month, overwritten), with the canonical JSON kept beside it as a sidecar
(`bank_snapshot_MMMYYYY.json`) so the exact scrape is preserved.

Native amounts first, then a USD column at the USD/NIS rate passed in (by the
CLI: `--rate`, else the Bank of Israel representative rate), stated in the
header with its source. The rate is a render-time input — it drifts, so it is
never baked into the data, only into the rendered view.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .schema import BankSnapshot

_MONTHS = [
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
]
_MONTHS_TITLE = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def _parse_date(s: str) -> tuple[int, int, int]:
    """Parse DD/MM/YYYY (or DD.MM.YYYY) → (day, month, year)."""
    m = re.search(r"(\d{2})[/.](\d{2})[/.](\d{4})", s or "")
    if not m:
        raise ValueError(
            f"snapshot date '{s}' is not DD/MM/YYYY — cannot name or date the file."
        )
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def output_filename(snapshot: BankSnapshot) -> str:
    """`bank_snapshot_MMMYYYY.md`: one file per month, overwritten."""
    _, month, year = _parse_date(snapshot.snapshot_date)
    return f"bank_snapshot_{_MONTHS[month - 1]}{year}.md"


def _human_date(snapshot_date: str) -> str:
    day, month, year = _parse_date(snapshot_date)
    return f"{_MONTHS_TITLE[month - 1]} {day}, {year}"


def _nis(x: float) -> str:
    return f"₪{x:,.2f}"


def _usd(x: float) -> str:
    return f"${x:,.2f}"


def _nis_usd(x: float, rate: float) -> str:
    return f"{_nis(x)} / {_usd(x / rate)}"


def render_markdown(snapshot: BankSnapshot, rate: float, rate_source: str = "") -> str:
    lines: list[str] = []
    lines.append(f"# {snapshot.bank_name} — Balance Snapshot ({_human_date(snapshot.snapshot_date)})")
    lines.append("")
    lines.append(
        f"> Live scrape of the logged-in {snapshot.bank_name} portal. "
        f"Native currencies shown; USD column at USD/NIS {rate:g}"
        + (f" ({rate_source})." if rate_source else ".")
    )
    if snapshot.snapshot_time:
        lines.append(f">")
        lines.append(f"> Data accuracy: {snapshot.snapshot_time}.")
    lines.append("")

    # ── Accounts (ILS) ────────────────────────────────────────────────────
    lines.append("## Accounts (ILS)")
    lines.append("")
    lines.append("| Account | Current Balance | Withdrawable | Credit Limit |")
    lines.append("|---|---:|---:|---:|")
    total_ils = 0.0
    for a in snapshot.accounts:
        total_ils += a.current_balance
        lines.append(
            f"| {a.account_id} | {_nis_usd(a.current_balance, rate)} | "
            f"{_nis(a.withdrawal_balance)} | {_nis(a.credit_limit)} |"
        )
    lines.append("")

    # ── Foreign Currency ──────────────────────────────────────────────────
    lines.append("## Foreign Currency")
    lines.append("")
    fx_ils_total = 0.0
    fx_rows: list[str] = []
    for a in snapshot.accounts:
        for f in a.foreign_balances:
            fx_ils_total += f.balance_ils
            fx_rows.append(
                f"| {a.account_id} | {f.currency} | {f.balance:,.2f} | {_nis(f.balance_ils)} |"
            )
    if fx_rows:
        lines.append("| Account | Currency | Balance | ≈ ILS |")
        lines.append("|---|---|---:|---:|")
        lines.extend(fx_rows)
        lines.append("")
        lines.append(
            "> FX balances are revalued to ILS at the bank's own scrape-time "
            "cross-rate (from the FX response), not the header USD/NIS rate."
        )
    else:
        lines.append("_No foreign-currency balances._")
    lines.append("")

    # ── Cards ─────────────────────────────────────────────────────────────
    lines.append("## Cards (upcoming charges)")
    lines.append("")
    card_total = 0.0
    if snapshot.cards:
        lines.append("| Card | Upcoming Charge | of which national | of which online | Debit Date |")
        lines.append("|---|---:|---:|---:|---|")
        split = lambda v: _nis(v) if v is not None else "—"
        for c in snapshot.cards:
            card_total += c.upcoming_charge
            lines.append(
                f"| {c.label} | {_nis(c.upcoming_charge)} | {split(c.national_charge)} | "
                f"{split(c.online_charge)} | {c.debit_date or '—'} |"
            )
        lines.append("")
        lines.append(
            "> Upcoming = national + online charges billed in shekels and not yet debited. "
            "Online charges on some cards settle on the statement date on top of the "
            "national total; foreign-currency charges settle from the FX sub-accounts and "
            "are excluded."
        )
    else:
        lines.append("_No card summary captured._")
    lines.append("")

    # ── Mortgage (only when the scrape carried one) ───────────────────────
    mg = snapshot.mortgage
    if mg is not None:
        lines.append("## Mortgage")
        lines.append("")
        lines.append("| Track | Balance | Monthly payment | Rate | Ends |")
        lines.append("|---|---:|---:|---:|---|")
        for ln in mg.loans:
            name = " · ".join(x for x in (ln.interest_type, ln.linkage) if x) or "—"
            rate_s = f"{ln.rate:.2f}%" if ln.rate is not None else "—"
            lines.append(
                f"| {name} | {_nis_usd(ln.balance, rate)} | {_nis(ln.monthly_payment)} | "
                f"{rate_s} | {ln.end_date or '—'} |"
            )
        lines.append(
            f"| **Total** | **{_nis_usd(mg.balance, rate)}** | "
            f"**{_nis(mg.monthly_payment)}** | | |"
        )
        lines.append("")
        lines.append(
            f"> Balance as the bank states it{' for ' + mg.as_of if mg.as_of else ''} "
            f"(principal plus interest accrued since the last payment). Full-repayment "
            f"figure: {_nis_usd(mg.payoff_balance, rate)}. Arrears: {_nis(mg.arrears)}."
        )
        lines.append("")

    # ── Bottom Line ───────────────────────────────────────────────────────
    lines.append("## Bottom Line")
    lines.append("")
    total_bank = total_ils + fx_ils_total
    lines.append("| Metric | Value |")
    lines.append("|---|---:|")
    lines.append(f"| Total ILS cash (current accounts) | {_nis_usd(total_ils, rate)} |")
    lines.append(f"| Total FX cash (ILS-equiv) | {_nis_usd(fx_ils_total, rate)} |")
    lines.append(f"| **Total bank cash (ILS + FX)** | **{_nis_usd(total_bank, rate)}** |")
    lines.append(f"| Total upcoming card charges | {_nis_usd(card_total, rate)} |")
    if mg is not None:
        lines.append(f"| Mortgage balance (liability) | {_nis_usd(mg.balance, rate)} |")
    lines.append("")
    lines.append(
        "> **Total bank cash** = ILS current accounts + FX balances at the bank's own "
        "revaluation."
        + (" The mortgage is a liability, not part of bank cash." if mg is not None else "")
    )
    lines.append("")

    return "\n".join(lines)


def write_markdown(
    snapshot: BankSnapshot,
    out_dir: str | Path,
    rate: float,
    rate_source: str = "",
) -> Path:
    """Write the Markdown snapshot and its JSON sidecar. Returns the .md path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / output_filename(snapshot)
    md_path.write_text(render_markdown(snapshot, rate, rate_source), encoding="utf-8")

    json_path = md_path.with_suffix(".json")
    json_path.write_text(
        json.dumps(snapshot.to_json(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return md_path
