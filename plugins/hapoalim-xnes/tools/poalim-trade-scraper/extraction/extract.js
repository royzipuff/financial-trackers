/*
 * Poalim MyTrade (Bank Hapoalim securities site) — page extractor.
 * STRATEGY = "network" (mapped 12/11/2026). See SELECTORS.md.
 *
 * Injected into the LOGGED-IN https://login.bankhapoalim.co.il/mytrade/app tab
 * via the Chrome MCP `javascript_tool` (action: "javascript_exec"). Reads the
 * securities positions (every security in the account) from the platform's own JSON API
 * and returns the canonical JSON snapshot the Python writer consumes.
 *
 * ── Auth ──────────────────────────────────────────────────────────────────
 * Same trading-platform API family as Xnes / Excellence (`/api/v2/json2/...`), but
 * this deployment needs BOTH headers (verified 12/11/2026 — `session` alone
 * returns 401 InvalidSessionException):
 *   - `session`  — held in Angular memory only → sniffed from the app's own
 *                  XHR traffic (it polls account/view every ~10s)
 *   - `csession` — in sessionStorage under the key `csession`
 * Nothing is stored or printed; both values live only in this closure.
 * Error responses ECHO the session id — never return a raw error body.
 *
 * ── Output ────────────────────────────────────────────────────────────────
 * Run the file AS-IS: it starts with `await` so the tool's REPL waits for the
 * result (a bare IIFE returns `{}` — the unresolved Promise).
 *
 * The JSON is parked on `window.__PT_SNAPSHOT__` (the tool truncates returns
 * at ~1KB). The function returns {len, cksum, n} — pull the string in 800-char
 * slices and pass --expect-len/--expect-cksum to the Python `build` command.
 * It also saves the snapshot as one browser download
 * (mytrade_snapshot_DDMMYYYY.json); `tools/scraper_fetch.py` picks it up, and the
 * slices are the fallback only.
 */
