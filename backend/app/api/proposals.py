import re
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..ai.guardrails import REFUSAL, Refused
from ..exports.pdf import UnsupportedPdfText, render_pdf
from ..exports.word import render_word
from ..schemas import (
    ChatRequest,
    CreateVersionRequest,
    GenerateRequest,
    Revision,
    SaveRequest,
    VersionRequest,
)

router = APIRouter(prefix="/api/proposals", tags=["proposals"])
ProposalId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.get("")
def recent(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=4)] = 4,
    all_drafts: bool = False,
):
    return request.app.state.db.recent(None if all_drafts else limit)


@router.post("", status_code=201)
def generate(request: Request, data: GenerateRequest):
    ai = request.app.state.ai
    try:
        proposal = ai.generate(data.prompt)
    except Refused:
        return JSONResponse({"kind": "refusal", "message": REFUSAL})
    record = request.app.state.db.create(data.prompt, proposal)
    return {**record, "sample": ai.mode == "sample"}


@router.get("/{proposal_id}")
def load(request: Request, proposal_id: ProposalId):
    return request.app.state.db.read(proposal_id, history=True)


@router.patch("/{proposal_id}")
def save(request: Request, proposal_id: ProposalId, data: SaveRequest):
    return request.app.state.db.save(proposal_id, data)


@router.get("/{proposal_id}/versions")
def versions(request: Request, proposal_id: ProposalId):
    return request.app.state.db.versions(proposal_id)


@router.post("/{proposal_id}/versions", status_code=201)
def create_version(
    request: Request, proposal_id: ProposalId, data: CreateVersionRequest
):
    return request.app.state.db.create_version(proposal_id, data.revision, data.name)


@router.get("/{proposal_id}/versions/{version_id}")
def read_version(request: Request, proposal_id: ProposalId, version_id: ProposalId):
    return request.app.state.db.read_version(proposal_id, version_id)


@router.post("/{proposal_id}/versions/{version_id}/restore")
def restore_version(
    request: Request,
    proposal_id: ProposalId,
    version_id: ProposalId,
    data: VersionRequest,
):
    return request.app.state.db.restore_version(proposal_id, version_id, data.revision)


@router.post("/{proposal_id}/chat")
def chat(request: Request, proposal_id: ProposalId, data: ChatRequest):
    db = request.app.state.db
    proposal = db.read(proposal_id, data.revision, history=True)
    parts = data.selected_parts
    if parts:
        section = proposal["sections"][data.active_section]
        if any(
            section[part.offset : part.offset + len(part.text)] != part.text
            for part in parts
        ) or (
            data.active_section in data.current_sections
            and data.current_sections[data.active_section] != section
        ):
            raise HTTPException(
                status_code=409,
                detail="The selected text changed. Select it again and retry.",
            )
    try:
        reply = request.app.state.ai.chat(data, proposal)
    except Refused:
        return {"kind": "refusal", "message": REFUSAL}
    transcript = reply.message
    payload = reply.model_dump()
    if reply.proposed_text is not None:
        transcript += "\n\n" + reply.proposed_text
        if parts:
            replacements = [
                line.strip() for line in reply.proposed_text.strip().splitlines()
            ]
            message = (
                "The reply could not fit in the selected text. Try a shorter revision."
            )
            if (
                reply.section_key != data.active_section
                or len(replacements) != len(parts)
                or any(
                    not text
                    or "**" in text
                    or re.match(r"^(?:##\s|\||-\s|Phase +\d+:)", text, re.IGNORECASE)
                    for text in replacements
                )
            ):
                raise HTTPException(status_code=422, detail=message)
            updated = section
            for part, replacement in reversed(
                list(zip(parts, replacements, strict=True))
            ):
                updated = (
                    updated[: part.offset]
                    + replacement
                    + updated[part.offset + len(part.text) :]
                )
            if len(updated) > 8000:
                raise HTTPException(status_code=422, detail=message)
            payload["proposed_text"] = updated
    message = data.message
    if parts:
        excerpt = section[parts[0].offset : parts[-1].offset + len(parts[-1].text)]
        excerpt = re.sub(
            r"^(?:## +|- )", "", excerpt.replace("**", ""), flags=re.MULTILINE
        )
        message += "\n\nSelected text:\n" + excerpt
    messages = db.record_exchange(proposal_id, data.revision, message, transcript)
    return {**payload, "base_revision": data.revision, "chat_messages": messages}


@router.get("/{proposal_id}/export")
def export(
    request: Request,
    proposal_id: ProposalId,
    format: Literal["docx", "pdf"],
    revision: Revision,
):
    proposal = request.app.state.db.read(proposal_id, revision)
    if format == "docx":
        content = render_word(proposal)
        media_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    else:
        try:
            content = render_pdf(proposal)
        except UnsupportedPdfText as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        media_type = "application/pdf"
    name = re.sub(r"[^\w .-]", "-", proposal["title"]).strip(" .-")[:100] or "proposal"
    encoded_name = quote(f"{name}.{format}", safe="")
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=proposal.{format}; filename*=UTF-8''{encoded_name}",
            "Cache-Control": "no-store",
        },
    )
