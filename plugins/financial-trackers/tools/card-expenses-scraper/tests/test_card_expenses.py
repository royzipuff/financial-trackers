"""Offline gate: python3 -m pytest tests/ (from tools/card-expenses-scraper).

Runs on MADE-UP data (tests/make_fixtures.py writes the fixtures): two invented
cards, •1111 and •2222, Feb–Sep 2025 statements plus the open cycle."""
from __future__ import annotations

import copy
import json
import sys
from datetime import date
from pathlib import Path

import pytest

from card_expenses import config
from card_expenses.analyze import analyze, load_upcoming, spend_month, verify
from card_expenses.load import SnapshotError, bank_fx_rates, card_labels, checksum, load_snapshot
from card_expenses.normalize import display_name

FIXTURES = Path(__file__).parent / "fixtures"
FIX = FIXTURES / "card_snapshot_example.json"
BANK = FIXTURES / "bank_snapshot_example.json"
FX = {"USD": 3.7, "EUR": 4.0}   # the made-up bank snapshot's revaluation rates
USD = 3.65


@pytest.fixture(autouse=True)
def no_personal_categories(monkeypatch, tmp_path):
    """Tests never read the user's own my_categories.json."""
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)


@pytest.fixture
def loaded():
    return load_snapshot(FIX, FX)


@pytest.fixture
def out(loaded):
    snap, txns = loaded
    return analyze(snap, txns, FX, "test", USD, card_labels(snap), "fixture", upcoming=load_upcoming(BANK))


def flag(out, start):
    return next((f for f in out["insights"]["flags"] if f["title"].startswith(start)), None)


def test_fixtures_are_current():
    """The committed fixtures are what make_fixtures.py writes."""
    sys.path.insert(0, str(Path(__file__).parent))
    import make_fixtures
    cards, bank = make_fixtures.build()
    assert json.loads(FIX.read_text(encoding="utf-8")) == json.loads(json.dumps(cards, ensure_ascii=False))
    assert json.loads(BANK.read_text(encoding="utf-8")) == json.loads(json.dumps(bank, ensure_ascii=False))


def test_fixture_loads_all_nonzero_rows(loaded):
    snap, txns = loaded
    assert len(txns) == len(snap["rows"]) - 1   # the ₪0 waived card fee is dropped


def test_checksum_matches_the_extractor_polynomial():
    assert checksum("") == 0
    assert checksum("ab") == (97 * 31 + 98)


def test_expect_cksum_catches_a_mangled_join(tmp_path):
    bad = tmp_path / "out.json"
    bad.write_text(FIX.read_text(encoding="utf-8").replace("WOLT", "WOLF", 1), encoding="utf-8")
    good = checksum(FIX.read_text(encoding="utf-8").rstrip("\n"))
    with pytest.raises(SnapshotError, match="checksum"):
        load_snapshot(bad, FX, expect_cksum=good)


@pytest.mark.parametrize("raw,want", [
    ("STOCKHOLM ~SPOTIFY P1A2B3C4D5", "Spotify"),
    ("TORONTO ~2NDHAND", "2NDHAND"),             # not mistaken for a ref code
    ("בזק הוראת קבע", "בזק הוראת קבע"),               # "קבע" keeps its "בע"
    ("קפה השכונה בע?מ", "קפה השכונה"),
    ("מכולת הפינה בע”מ", "מכולת הפינה"),
    ('מכולת הפינה בע"מ', "מכולת הפינה"),
    ("STEAMGAMES.COM 1234567890", "Steam"),
    ("סופר - פארם דיזנגוף", "סופר-פארם"),
    ("LUXEMBOURG ~AMAZON PRIME*X1Y2Z3W4", "Amazon Prime"),
    ("AIRBNB * HM4ABCDEF", "Airbnb"),
])
def test_display_names(raw, want):
    assert display_name(raw) == want


def test_foreign_debits_are_converted_at_their_debit_currency(loaded):
    _, txns = loaded
    gbp = next(t for t in txns if t.raw_name == "LONDON ~MUSEUM SHOP")
    # bought in GBP, settled in USD — amt is USD, so the USD rate applies
    assert gbp.orig_currency == "GBP" and gbp.debit_currency == "USD"
    assert gbp.ils == round(51.2 * FX["USD"], 2)
    eur = next(t for t in txns if t.raw_name == "PARIS ~UNIQLO RIVOLI")
    assert eur.debit_currency == "EUR" and eur.ils == round(120.0 * FX["EUR"], 2)
    assert eur.category == "Clothing"
    cafe = next(t for t in txns if t.raw_name == "PARIS ~LE PETIT CAFE")
    assert cafe.category == "Travel"   # abroad, no bank category


def test_missing_fx_rate_fails_loudly():
    with pytest.raises(SnapshotError, match="no ILS rate"):
        load_snapshot(FIX, {"USD": 3.7})


