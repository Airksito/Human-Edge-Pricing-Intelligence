// shell.jsx — Sidebar, Topbar, Ticker
const { useState: useStateSh, useEffect: useEffectSh } = React;

/* Fetches the live USD/PEN spot from the internal market API once on mount.
   Returns the context object (or null in static mode → callers keep the baseline). */
function useLiveUSDPEN() {
  const [live, setLive] = useStateSh(null);
  useEffectSh(() => {
    let cancelled = false;
    fetch("/api/market/context?pair=USD-PEN")
      .then(r => (r.ok ? r.json() : Promise.reject()))
      .then(d => {
        if (!cancelled && d && typeof d.spot === "number") {
          setLive(d);
          // Shared live spot so fx.impliedTc converts with the real market.
          if (window.KYO) window.KYO.liveSpot = d.spot;
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, []);
  return live;
}

function Logo({ collapsed }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 11 }}>
      <div style={{ width: 34, height: 34, borderRadius: 10, position: "relative",
        background: "linear-gradient(140deg, var(--green) 0%, var(--green-700) 100%)",
        display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 4px 12px rgba(5,190,80,.28)" }}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
          <path d="M7 4v16M7 12l8-8M7 12l8 8" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      {!collapsed && (
        <div style={{ lineHeight: 1 }}>
          <div style={{ fontWeight: 800, fontSize: 19, letterSpacing: "-0.01em" }}>KYO</div>
          <div style={{ fontSize: 9.5, letterSpacing: ".1em", color: "var(--muted-2)", fontWeight: 600, marginTop: 2 }}>PRICING INTELLIGENCE</div>
        </div>
      )}
    </div>
  );
}

function NavItem({ icon, label, active, onClick, badge }) {
  return (
    <button onClick={onClick} style={{
      display: "flex", alignItems: "center", gap: 12, width: "100%", textAlign: "left",
      padding: "10px 12px", borderRadius: 11, fontSize: 14.5, fontWeight: active ? 700 : 500,
      color: active ? "var(--green-700)" : "var(--ink-2)",
      background: active ? "var(--green-tint)" : "transparent", transition: "all .15s",
      position: "relative",
    }}
      onMouseEnter={e => { if (!active) e.currentTarget.style.background = "var(--surface-2)"; }}
      onMouseLeave={e => { if (!active) e.currentTarget.style.background = "transparent"; }}>
      {active && <span style={{ position: "absolute", left: -12, top: 9, bottom: 9, width: 3, borderRadius: 9, background: "var(--green)" }} />}
      <Icon name={icon} size={19} strokeWidth={active ? 2 : 1.7} />
      <span style={{ flex: 1 }}>{label}</span>
      {badge != null && <span className="pill mono" style={{ background: active ? "var(--green-soft)" : "var(--surface-3)", color: active ? "var(--green-700)" : "var(--muted)", fontSize: 11, padding: "2px 8px" }}>{badge}</span>}
    </button>
  );
}

function Sidebar({ view, navigate, insightCount }) {
  const user = window.KYO.user || {};
  const displayName = user.name || "Crear perfil";
  const roleLine = user.name ? `${user.position || user.role || "Usuario"} · ${user.team || user.desk || "KYO"}` : "Configura tu cuenta";
  const initials = window.KYO.initials(displayName);

  // Badge de negociaciones pendientes en el item Configuración.
  const [pendingNeg, setPendingNeg] = useStateSh(window.KYO.pendingNegCount || 0);
  useEffectSh(() => {
    const onUpdate = (e) => setPendingNeg(e.detail || 0);
    window.addEventListener("kyo:pending-neg-updated", onUpdate);
    // Carga inicial silenciosa para tener el count desde el arranque.
    fetch("/api/quotes")
      .then(r => r.ok ? r.json() : Promise.reject())
      .then(d => {
        if (d.ok && Array.isArray(d.quotes)) {
          const count = d.quotes.filter(q => ["Pendiente", "Negociada", "En negociación"].includes(q.estado)).length;
          setPendingNeg(count);
          window.KYO.pendingNegCount = count;
        }
      })
      .catch(() => {});
    return () => window.removeEventListener("kyo:pending-neg-updated", onUpdate);
  }, []);

  const nav = [
    { id: "home", icon: "home", label: "Inicio" },
    { id: "marketpulse", icon: "globe", label: "MarketPulse" },
    { id: "clients", icon: "users", label: "Clientes" },
    { id: "quotes", icon: "doc", label: "Cotizaciones" },
    { id: "simulator", icon: "gauge", label: "Cotizador", badge: "IA" },
    { id: "chat", icon: "chat", label: "Escenarios", badge: "IA" },
  ];
  const sec = [
    { id: "data", icon: "database", label: "Datos" },
    { id: "settings", icon: "settings", label: "Configuración", badge: pendingNeg > 0 ? pendingNeg : undefined },
  ];
  return (
    <aside style={{ background: "var(--surface)", borderRight: "1px solid var(--line)", display: "flex", flexDirection: "column", padding: "20px 14px 14px" }}>
      <div style={{ padding: "0 6px 18px" }}><Logo /></div>

      <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
        {nav.map(n => <NavItem key={n.id} {...n} active={view === n.id} onClick={() => navigate(n.id)} />)}
      </div>

      <div style={{ height: 1, background: "var(--line)", margin: "16px 6px" }} />
      <div className="eyebrow" style={{ padding: "0 12px 8px", fontSize: 10 }}>Fuentes</div>
      <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
        {sec.map(n => <NavItem key={n.id} {...n} active={view === n.id} onClick={() => navigate(n.id)} />)}
      </div>

      <div style={{ flex: 1 }} />

      {/* decision pulse */}
      <div style={{ background: "var(--surface-2)", border: "1px solid var(--line)", borderRadius: 13, padding: "13px 13px 12px", marginBottom: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
          <span style={{ width: 26, height: 26, borderRadius: 8, background: "var(--blue-tint)", color: "var(--blue)", display: "grid", placeItems: "center" }}><Icon name="globe" size={14} strokeWidth={2.2} /></span>
          <span style={{ fontSize: 12.5, fontWeight: 700 }}>Pulso comercial</span>
        </div>
        <p style={{ margin: "0 0 10px", fontSize: 12, color: "var(--muted)", lineHeight: 1.45 }}>MarketPulse alimenta las prioridades del día.</p>
        <button onClick={() => navigate("home")} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 4 }}>Revisar <Icon name="arrowR" size={13} strokeWidth={2.2} /></button>
      </div>

      {/* trader — clickable → account */}
      <button onClick={() => navigate("account")} style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 6px", width: "100%", textAlign: "left", borderRadius: 11, transition: "background .12s" }}
        onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"}
        onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
        <Avatar name={displayName} size={36} tone="var(--blue)" />
        <div style={{ flex: 1, lineHeight: 1.25 }}>
          <div style={{ fontSize: 13.5, fontWeight: 700 }}>{displayName}</div>
          <div style={{ fontSize: 11.5, color: "var(--muted)" }}>{roleLine}</div>
        </div>
        <Icon name="chevronR" size={15} style={{ color: "var(--muted-2)" }} />
      </button>
      <button onClick={() => window.KYO.logoutUser && window.KYO.logoutUser()} style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 7, marginTop: 6, padding: "9px 10px", width: "100%", borderRadius: 10, border: "1px solid var(--line)", color: "var(--muted)", background: "var(--surface-2)", fontSize: 12.5, fontWeight: 700 }}>
        <Icon name="logOut" size={14} strokeWidth={2} />Cerrar sesión
      </button>
    </aside>
  );
}

function Ticker() {
  const [items, setItems] = useStateSh(window.KYO.market.ticker);
  useEffectSh(() => {
    let cancelled = false;
    fetch("/api/market/ticker")
      .then(r => (r.ok ? r.json() : Promise.reject()))
      .then(d => { if (!cancelled && d && Array.isArray(d.ticker) && d.ticker.length) setItems(d.ticker); })
      .catch(() => {}); // static mode → keep baseline
    return () => { cancelled = true; };
  }, []);
  const row = (k) => items.map((t, i) => (
    <div key={k + i} style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "0 20px", borderRight: "1px solid var(--line)" }}>
      <span style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-2)" }}>{t.sym}</span>
      <span className="mono" style={{ fontSize: 12, fontWeight: 600 }}>{t.px}</span>
      {t.dir !== 0 && (
        <span className="mono" style={{ fontSize: 11.5, fontWeight: 700, color: t.dir > 0 ? "var(--green-700)" : "var(--reject)", display: "inline-flex", alignItems: "center", gap: 2 }}>
          <Icon name={t.dir > 0 ? "trendUp" : "trendDn"} size={11} strokeWidth={2.4} />{Math.abs(t.chg)}%
        </span>
      )}
    </div>
  ));
  return (
    <div style={{ height: "var(--ticker-h)", background: "var(--surface)", borderBottom: "1px solid var(--line)", overflow: "hidden", display: "flex", alignItems: "center", position: "relative" }}>
      <div style={{ display: "inline-flex", alignItems: "center", whiteSpace: "nowrap", animation: "ticker 38s linear infinite" }}>
        {row("a")}{row("b")}
      </div>
      <style>{`@keyframes ticker { from { transform: translateX(0); } to { transform: translateX(-50%); } }`}</style>
    </div>
  );
}

