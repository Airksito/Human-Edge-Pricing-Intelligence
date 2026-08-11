// simulator.jsx — Cotizador: resumen del cliente · rangos de spread/TC · notas
const { useState: useStateSim, useEffect: useEffectSim, useRef: useRefSim, useCallback: useCbSim, useMemo: useMemoSim } = React;

/* ---- Form field helpers ---- */
function SimField({ label, children, hint }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
      <label style={{ fontSize: 12.5, fontWeight: 600, color: "var(--ink-2)" }}>{label}</label>
      {children}
      {hint && <span style={{ fontSize: 11, color: "var(--muted-2)" }}>{hint}</span>}
    </div>
  );
}

/* Tendencia del cliente, ya descontado el efecto del tamaño de ticket.
   Es una señal de lectura para la mesa: nunca entra al cálculo del precio.
   Siempre viaja con su nivel de confianza para que no se lea como proyección. */
function TrendChip({ trend }) {
  if (!trend || !trend.direction || trend.direction === "sin_datos") return null;
  const visual = {
    "abriéndose": { arrow: "↗", color: "var(--green-700)", bg: "var(--green-tint)" },
    "cerrándose": { arrow: "↘", color: "var(--reject)", bg: "var(--reject-soft)" },
    "estable":    { arrow: "→", color: "var(--muted)", bg: "var(--surface-2)" },
  }[trend.direction] || { arrow: "→", color: "var(--muted)", bg: "var(--surface-2)" };

  const bps = trend.bps_per_month;
  const rate = trend.direction === "estable" || bps == null
    ? null
    : `${bps > 0 ? "+" : ""}${bps.toFixed(1)} bps/mes`;
  const months = trend.months != null ? `${Math.round(trend.months)} meses` : null;
  const parts = [rate, months, trend.confidence ? `confianza ${trend.confidence}` : null].filter(Boolean);

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: -4 }}
         title={`Tendencia del spread del cliente descontado el tamaño de ticket · ${trend.n_ops || 0} operaciones`}>
      <span style={{ fontSize: 11.5, color: "var(--muted)", fontWeight: 600 }}>Tendencia</span>
      <span className="mono" style={{
        fontSize: 12, fontWeight: 800, color: visual.color, background: visual.bg,
        padding: "3px 10px", borderRadius: 8, display: "inline-flex", alignItems: "center", gap: 6,
      }}>
        {visual.arrow} {trend.direction}{parts.length ? ` · ${parts.join(" · ")}` : ""}
      </span>
    </div>
  );
}

function SimSelect({ value, onChange, options, placeholder }) {
  return (
    <select value={value} onChange={e => onChange(e.target.value)} style={{
      width: "100%", height: 42, padding: "0 14px", borderRadius: 11, border: "1px solid var(--line)",
      background: "var(--surface)", fontSize: 14, fontWeight: 500, color: value ? "var(--ink)" : "var(--muted)",
      fontFamily: "var(--font)", outline: "none", cursor: "pointer" }}>
      {placeholder && <option value="">{placeholder}</option>}
      {options.map(o => {
        const v = typeof o === "object" ? o.value : o;
        const l = typeof o === "object" ? o.label : o;
        return <option key={v} value={v}>{l}</option>;
      })}
    </select>
  );
}

