"""Coerce raw extracted values into the canonical types the native export uses.

The Chrome-MCP extractor may return numbers as strings (DOM text), with thousands
separators, stray whitespace, or an empty string for a blank cell. This module
turns that into clean numbers/strings that match how the manual `.xlsx` stores
them — WITHOUT altering meaningful content (broker typos in names are preserved).
"""

from __future__ import annotations

import re
from typing import Any

from .schema import (
    Holding,
    CashBalance,
    PortfolioSnapshot,
    HOLDING_FIELDS,
)

# Fields that must stay strings even when they look numeric.
_STRING_FIELDS = {
    "security_name",
    "security_number",
    "ai_recommendation",
    "ai_rating",
    "comment",
}
# Fields the native file leaves as "-" when empty.
_DASH_WHEN_EMPTY = {"ai_rating", "comment"}


def to_number(value: Any) -> float | int | None:
    """Parse a broker-formatted number. Returns int when integral, else float."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        n = value
    else:
        s = str(value).strip()
        if s in ("", "-", "N/A"):
            return None
        # Strip thousands separators and any non-numeric trailing text (%, ₪, $).
        s = s.replace(",", "").replace("%", "").replace("₪", "").replace("$", "").strip()
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        if not m:
            return None
        n = float(m.group())
    # Collapse whole floats to int so 97.0 -> 97 (matches the native file).
    if isinstance(n, float) and n.is_integer():
        return int(n)
    return n


def _clean_string(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_holding(raw: dict[str, Any]) -> Holding:
    out: dict[str, Any] = {}
    for f in HOLDING_FIELDS:
        v = raw.get(f)
        if f in _STRING_FIELDS:
            s = _clean_string(v)
            if not s and f in _DASH_WHEN_EMPTY:
                s = "-"
            out[f] = s
        else:
            n = to_number(v)
            out[f] = 0 if n is None else n
    return Holding.from_dict(out)


def normalize_cash(raw: dict[str, Any]) -> CashBalance:
    bal = to_number(raw.get("balance"))
    return CashBalance(
        currency=_clean_string(raw.get("currency")),
        balance=0 if bal is None else bal,
        label=_clean_string(raw.get("label")),
    )


def normalize_snapshot(raw: dict[str, Any]) -> PortfolioSnapshot:
    return PortfolioSnapshot(
        account_number=_clean_string(raw.get("account_number")),
        generation_date=_clean_string(raw.get("generation_date")),
        accuracy_date=_clean_string(raw.get("accuracy_date")),
        holdings=[normalize_holding(h) for h in raw.get("holdings", [])],
        cash=[normalize_cash(c) for c in raw.get("cash", [])],
    )
