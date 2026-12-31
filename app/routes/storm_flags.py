"""T35: the adjuster's flag panel, reject-with-reason and question box, behind the sign-in.

Who is acting comes from the sign-in cookie and the actor-bound form token, never from a typed
name or the name ``report.py serve`` was started with. Only adjusters. The panel and the list
are plain code and never call a model. Rejecting a flag is a desk mutation: an audit row is
written in the desk's database first (ids and the action only, never the reason; a desk that
can't be written changes nothing, 503), then the client's ``report.reject`` keeps who, when and
why and sends the flag back to its step at most twice, then the outcome row.

The question box's model is ``app.state.storm_question_model``; ``create_app`` leaves it None,
so the box says the AI isn't available until one is set. Asking writes nothing.
"""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, Form, Request
from fastapi.responses import JSONResponse

from app.auth import require_actor, verify_csrf
from app.db import transaction
from app.domain import Actor, Role
from app.services.common import record_audit
from app.storm_pipeline import holds
from app.storm_pipeline import question_box as box
from app.storm_pipeline.config import STORE_PATH, Deps
from app.storm_pipeline.lookup import DeskUnavailable, claim_for_submission
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import report, storage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/storm")
ADJUSTERS_ONLY = "Only an adjuster can open, question or reject a flag."
NOT_A_STORM_CLAIM = "That isn't a storm claim."
NO_SUCH_FLAG = "That flag isn't on this claim."
DESK_BUSY = "The desk's database is busy; nothing was changed. Try again in a moment."


def _places(request: Request) -> box.Places:
    state = request.app.state
    return box.Places(
        fixtures=getattr(state, "storm_fixtures", Deps().fixtures),
        report_db=getattr(state, "storm_report_db", storage.STORM_DB),
        desk_db=state.settings.database_path,
        store_path=getattr(state, "storm_store_path", STORE_PATH),
    )


def _model_switched_off(request: Request) -> bool:
    path = _places(request).store_path
    if path is None:
        return False
    try:
        return holds.model_switched_off(Store(path))
    except Exception:  # noqa: BLE001 - a switch we can't read counts as off
        logger.warning("model_switch_unreadable")
        return True


def _not_found(submission: str, finding: str | None = None) -> JSONResponse:
    """Fixed words for a 404, never an exception's text (CodeQL: no error details to the page)."""
    if finding is None:
        return _no(NOT_A_STORM_CLAIM, 404)
    return _no(NO_SUCH_FLAG, 404)


def _no(message: str, status: int) -> JSONResponse:
    return JSONResponse({"ok": False, "message": message}, status)


def _adjuster(request: Request, csrf: str | None = None) -> Actor | JSONResponse:
    actor = require_actor(request)
    if csrf is not None:
        verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    if actor.role != Role.ADJUSTER:
        return _no(ADJUSTERS_ONLY, 403)
    return actor


def _audit(request: Request, actor: Actor, action: str, claim: str, details: dict) -> bool:
    try:
        with transaction(request.app.state.settings.database_path) as conn:
            record_audit(
                conn,
                actor_id=actor.id,
                action=action,
                entity_type="storm_review",
                entity_id=claim,
                details=details,
            )
    except sqlite3.Error:
        return False
    return True


@router.get("/claims/{submission}/flags")
def flag_list(request: Request, submission: str):
    actor = _adjuster(request)
    if isinstance(actor, JSONResponse):
        return actor
    try:
        return JSONResponse({"ok": True, **box.flags(_places(request), submission)})
    except box.NotAStormClaim:
        return _not_found(submission)


@router.get("/claims/{submission}/flags/{finding_id:path}")
def flag_panel(request: Request, submission: str, finding_id: str):
    actor = _adjuster(request)
    if isinstance(actor, JSONResponse):
        return actor
    try:
        return JSONResponse(
            {"ok": True, **box.flag_panel(_places(request), submission, finding_id)}
        )
    except LookupError as error:
        return _not_found(submission, None if isinstance(error, box.NotAStormClaim) else finding_id)


@router.post("/claims/{submission}/reject")
def reject_flag(
    request: Request,
    submission: str,
    finding: str = Form(""),
    reason: str = Form(""),
    csrf: str = Form(""),
):
    actor = _adjuster(request, csrf)
    if isinstance(actor, JSONResponse):
        return actor
    places = _places(request)
    try:
        box.flag_panel(places, submission, finding)
    except LookupError as error:
        return _not_found(submission, None if isinstance(error, box.NotAStormClaim) else finding)
    if not reason.strip():
        return _no("A rejection needs a reason the step can act on.", 422)
    try:
        if claim_for_submission(places.desk_db, submission).decided:
            return _no(f"{submission} is already decided; its flags stay as they are.", 409)
    except DeskUnavailable:
        return _no(DESK_BUSY, 503)
    if not _audit(request, actor, "storm.flag_reject_requested", submission, {"finding": finding}):
        return _no(DESK_BUSY, 503)
    sent = report.reject(submission, finding, reason, by=actor.id, db=places.report_db)
    details = {"finding": finding, "status": sent["status"], "returned": sent["returned"]}
    if not _audit(request, actor, "storm.flag_rejected", submission, details):
        # The rejection is saved, with who, when and why, in the page's own log; only the desk's
        # second audit line is missing. Say so plainly instead of a bare success (Codex, 30 Dec).
        logger.warning("storm_flag_reject_audit_missing claim=%s finding=%s", submission, finding)
        return JSONResponse(
            {
                "ok": True,
                **sent,
                "desk_audit": "missing",
                "message": "The rejection is saved with who, when and why. The desk's audit line"
                " for it couldn't be written; ask the desk team to add it.",
            },
            status_code=202,
        )
    return JSONResponse({"ok": True, **sent})


@router.post("/claims/{submission}/question")
def ask(request: Request, submission: str, question: str = Form(""), csrf: str = Form("")):
    actor = _adjuster(request, csrf)
    if isinstance(actor, JSONResponse):
        return actor
    try:
        question_box = box.QuestionBox(_places(request), submission, actor)
    except box.NotAStormClaim:
        return _not_found(submission)
    model = getattr(request.app.state, "storm_question_model", None)
    if model is not None and _model_switched_off(request):
        model = None  # the storm lead's switch (T33) covers the question box too
    answer = question_box.ask(model, question)
    return JSONResponse(
        {
            "ok": True,
            "claim": submission,
            "answer": answer.text,
            "sources": answer.sources,
            "tool_calls": answer.tool_calls,
            "withheld": answer.withheld,
            "available": answer.available,
        }
    )