/* Selector con BÚSQUEDA por tipeo (para elegir cliente escribiendo nombre o CU). */
function ClientCombo({ value, onChange, options, placeholder }) {
  const [open, setOpen] = useStateSim(false);
  const [query, setQuery] = useStateSim("");
  const boxRef = useRefSim(null);
  const selected = options.find(o => o.value === value);

  useEffectSim(() => {
    const onDoc = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const q = query.trim().toLowerCase();
  const filtered = q ? options.filter(o => o.label.toLowerCase().includes(q)) : options;
  const shown = filtered.slice(0, 50);

  return (
    <div ref={boxRef} style={{ position: "relative" }}>
      <input
        value={open ? query : (selected ? selected.label : "")}
        onChange={e => { setQuery(e.target.value); if (!open) setOpen(true); }}
        onFocus={() => { setOpen(true); setQuery(""); }}
        placeholder={placeholder || "Buscar cliente…"}
        style={{ width: "100%", height: 42, padding: "0 14px", borderRadius: 11, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 14, fontWeight: 500, color: "var(--ink)", fontFamily: "var(--font)", outline: "none", boxSizing: "border-box" }} />
      {open && (
        <div style={{ position: "absolute", top: 46, left: 0, right: 0, zIndex: 30, maxHeight: 280, overflowY: "auto", background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, boxShadow: "var(--sh-2)" }}>
          {shown.length === 0 && <div style={{ padding: "12px 14px", fontSize: 13, color: "var(--muted)" }}>Sin coincidencias</div>}
          {shown.map(o => (
            <div key={o.value}
              onMouseDown={(e) => { e.preventDefault(); onChange(o.value); setOpen(false); setQuery(""); }}
              style={{ padding: "9px 14px", fontSize: 13.5, cursor: "pointer", background: o.value === value ? "var(--green-tint)" : "transparent", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}
              onMouseEnter={e => { if (o.value !== value) e.currentTarget.style.background = "var(--surface-2)"; }}
              onMouseLeave={e => { e.currentTarget.style.background = o.value === value ? "var(--green-tint)" : "transparent"; }}>
              {o.label}
            </div>
          ))}
          {filtered.length > shown.length && <div style={{ padding: "8px 14px", fontSize: 11.5, color: "var(--muted-2)" }}>+{filtered.length - shown.length} más — sigue escribiendo para filtrar</div>}
        </div>
      )}
    </div>
  );
}

/* ---- Spread zone tag: returns label, color (kept for the profile dash) ---- */
function getSpreadZone(spread, client) {
  if (!client) return { label: "—", color: "var(--muted)", bg: "var(--surface-3)" };
  const med = client.stats.medianAccepted;
  const thr = client.stats.spreadThreshold;
  if (spread <= med) return { label: "Óptimo", color: "var(--accept)", bg: "var(--accept-soft)" };
  if (spread <= thr) return { label: "Aceptable", color: "var(--negotiate)", bg: "var(--negotiate-soft)" };
  if (spread <= thr * 1.5) return { label: "Riesgoso", color: "var(--reject)", bg: "var(--reject-soft)" };
  return { label: "Muy alto", color: "var(--reject)", bg: "var(--reject-soft)" };
}

function simQuoteSpread(q) {
  const v = q && (q.spreadQuoted ?? q.spread ?? q.finalSpread);
  const n = Number(v);
  return Number.isFinite(n) && n > 0 ? n : null;
}

function simQuoteTime(q) {
  const raw = q && (q.fecha || q.date);
  const t = raw ? new Date(String(raw).slice(0, 10) + "T00:00:00").getTime() : 0;
  return Number.isFinite(t) ? t : 0;
}

function simShiftMonths(d, months) {
  const x = new Date(d);
  x.setMonth(x.getMonth() + months);
  return x;
}

function simLastQuotes(client, limit = 3) {
  return [...((client && client.quotes) || [])]
    .sort((a, b) => simQuoteTime(b) - simQuoteTime(a))
    .slice(0, limit);
}

function simQuoteSpreadsInLastMonths(client, months = 3) {
  const quotes = ((client && client.quotes) || []).filter(q => simQuoteSpread(q) != null && simQuoteTime(q) > 0);
  if (!quotes.length) return [];
  const anchor = Math.max(...quotes.map(simQuoteTime));
  const cutoff = simShiftMonths(new Date(anchor), -months).getTime();
  return quotes.filter(q => simQuoteTime(q) >= cutoff).map(simQuoteSpread).filter(v => v != null);
}

/* Ticket más probable del cliente para una dirección (Compra/Venta): mediana de
   sus operaciones recientes en esa dirección; si hay pocas, cae al flujo reciente
   total y luego al ticket promedio del perfil. Redondeado a incrementos de mesa. */
function simTypicalTicket(client, tipo) {
  if (!client) return null;
  const dir = String(tipo || "").toLowerCase().startsWith("v") ? "v" : "c";
  const recent = [...(client.quotes || [])]
    .filter(q => Number(q.volumeUSD) > 0)
    .sort((a, b) => simQuoteTime(b) - simQuoteTime(a))
    .slice(0, 30);
  const same = recent.filter(q => String(q.tipo || "").toLowerCase().startsWith(dir));
  const pool = (same.length >= 3 ? same : recent).map(q => Number(q.volumeUSD));
  let ticket = null, basis = null;
  if (pool.length) {
    const s = [...pool].sort((a, b) => a - b);
    ticket = s[Math.floor((s.length - 1) / 2)];
    basis = same.length >= 3 ? `sus últimas ${same.length} de ${dir === "v" ? "Venta" : "Compra"}` : "su flujo reciente";
  } else if (Number(client.stats?.avgTicketUSD) > 0) {
    ticket = Number(client.stats.avgTicketUSD);
    basis = "su ticket promedio";
  }
  if (!ticket) return null;
  const inc = ticket >= 1_000_000 ? 50_000 : ticket >= 100_000 ? 10_000 : 1_000;
  return { value: Math.max(inc, Math.round(ticket / inc) * inc), basis };
}

/* Dirección dominante del flujo reciente (mayoría de las últimas 15 operaciones). */
function simDominantTipo(client) {
  const recent = [...((client && client.quotes) || [])]
    .sort((a, b) => simQuoteTime(b) - simQuoteTime(a)).slice(0, 15)
    .map(q => String(q.tipo || "").toLowerCase())
    .filter(t => t.startsWith("v") || t.startsWith("c"));
  if (!recent.length) return null;
  const ventas = recent.filter(t => t.startsWith("v")).length;
  return ventas > recent.length / 2 ? "Venta" : "Compra";
}

/* Defaults atómicos al cambiar de cliente. Es importante no reutilizar el
   spread/volumen que estaban serializados en la ruta del cliente anterior:
   esos valores describen una oferta, no una preferencia global del trader. */
function simClientSelectionDefaults(client, currentTipo = "Compra") {
  if (!client) return { cu: "", product: "Spot", tipo: "Compra", spread: 12, volumeUSD: 2000000 };
  const products = ["Spot", "Forward", "NDF"];
  const product = products.includes(client.stats?.mainProduct) ? client.stats.mainProduct : "Spot";
  const tipo = simDominantTipo(client) || (["Compra", "Venta"].includes(currentTipo) ? currentTipo : "Compra");
  const median = Number(client.stats?.medianAccepted);
  // La mesa cotiza en bps enteros: la mediana histórica llega con un decimal
  // (round(x, 1) en el backend) y no debe filtrarse al cotizador.
  const spread = Number.isFinite(median) && median > 0 ? Math.round(median) : 12;
  const ticket = simTypicalTicket(client, tipo);
  return {
    cu: String(client.cu),
    product,
    tipo,
    spread,
    volumeUSD: ticket?.value || (Number(client.stats?.avgTicketUSD) > 0 ? Number(client.stats.avgTicketUSD) : 2000000),
  };
}

function simIsLatestRequest(mounted, requestId, currentRequestId, signal) {
  return !!mounted && requestId === currentRequestId && !(signal && signal.aborted);
}

function simObservedSpreadRange(client) {
  if (!client) return { min: 1, max: 60, source: "fallback" };
  const act = client.activity || {};
  const observed = simQuoteSpreadsInLastMonths(client, 3);
  if (!observed.length) simLastQuotes(client, 3).forEach(q => {
    const s = simQuoteSpread(q);
    if (s != null) observed.push(s);
  });
  if (!observed.length) {
    if (act.spreadMin3m?.bps != null) observed.push(Number(act.spreadMin3m.bps));
    if (act.spreadMax3m?.bps != null) observed.push(Number(act.spreadMax3m.bps));
  }
  if (!observed.length) {
    if (act.spreadMin?.bps != null) observed.push(Number(act.spreadMin.bps));
    if (act.spreadMax?.bps != null) observed.push(Number(act.spreadMax.bps));
  }
  const clean = observed.filter(Number.isFinite);
  if (!clean.length) {
    const med = Number(client.stats?.medianAccepted) || 12;
    return { min: Math.max(1, Math.floor(med * 0.6)), max: Math.ceil(med * 1.6), source: "fallback" };
  }
  let min = Math.max(1, Math.floor(Math.min(...clean)));
  let max = Math.ceil(Math.max(...clean));
  if (min === max) {
    min = Math.max(1, min - 2);
    max = max + 2;
  }
  return { min, max, source: simQuoteSpreadsInLastMonths(client, 3).length ? "3m" : "observado" };
}

/* ---- Gradient spread slider with zone indicators (used by the profile dash) ---- */
function SpreadSlider({ value, onChange, min, max, step, client, tipo, spot }) {
  const pct = ((value - min) / (max - min)) * 100;
  const zone = getSpreadZone(value, client);
  const impliedTc = window.KYO.fx ? window.KYO.fx.impliedTc(value, tipo, spot) : null;

  let gradientBar = "var(--surface-3)";
  if (client) {
    const med = client.stats.medianAccepted;
    const thr = client.stats.spreadThreshold;
    const dangerEnd = thr * 1.5;
    const medPct = Math.min(100, Math.max(0, ((med - min) / (max - min)) * 100));
    const thrPct = Math.min(100, Math.max(0, ((thr - min) / (max - min)) * 100));
    const danPct = Math.min(100, Math.max(0, ((dangerEnd - min) / (max - min)) * 100));
    gradientBar = `linear-gradient(to right, #05BE50 0%, #05BE50 ${medPct}%, #E89B2E ${medPct}%, #E89B2E ${thrPct}%, #D64550 ${thrPct}%, #D64550 ${danPct}%, #8B2530 ${danPct}%, #8B2530 100%)`;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <span className="mono" style={{ fontSize: 24, fontWeight: 700, letterSpacing: "-0.02em", color: zone.color }}>{value}</span>
        <span style={{ fontSize: 13, color: "var(--muted)", fontWeight: 500 }}>bps</span>
        {impliedTc != null && (
          <span className="mono" title="TC cotizado implícito" style={{ fontSize: 14, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface-2)", border: "1px solid var(--line)", borderRadius: 8, padding: "3px 9px" }}>
            TC {window.KYO.fmt.tc(impliedTc)}
          </span>
        )}
        <span className="pill" style={{ background: zone.bg, color: zone.color, fontSize: 12, fontWeight: 700, padding: "4px 12px", transition: "all .2s" }}>
          {zone.label}
        </span>
      </div>
      <div style={{ position: "relative", height: 10 }}>
        <div style={{ height: 10, borderRadius: 99, background: gradientBar, opacity: 0.85 }} />
        <div style={{
          position: "absolute", top: -3, left: `calc(${pct}% - 8px)`,
          width: 16, height: 16, borderRadius: 99, background: "#fff", border: "3px solid " + zone.color,
          boxShadow: "0 2px 6px rgba(0,0,0,.15)", transition: "left .1s, border-color .2s",
        }} />
        <input type="range" min={min} max={max} step={step} value={value} onChange={e => onChange(Number(e.target.value))}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0, cursor: "pointer" }} />
      </div>
      {client && (
        <div style={{ position: "relative", height: 20, fontSize: 10, color: "var(--muted-2)" }}>
          <span style={{ position: "absolute", left: 0 }}>{min}</span>
          {(() => {
            const med = client.stats.medianAccepted;
            const thr = client.stats.spreadThreshold;
            const medPct = ((med - min) / (max - min)) * 100;
            const thrPct = ((thr - min) / (max - min)) * 100;
            return (
              <>
                <span style={{ position: "absolute", left: medPct + "%", transform: "translateX(-50%)", display: "flex", flexDirection: "column", alignItems: "center", gap: 1 }}>
                  <span style={{ width: 1, height: 6, background: "var(--green-700)" }} />
                  <span style={{ fontWeight: 700, color: "var(--green-700)" }}>{med}</span>
                </span>
                <span style={{ position: "absolute", left: thrPct + "%", transform: "translateX(-50%)", display: "flex", flexDirection: "column", alignItems: "center", gap: 1 }}>
                  <span style={{ width: 1, height: 6, background: "var(--reject)" }} />
                  <span style={{ fontWeight: 700, color: "var(--reject)" }}>{thr}</span>
                </span>
              </>
            );
          })()}
          <span style={{ position: "absolute", right: 0 }}>{max}</span>
        </div>
      )}
    </div>
  );
}

/* ---- Precision spread input: stepper + valor editable por teclado ---- */
function PrecisionSpreadInput({ value, onChange, min, max, client }) {
  const step = 1;
  // La mesa cotiza en bps enteros: no se aceptan medios puntos.
  const clampBps = (n) => Math.min(max, Math.max(min, Math.round(n)));
  const bump = (d) => onChange(clampBps(value + d));
  const zone = getSpreadZone(value, client);

  // El valor grande es un input: el trader puede escribir el spread directamente
  // (además de los botones ±). Se confirma con Enter o al salir del campo; las
  // flechas ↑/↓ también ajustan de a 1 bp. El texto local permite tipeos
  // intermedios ("1", "12") sin pelearse con el estado del padre; al confirmar
  // se redondea al entero más cercano.
  const [text, setText] = useStateSim(String(value));
  useEffectSim(() => { setText(String(value)); }, [value]);
  const commit = () => {
    const n = parseFloat(String(text).replace(",", "."));
    if (Number.isFinite(n)) onChange(clampBps(n));
    else setText(String(value));
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Big spread display (editable) */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 14px", background: "var(--surface-2)", border: "2px solid " + (client ? zone.color : "var(--line)"), borderRadius: 14, transition: "border-color .2s" }}>
        <button onClick={() => bump(-step)} style={stepBtn}>−</button>
        <div style={{ flex: 1, display: "flex", alignItems: "baseline", justifyContent: "center", gap: 8 }}>
          <input className="mono" type="text" inputMode="decimal" value={text} aria-label="Spread propuesto en bps"
            onChange={e => setText(e.target.value)}
            onBlur={commit}
            onFocus={e => e.target.select()}
            onKeyDown={e => {
              if (e.key === "Enter") { commit(); e.currentTarget.blur(); }
              else if (e.key === "ArrowUp") { e.preventDefault(); bump(step); }
              else if (e.key === "ArrowDown") { e.preventDefault(); bump(-step); }
            }}
            style={{ width: 110, fontSize: 36, fontWeight: 900, color: client ? zone.color : "var(--ink)", lineHeight: 1, textAlign: "right", background: "transparent", border: "none", outline: "none", padding: 0 }} />
          <span style={{ fontSize: 16, color: "var(--muted)", fontWeight: 600 }}>bps</span>
        </div>
        <button onClick={() => bump(step)} style={stepBtn}>+</button>
      </div>
      {/* Zone pill */}
      {client && <span className="pill" style={{ background: zone.bg, color: zone.color, fontSize: 12, fontWeight: 700, padding: "4px 12px", alignSelf: "flex-start" }}>{zone.label}</span>}
    </div>
  );
}
const stepBtn = { width: 40, height: 48, borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 22, fontWeight: 700, color: "var(--ink-2)", flexShrink: 0 };

/* ---- Interactive result range picker: Piso/Rec/Techo + live revenue ---- */
function LiveSpreadPicker({ spread, onSpread, result, volumeUSD, tipo, spot, fmt, client }) {
  const piso = result.conservative;
  const rec = result.recommended;
  const techo = result.aggressive;
  const span = (techo - piso) || 1;
  const lo = Math.max(1, piso - span * 0.15);
  const hi = techo + span * 0.15;
  const posOf = (v) => Math.min(96, Math.max(4, ((v - lo) / (hi - lo)) * 100));

  const zone = getSpreadZone(spread, client);
  const fx = window.KYO.fx;
  const tcOf = (v) => fx ? fx.impliedTc(v, tipo, spot) : null;
  const liveROF = spread > 0 && volumeUSD > 0 ? Math.round(spread * volumeUSD / 10000) : 0;
  const liveExp = spread > 0 && volumeUSD > 0 ? Math.round(result.probability * spread * volumeUSD / 10000) : 0;
  const maxROF = Math.round(result.probability * techo * volumeUSD / 10000);

  const handleBarClick = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const val = Math.round(lo + pct * (hi - lo));
    onSpread(Math.max(piso, Math.min(techo, val)));
  };

  // El piso defendible es el spread más ancho que todavía se sostiene: el mejor
  // peor precio que se le puede ofrecer. No compite con el recomendado, que
  // maximiza revenue esperado; acota hasta dónde estirar sin apostar.
  const defendible = result.defensibleFloor;
  const MARKERS = [
    { label: "Piso", value: piso, color: "var(--green-700)", sub: "acepta sin negociar" },
    { label: "Recomendado", value: rec, color: "var(--blue)", sub: "óptimo según modelo" },
    // Se muestra también cuando queda por DEBAJO del recomendado: ahí avisa
    // que el óptimo por revenue estira más allá de la zona que se sostiene.
    ...(defendible != null && defendible !== rec && defendible > piso && defendible < techo
      ? [{ label: "Defendible", value: defendible, color: "var(--gold-600)",
           sub: "el más caro que aún sostiene" }]
      : []),
    { label: "Techo", value: techo, color: "var(--reject)", sub: "negociará" },
  ];
  const TC_CARDS = [
    { label: "Techo", value: tcOf(techo), color: "var(--reject)", bg: "var(--reject-soft)" },
    { label: "Recomendado", value: tcOf(rec), color: "var(--blue)", bg: "var(--blue-tint)" },
    { label: "Piso", value: tcOf(piso), color: "var(--green-700)", bg: "var(--green-soft)" },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
      {/* == SPREAD BAR == */}
      <div style={{ paddingBottom: 18 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
          <div className="eyebrow" style={{ fontSize: 10.5 }}>Rango de spread — haz clic para ajustar</div>
          <div style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
            <span className="mono" style={{ fontSize: 30, fontWeight: 900, color: zone.color, transition: "color .15s" }}>{spread}</span>
            <span style={{ fontSize: 14, color: "var(--muted)", fontWeight: 600 }}>bps</span>
            {tcOf(spread) && (
              <span className="mono" style={{ fontSize: 12, color: "var(--muted)", background: "var(--surface-2)", padding: "3px 8px", borderRadius: 7, fontWeight: 700 }}>
                TC {fmt.tc(tcOf(spread))}
              </span>
            )}
          </div>
        </div>

        {/* Clickable gradient bar */}
        <div style={{ position: "relative", paddingTop: 28, paddingBottom: 36, cursor: "pointer" }} onClick={handleBarClick}>
          <div style={{ height: 14, borderRadius: 99, background: "linear-gradient(to right, var(--green) 0%, var(--gold-600) 52%, var(--reject) 100%)", opacity: 0.9 }} />

          {/* Named markers */}
          {MARKERS.map(m => {
            const p = posOf(m.value);
            return (
              <div key={m.label} style={{ position: "absolute", left: p + "%", top: 0, bottom: 0, transform: "translateX(-50%)", display: "flex", flexDirection: "column", alignItems: "center", pointerEvents: "none" }}>
                <span style={{ fontSize: 10.5, fontWeight: 800, color: m.color, whiteSpace: "nowrap", marginBottom: 2 }}>{m.label}</span>
                <div style={{ width: 2, height: 10, background: m.color, borderRadius: 2 }} />
                <div style={{ width: 14, height: 14, borderRadius: 99, background: "#fff", border: "3px solid " + m.color, marginTop: 14, boxShadow: "0 2px 5px rgba(0,0,0,.12)" }} />
                <span className="mono" style={{ fontSize: 12.5, fontWeight: 800, color: m.color, marginTop: 6, whiteSpace: "nowrap" }}>{m.value}</span>
              </div>
            );
          })}

          {/* Live spread handle */}
          <div style={{ position: "absolute", left: posOf(spread) + "%", top: "50%", transform: "translateX(-50%) translateY(-50%)", marginTop: 1, width: 24, height: 24, borderRadius: 99, background: zone.color, border: "3.5px solid #fff", boxShadow: "0 3px 10px rgba(0,0,0,.25)", transition: "left .1s, background .15s", pointerEvents: "none" }} />
        </div>

        {/* Quick-select chips */}
        <div style={{ display: "flex", gap: 8 }}>
          {MARKERS.map(m => (
            <button key={m.label} onClick={() => onSpread(m.value)} style={{
              flex: 1, padding: "8px 6px", borderRadius: 9, fontSize: 12, fontWeight: 700,
              color: m.color, background: spread === m.value ? "color-mix(in srgb," + m.color + " 12%, #fff)" : "var(--surface-2)",
              border: "1.5px solid " + (spread === m.value ? m.color : "var(--line)"), transition: "all .12s",
            }}>
              {m.label} · {m.value} bps
            </button>
          ))}
        </div>
      </div>

      {/* == TC RANGE == */}
      <div style={{ borderTop: "1px solid var(--line)", paddingTop: 16, paddingBottom: 18 }}>
        <div className="eyebrow" style={{ fontSize: 10.5, marginBottom: 12 }}>
          Rango de tipo de cambio (TC){spot ? " · base " + fmt.tc(spot) : ""}
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
          {TC_CARDS.map(m => (
            <div key={m.label} style={{ padding: "12px 14px", borderRadius: 11, background: m.bg }}>
              <div style={{ fontSize: 10.5, fontWeight: 700, color: m.color, marginBottom: 5 }}>{m.label}</div>
              <div className="mono" style={{ fontSize: 18, fontWeight: 800, color: m.color }}>{m.value ? fmt.tc(m.value) : "—"}</div>
            </div>
          ))}
        </div>
        {tcOf(spread) && (
          <div style={{ marginTop: 10, fontSize: 12.5, color: "var(--muted)", display: "flex", alignItems: "center", gap: 6 }}>
            <span>TC al spread seleccionado:</span>
            <span className="mono" style={{ fontWeight: 800, color: zone.color }}>{fmt.tc(tcOf(spread))}</span>
          </div>
        )}
      </div>

      {/* == REVENUE LIVE == */}
      <div style={{ borderTop: "1px solid var(--line)", paddingTop: 16 }}>
        <div className="eyebrow" style={{ fontSize: 10.5, marginBottom: 10 }}>Revenue estimado — actualiza al ajustar el spread</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 12 }}>
          <div style={{ padding: "14px 16px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
            <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 6 }}>Revenue esperado</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--ink)" }}>{fmt.usd(liveExp)}</div>
            <div style={{ fontSize: 11, color: "var(--muted-2)", marginTop: 3 }}>prob × spread × vol</div>
          </div>
          <div style={{ padding: "14px 16px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
            <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 6 }}>Revenue máximo</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: "var(--muted)" }}>{fmt.usd(maxROF)}</div>
            <div style={{ fontSize: 11, color: "var(--muted-2)", marginTop: 3 }}>si acepta sin negociar ({techo} bps)</div>
          </div>
          <div style={{ padding: "14px 16px", borderRadius: 12, border: "1.5px solid " + zone.color, background: "color-mix(in srgb," + zone.color + " 8%, #fff)" }}>
            <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 6, color: zone.color }}>ROF seleccionado</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, color: zone.color }}>{fmt.usd(liveROF)}</div>
            <div style={{ fontSize: 11, color: "var(--muted-2)", marginTop: 3 }}>al spread {spread} bps · {Math.round(result.probability * 100)}% prob</div>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ---- Panel de volatilidad quant: pronóstico GARCH/EWMA → insights de mesa ---- */
