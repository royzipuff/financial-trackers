"""Pick up a snapshot an extractor saved as a browser download.

    python3 tools/scraper_fetch.py PREFIX -o OUT.json [--expect-len N --expect-cksum C]
                                   [--wait SECONDS] [--downloads DIR] [--keep]

An extractor that ends with a download (`<PREFIX>_DDMMYYYY.json` in ~/Downloads)
prints `{len, cksum, saved}`. This moves that file to OUT, checks it against the
length and checksum the page printed, and removes the copy from Downloads (it
holds account data). It waits up to --wait seconds for the file, so a slow
download is not mistaken for a blocked one.

Used by the Excellence and Poalim MyTrade scrapers. The card scraper has its own
`python3 -m card_expenses fetch` with the same behaviour.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path


def checksum(s: str) -> int:
    """The 31-polynomial checksum every extractor prints."""
    cs = 0
    for ch in s:
        cs = (cs * 31 + ord(ch)) % 4294967296
    return cs


def find(src_dir: Path, prefix: str, max_age_min: float) -> Path | None:
    """Newest `<prefix>_DDMMYYYY.json` (Chrome may add " (1)") young enough to be this run's."""
    pat = re.compile(re.escape(prefix) + r"_\d{8}( \(\d+\))?\.json")
    now = time.time()
    cands = [p for p in src_dir.glob(prefix + "_*.json")
             if pat.fullmatch(p.name) and now - p.stat().st_mtime <= max_age_min * 60]
    return max(cands, key=lambda p: p.stat().st_mtime) if cands else None


def wait_for(src_dir: Path, prefix: str, max_age_min: float, wait: float) -> Path | None:
    deadline = time.time() + wait
    while True:
        p = find(src_dir, prefix, max_age_min)
        # Chrome writes to a .crdownload file and renames, so a match is complete.
        if p or time.time() >= deadline:
            return p
        time.sleep(0.5)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="scraper_fetch")
    ap.add_argument("prefix", help="download name before the date, e.g. excellence_snapshot")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--expect-len", type=int)
    ap.add_argument("--expect-cksum", type=int)
    ap.add_argument("--wait", type=float, default=20, help="seconds to wait for the file (default 20)")
    ap.add_argument("--max-age-min", type=float, default=30)
    ap.add_argument("--downloads", default="~/Downloads")
    ap.add_argument("--keep", action="store_true", help="leave the downloaded file in place")
    a = ap.parse_args(argv)

    src_dir = Path(a.downloads).expanduser()
    src = wait_for(src_dir, a.prefix, a.max_age_min, a.wait)
    if src is None:
        print(f"error: no {a.prefix}_*.json in {src_dir} from the last {a.max_age_min:g} min after "
              f"waiting {a.wait:g}s. Chrome may have blocked the download: allow downloads for the "
              "site in the address bar and save the parked snapshot again, or pull it in slices.",
              file=sys.stderr)
        return 2
    text = src.read_text(encoding="utf-8")
    text = text[:-1] if text.endswith("\n") else text
    if a.expect_len is not None and len(text) != a.expect_len:
        print(f"error: {src.name} is {len(text)} chars, page said {a.expect_len}", file=sys.stderr)
        return 2
    if a.expect_cksum is not None and checksum(text) != a.expect_cksum:
        print(f"error: {src.name} checksum {checksum(text)} != page's {a.expect_cksum}", file=sys.stderr)
        return 2
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(text, encoding="utf-8")
    if not a.keep:
        src.unlink()
    print(f"fetched {src.name} → {a.out}: {len(text)} chars, cksum {checksum(text)}"
          + ("" if a.keep else f" (removed from {src_dir})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
