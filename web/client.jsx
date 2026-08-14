// client.jsx — Clients roster + Client Intelligence profile + Notes + Rejected Quotes
const { useState: useStateCl, useMemo: useMemoCl, useCallback: useCbCl, useEffect: useEffectCl } = React;
const KF = () => window.KYO.fmt;

/* ---- archetype color ---- */
function archTone(arch) {
  return {
    sensible: "var(--reject)", relacional: "var(--green-700)", sofisticado: "var(--blue)",
    urgente: "var(--gold-600)", negociador: "#6B5BD2", oportunista: "#0E7C86",
  }[arch] || "var(--muted)";
}
function ArchChip({ arch, info, size }) {
  const t = archTone(arch);
  return (
    <span className="pill" style={{ background: "color-mix(in srgb," + t + " 11%, #fff)", color: t, fontSize: size === "lg" ? 13 : 12, padding: size === "lg" ? "5px 12px" : "4px 10px", border: "1px solid color-mix(in srgb," + t + " 22%, #fff)" }}>
      <span style={{ width: 6, height: 6, borderRadius: 99, background: t }} />{info.label}
    </span>
  );
}

/* =========================== ROSTER =========================== */

/* Barra de actividad mensual (12M): barra variable por mes con sigla ES. */
function ActivityHeatmap({ activity, maxH = 20, size = 13 }) {
  const monthly = activity?.monthly || [];
  if (!monthly.length) return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Sin datos</span>;
  const maxOps = Math.max(...monthly.map(m => m.ops), 1);
  const fmt = window.KYO.fmt;
  return (
    <div style={{ display: "flex", gap: 2, alignItems: "flex-end" }} title={"Meses activos: " + (activity.activeMonths12m || 0) + "/12"}>
      {monthly.map((m, i) => {
        const isLast = i === monthly.length - 1;
        const barH = m.active ? Math.max(7, Math.round((m.ops / maxOps) * maxH)) : 3;
        const col = m.active ? (m.ops >= 5 ? "var(--green-700)" : m.ops >= 2 ? "var(--green)" : "#7DD9AA") : "var(--surface-3)";
        return (
          <div key={m.month} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 2 }}
            title={`${m.label} ${m.month.slice(0, 4)}${m.active ? ` · ${m.ops} ops · ${fmt.usd(m.volumeUsd)}` : " · sin operaciones"}`}>
            <div style={{
              width: size, height: barH, borderRadius: "3px 3px 1px 1px", background: col,
              outline: isLast ? "1.5px solid var(--ink-2)" : "none", outlineOffset: 1,
            }} />
            <span style={{ fontSize: 7, color: m.active ? "var(--green-700)" : "var(--muted-2)", fontWeight: m.active ? 700 : 400, lineHeight: 1, letterSpacing: -0.3 }}>
              {m.label}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/* Celda de spreads: track visual min–avg–max con valores destacados. */
function SpreadRangeCell({ activity }) {
  if (!activity || activity.spreadAvg?.bps == null) return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>;
  const Box = ({ label, value, color }) => (
    <div style={{ minWidth: 0, padding: "5px 6px", borderRadius: 7, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
      <div style={{ fontSize: 8.5, color: "var(--muted)", fontWeight: 800, textTransform: "uppercase", lineHeight: 1 }}>{label}</div>
      <div className="mono" style={{ marginTop: 2, fontSize: 11.5, fontWeight: 900, color, whiteSpace: "nowrap" }}>{value != null ? value : "—"}</div>
    </div>
  );
  const Row = ({ title, min, avg, max, tint }) => (
    <div style={{ display: "grid", gridTemplateColumns: "38px repeat(3, minmax(42px,1fr))", alignItems: "center", gap: 4, marginBottom: 4 }}>
      <div className="eyebrow" style={{ fontSize: 8.5, color: tint || "var(--muted)" }}>{title}</div>
      <Box label="Min" value={min?.bps} color="var(--green-700)" />
      <Box label="Prom" value={avg?.bps} color="var(--ink)" />
      <Box label="Max" value={max?.bps} color="var(--gold-600)" />
    </div>
  );
  return (
    <div title="Histórico y últimos 3 meses: mínimo, promedio y máximo en bps">
      <Row title="Hist" min={activity.spreadMin} avg={activity.spreadAvg} max={activity.spreadMax} />
      <Row title="3M" min={activity.spreadMin3m} avg={activity.spreadAvg3m} max={activity.spreadMax3m} tint="var(--blue)" />
    </div>
  );
}

function LastQuoteCell({ quote }) {
  const { fmt } = window.KYO;
  if (!quote || quote.spread == null) {
    return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>;
  }
  return (
    <div style={{ lineHeight: 1.35, minWidth: 0 }}>
      <div className="mono" style={{ fontSize: 12.5, fontWeight: 800, color: "var(--ink)" }}>{quote.spread} bps</div>
      <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>{quote.tc ? "TC " + fmt.tc(quote.tc) : "TC —"}</div>
    </div>
  );
}

/* ---- Roster: columnas configurables (orden, visibilidad, export) ---- */
function isBancaEmpresaProfile(profile) {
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
    return normalized === "banca empresa";
  });
}
function isRealEstateProfile(profile) {
  if (window.KYO?.isRealEstateProfile) return window.KYO.isRealEstateProfile(profile);
  const normalized = String(profile ?? window.KYO?.user?.team ?? "").normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").trim().toLowerCase().replace(/[_-]+/g, " ");
  return [
    "real estate", "banca real estate", "banca negocio real estate",
    "inmobiliaria", "banca inmobiliaria", "banca negocio inmobiliaria",
  ].includes(normalized);
}
function realEstateGroupFilterValue(client) {
  const value = String(client?.grupo_economico || "").trim();
  return value && value !== "0" ? value : "__sin_grupo__";
}
function rosterSearchValue(value) {
  return String(value || "").normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").toLowerCase();
}
function rosterClientMatchesSearch(client, query, realEstate = false) {
  const values = [client?.name, client?.cu, client?.sector, client?.ejecutivo];
  if (realEstate) values.push(
    client?.grupoEconomicoDisplay,
    client?.grupo_economico,
    client?.cliente_legal,
  );
  return rosterSearchValue(values.join(" ")).includes(rosterSearchValue(query));
}
function clientForwardOpportunity(client) {
  const opportunity = client && client.forwardOpportunity;
  return opportunity && opportunity.product === "Forward" ? opportunity : null;
}
const ROSTER_COLS = [
  { key: "cliente",   label: "Cliente",                 w: "1.6fr",  lock: true, def: true },
  { key: "cu",        label: "CU",                      w: "0.75fr",             def: false },
  { key: "ejecutivo", label: "Ejecutivo",               w: "0.95fr",             def: false },
  { key: "producto",  label: "Producto principal",      w: "0.85fr",             def: false },
  { key: "moneda",    label: "Moneda / par",            w: "0.75fr",             def: false },
  { key: "segmento",  label: "Segmento",                w: "0.8fr",              def: false },
  { key: "trader",    label: "Trader",                  w: "0.9fr",              def: false },
  { key: "actividad", label: "Actividad mensual (12M)", w: "1.3fr",              def: true },
  { key: "rof",       label: "ROF histórico (PEN)",     w: "0.8fr",              def: true },
  { key: "rof3m",     label: "ROF 3M (PEN)",            w: "0.75fr",             def: false },
  { key: "spread",    label: "Spread hist. / 3M",       w: "1.5fr",              def: true },
  { key: "forward",   label: "Oportunidad Forward",     w: "1.15fr",             def: true, profile: "banca_empresa" },
  { key: "ultcot",    label: "Última cotización",       w: "0.95fr",             def: true },
  { key: "ultop",     label: "Última operación",        w: "0.9fr",              def: false },
  { key: "volumen",   label: "Volumen total",           w: "0.85fr",             def: true },
  { key: "volumen3m", label: "Volumen 3M",              w: "0.85fr",             def: false },
  { key: "operaciones", label: "N° operaciones",        w: "0.7fr",              def: false },
  { key: "cotizaciones", label: "N° cotizaciones",      w: "0.75fr",             def: false },
  { key: "estado",    label: "Estado",                  w: "0.9fr",              def: true },
  { key: "grupoEconomico", label: "Grupo Económico",    w: "1.1fr",              def: false, profile: "real_estate" },
  { key: "clienteLegal",   label: "Cliente / Proyecto", w: "1.2fr",              def: false, profile: "real_estate" },
];
const ROSTER_DEFAULT_COLS = ROSTER_COLS.filter(c => c.def).map(c => c.key);
const ROSTER_COL_SORT = { cliente: "name", rof: "rof", rof3m: "rof3m", spread: "spread", forward: "forward", ultop: "recency", volumen: "vol", volumen3m: "vol3m", operaciones: "ops", cotizaciones: "quotes" };
const ROSTER_VIEWS_KEY = "kyo_client_views";
const ROSTER_COLUMNS_KEY = "kyo_client_columns_v2";
const ROSTER_RECENCIA_LABELS = {
  today: "Hoy", "7d": "Últimos 7 días", "30d": "Últimos 30 días",
  "3m": "Últimos 3 meses", "12m": "Últimos 12 meses", never: "Nunca operó", custom: "Rango personalizado",
};
const EMPTY_ROSTER_FILTERS = {
  recencia: "", recFrom: "", recTo: "", producto: "", tipo: "", estado: "",
  volMin: "", volMax: "", spreadMin: "", spreadMax: "", rofMin: "", rofMax: "",
  moneda: "", canal: "", trader: "", segmento: "", riesgo: false, nunca: false,
  lastQuoteFrom: "", lastQuoteTo: "", lastOpFrom: "", lastOpTo: "",
  opsMin: "", opsMax: "", quotesMin: "", quotesMax: "", act3m: "", act12m: "",
  forward: "", compressionMin: "", compressionMax: "",
  grupoEconomico: "", clienteLegal: "",
};
const ROSTER_PRESET_VIEWS = [
  { name: "Clientes activos alto volumen", filters: { ...EMPTY_ROSTER_FILTERS, estado: "activo" }, sort: "vol",     sortDir: "desc", cols: ROSTER_DEFAULT_COLS },
  { name: "Alto ROF histórico",            filters: { ...EMPTY_ROSTER_FILTERS },                    sort: "rof",     sortDir: "desc", cols: ROSTER_DEFAULT_COLS },
  { name: "Buen spread histórico",         filters: { ...EMPTY_ROSTER_FILTERS, spreadMin: "8" },    sort: "spread",  sortDir: "desc", cols: ROSTER_DEFAULT_COLS },
  { name: "Clientes en riesgo",            filters: { ...EMPTY_ROSTER_FILTERS, riesgo: true },      sort: "recency", sortDir: "desc", cols: ROSTER_DEFAULT_COLS },
  { name: "Sin operar 12M",                filters: { ...EMPTY_ROSTER_FILTERS, nunca: true },       sort: "vol",     sortDir: "desc", cols: ROSTER_DEFAULT_COLS },
];

function isRosterFiltered(f) {
  return Object.keys(EMPTY_ROSTER_FILTERS).some(k => f[k] !== EMPTY_ROSTER_FILTERS[k]);
}
function numInRange(v, min, max) {
  if (min !== "" && min != null) { if (v == null || v < Number(min)) return false; }
  if (max !== "" && max != null) { if (v == null || v > Number(max)) return false; }
  return true;
}
function daysSince(iso, today) {
  if (!iso) return null;
  const d = new Date(String(iso).slice(0, 10) + "T00:00:00");
  if (isNaN(d.getTime())) return null;
  return Math.floor((today - d) / 86400000);
}
function clientMetrics(c) {
  const a = c.activity || {}, st = c.stats || {};
  return {
    vol:    a.volumeUsd != null ? a.volumeUsd : (st.totalVolumeUSD != null ? st.totalVolumeUSD : null),
    volPen: a.volumePen != null ? a.volumePen : null,
    rof:    a.totalRofPen != null ? a.totalRofPen : (a.totalRevenue != null ? a.totalRevenue : null),
    rof3m:  a.totalRofPen3m != null ? a.totalRofPen3m : (a.totalRevenue3m != null ? a.totalRevenue3m : null),
    spread: a.spreadAvg && a.spreadAvg.bps != null ? a.spreadAvg.bps : (st.avgAcceptedSpread != null ? st.avgAcceptedSpread : null),
    ops:    a.totalOps != null ? a.totalOps : (st.totalTransactions != null ? st.totalTransactions : null),
    quotes: Array.isArray(c.quotes) ? c.quotes.length : null,
    lastOp: a.lastOp || null,
    vol3m:  a.volumeUsd3m != null ? a.volumeUsd3m : null,
  };
}
function rosterEstado(c) {
  const a = c.activity || {};
  if (a.risk) return { key: "riesgo", label: "En riesgo", text: "En riesgo", bg: "var(--reject-soft)", col: "var(--reject)", warn: true };
  if ((a.activeMonths12m || 0) === 0) return { key: "inactivo", label: "Sin actividad 12M", text: "Inactivo", bg: "var(--surface-3)", col: "var(--muted)" };
  if ((a.monthsSinceLast || 0) <= 1) return { key: "activo", label: "Activo", text: "Activo", bg: "var(--green-soft)", col: "var(--green-700)" };
  return { key: "inactivo", label: (a.monthsSinceLast || 0) + " m. sin operar", text: "Inactivo", bg: "var(--negotiate-soft)", col: "var(--negotiate)" };
}
function rosterSlug(s) {
  return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "vista";
}
function rosterColumnsStorageKey() {
  const profile = window.KYO?.user?.team || window.KYO?.user?.desk || "general";
  return ROSTER_COLUMNS_KEY + ":" + rosterSlug(profile);
}
function rosterExportValue(key, c, fmt) {
  const a = c.activity || {}, m = clientMetrics(c);
  switch (key) {
    case "cliente":   return c.name || "";
    case "cu":        return c.cu || "";
    case "ejecutivo": return c.ejecutivo || "";
    case "producto":  return c.stats?.mainProduct || c.product || "";
    case "moneda":    return c.moneda || c.pair || c.currency || "USD/PEN";
    case "segmento":  return c.segment || "";
    case "trader":    return c.trader || c.stats?.mainTrader || "";
    case "actividad": return (a.activeMonths12m || 0) + "/12 meses";
    case "rof":       return m.rof == null ? "Sin datos" : Math.round(m.rof);
    case "rof3m":     return m.rof3m == null ? "Sin datos" : Math.round(m.rof3m);
    case "spread":    return m.spread == null ? "Sin datos" : m.spread;
    case "forward": {
      const opportunity = clientForwardOpportunity(c);
      return opportunity ? "Cotizar Forward · " + opportunity.compressionBpsPerMonth + " bps/mes" : "Sin oportunidad";
    }
    case "ultcot":    return a.lastQuote && a.lastQuote.date ? fmt.date(a.lastQuote.date) : "Sin datos";
    case "ultop":     return a.lastOp ? fmt.date(a.lastOp) : "Nunca";
    case "volumen":   return m.vol == null ? "Sin datos" : Math.round(m.vol);
    case "volumen3m": return m.vol3m == null ? "Sin datos" : Math.round(m.vol3m);
    case "operaciones": return m.ops == null ? "Sin datos" : m.ops;
    case "cotizaciones": return m.quotes == null ? "Sin datos" : m.quotes;
    case "estado":    return rosterEstado(c).text;
    case "grupoEconomico": return c.grupoEconomicoDisplay || "";
    case "clienteLegal":   return c.cliente_legal || "";
    default: return "";
  }
}
/* Export client-side a Excel: tabla HTML con cabecera de Office. Excel la abre
   como hoja real (columnas y números), sin dependencias ni viaje al backend, así
   respeta exactamente la vista actual (filtros, orden y columnas visibles). */
function downloadRosterExcel(cols, rows, fmt, filenameBase) {
  const esc = s => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const numeric = k => ["rof", "rof3m", "volumen", "volumen3m", "spread", "operaciones", "cotizaciones"].includes(k);
  const head = cols.map(c => "<th style=\"background:#0B7A3B;color:#fff;font-weight:700;padding:6px 10px;border:1px solid #cfcfcf;text-align:left\">" + esc(c.label) + "</th>").join("");
  const body = rows.map(c => "<tr>" + cols.map(col => {
    const v = rosterExportValue(col.key, c, fmt);
    const isNum = numeric(col.key) && typeof v === "number";
    return "<td style=\"padding:5px 10px;border:1px solid #e3e3e3;mso-number-format:" + (isNum ? "0" : "\\@") + "\">" + esc(v) + "</td>";
  }).join("") + "</tr>").join("");
  const html = "<html xmlns:o=\"urn:schemas-microsoft-com:office:office\" xmlns:x=\"urn:schemas-microsoft-com:office:excel\">"
    + "<head><meta charset=\"utf-8\"></head><body><table>"
    + "<tr>" + head + "</tr>" + body + "</table></body></html>";
  const blob = new Blob(["﻿", html], { type: "application/vnd.ms-excel" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = filenameBase + ".xls";
  document.body.appendChild(link); link.click();
  setTimeout(() => { document.body.removeChild(link); URL.revokeObjectURL(url); }, 0);
}
/* Chips de filtros aplicados, cada uno con su propio "clear". */
function buildRosterChips(f, fmt, setFilter, setF, bancaEmpresa = false, realEstate = false) {
  const chips = [];
  const range = (label, minK, maxK, fmtFn) => {
    const mn = f[minK], mx = f[maxK];
    if (mn === "" && mx === "") return;
    const a = mn !== "" ? fmtFn(mn) : null, b = mx !== "" ? fmtFn(mx) : null;
    const txt = a && b ? a + "–" + b : a ? "≥ " + a : "≤ " + b;
    chips.push({ key: minK, label: label + ": " + txt, clear: () => setF(p => ({ ...p, [minK]: "", [maxK]: "" })) });
  };
  if (f.recencia) {
    let txt = ROSTER_RECENCIA_LABELS[f.recencia] || f.recencia;
    if (f.recencia === "custom") txt = (f.recFrom || "…") + " a " + (f.recTo || "…");
    chips.push({ key: "recencia", label: "Actividad: " + txt, clear: () => setF(p => ({ ...p, recencia: "", recFrom: "", recTo: "" })) });
  }
  if (f.producto) chips.push({ key: "producto", label: "Producto: " + f.producto, clear: () => setFilter("producto", "") });
  if (f.tipo) chips.push({ key: "tipo", label: f.tipo === "Compra" ? "Más compra" : "Más venta", clear: () => setFilter("tipo", "") });
  if (f.estado) chips.push({ key: "estado", label: "Estado: " + ({ activo: "Activo", riesgo: "En riesgo", inactivo: "Inactivo" }[f.estado] || f.estado), clear: () => setFilter("estado", "") });
  if (bancaEmpresa && f.forward) chips.push({ key: "forward", label: "Forward: " + (f.forward === "yes" ? "Con oportunidad" : "Sin oportunidad"), clear: () => setFilter("forward", "") });
  if (bancaEmpresa) range("Compresión", "compressionMin", "compressionMax", v => v + " bps/mes");
  if (realEstate && f.grupoEconomico) chips.push({
    key: "grupoEconomico",
    label: "Grupo Económico: " + (f.grupoEconomico === "__sin_grupo__" ? "Sin grupo" : f.grupoEconomico),
    clear: () => setFilter("grupoEconomico", ""),
  });
  if (realEstate && f.clienteLegal) chips.push({ key: "clienteLegal", label: "Cliente / Proyecto: " + f.clienteLegal, clear: () => setFilter("clienteLegal", "") });
  range("Volumen", "volMin", "volMax", v => fmt.usd(Number(v)));
  range("Spread", "spreadMin", "spreadMax", v => v + " bps");
  range("ROF", "rofMin", "rofMax", v => fmt.sol(Number(v)));
  range("N° ops", "opsMin", "opsMax", v => String(v));
  range("N° cot.", "quotesMin", "quotesMax", v => String(v));
  if (f.moneda) chips.push({ key: "moneda", label: "Moneda: " + f.moneda, clear: () => setFilter("moneda", "") });
  if (f.canal) chips.push({ key: "canal", label: "Canal: " + f.canal, clear: () => setFilter("canal", "") });
  if (f.trader) chips.push({ key: "trader", label: "Trader: " + f.trader, clear: () => setFilter("trader", "") });
  if (f.segmento) chips.push({ key: "segmento", label: "Segmento: " + f.segmento, clear: () => setFilter("segmento", "") });
  if (f.riesgo) chips.push({ key: "riesgo", label: "En riesgo", clear: () => setFilter("riesgo", false) });
  if (f.nunca) chips.push({ key: "nunca", label: "Nunca operó (12M)", clear: () => setFilter("nunca", false) });
  if (f.act3m) chips.push({ key: "act3m", label: "Actividad 3M: " + (f.act3m === "con" ? "Con flujo" : "Sin flujo"), clear: () => setFilter("act3m", "") });
  if (f.act12m) chips.push({ key: "act12m", label: "Actividad 12M: " + (f.act12m === "con" ? "Activo" : "Inactivo"), clear: () => setFilter("act12m", "") });
  if (f.lastQuoteFrom || f.lastQuoteTo) chips.push({ key: "lq", label: "Últ. cotización: " + (f.lastQuoteFrom || "…") + " a " + (f.lastQuoteTo || "…"), clear: () => setF(p => ({ ...p, lastQuoteFrom: "", lastQuoteTo: "" })) });
  if (f.lastOpFrom || f.lastOpTo) chips.push({ key: "lo", label: "Últ. operación: " + (f.lastOpFrom || "…") + " a " + (f.lastOpTo || "…"), clear: () => setF(p => ({ ...p, lastOpFrom: "", lastOpTo: "" })) });
  return chips;
}
/* Campo etiquetado para el panel "Más filtros". */
function Field({ label, children }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
      <span className="eyebrow" style={{ fontSize: 9.5, color: "var(--muted)" }}>{label}</span>
      {children}
    </div>
  );
}

function ClientsRoster({ navigate }) {
  const { fmt } = window.KYO;
  const bancaEmpresa = isBancaEmpresaProfile();
  const realEstate = isRealEstateProfile();
  const rosterCols = ROSTER_COLS.filter(col => !col.profile
    || (col.profile === "banca_empresa" && bancaEmpresa)
    || (col.profile === "real_estate" && realEstate));
  const defaultRosterCols = rosterCols.filter(col => col.def).map(col => col.key);
  const [pinV, setPinV] = useStateCl(0);
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const [q, setQ] = useStateCl("");
  const [sort, setSort] = useStateCl("vol");
  const [sortDir, setSortDir] = useStateCl("desc");

  // Filtros combinables (AND) en un solo objeto → guardar/cargar/limpiar fácil.
  const [f, setF] = useStateCl(EMPTY_ROSTER_FILTERS);
  const setFilter = useCbCl((k, v) => setF(prev => ({ ...prev, [k]: v })), []);

// Columnas visibles (orden definido por ROSTER_COLS).
const [visibleCols, setVisibleCols] = useStateCl(() => {
  try {
    const saved = JSON.parse(localStorage.getItem(rosterColumnsStorageKey()) || "[]");
    const allowed = Array.isArray(saved) ? saved.filter(key => rosterCols.some(col => col.key === key)) : [];
    if (allowed.length) return allowed.includes("cliente") ? allowed : ["cliente", ...allowed];
  } catch (e) {}
  return realEstate ? [...defaultRosterCols, "grupoEconomico", "clienteLegal"] : defaultRosterCols;
});
// El perfil puede cambiar sin desmontar esta vista. Mantener la columna
// sincronizada evita conservar el set anterior hasta recargar la página.
useEffectCl(() => {
  setVisibleCols(previous => {
    const allowed = previous.filter(key => rosterCols.some(col => col.key === key));
    const merged = allowed.includes("cliente") ? allowed : ["cliente", ...allowed];
    return merged.length ? merged : defaultRosterCols;
  });
}, [bancaEmpresa, realEstate]);
useEffectCl(() => {
  try { localStorage.setItem(rosterColumnsStorageKey(), JSON.stringify(visibleCols)); } catch (e) {}
}, [visibleCols, bancaEmpresa, realEstate]);

  // Toggles de menús/paneles — estado en el padre para no remontar.
  const [showMore, setShowMore] = useStateCl(false);
  const [showCols, setShowCols] = useStateCl(false);
  const [showViews, setShowViews] = useStateCl(false);
  const [draggedCol, setDraggedCol] = useStateCl("");
  const [openMenuCu, setOpenMenuCu] = useStateCl(null);

  // Vistas guardadas (localStorage). Si no hay, se ofrecen presets de arranque.
  const [views, setViews] = useStateCl(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(ROSTER_VIEWS_KEY) || "[]");
      const allowedSaved = Array.isArray(saved)
        ? saved.filter(view => (
          (bancaEmpresa || (
            view?.sort !== "forward"
            && !view?.filters?.forward
            && !view?.filters?.compressionMin
            && !view?.filters?.compressionMax
          ))
          && (realEstate || (
            !view?.filters?.grupoEconomico
            && !view?.filters?.clienteLegal
          ))
        ))
        : [];
      if (allowedSaved.length) return allowedSaved;
      return bancaEmpresa
        ? [...ROSTER_PRESET_VIEWS, { name: "Oportunidades Forward", filters: { ...EMPTY_ROSTER_FILTERS, forward: "yes" }, sort: "forward", sortDir: "desc", cols: defaultRosterCols }]
        : ROSTER_PRESET_VIEWS;
    } catch (e) { return ROSTER_PRESET_VIEWS; }
  });
  const [activeView, setActiveView] = useStateCl("");
  const [newViewName, setNewViewName] = useStateCl("");

  const [page, setPage] = useStateCl(0);
  const ROSTER_PAGE_SIZE = 50;
  useEffectCl(() => { setPage(0); }, [q, sort, sortDir, f]);

  // Cerrar menús al hacer clic fuera (los menús detienen la propagación).
  useEffectCl(() => {
    const close = () => { setShowMore(false); setShowCols(false); setShowViews(false); setOpenMenuCu(null); };
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, []);

  const today = useMemoCl(() => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; }, []);

  const togglePin = useCbCl((e, cu) => {
    e.stopPropagation();
    window.KYO.togglePinnedClient(cu);
    setPinV(v => v + 1);
  }, []);

  // Catálogos de opciones derivados del libro activo.
  const opts = useMemoCl(() => {
    const prod = new Set(), mon = new Set(), can = new Set(), tra = new Set(), seg = new Set();
    const grupos = new Set(), clientesLegales = new Set();
    clients.forEach(c => {
      Object.keys(c.productMix || {}).forEach(p => p && prod.add(p));
      if (c.product) prod.add(c.product);
      if (c.stats && c.stats.mainProduct) prod.add(c.stats.mainProduct);
      const mny = c.moneda || c.pair || c.currency;
      if (mny) mon.add(mny);
      if (c.canal) can.add(c.canal);
      if (c.trader) tra.add(c.trader);
      if (c.segment) seg.add(c.segment);
      if (realEstate) {
        grupos.add(realEstateGroupFilterValue(c));
        if (c.cliente_legal) clientesLegales.add(c.cliente_legal);
      }
    });
    const arr = s => [...s].filter(Boolean).sort();
    return { prod: arr(prod), mon: arr(mon), can: arr(can), tra: arr(tra), seg: arr(seg), grupos: arr(grupos), clientesLegales: arr(clientesLegales) };
  }, [clients, realEstate]);

  const rows = useMemoCl(() => {
    let r = clients.filter(c => rosterClientMatchesSearch(c, q, realEstate));

    // Actividad / Recencia (sobre la última operación).
    if (f.recencia) {
      r = r.filter(c => {
        const a = c.activity || {};
        if (f.recencia === "never") return (a.activeMonths12m || 0) === 0 || !a.lastOp;
        if (f.recencia === "custom") {
          if (!a.lastOp) return false;
          const op = String(a.lastOp).slice(0, 10);
          if (f.recFrom && op < f.recFrom) return false;
          if (f.recTo && op > f.recTo) return false;
          return true;
        }
        const ds = daysSince(a.lastOp, today);
        if (ds == null) return false;
        if (f.recencia === "today") return ds === 0;
        const lim = { "7d": 7, "30d": 30, "3m": 92, "12m": 365 }[f.recencia];
        return lim != null && ds <= lim;
      });
    }

    if (f.producto) r = r.filter(c => (c.productMix?.[f.producto] || 0) > 0 || c.product === f.producto || c.stats?.mainProduct === f.producto);
    if (f.tipo) r = r.filter(c => {
      const compra = c.activity?.compraOps || 0, venta = c.activity?.ventaOps || 0;
      return f.tipo === "Compra" ? compra >= venta : venta > compra;
    });
    if (f.estado) r = r.filter(c => rosterEstado(c).key === f.estado);
    if (bancaEmpresa && f.forward === "yes") r = r.filter(c => !!clientForwardOpportunity(c));
    if (bancaEmpresa && f.forward === "no") r = r.filter(c => !clientForwardOpportunity(c));
    if (bancaEmpresa && (f.compressionMin !== "" || f.compressionMax !== "")) {
      r = r.filter(c => {
        const opportunity = clientForwardOpportunity(c);
        return numInRange(opportunity?.compressionBpsPerMonth, f.compressionMin, f.compressionMax);
      });
    }
    if (realEstate && f.grupoEconomico) r = r.filter(c => realEstateGroupFilterValue(c) === f.grupoEconomico);
    if (realEstate && f.clienteLegal) r = r.filter(c => String(c.cliente_legal || "") === f.clienteLegal);

    // Rangos numéricos (mínimo/máximo, parciales).
    r = r.filter(c => {
      const m = clientMetrics(c);
      return numInRange(m.vol, f.volMin, f.volMax)
        && numInRange(m.spread, f.spreadMin, f.spreadMax)
        && numInRange(m.rof, f.rofMin, f.rofMax)
        && numInRange(m.ops, f.opsMin, f.opsMax)
        && numInRange(m.quotes, f.quotesMin, f.quotesMax);
    });

    // Más filtros (avanzados).
    if (f.moneda) r = r.filter(c => (c.moneda || c.pair || c.currency) === f.moneda);
    if (f.canal) r = r.filter(c => c.canal === f.canal);
    if (f.trader) r = r.filter(c => c.trader === f.trader);
    if (f.segmento) r = r.filter(c => c.segment === f.segmento);
    if (f.riesgo) r = r.filter(c => c.activity?.risk);
    if (f.nunca) r = r.filter(c => (c.activity?.activeMonths12m || 0) === 0);
    if (f.act3m === "con") r = r.filter(c => (c.activity?.volumeUsd3m || 0) > 0);
    if (f.act3m === "sin") r = r.filter(c => (c.activity?.volumeUsd3m || 0) <= 0);
    if (f.act12m === "con") r = r.filter(c => (c.activity?.activeMonths12m || 0) > 0);
    if (f.act12m === "sin") r = r.filter(c => (c.activity?.activeMonths12m || 0) === 0);
    if (f.lastQuoteFrom || f.lastQuoteTo) r = r.filter(c => {
      const d = c.activity?.lastQuote?.date; if (!d) return false;
      const s = String(d).slice(0, 10);
      if (f.lastQuoteFrom && s < f.lastQuoteFrom) return false;
      if (f.lastQuoteTo && s > f.lastQuoteTo) return false;
      return true;
    });
    if (f.lastOpFrom || f.lastOpTo) r = r.filter(c => {
      const d = c.activity?.lastOp; if (!d) return false;
      const s = String(d).slice(0, 10);
      if (f.lastOpFrom && s < f.lastOpFrom) return false;
      if (f.lastOpTo && s > f.lastOpTo) return false;
      return true;
    });

    // Orden (pins siempre arriba).
    const dir = sortDir === "asc" ? 1 : -1;
    const val = (c) => {
      const m = clientMetrics(c);
      if (sort === "vol") return m.vol || 0;
      if (sort === "vol3m") return m.vol3m || 0;
      if (sort === "rof") return m.rof || 0;
      if (sort === "rof3m") return m.rof3m || 0;
      if (sort === "spread") return m.spread || 0;
      if (sort === "ops") return m.ops || 0;
      if (sort === "quotes") return m.quotes || 0;
      if (sort === "forward") return clientForwardOpportunity(c)?.compressionBpsPerMonth || 0;
      if (sort === "recency") { const ds = daysSince(m.lastOp, today); return ds == null ? Infinity : ds; }
      return 0;
    };
    r = [...r].sort((a, b) => {
      const ap = window.KYO.isClientPinned(a.cu) ? 1 : 0;
      const bp = window.KYO.isClientPinned(b.cu) ? 1 : 0;
      if (ap !== bp) return bp - ap;
      if (sort === "name") return dir * a.name.localeCompare(b.name);
      return dir * (val(a) - val(b));
    });
    return r;
  }, [clients, q, sort, sortDir, f, today, pinV, bancaEmpresa, realEstate]);

  const pinnedCount = rows.filter(c => window.KYO.isClientPinned(c.cu)).length;
  const riskCount = clients.filter(c => c.activity?.risk).length;
  const forwardCount = bancaEmpresa ? clients.filter(c => !!clientForwardOpportunity(c)).length : 0;
  const totalPages = Math.max(1, Math.ceil(rows.length / ROSTER_PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const pageRows = rows.slice(safePage * ROSTER_PAGE_SIZE, (safePage + 1) * ROSTER_PAGE_SIZE);

  const colObjs = visibleCols.map(key => rosterCols.find(c => c.key === key)).filter(Boolean);
  const gridCols = "30px " + colObjs.map(c => c.w).join(" ") + " 44px";
  const filtersActive = isRosterFiltered(f);
  const chips = buildRosterChips(f, fmt, setFilter, setF, bancaEmpresa, realEstate);

  // --- Vistas guardadas ---
  const persistViews = useCbCl((next) => {
    setViews(next);
    try { localStorage.setItem(ROSTER_VIEWS_KEY, JSON.stringify(next)); } catch (e) {}
  }, []);
  const saveCurrentView = useCbCl(() => {
    const name = (newViewName || "").trim();
    if (!name) return;
    const v = { name, filters: f, sort, sortDir, cols: visibleCols };
    persistViews([...views.filter(x => x.name !== name), v]);
    setActiveView(name); setNewViewName(""); setShowViews(false);
  }, [newViewName, f, sort, sortDir, visibleCols, views, persistViews]);
  const loadView = useCbCl((v) => {
    setF({ ...EMPTY_ROSTER_FILTERS, ...(v.filters || {}) });
    setSort(v.sort || "vol"); setSortDir(v.sortDir || "desc");
    const requested = v.cols && v.cols.length ? v.cols : defaultRosterCols;
    setVisibleCols(requested.filter(key => rosterCols.some(col => col.key === key)));
    setActiveView(v.name); setShowViews(false);
  }, [persistViews]);
  const updateActiveView = useCbCl(() => {
    if (!activeView) return;
    const v = { name: activeView, filters: f, sort, sortDir, cols: visibleCols };
    persistViews([...views.filter(x => x.name !== activeView), v]);
  }, [activeView, f, sort, sortDir, visibleCols, views, persistViews]);
  const deleteView = useCbCl((name) => {
    persistViews(views.filter(x => x.name !== name));
    if (activeView === name) setActiveView("");
  }, [views, activeView, persistViews]);

  const clearFilters = useCbCl(() => { setF(EMPTY_ROSTER_FILTERS); setActiveView(""); }, []);
  const toggleCol = useCbCl((key) => {
    setVisibleCols(prev => prev.includes(key)
      ? prev.filter(k => k !== key)
      : [...prev, key]);
  }, [rosterCols]);
  const reorderCol = useCbCl((source, target) => {
    if (!source || !target || source === target) return;
    setVisibleCols(previous => {
      if (!previous.includes(source) || !previous.includes(target)) return previous;
      const sourceIndex = previous.indexOf(source);
      const targetIndex = previous.indexOf(target);
      const next = previous.filter(key => key !== source);
      const insertAt = next.indexOf(target) + (sourceIndex < targetIndex ? 1 : 0);
      next.splice(insertAt, 0, source);
      return next;
    });
  }, []);
  const showAllCols = useCbCl(() => setVisibleCols(previous => [
    ...previous,
    ...rosterCols.map(col => col.key).filter(key => !previous.includes(key)),
  ]), [rosterCols]);
  const restoreCols = useCbCl(() => setVisibleCols(
    realEstate ? [...defaultRosterCols, "grupoEconomico", "clienteLegal"] : defaultRosterCols
  ), [defaultRosterCols, realEstate]);
  const doExport = useCbCl(() => {
    const dateStr = new Date().toISOString().slice(0, 10);
    const base = activeView ? "clientes_" + rosterSlug(activeView) + "_" + dateStr : "clientes_filtrados_" + dateStr;
    downloadRosterExcel(colObjs, rows, fmt, base);
  }, [activeView, colObjs, rows, fmt]);

  // --- Estilos compartidos de controles ---
  const ctl = { height: 32, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 600, padding: "0 10px", color: "var(--ink-2)", fontFamily: "var(--font)" };
  const selStyle = (active) => ({ ...ctl, fontWeight: 700, border: "1px solid " + (active ? "var(--blue)" : "var(--line)"), color: active ? "var(--blue)" : "var(--muted)" });
  const numStyle = { ...ctl, width: 96, fontWeight: 700, color: "var(--ink)" };
  const toolBtn = { display: "flex", alignItems: "center", gap: 6, height: 34, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12.5, fontWeight: 700, padding: "0 12px", color: "var(--ink-2)", cursor: "pointer" };
  const panelStyle = { background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, boxShadow: "var(--sh-2)", padding: 8 };
  const chipToggle = (on, color) => ({ cursor: "pointer", height: 32, borderRadius: 9, padding: "0 12px", fontSize: 12, fontWeight: 700, background: on ? (color || "var(--ink)") : "var(--surface)", color: on ? "#fff" : "var(--ink-2)", border: "1px solid " + (on ? (color || "var(--ink)") : "var(--line)") });
  const stop = (e) => e.stopPropagation();

  // Render de una celda según la columna.
  const renderCell = (key, c) => {
    const a = c.activity, m = clientMetrics(c);
    if (key === "cliente") return (
      <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
        <Avatar name={c.name} size={36} />
        <div style={{ lineHeight: 1.3, minWidth: 0 }}>
          <div style={{ fontSize: 13.5, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{c.name}</div>
          <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>{c.cu}{c.ejecutivo ? " · " + c.ejecutivo : ""}</div>
        </div>
      </div>);
    if (key === "cu") return <span className="mono" style={{ fontSize: 12 }}>{c.cu}</span>;
    if (key === "ejecutivo") return c.ejecutivo ? <span style={{ fontSize: 12.5 }}>{c.ejecutivo}</span> : <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>;
    if (key === "producto") return <span style={{ fontSize: 12.5 }}>{c.stats?.mainProduct || c.product || "—"}</span>;
    if (key === "moneda") return <span className="mono" style={{ fontSize: 12 }}>{c.moneda || c.pair || c.currency || "USD/PEN"}</span>;
    if (key === "segmento") return <span style={{ fontSize: 12.5 }}>{c.segment || "—"}</span>;
    if (key === "trader") return <span style={{ fontSize: 12.5 }}>{c.trader || c.stats?.mainTrader || "—"}</span>;
    if (key === "actividad") return <ActivityHeatmap activity={a} />;
    if (key === "rof") return (
      <div style={{ lineHeight: 1.3 }}>
        {m.rof != null && m.rof > 0
          ? <span className="mono" style={{ fontSize: 13, fontWeight: 700, color: "var(--green-700)" }}>{fmt.sol(m.rof)}</span>
          : m.rof == null ? <span style={{ fontSize: 10.5, color: "var(--muted-2)" }}>Sin datos</span>
          : <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>}
        {m.rof3m != null && m.rof3m > 0 && <div className="mono" style={{ fontSize: 10, color: "var(--muted)" }}>3M: {fmt.sol(m.rof3m)}</div>}
      </div>);
    if (key === "rof3m") return m.rof3m != null
      ? <span className="mono" style={{ fontSize: 13, fontWeight: 700, color: "var(--green-700)" }}>{fmt.sol(m.rof3m)}</span>
      : <span style={{ fontSize: 10.5, color: "var(--muted-2)" }}>Sin datos</span>;
    if (key === "spread") return <SpreadRangeCell activity={a} />;
    if (key === "forward") {
      const opportunity = clientForwardOpportunity(c);
      if (!opportunity) return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Sin señal</span>;
      return (
        <button type="button" onClick={event => { stop(event); navigate("simulator", { cu: c.cu, product: "Forward" }); }}
          title={opportunity.message || "Abrir el Cotizador con Forward"}
          className="pill" style={{ display: "inline-flex", alignItems: "center", gap: 5, padding: "4px 8px", background: "var(--blue-tint)", color: "var(--blue)", border: "1px solid var(--blue-soft)", fontSize: 10.5, fontWeight: 850 }}>
          <Icon name="shield" size={11} strokeWidth={2.2} />Cotizar Forward
          <span className="mono" style={{ fontSize: 9.5, opacity: .8 }}>−{Number(opportunity.compressionBpsPerMonth || 0).toFixed(1)}</span>
        </button>
      );
    }
    if (key === "ultcot") {
      const lq = a?.lastQuote;
      if (!lq || (lq.spread == null && !lq.date)) return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>;
      return (<div style={{ lineHeight: 1.3 }}>
        <div style={{ fontSize: 12, fontWeight: 700 }}>{lq.date ? fmt.date(lq.date) : "—"}</div>
        <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>{lq.spread != null ? lq.spread + " bps" : ""}{lq.tc ? " · TC " + fmt.tc(lq.tc) : ""}</div>
      </div>);
    }
    if (key === "ultop") {
      if (!a?.lastOp) return <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Nunca</span>;
      return (<div style={{ lineHeight: 1.3 }}>
        <div style={{ fontSize: 12, fontWeight: 700 }}>{fmt.date(a.lastOp)}</div>
        {a.monthsSinceLast != null && <div style={{ fontSize: 10, color: "var(--muted)" }}>{a.monthsSinceLast <= 0 ? "este mes" : "hace " + a.monthsSinceLast + " m."}</div>}
      </div>);
    }
    if (key === "volumen") return (
      <div style={{ lineHeight: 1.3 }}>
        {m.vol != null ? <span className="mono" style={{ fontSize: 13, fontWeight: 700 }}>{fmt.usd(m.vol)}</span> : <span style={{ fontSize: 10.5, color: "var(--muted-2)" }}>Sin datos</span>}
        {m.volPen != null && <div className="mono" style={{ fontSize: 10, color: "var(--muted)" }}>{fmt.sol(m.volPen)}</div>}
      </div>);
    if (key === "volumen3m") return m.vol3m != null
      ? <span className="mono" style={{ fontSize: 13, fontWeight: 700 }}>{fmt.usd(m.vol3m)}</span>
      : <span style={{ fontSize: 10.5, color: "var(--muted-2)" }}>Sin datos</span>;
    if (key === "operaciones") return <span className="mono" style={{ fontSize: 13, fontWeight: 700 }}>{m.ops == null ? "—" : Number(m.ops).toLocaleString("es-PE")}</span>;
    if (key === "cotizaciones") return <span className="mono" style={{ fontSize: 13, fontWeight: 700 }}>{m.quotes == null ? "—" : Number(m.quotes).toLocaleString("es-PE")}</span>;
    if (key === "estado") {
      const e = rosterEstado(c);
      return <span className="pill" title={a?.riskReason || ""} style={{ fontSize: 10.5, padding: "3px 9px", background: e.bg, color: e.col }}>{(e.warn ? "⚠ " : "") + e.label}</span>;
    }
    if (key === "grupoEconomico") return c.grupoEconomicoDisplay
      ? <span style={{ fontSize: 12.5 }}>{c.grupoEconomicoDisplay}</span>
      : <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>;
    if (key === "clienteLegal") return c.cliente_legal
      ? <span style={{ fontSize: 12.5 }}>{c.cliente_legal}</span>
      : <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>;
    return null;
  };

  return (
    <div className="fade-up" style={{ maxWidth: 1480, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 18, flexWrap: "wrap", gap: 14 }}>
        <div>
          <div className="eyebrow">Client Intelligence</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Clientes</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>
            {clients.length} clientes · prioriza por volumen, ROF, spread, actividad y riesgo.
            {riskCount > 0 && <b style={{ color: "var(--reject)" }}> · {riskCount} en riesgo</b>}
            {bancaEmpresa && forwardCount > 0 && <b style={{ color: "var(--blue)" }}> · {forwardCount} oportunidades Forward</b>}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          {window.PortfolioSelector && <PortfolioSelector compact />}
          <button onClick={() => navigate("calendar")} style={{ display: "flex", alignItems: "center", gap: 7, padding: "9px 14px", borderRadius: 11, fontSize: 12.5, fontWeight: 700, color: "var(--gold-600)", background: "var(--gold-soft)", border: "1px solid color-mix(in srgb, var(--gold-600) 25%, #fff)" }}>
            <Icon name="calendar" size={14} strokeWidth={2.2} />Calendario
          </button>
          <div style={{ display: "flex", alignItems: "center", gap: 9, background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, padding: "9px 13px", width: 230 }}>
            <Icon name="search" size={16} style={{ color: "var(--muted)" }} />
            <input value={q} onChange={e => setQ(e.target.value)} placeholder={realEstate ? "Buscar grupo, cliente/proyecto o CU…" : "Buscar cliente, CU o ticket…"} style={{ border: "none", outline: "none", fontSize: 13.5, width: "100%", background: "transparent" }} />
          </div>
        </div>
      </div>

      {/* Toolbar: orden, columnas, vistas guardadas, exportar */}
      <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 0 }}>
          <select value={sort} onChange={e => setSort(e.target.value)} title="Ordenar por" style={{ ...toolBtn, borderRadius: "9px 0 0 9px", borderRight: "none" }}>
            <option value="vol">Volumen</option>
            <option value="vol3m">Volumen 3M</option>
            <option value="rof">ROF histórico</option>
            <option value="rof3m">ROF 3M</option>
            <option value="spread">Spread histórico</option>
            <option value="ops">N° operaciones</option>
            <option value="quotes">N° cotizaciones</option>
            <option value="recency">Última operación</option>
            <option value="name">Nombre</option>
          </select>
          <button onClick={() => setSortDir(d => d === "asc" ? "desc" : "asc")} title={sortDir === "asc" ? "Ascendente" : "Descendente"} style={{ ...toolBtn, width: 38, justifyContent: "center", padding: 0, borderRadius: "0 9px 9px 0" }}>
            <Icon name={sortDir === "asc" ? "arrowUp" : "arrowDn"} size={14} strokeWidth={2.2} />
          </button>
        </div>

        {/* Columnas */}
        <div style={{ position: "relative" }} onClick={stop}>
          <button onClick={() => { setShowCols(v => !v); setShowViews(false); setShowMore(false); }} style={toolBtn}>
            <Icon name="layers" size={14} strokeWidth={2} />Columnas<Icon name="chevronD" size={12} strokeWidth={2.2} style={{ color: "var(--muted)" }} />
          </button>
          {showCols && (
            <div style={{ position: "absolute", top: 40, left: 0, zIndex: 30, width: 310, maxHeight: 470, overflowY: "auto", ...panelStyle }}>
              <div style={{ padding: "5px 7px 7px", color: "var(--muted)", fontSize: 10.8, fontWeight: 650 }}>Arrastra las columnas visibles de arriba hacia abajo para reordenarlas.</div>
              {[...colObjs, ...rosterCols.filter(col => !visibleCols.includes(col.key))].map(col => {
                const active = visibleCols.includes(col.key);
                return (
                  <div key={col.key}
                    onDragOver={event => { if (active && draggedCol) { event.preventDefault(); event.dataTransfer.dropEffect = "move"; } }}
                    onDrop={event => { event.preventDefault(); reorderCol(draggedCol, col.key); setDraggedCol(""); }}
                    style={{ display: "flex", alignItems: "center", gap: 7, padding: "5px 7px", borderRadius: 7, fontSize: 12.5, background: draggedCol === col.key ? "var(--blue-tint)" : "transparent" }}>
                    <input type="checkbox" aria-label={`Mostrar ${col.label}`} checked={active} disabled={col.lock} onChange={() => toggleCol(col.key)} />
                    <button type="button" onClick={() => !col.lock && toggleCol(col.key)} style={{ flex: 1, textAlign: "left", color: active ? "var(--ink-2)" : "var(--muted)", fontWeight: active ? 700 : 500 }}>{col.label}</button>
                    {active && <span draggable="true" role="button" tabIndex="0" aria-label={`Arrastrar ${col.label}`} title="Arrastra para reordenar"
                      onDragStart={event => { setDraggedCol(col.key); event.dataTransfer.effectAllowed = "move"; event.dataTransfer.setData("text/plain", col.key); }}
                      onDragEnd={() => setDraggedCol("")}
                      style={{ width: 28, height: 26, display: "grid", placeItems: "center", borderRadius: 6, color: "var(--blue)", cursor: "grab", userSelect: "none", fontSize: 18, letterSpacing: -3 }}>⠿</span>}
                  </div>
                );
              })}
              <div style={{ display: "flex", gap: 6, borderTop: "1px solid var(--line-2)", marginTop: 5, paddingTop: 8 }}>
                <button type="button" onClick={showAllCols} style={{ flex: 1, padding: "7px 8px", borderRadius: 7, background: "var(--blue-tint)", color: "var(--blue)", fontSize: 11.5, fontWeight: 850 }}>Ver más columnas</button>
                <button type="button" onClick={restoreCols} style={{ flex: 1, padding: "7px 8px", borderRadius: 7, color: "var(--green-700)", fontSize: 11.5, fontWeight: 850 }}>Restablecer</button>
              </div>
            </div>
          )}
        </div>

        {/* Vistas guardadas */}
        <div style={{ position: "relative" }} onClick={stop}>
          <button onClick={() => { setShowViews(v => !v); setShowCols(false); setShowMore(false); }} style={{ ...toolBtn, color: activeView ? "var(--blue)" : "var(--ink-2)", borderColor: activeView ? "var(--blue)" : "var(--line)" }}>
            <Icon name="bookmark" size={14} strokeWidth={2} />{activeView || "Vistas guardadas"}<Icon name="chevronD" size={12} strokeWidth={2.2} style={{ color: "var(--muted)" }} />
          </button>
          {showViews && (
            <div style={{ position: "absolute", top: 40, left: 0, zIndex: 30, width: 290, ...panelStyle }}>
              <div style={{ display: "flex", gap: 6, padding: "2px 2px 8px" }}>
                <input value={newViewName} onChange={e => setNewViewName(e.target.value)} placeholder="Nombre de la vista…" onKeyDown={e => { if (e.key === "Enter") saveCurrentView(); }}
                  style={{ flex: 1, height: 30, borderRadius: 8, border: "1px solid var(--line)", padding: "0 9px", fontSize: 12.5, background: "var(--surface)" }} />
                <button onClick={saveCurrentView} disabled={!newViewName.trim()} style={{ height: 30, borderRadius: 8, padding: "0 11px", fontSize: 12, fontWeight: 700, color: "#fff", background: newViewName.trim() ? "var(--green)" : "var(--muted-2)" }}>Guardar</button>
              </div>
              {activeView && (
                <button onClick={updateActiveView} style={{ display: "flex", alignItems: "center", gap: 7, width: "100%", padding: "7px 8px", borderRadius: 7, fontSize: 12, fontWeight: 700, color: "var(--blue)" }}>
                  <Icon name="refresh" size={13} strokeWidth={2.2} />Actualizar “{activeView}”
                </button>
              )}
              <div style={{ borderTop: "1px solid var(--line-2)", marginTop: 4, paddingTop: 4, maxHeight: 230, overflowY: "auto" }}>
                {views.length === 0 && <div style={{ padding: 8, fontSize: 12, color: "var(--muted)" }}>Sin vistas guardadas.</div>}
                {views.map(v => (
                  <div key={v.name} style={{ display: "flex", alignItems: "center", gap: 6, padding: "2px 4px", borderRadius: 7 }}
                    onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                    <button onClick={() => loadView(v)} style={{ flex: 1, textAlign: "left", fontSize: 12.5, fontWeight: activeView === v.name ? 700 : 500, color: activeView === v.name ? "var(--blue)" : "var(--ink-2)", padding: "5px 4px" }}>{v.name}</button>
                    <button title="Eliminar vista" onClick={() => deleteView(v.name)} style={{ color: "var(--muted-2)", display: "grid", placeItems: "center", padding: 4 }}><Icon name="trash" size={13} strokeWidth={2} /></button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <button onClick={doExport} style={{ ...toolBtn, color: "#fff", background: "var(--green)", border: "1px solid var(--green)" }}>
          <Icon name="download" size={14} strokeWidth={2.2} />Exportar Excel
        </button>

        <span style={{ marginLeft: "auto", fontSize: 12.5, color: "var(--muted)" }}>{rows.length.toLocaleString()} {rows.length === 1 ? "cliente" : "clientes"}</span>
      </div>

      {/* Filtros principales */}
      <div style={{ display: "flex", gap: 8, marginBottom: 10, flexWrap: "wrap", alignItems: "center" }}>
        {realEstate && (
          <>
            <select value={f.grupoEconomico} onChange={e => setFilter("grupoEconomico", e.target.value)} style={selStyle(!!f.grupoEconomico)}>
              <option value="">Grupo Económico</option>
              {opts.grupos.map(x => <option key={x} value={x}>{x === "__sin_grupo__" ? "Sin grupo económico" : x}</option>)}
            </select>
            <select value={f.clienteLegal} onChange={e => setFilter("clienteLegal", e.target.value)} style={selStyle(!!f.clienteLegal)}>
              <option value="">Cliente / Proyecto</option>
              {opts.clientesLegales.map(x => <option key={x} value={x}>{x}</option>)}
            </select>
          </>
        )}
        <select value={f.recencia} onChange={e => setFilter("recencia", e.target.value)} title="Actividad / Recencia" style={selStyle(!!f.recencia)}>
          <option value="">Actividad / Recencia</option>
          <option value="today">Hoy</option>
          <option value="7d">Últimos 7 días</option>
          <option value="30d">Últimos 30 días</option>
          <option value="3m">Últimos 3 meses</option>
          <option value="12m">Últimos 12 meses</option>
          <option value="never">Nunca operó</option>
          <option value="custom">Rango personalizado</option>
        </select>
        {f.recencia === "custom" && (
          <>
            <input type="date" value={f.recFrom} onChange={e => setFilter("recFrom", e.target.value)} title="Fecha desde" style={{ ...ctl, width: 144 }} />
            <input type="date" value={f.recTo} onChange={e => setFilter("recTo", e.target.value)} title="Fecha hasta" style={{ ...ctl, width: 144 }} />
          </>
        )}
        {opts.prod.length > 0 && (
          <select value={f.producto} onChange={e => setFilter("producto", e.target.value)} style={selStyle(!!f.producto)}>
            <option value="">Producto</option>
            {opts.prod.map(p => <option key={p} value={p}>{p}</option>)}
          </select>
        )}
        <select value={f.tipo} onChange={e => setFilter("tipo", e.target.value)} style={selStyle(!!f.tipo)}>
          <option value="">Compra / Venta</option>
          <option value="Compra">Más compra</option>
          <option value="Venta">Más venta</option>
        </select>
        <select value={f.estado} onChange={e => setFilter("estado", e.target.value)} style={selStyle(!!f.estado)}>
          <option value="">Estado</option>
          <option value="activo">Activo</option>
          <option value="riesgo">En riesgo</option>
          <option value="inactivo">Inactivo</option>
        </select>
        {bancaEmpresa && (
          <select value={f.forward} onChange={e => setFilter("forward", e.target.value)} style={selStyle(!!f.forward)}>
            <option value="">Oportunidad Forward</option>
            <option value="yes">Con oportunidad</option>
            <option value="no">Sin oportunidad</option>
          </select>
        )}
        <input type="number" value={f.volMin} onChange={e => setFilter("volMin", e.target.value)} placeholder="Vol ≥ $" style={numStyle} />
        <input type="number" value={f.volMax} onChange={e => setFilter("volMax", e.target.value)} placeholder="Vol ≤ $" style={numStyle} />
        <input type="number" value={f.spreadMin} onChange={e => setFilter("spreadMin", e.target.value)} placeholder="Spread ≥ bps" style={{ ...numStyle, width: 112 }} />
        <input type="number" value={f.spreadMax} onChange={e => setFilter("spreadMax", e.target.value)} placeholder="Spread ≤ bps" style={{ ...numStyle, width: 112 }} />
        <input type="number" value={f.rofMin} onChange={e => setFilter("rofMin", e.target.value)} placeholder="ROF ≥ S/" style={numStyle} />
        <input type="number" value={f.rofMax} onChange={e => setFilter("rofMax", e.target.value)} placeholder="ROF ≤ S/" style={numStyle} />
        <button onClick={(e) => { stop(e); setShowMore(v => !v); setShowCols(false); setShowViews(false); }} style={{ ...toolBtn, height: 32, color: showMore ? "var(--blue)" : "var(--ink-2)", borderColor: showMore ? "var(--blue)" : "var(--line)" }}>
          <Icon name="sliders" size={14} strokeWidth={2} />Más filtros
        </button>
        {filtersActive && (
          <button onClick={clearFilters} style={{ fontSize: 12, fontWeight: 700, color: "var(--muted)" }}>Limpiar filtros</button>
        )}
      </div>

      {/* Panel: Más filtros */}
      {showMore && (
        <div onClick={stop} style={{ ...panelStyle, padding: 14, marginBottom: 12 }}>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "flex-end" }}>
            {opts.mon.length > 0 && (
              <Field label="Moneda"><select value={f.moneda} onChange={e => setFilter("moneda", e.target.value)} style={selStyle(!!f.moneda)}><option value="">Todas</option>{opts.mon.map(x => <option key={x} value={x}>{x}</option>)}</select></Field>
            )}
            {opts.can.length > 0 && (
              <Field label="Canal"><select value={f.canal} onChange={e => setFilter("canal", e.target.value)} style={selStyle(!!f.canal)}><option value="">Todos</option>{opts.can.map(x => <option key={x} value={x}>{x}</option>)}</select></Field>
            )}
            {opts.tra.length > 0 && (
              <Field label="Trader"><select value={f.trader} onChange={e => setFilter("trader", e.target.value)} style={selStyle(!!f.trader)}><option value="">Todos</option>{opts.tra.map(x => <option key={x} value={x}>{x}</option>)}</select></Field>
            )}
            {opts.seg.length > 0 && (
              <Field label="Segmento"><select value={f.segmento} onChange={e => setFilter("segmento", e.target.value)} style={selStyle(!!f.segmento)}><option value="">Todos</option>{opts.seg.map(x => <option key={x} value={x}>{x}</option>)}</select></Field>
            )}
            <Field label="Actividad 3M"><select value={f.act3m} onChange={e => setFilter("act3m", e.target.value)} style={selStyle(!!f.act3m)}><option value="">Cualquiera</option><option value="con">Con flujo</option><option value="sin">Sin flujo</option></select></Field>
            <Field label="Actividad 12M"><select value={f.act12m} onChange={e => setFilter("act12m", e.target.value)} style={selStyle(!!f.act12m)}><option value="">Cualquiera</option><option value="con">Activo</option><option value="sin">Inactivo</option></select></Field>
            {bancaEmpresa && (
              <Field label="Compresión de spread (bps/mes)">
                <div style={{ display: "flex", gap: 6 }}>
                  <input type="number" min="0" step="0.1" value={f.compressionMin} onChange={e => setFilter("compressionMin", e.target.value)} placeholder="mín" style={{ ...numStyle, width: 72 }} />
                  <input type="number" min="0" step="0.1" value={f.compressionMax} onChange={e => setFilter("compressionMax", e.target.value)} placeholder="máx" style={{ ...numStyle, width: 72 }} />
                </div>
              </Field>
            )}
            <Field label="N° operaciones">
              <div style={{ display: "flex", gap: 6 }}>
                <input type="number" value={f.opsMin} onChange={e => setFilter("opsMin", e.target.value)} placeholder="mín" style={{ ...numStyle, width: 72 }} />
                <input type="number" value={f.opsMax} onChange={e => setFilter("opsMax", e.target.value)} placeholder="máx" style={{ ...numStyle, width: 72 }} />
              </div>
            </Field>
            <Field label="N° cotizaciones">
              <div style={{ display: "flex", gap: 6 }}>
                <input type="number" value={f.quotesMin} onChange={e => setFilter("quotesMin", e.target.value)} placeholder="mín" style={{ ...numStyle, width: 72 }} />
                <input type="number" value={f.quotesMax} onChange={e => setFilter("quotesMax", e.target.value)} placeholder="máx" style={{ ...numStyle, width: 72 }} />
              </div>
            </Field>
            <Field label="Fecha última cotización">
              <div style={{ display: "flex", gap: 6 }}>
                <input type="date" value={f.lastQuoteFrom} onChange={e => setFilter("lastQuoteFrom", e.target.value)} style={{ ...ctl, width: 140 }} />
                <input type="date" value={f.lastQuoteTo} onChange={e => setFilter("lastQuoteTo", e.target.value)} style={{ ...ctl, width: 140 }} />
              </div>
            </Field>
            <Field label="Fecha última operación">
              <div style={{ display: "flex", gap: 6 }}>
                <input type="date" value={f.lastOpFrom} onChange={e => setFilter("lastOpFrom", e.target.value)} style={{ ...ctl, width: 140 }} />
                <input type="date" value={f.lastOpTo} onChange={e => setFilter("lastOpTo", e.target.value)} style={{ ...ctl, width: 140 }} />
              </div>
            </Field>
            <Field label="Riesgo / Actividad">
              <div style={{ display: "flex", gap: 6 }}>
                <button onClick={() => setFilter("riesgo", !f.riesgo)} className="pill" style={chipToggle(f.riesgo, "var(--reject)")}>⚠ En riesgo</button>
                <button onClick={() => setFilter("nunca", !f.nunca)} className="pill" style={chipToggle(f.nunca, "var(--blue)")}>Nunca operó</button>
              </div>
            </Field>
          </div>
        </div>
      )}

      {/* Chips de filtros aplicados */}
      {chips.length > 0 && (
        <div style={{ display: "flex", gap: 7, marginBottom: 12, flexWrap: "wrap", alignItems: "center" }}>
          {chips.map(c => (
            <button key={c.key} onClick={c.clear} className="pill" title="Quitar filtro" style={{ display: "flex", alignItems: "center", gap: 6, height: 28, borderRadius: 8, padding: "0 8px 0 11px", fontSize: 12, fontWeight: 700, background: "var(--blue-tint)", color: "var(--blue)", border: "1px solid var(--blue-soft)" }}>
              {c.label}<Icon name="x" size={12} strokeWidth={2.6} />
            </button>
          ))}
          <button onClick={clearFilters} style={{ fontSize: 12, fontWeight: 700, color: "var(--muted)" }}>Limpiar todo</button>
        </div>
      )}

      {pinnedCount > 0 && (
        <div style={{ display: "flex", alignItems: "center", gap: 7, margin: "0 0 10px 2px", fontSize: 12, color: "var(--muted)" }}>
          <Icon name="bookmark" size={13} strokeWidth={2} style={{ color: "var(--gold-600)" }} />
          {pinnedCount} {pinnedCount === 1 ? "cliente fijado" : "clientes fijados"} arriba
        </div>
      )}

      <div className="card" style={{ overflow: "visible" }}>
        <div style={{ display: "grid", gridTemplateColumns: gridCols, padding: "12px 16px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)", gap: 9 }}>
          <span />
          {colObjs.map(col => {
            const sk = ROSTER_COL_SORT[col.key];
            const isActive = sk && sort === sk;
            return (
              <button key={col.key} disabled={!sk}
                onClick={() => { if (!sk) return; if (sort === sk) setSortDir(d => d === "asc" ? "desc" : "asc"); else { setSort(sk); setSortDir(col.key === "cliente" ? "asc" : "desc"); } }}
                className="eyebrow" style={{ fontSize: 10.5, textAlign: "left", display: "flex", alignItems: "center", gap: 4, cursor: sk ? "pointer" : "default", color: isActive ? "var(--ink-2)" : undefined }}>
                {col.label}{isActive && <Icon name={sortDir === "asc" ? "arrowUp" : "arrowDn"} size={11} strokeWidth={2.4} />}
              </button>
            );
          })}
          <span />
        </div>
        {rows.length === 0 && (
          <div style={{ padding: "34px 20px", textAlign: "center", color: "var(--muted)", fontSize: 13.5 }}>Sin clientes para esta combinación de filtros.</div>
        )}
        {pageRows.map((c, i) => {
          const pinned = window.KYO.isClientPinned(c.cu);
          return (
          <div key={c.cu} role="button" tabIndex={0} onClick={() => navigate("clients", { cu: c.cu })}
            onKeyDown={e => { if (e.key === "Enter") navigate("clients", { cu: c.cu }); }} style={{
            display: "grid", gridTemplateColumns: gridCols, alignItems: "center", width: "100%", textAlign: "left", cursor: "pointer", gap: 9,
            padding: "11px 16px", borderBottom: i < pageRows.length - 1 ? "1px solid var(--line-2)" : "none", transition: "background .12s",
            background: pinned ? "color-mix(in srgb, var(--gold-600) 5%, transparent)" : "transparent" }}
            onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = pinned ? "color-mix(in srgb, var(--gold-600) 5%, transparent)" : "transparent"}>
            <button onClick={e => togglePin(e, c.cu)} title={pinned ? "Quitar de fijados" : "Fijar cliente"} style={{
              display: "grid", placeItems: "center", width: 26, height: 26, borderRadius: 7,
              color: pinned ? "var(--gold-600)" : "var(--muted-2)", background: pinned ? "var(--gold-soft)" : "transparent" }}>
              <Icon name="bookmark" size={15} strokeWidth={pinned ? 2.4 : 1.8} style={pinned ? { fill: "var(--gold-600)" } : undefined} />
            </button>
            {colObjs.map(col => <div key={col.key} style={{ minWidth: 0 }}>{renderCell(col.key, c)}</div>)}
            <div style={{ position: "relative", display: "grid", placeItems: "center" }} onClick={stop}>
              <button title="Acciones" onClick={(e) => { stop(e); setOpenMenuCu(openMenuCu === c.cu ? null : c.cu); }}
                style={{ width: 28, height: 28, borderRadius: 7, display: "grid", placeItems: "center", color: "var(--muted)", fontSize: 19, lineHeight: 1, fontWeight: 700 }}>⋯</button>
              {openMenuCu === c.cu && (
                <div style={{ position: "absolute", top: 30, right: 0, zIndex: 40, width: 188, ...panelStyle, padding: 5 }}>
                  {[
                    { ic: "external", label: "Ver detalle",       fn: () => navigate("clients", { cu: c.cu }) },
                    { ic: "history",  label: "Ver en Calendario",  fn: () => { try { sessionStorage.setItem("kyo_calendar_pending_query", c.cu); } catch (e) {} navigate("calendar"); } },
                    { ic: "download", label: "Exportar cliente",   fn: () => downloadRosterExcel(colObjs, [c], fmt, "cliente_" + rosterSlug(c.name || c.cu) + "_" + new Date().toISOString().slice(0, 10)) },
                    { ic: "note",     label: "Crear seguimiento",  fn: () => navigate("clients", { cu: c.cu, seguimiento: true }) },
                  ].map(it => (
                    <button key={it.label} onClick={() => { setOpenMenuCu(null); it.fn(); }} style={{ display: "flex", alignItems: "center", gap: 9, width: "100%", textAlign: "left", padding: "7px 9px", borderRadius: 7, fontSize: 12.5, color: "var(--ink-2)" }}
                      onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                      <Icon name={it.ic} size={14} strokeWidth={2} style={{ color: "var(--muted)" }} />{it.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
          );
        })}
      </div>

      {totalPages > 1 && (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 12, marginTop: 16, fontSize: 13 }}>
          <button onClick={() => setPage(p => Math.max(0, p - 1))} disabled={safePage === 0}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontWeight: 600, color: safePage === 0 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronL" size={14} strokeWidth={2} />
          </button>
          <span style={{ color: "var(--muted)" }}>
            {safePage * ROSTER_PAGE_SIZE + 1}–{Math.min((safePage + 1) * ROSTER_PAGE_SIZE, rows.length)} de {rows.length.toLocaleString()}
          </span>
          <button onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={safePage >= totalPages - 1}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontWeight: 600, color: safePage >= totalPages - 1 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronR" size={14} strokeWidth={2} />
          </button>
        </div>
      )}
    </div>
  );
}

/* =========================== FEATURED HOY =========================== */

/* Rango horario habitual de operación (07:00–19:00) con la hora pico resaltada. */
function HourRangeBar({ hourHistogram, peakHour }) {
  const hours = Array.from({ length: 13 }, (_, i) => i + 7); // 7..19
  const hist = hourHistogram || [];
  const max = Math.max(1, ...hours.map(h => hist[h] || 0));
  const hasSignal = peakHour != null && hours.some(h => (hist[h] || 0) > 0);
  if (!hasSignal) {
    return <div style={{ fontSize: 10.5, color: "var(--muted-2)", textAlign: "center", padding: "6px 0" }}>Sin registro horario en el histórico</div>;
  }
  return (
    <div>
      <div style={{ display: "flex", gap: 2, alignItems: "flex-end", height: 26 }}>
        {hours.map(h => {
          const v = hist[h] || 0;
          const isPeak = h === peakHour;
          return <div key={h} title={`${h}:00 — ${v} ops`} style={{
            flex: 1, height: Math.max(3, (v / max) * 24),
            borderRadius: 2,
            background: isPeak ? "var(--gold-600)" : v > 0 ? "var(--blue)" : "var(--surface-3)",
            opacity: isPeak ? 1 : v > 0 ? 0.55 : 1,
          }} />;
        })}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 8.5, color: "var(--muted-2)", marginTop: 2 }}>
        <span>7h</span>
        <span style={{ color: "var(--gold-600)", fontWeight: 800 }}>{peakHour != null ? "pico " + peakHour + ":00" : ""}</span>
        <span>19h</span>
      </div>
    </div>
  );
}

function isoLocal(d) {
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}
const WD_LABELS = ["Lun", "Mar", "Mié", "Jue", "Vie"];

/* Bloque Featured del perfil: probabilidad de hoy + rango horario + actividad. */
function ClientFeaturedCard({ c }) {
  const { fmt } = window.KYO;
  const [row, setRow] = useStateCl(null);
  useEffectCl(() => {
    let cancelled = false;
    window.KYO.loadFeatured("day")
      .then(d => { if (!cancelled) setRow((d.clients || []).find(x => x.cu === c.cu) || null); })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [c.cu]);
  const act = c.activity;
  if (!row && !act) return null;
  const pct = row ? Math.round((row.probability || 0) * 100) : null;
  const probCol = pct == null ? "var(--muted)" : pct >= 65 ? "var(--green-700)" : pct >= 40 ? "var(--gold-600)" : "var(--muted)";
  return (
    <div className="card" style={{ padding: 22 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="sparkles" size={17} strokeWidth={2} style={{ color: "var(--gold-600)" }} />Featured hoy
        </h3>
      </div>
      {row && (
        <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 12 }}>
          <span className="mono" style={{ fontSize: 34, fontWeight: 800, letterSpacing: "-0.02em", color: probCol }}>{pct}%</span>
          <div style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.45 }}>
            probabilidad de operar hoy · monto estimado <b className="mono" style={{ color: "var(--ink-2)" }}>{fmt.usd(row.amountUsd || 0)}</b> · {row.opsHist} ops. históricas
          </div>
        </div>
      )}
      {act && (
        <div style={{ borderTop: "1px solid var(--line-2)", paddingTop: 12, display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
            <span style={{ fontSize: 12, color: "var(--muted)", fontWeight: 700 }}>Actividad 12M</span>
            <ActivityHeatmap activity={act} size={11} />
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10, fontSize: 11.5 }}>
            <div><span style={{ color: "var(--muted)" }}>Spread mín</span><div className="mono" style={{ fontWeight: 700 }}>{act.spreadMin?.bps ?? "—"} bps</div></div>
            <div><span style={{ color: "var(--muted)" }}>Promedio</span><div className="mono" style={{ fontWeight: 700 }}>{act.spreadAvg?.bps ?? "—"} bps</div></div>
            <div><span style={{ color: "var(--muted)" }}>Máximo</span><div className="mono" style={{ fontWeight: 700 }}>{act.spreadMax?.bps ?? "—"} bps</div></div>
          </div>
          {act.risk && <div style={{ padding: "8px 11px", borderRadius: 9, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 11.5, fontWeight: 600 }}>⚠ {act.riskReason}</div>}
        </div>
      )}
    </div>
  );
}

/* Pronóstico por día del cliente: heatmap con la probabilidad de que ESTE
   cliente opere cada día hábil (modelo LogReg+GB). Toggle semana/mes, navegable
   a fechas futuras — siempre del mismo cliente. */
function clientForecastTone(probability) {
  if (probability == null) {
    return {
      background: "var(--surface-2)",
      color: "var(--muted-2)",
      border: "var(--line-2)",
      label: "Sin dato",
    };
  }
  const p = Math.max(0, Math.min(1, Number(probability) || 0));
  if (p < 0.40) {
    return {
      background: "#FADADA",
      color: "#8F2020",
      border: "#E9A9A9",
      label: "Baja",
    };
  }
  if (p < 0.70) {
    return {
      background: "#FCE9A9",
      color: "#765A08",
      border: "#E2C65F",
      label: "Media",
    };
  }
  return {
    background: "#CBEBD3",
    color: "#176333",
    border: "#88C99A",
    label: "Alta",
  };
}

function ClientForecastCalendar({ c, navigate, viewParams }) {
  const { fmt } = window.KYO;
  const [view, setView] = useStateCl("month"); // "week" | "month"
  const [anchor, setAnchor] = useStateCl(() => isoLocal(new Date()));
  const [data, setData] = useStateCl(null);
  const [loading, setLoading] = useStateCl(true);
  const [error, setError] = useStateCl("");

  useEffectCl(() => {
    setView(["week", "month"].includes(viewParams?.forecast) ? viewParams.forecast : "month");
    if (/^\d{4}-\d{2}-\d{2}$/.test(String(viewParams?.forecastDate || ""))) setAnchor(viewParams.forecastDate);
  }, [viewParams?.forecast, viewParams?.forecastDate, c.cu]);

  useEffectCl(() => {
    let cancelled = false; setLoading(true);
    window.KYO.loadClientCalendar(c.cu, view, anchor)
      .then(d => { if (!cancelled) { setData(d); setError(d && d.demo ? "El pronóstico requiere un libro cargado (Excel)." : ""); } })
      .catch(e => { if (!cancelled) setError(e.message || "Pronóstico no disponible."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [c.cu, view, anchor]);

  const days = (data && data.days) || {};
  const todayIso = isoLocal(new Date());
  const routeForecast = (nextView, nextAnchor) => navigate("clients", { ...viewParams, cu: c.cu, forecast: nextView, forecastDate: nextAnchor });
  const shift = (deltaDays) => { const d = new Date(anchor + "T00:00:00"); d.setDate(d.getDate() + deltaDays); routeForecast(view, isoLocal(d)); };
  const shiftMonth = (delta) => { const d = new Date(anchor + "T00:00:00"); d.setMonth(d.getMonth() + delta, 1); routeForecast(view, isoLocal(d)); };
  const goToday = () => routeForecast(view, todayIso);

  // Estructura de días según la vista
  const a = new Date(anchor + "T00:00:00");
  const month = a.getMonth();
  const weekMon = (() => { const d = new Date(a); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d; })();
  let weeks = [];
  if (view === "week") {
    const wk = []; for (let i = 0; i < 5; i++) { const d = new Date(weekMon); d.setDate(weekMon.getDate() + i); wk.push(d); }
    weeks = [wk];
  } else {
    const first = new Date(a.getFullYear(), month, 1);
    const mon = new Date(first); mon.setDate(first.getDate() - ((first.getDay() + 6) % 7));
    const last = new Date(a.getFullYear(), month + 1, 0);
    let cur = new Date(mon);
    while (cur <= last) { const w = []; for (let i = 0; i < 5; i++) { const d = new Date(cur); d.setDate(cur.getDate() + i); w.push(d); } weeks.push(w); cur.setDate(cur.getDate() + 7); }
  }
  const weekFri = (() => { const d = new Date(weekMon); d.setDate(d.getDate() + 4); return d; })();
  const title = view === "week" ? (fmt.date(isoLocal(weekMon)) + " — " + fmt.date(isoLocal(weekFri))) : fmt.monthYear(anchor.slice(0, 7));

  const cellBg = (p) => clientForecastTone(p).background;
  const cellFg = (p) => clientForecastTone(p).color;
  const cellBorder = (p) => clientForecastTone(p).border;
  const navBtn = { display: "grid", placeItems: "center", width: 30, height: 30, borderRadius: 8, border: "1px solid var(--line)", background: "var(--surface)", color: "var(--ink-2)" };
  const segBtn = (on) => ({ padding: "4px 11px", fontSize: 11.5, fontWeight: 700, borderRadius: 7, cursor: "pointer", color: on ? "#fff" : "var(--ink-2)", background: on ? "var(--gold-600)" : "var(--surface)", border: "1px solid " + (on ? "var(--gold-600)" : "var(--line)") });
  const inView = (d) => view === "week" ? true : d.getMonth() === month;

  return (
    <div className="card" style={{ padding: 22 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12, gap: 10, flexWrap: "wrap" }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="calendar" size={17} strokeWidth={2} style={{ color: "var(--gold-600)" }} />Pronóstico de operación
        </h3>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <div style={{ display: "flex", gap: 4, marginRight: 4 }}>
            <button onClick={() => routeForecast("week", anchor)} style={segBtn(view === "week")}>Semana</button>
            <button onClick={() => routeForecast("month", anchor)} style={segBtn(view === "month")}>Mes</button>
          </div>
          <button onClick={() => view === "week" ? shift(-7) : shiftMonth(-1)} style={navBtn} title="Anterior"><Icon name="chevronL" size={14} strokeWidth={2.2} /></button>
          <button onClick={goToday} style={{ ...navBtn, width: "auto", padding: "0 10px", fontSize: 12, fontWeight: 700, color: "var(--green-700)", background: "var(--green-soft)", border: "1px solid color-mix(in srgb, var(--green-700) 22%, #fff)" }}>Hoy</button>
          <button onClick={() => view === "week" ? shift(7) : shiftMonth(1)} style={navBtn} title="Siguiente"><Icon name="chevronR" size={14} strokeWidth={2.2} /></button>
        </div>
      </div>
      <div style={{ fontSize: 13, fontWeight: 800, textTransform: "capitalize", marginBottom: 10 }}>{title}</div>
      {error && <div style={{ padding: "9px 12px", borderRadius: 9, background: "var(--surface-2)", color: "var(--muted)", fontSize: 12 }}>{error}</div>}
      {loading && !error && <div style={{ padding: 14, fontSize: 12.5, color: "var(--muted)" }}>Calculando probabilidades…</div>}
      {!loading && !error && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 5, marginBottom: 5 }}>
            {WD_LABELS.map(w => <div key={w} className="eyebrow" style={{ fontSize: 9.5, textAlign: "center" }}>{w}</div>)}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
            {weeks.map((wk, wi) => (
              <div key={wi} style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 5 }}>
                {wk.map(d => {
                  const iso = isoLocal(d);
                  const vis = inView(d);
                  const p = vis ? (iso in days ? days[iso] : null) : null;
                  const pct = p == null ? null : Math.round(p * 100);
                  const isToday = iso === todayIso;
                  const isPeak = data && iso === data.peakDay;
                  return (
                    <div key={iso} title={vis ? (fmt.date(iso) + (pct != null ? " · " + pct + "%" : " · sin dato")) : ""}
                      style={{ aspectRatio: view === "week" ? "auto" : "1 / 1", minHeight: view === "week" ? 84 : undefined, borderRadius: 8, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 2, padding: view === "week" ? "8px 4px" : 0,
                        background: vis ? cellBg(p) : "transparent",
                        border: isPeak ? "2px solid var(--gold-600)" : isToday ? "2px solid var(--green-700)" : "1px solid " + (vis ? cellBorder(p) : "var(--line-2)"),
                        opacity: vis ? 1 : 0.25 }}>
                      <span style={{ fontSize: view === "week" ? 13 : 10.5, fontWeight: 700, color: vis ? cellFg(p) : "var(--muted-2)" }}>{d.getDate()}</span>
                      {vis && pct != null && <span className="mono" style={{ fontSize: view === "week" ? 13 : 9.5, fontWeight: 800, color: cellFg(p) }}>{pct}%</span>}
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 12, gap: 10, flexWrap: "wrap" }}>
            {data && data.peakDay
              ? <span style={{ fontSize: 11.5, color: "var(--muted)" }}>Día más probable: <b style={{ color: "var(--gold-600)" }}>{fmt.date(data.peakDay)}</b> ({Math.round((data.peakProb || 0) * 100)}%)</span>
              : <span style={{ fontSize: 11.5, color: "var(--muted-2)" }}>Sin historial suficiente {view === "week" ? "esta semana" : "este mes"}.</span>}
            <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 10.5, color: "var(--muted)", flexWrap: "wrap" }}>
              {[
                { p: 0.20, text: "Baja <40%" },
                { p: 0.50, text: "Media 40–69%" },
                { p: 0.80, text: "Alta ≥70%" },
              ].map(item => (
                <span key={item.text} style={{ display: "inline-flex", alignItems: "center", gap: 4, fontWeight: 700, color: cellFg(item.p) }}>
                  <span style={{ width: 12, height: 12, borderRadius: 3, background: cellBg(item.p), border: "1px solid " + cellBorder(item.p) }} />
                  {item.text}
                </span>
              ))}
            </span>
          </div>
        </>
      )}
    </div>
  );
}

/* =========================== PROFILE SUB-COMPONENTS =========================== */
function ScoreGrid({ c }) {
  const items = [
    { k: "price", label: "Sensibilidad al precio", col: "var(--reject)", hint: "Reacción al spread" },
    { k: "rel", label: "Profundidad de relación", col: "var(--green-700)", hint: "Estabilidad del vínculo" },
    { k: "soph", label: "Sofisticación", col: "var(--blue)", hint: "Uso de coberturas" },
    { k: "urg", label: "Urgencia", col: "var(--gold-600)", hint: "Sensibilidad al tiempo" },
    { k: "neg", label: "Intensidad de negociación", col: "#6B5BD2", hint: "Frecuencia de contraoferta" },
    { k: "risk", label: "Apetito de riesgo", col: "#0E7C86", hint: "Comportamiento ante volatilidad" },
  ];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "18px 28px" }}>
      {items.map(it => <ScoreBar key={it.k} value={c.scores[it.k]} color={it.col} label={it.label} hint={it.hint} />)}
    </div>
  );
}

function SpreadGauge({ c, activity }) {
  const act = activity || c.activity;
  if (act?.selectedPair && act?.spreadAvg?.bps == null) {
    return <div style={{ padding: "18px", border: "1px dashed var(--line)", borderRadius: 10, background: "var(--surface-2)", color: "var(--muted)", fontSize: 12, lineHeight: 1.5 }}>Sin spread económico válido para {act.selectedPair}. Sus operaciones siguen contando en volumen y ROF, pero las filas excluidas por calidad no se usan para construir el rango.</div>;
  }
  const mn = act?.spreadMin?.bps ?? Math.max(1, c.stats.medianAccepted - 6);
  const med = act?.spreadMedian?.bps ?? act?.spreadAvg?.bps ?? c.stats.medianAccepted;
  const pairScoped = !!act?.selectedPair;
  const thr = pairScoped
    ? Math.max(Number(med) + 2, Number(act?.spreadAvg?.bps ?? med) + 1.5)
    : c.stats.spreadThreshold;
  const mx = act?.spreadMax?.bps ?? thr + 2;
  // El umbral (rechazo estadístico) y el máximo histórico se calculan por
  // caminos distintos, así que su orden no está garantizado: en varios perfiles
  // el umbral supera al máximo. Ordenamos los dos límites altos para que las
  // zonas nunca tengan ancho negativo ni el marcador quede fuera de escala.
  const hiLo = Math.min(thr, mx);
  const hiHi = Math.max(thr, mx);
  const floor = Math.max(0, mn - 1);
  const ceil = hiHi + 1;
  const span = ceil - floor || 1;
  const pct = v => Math.max(0, Math.min(100, ((v - floor) / span) * 100));

  const goldTo = Math.max(med, hiLo);
  const zones = [
    { from: mn, to: med, color: "var(--green-soft)", label: null },
    { from: med, to: goldTo, color: "var(--gold-soft)", label: null },
    { from: goldTo, to: hiHi, color: "var(--reject-soft)", label: null },
  ];
  const markers = [
    { v: mn, label: "Mín", color: "var(--green-700)", pos: "top" },
    { v: med, label: "Mediana", color: "var(--ink)", pos: "bottom" },
    { v: thr, label: "Umbral", color: "var(--reject)", pos: "top" },
    { v: mx, label: "Máx", color: "var(--gold-600)", pos: "bottom" },
  ];

  return (
    <div style={{ padding: "10px 0 0" }}>
      {/* Track */}
      <div style={{ position: "relative", height: 18, margin: "24px 0 28px" }}>
        {/* base track */}
        <div style={{ position: "absolute", left: 0, right: 0, top: 6, height: 7, borderRadius: 99, background: "var(--surface-3)" }} />
        {/* colored zones */}
        {zones.map((z, i) => (
          <div key={i} style={{
            position: "absolute", top: 6, height: 7, borderRadius: i === 0 ? "99px 0 0 99px" : i === zones.length - 1 ? "0 99px 99px 0" : 0,
            left: pct(z.from) + "%", width: (pct(z.to) - pct(z.from)) + "%", background: z.color,
            border: "none",
          }} />
        ))}
        {/* markers */}
        {markers.map((mk, i) => (
          <div key={i} style={{ position: "absolute", left: `calc(${pct(mk.v)}% - 5px)`, top: 2 }}>
            <div style={{ width: 10, height: 14, borderRadius: 99, background: mk.color, boxShadow: "0 1px 4px rgba(0,0,0,.15)" }} />
            <div style={{
              position: "absolute", [mk.pos === "top" ? "bottom" : "top"]: "calc(100% + 3px)",
              left: "50%", transform: "translateX(-50%)", whiteSpace: "nowrap", textAlign: "center",
            }}>
              <div className="mono" style={{ fontSize: 11.5, fontWeight: 800, color: mk.color }}>{mk.v}</div>
              <div style={{ fontSize: 9.5, color: "var(--muted)", fontWeight: 600 }}>{mk.label}</div>
            </div>
          </div>
        ))}
      </div>

      {/* Legend */}
      <div style={{ display: "flex", gap: 14, justifyContent: "center", marginTop: 6 }}>
        {[["var(--green-soft)", "var(--green-700)", "Zona óptima"],
          ["var(--gold-soft)", "var(--gold-600)", "Zona de presión"],
          ["var(--reject-soft)", "var(--reject)", "Zona de riesgo"]].map(([bg, col, lbl]) => (
          <span key={lbl} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11, color: col }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, background: bg, border: `1px solid ${col}`, display: "inline-block" }} />{lbl}
          </span>
        ))}
      </div>

      {/* Stats row */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: 8, marginTop: 18 }}>
        {[["Mínimo", mn + " bps", "var(--green-700)"], ["Mediana", med + " bps", "var(--ink)"], ["Umbral", thr + " bps", "var(--reject)"], ["Máximo", mx + " bps", "var(--gold-600)"]].map(([l, v, col]) => (
          <div key={l} style={{ textAlign: "center", padding: "9px 6px", borderRadius: 10, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
            <div style={{ fontSize: 10, color: "var(--muted)", fontWeight: 600, marginBottom: 3 }}>{l}</div>
            <div className="mono" style={{ fontSize: 14, fontWeight: 800, color: col }}>{v}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

/* Gráfico de barras: volumen mensual 12M — interactivo */
function MonthlyVolumeChart({ activity }) {
  const fmt = window.KYO.fmt;
  const monthly = activity?.monthly || [];
  const [hovered, setHovered] = useStateCl(null);
  if (!monthly.length) return null;
  const maxVol = Math.max(...monthly.map(m => m.volumeUsd || 0), 1);
  const hm = hovered != null ? monthly[hovered] : null;
  return (
    <div>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 3, height: 80, position: "relative" }}>
        {monthly.map((m, i) => {
          const h = m.volumeUsd > 0 ? Math.max(4, Math.round((m.volumeUsd / maxVol) * 70)) : 2;
          const isHov = hovered === i;
          const isLast = i === monthly.length - 1;
          const bg = m.active
            ? (isLast ? "var(--green-700)" : "var(--green)")
            : "var(--surface-3)";
          return (
            <div key={m.month} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 2, position: "relative" }}
              onMouseEnter={() => setHovered(i)} onMouseLeave={() => setHovered(null)}>
              {isHov && m.active && (
                <div style={{
                  position: "absolute", bottom: "calc(100% + 6px)", left: "50%", transform: "translateX(-50%)",
                  background: "var(--ink)", color: "#fff", borderRadius: 8, padding: "6px 10px",
                  fontSize: 11, fontWeight: 700, whiteSpace: "nowrap", zIndex: 10, lineHeight: 1.4,
                  boxShadow: "0 4px 12px rgba(0,0,0,.2)",
                }}>
                  <div>{m.label} {m.month.slice(0, 4)}</div>
                  <div className="mono" style={{ fontSize: 12, color: "var(--green)", marginTop: 2 }}>{fmt.usd(m.volumeUsd)}</div>
                  <div style={{ fontSize: 10, color: "#aaa", marginTop: 1 }}>{m.ops} {m.ops === 1 ? "operación" : "operaciones"}</div>
                </div>
              )}
              <div style={{
                width: "100%", height: h, borderRadius: "4px 4px 1px 1px",
                background: bg,
                opacity: isHov ? 1 : m.active ? 0.75 + (m.volumeUsd / maxVol) * 0.25 : 1,
                transform: isHov ? "scaleY(1.06)" : "none",
                transformOrigin: "bottom",
                transition: "height .3s, opacity .15s, transform .15s",
                outline: isHov ? "2px solid var(--green-700)" : "none",
                outlineOffset: 1,
              }} />
              <span style={{ fontSize: 7, color: m.active ? (isHov ? "var(--green-700)" : "var(--muted)") : "var(--muted-2)", fontWeight: m.active && isHov ? 800 : 400, lineHeight: 1 }}>{m.label}</span>
            </div>
          );
        })}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 6, fontSize: 10.5, color: "var(--muted)" }}>
        <span>{monthly[0]?.label} {monthly[0]?.month.slice(0, 4)}</span>
        <span className="mono" style={{ fontWeight: 600, color: "var(--ink-2)" }}>{fmt.usd(activity.volumeUsd)} · 12M</span>
        <span>{monthly[monthly.length - 1]?.label} {monthly[monthly.length - 1]?.month.slice(0, 4)}</span>
      </div>
    </div>
  );
}

function clientQuotePair(q) {
  const raw = String((q && (q.pair || q.moneda)) || "").trim().toUpperCase();
  if (raw.includes("/")) return raw;
  const currency = String((q && q.currency) || raw || "USD").trim().toUpperCase();
  return window.KYO.fx?.currency ? window.KYO.fx.currency(currency).pair : (currency === "USD" ? "USD/PEN" : currency);
}

function clientActivityForPair(c, pair) {
  const base = c?.activity || {};
  const normalized = String(pair || "USD/PEN").trim().toUpperCase();
  const stored = base.spreadsByPair && base.spreadsByPair[normalized];
  if (normalized === "USD/PEN" && !stored) return { ...base, selectedPair: normalized };
  const emptySeries = rows => (rows || []).map(row => ({ ...row, active: false, ops: 0, volumeUsd: 0, volumeDiv: null, rofPen: 0, spreadAvgBps: null }));
  const empty = {
    monthly: emptySeries(base.monthly), annualMonthly: emptySeries(base.annualMonthly),
    comparisonYears: base.comparisonYears || [], activeMonths12m: 0, operatedMonths: [],
    totalOps: 0, firstOp: null, lastOp: null, monthsSinceLast: null, risk: false, riskReason: "",
    spreadMin: { bps: null }, spreadMedian: { bps: null }, spreadAvg: { bps: null }, spreadMax: { bps: null },
    spreadMin3m: { bps: null }, spreadAvg3m: { bps: null }, spreadMax3m: { bps: null },
    operations: 0, operations3m: 0, volumeUsd: 0, volumeDiv: null, volumePen: null,
    volumeUsd3m: 0, totalRevenue: 0, totalRevenue3m: 0, totalRofPen: 0, totalRofPen3m: 0,
    compraOps: 0, ventaOps: 0,
  };
  return { ...base, ...empty, ...(stored || {}), selectedPair: normalized };
}

function clientPairOptions(c, requestedPair) {
  const available = new Set();
  Object.keys(c?.activity?.spreadsByPair || {}).forEach(pair => available.add(String(pair).toUpperCase()));
  (c?.quotes || []).forEach(q => available.add(clientQuotePair(q)));
  if (c?.pair) available.add(String(c.pair).toUpperCase());
  if (requestedPair) available.add(String(requestedPair).toUpperCase());
  if (!available.size) available.add("USD/PEN");
  const catalog = window.KYO.fx?.currencies || [];
  return [...available].filter(Boolean).map(pair => {
    const meta = window.KYO.fx?.currency ? window.KYO.fx.currency(pair) : null;
    return { pair, currency: meta?.currency || pair.split("/")[0], label: meta?.pair === pair ? meta.label : pair };
  }).sort((a, b) => {
    const ai = catalog.findIndex(item => item.pair === a.pair), bi = catalog.findIndex(item => item.pair === b.pair);
    if (ai >= 0 || bi >= 0) return (ai < 0 ? 999 : ai) - (bi < 0 ? 999 : bi);
    return a.pair.localeCompare(b.pair);
  });
}

function clientCompactNative(value, currency) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return new Intl.NumberFormat("es-PE", { notation: "compact", maximumFractionDigits: 1 }).format(number) + " " + currency;
}

function ClientPairSelector({ options, value, onChange }) {
  return (
    <label style={{ display: "flex", alignItems: "center", gap: 9, minWidth: 0 }}>
      <span className="eyebrow" style={{ fontSize: 9.5, whiteSpace: "nowrap" }}>Vista de moneda</span>
      <select value={value} onChange={e => onChange(e.target.value)} style={{ minWidth: 190, height: 36, border: "1px solid var(--line)", borderRadius: 9, background: "var(--surface)", color: "var(--ink)", padding: "0 32px 0 11px", fontSize: 12.5, fontWeight: 750 }}>
        {options.map(option => <option key={option.pair} value={option.pair}>{option.label}</option>)}
      </select>
    </label>
  );
}

function ClientAnnualComparison({ activity }) {
  const Comparison = window.SimAnnualComparison;
  if (Comparison) return <Comparison activity={activity} />;
  return <MonthlyVolumeChart activity={activity} />;
}

function ClientPairSpreadStats({ activity, pair }) {
  const Stat = ({ label, value, color }) => <div style={{ textAlign: "center", padding: "10px 8px", borderRadius: 10, background: "var(--surface-2)", border: "1px solid var(--line)" }}><div className="eyebrow" style={{ fontSize: 8.5 }}>{label}</div><div className="mono" style={{ marginTop: 4, fontSize: 14, fontWeight: 850, color }}>{value?.bps != null ? value.bps.toFixed(1) + " bps" : "—"}</div></div>;
  return <div>
    <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 8 }}>Histórico Spot · {pair}</div>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 8 }}><Stat label="Mínimo" value={activity?.spreadMin} color="var(--green-700)" /><Stat label="Promedio" value={activity?.spreadAvg} color="var(--ink)" /><Stat label="Máximo" value={activity?.spreadMax} color="var(--gold-600)" /></div>
    <div className="eyebrow" style={{ fontSize: 9.5, color: "var(--blue)", margin: "13px 0 8px" }}>Últimos 3 meses · {pair}</div>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 8 }}><Stat label="Mínimo" value={activity?.spreadMin3m} color="var(--green-700)" /><Stat label="Promedio" value={activity?.spreadAvg3m} color="var(--ink)" /><Stat label="Máximo" value={activity?.spreadMax3m} color="var(--gold-600)" /></div>
  </div>;
}

