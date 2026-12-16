"""Shared by every tool: where the user's data goes, and the USD/NIS rate.

    from fx import project_root, output_dir, raw_path, usd_nis_rate

The code lives in the plugin; the user's data never does (a plugin update
replaces the plugin's folder). Data goes to the folder Claude was started in,
or to $TRACKERS_HOME if set: `output/<tool>/` for snapshots and reports,
`output/.raw/` for what an extractor read, `my_categories.json` beside them.

The rate is, in order: the one passed (`--rate`), else today's Bank of Israel
representative rate (public API, no account data sent). Each tool prints the
rate it used and where it came from, so a snapshot always says which rate it is at.
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

BOI_URL = "https://boi.org.il/PublicApi/GetExchangeRate?key=USD"


def project_root() -> Path:
    """The user's data folder: $TRACKERS_HOME, else the current folder."""
    home = os.environ.get("TRACKERS_HOME")
    return Path(home).expanduser() if home else Path.cwd()


def output_dir(name: str) -> Path:
    """`output/<name>/` in the project (not committed: see .gitignore)."""
    return project_root() / "output" / name


def raw_path(name: str) -> Path:
    """`output/.raw/<name>.json`: an extractor's JSON, before it is built."""
    return project_root() / "output" / ".raw" / f"{name}.json"


def usd_nis_rate(explicit: float | None = None) -> tuple[float, str]:
    """(rate, source). Raises RuntimeError when no rate is given and the Bank of
    Israel cannot be reached: pass --rate then."""
    if explicit:
        return float(explicit), "--rate"
    try:
        with urllib.request.urlopen(BOI_URL, timeout=15) as response:
            data = json.load(response)
        rate = float(data["currentExchangeRate"]) / float(data.get("unit") or 1)
        return rate, f"Bank of Israel representative rate ({str(data.get('lastUpdate', ''))[:10]})"
    except Exception as error:  # noqa: BLE001 — any failure means: ask for --rate
        raise RuntimeError(f"could not read the Bank of Israel USD rate ({error}); pass --rate") from error
