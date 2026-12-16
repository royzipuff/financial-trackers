"""Checks on a MyTrade snapshot, and its totals.

Every position in the account is listed; an unfamiliar security never fails the
build. What does fail it is a snapshot that cannot be right: no positions, a row
whose units × price is not its value (the API's shape changed), or an ILS row
whose value is not its ₪ value.
"""

from __future__ import annotations

from dataclasses import dataclass

from .schema import Holding, SecuritiesSnapshot


class ValidationError(Exception):
    pass


def label_of(h: Holding) -> str:
    return h.symbol or h.security_number


def price_divisor(h: Holding) -> int:
    """ILS securities are priced in agorot (1/100 ₪); others in their own currency."""
    return 100 if h.currency == "ILS" else 1


def validate(snap: SecuritiesSnapshot) -> list[str]:
    """Raise on anything that would make the totals wrong; return soft warnings."""
    if not snap.holdings:
        raise ValidationError("snapshot contains no holdings — refusing to write")
    warnings: list[str] = []
    for h in snap.holdings:
        if not h.currency:
            raise ValidationError(f"{label_of(h)}: no currency")
        implied = h.quantity * h.last_rate / price_divisor(h)
        if h.value and abs(implied / h.value - 1) > 0.005:
            raise ValidationError(
                f"{label_of(h)}: units × price = {implied:,.2f} but value = {h.value:,.2f} "
                "— the API shape may have changed (see SELECTORS.md)"
            )
        if h.currency == "ILS" and abs(h.value - h.value_ils) > 0.01:
            raise ValidationError(f"{label_of(h)}: ILS row with value != value_ils")
        if h.lien or h.loan:
            warnings.append(f"{label_of(h)}: lien/loan present ({h.lien}/{h.loan})")
    rates = {round(h.value_ils / h.value, 3) for h in snap.holdings
             if h.currency == "USD" and h.value}
    if len(rates) > 1:
        warnings.append(f"bank ₪ revaluation is not a single rate: {sorted(rates)}")
    return warnings


def usd_nis(h: Holding, rate: float) -> tuple[float, float]:
    """(USD, NIS) for one position, at ONE rate: USD rows are native dollars, ILS rows
    native shekels; any other currency uses the bank's own ₪ value, ÷ rate for USD."""
    if h.currency == "USD":
        return h.value, h.value * rate
    if h.currency == "ILS":
        return h.value / rate, h.value
    return h.value_ils / rate, h.value_ils


@dataclass
class Totals:
    by_currency: dict[str, float]  # native value per position currency
    usd: float                     # every position, in USD at the given rate
    nis: float                     # every position, in ₪ at the given rate
    bank_rate: float | None        # the bank's implied USD/ILS on USD rows (context only)


def totals(snap: SecuritiesSnapshot, rate: float) -> Totals:
    by_currency: dict[str, float] = {}
    usd = nis = 0.0
    for h in snap.holdings:
        by_currency[h.currency] = by_currency.get(h.currency, 0.0) + h.value
        u, n = usd_nis(h, rate)
        usd += u
        nis += n
    usd_rows = [h for h in snap.holdings if h.currency == "USD" and h.value]
    bank_rate = (sum(h.value_ils for h in usd_rows) / sum(h.value for h in usd_rows)
                 if usd_rows else None)
    return Totals({k: round(v, 2) for k, v in sorted(by_currency.items())},
                  round(usd, 2), round(nis, 2), bank_rate)
