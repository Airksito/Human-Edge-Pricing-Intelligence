/* ============================================================
   Human Edge — Market Data Service
   Fetches FX data from ExchangeRate-API (free, no key).
   Calculates derived fields: volatility, liquidity, session, etc.
   ============================================================ */
(function () {
  /* ---- Supported Pairs ---- */
  const SUPPORTED_PAIRS = {
    "USD/PEN": { base: "USD", quote: "PEN", label: "Dólar estadounidense", symbol: "USD/PEN", decimals: 4 },
    "EUR/PEN": { base: "EUR", quote: "PEN", label: "Euro", symbol: "EUR/PEN", decimals: 4 },
    "JPY/PEN": { base: "JPY", quote: "PEN", label: "Yen japonés", symbol: "JPY/PEN", decimals: 6 },
    "GBP/PEN": { base: "GBP", quote: "PEN", label: "Libra esterlina", symbol: "GBP/PEN", decimals: 4 },
  };

  /* ---- Thresholds (configurable) ---- */
  const THRESHOLDS = {
    volatility: { estable: 3, volatil: 8, altaVol: 15 },
    liquidityRelBidAsk: { alta: 0.0004, media: 0.0010 },
    liquidityVol: { alta: 5, media: 10 },
  };

  /* ---- Synthetic market data per pair (demo baseline) ---- */
  const DEMO_MARKET = {
    "USD/PEN": { spot: 3.7485, change: -0.0042, changePct: -0.11, intradayLow: 3.7402, intradayHigh: 3.7610, realizedVol: 9.4, bidAsk: 0.0018, regime: "Volátil", regimeScore: 68 },
    "EUR/PEN": { spot: 4.0712, change: 0.0074, changePct: 0.18, intradayLow: 4.0631, intradayHigh: 4.0798, realizedVol: 4.2, bidAsk: 0.0024, regime: "Normal", regimeScore: 42 },
    "JPY/PEN": { spot: 0.025080, change: -0.000031, changePct: -0.12, intradayLow: 0.025012, intradayHigh: 0.025148, realizedVol: 2.8, bidAsk: 0.000022, regime: "Estable", regimeScore: 28 },
    "GBP/PEN": { spot: 4.7321, change: 0.0089, changePct: 0.19, intradayLow: 4.7218, intradayHigh: 4.7445, realizedVol: 5.1, bidAsk: 0.0031, regime: "Normal", regimeScore: 45 },
  };

  /* ---- Cache ---- */
  const cache = {};
  const CACHE_TTL = 60000; // 60 seconds

  /* ---- Normalize pair input ---- */
  function normalizePair(pair) {
    if (!pair || typeof pair !== "string") return null;
    let p = pair.trim().toUpperCase();
    // Handle formats: "USD/PEN", "USD-PEN", "USDPEN"
    p = p.replace("-", "/");
    if (p.length === 6 && !p.includes("/")) p = p.slice(0, 3) + "/" + p.slice(3);
    return SUPPORTED_PAIRS[p] ? p : null;
  }

  function getSupportedPairs() {
    return Object.entries(SUPPORTED_PAIRS).map(([k, v]) => ({ pair: k, ...v }));
  }

  function formatFxValue(value, pair) {
    if (value == null || isNaN(value)) return "—";
    const dec = (SUPPORTED_PAIRS[pair] || {}).decimals || 4;
    return value.toFixed(dec);
  }

  /* ---- Lima session ---- */
  function calculateLimaSession() {
    const now = new Date();
    // Convert to Lima time (GMT-5)
    const utc = now.getTime() + now.getTimezoneOffset() * 60000;
    const lima = new Date(utc - 5 * 3600000);
    const h = lima.getHours();
    if (h >= 6 && h < 12) return "Mañana · Lima";
    if (h >= 12 && h < 18) return "Tarde · Lima";
    if (h >= 18) return "Noche · Lima";
    return "Overnight";
  }

  /* ---- Realized volatility from close prices ---- */
  function calculateRealizedVolatility(closes) {
    if (!closes || closes.length < 5) return null;
    const returns = [];
    for (let i = 1; i < closes.length; i++) {
      if (closes[i - 1] > 0) returns.push(Math.log(closes[i] / closes[i - 1]));
    }
    if (returns.length < 4) return null;
    const mean = returns.reduce((s, r) => s + r, 0) / returns.length;
    const variance = returns.reduce((s, r) => s + (r - mean) ** 2, 0) / (returns.length - 1);
    const std = Math.sqrt(variance);
    // Annualize: ~252 trading days, periods per day depends on interval
    return +(std * Math.sqrt(returns.length) * 100).toFixed(1);
  }

  /* ---- Market status from volatility ---- */
  function calculateMarketStatus(vol) {
    if (vol == null) return "No disponible";
    if (vol < THRESHOLDS.volatility.estable) return "Estable";
    if (vol < THRESHOLDS.volatility.volatil) return "Volátil";
    if (vol < THRESHOLDS.volatility.altaVol) return "Alta volatilidad";
    return "Crisis";
  }

  /* ---- Liquidity from relative bid-ask and vol ---- */
  function calculateLiquidity(bidAsk, spot, vol) {
    if (bidAsk == null || spot == null || spot === 0) return "No disponible";
    const rel = bidAsk / spot;
    if (rel <= THRESHOLDS.liquidityRelBidAsk.alta && (vol == null || vol < THRESHOLDS.liquidityVol.alta)) return "Alta";
    if (rel <= THRESHOLDS.liquidityRelBidAsk.media && (vol == null || vol < THRESHOLDS.liquidityVol.media)) return "Media";
    return "Baja";
  }

  /* ---- Fetch from ExchangeRate-API (free, CORS OK) ---- */
  async function fetchFallbackSpot(pair) {
    const cfg = SUPPORTED_PAIRS[pair];
    if (!cfg) return null;
    try {
      const resp = await fetch("https://open.er-api.com/v6/latest/" + cfg.base);
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const data = await resp.json();
      if (data.result === "success" && data.rates && data.rates.PEN) {
        return { spot: data.rates.PEN, source: "ExchangeRate-API", timestamp: data.time_last_update_utc || new Date().toISOString() };
      }
    } catch (e) {
      console.warn("[HE Market] ExchangeRate-API failed for " + pair + ":", e.message);
    }
    return null;
  }

  /* ---- Main: getMarketContext ---- */
  async function getMarketContext(pairInput) {
    const pair = normalizePair(pairInput || "USD/PEN") || "USD/PEN";
    const cfg = SUPPORTED_PAIRS[pair];
    const warnings = [];

    // Check cache
    const cached = cache[pair];
    if (cached && Date.now() - cached.ts < CACHE_TTL) return cached.data;

    // Prefer the internal server API: key stays server-side and it returns richer
    // real data (Twelve Data / Yahoo intraday / ExchangeRate-API / CDN change).
    try {
      const resp = await fetch("/api/market/context?pair=" + pair.replace("/", "-"));
      if (resp.ok) {
        const d = await resp.json();
        if (d && d.pair && typeof d.spot === "number") {
          const regimeMap = { "Estable": "Estable", "Volátil": "Volátil", "Alta volatilidad": "Volátil", "Crisis": "Volátil" };
          const result = Object.assign({}, d, {
            regime: regimeMap[d.marketStatus] || "Normal",
            regimeScore: (DEMO_MARKET[pair] || {}).regimeScore || 50,
            intradayRangeLabel: (d.intradayLow != null && d.intradayHigh != null)
              ? formatFxValue(d.intradayLow, pair) + " – " + formatFxValue(d.intradayHigh, pair)
              : (d.intradayRangeLabel || "No disponible"),
          });
          cache[pair] = { data: result, ts: Date.now() };
          return result;
        }
      }
    } catch (e) {
      console.warn("[HE] internal market API unavailable, using client fallback:", e.message);
    }

    const demo = DEMO_MARKET[pair] || DEMO_MARKET["USD/PEN"];
    let spot = demo.spot;
    let source = "Demo/Sintético";
    let isFallback = true;

    // Try live API
    try {
      const live = await fetchFallbackSpot(pair);
      if (live && live.spot) {
        spot = live.spot;
        source = live.source;
        isFallback = false;
      } else {
        warnings.push("API de mercado no disponible. Usando datos demo.");
      }
    } catch (e) {
      warnings.push("Error de conexión. Usando datos demo.");
    }

    // Derived calculations use demo baselines for volatility/bid-ask (API doesn't provide intraday)
    const intradayLow = isFallback ? demo.intradayLow : +(spot * (1 - Math.abs(demo.intradayLow / demo.spot - 1))).toFixed(cfg.decimals);
    const intradayHigh = isFallback ? demo.intradayHigh : +(spot * (1 + Math.abs(demo.intradayHigh / demo.spot - 1))).toFixed(cfg.decimals);
    const realizedVol = demo.realizedVol;
    const bidAsk = demo.bidAsk;
    const bidAskSource = "proxy";
    const liquidity = calculateLiquidity(bidAsk, spot, realizedVol);
    const session = calculateLimaSession();
    const marketStatus = calculateMarketStatus(realizedVol);

    if (bidAskSource === "proxy") warnings.push("Bid-Ask es una estimación proxy del MVP.");
    if (isFallback) warnings.push("Volatilidad y rango intradía son estimaciones.");

    const result = {
      pair, base: cfg.base, quote: cfg.quote, label: cfg.label,
      spot, intradayLow, intradayHigh,
      intradayRangeLabel: formatFxValue(intradayLow, pair) + " – " + formatFxValue(intradayHigh, pair),
      realizedVolatility: realizedVol,
      bidAsk, bidAskSource, liquidity, session, marketStatus, source,
      lastUpdated: new Date().toISOString(),
      isFallback, warnings,
      // For compatibility with existing UI
      regime: demo.regime, regimeScore: demo.regimeScore,
      change: demo.change, changePct: demo.changePct,
    };

    cache[pair] = { data: result, ts: Date.now() };
    return result;
  }

  /* ---- Peruvian exchange houses (compra/venta), free public APIs ---- */
  let _housesCache = { ts: 0, data: null };
  async function getFintechRates() {
    if (_housesCache.data && Date.now() - _housesCache.ts < CACHE_TTL) return _housesCache.data;
    try {
      const resp = await fetch("/api/market/fintech");
      if (resp.ok) {
        const d = await resp.json();
        if (d && Array.isArray(d.houses)) {
          _housesCache = { ts: Date.now(), data: d };
          return d;
        }
      }
    } catch (e) {
      console.warn("[HE] fintech rates unavailable:", e.message);
    }
    return { houses: [], bestBuy: null, bestSell: null, source: "No disponible" };
  }

  /* ---- Sync version for initial render ---- */
  function getMarketContextSync(pair) {
    const p = normalizePair(pair || "USD/PEN") || "USD/PEN";
    const cfg = SUPPORTED_PAIRS[p];
    const demo = DEMO_MARKET[p] || DEMO_MARKET["USD/PEN"];
    return {
      pair: p, base: cfg.base, quote: cfg.quote, label: cfg.label,
      spot: demo.spot, intradayLow: demo.intradayLow, intradayHigh: demo.intradayHigh,
      intradayRangeLabel: formatFxValue(demo.intradayLow, p) + " – " + formatFxValue(demo.intradayHigh, p),
      realizedVolatility: demo.realizedVol, bidAsk: demo.bidAsk, bidAskSource: "demo",
      liquidity: calculateLiquidity(demo.bidAsk, demo.spot, demo.realizedVol),
      session: calculateLimaSession(), marketStatus: calculateMarketStatus(demo.realizedVol),
      source: "Demo/Sintético", lastUpdated: new Date().toISOString(),
      isFallback: true, warnings: ["Datos demo."],
      regime: demo.regime, regimeScore: demo.regimeScore,
      change: demo.change, changePct: demo.changePct,
    };
  }

  /* ---- Expose ---- */
  window.KYO_MARKET = {
    SUPPORTED_PAIRS, THRESHOLDS, DEMO_MARKET,
    normalizePair, getSupportedPairs, formatFxValue,
    calculateLimaSession, calculateRealizedVolatility,
    calculateMarketStatus, calculateLiquidity,
    fetchFallbackSpot, getMarketContext, getMarketContextSync,
    getFintechRates,
  };
})();
