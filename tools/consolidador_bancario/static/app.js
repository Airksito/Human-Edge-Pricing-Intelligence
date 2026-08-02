const state = {
  filesByMode: { consolidate: [], calendar: [] },
  busy: false,
  busyAction: null,
  mode: "consolidate",
};
Object.defineProperty(state, "files", {
  get() { return this.filesByMode[this.mode]; },
  set(value) { this.filesByMode[this.mode] = value; },
});

const elements = {
  input: document.querySelector("#file-input"),
  dropzone: document.querySelector("#dropzone"),
  dropTitle: document.querySelector("#drop-title"),
  browse: document.querySelector("#browse-button"),
  addMore: document.querySelector("#add-more"),
  section: document.querySelector("#file-section"),
  list: document.querySelector("#file-list"),
  count: document.querySelector("#file-count"),
  summary: document.querySelector("#selection-summary"),
  consolidate: document.querySelector("#consolidate-button"),
  result: document.querySelector("#result-card"),
  calendarResult: document.querySelector("#calendar-result-card"),
  calendarOptions: document.querySelector("#calendar-options"),
  calendarStart: document.querySelector("#calendar-start"),
  calendarEnd: document.querySelector("#calendar-end"),
  calendarMonths: document.querySelector("#calendar-months"),
  calendarRecent: document.querySelector("#calendar-recent"),
  blankClientNames: document.querySelector("#blank-client-names-button"),
  toast: document.querySelector("#toast"),
};

const portfolios = [
  ["empresa", "Empresa"],
  ["corporativa", "Corporativa"],
  ["institucional", "Institucional"],
  ["vpc", "VPC"],
  ["banca_negocio", "Banca Negocio"],
  ["otra", "Otra"],
];
const schemas = [
  ["auto", "Detección automática"],
  ["banca_empresa", "Banca Empresa"],
  ["banca_corpo", "Banca Corpo"],
  ["banca_negocio", "Banca Negocio"],
  ["banca_institucional", "Banca Institucional"],
  ["empresa_corporativa", "Empresa / Corpo (genérico)"],
];
const calendarColumns = [
  "fecha", "dia_semana", "cu", "nombre_cliente", "operacion_real",
  "direccion_esperada", "producto_esperado", "monto_estimado_usd",
  "days_since_last", "ops_7d", "ops_30d", "ops_90d", "dow_rate",
  "month_end", "avg_gap_days", "ops_so_far", "log_avg_volume",
  "cadence_due", "dom_rate", "wom_dow_rate", "prob_logreg",
  "prob_gradient_boosting", "prob_ensemble", "ranking_fecha",
  "modelo_usado", "clasificacion_50", "diferencia_gb_logreg",
];

const modeCopy = {
  consolidate: {
    title: "Consolidador bancario",
    description: "Carga detalles de las cuatro bancas y un VPC opcional para generar el consolidado por cliente.",
    uploadTitle: "Detalles de operaciones y VPC",
    uploadDescription: "Agrega un archivo por banca y, si corresponde, un único VPC separado.",
    icon: "account_balance_wallet",
    steps: ["Cargar archivos", "Revisar carteras", "Descargar consolidado"],
    button: "Descargar consolidado",
    busy: "Consolidando…",
    guideTitle: "Cómo consolida",
    guide: [
      "Lee cada Excel o CSV por separado.",
      "Detecta la hoja y fila de encabezados.",
      "Homologa columnas y formatos.",
      "Conserva operaciones de Mesa de Dinero.",
      "Identifica cartera y archivo de origen.",
      "Con VPC entrega Consolidado, Operaciones_Unificadas, VPC_Limpia y Resumen.",
    ],
  },
  calendar: {
    title: "Calendario para HE",
    description: "Procesa los detalles bancarios en un Calendario independiente con las mismas 27 columnas del export de HE.",
    uploadTitle: "Insumos del calendario",
    uploadDescription: "Arrastra uno o varios detalles; cada archivo se entrena y exporta por separado.",
    icon: "calendar_month",
    steps: ["Cargar archivos", "Configurar ventana", "Descargar calendario"],
    button: "Procesar calendario",
    busy: "Procesando calendario…",
    guideTitle: "Cómo procesa el calendario",
    guide: [
      "Lee cada detalle de forma independiente.",
      "Conserva operaciones de Mesa de Dinero.",
      "Entrena LogReg y Gradient Boosting.",
      "Proyecta una fila por cliente y día hábil.",
      "Calcula las 12 features y probabilidades.",
      "Entrega un Excel distinto por cada detalle.",
    ],
  },
};

