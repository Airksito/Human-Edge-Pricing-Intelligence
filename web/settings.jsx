// settings.jsx — Configuración: Seguimiento de negociaciones + Modelo IA
const { useState: useStateSt, useEffect: useEffectSt, useCallback: useCbSt } = React;

/* ---- Toggle reutilizable ---- */
function SettingsToggle({ label, desc, defaultOn }) {
  const [on, setOn] = useStateSt(defaultOn);
  return (
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "14px 0" }}>
      <div style={{ flex: 1 }}>
        <div style={{ fontSize: 14, fontWeight: 600 }}>{label}</div>
        {desc && <div style={{ fontSize: 12.5, color: "var(--muted)", marginTop: 2 }}>{desc}</div>}
      </div>
      <button onClick={() => setOn(!on)} style={{
        width: 44, height: 26, borderRadius: 99, padding: 3,
        background: on ? "var(--green)" : "var(--surface-3)",
        border: "1px solid " + (on ? "var(--green)" : "var(--line)"), transition: "all .2s", flexShrink: 0,
      }}>
        <div style={{ width: 18, height: 18, borderRadius: 99, background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,.12)", transition: "transform .2s", transform: on ? "translateX(18px)" : "translateX(0)" }} />
      </button>
    </div>
  );
}

/* ---- Slider reutilizable ---- */
function SettingsSlider({ label, desc, min, max, step, defaultVal, unit }) {
  const [val, setVal] = useStateSt(defaultVal);
  const pct = ((val - min) / (max - min)) * 100;
  return (
    <div style={{ padding: "14px 0" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 8 }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 600 }}>{label}</div>
          {desc && <div style={{ fontSize: 12.5, color: "var(--muted)", marginTop: 2 }}>{desc}</div>}
        </div>
        <span className="mono" style={{ fontSize: 15, fontWeight: 700 }}>{val}{unit}</span>
      </div>
      <div style={{ position: "relative", height: 6 }}>
        <div style={{ height: 6, borderRadius: 99, background: "var(--surface-3)" }}>
          <div style={{ width: pct + "%", height: "100%", borderRadius: 99, background: "var(--green)", transition: "width .15s" }} />
        </div>
        <input type="range" min={min} max={max} step={step} value={val} onChange={e => setVal(Number(e.target.value))}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0, cursor: "pointer" }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 4, fontSize: 10.5, color: "var(--muted-2)" }}>
        <span>{min}{unit}</span><span>{max}{unit}</span>
      </div>
    </div>
  );
}

/* ---- IA local ---- */
const LOCAL_AI_PHASE_LABEL = {
  "downloading-ollama": "Descargando Ollama…",
  "installing-ollama": "Instalando Ollama…",
  "pulling-model": "Descargando modelo (puede tardar varios minutos)…",
};