function ClientPairOperations({ c, pair, limit = 8 }) {
  const { fmt } = window.KYO;
  const [remoteRows, setRemoteRows] = useStateCl(null);
  useEffectCl(() => {
    let cancelled = false;
    const params = new URLSearchParams({ cu: String(c?.cu || ""), moneda: pair, limit: "200" });
    if (pair !== "USD/PEN") { params.set("all_channels", "true"); params.set("canal", "OA"); }
    setRemoteRows(null);
    fetch("/api/operations?" + params.toString()).then(response => response.ok ? response.json() : Promise.reject())
      .then(data => { if (!cancelled) setRemoteRows(Array.isArray(data.operations) ? data.operations : []); })
      .catch(() => { if (!cancelled) setRemoteRows([]); });
    return () => { cancelled = true; };
  }, [c?.cu, pair]);
  const source = remoteRows && remoteRows.length ? remoteRows : (c?.quotes || []);
  const rows = [...source].filter(q => {
    if (clientQuotePair(q) !== pair) return false;
    const product = String(q.product || q.producto || "Spot").toLowerCase();
    return pair === "USD/PEN" || product === "spot" || product === "trading" || product === "divisas";
  }).sort((a, b) => String(b.fecha || b.date || "").localeCompare(String(a.fecha || a.date || ""))).slice(0, limit);
  if (remoteRows === null && !rows.length) return <div style={{ padding: 18, border: "1px dashed var(--line)", borderRadius: 10, color: "var(--muted)", fontSize: 12 }}>Cargando operaciones de {pair}…</div>;
  if (!rows.length) return <div style={{ padding: 18, border: "1px dashed var(--line)", borderRadius: 10, color: "var(--muted)", fontSize: 12 }}>No hay operaciones Spot visibles de {pair} en el detalle cargado.</div>;
  return <div style={{ overflowX: "auto", border: "1px solid var(--line)", borderRadius: 10 }}>
    <div style={{ minWidth: 720 }}>
      <div style={{ display: "grid", gridTemplateColumns: "105px 1fr 90px 120px 100px 80px", gap: 8, padding: "9px 11px", background: "var(--surface-2)", borderBottom: "1px solid var(--line)" }}>{["Fecha", "Producto", "Moneda", "Volumen", "ROF PEN", "Spread"].map(label => <span key={label} className="eyebrow" style={{ fontSize: 8.7 }}>{label}</span>)}</div>
      {rows.map((q, index) => {
        const spread = Number(q.spreadEconomic ?? q.spreadQuoted ?? q.spread);
        const volumeUsd = Number(q.volumeUSD ?? q.volumenUSD ?? q.volumen_usd ?? q.amountUsd);
        const volumeDiv = Number(q.volumeDIV ?? q.volumenDIV ?? q.volumen_div);
        const rof = Number(q.rofPen ?? q.rof_pen ?? q.rof);
        const meta = window.KYO.fx?.currency ? window.KYO.fx.currency(pair) : { currency: pair.split("/")[0] };
        return <div key={q.id || index} style={{ display: "grid", gridTemplateColumns: "105px 1fr 90px 120px 100px 80px", gap: 8, alignItems: "center", padding: "10px 11px", borderBottom: index < rows.length - 1 ? "1px solid var(--line-2)" : "none", fontSize: 11.5 }}>
          <span className="mono" style={{ color: "var(--muted)" }}>{fmt.date(q.fecha || q.date)}</span><strong>{q.product || q.producto || "Spot"} · {q.tipo || ""}</strong><span className="mono">{pair}</span><span className="mono" style={{ lineHeight: 1.3 }}>{Number.isFinite(volumeDiv) && volumeDiv > 0 && pair !== "USD/PEN" ? <>{clientCompactNative(volumeDiv, meta.currency)}<br /><small style={{ color: "var(--blue)", fontWeight: 750 }}>{Number.isFinite(volumeUsd) && volumeUsd > 0 ? fmt.usd(volumeUsd) + " USD" : "—"}</small></> : (Number.isFinite(volumeUsd) && volumeUsd > 0 ? fmt.usd(volumeUsd) + " USD" : "—")}</span><span className="mono" style={{ color: "var(--green-700)", fontWeight: 800 }}>{Number.isFinite(rof) ? fmt.sol(rof) : "—"}</span><span className="mono" style={{ fontWeight: 850 }}>{Number.isFinite(spread) && spread > 0 ? spread.toFixed(1) + " bps" : "—"}</span>
        </div>;
      })}
    </div>
  </div>;
}

