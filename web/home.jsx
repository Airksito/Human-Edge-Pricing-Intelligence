// home.jsx — Dashboard: KPIs + Featured del día + MarketPulse + Accionables (Leads)
const { useMemo: useMemoH, useState: useStateH, useEffect: useEffectH } = React;

/* Señal individual de MarketPulse (también usada por el perfil de cliente). */
function MarketPulseSignalCard({ signal, navigate, compact }) {
  const sevLabel = { high: "Alta", medium: "Media", low: "Baja" }[signal.severity] || signal.severity || "Media";
  return (
    <div onClick={() => signal.cu && navigate("clients", { cu: signal.cu })} style={{
      display: "flex", gap: 12, padding: compact ? "11px 12px" : "13px 15px", borderRadius: 12,
      background: "var(--surface-2)", border: "1px solid var(--line)", cursor: signal.cu ? "pointer" : "default",
    }}>
      <span style={{ width: 32, height: 32, borderRadius: 9, flexShrink: 0, display: "grid", placeItems: "center", color: signal.tone || "var(--blue)", background: "color-mix(in srgb," + (signal.tone || "var(--blue)") + " 11%, #fff)" }}>
        <Icon name={signal.icon || "globe"} size={16} strokeWidth={2} />
      </span>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 3 }}>
          <div style={{ fontSize: 13, fontWeight: 750, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{signal.clientName || signal.pair}</div>
          <span className="pill" style={{ fontSize: 10.5, padding: "2px 7px", background: signal.severity === "high" ? "var(--reject-soft)" : "var(--surface-3)", color: signal.severity === "high" ? "var(--reject)" : "var(--muted)" }}>{sevLabel}</span>
        </div>
        <div style={{ fontSize: 12, color: "var(--ink-2)", lineHeight: 1.45 }}>{signal.summary}</div>
        {!compact && <div style={{ marginTop: 7, fontSize: 11.5, color: "var(--muted)", lineHeight: 1.4 }}>{signal.recommendedAction}</div>}
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 7, fontSize: 10.8, color: "var(--muted)" }}>
          <span className="mono">{signal.pair}</span><span>·</span><span>{signal.source}</span><span>·</span><span>{Math.round((signal.confidence || 0) * 100)}%</span>
        </div>
      </div>
    </div>
  );
}

/* ---- Aggregate stats bar ----
   Spread medio aceptado = "Spot promedio aceptado": solo operaciones Spot. */
function AggStats() {
  const { fmt } = window.KYO;
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const ops = window.KYO.getVisibleOperations ? window.KYO.getVisibleOperations() : (window.KYO.operations || []);
  const totalVol = clients.reduce((s, c) => s + c.stats.totalVolumeUSD, 0);
  const avgAcc = clients.length ? Math.round(clients.reduce((s, c) => s + c.stats.acceptanceRate, 0) / clients.length) : 0;
  const spotOps = ops.filter(o => o.producto === "Spot" && Number.isFinite(Number(o.spread)));
  const spotAvg = spotOps.length
    ? +(spotOps.reduce((s, o) => s + Number(o.spread), 0) / spotOps.length).toFixed(1)
    : (clients.length ? +(clients.reduce((s, c) => s + c.stats.avgAcceptedSpread, 0) / clients.length).toFixed(1) : 0);
  const totalTx = clients.reduce((s, c) => s + c.stats.totalTransactions, 0);
  return (
    <div className="card" style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 18, padding: "20px 24px" }}>
      <Stat label="Volumen total gestionado" value={fmt.usd(totalVol)} sub="acumulado histórico" />
      <Stat label="Tasa de aceptación media" value={avgAcc + "%"} color="var(--green-700)" sub="promedio de clientes" />
      <Stat label="Spot promedio aceptado" value={spotAvg + " bps"} sub={spotOps.length ? spotOps.length + " operaciones Spot" : "sin operaciones Spot"} />
      <Stat label="Transacciones totales" value={totalTx.toLocaleString()} sub={clients.length + " clientes activos"} />
    </div>
  );
}

