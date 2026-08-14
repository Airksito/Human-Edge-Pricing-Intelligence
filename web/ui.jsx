// ui.jsx — shared primitives. Exports to window.
const { useState, useEffect, useRef, useMemo } = React;

/* ---------------- Icons (clean line set) ---------------- */
const ICON_PATHS = {
  home: "M3 10.8 12 4l9 6.8M5 9.6V20h5v-5.5h4V20h5V9.6",
  users: "M16 18v-1.5A3.5 3.5 0 0 0 12.5 13h-5A3.5 3.5 0 0 0 4 16.5V18M10 9.5A3 3 0 1 0 10 3.5a3 3 0 0 0 0 6ZM20 18v-1.4a3.3 3.3 0 0 0-2.5-3.2M15.5 3.6a3 3 0 0 1 0 5.8",
  sliders: "M4 7h10M18 7h2M4 17h2M10 17h10M14 4v6M8 14v6",
  chat: "M4 5.5A1.5 1.5 0 0 1 5.5 4h13A1.5 1.5 0 0 1 20 5.5v9A1.5 1.5 0 0 1 18.5 16H9l-4 4v-4H5.5A1.5 1.5 0 0 1 4 14.5Z",
  database: "M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3ZM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  settings: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6ZM19.4 13.5a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1V21a2 2 0 1 1-4 0v-.2a1.6 1.6 0 0 0-2.7-1.1l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0-1.1-2.7H3a2 2 0 1 1 0-4h.2a1.6 1.6 0 0 0 1.1-2.7l-.1-.1A2 2 0 1 1 7 4.5l.1.1a1.6 1.6 0 0 0 1.8.3H9a1.6 1.6 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.2a1.6 1.6 0 0 0 2.7 1.1l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8V9a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.2a1.6 1.6 0 0 0-1.4.5Z",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM20 20l-3.5-3.5",
  bell: "M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0",
  chevronR: "M9 6l6 6-6 6",
  chevronD: "M6 9l6 6 6-6",
  chevronL: "M15 6l-6 6 6 6",
  arrowUp: "M12 19V5M6 11l6-6 6 6",
  arrowDn: "M12 5v14M6 13l6 6 6-6",
  arrowR: "M5 12h14M13 6l6 6-6 6",
  trendUp: "M3 17l6-6 4 4 8-8M21 7v5h-5",
  trendDn: "M3 7l6 6 4-4 8 8M21 17v-5h-5",
  check: "M4 12.5 9 17.5 20 6.5",
  x: "M6 6l12 12M18 6 6 18",
  alert: "M12 3 2.5 20h19L12 3ZM12 10v4M12 17.5v.01",
  info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM12 11v5M12 8v.01",
  sparkles: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3ZM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z",
  send: "M4.5 12 20 4.5 14 20l-3-6.5L4.5 12Z",
  zap: "M13 3 4 14h7l-1 7 9-11h-7l1-7Z",
  shield: "M12 3 5 6v6c0 4.4 3 7.6 7 9 4-1.4 7-4.6 7-9V6l-7-3Z",
  scale: "M12 4v16M7 20h10M6 8l-3 6h6L6 8ZM18 8l-3 6h6l-3-6ZM6 8h12M12 5l-6 3M12 5l6 3",
  target: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 11.5a.5.5 0 1 0 0 1 .5.5 0 0 0 0-1Z",
  clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM12 7v5l3.5 2",
  layers: "M12 3 3 8l9 5 9-5-9-5ZM3 13l9 5 9-5M3 17l9 5 9-5",
  refresh: "M20 11a8 8 0 1 0-2 5.3M20 5v5h-5",
  plus: "M12 5v14M5 12h14",
  building: "M5 21V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v16M9 21v-4h4v4M9 7h1M13 7h1M9 11h1M13 11h1M5 21h14",
  filter: "M4 5h16l-6 7v6l-4 2v-8L4 5Z",
  download: "M12 4v10M8 11l4 4 4-4M5 19h14",
  gauge: "M12 14a2 2 0 1 0 0-.01M12 14l4-4M5.5 17a9 9 0 1 1 13 0",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM5 20c0-3.3 3.1-5 7-5s7 1.7 7 5",
  doc: "M7 3h7l5 5v13a0 0 0 0 1 0 0H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM14 3v5h5M9 13h6M9 17h6",
  copy: "M9 9h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V10a1 1 0 0 1 1-1ZM5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1",
  bookmark: "M6 4h12v16l-6-4-6 4V4Z",
  compare: "M12 3v18M8 7H4l2-3 2 3ZM6 4v9M20 17h-4l2 3 2-3ZM18 20v-9",
  dot: "M12 12a1 1 0 1 0 0-.01",
  upload: "M12 16V4M8 8l4-4 4 4M5 19h14",
  trash: "M4 6h16M10 6V4h4v2M6 6v12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V6M10 11v5M14 11v5",
  edit: "M17 3l4 4L8 20l-5 1 1-5L17 3Z",
  tag: "M4 9V4a1 1 0 0 1 1-1h5l10 10-6 6L4 9ZM8 7a1 1 0 1 0 0-.01",
  pen: "M12 20h9M3 20l1.5-4.5L17 3l3 3L7.5 18.5 3 20Z",
  note: "M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM9 8h6M9 12h6M9 16h3",
  history: "M12 3a9 9 0 1 0 6 2.3M12 7v5l3 3M21 5.3l-3 .7",
  logOut: "M10 17l5-5-5-5M15 12H3M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7",
  globe: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20ZM2 12h20M12 2c2.5 2.7 4 6.1 4 10s-1.5 7.3-4 10c-2.5-2.7-4-6.1-4-10s1.5-7.3 4-10Z",
  external: "M15 3h6v6M21 3l-9 9M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h5",
  calendar: "M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1ZM4 10h16M8 3v4M16 3v4",
  phone: "M7.5 3.5h-3a1.5 1.5 0 0 0-1.5 1.6c.4 5.3 3.1 9.9 7.4 12.6 2 1.3 4.3 2.1 6.6 2.3a1.5 1.5 0 0 0 1.5-1.5v-2.6a1.5 1.5 0 0 0-1.3-1.5c-1-.1-1.9-.4-2.8-.7a1.5 1.5 0 0 0-1.6.4l-1 1a12.5 12.5 0 0 1-4.8-4.8l1-1a1.5 1.5 0 0 0 .4-1.6c-.3-.9-.6-1.8-.7-2.8a1.5 1.5 0 0 0-1.2-1.4Z",
};

