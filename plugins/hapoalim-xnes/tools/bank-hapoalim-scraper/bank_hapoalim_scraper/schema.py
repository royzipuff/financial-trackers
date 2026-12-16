"""Canonical data model for a Bank Hapoalim balance snapshot.

This is the contract between the two halves of the library: the Chrome-MCP
extractor emits JSON matching `BankSnapshot.to_json()`, and the Markdown writer
consumes `BankSnapshot.from_json()`.

Scope is balances/status only (no transactions):
  - ILS current-account balances (per account)
  - foreign-currency (מט"ח) sub-balances on each account
  - credit-card upcoming-charge summary as shown on the Hapoalim dashboard
  - the mortgage balance, per track
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class ForeignBalance:
    """A foreign-currency sub-balance held on an account.

    `balance_ils` is the bank's own revaluation of `balance` into ILS at the
    scrape-time cross-rate (from the FX response's `revaluatedCurrentBalance`
    table) — the accurate way to fold FX cash into a NIS total, especially for
    non-USD currencies we have no rate for otherwise.
    """

    currency: str
    balance: float
    balance_ils: float = 0.0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ForeignBalance":
        return cls(
            currency=d.get("currency", ""),
            balance=d.get("balance", 0.0),
            balance_ils=d.get("balance_ils", 0.0),
        )


@dataclass
class Account:
    """One bank account: ILS figures plus any foreign-currency sub-balances."""

    account_id: str
    currency: str = "ILS"
    current_balance: float = 0.0
    withdrawal_balance: float = 0.0
    credit_limit: float = 0.0
    foreign_balances: list[ForeignBalance] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Account":
        return cls(
            account_id=d.get("account_id", ""),
            currency=d.get("currency", "ILS"),
            current_balance=d.get("current_balance", 0.0),
            withdrawal_balance=d.get("withdrawal_balance", 0.0),
            credit_limit=d.get("credit_limit", 0.0),
            foreign_balances=[
                ForeignBalance.from_dict(f) for f in d.get("foreign_balances", [])
            ],
        )


@dataclass
class Card:
    """A credit-card upcoming-charge line from the Hapoalim dashboard summary."""

    label: str
    upcoming_charge: float = 0.0   # national + online; what leaves the ILS account
    debit_date: str = ""
    currency: str = "ILS"
    national_charge: float | None = None   # None on snapshots that carry the total only
    online_charge: float | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Card":
        return cls(
            label=d.get("label", ""),
            upcoming_charge=d.get("upcoming_charge", 0.0),
            debit_date=d.get("debit_date", ""),
            currency=d.get("currency", "ILS"),
            national_charge=d.get("national_charge"),
            online_charge=d.get("online_charge"),
        )


@dataclass
class MortgageLoan:
    """One track (מסלול) of the mortgage."""

    balance: float = 0.0            # the bank's revalued balance (principal + accrued)
    monthly_payment: float = 0.0
    interest_type: str = ""         # as the bank words it, e.g. פריים / קבועה
    linkage: str = ""
    rate: float | None = None       # current annual rate, %
    end_date: str = ""              # DD/MM/YYYY

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "MortgageLoan":
        return cls(
            balance=d.get("balance", 0.0),
            monthly_payment=d.get("monthly_payment", 0.0),
            interest_type=d.get("interest_type", ""),
            linkage=d.get("linkage", ""),
            rate=d.get("rate"),
            end_date=d.get("end_date", ""),
        )


@dataclass
class Mortgage:
    """Mortgage status. `balance` is the bank's revalued balance, summed over
    the tracks: the figure the portal's mortgage page shows."""

    balance: float = 0.0            # Σ of the tracks' revalued balances
    payoff_balance: float = 0.0     # the bank's full-repayment figure (יתרה לסילוק)
    monthly_payment: float = 0.0
    arrears: float = 0.0
    as_of: str = ""                 # the bank's validity date, DD/MM/YYYY
    loans: list[MortgageLoan] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Mortgage":
        return cls(
            balance=d.get("balance", 0.0),
            payoff_balance=d.get("payoff_balance", 0.0),
            monthly_payment=d.get("monthly_payment", 0.0),
            arrears=d.get("arrears", 0.0),
            as_of=d.get("as_of", ""),
            loans=[MortgageLoan.from_dict(x) for x in d.get("loans", [])],
        )


@dataclass
class BankSnapshot:
    bank_name: str = "Bank Hapoalim"
    snapshot_date: str = ""
    snapshot_time: str = ""
    accounts: list[Account] = field(default_factory=list)
    cards: list[Card] = field(default_factory=list)
    mortgage: Mortgage | None = None   # None when the scrape carried no mortgage

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> "BankSnapshot":
        return cls(
            bank_name=d.get("bank_name", "Bank Hapoalim"),
            snapshot_date=d.get("snapshot_date", ""),
            snapshot_time=d.get("snapshot_time", ""),
            accounts=[Account.from_dict(a) for a in d.get("accounts", [])],
            cards=[Card.from_dict(c) for c in d.get("cards", [])],
            mortgage=Mortgage.from_dict(d["mortgage"]) if d.get("mortgage") else None,
        )

    def to_json(self) -> dict[str, Any]:
        out = self._base_json()
        if self.mortgage is not None:
            out["mortgage"] = asdict(self.mortgage)
        return out

    def _base_json(self) -> dict[str, Any]:
        return {
            "bank_name": self.bank_name,
            "snapshot_date": self.snapshot_date,
            "snapshot_time": self.snapshot_time,
            "accounts": [asdict(a) for a in self.accounts],
            "cards": [asdict(c) for c in self.cards],
        }