/* ---- Featured — Clientes que cotizarán hoy (fila de 5) ---- */
function FeaturedClientCard({ row, navigate, compact }) {
  const { fmt } = window.KYO;
  const pct = Math.round((row.probability || 0) * 100);
  const probCol = pct >= 65 ? "var(--green-700)" : pct >= 40 ? "var(--gold-600)" : "var(--muted)";
  const dirCol = row.direction === "Venta" ? "var(--blue)" : "var(--green-700)";
  return (
    <button onClick={() => navigate("clients", { cu: row.cu })} className="card" style={{
      padding: compact ? "14px 14px 12px" : "16px 16px 14px", textAlign: "left", cursor: "pointer",
      display: "flex", flexDirection: "column", gap: 8, transition: "box-shadow .15s, transform .15s",
    }}
      onMouseEnter={e => { e.currentTarget.style.boxShadow = "var(--sh-2)"; e.currentTarget.style.transform = "translateY(-1px)"; }}
      onMouseLeave={e => { e.currentTarget.style.boxShadow = "var(--sh-1)"; e.currentTarget.style.transform = "none"; }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <span className="mono" style={{ fontSize: 22, fontWeight: 800, letterSpacing: "-0.02em", color: probCol }}>{pct}%</span>
        <span className="pill" style={{ fontSize: 10.5, padding: "2px 8px", background: "color-mix(in srgb," + dirCol + " 11%, #fff)", color: dirCol }}>{row.direction}</span>
      </div>
      <div style={{ lineHeight: 1.25 }}>
        <div style={{ fontSize: 13.5, fontWeight: 750, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{row.name || row.cu}</div>
        <div className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>{row.cu}</div>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--muted)" }}>
        <span>{row.opsHist} ops. hist.</span>
        <span className="mono" style={{ fontWeight: 700, color: "var(--ink-2)" }}>≈ {fmt.usd(row.amountUsd || 0)}</span>
      </div>
    </button>
  );
}

function FeaturedSection({ navigate }) {
  const [data, setData] = useStateH(null);
  const [error, setError] = useStateH("");
  const [version, setVersion] = useStateH(0);

  useEffectH(() => {
    let cancelled = false;
    window.KYO.loadFeatured("day")
      .then(d => { if (!cancelled) setData(d); })
      .catch(e => { if (!cancelled) setError(e.message || "Featured no disponible."); });
    const onUser = () => setVersion(v => v + 1);
    window.addEventListener("kyo:user-updated", onUser);
    return () => { cancelled = true; window.removeEventListener("kyo:user-updated", onUser); };
  }, []);

  const rows = useMemoH(() => window.KYO.getVisibleFeatured(data).slice(0, 5), [data, version]);

  return (
    <div style={{ marginTop: 20 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800, display: "flex", alignItems: "center", gap: 8 }}>
          <Icon name="sparkles" size={18} strokeWidth={2} style={{ color: "var(--gold-600)" }} />
          Featured — Clientes que cotizarán hoy
          {data && <span className="pill" style={{ background: "var(--gold-soft)", color: "var(--gold-600)", fontSize: 11, padding: "3px 9px" }}>{data.modelTrained ? "Modelo predictivo" : "Heurístico"}</span>}
        </h3>
        <button onClick={() => navigate("clients", { cu: "featured" })} style={{ fontSize: 12.5, fontWeight: 800, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 5 }}>
          Ver más <Icon name="arrowR" size={13} strokeWidth={2.2} />
        </button>
      </div>
      {error && <div style={{ padding: 12, borderRadius: 10, background: "var(--surface-2)", color: "var(--muted)", fontSize: 12.5 }}>{error}</div>}
      {!error && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 12 }}>
          {rows.length ? rows.map(r => <FeaturedClientCard key={r.cu} row={r} navigate={navigate} compact />)
            : <div style={{ gridColumn: "1/-1", padding: 16, borderRadius: 12, background: "var(--surface-2)", color: "var(--muted)", textAlign: "center", fontSize: 13 }}>
              {data ? "Sin clientes con probabilidad para hoy en la cartera activa." : "Calculando probabilidades de hoy…"}
            </div>}
        </div>
      )}
    </div>
  );
}

