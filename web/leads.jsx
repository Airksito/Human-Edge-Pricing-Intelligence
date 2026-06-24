// leads.jsx — Commercial leads tracking: SharePoint ops Excel → monthly
// activity dots, suggested states (activar/reactivar/churn) and trader follow-up.
const { useState: useStateLe, useEffect: useEffectLe, useMemo: useMemoLe, useRef: useRefLe, useCallback: useCbLe } = React;

const LEAD_STATE_STYLE = {
  "Activo": { color: "var(--green-700)", bg: "var(--green-soft)" },
  "Por activar": { color: "var(--blue)", bg: "var(--blue-soft)" },
  "Reactivar": { color: "var(--gold-600)", bg: "var(--gold-soft)" },
  "Riesgo de churn": { color: "var(--negotiate)", bg: "var(--negotiate-soft)" },
  "Perdido": { color: "var(--reject)", bg: "var(--reject-soft)" },
};

function LeadStatePill({ estado, manual }) {
  const s = LEAD_STATE_STYLE[estado] || { color: "var(--muted)", bg: "var(--surface-3)" };
  return (
    <span className="pill" style={{ background: s.bg, color: s.color, fontSize: 11.5, padding: "4px 10px", whiteSpace: "nowrap" }}>
      <span style={{ width: 6, height: 6, borderRadius: 99, background: s.color }} />
      {estado}{manual && <span title="Estado fijado por el trader" style={{ fontSize: 9, opacity: 0.8 }}>✎</span>}
    </span>
  );
}

/* 12-month activity dots. Filled = operated that month; the gap after the last
   active month is tinted red so the desk sees exactly where the client stopped. */
function MonthlyDots({ monthly, estado }) {
  let lastActive = -1;
  monthly.forEach((m, i) => { if (m.active) lastActive = i; });
  const atRisk = estado === "Riesgo de churn" || estado === "Reactivar" || estado === "Perdido";
  return (
    <div style={{ display: "flex", gap: 4, alignItems: "flex-start" }}>
      {monthly.map((m, i) => {
        const gap = !m.active && i > lastActive && lastActive >= 0;
        return (
          <div key={m.month} title={`${m.label} ${m.month.slice(0, 4)}: ${m.active ? m.ops + " ops · " + window.KYO.fmt.usd(m.monto) : "sin operaciones"}`}
            style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 3, cursor: "default" }}>
            <span style={{
              width: 10, height: 10, borderRadius: 99,
              background: m.active ? "var(--green)" : gap && atRisk ? "var(--reject-soft)" : "var(--surface-3)",
              border: m.active ? "1px solid var(--green-600)" : gap && atRisk ? "1px dashed var(--reject)" : "1px solid var(--line)",
            }} />
            <span style={{ fontSize: 8, color: "var(--muted-2)", fontWeight: 600 }}>{m.label[0]}</span>
          </div>
        );
      })}
    </div>
  );
}

/* Inline follow-up editor: state override + notes + next action with date. */
function LeadTracker({ lead, onSaved }) {
  const [estado, setEstado] = useStateLe(lead.estado);
  const [notas, setNotas] = useStateLe(lead.notas || "");
  const [accion, setAccion] = useStateLe(lead.proximaAccion || "");
  const [fecha, setFecha] = useStateLe(lead.fechaAccion || "");
  const [saving, setSaving] = useStateLe(false);
  const states = ["Activo", "Por activar", "Reactivar", "Riesgo de churn", "Perdido"];
  const inputStyle = { height: 34, padding: "0 10px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12.5, fontFamily: "var(--font)" };

  const save = async () => {
    setSaving(true);
    try {
      const resp = await fetch("/api/leads/track", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          cu: lead.cu, estado, notas, proxima_accion: accion, fecha_accion: fecha,
          trader: window.KYO.currentTraderName ? (window.KYO.currentTraderName() || window.KYO.user?.name) : window.KYO.user?.name,
        }),
      });
      const d = await resp.json();
      if (!d.ok) throw new Error(d.error || "No se pudo guardar");
      if (onSaved) onSaved();
    } catch (e) { console.warn("[KYO] lead track:", e.message); }
    setSaving(false);
  };

  return (
    <div className="fade-up" style={{ padding: "14px 16px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)", display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 10, fontSize: 12.5, color: "var(--ink-2)", lineHeight: 1.5 }}>
        <span style={{ width: 28, height: 28, borderRadius: 9, flexShrink: 0, display: "grid", placeItems: "center", background: "var(--gold-soft)", color: "var(--gold-600)" }}>
          <Icon name="zap" size={14} strokeWidth={2} />
        </span>
        <div>
          <b>Acción sugerida por KYO:</b> {lead.accion}
          {lead.trackedAt && <div style={{ fontSize: 11, color: "var(--muted)", marginTop: 3 }}>Último seguimiento: {lead.trackedBy || "—"} · {window.KYO.fmt.date(lead.trackedAt)}</div>}
        </div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "180px 1fr 200px 150px", gap: 10 }}>
        <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11, fontWeight: 700, color: "var(--muted)" }}>
          Estado
          <select value={estado} onChange={e => setEstado(e.target.value)} style={inputStyle}>
            {states.map(s => <option key={s} value={s}>{s}{s === lead.estadoSugerido ? " (sugerido)" : ""}</option>)}
          </select>
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11, fontWeight: 700, color: "var(--muted)" }}>
          Notas del trader
          <input value={notas} onChange={e => setNotas(e.target.value)} placeholder="¿Qué pasó en el último contacto?" style={inputStyle} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11, fontWeight: 700, color: "var(--muted)" }}>
          Próxima acción
          <input value={accion} onChange={e => setAccion(e.target.value)} placeholder="Ej. llamar, enviar propuesta…" style={inputStyle} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11, fontWeight: 700, color: "var(--muted)" }}>
          Fecha objetivo
          <input type="date" value={fecha} onChange={e => setFecha(e.target.value)} style={inputStyle} />
        </label>
      </div>
      <div>
        <button onClick={save} disabled={saving} style={{ display: "inline-flex", alignItems: "center", gap: 7, padding: "9px 18px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "#fff", background: saving ? "var(--muted-2)" : "var(--green)" }}>
          <Icon name="check" size={15} strokeWidth={2.4} />{saving ? "Guardando…" : "Guardar seguimiento"}
        </button>
      </div>
    </div>
  );
}