function Icon({ name, size = 18, className = "", strokeWidth = 1.7, style }) {
  const d = ICON_PATHS[name];
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
         stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round"
         strokeLinejoin="round" className={className} style={style} aria-hidden="true">
      {d && d.split("M").filter(Boolean).map((seg, i) => <path key={i} d={"M" + seg} />)}
    </svg>
  );
}

/* ---------------- Decision chip ---------------- */
function DecisionChip({ decision, size = "md" }) {
  const map = {
    "Acepta":  { c: "var(--accept)",    bg: "var(--accept-soft)",    ic: "check" },
    "Negocia": { c: "var(--negotiate)", bg: "var(--negotiate-soft)", ic: "scale" },
    "Rechaza": { c: "var(--reject)",    bg: "var(--reject-soft)",    ic: "x" },
  }[decision] || { c: "var(--muted)", bg: "var(--surface-3)", ic: "dot" };
  const pad = size === "lg" ? "7px 15px" : "4px 11px";
  const fs = size === "lg" ? 15 : 12.5;
  return (
    <span className="pill" style={{ background: map.bg, color: map.c, padding: pad, fontSize: fs, fontWeight: 700 }}>
      <Icon name={map.ic} size={size === "lg" ? 16 : 13} strokeWidth={2.4} />{decision}
    </span>
  );
}

