/*
 * Xnes / Excellence Xtrade Pro — page extractor.  STRATEGY = "network"
 *
 * Injected into the LOGGED-IN platform via the Chrome MCP `javascript_tool`
 * (action: "javascript_exec"). It reads holdings + cash from the platform's own
 * JSON API and returns the canonical JSON snapshot the Python writer consumes.
 *
 * ── How to run ────────────────────────────────────────────────────────────
 *   1. The user logs in to https://extradepro.xnes.co.il/ and lands on the app.
 *   2. Claude runs this whole file via javascript_tool. It saves the canonical
 *      JSON as a browser download (excellence_snapshot_DDMMYYYY.json) and returns
 *      {len, cksum, n, cash, saved}.
 *   3. python3 tools/scraper_fetch.py excellence_snapshot
 *      -o tools/xnes-scraper/extraction/out.json --expect-len … --expect-cksum …,
 *      then: python3 -m excellence_scraper build extraction/out.json
 *
 * ── Why network, not DOM ──────────────────────────────────────────────────
 * The on-screen portfolio widget is an Angular CDK virtual-scroll grid that
 * keeps only ~14 rows in the DOM at any time, and the dashboard widget is a
 * subset view. The JSON API returns every position in one call, so scraping
 * the grid would silently truncate a larger portfolio. See SELECTORS.md.
 *
 * ── Auth ──────────────────────────────────────────────────────────────────
 * The API authenticates on a `session` request header held in Angular memory —
 * NOT in cookies, localStorage, or sessionStorage (`csession` is in
 * sessionStorage but is not sufficient on its own). So we patch XHR/fetch and
 * wait for the app's own polling traffic to reveal the header. Nothing is
 * stored or printed; the value lives only inside this function's scope.
 */
