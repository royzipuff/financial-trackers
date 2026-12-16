"""Offline correctness gate for the Poalim MyTrade securities snapshot.

The fixture is made-up data in the shape `extraction/extract.js` produces: a USD
fund, a USD stock, an ILS money-market fund and a TASE stock (ILS prices in
agorot). No network: every build passes --rate.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from poalim_trade_scraper.cli import checksum, main
from poalim_trade_scraper.md_writer import masked_account, output_stem, render_markdown
from poalim_trade_scraper.schema import SecuritiesSnapshot
from poalim_trade_scraper.totals import ValidationError, totals, validate

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "snapshot_example.json"
RATE = 3.4


@pytest.fixture
def raw() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def snap(raw) -> SecuritiesSnapshot:
    return SecuritiesSnapshot.from_json(raw)


def test_totals_per_currency_and_overall(snap):
    t = totals(snap, RATE)
    assert t.by_currency == {"ILS": 163_900.00, "USD": 129_050.63}
    # USD rows native; ILS rows ÷ rate.
    assert t.usd == pytest.approx(129_050.63 + 163_900 / RATE, abs=0.01)
    assert t.nis == pytest.approx(129_050.63 * RATE + 163_900, abs=0.01)
    assert t.bank_rate == pytest.approx(3.36, abs=0.0005)


def test_fixture_validates_clean(snap):
    assert validate(snap) == []


def test_unknown_security_is_listed_not_refused(raw):
    more = copy.deepcopy(raw)
    more["holdings"].append({**more["holdings"][3], "security_number": "99999999", "symbol": "NEW"})
    s = SecuritiesSnapshot.from_json(more)
    assert validate(s) == []
    assert "| NEW |" in render_markdown(s, RATE)


def test_other_currencies_use_the_banks_shekel_value(raw):
    more = copy.deepcopy(raw)
    more["holdings"].append({"security_number": "80000001", "symbol": "EUFD", "name": "Euro Fund",
                             "currency": "EUR", "quantity": 10, "last_rate": 100, "value": 1000,
                             "value_ils": 3900})
    t = totals(SecuritiesSnapshot.from_json(more), RATE)
    assert t.by_currency["EUR"] == 1000
    assert t.nis == pytest.approx(129_050.63 * RATE + 163_900 + 3900, abs=0.01)


def test_ils_price_is_agorot(raw):
    # 150,000 units × 102.40 agorot = ₪153,600 — a ×100 slip must fail loudly.
    bad = copy.deepcopy(raw)
    fund = next(h for h in bad["holdings"] if h["security_number"] == "5100017")
    fund["value"] = fund["value_ils"] = fund["value"] * 100
    with pytest.raises(ValidationError, match="units × price"):
        validate(SecuritiesSnapshot.from_json(bad))


def test_ils_row_must_equal_its_shekel_value(raw):
    bad = copy.deepcopy(raw)
    bad["holdings"][0]["value_ils"] += 5
    with pytest.raises(ValidationError, match="value != value_ils"):
        validate(SecuritiesSnapshot.from_json(bad))


def test_empty_snapshot_is_refused(raw):
    with pytest.raises(ValidationError, match="no holdings"):
        validate(SecuritiesSnapshot.from_json({**raw, "holdings": []}))


def test_markdown_states_one_rate_and_both_currencies(snap):
    md = render_markdown(snap, RATE, "--rate")
    assert "USD/NIS 3.4 (source: --rate)" in md
    assert "| GLINC | Global Income Fund (A) | 70000011 | USD | 1,200.5 | $101.25 | $121,550.63 | ₪413,272.14 |" in md
    assert "| 5100017 | קרן כספית לדוגמה | 5100017 | ILS | 150,000 | 102.40 ag. |" in md
    assert "**All positions: $177,256.51 · ₪602,672.14**" in md
    assert "cross-check only" in md
    assert "| EUR | 250.00 EUR |" in md


def test_account_number_is_masked(snap):
    md = render_markdown(snap, RATE)
    assert "000-000000" not in md
    assert masked_account("123-456789") == "••789"


def test_filename_follows_the_snapshot_family(snap):
    assert output_stem(snap) == "securities_snapshot_DEC2026"


def test_build_cli_enforces_the_slice_checksum(tmp_path):
    text = FIXTURE.read_text(encoding="utf-8").strip()
    ok = main(["build", str(FIXTURE), "--rate", str(RATE), "--out-dir", str(tmp_path),
               "--expect-len", str(len(text)), "--expect-cksum", str(checksum(text))])
    assert ok == 0
    sidecar = json.loads((tmp_path / "securities_snapshot_DEC2026.json").read_text())
    assert sidecar["totals"]["nis"] == pytest.approx(602_672.14)
    assert sidecar["totals"]["rate_source"] == "--rate"
    assert main(["build", str(FIXTURE), "--rate", str(RATE), "--out-dir", str(tmp_path),
                 "--expect-cksum", "1"]) == 1
    assert main(["build", str(FIXTURE), "--rate", str(RATE), "--out-dir", str(tmp_path),
                 "--expect-len", "1"]) == 1


def test_without_rate_it_asks_the_bank_of_israel(tmp_path, monkeypatch):
    import poalim_trade_scraper.cli as cli
    monkeypatch.setattr(cli, "usd_nis_rate", lambda explicit: (3.5, "Bank of Israel (test)"))
    assert main(["build", str(FIXTURE), "--out-dir", str(tmp_path)]) == 0
    sidecar = json.loads((tmp_path / "securities_snapshot_DEC2026.json").read_text())
    assert sidecar["totals"]["rate"] == 3.5
    assert "Bank of Israel (test)" in (tmp_path / "securities_snapshot_DEC2026.md").read_text()