/* =========== LEAD PROFILE (#/leads/:cu) =========== */

/* 12-month activity as bars (height = monto USD), green when active. */
function LeadMonthlyBars({ monthly }) {
  const fmt = window.KYO.fmt;
  const max = Math.max(...(monthly || []).map(m => m.monto), 1);
  return (
    <div style={{ display: "flex", gap: 7, alignItems: "flex-end", height: 120 }}>
      {(monthly || []).map(m => (
        <div key={m.month} title={`${m.label} ${m.month.slice(0, 4)}: ${m.active ? m.ops + " ops · " + fmt.usd(m.monto) : "sin operaciones"}`}
          style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 5, height: "100%", justifyContent: "flex-end" }}>
          <div style={{
            width: "100%", borderRadius: "5px 5px 2px 2px",
            height: m.active ? Math.max(8, (m.monto / max) * 92) : 4,
            background: m.active ? "var(--green)" : "var(--surface-3)",
            border: m.active ? "1px solid var(--green-600)" : "1px solid var(--line)",
            transition: "height .4s",
          }} />
          <span style={{ fontSize: 9, color: "var(--muted-2)", fontWeight: 600 }}>{m.label[0]}</span>
        </div>
      ))}
    </div>
  );
}

/* AI summary of the lead's timeline (notes + follow-ups) with rule fallback. */
const _leadAiCache = {};
function LeadAISummary({ lead }) {
  const events = lead.events || [];
  const cacheKey = lead.cu + ":" + events.length;
  const [ai, setAi] = useStateLe(() => _leadAiCache[cacheKey] || null);

  useEffectLe(() => {
    let cancelled = false;
    if (_leadAiCache[cacheKey] !== undefined || !events.length) return;
    fetch("/api/ai/notes-summary", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        clientName: lead.cliente,
        notes: events.slice(0, 14).map(e => ({ text: [e.detalle, e.proxima_accion ? "Próxima acción: " + e.proxima_accion : ""].filter(Boolean).join(". "), tags: [], type: e.tipo, date: String(e.fecha || "").slice(0, 10) })),
        scores: {},
      }),
    }).then(r => r.json()).then(d => {
      _leadAiCache[cacheKey] = (d && d.summary) || null;
      if (!cancelled) setAi(_leadAiCache[cacheKey]);
    }).catch(() => { _leadAiCache[cacheKey] = null; });
    return () => { cancelled = true; };
  }, [cacheKey]);

  const ruleSummary = `${lead.cliente} está en estado "${lead.estado}" (${lead.mesesSinOperar} meses sin operar, ${lead.mesesActivos12m}/12 meses activos). ${lead.accion}`;
  const summary = ai || ruleSummary;
  return (
    <div style={{ padding: "16px 18px", borderRadius: 12, background: "linear-gradient(135deg, var(--blue-tint) 0%, var(--surface-2) 100%)", border: "1px solid var(--blue-soft)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
        <Icon name="sparkles" size={16} strokeWidth={2} style={{ color: "var(--blue)" }} />
        <span style={{ fontSize: 13, fontWeight: 700, color: "var(--blue)" }}>Resumen IA del seguimiento</span>
        <span className="pill" style={{ fontSize: 9.5, padding: "2px 8px", background: ai ? "var(--green-soft)" : "var(--surface-3)", color: ai ? "var(--green-700)" : "var(--muted)" }}>{ai ? "IA local" : "IA pendiente"}</span>
      </div>
      {ai ? <Markdown text={summary} size={13} accent="var(--blue)" />
          : <p style={{ margin: 0, fontSize: 13, color: "var(--ink-2)", lineHeight: 1.6 }}>{summary}</p>}
    </div>
  );
}

function LeadProfileView({ cu, navigate }) {
  const { fmt } = window.KYO;
  const [lead, setLead] = useStateLe(null);
  const [loading, setLoading] = useStateLe(true);
  const [error, setError] = useStateLe(null);
  const [noteText, setNoteText] = useStateLe("");
  const [savingNote, setSavingNote] = useStateLe(false);
  const mode = localStorage.getItem("kyo_data_mode") || "demo";

  const refetch = useCbLe(async () => {
    try {
      const d = await fetch(`/api/leads/profile?cu=${encodeURIComponent(cu)}&mode=${encodeURIComponent(mode)}`).then(r => r.json());
      if (!d.ok) throw new Error(d.error || "Lead no encontrado.");
      setLead(d.lead);
      setError(null);
    } catch (e) { setError(e.message); }
    setLoading(false);
  }, [cu, mode]);
  useEffectLe(() => { setLoading(true); refetch(); }, [refetch]);

  const saveNote = async () => {
    if (!noteText.trim()) return;
    setSavingNote(true);
    try {
      const d = await fetch("/api/leads/note", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          cu, detalle: noteText.trim(),
          trader: (window.KYO.currentTraderName ? window.KYO.currentTraderName() : "") || window.KYO.user?.name || "",
        }),
      }).then(r => r.json());
      if (!d.ok) throw new Error(d.error);
      setNoteText("");
      await refetch();
    } catch (e) { console.warn("[KYO] lead note:", e.message); }
    setSavingNote(false);
  };

  if (loading) return <div style={{ padding: 40, textAlign: "center", color: "var(--muted)", fontSize: 13.5 }}>Cargando perfil del lead…</div>;
  if (error || !lead) {
    return (
      <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
        <button onClick={() => navigate("leads")} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13.5, fontWeight: 600, color: "var(--muted)", marginBottom: 16 }}>
          <Icon name="chevronL" size={15} strokeWidth={2.2} />Leads
        </button>
        <div className="card" style={{ padding: 40, textAlign: "center", color: "var(--muted)" }}>{error || "Lead no encontrado."}</div>
      </div>
    );
  }

  const clientInBook = (window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients || []).find(c => c.cu === lead.cu);
  const exportBase = `/api/leads/profile/export?cu=${encodeURIComponent(cu)}&mode=${encodeURIComponent(mode)}`;
  const events = lead.events || [];
  const eventIcon = { nota: "note", seguimiento: "check" };
  const eventTone = { nota: "var(--blue)", seguimiento: "var(--green-700)" };

  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <button onClick={() => navigate("leads")} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13.5, fontWeight: 600, color: "var(--muted)", marginBottom: 16 }}>
        <Icon name="chevronL" size={15} strokeWidth={2.2} />Leads
      </button>

      {/* Header */}
      <div className="card" style={{ padding: 24, marginBottom: 18 }}>
        <div style={{ display: "flex", alignItems: "flex-start", gap: 18, flexWrap: "wrap" }}>
          <Avatar name={lead.cliente} size={62} />
          <div style={{ flex: 1, minWidth: 240 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <h1 style={{ margin: 0, fontSize: 26, fontWeight: 800, letterSpacing: "-0.02em" }}>{lead.cliente}</h1>
              <LeadStatePill estado={lead.estado} manual={lead.estadoManual} />
              {lead.demo && <span className="pill" style={{ fontSize: 11, padding: "4px 10px", background: "var(--gold-soft)", color: "var(--gold-600)" }}>Datos demo</span>}
            </div>
            <div style={{ display: "flex", gap: 14, marginTop: 7, fontSize: 13, color: "var(--muted)", flexWrap: "wrap" }}>
              <span className="mono">{lead.cu}</span>
              {lead.segmento && <span>· {lead.segmento}{lead.subsegmento ? " / " + lead.subsegmento : ""}</span>}
              {lead.trader && <span>· Trader {lead.trader}</span>}
              <span>· Cliente desde {window.KYO.fmt.monthYear(String(lead.primeraOp).slice(0, 7))}</span>
            </div>
            <p style={{ margin: "12px 0 0", fontSize: 13.5, color: "var(--ink-2)", lineHeight: 1.5, maxWidth: 640 }}>
              <b>Acción sugerida:</b> {lead.accion}
            </p>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", gap: 8 }}>
              <a href={exportBase + "&fmt=csv"} download style={{ display: "flex", alignItems: "center", gap: 6, padding: "9px 14px", borderRadius: 10, fontSize: 12.5, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface)", border: "1px solid var(--line)" }}>
                <Icon name="download" size={14} strokeWidth={2} />CSV
              </a>
              <a href={exportBase + "&fmt=xlsx"} download style={{ display: "flex", alignItems: "center", gap: 6, padding: "9px 14px", borderRadius: 10, fontSize: 12.5, fontWeight: 700, color: "#fff", background: "var(--green)", boxShadow: "0 4px 12px rgba(5,190,80,.22)" }}>
                <Icon name="download" size={14} strokeWidth={2} />Excel
              </a>
            </div>
            {clientInBook && (
              <button onClick={() => navigate("clients", { cu: lead.cu })} style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 6, padding: "9px 14px", borderRadius: 10, fontSize: 12.5, fontWeight: 700, color: "var(--blue)", background: "var(--blue-tint)" }}>
                <Icon name="user" size={14} strokeWidth={2} />Perfil de cliente KYO
              </button>
            )}
          </div>
        </div>
        {/* KPI row */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 18, marginTop: 22, paddingTop: 20, borderTop: "1px solid var(--line)" }}>
          <Stat label="Monto 12M" value={fmt.usd(lead.monto12m)} sub={`total ${fmt.usd(lead.montoTotal)}`} color="var(--green-700)" />
          <Stat label="Operaciones" value={lead.totalOps} sub={`${lead.mesesActivos12m}/12 meses activos`} />
          <Stat label="Meses sin operar" value={lead.mesesSinOperar} color={lead.mesesSinOperar > 1 ? "var(--reject)" : "var(--ink)"} sub={`última ${window.KYO.fmt.date(lead.ultimaOp)}`} />
          <Stat label="Ticket promedio" value={fmt.usd(lead.ticketPromedio)} sub="por operación" />
          <Stat label="Productos" value={(lead.productos || []).length} sub={(lead.productos || []).slice(0, 2).join(", ") || "—"} />
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1.55fr 1fr", gap: 18 }}>
        {/* LEFT: actividad + timeline */}
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div className="card" style={{ padding: 22 }}>
            <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 14 }}>
              <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Actividad mensual (12M)</h3>
              <span style={{ fontSize: 11.5, color: "var(--muted)" }}>altura = monto USD del mes</span>
            </div>
            <LeadMonthlyBars monthly={lead.monthly} />
          </div>

          <div className="card" style={{ padding: 22 }}>
            <h3 style={{ margin: "0 0 4px", fontSize: 16, fontWeight: 700 }}>Timeline de seguimiento</h3>
            <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--muted)" }}>Todo lo que se ha hecho con este lead: notas, seguimientos y cambios de estado.</p>

            {/* Quick note */}
            <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
              <input value={noteText} onChange={e => setNoteText(e.target.value)} onKeyDown={e => { if (e.key === "Enter") saveNote(); }}
                placeholder="Agregar nota: qué pasó en el último contacto…"
                style={{ flex: 1, height: 38, padding: "0 12px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)" }} />
              <button onClick={saveNote} disabled={savingNote || !noteText.trim()} style={{ padding: "0 16px", borderRadius: 10, fontSize: 12.5, fontWeight: 700, color: "#fff", background: savingNote || !noteText.trim() ? "var(--muted-2)" : "var(--blue)" }}>
                {savingNote ? "Guardando…" : "Guardar nota"}
              </button>
            </div>

            {events.length === 0 ? (
              <div style={{ padding: "26px 14px", textAlign: "center", color: "var(--muted)", fontSize: 13, background: "var(--surface-2)", borderRadius: 11 }}>
                Sin actividad registrada aún. Guarda una nota o un seguimiento para empezar el historial.
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
                {events.map((e, i) => {
                  const tone = eventTone[e.tipo] || "var(--muted)";
                  return (
                    <div key={e.id} style={{ display: "flex", gap: 12, position: "relative", paddingBottom: i < events.length - 1 ? 16 : 0 }}>
                      {i < events.length - 1 && <span style={{ position: "absolute", left: 14, top: 30, bottom: 0, width: 2, background: "var(--line)" }} />}
                      <span style={{ width: 30, height: 30, borderRadius: 9, flexShrink: 0, display: "grid", placeItems: "center", color: tone, background: "color-mix(in srgb," + tone + " 12%, #fff)", position: "relative", zIndex: 1 }}>
                        <Icon name={eventIcon[e.tipo] || "clock"} size={15} strokeWidth={2} />
                      </span>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                          <span style={{ fontSize: 12.5, fontWeight: 700, textTransform: "capitalize" }}>{e.tipo}</span>
                          <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{(window.KYO.fmt.date(e.fecha) + " " + String(e.fecha || "").slice(11, 16)).trim()}</span>
                          {e.trader && <span style={{ fontSize: 11, color: "var(--muted)" }}>· {e.trader}</span>}
                          {e.estado && <LeadStatePill estado={e.estado} />}
                        </div>
                        {e.detalle && <div style={{ fontSize: 13, color: "var(--ink-2)", lineHeight: 1.5, marginTop: 3 }}>{e.detalle}</div>}
                        {e.proxima_accion && (
                          <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 3 }}>
                            Próxima acción: <b style={{ color: "var(--ink-2)" }}>{e.proxima_accion}</b>{e.fecha_accion ? ` · ${e.fecha_accion}` : ""}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* RIGHT: IA + seguimiento + mix */}
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <LeadAISummary lead={lead} />
          <div className="card" style={{ padding: 22 }}>
            <h3 style={{ margin: "0 0 12px", fontSize: 16, fontWeight: 700 }}>Seguimiento del trader</h3>
            <LeadTracker lead={lead} onSaved={refetch} />
          </div>
          <div className="card" style={{ padding: 22 }}>
            <h3 style={{ margin: "0 0 14px", fontSize: 16, fontWeight: 700 }}>Mix de productos</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 11 }}>
              {(lead.productMix || []).map(p => (
                <div key={p.producto}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 4 }}>
                    <span style={{ fontWeight: 600, color: "var(--ink-2)" }}>{p.producto}</span>
                    <span className="mono" style={{ color: "var(--muted)" }}>{p.pct}% · {fmt.usd(p.monto)}</span>
                  </div>
                  <div style={{ height: 7, borderRadius: 99, background: "var(--surface-3)", overflow: "hidden" }}>
                    <div style={{ width: p.pct + "%", height: "100%", borderRadius: 99, background: "var(--blue)" }} />
                  </div>
                </div>
              ))}
              {!(lead.productMix || []).length && <span style={{ fontSize: 12.5, color: "var(--muted)" }}>Sin operaciones registradas.</span>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ============ Página LEADS (nueva, central) ============
   Tab "Accionables": consolida TODO lo generado por los dos motores con su tag
   de origen (Market Pulse / TradeSense), filtrable por tag, urgencia, confianza
   y cliente. Tab "Cartera comercial": el tracking del Excel de SharePoint. */

function UnifiedLeadCard({ lead, navigate, onEstado }) {
  const tagStyle = {
    "Market Pulse": { color: "var(--blue)", bg: "var(--blue-soft)" },
    "TradeSense": { color: "var(--green-700)", bg: "var(--green-soft)" },
  };
  const urgStyle = { Alta: { color: "var(--reject)", bg: "var(--reject-soft)" }, Media: { color: "var(--negotiate)", bg: "var(--negotiate-soft)" }, Baja: { color: "var(--muted)", bg: "var(--surface-3)" } };
  const ts = tagStyle[lead.tag] || tagStyle["TradeSense"];
  const us = urgStyle[lead.urgencia] || urgStyle.Media;
  const estadoCol = { nuevo: "var(--blue)", visto: "var(--gold-600)", gestionado: "var(--green-700)" };
  return (
    <div className="card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 9, opacity: lead.estado === "gestionado" ? 0.75 : 1 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <Avatar name={lead.cliente} size={34} />
        <div style={{ flex: 1, minWidth: 0, lineHeight: 1.25 }}>
          <div style={{ fontSize: 14, fontWeight: 750, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{lead.cliente}</div>
          <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>
            {lead.cu} · {lead.producto || "—"} · {lead.moneda || "USD/PEN"}{lead.trader ? " · " + lead.trader : ""}
          </div>
        </div>
        <span className="pill" style={{ fontSize: 10.5, padding: "3px 9px", background: ts.bg, color: ts.color, flexShrink: 0 }}>{lead.tag}</span>
        <span className="pill" style={{ fontSize: 10.5, padding: "3px 9px", background: us.bg, color: us.color, flexShrink: 0 }}>{lead.urgencia}</span>
      </div>
      <div style={{ fontSize: 13, fontWeight: 600, color: "var(--ink)", lineHeight: 1.45 }}>{lead.insight}</div>
      {lead.explicacion && <div style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.5 }}>{lead.explicacion}</div>}
      {lead.accion && (
        <div style={{ display: "flex", gap: 8, padding: "9px 11px", borderRadius: 9, background: "var(--green-tint)", alignItems: "flex-start" }}>
          <Icon name="target" size={14} strokeWidth={2.2} style={{ color: "var(--green-700)", flexShrink: 0, marginTop: 1 }} />
          <span style={{ fontSize: 12, color: "var(--ink-2)", lineHeight: 1.45 }}>{lead.accion}</span>
        </div>
      )}
      <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 11, color: "var(--muted)", flexWrap: "wrap" }}>
        <span>Fuente: {lead.fuente}</span>
        <span>·</span>
        <span>Confianza {Math.round((lead.confianza || 0) * 100)}%</span>
        <span>·</span>
        <span style={{ color: estadoCol[lead.estado] || "var(--muted)", fontWeight: 700 }}>{lead.estado}</span>
        <span style={{ marginLeft: "auto", display: "flex", gap: 10 }}>
          <button onClick={() => navigate("clients", { cu: lead.cu })} style={{ fontWeight: 700, color: "var(--blue)" }}>Perfil</button>
          <button onClick={() => navigate("simulator", { cu: lead.cu })} style={{ fontWeight: 700, color: "var(--green-700)" }}>Cotizar</button>
          {lead.estado !== "gestionado" && <button onClick={() => onEstado(lead, "gestionado")} style={{ fontWeight: 700, color: "var(--green-700)" }}>✓ Gestionado</button>}
          <button onClick={() => onEstado(lead, "descartado")} title="Descartar" style={{ fontWeight: 700, color: "var(--muted)" }}>Descartar</button>
        </span>
      </div>
    </div>
  );
}

