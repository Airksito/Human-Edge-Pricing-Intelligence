// reports.jsx — Reportes FX: reconciliation dashboard (official targets vs. active operations)
const { useState: useStateRp, useRef: useRefRp, useEffect: useEffectRp } = React;

/* ---------------- formatting ---------------- */
const rpFmt = (value, digits = 0) => value == null || Number.isNaN(Number(value))
  ? "—"
  : new Intl.NumberFormat("es-PE", { maximumFractionDigits: digits }).format(value);
const rpUsd = value => value == null ? "—" : `$ ${rpFmt(value, 0)}`;
const rpPen = value => value == null ? "—" : `S/ ${rpFmt(value, 0)}`;
const rpThousands = value => value == null ? "—" : rpFmt(Number(value) / 1000, Math.abs(Number(value)) < 10000 ? 1 : 0);
const RP_COLORS = ["#0039A6", "#05BE50", "#E89B2E", "#6B5BD2", "#0E7C86", "#D64550", "#8A97AB"];
const rpLocalDate = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

/* ---------------- shared chart tooltip ---------------- */
function rpTooltipPosition(event) {
  const rect = event.currentTarget?.getBoundingClientRect?.();
  const hasPointerCoordinates = Number.isFinite(event.clientX) && Number.isFinite(event.clientY);
  return {
    x: hasPointerCoordinates ? event.clientX : ((rect?.left || 0) + (rect?.width || 0) / 2),
    y: hasPointerCoordinates ? event.clientY : (rect?.top || 0),
  };
}
function useChartTip() {
  const [tip, setTip] = useStateRp(null);
  const showTip = (event, content) => {
    setTip({ content, ...rpTooltipPosition(event) });
  };
  const hideTip = () => setTip(null);
  return [tip, showTip, hideTip];
}
function ChartTooltip({ tip }) {
  if (!tip) return null;
  return (
    <div style={{
      position: "fixed", left: Math.min(window.innerWidth - 220, Math.max(12, tip.x + 12)), top: Math.max(12, tip.y - 46),
      background: "var(--ink)", color: "#fff", padding: "6px 10px", borderRadius: 8, fontSize: 11.5, fontWeight: 600,
      pointerEvents: "none", zIndex: 60, whiteSpace: "nowrap", boxShadow: "var(--sh-2)",
    }}>{tip.content}</div>
  );
}
function rpMark(showTip, hideTip, content) {
  return {
    tabIndex: 0, role: "img", "aria-label": content,
    onMouseMove: e => showTip(e, content), onMouseLeave: hideTip,
    onFocus: e => showTip(e, content), onBlur: hideTip,
  };
}

/* ---------------- year legend (dynamic: one chip per year present in the data) ---------------- */
function ChartLegend({ items }) {
  if (!items?.length) return null;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 10, flexWrap: "wrap" }}>
      {items.map((item, i) => (
        <span key={i} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 11.5, fontWeight: 700, color: "var(--muted)" }}>
          <span style={{ width: 9, height: 9, borderRadius: "50%", background: item.color, flexShrink: 0 }} />
          {item.label}
        </span>
      ))}
    </div>
  );
}
function rpYearLegend(years, extra = []) {
  return [...years.map((year, i) => ({ label: String(year), color: i ? "var(--green)" : "var(--muted-2)" })), ...extra];
}

function rpChartScale(values, box, padding = 0.12) {
  const finite = values.map(Number).filter(Number.isFinite);
  let min = Math.min(0, ...finite);
  let max = Math.max(0, ...finite);
  if (min === max) max = min + 1;
  const span = max - min;
  if (max > 0) max += span * padding;
  if (min < 0) min -= span * padding;
  const y = value => box.t + (max - Number(value)) / (max - min) * (box.b - box.t);
  return { min, max, y, zeroY: y(0) };
}

/* ---------------- chart: grouped bars (ROF / volumen), optional target line ---------------- */
function GroupedBarChart({ rows, years, field, showTarget, showTip, hideTip }) {
  const box = { l: 48, r: 705, t: 18, b: 238 };
  const values = rows.flatMap(row => [
    row[`${field}_${years[0]}`], row[`${field}_${years[1]}`],
    showTarget ? row[`target_${years[0]}`] : null,
    showTarget ? (row[`target_${years[1]}`] ?? row.target) : null,
  ]).filter(v => v != null).map(Number);
  const scale = rpChartScale(values, box, 0.14);
  const groupWidth = (box.r - box.l) / rows.length;
  const barWidth = Math.min(17, groupWidth * 0.28);
  const yPos = scale.y;
  const targetSeries = showTarget ? years.map((year, seriesIndex) => ({
    year,
    color: seriesIndex ? "var(--blue)" : "var(--gold-600)",
    points: rows.map((row, i) => {
      const value = row[`target_${year}`] ?? (seriesIndex ? row.target : null);
      return value == null ? null : [box.l + (i + 0.5) * groupWidth, yPos(value), value, row.label];
    }).filter(Boolean),
  })) : [];
  return (
    <svg viewBox="0 0 720 280" style={{ width: "100%", height: "auto", display: "block" }}>
      {[0, 1, 2, 3, 4].map(i => {
        const y = box.t + (box.b - box.t) * i / 4;
        return (
          <g key={i}>
            <line x1={box.l} x2={box.r} y1={y} y2={y} stroke="var(--line)" strokeWidth="1" />
            <text x={box.l - 9} y={y + 3} textAnchor="end" fontSize="9" fill="var(--muted-2)" fontFamily="var(--mono)">{rpThousands(scale.max - (scale.max - scale.min) * i / 4)}</text>
          </g>
        );
      })}
      {rows.map((row, index) => {
        const x = box.l + (index + 0.5) * groupWidth;
        return (
          <g key={index}>
            {[[years[0], "var(--muted-2)", -barWidth], [years[1], "var(--green)", 2]].map(([year, color, offset]) => {
              const value = row[`${field}_${year}`];
              if (value == null) return null;
              const valueY = yPos(value);
              const top = Math.min(valueY, scale.zeroY);
              const label = `${row.label} · ${year}: ${rpThousands(value)} mil`;
              return (
                <g key={year}>
                  <rect x={x + offset} y={top} width={barWidth - 2} height={Math.max(1, Math.abs(scale.zeroY - valueY))} rx="2" fill={color} {...rpMark(showTip, hideTip, label)} />
                  <text x={x + offset + (barWidth - 2) / 2} y={Number(value) < 0 ? Math.min(box.b - 2, valueY + 12) : Math.max(box.t + 8, valueY - 5)} textAnchor="middle" fontSize="9" fontWeight="800" fill="var(--ink)">{rpThousands(value)}</text>
                </g>
              );
            })}
            <text x={x} y="259" textAnchor="middle" fontSize="9" fill="var(--muted-2)">{row.label.slice(0, 3)}</text>
          </g>
        );
      })}
      <line x1={box.l} x2={box.r} y1={scale.zeroY} y2={scale.zeroY} stroke="var(--muted-2)" strokeWidth="1.2" />
      {targetSeries.map(series => <g key={`target-${series.year}`}>
        {series.points.length > 0 && <polyline points={series.points.map(point => `${point[0]},${point[1]}`).join(" ")} fill="none" stroke={series.color} strokeWidth="2.4" strokeDasharray={series.year === years[0] ? "5 4" : undefined} />}
        {series.points.map(([x, y, value, monthLabel], index) => {
          const label = `${monthLabel || "Mes"} · Meta ${series.year}: ${rpThousands(value)} mil`;
          return <circle key={index} cx={x} cy={y} r="4" fill={series.color} {...rpMark(showTip, hideTip, label)} />;
        })}
      </g>)}
    </svg>
  );
}

/* ---------------- chart: line series (spread / clientes) ---------------- */
function LineSeriesChart({ rows, years, digits, showTip, hideTip }) {
  const box = { l: 48, r: 705, t: 18, b: 238 };
  const values = rows.flatMap(row => years.map(year => row[String(year)])).filter(v => v != null).map(Number);
  const scale = rpChartScale(values, box, 0.12);
  const groupWidth = (box.r - box.l) / rows.length;
  const yPos = scale.y;
  return (
    <svg viewBox="0 0 720 280" style={{ width: "100%", height: "auto", display: "block" }}>
      {[0, 1, 2, 3, 4].map(i => {
        const y = box.t + (box.b - box.t) * i / 4;
        return (
          <g key={i}>
            <line x1={box.l} x2={box.r} y1={y} y2={y} stroke="var(--line)" strokeWidth="1" />
            <text x={box.l - 9} y={y + 3} textAnchor="end" fontSize="9" fill="var(--muted-2)" fontFamily="var(--mono)">{rpFmt(scale.max - (scale.max - scale.min) * i / 4, digits)}</text>
          </g>
        );
      })}
      <line x1={box.l} x2={box.r} y1={scale.zeroY} y2={scale.zeroY} stroke="var(--muted-2)" strokeWidth="1.2" />
      {years.map((year, seriesIndex) => {
        const points = rows.map((row, index) => {
          const value = row[String(year)];
          if (value == null) return null;
          return [box.l + (index + 0.5) * groupWidth, yPos(value), value, row.label];
        }).filter(Boolean);
        const color = seriesIndex ? "var(--green)" : "var(--muted-2)";
        return (
          <g key={year}>
            {points.length > 0 && <polyline points={points.map(p => `${p[0]},${p[1]}`).join(" ")} fill="none" stroke={color} strokeWidth="2.4" />}
            {points.map(([x, y, value, label], i) => {
              const content = `${label} · ${year}: ${rpFmt(value, digits)}`;
              return (
                <g key={i}>
                  <circle cx={x} cy={y} r="4.5" fill={color} {...rpMark(showTip, hideTip, content)} />
                  <text x={x} y={seriesIndex ? y + 16 : y - 8} textAnchor="middle" fontSize="9" fontWeight="800" fill="var(--ink)">{rpFmt(value, digits)}</text>
                </g>
              );
            })}
          </g>
        );
      })}
      {rows.map((row, index) => (
        <text key={index} x={box.l + (index + 0.5) * groupWidth} y="259" textAnchor="middle" fontSize="9" fill="var(--muted-2)">{row.label.slice(0, 3)}</text>
      ))}
    </svg>
  );
}