/* Global portfolio filter: cartera del trader + sub-cartera del ejecutivo.
   Se propaga a TODA la app (Home, MarketPulse, Leads, Clientes, Cotizador)
   vía kyo:user-updated → getVisibleClients(). */
function PortfolioSelector({ compact }) {
  const [portfolio, setPortfolio] = useStateSh(window.KYO.currentPortfolioName ? window.KYO.currentPortfolioName() : "");
  const [ejecutivo, setEjecutivo] = useStateSh(window.KYO.currentEjecutivoName ? window.KYO.currentEjecutivoName() : "");
  const [options, setOptions] = useStateSh(window.KYO.getPortfolioOptions ? window.KYO.getPortfolioOptions() : []);
  const [ejecutivos, setEjecutivos] = useStateSh(window.KYO.getEjecutivoOptions ? window.KYO.getEjecutivoOptions() : []);

  useEffectSh(() => {
    const sync = () => {
      setPortfolio(window.KYO.currentPortfolioName ? window.KYO.currentPortfolioName() : "");
      setEjecutivo(window.KYO.currentEjecutivoName ? window.KYO.currentEjecutivoName() : "");
      setOptions(window.KYO.getPortfolioOptions ? window.KYO.getPortfolioOptions() : []);
      setEjecutivos(window.KYO.getEjecutivoOptions ? window.KYO.getEjecutivoOptions() : []);
    };
    window.addEventListener("kyo:user-updated", sync);
    window.addEventListener("kyo:data-updated", sync);
    return () => {
      window.removeEventListener("kyo:user-updated", sync);
      window.removeEventListener("kyo:data-updated", sync);
    };
  }, []);

  const change = (value) => {
    setPortfolio(value);
    setEjecutivo("");
    if (window.KYO.setActivePortfolio) window.KYO.setActivePortfolio(value);
  };
  const changeEjecutivo = (value) => {
    setEjecutivo(value);
    if (window.KYO.setActiveEjecutivo) window.KYO.setActiveEjecutivo(value);
  };
  const selStyle = {
    height: compact ? 34 : 36,
    minWidth: compact ? 140 : 170,
    padding: "0 11px",
    borderRadius: 10,
    border: "1px solid var(--line)",
    background: "var(--surface)",
    fontSize: compact ? 12.5 : 13,
    fontWeight: 700,
    fontFamily: "var(--font)",
    color: "var(--ink-2)",
  };
  return (
    <div style={{ display: "flex", alignItems: "center", gap: compact ? 6 : 9 }}>
      {!compact && <span style={{ fontSize: 12, color: "var(--muted)", fontWeight: 700 }}>Cartera</span>}
      <select value={portfolio || (options[0] || "")} onChange={e => change(e.target.value)} style={selStyle}>
        {/* Always offer the full view: after an Excel upload the active demo
            portfolio may not exist in the real book, and the trader needs a
            way to see everything and pick their real portfolio. */}
        <option value="__all__">Todas las carteras</option>
        {options.map(t => <option key={t} value={t}>{t}</option>)}
      </select>
      {ejecutivos.length > 0 && (
        <select value={ejecutivo} onChange={e => changeEjecutivo(e.target.value)} title="Sub-cartera por ejecutivo" style={{ ...selStyle, minWidth: compact ? 120 : 150, color: ejecutivo ? "var(--blue)" : "var(--muted)" }}>
          <option value="">Todos los ejecutivos</option>
          {ejecutivos.map(t => <option key={t} value={t}>{t}</option>)}
        </select>
      )}
    </div>
  );
}

