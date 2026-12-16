/*
 * Bank Hapoalim — page extractor.  STRATEGY = "network"
 *
 * Injected into the LOGGED-IN Hapoalim portal via the Chrome MCP `javascript_tool`
 * (action: "javascript_exec"). It reads balances from the bank's own JSON API and
 * returns the canonical JSON snapshot the Python writer consumes.
 *
 * ── How to run ────────────────────────────────────────────────────────────
 *   1. You log in to https://login.bankhapoalim.co.il/ (handling OTP/2FA) and
 *      land on the account dashboard.
 *   2. I run this whole file via javascript_tool; it returns a JSON string
 *      (or parks it on window.__HP_SNAPSHOT__ if it exceeds the return cap).
 *   3. I save that JSON and feed it to:  python3 -m bank_hapoalim_scraper build <json>
 *
 * ── Why network, not DOM ──────────────────────────────────────────────────
 * The dashboard is a single-page app; balances come from JSON endpoints under a
 * runtime-discovered `restContext` base. Reading the API is exact and avoids
 * scraping formatted/localized DOM text.
 *
 * ── Auth ──────────────────────────────────────────────────────────────────
 * Cookie-based session — the app is already logged in, so `credentials:"include"`
 * on each fetch rides the session cookies. No token is read, stored, or printed.
 * (Any POST endpoint discovered in Phase 0 needs the XSRF double-submit token:
 * read `XSRF-TOKEN` from document.cookie and echo it in an `X-XSRF-TOKEN` header.)
 *
 * ── Scope ─────────────────────────────────────────────────────────────────
 * Balances/status only: ILS current-account balance, foreign-currency (מט"ח)
 * sub-balances, the dashboard credit-card upcoming-charge summary, and the
 * mortgage balance. No transactions. See SELECTORS.md for endpoint mapping and Phase-0 discovery.
 */