function ClientCurrencySummaryCard({ c, options, pair, activity, onSelect, onOpen }) {
  const divisas = options.filter(option => option.pair !== "USD/PEN");
  return <div className="card" style={{ padding: 22 }}>
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}><h3 style={{ margin: 0, fontSize: 16 }}>Análisis de divisas</h3><button onClick={onOpen} style={{ fontSize: 11.5, fontWeight: 800, color: "var(--blue)" }}>Ver detalle →</button></div>
    <p style={{ margin: "6px 0 12px", fontSize: 11.5, color: "var(--muted)" }}>{divisas.length ? `${divisas.length} ${divisas.length === 1 ? "divisa operada" : "divisas operadas"}. Selecciona una para cambiar todo el resumen.` : "Este cliente no tiene divisas identificadas en el detalle."}</p>
    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 13 }}>{options.map(option => <button key={option.pair} onClick={() => onSelect(option.pair)} className="pill" style={{ padding: "5px 9px", fontSize: 10.5, fontWeight: 800, color: option.pair === pair ? "var(--green-700)" : "var(--muted)", background: option.pair === pair ? "var(--green-soft)" : "var(--surface-2)", border: "1px solid " + (option.pair === pair ? "var(--green)" : "var(--line)") }}>{option.pair}</button>)}</div>
    <ClientPairSpreadStats activity={activity} pair={pair} />
  </div>;
}

