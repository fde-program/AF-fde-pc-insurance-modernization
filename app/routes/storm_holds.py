"""Holds on the storm review, and the storm lead's model switch (T33), behind the sign-in.

Who is acting comes from the sign-in cookie and the actor-bound form token, never from a typed
name. The rules (only an adjuster sets a hold, only the setter lifts it, only the technical
lead switches the model for every claim) live in app/storm_pipeline/holds.py; the service in
app/services/storm_holds.py checks the id is a storm claim, writes the desk's audit log and
re-queues a claim when its hold is lifted.
"""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import JSONResponse

from app.auth import require_actor, verify_csrf
from app.domain import Role
from app.services import storm_holds as service
from app.storm_pipeline import facts, holds
from app.storm_pipeline.config import STORE_PATH, Deps
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import storage

router = APIRouter(prefix="/storm")


def _places(request: Request) -> service.Places:
    state = request.app.state
    return service.Places(
        store=Store(getattr(state, "storm_store_path", STORE_PATH)),
        desk_db=state.settings.database_path,
        fixtures=getattr(state, "storm_fixtures", Deps().fixtures),
        runner_db=getattr(state, "storm_report_db", storage.STORM_DB),
    )


def _answer(result: holds.HoldResult) -> JSONResponse:
    return JSONResponse({"ok": result.ok, "message": result.message}, result.status)


def _signed_in(request: Request, csrf: str):
    actor = require_actor(request)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    return actor


@router.get("/claims/{submission}/hold")
def hold_view(request: Request, submission: str):
    """The hold, said plainly: held or not, who has to lift it, since when, and the reason."""
    actor = require_actor(request)
    if actor.role not in (Role.ADJUSTER, Role.TECHNICAL_LEAD):
        return JSONResponse({"ok": False, "message": "Adjusters and the storm lead only."}, 403)
    places = _places(request)
    if facts.report_for(facts.storm_files(places.fixtures), submission) is None:
        return JSONResponse({"ok": False, "message": f"{submission} is not a storm claim."}, 404)
    hold = places.store.active_hold(submission)
    line = holds.hold_line(hold) if hold else "not held"
    return JSONResponse(
        {
            "ok": True,
            "claim": submission,
            "held": hold is not None,
            "set_by": hold["set_by"] if hold else None,
            "set_at": hold["set_at"] if hold else None,
            "reason": hold["reason"] if hold else None,
            "line": line,
        }
    )


@router.post("/claims/{submission}/hold")
def set_hold(request: Request, submission: str, reason: str = Form(""), csrf: str = Form("")):
    actor = _signed_in(request, csrf)
    return _answer(service.set_hold(_places(request), actor, submission, reason))


@router.post("/claims/{submission}/release")
def release(request: Request, submission: str, csrf: str = Form("")):
    actor = _signed_in(request, csrf)
    return _answer(service.lift_hold(_places(request), actor, submission))


@router.post("/model")
def model_switch(request: Request, off: str = Form("1"), csrf: str = Form("")):
    actor = _signed_in(request, csrf)
    return _answer(service.switch_model(_places(request), actor, off == "1"))


@router.post("/sending")
def send_switch(request: Request, off: str = Form("1"), csrf: str = Form("")):
    actor = _signed_in(request, csrf)
    return _answer(service.switch_sending(_places(request), actor, off == "1"))