/* ---- MarketPulse compact summary (Home) ---- */
function MarketPulseHomePanel({ navigate }) {
  const [meta, setMeta] = useStateH(window.KYO.marketPulseMeta || {});
  const [loading, setLoading] = useStateH(false);
  const [error, setError] = useStateH("");

  const refresh = async () => {
    setLoading(true);
    setError("");
    try {
      await window.KYO.refreshMarketPulse({ useAI: true });
      setMeta(window.KYO.marketPulseMeta || {});
    } catch (e) {
      setError(e.message || "MarketPulse no disponible.");
    } finally {
      setLoading(false);
    }
  };

  useEffectH(() => {
    const onUpdate = () => setMeta(window.KYO.marketPulseMeta || {});
    window.addEventListener("kyo:marketpulse-updated", onUpdate);
    return () => window.removeEventListener("kyo:marketpulse-updated", onUpdate);
  }, []);

  const aiLabel = meta.aiMode === "ollama" ? "IA local" : meta.aiMode === "groq" ? "Groq" : "Reglas";

  // Top 3 high-severity signals for the compact view
  const topSignals = useMemoH(() =>
    (meta.insights || []).filter(s => s.severity === "high" || s.direction === "opportunity").slice(0, 3),
  [meta]);

  // Factor severity summary
  const factorSummary = useMemoH(() => {
    const factors = meta.factors || [];
    return factors.map(f => ({ id: f.id, label: f.label, severity: f.severity, direction: f.direction }));
  }, [meta]);

  const sevColor = { high: "var(--reject)", medium: "var(--gold-600)", low: "var(--green-700)" };
  const dirIcon = { opportunity: "trendUp", risk: "alert", neutral: "globe" };

  return (
    <div className="card" style={{ padding: 22, display: "flex", flexDirection: "column", height: "100%" }}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 12, marginBottom: 14 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 800, display: "flex", alignItems: "center", gap: 8 }}>
            <Icon name="globe" size={18} strokeWidth={1.9} style={{ color: "var(--blue)" }} />MarketPulse
            <span className="pill" style={{ background: "var(--blue-tint)", color: "var(--blue)", fontSize: 11, padding: "3px 9px" }}>{aiLabel}</span>
          </h3>
          {meta.generatedAt
            ? <p style={{ margin: "4px 0 0", fontSize: 11.5, color: "var(--muted-2)" }}>Actualizado {timeAgo(meta.generatedAt)} · {meta.headlineCount || 0} titulares</p>
            : <p style={{ margin: "4px 0 0", fontSize: 11.5, color: "var(--muted-2)" }}>Sin datos — pulsa Actualizar</p>}
        </div>
        <button onClick={refresh} style={{ fontSize: 12, fontWeight: 700, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 5, padding: "7px 10px", borderRadius: 8, background: "var(--green-soft)", flexShrink: 0 }}>
          {loading ? <span className="spin"><Icon name="refresh" size={13} /></span> : <Icon name="refresh" size={13} strokeWidth={2} />}Actualizar
        </button>
      </div>

      {error && <div style={{ padding: 11, borderRadius: 10, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12.5, marginBottom: 12 }}>{error}</div>}

      {/* Análisis macro */}
      {meta.macroAnalysis ? (
        <div style={{ padding: "11px 13px", borderRadius: 12, border: "1px solid var(--line)", background: "var(--surface)", marginBottom: 14, flex: 1 }}>
          <Markdown text={meta.macroAnalysis} size={12.5} accent="var(--blue)" />
        </div>
      ) : (
        <div style={{ padding: "20px 16px", borderRadius: 12, background: "var(--surface-2)", color: "var(--muted)", textAlign: "center", fontSize: 13, marginBottom: 14, flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
          Pulsa <b style={{ margin: "0 4px" }}>Actualizar</b> para generar el análisis del día.
        </div>
      )}

      {/* Factor severity pills */}
      {factorSummary.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 12 }}>
          {factorSummary.map(f => (
            <span key={f.id} style={{ display: "flex", alignItems: "center", gap: 4, padding: "3px 9px", borderRadius: 99, background: "var(--surface-2)", border: "1px solid var(--line)", fontSize: 11, fontWeight: 600, color: sevColor[f.severity] || "var(--muted)" }}>
              <Icon name={dirIcon[f.direction] || "globe"} size={11} strokeWidth={2} />
              {f.label}
            </span>
          ))}
        </div>
      )}

      <button onClick={() => navigate("marketpulse")} style={{ fontSize: 12.5, fontWeight: 800, color: "var(--blue)", display: "flex", alignItems: "center", gap: 5 }}>
        Abrir MarketPulse completo <Icon name="arrowR" size={13} strokeWidth={2.2} />
      </button>
    </div>
  );
}