/* ---------------- Sparkline ---------------- */
function Sparkline({ data, w = 120, h = 32, color = "var(--blue)", fill = true, strokeWidth = 1.8 }) {
  const min = Math.min(...data), max = Math.max(...data);
  const rng = max - min || 1;
  const pts = data.map((v, i) => [(i / (data.length - 1)) * w, h - ((v - min) / rng) * (h - 4) - 2]);
  const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const area = line + ` L${w} ${h} L0 ${h} Z`;
  const id = useMemo(() => "sg" + Math.random().toString(36).slice(2, 7), []);
  return (
    <svg width={w} height={h} style={{ display: "block", overflow: "visible" }}>
      {fill && (
        <>
          <defs><linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={color} stopOpacity="0.18" />
            <stop offset="1" stopColor={color} stopOpacity="0" />
          </linearGradient></defs>
          <path d={area} fill={`url(#${id})`} />
        </>
      )}
      <path d={line} fill="none" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/* ---------------- Score bar (0-100) ---------------- */
function ScoreBar({ value, color = "var(--blue)", label, hint }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <span style={{ fontSize: 13, fontWeight: 600, color: "var(--ink-2)" }}>{label}</span>
        <span className="mono" style={{ fontSize: 13, fontWeight: 700, color }}>{value}</span>
      </div>
      <div style={{ height: 7, borderRadius: 99, background: "var(--surface-3)", overflow: "hidden" }}>
        <div style={{ width: value + "%", height: "100%", borderRadius: 99, background: color, transition: "width .6s cubic-bezier(.2,.7,.2,1)" }} />
      </div>
      {hint && <span style={{ fontSize: 11.5, color: "var(--muted-2)" }}>{hint}</span>}
    </div>
  );
}

/* ---------------- Probability gauge (semi-donut) ---------------- */
function ProbGauge({ value, size = 168, label = "Prob. de aceptación" }) {
  // value 0..1
  const r = size / 2 - 14;
  const cx = size / 2, cy = size / 2;
  const start = Math.PI, end = 2 * Math.PI; // top semicircle
  const ang = start + value * Math.PI;
  const arc = (a0, a1) => {
    const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
    const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
    const large = a1 - a0 > Math.PI ? 1 : 0;
    return `M ${x0} ${y0} A ${r} ${r} 0 ${large} 1 ${x1} ${y1}`;
  };
  const col = value >= 0.66 ? "var(--accept)" : value >= 0.40 ? "var(--negotiate)" : "var(--reject)";
  const pctSize = Math.max(21, Math.round(size * 0.23));
  const labelSize = Math.max(9.5, Math.round(size * 0.068));
  return (
    <div style={{ position: "relative", width: size, height: size / 2 + 24 }}>
      <svg width={size} height={size / 2 + 24} style={{ overflow: "visible" }}>
        <path d={arc(start, end)} fill="none" stroke="var(--surface-3)" strokeWidth="13" strokeLinecap="round" />
        <path d={arc(start, ang)} fill="none" stroke={col} strokeWidth="13" strokeLinecap="round"
              style={{ transition: "all .7s cubic-bezier(.2,.7,.2,1)" }} />
      </svg>
      <div style={{ position: "absolute", inset: 0, top: 14, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
        <span className="mono" style={{ fontSize: pctSize, fontWeight: 800, color: col, lineHeight: 1 }}>{Math.round(value * 100)}%</span>
        <span style={{ fontSize: labelSize, color: "var(--muted)", marginTop: 3, whiteSpace: "nowrap" }}>{label}</span>
      </div>
    </div>
  );
}

/* ---------------- Avatar (initials) ---------------- */
function Avatar({ name, size = 38, tone }) {
  const initials = name.split(" ").filter(w => w.length > 1).slice(0, 2).map(w => w[0]).join("").toUpperCase();
  const tones = ["var(--blue)", "var(--green-700)", "var(--gold-600)", "#6B5BD2", "#0E7C86", "#B5562E"];
  const t = tone || tones[name.charCodeAt(0) % tones.length];
  return (
    <div style={{ width: size, height: size, borderRadius: size > 30 ? 11 : 8, background: t, color: "#fff",
      display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700,
      fontSize: size * 0.36, flexShrink: 0, letterSpacing: "-0.02em" }}>{initials}</div>
  );
}

/* ---------------- Mini stat ---------------- */
function Stat({ label, value, sub, color }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
      <span className="eyebrow" style={{ fontSize: 10.5 }}>{label}</span>
      <span className="mono" style={{ fontSize: 22, fontWeight: 700, color: color || "var(--ink)", letterSpacing: "-0.02em" }}>{value}</span>
      {sub && <span style={{ fontSize: 12, color: "var(--muted)" }}>{sub}</span>}
    </div>
  );
}

/* ---------------- Minimal markdown renderer ----------------
   Para textos generados por reglas (resúmenes TradeSense, notas): headers,
   bullets, listas numeradas y **negrita** / *cursiva* / `código` inline.
   Renderiza nodos React directamente — sin innerHTML. */
function mdInline(text, keyBase) {
  const parts = [];
  let rest = String(text || "");
  let k = 0;
  const rx = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`)/;
  while (rest) {
    const m = rest.match(rx);
    if (!m) { parts.push(rest); break; }
    if (m.index > 0) parts.push(rest.slice(0, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) parts.push(<b key={keyBase + "-b" + k++} style={{ color: "var(--ink)" }}>{tok.slice(2, -2)}</b>);
    else if (tok.startsWith("`")) parts.push(<code key={keyBase + "-c" + k++} className="mono" style={{ fontSize: "0.92em", background: "var(--surface-3)", padding: "1px 5px", borderRadius: 5 }}>{tok.slice(1, -1)}</code>);
    else parts.push(<i key={keyBase + "-i" + k++}>{tok.slice(1, -1)}</i>);
    rest = rest.slice(m.index + tok.length);
  }
  return parts;
}

function Markdown({ text, size = 13, accent = "var(--green)" }) {
  const lines = String(text || "").split(/\r?\n/);
  const blocks = [];
  let list = null;
  lines.forEach((raw) => {
    const line = raw.trim();
    const bullet = line.match(/^([-*•]|\d+[.)])\s+(.*)$/);
    if (bullet) {
      if (!list) { list = []; blocks.push({ type: "ul", items: list }); }
      list.push(bullet[2]);
      return;
    }
    list = null;
    if (!line) { blocks.push({ type: "gap" }); return; }
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) blocks.push({ type: "h", text: h[2] });
    else blocks.push({ type: "p", text: line });
  });
  return (
    <div style={{ fontSize: size, lineHeight: 1.6, color: "var(--ink-2)" }}>
      {blocks.map((b, i) => {
        if (b.type === "gap") return <div key={i} style={{ height: 6 }} />;
        if (b.type === "h") return <div key={i} style={{ fontWeight: 800, color: "var(--ink)", margin: "7px 0 4px" }}>{mdInline(b.text, "h" + i)}</div>;
        if (b.type === "ul") return (
          <ul key={i} style={{ margin: "4px 0", paddingLeft: 2, listStyle: "none", display: "flex", flexDirection: "column", gap: 6 }}>
            {b.items.map((it, j) => (
              <li key={j} style={{ display: "flex", gap: 9, alignItems: "flex-start" }}>
                <span style={{ width: 5, height: 5, borderRadius: 99, background: accent, marginTop: 8, flexShrink: 0 }} />
                <span style={{ flex: 1 }}>{mdInline(it, i + "-" + j)}</span>
              </li>
            ))}
          </ul>
        );
        return <p key={i} style={{ margin: "4px 0" }}>{mdInline(b.text, "p" + i)}</p>;
      })}
    </div>
  );
}