function LeadsAccionablesSection({ navigate }) {
  const [leads, setLeads] = useStateLe([]);
  const [counts, setCounts] = useStateLe({});
  const [loading, setLoading] = useStateLe(true);
  const [busy, setBusy] = useStateLe(false);
  const [error, setError] = useStateLe("");
  const [tagF, setTagF] = usePersistentState("uleads.tag", "all");
  const [urgF, setUrgF] = usePersistentState("uleads.urg", "all");
  const [confF, setConfF] = usePersistentState("uleads.conf", "0");
  const [q, setQ] = useStateLe("");
  const [version, setVersion] = useStateLe(0);

  const refetch = useCbLe(async () => {
    try {
      const d = await window.KYO.loadUnifiedLeads({});
      setLeads(window.KYO.getVisibleUnifiedLeads(d.leads));
      setCounts(d.counts || {});
    } catch (e) { setError(e.message || "No se pudieron leer los accionables."); }
    setLoading(false);
  }, []);
  useEffectLe(() => {
    refetch();
    const onUser = () => setVersion(v => v + 1);
    const onUpdate = () => refetch();
    window.addEventListener("kyo:user-updated", onUser);
    window.addEventListener("kyo:uleads-updated", onUpdate);
    return () => { window.removeEventListener("kyo:user-updated", onUser); window.removeEventListener("kyo:uleads-updated", onUpdate); };
  }, [version]);

  const generate = async () => {
    setBusy(true);
    setError("");
    try {
      const d = await window.KYO.generateUnifiedLeads();
      setLeads(window.KYO.getVisibleUnifiedLeads(d.leads));
      setCounts(d.counts || {});
    } catch (e) { setError(e.message || "No se pudieron generar accionables."); }
    setBusy(false);
  };

  const setEstado = async (lead, estado) => {
    setLeads(prev => estado === "descartado" ? prev.filter(x => x.id !== lead.id) : prev.map(x => x.id === lead.id ? { ...x, estado } : x));
    try { await window.KYO.updateUnifiedLead(lead.id, { estado }); } catch (e) { console.warn("[KYO] ulead update:", e.message); }
  };

  const rows = useMemoLe(() => leads.filter(l => {
    if (tagF !== "all" && l.tag !== tagF) return false;
    if (urgF !== "all" && l.urgencia !== urgF) return false;
    if (Number(confF) > 0 && (l.confianza || 0) * 100 < Number(confF)) return false;
    if (q && !((l.cliente || "") + (l.cu || "")).toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  }), [leads, tagF, urgF, confF, q]);

  const chip = (on) => ({ cursor: "pointer", padding: "6px 12px", fontSize: 12, fontWeight: 600, background: on ? "var(--ink)" : "var(--surface)", color: on ? "#fff" : "var(--ink-2)", border: "1px solid " + (on ? "var(--ink)" : "var(--line)") });

  return (
    <div>
      {error && <div style={{ padding: "11px 14px", borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13, marginBottom: 14 }}>{error}</div>}

      {/* Filtros: tag de origen, urgencia, confianza, cliente */}
      <div style={{ display: "flex", gap: 10, marginBottom: 14, flexWrap: "wrap", alignItems: "center" }}>
        <div style={{ display: "flex", gap: 7 }}>
          {["all", "Market Pulse", "TradeSense"].map(t => (
            <button key={t} onClick={() => setTagF(t)} className="pill" style={chip(tagF === t)}>{t === "all" ? "Todos los tags" : t}</button>
          ))}
        </div>
        <div style={{ display: "flex", gap: 7 }}>
          {["all", "Alta", "Media", "Baja"].map(u => (
            <button key={u} onClick={() => setUrgF(u)} className="pill" style={chip(urgF === u)}>{u === "all" ? "Toda urgencia" : u}</button>
          ))}
        </div>
        <select value={confF} onChange={e => setConfF(e.target.value)} style={{ height: 32, borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 600, padding: "0 10px", color: "var(--ink-2)" }}>
          <option value="0">Confianza: todas</option>
          <option value="60">≥ 60%</option>
          <option value="70">≥ 70%</option>
          <option value="80">≥ 80%</option>
        </select>
        <div style={{ display: "flex", alignItems: "center", gap: 9, background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, padding: "7px 13px", width: 220 }}>
          <Icon name="search" size={15} style={{ color: "var(--muted)" }} />
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Cliente o CU…" style={{ border: "none", outline: "none", fontSize: 13, width: "100%", background: "transparent" }} />
        </div>
        <button onClick={generate} disabled={busy} style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 7, padding: "9px 16px", borderRadius: 11, fontSize: 13, fontWeight: 700, color: "#fff", background: busy ? "var(--muted-2)" : "var(--green)" }}>
          {busy ? <span className="spin"><Icon name="refresh" size={14} /></span> : <Icon name="sparkles" size={14} strokeWidth={2.2} />}
          Actualizar accionables
        </button>
      </div>

      {loading && <div style={{ padding: 20, fontSize: 13, color: "var(--muted)" }}>Cargando accionables…</div>}
      {!loading && rows.length === 0 && (
        <div className="card" style={{ padding: "44px 30px", textAlign: "center" }}>
          <span style={{ width: 52, height: 52, borderRadius: 14, display: "inline-grid", placeItems: "center", background: "var(--gold-soft)", color: "var(--gold-600)", marginBottom: 14 }}>
            <Icon name="zap" size={26} strokeWidth={1.8} />
          </span>
          <h3 style={{ margin: "0 0 8px", fontSize: 18, fontWeight: 800 }}>Sin accionables con estos filtros</h3>
          <p style={{ margin: "0 auto", fontSize: 13.5, color: "var(--muted)", maxWidth: 520, lineHeight: 1.55 }}>
            Usa <b>Actualizar accionables</b> para indexar lo último de TradeSense, o genera
            <b> Clientes sugeridos</b> en MarketPulse (se indexan aquí automáticamente con su tag).
          </p>
        </div>
      )}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
        {rows.map(l => <UnifiedLeadCard key={l.id} lead={l} navigate={navigate} onEstado={setEstado} />)}
      </div>
    </div>
  );
}

