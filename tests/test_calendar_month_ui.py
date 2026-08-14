"""Executable regressions for the monthly calendar interaction and data adapters.

The application intentionally ships without a JavaScript test framework.  These
tests execute the production helpers in Node's VM (and use the vendored Babel
build for JSX), so the assertions cover behavior without adding a dependency or
requiring network access.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
CALENDAR = (ROOT / "web" / "calendar.jsx").read_text(encoding="utf-8")
DATA = (ROOT / "web" / "data.js").read_text(encoding="utf-8")
FORECASTING = (
    ROOT / "kyo" / "forecasting" / "application" / "service.py"
).read_text(encoding="utf-8")


def _run_node(script: str) -> dict:
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    )
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "Node is required for calendar JS regressions")
class CalendarMonthRuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = r"""
const fs = require('fs');
const vm = require('vm');
const Babel = require('./web/vendor/babel.min.js');

function element(type, props, ...children) {
  return {
    tag: typeof type === 'string' ? type : null,
    component: typeof type === 'function' ? (type.name || 'anonymous') : null,
    props: {...(props || {}), children},
  };
}
const React = {
  createElement: element,
  useMemo: fn => fn(),
  // Render the stable (post-load) branch of CalendarView.  `loading` is the
  // only state initialized to true in this component.
  useState: initial => {
    const value = typeof initial === 'function' ? initial() : initial;
    return [value === true ? false : value, () => {}];
  },
  useEffect: () => {},
  useRef: initial => ({current: initial}),
};
const windowObject = {
  KYO: {
    clients: [],
    market: {spot: 3.7},
    fmt: {
      date: value => 'Fecha completa ' + String(value),
      usd: value => '$' + String(value),
      monthYear: value => String(value),
    },
    getSavedCalendarViews: () => [],
    getVisibleFeaturedCalendar: () => ({}),
  },
  addEventListener() {},
  removeEventListener() {},
};
const ctx = {
  React,
  window: windowObject,
  sessionStorage: {getItem() { return null; }, removeItem() {}},
  AbortController,
  prompt() { return ''; },
  Icon() { return null; },
  Stat() { return null; },
  SpreadRangeCell() { return null; },
  PortfolioSelector() { return null; },
  console: {log() {}, warn() {}, error() {}},
};
vm.createContext(ctx);
let source = fs.readFileSync('web/calendar.jsx', 'utf8');
source += `\nObject.assign(window.__calendarTest = {}, {
  CAL_COLUMNS, CAL_DEFAULT_FILTERS, CalendarColumnPicker, CalendarDetailCell,
  CalendarDetailTable, CalendarFollowupCell, CalendarFollowupChip, CalendarFollowupProgress,
  CalendarMonthGrid, applyCalendarFilters,
  calAggregateRof, calDefaultVisibleColumns, calEstimateRof, calFilterOptions,
  calCompactDate, calFollowupKey, calFollowupMatchesFilter, calFollowupProgress,
  calFollowupState, calField, calMonthFilteredRows, calRofAggregateLabel, calSortRows,
  calVisibleColumnsFor
});`;
const compiled = Babel.transform(source, {presets: ['react']}).code;
vm.runInContext(compiled, ctx);
const api = {...ctx.window, ...ctx.window.__calendarTest};

function walk(node, visit) {
  if (node == null || typeof node === 'boolean') return;
  if (Array.isArray(node)) return node.forEach(item => walk(item, visit));
  if (typeof node !== 'object') return;
  visit(node);
  walk(node.props && node.props.children, visit);
}
function textOf(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  return textOf(node.props && node.props.children);
}

let selected = [];
selected = api.calToggleSelectedDays(selected, '2026-08-03', '2026-08-09');
const afterFirst = [...selected];
selected = api.calToggleSelectedDays(selected, '2026-08-04', '2026-08-09');
const afterSecond = [...selected];
selected = api.calToggleSelectedDays(selected, '2026-08-03', '2026-08-09');
const afterRemoveOne = [...selected];
selected = api.calToggleSelectedDays(selected, '2026-08-04', '2026-08-09');
const afterRemoveLast = [...selected];

const validated = api.calValidateSelectedDays([
  '2026-08-03', '2026-08-03', '2026-08-08', '2026-09-01', 'not-a-date'
], '2026-08-15');

const rawRows = [
  {date: '2026-08-03', cu: 'CU1', probability: .4, amountUsd: 100, rofEsperado: 10, pricing: {recommended: 10}},
  {date: '2026-08-03', cu: 'CU1', probability: .8, amountUsd: 100, rofEsperado: 10, pricing: {recommended: 10}},
  {date: '2026-08-04', cu: 'CU1', probability: .6, amountUsd: 150, rofEsperado: 15, pricing: {recommended: 11}},
  {date: '2026-08-03', cu: 'CU2', probability: .7, amountUsd: 200, rofEsperado: 20, pricing: {recommended: 14}},
];
const uniqueRows = api.calUniqueClientDates(rawRows);
const selectedSet = new Set(['2026-08-03']);
const selectedRows = uniqueRows.filter(row => selectedSet.has(row.date));
const filteredRows = api.applyCalendarFilters(selectedRows, {
  ...api.CAL_DEFAULT_FILTERS,
  spreadMin: '12',
});
const kpis = api.calCalendarKpis(filteredRows);

