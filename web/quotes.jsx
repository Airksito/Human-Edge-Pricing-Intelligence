// quotes.jsx — Unified Cotizaciones page: SQLite-persisted capture (Notas IA +
// form) merged with the Excel/demo book, estado tracking and TC + spread juntos.
const { useState: useStateQ, useMemo: useMemoQ, useCallback: useCbQ, useEffect: useEffectQ } = React;

/* ---- helpers ---- */
/* Fecha estándar Human Edge: "25-Jun-2026" (delega en el formateador global). */
function qShortDate(value) {
  return (window.KYO && window.KYO.fmt && window.KYO.fmt.date)
    ? window.KYO.fmt.date(value)
    : (String(value || "") || "—");
}

/* SQLite row → table row shape (the in-memory Excel/demo quotes already use it). */
function mapDbQuote(row) {
  return {
    id: row.id,
    date: qShortDate(row.fecha),
    fecha: row.fecha,
    product: row.producto || "Spot",
    pair: row.moneda || "USD/PEN",
    tipo: normalizeQuoteTipo(row.tipo || "Compra"),
    volumeUSD: Number(row.volumen_usd) || 0,
    spreadQuoted: row.spread != null && row.spread !== "" ? Number(row.spread) : null,
    tc: row.tc != null && row.tc !== "" ? Number(row.tc) : null,
    trader: row.trader || "",
    status: row.estado || "Pendiente",
    cu: row.cu || "",
    clientName: row.cliente || "—",
    source: row.source || "manual",
    persisted: true,
  };
}

/* Deterministic fallback: scan the raw text for a roster client name. Robust
   to the 4B model confusing the competitor bank with the client. */