function suggestPortfolio(name) {
  const key = name.toLowerCase();
  if (key.includes("negocio")) return "banca_negocio";
  if (key.includes("institucional")) return "institucional";
  if (key.includes("corpo")) return "corporativa";
  if (key.includes("vpc")) return "vpc";
  if (key.includes("empresa")) return "empresa";
  return "otra";
}

function formatBytes(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function escapeHtml(value) {
  return String(value).replace(/[&<>'"]/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
  })[character]);
}

function optionMarkup(options, selected) {
  return options.map(([value, label]) =>
    `<option value="${value}" ${value === selected ? "selected" : ""}>${label}</option>`
  ).join("");
}

function statusMarkup(entry) {
  if (entry.status === "loading") {
    return `<span class="file-status loading"><span class="material-symbols-rounded">progress_activity</span>Validando estructura…</span>`;
  }
  if (entry.status === "queued") {
    return `<span class="file-status valid"><span class="material-symbols-rounded">check_circle</span>Listo para procesar · ${formatBytes(entry.file.size)}</span>`;
  }
  if (entry.status === "running") {
    return `<span class="file-status loading"><span class="material-symbols-rounded">progress_activity</span>${escapeHtml(entry.phase || "Procesando")} · ${Number(entry.percent || 0)}%</span>`;
  }
  if (entry.status === "completed") {
    const label = state.mode === "calendar" ? "Calendario listo" : "Procesado";
    return `<span class="file-status valid"><span class="material-symbols-rounded">check_circle</span>${label} · ${formatBytes(entry.file.size)}</span>`;
  }
  if (entry.status === "error") {
    return `<span class="file-status error" title="${escapeHtml(entry.error)}"><span class="material-symbols-rounded">error</span>${escapeHtml(entry.error)}</span>`;
  }
  const meta = entry.meta;
  const rows = Number(meta.validRows || 0).toLocaleString("es-PE");
  const unit = entry.portfolio === "vpc" ? "clientes VPC" : "operaciones";
  return `<span class="file-status valid"><span class="material-symbols-rounded">check_circle</span>${rows} ${unit} · ${formatBytes(entry.file.size)}</span>`;
}

function renderMode() {
  const copy = modeCopy[state.mode];
  document.querySelector("#page-title").textContent = copy.title;
  document.querySelector("#page-description").textContent = copy.description;
  document.querySelector("#upload-title").textContent = copy.uploadTitle;
  document.querySelector("#upload-description").textContent = copy.uploadDescription;
  document.querySelector(".heading-icon .material-symbols-rounded").textContent = copy.icon;
  copy.steps.forEach((label, index) => {
    document.querySelector(`#step-label-${index + 1}`).textContent = label;
  });
  document.querySelector("#guide-title").innerHTML =
    `<span class="material-symbols-rounded">info</span>${copy.guideTitle}`;
  document.querySelector("#guide-list").innerHTML = copy.guide.map((item, index) =>
    `<li><span>${index + 1}</span><p>${item}</p></li>`
  ).join("");
  elements.calendarOptions.hidden = state.mode !== "calendar";
  elements.result.hidden =
    state.mode !== "consolidate" || elements.result.dataset.ready !== "true";
  elements.calendarResult.hidden =
    state.mode !== "calendar" || elements.calendarResult.dataset.ready !== "true";

  document.querySelectorAll(".tool-tab").forEach(tab => {
    const active = tab.dataset.mode === state.mode;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });

  const columnsTitle = document.querySelector("#columns-title");
  const columnsDescription = document.querySelector("#columns-description");
  const chips = document.querySelector("#columns-chips");
  if (state.mode === "calendar") {
    columnsTitle.innerHTML = `<span class="material-symbols-rounded">view_column</span>Columnas Calendario HE`;
    columnsDescription.textContent = "La descarga conserva exactamente este orden de 27 columnas.";
    chips.innerHTML = calendarColumns.map(column => `<code>${column}</code>`).join("");
  } else {
    columnsTitle.innerHTML = `<span class="material-symbols-rounded">view_column</span>Columnas base`;
    columnsDescription.textContent = "La detección acepta nombres equivalentes y acentos.";
    chips.innerHTML = ["fecha_laboral", "cu", "volumen_usd", "spread", "canal"]
      .map(column => `<code>${column}</code>`).join("");
  }
  setPrimaryButton();
}