/* ---------------- Curve chart (SVG, no deps) ----------------
   Generic x/y line with optional area fill, dashed vertical markers and
   mono-font axis ticks. Used by the client-profile simulator dash. */
function CurveChart({ points, markers = [], height = 170, color = "var(--blue)", yFmt = (v) => String(Math.round(v * 100) / 100), xFmt = (v) => String(Math.round(v * 10) / 10), areaFill = true }) {
  if (!points || points.length < 2) {
    return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin datos para graficar.</div>;
  }
  const W = 560, H = height;
  const padL = 46, padR = 14, padT = 16, padB = 24;
  const xs = points.map(p => p.x), ys = points.map(p => p.y);
  const xMin = Math.min(...xs), xMax = Math.max(...xs);
  const yMin = Math.min(...ys, 0), yMax = Math.max(...ys) || 1;
  const sx = x => padL + ((x - xMin) / (xMax - xMin || 1)) * (W - padL - padR);
  const sy = y => padT + (1 - (y - yMin) / (yMax - yMin || 1)) * (H - padT - padB);
  const line = points.map((p, i) => (i ? "L" : "M") + sx(p.x).toFixed(1) + " " + sy(p.y).toFixed(1)).join(" ");
  const area = line + ` L ${sx(xMax).toFixed(1)} ${H - padB} L ${sx(xMin).toFixed(1)} ${H - padB} Z`;
  const gid = useMemo(() => "cc" + Math.random().toString(36).slice(2, 7), []);
  const yTicks = [yMin, (yMin + yMax) / 2, yMax];
  const xTicks = [xMin, (xMin + xMax) / 2, xMax];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto", display: "block", overflow: "visible" }}>
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={color} stopOpacity="0.16" />
          <stop offset="1" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      {yTicks.map((t, i) => (
        <g key={i}>
          <line x1={padL} x2={W - padR} y1={sy(t)} y2={sy(t)} stroke="var(--line)" strokeDasharray="3 4" strokeWidth="1" />
          <text x={padL - 7} y={sy(t) + 3.5} textAnchor="end" fontSize="10" fill="var(--muted-2)" fontFamily="var(--mono)">{yFmt(t)}</text>
        </g>
      ))}
      {xTicks.map((t, i) => (
        <text key={"x" + i} x={sx(t)} y={H - 7} textAnchor="middle" fontSize="10" fill="var(--muted-2)" fontFamily="var(--mono)">{xFmt(t)}</text>
      ))}
      {areaFill && <path d={area} fill={`url(#${gid})`} />}
      <path d={line} fill="none" stroke={color} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      {markers.filter(m => Number.isFinite(m.x) && m.x >= xMin && m.x <= xMax).map((m, i) => (
        <g key={"m" + i}>
          <line x1={sx(m.x)} x2={sx(m.x)} y1={padT - 2} y2={H - padB} stroke={m.color || "var(--ink)"} strokeWidth="1.4" strokeDasharray="4 3" opacity="0.85" />
          <text x={sx(m.x)} y={padT - 5} textAnchor="middle" fontSize="9.5" fontWeight="700" fill={m.color || "var(--ink)"} fontFamily="var(--font)">{m.label}</text>
        </g>
      ))}
    </svg>
  );
}