(async function () {
  "use strict";

  const API = "/api/v2/json2";
  const DAPI = "/dapi/v2/json2";
  const AUTH_TIMEOUT_MS = 25000;
  const SCORE_DELAY_MS = 120;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ── 1. Capture the `session` header from the app's own traffic ────────────
  function installHeaderSniffer() {
    if (window.__EX_SNIFFER__) return window.__EX_SNIFFER__;
    const box = { session: null };
    const note = (k, v) => {
      if (String(k).toLowerCase() === "session" && v) box.session = v;
    };
    const setH = XMLHttpRequest.prototype.setRequestHeader;
    XMLHttpRequest.prototype.setRequestHeader = function (k, v) {
      try { note(k, v); } catch (e) {}
      return setH.apply(this, arguments);
    };
    const origFetch = window.fetch;
    window.fetch = function (input, init) {
      try {
        const h = (init && init.headers) || (input && input.headers);
        if (h) {
          const it = h.forEach ? h : new Headers(h);
          it.forEach((v, k) => note(k, v));
        }
      } catch (e) {}
      return origFetch.apply(this, arguments);
    };
    window.__EX_SNIFFER__ = box;
    return box;
  }

  async function getSession() {
    const box = installHeaderSniffer();
    const deadline = Date.now() + AUTH_TIMEOUT_MS;
    while (!box.session && Date.now() < deadline) await sleep(250);
    if (!box.session) {
      throw new Error(
        "auth: no `session` header seen in " + AUTH_TIMEOUT_MS + "ms. " +
        "Make sure the app tab is open, logged in, and actively polling " +
        "(click a security or switch tabs to generate traffic), then re-run."
      );
    }
    return box.session;
  }

  const SESSION = await getSession();
  const HDRS = { Accept: "application/json", session: SESSION };
  const getJson = async (url) => {
    let j;
    // MinIntervalException: the API rejects calls that come too close together.
    // Wait and retry (a single 1.3 s pause is not always enough).
    for (let attempt = 0; attempt < 6; attempt++) {
      const r = await fetch(url, { credentials: "include", headers: HDRS });
      j = await r.json();
      const t = j && j.Exception && j.Exception["-ExceptionType"];
      if (t !== "MinIntervalException") break;
      await sleep(3000);
    }
    if (j && j.Exception) {
      throw new Error("api " + url.split("?")[0] + ": " + (j.Exception["-ExceptionType"] || "error"));
    }
    return j;
  };

  // ── 2. Account number ─────────────────────────────────────────────────────
  const accJson = await getJson(API + "/accounts");
  let ua = accJson?.UserAccounts?.UserAccount;
  if (ua && !Array.isArray(ua)) ua = [ua];
  const accountNumber = ua && ua.length ? String(ua[0]["-key"]) : "";
  if (!accountNumber) throw new Error("could not resolve account number");
  // The API rejects two calls inside ~1.2 s with MinIntervalException.
  await sleep(1300);

  // ── 3. Holdings ───────────────────────────────────────────────────────────
  const FIELDS = "EngName,EngSymbol,HebName,HebSymbol,Symbol,ExpirationDate,ItemType,StockType,IsEtf,IsForeign";
  const bal = await getJson(
    API + "/account/view/balances?account=" + encodeURIComponent(accountNumber) +
    "&fields=" + FIELDS + "&currency=ILS"
  );
  const view = bal.View;
  let positions = view?.Account?.AccountPosition?.Balance || [];
  if (positions && !Array.isArray(positions)) positions = [positions];
  let securities = view?.Meta?.Security || [];
  if (securities && !Array.isArray(securities)) securities = [securities];
  if (!positions.length) throw new Error("balances returned no positions");

  const secByKey = {};
  for (const s of securities) secByKey[String(s["-Key"])] = s;

  // ── 4. AI ratings (BridgeWise; one key per call — batched calls return empty)
  // RecommendationValue → the label the UI renders, as checked against the
  // on-screen grid: 5=Strong Buy, 4=Buy, 3=Hold, 2=Sell, 1=Strong Sell.
  const REC_LABELS = { 5: "Strong Buy", 4: "Buy", 3: "Hold", 2: "Sell", 1: "Strong Sell" };
  const scores = {};
  for (const p of positions) {
    const key = String(p.EquityNumber);
    try {
      const j = await getJson(DAPI + "/market/analysts/score?provider=bridgewise&keys=" + encodeURIComponent(key));
      const e = j?.StocksScore?.Entry;
      const entry = Array.isArray(e) ? e[0] : e;
      if (entry && entry.FinalScore != null) {
        scores[key] = {
          rating: Math.round(entry.FinalScore) + "/100",
          rec: REC_LABELS[entry.RecommendationValue] || "-",
        };
      }
    } catch (err) { /* not all instruments are covered (ETFs, TASE names) */ }
    await sleep(SCORE_DELAY_MS);
  }

  // ── 5. Assemble canonical rows ────────────────────────────────────────────
  const r2 = (v) => (v == null || isNaN(v) ? 0 : Math.round(Number(v) * 100) / 100);

  const holdings = positions.map((p) => {
    const key = String(p.EquityNumber);
    const sec = secByKey[key] || {};
    const ai = scores[key];
    return {
      security_name: sec.EngName || sec.HebName || sec.Symbol || key,
      security_number: key,
      last_rate: r2(p.LastRate),
      quantity: p.OnlineNV,
      value_ils: r2(p.OnlineNisVL),
      value: r2(p.OnlineVL),
      change_pct: r2(p.BaseRateChangePercentage),
      daily_change: r2(p.ProfitLoss),
      cost_price: r2(p.AveragePrice),
      cost_change_pct: r2(p.AveragePriceProfitLossPercentage),
      cost_change: r2(p.AveragePriceProfitLoss),
      cost_change_ils: r2(p.AveragePriceProfitLossNis),
      holding_ratio: r2(p.OnlinePercentage),
      short: p.ShortNV != null ? p.ShortNV : 0,
      ai_recommendation: ai ? ai.rec : "-",
      ai_rating: ai ? ai.rating : "-",
      comment: "-",
    };
  });

  // Match the native export's ordering: by security name, as the file does.
  holdings.sort((a, b) => String(a.security_name).localeCompare(String(b.security_name)));

  // ── 6. Cash ───────────────────────────────────────────────────────────────
  let cashRaw = view?.Account?.OnlineCashByCurrency || [];
  if (cashRaw && !Array.isArray(cashRaw)) cashRaw = [cashRaw];
  const cash = cashRaw.map((c) => ({
    currency: String(c.Code),
    balance: r2(c.Value),
    label: "Online cash",
  }));

  // ── 7. Meta ───────────────────────────────────────────────────────────────
  const d = new Date();
  const p2 = (n) => String(n).padStart(2, "0");
  const stamp = p2(d.getDate()) + "/" + p2(d.getMonth() + 1) + "/" + d.getFullYear();
  const time = p2(d.getHours()) + ":" + p2(d.getMinutes());

  const snapshot = {
    account_number: accountNumber,
    generation_date: stamp,
    accuracy_date: stamp + ", at " + time,
    holdings: holdings,
    cash: cash,
  };

  const s = JSON.stringify(snapshot);
  window.__EX_SNAPSHOT__ = s;
  let cs = 0;
  for (const ch of s) cs = (cs * 31 + ch.codePointAt(0)) % 4294967296;

  // One browser download instead of a slice-by-slice pull.
  // `python3 tools/scraper_fetch.py excellence_snapshot …` moves it out of ~/Downloads and
  // checks len + cksum. The snapshot stays parked on window.__EX_SNAPSHOT__ as the
  // fallback if Chrome blocks the download (extraction/reassemble.py).
  const fileName = "excellence_snapshot_" + stamp.replace(/\//g, "") + ".json";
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
  return JSON.stringify({ len: s.length, cksum: cs, n: holdings.length, cash: cash.length, saved: fileName });
})();
