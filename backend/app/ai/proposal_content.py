"""Structured Gemini output and its editable five-section document representation."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from ..proposal_tables import table_lines
from ..schemas import Contract, GeneratedProposal, Metadata, Sections, Title, plain_text
from .presentation import clean_generated_text

Label = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=90),
    AfterValidator(plain_text),
]
Prose = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1800),
    AfterValidator(plain_text),
]
Week = Annotated[int, Field(ge=1, le=104)]


PAYMENT_TERMS = re.compile(
    r"\b(?:payment (?:schedule|terms|milestones)|invoicing (?:terms|schedule)|installments?|deposit|retainer)\b",
    re.IGNORECASE,
)
ASK_FOR_TERMS = re.compile(
    r"\b(?:add|draft|include|outline|propose|provide|show|suggest)\b", re.IGNORECASE
)
UNAGREED_TERMS = re.compile(
    r"\b(?:no|without|not yet|not been|unconfirmed|unspecified|tbd|to be agreed)\b",
    re.IGNORECASE,
)
SPECIFIED_TERMS = re.compile(
    r"(?:\d+(?:[.,]\d+)?\s*%|[$€£]\s*\d+|\b(?:due|invoiced|payable)\b)",
    re.IGNORECASE,
)


def include_payment_schedule(brief: str) -> bool:
    for sentence in re.split(r"[.!?;\n]+", brief):
        if UNAGREED_TERMS.search(sentence):
            continue
        if PAYMENT_TERMS.search(sentence) and (
            ASK_FOR_TERMS.search(sentence) or SPECIFIED_TERMS.search(sentence)
        ):
            return True
    return False


class Item(Contract):
    name: Label
    detail: Prose


class SuccessMeasure(Contract):
    measure: Label
    target_or_baseline: Prose
    verification: Prose


class ScopeContent(Contract):
    executive_summary: Prose
    client_context: Prose
    success_measures: list[SuccessMeasure] = Field(min_length=1, max_length=5)
    in_scope: list[Item] = Field(min_length=1, max_length=8)
    out_of_scope: list[Item] = Field(min_length=1, max_length=6)
    client_dependencies: list[Item] = Field(min_length=1, max_length=5)


class SolutionContent(Contract):
    recommendation: Prose
    components: list[Item] = Field(min_length=1, max_length=7)
    workflow: list[Item] = Field(min_length=1, max_length=6)
    tradeoffs: list[Item] = Field(min_length=1, max_length=4)


class DeliveryPhase(Contract):
    name: Label
    start_week: Week | None
    end_week: Week | None
    activities: Prose
    exit_gate: Prose

    @model_validator(mode="after")
    def check_week_range(self):
        if self.end_week is not None and (
            self.start_week is None or self.end_week < self.start_week
        ):
            raise ValueError("Phase week range is invalid")
        return self


class PlanContent(Contract):
    delivery_approach: Prose
    sequence: Literal["linear", "parallel", "conditional"]
    phases: list[DeliveryPhase] = Field(min_length=1, max_length=5)
    dependencies: list[Item] = Field(min_length=1, max_length=5)


class Checkpoint(Contract):
    timing: Label
    milestone: Label
    deliverables: Prose
    acceptance_criteria: Prose
    approver: Label


class CostItem(Contract):
    workstream: Label
    included_work: Prose
    amount_or_basis: Prose


class CommercialContent(Contract):
    budget_summary: Prose
    cost_breakdown: list[CostItem] = Field(min_length=1, max_length=8)
    payment_schedule: list[Item] = Field(max_length=5)
    exclusions_and_terms: Prose


class MilestoneContent(Contract):
    checkpoints: list[Checkpoint] = Field(min_length=1, max_length=8)
    commercial: CommercialContent


class RiskEntry(Contract):
    risk: Label
    early_signal: Prose
    impact: Prose
    response: Prose
    owner: Label


class RiskContent(Contract):
    risks: list[RiskEntry] = Field(min_length=1, max_length=7)
    next_steps: list[Item] = Field(min_length=1, max_length=6)
    acceptance: Prose


class DetailedProposal(Contract):
    title: Title
    metadata: Metadata
    scope: ScopeContent
    solutions: SolutionContent
    plan: PlanContent
    milestones: MilestoneContent
    risks: RiskContent

    @model_validator(mode="before")
    @classmethod
    def clean_presentation(cls, value):
        return clean_generated_text(value)

    @classmethod
    def provider_schema(cls) -> dict:
        # Gemini can reject large constrained schemas. Keep the shape on the wire and enforce
        # text lengths, row counts, and numeric bounds with Pydantic after decoding.
        def shape_only(schema: dict) -> dict:
            shape = {
                key: schema[key]
                for key in ("type", "required", "enum", "$ref")
                if key in schema
            }
            for key in ("properties", "$defs"):
                if key in schema:
                    shape[key] = {
                        name: shape_only(child) for name, child in schema[key].items()
                    }
            if "items" in schema:
                shape["items"] = shape_only(schema["items"])
            if "anyOf" in schema:
                shape["anyOf"] = [shape_only(child) for child in schema["anyOf"]]
            return shape

        return shape_only(cls.model_json_schema())

    def to_draft(self, *, show_payment_schedule: bool = False) -> GeneratedProposal:
        scope = self.scope
        solutions = self.solutions
        plan = self.plan
        milestones = self.milestones
        commercial = milestones.commercial
        risks = self.risks
        phase_names = [
            clean(phase.name).replace("[", "(").replace("]", ")")
            for phase in plan.phases
        ]
        is_diagram = (
            3 <= len(phase_names) <= 5
            and all(len(name) <= 32 for name in phase_names)
            and len({name.casefold() for name in phase_names}) == len(phase_names)
            and (
                plan.sequence == "linear"
                or (
                    plan.sequence == "parallel"
                    and all(phase.start_week is not None for phase in plan.phases)
                )
            )
        )
        phase_sections = []
        for number, (phase, name) in enumerate(
            zip(plan.phases, phase_names, strict=True), 1
        ):
            if is_diagram:
                phase_heading = f"Phase {number}: {name}"
                if phase.start_week is not None:
                    first, last = phase.start_week, phase.end_week
                    timing = (
                        f"Week {first}"
                        if last is None or first == last
                        else f"Weeks {first}-{last}"
                    )
                    phase_heading += f" [{timing}]"
            else:
                phase_heading = f"## {name}"
            phase_sections.append(
                f"{phase_heading}\n{clean(phase.activities)}\n\n**Exit gate:** {clean(phase.exit_gate)}"
            )

        payment = (
            compose(
                "Confirm these checkpoints as part of commercial approval.",
                table(
                    ["Payment checkpoint", "Trigger and terms"],
                    [[item.name, item.detail] for item in commercial.payment_schedule],
                ),
            )
            if show_payment_schedule and commercial.payment_schedule
            else "Payment milestones and invoicing terms are to be agreed before approval."
        )
        return GeneratedProposal(
            title=self.title,
            metadata=self.metadata,
            sections=Sections(
                scope=compose(
                    heading("Executive summary", clean(scope.executive_summary)),
                    heading("Client context", clean(scope.client_context)),
                    heading(
                        "Goals and success measures",
                        table(
                            ["Measure", "Target or baseline", "Verification"],
                            [
                                [
                                    item.measure,
                                    item.target_or_baseline,
                                    item.verification,
                                ]
                                for item in scope.success_measures
                            ],
                        ),
                    ),
                    heading("In scope", bullets(scope.in_scope)),
                    heading("Out of scope", bullets(scope.out_of_scope)),
                    heading(
                        "Client inputs and dependencies",
                        bullets(scope.client_dependencies),
                    ),
                ),
                solutions=compose(
                    heading("Recommended approach", clean(solutions.recommendation)),
                    heading("Solution components", bullets(solutions.components)),
                    heading(
                        "How the solution works",
                        table(
                            ["Step", "Action and handoff"],
                            [[item.name, item.detail] for item in solutions.workflow],
                        ),
                    ),
                    heading("Tradeoffs and decisions", bullets(solutions.tradeoffs)),
                ),
                plan=compose(
                    heading("Delivery approach", clean(plan.delivery_approach)),
                    *phase_sections,
                    heading("Dependencies and handover", bullets(plan.dependencies)),
                ),
                milestones=compose(
                    heading(
                        "Milestones and acceptance criteria",
                        table(
                            [
                                "Timing",
                                "Milestone",
                                "Deliverables",
                                "Acceptance criteria",
                                "Approver",
                            ],
                            [
                                [
                                    item.timing,
                                    item.milestone,
                                    item.deliverables,
                                    item.acceptance_criteria,
                                    item.approver,
                                ]
                                for item in milestones.checkpoints
                            ],
                        ),
                    ),
                    heading(
                        "Budget and cost breakdown",
                        compose(
                            clean(commercial.budget_summary),
                            table(
                                ["Workstream", "Included work", "Cost or basis"],
                                [
                                    [
                                        item.workstream,
                                        item.included_work,
                                        item.amount_or_basis,
                                    ]
                                    for item in commercial.cost_breakdown
                                ],
                            ),
                        ),
                    ),
                    heading("Payment schedule", payment),
                    heading(
                        "Commercial assumptions", clean(commercial.exclusions_and_terms)
                    ),
                ),
                risks=compose(
                    heading(
                        "Risk register",
                        table(
                            [
                                "Risk",
                                "Early signal",
                                "Impact",
                                "Mitigation or contingency",
                                "Owner",
                            ],
                            [
                                [
                                    item.risk,
                                    item.early_signal,
                                    item.impact,
                                    item.response,
                                    item.owner,
                                ]
                                for item in risks.risks
                            ],
                        ),
                    ),
                    heading("Next steps", bullets(risks.next_steps)),
                    heading("Proposal acceptance", clean(risks.acceptance)),
                ),
            ),
        )


def clean(text: str) -> str:
    return " ".join(text.split())


def compose(*blocks: str) -> str:
    return "\n\n".join(blocks)


def heading(label: str, content: str) -> str:
    return compose("## " + label, content)


def bullets(items: list[Item]) -> str:
    return "\n".join(
        f"- **{clean(item.name)}:** {clean(item.detail)}" for item in items
    )


def table(headers: list[str], rows: list[list[str]]) -> str:
    return "\n".join(
        table_lines([headers, *[[clean(cell) for cell in row] for row in rows]])
    )
