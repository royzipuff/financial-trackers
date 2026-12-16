"""Build a .xlsx from a made-up snapshot and check the layout of the platform's
"portfolio status" export cell by cell, without touching the live site.

Layout (excellence_scraper/xlsx_writer.py): rows 4–7 title and meta, row 10 the
A–Q headers, row 11+ one holding per row; cash on a separate `Cash` sheet.
"""

from __future__ import annotations

import json
from pathlib import Path

import openpyxl
import pytest

from excellence_scraper.cli import main
from excellence_scraper.normalize import normalize_snapshot
from excellence_scraper.schema import HOLDING_FIELDS, HOLDING_HEADERS
from excellence_scraper.xlsx_writer import (
    ACCOUNT_ROW,
    ACCURACY_ROW,
    FIRST_DATA_ROW,
    GENERATION_ROW,
    HEADER_ROW,
    TITLE_ROW,
    output_filename,
    write_xlsx,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "snapshot_example.json"
RAW = json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def snapshot():
    return normalize_snapshot(RAW)


@pytest.fixture(scope="module")
def workbook(snapshot, tmp_path_factory):
    path = write_xlsx(snapshot, tmp_path_factory.mktemp("out"))
    return openpyxl.load_workbook(path, data_only=True)


@pytest.fixture(scope="module")
def ws(workbook):
    return workbook["Portfolio"]


def test_filename_matches_convention(snapshot):
    assert output_filename(snapshot) == "01.03.2026 - portfolio status.xlsx"


def test_filename_falls_back_to_generation_date():
    snap = normalize_snapshot({**RAW, "accuracy_date": ""})
    assert output_filename(snap) == "01.03.2026 - portfolio status.xlsx"
    with pytest.raises(ValueError):
        output_filename(normalize_snapshot({**RAW, "accuracy_date": "", "generation_date": ""}))


def test_portfolio_is_the_first_sheet(workbook):
    assert workbook.sheetnames == ["Portfolio", "Cash"]


def test_metadata_block(ws):
    assert ws.cell(row=TITLE_ROW, column=1).value == "Portfolio"
    assert ws.cell(row=ACCOUNT_ROW, column=1).value == "Account Number: 000-000000"
    assert ws.cell(row=GENERATION_ROW, column=1).value == "File Generation Date: 01/03/2026"
    assert ws.cell(row=ACCURACY_ROW, column=1).value == "Data Accuracy Date: 01/03/2026, at 10:30"
    # Rows 1–3, 8 and 9 stay empty, as in the platform's export.
    for row in (1, 2, 3, 8, 9):
        assert all(ws.cell(row=row, column=c).value is None for c in range(1, 18))


def test_headers_are_columns_a_to_q(ws):
    headers = [ws.cell(row=HEADER_ROW, column=c).value for c in range(1, 18)]
    assert headers == HOLDING_HEADERS
    assert len(HOLDING_HEADERS) == 17
    assert ws.cell(row=HEADER_ROW, column=18).value is None
    assert ws.auto_filter.ref == f"A{HEADER_ROW}:Q{HEADER_ROW}"


def _num(v):
    """97 == 97.0; strings as they are."""
    if isinstance(v, (int, float)):
        f = float(v)
        return int(f) if f.is_integer() else round(f, 6)
    return v


def test_every_holding_cell(ws):
    assert ws.max_row == FIRST_DATA_ROW + len(RAW["holdings"]) - 1
    mismatches = []
    for i, raw in enumerate(RAW["holdings"]):
        row = FIRST_DATA_ROW + i
        for col, field in enumerate(HOLDING_FIELDS, start=1):
            expected = raw[field]
            # Blank rating and comment become "-"; a blank recommendation stays blank.
            if field in ("ai_rating", "comment") and expected == "":
                expected = "-"
            got = ws.cell(row=row, column=col).value
            if field == "ai_recommendation" and expected == "":
                ok = got in (None, "")
            else:
                ok = _num(got) == _num(expected)
            if not ok:
                mismatches.append(f"row {row} {field}: got {got!r}, expected {expected!r}")
    assert not mismatches, "\n".join(mismatches)


def test_security_numbers_stay_text(ws):
    numbers = [ws.cell(row=r, column=2).value for r in range(FIRST_DATA_ROW, ws.max_row + 1)]
    assert numbers == [h["security_number"] for h in RAW["holdings"]]
    assert all(isinstance(n, str) for n in numbers)


def test_tel_aviv_row_is_in_agorot_with_no_fx(ws):
    row = next(r for r in range(FIRST_DATA_ROW, ws.max_row + 1)
               if ws.cell(row=r, column=1).value == "EXAMPLE TA-125 FUND")
    last_rate, quantity, value_ils, value = (ws.cell(row=row, column=c).value for c in (3, 4, 5, 6))
    assert value_ils == value == last_rate * quantity / 100


def test_usd_rows_share_one_implied_rate(ws):
    rates = {round(ws.cell(row=r, column=5).value / ws.cell(row=r, column=6).value, 4)
             for r in range(FIRST_DATA_ROW, ws.max_row + 1)
             if ws.cell(row=r, column=5).value != ws.cell(row=r, column=6).value}
    assert rates == {3.7}


def test_cash_sheet(workbook):
    cash = workbook["Cash"]
    assert [c.value for c in cash[1]] == ["Currency", "Balance", "Label"]
    assert [[c.value for c in row] for row in cash.iter_rows(min_row=2)] == [
        ["ILS", 1000, "Online cash"],
        ["USD", 250.5, "Online cash"],
    ]


def test_no_cash_sheet_without_cash(tmp_path):
    path = write_xlsx(normalize_snapshot({**RAW, "cash": []}), tmp_path)
    assert openpyxl.load_workbook(path).sheetnames == ["Portfolio"]


def test_page_text_numbers_are_coerced(tmp_path):
    raw = {
        **RAW,
        "holdings": [{**RAW["holdings"][0], "last_rate": "1,234.50", "quantity": " 10 ",
                      "value_ils": "₪7,400", "change_pct": "0.5%", "daily_change": "-"}],
        "cash": [{"currency": "ILS", "balance": "1,000", "label": " Online cash "}],
    }
    wb = openpyxl.load_workbook(write_xlsx(normalize_snapshot(raw), tmp_path))
    port = wb["Portfolio"]
    assert port.cell(row=FIRST_DATA_ROW, column=3).value == 1234.5
    assert port.cell(row=FIRST_DATA_ROW, column=4).value == 10
    assert port.cell(row=FIRST_DATA_ROW, column=5).value == 7400
    assert port.cell(row=FIRST_DATA_ROW, column=7).value == 0.5
    assert port.cell(row=FIRST_DATA_ROW, column=8).value == 0
    assert [c.value for c in wb["Cash"][2]] == ["ILS", 1000, "Online cash"]


def test_cli_build_writes_the_file(tmp_path, capsys):
    assert main(["build", str(FIXTURE), "--out-dir", str(tmp_path)]) == 0
    assert (tmp_path / "01.03.2026 - portfolio status.xlsx").is_file()
    assert "5 holdings, 2 cash lines" in capsys.readouterr().out


def test_cli_refuses_an_empty_snapshot(tmp_path):
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({**RAW, "holdings": []}), encoding="utf-8")
    assert main(["build", str(empty), "--out-dir", str(tmp_path)]) == 1
    assert not list(tmp_path.glob("*.xlsx"))


def test_cli_defaults_to_the_users_data_folder(tmp_path, monkeypatch):
    from excellence_scraper import cli

    monkeypatch.setenv("TRACKERS_HOME", str(tmp_path))
    assert cli._default_out_dir() == tmp_path / "output" / "xnes"
    monkeypatch.delenv("TRACKERS_HOME")
    monkeypatch.chdir(tmp_path)
    assert cli._default_out_dir() == tmp_path / "output" / "xnes"