const monthRows = api.calMonthFilteredRows([
  {date: '2026-08-03', cu: 'CU1', name: 'Alfa Uno', product: 'Spot', probability: .8},
  {date: '2026-08-04', cu: 'CU1', name: 'Alfa Uno', product: 'Spot', probability: .6},
  {date: '2026-08-03', cu: 'CU2', name: 'Alfa Dos', product: 'Forward', probability: .7},
  {date: '2026-08-05', cu: 'CU3', name: 'Beta', product: 'Spot', probability: .5},
], ['2026-08-03'], '2026-08-09', {
  ...api.CAL_DEFAULT_FILTERS, query: 'alfa', product: 'Spot',
});

const rofNullOnly = api.calAggregateRof([
  {rofEsperado: null, pricingStatus: 'unavailable'},
  {rofEsperado: null, pricingStatus: 'unavailable'},
]);
const rofMixed = api.calAggregateRof([
  {rofEsperado: 12, pricingStatus: 'ready'},
  {rofEsperado: null, pricingStatus: 'unavailable'},
]);
const rofLoading = api.calAggregateRof([
  {rofEsperado: 12, pricingStatus: 'ready'},
  {rofEsperado: null, pricingStatus: 'loading'},
]);

const exportRows = [
  {
    date: '2026-08-03', cu: 'CU1', probability: .8,
    pricing: {
      conservative: 12, recommended: 14, aggressive: 16,
      recommendedProbability: .72, confidence: 'alta', benchmark: 13.5,
      benchmarkSource: 'perfil_cliente', acceptanceSource: 'ml',
    },
    activity: {
      spreadMin: {bps: 8}, spreadAvg: {bps: 12}, spreadMax: {bps: 18},
      spreadMin3m: {bps: 9}, spreadAvg3m: {bps: 13}, spreadMax3m: {bps: 17},
    },
  },
  {
    date: '2026-08-04', cu: 'CU1', probability: .6,
    pricing: {conservative: 11, recommended: 13, aggressive: 15},
    activity: {},
  },
];
const visibleColumns = {
  week: [],
  month: ['date', 'weekday', 'pricingResult', 'historicalSpread', 'spread', 'probability'],
};
const exported = api.buildCalendarExport({
  view: 'month', rows: exportRows, visibleColumns,
  fmt: windowObject.KYO.fmt, savedViewName: 'Prueba',
});

const rendered = api.CalendarView({navigate() {}, viewParams: {date: '2026-08-08'}});
const buttonLabels = [];
const renderedComponents = [];
let renderedSelection = null;
walk(rendered, node => {
  if (node.tag === 'button') buttonLabels.push(textOf(node).trim());
  if (node.component) renderedComponents.push(node.component);
  if (node.component === 'CalendarMonthGrid') renderedSelection = node.props.selectedDays;
});
const renderedWeek = api.CalendarView({navigate() {}, viewParams: {view: 'week', date: '2026-08-08'}});
const weekRenderedComponents = [];
walk(renderedWeek, node => {
  if (node.component) weekRenderedComponents.push(node.component);
});

const toggledByGrid = [];
const grid = api.CalendarMonthGrid({
  anchor: '2026-08-09', rows: [{date: '2026-08-10', cu: 'CU1', name: 'Alfa', amountUsd: 10, rofEsperado: null, pricingStatus: 'unavailable'}], selectedDays: ['2026-08-10'],
  onToggleDay: iso => toggledByGrid.push(iso), fmt: windowObject.KYO.fmt,
});
let selectedButton = null;
walk(grid, node => {
  if (node.tag === 'button' && node.props['aria-label'] === 'Deseleccionar 2026-08-10') {
    selectedButton = node;
  }
});
if (selectedButton) selectedButton.props.onClick();

const defaults = api.calDefaultVisibleColumns();
let pickerState = {week: [...defaults.week], month: [...defaults.month]};
const setPickerState = update => {
  pickerState = typeof update === 'function' ? update(pickerState) : update;
};
let picker = api.CalendarColumnPicker({
  view: 'month', visibleColumns: pickerState, setVisibleColumns: setPickerState,
});
let checkboxes = [];
walk(picker, node => { if (node.tag === 'input' && node.props.type === 'checkbox') checkboxes.push(node); });
checkboxes[api.CAL_COLUMNS.month.findIndex(column => column.id === 'rof')].props.onChange();
const pickerAfterAdd = [...pickerState.month];
picker = api.CalendarColumnPicker({
  view: 'month', visibleColumns: pickerState, setVisibleColumns: setPickerState,
});
checkboxes = [];
walk(picker, node => { if (node.tag === 'input' && node.props.type === 'checkbox') checkboxes.push(node); });
checkboxes[api.CAL_COLUMNS.month.findIndex(column => column.id === 'moneda')].props.onChange();
const pickerAfterRemove = [...pickerState.month];

