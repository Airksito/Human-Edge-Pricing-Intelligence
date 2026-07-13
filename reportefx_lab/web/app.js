const form = document.querySelector("#report-form");
const statusEl = document.querySelector("#status");
const button = document.querySelector("#generate");
const results = document.querySelector("#results");
const executive = document.querySelector("#executive");
let lastPayload = null;
let downloadRegistry = new Map();

const COLORS = ["#0039A6", "#05BE50", "#E89B2E", "#6B5BD2", "#0E7C86", "#D64550", "#8A97AB"];
const fmt = (value, digits = 0) => value == null || Number.isNaN(Number(value))
  ? "—"
  : new Intl.NumberFormat("es-PE", { maximumFractionDigits: digits }).format(value);
const usd = value => value == null ? "—" : `$ ${fmt(value, 0)}`;
const thousands = value => value == null ? "—" : fmt(Number(value) / 1000, Math.abs(Number(value)) < 10000 ? 1 : 0);
const chartThousands = value => fmt(Number(value) / 1000, Math.abs(Number(value)) < 10000 ? 1 : 0);
const chartTooltip = document.createElement("div");
chartTooltip.className = "chart-tooltip";
chartTooltip.setAttribute("role", "status");
document.body.appendChild(chartTooltip);

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function fileLabel(input, label) {
  input.addEventListener("change", () => {
    label.textContent = input.files[0]?.name || "Seleccionar archivo";
  });
}

fileLabel(document.querySelector("#operations-file"), document.querySelector("#operations-name"));
fileLabel(document.querySelector("#targets-file"), document.querySelector("#targets-name"));
document.querySelector("#cutoff").value = new Date().toISOString().slice(0, 10);

const targetFile = document.querySelector("#targets-file");
const targetName = document.querySelector("#targets-name");
const targetTitle = document.querySelector("#targets-title");
const targetHelp = document.querySelector("#targets-help");
const sourceModes = [...document.querySelectorAll("input[name='target_schema']")];
const sourceModeFieldset = document.querySelector("#source-mode");
const sourceContextEl = document.querySelector("#source-context");
const sourceInstructionEl = document.querySelector("#source-instruction");

function normalizeBankMode(value) {
  const key = String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
  if (key.includes("negocio")) return "banca_negocio_mensual";
  if (key.includes("empresa") || key.includes("corporativa") || key.includes("corporativo")) {
    return "corporativa_grupos";
  }
  return null;
}

function readHeBankContext() {
  const params = new URLSearchParams(window.location.search);
  const queryValue = ["banca", "team", "desk", "he_banca"]
    .map(key => params.get(key))
    .find(Boolean);
  const queryMode = normalizeBankMode(queryValue);
  if (queryMode) return { mode: queryMode, source: "HE" };

  const runtimeMode = normalizeBankMode(window.KYO?.user?.team || window.KYO?.user?.desk);
  if (runtimeMode) return { mode: runtimeMode, source: "perfil activo de HE" };

  try {
    const profile = JSON.parse(localStorage.getItem("kyo_user_profile") || "null");
    const profileMode = normalizeBankMode(profile?.team || profile?.desk);
    if (profileMode) return { mode: profileMode, source: "perfil de HE" };
  } catch (_) {
    // El proyecto aislado puede no compartir el almacenamiento de HE.
  }
  return null;
}

const heBankContext = readHeBankContext();

function bankLabel(mode) {
  return mode === "corporativa_grupos" ? "Banca Empresa" : "Banca Negocio";
}

function applySourceMode(resetFile = false) {
  const mode = sourceModes.find(input => input.checked)?.value || "banca_negocio_mensual";
  document.querySelectorAll(".mode-option").forEach(label => {
    label.classList.toggle("selected", label.querySelector("input")?.checked);
  });
  if (mode === "corporativa_grupos") {
    targetFile.accept = ".xlsx,.xlsm,.xls";
    targetTitle.textContent = "Avance por grupos";
    targetHelp.textContent = "Excel: Level1, Level2, Meta, ROF, Avance";
    if (resetFile) targetName.textContent = "Seleccionar Excel";
  } else {
    targetFile.accept = ".csv";
    targetTitle.textContent = "Metas mensuales";
    targetHelp.textContent = "CSV: AÑO, Mes, Meta, ROF, Monto USD, Avance, nombres";
    if (resetFile) targetName.textContent = "Seleccionar CSV";
  }
  if (resetFile) targetFile.value = "";
}

