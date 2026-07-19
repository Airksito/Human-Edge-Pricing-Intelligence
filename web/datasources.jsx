// datasources.jsx — Data Sources: Excel upload + rejected quotes management
const { useState: useStateDS, useRef: useRefDS, useCallback: useCbDS, useEffect: useEffectDS } = React;

/* Fila de /api/data/upload-history → forma que espera la lista de archivos. */
function historyRowToFile(row) {
  return {
    id: row.id,
    name: row.filename,
    date: window.KYO.fmt.date(row.uploaded_at),
    rows: row.rows || 0,
    status: row.status === "processed" ? "processed" : "error",
    message: row.message || null,
  };
}

const TX_SCHEMA_OPTIONS = [
  { value: "auto", label: "Auto" },
  { value: "empresa_corporativa", label: "Empresa / Corporativa" },
  { value: "banca_negocio", label: "Banca Negocio" },
];

function txSchemaLabel(schema) {
  if (schema === "banca_negocio") return "Banca Negocio";
  if (schema === "empresa_corporativa") return "Empresa / Corporativa";
  return "Auto";
}

function uploadSummary(filename, meta) {
  const detected = txSchemaLabel(meta && (meta.effective_schema || meta.detected_schema));
  const rows = Number(meta && meta.clean_rows || 0);
  const dropped = Number(meta && meta.dropped_non_md_channel || 0);
  const parts = [filename, detected];
  if (rows) parts.push(rows.toLocaleString() + " filas MD");
  if (dropped) parts.push(dropped.toLocaleString() + " fuera de MD");
  return parts.join(" · ");
}