function ClientFxAnalysis({ c, options, pair, activity, onSelect, navigate }) {
  const divisas = options.filter(option => option.pair !== "USD/PEN");
  return <div className="fade-up" style={{ display: "flex", flexDirection: "column", gap: 18 }}>
    <div className="card" style={{ padding: 22 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}><div><h2 style={{ margin: 0, fontSize: 18 }}>Divisas del cliente</h2><p style={{ margin: "5px 0 0", fontSize: 12, color: "var(--muted)" }}>Actividad Spot separada por par. Divisas usa canal OA; USD/PEN conserva el universo comercial seleccionado. No mezcla Forward/NDF.</p></div><ClientPairSelector options={options} value={pair} onChange={onSelect} /></div>
      {!divisas.length && <div style={{ marginTop: 16, padding: 16, border: "1px dashed var(--line)", borderRadius: 10, color: "var(--muted)", fontSize: 12 }}>No se detectaron operaciones Spot en otras divisas para este cliente.</div>}
      {!!divisas.length && <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))", gap: 9, marginTop: 16 }}>{divisas.map(option => {
        const a = clientActivityForPair(c, option.pair);
        return <button key={option.pair} onClick={() => onSelect(option.pair)} style={{ textAlign: "left", padding: 12, borderRadius: 10, border: "1px solid " + (option.pair === pair ? "var(--green)" : "var(--line)"), background: option.pair === pair ? "var(--green-soft)" : "var(--surface-2)" }}><strong className="mono" style={{ display: "block", fontSize: 13 }}>{option.pair}</strong><span style={{ display: "block", marginTop: 5, fontSize: 10.5, color: "var(--muted)" }}>{a.totalOps || 0} ops · {window.KYO.fmt.usd(a.volumeUsd || 0)} · ROF {window.KYO.fmt.sol(a.totalRofPen || 0)}</span></button>;
      })}</div>}
    </div>
    <div style={{ display: "grid", gridTemplateColumns: "minmax(280px,.75fr) minmax(0,1.6fr)", gap: 18 }}>
      <div className="card" style={{ padding: 22 }}><ClientPairSpreadStats activity={activity} pair={pair} /></div>
      <div className="card" style={{ padding: 18 }}><h3 style={{ margin: "0 0 4px", fontSize: 15 }}>Comparativo anual · {pair}</h3><ClientAnnualComparison activity={activity} /></div>
    </div>
    <div className="card" style={{ padding: 22 }}><div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}><h3 style={{ margin: 0, fontSize: 15 }}>Últimas operaciones · {pair}{pair !== "USD/PEN" ? " · OA" : ""}</h3><button onClick={() => navigate("simulator", { cu: c.cu, currency: window.KYO.fx?.currency(pair).currency || pair })} style={{ color: "var(--green-700)", fontSize: 11.5, fontWeight: 800 }}>Abrir en Cotizador →</button></div><ClientPairOperations c={c} pair={pair} /></div>
  </div>;
}

