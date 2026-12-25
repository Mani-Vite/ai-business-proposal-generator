import json
import logging
import re
from typing import TypeVar

from google import genai
from google.genai import errors, types
from httpx import RequestError, TimeoutException
from pydantic import BaseModel, ValidationError

from ..schemas import (
    SECTION_HEADINGS,
    ChatReply,
    ChatRequest,
    GeneratedProposal,
    Metadata,
    Sections,
    SelectedChatReply,
)
from .guardrails import (
    OFF_TOPIC,
    PRIVATE_REQUEST,
    PolicyDecision,
    Refused,
    RequestBudget,
)
from .presentation import without_emoji
from .prompts import INPUT_POLICY, OUTPUT_REVIEW, PROPOSAL_CHAT, PROPOSAL_GENERATION
from .proposal_content import DetailedProposal, include_payment_schedule
from .table_edits import TableEditConflict, preserve_table_columns

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger("uvicorn.error")

PROPOSAL_CONTEXT = re.compile(
    r"\b(?:proposal|project|client|scope|budget|timeline|milestones?|deliverables?|"
    r"launch|redesign|migration|campaign|grant|pitch|funding|retailer|migrate|"
    r"website|inventory|kickoff)\b",
    re.IGNORECASE,
)
EDIT_REQUEST = re.compile(
    r"\b(?:shorten|revise|rewrite|edit|expand|improve|summarize|adjust|add|clarify|"
    r"remove|simplify|update|detail|make|change|refine|formal|professional|concise)\b",
    re.IGNORECASE,
)
SELECTED_SECTION_EDIT = re.compile(
    r"(?:shorten|expand|revise|rewrite|summarize|simplify)(?: (?:it|this|the text))?"
    r"|make (?:it|this) (?:shorter|clearer|more detailed|more professional|more concise|more specific)",
    re.IGNORECASE,
)
SECTION_WORDS = {
    "scope": r"\bscope\b",
    "solutions": r"\bsolutions?\b",
    "plan": r"\b(?:implementation|plan|timeline|phases?)\b",
    "milestones": r"\bmilestones?\b",
    "risks": r"\b(?:risks?|mitigations?)\b",
}


class ProviderUnavailable(Exception):
    def __init__(self, reason: str, retry_after: str | None = None):
        self.reason = reason
        self.retry_after = retry_after
        super().__init__(reason)


