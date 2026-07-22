const state = { files: [], busy: false };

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
  toast: document.querySelector("#toast"),
};

const portfolios = [
  ["empresa", "Empresa"],
  ["corporativa", "Corporativa"],
  ["vpc", "VPC"],
  ["banca_negocio", "Banca Negocio"],
  ["otra", "Otra"],
];
const schemas = [
  ["auto", "Detección automática"],
  ["empresa_corporativa", "Empresa / Corporativa"],
  ["banca_negocio", "Banca Negocio"],
];

function suggestPortfolio(name) {
  const key = name.toLowerCase();
  if (key.includes("negocio")) return "banca_negocio";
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
  if (entry.status === "error") {
    return `<span class="file-status error" title="${escapeHtml(entry.error)}"><span class="material-symbols-rounded">error</span>${escapeHtml(entry.error)}</span>`;
  }
  const meta = entry.meta;
  const rows = Number(meta.validRows || 0).toLocaleString("es-PE");
  return `<span class="file-status valid"><span class="material-symbols-rounded">check_circle</span>${rows} operaciones · ${formatBytes(entry.file.size)}</span>`;
}

function render() {
  elements.section.hidden = state.files.length === 0;
  elements.count.textContent = state.files.length;
  elements.list.innerHTML = state.files.map(entry => `
    <article class="file-item" data-id="${entry.id}">
      <div class="file-main">
        <div class="file-icon"><span class="material-symbols-rounded">description</span></div>
        <div class="file-copy">
          <div class="file-name" title="${escapeHtml(entry.file.name)}">${escapeHtml(entry.file.name)}</div>
          ${statusMarkup(entry)}
        </div>
      </div>
      <label class="select-wrap">
        <span class="field-label">Cartera</span>
        <select data-action="portfolio" aria-label="Cartera de ${escapeHtml(entry.file.name)}">${optionMarkup(portfolios, entry.portfolio)}</select>
      </label>
      <label class="select-wrap">
        <span class="field-label">Formato</span>
        <select data-action="schema" aria-label="Formato de ${escapeHtml(entry.file.name)}">${optionMarkup(schemas, entry.schema)}</select>
      </label>
      <button class="remove-button" type="button" data-action="remove" aria-label="Quitar ${escapeHtml(entry.file.name)}"><span class="material-symbols-rounded">delete</span></button>
    </article>
  `).join("");

  const loading = state.files.filter(file => file.status === "loading").length;
  const invalid = state.files.filter(file => file.status === "error").length;
  const valid = state.files.filter(file => file.status === "valid").length;
  const ready = state.files.length > 0 && valid === state.files.length && !state.busy;
  elements.consolidate.disabled = !ready;
  elements.summary.classList.toggle("error", invalid > 0);
  if (invalid) {
    elements.summary.innerHTML = `<span class="material-symbols-rounded">error</span>${invalid} archivo${invalid === 1 ? " necesita" : "s necesitan"} atención antes de consolidar.`;
  } else if (loading) {
    elements.summary.innerHTML = `<span class="material-symbols-rounded">progress_activity</span>Validando ${loading} archivo${loading === 1 ? "" : "s"}…`;
  } else if (valid) {
    const totalRows = state.files.reduce((sum, file) => sum + Number(file.meta?.validRows || 0), 0);
    elements.summary.innerHTML = `<span class="material-symbols-rounded">check_circle</span>${valid} archivo${valid === 1 ? " listo" : "s listos"} · ${totalRows.toLocaleString("es-PE")} operaciones válidas.`;
  } else {
    elements.summary.innerHTML = `<span class="material-symbols-rounded">info</span>Puedes consolidar hasta 30 archivos en una descarga.`;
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
      status: "loading",
      meta: null,
      error: "",
    };
    state.files.push(entry);
    inspectEntry(entry);
  }
  elements.input.value = "";
  render();
}

async function consolidate() {
  if (elements.consolidate.disabled) return;
  state.busy = true;
  elements.consolidate.classList.add("loading");
  elements.consolidate.innerHTML = `<span class="material-symbols-rounded">progress_activity</span><span>Consolidando…</span>`;
  render();
  const form = new FormData();
  state.files.forEach(entry => form.append("files", entry.file, entry.file.name));
  form.append("portfolios", JSON.stringify(state.files.map(entry => entry.portfolio)));
  form.append("schemas", JSON.stringify(state.files.map(entry => entry.schema)));
  try {
    const response = await fetch("/api/consolidate", { method: "POST", body: form });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "No se pudo generar el consolidado.");
    }
    const blob = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "Consolidado_Operaciones.xlsx";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1500);
    showResult(response.headers);
    showToast("Consolidado descargado", "El Excel incluye las hojas Consolidado y Resumen.");
  } catch (error) {
    showToast("No se pudo consolidar", error.message || "Revisa los archivos e intenta nuevamente.", true);
  } finally {
    state.busy = false;
    elements.consolidate.classList.remove("loading");
    elements.consolidate.innerHTML = `<span class="material-symbols-rounded">download</span><span>Descargar consolidado</span>`;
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
  elements.result.hidden = false;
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
    inspectEntry(entry);
  }
  render();
});
elements.consolidate.addEventListener("click", consolidate);
document.querySelector("#toast-close").addEventListener("click", () => { elements.toast.hidden = true; });

render();
