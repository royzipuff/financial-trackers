"""Offline correctness gate for the Bank Hapoalim snapshot writer.

Markdown output is deterministic text, so the gate is a JSON-fixture → golden
Markdown round-trip (no live site, no binary diff). Regenerate the golden with:

    python3 -c "import json; from bank_hapoalim_scraper.normalize import \
normalize_snapshot; from bank_hapoalim_scraper.md_writer import render_markdown; \
open('tests/fixtures/snapshot_example.md','w').write(render_markdown( \
normalize_snapshot(json.load(open('tests/fixtures/snapshot_example.json'))), 3.5, 'test rate'))"
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bank_hapoalim_scraper.md_writer import (
    output_filename,
    render_markdown,
    write_markdown,
)
from bank_hapoalim_scraper.normalize import normalize_snapshot, to_number
from bank_hapoalim_scraper.schema import BankSnapshot

HERE = Path(__file__).resolve().parent
FIXTURE_JSON = HERE / "fixtures" / "snapshot_example.json"
FIXTURE_MD = HERE / "fixtures" / "snapshot_example.md"
RATE = 3.5
SOURCE = "test rate"


@pytest.fixture
def raw() -> dict:
    return json.loads(FIXTURE_JSON.read_text(encoding="utf-8"))


@pytest.fixture
def snapshot(raw) -> BankSnapshot:
    return normalize_snapshot(raw)


def test_filename_matches_convention(snapshot):
    assert output_filename(snapshot) == "bank_snapshot_MAR2026.md"


def test_render_matches_golden(snapshot):
    assert render_markdown(snapshot, RATE, SOURCE) == FIXTURE_MD.read_text(encoding="utf-8")


def test_schema_round_trip(raw):
    snap = BankSnapshot.from_json(raw)
    again = BankSnapshot.from_json(snap.to_json())
    assert snap.to_json() == again.to_json()
    assert snap.accounts[0].account_id == "12-100-111111"
    assert snap.accounts[0].foreign_balances[0].currency == "USD"


def test_normalize_coerces_formatted_strings():
    raw = {
        "snapshot_date": "15/03/2026",
        "accounts": [
            {
                "account_id": "12-100-111111",
                "current_balance": "12,345.00",
                "withdrawal_balance": "₪12,345",
                "credit_limit": "",
                "foreign_balances": [{"currency": "USD", "balance": "1,000.50"}],
            }
        ],
        "cards": [{"label": "X", "upcoming_charge": "-", "debit_date": "02/04/2026"}],
    }
    snap = normalize_snapshot(raw)
    assert snap.accounts[0].current_balance == 12345.0
    assert snap.accounts[0].withdrawal_balance == 12345.0
    assert snap.accounts[0].credit_limit == 0.0
    assert snap.accounts[0].foreign_balances[0].balance == 1000.5
    assert snap.cards[0].upcoming_charge == 0.0


def test_to_number_edge_cases():
    assert to_number(None) == 0.0
    assert to_number("") == 0.0
    assert to_number("-") == 0.0
    assert to_number("1,234.50") == 1234.5
    assert to_number("₪ 100,000") == 100000.0
    assert to_number(97) == 97.0


def test_writes_md_and_json_sidecar(snapshot, tmp_path):
    md_path = write_markdown(snapshot, tmp_path, RATE, SOURCE)
    assert md_path.name == "bank_snapshot_MAR2026.md"
    assert md_path.exists()
    sidecar = md_path.with_suffix(".json")
    assert sidecar.exists()
    reloaded = json.loads(sidecar.read_text(encoding="utf-8"))
    assert reloaded["accounts"][0]["account_id"] == "12-100-111111"


def test_empty_foreign_and_cards_render_gracefully():
    snap = normalize_snapshot(
        {
            "snapshot_date": "01/04/2026",
            "accounts": [{"account_id": "12-100-000000", "current_balance": 100.0}],
            "cards": [],
        }
    )
    md = render_markdown(snap, RATE)
    assert "_No foreign-currency balances._" in md
    assert "_No card summary captured._" in md


def test_online_charges_are_part_of_the_upcoming_debit():
    """On some cards shekel online charges settle on the statement date on top
    of the national total: the upcoming charge carries both."""
    snap = normalize_snapshot({
        "snapshot_date": "15/03/2026", "accounts": [],
        "cards": [{"label": "מסטרקארד •1234", "upcoming_charge": 2750.0,
                   "national_charge": 2500.0, "online_charge": 250.0, "debit_date": "02/04/2026"},
                  {"label": "Old •0000", "upcoming_charge": 100.0, "debit_date": "02/04/2026"}],
    })
    c = snap.cards[0]
    assert round(c.national_charge + c.online_charge, 2) == c.upcoming_charge
    assert snap.cards[1].national_charge is None  # snapshots with the total only stay readable
    md = render_markdown(snap, RATE)
    assert "of which online" in md and "₪250.00" in md


def test_mortgage_section_is_rendered_and_round_trips(raw):
    """The snapshot may carry the mortgage; one without it renders no section."""
    assert "## Mortgage" not in render_markdown(normalize_snapshot(raw), RATE)
    raw = dict(raw, mortgage={
        "balance": "900,000.00", "bank_total": 900000.0, "payoff_balance": 901000.0,
        "monthly_payment": 5000.0, "arrears": 0, "as_of": "15/03/2026",
        "loans": [
            {"balance": 600000.0, "monthly_payment": 3200.0, "interest_type": "פריים",
             "linkage": "לא צמוד", "rate": 4.5, "end_date": "10/01/2050"},
            {"balance": 300000.0, "monthly_payment": 1800.0, "interest_type": "קבועה",
             "linkage": "לא צמוד", "rate": 5.0, "end_date": "10/01/2050"},
        ]})
    snap = normalize_snapshot(raw)
    assert snap.mortgage.balance == pytest.approx(900000.0)
    assert sum(x.balance for x in snap.mortgage.loans) == pytest.approx(snap.mortgage.balance)
    md = render_markdown(snap, RATE)
    assert "## Mortgage" in md and "₪900,000.00" in md and "4.50%" in md
    assert "| Mortgage balance (liability) | ₪900,000.00" in md
    again = BankSnapshot.from_json(snap.to_json())
    assert again.mortgage.loans[1].rate == 5.0
    # bank cash is unaffected by the mortgage
    assert "Total bank cash" in md


def test_cli_writes_with_an_explicit_rate(tmp_path, capsys):
    """--rate given: no call to the Bank of Israel, and the rate is stated."""
    from bank_hapoalim_scraper.cli import main
    assert main(["build", str(FIXTURE_JSON), "--out-dir", str(tmp_path), "--rate", "3.5"]) == 0
    md = (tmp_path / "bank_snapshot_MAR2026.md").read_text(encoding="utf-8")
    assert "USD/NIS 3.5 (--rate)" in md
    assert "USD/NIS 3.5 — --rate" in capsys.readouterr().out
