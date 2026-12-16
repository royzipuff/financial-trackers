"""Command-line entry point.

    python3 -m poalim_trade_scraper build raw.json [--rate R]
                                    [--expect-len N --expect-cksum C] [--out-dir DIR]

Reads the canonical JSON from `extraction/extract.js`, checks it, writes the
Markdown snapshot + JSON sidecar, and prints the totals. The USD/NIS rate is
`--rate` if given, else today's Bank of Israel representative rate (`tools/fx.py`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # tools/, for fx

from fx import output_dir, usd_nis_rate  # noqa: E402

from .md_writer import write_snapshot  # noqa: E402
from .schema import SecuritiesSnapshot  # noqa: E402
from .totals import ValidationError, totals, validate  # noqa: E402


def checksum(s: str) -> int:
    """Same 31-polynomial checksum the extractor prints — guards the slice join."""
    cs = 0
    for ch in s:
        cs = (cs * 31 + ord(ch)) % 4294967296
    return cs


def cmd_build(args: argparse.Namespace) -> int:
    text = Path(args.raw_json).read_text(encoding="utf-8").strip()
    if args.expect_len is not None and len(text) != args.expect_len:
        print(f"error: length {len(text)} != expected {args.expect_len} — a slice is "
              "missing or duplicated", file=sys.stderr)
        return 1
    if args.expect_cksum is not None and checksum(text) != args.expect_cksum:
        print(f"error: checksum {checksum(text)} != expected {args.expect_cksum} — the "
              "join is corrupt", file=sys.stderr)
        return 1
    raw = json.loads(text)
    snap = SecuritiesSnapshot.from_json(raw)
    try:
        warnings = validate(snap)
    except ValidationError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    try:
        rate, source = usd_nis_rate(args.rate)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    out_dir = Path(args.out_dir) if args.out_dir else output_dir("mytrade")
    path = write_snapshot(snap, raw, out_dir, rate, source)
    t = totals(snap, rate)
    print(f"wrote {path}  ({len(snap.holdings)} holdings)")
    print(f"  all positions ${t.usd:,.2f} / ₪{t.nis:,.2f}  (@ {rate:g}, {source})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="poalim_trade_scraper")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build the securities snapshot from canonical JSON")
    b.add_argument("raw_json")
    b.add_argument("--rate", type=float, default=None,
                   help="USD/NIS rate (default: today's Bank of Israel representative rate)")
    b.add_argument("--expect-len", type=int, default=None)
    b.add_argument("--expect-cksum", type=int, default=None)
    b.add_argument("--out-dir", default=None, help="default: output/mytrade/ in the project")
    b.set_defaults(func=cmd_build)
    args = parser.parse_args(argv)
    return args.func(args)