(async function () {
  "use strict";

  const ORIGIN = "https://login.bankhapoalim.co.il";
  const APP_TIMEOUT_MS = 25000;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const r2 = (n) => (n == null || isNaN(n) ? 0 : Math.round(n * 100) / 100);
  // YYYYMMDD → DD/MM/YYYY (bank date format → snapshot format).
  const fmtDMY = (s) =>
    s && String(s).length === 8
      ? `${String(s).slice(6, 8)}/${String(s).slice(4, 6)}/${String(s).slice(0, 4)}`
      : (s || "");

  async function getJSON(url) {
    const res = await fetch(url, {
      credentials: "include",
      headers: { Accept: "application/json" },
    });
    if (!res.ok) throw new Error("HTTP " + res.status + " for " + url);
    return res.json();
  }

  // ── 1. Discover the restContext API base ──────────────────────────────────
  async function getApiBase() {
    const deadline = Date.now() + APP_TIMEOUT_MS;
    while (!(window.bnhpApp && window.bnhpApp.restContext) && Date.now() < deadline) {
      await sleep(250);
    }
    if (!(window.bnhpApp && window.bnhpApp.restContext)) {
      throw new Error(
        "app: window.bnhpApp.restContext not present in " + APP_TIMEOUT_MS +
        "ms. Make sure you are on the logged-in dashboard, then re-run."
      );
    }
    // restContext carries a leading char (slash); drop it, per israeli-bank-scrapers.
    return ORIGIN + "/" + window.bnhpApp.restContext.slice(1);
  }

  // ── 2. Accounts ───────────────────────────────────────────────────────────
  async function getAccounts() {
    const data = await getJSON(ORIGIN + "/ServerServices/general/accounts");
    const list = Array.isArray(data) ? data : (data && data.accounts) || [];
    return list
      .filter((a) => a.accountClosingReasonCode === 0)
      .map((a) => ({
        id: `${a.bankNumber}-${a.branchNumber}-${a.accountNumber}`,
        raw: a,
      }));
  }

  // ── 3. ILS balance ─────────────────────────────────────────────────────────
  async function getBalance(api, accountId) {
    const url =
      api + "/current-account/composite/balanceAndCreditLimit" +
      "?accountId=" + encodeURIComponent(accountId) + "&view=details&lang=he";
    const b = await getJSON(url);
    return {
      current_balance: r2(b.currentBalance),
      withdrawal_balance: r2(b.withdrawalBalance),
      credit_limit: r2(b.creditLimitAmount),
    };
  }

  // ── 4. Foreign-currency balances (מט"ח) ──────────────────────────────────
  // The FX current-account view returns `balancesAndLimitsDataList[]`: one entry
  // per currency sub-account with a numeric `currencyCode` + `currentBalance`,
  // plus a `revaluatedCurrentBalance[]` cross-rate table we use to resolve the
  // SWIFT code (the entry whose revaluationCurrencyCode == the account's own).
  // NOTE: `type=business` is the value the app used when this was mapped; some
  // FX accounts may use a different `type` — see SELECTORS.md.
  async function getForeignBalances(api, accountId) {
    let data;
    try {
      data = await getJSON(
        api + "/foreign-currency/transactions?accountId=" +
        encodeURIComponent(accountId) + "&type=business&lang=he"
      );
    } catch (e) {
      return []; // FX view not available for this account
    }
    const list = (data && data.balancesAndLimitsDataList) || [];
    const out = [];
    for (const x of list) {
      if (!x.currentBalance) continue; // skip zero-balance currency accounts
      let swift = null,
        ils = 0;
      if (Array.isArray(x.revaluatedCurrentBalance)) {
        const self = x.revaluatedCurrentBalance.find(
          (rv) => rv.revaluationCurrencyCode === x.currencyCode
        );
        swift = self ? self.currencySwiftDescription : null;
        // ILS revaluation: the cross-rate entry tagged ILS (SWIFT) / code 1.
        const ilsRv = x.revaluatedCurrentBalance.find(
          (rv) => rv.currencySwiftDescription === "ILS" || rv.revaluationCurrencyCode === 1
        );
        ils = ilsRv ? ilsRv.revaluatedCurrentBalance : 0;
      }
      out.push({
        currency: swift || "CUR" + x.currencyCode,
        balance: r2(x.currentBalance),
        balance_ils: r2(ils),
      });
    }
    return out;
  }

  // ── 5. Card upcoming-charge summary ───────────────────────────────────────
  // `cards/transactions-totals` returns `cards[]`; each card's
  // `cardBookedBalances` has `nationalTransactionsTotal[]` (NIS charges) +
  // `internationalTransactionsTotal[]` (foreign), one row per debit date. The
  // UPCOMING charge is the NIS row(s) with `debitedInd === false` (future debit),
  // plus not-yet-debited shekel rows of `internationalTransactionsTotal` (the
  // national total alone understates the debit on cards with online charges).
  // Read from `nationalTransactionsTotal` — it is shekel by definition — because
  // the per-row `eventCurrencyDescription` is inconsistent across cards
  // ("NIS" on one, "ILS" on another). We sum the upcoming NIS charge(s) per card
  // and take the nearest debit date.
  async function getCards(api, accountId) {
    let data;
    try {
      data = await getJSON(
        api + "/cards/transactions-totals?accountId=" +
        encodeURIComponent(accountId) + "&transactionsType=current&lang=he"
      );
    } catch (e) {
      return [];
    }
    const cards = (data && data.cards) || [];
    const out = [];
    const open = (x) => x.debitedInd === false && x.currentAmount;
    for (const c of cards) {
      const id = c.cardIdentification || {};
      const bal = c.cardBookedBalances || {};
      const upcoming = (bal.nationalTransactionsTotal || []).filter(open);
      // Online / international charges billed in SHEKELS that have not been
      // debited yet. On some cards they settle on the statement date on top of
      // the national total; on others they debit one by one and are normally
      // already gone. Foreign-currency rows (currencyCode ≠ 0)
      // settle from the FX sub-account, so they are not part of the NIS charge.
      const online = (bal.internationalTransactionsTotal || []).filter(
        (x) => open(x) && (x.currencyCode || 0) === 0
      );
      if (!upcoming.length && !online.length) continue;
      const nat = upcoming.reduce((s, x) => s + (x.currentAmount || 0), 0);
      const onl = online.reduce((s, x) => s + (x.currentAmount || 0), 0);
      const date = upcoming.concat(online).map((x) => String(x.debitDate)).sort()[0];
      out.push({
        label: (id.cardVendorProductName || "Card") + " •" + (id.cardSuffix || id.nickName || ""),
        upcoming_charge: r2(nat + onl),
        national_charge: r2(nat),
        online_charge: r2(onl),
        debit_date: fmtDMY(date),
        currency: "ILS",
      });
    }
    return out;
  }

  // ── 6. Mortgage ───────────────────────────────────────────────────────────
  // `credit-and-mortgage/mortgages` returns the account's mortgage: a top-level
  // `revaluedBalance` (the balance the "ההלוואות והמשכנתא שלי" page shows),
  // `validityDate`, `paymentAmount`, and `data[]`, one entry per track with its
  // own `revaluedBalance`, `paymentAmount`, interest type and end date.
  // `mortgages/totals` adds `removalBalanceTotalAmt`, the full-repayment figure.
  // Returns null when the account has no mortgage or the view is unavailable.
  async function getMortgage(api, accountId) {
    const q = "?accountId=" + encodeURIComponent(accountId) + "&lang=he";
    let m;
    try {
      m = await getJSON(api + "/credit-and-mortgage/mortgages" + q);
    } catch (e) {
      return null;
    }
    const tracks = (m && m.data) || [];
    if (!tracks.length) return null;
    let payoff = 0;
    try {
      const t = await getJSON(api + "/credit-and-mortgage/mortgages/totals" + q);
      payoff = (t && t.removalBalanceTotalAmt) || 0;
    } catch (e) {}
    const loans = tracks.map((d) => {
      const sub = (d.subLoanData || [])[0] || {};
      return {
        balance: r2(d.revaluedBalance),
        monthly_payment: r2(d.paymentAmount),
        interest_type: d.interestTypeDescription || "",
        linkage: d.linkageTypeDescription || "",
        rate: sub.validityInterestRate == null ? null : sub.validityInterestRate,
        end_date: fmtDMY(d.calculatedEndDate),
      };
    });
    return {
      // The sum of the tracks; the bank's own top-level total is kept for the check.
      balance: r2(loans.reduce((s, x) => s + x.balance, 0)),
      bank_total: r2(m.revaluedBalance),
      payoff_balance: r2(payoff),
      monthly_payment: r2(m.paymentAmount),
      arrears: r2(m.arrearsAmount),
      as_of: fmtDMY(m.validityDate),
      loans,
    };
  }

  // ── Assemble ────────────────────────────────────────────────────────────
  const api = await getApiBase();
  const accts = await getAccounts();

  const accounts = [];
  for (const a of accts) {
    const bal = await getBalance(api, a.id);
    const foreign_balances = await getForeignBalances(api, a.id);
    accounts.push({
      account_id: a.id,
      currency: "ILS",
      current_balance: bal.current_balance,
      withdrawal_balance: bal.withdrawal_balance,
      credit_limit: bal.credit_limit,
      foreign_balances,
    });
  }

  const cards = [];
  for (const a of accts) {
    cards.push(...(await getCards(api, a.id)));
  }

  // One mortgage per household: the first account that carries one.
  let mortgage = null;
  for (const a of accts) {
    mortgage = await getMortgage(api, a.id);
    if (mortgage) break;
  }

  // Stamp date/time from the local clock (DD/MM/YYYY, HH:MM).
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  const dmy = `${pad(now.getDate())}/${pad(now.getMonth() + 1)}/${now.getFullYear()}`;
  const hm = `${pad(now.getHours())}:${pad(now.getMinutes())}`;

  const snapshot = {
    bank_name: "Bank Hapoalim",
    snapshot_date: dmy,
    snapshot_time: `${dmy}, at ${hm}`,
    accounts,
    cards,
  };
  if (mortgage) snapshot.mortgage = mortgage;

  const out = JSON.stringify(snapshot);
  // Park for slice-retrieval if the string exceeds the ~1KB javascript_tool cap.
  window.__HP_SNAPSHOT__ = out;
  // One browser download, like the other scrapers:
  // python3 tools/scraper_fetch.py hapoalim_snapshot -o extraction/out.json --expect-len … --expect-cksum …
  let cs = 0;
  for (const ch of out) cs = (cs * 31 + ch.codePointAt(0)) % 4294967296;
  const fileName = "hapoalim_snapshot_" + dmy.replace(/\//g, "") + ".json";
  {
    const url = URL.createObjectURL(new Blob([out], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }
  return JSON.stringify({ len: out.length, cksum: cs, accounts: accounts.length, cards: cards.length, saved: fileName });
})();
