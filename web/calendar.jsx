// calendar.jsx — pagina independiente de Calendario operativo
const { useMemo: useMemoCal, useState: useStateCal, useEffect: useEffectCal, useRef: useRefCal } = React;

const CAL_WEEK_DAYS = [
  { key: "mon", label: "Lun", full: "Lunes", idx: 0 },
  { key: "tue", label: "Mar", full: "Martes", idx: 1 },
  { key: "wed", label: "Mie", full: "Miercoles", idx: 2 },
  { key: "thu", label: "Jue", full: "Jueves", idx: 3 },
  { key: "fri", label: "Vie", full: "Viernes", idx: 4 },
];

const CAL_DEFAULT_FILTERS = {
  query: "",
  ejecutivo: "all",
  product: "all",
  direction: "all",
  moneda: "all",
  weekday: "all",
  canal: "all",
  trader: "all",
  cartera: "all",
  segment: "all",
  risk: "all",
  recurrence: "all",
  seguimiento: "all",
  volumeMin: "",
  volumeMax: "",
  spreadMin: "",
  spreadMax: "",
  rofMin: "",
  rofMax: "",
  probMin: "",
  probMax: "",
  lastOpMin: "",
  lastOpMax: "",
  opsHistMin: "",
  opsHistMax: "",
  quotesHistMin: "",
  quotesHistMax: "",
};

const CAL_COLUMNS = {
  week: [
    { id: "date", label: "Fecha" },
    { id: "weekday", label: "Dia" },
    { id: "name", label: "Cliente" },
    { id: "seguimiento", label: "Seguimiento" },
    { id: "cu", label: "CU" },
    { id: "ejecutivo", label: "Ejecutivo" },
    { id: "grupoEconomico", label: "Grupo Económico" },
    { id: "clienteLegal", label: "Cliente / Proyecto" },
    { id: "product", label: "Producto esperado" },
    { id: "direction", label: "Compra/Venta" },
    { id: "moneda", label: "Moneda" },
    { id: "canal", label: "Canal" },
    { id: "amountUsd", label: "Volumen esperado" },
    { id: "pricingResult", label: "Cotizador" },
    { id: "historicalSpread", label: "Spread historico / 3M" },
    { id: "rof", label: "ROF esperado" },
    { id: "probability", label: "Probabilidad de operacion" },
  ],
  month: [
    { id: "date", label: "Fecha" },
    { id: "weekday", label: "Dia" },
    { id: "name", label: "Cliente" },
    { id: "seguimiento", label: "Seguimiento" },
    { id: "cu", label: "CU" },
    { id: "ejecutivo", label: "Ejecutivo" },
    { id: "grupoEconomico", label: "Grupo Económico" },
    { id: "clienteLegal", label: "Cliente / Proyecto" },
    { id: "product", label: "Producto esperado" },
    { id: "direction", label: "Compra/Venta" },
    { id: "moneda", label: "Moneda" },
    { id: "canal", label: "Canal" },
    { id: "amountUsd", label: "Volumen esperado" },
    { id: "pricingResult", label: "Cotizador" },
    { id: "historicalSpread", label: "Spread historico / 3M" },
    { id: "rof", label: "ROF esperado" },
    { id: "probability", label: "Probabilidad de operacion" },
  ],
};

const CAL_PRIMARY_COLUMNS = ["date", "name", "seguimiento", "direction", "moneda", "amountUsd", "pricingResult", "historicalSpread", "probability"];
const CAL_COLUMN_WIDTHS = {
  date: 72,
  weekday: 92,
  name: 170,
  seguimiento: 132,
  cu: 118,
  ejecutivo: 150,
  grupoEconomico: 160,
  clienteLegal: 170,
  product: 130,
  direction: 112,
  moneda: 90,
  canal: 124,
  amountUsd: 126,
  pricingResult: 222,
  historicalSpread: 238,
  rof: 116,
  probability: 138,
};

function calDefaultVisibleColumns() {
  return {
    week: CAL_PRIMARY_COLUMNS.filter(id => CAL_COLUMNS.week.some(column => column.id === id)),
    month: CAL_PRIMARY_COLUMNS.filter(id => CAL_COLUMNS.month.some(column => column.id === id)),
  };
}

function calColumnsStorageKey() {
  const profile = String(window.KYO?.user?.team || window.KYO?.user?.desk || "general")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_");
  return "kyo_calendar_columns_v5:" + (profile || "general");
}

function calStoredVisibleColumns() {
  try {
    const saved = JSON.parse(localStorage.getItem(calColumnsStorageKey()) || "null");
    if (saved && typeof saved === "object") return {
      week: calVisibleColumnsFor("week", saved.week),
      month: calVisibleColumnsFor("month", saved.month),
    };
  } catch (e) {}
  return calDefaultVisibleColumns();
}

function calVisibleColumnsFor(view, savedColumns) {
  const safeView = view === "week" ? "week" : "month";
  if (!Array.isArray(savedColumns)) return calDefaultVisibleColumns()[safeView];
  const allowed = new Set(CAL_COLUMNS[safeView].map(column => column.id));
  const migrated = [...new Set(savedColumns)].filter(id => id !== "spread" && allowed.has(id));
  return migrated.length ? migrated : calDefaultVisibleColumns()[safeView];
}

function calCompactDate(iso) {
  if (!calIsValidIso(iso)) return "—";
  const date = calDate(iso);
  const months = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
  return String(date.getDate()).padStart(2, "0") + " " + months[date.getMonth()];
}

function calIso(d) {
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}

function calToday() {
  return calIso(new Date());
}

function calDate(iso) {
  return new Date(String(iso || calToday()).slice(0, 10) + "T00:00:00");
}

function calAgendaDate(item) {
  return String(item?.dueDate || item?.scheduledDate || item?.date || "").slice(0, 10);
}

function calAgendaTime(item) {
  return String(item?.dueTime || item?.scheduledTime || "");
}

function calAgendaStatus(item) {
  const status = String(item?.status || "pending").toLowerCase();
  const contactState = String(item?.contactState || "").toLowerCase();
  if (["completed", "contacted", "done"].includes(status)
      || ["contacted", "promise_confirmed", "will_not_operate"].includes(contactState)) {
    return { label: "Contactado", tone: "var(--green-700)", bg: "var(--green-soft)" };
  }
  const due = calAgendaDate(item);
  if (item?.isOverdue || (due && due < calToday() && !["cancelled", "canceled"].includes(status))) {
    return { label: "Vencido", tone: "var(--reject)", bg: "var(--reject-soft)" };
  }
  return { label: "Contactar", tone: "var(--blue)", bg: "var(--blue-tint)" };
}

function calActiveAgendaItems(items) {
  return (items || []).filter(item => !["cancelled", "canceled"].includes(String(item?.status || "").toLowerCase()));
}

function calAgendaByDate(items) {
  const grouped = {};
  calActiveAgendaItems(items).forEach(item => {
    const date = calAgendaDate(item);
    if (date) (grouped[date] = grouped[date] || []).push(item);
  });
  Object.values(grouped).forEach(rows => rows.sort((a, b) => String(calAgendaTime(a) || "00:00").localeCompare(String(calAgendaTime(b) || "00:00"))));
  return grouped;
}

function calAgendaByClientDate(items) {
  const grouped = {};
  calActiveAgendaItems(items).forEach(item => {
    const date = calAgendaDate(item);
    const cu = item?.cu == null ? "" : String(item.cu);
    if (date && cu) (grouped[date + ":" + cu] = grouped[date + ":" + cu] || []).push(item);
  });
  return grouped;
}

/* ---- Checklist de seguimiento (contactado / cotizado) ----
   Misma identidad `fecha:cu` que ya usan el dedupe de filas y el cruce con la
   Agenda: la fila del pronóstico se deriva en cada request y no tiene id. */
function calFollowupKey(date, cu) {
  return String(date || "").slice(0, 10) + ":" + String(cu == null ? "" : cu);
}

/* Estado efectivo de una fila. `quoted` manual vence a la evidencia automática
   de la tabla `quotes` en ambos sentidos; sin marca manual, manda el automático. */
function calFollowupState(row) {
  const followup = (row && row.followup) || {};
  const auto = !!followup.quotedAuto;
  const contacted = !!followup.contacted;
  const quoted = followup.quoted == null ? auto : !!followup.quoted;
  const label = quoted ? "Cotizado" : contacted ? "Contactado" : "Pendiente";
  return { contacted, quoted, quotedAuto: auto, label, rank: quoted ? 2 : contacted ? 1 : 0 };
}

function calFollowupProgress(rows) {
  const list = rows || [];
  let contacted = 0;
  let quoted = 0;
  list.forEach(row => {
    const state = calFollowupState(row);
    if (state.contacted) contacted += 1;
    if (state.quoted) quoted += 1;
  });
  const total = list.length;
  return { contacted, quoted, total, pct: total ? Math.round((contacted / total) * 100) : 0 };
}

function calFollowupMatchesFilter(row, value) {
  if (!value || value === "all") return true;
  const state = calFollowupState(row);
  if (value === "pendiente") return !state.contacted && !state.quoted;
  if (value === "contactado") return state.contacted;
  if (value === "cotizado") return state.quoted;
  if (value === "sin_cotizar") return !state.quoted;
  return true;
}

function calAgendaCreateParams(row) {
  const params = {
    action: "create",
    source: "calendar",
    cu: row?.cu == null ? "" : String(row.cu),
    date: String(row?.date || "").slice(0, 10),
    product: row?.product || "",
    direction: row?.direction || "",
    currency: row?.moneda || row?.pair || "",
    volumeUSD: row?.amountUsd == null ? "" : row.amountUsd,
    spread: row?.pricing?.recommended == null ? "" : row.pricing.recommended,
    operationProbability: Number.isFinite(Number(row?.probability)) && Number(row.probability) >= 0 && Number(row.probability) <= 1 ? Number(row.probability) : "",
  };
  return Object.fromEntries(Object.entries(params).filter(([, value]) => value != null && value !== ""));
}

function calWeekStart(iso) {
  const d = calDate(iso);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d;
}

function calWeekIsos(anchor) {
  const mon = calWeekStart(anchor);
  return CAL_WEEK_DAYS.map((_, i) => {
    const d = new Date(mon);
    d.setDate(mon.getDate() + i);
    return calIso(d);
  });
}

function calMonthIsos(anchor) {
  const a = calDate(anchor);
  const first = new Date(a.getFullYear(), a.getMonth(), 1);
  const last = new Date(a.getFullYear(), a.getMonth() + 1, 0);
  const out = [];
  let cur = new Date(first);
  while (cur <= last) {
    if (cur.getDay() >= 1 && cur.getDay() <= 5) out.push(calIso(cur));
    cur.setDate(cur.getDate() + 1);
  }
  return out;
}

function calMonthKey(iso) {
  return /^\d{4}-\d{2}/.test(String(iso || "")) ? String(iso).slice(0, 7) : calToday().slice(0, 7);
}

function calIsValidIso(iso) {
  const text = String(iso || "").slice(0, 10);
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (!match) return false;
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return calIso(date) === text;
}

function calIsBusinessIso(iso, monthKey) {
  const text = String(iso || "").slice(0, 10);
  if (!calIsValidIso(text) || (monthKey && text.slice(0, 7) !== monthKey)) return false;
  const date = calDate(text);
  return date.getDay() >= 1 && date.getDay() <= 5;
}

function calNearestBusinessDay(anchor) {
  const raw = calIsValidIso(anchor) ? String(anchor).slice(0, 10) : calToday();
  const month = calMonthKey(raw);
  if (calIsBusinessIso(raw, month)) return raw;
  const base = calDate(raw);
  for (let distance = 1; distance <= 7; distance++) {
    for (const direction of [1, -1]) {
      const candidate = new Date(base);
      candidate.setDate(candidate.getDate() + distance * direction);
      const iso = calIso(candidate);
      if (calIsBusinessIso(iso, month)) return iso;
    }
  }
  return calMonthIsos(month + "-01")[0] || month + "-01";
}

function calValidateSelectedDays(days, anchor) {
  const month = calMonthKey(anchor);
  return [...new Set((Array.isArray(days) ? days : []).map(value => String(value).slice(0, 10)))]
    .filter(iso => calIsBusinessIso(iso, month))
    .sort();
}

function calToggleSelectedDays(days, iso, anchor) {
  if (!calIsBusinessIso(iso, calMonthKey(anchor || iso))) return calValidateSelectedDays(days, anchor || iso);
  const next = new Set(calValidateSelectedDays(days, anchor || iso));
  if (next.has(iso)) next.delete(iso); else next.add(iso);
  return [...next].sort();
}