/* ---- Top clients mini-table ---- */
function TopClients({ navigate }) {
  const { fmt } = window.KYO;
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const top = useMemoH(() => [...clients].sort((a, b) => b.stats.totalVolumeUSD - a.stats.totalVolumeUSD).slice(0, 6), [clients.length, window.KYO.currentPortfolioName?.(), window.KYO.currentEjecutivoName?.()]);
  return (
    <div className="card" style={{ padding: 22 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Clientes principales</h3>
        <button onClick={() => navigate("clients")} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 4 }}>Ver todos <Icon name="arrowR" size={13} strokeWidth={2.2} /></button>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {top.map(c => (
          <button key={c.cu} onClick={() => navigate("clients", { cu: c.cu })} style={{
            display: "grid", gridTemplateColumns: "1.8fr 1fr 0.9fr 20px", alignItems: "center", width: "100%", textAlign: "left",
            padding: "10px 8px", borderRadius: 10, transition: "background .12s" }}
            onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <Avatar name={c.name} size={32} />
              <div style={{ lineHeight: 1.25 }}>
                <div style={{ fontSize: 13.5, fontWeight: 700 }}>{c.name}</div>
                <div className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{c.cu}</div>
              </div>
            </div>
            <span className="mono" style={{ fontSize: 12.5, fontWeight: 600, textAlign: "right" }}>{fmt.usd(c.stats.totalVolumeUSD)}</span>
            <span className="mono" style={{ fontSize: 12.5, textAlign: "right" }}>{c.stats.avgAcceptedSpread} bps</span>
            <Icon name="chevronR" size={14} style={{ color: "var(--muted-2)" }} />
          </button>
        ))}
      </div>
    </div>
  );
}

/* ---- Quick actions column (right of MarketPulse, stacked) ---- */
function QuickActionsColumn({ navigate }) {
  const actions = [
    { icon: "sliders", label: "Cotizador", desc: "Rangos de spread y TC según el perfil del cliente", view: "simulator", color: "var(--green)" },
    { icon: "chat", label: "Escenario IA", desc: "Simula estrategias en lenguaje natural con KYO", view: "chat", color: "var(--blue)" },
    { icon: "users", label: "Explorar clientes", desc: "Actividad mensual, spreads y clientes en riesgo", view: "clients", color: "var(--gold-600)" },
  ];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, height: "100%" }}>
      {actions.map((a, i) => (
        <button key={i} onClick={() => navigate(a.view)} className="card" style={{ flex: 1, padding: "18px 16px", textAlign: "left", cursor: "pointer", transition: "box-shadow .15s, transform .15s", display: "flex", alignItems: "center", gap: 14 }}
          onMouseEnter={e => { e.currentTarget.style.boxShadow = "var(--sh-2)"; e.currentTarget.style.transform = "translateX(2px)"; }}
          onMouseLeave={e => { e.currentTarget.style.boxShadow = "var(--sh-1)"; e.currentTarget.style.transform = "none"; }}>
          <span style={{ width: 42, height: 42, borderRadius: 12, flexShrink: 0, display: "grid", placeItems: "center", background: "color-mix(in srgb," + a.color + " 12%, #fff)", color: a.color }}>
            <Icon name={a.icon} size={20} strokeWidth={1.8} />
          </span>
          <div>
            <div style={{ fontSize: 14.5, fontWeight: 700, marginBottom: 3 }}>{a.label}</div>
            <div style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.4 }}>{a.desc}</div>
          </div>
          <Icon name="arrowR" size={14} strokeWidth={2} style={{ color: "var(--muted-2)", marginLeft: "auto", flexShrink: 0 }} />
        </button>
      ))}
    </div>
  );
}

/* ==== HOME VIEW ==== */
function HomeView({ navigate }) {
  const firstName = (window.KYO.user?.name || "").trim().split(/\s+/)[0] || "bienvenido";
  const cartera = window.KYO.currentPortfolioName?.() === "__all__" ? "Todas las carteras" : (window.KYO.currentPortfolioName?.() || "Sin cartera");
  const ejecutivo = window.KYO.currentEjecutivoName?.();

  return (
    <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 18, marginBottom: 22 }}>
        <div>
          <div className="eyebrow">Dashboard · {cartera}{ejecutivo ? " · " + ejecutivo : ""}</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Buenos días, {firstName}</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Mercado y clientes featured del día en una sola vista.</p>
        </div>
        {window.PortfolioSelector && <PortfolioSelector />}
      </div>

      {/* 1. KPIs */}
      <AggStats />

      {/* 2. Featured — clientes que cotizarán hoy */}
      <FeaturedSection navigate={navigate} />

      {/* 3. MarketPulse + quick actions side by side */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 280px", gap: 18, marginTop: 20, alignItems: "stretch" }}>
        <MarketPulseHomePanel navigate={navigate} />
        <QuickActionsColumn navigate={navigate} />
      </div>

      {/* 4. Market + Clients */}
      <div style={{ display: "grid", gridTemplateColumns: "1.55fr 1fr", gap: 18, marginTop: 20 }}>
        <TopClients navigate={navigate} />
        <MarketPanel lockedUSDPEN />
      </div>
    </div>
  );
}

Object.assign(window, { HomeView, AggStats, FeaturedSection, FeaturedClientCard, MarketPulseHomePanel, MarketPulseSignalCard, QuickActionsColumn });
