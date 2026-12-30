from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.auth import NotYourRole
from app.config import STATIC_DIR, TEMPLATES_DIR, Settings
from app.display import audit_details, plain, when, words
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
from app.modernization.evidence_search import ConceptEvidenceRetriever
from app.modernization.llm_client import check_at_boot
from app.modernization.local_baseline import TOOL_SPECS, DeterministicSummaryGateway
from app.modernization.policy_search import build_policy_search
from app.repositories import Repositories
from app.routes import api, api_v1, storm_flags, storm_holds, web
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


class DropQueryFromAccessLog(logging.Filter):
    """The web server's access log keeps the path, never the query string.

    Search boxes (claim notes, the claim and policy lists, the retrieval API) send what was typed
    in the URL, and that can hold a name or a phone number. The log line keeps method, path and
    status, which is all operations need.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def quiet_access_log() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, DropQueryFromAccessLog) for f in access.filters):
        access.addFilter(DropQueryFromAccessLog())


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or Settings.from_env()
    quiet_access_log()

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
    templates.env.filters["words"] = words
    templates.env.filters["plain"] = plain
    templates.env.filters["audit_details"] = audit_details
    app.state.settings = active_settings
    app.state.repositories = repositories
    app.state.templates = templates
    app.state.claim_service = ClaimService(repositories)
    app.state.evidence_service = EvidenceService(repositories)
    app.state.fnol_bridge = FnolBridgeService(repositories, app.state.claim_service)
    app.state.model_gateway = DeterministicSummaryGateway()
    # T4: the claim page's note search. Local only; KeywordEvidenceRetriever stays as the
    # baseline it is measured against (scripts/evaluate_evidence_search.py).
    app.state.retriever = ConceptEvidenceRetriever(repositories)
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
    # T35: the question box's model. None until one is set: the box says the AI is off and
    # the flag panel still works. Nothing here builds a model or reads a key.
    app.state.storm_question_model = None

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(web.router)
    app.include_router(api.router)
    app.include_router(api_v1.router)
    app.include_router(storm_holds.router)
    app.include_router(storm_flags.router)

    @app.middleware("http")
    async def secure_local_response(request: Request, call_next):
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers[header] = value
        return response

    # Starlette's own exception too: a mistyped address gets the desk's error page, not raw JSON.
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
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
                role_page=isinstance(exc, NotYourRole),
            ),
            status_code=exc.status_code,
        )

    return app


app = create_app()