function calNum(v) {
  if (v === "" || v == null) return null;
  const n = Number(String(v).replace(/,/g, ""));
  return Number.isFinite(n) ? n : null;
}

function calSafe(v, fallback = "Sin datos") {
  return v == null || v === "" ? fallback : v;
}

function calMoneySpot() {
  const live = Number(window.KYO.liveSpot);
  if (Number.isFinite(live) && live > 0) return live;
  const spot = Number(window.KYO.market && window.KYO.market.spot);
  return Number.isFinite(spot) && spot > 0 ? spot : null;
}

function calEstimateRof(row) {
  const spread = calNum(row.pricing && row.pricing.recommended);
  const amount = calNum(row.amountUsd);
  if (spread == null || amount == null) return null;
  // El spread económico ya es ROF PEN / volumen USD × 10,000.
  return amount * (spread / 10000);
}

function calPricingSignature(row) {
  const spread = calNum(row.medianSpread);
  if (spread == null || spread <= 0) return "";
  const amount = calNum(row.amountUsd);
  const payload = [
    String(row.cu == null ? "" : row.cu),
    spread,
    amount != null && amount > 0 ? amount : null,
    String(row.product || ""),
    String(row.direction || ""),
  ];
  return JSON.stringify(payload);
}

function calPricingOffer(row) {
  const id = calPricingSignature(row);
  if (!id) return null;
  const amount = calNum(row.amountUsd);
  const item = {
    id,
    cu: String(row.cu == null ? "" : row.cu),
    proposedSpread: calNum(row.medianSpread),
    product: row.product || undefined,
    tipo: row.direction || undefined,
  };
  if (amount != null && amount > 0) item.volumeUSD = amount;
  return item;
}

function calBuildPricingOffers(rows) {
  const unique = new Map();
  (rows || []).forEach(row => {
    const offer = calPricingOffer(row);
    if (offer && !unique.has(offer.id)) unique.set(offer.id, offer);
  });
  return [...unique.values()];
}

function calUniqueClientDates(rows) {
  const unique = new Map();
  (rows || []).forEach(row => {
    const key = String(row.date || "") + ":" + String(row.cu == null ? "" : row.cu);
    const previous = unique.get(key);
    if (!previous || Number(row.probability || 0) > Number(previous.probability || 0)) unique.set(key, row);
  });
  return [...unique.values()];
}

function calCalendarKpis(rows) {
  const source = rows || [];
  const count = source.length;
  const vol = source.reduce((sum, row) => sum + (Number(row.amountUsd) || 0), 0);
  const rofAggregate = calAggregateRof(source);
  const prob = count
    ? source.reduce((sum, row) => sum + (Number(row.probability) || 0), 0) / count
    : 0;
  return { count, vol, rof: rofAggregate.value, rofAggregate, prob };
}

function calAggregateRof(rows) {
  const source = rows || [];
  let value = 0;
  let available = 0;
  let loading = 0;
  source.forEach(row => {
    const rof = calNum(row && row.rofEsperado);
    if (rof != null) {
      value += rof;
      available += 1;
    } else if (row && (row.pricingStatus === "loading" || row.pricingStatus === "pending")) {
      loading += 1;
    }
  });
  const count = source.length;
  const status = !count
    ? "empty"
    : available === count
      ? "complete"
      : loading > 0
        ? "loading"
        : available > 0 ? "partial" : "unavailable";
  return {
    value: available ? value : null,
    status,
    available,
    count,
  };
}

function calRofAggregateLabel(aggregate) {
  const summary = aggregate || { status: "unavailable", value: null };
  if (summary.status === "loading") return "Calculando...";
  if (summary.status === "unavailable") return "No disponible";
  if (summary.status === "empty") return "Sin filas";
  const amount = "S/ " + Math.round(Number(summary.value) || 0).toLocaleString();
  return summary.status === "partial" ? "Parcial · " + amount : amount;
}

function calRofAggregateSub(aggregate) {
  const summary = aggregate || { status: "unavailable", available: 0, count: 0 };
  if (summary.status === "loading") return "pricing en proceso";
  if (summary.status === "partial") return summary.available + "/" + summary.count + " filas con pricing";
  if (summary.status === "unavailable") return "sin pricing disponible";
  if (summary.status === "empty") return "sin filas";
  return "estimado";
}

function calRofRowLabel(row) {
  const value = calNum(row && row.rofEsperado);
  if (value != null) return "S/ " + Math.round(value).toLocaleString();
  if (row && (row.pricingStatus === "loading" || row.pricingStatus === "pending")) return "Calculando...";
  return "No disponible";
}

function calNormalizeRow(row, iso, clientsByCu) {
  const c = clientsByCu && clientsByCu.get(String(row.cu == null ? "" : row.cu));
  const medianSpread = row.medianSpread ?? (c && c.stats ? c.stats.medianAccepted : null);
  const amountUsd = row.amountUsd ?? (c && c.stats ? c.stats.avgTicketUSD : null);
  const base = {
    ...row,
    date: iso || row.date || calToday(),
    name: row.name || (c && c.name) || row.cu,
    cu: String(row.cu == null ? "" : row.cu),
    ejecutivo: row.ejecutivo || (c && c.ejecutivo) || "",
    grupoEconomico: row.grupoEconomico || (c && c.grupoEconomicoDisplay) || "",
    clienteLegal: row.clienteLegal || (c && c.cliente_legal) || "",
    cartera: row.cartera || (window.KYO.clientCartera && c ? window.KYO.clientCartera(c) : ""),
    trader: row.trader || (c && (c.trader || (c.stats && c.stats.mainTrader))) || "",
    segment: row.segment || (c && (c.segment || c.arch)) || "",
    moneda: row.moneda || (c && (c.main_moneda || c.pair)) || "USD/PEN",
    product: row.product || (c && (c.product || (c.stats && c.stats.mainProduct))) || "",
    direction: row.direction || "",
    canal: row.canal || "",
    medianSpread,
    amountUsd,
    avgTicket: row.avgTicket ?? (c && c.stats ? c.stats.avgTicketUSD : null),
    totalVolumeUSD: row.totalVolumeUSD ?? (c && c.stats ? c.stats.totalVolumeUSD : null),
    opsHist: row.opsHist ?? (c && c.stats ? c.stats.totalTransactions : null),
    quotesHist: row.quotesHist ?? (c && Array.isArray(c.quotes) ? c.quotes.length : null),
    lastOp: row.lastOp ?? (c && c.activity ? c.activity.lastOp : null),
    lastQuote: row.lastQuote ?? (c && Array.isArray(c.quotes) && c.quotes.length ? c.quotes[0].date : null),
    monthsSinceLast: row.monthsSinceLast ?? (c && c.activity ? c.activity.monthsSinceLast : null),
    riskFlag: !!(row.riskFlag || (c && c.activity && c.activity.risk)),
    signal: row.signal || "debil",
    activity: (c && c.activity) || null,
    pricing: null,
    pricingStatus: "pending",
  };
  base.rofEsperado = calEstimateRof(base);
  return base;
}

function calField(row, id, fmt) {
  const pct = Math.round((row.probability || row.weeklyProb || 0) * 100);
  if (id === "date") return fmt.date(row.date);
  if (id === "weekday") {
    const d = calDate(row.date);
    const found = CAL_WEEK_DAYS[d.getDay() - 1];
    return found ? found.full : "";
  }
  if (id === "name") return row.name || row.cu;
  if (id === "cu") return row.cu;
  if (id === "ejecutivo") return calSafe(row.ejecutivo);
  if (id === "grupoEconomico") return calSafe(row.grupoEconomico);
  if (id === "clienteLegal") return calSafe(row.clienteLegal);
  if (id === "product") return calSafe(row.product);
  if (id === "direction") return calSafe(row.direction);
  if (id === "moneda") return calSafe(row.moneda);
  if (id === "amountUsd") return row.amountUsd != null ? fmt.usd(row.amountUsd) : "Sin datos";
  if (id === "spread") return row.pricing && row.pricing.recommended != null ? Math.round(Number(row.pricing.recommended)) + " bps" : "Resultado no disponible";
  if (id === "rof") return calRofRowLabel(row);
  if (id === "probability") return pct + "%";
  if (id === "pricingResult") return row.pricing ? [row.pricing.conservative, row.pricing.recommended, row.pricing.aggressive].map(v => v == null ? "-" : Number(v).toFixed(1)).join(" / ") : "Resultado no disponible";
  if (id === "historicalSpread") return row.activity && row.activity.spreadAvg?.bps != null ? Number(row.activity.spreadAvg.bps).toFixed(1) + " bps" : "Sin datos";
  if (id === "hour") return row.peakHour != null ? String(row.peakHour).padStart(2, "0") + ":00" : "Sin datos";
  if (id === "canal") return calSafe(row.canal);
  // Texto del checklist: alimenta el tooltip de la celda y el export a Excel.
  if (id === "seguimiento") {
    const state = calFollowupState(row);
    if (state.contacted && state.quoted) return "Contactado y cotizado";
    return state.quoted ? "Cotizado" : state.contacted ? "Contactado" : "Pendiente";
  }
  return row[id] == null || row[id] === "" ? "Sin datos" : row[id];
}

function calPassRange(value, min, max) {
  const v = calNum(value);
  const lo = calNum(min);
  const hi = calNum(max);
  if (lo == null && hi == null) return true;
  if (v == null) return false;
  if (lo != null && v < lo) return false;
  if (hi != null && v > hi) return false;
  return true;
}

function applyCalendarFilters(rows, filters) {
  const q = String(filters.query || "").trim().toLowerCase();
  return (rows || []).filter(row => {
    if (q && !String((row.name || "") + " " + (row.cu || "")).toLowerCase().includes(q)) return false;
    if (filters.ejecutivo !== "all" && String(row.ejecutivo || "Sin datos") !== filters.ejecutivo) return false;
    if (filters.product !== "all" && String(row.product || "Sin datos") !== filters.product) return false;
    if (filters.direction !== "all" && String(row.direction || "Sin datos") !== filters.direction) return false;
    if (filters.moneda !== "all" && String(row.moneda || "Sin datos") !== filters.moneda) return false;
    if (filters.canal !== "all" && String(row.canal || "Sin datos") !== filters.canal) return false;
    if (filters.trader !== "all" && String(row.trader || row.cartera || "Sin datos") !== filters.trader) return false;
    if (filters.cartera !== "all" && String(row.cartera || "Sin datos") !== filters.cartera) return false;
    if (filters.segment !== "all" && String(row.segment || "Sin datos") !== filters.segment) return false;
    if (filters.weekday !== "all") {
      const wd = Number(filters.weekday);
      if (calDate(row.date).getDay() !== wd) return false;
    }
    if (filters.risk === "risk" && !row.riskFlag) return false;
    if (filters.risk === "none" && row.riskFlag) return false;
    if (filters.recurrence === "high" && !(Number(row.ops30d || 0) >= 4 || row.signal === "fuerte")) return false;
    if (filters.recurrence === "stable" && !(Number(row.avgGapDays || 999) <= 35 || row.signal === "media")) return false;
    if (filters.recurrence === "weak" && row.signal !== "debil") return false;
    if (!calFollowupMatchesFilter(row, filters.seguimiento)) return false;
    if (!calPassRange(row.amountUsd, filters.volumeMin, filters.volumeMax)) return false;
    if (!calPassRange(row.pricing && row.pricing.recommended, filters.spreadMin, filters.spreadMax)) return false;
    if (!calPassRange(row.rofEsperado, filters.rofMin, filters.rofMax)) return false;
    if (!calPassRange((row.probability || 0) * 100, filters.probMin, filters.probMax)) return false;
    if (!calPassRange(row.monthsSinceLast, filters.lastOpMin, filters.lastOpMax)) return false;
    if (!calPassRange(row.opsHist, filters.opsHistMin, filters.opsHistMax)) return false;
    if (!calPassRange(row.quotesHist, filters.quotesHistMin, filters.quotesHistMax)) return false;
    return true;
  });
}

function calMonthFilteredRows(rows, selectedDays, anchor, filters) {
  // La grilla conserva todo el mes, pero usa exactamente el mismo universo
  // filtrado que el detalle/KPI/export. La selección solo recorta el detalle.
  const gridRows = applyCalendarFilters(rows || [], filters || CAL_DEFAULT_FILTERS);
  const selected = new Set(calValidateSelectedDays(selectedDays, anchor));
  return {
    gridRows,
    detailRows: gridRows.filter(row => selected.has(row.date)),
  };
}

