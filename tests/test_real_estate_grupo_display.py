"""grupoEconomicoDisplay: cae al nombre legal del cliente cuando el Grupo
Económico del Excel de origen es el placeholder "0" (sin grupo asignado).
"""

from __future__ import annotations

import unittest

import pandas as pd

from kyo.operations.application import features, payload, profile
from kyo.operations.application.clean import normalize
from kyo.operations.domain.models import IngestResult


def _real_estate_group_df() -> pd.DataFrame:
    """Dos clientes Real Estate: uno con grupo económico real, otro con el
    placeholder "0" que el Excel de origen usa cuando no hay grupo asignado."""
    base = {
        "FECLABORAL": "2026-07-01", "Dia": 1, "Año": 2026, "Mes": 7,
        "AñoMes": 202607, "Semana": 27, "Día de sem": "Miércoles",
        "CANGEN": "BANCA NEGOCIO", "CANAL": "MD", "TIPO_OP": "Compra",
        "MONEDA": "USD", "PRODUCTO": "Forward", "FLAG": "REAL ESTATE",
    }
    rows = [
        {
            **base,
            "SECTORISTA": "Sectorista Inmobiliario",
            "CLIENTE": "Proyecto Uno S.A.C.",
            "GRUPO ECONOMICO": "Grupo Inmobiliario Demo",
            "CODUNICO": 70001,
            "NUM_DOC": "20999993101",
            "TICKET": "RE-10",
            "UTILIDAD": 300,
            "MONTO_USD": 100_000,
            "CODOPERACION": "OP-RE-10",
            "NUM_OP": "10010",
            "SPREAD": 15,
        },
        {
            **base,
            "SECTORISTA": "Sectorista Inmobiliario",
            "CLIENTE": "Proyecto Solo S.A.C.",
            "GRUPO ECONOMICO": "0",
            "CODUNICO": 70002,
            "NUM_DOC": "20999993102",
            "TICKET": "RE-11",
            "UTILIDAD": 280,
            "MONTO_USD": 90_000,
            "CODOPERACION": "OP-RE-11",
            "NUM_OP": "10011",
            "SPREAD": 14,
        },
    ]
    return pd.DataFrame(rows)


class GrupoEconomicoDisplayTest(unittest.TestCase):
    def setUp(self) -> None:
        source = _real_estate_group_df()
        clean_result = normalize(
            IngestResult(source, "real_estate.csv", row_count=len(source))
        )
        tx, clf = features.build(clean_result)
        prof = profile.score(clf)
        pl = payload.build("real_estate.csv", clean_result, tx, prof, {})
        self.clients = {c["cu"]: c for c in pl["clients"]}

    def test_client_with_real_group_keeps_group_name(self) -> None:
        c = self.clients["0000070001"]
        self.assertEqual("Grupo Inmobiliario Demo", c["grupo_economico"])
        self.assertEqual("Grupo Inmobiliario Demo", c["grupoEconomicoDisplay"])

    def test_client_with_placeholder_group_falls_back_to_legal_name(self) -> None:
        c = self.clients["0000070002"]
        self.assertEqual("0", c["grupo_economico"])
        self.assertEqual("Proyecto Solo S.A.C.", c["cliente_legal"])
        self.assertEqual("Proyecto Solo S.A.C.", c["grupoEconomicoDisplay"])


if __name__ == "__main__":
    unittest.main()