function VolInsightsPanel({ vol, fmt }) {
  if (!vol || !vol.available) return null;
  const f = vol.forecast;
  const trendMeta = ({
    subiendo: { arrow: "↑", color: "var(--reject)" },
    bajando: { arrow: "↓", color: "var(--green-700)" },
    estable: { arrow: "→", color: "var(--muted)" },
  })[f?.volTrend] || { arrow: "→", color: "var(--muted)" };
  const regimeColor = /crisis|alta/i.test(vol.regime || "") ? "var(--reject)"
    : /vol/i.test(vol.regime || "") ? "var(--gold-600)" : "var(--green-700)";

  const cell = { padding: "10px 12px", borderRadius: 10, background: "var(--surface-2)", border: "1px solid var(--line)" };
  const cellLabel = { fontSize: 9.5, marginBottom: 4 };
  const cellValue = { fontSize: 15, fontWeight: 800, color: "var(--ink)" };

  return (
    <div style={{ borderTop: "1px solid var(--line)", paddingTop: 14, marginTop: 12 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginBottom: 10, flexWrap: "wrap" }}>
        <div className="eyebrow" style={{ fontSize: 10.5 }}>
          Volatilidad USD/PEN{f ? " — pronóstico " + f.model : " — realizada 30d"}
        </div>
        <span className="pill" style={{ fontSize: 11, fontWeight: 800, padding: "3px 10px", background: "color-mix(in srgb," + regimeColor + " 12%, #fff)", color: regimeColor }}>
          {vol.regime}
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 8 }}>
        <div style={cell}>
          <div className="eyebrow" style={cellLabel}>Vol proyectada (anual)</div>
          <div className="mono" style={cellValue}>{f ? f.forecastAnnualizedPct : vol.annualizedVolPct}%</div>
          <div style={{ fontSize: 10.5, color: "var(--muted-2)", marginTop: 2 }}>{f ? `realizada ${vol.annualizedVolPct}%` : "sin pronóstico"}</div>
        </div>
        <div style={cell}>
          <div className="eyebrow" style={cellLabel}>Mov. esperado hoy (1σ)</div>
          <div className="mono" style={cellValue}>{f ? "±" + f.expectedDailyMovePips + " pts" : "—"}</div>
          <div style={{ fontSize: 10.5, color: "var(--muted-2)", marginTop: 2 }}>sobre TC {f ? fmt.tc(f.spot) : "—"}</div>
        </div>
        <div style={cell}>
          <div className="eyebrow" style={cellLabel}>Rango 95% del TC hoy</div>
          <div className="mono" style={{ ...cellValue, fontSize: 13.5 }}>{f ? fmt.tc(f.tcRange95.low) + " – " + fmt.tc(f.tcRange95.high) : "—"}</div>
          <div style={{ fontSize: 10.5, color: "var(--muted-2)", marginTop: 2 }}>intervalo de confianza diario</div>
        </div>
        <div style={cell}>
          <div className="eyebrow" style={cellLabel}>Spread aplicado</div>
          <div className="mono" style={{ ...cellValue, color: vol.volPremiumBps > 0 ? "var(--gold-600)" : "var(--ink)" }}>+{vol.volPremiumBps} pbs</div>
          <div style={{ fontSize: 10.5, marginTop: 2, color: trendMeta.color, fontWeight: 700 }}>vol {trendMeta.arrow} {f ? f.volTrend : "—"}</div>
        </div>
      </div>
      {/* Perfil horario (solo con data intradía Bloomberg cargada) */}
      {f?.peakHoursLabel && (
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8, fontSize: 11.5, color: "var(--muted)" }}>
          <Icon name="clock" size={13} strokeWidth={2} style={{ color: "var(--blue)" }} />
          <span>Horas de mayor movimiento: <b className="mono" style={{ color: "var(--ink-2)" }}>{f.peakHoursLabel}</b>
            {f.peakHoursSharePct != null && <span> · concentra el {f.peakHoursSharePct}% de la varianza del día</span>}
          </span>
        </div>
      )}
    </div>
  );
}

