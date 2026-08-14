// agenda.jsx — Agenda comercial personal, conectada con Calendario y perfil de cliente.
const {
  useState: useStateAgenda,
  useEffect: useEffectAgenda,
  useMemo: useMemoAgenda,
  useRef: useRefAgenda,
} = React;

const AGENDA_OUTCOMES = [
  { id: "contacted", label: "Contactado", tone: "blue" },
  { id: "no_answer", label: "No respondió", tone: "neutral" },
  { id: "rescheduled", label: "Reprogramado", tone: "neutral" },
  { id: "promise_confirmed", label: "Promesa confirmada", tone: "green" },
  { id: "will_not_operate", label: "No operará", tone: "neutral" },
];

const AGENDA_TYPES = [
  { id: "follow_up", label: "Contactar / seguimiento" },
  { id: "promised_operation", label: "Operación prometida" },
  { id: "meeting", label: "Reunión" },
];

const AGENDA_CHANNELS = ["Llamada", "Correo", "Teams", "WhatsApp", "Presencial"];
const AGENDA_RECURRENCES = [
  { id: "none", label: "No se repite" },
  { id: "daily", label: "Cada día" },
  { id: "weekly", label: "Cada semana" },
  { id: "monthly", label: "Cada mes" },
  { id: "yearly", label: "Cada año" },
];
const AGENDA_WEEKDAYS = ["L", "M", "Mi", "J", "V", "S", "D"];

function agendaLimaToday() {
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/Lima", year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(new Date());
    const values = {};
    parts.forEach(part => { values[part.type] = part.value; });
    return values.year + "-" + values.month + "-" + values.day;
  } catch (error) {
    const now = new Date();
    return now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0") + "-" + String(now.getDate()).padStart(2, "0");
  }
}

function agendaLimaNowInput() {
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/Lima", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(new Date());
    const values = {};
    parts.forEach(part => { values[part.type] = part.value; });
    return values.year + "-" + values.month + "-" + values.day + "T" + values.hour + ":" + values.minute;
  } catch (error) {
    const now = new Date();
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }
}

function agendaLimaDateTimeParts(value) {
  const date = new Date(value);
  if (!value || Number.isNaN(date.getTime())) return { date: String(value || "").slice(0, 10), time: "" };
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/Lima", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(date);
    const values = {};
    parts.forEach(part => { values[part.type] = part.value; });
    return { date: values.year + "-" + values.month + "-" + values.day, time: values.hour + ":" + values.minute };
  } catch (error) {
    return { date: String(value).slice(0, 10), time: String(value).slice(11, 16) };
  }
}

function agendaIsoShift(iso, days) {
  const value = /^\d{4}-\d{2}-\d{2}$/.test(String(iso || "")) ? iso : agendaLimaToday();
  const date = new Date(value + "T12:00:00");
  date.setDate(date.getDate() + days);
  return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0") + "-" + String(date.getDate()).padStart(2, "0");
}

function agendaDateLabel(iso, withWeekday = true) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(iso || ""))) return "Sin fecha";
  try {
    const date = new Date(iso + "T12:00:00");
    const text = new Intl.DateTimeFormat("es-PE", {
      timeZone: "America/Lima",
      ...(withWeekday ? { weekday: "long" } : {}),
      day: "numeric", month: "long", year: "numeric",
    }).format(date);
    return text.charAt(0).toUpperCase() + text.slice(1);
  } catch (error) {
    return iso;
  }
}

