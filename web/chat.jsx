// chat.jsx — Scenario Chat with saved conversations sidebar
const { useState: useStateCh, useEffect: useEffectCh, useRef: useRefCh, useCallback: useCbCh } = React;

/* ---- Pre-built scenario prompts ---- */
const DEFAULT_PROMPTS = [
  { icon: "gauge", label: "Simular cotización", prompt: "Simula una cotización USD/PEN spot para {client} por USD 2M a {spread} bps en mercado volátil.", builtin: true },
  { icon: "scale", label: "Mejorar spread", prompt: "¿A qué clientes debo mejorar el spread para defender flujo?", builtin: true },
  { icon: "refresh", label: "Activar cartera", prompt: "¿Qué clientes debo activar o reactivar primero?", builtin: true },
  { icon: "scale", label: "Comparar spreads", prompt: "¿Qué pasa si cotizo {spread_high} bps en vez de {spread} bps para {client}?", builtin: true },
  { icon: "shield", label: "Preservar relación", prompt: "Recomienda un spread que preserve la relación con {client} sin perder demasiado revenue.", builtin: true },
  { icon: "trendUp", label: "Maximizar revenue", prompt: "¿Cuál es el spread máximo que puedo cotizar a {client} manteniendo probabilidad de aceptación sobre 60%?", builtin: true },
  { icon: "layers", label: "Producto alternativo", prompt: "¿Debería ofrecer forward o NDF en vez de spot para {client} en este mercado?", builtin: true },
  { icon: "zap", label: "Script para cliente", prompt: "Dame un mensaje corto para justificar un spread de {spread} bps a {client}.", builtin: true },
];

const CHAT_STORAGE_KEY = "kyo_saved_scenario_chats_v2";
const PROMPTS_STORAGE_KEY = "kyo_custom_prompts_v1";
const PROMPT_ICONS = ["gauge", "zap", "trendUp", "scale", "shield", "layers", "target", "refresh", "sparkles", "globe", "chat", "doc", "users"];

function loadCustomPrompts() {
  try { return JSON.parse(localStorage.getItem(PROMPTS_STORAGE_KEY) || "[]"); } catch (_) { return []; }
}
function saveCustomPrompts(prompts) {
  try { localStorage.setItem(PROMPTS_STORAGE_KEY, JSON.stringify(prompts)); } catch (_) {}
}

function generateChatTitle(message) {
  const clean = message.replace(/\{[^}]+\}/g, "").trim();
  if (clean.length <= 42) return clean;
  const cut = clean.slice(0, 40);
  const last = cut.lastIndexOf(" ");
  return (last > 18 ? cut.slice(0, last) : cut) + "…";
}

function todayChatLabel() {
  return new Date().toLocaleDateString("es-PE", { day: "2-digit", month: "short" }).replace(".", "");
}

function visibleChatSeed(seedChats, clients) {
  const visibleCUs = new Set(clients.map(c => c.cu));
  return (seedChats || [])
    .filter(ch => !ch.clientCU || visibleCUs.has(ch.clientCU))
    .map(ch => ({ ...ch, messages: ch.messages || [] }));
}

function loadScenarioChats(seedChats, clients) {
  try {
    const raw = JSON.parse(localStorage.getItem(CHAT_STORAGE_KEY) || "[]");
    if (Array.isArray(raw) && raw.length) {
      const visibleCUs = new Set(clients.map(c => c.cu));
      return raw.filter(ch => !ch.clientCU || visibleCUs.has(ch.clientCU));
    }
  } catch (_) {}
  return visibleChatSeed(seedChats, clients);
}

function persistScenarioChats(chats) {
  try {
    localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify((chats || []).slice(0, 40)));
  } catch (_) {}
}

function sortScenarioChats(chats) {
  return [...(chats || [])].sort((a, b) => {
    const ap = a.pinned ? 1 : 0;
    const bp = b.pinned ? 1 : 0;
    if (ap !== bp) return bp - ap;
    return String(b.id || "").localeCompare(String(a.id || ""));
  });
}

function chatTranscript(ch) {
  const lines = [`${ch.title || "Escenario KYO"}`, `Fecha: ${ch.date || ""}`, ""];
  (ch.messages || []).forEach((m) => {
    if (m.role === "user") {
      lines.push("Usuario:", m.text || "", "");
    } else {
      lines.push("KYO:");
      (m.parts || []).forEach((p) => {
        if (p.type === "text") lines.push(String(p.content || "").replace(/\*\*/g, ""));
        if (p.type === "recommendation") lines.push(`${p.label}: ${p.value} (${p.sub || ""})`);
        if (p.type === "script") lines.push(p.content || "");
        if (p.type === "spreads") lines.push(`Spreads: conservador ${p.conservative} bps, recomendado ${p.recommended} bps, agresivo ${p.aggressive} bps`);
        if (p.type === "risk") lines.push(`Riesgo relacional: ${p.level} (${p.score}/100)`);
        if (p.type === "portfolio_summary") lines.push(`${p.title}: ${p.subtitle}`);
        if (p.type === "client_action_list") {
          (p.items || []).forEach((it, idx) => {
            lines.push(`${idx + 1}. ${it.clientName} (${it.cu}) — ${it.priority} — score ${Math.round(it.score || 0)}`);
            lines.push(`   Motivo: ${it.why}`);
            lines.push(`   Acción: ${it.recommendedAction}`);
            lines.push(`   Prompt: ${it.prompt}`);
          });
        }
        if (p.type === "playbook") lines.push("Ejecución: " + (p.steps || []).join(" | "));
      });
      lines.push("");
    }
  });
  return lines.join("\n");
}

function downloadChatTranscript(ch) {
  const safe = String(ch.title || "escenario-kyo").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 48) || "escenario-kyo";
  const blob = new Blob([chatTranscript(ch)], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = safe + ".txt";
  a.click();
  URL.revokeObjectURL(url);
}

async function requestScenarioResponse(message, clients, selectedCU) {
  const payloadClients = (clients || []).map(c => ({
    cu: c.cu,
    name: c.name,
    sector: c.sector,
    segment: c.segment,
    pair: c.pair || c.stats?.mainPair,
    product: c.product || c.stats?.mainProduct,
    trader: c.trader || c.stats?.mainTrader,
    scores: c.scores,
    stats: c.stats,
    productMix: c.productMix,
  }));
  const resp = await fetch("/api/scenario-chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      selectedCU,
      clients: payloadClients,
      marketpulse: window.KYO.getVisibleMarketPulseInsights ? window.KYO.getVisibleMarketPulseInsights() : [],
      user: window.KYO.user || {},
    }),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok || data.ok === false) throw new Error(data.error || "No se pudo generar el escenario.");
  return data;
}