const compactDateCell = api.CalendarDetailCell({
  row: {date: '2026-08-03'}, column: 'date', fmt: windowObject.KYO.fmt,
});
const detailTable = api.CalendarDetailTable({
  rows: [{date: '2026-08-03', cu: 'CU1', name: 'Alfa', direction: 'Compra', moneda: 'USD/PEN', amountUsd: 100}],
  columns: defaults.month, schema: 'month', fmt: windowObject.KYO.fmt,
  navigate() {}, sort: 'prob', sortDir: 'desc', onSort() {},
});
const oneColumnTable = api.CalendarDetailTable({
  rows: [{date: '2026-08-03', cu: 'CU1'}],
  columns: ['date'], schema: 'month', fmt: windowObject.KYO.fmt,
  navigate() {}, sort: 'date', sortDir: 'asc', onSort() {},
});
let tableNode = null;
let oneColumnTableNode = null;
const headerNodes = [];
const cellNodes = [];
walk(detailTable, node => {
  if (node.tag === 'table') tableNode = node;
  if (node.tag === 'th') headerNodes.push(node);
  if (node.tag === 'td') cellNodes.push(node);
});
walk(oneColumnTable, node => {
  if (node.tag === 'table') oneColumnTableNode = node;
});

// ---- Checklist de seguimiento ----
const followupRows = [
  {date: '2026-08-03', cu: 'CU1', followup: {contacted: true, quoted: null, quotedAuto: false}},
  {date: '2026-08-03', cu: 'CU2', followup: {contacted: false, quoted: null, quotedAuto: true}},
  {date: '2026-08-03', cu: 'CU3', followup: {contacted: true, quoted: false, quotedAuto: true}},
  {date: '2026-08-03', cu: 'CU4', followup: {contacted: false, quoted: true, quotedAuto: false}},
  {date: '2026-08-03', cu: 'CU5'},
];
const followupStates = followupRows.map(row => {
  const state = api.calFollowupState(row);
  return {cu: row.cu, contacted: state.contacted, quoted: state.quoted, rank: state.rank,
          text: api.calField(row, 'seguimiento', windowObject.KYO.fmt)};
});
const followupFilters = {};
['all', 'pendiente', 'contactado', 'cotizado', 'sin_cotizar'].forEach(value => {
  followupFilters[value] = api.applyCalendarFilters(followupRows, {
    ...api.CAL_DEFAULT_FILTERS, seguimiento: value,
  }).map(row => row.cu);
});
const followupToggles = [];
const followupCell = api.CalendarFollowupCell({
  row: followupRows[1],
  onToggle: (row, changes) => followupToggles.push({cu: row.cu, changes}),
});
// El React falso del harness no ejecuta componentes hijos, asi que el chip se
// renderea a mano para poder inspeccionar el <button> real.
const followupChips = [];
walk(followupCell, node => { if (node.component === 'CalendarFollowupChip') followupChips.push(node); });
const followupSwitches = followupChips.map(node => api.CalendarFollowupChip(node.props));
let followupPropagationStopped = 0;
followupSwitches.forEach(node => node.props.onClick({
  preventDefault() {}, stopPropagation() { followupPropagationStopped += 1; },
}));

