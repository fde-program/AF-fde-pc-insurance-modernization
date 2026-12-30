"""Holds only the setter lifts, and the storm lead's "model off for every claim" switch (T33).

Who is acting is an app Actor from the sign-in (app/routes/storm_holds.py), never typed text.
Every set, lift, refused lift and switch goes in an append-only log in our own store (holds in
hold_log, the switch in its own model_switch table). app/services/storm_holds.py checks the id is
a storm claim and writes the desk's audit_log.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain import Actor, Role
from app.storm_pipeline.store import Store, now


@dataclass(frozen=True)
class HoldResult:
    ok: bool
    message: str
    status: int = 200  # the HTTP answer: 403 role or setter, 404 unknown, 409 state, 422 input
    log_id: int | None = None  # the hold_log row a set or lift wrote


def set_hold(store: Store, actor: Actor, claim: str, reason: str) -> HoldResult:
    if actor.role != Role.ADJUSTER:
        return HoldResult(False, "Only an adjuster can hold a claim.", 403)
    reason = (reason or "").strip()
    if not reason:
        return HoldResult(False, "A hold needs a reason.", 422)
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM holds WHERE claim = ?", (claim,)).fetchone():
            c.execute("ROLLBACK")
            return HoldResult(False, f"{claim} is already held.", 409)
        at = now()
        c.execute(
            "INSERT INTO holds (claim, set_by, reason, set_at) VALUES (?, ?, ?, ?)",
            (claim, actor.id, reason, at),
        )
        log_id = c.execute(
            "INSERT INTO hold_log (claim, action, actor, reason, at) VALUES (?, 'set', ?, ?, ?)",
            (claim, actor.id, reason, at),
        ).lastrowid
        c.execute("COMMIT")
    return HoldResult(True, f"{claim} is held. Only you can lift it.", log_id=log_id)


def lift_hold(store: Store, actor: Actor, claim: str) -> HoldResult:
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT set_by FROM holds WHERE claim = ?", (claim,)).fetchone()
        if row is None:
            c.execute("ROLLBACK")
            return HoldResult(False, f"{claim} has no hold.", 409)
        at = now()
        if row["set_by"] != actor.id:
            c.execute(
                "INSERT INTO hold_log (claim, action, actor, reason, at)"
                " VALUES (?, 'lift_refused', ?, ?, ?)",
                (claim, actor.id, f"hold set by {row['set_by']}", at),
            )
            c.execute("COMMIT")
            return HoldResult(False, "Only the adjuster who set this hold can lift it.", 403)
        c.execute("DELETE FROM holds WHERE claim = ?", (claim,))
        log_id = c.execute(
            "INSERT INTO hold_log (claim, action, actor, reason, at)"
            " VALUES (?, 'lift', ?, NULL, ?)",
            (claim, actor.id, at),
        ).lastrowid
        c.execute("COMMIT")
    return HoldResult(True, f"{claim} is no longer held; it is checked again now.", log_id=log_id)


def switch_model(store: Store, actor: Actor, off: bool) -> HoldResult:
    if actor.role != Role.TECHNICAL_LEAD:
        return HoldResult(False, "Only the storm lead can switch the model for every claim.", 403)
    store.log_switch("model_off" if off else "model_on", actor.id)
    return HoldResult(True, "The model is off for every claim." if off else "The model is on.")


def model_switched_off(store: Store) -> bool:
    """The switch has its own table: no hold id, whatever its name, can change it."""
    log = store.switch_log()
    return bool(log and log[-1]["action"] == "model_off")


def switch_sending(store: Store, actor: Actor, off: bool) -> HoldResult:
    """T37: the storm lead turns requests to customers off (or on) for every claim."""
    if actor.role != Role.TECHNICAL_LEAD:
        return HoldResult(False, "Only the storm lead can switch sending for every claim.", 403)
    store.log_send_switch("sending_off" if off else "sending_on", actor.id)
    return HoldResult(
        True,
        "Requests to customers are off; they stay as drafts for the adjuster."
        if off
        else "Requests to customers are on, within the limits.",
    )


def hold_line(hold: dict) -> str:
    """T33, said plainly: held, who has to lift it (the adjuster who set it), when, and why."""
    who = hold["set_by"]
    return (
        f"held by {who} since {hold['set_at']}, reason: {hold['reason']}."
        f" Only {who}, the adjuster who set it, can lift it."
    )