function agendaFinite(value) {
  if (value == null || (typeof value === "string" && value.trim() === "")) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function agendaFirstFinite() {
  for (let index = 0; index < arguments.length; index += 1) {
    const value = agendaFinite(arguments[index]);
    if (value != null) return value;
  }
  return null;
}

function agendaText(value, fallback = "Sin datos") {
  return value == null || String(value).trim() === "" ? fallback : String(value);
}

function agendaDirection(value, fallback = "Compra") {
  const normalized = String(value == null ? "" : value).trim().toLocaleLowerCase("es-PE").replace(/[\s_\-/]+/g, " ");
  const compact = normalized.replace(/\s/g, "");
  if (["v", "venta", "sell", "sale"].includes(compact) || normalized.startsWith("venta ")) return "Venta";
  if (["c", "compra", "buy", "purchase"].includes(compact) || normalized.startsWith("compra ")) return "Compra";
  return fallback === "Venta" ? "Venta" : "Compra";
}

/* tel: solo admite dígitos y un "+" inicial; los separadores del número guardado
   (espacios, guiones, paréntesis) rompen el enlace en Windows/Teams. */
function agendaTelHref(value) {
  return "tel:" + String(value || "").replace(/[^\d+]/g, "");
}

function agendaMoney(value) {
  const number = agendaFinite(value);
  if (number == null) return "Sin datos";
  if (number >= 1000000) return "USD " + (number / 1000000).toFixed(number >= 10000000 ? 1 : 2) + "M";
  if (number >= 1000) return "USD " + Math.round(number / 1000) + "K";
  return "USD " + Math.round(number).toLocaleString("en-US");
}

function agendaBps(value) {
  const number = agendaFinite(value);
  return number == null ? "Sin datos" : number.toFixed(1) + " bps";
}

/* Spreads COTIZABLES: la mesa cotiza en bps enteros, mostrar 17.0 sugiere una
   precision que el spread no tiene. No aplica al historico ni al benchmark,
   que son promedios medidos y sí tienen decimales legitimos. */
function agendaBpsEntero(value) {
  const number = agendaFinite(value);
  return number == null ? "Sin datos" : Math.round(number) + " bps";
}

function agendaPct(value) {
  const number = agendaFinite(value);
  if (number == null) return "Sin datos";
  return Math.round(number <= 1 ? number * 100 : number) + "%";
}

function agendaOwnerValue() {
  const kyo = window.KYO || {};
  const raw = typeof kyo.agendaOwner === "function" ? kyo.agendaOwner() : null;
  if (raw && typeof raw === "object") {
    return {
      id: String(raw.id || raw.ownerId || raw.email || raw.name || "trader"),
      name: raw.name || raw.label || raw.email || "Trader",
    };
  }
  if (raw) return { id: String(raw), name: (kyo.user && kyo.user.name) || String(raw) };
  const user = kyo.user || {};
  return { id: String(user.id || user.email || user.name || "trader"), name: user.name || "Trader" };
}

function agendaClients() {
  const kyo = window.KYO || {};
  const clients = typeof kyo.getVisibleClients === "function" ? kyo.getVisibleClients() : kyo.clients;
  return Array.isArray(clients) ? clients : [];
}

function agendaCuKey(value) {
  const text = String(value == null ? "" : value).trim();
  const digits = text.replace(/\D/g, "");
  return digits ? digits.replace(/^0+(?=\d)/, "") : text.toLowerCase();
}

function agendaFindClient(cu) {
  const key = agendaCuKey(cu);
  return agendaClients().find(client => agendaCuKey(client.cu) === key) || null;
}

function agendaClientDefaults(client, requestedDirection) {
  if (!client) return { product: "Spot", direction: agendaDirection(requestedDirection), currency: "USD/PEN", volumeUSD: null, proposedSpread: null, operationProbability: null };
  const quotes = [...(client.quotes || [])].sort((a, b) => String(b.fecha || b.date || "").localeCompare(String(a.fecha || a.date || "")));
  const latest = quotes[0] || {};
  const direction = agendaDirection(requestedDirection || latest.tipo);
  const ticket = window.KYO && typeof window.KYO.typicalTicket === "function" ? window.KYO.typicalTicket(client, direction) : null;
  return {
    product: client.stats && client.stats.mainProduct || latest.product || client.product || "Spot",
    direction,
    currency: latest.pair || client.pair || client.main_moneda || client.stats && client.stats.mainPair || "USD/PEN",
    volumeUSD: agendaFirstFinite(ticket && ticket.value, client.stats && client.stats.avgTicketUSD),
    proposedSpread: agendaFirstFinite(client.stats && client.stats.medianAccepted, client.activity && client.activity.spreadAvg3m && client.activity.spreadAvg3m.bps, client.activity && client.activity.spreadAvg && client.activity.spreadAvg.bps),
    operationProbability: agendaFirstFinite(client.operationProbability, client.probability),
  };
}

function agendaRecurrenceLabel(item) {
  const recurrence = item && item.recurrence;
  if (!recurrence || !recurrence.frequency) return "";
  const labels = { daily: "Diario", weekly: "Semanal", monthly: "Mensual", yearly: "Anual" };
  const every = Number(recurrence.interval || 1);
  const base = labels[recurrence.frequency] || "Recurrente";
  return every > 1 ? base + " · cada " + every : base;
}

function agendaPricingHasValues(value) {
  return ["conservative", "recommended", "aggressive", "minimumChargeable", "maximumChargeable"]
    .some(key => agendaResult(value, key) != null);
}

function agendaResult(value, key) {
  if (!value) return null;
  if (key && value[key] != null) return value[key];
  if (value.result && (!key || value.result[key] != null)) return key ? value.result[key] : value.result;
  if (value.pricing && (!key || value.pricing[key] != null)) return key ? value.pricing[key] : value.pricing;
  return null;
}

function agendaOfferSignature(offer) {
  return JSON.stringify({
    cu: String(offer && offer.cu || ""),
    product: String(offer && offer.product || ""),
    direction: agendaDirection(offer && offer.direction),
    volumeUSD: agendaFinite(offer && offer.volumeUSD),
    proposedSpread: agendaFinite(offer && offer.proposedSpread),
  });
}

function agendaNormalizeItem(raw) {
  const item = raw && typeof raw === "object" ? raw : {};
  const intelligence = item.intelligenceSnapshot && typeof item.intelligenceSnapshot === "object" ? item.intelligenceSnapshot : {};
  const pricing = item.pricingSnapshot || item.pricing || intelligence.pricing || intelligence.pricingResult || null;
  const activity = intelligence.activity && typeof intelligence.activity === "object" ? intelligence.activity : {};
  const spreadSnapshot = item.spreadSnapshot || {
    historical: {
      min: activity.spreadMin && activity.spreadMin.bps != null ? activity.spreadMin.bps : activity.spreadMin,
      avg: activity.spreadAvg && activity.spreadAvg.bps != null ? activity.spreadAvg.bps : activity.spreadAvg,
      max: activity.spreadMax && activity.spreadMax.bps != null ? activity.spreadMax.bps : activity.spreadMax,
      min3m: activity.spreadMin3m && activity.spreadMin3m.bps != null ? activity.spreadMin3m.bps : activity.spreadMin3m,
      avg3m: activity.spreadAvg3m && activity.spreadAvg3m.bps != null ? activity.spreadAvg3m.bps : activity.spreadAvg3m,
      max3m: activity.spreadMax3m && activity.spreadMax3m.bps != null ? activity.spreadMax3m.bps : activity.spreadMax3m,
      period: "3M",
    },
    recommended: pricing && pricing.recommended,
  };
  const contactState = item.contactState || item.tag || "required";
  const contactLabels = {
    required: "Contactar", contacted: "Contactado", no_answer: "No respondió",
    rescheduled: "Reprogramado", promise_confirmed: "Promesa confirmada",
    will_not_operate: "No operará",
  };
  return {
    ...item,
    type: item.type || item.kind || "follow_up",
    dueDate: item.dueDate || item.scheduledDate || agendaLimaToday(),
    dueTime: item.dueTime != null ? item.dueTime : item.scheduledTime || "",
    tag: item.tag || contactLabels[contactState] || "Contactar",
    pricingSnapshot: pricing,
    spreadSnapshot,
    operationProbability: agendaFirstFinite(item.operationProbability, intelligence.operationProbability, intelligence.probability, intelligence.calendarProbability),
    proposedSpread: agendaFirstFinite(item.proposedSpread, pricing && pricing.proposedSpread, intelligence.proposedSpread),
  };
}

function agendaTone(status) {
  const key = String(status || "").toLowerCase();
  if (/venc|overdue|will_not|cancel/.test(key)) return { color: "var(--reject)", bg: "var(--reject-soft)" };
  if (/prom|operaci|confirm|complete/.test(key)) return { color: "var(--green-700)", bg: "var(--green-soft)" };
  if (/contacted|contactado/.test(key)) return { color: "var(--blue)", bg: "var(--blue-soft)" };
  if (/contact|pending|today|scheduled/.test(key)) return { color: "var(--gold-600)", bg: "var(--gold-soft)" };
  return { color: "var(--muted)", bg: "var(--surface-3)" };
}

function AgendaTag({ children, status, demo }) {
  const tone = agendaTone(status || children);
  return (
    <span className="agenda-tag" style={{ color: tone.color, background: tone.bg }}>
      {children}{demo ? " · demo" : ""}
    </span>
  );
}

function agendaNormalizeListResponse(response) {
  if (Array.isArray(response)) return { items: response.map(agendaNormalizeItem), total: response.length, counts: null };
  const data = response && typeof response === "object" ? response : {};
  const items = Array.isArray(data.items) ? data.items.map(agendaNormalizeItem) : [];
  return { items, total: agendaFinite(data.total) == null ? items.length : Number(data.total), counts: data.counts || null };
}

function agendaDemoItems(anchor, owner) {
  const today = /^\d{4}-\d{2}-\d{2}$/.test(String(anchor || "")) ? anchor : agendaLimaToday();
  const rows = [
    { id: "demo-alicorp", shift: 0, dueTime: "", clientName: "Alicorp S.A.A.", cu: "20100055237", title: "Operación prometida", tag: "Contactar", volumeUSD: 10000000, operationProbability: .85 },
    { id: "demo-backus", shift: 0, dueTime: "10:15", clientName: "Backus y Johnston S.A.A.", cu: "20100113610", title: "Seguimiento propuesta", tag: "Contactar", volumeUSD: 4200000, operationProbability: .72 },
    { id: "demo-gloria", shift: 0, dueTime: "15:30", clientName: "Gloria S.A.", cu: "20100190797", title: "Revisión de spread", tag: "Contactar", volumeUSD: 2750000, operationProbability: .68 },
    { id: "demo-ferreycorp", shift: -1, dueTime: "14:00", clientName: "Ferreycorp S.A.A.", cu: "20100027292", title: "Confirmar ejecución", tag: "Vencido", volumeUSD: 1800000, operationProbability: .61 },
    { id: "demo-textil", shift: -2, dueTime: "08:30", clientName: "Textil del Valle S.A.", cu: "20100064571", title: "Rollover de cobertura", tag: "Vencido", volumeUSD: 900000, operationProbability: .56 },
    { id: "demo-interbank", shift: 1, dueTime: "11:00", clientName: "Interbank", cu: "20100053455", title: "Ajuste de condiciones", tag: "Operación acordada", volumeUSD: 6500000, operationProbability: .81 },
    { id: "demo-antamina", shift: 2, dueTime: "16:30", clientName: "Minera Antamina S.A.", cu: "20330262428", title: "Renovación cobertura", tag: "Contactado", volumeUSD: 8200000, operationProbability: .74 },
    { id: "demo-romero", shift: 3, dueTime: "17:30", clientName: "Grupo Romero S.A.", cu: "20100023761", title: "Seguimiento post-cierre", tag: "Contactado", volumeUSD: 3200000, operationProbability: .63 },
  ];
  return rows.map((row, index) => ({
    ...row,
    ownerId: owner.id,
    dueDate: agendaIsoShift(today, row.shift),
    allDay: !row.dueTime,
    type: row.id === "demo-alicorp" ? "promised_operation" : "follow_up",
    status: row.shift < 0 ? "overdue" : "scheduled",
    channel: "Llamada",
    product: "Spot",
    direction: "Venta",
    currency: "USD/PEN",
    proposedSpread: 8.5 + index * .2,
    isDemo: true,
  }));
}

function agendaDemoDetail(item, owner) {
  if (!item) return null;
  const demoPricing = item.id === "demo-alicorp" ? {
    conservative: 8.2, recommended: 8.8, aggressive: 9.7,
    recommendedProbability: .78, confidence: .84,
    benchmark: 9.2, benchmarkSource: "histórico del cliente", acceptanceSource: "modelo de aceptación",
  } : null;
  return {
    ...item,
    pricingSnapshot: demoPricing,
    spreadSnapshot: { historical: { min: 7.8, avg: 9.2, max: 11.4, period: "3M" }, recommended: demoPricing && demoPricing.recommended },
    interactions: [
      { id: "d1", outcome: "contact", occurredAt: item.dueDate + "T09:00:00", actorName: owner.name, notes: "Compromiso agendado.", isDemo: true },
      { id: "d2", outcome: "contacted", occurredAt: agendaIsoShift(item.dueDate, -3) + "T16:12:00", actorName: owner.name, contactName: "Carlos Salazar", notes: "Interés confirmado. Revisar spread.", isDemo: true },
      { id: "d3", outcome: "no_answer", occurredAt: agendaIsoShift(item.dueDate, -4) + "T11:05:00", actorName: owner.name, contactName: "Carlos Salazar", notes: "Llamada sin respuesta.", isDemo: true },
      { id: "d4", outcome: "rescheduled", occurredAt: agendaIsoShift(item.dueDate, -5) + "T09:40:00", actorName: "María López", notes: "Se reprogramó para la fecha acordada.", isDemo: true },
      { id: "d5", outcome: "promise_confirmed", occurredAt: agendaIsoShift(item.dueDate, -7) + "T15:22:00", actorName: "María López", notes: "Cliente confirmó operación para esta semana.", isDemo: true },
    ],
    contacts: [
      { id: "dc1", scope: "client", name: "Carlos Salazar", role: "Tesorero", email: "carlos.salazar@alicorp.com", isDemo: true },
      { id: "dc2", scope: "client", name: "Analía Torres", role: "Analista", email: "analia.torres@alicorp.com", isDemo: true },
      { id: "db1", scope: "bank", name: "María López", role: "Deal Executive", email: "maria.lopez@bank.com", isDemo: true },
      { id: "db2", scope: "bank", name: owner.name, role: "Trader FX", email: (window.KYO.user && window.KYO.user.email) || "trader@bank.com", isDemo: true },
    ],
  };
}

function agendaOutcomeLabel(outcome) {
  const match = AGENDA_OUTCOMES.find(row => row.id === outcome);
  if (match) return match.label;
  if (outcome === "contact") return "Contactar";
  return agendaText(outcome, "Actualización").replace(/_/g, " ");
}

function agendaExtractHistorical(item, client) {
  const intelligence = item && item.intelligenceSnapshot || {};
  const snapshot = item && (item.spreadSnapshot || item.statsSnapshot || intelligence || {});
  const historical = snapshot.historical || snapshot.historical3m || {};
  const snapshotActivity = intelligence.activity || snapshot.activity || {};
  const activity = client && client.activity || {};
  return {
    min: agendaFirstFinite(historical.min3m, historical.min, historical.minimum, snapshotActivity.spreadMin3m && snapshotActivity.spreadMin3m.bps, snapshotActivity.spreadMin && snapshotActivity.spreadMin.bps, activity.spreadMin3m && activity.spreadMin3m.bps, activity.spreadMin && activity.spreadMin.bps),
    avg: agendaFirstFinite(historical.avg3m, historical.avg, historical.average, snapshotActivity.spreadAvg3m && snapshotActivity.spreadAvg3m.bps, snapshotActivity.spreadAvg && snapshotActivity.spreadAvg.bps, activity.spreadAvg3m && activity.spreadAvg3m.bps, activity.spreadAvg && activity.spreadAvg.bps, client && client.stats && client.stats.medianAccepted),
    max: agendaFirstFinite(historical.max3m, historical.max, historical.maximum, snapshotActivity.spreadMax3m && snapshotActivity.spreadMax3m.bps, snapshotActivity.spreadMax && snapshotActivity.spreadMax.bps, activity.spreadMax3m && activity.spreadMax3m.bps, activity.spreadMax && activity.spreadMax.bps),
    period: historical.period || "3M",
  };
}

function AgendaListPanel({ items, activeId, onSelect, search, onSearch, showCompleted, onToggleCompleted, loading }) {
  const today = agendaLimaToday();
  const visible = items.filter(item => {
    if (!showCompleted && /complete|done|cancel/i.test(String(item.status || ""))) return false;
    const needle = search.trim().toLowerCase();
    if (!needle) return true;
    return [item.clientName, item.title, item.cu, item.tag].some(value => String(value || "").toLowerCase().includes(needle));
  });
  const groups = [
    { id: "overdue", title: "Vencidos", rows: visible.filter(item => item.dueDate < today && !/complete|done|cancel/i.test(String(item.status || ""))) },
    { id: "today", title: "Hoy", rows: visible.filter(item => item.dueDate === today && !/complete|done|cancel/i.test(String(item.status || ""))) },
    { id: "upcoming", title: "Próximos", rows: visible.filter(item => item.dueDate > today && !/complete|done|cancel/i.test(String(item.status || ""))) },
    { id: "completed", title: "Completados", rows: showCompleted ? visible.filter(item => /complete|done|cancel/i.test(String(item.status || ""))) : [] },
  ];

  return (
    <aside className="agenda-list-panel" aria-label="Cola de compromisos">
      <div className="agenda-list-tools">
        <label className="agenda-search">
          <Icon name="search" size={16} />
          <input value={search} onChange={event => onSearch(event.target.value)} placeholder="Buscar cliente" aria-label="Buscar cliente" />
        </label>
        <button className="agenda-square-btn" title="Filtrar agenda" aria-label="Filtrar agenda"><Icon name="filter" size={16} /></button>
        <button className="agenda-square-btn" title="Opciones de agenda" aria-label="Opciones de agenda"><Icon name="sliders" size={16} /></button>
      </div>
      {loading ? (
        <div className="agenda-list-state"><Icon name="refresh" className="spin" />Cargando agenda…</div>
      ) : visible.length === 0 ? (
        <div className="agenda-list-state"><Icon name="calendar" />No hay compromisos para mostrar.</div>
      ) : groups.map(group => group.rows.length > 0 && (
        <section className={"agenda-queue-group agenda-group-" + group.id} key={group.id}>
          <div className="agenda-group-title">{group.title}<span>{group.rows.length}</span></div>
          {group.rows.map(item => (
            <button
              type="button"
              className={"agenda-queue-row" + (String(item.id) === String(activeId) ? " active" : "")}
              key={item.id}
              onClick={() => onSelect(item)}
              aria-pressed={String(item.id) === String(activeId)}
            >
              <span className="agenda-row-time">{item.allDay || !item.dueTime ? "Todo el día" : item.dueTime}</span>
              <span className="agenda-row-copy">
                <strong>{agendaText(item.clientName, "Sin cliente")}</strong>
                <small>{agendaText(item.title, "Compromiso")}</small>
              </span>
              <AgendaTag status={item.tag || item.status} demo={item.isDemo}>{agendaText(item.tag, "Contactar")}</AgendaTag>
            </button>
          ))}
        </section>
      ))}
      <button className="agenda-completed-link" type="button" onClick={onToggleCompleted}>
        {showCompleted ? "Ocultar completados" : "Mostrar completados"}<Icon name="chevronD" size={14} />
      </button>
    </aside>
  );
}

function AgendaStatStrip({ item, pricing, client }) {
  const historical = agendaExtractHistorical(item, client);
  const operationProbability = agendaFirstFinite(item && item.operationProbability, item && item.probabilityOperation, item && item.probability);
  const volume = agendaFirstFinite(item && item.volumeUSD, item && item.expectedVolumeUSD, client && client.stats && client.stats.avgTicketUSD);
  const conservative = agendaResult(pricing, "conservative");
  const recommended = agendaResult(pricing, "recommended");
  const aggressive = agendaResult(pricing, "aggressive");
  const acceptance = agendaResult(pricing, "recommendedProbability");
  const reactivation = agendaResult(pricing, "pricingMode") === "reactivacion" || !!(client && client.activity && client.activity.risk);
  return (
    <div className="agenda-stats" aria-label="Estadísticas del cliente y cotización">
      <div><small>Probabilidad de operación</small><strong className="agenda-positive">{agendaPct(operationProbability)}</strong><span>{operationProbability == null ? "Sin estimación" : operationProbability >= .66 ? "Alta" : "Media"}</span></div>
      <div><small>Volumen esperado</small><strong>{agendaMoney(volume)}</strong><span>{agendaText(item && item.product)}</span></div>
      <div className="agenda-stat-pricing"><small>Cotizador P / R / T</small><strong>{[conservative, recommended, aggressive].map((value, index) => <React.Fragment key={index}>{index > 0 ? <em> / </em> : null}<b className={index === 2 ? "agenda-alert" : ""}>{value == null ? "—" : Math.round(Number(value))}</b></React.Fragment>)}</strong><span>bps · Piso / Recomendado / Techo</span></div>
      <div><small>Probabilidad de aceptación</small><strong className="agenda-positive">{agendaPct(acceptance)}</strong><span>{acceptance == null ? "Sin estimación" : acceptance >= .66 ? "Alta" : "Media"}</span></div>
      <div><small>Spread histórico ({historical.period})</small><strong>{agendaBps(historical.avg)}</strong><span>{historical.min == null && historical.max == null ? "Sin datos" : agendaBps(historical.min) + " – " + agendaBps(historical.max)}</span></div>
      <div className={reactivation ? "agenda-stat-reactivation" : ""}><small>Spread recomendado</small><strong className="agenda-positive">{agendaBpsEntero(recommended)}</strong><span>{reactivation ? "Reactivación · piso histórico" : agendaResult(pricing, "benchmarkSource") || "Sin fuente disponible"}</span></div>
    </div>
  );
}

function AgendaTimeline({ interactions }) {
  const rows = Array.isArray(interactions) ? interactions : [];
  if (!rows.length) return <div className="agenda-empty-inline">Aún no hay contactos registrados.</div>;
  return (
    <div className="agenda-timeline">
      {rows.map((row, index) => {
        const tone = agendaTone(row.outcome || row.status);
        const occurred = agendaLimaDateTimeParts(row.occurredAt || row.createdAt || "");
        const date = occurred.date;
        const time = occurred.time;
        return (
          <div className="agenda-timeline-row" key={row.id || index}>
            <div className="agenda-timeline-icon" style={{ color: tone.color, background: tone.bg }}><Icon name={row.outcome === "promise_confirmed" ? "check" : row.outcome === "contact" ? "calendar" : "history"} size={15} /></div>
            <div className="agenda-timeline-date">{date === agendaLimaToday() ? "Hoy" : agendaDateLabel(date, false)}{time ? " · " + time : ""}</div>
            <AgendaTag status={row.outcome || row.status} demo={row.isDemo}>{agendaOutcomeLabel(row.outcome || row.status)}</AgendaTag>
            <div className="agenda-timeline-person">{agendaText(row.contactName || row.actorName, "Sin contacto")}</div>
            <div className="agenda-timeline-notes">{agendaText(row.notes || row.detail, "Sin notas")}</div>
          </div>
        );
      })}
    </div>
  );
}

function AgendaContactCard({ title, contacts, onManage }) {
  return (
    <section className="agenda-contacts-card">
      <div className="agenda-section-heading"><strong>{title}</strong><button type="button" onClick={onManage}>Gestionar</button></div>
      {contacts.length ? contacts.map(contact => (
        <div className="agenda-contact" key={contact.id || contact.email || contact.name}>
          <div>
            <strong>{agendaText(contact.name, "Sin nombre")}{contact.role ? " (" + contact.role + ")" : ""}</strong>
            <span>{agendaText(contact.email, "Sin correo guardado")}</span>
            <span className="agenda-contact-phone">{contact.phone ? contact.phone : "Sin número guardado"}</span>
          </div>
          <div className="agenda-contact-actions">
            {contact.phone && <a href={agendaTelHref(contact.phone)} aria-label={"Llamar a " + agendaText(contact.name, "contacto")} title="Llamar"><Icon name="phone" size={15} /></a>}
            {contact.email && <a href={"mailto:" + contact.email} aria-label={"Enviar correo a " + contact.name} title="Enviar correo"><Icon name="send" size={15} /></a>}
          </div>
        </div>
      )) : <div className="agenda-empty-inline">Sin contactos guardados.</div>}
    </section>
  );
}

function AgendaModal({ title, children, onClose, wide = false }) {
  const closeRef = useRefAgenda(null);
  useEffectAgenda(() => {
    closeRef.current && closeRef.current.focus();
    const escape = event => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [onClose]);
  return (
    <div className="agenda-modal-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
      <section className={"agenda-modal" + (wide ? " wide" : "")} role="dialog" aria-modal="true" aria-label={title}>
        <header><div><span className="eyebrow">Agenda comercial</span><h2>{title}</h2></div><button type="button" ref={closeRef} onClick={onClose} aria-label="Cerrar"><Icon name="x" size={18} /></button></header>
        {children}
      </section>
    </div>
  );
}

function AgendaDeleteDialog({ item, owner, onClose, onDeleted }) {
  const recurring = !!(item && item.recurrence && item.seriesId);
  const [scope, setScope] = useStateAgenda("occurrence");
  const [busy, setBusy] = useStateAgenda(false);
  const [error, setError] = useStateAgenda("");
  const remove = async event => {
    event.preventDefault();
    const helper = window.KYO && window.KYO.cancelAgendaItem;
    if (!item || item.isDemo || typeof helper !== "function") {
      setError(item && item.isDemo ? "El compromiso demo es solo visual." : "La eliminación de compromisos aún no está disponible.");
      return;
    }
    setBusy(true); setError("");
    try {
      await helper(item.id, { ownerId: owner.id, scope: recurring ? scope : "occurrence" });
      await onDeleted(recurring ? scope : "occurrence");
    } catch (reason) { setError(reason && reason.message || "No se pudo eliminar el compromiso."); }
    finally { setBusy(false); }
  };
  return (
    <AgendaModal title="Eliminar compromiso" onClose={busy ? () => {} : onClose}>
      <form className="agenda-modal-body agenda-form agenda-delete-dialog" onSubmit={remove}>
        <div className="agenda-delete-summary"><span><Icon name="trash" size={19} /></span><div><strong>{agendaText(item && item.title, "Compromiso")}</strong><small>{agendaText(item && item.clientName, "Cliente sin nombre")} · {agendaDateLabel(item && item.dueDate)}</small></div></div>
        <p>Se quitará de la agenda activa y quedará conservado como cancelado para mantener la trazabilidad.</p>
        {recurring && <fieldset className="agenda-scope-picker"><legend>¿Qué deseas eliminar?</legend><label className={scope === "occurrence" ? "active" : ""}><input type="radio" name="delete-scope" value="occurrence" checked={scope === "occurrence"} onChange={() => setScope("occurrence")} /><span><strong>Solo esta ocurrencia</strong><small>Las demás fechas de la repetición se mantienen.</small></span></label><label className={scope === "series" ? "active" : ""}><input type="radio" name="delete-scope" value="series" checked={scope === "series"} onChange={() => setScope("series")} /><span><strong>Toda la serie</strong><small>Se cancelan todas las ocurrencias pendientes.</small></span></label></fieldset>}
        {error && <div className="agenda-error">{error}</div>}
        <div className="agenda-modal-actions"><button type="button" onClick={onClose} disabled={busy}>Conservar</button><button type="submit" className="agenda-danger-btn" disabled={busy}><Icon name="trash" size={15} />{busy ? "Eliminando…" : scope === "series" && recurring ? "Eliminar serie" : "Eliminar compromiso"}</button></div>
      </form>
    </AgendaModal>
  );
}

function AgendaContactManager({ contacts, cu, owner, onClose, onChanged }) {
  const [form, setForm] = useStateAgenda({ scope: cu ? "client" : "bank", name: "", role: "", email: "", phone: "", team: "" });
  const [busy, setBusy] = useStateAgenda(false);
  const [error, setError] = useStateAgenda("");
  const save = async () => {
    const helper = window.KYO && window.KYO.saveAgendaContact;
    if (typeof helper !== "function") { setError("La gestión de contactos aún no está disponible."); return; }
    if (form.scope === "client" && !cu) { setError("Selecciona un cliente antes de guardar un contacto del cliente."); return; }
    setBusy(true); setError("");
    try {
      await helper({ ...form, ownerId: owner.id, cu: form.scope === "bank" ? null : (cu || null) });
      setForm({ scope: cu ? "client" : "bank", name: "", role: "", email: "", phone: "", team: "" });
      await onChanged();
    } catch (reason) {
      setError(reason && reason.message || "No se pudo guardar el contacto.");
    } finally { setBusy(false); }
  };
  const remove = async contact => {
    const helper = window.KYO && window.KYO.deleteAgendaContact;
    if (typeof helper !== "function" || contact.isDemo) { setError(contact.isDemo ? "Los contactos demo no se pueden eliminar." : "La gestión de contactos aún no está disponible."); return; }
    setBusy(true); setError("");
    try { await helper(contact.id, { ownerId: owner.id }); await onChanged(); }
    catch (reason) { setError(reason && reason.message || "No se pudo eliminar el contacto."); }
    finally { setBusy(false); }
  };
  return (
    <AgendaModal title="Gestionar contactos" onClose={onClose} wide>
      <div className="agenda-modal-body agenda-contact-manager">
        <div className="agenda-contact-form">
          <label>Tipo<select value={form.scope} onChange={event => setForm({ ...form, scope: event.target.value })}><option value="client" disabled={!cu}>Contacto del cliente</option><option value="bank">Persona del banco</option></select></label>
          <label>Nombre<input value={form.name} onChange={event => setForm({ ...form, name: event.target.value })} placeholder="Opcional" /></label>
          <label>Cargo<input value={form.role} onChange={event => setForm({ ...form, role: event.target.value })} placeholder="Opcional" /></label>
          <label>Correo<input type="email" value={form.email} onChange={event => setForm({ ...form, email: event.target.value })} placeholder="Opcional" /></label>
          <label>Número<input type="tel" value={form.phone} onChange={event => setForm({ ...form, phone: event.target.value })} placeholder="Ej. +51 987 654 321" /></label>
          <label>Equipo<input value={form.team} onChange={event => setForm({ ...form, team: event.target.value })} placeholder="Opcional" /></label>
          <button className="agenda-primary" type="button" onClick={save} disabled={busy}><Icon name="plus" size={15} />{busy ? "Guardando…" : "Agregar contacto"}</button>
        </div>
        <p className="agenda-helper">Todos los campos son opcionales. El número queda disponible para llamar desde la agenda y el perfil del cliente.</p>
        {error && <div className="agenda-error">{error}</div>}
        <div className="agenda-managed-list">
          {contacts.map(contact => <div key={contact.id || contact.email || contact.name}><span><strong>{agendaText(contact.name, "Contacto sin nombre")}</strong><small>{contact.scope === "bank" ? "Banco" : "Cliente"} · {agendaText(contact.phone || contact.email || contact.team, "Sin datos")}</small></span><button type="button" onClick={() => remove(contact)} disabled={busy}><Icon name="trash" size={15} /></button></div>)}
        </div>
      </div>
    </AgendaModal>
  );
}

function AgendaInteractionComposer({ item, contacts, owner, onClose, onSaved }) {
  const [form, setForm] = useStateAgenda({ outcome: "contacted", channel: item.channel || "Llamada", contactId: "", notes: "", occurredAt: agendaLimaNowInput(), scheduledDate: item.dueDate || agendaLimaToday(), scheduledTime: item.dueTime || "" });
  const [busy, setBusy] = useStateAgenda(false);
  const [error, setError] = useStateAgenda("");
  const submit = async event => {
    event.preventDefault();
    const helper = window.KYO && window.KYO.addAgendaInteraction;
    if (typeof helper !== "function" || item.isDemo) { setError(item.isDemo ? "El registro demo es solo visual. Conecta una fuente para guardar." : "El registro de contactos aún no está disponible."); return; }
    setBusy(true); setError("");
    try {
      const selectedContact = contacts.find(contact => String(contact.id) === String(form.contactId));
      await helper(item.id, { ...form, ownerId: owner.id, actorName: owner.name, contactName: selectedContact && selectedContact.name || null });
      await onSaved();
    } catch (reason) { setError(reason && reason.message || "No se pudo registrar el contacto."); }
    finally { setBusy(false); }
  };
  return (
    <AgendaModal title="Registrar contacto" onClose={onClose}>
      <form className="agenda-modal-body agenda-form" onSubmit={submit}>
        <label>Resultado<select value={form.outcome} onChange={event => setForm({ ...form, outcome: event.target.value })}>{AGENDA_OUTCOMES.map(row => <option key={row.id} value={row.id}>{row.label}</option>)}</select></label>
        <div className="agenda-form-row"><label>Fecha y hora<input type="datetime-local" value={form.occurredAt} onChange={event => setForm({ ...form, occurredAt: event.target.value })} /></label><label>Canal<select value={form.channel} onChange={event => setForm({ ...form, channel: event.target.value })}>{AGENDA_CHANNELS.map(value => <option key={value}>{value}</option>)}</select></label></div>
        {form.outcome === "rescheduled" && <div className="agenda-form-row"><label>Nueva fecha<input type="date" required value={form.scheduledDate} onChange={event => setForm({ ...form, scheduledDate: event.target.value })} /></label><label>Nueva hora opcional<input type="time" value={form.scheduledTime} onChange={event => setForm({ ...form, scheduledTime: event.target.value })} /></label></div>}
        <label>Contacto<select value={form.contactId} onChange={event => setForm({ ...form, contactId: event.target.value })}><option value="">Sin contacto asociado</option>{contacts.map(contact => <option key={contact.id} value={contact.id}>{agendaText(contact.name, "Contacto")}</option>)}</select></label>
        <label>Notas<textarea rows="4" value={form.notes} onChange={event => setForm({ ...form, notes: event.target.value })} placeholder="Qué conversaron y cuál es el siguiente paso" /></label>
        {error && <div className="agenda-error">{error}</div>}
        <div className="agenda-modal-actions"><button type="button" onClick={onClose}>Cancelar</button><button className="agenda-primary" type="submit" disabled={busy}>{busy ? "Guardando…" : "Guardar contacto"}</button></div>
      </form>
    </AgendaModal>
  );
}

function AgendaComposer({ item, viewParams, contacts, owner, pricing, onClose, onSaved, onManageContacts, onClientChange }) {
  const clients = agendaClients();
  const defaultCu = (item && item.cu) || viewParams.cu || "";
  const defaultClient = agendaFindClient(defaultCu);
  const clientDefaults = agendaClientDefaults(defaultClient, (item && item.direction) || viewParams.direction);
  const defaultWeekday = (new Date(((item && item.dueDate) || viewParams.date || agendaLimaToday()) + "T12:00:00").getDay() + 6) % 7;
  const recurrence = item && item.recurrence || {};
  const [form, setForm] = useStateAgenda({
    cu: defaultCu,
    clientName: (item && item.clientName) || (defaultClient && defaultClient.name) || "",
    title: (item && item.title) || "Contactar cliente",
    type: (item && item.type) || "promised_operation",
    dueDate: (item && item.dueDate) || viewParams.date || agendaLimaToday(),
    dueTime: (item && item.dueTime) || "",
    channel: (item && item.channel) || "Llamada",
    product: (item && item.product) || viewParams.product || clientDefaults.product,
    direction: agendaDirection((item && item.direction) || viewParams.direction || clientDefaults.direction),
    currency: (item && item.currency) || viewParams.currency || clientDefaults.currency,
    volumeUSD: (item && item.volumeUSD) || viewParams.volumeUSD || clientDefaults.volumeUSD || "",
    proposedSpread: (item && item.proposedSpread) || viewParams.spread || clientDefaults.proposedSpread || "",
    operationProbability: agendaFirstFinite(item && item.operationProbability, viewParams.operationProbability, clientDefaults.operationProbability),
    source: (item && item.source) || viewParams.source || "agenda",
    notes: (item && item.notes) || "",
    participantIds: (item && Array.isArray(item.participants) ? item.participants.map(participant => participant.contactId ? "contact:" + String(participant.contactId) : "snapshot:" + String(participant.id)) : []),
    recurrenceFrequency: recurrence.frequency || "none",
    recurrenceInterval: recurrence.interval || 1,
    recurrenceWeekdays: Array.isArray(recurrence.weekdays) && recurrence.weekdays.length ? recurrence.weekdays : [defaultWeekday],
    recurrenceEnd: recurrence.end || "never",
    recurrenceUntil: recurrence.until || "",
  });
  const [busy, setBusy] = useStateAgenda(false);
  const [error, setError] = useStateAgenda("");
  const [editScope, setEditScope] = useStateAgenda("occurrence");
  const [livePricing, setLivePricing] = useStateAgenda(pricing || null);
  const [pricingBusy, setPricingBusy] = useStateAgenda(false);
  const initialPricingSignatureRef = useRefAgenda(agendaOfferSignature({ cu: defaultCu, product: (item && item.product) || viewParams.product || "Spot", direction: (item && item.direction) || viewParams.direction || "Compra", volumeUSD: (item && item.volumeUSD) || viewParams.volumeUSD || "", proposedSpread: (item && item.proposedSpread) || viewParams.spread || "" }));
  const availableContacts = contacts.filter(contact => String(contact.scope || "client") === "bank" || contact.isDemo || (form.cu && String(contact.cu || "") === String(form.cu)));
  const originalParticipants = item && Array.isArray(item.participants) ? item.participants : [];
  const unresolvedParticipants = originalParticipants.filter(participant => !participant.contactId || !availableContacts.some(contact => String(contact.id) === String(participant.contactId)));
  const participantOptions = [
    ...availableContacts.map(contact => ({ ...contact, optionKey: "contact:" + String(contact.id), snapshotOnly: false })),
    ...unresolvedParticipants.map(participant => ({ ...participant, optionKey: "snapshot:" + String(participant.id), snapshotOnly: true })),
  ];

  useEffectAgenda(() => {
    if (!form.cu || !form.dueDate || !window.KYO || typeof window.KYO.loadClientCalendar !== "function") return () => {};
    let cancelled = false;
    window.KYO.loadClientCalendar(String(form.cu), "month", form.dueDate)
      .then(data => {
        if (cancelled || !data || !data.days) return;
        const rows = data.days[form.dueDate] || [];
        const row = rows.find(value => agendaCuKey(value.cu) === agendaCuKey(form.cu)) || rows[0];
        const probability = row && agendaFirstFinite(row.operationProbability, row.probability, row.prob_ensemble, row.probEnsemble);
        if (probability != null) setForm(previous => ({ ...previous, operationProbability: probability }));
      }).catch(() => {});
    return () => { cancelled = true; };
  }, [form.cu, form.dueDate]);

  useEffectAgenda(() => {
    const currentSignature = agendaOfferSignature(form);
    if (pricing && currentSignature === initialPricingSignatureRef.current) { setLivePricing(pricing); setPricingBusy(false); return () => {}; }
    const volume = agendaFinite(form.volumeUSD);
    const spread = agendaFinite(form.proposedSpread);
    const helper = window.KYO && window.KYO.simulatePricingBatch;
    if (!form.cu || !form.product || volume == null || volume <= 0 || spread == null || spread <= 0 || typeof helper !== "function") {
      setLivePricing(null); setPricingBusy(false); return () => {};
    }
    let cancelled = false;
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    setPricingBusy(true);
    helper([{ id: "agenda-composer", cu: String(form.cu), proposedSpread: spread, volumeUSD: volume, product: form.product, tipo: form.direction || "Compra" }], controller ? { signal: controller.signal } : {})
      .then(results => { if (!cancelled) setLivePricing(Array.isArray(results) ? results[0] || null : null); })
      .catch(reason => { if (!cancelled && (!reason || reason.name !== "AbortError")) setLivePricing(null); })
      .finally(() => { if (!cancelled) setPricingBusy(false); });
    return () => { cancelled = true; controller && controller.abort(); };
  }, [pricing, form.cu, form.product, form.direction, form.volumeUSD, form.proposedSpread]);

  const toggleParticipant = id => setForm(previous => ({ ...previous, participantIds: previous.participantIds.includes(String(id)) ? previous.participantIds.filter(value => value !== String(id)) : [...previous.participantIds, String(id)] }));
  const submit = async (event, exportAfter = false) => {
    event.preventDefault();
    const create = window.KYO && window.KYO.createAgendaItem;
    const update = window.KYO && window.KYO.updateAgendaItem;
    if ((item && !item.isDemo && typeof update !== "function") || ((!item || item.isDemo) && typeof create !== "function")) { setError("La agenda aún no está disponible para guardar."); return; }
    const selectedClient = agendaFindClient(form.cu);
    if (!form.cu || !selectedClient || !String(selectedClient.name || "").trim()) { setError("Selecciona un cliente válido para guardar el compromiso."); return; }
    setBusy(true); setError("");
    const historical = agendaExtractHistorical(item || {}, selectedClient);
    const selectedParticipants = participantOptions.filter(participant => form.participantIds.includes(participant.optionKey));
    const pricingData = livePricing && (livePricing.result || livePricing.pricing || livePricing);
    const emptyPricing = { conservative: null, recommended: null, aggressive: null, recommendedProbability: null, confidence: null, benchmark: null, benchmarkSource: null, acceptanceSource: null };
    const normalizedPricing = pricingData ? { ...pricingData, proposedSpread: agendaFinite(form.proposedSpread) } : { ...emptyPricing, proposedSpread: agendaFinite(form.proposedSpread) };
    const clientActivity = selectedClient.activity || {};
    const activitySnapshot = {
      spreadMin: { bps: agendaFirstFinite(clientActivity.spreadMin && clientActivity.spreadMin.bps) },
      spreadAvg: { bps: agendaFirstFinite(clientActivity.spreadAvg && clientActivity.spreadAvg.bps, selectedClient.stats && selectedClient.stats.medianAccepted) },
      spreadMax: { bps: agendaFirstFinite(clientActivity.spreadMax && clientActivity.spreadMax.bps) },
      spreadMin3m: { bps: agendaFirstFinite(clientActivity.spreadMin3m && clientActivity.spreadMin3m.bps, historical.min) },
      spreadAvg3m: { bps: agendaFirstFinite(clientActivity.spreadAvg3m && clientActivity.spreadAvg3m.bps, historical.avg) },
      spreadMax3m: { bps: agendaFirstFinite(clientActivity.spreadMax3m && clientActivity.spreadMax3m.bps, historical.max) },
    };
    const payload = {
      ownerId: owner.id,
      ownerName: owner.name,
      cu: String(form.cu),
      clientName: String(selectedClient.name),
      title: form.title || "Contactar: " + selectedClient.name,
      kind: form.type,
      scheduledDate: form.dueDate,
      scheduledTime: form.dueTime || null,
      allDay: !form.dueTime,
      status: "pending",
      contactState: "required",
      channel: form.channel || null,
      product: form.product || null,
      direction: agendaDirection(form.direction),
      currency: form.currency || null,
      volumeUSD: agendaFinite(form.volumeUSD),
      notes: form.notes || null,
      location: form.channel === "Teams" ? "Microsoft Teams" : null,
      organizerName: owner.name,
      organizerEmail: (window.KYO.user && window.KYO.user.email) || null,
      participants: selectedParticipants.map(participant => ({ contactId: participant.snapshotOnly ? null : participant.id, scope: participant.scope || "client", name: participant.name, email: participant.email, role: participant.role, team: participant.team })),
      intelligenceSnapshot: {
        operationProbability: agendaFirstFinite(form.operationProbability),
        pricing: normalizedPricing,
        activity: activitySnapshot,
        historicalSpread: historical,
        recommendedSpread: agendaResult(normalizedPricing, "recommended"),
        source: form.source || "agenda",
      },
      recurrence: !item && form.recurrenceFrequency !== "none" ? {
        frequency: form.recurrenceFrequency,
        interval: Number(form.recurrenceInterval || 1),
        weekdays: form.recurrenceFrequency === "weekly" ? form.recurrenceWeekdays : [],
        end: form.recurrenceEnd,
        until: form.recurrenceEnd === "date" ? form.recurrenceUntil : null,
      } : undefined,
      scope: item && item.recurrence ? editScope : undefined,
    };
    try {
      const response = item && !item.isDemo ? await update(item.id, payload) : await create(payload);
      const saved = response && response.item || response;
      if (!saved || !saved.id) throw new Error("La Agenda no devolvió el compromiso guardado.");
      await onSaved(saved, exportAfter);
    } catch (reason) { setError(reason && reason.message || "No se pudo guardar el compromiso."); }
    finally { setBusy(false); }
  };

  return (
    <AgendaModal title={item && !item.isDemo ? "Editar compromiso" : "Agendar compromiso"} onClose={onClose} wide>
      <form className="agenda-modal-body agenda-form" onSubmit={event => submit(event, false)}>
        <div className="agenda-form-row">
          <label>Cliente<select required value={form.cu} onChange={event => { const cu = event.target.value; const client = agendaFindClient(cu); const defaults = agendaClientDefaults(client); setForm({ ...form, cu, clientName: client && client.name || "", participantIds: [], product: defaults.product, direction: defaults.direction, currency: defaults.currency, volumeUSD: defaults.volumeUSD || "", proposedSpread: defaults.proposedSpread || "", operationProbability: defaults.operationProbability }); if (onClientChange) onClientChange(cu); }}><option value="">Selecciona un cliente</option>{clients.map(client => <option key={client.cu} value={client.cu}>{client.name} · {client.cu}</option>)}</select></label>
          <label>Tipo<select value={form.type} onChange={event => setForm({ ...form, type: event.target.value })}>{AGENDA_TYPES.map(row => <option key={row.id} value={row.id}>{row.label}</option>)}</select></label>
        </div>
        <label>Título<input value={form.title} onChange={event => setForm({ ...form, title: event.target.value })} placeholder="Contactar cliente" /></label>
        <div className="agenda-form-row triple"><label>Fecha<input type="date" required value={form.dueDate} onChange={event => setForm({ ...form, dueDate: event.target.value })} /></label><label>Hora opcional<input type="time" value={form.dueTime} onChange={event => setForm({ ...form, dueTime: event.target.value })} /><small>Sin hora = todo el día</small></label><label>Canal<select value={form.channel} onChange={event => setForm({ ...form, channel: event.target.value })}>{AGENDA_CHANNELS.map(value => <option key={value}>{value}</option>)}</select></label></div>
        {!item ? <section className="agenda-recurrence-editor">
          <div className="agenda-form-row triple">
            <label>Repetición<select value={form.recurrenceFrequency} onChange={event => setForm({ ...form, recurrenceFrequency: event.target.value })}>{AGENDA_RECURRENCES.map(row => <option key={row.id} value={row.id}>{row.label}</option>)}</select></label>
            {form.recurrenceFrequency !== "none" && <label>Intervalo<input type="number" min="1" max="365" value={form.recurrenceInterval} onChange={event => setForm({ ...form, recurrenceInterval: event.target.value })} /><small>1 = cada periodo</small></label>}
            {form.recurrenceFrequency !== "none" && <label>Finaliza<select value={form.recurrenceEnd} onChange={event => setForm({ ...form, recurrenceEnd: event.target.value })}><option value="never">Sin fecha límite</option><option value="date">En una fecha</option></select></label>}
          </div>
          {form.recurrenceFrequency === "weekly" && <div className="agenda-weekdays"><span>Días específicos</span>{AGENDA_WEEKDAYS.map((label, day) => <label key={label + day}><input type="checkbox" checked={form.recurrenceWeekdays.includes(day)} onChange={event => setForm({ ...form, recurrenceWeekdays: event.target.checked ? [...new Set([...form.recurrenceWeekdays, day])].sort() : form.recurrenceWeekdays.filter(value => value !== day) })} /><b>{label}</b></label>)}</div>}
          {form.recurrenceFrequency !== "none" && form.recurrenceEnd === "date" && <label>Fecha límite<input type="date" min={form.dueDate} required value={form.recurrenceUntil} onChange={event => setForm({ ...form, recurrenceUntil: event.target.value })} /></label>}
        </section> : item.recurrence && <fieldset className="agenda-scope-picker agenda-edit-scope"><legend>Aplicar los cambios a</legend><label className={editScope === "occurrence" ? "active" : ""}><input type="radio" name="edit-scope" value="occurrence" checked={editScope === "occurrence"} onChange={() => setEditScope("occurrence")} /><span><strong>Solo esta ocurrencia</strong><small>Las demás fechas conservan sus datos actuales.</small></span></label><label className={editScope === "series" ? "active" : ""}><input type="radio" name="edit-scope" value="series" checked={editScope === "series"} onChange={() => setEditScope("series")} /><span><strong>Toda la serie</strong><small>Actualiza las ocurrencias pendientes; si cambias la fecha, desplaza la serie manteniendo su cadencia.</small></span></label></fieldset>}
        <div className="agenda-form-row triple"><label>Producto<input value={form.product} onChange={event => setForm({ ...form, product: event.target.value })} /></label><label>Compra / Venta<select value={agendaDirection(form.direction)} onChange={event => setForm({ ...form, direction: agendaDirection(event.target.value) })}><option value="Compra">Compra</option><option value="Venta">Venta</option></select></label><label>Moneda<input value={form.currency} onChange={event => setForm({ ...form, currency: event.target.value })} /></label></div>
        <div className="agenda-form-row"><label>Volumen USD<input type="number" min="0" value={form.volumeUSD} onChange={event => setForm({ ...form, volumeUSD: event.target.value })} placeholder="Opcional" /></label><label>Spread propuesto (bps)<input type="number" min="0" step="0.1" value={form.proposedSpread} onChange={event => setForm({ ...form, proposedSpread: event.target.value })} placeholder="Opcional" /></label></div>
        <div className="agenda-pricing-preview"><Icon name={pricingBusy ? "refresh" : "sliders"} className={pricingBusy ? "spin" : ""} size={15} /><span>{pricingBusy ? "Consultando el Cotizador…" : livePricing ? "Cotizador P / R / T: " + ["conservative", "recommended", "aggressive"].map(key => agendaBpsEntero(agendaResult(livePricing, key))).join(" / ") : "Completa cliente, producto, volumen y spread para guardar el resultado exacto del Cotizador."}</span></div>
        <label>Notas<textarea rows="3" value={form.notes} onChange={event => setForm({ ...form, notes: event.target.value })} placeholder="Contexto del compromiso" /></label>
        <div className="agenda-participants-heading"><div><strong>Participantes</strong><small>Opcionales; no bloquean el guardado.</small></div><button type="button" onClick={() => onManageContacts(form.cu)}><Icon name="plus" size={14} />Agregar o gestionar</button></div>
        <div className="agenda-participant-picker">{participantOptions.length ? participantOptions.map(participant => <label key={participant.optionKey}><input type="checkbox" checked={form.participantIds.includes(participant.optionKey)} onChange={() => toggleParticipant(participant.optionKey)} /><span><strong>{agendaText(participant.name, "Contacto guardado")}</strong><small>{participant.scope === "bank" ? "Banco" : "Cliente"}{participant.email ? " · " + participant.email : ""}{participant.snapshotOnly ? " · snapshot del evento" : ""}</small></span></label>) : <div className="agenda-empty-inline">No hay contactos guardados; puedes guardar sin participantes.</div>}</div>
        <div className="agenda-ics-note"><Icon name="download" size={15} /><span>Se descargará un archivo .ics con cliente, operación, spread histórico y spread recomendado para revisarlo e importarlo en Outlook o Teams.</span></div>
        {error && <div className="agenda-error">{error}</div>}
        <div className="agenda-modal-actions"><button type="button" onClick={onClose}>Cancelar</button><button type="submit" disabled={busy || pricingBusy}>{busy ? "Guardando…" : pricingBusy ? "Calculando…" : "Solo guardar"}</button><button type="button" className="agenda-primary" disabled={busy || pricingBusy} onClick={event => submit(event, true)}><Icon name="calendar" size={15} />{busy ? "Guardando…" : pricingBusy ? "Calculando Cotizador…" : "Guardar y abrir Outlook/Teams"}</button></div>
      </form>
    </AgendaModal>
  );
}

/* Número del cliente (no de una persona): vive en los overrides por CU, así que
   se ve igual en la Agenda y en el perfil. Editable acá para no obligar a salir
   de la agenda cuando el trader necesita marcar. */
function AgendaClientPhone({ cu, client }) {
  const stored = (client && client.phone) || "";
  const [phone, setPhone] = useStateAgenda(stored);
  const [draft, setDraft] = useStateAgenda(stored);
  const [editing, setEditing] = useStateAgenda(false);
  const [busy, setBusy] = useStateAgenda(false);
  const [error, setError] = useStateAgenda("");

  useEffectAgenda(() => { setPhone(stored); setDraft(stored); setEditing(false); setError(""); }, [cu, stored]);

  const save = async () => {
    const value = String(draft || "").trim();
    if (!value) { setError("Escribe un número para guardarlo."); return; }
    setBusy(true); setError("");
    try {
      const data = await fetch("/api/clients/override", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cu: String(cu), phone: value }),
      }).then(response => response.json());
      if (data && data.detail) throw new Error(data.detail);
      if (data && data.ok === false) throw new Error(data.error || "No se pudo guardar el número.");
      const saved = (data && data.override && data.override.phone) || value;
      // Reflejar en el roster en memoria: el perfil y el Cotizador leen de ahí.
      if (client) client.phone = saved;
      setPhone(saved); setDraft(saved); setEditing(false);
    } catch (reason) { setError(reason && reason.message || "No se pudo guardar el número."); }
    finally { setBusy(false); }
  };

  if (!cu) return null;
  return (
    <div className="agenda-client-phone">
      {editing ? (
        <>
          <input type="tel" autoFocus value={draft} placeholder="Ej. +51 987 654 321"
            onChange={event => setDraft(event.target.value)}
            onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); save(); } }} />
          <button type="button" className="agenda-primary" onClick={save} disabled={busy}>{busy ? "Guardando…" : "Guardar"}</button>
          <button type="button" onClick={() => { setDraft(phone); setEditing(false); setError(""); }}>Cancelar</button>
        </>
      ) : phone ? (
        <>
          <a href={agendaTelHref(phone)} title="Llamar al cliente"><Icon name="phone" size={14} />{phone}</a>
          <button type="button" onClick={() => setEditing(true)}>Editar</button>
        </>
      ) : (
        <button type="button" onClick={() => setEditing(true)}><Icon name="plus" size={14} />Agregar número</button>
      )}
      {error && <small className="agenda-alert">{error}</small>}
    </div>
  );
}