process.stdout.write(JSON.stringify({
  followups: {
    key: api.calFollowupKey('2026-08-03T00:00:00', 'CU1'),
    states: followupStates,
    progress: api.calFollowupProgress(followupRows),
    filters: followupFilters,
    emptyProgress: api.calFollowupProgress([]),
    switchLabels: followupSwitches.map(node => node.props['aria-label']),
    switchChecked: followupSwitches.map(node => node.props['aria-checked']),
    toggles: followupToggles,
    propagationStopped: followupPropagationStopped,
    progressText: textOf(api.CalendarFollowupProgress({rows: followupRows})),
    emptyProgressNode: api.CalendarFollowupProgress({rows: []}),
  },
  selection: {afterFirst, afterSecond, afterRemoveOne, afterRemoveLast, validated},
  nearest: {
    sameMonthWeekend: api.calNearestBusinessDay('2026-08-08'),
    nextMonthWeekend: api.calNearestBusinessDay('2026-09-05'),
    renderedSelection,
  },
  unique: {
    count: uniqueRows.length,
    keys: uniqueRows.map(row => row.date + ':' + row.cu),
    cu1Dates: uniqueRows.filter(row => row.cu === 'CU1').map(row => row.date).sort(),
  },
  selectedFiltered: {
    rows: filteredRows.map(row => row.date + ':' + row.cu),
    kpis,
  },
  filteredMonth: {
    grid: monthRows.gridRows.map(row => row.date + ':' + row.cu),
    detail: monthRows.detailRows.map(row => row.date + ':' + row.cu),
  },
  rof: {
    nullOnly: {...rofNullOnly, label: api.calRofAggregateLabel(rofNullOnly)},
    mixed: {...rofMixed, label: api.calRofAggregateLabel(rofMixed)},
    loading: {...rofLoading, label: api.calRofAggregateLabel(rofLoading)},
    gridText: textOf(grid),
  },
  columns: api.CAL_COLUMNS.month.map(column => column.id),
  defaults,
  picker: {afterAdd: pickerAfterAdd, afterRemove: pickerAfterRemove},
  compact: {
    text: textOf(compactDateCell),
    dateTime: compactDateCell.props.dateTime,
    ariaLabel: compactDateCell.props['aria-label'],
    title: compactDateCell.props.title,
    tableMinWidth: tableNode && tableNode.props.style.minWidth,
    oneColumnTableMinWidth: oneColumnTableNode && oneColumnTableNode.props.style.minWidth,
    tableLayout: tableNode && tableNode.props.style.tableLayout,
    dateHeaderWidth: headerNodes[0] && headerNodes[0].props.style.width,
    dateCellWidth: cellNodes[0] && cellNodes[0].props.style.width,
  },
  exported,
  rendered: {buttonLabels, renderedComponents, weekRenderedComponents, toggledByGrid},
}));
"""
        cls.result = _run_node(script)

    def test_days_add_accumulate_toggle_to_empty_and_validate_month(self):
        selection = self.result["selection"]
        self.assertEqual(["2026-08-03"], selection["afterFirst"])
        self.assertEqual(["2026-08-03", "2026-08-04"], selection["afterSecond"])
        self.assertEqual(["2026-08-04"], selection["afterRemoveOne"])
        self.assertEqual([], selection["afterRemoveLast"])
        self.assertEqual(["2026-08-03"], selection["validated"])

    def test_default_and_month_reset_choose_nearest_business_day(self):
        nearest = self.result["nearest"]
        self.assertEqual("2026-08-07", nearest["sameMonthWeekend"])
        self.assertEqual("2026-09-04", nearest["nextMonthWeekend"])
        self.assertEqual(["2026-08-07"], nearest["renderedSelection"])

    def test_month_grid_clicks_selected_business_day(self):
        self.assertEqual(["2026-08-10"], self.result["rendered"]["toggledByGrid"])

    def test_client_date_rows_do_not_collide(self):
        unique = self.result["unique"]
        self.assertEqual(3, unique["count"])
        self.assertEqual(3, len(set(unique["keys"])))
        self.assertEqual(["2026-08-03", "2026-08-04"], unique["cu1Dates"])

    def test_selected_days_and_filters_bound_kpis(self):
        selected = self.result["selectedFiltered"]
        self.assertEqual(["2026-08-03:CU2"], selected["rows"])
        self.assertEqual(1, selected["kpis"]["count"])
        self.assertEqual(200, selected["kpis"]["vol"])
        self.assertEqual(20, selected["kpis"]["rof"])
        self.assertEqual(0.7, selected["kpis"]["prob"])

    def test_month_grid_and_detail_share_filters_without_reducing_grid_to_selection(self):
        self.assertEqual(
            ["2026-08-03:CU1", "2026-08-04:CU1"],
            self.result["filteredMonth"]["grid"],
        )
        self.assertEqual(["2026-08-03:CU1"], self.result["filteredMonth"]["detail"])

    def test_rof_null_and_partial_coverage_never_render_as_zero(self):
        rof = self.result["rof"]
        self.assertEqual("unavailable", rof["nullOnly"]["status"])
        self.assertIsNone(rof["nullOnly"]["value"])
        self.assertEqual("No disponible", rof["nullOnly"]["label"])
        self.assertEqual("partial", rof["mixed"]["status"])
        self.assertEqual(12, rof["mixed"]["value"])
        self.assertIn("Parcial", rof["mixed"]["label"])
        self.assertEqual("loading", rof["loading"]["status"])
        self.assertEqual("Calculando...", rof["loading"]["label"])
        self.assertIn("No disponible", rof["gridText"])
        self.assertNotIn("S/ 0", rof["gridText"])

    # --- Checklist de seguimiento ---------------------------------------

    def test_la_marca_manual_de_cotizado_vence_a_la_evidencia_automatica(self):
        """Sin esto, desmarcar lo que una cotizacion guardada marco seria imposible."""
        states = {item["cu"]: item for item in self.result["followups"]["states"]}
        # CU2: sin decision manual, manda la evidencia automatica.
        self.assertTrue(states["CU2"]["quoted"])
        # CU3: el trader lo desmarco pese al automatico.
        self.assertFalse(states["CU3"]["quoted"])
        # CU4: lo marco sin evidencia automatica.
        self.assertTrue(states["CU4"]["quoted"])
        # CU5: fila sin checklist, todo apagado y sin reventar.
        self.assertFalse(states["CU5"]["contacted"])
        self.assertFalse(states["CU5"]["quoted"])

    def test_el_texto_del_checklist_alimenta_tooltip_y_export(self):
        states = {item["cu"]: item for item in self.result["followups"]["states"]}
        self.assertEqual("Contactado", states["CU1"]["text"])
        self.assertEqual("Cotizado", states["CU2"]["text"])
        self.assertEqual("Contactado", states["CU3"]["text"])
        self.assertEqual("Pendiente", states["CU5"]["text"])

    def test_el_orden_por_seguimiento_escala_pendiente_contactado_cotizado(self):
        states = {item["cu"]: item for item in self.result["followups"]["states"]}
        self.assertEqual(0, states["CU5"]["rank"])
        self.assertEqual(1, states["CU1"]["rank"])
        self.assertEqual(2, states["CU2"]["rank"])

    def test_el_avance_del_dia_cuenta_contactados_sobre_el_total(self):
        progress = self.result["followups"]["progress"]
        self.assertEqual(5, progress["total"])
        self.assertEqual(2, progress["contacted"])
        self.assertEqual(2, progress["quoted"])
        self.assertEqual(40, progress["pct"])
        self.assertIn("2/5 contactados", self.result["followups"]["progressText"])

    def test_un_dia_sin_filas_no_muestra_avance(self):
        self.assertEqual(
            {"contacted": 0, "quoted": 0, "total": 0, "pct": 0},
            self.result["followups"]["emptyProgress"],
        )
        self.assertIsNone(self.result["followups"]["emptyProgressNode"])

    def test_el_filtro_de_seguimiento_separa_pendientes_de_trabajados(self):
        filters = self.result["followups"]["filters"]
        self.assertEqual(["CU1", "CU2", "CU3", "CU4", "CU5"], filters["all"])
        self.assertEqual(["CU5"], filters["pendiente"])
        self.assertEqual(["CU1", "CU3"], filters["contactado"])
        self.assertEqual(["CU2", "CU4"], filters["cotizado"])
        self.assertEqual(["CU1", "CU3", "CU5"], filters["sin_cotizar"])

    def test_la_llave_del_checklist_es_fecha_cu_como_el_resto_del_calendario(self):
        self.assertEqual("2026-08-03:CU1", self.result["followups"]["key"])

    def test_marcar_no_navega_al_perfil_y_solo_envia_la_casilla_tocada(self):
        """La fila entera es un enlace al perfil; los chips deben cortar el click."""
        followups = self.result["followups"]
        self.assertEqual(2, followups["propagationStopped"])
        self.assertEqual(
            [{"cu": "CU2", "changes": {"contacted": True}},
             {"cu": "CU2", "changes": {"quoted": False}}],
            followups["toggles"],
        )
        self.assertEqual([False, True], followups["switchChecked"])
        self.assertEqual(
            ["Marcar como contactado hoy",
             "Desmarcar como cotizado hoy (marcado por una cotización guardada)"],
            followups["switchLabels"],
        )

    def test_columns_and_export_include_pricing_and_historical_triplets(self):
        self.assertTrue(
            {"date", "weekday", "pricingResult", "historicalSpread"}.issubset(
                self.result["columns"]
            )
        )
        exported = self.result["exported"]
        expected_headers = {
            "Fecha", "Dia",
            "Spread conservador", "Spread recomendado", "Spread agresivo",
            "Historico minimo", "Historico promedio", "Historico maximo",
            "3M minimo", "3M promedio", "3M maximo",
            "Probabilidad de aceptacion", "Probabilidad de operacion",
        }
        self.assertTrue(expected_headers.issubset(exported["headers"]))
        self.assertEqual(1, exported["headers"].count("Spread recomendado"))
        self.assertEqual(2, len(exported["rows"]))
        self.assertTrue(all(len(row) == len(exported["headers"]) for row in exported["rows"]))
        first = dict(zip(exported["headers"], exported["rows"][0]))
        # Spreads cotizables: bps enteros, como cotiza la mesa.
        self.assertEqual("12 bps", first["Spread conservador"])
        self.assertEqual("14 bps", first["Spread recomendado"])
        self.assertEqual("16 bps", first["Spread agresivo"])
        # Referencias históricas: promedios medidos, conservan el decimal.
        self.assertEqual("8.0 bps", first["Historico minimo"])
        self.assertEqual("13.0 bps", first["3M promedio"])
        self.assertEqual("2026-08-03", first["Fecha"])

    def test_month_defaults_are_compact_primary_columns_and_week_matches(self):
        expected = [
            "date", "name", "seguimiento", "direction", "moneda", "amountUsd",
            "pricingResult", "historicalSpread", "probability",
        ]
        self.assertEqual(expected, self.result["defaults"]["month"])
        self.assertEqual(expected, self.result["defaults"]["week"])
        self.assertNotIn("spread", self.result["columns"])

    def test_column_picker_adds_and_removes_optional_columns(self):
        picker = self.result["picker"]
        self.assertIn("rof", picker["afterAdd"])
        self.assertNotIn("moneda", picker["afterRemove"])
        self.assertIn("rof", picker["afterRemove"])

    def test_compact_date_keeps_full_accessible_value_and_dynamic_table_width(self):
        compact = self.result["compact"]
        self.assertEqual("03 Ago", compact["text"])
        self.assertEqual("2026-08-03", compact["dateTime"])
        self.assertEqual("Fecha Fecha completa 2026-08-03", compact["ariaLabel"])
        self.assertEqual("Fecha completa 2026-08-03", compact["title"])
        self.assertEqual("fixed", compact["tableLayout"])
        self.assertEqual(72, compact["dateHeaderWidth"])
        self.assertEqual(72, compact["dateCellWidth"])
        self.assertEqual(1300, compact["tableMinWidth"])  # +132 de Seguimiento
        self.assertEqual(72, compact["oneColumnTableMinWidth"])

    def test_month_is_rendered_by_default_without_day_button(self):
        rendered = self.result["rendered"]
        self.assertIn("Mes", rendered["buttonLabels"])
        self.assertIn("Semana", rendered["buttonLabels"])
        self.assertNotIn("Dia", rendered["buttonLabels"])
        self.assertNotIn("Día", rendered["buttonLabels"])
        self.assertIn("CalendarMonthGrid", rendered["renderedComponents"])
        self.assertNotIn("CalendarWeekAgenda", rendered["renderedComponents"])
        self.assertIn("CalendarColumnPicker", rendered["renderedComponents"])
        self.assertNotIn("CalendarColumnPicker", rendered["weekRenderedComponents"])


@unittest.skipUnless(shutil.which("node"), "Node is required for calendar data regressions")
class CalendarDataAdapterRuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync('web/data.js', 'utf8');

const calendarStart = source.indexOf('  function calendarRequestAnchor');
const calendarEnd = source.indexOf('  /* Pronóstico por día para UN cliente', calendarStart);
const savedStart = source.indexOf('  const CALENDAR_VIEWS_KEY');
const savedEnd = source.indexOf('  async function exportCalendar', savedStart);
if (calendarStart < 0 || calendarEnd < 0 || savedStart < 0 || savedEnd < 0) {
  throw new Error('No se encontraron los adaptadores de calendario');
}

const storage = new Map();
const context = {
  window: {KYO: {}},
  dataStore: {mode: 'uploaded'},
  localStorage: {
    getItem(key) { return storage.has(key) ? storage.get(key) : null; },
    setItem(key, value) { storage.set(key, String(value)); },
  },
  URLSearchParams,
  Date,
};
vm.createContext(context);
const extracted = source.slice(calendarStart, calendarEnd)
  + '\n' + source.slice(savedStart, savedEnd)
  + '\nthis.api={calendarRequestAnchor,loadFeaturedCalendar,simulatePricingBatch,getSavedCalendarViews,saveCalendarView};';
vm.runInContext(extracted, context);

(async () => {
  const calendarCalls = [];
  context.fetch = async url => {
    calendarCalls.push(String(url));
    return {ok: true, json: async () => ({ok: true, days: {}})};
  };
  const mayFirst = await context.api.loadFeaturedCalendar('month', '2026-05-02');
  const maySecond = await context.api.loadFeaturedCalendar('month', '2026-05-29');

  let calendarHttpError = '';
  let calendarHttpCalls = 0;
  context.fetch = async () => {
    calendarHttpCalls += 1;
    if (calendarHttpCalls === 1) {
      return {ok: false, status: 503, json: async () => ({ok: true, days: {poisoned: []}})};
    }
    return {ok: true, status: 200, json: async () => ({ok: true, days: {'2026-06-01': []}})};
  };
  try {
    await context.api.loadFeaturedCalendar('month', '2026-06-02');
  } catch (error) {
    calendarHttpError = error.message;
  }
  const calendarRetry = await context.api.loadFeaturedCalendar('month', '2026-06-18');
  let calendarAbortName = '';
  context.fetch = async () => {
    const error = new Error('aborted');
    error.name = 'AbortError';
    throw error;
  };
  try {
    await context.api.loadFeaturedCalendar('month', '2026-07-02');
  } catch (error) {
    calendarAbortName = error.name;
  }

  let calendarMalformedError = '';
  let calendarMalformedCalls = 0;
  context.fetch = async () => {
    calendarMalformedCalls += 1;
    if (calendarMalformedCalls === 1) {
      return {ok: true, status: 200, json: async () => ({ok: true, days: []})};
    }
    return {ok: true, status: 200, json: async () => ({ok: true, days: {'2026-09-01': []}})};
  };
  try {
    await context.api.loadFeaturedCalendar('month', '2026-09-02');
  } catch (error) {
    calendarMalformedError = error.message;
  }
  const calendarMalformedRetry = await context.api.loadFeaturedCalendar('month', '2026-09-18');

  const chunkSizes = [];
  const chunkIds = [];
  const validPricingResult = item => ({
    id: item.id,
    cu: String(item.cu == null ? '' : item.cu).trim(),
    conservative: 12,
    recommended: 14,
    aggressive: 16,
    benchmark: 13.5,
    recommendedProbability: 0.72,
    confidence: 0.8,
    benchmarkSource: 'cliente',
    acceptanceSource: 'ml',
  });
  context.fetch = async (_url, options) => {
    const items = JSON.parse(options.body).items;
    chunkSizes.push(items.length);
    chunkIds.push(items.map(item => item.id));
    return {
      ok: true,
      json: async () => ({ok: true, results: items.map(validPricingResult)}),
    };
  };
  const offers = Array.from({length: 1001}, (_, index) => ({id: 'offer-' + index, cu: 'CU-' + index}));
  const batch = await context.api.simulatePricingBatch(offers);

  let batchFailure = '';
  let failureCall = 0;
  context.fetch = async (_url, options) => {
    failureCall += 1;
    const items = JSON.parse(options.body).items;
    if (failureCall === 1) {
      return {ok: true, json: async () => ({ok: true, results: items.map(validPricingResult)})};
    }
    return {ok: false, json: async () => ({detail: 'pricing caído'})};
  };
  try {
    await context.api.simulatePricingBatch(offers.slice(0, 501));
  } catch (error) {
    batchFailure = error.message;
  }

  let malformedBatch = '';
  context.fetch = async (_url, options) => {
    const items = JSON.parse(options.body).items;
    return {ok: true, json: async () => ({ok: true, results: items.slice(0, -1).map(validPricingResult)})};
  };
  try {
    await context.api.simulatePricingBatch([{id: 'a', cu: 'CU-A'}, {id: 'b', cu: 'CU-B'}]);
  } catch (error) {
    malformedBatch = error.message;
  }

  const invalidContracts = {};
  const contractOffer = {id: 'contract', cu: 'CU-CONTRACT'};
  const invalidMutations = {
    missing: result => { delete result.benchmark; },
    string: result => { result.recommended = '14'; },
    nan: result => { result.confidence = NaN; },
    bounds: result => { result.recommendedProbability = 1.01; },
    order: result => { result.conservative = 15; },
    source: result => { result.acceptanceSource = ' '; },
    cu: result => { result.cu = 'OTRO-CU'; },
  };
  for (const [name, mutate] of Object.entries(invalidMutations)) {
    context.fetch = async () => {
      const result = validPricingResult(contractOffer);
      mutate(result);
      return {ok: true, json: async () => ({ok: true, results: [result]})};
    };
    try {
      await context.api.simulatePricingBatch([contractOffer]);
    } catch (error) {
      invalidContracts[name] = error.message;
    }
  }

  storage.set('kyo_calendar_views', JSON.stringify([{
    name: 'Legada', view: 'day', anchor: '2026-08-15',
    selectedDays: ['2026-08-03', '2026-09-01'],
    visibleColumns: {
      day: ['date', 'spread', 'name'],
      week: ['date', 'spread', 'rof'],
    },
  }]));
  const legacy = context.api.getSavedCalendarViews();
  const saved = context.api.saveCalendarView({
    name: 'Nueva', view: 'day', anchor: '2026-08-15',
    selectedDays: ['2026-08-04', '2026-08-03', '2026-08-04'],
    visibleColumns: {
      month: ['date', 'spread', 'cu'],
      week: ['spread', 'name'],
    },
  });

  process.stdout.write(JSON.stringify({
    cache: {
      calls: calendarCalls,
      sameObject: mayFirst === maySecond,
      cacheKeys: Object.keys(context.window.KYO.calendarCache || {}),
      httpError: calendarHttpError,
      httpCalls: calendarHttpCalls,
      retryClean: !!(calendarRetry.days && calendarRetry.days['2026-06-01']),
      abortName: calendarAbortName,
      malformedError: calendarMalformedError,
      malformedCalls: calendarMalformedCalls,
      malformedRetryClean: !!(calendarMalformedRetry.days && calendarMalformedRetry.days['2026-09-01']),
    },
    batch: {
      chunkSizes,
      orderedIds: batch.map(item => item.id),
      submittedIds: chunkIds.flat(),
      failure: batchFailure,
      failureCall,
      malformed: malformedBatch,
      invalidContracts,
    },
    saved: {legacy, saved},
  }));
})().catch(error => {
  process.stderr.write(error.stack || String(error));
  process.exit(1);
});
"""
        cls.result = _run_node(script)

    def test_month_cache_is_canonical_for_all_anchors_in_month(self):
        cache = self.result["cache"]
        self.assertEqual(1, len(cache["calls"]))
        self.assertIn("view=month", cache["calls"][0])
        self.assertIn("date=2026-05-01", cache["calls"][0])
        self.assertTrue(cache["sameObject"])
        self.assertIn("month:2026-05:uploaded", cache["cacheKeys"])

    def test_calendar_http_error_is_not_cached_and_next_call_retries(self):
        cache = self.result["cache"]
        self.assertEqual(2, cache["httpCalls"])
        self.assertIn("HTTP 503", cache["httpError"])
        self.assertTrue(cache["retryClean"])
        self.assertEqual("AbortError", cache["abortName"])

    def test_calendar_malformed_success_body_is_not_cached_and_retries(self):
        cache = self.result["cache"]
        self.assertEqual("Respuesta inválida del Calendario.", cache["malformedError"])
        self.assertEqual(2, cache["malformedCalls"])
        self.assertTrue(cache["malformedRetryClean"])

    def test_pricing_batch_chunks_at_500_and_preserves_order(self):
        batch = self.result["batch"]
        self.assertEqual([500, 500, 1], batch["chunkSizes"])
        self.assertEqual(batch["submittedIds"], batch["orderedIds"])
        self.assertEqual("offer-0", batch["orderedIds"][0])
        self.assertEqual("offer-1000", batch["orderedIds"][-1])

    def test_pricing_batch_failure_rejects_instead_of_returning_partial_ranges(self):
        batch = self.result["batch"]
        self.assertEqual(2, batch["failureCall"])
        self.assertEqual("pricing caído", batch["failure"])

    def test_pricing_batch_rejects_truncated_or_malformed_result_ids(self):
        self.assertEqual(
            "Respuesta incompleta o inválida del Cotizador.",
            self.result["batch"]["malformed"],
        )

    def test_pricing_batch_rejects_invalid_numeric_and_identity_contracts(self):
        invalid = self.result["batch"]["invalidContracts"]
        self.assertEqual(
            {"missing", "string", "nan", "bounds", "order", "source", "cu"},
            set(invalid),
        )
        self.assertEqual(
            {"Respuesta incompleta o inválida del Cotizador."},
            set(invalid.values()),
        )

    def test_saved_day_views_migrate_and_selected_days_persist_deduplicated(self):
        saved = self.result["saved"]
        self.assertEqual("month", saved["legacy"][0]["view"])
        self.assertEqual("month", saved["saved"][0]["view"])
        self.assertEqual(
            ["2026-08-03", "2026-08-04"],
            saved["saved"][0]["selectedDays"],
        )
        self.assertEqual(
            ["date", "name"], saved["legacy"][0]["visibleColumns"]["month"]
        )
        self.assertEqual(
            ["date", "rof"], saved["legacy"][0]["visibleColumns"]["week"]
        )
        self.assertNotIn("day", saved["legacy"][0]["visibleColumns"])
        self.assertEqual(
            ["date", "cu"], saved["saved"][0]["visibleColumns"]["month"]
        )
        self.assertEqual(
            ["name"], saved["saved"][0]["visibleColumns"]["week"]
        )


