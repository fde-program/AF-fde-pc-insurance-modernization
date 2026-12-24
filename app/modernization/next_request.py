"""The next-request assistant: one read-only entry point (tickets T16 and T17).

It checks who is asking, reads one claim, finds what's missing (T14), drafts the note (T15)
and lists exactly what it read (T16). It has no way to change anything: there is no write
call here, and the set of things it may read is fixed in code (T17).

Who is asking always comes from the sign-in (the caller passes the signed-in actor id); it is
never taken from the model, a prompt or a request field.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from app.domain import Permission, can
from app.legacy.coverage import UnknownCoverageShape, coverage_view
from app.modernization.claim_summary import SummaryModel
from app.modernization.missing_item import GapCheck, find_missing
from app.modernization.next_step_note import NoteDraft, draft_note
from app.repositories import Repositories

# The one permission the assistant uses. It never asks for, or is given, any other.
NEEDS = Permission.VIEW_CLAIM
# Same words for "not allowed" and "no such claim", so a refusal reveals nothing.
REFUSED = "That claim isn't available to you."
UNREADABLE = "The desk can't read this claim right now. Try again in a minute."


@dataclass(frozen=True, slots=True)
class LookedAt:
    """One record the assistant read. Built from what the code read, not from the model."""

    kind: str  # "Claim status" | "Evidence" | "Coverage"
    ref: str  # claim or evidence number, or coverage line label
    detail: str
    date: str = ""
    link: str = ""


@dataclass(frozen=True, slots=True)
class Suggestion:
    check: GapCheck
    note: NoteDraft
    looked_at: tuple[LookedAt, ...]


@dataclass(frozen=True, slots=True)
class Refusal:
    message: str = REFUSED


@dataclass(frozen=True, slots=True)
class Unavailable:
    message: str = UNREADABLE


def _allowed(repos: Repositories, actor_id: str) -> bool:
    actor = repos.get_actor(actor_id)
    if actor is None:
        return False
    people = {person.id for person in repos.list_actors(kind="person")}
    return actor.id in people and can(actor.role, NEEDS)


def _looked_at(claim: dict) -> tuple[LookedAt, ...]:
    number = claim["claim_number"]
    # The status date is when it last changed (newest event that set a status), else when the
    # claim opened. Evidence events leave the status fields empty, so they don't count.
    changes = [
        str(e["created_at"])
        for e in claim.get("events", [])
        if e.get("created_at") and e.get("to_status")
    ]
    status_date = max(changes) if changes else str(claim.get("created_at", ""))
    # Coverage is frozen when the claim is opened, so its date is the claim's open date.
    frozen = str(claim.get("created_at", ""))
    rows = [
        LookedAt(
            "Claim status",
            number,
            claim["status"].replace("_", " ").capitalize(),
            status_date,
            f"/claims/{number}",
        )
    ]
    for record in claim["evidence"]:
        rows.append(
            LookedAt(
                "Evidence",
                record["evidence_number"],
                f"{record['category']}, {record['status'].lower()}",
                str(record.get("verified_at") or record.get("created_at", "")),
                f"/claims/{number}#{record['evidence_number']}",
            )
        )
    try:
        view = coverage_view(claim["coverage_snapshot"])
    except (UnknownCoverageShape, ValueError, TypeError):
        rows.append(
            LookedAt(
                "Coverage", "on file", "can't be read here", frozen, f"/claims/{number}#coverage"
            )
        )
        return tuple(rows)
    for line in view.lines + view.deductibles:
        shown = "not migrated" if line.amount_usd is None else f"${line.amount_usd:,}"
        rows.append(LookedAt("Coverage", line.label, shown, frozen, f"/claims/{number}#coverage"))
    return tuple(rows)


def suggest_next_step(
    repos: Repositories,
    actor_id: str,
    claim_number: str,
    model: SummaryModel | None = None,
) -> Suggestion | Refusal | Unavailable:
    """Read one claim for the signed-in person and suggest the next step. Never writes."""
    try:
        if not _allowed(repos, actor_id):
            return Refusal()
        claim = repos.get_claim(claim_number)
    except sqlite3.Error:
        return Unavailable()
    if claim is None:
        return Refusal()
    check = find_missing(
        {
            "claim_number": claim["claim_number"],
            "status": claim["status"],
            "coverage_snapshot_json": claim["coverage_snapshot"],
        },
        claim["evidence"],
    )
    return Suggestion(check, draft_note(check, model), _looked_at(claim))
