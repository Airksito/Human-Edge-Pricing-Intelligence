// calendar.jsx — pagina independiente de Calendario operativo
const { useMemo: useMemoCal, useState: useStateCal, useEffect: useEffectCal } = React;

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
  day: [
    { id: "name", label: "Cliente" },
    { id: "cu", label: "CU" },
    { id: "ejecutivo", label: "Ejecutivo" },
    { id: "product", label: "Producto esperado" },
    { id: "direction", label: "Compra/Venta" },
    { id: "moneda", label: "Moneda" },
    { id: "amountUsd", label: "Volumen esperado" },
    { id: "spread", label: "Spread esperado" },
    { id: "rof", label: "ROF esperado" },
    { id: "weekProb", label: "Probabilidad (L-V)" },
  ],
  week: [
    { id: "date", label: "Fecha" },
    { id: "weekday", label: "Dia" },
    { id: "name", label: "Cliente" },
    { id: "cu", label: "CU" },
    { id: "ejecutivo", label: "Ejecutivo" },
    { id: "product", label: "Producto esperado" },
    { id: "direction", label: "Compra/Venta" },
    { id: "amountUsd", label: "Volumen esperado" },
    { id: "spread", label: "Spread esperado" },
    { id: "rof", label: "ROF esperado" },
    { id: "probability", label: "Probabilidad" },
  ],
  month: [
    { id: "name", label: "Cliente" },
    { id: "cu", label: "CU" },
    { id: "ejecutivo", label: "Ejecutivo" },
    { id: "product", label: "Producto esperado" },
    { id: "direction", label: "Compra/Venta" },
    { id: "moneda", label: "Moneda" },
    { id: "amountUsd", label: "Volumen esperado" },
    { id: "spread", label: "Spread esperado" },
    { id: "rof", label: "ROF esperado" },
    { id: "weekProb", label: "Probabilidad (L-V)" },
  ],
};

function calDefaultVisibleColumns() {
  return {
    day: CAL_COLUMNS.day.filter(c => c.id !== "actions").map(c => c.id),
    week: CAL_COLUMNS.week.filter(c => c.id !== "actions").map(c => c.id),
    month: CAL_COLUMNS.month.filter(c => c.id !== "actions").map(c => c.id),
  };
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

function calNum(v) {
  if (v === "" || v == null) return null;
  const n = Number(String(v).replace(/,/g, ""));
  return Number.isFinite(n) ? n : null;
}

function calSafe(v, fallback = "Sin datos") {
  return v == null || v === "" ? fallback : v;
}

function calClientByCu(cu) {
  return (window.KYO.clients || []).find(c => c.cu === cu) || null;
}

function calMoneySpot() {
  const live = Number(window.KYO.liveSpot);
  if (Number.isFinite(live) && live > 0) return live;
  const spot = Number(window.KYO.market && window.KYO.market.spot);
  return Number.isFinite(spot) && spot > 0 ? spot : null;
}

function calEstimateRof(row) {
  const spread = calNum(row.medianSpread);
  const amount = calNum(row.amountUsd);
  const spot = calMoneySpot();
  if (spread == null || amount == null || spot == null) return null;
  return amount * (spread / 10000) * spot;
}

function calNormalizeRow(row, iso, dayRowsByCu) {
  const c = calClientByCu(row.cu);
  const dayRow = dayRowsByCu && dayRowsByCu[row.cu] ? dayRowsByCu[row.cu] : {};
  const medianSpread = row.medianSpread ?? dayRow.medianSpread ?? (c && c.stats ? c.stats.medianAccepted : null);
  const amountUsd = row.amountUsd ?? dayRow.amountUsd ?? (c && c.stats ? c.stats.avgTicketUSD : null);
  const base = {
    ...dayRow,
    ...row,
    date: iso || row.date || dayRow.date || calToday(),
    name: row.name || dayRow.name || (c && c.name) || row.cu,
    ejecutivo: row.ejecutivo || dayRow.ejecutivo || (c && c.ejecutivo) || "",
    cartera: row.cartera || dayRow.cartera || (window.KYO.clientCartera && c ? window.KYO.clientCartera(c) : ""),
    trader: row.trader || dayRow.trader || (c && (c.trader || (c.stats && c.stats.mainTrader))) || "",
    segment: row.segment || dayRow.segment || (c && (c.segment || c.arch)) || "",
    moneda: row.moneda || dayRow.moneda || (c && (c.main_moneda || c.pair)) || "USD/PEN",
    canal: row.canal || dayRow.canal || "",
    medianSpread,
    amountUsd,
    avgTicket: row.avgTicket ?? dayRow.avgTicket ?? (c && c.stats ? c.stats.avgTicketUSD : null),
    totalVolumeUSD: row.totalVolumeUSD ?? dayRow.totalVolumeUSD ?? (c && c.stats ? c.stats.totalVolumeUSD : null),
    opsHist: row.opsHist ?? dayRow.opsHist ?? (c && c.stats ? c.stats.totalTransactions : null),
    quotesHist: row.quotesHist ?? dayRow.quotesHist ?? (c && Array.isArray(c.quotes) ? c.quotes.length : null),
    lastOp: row.lastOp ?? dayRow.lastOp ?? (c && c.activity ? c.activity.lastOp : null),
    lastQuote: row.lastQuote ?? dayRow.lastQuote ?? (c && Array.isArray(c.quotes) && c.quotes.length ? c.quotes[0].date : null),
    monthsSinceLast: row.monthsSinceLast ?? dayRow.monthsSinceLast ?? (c && c.activity ? c.activity.monthsSinceLast : null),
    riskFlag: !!(row.riskFlag || dayRow.riskFlag || (c && c.activity && c.activity.risk)),
    signal: row.signal || dayRow.signal || "debil",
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
  if (id === "product") return calSafe(row.product);
  if (id === "direction") return calSafe(row.direction);
  if (id === "moneda") return calSafe(row.moneda);
  if (id === "amountUsd") return row.amountUsd != null ? fmt.usd(row.amountUsd) : "Sin datos";
  if (id === "spread") return row.medianSpread != null ? Number(row.medianSpread).toFixed(1) + " bps" : "Sin datos";
  if (id === "rof") return row.rofEsperado != null ? "S/ " + Math.round(row.rofEsperado).toLocaleString() : "Sin datos";
  if (id === "probability") return pct + "%";
  if (id === "weeklyProb") return pct + "%";
  if (id === "hour") return row.peakHour != null ? String(row.peakHour).padStart(2, "0") + ":00" : "Sin datos";
  if (id === "canal") return calSafe(row.canal);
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
      // Filas agregadas (vista Dia / detalle Mes): pasan si el cliente tiene senal
      // ESE dia de la semana en su dayMap, no segun un dia representativo arbitrario.
      if (row.dayMap) {
        if (!Object.keys(row.dayMap).some(iso => calDate(iso).getDay() === wd)) return false;
      } else if (calDate(row.date).getDay() !== wd) return false;
    }
    if (filters.risk === "risk" && !row.riskFlag) return false;
    if (filters.risk === "none" && row.riskFlag) return false;
    if (filters.recurrence === "high" && !(Number(row.ops30d || 0) >= 4 || row.signal === "fuerte")) return false;
    if (filters.recurrence === "stable" && !(Number(row.avgGapDays || 999) <= 35 || row.signal === "media")) return false;
    if (filters.recurrence === "weak" && row.signal !== "debil") return false;
    if (!calPassRange(row.amountUsd, filters.volumeMin, filters.volumeMax)) return false;
    if (!calPassRange(row.medianSpread, filters.spreadMin, filters.spreadMax)) return false;
    if (!calPassRange(row.rofEsperado, filters.rofMin, filters.rofMax)) return false;
    if (!calPassRange((row.probability || 0) * 100, filters.probMin, filters.probMax)) return false;
    if (!calPassRange(row.monthsSinceLast, filters.lastOpMin, filters.lastOpMax)) return false;
    if (!calPassRange(row.opsHist, filters.opsHistMin, filters.opsHistMax)) return false;
    if (!calPassRange(row.quotesHist, filters.quotesHistMin, filters.quotesHistMax)) return false;
    return true;
  });
}

