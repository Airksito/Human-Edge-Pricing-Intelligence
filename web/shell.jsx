// shell.jsx — Sidebar, Topbar, Ticker
const { useState: useStateSh, useEffect: useEffectSh } = React;

/* Single bootstrap fetch — replaces separate /api/market/context, /api/market/ticker,
   and /api/quotes fetches. Fires ticker + pending-neg events for sibling components. */
function useLiveUSDPEN() {
  const [live, setLive] = useStateSh(null);
  useEffectSh(() => {
    let cancelled = false;
    fetch("/api/shell/init")
      .then(r => (r.ok ? r.json() : Promise.reject()))
      .then(d => {
        if (cancelled) return;
        if (d.market && typeof d.market.spot === "number") {
          setLive(d.market);
          if (window.KYO) window.KYO.liveSpot = d.market.spot;
        }
        if (Array.isArray(d.ticker) && d.ticker.length) {
          window.dispatchEvent(new CustomEvent("kyo:ticker-updated", { detail: d.ticker }));
        }
        if (typeof d.pendingCount === "number") {
          if (window.KYO) window.KYO.pendingNegCount = d.pendingCount;
          window.dispatchEvent(new CustomEvent("kyo:pending-neg-updated", { detail: d.pendingCount }));
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, []);
  return live;
}

function Logo({ collapsed }) {
  const brand = (window.KYO && window.KYO.brand) || { shortName: "HE", name: "Human Edge", tagline: "PRICING INTELLIGENCE" };
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 11 }}>
      <img src="he-logo.svg?v=brand-reference" alt={brand.shortName} style={{ width: 42, height: 42, display: "block", flexShrink: 0 }} />
      {!collapsed && (
        <div style={{ lineHeight: 1 }}>
          <div style={{ fontWeight: 800, fontSize: 18, letterSpacing: 0 }}>{brand.name}</div>
          <div style={{ fontSize: 9.5, letterSpacing: ".1em", color: "var(--muted-2)", fontWeight: 600, marginTop: 2 }}>{brand.tagline}</div>
        </div>
      )}
    </div>
  );
}

function NavItem({ icon, label, active, onClick, badge, badgeTone, badgeTitle }) {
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
      {badge != null && <span className="pill mono" title={badgeTitle} style={{ background: badgeTone === "danger" ? "var(--reject-soft)" : active ? "var(--green-soft)" : "var(--surface-3)", color: badgeTone === "danger" ? "var(--reject)" : active ? "var(--green-700)" : "var(--muted)", fontSize: 11, padding: "2px 8px", whiteSpace: "nowrap" }}>{badge}</span>}
    </button>
  );
}

