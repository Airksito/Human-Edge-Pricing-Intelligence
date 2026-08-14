// operations.jsx — Detalles de operaciones (raw Excel-like data table)
const { useState: useStateOp, useMemo: useMemoOp, useEffect: useEffectOp, useRef: useRefOp } = React;

/* ROF del libro; si la fila no lo trae, la relación canónica del proyecto. */
function opRofPen(op) {
  return window.KYO.quoteRofPen ? window.KYO.quoteRofPen(op) : (Number(op && op.rof) || null);
}

function OperationsView({ navigate, embedded, initialSearch }) {
  const store = window.KYO.dataStore;
  const isUploaded = store && store.mode === "uploaded";

  // ── Uploaded mode: server-side pagination + filtering ──
  const [serverOps, setServerOps] = useStateOp([]);
  const [serverTotal, setServerTotal] = useStateOp(isUploaded ? (window.KYO.operationsCount || 0) : 0);
  const [serverStats, setServerStats] = useStateOp({ volumenTotal: 0, spreadPromedio: 0, clientesUnicos: 0 });
  const [serverPages, setServerPages] = useStateOp(1);
  const [serverLoading, setServerLoading] = useStateOp(false);
  const serverRequestIdRef = useRefOp(0);

  // ── Demo mode: lazy load all ops then client-side paginate ──
  const [opsReady, setOpsReady] = useStateOp(
    !isUploaded || store._opsLoaded
  );

  // Common filter/sort state
  const [search, setSearch] = useStateOp(initialSearch || "");
  // El buscador global (Ctrl+K/⌘K) navega aquí con un nuevo ticket sin que la
  // vista se remonte (mismo "view" en la ruta) — sincroniza si initialSearch cambia.
  useEffectOp(() => {
    setSearch(initialSearch || "");
    setPage(0);
  }, [initialSearch]);
  const [filterClient, setFilterClient] = useStateOp("");
  const [filterProduct, setFilterProduct] = useStateOp("");
  const [filterTrader, setFilterTrader] = useStateOp("");
  const [filterHierarchy, setFilterHierarchy] = useStateOp({});
  const [sortCol, setSortCol] = useStateOp("fecha");
  const [sortDir, setSortDir] = useStateOp("desc");
  const [page, setPage] = useStateOp(0);
  const PAGE_SIZE = isUploaded ? 200 : 30;

  // Demo: lazy load all ops
  useEffectOp(() => {
    if (isUploaded || opsReady) return;
    let alive = true;
    store.loadOperations().then(() => { if (alive) setOpsReady(true); });
    return () => { alive = false; };
  }, [opsReady]);

  // Uploaded: each route/filter/page state owns one abortable request.
  useEffectOp(() => {
    if (!isUploaded) return undefined;
    const controller = new AbortController();
    const requestId = ++serverRequestIdRef.current;
    setServerLoading(true);
    const load = async () => { try {
      const params = new URLSearchParams({
        page,
        limit: PAGE_SIZE,
        ...(filterClient && { cu: filterClient }),
        ...(filterProduct && { producto: filterProduct }),
        ...(filterTrader && { trader: filterTrader }),
        ...Object.fromEntries(Object.entries(filterHierarchy).filter(([, value]) => value)),
        ...(search && { search }),
      });
      const res = await fetch("/api/operations?" + params.toString(), { signal: controller.signal });
      if (!res.ok) return;
      const d = await res.json();
      if (controller.signal.aborted || requestId !== serverRequestIdRef.current) return;
      setServerOps(d.operations || []);
      setServerTotal(d.total || 0);
      setServerPages(d.pages || 1);
      setServerStats(d.stats || { volumenTotal: 0, spreadPromedio: 0, clientesUnicos: 0 });
    } catch (e) {
      if (e.name !== "AbortError" && requestId === serverRequestIdRef.current) console.warn("[HE] ops:", e.message);
    } finally {
      if (!controller.signal.aborted && requestId === serverRequestIdRef.current) setServerLoading(false);
    } };
    load();
    return () => {
      serverRequestIdRef.current += 1;
      controller.abort();
    };
  }, [isUploaded, filterClient, filterProduct, filterTrader, filterHierarchy, search, page, PAGE_SIZE]);

  // Demo mode: read from window.KYO.operations
  const allDemoOps = window.KYO.getVisibleOperations ? window.KYO.getVisibleOperations() : window.KYO.operations;
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const { PRODUCTS, TRADERS, fmt } = window.KYO;
  const bankHierarchy = window.KYO.getBankHierarchyConfig ? window.KYO.getBankHierarchyConfig() : [];
  const hierarchyColumns = bankHierarchy.filter(item => item.key !== "trader" && (filterHierarchy[item.key] || clients.some(client => String(client?.[item.key] || "").trim())));
  const hierarchyOptions = {};
  let hierarchyCandidates = filterTrader
    ? clients.filter(client => String(client?.trader || client?.stats?.mainTrader || "") === filterTrader)
    : clients;
  hierarchyColumns.forEach(item => {
    hierarchyOptions[item.key] = [...new Set(hierarchyCandidates.map(client => String(client?.[item.key] || "").trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    const selected = filterHierarchy[item.key];
    if (selected) hierarchyCandidates = hierarchyCandidates.filter(client => String(client?.[item.key] || "") === selected);
  });
  const opGridTemplate = `96px minmax(180px,1.2fr) 100px 90px 70px 110px 80px 80px 100px 90px 120px ${hierarchyColumns.map(() => "minmax(115px,.75fr)").join(" ")} 90px`;
  const opGridMinWidth = 1260 + hierarchyColumns.length * 125;

  const filteredDemo = useMemoOp(() => {
    if (isUploaded) return serverOps;
    let r = [...(allDemoOps || [])];
    if (search) {
      const s = search.toLowerCase();
      r = r.filter(o => (o.nombre + o.cu + o.ticket + o.producto).toLowerCase().includes(s));
    }
    if (filterClient) r = r.filter(o => o.cu === filterClient);
    if (filterProduct) r = r.filter(o => o.producto === filterProduct);
    if (filterTrader) r = r.filter(o => o.trader === filterTrader);
    Object.entries(filterHierarchy).forEach(([field, value]) => {
      if (value) r = r.filter(o => String(o?.[field] || "") === value);
    });
    r.sort((a, b) => {
      let va, vb;
      if (sortCol === "fecha") { va = a.fechaSort || a.fecha; vb = b.fechaSort || b.fecha; }
      else if (sortCol === "nombre") { va = a.nombre; vb = b.nombre; }
      else if (sortCol === "volumen") { va = a.volumenUSD; vb = b.volumenUSD; }
      else if (sortCol === "spread") { va = a.spread; vb = b.spread; }
      else { va = a[sortCol]; vb = b[sortCol]; }
      if (va < vb) return sortDir === "asc" ? -1 : 1;
      if (va > vb) return sortDir === "asc" ? 1 : -1;
      return 0;
    });
    return r;
  }, [isUploaded, serverOps, allDemoOps, search, filterClient, filterProduct, filterTrader, filterHierarchy, sortCol, sortDir]);

  const totalCount = isUploaded ? serverTotal : filteredDemo.length;
  const totalPages = isUploaded ? serverPages : Math.ceil(filteredDemo.length / PAGE_SIZE);
  const pageData = isUploaded ? serverOps : filteredDemo.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  // Stats
  const totalVol = isUploaded ? serverStats.volumenTotal : filteredDemo.reduce((s, o) => s + (o.volumenUSD || 0), 0);
  const avgSpread = isUploaded ? serverStats.spreadPromedio : (filteredDemo.length ? +(filteredDemo.reduce((s, o) => s + (o.spread || 0), 0) / filteredDemo.length).toFixed(1) : 0);
  const uniqueClients = isUploaded ? serverStats.clientesUnicos : new Set(filteredDemo.map(o => o.cu)).size;

  const toggleSort = (col) => {
    if (isUploaded) return; // server-side sorting not yet wired
    if (sortCol === col) setSortDir(d => d === "asc" ? "desc" : "asc");
    else { setSortCol(col); setSortDir("desc"); }
  };

  const SortHeader = ({ col, label, align }) => (
    <button onClick={() => toggleSort(col)} className="eyebrow" style={{
      fontSize: 10.5, textAlign: align || "left", display: "flex", alignItems: "center",
      gap: 3, justifyContent: align === "right" ? "flex-end" : "flex-start",
      cursor: isUploaded ? "default" : "pointer",
    }}>
      {label}
      {!isUploaded && sortCol === col && <Icon name={sortDir === "asc" ? "arrowUp" : "arrowDn"} size={11} strokeWidth={2} />}
    </button>
  );

  const isLoading = isUploaded ? serverLoading : !opsReady;

  const inner = (
    <>
      {!embedded && (
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 22, gap: 14 }}>
          <div>
            <div className="eyebrow">Operations Detail</div>
            <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Detalles de operaciones</h1>
            <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Registro completo de transacciones ejecutadas — datos del Excel.</p>
          </div>
          <div style={{ display: "flex", gap: 10 }}>
            <button onClick={() => navigate("data")} style={{
              display: "flex", alignItems: "center", gap: 7, padding: "10px 16px", borderRadius: 11, fontSize: 13, fontWeight: 700,
              color: "var(--blue)", background: "var(--blue-tint)", border: "1px solid var(--blue-soft)",
            }}>
              <Icon name="upload" size={15} strokeWidth={2} />Cargar Excel
            </button>
          </div>
        </div>
      )}

      {/* Summary bar */}
      <div className="card" style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 18, padding: "16px 24px", marginBottom: 18 }}>
        <Stat label="Operaciones" value={totalCount.toLocaleString()} sub={isUploaded ? (isLoading ? "cargando…" : "en filtro actual") : (opsReady ? "en filtro actual" : "cargando…")} />
        <Stat label="Volumen total" value={fmt.usd(totalVol)} />
        <Stat label="Spread promedio" value={avgSpread + " bps"} />
        <Stat label="Clientes únicos" value={uniqueClients} />
      </div>

      {/* Filters */}
      <div style={{ display: "flex", gap: 10, marginBottom: 16, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 9, background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, padding: "0 13px", flex: 1, maxWidth: 300 }}>
          <Icon name="search" size={16} style={{ color: "var(--muted)" }} />
          <input value={search} onChange={e => { setSearch(e.target.value); setPage(0); }} placeholder="Buscar operación, ticket o CU…" style={{ border: "none", outline: "none", fontSize: 13.5, width: "100%", background: "transparent", height: 40 }} />
        </div>
        <select value={filterClient} onChange={e => { setFilterClient(e.target.value); setPage(0); }} style={opSelStyle}>
          <option value="">Todos los clientes</option>
          {clients.map(c => <option key={c.cu} value={c.cu}>{c.name}</option>)}
        </select>
        <select value={filterProduct} onChange={e => { setFilterProduct(e.target.value); setPage(0); }} style={opSelStyle}>
          <option value="">Todos los productos</option>
          {(window.KYO.PRODUCTS || PRODUCTS || ["Spot","Forward","Swap"]).map(p => <option key={p} value={p}>{p}</option>)}
        </select>
        <select value={filterTrader} onChange={e => { setFilterTrader(e.target.value); setFilterHierarchy({}); setPage(0); }} style={opSelStyle}>
          <option value="">Todos los traders</option>
          {(window.KYO.TRADERS || TRADERS || []).map(t => <option key={t} value={t}>{t}</option>)}
        </select>
        {hierarchyColumns.map(item => (
          <select key={item.key} value={filterHierarchy[item.key] || ""} onChange={e => { const value = e.target.value; const index = hierarchyColumns.findIndex(column => column.key === item.key); setFilterHierarchy(prev => { const next = { ...prev }; if (value) next[item.key] = value; else delete next[item.key]; hierarchyColumns.slice(index + 1).forEach(column => delete next[column.key]); return next; }); setPage(0); }} style={opSelStyle}>
            <option value="">Todos · {item.label}</option>
            {(hierarchyOptions[item.key] || []).map(value => <option key={value} value={value}>{value}</option>)}
          </select>
        ))}
      </div>

      {/* Loading spinner */}
      {isLoading && (
        <div className="card" style={{ padding: "48px 20px", textAlign: "center", color: "var(--muted)" }}>
          <div className="spin" style={{
            width: 26, height: 26, margin: "0 auto 14px", borderRadius: "50%",
            border: "3px solid var(--line)", borderTopColor: "var(--green)",
          }} />
          <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } } .spin { animation: spin .8s linear infinite; }`}</style>
          <div style={{ fontSize: 14, fontWeight: 600 }}>
            Cargando {window.KYO.operationsCount ? window.KYO.operationsCount.toLocaleString() + " " : ""}operaciones…
          </div>
          {isUploaded && <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 6 }}>Los datos vienen del Excel precargado — primera carga lista en segundos.</div>}
        </div>
      )}

      {/* Table */}
      {!isLoading && <div className="card" style={{ overflowX: "auto" }}>
        <div style={{ display: "grid", gridTemplateColumns: opGridTemplate, minWidth: opGridMinWidth, padding: "12px 16px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)", gap: 8 }}>
          <SortHeader col="fecha" label="Fecha" />
          <SortHeader col="nombre" label="Cliente" />
          <span className="eyebrow" style={{ fontSize: 10.5 }}>CU</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Producto</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Tipo</span>
          <SortHeader col="volumen" label="Volumen" align="right" />
          <SortHeader col="spread" label="Spread" align="right" />
          <span className="eyebrow" style={{ fontSize: 10.5 }}>TC</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Canal</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Ticket</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Trader</span>
          {hierarchyColumns.map(item => <span key={item.key} className="eyebrow" style={{ fontSize: 10.5 }}>{item.label}</span>)}
          <span className="eyebrow" style={{ fontSize: 10.5 }}>ROF PEN</span>
        </div>
        {pageData.length === 0 ? (
          <div style={{ padding: "40px 20px", textAlign: "center", color: "var(--muted)" }}>
            <div style={{ fontSize: 14 }}>No hay operaciones con estos filtros</div>
          </div>
        ) : pageData.map((op, i) => (
          <div key={(op.ticket || op.fecha || i) + ":" + i} style={{
            display: "grid", gridTemplateColumns: opGridTemplate, minWidth: opGridMinWidth,
            alignItems: "center", padding: "10px 16px", gap: 8,
            borderBottom: i < pageData.length - 1 ? "1px solid var(--line-2)" : "none", transition: "background .1s",
          }}
            onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"}
            onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
            <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{fmt.date(op.fecha)}</span>
            <button onClick={() => op.cu && navigate("clients", { cu: op.cu })} style={{ fontSize: 13, fontWeight: 600, color: "var(--ink-2)", textAlign: "left", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{op.nombre}</button>
            <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{op.cu}</span>
            <span style={{ fontSize: 12.5, fontWeight: 500 }}>{op.producto}</span>
            <span style={{ fontSize: 12.5, color: "var(--muted)" }}>{op.tipo}</span>
            <span className="mono" style={{ fontSize: 12.5, fontWeight: 600, textAlign: "right" }}>{fmt.usd(op.volumenUSD || 0)}</span>
            <span className="mono" style={{ fontSize: 12.5, fontWeight: 600, textAlign: "right", color: "var(--ink)" }}>{op.spread != null ? op.spread + " bps" : "—"}</span>
            <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{op.usd_pen ? Number(op.usd_pen).toFixed(4) : "—"}</span>
            <span style={{ fontSize: 11, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{op.canal || "—"}</span>
            <span className="mono" style={{ fontSize: 11, color: op.ticket && op.ticket !== "0" ? "var(--ink-2)" : "var(--muted-2)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{op.ticket && op.ticket !== "0" ? op.ticket : "—"}</span>
            <span style={{ fontSize: 12, color: "var(--muted)" }}>{op.trader}</span>
            {hierarchyColumns.map(item => <span key={item.key} style={{ fontSize: 11.5, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={op[item.key] || ""}>{op[item.key] || "—"}</span>)}
            <span className="mono" style={{ fontSize: 11, color: "var(--green-700)", fontWeight: 600 }}>{opRofPen(op) != null ? fmt.sol(opRofPen(op)) : "—"}</span>
          </div>
        ))}
      </div>}

      {/* Pagination */}
      {!isLoading && totalPages > 1 && (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 12, marginTop: 16, fontSize: 13 }}>
          <button onClick={() => setPage(0)} disabled={page === 0}
            style={{ padding: "7px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 600, color: page === 0 ? "var(--muted-2)" : "var(--ink-2)" }}>
            «
          </button>
          <button onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontWeight: 600, color: page === 0 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronL" size={14} strokeWidth={2} />
          </button>
          <span style={{ color: "var(--muted)" }}>
            Página {page + 1} de {totalPages}
            <span style={{ color: "var(--muted-2)", marginLeft: 8, fontSize: 12 }}>· {totalCount.toLocaleString()} registros</span>
          </span>
          <button onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontWeight: 600, color: page >= totalPages - 1 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronR" size={14} strokeWidth={2} />
          </button>
          <button onClick={() => setPage(totalPages - 1)} disabled={page >= totalPages - 1}
            style={{ padding: "7px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 12, fontWeight: 600, color: page >= totalPages - 1 ? "var(--muted-2)" : "var(--ink-2)" }}>
            »
          </button>
        </div>
      )}
    </>
  );
  return embedded ? inner : (
    <div className="fade-up" style={{ maxWidth: 1260, margin: "0 auto" }}>{inner}</div>
  );
}

const opSelStyle = { height: 40, padding: "0 14px", borderRadius: 11, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13.5, fontWeight: 600, fontFamily: "var(--font)", color: "var(--ink-2)" };

Object.assign(window, { OperationsView });
