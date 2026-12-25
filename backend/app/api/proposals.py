import re
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from fastapi.responses import JSONResponse

from ..ai.guardrails import REFUSAL, Refused
from ..exports.pdf import UnsupportedPdfText, render_pdf
from ..exports.word import render_word
from ..schemas import ChatRequest, GenerateRequest, Revision, SaveRequest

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


@router.post("/{proposal_id}/chat")
def chat(request: Request, proposal_id: ProposalId, data: ChatRequest):
    db = request.app.state.db
    proposal = db.read(proposal_id, data.revision, history=True)
    try:
        reply = request.app.state.ai.chat(data, proposal)
    except Refused:
        return {"kind": "refusal", "message": REFUSAL}
    transcript = reply.message
    if reply.proposed_text is not None:
        transcript += "\n\n" + reply.proposed_text
    messages = db.record_exchange(proposal_id, data.revision, data.message, transcript)
    return {**reply.model_dump(), "base_revision": data.revision, "chat_messages": messages}


@router.get("/{proposal_id}/export")
def export(request: Request, proposal_id: ProposalId, format: Literal["docx", "pdf"], revision: Revision):
    proposal = request.app.state.db.read(proposal_id, revision)
    if format == "docx":
        content = render_word(proposal)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        try:
            content = render_pdf(proposal)
        except UnsupportedPdfText as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        media_type = "application/pdf"
    name = re.sub(r'[^\w .-]', "-", proposal["title"]).strip(" .-")[:100] or "proposal"
    encoded_name = quote(f"{name}.{format}", safe="")
    return Response(content, media_type=media_type, headers={
        "Content-Disposition": f"attachment; filename=proposal.{format}; filename*=UTF-8''{encoded_name}",
        "Cache-Control": "no-store",
    })
