// marketpulse.jsx — MarketPulse: Análisis IA · Factores FX
const { useState: useStateMp, useEffect: useEffectMp, useMemo: useMemoMp, useCallback: useCbMp } = React;

/* ---- helpers ---- */
function CacheTag({ generatedAt, cached }) {
  if (!generatedAt) return null;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11.5, color: "var(--muted)" }}>
      <span style={{ width: 6, height: 6, borderRadius: 99, background: cached ? "var(--gold-600)" : "var(--green)", flexShrink: 0 }} />
      hace {timeAgo(generatedAt).replace(/^hace\s*/i, "")}
    </div>
  );
}

function RefreshBtn({ onClick, loading, label, icon }) {
  return (
    <button onClick={onClick} disabled={loading} className="mp-primary-btn">
      {loading ? <span className="spin"><Icon name="refresh" size={15} /></span> : <Icon name={icon || "refresh"} size={15} strokeWidth={2} />}
      {label}
    </button>
  );
}

/* ==== ANÁLISIS IA ==== */
function AnalysisSection({ meta, onRefresh, loading }) {
  const aiLabel = meta.aiMode === "ollama" ? "IA local" : meta.aiMode === "groq" ? "Groq" : "IA pendiente";
  const isCached = !!(meta.generatedAt && !meta._liveGenerated);
  return (
    <section className="card mp-analysis-card" style={{ marginBottom: 18 }}>
      <div className="mp-section-head">
        <div>
          <div className="eyebrow">Análisis IA</div>
          <h2>Lectura del día para la mesa</h2>
        </div>
        <div className="mp-head-actions">
          <span className="pill" style={{ background: "var(--blue-tint)", color: "var(--blue)" }}>{aiLabel}</span>
          <CacheTag generatedAt={meta.generatedAt} cached={isCached} />
          <RefreshBtn onClick={onRefresh} loading={loading} label={meta.macroAnalysis ? "Regenerar" : "Generar análisis"} icon="sparkles" />
        </div>
      </div>
      <div className="mp-analysis-text">
        {meta.macroAnalysis
          ? <Markdown text={meta.macroAnalysis} size={13} accent="var(--blue)" />
          : <div style={{ color: "var(--muted)", fontSize: 13 }}>Pulsa <b>Generar análisis</b> para leer titulares públicos, contexto USD/PEN y señales comerciales por cliente.</div>}
      </div>
      {(meta.topHeadlines || []).length > 0 && (
        <div style={{ marginTop: 14, borderTop: "1px solid var(--line)", paddingTop: 14 }}>
          <div className="eyebrow" style={{ fontSize: 10.5, marginBottom: 8 }}>{(meta.topHeadlines || []).length} titulares indexados en el análisis</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
            {(meta.topHeadlines || []).map(h => (
              <a key={h.index} href={h.url || h.sourceUrl || "#"} target="_blank" rel="noreferrer"
                style={{ display: "flex", gap: 8, padding: "7px 10px", borderRadius: 9, background: "var(--surface-2)", textDecoration: "none", alignItems: "flex-start" }}>
                <span className="mono" style={{ fontSize: 11, fontWeight: 800, color: "var(--blue)", flexShrink: 0 }}>[{h.index}]</span>
                <span style={{ flex: 1, fontSize: 12, color: "var(--ink-2)", lineHeight: 1.4 }}>{h.headline}</span>
                <span style={{ fontSize: 10.5, color: "var(--muted-2)", flexShrink: 0 }}>{h.source}</span>
              </a>
            ))}
          </div>
        </div>
      )}
      {meta.warnings?.length ? <div className="mp-warning">{meta.warnings[0]}</div> : null}
    </section>
  );
}

/* ==== FACTORES FX TRAZABLES ==== */
function FactoresSection({ meta, onRefresh, loading }) {
  const factors = marketPulseFactors(meta);
  const hasFactors = factors.some(f => f.headlineCount > 0);
  return (
    <section className="card mp-news-card">
      <div className="mp-section-head">
        <div>
          <div className="eyebrow">Noticias extraídas desde API</div>
          <h2>Factores FX trazables</h2>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <CacheTag generatedAt={meta.generatedAt} cached={!meta._liveGenerated && !!meta.generatedAt} />
          {meta.headlineCount > 0 && <span className="pill" style={{ background: "var(--surface-2)", color: "var(--muted)", fontSize: 11 }}>{meta.headlineCount} titulares</span>}
          <RefreshBtn onClick={onRefresh} loading={loading} label={hasFactors ? "Actualizar noticias" : "Cargar noticias"} icon="refresh" />
        </div>
      </div>
      {!hasFactors && !loading && (
        <div className="mp-empty" style={{ padding: 24, textAlign: "center" }}>
          Pulsa <b>Cargar noticias</b> para procesar titulares públicos FX y clasificarlos por factor.
        </div>
      )}
      {loading && !hasFactors && (
        <div style={{ display: "flex", alignItems: "center", gap: 10, padding: 24, color: "var(--muted)", fontSize: 13 }}>
          <span className="spin"><Icon name="refresh" size={16} /></span>Procesando titulares…
        </div>
      )}
      {hasFactors && (
        <div className="mp-factor-grid">
          {factors.map(factor => <MarketPulseFactorCard key={factor.id} factor={factor} />)}
        </div>
      )}
    </section>
  );
}