if (heBankContext) {
  const selected = sourceModes.find(input => input.value === heBankContext.mode);
  if (selected) selected.checked = true;
  sourceModes.forEach(input => { input.disabled = true; });
  sourceModeFieldset.classList.add("is-automatic");
  sourceContextEl.textContent = `Selección automática desde ${heBankContext.source}: ${bankLabel(heBankContext.mode)}.`;
  sourceInstructionEl.textContent = "La banca fue determinada por tu perfil de Human Edge";
} else {
  sourceModes.forEach(input => input.addEventListener("change", () => applySourceMode(true)));
}
applySourceMode(false);

function svg(tag, attrs = {}) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
  return node;
}

function text(host, value, x, y, anchor = "middle", cls = "axis") {
  const node = svg("text", { x, y, "text-anchor": anchor, class: cls });
  node.textContent = value;
  host.appendChild(node);
}

function hideChartTooltip() {
  chartTooltip.classList.remove("visible");
}

function showChartTooltip(event, content) {
  chartTooltip.textContent = content;
  const point = event.currentTarget.getBoundingClientRect();
  const left = event.clientX || point.left + point.width / 2;
  const top = event.clientY || point.top;
  chartTooltip.style.left = `${Math.min(window.innerWidth - 220, Math.max(12, left + 12))}px`;
  chartTooltip.style.top = `${Math.max(12, top - 46)}px`;
  chartTooltip.classList.add("visible");
}

function interactiveMark(node, content) {
  node.classList.add("interactive-mark");
  node.setAttribute("tabindex", "0");
  node.setAttribute("aria-label", content);
  node.addEventListener("mousemove", event => showChartTooltip(event, content));
  node.addEventListener("mouseleave", hideChartTooltip);
  node.addEventListener("focus", event => showChartTooltip(event, content));
  node.addEventListener("blur", hideChartTooltip);
  return node;
}

function groupedBars(id, rows, years, field, target = false) {
  const host = document.querySelector(id);
  host.innerHTML = "";
  const chart = svg("svg", { viewBox: "0 0 720 280" });
  const box = { l: 48, r: 705, t: 18, b: 238 };
  host.appendChild(chart);
  const values = rows.flatMap(row => [
    row[`${field}_${years[0]}`], row[`${field}_${years[1]}`], target ? row.target : null,
  ]).filter(value => value != null).map(Number);
  const max = Math.max(...values, 1) * 1.14;
  for (let i = 0; i < 5; i += 1) {
    const y = box.t + (box.b - box.t) * i / 4;
    chart.appendChild(svg("line", { x1: box.l, x2: box.r, y1: y, y2: y, class: "grid" }));
    text(chart, chartThousands(max * (4 - i) / 4), box.l - 9, y + 3, "end");
  }
  const groupWidth = (box.r - box.l) / rows.length;
  const barWidth = Math.min(17, groupWidth * 0.28);
  const yPosition = value => box.b - Number(value) / max * (box.b - box.t);
  rows.forEach((row, index) => {
    const x = box.l + (index + 0.5) * groupWidth;
    [[years[0], "#B8C0CB", -barWidth], [years[1], "#05BE50", 2]].forEach(([year, color, offset]) => {
      const value = row[`${field}_${year}`];
      if (value == null) return;
      const top = yPosition(value);
      chart.appendChild(interactiveMark(
        svg("rect", { x: x + offset, y: top, width: barWidth - 2, height: box.b - top, rx: 2, fill: color }),
        `${row.label} · ${year}: ${chartThousands(value)} mil`,
      ));
      text(chart, chartThousands(value), x + offset + (barWidth - 2) / 2, Math.max(box.t + 8, top - 5), "middle", "value-label");
    });
    text(chart, row.label.slice(0, 3), x, 259);
  });
  if (target) {
    const points = [];
    rows.forEach((row, index) => {
      if (row.target == null) return;
      const x = box.l + (index + 0.5) * groupWidth;
      const y = yPosition(row.target);
      points.push(`${x},${y}`);
      chart.appendChild(interactiveMark(
        svg("circle", { cx: x, cy: y, r: 4.5, fill: "#0039A6", class: "target-dot" }),
        `${row.label} · Meta ${years[1]}: ${chartThousands(row.target)} mil`,
      ));
      text(chart, chartThousands(row.target), x, Math.max(box.t + 8, y - 8), "middle", "value-label");
    });
    if (points.length) {
      const targetLine = svg("polyline", { points: points.join(" "), fill: "none", stroke: "#0039A6", "stroke-width": 2.6, class: "target-line" });
      chart.insertBefore(targetLine, chart.querySelector(".target-dot"));
    }
  }
}