function calSortValue(row, key) {
  if (key === "prob" || key === "probability") {
    return Number(row.probability ?? row.weeklyProb ?? 0);
  }
  if (key === "seguimiento") return calFollowupState(row).rank;
  if (key === "rof") return Number(row.rofEsperado || 0);
  if (key === "volume" || key === "amountUsd") return Number(row.amountUsd || 0);
  if (key === "spread") return Number(row.pricing && row.pricing.recommended || 0);
  if (key === "date" || key === "weekday") return String(row.date || "");
  if (key === "product") return String(row.product || "");
  if (key === "direction") return String(row.direction || "");
  return String(row[key] || "").toLocaleLowerCase();
}

function calSortRows(rows, sort, direction = "desc") {
  const key = sort || "prob";
  const factor = direction === "asc" ? 1 : -1;
  return [...(rows || [])].sort((a, b) => {
    const av = calSortValue(a, key);
    const bv = calSortValue(b, key);
    const compared = typeof av === "number" && typeof bv === "number"
      ? av - bv
      : String(av).localeCompare(String(bv), "es", { sensitivity: "base" });
    if (compared) return compared * factor;
    return (Number(b.probability ?? b.weeklyProb ?? 0) - Number(a.probability ?? a.weeklyProb ?? 0))
      || String(a.name || a.cu || "").localeCompare(String(b.name || b.cu || ""), "es");
  });
}

function calFilterOptions(rows) {
  const uniq = (fn) => [...new Set((rows || []).map(fn).filter(v => v != null && v !== ""))].sort((a, b) => String(a).localeCompare(String(b)));
  return {
    ejecutivo: uniq(r => r.ejecutivo),
    product: uniq(r => r.product),
    direction: uniq(r => r.direction),
    moneda: uniq(r => r.moneda),
    canal: uniq(r => r.canal || "Sin datos"),
    trader: uniq(r => r.trader || r.cartera),
    cartera: uniq(r => r.cartera),
    segment: uniq(r => r.segment),
  };
}

function calFilterChips(filters) {
  const labels = {
    query: "Cliente/CU",
    ejecutivo: "Ejecutivo",
    product: "Producto",
    direction: "Compra/Venta",
    moneda: "Moneda",
    weekday: "Dia",
    canal: "Canal",
    trader: "Trader",
    cartera: "Cartera",
    segment: "Segmento",
    risk: "Riesgo",
    recurrence: "Recurrencia",
    seguimiento: "Seguimiento",
    volumeMin: "Volumen min",
    volumeMax: "Volumen max",
    spreadMin: "Spread recomendado min",
    spreadMax: "Spread recomendado max",
    rofMin: "ROF min",
    rofMax: "ROF max",
    probMin: "Prob. operacion min",
    probMax: "Prob. operacion max",
    lastOpMin: "Ultima op. min",
    lastOpMax: "Ultima op. max",
    opsHistMin: "Ops hist. min",
    opsHistMax: "Ops hist. max",
    quotesHistMin: "Cotiz. hist. min",
    quotesHistMax: "Cotiz. hist. max",
  };
  const weekdayNames = { 1: "Lunes", 2: "Martes", 3: "Miercoles", 4: "Jueves", 5: "Viernes" };
  return Object.entries(filters).flatMap(([k, v]) => {
    if (!labels[k]) return [];
    if (v == null || v === "" || v === "all") return [];
    let value = v;
    if (k === "weekday") value = weekdayNames[v] || v;
    if (k === "risk") value = v === "risk" ? "Con riesgo" : "Sin riesgo";
    if (k === "recurrence") value = { high: "Alta", stable: "Estable", weak: "Debil" }[v] || v;
    if (k === "seguimiento") value = { pendiente: "Pendientes", contactado: "Contactados", cotizado: "Cotizados", sin_cotizar: "Sin cotizar" }[v] || v;
    return [{ key: k, label: labels[k] + ": " + value }];
  });
}

function CalendarFilterPanel({ filters, setFilter, resetFilters, options, showMore, setShowMore }) {
  const input = { height: 38, padding: "0 10px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", color: "var(--ink)", fontSize: 12.5, fontFamily: "var(--font)", minWidth: 0 };
  const label = { fontSize: 10.5, fontWeight: 800, color: "var(--muted)", textTransform: "uppercase", letterSpacing: "0.04em" };
  const select = (key, opts, placeholder) => (
    <select value={filters[key]} onChange={e => setFilter(key, e.target.value)} style={input}>
      <option value="all">{placeholder}</option>
      {(opts || []).map(v => <option key={v} value={v}>{v}</option>)}
    </select>
  );
  const range = (minKey, maxKey, phMin, phMax) => (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
      <input value={filters[minKey]} onChange={e => setFilter(minKey, e.target.value)} placeholder={phMin} inputMode="decimal" style={input} />
      <input value={filters[maxKey]} onChange={e => setFilter(maxKey, e.target.value)} placeholder={phMax} inputMode="decimal" style={input} />
    </div>
  );
  return (
    <div className="card" style={{ padding: 14, boxShadow: "none", marginBottom: 12 }}>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(210px,1.4fr) repeat(4,minmax(128px,1fr)) auto", gap: 8, alignItems: "end" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          <span style={label}>Cliente / CU</span>
          <div style={{ position: "relative" }}>
            <Icon name="search" size={14} style={{ position: "absolute", left: 10, top: 12, color: "var(--muted-2)" }} />
            <input value={filters.query} onChange={e => setFilter("query", e.target.value)} placeholder="Buscar" style={{ ...input, width: "100%", paddingLeft: 30 }} />
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Ejecutivo</span>{select("ejecutivo", options.ejecutivo, "Todos")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Producto</span>{select("product", options.product, "Todos")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Tipo</span>{select("direction", options.direction, "Compra/Venta")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Moneda</span>{select("moneda", options.moneda, "Todas")}</div>
        <button onClick={() => setShowMore(!showMore)} title="Mas filtros" style={{ height: 38, borderRadius: 9, border: "1px solid var(--line)", background: showMore ? "var(--green-soft)" : "var(--surface)", color: showMore ? "var(--green-700)" : "var(--ink-2)", display: "grid", placeItems: "center" }}>
          <Icon name="sliders" size={16} strokeWidth={2} />
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,minmax(150px,1fr))", gap: 8, marginTop: 10 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Volumen esperado</span>{range("volumeMin", "volumeMax", "Min", "Max")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Spread recomendado</span>{range("spreadMin", "spreadMax", "Min bps", "Max bps")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>ROF esperado</span>{range("rofMin", "rofMax", "Min S/", "Max S/")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Prob. de operacion</span>{range("probMin", "probMax", "Min %", "Max %")}</div>
      </div>

      {showMore && (
        <div style={{ borderTop: "1px solid var(--line-2)", marginTop: 12, paddingTop: 12, display: "grid", gridTemplateColumns: "repeat(5,minmax(128px,1fr))", gap: 8 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Dia semana</span>
            <select value={filters.weekday} onChange={e => setFilter("weekday", e.target.value)} style={input}>
              <option value="all">Todos</option>
              {CAL_WEEK_DAYS.map(d => <option key={d.idx} value={d.idx + 1}>{d.full}</option>)}
            </select>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Canal</span>{select("canal", options.canal, "Todos")}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Trader</span>{select("trader", options.trader, "Todos")}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Cartera</span>{select("cartera", options.cartera, "Todas")}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Segmento</span>{select("segment", options.segment, "Todos")}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Riesgo</span>
            <select value={filters.risk} onChange={e => setFilter("risk", e.target.value)} style={input}>
              <option value="all">Todos</option><option value="risk">Con riesgo</option><option value="none">Sin riesgo</option>
            </select>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Recurrencia</span>
            <select value={filters.recurrence} onChange={e => setFilter("recurrence", e.target.value)} style={input}>
              <option value="all">Todas</option><option value="high">Alta</option><option value="stable">Estable</option><option value="weak">Debil</option>
            </select>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Seguimiento</span>
            <select value={filters.seguimiento} onChange={e => setFilter("seguimiento", e.target.value)} style={input}>
              <option value="all">Todos</option><option value="pendiente">Pendientes</option><option value="contactado">Contactados</option>
              <option value="cotizado">Cotizados</option><option value="sin_cotizar">Sin cotizar</option>
            </select>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Ultima operacion</span>{range("lastOpMin", "lastOpMax", "Min meses", "Max meses")}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Ops historicas</span>{range("opsHistMin", "opsHistMax", "Min", "Max")}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Cotiz. historicas</span>{range("quotesHistMin", "quotesHistMax", "Min", "Max")}</div>
        </div>
      )}
    </div>
  );
}

function CalendarChips({ chips, remove, clear }) {
  if (!chips.length) return null;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 7, flexWrap: "wrap", marginBottom: 12 }}>
      {chips.map(ch => (
        <span key={ch.key} className="pill" style={{ display: "inline-flex", alignItems: "center", gap: 6, background: "var(--surface-2)", border: "1px solid var(--line)", color: "var(--ink-2)", fontSize: 11.5, padding: "5px 8px" }}>
          {ch.label}
          <button onClick={() => remove(ch.key)} title="Quitar filtro" style={{ display: "grid", placeItems: "center", width: 16, height: 16, borderRadius: 99, color: "var(--muted)" }}>
            <Icon name="x" size={11} strokeWidth={2.4} />
          </button>
        </span>
      ))}
      <button onClick={clear} style={{ fontSize: 12, fontWeight: 800, color: "var(--green-700)", padding: "5px 8px" }}>Limpiar filtros</button>
    </div>
  );
}

function CalendarColumnPicker({ view, visibleColumns, setVisibleColumns }) {
  const [draggedColumn, setDraggedColumn] = useStateCal("");
  const cols = CAL_COLUMNS[view].filter(c => c.id !== "actions");
  const ordered = calVisibleColumnsFor(view, visibleColumns[view]);
  const active = new Set(ordered);
  const toggle = (id) => {
    const next = active.has(id) ? ordered.filter(columnId => columnId !== id) : [...ordered, id];
    setVisibleColumns(prev => ({ ...prev, [view]: next.length ? next : [cols[0].id] }));
  };
  const reorder = (source, target) => {
    if (!source || !target || source === target || !active.has(source) || !active.has(target)) return;
    const sourceIndex = ordered.indexOf(source);
    const targetIndex = ordered.indexOf(target);
    const next = ordered.filter(id => id !== source);
    const insertAt = next.indexOf(target) + (sourceIndex < targetIndex ? 1 : 0);
    next.splice(insertAt, 0, source);
    setVisibleColumns(prev => ({ ...prev, [view]: next }));
  };
  const showAll = () => setVisibleColumns(prev => ({ ...prev, [view]: [
    ...ordered, ...cols.map(column => column.id).filter(id => !active.has(id)),
  ] }));
  const restore = () => setVisibleColumns(prev => ({ ...prev, [view]: calDefaultVisibleColumns()[view] }));
  return (
    <details style={{ position: "relative" }}>
      <summary aria-label={active.size + " columnas visibles. Abrir selector de columnas"} style={{ listStyle: "none", cursor: "pointer", height: 36, padding: "0 11px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", display: "flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 800, color: "var(--ink-2)" }}>
        <Icon name="filter" size={14} strokeWidth={2} />Columnas <span className="mono" style={{ color: "var(--green-700)", fontSize: 11 }}>{active.size}</span>
      </summary>
      <div className="card" style={{ position: "absolute", right: 0, top: 42, zIndex: 20, width: 310, maxHeight: 470, overflowY: "auto", padding: 10, boxShadow: "var(--sh-2)", display: "flex", flexDirection: "column", gap: 4 }}>
        <div style={{ padding: "3px 2px 7px", color: "var(--muted)", fontSize: 10.8, fontWeight: 650 }}>Arrastra las columnas visibles de arriba hacia abajo para reordenarlas.</div>
        {[...ordered.map(id => cols.find(c => c.id === id)).filter(Boolean), ...cols.filter(c => !active.has(c.id))].map(c => {
          return <div key={c.id}
            onDragOver={event => { if (active.has(c.id) && draggedColumn) { event.preventDefault(); event.dataTransfer.dropEffect = "move"; } }}
            onDrop={event => { event.preventDefault(); reorder(draggedColumn, c.id); setDraggedColumn(""); }}
            style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 650, color: "var(--ink-2)", padding: "3px 2px", borderRadius: 7, background: draggedColumn === c.id ? "var(--blue-tint)" : "transparent" }}>
            <input type="checkbox" checked={active.has(c.id)} onChange={() => toggle(c.id)} aria-label={`Mostrar ${c.label}`} />
            <button type="button" onClick={() => toggle(c.id)} style={{ flex: 1, textAlign: "left", color: active.has(c.id) ? "var(--ink-2)" : "var(--muted)" }}>{c.label}</button>
            {active.has(c.id) && <span draggable="true" role="button" tabIndex="0" aria-label={`Arrastrar ${c.label}`} title="Arrastra para reordenar"
              onDragStart={event => { setDraggedColumn(c.id); event.dataTransfer.effectAllowed = "move"; event.dataTransfer.setData("text/plain", c.id); }}
              onDragEnd={() => setDraggedColumn("")}
              style={{ width: 28, height: 26, display: "grid", placeItems: "center", color: "var(--blue)", cursor: "grab", userSelect: "none", fontSize: 18, letterSpacing: -3 }}>⠿</span>}
          </div>;
        })}
        <div style={{ display: "flex", gap: 6, borderTop: "1px solid var(--line-2)", marginTop: 5, paddingTop: 8 }}>
          <button type="button" onClick={showAll} style={{ flex: 1, padding: "7px 8px", borderRadius: 7, background: "var(--blue-tint)", color: "var(--blue)", fontSize: 11.5, fontWeight: 850 }}>Ver más columnas</button>
          <button type="button" onClick={restore} style={{ flex: 1, padding: "7px 8px", borderRadius: 7, color: "var(--green-700)", fontSize: 11.5, fontWeight: 850 }}>Restablecer principales</button>
        </div>
      </div>
    </details>
  );
}

function CalendarPricingCell({ row }) {
  if (row.pricingStatus === "loading" || row.pricingStatus === "pending") {
    return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Calculando...</span>;
  }
  const result = row.pricing;
  if (!result) return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Resultado no disponible</span>;
  const boxes = [
    ["Piso", result.minimumChargeable ?? result.conservative, "var(--green-700)"],
    ["Recomendado", result.recommended, "var(--ink)"],
    ["Techo", result.maximumChargeable ?? result.aggressive, "var(--gold-600)"],
  ];
  const acceptance = result.recommendedProbability == null ? null : Math.round(Number(result.recommendedProbability) * 100);
  return (
    <div title={"Benchmark: " + (result.benchmarkSource || "sin fuente") + " · Modelo: " + (result.acceptanceSource || "sin fuente") + " · Confianza: " + (result.confidence || "sin datos")} style={{ minWidth: 0 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3,minmax(58px,1fr))", gap: 4 }}>
        {boxes.map(([label, value, color]) => (
          <div key={label} style={{ padding: "5px 6px", borderRadius: 7, background: "var(--surface-2)", border: "1px solid var(--line)", textAlign: "center" }}>
            <div style={{ fontSize: 7.8, color: "var(--muted)", fontWeight: 900, textTransform: "uppercase" }}>{label}</div>
            <div className="mono" style={{ marginTop: 2, fontSize: 11.5, color, fontWeight: 900, whiteSpace: "nowrap" }}>{value == null ? "-" : Math.round(Number(value)) + " bps"}</div>
          </div>
        ))}
      </div>
      <div style={{ marginTop: 4, fontSize: 9.5, color: "var(--muted)", fontWeight: 700 }}>
        {/* Es la probabilidad AL RECOMENDADO, no la del spread propuesto que
            muestra el Cotizador. Sin decirlo, el mismo cliente parecia tener
            dos probabilidades distintas. */}
        Prob. al recomendado: <span className="mono" style={{ color: "var(--blue)", fontWeight: 900 }}>{acceptance == null ? "-" : acceptance + "%"}</span>
      </div>
    </div>
  );
}

function CalendarHistoricalSpreadCell({ activity }) {
  if (!activity || activity.spreadAvg?.bps == null) return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Sin datos</span>;
  return <SpreadRangeCell activity={activity} />;
}

function CalendarAgendaTag({ item, navigate, compact = false }) {
  const visual = calAgendaStatus(item);
  const date = calAgendaDate(item);
  return (
    <button type="button" onClick={event => {
      event.preventDefault();
      event.stopPropagation();
      navigate("agenda", { item: item.id, date, cu: item.cu });
    }} title={item.title || "Abrir compromiso en Agenda"}
      className="pill" style={{ fontSize: compact ? 9 : 9.5, padding: compact ? "2px 5px" : "2px 6px", background: visual.bg, color: visual.tone, fontWeight: 900, whiteSpace: "nowrap" }}>
      {visual.label}
    </button>
  );
}

function CalendarClientAgendaCell({ row, fmt, navigate }) {
  const items = row.agendaItems || [];
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontWeight: 800, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{calField(row, "name", fmt)}</div>
      <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap", marginTop: 3 }}>
        {items.slice(0, 2).map(item => <CalendarAgendaTag key={item.id} item={item} navigate={navigate} compact />)}
        {items.length > 2 && <span className="pill mono" style={{ fontSize: 9, padding: "2px 5px", background: "var(--surface-3)", color: "var(--muted)" }}>+{items.length - 2}</span>}
        <button type="button" onClick={event => {
          event.preventDefault();
          event.stopPropagation();
          navigate("agenda", calAgendaCreateParams(row));
        }} title="Agendar seguimiento" style={{ display: "inline-flex", alignItems: "center", gap: 3, color: "var(--blue)", fontSize: 9.5, fontWeight: 850 }}>
          <Icon name="calendar" size={10} strokeWidth={2.2} />Agendar
        </button>
      </div>
    </div>
  );
}

/* Checklist de la fila. Vive dentro de un <tr>/tarjeta que navega al perfil con
   click y con Enter/Espacio, así que cada chip corta la propagación igual que el
   botón "Agendar". */
function CalendarFollowupChip({ active, label, title, tone, onToggle, compact }) {
  const palette = tone === "quoted"
    ? { on: "var(--green-700)", bg: "var(--green-soft)", border: "var(--green)" }
    : { on: "var(--blue)", bg: "var(--blue-soft)", border: "var(--blue)" };
  return (
    <button type="button" role="switch" aria-checked={active} aria-label={title} title={title}
      onClick={event => { event.preventDefault(); event.stopPropagation(); onToggle(!active); }}
      onKeyDown={event => { if (event.key === "Enter" || event.key === " ") event.stopPropagation(); }}
      className="pill" style={{
        gap: 3, padding: compact ? "2px 6px" : "3px 7px", fontSize: compact ? 9 : 9.8, fontWeight: 900,
        whiteSpace: "nowrap", cursor: "pointer",
        background: active ? palette.bg : "var(--surface-3)",
        color: active ? palette.on : "var(--muted)",
        border: "1px solid " + (active ? palette.border : "var(--line)"),
      }}>
      <Icon name="check" size={compact ? 9 : 10} strokeWidth={active ? 3 : 2} />{label}
    </button>
  );
}

function CalendarFollowupCell({ row, onToggle, compact = false }) {
  const state = calFollowupState(row);
  const autoHint = state.quotedAuto ? " (marcado por una cotización guardada)" : "";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
      <CalendarFollowupChip active={state.contacted} label="Contactado" tone="contacted" compact={compact}
        title={(state.contacted ? "Desmarcar" : "Marcar") + " como contactado hoy"}
        onToggle={next => onToggle(row, { contacted: next })} />
      <CalendarFollowupChip active={state.quoted} label="Cotizado" tone="quoted" compact={compact}
        title={(state.quoted ? "Desmarcar" : "Marcar") + " como cotizado hoy" + autoHint}
        onToggle={next => onToggle(row, { quoted: next })} />
    </div>
  );
}