function resolveClientInText(rawText, clients) {
  const t = " " + String(rawText || "").toLowerCase() + " ";
  let best = null, bestLen = 0;
  clients.forEach(c => {
    const name = String(c.name || "").toLowerCase();
    if (name.length >= 4 && t.includes(name) && name.length > bestLen) { best = c; bestLen = name.length; }
    else {
      const first = name.split(/\s+/)[0];
      if (first.length >= 4 && new RegExp("\\b" + first.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b").test(t) && first.length > bestLen) {
        best = c; bestLen = first.length;
      }
    }
  });
  return best;
}

/* Fuzzy-match the client name the AI extracted against the roster. */
function resolveClientByName(nameText, clients) {
  const t = String(nameText || "").trim().toLowerCase();
  if (!t) return null;
  let best = null, bestScore = 0;
  clients.forEach(c => {
    const n = String(c.name || "").toLowerCase();
    let score = 0;
    if (n === t) score = 100;
    else if (n.startsWith(t) || t.startsWith(n)) score = 80;
    else if (n.includes(t) || t.includes(n)) score = 60;
    else {
      const toks = t.split(/\s+/).filter(tok => tok.length >= 3);
      const hits = toks.filter(tok => n.includes(tok)).length;
      if (hits) score = 30 + hits * 12;
    }
    if (score > bestScore) { bestScore = score; best = c; }
  });
  return bestScore >= 42 ? best : null;
}

const Q_STATUS_OPTIONS = ["Pendiente", "Aceptada", "Rechazada", "Negociada"];
const Q_STATUS_COLORS = {
  Pendiente: "var(--negotiate)", Aceptada: "var(--accept)", Rechazada: "var(--reject)",
  Negociada: "#6B5BD2", "En negociación": "#6B5BD2",
};
const Q_SOURCE_STYLE = {
  chat: { label: "IA", color: "var(--blue)" },
  manual: { label: "Manual", color: "var(--muted)" },
  simulator: { label: "Simulador", color: "var(--gold-600)" },
  excel: { label: "Excel", color: "var(--green-700)" },
};

function normalizeQuoteTipo(value) {
  const s = String(value || "").trim().toLowerCase();
  if (s.startsWith("v")) return "Venta";
  return "Compra";
}

function uniqueOptions(values, normalizer = v => String(v || "").trim()) {
  const seen = new Set();
  const out = [];
  (values || []).forEach(v => {
    const label = normalizer(v);
    const key = label.toLowerCase();
    if (label && !seen.has(key)) {
      seen.add(key);
      out.push(label);
    }
  });
  return out;
}

function quotesCacheKey() {
  const mode = window.KYO?.dataStore?.mode || localStorage.getItem("kyo_data_mode") || "demo";
  const filename = window.KYO?.dataStore?.filename || localStorage.getItem("kyo_data_filename") || "demo";
  return "kyo_quotes_cache:" + mode + ":" + filename;
}

function loadQuotesCache() {
  try {
    const raw = JSON.parse(localStorage.getItem(quotesCacheKey()) || "null");
    return Array.isArray(raw?.quotes) ? raw.quotes : [];
  } catch (e) { return []; }
}

function saveQuotesCache(quotes) {
  try {
    localStorage.setItem(quotesCacheKey(), JSON.stringify({ savedAt: new Date().toISOString(), quotes: quotes || [] }));
  } catch (e) { /* cache skip */ }
}

/* Fila en forma de tabla (mapDbQuote) → fila en forma de BD/caché. */
function quoteToCacheRow(x) {
  return {
    id: x.id, fecha: x.fecha, cu: x.cu, cliente: x.clientName, producto: x.product, moneda: x.pair,
    tipo: x.tipo, volumen_usd: x.volumeUSD, spread: x.spreadQuoted, tc: x.tc, estado: x.status,
    trader: x.trader, source: x.source,
  };
}

/* =========== Notas IA — global quick capture =========== */
/* "Alicorp me rechazó spot a 3.71, 2M, se fue con BCP" → la IA detecta el
   cliente + campos → tarjeta editable → confirmar → SQLite. */
function GlobalQuoteCapture({ clients, onSaved }) {
  const { PRODUCTS, TIPO, fmt, fx } = window.KYO;
  const productOptions = uniqueOptions(PRODUCTS);
  const tipoOptions = uniqueOptions(TIPO, normalizeQuoteTipo);
  const [text, setText] = useStateQ("");
  const [busy, setBusy] = useStateQ(false);
  const [saving, setSaving] = useStateQ(false);
  const [draft, setDraft] = useStateQ(null);
  const [error, setError] = useStateQ("");
  const GUIDE = "Ej.: Alicorp me rechazó spot a 3.715, volumen 2M, se fue con BCP a 13 bps";

  const parse = async () => {
    if (!text.trim()) return;
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/quotes/parse", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
      const d = await r.json();
      const f = (d && d.fields) || {};
      // El texto crudo manda: si el roster aparece en la frase, ese es el
      // cliente aunque el modelo haya devuelto otro (p.ej. el banco competidor).
      const match = resolveClientInText(text, clients) || resolveClientByName(f.cliente, clients);
      setDraft({
        cu: match ? match.cu : "",
        cliente: match ? match.name : (f.cliente || ""),
        producto: f.producto || "Spot",
        tipo: normalizeQuoteTipo(f.tipo || "Compra"),
        moneda: f.moneda || (match ? match.pair : "USD/PEN"),
        volumen_usd: f.volumen_usd || "",
        spread: f.spread || "",
        tc: f.tc || "",
        estado: f.estado || "Rechazada",
        motivo_rechazo: f.motivo_rechazo || "",
        spread_competidor: f.spread_competidor || "",
        contraoferta: f.contraoferta || "",
        notas: f.notas || "",
        _matched: !!match,
      });
    } catch (e) {
      setError("No se pudo procesar el texto. ¿Está corriendo la IA local?");
    }
    setBusy(false);
  };

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    setError("");
    try {
      const selected = clients.find(c => c.cu === draft.cu);
      const payload = fx.completeQuote({
        ...draft,
        tipo: normalizeQuoteTipo(draft.tipo),
        cliente: selected ? selected.name : draft.cliente,
        trader: (selected && selected.stats?.mainTrader) || (window.KYO.currentTraderName ? window.KYO.currentTraderName() : "") || window.KYO.user?.name || "",
        canal: "Mesa de dinero",
        source: "chat",
      });
      delete payload._matched;
      const r = await fetch("/api/quotes", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const d = await r.json();
      if (!d.ok) throw new Error(d.error || "No se pudo guardar.");
      setText(""); setDraft(null);
      if (onSaved) onSaved(d.quote);
    } catch (e) {
      setError(e.message || "No se pudo guardar.");
    }
    setSaving(false);
  };

  const field = (k, label, props = {}) => (
    <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11.5 }}>
      <span style={{ color: "var(--muted)", fontWeight: 600 }}>{label}</span>
      <input value={draft[k] ?? ""} onChange={e => setDraft(d => ({ ...d, [k]: e.target.value }))} {...props}
        style={{ height: 34, padding: "0 10px", borderRadius: 8, border: "1px solid var(--line)", fontFamily: "var(--mono)", fontSize: 12.5, background: "var(--surface)" }} />
    </label>
  );
  const selectField = (k, label, options) => (
    <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11.5 }}>
      <span style={{ color: "var(--muted)", fontWeight: 600 }}>{label}</span>
      <select value={draft[k] ?? ""} onChange={e => setDraft(d => ({ ...d, [k]: e.target.value }))}
        style={{ height: 34, padding: "0 10px", borderRadius: 8, border: "1px solid var(--line)", fontFamily: "var(--font)", fontSize: 12.5, background: "var(--surface)" }}>
        {options.map(o => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );

  const impliedTc = draft && !draft.tc && draft.spread ? fx.impliedTc(parseFloat(draft.spread), draft.tipo) : null;
  const impliedSpread = draft && draft.tc && !draft.spread ? fx.impliedSpreadBps(parseFloat(draft.tc), draft.tipo) : null;

  return (
    <div className="card" style={{ padding: 22, marginBottom: 18, border: "1px solid var(--blue-soft)", background: "linear-gradient(135deg, color-mix(in srgb, var(--blue-tint) 55%, var(--surface)) 0%, var(--surface) 38%)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 9, marginBottom: 6 }}>
        <span style={{ width: 30, height: 30, borderRadius: 9, display: "grid", placeItems: "center", background: "var(--blue-tint)", color: "var(--blue)" }}>
          <Icon name="sparkles" size={16} strokeWidth={2} />
        </span>
        <h3 style={{ margin: 0, fontSize: 15.5, fontWeight: 800 }}>Notas IA — captura rápida de cotizaciones</h3>
      </div>
      <p style={{ margin: "0 0 12px", fontSize: 12.5, color: "var(--muted)" }}>
        Escribe la cotización en una línea (cliente, producto, TC o spread, volumen, qué pasó). Human Edge detecta el cliente, arma la tarjeta y tú confirmas antes de guardar.
      </p>
      <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
        <div style={{ position: "relative", flex: 1 }}>
          {!text && <div style={{ position: "absolute", top: 10, left: 12, right: 12, color: "var(--muted-2)", fontSize: 12.5, pointerEvents: "none", opacity: 0.7 }}>{GUIDE}</div>}
          <textarea value={text} onChange={e => setText(e.target.value)} rows={2}
            onKeyDown={e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) parse(); }}
            style={{ width: "100%", padding: "10px 12px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)", resize: "vertical" }} />
        </div>
        <button onClick={parse} disabled={busy || !text.trim()} style={{ height: 40, padding: "0 18px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "#fff", background: busy || !text.trim() ? "var(--muted-2)" : "var(--blue)", display: "flex", alignItems: "center", gap: 7, flexShrink: 0 }}>
          {busy ? <span className="spin"><Icon name="refresh" size={14} /></span> : <Icon name="sparkles" size={14} strokeWidth={2} />}
          {busy ? "Procesando…" : "Procesar con IA"}
        </button>
      </div>
      {error && <div style={{ marginTop: 10, padding: "9px 12px", borderRadius: 9, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12.5, fontWeight: 600 }}>{error}</div>}

      {draft && (
        <div className="fade-up" style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
            <div className="eyebrow" style={{ fontSize: 10 }}>Revisa y confirma</div>
            {draft._matched
              ? <span className="pill" style={{ fontSize: 10.5, padding: "2px 9px", background: "var(--green-soft)", color: "var(--green-700)" }}><Icon name="check" size={11} strokeWidth={2.5} />Cliente detectado</span>
              : <span className="pill" style={{ fontSize: 10.5, padding: "2px 9px", background: "var(--negotiate-soft)", color: "var(--negotiate)" }}>Selecciona el cliente</span>}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1.4fr 1fr 1fr 1fr", gap: 10, marginBottom: 10 }}>
            <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: 11.5 }}>
              <span style={{ color: "var(--muted)", fontWeight: 600 }}>Cliente</span>
              <select value={draft.cu} onChange={e => {
                const c = clients.find(x => x.cu === e.target.value);
                setDraft(d => ({ ...d, cu: e.target.value, cliente: c ? c.name : d.cliente, _matched: !!c }));
              }} style={{ height: 34, padding: "0 10px", borderRadius: 8, border: "1px solid var(--line)", fontFamily: "var(--font)", fontSize: 12.5, background: "var(--surface)" }}>
                <option value="">{draft.cliente ? `"${draft.cliente}" (sin match)` : "Seleccionar…"}</option>
                {clients.map(c => <option key={c.cu} value={c.cu}>{c.name} · {c.cu}</option>)}
              </select>
            </label>
            {selectField("producto", "Producto", productOptions)}
            {selectField("tipo", "Tipo", tipoOptions)}
            {selectField("estado", "Estado", ["Rechazada", "Aceptada", "Negociada", "Pendiente"])}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: 10, marginBottom: 10 }}>
            {field("volumen_usd", "Volumen USD", { placeholder: "2000000" })}
            {field("spread", "Spread (bps)", { placeholder: impliedSpread != null ? `≈ ${impliedSpread}` : "12" })}
            {field("tc", "TC cotizado", { placeholder: impliedTc != null ? `≈ ${fmt.tc(impliedTc)}` : "3.7150" })}
            {field("spread_competidor", "Spread competidor", { placeholder: "opcional" })}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 2fr", gap: 10 }}>
            {field("contraoferta", "Contraoferta (bps)", { placeholder: "opcional" })}
            {field("motivo_rechazo", "Motivo", { placeholder: "Precio, competencia…" })}
            {field("notas", "Notas", { placeholder: "Contexto adicional" })}
          </div>
          <div style={{ display: "flex", gap: 9, marginTop: 12 }}>
            <button onClick={save} disabled={saving} style={{ padding: "9px 18px", borderRadius: 9, fontSize: 13, fontWeight: 700, color: "#fff", background: saving ? "var(--muted-2)" : "var(--green)", display: "flex", alignItems: "center", gap: 7 }}>
              <Icon name="check" size={15} strokeWidth={2.5} />{saving ? "Guardando…" : "Guardar cotización"}
            </button>
            <button onClick={() => setDraft(null)} style={{ padding: "9px 14px", borderRadius: 9, fontSize: 12.5, fontWeight: 700, color: "var(--muted)", background: "var(--surface-2)", border: "1px solid var(--line)" }}>Descartar</button>
          </div>
        </div>
      )}
    </div>
  );
}

