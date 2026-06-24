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

/* Slider de rango por meses para el roster: dos sliders separados (Desde /
   Hasta) — ambos se arrastran en cualquier dirección — + modo (Operó / No operó)
   sobre ese rango. Evita tipear mes por mes. */
function MonthRangeFilter({ months, range, setRange, mode, setMode }) {
  const n = (months || []).length;
  if (n < 2) return null;
  const active = Array.isArray(range);
  const s = active ? range[0] : 0;
  const e = active ? range[1] : n - 1;
  // Cada manija mueve libremente; si se cruzan, se reordena el par.
  const onS = (v) => { const x = parseInt(v, 10); setRange([Math.min(x, e), Math.max(x, e)]); };
  const onE = (v) => { const x = parseInt(v, 10); setRange([Math.min(s, x), Math.max(s, x)]); };
  const sliderStyle = { width: 96, height: 18, accentColor: "var(--blue)", cursor: "pointer" };
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, height: 32, padding: "0 11px", borderRadius: 9,
      border: "1px solid " + (active ? "var(--blue)" : "var(--line)"), background: active ? "var(--blue-tint)" : "var(--surface)" }}>
      <select value={mode} onChange={ev => setMode(ev.target.value)}
        style={{ height: 24, border: "none", background: "transparent", fontSize: 12, fontWeight: 700, color: active ? "var(--blue)" : "var(--ink-2)", cursor: "pointer" }}>
        <option value="no-opero">No operó</option>
        <option value="opero">Operó</option>
      </select>
      <div style={{ display: "flex", alignItems: "center", gap: 5 }} title="Mes inicial del rango">
        <span style={{ fontSize: 10.5, color: "var(--muted)", fontWeight: 700 }}>Desde</span>
        <input type="range" min={0} max={n - 1} step={1} value={s} onChange={ev => onS(ev.target.value)} style={sliderStyle} aria-label="Mes desde" />
        <span style={{ fontSize: 11, fontWeight: 800, color: "var(--blue)", minWidth: 42 }}>{months[s].label}</span>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 5 }} title="Mes final del rango">
        <span style={{ fontSize: 10.5, color: "var(--muted)", fontWeight: 700 }}>Hasta</span>
        <input type="range" min={0} max={n - 1} step={1} value={e} onChange={ev => onE(ev.target.value)} style={sliderStyle} aria-label="Mes hasta" />
        <span style={{ fontSize: 11, fontWeight: 800, color: "var(--blue)", minWidth: 42 }}>{months[e].label}</span>
      </div>
      {active && (
        <button onClick={() => setRange(null)} title="Quitar filtro de meses" style={{ display: "grid", placeItems: "center", color: "var(--blue)" }}>
          <Icon name="x" size={13} strokeWidth={2.4} />
        </button>
      )}
    </div>
  );
}