/* ---- Visual range bar with named extremes (Piso · Recomendado · Techo) ---- */
function RangeBar({ markers, fmt, unit, gradient }) {
  const vals = markers.map(m => m.value).filter(v => Number.isFinite(v));
  if (!vals.length) return null;
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const span = (hi - lo) || 1;
  const pad = span * 0.18;
  const min = lo - pad, max = hi + pad;
  const posOf = (v) => Math.min(98, Math.max(2, ((v - min) / (max - min)) * 100));
  return (
    <div style={{ paddingTop: 26, paddingBottom: 30, position: "relative" }}>
      <div style={{ height: 10, borderRadius: 99, background: gradient || "linear-gradient(to right, var(--green) 0%, var(--gold-600) 55%, var(--reject) 100%)" }} />
      {markers.map(m => {
        const p = posOf(m.value);
        return (
          <div key={m.label} style={{ position: "absolute", left: p + "%", top: 0, bottom: 0, transform: "translateX(-50%)", display: "flex", flexDirection: "column", alignItems: "center" }}>
            <div style={{ fontSize: 10.5, fontWeight: 800, color: m.color, whiteSpace: "nowrap", marginBottom: 2 }}>{m.label}</div>
            <div style={{ width: 2.5, height: 8, background: m.color, borderRadius: 2 }} />
            <div style={{ width: 14, height: 14, borderRadius: 99, background: "#fff", border: "3px solid " + m.color, marginTop: 13, marginBottom: 4, boxShadow: "0 2px 5px rgba(0,0,0,.12)" }} />
            <div className="mono" style={{ fontSize: 12.5, fontWeight: 800, color: m.color, whiteSpace: "nowrap" }}>{fmt(m.value)}{unit ? " " + unit : ""}</div>
          </div>
        );
      })}
    </div>
  );
}

/* ---- Revenue comparison ---- */
function RevenueCompare({ result, fmt }) {
  const items = [
    { label: "Revenue esperado", value: result.expRevenue, sub: "prob × spread × vol", col: "var(--ink)" },
    { label: "Revenue máximo", value: result.maxRevenue, sub: "si acepta sin negociar", col: "var(--muted)" },
    { label: "Revenue recomendado", value: result.recRevenue, sub: `al spread ${result.recommended} bps`, col: "var(--green-700)" },
  ];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 14 }}>
      {items.map((it, i) => (
        <div key={i} style={{ padding: "14px 16px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
          <div className="eyebrow" style={{ fontSize: 10, marginBottom: 6 }}>{it.label}</div>
          <div className="mono" style={{ fontSize: 19, fontWeight: 700, color: it.col, letterSpacing: "-0.02em" }}>{fmt.usd(it.value)}</div>
          <div style={{ fontSize: 11.5, color: "var(--muted-2)", marginTop: 3 }}>{it.sub}</div>
        </div>
      ))}
    </div>
  );
}

/* ---- Post-quote feedback → quotes DB (re-trains the model) ---- */
function SimulatorFeedback({ client, simParams, result, onSaved }) {
  const { fmt, fx } = window.KYO;
  const [estado, setEstado] = useStateSim("Aceptada");
  const [spreadReal, setSpreadReal] = useStateSim(String(simParams.spread ?? ""));
  const [tcReal, setTcReal] = useStateSim(simParams.tc ? String(simParams.tc) : "");
  const [contraoferta, setContraoferta] = useStateSim("");
  const [motivo, setMotivo] = useStateSim("");
  const [spreadCompetidor, setSpreadCompetidor] = useStateSim("");
  const [notas, setNotas] = useStateSim("");
  const [saving, setSaving] = useStateSim(false);
  const [saved, setSaved] = useStateSim(false);
  const [error, setError] = useStateSim("");

  const estadoColors = { Aceptada: "var(--accept)", Rechazada: "var(--reject)", Negociada: "#6B5BD2" };
  const impliedTc = !tcReal && spreadReal !== "" ? fx.impliedTc(parseFloat(spreadReal), simParams.tipo, simParams.tc) : null;
  const inp = { height: 36, padding: "0 11px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12.5, fontFamily: "var(--mono)", width: "100%" };
  const lbl = { fontSize: 11.5, fontWeight: 600, color: "var(--muted)", display: "flex", flexDirection: "column", gap: 4 };

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const payload = fx.completeQuote({
        cu: client.cu, cliente: client.name,
        producto: simParams.product, moneda: client.pair || "USD/PEN", tipo: simParams.tipo,
        volumen_usd: Number(simParams.volumeUSD) || null,
        spread: spreadReal === "" ? null : parseFloat(spreadReal),
        tc: tcReal === "" ? null : parseFloat(tcReal),
        estado,
        trader: simParams.trader || (client.stats && client.stats.mainTrader) || "Mesa FX",
        canal: "Mesa de dinero",
        motivo_rechazo: estado === "Rechazada" ? motivo : null,
        spread_competidor: spreadCompetidor === "" ? null : parseFloat(spreadCompetidor),
        contraoferta: contraoferta === "" ? null : parseFloat(contraoferta),
        notas,
        source: "simulator",
        sim_meta: JSON.stringify({
          simSpread: simParams.spread, recommended: result.recommended,
          conservative: result.conservative, aggressive: result.aggressive,
          probability: result.probability, decision: result.decision, confidence: result.confidence,
        }),
      });
      const d = await fetch("/api/quotes", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }).then(r => r.json());
      if (!d.ok) throw new Error(d.error || "No se pudo guardar.");
      // Refleja la cotización de inmediato en el historial del cliente (perfil,
      // Últimas cotizaciones): el libro Excel no incluye lo capturado a mano,
      // así que sin esto no aparecería hasta releer /api/quotes en otra vista.
      if (d.quote && window.KYO.dbQuoteToClientQuote) {
        if (!Array.isArray(client.quotes)) client.quotes = [];
        client.quotes.unshift(window.KYO.dbQuoteToClientQuote(d.quote));
      }
      onSaved && onSaved();
      setSaved(true);
    } catch (e) {
      setError(e.message || "No se pudo guardar.");
    }
    setSaving(false);
  };

  if (saved) {
    return (
      <div className="card fade-up" style={{ padding: 20, border: "1px solid color-mix(in srgb, var(--green) 30%, #fff)", background: "var(--green-tint)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ width: 34, height: 34, borderRadius: 10, display: "grid", placeItems: "center", background: "var(--green)", color: "#fff" }}>
            <Icon name="check" size={18} strokeWidth={2.6} />
          </span>
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: 14, fontWeight: 800 }}>Resultado registrado</div>
            <div style={{ fontSize: 12.5, color: "var(--muted)" }}>Guardado en la base local: alimenta el re-entrenamiento del modelo y el perfil del cliente.</div>
          </div>
          <button onClick={() => { setSaved(false); setNotas(""); }} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 9, padding: "8px 14px" }}>
            Registrar otro
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="card fade-up" style={{ padding: 22 }}>
      <h3 style={{ margin: "0 0 6px", fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
        <Icon name="gauge" size={17} strokeWidth={2} style={{ color: "var(--gold-600)" }} />¿Cómo terminó esta cotización?
      </h3>
      <p style={{ margin: "0 0 12px", fontSize: 12.5, color: "var(--muted)" }}>
        Human Edge sugirió <b className="mono" style={{ color: "var(--blue)" }}>{result.recommended} bps</b>
        <span className="mono"> (TC {fmt.tc(fx.impliedTc(result.recommended, simParams.tipo, simParams.tc))})</span> con probabilidad {Math.round(result.probability * 100)}%.
        Registra qué cotizaste y qué hizo el cliente — esto re-entrena el modelo.
      </p>
      <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
        {["Aceptada", "Rechazada", "Negociada"].map(s => (
          <button key={s} onClick={() => setEstado(s)} className="pill" style={{
            cursor: "pointer", padding: "7px 15px", fontSize: 12.5, fontWeight: 700,
            background: estado === s ? "color-mix(in srgb," + estadoColors[s] + " 12%, #fff)" : "var(--surface)",
            color: estado === s ? estadoColors[s] : "var(--muted)",
            border: "1.5px solid " + (estado === s ? estadoColors[s] : "var(--line)"),
          }}>{s}</button>
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10, marginBottom: 10 }}>
        <label style={lbl}>Spread cotizado real (bps)
          <input type="number" step="0.1" value={spreadReal} onChange={e => setSpreadReal(e.target.value)} style={inp} />
        </label>
        <label style={lbl}>TC cotizado real
          <input type="number" step="0.0001" placeholder={impliedTc ? `≈ ${fmt.tc(impliedTc)}` : "3.7150"} value={tcReal} onChange={e => setTcReal(e.target.value)} style={inp} />
        </label>
        <label style={lbl}>{estado === "Aceptada" ? "Contraoferta (si hubo)" : "Contraoferta del cliente (bps)"}
          <input type="number" step="0.1" placeholder="opcional" value={contraoferta} onChange={e => setContraoferta(e.target.value)} style={inp} />
        </label>
      </div>
      {estado === "Rechazada" && (
        <div className="fade-up" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginBottom: 10 }}>
          <label style={lbl}>Motivo del rechazo
            <select value={motivo} onChange={e => setMotivo(e.target.value)} style={{ ...inp, fontFamily: "var(--font)" }}>
              <option value="">Seleccionar…</option>
              {(window.KYO.REJECTION_REASONS || ["Precio", "Competencia", "Timing", "Otro"]).map(r => <option key={r}>{r}</option>)}
            </select>
          </label>
          <label style={lbl}>Spread del competidor (bps)
            <input type="number" step="0.1" placeholder="opcional" value={spreadCompetidor} onChange={e => setSpreadCompetidor(e.target.value)} style={inp} />
          </label>
        </div>
      )}
      <label style={{ ...lbl, marginBottom: 12 }}>Notas
        <input placeholder="Contexto: con quién se fue, condiciones, etc." value={notas} onChange={e => setNotas(e.target.value)} style={{ ...inp, fontFamily: "var(--font)" }} />
      </label>
      {error && <div style={{ marginBottom: 10, padding: "9px 12px", borderRadius: 9, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12.5, fontWeight: 600 }}>{error}</div>}
      <button onClick={save} disabled={saving} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 20px", borderRadius: 10, fontSize: 13.5, fontWeight: 700, color: "#fff", background: saving ? "var(--muted-2)" : "var(--green)", boxShadow: saving ? "none" : "0 4px 12px rgba(5,190,80,.25)" }}>
        <Icon name="check" size={16} strokeWidth={2.5} />{saving ? "Guardando…" : "Guardar resultado real"}
      </button>
    </div>
  );
}

