"""Canonical data model for a Poalim MyTrade securities snapshot.

The contract between the two halves: `extraction/extract.js` emits JSON matching
`SecuritiesSnapshot.from_json()`; the writer consumes it.

Scope is **positions only**: every security held in the Bank Hapoalim
securities account. The view also shows the current-account cash — that is the
same account `/scrape-hapoalim` reads, so it is carried here for cross-checking
only and never added to the totals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _num(v: Any) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace(",", "").replace("₪", "").replace("$", "").strip())


@dataclass
class Holding:
    security_number: str
    symbol: str
    name: str
    currency: str            # position currency: ILS, USD, …
    quantity: float
    last_rate: float         # ILS securities: agorot; others: their own currency
    value: float             # native currency
    value_ils: float         # bank's own ₪ revaluation
    cost_price: float = 0.0
    unrealized: float = 0.0  # native currency
    unrealized_pct: float = 0.0
    name_he: str = ""
    item_type: str = ""
    lien: float = 0.0
    loan: float = 0.0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Holding":
        return cls(
            security_number=str(d.get("security_number", "")),
            symbol=str(d.get("symbol") or ""),
            name=str(d.get("name") or ""),
            currency=str(d.get("currency") or "").upper(),
            quantity=_num(d.get("quantity")),
            last_rate=_num(d.get("last_rate")),
            value=_num(d.get("value")),
            value_ils=_num(d.get("value_ils")),
            cost_price=_num(d.get("cost_price")),
            unrealized=_num(d.get("unrealized")),
            unrealized_pct=_num(d.get("unrealized_pct")),
            name_he=str(d.get("name_he") or ""),
            item_type=str(d.get("item_type") or ""),
            lien=_num(d.get("lien")),
            loan=_num(d.get("loan")),
        )


@dataclass
class CashLine:
    currency: str
    balance: float


@dataclass
class SecuritiesSnapshot:
    account_id: str
    snapshot_date: str       # DD/MM/YYYY
    snapshot_time: str
    holdings: list[Holding] = field(default_factory=list)
    cash: list[CashLine] = field(default_factory=list)
    source: str = "Poalim MyTrade"

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> "SecuritiesSnapshot":
        return cls(
            account_id=str(d.get("account_id", "")),
            snapshot_date=str(d.get("snapshot_date", "")),
            snapshot_time=str(d.get("snapshot_time", "")),
            holdings=[Holding.from_dict(h) for h in d.get("holdings", [])],
            cash=[CashLine(str(c.get("currency", "")), _num(c.get("balance")))
                  for c in d.get("cash", [])],
            source=str(d.get("source") or "Poalim MyTrade"),
        )