function lines(id, rows, years) {
  const host = document.querySelector(id);
  host.innerHTML = "";
  const chart = svg("svg", { viewBox: "0 0 720 280" });
  const box = { l: 48, r: 705, t: 18, b: 238 };
  host.appendChild(chart);
  const values = rows.flatMap(row => years.map(year => row[String(year)])).filter(value => value != null).map(Number);
  const max = Math.max(...values, 1) * 1.12;
  const digits = id.includes("clients") ? 0 : 1;
  for (let i = 0; i < 5; i += 1) {
    const y = box.t + (box.b - box.t) * i / 4;
    chart.appendChild(svg("line", { x1: box.l, x2: box.r, y1: y, y2: y, class: "grid" }));
    text(chart, fmt(max * (4 - i) / 4, digits), box.l - 9, y + 3, "end");
  }
  const groupWidth = (box.r - box.l) / rows.length;
  const yPosition = value => box.b - Number(value) / max * (box.b - box.t);
  years.forEach((year, seriesIndex) => {
    const points = [];
    rows.forEach((row, index) => {
      const value = row[String(year)];
      const x = box.l + (index + 0.5) * groupWidth;
      if (value == null) return;
      const y = yPosition(value);
      points.push(`${x},${y}`);
      chart.appendChild(interactiveMark(
        svg("circle", { cx: x, cy: y, r: 4.5, fill: seriesIndex ? "#05BE50" : "#AEB7C4", class: `series-dot-${seriesIndex}` }),
        `${row.label} · ${year}: ${fmt(value, digits)}`,
      ));
      text(chart, fmt(value, digits), x, seriesIndex ? y + 16 : y - 8, "middle", "value-label");
    });
    if (points.length) {
      const seriesLine = svg("polyline", { points: points.join(" "), fill: "none", stroke: seriesIndex ? "#05BE50" : "#AEB7C4", "stroke-width": 2.4 });
      chart.insertBefore(seriesLine, chart.querySelector(`.series-dot-${seriesIndex}`));
    }
  });
  rows.forEach((row, index) => text(chart, row.label.slice(0, 3), box.l + (index + 0.5) * groupWidth, 259));
}

function donut(id, rows) {
  const host = document.querySelector(id);
  host.innerHTML = "";
  if (!rows.length) {
    host.textContent = "Sin datos";
    return;
  }
  const chart = svg("svg", { viewBox: "0 0 430 235" });
  const radius = 64;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  chart.appendChild(svg("circle", { cx: 105, cy: 116, r: radius, fill: "none", stroke: "#eff3f5", "stroke-width": 28 }));
  rows.forEach((row, index) => {
    const length = Number(row.value) / 100 * circumference;
    chart.appendChild(interactiveMark(svg("circle", {
      cx: 105, cy: 116, r: radius, fill: "none", stroke: COLORS[index % COLORS.length],
      "stroke-width": 28, "stroke-dasharray": `${length} ${circumference - length}`,
      "stroke-dashoffset": -offset, transform: "rotate(-90 105 116)",
    }), `${row.label}: ${fmt(row.value, 1)}%`));
    offset += length;
    chart.appendChild(svg("rect", { x: 210, y: 50 + index * 34, width: 10, height: 10, rx: 2, fill: COLORS[index % COLORS.length] }));
    text(chart, row.label, 230, 59 + index * 34, "start", "axis");
    text(chart, `${fmt(row.value, 1)}%`, 405, 59 + index * 34, "end", "value-label");
  });
  host.appendChild(chart);
}

function bars(id, rows, mode = "value") {
  const host = document.querySelector(id);
  host.innerHTML = "";
  if (!rows.length) {
    host.textContent = "Sin datos";
    return;
  }
  const values = rows.map(row => {
    if (mode === "top3") return Number(row.top3 || 0);
    if (mode === "progress") return Number(row.calculated_progress || 0);
    return Number(row.value ?? row.amount ?? 0);
  });
  const max = mode === "progress" ? Math.max(...values, 100) : Math.max(...values, 1);
  rows.forEach((row, index) => {
    const value = values[index];
    const item = document.createElement("div");
    item.className = "bar-row";
    const display = ["percent", "top3", "progress"].includes(mode) ? `${fmt(value, 1)}%` : usd(value);
    item.innerHTML = `<span class="bar-label" title="${escapeHtml(row.label || row.group)}">${escapeHtml(row.label || row.group)}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.max(1, value / max * 100)}%;background:${COLORS[index % COLORS.length]}"></div></div><span class="bar-value">${display}</span>`;
    host.appendChild(item);
  });
}