/* ---- Cuadro blanco: notas del cliente + agregar nota ---- */
function CotizadorNotes({ client }) {
  const [notes, setNotes] = useStateSim(client.notes || []);
  const [adding, setAdding] = useStateSim(false);
  const [text, setText] = useStateSim("");

  const addNote = () => {
    if (!text.trim()) return;
    const note = { id: "N" + Date.now(), date: "Hoy", author: (window.KYO.user && window.KYO.user.name) || "Trader", text: text.trim(), tags: [], type: "General" };
    setNotes(prev => [note, ...prev]);
    // Persist to the lead timeline so it is not lost (append-only memory).
    fetch("/api/leads/note", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cu: client.cu, tipo: "nota", detalle: text.trim(), trader: (window.KYO.user && window.KYO.user.name) || "" }),
    }).catch(() => {});
    setText(""); setAdding(false);
  };

  return (
    <div className="card" style={{ padding: 22, background: "#fff" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12, gap: 10 }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="note" size={17} strokeWidth={2} style={{ color: "var(--blue)" }} />Notas del cliente
        </h3>
        <button onClick={() => setAdding(!adding)} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 700, color: adding ? "var(--ink-2)" : "#fff", background: adding ? "var(--surface-2)" : "var(--green)", border: adding ? "1px solid var(--line)" : "none", borderRadius: 9, padding: "8px 13px" }}>
          <Icon name={adding ? "x" : "plus"} size={14} strokeWidth={2.2} />{adding ? "Cancelar" : "Agregar notas de cliente"}
        </button>
      </div>
      {adding && (
        <div className="fade-up" style={{ display: "flex", gap: 8, marginBottom: 14 }}>
          <input value={text} onChange={e => setText(e.target.value)} onKeyDown={e => { if (e.key === "Enter") addNote(); }} autoFocus
            placeholder="Ej. Tesorero prefiere cerrar antes de las 11am; sensible si superamos 14 bps…"
            style={{ flex: 1, height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)" }} />
          <button onClick={addNote} disabled={!text.trim()} style={{ padding: "0 16px", borderRadius: 9, fontSize: 12.5, fontWeight: 700, color: "#fff", background: text.trim() ? "var(--green)" : "var(--muted-2)" }}>Guardar</button>
        </div>
      )}
      {notes.length > 0 ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {notes.slice(0, 6).map((n, i) => (
            <div key={n.id || i} style={{ padding: "10px 12px", borderRadius: 11, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
              <div style={{ fontSize: 12.5, color: "var(--ink-2)", lineHeight: 1.5 }}>{n.text}</div>
              <div style={{ marginTop: 4, fontSize: 10.5, color: "var(--muted)" }}>{n.date || "—"}{n.author ? " · " + n.author : ""}</div>
            </div>
          ))}
        </div>
      ) : (
        <div style={{ padding: "18px 14px", borderRadius: 11, background: "var(--surface-2)", color: "var(--muted)", fontSize: 12.5, textAlign: "center" }}>
          Sin notas registradas para {client.name}. Agrega la primera para dejar contexto de la relación.
        </div>
      )}
    </div>
  );
}

