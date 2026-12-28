"""Storm review holds and the model switch as desk mutations (T33, fix round).

The rules (only an adjuster sets a hold, only the setter lifts it, only the technical lead
switches the model) live in app/storm_pipeline/holds.py. This service adds what a desk mutation
needs around them:

- the id must be a storm claim (in the storm reports): unknown ids get 404, and a claim the desk
  has already decided gets 409, so no made-up id can be held;
- every attempt writes a "..._requested" audit_log row in the desk's database first (if the desk
  can't be written, nothing changes: 503), then an outcome row; ids and the action only, never
  the hold reason. If the outcome row can't be written, hold_log notes `audit_pending`;
- a lift queues `lift:<hold_log id>` so the claim is checked again at once, since the events
  that came in during the hold stopped at the hold check.

The storm store and the desk are two databases, so there is no single transaction; writing the
requested row first means a hold or lift can never exist with no audit row at all.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.db import transaction
from app.domain import Actor
from app.services.common import record_audit
from app.storm_pipeline import facts, holds
from app.storm_pipeline.lookup import DeskUnavailable, claim_for_submission
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner


@dataclass(frozen=True)
class Places:
    store: Store
    desk_db: Path
    fixtures: Path
    runner_db: Path


def _audit(places: Places, actor: Actor, action: str, entity_id: str, details: dict) -> None:
    with transaction(places.desk_db) as conn:
        record_audit(
            conn,
            actor_id=actor.id,
            action=action,
            entity_type="storm_review",
            entity_id=entity_id,
            details=details,
        )


def _check_claim(places: Places, claim: str) -> holds.HoldResult | None:
    if facts.report_for(facts.storm_files(places.fixtures), claim) is None:
        return holds.HoldResult(False, f"{claim} is not a storm claim.", 404)
    try:
        found = claim_for_submission(places.desk_db, claim)
    except DeskUnavailable:
        return None  # holding stops work; it is safe even when the desk can't be read
    if found.decided:
        return holds.HoldResult(
            False, f"{claim} is already decided; there is nothing to hold.", 409
        )
    return None


DESK_BUSY = "The desk's database is busy; nothing was changed. Try again in a moment."


def _requested(places: Places, actor: Actor, action: str, entity_id: str, details: dict) -> bool:
    """The audit row comes first: if the desk can't be written, nothing changes (503)."""
    try:
        _audit(places, actor, f"{action}_requested", entity_id, details)
    except sqlite3.Error:
        return False
    return True


def _outcome(places: Places, actor: Actor, action: str, entity_id: str, details: dict) -> None:
    """The outcome row. If the desk goes busy between the two rows, the requested row is
    already there, and the missing outcome is noted in the storm store's hold log."""
    try:
        _audit(places, actor, action, entity_id, details)
    except sqlite3.Error:
        places.store.log_audit_pending(entity_id, action, actor.id)


def set_hold(places: Places, actor: Actor, claim: str, reason: str) -> holds.HoldResult:
    refused = _check_claim(places, claim)
    if refused:
        return refused
    if not (reason or "").strip():
        return holds.HoldResult(False, "A hold needs a reason.", 422)
    if not _requested(places, actor, "storm.hold_set", claim, {}):
        return holds.HoldResult(False, DESK_BUSY, 503)
    result = holds.set_hold(places.store, actor, claim, reason)
    _outcome(places, actor, "storm.hold_set", claim, {"ok": result.ok})
    return result


def lift_hold(places: Places, actor: Actor, claim: str) -> holds.HoldResult:
    if facts.report_for(facts.storm_files(places.fixtures), claim) is None:
        return holds.HoldResult(False, f"{claim} is not a storm claim.", 404)
    if not _requested(places, actor, "storm.hold_lift", claim, {}):
        return holds.HoldResult(False, DESK_BUSY, 503)
    result = holds.lift_hold(places.store, actor, claim)
    if result.ok:
        job_runner.enqueue(  # before the outcome row, so a busy desk can't skip the re-check
            claim, "lift", f"lift:{result.log_id}", {"hold_log": result.log_id}, places.runner_db
        )
        _outcome(places, actor, "storm.hold_lifted", claim, {"hold_log": result.log_id})
    elif result.status == 403:
        _outcome(places, actor, "storm.hold_lift_refused", claim, {})
    else:
        _outcome(places, actor, "storm.hold_lift_failed", claim, {"status": result.status})
    return result


def switch_model(places: Places, actor: Actor, off: bool) -> holds.HoldResult:
    model = "off" if off else "on"
    if not _requested(places, actor, "storm.model_switch", "all-claims", {"model": model}):
        return holds.HoldResult(False, DESK_BUSY, 503)
    result = holds.switch_model(places.store, actor, off)
    _outcome(places, actor, "storm.model_switch", "all-claims", {"ok": result.ok, "model": model})
    return result


def switch_sending(places: Places, actor: Actor, off: bool) -> holds.HoldResult:
    sending = "off" if off else "on"
    if not _requested(places, actor, "storm.send_switch", "all-claims", {"sending": sending}):
        return holds.HoldResult(False, DESK_BUSY, 503)
    result = holds.switch_sending(places.store, actor, off)
    details = {"ok": result.ok, "sending": sending}
    _outcome(places, actor, "storm.send_switch", "all-claims", details)
    return result