def test_bank_snapshot_gives_the_fx_rates():
    rates, source = bank_fx_rates(BANK)
    assert rates == FX and "16/09/2025" in source


def test_no_bank_snapshot_means_no_rates(monkeypatch, tmp_path):
    from card_expenses import load
    monkeypatch.setattr(load, "BANK_SNAPSHOTS", tmp_path)
    rates, source = bank_fx_rates()
    assert rates == {} and "no bank snapshot" in source


def test_unreconciled_statement_fails(tmp_path):
    d = json.loads(FIX.read_text(encoding="utf-8"))
    d["statements"][0]["national_total"] += 500
    p = tmp_path / "out.json"
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(SnapshotError, match="reconcile"):
        load_snapshot(p, FX)


def test_spend_month():
    assert spend_month(date(2025, 11, 2)) == "2025-10"
    assert spend_month(date(2026, 1, 2)) == "2025-12"


def test_national_rows_sum_to_the_banks_statement_total(loaded):
    snap, txns = loaded
    for s in snap["statements"]:
        rows = sum(t.ils for t in txns if t.card == s["card"] and t.statement.isoformat() == s["stmt"] and t.src == "N")
        assert abs(rows - s["national_total"]) <= 50, s


def test_months_and_invariants(out):
    assert [m["label"] for m in out["months"]] == [
        "Mar 2025", "Apr 2025", "May 2025", "Jun 2025", "Jul 2025", "Aug 2025", "Sep 2025"]
    assert [m["partial"] for m in out["months"]] == [False] * 6 + [True]
    assert out["insights"]["closed_months"] == 6
    assert verify(out) == []
    may_1111 = next(r for r in out["months"][2]["reconciliation"] if r["card"] == "1111")
    assert may_1111["diff"] == 3.1   # a statement-level discount (statement of 02/06), within tolerance


def test_lookback_statements_are_not_analysed(loaded):
    snap, txns = loaded
    import card_expenses.analyze as A
    old = A.WINDOW
    try:
        A.WINDOW = 4
        o4 = analyze(snap, txns, FX, "test", USD, card_labels(snap), "fixture")
        assert [m["label"] for m in o4["months"] if not m["partial"]] == ["May 2025", "Jun 2025", "Jul 2025", "Aug 2025"]
        assert verify(o4) == []
    finally:
        A.WINDOW = old


def test_open_cycle_matches_the_upcoming_debit(out):
    o = out["months"][-1]
    up = load_upcoming(BANK)
    # •1111's Spotify was debited on its own on 05/09; the rest is due 02/10.
    assert o["by_card"]["1111"] == round(up["1111"]["amount"] + 21.9, 2)
    assert o["by_card"]["2222"] == up["2222"]["amount"]
    assert flag(out, "•") is None   # no "debit differs from the bank snapshot"


def test_a_different_upcoming_debit_is_flagged(loaded):
    snap, txns = loaded
    up = load_upcoming(BANK)
    up["2222"]["amount"] += 100
    o = analyze(snap, txns, FX, "test", USD, card_labels(snap), "fixture", upcoming=up)
    f = flag(o, "•2222's 02/10 debit differs")
    assert f and f["ils"] == -100


def test_verify_catches_a_broken_total(out):
    bad = copy.deepcopy(out)
    bad["months"][0]["total"] += 10
    assert any("Σ merchants" in e for e in verify(bad))


def test_refund_is_filed_with_its_original_charge(loaded, out):
    _, txns = loaded
    air = [t for t in txns if t.name == "Airbnb"]
    orig = next(t for t in air if t.amount == 2400)
    refunds = [t for t in air if t.amount < 0]
    assert len(refunds) == 2 and all("refund" in t.flags and t.statement == orig.statement for t in refunds)
    assert "refunded" in orig.flags
    apr = next(m for m in out["months"] if m["key"] == "2025-04")
    assert next(x for x in apr["merchants"] if x["name"] == "Airbnb")["ils"] == 0
    jun = next(m for m in out["months"] if m["key"] == "2025-06")
    assert all(x["name"] != "Airbnb" for x in jun["merchants"])        # nothing left where the refund was booked
    assert "Airbnb" not in (flag(out, "Large") or {}).get("detail", "")  # a refunded charge is not a one-off


def test_unmatched_refund_stays_and_is_flagged(out):
    f = flag(out, "Refunds without")
    assert f and "ZARA DIZENGOFF" in f["detail"] and f["ils"] == -600


def test_recurring_and_commitments(out):
    rec = out["insights"]["recurring"]
    kinds = {(r["kind"], r["name"]) for r in rec}
    assert ("standing_order", "בזק הוראת קבע") in kinds
    assert {("subscription", "Netflix"), ("subscription", "Spotify")} <= kinds
    assert [r["name"] for r in rec if r["kind"] == "installment"] == ["IKEA"]   # KSP finished in April
    ikea = next(r for r in rec if r["name"] == "IKEA")
    assert ikea["note"].startswith("payment 7/12; 5 left")
    assert ("habit", "שופרסל") in kinds
    kpi = next(k for k in out["insights"]["kpis"] if k["label"] == "Card commitments")
    assert kpi["value"] == round(99.9 + 54.9 + 21.9 + 300, 2)