function LocalAIStatusCard() {
  const [state, setState] = useStateSt(window.KYO.localAiState || {});
  const [error, setError] = useStateSt("");
  const [justTriggered, setJustTriggered] = useStateSt(false);

  const load = async () => {
    try { const next = await window.KYO.loadLocalAiStatus(); setState(next); return next; }
    catch (e) { setError(e.message || "No se pudo leer la IA local."); }
  };

  const ready = !!state.ready;
  const phase = (state.bootstrapPhase && state.bootstrapPhase.phase) || "idle";
  const phaseDetail = (state.bootstrapPhase && state.bootstrapPhase.detail) || "";
  const phaseLabel = LOCAL_AI_PHASE_LABEL[phase];
  const inProgress = !!phaseLabel || justTriggered;

  useEffectSt(() => {
    const onUpdate = (e) => setState(e.detail || window.KYO.localAiState || {});
    window.addEventListener("kyo:local-ai-updated", onUpdate);
    load();
    return () => window.removeEventListener("kyo:local-ai-updated", onUpdate);
  }, []);

  // Sondeo en vivo mientras la IA no esté lista (refleja la auto-instalación
  // que corre en segundo plano en el primer arranque).
  useEffectSt(() => {
    if (ready) return;
    const id = setInterval(load, 3000);
    return () => clearInterval(id);
  }, [ready]);

  useEffectSt(() => { if (phaseLabel) setJustTriggered(false); }, [phaseLabel]);

  const trigger = () => {
    setError(""); setJustTriggered(true);
    // Dispara la preparación (instala Ollama si falta + baja el modelo). El
    // progreso se ve por el sondeo de fase; no bloqueamos la UI.
    window.KYO.bootstrapLocalAi().then(setState).catch(e => { setError(e.message || "No se pudo preparar la IA local."); load(); });
  };

  return (
    <div className="card" style={{ padding: 22 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
        <div>
          <h3 style={{ margin: "0 0 4px", fontSize: 16, fontWeight: 700 }}>IA local (Ollama)</h3>
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)" }}>
            Se instala y configura sola en el primer arranque (con internet). Potencia TradeSense y las Notas IA.
          </p>
        </div>
        <span className="pill" style={{ background: ready ? "var(--green-soft)" : inProgress ? "var(--blue-tint)" : "var(--gold-soft)", color: ready ? "var(--green-700)" : inProgress ? "var(--blue)" : "var(--gold-600)" }}>
          <Icon name={ready ? "check" : "alert"} size={13} strokeWidth={2.2} />{ready ? "Activo" : inProgress ? "Instalando…" : "Pendiente"}
        </span>
      </div>

      {inProgress && (
        <div style={{ marginTop: 14, padding: "11px 14px", borderRadius: 10, background: "var(--blue-tint)", border: "1px solid var(--blue-soft)", display: "flex", alignItems: "center", gap: 10 }}>
          <span className="spin"><Icon name="refresh" size={15} style={{ color: "var(--blue)" }} /></span>
          <div style={{ fontSize: 12.5, color: "var(--blue)", fontWeight: 600 }}>
            {phaseLabel || "Preparando IA local…"}
            {phaseDetail && phaseDetail !== phaseLabel && <span style={{ display: "block", fontWeight: 400, color: "var(--muted)" }}>{phaseDetail}</span>}
          </div>
        </div>
      )}
      {phase === "error" && phaseDetail && !inProgress && (
        <div style={{ marginTop: 12, fontSize: 12.5, color: "var(--reject)" }}>{phaseDetail}</div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10, marginTop: 16 }}>
        {[
          ["Modelo", state.model || "qwen3.5:4b"],
          ["Servidor", state.serverReachable ? "Conectado" : "No conectado"],
          ["Modelo local", state.modelInstalled ? "Descargado" : "Pendiente"],
        ].map(([label, value]) => (
          <div key={label} style={{ padding: 12, border: "1px solid var(--line)", borderRadius: 10, background: "var(--surface-2)" }}>
            <div style={{ fontSize: 11.5, color: "var(--muted)", marginBottom: 4 }}>{label}</div>
            <div style={{ fontSize: 13.5, fontWeight: 750 }}>{value}</div>
          </div>
        ))}
      </div>

      {error && <div style={{ marginTop: 10, fontSize: 12.5, color: "var(--reject)" }}>{error}</div>}

      {!ready && (
        <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
          <button onClick={load} className="ai-link-btn">
            <Icon name="refresh" size={14} strokeWidth={2} />Verificar
          </button>
          <button onClick={trigger} className="ai-primary-btn" disabled={inProgress} style={{ opacity: inProgress ? .72 : 1 }}>
            {inProgress ? <span className="spin"><Icon name="refresh" size={14} /></span> : <Icon name="download" size={14} strokeWidth={2} />}
            {inProgress ? "Preparando…" : "Activar IA local ahora"}
          </button>
        </div>
      )}
    </div>
  );
}

/* ==== SEGUIMIENTO DE NEGOCIACIONES ==== */
/* Muestra todas las cotizaciones en estado Pendiente o Negociada.
   El trader puede cerrar cada una como Aceptada o Rechazada desde aquí,
   sin tener que ir a la página de Cotizaciones. */
function NegociacionesActivas({ navigate }) {
  const { fmt } = window.KYO;
  const [quotes, setQuotes] = useStateSt([]);
  const [loading, setLoading] = useStateSt(true);
  const [closing, setClosing] = useStateSt({});

  const refetch = useCbSt(async () => {
    setLoading(true);
    try {
      const d = await fetch("/api/quotes").then(r => r.json());
      if (d.ok && Array.isArray(d.quotes)) {
        const open = d.quotes
          .filter(q => ["Pendiente", "Negociada", "En negociación"].includes(q.estado))
          .map(window.mapDbQuote)
          .sort((a, b) => (b.fecha || "").localeCompare(a.fecha || ""));
        setQuotes(open);
        // Expone el count para el badge del sidebar.
        window.KYO.pendingNegCount = open.length;
        window.dispatchEvent(new CustomEvent("kyo:pending-neg-updated", { detail: open.length }));
      }
    } catch (e) { console.warn("[HE] seguimiento:", e.message); }
    setLoading(false);
  }, []);

  useEffectSt(() => { refetch(); }, []);

  const closeQuote = async (q, newStatus) => {
    setClosing(prev => ({ ...prev, [q.id]: true }));
    try {
      await fetch("/api/quotes/update", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: q.id, changes: { estado: newStatus } }),
      });
      await refetch();
    } catch (e) { console.warn("[HE] close quote:", e.message); }
    setClosing(prev => ({ ...prev, [q.id]: false }));
  };

  const STATUS_COL = {
    Pendiente: "var(--negotiate)", Negociada: "#6B5BD2", "En negociación": "#6B5BD2",
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 2 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Negociaciones activas</h3>
          <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--muted)" }}>
            Cotizaciones pendientes de cierre. Registra el resultado para mantener el modelo actualizado.
          </p>
        </div>
        <button onClick={refetch} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", background: "var(--green-soft)", borderRadius: 9, padding: "8px 12px" }}>
          <Icon name="refresh" size={14} strokeWidth={2} />Actualizar
        </button>
      </div>

      {loading ? (
        <div className="card" style={{ padding: "36px 20px", textAlign: "center", color: "var(--muted)" }}>
          <div className="spin" style={{ width: 22, height: 22, margin: "0 auto 12px", borderRadius: "50%", border: "3px solid var(--line)", borderTopColor: "var(--green)" }} />
          <style>{`.spin{animation:spin .8s linear infinite}@keyframes spin{from{transform:rotate(0)}to{transform:rotate(360deg)}}`}</style>
          <div style={{ fontSize: 13 }}>Cargando negociaciones…</div>
        </div>
      ) : quotes.length === 0 ? (
        <div className="card" style={{ padding: "48px 24px", textAlign: "center" }}>
          <div style={{ width: 56, height: 56, borderRadius: 16, background: "var(--green-soft)", display: "grid", placeItems: "center", margin: "0 auto 16px" }}>
            <Icon name="check" size={28} strokeWidth={2} style={{ color: "var(--green-700)" }} />
          </div>
          <div style={{ fontSize: 16, fontWeight: 700, marginBottom: 6 }}>Sin negociaciones pendientes</div>
          <div style={{ fontSize: 13.5, color: "var(--muted)", maxWidth: 360, margin: "0 auto" }}>
            Las cotizaciones en estado <b>Pendiente</b> o <b>Negociada</b> aparecerán aquí para que las cierres.
          </div>
          <button onClick={() => navigate("quotes")} style={{ marginTop: 18, display: "inline-flex", alignItems: "center", gap: 7, padding: "10px 18px", borderRadius: 11, fontSize: 13.5, fontWeight: 700, color: "#fff", background: "var(--green)" }}>
            <Icon name="doc" size={15} strokeWidth={2} />Ir a Cotizaciones
          </button>
        </div>
      ) : quotes.map(q => {
        const isClosing = !!closing[q.id];
        const stCol = STATUS_COL[q.status] || "var(--muted)";
        return (
          <div key={q.id} className="card" style={{ padding: "18px 20px" }}>
            <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
              <Avatar name={q.clientName} size={42} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 5 }}>
                  <span style={{ fontSize: 15, fontWeight: 750 }}>{q.clientName}</span>
                  <span className="mono" style={{ fontSize: 11, color: "var(--muted-2)" }}>{q.cu}</span>
                  <span className="pill" style={{ marginLeft: "auto", fontSize: 10.5, padding: "2px 9px", background: "color-mix(in srgb," + stCol + " 12%, #fff)", color: stCol }}>
                    {q.status}
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 12.5, color: "var(--muted)", flexWrap: "wrap" }}>
                  <span style={{ fontWeight: 600 }}>{q.product}</span>
                  <span>·</span>
                  <span>{q.tipo}</span>
                  {q.spreadQuoted != null && (
                    <><span>·</span><span className="mono" style={{ fontWeight: 700, color: "var(--ink-2)" }}>{q.spreadQuoted} bps</span></>
                  )}
                  {q.tc != null && (
                    <><span>·</span><span className="mono" style={{ fontWeight: 700, color: "var(--blue)" }}>TC {fmt.tc(q.tc)}</span></>
                  )}
                  {q.volumeUSD > 0 && (
                    <><span>·</span><span className="mono">{fmt.usd(q.volumeUSD)}</span></>
                  )}
                  <><span>·</span><span className="mono" style={{ color: "var(--muted-2)" }}>{fmt.date(q.date)}</span></>
                </div>
                {q.notes && (
                  <div style={{ marginTop: 6, fontSize: 12, color: "var(--muted)", fontStyle: "italic", lineHeight: 1.4 }}>{q.notes}</div>
                )}
              </div>
              <button onClick={() => navigate && navigate("clients", { cu: q.cu })} title="Ver perfil del cliente"
                style={{ flexShrink: 0, width: 34, height: 34, borderRadius: 9, display: "grid", placeItems: "center", background: "var(--surface-2)", border: "1px solid var(--line)", color: "var(--muted)" }}>
                <Icon name="user" size={15} strokeWidth={1.8} />
              </button>
            </div>

            <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
              <button onClick={() => closeQuote(q, "Aceptada")} disabled={isClosing} style={{
                flex: 1, height: 38, borderRadius: 10, fontSize: 13.5, fontWeight: 700, color: "#fff",
                background: isClosing ? "var(--muted-2)" : "var(--accept)",
                display: "flex", alignItems: "center", justifyContent: "center", gap: 7,
                boxShadow: isClosing ? "none" : "0 3px 10px rgba(5,190,80,.22)",
              }}>
                <Icon name="check" size={15} strokeWidth={2.5} />Aceptada
              </button>
              <button onClick={() => closeQuote(q, "Rechazada")} disabled={isClosing} style={{
                flex: 1, height: 38, borderRadius: 10, fontSize: 13.5, fontWeight: 700, color: "#fff",
                background: isClosing ? "var(--muted-2)" : "var(--reject)",
                display: "flex", alignItems: "center", justifyContent: "center", gap: 7,
              }}>
                <Icon name="x" size={15} strokeWidth={2.5} />Rechazada
              </button>
              <button onClick={() => navigate && navigate("quotes")} style={{
                height: 38, padding: "0 14px", borderRadius: 10, fontSize: 13, fontWeight: 700,
                color: "var(--ink-2)", background: "var(--surface-2)", border: "1px solid var(--line)",
                display: "flex", alignItems: "center", gap: 6,
              }}>
                <Icon name="arrowR" size={14} strokeWidth={2} />Detalle
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* ==== SETTINGS VIEW ==== */
function SettingsView({ navigate, viewParams = {} }) {
  const [activeTab, setActiveTab] = useStateSt(viewParams.tab || "seguimiento");
  const tabs = [
    { id: "seguimiento", label: "Seguimiento", icon: "zap" },
    { id: "model", label: "Modelo IA", icon: "sparkles" },
  ];

  React.useEffect(() => setActiveTab(["seguimiento", "model"].includes(viewParams.tab) ? viewParams.tab : "seguimiento"), [viewParams.tab]);

  return (
    <div className="fade-up" style={{ maxWidth: 860, margin: "0 auto" }}>
      <div style={{ marginBottom: 22 }}>
        <div className="eyebrow">Configuración</div>
        <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Configuración</h1>
        <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Seguimiento de negociaciones y ajustes del modelo IA.</p>
      </div>

      <div style={{ display: "flex", gap: 4, marginBottom: 22, borderBottom: "1px solid var(--line)" }}>
        {tabs.map(tab => (
          <button key={tab.id} onClick={() => navigate("settings", { tab: tab.id })} style={{
            display: "flex", alignItems: "center", gap: 7, padding: "11px 16px", fontSize: 13.5, background: "none",
            fontWeight: activeTab === tab.id ? 700 : 500,
            color: activeTab === tab.id ? "var(--green-700)" : "var(--muted)",
            borderBottom: activeTab === tab.id ? "2px solid var(--green)" : "2px solid transparent",
            marginBottom: -1,
          }}>
            <Icon name={tab.icon} size={16} strokeWidth={activeTab === tab.id ? 2 : 1.7} />{tab.label}
          </button>
        ))}
      </div>

      {activeTab === "seguimiento" && (
        <div className="fade-up">
          <NegociacionesActivas navigate={navigate} />
        </div>
      )}

      {activeTab === "model" && (
        <div className="fade-up" style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <LocalAIStatusCard />
          <div className="card" style={{ padding: "6px 24px" }}>
            <h3 style={{ margin: "18px 0 4px", fontSize: 16, fontWeight: 700 }}>Umbrales de probabilidad</h3>
            <p style={{ margin: "0 0 4px", fontSize: 12.5, color: "var(--muted)" }}>Niveles mínimos para las decisiones del simulador.</p>
            <SettingsSlider label="Prob. mínima para 'Acepta'" desc="Por debajo → Negocia o Rechaza" min={40} max={85} step={1} defaultVal={66} unit="%" />
            <div style={{ height: 1, background: "var(--line)" }} />
            <SettingsSlider label="Prob. mínima para 'Negocia'" desc="Por debajo → Rechaza" min={20} max={55} step={1} defaultVal={40} unit="%" />
            <div style={{ height: 1, background: "var(--line)" }} />
            <SettingsSlider label="Riesgo relacional máximo" desc="Alertar cuando el riesgo supere este umbral" min={20} max={80} step={5} defaultVal={60} unit="/100" />
          </div>
          <div className="card" style={{ padding: "6px 24px" }}>
            <h3 style={{ margin: "18px 0 4px", fontSize: 16, fontWeight: 700 }}>Confianza del modelo</h3>
            <SettingsSlider label="Confianza mínima para recomendación" min={40} max={90} step={5} defaultVal={55} unit="%" />
            <div style={{ height: 1, background: "var(--line)" }} />
            <SettingsToggle label="Mostrar indicador de confianza" desc="Nivel de confianza en resultados del simulador" defaultOn={true} />
          </div>
        </div>
      )}
    </div>
  );
}

Object.assign(window, { SettingsView, NegociacionesActivas });
