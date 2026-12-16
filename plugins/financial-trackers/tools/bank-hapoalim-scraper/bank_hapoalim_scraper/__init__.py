"""Bank Hapoalim balance-snapshot library.

Two halves:
  - Chrome-MCP extractor (`extraction/extract.js`) reads the logged-in Hapoalim
    portal's own JSON API → canonical JSON snapshot.
  - This Python package renders that snapshot to a Markdown file (+ JSON sidecar)
    in the project's `output/bank/`.

Auth is Claude-in-Chrome — the user logs in (incl. OTP/2FA); nothing is stored.
"""

from .md_writer import output_filename, render_markdown, write_markdown
from .normalize import normalize_snapshot, to_number
from .schema import Account, BankSnapshot, Card, ForeignBalance

__all__ = [
    "Account",
    "BankSnapshot",
    "Card",
    "ForeignBalance",
    "normalize_snapshot",
    "to_number",
    "output_filename",
    "render_markdown",
    "write_markdown",
]