function treemap(id, rows) {
  const host = document.querySelector(id);
  host.innerHTML = "";
  if (!rows.length) {
    host.textContent = "Sin datos";
    return;
  }
  const chart = svg("svg", { viewBox: "0 0 1200 240" });
  const treeColors = ["#00ad55", "#06477d", "#66c58c", "#6B5BD2", "#E89B2E"];
  let x = 0;
  rows.forEach((row, index) => {
    const width = Math.max(34, Number(row.value) / 100 * 1200);
    chart.appendChild(interactiveMark(
      svg("rect", { x, y: 0, width: Math.max(0, width - 5), height: 240, rx: index === 0 || index === rows.length - 1 ? 9 : 0, fill: treeColors[index % treeColors.length] }),
      `${row.label}: ${fmt(row.value, 1)}% · Volumen ${usd(row.amount)}`,
    ));
    if (width > 70) {
      text(chart, `${fmt(row.value, 1)}%`, x + 15, 202, "start", "treemap-value");
      text(chart, row.label, x + 15, 221, "start", "treemap-label");
    }
    x += width;
  });
  host.appendChild(chart);
}

function horizontalBars(id, rows) {
  const host = document.querySelector(id);
  host.innerHTML = "";
  if (!rows.length) {
    host.textContent = "Sin datos";
    return;
  }
  const chart = svg("svg", { viewBox: "0 0 1200 340" });
  const max = Math.max(...rows.map(row => Number(row.value || 0)), 1);
  const start = 520;
  const maxWidth = 430;
  rows.slice(0, 10).forEach((row, index) => {
    const y = 15 + index * 31;
    const width = Number(row.value || 0) / max * maxWidth;
    text(chart, row.label, start - 22, y + 15, "end", "horizontal-label");
    chart.appendChild(interactiveMark(
      svg("rect", { x: start, y, width, height: 21, fill: "#00ad55" }),
      `${row.label}: ${chartThousands(row.value)} mil USD`,
    ));
    text(chart, chartThousands(row.value), start + Math.max(28, width / 2), y + 15, "middle", "bar-inside-label");
  });
  chart.appendChild(svg("line", { x1: start - 10, x2: start - 10, y1: 5, y2: 329, stroke: "#dfe6ea" }));
  host.appendChild(chart);
}

function stackedTop3(id, rows) {
  const host = document.querySelector(id);
  host.innerHTML = "";
  if (!rows.length) {
    host.textContent = "Sin datos";
    return;
  }
  const chartRows = rows.slice(0, 10);
  const chart = svg("svg", { viewBox: "0 0 720 390" });
  const top = 35;
  const bottom = 310;
  const plotHeight = bottom - top;
  const width = Math.min(58, 500 / chartRows.length);
  const step = 590 / chartRows.length;
  chartRows.forEach((row, index) => {
    const x = 65 + index * step + (step - width) / 2;
    const top3Height = Number(row.top3 || 0) / 100 * plotHeight;
    const othersHeight = plotHeight - top3Height;
    chart.appendChild(interactiveMark(
      svg("rect", { x, y: top, width, height: othersHeight, fill: "#06477d" }),
      `${row.label} · Otros: ${fmt(row.others, 1)}%`,
    ));
    chart.appendChild(interactiveMark(
      svg("rect", { x, y: top + othersHeight, width, height: top3Height, fill: "#00ad55" }),
      `${row.label} · Top 3: ${fmt(row.top3, 1)}% · ${row.clients}`,
    ));
    text(chart, `${fmt(row.others, 0)}%`, x + width / 2, top + othersHeight / 2 + 3, "middle", "stack-label");
    text(chart, `${fmt(row.top3, 0)}%`, x + width / 2, top + othersHeight + top3Height / 2 + 3, "middle", "stack-label");
    const shortName = String(row.label).split(" ").slice(0, 2).join(" ");
    text(chart, shortName, x + width / 2, 330, "middle", "axis");
  });
  chart.appendChild(svg("line", { x1: 55, x2: 680, y1: bottom, y2: bottom, stroke: "#dfe6ea" }));
  chart.appendChild(svg("rect", { x: 290, y: 365, width: 10, height: 10, fill: "#00ad55" }));
  text(chart, "Top 3", 307, 374, "start", "axis");
  chart.appendChild(svg("rect", { x: 365, y: 365, width: 16, height: 4, rx: 2, fill: "#06477d" }));
  text(chart, "Otros", 389, 374, "start", "axis");
  host.appendChild(chart);
}