function AgendaDetail({ item, pricing, pricingLoading, contacts, owner, navigate, onProfile, onInteraction, onEdit, onDelete, onManageContacts, onExport, onStopRecurrence, exporting }) {
  const client = agendaFindClient(item && item.cu);
  const interactions = item && Array.isArray(item.interactions) ? item.interactions : [];
  const allContacts = contacts.length ? contacts : item && Array.isArray(item.contacts) ? item.contacts : [];
  const clientContacts = allContacts.filter(contact => String(contact.scope || contact.audienceType || contact.type || "client").toLowerCase() !== "bank");
  const bankContacts = allContacts.filter(contact => String(contact.scope || contact.audienceType || contact.type || "").toLowerCase() === "bank");
  const reactivation = agendaResult(pricing, "pricingMode") === "reactivacion" || !!(client && client.activity && client.activity.risk);
  const reactivationReason = agendaResult(pricing, "pricingReason") || (client && client.activity && client.activity.riskReason);
  return (
    <article className="agenda-detail">
      <header className="agenda-client-header">
        <div className="agenda-client-heading"><div className="agenda-client-icon"><Icon name="building" size={25} /></div><div><h2>{agendaText(item.clientName || client && client.name, "Compromiso sin cliente")}</h2><p>{item.cu ? "CU " + item.cu : "Sin CU asociado"}</p><AgendaClientPhone cu={item.cu} client={client} /></div></div>
        <div className="agenda-owner"><span>Responsable</span><strong><Icon name="user" size={15} />{owner.name}</strong></div>
        {item.cu && <button className="agenda-secondary-btn" type="button" onClick={onProfile}><Icon name="users" size={16} />Resumen del cliente</button>}
      </header>
      <section className="agenda-next">
        <div className="agenda-next-heading"><div><strong>Próximo compromiso</strong><AgendaTag status={item.tag || item.status} demo={item.isDemo}>{agendaText(item.tag, "Contactar")}</AgendaTag>{item.recurrence && <span className="agenda-recurrence-tag"><Icon name="refresh" size={12} />{agendaRecurrenceLabel(item)}</span>}</div><div className="agenda-next-actions"><button type="button" onClick={onEdit}><Icon name="edit" size={14} />Editar</button><button type="button" className="danger" onClick={onDelete}><Icon name="trash" size={14} />Eliminar</button></div></div>
        <p><Icon name="calendar" size={17} /><span>{item.allDay || !item.dueTime ? "Todo el día" : item.dueTime}<small>{agendaDateLabel(item.dueDate)}</small></span></p>
      </section>
      {reactivation && <div className="agenda-reactivation-note"><span><Icon name="alert" size={17} /></span><div><strong>Pricing de reactivación</strong><small>{agendaText(reactivationReason, "El cliente rompió su patrón de operación; el cotizador puede acercarse al mínimo histórico para recuperar conversión.")}</small></div></div>}
      {pricingLoading ? <div className="agenda-pricing-loading"><Icon name="refresh" className="spin" />Consultando el Cotizador…</div> : <AgendaStatStrip item={item} pricing={pricing} client={client} />}
      <div className="agenda-history-layout">
        <section className="agenda-history"><div className="agenda-section-heading"><strong>Historial de contactos</strong></div><AgendaTimeline interactions={interactions} /></section>
        <aside className="agenda-contact-stack"><AgendaContactCard title="Contactos del cliente" contacts={clientContacts} onManage={onManageContacts} /><AgendaContactCard title="Personas del banco" contacts={bankContacts} onManage={onManageContacts} /></aside>
      </div>
      <div className="agenda-detail-actions">
        <button className="agenda-primary" type="button" onClick={onInteraction}><Icon name="history" size={16} />Registrar contacto</button>
        <button type="button" onClick={() => navigate("simulator", { cu: item.cu || "", product: item.product || "", tipo: item.direction || "", volume: item.volumeUSD || "", spread: item.proposedSpread || "" })}><Icon name="sliders" size={16} />Abrir Cotizador</button>
        {item.recurrence && <button type="button" className="agenda-stop-recurrence" onClick={onStopRecurrence}><Icon name="x" size={16} />Detener repetición</button>}
        <button type="button" onClick={onExport} disabled={exporting}><Icon name="download" size={16} />{exporting ? "Preparando…" : "Abrir en Outlook/Teams"}</button>
      </div>
    </article>
  );
}

