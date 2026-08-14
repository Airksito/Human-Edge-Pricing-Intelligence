/* ============================================================
   Human Edge — Datos sintéticos + motor de pricing conductual
   Plain JS. Expone window.KYO = { clients, market, engine, fmt }
   ============================================================ */
(function () {
  const BRAND = {
    shortName: "H",
    name: "Human Edge",
    productName: "H: Human Edge",
    tagline: "PRICING INTELLIGENCE",
  };

  // ---- Seeded RNG (deterministic so the demo is stable) ----
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function pick(rng, arr) { return arr[Math.floor(rng() * arr.length)]; }
  function rnorm(rng, mean, sd) {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return mean + sd * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  function clamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }

  // ---- Market context ----
  const market = {
    pair: "USD/PEN",
    spot: 3.3565,               // baseline from compra/venta; live API overrides at runtime
    buy: 3.342,
    sell: 3.371,
    change: 0,
    changePct: 0,
    regime: "Normal",           // Estable | Normal | Volátil
    regimeScore: 42,             // 0-100 stress
    realizedVol: null,           // % anualizado
    intradayRangeLow: null,
    intradayRangeHigh: null,
    bidAsk: 0.029,
    bidAskSource: "fintech",
    liquidity: "Media",
    session: "Tarde · Lima",
    asOf: "Kambista compra/venta",
    // Baseline starts with compra/venta; the live /api/market/ticker overrides at runtime.
    ticker: [
      { sym: "$ Compra · Kambista", px: "3.342", chg: 0.0, dir: 0 },
      { sym: "$ Venta · Kambista", px: "3.371", chg: 0.0, dir: 0 },
      { sym: "EUR/PEN", px: "3.9527", chg: 0.0, dir: 0 },
      { sym: "GBP/PEN", px: "4.5738", chg: 0.0, dir: 0 },
      { sym: "DXY", px: "99.45", chg: 0.0, dir: 0 },
      { sym: "Cobre", px: "6.49 $/lb", chg: 0.53, dir: -1 },
      { sym: "Oro", px: "4,489 $/oz", chg: 0.22, dir: -1 },
      { sym: "Brent", px: "95.00 $/bbl", chg: 0.34, dir: -1 },
    ],
  };

  // ---- Client archetypes ----
  // scores 0-100. Drives behavior in the engine.
  const ARCHS = {
    sensible:    { label: "Sensible al precio", desc: "Compara cotizaciones, rechaza spreads sobre su rango histórico." },
    relacional:  { label: "Relacional",         desc: "Valora la ejecución confiable, tolera spreads algo más amplios." },
    sofisticado: { label: "Sofisticado",        desc: "Usa coberturas, espera justificación técnica del precio." },
    urgente:     { label: "Urgente",            desc: "Acepta spreads más altos cuando necesita ejecución inmediata." },
    negociador:  { label: "Negociador",         desc: "Contraoferta de forma sistemática, 2–4 bps bajo la cotización." },
    oportunista: { label: "Oportunista",        desc: "Opera por timing de mercado, sensible a la volatilidad." },
  };

  // ---- Base client roster (Peruvian corporates) ----
  const BASE = [
    { cu: "CU-10428", name: "Alicorp",                  sector: "Consumo masivo",     segment: "Corporativo",   arch: "sensible",
      s: { price: 82, rel: 64, soph: 58, urg: 38, neg: 71, risk: 34 }, pair: "USD/PEN", product: "Spot",     trader: "M. Tafur",  pen: 3, vol: 2_400_000 },
    { cu: "CU-20911", name: "Ferreycorp",               sector: "Bienes de capital",  segment: "Corporativo",   arch: "sofisticado",
      s: { price: 51, rel: 78, soph: 88, urg: 44, neg: 49, risk: 62 }, pair: "USD/PEN", product: "Forward",  trader: "J. Salas",  pen: 5, vol: 3_100_000 },
    { cu: "CU-30277", name: "Gloria",                   sector: "Lácteos / Alimentos", segment: "Corporativo",  arch: "relacional",
      s: { price: 44, rel: 91, soph: 61, urg: 52, neg: 33, risk: 41 }, pair: "USD/PEN", product: "Spot",     trader: "M. Tafur",  pen: 4, vol: 2_800_000 },
    { cu: "CU-41560", name: "Cementos Pacasmayo",       sector: "Construcción",       segment: "Empresa",       arch: "negociador",
      s: { price: 69, rel: 55, soph: 47, urg: 41, neg: 86, risk: 45 }, pair: "USD/PEN", product: "Spot",     trader: "C. Rivas",  pen: 2, vol: 980_000 },
    { cu: "CU-50834", name: "Camposol",                 sector: "Agroexportación",    segment: "Corporativo",   arch: "sofisticado",
      s: { price: 58, rel: 72, soph: 84, urg: 67, neg: 52, risk: 70 }, pair: "USD/PEN", product: "NDF",      trader: "J. Salas",  pen: 6, vol: 1_900_000 },
    { cu: "CU-61203", name: "Primax",                   sector: "Energía / Combustibles", segment: "Corporativo", arch: "urgente",
      s: { price: 47, rel: 68, soph: 55, urg: 89, neg: 40, risk: 58 }, pair: "USD/PEN", product: "Spot",     trader: "C. Rivas",  pen: 3, vol: 4_200_000 },
    { cu: "CU-70915", name: "Ransa",                    sector: "Logística",          segment: "Empresa",       arch: "relacional",
      s: { price: 52, rel: 83, soph: 49, urg: 58, neg: 38, risk: 39 }, pair: "USD/PEN", product: "Spot",     trader: "M. Tafur",  pen: 4, vol: 760_000 },
    { cu: "CU-80442", name: "Aje Group",                sector: "Bebidas",            segment: "Corporativo",   arch: "oportunista",
      s: { price: 61, rel: 57, soph: 66, urg: 49, neg: 60, risk: 81 }, pair: "USD/PEN", product: "Forward",  trader: "J. Salas",  pen: 4, vol: 2_050_000 },
    { cu: "CU-90318", name: "San Fernando",             sector: "Avícola / Alimentos", segment: "Empresa",      arch: "sensible",
      s: { price: 77, rel: 60, soph: 43, urg: 46, neg: 74, risk: 31 }, pair: "USD/PEN", product: "Spot",     trader: "C. Rivas",  pen: 3, vol: 1_150_000 },
    { cu: "CU-11067", name: "Belcorp",                  sector: "Cosméticos",         segment: "Corporativo",   arch: "negociador",
      s: { price: 66, rel: 70, soph: 64, urg: 43, neg: 82, risk: 48 }, pair: "USD/PEN", product: "Forward",  trader: "M. Tafur",  pen: 5, vol: 1_680_000 },
    { cu: "CU-12790", name: "Yura",                     sector: "Cemento",            segment: "Empresa",       arch: "sensible",
      s: { price: 80, rel: 52, soph: 50, urg: 35, neg: 68, risk: 36 }, pair: "USD/PEN", product: "Spot",     trader: "C. Rivas",  pen: 2, vol: 870_000 },
    { cu: "CU-13854", name: "Nexa Resources",           sector: "Minería",            segment: "Institucional", arch: "sofisticado",
      s: { price: 49, rel: 74, soph: 92, urg: 55, neg: 47, risk: 76 }, pair: "USD/PEN", product: "Swap",     trader: "J. Salas",  pen: 7, vol: 5_400_000 },
  ];

  const PRODUCTS = ["Spot", "Forward", "Swap", "NDF"];
  const CHANNELS = ["Mesa de dinero", "Plataforma FX", "Teléfono", "Banca relacional"];
  const TIPO = ["Compra", "Venta"];
  const TRADERS = ["M. Tafur", "J. Salas", "C. Rivas", "P. León"];
  // Demo portfolio structure: cada trader tiene una cartera; cada ejecutivo una
  // sub-cartera. Con Excel real esto viene de "Cartera Actual" / "Ejecutivo".
  const DEMO_EJECUTIVOS = {
    "M. Tafur": ["A. Vega", "L. Paz"],
    "J. Salas": ["R. Soto", "C. Díaz"],
    "C. Rivas": ["P. Quispe"],
    "P. León": ["M. Flores"],
  };

  function deriveStats(c, rng) {
    // central tendency of accepted spread depends on price sensitivity (sensitive => lower)
    const med = clamp(rnorm(rng, 18 - c.s.price * 0.11, 1.2), 6, 18);
    const avgAcc = +(med + rnorm(rng, 0.4, 0.6)).toFixed(1);
    const threshold = +(med + clamp((100 - c.s.price) * 0.06 + 2.5, 2, 9)).toFixed(1);
    const avgRej = +(threshold + rnorm(rng, 1.6, 0.8)).toFixed(1);
    const accRate = clamp(Math.round(78 - c.s.price * 0.22 + c.s.rel * 0.12 - c.s.neg * 0.10), 38, 92);
    const counterRate = clamp(Math.round(c.s.neg * 0.7 + rnorm(rng, 4, 3)), 4, 78);
    const totalTx = Math.round(40 + c.vol / 30000 + rng() * 60);
    const totalQ = Math.round(totalTx / (accRate / 100));
    return {
      medianAccepted: +med.toFixed(1),
      avgAcceptedSpread: avgAcc,
      avgRejectedSpread: avgRej,
      spreadThreshold: threshold,
      acceptanceRate: accRate,
      rejectionRate: 100 - accRate,
      counterofferRate: counterRate,
      totalTransactions: totalTx,
      totalQuotes: totalQ,
      totalVolumeUSD: c.vol * (8 + Math.round(rng() * 10)),
      avgTicketUSD: c.vol,
      activeDays: Math.round(120 + rng() * 180),
      relationshipAge: c.pen,
      mainTrader: c.trader,
      mainProduct: c.product,
      mainPair: c.pair,
    };
  }

  function genQuotes(c, st, rng, n) {
    const out = [];
    const months = ["May", "May", "May", "Abr", "Abr", "Abr", "Mar", "Mar"];
    for (let i = 0; i < n; i++) {
      const day = clamp(Math.round(28 - i * 3 - rng() * 2), 1, 28);
      const isAcc = rng() < st.acceptanceRate / 100;
      const base = isAcc ? st.avgAcceptedSpread : st.avgRejectedSpread;
      const quoted = +clamp(base + rnorm(rng, 0, 1.3), 4, 26).toFixed(1);
      const counter = rng() < st.counterofferRate / 100;
      const finalSp = isAcc ? +(counter ? quoted - clamp(rnorm(rng, 2.2, 0.8), 0.5, 5) : quoted).toFixed(1) : null;
      out.push({
        id: "Q" + (90000 + Math.floor(rng() * 9000)),
        date: day + " " + months[i % months.length],
        product: rng() < 0.7 ? c.product : pick(rng, PRODUCTS),
        pair: c.pair,
        tipo: pick(rng, TIPO),
        volumeUSD: Math.round(clamp(rnorm(rng, c.vol, c.vol * 0.45), 150000, c.vol * 2.4) / 10000) * 10000,
        spreadQuoted: quoted,
        accepted: isAcc,
        counteroffer: counter,
        counterSpread: counter ? +clamp(quoted - rnorm(rng, 2.4, 0.7), 4, quoted).toFixed(1) : null,
        finalSpread: finalSp,
        trader: rng() < 0.7 ? c.trader : pick(rng, TRADERS),
        channel: pick(rng, CHANNELS),
        volatility: pick(rng, ["Estable", "Normal", "Volátil"]),
        reason: isAcc ? null : pick(rng, ["Mejor precio competidor", "Fuera de rango histórico", "Sin urgencia", "Esperando mejor nivel", "Cotización tardía"]),
      });
    }
    return out;
  }

  function spreadHistogram(c, st, rng) {
    // distribution of accepted spreads, 6 buckets from 4..22
    const buckets = [0, 0, 0, 0, 0, 0, 0, 0, 0];
    for (let i = 0; i < 140; i++) {
      const s = clamp(rnorm(rng, st.avgAcceptedSpread, 2.4), 4, 22);
      buckets[Math.min(8, Math.floor((s - 4) / 2))]++;
    }
    return buckets;
  }

  const REJECTION_REASONS = ["Mejor precio competidor","Fuera de rango histórico","Sin urgencia","Esperando mejor nivel","Cotización tardía","Monto insuficiente","Otro"];
  const NOTE_TAGS = ["Relación","Precio","Competencia","Urgencia","Producto","Negociación","Riesgo","Oportunidad"];

  function genRejectedNotes(c, st, rng) {
    const n = 2 + Math.floor(rng() * 4);
    const out = [], dates = ["28 May","22 May","15 May","08 May","30 Abr","22 Abr"];
    const notePool = ["Cliente comparó con otro banco y obtuvo mejor nivel.","No tenía urgencia, dijo que esperaría.","Cotización llegó tarde, ya había cerrado con competencia.","Pidió forward pero no hubo disponibilidad inmediata.","Spread le parecía alto vs. semana pasada.","Tesorero nuevo más exigente con pricing."];
    for (let i = 0; i < n; i++) {
      const quoted = +clamp(st.spreadThreshold + rnorm(rng, 2, 1.5), 4, 40).toFixed(1);
      out.push({ id: "RN" + Math.floor(rng() * 90000 + 10000), date: dates[i % dates.length], product: rng() < 0.6 ? c.product : pick(rng, PRODUCTS), pair: c.pair, spreadQuoted: quoted, reason: pick(rng, REJECTION_REASONS), competitorSpread: rng() < 0.4 ? +clamp(quoted - rnorm(rng, 2.5, 0.8), 3, quoted).toFixed(1) : null, counterSpread: rng() < 0.3 ? +clamp(quoted - rnorm(rng, 3, 1), 3, quoted).toFixed(1) : null, volumeUSD: Math.round(clamp(rnorm(rng, c.vol, c.vol * 0.3), 100000, c.vol * 2) / 10000) * 10000, notes: rng() < 0.5 ? pick(rng, notePool) : "", trader: rng() < 0.7 ? c.trader : pick(rng, TRADERS), tags: [pick(rng, NOTE_TAGS.slice(0, 5))] });
    }
    return out;
  }

  function genNotes(c, rng) {
    const pool = [
      { text: "Cliente evaluando cambiar de banco para FX. Priorizar relación.", tags: ["Relación","Riesgo"] },
      { text: "Prefiere operar antes de las 11am. Después más difícil cerrar.", tags: ["Urgencia"] },
      { text: "Tesorero nuevo más exigente con spreads.", tags: ["Precio","Negociación"] },
      { text: "Buena relación con J. Salas. Priorizar que él cotice.", tags: ["Relación"] },
      { text: "Exposición recurrente fin de mes por importaciones.", tags: ["Producto","Urgencia"] },
      { text: "Acepta forwards cuando se explica beneficio de cobertura.", tags: ["Producto"] },
      { text: "Comparó cotización con BCP. Perdimos por 1.5 bps.", tags: ["Competencia","Precio"] },
      { text: "Operó con nosotros por rapidez de ejecución.", tags: ["Relación","Urgencia"] },
    ];
    const n = 1 + Math.floor(rng() * 3), dates = ["01 Jun","28 May","20 May","12 May"];
    return Array.from({ length: n }, (_, i) => {
      const note = pool[Math.floor(rng() * pool.length)];
      return { id: "N" + Math.floor(rng() * 90000 + 10000), date: dates[i % dates.length], author: rng() < 0.6 ? c.trader : pick(rng, TRADERS), text: note.text, tags: note.tags, type: pick(rng, ["General","Rechazo","Negociación","Relación"]) };
    });
  }

  /* Synthetic 12-month activity for the redesigned Clientes table (demo mode).
     The uploaded book gets the real thing from the backend (client_stats). */
  function genActivity(c, st, rng, today) {
    const labels = ["Ene","Feb","Mar","Abr","May","Jun","Jul","Ago","Sep","Oct","Nov","Dic"];
    const monthly = [];
    const freq = 0.45 + (c.s.urg + c.s.rel) / 400; // probability of operating each month
    let lastActiveIdx = -1;
    for (let i = 11; i >= 0; i--) {
      const d = new Date(today.getFullYear(), today.getMonth() - i, 1);
      const active = rng() < freq;
      const ops = active ? 1 + Math.floor(rng() * 6) : 0;
      const monthVolume = active ? Math.round(c.vol * (0.5 + rng())) : 0;
      const monthSpread = active ? +clamp(st.avgAcceptedSpread + (rng() - .5) * 6, 1, 2000).toFixed(1) : null;
      if (active) lastActiveIdx = 11 - i;
      monthly.push({
        month: d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0"),
        label: labels[d.getMonth()],
        active, ops,
        volumeUsd: monthVolume,
        rofPen: active ? Math.round(monthVolume * monthSpread / 10000) : 0,
        spreadAvgBps: monthSpread,
      });
    }
    const monthsSince = lastActiveIdx < 0 ? 12 : 11 - lastActiveIdx;
    const fxRef = 3.65;
    const view = (bps) => ({ bps: +bps.toFixed(1), pen: +(fxRef * bps / 10000).toFixed(4), usdPerMillion: Math.round(bps * 100) });
    const sMin = Math.max(2, st.medianAccepted - 4 - rng() * 3);
    const sMax = st.spreadThreshold + 2 + rng() * 4;
    const volumeUsd = st.totalVolumeUSD;
    const risk = monthsSince >= 2 && monthly.slice(0, 8).filter(m => m.active).length >= 4;
    const byMonth = Object.fromEntries(monthly.map(row => [row.month, row]));
    const annualMonthly = [];
    for (const year of [today.getFullYear() - 1, today.getFullYear()]) {
      for (let month = 1; month <= 12; month++) {
        const key = year + "-" + String(month).padStart(2, "0");
        const saved = byMonth[key];
        const future = year === today.getFullYear() && month > today.getMonth() + 1;
        const seed = (year * 17 + month * 31 + String(c.cu).length * 13) % 10;
        const active = saved ? saved.active : !future && seed < Math.round(freq * 10);
        annualMonthly.push(saved ? { ...saved, year, monthNumber: month } : {
          month: key, year, monthNumber: month, label: labels[month - 1], active,
          ops: active ? 1 + seed % 5 : 0,
          volumeUsd: active ? Math.round(c.vol * (.55 + seed / 12)) : 0,
          spreadAvgBps: active ? +clamp(st.avgAcceptedSpread + (seed - 4.5) * .7, 1, 2000).toFixed(1) : null,
        });
      }
    }
    annualMonthly.forEach(row => {
      if (row.rofPen == null) row.rofPen = row.active
        ? Math.round(Number(row.volumeUsd || 0) * Number(row.spreadAvgBps || 0) / 10000)
        : 0;
    });
    return {
      monthly,
      annualMonthly,
      comparisonYears: [today.getFullYear() - 1, today.getFullYear()],
      activeMonths12m: monthly.filter(m => m.active).length,
      operatedMonths: monthly.filter(m => m.active).map(m => m.month),
      totalOps: st.totalTransactions,
      monthsSinceLast: monthsSince,
      lastOp: null,
      risk,
      riskReason: risk ? "Operaba con frecuencia y lleva " + monthsSince + " meses sin operar." : "",
      spreadMin: view(sMin),
      spreadAvg: view(st.avgAcceptedSpread),
      spreadMax: view(sMax),
      volumeUsd,
      volumePen: Math.round(volumeUsd * fxRef),
      marginUsd: Math.round(volumeUsd * st.avgAcceptedSpread / 10000),
      marginPen: Math.round(volumeUsd * st.avgAcceptedSpread / 10000 * fxRef),
      totalRofPen: Math.round(volumeUsd * st.avgAcceptedSpread / 10000),
      totalRevenue: Math.round(volumeUsd * st.avgAcceptedSpread / 10000),
      fx: fxRef,
      compraOps: Math.round(st.totalTransactions * 0.6),
      ventaOps: Math.round(st.totalTransactions * 0.4),
    };
  }

  const clients = BASE.map((c, idx) => {
    const rng = mulberry32(1000 + idx * 97);
    const st = deriveStats(c, rng);
    const quotes = genQuotes(c, st, rng, 7);
    const hist = spreadHistogram(c, st, rng);
    // product mix
    const mix = {};
    PRODUCTS.forEach((p) => (mix[p] = 0));
    mix[c.product] += 40 + Math.round(rng() * 25);
    let rem = 100 - mix[c.product];
    PRODUCTS.filter((p) => p !== c.product).forEach((p, i, a) => {
      const v = i === a.length - 1 ? rem : Math.round(rng() * rem * 0.6);
      mix[p] += v; rem -= v;
    });
    const ejecutivos = DEMO_EJECUTIVOS[c.trader] || [];
    return {
      ...c,
      archInfo: ARCHS[c.arch],
      stats: st,
      quotes,
      histogram: hist,
      productMix: mix,
      scores: c.s,
      cartera: c.trader,
      ejecutivo: ejecutivos.length ? ejecutivos[idx % ejecutivos.length] : "",
      activity: genActivity(c, st, rng, new Date()),
      rejectedQuoteNotes: genRejectedNotes(c, st, rng),
      notes: genNotes(c, rng),
    };
  });

  // Señales sintéticas para que el modo demo reproduzca la experiencia de
  // Banca Empresa. En datos cargados estas oportunidades llegan calculadas
  // por el backend con tendencia residualizada y benchmark por ticket.
  clients.forEach((client, idx) => {
    if (idx % 3 !== 0 && idx !== 4) return;
    const benchmark = Number(client.stats?.medianAccepted || 12);
    const compression = +(Math.max(1.1, benchmark * (0.09 + (idx % 2) * 0.015))).toFixed(1);
    client.forwardOpportunity = {
      code: "forward_spread_compression",
      product: "Forward",
      action: client.product === "Forward" ? "keep" : "switch",
      title: "Oportunidad de cobertura con Forward",
      message: `El spread del cliente se comprime ${compression.toFixed(1)} bps/mes. Evalúa ofrecer un Forward para asegurar hoy sus condiciones de cobertura.`,
      compressionBpsPerMonth: compression,
      compressionVsBenchmark: +(compression / benchmark).toFixed(3),
      confidence: idx % 2 ? "media" : "alta",
    };
  });

  // Demo carteras catalog (mirrors the backend "carteras" payload contract).
  const DEMO_CARTERAS = TRADERS.map(t => ({ cartera: t, ejecutivos: DEMO_EJECUTIVOS[t] || [] }));

  // ============================================================
  //  PRICING ENGINE  (deterministic behavioral model)
  // ============================================================
  // logistic acceptance model around the client's median accepted spread,
  // modulated by price sensitivity, volatility and relationship.
  function acceptanceProbability(client, q) {
    const s = client.scores, st = client.stats;
    const gap = q.spread - st.medianAccepted;          // bps over comfort
    const sens = 0.18 + (s.price / 100) * 0.42;          // slope per bp
    const volTol = (q.volatility / 100) * (s.risk / 100) * 1.5; // opportunists tolerate vol
    const relBoost = (s.rel / 100) * 0.8;
    const prodAdj = client.productMix[q.product] > 10 ? 0.25 : -0.45; // familiar product
    const z = 1.15 - sens * gap + volTol + relBoost + prodAdj;
    const p = 1 / (1 + Math.exp(-z));
    return clamp(p, 0.01, 0.985);
  }

  function decisionFromProb(p, client) {
    const negBias = client.scores.neg / 100; // negotiators land in "Negocia" more
    const hi = 0.66 - negBias * 0.05;
    const lo = 0.40 + negBias * 0.06;
    if (p >= hi) return "Acepta";
    if (p >= lo) return "Negocia";
    return "Rechaza";
  }

  function solveSpreadForProb(client, q, target) {
    // binary search spread that yields probability ~= target
    let lo = 1, hi = 500;
    for (let i = 0; i < 40; i++) {
      const mid = (lo + hi) / 2;
      const p = acceptanceProbability(client, { ...q, spread: mid });
      if (p > target) lo = mid; else hi = mid;
    }
    // La mesa cotiza en bps enteros: la búsqueda binaria se cierra al entero.
    return Math.round((lo + hi) / 2);
  }

  function counteroffer(client, q) {
    const s = client.scores, st = client.stats;
    const willCounter = clamp((s.neg / 100) * 0.9 + Math.max(0, (q.spread - st.medianAccepted)) * 0.05, 0.04, 0.95);
    const concession = clamp((s.neg / 100) * 2.6 + Math.max(0, q.spread - st.medianAccepted) * 0.25, 1, 5.5);
    const counter = Math.round(clamp(q.spread - concession, st.medianAccepted * 0.85, q.spread));
    return { prob: willCounter, counter, concession: Math.round(concession) };
  }

  function relationshipRisk(client, q) {
    const st = client.stats, s = client.scores;
    const over = Math.max(0, q.spread - st.spreadThreshold);
    const raw = over * (0.07 + (s.rel / 100) * 0.06) + (s.price / 100) * over * 0.04;
    const score = clamp(Math.round(raw * 100), 2, 96);
    let level = "Bajo";
    if (score >= 60) level = "Alto"; else if (score >= 32) level = "Medio";
    return { score, level };
  }

  function simulate(client, q) {
    // q: { spread, volumeUSD, product, pair, tipo, volatility(0-100), channel, trader, tenor }
    const p = acceptanceProbability(client, q);
    const decision = decisionFromProb(p, client);
    const recommended = solveSpreadForProb(client, q, 0.66);
    const conservative = solveSpreadForProb(client, q, 0.85);
    const aggressive = solveSpreadForProb(client, q, 0.60);
    const minimumChargeableProbability = acceptanceProbability(client, { ...q, spread: conservative });
    const maximumChargeableProbability = acceptanceProbability(client, { ...q, spread: aggressive });
    const co = counteroffer(client, q);
    const rr = relationshipRisk(client, q);
    const expRevenue = q.volumeUSD * (q.spread / 10000) * p;
    const maxRevenue = q.volumeUSD * (q.spread / 10000);
    const recRevenue = q.volumeUSD * (recommended / 10000) * acceptanceProbability(client, { ...q, spread: recommended });

    // drivers (signed contributions, for explainability bars)
    const s = client.scores, st = client.stats;
    const gap = q.spread - st.medianAccepted;
    const drivers = [
      { label: "Spread vs. rango del cliente", val: -((0.18 + (s.price / 100) * 0.42) * gap) },
      { label: "Sensibilidad al precio", val: -(s.price / 100) * Math.max(0, gap) * 0.3 },
      { label: "Profundidad de relación", val: (s.rel / 100) * 0.8 },
      { label: "Régimen de volatilidad", val: (q.volatility / 100) * (s.risk / 100) * 1.5 },
      { label: "Familiaridad con producto", val: client.productMix[q.product] > 10 ? 0.25 : -0.45 },
    ].sort((a, b) => Math.abs(b.val) - Math.abs(a.val));

    return {
      probability: p, decision, recommended, conservative, aggressive,
      minimumChargeable: conservative, minimumChargeableProbability,
      maximumChargeable: aggressive, maximumChargeableProbability,
      recommendedProbability: acceptanceProbability(client, { ...q, spread: recommended }),
      counteroffer: co, relationshipRisk: rr,
      expRevenue, maxRevenue, recRevenue, drivers,
      benchmark: Math.round(st.medianAccepted), threshold: Math.round(st.spreadThreshold),
      confidence: clamp(0.55 + client.stats.totalTransactions / 600 + (Math.abs(p - 0.5)) * 0.4, 0.5, 0.95),
    };
  }

  // ---- formatters ----
  const fmt = {
    usd(n) {
      if (n >= 1e6) return "$" + (n / 1e6).toFixed(n >= 1e7 ? 1 : 2) + "M";
      if (n >= 1e3) return "$" + Math.round(n / 1e3) + "K";
      return "$" + Math.round(n);
    },
    usdFull(n) { return "$" + Math.round(n).toLocaleString("en-US"); },
    pct(x, d = 0) { return (x * 100).toFixed(d) + "%"; },
    bps(x) { return (Math.round(x * 10) / 10) + " bps"; },
    pen(n) { return "S/ " + Number(n).toLocaleString("es-PE", { minimumFractionDigits: 4, maximumFractionDigits: 4 }); },
    sol(n) {
      const v = Number(n);
      if (!Number.isFinite(v)) return "—";
      if (Math.abs(v) >= 1e6) return "S/ " + (v / 1e6).toFixed(v >= 1e7 ? 1 : 2) + "M";
      if (Math.abs(v) >= 1e3) return "S/ " + Math.round(v / 1e3) + "K";
      return "S/ " + Math.round(v);
    },
    tc(n) { const v = Number(n); return Number.isFinite(v) && v > 0 ? v.toFixed(4) : "—"; },
    /* Formato de fecha estándar de Human Edge: "25 Junio 2026".
       Acepta ISO (YYYY-MM-DD[THH:MM…]) y mes (YYYY-MM); cualquier otra cosa la
       devuelve tal cual (ya legible). Usar en TODA la app para fechas. */
    date(value) {
      const s = String(value == null ? "" : value).trim();
      if (!s) return "—";
      const M = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"];
      let m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
      if (m) {
        const mo = parseInt(m[2], 10);
        return String(parseInt(m[3], 10)).padStart(2, "0") + " " + (M[mo - 1] || m[2]) + " " + m[1];
      }
      m = s.match(/^(\d{4})-(\d{2})$/);
      if (m) { const mo = parseInt(m[2], 10); return (M[mo - 1] || m[2]) + " " + m[1]; }
      return s;
    },
    /* Variante mes+año para selectores: "Jun 2026". */
    monthYear(ym) {
      const m = String(ym || "").match(/^(\d{4})-(\d{2})/);
      if (!m) return String(ym || "");
      const M = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
      return (M[parseInt(m[2], 10) - 1] || m[2]) + " " + m[1];
    },
  };

  /* ---- FX conversions: spread (pbs) ↔ tipo de cambio cotizado ----
     Convención de mesa: el spread se aplica en PUNTOS sobre el TC — 1 pb = 0.0001
     de PEN, sumado o restado directamente al TC (NO como fracción del precio ni
     como distancia compra-venta). Ej.: TC 3.4510 con 5 pbs → venta 3.4515,
     compra 3.4505.
       Compra → la mesa compra USD → TC bajo el spot  (spot − spread·0.0001)
       Venta  → la mesa vende USD  → TC sobre el spot (spot + spread·0.0001)
     Used wherever Human Edge shows a quote: the trader always sees BOTH the spread
     in bps and the TC it implies (≈ marks values derived with current spot). */
  const FX_PIP = 0.0001;
  const FX_CURRENCIES = [
    { currency: "USD", pair: "USD/PEN", quoteConvention: "pen_per_usd", label: "USD/PEN" },
    { currency: "EUR", pair: "EUR/USD", quoteConvention: "usd_per_div", label: "EUR/USD · Euro" },
    { currency: "GBP", pair: "GBP/USD", quoteConvention: "usd_per_div", label: "GBP/USD · Libra" },
    { currency: "JPY", pair: "USD/JPY", quoteConvention: "div_per_usd", label: "USD/JPY · Yen" },
    { currency: "CHF", pair: "USD/CHF", quoteConvention: "div_per_usd", label: "USD/CHF · Franco suizo" },
    { currency: "BRL", pair: "USD/BRL", quoteConvention: "div_per_usd", label: "USD/BRL · Real" },
    { currency: "CAD", pair: "USD/CAD", quoteConvention: "div_per_usd", label: "USD/CAD · Dólar canadiense" },
    { currency: "AUD", pair: "AUD/USD", quoteConvention: "usd_per_div", label: "AUD/USD · Dólar australiano" },
    { currency: "CLP", pair: "USD/CLP", quoteConvention: "div_per_usd", label: "USD/CLP · Peso chileno" },
    { currency: "COP", pair: "USD/COP", quoteConvention: "div_per_usd", label: "USD/COP · Peso colombiano" },
    { currency: "MXN", pair: "USD/MXN", quoteConvention: "div_per_usd", label: "USD/MXN · Peso mexicano" },
    { currency: "CNY", pair: "USD/CNY", quoteConvention: "div_per_usd", label: "USD/CNY · Yuan" },
  ];
  const fx = {
    currencies: FX_CURRENCIES,
    currency(value) {
      const raw = String(value || "USD").toUpperCase();
      return FX_CURRENCIES.find(item => item.currency === raw || item.pair === raw) || FX_CURRENCIES[0];
    },
    canonicalRate(displayRate, currency) {
      const rate = Number(displayRate);
      const item = fx.currency(currency);
      if (!(rate > 0) || item.currency === "USD") return null;
      return item.quoteConvention === "usd_per_div" ? rate : 1 / rate;
    },
    displayRate(canonicalRate, currency) {
      const rate = Number(canonicalRate);
      const item = fx.currency(currency);
      if (!(rate > 0) || item.currency === "USD") return null;
      return item.quoteConvention === "usd_per_div" ? rate : 1 / rate;
    },
    divisaQuote({ spreadBps, tipo, deskRate, usdPen, currency, volumeUSD, volumeDIV, volumeBasis = "USD" }) {
      const desk = fx.canonicalRate(deskRate, currency);
      const bps = Number(spreadBps), pen = Number(usdPen);
      if (!(desk > 0) || !(bps >= 0) || !(pen > 0)) return null;
      const margin = bps / (10000 * pen);
      if (!(margin >= 0 && margin < 1)) return null;
      const canonical = String(tipo || "").toLowerCase().startsWith("v")
        ? desk / (1 - margin) : desk / (1 + margin);
      let usd, div;
      if (String(volumeBasis).toUpperCase() === "DIV") {
        div = Number(volumeDIV);
        if (!(div > 0)) return null;
        usd = div * canonical;
      } else {
        usd = Number(volumeUSD);
        if (!(usd > 0)) return null;
        div = usd / canonical;
      }
      return {
        clientRate: fx.displayRate(canonical, currency),
        clientRateCanonical: canonical, volumeUSD: usd, volumeDIV: div,
        rofPen: usd * bps / 10000,
      };
    },
    divisaSpreadBps({ clientRate, deskRate, usdPen, currency }) {
      const client = fx.canonicalRate(clientRate, currency);
      const desk = fx.canonicalRate(deskRate, currency);
      const pen = Number(usdPen);
      if (!(client > 0) || !(desk > 0) || !(pen > 0)) return null;
      return Math.abs(client - desk) / client * pen * 10000;
    },
    spot() {
      const live = window.KYO && window.KYO.liveSpot;
      return Number(live) > 0 ? Number(live) : market.spot;
    },
    impliedTc(spreadBps, tipo, spot) {
      const s = Number(spot) > 0 ? Number(spot) : fx.spot();
      const bps = Number(spreadBps);
      if (!Number.isFinite(bps) || !s) return null;
      const sign = String(tipo || "").toLowerCase().startsWith("v") ? 1 : -1;
      return s + sign * bps * FX_PIP;
    },
    impliedSpreadBps(tc, tipo, spot) {
      const s = Number(spot) > 0 ? Number(spot) : fx.spot();
      const v = Number(tc);
      if (!Number.isFinite(v) || v <= 0 || !s) return null;
      const sign = String(tipo || "").toLowerCase().startsWith("v") ? 1 : -1;
      return Math.round(sign * (v - s) / FX_PIP * 10) / 10;
    },
    /* Completes a quote payload before saving: if the trader only typed one of
       (spread, tc), derive the other from the current spot so the database
       always carries both views of the same price. */
    completeQuote(payload) {
      const tipo = payload.tipo || "Compra";
      const spread = Number(payload.spread);
      const tc = Number(payload.tc);
      const hasSpread = Number.isFinite(spread) && spread !== 0;
      const hasTc = Number.isFinite(tc) && tc > 0;
      const quoteCurrency = fx.currency(payload.moneda);
      const isDivisaQuote = String(payload.producto || "Spot").toLowerCase() === "spot"
        && quoteCurrency.currency !== "USD";
      if (isDivisaQuote) {
        if (!hasTc && hasSpread) {
          const quote = fx.divisaQuote({
            spreadBps: spread, tipo, deskRate: payload.tc_tr,
            usdPen: payload.usd_pen_reference, currency: quoteCurrency.currency,
            volumeUSD: payload.volumen_usd, volumeDIV: payload.volumen_div,
            volumeBasis: payload.volume_basis,
          });
          if (quote?.clientRate) payload.tc = quote.clientRate;
        }
        if (hasTc && !hasSpread) {
          const implied = fx.divisaSpreadBps({
            clientRate: tc, deskRate: payload.tc_tr,
            usdPen: payload.usd_pen_reference, currency: quoteCurrency.currency,
          });
          if (implied != null) payload.spread = implied;
        }
        return payload;
      }
      if (!hasTc && hasSpread) {
        const implied = fx.impliedTc(spread, tipo);
        if (implied) payload.tc = +implied.toFixed(4);
      }
      if (hasTc && !hasSpread) {
        const implied = fx.impliedSpreadBps(tc, tipo);
        if (implied != null) payload.spread = implied;
      }
      return payload;
    },
  };

  const BANK_HIERARCHY_CONFIG = {
    "Banca Empresa": [
      { key: "trader", label: "Trader" },
      { key: "cartera", label: "Nivel 1" },
      { key: "level2", label: "Nivel 2" },
      { key: "level3", label: "Nivel 3" },
      { key: "ejecutivo", label: "Ejecutivo" },
      { key: "structure", label: "Structure" },
    ],
    "Banca Corporativa": [
      { key: "trader", label: "Trader" },
      { key: "cartera", label: "Nivel 1" },
      { key: "level2", label: "Nivel 2" },
      { key: "ejecutivo", label: "Sectorista" },
      { key: "structure", label: "Structure" },
      { key: "typology_group", label: "Tipología" },
    ],
    "Banca Corpo": [
      { key: "trader", label: "Trader" },
      { key: "cartera", label: "Nivel 1" },
      { key: "level2", label: "Nivel 2" },
      { key: "ejecutivo", label: "Sectorista" },
      { key: "structure", label: "Structure" },
      { key: "typology_group", label: "Tipología" },
    ],
    "Banca Institucional": [
      { key: "trader", label: "Trader / Sectorista" },
      { key: "oficina", label: "Oficina" },
      { key: "cartera", label: "Nivel 1" },
      { key: "level2", label: "Nivel 2" },
      { key: "structure", label: "Structure" },
    ],
    "Banca Negocio": [
      { key: "trader", label: "Trader" },
      { key: "cartera", label: "Nivel 1" },
      { key: "level2", label: "Nivel 2" },
      { key: "level3", label: "Nivel 3" },
      { key: "ejecutivo", label: "Ejecutivo" },
    ],
    "Banca Inmobiliaria": [
      { key: "trader", label: "Trader / Sectorista" },
      { key: "grupo_economico", label: "Grupo Económico" },
      { key: "cliente_legal", label: "Cliente / Proyecto" },
    ],
  };

  const DEFAULT_USER = {
    name: "", team: "Banca Empresa", position: "Trader", role: "Trader", desk: "Banca Empresa",
    profileId: "", email: "",
    traderName: "", portfolioName: "", ejecutivoName: "", hierarchyFilters: {}, showOnlyOwn: true,
    stats: { totalQuotes: 847, acceptanceRate: 72, totalRevenue: 2340000, avgSpread: 11.8, clientsAssigned: 8 },
    assignedClients: ["CU-10428","CU-30277","CU-70915","CU-11067"],
    pinnedClients: [],
    recentActivity: [
      { type: "quote", desc: "Cotización Alicorp USD/PEN $2M", time: "Hace 15 min", result: "Aceptada" },
      { type: "sim", desc: "Simulación Ferreycorp Forward 90D", time: "Hace 1h" },
      { type: "sim", desc: "Simulación Gloria spot", time: "Hace 2h" },
      { type: "quote", desc: "Cotización Belcorp Forward $1.5M", time: "Hace 3h", result: "Negociada" },
      { type: "data", desc: "Carga Excel — Transacciones Mayo", time: "Ayer" },
      { type: "quote", desc: "Cotización Ransa USD/PEN $800K", time: "Ayer", result: "Aceptada" },
    ],
    preferences: { language: "es", notifications: true, theme: "light" },
  };

  function makeProfileId() {
    try {
      if (globalThis.crypto && typeof globalThis.crypto.randomUUID === "function") return globalThis.crypto.randomUUID();
      if (globalThis.crypto && typeof globalThis.crypto.getRandomValues === "function") {
        const bytes = new Uint8Array(16);
        globalThis.crypto.getRandomValues(bytes);
        bytes[6] = (bytes[6] & 15) | 64;
        bytes[8] = (bytes[8] & 63) | 128;
        const hex = [...bytes].map(value => value.toString(16).padStart(2, "0")).join("");
        return hex.slice(0, 8) + "-" + hex.slice(8, 12) + "-" + hex.slice(12, 16) + "-" + hex.slice(16, 20) + "-" + hex.slice(20);
      }
    } catch (_) { /* fall through to the compatibility generator */ }
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, token => {
      const value = Math.floor(Math.random() * 16);
      return (token === "x" ? value : (value & 3) | 8).toString(16);
    });
  }

  function normalizedProfileId(value) {
    const text = String(value || "").trim();
    return /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(text)
      ? text
      : makeProfileId();
  }

  function canonicalBankProfileName(value) {
    const original = String(value || "").trim();
    const normalized = original.normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[_-]+/g, " ");
    if ([
      "real estate", "banca real estate", "banca negocio real estate",
      "inmobiliaria", "banca inmobiliaria", "banca negocio inmobiliaria",
    ].includes(normalized)) return "Banca Inmobiliaria";
    return original;
  }

  function loadUserProfile() {
    try {
      const raw = localStorage.getItem("kyo_user_profile");
      if (!raw) return { ...DEFAULT_USER, profileId: makeProfileId() };
      const parsed = JSON.parse(raw);
      const profileId = normalizedProfileId(parsed.profileId);
      const team = canonicalBankProfileName(parsed.team || parsed.desk || DEFAULT_USER.team);
      const migrated = { ...DEFAULT_USER, ...parsed, profileId, email: String(parsed.email || "").trim(), team, desk: team };
      if (parsed.profileId !== profileId || parsed.email == null || parsed.team !== team || parsed.desk !== team) {
        localStorage.setItem("kyo_user_profile", JSON.stringify({ ...parsed, profileId, email: migrated.email, team, desk: team }));
      }
      return migrated;
    } catch (_) {
      return { ...DEFAULT_USER, profileId: makeProfileId() };
    }
  }

  function saveUserProfile(next) {
    const position = next?.position || next?.role || DEFAULT_USER.position;
    const team = canonicalBankProfileName(next?.team || next?.desk || DEFAULT_USER.team);
    const fallbackTrader = TRADERS[0] || "";
    const portfolio = next?.portfolioName != null ? next.portfolioName : next?.traderName;
    const allBooks = portfolio === "__all__";
    const hierarchyFilters = { ...(next?.hierarchyFilters || {}) };
    if (portfolio && portfolio !== "__all__") hierarchyFilters.cartera = portfolio;
    else delete hierarchyFilters.cartera;
    if (next?.ejecutivoName) hierarchyFilters.ejecutivo = next.ejecutivoName;
    const merged = {
      ...DEFAULT_USER,
      ...next,
      profileId: normalizedProfileId(next?.profileId || window.KYO?.user?.profileId),
      email: String(next?.email || "").trim(),
      role: position,
      position,
      desk: team,
      team,
      portfolioName: allBooks ? "__all__" : (portfolio || fallbackTrader),
      traderName: allBooks ? "" : (portfolio || fallbackTrader),
      ejecutivoName: next?.ejecutivoName || "",
      hierarchyFilters,
      showOnlyOwn: allBooks ? false : next?.showOnlyOwn !== false,
    };
    localStorage.setItem("kyo_user_profile", JSON.stringify({
      name: merged.name,
      profileId: merged.profileId,
      email: merged.email,
      team: merged.team,
      position: merged.position,
      role: merged.role,
      desk: merged.desk,
      portfolioName: merged.portfolioName,
      traderName: merged.traderName,
      ejecutivoName: merged.ejecutivoName,
      hierarchyFilters: merged.hierarchyFilters,
      showOnlyOwn: merged.showOnlyOwn,
      assignedClients: merged.assignedClients,
      pinnedClients: merged.pinnedClients,
      preferences: merged.preferences,
    }));
    window.KYO.user = { ...window.KYO.user, ...merged };
    return window.KYO.user;
  }

  function hasUserProfile() {
    try {
      const raw = localStorage.getItem("kyo_user_profile");
      if (!raw) return false;
      const parsed = JSON.parse(raw);
      return !!(parsed.name && parsed.team && parsed.position && parsed.portfolioName);
    } catch (_) {
      return false;
    }
  }

  function logoutUser() {
    localStorage.removeItem("kyo_user_profile");
    localStorage.removeItem("kyo_data_mode");
    localStorage.removeItem("kyo_data_filename");
    fetch("/api/data/reset", { method: "POST" }).catch(() => {});
    if (window.KYO?.dataStore) window.KYO.dataStore.resetDemo();
    window.KYO.user = { ...DEFAULT_USER, profileId: makeProfileId() };
    window.dispatchEvent(new CustomEvent("kyo:logout"));
    window.dispatchEvent(new CustomEvent("kyo:user-updated", { detail: window.KYO.user }));
    return window.KYO.user;
  }

  function initials(name) {
    const parts = String(name || BRAND.shortName).trim().split(/\s+/).filter(Boolean);
    return (parts[0]?.[0] || "H") + (parts.length > 1 ? parts[parts.length - 1][0] : "");
  }

  const user = loadUserProfile();

  /* ---- Portfolio model (2026-06 redesign) ----
     La cartera del trader define el universo de la sesión; el ejecutivo es un
     sub-filtro dentro de la cartera. Ambos se propagan a TODA la app vía
     getVisibleClients()/getVisibleOperations() (Home, Leads,
     Clientes, Cotizador leen siempre de aquí). */

  function getCarteraCatalog() {
    const fromBackend = window.KYO?.CARTERAS;
    if (Array.isArray(fromBackend) && fromBackend.length) return fromBackend;
    // Derive from current clients (uploaded books without "Cartera Actual"
    // fall back to trader-as-cartera, same rule as the backend).
    const map = new Map();
    allCurrentClients().forEach(c => {
      const cart = clientCartera(c);
      if (!cart) return;
      if (!map.has(cart)) map.set(cart, new Set());
      if (c.ejecutivo) map.get(cart).add(c.ejecutivo);
    });
    if (!map.size) return DEMO_CARTERAS;
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]))
      .map(([cartera, ejes]) => ({ cartera, ejecutivos: [...ejes].sort() }));
  }

  function getPortfolioOptions() {
    return getCarteraCatalog().map(c => c.cartera);
  }

  function getBankHierarchyConfig(team) {
    const selectedTeam = canonicalBankProfileName(team || window.KYO?.user?.team || window.KYO?.user?.desk || DEFAULT_USER.team);
    return BANK_HIERARCHY_CONFIG[selectedTeam] || BANK_HIERARCHY_CONFIG["Banca Empresa"];
  }

  function hierarchyValue(client, field) {
    if (field === "trader") return clientTrader(client);
    if (field === "cartera") return clientCartera(client);
    return String(client?.[field] || "").trim();
  }

  function currentHierarchyFilters() {
    const u = window.KYO?.user || user;
    const filters = { ...(u.hierarchyFilters || {}) };
    const portfolio = String(u.portfolioName || u.traderName || "").trim();
    if (portfolio && portfolio !== "__all__") filters.cartera = portfolio;
    else delete filters.cartera;
    if (u.ejecutivoName) filters.ejecutivo = String(u.ejecutivoName);
    return filters;
  }

  function getHierarchyOptions(field, selectedFilters, team) {
    const config = getBankHierarchyConfig(team);
    const targetIndex = config.findIndex(item => item.key === field);
    if (targetIndex < 0) return [];
    const filters = selectedFilters || currentHierarchyFilters();
    let candidates = allCurrentClients();
    config.slice(0, targetIndex).forEach(item => {
      const selected = String(filters[item.key] || "").trim().toLowerCase();
      if (selected) candidates = candidates.filter(client => hierarchyValue(client, item.key).toLowerCase() === selected);
    });
    return [...new Set(candidates.map(client => hierarchyValue(client, field)).filter(Boolean))]
      .sort((a, b) => a.localeCompare(b));
  }

  function getEjecutivoOptions(cartera) {
    const cart = cartera || currentPortfolioName();
    if (!cart || cart === "__all__") {
      const all = new Set();
      getCarteraCatalog().forEach(c => (c.ejecutivos || []).forEach(e => all.add(e)));
      return [...all].sort();
    }
    const found = getCarteraCatalog().find(c => c.cartera === cart);
    return found ? (found.ejecutivos || []) : [];
  }

  function currentPortfolioName() {
    const u = window.KYO?.user || user;
    return String(u.portfolioName || u.traderName || "").trim();
  }

  function currentEjecutivoName() {
    const u = window.KYO?.user || user;
    return String(u.ejecutivoName || "").trim();
  }

  function currentTraderName() {
    const u = window.KYO?.user || user;
    const portfolio = String(u.portfolioName || u.traderName || "").trim();
    return portfolio === "__all__" ? "" : portfolio;
  }

  function showOnlyOwnBook() {
    const u = window.KYO?.user || user;
    return u.showOnlyOwn !== false && currentPortfolioName() !== "__all__";
  }

  function allCurrentClients() {
    return (window.KYO && Array.isArray(window.KYO.clients)) ? window.KYO.clients : clients;
  }

  function clientTrader(c) {
    return String(c?.trader || c?.stats?.mainTrader || "").trim();
  }

  function clientCartera(c) {
    return String(c?.cartera || c?.trader || c?.stats?.mainTrader || "").trim();
  }

  function setActivePortfolio(portfolioName) {
    const portfolio = portfolioName || "__all__";
    const saved = saveUserProfile({
      ...window.KYO.user,
      portfolioName: portfolio,
      traderName: portfolio === "__all__" ? "" : portfolio,
      ejecutivoName: "", // changing cartera resets the ejecutivo sub-filter
      hierarchyFilters: portfolio === "__all__" ? {} : { cartera: portfolio },
      showOnlyOwn: portfolio !== "__all__",
    });
    window.dispatchEvent(new CustomEvent("kyo:user-updated", { detail: saved }));
    return saved;
  }

  function setActiveEjecutivo(name) {
    const hierarchyFilters = { ...currentHierarchyFilters(), ejecutivo: name || "" };
    if (!name) delete hierarchyFilters.ejecutivo;
    const saved = saveUserProfile({ ...window.KYO.user, ejecutivoName: name || "", hierarchyFilters });
    window.dispatchEvent(new CustomEvent("kyo:user-updated", { detail: saved }));
    return saved;
  }

  function setActiveHierarchyFilter(field, value) {
    const config = getBankHierarchyConfig();
    const index = config.findIndex(item => item.key === field);
    const filters = { ...currentHierarchyFilters() };
    if (value) filters[field] = value;
    else delete filters[field];
    if (index >= 0) config.slice(index + 1).forEach(item => delete filters[item.key]);
    const cartera = filters.cartera || "__all__";
    const saved = saveUserProfile({
      ...window.KYO.user,
      hierarchyFilters: filters,
      portfolioName: cartera,
      traderName: cartera === "__all__" ? "" : cartera,
      ejecutivoName: filters.ejecutivo || "",
      showOnlyOwn: Object.keys(filters).length > 0,
    });
    window.dispatchEvent(new CustomEvent("kyo:user-updated", { detail: saved }));
    return saved;
  }

  function getVisibleClients() {
    const filters = currentHierarchyFilters();
    const config = getBankHierarchyConfig();
    let visible = allCurrentClients();
    config.forEach(item => {
      const selected = String(filters[item.key] || "").trim().toLowerCase();
      if (!selected) return;
      // Ignore stale filters left by another dataset instead of hiding all data.
      if (visible.some(client => hierarchyValue(client, item.key).toLowerCase() === selected)) {
        visible = visible.filter(client => hierarchyValue(client, item.key).toLowerCase() === selected);
      }
    });
    const pins = new Set((window.KYO?.user?.pinnedClients || user.pinnedClients || []));
    return [...visible].sort((a, b) => {
      const ap = pins.has(a.cu) ? 1 : 0;
      const bp = pins.has(b.cu) ? 1 : 0;
      if (ap !== bp) return bp - ap;
      return (b.stats?.totalVolumeUSD || 0) - (a.stats?.totalVolumeUSD || 0);
    });
  }

  function visibleClientSet() {
    return new Set(getVisibleClients().map(c => c.cu));
  }

  function getVisibleOperations() {
    const allowed = visibleClientSet();
    return (window.KYO.operations || operations).filter(o => allowed.has(o.cu));
  }

  function getVisibleQuotes() {
    const allowed = visibleClientSet();
    return (window.KYO.allQuotes || allQuotes).filter(q => allowed.has(q.cu));
  }

  /* Ticket típico del cliente para una dirección (Compra/Venta): mediana de sus
     operaciones recientes en esa dirección; con pocas cae al flujo reciente
     total y luego al ticket promedio del perfil. Redondeado a incrementos de
     mesa.

     Vive acá, y no en una vista, porque el benchmark depende del monto: si el
     perfil arranca con el ticket PROMEDIO y el Cotizador con el típico, el
     mismo cliente muestra dos precios distintos sin que nada haya cambiado. El
     promedio además se infla con los outliers —de ahí que el perfil abriera
     menos que el Cotizador—, así que la mediana es la referencia correcta. */
  function typicalTicket(client, tipo) {
    if (!client) return null;
    const timeOf = (q) => {
      const t = new Date(q && (q.fecha || q.date)).getTime();
      return Number.isFinite(t) ? t : 0;
    };
    const dir = String(tipo || "").toLowerCase().startsWith("v") ? "v" : "c";
    const recent = [...(client.quotes || [])]
      .filter(q => Number(q.volumeUSD) > 0)
      .sort((a, b) => timeOf(b) - timeOf(a))
      .slice(0, 30);
    const same = recent.filter(q => String(q.tipo || "").toLowerCase().startsWith(dir));
    const pool = (same.length >= 3 ? same : recent).map(q => Number(q.volumeUSD));
    let ticket = null, basis = null;
    if (pool.length) {
      const s = [...pool].sort((a, b) => a - b);
      ticket = s[Math.floor((s.length - 1) / 2)];
      basis = same.length >= 3 ? `sus últimas ${same.length} de ${dir === "v" ? "Venta" : "Compra"}` : "su flujo reciente";
    } else if (Number(client.stats && client.stats.avgTicketUSD) > 0) {
      ticket = Number(client.stats.avgTicketUSD);
      basis = "su ticket promedio";
    }
    if (!ticket) return null;
    const inc = ticket >= 1000000 ? 50000 : ticket >= 100000 ? 10000 : 1000;
    return { value: Math.max(inc, Math.round(ticket / inc) * inc), basis };
  }

  /* Detección compartida de Banca Inmobiliaria. Acepta nombres históricos y
     guarda el usuario como el schema del archivo para que las vistas no
     dependan de una coincidencia literal ni de recargar después del upload. */
  function isRealEstateProfile(profile) {
    const values = profile != null
      ? [profile]
      : [
        window.KYO?.user?.team,
        window.KYO?.user?.desk,
        window.KYO?.dataMeta?.effective_schema,
        window.KYO?.dataMeta?.detected_schema,
        window.KYO?.dataMeta?.requested_schema,
      ];
    return values.some(value => {
      const normalized = String(value || "").normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "").trim().toLowerCase().replace(/[_-]+/g, " ");
      return normalized === "real estate"
        || normalized === "banca real estate"
        || normalized === "banca negocio real estate"
        || normalized === "inmobiliaria"
        || normalized === "banca inmobiliaria"
        || normalized === "banca negocio inmobiliaria";
    });
  }

  /* SQLite quote row (/api/quotes) → shape used everywhere c.quotes is read
     (QuotesTable, "Últimas cotizaciones", strip chart). Keeps `fecha` as the
     raw ISO timestamp so fmt.date() can parse it. */
  function dbQuoteToClientQuote(row) {
    const status = row.estado || "Pendiente";
    const accepted = String(status).toLowerCase().startsWith("acept");
    const spread = row.spread != null && row.spread !== "" ? Number(row.spread) : null;
    const tipoRaw = String(row.tipo || "").trim().toLowerCase();
    return {
      id: row.id, date: row.fecha, fecha: row.fecha,
      product: row.producto || "Spot", pair: row.moneda || "USD/PEN",
      tipo: tipoRaw.startsWith("v") ? "Venta" : "Compra",
      volumeUSD: Number(row.volumen_usd) || 0,
      volumeDIV: Number(row.volumen_div) || 0,
      spreadQuoted: spread,
      tc: row.tc != null && row.tc !== "" ? Number(row.tc) : null,
      deskRate: row.tc_tr != null && row.tc_tr !== "" ? Number(row.tc_tr) : null,
      usdPenReference: row.usd_pen_reference != null ? Number(row.usd_pen_reference) : null,
      rofPen: row.rof_pen != null ? Number(row.rof_pen) : null,
      spreadSource: row.spread_source != null ? Number(row.spread_source) : null,
      quoteConvention: row.quote_convention || null,
      volumeBasis: row.volume_basis || "USD", qualityFlags: row.quality_flags || "",
      accepted,
      counteroffer: row.contraoferta != null && row.contraoferta !== "",
      counterSpread: row.contraoferta != null && row.contraoferta !== "" ? Number(row.contraoferta) : null,
      finalSpread: accepted ? spread : null,
      trader: row.trader || "", channel: row.canal || "Mesa de dinero",
      reason: row.motivo_rechazo || null,
      cu: row.cu || "", clientName: row.cliente || "—", status,
      source: row.source || "manual",
    };
  }

  /* Cotizaciones guardadas a mano (Cotizador, perfil) viven solo en SQLite —
     el libro Excel no las incluye (ver orchestrator._background_phase). Trae
     las del cliente y las fusiona en c.quotes (deduplicando por id) para que
     el perfil y el Cotizador las muestren sin esperar a un reload completo. */
  async function syncClientQuotes(cu) {
    if (!cu) return null;
    try {
      const resp = await fetch("/api/quotes?cu=" + encodeURIComponent(cu));
      const d = await resp.json();
      if (!d || !d.ok || !Array.isArray(d.quotes)) return null;
      const client = (window.KYO.clients || []).find(c => c.cu === cu);
      if (!client) return null;
      if (!Array.isArray(client.quotes)) client.quotes = [];
      const seen = new Set(client.quotes.map(q => q.id));
      const fresh = d.quotes.filter(q => !seen.has(q.id)).map(dbQuoteToClientQuote);
      if (fresh.length) client.quotes = [...fresh, ...client.quotes];
      return client.quotes;
    } catch (e) {
      return null;
    }
  }

  function togglePinnedClient(cu) {
    const current = new Set(window.KYO.user.pinnedClients || []);
    if (current.has(cu)) current.delete(cu); else current.add(cu);
    const saved = saveUserProfile({ ...window.KYO.user, pinnedClients: [...current] });
    // No kyo:user-updated dispatch here on purpose: pinning is reflected by local
    // component re-render (roster/profile), and remounting <main> would reset the
    // open profile tab and reopen the floating panel.
    return saved.pinnedClients;
  }

  function isClientPinned(cu) {
    return (window.KYO?.user?.pinnedClients || []).includes(cu);
  }

  // ---- Operations data (synthetic Excel-like records) ----
  const opRng = mulberry32(7777);
  const operations = [];
  const OP_MONTHS = [
    { label: "May 2026", days: 22 }, { label: "Abr 2026", days: 20 },
    { label: "Mar 2026", days: 21 }, { label: "Feb 2026", days: 18 },
  ];
  OP_MONTHS.forEach(mo => {
    for (let d = 0; d < mo.days; d++) {
      const nOps = 2 + Math.floor(opRng() * 4);
      for (let j = 0; j < nOps; j++) {
        const c = pick(opRng, clients);
        const tipo = pick(opRng, TIPO);
        const product = opRng() < 0.6 ? c.stats.mainProduct : pick(opRng, PRODUCTS);
        const vol = Math.round(clamp(rnorm(opRng, c.vol, c.vol * 0.4), 100000, c.vol * 2.5) / 10000) * 10000;
        const sp = +clamp(rnorm(opRng, c.stats.avgAcceptedSpread, 2.2), 3, 24).toFixed(1);
        const day = clamp(d + 1, 1, 28);
        operations.push({
          id: "OP" + (10000 + operations.length),
          fecha: String(day).padStart(2, "0") + " " + mo.label,
          fechaSort: mo.label.split(" ")[1] + "-" + String(OP_MONTHS.indexOf(mo) + 1).padStart(2,"0") + "-" + String(day).padStart(2,"0"),
          cu: c.cu, nombre: c.name, producto: product, moneda: c.pair,
          tipo, volumenUSD: vol, spread: sp,
          canal: pick(opRng, CHANNELS), ticket: "T" + (100000 + Math.floor(opRng() * 900000)),
          trader: opRng() < 0.65 ? c.stats.mainTrader : pick(opRng, TRADERS),
        });
      }
    }
  });

  // ---- All quotes (aggregated from all clients) ----
  const allQuotes = [];
  clients.forEach(c => {
    (c.quotes || []).forEach(q => {
      allQuotes.push({ ...q, cu: c.cu, clientName: c.name, status: q.accepted ? "Aceptada" : "Rechazada" });
    });
    (c.rejectedQuoteNotes || []).forEach(rn => {
      allQuotes.push({
        id: rn.id, date: rn.date, product: rn.product, pair: rn.pair || c.pair,
        tipo: "Compra", volumeUSD: rn.volumeUSD, spreadQuoted: rn.spreadQuoted,
        accepted: false, counteroffer: !!rn.counterSpread, counterSpread: rn.counterSpread,
        finalSpread: null, trader: rn.trader, channel: "Mesa de dinero",
        reason: rn.reason, notes: rn.notes,
        cu: c.cu, clientName: c.name, status: "Rechazada",
      });
    });
  });

  // ---- Data source mode ----
  const dataStore = {
    mode: localStorage.getItem("kyo_data_mode") || "demo",
    uploadedClients: null,
    filename: localStorage.getItem("kyo_data_filename") || null,
    setMode(m) {
      this.mode = m;
      localStorage.setItem("kyo_data_mode", m);
    },
    getClients() {
      return this.mode === "uploaded" && this.uploadedClients ? this.uploadedClients : clients;
    },
    applyBackendState(state) {
      if (!state || !Array.isArray(state.clients) || !state.clients.length) return;
      const nextMode = (state.mode || state.data_mode) === "uploaded" ? "uploaded" : "demo";
      this.mode = nextMode;
      this.uploadedClients = state.clients;
      this.filename = state.filename || null;
      localStorage.setItem("kyo_data_mode", nextMode);
      if (nextMode === "uploaded" && this.filename) localStorage.setItem("kyo_data_filename", this.filename);
      if (nextMode === "demo") localStorage.removeItem("kyo_data_filename");

      window.KYO.clients = state.clients;
      // Operations are loaded lazily (see loadOperations): the backend ships an
      // empty array + operationsCount in the state, and the full list is fetched
      // from /api/operations only when the Operations view opens. If a backend
      // ever inlines them again, honor that.
      window.KYO.operations = Array.isArray(state.operations) ? state.operations : [];
      window.KYO.operationsCount = Number.isFinite(state.operationsCount)
        ? state.operationsCount : window.KYO.operations.length;
      this._opsLoaded = window.KYO.operations.length > 0;
      this._opsLoading = null;
      window.KYO.allQuotes = Array.isArray(state.allQuotes) ? state.allQuotes : [];

      // Rehydrate per-client fields the backend now omits to keep the payload
      // small: c.quotes (rebuilt from allQuotes by cu — same rows, deduped on
      // the wire) and c.archInfo (static ARCHS data derived from c.arch). Views
      // (client profile, AI notes) keep using c.quotes / c.archInfo unchanged.
      const quotesByCu = {};
      for (const q of window.KYO.allQuotes) {
        (quotesByCu[q.cu] = quotesByCu[q.cu] || []).push(q);
      }
      const archFallback = ARCHS[Object.keys(ARCHS)[0]];
      for (const c of state.clients) {
        if (!Array.isArray(c.quotes)) c.quotes = quotesByCu[c.cu] || [];
        if (!c.archInfo) c.archInfo = ARCHS[c.arch] || archFallback;
      }

      if (Array.isArray(state.products) && state.products.length) window.KYO.PRODUCTS = state.products;
      if (Array.isArray(state.channels) && state.channels.length) window.KYO.CHANNELS = state.channels;
      if (Array.isArray(state.tipo) && state.tipo.length) window.KYO.TIPO = state.tipo;
      if (Array.isArray(state.traders) && state.traders.length) window.KYO.TRADERS = state.traders;
      window.KYO.CARTERAS = Array.isArray(state.carteras) && state.carteras.length ? state.carteras : null;
      window.KYO.dataMeta = state.meta || {};
      window.KYO.modelMeta = state.model || {};
      window.KYO.featuredCache = {};
      window.KYO.calendarCache = {};
      window.KYO.clientCalCache = {};

      // The active cartera may be a demo one that does not exist in the
      // uploaded book — switch to "all" so the uploaded data is visible.
      const uploadedCarteras = new Set(
        state.clients.map(c => clientCartera(c).toLowerCase()).filter(Boolean)
      );
      const active = currentPortfolioName();
      if (active && active !== "__all__" && !uploadedCarteras.has(active.toLowerCase())) {
        setActivePortfolio("__all__");
      }
      // Reset del ejecutivo activo si no existe en el libro nuevo: si no se
      // limpia, el filtro escondería TODOS los clientes/cotizaciones y el
      // selector estaría oculto (sin forma de limpiarlo). Mismo criterio que
      // la cartera de arriba.
      const activeEje = currentEjecutivoName();
      if (activeEje) {
        const uploadedEjes = new Set(
          state.clients.map(c => String(c.ejecutivo || "").toLowerCase()).filter(Boolean)
        );
        if (!uploadedEjes.has(activeEje.toLowerCase())) setActiveEjecutivo("");
      }
    },
    // Lazy fetch of the full operations list (uploaded mode). The dashboard,
    // clients and dashboard views never need it; only Operations does,
    // so we keep it out of the initial state and load it on demand (once).
    // Returns a promise resolving to the operations array.
    loadOperations() {
      if (this.mode !== "uploaded" && !this.uploadedClients) return Promise.resolve(window.KYO.operations || operations);
      if (this._opsLoaded) return Promise.resolve(window.KYO.operations || []);
      if (this._opsLoading) return this._opsLoading;
      this._opsLoading = fetch("/api/operations")
        .then(r => (r.ok ? r.json() : Promise.reject()))
        .then(d => {
          window.KYO.operations = Array.isArray(d.operations) ? d.operations : [];
          this._opsLoaded = true;
          this._opsLoading = null;
          window.dispatchEvent(new CustomEvent("kyo:operations-loaded"));
          return window.KYO.operations;
        })
        .catch(() => { this._opsLoading = null; return window.KYO.operations || []; });
      return this._opsLoading;
    },
    resetDemo() {
      this.mode = "demo";
      this.filename = null;
      localStorage.setItem("kyo_data_mode", "demo");
      localStorage.removeItem("kyo_data_filename");
      if (!this.uploadedClients) {
        window.KYO.clients = clients;
        window.KYO.operations = operations;
        window.KYO.operationsCount = operations.length;
        this._opsLoaded = true;
        this._opsLoading = null;
        window.KYO.allQuotes = allQuotes;
        window.KYO.PRODUCTS = PRODUCTS;
        window.KYO.CHANNELS = CHANNELS;
        window.KYO.TIPO = TIPO;
        window.KYO.TRADERS = TRADERS;
        window.KYO.CARTERAS = null;
        window.KYO.dataMeta = null;
        window.KYO.modelMeta = null;
      }
      window.KYO.featuredCache = {};
      window.KYO.calendarCache = {};
      window.KYO.clientCalCache = {};
    },
  };

  let tradeSenseLeads = [];
  let tradeSenseMeta = {
    generatedAt: null,
    summary: "",
    counts: { total: 0, p1: 0, p2: 0, p3: 0 },
    warnings: [],
  };

  /* ---- Engine result cache (localStorage) ----
     TradeSense results survive reloads. Cache is per data mode so demo
     results never leak into an uploaded book. */
  const ENGINE_CACHE_PREFIX = "kyo_cache:";
  // Compatibility cleanup for installations that cached the retired engine.
  try { localStorage.removeItem(ENGINE_CACHE_PREFIX + "marketpulse"); } catch (e) { /* noop */ }
  function saveEngineCache(key, state) {
    try {
      localStorage.setItem(ENGINE_CACHE_PREFIX + key, JSON.stringify({
        savedAt: new Date().toISOString(),
        mode: localStorage.getItem("kyo_data_mode") || "demo",
        state,
      }));
    } catch (e) { /* quota exceeded → cache skip is harmless */ }
  }
  function loadEngineCache(key) {
    try {
      const raw = JSON.parse(localStorage.getItem(ENGINE_CACHE_PREFIX + key) || "null");
      if (!raw || !raw.state) return null;
      const mode = localStorage.getItem("kyo_data_mode") || "demo";
      if (raw.mode && raw.mode !== mode) return null;
      return raw;
    } catch (e) { return null; }
  }
  /* El guard de arriba solo distingue demo vs. uploaded — si el trader sube un
     NUEVO libro de transacciones mientras ya estaba en modo "uploaded", el
     modo no cambia y TradeSense seguiría mostrando insights del
     archivo ANTERIOR hasta que alguien presione "Actualizar". Se llama al
     reemplazar el dataset activo (nuevo upload o "Volver a demo"). */
  function clearEngineCaches() {
    try {
      localStorage.removeItem(ENGINE_CACHE_PREFIX + "tradesense");
    } catch (e) { /* noop */ }
    tradeSenseLeads = [];
    tradeSenseMeta = { generatedAt: null, summary: "", counts: { total: 0, p1: 0, p2: 0, p3: 0 }, warnings: [] };
    if (window.KYO) {
      window.KYO.tradeSenseLeads = tradeSenseLeads;
      window.KYO.tradeSenseMeta = tradeSenseMeta;
    }
  }

  function tradeSensePayloadClients() {
    return getVisibleClients().map(c => ({
      cu: c.cu,
      name: c.name,
      sector: c.sector,
      segment: c.segment,
      pair: c.pair || c.stats?.mainPair,
      product: c.product || c.stats?.mainProduct,
      trader: c.trader || c.stats?.mainTrader,
      scores: c.scores,
      stats: c.stats,
      productMix: c.productMix,
    }));
  }

  function applyTradeSenseState(state, opts = {}) {
    tradeSenseLeads = Array.isArray(state?.leads) ? state.leads : [];
    tradeSenseMeta = {
      generatedAt: state?.generatedAt || null,
      summary: state?.summary || "",
      counts: state?.counts || { total: tradeSenseLeads.length, p1: 0, p2: 0, p3: 0 },
      warnings: Array.isArray(state?.warnings) ? state.warnings : [],
    };
    if (window.KYO) {
      window.KYO.tradeSenseLeads = tradeSenseLeads;
      window.KYO.tradeSenseMeta = tradeSenseMeta;
    }
    if (!opts.fromCache) saveEngineCache("tradesense", state);
    window.dispatchEvent(new CustomEvent("kyo:tradesense-updated", { detail: tradeSenseMeta }));
    return tradeSenseLeads;
  }

  async function refreshTradeSense(options = {}) {
    const allowed = visibleClientSet();
    const payload = {
      clients: options.clients || tradeSensePayloadClients(),
      operations: options.operations || getVisibleOperations(),
      quotes: options.quotes || getVisibleQuotes(),
    };
    payload.operations = payload.operations.filter(o => !o.cu || allowed.has(o.cu));
    payload.quotes = payload.quotes.filter(q => !q.cu || allowed.has(q.cu));
    const resp = await fetch("/api/tradesense/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok || data.ok === false) throw new Error(data.error || "No se pudo actualizar TradeSense.");
    return applyTradeSenseState(data);
  }

  function getVisibleTradeSenseLeads(extraFilters = {}) {
    const allowed = visibleClientSet();
    let rows = (window.KYO?.tradeSenseLeads || tradeSenseLeads || []).filter(i => !i.cu || allowed.has(i.cu));
    if (extraFilters.cu) rows = rows.filter(i => i.cu === extraFilters.cu);
    if (extraFilters.priority) rows = rows.filter(i => i.priority === extraFilters.priority);
    if (extraFilters.trader) rows = rows.filter(i => String(i.trader || "").toLowerCase() === String(extraFilters.trader).toLowerCase());
    return rows.sort((a, b) => (b.priorityRank || 0) - (a.priorityRank || 0) || (b.score || 0) - (a.score || 0));
  }

  function activeClients() {
    return getVisibleClients();
  }

  /* ---- Featured clients (¿quién cotiza hoy?) ----
     Uploaded book → GET /api/featured (modelo LogReg+GB cacheado por fecha).
     Demo → POST con las operaciones visibles (scoring heurístico). Cache en
     memoria por horizonte para no recomputar al navegar. */
  async function loadFeatured(horizon = "day") {
    const cache = (window.KYO.featuredCache = window.KYO.featuredCache || {});
    const key = horizon + ":" + new Date().toISOString().slice(0, 10) + ":" + (dataStore.mode || "demo");
    if (cache[key]) return cache[key];
    let data;
    if (dataStore.mode === "uploaded") {
      const resp = await fetch("/api/featured?horizon=" + encodeURIComponent(horizon));
      data = await resp.json();
    } else {
      const ops = (window.KYO.operations || operations);
      const resp = await fetch("/api/featured", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ operations: ops, clients: allCurrentClients(), horizon }),
      });
      data = await resp.json();
    }
    if (!data || data.ok === false) throw new Error((data && data.error) || "Featured no disponible.");
    // Enriquecer cada fila con datos del cliente (nombre, cartera, stats) en
    // AMBOS modos: el payload de /api/featured solo trae el CU.
    if (data && Array.isArray(data.clients)) {
      const byCu = {};
      allCurrentClients().forEach(c => { byCu[c.cu] = c; });
      data.clients.forEach(row => {
        const c = byCu[row.cu];
        if (c) {
          row.name = c.name;
          row.cartera = clientCartera(c);
          row.ejecutivo = c.ejecutivo || "";
          row.segment = c.segment || c.arch || "";
          row.riesgo = c.activity && c.activity.risk ? "Riesgo" : "";
          row.riskFlag = !!(c.activity && c.activity.risk);
          row.acceptanceRate = c.stats ? c.stats.acceptanceRate : null;
          row.medianSpread = c.stats ? c.stats.medianAccepted : null;
          row.lastOp = c.activity ? c.activity.lastOp : null;
          row.lastQuote = Array.isArray(c.quotes) && c.quotes.length ? (c.quotes[0].date || null) : null;
          row.quotesHist = Array.isArray(c.quotes) ? c.quotes.length : null;
          row.monthsSinceLast = c.activity ? c.activity.monthsSinceLast : null;
          row.avgTicket = c.stats ? c.stats.avgTicketUSD : null;
          row.totalVolumeUSD = c.stats ? c.stats.totalVolumeUSD : null;
          row.opsHist = row.opsHist ?? (c.stats ? c.stats.totalTransactions : null);
          row.moneda = c.main_moneda || c.pair || "USD/PEN";
          row.canal = "";
          row.estado = "";
        }
      });
    }
    cache[key] = data;
    return data;
  }

  function getVisibleFeatured(data) {
    if (!data || !Array.isArray(data.clients)) return [];
    const allowed = visibleClientSet();
    return data.clients.filter(r => allowed.has(r.cu));
  }

  function calendarRequestAnchor(view, dateIso) {
    const raw = /^\d{4}-\d{2}-\d{2}$/.test(String(dateIso || ""))
      ? String(dateIso).slice(0, 10)
      : new Date().toISOString().slice(0, 10);
    if (view === "month") return raw.slice(0, 7) + "-01";
    const date = new Date(raw + "T00:00:00");
    date.setDate(date.getDate() - ((date.getDay() + 6) % 7));
    return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0") + "-" + String(date.getDate()).padStart(2, "0");
  }

  function isRecord(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function isValidCalendarPayload(data) {
    if (!isRecord(data) || data.ok !== true || !isRecord(data.days)) return false;
    return Object.entries(data.days).every(([iso, rows]) => (
      /^\d{4}-\d{2}-\d{2}$/.test(iso)
      && Array.isArray(rows)
      && rows.every(row => isRecord(row))
    ));
  }

  /* ---- Calendario predictivo (semanal Lun–Vie / mensual) ----
     GET /api/featured/calendar?view=week|month&date=ISO. Devuelve, por cada día
     hábil, los clientes con P(opera ese día) ≥ 0.4. La clave mensual usa
     YYYY-MM y la semanal el lunes, para que cambiar la selección local no vuelva
     a ejecutar el mismo cálculo del backend. */
  async function loadFeaturedCalendar(view = "week", dateIso) {
    if (dataStore.mode !== "uploaded") {
      return { ok: false, view, days: {}, demo: true };
    }
    const safeView = view === "month" ? "month" : "week";
    const anchor = calendarRequestAnchor(safeView, dateIso);
    const cache = (window.KYO.calendarCache = window.KYO.calendarCache || {});
    const period = safeView === "month" ? anchor.slice(0, 7) : anchor;
    const key = safeView + ":" + period + ":" + (dataStore.mode || "demo");
    if (cache[key]) return cache[key];
    const qs = new URLSearchParams({ view: safeView });
    qs.set("date", anchor);
    qs.set("threshold", "0.4");
    const resp = await fetch("/api/featured/calendar?" + qs.toString());
    if (!resp.ok) {
      const failure = await resp.json().catch(error => {
        if (error && error.name === "AbortError") throw error;
        return null;
      });
      const detail = failure && (failure.detail || failure.error);
      throw new Error(detail || "Calendario no disponible (HTTP " + (resp.status || "error") + ").");
    }
    const data = await resp.json().catch(error => {
      if (error && error.name === "AbortError") throw error;
      return null;
    });
    if (!isValidCalendarPayload(data)) {
      throw new Error((data && (data.detail || data.error)) || "Respuesta inválida del Calendario.");
    }
    cache[key] = data;
    return data;
  }

  function isFiniteNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
  }

  function isValidPricingResult(result, item) {
    if (!isRecord(result) || !isRecord(item)) return false;
    const id = item.id == null ? "" : String(item.id);
    const cu = item.cu == null ? "" : String(item.cu).trim();
    if (result.id == null || String(result.id) !== id) return false;
    if (typeof result.cu !== "string" || result.cu !== cu) return false;

    const numericFields = [
      "conservative", "recommended", "aggressive", "benchmark",
      "recommendedProbability", "confidence",
    ];
    if (!numericFields.every(field => isFiniteNumber(result[field]))) return false;
    if (result.conservative <= 0 || result.recommended <= 0
        || result.aggressive <= 0 || result.benchmark <= 0) return false;
    if (result.conservative > result.recommended
        || result.recommended > result.aggressive) return false;
    if (result.recommendedProbability < 0 || result.recommendedProbability > 1
        || result.confidence < 0 || result.confidence > 1) return false;
    if (typeof result.benchmarkSource !== "string" || !result.benchmarkSource.trim()) return false;
    if (typeof result.acceptanceSource !== "string" || !result.acceptanceSource.trim()) return false;
    return true;
  }

  /* Cotizador batch compartido por Calendario. El llamador entrega ofertas ya
     deduplicadas; este helper solo respeta el límite del endpoint y conserva el
     orden/ID a través de todos los chunks. Un fallo rechaza la operación completa
     para que la UI muestre "Resultado no disponible" sin fabricar rangos. */
  async function simulatePricingBatch(items, options = {}) {
    const source = Array.isArray(items) ? items : [];
    if (!source.length) return [];
    const results = [];
    for (let start = 0; start < source.length; start += 500) {
      const chunk = source.slice(start, start + 500);
      const response = await fetch("/api/pricing/simulate-batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: options.signal,
        body: JSON.stringify({ items: chunk }),
      });
      const data = await response.json().catch(error => {
        if (error && error.name === "AbortError") throw error;
        return {};
      });
      if (!response.ok || !isRecord(data) || data.ok !== true || !Array.isArray(data.results)) {
        const detail = isRecord(data) && (data.detail || data.error);
        throw new Error(detail || "Resultado del Cotizador no disponible.");
      }
      const expectedIds = chunk.map(item => item && item.id != null ? String(item.id) : "");
      const expected = new Set(expectedIds);
      const byId = new Map();
      const malformedRequest = expected.size !== chunk.length || expectedIds.some(id => !id);
      const malformedResults = data.results.some(result => {
        if (!isRecord(result) || result.id == null) return true;
        const id = String(result.id);
        if (!expected.has(id) || byId.has(id)) return true;
        byId.set(id, result);
        return false;
      });
      const invalidContract = !malformedRequest && !malformedResults
        && chunk.some(item => !isValidPricingResult(byId.get(String(item.id)), item));
      if (malformedRequest || malformedResults || invalidContract
          || byId.size !== expected.size || data.results.length !== chunk.length) {
        throw new Error("Respuesta incompleta o inválida del Cotizador.");
      }
      results.push(...expectedIds.map(id => byId.get(id)));
    }
    return results;
  }

  /* Pronóstico por día para UN cliente (perfil): probabilidad de operar cada día
     hábil del mes. GET /api/featured/client?cu=...&view=month&date=ISO. */
  async function loadClientCalendar(cu, view = "month", dateIso) {
    if (dataStore.mode !== "uploaded") return { ok: false, days: {}, demo: true, cu };
    const anchor = dateIso || new Date().toISOString().slice(0, 10);
    const cache = (window.KYO.clientCalCache = window.KYO.clientCalCache || {});
    const key = cu + ":" + view + ":" + anchor;
    if (cache[key]) return cache[key];
    const qs = new URLSearchParams({ cu, view, date: anchor });
    const resp = await fetch("/api/featured/client?" + qs.toString());
    const data = await resp.json();
    if (!data || data.ok === false) {
      if (data && data.status === "no_data") return { ok: false, days: {}, status: "no_data", cu };
      throw new Error((data && data.error) || "Pronóstico no disponible.");
    }
    cache[key] = data;
    return data;
  }

  /* Filtra el calendario a la cartera/ejecutivo activos y enriquece cu→nombre. */
  function getVisibleFeaturedCalendar(data) {
    if (!data || !data.days) return {};
    const allowed = visibleClientSet();
    const byCu = {};
    allCurrentClients().forEach(c => { byCu[c.cu] = c; });
    const out = {};
    Object.entries(data.days).forEach(([iso, rows]) => {
      out[iso] = (rows || []).filter(r => allowed.has(r.cu)).map(r => {
        const c = byCu[r.cu];
        return {
          ...r,
          name: c ? c.name : r.cu,
          cartera: c ? clientCartera(c) : "",
          ejecutivo: c ? (c.ejecutivo || "") : "",
          grupoEconomico: c ? (c.grupoEconomicoDisplay || "") : "",
          clienteLegal: c ? (c.cliente_legal || "") : "",
          segment: c ? (c.segment || c.arch || "") : "",
          riesgo: c && c.activity && c.activity.risk ? "Riesgo" : "",
          riskFlag: !!(c && c.activity && c.activity.risk),
          medianSpread: c && c.stats ? c.stats.medianAccepted : null,
          acceptanceRate: c && c.stats ? c.stats.acceptanceRate : null,
          avgTicket: c && c.stats ? c.stats.avgTicketUSD : null,
          totalVolumeUSD: c && c.stats ? c.stats.totalVolumeUSD : null,
          opsHist: r.opsHist ?? (c && c.stats ? c.stats.totalTransactions : null),
          lastOp: c && c.activity ? c.activity.lastOp : null,
          monthsSinceLast: c && c.activity ? c.activity.monthsSinceLast : null,
          lastQuote: c && Array.isArray(c.quotes) && c.quotes.length ? (c.quotes[0].date || null) : null,
          quotesHist: c && Array.isArray(c.quotes) ? c.quotes.length : null,
          moneda: c ? (c.main_moneda || c.pair || "USD/PEN") : "USD/PEN",
          canal: "",
          estado: "",
        };
      });
    });
    return out;
  }

  const CALENDAR_VIEWS_KEY = "kyo_calendar_views";

  function migrateCalendarVisibleColumns(visibleColumns) {
    if (!visibleColumns || typeof visibleColumns !== "object" || Array.isArray(visibleColumns)) return visibleColumns;
    const clean = columns => Array.isArray(columns)
      ? [...new Set(columns.filter(column => typeof column === "string" && column !== "spread"))]
      : columns;
    const migrated = { ...visibleColumns };
    if (Array.isArray(migrated.week)) migrated.week = clean(migrated.week);
    const monthSource = Array.isArray(migrated.month)
      ? migrated.month
      : Array.isArray(migrated.day) ? migrated.day : null;
    if (monthSource) migrated.month = clean(monthSource);
    delete migrated.day;
    return migrated;
  }

  function getSavedCalendarViews() {
    try {
      const rows = JSON.parse(localStorage.getItem(CALENDAR_VIEWS_KEY) || "[]");
      if (!Array.isArray(rows)) return [];
      // `day` existió hasta 2026: se conserva la vista del usuario, pero se abre
      // en Mes. La selección concreta se valida contra el mes al restaurarla.
      return rows.map(row => ({
        ...row,
        view: row && row.view === "week" ? "week" : "month",
        ...(row && row.visibleColumns ? { visibleColumns: migrateCalendarVisibleColumns(row.visibleColumns) } : {}),
      }));
    } catch (e) {
      return [];
    }
  }

  function saveCalendarView(viewState) {
    const name = String(viewState && viewState.name || "").trim();
    if (!name) throw new Error("Nombre de vista requerido.");
    const next = {
      ...viewState,
      name,
      view: viewState && viewState.view === "week" ? "week" : "month",
      visibleColumns: migrateCalendarVisibleColumns(viewState && viewState.visibleColumns),
      selectedDays: Array.isArray(viewState && viewState.selectedDays)
        ? [...new Set(viewState.selectedDays.map(value => String(value).slice(0, 10)))].sort()
        : [],
      updatedAt: new Date().toISOString(),
    };
    const rows = getSavedCalendarViews().filter(v => String(v.name).toLowerCase() !== name.toLowerCase());
    rows.unshift(next);
    localStorage.setItem(CALENDAR_VIEWS_KEY, JSON.stringify(rows.slice(0, 30)));
    return rows.slice(0, 30);
  }

  function deleteCalendarView(name) {
    const target = String(name || "").toLowerCase();
    const rows = getSavedCalendarViews().filter(v => String(v.name || "").toLowerCase() !== target);
    localStorage.setItem(CALENDAR_VIEWS_KEY, JSON.stringify(rows));
    return rows;
  }

  async function exportCalendar(payload) {
    const resp = await fetch("/api/featured/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    });
    if (!resp.ok) {
      const detail = await resp.text().catch(() => "");
      throw new Error(detail || "No se pudo exportar el calendario.");
    }
    const blob = await resp.blob();
    const cd = resp.headers.get("Content-Disposition") || "";
    const m = cd.match(/filename="?([^"]+)"?/i);
    const filename = m ? m[1] : "calendario_operaciones.xlsx";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 0);
    return filename;
  }

  /* ---- Export de perfil de cliente a Excel (multi-hoja, backend) ---- */
  async function exportClientProfile(client, notes) {
    const resp = await fetch("/api/clients/profile-export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client,
        notes: notes || client.notes || [],
        generatedBy: (window.KYO.user && window.KYO.user.name) || "",
      }),
    });
    if (!resp.ok) {
      const detail = await resp.text().catch(() => "");
      throw new Error(detail || "No se pudo exportar el perfil.");
    }
    const blob = await resp.blob();
    const cd = resp.headers.get("Content-Disposition") || "";
    const m = cd.match(/filename="?([^"]+)"?/i);
    const filename = m ? m[1] : "perfil_cliente.xlsx";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 0);
    return filename;
  }

  /* ---- Export del estado actual del Cotizador (una sola hoja, backend) ---- */
  async function exportPricing(payload) {
    const resp = await fetch("/api/pricing/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...(payload || {}),
        generatedAt: new Date().toISOString(),
        generatedBy: (window.KYO.user && window.KYO.user.name) || "",
      }),
    });
    if (!resp.ok) {
      const detail = await resp.text().catch(() => "");
      throw new Error(detail || "No se pudo exportar el Cotizador.");
    }
    const blob = await resp.blob();
    const encoded = resp.headers.get("X-Download-Filename");
    const filename = encoded ? decodeURIComponent(encoded) : "cotizador.xlsx";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 0);
    return filename;
  }

  /* ---- Unified leads (Accionables de TradeSense) ---- */
  async function loadUnifiedLeads(filters = {}) {
    const qs = new URLSearchParams();
    Object.entries(filters || {}).forEach(([k, v]) => { if (v) qs.set(k, v); });
    const resp = await fetch("/api/leads/unified" + (qs.toString() ? "?" + qs.toString() : ""));
    const data = await resp.json();
    if (!resp.ok || data.ok === false) throw new Error(data.error || "No se pudieron leer los accionables.");
    return data;
  }

  async function generateUnifiedLeads() {
    // Make sure TradeSense state exists server-side and index TradeSense in
    // the unified store.
    try {
      await refreshTradeSense();
    } catch (e) { /* engine state may already exist server-side */ }
    const resp = await fetch("/api/leads/unified/generate", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
    });
    const data = await resp.json();
    if (!resp.ok || data.ok === false) throw new Error(data.error || "No se pudieron generar los accionables.");
    return data;
  }

  async function updateUnifiedLead(id, changes) {
    const resp = await fetch("/api/leads/unified/update", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, changes }),
    });
    return resp.json();
  }

  function getVisibleUnifiedLeads(rows) {
    // Leads without a client always pass; client-tagged leads must belong to
    // the active cartera/ejecutivo (visibleClientSet). If no clients are loaded
    // yet, don't over-filter — show everything until the roster arrives.
    if (!allCurrentClients().length) return rows || [];
    const allowed = visibleClientSet();
    return (rows || []).filter(r => !r.cu || allowed.has(r.cu));
  }

  function generateTracker() {
    const allowed = new Set(activeClients().map(c => c.cu));
    const leads = getVisibleTradeSenseLeads ? getVisibleTradeSenseLeads() : [];
    const fromTradeSense = (leads || []).slice(0, 8).map((lead, idx) => {
      const priority = lead.priority === "P1" ? "high" : lead.priority === "P2" ? "medium" : "low";
      return {
        id: "TSK-" + (lead.id || idx),
        task: (lead.recommendedAction || lead.summary || "Accionar lead TradeSense").replace(/\.$/, ""),
        client: lead.clientName || lead.cu,
        cu: lead.cu,
        due: lead.priority === "P1" ? "Hoy" : lead.priority === "P2" ? "48h" : "Esta semana",
        status: "pending",
        priority,
        source: "TradeSense",
        leadType: lead.leadType,
        score: lead.score,
      };
    }).filter(t => !t.cu || allowed.has(t.cu));
    if (fromTradeSense.length) return fromTradeSense;

    return [
      { id: "T1", task: "Seguimiento cotización rechazada Alicorp", client: "Alicorp", cu: "CU-10428", due: "05 Jun", status: "pending", priority: "high" },
      { id: "T2", task: "Renovar forward Ferreycorp 90D", client: "Ferreycorp", cu: "CU-20911", due: "07 Jun", status: "pending", priority: "high" },
      { id: "T3", task: "Reunión trimestral Gloria", client: "Gloria", cu: "CU-30277", due: "10 Jun", status: "pending", priority: "medium" },
      { id: "T4", task: "Propuesta NDF Camposol", client: "Camposol", cu: "CU-50834", due: "06 Jun", status: "in-progress", priority: "medium" },
      { id: "T5", task: "Revisar spread competitivo Belcorp", client: "Belcorp", cu: "CU-11067", due: "08 Jun", status: "pending", priority: "low" },
      { id: "T6", task: "Onboarding Nexa — Swap structures", client: "Nexa Resources", cu: "CU-13854", due: "12 Jun", status: "in-progress", priority: "high" },
    ].filter(t => allowed.has(t.cu));
  }

  // ---- Per-client reminders (actionable, for the floating panel carousel) ----
  // Combines tracker tasks for the client + behavior-derived actions + recent
  // rejected quotes, into a navigable list of next actions.
  function generateClientReminders(c) {
    if (!c) return [];
    const out = [];
    const s = c.scores || {}, st = c.stats || {};

    // 1) Tracker tasks assigned to this client.
    (generateTracker() || []).filter(t => t.cu === c.cu && t.status !== "done").forEach(t => {
      out.push({ id: t.id, icon: "check", tone: "var(--blue)", title: t.task,
        body: "Vence " + t.due + " · prioridad " + (t.priority === "high" ? "alta" : t.priority === "medium" ? "media" : "baja"),
        action: "Ver cliente", view: "clients", cu: c.cu, due: t.due, priority: t.priority });
    });

    // 2) Behavior-derived next actions.
    if (s.price >= 70) out.push({ id: "R-price-" + c.cu, icon: "target", tone: "var(--reject)",
      title: "Revisar pricing competitivo", body: "Sensibilidad " + s.price + "/100. Cotizar cerca de " + st.medianAccepted + " bps en la próxima oportunidad.",
      action: "Simular", view: "simulator", cu: c.cu, priority: "high" });
    if (s.rel >= 78) out.push({ id: "R-rel-" + c.cu, icon: "shield", tone: "var(--green-700)",
      title: "Fortalecer la relación", body: "Relación fuerte (" + s.rel + "/100). Agendar revisión y asegurar continuidad de servicio.",
      action: "Agendar", view: "agenda", cu: c.cu, priority: "medium" });
    if (s.soph >= 80 && (c.productMix?.Forward || 0) < 25) out.push({ id: "R-prod-" + c.cu, icon: "layers", tone: "var(--blue)",
      title: "Proponer cobertura (Forward/NDF)", body: "Cliente sofisticado con bajo uso de forwards. Oportunidad de cross-sell.",
      action: "Simular", view: "simulator", cu: c.cu, priority: "medium" });
    if (s.urg >= 80) out.push({ id: "R-urg-" + c.cu, icon: "zap", tone: "var(--gold-600)",
      title: "Ofrecer ejecución prioritaria", body: "Cliente urgente; una línea directa puede capturar más volumen.",
      action: "Ver cliente", view: "clients", cu: c.cu, priority: "low" });

    // 3) Recent rejected quotes → follow up.
    (c.rejectedQuoteNotes || []).slice(0, 2).forEach((rn, i) => {
      out.push({ id: "R-rej-" + c.cu + "-" + i, icon: "alert", tone: "var(--negotiate)",
        title: "Seguimiento de rechazo " + rn.product, body: "Cotizado " + rn.spreadQuoted + " bps · " + (rn.reason || "sin motivo") + ". Reabordar con mejor nivel.",
        action: "Simular", view: "simulator", cu: c.cu, priority: "high" });
    });

    return out;
  }

  // ---- Agenda comercial -------------------------------------------------
  // La agenda siempre pertenece al perfil local estable, no al nombre visible
  // (que el usuario puede editar). Todos los helpers consultan al servidor: no
  // hay cache local que pueda dejar badges o compromisos desactualizados.
  function agendaOwner() {
    const current = window.KYO?.user || user || {};
    const ownerId = normalizedProfileId(current.profileId);
    if (current.profileId !== ownerId) {
      current.profileId = ownerId;
      try {
        const raw = JSON.parse(localStorage.getItem("kyo_user_profile") || "null");
        if (raw) localStorage.setItem("kyo_user_profile", JSON.stringify({ ...raw, profileId: ownerId }));
      } catch (_) { /* an in-memory owner is still valid for this session */ }
    }
    return {
      id: ownerId,
      ownerId,
      name: String(current.name || "Usuario Human Edge").trim(),
      email: String(current.email || "").trim(),
    };
  }

  function agendaOwnerId(explicit) {
    return String(explicit || agendaOwner().ownerId || "").trim();
  }

  function agendaQuery(params) {
    const search = new URLSearchParams();
    Object.entries(params || {}).forEach(([key, value]) => {
      if (value == null || value === "") return;
      search.set(key, typeof value === "boolean" ? String(value) : String(value));
    });
    const text = search.toString();
    return text ? "?" + text : "";
  }

  async function agendaJsonRequest(path, options = {}) {
    const fetchOptions = { method: options.method || "GET", signal: options.signal };
    if (Object.prototype.hasOwnProperty.call(options, "body")) {
      fetchOptions.headers = { "Content-Type": "application/json" };
      fetchOptions.body = JSON.stringify(options.body);
    }
    const label = options.label || "Agenda";
    const response = await fetch(path, fetchOptions);
    let data;
    try { data = await response.json(); }
    catch (_) { throw new Error("La " + label + " devolvió una respuesta inválida."); }
    if (!response.ok || !data || typeof data !== "object" || Array.isArray(data) || data.ok !== true) {
      const detail = data && (data.detail || data.error);
      const message = typeof detail === "string"
        ? detail
        : Array.isArray(detail) && detail.length
          ? detail.map(entry => entry?.msg || String(entry)).join(" · ")
          : "No se pudo completar la operación de " + label + ".";
      throw new Error(message);
    }
    return data;
  }

  function agendaMutationDone(detail) {
    window.dispatchEvent(new CustomEvent("kyo:agenda-updated", { detail: detail || {} }));
    return detail;
  }

  /* ---- Checklist de seguimiento del Calendario ----
     Marca por cliente y día a quién ya contactó / cotizó el trader. Vive en
     SQLite scopeado por el mismo profileId estable que la Agenda (agendaOwner),
     no en localStorage: la mesa necesita que sobreviva a recargar el libro.
     Se emite un evento propio y no `kyo:agenda-updated` porque ese dispara un
     refetch completo de compromisos en el Calendario. */
  function followupKey(date, cu) {
    return String(date || "").slice(0, 10) + ":" + String(cu == null ? "" : cu);
  }

  async function loadClientFollowups(filters = {}) {
    const query = agendaQuery({
      ownerId: agendaOwnerId(filters.ownerId),
      dateFrom: filters.dateFrom,
      dateTo: filters.dateTo,
    });
    const data = await agendaJsonRequest("/api/clients/followups" + query, {
      signal: filters.signal, label: "lista de seguimiento",
    });
    const byKey = {};
    (Array.isArray(data.followups) ? data.followups : []).forEach(item => {
      byKey[followupKey(item.date, item.cu)] = item;
    });
    return { items: data.followups || [], byKey };
  }

  async function setClientFollowup(followup = {}, options = {}) {
    const body = { ownerId: agendaOwnerId(followup.ownerId), cu: String(followup.cu || ""), date: String(followup.date || "").slice(0, 10) };
    // Sólo viajan las casillas que el trader tocó: el backend conserva la otra.
    if (followup.contacted !== undefined) body.contacted = !!followup.contacted;
    if (followup.quoted !== undefined) body.quoted = !!followup.quoted;
    const data = await agendaJsonRequest("/api/clients/followups", {
      method: "POST", body, signal: options.signal, label: "lista de seguimiento",
    });
    window.dispatchEvent(new CustomEvent("kyo:followups-updated", { detail: data.followup || {} }));
    return data.followup;
  }

  /* Estado comercial binario. Una operación del detalle fue concretada y por
     ello es Aceptada; Rechazada exige un estado o booleano explícito. */
  function quoteStatus(row) {
    const explicit = String(row?.status || row?.estado || "").trim().toLowerCase();
    if (explicit.startsWith("ejecut") || explicit.startsWith("operad")) return "Aceptada";
    if (explicit.startsWith("acept")) return "Aceptada";
    if (explicit.startsWith("rech")) return "Rechazada";
    if (explicit.startsWith("negoc")) return "Negociada";
    if (explicit.startsWith("pend")) return "Pendiente";
    if (["operation", "execution", "executed"].includes(String(row?.recordType || row?.record_type || "").toLowerCase())) return "Aceptada";
    if (Object.prototype.hasOwnProperty.call(row || {}, "accepted") && typeof row.accepted === "boolean") {
      return row.accepted ? "Aceptada" : "Rechazada";
    }
    return "Pendiente";
  }

  /* ROF PEN de una fila (operación del libro o cotización guardada). El valor
     del libro manda; si no vino —columna ausente, celda vacía, cotización
     capturada sin ROF— se reconstruye con la relación canónica del proyecto
     (ROF_PEN = volumen_usd × spread / 10.000) en vez de mostrar S/ 0. */
  function quoteRofPen(row) {
    const raw = row && (row.rofPen ?? row.rof_pen ?? row.rof);
    const saved = Number(raw);
    if (raw !== null && raw !== undefined && raw !== "" && Number.isFinite(saved)) return saved;
    const volume = Number(row && (row.volumeUSD ?? row.volumenUSD ?? row.volumen_usd ?? row.amountUsd ?? row.amount_usd));
    const spread = Number(row && (row.spreadEconomic ?? row.spreadQuoted ?? row.spread ?? row.finalSpread));
    if (!Number.isFinite(volume) || volume <= 0 || !Number.isFinite(spread) || spread <= 0) return null;
    return volume * spread / 10000;
  }

  function agendaCanonicalDirection(value) {
    const normalized = String(value == null ? "" : value).trim().toLowerCase().replace(/[\s_\-/]+/g, " ");
    const compact = normalized.replace(/\s/g, "");
    if (["v", "venta", "sell", "sale"].includes(compact) || normalized.startsWith("venta ")) return "Venta";
    return "Compra";
  }

  async function loadAgendaItems(filters = {}) {
    const date = filters.date ? String(filters.date).slice(0, 10) : "";
    const query = {
      ownerId: agendaOwnerId(filters.ownerId),
      cu: filters.cu == null || filters.cu === "" ? undefined : String(filters.cu),
      dateFrom: filters.dateFrom || date || undefined,
      dateTo: filters.dateTo || date || undefined,
      status: filters.status || undefined,
      includeCompleted: filters.includeCompleted === true,
    };
    return agendaJsonRequest("/api/agenda/items" + agendaQuery(query), { signal: filters.signal });
  }

  async function loadAgendaItem(id, options = {}) {
    const itemId = String(id || "").trim();
    if (!itemId) throw new Error("Falta el identificador del compromiso.");
    return agendaJsonRequest("/api/agenda/items/" + encodeURIComponent(itemId) + agendaQuery({ ownerId: agendaOwnerId(options.ownerId) }), { signal: options.signal });
  }

  async function createAgendaItem(item = {}, options = {}) {
    const body = { ...item, ownerId: agendaOwnerId(item.ownerId || options.ownerId) };
    if (Object.prototype.hasOwnProperty.call(body, "cu") && body.cu != null) body.cu = String(body.cu);
    if (Object.prototype.hasOwnProperty.call(body, "direction")) body.direction = agendaCanonicalDirection(body.direction);
    const data = await agendaJsonRequest("/api/agenda/items", { method: "POST", body, signal: options.signal });
    return agendaMutationDone(data);
  }

  async function updateAgendaItem(id, changes = {}, options = {}) {
    const itemId = String(id || "").trim();
    if (!itemId) throw new Error("Falta el identificador del compromiso.");
    const body = { ...changes, ownerId: agendaOwnerId(changes.ownerId || options.ownerId) };
    if (Object.prototype.hasOwnProperty.call(body, "cu") && body.cu != null) body.cu = String(body.cu);
    if (Object.prototype.hasOwnProperty.call(body, "direction")) body.direction = agendaCanonicalDirection(body.direction);
    const data = await agendaJsonRequest("/api/agenda/items/" + encodeURIComponent(itemId), { method: "PATCH", body, signal: options.signal });
    return agendaMutationDone(data);
  }

  async function cancelAgendaItem(id, options = {}) {
    const itemId = String(id || "").trim();
    if (!itemId) throw new Error("Falta el identificador del compromiso.");
    const data = await agendaJsonRequest("/api/agenda/items/" + encodeURIComponent(itemId) + agendaQuery({ ownerId: agendaOwnerId(options.ownerId), scope: options.scope || "occurrence" }), { method: "DELETE", signal: options.signal });
    return agendaMutationDone(data);
  }

  async function stopAgendaRecurrence(id, options = {}) {
    const itemId = String(id || "").trim();
    if (!itemId) throw new Error("Falta el identificador del compromiso.");
    const data = await agendaJsonRequest("/api/agenda/items/" + encodeURIComponent(itemId) + "/recurrence" + agendaQuery({ ownerId: agendaOwnerId(options.ownerId) }), { method: "DELETE", signal: options.signal });
    return agendaMutationDone(data);
  }

  async function addAgendaInteraction(id, interaction = {}, options = {}) {
    const itemId = String(id || "").trim();
    if (!itemId) throw new Error("Falta el identificador del compromiso.");
    const body = { ...interaction, ownerId: agendaOwnerId(interaction.ownerId || options.ownerId) };
    const data = await agendaJsonRequest("/api/agenda/items/" + encodeURIComponent(itemId) + "/interactions", { method: "POST", body, signal: options.signal });
    return agendaMutationDone(data);
  }

  async function loadAgendaContacts(filters = {}) {
    return agendaJsonRequest("/api/agenda/contacts" + agendaQuery({
      ownerId: agendaOwnerId(filters.ownerId),
      scope: filters.scope || undefined,
      cu: filters.cu == null || filters.cu === "" ? undefined : String(filters.cu),
    }), { signal: filters.signal });
  }

  async function saveAgendaContact(contact = {}, options = {}) {
    const id = String(contact.id || "").trim();
    const body = { ...contact, ownerId: agendaOwnerId(contact.ownerId || options.ownerId) };
    delete body.id;
    if (Object.prototype.hasOwnProperty.call(body, "cu") && body.cu != null) body.cu = String(body.cu);
    const path = id ? "/api/agenda/contacts/" + encodeURIComponent(id) : "/api/agenda/contacts";
    const data = await agendaJsonRequest(path, { method: id ? "PATCH" : "POST", body, signal: options.signal });
    return agendaMutationDone(data);
  }

  async function deleteAgendaContact(id, options = {}) {
    const contactId = String(id || "").trim();
    if (!contactId) throw new Error("Falta el identificador del contacto.");
    const data = await agendaJsonRequest("/api/agenda/contacts/" + encodeURIComponent(contactId) + agendaQuery({ ownerId: agendaOwnerId(options.ownerId) }), { method: "DELETE", signal: options.signal });
    return agendaMutationDone(data);
  }

  async function loadAgendaCounts(options = {}) {
    const data = await agendaJsonRequest("/api/agenda/counts" + agendaQuery({ ownerId: agendaOwnerId(options.ownerId) }), { signal: options.signal });
    if (!data.counts || typeof data.counts !== "object" || Array.isArray(data.counts)) throw new Error("Los contadores de Agenda son inválidos.");
    return data;
  }

  async function exportAgendaIcs(itemOrItems, options = {}) {
    const rawIds = Array.isArray(itemOrItems)
      ? itemOrItems
      : itemOrItems && typeof itemOrItems === "object"
        ? (itemOrItems.itemIds || [itemOrItems.id])
        : [itemOrItems];
    const itemIds = rawIds.map(value => String(value || "").trim()).filter(Boolean);
    if (!itemIds.length) throw new Error("Selecciona al menos un compromiso para exportar.");
    const response = await fetch("/api/agenda/export-ics", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: options.signal,
      body: JSON.stringify({ ownerId: agendaOwnerId(options.ownerId), itemIds }),
    });
    if (!response.ok) {
      let detail = {};
      try { detail = await response.json(); } catch (_) { /* use default */ }
      const message = detail.detail || detail.error;
      throw new Error(typeof message === "string" ? message : "No se pudo crear el calendario de Outlook/Teams.");
    }
    const contentType = String(response.headers.get("content-type") || "").toLowerCase();
    if (!contentType.includes("text/calendar") && !contentType.includes("application/octet-stream")) {
      throw new Error("El archivo de calendario recibido es inválido.");
    }
    const blob = await response.blob();
    const disposition = String(response.headers.get("content-disposition") || "");
    const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
    const plain = /filename="?([^";]+)"?/i.exec(disposition);
    let filename = "agenda-human-edge.ics";
    try { filename = decodeURIComponent((encoded && encoded[1]) || (plain && plain[1]) || filename); } catch (_) { /* default filename */ }
    let downloaded = false;
    if (globalThis.URL && typeof globalThis.URL.createObjectURL === "function" && globalThis.document?.body) {
      const url = globalThis.URL.createObjectURL(blob);
      const anchor = globalThis.document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      anchor.style.display = "none";
      globalThis.document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      globalThis.URL.revokeObjectURL(url);
      downloaded = true;
    }
    return { blob, filename, downloaded };
  }

  window.KYO = {
    brand: BRAND,
    clients, market, fmt, fx, ARCHS, PRODUCTS, CHANNELS, TIPO, TRADERS, user,
    REJECTION_REASONS, NOTE_TAGS, operations, allQuotes, dataStore,
    tradeSenseLeads, tradeSenseMeta,
    generateTracker, exportClientProfile, exportPricing,
    generateClientReminders,
    saveUserProfile, hasUserProfile, logoutUser, initials, agendaOwner,
    canonicalBankProfileName,
    getVisibleClients, getVisibleOperations, getVisibleQuotes,
    dbQuoteToClientQuote, syncClientQuotes, quoteStatus, quoteRofPen,
    loadClientFollowups, setClientFollowup, followupKey,
    clearEngineCaches,
    refreshTradeSense, getVisibleTradeSenseLeads,
    togglePinnedClient, isClientPinned, currentTraderName, currentPortfolioName, getPortfolioOptions, setActivePortfolio,
    currentEjecutivoName, setActiveEjecutivo, getEjecutivoOptions, getCarteraCatalog, clientCartera,
    getBankHierarchyConfig, currentHierarchyFilters, getHierarchyOptions, setActiveHierarchyFilter,
    loadFeatured, getVisibleFeatured, loadFeaturedCalendar, getVisibleFeaturedCalendar, loadClientCalendar,
    simulatePricingBatch, typicalTicket, isRealEstateProfile,
    loadAgendaItems, loadAgendaItem, createAgendaItem, updateAgendaItem, cancelAgendaItem, stopAgendaRecurrence,
    addAgendaInteraction, loadAgendaContacts, saveAgendaContact, deleteAgendaContact,
    exportAgendaIcs, loadAgendaCounts,
    getSavedCalendarViews, saveCalendarView, deleteCalendarView, exportCalendar,
    loadUnifiedLeads, generateUnifiedLeads, updateUnifiedLead, getVisibleUnifiedLeads,
    featuredCache: {},
    CARTERAS: null,
    engine: { simulate, acceptanceProbability, decisionFromProb, solveSpreadForProb, counteroffer, relationshipRisk },
  };

  // Boot from the persisted engine cache: panels render the last TradeSense
  // results instantly and no API call happens until the trader
  // explicitly clicks "Actualizar".
  const tsCache = loadEngineCache("tradesense");
  if (tsCache) applyTradeSenseState(tsCache.state, { fromCache: true });
})();
