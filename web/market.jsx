// market.jsx — Market context panel with currency pair selector + live API
const { useState: useStateMk, useEffect: useEffectMk, useCallback: useCbMk } = React;

function MarketPanel({ lockedUSDPEN }) {
  const MKT = window.KYO_MARKET;
  const pairs = MKT.getSupportedPairs();
  const [pair, setPair] = useStateMk("USD/PEN");
  const [ctx, setCtx] = useStateMk(() => MKT.getMarketContextSync("USD/PEN"));
  const [houses, setHouses] = useStateMk(null);
  const [loading, setLoading] = useStateMk(false);
  const [expanded, setExpanded] = useStateMk(false);

  const fetchData = useCbMk(async (p) => {
    setLoading(true);
    try {
      const data = await MKT.getMarketContext(p);
      setCtx(data);
    } catch (e) {
      console.warn("[KYO] Market fetch error:", e);
    }
    // Live Peruvian exchange-house compra/venta (only meaningful for USD/PEN).
    if (p === "USD/PEN") {
      try { setHouses(await MKT.getFintechRates()); }
      catch (e) { console.warn("[KYO] fintech fetch error:", e); }
    }
    setLoading(false);
  }, []);

  useEffectMk(() => { fetchData(pair); }, [pair]);
  // Refresh the live dollar every 60s so the desk always sees the current rate.
  useEffectMk(() => {
    const id = setInterval(() => fetchData(pair), 60000);
    return () => clearInterval(id);
  }, [pair]);

  const changePair = useCbMk((e) => {
    const p = e.target.value;
    setPair(p);
    setCtx(MKT.getMarketContextSync(p));
  }, []);

  const regCol = ctx.regime === "Volátil" ? "var(--negotiate)" : ctx.regime === "Estable" ? "var(--green-700)" : "var(--blue)";
  const statusCol = { "Estable": "var(--green-700)", "Volátil": "var(--negotiate)", "Alta volatilidad": "var(--reject)", "Crisis": "var(--reject)", "No disponible": "var(--muted)" }[ctx.marketStatus] || "var(--muted)";

  const isUSDPEN = ctx.pair === "USD/PEN";
  const hasBuySell = isUSDPEN && ctx.buy != null && ctx.sell != null;

  const items = [
    { label: hasBuySell ? "Mid de mercado" : "Spot " + ctx.pair, value: MKT.formatFxValue(ctx.spot, ctx.pair), mono: true },
    { label: "Rango intradía", value: ctx.intradayRangeLabel, mono: true },
    { label: "Vol. realizada", value: ctx.realizedVolatility != null ? ctx.realizedVolatility + "%" : "—", mono: true },
    { label: "Bid-Ask", value: ctx.bidAsk != null ? MKT.formatFxValue(ctx.bidAsk, ctx.pair) : "—", mono: true, sub: ctx.bidAskSource === "proxy" ? "proxy" : ctx.bidAskSource === "fintech" ? "real" : null },
    { label: "Liquidez", value: ctx.liquidity },
    { label: "Sesión", value: ctx.session },
  ];

  const extraItems = [
    { label: "Estado de mercado", value: ctx.marketStatus, color: statusCol },
    { label: "Fuente", value: ctx.source },
  ];

  return (
    <div className="card" style={{ padding: 22 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16, gap: 10 }}>
        <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, flexShrink: 0 }}>Contexto de mercado</h3>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {!lockedUSDPEN && (
            <select value={pair} onChange={changePair} style={{
              height: 32, padding: "0 10px", borderRadius: 9, border: "1px solid var(--line)",
              background: "var(--surface-2)", fontSize: 12.5, fontWeight: 600,
              fontFamily: "var(--mono)", color: "var(--ink-2)", cursor: "pointer",
            }}>
              {pairs.map(p => (
                <option key={p.pair} value={p.pair}>{p.pair} — {p.label}</option>
              ))}
            </select>
          )}
          <span className="pill" style={{ background: "color-mix(in srgb," + regCol + " 12%, #fff)", color: regCol, flexShrink: 0 }}>
            <span style={{ width: 7, height: 7, borderRadius: 99, background: regCol }} />{ctx.regime}
          </span>
        </div>
      </div>

      {/* Live dollar split into compra / venta from Peruvian fintechs */}
      {hasBuySell && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 16 }}>
          <div style={{ borderRadius: 12, border: "1px solid color-mix(in srgb, var(--green-700) 22%, #fff)", background: "color-mix(in srgb, var(--green-700) 6%, #fff)", padding: "13px 15px" }}>
            <div className="eyebrow" style={{ fontSize: 10, color: "var(--green-700)" }}>Compra</div>
            <div className="mono" style={{ fontSize: 24, fontWeight: 700, color: "var(--green-700)", lineHeight: 1.15, marginTop: 2 }}>S/ {ctx.buy.toFixed(3)}</div>
            <div style={{ fontSize: 10.5, color: "var(--muted)", marginTop: 2 }}>la casa compra tu USD</div>
          </div>
          <div style={{ borderRadius: 12, border: "1px solid color-mix(in srgb, var(--blue) 22%, #fff)", background: "color-mix(in srgb, var(--blue) 6%, #fff)", padding: "13px 15px" }}>
            <div className="eyebrow" style={{ fontSize: 10, color: "var(--blue)" }}>Venta</div>
            <div className="mono" style={{ fontSize: 24, fontWeight: 700, color: "var(--blue)", lineHeight: 1.15, marginTop: 2 }}>S/ {ctx.sell.toFixed(3)}</div>
            <div style={{ fontSize: 10.5, color: "var(--muted)", marginTop: 2 }}>la casa te vende USD</div>
          </div>
          {ctx.fxHousePrimary && (
            <div style={{ gridColumn: "1/-1", display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 11.5, color: "var(--muted)" }}>
              <span>Fuente: <b style={{ color: "var(--ink-2)" }}>{ctx.fxHousePrimary}</b> · spread {MKT.formatFxValue(ctx.sell - ctx.buy, ctx.pair)}</span>
              {(ctx.fxHouses || []).length > 1 && (
                <button onClick={() => setExpanded(true)} style={{ fontSize: 11.5, fontWeight: 700, color: "var(--green-700)" }}>Comparar casas →</button>
              )}
            </div>
          )}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "14px 24px" }}>
        {items.map((it, i) => (
          <div key={i} style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            <span className="eyebrow" style={{ fontSize: 10, display: "flex", alignItems: "center", gap: 5 }}>
              {it.label}
              {it.sub && <span style={{ fontSize: 9, color: it.sub === "real" ? "var(--green-700)" : "var(--negotiate)", fontWeight: 700, textTransform: "none", letterSpacing: 0 }}>({it.sub})</span>}
            </span>
            <span className={it.mono ? "mono" : ""} style={{ fontSize: 14.5, fontWeight: 600, color: it.color || "var(--ink)" }}>{it.value}</span>
          </div>
        ))}
      </div>

      {/* Exchange-house comparison table */}
      {expanded && houses && (houses.houses || []).length > 0 && (
        <div className="fade-up" style={{ marginTop: 16, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
          <div className="eyebrow" style={{ fontSize: 10, marginBottom: 10 }}>Casas de cambio · USD/PEN en vivo</div>
          <div style={{ display: "grid", gridTemplateColumns: "1.6fr 1fr 1fr 0.9fr", gap: "8px 12px", fontSize: 12.5 }}>
            <span className="eyebrow" style={{ fontSize: 9.5 }}>Casa</span>
            <span className="eyebrow" style={{ fontSize: 9.5, textAlign: "right" }}>Compra</span>
            <span className="eyebrow" style={{ fontSize: 9.5, textAlign: "right" }}>Venta</span>
            <span className="eyebrow" style={{ fontSize: 9.5, textAlign: "right" }}>Spread</span>
            {houses.houses.map((h, i) => (
              <React.Fragment key={i}>
                <span style={{ fontWeight: 600, display: "flex", alignItems: "center", gap: 6 }}>
                  {h.name}
                  {h.type === "oficial" && <span className="pill" style={{ fontSize: 9, padding: "1px 6px", background: "var(--surface-3)", color: "var(--muted)" }}>oficial</span>}
                </span>
                <span className="mono" style={{ textAlign: "right", color: h.buy === houses.bestBuy ? "var(--green-700)" : "var(--ink-2)", fontWeight: h.buy === houses.bestBuy ? 700 : 500 }}>{h.buy.toFixed(3)}</span>
                <span className="mono" style={{ textAlign: "right", color: h.sell === houses.bestSell ? "var(--blue)" : "var(--ink-2)", fontWeight: h.sell === houses.bestSell ? 700 : 500 }}>{h.sell.toFixed(3)}</span>
                <span className="mono" style={{ textAlign: "right", color: "var(--muted)" }}>{h.spread.toFixed(3)}</span>
              </React.Fragment>
            ))}
          </div>
        </div>
      )}

      {/* Expandable extra info */}
      {expanded && (
        <div className="fade-up" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "14px 24px", marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--line)" }}>
          {extraItems.map((it, i) => (
            <div key={i} style={{ display: "flex", flexDirection: "column", gap: 3 }}>
              <span className="eyebrow" style={{ fontSize: 10 }}>{it.label}</span>
              <span style={{ fontSize: 13, fontWeight: 600, color: it.color || "var(--ink-2)" }}>{it.value}</span>
            </div>
          ))}
          {ctx.warnings && ctx.warnings.length > 0 && (
            <div style={{ gridColumn: "1/-1", display: "flex", flexDirection: "column", gap: 4, marginTop: 4 }}>
              {ctx.warnings.map((w, i) => (
                <div key={i} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11.5, color: "var(--negotiate)" }}>
                  <Icon name="alert" size={13} strokeWidth={2} />{w}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div style={{ marginTop: 14, paddingTop: 12, borderTop: expanded ? "none" : "1px solid var(--line)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--muted)" }}>
          {loading && <span className="spin" style={{ display: "inline-flex" }}><Icon name="refresh" size={13} strokeWidth={2} /></span>}
          <span>Actualizado: {new Date(ctx.lastUpdated).toLocaleString("es-PE", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "short" })}</span>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={() => setExpanded(!expanded)} style={{ fontSize: 12, fontWeight: 600, color: "var(--muted)", display: "flex", alignItems: "center", gap: 4 }}>
            {expanded ? "Menos" : "Más"} <Icon name={expanded ? "chevronD" : "chevronR"} size={12} strokeWidth={2} />
          </button>
          <button onClick={() => fetchData(pair)} style={{ fontSize: 12, fontWeight: 600, color: "var(--green-700)", display: "flex", alignItems: "center", gap: 4 }}>
            <Icon name="refresh" size={13} strokeWidth={2} />Actualizar
          </button>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { MarketPanel });
