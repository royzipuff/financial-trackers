"""Canonical data model for an Excellence portfolio snapshot.

This is the contract between the two halves of the library: the Chrome-MCP
extractor emits JSON matching `PortfolioSnapshot.to_json()`, and the xlsx
writer consumes `PortfolioSnapshot.from_json()`.

The field order of `Holding.COLUMNS` is authoritative — it *is* the A-Q column
order of the native "portfolio status" export, so do not reorder it.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


# (canonical field name, export header text). Order == export columns A..Q.
HOLDING_COLUMNS: list[tuple[str, str]] = [
    ("security_name", "Security Name"),
    ("security_number", "Security Number"),
    ("last_rate", "Last Rate"),
    ("quantity", "Online NV"),
    ("value_ils", "Current value ILS"),
    ("value", "Current value"),
    ("change_pct", "Change %"),
    ("daily_change", "Daily change"),
    ("cost_price", "Cost Price"),
    ("cost_change_pct", "Cost Change %"),
    ("cost_change", "Cost change"),
    ("cost_change_ils", "Cost change ILS"),
    ("holding_ratio", "Holding ratio"),
    ("short", "Short position"),
    ("ai_recommendation", "AI Recommendation"),
    ("ai_rating", "AI Rating"),
    ("comment", "Comment"),
]

HOLDING_FIELDS: list[str] = [name for name, _ in HOLDING_COLUMNS]
HOLDING_HEADERS: list[str] = [header for _, header in HOLDING_COLUMNS]


@dataclass
class Holding:
    """One security row in the Portfolio sheet."""

    security_name: str
    security_number: str
    last_rate: float
    quantity: float
    value_ils: float
    value: float
    change_pct: float
    daily_change: float
    cost_price: float
    cost_change_pct: float
    cost_change: float
    cost_change_ils: float
    holding_ratio: float
    short: float = 0
    ai_recommendation: str = ""
    ai_rating: str = "-"
    comment: str = "-"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Holding":
        return cls(**{k: d.get(k) for k in HOLDING_FIELDS})

    def as_row(self) -> list[Any]:
        """Return values in export column order (A..Q)."""
        return [getattr(self, name) for name in HOLDING_FIELDS]


@dataclass
class CashBalance:
    """A cash / balance line. Has no native home in the export — it is written
    to a separate `Cash` sheet and preserved in the JSON sidecar."""

    currency: str
    balance: float
    label: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CashBalance":
        return cls(
            currency=d.get("currency", ""),
            balance=d.get("balance", 0.0),
            label=d.get("label", ""),
        )


@dataclass
class PortfolioSnapshot:
    account_number: str
    generation_date: str
    accuracy_date: str
    holdings: list[Holding] = field(default_factory=list)
    cash: list[CashBalance] = field(default_factory=list)

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> "PortfolioSnapshot":
        return cls(
            account_number=d.get("account_number", ""),
            generation_date=d.get("generation_date", ""),
            accuracy_date=d.get("accuracy_date", ""),
            holdings=[Holding.from_dict(h) for h in d.get("holdings", [])],
            cash=[CashBalance.from_dict(c) for c in d.get("cash", [])],
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "account_number": self.account_number,
            "generation_date": self.generation_date,
            "accuracy_date": self.accuracy_date,
            "holdings": [asdict(h) for h in self.holdings],
            "cash": [asdict(c) for c in self.cash],
        }