function setPrimaryButton() {
  const copy = modeCopy[state.mode];
  const normalBusy = state.busy && state.busyAction === "normal";
  const blankBusy = state.busy && state.busyAction === "blank";
  const icon = normalBusy ? "progress_activity" : (state.mode === "calendar" ? "calendar_month" : "download");
  elements.consolidate.classList.toggle("loading", normalBusy);
  elements.consolidate.innerHTML =
    `<span class="material-symbols-rounded">${icon}</span><span>${normalBusy ? copy.busy : copy.button}</span>`;
  elements.blankClientNames.classList.toggle("loading", blankBusy);
  elements.blankClientNames.innerHTML = blankBusy
    ? `<span class="material-symbols-rounded">progress_activity</span><span>${copy.busy}</span>`
    : `<span class="material-symbols-rounded">visibility_off</span><span>${state.mode === "calendar" ? "Procesar sin nombres" : "Descargar sin nombres"}</span>`;
}

function render() {
  renderMode();
  elements.section.hidden = state.files.length === 0;
  elements.count.textContent = state.files.length;
  elements.list.innerHTML = state.files.map(entry => {
    const portfolioField = state.mode === "consolidate" ? `
      <label class="select-wrap">
        <span class="field-label">Cartera</span>
        <select data-action="portfolio" aria-label="Cartera de ${escapeHtml(entry.file.name)}">${optionMarkup(portfolios, entry.portfolio)}</select>
      </label>` : "";
    return `
    <article class="file-item ${state.mode === "calendar" ? "calendar-file-item" : ""}" data-id="${entry.id}">
      <div class="file-main">
        <div class="file-icon"><span class="material-symbols-rounded">description</span></div>
        <div class="file-copy">
          <div class="file-name" title="${escapeHtml(entry.file.name)}">${escapeHtml(entry.file.name)}</div>
          ${statusMarkup(entry)}
        </div>
      </div>
      ${portfolioField}
      <label class="select-wrap">
        <span class="field-label">Formato</span>
        <select data-action="schema" aria-label="Formato de ${escapeHtml(entry.file.name)}">${optionMarkup(schemas, entry.schema)}</select>
      </label>
      <button class="remove-button" type="button" data-action="remove" aria-label="Quitar ${escapeHtml(entry.file.name)}"><span class="material-symbols-rounded">delete</span></button>
    </article>
  `}).join("");

  const loading = state.files.filter(file => file.status === "loading").length;
  const invalid = state.files.filter(file => file.status === "error").length;
  const valid = state.files.filter(
    file => ["valid", "queued", "completed"].includes(file.status)
  ).length;
  const ready = state.files.length > 0 && valid === state.files.length && !state.busy;
  elements.consolidate.disabled = !ready;
  elements.blankClientNames.disabled = !ready;
  elements.summary.classList.toggle("error", invalid > 0);
  if (invalid) {
    elements.summary.innerHTML = `<span class="material-symbols-rounded">error</span>${invalid} archivo${invalid === 1 ? " necesita" : "s necesitan"} atención antes de procesar.`;
  } else if (loading) {
    elements.summary.innerHTML = `<span class="material-symbols-rounded">progress_activity</span>Validando ${loading} archivo${loading === 1 ? "" : "s"}…`;
  } else if (valid) {
    const totalRows = state.files.reduce((sum, file) => sum + Number(file.meta?.validRows || 0), 0);
    const detail = state.mode === "calendar"
      ? "Cada detalle generará su propio Calendario."
      : `${totalRows.toLocaleString("es-PE")} operaciones válidas.`;
    elements.summary.innerHTML = `<span class="material-symbols-rounded">check_circle</span>${valid} archivo${valid === 1 ? " listo" : "s listos"} · ${detail}`;
  } else {
    const action = state.mode === "calendar" ? "procesar" : "consolidar";
    elements.summary.innerHTML = `<span class="material-symbols-rounded">info</span>Puedes ${action} hasta 30 archivos en una descarga.`;
  }
  updateSteps(valid, loading, invalid);
}

function updateSteps(valid, loading, invalid) {
  const steps = [...document.querySelectorAll(".step")];
  steps.forEach(step => step.classList.remove("active", "complete"));
  const rule = document.querySelector(".steps-rule");
  if (state.busy || (!loading && !invalid && valid > 0)) {
    steps[0].classList.add("complete");
    steps[1].classList.add("complete");
    steps[2].classList.add("active");
    rule.style.width = "100%";
  } else if (state.files.length > 0) {
    steps[0].classList.add("complete");
    steps[1].classList.add("active");
    rule.style.width = "54%";
  } else {
    steps[0].classList.add("active");
    rule.style.width = "175px";
  }
}