/* ==== COTIZADOR VIEW ==== */
function SimulatorView({ navigate, initialCU, viewParams = {} }) {
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const { fmt, fx, engine } = window.KYO;
  // Productos del Cotizador: Spot, Forward, NDF (sin Swap).
  const PRODUCTS = ["Spot", "Forward", "NDF"];
  const URGENCIES = [
    { key: "Baja", val: 20, color: "var(--green-700)", bg: "var(--green-soft)" },
    { key: "Normal", val: 50, color: "var(--gold-600)", bg: "var(--gold-soft)" },
    { key: "Alta", val: 85, color: "var(--reject)", bg: "var(--reject-soft)" },
  ];

  const [cu, setCu] = useStateSim(initialCU || "");
  const [product, setProduct] = useStateSim(PRODUCTS.includes(viewParams.product) ? viewParams.product : "Spot");
  const [tipo, setTipo] = useStateSim(["Compra", "Venta"].includes(viewParams.tipo) ? viewParams.tipo : "Compra");
  const [spread, setSpread] = useStateSim(() => Number(viewParams.spread) > 0 ? Number(viewParams.spread) : 12);
  const [volumeUSD, setVolumeUSD] = useStateSim(() => Number(viewParams.volume) >= 0 && viewParams.volume !== undefined ? Number(viewParams.volume) : 2000000);
  const [urgency, setUrgency] = useStateSim("Normal");
  const [tcManual, setTcManual] = useStateSim("");
  const [result, setResult] = useStateSim(null);
  const [exporting, setExporting] = useStateSim(false);
  const [animating, setAnimating] = useStateSim(false);
  const [simError, setSimError] = useStateSim(null);
  const [quotesTick, setQuotesTick] = useStateSim(0);
  const simControllerRef = useRefSim(null);
  const simRequestIdRef = useRefSim(0);
  const simMountedRef = useRefSim(true);
  const autoQuotedClientRef = useRefSim("");
  const prevCuRef = useRefSim(null);          // detecta cambio real de cliente
  const volumeEditedRef = useRefSim(false);   // el trader escribió su propio volumen

  const client = useMemoSim(() => clients.find(c => c.cu === cu), [cu, clients.length]);
  const spotUsed = tcManual && Number(tcManual) > 0 ? Number(tcManual) : null;

  const routeSimulator = changes => {
    invalidateSimulation();
    navigate("simulator", { cu, product, tipo, spread, volume: volumeUSD, ...changes });
  };

  const invalidateSimulation = () => {
    simRequestIdRef.current += 1;
    simControllerRef.current?.abort();
    simControllerRef.current = null;
    setAnimating(false);
    setResult(null);
    setSimError(null);
  };

  const selectClient = value => {
    invalidateSimulation();
    const selected = clients.find(candidate => String(candidate.cu) === String(value));
    const defaults = simClientSelectionDefaults(selected, tipo);
    volumeEditedRef.current = false;
    setCu(defaults.cu);
    setProduct(defaults.product);
    setTipo(defaults.tipo);
    setSpread(defaults.spread);
    setVolumeUSD(defaults.volumeUSD);
    // Navegación directa: routeSimulator incluye deliberadamente la oferta
    // actual, que aquí pertenece al cliente anterior.
    navigate("simulator", selected ? {
      cu: defaults.cu,
      product: defaults.product,
      tipo: defaults.tipo,
      spread: defaults.spread,
      volume: defaults.volumeUSD,
    } : {});
  };

  useEffectSim(() => () => {
    simMountedRef.current = false;
    simRequestIdRef.current += 1;
    simControllerRef.current?.abort();
  }, []);

  useEffectSim(() => {
    invalidateSimulation();
    const nextCu = viewParams.cu || "";
    setCu(nextCu);
    if (PRODUCTS.includes(viewParams.product)) setProduct(viewParams.product);
    else if (!nextCu) setProduct("Spot");
    if (["Compra", "Venta"].includes(viewParams.tipo)) setTipo(viewParams.tipo);
    else if (!nextCu) setTipo("Compra");
    if (Number(viewParams.spread) > 0) setSpread(Number(viewParams.spread));
    else if (!nextCu) setSpread(12);
    if (viewParams.volume !== undefined && Number(viewParams.volume) >= 0) setVolumeUSD(Number(viewParams.volume));
    else setVolumeUSD(2000000);
    setResult(null);
  }, [viewParams.cu, viewParams.product, viewParams.tipo, viewParams.spread, viewParams.volume]);

  const spreadRange = useMemoSim(() => {
    return simObservedSpreadRange(client);
  }, [client]);

  useEffectSim(() => {
    if (client) {
      const cuChanged = prevCuRef.current !== client.cu;
      prevCuRef.current = client.cu;
      setProduct(PRODUCTS.includes(viewParams.product) ? viewParams.product
        : PRODUCTS.includes(client.stats.mainProduct) ? client.stats.mainProduct : "Spot");
      // Dirección: la de la ruta, si no la dominante del flujo reciente.
      const nextTipo = (viewParams.tipo === "Compra" || viewParams.tipo === "Venta") ? viewParams.tipo
        : (cuChanged ? (simDominantTipo(client) || tipo) : tipo);
      if (nextTipo !== tipo) setTipo(nextTipo);
      // Spread en bps enteros: la mediana histórica trae un decimal del backend.
      setSpread(Number(viewParams.spread) > 0 ? Math.round(Number(viewParams.spread)) : Math.round(client.stats.medianAccepted));
      // Volumen: un valor explícito en la ruta (deep-link desde otra vista) se
      // conserva siempre. Solo usamos el ticket probable cuando la ruta no trae
      // volumen, para no mezclar los defaults de dos clientes distintos.
      if (cuChanged) {
        volumeEditedRef.current = false;
        const explicit = viewParams.volume !== undefined && Number.isFinite(Number(viewParams.volume))
          && Number(viewParams.volume) >= 0;
        const ticket = simTypicalTicket(client, nextTipo);
        if (explicit) setVolumeUSD(Number(viewParams.volume));
        else if (ticket) setVolumeUSD(ticket.value);
      } else if (viewParams.volume !== undefined && Number(viewParams.volume) >= 0) {
        setVolumeUSD(Number(viewParams.volume));
      }
    }
  }, [cu, viewParams.product, viewParams.tipo, viewParams.spread, viewParams.volume]);

  // Trae cotizaciones guardadas en SQLite (Cotizador/perfil) que el libro Excel
  // no incluye — sin esto, "Últimas cotizaciones" no mostraría lo recién guardado.
  useEffectSim(() => {
    if (client && window.KYO.syncClientQuotes) {
      window.KYO.syncClientQuotes(client.cu).then(() => setQuotesTick(t => t + 1));
    }
  }, [cu]);

  // Ticket típico del cliente para la dirección actual (para el hint y los
  // defaults). Se recalcula cuando llegan las cotizaciones sincronizadas.
  const ticketHint = useMemoSim(() => simTypicalTicket(client, tipo), [client, tipo, quotesTick]);

  // Cuando la sincronización trae historial nuevo y el trader aún no tocó el
  // volumen, refinar el default con el ticket recién calculado. Un volumen
  // explícito de ruta tiene prioridad también en esta segunda sincronización.
  useEffectSim(() => {
    const hasExplicitRouteVolume = viewParams.volume !== undefined
      && Number.isFinite(Number(viewParams.volume))
      && Number(viewParams.volume) >= 0;
    if (client && !hasExplicitRouteVolume && !volumeEditedRef.current && ticketHint) {
      setVolumeUSD(ticketHint.value);
    }
  }, [quotesTick, viewParams.volume, client?.cu]);

  const runSim = useCbSim(async () => {
    if (!client) return;
    simControllerRef.current?.abort();
    const controller = new AbortController();
    simControllerRef.current = controller;
    const requestId = ++simRequestIdRef.current;
    setAnimating(true);
    setSimError(null);
    const urg = (URGENCIES.find(u => u.key === urgency) || URGENCIES[1]).val;
    try {
      let r;
      if (window.KYO.dataStore.mode === "uploaded") {
        const resp = await fetch("/api/pricing/simulate", {
          method: "POST", headers: { "Content-Type": "application/json" },
          signal: controller.signal,
          body: JSON.stringify({ cu: client.cu, spread, volumeUSD, product, pair: client.pair, tipo, urgency: urg, channel: "Mesa de dinero", trader: client.stats.mainTrader, tenor: "Spot" }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || !data.ok) throw new Error(data.error || "No se pudo cotizar con el modelo Python.");
        r = {
          ...data.result,
          benchmark_source: data.benchmark_source,
          acceptance_source: data.acceptance_source,
          client_data_points: data.client_data_points,
          trend: data.trend,
        };
      } else {
        await new Promise(res => setTimeout(res, 350));
        r = engine.simulate(client, { spread, volumeUSD, product, pair: client.pair, tipo, urgency: urg, volatility: window.KYO.market.regimeScore, channel: "Mesa de dinero", trader: client.stats.mainTrader, tenor: "Spot" });
      }
      if (simIsLatestRequest(simMountedRef.current, requestId, simRequestIdRef.current, controller.signal)) setResult(r);
    } catch (err) {
      if (simIsLatestRequest(simMountedRef.current, requestId, simRequestIdRef.current, controller.signal) && err.name !== "AbortError") setSimError(err.message || "Error al cotizar.");
    } finally {
      if (simIsLatestRequest(simMountedRef.current, requestId, simRequestIdRef.current, controller.signal)) {
        simControllerRef.current = null;
        setAnimating(false);
      }
    }
  }, [client, spread, volumeUSD, product, tipo, urgency]);

  // Al seleccionar otro cliente, la recomendación se cotiza inmediatamente
  // con SUS defaults. Los cambios posteriores de la oferta siguen siendo
  // deliberados y se confirman con el botón Cotizar.
  useEffectSim(() => {
    if (!client) { autoQuotedClientRef.current = ""; return undefined; }
    if (autoQuotedClientRef.current === String(client.cu)) return undefined;
    const defaults = simClientSelectionDefaults(client, tipo);
    const routeSpread = Number(viewParams.spread);
    const expectedSpread = Number.isFinite(routeSpread) && routeSpread > 0 ? routeSpread : defaults.spread;
    const routeVolume = Number(viewParams.volume);
    const expectedVolume = viewParams.volume !== undefined && Number.isFinite(routeVolume) && routeVolume >= 0 ? routeVolume : defaults.volumeUSD;
    const expectedProduct = PRODUCTS.includes(viewParams.product) ? viewParams.product : defaults.product;
    const expectedTipo = ["Compra", "Venta"].includes(viewParams.tipo) ? viewParams.tipo : defaults.tipo;
    // Espera el render que ya aplicó los defaults/deep-link del CU nuevo; de
    // otro modo el timer capturaría la oferta genérica del render anterior.
    if (Number(spread) !== Number(expectedSpread) || Number(volumeUSD) !== Number(expectedVolume)
        || product !== expectedProduct || tipo !== expectedTipo) return undefined;
    autoQuotedClientRef.current = String(client.cu);
    const timer = setTimeout(() => runSim(), 0);
    return () => clearTimeout(timer);
  }, [client?.cu, spread, volumeUSD, product, tipo, viewParams.spread, viewParams.volume, viewParams.product, viewParams.tipo]);

  const act = client?.activity;
  const tcOf = (bps) => fx.impliedTc(bps, tipo, spotUsed);
  // ROF (revenue on face): spread_bps × volume / 10_000
  const rof = volumeUSD > 0 && spread > 0 ? Math.round((spread * volumeUSD) / 10000) : 0;

  const exportCurrentPricing = useCbSim(async () => {
    if (!client || !result || !window.KYO.exportPricing) return;
    setExporting(true);
    setSimError(null);
    try {
      const effectiveSpot = spotUsed || window.KYO.liveSpot || window.KYO.market?.spot || null;
      await window.KYO.exportPricing({
        client,
        params: {
          product, tipo, pair: client.pair, volumeUSD, spread, urgency,
          spot: effectiveSpot,
          impliedTc: fx.impliedTc(spread, tipo, spotUsed),
          channel: "Mesa de dinero",
          tenor: product === "Spot" ? "Spot" : product,
          rof,
        },
        result,
        rangeTcs: {
          conservative: fx.impliedTc(result.conservative, tipo, spotUsed),
          recommended: fx.impliedTc(result.recommended, tipo, spotUsed),
          aggressive: fx.impliedTc(result.aggressive, tipo, spotUsed),
        },
        market: window.KYO.market || {},
        lastQuotes: simLastQuotes(client, 10),
        notes: client.notes || [],
      });
    } catch (error) {
      setSimError(error.message || "No se pudo exportar el Cotizador.");
    } finally {
      setExporting(false);
    }
  }, [client, result, product, tipo, volumeUSD, spread, urgency, spotUsed, rof]);

  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 14, marginBottom: 22, flexWrap: "wrap" }}>
        <div>
          <div className="eyebrow" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            Cotizador
          </div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Cotizador</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Rangos de spread y tipo de cambio según el perfil del cliente.</p>
        </div>
        {window.PortfolioSelector && <PortfolioSelector compact />}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "420px 1fr", gap: 22, alignItems: "start" }}>
        {/* LEFT: Form */}
        <div className="card" style={{ padding: 22, position: "sticky", top: 20 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <SimField label="Cliente">
              <ClientCombo value={cu} onChange={selectClient} placeholder="Buscar cliente por nombre o CU…" options={clients.map(c => ({ value: c.cu, label: c.name + " · " + c.cu }))} />
            </SimField>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
              <SimField label="Producto"><SimSelect value={product} onChange={value => routeSimulator({ product: value })} options={PRODUCTS} /></SimField>
              <SimField label="Tipo"><SimSelect value={tipo} onChange={value => {
                routeSimulator({ tipo: value });
                // Cambiar la dirección actualiza el volumen al ticket típico de
                // ESA dirección, salvo que el trader ya haya escrito el suyo.
                if (client && !volumeEditedRef.current) {
                  const t = simTypicalTicket(client, value);
                  if (t) setVolumeUSD(t.value);
                }
              }} options={["Compra", "Venta"]} /></SimField>
            </div>

            {/* TC: arriba del volumen para línea visual lógica. Una vez el trader
                escribe su propio TC, todo el Cotizador (implícitos, rangos, TC
                cotizado real) pasa a usar ESE valor — Kambista deja de ser la
                referencia y el hint lo deja explícito para que no parezca que
                se sigue usando el precio de Kambista. */}
            <SimField label="Tipo de cambio (TC)" hint={spotUsed ? "Usando tu TC manual · borra el campo para volver a Kambista" : "Ref. Kambista · edita si está desactualizado"}>
              <input type="number" step="0.0001" value={tcManual} onChange={e => { invalidateSimulation(); setTcManual(e.target.value); }}
                placeholder={"Spot: " + fmt.tc(window.KYO.liveSpot || window.KYO.market.spot)}
                className="mono" style={{ width: "100%", height: 42, padding: "0 14px", borderRadius: 11, border: "1px solid " + (spotUsed ? "var(--blue)" : "var(--line)"), background: "var(--surface)", fontSize: 15, fontWeight: 700, color: spotUsed ? "var(--blue)" : "var(--ink)", outline: "none" }} />
            </SimField>

            {/* Volumen: número libre + ROF en tiempo real. Arranca en el ticket
                más probable del cliente para la dirección elegida. */}
            <SimField label="Volumen USD" hint={client && ticketHint ? `Ticket típico ${tipo}: ${fmt.usd(ticketHint.value)} · según ${ticketHint.basis}` : undefined}>
              <div style={{ display: "flex", gap: 10, alignItems: "stretch" }}>
                <input type="number" min={0} step={100000} value={volumeUSD}
                  onChange={e => { volumeEditedRef.current = true; routeSimulator({ volume: Math.max(0, Number(e.target.value) || 0) }); }}
                  className="mono" style={{ flex: 1, height: 48, padding: "0 14px", borderRadius: 11, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 15, fontWeight: 700, color: "var(--ink)", outline: "none" }} />
                <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "flex-end", padding: "6px 14px", borderRadius: 11, border: "1.5px solid var(--green-soft)", background: "var(--green-tint)", minWidth: 88 }}>
                  <span className="eyebrow" style={{ fontSize: 8.5, color: "var(--green-700)", letterSpacing: 0.5 }}>ROF estimado</span>
                  <span className="mono" style={{ fontSize: 15, fontWeight: 900, color: "var(--green-700)", marginTop: 1 }}>{rof > 0 ? fmt.usd(rof) : "—"}</span>
                </div>
              </div>
            </SimField>

            {/* Spread propuesto: stepper entero sin coma */}
            <SimField label="Spread propuesto" hint={client ? `Rango observado ${spreadRange.min}–${spreadRange.max} bps · ${spreadRange.source === "3m" ? "últimos 3 meses" : "histórico/reciente"}` : "Selecciona un cliente"}>
              <PrecisionSpreadInput value={spread} onChange={value => routeSimulator({ spread: value })} min={spreadRange.min} max={spreadRange.max} client={client} />
            </SimField>

            {/* Tendencia: señal de display, descontado el efecto del ticket.
                Nunca entra al cálculo del precio. */}
            <TrendChip trend={result && result.trend} />


            {/* TC implícito: debajo del spread, no dentro del box */}
            {spotUsed || window.KYO.fx ? (() => {
              const itc = window.KYO.fx ? window.KYO.fx.impliedTc(spread, tipo, spotUsed) : null;
              return itc ? (
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: -8 }}>
                  <span style={{ fontSize: 11.5, color: "var(--muted)", fontWeight: 600 }}>TC implícito</span>
                  <span className="mono" style={{ fontSize: 13.5, fontWeight: 800, color: "var(--blue)", background: "var(--blue-soft)", padding: "3px 10px", borderRadius: 8 }}>
                    {window.KYO.fmt.tc(itc)}
                  </span>
                </div>
              ) : null;
            })() : null}

            {/* Urgencia: 3 botones */}
            <SimField label="Urgencia de ejecución">
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                {URGENCIES.map(u => {
                  const on = urgency === u.key;
                  return (
                    <button key={u.key} onClick={() => { invalidateSimulation(); setUrgency(u.key); }} style={{
                      padding: "10px 0", borderRadius: 10, fontSize: 13, fontWeight: 700,
                      color: on ? "#fff" : u.color, background: on ? u.color : u.bg,
                      border: "1.5px solid " + (on ? u.color : "transparent"), transition: "all .15s",
                    }}>{u.key}</button>
                  );
                })}
              </div>
            </SimField>

            <button onClick={runSim} disabled={!client || animating} style={{
              width: "100%", height: 48, borderRadius: 12, fontSize: 15, fontWeight: 700, color: "#fff",
              background: client ? "var(--green)" : "var(--muted-2)", boxShadow: client ? "0 4px 14px rgba(5,190,80,.28)" : "none",
              display: "flex", alignItems: "center", justifyContent: "center", gap: 10, opacity: animating ? 0.7 : 1,
            }}>
              {animating ? <span className="spin"><Icon name="refresh" size={18} /></span> : <Icon name="gauge" size={18} strokeWidth={2.2} />}
              {animating ? "Cotizando…" : "Cotizar"}
            </button>
          </div>
        </div>

        {/* RIGHT: Arriba resumen cliente · Centro rangos · Abajo notas */}
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          {/* ARRIBA: resumen del cliente (mismos datos que la tabla) */}
          {client ? (
              <div className="card" style={{ padding: 20 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 14 }}>
                  <Avatar name={client.name} size={42} />
                  <div style={{ flex: 1, lineHeight: 1.3 }}>
                    <div style={{ fontSize: 15.5, fontWeight: 800 }}>{client.name}</div>
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{client.cu}{client.ejecutivo ? " · " + client.ejecutivo : ""} · {client.sector || "Cliente"}</div>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginTop: 4 }}>
                      {act?.totalRevenue > 0 && <span className="pill" style={{ fontSize: 10.5, padding: "2px 8px", background: "var(--green-soft)", color: "var(--green-700)", fontWeight: 700 }}>ROF Total: {fmt.usd(act.totalRevenue)}</span>}
                      {client.phone
                        ? <a href={"tel:" + String(client.phone).replace(/[^\d+]/g, "")} title="Llamar al cliente" className="mono" style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 10.5, fontWeight: 800, color: "var(--green-700)", background: "var(--green-soft)", padding: "2px 8px", borderRadius: 999 }}>
                            <Icon name="phone" size={11} strokeWidth={2.2} />{client.phone}
                          </a>
                        : <button onClick={() => navigate("clients", { cu: client.cu })} title="Agregar el número en el perfil del cliente" style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 10.5, fontWeight: 800, color: "var(--blue)", background: "var(--blue-tint)", padding: "2px 8px", borderRadius: 999 }}>
                            <Icon name="plus" size={11} strokeWidth={2.4} />Agregar número
                          </button>}
                    </div>
                  </div>
                  <button onClick={() => navigate("clients", { cu: client.cu })} style={{ fontSize: 12, fontWeight: 700, color: "var(--blue)", display: "flex", alignItems: "center", gap: 4 }}>
                    Perfil <Icon name="arrowR" size={12} strokeWidth={2.2} />
                  </button>
                </div>
                {act && (
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 12, paddingTop: 14, borderTop: "1px solid var(--line)", marginBottom: 14 }}>
                    <div><div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 3 }}>Meses activos</div><div className="mono" style={{ fontSize: 18, fontWeight: 800, color: act.risk ? "var(--reject)" : "var(--ink)" }}>{act.activeMonths12m}/12</div></div>
                    <div><div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 3 }}>Volumen total</div><div className="mono" style={{ fontSize: 18, fontWeight: 800 }}>{fmt.usd(act.volumeUsd)}</div></div>
                    <div><div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 3 }}>Última op.</div><div className="mono" style={{ fontSize: 18, fontWeight: 800 }}>{act.monthsSinceLast != null ? (act.monthsSinceLast <= 1 ? "Este mes" : act.monthsSinceLast + " m.") : "—"}</div></div>
                  </div>
                )}
                {/* Spread histórico: 3 tarjetas histórico + 3 tarjetas 3 meses */}
                {act && act.spreadAvg?.bps != null && (
                  <div style={{ paddingBottom: 14, marginBottom: 14, borderBottom: "1px solid var(--line)" }}>
                    <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 8 }}>Spread histórico</div>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginBottom: 10 }}>
                      {[
                        { label: "Mín cobrado", val: act.spreadMin?.bps, color: "var(--accept)" },
                        { label: "Promedio", val: act.spreadAvg?.bps, color: "var(--ink-2)" },
                        { label: "Máx histórico", val: act.spreadMax?.bps, color: "var(--gold-600)" },
                      ].map(({ label, val, color }) => (
                        <div key={label} style={{ background: "var(--surface-2)", borderRadius: 10, padding: "8px 10px", textAlign: "center" }}>
                          <div className="eyebrow" style={{ fontSize: 9, color: "var(--muted)", marginBottom: 4 }}>{label}</div>
                          <div className="mono" style={{ fontSize: 15, fontWeight: 800, color }}>{val != null ? val.toFixed(1) : "—"} <span style={{ fontSize: 10, fontWeight: 500 }}>bps</span></div>
                        </div>
                      ))}
                    </div>
                    {act.spreadAvg3m?.bps != null && (
                      <>
                        <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 8, color: "var(--blue)" }}>Últimos 3 meses</div>
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                          {[
                            { label: "Mín cobrado", val: act.spreadMin3m?.bps, color: "var(--accept)" },
                            { label: "Promedio", val: act.spreadAvg3m?.bps, color: "var(--ink-2)" },
                            { label: "Máx histórico", val: act.spreadMax3m?.bps, color: "var(--gold-600)" },
                          ].map(({ label, val, color }) => (
                            <div key={label} style={{ background: "var(--blue-tint)", borderRadius: 10, padding: "8px 10px", textAlign: "center" }}>
                              <div className="eyebrow" style={{ fontSize: 9, color: "var(--muted)", marginBottom: 4 }}>{label}</div>
                              <div className="mono" style={{ fontSize: 15, fontWeight: 800, color }}>{val != null ? val.toFixed(1) : "—"} <span style={{ fontSize: 10, fontWeight: 500 }}>bps</span></div>
                            </div>
                          ))}
                        </div>
                      </>
                    )}
                  </div>
                )}
                {act && (
                  <div><ActivityHeatmap activity={act} size={12} /></div>
                )}
                {/* Últimas 3 cotizaciones del cliente */}
                {(() => {
                  const lastQuotes = simLastQuotes(client, 3);
                  if (!lastQuotes.length) return null;
                  const Q_STATUS_COLORS = { "Aceptada": "var(--accept)", "Rechazada": "var(--reject)", "Pendiente": "var(--muted)" };
                  return (
                    <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
                      <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 8, display: "flex", alignItems: "center", gap: 5 }}>
                        <Icon name="clock" size={11} style={{ color: "var(--muted)" }} />Últimas cotizaciones
                      </div>
                      <div style={{ overflow: "hidden", border: "1px solid var(--line)", borderRadius: 10 }}>
                        <div style={{ display: "grid", gridTemplateColumns: "68px 1fr 52px 68px 24px", gap: 7, padding: "8px 9px", background: "var(--surface-2)", borderBottom: "1px solid var(--line)" }}>
                          {["Fecha", "Producto", "Spread", "Estado", ""].map((h, i) => <span key={h || "action"} className="eyebrow" style={{ fontSize: 9.3, textAlign: i === 2 ? "right" : "left" }}>{h}</span>)}
                        </div>
                        {lastQuotes.map((q, i) => {
                          const status = q.status || (q.accepted ? "Aceptada" : "Rechazada");
                          const col = Q_STATUS_COLORS[status] || "var(--muted)";
                          const s = simQuoteSpread(q);
                          return (
                            <div key={q.id || i} style={{ display: "grid", gridTemplateColumns: "68px 1fr 52px 68px 24px", gap: 7, alignItems: "center", padding: "8px 9px", borderBottom: i < lastQuotes.length - 1 ? "1px solid var(--line-2)" : "none" }}>
                              <span className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>{fmt.date(q.fecha || q.date)}</span>
                              <span style={{ fontSize: 11.5, fontWeight: 800, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{q.product || "Spot"}{q.tipo ? " · " + q.tipo : ""}</span>
                              <span className="mono" style={{ fontSize: 11.5, fontWeight: 900, textAlign: "right" }}>{s != null ? s.toFixed(1) : "—"}</span>
                              <span className="pill" style={{ fontSize: 10, padding: "2px 7px", fontWeight: 800, background: "color-mix(in srgb," + col + " 12%, #fff)", color: col, justifySelf: "start" }}>{status}</span>
                              <button type="button" title="Agendar seguimiento de esta cotización" onClick={() => navigate("agenda", {
                                action: "create", source: "cotizacion-guardada", cu: String(client.cu),
                                product: q.product || "Spot", direction: q.tipo || tipo,
                                currency: q.pair || client.pair || "USD/PEN",
                                volumeUSD: q.volumeUSD || q.amountUsd || volumeUSD,
                                spread: s,
                              })} style={{ width: 24, height: 24, borderRadius: 7, display: "grid", placeItems: "center", color: "var(--blue)", background: "var(--blue-tint)" }}>
                                <Icon name="calendar" size={12} strokeWidth={2.2} />
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })()}
              </div>
          ) : (
            <div className="card" style={{ padding: "50px 40px", textAlign: "center" }}>
              <div style={{ width: 60, height: 60, borderRadius: 16, background: "var(--surface-2)", display: "grid", placeItems: "center", margin: "0 auto 16px" }}>
                <Icon name="gauge" size={28} strokeWidth={1.5} style={{ color: "var(--muted-2)" }} />
              </div>
              <h3 style={{ margin: "0 0 8px", fontSize: 18, fontWeight: 700, color: "var(--ink-2)" }}>Selecciona un cliente para cotizar</h3>
              <p style={{ margin: "0 auto", maxWidth: 420, fontSize: 14, color: "var(--muted)", lineHeight: 1.55 }}>
                El Cotizador calculará los rangos de spread y tipo de cambio recomendados según el perfil del cliente.
              </p>
            </div>
          )}

          {simError && (
            <div className="card" style={{ padding: "14px 18px", background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13.5, fontWeight: 700, display: "flex", alignItems: "center", gap: 10 }}>
              <Icon name="alert" size={18} strokeWidth={2.2} />{simError}
            </div>
          )}

          {result && client && (
            <>
              {/* CENTRO: rangos de spread y TC (visual, prominente) */}
              <div className="card fade-up" style={{ padding: 24 }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 14, marginBottom: 12, minHeight: 66, flexWrap: "wrap" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                    <ProbGauge value={result.probability} size={86} label="Prob." />
                    <div>
                      <DecisionChip decision={result.decision} size="lg" />
                      <div className="mono" style={{ fontSize: 12.5, color: "var(--muted)", marginTop: 8 }}>Confianza {Math.round((result.confidence || 0) * 100)}%</div>
                      {result.acceptance_source && (
                        <div className="mono" style={{ fontSize: 11, color: "var(--muted)", marginTop: 4 }}>
                        {(() => {
                          const bs = { cliente_ajustado: "cliente (por ticket)", cliente_pool: "cliente (elasticidad típica)", cliente_mediana: "cliente (mediana)", cartera: "cartera", fallback_default: "genérico" };
                          const as = { ml: "datos (ML)", heuristica_calibrada: "datos (calibrada)", heuristica_base: "reglas" };
                          const dp = result.client_data_points || {};
                          const pocos = (dp.transactions || 0) < 5 || result.benchmark_source === "cartera" || result.benchmark_source === "fallback_default";
                          return (
                            <>
                              Benchmark: {bs[result.benchmark_source] || result.benchmark_source} · Aceptación: {as[result.acceptance_source] || result.acceptance_source}
                              {pocos && <span style={{ color: "var(--gold-600)" }}> · ⚠ poca data del cliente</span>}
                            </>
                          );
                        })()}
                        </div>
                      )}
                    </div>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 7, flexWrap: "wrap" }}>
                    <button type="button" onClick={() => navigate("agenda", {
                      action: "create", source: "cotizador", cu: String(client.cu),
                      product, direction: tipo, currency: client.pair || "USD/PEN",
                      volumeUSD, spread,
                    })} style={{ height: 38, padding: "0 13px", borderRadius: 10, display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 7, color: "var(--blue)", background: "var(--blue-tint)", border: "1px solid var(--blue-soft)", fontSize: 12.5, fontWeight: 800 }}>
                      <Icon name="calendar" size={15} strokeWidth={2.2} />Agendar seguimiento
                    </button>
                    <button onClick={exportCurrentPricing} disabled={exporting} style={{ height: 38, padding: "0 14px", borderRadius: 10, display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 7, color: "var(--green-700)", background: "var(--green-tint)", border: "1px solid var(--green-soft)", fontSize: 12.5, fontWeight: 800, opacity: exporting ? .65 : 1 }}>
                      {exporting ? <span className="spin"><Icon name="refresh" size={15} /></span> : <Icon name="download" size={15} strokeWidth={2.2} />}
                      {exporting ? "Exportando…" : "Exportar Excel"}
                    </button>
                  </div>
                </div>

                {/* Insights de volatilidad quant (pronóstico GARCH/EWMA del backend) */}
                <VolInsightsPanel vol={result.vol} fmt={fmt} />

                <div style={{ borderTop: "1px solid var(--line)", paddingTop: 18, marginTop: 8 }}>
                  <LiveSpreadPicker
                    spread={spread}
                    onSpread={value => routeSimulator({ spread: value })}
                    result={result}
                    volumeUSD={volumeUSD}
                    tipo={tipo}
                    spot={spotUsed}
                    fmt={fmt}
                    client={client}
                  />
                </div>

                <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
                  <button onClick={() => navigate("clients", { cu: client.cu })} style={{ flex: 1, height: 42, borderRadius: 11, fontSize: 13.5, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface-2)", border: "1px solid var(--line)", display: "flex", alignItems: "center", justifyContent: "center", gap: 8 }}>
                    <Icon name="user" size={16} />Ver perfil
                  </button>
                </div>
              </div>

              {/* ABAJO: notas del cliente + agregar */}
              <CotizadorNotes client={client} />

              {/* Feedback → re-entrena el modelo */}
              <SimulatorFeedback
                key={"fb-" + client.cu + "-" + spread + "-" + (result.probability || 0)}
                client={client}
                simParams={{ spread, volumeUSD, product, tipo, trader: client.stats.mainTrader, tc: spotUsed }}
                result={result}
                onSaved={() => setQuotesTick(t => t + 1)}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { SimulatorView, SimulatorFeedback, SpreadSlider, getSpreadZone, RangeBar, CotizadorNotes, VolInsightsPanel, TrendChip, simObservedSpreadRange, simLastQuotes, simQuoteSpread, simTypicalTicket, simDominantTipo, simClientSelectionDefaults, simIsLatestRequest });