function DataSourcesView({ navigate, viewParams = {} }) {
  const [activeTab, setActiveTab] = useStateDS(viewParams.tab || "transactions");
  const [dataMode, setDataMode] = useStateDS(window.KYO.dataStore.mode);
  const [uploadedFiles, setUploadedFiles] = useStateDS([]);
  const [rejectedFiles, setRejectedFiles] = useStateDS([]);
  const [intradayFiles, setIntradayFiles] = useStateDS([]);
  const [intradayStatus, setIntradayStatus] = useStateDS(null);
  const [historyLoaded, setHistoryLoaded] = useStateDS({ transactions: false, rejected: false, intraday: false });
  const [dragOver, setDragOver] = useStateDS(false);
  const [uploading, setUploading] = useStateDS(false);
  const [uploadSuccess, setUploadSuccess] = useStateDS(null);
  const [uploadError, setUploadError] = useStateDS(null);
  const [modelTraining, setModelTraining] = useStateDS(false);
  const [uploadSchema, setUploadSchema] = useStateDS("auto");
  const fileRef = useRefDS(null);
  const modelPollRef = useRefDS(null);

  useEffectDS(() => setActiveTab(["transactions", "rejected", "intraday"].includes(viewParams.tab) ? viewParams.tab : "transactions"), [viewParams.tab]);

  // Bitácora persistida en el servidor: sobrevive recargas (antes solo vivía
  // en el estado local de este componente, así que desaparecía al refrescar).
  useEffectDS(() => {
    if (historyLoaded[activeTab]) return;
    let cancelled = false;
    fetch("/api/data/upload-history?dataset=" + activeTab)
      .then(r => r.json())
      .then(d => {
        if (cancelled || !d.ok) return;
        const files = (d.items || []).map(historyRowToFile);
        if (activeTab === "transactions") setUploadedFiles(files);
        else if (activeTab === "rejected") setRejectedFiles(files);
        else setIntradayFiles(files);
        setHistoryLoaded(prev => ({ ...prev, [activeTab]: true }));
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [activeTab]);

  // Resumen de la serie intradía persistida (barras, días, rango de fechas).
  const refreshIntradayStatus = useCbDS(() => {
    fetch("/api/market/intraday/status").then(r => r.json())
      .then(d => { if (d.ok) setIntradayStatus(d); })
      .catch(() => {});
  }, []);
  useEffectDS(() => { if (activeTab === "intraday") refreshIntradayStatus(); }, [activeTab]);

  const startModelPolling = useCbDS(() => {
    setModelTraining(true);
    const poll = async () => {
      try {
        const r = await fetch("/api/data/model-status");
        const d = await r.json();
        if (d.status === "done" || d.status === "error") {
          clearInterval(modelPollRef.current);
          modelPollRef.current = null;
          setModelTraining(false);
          if (d.status === "done" && d.model) {
            window.KYO.dataStore.model = d.model;
            window.dispatchEvent(new CustomEvent("kyo:model-ready", { detail: d.model }));
          }
        }
      } catch (e) {
        clearInterval(modelPollRef.current);
        modelPollRef.current = null;
        setModelTraining(false);
      }
    };
    modelPollRef.current = setInterval(poll, 5000);
  }, []);

  useEffectDS(() => {
    return () => {
      if (modelPollRef.current) clearInterval(modelPollRef.current);
    };
  }, []);

  const tabs = [
    { id: "transactions", label: "Transacciones", icon: "database", desc: "Detalle de operaciones realizadas" },
    { id: "rejected", label: "Cotizaciones rechazadas", icon: "x", desc: "Registrar rechazos por cliente" },
    { id: "intraday", label: "Intradía Bloomberg", icon: "clock", desc: "Barras 1-min USD/PEN para el modelo de volatilidad" },
  ];

  const readFileBase64 = (file) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("No se pudo leer el archivo."));
    reader.onload = () => {
      const value = String(reader.result || "");
      resolve(value.includes(",") ? value.split(",")[1] : value);
    };
    reader.readAsDataURL(file);
  });

  const uploadTransactions = useCbDS(async (file) => {
    setUploading(true);
    setUploadSuccess(null);
    setUploadError(null);
    try {
      // El backend recibe el archivo (multipart) y lo procesa en segundo plano.
      const fd = new FormData();
      fd.append("file", file, file.name);
      fd.append("schema", uploadSchema);
      const resp = await fetch("/api/data/upload", { method: "POST", body: fd });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || data.error || "No se pudo procesar el archivo.");
      // Esperar a que el dataset esté listo (poll), luego aplicar el estado.
      let ready = null;
      for (let i = 0; i < 600; i++) {
        const st = await fetch("/api/data/upload-status").then(r => r.json()).catch(() => ({}));
        if (st.status === "ready") { ready = st; break; }
        if (st.status === "error") throw new Error(st.error || "No se pudo procesar el archivo.");
        await new Promise(r => setTimeout(r, 600));
      }
      if (!ready) throw new Error("El procesamiento tardó demasiado. Intenta de nuevo.");
      const state = await fetch("/api/data/state").then(r => r.json());
      window.KYO.dataStore.applyBackendState(state);
      const meta = state.meta || data.meta || {};
      // El libro nuevo puede traer un roster de clientes distinto: los insights
      // de TradeSense cacheados en localStorage son del archivo
      // ANTERIOR y no se invalidan solo por seguir en modo "uploaded".
      if (window.KYO.clearEngineCaches) window.KYO.clearEngineCaches();
      window.dispatchEvent(new CustomEvent("kyo:data-updated", { detail: state }));
      // El backend ya guardó esta subida en la bitácora (upload_history) al
      // procesar el archivo — releemos para que quede igual a un reload.
      fetch("/api/data/upload-history?dataset=transactions").then(r => r.json())
        .then(d => { if (d.ok) setUploadedFiles((d.items || []).map(historyRowToFile)); })
        .catch(() => {});
      setDataMode("uploaded");
      setUploadSuccess(uploadSummary(file.name, meta));
      setTimeout(() => setUploadSuccess(null), 3000);
      if (ready.model_status === "training") startModelPolling();
    } catch (err) {
      setUploadError(err.message || "Error procesando el archivo.");
    } finally {
      setUploading(false);
    }
  }, [uploadSchema, startModelPolling]);

  // Acepta varios archivos en un solo POST (backfill BQuant: un CSV por ventana
  // de ~140 días hábiles). El backend los valida por separado pero indexa todas
  // las barras en una sola transacción.
  const uploadIntraday = useCbDS(async (filesArr) => {
    setUploading(true);
    setUploadSuccess(null);
    setUploadError(null);
    try {
      const fd = new FormData();
      for (const f of filesArr) fd.append("files", f, f.name);
      const resp = await fetch("/api/market/intraday", { method: "POST", body: fd });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) throw new Error(data.detail || data.error || "No se pudo procesar el archivo.");
      const hist = await fetch("/api/data/upload-history?dataset=intraday").then(r => r.json()).catch(() => null);
      if (hist && hist.ok) setIntradayFiles((hist.items || []).map(historyRowToFile));
      refreshIntradayStatus();
      const label = filesArr.length === 1 ? filesArr[0].name : `${filesArr.length} archivos`;
      const extras = [
        data.filesFailed ? `${data.filesFailed} con error (ver Archivos cargados)` : null,
        ...(data.warnings || []),
      ].filter(Boolean).join(" · ");
      setUploadSuccess(`${label} · ${data.rows.toLocaleString()} barras · ${data.daysInFile} días con RV${extras ? " · " + extras : ""}`);
      setTimeout(() => setUploadSuccess(null), filesArr.length > 1 ? 8000 : 4000);
    } catch (err) {
      setUploadError(err.message || "Error procesando el archivo.");
    } finally {
      setUploading(false);
    }
  }, [refreshIntradayStatus]);

  const uploadRejected = useCbDS(async (file) => {
    setUploading(true);
    setUploadSuccess(null);
    setUploadError(null);
    try {
      const fd = new FormData();
      fd.append("file", file, file.name);
      const resp = await fetch("/api/quotes/import-rejected", { method: "POST", body: fd });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) throw new Error(data.detail || data.error || "No se pudo procesar el archivo.");
      // Persiste en la tabla `quotes` (independiente del libro de operaciones):
      // sobrevive aunque el detalle de Transacciones se reemplace después.
      const hist = await fetch("/api/data/upload-history?dataset=rejected").then(r => r.json()).catch(() => null);
      if (hist && hist.ok) setRejectedFiles((hist.items || []).map(historyRowToFile));
      setUploadSuccess(file.name + " · " + data.imported + " rechazos");
      setTimeout(() => setUploadSuccess(null), 3000);
    } catch (err) {
      setUploadError(err.message || "Error procesando el archivo.");
    } finally {
      setUploading(false);
    }
  }, []);

  // Recibe siempre la lista completa: Intradía la sube entera en un POST;
  // Transacciones y Rechazadas siguen siendo de un archivo por vez.
  const uploadForTab = useCbDS((filesArr) => {
    if (!filesArr.length) return;
    if (activeTab === "transactions") uploadTransactions(filesArr[0]);
    else if (activeTab === "rejected") uploadRejected(filesArr[0]);
    else uploadIntraday(filesArr);
  }, [activeTab, uploadTransactions, uploadRejected, uploadIntraday]);

  const handleDrop = useCbDS((e) => {
    e.preventDefault();
    setDragOver(false);
    uploadForTab(Array.from(e.dataTransfer?.files || []));
  }, [uploadForTab]);

  const handleFileSelect = useCbDS((e) => {
    uploadForTab(Array.from(e.target?.files || []));
    e.target.value = "";
  }, [uploadForTab]);

  const refreshHistory = useCbDS(async (dataset) => {
    const d = await fetch("/api/data/upload-history?dataset=" + dataset).then(r => r.json()).catch(() => null);
    if (!d || !d.ok) return;
    const files = (d.items || []).map(historyRowToFile);
    if (dataset === "transactions") setUploadedFiles(files);
    else if (dataset === "rejected") setRejectedFiles(files);
    else setIntradayFiles(files);
  }, []);

  const deleteHistoryFile = useCbDS(async (file) => {
    if (!file || !file.id) return;
    setUploadError(null);
    try {
      const d = await fetch("/api/data/upload-history/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: file.id }),
      }).then(r => r.json());
      if (!d.ok) throw new Error(d.error || "No se pudo eliminar el registro.");
      await refreshHistory(activeTab);
      setUploadSuccess("Registro eliminado");
      setTimeout(() => setUploadSuccess(null), 2200);
    } catch (e) {
      setUploadError(e.message || "No se pudo eliminar el registro.");
    }
  }, [activeTab, refreshHistory]);

  const useHistoryFile = useCbDS(async (file) => {
    if (activeTab === "rejected") {
      setUploadSuccess("Cotizaciones rechazadas disponibles en el registro.");
      setTimeout(() => navigate && navigate("quotes"), 450);
      return;
    }
    if (activeTab === "intraday") {
      setUploadSuccess("Las barras ya están persistidas — el modelo de volatilidad las usa automáticamente.");
      setTimeout(() => setUploadSuccess(null), 2600);
      return;
    }
    const activeName = window.KYO.dataStore.filename || localStorage.getItem("kyo_data_filename") || "";
    if (dataMode === "uploaded" && file && file.name === activeName) {
      try {
        const state = await fetch("/api/data/state").then(r => r.json());
        window.KYO.dataStore.applyBackendState(state);
        window.dispatchEvent(new CustomEvent("kyo:data-updated", { detail: state }));
        setUploadSuccess(file.name + " en uso");
        setTimeout(() => setUploadSuccess(null), 2200);
      } catch (e) {
        setUploadError("No se pudo aplicar el dataset activo.");
      }
      return;
    }
    setUploadError("Ese registro es histórico: para usarlo como dataset activo, vuelve a subir el archivo.");
  }, [activeTab, dataMode, navigate]);

  const currentFiles = activeTab === "transactions" ? uploadedFiles : activeTab === "rejected" ? rejectedFiles : intradayFiles;

  // Expected columns
  const txColumnsEmpresa = ["Fecha Laboral", "CU", "Nombre Cliente", "Producto", "Moneda", "Tipo Ope", "Volumen USD", "Spread", "Canal", "Ticket", "Trader"];
  const txColumnsNegocio = ["Fecha Laboral", "Nombre Cliente", "DOC / RUC", "CU", "Moneda", "Tipo Ope", "Canal", "Canal de Atención", "Ticket", "Spread", "Volumen USD", "ROF", "USD/PEN", "USD/PENTR", "DIV/USD", "DIV/USDTR", "Volumen DIV", "Trader", "Nivel 1", "Nivel 2", "Nivel 3", "Ejecutivo", "Cód Murex", "Num Ope", "Fecha CAM", "Hora", "Tipo Transacción"];
  const txColumns = uploadSchema === "banca_negocio" ? txColumnsNegocio : txColumnsEmpresa;
  const rejColumns = ["Fecha", "Hora", "CU", "Nombre Cliente", "Producto", "Moneda", "Tipo Ope", "Spread Cotizado", "Estado", "Motivo Rechazo", "Spread Competidor", "Contraoferta", "Volumen USD", "Trader", "Notas"];
  const intradayColumns = ["datetime (o DATE + TIME)", "close / PX_LAST / value", "open (opcional)", "high (opcional)", "low (opcional)"];
  const downloadTemplate = (kind) => {
    window.location.href = "/api/data/template?dataset=" + encodeURIComponent(kind);
  };

  return (
    <div className="fade-up" style={{ maxWidth: 1060, margin: "0 auto" }}>
      <div style={{ marginBottom: 22, display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 18, flexWrap: "wrap" }}>
        <div>
          <div className="eyebrow">Data Sources</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Fuentes de datos</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Carga archivos Excel con transacciones ejecutadas y cotizaciones rechazadas para alimentar los modelos de Human Edge.</p>
        </div>
        <button onClick={() => { window.location.href = "/api/data/export?dataset=compiled"; }} style={{ display: "flex", alignItems: "center", gap: 8, padding: "11px 16px", borderRadius: 10, fontSize: 13, fontWeight: 750, color: "#fff", background: "var(--green-700)", border: "1px solid var(--green-700)", boxShadow: "0 4px 12px rgba(3,133,57,.18)", flexShrink: 0 }}>
          <Icon name="download" size={16} strokeWidth={2.2} />Exportar dataset Excel
        </button>
      </div>

      {/* Tabs */}
      <div style={{ display: "flex", gap: 4, marginBottom: 22, borderBottom: "1px solid var(--line)" }}>
        {tabs.map(tab => (
          <button key={tab.id} onClick={() => navigate("data", { tab: tab.id })} style={{
            display: "flex", alignItems: "center", gap: 7, padding: "11px 16px", fontSize: 13.5, fontWeight: activeTab === tab.id ? 700 : 500,
            color: activeTab === tab.id ? "var(--green-700)" : "var(--muted)",
            borderBottom: activeTab === tab.id ? "2px solid var(--green)" : "2px solid transparent",
            marginBottom: -1, transition: "all .15s",
          }}>
            <Icon name={tab.icon} size={16} strokeWidth={activeTab === tab.id ? 2 : 1.7} />{tab.label}
          </button>
        ))}
      </div>

      {/* Data source mode toggle */}
      <div className="card" style={{ padding: 18, marginBottom: 18, display: "flex", alignItems: "center", gap: 16 }}>
        <div style={{ width: 42, height: 42, borderRadius: 12, display: "grid", placeItems: "center", background: dataMode === "demo" ? "var(--gold-soft)" : "var(--green-tint)", color: dataMode === "demo" ? "var(--gold-600)" : "var(--green-700)" }}>
          <Icon name={dataMode === "demo" ? "sparkles" : "database"} size={20} strokeWidth={1.8} />
        </div>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 14, fontWeight: 700, marginBottom: 2 }}>
            {dataMode === "demo" ? "Usando datos demo realistas" : "Datos reales precargados"}
          </div>
          <div style={{ fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>
            {dataMode === "demo"
              ? "Human Edge está usando el detalle FX demo con el mismo formato esperado para el Excel oficial."
              : "Los perfiles, operaciones y simulaciones provienen del detalle de operaciones real cargado hasta la ultima fecha disponible."}
          </div>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {dataMode === "uploaded" && (
            <button onClick={async () => {
              setDataMode("demo");
              setUploadedFiles([]);
              try {
                await fetch("/api/data/reset", { method: "POST" });
                window.KYO.dataStore.resetDemo();
                if (window.KYO.clearEngineCaches) window.KYO.clearEngineCaches();
                window.dispatchEvent(new CustomEvent("kyo:data-updated"));
              } catch (e) {
                window.KYO.dataStore.resetDemo();
                if (window.KYO.clearEngineCaches) window.KYO.clearEngineCaches();
                window.dispatchEvent(new CustomEvent("kyo:data-updated"));
              }
            }} style={{
              display: "flex", alignItems: "center", gap: 6, padding: "9px 14px", borderRadius: 10, fontSize: 12.5, fontWeight: 700,
              color: "var(--muted)", background: "var(--surface-2)", border: "1px solid var(--line)",
            }}>
              <Icon name="refresh" size={14} strokeWidth={2} />Volver a demo
            </button>
          )}
          <span className="pill" style={{
            background: dataMode === "demo" ? "var(--gold-soft)" : "var(--green-tint)",
            color: dataMode === "demo" ? "var(--gold-600)" : "var(--green-700)",
            fontSize: 12, fontWeight: 700, padding: "6px 14px",
          }}>
            {dataMode === "demo" ? "Demo" : "Datos reales"}
          </span>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 340px", gap: 20, alignItems: "start" }}>
        {/* Left: Upload + file list */}
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          {activeTab === "transactions" && (
            <div className="card" style={{ padding: 16, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 14, flexWrap: "wrap" }}>
              <div>
                <div style={{ fontSize: 13.5, fontWeight: 800, marginBottom: 3 }}>Formato de operaciones</div>
                <div style={{ fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>Auto detecta Empresa/Corporativa o Banca Negocio. En ambos casos solo se procesa Canal = MD.</div>
              </div>
              <select value={uploadSchema} onChange={e => setUploadSchema(e.target.value)} style={{ height: 38, minWidth: 210, padding: "0 12px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13, fontWeight: 700, color: "var(--ink-2)" }}>
                {TX_SCHEMA_OPTIONS.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
              </select>
            </div>
          )}

          {activeTab === "intraday" && (
            <div className="card" style={{ padding: 16, display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
              <div style={{ width: 42, height: 42, borderRadius: 12, display: "grid", placeItems: "center", background: intradayStatus?.bars ? "var(--green-tint)" : "var(--surface-3)", color: intradayStatus?.bars ? "var(--green-700)" : "var(--muted)" }}>
                <Icon name="clock" size={20} strokeWidth={1.8} />
              </div>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13.5, fontWeight: 800, marginBottom: 3 }}>
                  {intradayStatus?.bars ? "Serie intradía activa — alimenta el modelo de volatilidad (HAR-RV)" : "Sin serie intradía cargada"}
                </div>
                <div style={{ fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>
                  {intradayStatus?.bars
                    ? `${intradayStatus.bars.toLocaleString()} barras · ${intradayStatus.days} días · ${String(intradayStatus.firstTs || "").slice(0, 10)} → ${String(intradayStatus.lastTs || "").slice(0, 10)}. Re-subir una ventana que se solapa no duplica: la historia se extiende sola.`
                    : "Sube el export de BQuant (barras 1-min USD/PEN). El cotizador pasará del CDN diario a volatilidad realizada intradía con pronóstico HAR-RV."}
                </div>
              </div>
            </div>
          )}

          {/* Upload zone */}
          <div className="card" style={{ padding: 0, overflow: "hidden" }}
            onDragOver={e => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}>
            <div style={{
              padding: "36px 28px", textAlign: "center", cursor: "pointer",
              background: dragOver ? "var(--green-tint)" : "var(--surface-2)",
              border: dragOver ? "2px dashed var(--green)" : "2px dashed var(--line)",
              borderRadius: 14, margin: 12, transition: "all .2s",
            }} onClick={() => fileRef.current?.click()}>
              <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv" multiple={activeTab === "intraday"} style={{ display: "none" }} onChange={handleFileSelect} />
              <div style={{ width: 56, height: 56, borderRadius: 16, background: dragOver ? "var(--green-soft)" : "var(--surface-3)", display: "grid", placeItems: "center", margin: "0 auto 14px" }}>
                {uploading ? (
                  <span className="spin"><Icon name="refresh" size={24} strokeWidth={1.7} style={{ color: "var(--green-700)" }} /></span>
                ) : (
                  <Icon name="upload" size={24} strokeWidth={1.7} style={{ color: dragOver ? "var(--green-700)" : "var(--muted)" }} />
                )}
              </div>
              {uploading ? (
                <div style={{ fontSize: 15, fontWeight: 700, color: "var(--green-700)" }}>Procesando archivo…</div>
              ) : (
                <>
                  <div style={{ fontSize: 15, fontWeight: 700, marginBottom: 6 }}>
                    {dragOver
                      ? (activeTab === "intraday" ? "Suelta los archivos aquí" : "Suelta el archivo aquí")
                      : (activeTab === "intraday" ? "Arrastra uno o varios exports de BQuant o haz clic" : "Arrastra un archivo Excel o haz clic para seleccionar")}
                  </div>
                  <div style={{ fontSize: 13, color: "var(--muted)" }}>
                    {activeTab === "intraday"
                      ? "Formatos: .csv, .xlsx, .xls · Máx. 60MB c/u · el backfill histórico se sube junto"
                      : "Formatos: .xlsx, .xls, .csv · Máx. 50MB"}
                  </div>
                </>
              )}
            </div>
          </div>

          {/* Success toast */}
          {uploadSuccess && (
            <div className="fade-up" style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 16px", borderRadius: 12, background: "var(--accept-soft)", border: "1px solid var(--green-soft)" }}>
              <Icon name="check" size={18} strokeWidth={2.5} style={{ color: "var(--green-700)" }} />
              <span style={{ fontSize: 13.5, fontWeight: 600, color: "var(--green-700)" }}>{uploadSuccess}</span>
            </div>
          )}

          {uploadError && (
            <div className="fade-up" style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 16px", borderRadius: 12, background: "var(--reject-soft)", border: "1px solid color-mix(in srgb, var(--reject) 22%, #fff)" }}>
              <Icon name="alert" size={18} strokeWidth={2.2} style={{ color: "var(--reject)" }} />
              <span style={{ fontSize: 13.5, fontWeight: 600, color: "var(--reject)" }}>{uploadError}</span>
            </div>
          )}

          {modelTraining && (
            <div className="fade-up" style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 16px", borderRadius: 12, background: "var(--gold-soft)", border: "1px solid var(--gold-200, #f9e4a0)" }}>
              <span className="spin" style={{ display: "inline-flex" }}><Icon name="refresh" size={18} strokeWidth={2} style={{ color: "var(--gold-600)" }} /></span>
              <span style={{ fontSize: 13.5, fontWeight: 600, color: "var(--gold-600)" }}>Entrenando modelo IA en segundo plano…</span>
            </div>
          )}

          {/* File list */}
          <div className="card" style={{ overflow: "hidden" }}>
            <div style={{ padding: "16px 20px", borderBottom: "1px solid var(--line)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Archivos cargados</h3>
              <span className="pill" style={{ background: "var(--surface-2)", color: "var(--muted)", fontSize: 12 }}>{currentFiles.length} archivos</span>
            </div>
            {currentFiles.length === 0 ? (
              <div style={{ padding: "40px 20px", textAlign: "center", color: "var(--muted)" }}>
                <Icon name="database" size={28} strokeWidth={1.5} style={{ color: "var(--muted-2)", marginBottom: 10, display: "block", marginLeft: "auto", marginRight: "auto" }} />
                <div style={{ fontSize: 14 }}>No hay archivos cargados aún</div>
              </div>
            ) : (
              currentFiles.map((f, i) => (
                <div key={i} style={{ display: "flex", alignItems: "center", gap: 14, padding: "14px 20px", borderBottom: i < currentFiles.length - 1 ? "1px solid var(--line-2)" : "none" }}>
                  <span style={{ width: 38, height: 38, borderRadius: 10, flexShrink: 0, display: "grid", placeItems: "center", background: "var(--green-tint)", color: "var(--green-700)" }}>
                    <Icon name="doc" size={18} strokeWidth={1.8} />
                  </span>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 13.5, fontWeight: 700 }}>{f.name}</div>
                    <div style={{ fontSize: 12, color: "var(--muted)", display: "flex", gap: 12 }}>
                      <span>{f.date}</span>
                      <span>·</span>
                      <span>{(f.rows || 0).toLocaleString()} filas</span>
                      {f.client && <><span>·</span><span>{f.client}</span></>}
                      {f.message && <><span>·</span><span title={f.message} style={{ color: f.status === "error" ? "var(--reject)" : "var(--muted)" }}>{f.message}</span></>}
                    </div>
                  </div>
                  <span className="pill" style={{ fontSize: 11, padding: "3px 10px", background: f.status === "processed" ? "var(--accept-soft)" : "var(--reject-soft)", color: f.status === "processed" ? "var(--accept)" : "var(--reject)" }}>
                    {f.status === "processed" ? "Procesado" : "Error"}
                  </span>
                  {f.status === "processed" && (
                    <button onClick={() => useHistoryFile(f)} style={{ height: 32, padding: "0 10px", borderRadius: 8, display: "inline-flex", alignItems: "center", gap: 6, color: "var(--green-700)", background: "var(--green-tint)", border: "1px solid var(--green-soft)", fontSize: 12, fontWeight: 800 }}>
                      <Icon name="check" size={13} strokeWidth={2.2} />Usar este
                    </button>
                  )}
                  <button onClick={() => deleteHistoryFile(f)} title="Eliminar registro" style={{ width: 32, height: 32, borderRadius: 8, display: "grid", placeItems: "center", color: "var(--muted-2)" }}
                    onMouseEnter={e => { e.currentTarget.style.background = "var(--reject-soft)"; e.currentTarget.style.color = "var(--reject)"; }}
                    onMouseLeave={e => { e.currentTarget.style.background = "transparent"; e.currentTarget.style.color = "var(--muted-2)"; }}>
                    <Icon name="trash" size={15} strokeWidth={1.8} />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Right: Schema info */}
        <div style={{ display: "flex", flexDirection: "column", gap: 18, position: "sticky", top: 20 }}>
          <div className="card" style={{ padding: 20 }}>
            <h3 style={{ margin: "0 0 12px", fontSize: 15, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
              <Icon name="info" size={16} strokeWidth={2} style={{ color: "var(--blue)" }} />
              Columnas esperadas
            </h3>
            <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--muted)", lineHeight: 1.5 }}>
              {activeTab === "transactions" ? (uploadSchema === "auto" ? "Auto detecta el formato. Estas son las columnas base; Banca Negocio también acepta su layout oficial." : "El archivo debe contener el detalle de operaciones realizadas con las siguientes columnas:")
                : activeTab === "rejected" ? "Registra las cotizaciones que el cliente rechazó para mejorar los modelos predictivos:"
                : "CSV o Excel exportado desde BQuant con barras de 1 minuto del USD/PEN. El parser detecta las variantes típicas de encabezados:"}
            </p>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {(activeTab === "transactions" ? txColumns : activeTab === "rejected" ? rejColumns : intradayColumns).map((col, i) => (
                <div key={i} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
                  <span style={{ width: 6, height: 6, borderRadius: 99, background: "var(--green)", flexShrink: 0 }} />
                  <span className="mono" style={{ fontWeight: 600, color: "var(--ink-2)" }}>{col}</span>
                </div>
              ))}
            </div>
          </div>

          {activeTab === "rejected" && (
            <div className="card" style={{ padding: 20 }}>
              <h3 style={{ margin: "0 0 12px", fontSize: 15, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
                <Icon name="sparkles" size={16} strokeWidth={2} style={{ color: "var(--gold-600)" }} />
                ¿Por qué importa?
              </h3>
              <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)", lineHeight: 1.6 }}>
                Las cotizaciones rechazadas permiten a Human Edge pasar de "este spread se ve históricamente normal" a "este cliente tiene 68% de probabilidad de aceptar 12 bps bajo las condiciones de hoy". Es la mejora más impactante para el modelo.
              </p>
            </div>
          )}

          {activeTab === "intraday" && (
            <div className="card" style={{ padding: 20 }}>
              <h3 style={{ margin: "0 0 12px", fontSize: 15, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
                <Icon name="sparkles" size={16} strokeWidth={2} style={{ color: "var(--gold-600)" }} />
                ¿Por qué importa?
              </h3>
              <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)", lineHeight: 1.6 }}>
                Con barras de 1 minuto la volatilidad diaria se mide desde adentro del día (volatilidad realizada)
                y el pronóstico usa HAR-RV, el modelo quant estándar — mucho más preciso que los cierres diarios
                del CDN gratuito. Además habilita el perfil horario: a qué horas se mueve más el dólar, para
                elegir el mejor momento de cotizar. El régimen y la prima de spread del Cotizador salen de aquí.
              </p>
            </div>
          )}

          <div className="card" style={{ padding: 20 }}>
            <h3 style={{ margin: "0 0 12px", fontSize: 15, fontWeight: 700 }}>Plantillas y exportables</h3>
            <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--muted)", lineHeight: 1.5 }}>
              Descarga plantillas de carga o exporta los datasets procesados.
            </p>
            <button onClick={() => downloadTemplate("operations")} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface-2)", border: "1px solid var(--line)", width: "100%", marginBottom: 8 }}>
              <Icon name="download" size={16} strokeWidth={2} />Plantilla Empresa / Corporativa
            </button>
            <button onClick={() => downloadTemplate("operations_negocio")} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface-2)", border: "1px solid var(--line)", width: "100%", marginBottom: 8 }}>
              <Icon name="download" size={16} strokeWidth={2} />Plantilla Banca Negocio
            </button>
            <button onClick={() => downloadTemplate("quotes")} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "var(--ink-2)", background: "var(--surface-2)", border: "1px solid var(--line)", width: "100%", marginBottom: 12 }}>
              <Icon name="download" size={16} strokeWidth={2} />Plantilla rechazos CSV
            </button>
            <button onClick={() => { window.location.href = "/api/data/export?dataset=operations"; }} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "var(--green-700)", background: "var(--green-tint)", border: "1px solid var(--green-soft)", width: "100%" }}>
              <Icon name="download" size={16} strokeWidth={2} />Operaciones ejecutadas CSV
            </button>
            <button onClick={() => { window.location.href = "/api/data/export?dataset=compiled"; }} style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px", borderRadius: 10, fontSize: 13, fontWeight: 700, color: "#fff", background: "var(--green-700)", border: "1px solid var(--green-700)", width: "100%", marginTop: 8 }}>
              <Icon name="download" size={16} strokeWidth={2} />Dataset Human Edge compilado Excel
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { DataSourcesView });
