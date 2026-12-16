"""python3 -m card_expenses join p0.txt p1.txt … --parts "9000:123,…" [-o output/.raw/cards.json]
python3 -m card_expenses build output/.raw/cards.json [--expect-len N --expect-cksum C]
                                   [--rate USDNIS] [--fx CCY=rate ...] [--bank-snapshot F]
                                   [--out-dir DIR] [--check]
python3 -m card_expenses fetch --expect-len N --expect-cksum C   (~/Downloads → output/.raw/cards.json)"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from fx import output_dir, raw_path, usd_nis_rate

from .analyze import analyze, load_upcoming, verify
from .load import SnapshotError, _rel, bank_fx_rates, card_labels, checksum, load_snapshot
from .report import write_markdown

OUT_DIR = output_dir("cards")


def build(args) -> int:
    bank = Path(args.bank_snapshot) if args.bank_snapshot else None
    try:
        usd, usd_source = usd_nis_rate(args.rate)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    try:
        fx, fx_source = bank_fx_rates(bank)
        for kv in args.fx or []:
            ccy, rate = kv.split("=")
            fx[ccy.upper()] = float(rate)
            fx_source += f"; {ccy.upper()} {rate} (--fx override)"
        snap_path = Path(args.snapshot)
        snap, txns = load_snapshot(snap_path, fx, args.expect_len, args.expect_cksum)
        out = analyze(snap, txns, fx, fx_source, usd, card_labels(snap), _rel(snap_path),
                      upcoming=load_upcoming(bank), usd_source=usd_source)
    except SnapshotError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    errs = verify(out)
    if errs:
        print("error: invariants failed — nothing written:\n  " + "\n  ".join(errs), file=sys.stderr)
        return 3

    dd, mm, yy = snap["snapshot_date"].split("/")
    stem = "card_expenses_" + date(int(yy), int(mm), int(dd)).strftime("%b%Y").upper()
    closed = [m for m in out["months"] if not m["partial"]]
    summary = (f"{len(txns)} charges, {len(out['months'])} months "
               f"({', '.join(m['label'] + ('*' if m['partial'] else '') for m in out['months'])}); "
               f"closed-month avg ₪{sum(m['total'] for m in closed) / max(len(closed), 1):,.0f}; "
               f"{len(out['insights']['flags'])} flags; USD @ {usd} ({usd_source})")
    if args.check:
        print("check OK — " + summary)
        return 0
    out_dir = Path(args.out_dir) if args.out_dir else OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    write_markdown(out, out_dir / f"{stem}.md")
    print(f"wrote {out_dir / stem}.json + .md — {summary}")
    return 0


def join(args) -> int:
    """Concatenate pulled part files, checking each against the extractor's
    `parts` string ("len:cksum,len:cksum,…"), and write the snapshot."""
    want = [tuple(int(x) for x in p.split(":")) for p in args.parts.split(",")] if args.parts else None
    if want and len(want) != len(args.files):
        print(f"error: {len(args.files)} part files but the extractor reported {len(want)} parts", file=sys.stderr)
        return 2
    text, bad = "", []
    for i, f in enumerate(args.files):
        t = Path(f).read_text(encoding="utf-8")
        t = t[:-1] if t.endswith("\n") else t
        if want and (len(t), checksum(t)) != want[i]:
            bad.append(f"part {i} ({f}): got {len(t)}:{checksum(t)}, want {want[i][0]}:{want[i][1]}")
        text += t
    if bad:
        print("error: re-pull these parts:\n  " + "\n  ".join(bad), file=sys.stderr)
        return 2
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"wrote {args.out}: {len(text)} chars, cksum {checksum(text)}")
    return 0


def fetch(args) -> int:
    """Move the extractor's downloaded snapshot from ~/Downloads into
    output/.raw/cards.json, checking length + checksum against what the page printed."""
    import re
    import time
    src_dir = Path(args.downloads).expanduser()
    # Chrome de-duplicates as "name (1).json"; take the newest match.
    deadline = time.time() + args.wait
    while True:  # a slow download is not a blocked one: wait before giving up
        cands = [p for p in src_dir.glob("card_snapshot_*.json")
                 if re.fullmatch(r"card_snapshot_\d{8}( \(\d+\))?\.json", p.name)]
        cands = [p for p in cands if time.time() - p.stat().st_mtime <= args.max_age_min * 60]
        if cands or time.time() >= deadline:
            break
        time.sleep(0.5)
    if not cands:
        print(f"error: no card_snapshot_*.json in {src_dir} from the last {args.max_age_min} min — "
              "was the download blocked or saved elsewhere? (fall back to `join`)", file=sys.stderr)
        return 2
    src = max(cands, key=lambda p: p.stat().st_mtime)
    text = src.read_text(encoding="utf-8")
    text = text[:-1] if text.endswith("\n") else text
    if args.expect_len is not None and len(text) != args.expect_len:
        print(f"error: {src.name} is {len(text)} chars, page said {args.expect_len}", file=sys.stderr)
        return 2
    if args.expect_cksum is not None and checksum(text) != args.expect_cksum:
        print(f"error: {src.name} checksum {checksum(text)} != page's {args.expect_cksum}", file=sys.stderr)
        return 2
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text, encoding="utf-8")
    if not args.keep:
        src.unlink()  # it holds transaction data; don't leave a copy in Downloads
    print(f"fetched {src.name} → {args.out}: {len(text)} chars, cksum {checksum(text)}"
          + ("" if args.keep else f" (removed from {src_dir})"))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="card_expenses")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="snapshot JSON → output/cards/card_expenses_MMMYYYY.{json,md}")
    b.add_argument("snapshot")
    b.add_argument("--expect-len", type=int)
    b.add_argument("--expect-cksum", type=int)
    b.add_argument("--rate", type=float, help="USD/NIS for the USD column (default: today's Bank of Israel rate)")
    b.add_argument("--fx", action="append", help="CCY=ILS-per-unit override, e.g. GBP=4.25")
    b.add_argument("--bank-snapshot", help="bank snapshot JSON for FX (default: newest)")
    b.add_argument("--out-dir")
    b.add_argument("--check", action="store_true", help="verify only, write nothing")
    j = sub.add_parser("join", help="part files → output/.raw/cards.json, each part checksum-verified")
    j.add_argument("files", nargs="+")
    j.add_argument("--parts", help="the extractor's `parts` string")
    j.add_argument("-o", "--out", default=str(raw_path("cards")))
    f = sub.add_parser("fetch", help="~/Downloads/card_snapshot_*.json → output/.raw/cards.json, verified")
    f.add_argument("--expect-len", type=int)
    f.add_argument("--expect-cksum", type=int)
    f.add_argument("--downloads", default="~/Downloads")
    f.add_argument("--max-age-min", type=int, default=30)
    f.add_argument("--wait", type=float, default=20, help="seconds to wait for the file")
    f.add_argument("--keep", action="store_true", help="leave the downloaded file in place")
    f.add_argument("-o", "--out", default=str(raw_path("cards")))
    args = ap.parse_args(argv)
    return {"join": join, "fetch": fetch}.get(args.cmd, build)(args)


if __name__ == "__main__":
    sys.exit(main())