function ProductMix({ c }) {
  const cols = { Spot: "var(--blue)", Forward: "var(--green)", Swap: "#6B5BD2", NDF: "var(--gold-600)", "Entrega total": "#0E7C86" };
  const entries = Object.entries(c.productMix).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
  return (
    <div>
      <div style={{ display: "flex", height: 12, borderRadius: 99, overflow: "hidden", marginBottom: 14 }}>
        {entries.map(([k, v]) => <div key={k} style={{ width: v + "%", background: cols[k] }} title={k + " " + v + "%"} />)}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
        {entries.map(([k, v]) => (
          <div key={k} style={{ display: "flex", alignItems: "center", gap: 9, fontSize: 13 }}>
            <span style={{ width: 9, height: 9, borderRadius: 3, background: cols[k] }} />
            <span style={{ flex: 1, color: "var(--ink-2)", fontWeight: 500 }}>{k}</span>
            <span className="mono" style={{ fontWeight: 700 }}>{v}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}

/* Spread + TC siempre juntos: TC real si la fila lo trae, implícito (≈, spot
   actual) si no. El desk piensa en ambos números a la vez. */
function SpreadTcCell({ spreadBps, tc, tipo, size = 12.5 }) {
  const fmt = window.KYO.fmt;
  const fx = window.KYO.fx;
  const hasSpread = Number.isFinite(Number(spreadBps));
  const real = Number(tc) > 0 ? Number(tc) : null;
  const implied = !real && hasSpread && fx ? fx.impliedTc(Number(spreadBps), tipo) : null;
  return (
    <div style={{ lineHeight: 1.25 }}>
      <span className="mono" style={{ fontSize: size, fontWeight: 600 }}>{hasSpread ? `${spreadBps} bps` : "—"}</span>
      <div className="mono" title={real ? "TC cotizado registrado" : "TC implícito con el spot actual"} style={{ fontSize: size - 1.5, color: real ? "var(--ink-2)" : "var(--muted)" }}>
        {real ? `TC ${fmt.tc(real)}` : implied ? `≈ ${fmt.tc(implied)}` : ""}
      </div>
    </div>
  );
}

function QuotesTable({ c }) {
  return (
    <div style={{ overflow: "hidden" }}>
      <div style={{ display: "grid", gridTemplateColumns: "96px 1.1fr .9fr .9fr .8fr 1fr", padding: "0 4px 10px", borderBottom: "1px solid var(--line)" }}>
        {["Fecha", "Producto", "Volumen", "Spread · TC", "Final", "Resultado"].map((h, i) => <span key={i} className="eyebrow" style={{ fontSize: 10 }}>{h}</span>)}
      </div>
      {c.quotes.map((q, i) => {
        const status = window.KYO.quoteStatus ? window.KYO.quoteStatus(q) : "Pendiente";
        const statusTone = status === "Rechazada" ? "var(--reject)" : status === "Pendiente" ? "var(--muted)" : "var(--accept)";
        const statusBg = status === "Rechazada" ? "var(--reject-soft)" : status === "Pendiente" ? "var(--surface-3)" : "var(--accept-soft)";
        return <div key={i} style={{ display: "grid", gridTemplateColumns: "96px 1.1fr .9fr .9fr .8fr 1fr", alignItems: "center", padding: "11px 4px", borderBottom: i < c.quotes.length - 1 ? "1px solid var(--line-2)" : "none" }}>
          <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{window.KYO.fmt.date(q.fecha || q.date)}</span>
          <span style={{ fontSize: 13, fontWeight: 600 }}>{q.product}</span>
          <span className="mono" style={{ fontSize: 12.5 }}>{window.KYO.fmt.usd(q.volumeUSD)}</span>
          <SpreadTcCell spreadBps={q.spreadQuoted} tc={q.tc} tipo={q.tipo} />
          <span className="mono" style={{ fontSize: 12.5, color: q.finalSpread ? "var(--ink)" : "var(--muted-2)" }}>{q.finalSpread ? q.finalSpread + " bps" : "—"}</span>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span className="pill" style={{ fontSize: 11.5, padding: "3px 9px", background: statusBg, color: statusTone }}>
              {status}
            </span>
            {q.counteroffer && <span title="Contraoferta" style={{ color: "#6B5BD2" }}><Icon name="scale" size={14} /></span>}
          </div>
        </div>;
      })}
    </div>
  );
}

/* ---- REJECTED QUOTES TAB ---- */
function RejectedQuotesTab({ c }) {
  const [showForm, setShowForm] = useStateCl(false);
  const [notes, setNotes] = useStateCl(c.rejectedQuoteNotes || []);
  const [formData, setFormData] = useStateCl({ date: "", product: c.stats.mainProduct, spreadQuoted: "", tc: "", reason: "", competitorSpread: "", counterSpread: "", volumeUSD: "", notes: "", trader: c.stats.mainTrader, tags: [] });
  const { PRODUCTS, REJECTION_REASONS, NOTE_TAGS, TRADERS, fmt } = window.KYO;

  const updateField = useCbCl((k, v) => setFormData(prev => ({ ...prev, [k]: v })), []);

  const handleSubmit = useCbCl(async () => {
    const payload = window.KYO.fx.completeQuote({
      fecha: formData.date || undefined,            // auto on server if empty
      cu: c.cu, cliente: c.name,
      producto: formData.product, moneda: c.pair, tipo: "Compra",
      volumen_usd: parseFloat(formData.volumeUSD) || c.stats.avgTicketUSD,
      spread: parseFloat(formData.spreadQuoted) || 0,
      tc: formData.tc ? parseFloat(formData.tc) : null,
      estado: "Rechazada", trader: formData.trader, canal: "Mesa de dinero",
      motivo_rechazo: formData.reason,
      spread_competidor: formData.competitorSpread ? parseFloat(formData.competitorSpread) : null,
      contraoferta: formData.counterSpread ? parseFloat(formData.counterSpread) : null,
      notas: formData.notes, source: "manual",
    });
    try {
      const resp = await fetch("/api/quotes", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!data.ok) throw new Error(data.error || "No se pudo guardar");
    } catch (e) {
      console.warn("[HE] guardar rechazo:", e.message);
    }
    const newNote = {
      id: "RN" + Date.now(),
      date: formData.date || "Hoy",
      product: formData.product,
      pair: c.pair,
      spreadQuoted: parseFloat(formData.spreadQuoted) || 0,
      reason: formData.reason,
      competitorSpread: formData.competitorSpread ? parseFloat(formData.competitorSpread) : null,
      counterSpread: formData.counterSpread ? parseFloat(formData.counterSpread) : null,
      volumeUSD: parseFloat(formData.volumeUSD) || c.stats.avgTicketUSD,
      notes: formData.notes,
      trader: formData.trader,
      tags: formData.tags,
    };
    setNotes(prev => [newNote, ...prev]);
    setShowForm(false);
    setFormData({ date: "", product: c.stats.mainProduct, spreadQuoted: "", reason: "", competitorSpread: "", counterSpread: "", volumeUSD: "", notes: "", trader: c.stats.mainTrader, tags: [] });
  }, [formData, c]);

  const tagColor = (tag) => {
    const m = { "Relación": "var(--green-700)", "Precio": "var(--reject)", "Competencia": "var(--negotiate)", "Urgencia": "var(--gold-600)", "Producto": "var(--blue)", "Negociación": "#6B5BD2", "Riesgo": "var(--reject)", "Oportunidad": "#0E7C86" };
    return m[tag] || "var(--muted)";
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div>
          <h3 style={{ margin: "0 0 4px", fontSize: 16, fontWeight: 700 }}>Cotizaciones rechazadas</h3>
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)" }}>Registra los rechazos para mejorar las predicciones de Human Edge.</p>
        </div>
        <button onClick={() => setShowForm(!showForm)} style={{
          display: "flex", alignItems: "center", gap: 7, padding: "10px 16px", borderRadius: 11, fontSize: 13, fontWeight: 700,
          color: showForm ? "var(--ink-2)" : "#fff", background: showForm ? "var(--surface-2)" : "var(--green)",
          border: showForm ? "1px solid var(--line)" : "none",
          boxShadow: showForm ? "none" : "0 4px 12px rgba(5,190,80,.25)",
        }}>
          <Icon name={showForm ? "x" : "plus"} size={15} strokeWidth={2.2} />{showForm ? "Cancelar" : "Registrar rechazo"}
        </button>
      </div>

      {/* Add form */}
      {showForm && (
        <div className="fade-up" style={{ padding: 20, borderRadius: 13, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
          <h4 style={{ margin: "0 0 14px", fontSize: 14, fontWeight: 700 }}>Nuevo rechazo</h4>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Fecha</label>
              <input type="text" placeholder="e.g. 04 Jun" value={formData.date} onChange={e => updateField("date", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)" }} />
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Producto</label>
              <select value={formData.product} onChange={e => updateField("product", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)" }}>
                {PRODUCTS.map(p => <option key={p}>{p}</option>)}
              </select>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Spread cotizado (bps)</label>
              <input type="number" placeholder="e.g. 16" value={formData.spreadQuoted} onChange={e => updateField("spreadQuoted", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--mono)" }} />
              {formData.spreadQuoted && !formData.tc && <span className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>≈ TC {window.KYO.fmt.tc(window.KYO.fx.impliedTc(parseFloat(formData.spreadQuoted), "Compra"))}</span>}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>TC cotizado</label>
              <input type="number" step="0.0001" placeholder="e.g. 3.7150" value={formData.tc} onChange={e => updateField("tc", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--mono)" }} />
            </div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Motivo de rechazo</label>
              <select value={formData.reason} onChange={e => updateField("reason", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)" }}>
                <option value="">Seleccionar…</option>
                {REJECTION_REASONS.map(r => <option key={r}>{r}</option>)}
              </select>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Spread competidor</label>
              <input type="number" placeholder="Opcional" value={formData.competitorSpread} onChange={e => updateField("competitorSpread", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--mono)" }} />
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Volumen USD</label>
              <input type="number" placeholder="e.g. 2000000" value={formData.volumeUSD} onChange={e => updateField("volumeUSD", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--mono)" }} />
            </div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 12 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Trader</label>
              <select value={formData.trader} onChange={e => updateField("trader", e.target.value)} style={{ height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)" }}>
                {TRADERS.map(t => <option key={t}>{t}</option>)}
              </select>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Etiquetas</label>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {NOTE_TAGS.slice(0, 6).map(tag => {
                  const on = formData.tags.includes(tag);
                  return <button key={tag} onClick={() => setFormData(prev => ({ ...prev, tags: on ? prev.tags.filter(t => t !== tag) : [...prev.tags, tag] }))}
                    className="pill" style={{ fontSize: 11, padding: "3px 9px", cursor: "pointer",
                      background: on ? "color-mix(in srgb," + tagColor(tag) + " 12%, #fff)" : "var(--surface)",
                      color: on ? tagColor(tag) : "var(--muted)", border: "1px solid " + (on ? tagColor(tag) + "33" : "var(--line)") }}>{tag}</button>;
                })}
              </div>
            </div>
          </div>
          <div style={{ marginBottom: 14 }}>
            <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)", display: "block", marginBottom: 4 }}>Notas adicionales</label>
            <textarea value={formData.notes} onChange={e => updateField("notes", e.target.value)} placeholder="Contexto adicional sobre el rechazo…" rows={2}
              style={{ width: "100%", padding: "10px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)", resize: "vertical" }} />
          </div>
          <button onClick={handleSubmit} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 20px", borderRadius: 10, fontSize: 13.5, fontWeight: 700, color: "#fff", background: "var(--green)", boxShadow: "0 4px 12px rgba(5,190,80,.25)" }}>
            <Icon name="check" size={16} strokeWidth={2.5} />Guardar rechazo
          </button>
        </div>
      )}

      {/* Rejected list */}
      {notes.length === 0 ? (
        <div style={{ padding: "40px 20px", textAlign: "center", color: "var(--muted)", background: "var(--surface-2)", borderRadius: 13, border: "1px solid var(--line)" }}>
          <Icon name="doc" size={28} strokeWidth={1.5} style={{ color: "var(--muted-2)", marginBottom: 10, display: "block", marginLeft: "auto", marginRight: "auto" }} />
          <div style={{ fontSize: 14 }}>No hay rechazos registrados aún</div>
        </div>
      ) : (
        notes.map((rn, i) => (
          <div key={rn.id} style={{ padding: "14px 16px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)", display: "flex", gap: 14 }}>
            <span style={{ width: 34, height: 34, borderRadius: 10, flexShrink: 0, display: "grid", placeItems: "center", background: "var(--reject-soft)", color: "var(--reject)" }}>
              <Icon name="x" size={16} strokeWidth={2.2} />
            </span>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6, flexWrap: "wrap" }}>
                <span style={{ fontSize: 13.5, fontWeight: 700 }}>{rn.product} {rn.pair}</span>
                <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{window.KYO.fmt.date(rn.date)}</span>
                <span className="mono" style={{ fontSize: 12, fontWeight: 700, color: "var(--reject)" }}>{rn.spreadQuoted} bps</span>
                {rn.competitorSpread && <span className="mono" style={{ fontSize: 11.5, color: "var(--negotiate)" }}>Comp: {rn.competitorSpread} bps</span>}
              </div>
              <div style={{ display: "flex", gap: 12, fontSize: 12.5, color: "var(--muted)", marginBottom: rn.notes || rn.tags.length ? 8 : 0 }}>
                <span>{rn.reason}</span>
                <span>·</span>
                <span>{window.KYO.fmt.usd(rn.volumeUSD)}</span>
                <span>·</span>
                <span>{rn.trader}</span>
              </div>
              {rn.notes && <div style={{ fontSize: 12.5, color: "var(--ink-2)", lineHeight: 1.5, marginBottom: rn.tags.length ? 6 : 0 }}>{rn.notes}</div>}
              {rn.tags && rn.tags.length > 0 && (
                <div style={{ display: "flex", gap: 6 }}>
                  {rn.tags.map((tag, j) => (
                    <span key={j} className="pill" style={{ fontSize: 10.5, padding: "2px 8px", background: "color-mix(in srgb," + tagColor(tag) + " 10%, #fff)", color: tagColor(tag) }}>{tag}</span>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))
      )}
    </div>
  );
}

/* ---- NOTES TAB (controlled: notes + onAdd from parent) ---- */
function NotesTab({ c, notes, onAdd, initialOpen }) {
  const [showForm, setShowForm] = useStateCl(!!initialOpen);
  const [text, setText] = useStateCl("");
  const [selectedTags, setSelectedTags] = useStateCl([]);
  const [noteType, setNoteType] = useStateCl("General");
  const { NOTE_TAGS } = window.KYO;

  const tagColor = (tag) => {
    const m = { "Relación": "var(--green-700)", "Precio": "var(--reject)", "Competencia": "var(--negotiate)", "Urgencia": "var(--gold-600)", "Producto": "var(--blue)", "Negociación": "#6B5BD2", "Riesgo": "var(--reject)", "Oportunidad": "#0E7C86" };
    return m[tag] || "var(--muted)";
  };

  const handleAdd = () => {
    if (!text.trim()) return;
    onAdd({ id: "N" + Date.now(), date: "Hoy", author: window.KYO.user.name || "Tú", text: text.trim(), tags: selectedTags, type: noteType });
    setText(""); setSelectedTags([]); setShowForm(false);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div>
          <h3 style={{ margin: "0 0 4px", fontSize: 16, fontWeight: 700 }}>Notas del cliente</h3>
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)" }}>Observaciones del equipo sobre este cliente.</p>
        </div>
        <button onClick={() => setShowForm(!showForm)} style={{
          display: "flex", alignItems: "center", gap: 7, padding: "10px 16px", borderRadius: 11, fontSize: 13, fontWeight: 700,
          color: showForm ? "var(--ink-2)" : "#fff", background: showForm ? "var(--surface-2)" : "var(--blue)",
          border: showForm ? "1px solid var(--line)" : "none",
        }}>
          <Icon name={showForm ? "x" : "plus"} size={15} strokeWidth={2.2} />{showForm ? "Cancelar" : "Agregar nota"}
        </button>
      </div>

      {showForm && (
        <div className="fade-up" style={{ padding: 18, borderRadius: 13, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
          <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
            <select value={noteType} onChange={e => setNoteType(e.target.value)} style={{ height: 36, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12.5, fontWeight: 600, fontFamily: "var(--font)" }}>
              {["General", "Rechazo", "Negociación", "Relación"].map(t => <option key={t}>{t}</option>)}
            </select>
            <div style={{ display: "flex", gap: 5, flex: 1, flexWrap: "wrap", alignItems: "center" }}>
              {NOTE_TAGS.map(tag => {
                const on = selectedTags.includes(tag);
                return <button key={tag} onClick={() => setSelectedTags(on ? selectedTags.filter(t => t !== tag) : [...selectedTags, tag])}
                  className="pill" style={{ fontSize: 10.5, padding: "3px 8px", cursor: "pointer",
                    background: on ? "color-mix(in srgb," + tagColor(tag) + " 12%, #fff)" : "var(--surface)",
                    color: on ? tagColor(tag) : "var(--muted)", border: "1px solid " + (on ? tagColor(tag) + "33" : "var(--line)") }}>{tag}</button>;
              })}
            </div>
          </div>
          <textarea value={text} onChange={e => setText(e.target.value)} placeholder="Escribe una nota sobre este cliente…" rows={3}
            style={{ width: "100%", padding: "10px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)", resize: "vertical", marginBottom: 12 }} />
          <button onClick={handleAdd} disabled={!text.trim()} style={{ display: "flex", alignItems: "center", gap: 8, padding: "9px 18px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "#fff", background: text.trim() ? "var(--blue)" : "var(--muted-2)" }}>
            <Icon name="check" size={15} strokeWidth={2.5} />Guardar nota
          </button>
        </div>
      )}

      {notes.length === 0 ? (
        <div style={{ padding: "40px 20px", textAlign: "center", color: "var(--muted)", background: "var(--surface-2)", borderRadius: 13, border: "1px solid var(--line)" }}>
          <Icon name="note" size={28} strokeWidth={1.5} style={{ color: "var(--muted-2)", marginBottom: 10, display: "block", marginLeft: "auto", marginRight: "auto" }} />
          <div style={{ fontSize: 14 }}>No hay notas aún</div>
        </div>
      ) : (
        notes.map((n) => (
          <div key={n.id} style={{ padding: "14px 16px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)", display: "flex", gap: 12 }}>
            <span style={{ width: 30, height: 30, borderRadius: 9, flexShrink: 0, display: "grid", placeItems: "center", background: "var(--blue-tint)", color: "var(--blue)" }}>
              <Icon name="note" size={15} strokeWidth={1.8} />
            </span>
            <div style={{ flex: 1 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <span style={{ fontSize: 12, fontWeight: 700 }}>{n.author}</span>
                <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{window.KYO.fmt.date(n.date)}</span>
                <span className="pill" style={{ fontSize: 10, padding: "2px 8px", background: "var(--surface-3)", color: "var(--muted)" }}>{n.type}</span>
              </div>
              <div style={{ fontSize: 13.5, color: "var(--ink-2)", lineHeight: 1.55, marginBottom: n.tags.length ? 6 : 0 }}>{n.text}</div>
              {n.tags && n.tags.length > 0 && (
                <div style={{ display: "flex", gap: 5 }}>
                  {n.tags.map((tag, j) => (
                    <span key={j} className="pill" style={{ fontSize: 10, padding: "2px 7px", background: "color-mix(in srgb," + tagColor(tag) + " 10%, #fff)", color: tagColor(tag) }}>{tag}</span>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))
      )}
    </div>
  );
}

function clientInsights(c) {
  const out = [];
  const s = c.scores, st = c.stats;
  if (s.price >= 70) out.push({ ic: "alert", tone: "var(--reject)", t: "Alta sensibilidad al precio", d: `Rechaza spreads sobre ${st.spreadThreshold} bps salvo urgencia. Cotizar cerca de ${st.medianAccepted} bps.` });
  if (s.neg >= 75) out.push({ ic: "scale", tone: "#6B5BD2", t: "Negociador sistemático", d: `Contraoferta en ${st.counterofferRate}% de los casos, típicamente 2–4 bps abajo. Dejar margen.` });
  if (s.rel >= 80) out.push({ ic: "shield", tone: "var(--green-700)", t: "Relación estratégica", d: "Vínculo profundo; priorizar ejecución confiable sobre maximizar el spread puntual." });
  if (s.urg >= 80) out.push({ ic: "zap", tone: "var(--gold-600)", t: "Cliente urgente", d: "Acepta spreads más amplios cuando necesita ejecución inmediata." });
  if (s.soph >= 80) out.push({ ic: "layers", tone: "var(--blue)", t: "Hedger sofisticado", d: "Espera justificación técnica. Considerar estructuras forward/NDF." });
  if (s.risk >= 75) out.push({ ic: "trendUp", tone: "#0E7C86", t: "Perfil oportunista", d: "Opera por timing de mercado; sensible a ventanas de volatilidad." });
  return out.slice(0, 3);
}

/* Open a client's full detail in a separate browser window (localhost popup),
   so a trader can keep it open while using the rest of the engine. */
function openClientWindow(cu) {
  const base = window.location.pathname;
  const url = base + "?popup=1&view=clients&cu=" + encodeURIComponent(cu);
  const features = "width=1180,height=860,menubar=no,toolbar=no,location=no,status=no,scrollbars=yes,resizable=yes";
  const win = window.open(url, "kyo_client_" + cu, features);
  if (win) win.focus();
  return win;
}

/* =========================== REMINDERS CAROUSEL =========================== */
/* Per-client reminders navigated one at a time with ‹ ›. Shown as a card inside
   the profile (also visible in the standalone popup window). */
function RemindersCarousel({ c, navigate }) {
  const reminders = useMemoCl(() => (window.KYO.generateClientReminders ? window.KYO.generateClientReminders(c) : []), [c.cu]);
  const [ri, setRi] = useStateCl(0);
  const [done, setDone] = useStateCl(() => new Set());
  const r = reminders[ri];
  const total = reminders.length;
  const markDone = () => {
    if (!r) return;
    setDone(prev => new Set(prev).add(r.id));
    if (ri < total - 1) setRi(ri + 1);
  };

  return (
    <div className="card" style={{ padding: 22 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="bell" size={17} strokeWidth={2} style={{ color: "var(--gold-600)" }} />Recordatorios
        </h3>
        {total > 0 && (
          <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
            <button onClick={() => setRi(Math.max(0, ri - 1))} disabled={ri === 0} style={navBtn(ri === 0)}>
              <Icon name="chevronL" size={15} strokeWidth={2.4} />
            </button>
            <span className="mono" style={{ fontSize: 12, color: "var(--muted)", minWidth: 48, textAlign: "center" }}>{ri + 1} / {total}</span>
            <button onClick={() => setRi(Math.min(total - 1, ri + 1))} disabled={ri >= total - 1} style={navBtn(ri >= total - 1)}>
              <Icon name="chevronR" size={15} strokeWidth={2.4} />
            </button>
          </div>
        )}
      </div>

      {total === 0 ? (
        <div style={{ padding: "22px 12px", textAlign: "center", color: "var(--muted)", fontSize: 13, background: "var(--surface-2)", borderRadius: 11, border: "1px solid var(--line)" }}>
          Sin recordatorios pendientes para este cliente.
        </div>
      ) : (
        <div style={{ borderRadius: 12, border: "1px solid var(--line)", background: "var(--surface-2)", padding: 15, opacity: done.has(r.id) ? 0.55 : 1, transition: "opacity .2s" }}>
          <div style={{ display: "flex", gap: 12 }}>
            <span style={{ width: 34, height: 34, borderRadius: 10, flexShrink: 0, display: "grid", placeItems: "center", color: r.tone, background: "color-mix(in srgb," + r.tone + " 12%, #fff)" }}>
              <Icon name={r.icon} size={17} strokeWidth={2} />
            </span>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 4, display: "flex", alignItems: "center", gap: 6 }}>
                {r.title}
                {done.has(r.id) && <Icon name="check" size={14} strokeWidth={2.5} style={{ color: "var(--green-700)" }} />}
              </div>
              <div style={{ fontSize: 12.5, color: "var(--muted)", lineHeight: 1.5, marginBottom: 12 }}>{r.body}</div>
              <div style={{ display: "flex", gap: 8 }}>
                {r.action && r.view && (
                  <button onClick={() => navigate(r.view, { cu: r.cu })} style={{ fontSize: 12.5, fontWeight: 700, color: "#fff", background: r.tone, padding: "7px 14px", borderRadius: 9 }}>{r.action}</button>
                )}
                <button onClick={markDone} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", background: "var(--green-soft)", padding: "7px 14px", borderRadius: 9, display: "flex", alignItems: "center", gap: 5 }}>
                  <Icon name="check" size={14} strokeWidth={2.4} />Hecho
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function navBtn(disabled) {
  return {
    display: "grid", placeItems: "center", width: 26, height: 26, borderRadius: 7,
    border: "1px solid var(--line)", background: "var(--surface)",
    color: disabled ? "var(--muted-2)" : "var(--ink-2)", opacity: disabled ? 0.5 : 1, cursor: disabled ? "default" : "pointer",
  };
}

/* =========================== SIMULATOR DASH (profile tab) ===========================
   El simulador indexado al perfil: controles compactos, gauge de probabilidad,
   curvas de probabilidad/revenue vs spread y el historial aceptado/rechazado
   del cliente. Cierra con el feedback real (→ SQLite, re-entrena el modelo). */
function ClientSimDash({ c, navigate }) {
  const { fmt, fx, PRODUCTS, TIPO, engine, market } = window.KYO;
  const [product, setProduct] = useStateCl(c.stats.mainProduct || "Spot");
  const [tipo, setTipo] = useStateCl("Compra");
  // Mismo ticket típico que usa el Cotizador. Antes arrancaba con el PROMEDIO,
  // inflado por outliers, y como el benchmark depende del monto el perfil
  // mostraba un precio distinto al del Cotizador para el mismo cliente.
  const [volumeUSD, setVolumeUSD] = useStateCl(() => {
    const typical = window.KYO.typicalTicket(c, "Compra");
    return typical ? typical.value
      : Math.max(500000, Math.round((c.stats.avgTicketUSD || 2000000) / 100000) * 100000);
  });
  const [spread, setSpread] = useStateCl(() => Math.round(c.stats.medianAccepted));
  const [result, setResult] = useStateCl(null);
  const [curve, setCurve] = useStateCl([]);
  const [running, setRunning] = useStateCl(false);
  const [error, setError] = useStateCl(null);
  const [saveTick, setSaveTick] = useStateCl(0);

  const med = c.stats.medianAccepted, thr = c.stats.spreadThreshold;
  const range = window.simObservedSpreadRange ? window.simObservedSpreadRange(c) : {
    min: Math.max(1, Math.floor(med * 0.6)),
    max: Math.max(Math.ceil(med * 1.6), Math.ceil(thr)),
  };
  const sweepSpreads = useMemoCl(() => {
    const lo = Math.max(1, Math.floor(med * 0.4));
    const hi = Math.max(lo + 2, Math.ceil(thr * 2));
    const n = 13;
    return Array.from({ length: n }, (_, i) => Math.round((lo + (hi - lo) * (i / (n - 1))) * 10) / 10);
  }, [med, thr]);

  const recalc = useCbCl(async () => {
    setRunning(true);
    setError(null);
    const base = { spread, volumeUSD, product, pair: c.pair, tipo, urgency: 50, volatility: market.regimeScore, channel: "Mesa de dinero", trader: c.stats.mainTrader, tenor: "Spot" };
    try {
      if (window.KYO.dataStore.mode === "uploaded") {
        const simResp = await fetch("/api/pricing/simulate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ cu: c.cu, ...base }) }).then(r => r.json());
        if (!simResp.ok) throw new Error(simResp.error || "No se pudo simular.");
        setResult(simResp.result);
        const curveResp = await fetch("/api/pricing/curve", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ cu: c.cu, ...base, spreads: sweepSpreads }) }).then(r => r.json());
        if (curveResp.ok) {
          const points = curveResp.curve || (curveResp.scenarios || []).map(row => ({
            spread: row.spread,
            probability: row.probability,
            expRevenue: row.expRevenue ?? row.expected_revenue,
          }));
          setCurve(points);
        } else {
          setCurve([]);
        }
      } else {
        setResult(engine.simulate(c, base));
        setCurve(sweepSpreads.map(s => {
          const r = engine.simulate(c, { ...base, spread: s });
          return { spread: s, probability: r.probability, expRevenue: r.expRevenue };
        }));
      }
    } catch (e) {
      setError(e.message || "Error al simular.");
    }
    setRunning(false);
  }, [c.cu, spread, volumeUSD, product, tipo, sweepSpreads]);

  // Auto-recalc con debounce: el dash se siente vivo al mover el slider.
  useEffectCl(() => {
    const t = setTimeout(recalc, 380);
    return () => clearTimeout(t);
  }, [recalc]);

  const volOptions = [500000, 1000000, 1500000, 2000000, 3000000, 5000000, 8000000, 10000000];
  // saveTick fuerza el recálculo tras guardar: c.quotes se muta in-place
  // (unshift) para propagar al roster global, así que la referencia no cambia.
  const stripQuotes = useMemoCl(() => (c.quotes || []).map(q => ({
    spreadQuoted: q.spreadQuoted, status: window.KYO.quoteStatus ? window.KYO.quoteStatus(q) : "Pendiente",
  })), [c.quotes, saveTick]);
  const probPoints = curve.map(p => ({ x: p.spread, y: (p.probability || 0) * 100 }));
  const revPoints = curve.map(p => ({ x: p.spread, y: p.expRevenue || 0 }));
  const selStyleSim = { height: 38, padding: "0 11px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12.5, fontFamily: "var(--font)", width: "100%" };

  return (
    <div className="fade-up" style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* Controles compactos */}
      <div className="card" style={{ padding: 22 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14, gap: 10 }}>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
            <Icon name="sliders" size={17} strokeWidth={2} style={{ color: "var(--green-700)" }} />Simulador del cliente
            {running && <span className="spin" style={{ color: "var(--muted)" }}><Icon name="refresh" size={14} /></span>}
          </h3>
          <button onClick={() => navigate("simulator", { cu: c.cu })} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 4 }}>
            Simulador completo <Icon name="arrowR" size={13} strokeWidth={2.2} />
          </button>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 16 }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Producto
            <select value={product} onChange={e => setProduct(e.target.value)} style={selStyleSim}>{PRODUCTS.map(p => <option key={p}>{p}</option>)}</select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Tipo
            <select value={tipo} onChange={e => setTipo(e.target.value)} style={selStyleSim}>{TIPO.map(t => <option key={t}>{t}</option>)}</select>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>Volumen USD
            <select value={volumeUSD} onChange={e => setVolumeUSD(Number(e.target.value))} style={selStyleSim}>
              {[...new Set([volumeUSD, ...volOptions])].sort((a, b) => a - b).map(v => <option key={v} value={v}>{fmt.usd(v)}</option>)}
            </select>
          </label>
        </div>
        <SpreadSlider value={spread} onChange={setSpread} min={range.min} max={range.max} step={0.5} client={c} tipo={tipo} />
      </div>

      {error && (
        <div className="card" style={{ padding: "14px 18px", background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13, fontWeight: 600, display: "flex", alignItems: "center", gap: 9 }}>
          <Icon name="alert" size={16} strokeWidth={2.2} />{error}
        </div>
      )}

      {result && (
        <>
          {/* Resultado + niveles */}
          <div className="card" style={{ padding: 24, display: "flex", gap: 28, alignItems: "center", flexWrap: "wrap" }}>
            <ProbGauge value={result.probability} size={112} />
            <div style={{ flex: 1, minWidth: 260 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
                <DecisionChip decision={result.decision} />
                <span className="mono" style={{ fontSize: 12.5, color: "var(--muted)" }}>Confianza {Math.round((result.confidence || 0) * 100)}%</span>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 14 }}>
                {[
                  { label: "Piso", bps: result.minimumChargeable ?? result.conservative, color: "var(--green-700)" },
                  { label: "Recomendado", bps: result.recommended, color: "var(--blue)" },
                  { label: "Techo", bps: result.maximumChargeable ?? result.aggressive, color: "var(--gold-600)" },
                ].map(opt => (
                  <div key={opt.label}>
                    <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 3 }}>{opt.label}</div>
                    <div className="mono" style={{ fontSize: 16, fontWeight: 700, color: opt.color }}>{opt.bps} bps</div>
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--ink-2)" }}>≈ TC {fmt.tc(fx.impliedTc(opt.bps, tipo))}</div>
                  </div>
                ))}
              </div>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 150 }}>
              <span className="eyebrow" style={{ fontSize: 10 }}>ROF esperado PEN</span>
              <span className="mono" style={{ fontSize: 22, fontWeight: 800 }}>{fmt.sol(result.expRevenue || 0)}</span>
              <span style={{ fontSize: 11.5, color: "var(--muted)" }}>prob × spread × volumen</span>
            </div>
          </div>

          {/* Gráficos */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18 }}>
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Probabilidad vs spread</h3>
              <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Cómo cae la aceptación al subir el precio para este cliente.</p>
              <CurveChart
                points={probPoints}
                color="var(--blue)"
                yFmt={v => Math.round(v) + "%"}
                markers={[
                  { x: spread, label: "Tú", color: "var(--ink)" },
                  { x: result.recommended, label: "Reco", color: "var(--blue)" },
                  { x: thr, label: "Umbral", color: "var(--reject)" },
                ]}
              />
            </div>
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>ROF esperado vs spread</h3>
              <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>El punto óptimo donde precio y probabilidad maximizan ROF en PEN.</p>
              <CurveChart
                points={revPoints}
                color="var(--green-700)"
                yFmt={v => fmt.usd(v)}
                markers={[
                  { x: spread, label: "Tú", color: "var(--ink)" },
                  { x: result.recommended, label: "Reco", color: "var(--blue)" },
                ]}
              />
            </div>
          </div>

          <div className="card" style={{ padding: 22 }}>
            <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Historial de cotizaciones por spread</h3>
            <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Verde = aceptada, rojo = rechazada (incluye capturas persistidas). La mediana y el umbral enmarcan la zona de confort.</p>
            <QuoteStripChart quotes={stripQuotes} median={med} threshold={thr} />
          </div>

          {/* Feedback final → SQLite */}
          <SimulatorFeedback
            key={"profile-fb-" + c.cu + "-" + spread}
            client={c}
            simParams={{ spread, volumeUSD, product, tipo, trader: c.stats.mainTrader, channel: "Mesa de dinero" }}
            result={result}
            onSaved={() => setSaveTick(t => t + 1)}
          />
        </>
      )}
    </div>
  );
}

function clientAgendaDate(item) {
  return String(item?.dueDate || item?.scheduledDate || item?.date || "").slice(0, 10);
}

function clientAgendaTime(item) {
  return String(item?.dueTime || item?.scheduledTime || "");
}

function clientAgendaVisual(item) {
  const status = String(item?.status || "pending").toLowerCase();
  const contactState = String(item?.contactState || "").toLowerCase();
  if (["completed", "contacted", "done"].includes(status) || ["contacted", "promise_confirmed", "will_not_operate"].includes(contactState)) return { label: "Contactado", tone: "var(--green-700)", bg: "var(--green-soft)" };
  const today = new Date();
  const localToday = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  if (item?.isOverdue || (clientAgendaDate(item) && clientAgendaDate(item) < localToday && !["cancelled", "canceled"].includes(status))) return { label: "Vencido", tone: "var(--reject)", bg: "var(--reject-soft)" };
  return { label: "Contactar", tone: "var(--blue)", bg: "var(--blue-tint)" };
}

function ClientAgendaRecurrenceTag({ cu, navigate }) {
  const [items, setItems] = useStateCl([]);
  const [revision, setRevision] = useStateCl(0);
  useEffectCl(() => {
    const refresh = () => setRevision(value => value + 1);
    window.addEventListener("kyo:agenda-updated", refresh);
    return () => window.removeEventListener("kyo:agenda-updated", refresh);
  }, []);
  useEffectCl(() => {
    let cancelled = false;
    if (!window.KYO?.loadAgendaItems) return () => { cancelled = true; };
    window.KYO.loadAgendaItems({ cu: String(cu), includeCompleted: false })
      .then(data => {
        if (cancelled) return;
        const rows = Array.isArray(data) ? data : Array.isArray(data?.items) ? data.items : [];
        setItems(rows.filter(item => item.recurrence && item.status === "pending"));
      }).catch(() => { if (!cancelled) setItems([]); });
    return () => { cancelled = true; };
  }, [cu, revision]);
  if (!items.length) return null;
  const next = [...items].sort((a, b) => clientAgendaDate(a).localeCompare(clientAgendaDate(b)))[0];
  const frequency = next?.recurrence?.frequency;
  const label = { daily: "Diario", weekly: "Semanal", monthly: "Mensual", yearly: "Anual" }[frequency] || "Recurrente";
  return <button type="button" onClick={() => navigate("agenda", { item: next.id, cu: String(cu), date: clientAgendaDate(next) })}
    title={items.length + " compromisos recurrentes pendientes"}
    className="pill" style={{ display: "inline-flex", alignItems: "center", gap: 5, padding: "4px 9px", background: "var(--blue-tint)", color: "var(--blue)", border: "1px solid var(--blue-soft)", fontSize: 10.5, fontWeight: 850 }}>
    <Icon name="refresh" size={12} strokeWidth={2.2} />{label} · {items.length}
  </button>;
}

function ClientAgendaPanel({ c, navigate }) {
  const [items, setItems] = useStateCl([]);
  const [loading, setLoading] = useStateCl(true);
  const [error, setError] = useStateCl("");
  const [revision, setRevision] = useStateCl(0);
  const todayDate = (() => { const now = new Date(); return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10); })();

  useEffectCl(() => {
    const refresh = () => setRevision(value => value + 1);
    window.addEventListener("kyo:agenda-updated", refresh);
    return () => window.removeEventListener("kyo:agenda-updated", refresh);
  }, []);

  useEffectCl(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    if (!window.KYO.loadAgendaItems) {
      setItems([]);
      setLoading(false);
      return () => { cancelled = true; };
    }
    window.KYO.loadAgendaItems({ cu: String(c.cu), includeCompleted: true }).then(data => {
      if (!cancelled) setItems(Array.isArray(data) ? data : Array.isArray(data?.items) ? data.items : []);
    }).catch(loadError => {
      if (!cancelled) { setItems([]); setError(loadError.message || "No se pudo cargar la Agenda del cliente."); }
    }).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [c.cu, revision]);

  const active = items.filter(item => !["completed", "contacted", "done", "cancelled", "canceled"].includes(String(item.status || "").toLowerCase()));
  const next = [...active].sort((a, b) => (clientAgendaDate(a) + " " + String(clientAgendaTime(a) || "00:00")).localeCompare(clientAgendaDate(b) + " " + String(clientAgendaTime(b) || "00:00")))[0] || null;
  const timeline = [...items].sort((a, b) => (clientAgendaDate(b) + " " + clientAgendaTime(b)).localeCompare(clientAgendaDate(a) + " " + clientAgendaTime(a)));
  const create = () => navigate("agenda", { action: "create", source: "client-profile", cu: String(c.cu), date: todayDate });

  return (
    <div className="fade-up" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="card" style={{ padding: 20, display: "flex", justifyContent: "space-between", gap: 18, alignItems: "center", flexWrap: "wrap" }}>
        <div style={{ minWidth: 240, flex: 1 }}>
          <div className="eyebrow" style={{ marginBottom: 5 }}>Próxima acción comercial</div>
          {next ? (() => {
            const visual = clientAgendaVisual(next);
            return <div style={{ display: "flex", alignItems: "center", gap: 9, flexWrap: "wrap" }}>
              <strong style={{ fontSize: 16 }}>{next.title || "Contactar a " + c.name}</strong>
              <span className="pill" style={{ background: visual.bg, color: visual.tone, fontSize: 10, padding: "3px 7px", fontWeight: 900 }}>{visual.label}</span>
              <span className="mono" style={{ color: "var(--muted)", fontSize: 12 }}>{window.KYO.fmt.date(clientAgendaDate(next))}{clientAgendaTime(next) ? " · " + clientAgendaTime(next) : ""}</span>
            </div>;
          })() : <div style={{ color: "var(--muted)", fontSize: 13.5 }}>No hay un seguimiento pendiente para este cliente.</div>}
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {next && <button type="button" onClick={() => navigate("agenda", { item: next.id, cu: String(c.cu), date: clientAgendaDate(next) })} style={{ height: 38, padding: "0 13px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", color: "var(--blue)", fontSize: 12.5, fontWeight: 850 }}>Abrir en Agenda</button>}
          <button type="button" onClick={create} style={{ height: 38, padding: "0 14px", borderRadius: 9, background: "var(--green)", color: "#fff", display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 850 }}><Icon name="calendar" size={14} strokeWidth={2.2} />Agendar contacto</button>
        </div>
      </div>

      <div className="card" style={{ padding: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginBottom: 14 }}>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800 }}>Timeline de contactos y compromisos</h3>
          <span className="pill mono" style={{ background: "var(--surface-3)", color: "var(--muted)", fontSize: 10.5, padding: "3px 8px" }}>{items.length}</span>
        </div>
        {loading && <div style={{ padding: 16, color: "var(--muted)", fontSize: 13 }}>Cargando Agenda…</div>}
        {error && <div style={{ padding: 11, borderRadius: 9, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12.5, fontWeight: 700 }}>{error}</div>}
        {!loading && !error && !timeline.length && <div style={{ padding: 22, textAlign: "center", color: "var(--muted)", fontSize: 13 }}>Aún no se registraron contactos ni compromisos para este CU.</div>}
        {!loading && timeline.length > 0 && <div style={{ display: "flex", flexDirection: "column" }}>
          {timeline.map((item, index) => {
            const visual = clientAgendaVisual(item);
            const interactions = Array.isArray(item.interactions) ? item.interactions : [];
            return <button key={item.id} type="button" onClick={() => navigate("agenda", { item: item.id, cu: String(c.cu), date: clientAgendaDate(item) })}
              style={{ padding: "12px 2px", borderBottom: index < timeline.length - 1 ? "1px solid var(--line-2)" : "none", display: "grid", gridTemplateColumns: "12px minmax(0,1fr) auto", gap: 10, textAlign: "left", alignItems: "start" }}>
              <span style={{ width: 9, height: 9, marginTop: 5, borderRadius: 99, background: visual.tone }} />
              <span style={{ minWidth: 0 }}>
                <span style={{ display: "block", fontSize: 13, fontWeight: 850 }}>{item.title || "Seguimiento comercial"}</span>
                <span style={{ display: "block", marginTop: 3, fontSize: 11.5, color: "var(--muted)" }}>{item.notes || item.latestContact?.notes || (interactions.length ? interactions.length + " interacciones registradas" : "Sin notas")}</span>
              </span>
              <span style={{ textAlign: "right" }}>
                <span className="pill" style={{ background: visual.bg, color: visual.tone, fontSize: 9.5, padding: "2px 6px", fontWeight: 900 }}>{visual.label}</span>
                <span className="mono" style={{ display: "block", marginTop: 4, fontSize: 10.5, color: "var(--muted)" }}>{window.KYO.fmt.date(clientAgendaDate(item))}{clientAgendaTime(item) ? " · " + clientAgendaTime(item) : ""}</span>
              </span>
            </button>;
          })}
        </div>}
      </div>
    </div>
  );
}

/* =========================== PROFILE =========================== */
function ClientProfile({ c: initialC, navigate, isPopup, viewParams = {} }) {
  const { fmt } = window.KYO;
  const [editMode, setEditMode] = useStateCl(false);
  const [editData, setEditData] = useStateCl({ name: initialC.name, sector: initialC.sector, segment: initialC.segment, phone: initialC.phone || "" });
  const [editError, setEditError] = useStateCl("");
  const [notes, setNotes] = useStateCl(initialC.notes || []);
  const addNote = useCbCl((n) => setNotes(prev => [n, ...prev]), []);
  const c = { ...initialC, name: editData.name, sector: editData.sector, segment: editData.segment, phone: editData.phone, notes };
  const t = archTone(c.arch);
  const insights = clientInsights(c);
  const [profileTab, setProfileTab] = useStateCl(viewParams.tab || "overview");
  const [notesInitOpen, setNotesInitOpen] = useStateCl(false);
  const [pinned, setPinned] = useStateCl(() => window.KYO.isClientPinned(initialC.cu));
  const [quotesSynced, setQuotesSynced] = useStateCl(0);
  const routePair = window.KYO.fx?.currency
    ? window.KYO.fx.currency(viewParams.currency || initialC.pair || "USD").pair
    : String(viewParams.currency || initialC.pair || "USD/PEN").toUpperCase();
  const pairOptions = useMemoCl(
    () => clientPairOptions(c, routePair),
    [initialC.cu, initialC.activity, initialC.pair, quotesSynced, routePair]
  );
  const [selectedPair, setSelectedPair] = useStateCl(routePair);
  const selectedActivity = useMemoCl(() => clientActivityForPair(c, selectedPair), [initialC.activity, selectedPair, quotesSynced]);
  const selectedMeta = window.KYO.fx?.currency ? window.KYO.fx.currency(selectedPair) : { currency: selectedPair.split("/")[0], pair: selectedPair };
  const scopedClient = { ...c, activity: selectedActivity };

  useEffectCl(() => {
    setProfileTab(["overview", "fx", "sim", "quotes", "notes", "agenda"].includes(viewParams.tab) ? viewParams.tab : "overview");
  }, [viewParams.tab, initialC.cu]);

  useEffectCl(() => {
    setSelectedPair(routePair);
  }, [initialC.cu, routePair]);

  useEffectCl(() => {
    let cancelled = false;
    // Las cotizaciones guardadas a mano (Cotizador) viven en SQLite, no en el
    // libro Excel — sin esto, la pestaña "Cotizaciones" no las mostraría.
    if (window.KYO.syncClientQuotes) {
      window.KYO.syncClientQuotes(initialC.cu).then(() => { if (!cancelled) setQuotesSynced(t => t + 1); });
    }
    return () => { cancelled = true; };
  }, [initialC.cu]);

  const togglePin = () => { window.KYO.togglePinnedClient(initialC.cu); setPinned(window.KYO.isClientPinned(initialC.cu)); };
  const selectPair = pair => {
    const normalized = String(pair || "USD/PEN").toUpperCase();
    setSelectedPair(normalized);
    navigate("clients", { ...viewParams, cu: initialC.cu, tab: profileTab, currency: normalized });
  };
  const selectProfileTab = (tab, pair = selectedPair) => navigate("clients", { ...viewParams, cu: initialC.cu, tab, currency: pair });
  const openNotes = () => { selectProfileTab("notes"); setNotesInitOpen(true); };
  const [exporting, setExporting] = useStateCl(false);
  const exportProfile = async () => {
    setExporting(true);
    try {
      await window.KYO.exportClientProfile(c, notes);
    } catch (e) {
      alert(e.message || "No se pudo exportar el perfil.");
    } finally {
      setExporting(false);
    }
  };

  const saveEdit = async () => {
    const cu = initialC.cu;
    const changes = { name: editData.name, sector: editData.sector, segment: editData.segment, phone: (editData.phone || "").trim() };
    setEditError("");
    // Persistir en el servidor para que sobreviva recargas y lo vean todos.
    // El teléfono se valida en el backend: sin este chequeo un número inválido
    // quedaría en la vista sin haberse guardado nunca.
    try {
      const d = await fetch("/api/clients/override", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cu, ...changes }),
      }).then(r => r.json());
      if (d && d.ok === false) throw new Error(d.detail || d.error || "No se pudo guardar el cliente.");
      if (d && d.detail) throw new Error(d.detail);
    } catch (e) {
      setEditError(e.message || "No se pudo guardar el cliente.");
      return;
    }
    // Reflejar de inmediato en el roster en memoria (roster, featured, calendario,
    // operaciones nuevas leen window.KYO.clients) para no esperar al refetch.
    try {
      const apply = (arr) => { if (Array.isArray(arr)) arr.forEach(x => { if (x.cu === cu) Object.assign(x, changes); }); };
      apply(window.KYO.clients);
      apply(window.KYO.dataStore && window.KYO.dataStore.uploadedClients);
    } catch (e) { /* noop */ }
    setEditMode(false);
  };
  const cancelEdit = () => { setEditData({ name: initialC.name, sector: initialC.sector, segment: initialC.segment, phone: initialC.phone || "" }); setEditError(""); setEditMode(false); };

  const profileTabs = [
    { id: "overview", label: "Resumen", icon: "user" },
    { id: "fx", label: "Divisas", icon: "layers" },
    { id: "sim", label: "Simulador", icon: "sliders" },
    { id: "quotes", label: "Cotizaciones", icon: "gauge", badge: (c.quotes || []).length + (c.rejectedQuoteNotes || []).length },
    { id: "notes", label: "Notas", icon: "note", badge: notes.length },
    { id: "agenda", label: "Agenda", icon: "calendar" },
  ];

  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <button onClick={() => navigate("clients")} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13.5, fontWeight: 600, color: "var(--muted)", marginBottom: 16 }}>
        <Icon name="chevronL" size={15} strokeWidth={2.2} />Clientes
      </button>

      {/* header */}
      <div className="card" style={{ padding: 24, marginBottom: 18, position: "relative", overflow: "hidden" }}>
        <div style={{ position: "absolute", top: 0, right: 0, width: 240, height: "100%", background: "linear-gradient(120deg, transparent, " + "color-mix(in srgb," + t + " 7%, #fff))" }} />
        <div style={{ display: "flex", alignItems: "flex-start", gap: 18, position: "relative" }}>
          <Avatar name={c.name} size={62} tone={t} />
          <div style={{ flex: 1 }}>
            {editMode ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                  <input value={editData.name} onChange={e => setEditData(d => ({...d, name: e.target.value}))} style={{ fontSize: 22, fontWeight: 800, border: "1px solid var(--line)", borderRadius: 9, padding: "6px 12px", flex: 1, fontFamily: "var(--font)" }} />
                </div>
                <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                  <span className="mono" style={{ fontSize: 13, color: "var(--muted)" }}>{c.cu}</span><span style={{ color: "var(--muted)" }}>·</span>
                  <input value={editData.sector} onChange={e => setEditData(d => ({...d, sector: e.target.value}))} style={{ fontSize: 13, border: "1px solid var(--line)", borderRadius: 7, padding: "4px 10px", width: 180, fontFamily: "var(--font)" }} />
                  <span style={{ color: "var(--muted)" }}>·</span>
                  <select value={editData.segment} onChange={e => setEditData(d => ({...d, segment: e.target.value}))} style={{ fontSize: 13, border: "1px solid var(--line)", borderRadius: 7, padding: "4px 10px", fontFamily: "var(--font)" }}>
                    <option>Corporativo</option><option>Empresa</option><option>Institucional</option>
                  </select>
                </div>
                <label style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 12.5, color: "var(--muted)", fontWeight: 600 }}>
                  <Icon name="phone" size={14} strokeWidth={2} />Número de contacto
                  <input value={editData.phone} onChange={e => setEditData(d => ({...d, phone: e.target.value}))} placeholder="Ej. +51 987 654 321"
                    className="mono" style={{ fontSize: 13, border: "1px solid var(--line)", borderRadius: 7, padding: "5px 10px", width: 200, fontFamily: "var(--mono)" }} />
                </label>
                {editError && <div style={{ fontSize: 12.5, color: "var(--reject)", fontWeight: 600 }}>{editError}</div>}
                <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                  <button onClick={saveEdit} style={{ display: "flex", alignItems: "center", gap: 6, padding: "8px 14px", borderRadius: 9, fontSize: 12.5, fontWeight: 700, color: "#fff", background: "var(--green)" }}>
                    <Icon name="check" size={14} strokeWidth={2.5} />Guardar
                  </button>
                  <button onClick={cancelEdit} style={{ display: "flex", alignItems: "center", gap: 6, padding: "8px 14px", borderRadius: 9, fontSize: 12.5, fontWeight: 600, color: "var(--muted)", background: "var(--surface-2)", border: "1px solid var(--line)" }}>Cancelar</button>
                </div>
              </div>
            ) : (
              <>
                <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                  <h1 style={{ margin: 0, fontSize: 26, fontWeight: 800, letterSpacing: "-0.02em" }}>{c.name}</h1>
                  <button onClick={() => setEditMode(true)} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 12, fontWeight: 600, color: "var(--muted)", padding: "4px 10px", borderRadius: 7, border: "1px solid var(--line)" }}>
                    <Icon name="edit" size={13} strokeWidth={2} />Editar
                  </button>
                  <button onClick={togglePin} title={pinned ? "Quitar de fijados" : "Fijar cliente"} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 12, fontWeight: 700, padding: "4px 10px", borderRadius: 7, border: "1px solid " + (pinned ? "color-mix(in srgb, var(--gold-600) 30%, #fff)" : "var(--line)"), color: pinned ? "var(--gold-600)" : "var(--muted)", background: pinned ? "var(--gold-soft)" : "transparent" }}>
                    <Icon name="bookmark" size={13} strokeWidth={2} style={pinned ? { fill: "var(--gold-600)" } : undefined} />{pinned ? "Fijado" : "Fijar"}
                  </button>
                  <ClientAgendaRecurrenceTag cu={c.cu} navigate={navigate} />
                  {!isPopup && (
                    <button onClick={() => openClientWindow(initialC.cu)} title="Abrir en ventana nueva" style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 12, fontWeight: 700, padding: "4px 10px", borderRadius: 7, border: "1px solid var(--line)", color: "var(--blue)", background: "var(--blue-tint)" }}>
                      <Icon name="external" size={13} strokeWidth={2} />Abrir en ventana
                    </button>
                  )}
                </div>
                <div style={{ display: "flex", gap: 16, marginTop: 7, fontSize: 13, color: "var(--muted)", flexWrap: "wrap" }}>
                  <span className="mono">{c.cu}</span><span>·</span><span>{c.sector}</span><span>·</span><span>{c.segment}</span><span>·</span>
                  <span>Relación {c.stats.relationshipAge} años</span><span>·</span><span>Trader {c.stats.mainTrader}</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8 }}>
                  {c.phone ? (
                    <a href={"tel:" + String(c.phone).replace(/[^\d+]/g, "")} title="Llamar al cliente"
                      style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", background: "var(--green-soft)", padding: "4px 10px", borderRadius: 7 }}>
                      <Icon name="phone" size={13} strokeWidth={2} /><span className="mono">{c.phone}</span>
                    </a>
                  ) : (
                    <button onClick={() => setEditMode(true)} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 700, color: "var(--blue)", background: "var(--blue-tint)", border: "1px solid var(--blue-soft)", padding: "4px 10px", borderRadius: 7 }}>
                      <Icon name="plus" size={13} strokeWidth={2.2} />Agregar número
                    </button>
                  )}
                </div>
                <p style={{ margin: "12px 0 0", fontSize: 14, color: "var(--ink-2)", lineHeight: 1.5, maxWidth: 620 }}>{c.archInfo.desc}</p>
              </>
            )}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
            <button onClick={() => navigate("simulator", { cu: c.cu, currency: selectedMeta.currency })} style={{ display: "flex", alignItems: "center", gap: 8, background: "var(--green)", color: "#fff", fontWeight: 700, fontSize: 13.5, padding: "11px 18px", borderRadius: 11, boxShadow: "0 4px 12px rgba(5,190,80,.25)" }}>
              <Icon name="sliders" size={16} strokeWidth={2.2} />Simular precio
            </button>
            <button onClick={() => navigate("agenda", { action: "create", source: "client-profile", cu: String(c.cu), date: (() => { const now = new Date(); return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10); })() })} style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 8, background: "var(--blue-tint)", border: "1px solid var(--blue-soft)", color: "var(--blue)", fontWeight: 750, fontSize: 13, padding: "10px 16px", borderRadius: 11 }}>
              <Icon name="calendar" size={15} strokeWidth={2.2} />Agendar contacto
            </button>
            <div style={{ display: "flex", gap: 9 }}>
              <button onClick={openNotes} style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 7, background: "var(--surface)", border: "1px solid var(--line)", color: "var(--ink-2)", fontWeight: 700, fontSize: 13.5, padding: "11px 14px", borderRadius: 11 }}>
                <Icon name="note" size={16} strokeWidth={2} />Nota rápida
              </button>
              <button onClick={exportProfile} disabled={exporting} title="Exportar perfil a Excel" style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 7, background: "var(--surface)", border: "1px solid var(--line)", color: "var(--ink-2)", fontWeight: 700, fontSize: 13.5, padding: "11px 14px", borderRadius: 11, opacity: exporting ? 0.6 : 1 }}>
                <Icon name="download" size={16} strokeWidth={2} />{exporting ? "Exportando…" : "Exportar"}
              </button>
            </div>
          </div>
        </div>
        <div style={{ position: "relative", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginTop: 18, padding: "11px 13px", border: "1px solid var(--line)", borderRadius: 11, background: "var(--surface-2)" }}>
          <ClientPairSelector options={pairOptions} value={selectedPair} onChange={selectPair} />
          <span style={{ fontSize: 11.5, color: "var(--muted)" }}>Todos los indicadores inferiores están filtrados por <strong className="mono" style={{ color: "var(--ink-2)" }}>{selectedPair}</strong>{selectedActivity?.channelSource ? <> · canal <strong className="mono" style={{ color: "var(--ink-2)" }}>{selectedActivity.channelSource}</strong></> : null}.</span>
        </div>
        {/* stat row — enriquecido con la actividad (meses operados, spreads, volumen S/+USD) */}
        {(() => {
          const a = selectedActivity;
          const spreadAvg = a?.spreadAvg?.bps ?? (a?.selectedPair ? null : c.stats.avgAcceptedSpread);
          const spreadRange = a ? `mín ${a.spreadMin?.bps ?? "—"} · máx ${a.spreadMax?.bps ?? "—"}` : `Mediana ${c.stats.medianAccepted} bps`;
          const volUsd = a?.volumeUsd ?? c.stats.totalVolumeUSD;
          const nativeVolume = a?.volumeDiv;
          const volValue = selectedPair === "USD/PEN" || nativeVolume == null ? fmt.usd(volUsd) : clientCompactNative(nativeVolume, selectedMeta.currency);
          const volSub = selectedPair === "USD/PEN" ? (a?.volumePen != null ? fmt.sol(a.volumePen) : `Ticket ~${fmt.usd(c.stats.avgTicketUSD)}`) : `${fmt.usd(volUsd)} equivalente`;
          return (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 18, marginTop: 22, paddingTop: 20, borderTop: "1px solid var(--line)", position: "relative" }}>
              <Stat label="Meses operados (12M)" value={(a?.activeMonths12m ?? 0) + " / 12"} sub={a?.monthsSinceLast != null ? (a.monthsSinceLast <= 1 ? "activo este mes" : `${a.monthsSinceLast} m. sin operar`) : ""} color={a?.risk ? "var(--reject)" : "var(--green-700)"} />
              <Stat label="Spread promedio" value={spreadAvg != null ? spreadAvg + " bps" : "—"} sub={spreadRange} />
              <Stat label={`Volumen ${selectedMeta.currency}`} value={volValue} sub={volSub} />
              <Stat label="Transacciones" value={a?.totalOps ?? c.stats.totalTransactions} sub={a ? `${a.compraOps || 0} compra · ${a.ventaOps || 0} venta` : `${c.stats.activeDays} días activos`} />
              <Stat label="ROF histórico" value={fmt.sol(a?.totalRofPen ?? a?.totalRevenue ?? a?.marginPen ?? (spreadAvg != null ? volUsd * spreadAvg / 10000 : null))} sub={`ROF del detalle · PEN · ${selectedPair}`} color="var(--gold-600)" />
            </div>
          );
        })()}
      </div>

      {/* Profile tabs */}
      <div style={{ display: "flex", gap: 4, marginBottom: 18, borderBottom: "1px solid var(--line)" }}>
        {profileTabs.map(tab => (
          <button key={tab.id} onClick={() => {
            let targetPair = selectedPair;
            if (tab.id === "fx" && selectedPair === "USD/PEN") {
              const firstDivisa = pairOptions.find(option => option.pair !== "USD/PEN");
              if (firstDivisa) { targetPair = firstDivisa.pair; setSelectedPair(firstDivisa.pair); }
            }
            selectProfileTab(tab.id, targetPair);
          }} style={{
            display: "flex", alignItems: "center", gap: 7, padding: "11px 16px", fontSize: 13.5, fontWeight: profileTab === tab.id ? 700 : 500,
            color: profileTab === tab.id ? "var(--green-700)" : "var(--muted)",
            borderBottom: profileTab === tab.id ? "2px solid var(--green)" : "2px solid transparent",
            marginBottom: -1, transition: "all .15s",
          }}>
            <Icon name={tab.icon} size={16} strokeWidth={profileTab === tab.id ? 2 : 1.7} />{tab.label}
            {tab.badge > 0 && <span className="pill mono" style={{ fontSize: 10, padding: "2px 7px", background: profileTab === tab.id ? "var(--green-soft)" : "var(--surface-3)", color: profileTab === tab.id ? "var(--green-700)" : "var(--muted)" }}>{tab.badge}</span>}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {profileTab === "overview" && (
        <div style={{ display: "grid", gridTemplateColumns: "1.55fr 1fr", gap: 18 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 14px", fontSize: 16, fontWeight: 700 }}>Rango de spread · {selectedPair}</h3>
              <SpreadGauge c={c} activity={selectedActivity} />
            </div>
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 4px", fontSize: 16, fontWeight: 700 }}>Volumen, ROF y spread · {selectedPair}</h3>
              <ClientAnnualComparison activity={selectedActivity} />
            </div>
            <ClientForecastCalendar c={c} navigate={navigate} viewParams={viewParams} />
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 700 }}>Mix total de productos</h3>
              <ProductMix c={c} />
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <ClientCurrencySummaryCard c={c} options={pairOptions} pair={selectedPair} activity={selectedActivity} onSelect={selectPair} onOpen={() => {
              const target = selectedPair === "USD/PEN" ? (pairOptions.find(option => option.pair !== "USD/PEN")?.pair || selectedPair) : selectedPair;
              if (target !== selectedPair) setSelectedPair(target);
              selectProfileTab("fx", target);
            }} />
            <ClientFeaturedCard c={scopedClient} />
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 700 }}>Insights del cliente</h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                {insights.map((it, i) => (
                  <div key={i} style={{ display: "flex", gap: 11, padding: 13, borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
                    <span style={{ width: 30, height: 30, borderRadius: 9, flexShrink: 0, display: "grid", placeItems: "center", color: it.tone, background: "color-mix(in srgb," + it.tone + " 12%, #fff)" }}><Icon name={it.ic} size={16} strokeWidth={2} /></span>
                    <div>
                      <div style={{ fontSize: 13.5, fontWeight: 700, marginBottom: 2 }}>{it.t}</div>
                      <div style={{ fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>{it.d}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {profileTab === "fx" && <ClientFxAnalysis c={c} options={pairOptions} pair={selectedPair} activity={selectedActivity} onSelect={selectPair} navigate={navigate} />}

      {profileTab === "sim" && <ClientSimDash c={c} navigate={navigate} />}

      {profileTab === "quotes" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }} className="fade-up">
          <div className="card" style={{ padding: 22 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
              <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Cotizaciones recientes</h3>
              <button onClick={() => navigate("quotes")} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 4 }}>Ver todas <Icon name="arrowR" size={13} strokeWidth={2.2} /></button>
            </div>
            <QuotesTable c={c} />
          </div>
          <div className="card" style={{ padding: 22 }}>
            <RejectedQuotesTab c={c} />
          </div>
        </div>
      )}

      {profileTab === "notes" && (
        <div className="card fade-up" style={{ padding: 22 }}>
          <NotesTab c={c} notes={notes} onAdd={addNote} initialOpen={notesInitOpen} />
        </div>
      )}

      {profileTab === "agenda" && <ClientAgendaPanel c={c} navigate={navigate} />}
    </div>
  );
}

Object.assign(window, { ClientsRoster, ClientProfile, ClientFeaturedCard, ActivityHeatmap, HourRangeBar, SpreadRangeCell, ArchChip, archTone, SpreadTcCell, isBancaEmpresaProfile, isRealEstateProfile, realEstateGroupFilterValue, rosterClientMatchesSearch, clientForwardOpportunity });