/* ---- Message bubbles (same as before) ---- */
function ChatHeader({ result }) {
  if (!result) return null;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12 }}>
      <DecisionChip decision={result.decision} size="lg" />
      <span className="mono" style={{ fontSize: 22, fontWeight: 700, color: result.probability >= 0.66 ? "var(--accept)" : result.probability >= 0.40 ? "var(--negotiate)" : "var(--reject)" }}>
        {Math.round(result.probability * 100)}%
      </span>
      <span style={{ fontSize: 13, color: "var(--muted)" }}>prob. de aceptación</span>
      <span style={{ flex: 1 }} />
      <span className="mono" style={{ fontSize: 12, color: "var(--muted-2)" }}>Confianza {Math.round(result.confidence * 100)}%</span>
    </div>
  );
}

function ChatPart({ part }) {
  if (part.type === "header") return <ChatHeader result={part} />;
  if (part.type === "text") {
    const html = String(part.content || "").replace(/\*\*(.+?)\*\*/g, '<b style="color:var(--ink)">$1</b>');
    return <p style={{ margin: "0 0 8px", fontSize: 14, color: "var(--ink-2)", lineHeight: 1.6, whiteSpace: "pre-line" }} dangerouslySetInnerHTML={{ __html: html }} />;
  }
  if (part.type === "portfolio_summary") {
    return (
      <div style={{ padding: "14px 16px", borderRadius: 13, background: "var(--blue-tint)", border: "1px solid var(--blue-soft)", margin: "0 0 12px" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div>
            <div style={{ fontSize: 16, fontWeight: 850, color: "var(--ink)", marginBottom: 3 }}>{part.title}</div>
            <div style={{ fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>{part.subtitle}</div>
          </div>
          <span className="pill mono" style={{ background: "#fff", color: "var(--blue)", fontSize: 12, border: "1px solid var(--blue-soft)" }}>
            {part.total} clientes
          </span>
        </div>
      </div>
    );
  }
  if (part.type === "client_action_list") {
    const items = part.items || [];
    const prio = { P1: ["var(--reject-soft)", "var(--reject)"], P2: ["var(--negotiate-soft)", "var(--negotiate)"], P3: ["var(--green-soft)", "var(--green-700)"] };
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 10, margin: "12px 0" }}>
        {items.map((it, idx) => {
          const [bg, col] = prio[it.priority] || ["var(--surface-2)", "var(--muted)"];
          return (
            <div key={it.cu || idx} style={{ padding: "13px 14px", borderRadius: 13, border: "1px solid var(--line)", background: "var(--surface-2)" }}>
              <div style={{ display: "grid", gridTemplateColumns: "26px 1fr auto", gap: 10, alignItems: "start" }}>
                <div className="mono" style={{ width: 26, height: 26, borderRadius: 8, display: "grid", placeItems: "center", background: bg, color: col, fontSize: 12, fontWeight: 850 }}>{idx + 1}</div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 4 }}>
                    <span style={{ fontSize: 14.5, fontWeight: 850, color: "var(--ink)" }}>{it.clientName}</span>
                    <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{it.cu}</span>
                    <span className="pill" style={{ background: bg, color: col, fontSize: 10.5, padding: "2px 7px" }}>{it.priority}</span>
                    <span className="pill" style={{ background: "var(--surface)", color: "var(--muted)", fontSize: 10.5, padding: "2px 7px", border: "1px solid var(--line)" }}>{it.category}</span>
                  </div>
                  <div style={{ fontSize: 12.5, color: "var(--ink-2)", lineHeight: 1.5, marginBottom: 8 }}>{it.why}</div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 8 }}>
                    <div style={{ padding: 9, borderRadius: 10, background: "var(--surface)", border: "1px solid var(--line)" }}>
                      <div style={{ fontSize: 10.5, fontWeight: 800, color: "var(--muted)", marginBottom: 3 }}>Acción</div>
                      <div style={{ fontSize: 12.2, color: "var(--ink-2)", lineHeight: 1.45 }}>{it.recommendedAction}</div>
                    </div>
                    <div style={{ padding: 9, borderRadius: 10, background: "var(--surface)", border: "1px solid var(--line)" }}>
                      <div style={{ fontSize: 10.5, fontWeight: 800, color: "var(--muted)", marginBottom: 3 }}>Rango / guía</div>
                      <div className="mono" style={{ fontSize: 12.2, color: "var(--blue)", fontWeight: 750 }}>{it.spreadGuidance}</div>
                    </div>
                  </div>
                  <div style={{ fontSize: 11.5, color: "var(--muted)", lineHeight: 1.45, marginBottom: 7 }}>
                    {(it.evidence || []).map((ev, i) => <span key={i}>{i ? " · " : ""}{ev}</span>)}
                  </div>
                  <div style={{ padding: "8px 10px", borderRadius: 10, background: "var(--green-tint)", color: "var(--green-700)", fontSize: 12, fontWeight: 700, lineHeight: 1.45 }}>
                    Prompt sugerido: {it.prompt}
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div className="mono" style={{ fontSize: 18, fontWeight: 850, color: col }}>{Math.round(it.score)}</div>
                  <div style={{ fontSize: 10.5, color: "var(--muted)" }}>score</div>
                  <div style={{ marginTop: 8, fontSize: 10.5, color: "var(--muted)" }}>{Math.round((it.confidence || 0) * 100)}% conf.</div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    );
  }
  if (part.type === "playbook") {
    return (
      <div style={{ marginTop: 10, padding: "12px 14px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
        <div style={{ fontSize: 12, fontWeight: 850, color: "var(--muted)", marginBottom: 8 }}>Cómo ejecutarlo</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {(part.steps || []).map((s, i) => (
            <div key={i} style={{ display: "flex", gap: 8, fontSize: 12.5, color: "var(--ink-2)", lineHeight: 1.45 }}>
              <span className="mono" style={{ color: "var(--green-700)", fontWeight: 850 }}>{i + 1}</span>
              <span>{s}</span>
            </div>
          ))}
        </div>
      </div>
    );
  }
  if (part.type === "recommendation") {
    return (
      <div style={{ display: "flex", alignItems: "center", gap: 14, padding: "12px 16px", borderRadius: 12, background: "var(--green-tint)", border: "1px solid var(--green-soft)", margin: "8px 0" }}>
        <Icon name="target" size={20} style={{ color: "var(--green-700)" }} />
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 12, color: "var(--muted)", fontWeight: 600 }}>{part.label}</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 700, color: "var(--green-700)" }}>{part.value}</div>
        </div>
        <div style={{ fontSize: 12, color: "var(--muted)", textAlign: "right" }}>{part.sub}</div>
      </div>
    );
  }
  if (part.type === "spreads") {
    return (
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10, margin: "10px 0" }}>
        {[["Conservador", part.conservative, "var(--green-700)"], ["Recomendado", part.recommended, "var(--blue)"], ["Agresivo", part.aggressive, "var(--gold-600)"]].map(([l, v, c], i) => (
          <div key={i} style={{ padding: "10px 14px", borderRadius: 10, background: "var(--surface-2)", border: "1px solid var(--line)", textAlign: "center" }}>
            <div style={{ fontSize: 11, color: "var(--muted)", fontWeight: 600, marginBottom: 4 }}>{l}</div>
            <div className="mono" style={{ fontSize: 16, fontWeight: 700, color: c }}>{v} bps</div>
          </div>
        ))}
      </div>
    );
  }
  if (part.type === "script") {
    return (
      <div style={{ padding: "14px 16px", borderRadius: 12, background: "var(--blue-tint)", border: "1px solid var(--blue-soft)", margin: "8px 0" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
          <Icon name="chat" size={15} style={{ color: "var(--blue)" }} />
          <span style={{ fontSize: 12, fontWeight: 700, color: "var(--blue)" }}>Mensaje sugerido</span>
        </div>
        <p style={{ margin: 0, fontSize: 13.5, color: "var(--ink-2)", lineHeight: 1.55, fontStyle: "italic" }}>{part.content}</p>
      </div>
    );
  }
  if (part.type === "risk") {
    const col = part.level === "Alto" ? "var(--reject)" : "var(--negotiate)";
    return (
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "10px 14px", borderRadius: 10, background: part.level === "Alto" ? "var(--reject-soft)" : "var(--negotiate-soft)", margin: "8px 0" }}>
        <Icon name="shield" size={17} style={{ color: col }} />
        <span style={{ fontSize: 13, fontWeight: 600, color: col }}>Riesgo relacional: {part.level} ({part.score}/100)</span>
      </div>
    );
  }
  if (part.type === "drivers") {
    const maxAbs = Math.max(...part.drivers.map(d => Math.abs(d.val)), 0.01);
    return (
      <div style={{ margin: "8px 0 4px" }}>
        <div style={{ fontSize: 12, fontWeight: 700, color: "var(--muted)", marginBottom: 8 }}>Factores principales</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {part.drivers.map((d, i) => {
            const col = d.val >= 0 ? "var(--green)" : "var(--reject)";
            const w = (Math.abs(d.val) / maxAbs) * 100;
            return (
              <div key={i} style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span style={{ width: 155, fontSize: 12, color: "var(--ink-2)", textAlign: "right", flexShrink: 0 }}>{d.label}</span>
                <div style={{ flex: 1, height: 7, borderRadius: 99, background: "var(--surface-3)", overflow: "hidden" }}>
                  <div style={{ width: w + "%", height: "100%", borderRadius: 99, background: col }} />
                </div>
                <span className="mono" style={{ width: 38, fontSize: 11, fontWeight: 600, color: col, textAlign: "right" }}>{d.val >= 0 ? "+" : ""}{d.val.toFixed(1)}</span>
              </div>
            );
          })}
        </div>
      </div>
    );
  }
  return null;
}

