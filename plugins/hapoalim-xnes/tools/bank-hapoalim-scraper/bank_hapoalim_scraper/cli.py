"""Command-line entry point.

    python -m bank_hapoalim_scraper build raw.json [--out-dir DIR] [--rate R]

Reads a canonical JSON snapshot (as emitted by the Chrome-MCP extractor),
normalizes it, and writes the Markdown snapshot + JSON sidecar. Default out-dir
is the project's `output/bank/`. The USD column uses `--rate` if given, else
today's Bank of Israel representative rate (`tools/fx.py`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fx import output_dir, usd_nis_rate  # noqa: E402

from .md_writer import write_markdown  # noqa: E402
from .normalize import normalize_snapshot  # noqa: E402


def cmd_build(args: argparse.Namespace) -> int:
    raw = json.loads(Path(args.raw_json).read_text(encoding="utf-8"))
    snapshot = normalize_snapshot(raw)
    if not snapshot.accounts:
        print("error: snapshot contains no accounts — refusing to write.",
              file=sys.stderr)
        return 1
    try:
        rate, source = usd_nis_rate(args.rate)
    except RuntimeError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    out_dir = Path(args.out_dir) if args.out_dir else output_dir("bank")
    path = write_markdown(snapshot, out_dir, rate, source)
    mg = snapshot.mortgage
    print(f"wrote {path}  ({len(snapshot.accounts)} accounts, "
          f"{len(snapshot.cards)} cards, "
          + (f"mortgage ₪{mg.balance:,.2f}" if mg else "no mortgage data") + ")")
    print(f"USD/NIS {rate:g} — {source}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bank_hapoalim_scraper")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="build a Markdown snapshot from canonical JSON")
    build.add_argument("raw_json", help="path to the canonical JSON snapshot")
    build.add_argument("--out-dir", default=None,
                       help="output directory (default: the project's output/bank/)")
    build.add_argument("--rate", type=float, default=None,
                       help="USD/NIS rate for the USD column "
                            "(default: today's Bank of Israel representative rate)")
    build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
