"""Holds only the setter lifts, and the storm lead's "model off for every claim" switch (T33).

Who is acting is an app Actor from the sign-in (app/routes/storm_holds.py), never typed text.
Every set, lift, refused lift and switch goes in an append-only log in our own store.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain import Actor, Role
from app.storm_pipeline.store import Store, now

MODEL_SWITCH = "__model_switch__"  # the hold_log "claim" used for the all-claims model switch


@dataclass(frozen=True)
class HoldResult:
    ok: bool
    message: str


def set_hold(store: Store, actor: Actor, claim: str, reason: str) -> HoldResult:
    if actor.role != Role.ADJUSTER:
        return HoldResult(False, "Only an adjuster can hold a claim.")
    reason = (reason or "").strip()
    if not reason:
        return HoldResult(False, "A hold needs a reason.")
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM holds WHERE claim = ?", (claim,)).fetchone():
            c.execute("ROLLBACK")
            return HoldResult(False, f"{claim} is already held.")
        at = now()
        c.execute(
            "INSERT INTO holds (claim, set_by, reason, set_at) VALUES (?, ?, ?, ?)",
            (claim, actor.id, reason, at),
        )
        c.execute(
            "INSERT INTO hold_log (claim, action, actor, reason, at) VALUES (?, 'set', ?, ?, ?)",
            (claim, actor.id, reason, at),
        )
        c.execute("COMMIT")
    return HoldResult(True, f"{claim} is held. Only you can lift it.")


def lift_hold(store: Store, actor: Actor, claim: str) -> HoldResult:
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT set_by FROM holds WHERE claim = ?", (claim,)).fetchone()
        if row is None:
            c.execute("ROLLBACK")
            return HoldResult(False, f"{claim} has no hold.")
        at = now()
        if row["set_by"] != actor.id:
            c.execute(
                "INSERT INTO hold_log (claim, action, actor, reason, at)"
                " VALUES (?, 'lift_refused', ?, ?, ?)",
                (claim, actor.id, f"hold set by {row['set_by']}", at),
            )
            c.execute("COMMIT")
            return HoldResult(False, "Only the adjuster who set this hold can lift it.")
        c.execute("DELETE FROM holds WHERE claim = ?", (claim,))
        c.execute(
            "INSERT INTO hold_log (claim, action, actor, reason, at)"
            " VALUES (?, 'lift', ?, NULL, ?)",
            (claim, actor.id, at),
        )
        c.execute("COMMIT")
    return HoldResult(True, f"{claim} is no longer held. The next job runs in full.")


def switch_model(store: Store, actor: Actor, off: bool) -> HoldResult:
    if actor.role != Role.TECHNICAL_LEAD:
        return HoldResult(False, "Only the storm lead can switch the model for every claim.")
    with store.connect() as c:
        c.execute(
            "INSERT INTO hold_log (claim, action, actor, reason, at) VALUES (?, ?, ?, NULL, ?)",
            (MODEL_SWITCH, "model_off" if off else "model_on", actor.id, now()),
        )
    return HoldResult(True, "The model is off for every claim." if off else "The model is on.")


def model_switched_off(store: Store) -> bool:
    with store.connect() as c:
        row = c.execute(
            "SELECT action FROM hold_log WHERE claim = ? ORDER BY id DESC LIMIT 1",
            (MODEL_SWITCH,),
        ).fetchone()
    return bool(row and row["action"] == "model_off")
