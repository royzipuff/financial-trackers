"""Merchant display names and categories.

The portal prints the same business several ways: Hebrew quote variants
(בע”מ / בע"מ / בע?מ / truncated "בע"), and foreign billing descriptors that
prefix a city and append a reference code ("STOCKHOLM ~SPOTIFY P1A2B3C4D5").
Cleaning is mechanical; merging chain branches is the explicit ALIASES table.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from . import config

_QUOTES = str.maketrans({"”": '"', "“": '"', "״": '"', "’": "'", "`": "'"})
# Legal suffix as its own word only ("בזק הוראת קבע" must keep its "בע").
_LEGAL_SUFFIX = re.compile(r'\s+(בע"מ|בע\?מ|בעמ|בע"|בע)\s*$')
# A trailing reference token (has a digit, ≥5 chars) — never the whole name
# ("2NDHAND" stays).
_REF_TOKEN = re.compile(r"\s+(?=[A-Z0-9#]*\d)[A-Z0-9#]{5,}$")
_ALIASES = [(re.compile(p, re.I), name) for p, name in config.ALIASES]
_MERCHANT_CAT = [(re.compile(p, re.I), c) for p, c in config.MERCHANT_CATEGORY]


def clean(raw: str) -> str:
    s = raw.translate(_QUOTES).replace("''", '"').strip()
    if "~" in s:  # foreign descriptor: "CITY ~NAME" — keep the side with letters
        left, right = (x.strip(" .") for x in s.split("~", 1))
        s = right if re.search(r"[A-Za-z]", right) else left
    s = s.lstrip(".").strip()
    if "*" in s and re.match(r"^[A-Za-z0-9 .\-]+\*", s):
        s = s.split("*", 1)[0].strip()  # "AMAZON PRIME*X1Y2Z3W4" → "AMAZON PRIME"
    for _ in range(2):
        s = _REF_TOKEN.sub("", s).strip()
    s = _LEGAL_SUFFIX.sub("", s).strip(" -")
    return re.sub(r"\s+", " ", s)


def display_name(raw: str) -> str:
    s = clean(raw)
    for rx, name in _ALIASES:
        if rx.search(s):
            return name
    return s


def categorize(txns) -> None:
    """Assign Txn.category in place (precedence documented in config.py)."""
    mine = config.user_categories()
    learned: dict[str, Counter] = defaultdict(Counter)
    for t in txns:
        c = config.BANK_CATEGORY.get(t.bank_category)
        if c:
            learned[t.name][c] += 1
    for t in txns:
        cat = mine.get(t.name)
        if cat is None:
            cat = next((c for rx, c in _MERCHANT_CAT if rx.search(t.name)), None)
        if cat is None:
            cat = config.BANK_CATEGORY.get(t.bank_category)
        if cat is None and learned.get(t.name):
            cat = learned[t.name].most_common(1)[0][0]
        if cat is None and t.orig_currency != "ILS":
            cat = "Travel"  # in-person purchase abroad with no bank category
        t.category = cat or "Other"
