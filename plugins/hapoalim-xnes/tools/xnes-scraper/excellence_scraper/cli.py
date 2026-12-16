"""Command-line entry point.

    python -m excellence_scraper build raw.json [--out-dir DIR]

Reads a canonical JSON snapshot (as emitted by the Chrome-MCP extractor),
normalizes it, and writes the `.xlsx`. Default out-dir is the project's
`output/xnes/` (not committed: see .gitignore).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .normalize import normalize_snapshot
from .xlsx_writer import write_xlsx

# tools/, for the shared helpers in tools/fx.py.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fx import output_dir  # noqa: E402


def _default_out_dir() -> Path:
    return output_dir("xnes")


def cmd_build(args: argparse.Namespace) -> int:
    raw = json.loads(Path(args.raw_json).read_text(encoding="utf-8"))
    snapshot = normalize_snapshot(raw)
    if not snapshot.holdings:
        print("error: snapshot contains no holdings — refusing to write.",
              file=sys.stderr)
        return 1
    out_dir = Path(args.out_dir) if args.out_dir else _default_out_dir()
    path = write_xlsx(snapshot, out_dir)
    print(f"wrote {path}  ({len(snapshot.holdings)} holdings, "
          f"{len(snapshot.cash)} cash lines)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="excellence_scraper")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="build a .xlsx from a canonical JSON snapshot")
    build.add_argument("raw_json", help="path to the canonical JSON snapshot")
    build.add_argument("--out-dir", default=None,
                       help="output directory (default: output/xnes/)")
    build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
