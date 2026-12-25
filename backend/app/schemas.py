from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from .ai.presentation import clean_generated_text

SectionKey = Literal["scope", "solutions", "plan", "milestones", "risks"]
SECTION_HEADINGS: dict[SectionKey, str] = {
    "scope": "Project Scope",
    "solutions": "Proposed Solutions",
    "plan": "Implementation Plan",
    "milestones": "Milestones",
    "risks": "Risks & Mitigation",
}

SECTION_SHORT_HEADINGS: dict[SectionKey, str] = {
    "scope": "Scope",
    "solutions": "Solutions",
    "plan": "Plan",
    "milestones": "Milestones",
    "risks": "Risks",
}


def plain_text(value: str) -> str:
    if any(
        ord(char) < 32
        and char not in "\t\n\r"
        or ord(char) in (0xFFFE, 0xFFFF)
        or 0xD800 <= ord(char) <= 0xDFFF
        for char in value
    ):
        raise ValueError("Unsupported control character")
    return value


Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=180),
    AfterValidator(plain_text),
]
Detail = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=3000),
    AfterValidator(plain_text),
]
Body = Annotated[str, StringConstraints(max_length=8000), AfterValidator(plain_text)]
Prompt = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=8000),
    AfterValidator(plain_text),
]
Revision = Annotated[int, Field(ge=1, le=2**63 - 1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Metadata(Contract):
    client_name: Detail | None = None
    industry: Detail | None = None
    problem: Detail | None = None
    goals: Detail | None = None
    budget: Detail | None = None
    timeline: Detail | None = None


class Sections(Contract):
    scope: Body
    solutions: Body
    plan: Body
    milestones: Body
    risks: Body


class GeneratedProposal(Contract):
    title: Title
    metadata: Metadata
    sections: Sections

    @model_validator(mode="after")
    def require_content(self):
        if any(not text.strip() for text in self.sections.model_dump().values()):
            raise ValueError("Generated sections must contain text")
        return self


class GenerateRequest(Contract):
    prompt: Prompt


class SaveRequest(Metadata):
    revision: Revision
    title: Title | None = None
    sections: dict[SectionKey, Body] = Field(default_factory=dict)

    @model_validator(mode="after")
    def require_edit(self):
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Title cannot be null")
        if not self.sections and not self.model_fields_set.difference(
            {"revision", "sections"}
        ):
            raise ValueError("Supply at least one edit")
        return self


class SelectedPassage(Contract):
    offset: Annotated[int, Field(ge=0, le=8000)]
    text: Annotated[
        str,
        StringConstraints(min_length=1, max_length=2000),
        AfterValidator(plain_text),
    ]


class SelectedPassages(Contract):
    parts: list[SelectedPassage] = Field(min_length=2, max_length=30)


class VersionRequest(Contract):
    revision: Revision


class CreateVersionRequest(VersionRequest):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
        AfterValidator(plain_text),
    ]


class ChatRequest(Contract):
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        AfterValidator(plain_text),
    ]
    revision: Revision
    active_section: SectionKey | None = None
    current_sections: dict[SectionKey, Body] = Field(default_factory=dict)
    selection: SelectedPassage | SelectedPassages | None = None

    @property
    def selected_parts(self) -> list[SelectedPassage]:
        if isinstance(self.selection, SelectedPassages):
            return self.selection.parts
        return [self.selection] if self.selection else []

    @model_validator(mode="after")
    def require_selection_target(self):
        parts = self.selected_parts
        if not parts:
            return self
        if not self.active_section or sum(len(part.text) for part in parts) > 2000:
            raise ValueError("Select up to 2,000 characters in one proposal section")
        end = 0
        for part in parts:
            if (
                part.offset < end
                or not part.text.strip()
                or len(part.text.splitlines()) != 1
            ):
                raise ValueError(
                    "The selected text ranges must be ordered and cannot overlap"
                )
            end = part.offset + len(part.text)
        return self


class FollowUp(Contract):
    section_key: SectionKey
    prompt: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=140),
        AfterValidator(plain_text),
    ]


class ChatReply(Contract):
    kind: Literal["feedback", "clarification", "suggestion", "refusal"]
    message: Body
    section_key: SectionKey | None = Field(
        description="Target section for suggestions only. Use null otherwise."
    )
    proposed_text: Body | None = Field(
        description="Full replacement text for suggestions only. Use null otherwise."
    )
    follow_ups: list[FollowUp] = Field(default_factory=list, max_length=3)

    @model_validator(mode="before")
    @classmethod
    def clean_presentation(cls, value):
        return clean_generated_text(value)

    @model_validator(mode="after")
    def validate_reply(self):
        if not self.message.strip():
            raise ValueError("Reply is empty")
        if self.kind == "suggestion":
            if self.section_key is None or not (self.proposed_text or "").strip():
                raise ValueError("Suggestion requires a target and replacement")
        else:
            # Advice and clarification can never carry an actionable document edit.
            self.section_key = None
            self.proposed_text = None
        return self


class SelectedChatReply(ChatReply):
    proposed_text: Body | None = Field(
        description="One plain-text replacement per selected fragment, separated by line breaks, or null."
    )