def test_insights_flags(out):
    ins = out["insights"]
    assert ins["window"] == "Mar–Aug 2025"
    assert all(len(t["monthly"]) == 6 for t in ins["top_merchants"])
    assert flag(out, "Bit transfers")["ils"] == 800          # the lookback month's ₪250 is outside the window
    assert flag(out, "Frequent small charges: Steam")
    assert flag(out, "בזק הוראת קבע jumped to ₪260 (current cycle)")
    assert "מחסני חשמל ₪3,200" in flag(out, "Large")["detail"]
    assert flag(out, "Jun 2025 was a heavy month")
    assert "ארומה תל אביב ₪38 ×2" in flag(out, "Same merchant")["detail"]
    one_by_one = flag(out, "Online charges leave")
    assert one_by_one["ils"] > 0 and "•1111" in one_by_one["detail"] and "•2222" not in one_by_one["detail"]


def test_installments_are_not_reported_as_duplicates(out):
    dup = flag(out, "Same merchant")
    assert dup is None or "IKEA" not in dup["detail"]


def test_budget_block(out):
    b = out["budget"]
    assert b["months"] == 6 and b["window"] == "Mar 2025 – Aug 2025"
    closed = [m for m in out["months"] if not m["partial"]]
    assert abs(b["card_monthly"] * 6 - sum(m["total"] for m in closed)) < 0.2
    assert abs(b["routine_monthly"] + sum(b["lumpy_monthly"].values()) - b["card_monthly"]) < 0.05
    assert b["lumpy_monthly"]["bit_transfers"] == round(800 / 6, 2)
    assert b["lumpy_monthly"]["one_offs"] == round(3200 / 6, 2)
    assert b["lumpy_monthly"]["travel"] > 0 and b["lumpy_monthly"]["installments"] > 0


def test_my_categories_file_wins(monkeypatch, tmp_path):
    (tmp_path / "my_categories.json").write_text(json.dumps({"פז": "Car (mine)"}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    _, txns = load_snapshot(FIX, FX)
    assert {t.category for t in txns if t.name == "פז"} == {"Car (mine)"}


def test_my_categories_file_must_be_an_object(monkeypatch, tmp_path):
    (tmp_path / "my_categories.json").write_text("[1, 2]", encoding="utf-8")
    monkeypatch.setattr(config, "project_root", lambda: tmp_path)
    with pytest.raises(ValueError, match="my_categories.json"):
        config.user_categories()


def test_build_writes_json_and_markdown(tmp_path):
    from card_expenses.cli import main
    text = FIX.read_text(encoding="utf-8").rstrip("\n")
    out_dir = tmp_path / "cards"
    assert main(["build", str(FIX), "--rate", str(USD), "--bank-snapshot", str(BANK), "--out-dir", str(out_dir),
                 "--expect-len", str(len(text)), "--expect-cksum", str(checksum(text))]) == 0
    o = json.loads((out_dir / "card_expenses_SEP2025.json").read_text(encoding="utf-8"))
    assert o["usd_ils"] == USD and o["usd_source"] == "--rate" and verify(o) == []
    md = (out_dir / "card_expenses_SEP2025.md").read_text(encoding="utf-8")
    assert "## Monthly budget" in md and "USD column @ 3.65 (--rate)" in md and "Mastercard •1111" in md


def test_build_check_writes_nothing(tmp_path):
    from card_expenses.cli import main
    out_dir = tmp_path / "cards"
    assert main(["build", str(FIX), "--rate", str(USD), "--bank-snapshot", str(BANK), "--out-dir", str(out_dir),
                 "--check"]) == 0
    assert not out_dir.exists()


def test_fetch_moves_the_download_and_checks_it(tmp_path):
    from card_expenses.cli import main
    dl = tmp_path / "Downloads"
    dl.mkdir()
    text = FIX.read_text(encoding="utf-8").rstrip("\n")
    (dl / "card_snapshot_16092025 (1).json").write_text(text, encoding="utf-8")  # Chrome's de-dup name
    out = tmp_path / "out.json"
    assert main(["fetch", "--downloads", str(dl), "-o", str(out), "--wait", "0",
                 "--expect-len", str(len(text)), "--expect-cksum", "1"]) == 2   # wrong checksum → refuse
    assert not out.exists() and any(dl.iterdir())                              # nothing moved
    assert main(["fetch", "--downloads", str(dl), "-o", str(out),
                 "--expect-len", str(len(text)), "--expect-cksum", str(checksum(text))]) == 0
    assert out.read_text(encoding="utf-8") == text and not any(dl.iterdir())    # moved, not copied
