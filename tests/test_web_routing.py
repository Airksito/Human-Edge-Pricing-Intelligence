"""Executable/static regressions for the dependency-free hash router and URL state."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
HE = (ROOT / "web" / "HE.html").read_text(encoding="utf-8")
REPORTS = (ROOT / "web" / "reports.jsx").read_text(encoding="utf-8")
SIMULATOR = (ROOT / "web" / "simulator.jsx").read_text(encoding="utf-8")
OPERATIONS = (ROOT / "web" / "operations.jsx").read_text(encoding="utf-8")
CLIENT = (ROOT / "web" / "client.jsx").read_text(encoding="utf-8")
CALENDAR = (ROOT / "web" / "calendar.jsx").read_text(encoding="utf-8")
DATA = (ROOT / "web" / "data.js").read_text(encoding="utf-8")
SHELL = (ROOT / "web" / "shell.jsx").read_text(encoding="utf-8")
ACCOUNT = (ROOT / "web" / "account.jsx").read_text(encoding="utf-8")
DATASOURCES = (ROOT / "web" / "datasources.jsx").read_text(encoding="utf-8")
OPERATIONS_API = (ROOT / "kyo" / "operations" / "presentation" / "api.py").read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "Node is required for executable router regressions")
class HashRouterRuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = r"""
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync('web/HE.html', 'utf8');
const start = html.indexOf('    const ROUTE_VIEWS');
const end = html.indexOf('    /* Pantalla de carga', start);
const source = html.slice(start, end) + '\nthis.api={normalizeRoute,parseRoute,buildRouteHash};';
const ctx = {
  URLSearchParams,
  window: {location: {hash: ''}},
  history: {replaceState() {}},
  localStorage: {getItem() { return null; }},
};
vm.createContext(ctx); vm.runInContext(source, ctx);
const a = ctx.api;
const hash = route => route && a.buildRouteHash(route.view, route.params);
const parsed = value => { ctx.window.location.hash = value; return a.parseRoute(); };
console.log(JSON.stringify({
  market: hash(parsed('#/marketpulse?ignored=1')),
  operations: hash(parsed('#/operations?search=TK%201&junk=x')),
  invalid: parsed('#/definitely-not-a-route'),
  calendar: hash(parsed('#/calendar?view=year&date=2026-02-31&junk=x')),
  calendarBare: hash(parsed('#/calendar')),
  calendarDay: hash(parsed('#/calendar?view=day&date=2026-08-10')),
  calendarWeek: hash(parsed('#/calendar?view=week&date=2026-08-10')),
  calendarFeatured: hash(parsed('#/clients/featured')),
  agenda: hash(parsed('#/agenda/CU%2F1?date=2026-08-10&item=A-1&action=create&product=Forward&direction=Venta&currency=USD%2FPEN&volumeUSD=250000&spread=14.5&operationProbability=.73&source=calendar&junk=x')),
  agendaInvalid: hash(parsed('#/agenda?date=bad&action=edit&volumeUSD=-1&spread=0&operationProbability=1.2&junk=x')),
  client: hash(parsed('#/clients/CU%2F1?tab=notes&forecast=week&forecastDate=2026-07-13&junk=x')),
  quotes: hash(parsed('#/quotes?section=reports&tab=accepted&junk=x')),
  simulator: hash(parsed('#/simulator/CU%2F1?spread=14.5&product=Forward&volume=2500000&tipo=Venta&junk=x')),
  simulatorMulticurrency: hash(parsed('#/simulator/CU1?spread=10&product=Spot&tipo=Compra&volume=750000&currency=JPY&volumeDIV=119602683.98&volumeBasis=DIV&junk=x')),
  simulatorInvalid: hash(parsed('#/simulator/CU1?spread=-2&product=Swap&volume=nope')),
  report: hash(parsed('#/reports?target=t1&cutoff=2026-07-13&executive=Ana%20Mar%C3%ADa&run=1&junk=x')),
  intraday: hash(parsed('#/data?tab=intraday')),
  consolidation: hash(parsed('#/data?tab=consolidation')),
  calendarExport: hash(parsed('#/data?tab=calendar_export')),
}));
"""
        result = subprocess.run(
            ["node", "-e", script], cwd=ROOT, check=True,
            text=True, capture_output=True,
        )
        cls.routes = json.loads(result.stdout)

    def test_aliases_and_unknown_route(self):
        self.assertEqual("#/reports", self.routes["market"])
        self.assertEqual("#/quotes?section=operations&tab=all&search=TK+1", self.routes["operations"])
        self.assertIsNone(self.routes["invalid"])

    def test_allowlists_strip_invalid_and_unknown_params(self):
        self.assertRegex(self.routes["calendar"], r"^#/calendar\?view=month&date=\d{4}-\d{2}-\d{2}$")
        self.assertEqual("#/clients/CU%2F1?tab=notes&forecast=week&forecastDate=2026-07-13", self.routes["client"])
        self.assertEqual("#/quotes?section=reports&tab=accepted", self.routes["quotes"])
        self.assertEqual("#/simulator/CU%2F1?spread=14.5&product=Forward&tipo=Venta&volume=2500000", self.routes["simulator"])
        self.assertEqual(
            "#/simulator/CU1?spread=10&product=Spot&tipo=Compra&volume=750000&currency=JPY&volumeDIV=119602683.98&volumeBasis=DIV",
            self.routes["simulatorMulticurrency"],
        )
        self.assertEqual("#/simulator/CU1", self.routes["simulatorInvalid"])
        self.assertEqual("#/reports?target=t1&cutoff=2026-07-13&executive=Ana+Mar%C3%ADa&run=1", self.routes["report"])
        self.assertEqual("#/data?tab=intraday", self.routes["intraday"])
        self.assertEqual("#/data?tab=consolidation", self.routes["consolidation"])
        self.assertEqual("#/data?tab=calendar_export", self.routes["calendarExport"])
        self.assertEqual("#/agenda/CU%2F1?date=2026-08-10&item=A-1&action=create&product=Forward&direction=Venta&currency=USD%2FPEN&volumeUSD=250000&spread=14.5&operationProbability=0.73&source=calendar", self.routes["agenda"])
        self.assertEqual("#/agenda", self.routes["agendaInvalid"])

    def test_calendar_defaults_and_legacy_links_canonicalize_to_month(self):
        self.assertRegex(self.routes["calendarBare"], r"^#/calendar\?view=month&date=\d{4}-\d{2}-\d{2}$")
        self.assertEqual("#/calendar?view=month&date=2026-08-10", self.routes["calendarDay"])
        self.assertEqual("#/calendar?view=week&date=2026-08-10", self.routes["calendarWeek"])
        self.assertRegex(self.routes["calendarFeatured"], r"^#/calendar\?view=month&date=\d{4}-\d{2}-\d{2}$")


class HashRouterWiringTest(unittest.TestCase):
    def test_institutional_login_and_bank_specific_hierarchy_filters_are_wired(self):
        self.assertIn("<option>Banca Institucional</option>", HE)
        self.assertIn("<option>Banca Institucional</option>", ACCOUNT)
        self.assertIn('"Banca Institucional": [', DATA)
        for field in ("oficina", "cartera", "level2", "ejecutivo", "structure"):
            self.assertIn(f'key: "{field}"', DATA)
        self.assertIn("getBankHierarchyConfig", SHELL)
        self.assertIn("setActiveHierarchyFilter", SHELL)
        self.assertIn("hierarchyColumns.map", OPERATIONS)
        self.assertIn('"typology_group": typology_group', OPERATIONS_API)
        self.assertIn('"level3": level3', OPERATIONS_API)
        for bank in ("Banca Empresa", "Banca Corporativa", "Banca Institucional", "Banca Negocio", "Banca Inmobiliaria"):
            start = DATA.index(f'"{bank}": [')
            first_field = DATA.index('key: "', start)
            self.assertEqual('key: "trader"', DATA[first_field:first_field + len('key: "trader"')])

    def test_inmobiliaria_is_a_separate_profile_with_required_detail(self):
        self.assertIn("<option>Banca Inmobiliaria</option>", HE)
        self.assertIn("<option>Banca Inmobiliaria</option>", ACCOUNT)
        self.assertIn('"Banca Inmobiliaria": [', DATA)
        self.assertIn('key: "grupo_economico"', DATA)
        self.assertIn('key: "cliente_legal"', DATA)
        self.assertIn('Detalle de Banca Inmobiliaria requerido', HE)
        self.assertIn('handleExcelUpload(file, "banca_negocio_real_estate")', HE)
        self.assertIn('form.team !== "Banca Inmobiliaria" || realEstateDetailReady', HE)

    def test_data_tabs_allow_intraday_consolidation_and_calendar_export(self):
        self.assertIn(
            'data: { tab: ["transactions", "rejected", "intraday", "consolidation", "calendar_export"] }',
            HE,
        )

    def test_invalid_startup_and_runtime_replace_home(self):
        self.assertIn('if (window.location.hash) return parsed || { view: "home", params: {} };', HE)
        self.assertIn('const route = r || { view: "home", params: {} };', HE)
        self.assertIn('history.replaceState(null, "", canonical)', HE)

    def test_same_view_navigation_and_url_state_are_wired(self):
        self.assertIn('sameView: route.view === viewRef.current', HE)
        self.assertIn('<SimulatorView navigate={navigate} initialCU={viewParams.cu || ""} viewParams={viewParams} />', HE)
        for marker in (
            'navigate("account", { tab: tab.id })',
            'navigate("data", { tab: tab.id })',
            'navigate("settings", { tab: tab.id })',
        ):
            self.assertIn(marker, "\n".join((HE, *(p.read_text(encoding="utf-8") for p in (ROOT / "web").glob("*.jsx")))))
        self.assertIn(
            'navigate("calendar", { view: nextView === "week" ? "week" : "month", date: nextDate })',
            CALENDAR,
        )

    def test_report_run_guard_and_invalidation_markers(self):
        self.assertIn("const invalidateAnalysis = () =>", REPORTS)
        self.assertIn("requestIdRef.current += 1", REPORTS)
        self.assertIn("analyzeControllerRef.current?.abort()", REPORTS)
        self.assertIn('if (viewParams.run !== "1") autoRunRef.current = "";', REPORTS)
        self.assertIn("const runMatrixAnalysis =", REPORTS)
        self.assertIn('form.set("targets_json", JSON.stringify(matrixRows))', REPORTS)
        self.assertNotIn("new Date().toISOString().slice(0, 10)", REPORTS)

    def test_report_mutations_are_generation_guarded_and_non_active_delete_is_preserved(self):
        self.assertIn("uploadControllerRef.current?.abort()", REPORTS)
        self.assertIn("requestId !== uploadRequestIdRef.current", REPORTS)
        self.assertIn("targetsRef.current = [data.item, ...targetsRef.current.filter", REPORTS)
        self.assertIn("deleteRequestsRef.current.get(item.id)?.token !== operation.token", REPORTS)
        self.assertIn("const activeNow = reportsRouteRef.current.target === item.id", REPORTS)
        self.assertIn("setTargets(prev => prev.filter(row => row.id !== item.id))", REPORTS)
        self.assertIn("if (activeNow) {", REPORTS)
        self.assertIn("if (!window.confirm", REPORTS)
        self.assertIn("const sameRoute = reportsRouteRef.current.signature === routeSignature", REPORTS)
        self.assertIn("if (sameRoute) navigate", REPORTS)
        self.assertIn("ReportTargetsMatrix", REPORTS)
        self.assertIn('form.set("dimension", dimension)', REPORTS)

    def test_simulator_route_params_sync_and_drive_controls(self):
        self.assertIn(
            "[viewParams.cu, viewParams.product, viewParams.tipo, viewParams.spread, "
            "viewParams.volume, viewParams.currency, viewParams.volumeDIV, viewParams.volumeBasis]",
            SIMULATOR,
        )

    def test_consolidator_selects_banking_profile_and_channels(self):
        self.assertIn("CONSOLIDATION_CHANNELS", DATASOURCES)
        self.assertIn('form.append("channels", channel)', DATASOURCES)
        self.assertIn("Canales a procesar", DATASOURCES)
        self.assertIn("Banca / perfil", DATASOURCES)
        self.assertIn('value: "real_estate", label: "Banca Inmobiliaria"', DATASOURCES)
        self.assertIn('navigate("simulator", {', SIMULATOR)
        self.assertIn("routeSimulator({ product: value", SIMULATOR)
        self.assertIn('routeSimulator({ product: value, currency: "USD", volumeBasis: "USD" })', SIMULATOR)
        self.assertIn("onChange={value => routeSimulator({ spread: value })}", SIMULATOR)
        # El input de volumen sigue ruteando por routeSimulator, y además marca
        # la edición manual para que los defaults dinámicos no la pisen.
        self.assertIn("setVolumeUSD(Math.max(0, Number(e.target.value) || 0))", SIMULATOR)
        self.assertIn('setVolumeDIV(Math.max(0, Number(e.target.value) || 0))', SIMULATOR)
        self.assertIn('onChange={e => setUsdPenManual(e.target.value)}', SIMULATOR)
        self.assertNotIn('routeSimulator({ volume: Math.max(0, Number(e.target.value) || 0)', SIMULATOR)
        self.assertNotIn('routeSimulator({ volumeDIV: Math.max(0, Number(e.target.value) || 0)', SIMULATOR)
        self.assertIn("volumeEditedRef.current = true", SIMULATOR)
        self.assertIn("simControllerRef.current?.abort()", SIMULATOR)
        self.assertIn("const requestId = ++simRequestIdRef.current", SIMULATOR)
        self.assertIn("simIsLatestRequest(simMountedRef.current, requestId, simRequestIdRef.current", SIMULATOR)
        self.assertIn("signal: controller.signal", SIMULATOR)
        self.assertIn("routeSimulator({ tipo: value })", SIMULATOR)
        # El TC manual solo transforma los mismos bps; no invalida la curva.
        self.assertIn("onChange={e => setTcManual(e.target.value)}", SIMULATOR)
        self.assertIn("const [quoteReady, setQuoteReady]", SIMULATOR)
        self.assertIn("signature === lastQuotedSignatureRef.current", SIMULATOR)
        self.assertNotIn("!quoteReady && (", SIMULATOR)
        self.assertIn('"Cotizar cliente"', SIMULATOR)
        self.assertNotIn("Urgencia de ejecución", SIMULATOR)
        self.assertNotIn("setUrgency", SIMULATOR)

    def test_calendar_channel_column_and_he_comparison_charts_are_wired(self):
        self.assertIn('{ id: "canal", label: "Canal" }', CALENDAR)
        self.assertIn('"moneda", "amountUsd", "pricingResult", "historicalSpread", "probability"', CALENDAR)
        # v5: la columna Seguimiento entro a los principales y quien ya tenia
        # columnas guardadas no la veria sin subir la version de la llave.
        self.assertIn('"kyo_calendar_columns_v5:"', CALENDAR)
        self.assertIn('metric="rofPen"', SIMULATOR)
        self.assertIn('title="ROF mensual"', SIMULATOR)
        self.assertIn('gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))"', SIMULATOR)
        self.assertNotIn('strokeDasharray={yearIndex ? undefined : "6 4"}', SIMULATOR)
        self.assertNotIn('strokeDasharray={yearIndex ? undefined : "3 2"}', SIMULATOR)
        self.assertIn('strokeWidth="2.8" strokeLinecap="round"', SIMULATOR)

    def test_client_profile_currency_scope_and_fx_tab_are_wired(self):
        self.assertIn('label: "Divisas"', CLIENT)
        self.assertIn("function ClientFxAnalysis", CLIENT)
        self.assertIn("function ClientPairSelector", CLIENT)
        self.assertIn("clientActivityForPair(c, selectedPair)", CLIENT)
        self.assertIn("<ClientAnnualComparison activity={selectedActivity}", CLIENT)
        self.assertIn("<ClientPairOperations c={c} pair={pair}", CLIENT)
        self.assertIn("{act && <SimAnnualComparison activity={act} />}", SIMULATOR)

    def test_operations_search_and_fetch_are_latest_route_safe(self):
        self.assertIn('setSearch(initialSearch || "")', OPERATIONS)
        self.assertIn("setPage(0)", OPERATIONS)
        self.assertIn("const requestId = ++serverRequestIdRef.current", OPERATIONS)
        self.assertIn("requestId !== serverRequestIdRef.current", OPERATIONS)
        self.assertIn("controller.abort()", OPERATIONS)
        self.assertIn("{ signal: controller.signal }", OPERATIONS)

    def test_client_profile_is_keyed_and_async_sync_is_cancelled(self):
        self.assertIn("<ClientProfile key={c.cu}", HE)
        self.assertIn("let cancelled = false", CLIENT)
        self.assertIn("if (!cancelled) setQuotesSynced", CLIENT)
        self.assertIn("return () => { cancelled = true; };", CLIENT)

    def test_user_profile_updates_preserve_calendar_component_state(self):
        self.assertIn(
            'key={view === "calendar" ? dataVersion + ":" + view : dataVersion + ":" + userVersion + ":" + view}',
            HE,
        )
        self.assertIn('<Sidebar key={"side-" + userVersion}', HE)
        self.assertIn('<Topbar key={"top-" + userVersion}', HE)
        self.assertNotIn(
            '<main className="app-main" key={dataVersion + ":" + userVersion + ":" + view}',
            HE,
        )


if __name__ == "__main__":
    unittest.main()
