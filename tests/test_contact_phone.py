"""Numero de contacto: normalizacion compartida y persistencia por CU."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from kyo.bootstrap import app
from kyo.shared.domain.contact import InvalidPhone, normalize_phone
from kyo.shared.infrastructure import database


class PhoneNormalizationTest(unittest.TestCase):
    def test_common_peruvian_formats_are_preserved_verbatim(self) -> None:
        for value in ("+51 987 654 321", "(01) 611-2000", "987654321", "01-611.2000"):
            self.assertEqual(value, normalize_phone(value))

    def test_blank_is_absence_not_an_error(self) -> None:
        self.assertIsNone(normalize_phone(None))
        self.assertIsNone(normalize_phone("   "))

    def test_text_and_too_few_digits_are_rejected(self) -> None:
        for value in ("abc", "12345", "anexo 5", "+"):
            with self.assertRaises(InvalidPhone):
                normalize_phone(value)


class PhonePersistenceTest(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        database.connect(Path(self._dir.name) / "phone.db")
        self.client = TestClient(app)

    def tearDown(self) -> None:
        database.close()
        self._dir.cleanup()

    def test_agenda_contact_round_trips_its_phone(self) -> None:
        created = self.client.post("/api/agenda/contacts", json={
            "ownerId": "trader-1", "scope": "client", "cu": "0000000123",
            "name": "Carlos", "phone": "+51 987 654 321",
        })
        self.assertEqual(201, created.status_code, created.text)
        contact = created.json()["contact"]
        self.assertEqual("+51 987 654 321", contact["phone"])

        listed = self.client.get(
            "/api/agenda/contacts", params={"ownerId": "trader-1", "cu": "0000000123"}
        )
        self.assertEqual("+51 987 654 321", listed.json()["contacts"][0]["phone"])

        rejected = self.client.patch(
            f"/api/agenda/contacts/{contact['id']}",
            json={"ownerId": "trader-1", "phone": "sin numero"},
        )
        self.assertEqual(400, rejected.status_code)

    def test_a_phone_only_contact_is_valid(self) -> None:
        response = self.client.post("/api/agenda/contacts", json={
            "ownerId": "trader-1", "scope": "bank", "phone": "987654321",
        })
        self.assertEqual(201, response.status_code, response.text)

    def test_client_override_stores_the_phone_and_keeps_it_on_later_edits(self) -> None:
        saved = self.client.post(
            "/api/clients/override", json={"cu": "CU-1", "phone": "987654321"}
        )
        self.assertEqual(200, saved.status_code, saved.text)
        self.assertEqual("987654321", saved.json()["override"]["phone"])

        renamed = self.client.post(
            "/api/clients/override", json={"cu": "CU-1", "name": "Cliente Uno"}
        )
        self.assertEqual("987654321", renamed.json()["override"]["phone"])

        invalid = self.client.post("/api/clients/override", json={"cu": "CU-1", "phone": "abc"})
        self.assertEqual(400, invalid.status_code)


if __name__ == "__main__":
    unittest.main()
