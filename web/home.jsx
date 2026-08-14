// home.jsx — Dashboard: KPIs + Featured del día + Accionables (Leads)
const { useMemo: useMemoH, useState: useStateH, useEffect: useEffectH } = React;

/* ---- Aggregate stats bar ----
   Spread medio aceptado = "Spot promedio aceptado": solo operaciones Spot. */
function AggStats() {
  const { fmt } = window.KYO;
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const ops = window.KYO.getVisibleOperations ? window.KYO.getVisibleOperations() : (window.KYO.operations || []);
  const totalVol = clients.reduce((s, c) => s + c.stats.totalVolumeUSD, 0);
  const totalRofPen = clients.reduce((sum, client) => sum + Number(
    client.activity?.totalRofPen ?? client.activity?.totalRevenue ?? 0
  ), 0);
  const spotOps = ops.filter(o => ["spot", "trading"].includes(String(o.producto || "").toLowerCase()) && Number.isFinite(Number(o.spread)));
  const activitySpotOps = clients.reduce((s, c) => s + (c.activity?.spotOps || 0), 0);
  const activitySpotSum = clients.reduce((s, c) => s + ((c.activity?.spreadAvg?.bps || 0) * (c.activity?.spotOps || 0)), 0);
  const spotAvg = spotOps.length
    ? +(spotOps.reduce((s, o) => s + Number(o.spread), 0) / spotOps.length).toFixed(1)
    : (activitySpotOps ? +(activitySpotSum / activitySpotOps).toFixed(1) : 0);
  const totalTx = clients.reduce((s, c) => s + c.stats.totalTransactions, 0);
  return (
    <div className="card" style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 18, padding: "20px 24px" }}>
      <Stat label="Volumen total gestionado" value={fmt.usd(totalVol)} sub="acumulado histórico" />
      <Stat label="ROF total" value={fmt.sol(totalRofPen)} sub="detalle solizado · PEN" color="var(--green-700)" />
      <Stat label="Spot promedio aceptado" value={spotAvg + " bps"} sub={(spotOps.length || activitySpotOps) ? (spotOps.length || activitySpotOps) + " operaciones Spot" : "sin operaciones Spot"} />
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
      minHeight: compact ? 116 : 132, justifyContent: "space-between", minWidth: 0,
    }}
      onMouseEnter={e => { e.currentTarget.style.boxShadow = "var(--sh-2)"; e.currentTarget.style.transform = "translateY(-1px)"; }}
      onMouseLeave={e => { e.currentTarget.style.boxShadow = "var(--sh-1)"; e.currentTarget.style.transform = "none"; }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <span className="mono" style={{ fontSize: 22, fontWeight: 800, letterSpacing: "-0.02em", color: probCol }}>{pct}%</span>
        <span className="pill" style={{ fontSize: 10.5, padding: "2px 8px", background: "color-mix(in srgb," + dirCol + " 11%, #fff)", color: dirCol }}>{row.direction}</span>
      </div>
      <div style={{ lineHeight: 1.25 }}>
        <div style={{ fontSize: 13.5, fontWeight: 750, overflowWrap: "anywhere", lineHeight: 1.18, minHeight: 32 }}>{row.name || row.cu}</div>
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
          Clientes que cotizarán hoy
        </h3>
        <button onClick={() => navigate("calendar")} style={{ fontSize: 12.5, fontWeight: 800, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 5 }}>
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

/* ---- Quick actions ---- */
function QuickActionsColumn({ navigate }) {
  const actions = [
    { icon: "sliders", label: "Cotizador", desc: "Rangos de spread y TC según el perfil del cliente", view: "simulator", color: "var(--green)" },
    { icon: "compare", label: "Reporte FX", desc: "Cruza metas oficiales con tus operaciones activas", view: "reports", color: "var(--blue)" },
    { icon: "users", label: "Explorar clientes", desc: "Actividad mensual, spreads y clientes en riesgo", view: "clients", color: "var(--gold-600)" },
  ];
  return (
    <div className="home-quick-actions">
      {actions.map((a, i) => (
        <button key={i} onClick={() => navigate(a.view)} className="card" style={{ padding: "18px 16px", textAlign: "left", cursor: "pointer", transition: "box-shadow .15s, transform .15s", display: "flex", alignItems: "center", gap: 14 }}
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

      {/* 3. Quick actions */}
      <div style={{ marginTop: 20 }}>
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

Object.assign(window, { HomeView, AggStats, FeaturedSection, FeaturedClientCard, QuickActionsColumn });
