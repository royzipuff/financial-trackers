"""Markdown rendering of the analysis (same figures as the JSON)."""
from __future__ import annotations

from pathlib import Path

from .analyze import LARGE_ONE_OFF


def _ils(x: float) -> str:
    return f"₪{x:,.0f}"


def _usd(x: float, rate: float) -> str:
    return f"${x / rate:,.0f}"


def write_markdown(out: dict, path: Path) -> None:
    rate = out["usd_ils"]
    ins = out["insights"]
    closed = [m for m in out["months"] if not m["partial"]]
    L = [f"# Credit-Card Expenses — {ins['window']} (snapshot {out['generated']})", "",
         f"> Bank Hapoalim, cards {', '.join(c['label'] for c in out['cards'])}. Months are spend months "
         f"(a statement debited on the 2nd covers the month before). Foreign charges converted at "
         f"{', '.join(f'{k} {v}' for k, v in out['fx'].items() if k != 'source')} — {out['fx']['source']}. "
         f"USD column @ {rate}" + (f" ({out['usd_source']})" if out.get("usd_source") else "") +
         ". Derived output: regenerate with `/hapoalim-cc-analysis`.", "",
         "## Headline", "", "| Metric | ILS | USD | Detail |", "|---|---:|---:|---|"]
    for k in ins["kpis"]:
        L.append(f"| {k['label']} | {_ils(k['value'])} | {_usd(k['value'], rate)} | {k['detail']} |")

    b = out.get("budget")
    if b:
        L += ["", f"## Monthly budget ({b['window']}, {b['months']} closed months)", "",
              "| Part | ILS / month | USD / month |", "|---|---:|---:|",
              f"| **All card spend** | **{_ils(b['card_monthly'])}** | **{_usd(b['card_monthly'], rate)}** |",
              f"| Routine | {_ils(b['routine_monthly'])} | {_usd(b['routine_monthly'], rate)} |"]
        names = {"travel": "Travel", "one_offs": f"One-offs (single charges ≥ {_ils(LARGE_ONE_OFF)})",
                 "installments": "Installments", "bit_transfers": "Bit transfers"}
        for k, v in b["lumpy_monthly"].items():
            L.append(f"| {names.get(k, k)} | {_ils(v)} | {_usd(v, rate)} |")
        if b.get("fx_settled_monthly"):
            L.append(f"| *of which settled in EUR/USD* | {_ils(b['fx_settled_monthly'])} | "
                     f"{_usd(b['fx_settled_monthly'], rate)} |")

    L += ["", "## Flags", "", "| Severity | Flag | Detail |", "|---|---|---|"]
    icon = {"high": "🔴", "medium": "🟡", "info": "🔵"}
    for f in ins["flags"]:
        L.append(f"| {icon[f['severity']]} {f['severity']} | {f['title']} | {f['detail']} |")

    L += ["", "## By month", "", "| Month | Statement | •" + " | •".join(c["suffix"] for c in out["cards"]) +
          " | Total ILS | Total USD | Charges |", "|---|---|" + "---:|" * (len(out["cards"]) + 3)]
    for m in out["months"]:
        cards = " | ".join(_ils(m["by_card"].get(c["suffix"], 0)) for c in out["cards"])
        tag = " *(open, partial)*" if m["partial"] else ""
        L.append(f"| {m['label']}{tag} | {m['statement']} | {cards} | **{_ils(m['total'])}** | "
                 f"{_usd(m['total'], rate)} | {m['n']} |")

    hdr = " | ".join(m["label"] for m in closed)
    L += ["", f"## Top merchants ({ins['window']})", "", f"| Merchant | Category | Total | Share | {hdr} |",
          "|---|---|---:|---:|" + "---:|" * len(closed)]
    for t in ins["top_merchants"]:
        L.append(f"| {t['name']} | {t['category']} | {_ils(t['ils'])} | {t['share']:.1%} | " +
                 " | ".join(_ils(v) for v in t["monthly"]) + " |")

    arrow = {"up": "↑", "down": "↓", "flat": "→"}
    L += ["", "## Categories", "", f"| Category | Total | Share | {hdr} | Trend |",
          "|---|---:|---:|" + "---:|" * len(closed) + ":-:|"]
    for c in ins["categories"]:
        L.append(f"| {c['name']} | {_ils(c['ils'])} | {c['share']:.1%} | " +
                 " | ".join(_ils(v) for v in c["monthly"]) + f" | {arrow[c['trend']]} |")

    L += ["", "## Recurring", "", "| Name | Kind | Card | Monthly avg | Months | Last | Note |",
          "|---|---|---|---:|:-:|---:|---|"]
    for r in ins["recurring"]:
        L.append(f"| {r['name']} | {r['kind'].replace('_', ' ')} | •{r['card']} | {_ils(r['monthly_avg'])} | "
                 f"{r['months_present']} | {_ils(r['last_amount'])} | {r['note']} |")

    for m in out["months"]:
        L += ["", f"## {m['label']}{' (open cycle, partial)' if m['partial'] else ''} — {_ils(m['total'])} / "
                  f"{_usd(m['total'], rate)}", "", "| Merchant | Category | ILS | Charges |", "|---|---|---:|:-:|"]
        for x in m["merchants"]:
            L.append(f"| {x['name']} | {x['category']} | {_ils(x['ils'])} | {x['n']} |")
        rec = "; ".join(f"•{r['card']} bank {_ils(r['bank_national_total'])} vs rows {_ils(r['national_sum'])} "
                        f"(diff {r['diff']:+,.2f})" for r in m["reconciliation"])
        L += ["", f"> Reconciliation: {rec}"]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