function csvCell(value) {
  const textValue = value == null ? "" : String(value);
  return `"${textValue.replace(/"/g, '""')}"`;
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadCsv(spec) {
  const columns = spec.columns;
  const lines = [columns.map(column => csvCell(column.label)).join(",")];
  spec.rows.forEach(row => lines.push(columns.map(column => csvCell(row[column.key])).join(",")));
  downloadBlob(new Blob(["\ufeff", lines.join("\r\n")], { type: "text/csv;charset=utf-8" }), `${spec.filename}.csv`);
}

function serializedSvg(spec) {
  const source = document.querySelector(spec.host)?.querySelector("svg");
  if (!source) throw new Error("El gráfico no está disponible para exportar.");
  const clone = source.cloneNode(true);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", "1440");
  clone.setAttribute("height", "700");
  const style = document.createElementNS("http://www.w3.org/2000/svg", "style");
  style.textContent = "text{font-family:Segoe UI,Arial,sans-serif}.axis{fill:#6d8293;font-size:9px}.value-label{fill:#102b3e;font-size:9px;font-weight:800}.grid{stroke:#e1e8ec}.treemap-value{fill:white;font-size:22px;font-weight:800}.treemap-label{fill:white;font-size:11px}.horizontal-label{fill:#50687d;font-size:10px}.bar-inside-label,.stack-label{fill:#08283d;font-size:10px;font-weight:700}";
  clone.insertBefore(style, clone.firstChild);
  return new XMLSerializer().serializeToString(clone);
}

function downloadSvg(spec) {
  downloadBlob(new Blob([serializedSvg(spec)], { type: "image/svg+xml;charset=utf-8" }), `${spec.filename}.svg`);
}

function downloadPng(spec) {
  const markup = serializedSvg(spec);
  const sourceUrl = URL.createObjectURL(new Blob([markup], { type: "image/svg+xml;charset=utf-8" }));
  const image = new Image();
  image.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = 2400;
    canvas.height = 1200;
    const context = canvas.getContext("2d");
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(blob => {
      if (blob) downloadBlob(blob, `${spec.filename}.png`);
      URL.revokeObjectURL(sourceUrl);
    }, "image/png");
  };
  image.src = sourceUrl;
}

function installDownloadMenu(spec) {
  const host = document.querySelector(spec.host);
  const card = host?.closest(".chart-card");
  const title = card?.querySelector(".chart-title");
  if (!host || !card || !title) return;
  const existing = title.querySelector(".download-wrap");
  const retainedDelta = existing?.querySelector("[id^='delta-']");
  if (retainedDelta) title.appendChild(retainedDelta);
  if (existing) existing.remove();
  const controls = document.createElement("span");
  controls.className = "download-wrap";
  const deltaNode = title.querySelector(":scope > span[id^='delta-']");
  if (deltaNode) {
    deltaNode.classList.add("delta-pill");
    controls.appendChild(deltaNode);
  }
  const trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "download-trigger";
  trigger.textContent = "Descargar";
  trigger.setAttribute("aria-haspopup", "menu");
  trigger.setAttribute("aria-expanded", "false");
  const menu = document.createElement("span");
  menu.className = "download-menu";
  menu.setAttribute("role", "menu");
  [["Descargar PNG", downloadPng], ["Descargar SVG", downloadSvg], ["Descargar datos CSV", downloadCsv]].forEach(([label, action]) => {
    const option = document.createElement("button");
    option.type = "button";
    option.textContent = label;
    option.setAttribute("role", "menuitem");
    option.addEventListener("click", () => {
      action(spec);
      controls.classList.remove("open");
      trigger.setAttribute("aria-expanded", "false");
    });
    menu.appendChild(option);
  });
  trigger.addEventListener("click", event => {
    event.stopPropagation();
    document.querySelectorAll(".download-wrap.open").forEach(node => {
      if (node !== controls) node.classList.remove("open");
    });
    controls.classList.toggle("open");
    trigger.setAttribute("aria-expanded", String(controls.classList.contains("open")));
  });
  controls.append(trigger, menu);
  title.appendChild(controls);
  downloadRegistry.set(spec.host, spec);
}

document.addEventListener("click", () => {
  document.querySelectorAll(".download-wrap.open").forEach(node => node.classList.remove("open"));
});

function delta(id, data) {
  const node = document.querySelector(id);
  node.textContent = data?.label || "Sin comparación";
  node.className = data?.direction === "up" ? "positive" : data?.direction === "down" ? "negative" : "";
}