async function inspectEntry(entry) {
  entry.status = "loading";
  entry.error = "";
  render();
  const form = new FormData();
  form.append("file", entry.file, entry.file.name);
  form.append("schema", entry.schema);
  form.append("portfolio", entry.portfolio);
  try {
    const response = await fetch("/api/inspect", { method: "POST", body: form });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "No se pudo validar el archivo.");
    entry.meta = data;
    entry.status = "valid";
    if (entry.portfolio === "otra" && data.suggestedPortfolio !== "otra") {
      entry.portfolio = data.suggestedPortfolio;
    }
  } catch (error) {
    entry.status = "error";
    entry.error = error.message || "Archivo no válido";
  }
  render();
}

function addFiles(fileList) {
  const incoming = [...fileList];
  if (!incoming.length) return;
  if (state.files.length + incoming.length > 30) {
    showToast("Demasiados archivos", "Puedes agregar hasta 30 archivos por consolidación.", true);
    return;
  }
  const accepted = [".xlsx", ".xls", ".xlsm", ".csv"];
  for (const file of incoming) {
    const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    const duplicate = state.files.some(entry => entry.file.name === file.name && entry.file.size === file.size);
    if (duplicate) continue;
    if (!accepted.includes(extension)) {
      showToast("Formato no compatible", `${file.name} no es Excel ni CSV.`, true);
      continue;
    }
    if (file.size > 60 * 1024 * 1024) {
      showToast("Archivo muy grande", `${file.name} supera los 60 MB.`, true);
      continue;
    }
    const entry = {
      id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
      file,
      portfolio: suggestPortfolio(file.name),
      schema: "auto",
      status: state.mode === "calendar" ? "queued" : "loading",
      meta: null,
      error: "",
    };
    state.files.push(entry);
    if (state.mode === "consolidate") inspectEntry(entry);
  }
  elements.input.value = "";
  render();
}

async function consolidate(blankClientNames = false) {
  if (elements.consolidate.disabled) return;
  state.busy = true;
  state.busyAction = blankClientNames ? "blank" : "normal";
  const startedAt = Date.now();
  render();
  state.files.forEach(entry => {
    entry.status = "queued";
    entry.phase = "En cola";
    entry.percent = 0;
    entry.error = "";
  });
  const progressTimer = setInterval(() => {
    const elapsed = Math.max(1, Math.round((Date.now() - startedAt) / 1000));
    const active = state.files.find(entry => entry.status === "running");
    const phase = active
      ? `${active.phase || "Procesando"} · ${Number(active.percent || 0)}%`
      : "Preparando archivos";
    elements.summary.innerHTML =
      `<span class="material-symbols-rounded progress-icon">progress_activity</span>` +
      `${phase} · ${elapsed} s`;
  }, 1000);
  const form = new FormData();
  state.files.forEach(entry => form.append("files", entry.file, entry.file.name));
  form.append("portfolios", JSON.stringify(state.files.map(entry => entry.portfolio)));
  form.append("schemas", JSON.stringify(state.files.map(entry => entry.schema)));
  form.append("blank_client_names", String(blankClientNames));
  try {
    const createResponse = await fetch("/api/consolidate/jobs", { method: "POST", body: form });
    const created = await createResponse.json().catch(() => ({}));
    if (!createResponse.ok) {
      throw new Error(created.detail || "No se pudo iniciar el consolidado.");
    }
    const jobId = created.jobId;
    while (true) {
      await new Promise(resolve => setTimeout(resolve, 900));
      const statusResponse = await fetch(`/api/consolidate/jobs/${jobId}`, { cache: "no-store" });
      const job = await statusResponse.json().catch(() => ({}));
      if (!statusResponse.ok) {
        throw new Error(job.detail || "No se pudo consultar el avance.");
      }
      (job.files || []).forEach((fileState, index) => {
        const entry = state.files[index];
        if (!entry) return;
        entry.status = fileState.status;
        entry.phase = fileState.phase;
        entry.percent = fileState.percent;
        if (fileState.status === "error") entry.error = fileState.phase;
      });
      render();
      if (job.status === "failed") {
        throw new Error(job.error || "No se pudo generar el consolidado.");
      }
      if (job.status === "completed") break;
    }
    const response = await fetch(`/api/consolidate/jobs/${jobId}/download`);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "No se pudo descargar el consolidado.");
    }
    const blob = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    const encodedName = response.headers.get("X-Download-Filename");
    link.download = encodedName ? decodeURIComponent(encodedName) : "Consolidado_Operaciones.xlsx";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1500);
    showResult(response.headers);
    const hasVpc = state.files.some(entry => entry.portfolio === "vpc");
    showToast(
      "Consolidado descargado",
      hasVpc
        ? "Incluye Consolidado, Operaciones_Unificadas, VPC_Limpia y Resumen."
        : "El Excel incluye las hojas Consolidado y Resumen."
    );
  } catch (error) {
    showToast("No se pudo consolidar", error.message || "Revisa los archivos e intenta nuevamente.", true);
  } finally {
    clearInterval(progressTimer);
    state.busy = false;
    state.busyAction = null;
    render();
  }
}

