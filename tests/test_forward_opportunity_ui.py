from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ForwardOpportunityUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = (ROOT / "web" / "client.jsx").read_text(encoding="utf-8")
        cls.simulator = (ROOT / "web" / "simulator.jsx").read_text(encoding="utf-8")
        cls.data = (ROOT / "web" / "data.js").read_text(encoding="utf-8")

    def test_banca_empresa_has_forward_column_and_filters(self):
        self.assertIn('label: "Oportunidad Forward"', self.client)
        self.assertIn('profile: "banca_empresa"', self.client)
        self.assertIn('option value="yes">Con oportunidad', self.client)
        self.assertIn('Compresión de spread (bps/mes)', self.client)
        self.assertIn('sort === "forward"', self.client)
        self.assertIn('dataMeta?.effective_schema', self.client)
        self.assertIn('col.profile === "banca_empresa" && bancaEmpresa', self.client)
        self.assertIn('const defaultRosterCols = rosterCols.filter(col => col.def).map(col => col.key);', self.client)

    def test_forward_card_lives_in_simulation_result(self):
        result_marker = self.simulator.index("Oportunidad comercial visible dentro del resultado")
        card_marker = self.simulator.index("<ForwardRecommendationCard", result_marker)
        live_picker = self.simulator.index("<LiveSpreadPicker", card_marker)
        self.assertLess(result_marker, card_marker)
        self.assertLess(card_marker, live_picker)

    def test_manual_execution_urgency_is_removed(self):
        self.assertNotIn("Urgencia de ejecución", self.simulator)
        self.assertNotIn("URGENCIES", self.simulator)
        self.assertNotIn("urgencyBoost", self.data)
        self.assertNotIn('label: "Urgencia de ejecución"', self.data)


if __name__ == "__main__":
    unittest.main()
