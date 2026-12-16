"""Fallback when Chrome blocks the extractor's download: stitch the snapshot
pulled from `window.__EX_SNAPSHOT__` in slices back into one file.

    python3 extraction/reassemble.py slice0.txt slice1.txt … \
        --expect-len N --expect-cksum C [-o output/.raw/xnes.json]

`javascript_tool` truncates what it returns at about 1,000 characters, so the
snapshot string is read in slices of 800 (`window.__EX_SNAPSHOT__.slice(0, 800)`,
`.slice(800, 1600)`, …), each saved to a text file exactly as returned. The length
and checksum the extractor printed guard the join: a dropped or duplicated slice
changes them. The result is the same canonical JSON the download would have held.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def checksum(s: str) -> int:
    """The 31-polynomial checksum the extractor prints."""
    cs = 0
    for ch in s:
        cs = (cs * 31 + ord(ch)) % 4294967296
    return cs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reassemble")
    parser.add_argument("slices", nargs="+", help="slice files, in order")
    parser.add_argument("--expect-len", type=int, required=True)
    parser.add_argument("--expect-cksum", type=int, required=True)
    parser.add_argument("-o", "--out", default="output/.raw/xnes.json")
    args = parser.parse_args(argv)

    s = "".join(Path(p).read_text(encoding="utf-8") for p in args.slices)
    if len(s) != args.expect_len:
        print(f"error: length {len(s)} != {args.expect_len}: a slice is missing or duplicated",
              file=sys.stderr)
        return 1
    cs = checksum(s)
    if cs != args.expect_cksum:
        print(f"error: checksum {cs} != {args.expect_cksum}: the join is corrupt", file=sys.stderr)
        return 1
    snapshot = json.loads(s)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ok  len={len(s)}  cksum={cs}  holdings={len(snapshot.get('holdings', []))}  -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