function table(id, headers, rows) {
  const target = document.querySelector(id);
  target.innerHTML = `<thead><tr>${headers.map(header => `<th>${header.label}</th>`).join("")}</tr></thead><tbody>${rows.map(row => `<tr>${headers.map(header => {
    const value = row[header.key];
    const rendered = header.format ? header.format(value) : escapeHtml(value ?? "—");
    const cls = header.class ? header.class(value) : "";
    return `<td class="${cls}">${rendered}</td>`;
  }).join("")}</tr>`).join("")}</tbody>`;
}

function renderGroupSection(dashboard, visible) {
  document.querySelector("#group-section").classList.toggle("hidden", !visible);
  if (!visible) return;
  const group = dashboard.group_progress;
  const summary = group.summary;
  const items = [
    ["Meta acumulada", summary.target, "fuente oficial Banca Empresa", usd],
    ["ROF acumulado", summary.official_rof, "fuente oficial Banca Empresa", usd],
    ["Avance", summary.progress, "ROF / Meta", value => value == null ? "—" : `${fmt(value, 1)}%`],
  ];
  document.querySelector("#group-kpis").innerHTML = items.map(([label, value, sub, formatter]) => `<div class="card kpi"><p>${label}</p><strong>${formatter(value)}</strong><small>${sub}</small></div>`).join("");
  bars("#chart-groups", group.groups.map(row => ({ ...row, label: row.group })), "progress");
  table("#group-detail-table", [
    { label: "Grupo", key: "group" },
    { label: "Ejecutivo", key: "executive" },
    { label: "Meta", key: "target", format: usd },
    { label: "ROF", key: "official_rof", format: usd },
    { label: "Avance", key: "calculated_progress", format: value => value == null ? "—" : `${fmt(value, 1)}%` },
    { label: "Avance informado", key: "reported_progress", format: value => value == null ? "—" : `${fmt(value, 1)}%` },
  ], group.executives);
  table("#group-reconciliation-table", [
    { label: "Grupo", key: "group" },
    { label: "Ejecutivo", key: "executive" },
    { label: "ROF Excel", key: "official_rof", format: usd },
    { label: "ROF detalle", key: "detail_rof", format: usd },
    { label: "Diferencia", key: "rof_difference", format: usd, class: value => Math.abs(value || 0) <= 1 ? "positive" : "negative" },
    { label: "Volumen detalle", key: "detail_volume", format: usd },
    { label: "Operaciones", key: "operations" },
  ], dashboard.tables.group_reconciliation);
}

