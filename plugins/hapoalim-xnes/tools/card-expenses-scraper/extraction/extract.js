/*
 * Bank Hapoalim — credit-card transaction extractor.  STRATEGY = "network"
 *
 * Injected into the LOGGED-IN Hapoalim portal via the Chrome MCP `javascript_tool`
 * (action: "javascript_exec"). Reads every card's transactions for the last
 * STATEMENTS closed statements plus the open (current) cycle, from the bank's own
 * JSON API, and parks a compact JSON snapshot on window.__CC_SNAPSHOT__.
 *
 * Saves the snapshot as one browser download (~/Downloads/card_snapshot_DDMMYYYY.json,
 * picked up by `python3 -m card_expenses fetch`) and returns
 * {len, cksum, n, chunks, parts, saved, statements}. Fallback when the download
 * is blocked: pull window.__CC_CHUNKS__ (≤900-char strings) ten at a time, save
 * each pull as a part file, then `python3 -m card_expenses join` (checks every
 * part). Site map + the transfer recipe: SELECTORS.md.
 *
 * Read-only. Card identifiers needed to build the request URLs are used in-page
 * only; the snapshot carries the 4-digit suffix and nothing else.
 */
(async function () {
  "use strict";

  // 6 analysed months + 2 lookback statements, read only so a
  // refund can be filed with its original charge (card_expenses.load.pair_refunds;
  // the analysis drops the lookback months afterwards).
  const STATEMENTS = 8;
  const INCLUDE_CURRENT = true;   // also read the open cycle (partial month)
  // Save the snapshot as a file in ~/Downloads (one browser download, which the
  // user approves). `python3 -m card_expenses fetch` picks it up. Set
  // false to fall back to the 900-char slice transfer.
  const SAVE_FILE = true;
  const ORIGIN = "https://login.bankhapoalim.co.il";

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const r2 = (n) => (n == null || isNaN(n) ? 0 : Math.round(n * 100) / 100);
  const iso = (s) => {
    s = String(s || "");
    return s.length === 8 ? s.slice(0, 4) + "-" + s.slice(4, 6) + "-" + s.slice(6, 8) : "";
  };
  const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();

  async function getJSON(url) {
    const res = await fetch(url, { credentials: "include", headers: { Accept: "application/json" } });
    if (!res.ok) throw new Error("HTTP " + res.status + " on " + url.split("?")[0]);
    const t = await res.text();
    return t ? JSON.parse(t) : {};
  }

  // ── API base + accounts ─────────────────────────────────────────────────
  const deadline = Date.now() + 25000;
  while (!(window.bnhpApp && window.bnhpApp.restContext) && Date.now() < deadline) await sleep(250);
  if (!(window.bnhpApp && window.bnhpApp.restContext)) throw new Error("not on the logged-in portal");
  const api = ORIGIN + "/" + window.bnhpApp.restContext.slice(1);

  const accRaw = await getJSON(ORIGIN + "/ServerServices/general/accounts");
  const accounts = (Array.isArray(accRaw) ? accRaw : accRaw.accounts || [])
    .filter((a) => a.accountClosingReasonCode === 0)
    .map((a) => `${a.bankNumber}-${a.branchNumber}-${a.accountNumber}`);

  // Statement dates: newest closed statement from the "previous" totals, then
  // step back one month at a time (Hapoalim debits on a fixed day of month).
  function stepBack(yyyymmdd, k) {
    const y = +yyyymmdd.slice(0, 4), m = +yyyymmdd.slice(4, 6) - 1, d = yyyymmdd.slice(6, 8);
    const dt = new Date(y, m - k, 1);
    return dt.getFullYear() + String(dt.getMonth() + 1).padStart(2, "0") + d;
  }

  // Closed statements are keyed by `statementDate`; the open cycle by `debitDate`
  // (an empty statementDate on the open cycle kills the request).
  function txUrl(acc, ident, type, date, ecd) {
    const p = new URLSearchParams();
    p.set("accountId", acc);
    p.set("cardSuffix", ident.cardSuffix);
    p.set("cardIssuingSPCode", ident.cardIssuingSPCode);
    p.set("cardIdServiceProvider", ident.cardIdServiceProvider);
    p.set("transactionsType", type);
    p.set("totalInd", "1");
    p.set(type === "current" ? "debitDate" : "statementDate", date);
    p.set("eventCurrencyDescription", String(ecd));
    p.set("debitEventOrigin", "1");
    p.set("offset", "0");
    p.set("limit", "500");
    if (ident.cardIdHapoalim != null) p.set("cardIdHapoalim", ident.cardIdHapoalim);
    p.set("lang", "he");
    return api + "/cards/transactions?" + p.toString();
  }

  // `onlyDate` (open cycle): keep only the groups debited on the date fetched, so
  // per-date fetches never overlap. No row-level dedupe — identical charges on one
  // day (three identical small purchases) are real and must all count.
  function rows(card, stmtIso, cycle, data, onlyDate) {
    const c = data.card || {};
    const out = [];
    let natTotal = 0, natSum = 0;
    for (const [src, groups] of [["N", c.nationalTransactions || []], ["I", c.internationalTransactions || []]]) {
      for (const g of groups) {
        const tt = g.transactionsTotal || {};
        if (onlyDate && String(tt.debitDate) !== onlyDate) continue;
        if (src === "N") natTotal += (cycle === "current" ? tt.currentAmount : tt.previousAmount) || 0;
        for (const d of g.transactionsDetails || []) {
          const md = d.merchantDetails || {};
          const ca = d.currencyAmount || {};
          const amt = r2(ca.amount || 0);
          // `amt` is in the DEBIT currency, not always ILS: foreign charges settle
          // in EUR/USD (from the FX sub-account), and a GBP purchase may settle in
          // USD. Record the debit-currency code; the builder converts to ILS.
          const dc = ca.currencyCode == null ? 0 : ca.currencyCode;
          currencyCodes[dc] = clean(ca.currencyDescription);
          if (src === "N") natSum += amt;
          out.push({
            card, cycle, stmt: stmtIso, src,
            ev: iso(d.eventDate), dd: iso(d.debitDate),
            m: clean(md.merchantName), cat: clean(md.merchantCategoryDescription),
            amt, oamt: r2(d.originalAmount), ocur: clean(d.eventCurrencyDescription) || "ILS",
            type: clean(d.creditTransactionType),
            pn: d.paymentNumber || 0, pt: d.paymentsNumber || 0,
            ref: String(d.transactionIndexNumber || "") + ":" + String(d.transactionRreferance || ""),
            note: clean(d.comment), dcur: dc,
          });
        }
      }
    }
    return { out, natTotal: r2(natTotal), natSum: r2(natSum) };
  }

  const transactions = [];
  const statements = [];
  const currencyCodes = {}; // debit-currency code → bank's Hebrew description
  for (const acc of accounts) {
    const prev = await getJSON(api + "/cards/transactions-totals?accountId=" + acc + "&transactionsType=previous&lang=he");
    const curr = await getJSON(api + "/cards/transactions-totals?accountId=" + acc + "&transactionsType=current&lang=he");
    for (const c of prev.cards || []) {
      const ident = c.cardIdentification || {};
      const suffix = ident.cardSuffix;
      const label = (ident.cardVendorProductName || "Card") + " •" + suffix;
      const natRows = (c.cardBookedBalances && c.cardBookedBalances.nationalTransactionsTotal) || [];
      const newest = natRows.map((x) => String(x.statementDate || x.debitDate)).sort().pop();
      const ecdPrev = natRows.length ? natRows[0].eventCurrencyDescription : null;
      const jobs = [];
      if (newest) for (let k = 0; k < STATEMENTS; k++) jobs.push(["previous", stepBack(newest, k), ecdPrev]);
      if (INCLUDE_CURRENT) {
        // The open cycle has one totals row per debit date: the statement debit
        // (debitedInd false) plus online charges already debited one by one
        // (debitedInd true, e.g. streaming subscriptions on some cards). Each date is fetched
        // separately and filed under the open statement.
        const cc = (curr.cards || []).find((x) => x.cardIdentification && x.cardIdentification.cardSuffix === suffix);
        const cb = (cc && cc.cardBookedBalances) || {};
        const cRows = (cb.nationalTransactionsTotal || []).concat(cb.internationalTransactionsTotal || [])
          .filter((x) => x.currentAmount);
        // The open statement's debit date. Early in a cycle there may be no
        // undebited national row yet; fall back to the next statement after the
        // newest closed one, so open-cycle rows never land in a closed month.
        // The next statement after the newest closed one comes first: a single
        // undebited online charge due on its own earlier date would otherwise
        // become the open statement and file the whole open cycle under the
        // closed month.
        const up = (newest ? stepBack(newest, -1) : undefined) ||
          (cb.nationalTransactionsTotal || []).filter((x) => x.debitedInd === false)
            .map((x) => String(x.debitDate)).sort()[0];
        const dates = [...new Set(cRows.map((x) => String(x.debitDate)))].sort();
        for (const dd of dates) {
          const row = cRows.find((x) => String(x.debitDate) === dd);
          jobs.push(["current", dd, row.eventCurrencyDescription, up || dd]);
        }
      }
      for (const [type, date, ecd, stmtOverride] of jobs) {
        const data = await getJSON(txUrl(acc, ident, type, date, ecd));
        const stmtIso = iso(stmtOverride || date);
        const r = rows(suffix, stmtIso, type, data, type === "current" ? date : null);
        const fresh = r.out;
        transactions.push(...fresh);
        const prevSt = statements.find((x) => x.card === suffix && x.stmt === stmtIso);
        if (prevSt) {           // a further debit date of the open cycle
          prevSt.n += fresh.length;
          prevSt.national_sum = r2(prevSt.national_sum + fresh.filter((x) => x.src === "N").reduce((t, x) => t + x.amt, 0));
          prevSt.national_total = r2(prevSt.national_total + r.natTotal);
          await sleep(300);
          continue;
        }
        statements.push({
          card: suffix, label, cycle: type, stmt: stmtIso,
          national_total: r.natTotal,
          national_sum: r2(fresh.filter((x) => x.src === "N").reduce((t, x) => t + x.amt, 0)),
          international_sum: r2(r.out.filter((x) => x.src === "I").reduce((s, x) => s + x.amt, 0)),
          n: fresh.length,
        });
        await sleep(300);
      }
    }
  }

  const d = new Date();
  const p2 = (n) => String(n).padStart(2, "0");
  const dmy = p2(d.getDate()) + "/" + p2(d.getMonth() + 1) + "/" + d.getFullYear();
  // Compact columnar form (~3× smaller than objects — it has to cross the
  // javascript_tool return cap in slices). Defaults are blanked: dd only for
  // international rows, oamt/ocur only for foreign currency, type only when not
  // a regular charge. `s` indexes into `statements`.
  const sidx = {};
  statements.forEach((x, i) => (sidx[x.card + "|" + x.stmt] = i));
  const cols = ["s", "src", "ev", "dd", "m", "cat", "amt", "oamt", "ocur", "type", "pn", "pt", "ref", "note", "dcur"];
  const ymd = (x) => x.replace(/-/g, "");
  const crow = (t) => [
    sidx[t.card + "|" + t.stmt], t.src, ymd(t.ev), (t.src === "I" || t.dd !== t.stmt) ? ymd(t.dd) : "", t.m, t.cat, t.amt,
    t.ocur !== "ILS" ? t.oamt : 0, t.ocur !== "ILS" ? t.ocur : "",
    t.type === "עסקה רגילה" ? "" : t.type, t.pn, t.pt, t.ref.split(":")[0], t.note, t.dcur,
  ];
  const snapshot = {
    source: "Bank Hapoalim cards",
    snapshot_date: dmy,
    snapshot_time: dmy + ", at " + p2(d.getHours()) + ":" + p2(d.getMinutes()),
    statements,
    currency_codes: currencyCodes,
    cols,
    rows: transactions.map(crow),
  };
  const s = JSON.stringify(snapshot);
  window.__CC_SNAPSHOT__ = s;
  const chunks = [];
  for (let i = 0; i < s.length; i += 900) chunks.push(s.slice(i, i + 900));
  window.__CC_CHUNKS__ = chunks;
  const ck = (x) => { let c = 0; for (const ch of x) c = (c * 31 + ch.codePointAt(0)) % 4294967296; return c; };
  const cs = ck(s);
  // Per-part checks: a part = 10 chunks = one javascript_tool pull. Hand them to
  // `python3 -m card_expenses join --parts …` so a bad copy is pinned to its part.
  const parts = [];
  for (let i = 0; i < chunks.length; i += 10) {
    const p = chunks.slice(i, i + 10).join("");
    parts.push(p.length + ":" + ck(p));
  }
  window.__CC_PARTS__ = parts.join(",");
  let saved = null;
  if (SAVE_FILE) {
    saved = "card_snapshot_" + dmy.replace(/\//g, "") + ".json";
    const url = URL.createObjectURL(new Blob([s], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = saved;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }
  return JSON.stringify({ len: s.length, cksum: cs, n: transactions.length, chunks: chunks.length, parts: parts.join(","), saved,
    statements: statements.map((x) => x.card + " " + x.cycle + " " + x.stmt + " nat " + x.national_sum + "/" + x.national_total + " int " + x.international_sum + " n" + x.n) });
})();
