"""Storm review holds and the model switch as desk mutations (T33, fix round).

The rules (only an adjuster sets a hold, only the setter lifts it, only the technical lead
switches the model) live in app/storm_pipeline/holds.py. This service adds what a desk mutation
needs around them:

- the id must be a storm claim (in the storm reports): unknown ids get 404, and a claim the desk
  has already decided gets 409, so no made-up id can be held;
- every attempt that reaches a rule (set, lift, refused lift, switch) writes one audit_log row in
  the desk's database, with ids and the action only (never the hold reason);
- a lift queues `lift:<hold_log id>` so the claim is checked again at once, since the events
  that came in during the hold stopped at the hold check.

The storm store and the desk are two databases, so the audit row is written right after the
storm store commits, not in the same transaction.
"""

from __future__ import annotations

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


def set_hold(places: Places, actor: Actor, claim: str, reason: str) -> holds.HoldResult:
    refused = _check_claim(places, claim)
    if refused:
        return refused
    result = holds.set_hold(places.store, actor, claim, reason)
    if result.status != 422:
        _audit(places, actor, "storm.hold_set", claim, {"ok": result.ok})
    return result


def lift_hold(places: Places, actor: Actor, claim: str) -> holds.HoldResult:
    if facts.report_for(facts.storm_files(places.fixtures), claim) is None:
        return holds.HoldResult(False, f"{claim} is not a storm claim.", 404)
    result = holds.lift_hold(places.store, actor, claim)
    if result.ok:
        _audit(places, actor, "storm.hold_lifted", claim, {"hold_log": result.log_id})
        job_runner.enqueue(
            claim, "lift", f"lift:{result.log_id}", {"hold_log": result.log_id}, places.runner_db
        )
    elif result.status == 403:
        _audit(places, actor, "storm.hold_lift_refused", claim, {})
    return result


def switch_model(places: Places, actor: Actor, off: bool) -> holds.HoldResult:
    result = holds.switch_model(places.store, actor, off)
    _audit(
        places,
        actor,
        "storm.model_switch",
        "all-claims",
        {"ok": result.ok, "model": "off" if off else "on"},
    )
    return result