function render(payload) {
  lastPayload = payload;
  const dashboard = payload.dashboard;
  const years = dashboard.period.years;
  const corporate = payload.source_schema === "corporativa_grupos";
  document.querySelector("#period").textContent = `${dashboard.period.current} vs. ${dashboard.period.previous} · corte ${dashboard.period.cutoff}`;
  document.querySelector("#export").href = `/api/export/${payload.token}`;
  document.querySelector("#official-source-name").textContent = corporate ? "Excel Banca Empresa" : "CSV mensual";
  document.querySelector("#rof-source-label").textContent = corporate ? "Comparativo mensual desde el detalle · miles" : "Comparativo mensual y meta oficial · miles";
  document.querySelector("#volume-source-label").textContent = corporate ? "Comparativo mensual desde el detalle · miles" : "Comparativo mensual oficial · miles";
  document.querySelector("#target-legend").classList.toggle("hidden", corporate);
  document.querySelector("#monthly-progress-card").classList.toggle("hidden", corporate);
  document.querySelector("#monthly-reconciliation-card").classList.toggle("hidden", corporate);

  executive.innerHTML = `<option value="">Todos los ejecutivos</option>${dashboard.filters.executives.map(value => `<option ${value === dashboard.filters.selected_executive ? "selected" : ""}>${escapeHtml(value)}</option>`).join("")}`;
  const warnings = [...(payload.warnings || [])];
  if (payload.matching.unmatched_targets.length) warnings.push(`Sin match en detalle: ${payload.matching.unmatched_targets.join(", ")}`);
  const warningEl = document.querySelector("#warnings");
  warningEl.innerHTML = warnings.map(warning => `<div>${escapeHtml(warning)}</div>`).join("");
  warningEl.classList.toggle("hidden", !warnings.length);

  const summary = dashboard.summary;
  const officialLabel = corporate ? "Excel Banca Empresa por grupos" : "cifra oficial CSV";
  const items = [
    ["ROF acumulado", summary.current_rof, officialLabel, usd],
    ["Volumen acumulado", summary.current_volume, corporate ? "detalle de operaciones" : "cifra oficial CSV", usd],
    ["Spread promedio", summary.current_spread, "detalle de operaciones", value => fmt(value, 1)],
    ["Clientes únicos", summary.current_clients, "detalle de operaciones", value => fmt(value, 0)],
  ];
  document.querySelector("#kpis").innerHTML = items.map(([label, value, sub, formatter]) => `<div class="card kpi"><p>${label}</p><strong>${formatter(value)}</strong><small>${sub}</small></div>`).join("");

  renderGroupSection(dashboard, corporate);
  groupedBars("#chart-rof", dashboard.charts.rof.rows, years, "rof", !corporate);
  groupedBars("#chart-volume", dashboard.charts.volume.rows, years, "volume", false);
  lines("#chart-spread", dashboard.charts.spread.rows, years);
  lines("#chart-clients", dashboard.charts.clients.rows, years);
  delta("#delta-rof", dashboard.charts.rof.variation);
  delta("#delta-volume", dashboard.charts.volume.variation);
  delta("#delta-spread", dashboard.charts.spread.variation);
  delta("#delta-clients", dashboard.charts.clients.variation);
  donut("#chart-operation-types", dashboard.charts.operation_types);
  donut("#chart-products", dashboard.charts.products);
  treemap("#chart-channels", dashboard.charts.channels);
  horizontalBars("#chart-top-clients", dashboard.charts.top_clients_volume);
  stackedTop3("#chart-top3", dashboard.charts.top3_by_executive);

  document.querySelector("#top3-table-title").textContent = `Top 3 clientes por ejecutivo · ${dashboard.period.current}`;
  table("#top3-table", [
    { label: "Ejecutivo", key: "label" },
    { label: "Top 3", key: "top3", format: value => `${fmt(value, 1)}%` },
    { label: "Otros", key: "others", format: value => `${fmt(value, 1)}%` },
    { label: "ROF Top 3 (miles)", key: "top3_value", format: thousands },
    { label: "ROF total (miles)", key: "total_value", format: thousands },
    { label: "Clientes Top 3", key: "clients" },
  ], dashboard.charts.top3_by_executive);

  const monthlyRows = dashboard.charts.rof.rows.map((row, index) => ({
    label: row.label,
    [`rof_${years[0]}`]: row[`rof_${years[0]}`],
    [`rof_${years[1]}`]: row[`rof_${years[1]}`],
    target: row.target,
    [`volume_${years[0]}`]: dashboard.charts.volume.rows[index]?.[`volume_${years[0]}`],
    [`volume_${years[1]}`]: dashboard.charts.volume.rows[index]?.[`volume_${years[1]}`],
    [`spread_${years[0]}`]: dashboard.charts.spread.rows[index]?.[String(years[0])],
    [`spread_${years[1]}`]: dashboard.charts.spread.rows[index]?.[String(years[1])],
    [`clients_${years[0]}`]: dashboard.charts.clients.rows[index]?.[String(years[0])],
    [`clients_${years[1]}`]: dashboard.charts.clients.rows[index]?.[String(years[1])],
  }));
  table("#monthly-summary-table", [
    { label: "Mes", key: "label" },
    { label: `ROF ${years[0]}`, key: `rof_${years[0]}`, format: thousands },
    { label: `ROF ${years[1]}`, key: `rof_${years[1]}`, format: thousands },
    { label: "Meta", key: "target", format: thousands },
    { label: `Vol. ${years[0]}`, key: `volume_${years[0]}`, format: thousands },
    { label: `Vol. ${years[1]}`, key: `volume_${years[1]}`, format: thousands },
    { label: `Spread ${years[0]}`, key: `spread_${years[0]}`, format: value => fmt(value, 1) },
    { label: `Spread ${years[1]}`, key: `spread_${years[1]}`, format: value => fmt(value, 1) },
    { label: `Clientes ${years[0]}`, key: `clients_${years[0]}`, format: value => fmt(value, 0) },
    { label: `Clientes ${years[1]}`, key: `clients_${years[1]}`, format: value => fmt(value, 0) },
  ], monthlyRows);

  if (!corporate) {
    table("#progress-table", [
      { label: "Mes", key: "label" },
      { label: "Meta", key: "target", format: thousands },
      { label: "ROF", key: "rof", format: thousands },
      { label: "Gap", key: "gap", format: thousands, class: value => value >= 0 ? "positive" : "negative" },
      { label: "Avance", key: "progress", format: value => value == null ? "—" : `${fmt(value, 1)}%` },
      { label: "Meta acum.", key: "target_cumulative", format: thousands },
      { label: "ROF acum.", key: "rof_cumulative", format: thousands },
      { label: "Gap acum.", key: "gap_cumulative", format: thousands, class: value => value >= 0 ? "positive" : "negative" },
      { label: "Avance acum.", key: "progress_cumulative", format: value => value == null ? "—" : `${fmt(value, 1)}%` },
    ], dashboard.tables.progress);
    table("#reconciliation-table", [
      { label: "Año", key: "year" },
      { label: "Mes", key: "month" },
      { label: "Ejecutivo", key: "executive" },
      { label: "ROF CSV", key: "official_rof", format: value => fmt(value, 1) },
      { label: "ROF detalle", key: "detail_rof", format: value => fmt(value, 1) },
      { label: "Diferencia ROF", key: "rof_difference", format: value => fmt(value, 1), class: value => Math.abs(value || 0) < 0.01 ? "positive" : "negative" },
      { label: "Volumen CSV", key: "official_volume", format: value => fmt(value, 1) },
      { label: "Volumen detalle", key: "detail_volume", format: value => fmt(value, 1) },
      { label: "Diferencia vol.", key: "volume_difference", format: value => fmt(value, 1), class: value => Math.abs(value || 0) < 0.01 ? "positive" : "negative" },
      { label: "Operaciones", key: "operations" },
    ], dashboard.tables.reconciliation);
  }

  const chartSpecs = [
    { host: "#chart-rof", filename: `rof_${dashboard.period.current}`, rows: dashboard.charts.rof.rows, columns: [{ label: "Mes", key: "label" }, { label: `ROF ${years[0]}`, key: `rof_${years[0]}` }, { label: `ROF ${years[1]}`, key: `rof_${years[1]}` }, { label: "Meta", key: "target" }] },
    { host: "#chart-volume", filename: `volumen_${dashboard.period.current}`, rows: dashboard.charts.volume.rows, columns: [{ label: "Mes", key: "label" }, { label: `Volumen ${years[0]}`, key: `volume_${years[0]}` }, { label: `Volumen ${years[1]}`, key: `volume_${years[1]}` }] },
    { host: "#chart-spread", filename: `spread_${dashboard.period.current}`, rows: dashboard.charts.spread.rows, columns: [{ label: "Mes", key: "label" }, { label: String(years[0]), key: String(years[0]) }, { label: String(years[1]), key: String(years[1]) }] },
    { host: "#chart-clients", filename: `clientes_${dashboard.period.current}`, rows: dashboard.charts.clients.rows, columns: [{ label: "Mes", key: "label" }, { label: String(years[0]), key: String(years[0]) }, { label: String(years[1]), key: String(years[1]) }] },
    { host: "#chart-operation-types", filename: "tipo_operacion", rows: dashboard.charts.operation_types, columns: [{ label: "Tipo", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] },
    { host: "#chart-products", filename: "productos", rows: dashboard.charts.products, columns: [{ label: "Producto", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] },
    { host: "#chart-channels", filename: "canales", rows: dashboard.charts.channels, columns: [{ label: "Canal", key: "label" }, { label: "Participación", key: "value" }, { label: "Volumen", key: "amount" }] },
    { host: "#chart-top-clients", filename: "top_10_clientes_volumen", rows: dashboard.charts.top_clients_volume, columns: [{ label: "Cliente", key: "label" }, { label: "Volumen", key: "value" }] },
    { host: "#chart-top3", filename: "top_3_por_ejecutivo", rows: dashboard.charts.top3_by_executive, columns: [{ label: "Ejecutivo", key: "label" }, { label: "Top 3 %", key: "top3" }, { label: "Otros %", key: "others" }, { label: "ROF Top 3", key: "top3_value" }, { label: "ROF total", key: "total_value" }, { label: "Clientes Top 3", key: "clients" }] },
  ];
  chartSpecs.forEach(installDownloadMenu);
  results.classList.remove("hidden");
  results.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function generate() {
  button.disabled = true;
  statusEl.style.color = "";
  statusEl.textContent = "Procesando y conciliando fuentes...";
  try {
    const data = new FormData(form);
    const selectedMode = sourceModes.find(input => input.checked)?.value || "banca_negocio_mensual";
    data.set("target_schema", selectedMode);
    if (executive.value) data.set("executive", executive.value);
    const response = await fetch("/api/analyze", { method: "POST", body: data });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "No se pudo generar el reporte");
    statusEl.textContent = payload.privacy;
    render(payload);
  } catch (error) {
    statusEl.textContent = error.message;
    statusEl.style.color = "#D64550";
  } finally {
    button.disabled = false;
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  generate();
});
executive.addEventListener("change", () => {
  if (lastPayload) generate();
});