class ProposalAI:
    def __init__(self, mode: str, model: str, api_key: str | None):
        self.mode = mode
        self.model = model
        self._api_key = api_key if mode == "live" else None
        self.client = None
        if self._api_key:
            self.client = genai.Client(
                vertexai=False,
                api_key=self._api_key,
                http_options=types.HttpOptions(
                    timeout=30_000,
                    retry_options=types.HttpRetryOptions(
                        attempts=2,
                        initial_delay=1,
                        max_delay=2,
                        http_status_codes=[500, 502, 503, 504],
                    ),
                ),
            )
        self.budget = RequestBudget()

    def structured(
        self,
        instructions: str,
        payload: dict,
        schema: type[T],
        *,
        output_tokens: int = 5000,
        timeout_ms: int | None = None,
        response_schema: dict | None = None,
    ) -> T:
        if self.client is None:
            raise ProviderUnavailable("configuration")
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=json.dumps(payload, ensure_ascii=False),
                config=types.GenerateContentConfig(
                    system_instruction=instructions,
                    response_mime_type="application/json",
                    response_json_schema=(
                        response_schema
                        if response_schema is not None
                        else schema.model_json_schema()
                    ),
                    max_output_tokens=output_tokens,
                    http_options=(
                        types.HttpOptions(timeout=timeout_ms) if timeout_ms else None
                    ),
                ),
            )
            if response.prompt_feedback and response.prompt_feedback.block_reason:
                raise Refused
            if not response.candidates:
                logger.warning("Gemini returned no candidates for %s", schema.__name__)
                raise ProviderUnavailable("invalid_reply")
            reason = response.candidates[0].finish_reason
            if reason in {
                types.FinishReason.SAFETY,
                types.FinishReason.BLOCKLIST,
                types.FinishReason.PROHIBITED_CONTENT,
                types.FinishReason.SPII,
            }:
                raise Refused
            if reason != types.FinishReason.STOP or not response.text:
                logger.warning(
                    "Gemini response incomplete for %s (finish=%s)",
                    schema.__name__,
                    reason,
                )
                raise ProviderUnavailable("invalid_reply")
            return schema.model_validate_json(response.text, strict=True)
        except errors.APIError as exc:
            logger.warning(
                "Gemini API failed for %s (HTTP %s)", schema.__name__, exc.code
            )
            if exc.code == 429:
                retry_after = (
                    exc.response.headers.get("Retry-After")
                    if exc.response is not None
                    else None
                )
                raise ProviderUnavailable("quota", retry_after) from exc
            if exc.code in {408, 504}:
                raise ProviderUnavailable("timeout") from exc
            if exc.code >= 500:
                raise ProviderUnavailable("unavailable") from exc
            raise ProviderUnavailable("configuration") from exc
        except TimeoutException as exc:
            logger.warning("Gemini timed out for %s", schema.__name__)
            raise ProviderUnavailable("timeout") from exc
        except RequestError as exc:
            logger.warning(
                "Gemini transport failed for %s (%s)",
                schema.__name__,
                type(exc).__name__,
            )
            raise ProviderUnavailable("unavailable") from exc
        except ValidationError as exc:
            error_types = sorted(
                {error["type"] for error in exc.errors(include_input=False)}
            )
            logger.warning(
                "Gemini reply failed validation for %s (%s)",
                schema.__name__,
                ", ".join(error_types),
            )
            raise ProviderUnavailable("invalid_reply") from exc

    def check_request(self, text: str, task: str, *, selected: str | None = None):
        if PRIVATE_REQUEST.search(text) or OFF_TOPIC.search(text):
            raise Refused
        if self.mode == "live":
            decision = self.structured(
                INPUT_POLICY,
                {"task": task, "request": text, "selected_section": selected},
                PolicyDecision,
            )
            if not decision.allowed:
                raise Refused
        elif task == "generation":
            if not PROPOSAL_CONTEXT.search(text):
                raise Refused
        elif not (
            PROPOSAL_CONTEXT.search(text)
            or any(
                re.search(pattern, text, re.IGNORECASE)
                for pattern in SECTION_WORDS.values()
            )
            or selected
            and SELECTED_SECTION_EDIT.fullmatch(text.rstrip(".!?"))
        ):
            raise Refused

    def review(self, request: str, candidate: BaseModel):
        output = candidate.model_dump()
        serialized = candidate.model_dump_json()
        if PRIVATE_REQUEST.search(serialized) or (
            self._api_key and self._api_key in serialized
        ):
            raise Refused
        decision = self.structured(
            OUTPUT_REVIEW, {"request": request, "candidate": output}, PolicyDecision
        )
        if not decision.allowed:
            raise Refused

    def generate(self, prompt: str) -> GeneratedProposal:
        self.budget.consume()
        self.check_request(prompt, "generation")
        if self.mode == "sample":
            return GeneratedProposal(
                title="Sample Project Proposal",
                metadata=Metadata(),
                sections=Sections(
                    scope=f"Project brief: {without_emoji(prompt)}\n\nConfirm the deliverables and exclusions at kickoff.",
                    solutions="Review the current process and recommend an approach aligned with the project goals.",
                    plan=(
                        "Phase 1: Discovery\nConfirm the brief, constraints, and acceptance criteria.\n\n"
                        "Phase 2: First version\nBuild the agreed deliverables and review them with the client.\n\n"
                        "Phase 3: Handover\nResolve review findings, confirm acceptance, and transfer ownership."
                    ),
                    milestones="Approve the brief at kickoff. Review the first version before final acceptance.",
                    risks="Unclear requirements could delay delivery. Confirm scope and acceptance criteria early.",
                ),
            )
        content = self.structured(
            PROPOSAL_GENERATION,
            {"brief": prompt},
            DetailedProposal,
            output_tokens=9000,
            timeout_ms=75_000,
            response_schema=DetailedProposal.provider_schema(),
        )
        try:
            proposal = content.to_draft(
                show_payment_schedule=include_payment_schedule(prompt)
            )
        except ValidationError as exc:
            logger.warning("Structured proposal exceeded the document constraints")
            raise ProviderUnavailable("invalid_reply") from exc
        self.review(prompt, proposal)
        return proposal

    def chat(self, request: ChatRequest, proposal: dict) -> ChatReply:
        self.budget.consume()
        self.check_request(request.message, "chat", selected=request.active_section)
        sections = proposal["sections"] | request.current_sections
        if any(PRIVATE_REQUEST.search(text) for text in sections.values()):
            raise Refused
        if self.mode == "sample":
            return self.sample_chat(request, sections)
        reply = self.structured(
            PROPOSAL_CHAT,
            {
                "request": request.message,
                "selected_section": request.active_section,
                "selected_fragments": [part.text for part in request.selected_parts]
                or None,
                "proposal": {
                    key: proposal[key] for key in ("title", *Metadata.model_fields)
                },
                "sections": sections,
                "recent_messages": [
                    {"role": row["role"], "content": row["content"][:2000]}
                    for row in proposal["chat_messages"][-10:]
                ],
            },
            SelectedChatReply if request.selection else ChatReply,
        )
        if reply.kind == "refusal":
            raise Refused
        if reply.kind == "suggestion" and not request.selection:
            original = sections[reply.section_key]
            try:
                reply.proposed_text = preserve_table_columns(
                    original, reply.proposed_text, request.message
                )
            except TableEditConflict:
                reply = ChatReply(
                    kind="clarification",
                    message="The proposed edit would remove or rearrange existing table data in a way I could not match safely. Ask for a specific column or row change, or say which columns to replace.",
                    section_key=None,
                    proposed_text=None,
                )
        self.review(request.message, reply)
        return reply

    @staticmethod
    def sample_chat(request: ChatRequest, sections: dict) -> ChatReply:
        if request.selection:
            fragments = [part.text for part in request.selected_parts]
            fragments[-1] = (
                fragments[-1].rstrip(".!?") + ". Confirm the details with the client."
            )
            return ChatReply(
                kind="suggestion",
                message="Sample revision of the selected text.",
                section_key=request.active_section,
                proposed_text="\n".join(fragments),
            )
        targets = [
            key
            for key, pattern in SECTION_WORDS.items()
            if re.search(pattern, request.message, re.IGNORECASE)
        ]
        key = (
            targets[0]
            if len(targets) == 1
            else request.active_section if not targets else None
        )
        if key is None:
            return ChatReply(
                kind="clarification",
                message="Which proposal section should I review?",
                section_key=None,
                proposed_text=None,
            )
        if not EDIT_REQUEST.search(request.message):
            return ChatReply(
                kind="feedback",
                message=f"Review {SECTION_HEADINGS[key]} for specific, verifiable commitments.",
                section_key=None,
                proposed_text=None,
            )
        body = sections[key].strip()
        if (
            re.search(
                r"\b(?:shorten|concise|summarize)\b", request.message, re.IGNORECASE
            )
            and body
        ):
            body = re.split(r"(?<=[.!?])\s+|\n+", body, maxsplit=1)[0]
        else:
            additions = {
                "scope": "Confirm included deliverables and explicitly agree on exclusions.",
                "solutions": "Compare the recommended approach against the project goals before approval.",
                "plan": "Set a review checkpoint after discovery and before final delivery.",
                "milestones": "Confirm an owner and acceptance criteria for each milestone.",
                "risks": "Assign an owner to review security and compliance requirements before delivery.",
            }
            body = f"{body[:7600]}\n\n{additions[key]}".strip()
        return ChatReply(
            kind="suggestion",
            message=f"Sample revision for {SECTION_HEADINGS[key]}.",
            section_key=key,
            proposed_text=body,
        )