function showResult(headers) {
  const values = {
    "result-files": headers.get("X-Files"),
    "result-source": headers.get("X-Source-Rows"),
    "result-rows": headers.get("X-Rows"),
    "result-clients": headers.get("X-Clients"),
    "result-duplicates": headers.get("X-Duplicates"),
  };
  Object.entries(values).forEach(([id, value]) => {
    document.querySelector(`#${id}`).textContent = Number(value || 0).toLocaleString("es-PE");
  });
  elements.result.dataset.ready = "true";
  elements.result.hidden = false;
}

let calendarProgressTimer;
async function processCalendar(blankClientNames = false) {
  if (elements.consolidate.disabled) return;
  state.busy = true;
  state.busyAction = blankClientNames ? "blank" : "normal";
  const startedAt = Date.now();
  render();
  calendarProgressTimer = setInterval(() => {
    const elapsed = Math.max(1, Math.round((Date.now() - startedAt) / 1000));
    const active = state.files.find(entry => entry.status === "running");
    const phase = active
      ? `${active.phase || "Procesando"} · ${Number(active.percent || 0)}%`
      : "Preparando archivos";
    elements.summary.innerHTML =
      `<span class="material-symbols-rounded progress-icon">progress_activity</span>` +
      `${phase} · ${elapsed} s`;
  }, 1000);
  state.files.forEach(entry => {
    entry.status = "queued";
    entry.phase = "En cola";
    entry.percent = 0;
    entry.error = "";
  });
  const form = new FormData();
  state.files.forEach(entry => form.append("files", entry.file, entry.file.name));
  form.append("schemas", JSON.stringify(state.files.map(entry => entry.schema)));
  form.append("start", elements.calendarStart.value);
  form.append("end", elements.calendarEnd.value);
  form.append("months", elements.calendarMonths.value || "2");
  form.append("recent_months", elements.calendarRecent.value);
  form.append("blank_client_names", String(blankClientNames));
  try {
    const createResponse = await fetch("/api/calendar/jobs", { method: "POST", body: form });
    const created = await createResponse.json().catch(() => ({}));
    if (!createResponse.ok) {
      throw new Error(created.detail || "No se pudo iniciar el calendario.");
    }
    const jobId = created.jobId;
    let job;
    while (true) {
      await new Promise(resolve => setTimeout(resolve, 900));
      const statusResponse = await fetch(`/api/calendar/jobs/${jobId}`, { cache: "no-store" });
      job = await statusResponse.json().catch(() => ({}));
      if (!statusResponse.ok) {
        throw new Error(job.detail || "No se pudo consultar el avance.");
      }
      (job.files || []).forEach((fileState, index) => {
        const entry = state.files[index];
        if (!entry) return;
        entry.status = fileState.status;
        entry.phase = fileState.phase;
        entry.percent = fileState.percent;
        if (fileState.status === "error") entry.error = fileState.phase;
      });
      render();
      if (job.status === "failed") {
        state.files.forEach(entry => {
          if (entry.status !== "completed") {
            entry.status = "error";
            entry.error = job.error || "No se pudo procesar este detalle.";
          }
        });
        throw new Error(job.error || "No se pudo procesar el calendario.");
      }
      if (job.status === "completed") break;
    }

    const response = await fetch(`/api/calendar/jobs/${jobId}/download`);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "No se pudo procesar el calendario.");
    }
    const blob = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    const encodedName = response.headers.get("X-Download-Filename");
    const downloadName = encodedName ? decodeURIComponent(encodedName) : "Calendario_HE.xlsx";
    link.download = downloadName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1500);
    showCalendarResult(response.headers);
    const message = state.files.length > 1
      ? "El ZIP contiene un Excel de 27 columnas por cada detalle."
      : "El Excel conserva las 27 columnas del export Calendario para HE.";
    showToast("Calendario descargado", message);
  } catch (error) {
    showToast("No se pudo procesar", error.message || "Revisa los archivos e intenta nuevamente.", true);
  } finally {
    clearInterval(calendarProgressTimer);
    state.busy = false;
    state.busyAction = null;
    render();
  }
}

