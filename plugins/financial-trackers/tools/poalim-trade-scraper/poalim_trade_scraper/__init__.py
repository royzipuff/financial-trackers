"""Poalim MyTrade securities-snapshot library.

Two halves:
  - Chrome extractor (`extraction/extract.js`) reads the logged-in
    https://login.bankhapoalim.co.il/mytrade/app tab's own JSON API → canonical JSON.
  - This package checks it, totals every position, and writes a Markdown snapshot
    + JSON sidecar to `output/mytrade/`.

The user logs in; nothing is stored.
"""

from .md_writer import output_stem, render_markdown, write_snapshot
from .schema import CashLine, Holding, SecuritiesSnapshot
from .totals import Totals, ValidationError, totals, validate

__all__ = ["Totals", "ValidationError", "totals", "validate",
           "output_stem", "render_markdown", "write_snapshot",
           "CashLine", "Holding", "SecuritiesSnapshot"]