function calSortValue(row, key) {
  if (key === "prob" || key === "probability" || key === "weekProb") {
    return Number(row.probability ?? row.weeklyProb ?? 0);
  }
  if (key === "rof") return Number(row.rofEsperado || 0);
  if (key === "volume" || key === "amountUsd") return Number(row.amountUsd || 0);
  if (key === "spread") return Number(row.medianSpread || 0);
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
    volumeMin: "Volumen min",
    volumeMax: "Volumen max",
    spreadMin: "Spread min",
    spreadMax: "Spread max",
    rofMin: "ROF min",
    rofMax: "ROF max",
    probMin: "Prob. min",
    probMax: "Prob. max",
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
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Spread esperado</span>{range("spreadMin", "spreadMax", "Min bps", "Max bps")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>ROF esperado</span>{range("rofMin", "rofMax", "Min S/", "Max S/")}</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}><span style={label}>Probabilidad</span>{range("probMin", "probMax", "Min %", "Max %")}</div>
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
  const cols = CAL_COLUMNS[view].filter(c => c.id !== "actions");
  const active = new Set(visibleColumns[view] || cols.map(c => c.id));
  const toggle = (id) => {
    const next = new Set(active);
    if (next.has(id)) next.delete(id); else next.add(id);
    if (!next.size) next.add(cols[0].id);
    setVisibleColumns(prev => ({ ...prev, [view]: [...next] }));
  };
  return (
    <details style={{ position: "relative" }}>
      <summary style={{ listStyle: "none", cursor: "pointer", height: 36, padding: "0 11px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", display: "flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 800, color: "var(--ink-2)" }}>
        <Icon name="filter" size={14} strokeWidth={2} />Columnas
      </summary>
      <div className="card" style={{ position: "absolute", right: 0, top: 42, zIndex: 20, width: 240, padding: 10, boxShadow: "var(--sh-2)", display: "flex", flexDirection: "column", gap: 6 }}>
        {cols.map(c => (
          <label key={c.id} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, fontWeight: 650, color: "var(--ink-2)" }}>
            <input type="checkbox" checked={active.has(c.id)} onChange={() => toggle(c.id)} />
            {c.label}
          </label>
        ))}
      </div>
    </details>
  );
}

