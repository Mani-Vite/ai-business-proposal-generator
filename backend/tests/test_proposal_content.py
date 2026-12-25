import unittest

from app.ai.proposal_content import DetailedProposal, include_payment_schedule
from app.exports.document import content_blocks, diagram_phases
from app.schemas import SECTION_HEADINGS, ChatReply
from pydantic import ValidationError


def booking_proposal():
    item = {
        "name": "Booking workflow",
        "detail": "Confirm class availability before accepting payment.",
    }
    return {
        "title": "Arts class booking portal",
        "metadata": {
            "client_name": "Example Arts Center",
            "budget": "$15,000",
            "timeline": "8 weeks",
        },
        "scope": {
            "executive_summary": "Move class registration online while retaining the existing website.",
            "client_context": "Staff currently register attendees by phone and in person.",
            "success_measures": [
                {
                    "measure": "Capacity accuracy",
                    "target_or_baseline": "No bookings above class capacity.",
                    "verification": "Attempt two simultaneous bookings for the last spot.",
                },
                {
                    "measure": "Confirmation delivery",
                    "target_or_baseline": "Receive one confirmation per paid booking.",
                    "verification": "Check mail delivery in staging.",
                },
            ],
            "in_scope": [item, item, item],
            "out_of_scope": [item, item],
            "client_dependencies": [item, item],
        },
        "solutions": {
            "recommendation": "Add a booking path to the existing website.",
            "components": [item, item, item],
            "workflow": [item, item],
            "tradeoffs": [item],
        },
        "plan": {
            "delivery_approach": "Proposed phases within the eight-week delivery window.",
            "sequence": "linear",
            "phases": [
                {
                    "name": name,
                    "start_week": start,
                    "end_week": end,
                    "activities": "Build and verify the agreed scope.",
                    "exit_gate": "Client approval.",
                }
                for name, start, end in [
                    ("Discovery", 1, 2),
                    ("Build", 3, 6),
                    ("Launch", 7, 8),
                ]
            ],
            "dependencies": [item],
        },
        "milestones": {
            "checkpoints": [
                {
                    "timing": f"Week {week}",
                    "milestone": name,
                    "deliverables": "Review package.",
                    "acceptance_criteria": "Client verifies the staged workflow.",
                    "approver": "Client sponsor",
                }
                for week, name in [
                    (2, "Scope approval"),
                    (6, "Staging acceptance"),
                    (8, "Go-live"),
                ]
            ],
            "commercial": {
                "budget_summary": "The client supplied a $15,000 ceiling.",
                "cost_breakdown": [
                    {
                        "workstream": name,
                        "included_work": "Delivery effort to be confirmed.",
                        "amount_or_basis": "Not yet allocated",
                    }
                    for name in ["Build", "Handover"]
                ],
                "payment_schedule": [],
                "exclusions_and_terms": "Confirm any third-party fees with the client before approval.",
            },
        },
        "risks": {
            "risks": [
                {
                    "risk": name,
                    "early_signal": "Unresolved during the staging review.",
                    "impact": "Launch delay.",
                    "response": "Escalate at the review and agree a fallback.",
                    "owner": "Delivery lead",
                }
                for name in ["Booking conflicts", "Gateway approval", "Staff training"]
            ],
            "next_steps": [item, item],
            "acceptance": "Confirm the scope and nominate the client approver to proceed to kickoff.",
        },
    }