function ClientsRoster({ navigate }) {
  const { fmt } = window.KYO;
  const [pinV, setPinV] = useStateCl(0);
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const [q, setQ] = useStateCl("");
  const [sort, setSort] = useStateCl("vol");
  // Filtros combinables (AND): rango de meses (slider) + reglas mes a mes
  // (antiguo) + nunca operó + en riesgo. Ambos filtros de meses conviven.
  const [monthRange, setMonthRange] = useStateCl(null); // null | [startIdx, endIdx]
  const [monthRangeMode, setMonthRangeMode] = useStateCl("no-opero"); // "no-opero" | "opero"
  const [monthRules, setMonthRules] = useStateCl([]); // [{id, mode, month}]
  const [monthDraft, setMonthDraft] = useStateCl("");
  const [monthModeDraft, setMonthModeDraft] = useStateCl("no-opero");
  const [soloRiesgo, setSoloRiesgo] = useStateCl(false);
  const [soloNunca, setSoloNunca] = useStateCl(false);
  const [rofF, setRofF] = useStateCl("");
  const [productoF, setProductoF] = useStateCl("");
  const [tipoF, setTipoF] = useStateCl("");
  const [actividad3mF, setActividad3mF] = useStateCl("");
  const [spreadMinF, setSpreadMinF] = useStateCl("");
  const [spreadMaxF, setSpreadMaxF] = useStateCl("");
  const [rofMinF, setRofMinF] = useStateCl("");
  const [rofMaxF, setRofMaxF] = useStateCl("");
  const [page, setPage] = useStateCl(0);
  const ROSTER_PAGE_SIZE = 50;
  useEffectCl(() => { setPage(0); }, [q, sort, monthRange, monthRangeMode, monthRules, soloRiesgo, soloNunca, rofF, productoF, tipoF, actividad3mF, spreadMinF, spreadMaxF, rofMinF, rofMaxF]);

  const togglePin = useCbCl((e, cu) => {
    e.stopPropagation();
    window.KYO.togglePinnedClient(cu);
    setPinV(v => v + 1);
  }, []);

  const monthOptions = useMemoCl(() => {
    const first = clients.find(c => c.activity && c.activity.monthly && c.activity.monthly.length);
    return first ? first.activity.monthly.map(m => ({ key: m.month, label: m.label + " " + m.month.slice(2, 4) })) : [];
  }, [clients]);

  const addMonthRule = useCbCl(() => {
    if (!monthDraft) return;
    const next = { id: monthModeDraft + ":" + monthDraft, mode: monthModeDraft, month: monthDraft };
    setMonthRules(prev => prev.some(r => r.id === next.id) ? prev : [...prev, next]);
    setMonthDraft("");
  }, [monthDraft, monthModeDraft]);
  const removeMonthRule = useCbCl((id) => setMonthRules(prev => prev.filter(r => r.id !== id)), []);
  const monthLabel = useCbCl((key) => monthOptions.find(m => m.key === key)?.label || key, [monthOptions]);


  const rofOptions = useMemoCl(() => {
    const vals = new Set(clients.map(c => c.activity?.rof).filter(Boolean));
    return [...vals].sort();
  }, [clients]);

  const productOptions = useMemoCl(() => {
    const vals = new Set(clients.flatMap(c => Object.keys(c.productMix || {})).filter(Boolean));
    return [...vals].sort();
  }, [clients]);

  const rows = useMemoCl(() => {
    let r = clients.filter(c => (c.name + c.cu + (c.sector || "")).toLowerCase().includes(q.toLowerCase()));
    if (monthRange && monthOptions.length) {
      const [si, ei] = monthRange;
      const keys = monthOptions.slice(si, ei + 1).map(m => m.key);
      r = r.filter(c => {
        const monthly = c.activity?.monthly || [];
        const operatedInRange = keys.some(k => {
          const m = monthly.find(x => x.month === k);
          return m && m.active;
        });
        // "opero" = operó en algún mes del rango; "no-opero" = no operó en ninguno.
        return monthRangeMode === "opero" ? operatedInRange : !operatedInRange;
      });
    }
    // Reglas mes a mes (filtro antiguo), combinables con el slider (AND).
    if (monthRules.length) {
      r = r.filter(c => monthRules.every(rule => {
        const m = (c.activity?.monthly || []).find(x => x.month === rule.month);
        if (!m) return false;
        return rule.mode === "opero" ? m.active : !m.active;
      }));
    }
    if (rofF) r = r.filter(c => (c.activity?.rof || "") === rofF);
    if (productoF) r = r.filter(c => (c.productMix?.[productoF] || 0) > 0 || c.product === productoF || c.stats?.mainProduct === productoF);
    if (tipoF) r = r.filter(c => {
      const compra = c.activity?.compraOps || 0;
      const venta = c.activity?.ventaOps || 0;
      return tipoF === "Compra" ? compra >= venta : venta > compra;
    });
    if (actividad3mF === "con") r = r.filter(c => (c.activity?.volumeUsd3m || 0) > 0);
    if (actividad3mF === "sin") r = r.filter(c => (c.activity?.volumeUsd3m || 0) <= 0);
    const spreadMin = Number(spreadMinF);
    const spreadMax = Number(spreadMaxF);
    const rofMin = Number(rofMinF);
    const rofMax = Number(rofMaxF);
    if (Number.isFinite(spreadMin) && spreadMinF !== "") r = r.filter(c => (c.activity?.spreadAvg?.bps ?? c.stats.avgAcceptedSpread ?? 0) >= spreadMin);
    if (Number.isFinite(spreadMax) && spreadMaxF !== "") r = r.filter(c => (c.activity?.spreadAvg?.bps ?? c.stats.avgAcceptedSpread ?? 0) <= spreadMax);
    if (Number.isFinite(rofMin) && rofMinF !== "") r = r.filter(c => (c.activity?.totalRevenue ?? 0) >= rofMin);
    if (Number.isFinite(rofMax) && rofMaxF !== "") r = r.filter(c => (c.activity?.totalRevenue ?? 0) <= rofMax);
    if (soloNunca) r = r.filter(c => (c.activity?.activeMonths12m || 0) === 0);
    if (soloRiesgo) r = r.filter(c => c.activity?.risk);
    r = [...r].sort((a, b) => {
      const ap = window.KYO.isClientPinned(a.cu) ? 1 : 0;
      const bp = window.KYO.isClientPinned(b.cu) ? 1 : 0;
      if (ap !== bp) return bp - ap;
      if (sort === "vol") return (b.activity?.volumeUsd ?? b.stats.totalVolumeUSD) - (a.activity?.volumeUsd ?? a.stats.totalVolumeUSD);
      if (sort === "spread") return (b.activity?.spreadAvg?.bps ?? b.stats.avgAcceptedSpread) - (a.activity?.spreadAvg?.bps ?? a.stats.avgAcceptedSpread);
      if (sort === "inactivo") return (b.activity?.monthsSinceLast ?? 0) - (a.activity?.monthsSinceLast ?? 0);
      return a.name.localeCompare(b.name);
    });
    return r;
  }, [clients, q, sort, monthRange, monthRangeMode, monthRules, monthOptions, soloRiesgo, soloNunca, rofF, productoF, tipoF, actividad3mF, spreadMinF, spreadMaxF, rofMinF, rofMaxF, pinV]);

  const pinnedCount = rows.filter(c => window.KYO.isClientPinned(c.cu)).length;
  const riskCount = clients.filter(c => c.activity?.risk).length;
  // Paginate the (already cartera-filtered) roster so books with thousands of
  // clients don't render every row at once. Clamp the page to the current range.
  const totalPages = Math.max(1, Math.ceil(rows.length / ROSTER_PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const pageRows = rows.slice(safePage * ROSTER_PAGE_SIZE, (safePage + 1) * ROSTER_PAGE_SIZE);
  const chip = (on, color) => ({ cursor: "pointer", padding: "6px 13px", fontSize: 12.5, fontWeight: 600,
    background: on ? (color || "var(--ink)") : "var(--surface)", color: on ? "#fff" : "var(--ink-2)",
    border: "1px solid " + (on ? (color || "var(--ink)") : "var(--line)") });

  return (
    <div className="fade-up" style={{ maxWidth: 1320, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 22, flexWrap: "wrap", gap: 14 }}>
        <div>
          <div className="eyebrow">Client Intelligence</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Clientes</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>
            {clients.length} clientes · actividad mensual, spreads cobrados y alertas de riesgo.
            {riskCount > 0 && <b style={{ color: "var(--reject)" }}> · {riskCount} en riesgo</b>}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          {window.PortfolioSelector && <PortfolioSelector compact />}
          <button onClick={() => navigate("clients", { cu: "featured" })} style={{ display: "flex", alignItems: "center", gap: 7, padding: "9px 14px", borderRadius: 11, fontSize: 12.5, fontWeight: 700, color: "var(--gold-600)", background: "var(--gold-soft)", border: "1px solid color-mix(in srgb, var(--gold-600) 25%, #fff)" }}>
            <Icon name="sparkles" size={14} strokeWidth={2.2} />Featured Hoy
          </button>
          <div style={{ display: "flex", alignItems: "center", gap: 9, background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, padding: "9px 13px", width: 230 }}>
            <Icon name="search" size={16} style={{ color: "var(--muted)" }} />
            <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar cliente o CU…" style={{ border: "none", outline: "none", fontSize: 13.5, width: "100%", background: "transparent" }} />
          </div>
          <select value={sort} onChange={e => setSort(e.target.value)} style={{ border: "1px solid var(--line)", borderRadius: 11, padding: "0 14px", height: 38, fontSize: 13, fontWeight: 600, background: "var(--surface)", color: "var(--ink-2)" }}>
            <option value="vol">Volumen</option>
            <option value="spread">Spread promedio</option>
            <option value="inactivo">Meses sin operar</option>
            <option value="name">Nombre</option>
          </select>
        </div>
      </div>

      {/* Filtros combinables */}
      <div style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap", alignItems: "center" }}>
        <MonthRangeFilter months={monthOptions} range={monthRange} setRange={setMonthRange} mode={monthRangeMode} setMode={setMonthRangeMode} />
        {/* Filtro antiguo: regla por mes específico (combinable con el slider) */}
        <select value={monthModeDraft} onChange={e => setMonthModeDraft(e.target.value)} style={{ height: 32, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 600, padding: "0 10px", color: "var(--ink-2)" }}>
          <option value="no-opero">No operó en…</option>
          <option value="opero">Sí operó en…</option>
        </select>
        <select value={monthDraft} onChange={e => setMonthDraft(e.target.value)} style={{ height: 32, borderRadius: 9, border: "1px solid " + (monthDraft ? "var(--blue)" : "var(--line)"), background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px", color: monthDraft ? "var(--blue)" : "var(--muted)" }}>
          <option value="">— mes —</option>
          {monthOptions.map(m => <option key={m.key} value={m.key}>{m.label}</option>)}
        </select>
        <button onClick={addMonthRule} disabled={!monthDraft} className="pill" style={{ height: 32, borderRadius: 9, padding: "0 11px", fontSize: 12, fontWeight: 800, background: monthDraft ? "var(--blue)" : "var(--surface-3)", color: monthDraft ? "#fff" : "var(--muted-2)", border: "1px solid " + (monthDraft ? "var(--blue)" : "var(--line)") }}>Agregar</button>
        {monthRules.map(rule => (
          <button key={rule.id} onClick={() => removeMonthRule(rule.id)} className="pill" title="Quitar filtro" style={{ height: 32, borderRadius: 9, padding: "0 10px", fontSize: 12, fontWeight: 800, background: "var(--blue-tint)", color: "var(--blue)", border: "1px solid var(--blue-soft)" }}>
            {rule.mode === "opero" ? "Operó en " : "No operó en "}{monthLabel(rule.month)} <Icon name="x" size={12} strokeWidth={2.4} />
          </button>
        ))}
        {rofOptions.length > 0 && (
          <select value={rofF} onChange={e => setRofF(e.target.value)} style={{ height: 32, borderRadius: 9, border: "1px solid " + (rofF ? "var(--blue)" : "var(--line)"), background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px", color: rofF ? "var(--blue)" : "var(--muted)" }}>
            <option value="">— ROF —</option>
            {rofOptions.map(r => <option key={r} value={r}>{r}</option>)}
          </select>
        )}
        <select value={productoF} onChange={e => setProductoF(e.target.value)} style={{ height: 32, borderRadius: 9, border: "1px solid " + (productoF ? "var(--blue)" : "var(--line)"), background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px", color: productoF ? "var(--blue)" : "var(--muted)" }}>
          <option value="">Producto</option>
          {productOptions.map(p => <option key={p} value={p}>{p}</option>)}
        </select>
        <select value={tipoF} onChange={e => setTipoF(e.target.value)} style={{ height: 32, borderRadius: 9, border: "1px solid " + (tipoF ? "var(--blue)" : "var(--line)"), background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px", color: tipoF ? "var(--blue)" : "var(--muted)" }}>
          <option value="">Compra/Venta</option>
          <option value="Compra">Más compra</option>
          <option value="Venta">Más venta</option>
        </select>
        <select value={actividad3mF} onChange={e => setActividad3mF(e.target.value)} style={{ height: 32, borderRadius: 9, border: "1px solid " + (actividad3mF ? "var(--blue)" : "var(--line)"), background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px", color: actividad3mF ? "var(--blue)" : "var(--muted)" }}>
          <option value="">Actividad 3M</option>
          <option value="con">Con flujo 3M</option>
          <option value="sin">Sin flujo 3M</option>
        </select>
        <input type="number" value={spreadMinF} onChange={e => setSpreadMinF(e.target.value)} placeholder="Spread ≥ bps" style={{ height: 32, width: 112, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px" }} />
        <input type="number" value={spreadMaxF} onChange={e => setSpreadMaxF(e.target.value)} placeholder="Spread ≤ bps" style={{ height: 32, width: 112, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px" }} />
        <input type="number" value={rofMinF} onChange={e => setRofMinF(e.target.value)} placeholder="ROF ≥ $" style={{ height: 32, width: 96, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px" }} />
        <input type="number" value={rofMaxF} onChange={e => setRofMaxF(e.target.value)} placeholder="ROF ≤ $" style={{ height: 32, width: 96, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 700, padding: "0 10px" }} />
        <button onClick={() => setSoloNunca(!soloNunca)} className="pill" style={chip(soloNunca, "var(--blue)")}>Nunca operó (12M)</button>
        <button onClick={() => setSoloRiesgo(!soloRiesgo)} className="pill" style={chip(soloRiesgo, "var(--reject)")}>⚠ En riesgo</button>
        {(monthRange || monthRules.length || soloNunca || soloRiesgo || rofF || productoF || tipoF || actividad3mF || spreadMinF || spreadMaxF || rofMinF || rofMaxF) && (
          <button onClick={() => { setMonthRange(null); setMonthRules([]); setMonthDraft(""); setSoloNunca(false); setSoloRiesgo(false); setRofF(""); setProductoF(""); setTipoF(""); setActividad3mF(""); setSpreadMinF(""); setSpreadMaxF(""); setRofMinF(""); setRofMaxF(""); }} style={{ fontSize: 12, fontWeight: 700, color: "var(--muted)" }}>Limpiar filtros</button>
        )}
        <span style={{ marginLeft: "auto", fontSize: 12.5, color: "var(--muted)" }}>{rows.length} {rows.length === 1 ? "cliente" : "clientes"}</span>
      </div>

      {pinnedCount > 0 && (
        <div style={{ display: "flex", alignItems: "center", gap: 7, margin: "0 0 10px 2px", fontSize: 12, color: "var(--muted)" }}>
          <Icon name="bookmark" size={13} strokeWidth={2} style={{ color: "var(--gold-600)" }} />
          {pinnedCount} {pinnedCount === 1 ? "cliente fijado" : "clientes fijados"} arriba
        </div>
      )}
      <div className="card" style={{ overflow: "hidden" }}>
        <div style={{ display: "grid", gridTemplateColumns: "30px 1.35fr 1.35fr 0.7fr 1.55fr 0.9fr 0.85fr 0.8fr 30px", padding: "12px 16px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)", gap: 9 }}>
          {["", "Cliente", "Actividad mensual (12M)", "ROF", "Spreads hist. / 3M", "Última cotización", "Volumen total", "Estado", ""].map((h, i) => <span key={i} className="eyebrow" style={{ fontSize: 10.5 }}>{h}</span>)}
        </div>
        {rows.length === 0 && (
          <div style={{ padding: "34px 20px", textAlign: "center", color: "var(--muted)", fontSize: 13.5 }}>Sin clientes para esta combinación de filtros.</div>
        )}
        {pageRows.map((c, i) => {
          const pinned = window.KYO.isClientPinned(c.cu);
          const act = c.activity;
          const q0 = act?.lastQuote || (c.quotes || []).find(q => q.product === "Spot" && q.spreadQuoted != null);
          const lastQuote = q0 ? {
            spread: q0.spread ?? q0.spreadQuoted,
            tc: q0.tc,
          } : null;
          return (
          <div key={c.cu} role="button" tabIndex={0} onClick={() => navigate("clients", { cu: c.cu })}
            onKeyDown={e => { if (e.key === "Enter") navigate("clients", { cu: c.cu }); }} style={{
            display: "grid", gridTemplateColumns: "30px 1.35fr 1.35fr 0.7fr 1.55fr 0.9fr 0.85fr 0.8fr 30px", alignItems: "center", width: "100%", textAlign: "left", cursor: "pointer", gap: 9,
            padding: "12px 16px", borderBottom: i < pageRows.length - 1 ? "1px solid var(--line-2)" : "none", transition: "background .12s",
            background: pinned ? "color-mix(in srgb, var(--gold-600) 5%, transparent)" : "transparent" }}
            onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = pinned ? "color-mix(in srgb, var(--gold-600) 5%, transparent)" : "transparent"}>
            <button onClick={e => togglePin(e, c.cu)} title={pinned ? "Quitar de fijados" : "Fijar cliente"} style={{
              display: "grid", placeItems: "center", width: 26, height: 26, borderRadius: 7,
              color: pinned ? "var(--gold-600)" : "var(--muted-2)", background: pinned ? "var(--gold-soft)" : "transparent" }}>
              <Icon name="bookmark" size={15} strokeWidth={pinned ? 2.4 : 1.8} style={pinned ? { fill: "var(--gold-600)" } : undefined} />
            </button>
            <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
              <Avatar name={c.name} size={38} />
              <div style={{ lineHeight: 1.3, minWidth: 0 }}>
                <div style={{ fontSize: 14, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{c.name}</div>
                <div className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{c.cu}{c.ejecutivo ? " · " + c.ejecutivo : ""}</div>
              </div>
            </div>
            <ActivityHeatmap activity={act} />
            <div style={{ lineHeight: 1.3 }}>
              {act?.totalRevenue > 0 ? (
                <span className="mono" style={{ fontSize: 13.5, fontWeight: 700, color: "var(--green-700)" }}>{fmt.usd(act.totalRevenue)}</span>
              ) : <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>}
              {act?.totalRevenue3m > 0 && (
                <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>3M: {fmt.usd(act.totalRevenue3m)}</div>
              )}
            </div>
            <SpreadRangeCell activity={act} />
            <LastQuoteCell quote={lastQuote} />
            <div style={{ lineHeight: 1.3 }}>
              <span className="mono" style={{ fontSize: 13.5, fontWeight: 700 }}>{fmt.usd(act?.volumeUsd ?? c.stats.totalVolumeUSD)}</span>
              {act?.volumePen != null && <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>{fmt.sol(act.volumePen)}</div>}
            </div>
            <div>
              {act?.risk ? (
                <span className="pill" title={act.riskReason} style={{ fontSize: 10.5, padding: "3px 9px", background: "var(--reject-soft)", color: "var(--reject)" }}>⚠ En riesgo</span>
              ) : (act?.activeMonths12m || 0) === 0 ? (
                <span className="pill" style={{ fontSize: 10.5, padding: "3px 9px", background: "var(--surface-3)", color: "var(--muted)" }}>Sin actividad 12M</span>
              ) : (act?.monthsSinceLast || 0) <= 1 ? (
                <span className="pill" style={{ fontSize: 10.5, padding: "3px 9px", background: "var(--green-soft)", color: "var(--green-700)" }}>Activo</span>
              ) : (
                <span className="pill" style={{ fontSize: 10.5, padding: "3px 9px", background: "var(--negotiate-soft)", color: "var(--negotiate)" }}>{act.monthsSinceLast} m. sin operar</span>
              )}
            </div>
            <div style={{ display: "grid", placeItems: "center", color: "var(--muted-2)" }}><Icon name="chevronR" size={16} /></div>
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

function ClientsFeaturedView({ navigate }) {
  const { fmt } = window.KYO;
  const [horizon, setHorizon] = useStateCl("day");
  const [data, setData] = useStateCl(null);
  const [loading, setLoading] = useStateCl(true);
  const [error, setError] = useStateCl("");
  const [prodF, setProdF] = useStateCl("all");
  const [dirF, setDirF] = useStateCl("all");
  const [version, setVersion] = useStateCl(0);

  useEffectCl(() => {
    // La vista "Hoy" usa /api/featured; las vistas semanal/mensual usan el
    // calendario (FeaturedCalendar) con su propio fetch. Cargamos "day" una vez
    // para la tarjeta-grid de hoy y el badge del modelo en la cabecera.
    let cancelled = false;
    setLoading(true);
    window.KYO.loadFeatured("day")
      .then(d => { if (!cancelled) { setData(d); setError(""); } })
      .catch(e => { if (!cancelled) setError(e.message || "Featured no disponible."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffectCl(() => {
    const onUser = () => setVersion(v => v + 1);
    window.addEventListener("kyo:user-updated", onUser);
    return () => window.removeEventListener("kyo:user-updated", onUser);
  }, []);

  const allFeaturedRows = useMemoCl(() => {
    let r = window.KYO.getVisibleFeatured(data);
    if (prodF !== "all") r = r.filter(x => x.product === prodF);
    if (dirF !== "all") r = r.filter(x => x.direction === dirF);
    return r;
  }, [data, prodF, dirF, version]);

  const rows = useMemoCl(() =>
    allFeaturedRows.filter(x => (x.probability || 0) >= 0.60)
  , [allFeaturedRows]);

  const atRiskRows = useMemoCl(() =>
    allFeaturedRows.filter(x =>
      (x.probability || 0) < 0.60 &&
      x.monthsSinceLast != null &&
      x.monthsSinceLast >= 2 &&
      x.monthsSinceLast <= 5
    )
  , [allFeaturedRows]);

  const chip = (on, color) => ({ cursor: "pointer", padding: "6px 13px", fontSize: 12.5, fontWeight: 600,
    background: on ? (color || "var(--ink)") : "var(--surface)", color: on ? "#fff" : "var(--ink-2)",
    border: "1px solid " + (on ? (color || "var(--ink)") : "var(--line)") });
  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <button onClick={() => navigate("clients")} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13.5, fontWeight: 600, color: "var(--muted)", marginBottom: 16 }}>
        <Icon name="chevronL" size={15} strokeWidth={2.2} />Clientes
      </button>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 18, flexWrap: "wrap", gap: 14 }}>
        <div>
          <div className="eyebrow">Clientes · Featured</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em", display: "flex", alignItems: "center", gap: 10 }}>
            Clientes que cotizarán hoy
            {data && <span className="pill" style={{ fontSize: 11, padding: "4px 10px", background: "var(--gold-soft)", color: "var(--gold-600)" }}>{data.modelTrained ? "LogReg + Gradient Boosting" : "Heurístico"}</span>}
          </h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>
            {horizon === "day"
              ? "Clientes con ≥ 60% de probabilidad de operar hoy."
              : horizon === "week"
                ? "Calendario semanal (Lun–Vie): clientes con ≥ 50% de operar cada día."
                : "Calendario mensual: clientes con ≥ 50% de operar cada día. Navega a fechas futuras para ver quién operaría."}
          </p>
        </div>
        {window.PortfolioSelector && <PortfolioSelector compact />}
      </div>

      {/* Filtros: producto, compra/venta, horizonte (día/semana/mes) */}
      <div style={{ display: "flex", gap: 8, marginBottom: 18, flexWrap: "wrap", alignItems: "center" }}>
        <div style={{ display: "flex", gap: 7 }}>
          {[["day", "Hoy"], ["week", "Vista semanal"], ["month", "Vista mensual"]].map(([k, l]) => (
            <button key={k} onClick={() => setHorizon(k)} className="pill" style={chip(horizon === k, "var(--gold-600)")}>{l}</button>
          ))}
        </div>
        <span style={{ width: 1, height: 22, background: "var(--line)" }} />
        <div style={{ display: "flex", gap: 7 }}>
          {["all", "Spot", "Forward", "Swap"].map(p => (
            <button key={p} onClick={() => setProdF(p)} className="pill" style={chip(prodF === p)}>{p === "all" ? "Todo producto" : p}</button>
          ))}
        </div>
        <div style={{ display: "flex", gap: 7 }}>
          {["all", "Compra", "Venta"].map(d => (
            <button key={d} onClick={() => setDirF(d)} className="pill" style={chip(dirF === d, d === "Venta" ? "var(--blue)" : "var(--green-700)")}>{d === "all" ? "Compra y venta" : d}</button>
          ))}
        </div>
      </div>

      {error && <div style={{ padding: "11px 14px", borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13, marginBottom: 14 }}>{error}</div>}
      {loading && <div style={{ padding: 20, fontSize: 13, color: "var(--muted)" }}>Calculando probabilidades…</div>}

      {horizon !== "day" ? (
        <FeaturedCalendar view={horizon} navigate={navigate} prodF={prodF} dirF={dirF} />
      ) : (<>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 14 }}>
        {rows.map(r => {
          const pct = Math.round((r.probability || 0) * 100);
          const probCol = pct >= 65 ? "var(--green-700)" : pct >= 40 ? "var(--gold-600)" : "var(--muted)";
          const dirCol = r.direction === "Venta" ? "var(--blue)" : "var(--green-700)";
          const lastTxt = r.monthsSinceLast == null ? null
            : r.monthsSinceLast <= 0 ? "operó este mes"
            : r.monthsSinceLast === 1 ? "hace 1 mes"
            : "hace " + r.monthsSinceLast + " meses";
          return (
            <button key={r.cu} onClick={() => navigate("clients", { cu: r.cu })} className="card" style={{ padding: "15px 15px 12px", textAlign: "left", cursor: "pointer", display: "flex", flexDirection: "column", gap: 10, transition: "box-shadow .15s, transform .15s" }}
              onMouseEnter={e => { e.currentTarget.style.boxShadow = "var(--sh-2)"; e.currentTarget.style.transform = "translateY(-1px)"; }}
              onMouseLeave={e => { e.currentTarget.style.boxShadow = "var(--sh-1)"; e.currentTarget.style.transform = "none"; }}>

              {/* Cabecera: probabilidad de operar HOY + dirección esperada */}
              <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between" }}>
                <div style={{ lineHeight: 1 }}>
                  <span className="mono" style={{ fontSize: 25, fontWeight: 800, letterSpacing: "-0.02em", color: probCol }}>{pct}%</span>
                  <div style={{ fontSize: 9.5, color: "var(--muted)", marginTop: 3, textTransform: "uppercase", letterSpacing: "0.04em" }}>prob. de operar hoy</div>
                </div>
                <span className="pill" style={{ fontSize: 10.5, padding: "3px 9px", fontWeight: 700, background: "color-mix(in srgb," + dirCol + " 12%, #fff)", color: dirCol }}>{r.direction}</span>
              </div>

              {/* Identidad del cliente: nombre prominente, CU secundario */}
              <div style={{ lineHeight: 1.25 }}>
                <div style={{ fontSize: 14, fontWeight: 750, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.name || r.cu}>{r.name || r.cu}</div>
                <div className="mono" style={{ fontSize: 10.5, color: "var(--muted-2)" }}>CU {r.cu}</div>
              </div>

              {/* Predicción del día: monto estimado claramente etiquetado */}
              <div style={{ background: "var(--surface-2)", borderRadius: 9, padding: "8px 10px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <span style={{ fontSize: 10, color: "var(--muted)", textTransform: "uppercase", letterSpacing: "0.03em" }}>Monto estimado hoy</span>
                <span className="mono" style={{ fontSize: 15, fontWeight: 800, color: "var(--ink)" }}>≈ {fmt.usd(r.amountUsd || 0)}</span>
              </div>

              {/* Contexto histórico */}
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10.5, color: "var(--muted)", gap: 6 }}>
                <span>{r.opsHist} ops. hist.</span>
                {r.acceptanceRate != null && <span>{r.acceptanceRate}% acept.</span>}
                {lastTxt && <span>{lastTxt}</span>}
              </div>

            </button>
          );
        })}
      </div>
      {!loading && !rows.length && !error && (
        <div className="card" style={{ padding: "44px 30px", textAlign: "center", color: "var(--muted)", fontSize: 13.5 }}>
          Sin clientes featured con estos filtros en la cartera activa.
        </div>
      )}

      {/* En riesgo: activos en los últimos 5 meses pero sin operar hace 2+ meses */}
      {!loading && atRiskRows.length > 0 && (
        <div style={{ marginTop: 32 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
            <span style={{ width: 8, height: 8, borderRadius: 99, background: "var(--gold-600)", display: "inline-block" }} />
            <div className="eyebrow" style={{ color: "var(--gold-600)" }}>En riesgo · {atRiskRows.length} cliente{atRiskRows.length > 1 ? "s" : ""}</div>
            <span style={{ fontSize: 12.5, color: "var(--muted)" }}>Operaban con frecuencia — llevan 2–5 meses sin operar</span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 14 }}>
            {atRiskRows.map(r => {
              const pct = Math.round((r.probability || 0) * 100);
              const dirCol = r.direction === "Venta" ? "var(--blue)" : "var(--green-700)";
              const lastTxt = r.monthsSinceLast == null ? null
                : r.monthsSinceLast === 1 ? "hace 1 mes"
                : "hace " + r.monthsSinceLast + " meses";
              return (
                <button key={r.cu} onClick={() => navigate("clients", { cu: r.cu })} className="card" style={{ padding: "15px 15px 12px", textAlign: "left", cursor: "pointer", display: "flex", flexDirection: "column", gap: 10, transition: "box-shadow .15s, transform .15s", borderTop: "2.5px solid var(--gold-600)" }}
                  onMouseEnter={e => { e.currentTarget.style.boxShadow = "var(--sh-2)"; e.currentTarget.style.transform = "translateY(-1px)"; }}
                  onMouseLeave={e => { e.currentTarget.style.boxShadow = "var(--sh-1)"; e.currentTarget.style.transform = "none"; }}>
                  <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between" }}>
                    <div style={{ lineHeight: 1 }}>
                      <span className="mono" style={{ fontSize: 22, fontWeight: 800, letterSpacing: "-0.02em", color: "var(--gold-600)" }}>{pct}%</span>
                      <div style={{ fontSize: 9.5, color: "var(--muted)", marginTop: 3, textTransform: "uppercase", letterSpacing: "0.04em" }}>prob. hoy</div>
                    </div>
                    <span className="pill" style={{ fontSize: 10.5, padding: "3px 9px", fontWeight: 700, background: "var(--gold-soft)", color: "var(--gold-600)" }}>En riesgo</span>
                  </div>
                  <div style={{ lineHeight: 1.25 }}>
                    <div style={{ fontSize: 14, fontWeight: 750, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.name || r.cu}>{r.name || r.cu}</div>
                    <div className="mono" style={{ fontSize: 10.5, color: "var(--muted-2)" }}>CU {r.cu}</div>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10.5, color: "var(--muted)", gap: 6 }}>
                    <span>{r.opsHist} ops. hist.</span>
                    {r.acceptanceRate != null && <span>{r.acceptanceRate}% acept.</span>}
                    {lastTxt && <span style={{ color: "var(--gold-600)", fontWeight: 700 }}>{lastTxt}</span>}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}
      </>)}
    </div>
  );
}

/* =========== Calendario predictivo (Vista semanal / mensual) =========== */
/* Semanal: tabla Lun–Vie con los clientes que el modelo predice ≥50% ese día.
   Mensual: rejilla de semanas, máx 4 clientes por día + "ver N más"; al hacer
   clic en un día se abre el detalle con TODOS los clientes de esa fecha exacta.
   Navegable a cualquier semana/mes futuro. */
function isoLocal(d) {
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}
const WD_LABELS = ["Lun", "Mar", "Mié", "Jue", "Vie"];

function FeaturedCalendar({ view, navigate, prodF, dirF }) {
  const { fmt } = window.KYO;
  const [anchor, setAnchor] = useStateCl(() => isoLocal(new Date()));
  const [data, setData] = useStateCl(null);
  const [loading, setLoading] = useStateCl(true);
  const [error, setError] = useStateCl("");
  const [selectedDay, setSelectedDay] = useStateCl(null);
  const [version, setVersion] = useStateCl(0);
  const todayIso = isoLocal(new Date());

  useEffectCl(() => {
    let cancelled = false;
    setLoading(true);
    setSelectedDay(null);
    window.KYO.loadFeaturedCalendar(view, anchor)
      .then(d => {
        if (cancelled) return;
        setData(d);
        setError(d && d.demo ? "El calendario predictivo requiere un libro cargado (Excel)." : "");
      })
      .catch(e => { if (!cancelled) setError(e.message || "Calendario no disponible."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [view, anchor]);

  useEffectCl(() => {
    const onUser = () => setVersion(v => v + 1);
    window.addEventListener("kyo:user-updated", onUser);
    return () => window.removeEventListener("kyo:user-updated", onUser);
  }, []);

  // Días visibles (cartera/ejecutivo) + filtros producto/dirección.
  const days = useMemoCl(() => {
    const raw = window.KYO.getVisibleFeaturedCalendar(data);
    if (prodF === "all" && dirF === "all") return raw;
    const out = {};
    Object.entries(raw).forEach(([iso, rows]) => {
      out[iso] = rows.filter(r =>
        (prodF === "all" || r.product === prodF) &&
        (dirF === "all" || r.direction === dirF));
    });
    return out;
  }, [data, prodF, dirF, version]);

  const shift = (deltaDays) => {
    const d = new Date(anchor + "T00:00:00");
    d.setDate(d.getDate() + deltaDays);
    setAnchor(isoLocal(d));
  };
  const shiftMonth = (delta) => {
    const d = new Date(anchor + "T00:00:00");
    d.setMonth(d.getMonth() + delta, 1);
    setAnchor(isoLocal(d));
  };
  const goToday = () => setAnchor(todayIso);

  const navBtn = { display: "flex", alignItems: "center", gap: 6, padding: "7px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12.5, fontWeight: 700, color: "var(--ink-2)" };

  // Rango/título legible
  const anchorDate = new Date(anchor + "T00:00:00");
  const monthTitle = fmt.monthYear(isoLocal(anchorDate).slice(0, 7));
  const weekMon = (() => { const d = new Date(anchor + "T00:00:00"); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return d; })();
  const weekFri = (() => { const d = new Date(weekMon); d.setDate(d.getDate() + 4); return d; })();

  const clientRow = (r, i, arr) => {
    const pct = Math.round((r.probability || 0) * 100);
    const dirCol = r.direction === "Venta" ? "var(--blue)" : "var(--green-700)";
    return (
      <button key={r.cu} onClick={() => navigate("clients", { cu: r.cu })}
        style={{ display: "flex", alignItems: "center", gap: 7, width: "100%", textAlign: "left", padding: "5px 7px", borderRadius: 7, background: "var(--surface-2)", border: "1px solid var(--line-2)", cursor: "pointer" }}
        onMouseEnter={e => e.currentTarget.style.background = "var(--surface-3)"}
        onMouseLeave={e => e.currentTarget.style.background = "var(--surface-2)"}>
        <span className="mono" style={{ fontSize: 11, fontWeight: 800, color: pct >= 65 ? "var(--green-700)" : "var(--gold-600)", flexShrink: 0, width: 30 }}>{pct}%</span>
        <span style={{ fontSize: 11.5, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1, minWidth: 0 }} title={r.name}>{r.name}</span>
        <span style={{ width: 6, height: 6, borderRadius: 99, background: dirCol, flexShrink: 0 }} title={r.direction} />
      </button>
    );
  };

  const header = (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14, gap: 10, flexWrap: "wrap" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <button onClick={() => view === "week" ? shift(-7) : shiftMonth(-1)} style={navBtn}><Icon name="chevronL" size={14} strokeWidth={2.2} />Anterior</button>
        <button onClick={goToday} style={{ ...navBtn, color: "var(--green-700)", background: "var(--green-soft)", border: "1px solid color-mix(in srgb, var(--green-700) 22%, #fff)" }}>Hoy</button>
        <button onClick={() => view === "week" ? shift(7) : shiftMonth(1)} style={navBtn}>Siguiente<Icon name="chevronR" size={14} strokeWidth={2.2} /></button>
      </div>
      <div style={{ fontSize: 15, fontWeight: 800, textTransform: "capitalize" }}>
        {view === "week"
          ? (fmt.date(isoLocal(weekMon)) + " — " + fmt.date(isoLocal(weekFri)))
          : monthTitle}
      </div>
    </div>
  );

  if (error) return (<><div style={{ padding: "11px 14px", borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13 }}>{error}</div></>);

  return (
    <div>
      {header}
      {loading && <div style={{ padding: 20, fontSize: 13, color: "var(--muted)" }}>Calculando probabilidades del periodo…</div>}
      {!loading && view === "week" && <WeekGrid days={days} clientRow={clientRow} weekMon={weekMon} todayIso={todayIso} />}
      {!loading && view === "month" && (
        <MonthGrid days={days} anchorIso={anchor} todayIso={todayIso} onPickDay={setSelectedDay} fmt={fmt} />
      )}
      {!loading && selectedDay && (
        <DayDetail iso={selectedDay} rows={days[selectedDay] || []} onClose={() => setSelectedDay(null)} clientRow={clientRow} fmt={fmt} navigate={navigate} />
      )}
    </div>
  );
}

/* Semana: 5 columnas Lun–Vie, cada una lista los clientes del día. */
function WeekGrid({ days, clientRow, weekMon, todayIso }) {
  const cols = [];
  for (let i = 0; i < 5; i++) {
    const d = new Date(weekMon); d.setDate(weekMon.getDate() + i);
    cols.push(isoLocal(d));
  }
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 10, alignItems: "start" }}>
      {cols.map((iso, i) => {
        const rows = days[iso] || [];
        const isToday = iso === todayIso;
        return (
          <div key={iso} className="card" style={{ padding: 10, minHeight: 120, border: isToday ? "1.5px solid var(--green)" : "1px solid var(--line)", boxShadow: "none" }}>
            <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 8 }}>
              <span style={{ fontSize: 12, fontWeight: 800, color: isToday ? "var(--green-700)" : "var(--ink-2)" }}>{WD_LABELS[i]}</span>
              <span className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>{iso.slice(8, 10)}-{window.KYO.fmt.monthYear(iso.slice(0, 7)).split(" ")[0]}</span>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
              {rows.length === 0 && <span style={{ fontSize: 11, color: "var(--muted-2)" }}>—</span>}
              {rows.slice(0, 12).map(clientRow)}
              {rows.length > 12 && <span style={{ fontSize: 10.5, color: "var(--muted)", padding: "2px 4px" }}>+{rows.length - 12} más</span>}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* Mes: rejilla de semanas Lun–Vie; máx 4 clientes/día + "ver N más" (→ detalle). */
function MonthGrid({ days, anchorIso, todayIso, onPickDay, fmt }) {
  const a = new Date(anchorIso + "T00:00:00");
  const year = a.getFullYear(), month = a.getMonth();
  const first = new Date(year, month, 1);
  const mon = new Date(first); mon.setDate(first.getDate() - ((first.getDay() + 6) % 7));
  const last = new Date(year, month + 1, 0);
  const weeks = [];
  let cur = new Date(mon);
  while (cur <= last) {
    const wk = [];
    for (let i = 0; i < 5; i++) { const d = new Date(cur); d.setDate(cur.getDate() + i); wk.push(d); }
    weeks.push(wk);
    cur.setDate(cur.getDate() + 7);
  }
  return (
    <div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 8, marginBottom: 8 }}>
        {WD_LABELS.map(w => <div key={w} className="eyebrow" style={{ fontSize: 10.5, textAlign: "center" }}>{w}</div>)}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {weeks.map((wk, wi) => (
          <div key={wi} style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 8 }}>
            {wk.map(d => {
              const iso = isoLocal(d);
              const inMonth = d.getMonth() === month;
              const rows = days[iso] || [];
              const isToday = iso === todayIso;
              return (
                <div key={iso} className="card" style={{ padding: 8, minHeight: 104, boxShadow: "none",
                  border: isToday ? "1.5px solid var(--green)" : "1px solid var(--line)",
                  background: inMonth ? "var(--surface)" : "var(--surface-2)", opacity: inMonth ? 1 : 0.5 }}>
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
                    <span style={{ fontSize: 12, fontWeight: 800, color: isToday ? "var(--green-700)" : "var(--ink-2)" }}>{d.getDate()}</span>
                    {inMonth && rows.length > 0 && <span className="pill" style={{ fontSize: 9.5, padding: "1px 6px", background: "var(--gold-soft)", color: "var(--gold-600)" }}>{rows.length}</span>}
                  </div>
                  {inMonth && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                      {rows.slice(0, 4).map(r => {
                        const dirCol = r.direction === "Venta" ? "var(--blue)" : "var(--green-700)";
                        return (
                          <button key={r.cu} onClick={() => onPickDay(iso)} title={r.name + " · " + Math.round((r.probability || 0) * 100) + "%"}
                            style={{ display: "flex", alignItems: "center", gap: 4, textAlign: "left", fontSize: 10, padding: "2px 4px", borderRadius: 5, background: "var(--surface-2)", overflow: "hidden", whiteSpace: "nowrap", textOverflow: "ellipsis", cursor: "pointer" }}>
                            <span style={{ width: 5, height: 5, borderRadius: 99, background: dirCol, flexShrink: 0 }} />
                            <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{r.name}</span>
                          </button>
                        );
                      })}
                      {rows.length > 4 && (
                        <button onClick={() => onPickDay(iso)} style={{ fontSize: 10, fontWeight: 700, color: "var(--green-700)", textAlign: "left", padding: "1px 4px" }}>
                          ver {rows.length - 4} más
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

/* Detalle de un día: TODOS los clientes que operarían esa fecha exacta. */
function DayDetail({ iso, rows, onClose, clientRow, fmt, navigate }) {
  return (
    <div className="card fade-up" style={{ marginTop: 16, padding: 18 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12, gap: 10 }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800 }}>
          {fmt.date(iso)} · {rows.length} cliente{rows.length === 1 ? "" : "s"} con ≥ 50%
        </h3>
        <button onClick={onClose} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 12.5, fontWeight: 700, color: "var(--muted)", padding: "6px 10px", borderRadius: 8, border: "1px solid var(--line)" }}>
          <Icon name="x" size={13} strokeWidth={2.2} />Cerrar
        </button>
      </div>
      {rows.length === 0 ? (
        <div style={{ padding: 16, textAlign: "center", color: "var(--muted)", fontSize: 13 }}>Ningún cliente de la cartera con ≥ 50% ese día.</div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 8 }}>
          {rows.map(r => {
            const pct = Math.round((r.probability || 0) * 100);
            const dirCol = r.direction === "Venta" ? "var(--blue)" : "var(--green-700)";
            return (
              <button key={r.cu} onClick={() => navigate("clients", { cu: r.cu })}
                style={{ display: "flex", alignItems: "center", gap: 10, textAlign: "left", padding: "9px 11px", borderRadius: 9, background: "var(--surface-2)", border: "1px solid var(--line-2)", cursor: "pointer" }}
                onMouseEnter={e => e.currentTarget.style.background = "var(--surface-3)"}
                onMouseLeave={e => e.currentTarget.style.background = "var(--surface-2)"}>
                <span className="mono" style={{ fontSize: 15, fontWeight: 800, color: pct >= 65 ? "var(--green-700)" : "var(--gold-600)", flexShrink: 0 }}>{pct}%</span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 12.5, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.name}</div>
                  <div className="mono" style={{ fontSize: 10, color: "var(--muted-2)" }}>CU {r.cu} · {r.product} · ≈ {fmt.usd(r.amountUsd || 0)}</div>
                </div>
                <span className="pill" style={{ fontSize: 10, padding: "2px 8px", fontWeight: 700, background: "color-mix(in srgb," + dirCol + " 12%, #fff)", color: dirCol, flexShrink: 0 }}>{r.direction}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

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
function ClientForecastCalendar({ c }) {
  const { fmt } = window.KYO;
  const [view, setView] = useStateCl("month"); // "week" | "month"
  const [anchor, setAnchor] = useStateCl(() => isoLocal(new Date()));
  const [data, setData] = useStateCl(null);
  const [loading, setLoading] = useStateCl(true);
  const [error, setError] = useStateCl("");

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
  const shift = (deltaDays) => { const d = new Date(anchor + "T00:00:00"); d.setDate(d.getDate() + deltaDays); setAnchor(isoLocal(d)); };
  const shiftMonth = (delta) => { const d = new Date(anchor + "T00:00:00"); d.setMonth(d.getMonth() + delta, 1); setAnchor(isoLocal(d)); };
  const goToday = () => setAnchor(todayIso);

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

  const cellBg = (p) => p == null ? "var(--surface-2)" : "color-mix(in srgb, var(--green) " + Math.round(Math.min(p, 0.99) * 72 + 6) + "%, #fff)";
  const cellFg = (p) => (p != null && p >= 0.55) ? "#fff" : "var(--ink-2)";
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
            <button onClick={() => setView("week")} style={segBtn(view === "week")}>Semana</button>
            <button onClick={() => setView("month")} style={segBtn(view === "month")}>Mes</button>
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
                        border: isPeak ? "2px solid var(--gold-600)" : isToday ? "1.5px solid var(--green)" : "1px solid var(--line-2)",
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
            <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 10.5, color: "var(--muted)" }}>
              menos
              <span style={{ display: "flex", gap: 2 }}>
                {[0.1, 0.35, 0.6, 0.85].map(v => <span key={v} style={{ width: 12, height: 12, borderRadius: 3, background: cellBg(v) }} />)}
              </span>
              más probable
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

function SpreadGauge({ c }) {
  const act = c.activity;
  const mn = act?.spreadMin?.bps ?? Math.max(1, c.stats.medianAccepted - 6);
  const med = c.stats.medianAccepted;
  const thr = c.stats.spreadThreshold;
  const mx = act?.spreadMax?.bps ?? thr + 2;
  const floor = Math.max(0, mn - 1);
  const ceil = mx + 1;
  const span = ceil - floor || 1;
  const pct = v => ((v - floor) / span) * 100;

  const zones = [
    { from: mn, to: med, color: "var(--green-soft)", label: null },
    { from: med, to: thr, color: "var(--gold-soft)", label: null },
    { from: thr, to: mx, color: "var(--reject-soft)", label: null },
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
      {c.quotes.map((q, i) => (
        <div key={i} style={{ display: "grid", gridTemplateColumns: "96px 1.1fr .9fr .9fr .8fr 1fr", alignItems: "center", padding: "11px 4px", borderBottom: i < c.quotes.length - 1 ? "1px solid var(--line-2)" : "none" }}>
          <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{window.KYO.fmt.date(q.date)}</span>
          <span style={{ fontSize: 13, fontWeight: 600 }}>{q.product}</span>
          <span className="mono" style={{ fontSize: 12.5 }}>{window.KYO.fmt.usd(q.volumeUSD)}</span>
          <SpreadTcCell spreadBps={q.spreadQuoted} tc={q.tc} tipo={q.tipo} />
          <span className="mono" style={{ fontSize: 12.5, color: q.finalSpread ? "var(--ink)" : "var(--muted-2)" }}>{q.finalSpread ? q.finalSpread + " bps" : "—"}</span>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span className="pill" style={{ fontSize: 11.5, padding: "3px 9px", background: q.accepted ? "var(--accept-soft)" : "var(--reject-soft)", color: q.accepted ? "var(--accept)" : "var(--reject)" }}>
              {q.accepted ? "Aceptado" : "Rechazado"}
            </span>
            {q.counteroffer && <span title="Contraoferta" style={{ color: "#6B5BD2" }}><Icon name="scale" size={14} /></span>}
          </div>
        </div>
      ))}
    </div>
  );
}

/* ---- REJECTED QUOTES TAB ---- */
function QuoteCaptureChat({ c, onSaved }) {
  const [text, setText] = useStateCl("");
  const [busy, setBusy] = useStateCl(false);
  const [draft, setDraft] = useStateCl(null); // parsed fields, editable
  const GUIDE = "Ej.: Rechacé Alicorp, forward 2M, coticé 15 bps, se fue con BCP a 13";

  const parse = async () => {
    if (!text.trim()) return;
    setBusy(true);
    try {
      const r = await fetch("/api/quotes/parse", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
      const d = await r.json();
      const f = (d && d.fields) || {};
      setDraft({
        producto: f.producto || c.stats.mainProduct, tipo: f.tipo || "Compra",
        volumen_usd: f.volumen_usd || "", spread: f.spread || "", tc: f.tc || "",
        spread_competidor: f.spread_competidor || "", contraoferta: f.contraoferta || "",
        motivo_rechazo: f.motivo_rechazo || "", notas: f.notas || "", estado: f.estado || "Rechazada",
      });
    } catch (e) { console.warn("[KYO] parse:", e.message); }
    setBusy(false);
  };

  const save = async () => {
    const payload = window.KYO.fx.completeQuote({ ...draft, cu: c.cu, cliente: c.name, moneda: c.pair, trader: c.stats.mainTrader, source: "chat" });
    try {
      const r = await fetch("/api/quotes", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const d = await r.json();
      if (!d.ok) throw new Error(d.error);
      setText(""); setDraft(null);
      if (onSaved) onSaved(d.quote);
    } catch (e) { console.warn("[KYO] guardar chat:", e.message); }
  };

  const field = (k, label) => (
    <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11.5 }}>
      <span style={{ color: "var(--muted)", fontWeight: 600 }}>{label}</span>
      <input value={draft[k] ?? ""} onChange={e => setDraft(d => ({ ...d, [k]: e.target.value }))}
        style={{ height: 32, padding: "0 9px", borderRadius: 8, border: "1px solid var(--line)", fontFamily: "var(--font)", fontSize: 12.5 }} />
    </label>
  );

  return (
    <div style={{ padding: 16, borderRadius: 13, background: "var(--surface-2)", border: "1px solid var(--line)", marginBottom: 16 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
        <Icon name="sparkles" size={16} strokeWidth={2} style={{ color: "var(--blue)" }} />
        <span style={{ fontSize: 13.5, fontWeight: 700 }}>Captura rápida con IA</span>
      </div>
      <div style={{ position: "relative" }}>
        {!text && <div style={{ position: "absolute", top: 10, left: 12, right: 12, color: "var(--muted-2)", fontSize: 12.5, pointerEvents: "none", opacity: 0.6 }}>{GUIDE}</div>}
        <textarea value={text} onChange={e => setText(e.target.value)} rows={2}
          style={{ width: "100%", padding: "10px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12.5, fontFamily: "var(--font)", resize: "vertical" }} />
      </div>
      <button onClick={parse} disabled={busy || !text.trim()} style={{ marginTop: 8, padding: "8px 16px", borderRadius: 9, fontSize: 12.5, fontWeight: 700, color: "#fff", background: busy || !text.trim() ? "var(--muted-2)" : "var(--blue)" }}>
        {busy ? "Procesando…" : "Procesar con IA"}
      </button>

      {draft && (
        <div className="fade-up" style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
          <div className="eyebrow" style={{ fontSize: 10, marginBottom: 10 }}>Revisa y confirma</div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
            {field("producto", "Producto")}{field("tipo", "Tipo")}{field("volumen_usd", "Volumen USD")}
            {field("spread", "Spread (bps)")}{field("tc", "TC cotizado")}{field("spread_competidor", "Competidor")}
            {field("contraoferta", "Contraoferta")}{field("motivo_rechazo", "Motivo")}{field("notas", "Notas")}
          </div>
          <button onClick={save} style={{ marginTop: 12, padding: "9px 18px", borderRadius: 9, fontSize: 13, fontWeight: 700, color: "#fff", background: "var(--green)" }}>
            <Icon name="check" size={15} strokeWidth={2.5} style={{ verticalAlign: "-2px", marginRight: 6 }} />Guardar cotización
          </button>
        </div>
      )}
    </div>
  );
}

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
      console.warn("[KYO] guardar rechazo:", e.message);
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
      <QuoteCaptureChat c={c} onSaved={(q) => setNotes(prev => [{ id: q.id, date: "Hoy", product: q.producto, pair: q.moneda, spreadQuoted: q.spread, reason: q.motivo_rechazo, competitorSpread: q.spread_competidor, counterSpread: q.contraoferta, volumeUSD: q.volumen_usd, notes: q.notas, trader: q.trader, tags: [] }, ...prev])} />
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div>
          <h3 style={{ margin: "0 0 4px", fontSize: 16, fontWeight: 700 }}>Cotizaciones rechazadas</h3>
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)" }}>Registra los rechazos para mejorar las predicciones de KYO.</p>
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

/* ---- AI NOTES SUMMARY ---- */
/* Conversaciones del cliente (prep): muestra chats importados del export
   (cerró / duración / fecha) y permite subir el Excel cuando esté listo. La
   capa de "personalidad" derivada se construirá sobre estos datos. */
function ClientChatsSection({ c }) {
  const [data, setData] = useStateCl(null);
  const [uploading, setUploading] = useStateCl(false);
  const [error, setError] = useStateCl(null);
  const fileRef = React.useRef(null);

  const refetch = React.useCallback(() => {
    fetch("/api/chats?cu=" + encodeURIComponent(c.cu)).then(r => r.json())
      .then(d => { if (d.ok) setData(d); }).catch(() => {});
  }, [c.cu]);
  React.useEffect(() => { refetch(); }, [refetch]);

  const upload = async (file) => {
    if (!file) return;
    setUploading(true); setError(null);
    try {
      const b64 = await new Promise((res, rej) => {
        const reader = new FileReader();
        reader.onerror = () => rej(new Error("No se pudo leer el archivo."));
        reader.onload = () => { const v = String(reader.result || ""); res(v.includes(",") ? v.split(",")[1] : v); };
        reader.readAsDataURL(file);
      });
      const d = await fetch("/api/chats/upload", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filename: file.name, contentBase64: b64 }) }).then(r => r.json());
      if (!d.ok) throw new Error(d.error || "No se pudo procesar.");
      refetch();
    } catch (e) { setError(e.message); }
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
  };

  const stats = (data && data.stats) || { total: 0 };
  const chats = (data && data.chats) || [];

  return (
    <div style={{ marginTop: 20, paddingTop: 16, borderTop: "1px solid var(--line)" }}>
      <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv" style={{ display: "none" }} onChange={e => upload(e.target.files && e.target.files[0])} />
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="chat" size={16} strokeWidth={2} style={{ color: "#6B5BD2" }} />Conversaciones
          {stats.total > 0 && <span className="pill mono" style={{ fontSize: 10, padding: "2px 8px", background: "var(--surface-3)", color: "var(--muted)" }}>{stats.total}</span>}
          <span className="pill" style={{ fontSize: 9.5, padding: "2px 8px", background: "var(--blue-tint)", color: "var(--blue)" }}>beta</span>
        </h3>
        <button onClick={() => fileRef.current && fileRef.current.click()} disabled={uploading} style={{ fontSize: 12, fontWeight: 700, color: "var(--ink-2)", display: "flex", alignItems: "center", gap: 5, padding: "6px 11px", borderRadius: 8, border: "1px solid var(--line)" }}>
          <Icon name="upload" size={13} strokeWidth={2} />{uploading ? "Procesando…" : "Subir export de chats"}
        </button>
      </div>
      {error && <div style={{ padding: 10, borderRadius: 9, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12, marginBottom: 10 }}>{error}</div>}
      {stats.total === 0 ? (
        <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)", lineHeight: 1.55 }}>
          Aún sin conversaciones importadas. Cuando tengas el export (fecha, CU, resultado cerró/no cerró,
          duración, monto y texto del chat), súbelo aquí: KYO lo unirá al perfil para construir la
          personalidad conversacional del cliente.
        </p>
      ) : (
        <>
          <div style={{ display: "flex", gap: 18, marginBottom: 12, fontSize: 12.5 }}>
            <span>Tasa de cierre: <b className="mono" style={{ color: "var(--green-700)" }}>{stats.tasaCierre}%</b></span>
            {stats.duracionMediaMin != null && <span>Duración media: <b className="mono">{stats.duracionMediaMin} min</b></span>}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {chats.slice(0, 5).map(ch => (
              <div key={ch.id} style={{ display: "flex", alignItems: "center", gap: 10, padding: "9px 12px", borderRadius: 10, background: "var(--surface-2)", border: "1px solid var(--line)", fontSize: 12.5 }}>
                <span className="pill" style={{ fontSize: 10, padding: "2px 8px", background: ch.cerro ? "var(--accept-soft)" : "var(--reject-soft)", color: ch.cerro ? "var(--accept)" : "var(--reject)", flexShrink: 0 }}>{ch.cerro ? "Cerró" : "No cerró"}</span>
                <span className="mono" style={{ color: "var(--muted)", flexShrink: 0 }}>{window.KYO.fmt.date(ch.fecha)}</span>
                {ch.producto && <span style={{ flexShrink: 0 }}>{ch.producto}</span>}
                {ch.duracion_min != null && <span className="mono" style={{ color: "var(--muted)", flexShrink: 0 }}>{ch.duracion_min} min</span>}
                <span style={{ color: "var(--ink-2)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{ch.resumen || ch.raw_text}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

// Module-level cache so the local-AI summary is requested once per client
// per notes-state, not on every render/tab switch.
const _aiNotesCache = {};

function AINotesSummary({ c }) {
  const ruleSummary = window.KYO.generateAINotesSummary(c);
  const cacheKey = c.cu + ":" + ((c.notes || []).length);
  const [ai, setAi] = useStateCl(() => _aiNotesCache[cacheKey] || null);

  React.useEffect(() => {
    let cancelled = false;
    if (_aiNotesCache[cacheKey] !== undefined || !(c.notes || []).length) return;
    fetch("/api/ai/notes-summary", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        clientName: c.name,
        notes: (c.notes || []).map(n => ({ text: n.text, tags: n.tags, type: n.type, date: n.date })),
        scores: c.scores || {},
      }),
    }).then(r => r.json()).then(d => {
      _aiNotesCache[cacheKey] = (d && d.summary) || null;
      if (!cancelled) setAi(_aiNotesCache[cacheKey]);
    }).catch(() => { _aiNotesCache[cacheKey] = null; });
    return () => { cancelled = true; };
  }, [cacheKey]);

  const summary = ai || ruleSummary;
  if (!summary) return null;
  return (
    <div style={{ padding: "16px 18px", borderRadius: 12, background: "linear-gradient(135deg, var(--blue-tint) 0%, var(--surface-2) 100%)", border: "1px solid var(--blue-soft)", marginBottom: 16 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
        <Icon name="sparkles" size={16} strokeWidth={2} style={{ color: "var(--blue)" }} />
        <span style={{ fontSize: 13, fontWeight: 700, color: "var(--blue)" }}>Resumen IA de notas</span>
        <span className="pill" style={{ fontSize: 9.5, padding: "2px 8px", background: ai ? "var(--green-soft)" : "var(--surface-3)", color: ai ? "var(--green-700)" : "var(--muted)" }}>{ai ? "IA local" : "IA pendiente"}</span>
      </div>
      {ai ? <Markdown text={summary} size={13} accent="var(--blue)" />
          : <p style={{ margin: 0, fontSize: 13, color: "var(--ink-2)", lineHeight: 1.6 }}>{summary}</p>}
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
  const [volumeUSD, setVolumeUSD] = useStateCl(() => Math.max(500000, Math.round((c.stats.avgTicketUSD || 2000000) / 100000) * 100000));
  const [spread, setSpread] = useStateCl(c.stats.medianAccepted);
  const [result, setResult] = useStateCl(null);
  const [curve, setCurve] = useStateCl([]);
  const [running, setRunning] = useStateCl(false);
  const [error, setError] = useStateCl(null);
  const [dbQuotes, setDbQuotes] = useStateCl([]);

  const med = c.stats.medianAccepted, thr = c.stats.spreadThreshold;
  const range = {
    min: Math.max(1, Math.floor(med * 0.3)),
    max: Math.min(1000, Math.ceil(thr * 3)),
  };
  const sweepSpreads = useMemoCl(() => {
    const lo = Math.max(1, Math.floor(med * 0.4));
    const hi = Math.max(lo + 2, Math.ceil(thr * 2));
    const n = 13;
    return Array.from({ length: n }, (_, i) => Math.round((lo + (hi - lo) * (i / (n - 1))) * 10) / 10);
  }, [med, thr]);

  // Persisted captures for this client → strip chart + context.
  useEffectCl(() => {
    fetch("/api/quotes?cu=" + encodeURIComponent(c.cu)).then(r => r.json())
      .then(d => { if (d.ok) setDbQuotes(d.quotes || []); }).catch(() => {});
  }, [c.cu]);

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
        if (curveResp.ok) setCurve(curveResp.curve || []);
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
  const stripQuotes = useMemoCl(() => ([
    ...(c.quotes || []),
    ...dbQuotes.map(q => ({ spreadQuoted: q.spread, status: q.estado })),
  ]), [c.quotes, dbQuotes]);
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
            <ProbGauge value={result.probability} size={150} />
            <div style={{ flex: 1, minWidth: 260 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
                <DecisionChip decision={result.decision} />
                <span className="mono" style={{ fontSize: 12.5, color: "var(--muted)" }}>Confianza {Math.round((result.confidence || 0) * 100)}%</span>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 14 }}>
                {[
                  { label: "Conservador", bps: result.conservative, color: "var(--green-700)" },
                  { label: "Recomendado", bps: result.recommended, color: "var(--blue)" },
                  { label: "Agresivo", bps: result.aggressive, color: "var(--gold-600)" },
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
              <span className="eyebrow" style={{ fontSize: 10 }}>Revenue esperado</span>
              <span className="mono" style={{ fontSize: 22, fontWeight: 800 }}>{fmt.usd(result.expRevenue || 0)}</span>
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
              <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Revenue esperado vs spread</h3>
              <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>El punto óptimo donde precio y probabilidad maximizan revenue.</p>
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
          />
        </>
      )}
    </div>
  );
}

/* =========================== PROFILE =========================== */
function ClientProfile({ c: initialC, navigate, isPopup }) {
  const { fmt } = window.KYO;
  const [editMode, setEditMode] = useStateCl(false);
  const [editData, setEditData] = useStateCl({ name: initialC.name, sector: initialC.sector, segment: initialC.segment });
  const [notes, setNotes] = useStateCl(initialC.notes || []);
  const addNote = useCbCl((n) => setNotes(prev => [n, ...prev]), []);
  const c = { ...initialC, name: editData.name, sector: editData.sector, segment: editData.segment, notes };
  const t = archTone(c.arch);
  const insights = clientInsights(c);
  const [profileTab, setProfileTab] = usePersistentState("client.profileTab", "overview");
  const [notesInitOpen, setNotesInitOpen] = useStateCl(false);
  const [pinned, setPinned] = useStateCl(() => window.KYO.isClientPinned(initialC.cu));
  const [marketSignals, setMarketSignals] = useStateCl(() => window.KYO.getVisibleMarketPulseInsights ? window.KYO.getVisibleMarketPulseInsights({ cu: initialC.cu }) : []);

  const togglePin = () => { window.KYO.togglePinnedClient(initialC.cu); setPinned(window.KYO.isClientPinned(initialC.cu)); };
  const openNotes = () => { setProfileTab("notes"); setNotesInitOpen(true); };

  const saveEdit = async () => {
    setEditMode(false);
    const cu = initialC.cu;
    const changes = { name: editData.name, sector: editData.sector, segment: editData.segment };
    // Reflejar de inmediato en el roster en memoria (roster, featured, calendario,
    // operaciones nuevas leen window.KYO.clients) para no esperar al refetch.
    try {
      const apply = (arr) => { if (Array.isArray(arr)) arr.forEach(x => { if (x.cu === cu) Object.assign(x, changes); }); };
      apply(window.KYO.clients);
      apply(window.KYO.dataStore && window.KYO.dataStore.uploadedClients);
    } catch (e) { /* noop */ }
    // Persistir en el servidor para que sobreviva recargas y lo vean todos.
    try {
      await fetch("/api/clients/override", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cu, ...changes }),
      });
    } catch (e) { console.warn("[KYO] guardar cliente:", e.message); }
  };
  const cancelEdit = () => { setEditData({ name: initialC.name, sector: initialC.sector, segment: initialC.segment }); setEditMode(false); };

  useEffectCl(() => {
    const updateSignals = () => setMarketSignals(window.KYO.getVisibleMarketPulseInsights ? window.KYO.getVisibleMarketPulseInsights({ cu: initialC.cu }) : []);
    updateSignals();
    window.addEventListener("kyo:marketpulse-updated", updateSignals);
    // Reads the cached MarketPulse only — refreshing is an explicit action.
    return () => window.removeEventListener("kyo:marketpulse-updated", updateSignals);
  }, [initialC.cu]);

  const profileTabs = [
    { id: "overview", label: "Resumen", icon: "user" },
    { id: "sim", label: "Simulador", icon: "sliders" },
    { id: "quotes", label: "Cotizaciones", icon: "gauge", badge: (c.quotes || []).length + (c.rejectedQuoteNotes || []).length },
    { id: "notes", label: "Notas", icon: "note", badge: notes.length },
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
                <p style={{ margin: "12px 0 0", fontSize: 14, color: "var(--ink-2)", lineHeight: 1.5, maxWidth: 620 }}>{c.archInfo.desc}</p>
              </>
            )}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
            <button onClick={() => navigate("simulator", { cu: c.cu })} style={{ display: "flex", alignItems: "center", gap: 8, background: "var(--green)", color: "#fff", fontWeight: 700, fontSize: 13.5, padding: "11px 18px", borderRadius: 11, boxShadow: "0 4px 12px rgba(5,190,80,.25)" }}>
              <Icon name="sliders" size={16} strokeWidth={2.2} />Simular precio
            </button>
            <div style={{ display: "flex", gap: 9 }}>
              <button onClick={openNotes} style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 7, background: "var(--surface)", border: "1px solid var(--line)", color: "var(--ink-2)", fontWeight: 700, fontSize: 13.5, padding: "11px 14px", borderRadius: 11 }}>
                <Icon name="note" size={16} strokeWidth={2} />Nota rápida
              </button>
              <button onClick={() => navigate("chat", { cu: c.cu })} title="Abrir escenario" style={{ display: "flex", alignItems: "center", justifyContent: "center", background: "var(--surface)", border: "1px solid var(--line)", color: "var(--ink-2)", fontWeight: 700, fontSize: 13.5, padding: "11px 14px", borderRadius: 11 }}>
                <Icon name="chat" size={16} strokeWidth={2} />
              </button>
            </div>
          </div>
        </div>
        {/* stat row — enriquecido con la actividad (meses operados, spreads, volumen S/+USD) */}
        {(() => {
          const a = c.activity;
          const spreadAvg = a?.spreadAvg?.bps ?? c.stats.avgAcceptedSpread;
          const spreadRange = a ? `mín ${a.spreadMin?.bps ?? "—"} · máx ${a.spreadMax?.bps ?? "—"}` : `Mediana ${c.stats.medianAccepted} bps`;
          const volUsd = a?.volumeUsd ?? c.stats.totalVolumeUSD;
          const volSub = a?.volumePen != null ? fmt.sol(a.volumePen) : `Ticket ~${fmt.usd(c.stats.avgTicketUSD)}`;
          return (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 18, marginTop: 22, paddingTop: 20, borderTop: "1px solid var(--line)", position: "relative" }}>
              <Stat label="Meses operados (12M)" value={(a?.activeMonths12m ?? 0) + " / 12"} sub={a?.monthsSinceLast != null ? (a.monthsSinceLast <= 1 ? "activo este mes" : `${a.monthsSinceLast} m. sin operar`) : ""} color={a?.risk ? "var(--reject)" : "var(--green-700)"} />
              <Stat label="Spread promedio" value={spreadAvg + " bps"} sub={spreadRange} />
              <Stat label="Volumen total" value={fmt.usd(volUsd)} sub={volSub} />
              <Stat label="Transacciones" value={a?.totalOps ?? c.stats.totalTransactions} sub={a ? `${a.compraOps || 0} compra · ${a.ventaOps || 0} venta` : `${c.stats.activeDays} días activos`} />
              <Stat label="Margen estimado" value={a?.marginUsd != null ? fmt.usd(a.marginUsd) : fmt.usd(volUsd * spreadAvg / 10000)} sub={a?.marginPen != null ? fmt.sol(a.marginPen) : "spread × volumen"} color="var(--gold-600)" />
            </div>
          );
        })()}
      </div>

      {/* Profile tabs */}
      <div style={{ display: "flex", gap: 4, marginBottom: 18, borderBottom: "1px solid var(--line)" }}>
        {profileTabs.map(tab => (
          <button key={tab.id} onClick={() => setProfileTab(tab.id)} style={{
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
              <h3 style={{ margin: "0 0 14px", fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
                <Icon name="note" size={17} strokeWidth={2} style={{ color: "var(--blue)" }} />Notas IA
              </h3>
              <AINotesSummary c={c} />
            </div>
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 14px", fontSize: 16, fontWeight: 700 }}>Rango de spread</h3>
              <SpreadGauge c={c} />
            </div>
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 14px", fontSize: 16, fontWeight: 700 }}>Volumen mensual (12M)</h3>
              <MonthlyVolumeChart activity={c.activity} />
            </div>
            <ClientForecastCalendar c={c} />
            <div className="card" style={{ padding: 22 }}>
              <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 700 }}>Mix de productos</h3>
              <ProductMix c={c} />
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <ClientFeaturedCard c={c} />
            <div className="card" style={{ padding: 22 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14, gap: 10 }}>
                <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
                  <Icon name="globe" size={17} strokeWidth={1.9} style={{ color: "var(--blue)" }} />Contexto externo
                </h3>
                <span className="pill" style={{ background: "var(--blue-tint)", color: "var(--blue)", fontSize: 11, padding: "3px 8px" }}>MarketPulse</span>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
                {marketSignals.slice(0, 3).length ? marketSignals.slice(0, 3).map(s => <MarketPulseSignalCard key={s.id} signal={s} navigate={navigate} compact />)
                  : <div style={{ padding: 14, borderRadius: 12, background: "var(--surface-2)", color: "var(--muted)", fontSize: 12.5, textAlign: "center" }}>Sin señales externas activas para este cliente.</div>}
              </div>
            </div>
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
          <ClientChatsSection c={c} />
        </div>
      )}
    </div>
  );
}

Object.assign(window, { ClientsRoster, ClientProfile, ClientsFeaturedView, ClientFeaturedCard, ActivityHeatmap, HourRangeBar, SpreadRangeCell, ArchChip, archTone, AINotesSummary, SpreadTcCell });