function AgendaView({ navigate, viewParams = {} }) {
  const owner = useMemoAgenda(agendaOwnerValue, []);
  const anchor = /^\d{4}-\d{2}-\d{2}$/.test(String(viewParams.date || "")) ? viewParams.date : agendaLimaToday();
  const [items, setItems] = useStateAgenda([]);
  const [counts, setCounts] = useStateAgenda(null);
  const [activeId, setActiveId] = useStateAgenda(viewParams.item || "");
  const [detail, setDetail] = useStateAgenda(null);
  const [contacts, setContacts] = useStateAgenda([]);
  const [pricing, setPricing] = useStateAgenda(null);
  const [loading, setLoading] = useStateAgenda(true);
  const [detailLoading, setDetailLoading] = useStateAgenda(false);
  const [pricingLoading, setPricingLoading] = useStateAgenda(false);
  const [calendarProbability, setCalendarProbability] = useStateAgenda(null);
  const [error, setError] = useStateAgenda("");
  const [success, setSuccess] = useStateAgenda("");
  const [search, setSearch] = useStateAgenda("");
  const [showCompleted, setShowCompleted] = useStateAgenda(false);
  const [composerOpen, setComposerOpen] = useStateAgenda(viewParams.action === "create");
  const [composerItem, setComposerItem] = useStateAgenda(null);
  const [deleteItem, setDeleteItem] = useStateAgenda(null);
  const [interactionOpen, setInteractionOpen] = useStateAgenda(false);
  const [contactManagerOpen, setContactManagerOpen] = useStateAgenda(false);
  const [contactManagerCu, setContactManagerCu] = useStateAgenda(viewParams.cu || "");
  const [exporting, setExporting] = useStateAgenda(false);
  const requestRef = useRefAgenda(0);
  const detailRequestRef = useRefAgenda(0);
  const contactsRequestRef = useRefAgenda(0);
  const demoMode = !!(window.KYO && window.KYO.dataStore && window.KYO.dataStore.mode === "demo");

  const loadList = async (preferredId) => {
    const token = ++requestRef.current;
    setLoading(true); setError("");
    try {
      const helper = window.KYO && window.KYO.loadAgendaItems;
      const countsHelper = window.KYO && window.KYO.loadAgendaCounts;
      const [response, countResponse] = await Promise.all([
        typeof helper === "function" ? helper({ ownerId: owner.id, includeCompleted: showCompleted || !!viewParams.item }) : Promise.resolve({ items: [] }),
        typeof countsHelper === "function" ? countsHelper({ ownerId: owner.id }).catch(() => null) : Promise.resolve(null),
      ]);
      if (token !== requestRef.current) return;
      const normalized = agendaNormalizeListResponse(response);
      const nextItems = normalized.items.length || !demoMode ? normalized.items : agendaDemoItems(anchor, owner);
      setItems(nextItems);
      setCounts(countResponse && countResponse.counts || normalized.counts);
      const desired = preferredId || viewParams.item || activeId;
      const nextActive = nextItems.find(row => String(row.id) === String(desired)) || nextItems[0] || null;
      setActiveId(nextActive ? String(nextActive.id) : "");
      if (!nextActive) setDetail(null);
    } catch (reason) {
      if (token !== requestRef.current) return;
      if (demoMode) {
        const nextItems = agendaDemoItems(anchor, owner);
        setItems(nextItems); setActiveId(nextItems[0].id);
      } else {
        setItems([]); setDetail(null); setError(reason && reason.message || "No se pudo cargar la Agenda.");
      }
    } finally { if (token === requestRef.current) setLoading(false); }
  };

  const loadContacts = async (cu, options = {}) => {
    const token = ++contactsRequestRef.current;
    const helper = window.KYO && window.KYO.loadAgendaContacts;
    if (typeof helper !== "function") { if (token === contactsRequestRef.current) setContacts([]); return []; }
    try {
      const response = await helper({ ownerId: owner.id, cu: cu || "", signal: options.signal });
      const rows = response && Array.isArray(response.contacts) ? response.contacts : Array.isArray(response) ? response : [];
      if (token !== contactsRequestRef.current || (options.signal && options.signal.aborted)) return [];
      setContacts(rows); return rows;
    } catch (reason) {
      if (token === contactsRequestRef.current && (!reason || reason.name !== "AbortError")) setContacts([]);
      return [];
    }
  };

  const loadSelected = async signal => {
    const token = ++detailRequestRef.current;
    const summary = items.find(row => String(row.id) === String(activeId));
    if (!summary) { if (token === detailRequestRef.current) { setDetail(null); setContacts([]); setPricing(null); } return; }
    setDetailLoading(true); setError("");
    let nextDetail = summary;
    try {
      if (summary.isDemo) nextDetail = agendaNormalizeItem(agendaDemoDetail(summary, owner));
      else {
        const helper = window.KYO && window.KYO.loadAgendaItem;
        if (typeof helper === "function") {
          const response = await helper(summary.id, { ownerId: owner.id, signal });
          nextDetail = agendaNormalizeItem(response && response.item || response || summary);
        }
      }
      if (token !== detailRequestRef.current || (signal && signal.aborted)) return;
      setDetail(nextDetail);
      const responseContacts = await loadContacts(nextDetail.cu, { signal });
      if (token === detailRequestRef.current && !(signal && signal.aborted) && !responseContacts.length && Array.isArray(nextDetail.contacts)) setContacts(nextDetail.contacts);
    } catch (reason) {
      if (token === detailRequestRef.current && (!reason || reason.name !== "AbortError")) { setDetail(agendaNormalizeItem(summary)); setError(reason && reason.message || "No se pudo cargar el compromiso."); }
    } finally { if (token === detailRequestRef.current && !(signal && signal.aborted)) setDetailLoading(false); }
  };

  useEffectAgenda(() => { loadList(); return () => { requestRef.current += 1; }; }, [owner.id, anchor, viewParams.cu, showCompleted]);
  useEffectAgenda(() => {
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    loadSelected(controller && controller.signal);
    return () => { detailRequestRef.current += 1; contactsRequestRef.current += 1; controller && controller.abort(); };
  }, [activeId, items]);
  useEffectAgenda(() => {
    if (viewParams.action === "create") { setComposerItem(null); setComposerOpen(true); if (viewParams.cu) loadContacts(viewParams.cu); }
    if (viewParams.item) setActiveId(String(viewParams.item));
  }, [viewParams.action, viewParams.item]);
  useEffectAgenda(() => {
    const reload = () => loadList(activeId);
    window.addEventListener("kyo:agenda-updated", reload);
    return () => window.removeEventListener("kyo:agenda-updated", reload);
  }, [activeId, owner.id, anchor]);

  useEffectAgenda(() => {
    let cancelled = false;
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    const current = detail;
    const existing = current && (current.pricingSnapshot || current.pricing);
    if (existing && agendaPricingHasValues(existing)) { setPricing(existing); setPricingLoading(false); return () => { cancelled = true; controller && controller.abort(); }; }
    const helper = window.KYO && window.KYO.simulatePricingBatch;
    const client = current && agendaFindClient(current.cu);
    const defaults = agendaClientDefaults(client, current && current.direction);
    const volume = current && agendaFirstFinite(current.volumeUSD, current.expectedVolumeUSD, defaults.volumeUSD);
    const spread = current && agendaFirstFinite(current.proposedSpread, current.spread, defaults.proposedSpread);
    const product = current && (current.product || defaults.product);
    if (!current || !current.cu || !product || volume == null || spread == null || typeof helper !== "function") { setPricing(null); setPricingLoading(false); return () => {}; }
    setPricingLoading(true); setPricing(null);
    helper([{ id: "agenda-" + current.id, cu: String(current.cu), proposedSpread: spread, volumeUSD: volume, product, tipo: current.direction || defaults.direction || "Compra" }], controller ? { signal: controller.signal } : {})
      .then(results => { if (!cancelled) setPricing(Array.isArray(results) ? results[0] || null : null); })
      .catch(reason => { if (!cancelled && (!reason || reason.name !== "AbortError")) setPricing(null); })
      .finally(() => { if (!cancelled) setPricingLoading(false); });
    return () => { cancelled = true; controller && controller.abort(); };
  }, [detail && detail.id, detail && detail.updatedAt]);

  useEffectAgenda(() => {
    const current = detail;
    setCalendarProbability(null);
    if (!current || !current.cu || !current.dueDate || !window.KYO || typeof window.KYO.loadClientCalendar !== "function") return () => {};
    let cancelled = false;
    window.KYO.loadClientCalendar(String(current.cu), "month", current.dueDate)
      .then(data => {
        if (cancelled || !data || !data.days) return;
        const rows = data.days[current.dueDate] || [];
        const row = rows.find(value => agendaCuKey(value.cu) === agendaCuKey(current.cu)) || rows[0];
        if (row) setCalendarProbability(agendaFirstFinite(row.operationProbability, row.probability, row.prob_ensemble, row.probEnsemble));
      }).catch(() => {});
    return () => { cancelled = true; };
  }, [detail && detail.id, detail && detail.dueDate]);

  const selectItem = item => {
    setActiveId(String(item.id));
    if (typeof navigate === "function") navigate("agenda", { date: anchor, item: item.id });
  };

  const refreshDetail = async () => {
    await loadList(activeId);
  };

  const downloadIcs = async itemId => {
    const helper = window.KYO && window.KYO.exportAgendaIcs;
    if (typeof helper !== "function") throw new Error("La exportación a Outlook/Teams aún no está disponible.");
    const response = await helper(itemId, { ownerId: owner.id });
    if (response && response.blob && response.downloaded !== true) {
      const url = URL.createObjectURL(response.blob);
      const link = document.createElement("a"); link.href = url; link.download = response.filename || "compromiso.ics"; link.click(); URL.revokeObjectURL(url);
    }
    return response;
  };

  const exportCurrent = async () => {
    if (!detail || detail.isDemo) { setError(detail && detail.isDemo ? "El evento demo no genera archivos. Guarda un compromiso real primero." : "Selecciona un compromiso."); return; }
    setExporting(true); setError("");
    try { const response = await downloadIcs(detail.id); setSuccess("Archivo " + agendaText(response && response.filename, ".ics") + " descargado para revisar e importar en Outlook/Teams."); }
    catch (reason) { setError(reason && reason.message || "No se pudo generar el archivo .ics."); }
    finally { setExporting(false); }
  };

  const stopCurrentRecurrence = async () => {
    if (!detail || !detail.recurrence) return;
    if (typeof window.confirm === "function" && !window.confirm("¿Detener esta repetición? La ocurrencia actual se conserva y las futuras se cancelan.")) return;
    const helper = window.KYO && window.KYO.stopAgendaRecurrence;
    if (typeof helper !== "function") { setError("No se pudo detener la repetición."); return; }
    setError("");
    try {
      await helper(detail.id, { ownerId: owner.id });
      setSuccess("Repetición detenida; se conservó la ocurrencia actual.");
      await loadList(detail.id);
    } catch (reason) { setError(reason && reason.message || "No se pudo detener la repetición."); }
  };

  const composerSaved = async (saved, exportAfter) => {
    setComposerOpen(false);
    setComposerItem(null);
    setSuccess("Compromiso guardado.");
    setActiveId(String(saved.id));
    await loadList(saved.id);
    if (exportAfter) {
      try { const response = await downloadIcs(saved.id); setSuccess("Compromiso guardado y archivo " + agendaText(response && response.filename, ".ics") + " descargado para Outlook/Teams."); }
      catch (reason) { setError("Se guardó el compromiso, pero " + (reason && reason.message || "no se pudo descargar el .ics.")); }
    }
  };

  const itemDeleted = async scope => {
    const deletedId = deleteItem && deleteItem.id;
    setDeleteItem(null);
    setSuccess(scope === "series" ? "Serie eliminada de la agenda activa." : "Compromiso eliminado de la agenda activa.");
    if (String(activeId) === String(deletedId)) setActiveId("");
    await loadList();
  };

  const manageChanged = async () => {
    await loadContacts(contactManagerCu || detail && detail.cu || viewParams.cu || "");
  };

  const upcomingCount = counts && agendaFinite(counts.upcoming);
  const detailDefaults = detail ? agendaClientDefaults(agendaFindClient(detail.cu), detail.direction) : {};
  const displayDetail = detail ? {
    ...detail,
    product: detail.product || detailDefaults.product,
    direction: detail.direction || detailDefaults.direction,
    currency: detail.currency || detailDefaults.currency,
    volumeUSD: agendaFirstFinite(detail.volumeUSD, detail.expectedVolumeUSD, detailDefaults.volumeUSD),
    proposedSpread: agendaFirstFinite(detail.proposedSpread, detail.spread, detailDefaults.proposedSpread),
    operationProbability: agendaFirstFinite(detail.operationProbability, calendarProbability, detailDefaults.operationProbability),
  } : null;
  return (
    <div className="agenda-page">
      <style>{AGENDA_CSS}</style>
      <header className="agenda-page-header">
        <div><div className="agenda-title-row"><h1>Agenda por Cliente</h1></div><p>{agendaDateLabel(anchor)} (America/Lima)</p></div>
        <div className="agenda-page-header-actions"><span className="agenda-owner-chip"><Icon name="clock" size={16} />{owner.name}{upcomingCount != null ? " · " + upcomingCount + " próximos" : ""}</span><button className="agenda-primary" type="button" onClick={() => { setComposerItem(null); setComposerOpen(true); }}><Icon name="plus" size={16} />Agendar compromiso</button></div>
      </header>
      {(error || success) && <div className={error ? "agenda-toast error" : "agenda-toast success"} role="status"><span>{error || success}</span><button type="button" onClick={() => { setError(""); setSuccess(""); }}><Icon name="x" size={14} /></button></div>}
      <div className="agenda-workspace">
        <AgendaListPanel items={items} activeId={activeId} onSelect={selectItem} search={search} onSearch={setSearch} showCompleted={showCompleted} onToggleCompleted={() => setShowCompleted(value => !value)} loading={loading} />
        {detailLoading ? <div className="agenda-detail-state"><Icon name="refresh" className="spin" />Cargando compromiso…</div> : displayDetail ? (
          <AgendaDetail
            item={displayDetail} pricing={pricing} pricingLoading={pricingLoading} contacts={contacts} owner={owner} navigate={navigate}
            onProfile={() => navigate("clients", { cu: detail.cu })}
            onInteraction={() => setInteractionOpen(true)}
            onEdit={() => { setComposerItem(detail); setComposerOpen(true); }}
            onDelete={() => setDeleteItem(detail)}
            onManageContacts={() => { setContactManagerCu(detail.cu || ""); setContactManagerOpen(true); }}
            onExport={exportCurrent} onStopRecurrence={stopCurrentRecurrence} exporting={exporting}
          />
        ) : <div className="agenda-detail-state"><div className="agenda-empty-icon"><Icon name="calendar" size={24} /></div><h2>Selecciona un compromiso</h2><p>El detalle reúne agenda, perfil del cliente, Cotizador e historial de contactos.</p><button className="agenda-primary" type="button" onClick={() => { setComposerItem(null); setComposerOpen(true); }}><Icon name="plus" size={15} />Agendar compromiso</button></div>}
      </div>
      {composerOpen && <AgendaComposer item={composerItem} viewParams={viewParams} contacts={contacts} owner={owner} pricing={composerItem ? pricing : null} onClose={() => { setComposerOpen(false); setComposerItem(null); }} onSaved={composerSaved} onManageContacts={cu => { setContactManagerCu(cu || ""); setContactManagerOpen(true); }} onClientChange={loadContacts} />}
      {deleteItem && <AgendaDeleteDialog item={deleteItem} owner={owner} onClose={() => setDeleteItem(null)} onDeleted={itemDeleted} />}
      {interactionOpen && detail && <AgendaInteractionComposer item={detail} contacts={contacts} owner={owner} onClose={() => setInteractionOpen(false)} onSaved={async () => { setInteractionOpen(false); setSuccess("Contacto registrado."); await refreshDetail(); }} />}
      {contactManagerOpen && <AgendaContactManager contacts={contacts} cu={contactManagerCu} owner={owner} onClose={() => setContactManagerOpen(false)} onChanged={manageChanged} />}
    </div>
  );
}