function CalendarDayTable({ rows, columns, schema = "day", weekIsos, fmt, navigate, sort, sortDir, onSort }) {
  const visible = CAL_COLUMNS[schema].filter(c => columns.includes(c.id) || c.id === "weekProb");
  const sortable = new Set(["date", "weekday", "name", "cu", "ejecutivo", "product", "direction", "moneda", "amountUsd", "spread", "rof", "probability", "weekProb"]);
  const activeKey = sort === "prob" ? (schema === "week" ? "probability" : "weekProb") : sort === "volume" ? "amountUsd" : sort;
  return (
    <div className="card" style={{ padding: 0, overflow: "hidden" }}>
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", minWidth: 1120, borderCollapse: "collapse" }}>
          <thead>
            <tr style={{ background: "var(--surface-2)" }}>
              {visible.map(c => {
                const canSort = sortable.has(c.id);
                const active = activeKey === c.id;
                return (
                  <th key={c.id} aria-sort={active ? (sortDir === "asc" ? "ascending" : "descending") : "none"}
                    style={{ textAlign: c.id === "weekProb" ? "center" : "left", padding: 0, fontSize: 10.5, color: active ? "var(--green-700)" : "var(--muted)", textTransform: "uppercase", letterSpacing: "0.04em", borderBottom: "1px solid var(--line)" }}>
                    <button type="button" disabled={!canSort} onClick={() => canSort && onSort(c.id)}
                      title={canSort ? "Ordenar por " + c.label : ""}
                      style={{ width: "100%", padding: "11px 12px", display: "inline-flex", alignItems: "center", justifyContent: c.id === "weekProb" ? "center" : "flex-start", gap: 5, color: "inherit", background: "transparent", border: 0, font: "inherit", fontWeight: active ? 900 : 800, textTransform: "inherit", letterSpacing: "inherit", cursor: canSort ? "pointer" : "default" }}>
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
              <tr key={r.cu} onClick={() => navigate("clients", { cu: r.cu })} title={"Abrir perfil de " + (r.name || r.cu)}
                style={{ borderBottom: "1px solid var(--line-2)", cursor: "pointer" }}
                onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"}
                onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                {visible.map(c => c.id === "weekProb" ? (
                  <td key={c.id} style={{ padding: "8px 12px", whiteSpace: "nowrap" }}>
                    <WeekProbSquares weekIsos={weekIsos} dayMap={r.dayMap} />
                  </td>
                ) : (
                  <td key={c.id} style={{ padding: "10px 12px", fontSize: 12.5, color: "var(--ink)", maxWidth: 190, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={calField(r, c.id, fmt)}>
                    {c.id === "direction" ? <DirectionPill direction={r.direction} />
                      : c.id === "name" ? <span style={{ fontWeight: 800 }}>{calField(r, c.id, fmt)}</span>
                      : calField(r, c.id, fmt)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length && <div style={{ padding: 28, textAlign: "center", color: "var(--muted)", fontSize: 13 }}>Sin clientes para la fecha y filtros seleccionados.</div>}
    </div>
  );
}

/* Columna de probabilidad: 5 cuadrados Lun–Vie coloreados por P(opera ese dia)
   con tooltip del % exacto. Semaforo 70/40 (verde/amarillo/gris). */
function WeekProbSquares({ weekIsos, dayMap }) {
  const labels = ["L", "M", "M", "J", "V"];
  const full = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes"];
  const vals = (weekIsos || []).slice(0, 5).map(iso => {
    const dr = dayMap && dayMap[iso];
    return dr ? (dr.probability || 0) : null;
  }).filter(v => v != null);
  const peak = vals.length ? Math.max.apply(null, vals) : null;
  return (
    <div style={{ display: "inline-flex", gap: 4 }}>
      {(weekIsos || []).slice(0, 5).map((iso, i) => {
        const dr = dayMap && dayMap[iso];
        const pct = dr ? Math.round((dr.probability || 0) * 100) : null;
        const has = pct != null;
        const isPeak = has && peak != null && Math.abs((dr.probability || 0) - peak) < 0.00001;
        const bg = !has ? "var(--surface-3)" : pct >= 70 ? "var(--green-soft)" : pct >= 40 ? "var(--gold-soft)" : "var(--surface-3)";
        const fg = !has ? "var(--muted-2)" : pct >= 70 ? "var(--green-700)" : pct >= 40 ? "var(--gold-600)" : "var(--muted)";
        return (
          <div key={iso || i} title={full[i] + ": " + (has ? pct + "%" + (isPeak ? " · pico" : "") : "sin senal")}
            style={{ width: 36, height: 34, borderRadius: 7, background: bg, color: fg, border: isPeak ? "1.6px solid var(--ink)" : "1px solid var(--line-2)", boxShadow: isPeak ? "0 0 0 2px color-mix(in srgb, var(--gold-600) 16%, transparent)" : "none", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", lineHeight: 1.05 }}>
            <span style={{ fontSize: 8, fontWeight: 800, opacity: 0.75 }}>{labels[i]}</span>
            <span className="mono" style={{ fontSize: 10.5, fontWeight: 900 }}>{has ? pct : "–"}</span>
          </div>
        );
      })}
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
  const grouped = {};
  (rows || []).forEach(r => { (grouped[r.cu] = grouped[r.cu] || []).push(r); });
  const picked = [];
  Object.values(grouped).forEach(list => {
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

/* Agrupa las filas por-dia en una fila por cliente con dayMap[iso] -> fila del
   dia, y agrega probability (pico de la semana) + weeklyProb (promedio). Es la
   base de la columna de 5 cuadrados en las vistas Dia y detalle de Mes. */
function buildSquareRows(calRows, weekIsos) {
  const byCu = {};
  (calRows || []).forEach(r => {
    const rec = byCu[r.cu] || { dayMap: {}, _maxP: -1 };
    rec.dayMap[r.date] = r;
    if ((r.probability || 0) > rec._maxP) {
      const dayMap = rec.dayMap;
      Object.assign(rec, r, { dayMap, _maxP: r.probability || 0 });
    }
    byCu[r.cu] = rec;
  });
  return Object.values(byCu).map(rec => {
    const probs = (weekIsos || []).map(iso => (rec.dayMap[iso] && rec.dayMap[iso].probability) || 0);
    const peak = probs.length ? Math.max.apply(null, probs) : 0;
    const weekly = probs.length ? probs.reduce((s, p) => s + p, 0) / probs.length : 0;
    const { _maxP, ...rest } = rec;
    return { ...rest, probability: peak, weeklyProb: weekly };
  });
}

function CalendarWeekAgenda({ rows, weekIsos, expandedDays, setExpandedDays, fmt, navigate }) {
  const byDay = {};
  weekIsos.forEach(iso => { byDay[iso] = []; });
  rows.forEach(r => {
    if (!byDay[r.date]) byDay[r.date] = [];
    byDay[r.date].push(r);
  });
  const maxVisible = 5;
  const toggleDay = (iso) => setExpandedDays(prev => ({ ...prev, [iso]: !prev[iso] }));
  const weekVol = rows.reduce((s, r) => s + (Number(r.amountUsd) || 0), 0);
  const weekRof = rows.reduce((s, r) => s + (Number(r.rofEsperado) || 0), 0);

  return (
    <div className="card" style={{ padding: 0, overflow: "hidden" }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,minmax(190px,1fr))", borderBottom: "1px solid var(--line)", background: "var(--surface-2)" }}>
        {weekIsos.map((iso, i) => {
          const dayRows = byDay[iso] || [];
          const vol = dayRows.reduce((s, r) => s + (Number(r.amountUsd) || 0), 0);
          const rof = dayRows.reduce((s, r) => s + (Number(r.rofEsperado) || 0), 0);
          return (
            <div key={iso} style={{ padding: "10px 12px", borderRight: i < 4 ? "1px solid var(--line)" : "none" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                <div>
                  <div className="mono" style={{ fontSize: 17, fontWeight: 900, color: "var(--green-700)", lineHeight: 1 }}>{iso.slice(8, 10)}</div>
                  <div style={{ fontSize: 11.5, fontWeight: 800, color: "var(--ink-2)", marginTop: 2 }}>{CAL_WEEK_DAYS[i].full}</div>
                </div>
                <span className="pill mono" style={{ background: dayRows.length ? "var(--gold-soft)" : "var(--surface-3)", color: dayRows.length ? "var(--gold-600)" : "var(--muted)", fontSize: 10.5, padding: "2px 7px", fontWeight: 900 }}>{dayRows.length}</span>
              </div>
              <div style={{ display: "flex", gap: 8, marginTop: 7, fontSize: 10.5, color: "var(--muted)" }}>
                <span>{fmt.usd(vol)}</span>
                <span style={{ color: "var(--green-700)", fontWeight: 800 }}>S/ {Math.round(rof).toLocaleString()}</span>
              </div>
            </div>
          );
        })}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,minmax(190px,1fr))", minHeight: 520 }}>
        {weekIsos.map((iso, i) => {
          const dayRows = byDay[iso] || [];
          const visible = expandedDays[iso] ? dayRows : dayRows.slice(0, maxVisible);
          return (
            <div key={iso} style={{ borderRight: i < 4 ? "1px solid var(--line)" : "none", padding: 8, minWidth: 0 }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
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
                    </div>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 5, fontSize: 10.5 }}>
                      <span className="mono" style={{ color: "var(--ink-2)", fontWeight: 800 }}>{calField(r, "amountUsd", fmt)}</span>
                      <span className="mono" style={{ color: "var(--muted)" }}>{calField(r, "spread", fmt)}</span>
                      <span className="mono" style={{ color: "var(--green-700)", fontWeight: 900 }}>{calField(r, "rof", fmt)}</span>
                      <span style={{ color: "var(--muted)" }}>{r.ejecutivo || "Sin ejecutivo"}</span>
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
        <span>{rows.length} predicciones en la semana seleccionada.</span>
        <span>Volumen {fmt.usd(weekVol)} · ROF S/ {Math.round(weekRof).toLocaleString()}</span>
      </div>
    </div>
  );
}

function CalendarMonthGrid({ anchor, rows, selectedDay, setSelectedDay, fmt }) {
  const a = calDate(anchor);
  const year = a.getFullYear(), month = a.getMonth();
  const first = new Date(year, month, 1);
  const start = new Date(first);
  start.setDate(first.getDate() - ((first.getDay() + 6) % 7));
  const last = new Date(year, month + 1, 0);
  const byDay = {};
  rows.forEach(r => { (byDay[r.date] = byDay[r.date] || []).push(r); });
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
              const rof = dayRows.reduce((s, r) => s + (Number(r.rofEsperado) || 0), 0);
              const active = selectedDay === iso;
              return (
                <button key={iso} onClick={() => inMonth && setSelectedDay(iso)} className="card" style={{ minHeight: 106, padding: 8, textAlign: "left", boxShadow: "none", border: active ? "1.5px solid var(--green)" : "1px solid var(--line)", background: inMonth ? "var(--surface)" : "var(--surface-2)", opacity: inMonth ? 1 : 0.45, cursor: inMonth ? "pointer" : "default" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                    <span style={{ fontSize: 12, fontWeight: 900, color: active ? "var(--green-700)" : "var(--ink-2)" }}>{d.getDate()}</span>
                    {dayRows.length > 0 && <span className="pill mono" style={{ fontSize: 9.5, padding: "1px 6px", background: "var(--gold-soft)", color: "var(--gold-600)" }}>{dayRows.length}</span>}
                  </div>
                  {inMonth && dayRows.length > 0 ? (
                    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                      <span style={{ fontSize: 10.5, color: "var(--muted)" }}>{fmt.usd(vol)}</span>
                      <span style={{ fontSize: 10.5, color: "var(--green-700)", fontWeight: 800 }}>S/ {Math.round(rof).toLocaleString()}</span>
                      <span style={{ fontSize: 10.5, color: "var(--muted-2)" }}>{dayRows.slice(0, 2).map(r => r.name).join(", ")}{dayRows.length > 2 ? " +" + (dayRows.length - 2) : ""}</span>
                    </div>
                  ) : inMonth ? <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Sin señal</span> : null}
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

const CAL_EXPORT_DAY_NAMES = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes"];

// Tipo de cada columna, para que el Excel pinte el semáforo de probabilidad y
// los colores de Compra/Venta igual que en pantalla.
function calColType(id) {
  if (id === "probability" || id === "weeklyProb" || id === "weekProb") return "prob";
  if (id === "direction") return "direction";
  return "text";
}

function buildCalendarExport({ view, rows, weekIsos, visibleColumns, fmt, savedViewName }) {
  if (view === "week") {
    const cols = CAL_COLUMNS.week.filter(c => visibleColumns.week.includes(c.id));
    const source = [...rows].sort((a, b) => String(a.date).localeCompare(String(b.date)) || (b.probability || 0) - (a.probability || 0));
    return {
      view,
      savedViewName,
      headers: cols.map(c => c.label),
      cellTypes: cols.map(c => calColType(c.id)),
      rows: source.map(r => cols.map(c => calField(r, c.id, fmt))),
    };
  }
  // Dia y detalle de Mes: expandir la columna de cuadrados a 5 columnas (Lun–Vie)
  // con el % de cada dia, para que el Excel refleje exactamente lo visible.
  const cols = CAL_COLUMNS[view].filter(c => visibleColumns[view].includes(c.id) || c.id === "weekProb");
  const isos = (weekIsos || []).slice(0, 5);
  const headers = [];
  const cellTypes = [];
  cols.forEach(c => {
    if (c.id === "weekProb") CAL_EXPORT_DAY_NAMES.forEach(d => { headers.push("Prob " + d); cellTypes.push("prob"); });
    else { headers.push(c.label); cellTypes.push(calColType(c.id)); }
  });
  const rowsOut = (rows || []).map(r => {
    const out = [];
    cols.forEach(c => {
      if (c.id === "weekProb") {
        isos.forEach(iso => {
          const dr = r.dayMap && r.dayMap[iso];
          out.push(dr ? Math.round((dr.probability || 0) * 100) + "%" : "-");
        });
      } else out.push(calField(r, c.id, fmt));
    });
    return out;
  });
  return { view, savedViewName, headers, cellTypes, rows: rowsOut };
}

function CalendarView({ navigate, viewParams }) {
  const { fmt } = window.KYO;
  const initialView = ["day", "week", "month"].includes(viewParams && viewParams.view) ? viewParams.view : "day";
  let pendingQuery = "";
  try { pendingQuery = sessionStorage.getItem("kyo_calendar_pending_query") || ""; sessionStorage.removeItem("kyo_calendar_pending_query"); } catch (e) {}
  const initialFilters = { ...CAL_DEFAULT_FILTERS, query: pendingQuery };
  const [view, setView] = useStateCal(initialView);
  const [anchor, setAnchor] = useStateCal(viewParams && viewParams.date ? String(viewParams.date).slice(0, 10) : calToday());
  const [filters, setFilters] = useStateCal(initialFilters);
  const [sort, setSort] = useStateCal("prob");
  const [sortDir, setSortDir] = useStateCal("desc");
  const [dayData, setDayData] = useStateCal(null);
  const [calendarData, setCalendarData] = useStateCal(null);
  const [loading, setLoading] = useStateCal(true);
  const [error, setError] = useStateCal("");
  const [showMore, setShowMore] = useStateCal(false);
  const [savedViews, setSavedViews] = useStateCal(() => window.KYO.getSavedCalendarViews ? window.KYO.getSavedCalendarViews() : []);
  const [activeSaved, setActiveSaved] = useStateCal("");
  const [visibleColumns, setVisibleColumns] = useStateCal(calDefaultVisibleColumns);
  const [selectedDay, setSelectedDay] = useStateCal(anchor);
  const [expandedDays, setExpandedDays] = useStateCal({});
  const [notice, setNotice] = useStateCal("");
  const [version, setVersion] = useStateCal(0);
  const [showAllDates, setShowAllDates] = useStateCal(false);

  useEffectCal(() => {
    const nextView = ["day", "week", "month"].includes(viewParams?.view) ? viewParams.view : "day";
    const nextAnchor = /^\d{4}-\d{2}-\d{2}$/.test(String(viewParams?.date || "")) ? String(viewParams.date) : calToday();
    setView(nextView);
    setAnchor(nextAnchor);
    if (nextView === "month") setSelectedDay(nextAnchor);
  }, [viewParams?.view, viewParams?.date]);

  useEffectCal(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    const calView = view === "month" ? "month" : "week";
    Promise.all([
      window.KYO.loadFeatured("day").catch(e => ({ ok: false, error: e.message })),
      window.KYO.loadFeaturedCalendar(calView, anchor).catch(e => ({ ok: false, error: e.message })),
    ]).then(([d, c]) => {
      if (cancelled) return;
      setDayData(d);
      setCalendarData(c);
      if (c && c.error) setError(c.error);
      else if (c && c.demo && view !== "day") setError("El calendario predictivo requiere un libro cargado (Excel).");
      else if (c && c.status === "no_data" && view !== "day") setError("Sin datos cargados para el calendario predictivo.");
    }).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [view, anchor]);

  useEffectCal(() => {
    const onUser = () => setVersion(v => v + 1);
    window.addEventListener("kyo:user-updated", onUser);
    window.addEventListener("kyo:data-updated", onUser);
    return () => {
      window.removeEventListener("kyo:user-updated", onUser);
      window.removeEventListener("kyo:data-updated", onUser);
    };
  }, []);

  useEffectCal(() => { setSelectedDay(anchor); setExpandedDays({}); }, [anchor, view]);

  const dayRowsByCu = useMemoCal(() => {
    const out = {};
    (window.KYO.getVisibleFeatured(dayData) || []).forEach(r => { out[r.cu] = r; });
    return out;
  }, [dayData, version]);

  const calendarRows = useMemoCal(() => {
    const days = window.KYO.getVisibleFeaturedCalendar(calendarData);
    const rows = [];
    Object.entries(days || {}).forEach(([iso, list]) => (list || []).forEach(r => rows.push(calNormalizeRow(r, iso, dayRowsByCu))));
    return rows;
  }, [calendarData, dayRowsByCu, version]);

  const fallbackDayRows = useMemoCal(() =>
    (window.KYO.getVisibleFeatured(dayData) || []).map(r => calNormalizeRow(r, anchor, dayRowsByCu))
  , [dayData, anchor, dayRowsByCu, version]);

  const weekIsos = useMemoCal(() => calWeekIsos(anchor), [anchor]);
  const monthWeekIsos = useMemoCal(() => calWeekIsos(selectedDay || anchor), [selectedDay, anchor]);

  // Vista Dia: una fila por cliente con dayMap de la semana del ancla (cuadrados L–V).
  const dayBase = useMemoCal(() => {
    const hasCalendar = calendarData && calendarData.ok && !calendarData.demo;
    if (!hasCalendar) return buildSquareRows(fallbackDayRows, [anchor]);
    const set = new Set(weekIsos);
    return buildSquareRows(calendarRows.filter(r => set.has(r.date)), weekIsos);
  }, [calendarData, calendarRows, fallbackDayRows, weekIsos, anchor]);

  // Vista Semana (agenda) y Mes (rejilla): filas por-dia del rango.
  const weekBase = useMemoCal(() => {
    const set = new Set(weekIsos);
    const rows = calendarRows.filter(r => set.has(r.date));
    return showAllDates ? rows : calDedupeClientDates(rows);
  }, [calendarRows, weekIsos, showAllDates]);

  const monthBase = useMemoCal(() => {
    const set = new Set(calMonthIsos(anchor));
    const rows = calendarRows.filter(r => set.has(r.date));
    return showAllDates ? rows : calDedupeClientDates(rows);
  }, [calendarRows, anchor, showAllDates]);

  // Detalle de Mes (bajo la rejilla): igual que Dia, para la semana del dia elegido,
  // limitado a los clientes con senal ese dia.
  const monthDetailBase = useMemoCal(() => {
    if (!selectedDay) return [];
    const set = new Set(monthWeekIsos);
    const built = buildSquareRows(calendarRows.filter(r => set.has(r.date)), monthWeekIsos);
    const onDay = new Set(monthBase.filter(r => r.date === selectedDay).map(r => r.cu));
    return built.filter(r => onDay.has(r.cu));
  }, [calendarRows, monthBase, selectedDay, monthWeekIsos]);

  const dayRows = useMemoCal(() => calSortRows(applyCalendarFilters(dayBase, filters), sort, sortDir), [dayBase, filters, sort, sortDir]);
  const weekAgendaRows = useMemoCal(() => calSortRows(applyCalendarFilters(weekBase, filters), sort, sortDir), [weekBase, filters, sort, sortDir]);
  const monthGridRows = useMemoCal(() => calSortRows(applyCalendarFilters(monthBase, filters), sort, sortDir), [monthBase, filters, sort, sortDir]);
  const monthDetailRows = useMemoCal(() => calSortRows(applyCalendarFilters(monthDetailBase, filters), sort, sortDir), [monthDetailBase, filters, sort, sortDir]);
  const currentRows = view === "day" ? dayRows : view === "week" ? weekAgendaRows : monthGridRows;
  const optionBase = view === "day" ? dayBase : view === "week" ? weekBase : monthBase;
  const options = useMemoCal(() => calFilterOptions(optionBase), [optionBase]);
  const chips = useMemoCal(() => calFilterChips(filters), [filters]);

  const setFilter = (key, value) => setFilters(prev => ({ ...prev, [key]: value }));
  const clearFilter = (key) => setFilters(prev => ({ ...prev, [key]: CAL_DEFAULT_FILTERS[key] }));
  const clearFilters = () => setFilters({ ...CAL_DEFAULT_FILTERS });
  const chooseSort = (key) => {
    setSort(key);
    setSortDir(["name", "cu", "ejecutivo", "product", "direction", "moneda", "date", "weekday"].includes(key) ? "asc" : "desc");
  };
  const sortFromColumn = (column) => {
    const key = column === "weekProb" || column === "probability"
      ? "prob"
      : column === "amountUsd" ? "volume" : column;
    if (sort === key) {
      setSortDir(current => current === "desc" ? "asc" : "desc");
    } else {
      chooseSort(key);
    }
  };

  const shift = (amount) => {
    const d = calDate(anchor);
    if (view === "month") d.setMonth(d.getMonth() + amount, 1);
    else d.setDate(d.getDate() + amount * (view === "week" ? 7 : 1));
    navigate("calendar", { view, date: calIso(d) });
  };

  const changeRoute = (nextView, nextDate) => navigate("calendar", { view: nextView, date: nextDate });

  const title = useMemoCal(() => {
    if (view === "day") return fmt.date(anchor);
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
    });
    setSavedViews(rows);
    setActiveSaved(name);
    setNotice("Vista guardada.");
  };

  const loadSaved = (name) => {
    const v = savedViews.find(x => x.name === name);
    setActiveSaved(name || "");
    if (!v) return;
    changeRoute(v.view || "day", v.anchor || calToday());
    setFilters({ ...CAL_DEFAULT_FILTERS, ...(v.filters || {}) });
    setSort(v.sort || "prob");
    setSortDir(v.sortDir === "asc" ? "asc" : "desc");
    setShowAllDates(!!v.showAllDates);
    const def = calDefaultVisibleColumns();
    const vc = v.visibleColumns || {};
    setVisibleColumns({
      day: Array.isArray(vc.day) ? vc.day : def.day,
      week: Array.isArray(vc.week) ? vc.week : def.week,
      month: Array.isArray(vc.month) ? vc.month : def.month,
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
    const base = view === "day"
      ? buildCalendarExport({ view: "day", rows: dayRows, weekIsos, visibleColumns, fmt, savedViewName: activeSaved })
      : view === "week"
        ? buildCalendarExport({ view: "week", rows: weekAgendaRows, weekIsos, visibleColumns, fmt, savedViewName: activeSaved })
        : buildCalendarExport({ view: "month", rows: monthDetailRows, weekIsos: monthWeekIsos, visibleColumns, fmt, savedViewName: activeSaved });
    // Metadatos de la vista para que el Excel documente qué se está viendo:
    // título (rango de fechas), filtros activos y KPIs — igual que en pantalla.
    const viewLabel = { day: "Día", week: "Semana", month: "Mes" }[view] || view;
    const payload = {
      ...base,
      title: "Calendario · " + viewLabel + " · " + title,
      filters: chips.map(ch => ch.label),
      kpis: [
        ["Clientes visibles", String(kpis.count)],
        ["Volumen esperado", fmt.usd(kpis.vol)],
        ["ROF esperado", "S/ " + Math.round(kpis.rof).toLocaleString()],
        ["Prob. promedio", Math.round(kpis.prob * 100) + "%"],
      ],
    };
    const filename = await window.KYO.exportCalendar(payload);
    setNotice("Excel exportado: " + filename);
  };

  const kpis = useMemoCal(() => {
    const rows = currentRows;
    const count = rows.length;
    const vol = rows.reduce((s, r) => s + (Number(r.amountUsd) || 0), 0);
    const rof = rows.reduce((s, r) => s + (Number(r.rofEsperado) || 0), 0);
    const prob = rows.length ? rows.reduce((s, r) => s + (Number(r.probability) || Number(r.weeklyProb) || 0), 0) / rows.length : 0;
    return { count, vol, rof, prob };
  }, [view, dayRows, weekAgendaRows, monthGridRows]);

  const segBtn = (on) => ({ height: 36, padding: "0 13px", borderRadius: 9, border: "1px solid " + (on ? "var(--green)" : "var(--line)"), background: on ? "var(--green)" : "var(--surface)", color: on ? "#fff" : "var(--ink-2)", fontSize: 12.5, fontWeight: 900 });
  const navBtn = { height: 36, padding: "0 11px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", color: "var(--ink-2)", display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 800 };

  return (
    <div className="fade-up" style={{ maxWidth: 1320, margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 16, flexWrap: "wrap", marginBottom: 14 }}>
        <div>
          <div className="eyebrow">Pricing Intelligence</div>
          <h1 style={{ margin: "5px 0 4px", fontSize: 29, fontWeight: 900, letterSpacing: "-0.02em", display: "flex", alignItems: "center", gap: 10 }}>
            Calendario
            {dayData && <span className="pill" style={{ fontSize: 11, padding: "4px 9px", background: "var(--gold-soft)", color: "var(--gold-600)" }}>{dayData.modelTrained ? "LogReg + Gradient Boosting" : "Heuristico"}</span>}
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
          <button onClick={() => exportPayload()} style={{ ...navBtn, background: "var(--green)", color: "#fff", border: "1px solid var(--green)" }}><Icon name="download" size={14} strokeWidth={2.2} />Exportar Excel</button>
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
        <div style={{ display: "flex", gap: 6 }}>
          {[["day", "Dia"], ["week", "Semana"], ["month", "Mes"]].map(([k, label]) => <button key={k} onClick={() => changeRoute(k, anchor)} style={segBtn(view === k)}>{label}</button>)}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
          <label style={{ height: 36, padding: "0 11px", borderRadius: 9, border: "1px solid " + (showAllDates ? "var(--blue)" : "var(--line)"), background: showAllDates ? "var(--blue-tint)" : "var(--surface)", color: showAllDates ? "var(--blue)" : "var(--ink-2)", display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 800, cursor: "pointer", userSelect: "none" }}>
            <input type="checkbox" checked={showAllDates} onChange={e => setShowAllDates(e.target.checked)} style={{ accentColor: "var(--green)" }} />
            Mostrar todas las fechas
          </label>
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

      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 10, marginBottom: 12 }}>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="Clientes visibles" value={kpis.count.toLocaleString()} sub={view === "week" ? "filas semanales" : "predicciones"} /></div>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="Volumen esperado" value={fmt.usd(kpis.vol)} sub="filtrado" /></div>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="ROF esperado" value={"S/ " + Math.round(kpis.rof).toLocaleString()} sub="estimado" /></div>
        <div className="card" style={{ padding: 13, boxShadow: "none" }}><Stat label="Prob. promedio" value={Math.round(kpis.prob * 100) + "%"} sub={view === "week" ? "semanal" : "vista actual"} /></div>
      </div>

      <CalendarFilterPanel filters={filters} setFilter={setFilter} resetFilters={clearFilters} options={options} showMore={showMore} setShowMore={setShowMore} />
      <CalendarChips chips={chips} remove={clearFilter} clear={clearFilters} />

      {notice && <div style={{ marginBottom: 12, padding: "9px 12px", borderRadius: 9, background: "var(--green-soft)", color: "var(--green-700)", fontSize: 12.5, fontWeight: 800, display: "flex", justifyContent: "space-between", alignItems: "center" }}>{notice}<button onClick={() => setNotice("")} title="Cerrar"><Icon name="x" size={13} strokeWidth={2.2} /></button></div>}
      {error && <div style={{ marginBottom: 12, padding: "11px 14px", borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13, fontWeight: 700 }}>{error}</div>}
      {loading && <div style={{ padding: 18, fontSize: 13, color: "var(--muted)" }}>Calculando calendario...</div>}

      {!loading && view === "day" && (
        <CalendarDayTable rows={dayRows} weekIsos={weekIsos} columns={visibleColumns.day} fmt={fmt} navigate={navigate} sort={sort} sortDir={sortDir} onSort={sortFromColumn} />
      )}
      {!loading && view === "week" && (
        <CalendarWeekAgenda rows={weekAgendaRows} weekIsos={weekIsos} expandedDays={expandedDays} setExpandedDays={setExpandedDays} fmt={fmt} navigate={navigate} />
      )}
      {!loading && view === "month" && (
        <>
          <CalendarMonthGrid anchor={anchor} rows={monthGridRows} selectedDay={selectedDay} setSelectedDay={iso => changeRoute("month", iso)} fmt={fmt} />
          <div style={{ marginTop: 12 }}>
            <CalendarDayTable rows={monthDetailRows} weekIsos={monthWeekIsos} columns={visibleColumns.month} schema="month" fmt={fmt} navigate={navigate} sort={sort} sortDir={sortDir} onSort={sortFromColumn} />
          </div>
        </>
      )}
    </div>
  );
}

Object.assign(window, { CalendarView });
