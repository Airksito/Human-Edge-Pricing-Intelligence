// operations.jsx — Detalles de operaciones (raw Excel-like data table)
const { useState: useStateOp, useMemo: useMemoOp, useEffect: useEffectOp } = React;

function OperationsView({ navigate, embedded }) {
  const store = window.KYO.dataStore;
  // Operations are loaded lazily (kept out of the initial state for speed). Pull
  // them in when this view mounts; re-render when they arrive.
  const [opsReady, setOpsReady] = useStateOp(
    !store || store.mode !== "uploaded" || store._opsLoaded
  );
  useEffectOp(() => {
    if (opsReady) return;
    let alive = true;
    store.loadOperations().then(() => { if (alive) setOpsReady(true); });
    return () => { alive = false; };
  }, [opsReady]);

  const operations = window.KYO.getVisibleOperations ? window.KYO.getVisibleOperations() : window.KYO.operations;
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const { PRODUCTS, TRADERS, fmt } = window.KYO;
  const [search, setSearch] = useStateOp("");
  const [filterClient, setFilterClient] = useStateOp("");
  const [filterProduct, setFilterProduct] = useStateOp("");
  const [filterTrader, setFilterTrader] = useStateOp("");
  const [sortCol, setSortCol] = useStateOp("fecha");
  const [sortDir, setSortDir] = useStateOp("desc");
  const [page, setPage] = useStateOp(0);
  const PAGE_SIZE = 30;

  const filtered = useMemoOp(() => {
    let r = [...operations];
    if (search) {
      const s = search.toLowerCase();
      r = r.filter(o => (o.nombre + o.cu + o.ticket + o.producto).toLowerCase().includes(s));
    }
    if (filterClient) r = r.filter(o => o.cu === filterClient);
    if (filterProduct) r = r.filter(o => o.producto === filterProduct);
    if (filterTrader) r = r.filter(o => o.trader === filterTrader);

    r.sort((a, b) => {
      let va, vb;
      if (sortCol === "fecha") { va = a.fechaSort; vb = b.fechaSort; }
      else if (sortCol === "nombre") { va = a.nombre; vb = b.nombre; }
      else if (sortCol === "volumen") { va = a.volumenUSD; vb = b.volumenUSD; }
      else if (sortCol === "spread") { va = a.spread; vb = b.spread; }
      else { va = a[sortCol]; vb = b[sortCol]; }
      if (va < vb) return sortDir === "asc" ? -1 : 1;
      if (va > vb) return sortDir === "asc" ? 1 : -1;
      return 0;
    });
    return r;
  }, [operations, search, filterClient, filterProduct, filterTrader, sortCol, sortDir]);

  const totalPages = Math.ceil(filtered.length / PAGE_SIZE);
  const pageData = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const toggleSort = (col) => {
    if (sortCol === col) setSortDir(d => d === "asc" ? "desc" : "asc");
    else { setSortCol(col); setSortDir("desc"); }
  };

  const SortHeader = ({ col, label, align }) => (
    <button onClick={() => toggleSort(col)} className="eyebrow" style={{
      fontSize: 10.5, textAlign: align || "left", display: "flex", alignItems: "center",
      gap: 3, justifyContent: align === "right" ? "flex-end" : "flex-start", cursor: "pointer",
    }}>
      {label}
      {sortCol === col && <Icon name={sortDir === "asc" ? "arrowUp" : "arrowDn"} size={11} strokeWidth={2} />}
    </button>
  );

  // Summary stats
  const totalVol = filtered.reduce((s, o) => s + o.volumenUSD, 0);
  const avgSpread = filtered.length > 0 ? +(filtered.reduce((s, o) => s + o.spread, 0) / filtered.length).toFixed(1) : 0;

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
        <Stat label="Operaciones" value={(opsReady ? filtered.length : (window.KYO.operationsCount || 0)).toLocaleString()} sub={opsReady ? "en filtro actual" : "cargando…"} />
        <Stat label="Volumen total" value={fmt.usd(totalVol)} />
        <Stat label="Spread promedio" value={avgSpread + " bps"} />
        <Stat label="Clientes únicos" value={new Set(filtered.map(o => o.cu)).size} />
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
          {PRODUCTS.map(p => <option key={p} value={p}>{p}</option>)}
        </select>
        <select value={filterTrader} onChange={e => { setFilterTrader(e.target.value); setPage(0); }} style={opSelStyle}>
          <option value="">Todos los traders</option>
          {TRADERS.map(t => <option key={t} value={t}>{t}</option>)}
        </select>
      </div>

      {/* Lazy-load state: operations stream in from /api/operations on demand */}
      {!opsReady && (
        <div className="card" style={{ padding: "48px 20px", textAlign: "center", color: "var(--muted)" }}>
          <div className="spin" style={{
            width: 26, height: 26, margin: "0 auto 14px", borderRadius: "50%",
            border: "3px solid var(--line)", borderTopColor: "var(--green)",
          }} />
          <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } } .spin { animation: spin .8s linear infinite; }`}</style>
          <div style={{ fontSize: 14, fontWeight: 600 }}>
            Cargando {window.KYO.operationsCount ? window.KYO.operationsCount.toLocaleString() + " " : ""}operaciones…
          </div>
        </div>
      )}

      {/* Table */}
      {opsReady && <div className="card" style={{ overflow: "hidden" }}>
        <div style={{ display: "grid", gridTemplateColumns: "72px 1.4fr 0.8fr 0.6fr 0.5fr 0.7fr 0.6fr 0.7fr 0.9fr 0.7fr", padding: "12px 16px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)", gap: 8 }}>
          <SortHeader col="fecha" label="Fecha" />
          <SortHeader col="nombre" label="Cliente" />
          <span className="eyebrow" style={{ fontSize: 10.5 }}>CU</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Producto</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Tipo</span>
          <SortHeader col="volumen" label="Volumen" align="right" />
          <SortHeader col="spread" label="Spread" align="right" />
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Canal</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Ticket</span>
          <span className="eyebrow" style={{ fontSize: 10.5 }}>Trader</span>
        </div>
        {pageData.length === 0 ? (
          <div style={{ padding: "40px 20px", textAlign: "center", color: "var(--muted)" }}>
            <div style={{ fontSize: 14 }}>No hay operaciones con estos filtros</div>
          </div>
        ) : pageData.map((op, i) => (
          <div key={op.id} style={{
            display: "grid", gridTemplateColumns: "72px 1.4fr 0.8fr 0.6fr 0.5fr 0.7fr 0.6fr 0.7fr 0.9fr 0.7fr",
            alignItems: "center", padding: "10px 16px", gap: 8,
            borderBottom: i < pageData.length - 1 ? "1px solid var(--line-2)" : "none", transition: "background .1s",
          }}
            onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"}
            onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
            <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{op.fecha}</span>
            <button onClick={() => navigate("clients", { cu: op.cu })} style={{ fontSize: 13, fontWeight: 600, color: "var(--ink-2)", textAlign: "left", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{op.nombre}</button>
            <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{op.cu}</span>
            <span style={{ fontSize: 12.5, fontWeight: 500 }}>{op.producto}</span>
            <span style={{ fontSize: 12.5, color: "var(--muted)" }}>{op.tipo}</span>
            <span className="mono" style={{ fontSize: 12.5, fontWeight: 600, textAlign: "right" }}>{fmt.usd(op.volumenUSD)}</span>
            <span className="mono" style={{ fontSize: 12.5, fontWeight: 600, textAlign: "right" }}>{op.spread}</span>
            <span style={{ fontSize: 12, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{op.canal}</span>
            <span className="mono" style={{ fontSize: 11, color: "var(--muted-2)" }}>{op.ticket}</span>
            <span style={{ fontSize: 12, color: "var(--muted)" }}>{op.trader}</span>
          </div>
        ))}
      </div>}

      {/* Pagination */}
      {opsReady && totalPages > 1 && (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 12, marginTop: 16, fontSize: 13 }}>
          <button onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontWeight: 600, color: page === 0 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronL" size={14} strokeWidth={2} />
          </button>
          <span style={{ color: "var(--muted)" }}>Página {page + 1} de {totalPages}</span>
          <button onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontWeight: 600, color: page >= totalPages - 1 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronR" size={14} strokeWidth={2} />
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