/* Avance del día: cuántos clientes de la lista ya fueron contactados. */
function CalendarFollowupProgress({ rows, compact = false }) {
  const progress = calFollowupProgress(rows);
  if (!progress.total) return null;
  const done = progress.contacted >= progress.total;
  const color = done ? "var(--green-700)" : progress.contacted ? "var(--blue)" : "var(--muted-2)";
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 2 }}
      title={progress.contacted + " de " + progress.total + " clientes contactados · " + progress.quoted + " cotizados"}>
      <span className="mono" style={{ fontSize: compact ? 9 : 10, fontWeight: 900, color }}>
        {progress.contacted}/{progress.total} contactados
      </span>
      <span style={{ height: 4, borderRadius: 99, background: "var(--surface-3)", overflow: "hidden" }}>
        <span style={{ display: "block", height: "100%", width: Math.max(progress.contacted ? 4 : 0, progress.pct) + "%", background: color, borderRadius: 99, transition: "width .3s" }} />
      </span>
    </div>
  );
}

function CalendarDetailCell({ row, column, fmt, navigate, onToggleFollowup }) {
  if (column === "pricingResult") return <CalendarPricingCell row={row} />;
  if (column === "seguimiento") return <CalendarFollowupCell row={row} onToggle={onToggleFollowup} />;
  if (column === "historicalSpread") return <CalendarHistoricalSpreadCell activity={row.activity} />;
  if (column === "date") {
    const fullDate = calField(row, column, fmt);
    return <time className="mono" dateTime={String(row.date || "").slice(0, 10)} aria-label={"Fecha " + fullDate} title={fullDate} style={{ fontSize: 11.5, fontWeight: 850, whiteSpace: "nowrap" }}>{calCompactDate(row.date)}</time>;
  }
  if (column === "direction") return <DirectionPill direction={row.direction} />;
  if (column === "probability") return <div title="Probabilidad de operacion para esta fecha"><ProbabilityPill p={row.probability} /></div>;
  if (column === "name") return <CalendarClientAgendaCell row={row} fmt={fmt} navigate={navigate} />;
  return calField(row, column, fmt);
}

