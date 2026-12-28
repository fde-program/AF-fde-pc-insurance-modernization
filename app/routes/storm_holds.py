"""Holds on the storm review, and the storm lead's model switch (T33), behind the sign-in.

Who is acting comes from the sign-in cookie and the actor-bound form token, never from a typed
name. The rules (only an adjuster sets a hold, only the setter lifts it, only the technical
lead switches the model for every claim) live in app/storm_pipeline/holds.py, which logs each
attempt in the storm store's append-only hold log.
"""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import JSONResponse

from app.auth import require_actor, verify_csrf
from app.storm_pipeline import holds
from app.storm_pipeline.config import STORE_PATH
from app.storm_pipeline.store import Store

router = APIRouter(prefix="/storm")


def _store(request: Request) -> Store:
    return Store(getattr(request.app.state, "storm_store_path", STORE_PATH))


def _answer(result: holds.HoldResult) -> JSONResponse:
    return JSONResponse({"ok": result.ok, "message": result.message}, 200 if result.ok else 403)


def _signed_in(request: Request, csrf: str):
    actor = require_actor(request)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    return actor


@router.post("/claims/{submission}/hold")
def set_hold(request: Request, submission: str, reason: str = Form(""), csrf: str = Form("")):
    actor = _signed_in(request, csrf)
    return _answer(holds.set_hold(_store(request), actor, submission, reason))


@router.post("/claims/{submission}/release")
def release(request: Request, submission: str, csrf: str = Form("")):
    actor = _signed_in(request, csrf)
    return _answer(holds.lift_hold(_store(request), actor, submission))


@router.post("/model")
def model_switch(request: Request, off: str = Form("1"), csrf: str = Form("")):
    actor = _signed_in(request, csrf)
    return _answer(holds.switch_model(_store(request), actor, off == "1"))