function AiMessage({ msg }) {
  const toolLabels = {
    resolve_client: "Cliente",
    simulate_quote: "Simulación Python",
    marketpulse_context: "MarketPulse",
  };
  const aiLabel = msg.aiMode === "ollama" ? "Ollama local" : msg.aiMode === "groq" ? "Groq" : msg.aiMode ? msg.aiMode : "Motor KYO";
  return (
    <div className="fade-up" style={{ display: "flex", gap: 12, maxWidth: 720 }}>
      <div style={{ width: 34, height: 34, borderRadius: 10, flexShrink: 0, background: "linear-gradient(140deg, var(--green) 0%, var(--green-700) 100%)", display: "grid", placeItems: "center", boxShadow: "0 2px 8px rgba(5,190,80,.2)" }}>
        <Icon name="sparkles" size={16} strokeWidth={2} style={{ color: "#fff" }} />
      </div>
      <div style={{ flex: 1, padding: "16px 20px", borderRadius: "4px 16px 16px 16px", background: "var(--surface)", border: "1px solid var(--line)", boxShadow: "var(--sh-1)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 7, flexWrap: "wrap", marginBottom: 12 }}>
          <span className="pill" style={{ background: "var(--green-soft)", color: "var(--green-700)", fontSize: 11, padding: "3px 9px" }}>
            <Icon name="sparkles" size={12} strokeWidth={2.2} />{aiLabel}
          </span>
          {(msg.toolCalls || []).map(t => (
            <span key={t} className="pill" style={{ background: "var(--surface-2)", color: "var(--muted)", fontSize: 10.5, padding: "3px 8px", border: "1px solid var(--line)" }}>
              {toolLabels[t] || t}
            </span>
          ))}
        </div>
        {msg.parts.map((p, i) => <ChatPart key={i} part={p} />)}
      </div>
    </div>
  );
}

function UserMessage({ text }) {
  return (
    <div className="fade-up" style={{ display: "flex", justifyContent: "flex-end" }}>
      <div style={{ maxWidth: 560, padding: "12px 18px", borderRadius: "16px 4px 16px 16px", background: "var(--ink)", color: "#fff", fontSize: 14, lineHeight: 1.55 }}>
        {text}
      </div>
    </div>
  );
}

/* ==== PROMPTS PAGE ==== */
function PromptsPage({ customPrompts, onChange, onBack }) {
  const [editing, setEditing] = useStateCh(null); // {id, label, icon, prompt} | "new"
  const [form, setForm] = useStateCh({ label: "", icon: "zap", prompt: "" });
  const [error, setError] = useStateCh("");

  const openNew = () => { setForm({ label: "", icon: "zap", prompt: "" }); setError(""); setEditing("new"); };
  const openEdit = (p) => { setForm({ label: p.label, icon: p.icon, prompt: p.prompt }); setError(""); setEditing(p.id); };
  const cancel = () => { setEditing(null); setError(""); };

  const save = () => {
    if (!form.label.trim()) { setError("El nombre es obligatorio."); return; }
    if (!form.prompt.trim()) { setError("El prompt no puede estar vacío."); return; }
    let next;
    if (editing === "new") {
      next = [...customPrompts, { id: "cp_" + Date.now(), label: form.label.trim(), icon: form.icon, prompt: form.prompt.trim() }];
    } else {
      next = customPrompts.map(p => p.id === editing ? { ...p, label: form.label.trim(), icon: form.icon, prompt: form.prompt.trim() } : p);
    }
    saveCustomPrompts(next);
    onChange(next);
    setEditing(null);
  };

  const remove = (id) => {
    if (!window.confirm("¿Eliminar este prompt?")) return;
    const next = customPrompts.filter(p => p.id !== id);
    saveCustomPrompts(next);
    onChange(next);
    if (editing === id) setEditing(null);
  };

  const fieldStyle = { width: "100%", padding: "9px 12px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", fontSize: 13.5, fontFamily: "var(--font)", color: "var(--ink)", outline: "none" };

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", height: "100%", padding: "24px 32px 16px", overflow: "auto" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 24 }}>
        <button onClick={onBack} style={{ width: 34, height: 34, borderRadius: 10, display: "grid", placeItems: "center", background: "var(--surface)", border: "1px solid var(--line)", color: "var(--muted)" }}>
          <Icon name="chevronL" size={16} strokeWidth={2} />
        </button>
        <div>
          <h2 style={{ margin: 0, fontSize: 22, fontWeight: 800, letterSpacing: "-0.02em" }}>Prompts personalizados</h2>
          <p style={{ margin: "3px 0 0", fontSize: 12.5, color: "var(--muted)" }}>Edita los prompts rápidos del Simulator Engine. Usa <code style={{ background: "var(--surface-2)", padding: "1px 5px", borderRadius: 5 }}>{"{client}"}</code>, <code style={{ background: "var(--surface-2)", padding: "1px 5px", borderRadius: 5 }}>{"{spread}"}</code>, <code style={{ background: "var(--surface-2)", padding: "1px 5px", borderRadius: 5 }}>{"{spread_high}"}</code> como variables.</p>
        </div>
      </div>

      {/* Default prompts */}
      <div style={{ marginBottom: 28 }}>
        <div className="eyebrow" style={{ marginBottom: 12 }}>Prompts de sistema</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {DEFAULT_PROMPTS.map((p, i) => (
            <div key={i} style={{ display: "flex", alignItems: "center", gap: 12, padding: "11px 14px", borderRadius: 12, background: "var(--surface-2)", border: "1px solid var(--line)" }}>
              <div style={{ width: 32, height: 32, borderRadius: 9, background: "var(--surface-3)", display: "grid", placeItems: "center", flexShrink: 0 }}>
                <Icon name={p.icon} size={16} strokeWidth={1.8} style={{ color: "var(--muted)" }} />
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13.5, fontWeight: 700, color: "var(--ink-2)", marginBottom: 2 }}>{p.label}</div>
                <div style={{ fontSize: 12, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.prompt}</div>
              </div>
              <span className="pill" style={{ fontSize: 10.5, color: "var(--muted)", background: "var(--surface-3)", border: "1px solid var(--line)", flexShrink: 0 }}>Sistema</span>
            </div>
          ))}
        </div>
      </div>

      {/* Custom prompts */}
      <div>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
          <div className="eyebrow">Prompts propios</div>
          {!editing && (
            <button onClick={openNew} style={{ display: "flex", alignItems: "center", gap: 6, padding: "7px 14px", borderRadius: 10, background: "var(--green)", color: "#fff", fontSize: 13, fontWeight: 700 }}>
              <Icon name="plus" size={14} strokeWidth={2.5} />Nuevo
            </button>
          )}
        </div>

        {/* Form: new or edit */}
        {editing && (
          <div style={{ padding: "18px 18px 16px", borderRadius: 14, background: "var(--surface)", border: "1px solid var(--green-soft)", boxShadow: "var(--sh-1)", marginBottom: 14 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 12, marginBottom: 12 }}>
              <div>
                <label style={{ fontSize: 11.5, fontWeight: 700, color: "var(--muted)", display: "block", marginBottom: 5 }}>Nombre</label>
                <input value={form.label} onChange={e => setForm(f => ({ ...f, label: e.target.value }))} placeholder="Ej: Analizar forward" style={fieldStyle} maxLength={48} />
              </div>
              <div>
                <label style={{ fontSize: 11.5, fontWeight: 700, color: "var(--muted)", display: "block", marginBottom: 5 }}>Icono</label>
                <select value={form.icon} onChange={e => setForm(f => ({ ...f, icon: e.target.value }))} style={{ ...fieldStyle, width: 120 }}>
                  {PROMPT_ICONS.map(ic => <option key={ic} value={ic}>{ic}</option>)}
                </select>
              </div>
            </div>
            <div style={{ marginBottom: 12 }}>
              <label style={{ fontSize: 11.5, fontWeight: 700, color: "var(--muted)", display: "block", marginBottom: 5 }}>Prompt</label>
              <textarea value={form.prompt} onChange={e => setForm(f => ({ ...f, prompt: e.target.value }))}
                placeholder="Escribe el prompt. Usa {client}, {spread} o {spread_high} como variables."
                rows={3} style={{ ...fieldStyle, resize: "vertical", minHeight: 72, lineHeight: 1.5 }} />
            </div>
            {error && <div style={{ fontSize: 12.5, color: "var(--reject)", marginBottom: 10 }}>{error}</div>}
            <div style={{ display: "flex", gap: 8 }}>
              <button onClick={save} style={{ padding: "8px 18px", borderRadius: 10, background: "var(--green)", color: "#fff", fontSize: 13, fontWeight: 700 }}>Guardar</button>
              <button onClick={cancel} style={{ padding: "8px 14px", borderRadius: 10, background: "var(--surface-2)", border: "1px solid var(--line)", fontSize: 13, color: "var(--muted)", fontWeight: 600 }}>Cancelar</button>
            </div>
          </div>
        )}

        {customPrompts.length === 0 && !editing && (
          <div style={{ padding: "24px 16px", textAlign: "center", color: "var(--muted)", fontSize: 13, borderRadius: 12, border: "1px dashed var(--line)" }}>
            Todavía no tienes prompts propios. Crea uno con el botón <b>Nuevo</b>.
          </div>
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {customPrompts.map((p) => (
            <div key={p.id} style={{ display: "flex", alignItems: "center", gap: 12, padding: "11px 14px", borderRadius: 12, background: "var(--surface)", border: "1px solid var(--line)", boxShadow: "var(--sh-1)" }}>
              <div style={{ width: 32, height: 32, borderRadius: 9, background: "var(--green-tint)", display: "grid", placeItems: "center", flexShrink: 0 }}>
                <Icon name={p.icon || "zap"} size={16} strokeWidth={1.8} style={{ color: "var(--green-700)" }} />
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 13.5, fontWeight: 700, color: "var(--ink)", marginBottom: 2 }}>{p.label}</div>
                <div style={{ fontSize: 12, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.prompt}</div>
              </div>
              <button onClick={() => openEdit(p)} style={{ width: 30, height: 30, borderRadius: 8, display: "grid", placeItems: "center", color: "var(--muted)", background: "var(--surface-2)", border: "1px solid var(--line)" }}>
                <Icon name="edit" size={14} strokeWidth={1.9} />
              </button>
              <button onClick={() => remove(p.id)} style={{ width: 30, height: 30, borderRadius: 8, display: "grid", placeItems: "center", color: "var(--reject)", background: "var(--reject-soft)", border: "1px solid color-mix(in srgb,var(--reject) 18%,#fff)" }}>
                <Icon name="trash" size={14} strokeWidth={1.9} />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ==== SAVED CHATS SIDEBAR ==== */
function ChatSidebar({ chats, activeId, onSelect, onNew, onPin, onDelete, onRename, onExport, onPrompts }) {
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const [search, setSearch] = useStateCh("");
  const filteredChats = sortScenarioChats(chats).filter(ch => {
    const cl = clients.find(c => c.cu === ch.clientCU);
    const hay = `${ch.title || ""} ${cl?.name || ""}`.toLowerCase();
    return hay.includes(search.toLowerCase());
  });
  return (
    <div style={{ width: 260, flexShrink: 0, borderRight: "1px solid var(--line)", background: "var(--surface)", display: "flex", flexDirection: "column", height: "100%" }}>
      <div style={{ padding: "16px 14px 12px", borderBottom: "1px solid var(--line)" }}>
        <button onClick={onNew} style={{
          display: "flex", alignItems: "center", gap: 8, width: "100%", padding: "10px 14px", borderRadius: 11,
          fontSize: 13.5, fontWeight: 700, color: "#fff", background: "var(--green)", boxShadow: "0 3px 10px rgba(5,190,80,.22)",
        }}>
          <Icon name="plus" size={16} strokeWidth={2.5} />Nuevo escenario
        </button>
        <div style={{ display: "flex", alignItems: "center", gap: 7, marginTop: 10, padding: "8px 10px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface-2)" }}>
          <Icon name="search" size={14} style={{ color: "var(--muted)" }} />
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Buscar chats" style={{ border: "none", outline: "none", background: "transparent", width: "100%", fontSize: 12.5, fontFamily: "var(--font)" }} />
        </div>
      </div>
      <div style={{ flex: 1, overflow: "auto", padding: "8px 8px" }}>
        <div className="eyebrow" style={{ padding: "6px 8px 8px", fontSize: 10 }}>Conversaciones guardadas</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          {filteredChats.length === 0 && (
            <div style={{ padding: "18px 10px", fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>No hay escenarios que coincidan.</div>
          )}
          {filteredChats.map(ch => {
            const cl = clients.find(c => c.cu === ch.clientCU);
            const isActive = ch.id === activeId;
            return (
              <div key={ch.id} style={{
                display: "grid", gridTemplateColumns: "1fr auto", gap: 4, alignItems: "start", width: "100%",
                padding: "9px 9px 8px", borderRadius: 10, transition: "all .12s",
                background: isActive ? "var(--green-tint)" : "transparent",
                border: isActive ? "1px solid var(--green-soft)" : "1px solid transparent",
              }}
                onMouseEnter={e => { if (!isActive) e.currentTarget.style.background = "var(--surface-2)"; }}
                onMouseLeave={e => { if (!isActive) e.currentTarget.style.background = isActive ? "var(--green-tint)" : "transparent"; }}>
                <button onClick={() => onSelect(ch.id)} style={{ textAlign: "left", minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: isActive ? 700 : 600, color: isActive ? "var(--green-700)" : "var(--ink-2)", lineHeight: 1.35 }}>
                    {ch.pinned && <Icon name="bookmark" size={12} strokeWidth={2.5} style={{ color: "var(--gold-600)", flexShrink: 0 }} />}
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{ch.title}</span>
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11.5, color: "var(--muted)", marginTop: 4, flexWrap: "wrap" }}>
                    <span>{ch.date}</span>
                    {cl && <><span>·</span><span>{cl.name.split(" ")[0]}</span></>}
                    <span>·</span>
                    <span>{ch.msgCount || 0} msgs</span>
                  </div>
                </button>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 24px)", gap: 2 }}>
                  <button title={ch.pinned ? "Quitar pin" : "Pinear"} onClick={(e) => { e.stopPropagation(); onPin(ch.id); }} style={{ width: 24, height: 24, borderRadius: 7, color: ch.pinned ? "var(--gold-600)" : "var(--muted)", display: "grid", placeItems: "center" }}>
                    <Icon name="bookmark" size={13} strokeWidth={2} />
                  </button>
                  <button title="Renombrar" onClick={(e) => { e.stopPropagation(); onRename(ch.id); }} style={{ width: 24, height: 24, borderRadius: 7, color: "var(--muted)", display: "grid", placeItems: "center" }}>
                    <Icon name="edit" size={13} strokeWidth={1.9} />
                  </button>
                  <button title="Exportar" onClick={(e) => { e.stopPropagation(); onExport(ch.id); }} style={{ width: 24, height: 24, borderRadius: 7, color: "var(--muted)", display: "grid", placeItems: "center" }}>
                    <Icon name="download" size={13} strokeWidth={1.9} />
                  </button>
                  <button title="Borrar" onClick={(e) => { e.stopPropagation(); onDelete(ch.id); }} style={{ width: 24, height: 24, borderRadius: 7, color: "var(--reject)", display: "grid", placeItems: "center" }}>
                    <Icon name="trash" size={13} strokeWidth={1.9} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
      {/* Footer: Prompts button */}
      <div style={{ padding: "10px 10px", borderTop: "1px solid var(--line)" }}>
        <button onClick={onPrompts} style={{
          display: "flex", alignItems: "center", gap: 9, width: "100%", padding: "9px 12px", borderRadius: 10,
          fontSize: 13, fontWeight: 600, color: "var(--muted)", background: "transparent", transition: "all .12s",
        }}
          onMouseEnter={e => { e.currentTarget.style.background = "var(--surface-2)"; }}
          onMouseLeave={e => { e.currentTarget.style.background = "transparent"; }}>
          <Icon name="zap" size={15} strokeWidth={1.9} />Prompts personalizados
        </button>
      </div>
    </div>
  );
}

/* ==== CHAT VIEW ==== */
function ChatView({ navigate, initialCU, initialSpread, initialProduct }) {
  const { fmt, savedChats } = window.KYO;
  const clients = window.KYO.getVisibleClients ? window.KYO.getVisibleClients() : window.KYO.clients;
  const [aiState, setAiState] = useStateCh(window.KYO.localAiState || {});
  const [messages, setMessages] = useStateCh([]);
  const [input, setInput] = useStateCh("");
  const [loading, setLoading] = useStateCh(false);
  const [selectedCU, setSelectedCU] = useStateCh(initialCU || "");
  const [activeChat, setActiveChat] = useStateCh(null);
  const [allChats, setAllChats] = useStateCh(() => loadScenarioChats(savedChats, clients));
  const [customPrompts, setCustomPrompts] = useStateCh(loadCustomPrompts);
  const [subView, setSubView] = useStateCh("chat"); // "chat" | "prompts"
  const scrollRef = useRefCh(null);

  const allPrompts = [...DEFAULT_PROMPTS, ...customPrompts];

  const selectedClient = clients.find(c => c.cu === selectedCU);
  const refClient = selectedClient || clients[0];

  useEffectCh(() => {
    const onAi = (e) => setAiState(e.detail || window.KYO.localAiState || {});
    window.addEventListener("kyo:local-ai-updated", onAi);
    if (window.KYO.loadLocalAiStatus) window.KYO.loadLocalAiStatus().then(setAiState).catch(() => {});
    return () => window.removeEventListener("kyo:local-ai-updated", onAi);
  }, []);

  useEffectCh(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages]);

  useEffectCh(() => {
    persistScenarioChats(allChats);
  }, [allChats]);

  useEffectCh(() => {
    if (initialCU) {
      const c = clients.find(cl => cl.cu === initialCU);
      if (c) {
        const sp = initialSpread || c.stats.medianAccepted + 2;
        const prompt = `Simula una cotización de ${initialProduct || c.stats.mainProduct} ${c.pair} para ${c.name} por ${fmt.usd(c.stats.avgTicketUSD)} a ${sp} bps.`;
        handleSend(prompt);
      }
    }
  }, []);

  const handleSend = useCbCh(async (text) => {
    const msg = text || input;
    if (!msg.trim()) return;
    if (!clients.length) return;
    setInput("");
    const userMessage = { role: "user", text: msg };
    const nextActive = activeChat || ("ch" + Date.now());
    setMessages(prev => [...prev, userMessage]);
    if (!activeChat) {
      const title = generateChatTitle(msg);
      const draftChat = { id: nextActive, title, date: todayChatLabel(), clientCU: selectedCU || "", msgCount: 1, messages: [userMessage] };
      setAllChats(prev => [draftChat, ...prev]);
      setActiveChat(nextActive);
    } else {
      setAllChats(prev => prev.map(ch => ch.id === activeChat ? { ...ch, msgCount: (ch.messages || []).length + 1, messages: [...(ch.messages || []), userMessage] } : ch));
    }
    setLoading(true);

    try {
      const response = await requestScenarioResponse(msg, clients, selectedCU);
      const aiMessage = { role: "ai", parts: response.parts || [], result: response.result, clientCU: response.client?.cu || "", aiMode: response.aiMode, toolCalls: response.toolCalls || [] };
      setMessages(prev => [...prev, aiMessage]);
      if (response.client && !selectedCU) setSelectedCU(response.client.cu);

      setAllChats(prev => prev.map(ch => {
        if (ch.id !== nextActive) return ch;
        const savedMessages = [...(ch.messages || []), aiMessage];
        return { ...ch, clientCU: ch.clientCU || response.client?.cu || "", msgCount: savedMessages.length, messages: savedMessages };
      }));
    } catch (e) {
      const aiMessage = { role: "ai", parts: [{ type: "text", content: e.message || "No pude generar el escenario." }], result: null, clientCU: selectedCU || "" };
      setMessages(prev => [...prev, aiMessage]);
      setAllChats(prev => prev.map(ch => {
        if (ch.id !== nextActive) return ch;
        const savedMessages = [...(ch.messages || []), aiMessage];
        return { ...ch, msgCount: savedMessages.length, messages: savedMessages };
      }));
    } finally {
      setLoading(false);
    }
  }, [input, clients, selectedCU, activeChat]);

  const fillPrompt = useCbCh((template) => {
    const c = selectedClient || clients[0];
    if (!c) return;
    const text = template.replace("{client}", c.name).replace("{spread}", String(c.stats.medianAccepted)).replace("{spread_high}", String(Math.round(c.stats.medianAccepted + 4)));
    handleSend(text);
  }, [selectedClient, clients, handleSend]);

  const handleNewChat = useCbCh(() => {
    setMessages([]);
    setActiveChat(null);
    setSelectedCU("");
  }, []);

  const handleSelectChat = useCbCh((id) => {
    setActiveChat(id);
    const ch = allChats.find(c => c.id === id);
    setMessages(ch?.messages || []);
    if (ch && ch.clientCU) setSelectedCU(ch.clientCU);
  }, [allChats]);

  const handlePinChat = useCbCh((id) => {
    setAllChats(prev => prev.map(ch => ch.id === id ? { ...ch, pinned: !ch.pinned } : ch));
  }, []);

  const handleRenameChat = useCbCh((id) => {
    const ch = allChats.find(c => c.id === id);
    if (!ch) return;
    const next = window.prompt("Nuevo nombre del escenario", ch.title || "");
    if (!next || !next.trim()) return;
    setAllChats(prev => prev.map(item => item.id === id ? { ...item, title: next.trim() } : item));
  }, [allChats]);

  const handleDeleteChat = useCbCh((id) => {
    const ch = allChats.find(c => c.id === id);
    if (!ch) return;
    if (!window.confirm(`¿Borrar "${ch.title}"?`)) return;
    setAllChats(prev => prev.filter(item => item.id !== id));
    if (activeChat === id) {
      setActiveChat(null);
      setMessages([]);
      setSelectedCU("");
    }
  }, [allChats, activeChat]);

  const handleExportChat = useCbCh((id) => {
    const ch = allChats.find(c => c.id === id);
    if (ch) downloadChatTranscript(ch);
  }, [allChats]);

  const handleClearMessages = useCbCh(() => {
    if (!messages.length) return;
    if (!window.confirm("¿Borrar los mensajes de este escenario?")) return;
    setMessages([]);
    if (activeChat) {
      setAllChats(prev => prev.map(ch => ch.id === activeChat ? { ...ch, msgCount: 0, messages: [] } : ch));
    }
  }, [messages, activeChat]);

  const activeChatObj = allChats.find(ch => ch.id === activeChat);

  if (subView === "prompts") {
    return (
      <div style={{ display: "flex", height: "100%", margin: "-20px -28px -8px" }}>
        <ChatSidebar
          chats={allChats}
          activeId={activeChat}
          onSelect={id => { handleSelectChat(id); setSubView("chat"); }}
          onNew={() => { handleNewChat(); setSubView("chat"); }}
          onPin={handlePinChat}
          onDelete={handleDeleteChat}
          onRename={handleRenameChat}
          onExport={handleExportChat}
          onPrompts={() => setSubView("prompts")}
        />
        <PromptsPage
          customPrompts={customPrompts}
          onChange={setCustomPrompts}
          onBack={() => setSubView("chat")}
        />
      </div>
    );
  }

  return (
    <div style={{ display: "flex", height: "100%", margin: "-20px -28px -8px" }}>
      {/* Saved conversations sidebar */}
      <ChatSidebar
        chats={allChats}
        activeId={activeChat}
        onSelect={handleSelectChat}
        onNew={handleNewChat}
        onPin={handlePinChat}
        onDelete={handleDeleteChat}
        onRename={handleRenameChat}
        onExport={handleExportChat}
        onPrompts={() => setSubView("prompts")}
      />

      {/* Main chat area */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", height: "100%", padding: "20px 28px 8px" }}>
        {/* Header */}
        <div style={{ padding: "0 0 16px", flexShrink: 0 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div>
              <h1 style={{ margin: "0 0 4px", fontSize: 28, fontWeight: 800, letterSpacing: "-0.02em" }}>
                {activeChatObj ? <><span style={{ color: "var(--muted)", fontWeight: 700 }}>KYO:</span> {activeChatObj.title}</> : "KYO"}
              </h1>
              <div style={{ display: "flex", gap: 7, flexWrap: "wrap", marginTop: 7 }}>
                <span className="pill" style={{ background: aiState.ready ? "var(--green-soft)" : "var(--gold-soft)", color: aiState.ready ? "var(--green-700)" : "var(--gold-600)", fontSize: 11.5 }}>
                  <Icon name={aiState.ready ? "check" : "alert"} size={12} strokeWidth={2.2} />
                  {aiState.ready ? `${aiState.model || "qwen3.5:4b"}` : "IA pendiente"}
                </span>
                <span className="pill" style={{ background: "var(--blue-tint)", color: "var(--blue)", fontSize: 11.5 }}>
                  Pricing engine
                </span>
                <span className="pill" style={{ background: "var(--surface-2)", color: "var(--muted)", fontSize: 11.5, border: "1px solid var(--line)" }}>
                  MarketPulse
                </span>
              </div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              {activeChatObj && (
                <>
                  <button title={activeChatObj.pinned ? "Quitar pin" : "Pinear"} onClick={() => handlePinChat(activeChatObj.id)} style={{ width: 36, height: 36, borderRadius: 10, display: "grid", placeItems: "center", color: activeChatObj.pinned ? "var(--gold-600)" : "var(--muted)", background: "var(--surface)", border: "1px solid var(--line)" }}>
                    <Icon name="bookmark" size={16} strokeWidth={2.1} />
                  </button>
                  <button title="Renombrar" onClick={() => handleRenameChat(activeChatObj.id)} style={{ width: 36, height: 36, borderRadius: 10, display: "grid", placeItems: "center", color: "var(--muted)", background: "var(--surface)", border: "1px solid var(--line)" }}>
                    <Icon name="edit" size={16} strokeWidth={1.9} />
                  </button>
                  <button title="Exportar transcript" onClick={() => handleExportChat(activeChatObj.id)} style={{ width: 36, height: 36, borderRadius: 10, display: "grid", placeItems: "center", color: "var(--muted)", background: "var(--surface)", border: "1px solid var(--line)" }}>
                    <Icon name="download" size={16} strokeWidth={1.9} />
                  </button>
                  <button title="Borrar mensajes" onClick={handleClearMessages} disabled={!messages.length} style={{ width: 36, height: 36, borderRadius: 10, display: "grid", placeItems: "center", color: messages.length ? "var(--muted)" : "var(--muted-2)", background: "var(--surface)", border: "1px solid var(--line)", opacity: messages.length ? 1 : .55 }}>
                    <Icon name="refresh" size={16} strokeWidth={1.9} />
                  </button>
                  <button title="Borrar chat" onClick={() => handleDeleteChat(activeChatObj.id)} style={{ width: 36, height: 36, borderRadius: 10, display: "grid", placeItems: "center", color: "var(--reject)", background: "var(--reject-soft)", border: "1px solid color-mix(in srgb,var(--reject) 22%,#fff)" }}>
                    <Icon name="trash" size={16} strokeWidth={1.9} />
                  </button>
                </>
              )}
              <span style={{ fontSize: 12.5, color: "var(--muted)", fontWeight: 600 }}>Cliente:</span>
              <select value={selectedCU} onChange={e => setSelectedCU(e.target.value)} style={{
                height: 36, padding: "0 12px", borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)",
                fontSize: 13, fontWeight: 600, fontFamily: "var(--font)", color: "var(--ink-2)" }}>
                <option value="">Auto-detección</option>
                {clients.map(c => <option key={c.cu} value={c.cu}>{c.name}</option>)}
              </select>
            </div>
          </div>
        </div>

        {/* Messages */}
        <div ref={scrollRef} style={{ flex: 1, overflow: "auto", display: "flex", flexDirection: "column", gap: 18, padding: "8px 0" }}>
          {messages.length === 0 && (
            <div className="fade-up" style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: 40 }}>
              <div style={{ width: 64, height: 64, borderRadius: 18, background: "linear-gradient(140deg, var(--green) 0%, var(--green-700) 100%)", display: "grid", placeItems: "center", marginBottom: 20, boxShadow: "0 8px 24px rgba(5,190,80,.2)" }}>
                <Icon name="sparkles" size={30} strokeWidth={1.6} style={{ color: "#fff" }} />
              </div>
              <h3 style={{ margin: "0 0 8px", fontSize: 20, fontWeight: 700 }}>Simulator Engine</h3>
              <p style={{ margin: "0 0 28px", fontSize: 14, color: "var(--muted)", maxWidth: 440, textAlign: "center", lineHeight: 1.55 }}>
                Describe un escenario de cotización. KYO resuelve el cliente, simula el precio con el Pricing engine, cruza contexto de MarketPulse y redacta el análisis.
              </p>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10, maxWidth: 620, width: "100%" }}>
                {allPrompts.map((qp, i) => (
                  <button key={i} onClick={() => fillPrompt(qp.prompt)} style={{
                    padding: "14px 14px 16px", borderRadius: 13, background: "var(--surface)", border: "1px solid var(--line)",
                    textAlign: "left", cursor: "pointer", transition: "all .15s" }}
                    onMouseEnter={e => { e.currentTarget.style.boxShadow = "var(--sh-2)"; e.currentTarget.style.transform = "translateY(-1px)"; }}
                    onMouseLeave={e => { e.currentTarget.style.boxShadow = "none"; e.currentTarget.style.transform = "none"; }}>
                    <Icon name={qp.icon} size={18} strokeWidth={1.7} style={{ color: "var(--green-700)", marginBottom: 8, display: "block" }} />
                    <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 3 }}>{qp.label}</div>
                    <div style={{ fontSize: 11.5, color: "var(--muted)", lineHeight: 1.4 }}>{(refClient
                      ? qp.prompt.replace("{client}", refClient.name).replace("{spread}", String(refClient.stats?.medianAccepted ?? "—")).replace("{spread_high}", String(refClient.stats ? Math.round(refClient.stats.medianAccepted + 4) : "—"))
                      : qp.prompt.replace(/\{client\}/g, "el cliente").replace(/\{spread\}/g, "—").replace(/\{spread_high\}/g, "—")
                    ).slice(0, 60)}…</div>
                  </button>
                ))}
              </div>
            </div>
          )}
          
          {messages.map((msg, i) => (
            msg.role === "user" ? <UserMessage key={i} text={msg.text} /> : <AiMessage key={i} msg={msg} />
          ))}

          {loading && (
            <div style={{ display: "flex", gap: 12 }}>
              <div style={{ width: 34, height: 34, borderRadius: 10, flexShrink: 0, background: "linear-gradient(140deg, var(--green) 0%, var(--green-700) 100%)", display: "grid", placeItems: "center" }}>
                <Icon name="sparkles" size={16} strokeWidth={2} style={{ color: "#fff" }} />
              </div>
              <div style={{ padding: "16px 20px", borderRadius: "4px 16px 16px 16px", background: "var(--surface)", border: "1px solid var(--line)" }}>
                <div style={{ fontSize: 12.5, color: "var(--muted)", marginBottom: 9, fontWeight: 700 }}>
                  Consultando Pricing engine + MarketPulse + IA…
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  {[0, 1, 2].map(i => <span key={i} style={{ width: 8, height: 8, borderRadius: 99, background: "var(--muted-2)", animation: `pulse 1.2s ease-in-out ${i * 0.15}s infinite` }} />)}
                </div>
                <style>{`@keyframes pulse { 0%,80%,100% { opacity:.3; transform:scale(.8); } 40% { opacity:1; transform:scale(1); } }`}</style>
              </div>
            </div>
          )}
        </div>

        {/* Input */}
        <div style={{ flexShrink: 0, padding: "14px 0 4px" }}>
          <div style={{ display: "flex", gap: 10, alignItems: "flex-end" }}>
            <div style={{ flex: 1 }}>
              <textarea value={input} onChange={e => setInput(e.target.value)}
                onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); } }}
                placeholder="Describe un escenario de cotización…" rows={1}
                style={{
                  width: "100%", minHeight: 48, maxHeight: 120, padding: "14px 16px", borderRadius: 14, border: "1px solid var(--line)",
                  background: "var(--surface)", fontSize: 14, fontFamily: "var(--font)", color: "var(--ink)",
                  resize: "none", outline: "none", boxShadow: "var(--sh-1)", lineHeight: 1.5,
                }}
                onFocus={e => e.target.style.borderColor = "var(--green)"}
                onBlur={e => e.target.style.borderColor = "var(--line)"}
              />
            </div>
            <button onClick={() => handleSend()} disabled={!input.trim() || loading} style={{
              width: 48, height: 48, borderRadius: 14, background: input.trim() ? "var(--green)" : "var(--surface-3)",
              color: input.trim() ? "#fff" : "var(--muted-2)", display: "grid", placeItems: "center", transition: "all .15s",
              boxShadow: input.trim() ? "0 4px 12px rgba(5,190,80,.25)" : "none",
            }}>
              <Icon name="send" size={19} strokeWidth={2} />
            </button>
          </div>
          <div style={{ textAlign: "center", padding: "8px 0 0", fontSize: 11, color: "var(--muted-2)" }}>
            Respuesta generada por /api/scenario-chat · Pricing engine + MarketPulse + IA
          </div>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, { ChatView });