function CalendarDetailTable({ rows, columns, schema = "month", fmt, navigate, sort, sortDir, onSort, onToggleFollowup, emptyMessage }) {
  const visible = columns.map(id => CAL_COLUMNS[schema].find(c => c.id === id)).filter(Boolean);
  const sortable = new Set(["date", "weekday", "name", "seguimiento", "cu", "ejecutivo", "product", "direction", "moneda", "amountUsd", "rof", "probability"]);
  const activeKey = sort === "prob" ? "probability" : sort === "volume" ? "amountUsd" : sort;
  const tableMinWidth = visible.reduce((total, column) => total + (CAL_COLUMN_WIDTHS[column.id] || 120), 0);
  return (
    <div className="card" style={{ padding: 0, overflow: "hidden" }}>
      <div style={{ overflowX: "auto", maxWidth: "100%" }}>
        <table style={{ width: "100%", minWidth: tableMinWidth, borderCollapse: "collapse", tableLayout: "fixed" }}>
          <thead>
            <tr style={{ background: "var(--surface-2)" }}>
              {visible.map(c => {
                const canSort = sortable.has(c.id);
                const active = activeKey === c.id;
                return (
                  <th key={c.id} aria-sort={active ? (sortDir === "asc" ? "ascending" : "descending") : "none"}
                    style={{ width: CAL_COLUMN_WIDTHS[c.id] || 120, minWidth: CAL_COLUMN_WIDTHS[c.id] || 120, maxWidth: CAL_COLUMN_WIDTHS[c.id] || 120, textAlign: "left", padding: 0, fontSize: 10.5, color: active ? "var(--green-700)" : "var(--muted)", textTransform: "uppercase", letterSpacing: "0.04em", borderBottom: "1px solid var(--line)", whiteSpace: "nowrap" }}>
                    <button type="button" disabled={!canSort} onClick={() => canSort && onSort(c.id)}
                      title={canSort ? "Ordenar por " + c.label : ""}
                      style={{ width: "100%", padding: c.id === "date" ? "9px 8px" : "9px 10px", display: "inline-flex", alignItems: "center", justifyContent: "flex-start", gap: 4, color: "inherit", background: "transparent", border: 0, font: "inherit", fontWeight: active ? 900 : 800, textTransform: "inherit", letterSpacing: "inherit", cursor: canSort ? "pointer" : "default" }}>
                      {c.label}
                      {canSort && <span aria-hidden="true" style={{ fontSize: 11, opacity: active ? 1 : 0.35 }}>{active ? (sortDir === "asc" ? "↑" : "↓") : "↕"}</span>}
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={String(r.date || "") + ":" + String(r.cu)} role="link" tabIndex={0}
                onClick={() => navigate("clients", { cu: String(r.cu) })}
                onKeyDown={event => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    navigate("clients", { cu: String(r.cu) });
                  }
                }}
                title={"Abrir perfil de " + (r.name || r.cu)}
                style={{ borderBottom: "1px solid var(--line-2)", cursor: "pointer" }}
                onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"}
                onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                {visible.map(c => (
                  <td key={c.id} style={{ width: CAL_COLUMN_WIDTHS[c.id] || 120, minWidth: CAL_COLUMN_WIDTHS[c.id] || 120, maxWidth: CAL_COLUMN_WIDTHS[c.id] || 120, padding: c.id === "date" ? "7px 8px" : "7px 10px", fontSize: 12, color: "var(--ink)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: c.id === "historicalSpread" || c.id === "pricingResult" ? "normal" : "nowrap", verticalAlign: "middle" }} title={["date", "pricingResult", "historicalSpread"].includes(c.id) ? undefined : calField(r, c.id, fmt)}>
                    <CalendarDetailCell row={r} column={c.id} fmt={fmt} navigate={navigate} onToggleFollowup={onToggleFollowup} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length && <div style={{ padding: 30, textAlign: "center", color: "var(--muted)", fontSize: 13 }}>{emptyMessage || "Sin clientes para las fechas y filtros seleccionados."}</div>}
    </div>
  );
}

function ProbabilityPill({ p }) {
  const pct = Math.round((p || 0) * 100);
  const bg = pct >= 70 ? "var(--green-soft)" : pct >= 40 ? "var(--gold-soft)" : "var(--surface-3)";
  const fg = pct >= 70 ? "var(--green-700)" : pct >= 40 ? "var(--gold-600)" : "var(--muted)";
  return <span className="mono pill" style={{ background: bg, color: fg, fontSize: 11.5, padding: "3px 8px", fontWeight: 900 }}>{pct}%</span>;
}

function DirectionPill({ direction }) {
  const dir = direction || "Sin datos";
  const col = dir === "Venta" ? "var(--blue)" : dir === "Compra" ? "var(--green-700)" : "var(--muted)";
  return <span className="pill" style={{ background: "color-mix(in srgb," + col + " 11%, #fff)", color: col, fontSize: 10.5, padding: "3px 8px", fontWeight: 900 }}>{dir}</span>;
}

function CadenceChip({ cadence }) {
  const label = cadence || "esporádico";
  const color = {
    semanal: "var(--green-700)",
    quincenal: "var(--blue)",
    mensual: "var(--gold-600)",
    bimensual: "#6B5BD2",
    esporádico: "var(--muted)",
  }[label] || "var(--muted)";
  return (
    <span className="pill" style={{ background: "color-mix(in srgb," + color + " 10%, #fff)", color, fontSize: 10, padding: "2px 7px", border: "1px solid color-mix(in srgb," + color + " 18%, #fff)", fontWeight: 900 }}>
      {label}
    </span>
  );
}

function calBusinessDayDistance(aIso, bIso) {
  let a = calDate(aIso), b = calDate(bIso);
  if (a > b) { const t = a; a = b; b = t; }
  let n = 0;
  const cur = new Date(a);
  while (cur < b) {
    cur.setDate(cur.getDate() + 1);
    if (cur.getDay() >= 1 && cur.getDay() <= 5) n += 1;
  }
  return n;
}

function calDedupeClientDates(rows) {
  const grouped = new Map();
  (rows || []).forEach(row => {
    const key = String(row.cu == null ? "" : row.cu);
    if (!grouped.has(key)) grouped.set(key, []);
    grouped.get(key).push(row);
  });
  const picked = [];
  grouped.forEach(list => {
    const sorted = [...list].sort((a, b) => (b.probability || 0) - (a.probability || 0) || String(a.date).localeCompare(String(b.date)));
    const peak = sorted[0];
    if (!peak) return;
    picked.push({ ...peak, isPeakDate: true });
    const secondary = sorted.slice(1).find(r =>
      (r.probability || 0) >= (peak.probability || 0) * 0.70 &&
      calBusinessDayDistance(r.date, peak.date) >= 3
    );
    if (secondary) picked.push({ ...secondary, isSecondaryDate: true, peakDate: peak.date });
  });
  return picked;
}

function CalendarWeekAgenda({ rows, weekIsos, expandedDays, setExpandedDays, fmt, navigate, onToggleFollowup, agendaItems = [] }) {
  const byDay = {};
  weekIsos.forEach(iso => { byDay[iso] = []; });
  rows.forEach(r => {
    if (!byDay[r.date]) byDay[r.date] = [];
    byDay[r.date].push(r);
  });
  const maxVisible = 5;
  const toggleDay = (iso) => setExpandedDays(prev => ({ ...prev, [iso]: !prev[iso] }));
  const weekVol = rows.reduce((s, r) => s + (Number(r.amountUsd) || 0), 0);
  const weekRof = calAggregateRof(rows);
  const agendaByDay = calAgendaByDate(agendaItems);

  return (
    <div className="card" style={{ padding: 0, overflow: "hidden" }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,minmax(190px,1fr))", borderBottom: "1px solid var(--line)", background: "var(--surface-2)" }}>
        {weekIsos.map((iso, i) => {
          const dayRows = byDay[iso] || [];
          const vol = dayRows.reduce((s, r) => s + (Number(r.amountUsd) || 0), 0);
          const rof = calAggregateRof(dayRows);
          const dayAgenda = agendaByDay[iso] || [];
          return (
            <div key={iso} style={{ padding: "10px 12px", borderRight: i < 4 ? "1px solid var(--line)" : "none" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                <div>
                  <div className="mono" style={{ fontSize: 17, fontWeight: 900, color: "var(--green-700)", lineHeight: 1 }}>{iso.slice(8, 10)}</div>
                  <div style={{ fontSize: 11.5, fontWeight: 800, color: "var(--ink-2)", marginTop: 2 }}>{CAL_WEEK_DAYS[i].full}</div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                  {dayAgenda.length > 0 && <button type="button" onClick={() => navigate("agenda", { date: iso, item: dayAgenda[0].id, cu: dayAgenda[0].cu })} title="Abrir compromisos" className="pill mono" style={{ background: "var(--blue-tint)", color: "var(--blue)", fontSize: 9.5, padding: "2px 6px", fontWeight: 900 }}>{dayAgenda.length} agenda</button>}
                  <span className="pill mono" style={{ background: dayRows.length ? "var(--gold-soft)" : "var(--surface-3)", color: dayRows.length ? "var(--gold-600)" : "var(--muted)", fontSize: 10.5, padding: "2px 7px", fontWeight: 900 }}>{dayRows.length}</span>
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, marginTop: 7, fontSize: 10.5, color: "var(--muted)" }}>
                <span>{fmt.usd(vol)}</span>
                <span style={{ color: rof.status === "complete" ? "var(--green-700)" : "var(--muted)", fontWeight: 800 }}>{calRofAggregateLabel(rof)}</span>
              </div>
              <div style={{ marginTop: 6 }}><CalendarFollowupProgress rows={dayRows} compact /></div>
            </div>
          );
        })}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,minmax(190px,1fr))", minHeight: 520 }}>
        {weekIsos.map((iso, i) => {
          const dayRows = byDay[iso] || [];
          const dayAgenda = agendaByDay[iso] || [];
          const visible = expandedDays[iso] ? dayRows : dayRows.slice(0, maxVisible);
          return (
            <div key={iso} style={{ borderRight: i < 4 ? "1px solid var(--line)" : "none", padding: 8, minWidth: 0 }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
                {dayAgenda.slice(0, 3).map(item => {
                  const visual = calAgendaStatus(item);
                  return (
                    <button key={"agenda:" + item.id} type="button" onClick={() => navigate("agenda", { item: item.id, date: iso, cu: item.cu })}
                      style={{ padding: 8, borderRadius: 8, border: "1px solid color-mix(in srgb," + visual.tone + " 24%, #fff)", background: visual.bg, textAlign: "left" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 6, alignItems: "center" }}>
                        <span style={{ minWidth: 0, fontSize: 11.5, fontWeight: 900, color: "var(--ink-2)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{item.clientName || item.title || item.cu || "Compromiso"}</span>
                        <span className="pill" style={{ flexShrink: 0, fontSize: 8.5, padding: "2px 5px", background: "var(--surface)", color: visual.tone, fontWeight: 900 }}>{visual.label}</span>
                      </div>
                      <div className="mono" style={{ marginTop: 3, fontSize: 9.5, color: "var(--muted)" }}>{calAgendaTime(item) || "Todo el día"} · Agenda</div>
                    </button>
                  );
                })}
                {dayAgenda.length > 3 && <button type="button" onClick={() => navigate("agenda", { date: iso, item: dayAgenda[3].id, cu: dayAgenda[3].cu })} style={{ fontSize: 10.5, color: "var(--blue)", fontWeight: 850 }}>+{dayAgenda.length - 3} compromisos</button>}
                {visible.map((r, idx) => (
                  <div key={r.date + ":" + r.cu + ":" + idx} role="button" tabIndex={0} onClick={() => navigate("clients", { cu: r.cu })}
                    onKeyDown={e => { if (e.key === "Enter") navigate("clients", { cu: r.cu }); }}
                    title={"Abrir perfil de " + (r.name || r.cu)}
                    style={{ padding: 9, borderRadius: 8, border: "1px solid var(--line)", background: "var(--surface)", boxShadow: "none", cursor: "pointer" }}>
                    <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8, marginBottom: 6 }}>
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: 12.5, fontWeight: 900, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.name}>{r.name || r.cu}</div>
                        <div className="mono" style={{ fontSize: 10, color: "var(--muted-2)", marginTop: 1 }}>CU {r.cu}</div>
                      </div>
                      <ProbabilityPill p={r.probability} />
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 5, flexWrap: "wrap", marginBottom: 6 }}>
                      <DirectionPill direction={r.direction} />
                      <span className="pill" style={{ fontSize: 10.5, padding: "3px 7px", background: "var(--surface-2)", color: "var(--ink-2)", border: "1px solid var(--line-2)", fontWeight: 800 }}>{r.product || "Sin datos"}</span>
                      <CadenceChip cadence={r.cadenceLabel} />
                      {r.isSecondaryDate && <span className="pill" style={{ fontSize: 10, padding: "2px 7px", background: "var(--blue-tint)", color: "var(--blue)", fontWeight: 900 }}>2da fecha</span>}
                      {(r.agendaItems || []).slice(0, 1).map(item => <CalendarAgendaTag key={item.id} item={item} navigate={navigate} compact />)}
                    </div>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 5, fontSize: 10.5 }}>
                      <span className="mono" style={{ color: "var(--ink-2)", fontWeight: 800 }}>{calField(r, "amountUsd", fmt)}</span>
                      <span className="mono" style={{ color: "var(--muted)" }}>{calField(r, "moneda", fmt)}</span>
                      <span className="mono" style={{ color: "var(--green-700)", fontWeight: 900 }}>{calField(r, "rof", fmt)}</span>
                      <span style={{ color: "var(--muted)" }}>{r.ejecutivo || "Sin ejecutivo"}</span>
                    </div>
                    <div style={{ marginTop: 7, display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                      <CalendarFollowupCell row={r} onToggle={onToggleFollowup} compact />
                      <button type="button" onClick={event => { event.preventDefault(); event.stopPropagation(); navigate("agenda", calAgendaCreateParams(r)); }} style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 10, fontWeight: 850, color: "var(--blue)" }}><Icon name="calendar" size={11} strokeWidth={2.2} />Agendar</button>
                    </div>
                  </div>
                ))}
                {!dayRows.length && <div style={{ padding: "12px 8px", textAlign: "center", color: "var(--muted-2)", fontSize: 12 }}>Sin operaciones esperadas</div>}
                {dayRows.length > maxVisible && (
                  <button onClick={() => toggleDay(iso)} style={{ height: 30, borderRadius: 8, border: "1px solid var(--line)", background: "var(--surface-2)", color: "var(--green-700)", fontSize: 12, fontWeight: 900 }}>
                    {expandedDays[iso] ? "Ver menos" : "Ver " + (dayRows.length - maxVisible) + " mas"}
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", padding: "10px 13px", borderTop: "1px solid var(--line)", background: "var(--surface-2)", fontSize: 11.5, color: "var(--muted)" }}>
        <span>{rows.length} predicciones · {calActiveAgendaItems(agendaItems).length} compromisos en la semana seleccionada.</span>
        <span>Volumen {fmt.usd(weekVol)} · ROF {calRofAggregateLabel(weekRof)}</span>
      </div>
    </div>
  );
}

function CalendarMonthGrid({ anchor, rows, selectedDays, onToggleDay, fmt, agendaItems = [], navigate }) {
  const a = calDate(anchor);
  const year = a.getFullYear(), month = a.getMonth();
  const first = new Date(year, month, 1);
  const start = new Date(first);
  start.setDate(first.getDate() - ((first.getDay() + 6) % 7));
  const last = new Date(year, month + 1, 0);
  const byDay = {};
  rows.forEach(r => { (byDay[r.date] = byDay[r.date] || []).push(r); });
  const agendaByDay = calAgendaByDate(agendaItems);
  const selected = new Set(selectedDays || []);
  const weeks = [];
  let cur = new Date(start);
  while (cur <= last || cur.getDay() !== 1) {
    const wk = [];
    for (let i = 0; i < 5; i++) {
      const d = new Date(cur);
      d.setDate(cur.getDate() + i);
      wk.push(d);
    }
    weeks.push(wk);
    cur.setDate(cur.getDate() + 7);
    if (weeks.length > 6) break;
  }
  return (
    <div className="card" style={{ padding: 12, boxShadow: "none" }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 7, marginBottom: 7 }}>
        {CAL_WEEK_DAYS.map(d => <div key={d.key} className="eyebrow" style={{ textAlign: "center", fontSize: 10 }}>{d.label}</div>)}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
        {weeks.map((wk, wi) => (
          <div key={wi} style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 7 }}>
            {wk.map(d => {
              const iso = calIso(d);
              const inMonth = d.getMonth() === month;
              const dayRows = byDay[iso] || [];
              const vol = dayRows.reduce((s, r) => s + (Number(r.amountUsd) || 0), 0);
              const rof = calAggregateRof(dayRows);
              const dayAgenda = agendaByDay[iso] || [];
              const active = selected.has(iso);
              return (
                <button key={iso} type="button" disabled={!inMonth} aria-pressed={active}
                  aria-label={(active ? "Deseleccionar " : "Seleccionar ") + iso}
                  onClick={() => inMonth && onToggleDay(iso)} className="card"
                  style={{ minHeight: 106, padding: 8, textAlign: "left", boxShadow: active ? "0 0 0 2px color-mix(in srgb, var(--green) 12%, transparent)" : "none", border: active ? "1.5px solid var(--green)" : "1px solid var(--line)", background: active ? "var(--green-soft)" : inMonth ? "var(--surface)" : "var(--surface-2)", opacity: inMonth ? 1 : 0.45, cursor: inMonth ? "pointer" : "default" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                    <span style={{ fontSize: 12, fontWeight: 900, color: active ? "var(--green-700)" : "var(--ink-2)" }}>{d.getDate()}</span>
                    <div style={{ display: "flex", gap: 3, alignItems: "center" }}>
                      {dayAgenda.length > 0 && <span role="link" tabIndex={0} onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); event.stopPropagation(); navigate("agenda", { date: iso, item: dayAgenda[0].id, cu: dayAgenda[0].cu }); } }} onClick={event => { event.preventDefault(); event.stopPropagation(); navigate("agenda", { date: iso, item: dayAgenda[0].id, cu: dayAgenda[0].cu }); }} title={dayAgenda.length + " compromisos en Agenda"} className="pill mono" style={{ fontSize: 9, padding: "1px 5px", background: "var(--blue-tint)", color: "var(--blue)", fontWeight: 900 }}>{dayAgenda.length} agenda</span>}
                      {dayRows.length > 0 && <span className="pill mono" style={{ fontSize: 9.5, padding: "1px 6px", background: "var(--gold-soft)", color: "var(--gold-600)" }}>{dayRows.length}</span>}
                    </div>
                  </div>
                  {inMonth && dayRows.length > 0 ? (
                    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                      <span style={{ fontSize: 10.5, color: "var(--muted)" }}>{fmt.usd(vol)}</span>
                      <span style={{ fontSize: 10.5, color: rof.status === "complete" ? "var(--green-700)" : "var(--muted)", fontWeight: 800 }}>{calRofAggregateLabel(rof)}</span>
                      <CalendarFollowupProgress rows={dayRows} compact />
                      <span style={{ fontSize: 10.5, color: "var(--muted-2)" }}>{dayRows.slice(0, 2).map(r => r.name).join(", ")}{dayRows.length > 2 ? " +" + (dayRows.length - 2) : ""}</span>
                    </div>
                  ) : inMonth ? <span style={{ fontSize: 11, color: "var(--muted-2)" }}>{dayAgenda.length ? "Compromiso sin señal predictiva" : "Sin señal"}</span> : null}
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

function CalendarAgendaSummary({ items, selectedDays, navigate, fmt }) {
  const selected = new Set(selectedDays || []);
  const visible = calActiveAgendaItems(items)
    .filter(item => selected.has(calAgendaDate(item)))
    .sort((a, b) => (calAgendaDate(a) + " " + String(calAgendaTime(a) || "00:00")).localeCompare(calAgendaDate(b) + " " + String(calAgendaTime(b) || "00:00")));
  if (!selected.size) return null;
  return (
    <div className="card" style={{ marginTop: 10, padding: 12, boxShadow: "none" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginBottom: visible.length ? 9 : 0 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 900 }}>
          <Icon name="clock" size={15} strokeWidth={2.1} style={{ color: "var(--blue)" }} />Compromisos en los días seleccionados
          <span className="pill mono" style={{ background: visible.length ? "var(--blue-tint)" : "var(--surface-3)", color: visible.length ? "var(--blue)" : "var(--muted)", fontSize: 10, padding: "2px 7px" }}>{visible.length}</span>
        </div>
        <button type="button" onClick={() => navigate("agenda", visible.length ? { date: calAgendaDate(visible[0]), item: visible[0].id, cu: visible[0].cu } : {})} style={{ color: "var(--blue)", fontSize: 11.5, fontWeight: 850 }}>Abrir Agenda</button>
      </div>
      {visible.length ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(210px,1fr))", gap: 7 }}>
          {visible.map(item => {
            const visual = calAgendaStatus(item);
            return (
              <button key={item.id} type="button" onClick={() => navigate("agenda", { item: item.id, date: calAgendaDate(item), cu: item.cu })}
                style={{ minWidth: 0, padding: "8px 9px", borderRadius: 8, border: "1px solid var(--line)", background: "var(--surface-2)", textAlign: "left", display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ width: 7, height: 28, borderRadius: 9, background: visual.tone, flexShrink: 0 }} />
                <span style={{ minWidth: 0, flex: 1 }}>
                  <span style={{ display: "block", fontSize: 11.5, fontWeight: 900, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{item.clientName || item.title || item.cu || "Compromiso"}</span>
                  <span className="mono" style={{ display: "block", marginTop: 2, fontSize: 9.5, color: "var(--muted)" }}>{fmt.date(calAgendaDate(item))} · {calAgendaTime(item) || "Todo el día"}</span>
                </span>
                <span className="pill" style={{ fontSize: 9, padding: "2px 5px", background: visual.bg, color: visual.tone, fontWeight: 900 }}>{visual.label}</span>
              </button>
            );
          })}
        </div>
      ) : <div style={{ fontSize: 11.5, color: "var(--muted)" }}>No hay compromisos agendados para esta selección.</div>}
    </div>
  );
}

// Tipo de cada columna, para que el Excel pinte el semáforo de probabilidad y
// los colores de Compra/Venta igual que en pantalla.
function calColType(id) {
  if (id === "probability") return "prob";
  if (id === "direction") return "direction";
  return "text";
}

function calExportColumn(column, row, fmt) {
  if (column.id === "date") {
    return { headers: [column.label], types: [calColType(column.id)], values: [String(row.date || "").slice(0, 10)] };
  }
  if (column.id === "rof" && calNum(row.rofEsperado) == null) {
    return { headers: [column.label], types: [calColType(column.id)], values: ["Sin datos"] };
  }
  if (column.id === "pricingResult") {
    const pricing = row.pricing || {};
    const acceptance = pricing.recommendedProbability == null ? "-" : Math.round(Number(pricing.recommendedProbability) * 100) + "%";
    return {
      headers: ["Spread conservador", "Spread recomendado", "Spread agresivo", "Probabilidad de aceptacion", "Confianza", "Benchmark", "Fuente benchmark", "Fuente modelo aceptacion"],
      types: ["text", "text", "text", "prob", "text", "text", "text", "text"],
      values: [pricing.conservative, pricing.recommended, pricing.aggressive].map(value => value == null ? "Resultado no disponible" : Math.round(Number(value)) + " bps")
        .concat([acceptance, pricing.confidence || "Sin datos", pricing.benchmark == null ? "Sin datos" : Number(pricing.benchmark).toFixed(1) + " bps", pricing.benchmarkSource || "Sin datos", pricing.acceptanceSource || "Sin datos"]),
    };
  }
  if (column.id === "historicalSpread") {
    const activity = row.activity || {};
    const keys = ["spreadMin", "spreadAvg", "spreadMax", "spreadMin3m", "spreadAvg3m", "spreadMax3m"];
    return {
      headers: ["Historico minimo", "Historico promedio", "Historico maximo", "3M minimo", "3M promedio", "3M maximo"],
      types: keys.map(() => "text"),
      values: keys.map(key => activity[key]?.bps == null ? "Sin datos" : Number(activity[key].bps).toFixed(1) + " bps"),
    };
  }
  return { headers: [column.label], types: [calColType(column.id)], values: [calField(row, column.id, fmt)] };
}

function calExportColumnMeta(column) {
  if (column.id === "pricingResult") return {
    headers: ["Spread conservador", "Spread recomendado", "Spread agresivo", "Probabilidad de aceptacion", "Confianza", "Benchmark", "Fuente benchmark", "Fuente modelo aceptacion"],
    types: ["text", "text", "text", "prob", "text", "text", "text", "text"],
  };
  if (column.id === "historicalSpread") return {
    headers: ["Historico minimo", "Historico promedio", "Historico maximo", "3M minimo", "3M promedio", "3M maximo"],
    types: ["text", "text", "text", "text", "text", "text"],
  };
  return { headers: [column.label], types: [calColType(column.id)] };
}

function buildCalendarExport({ view, rows, visibleColumns, fmt, savedViewName }) {
  const safeView = view === "week" ? "week" : "month";
  const selectedColumns = calVisibleColumnsFor(safeView, visibleColumns && visibleColumns[safeView]);
  const cols = selectedColumns.map(id => CAL_COLUMNS[safeView].find(column => column.id === id)).filter(Boolean);
  const headers = [];
  const cellTypes = [];
  cols.forEach(column => {
    const spec = calExportColumnMeta(column);
    headers.push(...spec.headers);
    cellTypes.push(...spec.types);
  });
  const rowsOut = calUniqueClientDates(rows).map(row => {
    const out = [];
    cols.forEach(column => out.push(...calExportColumn(column, row, fmt).values));
    return out;
  });
  return { view: safeView, savedViewName, headers, cellTypes, rows: rowsOut };
}

function CalendarView({ navigate, viewParams }) {
  const { fmt } = window.KYO;
  const initialView = viewParams && viewParams.view === "week" ? "week" : "month";
  const initialAnchor = calIsValidIso(viewParams && viewParams.date)
    ? String(viewParams.date).slice(0, 10)
    : calToday();
  let pendingQuery = "";
  try { pendingQuery = sessionStorage.getItem("kyo_calendar_pending_query") || ""; sessionStorage.removeItem("kyo_calendar_pending_query"); } catch (e) {}
  const initialFilters = { ...CAL_DEFAULT_FILTERS, query: pendingQuery };
  const [view, setView] = useStateCal(initialView);
  const [anchor, setAnchor] = useStateCal(initialAnchor);
  const [filters, setFilters] = useStateCal(initialFilters);
  const [sort, setSort] = useStateCal("prob");
  const [sortDir, setSortDir] = useStateCal("desc");
  const [calendarData, setCalendarData] = useStateCal(null);
  const [loading, setLoading] = useStateCal(true);
  const [error, setError] = useStateCal("");
  const [pricingById, setPricingById] = useStateCal({});
  const [pricingLoading, setPricingLoading] = useStateCal(false);
  const [pricingError, setPricingError] = useStateCal("");
  const [showMore, setShowMore] = useStateCal(false);
  const [savedViews, setSavedViews] = useStateCal(() => window.KYO.getSavedCalendarViews ? window.KYO.getSavedCalendarViews() : []);
  const [activeSaved, setActiveSaved] = useStateCal("");
  const [visibleColumns, setVisibleColumns] = useStateCal(calStoredVisibleColumns);
  const [selectedDays, setSelectedDays] = useStateCal(() => [calNearestBusinessDay(initialAnchor)]);
  const [expandedDays, setExpandedDays] = useStateCal({});
  const [notice, setNotice] = useStateCal("");
  const [agendaItems, setAgendaItems] = useStateCal([]);
  const [agendaError, setAgendaError] = useStateCal("");
  const [agendaRevision, setAgendaRevision] = useStateCal(0);
  const [followups, setFollowups] = useStateCal({});
  const [followupsRevision, setFollowupsRevision] = useStateCal(0);
  const [followupError, setFollowupError] = useStateCal("");
  const [version, setVersion] = useStateCal(0);
  const [showAllDates, setShowAllDates] = useStateCal(false);
  const selectionMonthRef = useRefCal(calMonthKey(initialAnchor));
  const pendingSelectionRef = useRefCal(null);
  const pricingRequestRef = useRefCal(0);
  const pricingAbortRef = useRefCal(null);

  useEffectCal(() => {
    try { localStorage.setItem(calColumnsStorageKey(), JSON.stringify(visibleColumns)); } catch (e) {}
  }, [visibleColumns, version]);

  useEffectCal(() => {
    const nextView = viewParams?.view === "week" ? "week" : "month";
    const nextAnchor = calIsValidIso(viewParams?.date) ? String(viewParams.date) : calToday();
    setView(nextView);
    setAnchor(nextAnchor);
    setExpandedDays({});
    if (nextView === "month") {
      const nextMonth = calMonthKey(nextAnchor);
      const pending = pendingSelectionRef.current;
      if (pending && pending.month === nextMonth) {
        setSelectedDays(pending.days);
        pendingSelectionRef.current = null;
      } else if (selectionMonthRef.current !== nextMonth) {
        setSelectedDays([calNearestBusinessDay(nextAnchor)]);
      }
      selectionMonthRef.current = nextMonth;
    }
  }, [viewParams?.view, viewParams?.date]);

  const calendarPeriod = view === "month" ? calMonthKey(anchor) : calIso(calWeekStart(anchor));
  const agendaRange = useMemoCal(() => {
    if (view === "week") {
      const dates = calWeekIsos(anchor);
      return { dateFrom: dates[0], dateTo: dates[dates.length - 1] };
    }
    const date = calDate(anchor);
    const first = new Date(date.getFullYear(), date.getMonth(), 1);
    const last = new Date(date.getFullYear(), date.getMonth() + 1, 0);
    return { dateFrom: calIso(first), dateTo: calIso(last) };
  }, [view, calendarPeriod]);
  useEffectCal(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    setCalendarData(null);
    window.KYO.loadFeaturedCalendar(view, anchor).then(c => {
      if (cancelled) return;
      setCalendarData(c);
      if (c && c.error) setError(c.error);
      else if (c && c.demo) setError("El calendario predictivo mensual requiere un libro cargado (Excel).");
      else if (c && c.status === "no_data") setError("Sin datos cargados para el calendario predictivo.");
    }).catch(fetchError => {
      if (cancelled) return;
      setCalendarData({ ok: false, days: {} });
      setError(fetchError.message || "Calendario no disponible.");
    }).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [view, calendarPeriod, version]);

  useEffectCal(() => {
    let cancelled = false;
    setAgendaError("");
    if (!window.KYO.loadAgendaItems) {
      setAgendaItems([]);
      return () => { cancelled = true; };
    }
    window.KYO.loadAgendaItems({ ...agendaRange, includeCompleted: true }).then(data => {
      if (cancelled) return;
      setAgendaItems(Array.isArray(data) ? data : Array.isArray(data?.items) ? data.items : []);
    }).catch(loadError => {
      if (cancelled) return;
      setAgendaItems([]);
      setAgendaError(loadError.message || "No se pudieron cargar los compromisos de Agenda.");
    });
    return () => { cancelled = true; };
  }, [agendaRange.dateFrom, agendaRange.dateTo, agendaRevision, version]);

  useEffectCal(() => {
    const refresh = () => setAgendaRevision(value => value + 1);
    window.addEventListener("kyo:agenda-updated", refresh);
    return () => window.removeEventListener("kyo:agenda-updated", refresh);
  }, []);

  // Checklist del periodo visible. Su fallo no puede tumbar el calendario: si no
  // carga, las filas simplemente aparecen sin marcar.
  useEffectCal(() => {
    let cancelled = false;
    if (!window.KYO.loadClientFollowups) {
      setFollowups({});
      return () => { cancelled = true; };
    }
    window.KYO.loadClientFollowups(agendaRange).then(data => {
      if (!cancelled) setFollowups(data.byKey || {});
    }).catch(() => { if (!cancelled) setFollowups({}); });
    return () => { cancelled = true; };
  }, [agendaRange.dateFrom, agendaRange.dateTo, followupsRevision, version]);

  useEffectCal(() => {
    const refresh = () => setFollowupsRevision(value => value + 1);
    window.addEventListener("kyo:followups-updated", refresh);
    return () => window.removeEventListener("kyo:followups-updated", refresh);
  }, []);

  useEffectCal(() => {
    const onUser = () => {
      setVisibleColumns(calStoredVisibleColumns());
      setVersion(v => v + 1);
    };
    window.addEventListener("kyo:user-updated", onUser);
    window.addEventListener("kyo:data-updated", onUser);
    return () => {
      window.removeEventListener("kyo:user-updated", onUser);
      window.removeEventListener("kyo:data-updated", onUser);
    };
  }, []);

  const calendarRowsBase = useMemoCal(() => {
    const days = window.KYO.getVisibleFeaturedCalendar(calendarData);
    const clientsByCu = new Map((window.KYO.clients || []).map(client => [String(client.cu == null ? "" : client.cu), client]));
    const rows = [];
    Object.entries(days || {}).forEach(([iso, list]) => (list || []).forEach(r => rows.push(calNormalizeRow(r, iso, clientsByCu))));
    return calUniqueClientDates(rows);
  }, [calendarData, version]);

  const pricingOffers = useMemoCal(() => calBuildPricingOffers(calendarRowsBase), [calendarRowsBase]);
  const pricingOfferKey = useMemoCal(() => JSON.stringify(pricingOffers.map(item => item.id)), [pricingOffers]);

  useEffectCal(() => {
    pricingAbortRef.current?.abort();
    const controller = new AbortController();
    pricingAbortRef.current = controller;
    const requestId = ++pricingRequestRef.current;
    setPricingById({});
    setPricingError("");
    if (!pricingOffers.length || !calendarData || calendarData.demo || calendarData.ok === false) {
      setPricingLoading(false);
      return () => controller.abort();
    }
    setPricingLoading(true);
    window.KYO.simulatePricingBatch(pricingOffers, { signal: controller.signal }).then(results => {
      if (requestId !== pricingRequestRef.current || controller.signal.aborted) return;
      const mapped = {};
      (results || []).forEach(result => { if (result && result.id != null) mapped[String(result.id)] = result; });
      setPricingById(mapped);
    }).catch(batchError => {
      if (requestId !== pricingRequestRef.current || batchError.name === "AbortError") return;
      setPricingById({});
      setPricingError(batchError.message || "Resultado del Cotizador no disponible.");
    }).finally(() => {
      if (requestId === pricingRequestRef.current && !controller.signal.aborted) setPricingLoading(false);
    });
    return () => controller.abort();
  }, [pricingOfferKey, calendarData]);

  const agendaByClientDate = useMemoCal(() => calAgendaByClientDate(agendaItems), [agendaItems]);
  const calendarRows = useMemoCal(() => calendarRowsBase.map(row => {
    const id = calPricingSignature(row);
    const pricing = id ? pricingById[id] || null : null;
    const key = calFollowupKey(row.date, row.cu);
    const enriched = {
      ...row,
      agendaItems: agendaByClientDate[key] || [],
      followup: followups[key] || null,
      pricing,
      pricingStatus: pricing ? "ready" : pricingLoading && id ? "loading" : "unavailable",
    };
    enriched.rofEsperado = calEstimateRof(enriched);
    return enriched;
  }), [calendarRowsBase, pricingById, pricingLoading, agendaByClientDate, followups]);

  const weekIsos = useMemoCal(() => calWeekIsos(anchor), [anchor]);

  const weekBase = useMemoCal(() => {
    const set = new Set(weekIsos);
    const rows = calendarRows.filter(r => set.has(r.date));
    return showAllDates ? rows : calDedupeClientDates(rows);
  }, [calendarRows, weekIsos, showAllDates]);

  const monthBase = useMemoCal(() => {
    const set = new Set(calMonthIsos(anchor));
    return calUniqueClientDates(calendarRows.filter(r => set.has(r.date)));
  }, [calendarRows, anchor]);

  const weekAgendaRows = useMemoCal(() => calSortRows(applyCalendarFilters(weekBase, filters), sort, sortDir), [weekBase, filters, sort, sortDir]);
  const monthFiltered = useMemoCal(() => calMonthFilteredRows(monthBase, selectedDays, anchor, filters), [monthBase, selectedDays, anchor, filters]);
  const monthGridRows = monthFiltered.gridRows;
  const monthDetailRows = useMemoCal(() => calSortRows(monthFiltered.detailRows, sort, sortDir), [monthFiltered, sort, sortDir]);
  const currentRows = view === "week" ? weekAgendaRows : monthDetailRows;
  const optionBase = view === "week" ? weekBase : monthBase;
  const options = useMemoCal(() => calFilterOptions(optionBase), [optionBase]);
  const chips = useMemoCal(() => calFilterChips(filters), [filters]);
  const followupKpis = useMemoCal(() => calFollowupProgress(currentRows), [currentRows]);

  const setFilter = (key, value) => setFilters(prev => ({ ...prev, [key]: value }));
  const clearFilter = (key) => setFilters(prev => ({ ...prev, [key]: CAL_DEFAULT_FILTERS[key] }));
  const clearFilters = () => setFilters({ ...CAL_DEFAULT_FILTERS });
  const chooseSort = (key) => {
    setSort(key);
    setSortDir(["name", "cu", "ejecutivo", "product", "direction", "moneda", "date", "weekday"].includes(key) ? "asc" : "desc");
  };
  const sortFromColumn = (column) => {
    const key = column === "probability" ? "prob" : column === "amountUsd" ? "volume" : column;
    if (sort === key) {
      setSortDir(current => current === "desc" ? "asc" : "desc");
    } else {
      chooseSort(key);
    }
  };

  /* Marcar es la accion mas repetida del dia, asi que pinta al instante y el
     POST corrige despues. Si el guardado falla se revierte la casilla para no
     dejar al trader creyendo que registro una llamada que no quedo. */
  const toggleFollowup = (row, changes) => {
    const key = calFollowupKey(row?.date, row?.cu);
    const current = followups[key] || { cu: String(row?.cu || ""), date: String(row?.date || "").slice(0, 10), contacted: false, quoted: false, quotedAuto: false };
    setFollowups(prev => ({ ...prev, [key]: { ...current, ...changes } }));
    setFollowupError("");
    if (!window.KYO.setClientFollowup) return;
    window.KYO.setClientFollowup({ cu: current.cu, date: current.date, ...changes })
      .then(saved => {
        if (saved) setFollowups(prev => ({ ...prev, [key]: saved }));
      })
      .catch(saveError => {
        setFollowups(prev => ({ ...prev, [key]: current }));
        setFollowupError(saveError.message || "No se pudo guardar el seguimiento.");
      });
  };

  const shift = (amount) => {
    const d = calDate(anchor);
    if (view === "month") d.setMonth(d.getMonth() + amount, 1);
    else d.setDate(d.getDate() + amount * 7);
    navigate("calendar", { view, date: calIso(d) });
  };

  const changeRoute = (nextView, nextDate) => navigate("calendar", { view: nextView === "week" ? "week" : "month", date: nextDate });
  const toggleSelectedDay = (iso) => setSelectedDays(days => calToggleSelectedDays(days, iso, anchor));

  const title = useMemoCal(() => {
    if (view === "week") {
      const isos = calWeekIsos(anchor);
      return fmt.date(isos[0]) + " - " + fmt.date(isos[4]);
    }
    return fmt.monthYear(anchor.slice(0, 7));
  }, [view, anchor]);

  const saveView = (nameOverride) => {
    const name = nameOverride || prompt("Nombre de la vista", activeSaved || "");
    if (!name) return;
    const rows = window.KYO.saveCalendarView({
      name,
      view,
      anchor,
      filters,
      sort,
      sortDir,
      visibleColumns,
      showAllDates,
      selectedDays: view === "month" ? calValidateSelectedDays(selectedDays, anchor) : [],
    });
    setSavedViews(rows);
    setActiveSaved(name);
    setNotice("Vista guardada.");
  };

  const loadSaved = (name) => {
    const v = savedViews.find(x => x.name === name);
    setActiveSaved(name || "");
    if (!v) return;
    const nextView = v.view === "week" ? "week" : "month";
    const nextAnchor = calIsValidIso(v.anchor) ? String(v.anchor).slice(0, 10) : calToday();
    if (nextView === "month") {
      const hasSavedSelection = Object.prototype.hasOwnProperty.call(v, "selectedDays");
      const restored = hasSavedSelection
        ? calValidateSelectedDays(v.selectedDays, nextAnchor)
        : [calNearestBusinessDay(nextAnchor)];
      pendingSelectionRef.current = nextView !== view || nextAnchor !== anchor
        ? { month: calMonthKey(nextAnchor), days: restored }
        : null;
      setSelectedDays(restored);
    } else pendingSelectionRef.current = null;
    changeRoute(nextView, nextAnchor);
    setFilters({ ...CAL_DEFAULT_FILTERS, ...(v.filters || {}) });
    setSort(v.sort || "prob");
    setSortDir(v.sortDir === "asc" ? "asc" : "desc");
    setShowAllDates(!!v.showAllDates);
    const vc = v.visibleColumns || {};
    const savedMonthSource = Array.isArray(vc.month) ? vc.month : (Array.isArray(vc.day) ? vc.day : []);
    setVisibleColumns({
      week: calVisibleColumnsFor("week", vc.week),
      month: calVisibleColumnsFor("month", savedMonthSource),
    });
  };

  const deleteSaved = () => {
    if (!activeSaved) return;
    const rows = window.KYO.deleteCalendarView(activeSaved);
    setSavedViews(rows);
    setActiveSaved("");
    setNotice("Vista eliminada.");
  };

  const exportPayload = async () => {
    const base = buildCalendarExport({ view, rows: currentRows, visibleColumns, fmt, savedViewName: activeSaved });
    // Metadatos de la vista para que el Excel documente qué se está viendo:
    // título (rango de fechas), filtros activos y KPIs — igual que en pantalla.
    const viewLabel = { week: "Semana", month: "Mes" }[view] || view;
    const payload = {
      ...base,
      title: "Calendario · " + viewLabel + " · " + title,
      filters: chips.map(ch => ch.label),
      kpis: [
        ["Filas visibles", String(kpis.count)],
        ["Volumen esperado", fmt.usd(kpis.vol)],
        ["ROF esperado", calRofAggregateLabel(kpis.rofAggregate)],
        ["Prob. promedio", Math.round(kpis.prob * 100) + "%"],
      ],
    };
    const filename = await window.KYO.exportCalendar(payload);
    setNotice("Excel exportado: " + filename);
  };

  const kpis = useMemoCal(() => calCalendarKpis(currentRows), [currentRows]);

  const segBtn = (on) => ({ height: 36, padding: "0 13px", borderRadius: 9, border: "1px solid " + (on ? "var(--green)" : "var(--line)"), background: on ? "var(--green)" : "var(--surface)", color: on ? "#fff" : "var(--ink-2)", fontSize: 12.5, fontWeight: 900 });
  const navBtn = { height: 36, padding: "0 11px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", color: "var(--ink-2)", display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 800 };

  return (
    <div className="fade-up" style={{ maxWidth: 1320, margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 16, flexWrap: "wrap", marginBottom: 14 }}>
        <div>
          <div className="eyebrow">Pricing Intelligence</div>
          <h1 style={{ margin: "5px 0 4px", fontSize: 29, fontWeight: 900, letterSpacing: "-0.02em", display: "flex", alignItems: "center", gap: 10 }}>
            Calendario <span className="pill mono" style={{ background: "var(--blue-tint)", color: "var(--blue)", fontSize: 10.5, padding: "3px 8px", letterSpacing: 0 }}>IA</span>
          </h1>
          <p style={{ margin: 0, fontSize: 13.5, color: "var(--muted)" }}>Anticipa cuando podrian operar los clientes de la cartera activa.</p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          {window.PortfolioSelector && <PortfolioSelector compact />}
          <select value={activeSaved} onChange={e => loadSaved(e.target.value)} style={{ height: 36, minWidth: 170, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", padding: "0 10px", fontSize: 12.5, fontWeight: 700 }}>
            <option value="">Vistas guardadas</option>
            {savedViews.map(v => <option key={v.name} value={v.name}>{v.name}</option>)}
          </select>
          <button onClick={() => saveView()} style={navBtn}><Icon name="check" size={14} strokeWidth={2.4} />Guardar vista</button>
          <button onClick={() => activeSaved && saveView(activeSaved)} disabled={!activeSaved} style={{ ...navBtn, opacity: activeSaved ? 1 : 0.5 }}>Actualizar</button>
          <button onClick={deleteSaved} disabled={!activeSaved} title="Eliminar vista" style={{ ...navBtn, width: 36, padding: 0, justifyContent: "center", opacity: activeSaved ? 1 : 0.5 }}><Icon name="trash" size={14} strokeWidth={2} /></button>
          <CalendarColumnPicker view={view} visibleColumns={visibleColumns} setVisibleColumns={setVisibleColumns} />
          <button onClick={() => exportPayload()} disabled={pricingLoading} style={{ ...navBtn, background: "var(--green)", color: "#fff", border: "1px solid var(--green)", opacity: pricingLoading ? 0.55 : 1 }}><Icon name="download" size={14} strokeWidth={2.2} />Exportar Excel</button>
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
        <div style={{ display: "flex", gap: 6 }}>
          {[["month", "Mes"], ["week", "Semana"]].map(([k, label]) => <button key={k} onClick={() => changeRoute(k, anchor)} style={segBtn(view === k)}>{label}</button>)}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
          {view === "week" && <label style={{ height: 36, padding: "0 11px", borderRadius: 9, border: "1px solid " + (showAllDates ? "var(--blue)" : "var(--line)"), background: showAllDates ? "var(--blue-tint)" : "var(--surface)", color: showAllDates ? "var(--blue)" : "var(--ink-2)", display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 800, cursor: "pointer", userSelect: "none" }}>
            <input type="checkbox" checked={showAllDates} onChange={e => setShowAllDates(e.target.checked)} style={{ accentColor: "var(--green)" }} />
            Mostrar todas las fechas
          </label>}
          <select value={sort} onChange={e => chooseSort(e.target.value)} style={{ height: 36, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", padding: "0 10px", fontSize: 12.5, fontWeight: 800 }}>
            <option value="prob">Orden: probabilidad</option>
            <option value="rof">Orden: ROF</option>
            <option value="volume">Orden: volumen</option>
            <option value="spread">Orden: spread</option>
            <option value="name">Orden: cliente</option>
            <option value="ejecutivo">Orden: ejecutivo</option>
            <option value="product">Orden: producto</option>
            <option value="date">Orden: fecha</option>
          </select>
          <button onClick={() => setSortDir(current => current === "desc" ? "asc" : "desc")} style={navBtn}
            title={sortDir === "desc" ? "Actualmente de mayor a menor" : "Actualmente de menor a mayor"}>
            {sortDir === "desc" ? "Mayor a menor" : "Menor a mayor"}
            <span aria-hidden="true">{sortDir === "desc" ? "↓" : "↑"}</span>
          </button>
          <button onClick={() => shift(-1)} style={navBtn}><Icon name="chevronL" size={14} strokeWidth={2.2} />Anterior</button>
          <input type="date" value={anchor} onChange={e => changeRoute(view, e.target.value || calToday())} style={{ height: 36, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", padding: "0 10px", fontSize: 12.5, fontWeight: 800 }} />
          <button onClick={() => changeRoute(view, calToday())} style={{ ...navBtn, color: "var(--green-700)", background: "var(--green-soft)" }}>Hoy</button>
          <button onClick={() => shift(1)} style={navBtn}>Siguiente<Icon name="chevronR" size={14} strokeWidth={2.2} /></button>
          <span style={{ fontSize: 13.5, fontWeight: 900, minWidth: 180, textAlign: "right", textTransform: "capitalize" }}>{title}</span>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 10, marginBottom: 12 }}>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="Predicciones visibles" value={kpis.count.toLocaleString()} sub={view === "week" ? "filas semanales" : "cliente por dia"} /></div>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="Seguimiento" value={followupKpis.contacted + "/" + followupKpis.total} sub={followupKpis.quoted + " ya cotizados"} color={followupKpis.total && followupKpis.contacted >= followupKpis.total ? "var(--green-700)" : undefined} /></div>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="Volumen esperado" value={fmt.usd(kpis.vol)} sub="filtrado" /></div>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="ROF esperado" value={calRofAggregateLabel(kpis.rofAggregate)} sub={calRofAggregateSub(kpis.rofAggregate)} /></div>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="Prob. operacion promedio" value={Math.round(kpis.prob * 100) + "%"} sub="dias seleccionados" /></div>
      </div>

      <CalendarFilterPanel filters={filters} setFilter={setFilter} resetFilters={clearFilters} options={options} showMore={showMore} setShowMore={setShowMore} />
      <CalendarChips chips={chips} remove={clearFilter} clear={clearFilters} />

      {notice && <div style={{ marginBottom: 12, padding: "9px 12px", borderRadius: 9, background: "var(--green-soft)", color: "var(--green-700)", fontSize: 12.5, fontWeight: 800, display: "flex", justifyContent: "space-between", alignItems: "center" }}>{notice}<button onClick={() => setNotice("")} title="Cerrar"><Icon name="x" size={13} strokeWidth={2.2} /></button></div>}
      {error && <div style={{ marginBottom: 12, padding: "11px 14px", borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13, fontWeight: 700 }}>{error}</div>}
      {pricingError && <div style={{ marginBottom: 12, padding: "10px 13px", borderRadius: 10, background: "var(--gold-soft)", color: "var(--gold-600)", fontSize: 12.5, fontWeight: 750 }}>El calendario sigue disponible. {pricingError} Las filas muestran "Resultado no disponible".</div>}
      {agendaError && <div style={{ marginBottom: 12, padding: "10px 13px", borderRadius: 10, background: "var(--gold-soft)", color: "var(--gold-600)", fontSize: 12.5, fontWeight: 750 }}>Las predicciones siguen disponibles. {agendaError}</div>}
      {followupError && <div style={{ marginBottom: 12, padding: "10px 13px", borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12.5, fontWeight: 750 }}>{followupError} La marca se revirtio para no dar por hecho un contacto que no quedo guardado.</div>}
      {loading && <div style={{ padding: 18, fontSize: 13, color: "var(--muted)" }}>Calculando calendario...</div>}

      {!loading && view === "week" && (
        <CalendarWeekAgenda rows={weekAgendaRows} weekIsos={weekIsos} expandedDays={expandedDays} setExpandedDays={setExpandedDays} fmt={fmt} navigate={navigate} onToggleFollowup={toggleFollowup} agendaItems={agendaItems} />
      )}
      {!loading && view === "month" && (
        <>
          <div className="card" style={{ padding: "10px 12px", marginBottom: 8, boxShadow: "none", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
            <span style={{ fontSize: 12.5, color: "var(--ink-2)", fontWeight: 800 }}><span className="mono" style={{ color: "var(--green-700)", fontWeight: 900 }}>{selectedDays.length}</span> {selectedDays.length === 1 ? "dia seleccionado" : "dias seleccionados"}. Haz clic en un dia habil para agregarlo o retirarlo.</span>
            <button type="button" onClick={() => setSelectedDays([])} disabled={!selectedDays.length} style={{ ...navBtn, height: 32, opacity: selectedDays.length ? 1 : 0.45 }}>Limpiar seleccion</button>
          </div>
          <CalendarMonthGrid anchor={anchor} rows={monthGridRows} selectedDays={selectedDays} onToggleDay={toggleSelectedDay} fmt={fmt} agendaItems={agendaItems} navigate={navigate} />
          <CalendarAgendaSummary items={agendaItems} selectedDays={selectedDays} navigate={navigate} fmt={fmt} />
          <div style={{ marginTop: 12 }}>
            <CalendarDetailTable rows={monthDetailRows} columns={visibleColumns.month} schema="month" fmt={fmt} navigate={navigate} sort={sort} sortDir={sortDir} onSort={sortFromColumn} onToggleFollowup={toggleFollowup}
              emptyMessage={!selectedDays.length ? "Selecciona uno o mas dias habiles del calendario para ver el detalle." : "Sin clientes para los dias y filtros seleccionados."} />
          </div>
        </>
      )}
    </div>
  );
}

Object.assign(window, {
  CalendarView,
  CalendarFollowupCell,
  CalendarFollowupChip,
  CalendarFollowupProgress,
  buildCalendarExport,
  calAggregateRof,
  calFollowupKey,
  calFollowupMatchesFilter,
  calFollowupProgress,
  calFollowupState,
  calBuildPricingOffers,
  calCalendarKpis,
  calCompactDate,
  calDefaultVisibleColumns,
  calMonthFilteredRows,
  calNearestBusinessDay,
  calRofAggregateLabel,
  calToggleSelectedDays,
  calUniqueClientDates,
  calValidateSelectedDays,
  calVisibleColumnsFor,
});