function Topbar({ navigate, onOpenSearch }) {
  const m = window.KYO.market;
  const user = window.KYO.user || {};
  const live = useLiveUSDPEN();
  // Show the same compra/venta the market panel does (the real Peruvian retail
  // dollar from the exchange house), falling back to spot only if unavailable.
  const buy = (live && typeof live.buy === "number") ? live.buy : null;
  const sell = (live && typeof live.sell === "number") ? live.sell : null;
  const hasBuySell = buy != null && sell != null;
  const spot = (live && typeof live.spot === "number") ? live.spot : m.spot;
  const changePct = (live && live.changePct != null) ? live.changePct : m.changePct;
  const up = Number(changePct) >= 0;
  const houseLabel = (live && live.fxHousePrimary) || "Kambista";
  // Regime derived from live data, consistent with the market panel.
  const regimeMap = { "Estable": "Estable", "Volátil": "Volátil", "Alta volatilidad": "Volátil", "Crisis": "Volátil" };
  const regime = (live && regimeMap[live.marketStatus]) || (hasBuySell ? "Normal" : m.regime);
  const regCol = regime === "Volátil" ? "var(--negotiate)" : regime === "Estable" ? "var(--green-700)" : "var(--blue)";
  const regBg = regime === "Volátil" ? "var(--negotiate-soft)" : regime === "Estable" ? "var(--green-soft)" : "var(--blue-soft)";
  return (
    <header style={{ height: "var(--topbar-h)", background: "var(--surface)", borderBottom: "1px solid var(--line)", display: "flex", alignItems: "center", gap: 16, padding: "0 24px" }}>
      <button onClick={onOpenSearch} style={{ display: "flex", alignItems: "center", gap: 10, background: "var(--surface-2)", border: "1px solid var(--line)", borderRadius: 11, padding: "9px 13px", flex: "1 1 160px", minWidth: 110, maxWidth: 340, color: "var(--muted)" }}>
        <Icon name="search" size={17} style={{ flexShrink: 0 }} />
        <span style={{ fontSize: 13.5, flex: 1, textAlign: "left", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>Buscar cliente, ticket o CU…</span>
        <span className="kbd" style={{ flexShrink: 0 }}>⌘K</span>
      </button>

      {/* market chip — USD/PEN compra / venta from the exchange house.
          marginLeft:auto pushes the market info + profile cluster to the right
          edge (the search field stops growing at 340px). */}
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexShrink: 0, marginLeft: "auto" }}>
        <PortfolioSelector compact />
        <div style={{ width: 1, height: 24, background: "var(--line)", flexShrink: 0 }} />
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexShrink: 0, whiteSpace: "nowrap" }}>
          <span style={{ fontSize: 12, color: "var(--muted)", fontWeight: 600 }}>USD/PEN</span>
          {hasBuySell ? (
            <>
              <span style={{ display: "inline-flex", alignItems: "baseline", gap: 4 }} title="Compra — la casa compra tu USD">
                <span style={{ fontSize: 10, color: "var(--muted)", fontWeight: 700 }}>C</span>
                <span className="mono" style={{ fontSize: 15, fontWeight: 700, color: "var(--green-700)" }}>{buy.toFixed(3)}</span>
              </span>
              <span style={{ display: "inline-flex", alignItems: "baseline", gap: 4 }} title="Venta — la casa te vende USD">
                <span style={{ fontSize: 10, color: "var(--muted)", fontWeight: 700 }}>V</span>
                <span className="mono" style={{ fontSize: 15, fontWeight: 700, color: "var(--blue)" }}>{sell.toFixed(3)}</span>
              </span>
              <span style={{ fontSize: 10.5, color: "var(--muted-2)", fontWeight: 600 }}>{houseLabel}</span>
            </>
          ) : (
            <>
              <span className="mono" style={{ fontSize: 15, fontWeight: 700 }}>{spot.toFixed(4)}</span>
              <span className="mono" style={{ fontSize: 12, fontWeight: 700, color: up ? "var(--green-700)" : "var(--reject)", display: "inline-flex", alignItems: "center", gap: 2 }}>
                <Icon name={up ? "trendUp" : "trendDn"} size={12} strokeWidth={2.4} />{changePct}%
              </span>
            </>
          )}
        </div>
        <span className="pill" style={{ background: regBg, color: regCol, whiteSpace: "nowrap", flexShrink: 0 }}>
          <span style={{ width: 7, height: 7, borderRadius: 99, background: regCol, flexShrink: 0 }} />Mercado {regime}
        </span>
      </div>

      <div style={{ width: 1, height: 26, background: "var(--line)", flexShrink: 0 }} />
      <button onClick={() => navigate("account")} style={{ cursor: "pointer" }}>
        <Avatar name={user.name || "Crear perfil"} size={36} tone="var(--blue)" />
      </button>
    </header>
  );
}

Object.assign(window, { Sidebar, Topbar, Ticker, Logo, PortfolioSelector });
