import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .ai.guardrails import RateLimited
from .ai.service import ProposalAI, ProviderUnavailable
from .api.proposals import router
from .db import Database, MissingProposal, MissingVersion, StaleRevision
from .schemas import SECTION_HEADINGS, SECTION_SHORT_HEADINGS

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend"
TEMPLATES = Jinja2Templates(directory=FRONTEND / "templates")


def create_app(
    database_path: Path | None = None, ai: ProposalAI | None = None
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        load_dotenv(BACKEND / ".env")
        mode = os.getenv("AI_MODE", "sample")
        if mode not in {"sample", "live"}:
            raise ValueError("AI_MODE must be sample or live")
        app.state.db = Database(database_path or BACKEND / "data" / "proposals.sqlite3")
        try:
            app.state.db.initialize()
            app.state.ai = (
                ai
                if ai is not None
                else ProposalAI(
                    mode,
                    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
                    os.getenv("GEMINI_API_KEY"),
                )
            )
            try:
                yield
            finally:
                if ai is None and app.state.ai.client is not None:
                    app.state.ai.client.close()
        finally:
            app.state.db.close()

    app = FastAPI(title="AI Business Proposal Generator", lifespan=lifespan)
    app.include_router(router)
    app.mount("/static", StaticFiles(directory=FRONTEND / "static"), name="static")

    @app.get("/", include_in_schema=False)
    def home(request: Request):
        return TEMPLATES.TemplateResponse(
            request,
            "home.html",
            {"sample": request.app.state.ai.mode == "sample"},
        )

    @app.get("/workspace/{proposal_id}", include_in_schema=False)
    def workspace(request: Request, proposal_id: int):
        return TEMPLATES.TemplateResponse(
            request,
            "workspace.html",
            {
                "proposal_id": proposal_id,
                "headings": SECTION_HEADINGS,
                "short_headings": SECTION_SHORT_HEADINGS,
                "sample": request.app.state.ai.mode == "sample",
            },
        )

    @app.exception_handler(MissingProposal)
    async def missing(request: Request, exc: MissingProposal):
        return JSONResponse({"detail": "Proposal not found."}, status_code=404)

    @app.exception_handler(MissingVersion)
    async def missing_version(request: Request, exc: MissingVersion):
        return JSONResponse({"detail": "Version not found."}, status_code=404)

    @app.exception_handler(StaleRevision)
    async def stale(request: Request, exc: StaleRevision):
        return JSONResponse(
            {"detail": "The draft has changed. Review the latest saved version."},
            status_code=409,
        )

    @app.exception_handler(RateLimited)
    async def limited(request: Request, exc: RateLimited):
        return JSONResponse(
            {"detail": "Too many AI requests. Try again in a minute."},
            status_code=429,
            headers={"Retry-After": "60"},
        )

    @app.exception_handler(ProviderUnavailable)
    async def unavailable(request: Request, exc: ProviderUnavailable):
        status, detail = {
            "quota": (429, "Gemini reached a rate or quota limit. Try again later."),
            "timeout": (504, "Gemini took too long to respond. Try again."),
            "unavailable": (
                503,
                "Gemini is temporarily unavailable. Try again in a moment.",
            ),
            "configuration": (
                502,
                "Gemini could not accept the request. Check the API key and model settings.",
            ),
            "invalid_reply": (
                502,
                "Gemini returned an incomplete or invalid reply. Try again.",
            ),
        }[exc.reason]
        headers = {"Retry-After": exc.retry_after} if exc.retry_after else None
        return JSONResponse({"detail": detail}, status_code=status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        errors = [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        return JSONResponse({"detail": errors}, status_code=422)

    return app


app = create_app()