function Sidebar({ view, navigate, insightCount }) {
  const user = window.KYO.user || {};
  const displayName = user.name || "Crear perfil";
  const roleLine = user.name ? `${user.position || user.role || "Usuario"} · ${user.team || user.desk || "Human Edge"}` : "Configura tu cuenta";
  const initials = window.KYO.initials(displayName);

  // Badge de negociaciones pendientes en el item Configuración.
  const [pendingNeg, setPendingNeg] = useStateSh(window.KYO.pendingNegCount || 0);
  const [agendaCounts, setAgendaCounts] = useStateSh({ pending: 0, overdue: 0 });
  useEffectSh(() => {
    const onUpdate = (e) => setPendingNeg(e.detail || 0);
    window.addEventListener("kyo:pending-neg-updated", onUpdate);
    return () => window.removeEventListener("kyo:pending-neg-updated", onUpdate);
  }, []);

  useEffectSh(() => {
    let active = true;
    let request = 0;
    const refresh = () => {
      if (!window.KYO.loadAgendaCounts) return;
      const current = ++request;
      window.KYO.loadAgendaCounts().then(data => {
        if (!active || current !== request) return;
        const counts = data?.counts || data || {};
        setAgendaCounts({ pending: Number(counts.pending || 0), overdue: Number(counts.overdue || 0) });
      }).catch(() => { if (active && current === request) setAgendaCounts({ pending: 0, overdue: 0 }); });
    };
    refresh();
    window.addEventListener("kyo:agenda-updated", refresh);
    window.addEventListener("kyo:user-updated", refresh);
    return () => {
      active = false;
      window.removeEventListener("kyo:agenda-updated", refresh);
      window.removeEventListener("kyo:user-updated", refresh);
    };
  }, []);

  const nav = [
    { id: "home", icon: "home", label: "Inicio" },
    { id: "clients", icon: "users", label: "Clientes" },
    { id: "quotes", icon: "doc", label: "Cotizaciones" },
    { id: "reports", icon: "compare", label: "Reporte FX" },
  ];
  const agendaBadge = agendaCounts.pending || agendaCounts.overdue
    ? agendaCounts.pending + (agendaCounts.overdue ? " · " + agendaCounts.overdue + " venc." : "")
    : undefined;
  const commercial = [
    { id: "calendar", icon: "calendar", label: "Calendario", badge: "IA" },
    { id: "agenda", icon: "clock", label: "Agenda", badge: agendaBadge, badgeTone: agendaCounts.overdue ? "danger" : undefined, badgeTitle: agendaCounts.pending + " pendientes · " + agendaCounts.overdue + " vencidos" },
    { id: "simulator", icon: "gauge", label: "Cotizador", badge: "IA" },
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
      <div className="eyebrow" style={{ padding: "0 12px 8px", fontSize: 10 }}>Inteligencia comercial</div>
      <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
        {commercial.map(n => <NavItem key={n.id} {...n} active={view === n.id} onClick={() => navigate(n.id)} />)}
      </div>

      <div style={{ height: 1, background: "var(--line)", margin: "16px 6px" }} />
      <div className="eyebrow" style={{ padding: "0 12px 8px", fontSize: 10 }}>Fuentes</div>
      <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
        {sec.map(n => <NavItem key={n.id} {...n} active={view === n.id} onClick={() => navigate(n.id)} />)}
      </div>

      <div style={{ flex: 1 }} />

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
    const onUpdate = (e) => { if (Array.isArray(e.detail) && e.detail.length) setItems(e.detail); };
    window.addEventListener("kyo:ticker-updated", onUpdate);
    return () => window.removeEventListener("kyo:ticker-updated", onUpdate);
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
   Se propaga a TODA la app (Home, Leads, Clientes, Cotizador)
   vía kyo:user-updated → getVisibleClients(). */
function PortfolioSelector({ compact }) {
  const [filters, setFilters] = useStateSh(window.KYO.currentHierarchyFilters ? window.KYO.currentHierarchyFilters() : {});
  const [open, setOpen] = useStateSh(false);
  const [revision, setRevision] = useStateSh(0);

  useEffectSh(() => {
    const sync = () => {
      setFilters(window.KYO.currentHierarchyFilters ? window.KYO.currentHierarchyFilters() : {});
      setRevision(value => value + 1);
    };
    window.addEventListener("kyo:user-updated", sync);
    window.addEventListener("kyo:data-updated", sync);
    return () => {
      window.removeEventListener("kyo:user-updated", sync);
      window.removeEventListener("kyo:data-updated", sync);
    };
  }, []);

  const config = window.KYO.getBankHierarchyConfig ? window.KYO.getBankHierarchyConfig() : [{ key: "cartera", label: "Cartera" }];
  const fields = config.map(item => ({
    ...item,
    options: window.KYO.getHierarchyOptions ? window.KYO.getHierarchyOptions(item.key, filters) : [],
  })).filter(item => item.options.length > 0 || filters[item.key]);
  const activeCount = fields.filter(item => filters[item.key]).length;
  const change = (field, value) => {
    if (window.KYO.setActiveHierarchyFilter) window.KYO.setActiveHierarchyFilter(field, value);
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
  const controls = fields.map(item => (
    <label key={item.key} style={{ display: "flex", flexDirection: "column", gap: compact ? 4 : 5, minWidth: 0 }}>
      {!compact && <span style={{ fontSize: 10.5, color: "var(--muted)", fontWeight: 800, textTransform: "uppercase", letterSpacing: ".04em" }}>{item.label}</span>}
      <select value={filters[item.key] || ""} onChange={e => change(item.key, e.target.value)} title={item.label} style={{ ...selStyle, minWidth: compact ? 180 : 150, width: "100%", color: filters[item.key] ? "var(--blue)" : "var(--muted)" }}>
        <option value="">Todos · {item.label}</option>
        {item.options.map(value => <option key={value} value={value}>{value}</option>)}
      </select>
    </label>
  ));

  if (compact) {
    return (
      <div style={{ position: "relative" }} data-revision={revision}>
        <button onClick={() => setOpen(value => !value)} aria-expanded={open} style={{ height: 36, display: "flex", alignItems: "center", gap: 7, padding: "0 11px", borderRadius: 10, border: "1px solid var(--line)", background: activeCount ? "var(--blue-tint)" : "var(--surface)", color: activeCount ? "var(--blue)" : "var(--ink-2)", fontSize: 12.5, fontWeight: 750, whiteSpace: "nowrap" }}>
          <Icon name="filter" size={14} strokeWidth={2} />Filtros {activeCount ? `(${activeCount})` : ""}
        </button>
        {open && (
          <div className="card fade-up" style={{ position: "absolute", right: 0, top: 42, zIndex: 120, width: 290, padding: 14, display: "flex", flexDirection: "column", gap: 10, boxShadow: "var(--sh-3)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 850 }}>{window.KYO.user?.team || "Perfil de banca"}</div>
                <div style={{ fontSize: 11.5, color: "var(--muted)", marginTop: 2 }}>Filtros jerárquicos de la sesión</div>
              </div>
              {activeCount > 0 && <button onClick={() => fields.forEach(item => filters[item.key] && change(item.key, ""))} style={{ fontSize: 11.5, color: "var(--blue)", fontWeight: 750 }}>Limpiar</button>}
            </div>
            {controls}
          </div>
        )}
      </div>
    );
  }

  return <div style={{ display: "flex", alignItems: "flex-end", gap: 9, flexWrap: "wrap" }} data-revision={revision}>{controls}</div>;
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
        <span className="kbd" style={{ flexShrink: 0 }}>{/Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "") ? "⌘K" : "Ctrl+K"}</span>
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

/* ---- Buscador global (Ctrl+K en Windows/Linux, ⌘K en Mac) ----
   Busca clientes por nombre/CU (en memoria) y operaciones por ticket
   (server-side en modo "uploaded" via /api/operations?search=, en memoria
   en modo demo). Flechas + Enter navegan, Esc/click afuera cierran. */
const _ACCENT_MAP = { "á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ü": "u", "ñ": "n" };
function _normSearch(s) {
  const lower = String(s || "").toLowerCase();
  let out = "";
  for (const ch of lower) out += _ACCENT_MAP[ch] || ch;
  return out;
}

function SearchModal({ open, onClose, navigate }) {
  const [query, setQuery] = useStateSh("");
  const [opResults, setOpResults] = useStateSh([]);
  const [opLoading, setOpLoading] = useStateSh(false);
  const [activeIdx, setActiveIdx] = useStateSh(0);
  const inputRef = React.useRef(null);

  React.useEffect(() => {
    if (open) {
      setQuery(""); setOpResults([]); setActiveIdx(0);
      setTimeout(() => inputRef.current?.focus(), 10);
    }
  }, [open]);

  const q = _normSearch(query.trim());

  const clientResults = React.useMemo(() => {
    if (!q || q.length < 2) return [];
    const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : (window.KYO.clients || []);
    const realEstate = !!window.KYO.isRealEstateProfile?.();
    return clients.filter(c => {
      const fields = [c.name, c.cu];
      if (realEstate) fields.push(c.grupoEconomicoDisplay, c.grupo_economico, c.cliente_legal);
      return fields.some(value => _normSearch(value).includes(q));
    }).slice(0, 6);
  }, [q]);

  // Tickets/operaciones: server-side en modo uploaded (80k filas no caben en memoria),
  // en memoria en modo demo.
  React.useEffect(() => {
    if (!q || q.length < 2) { setOpResults([]); return; }
    const isUploaded = window.KYO.dataStore && window.KYO.dataStore.mode === "uploaded";
    if (!isUploaded) {
      const ops = window.KYO.operations || [];
      setOpResults(ops.filter(o => _normSearch(o.ticket).includes(q) || _normSearch(o.nombre).includes(q) || _normSearch(o.cu).includes(q)).slice(0, 5));
      return;
    }
    let cancelled = false;
    setOpLoading(true);
    const t = setTimeout(() => {
      fetch("/api/operations?search=" + encodeURIComponent(query.trim()) + "&limit=5")
        .then(r => r.json())
        .then(d => { if (!cancelled) setOpResults(d.operations || []); })
        .catch(() => { if (!cancelled) setOpResults([]); })
        .finally(() => { if (!cancelled) setOpLoading(false); });
    }, 280);
    return () => { cancelled = true; clearTimeout(t); };
  }, [q]);

  const items = React.useMemo(() => ([
    ...clientResults.map(c => ({
      kind: "client", key: "c:" + c.cu, cu: c.cu, label: c.name,
      sub: (window.KYO.isRealEstateProfile?.() && c.cliente_legal ? c.cliente_legal + " · " : "") + c.cu,
    })),
    ...opResults.map(o => ({ kind: "op", key: "o:" + (o.ticket || o.cu) + Math.random(), ticket: o.ticket, label: o.nombre || o.cliente, sub: "Ticket " + (o.ticket || "—") + " · " + (o.producto || "Spot") })),
  ]), [clientResults, opResults]);

  const select = (item) => {
    if (!item) return;
    if (item.kind === "client") navigate("clients", { cu: item.cu });
    else navigate("operations", { search: item.ticket || item.label });
    onClose();
  };

  const onKeyDown = (e) => {
    if (e.key === "Escape") { onClose(); return; }
    if (e.key === "ArrowDown") { e.preventDefault(); setActiveIdx(i => Math.min(items.length - 1, i + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActiveIdx(i => Math.max(0, i - 1)); }
    else if (e.key === "Enter") { e.preventDefault(); select(items[activeIdx]); }
  };

  if (!open) return null;
  return (
    <div onMouseDown={onClose} style={{ position: "fixed", inset: 0, zIndex: 200, background: "rgba(15,23,36,.45)", display: "flex", alignItems: "flex-start", justifyContent: "center", paddingTop: "12vh" }}>
      <div onMouseDown={e => e.stopPropagation()} style={{ width: "min(560px, 92vw)", background: "var(--surface)", borderRadius: 16, boxShadow: "0 20px 60px rgba(0,0,0,.35)", overflow: "hidden" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "14px 18px", borderBottom: "1px solid var(--line)" }}>
          <Icon name="search" size={18} style={{ color: "var(--muted)", flexShrink: 0 }} />
          <input ref={inputRef} value={query} onChange={e => { setQuery(e.target.value); setActiveIdx(0); }} onKeyDown={onKeyDown}
            placeholder={window.KYO.isRealEstateProfile?.() ? "Buscar grupo, cliente/proyecto, ticket o CU…" : "Buscar cliente, ticket o CU…"}
            style={{ flex: 1, border: "none", outline: "none", background: "transparent", fontSize: 15, fontFamily: "var(--font)", color: "var(--ink)" }} />
          <span className="kbd" style={{ flexShrink: 0 }}>Esc</span>
        </div>
        <div style={{ maxHeight: "50vh", overflowY: "auto" }}>
          {q.length < 2 ? (
            <div style={{ padding: "28px 18px", textAlign: "center", fontSize: 13, color: "var(--muted)" }}>Escribe al menos 2 caracteres…</div>
          ) : items.length === 0 && !opLoading ? (
            <div style={{ padding: "28px 18px", textAlign: "center", fontSize: 13, color: "var(--muted)" }}>Sin coincidencias para "{query}"</div>
          ) : (
            <>
              {clientResults.length > 0 && <div className="eyebrow" style={{ padding: "10px 18px 4px", fontSize: 10 }}>Clientes</div>}
              {items.filter(it => it.kind === "client").map((it, i) => {
                const idx = items.indexOf(it);
                return (
                  <div key={it.key} onMouseDown={() => select(it)} onMouseEnter={() => setActiveIdx(idx)}
                    style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 18px", cursor: "pointer", background: activeIdx === idx ? "var(--surface-2)" : "transparent" }}>
                    <Avatar name={it.label} size={30} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 13.5, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{it.label}</div>
                      <div className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{it.sub}</div>
                    </div>
                    <Icon name="arrowR" size={14} style={{ color: "var(--muted-2)", flexShrink: 0 }} />
                  </div>
                );
              })}
              {(opResults.length > 0 || opLoading) && <div className="eyebrow" style={{ padding: "10px 18px 4px", fontSize: 10 }}>Operaciones</div>}
              {opLoading && <div style={{ padding: "10px 18px", fontSize: 12.5, color: "var(--muted)" }}>Buscando…</div>}
              {items.filter(it => it.kind === "op").map((it) => {
                const idx = items.indexOf(it);
                return (
                  <div key={it.key} onMouseDown={() => select(it)} onMouseEnter={() => setActiveIdx(idx)}
                    style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 18px", cursor: "pointer", background: activeIdx === idx ? "var(--surface-2)" : "transparent" }}>
                    <span style={{ width: 30, height: 30, borderRadius: 9, flexShrink: 0, display: "grid", placeItems: "center", background: "var(--blue-tint)", color: "var(--blue)" }}>
                      <Icon name="doc" size={15} strokeWidth={1.8} />
                    </span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 13.5, fontWeight: 600, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{it.label}</div>
                      <div className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{it.sub}</div>
                    </div>
                    <Icon name="arrowR" size={14} style={{ color: "var(--muted-2)", flexShrink: 0 }} />
                  </div>
                );
              })}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { Sidebar, Topbar, Ticker, Logo, PortfolioSelector, SearchModal });