class ProposalContentTests(unittest.TestCase):
    def test_structured_content_uses_the_existing_five_editable_sections(self):
        draft = DetailedProposal.model_validate(booking_proposal()).to_draft()
        sections = draft.sections.model_dump()
        self.assertEqual(list(sections), list(SECTION_HEADINGS))
        self.assertIn("## Executive summary", sections["scope"])
        self.assertIn("## Out of scope", sections["scope"])
        tables = [
            rows
            for kind, rows in content_blocks(sections["milestones"].splitlines())
            if kind == "table"
        ]
        self.assertEqual(tables[0][0][-2:], ["Acceptance criteria", "Approver"])
        self.assertEqual(len(tables), 2)
        self.assertIn("$15,000 ceiling", sections["milestones"])
        self.assertIn(
            "Payment milestones and invoicing terms are to be agreed",
            sections["milestones"],
        )
        self.assertIn("## Proposal acceptance", sections["risks"])
        self.assertEqual(
            [phase.start for phase in diagram_phases(sections["plan"].splitlines())],
            [1, 3, 7],
        )

    def test_generation_and_revisions_remove_emoji_sequences(self):
        content = booking_proposal()
        content["title"] = "Booking portal 🗓️"
        content["metadata"]["client_name"] = "Example Arts Center™ 🎨"
        content["scope"][
            "executive_summary"
        ] = "👩🏽‍💻 Build online booking — budget $15,000."
        content["plan"]["phases"][0]["name"] = "Discovery 1️⃣"
        content["milestones"]["checkpoints"][0]["approver"] = "Client sponsor ✅"

        draft = DetailedProposal.model_validate(content).to_draft()
        self.assertEqual(draft.title, "Booking portal")
        self.assertEqual(draft.metadata.client_name, "Example Arts Center™")
        self.assertIn("Build online booking — budget $15,000.", draft.sections.scope)
        self.assertEqual(
            diagram_phases(draft.sections.plan.splitlines())[0].label, "Discovery"
        )
        self.assertIn("Client sponsor", draft.sections.milestones)
        for emoji in ["👩🏽‍💻", "1️⃣", "✅", "\ufe0f"]:
            self.assertNotIn(emoji, draft.model_dump_json())

        reply = ChatReply(
            kind="suggestion",
            message="Updated milestones ✅",
            section_key="milestones",
            proposed_text="## Launch 🚀\n\n| Timing | Approver |\n| --- | --- |\n| Week 8 | Owner 🇺🇸 |",
        )
        self.assertNotIn("🚀", reply.proposed_text)
        self.assertNotIn("🇺🇸", reply.proposed_text)
        self.assertNotIn("✅", reply.message)
        (table,) = [
            value
            for kind, value in content_blocks(reply.proposed_text.splitlines())
            if kind == "table"
        ]
        self.assertEqual(table[-1], ["Week 8", "Owner"])

    def test_provider_schema_keeps_shape_with_local_limits(self):
        schema = DetailedProposal.provider_schema()
        self.assertEqual(
            set(schema["required"]), {"title", "metadata", *SECTION_HEADINGS}
        )
        checkpoint_list = schema["$defs"]["MilestoneContent"]["properties"][
            "checkpoints"
        ]
        self.assertEqual(checkpoint_list["type"], "array")
        self.assertNotIn("minItems", checkpoint_list)
        self.assertEqual(
            DetailedProposal.model_json_schema()["$defs"]["MilestoneContent"][
                "properties"
            ]["checkpoints"]["minItems"],
            1,
        )

    def test_generated_payment_terms_need_support_in_the_brief(self):
        brief = "The site takes online payments. No payment schedule has been agreed."
        self.assertFalse(include_payment_schedule(brief))
        self.assertTrue(
            include_payment_schedule(
                "Include a proposed payment schedule for discussion."
            )
        )
        self.assertTrue(include_payment_schedule("The deposit is 30% at signing."))
        candidate = booking_proposal()
        candidate["milestones"]["commercial"]["payment_schedule"] = [
            {"name": "Kickoff payment", "detail": "50% due before kickoff."},
        ]
        content = DetailedProposal.model_validate(candidate)
        self.assertNotIn("50% due", content.to_draft().sections.milestones)

    def test_sparse_output_cannot_omit_key_checkpoints(self):
        candidate = booking_proposal()
        candidate["milestones"]["checkpoints"].clear()
        with self.assertRaises(ValidationError):
            DetailedProposal.model_validate(candidate)

    def test_two_relevant_risks_are_accepted(self):
        candidate = booking_proposal()
        candidate["risks"]["risks"] = candidate["risks"]["risks"][:2]
        sections = DetailedProposal.model_validate(candidate).to_draft().sections
        self.assertIn("Gateway approval", sections.risks)

    def test_conditional_plan_does_not_create_a_linear_diagram(self):
        candidate = booking_proposal()
        candidate["plan"]["sequence"] = "conditional"
        sections = DetailedProposal.model_validate(candidate).to_draft().sections
        self.assertIn("## Discovery", sections.plan)
        self.assertEqual(diagram_phases(sections.plan.splitlines()), [])
