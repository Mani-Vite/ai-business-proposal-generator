import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.ai.service import ProposalAI
from app.main import create_app
from app.schemas import ChatReply
from fastapi.testclient import TestClient


class VersionsAndSelectionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "test.sqlite3"
        self.enterContext(patch.dict("os.environ", {"AI_MODE": "sample"}))
        self.app = create_app(self.path, ProposalAI("sample", "", None))
        self.client = self.enterContext(TestClient(self.app))
        self.url = self.create_proposal()

    def create_proposal(self):
        result = self.client.post(
            "/api/proposals", json={"prompt": "Draft a bakery website proposal."}
        )
        self.assertEqual(result.status_code, 201)
        return f"/api/proposals/{result.json()['id']}"

    def test_named_version_survives_restart_and_restore_keeps_a_backup(self):
        created = self.client.post(
            self.url + "/versions",
            json={"name": "Before client feedback", "revision": 1},
        )
        self.assertEqual(created.status_code, 201)
        version = created.json()
        saved = self.client.patch(
            self.url,
            json={
                "title": "Revised title",
                "revision": 1,
                "sections": {"scope": "Revised scope."},
            },
        )
        self.assertEqual(saved.status_code, 200)
        with TestClient(
            create_app(self.path, ProposalAI("sample", "", None))
        ) as reopened:
            endpoint = f"{self.url}/versions/{version['id']}"
            self.assertEqual(
                reopened.get(endpoint).json()["name"], "Before client feedback"
            )
            self.assertEqual(
                reopened.post(endpoint + "/restore", json={"revision": 1}).status_code,
                409,
            )
            self.assertEqual(len(reopened.get(self.url + "/versions").json()), 1)
            restored = reopened.post(endpoint + "/restore", json={"revision": 2}).json()
            self.assertEqual(restored["title"], "Sample Project Proposal")
            self.assertEqual(restored["revision"], 3)
            self.assertIn("Project brief:", restored["sections"]["scope"])
            backup = reopened.get(self.url + "/versions").json()[0]
            self.assertEqual(backup["source_revision"], 2)
            self.assertEqual(
                reopened.get(f"{self.url}/versions/{backup['id']}").json()["snapshot"][
                    "title"
                ],
                "Revised title",
            )
        other = self.create_proposal()
        self.assertEqual(
            self.client.get(f"{other}/versions/{version['id']}").status_code, 404
        )

    def test_selected_revision_changes_only_the_exact_occurrence(self):
        scope = "Café 🍞. Repeat this. Repeat this. Keep this."
        saved = self.client.patch(
            self.url, json={"revision": 1, "sections": {"scope": scope}}
        )
        self.assertEqual(saved.status_code, 200)
        text = "Repeat this."
        offset = scope.rindex(text)
        reply = ChatReply(
            kind="suggestion",
            message="Revised passage.",
            section_key="scope",
            proposed_text="The client reviews delivery.",
        )
        payload = {
            "revision": 2,
            "active_section": "scope",
            "message": "Make this more specific.",
            "selection": {"offset": offset, "text": text},
        }
        with patch.object(self.app.state.ai, "chat", return_value=reply) as chat:
            result = self.client.post(self.url + "/chat", json=payload)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(
                result.json()["proposed_text"],
                "Café 🍞. Repeat this. The client reviews delivery. Keep this.",
            )
            self.assertEqual(
                self.client.get(self.url).json()["sections"]["scope"], scope
            )
            payload["selection"]["offset"] += 1
            self.assertEqual(
                self.client.post(self.url + "/chat", json=payload).status_code, 409
            )
            self.assertEqual(chat.call_count, 1)

    def test_selection_across_heading_and_bullet_preserves_structure(self):
        scope = "## In scope\n\n- **Website redesign**: Update the site.\n- Retain the existing menu."
        saved = self.client.patch(
            self.url, json={"revision": 1, "sections": {"scope": scope}}
        )
        self.assertEqual(saved.status_code, 200)
        fragments = ["In scope", "Website redesign", ": Update the site."]
        payload = {
            "revision": 2,
            "active_section": "scope",
            "message": "Make this more specific.",
            "selection": {
                "parts": [
                    {"offset": scope.index(text), "text": text} for text in fragments
                ]
            },
        }
        reply = ChatReply(
            kind="suggestion",
            message="Revised passage.",
            section_key="scope",
            proposed_text="Included work\nMobile redesign\n: Refresh the mobile storefront.",
        )
        with patch.object(self.app.state.ai, "chat", return_value=reply):
            result = self.client.post(self.url + "/chat", json=payload)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(
                result.json()["proposed_text"],
                "## Included work\n\n- **Mobile redesign**: Refresh the mobile storefront.\n- Retain the existing menu.",
            )
            self.assertIn(
                "Selected text:\nIn scope", result.json()["chat_messages"][0]["content"]
            )
        wrong_shape = reply.model_copy(update={"proposed_text": "One line."})
        with patch.object(self.app.state.ai, "chat", return_value=wrong_shape):
            self.assertEqual(
                self.client.post(self.url + "/chat", json=payload).status_code, 422
            )
        self.assertEqual(len(self.client.get(self.url).json()["chat_messages"]), 2)