await (async function () {
  "use strict";

  const API = "/ServerServices/mytrade/api/v2/json2";
  const AUTH_TIMEOUT_MS = 30000;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const r2 = (v) => (v == null || isNaN(v) ? 0 : Math.round(Number(v) * 100) / 100);
  const r4 = (v) => (v == null || isNaN(v) ? 0 : Math.round(Number(v) * 10000) / 10000);

  // ── 1. Capture `session` from the app's own XHR traffic ──────────────────
  function installSniffer() {
    if (window.__PT_SNIFFER__) return window.__PT_SNIFFER__;
    const box = { session: null, csession: null };
    const setH = XMLHttpRequest.prototype.setRequestHeader;
    XMLHttpRequest.prototype.setRequestHeader = function (k, v) {
      try {
        const key = String(k).toLowerCase();
        if (key === "session" && v) box.session = v;
        if (key === "csession" && v) box.csession = v;
      } catch (e) {}
      return setH.apply(this, arguments);
    };
    window.__PT_SNIFFER__ = box;
    return box;
  }

  const box = installSniffer();
  const deadline = Date.now() + AUTH_TIMEOUT_MS;
  while (!box.session && Date.now() < deadline) await sleep(250);
  if (!box.session) {
    throw new Error(
      "auth: no `session` header seen in " + AUTH_TIMEOUT_MS + "ms. Make sure the " +
      "MyTrade tab is open and logged in (click 'התיק שלי' to generate traffic), then re-run."
    );
  }
  const csession = sessionStorage.getItem("csession") || box.csession;
  if (!csession) throw new Error("auth: no `csession` in sessionStorage or traffic.");

  const HDRS = { Accept: "application/json", session: box.session, csession: csession };
  const getJson = async (url) => {
    for (let i = 0; i < 6; i++) {
      const r = await fetch(url, { credentials: "include", headers: HDRS });
      const j = await r.json();
      if (j && j.Exception) {
        const t = j.Exception["-ExceptionType"] || "error";
        if (t === "MinIntervalException") { await sleep(3000); continue; }
        // Never surface the raw body: it echoes the session id.
        throw new Error("api " + url.split("?")[0] + ": " + t + " (HTTP " + r.status + ")");
      }
      return j;
    }
    throw new Error("api " + url.split("?")[0] + ": still rate-limited after 6 tries");
  };

  // ── 2. Account ────────────────────────────────────────────────────────────
  const accJson = await getJson(API + "/accounts");
  let ua = accJson?.UserAccounts?.UserAccount;
  if (ua && !Array.isArray(ua)) ua = [ua];
  if (!ua || !ua.length) throw new Error("no accounts returned");
  if (ua.length > 1) throw new Error(ua.length + " accounts — extractor handles one; extend it");
  const account = String(ua[0]["-key"]);

  // ── 3. Positions ──────────────────────────────────────────────────────────
  await sleep(1500);
  const FIELDS = "EngName,EngSymbol,HebName,HebSymbol,Symbol,ItemType,IsEtf,IsForeign,CurrencyCode";
  const bal = await getJson(
    API + "/account/view/balances?account=" + encodeURIComponent(account) +
    "&fields=" + FIELDS + "&currency=ILS"
  );
  const acc = bal?.View?.Account || {};
  let positions = acc?.AccountPosition?.Balance || [];
  if (!Array.isArray(positions)) positions = [positions];
  let securities = bal?.View?.Meta?.Security || [];
  if (!Array.isArray(securities)) securities = [securities];
  if (!positions.length) throw new Error("balances returned no positions");
  const secByKey = {};
  for (const s of securities) secByKey[String(s["-Key"])] = s;

  const holdings = positions.map((p) => {
    const key = String(p.EquityNumber);
    const s = secByKey[key] || {};
    return {
      security_number: key,
      symbol: s.EngSymbol || s.Symbol || "",
      name: s.EngName || "",
      name_he: s.HebName || "",
      item_type: s.ItemType || "",
      currency: String(p.CurrencyCode || s.CurrencyCode || ""),
      quantity: r4(p.OnlineNV),
      last_rate: r4(p.LastRate),
      value: r2(p.OnlineVL),          // native currency (USD rows: USD; ILS rows: ₪)
      value_ils: r2(p.OnlineNisVL),   // bank's own ₪ revaluation
      cost_price: r4(p.AveragePrice),
      unrealized: r2(p.AveragePriceProfitLoss),
      unrealized_pct: r2(p.AveragePriceProfitLossPercentage),
      lien: r4(p.LienNv),
      loan: r4(p.LoanNv),
    };
  });
  holdings.sort((a, b) => a.security_number.localeCompare(b.security_number));

  // Cash shown in this view is the SAME current account /scrape-hapoalim reads —
  // carried for cross-checking only, never added to the totals.
  let cashRaw = acc.OnlineCashByCurrency || [];
  if (!Array.isArray(cashRaw)) cashRaw = [cashRaw];
  const cash = [{ currency: "ILS", balance: r2(acc.OnlineCash) }].concat(
    cashRaw.map((c) => ({ currency: String(c.Code), balance: r2(c.Value) }))
  );

  // ── 4. Meta + park ────────────────────────────────────────────────────────
  const d = new Date();
  const p2 = (n) => String(n).padStart(2, "0");
  const dmy = p2(d.getDate()) + "/" + p2(d.getMonth() + 1) + "/" + d.getFullYear();
  const snapshot = {
    source: "Poalim MyTrade",
    account_id: account,
    snapshot_date: dmy,
    snapshot_time: dmy + ", at " + p2(d.getHours()) + ":" + p2(d.getMinutes()),
    holdings: holdings,
    cash: cash,
  };
  const s = JSON.stringify(snapshot);
  window.__PT_SNAPSHOT__ = s;
  let cs = 0;
  for (const ch of s) cs = (cs * 31 + ch.codePointAt(0)) % 4294967296;

  // One browser download instead of a slice-by-slice pull.
  // `python3 tools/scraper_fetch.py mytrade_snapshot …` moves it out of ~/Downloads and
  // checks len + cksum. The snapshot stays parked on window.__PT_SNAPSHOT__ as the
  // fallback if Chrome blocks the download.
  const fileName = "mytrade_snapshot_" + dmy.replace(/\//g, "") + ".json";
  {
    const url = URL.createObjectURL(new Blob([s], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }
  return JSON.stringify({ len: s.length, cksum: cs, n: holdings.length, saved: fileName });
})();
