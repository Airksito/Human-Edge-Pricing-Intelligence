// account.jsx — User Account page
const { useState: useStateAc, useEffect: useEffectAc } = React;

function AccountView({ navigate, viewParams = {} }) {
  const { fmt } = window.KYO;
  const bancaEmpresa = window.isBancaEmpresaProfile ? window.isBancaEmpresaProfile() : false;
  const [user, setUser] = useStateAc(window.KYO.user);
  const [activeTab, setActiveTab] = useStateAc(viewParams.tab || "overview");
  const [editing, setEditing] = useStateAc(false);
  const assigned = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const quotes = window.KYO.getVisibleQuotes ? window.KYO.getVisibleQuotes() : [];
  const operations = window.KYO.getVisibleOperations ? window.KYO.getVisibleOperations() : [];
  const liveStats = (() => {
    const totalQuotes = quotes.length || assigned.reduce((s, c) => s + (c.stats?.totalTransactions || 0), 0);
    const acceptedQuotes = quotes.filter(q => /acept/i.test(q.status || q.estado || "")).length;
    const acceptanceRate = quotes.length ? Math.round((acceptedQuotes / Math.max(quotes.length, 1)) * 100) : Math.round(assigned.reduce((s, c) => s + (c.stats?.acceptanceRate || 0), 0) / Math.max(assigned.length, 1));
    const avgSpread = assigned.length ? +(assigned.reduce((s, c) => s + (c.stats?.avgAcceptedSpread || c.stats?.medianAccepted || 0), 0) / assigned.length).toFixed(1) : 0;
    const revenue = operations.reduce((sum, op) => {
      const vol = Number(op.volumeUSD ?? op.volumen_usd ?? op.volumenUSD ?? op.vol ?? 0) || 0;
      const spread = Number(op.spread ?? op.spread_bps ?? op.avgSpread ?? 0) || 0;
      return sum + (vol * spread / 10000);
    }, 0);
    return {
      totalQuotes,
      acceptedQuotes,
      acceptanceRate: Number.isFinite(acceptanceRate) ? acceptanceRate : 0,
      avgSpread,
      totalRevenue: revenue || (user.stats?.totalRevenue || 0),
      activeClients: assigned.filter(c => (c.stats?.totalTransactions || 0) > 0).length,
      clientsAssigned: assigned.length,
    };
  })();

  const tabs = [
    { id: "overview", label: "Resumen", icon: "user" },
    { id: "clients", label: "Clientes asignados", icon: "users" },
    { id: "activity", label: "Actividad reciente", icon: "clock" },
    { id: "prefs", label: "Preferencias", icon: "settings" },
  ];

  useEffectAc(() => setActiveTab(["overview", "clients", "activity", "prefs"].includes(viewParams.tab) ? viewParams.tab : "overview"), [viewParams.tab]);

  return (
    <div className="fade-up" style={{ maxWidth: 960, margin: "0 auto" }}>
      <div style={{ marginBottom: 22 }}>
        <div className="eyebrow">Mi cuenta</div>
        <h1 style={{ margin: "6px 0 0", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Perfil de usuario</h1>
      </div>

      {/* Profile header card */}
      <div className="card" style={{ padding: 28, marginBottom: 20, display: "flex", gap: 24, alignItems: "center" }}>
        <div style={{ width: 80, height: 80, borderRadius: 18, background: "linear-gradient(140deg, var(--blue) 0%, var(--blue-700) 100%)", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em", flexShrink: 0 }}>
          {window.KYO.initials(user.name || "HE")}
        </div>
        <div style={{ flex: 1 }}>
          <h2 style={{ margin: "0 0 4px", fontSize: 22, fontWeight: 800 }}>{user.name || "Perfil pendiente"}</h2>
          <div style={{ display: "flex", gap: 16, fontSize: 13.5, color: "var(--muted)", flexWrap: "wrap" }}>
            <span className="pill" style={{ background: "var(--blue-tint)", color: "var(--blue)", fontSize: 12 }}>{user.position || user.role}</span>
            <span className="pill" style={{ background: "var(--surface-2)", color: "var(--ink-2)", fontSize: 12, border: "1px solid var(--line)" }}>{user.desk}</span>
            <span className="pill" style={{ background: "var(--green-soft)", color: "var(--green-700)", fontSize: 12 }}>{window.KYO.currentPortfolioName?.() === "__all__" ? "Todas las carteras" : window.KYO.currentPortfolioName?.()}</span>
          </div>
        </div>
        <button onClick={() => setEditing(true)} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 18px", borderRadius: 11, fontSize: 13.5, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface-2)", border: "1px solid var(--line)" }}>
          <Icon name="edit" size={15} strokeWidth={2} />Editar perfil
        </button>
      </div>

      {editing && (
        <ProfileEditor
          user={user}
          onCancel={() => setEditing(false)}
          onSave={(next) => {
            const saved = window.KYO.saveUserProfile(next);
            setUser(saved);
            setEditing(false);
            window.dispatchEvent(new CustomEvent("kyo:user-updated", { detail: saved }));
          }}
        />
      )}

      {/* Stats row */}
      <div className="card" style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 18, padding: "20px 24px", marginBottom: 20 }}>
        <Stat label="Cotizaciones realizadas" value={liveStats.totalQuotes.toLocaleString()} color="var(--blue)" />
        <Stat label="Tasa de aceptación" value={liveStats.acceptanceRate + "%"} color="var(--green-700)" />
        <Stat label="Revenue estimado" value={fmt.usd(liveStats.totalRevenue)} />
        <Stat label="Spread promedio" value={liveStats.avgSpread + " bps"} />
        <Stat label="Clientes asignados" value={liveStats.clientsAssigned} />
      </div>

      {/* Tabs */}
      <div style={{ display: "flex", gap: 4, marginBottom: 18, borderBottom: "1px solid var(--line)", padding: "0 4px" }}>
        {tabs.map(tab => (
          <button key={tab.id} onClick={() => navigate("account", { tab: tab.id })} style={{
            display: "flex", alignItems: "center", gap: 7, padding: "11px 16px", fontSize: 13.5, fontWeight: activeTab === tab.id ? 700 : 500,
            color: activeTab === tab.id ? "var(--green-700)" : "var(--muted)",
            borderBottom: activeTab === tab.id ? "2px solid var(--green)" : "2px solid transparent",
            marginBottom: -1, transition: "all .15s",
          }}>
            <Icon name={tab.icon} size={16} strokeWidth={activeTab === tab.id ? 2 : 1.7} />{tab.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {activeTab === "overview" && (
        <div className="fade-up" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18 }}>
          <div className="card" style={{ padding: 22 }}>
            <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 700 }}>Información personal</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {[["Nombre", user.name], ["Equipo", user.team || user.desk], ["Puesto", user.position || user.role], ["Cartera", window.KYO.currentPortfolioName?.() === "__all__" ? "Todas" : window.KYO.currentPortfolioName?.()]].map(([l, v], i) => (
                <div key={i} style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 13.5, color: "var(--muted)" }}>{l}</span>
                  <span style={{ fontSize: 14, fontWeight: 600 }}>{v}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="card" style={{ padding: 22 }}>
            <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 700 }}>Rendimiento este mes</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {[["Cotizaciones", String(liveStats.totalQuotes), "var(--blue)"], ["Aceptadas", liveStats.acceptedQuotes + " (" + liveStats.acceptanceRate + "%)", "var(--green-700)"], ["Revenue", fmt.usd(liveStats.totalRevenue), "var(--ink)"], ["Clientes activos", String(liveStats.activeClients), "var(--gold-600)"]].map(([l, v, c], i) => (
                <div key={i} style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 13.5, color: "var(--muted)" }}>{l}</span>
                  <span className="mono" style={{ fontSize: 14, fontWeight: 700, color: c }}>{v}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === "clients" && (
        <div className="card fade-up" style={{ overflow: "hidden" }}>
          <div style={{ display: "grid", gridTemplateColumns: bancaEmpresa ? "2fr 1fr 1fr 1fr 1.25fr 40px" : "2fr 1fr 1fr 1fr 40px", padding: "12px 20px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)" }}>
            {(bancaEmpresa ? ["Cliente", "Aceptación", "Spread medio", "Volumen", "Oportunidad Forward", ""] : ["Cliente", "Aceptación", "Spread medio", "Volumen", ""]).map((h, i) => <span key={i} className="eyebrow" style={{ fontSize: 10.5, textAlign: i >= 1 && i <= 3 ? "right" : "left" }}>{h}</span>)}
          </div>
          {assigned.map((c, i) => (
            <button key={c.cu} onClick={() => navigate("clients", { cu: c.cu })} style={{
              display: "grid", gridTemplateColumns: bancaEmpresa ? "2fr 1fr 1fr 1fr 1.25fr 40px" : "2fr 1fr 1fr 1fr 40px", alignItems: "center", width: "100%", textAlign: "left",
              padding: "13px 20px", borderBottom: i < assigned.length - 1 ? "1px solid var(--line-2)" : "none", transition: "background .12s" }}
              onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <Avatar name={c.name} size={36} />
                <div style={{ lineHeight: 1.3 }}>
                  <div style={{ fontSize: 14, fontWeight: 700 }}>{c.name}</div>
                  <div className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{c.cu}</div>
                </div>
              </div>
              <div className="mono" style={{ textAlign: "right", fontSize: 13.5, fontWeight: 700, color: c.stats.acceptanceRate >= 70 ? "var(--green-700)" : "var(--ink)" }}>{c.stats.acceptanceRate}%</div>
              <div className="mono" style={{ textAlign: "right", fontSize: 13.5 }}>{c.stats.avgAcceptedSpread} bps</div>
              <div className="mono" style={{ textAlign: "right", fontSize: 13.5 }}>{fmt.usd(c.stats.totalVolumeUSD)}</div>
              {bancaEmpresa && (window.clientForwardOpportunity?.(c)
                ? <span className="pill" style={{ justifySelf: "start", background: "var(--blue-tint)", color: "var(--blue)", border: "1px solid var(--blue-soft)", fontSize: 10.5, fontWeight: 800 }}>Cotizar Forward</span>
                : <span style={{ fontSize: 11, color: "var(--muted-2)" }}>Sin señal</span>)}
              <div style={{ display: "grid", placeItems: "center", color: "var(--muted-2)" }}><Icon name="chevronR" size={15} /></div>
            </button>
          ))}
        </div>
      )}

      {activeTab === "activity" && (
        <div className="card fade-up" style={{ padding: 22 }}>
          <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 700 }}>Actividad reciente</h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {user.recentActivity.map((a, i) => {
              const iconMap = { quote: "gauge", sim: "sliders", chat: "sparkles", data: "upload" };
              const colMap = { quote: "var(--green-700)", sim: "var(--blue)", chat: "var(--gold-600)", data: "#6B5BD2" };
              return (
                <div key={i} style={{ display: "flex", alignItems: "center", gap: 14, padding: "12px 8px", borderRadius: 10, transition: "background .12s" }}
                  onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"} onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                  <span style={{ width: 34, height: 34, borderRadius: 10, flexShrink: 0, display: "grid", placeItems: "center", color: colMap[a.type], background: "color-mix(in srgb," + colMap[a.type] + " 10%, #fff)" }}>
                    <Icon name={iconMap[a.type]} size={16} strokeWidth={2} />
                  </span>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 13.5, fontWeight: 600 }}>{a.desc}</div>
                    <div style={{ fontSize: 12, color: "var(--muted)" }}>{a.time}</div>
                  </div>
                  {a.result && (
                    <span className="pill" style={{ fontSize: 11.5, background: a.result === "Aceptada" ? "var(--accept-soft)" : "var(--negotiate-soft)", color: a.result === "Aceptada" ? "var(--accept)" : "var(--negotiate)" }}>
                      {a.result}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {activeTab === "prefs" && (
        <div className="card fade-up" style={{ padding: 22, maxWidth: 560 }}>
          <h3 style={{ margin: "0 0 20px", fontSize: 16, fontWeight: 700 }}>Preferencias</h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div><div style={{ fontSize: 14, fontWeight: 600 }}>Idioma</div><div style={{ fontSize: 12.5, color: "var(--muted)" }}>Idioma de la interfaz</div></div>
              <select defaultValue="es" style={{ height: 38, padding: "0 14px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13.5, fontWeight: 600, fontFamily: "var(--font)" }}>
                <option value="es">Español</option><option value="en">English</option>
              </select>
            </div>
            <div style={{ height: 1, background: "var(--line)" }} />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div><div style={{ fontSize: 14, fontWeight: 600 }}>Notificaciones</div><div style={{ fontSize: 12.5, color: "var(--muted)" }}>Alertas de cotizaciones y rechazos</div></div>
              <ToggleSwitch defaultOn={true} />
            </div>
            <div style={{ height: 1, background: "var(--line)" }} />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div><div style={{ fontSize: 14, fontWeight: 600 }}>Alertas de spread</div><div style={{ fontSize: 12.5, color: "var(--muted)" }}>Notificar cuando un cliente entra en zona de riesgo</div></div>
              <ToggleSwitch defaultOn={true} />
            </div>
            <div style={{ height: 1, background: "var(--line)" }} />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div><div style={{ fontSize: 14, fontWeight: 600 }}>Resumen diario</div><div style={{ fontSize: 12.5, color: "var(--muted)" }}>Email con resumen de actividad y oportunidades</div></div>
              <ToggleSwitch defaultOn={false} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* Simple toggle */
function ToggleSwitch({ defaultOn }) {
  const [on, setOn] = useStateAc(defaultOn);
  return (
    <button onClick={() => setOn(!on)} style={{
      width: 44, height: 26, borderRadius: 99, padding: 3, background: on ? "var(--green)" : "var(--surface-3)",
      border: "1px solid " + (on ? "var(--green)" : "var(--line)"), transition: "all .2s", flexShrink: 0,
    }}>
      <div style={{ width: 18, height: 18, borderRadius: 99, background: "#fff", boxShadow: "0 1px 3px rgba(0,0,0,.12)", transition: "transform .2s", transform: on ? "translateX(18px)" : "translateX(0)" }} />
    </button>
  );
}

Object.assign(window, { AccountView });

function ProfileEditor({ user, onSave, onCancel }) {
  const [form, setForm] = useStateAc({
    name: user.name || "",
    team: user.team || user.desk || "Banca Empresa",
    position: user.position || user.role || "Trader",
    portfolioName: user.portfolioName || user.traderName || "",
    hierarchyFilters: user.hierarchyFilters || {},
  });
  const update = (k, v) => setForm(prev => {
    const next = { ...prev, [k]: v };
    if (k === "team") {
      next.portfolioName = "__all__";
      next.hierarchyFilters = {};
    }
    if (k === "position" && v === "Trader" && next.portfolioName === "__all__") {
      next.portfolioName = (window.KYO.getPortfolioOptions?.() || [])[0] || "";
    }
    if (k === "position" && v === "Analista" && !next.portfolioName) next.portfolioName = "__all__";
    return next;
  });
  const canSave = form.name.trim().length >= 2 && !!form.portfolioName;
  const inputStyle = { height: 40, padding: "0 12px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13.5, fontFamily: "var(--font)", outline: "none" };
  const labelStyle = { fontSize: 12, fontWeight: 700, color: "var(--ink-2)" };

  return (
    <div className="card fade-up" style={{ padding: 22, marginBottom: 20, borderColor: "var(--blue-soft)" }}>
      <h3 style={{ margin: "0 0 16px", fontSize: 16, fontWeight: 800 }}>Editar perfil</h3>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 5, gridColumn: "1 / -1" }}>
          <label style={labelStyle}>Nombre</label>
          <input value={form.name} onChange={e => update("name", e.target.value)} placeholder="Tu nombre" style={inputStyle} />
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          <label style={labelStyle}>Equipo</label>
          <select value={form.team} onChange={e => update("team", e.target.value)} style={inputStyle}>
            <option>Banca Empresa</option>
            <option value="Banca Corporativa">Banca Corpo</option>
            <option>Banca Institucional</option>
            <option>Banca Negocio</option>
            <option>Real Estate</option>
          </select>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          <label style={labelStyle}>Puesto</label>
          <select value={form.position} onChange={e => update("position", e.target.value)} style={inputStyle}>
            <option>Trader</option>
            <option>Analista</option>
          </select>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5, gridColumn: "1 / -1" }}>
          <label style={labelStyle}>Cartera</label>
          <select value={form.portfolioName} onChange={e => update("portfolioName", e.target.value)} style={inputStyle}>
            {form.position === "Analista" && <option value="__all__">Todas las carteras</option>}
            {(window.KYO.getPortfolioOptions?.() || []).map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
      </div>
      <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
        <button onClick={onCancel} style={{ padding: "10px 16px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface-2)", fontSize: 13, fontWeight: 700, color: "var(--ink-2)" }}>Cancelar</button>
        <button disabled={!canSave} onClick={() => onSave({ ...form, role: form.position, desk: form.team, traderName: form.portfolioName === "__all__" ? "" : form.portfolioName, showOnlyOwn: form.portfolioName !== "__all__" })} style={{ padding: "10px 18px", borderRadius: 10, background: canSave ? "var(--green)" : "var(--muted-2)", color: "#fff", fontSize: 13, fontWeight: 800 }}>Guardar perfil</button>
      </div>
    </div>
  );
}