class CalendarStaticContractTest(unittest.TestCase):
    def test_selection_restore_is_validated_against_restored_month(self):
        self.assertIn("calValidateSelectedDays(v.selectedDays, nextAnchor)", CALENDAR)
        self.assertIn("selectionMonthRef.current !== nextMonth", CALENDAR)
        self.assertIn("setSelectedDays([calNearestBusinessDay(nextAnchor)])", CALENDAR)

    def test_month_detail_drives_filters_kpis_and_export(self):
        self.assertIn("calMonthFilteredRows(monthBase, selectedDays, anchor, filters)", CALENDAR)
        self.assertIn("rows={monthGridRows}", CALENDAR)
        self.assertIn('const currentRows = view === "week" ? weekAgendaRows : monthDetailRows;', CALENDAR)
        self.assertIn("buildCalendarExport({ view, rows: currentRows", CALENDAR)

    def test_clear_selection_and_column_picker_are_present_in_both_views(self):
        self.assertIn("onClick={() => setSelectedDays([])}", CALENDAR)
        self.assertIn(
            '<CalendarColumnPicker view={view}', CALENDAR
        )
        self.assertIn('id: "pricingResult", label: "Cotizador"', CALENDAR)
        self.assertIn("Spread historico / 3M", CALENDAR)
        self.assertIn("Restablecer principales", CALENDAR)

    def test_week_has_column_picker_and_day_row_merge_is_gone(self):
        self.assertIn("<CalendarColumnPicker view={view}", CALENDAR)
        self.assertIn('draggable="true"', CALENDAR)
        self.assertIn("Arrastra las columnas visibles", CALENDAR)
        self.assertNotIn("dayRowsByCu", CALENDAR)
        self.assertIn('role="link" tabIndex={0}', CALENDAR)

    def test_only_visual_ensemble_tag_was_removed(self):
        self.assertNotIn("LogReg + Gradient Boosting", CALENDAR)
        self.assertNotIn("LogReg+Gradient Boosting", CALENDAR)
        self.assertIn("GradientBoostingClassifier", FORECASTING)
        self.assertIn("return 0.5 * p_lr + 0.5 * p_gb", FORECASTING)
        self.assertIn('out["prob_gradient_boosting"] = p_gb', FORECASTING)


class CalendarExportApiTest(unittest.TestCase):
    def _sheet_names(self, view_marker):
        from io import BytesIO

        from fastapi.testclient import TestClient
        from openpyxl import load_workbook

        from kyo.bootstrap import app

        payload = {"headers": ["Fecha"], "rows": [["2026-08-03"]]}
        if view_marker is not None:
            payload["view"] = view_marker
        response = TestClient(app).post("/api/featured/export", json=payload)
        self.assertEqual(200, response.status_code)
        return load_workbook(BytesIO(response.content), read_only=True).sheetnames

    def test_export_defaults_and_legacy_day_use_month_sheet(self):
        self.assertEqual(["Calendario_Mes"], self._sheet_names(None))
        self.assertEqual(["Calendario_Mes"], self._sheet_names("day"))
        self.assertEqual(["Calendario_Mes"], self._sheet_names("unknown"))

    def test_week_export_uses_week_sheet(self):
        self.assertEqual(["Calendario_Semana"], self._sheet_names("week"))


if __name__ == "__main__":
    unittest.main()