/* ---------------- Quote strip (historic accepted/rejected by spread) ---------------- */
function QuoteStripChart({ quotes, median, threshold, height = 120 }) {
  const rows = (quotes || []).map(q => {
    const status = window.KYO.quoteStatus ? window.KYO.quoteStatus(q) : String(q.status || q.estado || "Pendiente");
    return {
      spread: Number(q.spreadQuoted ?? q.spread),
      accepted: status === "Aceptada",
      observedOutcome: status === "Aceptada" || status === "Rechazada",
    };
  }).filter(r => Number.isFinite(r.spread) && r.observedOutcome);
  if (!rows.length) {
    return <div style={{ padding: 18, fontSize: 12.5, color: "var(--muted)", textAlign: "center" }}>Sin cotizaciones históricas.</div>;
  }
  const W = 560, H = height, padL = 16, padR = 16, padT = 20, padB = 26;
  const spreads = rows.map(r => r.spread);
  const xMin = Math.min(...spreads, Number.isFinite(median) ? median : Infinity) - 1.5;
  const xMax = Math.max(...spreads, Number.isFinite(threshold) ? threshold : -Infinity) + 1.5;
  const sx = x => padL + ((x - xMin) / (xMax - xMin || 1)) * (W - padL - padR);
  const laneH = H - padT - padB;
  const jitterY = (i) => padT + 6 + ((i * 53) % Math.max(1, laneH - 12));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto", display: "block", overflow: "visible" }}>
      <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} stroke="var(--line)" strokeWidth="1" />
      {[xMin + 1.5, (xMin + xMax) / 2, xMax - 1.5].map((t, i) => (
        <text key={i} x={sx(t)} y={H - 9} textAnchor="middle" fontSize="10" fill="var(--muted-2)" fontFamily="var(--mono)">{Math.round(t * 10) / 10}</text>
      ))}
      {Number.isFinite(median) && (
        <g>
          <line x1={sx(median)} x2={sx(median)} y1={padT - 4} y2={H - padB} stroke="var(--green-700)" strokeWidth="1.4" strokeDasharray="4 3" />
          <text x={sx(median)} y={padT - 8} textAnchor="middle" fontSize="9.5" fontWeight="700" fill="var(--green-700)">Mediana {median}</text>
        </g>
      )}
      {Number.isFinite(threshold) && (
        <g>
          <line x1={sx(threshold)} x2={sx(threshold)} y1={padT - 4} y2={H - padB} stroke="var(--reject)" strokeWidth="1.4" strokeDasharray="4 3" />
          <text x={sx(threshold)} y={padT - 8} textAnchor="middle" fontSize="9.5" fontWeight="700" fill="var(--reject)">Umbral {threshold}</text>
        </g>
      )}
      {rows.map((r, i) => (
        <circle key={i} cx={sx(r.spread)} cy={jitterY(i)} r="4"
          fill={r.accepted ? "var(--accept)" : "var(--reject)"} opacity="0.78"
          stroke="#fff" strokeWidth="1.2">
          <title>{(r.accepted ? "Aceptada" : "Rechazada") + " · " + r.spread + " bps"}</title>
        </circle>
      ))}
    </svg>
  );
}

/* ---------------- Persistent UI state ----------------
   useState that survives reloads: JSON-serialized into localStorage under
   "kyo_ui:<key>". Used for tabs, filters and form defaults so the app
   reopens exactly where the trader left it. */
function usePersistentState(key, initial) {
  const storageKey = "kyo_ui:" + key;
  const [value, setValue] = useState(() => {
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw != null) return JSON.parse(raw);
    } catch (e) { /* corrupted entry → fall back to initial */ }
    return typeof initial === "function" ? initial() : initial;
  });
  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify(value)); } catch (e) { /* quota */ }
  }, [storageKey, value]);
  return [value, setValue];
}

/* ---------------- Relative time ---------------- */
function timeAgo(iso) {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (!Number.isFinite(then)) return "";
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (mins < 1) return "hace un momento";
  if (mins < 60) return `hace ${mins} min`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.round(hours / 24);
  return `hace ${days} d`;
}

Object.assign(window, { Icon, DecisionChip, Sparkline, ScoreBar, ProbGauge, Avatar, Stat, Markdown, usePersistentState, timeAgo, CurveChart, QuoteStripChart });