/* =========== QuotesView =========== */
function QuotesView({ navigate, viewParams = {} }) {
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const { PRODUCTS, TIPO, TRADERS, CHANNELS, fmt, fx } = window.KYO;
  const productOptions = useMemoQ(() => uniqueOptions(PRODUCTS), [PRODUCTS]);
  const tipoOptions = useMemoQ(() => uniqueOptions(TIPO, normalizeQuoteTipo), [TIPO]);
  const channelOptions = useMemoQ(() => uniqueOptions(CHANNELS), [CHANNELS]);
  const [section, setSection] = useStateQ(viewParams.section || "quotes");
  const [tab, setTab] = useStateQ(viewParams.tab || "all"); // all | accepted | rejected | negotiating
  const [memQuotes, setMemQuotes] = useStateQ(() => window.KYO.getVisibleQuotes ? window.KYO.getVisibleQuotes() : window.KYO.allQuotes);
  const [dbQuotes, setDbQuotes] = useStateQ(() => loadQuotesCache().map(mapDbQuote));
  const [search, setSearch] = useStateQ("");
  const [filterClient, setFilterClient] = usePersistentState("quotes.filterClient", "");
  const [filterProduct, setFilterProduct] = usePersistentState("quotes.filterProduct", "");
  // Multi-select months: array of "YYYY-MM" strings
  const [filterMonths, setFilterMonths] = useStateQ([]);
  const [showMonthPicker, setShowMonthPicker] = useStateQ(false);
  const [qPage, setQPage] = useStateQ(0);
  const Q_PAGE_SIZE = 100;
  const [showForm, setShowForm] = useStateQ(false);
  const [localStatus, setLocalStatus] = useStateQ({}); // demo/excel rows: status override en memoria
  const [editingQuote, setEditingQuote] = useStateQ(null); // cotización en edición (modal)
  const [confirmDelQuote, setConfirmDelQuote] = useStateQ(null); // cotización por eliminar (modal de confirmación)

  useEffectQ(() => {
    setSection(["quotes", "operations", "reports"].includes(viewParams.section) ? viewParams.section : "quotes");
    setTab(["all", "accepted", "rejected", "negotiating"].includes(viewParams.tab) ? viewParams.tab : "all");
  }, [viewParams.section, viewParams.tab]);

  const selectSection = next => navigate("quotes", { section: next, tab });
  const selectTab = next => navigate("quotes", { section, tab: next });

  const refetchDb = useCbQ(async () => {
    try {
      const d = await fetch("/api/quotes").then(r => r.json());
      const rows = Array.isArray(d) ? d : (Array.isArray(d.quotes) ? d.quotes : []);
      if (Array.isArray(rows)) {
        saveQuotesCache(rows);
        setDbQuotes(rows.map(mapDbQuote));
      }
    } catch (e) { console.warn("[HE] quotes db:", e.message); }
  }, []);
  useEffectQ(() => { refetchDb(); }, []);

  // Merged book: SQLite captures first (newest), then the Excel/demo history.
  const quotes = useMemoQ(() => {
    const allowed = new Set(clients.map(c => c.cu));
    const dbIds = new Set(dbQuotes.map(q => q.id));
    const visibleDb = dbQuotes.filter(q => !q.cu || allowed.has(q.cu));
    const mem = (memQuotes || []).filter(q => !dbIds.has(q.id)).map(q => localStatus[q.id] ? { ...q, status: localStatus[q.id] } : q);
    return [...visibleDb, ...mem];
  }, [dbQuotes, memQuotes, clients, localStatus]);

  const statusMatches = (q, key) => {
    const s = String(q.status || "");
    if (key === "accepted") return s === "Aceptada";
    if (key === "rejected") return s === "Rechazada";
    if (key === "negotiating") return s === "Negociada" || s === "En negociación";
    return true;
  };

  const tabs = [
    { id: "all", label: "Todas", count: quotes.length },
    { id: "accepted", label: "Aceptadas", count: quotes.filter(q => statusMatches(q, "accepted")).length },
    { id: "rejected", label: "Rechazadas", count: quotes.filter(q => statusMatches(q, "rejected")).length },
    { id: "negotiating", label: "En negociación", count: quotes.filter(q => statusMatches(q, "negotiating")).length },
  ];

  const reportCards = [
    {
      title: "Detalle nuevo de operaciones + cotizaciones rechazadas",
      desc: "Base consolidada para modelo: ejecutadas del Excel y cotizaciones capturadas, incluyendo rechazadas.",
      href: "/api/quotes/export?dataset=all",
      icon: "layers",
      meta: `${quotes.length} registros consolidados`,
    },
    {
      title: "Detalle de operaciones normal",
      desc: "Exporta solo las operaciones ejecutadas del Excel cargado, sin capturas manuales.",
      href: "/api/data/export?dataset=operations",
      icon: "database",
      meta: `${window.KYO.operationsCount || (window.KYO.operations || []).length || 0} operaciones`,
    },
    {
      title: "Solo cotizaciones rechazadas",
      desc: "Archivo enfocado en rechazos, motivos, contraofertas y spreads competidores.",
      href: "/api/quotes/export?dataset=rejected",
      icon: "x",
      meta: `${quotes.filter(q => statusMatches(q, "rejected")).length} rechazadas`,
    },
  ];

  // Derive available months from the quote pool for the picker
  const availableMonths = useMemoQ(() => {
    const set = new Set();
    quotes.forEach(q => {
      const f = q.fecha || q.date || "";
      if (/^\d{4}-\d{2}/.test(f)) set.add(f.slice(0, 7));
    });
    return [...set].sort().reverse(); // newest first
  }, [quotes]);

  const filtered = useMemoQ(() => {
    let r = quotes.filter(q => statusMatches(q, tab));
    if (search) {
      const s = search.toLowerCase();
      r = r.filter(q => ((q.clientName || "") + q.id + (q.product || "") + (q.trader || "")).toLowerCase().includes(s));
    }
    if (filterClient) r = r.filter(q => q.cu === filterClient);
    if (filterProduct) r = r.filter(q => q.product === filterProduct);
    if (filterMonths.length) {
      r = r.filter(q => {
        const f = q.fecha || q.date || "";
        const ym = f.slice(0, 7);
        return filterMonths.includes(ym);
      });
    }
    return r;
  }, [quotes, tab, search, filterClient, filterProduct, filterMonths]);

  const updateStatus = useCbQ(async (q, newStatus) => {
    if (q.persisted) {
      setDbQuotes(prev => prev.map(x => x.id === q.id ? { ...x, status: newStatus } : x));
      try {
        const d = await fetch("/api/quotes/update", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: q.id, changes: { estado: newStatus } }) }).then(r => r.json());
        if (d.quote) {
          setDbQuotes(prev => {
            const next = prev.map(x => x.id === q.id ? mapDbQuote(d.quote) : x);
            saveQuotesCache(next.map(quoteToCacheRow));
            return next;
          });
        }
      } catch (e) { console.warn("[HE] estado:", e.message); }
    } else {
      setLocalStatus(prev => ({ ...prev, [q.id]: newStatus }));
    }
  }, []);

  // Eliminar (solo cotizaciones persistidas en SQLite: manual / IA / simulador)
  const deleteQuote = useCbQ(async (q) => {
    setConfirmDelQuote(null);
    if (!q.persisted) return;
    setDbQuotes(prev => {
      const next = prev.filter(x => x.id !== q.id);
      saveQuotesCache(next.map(quoteToCacheRow));
      return next;
    });
    try {
      const d = await fetch("/api/quotes/delete", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: q.id }) }).then(r => r.json());
      if (!d.ok) throw new Error("No se pudo eliminar");
    } catch (e) { console.warn("[HE] eliminar cotización:", e.message); refetchDb(); }
  }, [refetchDb]);

  // Guardar edición completa de una cotización persistida
  const saveQuoteEdit = useCbQ(async (q, changes) => {
    const d = await fetch("/api/quotes/update", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: q.id, changes }) }).then(r => r.json());
    if (!d.ok || !d.quote) throw new Error(d.error || "No se pudo guardar la cotización");
    setDbQuotes(prev => {
      const next = prev.map(x => x.id === q.id ? mapDbQuote(d.quote) : x);
      saveQuotesCache(next.map(quoteToCacheRow));
      return next;
    });
  }, []);

  // ---- New quote form (persists to SQLite) ----
  const defaultTrader = (window.KYO.currentTraderName && window.KYO.currentTraderName()) || TRADERS[0] || "";
  const [form, setForm] = useStateQ({ clientCU: "", product: "Spot", tipo: "Compra", pair: "USD/PEN", spread: "", tc: "", volume: "", trader: defaultTrader, channel: "Mesa de dinero", estado: "Pendiente", notes: "", fecha: new Date().toISOString().slice(0, 10) }); // pair hardcoded USD/PEN
  const updateForm = (k, v) => setForm(prev => ({ ...prev, [k]: v }));
  const [savingForm, setSavingForm] = useStateQ(false);
  const [formError, setFormError] = useStateQ("");

  const handleAddQuote = useCbQ(async () => {
    const client = clients.find(c => c.cu === form.clientCU);
    setSavingForm(true);
    setFormError("");
    const payload = fx.completeQuote({
      cu: form.clientCU || null,
      cliente: client ? client.name : "Manual",
      producto: form.product, moneda: form.pair, tipo: normalizeQuoteTipo(form.tipo),
      volumen_usd: parseFloat(form.volume) || null,
      spread: form.spread === "" ? null : parseFloat(form.spread),
      tc: form.tc === "" ? null : parseFloat(form.tc),
      estado: form.estado, trader: form.trader, canal: form.channel,
      notas: form.notes, source: "manual",
      fecha: form.fecha || new Date().toISOString().slice(0, 10),
    });
    try {
      const resp = await fetch("/api/quotes", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const d = await resp.json();
      if (!resp.ok || !d.ok) throw new Error(d.error || d.detail || `Error ${resp.status}: no se pudo guardar`);
      if (d.quote) {
        setDbQuotes(prev => [mapDbQuote(d.quote), ...prev.filter(q => q.id !== d.quote.id)]);
        saveQuotesCache([d.quote, ...dbQuotes.map(q => ({
          id: q.id, fecha: q.fecha, cu: q.cu, cliente: q.clientName, producto: q.product, moneda: q.pair,
          tipo: q.tipo, volumen_usd: q.volumeUSD, spread: q.spreadQuoted, tc: q.tc, estado: q.status,
          trader: q.trader, canal: q.channel, motivo_rechazo: q.reason, notas: q.notes, source: q.source,
        })).filter(q => q.id !== d.quote.id)]);
      } else {
        await refetchDb();
      }
      setShowForm(false);
      setFormError("");
      setForm({ clientCU: "", product: "Spot", tipo: "Compra", pair: "USD/PEN", spread: "", tc: "", volume: "", trader: defaultTrader, channel: "Mesa de dinero", estado: "Pendiente", notes: "", fecha: new Date().toISOString().slice(0, 10) }); // pair siempre USD/PEN
    } catch (e) {
      console.warn("[HE] guardar cotización:", e.message);
      setFormError(e.message || "No se pudo guardar. Verifica que el servidor de Human Edge esté corriendo.");
    }
    setSavingForm(false);
  }, [form, clients, dbQuotes]);

  const formImpliedTc = !form.tc && form.spread ? fx.impliedTc(parseFloat(form.spread), form.tipo) : null;
  const formImpliedSpread = form.tc && !form.spread ? fx.impliedSpreadBps(parseFloat(form.tc), form.tipo) : null;

  return (
    <div className="fade-up" style={{ maxWidth: 1260, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", marginBottom: 18, gap: 14 }}>
        <div>
          <div className="eyebrow">Historial · Registro</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Cotizaciones y Operaciones</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Registro unificado: cotizaciones capturadas (IA + manual) y operaciones ejecutadas del libro.</p>
        </div>
        {section === "quotes" && (
          <div style={{ display: "flex", gap: 10 }}>
            <a href="/api/quotes/export" style={{ display: "flex", alignItems: "center", gap: 7, padding: "10px 14px", borderRadius: 11, fontSize: 13, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface)", border: "1px solid var(--line)" }}>
              <Icon name="download" size={15} strokeWidth={2} />Exportar
            </a>
            <button onClick={() => setShowForm(!showForm)} style={{
              display: "flex", alignItems: "center", gap: 7, padding: "10px 18px", borderRadius: 11, fontSize: 13.5, fontWeight: 700,
              color: showForm ? "var(--ink-2)" : "#fff", background: showForm ? "var(--surface-2)" : "var(--green)",
              border: showForm ? "1px solid var(--line)" : "none", boxShadow: showForm ? "none" : "0 4px 12px rgba(5,190,80,.25)",
            }}>
              <Icon name={showForm ? "x" : "plus"} size={15} strokeWidth={2.2} />{showForm ? "Cancelar" : "Registrar cotización"}
            </button>
          </div>
        )}
      </div>

      {/* Section tabs */}
      <div style={{ display: "flex", marginBottom: 22, borderBottom: "1px solid var(--line)" }}>
        {[
          { id: "quotes", label: "Cotizaciones", icon: "doc" },
          { id: "operations", label: "Operaciones", icon: "gauge" },
          { id: "reports", label: "Reportes", icon: "download" },
        ].map(s => (
          <button key={s.id} onClick={() => selectSection(s.id)} style={{
            display: "flex", alignItems: "center", gap: 8, padding: "11px 20px", background: "none",
            fontSize: 14, fontWeight: section === s.id ? 700 : 500,
            color: section === s.id ? "var(--green-700)" : "var(--muted)",
            borderBottom: section === s.id ? "2px solid var(--green)" : "2px solid transparent",
            marginBottom: -1,
          }}>
            <Icon name={s.icon} size={16} strokeWidth={section === s.id ? 2 : 1.7} />{s.label}
          </button>
        ))}
      </div>

      {section === "operations" ? <OperationsView navigate={navigate} embedded initialSearch={viewParams.search || ""} /> : section === "reports" ? (
        <div className="fade-up">
          <div className="card" style={{ padding: 22, marginBottom: 18 }}>
            <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 16, marginBottom: 18 }}>
              <div>
                <div className="eyebrow">Reportes</div>
                <h2 style={{ margin: "5px 0 4px", fontSize: 20, fontWeight: 800 }}>Exportaciones operativas</h2>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--muted)", lineHeight: 1.5 }}>
                  Descarga los tres cortes que alimentan control, seguimiento y reentrenamiento del modelo.
                </p>
              </div>
              <button onClick={() => refetchDb()} style={{ display: "flex", alignItems: "center", gap: 7, padding: "9px 13px", borderRadius: 10, fontSize: 12.5, fontWeight: 700, color: "var(--green-700)", background: "var(--green-soft)" }}>
                <Icon name="refresh" size={14} strokeWidth={2} />Actualizar conteos
              </button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 14 }}>
              {reportCards.map(card => (
                <a key={card.title} href={card.href} download className="card" style={{ padding: 18, border: "1px solid var(--line)", boxShadow: "none", textDecoration: "none", color: "inherit", display: "flex", flexDirection: "column", gap: 12 }}>
                  <span style={{ width: 38, height: 38, borderRadius: 10, display: "grid", placeItems: "center", background: "var(--green-tint)", color: "var(--green-700)" }}>
                    <Icon name={card.icon} size={18} strokeWidth={2} />
                  </span>
                  <div>
                    <h3 style={{ margin: "0 0 6px", fontSize: 15, fontWeight: 800, lineHeight: 1.25 }}>{card.title}</h3>
                    <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>{card.desc}</p>
                  </div>
                  <div style={{ marginTop: "auto", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, paddingTop: 6 }}>
                    <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{card.meta}</span>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 800, color: "var(--green-700)" }}>
                      Descargar <Icon name="download" size={13} strokeWidth={2.2} />
                    </span>
                  </div>
                </a>
              ))}
            </div>
          </div>
        </div>
      ) : <>
      {/* Notas IA — global capture */}
      <GlobalQuoteCapture clients={clients} onSaved={() => refetchDb()} />

      {/* Add form */}
      {showForm && (
        <div className="card fade-up" style={{ padding: 22, marginBottom: 18 }}>
          <h3 style={{ margin: "0 0 14px", fontSize: 15, fontWeight: 700 }}>Nueva cotización</h3>
          <div style={{ display: "grid", gridTemplateColumns: "1.5fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
            <QField label="Cliente">
              <select value={form.clientCU} onChange={e => updateForm("clientCU", e.target.value)} style={selStyle}>
                <option value="">Seleccionar…</option>
                {clients.map(c => <option key={c.cu} value={c.cu}>{c.name}</option>)}
              </select>
            </QField>
            <QField label="Producto">
              <select value={form.product} onChange={e => updateForm("product", e.target.value)} style={selStyle}>
                {productOptions.map(p => <option key={p}>{p}</option>)}
              </select>
            </QField>
            <QField label="Tipo">
              <select value={form.tipo} onChange={e => updateForm("tipo", e.target.value)} style={selStyle}>
                {tipoOptions.map(t => <option key={t} value={t}>{t}</option>)}
              </select>
            </QField>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
            <QField label="Spread (bps)">
              <input type="number" placeholder={formImpliedSpread != null ? `≈ ${formImpliedSpread}` : "12"} value={form.spread} onChange={e => updateForm("spread", e.target.value)} style={inpStyle} />
            </QField>
            <QField label="TC cotizado">
              <input type="number" step="0.0001" placeholder={formImpliedTc != null ? `≈ ${fmt.tc(formImpliedTc)}` : "3.7150"} value={form.tc} onChange={e => updateForm("tc", e.target.value)} style={inpStyle} />
            </QField>
            <QField label="Volumen USD">
              <input type="number" placeholder="2000000" value={form.volume} onChange={e => updateForm("volume", e.target.value)} style={inpStyle} />
            </QField>
            <QField label="Estado">
              <select value={form.estado} onChange={e => updateForm("estado", e.target.value)} style={selStyle}>
                {Q_STATUS_OPTIONS.map(s => <option key={s}>{s}</option>)}
              </select>
            </QField>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1.5fr", gap: 12, marginBottom: 14 }}>
            <QField label="Trader">
              <select value={form.trader} onChange={e => updateForm("trader", e.target.value)} style={selStyle}>
                {[...new Set([form.trader, ...TRADERS])].filter(Boolean).map(t => <option key={t}>{t}</option>)}
              </select>
            </QField>
            <QField label="Canal">
              <select value={form.channel} onChange={e => updateForm("channel", e.target.value)} style={selStyle}>
                {channelOptions.map(c => <option key={c}>{c}</option>)}
              </select>
            </QField>
            <QField label="Fecha">
              <input type="date" value={form.fecha} onChange={e => updateForm("fecha", e.target.value)} style={inpStyle} />
            </QField>
            <QField label="Notas">
              <input value={form.notes} onChange={e => updateForm("notes", e.target.value)} placeholder="Notas opcionales…" style={{ ...inpStyle, fontFamily: "var(--font)" }} />
            </QField>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <button onClick={handleAddQuote} disabled={savingForm} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 20px", borderRadius: 10, fontSize: 13.5, fontWeight: 700, color: "#fff", background: savingForm ? "var(--muted-2)" : "var(--green)", boxShadow: savingForm ? "none" : "0 4px 12px rgba(5,190,80,.25)", width: "fit-content" }}>
              <Icon name="check" size={16} strokeWidth={2.5} />{savingForm ? "Guardando…" : "Guardar cotización"}
            </button>
            {formError && (
              <div style={{ padding: "10px 14px", borderRadius: 9, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12.5, fontWeight: 600, display: "flex", alignItems: "center", gap: 8 }}>
                <Icon name="alert" size={14} strokeWidth={2.2} />{formError}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tabs */}
      <div style={{ display: "flex", gap: 4, marginBottom: 18, borderBottom: "1px solid var(--line)" }}>
        {tabs.map(t => (
          <button key={t.id} onClick={() => selectTab(t.id)} style={{
            display: "flex", alignItems: "center", gap: 7, padding: "11px 16px", fontSize: 13.5,
            fontWeight: tab === t.id ? 700 : 500, color: tab === t.id ? "var(--green-700)" : "var(--muted)",
            borderBottom: tab === t.id ? "2px solid var(--green)" : "2px solid transparent", marginBottom: -1,
          }}>
            {t.label}
            <span className="pill mono" style={{ fontSize: 10, padding: "2px 7px", background: tab === t.id ? "var(--green-soft)" : "var(--surface-3)", color: tab === t.id ? "var(--green-700)" : "var(--muted)" }}>{t.count}</span>
          </button>
        ))}
      </div>

      {/* Filters */}
      <div style={{ display: "flex", gap: 10, marginBottom: 16, flexWrap: "wrap", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 9, background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 11, padding: "0 13px", flex: 1, maxWidth: 300 }}>
          <Icon name="search" size={16} style={{ color: "var(--muted)" }} />
          <input value={search} onChange={e => { setSearch(e.target.value); setQPage(0); }} placeholder="Buscar cotización…" style={{ border: "none", outline: "none", fontSize: 13.5, width: "100%", background: "transparent", height: 40 }} />
        </div>
        <select value={filterClient} onChange={e => { setFilterClient(e.target.value); setQPage(0); }} style={{ ...selStyle, width: "auto", height: 40 }}>
          <option value="">Todos los clientes</option>
          {clients.map(c => <option key={c.cu} value={c.cu}>{c.name}</option>)}
        </select>
        <select value={filterProduct} onChange={e => { setFilterProduct(e.target.value); setQPage(0); }} style={{ ...selStyle, width: "auto", height: 40 }}>
          <option value="">Todos los productos</option>
          {productOptions.map(p => <option key={p} value={p}>{p}</option>)}
        </select>
        {/* Multi-month picker */}
        <div style={{ position: "relative" }}>
          <button onClick={() => setShowMonthPicker(v => !v)} style={{
            height: 40, padding: "0 14px", borderRadius: 11, border: "1px solid " + (filterMonths.length ? "var(--blue)" : "var(--line)"),
            background: filterMonths.length ? "var(--blue-tint)" : "var(--surface)", fontSize: 13, fontWeight: 600,
            color: filterMonths.length ? "var(--blue)" : "var(--ink-2)", display: "flex", alignItems: "center", gap: 7,
          }}>
            <Icon name="calendar" size={14} strokeWidth={2} />
            {filterMonths.length ? filterMonths.length + " mes" + (filterMonths.length > 1 ? "es" : "") : "Todos los meses"}
            {filterMonths.length > 0 && (
              <span onClick={e => { e.stopPropagation(); setFilterMonths([]); setQPage(0); }}
                style={{ width: 16, height: 16, borderRadius: 99, background: "var(--blue)", color: "#fff", display: "grid", placeItems: "center", fontSize: 10, fontWeight: 700, cursor: "pointer" }}>×</span>
            )}
          </button>
          {showMonthPicker && (
            <div style={{
              position: "absolute", top: "calc(100% + 6px)", left: 0, zIndex: 999,
              background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 12,
              boxShadow: "var(--sh-2)", padding: "10px", minWidth: 200, maxHeight: 280, overflowY: "auto",
            }}>
              <div style={{ fontSize: 10.5, fontWeight: 700, color: "var(--muted)", marginBottom: 8, textTransform: "uppercase", letterSpacing: "0.05em" }}>Seleccionar meses</div>
              {availableMonths.length === 0 && <div style={{ fontSize: 12, color: "var(--muted-2)" }}>Sin datos de fecha</div>}
              {availableMonths.map(ym => {
                const on = filterMonths.includes(ym);
                const label = window.KYO.fmt.monthYear(ym);
                return (
                  <label key={ym} style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 4px", cursor: "pointer", borderRadius: 7, fontSize: 13 }}
                    onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"}
                    onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
                    <input type="checkbox" checked={on} onChange={() => {
                      setFilterMonths(prev => on ? prev.filter(m => m !== ym) : [...prev, ym]);
                      setQPage(0);
                    }} style={{ accentColor: "var(--green)" }} />
                    <span style={{ textTransform: "capitalize" }}>{label}</span>
                  </label>
                );
              })}
            </div>
          )}
        </div>
        {(filterMonths.length || filterClient || filterProduct || search) && (
          <button onClick={() => { setFilterMonths([]); setFilterClient(""); setFilterProduct(""); setSearch(""); setQPage(0); }}
            style={{ height: 40, padding: "0 14px", borderRadius: 11, border: "1px solid var(--line)", background: "var(--surface-2)", fontSize: 12.5, fontWeight: 600, color: "var(--muted)" }}>
            Limpiar filtros
          </button>
        )}
      </div>

      {/* Table */}
      <div className="card" style={{ overflow: "hidden" }}>
        <div style={{ display: "grid", gridTemplateColumns: "96px 0.55fr 1.25fr 0.75fr 0.5fr 0.65fr 0.75fr 0.6fr 0.45fr 0.8fr 76px", padding: "12px 20px", borderBottom: "1px solid var(--line)", background: "var(--surface-2)", gap: 8 }}>
          {["Fecha", "Ticket", "Cliente", "Producto", "Tipo", "Volumen", "Spread · TC", "Trader", "Origen", "Estado", ""].map((h, i) => (
            <span key={i} className="eyebrow" style={{ fontSize: 10.5, textAlign: i === 5 || i === 6 ? "right" : i === 10 ? "center" : "left" }}>{h}</span>
          ))}
        </div>
        {filtered.length === 0 ? (
          <div style={{ padding: "40px 20px", textAlign: "center", color: "var(--muted)" }}>
            <div style={{ fontSize: 14 }}>No hay cotizaciones con estos filtros</div>
          </div>
        ) : filtered.slice(qPage * Q_PAGE_SIZE, (qPage + 1) * Q_PAGE_SIZE).map((q, i) => {
          const src = Q_SOURCE_STYLE[q.source] || (q.persisted ? Q_SOURCE_STYLE.manual : Q_SOURCE_STYLE.excel);
          return (
            <div key={q.id + ":" + i} style={{ display: "grid", gridTemplateColumns: "96px 0.55fr 1.25fr 0.75fr 0.5fr 0.65fr 0.75fr 0.6fr 0.45fr 0.8fr 76px", alignItems: "center", padding: "12px 20px", gap: 8, borderBottom: i < Math.min(filtered.length, Q_PAGE_SIZE) - 1 ? "1px solid var(--line-2)" : "none", transition: "background .1s" }}
              onMouseEnter={e => e.currentTarget.style.background = "var(--surface-2)"}
              onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
              <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{qShortDate(q.fecha || q.date)}</span>
              <span className="mono" style={{ fontSize: 11, color: !q.persisted && q.id && q.id !== "0" ? "var(--ink-2)" : "var(--muted-2)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{!q.persisted && q.id && q.id !== "0" ? q.id : "—"}</span>
              <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
                <button onClick={() => q.cu && navigate("clients", { cu: q.cu })} style={{ fontSize: 13, fontWeight: 700, color: "var(--ink-2)", textAlign: "left", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{q.clientName}</button>
                {q.cu && <span className="mono" style={{ fontSize: 10.5, color: "var(--muted-2)", flexShrink: 0 }}>{q.cu}</span>}
              </div>
              <span style={{ fontSize: 12.5, fontWeight: 600 }}>{q.product}</span>
              <span style={{ fontSize: 12.5, color: "var(--muted)" }}>{normalizeQuoteTipo(q.tipo)}</span>
              <span className="mono" style={{ fontSize: 12.5, textAlign: "right" }}>{q.volumeUSD ? fmt.usd(q.volumeUSD) : "—"}</span>
              <div style={{ textAlign: "right" }}>
                <SpreadTcCell spreadBps={q.spreadQuoted} tc={q.tc} tipo={normalizeQuoteTipo(q.tipo)} />
              </div>
              <span style={{ fontSize: 12, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{q.trader}</span>
              <span className="pill" style={{ fontSize: 10, padding: "2px 8px", background: "color-mix(in srgb," + src.color + " 10%, #fff)", color: src.color, justifySelf: "start" }}>{src.label}</span>
              <div>
                <select value={Q_STATUS_OPTIONS.includes(q.status) ? q.status : (q.status === "En negociación" ? "Negociada" : "Pendiente")} onChange={e => updateStatus(q, e.target.value)} style={{
                  height: 30, padding: "0 8px", borderRadius: 8, fontSize: 12, fontWeight: 700,
                  border: "1px solid " + (Q_STATUS_COLORS[q.status] || "var(--line)") + "44",
                  color: Q_STATUS_COLORS[q.status] || "var(--muted)",
                  background: "color-mix(in srgb, " + (Q_STATUS_COLORS[q.status] || "var(--muted)") + " 8%, #fff)",
                  fontFamily: "var(--font)", cursor: "pointer", width: "100%",
                }}>
                  {Q_STATUS_OPTIONS.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              {/* Acciones: editar / eliminar (solo cotizaciones guardadas) */}
              <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 4 }}>
                {q.persisted ? (
                  <>
                    <button onClick={() => setEditingQuote(q)} title="Editar cotización" style={{ width: 26, height: 26, borderRadius: 7, display: "grid", placeItems: "center", color: "var(--blue)", background: "var(--blue-tint)", border: "1px solid color-mix(in srgb, var(--blue) 18%, #fff)" }}>
                      <Icon name="edit" size={13} strokeWidth={2} />
                    </button>
                    <button onClick={() => setConfirmDelQuote(q)} title="Eliminar cotización" style={{ width: 26, height: 26, borderRadius: 7, display: "grid", placeItems: "center", color: "var(--reject)", background: "var(--reject-soft)", border: "1px solid color-mix(in srgb, var(--reject) 16%, #fff)" }}>
                      <Icon name="trash" size={13} strokeWidth={2} />
                    </button>
                  </>
                ) : (
                  <span style={{ fontSize: 11, color: "var(--muted-2)" }} title="Las operaciones del libro Excel no se editan aquí">—</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
      {/* Pagination for cotizaciones */}
      {filtered.length > Q_PAGE_SIZE && (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 12, marginTop: 14, fontSize: 13 }}>
          <button onClick={() => setQPage(0)} disabled={qPage === 0}
            style={{ padding: "7px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontWeight: 600, color: qPage === 0 ? "var(--muted-2)" : "var(--ink-2)" }}>«</button>
          <button onClick={() => setQPage(p => Math.max(0, p - 1))} disabled={qPage === 0}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontWeight: 600, color: qPage === 0 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronL" size={14} strokeWidth={2} />
          </button>
          <span style={{ color: "var(--muted)" }}>
            Página {qPage + 1} de {Math.ceil(filtered.length / Q_PAGE_SIZE)}
            <span style={{ color: "var(--muted-2)", marginLeft: 8, fontSize: 12 }}>· {filtered.length.toLocaleString()} cotizaciones</span>
          </span>
          <button onClick={() => setQPage(p => Math.min(Math.ceil(filtered.length / Q_PAGE_SIZE) - 1, p + 1))} disabled={qPage >= Math.ceil(filtered.length / Q_PAGE_SIZE) - 1}
            style={{ padding: "8px 14px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontWeight: 600, color: qPage >= Math.ceil(filtered.length / Q_PAGE_SIZE) - 1 ? "var(--muted-2)" : "var(--ink-2)" }}>
            <Icon name="chevronR" size={14} strokeWidth={2} />
          </button>
          <button onClick={() => setQPage(Math.ceil(filtered.length / Q_PAGE_SIZE) - 1)} disabled={qPage >= Math.ceil(filtered.length / Q_PAGE_SIZE) - 1}
            style={{ padding: "7px 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontWeight: 600, color: qPage >= Math.ceil(filtered.length / Q_PAGE_SIZE) - 1 ? "var(--muted-2)" : "var(--ink-2)" }}>»</button>
        </div>
      )}
      {filtered.length <= Q_PAGE_SIZE && filtered.length > 0 && (
        <div style={{ textAlign: "center", padding: "10px", fontSize: 12, color: "var(--muted-2)" }}>
          {filtered.length.toLocaleString()} cotizaciones
        </div>
      )}
      {editingQuote && (
        <EditQuoteModal
          quote={editingQuote}
          clients={clients}
          productOptions={productOptions}
          tipoOptions={tipoOptions}
          channelOptions={channelOptions}
          traders={TRADERS}
          onClose={() => setEditingQuote(null)}
          onSave={(changes) => saveQuoteEdit(editingQuote, changes)}
        />
      )}
      {confirmDelQuote && (
        <DeleteQuoteModal
          quote={confirmDelQuote}
          onCancel={() => setConfirmDelQuote(null)}
          onConfirm={() => deleteQuote(confirmDelQuote)}
        />
      )}
      </>}
    </div>
  );
}

/* =========== Modal para editar una cotización guardada =========== */
function EditQuoteModal({ quote, clients, productOptions, tipoOptions, channelOptions, traders, onClose, onSave }) {
  const { fmt, fx } = window.KYO;
  const [f, setF] = useStateQ({
    cu: quote.cu || "",
    cliente: quote.clientName || "",
    producto: quote.product || "Spot",
    tipo: normalizeQuoteTipo(quote.tipo),
    moneda: quote.pair || "USD/PEN",
    volumen_usd: quote.volumeUSD || "",
    spread: quote.spreadQuoted ?? "",
    tc: quote.tc ?? "",
    estado: Q_STATUS_OPTIONS.includes(quote.status) ? quote.status : "Pendiente",
    trader: quote.trader || "",
    canal: "Mesa de dinero",
    motivo_rechazo: "",
    notas: "",
    fecha: (quote.fecha || "").slice(0, 10) || new Date().toISOString().slice(0, 10),
  });

  useEffectQ(() => {
    if (!quote.id || !quote.persisted) return;
    fetch(`/api/quotes/${quote.id}`)
      .then(r => r.json())
      .then(data => {
        if (data?.ok && data.quote) {
          setF(p => ({
            ...p,
            canal: data.quote.canal || p.canal,
            motivo_rechazo: data.quote.motivo_rechazo || p.motivo_rechazo,
            notas: data.quote.notas || p.notas,
          }));
        }
      })
      .catch(() => {});
  }, [quote.id]);
  const upd = (k, v) => setF(p => ({ ...p, [k]: v }));
  const [saving, setSaving] = useStateQ(false);
  const [err, setErr] = useStateQ("");

  const traderOpts = [...new Set([f.trader, ...(traders || [])])].filter(Boolean);
  const impliedTc = !f.tc && f.spread ? fx.impliedTc(parseFloat(f.spread), f.tipo) : null;
  const impliedSpread = f.tc && !f.spread ? fx.impliedSpreadBps(parseFloat(f.tc), f.tipo) : null;

  const save = async () => {
    setSaving(true); setErr("");
    const selected = clients.find(c => c.cu === f.cu);
    const changes = {
      cu: f.cu || null,
      cliente: selected ? selected.name : f.cliente,
      producto: f.producto, moneda: f.moneda, tipo: normalizeQuoteTipo(f.tipo),
      volumen_usd: f.volumen_usd === "" ? null : parseFloat(f.volumen_usd),
      spread: f.spread === "" ? null : parseFloat(f.spread),
      tc: f.tc === "" ? null : parseFloat(f.tc),
      estado: f.estado, trader: f.trader, canal: f.canal,
      motivo_rechazo: f.motivo_rechazo, notas: f.notas,
      fecha: f.fecha || undefined,
    };
    try { await onSave(changes); onClose(); }
    catch (e) { setErr(e.message || "No se pudo guardar."); }
    setSaving(false);
  };

  return ReactDOM.createPortal(
    <div onClick={onClose} style={{ position: "fixed", inset: 0, background: "rgba(15,23,42,.42)", zIndex: 1000, display: "grid", placeItems: "center", padding: 20 }}>
      <div onClick={e => e.stopPropagation()} className="card fade-up" style={{ width: "min(720px, 96vw)", maxHeight: "90vh", overflowY: "auto", padding: 24 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16, gap: 10 }}>
          <h3 style={{ margin: 0, fontSize: 17, fontWeight: 800, display: "flex", alignItems: "center", gap: 8 }}>
            <Icon name="edit" size={16} strokeWidth={2} style={{ color: "var(--blue)" }} />Editar cotización
          </h3>
          <button onClick={onClose} style={{ width: 30, height: 30, borderRadius: 8, display: "grid", placeItems: "center", color: "var(--muted)", background: "var(--surface-2)", border: "1px solid var(--line)" }}>
            <Icon name="x" size={15} strokeWidth={2.2} />
          </button>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1.5fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
          <QField label="Cliente">
            <select value={f.cu} onChange={e => { const c = clients.find(x => x.cu === e.target.value); upd("cu", e.target.value); if (c) upd("cliente", c.name); }} style={selStyle}>
              <option value="">{f.cliente ? f.cliente + " (sin match)" : "Seleccionar…"}</option>
              {clients.map(c => <option key={c.cu} value={c.cu}>{c.name} · {c.cu}</option>)}
            </select>
          </QField>
          <QField label="Producto">
            <select value={f.producto} onChange={e => upd("producto", e.target.value)} style={selStyle}>
              {productOptions.map(p => <option key={p}>{p}</option>)}
            </select>
          </QField>
          <QField label="Tipo">
            <select value={f.tipo} onChange={e => upd("tipo", e.target.value)} style={selStyle}>
              {tipoOptions.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
          </QField>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
          <QField label="Spread (bps)">
            <input type="number" placeholder={impliedSpread != null ? "≈ " + impliedSpread : "12"} value={f.spread} onChange={e => upd("spread", e.target.value)} style={inpStyle} />
          </QField>
          <QField label="TC cotizado">
            <input type="number" step="0.0001" placeholder={impliedTc != null ? "≈ " + fmt.tc(impliedTc) : "3.7150"} value={f.tc} onChange={e => upd("tc", e.target.value)} style={inpStyle} />
          </QField>
          <QField label="Volumen USD">
            <input type="number" placeholder="2000000" value={f.volumen_usd} onChange={e => upd("volumen_usd", e.target.value)} style={inpStyle} />
          </QField>
          <QField label="Estado">
            <select value={f.estado} onChange={e => upd("estado", e.target.value)} style={selStyle}>
              {Q_STATUS_OPTIONS.map(s => <option key={s}>{s}</option>)}
            </select>
          </QField>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
          <QField label="Trader">
            <select value={f.trader} onChange={e => upd("trader", e.target.value)} style={selStyle}>
              {traderOpts.map(t => <option key={t}>{t}</option>)}
            </select>
          </QField>
          <QField label="Canal">
            <select value={f.canal} onChange={e => upd("canal", e.target.value)} style={selStyle}>
              {channelOptions.map(c => <option key={c}>{c}</option>)}
            </select>
          </QField>
          <QField label="Fecha">
            <input type="date" value={f.fecha} onChange={e => upd("fecha", e.target.value)} style={inpStyle} />
          </QField>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1.6fr", gap: 12, marginBottom: 16 }}>
          <QField label="Motivo (rechazo)">
            <input value={f.motivo_rechazo} onChange={e => upd("motivo_rechazo", e.target.value)} placeholder="Precio, competencia…" style={{ ...inpStyle, fontFamily: "var(--font)" }} />
          </QField>
          <QField label="Notas">
            <input value={f.notas} onChange={e => upd("notas", e.target.value)} placeholder="Contexto adicional" style={{ ...inpStyle, fontFamily: "var(--font)" }} />
          </QField>
        </div>
        {err && <div style={{ padding: "9px 12px", borderRadius: 9, background: "var(--reject-soft)", color: "var(--reject)", fontSize: 12.5, fontWeight: 600, marginBottom: 12 }}>{err}</div>}
        <div style={{ display: "flex", gap: 10 }}>
          <button onClick={save} disabled={saving} style={{ display: "flex", alignItems: "center", gap: 7, padding: "10px 18px", borderRadius: 10, fontSize: 13.5, fontWeight: 700, color: "#fff", background: saving ? "var(--muted-2)" : "var(--green)" }}>
            <Icon name="check" size={15} strokeWidth={2.5} />{saving ? "Guardando…" : "Guardar cambios"}
          </button>
          <button onClick={onClose} style={{ padding: "10px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "var(--muted)", background: "var(--surface-2)", border: "1px solid var(--line)" }}>Cancelar</button>
        </div>
      </div>
    </div>,
    document.body
  );
}

/* =========== Modal de confirmación para eliminar una cotización =========== */
function DeleteQuoteModal({ quote, onCancel, onConfirm }) {
  const { fmt } = window.KYO;
  const [busy, setBusy] = useStateQ(false);
  const go = () => { setBusy(true); onConfirm(); };
  const rows = [
    ["Cliente", quote.clientName || "—"],
    ["Producto", quote.product + " · " + normalizeQuoteTipo(quote.tipo)],
    ["Volumen", quote.volumeUSD ? fmt.usd(quote.volumeUSD) : "—"],
    ["Estado", quote.status],
    ["Fecha", qShortDate(quote.fecha || quote.date)],
  ];
  return ReactDOM.createPortal(
    <div onClick={onCancel} style={{ position: "fixed", inset: 0, background: "rgba(15,23,42,.42)", zIndex: 1000, display: "grid", placeItems: "center", padding: 20 }}>
      <div onClick={e => e.stopPropagation()} className="card fade-up" style={{ width: "min(460px, 94vw)", padding: 24 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 11, marginBottom: 12 }}>
          <span style={{ width: 38, height: 38, borderRadius: 10, display: "grid", placeItems: "center", background: "var(--reject-soft)", color: "var(--reject)" }}><Icon name="trash" size={18} strokeWidth={2} /></span>
          <h3 style={{ margin: 0, fontSize: 17, fontWeight: 800 }}>Eliminar cotización</h3>
        </div>
        <p style={{ margin: "0 0 14px", fontSize: 13.5, color: "var(--ink-2)", lineHeight: 1.5 }}>
          ¿Seguro que quieres eliminar la cotización de <b>{quote.clientName || "—"}</b>? Esta acción no se puede deshacer.
        </p>
        <div style={{ padding: "12px 14px", borderRadius: 10, background: "var(--surface-2)", border: "1px solid var(--line)", marginBottom: 18, display: "flex", flexDirection: "column", gap: 6 }}>
          {rows.map(([k, v]) => (
            <div key={k} style={{ display: "flex", justifyContent: "space-between", gap: 12, fontSize: 12.5 }}>
              <span style={{ color: "var(--muted)", fontWeight: 600 }}>{k}</span>
              <span style={{ fontWeight: 700, color: "var(--ink-2)", textAlign: "right" }}>{v}</span>
            </div>
          ))}
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button onClick={go} disabled={busy} style={{ display: "flex", alignItems: "center", gap: 7, padding: "10px 18px", borderRadius: 10, fontSize: 13.5, fontWeight: 700, color: "#fff", background: busy ? "var(--muted-2)" : "var(--reject)" }}>
            <Icon name="trash" size={15} strokeWidth={2.2} />{busy ? "Eliminando…" : "Eliminar"}
          </button>
          <button onClick={onCancel} style={{ padding: "10px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "var(--muted)", background: "var(--surface-2)", border: "1px solid var(--line)" }}>Cancelar</button>
        </div>
      </div>
    </div>,
    document.body
  );
}

/* Helpers */
function QField({ label, children }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <label style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>{label}</label>
      {children}
    </div>
  );
}
const selStyle = { width: "100%", height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--font)", color: "var(--ink-2)" };
const inpStyle = { width: "100%", height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontFamily: "var(--mono)" };

Object.assign(window, { QuotesView, GlobalQuoteCapture, resolveClientByName, mapDbQuote });
