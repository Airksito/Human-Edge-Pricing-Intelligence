from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLIENT = (ROOT / "web" / "client.jsx").read_text(encoding="utf-8")
DATA = (ROOT / "web" / "data.js").read_text(encoding="utf-8")
SHELL = (ROOT / "web" / "shell.jsx").read_text(encoding="utf-8")
OPERATIONS_API = (
    ROOT / "kyo" / "operations" / "presentation" / "api.py"
).read_text(encoding="utf-8")


class RealEstateRosterUiTest(unittest.TestCase):
    def test_real_estate_columns_are_profile_exclusive_and_visible(self):
        self.assertIn('profile: "real_estate"', CLIENT)
        self.assertIn('realEstate ? [...defaultRosterCols, "grupoEconomico", "clienteLegal"]', CLIENT)
        self.assertIn('col.profile === "real_estate" && realEstate', CLIENT)

    def test_roster_search_includes_group_and_legal_client_only_for_real_estate(self):
        self.assertIn("function rosterClientMatchesSearch", CLIENT)
        self.assertIn("if (realEstate) values.push(", CLIENT)
        self.assertIn("client?.grupoEconomicoDisplay", CLIENT)
        self.assertIn("client?.cliente_legal", CLIENT)
        self.assertIn("rosterClientMatchesSearch(c, q, realEstate)", CLIENT)
        self.assertIn("Buscar grupo, cliente/proyecto o CU", CLIENT)

    def test_real_estate_has_group_and_client_filters(self):
        self.assertIn('grupoEconomico: "", clienteLegal: ""', CLIENT)
        self.assertIn('value={f.grupoEconomico}', CLIENT)
        self.assertIn('value={f.clienteLegal}', CLIENT)
        self.assertIn('realEstateGroupFilterValue(c) === f.grupoEconomico', CLIENT)
        self.assertIn('String(c.cliente_legal || "") === f.clienteLegal', CLIENT)
        self.assertIn('Grupo Económico: ', CLIENT)
        self.assertIn('Cliente / Proyecto: ', CLIENT)

    def test_shared_profile_detection_accepts_user_and_schema_names(self):
        self.assertIn("function isRealEstateProfile", DATA)
        self.assertIn('normalized === "real estate"', DATA)
        self.assertIn('normalized === "banca negocio real estate"', DATA)
        self.assertIn('normalized === "banca inmobiliaria"', DATA)
        self.assertIn("dataMeta?.effective_schema", DATA)

    def test_column_picker_reorders_with_drag_in_every_profile(self):
        self.assertIn('draggable="true"', CLIENT)
        self.assertIn("reorderCol(draggedCol, col.key)", CLIENT)
        self.assertIn("Arrastra las columnas visibles", CLIENT)
        self.assertNotIn("moveCol(col.key", CLIENT)

    def test_global_and_operation_search_include_legal_client(self):
        self.assertIn("if (realEstate) fields.push", SHELL)
        self.assertIn("c.cliente_legal", SHELL)
        self.assertIn("c.grupoEconomicoDisplay", SHELL)
        self.assertIn('real_estate_schema = "banca_negocio_real_estate" in schema_values', OPERATIONS_API)
        self.assertIn('searchable.extend(["grupo_economico", "cliente_legal"])', OPERATIONS_API)


if __name__ == "__main__":
    unittest.main()