const AGENDA_CSS = `
.agenda-page{min-height:100%;background:var(--surface);color:var(--ink);display:flex;flex-direction:column}
.agenda-page button:focus-visible,.agenda-page input:focus-visible,.agenda-page select:focus-visible,.agenda-page textarea:focus-visible,.agenda-page a:focus-visible{outline:3px solid var(--blue-soft);outline-offset:2px}
.agenda-page-header{min-height:88px;padding:20px 26px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:18px;background:var(--surface)}
.agenda-title-row{display:flex;align-items:center;gap:10px}.agenda-title-row h1{font-size:24px;line-height:1.1;margin:0;letter-spacing:-.035em}.agenda-title-row>span{font-family:var(--mono);font-size:10px;font-weight:800;color:var(--muted);background:var(--surface-3);padding:3px 7px;border-radius:999px}
.agenda-page-header p{font-size:12.5px;color:var(--muted);margin:8px 0 0}.agenda-page-header-actions{display:flex;align-items:center;gap:14px}.agenda-owner-chip{display:inline-flex;align-items:center;gap:7px;font-size:12px;color:var(--muted);white-space:nowrap}
.agenda-primary{display:inline-flex!important;align-items:center;justify-content:center;gap:8px!important;background:var(--green-700)!important;color:#fff!important;border:1px solid var(--green-700)!important;font-weight:800!important}
.agenda-page-header .agenda-primary{height:38px;padding:0 16px;border-radius:8px;font-size:13px;box-shadow:var(--sh-1)}
.agenda-toast{position:fixed;top:72px;right:22px;z-index:400;max-width:460px;padding:11px 12px;border-radius:10px;box-shadow:var(--sh-3);display:flex;align-items:center;gap:12px;font-size:12.5px}.agenda-toast span{flex:1}.agenda-toast.error{background:var(--reject-soft);color:var(--reject);border:1px solid color-mix(in srgb,var(--reject) 24%,#fff)}.agenda-toast.success{background:var(--green-soft);color:var(--green-700);border:1px solid color-mix(in srgb,var(--green) 24%,#fff)}
.agenda-workspace{display:grid;grid-template-columns:320px minmax(0,1fr);flex:1;min-height:0}.agenda-list-panel{border-right:1px solid var(--line);padding:18px 16px;min-width:0;background:var(--surface);overflow:auto}.agenda-list-tools{display:grid;grid-template-columns:minmax(0,1fr) 36px 36px;gap:8px;margin-bottom:18px}.agenda-search{height:36px;border:1px solid var(--line);border-radius:8px;display:flex;align-items:center;gap:8px;padding:0 10px;color:var(--muted)}.agenda-search input{border:0;outline:0;background:transparent;min-width:0;width:100%;font-size:12px;color:var(--ink)}.agenda-square-btn{width:36px;height:36px;border:1px solid var(--line);border-radius:8px;display:flex;align-items:center;justify-content:center;color:var(--muted);background:var(--surface)}
.agenda-queue-group{border-bottom:1px solid var(--line);padding-bottom:8px;margin-bottom:12px}.agenda-group-title{font-size:13px;font-weight:850;color:var(--ink-2);display:flex;align-items:center;gap:7px;padding:0 0 8px}.agenda-group-title span{font-size:10px;min-width:20px;height:20px;padding:0 6px;border-radius:999px;display:inline-flex;align-items:center;justify-content:center;background:var(--surface-3);color:var(--muted)}
.agenda-queue-row{position:relative;width:100%;min-height:62px;display:grid;grid-template-columns:48px minmax(0,1fr) auto;gap:8px;align-items:center;text-align:left;padding:8px;border-radius:8px;color:var(--ink);transition:background .12s}.agenda-queue-row:hover{background:var(--surface-2)}.agenda-queue-row.active{background:var(--green-tint)}.agenda-queue-row.active:before{content:"";position:absolute;left:-10px;top:7px;bottom:7px;width:3px;border-radius:4px;background:var(--green-700)}.agenda-row-time{font-family:var(--mono);font-size:10.5px;color:var(--green-700);line-height:1.2}.agenda-group-overdue .agenda-row-time{color:var(--reject)}.agenda-row-copy{min-width:0;display:flex;flex-direction:column;gap:4px}.agenda-row-copy strong{font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.agenda-row-copy small{font-size:10.5px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.agenda-tag{display:inline-flex;align-items:center;padding:5px 7px;border-radius:5px;font-size:9.5px;font-weight:800;white-space:nowrap;line-height:1.1}.agenda-completed-link{margin:8px auto;display:flex;align-items:center;gap:6px;color:var(--muted);font-size:10.5px}.agenda-list-state{min-height:180px;color:var(--muted);display:flex;align-items:center;justify-content:center;flex-direction:column;gap:9px;text-align:center;font-size:12px}
.agenda-detail{padding:20px;gap:14px;min-width:0;display:flex;flex-direction:column;overflow:auto;background:var(--bg)}.agenda-client-header{display:grid;grid-template-columns:minmax(0,1fr) 190px auto;align-items:center;gap:18px;padding:18px 20px;border:1px solid var(--line);border-radius:var(--r-lg);background:var(--surface);box-shadow:var(--sh-1)}.agenda-client-heading{display:flex;align-items:center;gap:14px;min-width:0}.agenda-client-icon{width:48px;height:48px;border-radius:var(--r-md);background:var(--green-tint);border:1px solid var(--green-soft);display:flex;align-items:center;justify-content:center;color:var(--green-700);flex-shrink:0}.agenda-client-heading h2{font-size:20px;letter-spacing:-.025em;margin:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.agenda-client-heading p{font-size:11.5px;color:var(--muted);margin:6px 0 0}.agenda-client-phone{display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin-top:6px}.agenda-client-phone a{display:inline-flex;align-items:center;gap:6px;font-family:var(--mono);font-size:11px;font-weight:800;color:var(--green-700);background:var(--green-soft);padding:4px 9px;border-radius:var(--r-pill)}.agenda-client-phone button{height:28px;padding:0 10px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface-2);display:inline-flex;align-items:center;gap:5px;font-size:10.5px;font-weight:800;color:var(--ink-2)}.agenda-client-phone button.agenda-primary{border-color:var(--green-700);background:var(--green-700);color:#fff}.agenda-client-phone button:disabled{opacity:.7;cursor:default}.agenda-client-phone input{height:28px;width:170px;padding:0 9px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface);font-family:var(--mono);font-size:11px}.agenda-client-phone small{font-size:10px}.agenda-owner{border-left:1px solid var(--line);padding-left:18px;display:flex;flex-direction:column;gap:7px}.agenda-owner span{font-size:10.5px;color:var(--muted)}.agenda-owner strong{font-size:11.5px;display:flex;align-items:center;gap:7px}.agenda-secondary-btn{height:36px;border:1px solid var(--line);border-radius:var(--r-sm);padding:0 13px;display:flex;align-items:center;gap:7px;font-size:11px;font-weight:800;background:var(--surface-2);box-shadow:var(--sh-1)}
.agenda-next{padding:17px 20px;border:1px solid var(--line);border-radius:var(--r-lg);background:var(--surface);box-shadow:var(--sh-1)}.agenda-next>div{display:flex;align-items:center;gap:10px;font-size:12.5px;flex-wrap:wrap}.agenda-next p{display:flex;align-items:flex-start;gap:9px;margin:15px 0 0;color:var(--ink-2)}.agenda-next p>svg{color:var(--green-700)}.agenda-next p span{font-size:12px;display:flex;flex-direction:column;gap:4px}.agenda-next p small{font-size:11.5px;color:var(--muted)}.agenda-recurrence-tag{display:inline-flex;align-items:center;gap:5px;padding:4px 8px;border-radius:999px;background:var(--blue-tint);color:var(--blue);font-size:9.5px;font-weight:850}
.agenda-reactivation-note{display:flex;align-items:flex-start;gap:11px;padding:12px 14px;border:1px solid color-mix(in srgb,var(--gold-600) 22%,var(--line));border-radius:var(--r-md);background:var(--gold-soft);color:var(--ink-2);box-shadow:var(--sh-1)}.agenda-reactivation-note>span{width:30px;height:30px;border-radius:9px;display:grid;place-items:center;flex-shrink:0;background:#fff;color:var(--gold-600)}.agenda-reactivation-note>div{display:flex;flex-direction:column;gap:3px}.agenda-reactivation-note strong{font-size:11.5px;color:var(--ink)}.agenda-reactivation-note small{font-size:10.5px;line-height:1.45;color:var(--muted)}
.agenda-stats{display:grid;grid-template-columns:repeat(6,minmax(115px,1fr));gap:10px;overflow:auto}.agenda-stats>div{position:relative;min-height:104px;padding:15px 14px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--surface);box-shadow:var(--sh-1);display:flex;flex-direction:column;justify-content:center;gap:7px;overflow:hidden}.agenda-stats>div:before{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:var(--blue)}.agenda-stats>div:nth-child(1):before,.agenda-stats>div:nth-child(4):before,.agenda-stats>div:nth-child(6):before{background:var(--green)}.agenda-stats>div:nth-child(3):before{background:var(--gold)}.agenda-stats small{font-size:9.5px;font-weight:750;color:var(--muted);white-space:nowrap}.agenda-stats strong{font-family:var(--mono);font-size:16px;letter-spacing:-.02em;white-space:nowrap}.agenda-stats span{font-size:9.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.agenda-stat-pricing strong{font-size:12px}.agenda-stat-pricing strong b{font-weight:800}.agenda-stat-pricing strong em{font-style:normal;color:var(--muted-2)}.agenda-stat-reactivation{background:linear-gradient(145deg,var(--surface),var(--green-tint))!important;border-color:var(--green-soft)!important}.agenda-positive{color:var(--green-700)}.agenda-alert{color:var(--reject)}.agenda-pricing-loading{height:104px;border:1px solid var(--line);border-radius:var(--r-md);background:var(--surface);box-shadow:var(--sh-1);color:var(--muted);font-size:12px;display:flex;align-items:center;justify-content:center;gap:8px}

.agenda-history-layout{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:14px;min-height:250px}.agenda-history{padding:17px 18px;border:1px solid var(--line);border-radius:var(--r-lg);background:var(--surface);box-shadow:var(--sh-1)}.agenda-section-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:11px}.agenda-section-heading strong{font-size:12px}.agenda-section-heading button{font-size:10.5px;font-weight:750;color:var(--blue);padding:4px 7px;border-radius:6px}.agenda-section-heading button:hover{background:var(--blue-tint)}.agenda-timeline{display:flex;flex-direction:column}.agenda-timeline-row{position:relative;display:grid;grid-template-columns:30px 128px 94px 100px minmax(120px,1fr);align-items:center;gap:8px;min-height:43px;font-size:10px;color:var(--muted)}.agenda-timeline-row:before{content:"";position:absolute;left:14px;top:0;bottom:0;width:1px;background:var(--line);z-index:0}.agenda-timeline-icon{width:29px;height:29px;border-radius:999px;display:flex;align-items:center;justify-content:center;z-index:1}.agenda-timeline-date{font-size:10px;color:var(--ink-2)}.agenda-timeline-person{color:var(--ink-2)}.agenda-timeline-notes{line-height:1.35}.agenda-contact-stack{display:flex;flex-direction:column;gap:12px}.agenda-contacts-card{border:1px solid var(--line);border-radius:var(--r-lg);padding:15px;background:var(--surface);box-shadow:var(--sh-1)}.agenda-contact{display:flex;align-items:center;gap:8px;background:var(--surface-2);border:1px solid var(--line-2);border-radius:var(--r-sm);padding:9px 10px;margin-top:7px}.agenda-contact>div:first-child{min-width:0;flex:1;display:flex;flex-direction:column;gap:3px}.agenda-contact strong{font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.agenda-contact span{font-size:9.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.agenda-contact-phone{font-family:var(--mono)}.agenda-contact-actions{display:flex;align-items:center;gap:4px}.agenda-contact-actions a{width:28px;height:28px;color:var(--green-700);display:flex;align-items:center;justify-content:center;border-radius:var(--r-sm);background:var(--green-tint)}.agenda-contact-actions a:hover{background:var(--green-soft)}.agenda-empty-inline{font-size:11px;color:var(--muted);padding:16px 4px;line-height:1.45}
.agenda-detail-actions{position:sticky;bottom:0;margin-top:auto;padding:12px;border:1px solid var(--line);border-radius:var(--r-md) var(--r-md) 0 0;background:color-mix(in srgb,var(--surface) 94%,transparent);backdrop-filter:blur(10px);box-shadow:0 -6px 22px rgba(14,23,38,.05);display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}.agenda-detail-actions button{min-height:40px;border:1px solid var(--green-soft);border-radius:var(--r-sm);color:var(--green-700);font-size:11.5px;font-weight:800;display:flex;align-items:center;justify-content:center;gap:8px;background:var(--green-tint);transition:transform .12s,box-shadow .12s,background .12s}.agenda-detail-actions button:hover{background:var(--green-soft);box-shadow:var(--sh-1);transform:translateY(-1px)}.agenda-detail-actions button:disabled{opacity:.6}.agenda-detail-actions .agenda-stop-recurrence{color:var(--reject);border-color:color-mix(in srgb,var(--reject) 25%,var(--line));background:var(--reject-soft)}.agenda-detail-state{min-height:500px;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:10px;text-align:center;color:var(--muted);padding:30px;background:var(--bg)}.agenda-detail-state h2{font-size:18px;color:var(--ink);margin:4px 0 0}.agenda-detail-state p{font-size:12px;max-width:380px;line-height:1.5}.agenda-detail-state .agenda-primary{padding:10px 14px;border-radius:var(--r-sm)}.agenda-empty-icon{width:48px;height:48px;border-radius:var(--r-md);background:var(--green-soft);color:var(--green-700);display:flex;align-items:center;justify-content:center}
.agenda-modal-backdrop{position:fixed;inset:0;background:rgba(14,23,38,.38);z-index:500;display:flex;align-items:center;justify-content:center;padding:24px}.agenda-modal{width:min(520px,100%);max-height:calc(100vh - 48px);background:var(--surface);border:1px solid var(--line);border-radius:14px;box-shadow:var(--sh-pop);display:flex;flex-direction:column;overflow:hidden}.agenda-modal.wide{width:min(820px,100%)}.agenda-modal>header{padding:18px 20px;border-bottom:1px solid var(--line);display:flex;align-items:flex-start;justify-content:space-between;gap:20px}.agenda-modal>header h2{font-size:18px;margin:4px 0 0}.agenda-modal>header>button{width:34px;height:34px;border-radius:8px;display:flex;align-items:center;justify-content:center;background:var(--surface-2)}.agenda-modal-body{padding:18px 20px;overflow:auto}.agenda-form{display:flex;flex-direction:column;gap:13px}.agenda-form-row{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.agenda-form-row.triple{grid-template-columns:repeat(3,minmax(0,1fr))}.agenda-form label,.agenda-contact-form label{font-size:11px;font-weight:800;color:var(--ink-2);display:flex;flex-direction:column;gap:6px}.agenda-form input,.agenda-form select,.agenda-form textarea,.agenda-contact-form input,.agenda-contact-form select{width:100%;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--ink);font-size:12px;padding:9px 10px;outline:0}.agenda-form textarea{resize:vertical}.agenda-form label small{font-size:9.5px;color:var(--muted);font-weight:500}.agenda-modal-actions{display:flex;justify-content:flex-end;align-items:center;gap:9px;padding-top:4px}.agenda-modal-actions button{height:38px;padding:0 14px;border:1px solid var(--line);border-radius:8px;font-size:11.5px;font-weight:800}.agenda-error{border:1px solid color-mix(in srgb,var(--reject) 25%,var(--line));border-radius:7px;background:var(--reject-soft);color:var(--reject);padding:9px 10px;font-size:11px}.agenda-helper{font-size:10.5px;color:var(--muted);margin:9px 0;line-height:1.45}.agenda-pricing-preview,.agenda-ics-note{padding:10px 11px;border-radius:8px;background:var(--blue-tint);color:var(--blue-700);font-size:10.5px;display:flex;align-items:flex-start;gap:8px;line-height:1.45}.agenda-pricing-preview{background:var(--surface-2);color:var(--ink-2);border:1px solid var(--line)}.agenda-participants-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.agenda-participants-heading>div{display:flex;flex-direction:column;gap:3px}.agenda-participants-heading strong{font-size:11px}.agenda-participants-heading small{font-size:9.5px;color:var(--muted)}.agenda-participants-heading button{font-size:10.5px;color:var(--blue);display:flex;align-items:center;gap:5px}.agenda-participant-picker{border:1px solid var(--line);border-radius:8px;max-height:145px;overflow:auto;padding:4px}.agenda-participant-picker>label{padding:7px 8px;display:flex;align-items:center;flex-direction:row;gap:9px;border-radius:6px}.agenda-participant-picker>label:hover{background:var(--surface-2)}.agenda-participant-picker input{width:auto}.agenda-participant-picker span{display:flex;flex-direction:column;gap:2px}.agenda-participant-picker strong{font-size:10.5px}.agenda-participant-picker small{font-size:9px;color:var(--muted)}
.agenda-recurrence-editor{padding:12px;border:1px solid var(--blue-soft);border-radius:10px;background:var(--blue-tint);display:flex;flex-direction:column;gap:10px}.agenda-weekdays{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.agenda-weekdays>span{margin-right:5px;font-size:10.5px;font-weight:800;color:var(--ink-2)}.agenda-weekdays label{display:block}.agenda-weekdays input{position:absolute;opacity:0;pointer-events:none}.agenda-weekdays b{width:30px;height:30px;border:1px solid var(--line);border-radius:999px;background:var(--surface);display:grid;place-items:center;font-size:10px;cursor:pointer}.agenda-weekdays input:checked+b{border-color:var(--blue);background:var(--blue);color:#fff}
.agenda-contact-form{display:grid;grid-template-columns:130px repeat(4,minmax(0,1fr)) auto;gap:9px;align-items:end}.agenda-contact-form .agenda-primary{height:34px;border-radius:7px;padding:0 11px;font-size:10.5px;white-space:nowrap}.agenda-managed-list{display:flex;flex-direction:column;gap:7px;margin-top:14px}.agenda-managed-list>div{display:flex;align-items:center;gap:12px;padding:9px 10px;background:var(--surface-2);border-radius:7px}.agenda-managed-list span{display:flex;flex-direction:column;gap:3px;min-width:0;flex:1}.agenda-managed-list strong{font-size:11px}.agenda-managed-list small{font-size:9.5px;color:var(--muted)}.agenda-managed-list button{width:30px;height:30px;color:var(--reject);display:flex;align-items:center;justify-content:center}
.agenda-detail-actions .agenda-delete{color:var(--reject);border-color:color-mix(in srgb,var(--reject) 25%,var(--line));background:var(--reject-soft)}.agenda-detail-actions .agenda-delete:hover,.agenda-detail-actions .agenda-stop-recurrence:hover{background:color-mix(in srgb,var(--reject-soft) 70%,var(--reject))}.agenda-modal-actions button{display:inline-flex;align-items:center;justify-content:center;gap:7px}.agenda-modal-actions .agenda-danger-btn{color:#fff;background:var(--reject);border-color:var(--reject)}
.agenda-next .agenda-next-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.agenda-next-heading>div:first-child{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.agenda-next-actions{display:flex;align-items:center;gap:7px;margin-left:auto}.agenda-next-actions button{height:32px;padding:0 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--ink-2);display:inline-flex;align-items:center;gap:6px;font-size:10.5px;font-weight:800}.agenda-next-actions button:hover{border-color:var(--blue-soft);background:var(--blue-tint);color:var(--blue)}.agenda-next-actions button.danger{color:var(--reject);border-color:color-mix(in srgb,var(--reject) 22%,var(--line));background:var(--reject-soft)}
.agenda-delete-dialog>p{font-size:11.5px;line-height:1.5;color:var(--muted);margin:0}.agenda-delete-summary{display:flex;align-items:center;gap:12px;padding:12px;border:1px solid color-mix(in srgb,var(--reject) 22%,var(--line));border-radius:10px;background:var(--reject-soft)}.agenda-delete-summary>span{width:38px;height:38px;border-radius:10px;display:grid;place-items:center;flex-shrink:0;background:var(--surface);color:var(--reject)}.agenda-delete-summary>div{display:flex;flex-direction:column;gap:4px;min-width:0}.agenda-delete-summary strong{font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.agenda-delete-summary small{font-size:10.5px;color:var(--muted)}
.agenda-scope-picker{border:0;padding:0;margin:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.agenda-scope-picker legend{grid-column:1/-1;font-size:10.5px;font-weight:850;color:var(--ink-2);margin-bottom:2px}.agenda-scope-picker>label{position:relative;display:flex;flex-direction:row;align-items:flex-start;gap:9px;padding:11px;border:1px solid var(--line);border-radius:9px;background:var(--surface);cursor:pointer}.agenda-scope-picker>label.active{border-color:var(--blue);background:var(--blue-tint)}.agenda-scope-picker input{width:auto;margin:2px 0 0}.agenda-scope-picker span{display:flex;flex-direction:column;gap:4px}.agenda-scope-picker strong{font-size:10.5px}.agenda-scope-picker small{font-size:9.5px;line-height:1.35;color:var(--muted);font-weight:500}.agenda-edit-scope{padding:12px;border:1px solid var(--blue-soft);border-radius:10px;background:var(--blue-tint)}
@media(max-width:1180px){.agenda-workspace{grid-template-columns:280px minmax(0,1fr)}.agenda-client-header{grid-template-columns:minmax(0,1fr) auto}.agenda-owner{display:none}.agenda-stats{grid-template-columns:repeat(3,minmax(150px,1fr))}.agenda-stats>div:nth-child(3){border-right:0}.agenda-stats>div:nth-child(-n+3){border-bottom:1px solid var(--line)}.agenda-history-layout{grid-template-columns:1fr}.agenda-contact-stack{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.agenda-timeline-row{grid-template-columns:30px 120px 94px 90px minmax(100px,1fr)}.agenda-contact-form{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:820px){.agenda-page-header{align-items:flex-start;padding:16px}.agenda-page-header-actions{align-items:flex-end;flex-direction:column}.agenda-owner-chip{display:none}.agenda-workspace{display:block}.agenda-list-panel{border-right:0;border-bottom:1px solid var(--line);max-height:360px}.agenda-detail{overflow:visible;padding:14px}.agenda-client-header{grid-template-columns:1fr}.agenda-secondary-btn{justify-self:start}.agenda-stats{grid-template-columns:repeat(2,minmax(145px,1fr))}.agenda-stats>div{border-bottom:1px solid var(--line)}.agenda-stats>div:nth-child(2n){border-right:0}.agenda-history-layout{grid-template-columns:1fr}.agenda-contact-stack{grid-template-columns:1fr}.agenda-timeline-row{grid-template-columns:30px 1fr auto}.agenda-timeline-person,.agenda-timeline-notes{grid-column:2/-1;padding-bottom:8px}.agenda-detail-actions{grid-template-columns:repeat(2,minmax(0,1fr))}.agenda-modal-backdrop{padding:10px}.agenda-form-row,.agenda-form-row.triple{grid-template-columns:1fr}.agenda-contact-form{grid-template-columns:1fr}.agenda-modal-actions{align-items:stretch;flex-direction:column-reverse}.agenda-modal-actions button{width:100%}}
@media(max-width:820px){.agenda-scope-picker{grid-template-columns:1fr}}
@media(max-width:620px){.agenda-next .agenda-next-heading{align-items:flex-start;flex-direction:column}.agenda-next-actions{margin-left:0;width:100%}.agenda-next-actions button{flex:1;justify-content:center}}
@media(max-width:500px){.agenda-title-row h1{font-size:21px}.agenda-page-header .agenda-primary{padding:0 10px}.agenda-page-header .agenda-primary svg{display:none}.agenda-stats{grid-template-columns:1fr}.agenda-stats>div{border-right:0}.agenda-contact-stack{display:flex}.agenda-detail-actions{grid-template-columns:1fr}.agenda-queue-row{grid-template-columns:46px minmax(0,1fr)}.agenda-queue-row .agenda-tag{grid-column:2;justify-self:start}.agenda-timeline-row{grid-template-columns:30px 1fr}.agenda-timeline-row .agenda-tag{grid-column:2;justify-self:start}}
`;

Object.assign(window, {
  AgendaView,
  AgendaListPanel,
  AgendaDetail,
  AgendaComposer,
  AgendaDeleteDialog,
  AgendaInteractionComposer,
  AgendaContactManager,
  AgendaStatStrip,
});
