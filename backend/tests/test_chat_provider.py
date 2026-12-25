import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.ai.service import ProposalAI
from app.main import create_app
from app.schemas import ChatReply
from fastapi.testclient import TestClient
from google.genai import errors, types
from httpx import Response


def gemini_reply(payload):
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                finish_reason="STOP",
                content=types.Content(
                    role="model", parts=[types.Part(text=json.dumps(payload))]
                ),
            ),
        ]
    )


class ChatProviderTests(unittest.TestCase):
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
        self.ai = ProposalAI("live", "test-model", "test-key")
        self.enterContext(self.ai.client)
        self.api.app.state.ai = self.ai

    def chat(self):
        return self.api.post(
            f"{self.url}/chat",
            json={
                "message": "Clarify which risks need a contingency plan.",
                "revision": 1,
                "active_section": "risks",
            },
        )

    def test_feedback_with_edit_fields_retains_only_reviewed_advice(self):
        feedback = {
            "kind": "feedback",
            "message": "Have a fallback if the payment gateway approval slips.",
            "section_key": "risks",
            "proposed_text": "This field should not become an actionable edit.",
        }
        initial = self.api.get(self.url).json()
        with patch.object(
            type(self.ai.client.models),
            "generate_content",
            side_effect=[
                gemini_reply({"allowed": True}),
                gemini_reply(feedback),
                gemini_reply({"allowed": True}),
            ],
        ) as generate:
            response = self.chat()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNone(response.json()["section_key"])
        self.assertIsNone(response.json()["proposed_text"])
        reviewed = json.loads(generate.call_args.kwargs["contents"])["candidate"]
        self.assertIsNone(reviewed["proposed_text"])
        saved = self.api.get(self.url).json()
        self.assertEqual(saved["sections"], initial["sections"])
        self.assertEqual(saved["revision"], initial["revision"])
        self.assertEqual(saved["chat_messages"][-1]["content"], feedback["message"])

    def test_quota_and_outage_have_distinct_statuses_and_do_not_save_history(self):
        initial = self.api.get(self.url).json()
        for status, expected in [(429, 429), (503, 503), (504, 504), (403, 502)]:
            with self.subTest(status=status):
                upstream = Response(status, headers={"Retry-After": "17"})
                failure = errors.APIError(
                    status, {"error": {"message": "private provider error"}}, upstream
                )
                with patch.object(
                    type(self.ai.client.models), "generate_content", side_effect=failure
                ):
                    response = self.chat()
                self.assertEqual(response.status_code, expected, response.text)
                self.assertNotIn("private provider error", response.text)
                if status == 429:
                    self.assertEqual(response.headers["Retry-After"], "17")
                self.assertEqual(self.api.get(self.url).json(), initial)

    def test_milestone_alignment_retains_the_existing_approver(self):
        original = (
            "| Timing | Deliverable | Acceptance Criteria | Approver |\n"
            "| --- | --- | --- | --- |\n"
            "| Week 1 | Discovery | Scope agreed | Client lead |\n"
            "| Week 3 | Design | Prototype approved | Design lead |"
        )
        proposed = (
            "| Timing | Phase Alignment | Deliverable | Acceptance Criteria |\n"
            "| --- | --- | --- | --- |\n"
            "| Week 3 | Phase 2 | Design | Prototype approved |\n"
            "| Week 1 | Phase 1 | Discovery | Scope agreed |"
        )
        self.assertEqual(
            self.api.patch(
                self.url,
                json={
                    "revision": 1,
                    "sections": {"milestones": original},
                },
            ).status_code,
            200,
        )
        with patch.object(
            type(self.ai.client.models),
            "generate_content",
            side_effect=[
                gemini_reply({"allowed": True}),
                gemini_reply(
                    {
                        "kind": "suggestion",
                        "message": "Aligned milestones to project phases.",
                        "section_key": "milestones",
                        "proposed_text": proposed,
                    }
                ),
                gemini_reply({"allowed": True}),
            ],
        ) as generate:
            response = self.api.post(
                f"{self.url}/chat",
                json={
                    "revision": 2,
                    "message": "Connect milestones to implementation phases",
                    "active_section": "milestones",
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        revised = response.json()["proposed_text"]
        self.assertIn("Acceptance Criteria | Approver |", revised)
        self.assertIn(
            "| Week 3 | Phase 2 | Design | Prototype approved | Design lead |", revised
        )
        self.assertIn(
            "| Week 1 | Phase 1 | Discovery | Scope agreed | Client lead |", revised
        )
        self.assertEqual(
            json.loads(generate.call_args.kwargs["contents"])["candidate"][
                "proposed_text"
            ],
            revised,
        )
        self.assertEqual(
            self.api.get(self.url).json()["sections"]["milestones"], original
        )
        self.assertEqual(
            self.api.patch(
                self.url,
                json={
                    "revision": 2,
                    "sections": {"milestones": revised},
                },
            ).status_code,
            200,
        )
        self.assertEqual(
            self.api.get(self.url).json()["sections"]["milestones"], revised
        )

    def test_incomplete_suggestion_still_fails_validation(self):
        with self.assertRaises(ValueError):
            ChatReply(
                kind="suggestion",
                message="A revision",
                section_key="risks",
                proposed_text=None,
            )