function MarketPulseFactorCard({ factor }) {
  const [expanded, setExpanded] = useStateMp(false);
  const tone = factor.direction === "opportunity" ? "var(--green-700)" : factor.direction === "risk" ? "var(--reject)" : "var(--blue)";
  const sevLabel = { high: "Alta", medium: "Media", low: "Baja" }[factor.severity] || factor.severity;
  const sevColor = { high: "var(--reject-soft)", medium: "var(--gold-soft)", low: "var(--surface-2)" }[factor.severity];
  const headlines = factor.headlines || [];
  const INITIAL = 10;
  const showN = expanded ? headlines.length : Math.min(INITIAL, headlines.length);
  return (
    <article className="mp-factor-card">
      <div className="mp-factor-title">
        <div>
          <h3>{factor.label}</h3>
          <span>{factor.headlineCount || 0} titulares usados</span>
        </div>
        <span className="pill" style={{ background: sevColor, color: tone, fontWeight: 700 }}>{sevLabel}</span>
      </div>
      <p>{factor.summary}</p>
      <div className="mp-mini-indicators">
        {(factor.newsIndicators || []).slice(0, 4).map(item => (
          <div key={item.label}>
            <span>{item.label}</span>
            <strong>{item.value}</strong>
          </div>
        ))}
      </div>
      {headlines.length > 0 && (
        <div className="mp-headlines">
          {headlines.slice(0, showN).map((h, idx) => (
            <a key={(h.url || h.headline || "") + idx} href={h.url || h.sourceUrl || "#"} target="_blank" rel="noreferrer">
              <span>{h.source || "Fuente"} · {h.category || "mercado"}</span>
              <strong>{h.headline || "Titular no disponible"}</strong>
            </a>
          ))}
          {headlines.length > INITIAL && (
            <button onClick={() => setExpanded(!expanded)} style={{
              fontSize: 11.5, fontWeight: 700, color: "var(--blue)", padding: "8px 0",
              display: "flex", alignItems: "center", gap: 5,
              borderTop: "1px solid var(--line)", marginTop: 4, width: "100%",
            }}>
              <Icon name={expanded ? "chevronD" : "arrowR"} size={12} strokeWidth={2.2} style={{ transform: expanded ? "rotate(180deg)" : "none" }} />
              {expanded ? "Ver menos titulares" : `Ver ${headlines.length - INITIAL} titulares más`}
            </button>
          )}
        </div>
      )}
    </article>
  );
}

function marketPulseFactors(meta) {
  if (Array.isArray(meta?.factors) && meta.factors.length) return meta.factors;
  const empty = ["Diferencial de tasas", "Precios de Commodities", "DXY dolar global", "Factor politico"];
  return empty.map((label, idx) => ({
    id: ["rates", "commodities", "dxy", "political"][idx],
    label, headlineCount: 0, signalCount: 0, severity: "low", direction: "neutral",
    confidence: 0, summary: "Sin noticias procesadas todavía.", newsIndicators: [], headlines: [],
  }));
}

/* ==== VISTA PRINCIPAL ==== */
function MarketPulseView({ navigate }) {
  const [meta, setMeta] = useStateMp(window.KYO.marketPulseMeta || {});
  const [loading, setLoading] = useStateMp(false);
  const [error, setError] = useStateMp("");

  const refresh = useCbMp(async () => {
    setLoading(true);
    setError("");
    try {
      await window.KYO.refreshMarketPulse({ useAI: true });
      setMeta({ ...window.KYO.marketPulseMeta, _liveGenerated: true });
    } catch (e) {
      setError(e.message || "MarketPulse no disponible.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffectMp(() => {
    const onUpdate = () => setMeta(window.KYO.marketPulseMeta || {});
    window.addEventListener("kyo:marketpulse-updated", onUpdate);
    return () => window.removeEventListener("kyo:marketpulse-updated", onUpdate);
  }, []);

  const newsSourceLabel = meta.newsSource === "serper" ? "Google News (serper.dev)" : meta.newsSource === "rss" ? "Feeds RSS" : null;

  return (
    <div className="fade-up mp-page">
      <div className="mp-header">
        <div>
          <div className="eyebrow">MarketPulse</div>
          <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800 }}>Contexto externo de mercado</h1>
          <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>
            Análisis IA y noticias conectadas a los factores FX relevantes.
            {newsSourceLabel && <span> · {newsSourceLabel}</span>}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          {window.PortfolioSelector && <PortfolioSelector compact />}
          <a href="/api/marketpulse/export" className="mp-export">
            <Icon name="download" size={15} strokeWidth={2} />Exportar
          </a>
        </div>
      </div>

      {error && <div className="mp-error">{error}</div>}

      <AnalysisSection meta={meta} onRefresh={refresh} loading={loading} />
      <FactoresSection meta={meta} onRefresh={refresh} loading={loading} />
    </div>
  );
}

Object.assign(window, { MarketPulseView, MarketPulseFactorCard });
