"""Write a canonical snapshot to an `.xlsx` in the layout of the platform's own
Excellence / Xnes "portfolio status" export.

Layout (the same as a manual export from the platform):
    row 4  A: "Portfolio"                (sheet title label)
    row 5  A: "Account Number: <n>"
    row 6  A: "File Generation Date: <d>"
    row 7  A: "Data Accuracy Date: <d>"
    row 10 A..Q: column headers
    row 11+ : one holding per row, columns A..Q

Cash lines have no native home, so they go on a separate `Cash` sheet. The
`Portfolio` sheet therefore has the same structure as a manual export, so anything
that reads one (a spreadsheet, a script) reads this unchanged.

Fidelity target: structural, not byte-identical. The decorative broker logo PNG
of the manual exports is intentionally omitted.
"""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook

from .schema import PortfolioSnapshot, HOLDING_HEADERS

# Fixed layout constants.
TITLE_ROW = 4
ACCOUNT_ROW = 5
GENERATION_ROW = 6
ACCURACY_ROW = 7
HEADER_ROW = 10
FIRST_DATA_ROW = 11
SHEET_NAME = "Portfolio"


def _date_for_filename(snapshot: PortfolioSnapshot) -> str:
    """Return DD.MM.YYYY parsed from the accuracy (or generation) date."""
    for source in (snapshot.accuracy_date, snapshot.generation_date):
        m = re.search(r"(\d{2})[/.](\d{2})[/.](\d{4})", source or "")
        if m:
            return f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
    raise ValueError(
        "Cannot derive a date for the filename: neither accuracy_date nor "
        "generation_date contains a DD/MM/YYYY value."
    )


def output_filename(snapshot: PortfolioSnapshot) -> str:
    """`DD.MM.YYYY - portfolio status.xlsx`, matching the manual export naming."""
    return f"{_date_for_filename(snapshot)} - portfolio status.xlsx"


def _build_workbook(snapshot: PortfolioSnapshot) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME

    ws.cell(row=TITLE_ROW, column=1, value=SHEET_NAME)
    ws.cell(row=ACCOUNT_ROW, column=1,
            value=f"Account Number: {snapshot.account_number}")
    ws.cell(row=GENERATION_ROW, column=1,
            value=f"File Generation Date: {snapshot.generation_date}")
    ws.cell(row=ACCURACY_ROW, column=1,
            value=f"Data Accuracy Date: {snapshot.accuracy_date}")

    for col, header in enumerate(HOLDING_HEADERS, start=1):
        ws.cell(row=HEADER_ROW, column=col, value=header)

    for i, holding in enumerate(snapshot.holdings):
        r = FIRST_DATA_ROW + i
        for col, val in enumerate(holding.as_row(), start=1):
            ws.cell(row=r, column=col, value=val)

    last_col = len(HOLDING_HEADERS)
    last_letter = ws.cell(row=HEADER_ROW, column=last_col).column_letter
    ws.auto_filter.ref = f"A{HEADER_ROW}:{last_letter}{HEADER_ROW}"

    if snapshot.cash:
        cash_ws = wb.create_sheet("Cash")
        cash_ws.append(["Currency", "Balance", "Label"])
        for c in snapshot.cash:
            cash_ws.append([c.currency, c.balance, c.label])

    return wb


def write_xlsx(snapshot: PortfolioSnapshot, out_dir: str | Path) -> Path:
    """Write the snapshot to `<out_dir>/DD.MM.YYYY - portfolio status.xlsx`.

    Returns the path written.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / output_filename(snapshot)
    wb = _build_workbook(snapshot)
    wb.save(path)
    return path