function showCalendarResult(headers) {
  const values = {
    "calendar-result-files": headers.get("X-Files"),
    "calendar-result-source": headers.get("X-Source-Rows"),
    "calendar-result-rows": headers.get("X-Rows"),
    "calendar-result-clients": headers.get("X-Clients"),
  };
  Object.entries(values).forEach(([id, value]) => {
    document.querySelector(`#${id}`).textContent = Number(value || 0).toLocaleString("es-PE");
  });
  const start = headers.get("X-Calendar-Start") || "—";
  const end = headers.get("X-Calendar-End") || "—";
  document.querySelector("#calendar-result-range").textContent =
    start === "multiple" || end === "multiple" ? "Según cada detalle" : `${start} → ${end}`;
  elements.calendarResult.dataset.ready = "true";
  elements.calendarResult.hidden = false;
}

let toastTimer;
function showToast(title, message, isError = false) {
  clearTimeout(toastTimer);
  document.querySelector("#toast-title").textContent = title;
  document.querySelector("#toast-message").textContent = message;
  document.querySelector("#toast-icon").textContent = isError ? "error" : "check_circle";
  elements.toast.classList.toggle("error", isError);
  elements.toast.hidden = false;
  toastTimer = setTimeout(() => { elements.toast.hidden = true; }, 5200);
}

elements.dropzone.addEventListener("click", event => {
  if (!event.target.closest("button")) elements.input.click();
});
elements.browse.addEventListener("click", event => { event.stopPropagation(); elements.input.click(); });
elements.addMore.addEventListener("click", () => elements.input.click());
elements.input.addEventListener("change", event => addFiles(event.target.files));
elements.dropzone.addEventListener("keydown", event => {
  if (event.key === "Enter" || event.key === " ") { event.preventDefault(); elements.input.click(); }
});
["dragenter", "dragover"].forEach(type => elements.dropzone.addEventListener(type, event => {
  event.preventDefault();
  elements.dropzone.classList.add("dragging");
  elements.dropTitle.textContent = "Suelta los archivos aquí";
}));
["dragleave", "drop"].forEach(type => elements.dropzone.addEventListener(type, event => {
  event.preventDefault();
  elements.dropzone.classList.remove("dragging");
  elements.dropTitle.textContent = "Arrastra tus archivos aquí";
}));
elements.dropzone.addEventListener("drop", event => addFiles(event.dataTransfer.files));

elements.list.addEventListener("click", event => {
  const button = event.target.closest("[data-action='remove']");
  if (!button) return;
  const item = button.closest(".file-item");
  state.files = state.files.filter(entry => entry.id !== item.dataset.id);
  render();
});
elements.list.addEventListener("change", event => {
  const action = event.target.dataset.action;
  if (!action) return;
  const item = event.target.closest(".file-item");
  const entry = state.files.find(candidate => candidate.id === item.dataset.id);
  if (!entry) return;
  if (action === "portfolio") entry.portfolio = event.target.value;
  if (action === "schema") {
    entry.schema = event.target.value;
    if (state.mode === "calendar") {
      entry.status = "queued";
      entry.error = "";
    } else {
      inspectEntry(entry);
    }
  }
  render();
});
elements.consolidate.addEventListener("click", () => {
  if (state.mode === "calendar") processCalendar(false);
  else consolidate(false);
});
elements.blankClientNames.addEventListener("click", () => {
  if (state.mode === "calendar") processCalendar(true);
  else consolidate(true);
});
document.querySelectorAll(".tool-tab").forEach(tab => {
  tab.addEventListener("click", () => {
    if (state.busy || tab.dataset.mode === state.mode) return;
    state.mode = tab.dataset.mode;
    render();
  });
});
document.querySelector("#toast-close").addEventListener("click", () => { elements.toast.hidden = true; });

render();