function LeadsView({ navigate, initialTab }) {
  const [tab, setTab] = usePersistentState("leads.tab", "accionables");
  useEffectLe(() => { if (initialTab) setTab(initialTab); }, [initialTab]);
  const tabs = [
    { id: "accionables", label: "Accionables", icon: "zap" },
    { id: "cartera", label: "Cartera comercial", icon: "users" },
  ];
  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 18, flexWrap: "wrap", gap: 14 }}>
        <div>
          <div className="eyebrow">Leads</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Leads y accionables</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>
            Todo lo generado por Market Pulse y TradeSense, más el seguimiento de tu cartera comercial.
          </p>
        </div>
        {window.PortfolioSelector && <PortfolioSelector compact />}
      </div>
      <div style={{ display: "flex", gap: 8, marginBottom: 18, borderBottom: "1px solid var(--line)", paddingBottom: 0 }}>
        {tabs.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)} style={{
            display: "flex", alignItems: "center", gap: 7, padding: "10px 16px", fontSize: 13.5,
            fontWeight: tab === t.id ? 800 : 600, color: tab === t.id ? "var(--green-700)" : "var(--muted)",
            borderBottom: "2.5px solid " + (tab === t.id ? "var(--green)" : "transparent"), marginBottom: -1,
          }}>
            <Icon name={t.icon} size={15} strokeWidth={2} />{t.label}
          </button>
        ))}
      </div>
      {tab === "accionables" ? <LeadsAccionablesSection navigate={navigate} /> : <LeadsCarteraSection navigate={navigate} />}
    </div>
  );
}

