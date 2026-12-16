"""Coerce a raw extracted snapshot into canonical types.

The Chrome-MCP extractor emits numbers as numbers, but values can also arrive as
formatted strings (`"12,345.00"`, `"₪1,000"`, `""`). This module strips currency
symbols / thousands separators and produces a clean `BankSnapshot`.
"""

from __future__ import annotations

from typing import Any

from .schema import Account, BankSnapshot, Card, ForeignBalance, Mortgage, MortgageLoan

_STRIP = str.maketrans("", "", "₪$,‏‎ ")


def to_number(v: Any) -> float:
    """Best-effort numeric coercion. Empty / dash / None → 0.0."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).translate(_STRIP).strip()
    if s in ("", "-", "N/A", "NA"):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _norm_foreign(d: dict[str, Any]) -> ForeignBalance:
    return ForeignBalance(
        currency=str(d.get("currency", "")).strip(),
        balance=to_number(d.get("balance")),
        balance_ils=to_number(d.get("balance_ils")),
    )


def _norm_account(d: dict[str, Any]) -> Account:
    return Account(
        account_id=str(d.get("account_id", "")).strip(),
        currency=str(d.get("currency", "ILS")).strip() or "ILS",
        current_balance=to_number(d.get("current_balance")),
        withdrawal_balance=to_number(d.get("withdrawal_balance")),
        credit_limit=to_number(d.get("credit_limit")),
        foreign_balances=[_norm_foreign(f) for f in d.get("foreign_balances", [])],
    )


def _norm_card(d: dict[str, Any]) -> Card:
    return Card(
        label=str(d.get("label", "")).strip(),
        upcoming_charge=to_number(d.get("upcoming_charge")),
        debit_date=str(d.get("debit_date", "")).strip(),
        currency=str(d.get("currency", "ILS")).strip() or "ILS",
        national_charge=to_number(d["national_charge"]) if "national_charge" in d else None,
        online_charge=to_number(d["online_charge"]) if "online_charge" in d else None,
    )


def _norm_mortgage(d: dict[str, Any] | None) -> Mortgage | None:
    if not d:
        return None
    loans = [
        MortgageLoan(
            balance=to_number(x.get("balance")),
            monthly_payment=to_number(x.get("monthly_payment")),
            interest_type=str(x.get("interest_type", "")).strip(),
            linkage=str(x.get("linkage", "")).strip(),
            rate=to_number(x["rate"]) if x.get("rate") is not None else None,
            end_date=str(x.get("end_date", "")).strip(),
        )
        for x in d.get("loans", [])
    ]
    return Mortgage(
        balance=to_number(d.get("balance")),
        payoff_balance=to_number(d.get("payoff_balance")),
        monthly_payment=to_number(d.get("monthly_payment")),
        arrears=to_number(d.get("arrears")),
        as_of=str(d.get("as_of", "")).strip(),
        loans=loans,
    )


def normalize_snapshot(raw: dict[str, Any]) -> BankSnapshot:
    return BankSnapshot(
        bank_name=str(raw.get("bank_name", "Bank Hapoalim")).strip() or "Bank Hapoalim",
        snapshot_date=str(raw.get("snapshot_date", "")).strip(),
        snapshot_time=str(raw.get("snapshot_time", "")).strip(),
        accounts=[_norm_account(a) for a in raw.get("accounts", [])],
        cards=[_norm_card(c) for c in raw.get("cards", [])],
        mortgage=_norm_mortgage(raw.get("mortgage")),
    )
