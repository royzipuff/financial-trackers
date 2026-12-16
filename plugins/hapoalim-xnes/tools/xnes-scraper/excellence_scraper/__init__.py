"""Xnes / Excellence Xtrade Pro scraping library.

Two cooperating halves:
  * A Chrome-MCP extraction procedure (see ../extraction/) that reads the
    logged-in Excellence platform into a canonical JSON snapshot.
  * This Python package, which normalizes that JSON and writes a `.xlsx`
    in the layout of the platform's own "portfolio status" exports.
"""

from .schema import Holding, CashBalance, PortfolioSnapshot
from .xlsx_writer import write_xlsx, output_filename

__all__ = [
    "Holding",
    "CashBalance",
    "PortfolioSnapshot",
    "write_xlsx",
    "output_filename",
]