/* ---------------- chart: donut (tipo de operación / producto) ---------------- */
function DonutChart({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const radius = 64;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  return (
    <svg viewBox="0 0 430 235" style={{ width: "100%", height: "auto", display: "block" }}>
      <circle cx="105" cy="116" r={radius} fill="none" stroke="var(--surface-3)" strokeWidth="28" />
      {rows.map((row, index) => {
        const length = Number(row.value) / 100 * circumference;
        const dashOffset = -offset;
        offset += length;
        const label = `${row.label}: ${rpFmt(row.value, 1)}%`;
        return (
          <g key={index}>
            <circle cx="105" cy="116" r={radius} fill="none" stroke={RP_COLORS[index % RP_COLORS.length]} strokeWidth="28"
              strokeDasharray={`${length} ${circumference - length}`} strokeDashoffset={dashOffset} transform="rotate(-90 105 116)"
              {...rpMark(showTip, hideTip, label)} />
            <rect x="210" y={50 + index * 34} width="10" height="10" rx="2" fill={RP_COLORS[index % RP_COLORS.length]} />
            <text x="230" y={59 + index * 34} textAnchor="start" fontSize="11" fill="var(--ink-2)">{row.label}</text>
            <text x="405" y={59 + index * 34} textAnchor="end" fontSize="9" fontWeight="800" fill="var(--ink)">{rpFmt(row.value, 1)}%</text>
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------- chart: channel treemap ---------------- */
function ChannelTreemap({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const treeColors = ["#00ad55", "#06477d", "#66c58c", "#6B5BD2", "#E89B2E"];
  let cursor = 0;
  const blocks = rows.map((row, index) => {
    const width = Math.max(34, Number(row.value) / 100 * 1200);
    const block = { x: cursor, width, row, index };
    cursor += width;
    return block;
  });
  return (
    <svg viewBox="0 0 1200 240" style={{ width: "100%", height: "auto", display: "block" }}>
      {blocks.map(({ x, width, row, index }) => {
        const label = `${row.label}: ${rpFmt(row.value, 1)}% · Volumen ${rpUsd(row.amount)}`;
        return (
          <g key={index}>
            <rect x={x} y="0" width={Math.max(0, width - 5)} height="240" rx={index === 0 || index === rows.length - 1 ? 9 : 0} fill={treeColors[index % treeColors.length]} {...rpMark(showTip, hideTip, label)} />
            {width > 70 && (
              <>
                <text x={x + 15} y="202" textAnchor="start" fontSize="22" fontWeight="800" fill="#fff">{rpFmt(row.value, 1)}%</text>
                <text x={x + 15} y="221" textAnchor="start" fontSize="11" fill="#fff">{row.label}</text>
              </>
            )}
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------- chart: top 10 clients (horizontal bars) ---------------- */
function TopClientsBars({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const max = Math.max(...rows.map(row => Number(row.value || 0)), 1);
  const start = 520, maxWidth = 430;
  const items = rows.slice(0, 10);
  return (
    <svg viewBox="0 0 1200 340" style={{ width: "100%", height: "auto", display: "block" }}>
      <line x1={start - 10} x2={start - 10} y1="5" y2="329" stroke="var(--line)" />
      {items.map((row, index) => {
        const y = 15 + index * 31;
        const width = Number(row.value || 0) / max * maxWidth;
        const label = `${row.label}: ${rpThousands(row.value)} mil USD`;
        return (
          <g key={index}>
            <text x={start - 22} y={y + 15} textAnchor="end" fontSize="10.5" fill="var(--ink-2)">{row.label}</text>
            <rect x={start} y={y} width={width} height="21" fill="var(--green)" {...rpMark(showTip, hideTip, label)} />
            <text x={start + Math.max(28, width / 2)} y={y + 15} textAnchor="middle" fontSize="10" fontWeight="700" fill="#08283d">{rpThousands(row.value)}</text>
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------- chart: top 3 por ejecutivo (stacked bars) ---------------- */
function rpClampPercentage(value) {
  const numeric = Number(value);
  return Number.isFinite(numeric) ? Math.min(100, Math.max(0, numeric)) : 0;
}
function Top3StackedChart({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const items = rows.slice(0, 10);
  const top = 35, bottom = 310, plotHeight = bottom - top;
  const width = Math.min(58, 500 / items.length);
  const step = 590 / items.length;
  return (
    <svg viewBox="0 0 720 390" style={{ width: "100%", height: "auto", display: "block" }}>
      <line x1="55" x2="680" y1={bottom} y2={bottom} stroke="var(--line)" />
      {items.map((row, index) => {
        const x = 65 + index * step + (step - width) / 2;
        const normalizedTop3 = rpClampPercentage(row.top3);
        const normalizedOthers = 100 - normalizedTop3;
        const top3Height = normalizedTop3 / 100 * plotHeight;
        const othersHeight = plotHeight - top3Height;
        const othersLabel = `${row.label} · Otros: ${rpFmt(row.others, 1)}%`;
        const top3Label = `${row.label} · Top 3: ${rpFmt(row.top3, 1)}% · ${row.clients}`;
        const shortName = String(row.label).split(" ").slice(0, 2).join(" ");
        return (
          <g key={index}>
            <rect x={x} y={top} width={width} height={othersHeight} fill="var(--blue-700)" {...rpMark(showTip, hideTip, othersLabel)} />
            <rect x={x} y={top + othersHeight} width={width} height={top3Height} fill="var(--green)" {...rpMark(showTip, hideTip, top3Label)} />
            {othersHeight >= 18 && <text x={x + width / 2} y={top + othersHeight / 2 + 3} textAnchor="middle" fontSize="10" fontWeight="700" fill="#fff">{rpFmt(normalizedOthers, 0)}%</text>}
            {top3Height >= 18 && <text x={x + width / 2} y={top + othersHeight + top3Height / 2 + 3} textAnchor="middle" fontSize="10" fontWeight="700" fill="#fff">{rpFmt(normalizedTop3, 0)}%</text>}
            <text x={x + width / 2} y="330" textAnchor="middle" fontSize="9" fill="var(--muted-2)">{shortName}</text>
          </g>
        );
      })}
      <rect x="290" y="365" width="10" height="10" fill="var(--green)" />
      <text x="307" y="374" textAnchor="start" fontSize="9" fill="var(--muted-2)">Top 3</text>
      <rect x="365" y="365" width="16" height="4" rx="2" fill="var(--blue-700)" />
      <text x="389" y="374" textAnchor="start" fontSize="9" fill="var(--muted-2)">Otros</text>
    </svg>
  );
}

/* ---------------- Corporativa: avance por grupo (horizontal progress bars) ---------------- */
function GroupProgressBars({ rows, showTip, hideTip }) {
  if (!rows.length) return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos</div>;
  const max = Math.max(...rows.map(r => Number(r.calculated_progress || 0)), 100);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {rows.map((row, index) => {
        const value = Number(row.calculated_progress || 0);
        const label = `${row.group}: ${rpFmt(value, 1)}%`;
        return (
          <div key={index} style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ width: 160, fontSize: 12.5, color: "var(--ink-2)", flexShrink: 0 }} title={row.group}>{row.group}</span>
            <div style={{ flex: 1, height: 10, borderRadius: 99, background: "var(--surface-3)", overflow: "hidden" }} {...rpMark(showTip, hideTip, label)}>
              <div style={{ width: `${Math.max(1, value / max * 100)}%`, height: "100%", background: RP_COLORS[index % RP_COLORS.length] }} />
            </div>
            <span className="mono" style={{ width: 56, textAlign: "right", fontSize: 12, fontWeight: 700 }}>{rpFmt(value, 1)}%</span>
          </div>
        );
      })}
    </div>
  );
}

/* ---------------- PNG / SVG / CSV download menu ---------------- */
function rpCsvCell(value) {
  const text = value == null ? "" : String(value);
  return `"${text.replace(/"/g, '""')}"`;
}
function rpDownloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = filename;
  document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function rpDownloadCsv(spec) {
  const lines = [spec.columns.map(c => rpCsvCell(c.label)).join(",")];
  spec.rows.forEach(row => lines.push(spec.columns.map(c => rpCsvCell(row[c.key])).join(",")));
  rpDownloadBlob(new Blob(["﻿", lines.join("\r\n")], { type: "text/csv;charset=utf-8" }), `${spec.filename}.csv`);
}
function rpSvgDimensions(node) {
  const viewBox = String(node.getAttribute("viewBox") || "").trim().split(/[ ,]+/).map(Number);
  if (viewBox.length === 4 && viewBox.every(Number.isFinite) && viewBox[2] > 0 && viewBox[3] > 0) {
    return { width: viewBox[2], height: viewBox[3] };
  }
  const width = Number.parseFloat(node.getAttribute("width")) || node.clientWidth || 720;
  const height = Number.parseFloat(node.getAttribute("height")) || node.clientHeight || 280;
  return { width, height };
}
const RP_SVG_PRESENTATION_ATTRIBUTES = new Set([
  "color", "fill", "flood-color", "font-family", "lighting-color", "stop-color", "stroke",
]);
function rpResolveCssValue(value, node) {
  const styles = getComputedStyle(node);
  let resolved = String(value || "");
  for (let pass = 0; pass < 5 && resolved.includes("var("); pass += 1) {
    resolved = resolved.replace(/var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)/g, (_match, name, fallback) => {
      const customValue = styles.getPropertyValue(name).trim();
      return customValue || String(fallback || "").trim();
    });
  }
  return resolved;
}
function rpResolveSvgPresentation(sourceRoot, cloneRoot) {
  const sourceNodes = [sourceRoot, ...sourceRoot.querySelectorAll("*")];
  const cloneNodes = [cloneRoot, ...cloneRoot.querySelectorAll("*")];
  sourceNodes.forEach((sourceNode, index) => {
    const cloneNode = cloneNodes[index];
    if (!cloneNode) return;
    RP_SVG_PRESENTATION_ATTRIBUTES.forEach(attribute => {
      if (cloneNode.hasAttribute(attribute)) {
        cloneNode.setAttribute(attribute, rpResolveCssValue(cloneNode.getAttribute(attribute), sourceNode));
      }
    });
    if (cloneNode.hasAttribute("style")) {
      cloneNode.setAttribute("style", rpResolveCssValue(cloneNode.getAttribute("style"), sourceNode));
    }
  });
}
function rpSerializeSvg(node) {
  if (!node) throw new Error("El gráfico no está disponible para exportar.");
  const clone = node.cloneNode(true);
  const { width, height } = rpSvgDimensions(node);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(width));
  clone.setAttribute("height", String(height));
  rpResolveSvgPresentation(node, clone);
  const style = document.createElementNS("http://www.w3.org/2000/svg", "style");
  style.textContent = "text{font-family:'Schibsted Grotesk',Arial,sans-serif}";
  clone.insertBefore(style, clone.firstChild);
  return new XMLSerializer().serializeToString(clone);
}
function rpDownloadSvg(node, filename) {
  rpDownloadBlob(new Blob([rpSerializeSvg(node)], { type: "image/svg+xml;charset=utf-8" }), `${filename}.svg`);
}
function rpDownloadPng(node, filename) {
  return new Promise((resolve, reject) => {
    let sourceUrl = null;
    const cleanup = () => {
      if (sourceUrl) URL.revokeObjectURL(sourceUrl);
      sourceUrl = null;
    };
    try {
      const markup = rpSerializeSvg(node);
      const dimensions = rpSvgDimensions(node);
      sourceUrl = URL.createObjectURL(new Blob([markup], { type: "image/svg+xml;charset=utf-8" }));
      const image = new Image();
      image.onerror = () => { cleanup(); reject(new Error("No se pudo cargar el gráfico para crear el PNG.")); };
      image.onload = () => {
        try {
          const canvas = document.createElement("canvas");
          const scale = 2;
          canvas.width = Math.round(dimensions.width * scale); canvas.height = Math.round(dimensions.height * scale);
          const ctx = canvas.getContext("2d");
          if (!ctx) throw new Error("El navegador no permite crear imágenes PNG.");
          ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
          canvas.toBlob(blob => {
            cleanup();
            if (!blob) { reject(new Error("No se pudo convertir el gráfico a PNG.")); return; }
            try { rpDownloadBlob(blob, `${filename}.png`); resolve(); }
            catch (_error) { reject(new Error("No se pudo descargar el archivo PNG.")); }
          }, "image/png");
        } catch (error) {
          cleanup();
          reject(error instanceof Error ? error : new Error("No se pudo crear el PNG."));
        }
      };
      image.src = sourceUrl;
    } catch (error) {
      cleanup();
      reject(error instanceof Error ? error : new Error("No se pudo preparar el PNG."));
    }
  });
}
function ChartDownloadMenu({ hostRef, filename, columns, rows }) {
  const [open, setOpen] = useStateRp(false);
  const [exportError, setExportError] = useStateRp("");
  useEffectRp(() => {
    if (!open) return;
    const close = () => setOpen(false);
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [open]);
  const run = async action => {
    const svg = hostRef.current?.querySelector("svg");
    setExportError("");
    try {
      if (action !== "csv" && !svg) throw new Error("Este gráfico solo tiene datos disponibles para CSV.");
      if (action === "csv") rpDownloadCsv({ filename, columns, rows });
      if (action === "svg") rpDownloadSvg(svg, filename);
      if (action === "png") await rpDownloadPng(svg, filename);
    } catch (error) {
      setExportError(error?.message || "No se pudo exportar el gráfico.");
    } finally {
      setOpen(false);
    }
  };
  const svgAvailable = Boolean(hostRef.current?.querySelector("svg"));
  return (
    <span style={{ position: "relative" }} onClick={e => e.stopPropagation()}>
      <button type="button" onClick={() => { setExportError(""); setOpen(v => !v); }} aria-haspopup="menu" aria-expanded={open}
        className="pill" style={{ background: "var(--surface-2)", color: "var(--ink-2)", border: "1px solid var(--line)", cursor: "pointer" }}>
        Descargar <Icon name="chevronD" size={12} strokeWidth={2} />
      </button>
      {open && (
        <div role="menu" style={{ position: "absolute", right: 0, top: "calc(100% + 6px)", background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 10, boxShadow: "var(--sh-2)", zIndex: 20, minWidth: 168, overflow: "hidden" }}>
          {[["Descargar PNG", "png"], ["Descargar SVG", "svg"], ["Descargar datos CSV", "csv"]].map(([label, action]) => {
            const disabled = action !== "csv" && !svgAvailable;
            return (
              <button key={action} type="button" role="menuitem" disabled={disabled} aria-disabled={disabled} onClick={() => run(action)}
                style={{ display: "block", width: "100%", textAlign: "left", padding: "9px 14px", fontSize: 12.5, fontWeight: 600, color: disabled ? "var(--muted-2)" : "var(--ink-2)", background: "none", border: "none", cursor: disabled ? "not-allowed" : "pointer" }}
                title={disabled ? "Disponible cuando el gráfico tiene una visualización SVG" : undefined}
                onMouseEnter={e => { if (!disabled) e.currentTarget.style.background = "var(--surface-2)"; }} onMouseLeave={e => e.currentTarget.style.background = "none"}>
                {label}{disabled ? " (no disponible)" : ""}
              </button>
            );
          })}
        </div>
      )}
      {exportError && <span role="alert" className="rp-export-error">{exportError}</span>}
    </span>
  );
}

/* ---------------- chart card shell (title + delta + download menu) ---------------- */
function ChartCard({ title, subtitle, delta, full, downloadSpec, legend, children }) {
  const hostRef = useRefRp(null);
  return (
    <article className="card" style={{ padding: 18, gridColumn: full ? "1 / -1" : undefined }}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 10, marginBottom: 12 }}>
        <div>
          <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>{title}</h3>
          {subtitle && <p style={{ margin: "3px 0 0", fontSize: 12, color: "var(--muted)" }}>{subtitle}</p>}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {delta && (
            <span className="pill" style={{
              background: delta.direction === "up" ? "var(--green-soft)" : delta.direction === "down" ? "var(--reject-soft)" : "var(--surface-2)",
              color: delta.direction === "up" ? "var(--green-700)" : delta.direction === "down" ? "var(--reject)" : "var(--muted)",
            }}>{delta.label}</span>
          )}
          {downloadSpec && <ChartDownloadMenu hostRef={hostRef} {...downloadSpec} />}
        </div>
      </div>
      <ChartLegend items={legend} />
      <div ref={hostRef}>{children}</div>
    </article>
  );
}

/* ---------------- KPI row (reuses ui.jsx's Stat) ---------------- */
function ReportKpis({ items }) {
  return (
    <div className="card rp-kpi-grid" style={{ "--rp-kpi-count": items.length }}>
      {items.map((item, i) => <Stat key={i} label={item.label} value={item.value} sub={item.sub} />)}
    </div>
  );
}

/* ---------------- generic table ---------------- */
function ReportTable({ columns, rows }) {
  if (!rows.length) return <div style={{ padding: "20px", textAlign: "center", fontSize: 12.5, color: "var(--muted)" }}>Sin datos</div>;
  return (
    <div style={{ overflowX: "auto" }}>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
        <thead>
          <tr>{columns.map(c => <th key={c.key} style={{ textAlign: "left", padding: "8px 12px", borderBottom: "1px solid var(--line)", color: "var(--muted)", fontWeight: 700, fontSize: 11, textTransform: "uppercase", letterSpacing: ".04em" }}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {columns.map(c => {
                const value = row[c.key];
                const rendered = c.format ? c.format(value) : (value ?? "—");
                const tone = c.tone ? c.tone(value) : null;
                return (
                  <td key={c.key} style={{
                    padding: "8px 12px", borderBottom: "1px solid var(--line-2)",
                    color: tone === "positive" ? "var(--green-700)" : tone === "negative" ? "var(--reject)" : "var(--ink-2)",
                    fontWeight: tone ? 700 : 500,
                  }}>{rendered}</td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ---------------- metas editables generadas desde el detalle ---------------- */
function rpTargetPasteNumber(raw) {
  const original = String(raw ?? "").trim();
  if (!original) return "";
  let text = original.replace(/S\/?|PEN/gi, "").replace(/\s/g, "");
  const negative = /^-/.test(text);
  text = text.replace(/[^0-9.,]/g, "");
  if (!text) return null;
  const lastComma = text.lastIndexOf(",");
  const lastDot = text.lastIndexOf(".");
  const separator = Math.max(lastComma, lastDot);
  const trailing = separator >= 0 ? text.length - separator - 1 : 0;
  const decimal = separator >= 0 && trailing > 0 && trailing <= 2;
  if (decimal) {
    const whole = text.slice(0, separator).replace(/[.,]/g, "") || "0";
    const fraction = text.slice(separator + 1).replace(/[.,]/g, "");
    text = `${whole}.${fraction}`;
  } else text = text.replace(/[.,]/g, "");
  const value = Number((negative ? "-" : "") + text);
  return Number.isFinite(value) && value >= 0 ? String(value) : null;
}

function rpTargetNameKey(value) {
  return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase();
}

function ReportTargetsMatrix({ template, values, onChange, onBulkChange }) {
  const [year, setYear] = useStateRp(2026);
  const [query, setQuery] = useStateRp("");
  const months = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
  if (!template) return null;
  const actuals = new Map((template.actuals || []).map(row => [`${row.name}|${row.year}|${row.month}`, row]));
  const normalizedQuery = query.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const entities = (template.entities || []).filter(entity => entity.name.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().includes(normalizedQuery));
  const entityByName = new Map((template.entities || []).map(entity => [rpTargetNameKey(entity.name), entity]));
  const pasteMatrix = (event, startRow, startMonth) => {
    const clipboard = event.clipboardData?.getData("text/plain") || "";
    if (!clipboard) return;
    const rows = clipboard.replace(/\r/g, "").split("\n").filter((row, index, all) => row.length || index < all.length - 1).map(row => row.split("\t"));
    const updates = {};
    rows.forEach((cells, rowOffset) => {
      let targetEntity = entities[startRow + rowOffset];
      let firstValueColumn = 0;
      if (cells.length > 1 && rpTargetPasteNumber(cells[0]) === null) {
        targetEntity = entityByName.get(rpTargetNameKey(cells[0])) || targetEntity;
        firstValueColumn = 1;
      }
      if (!targetEntity) return;
      cells.slice(firstValueColumn).forEach((cell, columnOffset) => {
        const month = startMonth + columnOffset;
        if (month > 12) return;
        const parsed = rpTargetPasteNumber(cell);
        if (parsed !== null) updates[`${targetEntity.name}|${year}|${month}`] = parsed;
      });
    });
    if (Object.keys(updates).length) {
      event.preventDefault();
      onBulkChange(updates);
    }
  };
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginBottom: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", gap: 6 }}>
          {(template.years || [2025, 2026]).map(item => <button key={item} type="button" onClick={() => setYear(Number(item))} className="pill" style={{ padding: "7px 13px", border: "1px solid " + (year === Number(item) ? "var(--green)" : "var(--line)"), background: year === Number(item) ? "var(--green-soft)" : "var(--surface)", color: year === Number(item) ? "var(--green-700)" : "var(--muted)", fontWeight: 850 }}>{item}</button>)}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 7, border: "1px solid var(--line)", borderRadius: 9, padding: "0 10px", height: 36, minWidth: 260 }}>
          <Icon name="search" size={14} style={{ color: "var(--muted)" }} />
          <input value={query} onChange={event => setQuery(event.target.value)} placeholder={`Buscar ${String(template.dimensionLabel || "responsable").toLowerCase()}…`} style={{ border: 0, outline: 0, flex: 1, background: "transparent", fontSize: 12.5 }} />
        </div>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 7, margin: "-3px 0 10px", color: "var(--muted)", fontSize: 11.5 }}>
        <Icon name="copy" size={13} />
        Copia un bloque de Excel y pégalo desde cualquier mes; se llenarán filas y meses en el mismo orden. También acepta una primera columna con nombres.
      </div>
      <div style={{ overflowX: "auto", border: "1px solid var(--line)", borderRadius: 12 }}>
        <table style={{ borderCollapse: "collapse", minWidth: 1620, width: "100%", tableLayout: "fixed" }}>
          <thead><tr style={{ background: "var(--surface-2)" }}>
            <th style={{ width: 210, textAlign: "left", padding: "10px 12px", position: "sticky", left: 0, zIndex: 2, background: "var(--surface-2)", borderBottom: "1px solid var(--line)", fontSize: 10.5, color: "var(--muted)", textTransform: "uppercase" }}>{template.dimensionLabel}</th>
            {months.map(month => <th key={month} style={{ width: 116, padding: "10px 7px", borderBottom: "1px solid var(--line)", fontSize: 10.5, color: "var(--muted)", textTransform: "uppercase" }}>{month}</th>)}
          </tr></thead>
          <tbody>{entities.map((entity, rowIndex) => <tr key={entity.name} style={{ borderBottom: "1px solid var(--line-2)" }}>
            <td style={{ position: "sticky", left: 0, zIndex: 1, background: "var(--surface)", padding: "9px 12px" }}>
              <div style={{ fontSize: 12.5, fontWeight: 800, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={entity.name}>{entity.name}</div>
              <div className="mono" style={{ fontSize: 9.5, color: "var(--muted)", marginTop: 2 }}>{Number(entity.operations || 0).toLocaleString("es-PE")} ops · ROF {rpPen(entity.rof)}</div>
            </td>
            {months.map((_month, index) => {
              const month = index + 1;
              const key = `${entity.name}|${year}|${month}`;
              const actual = actuals.get(key);
              return <td key={key} style={{ padding: "7px", verticalAlign: "top" }}>
                <input type="number" min="0" step="100" aria-label={`Meta ${entity.name} ${year}-${month}`} value={values[key] ?? ""} onChange={event => onChange(key, event.target.value)} onPaste={event => pasteMatrix(event, rowIndex, month)} placeholder="Meta" className="mono" style={{ width: "100%", height: 32, borderRadius: 7, border: "1px solid " + (values[key] !== undefined && values[key] !== "" ? "var(--green)" : "var(--line)"), padding: "0 7px", fontSize: 11.5, fontWeight: 750, outline: 0 }} />
                <div className="mono" title="ROF real del detalle" style={{ marginTop: 4, fontSize: 9.5, color: actual ? "var(--blue)" : "var(--muted-2)", whiteSpace: "nowrap" }}>Real: {actual ? rpPen(actual.actualRof) : "—"}</div>
              </td>;
            })}
          </tr>)}</tbody>
        </table>
      </div>
      {!entities.length && <div style={{ padding: 18, textAlign: "center", color: "var(--muted)", fontSize: 12.5 }}>No hay responsables con ese filtro.</div>}
    </div>
  );
}

/* ---------------- main view ---------------- */
function ReportsView({ navigate, viewParams = {} }) {
  const [context, setContext] = useStateRp(null);
  const [contextLoading, setContextLoading] = useStateRp(true);
  const [targets, setTargets] = useStateRp([]);
  const [targetsLoading, setTargetsLoading] = useStateRp(true);
  const [uploading, setUploading] = useStateRp(false);
  const [deletingIds, setDeletingIds] = useStateRp([]);
  const [notice, setNotice] = useStateRp("");
  const [cutoff, setCutoff] = useStateRp(() => viewParams.cutoff || rpLocalDate());
  const [dragOver, setDragOver] = useStateRp(false);
  const [loading, setLoading] = useStateRp(false);
  const [error, setError] = useStateRp("");
  const [payload, setPayload] = useStateRp(null);
  const [executive, setExecutive] = useStateRp(viewParams.executive || "");
  const [dimension, setDimension] = useStateRp("executive");
  const [targetTemplate, setTargetTemplate] = useStateRp(null);
  const [matrixValues, setMatrixValues] = useStateRp({});
  const [matrixLoading, setMatrixLoading] = useStateRp(false);
  const [matrixSaveState, setMatrixSaveState] = useStateRp("");
  const [tip, showTip, hideTip] = useChartTip();
  const fileRef = useRefRp(null);
  const analyzeControllerRef = useRefRp(null);
  const requestIdRef = useRefRp(0);
  const resultsRef = useRefRp(null);
  const autoRunRef = useRefRp("");
  const suppressDefaultRef = useRefRp(false);
  const routeKeyRef = useRefRp("");
  const reportsMountedRef = useRefRp(true);
  const reportsRouteRef = useRefRp(null);
  const targetsRef = useRefRp(targets);
  const uploadControllerRef = useRefRp(null);
  const uploadRequestIdRef = useRefRp(0);
  const deleteRequestsRef = useRefRp(new Map());
  const matrixSaveControllerRef = useRefRp(null);
  const matrixSaveTimerRef = useRefRp(null);
  reportsRouteRef.current = {
    target: viewParams.target || "",
    signature: [viewParams.target || "", viewParams.cutoff || "", viewParams.executive || "", viewParams.run || ""].join("|"),
  };
  targetsRef.current = targets;
  const selectedTarget = targets.find(item => item.id === viewParams.target) || null;

  const invalidateAnalysis = () => {
    requestIdRef.current += 1;
    analyzeControllerRef.current?.abort();
    analyzeControllerRef.current = null;
    setLoading(false);
    setPayload(null);
  };

  useEffectRp(() => {
    const cartera = window.KYO.currentTraderName ? window.KYO.currentTraderName() : "";
    const controller = new AbortController();
    fetch(`/api/reports/context?cartera=${encodeURIComponent(cartera)}`, { signal: controller.signal })
      .then(r => r.json())
      .then(data => setContext(data))
      .catch(error => { if (error.name !== "AbortError") setContext({ ready: false }); })
      .finally(() => { if (!controller.signal.aborted) setContextLoading(false); });
    return () => controller.abort();
  }, []);

  useEffectRp(() => {
    if (!context?.ready) return undefined;
    const cartera = window.KYO.currentTraderName ? window.KYO.currentTraderName() : "";
    const controller = new AbortController();
    setMatrixLoading(true); setError(""); setTargetTemplate(null);
    fetch(`/api/reports/target-template?cartera=${encodeURIComponent(cartera)}&dimension=${encodeURIComponent(dimension)}`, { signal: controller.signal })
      .then(async response => { const data = await response.json(); if (!response.ok) throw new Error(data.detail || "No se pudo generar la tabla de metas"); return data; })
      .then(data => {
        setTargetTemplate(data);
        const storageKey = `kyo_report_targets_v2:${context.filename || "detalle"}:${dimension}`;
        try {
          const localSaved = JSON.parse(localStorage.getItem(storageKey) || "{}");
          const serverSaved = data.savedTargets && typeof data.savedTargets === "object" ? data.savedTargets : {};
          const saved = Object.keys(serverSaved).length ? serverSaved : localSaved;
          setMatrixValues(saved && typeof saved === "object" ? saved : {});
        } catch (e) { setMatrixValues({}); }
        setMatrixSaveState(data.targetsUpdatedAt ? "Guardado" : "");
      })
      .catch(loadError => { if (loadError.name !== "AbortError") setError(loadError.message); })
      .finally(() => { if (!controller.signal.aborted) setMatrixLoading(false); });
    return () => controller.abort();
  }, [context?.ready, context?.filename, dimension]);

  useEffectRp(() => {
    if (!targetTemplate || targetTemplate.dimension !== dimension) return undefined;
    const storageKey = `kyo_report_targets_v2:${context?.filename || "detalle"}:${dimension}`;
    try { localStorage.setItem(storageKey, JSON.stringify(matrixValues)); } catch (e) {}
    if (matrixSaveTimerRef.current) window.clearTimeout(matrixSaveTimerRef.current);
    matrixSaveControllerRef.current?.abort();
    setMatrixSaveState("Guardando…");
    matrixSaveTimerRef.current = window.setTimeout(() => {
      const controller = new AbortController();
      matrixSaveControllerRef.current = controller;
      const nonEmpty = Object.fromEntries(Object.entries(matrixValues).filter(([_key, value]) => value !== "" && value != null));
      fetch("/api/reports/target-matrix", {
        method: "POST", signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          cartera: window.KYO.currentTraderName ? window.KYO.currentTraderName() : "",
          dimension, values: nonEmpty,
        }),
      })
        .then(async response => { const data = await response.json(); if (!response.ok) throw new Error(data.detail || "No se pudieron guardar las metas"); return data; })
        .then(() => { if (!controller.signal.aborted) setMatrixSaveState("Guardado"); })
        .catch(saveError => { if (saveError.name !== "AbortError") setMatrixSaveState("Error al guardar"); });
    }, 600);
    return () => {
      if (matrixSaveTimerRef.current) window.clearTimeout(matrixSaveTimerRef.current);
      matrixSaveControllerRef.current?.abort();
    };
  }, [matrixValues, targetTemplate, context?.filename, dimension]);

  useEffectRp(() => {
    let cancelled = false;
    setTargetsLoading(true);
    fetch("/api/reports/targets")
      .then(async r => { const data = await r.json(); if (!r.ok) throw new Error(data.detail || "No se pudo cargar el historial"); return data; })
      .then(data => { if (!cancelled) setTargets(Array.isArray(data.items) ? data.items : []); })
      .catch(e => { if (!cancelled) setError(e.message); })
      .finally(() => { if (!cancelled) setTargetsLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffectRp(() => {
    setCutoff(viewParams.cutoff || rpLocalDate());
    setExecutive(viewParams.executive || "");
  }, [viewParams.cutoff, viewParams.executive]);

  useEffectRp(() => {
    const routeKey = [viewParams.target || "", viewParams.cutoff || "", viewParams.executive || "", viewParams.run || ""].join("|");
    if (routeKeyRef.current !== routeKey) {
      invalidateAnalysis();
      routeKeyRef.current = routeKey;
    }
    if (viewParams.run !== "1") autoRunRef.current = "";
  }, [viewParams.target, viewParams.cutoff, viewParams.executive, viewParams.run]);

  useEffectRp(() => {
    if (targetsLoading) return;
    if (viewParams.target) {
      if (!targets.some(item => item.id === viewParams.target)) {
        invalidateAnalysis();
        setNotice("La meta de esta dirección ya no está disponible.");
        suppressDefaultRef.current = true;
        navigate("reports", { cutoff: viewParams.cutoff || cutoff }, { replace: true });
      }
      return;
    }
    if (targets.length && !suppressDefaultRef.current) {
      navigate("reports", { target: targets[0].id, cutoff: viewParams.cutoff || cutoff }, { replace: true });
    }
  }, [targetsLoading, targets, viewParams.target]);

  useEffectRp(() => () => {
    reportsMountedRef.current = false;
    requestIdRef.current += 1;
    analyzeControllerRef.current?.abort();
    uploadRequestIdRef.current += 1;
    uploadControllerRef.current?.abort();
    deleteRequestsRef.current.forEach(entry => entry.controller.abort());
    deleteRequestsRef.current.clear();
    if (matrixSaveTimerRef.current) window.clearTimeout(matrixSaveTimerRef.current);
    matrixSaveControllerRef.current?.abort();
  }, []);

  const runAnalysis = (targetId, runCutoff, runExecutive) => {
    if (!targetId) { setError("Selecciona una meta guardada."); return; }
    analyzeControllerRef.current?.abort();
    const controller = new AbortController();
    analyzeControllerRef.current = controller;
    const requestId = ++requestIdRef.current;
    setLoading(true); setError("");
    const form = new FormData();
    form.set("target_id", targetId);
    form.set("cutoff", runCutoff || "");
    form.set("cartera", window.KYO.currentTraderName ? window.KYO.currentTraderName() : "");
    form.set("executive", runExecutive || "");
    fetch("/api/reports/analyze", { method: "POST", body: form, signal: controller.signal })
      .then(async r => { const data = await r.json(); if (!r.ok) { const failure = new Error(data.detail || "No se pudo generar el reporte"); failure.status = r.status; throw failure; } return data; })
      .then(data => {
        if (requestId !== requestIdRef.current) return;
        setPayload(data);
        if (data.target) setTargets(prev => [data.target, ...prev.filter(item => item.id !== data.target.id)]);
        setExecutive(runExecutive || "");
        window.requestAnimationFrame(() => resultsRef.current?.focus());
      })
      .catch(e => {
        if (requestId === requestIdRef.current && e.name !== "AbortError") {
          if (e.status === 404) {
            suppressDefaultRef.current = true;
            setTargets(prev => prev.filter(item => item.id !== targetId));
            setPayload(null); setNotice("La meta guardada fue eliminada; selecciona o sube otra.");
            navigate("reports", { cutoff: runCutoff }, { replace: true });
          } else setError(e.message);
        }
      })
      .finally(() => {
        if (requestId === requestIdRef.current) {
          analyzeControllerRef.current = null;
          setLoading(false);
        }
      });
  };

  useEffectRp(() => {
    if (targetsLoading || viewParams.run !== "1" || !selectedTarget || !context?.ready) return;
    const key = [viewParams.target, viewParams.cutoff || cutoff, viewParams.executive || ""].join("|");
    if (autoRunRef.current === key) return;
    autoRunRef.current = key;
    runAnalysis(viewParams.target, viewParams.cutoff || cutoff, viewParams.executive || "");
  }, [targetsLoading, selectedTarget?.id, context?.ready, viewParams.target, viewParams.cutoff, viewParams.executive, viewParams.run]);

  const chooseTarget = item => {
    invalidateAnalysis();
    suppressDefaultRef.current = false;
    autoRunRef.current = "";
    setError(""); setNotice("");
    navigate("reports", { target: item.id, cutoff });
  };

  const uploadTarget = file => {
    if (!file || uploading) return;
    invalidateAnalysis();
    uploadControllerRef.current?.abort();
    const controller = new AbortController();
    uploadControllerRef.current = controller;
    const requestId = ++uploadRequestIdRef.current;
    const routeSignature = reportsRouteRef.current.signature;
    setUploading(true); setError(""); setNotice("");
    const form = new FormData(); form.set("file", file);
    fetch("/api/reports/targets", { method: "POST", body: form, signal: controller.signal })
      .then(async r => { const data = await r.json(); if (!r.ok) throw new Error(data.detail || "No se pudo guardar la meta"); return data; })
      .then(data => {
        if (!reportsMountedRef.current || requestId !== uploadRequestIdRef.current || controller.signal.aborted) return;
        const sameRoute = reportsRouteRef.current.signature === routeSignature;
        if (sameRoute) suppressDefaultRef.current = false;
        else if (!reportsRouteRef.current.target) suppressDefaultRef.current = true;
        targetsRef.current = [data.item, ...targetsRef.current.filter(item => item.id !== data.item.id)];
        setTargets(prev => [data.item, ...prev.filter(item => item.id !== data.item.id)]);
        setNotice(data.deduplicated ? "La meta ya existía; se actualizó su último uso." : "Meta validada y guardada localmente.");
        if (sameRoute) navigate("reports", { target: data.item.id, cutoff });
      })
      .catch(e => { if (reportsMountedRef.current && requestId === uploadRequestIdRef.current && e.name !== "AbortError") setError(e.message); })
      .finally(() => {
        if (reportsMountedRef.current && requestId === uploadRequestIdRef.current) {
          uploadControllerRef.current = null;
          setUploading(false);
          if (fileRef.current) fileRef.current.value = "";
        }
      });
  };

  const deleteTarget = item => {
    if (deletingIds.includes(item.id)) return;
    if (!window.confirm(`¿Eliminar ${item.filename} del historial local?`)) return;
    const previous = deleteRequestsRef.current.get(item.id);
    previous?.controller.abort();
    const controller = new AbortController();
    const operation = { controller, token: Symbol(item.id) };
    deleteRequestsRef.current.set(item.id, operation);
    setDeletingIds(prev => prev.includes(item.id) ? prev : [...prev, item.id]);
    fetch(`/api/reports/targets/${encodeURIComponent(item.id)}`, { method: "DELETE", signal: controller.signal })
      .then(async r => { const data = await r.json(); if (!r.ok) throw new Error(data.detail || "No se pudo eliminar la meta"); return data; })
      .then(() => {
        if (!reportsMountedRef.current || controller.signal.aborted || deleteRequestsRef.current.get(item.id)?.token !== operation.token) return;
        const activeNow = reportsRouteRef.current.target === item.id;
        const remaining = targetsRef.current.filter(row => row.id !== item.id);
        targetsRef.current = remaining;
        setTargets(prev => prev.filter(row => row.id !== item.id));
        setNotice("Meta eliminada del historial local.");
        if (activeNow) {
          invalidateAnalysis();
          autoRunRef.current = "";
          const next = remaining[0];
          navigate("reports", next ? { target: next.id, cutoff } : { cutoff }, { replace: true });
        }
      })
      .catch(e => { if (reportsMountedRef.current && e.name !== "AbortError" && deleteRequestsRef.current.get(item.id)?.token === operation.token) setError(e.message); })
      .finally(() => {
        const current = deleteRequestsRef.current.get(item.id)?.token === operation.token;
        if (current) deleteRequestsRef.current.delete(item.id);
        if (reportsMountedRef.current && current) setDeletingIds(prev => prev.filter(id => id !== item.id));
      });
  };

  const matrixRows = targetTemplate ? (targetTemplate.entities || []).flatMap(entity =>
    (targetTemplate.years || [2025, 2026]).flatMap(year => Array.from({ length: 12 }, (_unused, index) => {
      const month = index + 1;
      const key = `${entity.name}|${year}|${month}`;
      const raw = matrixValues[key];
      return { name: entity.name, year, month, target: raw === "" || raw == null ? null : Number(raw) };
    }))
  ) : [];

  const runMatrixAnalysis = (runExecutive = executive) => {
    if (!targetTemplate || !matrixRows.length) { setError("Espera a que termine de generarse la tabla de metas."); return; }
    analyzeControllerRef.current?.abort();
    const controller = new AbortController();
    analyzeControllerRef.current = controller;
    const requestId = ++requestIdRef.current;
    setLoading(true); setError(""); setNotice("");
    const form = new FormData();
    form.set("targets_json", JSON.stringify(matrixRows));
    form.set("dimension", dimension);
    form.set("cutoff", cutoff || "");
    form.set("cartera", window.KYO.currentTraderName ? window.KYO.currentTraderName() : "");
    form.set("executive", runExecutive || "");
    fetch("/api/reports/analyze", { method: "POST", body: form, signal: controller.signal })
      .then(async response => { const data = await response.json(); if (!response.ok) throw new Error(data.detail || "No se pudo generar el reporte"); return data; })
      .then(data => {
        if (requestId !== requestIdRef.current) return;
        setPayload(data); setExecutive(runExecutive || "");
        window.requestAnimationFrame(() => resultsRef.current?.focus());
      })
      .catch(runError => { if (requestId === requestIdRef.current && runError.name !== "AbortError") setError(runError.message); })
      .finally(() => {
        if (requestId === requestIdRef.current) { analyzeControllerRef.current = null; setLoading(false); }
      });
  };

  const onSubmit = e => {
    e.preventDefault();
    invalidateAnalysis();
    runMatrixAnalysis(executive || "");
  };
  const onCutoffChange = value => { invalidateAnalysis(); setCutoff(value); };
  const onExecutiveChange = value => { invalidateAnalysis(); setExecutive(value); window.setTimeout(() => runMatrixAnalysis(value), 0); };

  if (contextLoading) {
    return <div className="fade-up" style={{ maxWidth: 1180, margin: "0 auto", padding: "60px 0", textAlign: "center", color: "var(--muted)" }}>Cargando…</div>;
  }

  if (!context?.ready) {
    return (
      <div className="fade-up" style={{ maxWidth: 640, margin: "80px auto", textAlign: "center" }}>
        <div style={{ width: 56, height: 56, borderRadius: 16, background: "var(--surface-3)", display: "grid", placeItems: "center", margin: "0 auto 16px" }}>
          <Icon name="compare" size={24} strokeWidth={1.7} style={{ color: "var(--muted)" }} />
        </div>
        <h2 style={{ margin: "0 0 8px", fontSize: 19, fontWeight: 800 }}>Carga primero el detalle de operaciones</h2>
        <p style={{ margin: "0 0 20px", fontSize: 13.5, color: "var(--muted)" }}>Reportes FX genera responsables, resultados y la matriz editable de metas desde el detalle. Sube el detalle en Fuentes de datos para continuar.</p>
        <button onClick={() => navigate("data")} className="pill" style={{ background: "var(--green)", color: "#fff", padding: "10px 18px", fontSize: 13.5, fontWeight: 700, cursor: "pointer", border: "none" }}>Ir a Fuentes de datos</button>
      </div>
    );
  }

  const corporate = payload?.source_schema === "corporativa_grupos";
  const dashboard = payload?.dashboard;
  const years = dashboard?.period?.years || [];

  return (
    <div className="fade-up rp-page" style={{ maxWidth: 1180, margin: "0 auto" }}>
      <ChartTooltip tip={tip} />
      <div style={{ marginBottom: 22 }}>
        <div className="eyebrow">Control comercial</div>
        <h1 style={{ margin: "6px 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>Reporte de avances FX</h1>
        <p style={{ margin: 0, fontSize: 14.5, color: "var(--muted)" }}>Cruza las cifras oficiales de metas con tus operaciones activas para explicar ROF, volumen y comportamiento comercial.</p>
      </div>

      <div className="card" style={{ padding: 20, marginBottom: 20, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 14, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Icon name="database" size={18} strokeWidth={1.8} style={{ color: "var(--green-700)" }} />
          <div>
            <div style={{ fontSize: 13.5, fontWeight: 700 }}>{context.filename || "Operaciones activas"}</div>
            <div style={{ fontSize: 12, color: "var(--muted)" }}>{(context.rows || 0).toLocaleString()} filas · fuente de solo lectura</div>
          </div>
        </div>
        <span className="pill" style={{ background: "var(--green-soft)", color: "var(--green-700)" }}>Datos ya cargados en HE</span>
      </div>

      <form onSubmit={onSubmit} className="card" style={{ padding: 20, marginBottom: 20 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 14, flexWrap: "wrap", marginBottom: 14 }}>
          <div>
            <div className="eyebrow">Metas mensuales 2025–2026</div>
            <h3 style={{ margin: "4px 0", fontSize: 17, fontWeight: 850 }}>Completa las metas de ROF sobre los responsables detectados</h3>
            <p style={{ margin: 0, color: "var(--muted)", fontSize: 12.5 }}>El ROF real usa todos los canales del detalle. Tus metas se guardan automáticamente y se recuperan en la próxima carga.</p>
          </div>
          <div style={{ display: "flex", gap: 10, alignItems: "flex-end", flexWrap: "wrap" }}>
            <label style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 10.5, fontWeight: 800, color: "var(--muted)", textTransform: "uppercase" }}>Agrupar por
              <select value={dimension} onChange={event => { invalidateAnalysis(); setExecutive(""); setDimension(event.target.value); }} style={{ height: 38, minWidth: 150, borderRadius: 9, border: "1px solid var(--line)", padding: "0 10px", background: "var(--surface)", fontSize: 12.5, fontWeight: 750, textTransform: "none" }}>
                {(targetTemplate?.dimensions || [{ id: "executive", label: "Ejecutivo" }, { id: "trader", label: "Trader" }, { id: "portfolio", label: "Cartera" }]).map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </label>
            <label style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: 10.5, fontWeight: 800, color: "var(--muted)", textTransform: "uppercase" }}>Fecha de corte
              <input id="rp-cutoff" type="date" value={cutoff} onChange={event => onCutoffChange(event.target.value)} style={{ width: 160, height: 38, padding: "0 12px", borderRadius: 9, border: "1px solid var(--line)", fontSize: 13 }} />
            </label>
          </div>
        </div>

        {matrixLoading ? <div style={{ padding: 34, textAlign: "center", color: "var(--muted)" }}>Generando responsables y resultados mensuales desde el detalle…</div>
          : <ReportTargetsMatrix template={targetTemplate} values={matrixValues} onChange={(key, value) => setMatrixValues(previous => ({ ...previous, [key]: value }))} onBulkChange={updates => setMatrixValues(previous => ({ ...previous, ...updates }))} />}

        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 16, gap: 12, flexWrap: "wrap" }}>
          <span role={error ? "alert" : "status"} aria-live={error ? "assertive" : "polite"} style={{ fontSize: 12.5, color: error ? "var(--reject)" : matrixSaveState === "Error al guardar" ? "var(--reject)" : "var(--muted)" }}>{error || notice || (loading ? "Procesando el reporte…" : `${targetTemplate?.entities?.length || 0} ${String(targetTemplate?.dimensionLabel || "responsables").toLowerCase()} detectados · ${matrixSaveState || "sin metas guardadas"}`)}</span>
          <button type="submit" disabled={loading || matrixLoading || !targetTemplate} className="pill" style={{
            background: loading || matrixLoading || !targetTemplate ? "var(--muted-2)" : "var(--green)", color: "#fff", padding: "10px 20px", fontSize: 13.5, fontWeight: 700,
            cursor: loading || matrixLoading || !targetTemplate ? "default" : "pointer", border: "none",
          }}>{loading ? "Procesando…" : "Generar reporte"}</button>
        </div>
      </form>

      {dashboard && (
        <div>
          <div ref={resultsRef} tabIndex="-1" aria-label="Resultados del reporte" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14, flexWrap: "wrap", gap: 10 }}>
            <div>
              <div className="eyebrow">Resultados</div>
              <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--muted)" }}>{dashboard.period.current} vs. {dashboard.period.previous} · corte {dashboard.period.cutoff}</p>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              {dashboard.filters.executives.length > 0 && (
                <label style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12, color: "var(--muted)", fontWeight: 700 }}>
                  {dashboard.filters.dimensionLabel || "Ejecutivo"}
                  <select aria-label="Filtrar por ejecutivo" value={executive} onChange={e => onExecutiveChange(e.target.value)} style={{ height: 36, padding: "0 10px", borderRadius: 9, border: "1px solid var(--line)", fontSize: 12.5 }}>
                    <option value="">Todos</option>
                    {dashboard.filters.executives.map(name => <option key={name} value={name}>{name}</option>)}
                  </select>
                </label>
              )}
              <a href={`/api/reports/export/${payload.token}`} className="pill" style={{ background: "var(--surface-2)", border: "1px solid var(--line)", color: "var(--ink-2)", fontWeight: 700 }}>Descargar Excel</a>
            </div>
          </div>

          {(payload.warnings?.length > 0 || payload.matching?.unmatched_targets?.length > 0) && (
            <div className="card" style={{ padding: 14, marginBottom: 16, background: "var(--gold-soft)", border: "1px solid var(--gold)" }}>
              {[...(payload.warnings || []), ...(payload.matching.unmatched_targets.length ? [`Sin match en detalle: ${payload.matching.unmatched_targets.join(", ")}`] : [])].map((w, i) => (
                <div key={i} style={{ fontSize: 12.5, color: "var(--ink-2)" }}>{w}</div>
              ))}
            </div>
          )}

          <ReportKpis items={[
            { label: "ROF acumulado", value: rpPen(dashboard.summary.current_rof), sub: corporate ? "Excel Corporativa por grupos" : "detalle de operaciones · PEN" },
            { label: "Volumen acumulado", value: rpUsd(dashboard.summary.current_volume), sub: "detalle de operaciones" },
            { label: "Spread promedio", value: rpFmt(dashboard.summary.current_spread, 1), sub: "detalle de operaciones" },
            { label: "Clientes únicos", value: rpFmt(dashboard.summary.current_clients, 0), sub: "detalle de operaciones" },
          ]} />

          {corporate && dashboard.group_progress.available && (
            <div style={{ marginTop: 20 }}>
              <div className="eyebrow" style={{ marginBottom: 4 }}>Corporativa</div>
              <h3 style={{ margin: "0 0 12px", fontSize: 17, fontWeight: 800 }}>Avance acumulado por grupo</h3>
              <ReportKpis items={[
                { label: "Meta acumulada", value: rpPen(dashboard.group_progress.summary.target), sub: "fuente oficial Corporativa · PEN" },
                { label: "ROF acumulado", value: rpPen(dashboard.group_progress.summary.official_rof), sub: "fuente oficial Corporativa · PEN" },
                { label: "Avance", value: dashboard.group_progress.summary.progress == null ? "—" : `${rpFmt(dashboard.group_progress.summary.progress, 1)}%`, sub: "ROF / Meta" },
              ]} />
              <div style={{ marginTop: 16 }}>
                <ChartCard title="Avance por grupo" subtitle="ROF acumulado como porcentaje de la meta oficial" full>
                  <GroupProgressBars rows={dashboard.group_progress.groups} showTip={showTip} hideTip={hideTip} />
                </ChartCard>
              </div>
              <div className="card" style={{ padding: 18, marginTop: 16 }}>
                <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Detalle oficial por ejecutivo</h3>
                <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Las filas "Total" se separan para evitar doble conteo</p>
                <ReportTable columns={[
                  { key: "group", label: "Grupo" }, { key: "executive", label: "Ejecutivo" },
                  { key: "target", label: "Meta", format: rpPen }, { key: "official_rof", label: "ROF", format: rpPen },
                  { key: "calculated_progress", label: "Avance", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
                  { key: "reported_progress", label: "Avance informado", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
                ]} rows={dashboard.group_progress.executives} />
              </div>
              <div className="card" style={{ padding: 18, marginTop: 16 }}>
                <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Conciliación Excel Corporativa vs. operaciones</h3>
                <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Compara el ROF acumulado oficial con el detalle al mismo corte</p>
                <ReportTable columns={[
                  { key: "group", label: "Grupo" }, { key: "executive", label: "Ejecutivo" },
                  { key: "official_rof", label: "ROF Excel", format: rpPen }, { key: "detail_rof", label: "ROF detalle", format: rpPen },
                  { key: "rof_difference", label: "Diferencia", format: rpPen, tone: v => Math.abs(v || 0) <= 1 ? "positive" : "negative" },
                  { key: "detail_volume", label: "Volumen detalle", format: rpUsd }, { key: "operations", label: "Operaciones" },
                ]} rows={dashboard.tables.group_reconciliation} />
              </div>
            </div>
          )}

          <div className="rp-chart-grid">
            <ChartCard title="ROF mensual" subtitle={corporate ? "Comparativo mensual desde el detalle · miles de PEN" : "Comparativo mensual y metas editadas · miles de PEN"} delta={dashboard.charts.rof.variation}
              legend={rpYearLegend(years, corporate ? [] : [{ label: `Meta ${years[0]}`, color: "var(--gold-600)" }, { label: `Meta ${years[1]}`, color: "var(--blue)" }])}
              downloadSpec={{ filename: `rof_${dashboard.period.current}`, rows: dashboard.charts.rof.rows, columns: [{ label: "Mes", key: "label" }, { label: `ROF ${years[0]}`, key: `rof_${years[0]}` }, { label: `Meta ${years[0]}`, key: `target_${years[0]}` }, { label: `ROF ${years[1]}`, key: `rof_${years[1]}` }, { label: `Meta ${years[1]}`, key: `target_${years[1]}` }] }}>
              <GroupedBarChart rows={dashboard.charts.rof.rows} years={years} field="rof" showTarget={!corporate} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Volumen mensual" subtitle={corporate ? "Comparativo mensual desde el detalle · miles" : "Comparativo mensual oficial · miles"} delta={dashboard.charts.volume.variation}
              legend={rpYearLegend(years)}
              downloadSpec={{ filename: `volumen_${dashboard.period.current}`, rows: dashboard.charts.volume.rows, columns: [{ label: "Mes", key: "label" }, { label: `Volumen ${years[0]}`, key: `volume_${years[0]}` }, { label: `Volumen ${years[1]}`, key: `volume_${years[1]}` }] }}>
              <GroupedBarChart rows={dashboard.charts.volume.rows} years={years} field="volume" showTarget={false} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Spread promedio" subtitle="Calculado desde el detalle" delta={dashboard.charts.spread.variation}
              legend={rpYearLegend(years)}
              downloadSpec={{ filename: `spread_${dashboard.period.current}`, rows: dashboard.charts.spread.rows, columns: [{ label: "Mes", key: "label" }, { label: String(years[0]), key: String(years[0]) }, { label: String(years[1]), key: String(years[1]) }] }}>
              <LineSeriesChart rows={dashboard.charts.spread.rows} years={years} digits={1} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Clientes únicos" subtitle="Calculado desde el detalle" delta={dashboard.charts.clients.variation}
              legend={rpYearLegend(years)}
              downloadSpec={{ filename: `clientes_${dashboard.period.current}`, rows: dashboard.charts.clients.rows, columns: [{ label: "Mes", key: "label" }, { label: String(years[0]), key: String(years[0]) }, { label: String(years[1]), key: String(years[1]) }] }}>
              <LineSeriesChart rows={dashboard.charts.clients.rows} years={years} digits={0} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Tipo de operación" subtitle="Participación por volumen"
              downloadSpec={{ filename: "tipo_operacion", rows: dashboard.charts.operation_types, columns: [{ label: "Tipo", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] }}>
              <DonutChart rows={dashboard.charts.operation_types} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Producto" subtitle="Participación por volumen"
              downloadSpec={{ filename: "productos", rows: dashboard.charts.products, columns: [{ label: "Producto", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] }}>
              <DonutChart rows={dashboard.charts.products} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Canales" subtitle="Distribución porcentual por canal" full
              downloadSpec={{ filename: "canales", rows: dashboard.charts.channels, columns: [{ label: "Canal", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] }}>
              <ChannelTreemap rows={dashboard.charts.channels} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Top 10 clientes por volumen" subtitle="Aporte de Volumen USD en el periodo · miles" full
              downloadSpec={{ filename: "top_10_clientes_volumen", rows: dashboard.charts.top_clients_volume, columns: [{ label: "Cliente", key: "label" }, { label: "Volumen", key: "value" }] }}>
              <TopClientsBars rows={dashboard.charts.top_clients_volume} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
            <ChartCard title="Top 3 por ejecutivo" subtitle="Participación del ROF actual · visual limitada a 0–100%; CSV conserva valores calculados" full
              downloadSpec={{ filename: "top_3_por_ejecutivo", rows: dashboard.charts.top3_by_executive, columns: [{ label: "Ejecutivo", key: "label" }, { label: "Top 3 %", key: "top3" }, { label: "Otros %", key: "others" }, { label: "ROF Top 3", key: "top3_value" }, { label: "ROF total", key: "total_value" }, { label: "Clientes Top 3", key: "clients" }] }}>
              <Top3StackedChart rows={dashboard.charts.top3_by_executive} showTip={showTip} hideTip={hideTip} />
            </ChartCard>
          </div>

          <div className="card" style={{ padding: 18, marginTop: 16 }}>
            <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Top 3 clientes por ejecutivo · {dashboard.period.current}</h3>
            <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Participación del Top 3 frente a los demás clientes</p>
            <ReportTable columns={[
              { key: "label", label: "Ejecutivo" }, { key: "top3", label: "Top 3", format: v => `${rpFmt(v, 1)}%` },
              { key: "others", label: "Otros", format: v => `${rpFmt(v, 1)}%` }, { key: "top3_value", label: "ROF Top 3 (miles PEN)", format: rpThousands },
              { key: "total_value", label: "ROF total (miles PEN)", format: rpThousands }, { key: "clients", label: "Clientes Top 3" },
            ]} rows={dashboard.charts.top3_by_executive} />
          </div>

          {!corporate && (
            <div className="card" style={{ padding: 18, marginTop: 16 }}>
              <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Avance mensual y acumulado</h3>
              <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>El avance se recalcula como ROF oficial / Meta</p>
              <ReportTable columns={[
                { key: "label", label: "Mes" }, { key: "target", label: "Meta (miles PEN)", format: rpThousands }, { key: "rof", label: "ROF (miles PEN)", format: rpThousands },
                { key: "gap", label: "Gap (miles PEN)", format: rpThousands, tone: v => v >= 0 ? "positive" : "negative" },
                { key: "progress", label: "Avance", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
                { key: "target_cumulative", label: "Meta acum.", format: rpThousands }, { key: "rof_cumulative", label: "ROF acum.", format: rpThousands },
                { key: "gap_cumulative", label: "Gap acum.", format: rpThousands, tone: v => v >= 0 ? "positive" : "negative" },
                { key: "progress_cumulative", label: "Avance acum.", format: v => v == null ? "—" : `${rpFmt(v, 1)}%` },
              ]} rows={dashboard.tables.progress} />
            </div>
          )}

          <div className="card" style={{ padding: 18, marginTop: 16 }}>
            <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Tabla mensual</h3>
            <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>Base resumida para revisión y exportación</p>
            <ReportTable columns={[
              { key: "label", label: "Mes" },
              { key: `rof_${years[0]}`, label: `ROF ${years[0]} (miles PEN)`, format: rpThousands }, { key: `rof_${years[1]}`, label: `ROF ${years[1]} (miles PEN)`, format: rpThousands },
              { key: `target_${years[0]}`, label: `Meta ${years[0]} (miles PEN)`, format: rpThousands }, { key: `target_${years[1]}`, label: `Meta ${years[1]} (miles PEN)`, format: rpThousands },
              { key: `volume_${years[0]}`, label: `Vol. ${years[0]} (miles USD)`, format: rpThousands }, { key: `volume_${years[1]}`, label: `Vol. ${years[1]} (miles USD)`, format: rpThousands },
            ]} rows={dashboard.charts.rof.rows.map((row, index) => ({
              label: row.label,
              [`rof_${years[0]}`]: row[`rof_${years[0]}`], [`rof_${years[1]}`]: row[`rof_${years[1]}`],
              [`target_${years[0]}`]: row[`target_${years[0]}`], [`target_${years[1]}`]: row[`target_${years[1]}`],
              [`volume_${years[0]}`]: dashboard.charts.volume.rows[index]?.[`volume_${years[0]}`], [`volume_${years[1]}`]: dashboard.charts.volume.rows[index]?.[`volume_${years[1]}`],
            }))} />
          </div>

          {!corporate && (
            <div className="card" style={{ padding: 18, margin: "16px 0 40px" }}>
              <h3 style={{ margin: "0 0 4px", fontSize: 15, fontWeight: 700 }}>Detalle mensual por responsable</h3>
              <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--muted)" }}>ROF, volumen y operaciones reconstruidos desde el detalle cargado</p>
              <ReportTable columns={[
                { key: "year", label: "Año" }, { key: "month", label: "Mes" }, { key: "executive", label: dashboard.filters.dimensionLabel || "Responsable" },
                { key: "target", label: "Meta ROF (PEN)", format: rpPen }, { key: "detail_rof", label: "ROF real (PEN)", format: rpPen },
                { key: "detail_volume", label: "Volumen real (USD)", format: rpUsd },
                { key: "operations", label: "Operaciones" },
              ]} rows={dashboard.tables.reconciliation} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

Object.assign(window, { ReportsView, rpChartScale, rpClampPercentage, rpSerializeSvg, rpSvgDimensions, rpTooltipPosition });
