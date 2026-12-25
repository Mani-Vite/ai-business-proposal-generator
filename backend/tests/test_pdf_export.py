import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.ai.service import ProposalAI
from app.main import create_app
from fastapi.testclient import TestClient


class PdfExportTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict("os.environ", {"AI_MODE": "sample"}))
        sample = ProposalAI("sample", "", None)
        self.api = self.enterContext(
            TestClient(create_app(Path(directory) / "test.sqlite3", sample))
        )
        created = self.api.post(
            "/api/proposals", json={"prompt": "Draft a bakery website proposal."}
        )
        self.assertEqual(created.status_code, 201)
        self.url = f"/api/proposals/{created.json()['id']}"

    def export_with_changes(self, **changes):
        saved = self.api.patch(self.url, json={"revision": 1, **changes})
        self.assertEqual(saved.status_code, 200)
        return self.api.get(
            f"{self.url}/export",
            params={"format": "pdf", "revision": saved.json()["revision"]},
        )

    def test_english_with_accents_and_typographic_punctuation_exports(self):
        result = self.export_with_changes(
            title="Café website",
            budget="€15,000",
            sections={"scope": "The client’s website — with online ordering."},
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["content-type"], "application/pdf")
        self.assertTrue(result.content.startswith(b"%PDF-"))

    def test_unsupported_text_in_a_table_returns_a_section_specific_error(self):
        result = self.export_with_changes(
            sections={
                "milestones": "| Item | Owner |\n| --- | --- |\n| Launch | 東京 |",
            }
        )
        self.assertEqual(result.status_code, 422)
        self.assertEqual(
            result.json()["detail"],
            "PDF export currently supports English text only. Review “Milestones” for unsupported characters and try again.",
        )

    def test_unsupported_text_in_metadata_identifies_the_field(self):
        result = self.export_with_changes(client_name="नमस्ते")
        self.assertEqual(result.status_code, 422)
        self.assertIn("Review “Client”", result.json()["detail"])
