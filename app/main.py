from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import STATIC_DIR, TEMPLATES_DIR, Settings
from app.domain import ALLOWED_TRANSITIONS
from app.legacy.coverage import coverage_view
from app.legacy.fnol_v1 import FnolBridgeService
from app.modernization.claim_summary import (
    AiSettings,
    DailySpend,
    SummaryCache,
    build_model,
    enable_summary_log,
)
from app.modernization.llm_client import check_at_boot
from app.modernization.local_baseline import (
    TOOL_SPECS,
    DeterministicSummaryGateway,
    KeywordEvidenceRetriever,
)
from app.modernization.policy_search import build_policy_search
from app.repositories import Repositories
from app.routes import api, api_v1, web
from app.routes.context import page_context
from app.seed import seed_database
from app.services.claims import ClaimService
from app.services.evidence import EvidenceService

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; "
        "connect-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}


def when(value: str | None) -> str:
    """An ISO UTC timestamp as a readable date and time, e.g. "21 Dec 2026, 14:05 UTC"."""
    if not value:
        return ""
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)
    return f"{moment.day} {moment:%b %Y, %H:%M} UTC"


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if active_settings.seed_on_start:
            seed_database(active_settings.database_path)
        yield

    app = FastAPI(
        title="Juniper Vale Mutual Loss Desk",
        description="Policy, claim, and evidence operations for Juniper Vale Mutual.",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
    )
    repositories = Repositories(active_settings.database_path)
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["money"] = lambda value: f"${value:,.0f}"
    templates.env.filters["coverage"] = coverage_view
    templates.env.filters["when"] = when
    app.state.settings = active_settings
    app.state.repositories = repositories
    app.state.templates = templates
    app.state.claim_service = ClaimService(repositories)
    app.state.evidence_service = EvidenceService(repositories)
    app.state.fnol_bridge = FnolBridgeService(repositories, app.state.claim_service)
    app.state.model_gateway = DeterministicSummaryGateway()
    app.state.retriever = KeywordEvidenceRetriever(repositories)
    app.state.policy_search = build_policy_search()
    enable_summary_log()
    ai_settings = AiSettings.from_env()
    app.state.ai_settings = ai_settings
    # Day 5: a missing key is reported at boot, not three layers deep on the first request.
    # The desk still starts; summaries show "unavailable" until the key is set.
    for problem in check_at_boot(ai_settings.mode, ai_settings.model_id):
        logging.getLogger("loss_desk.ai").error("ai_config %s", problem)
    app.state.ai_model = build_model(ai_settings)  # None means the AI is switched off
    app.state.ai_spend = DailySpend(cap_usd=ai_settings.daily_cap_usd)
    app.state.ai_cache = SummaryCache()
    app.state.tool_specs = TOOL_SPECS
    app.state.allowed_transitions = ALLOWED_TRANSITIONS
    # Built on the first approval POST, never at start or on page load (needs the model key).
    app.state.claim_desk = None

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(web.router)
    app.include_router(api.router)
    app.include_router(api_v1.router)

    @app.middleware("http")
    async def secure_local_response(request: Request, call_next):
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers[header] = value
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        return templates.TemplateResponse(
            request,
            "error.html",
            page_context(
                request,
                title=f"{exc.status_code} request stopped",
                status_code=exc.status_code,
                detail=str(exc.detail),
            ),
            status_code=exc.status_code,
        )

    return app


app = create_app()