function LeadsCarteraSection({ navigate }) {
  const { fmt } = window.KYO;
  const [data, setData] = useStateLe(null);
  const [loading, setLoading] = useStateLe(true);
  const [uploading, setUploading] = useStateLe(false);
  const [error, setError] = useStateLe(null);
  const [stateFilter, setStateFilter] = usePersistentState("leads.stateFilter", "all");
  const [q, setQ] = useStateLe("");
  const [segFilter, setSegFilter] = usePersistentState("leads.segFilter", "all");
  const [openCU, setOpenCU] = useStateLe(null);
  const fileRef = useRefLe(null);

  const refetch = useCbLe(async () => {
    try {
      const mode = localStorage.getItem("kyo_data_mode") || "demo";
      const resp = await fetch("/api/leads?mode=" + encodeURIComponent(mode));
      const d = await resp.json();
      if (d.ok) setData(d);
    } catch (e) { console.warn("[KYO] leads fetch:", e.message); }
    setLoading(false);
  }, []);
  useEffectLe(() => { refetch(); }, []);

  const handleUpload = async (file) => {
    if (!file) return;
    setUploading(true); setError(null);
    try {
      const b64 = await new Promise((res, rej) => {
        const reader = new FileReader();
        reader.onerror = () => rej(new Error("No se pudo leer el archivo."));
        reader.onload = () => { const v = String(reader.result || ""); res(v.includes(",") ? v.split(",")[1] : v); };
        reader.readAsDataURL(file);
      });
      const resp = await fetch("/api/leads/upload", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, contentBase64: b64 }),
      });
      const d = await resp.json();
      if (!d.ok) throw new Error(d.error || "No se pudo procesar el archivo.");
      await refetch();
    } catch (e) { setError(e.message); }
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
  };

  // Respect the active portfolio: traders see their own book unless "all".
  const allLeads = (data && data.leads) || [];
  const myTrader = (window.KYO.currentTraderName ? window.KYO.currentTraderName() : "").toLowerCase();
  const portfolioLeads = useMemoLe(() => (
    myTrader ? allLeads.filter(l => String(l.trader || "").toLowerCase() === myTrader) : allLeads
  ), [allLeads, myTrader]);

  const segments = useMemoLe(() => [...new Set(portfolioLeads.map(l => l.segmento).filter(Boolean))].sort(), [portfolioLeads]);
  const counts = useMemoLe(() => {
    const c = {};
    portfolioLeads.forEach(l => { c[l.estado] = (c[l.estado] || 0) + 1; });
    return c;
  }, [portfolioLeads]);

  const rows = useMemoLe(() => portfolioLeads.filter(l => {
    if (stateFilter !== "all" && l.estado !== stateFilter) return false;
    if (segFilter !== "all" && l.segmento !== segFilter) return false;
    if (q && !(l.cliente + l.cu + (l.trader || "")).toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  }), [portfolioLeads, stateFilter, segFilter, q]);

  const churn = counts["Riesgo de churn"] || 0;
  const react = counts["Reactivar"] || 0;
  const activar = counts["Por activar"] || 0;
  const hasData = (data && data.totalOps > 0) && allLeads.length > 0;
  const stateCards = ["Activo", "Por activar", "Reactivar", "Riesgo de churn", "Perdido"];

  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv" style={{ display: "none" }} onChange={e => handleUpload(e.target.files && e.target.files[0])} />

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16, flexWrap: "wrap", gap: 12 }}>
        <p style={{ margin: 0, fontSize: 13.5, color: "var(--muted)", display: "flex", alignItems: "center", gap: 8 }}>
          Frecuencia de operación, estados de activación y seguimiento del trader.
          {data && data.demo && <span className="pill" style={{ fontSize: 11, padding: "3px 9px", background: "var(--gold-soft)", color: "var(--gold-600)" }}>Datos demo</span>}
          {data && data.totalOps > 0 && !data.demo && <span>· {data.totalOps.toLocaleString()} operaciones cargadas</span>}
        </p>
        <div style={{ display: "flex", gap: 10 }}>
          {hasData && (
            <a href="/api/leads/export" download style={{ display: "flex", alignItems: "center", gap: 7, padding: "9px 14px", borderRadius: 11, fontSize: 12.5, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface)", border: "1px solid var(--line)" }}>
              <Icon name="download" size={14} strokeWidth={2} />Exportar tracking
            </a>
          )}
          <button onClick={() => fileRef.current && fileRef.current.click()} disabled={uploading} style={{ display: "flex", alignItems: "center", gap: 7, padding: "9px 14px", borderRadius: 11, fontSize: 12.5, fontWeight: 700, color: "#fff", background: uploading ? "var(--muted-2)" : "var(--green)" }}>
            <Icon name="upload" size={14} strokeWidth={2.2} />{uploading ? "Procesando…" : "Subir Excel de leads"}
          </button>
        </div>
      </div>

      {error && (
        <div style={{ padding: "11px 14px", borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 13, marginBottom: 14 }}>{error}</div>
      )}

      {!hasData && !loading && (
        <div className="card" style={{ padding: "52px 30px", textAlign: "center" }}>
          <span style={{ width: 52, height: 52, borderRadius: 14, display: "inline-grid", placeItems: "center", background: "var(--green-tint)", color: "var(--green-700)", marginBottom: 14 }}>
            <Icon name="zap" size={26} strokeWidth={1.8} />
          </span>
          <h3 style={{ margin: "0 0 8px", fontSize: 18, fontWeight: 800 }}>Carga tu Excel de leads de SharePoint</h3>
          <p style={{ margin: "0 auto 18px", fontSize: 13.5, color: "var(--muted)", maxWidth: 540, lineHeight: 1.55 }}>
            KYO espera las columnas <span className="mono" style={{ fontSize: 12 }}>FECLABORAL, CODUNICO, NOMCCLIE, MONEDA, PRODUCTO, TIPO_OP, MONTO USD, TRADER, Level, Level 2, ROF</span>.
            Con eso construye la frecuencia mensual de cada cliente y sugiere a quién activar, reactivar o proteger de churn.
          </p>
          <button onClick={() => fileRef.current && fileRef.current.click()} style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "11px 20px", borderRadius: 11, fontSize: 13.5, fontWeight: 700, color: "#fff", background: "var(--green)" }}>
            <Icon name="upload" size={16} strokeWidth={2.2} />Seleccionar archivo
          </button>
        </div>
      )}

      {hasData && (
        <>
          {/* Priority banner */}
          {(churn > 0 || react > 0 || activar > 0) && (
            <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 16px", borderRadius: 12, background: "color-mix(in srgb, var(--negotiate) 8%, #fff)", border: "1px solid color-mix(in srgb, var(--negotiate) 25%, #fff)", marginBottom: 18, fontSize: 13.5 }}>
              <Icon name="alert" size={17} strokeWidth={2} style={{ color: "var(--negotiate)", flexShrink: 0 }} />
              <span style={{ color: "var(--ink-2)" }}>
                {churn > 0 && <b style={{ color: "var(--negotiate)" }}>{churn} en riesgo de churn</b>}
                {churn > 0 && (react > 0 || activar > 0) && " · "}
                {react > 0 && <b style={{ color: "var(--gold-600)" }}>{react} por reactivar</b>}
                {react > 0 && activar > 0 && " · "}
                {activar > 0 && <b style={{ color: "var(--blue)" }}>{activar} por activar</b>}
                <span style={{ color: "var(--muted)" }}> — revisa el plan de acción de cada uno abajo.</span>
              </span>
            </div>
          )}

          {/* State counter cards (clickable filters) */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 12, marginBottom: 18 }}>
            {stateCards.map(s => {
              const st = LEAD_STATE_STYLE[s];
              const on = stateFilter === s;
              return (
                <button key={s} onClick={() => setStateFilter(on ? "all" : s)} className="card" style={{
                  padding: "14px 16px", textAlign: "left", cursor: "pointer",
                  border: on ? "1.5px solid " + st.color : "1px solid var(--line)",
                  boxShadow: on ? "var(--sh-2)" : "var(--sh-1)",
                }}>
                  <div className="mono" style={{ fontSize: 24, fontWeight: 800, color: st.color, lineHeight: 1 }}>{counts[s] || 0}</div>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: "var(--muted)", marginTop: 6 }}>{s}</div>
                </button>
              );
            })}
          </div>

          {/* Search + segment filter */}
          <div style={{ display: "flex", gap: 10, marginBottom: 14, flexWrap: "wrap", alignItems: "center" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 9, background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, padding: "8px 13px", width: 260 }}>
              <Icon name="search" size={15} style={{ color: "var(--muted)" }} />
              <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar cliente o CU…" style={{ border: "none", outline: "none", fontSize: 13, width: "100%", background: "transparent" }} />
            </div>
            {segments.length > 0 && (
              <div style={{ display: "flex", gap: 7, flexWrap: "wrap" }}>
                <button onClick={() => setSegFilter("all")} className="pill" style={{ cursor: "pointer", padding: "6px 12px", fontSize: 12, fontWeight: 600, background: segFilter === "all" ? "var(--ink)" : "var(--surface)", color: segFilter === "all" ? "#fff" : "var(--ink-2)", border: "1px solid " + (segFilter === "all" ? "var(--ink)" : "var(--line)") }}>Todos</button>
                {segments.map(s => (
                  <button key={s} onClick={() => setSegFilter(segFilter === s ? "all" : s)} className="pill" style={{ cursor: "pointer", padding: "6px 12px", fontSize: 12, fontWeight: 600, background: segFilter === s ? "var(--ink)" : "var(--surface)", color: segFilter === s ? "#fff" : "var(--ink-2)", border: "1px solid " + (segFilter === s ? "var(--ink)" : "var(--line)") }}>{s}</button>
                ))}
              </div>
            )}
            <span style={{ marginLeft: "auto", fontSize: 12.5, color: "var(--muted)" }}>{rows.length} {rows.length === 1 ? "cliente" : "clientes"}</span>
          </div>

          {/* Leads table */}
          <div className="card" style={{ overflow: "hidden" }}>
            <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1.6fr 1fr 1.2fr 158px", padding: "12px 20px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)", gap: 10 }}>
              {["Cliente", "Monto 12M", "Actividad mensual (12M)", "Última op.", "Estado", ""].map((h, i) => (
                <span key={i} className="eyebrow" style={{ fontSize: 10.5 }}>{h}</span>
              ))}
            </div>
            {rows.length === 0 && (
              <div style={{ padding: "34px 20px", textAlign: "center", color: "var(--muted)", fontSize: 13.5 }}>Sin clientes para este filtro.</div>
            )}
            {rows.map((l, i) => (
              <React.Fragment key={l.cu}>
                <div role="button" tabIndex={0} onClick={() => setOpenCU(openCU === l.cu ? null : l.cu)}
                  onKeyDown={e => { if (e.key === "Enter") setOpenCU(openCU === l.cu ? null : l.cu); }}
                  style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1.6fr 1fr 1.2fr 158px", alignItems: "center", gap: 10, padding: "13px 20px", cursor: "pointer", borderBottom: i < rows.length - 1 || openCU === l.cu ? "1px solid var(--line-2)" : "none", transition: "background .12s" }}
                  onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                  <div style={{ display: "flex", alignItems: "center", gap: 11, minWidth: 0 }}>
                    <Avatar name={l.cliente} size={34} />
                    <div style={{ lineHeight: 1.3, minWidth: 0 }}>
                      <div style={{ fontSize: 13.5, fontWeight: 700, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{l.cliente}</div>
                      <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>
                        {l.cu}{l.segmento ? " · " + l.segmento : ""}{l.trader ? " · " + l.trader : ""}
                      </div>
                    </div>
                  </div>
                  <span className="mono" style={{ fontSize: 13, fontWeight: 700 }}>{fmt.usd(l.monto12m)}</span>
                  <MonthlyDots monthly={l.monthly} estado={l.estado} />
                  <div style={{ lineHeight: 1.3 }}>
                    <div className="mono" style={{ fontSize: 12 }}>{window.KYO.fmt.date(l.ultimaOp)}</div>
                    {l.mesesSinOperar > 1 && <div style={{ fontSize: 10.5, color: "var(--reject)", fontWeight: 700 }}>{l.mesesSinOperar} meses sin operar</div>}
                  </div>
                  <LeadStatePill estado={l.estado} manual={l.estadoManual} />
                  <div style={{ display: "flex", alignItems: "center", gap: 10, justifyContent: "flex-end" }}>
                    <button onClick={e => { e.stopPropagation(); navigate("leads", { cu: l.cu }); }}
                      style={{ fontSize: 12, fontWeight: 700, color: "var(--blue)", display: "flex", alignItems: "center", gap: 4 }}>
                      <Icon name="user" size={12} strokeWidth={2.2} />Perfil
                    </button>
                    <button onClick={e => { e.stopPropagation(); setOpenCU(openCU === l.cu ? null : l.cu); }}
                      style={{ fontSize: 12, fontWeight: 700, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 4 }}>
                      Seguimiento <Icon name={openCU === l.cu ? "chevronD" : "chevronR"} size={12} strokeWidth={2.2} />
                    </button>
                  </div>
                </div>
                {openCU === l.cu && (
                  <div style={{ padding: "4px 20px 16px", borderBottom: i < rows.length - 1 ? "1px solid var(--line-2)" : "none" }}>
                    <LeadTracker lead={l} onSaved={refetch} />
                  </div>
                )}
              </React.Fragment>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

Object.assign(window, { LeadsView, LeadProfileView, LeadsAccionablesSection, LeadsCarteraSection, UnifiedLeadCard });
